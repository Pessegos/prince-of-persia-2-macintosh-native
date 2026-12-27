# Cutscene Viewer

The F1 menu lists Cutscene Viewer with Alt+C, also available from gameplay.
The F3 tools open a developer version with every chapter available, independently
of recorded story progress. It uses the same covers and isolated replay, but
does not add unlocks, save the collection or change the campaign. Returning to
F1 or opening Alt+C restores the normal progress restrictions, even after
replaying a later chapter through the developer viewer. Its title includes
"Dev Tools" so the two entry modes can be distinguished. The local responsive
sketch uses the full window for this page: six previews fit in two rows of
three at 4:3 and 16:9, while wider windows fit more columns (four at 2560x1080).
The header contains only the title; there are no Back or Play buttons.
Chapter names sit immediately below their images; the duplicate selected-title
footer and large control row are removed.

The wheel (including fractional touchpad deltas), side arrows and scrollbar
move both rows horizontally without snapping to cards or pages; dragging moves
them directly. Chapters fill each column top-to-bottom before continuing to
the right, keeping the two-row strip dense when later chapters come into view. Left/Right and Up/Down follow the grid and
reveal the selection when necessary; Home/End select the first/last chapter.
One click on an unlocked card selects it and starts it, on release; a locked
card is only selected. A drag, scrolling, leaving the canvas or losing focus
clears the pending click, so browsing cannot accidentally start a film. For
half a second after a film starts a further click is ignored, so that a double
click made out of habit does not pause it at once. Arrow keys and Tab also
navigate the cards; Enter remains available without an on-screen key legend.
Escape returns to the F1 menu. Locked chapters show a numbered card whose
picture is the chapter's own cover reduced to sixteen columns of darkened
blocks: its colours, nothing that can be recognised. Their story title is not
drawn. A chapter unlocked by playing it since the viewer was last open is
selected when the viewer opens and, after a short wait, resolves out of those
blocks through sixteen finer stages, like a console's mosaic fade (under a
second); its title appears halfway. As it starts to resolve the menu's
`reveal` sound plays (docs/AUDIO_RECOVERY.md). When the cover is whole the
card's border glows for a second and a half, at its ordinary thickness: it
fades up to bright, then cools to the accent colour. During the first second a
hard-edged band of light, with a thin one behind it, crosses the cover from
left to right, leaning like a reflection on glass.

The whole reveal moves in whole frames, fifteen a second, one stage of blocks a
frame, and nothing is blended between frames, as an old game animates. Other
paces were tried and rejected by the user: eight stages at nine frames a
second looked choppy; stages dissolving into each other at the display's
rate, and then twenty whole frames a second, looked too smooth to belong to
this game.

A chapter is unlocked as it begins, and revealed the next time the viewer
opens. A new game starts with every chapter locked, the opening's three too
(at first they were open from the start). The opening is one program in three
chapters, and each of them unlocks as it begins: the first with the
introduction, the title screen when it appears, the palace escape when it
starts (the first version unlocked all three as the introduction began).
Skipping the introduction unlocks the chapters it passes over. A loaded save
always has all three, since a campaign is saved after its introduction. Chapters
restored from a save are visible as soon as the viewer opens. Loading a save or
starting a new game clears any reveals from the previous campaign. Unlocking
each scene only once it had ended was tried and rejected: the happy ending,
the last scene, would then appear only in the game that follows it. Chapters revealed
together, one after another, share one sound.

Only the revealing card is redrawn, and only when it reaches its next frame:
`CutsceneGallery.refresh_reveal` paints that card into the cached grid in
place. A card scrolled out of sight waits until it comes into view or
settles. The page and the shelf are not rebuilt. Every card's border is drawn
last, over its picture and its title band. A frame starts from a copy of the
card's face (background, title band and caption, drawn once for each of
"Chapter N" and the title) and adds the veil or cover, the dissolving title
below it, the light and the border, all in RGB. While a card resolves, the
presenter shows its frames in a small Tk photo of its own over the strip;
when it settles, the card is copied into the strip's retained photo once and
the small photo removed. Tk rescans a whole photo whenever any part of it
changes, so copying every frame into the wide strip photo cost several times
the card itself. With ten chapters revealed at 3440x1440 the reveal used to
need more processor time than it had (about 1.15 s a second at its busiest,
offscreen); it now needs about 0.4 s, with the same pixels.
Chapters admitted from a loaded save, and the developer viewer, do not animate.
The unlocks are kept in each saved game, and developer level or room jumps
never unlock a chapter, so a chapter already seen in the loaded game is not
revealed again by replaying its level. In the developer viewer, R shows the
selected chapter's reveal again, sound included, without changing anything.
The page takes the level's menu theme (docs/MENU_THEMES.md).

