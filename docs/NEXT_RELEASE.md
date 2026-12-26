# Notes for the next release

Include these changes alongside the current game update in the next release.
These are queued notes, not a complete description of that release's playable
scope. Follow [Windows build and release preparation](WINDOWS_BUILDS.md) when
packaging it.

## Replay clips

The desktop downloads now export MP4 clips offline with no separate
installation. Each uses a small build of [FFmpeg](https://ffmpeg.org/)
under LGPL 2.1 or later.

Attach **one** `FFmpeg-9.1-PoP2Mac-<tag>-source.zip` from the build
artifact's `source/` folder to the same release as the four game downloads.
Link it from the release notes as the matching FFmpeg, libvpx and Opus
source and build instructions. Players only need the game for their
system. Follow the [release checklist](CLIP_ENCODER.md#release-checklist).
