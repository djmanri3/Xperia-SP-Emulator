"""Capture only Goldfish's 720x1280 X11 surface in the private virtual display."""
import ctypes as c
import io, threading, time
from pathlib import Path
from fastapi import FastAPI, Response
from PIL import ImageGrab
import uvicorn

app=FastAPI()
guard=threading.Lock()
latest=None
stamp=last_request=0
X=c.CDLL('libX11.so.6')
X.XOpenDisplay.restype=c.c_void_p
X.XDefaultRootWindow.restype=c.c_ulong
L=c.c_ulong

def locate():
    d=c.c_void_p(X.XOpenDisplay(None))
    if not d: return None
    ptr=c.POINTER(L)()
    try:
        root=L(X.XDefaultRootWindow(d))
        a,b,n=L(),L(),c.c_uint()
        if not X.XQueryTree(d,root,c.byref(a),c.byref(b),c.byref(ptr),c.byref(n)): return None
        for i in range(n.value):
            attrs=(c.c_int*100)()
            if X.XGetWindowAttributes(d,L(ptr[i]),attrs) and attrs[2:4]==[720,1280]:
                X.XRaiseWindow(d,L(ptr[i]))
                X.XSync(d,0)
                x,y=attrs[:2]
                return (x,y,x+720,y+1280)
    finally:
        if ptr: X.XFree(ptr)
        X.XCloseDisplay(d)

def reader():
    global latest,stamp
    box=None
    checked=0
    while True:
        t=time.monotonic()
        if t-last_request>3:
            time.sleep(.15)
            continue
        try:
            if t-checked>.8:
                box=locate()
                checked=t
            if box:
                img=ImageGrab.grab(bbox=box,xdisplay=':9').resize((450,800),resample=2)
                buf=io.BytesIO()
                img.save(buf,'JPEG',quality=88)
                with guard: latest,stamp=buf.getvalue(),time.monotonic()
        except OSError:
            box=None
        time.sleep(max(.003,.05-time.monotonic()+t) if box else .1)

@app.get('/frame')
def frame():
    global last_request
    last_request=time.monotonic()
    with guard:
        if latest and last_request-stamp<1: return Response(latest,media_type='image/jpeg',headers={'X-Stamp':str(stamp)})
    return Response(status_code=503)

if __name__=='__main__':
    Path('/ipc/display.sock').unlink(missing_ok=True)
    threading.Thread(target=reader,daemon=True).start()
    uvicorn.run(app,uds='/ipc/display.sock',access_log=False)
