"""One private X11 capture shared by every viewer and the illumination monitor."""
import ctypes as c
import threading
import time
from pathlib import Path

from fastapi import FastAPI, Response
import uvicorn

app = FastAPI()
changed = threading.Condition()
latest = None
stamp = ''
last_request = 0.0
full_resolution = False


def reader():
    global latest, stamp
    capture = c.CDLL('/app/capture.so').capture_frame
    capture.argtypes = [c.c_int, c.POINTER(c.c_void_p), c.c_int]
    capture.restype = c.c_long
    data = c.c_void_p()
    checked = 0.0
    while True:
        with changed:
            if time.monotonic() - last_request > 3:
                latest = None
                changed.wait_for(lambda: time.monotonic() - last_request <= 3)
                checked = 0.0
        now = time.monotonic()
        check = 2 if not checked else int(now - checked > .8)
        if check:
            checked = now
        size = capture(check, c.byref(data), full_resolution)
        if size > 0:
            with changed:
                latest = c.string_at(data, size)
                stamp = str(time.monotonic_ns())
                changed.notify_all()
        elif size < 0:
            with changed:
                latest = None
                changed.notify_all()
            time.sleep(.08)


@app.get('/frame')
def frame(after: str = '', full: bool | None = None):
    global last_request, full_resolution
    with changed:
        now = time.monotonic()
        idle = now - last_request > 3
        last_request = now
        # The illumination reader shares the capture without changing its mode.
        if full is not None or idle:
            full_resolution = bool(full)
        if idle:
            changed.notify_all()
        # A slow client skips straight to the newest frame. No per-viewer queue.
        if after and after == stamp and latest:
            changed.wait_for(lambda: stamp != after or not latest, timeout=.5)
        if not latest:
            return Response(status_code=503)
        if after == stamp:
            return Response(status_code=204, headers={'X-Stamp': stamp})
        return Response(latest, media_type='image/jpeg', headers={'X-Stamp': stamp})


if __name__ == '__main__':
    Path('/ipc/display.sock').unlink(missing_ok=True)
    threading.Thread(target=reader, daemon=True).start()
    uvicorn.run(app, uds='/ipc/display.sock', access_log=False)
