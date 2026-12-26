"""Environment-specific frame work, one class per native environment kind.

The original selects these through its environment hook table (FrameAdv
2:7124 -> a5-0x46f8[environment]): desert 18:01e0, caverns 8:3b92 (level
five's BridgeCheckBreak), rooftops 23:0874. ScenePrototype runs them in its
frame phases (pop2.frame_phases); the classes hold no state of their own.

Hooks, in the order ScenePrototype calls them during a frame: frame_start,
controls, room_crossed/entered_room/player_died (terrain), frame_hook
(environment phase), harbor_phase, level_events, queue_songs/ambient_audio,
then the drawing hooks in render order (scenery_layer, draw_sag, draw_ambient_guard,
drawn_player, after_actors, display_life). While the exit song plays:
exit_scenery, then finish_exit. A new environment (the temple, 10:27ba)
subclasses Environment and is selected in environment_for.
"""

import struct
import time
from dataclasses import replace
from types import SimpleNamespace

from pop2.bridge import BRIDGE_ROOM, CREAK_SOUND, bridge_checked, bridge_gate_open, bridge_sag, on_bridge
from pop2.career import impact
from pop2.mac_input import DirectionalInput
from pop2.carpet import (
    CARPET_ROOM, CARPET_TILE, CLOSED_SONG, CRASH_SEQUENCE, OPEN_SONG, RIDE_FRAME, ROOM_SONG, SIT_SEQUENCE,
    carpet_room,
)
from pop2.control_mapping import IDLE_SEQUENCE, STANDING_TURN_SEQUENCE
from pop2.coordinates import native_x, scene_x
from pop2.crevices import CREVICE_TILE
from pop2.harbor import DOCK_GUARD_POSITIONS, DOCK_ROW, SHIP_CLIMB_SEQUENCE, SHIP_ROOM
from pop2.loose_floors import crush_sequence, floor_hits_actor, floor_hits_body
from pop2.music_cues import INSCRIPTION_SONG
from pop2.opponent_generation import character_column
from pop2.render_opening import TILE_HEIGHT, TILE_WIDTH
from pop2.terrain import floor_contact_x, floor_y
from pop2.trapdoors import LOOP_CUE, OPEN_CUE

DESERT_FAR_SHORE_SOUND_X = 0x30B
CAVERN_LIP_REACH = 16  # pixels either side of the fingers on the hanging sprite


def guard_frame_index(action):
    # pop2.combat reads the imported enemy profiles; import it when used so
    # that this module stays importable without the game files.
    from pop2.combat import guard_frame_index as index

    return index(action)


def advance_potions(scene, *, animate_flasks=True):
    """The drunk flask's effect (DoPickupEffect 4:45dc), the slow fall and
    the flipped world, then the visible flasks' bubbling (5:13ec). Every
    environment with flasks runs this: the caverns, ruins, temple and the
    final tower."""
    potions = scene.game.caverns.potions
    observe = getattr(scene, 'career', None) is not None and potions.effect_pending
    if observe:
        capacity = scene.combat.player.max_life
    potions.consume_events(scene.sequence_state, scene.combat.player)
    if observe and not potions.effect_pending:
        scene.career.count(scene, f'potion_{potions.held_kind}')
        if scene.combat.player.max_life > capacity:
            scene.career.count(scene, 'life_upgrades')
    potions.advance_float()
    potions.advance_flip(scene.combat.player.alive)
    scene.sync_flipped_controls()
    scene.sequence_state.floating = potions.floating
    if potions.fatal:
        potions.fatal = False
        motion = scene.terrain_motion
        scene.clear_keys(None)
        scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
        if motion is not None:
            motion.dead, motion.falling = True, False
        scene.sequence_state.horizontal_velocity = scene.sequence_state.vertical_velocity = 0
        scene.physics.select(scene.sequence_runtime, 71)
        scene.death.begin(3, scene=scene, cause='poison')
    if potions.jinnee_prompt:
        from pop2.jinnee import PRINCE_SEQUENCE

        potions.jinnee_prompt = False
        scene.physics.select(scene.sequence_runtime, PRINCE_SEQUENCE)
        scene.status.set("Defeated")
    if animate_flasks:
        advance_flask_phases(scene)


def advance_flask_phases(scene):
    from pop2.caverns import cavern_flask_instances

    scene.game.caverns.potions.advance((tile.room, tile.row * 10 + tile.column)
        for _command, tile in cavern_flask_instances(
            scene.level_renderer.cavern_program, scene.room_id, scene.level_map))


def prince_footing(scene):
    """Where the Prince's feet are, for the dust or the sand they raise. Only read."""
    from pop2.cavern_ambience import Footing

    state, motion = scene.sequence_state, scene.terrain_motion
    # A ledge catch ends the fall without the Prince's feet touching down.
    # Forget the old footing until he gets back onto the floor.
    if motion is None or scene.ledge_hanging or scene.ledge_climbing:
        return None
    record = scene.frames[state.action]
    foot = floor_contact_x(state.target_x, state.facing, record)
    # A frame may carry the foot flag during a jump or fall.
    grounded = (not motion.falling and state.current_y == 0
                and state.animation_state in (0, 1, 5, 7, 8)
                and scene.level_map.supports(motion.room, character_column(foot), motion.row))
    return Footing(state.target_x, foot, floor_y(motion.row), bool(record.aux & 0x40),
                   motion.falling, state.vertical_velocity, state.action, grounded=grounded,
                   sequence=state.sequence_id, height=max(0, -state.current_y))


class Environment:
    """No environment-specific work."""

    # GetEndSong 5:4e0c: 32 for rooftop and cavern exits, 124 for the ruins.
    end_song = 32

    def __init__(self, scene):
        self.scene = scene

    def frame_start(self):
        """Before the Prince's controls: traps and floors that animate on their own."""

    def controls(self):
        """With the Prince's controls (GenCtrl)."""

    def room_crossed(self, old_room, room):
        """The Prince crossed into another room; True when he was moved instead."""
        return False

    def entered_room(self):
        """After the scene entered the Prince's new room."""

    def player_died(self):
        """The terrain killed the Prince, before his life is cleared."""

    def frame_hook(self):
        """The 'environment' frame phase."""


    def harbor_phase(self):
        """The 'harbor' frame phase: level one's ship and water."""

    def level_events(self):
        """Level mechanisms after the environment hook; True when the level changed."""
        return False

    def exit_scenery(self):
        """While the exit song plays: the main loop still runs FrameAdv."""

    def exit_song(self):
        """The song a completed level waits for, or None."""
        return self.end_song

    def finish_exit(self):
        """After the exit song: level one's voyage scene."""
        self.scene.start_ending()

    def queue_songs(self, audio):
        """Songs the level mechanisms requested this frame."""
        caverns = getattr(getattr(self.scene, 'game', None), 'caverns', None)
        if caverns is None:
            return
        for cue in (*caverns.plates.songs, *caverns.potions.songs, *caverns.bridge.songs):
            if audio is not None and not audio.song_playing(cue):
                audio.add_song(cue)
        caverns.plates.songs.clear()
        caverns.potions.songs.clear()
        caverns.bridge.songs.clear()

    def gate_audio(self):
        """Attributed gate cues, or None for unmodified native arbitration."""
        return None

    def ambient_audio(self, audio, motion):
        """Ambient music and environment sounds, after the actors' sounds."""

    def room_ambient(self, audio, motion, fighting, contact, *, special=None, special_when_idle=False):
        """The rooftops' and caverns' room ambient (5:5398 SpecialMusic, 5:5494)."""
        scene = self.scene
        # 5:5494-54c8: no new ambient while the first bank skeleton of an
        # exit-guarded room is rising (88) or running (102/216).
        from pop2.skeleton import exit_guarded

        first = next(iter(scene.combat.active_guards()), None)
        chasing = (first is not None and first.skeleton is not None
                   and exit_guarded(scene.combat, first)
                   and first.state.source_sequence_id in (88, 102, 216))
        if not chasing:
            # SpecialMusic 5:5398-53bc: BrgFight for fights in level five's
            # bridge rooms 7, 10 and 12.
            if fighting and bridge_checked(scene.game.level.number, scene.room_id):
                special = 119
            elif fighting:
                # 5:53c2-53ea: JGrows (245) or JFight (246) when the room's
                # first opponent (a5-0x5200, slot 0's type) is type 12 or
                # the flaming sword (type 10), before the level-13 songs.
                first = next(iter(scene.combat.active_guards()), None)
                kind = first.state.actor_type if first is not None else None
                special = {12: 245, 10: 246}.get(kind, special)
            column = character_column(int(contact))
            options = {'special_when_idle': True} if special_when_idle else {}
            if not fighting and not scene.peaceful:
                # 5:5602-56be checks the current room's generation points and
                # NPC cue flags before admitting a return from combat music.
                guards, points = scene.combat.room_encounters.get(scene.room_id, ((), ()))
                if (any(point.active(motion.row, column) for point in points)
                        or any(guard.row == motion.row and guard.death_song_pending
                               and guard.death_song_frames < 7 for guard in guards)):
                    options['combat_pending'] = True
            audio.ambient(scene.room_id, motion.row, column, fighting, scene.combat.player.alive,
                          special=special, **options)

    # Drawing, in ScenePrototype.render order.

    def scenery_layer(self, frame, motion):
        """Scenery objects drawn before the room's foreground."""
        return frame

    def draw_sag(self, actor):
        """Pixels an actor is drawn lower than its floor."""
        return 0

    def draw_ambient_guard(self, layer, guard, bounds):
        """Sword bounds if the ambience drew this guard, else use the normal pose."""
        return None

    def drawn_player(self, state):
        """Drawing state, optional height and optional replacement sprite."""
        return state, None, None

    def effect_objects(self, size):
        return ()

    def after_actors(self, frame, player_bounds):
        """Drawn over the actors, before the front scenery."""
        return frame

    def extra_actors(self, size):
        """(state, record, bounds, row, layer) actors drawn among the others."""
        return ()

    def display_life(self, life):
        """The life the meter shows."""
        return life


class PlayerShadow(Environment):
    """The voluntary transformation shared by the Temple and final tower."""

    final_tower = False

    # Environment objects are transient. Keep the Kid's magic on the level.

    def magic(self):
        from pop2.final_magic import FinalMagic

        caverns = self.scene.game.caverns
        magic = getattr(caverns, 'final_magic', None)
        if magic is None:
            magic = caverns.final_magic = FinalMagic()
        return magic

    def kill_prince(self, *, exhausted=False):
        """4:2010–2094: collapse during the turn drain or on turn eight."""
        from pop2.final_magic import COLLAPSE_SEQUENCE

        scene = self.scene
        scene.combat.player.life = 0
        scene.start_sequence(COLLAPSE_SEQUENCE)
        if self.final_tower or exhausted:
            scene.death.begin(17 if self.final_tower else 13, scene=scene, cause='transformation')
        elif getattr(scene, 'career', None) is not None:
            scene.career.collapsing(scene)

    def standing_turn(self):
        """4:1fb2, before a standing turn's JumpSeq(5) (6:1184).

        A fatal turn selects SEQS 71 and replaces the turn. LeaveBody
        creates the Shadow, which still turns in the same frame.
        """
        from pop2.final_magic import (
            GLOW_TURNS, TRANSFORM_LIFE, TRANSFORM_TURNS, TURN_SEQUENCE,
            TURN_SOUND, glow_palette)

        scene = self.scene
        # 6:115c–1184 admits Temple rooms and final rooms other than 1/2.
        if (self.final_tower and scene.room_id in (0, 1)
                or getattr(scene.game, 'caverns', None) is None):
            return False
        magic = self.magic()
        state, player = scene.sequence_state, scene.combat.player
        magic.fresh_turn = True
        if magic.shadow or state.selected_sequence_id != TURN_SEQUENCE:
            magic.turns = 1
            return False
        magic.turns += 1
        if magic.turns < GLOW_TURNS:
            return False
        if magic.turns == GLOW_TURNS:
            # 4:2000: PoPSetPalette(2000 + IsShadowImbued, 48).
            magic.palette = glow_palette(player.life, state.sequence_mode, final=self.final_tower)
        state.sound_events.append(TURN_SOUND)
        life = player.life
        if not getattr(scene, 'god_mode', False):
            potions = scene.game.caverns.potions
            if potions.starting_max_life is None:
                potions.starting_max_life = player.max_life
            if life <= 1:
                # DecLifePts(1) is fatal; 4:203e still tests the eighth
                # turn, whose low-life branch kills again and clears it.
                self.kill_prince(exhausted=True)
                if magic.turns == TRANSFORM_TURNS:
                    magic.turns = 0
                return True
            # The point is pending damage; capacity is lost at once.
            player.life -= 1
            player.max_life = max(player.life, player.max_life - 1)
        if magic.turns != TRANSFORM_TURNS:
            return False
        # 4:2046 reads the life before this turn's pending point.
        magic.turns = 0
        if life > TRANSFORM_LIFE:
            self.leave_body()
            return False
        self.kill_prince()
        return True

    def leave_body(self):
        """LeaveBody 4:2206, then 4:2052-2076: the body falls (SEQS 71)
        where he stood and the Kid record becomes the shadow (type 1, draw
        mode 0x30, SEQS 2, sound 260, song 290)."""
        from pop2.final_magic import (
            COLLAPSE_SEQUENCE, TRANSFORM_SONG, TRANSFORM_SOUND, Body, glow_palette)
        from pop2.opponent_generation import EMPTY_TILES
        from pop2.sequence_runtime import SequenceRuntime, SequenceState
        from pop2.terrain import TerrainMotion

        scene = self.scene
        state, motion = scene.sequence_state, scene.terrain_motion
        # AddCharX(25) when the cell behind is empty, else AddCharX(-25)
        # when the cell in front is.
        if scene.crawl_cell(-1)[1].kind in EMPTY_TILES:
            shift = 25
        elif scene.crawl_cell(1)[1].kind in EMPTY_TILES:
            shift = -25
        else:
            shift = 0
        scene.player_x = state.target_x = state.current_x = (
            state.target_x + shift * (1 if state.facing else -1))
        body = SequenceState(COLLAPSE_SEQUENCE, action=state.action, current_x=state.target_x,
                             target_x=state.target_x, facing=state.facing, actor_type=0,
                             level_kind=state.level_kind, sequence_mode=state.sequence_mode)
        SequenceRuntime(scene.sequence_runtime.sequences, body, footsteps=scene.sequence_runtime.footsteps).next_frame()
        body.sequence_events.clear()
        body.sound_events.clear()
        magic = self.magic()
        magic.body = Body(body, TerrainMotion(motion.room, motion.row))
        magic.shadow, magic.flash = True, False
        magic.palette = glow_palette(scene.combat.player.life, state.sequence_mode, final=self.final_tower)
        state.actor_type = 1
        scene.start_sequence(2)
        state.sound_events.append(TRANSFORM_SOUND)
        if getattr(scene, 'audio', None) is not None:
            scene.audio.add_song(TRANSFORM_SONG)
        scene.status.set("Shadow form")

    def crouch_sequence(self):
        """The shadow's Down (6:1068 -> 4:1f1e): within 51 pixels of the
        body it lies down on it (SEQS 71), aligned with the body."""
        from pop2.final_magic import BODY_REACH, COLLAPSE_SEQUENCE, body_distance

        scene = self.scene
        if getattr(scene.game, 'caverns', None) is None:
            return None
        magic = self.magic()
        body = magic.body
        if not magic.shadow or body is None or body.room != scene.room_id or body.motion.falling:
            return None
        state = scene.sequence_state
        distance = body_distance(state, body.state, body.row, scene.terrain_motion.row)
        if abs(distance) >= BODY_REACH:
            return None
        if state.facing != body.state.facing:
            # 4:1f50-1f60: turn and AddCharX(6); the distance measured
            # before the turn is kept (it differs in pose 185).
            state.facing = body.state.facing
            state.target_x += 6 if state.facing else -6
        # X -= distance - sign * 7, sign from a5-0x4b94 (right -1, left +1).
        # The native Y - 1 (4:1f80) has no effect: SEQS 71 opens with
        # SetCharFloor (-19, 4:31fa), which sets Y from the row again.
        state.target_x -= distance - (-1 if state.facing else 1) * 7
        scene.player_x = state.current_x = state.target_x
        scene.step_cautious = False
        return COLLAPSE_SEQUENCE

    def rejoin_body(self):
        """6:0b5a -> 4:25ce: the shadow lying on the body is the Prince
        again (type 0, draw mode 0, SEQS 231)."""
        from pop2.final_magic import REJOIN_SEQUENCE

        scene = self.scene
        magic = self.magic()
        magic.shadow, magic.body, magic.turns, magic.flash = False, None, 0, False
        scene.sequence_state.actor_type = 0
        scene.start_sequence(REJOIN_SEQUENCE)
        # 4:2618 runs AnimChar inside GenCtrl, before FrameAdv's normal
        # animation call at 2:6372. The first draw is already pose 183.
        scene.sequence_runtime.next_frame()
        scene.status.set("Back in his body")

    def shadow_died(self, *, defer_view=False):
        """4:2338: a dead shadow puts the Prince back in his dead body."""
        from dataclasses import fields

        scene = self.scene
        magic = self.magic()
        body = magic.body
        magic.shadow, magic.body, magic.turns, magic.flash = False, None, 0, False
        state = scene.sequence_state
        state.actor_type = 0
        if body is None:
            return
        # Retain the saved rebirth point and the Shadow's health and death
        # method. The altar can see the restored actor before PrepCut.
        if body.room != scene.room_id and not defer_view:
            scene.room_id = body.room
            room = scene.level_renderer.enter_room(body.room, scene.game.caverns)
            scene.background, scene.foreground = room.background, room.foreground
        old_room = scene.combat.player.room
        scene.pending_room_entry = (old_room, body.room) if old_room != body.room else None
        scene.combat.player.row = body.row
        for item in fields(state):
            if item.name not in ('level_kind',):
                setattr(state, item.name, getattr(body.state, item.name))
        if defer_view:
            # The restored record supplies the body's current sequence
            # (normally the settled SEQS 213) to the Temple hook.
            state.selected_sequence_id = state.sequence_id
        motion = scene.terrain_motion
        motion.room, motion.row = body.room, body.row
        motion.falling, motion.dead, motion.void_fall = False, True, False
        scene.action, scene.player_x = state.action, state.target_x

    def player_died(self):
        # Move's offscreen death (4:374a) calls CutToKidRoom in this frame.
        if self.scene.terrain_motion.falling and self.magic().shadow:
            self.shadow_died()

    def controls(self):
        """GenCtrl uses the turn count and rejoins from the dead pose."""
        from pop2.final_magic import DEAD_POSE, REJOIN_REACH, body_distance, count_turn_frame

        scene = self.scene
        if getattr(scene.game, 'caverns', None) is None or scene.terrain_motion is None:
            return
        magic = self.magic()
        state, motion = scene.sequence_state, scene.terrain_motion
        fresh, magic.fresh_turn = magic.fresh_turn, False
        # A turn chosen between updates starts with the previous pose still
        # visible. Once AnimChar has emitted pose 45, 4:2174 samples it.
        if not (fresh and state.cursor == 0):
            count_turn_frame(magic, state.action, state.selected_sequence_id,
                             scene.room_id if self.final_tower else None)
        if not magic.shadow:
            return
        if not scene.combat.player.alive:
            self.shadow_died()
        elif state.action == DEAD_POSE and magic.body is not None:
            body = magic.body
            if body.room == motion.room and not body.motion.falling:
                if abs(body_distance(state, body.state, body.row, motion.row)) <= REJOIN_REACH:
                    self.rejoin_body()

    def advance_body(self):
        """The body's frame (SEQS 71: 179, then SEQS 213 to 185). While it
        falls (not 179/183/185), 6:0bcc-0c2a costs the Prince a point and a
        unit of capacity each frame."""
        from pop2.final_magic import DEAD_POSE
        from pop2.sequence_runtime import SequenceRuntime

        scene = self.scene
        body = self.magic().body
        if body is None:
            return
        state = body.state
        if (body.settling and state.action not in (179, 183, DEAD_POSE)
                and not getattr(scene, 'god_mode', False)):
            player = scene.combat.player
            if player.life > 1:
                player.life -= 1
                player.max_life = max(player.life, player.max_life - 1)
        motion = body.motion
        runtime = SequenceRuntime(scene.sequence_runtime.sequences, state, footsteps=scene.sequence_runtime.footsteps)
        if body.room == scene.room_id or motion.falling:
            old_x = state.target_x
            if state.action != DEAD_POSE:
                runtime.next_frame()
            if state.action == DEAD_POSE:
                body.settling = False
            if not body.settling or motion.falling:
                # The body checks support in view. Once falling it follows
                # the lower link and comes to rest prone.
                bounds = scene.kid_bounds(state, floor_y(motion.row))
                motion.dead = False
                scene.physics.advance(motion, runtime, old_x, bounds, alive=False, barriers=False)
                if motion.dead:
                    motion.falling = False
        state.current_x = state.target_x
        state.sequence_events.clear()
        state.sound_events.clear()
        # CheckPress sees the body projected into the current room. Use
        # its stored support cell, even across cuts, with a timed gate press.
        record = scene.frames[state.action]
        caverns = scene.game.caverns
        sounds = scene.sequence_state.sound_events
        sounds.extend(caverns.loose.press(scene.level_map, motion, state, record))
        sounds.extend(caverns.trapdoors.check(scene.level_map, motion, state, record))
        sounds.extend(caverns.plates.press(scene.level_map, motion, state, record,
                                           sword_type=scene.game.sword_type))

    def player_palette(self):
        """Draw mode 0x30: the shadow, or a turn's flash, in CTBL 2000/2001."""
        caverns = getattr(self.scene.game, 'caverns', None)
        magic = getattr(caverns, 'final_magic', None)
        if magic is not None and (magic.shadow or magic.flash):
            return magic.palette
        return None

    def player_flame(self):
        """SetupShadowFlame 4:2630 behind the shadow (type 1, 3:0884) while
        IsShadowImbued 4:2590: life above 2, or mode 13 at any life."""
        from pop2.final_magic import shadow_imbued

        caverns = getattr(self.scene.game, 'caverns', None)
        magic = getattr(caverns, 'final_magic', None)
        return (magic is not None and magic.shadow
                and shadow_imbued(self.scene.combat.player.life,
                                  self.scene.sequence_state.sequence_mode, final=self.final_tower))

    def extra_actors(self, size):
        caverns = getattr(self.scene.game, 'caverns', None)
        magic = getattr(caverns, 'final_magic', None)
        return self.body_actors(magic.body if magic is not None else None, size)

    def body_actors(self, body, size):
        """The body lying where the Prince left it, in his own colours."""
        from PIL import Image, ImageOps

        from pop2.render_opening import character_sprite_top

        scene = self.scene
        if body is None or body.room != scene.room_id:
            return ()
        state = body.state
        sprite = scene.player_sprite(state.action)
        if sprite is None:
            return ()
        record = scene.frames[state.action]
        anchor = record.offset_x
        if state.facing:
            sprite = ImageOps.mirror(sprite)
            anchor = sprite.width - anchor
        floor = floor_y(body.row)
        x = state.target_x - anchor
        y = character_sprite_top(floor + record.offset_y + state.current_y, sprite.height)
        layer = Image.new('RGBA', size)
        layer.paste(sprite, (x, y), sprite)
        return ((state, record, scene.kid_bounds(state, floor), body.row, layer),)

