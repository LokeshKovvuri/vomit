"""Server signaling boundary tests; isolated ASGI TestClient, no browser/media."""
import unittest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from server.main import app,browser_rooms
ROOM='web-'+'a'*32
class BrowserRoomTests(unittest.TestCase):
 def test_bad_origin(self):
  with TestClient(app) as c:
   with self.assertRaises(WebSocketDisconnect):
    with c.websocket_connect('/browser-session',headers={'origin':'http://untrusted.invalid'}):pass
 def test_bad_token(self):
  with TestClient(app) as c:
   with c.websocket_connect('/browser-session',headers={'origin':'http://testserver'}) as ws:
    ws.send_json({'type':'join','room':'short','role':'agent'})
    with self.assertRaises(WebSocketDisconnect):ws.receive_json()
 def test_duplicate_rejected_and_pair_ready(self):
  with TestClient(app) as c:
   h={'origin':'http://testserver'}
   with c.websocket_connect('/browser-session',headers=h) as a:
    a.send_json({'type':'join','room':ROOM,'role':'agent'})
    self.assertEqual(a.receive_json()['type'],'waiting')
    with c.websocket_connect('/browser-session',headers=h) as duplicate:
     duplicate.send_json({'type':'join','room':ROOM,'role':'agent'})
     with self.assertRaises(WebSocketDisconnect):duplicate.receive_json()
    with c.websocket_connect('/browser-session',headers=h) as v:
     v.send_json({'type':'join','room':ROOM,'role':'viewer'})
     self.assertEqual(v.receive_json()['type'],'waiting')
     self.assertEqual(v.receive_json()['type'],'ready')
     self.assertEqual(a.receive_json()['type'],'ready')
     a.send_json({'type':'offer','payload':{'type':'offer','sdp':'test-only'}})
     self.assertEqual(v.receive_json()['type'],'offer')
   self.assertNotIn(ROOM,browser_rooms)
if __name__=='__main__':unittest.main()
