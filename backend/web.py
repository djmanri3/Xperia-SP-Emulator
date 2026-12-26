import asyncio,io,os,time,fractions
import httpx
import illumination
import artwork
from fastapi import FastAPI,Request,WebSocket,WebSocketDisconnect,Response,HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from aiortc import RTCPeerConnection,RTCSessionDescription,RTCConfiguration,VideoStreamTrack
from av import VideoFrame
from PIL import Image

app=FastAPI(docs_url=None,redoc_url=None)
# The UI listens on the whole LAN by default, so any Host header is valid.
# Set XPERIA_WEB_HOSTS (comma-separated, wildcards allowed) to restore
# DNS-rebinding protection, e.g. 'localhost,127.0.0.1' or '*.mylan.example'.
app.add_middleware(TrustedHostMiddleware,allowed_hosts=[h.strip() for h in os.environ.get('XPERIA_WEB_HOSTS','*').split(',') if h.strip()])
client=httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds='/ipc/engine.sock'),base_url='http://engine',timeout=300)
fast=httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds='/ipc/display.sock'),base_url='http://display',timeout=2)

async def live(previous=None):
    until=time.monotonic()+1.3
    while time.monotonic()<until:
        try:
            r=await fast.get('/frame',params={'after':previous or '', 'full':display_lock.locked()})
            if r.is_success: return r
        except httpx.HTTPError: break
        await asyncio.sleep(.025)
    return await client.get('/frame')

peers=set()

def trusted(req):
    return req.headers.get('origin') in ('http://'+req.headers['host'],'https://'+req.headers['host'])

@app.middleware('http')
async def guard(req,call_next):
    if req.method=='POST' and (not trusted(req) or req.headers.get('x-sp')!='1'):
        return Response(status_code=403)
    r=await call_next(req)
    r.headers['X-Frame-Options']='DENY'
    r.headers['Cache-Control']='no-store'
    return r

@app.get('/api/artwork/{filename}')
def album_cover(filename:str):
    track=illumination.current()[2]
    path=artwork.cover_path(track)
    if not track or filename!=path.name:
        raise HTTPException(404)
    try:
        return Response(path.read_bytes(),media_type='image/jpeg')
    except FileNotFoundError:
        raise HTTPException(404)

@app.api_route('/api/{path}',methods=['GET','POST'])
async def proxy(path:str,request:Request):
    if path not in ('status','logs','machine','upload','frame','control'): raise HTTPException(404)
    r=await client.request(request.method,'/'+path,params=request.query_params,
        content=request.stream() if request.method=='POST' else None,
        headers={'content-type':request.headers.get('content-type','')})
    return Response(r.content,status_code=r.status_code,headers={'content-type':r.headers.get('content-type','text/plain')})

class Display(VideoStreamTrack):
    async def recv(self):
        while self.readyState=='live':
            r=await live(getattr(self,'stamp',None))
            self.stamp=r.headers.get('x-stamp')
            if r.status_code==200:
                frame=VideoFrame.from_image(Image.open(io.BytesIO(r.content)))
                frame.pts=int(time.monotonic()*90000)
                frame.time_base=fractions.Fraction(1,90000)
                return frame
            if r.status_code!=204: await asyncio.sleep(.35)
        raise asyncio.CancelledError

# Only one reader drains the Android mixer. Every listener receives each block.
listeners=set()
audio_task=None

async def broadcast_pcm():
    while listeners:
        try:
            start=time.monotonic()
            r=await client.get('/pcm?wait=1',timeout=1)
            r.raise_for_status()
            if r.content:
                delay=.012
                for q in listeners:
                    if q.full(): q.get_nowait()
                    q.put_nowait(r.content)
            else:
                # Older engines ignore wait and return immediately on silence.
                delay=max(0,.05-(time.monotonic()-start))
        except httpx.HTTPError:
            delay=.2
        await asyncio.sleep(delay)

def subscribe_pcm(size):
    global audio_task
    q=asyncio.Queue(maxsize=size)
    listeners.add(q)
    if audio_task is None or audio_task.done():
        audio_task=asyncio.create_task(broadcast_pcm())
    return q