class Final(PlayerShadow):
    """The level-14 room-2 spell and its entry into the mental rooms."""

    final_tower = True

    def frame_start(self):
        from pop2.final_scenery import CRYSTAL_ROOM, GARGOYLE_ROOMS

        scene = self.scene
        # FrameAdv 2:622c runs AnimMobs before GenCtrl can throw the spell.
        self.move_fireball()
        # FrameAdv 2:6230 steps the trobs of the room on screen before
        # controls and PrepCut. Freshly triggered crystals wait for this tick.
        if scene.room_id == CRYSTAL_ROOM or scene.room_id in GARGOYLE_ROOMS:
            self.advance_scenery()
        if scene.room_id in GARGOYLE_ROOMS:
            advance_flask_phases(scene)
        # FinlWatchOpps reads the saved Prince record (a5-0x50d2), which
        # trails the current actor through the native frame. Keep that
        # pre-control snapshot when a room crossing happens in this tick.
        # a5-0x3566 is GetCharEdges' right edge (4:5d5a-5d6a): working X
        # (drawing X + 207) and exclusive, where the port's last sprite
        # column is inclusive drawing X.
        right = scene.player_collision_bounds()[2] + 1
        scene.final_saved_prince = (scene.room_id, native_x(right),
                                    scene.sequence_state.animation_state)

    def frame_hook(self):
        scene = self.scene
        room, right_edge, animation = getattr(scene, 'final_saved_prince', (-1, 0, 4))
        if not (room != 1 or right_edge > 486 or animation == 4
                or not scene.combat.player.alive):
            if scene.start_story_scene('final_spell.json', self.finish_spell, "Jaffar's spell"):
                scene.intro.code_hooks[9] = self.enter_chess_room
            return
        # LeaveBody seeds pose 179 during the Kid's control. The body then
        # participates in the same frame's opponent pass (2:648c).
        self.advance_body()
        self.change_meters()
        self.check_fireball_hit()

    def change_meters(self):
        """ChangeMeters 2:54d6-54fa -> 4:210a: the shadow's colours follow
        its life across 2 (a flask after a miss brings the glow back)."""
        from pop2.final_magic import meter_palette

        scene = self.scene
        caverns = getattr(scene.game, 'caverns', None)
        magic = getattr(caverns, 'final_magic', None)
        combat = getattr(scene, 'combat', None)
        if magic is None or combat is None:
            return
        life, old = combat.player.life, magic.meter_life
        magic.meter_life = life
        if magic.shadow and old is not None and old != life:
            palette = meter_palette(old, life, scene.sequence_state.selected_sequence_id)
            if palette is not None:
                magic.palette = palette

    def defeat(self):
        """GenCtrl 6:0780-07a0 -> 9:0062 for the dead Kid (type 0, ALIVE
        > 6): once a rebirth point exists (a5-0x5018, SaveRebirthPtStatus
        2:1674), his body is put in native room 11 at column 6, row 2, the
        view follows it (a5-0x4fc4), and SEQS 71 runs five frames. Entering
        the room restores its scripted Jaffar, who laughs (6:2d7e)."""
        from pop2.final_magic import (
            COLLAPSE_SEQUENCE, DEFEAT_COLUMN, DEFEAT_FRAMES, DEFEAT_ROOM, DEFEAT_ROW,
            defeat_moves)

        scene = self.scene
        motion = scene.terrain_motion
        if (not defeat_moves(scene.death.counter, scene.checkpoint is not None, motion.room)
                or scene.level_complete):
            return
        state = scene.sequence_state
        x = DEFEAT_COLUMN * TILE_WIDTH
        scene.player_x = state.target_x = state.current_x = x
        state.current_y = 0
        motion.room, motion.row = DEFEAT_ROOM, DEFEAT_ROW
        motion.falling = False
        scene.room_id = DEFEAT_ROOM
        room = scene.level_renderer.enter_room(DEFEAT_ROOM, scene.game.caverns)
        scene.background, scene.foreground = room.background, room.foreground
        scene.combat.enter_room(DEFEAT_ROOM, DEFEAT_ROW)
        scene.combat.player.row = DEFEAT_ROW
        scene.start_sequence(COLLAPSE_SEQUENCE)
        for _ in range(DEFEAT_FRAMES):
            scene.sequence_runtime.next_frame()
        state.current_x = state.target_x
        # SEQS 71's -19 (SetCharFloor) is the Y set above.
        state.sequence_events.clear()
        scene.action, scene.player_x = state.action, state.target_x
        scene.status.set(scene.screen_label(DEFEAT_ROOM))

    def sword_key(self):
        """DoKidEngarde 6:1f4c-1f72: the shadow in native rooms 7/8 casts
        (9:2674) instead of drawing the sword. True when Ctrl was used."""
        from pop2.final_magic import CAST_COST, CAST_LIFE, CAST_SEQUENCE, CAST_SONG

        scene = self.scene
        if getattr(scene.game, 'caverns', None) is None:
            return False
        magic = self.magic()
        if not magic.shadow or scene.room_id not in (6, 7):
            return False
        player = scene.combat.player
        if player.life <= CAST_LIFE:
            return True
        state, motion = scene.sequence_state, scene.terrain_motion
        # GetBarrDistances 4:5eae: closer than 35, AddCharX(d - 35).
        boundary = scene.level_map.step_boundary(
            motion.room, motion.row, state, scene.frames[state.action], scene.player_bounds())
        if boundary.clearance < 35:
            scene.player_x = state.target_x = state.current_x = (
                state.target_x + (boundary.clearance - 35) * (1 if state.facing else -1))
        if not getattr(scene, 'god_mode', False):
            player.life -= CAST_COST
        if getattr(scene, 'audio', None) is not None:
            scene.audio.add_song(CAST_SONG)
        scene.start_sequence(CAST_SEQUENCE)
        if getattr(scene, 'career', None) is not None:
            scene.career.count(scene, 'spells')
        scene.status.set("Magic fire")
        return True

    def controls(self):
        """GenCtrl's environment-6 work for the Kid: 4:2174 (the turn count
        and its flashes), the cast's throw (6:0732-0742), the rejoining
        (6:0b5a)."""
        from pop2.final_magic import CAST_POSES, FIREBALL_SOUND, THROW_POSE, fire_hits_wall, throw_fireball

        scene = self.scene
        if getattr(scene.game, 'caverns', None) is None or scene.terrain_motion is None:
            return
        magic = self.magic()
        if not magic.shadow and not scene.combat.player.alive:
            self.defeat()
        super().controls()
        state, motion = scene.sequence_state, scene.terrain_motion
        pose = state.action
        if magic.shadow and pose in CAST_POSES:
            # 9:2868: sound 258 each cast frame; pose 281 throws.
            state.sound_events.append(FIREBALL_SOUND)
            if pose == THROW_POSE:
                # 9:2880 restarts the one fire object and tests its cell.
                ball = magic.fireball = throw_fireball(state, motion.room, motion.row, floor_y(motion.row))
                resets = []
                fire_hits_wall(ball, self.fire_wall, self.fireball_sprite(ball.shape).width,
                               state.sound_events, resets)
                self.reset_sounds(resets)

    def fireball_sprite(self, shape):
        from pop2.final_magic import GLOW_PALETTE
        from pop2.render_opening import decode_ctbl, decode_shap

        scene = self.scene
        cache = scene.__dict__.setdefault('fireball_sprites', {})
        if shape not in cache:
            colours = decode_ctbl(scene.kid['CTBL'][GLOW_PALETTE]['data'])
            cache[shape] = decode_shap(scene.kid['SHAP'][shape]['data'], colours)
        return cache[shape]

    def fire_wall(self, room, column, row):
        """IsWall 3:4ef2 of ReadCell 4:27ee for the fire's cell."""
        from pop2.opponent_generation import WALL_TILES

        return self.scene.level_map.tile(room, column, row).kind in WALL_TILES

    def reset_sounds(self, cues):
        """PrinceResetSnd 5:5252: the cast's song 265 or the fire's 258."""
        from pop2.final_magic import CAST_SONG

        audio = getattr(self.scene, 'audio', None)
        for cue in cues:
            if audio is not None:
                (audio.stop_song if cue == CAST_SONG else audio.stop_sound)(cue)

    def move_fireball(self):
        """AnimMobs 5:29e8 -> 9:27a0 steps the projectile before controls."""
        from pop2.final_magic import ROOM_WIDTH, SHADOW_PALETTE, advance_fireball

        scene = self.scene
        if getattr(scene.game, 'caverns', None) is None:
            return
        magic = self.magic()
        ball = magic.fireball
        if ball is None:
            return
        level_map = scene.level_map
        combat = scene.combat
        width = self.fireball_sprite(ball.shape).width
        resets = []
        sounds, ended = advance_fireball(ball, self.fire_wall, width, resets)
        self.reset_sounds(resets)
        if ball.active and not 0 <= ball.x < ROOM_WIDTH:
            # 9:23d4-2432: the fire passing a side is drawn in the next room.
            side, shift = ('right', -ROOM_WIDTH) if ball.x >= ROOM_WIDTH else ('left', ROOM_WIDTH)
            room = level_map.neighbor(ball.room, side)
            if room is None:
                ball.active, ended = False, True
            else:
                ball.room, ball.x = room, ball.x + shift
        scene.sequence_state.sound_events.extend(sounds)
        if ended:
            magic.fireball = None
            # 9:2838-2850: a weak Prince's colours go back to CTBL 2000.
            if combat.player.life <= 2:
                magic.palette = SHADOW_PALETTE

    def check_fireball_hit(self):
        """9:24ee checks the projectile during Jaffar's opponent phase."""
        from pop2.combat import PALACE_ROOMS, select_sequence
        from pop2.final_magic import BURN_SEQUENCE, BURN_SOUND, fireball_hits

        scene = self.scene
        magic = self.magic()
        ball = magic.fireball
        if ball is None or ball.burst or not ball.active:
            return
        combat = scene.combat
        for figure in combat.active_guards():
            figure_state = figure.state
            if (figure_state.actor_type != 6 or not figure.alive
                    or figure_state.selected_sequence_id == BURN_SEQUENCE):
                continue
            offset = combat._room_offset(ball.room, figure.room)
            left, _top, right, _bottom = combat.guard_art.bounds(figure_state, floor_y(figure.row))
            if offset is None or not fireball_hits(ball, figure.row, left, right, offset):
                continue
            # 9:258c-25d0: the fire bursts at his edge; DecLifePts(100),
            # SEQS 230, AnimChar and sound 289.
            ball.burst, ball.frame = True, 0
            ball.room = figure.room
            ball.x = left + 8 if ball.speed > 0 else right - 7
            if figure.final_path and figure.room in PALACE_ROOMS and scene.room_id in PALACE_ROOMS:
                # 6:4940-4968 -> 9:052a selects the burn view by the
                # opponent's column in the old view's coordinate system.
                room = scene.room_id
                view_x = figure_state.target_x + combat._room_offset(figure.room, room)
                record = scene.frames[figure_state.action]
                column = character_column(floor_contact_x(view_x, figure_state.facing, record))
                left_room, right_room = PALACE_ROOMS
                magic.burn_view = room
                if room == left_room and column >= 10:
                    magic.burn_view = right_room
                elif room == right_room and column < 0:
                    magic.burn_view = left_room
            figure.life = 0
            if getattr(scene, 'career', None) is not None:
                scene.career.count(scene, 'defeated_jaffar' if figure.final_path else 'defeated_jaffar_figure')
            select_sequence(figure, BURN_SEQUENCE)
            figure.runtime.next_frame()
            figure_state.current_x = figure_state.target_x
            scene.sequence_state.sound_events.append(BURN_SOUND)
            break

    def prepare_burn_view(self):
        scene = self.scene
        room = self.magic().burn_view
        if room == scene.room_id:
            return
        old_room, current = getattr(scene, 'pending_room_entry', None) or (scene.room_id, scene.room_id)
        combat, motion = scene.combat, scene.terrain_motion
        already_x, already_row = combat.crossing_offset(old_room, current)
        cut_x, cut_row = combat.crossing_offset(old_room, room)
        # CutAllOpponents rebases the Kid even if he is far from the seam.
        # Undo a terrain cut already queued on the hit frame before applying it.
        dx = already_x - cut_x
        state = scene.sequence_state
        state.target_x += dx
        state.current_x += dx
        scene.player_x += dx
        if scene.run_start_x is not None:
            scene.run_start_x += dx
        motion.row += already_row - cut_row
        combat.player.row = motion.row
        scene.room_id = motion.room = room
        scenery = scene.level_renderer.enter_room(room, scene.game.caverns)
        scene.background, scene.foreground = scenery.background, scenery.foreground
        scene.pending_room_entry = None if old_room == room else (old_room, room)

    def entered_room(self):
        from pop2.final_magic import BURN_FIRST_POSE, BURN_SEQUENCE
        from pop2.final_scenery import GARGOYLE_ROOMS, prepare_room

        scene = self.scene
        if scene.room_id in GARGOYLE_ROOMS:
            prepare_room(scene.game.caverns, scene.level_map, scene.room_id, scene.combat.rng)
        magic = getattr(scene.game.caverns, 'final_magic', None)
        if magic is None or magic.burn_view != scene.room_id:
            return
        for figure in scene.combat.active_guards():
            state = figure.state
            if (figure.final_path and state.selected_sequence_id == BURN_SEQUENCE
                    and state.action == BURN_FIRST_POSE):
                # InitOpps (2:5394) advances the freshly burnt actor once
                # more before the new room is presented.
                figure.runtime.next_frame()
                state.current_x = state.target_x
                break

    def level_events(self):
        """9:182e-1840: the burnt Jaffar (SEQS 230's mode 12) advances the
        next-level word a5-0x4f92 to 15, the end of the game."""
        from pop2.final_magic import BURN_SEQUENCE
        from pop2.final_path import BURNED_MODE
        from pop2.final_scenery import CRYSTAL_ROOM, GARGOYLE_ROOMS

        scene = self.scene
        combat = getattr(scene, 'combat', None)
        if combat is None or scene.level_complete:
            return False
        if getattr(scene.game, 'caverns', None) is not None:
            palace = scene.room_id in GARGOYLE_ROOMS
            if scene.room_id != CRYSTAL_ROOM and not palace:
                self.advance_scenery()
            # The flasks of rooms 7, 8 and 10 (and room 3's drops) heal.
            advance_potions(scene, animate_flasks=not palace)
            # FrameAdv 2:6230 ticks the existing flasks before the opponent
            # pass creates drops. Draw a new flask at its TriggerFlask phase.
            self.place_drops()
        # The burn reaches mode 12 during the current animation step.
        burnt = any(figure.final_path and figure.state.selected_sequence_id == BURN_SEQUENCE
                    and figure.state.sequence_mode == BURNED_MODE
                    for figure in combat.active_guards())
        if not burnt:
            return False
        from pop2.level_transition import LevelExit

        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        scene.clear_keys(None)
        scene.status.set("Jaffar is defeated")
        return True

    def release_magic_sounds(self, audio, caverns):
        """Finish mixed effects on the same update as the visible change."""
        from pop2.final_magic import CAST_POSES, DISARM_END_SOUND, DISARM_SOUND, FIREBALL_SOUND
        from pop2.final_path import DISSOLVE_PRINCE_SEQUENCE

        state = self.scene.sequence_state
        if audio.sound_playing(DISARM_SOUND) and (
                state.selected_sequence_id != DISSOLVE_PRINCE_SEQUENCE or audio.sound_playing(DISARM_END_SOUND)):
            audio.stop_sound(DISARM_SOUND)
        if audio.sound_playing(FIREBALL_SOUND):
            magic = caverns.final_magic
            ball = magic.fireball if magic is not None else None
            # A wall and the opponent can both end a flight. A shot can
            # also leave a side with no neighbouring room and no impact.
            if ball is None:
                if state.action not in CAST_POSES:
                    audio.stop_sound(FIREBALL_SOUND)
            elif ball.burst or not ball.active:
                audio.stop_sound(FIREBALL_SOUND)

    def ambient_audio(self, audio, motion):
        """The mental rooms' themes (pop2.final_music): a room's enter hook
        asks for its song, and FinlWatchOpps 9:0654-0716 asks again for the
        room's theme whenever no song plays (the music is on, the Prince
        alive and no level change pending)."""
        from pop2.final_music import entry_song, watch_song

        scene = self.scene
        caverns, combat, room = scene.game.caverns, scene.combat, scene.room_id
        if caverns is None or combat is None:
            return
        if audio.mix_effects and not audio.speaker:
            self.release_magic_sounds(audio, caverns)

        def bank_count(bank_room):
            bank = combat.room_encounters.get(bank_room)
            if bank is not None:
                return len(bank[0])
            return struct.unpack_from('>H', combat.level, 0x20e6 + (bank_room + 1) * 0xc0)[0]

        entered = getattr(scene, 'final_music_room', None) != room
        scene.final_music_room = room
        if not audio.music_enabled:
            return
        if entered:
            cue = entry_song(room, caverns.final_escher, audio.song_playing, bank_count)
            if cue is not None:
                audio.add_song(cue, ambient=True)
        if (audio.music_busy or not combat.player.alive or scene.level_complete
                or scene.game.exit is not None):
            return
        cue, caverns.final_escher, stop = watch_song(room, caverns.final_escher, bank_count)
        if stop is not None and audio.song_playing(stop):
            audio.stop_song(stop)
        if cue is not None and not audio.song_playing(cue):
            audio.add_song(cue, ambient=True)

    def advance_scenery(self):
        """AnimTrobs 5:0c38 for the room's spider fangs, face, crystals and
        gargoyles (pop2.final_scenery), after KeepTime 2:4fd0 set up a newly entered
        room. Their words are the cells' foregrounds; Rnd is the game's."""
        from pop2.final_scenery import CRYSTAL_ROOM, prepare_room, step

        scene = self.scene
        caverns, room, rng = scene.game.caverns, scene.room_id, scene.combat.rng
        if caverns.final_scenery_room != room:
            prepare_room(caverns, scene.level_map, room, rng)
        words, drawn = caverns.final_scenery, caverns.final_scenery_drawn
        for key in sorted(key for key in words if key[0] == room):
            word, dirty = step(room, words[key], rng)
            if word is None:
                del words[key]
            else:
                words[key] = word
            if dirty and room != CRYSTAL_ROOM:
                drawn[key] = word

    def place_drops(self):
        """9:0142-0194: a dead room-3 copy's flask becomes tile 10 with its
        kind in the foreground; TriggerFlask 5:1ce8 starts its bubbling at
        phase Rnd(26) + 1."""
        combat = self.scene.combat
        drops = getattr(combat, 'final_drops', None)
        if not drops:
            return
        potions = self.scene.game.caverns.potions
        for room, cell, foreground in drops:
            potions.tiles[room, cell] = 10, foreground
            potions.phases[room, cell] = (foreground & 0xffe0) | (combat.rng.randrange(27) + 1)
        drops.clear()

    def finish_exit(self):
        """CODE 2:4596-45c2: with minutes left, level 15 plays NIS 11
        (HappyEnding 15:3c76) and then the Hall of Fame takes those minutes
        (HallOfFameDialog 2:1f2c); the next level becomes 0 and the
        presentation restarts."""
        scene = self.scene
        scene.game.exit = None
        scene.level_complete = False
        minutes = scene.game.story.minutes
        if minutes <= 0 or not scene.start_story_scene(
                'happy.json', lambda: self.finish_happy_ending(minutes), 'The happy ending'):
            self.finish_happy_ending(minutes)

    def finish_happy_ending(self, minutes):
        scene = self.scene
        # 2:45c2: the next level becomes 0 and RestartGame starts afresh.
        (scene.new_game_plus if hasattr(scene, 'new_game_plus') else scene.start_intro)()
        if minutes > 0 and hasattr(scene, 'open_hall_of_fame'):
            scene.open_hall_of_fame(minutes)

    def effect_objects(self, size):
        """DrawObjFireball 9:26be adds kinds 12|0x80 through AddMobObj.

        The crystal fronts are painted over its flight by MarkMobRedraw's
        front-cell repaint (9:24c4 -> 5:33fa).
        """
        from PIL import Image

        from pop2.object_order import DrawObject, mob_kind

        scene = self.scene
        caverns = getattr(scene.game, 'caverns', None)
        magic = getattr(caverns, 'final_magic', None)
        ball = magic.fireball if magic is not None else None
        if ball is None or not ball.active or ball.room != scene.room_id:
            return ()
        sprite = self.fireball_sprite(ball.shape)
        layer = Image.new('RGBA', size)
        # 9:24a6 puts half the height above its inclusive bottom (3:0302).
        bottom = ball.y + sprite.height // 2
        left, top = ball.x - sprite.width // 2, bottom + 1 - sprite.height
        layer.paste(sprite, (left, top), sprite)
        bounds = (left, top, left + sprite.width - 1, bottom)
        return (DrawObject(ball.x, bottom, mob_kind(12), ball.frame, ('effect', (layer, bounds))),)

    def enter_chess_room(self):
        """Room 4's enter hook 9:1ab4-1afe inside the spell scene: ChessRm
        is added before WaitSndId(30500, 1) holds the black screen, so it
        plays during the wait."""
        from pop2.final_music import CHESS

        scene = self.scene
        audio = getattr(scene, 'audio', None)
        if audio is None or not audio.music_enabled:
            return
        audio.add_song(CHESS, ambient=True)
        audio.flush()
        # The room's entry request has been made (Final.ambient_audio).
        scene.final_music_room = 3

    def finish_spell(self):
        from pop2.final_music import CHESS

        scene = self.scene
        # CODE 9:071a-075e calls PlayNIS(5), then 9:05d2 selects SEQS 55
        # in native room 4, row 1, column 5, native X 484 (port X 277),
        # facing word 0 (9:05de): right, the port's facing 1.
        life, capacity = scene.combat.player.life, scene.combat.player.max_life
        mode = scene.sequence_state.sequence_mode
        audio = getattr(scene, 'audio', None)
        chess = audio is not None and audio.song_playing(CHESS)
        scene.jump_to_room(3, row=1, x=scene_x(484), facing=1,
                           reset_guards=False, redraw=False, keep_music=chess)
        if chess:
            scene.final_music_room = 3
        scene.combat.player.life, scene.combat.player.max_life = life, capacity
        scene.sequence_state.sequence_mode = mode
        scene.start_sequence(55)
        # 9:05ec-05f6: a5-0x503c = 1 (sword drawn) and AddSound(14). SEQS 55
        # ends in the en-garde hold, which only the armed controls leave.
        scene.sword_drawn = scene.combat.player.sword_drawn = True
        scene.sword_sheathing = False
        scene.armed_input = None
        scene.sequence_state.sound_events.append(14)
        frame = scene.sequence_runtime.next_frame()
        scene.action, scene.player_x = frame.action, frame.target_x


