"""Index known original routines without treating disassembly as recovered logic."""

import argparse
from collections import Counter
import csv
import io
from pathlib import Path
import re

from pop2.paths import PROJECT_DIR


CATALOG = PROJECT_DIR / "docs" / "RECOVERY_CATALOG.csv"
LEDGER = PROJECT_DIR / "docs" / "RECOVERY_INDEX.md"

# These reviews cover specific ordinary branches, never an entire routine.
REVIEWS = {
    (2, 'HallOfFameDialog'): ("partial", 'pop2/hall_of_fame.py;pop2/window_controls.py;tools/probe_hall_music.py;tests/test_final_whole_route.py', 'Victory names a row ranked by minutes left in Classic. The Macintosh requests a 900-tick wait after saving. The port keeps the result open until the player leaves.'),
    (2, 'DrawHallOfFameDialog'): ("partial", 'pop2/hall_view.py;tests/test_hall_integration.py', 'Classic shows the five original name and minute rows. The themed layout and timed pages are port features.'),
    (2, 'GetHallOfFameName'): ("partial", 'pop2/hall_history.py;pop2/hall_of_fame.py;tests/test_happy_ending.py', "Refuse '<', '>' and NUL, limit to 23 characters and confirm with Return. The port omits the native pixel-width limit."),
    (2, 'HOFAddPlayer'): ("partial", 'pop2/hall_of_fame.py;tests/test_happy_ending.py', 'Five-entry table, insertion before the first equal or lower score, full table keeps the new score in fifth place'),
    (2, 'InitHallOfFame'): ("partial", 'pop2/hall_of_fame.py', 'Bad entry count discards the table; port JSON file instead of the Macintosh file'),
    (2, 'ShowHallOfFame'): ("partial", 'pop2/window_controls.py;tools/probe_hall_music.py;tests/test_hall_integration.py', 'A nonempty table or a set flag requests sound 9932 before drawing. The port opens Best times on Alt+H, including empty tables, and omits cue 180.'),
    (15, 'HappyEnding'): ("partial", 'tools/extract_intro.py;tests/test_happy_ending.py', 'NIS 11 coordinator with Happy.rsrc and inline bedroom 15:44e2, supplied CODE16 drawing/sound and Resource Manager endpoints; native pixel/audio parity excluded'),
    (15, 'HappyFunc'): ("partial", 'tools/extract_intro.py;pop2/intro.py;tests/test_happy_ending.py', 'Steps indexed by redraw; persistent cue/voice state and temporary full-picture SHAP clip checked against a System 7 replay'),
    (15, 'HappyDialog'): ("partial", 'pop2/intro.py;tests/test_happy_ending.py', 'Voice 30004+line and text 30000 entry line+4 drawn under the panel copy'),
    (15, 'TransFuncSetCTABframe1'): ("partial", 'tools/extract_intro.py', 'Frame-1 brightness (0x51, 100) of the victory bedroom'),
    (15, "TransPrincessRoom"): ("partial", "tools/extract_intro.py;tests/test_final_spell.py;tests/test_final_spell_flow.py", "NIS 5 room-2 spell coordinator: Happy resource and SCRP 31002 redraw-aware playback with supplied display and audio endpoints; hidden port transition and closing sound wait tested"),
    (15, "TransFuncJaffarMagic"): ("partial", "pop2/intro.py;tools/extract_intro.py;tools/probe_final_spell_timing.py;tests/test_final_spell.py", "NIS 5: 68 redraws in 78 script steps, blocking fade, 22 palette writes with full RGB scaling and saturation, and effect 30500 after 10055; original CPU trace with virtual clock and audio endpoints"),
    (9, "FinlCheckGenOpp"): ("partial", "pop2/final_jaffars.py;tools/probe_final_jaffar_generation.py;tools/probe_final_jaffar_record.py", "room-3 two-copy admission (216 cases, constructor supplied) and the 9:03c8 record: 144 cases running 0202+03c8 with FirstInRow/GetOppInfoIdx native and Rnd/palette/SetSeq/AddSound/frame helpers supplied; column first, row second, life Rnd(2)+3; animation/pixels excluded"),
    (9, "FinlCheckDeadOpp"): ("partial", "pop2/final_jaffars.py;pop2/combat.py;pop2/environments.py;tools/probe_final_dead_copy.py", "1684 original cases with ReadCell/FirstInRow/room loader native and Rnd/TriggerFlask/redraw/SetSeq/AddSound supplied: ALIVE-6 flask kind Rnd(2) on floor cells outside 22-24 with fewer than four objects, tile/foreground writes, ALIVE count-on, SEQS239/sound243 at 96 and target reset; trob count from the Prince's room's trob cells (spider, flasks; neighbour edge cells excluded)"),
    (9, "AnimFinlSpider"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "room-3 fangs word (frame bits 0-2, timer 3-10): 480 original cases with Rnd/dirty-rect supplied; frames 1-5 at timer 0, Rnd(60)+30 at frame 5, expired timer sets frame 7 and Rnd(5)+1 so the timer never returns to 0; a5-0x5002 restart; actor-caused partial redraws excluded"),
    (9, "DrawFinlSpider"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "pass-11 records a5-0x29a6[a]+3 and a5-0x299a[b]+3 for every reachable word, frame 7 reading on into the b table (one fang absent; port exception keeps both, native=True keeps the original); the CUST 4050 rest pose leaves the static room export; the col-3 clip-top change is not modelled (full-room drawing)"),
    (9, "AnimFinlCrystal"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "room-6 glints: 640 original cases with Rnd/dirty supplied: wait countdown, activation, frames 1-5 with redraw, then Rnd(40)+40 without redraw (the last small glint stays drawn)"),
    (9, "DrawFinlCrystal"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "pass-1 record 8+a5-0x2986[frame-1] moved by a5-0x297c[index] in pass a5-0x2958[index], checked against the original CUST 4125 records; DrawCustomRoomImg and pixels supplied"),
    (9, "TriggerFinlCrystal"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "index from a5-0x2872 (nine at most), wait Rnd(40), trob flag, AddTrob type 41; 90 original cases; KeepTime's neighbour-room edge cells excluded"),
    (9, "AnimFinlGargoyle"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "rooms 7/8 faces: frames 1-7 with redraw, Rnd(40)+40 waits, index/room pairing ends the trob otherwise; 640 original cases with Rnd/dirty supplied"),
    (9, "DrawFinlGargoyle"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py;tests/test_final_scenery.py", "pass-1 record 2 (gargoyle 0) or 6 (others) + a5-0x2946[frame-1] at a5-0x2938[index] in pass a5-0x2928[index], record restored to 0,0 pass 11; original CUST 4150/4175 records; full cell clip checked with System 7 room-7 update 3268"),
    (9, "TriggerFinlGargoyle"): ("partial", "pop2/final_scenery.py;pop2/environments.py;pop2/caverns.py;tools/probe_final_scenery.py", "index from a5-0x2874 (9:1d84 starts it at 0 in room 7 and 2 in room 8), wait Rnd(40), trob flag, AddTrob type 42; 30 original cases"),
    (9, "FinlWatchOpps"): ("partial", "pop2/environments.py;pop2/final_music.py;tools/probe_final_spell_gate.py", "room-2 NIS5 admission: 27 original CODE9 cases with saved-character copy and scene/reset supplied; host sprite-edge proxy and post-scene state need native frame comparison; room themes 9:068c-0714 (table 9:06aa) read statically and tested; other final opponents excluded"),
    (9, "FinlGenerateOpp"): ("reference-only", "docs/research/final-level-preparation.md", "9:02a6 filters background/foreground item drawing from DrawBFItem; Jaffar record constructor is 9:03c8; the moving scenery is reviewed under its own routines"),
    (5, "GetBelowAry"): ("partial", "tools/extract_caverns.py;tests/test_caverns.py", "run natively per drawn row by recover_room since 2026-11-27: a room without a lower link reads kind 0 (5:03ee-03f8, 5:0426), the temple bottom strip's wall 3509 (Y 340-365); exported rooms equal the native whole-room traversal 3:1c64 in levels 3-14 (level 13 room 4 not drawable by that audit)"),
    (5, "GetObject"): ("partial", "tools/extract_caverns.py", "missing-room defaults 5:053e-05b4: the caller's kind, foreground 0, background 9 in the temple, 0 in caverns/ruins/rooftops, (column & 1) << 8 | 9 otherwise; reached natively through GetCells/GetBelowAry/GetLeftAry"),
    (5, "PieceRightId"): ("partial", "tools/extract_caverns.py", "no longer stubbed by recover_room (an October Python lookup that used GetBlock's wall); runs natively, missing room 20 except the ruins (0, level 7 rooms 7/15/32: 20)"),
    (3, "SetPaletteToColorIdx"): ("partial", "pop2/caverns.py;pop2/scene_prototype.py;tests/test_temple_altar.py", "entries 1-254 take the colour, 0 and 255 keep theirs; no scenery or character SHAP uses 255, so the room area turns wholly to the colour (level 13 capture) and the death message's inks too; the HUD's black stays"),
    (5, "TriggerTorch"): ("partial", "pop2/cavern_state.py;tools/probe_temple_candles.py", "temple Rnd(5) initialization: 24 checks with supplied visibility/cache/AddTrob; full activation and native visibility excluded"),
    (10, "DrawTempTorch"): ("partial", "pop2/caverns.py;tools/extract_caverns.py", "six original candle frames and source-cell metadata across 128 native room draws; live scenery overlap preserved; shared SHAP decoder and drawing services supplied"),
    (10, "DrawTempExitMovable"): ("partial", "pop2/caverns.py;tools/probe_temple_exit_foreground.py", "4320 original drawer/BF-reset/middle-field comparisons including1200 SHAP3579 front promotions for Prince poses217-226 in pass5, independent of Y; supplied caller/buffers/PIEC and AddNextBFItem shape-header/clip/counter endpoint; pass0/resource lookup/raster/full scheduling excluded; moving slab row*120-10 clip and min(phase,77) lift matched in 480 recover_room phase cases of levels 10-13"),
    (10, "TempGetTorchFrame"): ("partial", "pop2/cavern_state.py;tools/probe_temple_candles.py", "all 36 previous/random pairs match native with only Rnd supplied; no repeated phase; full FrameAdv excluded"),
    (4, "AdjustRoom"): ("partial", "tools/probe_temple_gate_distance.py", "temple gate distance calls: displayed room precedence, supplied left/right slot adjustment and signed wrapping; InitRoom slot construction excluded"),
    (4, "GetBarrDistFromFace"): ("partial", "tools/probe_temple_gate_distance.py", "environment2 ordinary gate type1 with actual admission/classification/AdjustRoom;79104 face/back calls total, no endpoint stubs; body and room slots supplied; other barriers/general distance selector excluded"),
    (4, "GetBarrDistFromBack"): ("partial", "tools/probe_temple_gate_distance.py", "environment2 ordinary gate type1; back distance computes even when face admission returns-1; whole A5 side effects checked; sprite bounds/InitRoom/full collision excluded"),
    (4, "GetUndefineCellId"): ("partial", "pop2/terrain.py;tools/probe_cliff_void.py", "every branch (rooftop air, ruins top-row air and the level-six/nine exteriors, temple level-13 chasm rooms, palace rooms 3/7/8, other boundaries solid); 19794 native comparisons over LEVL 2000-2013 with the real upper link; the Kid room is taken as the lookup origin"),
    (15, "NISThroneRoom"): ("partial", "tools/extract_intro.py;pop2/intro.py;pop2/scene_prototype.py", "NIS 6 exported per facing with ThroneNIS/Kid/Prince/Ruins shapes, text panel and Prince-relative drawing; screen before it approximated by 15:6d46; area dissolve order not native"),
    (15, "DrawDeadKid"): ("partial", "tools/extract_intro.py;pop2/intro.py", "Kid SHAP 25081 at the Prince's X/Y (mirrored facing right), sword SHAP 1011, CTBL 1004 at 240"),
    (15, "QueenAddNIS"): ("partial", "tools/extract_intro.py", "environment 4 only: Ruins SHAP 4200-4207 throne room redraw and DrawDeadKid(1)"),
    (15, "Discovery"): ("partial", "tools/extract_intro.py;pop2/intro.py;docs/LEVEL4_RECOVERY.md", "original coordinator exported to portable operations and level 3-to-4 host wiring; three callback-free flags-6 animations; native host stall parity omitted"),
    (16, "runScript__10tAnimationFiUs"): ("partial", "pop2/intro.py;tools/extract_intro.py;tools/probe_horse_scene.py", "12 Discovery/tree scripts and 481 native steps; five horse scripts and 338 native steps including terminators; layers/events/interval/end checked; maintain cadence omitted"),
    (16, "draw__10tAnimationFv"): ("partial", "tools/extract_intro.py", "69 Discovery frames and 144 native drawing calls agree in order/coordinates/flags; shape dimensions supplied, not independent pixel rasterization"),
    (16, "setPos__10tAnimationFii"): ("partial", "tools/extract_intro.py", "Discovery absolute origin replaces ANI bounds origin; original execution with supplied OffsetRect; other animation uses omitted"),
    (16, "PlayTheAnimation"): ("partial", "tools/extract_intro.py;pop2/intro.py", "Discovery flags 6; horse flags 12/20/28 with callbacks/background restore; isRunning terminates without waiting for TransFunc5 music cue; native event-loop/stall/pixel parity omitted"),
    (15, "NISTemple"): ("partial", "tools/extract_intro.py;pop2/intro.py;docs/research/horse-cutscene.md", "five-shot level9-to10 ride, exported ANI/SCRP/coordinator and last room; synthetic post-gallop wait removed, legacy imports normalized; native early music exit/event-loop timing omitted"),
    (15, "TransFunc5"): ("partial", "tools/extract_intro.py;tools/probe_horse_scene.py", "16 original callback frame/music-marker cases: cue >=97 returns -1 (early termination); script may finish sooner; full PlayTheAnimation not probed"),
    (3, "GetHorsePtInPlane"): ("partial", "pop2/caverns.py;tools/probe_horse_scene.py", "level9 room2 plane0 static reading and original level10 room22 plane1 call at global -1: point74,198; level14 omitted"),
    (3, "DrawHorse"): ("partial", "pop2/caverns.py;docs/research/horse-cutscene.md", "Prince SHAP25360, level9 mirrored/CTBL25360 back and level10 unmirrored/CTBL25361 front; original drawing-list code inspected, pixel rasterization not probed"),
    (3, "CheckGateInFore"): ("partial", "pop2/caverns.py;pop2/scene_prototype.py;tools/probe_gate_peel.py;tests/test_gate_peel.py", "Kid branch: left tile kind 4, same row, gate column or the one before, modes 2/6 excluded; the environment's movable-gate drawer clipped to the cell right of the tile (temple one pixel further left): 18,692 native Kid states in levels 3-13, zero pixels either way; gates' back pieces match in 952 states once a slot's repeated stone is keyed by X and tile row; crushed branch 3:2922 only repeats front pieces (port crush presentation keeps the stones, deliberate); the stone is drawn once over every character in its clip, the opponents' branch with the next slot's object lookup: 288 native states, zero px; swords' and flames' objects not modelled"),
    (4, "IsLedge"): ("partial", "pop2/terrain.py", "ordinary empty/floor catch geometry and left-facing phase-zero gate veto (512 native gate checks); DoJumpUp gate override retained; the temple's open trap door refused by Catch and DoJumpUp; special floor branches partial"),
    (2, "ReadKeyboard"): ("partial", "pop2/mac_input.py", "ordinary keyboard priority"),
    (2, "CheckAlert"): ("partial", "pop2/rebirth.py;pop2/scene_prototype.py;tools/probe_ruins_hud_exit.py", "marker at 6b46: checkpoint admission prefix, level8 room9 requires sword type1 (80 native checks); full record save excluded"),
    (2, "ResetFrameVars"): ("partial", "pop2/scene_prototype.py", "five/six-tick cadence only"),
    (2, "SaveRebirthPtStatus"): ("partial", "pop2/rebirth.py;pop2/scene_prototype.py", "level-1 opponent/generator snapshot; dynamic normalization and story state missing"),
    (2, "SetRebirthPtInitials"): ("partial", "pop2/rebirth.py;pop2/scene_prototype.py", "level-1 checkpoint room/cell, facing, full maximum life and idle startup"),
    (3, "DrawRestartMessage"): ("partial", "pop2/scene_prototype.py", "original text/font centered in HUD, reference palette-index-6 displayed color; native frontend timeout missing"),
    (4, "PlayerCtrl"): ("partial", "pop2/rebirth.py;pop2/scene_prototype.py;pop2/audio.py", "ordinary dead-pose counter/retry gate with current/pending SDL audio completion"),
    (4, "IsDeadPos"): ("partial", "pop2/rebirth.py;pop2/flame_sword.py", "Prince dead-pose IDs; type-10 pose 213"),
    (4, "FlameSwordDecLifePts"): ("partial", "pop2/flame_sword.py;pop2/combat.py", "parried type-10 strike: one life, SEQS 103 + cue 10 + SetCharFloor, last life SEQS 107/SetSkelTimer 480/song 238; source reading with focused regressions, no native probe"),
    (4, "IsShadowImbued"): ("partial", "pop2/temple_shadow.py;pop2/environments.py", "level-13 shadow in mode 13 (after SEQS 232); environment 6 life > 2 not reached; source reading with focused regressions, no native probe"),
    (4, "SetupShadowFlame"): ("partial", "pop2/temple_shadow.py;pop2/environments.py", "SHAP 4102 + frame % 9 over the imbued shadow, CTBL 4077 colours, centred with bottoms aligned; source reading, no native probe"),
    (4, "TriggerJinnee"): ("partial", "pop2/jinnee.py;pop2/environments.py", "the type 6 flask: type 12 actor, SEQS 180/225, passes gates, presses plates, removed outside columns -1..10; tools/probe_temple_jinnee.py, 0 mismatches, no full FrameAdv"),
    (10, "SlideRockNearSpikes"): ("partial", "pop2/terrain.py", "asks columns +1 and +3 (the ReadCell cache moves) for a rock beside wall spikes; lifts every CheckSpikeHit exemption from 5:3bc0; tools/probe_temple_spike_rock.py, 0 mismatches"),
    (10, "SetupFlame"): ("partial", "pop2/scene_prototype.py", "burning poses 306-318: AFRM type 4 -> SHAP 4092 + index, CTBL 4077 colours, drawn as the attachment; source reading, no native probe"),
    (4, "GateBarrToStandUp"): ("partial", "pop2/terrain.py;pop2/scene_prototype.py", "cavern phase 1-183 directional crouch-rise veto; 4096 native checks; other environments omitted"),
    (4, "CheckGateForKid"): ("partial", "pop2/terrain.py;pop2/scene_prototype.py", "cavern Prince consecutive overlap, forced crouch, nearest-side ejection and SEQS 118 crushing; 1920 native selection/displacement/damage checks with supplied masks"),
    (5, "AddKidDeathSong"): ("partial", "pop2/rebirth.py;pop2/audio.py;tools/extract_audio.py;docs/REBIRTH_RECOVERY.md", "extracted methods 0-17; eight original calls cover 14-17 with playback check and AddSong supplied; older manifests resolve missing altar and JaffKill cues"),
    (5, "AddSound"): ("partial", "pop2/audio.py;tools/extract_audio.py", "extracted cue priorities, pending arbitration and ordinary actor footstep suppression"),
    (5, "CheckSquishedFingers"): ("partial", "pop2/pressure_plates.py", "same-room modes 2/6 and supporting-foot linear-cell admission; cue 29 at slow/fast closure without damage; 9600 native comparisons; copied actor bank replaced by explicit state"),
    (5, "CheckPress"): ("partial", "pop2/loose_floors.py;pop2/pressure_plates.py", "supporting-foot and pose/mode/height admission for loose floors, immediate ruins type15 shelves including ceiling pose79, and pressure plates; special actor host incomplete"),
    (5, "ATMSpikes"): ("partial", "pop2/wall_spikes.py", "cavern and temple visible-room/left-neighbor MOB lifetime, retract/hold phases and cues 282/284; 256 native phase updates; shared MOB bank incomplete"),
    (5, "DrawObjSpikes"): ("partial", "pop2/wall_spikes.py;pop2/caverns.py;pop2/level_rendering.py", "cavern back/front and blood banks, DATA offsets and masked transfer; all 18 representative native draw commands matched; the temple's banks 10:1296 read from DATA, not probed"),
    (5, "MobSpikes"): ("partial", "pop2/wall_spikes.py;pop2/scene_prototype.py", "outward phase 1/2 hit admission; native Prince trigger/hit/sequence/alignment comparisons over 23400 supplied-bound cases; temple/special actors omitted"),
    (5, "TriggerSpikes"): ("partial", "pop2/wall_spikes.py;pop2/scene_prototype.py", "cavern idle activation and held-pose renewal, shared MOB capacity not unified with other hazards"),
    (4, "GetBarrCode"): ("partial", "pop2/terrain.py;pop2/scene_prototype.py", "wall-spike type 3 reserved for explicit DoStepFwd query; run startup and ordinary collision keep type 4; native close-start clearances 39/17 verified; other barrier special cases partial"),
    (5, "PushPlate"): ("partial", "pop2/pressure_plates.py", "link timer, depression after chain traversal, ordinary/permanent press and click cue; level-three reverse plates integrated"),
    (5, "Trigger"): ("partial", "pop2/pressure_plates.py", "native linked target traversal; level-three stone gates, exits and all nine projectile traps dispatched"),
    (5, "TriggerGate"): ("partial", "pop2/pressure_plates.py;tools/probe_room26_gate.py", "ordinary and reverse plates, native-ALIVE and dead-pose close veto; special level/story branches partial"),
    (5, "TriggerObject"): ("partial", "pop2/pressure_plates.py;pop2/darts.py;pop2/environments.py", "closed exits and fresh-plate idle-shooter admission; level8 non-entrance exits require sword type1 (300 native admission checks); other environment branches partial"),
    (5, "CloseExit"): ("partial", "pop2/cavern_state.py;tools/extract_caverns.py", "native first-room 79/47/0 closure retained separately from pressure-driven exit opening"),
    (5, "GetLinkNext"): ("partial", "pop2/pressure_plates.py", "signed next index from native ten-byte link records"),
    (5, "GetLinkTimer"): ("partial", "pop2/pressure_plates.py", "native initial timer with portable session override"),
    (5, "ChangeLinkTimer"): ("partial", "pop2/pressure_plates.py", "portable timer mutation; no Macintosh handle storage"),
    (5, "GetLinkCell"): ("partial", "pop2/pressure_plates.py", "native signed target cell and unassigned-link sentinel"),
    (5, "GetLinkRoom"): ("partial", "pop2/pressure_plates.py", "native one-based target room converted at the terrain boundary"),
    (8, "DrawCaveGateMovable"): ("partial", "pop2/caverns.py;tools/extract_pressure_plates.py;docs/CAVERN_RECOVERY.md", "native two-layer shapes and quarter-phase displacement; historical 636 individual and 504 combined clean/floor/climb comparisons; front cap now preserved above ordinary dirty-cell clip during motion"),
    (5, "ComputeClipRect"): ("partial", "tools/probe_gate_repaint_clip.py;pop2/caverns.py;docs/CAVERN_RECOVERY.md", "90 native row/column/viewport checks using original DATA; supplied SectRect, not native dirty admission/rasterization; the customized-room flag a5-0x4fb0 (01ba-01c4) lifts row 0 to Y 0 (dirty_cell_top, statically read, used by the foreground-cell probe)"),
    (8, "DrawCaveExitMovable"): ("partial", "pop2/caverns.py;pop2/scene_prototype.py;tools/extract_pressure_plates.py;tools/probe_cavern_ruins_exit_foreground.py;tests/test_cavern_playtest_regressions.py", "2880 BF cases with supplied post-image caller/row clip/shape admission/counters; SHAP3565 front promotion uses the saved Kid's poses217-226 and the working actor's relativeY<-24; level4 room22 live trace and two raster crops confirm the last opponent supplies Y after CutOpponent; full dirty pipeline remains partial"),
    (7, "DrawRuinExitMovable"): ("partial", "pop2/caverns.py;tools/probe_cavern_ruins_exit_foreground.py", "Original stage entrance capture verifies SHAP3546 with closing trob before the moving leaf (7:265a–2690); 2880 original BF cases verify SHAP3545 front promotion at poses217-226 without Y gate and source row*120-10 clip; supplied post-image caller/row clip/shape admission/counters; native reset/field transfer execute, full prefix/dirty/actor/raster pipeline excluded"),
    (8, "TriggerGateWithRevPlate"): ("partial", "pop2/pressure_plates.py", "fresh versus held reverse plates, opening/fast close and debris permanence; 17280 native controller updates across all 16 gate buttons"),
    (8, "CaveMoveSquishingGate"): ("partial", "pop2/pressure_plates.py;pop2/scene_prototype.py", "nearby Prince SEQS 118 poses 264-266, narrower linear-cell contact and mode-3 final slam to 48 with cues 20/18; 576 original plus 480 additional native gate updates; other actor modes omitted"),
    (8, "DrawCaveDart"): ("partial", "pop2/caverns.py;tools/extract_pressure_plates.py", "native mouth shapes and dimension-dependent clips; 315 whole room/floor/climb drawing-list comparisons for all nine shooters"),
    (8, "MobDart"): ("partial", "pop2/darts.py;pop2/scene_prototype.py", "native diagonal velocity, ceiling/wall/gate collision and incoming neighbor rebasing; 3240 controller/projectile updates matched across all nine traps; shared MOB bank incomplete"),
    (8, "CheckDartHit"): ("partial", "pop2/darts.py;pop2/scene_prototype.py", "rectangle/swept contact, SEQS 79 exemption, one-life wound and ordinary fatal response; 14280 native hit comparisons; special actors and cross-hazard pending damage incomplete"),
    (5, "AddSong"): ("partial", "pop2/audio.py", "first pending song retained per update"),
    (3, "GetFlaskBubbleColor"): ("partial", "pop2/caverns.py", "level-three normal/mega body and two mirrored monochrome particle layers; all 196 native phase/room layers pixel matched; other environments incomplete"),
    (3, "LoadFlaskSet"): ("partial", "pop2/caverns.py", "original Prince SHPL 3000 and CTBL relocation to indices 224-238; verified native RemapCTBL; full handle pipeline omitted"),
    (5, "TriggerFlask"): ("partial", "pop2/potions.py;pop2/game_session.py", "initial phase Rnd(26)+1, original 28-update visible flask cycle; native Trob bank replaced"),
    (6, "TryPickUp"): ("partial", "pop2/potions.py;pop2/scene_prototype.py", "current/forward flask and sword admission; 644 flask cases plus2200 sword reach comparisons and3520 held-Shift gate calls; complete GenCtrl and special pickup effects not certified"),
    (6, "PickItUp"): ("partial", "pop2/potions.py;pop2/scene_prototype.py", "ordinary standing/crouched alignment, SEQS 50/78, native late effect event and healing/capacity cap; other object types omitted"),
    (4, "RemoveObj"): ("partial", "pop2/potions.py;pop2/terrain.py", "level-three potion removal to floor 1 retaining foreground 0x0f00 decoration; other environments/story objects omitted"),
    (16, "PlaySound"): ("reference-only", "pop2/audio.py", "native Mac driver playback replaced by SDL; full handle pipeline not translated"),
    (5, "SetCueSnd"): ("partial", "pop2/audio.py", "mode 0/1/2 interruption and priority gates"),
    (5, "PlayAmbient"): ("partial", "pop2/audio.py;tools/extract_audio.py", "level-1 bank, inclusive RoofA-D pool and advance-on-repeat; later combat transitions missing"),
    (5, "AddKidScream"): ("partial", "pop2/terrain.py", "ordinary rooftop Prince long fall and harbor room exclusions"),
    (3, "ComputeHalfRect"): ("partial", "pop2/render_opening.py", "climb 135-144 rectangle table"),
    (3, "LoadCustomRoomData"): ("partial", "pop2/render_opening.py", "CUST:4350 fixed descent-room image records only"),
    (3, "LoadCustomRoomShapes"): ("partial", "pop2/render_opening.py", "fixed descent-room SHAP images; animated templates missing"),
    (3, "DrawObjs"): ("partial", "pop2/object_order.py;pop2/scene_prototype.py", "one sort of the whole object table (called with -1 only, 3:39e6); characters and falling slabs drawn in that order, a slab re-covering the characters sorted before it; attachment links and other MOB painters not in the sort"),
    (3, "SortObjTable"): ("partial", "pop2/object_order.py;tools/probe_object_sort.py", "bubble sort of the reversed list, 1001 passes at most; 20000 native random tables, zero mismatches"),
    (3, "CompareObj"): ("partial", "pop2/object_order.py;tools/probe_object_sort.py", "kind normalisation, back-sorted attachments and head poses 166/181, priority, MOB-reversed bottom, Kid/attachment pairs, X; 20000 native random tables, zero mismatches"),
    (3, "GetObjForePriority"): ("partial", "pop2/object_order.py", "DATA a5-0x44e0 character and a5-0x44c2 MOB priority tables, read from the expanded A5 data"),
    (3, "DrawCustomRoomImgs"): ("partial", "pop2/render_opening.py", "CUST:4350 static background/foreground passes"),
    (3, "DrawKidMeter"): ("partial", "pop2/combat_art.py", "ordinary health icons; upgrade effects missing"),
    (3, "DrawOppMeter"): ("partial", "pop2/combat_art.py;pop2/combat.py;tools/probe_ruins_hud_exit.py", "ordinary icons and head half-points (60 native positive-HP shape/position loops); nearest active-head HUD handoff; no level5 bridge-skeleton meter; native redraw cache and rasterization excluded"),
    (4, "EnGarde"): ("partial", "pop2/combat.py", "ordinary range/pose decisions, selected retreat/turn history, far-run anticipation limits and pursuit; level-5 bridge engage/hold sites 4:0a3a/0aec/0bdc read and ported; special actors missing"),
    (8, "BridgeCheckBreak"): ("partial", "pop2/bridge.py;pop2/scene_prototype.py", "break counter, column 3-7 collapse, Prince SEQS 85 stop, room-7 gate side effect (8:020a-0236); plank wobble 8:06d8 not drawn"),
    (8, "BridgeGetCharCol"): ("partial", "pop2/bridge.py", "rooms 7/12 continue room 10's columns"),
    (8, "IsBrgGateOpen"): ("partial", "pop2/skeleton.py;pop2/combat.py", "body at 8:033c is the bridge guard (turn back, brake, run, SEQS 60); gate test 8:0458"),
    (8, "TriggerBrgFloorMob"): ("partial", "pop2/bridge.py;pop2/caverns.py", "hanging/falling plank choice and emptied custom cells; native redraws at each collapse stage compared"),
    (8, "DrawObjBrgFloor"): ("partial", "pop2/bridge.py;pop2/caverns.py", "CUST plank shape at column X with sag and frame offsets"),
    (8, "DrawCarpet"): ("partial", "pop2/caverns.py;pop2/carpet.py", "unused carpet SHAP 25312 at X 149, bottom 363; emulator capture matched"),
    (8, "SetupCarpet"): ("partial", "pop2/carpet.py;pop2/caverns.py", "ridden carpet shape/offsets by frame; red fade of entries 45/46 (8:10ba-119c) omitted"),
    (8, "Sitting"): ("partial", "pop2/carpet.py;pop2/scene_prototype.py", "counter start, crash below Y 100 with bars shut, SEQS 129, sound 117, death method 9; MakeSpace of cell 23 not modelled (level ends or Prince dies)"),
    (8, "DrawCaveBars"): ("partial", "pop2/caverns.py;tools/extract_pressure_plates.py", "CUST record phase + 1 (SHAP 4051-4053/4064) as a pressure-drawing record"),
    (5, "TriggerScythe"): ("partial", "pop2/scythes.py;pop2/scene_prototype.py", "5:57bc admission (living, near floor, 28 pixels into the column) and resting-state start; AnimScythe 5:4584 phases 1-19, sounds and blood"),
    (5, "CheckScytheHit"): ("partial", "pop2/scythes.py;pop2/scene_prototype.py", "first scythe cell of columns -1..+1, hit phases and blade rectangles, SEQS 113/190, death method 5, sound 278 and blood; drawing from exported native patches"),
    (5, "GetScytheHitType"): ("partial", "pop2/scythes.py", "phases 2, 16 and 17"),
    (5, "ComputeBladeHitRect"): ("partial", "pop2/scythes.py", "a5-0x372a/-0x3722 rectangles and their union, offset by the cell"),
    (8, "TriggerCaveBars"): ("partial", "pop2/pressure_plates.py", "fresh-press open/close and one phase per update with sounds 282/284"),
    (4, "OpponentClose"): ("partial", "pop2/combat.py", "ordinary close-range decisions"),
    (4, "WaitingEngarde"): ("partial", "pop2/combat.py", "ordinary multi-guard spacing and same-facing pursuit; self-nearest obstacle branch missing"),
    (4, "GenFight"): ("partial", "pop2/combat.py", "102-pixel spacing plus 36 per later nearby NPC, including corpses; full native bank lifecycle missing"),
    (4, "GetCellsInFront"): ("partial", "pop2/combat.py;pop2/terrain.py", "ordinary facing-relative front cells from controller anchor column"),
    (4, "GetDist1"): ("partial", "pop2/coordinates.py;pop2/combat.py;pop2/terrain.py;tools/probe_character_columns.py", "all65536 signed native X values in both facings; mixed word/long subtraction and remainder; original196608-call column/distance audit; caller frame/foot loading excluded"),
    (4, "DoOppTumbleSeq"): ("partial", "pop2/combat.py;pop2/terrain.py", "forced rooftops, generator life flag, death-bank/Rnd(3), overlap and facing/tile vetoes; ordinary rooftop NPCs"),
    (4, "GetOppDeadSeq"): ("partial", "pop2/combat.py", "table 4:00ac by opponent set: 195/228 for set 0, 191-194 for the temple's set 7; special actors missing"),
    (4, "AnimChar"): ("partial", "pop2/sequence_runtime.py", "supported opcodes including -14 pickup-effect events and -16 level-transition request; others fail explicitly"),
    (4, "SetKidDeathMethod"): ("partial", "pop2/sequence_runtime.py;pop2/rebirth.py", "SEQS -11 death-music selector for actor 0/1; level-five story branch missing"),
    (8, "DrawCaveLavaBubbles"): ("partial", "pop2/lava.py;pop2/caverns.py;tools/extract_lava.py", "native reference cover/order/death triples compared; enhanced presentation uses continuous original surface"),
    (8, "AnimLava"): ("partial", "pop2/lava.py", "native reference phase/bubble/death branches: 6000 tick comparisons; visual QoL skips ordinary wrap hold without changing deaths"),
    (8, "CheckLavaBoil"): ("partial", "pop2/lava.py;pop2/scene_prototype.py", "supporting-foot column, 43/36 limits, physical row, FRAM bit 0x40 and surface Y; Prince integration only"),
    (8, "GetLavaInfoHnd"): ("partial", "pop2/lava.py;pop2/scene_prototype.py", "native death flags, Rnd(3), facing, SEQS 115/116 and cues 69/70; Prince death host, no Mac handles or skeleton host"),
    (8, "GetLavaCharSeqIdx"): ("partial", "pop2/lava.py", "0x8000 eligibility and 0x6000 sequence-index extraction"),
    (8, "ResetLavaInfo"): ("partial", "pop2/lava.py", "initial cell-modulo-three phase seed, initial bubbles and phase-only cycle reset"),
    (8, "TriggerLava"): ("partial", "pop2/lava.py;tools/extract_caverns.py", "one pool per native tile 23 and visible upper-border copies; native handle/trob bank replaced"),
    (8, "TriggerLavaBubble"): ("partial", "pop2/lava.py", "first inactive bubble reuse, event coordinates/sequence/layer and previous-phase activation"),
    (4, "GetCharCol"): ("partial", "pop2/coordinates.py;pop2/opponent_generation.py;tools/probe_character_columns.py", "all65536 signed native X values agree, including26 old mismatches at word wrap/arguments0..3; actor/foot coordinate choice remains with callers"),
    (4, "GetRow"): ("partial", "pop2/terrain.py", "signed row conversion"),
    (4, "CheckBarr"): ("partial", "pop2/terrain.py;tools/probe_temple_collision_banks.py;tools/probe_temple_rock_overlay.py", "temple4:4e34 history/generated interval/three row sweeps/incoming masks verified26370 native calls; live rock faces in probe_temple_rock_overlay; supplied body/previous banks; nonempty rocks/floating ceiling/response excluded"),
    (4, "CheckCollide1"): ("partial", "pop2/terrain.py;tools/probe_temple_collision_decision.py", "temple decision/admission/span arguments verified41264 native calls including8784 real CheckBarr compositions; low-side priority/no retry, signed row folding and serpent exclusion; Collide response recorded no-op, body/history supplied"),
    (4, "InitColDetBufs"): ("partial", "tools/probe_temple_floating_ceiling.py", "decoded marker4:50da actually executes floating ceiling contact, not history entry4:5152; actual ReadCell/IsSpace/backoff/JumpSeq229 and CheckBarr caller, supplied body/empty MOB/Resource Manager; no animation or full frame"),
    (4, "GroundBump"): ("partial", "pop2/terrain.py;tools/probe_temple_ground_bump.py;tests/test_cavern_playtest_regressions.py", "45056 native calls with supplied resource/handle services and Kid bindings: relative backoff, mode4 stop versus JumpSeq45/AnimChar/LoadFrame, float link229, failed lookup; full-frame level 3 room22 trace confirms drift survives JumpSeq45 and stops on mode4 recoil, with the port's opposing-wall sweep retained"),
    (4, "Collide"): ("partial", "tools/probe_temple_ground_collision.py;tools/probe_temple_air_collision.py;tools/probe_temple_armed_collision.py;tools/probe_temple_wall_spacing.py", "8848 grounded caller,9648 unarmed leaf,12456 armed leaf and27364 isolated4:3982 spacing calls; real point/distance/cells/rock/strike/movement/animation/Kid reload as appropriate; supplied admission/metadata/cache/MOB/width/handles/audio; complete caller/body/full-frame composition excluded"),
    (4, "ClipChar"): ("partial", "pop2/caverns.py;pop2/scene_prototype.py;tools/probe_ruins_exit_clip.py;tools/probe_ruins_hanging.py", "cavern/ruins ordinary top clipping;2400 Ruins native top comparisons with original frame/shape headers and supplied visibility/SectRect; cavern/ruins/temple exit DATA top/right and strict height verified31680 native slice calls, real ReadCell/GetBlockRect with supplied QuickDraw and initialized frame/pointers; full clipping pipeline excluded"),
    (4, "IsCharNonViewable"): ("partial", "pop2/render_opening.py", "settled Prince/ordinary guard rooftop corpses except native rooms 15/16/19; guard variant 228 included"),
    (6, "Falling"): ("partial", "pop2/terrain.py;tools/probe_ruins_loose.py", "ordinary falls and grabs, type11/15 slab cushioning;189 native post-impact position/velocity cases; actual level6 mega-potion shaft survives with one HP lost; complete FrameAdv excluded"),
    (6, "HitFloor"): ("partial", "pop2/terrain.py;pop2/lava.py;pop2/scene_prototype.py;tests/test_cavern_playtest_regressions.py", "ordinary speed thresholds and sequences; Prince lava-tile landing precedes impact damage and preserves airborne mode (120 native dispatch checks); 6:0476 clears only vertical speed at the soft landings in the original level 3 room22 replay"),
    (6, "GenCtrl"): ("partial", "pop2/scene_prototype.py;pop2/terrain.py;tools/probe_input_bank.py", "tested locomotion/sword/ledge and cavern Up exit admission/alignment to SEQS:70; ordinary release 11/23/99 with DoJumpHang preview; hard-fall mode-5 reset (72 native checks); live unarmed reset gates (900 native checks), early-jump and horizontal crouch-rise requests cleared; no branch for drink 191-205/sword pickup 229-232 poses (static decode, bank kept to the standing/sheathe gate); gate climb clearance/SEQS:73 (6144 native checks); full input latches/special levels partial"),
    (6, "StairClimbing"): ("partial", "pop2/terrain.py;pop2/scene_prototype.py;tools/probe_crouch_ledge.py", "standing Down steps 15 pixels toward space at supporting-foot distance 0-4; 13 original entry checks in both facings; ordinary rear descent and crouch fallback also ported"),
    (6, "DoStepFwd"): ("partial", "pop2/mac_input.py;pop2/terrain.py", "ordinary clearance/caution; dynamic tiles missing"),
    (6, "DoRunJump"): ("partial", "pop2/terrain.py", "ordinary two-cell takeoff alignment"),
    (6, "CheckOppGenPts"): ("partial", "pop2/opponent_generation.py;pop2/combat.py", "tested rooftop reinforcement branches"),
    (6, "IsTimeToGenOpp"): ("partial", "pop2/opponent_generation.py", "ordinary rooftop eligibility and DIVU/SWAP full-word counter gate; full native NPC bank lifecycle missing"),
    (6, "CutAllOpponents"): ("partial", "pop2/combat.py", "horizontal and vertical Prince cuts carry ordinary running/jump poses and movement flags; see docs/research/temple-rock-collision.md; special-actor branches missing"),
    (6, "TransferOppInfo"): ("partial", "pop2/combat.py", "ordinary horizontal runner carry, 510-pixel coordinate rebase and persistent actor identity; full native record fields missing"),
    (6, "CutChar"): ("partial", "pop2/terrain.py;tools/probe_ruins_gate_void.py", "horizontal cuts, downward priority and native room-15 right-cut veto; unlinked body threshold and native-room0 continuation with Y-360 (46 native Cut rebases); rooftop/chasm branches separate, full FrameAdv excluded"),
    (7, "SnakeComeOutOfHole"): ("partial", "pop2/ruins_ai.py;tools/probe_ruins_runtime.py;tools/probe_serpent_alert.py", "20000 controller comparisons with supplied alerts;5000 native LOS slice checks include first-obstacle termination and hanging column; full scheduling, actor loading and pose admission excluded"),
    (6, "CheckStab"): ("partial", "pop2/combat.py;pop2/terrain.py;tools/probe_room26_gate.py", "ordinary contact/damage, type-2 guard death method 14 or 10 by LEVL 21a4, player/NPC flat alignment, left-facing gate death placement, forced and generator-enabled tumbles"),
    (6, "TestStrike"): ("partial", "pop2/combat.py;pop2/scene_prototype.py", "ordinary sword contact, row/strict 15-pixel height gate, no blanket grab/climb immunity; special attacks missing"),
    (6, "GetCharStrikeRanges"): ("partial", "pop2/combat.py", "ordinary Prince/type-2 NPC ranges, facing, sword and engagement flags; special actors missing"),
    (6, "GetOppIdxClosestToKid"): ("partial", "pop2/opponent_selection.py;pop2/combat.py;pop2/ruins_ai.py;tools/probe_ruins_hud_exit.py", "native-ALIVE candidates, vertical 80-unit boundary, serpent fallback, fleeing-head exclusion; 15000 native multi-actor selections plus14961 nearest-on-side checks; complete frame/bank lifecycle partial"),
    (6, "AutoCtrl"): ("partial", "pop2/combat.py", "ordinary unarmed/armed dispatch and shared timer decrement per processed NPC; special actor controllers missing"),
    (6, "OnAlert"): ("partial", "pop2/combat.py;pop2/armed_controls.py;pop2/sword_controls.py", "ordinary combat gates; native-checked request priority and action-body consumption (71,280 cases) owning the armed bank, counter priority, forced parry recoil and sword lowering"),
    (6, "DoAdvance"): ("partial", "pop2/armed_controls.py;pop2/sword_controls.py", "ordinary Prince: guard poses 158/170/171, SEQS 56, ClearControls and Forward=1; level five with the opponent in native room 19 at column 5: SEQS 86"),
    (6, "DoRetreat"): ("partial", "pop2/armed_controls.py;pop2/sword_controls.py", "ordinary Prince: guard poses 158/170/171, SEQS 57, ClearControls and Backward=1"),
    (6, "IsOppGenPtWithTumbleOn"): ("partial", "pop2/opponent_generation.py;pop2/combat.py", "current room packed-life 0x80 flag"),
    (23, "DrawRoofBackWall"): ("partial", "pop2/render_opening.py", "ordinary and harbor background SHAP tables; ordinary fill"),
    (23, "DrawRoofFloor"): ("partial", "pop2/render_opening.py", "floor masks/ledge exceptions; harbor cap offsets, background planks, exposed near-face geometry and partial climb redraw; conditional passes incomplete"),
    (23, "RoofMakeWaterTestRect"): ("partial", "pop2/harbor.py;pop2/scene_prototype.py", "native room-15 offscreen-right death threshold and SEQS:71; sound waits/cinematic/life-drain presentation missing"),
    (23, "DrawRoofLedgeInBack"): ("partial", "pop2/render_opening.py", "row-owned ledge mask subset"),
    (23, "DrawRoofGlass"): ("partial", "pop2/opening_animation.py;pop2/scene_prototype.py", "opening window/glass timeline"),
    (23, "RoofWatchOpps"): ("partial", "pop2/harbor.py;pop2/scene_prototype.py", "harbor water thresholds, exempt sequences and eight-frame death delay; per-actor host splash storage"),
    (23, "SetupSplash"): ("partial", "pop2/harbor.py;pop2/render_opening.py;pop2/audio.py", "six native splash shapes, center/Y offsets and cue 35 playback"),
    (23, "AnimRoofPillar"): ("partial", "pop2/harbor.py", "four-phase wave cycle; native random phase initialization missing"),
    (23, "DrawRoofPillar"): ("partial", "pop2/render_opening.py", "pillar/wave SHAPs, PIEC offsets, DATA clips and ordinary splash occlusion; conditional actor ordering incomplete"),
    (23, "AnimRoofShip"): ("partial", "pop2/harbor.py", "departure counter and two-pixel hull drift; full native obstacle bank missing"),
    (23, "DrawRoofShip"): ("partial", "pop2/render_opening.py", "native body, hatch foreground and wake shapes/offsets"),
    (23, "TriggerRoofShip"): ("partial", "pop2/harbor.py;pop2/scene_prototype.py", "room-entry activation, pose 34-40 reset and counter limits"),
    (23, "RoofClimbingIntoShip"): ("partial", "pop2/harbor.py;pop2/scene_prototype.py", "SEQS:59 selection and ship-relative actor movement"),
    (23, "RoofHangingFromShip"): ("partial", "pop2/harbor.py;pop2/scene_prototype.py", "native room, X, mode and pose predicate"),
}

FIELDS = ("segment", "segment_name", "name", "body_offset", "marker_offset", "body_method",
          "review_status", "prototype_owner", "review_scope",
          "known_direct_callers", "outgoing_named_calls")

# A citation in the branch ledger: CODE segment and offset, e.g. "9:16fe",
# then further offsets of the same segment ("9:16fe, 09ca, 0a42-0a9c").
_CITATION = re.compile(r"(?<![0-9])(\d{1,2}):\s?([0-9a-fA-F]{3,4})(?:-([0-9a-fA-F]{3,4}))?")
_FURTHER = re.compile(r"\s*(?:[,/]|and|or)\s*([0-9a-fA-F]{3,4})(?:-([0-9a-fA-F]{3,4}))?(?![0-9A-Za-z])")


def ledger_citations(text):
    """(segment, first, last) offsets cited in one ledger cell."""
    found = []
    for match in _CITATION.finditer(text):
        segment = int(match.group(1))
        first = int(match.group(2), 16)
        found.append((segment, first, int(match.group(3), 16) if match.group(3) else first))
        position = match.end()
        while True:
            further = _FURTHER.match(text, position)
            # A word of hex letters only ("face", "add") is prose, not an offset.
            if further is None or not re.search(r"\d", further.group(1)):
                break
            first = int(further.group(1), 16)
            found.append((segment, first, int(further.group(2), 16) if further.group(2) else first))
            position = further.end()
    return found


def _ledger_owner(text):
    owners = []
    for word in re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", text.split("[")[0]):
        stem = word.split(".")[0]
        for directory in ("pop2", "tools", "tests"):
            path = f"{directory}/{stem}.py"
            if (PROJECT_DIR / path).is_file() and path not in owners:
                owners.append(path)
                break
    return owners


def ledger_rows(text=None):
    """The branch ledger's rows with a tested (T) status: title, citations, owners."""
    if text is None:
        text = LEDGER.read_text(encoding="utf-8")
    section = text.split("## Branch Ledger", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not line.startswith("| ") or len(cells) < 4 or cells[0].startswith(("Rule", "---")):
            continue
        status = cells[2].split(":", 1)[0]
        if "T" not in status:
            continue
        rows.append((cells[0], ledger_citations(cells[1]), _ledger_owner(cells[3])))
    return rows


def ledger_reviews(rows, ledger=None):
    """Routines outside REVIEWS whose marker region a tested ledger row cites.

    The region runs from the probable body offset to the routine's name
    marker (MacsBug names follow the code); it may also hold unnamed static
    helpers, so a citation is evidence of reviewed code there, not of the
    whole routine."""
    if ledger is None:
        ledger = ledger_rows()
    found = {}
    for row in rows:
        key = (int(row["segment"]), row["name"])
        if key in REVIEWS or not row["body_offset"] or not row["marker_offset"]:
            continue
        first, end = int(row["body_offset"], 16), int(row["marker_offset"], 16)
        for title, citations, owners in ledger:
            if any(segment == key[0] and low < end and high >= first
                   for segment, low, high in citations):
                titles, paths = found.setdefault(key, ([], []))
                titles.append(title)
                paths.extend(path for path in owners if path not in paths)
    return found


def catalog_rows(recovery=None):
    if recovery is None:
        with CATALOG.open(newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source))
        _set_reviews(rows)
        return rows
    recovery = Path(recovery)
    with (recovery / "symbols.csv").open(newline="", encoding="utf-8-sig") as source:
        symbols = list(csv.DictReader(source))
    callers, outgoing = {}, {}
    with (recovery / "named_calls.csv").open(newline="", encoding="utf-8-sig") as source:
        for edge in csv.DictReader(source):
            target = (int(edge["to_segment"]), edge["to_offset"].lower())
            callers[target] = callers.get(target, 0) + 1
            origin = (int(edge["from_segment"]), edge["probable_source_function"])
            outgoing[origin] = outgoing.get(origin, 0) + 1
    rows = []
    for symbol in symbols:
        row = {key: symbol[key] for key in ("segment", "segment_name", "name", "body_offset",
                                            "marker_offset", "body_method")}
        segment = int(symbol["segment"])
        row.update(known_direct_callers=callers.get((segment, symbol["body_offset"].lower()), 0),
                   outgoing_named_calls=outgoing.get((segment, symbol["name"]), 0))
        rows.append(row)
    _set_reviews(rows)
    return rows


def _set_reviews(rows):
    ledger = ledger_reviews(rows)
    for row in rows:
        key = (int(row["segment"]), row["name"])
        if key in REVIEWS:
            status, owner, scope = REVIEWS[key]
        elif key in ledger:
            titles, owners = ledger[key]
            status, owner = "partial", ";".join(owners)
            scope = ("Branch ledger rows with tested (T) scope citing CODE in this marker region: "
                     + "; ".join(titles))
        else:
            status, owner, scope = ("indexed-only", "",
                                    "No semantic review recorded in this prototype catalog")
        row.update(review_status=status, prototype_owner=owner, review_scope=scope)


def catalog_text(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def catalog_summary(rows):
    """Count recorded routine reviews, not atomic rules or implementation progress."""
    counts = Counter(row["review_status"] for row in rows)
    return {"routine_markers": len(rows),
            **{status: counts[status] for status in ("partial", "reference-only", "indexed-only")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the existing catalog without writing")
    parser.add_argument("--source", type=Path, help="Optional original recovery directory to re-index")
    parser.add_argument("--summary", action="store_true", help="Print review counts without writing")
    args = parser.parse_args()
    rows = catalog_rows(args.source)
    expected = catalog_text(rows)
    if args.check:
        if not CATALOG.exists() or CATALOG.read_text(encoding="utf-8") != expected:
            raise SystemExit("Catalog is stale; run python -m tools.recovery_catalog")
    elif not args.summary:
        CATALOG.write_text(expected, encoding="utf-8", newline="")
    print(f"{len(rows)} named routine markers indexed; this is not a recovered-rule completion count")
    if args.summary:
        for status, count in catalog_summary(rows).items():
            if status != "routine_markers":
                print(f"{status}: {count}")


if __name__ == "__main__":
    main()
