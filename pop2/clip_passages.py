"""Pictures the Hall clock deliberately skips at the edges of a level.

Only the MP4 worker uses this. Replay files store the scripted entrance's
length, the displayed poses and the starts of the exit songs. Rebuild the
gaps from those observations and the local game's animation resources.
"""

from dataclasses import replace
from math import ceil
import random

from pop2.audio import GATE_LOOP_CUES, MAC_MUSIC, SURF_CUE
from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.carpet import RIDE_FRAME, SIT_SEQUENCE, carpet_room
from pop2.clip_scene_audio import READ_ERRORS
from pop2.clip_settings import EFFECTS
from pop2.environments import Caverns, Rooftops, Ruins, Temple
from pop2.final_magic import BURN_SEQUENCE
from pop2.ghost_capture import state_words, words
from pop2.ghost_pose import BRANCH, DIED, MIRROR
from pop2.ghost_sound import AMBIENT, MIXED, MUSIC, SILENCE, START
from pop2.ghost_stage import AMBIENCE, DOS_INK, NO_NECK, NO_PIECE, tiles, words as read_words
from pop2.ghost_track import FRAME, Pose, Section, Track
from pop2.harbor import Harbor, SHIP_CLIMB_SEQUENCE, SHIP_ROOM


# Ship, stairs and scripted entries run at the ordinary animation rate.
STEP = 5
STAIRS = {3: Caverns, 4: Caverns, 6: Ruins, 7: Ruins, 8: Ruins,
          10: Temple, 11: Temple, 12: Temple, 13: Temple}


def _effects(*cues):
    return [(START, cue, MIXED) for cue in cues]


def entrance(resources, part):
    """Only play the forced window escape or the get-up on the shore.

    Never run a replay's controls. The local opening controller owns the
    Prince until the first timed pose. The first guard follows the same
    fixed clock and starting seed as the game.
    """
    if not part.opening or part.number not in (1, 2):
        return []
    first = part.pose_at(0)
    if first.flags & BRANCH:
        return []
    original = part.stage.at(0)
    if not original:
        return []

    # Loading a live controller needs imported game files. Ordinary
    # recorded poses and sections without an opening need none of them.
    from pop2.game_session import GameSession

    game = GameSession.load(resources, part.number)
    if first.room != game.room_id:
        return []
    combat, kid = game.combat, game.runtime.state
    if game.opening:
        from pop2.enemy_profiles import QuickDrawRandom

        # The file stores an unsigned word wider than QuickDraw's range.
        # Use a repeatable default for unknown or out-of-range seeds.
        seed = part.entrance.seed
        combat.rng = QuickDrawRandom(seed if 0 < seed < QuickDrawRandom.MODULUS else 1)
    peaceful = part.entrance.assists & 1
    flags = original['player'][0][-1] & (AMBIENCE | DOS_INK)
    desert = original.get('desert')
    if game.desert and desert:
        game.desert.symbol, game.desert.marked_stone = desert[0][:2]
    frames, phase = [], None
    for index in range(len(part.opening)):
        if not (game.entry_active or game.opening and game.opening.active):
            return []  # Truncated or custom openings must not double the first pose.
        pose = first._replace(duration=STEP, action=kid.action, x=kid.target_x, target_x=kid.target_x,
                              current_y=kid.current_y, sequence=kid.source_sequence_id,
                              animation_state=kid.animation_state, world_frame=index, flags=MIRROR if kid.facing else 0)
        groups = {'player': [(*state_words(kid), kid.action, kid.target_x, game.room_id,
                              game.motion.row, 0, -1, flags)]}
        if 'air' in original and 'outdoors' in original:
            from pop2.ghost_air import before

            end = original['air'][0][1]
            groups.update(before(original, max(0, end - len(part.opening) + index)))
        if 'meters' in original:
            groups['meters'] = original['meters']
        frames.append((pose, groups))
        if game.opening:
            opening = game.opening
            glass = opening.glass_frame
            groups['roof'] = [(0, 0, opening.curtain_frame, 0 if glass is None else glass + 1)]
            if not peaceful:
                groups['guard'] = [(*state_words(g.state), g.row, 0, NO_PIECE, NO_NECK, 0, g.palette_variant)
                                   for g in combat.visible_guards()]
            if not index:
                groups['sound'] = _effects(36, *kid.sound_events)
            elif opening.phase == 'landing' and phase == 'fall':
                groups['sound'] = _effects(296)
            phase = opening.phase
            opening.advance()
            if not peaceful:
                combat.player.targetable = False
                combat.step((index + 1) * STEP / TICKS_PER_SECOND, STEP / TICKS_PER_SECOND)
        else:
            d = game.desert
            groups['desert'] = [(d.symbol, d.marked_stone, d.gate, d.palette_phase, *(s.phase for s in d.stones))]
            if index == 1:
                groups['sound'] = _effects(SURF_CUE)
            game.runtime.next_frame()
            d.advance_palette(game.room_id)
    # A key may already have moved the fighter at tick zero. Compare
    # the displayed picture rather than the next control sample.
    if (kid.action, kid.target_x) != original['player'][0][1:3]:
        return []
    return frames