class Rooftops(Environment):
    """Level one (environment kind 5): the rooftops and the harbor."""

    def draw_sag(self, actor):
        if (actor.state.actor_type == 2 and actor.room == SHIP_ROOM and actor.row == DOCK_ROW
                and actor.alive and self.scene.combat.rooftop_escape):
            _, depth = self.scene.combat.dock_guard_position(actor)
            return depth
        return 0

    @staticmethod
    def dock_stance(guard):
        state = guard.state
        return (guard.row == DOCK_ROW and state.actor_type == 2
                and state.action == 166 and not state.facing and state.current_y == 0)

    def watching_ship(self, guard):
        return (guard.room == SHIP_ROOM and self.dock_stance(guard)
                and guard.alive and not guard.sword_drawn and self.scene.combat.rooftop_escape)

    def draw_ambient_guard(self, layer, guard, bounds):
        scene = self.scene
        if scene.room_id != SHIP_ROOM or not self.watching_ship(guard):
            return None
        return self.draw_dock_guard(layer, guard, bounds, id(guard.terrain_motion))

    def draw_dock_guard(self, layer, guard, bounds, key):
        scene = self.scene
        drawn = scene.level_renderer.drawn_ambience
        if drawn is None or drawn.room != SHIP_ROOM:
            return None
        from pop2.harbor_watch import draw_watcher

        x = guard.state.target_x
        age = drawn.watch_ticks.get((key, x), 0)
        for lane, (stop, _) in enumerate(DOCK_GUARD_POSITIONS):
            if x == stop:
                return draw_watcher(layer, scene.guard_art.default, guard, bounds, lane, age)
        return None

    def exit_scenery(self):
        self.scene.harbor.advance()
        if not self.scene.peaceful and self.scene.combat.rooftop_escape:
            self.scene.combat.finish_dock_arrivals()
        self.advance_ambience()

    def level_events(self):
        self.advance_ambience()
        return False

    def after_actors(self, frame, player_bounds):
        scene = self.scene
        if getattr(scene, 'cave_ambience_enabled', False):
            # The optional ambience's birds on a rail nearer than the Prince.
            frame = scene.level_renderer.rooftop_over_actors(frame, scene.room_id, player_bounds)
        return frame

    def advance_ambience(self):
        """Level one's optional ambience (pop2.rooftop_ambience): one tick, pixels only."""
        scene = self.scene
        if getattr(scene, 'cave_ambience_enabled', False) and getattr(scene, 'level_renderer', None) is not None:
            scene.level_renderer.advance_ambience(scene.room_id, getattr(scene, 'level_map', None),
                                                  prince_footing(scene), events=self.ambience_events())

    def plaster_contact(self, row, left, top):
        """The sole or fingers on the tick a jump can dislodge plaster."""
        scene = self.scene
        state = scene.sequence_state
        pose = state.sequence_id, state.action
        outward = 0
        if scene.ledge_climbing:
            return None
        if scene.ledge_hanging:
            if state.source_sequence_id != 15 or state.action != 80:
                return None
            kind, row = 'catch', row - 1
            outward = -1 if state.facing else 1
        elif pose in ((3, 23), (4, 39), (14, 77), (28, 77)):
            kind = 'push'
        elif pose in ((3, 26), (4, 44), (11, 82)) or state.sequence_id in (17, 20, 63):
            kind = 'land'
        else:
            return None
        return self.contact_mask(scene.player_sprite(state.action), state.facing, kind, row, left, top, outward)

    @staticmethod
    def contact_mask(sprite, facing, kind, row, left, top, outward=0):
        from PIL import ImageOps
        from pop2.rooftop_ambience import PlasterContact

        if sprite is None:
            return None
        start, end = (0, min(8, sprite.height)) if kind == 'catch' else (max(0, sprite.height - 3), sprite.height)
        mask = sprite.crop((0, start, sprite.width, end)).getchannel('A')
        if facing:
            mask = ImageOps.mirror(mask)
        return PlasterContact(kind, row, left, top + start, mask, outward)

    def guard_step(self, guard):
        """Read a pursuer's pose. Only crop the boot on possible contact frames."""
        # Projected side-room views are copies. Their motion stays with the
        # same guard even if the visible list is reordered.
        motion = guard.terrain_motion
        return self.drawn_step(guard, id(motion), guard.room,
                               guard.state.vertical_velocity if motion.falling else None,
                               not motion.falling and self.watching_ship(guard))

    def drawn_step(self, guard, key, room, fall_speed, watching):
        from pop2.rooftop_ambience import DUSTY_FLOORS, WOODEN_FLOORS, GuardStep

        state = guard.state
        floor = floor_y(guard.row) + self.draw_sag(guard)
        pose = state.sequence_id, state.action
        contact = None
        if fall_speed is None and state.current_y == 0:
            kind = None
            if pose == (100, 207):
                kind = 'push'
            elif pose == (100, 212):
                kind = 'land'
            elif state.sequence_id in (187, 63):
                kind = 'fall'
            elif pose == (208, 195) and (room in DUSTY_FLOORS or room in WOODEN_FLOORS):
                kind = 'run'
            if kind is not None:
                art = self.scene.guard_art
                left, top, _, _ = art.bounds(state, floor)
                contact = self.contact_mask(art.body(state, guard.palette_variant), state.facing,
                                            kind, guard.row, left, top)
        return GuardStep(key, state.target_x, floor, pose, fall_speed, contact, watching=watching)

    def ambience_events(self):
        """What the ambience is told of the game this tick. Only read."""
        from pop2.rooftop_ambience import RooftopEvents

        scene = self.scene
        opening = getattr(scene, 'opening', None)
        contact = prince = None
        motion = getattr(scene, 'terrain_motion', None)
        if motion is not None:
            left, top, right, bottom = scene.player_bounds()
            prince = ((left + right) / 2, (top + bottom) / 2)
            contact = self.plaster_contact(motion.row, left, top)
        guards, steps, fighting = (), (), False
        combat = getattr(scene, 'combat', None)
        if combat is not None and not getattr(scene, 'peaceful', False):
            visible = [g for g in combat.visible_guards() if g.terrain_motion is None or not g.terrain_motion.dead]
            guards = tuple((g.state.target_x, floor_y(g.row)) for g in visible)
            steps = tuple(self.guard_step(g) for g in visible
                          if g.terrain_motion is not None and g.alive and g.state.actor_type == 2
                          and 0 <= g.state.target_x < 10 * TILE_WIDTH)
            fighting = bool(combat.opponent_to_fight(native_alive=True))
        return RooftopEvents(opening.phase if opening is not None else None,
                             opening.tick if opening is not None else 0, prince, contact, guards, fighting, steps)

    def frame_start(self):
        harbor = getattr(self.scene, 'harbor', None)
        if harbor is not None:
            harbor.advance_ship()

    def entered_room(self):
        # PrepCut -> KeepTime 2:5374 -> TriggerRoofShip, after the hook.
        scene = self.scene
        scene.harbor.enter_room(scene.room_id, scene.action)

    def ambient_audio(self, audio, motion):
        scene = self.scene
        if scene.level_complete:
            return
        fighting = not scene.peaceful and scene.combat.opponent_to_fight(native_alive=True)
        contact = floor_contact_x(scene.sequence_state.target_x,
                                 scene.sequence_state.facing, scene.frames[scene.action])
        self.room_ambient(audio, motion, fighting, contact)

    def harbor_phase(self):
        scene = self.scene
        motion = getattr(scene, "terrain_motion", None)
        if motion is None or scene.harbor is None:
            return
        state = scene.sequence_state
        if (state.sequence_id == SHIP_CLIMB_SEQUENCE
                or scene.harbor.hanging_from_ship(motion.room, state)):
            state.target_x -= 2
            state.current_x = state.target_x
        # 23:0a86–0a96 starts the end song on the final climb pose.
        if (motion.room == 18 and state.sequence_id == SHIP_CLIMB_SEQUENCE
                and state.action == 149 and scene.audio is not None):
            scene.audio.add_song(self.end_song)
        scene.harbor.advance_water()
        if (not motion.dead and not getattr(scene, 'god_mode', False)
                and scene.harbor.right_exit_is_fatal(motion.room, state)):
            scene.clear_keys(None)
            motion.dead, motion.falling = True, False
            scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
            state.horizontal_velocity = state.vertical_velocity = 0
            state.sound_events.append(34)
            scene.physics.select(scene.sequence_runtime, 71)
            scene.combat.player.life = 0
            scene.death.begin(14, scene=scene, cause='rooftop_exit')
            scene.status.set("Defeated")
        bounds = scene.player_bounds()
        if not motion.dead and not getattr(scene, 'god_mode', False) and scene.harbor.watch_water(
                0, motion.room, motion.row, state, bounds[2] - bounds[0] + 1):
            scene.clear_keys(None)
            scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
            motion.dead = True
            motion.falling = False
            state.horizontal_velocity = state.vertical_velocity = 0
            state.animation_state, state.action = 1, 185
            state.selected_sequence_id = 22
            state.sequence_id, state.cursor = 22, len(scene.sequences[22]) - 1
            scene.combat.player.life = 0
            scene.death.begin(15, scene=scene, cause='water')
            scene.status.set("Defeated")
        if not scene.peaceful:
            for guard in scene.combat.active_guards():
                if guard.terrain_motion is not None and not guard.terrain_motion.dead:
                    bounds = scene.guard_art.bounds(guard.state, floor_y(guard.row))
                    if scene.harbor.watch_water(id(guard), guard.room, guard.row, guard.state,
                                               bounds[2] - bounds[0] + 1):
                        guard.life = 0
                        guard.targetable = False
                        guard.terrain_motion.dead = True
                        guard.state.horizontal_velocity = guard.state.vertical_velocity = 0
                        guard.state.action, guard.state.animation_state = 185, 1
                        guard.state.selected_sequence_id = 22
                        guard.state.sequence_id, guard.state.cursor = 22, len(scene.sequences[22]) - 1
        scene.player_x, scene.action = state.target_x, state.action


