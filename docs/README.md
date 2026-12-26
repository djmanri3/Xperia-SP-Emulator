# How the Xperia SP emulator works

The browser displays and controls an Android session running on a Linux server. The imported firmware supplies Sony’s system and apps. The Android SDK provides the kernel and the virtual Goldfish board. The project supplies adapters that let Sony’s software use the virtual hardware.

For installation instructions, see the [main README](../README.md). To follow a feature through the code or investigate a problem, start with the guide that covers it.

| Question | Guide |
| --- | --- |
| What runs in Docker and how do the processes communicate? | [Architecture and containers](architecture.md) |
| What does the importer extract and how does it create WALKMAN profiles? | [Firmware and profiles](firmware.md) |
| What changes when I start, restart or restore a phone? | [Engine, boot process and disks](engine.md) |
| How do gestures and commands reach Android? | [Web interface, API and controls](interface.md) |
| How does the server render and stream the screen? | [Graphics and video](video.md) |
| How does sound travel from WALKMAN to the speakers? | [Audio and playback](audio.md) |
| What controls the light bar’s color and brightness? | [LED illumination](illumination.md) |
| How does Android access the internet, DLNA devices and the microSD folder? | [Networking and shared storage](network.md) |
| What gets built and how can I test it? | [Builds, tests and troubleshooting](testing.md) |

## A typical session

1. You import a compatible FTF. The server reads the Sony system and registers an installation. If it finds WALKMAN, it creates a second, independent entry.
2. You press **Power on**. The engine prepares an adapted copy of the selected system and launches Android. Only one session can run at a time.
3. You tap **Play**. The browser sends the touch coordinates to Android, which delivers the gesture to the app and processes the audio.
4. Video, sound and illumination return over separate channels. Music can keep playing while the image is frozen, and the light bar can react even if the browser blocks audio playback.
5. You power off the phone. The profile’s disks remain in `data/`. An external microSD folder keeps its own files and can be shared across profiles.
