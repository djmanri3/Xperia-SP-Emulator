"""Run inside an isolated engine with Android Settings open and unlocked.

Feed this file to docker exec -i CONTAINER python3 - from the host.
Scroll the same Settings list and sample its SurfaceFlinger presentation times.
"""
import json
from pathlib import Path
import statistics
import time
import threading
import httpx

from bridge import Console, event
from engine import adb

LAYER = 'com.android.settings/com.android.settings.Settings'


def cpu():
    return int(Path('/sys/fs/cgroup/cpu.stat').read_text().split()[1]) / 1e6


def swipe(console, up):
    # One slow drag. Hold briefly before release to avoid inertial scrolling.
    start = time.monotonic()
    for i in range(91):
        time.sleep(max(0, start + i / 60 - time.monotonic()))
        y = 980 - i * 7 if up else 350 + i * 7
        console.command(event(dict(slot=0, x=340, y=y, phase='move' if i else 'down')))
    time.sleep(.12)
    console.command(event(dict(slot=0, x=340, y=y, phase='up')))


def sample_display(samples, stop):
    with httpx.Client(transport=httpx.HTTPTransport(uds='/ipc/display.sock')) as client:
        previous = None
        while not stop.is_set():
            response = client.get('http://display/frame', params={'after': previous or ''})
            if response.status_code == 200 and response.headers.get('x-stamp') != previous:
                samples.append(time.monotonic())
                previous = response.headers['x-stamp']
            elif response.status_code != 204:
                stop.wait(.025)


def main():
    windows = adb('shell', 'dumpsys window windows')
    if not any('mCurrentFocus=' in line and LAYER in line for line in windows.splitlines()):
        raise SystemExit('Open Android Settings before running the benchmark')
    renderer = next(line for line in adb('shell', 'dumpsys SurfaceFlinger').splitlines() if line.startswith('GLES:'))
    print(renderer, flush=True)
    console = Console()
    results = []
    samples = []
    stop = threading.Event()
    sampler = threading.Thread(target=sample_display, args=(samples, stop), daemon=True)
    sampler.start()
    try:
        for i in range(10):
            adb('shell', 'dumpsys SurfaceFlinger --latency-clear ' + LAYER)
            start, used = time.monotonic(), cpu()
            initial = len(samples)
            swipe(console, i % 2 == 0)
            elapsed, used = time.monotonic() - start, cpu() - used
            changes = len(samples) - initial
            if changes < 2:
                raise RuntimeError("Display capture is not updating")
            rows = adb('shell', 'dumpsys SurfaceFlinger --latency ' + LAYER).splitlines()
            frames = sorted({int(row.split()[1]) for row in rows if len(row.split()) == 3
                             and 0 < int(row.split()[1]) < 2**63 - 1})
            if len(frames) < 3:
                raise RuntimeError('No valid Settings frame timestamps')
            intervals = [(b-a)/1e6 for a,b in zip(frames, frames[1:])]
            result = dict(fps=round(1e9*(len(frames)-1)/(frames[-1]-frames[0]), 2),
                          capture_fps=round(changes/elapsed, 2),
                          cpu_pct=round(100*used/elapsed, 1),
                          p95_ms=round(statistics.quantiles(intervals, n=20, method='inclusive')[18], 2))
            print(i, json.dumps(result), flush=True)
            if i >= 2:
                results.append(result)
            time.sleep(.35)
    finally:
        stop.set()
        sampler.join(3)
        console.close()
    print('Median', {k: statistics.median(r[k] for r in results) for k in results[0]})


if __name__ == '__main__':
    main()
