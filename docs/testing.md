# Builds, tests and troubleshooting

[Documentation index](README.md) · [Installation from source](../README.md#quick-start-from-source)

## Build stages

The [Dockerfile](../Dockerfile) separates build tools from the programs that run in the container.

| Stage | Output |
| --- | --- |
| `base` | Debian environment with Python, ADB, disk utilities and graphics and video libraries. |
| `ui` | Installs dependencies with `npm ci`, checks types with TypeScript and bundles the web interface into `dist/` with Vite. |
| `hal` | Compiles Android ARM adapters and the server’s capture and graphics libraries. |
| `runtime` | Assembles the backend, binaries and interface under `/app`. Runs as UID and GID 1000. |
| `registry` | Adds the SDK installer and networking tools for the published image. |
| `sdk` and `local` | Download and verify SDK resources and package them in the local image. |

[build.sh](../native/build.sh) uses Clang and LLD to build ARMv7 libraries for audio, graphics, lighting and Wi-Fi, along with the `sp-ssdp` and `sp-sdcard` executables. The Dockerfile compiles `capture.so` and `glx.so` for the server. Copying a host library into Android would cause an architecture mismatch.

[setup-sdk.sh](../scripts/setup-sdk.sh) verifies downloads with SHA-256 and prepares API 16 and API 18. [Dockerfile.network](../Dockerfile.network) builds the network service for the local deployment.

## Checks that require no firmware

From the repository root, run `npm ci` if dependencies are missing. Run the checks separately to identify which component failed.

```bash
npm test
node tests/pcm.cjs
npm run build
docker compose config -q
docker compose -f docker-compose.yml.example config -q
```

| Test | Coverage |
| --- | --- |
| [Firmware](../tests/test_firmware.py) and [profiles](../tests/test_profiles.py) | Imports, system preparation, profiles and version-specific behavior. |
| [Graphics](../tests/test_graphics.py) and [capture](../tests/display_stream.py) | Renderer selection and frame delivery. The capture test requires the application image. |
| [PCM audio](../tests/pcm.cjs) | Fixed-rate playback and concurrent stream mixing in the browser. |
| [Illumination](../tests/test_illumination.py) and [artwork](../tests/test_artwork.py) | Sony state parsing, channel selection and metadata matching. |
| [microSD](../tests/test_sdcard.py) and [DLNA](../tests/test_dlna.py) | File operations and network endpoint validation. |

`npm test` runs Python test discovery. The PCM test and web build are separate steps. Once the local image is built, run the capture test in a temporary container.

```bash
docker run --rm --network none -i xperia-sp:local python3 - < tests/display_stream.py
```

The [GitHub Actions workflow](../.github/workflows/docker.yml) validates Compose and Python, builds AMD64 and ARM64 images and checks module imports and capture. A push to `main` publishes the image after those stages pass. Building an ARM64 image alone does not establish that Goldfish can boot on that architecture.

## Checks with Android running

These commands assume Compose points to the installation you want to check. If you use the example file, run `export COMPOSE_FILE=docker-compose.yml.example` in your shell first.

```bash
docker compose ps
docker compose logs --tail=80 engine web uplink
docker compose exec -T engine adb shell getprop sys.boot_completed
sh scripts/check-boot.sh 4.3
```

[check-boot.sh](../scripts/check-boot.sh) accepts `4.3` or `4.1.2`. It checks the Android version, boot animation status, focused window and four essential processes. It repeats the checks after 20 seconds to detect process restarts.

| Symptom | First check |
| --- | --- |
| The page opens but the phone takes a long time to boot | Check the console and `boot.log`. Initial Dalvik optimization can take several minutes. |
| The screen updates but touch input fails | Check `/touch` and the [bridge.py](../backend/bridge.py) process. |
| Audio drops out or the light bar stops reacting | Compare [PCM counters](audio.md) with the [LED state](illumination.md). |
| Wi-Fi appears connected but pages fail to load | Run [check-wifi.sh](../scripts/check-wifi.sh) with internet access enabled. It tests DHCP, connectivity and an external HTTP request. |
| The interface feels slow | Check `activeGpu` and the `engine` logs. [benchmark-gpu.py](../scripts/benchmark-gpu.py) generates real swipe gestures and measures capture performance and CPU use. Run it on a screen where scrolling is safe. |
