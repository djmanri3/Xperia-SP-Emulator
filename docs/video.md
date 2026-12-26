# Graphics, capture and video

[Documentation index](README.md) · [Web interface](interface.md)

## Server-side rendering

[graphics.py](../backend/graphics.py) creates a private display at `:9`. In accelerated mode it starts headless Weston and Xwayland. It probes drivers with `glxinfo -B` before offering them in the interface.

| Mode | Rendering path |
| --- | --- |
| `vulkan` | Mesa Zink translates OpenGL operations to Vulkan. Android continues to use the Goldfish graphics interface. |
| `opengl` | Uses host OpenGL. [glx.c](../native/glx.c) adapts GLX surface creation for the classic emulator. |
| `software` | Goldfish uses SwiftShader. When the container starts in software mode, Xvfb provides the private display. |
| `auto` | Tries Vulkan, then OpenGL. Falls back to software if acceleration is unavailable. |

`XPERIA_GPU` controls container startup. An explicitly requested accelerated mode can fail if the render device is missing or inaccessible. Each profile saves its choice in `graphics.conf` and applies it at emulator startup. Check `activeGpu` in `/api/status` to see which mode is running.

Inside the adapted Android system, [gralloc.c](../native/gralloc.c) adjusts the SDK’s buffer allocation interface to the layout Sony expects. This adapter runs in the guest, independently of the server’s graphics drivers.

## From the emulator window to the browser

1. [capture.c](../native/capture.c) listens for window updates through XDamage. It scales the 720 × 1280 display to 450 × 800 with libyuv and compresses the image using TurboJPEG.
2. [display.py](../backend/display.py) keeps the latest JPEG and identifies it with `X-Stamp`. If a viewer already has that image, the server waits up to half a second. It returns `204` if the image is unchanged or `503` if no frame is available yet.
3. [web.py](../backend/web.py) requests the image through `display.sock`. If fast capture is unavailable, it can fall back to [frame.py](../backend/frame.py), which reads the framebuffer through ADB.
4. [stream.ts](../src/stream.ts) negotiates WebRTC. If the connection fails or the initial five-second timeout expires, it opens `/ws/frame` and draws JPEGs on a canvas. It requests the next image after processing the previous one.

The gateway accepts up to four simultaneous WebRTC peers. Audio always travels over [a separate channel](audio.md). The capture resolution does not change Android’s touch coordinates.

## Diagnosing a frozen screen

Open the [direct screenshot](http://localhost:8180/api/frame) on the machine running Compose. Interact with the phone and reload the screenshot. If it changes while the live view stays frozen, check the streaming mode and `web` logs. If direct capture also fails, check ADB and Android’s boot state. A static screen can produce a low frame rate because XDamage only reports changes.