@app.websocket('/ws/illumination')
async def lights(sock:WebSocket):
    if not trusted(sock): return await sock.close()
    await sock.accept()
    q=None
    try:
        while True:
            color,music,track,pulse=illumination.light_state()
            if music and q is None:
                q=subscribe_pcm(4)
            elif not music and q is not None:
                listeners.discard(q)
                q=None
            level=0
            if q is not None:
                while not q.empty():
                    level=max(level,illumination.intensity(q.get_nowait()))
            cover=artwork.cover_path(track)
            url='/api/artwork/'+cover.name if track and cover.is_file() else ''
            await sock.send_json([color,music,round(level,3),track,url,pulse])
            await asyncio.sleep(.06 if music else .3)
    except (WebSocketDisconnect,OSError):
        pass
    finally:
        if q is not None: listeners.discard(q)

@app.websocket('/ws/audio')
async def audio_socket(sock:WebSocket):
    if not trusted(sock): return await sock.close()
    await sock.accept()
    q=subscribe_pcm(24)
    async def send():
        while True:
            await sock.send_bytes(await q.get())
    sender=asyncio.create_task(send())
    disconnect=asyncio.create_task(sock.receive())
    try:
        await asyncio.wait([sender,disconnect],return_when=asyncio.FIRST_COMPLETED)
    finally:
        listeners.discard(q)
        sender.cancel()
        disconnect.cancel()
        await asyncio.gather(sender,disconnect,return_exceptions=True)

@app.post('/rtc')
async def rtc(body:dict):
    if len(peers)>=4: raise HTTPException(429)
    pc=RTCPeerConnection(RTCConfiguration(iceServers=[]))
    peers.add(pc)
    @pc.on('connectionstatechange')
    async def changed():
        if pc.connectionState in ('failed','closed'):
            peers.discard(pc)
            await pc.close()
    try:
        await pc.setRemoteDescription(RTCSessionDescription(sdp=body['sdp'],type='offer'))
        pc.addTrack(Display())
        await pc.setLocalDescription(await pc.createAnswer())
        return {'sdp':pc.localDescription.sdp,'type':'answer'}
    except Exception:
        await pc.close()
        peers.discard(pc)
        raise

# All tabs share one Android display. Only the fitting tab may resize it.
display_lock=asyncio.Lock()

@app.websocket('/ws/size')
async def window_size(sock:WebSocket):
    if not trusted(sock): return await sock.close()
    await sock.accept()
    if display_lock.locked():
        await sock.close(code=1008,reason='Otra pestaña está ajustando la pantalla')
        return
    async with display_lock:
        device=None
        try:
            async for body in sock.iter_json():
                if not isinstance(body,dict) or not isinstance(body.get('id'),str): break
                if device is None: device=body['id']
                if device!=body['id']: break
                r=await client.post('/resolution',json=dict(id=device,width=body.get('width'),height=body.get('height')))
                r.raise_for_status()
                await sock.send_json(r.json())
        except (httpx.HTTPError,ValueError,WebSocketDisconnect):
            await sock.close(code=1011,reason='No se pudo ajustar la resolución de Android')
        finally:
            if device:
                try:
                    await client.post('/resolution',json=dict(id=device,reset=True))
                except httpx.HTTPError:
                    pass  # The engine also clears stale overrides on boot.

@app.websocket('/ws/{kind}')
async def ws(sock:WebSocket,kind:str):
    if not trusted(sock) or kind not in ('control','frame'): return await sock.close()
    await sock.accept()
    stamp=None
    try:
        while True:
            if kind=='control':
                b=await sock.receive_json()
                r=await client.post('/control',json=b)
                if r.status_code!=200: await sock.send_text(r.text[:200])
            else:
                await sock.receive_text()
                r=await live(stamp)
                stamp=r.headers.get('x-stamp')
                await sock.send_bytes(r.content if r.is_success else b'')
    except (RuntimeError,ValueError,httpx.HTTPError): pass
    except Exception as exc:
        from starlette.websockets import WebSocketDisconnect
        if not isinstance(exc,WebSocketDisconnect): raise

@app.websocket('/touch')
async def gestures(sock:WebSocket):
    import websockets
    if not trusted(sock): return await sock.close()
    await sock.accept()
    try:
        async with websockets.unix_connect('/ipc/io.sock',uri='ws://localhost/touch',max_size=2048) as remote:
            async for data in sock.iter_text():
                await remote.send(data)
    except (OSError,websockets.ConnectionClosed): pass

app.mount('/',StaticFiles(directory='dist',html=True))
