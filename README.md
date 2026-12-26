# Sony Xperia SP Web Emulator

<img width="1915" height="952" alt="image" src="https://github.com/djmanri3/Xperia-SP-Emulator/blob/main/screenshots/Android_4.1.2.png?raw=true" />

<img width="1915" height="952" alt="image" src="https://github.com/djmanri3/Xperia-SP-Emulator/blob/main/screenshots/Android_4.3.png?raw=true" />

Run Sony's Android system and applications on a local Linux server and control the phone from a browser. The browser displays frames from an ARM emulator. The emulator selects a boot profile from the Xperia SP firmware you import.

[Technical documentation by component](docs/README.md)

## Tested Sony Xperia SP firmware

Both of these **C5303** firmware builds passed the boot test. The emulator creates a separate system image for each installation and leaves the original FTF and extracted `system.img` unchanged.

| Android | Sony build | Customization | Goldfish SDK |
| --- | --- | --- | --- |
| 4.1.2 | `12.0.A.1.257` | Customized NCB | API 16 r06 |
| 4.3 | `12.1.A.1.205` | Customized ME | API 18 r05 |

<details>
<summary>Original FTF filenames and SHA-256 checksums</summary>

Run `sha256sum` on your FTF to check whether it matches one of the files tested here.

```text
fb14658c1ce90059b9243deb286ab7b0616afb22d36c439a7096344e2baeb470  Sony_Xperia_SP_C5303_12.0.A.1.257_Customized_NCB.ftf
ed1f449a71eddc764a725ea0d8a7acb7525ad33df16c66dabe008910434f9cbb  C5303_12.1.A.1.205_Customized_ME--www.SamSony.net--.ftf
```

</details>

Android 4.3 support is experimental. It uses Sony’s framework and apps with a Goldfish kernel, the API 18 storage service and separate internal and removable storage. Both tested builds support browser PCM audio and host microSD folders. Android 4.3 mounts the folder at `/storage/removable/sdcard1` and routes audio through the stereo mixer. DLNA remains specific to Android 4.1.2. The disposable 4.3 copy skips the Sony StartupFlagV2 activity, which writes to the physical phone’s Trim Area partition. Keep each version in its own installation. Power off the current session before switching.

Bring your own firmware. The local Docker image includes the Android SDK. Sony firmware and user data stay on the host.

### WALKMAN-only installation

Importing an Xperia SP 4.1.2 or 4.3 system containing Sony’s `SemcMusic.apk` automatically adds two entries under **Firmware**. The standard installation stays selected after import. The WALKMAN profile gets a separate copy of the system partition, and the engine builds its reduced image on first boot. Each import creates a fresh pair. Existing profiles are left untouched.

For older installations that lack a WALKMAN entry, you can still run `docker compose exec engine python3 walkman.py /data/INSTALLATION_ID` once with the original installation ID.

Power off the current session, select **4.1.2 · 12.0.A.1.257 · WALKMAN** or **4.3 · 12.1.A.1.205 · WALKMAN** under **Firmware**, and press **Encender**. The copy has its own system image, user data and virtual SD card. A configured host microSD folder is still shared. The original installation stays intact.

Under **Controles**, choose **Sound Enhancement** to open Sony’s equalizer and Clear Bass through WALKMAN. If ClearAudio+ disables manual controls, turn it off in the player settings first.

The reduced image starts Sony Music directly, without Xperia Home, the setup wizard or bundled third-party apps. Android services still handle display, input, storage, audio and network access. Features that require removed apps, including DLNA and external sharing, are unavailable. This is a startup profile, not a kiosk lock.

## Requirements

