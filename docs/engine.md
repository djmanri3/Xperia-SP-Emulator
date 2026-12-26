# Engine, boot process and disks

[Documentation index](README.md) · [Firmware imports](firmware.md) · [Troubleshooting](testing.md)

## What happens at power-on

1. [worker.py](../backend/worker.py) validates the installation ID, serializes state changes and limits the requested RAM to 512–1024 MiB.
2. [engine.py](../backend/engine.py) checks for the SDK, the `emulator64-arm` executable and an x86-64 runtime. It locks `.lease` before using the disks.
3. If adapted files are missing, [adapt.py](../backend/adapt.py) rebuilds the ramdisk and modifies a copy of `system.img` with `debugfs`. On API 18, it also compares `.profile18` with `PROFILE18` to detect changes to the adaptation.
4. Goldfish boots with the SDK’s `kernel-qemu`, `gold.img` and `bridge-system.img`. The virtual display measures 720 × 1280 pixels. Goldfish’s built-in audio output is disabled because the [PCM adapter](audio.md) delivers sound to the browser.
5. `power_policy()` queries Android through ADB. When `sys.boot_completed` reaches `1`, it starts the LED monitor and audio setup, keeps the display awake and finishes configuring the network and storage.

On Android 4.3, [wallpaper.sh](../backend/wallpaper.sh) installs missing default wallpapers while preserving user images. `watch_timer()` checks the Goldfish console. If it times out and the emulator has installed the appropriate signal handler, the watchdog tries to restart its timer.

## Installation files

Each profile occupies `data/<id>/` on the host. The same directory appears as `/data/<id>/` inside `engine`.

| File | Purpose |
| --- | --- |
| `meta.json` | Identity, version, source and variant. |
| `original.*` and `system.img` | The archived upload in the standard profile and the base system used for adaptation. |
| `working.img` | Temporary copy used while preparing the system. |
| `bridge-system.img` and `gold.img` | Adapted system and ramdisk passed to the emulator. |
| `user.img` | Android apps and user data, initialized from the SDK. |
| `sd.img` | A 512 MiB virtual FAT card, created if missing. |
| `graphics.conf` and `boot.log` | Graphics preference and log from the most recent boot. |
| `saved/` | One local backup of the user and virtual SD disks. |

## Restart, save and restore

**Restart** stops the process and boots again with the same disks. **Save backup** copies `user.img` and `sd.img` into `saved/`, replacing the previous backup. **Restore backup** overwrites the active disks with those copies. **Factory reset** deletes both active disks so the engine can recreate them. Power off the phone before saving, restoring or resetting disks.

The local backup excludes the host microSD directory, firmware and Compose configuration. To move a complete installation, power off the session and back up `data/`, the configuration and any external directories you use.
