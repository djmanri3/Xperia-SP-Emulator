# Web interface, API and controls

[Documentation index](README.md) · [Architecture](architecture.md)

## Interface responsibilities

[index.html](../index.html) loads [main.tsx](../src/main.tsx). React tracks the firmware selection, polls the server and displays the available controls. [style.css](../src/style.css) draws the phone frame and its light bar. [Waves.tsx](../src/Waves.tsx) generates the decorative waves. The Android screen arrives as a [video stream](video.md).

When the active session changes, React closes the previous connections and creates a `Stream` instance. A firmware entry can remain selected while the phone is off. The `active` field identifies the running installation.

## HTTP requests

[web.py](../backend/web.py) serves `dist/` and forwards a fixed set of routes to [worker.py](../backend/worker.py). For POST requests, it checks that the origin matches the host and that the `X-SP` header equals `1`. WebSocket connections also require an allowed origin.

| Method and route | Purpose |
| --- | --- |
| `GET /api/status` | Lists installations, phone state, available renderers, active GPU mode and audio activity. |
| `GET /api/logs?key=ID` | Returns the end of `boot.log` and recent Logcat output when the profile is running and ADB is available. |
| `POST /api/machine` | Takes `id` and `cmd`. Commands include `start`, `stop`, `restart`, `graphics`, `save`, `restore` and `reset`. |
| `POST /api/upload` | Accepts a binary file as the request body with `kind` and `name` in the query string. |
| `POST /api/control` | Sends a validated command, such as opening Sound Enhancement. |
| `GET /api/frame` | Returns a JPEG screenshot captured through ADB. |
| `GET /api/artwork/{filename}` | Serves the current track’s cover if the filename matches. |
| `POST /rtc` | Exchanges an SDP offer and answer to establish WebRTC video. |

This read-only request shows the current state.

```bash
curl -fsS http://localhost:8180/api/status | python3 -m json.tool
```

## From pointer events to the touchscreen

When you touch the screen, `pointer()` converts the position to guest coordinates using the frame’s size and rotation. It assigns a contact slot to each pointer. A touch in the center starts with this message on `/touch`.

```json
{"slot": 0, "x": 360, "y": 640, "phase": "down"}
```

`move` updates the contact and `up` releases it. [bridge.py](../backend/bridge.py) accepts slots 0–9 and clamps coordinates to the display bounds. It converts the sequence into Linux multitouch events and sends them to the Goldfish console. If the connection drops, it attempts to release any remaining contacts.

`/ws/control` carries key presses, basic text, battery level, charging state and tilt. The engine validates each command and uses ADB or the console as appropriate. Text input accepts up to 160 characters from a restricted set. For the other connections, see [video](video.md), [audio](audio.md) and [illumination](illumination.md).

## File transfers

With Android running, **Transfer files or APK** installs APKs using `adb install -r`. For supported media files, the engine uses `adb push` to copy the file to `/sdcard/` and notifies the media scanner. If the transfer fails immediately, check the filename. It may contain up to 140 ASCII letters, digits, hyphens, underscores and periods.
