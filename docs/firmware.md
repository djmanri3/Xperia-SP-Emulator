# Firmware imports and WALKMAN profiles

[Documentation index](README.md) · [Engine and disks](engine.md)

## From upload to the firmware selector

[worker.py](../backend/worker.py) streams the body of `POST /api/upload?kind=firmware&name=…` to a temporary file. It accepts one upload at a time and limits each file to 4 GiB. [firmware.py](../backend/firmware.py) stages the installation in a temporary directory under `/data`, saves a read-only copy of the upload and calculates its SHA-256 digest.

| Input | Processing |
| --- | --- |
| `.ftf` | Opens the ZIP archive, reads the manifest and extracts recognized system, kernel, user data, cache and FOTA kernel partitions. |
| `.sin` | Reconstructs an uncompressed SIN v2 partition. The filename `system.sin` identifies the system partition. |
| `.img` | Treats the upload as an uncompressed ext4 system image. The archived copy and `system.img` are hard links to the same file. |

`unsin()` checks sizes, offsets, overlaps and the SHA-256 digest of each block. `props()` reads `/build.prop` with `debugfs` to identify the model, Android version, build and board. A standalone partition can be extracted even if it lacks the system required to boot.

## Selecting a boot profile

The importer recognizes the C5302, C5303 and C5306. Both tested builds are for the C5303.

| Android | SDK | Tested build |
| --- | --- | --- |
| 4.1.2 | API 16 | `12.0.A.1.257` |
| 4.3 | API 18 | `12.1.A.1.205` |

If the model and version match a profile and `/app/SemcMusic.apk` exists, `stage_walkman()` assigns a second ID, copies `system.img` and writes `variant=walkman` and `sourceId` to the second `meta.json`. The response includes `walkmanId`. Each import creates fresh entries. The interface keeps the standard installation selected.

## What the WALKMAN profile keeps

On first boot, [adapt.py](../backend/adapt.py) runs `trim_walkman()` on the working copy. It retains Music, Sound Enhancement, media providers, SystemUI and other required services. Android 4.3 also keeps `SemcIlluminationSetting`, which provides the music illumination setting.

[walkman.sh](../backend/walkman.sh) waits for SystemUI, marks device setup as complete when the `settings` tool is available and opens `MusicActivity`. This gives Android a first window without Xperia Home. Android services keep running. Features that depend on removed apps, including DLNA, are unavailable in the reduced profile.

**Sound Enhancement** calls [walkman.py](../backend/walkman.py). It opens Music settings, inspects the accessibility tree and taps the center of the enabled preference. If ClearAudio+ disables manual equalizer controls, turn it off in WALKMAN.

## Older installations

If the reduced profile is missing, find the standard installation’s `id` in `/api/status`. Replace `ORIGINAL_ID` below and run the command once.

```bash
docker compose exec engine python3 walkman.py /data/ORIGINAL_ID
```

This manual path prepares the adapted image before publishing the new directory. It leaves user data and songs on the existing installation’s virtual disks. Both profiles can access the same [external microSD folder](network.md).
