# Audio, WALKMAN and media controls

[Documentation index](README.md) · [WALKMAN profile](firmware.md) · [Light bar](illumination.md)

## Android output

WALKMAN sends sound to AudioFlinger, Android’s audio mixer. [adapt.py](../backend/adapt.py) checks the digest of Sony’s output library before installing the matching adapter. [audio.c](../native/audio.c) builds twice because the position of `open_output_stream` changes between versions. On Android 4.3, [audio_policy18.conf](../backend/audio_policy18.conf) routes playback through the stereo mixer available on Goldfish.

The adapter paces each stream using the guest’s monotonic clock and sends 16-bit stereo PCM samples at 44.1 kHz over UDP. [runtime_audio.py](../backend/runtime_audio.py) connects virtual wired headphones on C5303 builds `12.0.A.1.257` and `12.1.A.1.205`. This selects Sony’s headphone processing path and preserves bass and effect settings. On 4.1.2 it also checks whether active WALKMAN sessions have lost their effects after the media service restarts.

## Distribution and playback

[sound.py](../backend/sound.py) receives datagrams on local port `0x5253` and keeps up to 32 blocks. Each block sent to the gateway uses the following little-endian layout.

| Field | Size | Purpose |
| --- | --- | --- |
| Source port | 2 bytes | Identifies the audio stream. |
| Length | 2 bytes | Number of PCM bytes that follow. |
| Samples | Specified length | Signed left and right sample pairs. |

A single reader in [web.py](../backend/web.py) drains `/pcm` and copies blocks to queues for listeners and the LED monitor. A full queue drops its oldest entry so a slow tab cannot delay other listeners.

[stream.ts](../src/stream.ts) opens `/ws/audio`. On HTTPS or localhost it uses [AudioWorklet](../src/pcm-worklet.js) when available. [pcm-fallback.ts](../src/pcm-fallback.ts) uses ScriptProcessorNode when the browser does not expose AudioWorklet.

Each stream has its own circular buffer. The initial target is 11,264 frames, about 255 ms at 44.1 kHz. A short sound can start below that threshold once data stops arriving. The player consumes one frame per output frame, mixes concurrent streams and clamps the final amplitude. Gaps can occur if Android delivers samples too slowly.

## Track information, artwork and controls

[illumination.py](../backend/illumination.py) reads the WALKMAN notification. [artwork.py](../backend/artwork.py) looks for a unique artist and title match in MediaStore and validates the JPEG thumbnail. A track with an ambiguous match or no thumbnail can play normally without a cover.

[media.ts](../src/media.ts) publishes metadata through Media Session. A silent WAV keeps system controls available in supported browsers. Web Audio carries the audible stream. Play, pause, previous, next and stop actions map to Android media keys.

## Troubleshooting

- **Silence.** Check `packets` and `audible` in `/api/status`. The first counts accepted datagrams. The second reports whether any nonzero samples arrived in the last three seconds. If samples are arriving, check the tab, volume and autoplay permission.
- **Dropouts.** Inspect the buffer and gap counter in the console. The guest may be producing audio too slowly.
- **Weak bass.** Verify the build, headphone route and Sound Enhancement settings. The gap counter measures playback continuity and cannot measure frequency response.