class Desert(Environment):
    """Level two (environment kind 1)."""

    def frame_start(self):
        scene = self.scene
        # AnimTrobs at 2:6230 advances the armed exit before collision.
        # DesertFunc (2:628c) queues it later in the activation update.
        if scene.game.desert.advance_gate(scene.audio):
            scene.sequence_state.sound_events.append(17)

    def frame_hook(self):
        scene = self.scene
        # FrameAdv 2:628c calls DesertFunc before PrepCut. A crossing
        # update samples the shore or chamber that is being left.
        scene.game.desert.advance_palette(scene.room_id)

    def ambient_audio(self, audio, motion, *, origin=None):
        scene = self.scene
        # DesertFunc runs before PrepCut. Keep that room and position when
        # the audio mixer flushes after a room change.
        room, x = origin if origin is not None else (scene.room_id, scene.player_x)
        # DesertFunc 18:01ee checks PrinceSndOn(51) before queuing another wave.
        # Cave cue 50 and puzzle cues 46/49 use AddSong instead.
        if room == 0:
            # 18:0212-0238 retains waves until desert song 50 starts.
            if audio.song_playing(50):
                audio.stop_sound(51)
            allow_song = not audio.song_playing(50)
        else:
            allow_song = scene.game.desert.music_started
            if not audio.sound_playing(51):
                audio.add_sound(51)
            # DesertFunc 18:0334-0392 checks native room 3, X >= 0x30B,
            # then gates cue 56 with Rnd(20) while it is not playing.
            if (room == 2 and x >= DESERT_FAR_SHORE_SOUND_X
                    and not audio.sound_playing(56)):
                if audio.rng.randrange(21) == 0:
                    audio.add_sound(56)
        # DesertFunc 18:023c-0278 retries only with no active stone,
        # no playing song, a live actor outside mode 7 and inclusive Rnd(30)==0.
        if (allow_song and audio.music_enabled and scene.combat.player.alive
                and scene.sequence_state.animation_state != 7 and not audio.music_busy
                and audio.rng.randrange(31) == 0
                and not any(stone.direction for stone in scene.game.desert.stones)):
            scene.game.desert.music_started = True
            audio.add_song(50, ambient=True)

    def after_actors(self, frame, player_bounds):
        scene = self.scene
        ambience = getattr(scene, 'cave_ambience_enabled', False)
        if (scene.sequence_state.level_kind == 1 and scene.sequence_state.source_sequence_id == 27
                and player_bounds[1] < 227
                and not (ambience and scene.level_renderer.beach_takes_the_sinking(scene.room_id))):
            art = scene.level_renderer.desert_rooms[scene.room_id]
            frame = art.draw_sand(frame, scene.combat.world_frame, player_bounds)
        if ambience:
            # The optional beach ambience's resting gull on wood nearer than the Prince,
            # and the quicksand about him (in place of the game's sprinkle).
            frame = scene.level_renderer.beach_over_actors(frame, scene.room_id, player_bounds)
        return frame

    def level_events(self):
        scene = self.scene
        desert = getattr(scene.game, "desert", None)
        if desert is not None and scene.terrain_motion is not None:
            cues = desert.advance(scene.room_id, scene.sequence_state, scene.frames[scene.action],
                                  scene.combat is None or scene.combat.player.alive,
                                  audio=scene.audio)
            for cue in cues:
                if cue in (46, 47, 49, 50) and scene.audio is not None:
                    if cue == 50:
                        if scene.audio.music_enabled:
                            scene.audio.add_song(cue, ambient=True)
                    else:
                        scene.audio.add_song(cue)
                else:
                    scene.sequence_state.sound_events.append(cue)
            # DesertFunc 18:02f8-0332: in native room 1 the level ends once
            # the Kid's X is left of the origin, whatever the exit's phase;
            # only the gate collision (4:5b0e, open from phase 19) holds him.
            entering_cavern = scene.room_id == 0 and scene.player_x < 0
            if entering_cavern and getattr(scene, 'practice', None) is not None:
                # The beach trial stops at the door, before the campaign's
                # manual challenge or any load of the next level.
                from pop2.level_transition import LevelExit

                scene.level_complete = True
                scene.game.exit = LevelExit(None, 0)
                scene.clear_keys(None)
                return True
            if (entering_cavern and getattr(scene, "copy_protection_enabled", True)
                    and not getattr(scene, "copy_verified", False)):
                from pop2.copy_protection import CopyProtection

                scene.copy_challenge = CopyProtection(scene.resources.prince)
                scene.last_copy_at = None
                scene.update_cursor_visibility()
                scene.clear_keys(None)
                scene.pause_resume_keys.update(scene.window_keys_down)
            if entering_cavern and getattr(scene, "copy_challenge", None) is None:
                max_life = scene.combat.player.max_life
                if getattr(scene, 'career', None) is not None:
                    scene.career.clear(scene)
                scene.load_level(3)
                scene.combat.player.life = scene.combat.player.max_life = max_life
                return True
            if scene.room_id == 2 and scene.player_x >= DESERT_FAR_SHORE_SOUND_X:
                scene.sequence_state.current_x = scene.sequence_state.target_x = (
                    DESERT_FAR_SHORE_SOUND_X
                )
                scene.player_x = DESERT_FAR_SHORE_SOUND_X
                scene.clear_keys(None)
                scene.start_sequence(IDLE_SEQUENCE)
        self.advance_ambience()
        return False

    def advance_ambience(self):
        """The beach's optional ambience (pop2.beach_ambience): one tick, pixels only."""
        scene = self.scene
        if getattr(scene, 'cave_ambience_enabled', False) and getattr(scene, 'level_renderer', None) is not None:
            scene.level_renderer.advance_ambience(scene.room_id, getattr(scene, 'level_map', None),
                                                  prince_footing(scene))


