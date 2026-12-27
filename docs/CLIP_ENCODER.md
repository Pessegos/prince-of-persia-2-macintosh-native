# MP4 video in the desktop downloads

Open a [replay](HALL_OF_FAME.md#export-clip) and press **E** to trim a clip
or choose **Export → Full run** to save the complete recording.
The Windows, Linux and macOS packages include a small, separate FFmpeg
executable. No setup or network access is required for export. The game
never searches the current directory or a replay for executables.
In a source checkout only, the previous system FFmpeg option remains
available through absolute directories on `PATH`.

| Download | Hardware candidates | Software alternatives |
| --- | --- | --- |
| Windows x64 | NVENC, Quick Sync or AMF H.264 with AAC | Media Foundation H.264/AAC, then VP9/Opus |
| macOS Intel and Apple silicon | VideoToolbox H.264 and AudioToolbox AAC | Software VideoToolbox, then VP9/Opus |
| Linux x86_64 and Steam Deck | NVENC or AMF H.264 with Opus | VP9 and Opus |

Availability depends on the local operating system, device, driver and
resolution. Some players accept only certain codecs inside an MP4 file.
[VP9 in MP4](https://www.webmproject.org/vp9/mp4/) requires a player that
supports it. AVI export uses the game's own writer on all platforms.

## Release checklist

1. Build the [Windows](WINDOWS_BUILDS.md) and [Linux and macOS](LINUX_MACOS_BUILDS.md)
   packages from the same commit and version label. Extract each Actions
   artifact. Keep the game archives intact.
2. Each artifact has a `source/` directory. Check that the encoder ZIPs
   have the same SHA-256 digest and match `ffmpeg.source_sha256` in the
   corresponding games' `BUILD-INFO.json`. A console build also prints the
   name and digest. Stop if the digests differ.
3. Attach **one** `FFmpeg-9.1-PoP2Mac-<tag>-source.zip` to the **same**
   GitHub release as the game downloads. Keep its exact filename. Mention
   FFmpeg under LGPL 2.1 or later and link to this attachment in the release
   notes. Verify the source download before publishing. Retain it as long as
   the corresponding binaries are offered. GitHub's automatic project
   source downloads omit the upstream sources.
4. Keep `licenses/FFmpeg/` in every game package. Mirror sites must also
   offer equivalent access to the matching sources. Include the source ZIP
   with offline distributions. Players do not need to extract the source
   ZIP to use the game.

## Rebuilding and verifying

The [packager](../tools/build_ffmpeg.py) checks SHA-256 before building
and caches all the original archives under `rendered/ffmpeg/`. It verifies
the cache again before reuse. The source ZIP contains those same archives,
an internal checksum list, [instructions](../distribution/FFmpeg.txt) and
the actual [build script](../tools/build_ffmpeg.sh). To reproduce the
helper offline with the build tools installed, extract the ZIP in an empty
directory without spaces, enter `FFmpeg-source`, then run

```sh
sha256sum -c SHA256SUMS     # macOS can use shasum -a 256 -c SHA256SUMS
sh build_ffmpeg.sh
```

The result is `ffmpeg-9.1/ffmpeg` or `ffmpeg-9.1/ffmpeg.exe`. Compiler
versions can affect the executable. The digest in `ffmpeg.built_sha256`
is measured before PyInstaller processes and signs the macOS binary.
The source archive is independent of CPU and OS.

The upstream inputs are unmodified.

- [FFmpeg 9.1](https://ffmpeg.org/download.html) from the official release
  archive. The detached signature was checked against the published
  release key `FCF986EA15E6E293A5644F10B4322F04D67658D8` when pinning it.
- [libvpx 1.17.0](https://github.com/webmproject/libvpx/tree/v1.17.0)
  from the WebM Project mirror. The tag points to
  [6df3ec34 upstream](https://chromium.googlesource.com/webm/libvpx/+/6df3ec34557879fff673706f4a1d9fbd0f3a6f0e).
- [Opus 1.6.1](https://opus-codec.org/downloads/) from Xiph's release mirrors.
- [NV Codec headers n12.1.14.1](https://github.com/FFmpeg/nv-codec-headers/tree/n12.1.14.1).
- [AMF headers 1.5.3](https://packages.msys2.org/package/mingw-w64-x86_64-amf-headers) from MSYS2. Only source headers and the license are extracted.
- [Intel VPL v2.15.0](https://github.com/intel/libvpl/tree/v2.15.0). The Windows build uses its dispatcher.

The game streams timed BGR pictures and signed 16-bit stereo PCM mixes
in a private Matroska pipe. Each pose has a timestamp and a duration on
the 60 Hz game clock. A nominal 12 Hz rate lets system encoders initialise
even with a single picture. One writer sends up to four pictures in order
while the next frames are drawn. Audio is mixed in short windows. Neither
buffer grows with the length of a recording.
The helper uses nearest-neighbour scaling and
tags the same BT.709 matrix it uses for the colour conversion. It writes
the selected main track first and marks it as the default. Each audio stream
has both a handler name and a QuickTime title, which mpv uses in its menu.
Only file and pipe protocols are enabled.
No player, probe, network protocols, screen recording or game assets are
included in the helper. Only selected, locally imported audio is mixed.
It writes into a temporary directory, so an unsuccessful
export cannot overwrite an existing clip.

**Auto** measures throughput after the first 32 pictures of a short
synthetic sequence, with the selected resolution and quality. This avoids
choosing a slower integrated GPU just because its driver starts sooner.
If the best GPU handles fewer than 200 pictures per second, Auto also
tries the primary CPU encoder for up to three seconds. It favours the CPU
only when its throughput is over 25% higher. Otherwise the game can keep
more CPU time. The result is cached for up to a week per binary and preset.
If an encoder becomes unavailable the job can restart with another device
or the CPU. **CPU** skips hardware probes. **GPU** still tries hardware
if an earlier automatic check found none. The export worker runs below
normal priority and yields extra time while the game is active.

The package build checks the executable's reported license, version, protocols
and encoders. In a fresh package, `--smoke-test` checks the background renderer's
Tk libraries, replay reader and communication with the game. With imported
assets it also loads the playfield painter and its combat data. It writes temporary clips
from generated frames and a click. Its report lists the available system
encoder and verifies the portable VP9/Opus path. The Windows test removes
external tools from `PATH`. No original game data is needed.

## Redistribution scope

FFmpeg is a standalone program under [LGPL 2.1 or later](https://opensource.org/license/lgpl-2-1).
The port invokes the command line and remains under its own MIT license.
The helper is built without GPL or nonfree options. The build includes
the BSD-licensed [libvpx](https://www.webmproject.org/license/software/)
and [Opus](https://opus-codec.org/license/) libraries. The corresponding
source and build instructions are offered together under the same conditions
as the binaries, following sections 4 and 6 of the LGPL. See also the
[third-party notices](../THIRD_PARTY_NOTICES.md).

The build uses [Windows](https://learn.microsoft.com/en-us/windows/win32/medfound/h-264-video-encoder)
and [Apple](https://developer.apple.com/documentation/videotoolbox)
system interfaces where available. It does not redistribute those system
components or x264. Software licenses and patent rights are separate.
See [FFmpeg's legal notes](https://ffmpeg.org/legal.html), the
[WebM patent grant](https://www.webmproject.org/license/additional/) and
[Opus terms](https://opus-codec.org/license/). Third parties may also assert
patents, for example [Sisvel's VP9 device program](https://www.sisvel.com/licensing-programmes/audio-and-video-coding-decoding/video-coding-platform).
This checklist addresses source and binary license obligations. It cannot
establish patent clearance in every territory or rights to original game
material.
