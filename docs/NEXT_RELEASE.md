# Notes for the next release

Include these changes alongside the current game update in the next release.
These are queued notes, not a complete description of that release's playable
scope. Follow [Windows build and release preparation](WINDOWS_BUILDS.md) when
packaging it.

## README for v0.9

- [ ] Mention the [Level 2 stones](DESERT_RECOVERY.md#quick-moves-across-the-stones)
      under [Other Quality of Life Improvements](../README.md#other-quality-of-life-improvements).
      Stones the Prince steps on now sink reliably even when he jumps while
      braking or takes another step as soon as he lands.

- [ ] Show the two built-in [CRT filters](DISPLAY.md) next to Original at
      the same picture size. Include a bright beach and a dark room to show
      the differences in the phosphor patterns, shadows and fine detail.

## Display settings

- **Alt+Shift+F** cycles the four built-in filters and up to two applied
  external presets. Add **Ctrl** to step backwards.
- Windows, Linux and macOS include [CRT Aperture and CRT Royale](SLANG.md)
  under **Display settings → External shader**. Both work offline with a
  compatible OpenGL driver. You can also load your own `.slangp` presets.
  Original stays the default.
- [ ] Run the [Windows ZIP check](WINDOWS_BUILDS.md#verify-the-zip) with
      `--require-shaders` on a GPU-equipped PC. Confirm both previews and
      switching back to Original. Keep `shaders/` and `licenses/Slang/`
      together in the ZIP. The library source is included there.
- [ ] Check the `shaders` results in all three Linux and macOS
      [package reports](LINUX_MACOS_BUILDS.md#building-locally). Confirm
      both presets render after extraction. Try a custom preset on each
      target and check that cancelling a preview keeps the current filter.

## Replay videos in v0.9

Validate **Ambient Effects** with the effects included in v0.9.
Temple Ambient Effects are planned for v1.0.

### Before publishing

- [ ] Follow the [encoder checklist](CLIP_ENCODER.md#release-checklist) to
      verify that the source ZIP matches all four game packages.
- [ ] Export a full recording and a short clip from a packaged build.
      Check the main track and the names of all installed soundtracks in
      a player. Try pausing, leaving the Hall and resuming in **Replays → Exports**.
- [ ] Attach **one** `FFmpeg-9.1-PoP2Mac-v0.9-source.zip` from the build
      artifact's `source/` folder alongside the four game downloads.
- [ ] Paste the note below into the GitHub release description and verify
      that the download link matches the attached ZIP.

### Text for the v0.9 release description

```markdown
**You only need the game package for your system.** It already includes [FFmpeg](https://ffmpeg.org/) 9.1 (LGPL 2.1 or later) for offline MP4 replay exports.

We provide the optional [FFmpeg source ZIP](https://github.com/Pessegos/prince-of-persia-2-macintosh-native/releases/download/v0.9/FFmpeg-9.1-PoP2Mac-v0.9-source.zip) for license compliance. It contains the matching FFmpeg, libvpx, Opus and Intel VPL sources, NVIDIA and AMD headers and build instructions.
```