class Caverns(Environment):
    """Levels three to five (kind 3); the ruins share their mechanisms."""

    def frame_hook(self):
        scene = self.scene
        # The environment frame hook (2:7124 -> a5-0x46f8[environment]) runs
        # after the opponents and the strike checks; the caverns' hook 8:3b92
        # is level five's BridgeCheckBreak.
        if scene.game.caverns is None or getattr(scene, 'level_map', None) is None:
            return
        self.advance_bridge()
        if bridge_checked(scene.game.level.number, scene.room_id):
            room = scene.level_renderer.enter_room(scene.room_id, scene.game.caverns)
            scene.background, scene.foreground = room.background, room.foreground


    def bridge_column(self, actor):
        scene = self.scene
        # The stored cell (+0xc/+0xe) used by 8:04e6, or None off the bridge.
        motion = actor.terrain_motion
        if motion is None:
            return None
        column = scene.combat._supporting_column(actor)
        return column if on_bridge(scene.level_map, motion.room, column, motion.row) else None


    def advance_bridge(self):
        scene = self.scene
        bridge = scene.game.caverns.bridge
        bridge.advance_planks()
        entered = scene.room_id != getattr(scene, 'bridge_last_room', None)
        scene.bridge_last_room = scene.room_id
        if entered and scene.game.level.number == 5 and scene.room_id == 9:
            # Room 10's CUST enter hook MarkBrgFloorsForChars (8:050e-0532,
            # table a5-0x4c2e kind 33) clears the break counter and, once the
            # bridge has started breaking, the tension.
            bridge.counter = 0
            if bridge.state:
                bridge.set_tension(bridge.tension_level, -bridge.tension)
        if not bridge_checked(scene.game.level.number, scene.room_id) or scene.combat is None:
            return
        state = scene.sequence_state
        prince = self.bridge_column(scene.combat.player)
        motion = scene.terrain_motion
        if (prince is None and motion is not None and motion.room == 6
                and not scene.combat.player.sword_lost
                and scene.combat._supporting_column(scene.combat.player) <= 5
                and bridge_gate_open(scene.level_map)):
            # 8:020a-0236: off the bridge in room 7, at column <= 5, a Prince
            # who still has his sword shuts room 7's open gate
            # (TriggerGateWithRevPlate(7, 13)).
            gate = scene.level_map.tile(6, 3, 1)
            scene.game.caverns.plates.trigger_gate((6, 13), gate.foreground, 34)
        # 8:01f6-0206: standing (frame 15) or frame 185 does not count.
        if state.action in (15, 185):
            prince = None
        # 8:0252-02a6: LoadShad(0) when the current room holds opponents.
        opponent = next((guard for guard in scene.combat.active_guards()
                         if guard.bank_slot == 0), None)
        opponent = self.bridge_column(opponent) if opponent is not None else None
        audio = getattr(scene, "audio", None)
        playing = audio is not None and audio.sound_playing(CREAK_SOUND)
        state.sound_events.extend(bridge.creak(prince, opponent, playing))
        if scene.room_id == BRIDGE_ROOM:
            bridge.advance_wobble()
        else:
            bridge.wobble.clear()
        sounds, push = bridge.check_break(prince, opponent, state.source_sequence_id)
        state.sound_events.extend(sounds)
        motion = scene.terrain_motion
        if push and motion is not None and state.facing:
            # 8:0134-0150: LoadKid; a Prince in column <= 4 facing right moves
            # AddCharX(17).
            if scene.combat._supporting_column(scene.combat.player) <= 4:
                state.target_x += 17
                state.current_x = scene.player_x = state.target_x

    def level_events(self):
        scene = self.scene
        if scene.game.caverns is None:
            return
        advance_potions(scene)
        lava = scene.game.caverns.lava
        lava.enter_room(scene.room_id, scene.level_renderer.cavern_program.get(
            'lava', {}).get('rooms', {}).get(str(scene.room_id), ()))
        scene.sequence_state.sound_events.extend(lava.advance())
        pool = (lava.contact(scene.level_map, scene.terrain_motion, scene.sequence_state,
                             scene.frames[scene.action], landed=scene.terrain_motion.lava_landing)
                if scene.terrain_motion is not None else None)
        if scene.terrain_motion is not None:
            scene.terrain_motion.lava_landing = False
        if pool is not None and not getattr(scene, 'god_mode', False):
            state, motion = scene.sequence_state, scene.terrain_motion
            sequence, cue = pool.begin_death(state.animation_state, state.facing)
            scene.clear_keys(None)
            scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
            motion.dead, motion.falling = True, False
            state.horizontal_velocity = state.vertical_velocity = 0
            # GetLavaInfoHnd 8:3546-3548 marks the Kid too (IsCharNonViewable).
            state.sequence_mode = 5
            scene.combat.player.life = 0
            scene.death.begin(5, scene=scene, cause='lava')
            scene.physics.select(scene.sequence_runtime, sequence)
            scene.death.music_method = state.death_song_method
            state.sound_events.append(cue)
            scene.action, scene.player_x = state.action, state.target_x
            scene.status.set('Defeated')
        loose = scene.game.caverns.loose
        for guard in scene.combat.active_guards():
            # CheckLavaBoil 8:3480 gates repeated entry on special5, not HP:
            # a zero-HP skeleton heap can still be consumed by the pool.
            if (guard.skeleton is None or guard.state.sequence_mode == 5
                    or guard.terrain_motion is None):
                continue
            state, motion = guard.state, guard.terrain_motion
            pool = lava.contact(scene.level_map, motion, state,
                scene.guard_art.frames[guard_frame_index(state.action)], landed=motion.lava_landing)
            motion.lava_landing = False
            if pool is not None:
                sequence, cue = pool.begin_death(state.animation_state, state.facing, actor_type=4)
                guard.life, guard.targetable = 0, False
                guard.skeleton.phase = 'lava'
                # GetLavaInfoHnd 8:3546-3548 marks the actor for removal;
                # UpdateOppInfo 6:30c4-30d4 must not save a revivable heap.
                state.sequence_mode = 5
                motion.dead, motion.falling = True, False
                state.horizontal_velocity = state.vertical_velocity = 0
                scene.physics.select(guard.runtime, sequence)
                state.sound_events.append(cue)
        state, motion = scene.sequence_state, scene.terrain_motion
        if motion is not None:
            from pop2.combat import _native_alive

            state.sound_events.extend(loose.press(scene.level_map, motion, state, scene.frames[state.action]))
            state.sound_events.extend(scene.game.caverns.trapdoors.check(
                scene.level_map, motion, state, scene.frames[state.action]))
            landing = getattr(motion, 'landing_pressure', None)
            if landing is not None:
                motion.landing_pressure = None
            state.sound_events.extend(scene.game.caverns.plates.press(
                scene.level_map, motion, state, scene.frames[state.action], scene.combat.player.alive,
                sword_type=scene.game.sword_type, native_alive=_native_alive(scene.combat.player),
                death_count=scene.death.counter, displayed_room=scene.room_id,
                supporting_column=landing[0] if landing is not None else None))
            for guard in scene.combat.active_guards():
                if guard.terrain_motion is not None:
                    column, pose = guard.terrain_motion.landing_pressure or (None, guard.state.action)
                    guard.terrain_motion.landing_pressure = None
                    guard.state.sound_events.extend(loose.press(scene.level_map, guard.terrain_motion,
                        guard.state, scene.guard_art.frames[guard_frame_index(guard.state.action)]))
                    guard.state.sound_events.extend(scene.game.caverns.trapdoors.check(
                        scene.level_map, guard.terrain_motion, guard.state,
                        scene.guard_art.frames[guard_frame_index(guard.state.action)]))
                    guard.state.sound_events.extend(scene.game.caverns.plates.press(
                        scene.level_map, guard.terrain_motion, guard.state,
                        scene.guard_art.frames[guard_frame_index(pose)], guard.alive,
                        sword_type=scene.game.sword_type, native_alive=_native_alive(guard),
                        death_count=guard.death_song_frames, displayed_room=scene.room_id,
                        supporting_column=column))
            shakes = [event for event in state.sequence_events if event[0] in (-12, -13)]
            if shakes:
                # CheckAlert 2:6c1c consumes one scalar request; a later
                # SEQS shake operation replaces an earlier one.
                row = motion.row - int(shakes[-1][0] == -12)
                state.sound_events.extend(loose.shake_row(scene.level_map, motion.room, row,
                                                         state, motion, scene.frames[state.action]))
                # The ruins' grit feels it too (pixels only).
                self.ambience_shakes = ((motion.room, 'bump' if shakes[-1][0] == -12 else 'stamp', motion.row),)
                for event in shakes:
                    state.sequence_events.remove(event)
        for room, row in loose.shake_events:
            scene.combat.shake_bones(room, row)
        loose.shake_events.clear()
        self.check_darts()
        self.check_spikes()
        self.check_scythes()
        scene.game.caverns.crush.advance(scene.level_map, motion, state,
                                       scene.frames[state.action], scene.game.caverns.plates,
                                       now=time.perf_counter())
        scene.sequence_state.sound_events.extend(scene.game.caverns.advance())
        scene.game.caverns.advance_torches(
            scene.level_renderer.cavern_program.get('torches', {}).get(str(scene.room_id), ()))
        room = scene.level_renderer.enter_room(scene.room_id, scene.game.caverns)
        scene.background, scene.foreground = room.background, room.foreground
        self.advance_ambience()
        return False

    def advance_ambience(self):
        scene = self.scene
        if getattr(scene, 'cave_ambience_enabled', False):
            from pop2.cavern_ambience import CavernAmbience
            from pop2.ledge_grit import contact_kind, touched_rim
            from pop2.ruins_ambience import RuinsAmbience

            renderer = scene.level_renderer
            previous = renderer.ambience
            last = previous.footing if isinstance(previous, (CavernAmbience, RuinsAmbience)) else None
            feet = self.prince_footing()
            renderer.advance_ambience(scene.room_id, scene.level_map, feet,
                                      self.thuds(), getattr(self, 'ambience_shakes', ()),
                                      water_contact=self.water_contact)
            ambience = renderer.ambience
            if isinstance(ambience, (CavernAmbience, RuinsAmbience)):
                if previous is not ambience and isinstance(previous, type(ambience)):
                    # The flight may continue into the adjoining view. Particles
                    # stay in their own room, and a camera cut is no foot strike.
                    ambience.ledge_grit = previous.ledge_grit
                    ambience.ledge_grit.breaks.clear()
                grit = ambience.ledge_grit
                approach = last if previous is ambience else None
                kind = contact_kind(scene, last if scene.ledge_hanging else approach, feet)
                if kind and not getattr(ambience, 'on_sand', False):
                    rim = touched_rim(scene, renderer.rooms[scene.room_id], kind)
                    if rim is not None:
                        grit.loosen(rim, kind, sandstone=isinstance(ambience, RuinsAmbience))
                grit.running_jump = feet is not None and (
                    feet.sequence == 4 and 40 <= feet.action <= 43 or grit.running_jump and feet.falling)
                if isinstance(ambience, CavernAmbience):
                    self.update_catch_dust(ambience, approach)
            self.play_ambience_sounds()

    def water_contact(self, x, first, last):
        """First visible body pixel crossed by a falling drop in the current pose."""
        from PIL import Image, ImageChops
        from pop2.caverns import cavern_clip_top, cavern_exit_clip

        scene = self.scene
        motion = scene.terrain_motion
        if motion is None or motion.room != scene.room_id:
            return None
        state, height, sprite = self.drawn_player(scene.sequence_state)
        if state.sequence_mode in (4, 5, 6, 7, 10, 12):
            return None
        action = scene.action if height is None else state.action
        if sprite is None:
            sprite = scene.player_sprite(action)
        if sprite is None:
            return None
        record = scene.frames[action]
        bounds, body_x = scene.player_draw_bounds(self, state, record, sprite, height)
        col, top = x - body_x, bounds[1]
        first, last = max(first, top, 0), min(last, bounds[3])
        if not 0 <= col < sprite.width or first > last:
            return None
        clip_bounds = scene.player_bounds() if height is None else bounds
        first = max(first, cavern_clip_top(scene.level_map, scene.room_id, motion.row, state, clip_bounds))
        exit_clip = cavern_exit_clip(scene.level_map, scene.room_id, motion.row, state, record)
        if exit_clip is not None:
            if x >= exit_clip[1]:
                return None
            first = max(first, exit_clip[0])
        if first > last:
            return None
        if height is not None and height != sprite.height:
            sprite = sprite.resize((sprite.width, height), Image.Resampling.NEAREST)
        if state.facing:
            col = sprite.width - 1 - col
        column = sprite.crop((col, first - top, col + 1, last - top + 1)).getchannel('A')
        if column.getbbox() is None:
            return None
        art = scene.level_renderer.rooms[scene.room_id]
        rect = (x, first, x + 1, last + 1)
        cover = art.actor_mask(motion.row, clip_bounds[3], state, clip_bounds, record).crop(rect)
        cover = ImageChops.lighter(cover, art.foreground.crop(rect).getchannel('A'))
        if art.floor_redraw or art.climb_redraw:
            repaint = art.draw_actor_floor_foreground(Image.new('RGBA', art.foreground.size), state, clip_bounds)
            cover = ImageChops.lighter(cover, repaint.crop(rect).getchannel('A'))
        visible = ImageChops.subtract(column, cover).getbbox()
        return first + visible[1] if visible else None

    def update_catch_dust(self, ambience, approach):
        if not self.scene.ledge_hanging:
            ambience.grip(None)
            return
        if not ambience.holding_edge:
            edge = self.edge_contact()
            ambience.grip(edge)
            if edge is not None and approach is not None:
                scuff = self.catch_wall_scuff(edge, approach)
                if scuff is not None:
                    ambience.wall_scuff = scuff
            return
        scuff = ambience.wall_scuff
        if scuff is not None and scuff.catch_toe_x is not None:
            strike = self.catch_boot_strike(scuff)
            if strike is not None:
                ambience.boot_strike = strike

    def edge_contact(self):
        from pop2.cavern_ambience import stone_at
        from pop2.opponent_generation import EMPTY_TILES

        scene = self.scene
        if scene.ledge_climbing or scene.terrain_motion is None:
            return None
        state = scene.sequence_state
        left, top, _, _ = scene.player_bounds()
        ledge = floor_y(scene.terrain_motion.row) - TILE_HEIGHT
        if abs(top - ledge) > 8:
            return None
        # On the hanging pictures the highest opaque pixels belong to the fingers.
        sprite = scene.player_sprite(state.action)
        if sprite is None:
            return None
        fingers = sprite.crop((0, 0, sprite.width, 3)).getbbox()
        if fingers is None:
            return None
        middle = (fingers[0] + fingers[2] - 1) // 2
        x = left + (sprite.width - 1 - middle if state.facing else middle)
        side = -1 if state.facing else 1
        # The hands must straddle an exposed lip. A wall face and the bridge
        # can play contact pictures too, but neither sheds stone from an edge.
        row = scene.terrain_motion.row - 1
        space = scene.level_map.tile(scene.room_id, character_column(x + side * CAVERN_LIP_REACH), row)
        if space.kind not in EMPTY_TILES or not stone_at(scene.level_map, scene.room_id, x - side * CAVERN_LIP_REACH, row):
            return None
        return x, top + fingers[1] + 1, side

    def catch_wall_scuff(self, edge, approach):
        """Dust where a sideways catch presses the tunic against solid cave rock (tile 20)."""
        from pop2.cavern_contact_dust import WallScuff
        from pop2.opponent_generation import EMPTY_TILES

        scene = self.scene
        state = scene.sequence_state
        hand_x, _, side = edge
        # The catch snaps him into pose 80. A descent, a vertical reach and
        # the small swings while he holds on have no incoming body strike.
        closing = (approach.x - state.target_x) * side
        if ((state.sequence_id, state.action) != (15, 80) or approach.on_floor
                or not 8 <= closing <= TILE_WIDTH):
            return None
        row = scene.terrain_motion.row
        wall = scene.level_map.tile(scene.room_id, character_column(hand_x - side * CAVERN_LIP_REACH), row)
        space = scene.level_map.tile(scene.room_id, character_column(hand_x + side * CAVERN_LIP_REACH), row)
        if wall.room is None or space.room is None or wall.kind != 20 or space.kind not in EMPTY_TILES:
            return None
        # His tucked boots and outstretched fingers both project past his
        # chest. Read the wall-facing outline of the tunic on the catch image.
        sprite = scene.player_sprite(state.action)
        chest_y = sprite.height * 7 // 16
        chest = sprite.crop((0, chest_y, sprite.width, chest_y + 1)).getbbox()
        if chest is None:
            return None
        left, top, _, _ = scene.player_bounds()
        x = left + (sprite.width - 1 - chest[0] if state.facing else chest[0])
        if not 0 <= (hand_x - x) * side <= CAVERN_LIP_REACH:
            return None
        toe = self.boot_tip(sprite, left, top, state.facing)
        return WallScuff(x - side, top + chest_y, side, brush_from=edge[:2],
                         catch_toe_x=toe[0] if toe else None)

    @staticmethod
    def boot_tip(sprite, left, top, facing):
        # The lowest eight rows of the catch and hanging pictures contain the
        # shoes. The forwardmost opaque column finds the pointed toe, including
        # its height when one boot folds behind the other.
        start = max(0, sprite.height - 8)
        shoes = sprite.crop((0, start, sprite.width, sprite.height))
        box = shoes.getbbox()
        if box is None:
            return None
        u = box[0]
        tip = shoes.crop((u, 0, u + 1, shoes.height)).getbbox()
        x = left + (sprite.width - 1 - u if facing else u)
        return x, top + start + (tip[1] + tip[3] - 1) // 2

    def catch_boot_strike(self, scuff):
        from pop2.cavern_contact_dust import BootStrike

        scene = self.scene
        state = scene.sequence_state
        if not scene.ledge_climbing and (state.sequence_id, state.action) == (15, 80):
            return None  # The catch picture is still held.
        before = scuff.catch_toe_x
        scuff.catch_toe_x = None
        side = -1 if state.facing else 1
        if scene.ledge_climbing or side != scuff.side or not 87 <= state.action <= 99:
            return None
        sprite = scene.player_sprite(state.action)
        if sprite is None:
            return None
        left, top, _, _ = scene.player_bounds()
        toe = self.boot_tip(sprite, left, top, state.facing)
        if toe is None:
            return None
        x, y = toe
        # The chest marked this exposed face at the catch. Only an inward
        # swing that actually reaches it can dislodge another piece of rock.
        if (before - x) * side < 4 or abs(x - scuff.x) > 4:
            return None
        return BootStrike(x - side, y, side, brush_from=(scuff.x, scuff.y))

    def play_ambience_sounds(self):
        """The ambience's own sounds this tick (the ruins' bat waking), at the effects'
        volume."""
        sounds = getattr(self.scene.level_renderer.ambience, 'sounds', None)
        if not sounds:
            return
        audio = getattr(self.scene, 'audio', None)
        if audio is not None:
            for kind, pan in sounds:
                audio.play_ambient(kind, pan)
        sounds.clear()

    def prince_footing(self):
        """Where the Prince's feet are, for the dust they raise. Only read."""
        return prince_footing(self.scene)

    def thuds(self):
        """What came down in this room this tick, for the dust. The tiles are taken, as
        the exit's ticks do not move them on."""
        from pop2.cavern_ambience import door_coming_down, tile_landing

        scene = self.scene
        caverns = scene.game.caverns
        thuds = [door_coming_down(scene.level_map.tile(room, cell % 10, cell // 10).kind, cell, slammed)
                 for (room, cell), slammed in caverns.plates.shut if room == scene.room_id]
        thuds.extend(tile_landing(cell) for room, cell in caverns.loose.landed if room == scene.room_id)
        caverns.loose.landed.clear()
        thuds.extend(self.crush_slam())
        return thuds

    def crush_slam(self):
        """A gate coming down on the Prince stops on him, so it never says it shut: its
        slam is the crush's, drawn at SLAM_AT_MS. Yields its dust once, the tick it lands."""
        from pop2.cavern_ambience import GATE, door_coming_down
        from pop2.gate_crush import SLAM_AT_MS

        scene = self.scene
        crush = scene.game.caverns.crush
        # The environment is made afresh each time, so the scene keeps what was seen.
        seen = getattr(scene, 'cave_crush_seen', None)
        scene.cave_crush_seen = None if crush.key is None else (crush.key, crush.elapsed_ms)
        if (crush.key is not None and seen is not None and seen[0] == crush.key and crush.room == scene.room_id
                and seen[1] < SLAM_AT_MS <= crush.elapsed_ms):
            room, cell = crush.key
            if room == scene.room_id:
                yield door_coming_down(GATE, cell, True)

    def frame_start(self):
        scene = self.scene
        scene.slab_crush_poses = {}
        caverns = scene.game.caverns
        if caverns is None:
            return
        state = scene.sequence_state
        audio = getattr(scene, 'audio', None)
        # GenCtrl 6:0fea-0ff2 reads the displayed stair pose before AnimChar.
        if (scene.game.level.kind in (3, 4) and audio is not None
                and state.source_sequence_id == 70 and state.action == 224):
            audio.add_song(self.end_song)
        for actor in (scene.combat.player, *scene.combat.active_guards()):
            state = actor.state
            if state.hit_flash and state.sequence_mode == 8:
                state.sequence_mode = 0
            state.hit_flash = False
        scene.sequence_state.sound_events.extend(caverns.spikes.advance(scene.level_map, scene.room_id))
        scene.sequence_state.sound_events.extend(caverns.plates.darts.advance(
            scene.level_map, scene.room_id, scene.player_collision_bounds(), scene.sequence_state))
        # FrameAdv 2:622c-6230 moves existing debris before AnimTrobs.
        cues, blocks = caverns.loose.advance_falling(scene.level_map, scene.sequence_state,
                                                    scene.terrain_motion, scene.frames[scene.action])
        scene.sequence_state.sound_events.extend(cues)
        for room, row in caverns.loose.shake_events:
            scene.combat.shake_bones(room, row)
        caverns.loose.shake_events.clear()
        ruins = getattr(scene.combat, 'ruins', None)
        if ruins is not None:
            ruins.crush_offscreen(scene.combat, blocks)
        else:
            scene.combat.crush_offscreen(blocks)
        actors = (scene.combat.player, *scene.combat.active_guards(),
                  *(scene.combat.visible_ruins() if ruins is not None else ()))
        for block in blocks:
            for actor in actors:
                state, motion = actor.state, actor.terrain_motion
                special = getattr(actor, 'ruins', None) is not None
                if special:
                    # Ruins actors keep their physical room/row in Fighter;
                    # their controller owns motion, not RooftopPhysics.
                    motion = SimpleNamespace(room=actor.room, row=actor.row)
                record = (scene.frames[state.action] if actor is scene.combat.player else
                          ruins.record(actor, scene.combat) if special else
                          scene.guard_art.frames[guard_frame_index(state.action)])
                damage = 1 if state.actor_type == 0 else 100
                sequence = crush_sequence(state, actor.life <= damage)
                body_hit = False
                if (scene.game.level.kind == 2 and state.actor_type == 2
                        and actor is not scene.combat.player and motion is not None):
                    # User-approved temple exception: a slab visibly hitting
                    # a guard kills him even during the native mode-5 advance
                    # exemption or a supporting-foot change (room14 -> 13).
                    # Keep the approved horizontal body sweep, but do not
                    # crush before ContactChar5:3642's ordinary head plane.
                    body_hit = (block.y > floor_y(motion.row) + state.current_y - 57
                        and floor_hits_body(block, motion,
                            scene.guard_art.bounds(state, floor_y(motion.row)), actor.alive))
                    if body_hit:
                        sequence = 22
                if (motion is None or not (body_hit or floor_hits_actor(block, motion, state, record, actor.alive))
                        or actor is scene.combat.player and getattr(scene, 'god_mode', False)
                        or sequence is None):
                    continue
                # Crushed 6:28f0: one life for the Prince, fatal for an
                # ordinary guard; survivors use SEQS:52, not sword recoil.
                point = impact(scene, actor)
                actor.life = max(0, actor.life - damage)
                if special:
                    # Crushed6:2934/2950-2980: SetCharFloor, then146 for
                    # heads or169 for serpents. This is not sword-hit death.
                    if state.actor_type in (7, 8) and sequence == 146:
                        scene.slab_crush_poses[id(actor)] = (actor, state.action)
                    ruins.set_floor(actor)
                    ruins.jump(actor, sequence)
                    if ruins.banked is actor:
                        ruins.banked = None
                    continue
                state.current_y = 0
                motion.falling = False
                actor.recovering = actor.alive
                if actor.skeleton is not None:
                    actor.skeleton.collapse(actor, encounter=scene.combat)
                    actor.runtime.next_frame()
                    continue
                scene.physics.select(actor.runtime, sequence)
                if actor.alive:
                    state.sound_events.append(300)
                else:
                    motion.dead = True
                    if actor is scene.combat.player:
                        scene.death.begin(3, scene=scene, cause='slab', point=point)
                if actor is scene.combat.player:
                    # The crush replaces a climb/descent before its normal
                    # completion can retire the host ledge controller. Leaving
                    # it active swallows movement even after recovery reaches
                    # idle (and need not involve a subsequent wall bump).
                    scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
                    scene.ledge_climb_requested = False
                    scene.ledge_grip_delay = 0
                    scene.run_active = scene.run_stop_requested = scene.run_cycle_boundary_pending = False
                    scene.action, scene.player_x = state.action, state.target_x
        for room, cell, kind in caverns.loose.plate_events:
            rubble = caverns.loose.tiles.get((room, cell))
            scene.sequence_state.sound_events.extend(caverns.plates.impact(
                scene.level_map, room, cell, kind, sword_type=scene.game.sword_type,
                rubble=rubble[1] if rubble is not None else None))
        caverns.loose.plate_events.clear()
        caverns.loose.advance_tiles(scene.level_map)
        scene.sequence_state.sound_events.extend(caverns.scythes.advance(scene.level_map))
        scene.sequence_state.sound_events.extend(caverns.plates.advance(
            scene.level_map, scene.sequence_state, scene.terrain_motion, scene.frames[scene.action]))
        self.advance_relief(caverns)
        stopped = set(caverns.plates.stopped_sounds)
        if stopped:
            scene.sequence_state.sound_events[:] = [
                cue for cue in scene.sequence_state.sound_events if cue not in stopped]
        if getattr(scene, "audio", None) is not None:
            for cue in caverns.plates.stopped_sounds:
                if cue != 17 or not scene.audio.split_mechanisms:
                    scene.audio.stop_sound(cue)
        caverns.plates.stopped_sounds.clear()

    def check_spikes(self):
        scene = self.scene
        spikes = scene.game.caverns.spikes
        for actor in (scene.combat.player, *scene.combat.active_guards()):
            state, motion = actor.state, actor.terrain_motion
            if motion is None:
                continue
            player = actor is scene.combat.player
            record = (scene.frames[state.action] if player else
                      scene.guard_art.frames[guard_frame_index(state.action)])
            caught = getattr(scene, 'spike_catch_contact', None) if player else None
            caught_bounds, caught_column = caught or (None, None)
            bounds = (caught_bounds or scene.player_bounds() if player else
                      scene.guard_art.bounds(state, floor_y(motion.row)))
            spikes.approach(scene.level_map, motion, state, record, bounds, actor.sword_drawn,
                            supporting_column=caught_column)
            if player and getattr(scene, 'god_mode', False):
                continue
            collision = (caught_bounds or scene.player_collision_bounds() if player else
                         scene.guard_art.collision_bounds(state, floor_y(motion.row), actor.sword_drawn))
            width = collision[2] + 1 - collision[0]
            hit = spikes.contact(scene.level_map, motion, state, record, collision,
                                 actor.alive, actor.sword_drawn,
                                 rock_near=lambda tile, facing=state.facing, width=width:
                                 scene.level_map.slide_rock_near_spikes(tile, facing, width),
                                 supporting_column=caught_column)
            if hit is not None:
                self.impale(actor, *hit)

    def impale(self, actor, sequence, x):
        """5:3cee after a spike hit: the actor is pinned at X and dies."""
        scene = self.scene
        state, motion = actor.state, actor.terrain_motion
        player = actor is scene.combat.player
        point = impact(scene, actor)
        state.target_x = x
        state.current_x = state.target_x
        state.current_y = state.horizontal_velocity = state.vertical_velocity = 0
        state.facing = 0
        actor.life, actor.recovering = 0, False
        motion.dead, motion.falling = True, False
        if not player:
            sequence = 189 if sequence == 54 else 188
            actor.targetable = False
        scene.physics.select(actor.runtime, sequence)
        state.sound_events.append(281)
        if player:
            scene.clear_keys(None)
            scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
            scene.death.begin(4, scene=scene, cause='spikes', point=point)
            scene.death.music_method = 4
            scene.action, scene.player_x = state.action, state.target_x
            scene.status.set('Defeated')

    def check_scythes(self):
        scene = self.scene
        # FrameAdv 2:63f4-63fe and 2:664a-664e (ruins, and the temple's case
        # falls through to them): 5:57bc may start a scythe, then
        # CheckScytheHit 5:588a, which the Prince skips while invulnerable
        # (a5-0x4f90).
        if scene.game.level.kind not in (2, 4) or 'scythes' not in scene.level_renderer.cavern_program:
            return  # An import before the scythes' drawing: leave them still.
        from pop2.scythes import CUT_SEQUENCE, CUT_SOUND

        scythes = scene.game.caverns.scythes
        for actor in (scene.combat.player, *scene.combat.active_guards()):
            state, motion = actor.state, actor.terrain_motion
            if motion is None or not actor.alive:
                continue
            player = actor is scene.combat.player
            record = (scene.frames[state.action] if player else
                      scene.guard_art.frames[guard_frame_index(state.action)])
            caught_column = getattr(scene, 'scythe_catch_column', None) if player else None
            scythes.trigger(scene.level_map, motion, state, record, supporting_column=caught_column)
            if player and getattr(scene, 'god_mode', False):
                continue
            bounds = (scene.player_collision_bounds() if player else
                      scene.guard_art.collision_bounds(state, floor_y(motion.row), actor.sword_drawn))
            if not scythes.cut(scene.level_map, motion, state, bounds, record):
                continue
            point = impact(scene, actor)
            # 5:5942-597e: SEQS 113 and death method 5 for the Prince, SEQS
            # 190 for a guard; DecLifePts(100) and sound 278.
            actor.life = 0
            motion.dead = True
            actor.recovering = False
            state.sound_events.append(CUT_SOUND)
            scene.physics.select(actor.runtime, CUT_SEQUENCE if player else 190)
            # Both cut sequences begin with -19 (SetCharFloor 4:31fa),
            # immediately executed by AnimChar at 5:596e, even during a jump.
            state.current_y = 0
            motion.falling = False
            if player:
                scene.clear_keys(None)
                scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
                scene.run_active = scene.run_stop_requested = scene.run_cycle_boundary_pending = False
                scene.death.begin(5, scene=scene, cause='scythe', point=point)
                scene.action, scene.player_x = state.action, state.target_x
                scene.status.set('Defeated')
            else:
                actor.targetable = False

    def check_darts(self):
        scene = self.scene
        from pop2.darts import dart_death

        darts = scene.game.caverns.plates.darts
        for actor in (scene.combat.player, *scene.combat.active_guards()):
            state, motion = actor.state, actor.terrain_motion
            if motion is None:
                continue
            player = actor is scene.combat.player
            bounds = (scene.player_collision_bounds() if player else
                      scene.guard_art.collision_bounds(state, floor_y(motion.row), actor.sword_drawn))
            if not darts.contacts(motion.room, state, bounds) or not actor.alive:
                continue
            if player and getattr(scene, 'god_mode', False):
                continue
            # DoCharHurt stores the maximum pending wound, not one life per
            # projectile when multiple darts contact the actor in one update.
            actor.life -= 1
            state.hit_flash = True
            if actor.alive:
                # A nonfatal dart does not select a hurt pose or stop a run.
                state.sequence_mode = 8  # CheckDartHit 8:3154-3156.
                state.sound_events.extend((29 if player else 59, 66))
                continue
            if actor.skeleton is not None:
                actor.skeleton.collapse(actor, encounter=scene.combat)
                actor.runtime.next_frame()
                state.sound_events.append(66)
                continue
            record = (scene.frames[state.action] if player else
                      scene.guard_art.frames[guard_frame_index(state.action)])
            point = impact(scene, actor)
            sequence, offset = dart_death(scene.level_map, motion, state, record)
            state.target_x += offset
            state.current_x = state.target_x
            state.current_y = state.vertical_velocity = 0
            if sequence == 18:
                motion.row += 1
                state.current_y -= TILE_HEIGHT
            motion.dead, motion.falling = sequence != 18, sequence == 18
            motion.hit_fall = sequence == 18
            actor.recovering = False
            if player and sequence == 85:
                # The supported death selects the track after the Prince's
                # animation pass. The hit update still draws the running pose.
                state.select(sequence)
            else:
                scene.physics.select(actor.runtime, sequence)
            if sequence == 98:
                state.sound_events.append(12)
            state.sound_events.append(66)
            if player:
                scene.clear_keys(None)
                scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
                scene.death.begin(0, scene=scene, cause='dart', point=point)
                scene.death.music_method = 0
                scene.action, scene.player_x = state.action, state.target_x
                scene.status.set('Defeated')
            else:
                actor.row = motion.row
                actor.targetable = False

    def exit_scenery(self):
        scene = self.scene
        # The main loop (2:6100-6134) still runs FrameAdv while the exit song
        # plays, so flasks, lava, torches and moving gates keep animating.
        caverns = scene.game.caverns
        if caverns is None or getattr(scene, "level_map", None) is None:
            return
        from pop2.caverns import cavern_flask_instances

        program = scene.level_renderer.cavern_program
        state = scene.sequence_state
        caverns.potions.advance((tile.room, tile.row * 10 + tile.column)
            for _command, tile in cavern_flask_instances(program, scene.room_id, scene.level_map))
        caverns.lava.enter_room(scene.room_id, program.get('lava', {}).get('rooms', {}).get(str(scene.room_id), ()))
        state.sound_events.extend(caverns.lava.advance())
        state.sound_events.extend(caverns.spikes.advance(scene.level_map, scene.room_id))
        state.sound_events.extend(caverns.plates.advance(scene.level_map))
        state.sound_events.extend(caverns.scythes.advance(scene.level_map))
        caverns.advance_torches(program.get('torches', {}).get(str(scene.room_id), ()))
        room = scene.level_renderer.enter_room(scene.room_id, caverns)
        scene.background, scene.foreground = room.background, room.foreground
        self.advance_ambience()
        if getattr(scene, "audio", None) is not None:
            scene.audio.drain(state, gate_events=self.gate_audio())
            # The tick's audio phase does not run while the song plays; the
            # drained cues (a gate shutting, spikes, lava) must still sound.
            scene.audio.flush()
        else:
            state.sound_events.clear()

    def finish_exit(self):
        scene = self.scene
        if scene.game.level.number == 3:
            scene.start_discovery()
        elif scene.game.level.number == 4:
            scene.finish_level_four()
        elif scene.game.level.number == 5:
            # CheckPlayNIS(5, 6) shows the carpet scene (NIS 1), then
            # RestartGame loads level six.
            self.finish_via_story(6)
        else:
            scene.start_ending()

    def exit_song(self):
        # 6:0fea-0ff2 adds the end song only at the stairs' frame 224; the
        # carpet (SEQS 128's -16 at frame 295) leaves with FlyinRug playing.
        scene = self.scene
        if (carpet_room(scene.game.level.number, scene.room_id)
                and scene.sequence_state.action == RIDE_FRAME):
            return None
        return self.end_song

    def finish_via_story(self, following):
        from pop2.caverns import scenery_available

        scene = self.scene
        if scenery_available(following):
            scene.finish_level_via_story(scene.game.level.number, following)
        else:
            scene.game.exit = None
            scene.status.set(f'Level {following} needs a reimport of the game files')

    def controls(self):
        self.carpet_controls()

    def carpet_controls(self):
        scene = self.scene
        caverns = scene.game.caverns
        motion, state = scene.terrain_motion, scene.sequence_state
        if (caverns is None or motion is None or not carpet_room(scene.game.level.number, motion.room)
                or motion.falling):
            return False
        carpet = caverns.carpet
        if state.action == 109 and state.source_sequence_id not in (17, 20) and scene.combat.player.alive:
            # GenCtrl 6:09b4-09fe: crouching on the carpet tile, or just right
            # of it, sits down (8:14ae).
            column = scene.combat._supporting_column(scene.combat.player)
            if CARPET_TILE in (scene.level_map.tile(motion.room, column, motion.row).kind,
                               scene.level_map.tile(motion.room, column - 1, motion.row).kind):
                scene.clear_keys(None)
                # GenCtrl selects before the tick's AnimChar advances it.
                state.select(SIT_SEQUENCE)
                state.target_x = state.current_x = scene.player_x = carpet.sit_x(state.facing)
                caverns.plates.songs.append(OPEN_SONG if self.cave_bars_open() else CLOSED_SONG)
                return True
        if state.action == RIDE_FRAME:
            carpet.advance()  # DrawObjCarpet 8:11a4 counted the last drawing.
            sound, crash, kill = carpet.sit(floor_y(motion.row) + state.current_y, self.cave_bars_open())
            if sound is not None:
                state.sound_events.append(sound)
            if crash:
                # 8:1456-1474: Y 39, hidden mode 10, SEQS 129.
                state.current_y = 39 - floor_y(motion.row)
                state.select(CRASH_SEQUENCE)
                state.sequence_mode = 10
            if kill and scene.combat.player.alive and not getattr(scene, 'god_mode', False):
                # 8:1486-1498: DecLifePts(100) and death method 9.
                scene.combat.player.life = 0
                scene.death.begin(9, scene=scene, cause='carpet')
                scene.status.set("Defeated")
        return False

    def cave_bars_open(self):
        scene = self.scene
        # IsCaveBarsOpen 8:157a: tile (3, 6, 0) phase >= 3.
        return scene.level_map.tile(CARPET_ROOM, 6, 0).foreground & 7 >= 3

    def advance_relief(self, caverns):
        scene = self.scene
        motion = scene.terrain_motion
        for room, cell in caverns.plates.slam_sounds:
            # AddGateSound 5:3828-388e: a slam (sound 20) of level five's room-7
            # gate adds BrgDoor (120), unless it plays or the Prince stands in
            # room 7 left of column 3.
            audio = getattr(scene, "audio", None)
            if (scene.game.level.number == 5 and room == 6
                    and not (audio is not None and audio.song_playing(120))
                    and not (motion is not None and motion.room == 6
                             and scene.combat._supporting_column(scene.combat.player) < 3)):
                caverns.plates.songs.append(120)
        for room, cell in caverns.plates.slams:
            if self.shut_out_opponents(room, cell):
                caverns.phew_countdown = 4
        # FrameAdv 2:640c-6446: when the countdown reaches zero, a living
        # Prince outside modes 3/4 sighs (sound 110) once per level.
        countdown = caverns.phew_countdown
        if countdown < 0:
            return
        state = scene.sequence_state
        if countdown == 0 and scene.combat.player.alive and state.animation_state not in (3, 4):
            state.sound_events.append(110)
            caverns.phew_countdown = -2
        else:
            caverns.phew_countdown -= 1

    def shut_out_opponents(self, room, cell):
        scene = self.scene
        # 5:4766-489c: in level four, a slammed gate in the Prince's room and
        # row, under five columns away, with the living opponents of that row
        # all on its far side.
        motion = scene.terrain_motion
        if (scene.game.level.number != 4 or scene.game.caverns.phew_countdown == -2
                or motion is None or room != motion.room or cell // 10 != motion.row):
            return False
        from pop2.combat import _native_alive

        gate, prince = cell % 10, scene.combat._supporting_column(scene.combat.player)
        if abs(gate - prince) >= 5:
            return False
        result = False
        for guard in scene.combat.active_guards():
            if guard.row != motion.row or guard.room != room or not _native_alive(guard):
                continue
            column = scene.combat._supporting_column(guard)
            if (column <= gate) if gate < prince else (column > gate):
                result = True
            else:
                return False
        return result

    def scenery_layer(self, frame, motion):
        from pop2.caverns import draw_carpet

        scene = self.scene
        state = scene.sequence_state
        return draw_carpet(frame, scene.room_id, scene.game.caverns,
                           (state.target_x, floor_y(motion.row) + state.current_y,
                            state.facing, state.action) if motion.room == scene.room_id else None,
                           level_number=scene.game.level.number)

    def draw_sag(self, actor):
        scene = self.scene
        # 8:063e lowers a character standing on a plank by its sag; the port
        # applies it to drawing only.
        game = getattr(scene, "game", None)
        motion = getattr(actor, "terrain_motion", None)
        if (getattr(game, "caverns", None) is None or motion is None or game.level.number != 5
                or getattr(scene, "level_map", None) is None or motion.falling):
            return 0
        record = (scene.frames[actor.state.action] if actor is scene.combat.player else
                  scene.guard_art.frames[guard_frame_index(actor.state.action)])
        return bridge_sag(scene.level_map, motion.room, scene.combat._supporting_column(actor),
                          motion.row, actor.state.action, record)

    def drawn_player(self, state):
        drawn, height = self.scene.game.caverns.crush.actor(state)
        terminal = getattr(self.scene, 'jump_descent_frame', None)
        if height is None and terminal is not None:
            if state.source_sequence_id == 21 and state.action == 102:
                return terminal, self.scene.player_sprite(terminal.action).height, None
            if (state.source_sequence_id == 47 and 50 <= state.action <= 52
                    or state.source_sequence_id == 7 and state.action == terminal.action == 102):
                from pop2.jump_descent import wall_slip_sprite

                sprite = wall_slip_sprite(state.action, self.scene.player_sprite)
                return terminal, sprite.height, sprite
        return drawn, height, None

    def display_life(self, life):
        scene = self.scene
        return scene.game.caverns.crush.display_life(scene.sequence_state, life)

    def gate_audio(self):
        events = tuple(self.scene.game.caverns.plates.gate_sounds)
        self.scene.game.caverns.plates.gate_sounds.clear()
        return events

    def ambient_audio(self, audio, motion, *, special=None):
        scene = self.scene
        in_carpet_room = carpet_room(scene.game.level.number, scene.room_id)
        # CUST entry 8:0d50 requests 114 once; leave 8:0d5c -> 14f0 stops it.
        audio.room_song((scene.game.level.number, scene.room_id),
                        ROOM_SONG if in_carpet_room and scene.game.caverns.carpet.counter == 0 else None)
        if scene.level_complete:
            return
        fighting = not scene.peaceful and scene.combat.opponent_to_fight(native_alive=True)
        contact = floor_contact_x(scene.sequence_state.target_x,
                                 scene.sequence_state.facing, scene.frames[scene.action])
        for guard in scene.combat.guards:
            skeleton = guard.skeleton
            if (skeleton is not None and skeleton.victory_pending and not fighting
                    and scene.combat.player.alive and 0 < skeleton.timer < 116
                    and not any(audio.sound_playing(cue) for cue in (61, 68, 69))):
                audio.add_song(63)
                skeleton.victory_pending = False
            flame = guard.flame_sword
            if flame is not None and flame.song_pending:
                from pop2.flame_sword import FALL_SONG

                # FlameSwordDecLifePts 4:1cb6: AddSong(238) as it drops.
                audio.add_song(FALL_SONG)
                flame.song_pending = False
            if skeleton is not None and skeleton.rise_song_pending:
                # SkelDoneShaking 4:1b1c-1b30: AddSong(112) unless playing.
                if not audio.song_playing(112):
                    audio.add_song(112)
                skeleton.rise_song_pending = False
        self.room_ambient(audio, motion, fighting, contact,
                          special=special, special_when_idle=special is not None)

    def player_died(self):
        scene = self.scene
        if scene.sequence_state.source_sequence_id == 118:
            scene.game.caverns.crush.begin(scene.combat.player.life)


# Level eight's throne room (native room 9) and its vision (6:14ec-152a,
# 4:3dd0-3df6, 7:38ca).
THRONE_ROOM = 8
THRONE_COLLAPSE_SEQUENCE = 237
THRONE_WAKE_SEQUENCE = 231


class Ruins(Caverns):
    """Levels six and seven (kind 4)."""

    end_song = 124

    def ambient_audio(self, audio, motion):
        # PlayAmbient 5:4fd0 with the ruins' bank (LEVL 0x2186 = 4: groups
        # 139-154, 155-170, combat 171-174) and the room table at 0x424a.
        scene = self.scene
        if scene.level_complete:
            return
        fighting = not scene.peaceful and scene.combat.opponent_to_fight(native_alive=True)
        contact = floor_contact_x(scene.sequence_state.target_x,
                                 scene.sequence_state.facing, scene.frames[scene.action])
        # SpecialMusic 5:5418-5436: Throne1 replaces ordinary ambience even
        # outside combat, until the Prince has his father's sword.
        throne = (scene.game.level.number == 8 and scene.room_id == THRONE_ROOM
                  and scene.game.sword_type != 1)
        self.room_ambient(audio, motion, fighting, contact,
                          special=180 if throne else None, special_when_idle=throne)
        # Pose 224 is on screen for one update before GenCtrl asks for
        # the victory theme. Give the mixer that interval to lower the old song.
        if scene.sequence_state.source_sequence_id == 70 and scene.sequence_state.action == 224:
            audio.prepare_ruins_exit(scene.current_animation_interval_ms() / 1000)

    def after_actors(self, frame, player_bounds):
        """The optional ambience's grit bouncing off the Prince, over him (pixels only)."""
        scene = self.scene
        ambience = scene.level_renderer.ambience
        if (not getattr(scene, 'cave_ambience_enabled', False) or ambience is None
                or ambience.room != scene.room_id or not hasattr(ambience, 'over_actors')):
            return frame
        return ambience.over_actors(frame, player_bounds)

    def entered_room(self):
        super().entered_room()
        scene = self.scene
        ruins = getattr(scene.combat, 'ruins', None) if scene.combat is not None else None
        if ruins is None:
            return
        caverns = scene.game.caverns
        if scene.game.level.number == 8 and scene.room_id == THRONE_ROOM and not caverns.throne_done:
            # The throne room's enter hook 7:3864-38a2 (CUST kind 34).
            if scene.combat._supporting_column(scene.combat.player) < 9:
                ruins.songs.append(180)  # Throne1
            elif not caverns.throne_seen:
                ruins.songs.append(179)  # SeeThron, once (a5-0x4ff6)
                caverns.throne_seen = True
        if scene.game.level.number != 9:
            return
        # The enter hook 7:37d6 of CUST kinds 20/21 (level nine's native
        # rooms 2 and 16), with the Prince's column. Chasm292 belongs to
        # gameplay here; the cutscene uses its separate ToTempl2 theme.
        column = scene.combat._supporting_column(scene.combat.player)
        if scene.room_id == 15 and column >= 9:
            ruins.songs.append(292)
        elif scene.room_id == 1 and column < 5 and not ruins.room_two_song:
            ruins.songs.append(185)
            ruins.room_two_song = True

    def queue_songs(self, audio):
        super().queue_songs(audio)
        ruins = getattr(self.scene.combat, 'ruins', None) if self.scene.combat is not None else None
        if ruins is not None:
            for cue in ruins.songs:
                if audio is not None and not audio.song_playing(cue):
                    audio.add_song(cue)
            ruins.songs.clear()

    def frame_start(self):
        super().frame_start()
        combat = getattr(self.scene, 'combat', None)
        if combat is not None and getattr(combat, 'ruins', None) is not None:
            # FrameAdv step 4 and the drawn objects come before the Prince.
            combat.ruins.before_prince(combat)

    def room_crossed(self, old_room, room):
        if self.scene.game.level.number == 6 and old_room == 26 and room == 27:
            self.leave_cliff()
            return True
        return False

    def leave_cliff(self, warp=False):
        # A development warp to room 3 replays the same arrival, so its door
        # still slams behind the Prince, but as a fresh entry: guards,
        # checkpoint, keys and music start over like any other warp.
        scene = self.scene
        # CutChar 6:4d7c-4d92 -> S07_373E: leaving level six's cliff (native
        # room 27) to the left, the Prince steps out of native room 3's door
        # at column 4, row 2, facing right with SEQS 5 (FirstFrame 2:5f36).
        # Load the open backdrop before drawing the arrival. The same tick's
        # later level-events phase must not consume its first visible frame.
        scene.game.caverns.start_entry()
        held = (list(scene.held_directions), scene.up_held, scene.down_held,
                scene.shift_held, scene.ctrl_held)
        # This is a continuous room cut, so retain the cliff's music cursor.
        scene.jump_to_room(2, 2, 4 * TILE_WIDTH + 22, 1, reset_guards=warp,
                          preserve_checkpoint=not warp, redraw=False, keep_music=not warp)
        scene.start_sequence(5)
        if warp:
            held = ([], False, False, False, False)
        # The keys stay held through the cut. 7:379a-379e then calls
        # ClearControls and zeroes the modifier: a key still held is a fresh
        # request, so a held Left turns into a run at SEQS 5's pose 48.
        (scene.held_directions, scene.up_held, scene.down_held,
         scene.shift_held, scene.ctrl_held) = held
        scene.sample_keyboard()
        scene.directional_input = DirectionalInput()
        scene.sequence_runtime.next_frame()
        scene.action = scene.sequence_state.action
        scene.render()

    def finish_exit(self):
        scene = self.scene
        if scene.game.level.number in (6, 7, 8):
            self.finish_via_story(scene.game.level.number + 1)
        elif scene.game.level.number == 9:
            # CheckPlayNIS(9, 10) shows NIS 2, the ride to the temple, whose
            # last shot is level ten's room 22; RestartGame then loads level
            # ten there (SetKidDefaults 2:5dee). Without the temple scenery
            # the game stops after the ride.
            from pop2.caverns import scenery_available

            def finish(keep_music=False):
                scene.game.exit = None
                if scenery_available(10):
                    scene.enter_next_level(10, keep_music=keep_music)
                else:
                    scene.level_complete = True
                    scene.status.set('Level 9 complete')
            # The ride runs as a scene: the completed level must not keep
            # calling this exit while it plays.
            scene.game.exit = None
            scene.level_complete = False
            if not scene.start_temple_ride(finish):
                finish()
        else:
            scene.start_ending()

    def controls(self):
        super().controls()
        scene = self.scene
        self.throne_vision()
        # GenCtrl 6:06b4-06e0: crouched (109) or crawling (246-261) in the
        # ruins, RuinSetCreviceRevealed 7:3404 uncovers the crevice ahead.
        caverns, motion, state = scene.game.caverns, scene.terrain_motion, scene.sequence_state
        if (caverns is None or motion is None or scene.game.level.kind != 4
                or not (state.action == 109 or 246 <= state.action <= 261)
                or not scene.combat.player.alive):
            return
        from pop2.crevices import front_crevice_group

        column = character_column(floor_contact_x(state.target_x, state.facing, scene.frames[state.action]))
        for room, cell in front_crevice_group(scene.level_map, motion.room, column, motion.row,
                                              state.facing, state.selected_sequence_id):
            foreground = scene.level_map.tile(room, cell % 10, cell // 10).foreground
            if not caverns.loose.tiles.get((room, cell), (0, 0))[1] & 0x80:
                # 7:344a only redraws a cell it uncovers now (every crevice
                # starts covered, InitState 3:5dce).
                caverns.loose.redrawn.add((room, cell))
            caverns.loose.tiles[room, cell] = CREVICE_TILE, foreground | 0x80

    def throne_vision(self):
        """4:3dd0-3df6: collapsed at the throne (SEQS 237, pose 185) in
        level eight's room 9, 7:38ca shows NIS 6 and wakes the Prince."""
        scene = self.scene
        state = scene.sequence_state
        if (scene.game.level.number != 8 or scene.room_id != THRONE_ROOM
                or state.selected_sequence_id != THRONE_COLLAPSE_SEQUENCE or state.action != 185):
            return
        if not scene.start_vision(self.wake_from_vision):
            # Without the imported scene the Prince wakes at once.
            self.wake_from_vision()

    def wake_from_vision(self):
        # 7:391c-395e after PlayNIS(6): facing right, SEQS 231 on the floor,
        # full life, logical sword word1 (a5-0x500a); song 182 (39d4),
        # which the scene usually leaves playing.
        scene = self.scene
        state, caverns = scene.sequence_state, scene.game.caverns
        state.facing = 1
        scene.start_sequence(THRONE_WAKE_SEQUENCE)
        # 7:39ca-39d0: ClearControls and a zero modifier. Presses made during
        # the collapse are gone; a key still held is a fresh request.
        scene.directional_input = DirectionalInput()
        scene.modifier_input = 0
        state.current_y = state.vertical_velocity = 0
        player = scene.combat.player
        player.life = player.max_life
        scene.game.sword_type = 1
        player.sword_lost = False
        caverns.throne_done = True
        # 7:3958 changes the logical word without LoadSwordSet. Keep the
        # old sword art loaded and the floor item until actual pickup
        # (6:152c-1552), which consumes the item and reloads the artwork.
        scene.combat.ruins.songs.append(182)
        scene.status.set("The father's sword")

    def exit_entry(self):
        scene = self.scene
        # Opcode -16 (4:2f3e-2f56): leaving at character column >= 6 opens
        # level seven at its upper entrance (a5-0x500c = 2).
        return 2 if character_column(scene.sequence_state.target_x) >= 6 else 1


class Temple(PlayerShadow, Caverns):
    """Levels 10-13 (environment 2): the temple's mechanisms, level 13's
    altar and the flight to the tower (docs/research/temple-*.md)."""

    # GetEndSong 5:4e0c-4e3e selects LvTemple for environment 2.
    end_song = 187

    @staticmethod
    def rock_pinned(state):
        return state.sequence_mode == 4 and state.source_sequence_id == 71

    def controls(self):
        state = self.scene.sequence_state
        if state.actor_type == 1 and self.rock_pinned(state):
            # The pinned Shadow cannot lie down to rejoin his body.
            return
        super().controls()

    def player_died(self):
        from pop2.temple_altar import ALTAR_LEVEL, ALTAR_ROOM

        scene = self.scene
        magic = self.magic()
        if ((scene.game.level.number, scene.room_id) == (ALTAR_LEVEL, ALTAR_ROOM)
                and scene.terrain_motion.falling and magic.shadow
                and magic.body is not None and magic.body.room != scene.room_id):
            # CutToKidRoom 4:2338 restores the actor before the sacred
            # flame check. PrepCut 2:532c changes the view afterwards.
            self.shadow_died(defer_view=True)
        else:
            super().player_died()

    def ambient_audio(self, audio, motion):
        scene = self.scene
        special = None
        if scene.game.level.number == 13 and scene.room_id in (3, 28):
            player = scene.combat.player
            # SpecialMusic 5:53ec-545c uses saved actor type and HP here.
            is_shadow = player.state.actor_type == 1 and player.life > 2
            special = 252 if scene.room_id == 3 and is_shadow else 253
        super().ambient_audio(audio, motion, special=special)

    def entered_room(self):
        scene = self.scene
        if (scene.game.level.number, scene.room_id) != (13, 1):
            return
        # CUST 4025 (kind 31) invokes 10:27a6 once on entry. Only the
        # Prince's supporting column at the cut can trigger Chasm.
        audio = getattr(scene, 'audio', None)
        if (audio is not None and audio.music_enabled
                and scene.combat._supporting_column(scene.combat.player) >= 9):
            audio.add_song(INSCRIPTION_SONG, ambient=True)

    def frame_start(self):
        super().frame_start()
        scene = self.scene
        caverns = scene.game.caverns
        if caverns is None:
            return
        # MakeRubble 5:29e8 advances existing doors before the actors move.
        # ATMLoose presents them after the actors can trigger new ones.
        if (scene.game.level.number, scene.room_id) == (13, 3):
            from pop2.caverns import advance_flame

            caverns.flame = advance_flame(caverns.flame)
        audio = getattr(scene, 'audio', None)
        state = scene.sequence_state
        # 6:0fea-0ff2 reads the displayed stair pose before AnimChar.
        if audio is not None and state.source_sequence_id == 70 and state.action == 224:
            audio.add_song(self.end_song)
        if (caverns.trapdoors.advance() and audio is not None
                and not audio.sound_playing(OPEN_CUE) and not audio.sound_playing(LOOP_CUE)):
            audio.add_sound(LOOP_CUE)
        if caverns.rocks.bank:
            self.advance_rocks(caverns.rocks, audio)
        # PlayerCtrl 6:07aa reads the previous ALIVE after MakeRubble.
        # CutToKidRoom runs on the update after ALIVE reaches 7.
        if state.actor_type == 1 and self.rock_pinned(state) and scene.death.can_restart:
            magic = self.magic()
            magic.rock_crush_body = magic.body
            self.shadow_died()

    def advance_rocks(self, rocks, audio):
        from pop2.slide_rocks import CRUSH_CUE, MOVING_CUE, WALL_CUE

        scene = self.scene
        state, motion = scene.sequence_state, scene.terrain_motion
        player = scene.combat.player
        row = motion.row if motion is not None else -1
        column = scene.combat._supporting_column(player)
        # a5-0x3570: the ShapeBounds width (image + 1, with the sword's
        # extension, 4:5d20-5d56) saved from the last drawn frame (2:6454,
        # 4:23ae); the current bounds stand in for that copy.
        left, _top, right, _bottom = scene.player_collision_bounds()
        width = right - left + 2
        # The type-6 case of MakeRubble 5:2afa: motion 10:1d5c, then
        # CheckSlideRockCrush 10:16f6 against the Prince.
        crush_playing = audio is not None and audio.sound_playing(CRUSH_CUE)
        restored_body = self.magic().rock_crush_body is not None
        for mob, events in rocks.update(scene.level_map, (state.action, column, row)):
            if motion is not None and player.alive:
                self.rock_events(mob, events)
            shadow = state.actor_type == 1
            if (motion is not None and (player.alive or (shadow and self.rock_pinned(state)) or restored_body)
                    and rocks.crushes(mob, motion.room + 1, row, native_x(state.target_x),
                                      state.sequence_mode, state.facing, width)):
                if restored_body and mob[4] == 100:
                    self.rock_contact_restored_body(mob, width)
                elif not restored_body:
                    self.rock_contact(mob)
            # 10:1c34 plays the cue on approach to the wall. A pinned
            # Shadow still has HP until the rock reaches control 100.
            if (motion is not None and motion.dead and self.rock_pinned(state)
                    and (scene.death.method == 13) != shadow
                    and not crush_playing and CRUSH_CUE not in state.sound_events
                    and rocks.crush_impact(scene.level_map, mob, motion.room + 1, row)):
                state.sound_events.append(CRUSH_CUE)
                if shadow:
                    scene.death.method = 13
        for kind, cue in rocks.sounds:
            if kind == 'play':
                # 10:1f08-1f24 skips the ordinary wall-hit sound during the crush effect.
                if cue != WALL_CUE or not crush_playing:
                    state.sound_events.append(cue)
            elif audio is not None:
                # All moving stones share one loop. Only the last stone
                # to stop can release it in the mixed soundtrack.
                if (cue == MOVING_CUE and ('play', cue) in rocks.sounds
                        and audio.mix_effects and not audio.speaker):
                    continue
                audio.stop_sound(cue)

    def advance_body(self):
        super().advance_body()
        body = self.magic().body
        scene = self.scene
        if body is None or body.room != scene.room_id:
            return
        state = body.state
        record = scene.frames[state.action]
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        # SetupOpponent 3:0efc -> 4:4518 sets Y to row * 120 + 107
        # for a supported pose over a pressure plate.
        if record.aux & 0x40 and scene.level_map.tile(body.room, column, body.row).kind == 6:
            state.current_y = 1

    def frame_hook(self):
        super().frame_hook()
        # The opponents (the shadow's AutoCtrl/AnimChar) run before the
        # environment hook (FrameAdv 2:7124).
        if self.scene.game.caverns is not None:
            self.advance_body()
        self.shadow()
        self.jinnee()
        self.altar()
        self.palette_flash(self.scene.sequence_state)

    def level_events(self):
        changed = super().level_events()
        if changed:
            return changed
        # DrawRoom3 3:324e calls ATMLoose after FrameAdv's actor/row-shake
        # triggers (2:63e6/6402, 6642). Taking this snapshot at frame_start
        # erases a newly opened tile without showing its first moving pose.
        scene = self.scene
        doors = scene.game.caverns.trapdoors
        cues, doors.drawn = doors.present(scene.level_map)
        if cues:
            audio = getattr(scene, 'audio', None)
            if audio is not None:
                # A panel closing still makes its impact, while any other
                # moving panels keep their shared motion sound.
                if not (audio.mix_effects and not audio.speaker and any(m[3] != -1 for m in doors.bank)):
                    audio.stop_sound(LOOP_CUE)
            scene.sequence_state.sound_events.extend(cues)
            # Presentation restores finished cells. Rebuild their scenery
            # in this frame too, including panels in linked rooms.
            room = scene.level_renderer.enter_room(scene.room_id, scene.game.caverns)
            scene.background, scene.foreground = room.background, room.foreground
        return False

    def check_spikes(self):
        super().check_spikes()
        scene = self.scene
        state, motion = scene.sequence_state, scene.terrain_motion
        if ((scene.game.level.number, scene.room_id) != (11, 3)
                or motion is None or motion.row != 1 or not scene.combat.player.alive
                or not state.facing or state.sequence_id != STANDING_TURN_SEQUENCE or state.action != 45):
            return

        # In native room 4, start the trap on the turn as in the DOS clip.
        # From pose 45 to the first Up-ready pose (50), SEQS:5 moves 3 px
        # left on a right turn. Test the ledge from that eventual position.
        terrain = scene.level_map
        tile = terrain.tile(motion.room, 5, motion.row)
        if tile.foreground & 255:
            return
        ready = replace(state, target_x=state.target_x - 3)
        record = scene.frames[50]
        offset = terrain.upper_ledge(motion.room, motion.row, ready, record)
        if offset is None:
            jump = terrain.back_ledge_jump(motion.room, motion.row, ready, record)
            offset = jump[1] if jump is not None and jump[0] == 24 else 0
        if offset < 0:
            scene.game.caverns.spikes.trigger(tile)

    def altar(self):
        """10:27ba -> 2a62: the Kid at level 13's sacred flame."""
        from pop2.caverns import FLARE
        from pop2.temple_altar import (
            ALTAR_LEVEL, ALTAR_ROOM, APPROACH_SONG, BURN_DEATH_METHOD, BURN_SEQUENCE, BURN_SOUND,
            BURN_X, altar_event,
        )
        from pop2.temple_shadow import shadow_rises

        scene = self.scene
        caverns, motion, state = scene.game.caverns, scene.terrain_motion, scene.sequence_state
        if caverns is None or motion is None or getattr(scene, 'god_mode', False):
            return
        if (scene.game.level.number, scene.room_id) != (ALTAR_LEVEL, ALTAR_ROOM):
            return
        # On a chasm return the old view runs 10:2a62 with the restored
        # body's row and X, including a burn after a registered fall.
        returning = getattr(scene, 'pending_room_entry', None) == (scene.room_id, motion.room)
        # A sword kill leaves the terrain motion alone: only the Fighter is dead.
        if not returning and (motion.dead or not scene.combat.player.alive):
            # KeepTime 2:6838-685e: the death message there sets a5-0x4fd4.
            if caverns.altar == 0 and scene.death.prompt_visible:
                caverns.altar = 1
            if (state.selected_sequence_id != BURN_SEQUENCE
                    and shadow_rises(motion.row, native_x(state.target_x), state.action,
                                     state.sequence_mode, caverns.altar)):
                self.raise_shadow()
            return
        audio = getattr(scene, 'audio', None)
        event = altar_event(scene.game.level.number, scene.room_id, motion.row, native_x(state.target_x),
                            state.selected_sequence_id,
                            audio is not None and audio.song_playing(APPROACH_SONG))
        if event == 'song':
            if audio is not None:
                audio.add_song(APPROACH_SONG)
        elif event == 'burn':
            point = impact(scene)
            # 10:2a7e-2ab4: JumpSeq(230) without AnimChar, X 335,
            # DecLifePts(100), AddSound(249), SetKidDeathMethod(16) and the
            # flame cell's foreground 0x85 (a flare).
            scene.clear_keys(None)
            scene.native_ledge = scene.ledge_hanging = scene.ledge_climbing = False
            state.select(BURN_SEQUENCE)
            state.target_x = state.current_x = scene_x(BURN_X)
            state.horizontal_velocity = state.vertical_velocity = 0
            motion.dead, motion.falling = True, False
            scene.combat.player.life = 0
            state.sound_events.append(BURN_SOUND)
            scene.death.begin(BURN_DEATH_METHOD, scene=scene, cause='altar', point=point)
            if returning:
                scene.death.method = BURN_DEATH_METHOD
            scene.death.music_method = BURN_DEATH_METHOD
            caverns.flame = FLARE
            scene.player_x = state.target_x
            scene.status.set('Defeated')

    def palette_flash(self, state):
        """SEQS opcode -24: fill palette entries 1-254 with one colour
        (SetPaletteToColorIdx 3:4fbc), or restore them (3:4f30)."""
        for event in [event for event in state.sequence_events if event[0] == -24]:
            state.sequence_events.remove(event)
            self.scene.palette_flash = event[1][0] if event[1] else None

    def raise_shadow(self):
        """10:2b32: the dead Kid's double rises in his place (type 1)."""
        from pop2.sequence_runtime import SequenceRuntime, SequenceState
        from pop2.temple_shadow import RISE_SEQUENCE, RISE_SONG, SHADOW_TYPE, TempleShadow
        from pop2.terrain import TerrainMotion

        scene = self.scene
        caverns, kid, motion = scene.game.caverns, scene.sequence_state, scene.terrain_motion
        # A new opponent record (count + 1, 6:3642) at the Kid's cell, X and
        # facing; SetCharFloor, Y - 1, mode 0, then JumpSeq(231) and AnimChar.
        state = SequenceState(RISE_SEQUENCE, action=kid.action, current_x=kid.target_x,
                              target_x=kid.target_x, current_y=-1, facing=kid.facing,
                              actor_type=SHADOW_TYPE, level_kind=kid.level_kind)
        caverns.shadow = TempleShadow(state, TerrainMotion(motion.room, motion.row),
                                      getattr(scene, 'step_cautious', True))
        SequenceRuntime(scene.sequence_runtime.sequences, state, footsteps=scene.sequence_runtime.footsteps).next_frame()
        caverns.altar = -1
        audio = getattr(scene, 'audio', None)
        if audio is not None:
            audio.add_song(RISE_SONG)

    def shadow(self):
        """One opponent frame for the shadow: AutoCtrl 10:2850 (native room 4
        of level 13 only, 6:4f44), AnimChar, then the Kid's terrain rules."""
        from pop2.caverns import FLARE
        from pop2.mac_input import StepBoundary, plan_cautious_step
        from pop2.sequence_runtime import SequenceRuntime
        from pop2.temple_altar import ALTAR_LEVEL, ALTAR_ROOM
        from pop2.temple_shadow import (
            CATCH_SEQUENCE, CLIMB_SEQUENCE, FLAME_PALETTE, IMBUED_MODE, LEDGE_SEQUENCES, TURN_SONG,
            add_char_x, auto_ctrl,
        )
        from pop2.terrain import RooftopPhysics

        scene = self.scene
        caverns = scene.game.caverns
        shadow = getattr(caverns, 'shadow', None)
        if shadow is None or shadow.motion.room != scene.room_id:
            return
        state, motion = shadow.state, shadow.motion
        runtime = SequenceRuntime(scene.sequence_runtime.sequences, state, footsteps=scene.sequence_runtime.footsteps)
        audio = getattr(scene, 'audio', None)

        def bounds(view=None):
            return scene.kid_bounds(state if view is None else view, floor_y(motion.row))

        def step(distance):
            # DoStepFwd 6:1276; 0 measures GetBarrDistances (4:5eae).
            boundary = (StepBoundary(distance) if distance else scene.level_map.step_boundary(
                motion.room, motion.row, state, scene.frames[state.action], bounds(), cautious=True))
            plan, shadow.cautious = plan_cautious_step(boundary, shadow.cautious)
            add_char_x(state, plan.pre_offset)
            if plan.sequence_id is not None:
                state.select(plan.sequence_id)
            return state.selected_sequence_id

        def run_jump():
            # DoRunJump(4) 6:1c14 (poses 7-14, reserve 48): the port's
            # Prince rule, whose actor type 0 stands for argument 4.
            if not 7 <= state.action <= 14:
                return
            from dataclasses import replace

            offset = scene.level_map.run_jump_offset(motion.room, motion.row,
                                                     replace(state, actor_type=0))
            if offset is not None:
                state.target_x += offset
                state.current_x = state.target_x
                state.select(4)

        animated = False
        if (scene.game.level.number, scene.room_id) == (ALTAR_LEVEL, ALTAR_ROOM):
            record = scene.frames[state.action]
            column = character_column(floor_contact_x(state.target_x, state.facing, record))
            kid = scene.sequence_state
            sequence, event = auto_ctrl(state, column, native_x(kid.target_x), kid.facing,
                                        step, run_jump)
            if event == 'merge':
                self.merge_shadow()
                return
            if event == 'turn' and audio is not None:
                audio.add_song(TURN_SONG)
            elif event == 'catch':
                if motion.falling and scene.level_map.catch_ledge(motion.room, motion.row, state, record):
                    # Catch 4:37ca: JumpSeq(15) and its first pose (80),
                    # aligned with that pose's frame (4:38da).
                    motion.falling = False
                    state.select(CATCH_SEQUENCE)
                    runtime.next_frame()
                    scene.level_map.align_catch(motion.room, motion.row, state,
                                                scene.frames[state.action])
                    state.sound_events.append(9)
                    animated = True
            elif event == 'hang':
                # DoJumpHang 6:1b7e previews AnimChar: a later pose climbs
                # (6:1998 gives the shadow SEQS 10 without the gate test).
                if runtime.peek_frame().action > state.action:
                    sequence = CLIMB_SEQUENCE
                    if state.sequence_mode == IMBUED_MODE:
                        state.current_y -= 2
            elif event == 'flare':
                caverns.flame = FLARE
            elif event == 'palette':
                shadow.palette = FLAME_PALETTE
            if sequence is not None:
                state.select(sequence)
        old_x = state.target_x
        if not animated:
            runtime.next_frame()
        # SEQS -3/-4 change the floor row, -6 the absolute Y.
        if state.engine_counter:
            motion.row += state.engine_counter
            state.current_y -= state.engine_counter * TILE_HEIGHT
            state.engine_counter = 0
        self.palette_flash(state)
        state.sequence_events.clear()
        RooftopPhysics(scene.level_map, scene.frames).advance(
            motion, runtime, old_x, bounds(), frame_record=scene.frames[state.action],
            bounds_for_state=bounds, cut_enabled=False,
            protected=state.sequence_id in LEDGE_SEQUENCES)
        state.current_x = state.target_x
        # FrameAdv 2:6602: every opponent runs CheckPress 5:127e, which keeps
        # a branch for this actor type (5:12a6). Altar plate 4:12 is what
        # opens level 13's door 32:12.
        record = scene.frames[state.action]
        state.sound_events.extend(caverns.loose.press(scene.level_map, motion, state, record))
        state.sound_events.extend(caverns.plates.press(scene.level_map, motion, state, record,
                                                       sword_type=scene.game.sword_type))
        # The shadow's footsteps join the Kid's cues (both actor sounds).
        scene.sequence_state.sound_events.extend(state.sound_events)
        state.sound_events.clear()

    def jinnee(self):
        """Level 12's genie: released by SEQS 111, then one opponent frame of
        AnimChar and CheckPress (2:6602) while the Prince is in his room."""
        from pop2.jinnee import Jinnee, SONG
        from pop2.sequence_runtime import SequenceRuntime

        scene = self.scene
        caverns = scene.game.caverns
        potions = caverns.potions
        kid = scene.sequence_state
        if potions.jinnee_released:
            potions.jinnee_released = False
            caverns.jinnee = Jinnee.released(kid, scene.terrain_motion)
            potions.songs.append(SONG)
        jinnee = caverns.jinnee
        if jinnee is None or jinnee.motion.room != scene.room_id:
            return
        state, motion = jinnee.state, jinnee.motion
        SequenceRuntime(scene.sequence_runtime.sequences, state, footsteps=scene.sequence_runtime.footsteps).next_frame()
        state.current_x = state.target_x
        state.sequence_events.clear()
        record = jinnee.record
        kid.sound_events.extend(caverns.loose.press(scene.level_map, motion, state, record))
        kid.sound_events.extend(caverns.trapdoors.check(scene.level_map, motion, state, record))
        kid.sound_events.extend(caverns.plates.press(scene.level_map, motion, state, record,
                                                     sword_type=scene.game.sword_type))
        state.sound_events.clear()
        if jinnee.gone:
            caverns.jinnee = None

    def extra_actors(self, size):
        body = self.magic().rock_crush_body
        return (*super().extra_actors(size), *self.body_actors(body, size),
                *self.shadow_actors(size), *self.jinnee_actors(size))

    def jinnee_actors(self, size):
        """The genie: FRAM 750's body and, as with the flaming sword, its AFRM
        piece at the same arithmetic (3:0b4a-0b64). Drawn only if imported."""
        from PIL import Image

        from pop2.animation_data import parse_aframe_records, parse_frame_records
        from pop2.jinnee import FIRST_POSE, SHAPE_LIST
        from pop2.render_opening import (
            character_sprite_top, decode_ctbl, decode_shap, load_resource_file,
        )

        scene = self.scene
        jinnee = scene.game.caverns.jinnee
        if jinnee is None or jinnee.motion.room != scene.room_id:
            return ()
        art = scene.__dict__.get('jinnee_art')
        if art is None:
            try:
                resource = load_resource_file('Jinnee.rsrc')
            except OSError:
                return ()
            art = scene.__dict__['jinnee_art'] = dict(
                resource=resource, palette=decode_ctbl(resource['CTBL'][SHAPE_LIST]['data']),
                base=int.from_bytes(resource['SHPL'][SHAPE_LIST]['data'][:2], 'big'),
                frames=parse_frame_records(resource['FRAM'][SHAPE_LIST]['data']),
                attachments=parse_aframe_records(resource['AFRM'][SHAPE_LIST]['data']), images={})

        def image(index):
            shape = art['base'] + index
            if shape not in art['images']:
                art['images'][shape] = decode_shap(art['resource']['SHAP'][shape]['data'], art['palette'])
            return art['images'][shape]

        state = jinnee.state
        record = art['frames'][state.action - FIRST_POSE]
        floor = floor_y(jinnee.motion.row) + state.current_y + record.offset_y
        placed = []
        if record.shape_index >= 0:
            sprite = image(record.shape_index)
            placed.append((sprite, state.target_x - record.offset_x, floor))
        _, piece, dx, dy = art['attachments'][record.afrm_index]
        if piece > 0:
            sprite = image(piece)
            placed.append((sprite, state.target_x - record.offset_x - dx, floor + dy))
        if not placed:
            return ()
        layer = Image.new('RGBA', size)
        for sprite, x, bottom in placed:
            layer.paste(sprite, (x, character_sprite_top(bottom, sprite.height)), sprite)
        left = min(x for _, x, _ in placed)
        right = max(x + sprite.width - 1 for sprite, x, _ in placed)
        bottom = max(bottom for _, _, bottom in placed)
        top = min(character_sprite_top(bottom, sprite.height) for sprite, _, bottom in placed)
        return ((state, record, (left, top, right, bottom), jinnee.motion.row, layer),)

    def effect_objects(self, size):
        """The altar Shadow's kind-14 flame has its own bounds and priority."""
        from pop2.animation_data import shape_id_for_action
        from pop2.object_order import DrawObject
        from pop2.temple_shadow import IMBUED_MODE

        scene = self.scene
        shadow = getattr(scene.game.caverns, 'shadow', None)
        if shadow is None or shadow.motion.room != scene.room_id:
            return ()
        state, row = shadow.state, shadow.motion.row
        if (state.sequence_mode != IMBUED_MODE
                or shape_id_for_action(scene.frames, scene.first_shape_id, state.action) not in scene.kid['SHAP']):
            return ()
        record = scene.frames[state.action]
        silhouette = scene.kid_bounds(state, floor_y(row))
        layer, bounds = scene.shadow_flame_layer(size, state, silhouette)
        point = bounds[2] + 1 if state.facing else bounds[0]
        attachment = state, record, bounds, row, layer
        return (DrawObject(point, bounds[3], 14, state.action, ('shadow_flame', attachment)),)

    def shadow_actors(self, size):
        """The shadow: Kid frames in palette entries 48-63 (draw mode 0x30)."""
        from PIL import Image, ImageOps

        from pop2.animation_data import shape_id_for_action
        from pop2.render_opening import character_sprite_top, decode_ctbl, decode_shap
        from pop2.temple_shadow import FLAME_PALETTE

        scene = self.scene
        shadow = getattr(scene.game.caverns, 'shadow', None)
        if shadow is None or shadow.motion.room != scene.room_id:
            return ()
        state = shadow.state
        shape_id = shape_id_for_action(scene.frames, scene.first_shape_id, state.action)
        if shape_id is None or shape_id not in scene.kid['SHAP']:
            return ()
        cache = scene.__dict__.setdefault('shadow_sprites', {})

        def image(palette, shape):
            if (palette, shape) not in cache:
                colours = decode_ctbl(scene.kid['CTBL'][palette]['data'])
                if palette == FLAME_PALETTE:
                    # CTBL 4077 holds entries 224-239: loaded at 48 (or the
                    # flame's base 224) it colours the images' 1-16.
                    colours = {index - 223: colour for index, colour in colours.items()}
                cache[palette, shape] = decode_shap(scene.kid['SHAP'][shape]['data'], colours)
            return cache[palette, shape]

        sprite, record = image(shadow.palette, shape_id), scene.frames[state.action]
        anchor = record.offset_x
        if state.facing:
            sprite = ImageOps.mirror(sprite)
            anchor = sprite.width - anchor
        floor = floor_y(shadow.motion.row)
        x = state.target_x - anchor
        y = character_sprite_top(floor + record.offset_y + state.current_y, sprite.height)
        layer = Image.new('RGBA', size)
        layer.paste(sprite, (x, y), sprite)
        return ((state, record, scene.kid_bounds(state, floor), shadow.motion.row, layer),)

    def merge_shadow(self):
        """10:27d8: the shadow lying on the body revives the Kid."""
        from pop2.rebirth import DeathState
        from pop2.temple_shadow import IMBUED_MODE, MERGE_SONG, RISE_SEQUENCE

        scene = self.scene
        kid, motion, player = scene.sequence_state, scene.terrain_motion, scene.combat.player
        # JumpSeq(231), ALIVE -1, full life, the death message cleared
        # (a5-0x4fcc/-4fca), mode 13, unarmed; the shadow removed (4:48f8).
        kid.select(RISE_SEQUENCE)
        kid.sequence_mode = IMBUED_MODE
        motion.dead = motion.falling = False
        player.life = player.max_life
        if getattr(scene, 'career', None) is not None:
            scene.career.revived(scene)
        if getattr(scene, 'recording', None) is not None:
            # The Hall can open before the next timed pose. Keep only the
            # previous actual retry once the shadow has revived the Prince.
            scene.recording.dying = None
        scene.death = DeathState()
        scene.sword_drawn = False
        scene.game.caverns.shadow = None
        scene.status.set('Ready')
        audio = getattr(scene, 'audio', None)
        if audio is not None:
            audio.add_song(MERGE_SONG)

    def rock_events(self, mob, events):
        """The actor endpoints of 10:1d5c, for the Prince."""
        from pop2.slide_rocks import face_column

        scene = self.scene
        player, state = scene.combat.player, scene.sequence_state
        if '5:3cee' in events and not getattr(scene, 'god_mode', False):
            # A rock stopping at spikes (its face tile 2) runs the spike
            # impalement 5:3cee on the Prince: the spike cell bloodied
            # (0xf0), the Prince pinned in his own column (4:3b30).
            spike = scene.level_map.tile(mob[2] - 1, face_column(mob[0] - 3), mob[6])
            if spike.room is not None:
                scene.game.caverns.spikes.foreground[spike.room, spike.row * 10 + spike.column] = 240
            record = scene.frames[state.action]
            own = character_column(floor_contact_x(state.target_x, state.facing, record))
            self.impale(player, 54 if state.facing else 51, own * 51 + 90)
        elif '6:1a84' in events and scene.native_ledge:
            # A rock reaching the hanging Prince's ledge makes him let go.
            scene.release_native_ledge()

    def rock_contact_restored_body(self, mob, width):
        from pop2.slide_rocks import EDGE_WALLS

        scene = self.scene
        state, motion = scene.sequence_state, scene.terrain_motion
        # The restored Kid can contact a stopped rock at 0 HP. 10:1b14-1bac
        # snaps using ShapeBounds, then CheckFloor (2:63a2 -> 4:3982)
        # pushes his supporting foot out of the solid cell.
        x = state.target_x
        if native_x(x) - 229 > mob[0]:
            x = scene_x(mob[0] + 223) - (0 if state.facing else width)
        column = character_column(x - 12 - (width if state.facing else 0))
        tile = scene.level_map.tile(motion.room, column, motion.row)
        if tile.kind not in EDGE_WALLS:
            return
        state.target_x = column * TILE_WIDTH + 63 + (width + 6 if state.facing else 0)
        scene.level_map.align_wall(motion.room, motion.row, state, scene.frames[state.action])
        state.current_x = scene.player_x = state.target_x

    def rock_contact(self, mob):
        """10:1b04: the rock pushes the Prince to its face; against a wall it
        crushes him (control 100: pose 185, else SEQS 71), in the open he
        bumps (armed 93, else 47 facing right / 48 left)."""
        scene = self.scene
        player, state, motion = scene.combat.player, scene.sequence_state, scene.terrain_motion
        if state.action == 5:
            return
        if native_x(state.target_x) - 229 > mob[0]:
            state.target_x = scene_x(mob[0] + 223)
        column = character_column(state.target_x - 12)
        tile = scene.level_map.tile(motion.room, column, motion.row).kind
        if tile in (20, 2, 7, 25, 43, 4):
            state.target_x = column * TILE_WIDTH + 63 + (6 if state.facing else 0)
            state.current_x = state.target_x
            if tile == 2:
                return
            if mob[4] == 100:
                player.life = 0
                state.action = 185
                motion.dead = True
                scene.death.begin(13, scene=scene, cause='rock')
                return
            # 10:1c04-1c4c: crushed against the wall (SetKidDeathMethod 13
            # when the rock's face is close enough), sequence mode 4, SEQS 71.
            state.sequence_mode = 4
            scene.physics.select(player.runtime, 71)
            motion.dead = True
            if state.actor_type != 1:
                player.life = 0
                scene.death.begin(13, scene=scene, cause='rock')
        elif player.sword_drawn:
            player.sword_drawn = False
            scene.physics.select(player.runtime, 93)
        else:
            scene.physics.select(player.runtime, 47 if state.facing else 48)
        state.current_x = state.target_x
        state.current_y = state.vertical_velocity = 0
        scene.action, scene.player_x = state.action, state.target_x

    def scenery_layer(self, frame, motion):
        from pop2.caverns import draw_slide_rocks, draw_temple_flame, draw_trapdoors

        scene = self.scene
        frame = super().scenery_layer(frame, motion)
        if not scene.game.caverns.flame & 0x80:
            # A flare is a front item, drawn in after_actors.
            frame = draw_temple_flame(frame, scene.room_id, scene.game.caverns.flame,
                                      level_number=scene.game.level.number)
        frame = draw_trapdoors(frame, scene.room_id, scene.game.caverns.trapdoors.drawn,
                               scene.level_map, level_number=scene.game.level.number,
                               art=scene.level_renderer.room(scene.room_id, scene.game.caverns))
        return draw_slide_rocks(frame, scene.room_id, scene.game.caverns.rocks, scene.level_map,
                                level_number=scene.game.level.number, front=False)

    def after_actors(self, frame, player_bounds):
        """The rock's front block and middle strip: lower fore priorities than
        the characters' 127 (3:3e24), so DrawObjs draws them over the Prince
        and the guards. The room's foreground still covers them."""
        from PIL import Image

        from pop2.caverns import draw_slide_rocks, draw_temple_flame

        scene = self.scene
        caverns = scene.game.caverns
        if caverns is not None and caverns.flame & 0x80:
            # DrawTempSacredFlame 10:2dbe-2dce: a flare's record is added with
            # pass 1, to the front table (dumped after the objects, 3:3362-
            # 3378), under the full room clip (10:2d7e). It covers the shadow
            # and the Prince. The ordinary flame (pass 11) stays behind them.
            frame = draw_temple_flame(frame, scene.room_id, caverns.flame,
                                      level_number=scene.game.level.number, cover=scene.foreground)
        if caverns is None or not caverns.rocks.bank:
            return frame
        layer = draw_slide_rocks(Image.new('RGBA', frame.size), scene.room_id, caverns.rocks,
                                 scene.level_map, level_number=scene.game.level.number, front=True)
        return scene.composite_actor(frame, layer) if layer.getbbox() else frame

    def finish_exit(self):
        scene = self.scene
        number = scene.game.level.number
        if number in (10, 11, 12):
            # CheckPlayNIS 2:0180 (a tree scene at most), then RestartGame.
            self.finish_via_story(number + 1)
        else:
            # CheckPlayNIS(13, 14) shows NIS 3, the flight to the tower.
            flight = None

            def finish():
                scene.game.exit = None
                from pop2.caverns import scenery_available

                if scenery_available(14):
                    audio = getattr(scene, 'audio', None)
                    # The normal NIS 3 return leaves 25009 playing into the
                    # roof. NIS 5 replaces it when the window opens.
                    keep_music = (flight is not None and flight.done and audio is not None
                                  and audio.song_playing(25009))
                    if keep_music:
                        scene.enter_next_level(14, keep_music=True)
                    else:
                        scene.enter_next_level(14)
                else:
                    # A running installation may lose the final files after
                    # startup; name the missing handoff instead of claiming
                    # that the campaign ends at level thirteen.
                    scene.level_complete = True
                    scene.status.set('Level 14 files missing; reimport game files')
            scene.game.exit = None
            scene.level_complete = False
            if scene.start_tower_flight(finish):
                flight = getattr(scene, 'intro', None)
            else:
                finish()


def environment_for(scene):
    """The environment of the scene's current level.

    Chosen by the level's environment state, which the game creates for
    kinds 2, 3, 4 and 6 (exported scenery), level two (desert) and kind 5
    (the harbor).
    """
    game = scene.game
    if getattr(game, 'caverns', None) is not None:
        # Final's scenery shares the exported room format; CODE 9 owns its
        # gameplay hooks rather than the cavern/ruins controller.
        return {4: Ruins, 2: Temple, 6: Final}.get(game.level.kind, Caverns)(scene)
    if getattr(game, 'desert', None) is not None:
        return Desert(scene)
    if getattr(game, 'harbor', None) is not None:
        return Rooftops(scene)
    return Environment(scene)