The catalog in `pop2/cutscenes.py` includes The Young Lovers, The Title Screen and The Palace
Escape from the opening, voyage after level 1,
discovery after level 3, The Mother's Warning in level 4,
carpet flight after level 5, The Mother's Vision in
level 8, the horse ride after level 9, the flight after level 13, The Final
Battle (Jaffar's spell, NIS 5, in level 14) and Happily Ever After? (NIS 11 after
Jaffar falls). These are port chapter labels. All twelve covers use the
user's chosen crops (`pop2/cutscene_covers.py`).

Chapter 6 unlocks when the first tree scene begins
(`tree-1.json`). This happens on the first restart of level 4 or on the
way to level 5 if the Prince made it through without restarting. The cover
shows the whole garden at 4.5 seconds, with the leaves falling. Replaying
the warning leaves the campaign clock and any pending level change alone.
Later tree reminders, time expiry, the gameplay demo and attract credits
stay outside the collection.

## Collection and existing saves

Happily Ever After? unlocks like the others, when NIS 11 starts: Alt+C during the
ending or the Hall of Fame reveals it. After the victory the presentation
starts a fresh game (level 1, full clock, no current save) that keeps the
finished campaign's chapters (a port New Game+); a reveal not yet shown waits
for the next Alt+C. New Game or loading another save leaves that collection,
and a pending reveal it does not contain is dropped.

Chapters unlock when the game actually starts their scene. Finishing or
watching every frame is not required. Every chapter is a mandatory scene, so a
scene seen in play also unlocks the chapters before it: in a normal campaign
they are already there, and the collection stays one story in order. Collection
reads retain a chronological prefix; an isolated saved key such as the horse
without the earlier chapters is ignored. New Game starts with all chapters
locked until the introduction plays or is skipped.

An F3 room/level warp unlocks nothing by itself, but a scene played after it
counts (the user asked for progress to work with the Dev Tools too): warping
to level 9 and riding to the temple unlocks the horse and every chapter before
it, and the viewer reveals them. A save made afterwards keeps them. A retained
developer playback seek still suspends collection updates until a new game or
a validated campaign save is loaded. Gallery browsing and replays never unlock
chapters.

The current collection lives in memory and is saved as a short `cutscenes` list
inside each `.pop2save` when Save succeeds. Loading another save replaces the
collection with that save's list; progress gained since the last Save remains
in memory until the next Save. Scene starts and gallery browsing do no disk I/O.
The old global `cutscenes.json` is left untouched but is no longer read, since
its chapters cannot reliably be attributed to any one save. The existing
atomic save writer protects the updated file.

Campaign save version 2 adds an optional, validated `cutscenes` field. Loading
a save with a chapter list restores the warning before checking the chapter
order if the story clock has started or the list includes the carpet. This
preserves later chapters in older saves, even after victory resets the clock.
In those cases the writer omits the redundant `tree1` key so earlier builds
can still read the list. An explicit key preserves the warning when neither
clue is present.

Loading a validated older save without a list admits
earlier mandatory chapters according to the catalog's completed-level
thresholds. A level 4 save also admits the warning if its clock has started.
A level 8 save can also admit the vision from its existing throne
flags. A level 13 save does not imply the subsequent tower flight was seen.
A developer warp alone is not used as evidence of campaign progress.

## Presentation and opening boundaries

The grid renders directly at the menu viewport resolution. A shared UI
viewport/mouse transform lets this page use wide windows independently of the
game's fitted 510x384 viewport. Text, icons and margins use one uniform scale;
extra width changes card layout rather than stretching them. Taller windows
retain a minimum 510:384 UI aspect. Windows' proportional sizing constraint is
suspended while browsing this page, so it can also be resized horizontally.
Other menus retain their existing layouts during this local design review.

