# vomit

Self-hosted remote desktop MVP.
FastAPI signaling server + WebRTC viewer + optional native Python agent.

## Deploy to Render

Connect this repo to Render. `render.yaml` configures everything.

## Run locally

    pip install -r requirements.txt
    cd server && python main.py
    # → http://localhost:8080

## Native agent

    pip install -r requirements-agent.txt
    python agent/agent.py --session <id> --server https://your-app.onrender.com
## Browser sharing (view-only)
The public browser UI creates a new random 128-bit temporary room identifier. Copy the viewer link, which keeps the identifier in the URL fragment, only to a trusted person. The link is a bearer credential, not an account login. Either browser can enter the room first; the owner must explicitly consent and accept the browser's screen picker before streaming. Only one owner and one viewer are allowed in the browser room. Stop sharing, leave, withdraw viewer permission, or lose the connection to stop the session; the owner receives a new room identifier. The browser path contains no remote-input controls.

Browser and OS capture availability vary, particularly on mobile; real cross-network connectivity may require an appropriately configured TURN server. Do not expose sensitive screens; account-level identity and persistent access are not supported. The existing legacy native endpoint/source is separate and has not been extended or validated in this browser work.

Local checks: run the server on port 8092. Run `python -m unittest discover -s tests -p test_browser_rooms.py` for signaling checks. With Playwright and Chromium, run `CHROMIUM_PATH=/path/to/chromium python tests/browser_pair_smoke.py` to test real same-origin WebRTC using only a synthetic canvas, never a physical screen. `tests/responsive_smoke.py` covers viewport and consent controls.

For restricted development environments that cannot gather ICE candidates, the same pairing test accepts `--mock-rtc`. This exercises real local signaling, consent/refusal, room rotation and cleanup with a synthetic media stub. It does not verify network media transport.
