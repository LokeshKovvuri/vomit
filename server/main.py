import asyncio
import json
import logging
import os
import re
from urllib.parse import urlsplit
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("vomit")

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")
TURN_URL = os.getenv("TURN_URL", "")
TURN_USER = os.getenv("TURN_USER", "")
TURN_PASS = os.getenv("TURN_PASS", "")

WEB_DIR = Path(__file__).parent.parent / "web"

app = FastAPI(title="vomit")

NO_CACHE = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
    "Referrer-Policy": "no-referrer",
}


class Hub:
    def __init__(self) -> None:
        self.sessions: Dict[str, Dict[str, WebSocket]] = {}
        self.lock = asyncio.Lock()

    async def register(self, session_id: str, role: str, ws: WebSocket) -> None:
        async with self.lock:
            self.sessions.setdefault(session_id, {})[role] = ws
            log.info("register session=%s role=%s", session_id, role)

    async def unregister(self, session_id: str, role: str) -> None:
        async with self.lock:
            s = self.sessions.get(session_id)
            if not s:
                return
            s.pop(role, None)
            if not s:
                self.sessions.pop(session_id, None)
            log.info("unregister session=%s role=%s", session_id, role)

    async def relay(self, session_id: str, from_role: str, message: dict) -> None:
        async with self.lock:
            peers = self.sessions.get(session_id, {})
            targets = [ws for role, ws in peers.items() if role != from_role]
        if not targets:
            return
        payload = json.dumps(message)
        for ws in targets:
            try:
                await ws.send_text(payload)
            except Exception as e:
                log.warning("send failed: %s", e)


hub = Hub()


@app.get("/config")
async def config():
    ice = [{"urls": "stun:stun.l.google.com:19302"}]
    if TURN_URL:
        ice.append({"urls": TURN_URL, "username": TURN_USER, "credential": TURN_PASS})
    return JSONResponse(
        {"iceServers": ice, "publicUrl": PUBLIC_URL},
        headers=NO_CACHE,
    )


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.head("/")
async def index_head():
    return Response(status_code=200)


@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html", headers=NO_CACHE)


@app.get("/agent.html")
async def agent_page():
    return FileResponse(WEB_DIR / "agent.html", headers=NO_CACHE)


@app.get("/viewer.html")
async def viewer_page():
    return FileResponse(WEB_DIR / "viewer.html", headers=NO_CACHE)


@app.get("/favicon.svg")
async def favicon():
    return FileResponse(WEB_DIR / "favicon.svg")


@app.get("/favicon.ico")
async def favicon_ico():
    return RedirectResponse("/favicon.svg")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, session: str = Query(...), role: str = Query(...)):
    if role not in ("agent", "viewer"):
        await ws.close(code=1008, reason="invalid role")
        return
    await ws.accept()
    await hub.register(session, role, ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            await hub.relay(session, role, msg)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log.exception("ws error: %s", e)
    finally:
        await hub.unregister(session, role)

# Separate, view-only browser room. The existing legacy native endpoint is
# deliberately unchanged. Browser tokens are sent in a first message, not URLs.
BROWSER_ROOM = re.compile(r"web-[0-9a-f]{32}")
browser_rooms: Dict[str, Dict[str, WebSocket]] = {}
browser_lock = asyncio.Lock()

@app.websocket("/browser-session")
async def browser_session(ws: WebSocket):
    origin = urlsplit(ws.headers.get("origin", ""))
    host = ws.headers.get("host", "").lower()
    if origin.netloc.lower() != host or origin.scheme not in ("http", "https"):
        await ws.close(code=1008)
        return
    await ws.accept()
    room = role = None
    registered = False
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=10)
        if len(raw) > 512:
            await ws.close(code=1008)
            return
        msg = json.loads(raw)
        if not isinstance(msg, dict):
            await ws.close(code=1008)
            return
        room, role = msg.get("room"), msg.get("role")
        if msg.get("type") != "join" or not isinstance(room, str) or not BROWSER_ROOM.fullmatch(room) or role not in ("agent", "viewer"):
            await ws.close(code=1008)
            return
        async with browser_lock:
            peers = browser_rooms.setdefault(room, {})
            if role in peers:
                await ws.close(code=1008, reason="Room already occupied")
                return
            peers[role] = ws
            registered = True
            await ws.send_json({"type": "waiting"})
            if len(peers) == 2:
                await peers["viewer"].send_json({"type": "ready"})
                await peers["agent"].send_json({"type": "ready"})
        while True:
            raw = await ws.receive_text()
            if len(raw) > 65536:
                await ws.close(code=1009)
                break
            msg = json.loads(raw)
            if not isinstance(msg, dict):
                continue
            kind = msg.get("type")
            if kind not in ({"offer","ice"} if role == "agent" else {"answer","ice"}):
                continue
            payload = msg.get("payload")
            if not isinstance(payload, dict):
                continue
            async with browser_lock:
                peers = browser_rooms.get(room, {})
                if peers.get(role) is not ws:
                    break
                target = peers.get("viewer" if role == "agent" else "agent")
                if target:
                    await target.send_json({"type": kind, "payload": payload})
    except (WebSocketDisconnect, asyncio.TimeoutError, json.JSONDecodeError, RuntimeError):
        pass
    finally:
        if registered:
            async with browser_lock:
                peers = browser_rooms.get(room, {})
                if peers.get(role) is ws:
                    browser_rooms.pop(room, None)
                    other = peers.get("viewer" if role == "agent" else "agent")
                    if other:
                        try:
                            await other.close(code=1000, reason="Session ended")
                        except RuntimeError:
                            pass
        try:
            await ws.close()
        except RuntimeError:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=HOST, port=PORT)