- A Linux x86-64 host with Docker Engine, Docker Compose v2 with `--wait` support and permission to run Docker. The kernel must support Docker bridge networking and nftables in container network namespaces.
- For one session, plan for 4 CPU cores, 8 GB of host RAM and at least 20 GB of free disk space for the SDK, Docker images, firmware import and virtual disks. Allow extra space for additional installations and backups.
- Docker downloads and verifies the SDK and builds the frontend and ARM libraries. The client only needs a modern browser.
- Internet access for the initial build and SDK download. Review the [Android SDK license](https://developer.android.com/studio/terms) before building the local image.

Before deploying, [check the render device and group](#gpu-acceleration-on-linux). Both Compose files default to `/dev/dri/renderD128` and group `992`.

## Deploy from GitHub Container Registry

After reviewing and accepting the Android SDK terms, download [docker-compose.yml.example](docker-compose.yml.example) into a new directory. Edit the GPU settings directly under `services.engine` in this file. No source checkout, local build or `.env` file is required. To pin a published version, append its commit SHA as a tag to `x-defaults.image`. If the package is private, sign in with `docker login ghcr.io` using credentials with package read access.

```bash
docker compose -f docker-compose.yml.example up --wait
```

For other Compose commands in this guide, use `docker compose -f docker-compose.yml.example` in place of `docker compose` when keeping the example filename.

Open [the emulator](http://127.0.0.1:8180/) from the host, or `http://<host-ip>:8180/` from other devices on the LAN.

**For maintainers:** The Docker workflow publishes Linux AMD64 images tagged with `latest` and the full commit SHA after successful checks on pushes to `main`.

The `init` service is a one-shot container that creates `data/`, `config/`, `Firmware/` and the shared microSD directory on the host, then chowns `data/` and the microSD directory to UID/GID 1000. This step is required because Docker creates missing bind-mount host directories as root, while the engine runs unprivileged as UID 1000. Without it, firmware uploads fail inside the engine with `[Errno 13] Permission denied`. If you reuse a directory tree that Docker previously created as root, `init` repairs the ownership on the next `docker compose up --wait`.

The registry image includes the SDK installer. On first start, the `sdk` service downloads and verifies the SDK from Google, even if Android is configured for offline use. It exits successfully when ready. An existing API 16 cache is reused when adding API 18. The engine mounts the cached SDK volume read-only. Running `docker compose down -v` removes this cache. The phone's files remain in `./data`, which must be writable by UID 1000.

To update a registry deployment, power off Android, back up `data/`, then run `docker compose pull && docker compose up --wait`. Skip the local build steps below.

## Quick start from source

After reviewing and accepting the Android SDK terms, run this command from the project root. The default settings work without an `.env` file when the render node and group match your host.

```bash
docker compose up --build --wait
```

Open [the emulator](http://127.0.0.1:8180/). Compose builds the images, starts the services in the background and waits for the web API to reach the engine. Android stays off until you select an installation and click **Encender**.

During the build, Docker runs `scripts/setup-sdk.sh` in a separate stage. It downloads Google's Linux SDK Tools 25.2.5 and the ARMv7 system images for API 16 r06 and API 18 r05, checks all three SHA-256 digests and packages the SDK at `/sdk`. Docker can reuse this stage when you rebuild the app. Keep the resulting image local.

**Upgrading from a host SDK install?** Power off Android before rebuilding. Compose no longer mounts `./sdk`. The first build downloads a fresh copy and leaves your existing SDK and `data/` untouched.

The engine runs as UID/GID 1000 and needs write access to `data/`. If `data/` was created by Docker as root, firmware uploads fail with `[Errno 13] Permission denied`; fix it with `sudo chown -R 1000:1000 data`. If your host UID differs, grant access before starting Compose, for example with `sudo setfacl -m u:1000:rwx data` on Linux with ACL support. For rootless Docker, check the container UID mapping first.

| Task | Command |
| --- | --- |
| Start again without rebuilding | `docker compose up --wait` |
| Check service health | `docker compose ps` |
| Inspect startup failures | `docker compose logs --tail=80` |
| Stop after powering off Android | `docker compose down` |

## Optional configuration

The first three variables apply only to source builds with `docker-compose.yml`. Registry deployments use the [GPU settings in the example file](#gpu-acceleration-on-linux). The remaining variables are optional for both deployments and can be set in `.env` beside the Compose file. To apply changes, power off Android and run `docker compose down && docker compose up --wait`.

| Variable | Default | Effect |
| --- | --- | --- |
| `XPERIA_GPU` | `auto` | Initial renderer preference. Accepts `auto`, `vulkan`, `opengl` or `software`. |
| `XPERIA_RENDER_NODE` | `/dev/dri/renderD128` | Host render device passed only to the engine. |
| `XPERIA_RENDER_GID` | `992` | Numeric group ID of the host render device. |
| `XPERIA_CPUS` | `4` | Limits the engine's CPU quota. Lower it on hosts with fewer cores. |
| `XPERIA_OFFLINE` | `false` | Set to `true` to block Internet access and disable DLNA. |
| `XPERIA_SDCARD_DIR` | Unset | Set to a host directory such as `./microSD` to expose its files to Android in place of the virtual SD card. |
| `XPERIA_SDCARD_READ_ONLY` | `false` | Set to `true` to prevent Android apps from changing files in the shared directory. |
| `XPERIA_WEB_BIND` | `0.0.0.0` | Address the web UI binds to on the host. The default exposes port 8180 to the whole network without authentication; set it to `127.0.0.1` for local-only access. |
| `XPERIA_WEB_HOSTS` | `*` | Comma-separated Host headers the web UI accepts, wildcards allowed. The default accepts any host so the UI works from the LAN; set `localhost,127.0.0.1` to restore DNS-rebinding protection for a local-only deployment. |

Share only a dedicated folder. By default, apps with storage access can modify or delete files there. The folder is separate from the virtual disk and must be backed up separately.

## First boot and controls

1. Select an existing installation or import your own FTF, `system.sin` or uncompressed ext4 `system.img` using the browser. The local `Firmware/` directory is optional and, in the registry deployment, is mounted read-only at `/firmware` inside the engine. Files there are not imported automatically. The upload limit is 4 GiB per file. The SIN reader supports the v2 block format implemented in `backend/firmware.py`. Block hashes check integrity and do not authenticate the publisher.
2. Select the installation and click **Encender**. The first boot prepares an adapted system copy and Android's cache. Allow several minutes. Drag the lock screen up or down with the mouse or a finger. Hover over the display and use the mouse wheel to scroll vertically in either orientation. At boot, the emulator keeps Android awake on virtual AC power and sets the display timeout to its maximum to prevent idle dimming. The physical power button still turns the display off and back on.
3. Audio is enabled by default when a session starts. If the browser blocks autoplay until the page is interacted with, click anywhere or toggle **Audio** off and on. Try the volume buttons. The Android audio adapter sends stereo PCM to the browser. The SDK's `-no-audio` flag disables playback on the server.
4. Once Android has started, upload compatible APKs or MP3, WAV, OGG, FLAC, MP4, JPG, JPEG, PNG, M4A and 3GP files. Use up to 140 ASCII letters, digits, dots, hyphens or underscores per filename. APKs are installed with ADB. Media files are copied to the virtual SD card and sent to Android's media scanner.

The **Dispositivo** panel can be hidden entirely: tap its header to collapse the whole panel and a small tab on the right edge brings it back; the choice is remembered between visits. While the panel is hidden, the phone stage expands to the full window width. Select **Ajustar a la ventana** beside **Girar dispositivo** to resize Android's logical display as the browser window changes. The emulator scales small or oversized windows to keep controls usable within Android's display limits. For example, a 1920 × 1080 window uses 1440 × 810 in Android. The fitted view streams the full 720 × 1280 framebuffer (1280 × 720 when rotated) over WebSocket with full chroma resolution. The standard view uses 450 × 800 to save bandwidth. Larger windows still upscale the physical image. All viewers share one Android session, so only one tab can adjust its size at a time. Select **Restaurar vista**, press Esc or close that tab to restore 720 × 1280. Next to the fullscreen button, the frame toggle hides the phone bezels, physical keys and logo so the Android screen fills the stage; combined with **Pantalla completa** it gives an edge-to-edge view on a mobile device.

On Android 4.3, the first start after this update rebuilds the disposable system copy and ramdisk automatically. The emulator reads the Xperia home and lock screen defaults from the imported Sony theme and fills in missing images. It preserves existing user images, the original firmware and the virtual disks.

## Virtual Wi-Fi and Docker bridge

Android 4.1.2 and 4.3 connect to **Xperia-Bridge** at boot. Open **Settings → Wi-Fi** to see it. Android's Wi-Fi service manages the virtual station and obtains its address through DHCP. Apps see Wi-Fi even when the host uses Ethernet. The host's default route determines the physical connection. No wireless adapter, router password or host interface name is required. The station advertises one virtual SSID with simulated signal strength and link speed.

[View the Wi-Fi settings on the tested Xperia SP](docs/xperia-wifi.jpg)

Traffic flows through Goldfish's virtual Ethernet interface, emulator NAT, the network namespace shared by `engine` and `uplink`, and the Docker bridge. The phone typically gets `10.0.2.15/24`, gateway `10.0.2.2` and DNS `10.0.2.3`. It does not get a separate lease from your LAN router. See [Docker bridge networking](https://docs.docker.com/engine/network/drivers/bridge/) and [Android emulator networking](https://developer.android.com/studio/run/emulator-networking).

- The `uplink` service installs nftables rules inside its own namespace before the engine starts, then drops its capabilities. Never run `backend/network.sh` directly on the host.
- The policy permits public IPv4 web traffic on TCP 80/443 and DNS on UDP 53 to 1.1.1.1 and 8.8.8.8. It blocks private LAN ranges. Apps that need other protocols or networks that block these resolvers may have connectivity issues.
- By default the registry deployment binds the web interface to all host interfaces on port 8180, without authentication: anyone reachable on the network can control the phone and upload files. Only do this on a trusted LAN, or set `XPERIA_WEB_BIND=127.0.0.1` in `.env` to restrict access to the host and `XPERIA_WEB_HOSTS=localhost,127.0.0.1` to accept only local Host headers. Keep ADB and the emulator console private. Android 4.1.2 is obsolete. Avoid sensitive data, personal accounts and untrusted APKs.
- To disable Internet access, power off the phone, run `docker compose down`, then run `XPERIA_OFFLINE=true docker compose up --wait`. To persist this setting, put `XPERIA_OFFLINE=true` in a local `.env` file. Wi-Fi can remain associated without Internet access. To reconnect, remove the setting and run `docker compose down && docker compose up --wait`.

## GPU acceleration on Linux

Both Compose files grant only the engine access to one DRM render node. The engine starts a private headless Weston compositor and Xwayland display. It does not mount the host desktop or X11 socket.

### Registry deployment

Check the numeric group ID (GID) for the GPU you want to use. The example below uses `renderD128`. If you select another device, use its path in both the command and the host side of the mapping.

```bash
ls -l /dev/dri/renderD*
stat -c %g /dev/dri/renderD128
```

Edit only [docker-compose.yml.example](docker-compose.yml.example) under `services.engine`. Keep the rest of the service settings intact.

```yaml
    devices:
      - "/dev/dri/renderD128:/dev/dri/renderD128:rw"
    group_add:
      - "992"
    environment:
      XPERIA_GPU: auto
```

The left path selects the host GPU. Keep the right path fixed at `/dev/dri/renderD128` inside the container. Replace `992` with the number printed by `stat`. Linux distributions can assign different IDs to the same group name. `group_add` gives the unprivileged engine process that supplementary group so it can use the device's group permissions.

On a CPU-only host, remove the `devices` and `group_add` blocks and set `XPERIA_GPU: software`. Docker checks device paths before starting the engine. After editing an existing deployment, power off Android and run `docker compose -f docker-compose.yml.example up -d --wait`.

### Source builds

For `docker-compose.yml`, set `XPERIA_RENDER_NODE`, `XPERIA_RENDER_GID` and `XPERIA_GPU` in `.env` if the defaults need changing. On CPU-only hosts use `XPERIA_RENDER_NODE=/dev/null`, `XPERIA_RENDER_GID=1000` and `XPERIA_GPU=software`.

### Renderer selection

In the web UI, open **Dispositivo → Hardware y almacenamiento → Motor gráfico**. The emulator saves your selection separately for each installation in `graphics.conf` alongside the virtual disks. Changing it during a session leaves playback and the current renderer untouched. Choose **Reiniciar para aplicar** or power the device off and back on. **En uso** identifies the active renderer. Unavailable modes are disabled. Automatic selection prefers Vulkan, then OpenGL, then software.

`XPERIA_GPU` sets the initial preference and display setup. Keep `auto` to let the web UI use every supported renderer. Software selected in the UI uses CPU rendering on the existing private display.

| XPERIA_GPU | Behavior |
| --- | --- |
| `software` | Xvfb with the original Goldfish software profile. |
| `opengl` | Native Mesa OpenGL. A host GLX adapter uses unmapped windows for offscreen rendering to avoid missing read buffers on radeonsi. |
| `vulkan` | Mesa Zink translates the emulator's OpenGL calls to Vulkan. Android still uses OpenGL ES. |
| `auto` | Probe Zink, then native OpenGL, then fall back to software if display setup or both probes fail. |

Explicit GPU profiles fail at startup if hardware acceleration cannot be verified. Automatic selection checks the host renderer before starting Android. It cannot detect later guest failures.

With Android running, verify the guest renderer with `docker compose exec -T engine adb shell dumpsys SurfaceFlinger | grep '^GLES:'`. For a repeatable comparison, open the main Settings list at the top on a disposable instance, close browser clients, and run `docker compose exec -T engine python3 - < scripts/benchmark-gpu.py`. The script sends ten alternating scroll gestures, discards two warm-ups and reports medians for Android presentation rate, changed JPEG captures per second, engine CPU use (100% per core), and the 95th percentile of frame intervals. It requires cgroup v2. The capture thread wakes on XDamage events, scales the emulator surface with libyuv and compresses changed frames with TurboJPEG. Each client waits for the next update and skips stale frames when it falls behind. Static screens can show zero FPS. Network transport and browser decoding are outside this measurement.

### Renderer comparison before the video optimization

With the previous 20 FPS capture limit, one local run on a Radeon RX 6600 XT with Mesa 25.0.7, a four-core container quota, 1024 MiB guest RAM, a 720 × 1280 guest display and 450 × 800 JPEG capture produced the following medians. Each profile used separate copies of the user and SD disks. The guest system and ramdisk were mounted read-only. CPU includes the capture service and benchmark client.

| Renderer | Android FPS | Changed captures/s | Engine CPU | Frame interval p95 |
| --- | ---: | ---: | ---: | ---: |
| Software (llvmpipe) | 41.1 | 18.8 | 287% | 55.4 ms |
| OpenGL (radeonsi) | 37.4 | 19.7 | 116% | 50.0 ms |
| Vulkan (Zink on RADV) | 46.5 | 19.4 | 121% | 33.3 ms |

Vulkan was fastest for Settings scrolling. One Vulkan boot stopped responding to ADB and required a guest restart before measurement. The cause was not established. These results do not predict performance in games or on other GPUs.

## Optional DLNA discovery for WALKMAN

The emulator and Docker each use NAT. SSDP multicast from Android cannot reach the physical LAN directly. To opt in on a trusted network, power off the phone in the web interface, then run these commands on the **Linux host** with Python 3 and iproute2 installed.

```bash
python3 scripts/discover-dlna.py
docker compose down
docker compose up --wait
```

The script uses the host's multicast route to search for UPnP MediaServer and MediaRenderer devices. It accepts IPv4 responses from the local private subnet and checks that each HTTP description belongs to its sender and describes a media device. It saves up to 16 endpoints in the untracked file `config/dlna.conf`. Review the list before starting Compose. If the search finds nothing, it leaves the previous list in place.

Power on Android, wait for `DLNA relay ready` in `docker compose logs engine`, then open **WALKMAN → My music**. Allow a few seconds for the device tiles to appear. To check Sony's device list without playing media, run

```bash
docker compose exec -T engine adb shell content query --uri content://com.sonymobile.dlna.provider.cds/devices
```

The relay answers Android's SSDP searches from the saved list. It uses temporary guest addresses and routing rules, plus a small ARM process in `/data/local/tmp`. DLNA setup leaves the firmware and boot images untouched. No host listener or inbound LAN port is required. Each approved TCP address and port becomes reachable by **all guest apps**, including other services on that same port. Other private destinations stay blocked. Additional streaming ports, incoming event callbacks and casting to renderers may require further support.

Repeat the scan and recreate the containers when devices or DHCP leases change. To revoke access, power off Android, move `config/dlna.conf` outside the config directory and run `docker compose down && docker compose up --wait`. Offline mode also disables the relay and its firewall exceptions.

## Verify the installation

After the Sony lock screen or setup wizard appears, run `sh scripts/check-boot.sh 4.3` or `sh scripts/check-boot.sh 4.1.2` from the checkout. For a separate deployment, append the engine container name as the second argument. The check reads the Android version, API level, boot flag, boot animation status and focused window. It also checks that the core processes keep the same PIDs for 20 seconds.

For either Android version, run `sh scripts/check-wifi.sh`. This checks boot completion, association, DHCP, the active network and an HTTP request to example.com from Android. It requires online mode. To inspect each step separately, run

```bash
docker compose exec -T engine adb devices
docker compose exec -T engine adb shell getprop sys.boot_completed
docker compose exec -T engine adb shell dumpsys wifi | head -n 10
docker compose exec -T engine adb shell dumpsys connectivity | grep 'Active network'
docker compose exec -T engine adb shell curl -IsS --max-time 10 http://example.com/
```

Expect `1`, `ConnectedState`, `SSID: Xperia-Bridge`, a DHCP address, `Active network: WIFI` and an HTTP response. A successful HTTP check confirms DNS and web access. Older TLS libraries, certificates and browser engines can still prevent access to modern websites and discontinued services.

The first Android 4.3 boot can take several minutes while Dalvik optimizes the bundled applications. Check **Consola** for progress. Classic QEMU occasionally stops responding under load. If both the boot log and the display remain frozen, use **Reiniciar** to retry without resetting the disks.

If ADB is offline during startup, wait for Android to finish booting. If it stays offline, wake the screen, check the web diagnostics and inspect the latest `boot.log`. If you disabled Wi-Fi inside Android, turn it on again from Settings. For an unhealthy uplink, check nftables support and the service logs.

```bash
docker compose logs --tail=80 engine web uplink
docker compose exec -T engine adb reconnect
```

## Audio diagnostics

On C5303 builds `12.0.A.1.257` and `12.1.A.1.205`, both the standard and WALKMAN profiles connect virtual wired headphones at boot. This preserves bass frequencies filtered by Sony’s phone speaker processing and keeps the existing equalizer and Clear Bass settings.

Audio is enabled by default. On localhost or HTTPS the audio uses an AudioWorklet; over plain http on the LAN (where browsers hide AudioWorklet) it automatically falls back to a ScriptProcessorNode. The web service fans out stereo PCM over a dedicated WebSocket to each listening tab. Each stream buffers up to 11,264 frames (about 255 ms at 44.1 kHz) before starting playback, with an earlier start for short sounds. The player consumes one source frame per output frame. A slow guest can cause gaps. Open **Consola** to check buffer duration, underruns since activation and playback speed. An underrun counter of zero measures buffer continuity, not sound quality.

The engine defaults to a four-CPU quota. Set `XPERIA_CPUS` in `.env` before recreating the containers to change it. Run `node tests/pcm.cjs` to test the audio timing logic with silent blocks.

## Media controls

While WALKMAN plays, the frontend publishes the title, artist and playback state through the Media Session API. Supported browsers can show play, pause, previous, next and stop controls. Click or tap the page once if the browser blocks autoplay. The engine reads the WALKMAN notification and keeps the last title while a paused notification remains visible. A background worker matches the artist and title against Android MediaStore and publishes the current album's cached JPEG to the browser. In fitted mode the browser also compares the square cover against the visible WALKMAN preview and draws the higher-resolution artwork in its place when they match. This does not edit the track or Sony’s cache. Missing or ambiguous matches leave the original view unchanged. No external cover service is used. Muting the emulator or closing WALKMAN releases the session.

Web Audio sends the PCM mix directly to the speakers. Chromium did not expose system controls for a MediaStream-backed audio element in testing. A separate looping silent WAV maintains the media session during playback without adding a second copy of the guest audio. The live stream has no seekable timeline.

## Persistence, backups and updates

Each installation has its own `data/<id>/` directory with the original upload, SHA-256 metadata, extracted partitions, adapted `bridge-system.img`, boot ramdisk `gold.img`, persistent `user.img` and `sd.img`, and the latest `boot.log`. Power off Android from the web interface before making a backup or updating. Save and restore operate on both disks with Android stopped. There is one save slot per installation. Restoring overwrites current data. Factory reset removes both active disks.

```bash
docker compose down
# Back up data/ to a safe location before updating the project.
docker compose up --build --wait
```

After changes to the native adapters or ramdisk, move only `bridge-system.img` out of the stopped installation's directory to regenerate it on next boot. Keep `system.img` and both user disks. The SDK stays in the image. The `data/` bind mount survives `docker compose down` and image rebuilds.

## Architecture and limitations

- **Web** serves React, TypeScript and Vite through FastAPI and communicates with the engine over Unix sockets. If WebRTC cannot connect, video falls back to JPEG frames over WebSocket. The browser keeps two requests in flight to overlap decoding and delivery. It paints at most one frame per display refresh. Audio uses a dedicated WebSocket and Web Audio. Touch gestures go through the emulator console.
- **Engine** runs the ARMv7 Goldfish emulator, a private X display and ADB. `backend/adapt.py` uses debugfs on a copy of Sony's system partition. It adapts the SDK ramdisk, framework loading, graphics, audio and networking. The profiles use an emulated Cortex-A8 (4.1.2) or Cortex-A9 (4.3), 512–1024 MiB RAM, a 720 × 1280 display and a 512 MiB SD card. OpenGL ES translation can run on Mesa software rendering. Performance depends on host CPU speed.
- **Native adapters** in `native/` handle graphics buffers, stereo PCM and the station protocol expected by [Android API 16 WifiNative](https://android.googlesource.com/platform/frameworks/base/+/android-4.1.2_r1/wifi/java/android/net/wifi/WifiNative.java). Deep kernel suspend is disabled to keep the SD card and ADB available while the screen is off.
- **Compatibility** covers one running session at a time. Xperia Home, WALKMAN, Album and Movies opened on the C5303 with Android 4.1.2. C5302 and C5306 use the same profiles but have not been tested. The original Adreno 320, camera, cellular modem, device-specific sensors and full 8 GB storage are not reproduced. On Android 4.3, both standard and WALKMAN profiles use Sony’s `com.sonyericsson.illumination.service` for the light bar. The browser shows one color at a time, prioritizing notification patterns over music, button colors and the theme. Android 4.1.2 uses the seven stock themes and samples the cover tint from WALKMAN’s portrait Now Playing screen. Both versions use PCM levels for music brightness. Some widgets, codecs and apps may fail.
- **Development** uses Python 3.11+ for `python3 -m unittest discover tests` and Node 22 for `npm ci && npm run build`. GitHub Actions tests the `registry` target without the SDK on AMD64 and ARM64. The source deployment builds the final `local` target with the SDK. Booting Android requires the Linux AMD64 SDK executable.

## License

The project's original code is licensed under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`). Third-party components, the Android SDK and Sony firmware retain their respective licenses.
