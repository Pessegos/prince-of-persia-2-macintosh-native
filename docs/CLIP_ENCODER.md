# MP4 video in the desktop downloads

Open a [replay](HALL_OF_FAME.md#export-clip) and press **E** to trim a clip.
For a complete recording, choose **Export → Range → Full run** for gameplay
or **Full + story** for the opening, the replay's cutscenes and, on
victory, the epilogue and credits.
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
supports it. When FFmpeg is unavailable, the game automatically offers
its built-in AVI writer for short clips with sound effects only.

## Story timing

For **Full + story**, the worker first restores the
[untimed level transitions](../pop2/clip_passages.py) in a private copy
of the run. It finds [story breaks](../pop2/ghost_story.py) on that clock
and [times each chapter](../pop2/clip_story.py) using the
local interpreter, the leading track's markers and the recorded entrance
state. The game clock stops for these pictures. The MP4 clock advances
at 60 ticks per second with 735 stereo samples per tick on each input
track. The final packet and audio priming use the combined duration.
The same filter processes both gameplay and scenes.

The window escape and beach arrival use the recorded opening lengths
and the local animation controllers. The ship and stairs wait for the
main track's exit song, counting the part already played during the climb.
As in the game, the next scene can start on the first ordinary update
after the song ends. Guards finish their approach to the dock, waves
move, flasks and torches animate, and gates can finish closing. The horse
leap cuts directly to the ride. The carpet and the final burn include
the completion frame.

The carpet, vision, horse and tower can leave a song playing. The mixer
continues at the next PCM sample across the film boundary, including the
port's short fade at the end of the horse ride. All tracks use the same
picture clock, with Macintosh timing when **Effects only** is first.
Each audio stream carries its own title and the `eng` language tag for
the shared English speech.

The introduction plays from the beginning of the original program,
including the title and the wait that joins it to the palace story.
The [credit player](../pop2/attract.py) follows its own page, dissolve
and fade timers. Its four pages follow the epilogue at the same replay
tick. The export fades the credits music with the final picture and
ends on black. Neither sequence changes replay playback or Hall times.

The worker retains transition poses, timings and sound cues. It draws
each chapter on demand and mixes short [audio windows](../pop2/clip_scene_audio.py)
from the installed WAVs.
If the chapter itself is unavailable, the job reports **Cutscene unavailable**
and leaves the destination alone. **Full run** still works without the films.

## Choosing a picture

The default MP4 uses **Original**, **4×**, **High** and **Auto**.
Audio starts with **Macintosh** music and game effects when installed.
Previous audio selections take precedence, including **Effects only**.
Choose **Compact** or **High** for a 4:2:0 movie. Each 2 × 2 square
shares colour samples and retains individual brightness samples.
Choose **Maximum** for the fine colour pattern of a CRT. It asks for
4:4:4, with a colour sample at every pixel. **Exports**
shows the actual device and colour format for the saved file. A player
that scales the image can soften the mask. Compare at the saved size.

Maximum tries NVIDIA H.264 in 4:4:4 where available, then a software
4:4:4 encoder. Source installs can use libx264. All packages include
VP9 profile 1 for software 4:4:4. Choosing **CPU** skips NVIDIA.
The filter and encoder both request 4:4:4. Before reporting success the
game reads the video sample description in the completed MP4 and checks
the H.264 or VP9 colour format.
If these attempts fail, the normal 4:2:0 choices remain available at
the highest quality setting. Maximum can take longer and needs a
compatible player. Full colour refers to chroma sampling. The BT.709
conversion and video compression can still change individual pixels.

**Filter** affects only the exported video. **Original** has no OpenGL
dependency. CRT Macintosh and CRT Arcade use the same offscreen renderer
as the game. [Slang](SLANG.md) presets run in a separate
process. The shipped shortcuts must match the verified build manifest.
A custom selection includes a private path in the job and a fingerprint
of the approved dependency tree. No path is saved in video preferences,
the video or a replay. The worker checks the tree before loading it. If
the filter cannot render the selected size, the job reports a failure
and keeps any previous file.

## Reading the size estimate

The **About** line estimates the finished MP4 in decimal MB or GB.
Leave some extra space. The exporter keeps an existing destination
until the replacement video is ready. Short clips, custom shaders and
a switch to a fallback encoder can give larger differences.

The [estimate](../pop2/clip_estimate.py) counts the recorded pictures
and room visits inside the selection. It samples up to 32 pairs of
poses per level to distinguish action from long pauses. Changing video
options reuses these counts without starting a renderer or testing a
device. Each audio track contributes to the total.

**Full + story** adds the recorded entrances, estimated exit waits and
the chapters reached by this run. Picture and sound costs are separate.
A fade can change every pixel in a short time. A long spoken passage
can hold the same picture. The first soundtrack determines the waits.

The picture costs come from video packet sizes across the campaign.
To recalibrate after an encoder change, measure keyframes, ordinary
pictures and room cuts separately across the three scales and qualities.
Compare chapter totals with the same scenes at 4× Royale Maximum,
then check complete exports on another recording. Use the actual file
length in bytes divided by 1,000,000 for MB. The rate budgets used by
AMF and VideoToolbox are independent of this estimate.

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

The game streams timed pictures and signed 16-bit stereo PCM mixes
in a private Matroska pipe. Each pose has a timestamp and a duration on
the 60 Hz game clock. A nominal 12 Hz rate lets system encoders initialise
even with a single picture. One writer sends up to four native pictures
or two filtered pictures in order while the next frames are drawn. Audio
is mixed in short windows. Neither buffer grows with the duration.

Original sends native BGR for nearest-neighbour scaling in FFmpeg.
Filters render the visible 510 × 384 raster at the requested multiple.
The [GPU pass](../pop2/clip_planes.py) adds the black margins afterwards
to reach a multiple of 512 × 384. It packs limited-range BT.709 directly
as I420 or I444. In I420, paired rows and horizontal weights of 1, 2, 2, 1
divided by six suppress two- and three-column mask patterns before
reducing the chroma resolution. Brightness stays at full resolution.
In I444 the pass retains every colour sample. A trimmed clip starts
at the same shader frame number as the corresponding pose in Full run.

The Matroska pipe labels Original as full-range RGB and the filtered
pictures as limited-range BT.709 YUV. This keeps the MP4 colour tags
correct even when FFmpeg passes the prepared frames through without
scaling them. The helper writes the selected main track first and marks
it as the default. Each audio stream
has both a handler name and a QuickTime title, which mpv uses in its menu.
Only file and pipe protocols are enabled.
No player, probe, network protocols, screen recording or game assets are
included in the helper. Only selected, locally imported audio is mixed.
It writes into a temporary directory, so an unsuccessful
export cannot overwrite an existing clip.

For 4:2:0, **Auto** measures throughput after the first 32 pictures of a
short synthetic sequence at the selected resolution and quality. This
probe runs independently of the filter and never loads a custom shader. It avoids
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
encoder and verifies the portable VP9/Opus path with native frames and
both final-size pixel layouts. The Windows test removes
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
