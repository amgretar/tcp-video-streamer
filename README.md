# TCP Video Streamer

> [!WARNING]
> **Use at your own risk! You may lose video contact with drone, lose the drone, or cause an accident!**

**[Download TCP Video Streamer 3.0.3 for Windows x64 (ZIP, 45.4 MB)](https://github.com/amgretar/tcp-video-streamer/releases/download/Initial_release/TCP.Video.Streamer.3.0.3.zip)**

Windows x64 viewer for DJI Goggles 3. Version 3.0.3 supports Visor Native USB, Custom TCP and DJI Standard Wi-Fi. The USB profile can combine native HEVC video with symbols from the shared feed. Image adjustments affect the Diagnostics view only.

## Running the viewer

Use the complete TCP.Video.Streamer.3.0.3.zip distribution for playback. Extract into a writable folder and follow the [quick start](quickstart.md). Keep the aircraft disarmed during setup.

## Working with this snapshot

This repository contains application source, shader sources and bundles, artwork, stock LUTs and documentation. The launcher executable, bundled Python runtime, packages and matched GPU DLL are supplied separately in the Windows distribution. A checkout alone cannot run the viewer.

For development, use a separate extracted copy of the matching distribution and overlay the tracked files there. Preserve the original release and its settings. See the [programmer's guide](programmers_guide.md) and [native build notes](_app/native/BUILD.txt). Historical workspace checks referenced in the guide are outside this snapshot.
