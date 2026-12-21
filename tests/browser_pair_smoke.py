"""Two same-origin browser peers; real WebRTC transports a synthetic canvas only.
No physical desktop, camera, user screen, input relay or external STUN is used.
"""
import os
import sys
from playwright.sync_api import sync_playwright,expect
BASE="http://127.0.0.1:8092"
MOCK_RTC="--mock-rtc" in sys.argv
MOCK_CAPTURE="""
Object.defineProperty(navigator.mediaDevices,'getDisplayMedia',{value:async()=>{
 if(sessionStorage.getItem('denyCapture')==='yes') throw new DOMException('test denial','NotAllowedError');
 const canvas=document.createElement('canvas');canvas.width=160;canvas.height=90;
 const ctx=canvas.getContext('2d');ctx.fillStyle='#286b95';ctx.fillRect(0,0,160,90);
 document.body.appendChild(canvas);canvas.style.position='fixed';canvas.style.left='-200px';
 const stream=canvas.captureStream(8);
 const t=stream.getVideoTracks()[0];
 const stop=t.stop.bind(t);t.stop=()=>{sessionStorage.setItem('syntheticTrackStopped','yes');stop();};
 setInterval(()=>{ctx.fillStyle='#286b95';ctx.fillRect(0,0,160,90);ctx.fillStyle='white';ctx.fillText('SYNTHETIC TEST',12,45);},125);
 return stream;
}});
"""
# Optional deterministic signaling/UI simulation when the sandbox cannot gather ICE candidates.
# Real WebSocket and consent/capture lifecycle remain exercised. Only RTC media transport is faked.
FAKE_RTC="""
class FakePeer {
 constructor(){this.connectionState='new';this.remoteDescription=null;this.localDescription=null;}
 addTrack(t,stream){this.stream=stream;}
 async createOffer(){return {type:'offer',sdp:'synthetic-offer'};}
 async createAnswer(){return {type:'answer',sdp:'synthetic-answer'};}
 async setLocalDescription(d){this.localDescription=d;}
 async setRemoteDescription(d){
  this.remoteDescription=d;
  if(d.type==='offer'){
   const canvas=document.createElement('canvas');canvas.width=160;canvas.height=90;
   const ctx=canvas.getContext('2d');ctx.fillStyle='#286b95';ctx.fillRect(0,0,160,90);
   document.body.append(canvas);canvas.style.position='fixed';canvas.style.left='-200px';
   const local=canvas.captureStream(8);
   setInterval(()=>{ctx.fillStyle='#286b95';ctx.fillRect(0,0,160,90);},125);
   this.ontrack?.({streams:[local]});
  }
  this.connectionState='connected';this.onconnectionstatechange?.();
 }
 async addIceCandidate(){}
 close(){this.connectionState='closed';}
}
window.RTCPeerConnection=FakePeer;
"""
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-features=WebRtcHideLocalIpsWithMdns','--disable-background-timer-throttling','--disable-renderer-backgrounding'])
 c=b.new_context(viewport={'width':1200,'height':800})
 c.route('**/config',lambda r:r.fulfill(status=200,json={'iceServers':[]}))
 if MOCK_RTC:c.add_init_script(FAKE_RTC)
 a=c.new_page();a.add_init_script(MOCK_CAPTURE);a.goto(BASE+'/agent.html')
 errors=[];a.on('pageerror',lambda e:errors.append(str(e)))
 expect(a.get_by_role('button',name='Start sharing')).to_be_disabled()
 a.evaluate("sessionStorage.setItem('denyCapture','yes')")
 a.get_by_role('checkbox').check();a.get_by_role('button',name='Start sharing').click()
 expect(a.locator('#status')).to_contain_text('permission denied')
 expect(a.get_by_role('checkbox')).not_to_be_checked()
 a.evaluate("sessionStorage.removeItem('denyCapture')")
 print('PASS denied capture safely resets consent')
 for viewer_first in (False,True):
  room=a.locator('#sid').inner_text()
  v=c.new_page();v.on('pageerror',lambda e:errors.append(str(e)))
  v.goto(BASE+'/viewer.html#session='+room)
  assert v.locator('#sid').input_value()==room
  expect(v.get_by_role('button',name='Connect')).to_be_disabled()
  def start_agent():
   a.get_by_role('checkbox').check();a.get_by_role('button',name='Start sharing').click()
   expect(a.get_by_role('button',name='Stop sharing')).to_be_enabled()
  def start_viewer():
   v.get_by_role('checkbox').check();v.get_by_role('button',name='Connect').click()
   expect(v.get_by_role('button',name='Leave session')).to_be_enabled()
  if viewer_first:start_viewer();start_agent()
  else:start_agent();start_viewer()
  try:
   expect(v.locator('#status')).to_contain_text('Viewing live screen',timeout=25000)
  except AssertionError:
   print('diagnostics',a.locator('#status').inner_text(),v.locator('#status').inner_text(),a.evaluate('({state:pc?.connectionState,ice:pc?.iceConnectionState,gather:pc?.iceGatheringState})'),v.evaluate('({state:pc?.connectionState,ice:pc?.iceConnectionState,gather:pc?.iceGatheringState})'),v.evaluate("({width:document.getElementById('screen').videoWidth,paused:document.getElementById('screen').paused,track:document.getElementById('screen').srcObject?.getTracks().map(t=>({kind:t.kind,muted:t.muted,readyState:t.readyState}))})"))
   raise
  v.wait_for_function("document.getElementById('screen').videoWidth === 160",timeout=25000)
  print('PASS simulated RTC/video UI' if MOCK_RTC else 'PASS synthetic WebRTC video', 'viewer-first' if viewer_first else 'owner-first')
  a.evaluate("sessionStorage.removeItem('syntheticTrackStopped')")
  if viewer_first:v.get_by_role('checkbox').uncheck()
  else:a.get_by_role('button',name='Stop sharing').click()
  expect(a.get_by_role('button',name='Stop sharing')).to_be_disabled(timeout=10000)
  expect(v.get_by_role('button',name='Leave session')).to_be_disabled(timeout=10000)
  assert a.evaluate("sessionStorage.getItem('syntheticTrackStopped')")=='yes'
  assert a.locator('#sid').inner_text()!=room
  assert v.evaluate("document.getElementById('screen').srcObject===null")
  expect(a.get_by_role('checkbox')).not_to_be_checked()
  print('PASS capture stopped and room rotated, no active stream')
  v.close()
 assert not errors,errors
 c.close();b.close()
