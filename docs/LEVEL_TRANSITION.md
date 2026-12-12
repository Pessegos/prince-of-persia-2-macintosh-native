# Level 1 To Level 2

Boarding no longer stops at a level-complete screen. The route now continues
through the ship's departure, the voyage cutscene and the beach arrival.

## Original Rules

- SEQS:59 finishes boarding and emits opcode -16. SEQS:215 holds invisible
  pose 0 while the ship continues moving.
- The harbor callback at 23:0a86–0a96 starts the end song as SEQS 59
  displays pose 149 in native room 19. GetEndSong (5:4e0c–4e42) selects
  song 32 for the rooftop environment. The exit waits for that playback
  to finish and uses the imported duration when audio is unavailable.
- CODE:2 6134-6168 waits for the end song and the current effect, with the
  original exemptions for effects 272, 17 and 192.
- CheckPlayNIS selects NIS 9. Its coordinator is CODE:15 0cf2-1620, using
  the 28000-range artwork and dialogue from NIS.rsrc, MIDI 28100/28101 and
  the original voice/effect resources. Playback uses 128 drawing, palette,
  timer, audio and wait operations from ending.json. Two original requests at
  15:1096 and 15:10f0 specify thunder resource 26005, but the live Macintosh
  Sound Manager starts it only once. The Windows importer and legacy-program
  loader retain the first start.
- The scene uses separate frame and story palettes. Its initial fade restores
  both; the voyage's first dialogue uses the original large capital T.
- LEVL:2001 starts level 2 in native room 2, tile 15, facing right. SetKidDefaults,
  CODE:2 5dba-5dca, chooses SEQS:124: poses 256-263 followed by idle pose 15.
  The final anchor is X=247 on the second floor.
- Desert CUST:4025 places the beach background and three floating-plank images
  with bottom-based coordinates. AnimDsrtPlanks/DrawDsrtPlanks, CODE:18
  0808-08b4, cycle six steps with two steps per image. GetObjShouldAnim,
  CODE:5 11e2, is a visibility gate, not a separate animation timer.
- DesertFunc, CODE:18 01ee-020a, checks `PrinceSndOn(51)` and queues wave
  sound 51 again when that specific cue finishes; unrelated effects do not
  suppress the repeat. The wave's resource loops its whole sample, so it
  finishes only when another sound cuts it; the port loops it with no gap
  between waves (see AUDIO_RECOVERY.md, Mixed Gameplay Effects).
- DesertFunc, CODE:18 0180-01d8, calls CycleColors at 17:06da every third
  update for palette ranges 222–228, 229–239 and 240–244. The shore and
  plank renderer retains those indices for the cycle. This animation runs
  with Ambient Effects disabled.
- DesertFunc, CODE:18 0334-0392, queues splash cue 56 in native room 3 once X
  reaches `0x30B` (779). It first checks `PrinceSndOn(56)`, then uses `Rnd(20)`
  to make the splash occasional while the cue is not playing. CutChar keeps the
  far-right shore in view while the Prince moves beyond the viewport, so the
  threshold is not a room-local X of 267.

The recovered scene calls control the cutscene timing. The port does not add
an artificial black-screen delay to imitate resource-loading time in an emulator.

## Runtime And Tests

The host reuses the intro player for the voyage, then constructs a fresh level
session and renderer. Maximum health carries forward; rooftop guards, harbor
state, checkpoints, pending commands and sprite caches do not. Skipping the
voyage reaches the same beach arrival, and pausing freezes playback and audio.

Dev Mode's Playback tab groups departure, stowaway, dream, storm and arrival
under `After Level 1`. Seeking creates the destination's own state. New Game
or seeking the opening demo from the beach returns to the level-1 renderer.

tests/test_level_ending.py covers the music/effect gate, scene fades and initial
capital, deterministic large/small time steps, departure animation, pause,
skip, health transfer, level-state isolation, the complete arrival pose chain,
shore audio and the development shortcuts. Synthetic scenery and transition
tests also run in CI without original assets.

The level-2 shore and stone puzzle lead to the level-3 entrance. Level 3 remains
limited to that first room; its later rooms, interactive objects, animated
cavern details and other far-shore interactions still need recovery.