def _dock(resources, rows):
    """Resume only the runners' strides and braking, as finish_dock_arrivals does."""
    from pop2.combat import Fighter
    from pop2.game_session import GameSession
    from pop2.ghost_projection import actor
    from pop2.sequence_runtime import SequenceRuntime

    combat = GameSession.load(resources, 1).combat
    combat.guards = []
    for slot, row in enumerate(rows):
        state = actor(5, row)
        # A recorded 84 can be in its linked repeat (208). Rejoin the
        # local stride, never interpreting an arbitrary recorded sequence.
        seq = 84 if 186 <= state.action <= 191 else 208 if 192 <= state.action <= 199 else 101
        if 186 <= state.action <= 201:
            state.sequence_id = seq
            state.selected_sequence_id = row[0]
            state.cursor = resources.sequences[seq].index(state.action) + 1
        runtime = SequenceRuntime(resources.sequences, state)
        combat.guards.append(Fighter(runtime, 1, 1, SHIP_ROOM, row[9], bank_slot=slot))
    return combat


def _harbor(resources, groups):
    ship, wave, curtain, _ = groups['roof'][0]
    harbor = Harbor(ship_frame=ship, ship_active=ship < 99, wave_frame=wave)
    guards = groups.get('guard', ())
    dock = _dock(resources, guards) if guards else None
    while True:
        harbor.advance()
        cast = []
        if dock:
            dock.finish_dock_arrivals()
            cast = [(*state_words(g.state), *row[9:]) for g, row in zip(dock.guards, guards)]
        yield dict(roof=[(harbor.ship_frame, harbor.wave_frame, curtain, 0)], guard=cast)