Chapter covers use a 16:9 area. Their exact scene moments and crop
rectangles are recorded in `pop2/cutscene_covers.py`,
so imported original resources reconstruct the covers without shipping original
artwork or depending on private PNG paths. The updated title crop also fills
the 16:9 image area. An exact 8x intermediate retains the
fractional native-pixel boundaries of the supplied crops; the source preview is
then cached at 1024x576. No generated detail or changes to story playback are
introduced. Locked cards use these same covers under the mosaic. The
separate cover-cache namespace prevents reuse of the earlier temporary
screenshots. The covers are kept in
`assets/.developer-cache/cutscene-covers-v1-N.zip` under the same content
fingerprint as the F3 maps (imported resources/programs and Python code, or the
build's identity in a release), so every update or import makes them stale.
With the earlier eleven chapters, drawing all covers again took 2-3 s on
the viewer's first opening at 3440x1440. The low-priority process the game
starts at launch (`start_map_warmup`, `warm_preview_caches`) now draws
the stale covers first, then the maps. `pop2/cutscene_covers.py` holds
the covers' provider and does not import
Tk, which the release's signed worker Python lacks. A viewer opened before that
process has finished draws the missing covers itself, as before. The story
programs share NIS.rsrc's decoded shapes (`pop2.intro.story_shape`), so each
of them no longer decodes them again.
The story films and the game still render at their original proportions, with
bars where needed. The paused game behind the panel is centered and fitted too.

Card surfaces, the complete two-row strip and the static frame are prepared
and cached before scrolling. Interactive animation moves the retained strip
inside a clipped child Tk canvas and updates the small scrollbar patch;
it does not copy the whole image, load assets, draw fonts or resize thumbnails
on each frame. The full PIL renderer remains the reference for captures.
Unlocked source previews are warmed before browsing. Locked previews are never
requested. The fitted covers, cards and text are kept on the scene for the
viewer's next opening (their keys name the size, scale and theme), so
reopening it does not resample every cover again. While F1 or Developer Tools
are shown, `pop2/menu_warmup.py` reads the covers and fits them to the cards in
small steps (`card_steps`; dev tools: `schedule_dev_warmup`), so the first
opening from dev tools takes about 0.13 s at 3440x1440 instead of 0.34 s. Alt+C
from gameplay still prepares them on opening (about 0.4 s there). UI screenshots use direct rendering at their capture size, keeping
the menu's current aspect. A private gallery copy prevents export geometry from
changing live hit boxes, selection, hover or dragging. Ordinary game screenshots
keep their existing native crop and integer scaling.

The viewer keeps a retained Tk photo in both windowed and fullscreen modes.
Tk therefore owns redisplay after hover highlights, cursor changes, exposure
or resizing. Direct Windows bitmap painting is reserved for its existing live
fullscreen gameplay path; it must not be used for this interactive menu, where
a later Tk redraw could erase it and leave a black canvas. The viewer reuses
its static photo and a separate retained photo of the prepared strip. The
child canvas clips the moving photo, so scrolling changes an item coordinate
rather than uploading the visible strip's pixels each time. Pointer events
from that child retain the parent viewport coordinates and input bindings.
Both photos are opaque RGB after composition. Selection and static frame
changes refresh the full frame; screenshot notices temporarily use that full
renderer to preserve their overlay order. Replay, menu close and destruction
dispose of the child viewport.
Hover uses four retained border rectangles over the cached strip. Crossing
cards changes those rectangles immediately, without rebuilding or uploading
card artwork. The capture renderer draws the same clipped border in pixels.
The static parent image is repositioned only when its position changes.
Reassigning identical canvas coordinates still invalidates a Tk image item;
doing that every frame needlessly redraws the large background behind the strip.
Pixel regressions compare the result to a full render, including reverse
motion, screenshot notices, repeated hover and forced Tk redisplay.

The animation callback has its own adaptive clock targeting the current monitor's
refresh rate, including 120 and 240 Hz. On Windows, `MonitorFromWindow`,
`GetMonitorInfoW` and `EnumDisplaySettingsW(ENUM_CURRENT_SETTINGS)` identify the
monitor containing the Tk wrapper window and read its current display frequency.
This is read-only and never changes the display mode. Detection runs when motion
starts and once a second during motion, so moving the window to another monitor
updates the target. Unavailable/default driver rates use 60 Hz.
The monitor APIs and structure layouts follow Microsoft's
[display settings](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumdisplaysettingsw)
and [DEVMODEW](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/ns-wingdi-devmodew)
documentation.

Frames have deadlines and rendering headroom on slower machines. Tk schedules
canvas drawing in idle handlers; the next timer is therefore scheduled after an
idle completion callback, including that drawing work in the measured budget.
This avoids reentrant `update()` calls and does not change Tk's ownership of
redisplay. The clock is independent of the game's actor ticks. A time-based
spring preserves velocity when wheel input
changes. Scrolling past an end carries that same position and velocity into a
wider overscroll, then makes a slower soft return. An outward gesture at an
already reached edge reacts on the first animation frame; there is no wait for
the ordinary scroll to settle before starting a separate bounce. Dragging
past an edge gives bounded resistance and springs back on release. No bounce
is applied if all chapters fit. The callback runs only while moving and is
cancelled on playback/destruction or stops when its gallery is no longer active.
The target is a scheduling rate, not a hardware VSync or measured presentation
FPS guarantee. Hidden-window timing omits physical painting/compositor/input
latency; simulated 240 Hz tests do not establish physical 240 Hz presentation.

Opening boundaries come from the imported title operation, the following frame
setup and the first story music before narration resumes. The Young Lovers ends before
the title; The Title Screen includes its fade-out; The Palace Escape reconstructs the
following frame setup silently and begins with its own music/reveal. This omits
an empty transition wait owned by the preceding title song, without omitting
narration. A private player reconstructs palette/animation/cue state, resumes
only currently active cues at their sample offsets, and stops at its chapter's
operation boundary. Imported operations and natural campaign playback are unchanged.

## Seeking within a chapter

Open a chapter from the gallery (including Dev Tools) and move the mouse
to reveal the gold bar. Elapsed time appears on the left and the chapter's
duration on the right. The translucent strip fades in over 160 ms. Its
280 ms fade-out ends after two idle seconds of playback, when the pointer
also disappears. Pausing or dragging keeps the bar fully visible.

| Action | Control |
| --- | --- |
| Preview a moment without interrupting playback | Hover over the track. The thumbnail shows the picture and time. |
| Play from a different moment | Click the track or drag along it. The full picture follows the pointer. Release to continue, or stay paused if already paused. |
| Jump five seconds | Press Left or Right on the keyboard, D-pad or left stick. Each press stays within the current chapter. |
| Pause or resume | Press Escape or click the picture outside the track. |
| Return to the covers | Press Space, Backspace or F1. |

Dragging previews the selected soundtrack, narration and effects, even
when the film is paused. Slow forward movement plays at normal speed.
Faster movement speeds the sound up to 4× while preserving pitch. Beyond
that speed the sound skips ahead in short excerpts to follow the picture.
Dragging backwards plays short excerpts forwards at successively earlier
positions. Hold still and the sound fades out. Hovering and single clicks
play no extra sound. The preview uses the existing volume and mute settings.

The thumbnail sits above the dialogue in chapters with captions at the bottom.
It fades in over 100 ms on entering the track and out over 140 ms on leaving.
Moving along the track updates the picture without restarting the fade.
The preview follows the bar as it disappears. Moving again during a fade
reverses it from the current opacity. Hovering over a paused film redraws
the thumbnail only while it changes and keeps the picture and audio paused.
F8 captures the clean picture. Shift+F8 includes the controls when visible
and blends the original preview picture over the film at the PNG size.
The window uses the same approach at its own scale, even at fractional
zoom or with a CRT filter. The campaign and films embedded in a Hall of
Fame recording keep their existing controls.

The three parts of the opening have independent zero points. The private
interpreter makes a silent pass over one chapter using the selected
soundtrack's cue markers and lengths. It saves drawing state and clocks
at intervals along the way and records when each sound starts, stops or
is replaced. A seek or preview starts from a copy of the nearest
preceding state. Only the most recent pointer position needs a
picture. The thumbnail uses the replay viewer's high-resolution display
path. On release or resume, only sounds active at the chosen moment
start, each at its own sample offset. Closing the film releases its index.

## Replay isolation

The underlying game remains paused. A replay constructs its own `IntroPlayer`,
advances on a separate Tk callback and never calls the campaign's scene-finish
handlers, loads a level or invokes its stored continuation. The live game,
original scene, random generators, world clock, opponents and checkpoints
remain in place. Completion, Space, Backspace or F1 returns to the collection.
Escape or a click on the picture outside the bar pauses/resumes the replay. This keeps Escape for
pause and Space for skipping, as in the campaign scenes. Held-key repeats cannot
toggle pause repeatedly or restart a chapter after skipping;
losing focus pauses it without automatically resuming on focus return.
Playing and paused films have no overlaid keyboard legends or hidden Back
hit area; the normal pause indicator and story captions remain.

**Alt+Shift+M** cycles through prepared soundtracks during playback.
**Alt+Ctrl+Shift+M** goes backwards. A paused film stays paused and uses the
last choice on resume. The label lasts two seconds and **Next music** signals
a deferred change. See [Volumes and soundtrack switching](DOS_AUDIO.md).

The replay borrows already-decoded audio samples and allocates two private SDL
channels, adding one reusable channel on the first crossfade. It reads alternate
recordings on demand, leaving the campaign's paused channels alone. Ending
the replay releases the private channels and restores the channel count when
no other channels were allocated meanwhile. The saved soundtrack choice then
applies to the game. An interrupted campaign film picks it up on resume.
Root destruction also cancels the replay callback and releases its channels.

The carpet chapter starts FlyinRug at its first film marker: the earlier music
lead-in belongs to the in-game carpet ride and must not create a long blank
wait at the start of a standalone replay. Chapter thumbnails are silent,
private excerpts; the opening uses its animated title rather than the publisher
card. The original campaign's music carry and transitions are unchanged.

[Hall victory replays](HALL_OF_FAME.md#watch-route) also use this player.
While a film runs, the recording and its comparison clock are suspended.
Space skips back into the run. During a Hall film **C** also returns
to the run and turns off future replay scenes. Enable them again with
**C** in the replay or **Cutscenes** in its star menu. This preference
has no effect in the standalone viewer or campaign.
The Hall can supply the recorded playhead for the carpet and throne
songs and the Prince's pose for the vision.
Watching a victory leaves the collection and its reveal state unchanged.

## Validation

`tests.test_cutscene_timeline` checks silent reads, independent dissolves,
chapter boundaries and the pictures and cues reached in reverse order
against forward playback of all twelve chapters. `tests.test_cutscene_scrub`
checks speed, direction, cue boundaries, pitch and fades with generated
test signals. `tests.test_cutscene_bar`
uses a hidden window to check dragging, focus loss, input, captions,
partial fades in the window and captures, and the samples on both private
channels after seeking.

`tests.test_cutscene_viewer` exercises persistence, legacy-save admission,
locked-card spoilers, horizontal navigation, private audio channels, actual SDL
channel preservation, input/focus/error cleanup and all ten real scene
programs. The full world snapshot is identical before and after each complete
replay, including all three opening chapters. Device presentation, continuous
wheel motion, drag-vs-click behavior, clipping and the Alt+C route are covered. Existing low-level navigation/thumbnail tests retain direct access to
their model, while the public F3 activation regression now checks the isolated
chapter viewer and rejects its former destructive seek behavior.

`tests.test_cutscene_covers` compares all twelve reconstructed images with RGB
hashes of the chosen crops, verifies the updated
16:9 title and checks reuse of the cover cache. `tests.test_menu_animation`
checks elapsed-time motion and frame deadlines. Gallery regressions cover edge
bounce, elastic drag, reverse input, exact retained-display pixels and child
input/lifecycle behavior. `tests.test_display_refresh` checks monitor/device
selection, current-mode frequency, Windows ABI sizes and failure fallbacks.
Scheduler tests include the paint-idle phase, timer cancellation and a simulated
120-to-240 Hz monitor change. Synthetic scene callbacks cover
the click that starts a film, a habitual double click's second press and
trailing release without pausing or changing the underlying game. Physical desktop double-click timing is not part
of the shared-desktop suite.
