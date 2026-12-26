# LED light bar and illumination service

[Documentation index](README.md) · [Audio](audio.md) · [Web interface](interface.md)

The visible light bar in the browser frame uses `.led.lit`. [main.tsx](../src/main.tsx) applies color, opacity and brightness to the design in [style.css](../src/style.css). Hiding the phone frame also hides the light bar.

## Android 4.3

1. [adapt.py](../backend/adapt.py) saves the SDK driver as `lights.sdk.so` and installs [lights.c](../native/lights.c) compiled as `lights.goldfish.so`. The ramdisk creates `/dev/sp-lights` at boot.
2. `com.sonyericsson.illumination.service` sends commands through `libLightsJni`. The adapter passes standard lights to the SDK driver and records each Sony channel in a separate temporary file.
3. [illumination.py](../backend/illumination.py) asks Sony’s receiver to resolve the current theme again at startup. It then polls the channels roughly every 250 ms. Each record includes color, flash mode, on and off times and a timestamp.
4. The browser shows one color at a time. When multiple commands are active, `sony_light()` applies the priorities below. The most recent command wins a tie.

| Priority | Files | Function |
| --- | --- | --- |
| 1, highest | `4`, `5`, `6` | Notification patterns. |
| 2 | `7` | Music color, with brightness driven by PCM samples. |
| 3 | `1`, `2` | Temporary button and RGB colors. |
| 4 | `3` | Persistent theme color. |

For example, `LED 4 0022bb44 1 400 600 12.345000000` describes a green pattern with 400 ms on and 600 ms off. A color value of `00000000` deactivates the channel. When a pattern ends, the highest-priority remaining channel becomes visible. Sony controls when the command ends.

## Android 4.1.2

The monitor identifies the theme from Sony’s resource link and checks which package owns audio illumination. For WALKMAN, it matches active AudioFlinger sessions to the player’s processes. When the Now Playing screen is visible, it samples the gradient below the seek bar. It retains that tint during the session and falls back to the theme when needed.

## From the engine to the light bar

The engine replaces `/ipc/illumination.json` atomically. State expires after 2.5 seconds. [web.py](../backend/web.py) adds the PCM level and artwork URL and sends a six-element array over `/ws/illumination`.

```json
["#22bb44", false, 0, "", "", [400, 600, "12.345000000"]]
```

The fields are color, music mode, audio level, track title, cover URL and pulse settings, in that order. The last field is `null` for steady illumination. The timestamp prevents repeated messages from restarting the same animation.

## Checking Android 4.3

```bash
docker compose exec -T engine adb shell 'cat /dev/sp-lights/*'
docker compose exec -T engine cat /ipc/illumination.json
```

The first command shows Sony’s channel records. The second shows the state selected by the monitor. Check channel 7 during playback and channel 3 when the theme returns. If both readings look correct, inspect `/ws/illumination` in the browser’s network tools.