def _stairwell(resources, part, groups, scenery):
    from itertools import count

    from pop2.cavern_state import CavernState
    from pop2.caverns import cavern_flask_instances, cavern_pressure_signature
    from pop2.ghost_scenery import pack_room, unpack_room
    from pop2.ghost_sound import HOLD
    from pop2.level_rendering import LevelRenderer
    from pop2.terrain import LevelMap

    # A moving gate can be heard closing even in a neighbouring room. Rejoin
    # its controller from the last two positions without triggering switches.
    room = part.pose_at(part.ticks - 1).room
    level = resources.level(part.number).with_ruins_entry(part.entry)
    program = LevelRenderer(level, preload_room=False).cavern_program
    terrain = LevelMap(level.data)
    state = terrain.caverns = CavernState()
    state.plates.foreground = read_words(groups, 'gate')
    state.torches = read_words(groups, 'torch')
    state.potions.phases = read_words(groups, 'potion')
    state.potions.tiles = tiles(groups, 'item')
    previous = part.stage.at(len(part.ends) - 2) if len(part.ends) > 1 else None
    old = read_words(previous or {}, 'gate')
    for key, value in state.plates.foreground.items():
        area, cell = key
        delta = value - old.get(key, value)
        if delta in (-4, -1, 4) and terrain.tile(area, cell % 10, cell // 10).kind == 4:
            state.plates.active[key] = {-4: 1, -1: 0, 4: 2}[delta]
    drawing = part.scenery.at(part.ticks - 1)
    key = unpack_room(drawing) if drawing and state.plates.active else None
    lights = program.get('torches', {}).get(str(room), ())
    flasks = [(tile.room, tile.row * 10 + tile.column)
              for _, tile in cavern_flask_instances(program, room, terrain)]
    # Only the random phases during the hold are missing. Rebuild them
    # deterministically, without touching the live game's random generator.
    rng = random.Random(part.layout)
    for index in count():
        state.advance_torches(lights, rng=rng)
        state.potions.advance(flasks)
        changes = dict(torch=words(state.torches), potion=words(state.potions.phases))
        if state.plates.active:
            state.plates.advance(terrain)
            changes['sound'] = [(HOLD if g.cue in GATE_LOOP_CUES else START, g.cue, 1 if g.opening else 2)
                                for g in state.plates.gate_sounds if g.cue is not None]
            if key:
                pressure = cavern_pressure_signature(program, room, state)
                if pressure != key[3]:
                    key = (*key[:3], pressure, *key[4:])
                    scenery.ticks.append(part.ticks + index * STEP)
                    scenery.values.append(pack_room(key))
        changes['gate'] = words(state.plates.foreground)
        yield changes


def song_age(part, song):
    for index, sounds in reversed(part.stage.sounds):
        for kind, cue, offset in reversed(sounds):
            if kind in (MUSIC, AMBIENT, SILENCE):
                if kind != SILENCE and cue == song:
                    start = part.ends[index - 1] if index else 0
                    return part.ticks - start + offset
                break
        else:
            continue
        break
    # Older recordings can lack audio. The boarding and stair triggers
    # are the appearance of 149 and the step immediately after 224.
    trigger = 149 if part.number == 1 else 225
    for end in reversed(part.ends[-24:]):
        pose = part.pose_at(end - 1)
        if pose.action == trigger:
            return part.ticks - end + pose.duration


def _last_step(part):
    # The stair's final tap and the dock runner's last step happen on the
    # completion update, one frame beyond the last recorded picture.
    for index, sounds in reversed(part.stage.sounds):
        if index < len(part.ends) - 24:
            break
        for kind, cue, bus in reversed(sounds):
            if kind == START and cue in (294, 295):
                return [(START, cue ^ 1, bus)]
    return []


def _finish(part, last, groups, victory):
    # Both completions still display the pose reached by the final update.
    # Neither waits for a new exit song. FlyinRug carries into the cutscene.
    if carpet_room(part.number, last.room) and (last.sequence, last.action) == (SIT_SEQUENCE, RIDE_FRAME):
        if groups.get('carpet'):
            counter, crashed = groups['carpet'][0]
            groups['carpet'] = [(counter + 1, crashed)]
        return [(last, groups)]
    if part.number == 14 and victory:
        for index, guard in enumerate(groups.get('guard', ())):
            if guard[:2] == (BURN_SEQUENCE, 315):
                # SEQS 230 reaches mode 12 and action 185 on this step.
                cast = list(groups['guard'])
                cast[index] = (BURN_SEQUENCE, 185, *guard[2:7], 12, *guard[8:])
                if 'potion' in groups:
                    from pop2.potions import Potions

                    flasks = Potions(phases=read_words(groups, 'potion'), tiles=tiles(groups, 'item'))
                    flasks.advance(key for key in flasks.phases if key[0] == last.room)
                    groups['potion'] = words(flasks.phases)
                return [(last, {**groups, 'guard': cast})]
    return []


def departure(resources, part, mixer, scenery, *, victory=False):
    last = part.pose_at(part.ticks - 1)
    groups = part.stage.at(len(part.ends) - 1)
    if not groups or last.flags & (DIED | BRANCH):
        return []
    base = {k: v for k, v in groups.items() if k not in ('sound', 'thud', 'shake', 'adjusted', 'splash')}
    pose = last._replace(duration=STEP, world_frame=(last.world_frame + 1) & 0xffffffff)
    ship = part.number == 1 and last.room == SHIP_ROOM and last.sequence == SHIP_CLIMB_SEQUENCE
    stairs = part.number in STAIRS and last.sequence == 70 and last.action == 0
    if not ship and not stairs:
        return _finish(part, pose, base, victory)
    if ship and not groups.get('roof'):
        return []
    environment = Rooftops if ship else STAIRS[part.number]
    song = environment.end_song
    age = song_age(part, song)
    if age is None:
        return []
    source = mixer.tracks[0]
    try:
        entry = mixer.song_entry(song, MAC_MUSIC if source == EFFECTS else source)
        seconds = entry['duration'] if entry.get('music_source') else entry.get('playback_duration', entry['duration'])
        # The live exit samples the music bus once per ordinary update.
        # Neither an odd offset nor a broken local bank may create a long hold.
        if not 0 < seconds <= 30 or not 0 <= age <= 30 * TICKS_PER_SECOND:
            return []
        steps = max(1, ceil((seconds * TICKS_PER_SECOND - age) / STEP - 1e-8))
    except READ_ERRORS:
        return []
    pose = pose._replace(action=0)
    player = list(groups['player'][0])
    player[1] = player[9] = 0
    base['player'] = [tuple(player)]
    animation = _harbor(resources, groups) if ship else _stairwell(resources, part, groups, scenery)
    result = [(pose, {**base, **next(animation)}) for _ in range(steps)]
    if 'air' in groups:
        from pop2.ghost_air import WINDOW

        seed, tick = groups['air'][0]
        for step, (_, frame) in enumerate(result, 1):
            # The actors have left the recording. Keep the same world moving
            # under the exit music without repeating the final contacts.
            frame['air'] = [(seed, tick + step)]
            for name in (*WINDOW, 'joined', 'get_up', 'footing', 'grains', 'chips', 'cave_entry', 'firelight',
                         'ruins_air', 'wings'):
                frame.pop(name, None)
    if stairs or any(row[1] in (193, 197) for row in groups.get('guard', ())):
        result[0][1].setdefault('sound', []).extend(_last_step(part))
    return result


class MovieStage:
    """Share the indexed recording. Only the extra pictures live here."""

    def __init__(self, part, before, after):
        self.original = part.stage
        self.first_cave = part.stage.first_cave
        self.wind = part.stage.wind
        self.before = before
        self.after = after
        self.count = len(part.ends)
        self.sounds = [(i, g['sound']) for i, (_, g) in enumerate(before) if g.get('sound')]
        for index, events in part.stage.sounds:
            if before and index == 0:
                # The roof music and the surf were already playing when
                # recording began. Move their starts back to the entrance.
                keep = []
                for kind, cue, arg in events:
                    if part.number == 1 and kind in (AMBIENT, MUSIC) and cue == 41 and arg > 0:
                        self.sounds.insert(0, (0, [(kind, cue, 0)]))
                    elif part.number != 2 or kind != START or cue != SURF_CUE:
                        keep.append((kind, cue, arg))
                events = keep
            if events:
                self.sounds.append((len(before) + index, events))
        offset = len(before) + self.count
        self.sounds.extend((offset + i, g['sound']) for i, (_, g) in enumerate(after) if g.get('sound'))

    def at(self, index):
        if index < len(self.before):
            return self.before[index][1]
        index -= len(self.before)
        if index < self.count:
            return self.original.at(index)
        return self.after[index - self.count][1]

    def air_start(self, index):
        if index < len(self.before):
            return 0
        start = self.original.air_start(min(index - len(self.before), self.count - 1))
        return start + len(self.before) if start else 0


def expand(clip, mixer, progress):
    """Prepare the private picture clock before locating any story breaks."""
    from pop2.clip_story import FILM_ERRORS
    from pop2.clip_video import StoryError

    movie = Track()
    for part in clip.track.levels.values():
        if progress:
            progress(0)
        section = Section(part.number, part.entry, part.layout, movie.ticks)
        section.entrance = part.entrance
        section.air_lead = part.air_lead
        try:
            before = entrance(clip.resources, part)
            section.scenery.ticks.extend(t + len(before) * STEP for t in part.scenery.ticks)
            section.scenery.values.extend(part.scenery.values)
            after = []
            victory = part.number == 14 and clip.story == 'victory'
            if part.number + 1 in clip.track.levels or victory:
                after = departure(clip.resources, part, mixer, section.scenery, victory=victory)
            section.stage = MovieStage(part, before, after)
            for pose, _ in before:
                section.append(pose)
            for row in FRAME.iter_unpack(part.data):
                section.append(Pose(*row))
            for pose, _ in after:
                section.append(pose)
        except FILM_ERRORS as error:
            raise StoryError(f'Level {part.number}') from error
        movie.levels[part.number] = section
        movie.count += len(section.ends)
    return replace(clip, track=movie, stop=movie.ticks)
