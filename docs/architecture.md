# Architecture and containers

[Documentation index](README.md) · [Local Compose file](../docker-compose.yml) · [Registry Compose file](../docker-compose.yml.example)

## Service boundaries

```mermaid
flowchart LR
    B[Browser] <-->|HTTP, WebSocket and WebRTC| W[web]
    W <-->|Unix sockets in /ipc| E[engine]
    E <-->|ADB and console| A[Android on Goldfish]
    E <-->|Images and user data| D[data directory]
    E --- U[uplink]
    U -->|Permitted outbound traffic| R[Network]
```

| Service | Responsibilities | Resources |
| --- | --- | --- |
| `web` | Serves the compiled interface, validates requests and distributes video and audio. | Container port 8080, published on host port 8180 by default. Mounts `/ipc` read-only. |
| `engine` | Runs the ARM emulator, adapts the firmware and manages virtual devices. | `/data`, `/config`, `/microsd`, `/ipc` and the GPU render device when available. |
| `uplink` | Installs outbound traffic rules and shares its network namespace with `engine`. | Network settings and the optional list of DLNA endpoints. |

The registry deployment also runs two setup services. `init` creates host directories and adjusts ownership. `sdk` prepares SDK files in a volume. The local build includes the SDK in the image. Both deployments require users to supply their own Sony firmware.

## Startup sequence

Compose waits for `uplink` to signal that its rules are ready. Inside `engine`, [start-engine.sh](../backend/start-engine.sh) first calls [graphics.py](../backend/graphics.py). Once the private display is ready, the script starts the input, capture and album artwork processes, then runs [worker.py](../backend/worker.py) in the foreground.

The web service can be healthy while the phone is off. Its health check verifies that `/api/status` responds. Read the `active` and `state` fields in that response to check Android’s status.

## Shared resources

| Resource in `/ipc` | Producer | Consumer |
| --- | --- | --- |
| `engine.sock` | `worker.py` | `web.py` requests status, disk operations, controls, screenshots and PCM audio. |
| `display.sock` | `display.py` | The gateway requests the latest frame. The Android 4.1.2 illumination monitor can also read it. |
| `io.sock` | `bridge.py` | The gateway forwards touch events. |
| `illumination.json` | `illumination.py` | The gateway and artwork worker read the latest state. |
| JPEG covers | `artwork.py` | The gateway serves the current track’s artwork. |

All connected tabs share one phone. Changing the volume inside Android affects every listener. Muting the web player affects only that tab.

To restrict access to the local machine, set `XPERIA_WEB_BIND=127.0.0.1` before creating the containers. The origin check in [web.py](../backend/web.py) does not authenticate visitors. Keep the port off untrusted networks.
