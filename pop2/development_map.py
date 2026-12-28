"""Clean level scenery and spatial room selection for the F3 map."""

import copy
import math
from collections import deque
from dataclasses import dataclass, field
import random
import struct

from PIL import Image, ImageChops

from pop2.level_rendering import LevelRenderer
from pop2.terrain import LevelMap


ROOM_SIZE = (510, 360)
MAP_SIZE = (464, 194)
DIRECTIONS = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}


# Level six: native rooms 28 and 14 are never visited (the cliff's left cut
# lands in room 3, S07_373E) and room 10 has no tiles at all; the cliff is
# drawn beside room 1 instead.
HIDDEN_ROOMS = {6: (27, 13, 9, 23, 25), 8: (26, 25, 14, 6), 9: (22, 21)}
# At the user's request the map also omits level 13's room 14 and level 14's
# rooms 9 and 10 (all dead-end rooms, so no other room loses its place). Only
# the picture: they stay supported rooms, with their links and gameplay.
MAP_OMITTED = {13: (13,), 14: (8, 9)}
DETACHED_STARTS = {6: (0, (1, 0))}


def room_positions(terrain):
    level = getattr(terrain, 'level', None)
    number = struct.unpack_from('>H', level, 0x218a)[0] if level is not None else None
    if number in DETACHED_STARTS:
        anchor, (dx, dy) = DETACHED_STARTS[number]
        positions = _linked_positions(terrain, anchor, HIDDEN_ROOMS.get(number, ()) + (terrain.start_room,))
        x, y = positions[anchor]
        positions[terrain.start_room] = x + dx, y + dy
        return positions
    positions = _linked_positions(terrain, terrain.start_room, HIDDEN_ROOMS.get(number, ()))
    if number == 14:
        # The tower descent is shown above the first mental room. Room 11's
        # cutscene backdrop overlaps this display route but is omitted by F3.
        # The original LEVL links are left intact for live gameplay.
        x, y = positions[3]
        positions[0], positions[1] = (x, y - 2), (x, y - 1)
    return positions


def map_positions(terrain):
    """room_positions without the rooms the map leaves out (MAP_OMITTED)."""
    level = getattr(terrain, 'level', None)
    number = struct.unpack_from('>H', level, 0x218a)[0] if level is not None else None
    omitted = MAP_OMITTED.get(number, ())
    return {room: point for room, point in room_positions(terrain).items() if room not in omitted}


def _linked_positions(terrain, origin, hidden=()):
    positions = {origin: (0, 0)}
    occupied = {(0, 0): origin}
    pending = deque(positions)
    while pending:
        room = pending.popleft()
        x, y = positions[room]
        for direction, (dx, dy) in DIRECTIONS.items():
            neighbor = terrain.neighbor(room, direction)
            if neighbor is None or neighbor in hidden:
                continue
            target = x + dx, y + dy
            if neighbor in positions:
                if positions[neighbor] != target:
                    raise ValueError('Room links do not form a flat map')
                continue
            if target in occupied:
                raise ValueError('Two rooms occupy the same map position')
            positions[neighbor] = target
            occupied[target] = neighbor
            pending.append(neighbor)
    return positions


def map_enemies(level, positions):
    """Each room's opponents as the game shows them when it is entered
    first, through the game's own room entry (CombatEncounter.enter_room):
    CheckSideRoomsForVisibleOpps 6:2f4e brings in a neighbour's record
    standing at the shared edge (level 7 room 20's head, X 764, is seen only
    in room 28; level 4 room 23's skeleton peeks into room 5), InitOpps
    restores saved records and settles skeleton heaps (4:19f0), here with
    the Prince standing. A record standing outside its room's picture is not
    drawn there."""
    from pop2.animation_data import parse_frame_records, sequence_words
    from pop2.combat import CombatEncounter, GuardSpawn
    from pop2.combat_art import opponent_artwork, sword_palette_for_level
    from pop2.control_mapping import IDLE_SEQUENCE
    from pop2.render_opening import load_resource_file
    from pop2.ruins_ai import RuinsCreatures, ruins_spawns
    from pop2.sequence_runtime import SequenceRuntime, SequenceState
    from pop2.terrain import floor_y

    ruins = level.opponent_type in (5, 6)
    if not ruins and level.opponent_type not in (-1, 0, 2, 7):
        return None, {}
    rooms = list(positions)
    if ruins:
        if not any(ruins_spawns(level.data, room) for room in range(32)):
            return None, {}
    elif not any(GuardSpawn.all_from_level(level.data, room) for room in range(32)):
        return None, {}
    prince = load_resource_file('Prince.rsrc')
    kid = load_resource_file('Kid.rsrc')
    sequences = {i: sequence_words(item['data']) for i, item in prince['SEQS'].items()}
    art = opponent_artwork(level, prince['SHAP'],
                           int.from_bytes(prince['SHPL'][1000]['data'][:2], 'big'),
                           sword_palette_for_level(prince, level.kind),
                           **({'artwork': 'Head.rsrc'} if ruins else {}))
    terrain = LevelMap(level.data)
    runtime = SequenceRuntime(sequences, SequenceState(
        IDLE_SEQUENCE, action=15, current_x=level.start_x, target_x=level.start_x,
        facing=level.facing, actor_type=0, level_kind=level.kind))
    combat = CombatEncounter(runtime, sequences, None, level.right_platform_edge(),
                             level=level.data)
    combat.terrain = terrain
    combat.player_frames = parse_frame_records(kid['FRAM'][25001]['data'])

    def adjacent(a, b):
        return any(terrain.neighbor(a, side) == b for side in DIRECTIONS)

    actors = {}
    for room in rooms:
        combat.reset()
        if combat.ruins is not None:
            combat.ruins = RuinsCreatures()
        # Entered from a room that is not beside it: nothing is carried in.
        combat.guards, combat.guard = [], None
        combat.player.room = next(other for other in range(32) if other != room
                                  and not adjacent(room, other) and not adjacent(other, room))
        combat.enter_room(room, 1)
        found = list(combat.ruins.actors(room)) if ruins else list(combat.guards)
        # The false Princes draw new facings on each entry (6:39a2); the map
        # keeps their records' own.
        clones = [actor for actor in found if actor.final_clone]
        if clones:
            facings = [spawn.facing for spawn in GuardSpawn.all_from_level(level.data, room)
                       if spawn.actor_type == 6]
            for actor, facing in zip(clones, facings):
                actor.state.facing = facing
        shown = []
        for actor in found:
            if actor.state.actor_type == 10 and art.flame is None:
                continue
            bounds = art.bounds(actor.state, floor_y(actor.row))
            if bounds[2] > 0 and bounds[0] < ROOM_SIZE[0]:
                shown.append(actor)
        if shown:
            actors[room] = shown
    if not actors:
        return None, {}
    return art, actors


def clean_room_frames(renderer, terrain, positions, enemies=None):
    """Use a private world/buffer so browsing cannot alter a running game."""
    from pop2.cavern_state import CavernState
    from pop2.caverns import draw_temple_flame
    from pop2.desert_state import DesertState
    from pop2.harbor import Harbor

    world = None
    desert = None
    harbor = Harbor() if renderer.level.kind == 5 else None
    if renderer.level.number == 2:
        desert = DesertState(symbol=0, marked_stone=1)
        # Show the settled puzzle, rather than omitting its animated pieces.
        for stone in desert.stones:
            stone.phase = 13
    if renderer.level.kind in (2, 3):
        world = CavernState()
        world.configure_entry(renderer.cavern_program.get('entry_exit'), renderer.level.start_room)
        world.configure_lava(renderer.cavern_program.get('lava'))
        # Statistics can prepare a map while the player resumes the game.
        # Preserve the F3 sequence without borrowing the live random stream.
        rng = random.Random(17)
        world.potions.configure(terrain, rng)
        world.configure_torches(renderer.cavern_program.get('torches', {}), rng)
    # Level seven's upper entrance is a start too (entered after leaving
    # level six at column >= 6): its room is drawn with that entrance in
    # use, the door open like the other start's (its first closing frame).
    alternate = (renderer.cavern_program or {}).get('alternate_entry')
    upper = None
    if alternate is not None and alternate['room'] in positions:
        upper = copy.deepcopy(world) if world is not None else CavernState()
        upper.configure_entry(alternate, alternate['room'])
        upper.alternate_entry = True
    scenery = {}
    for room in positions:
        state = upper if upper is not None and room == alternate['room'] else world
        art = renderer.room(room, state)
        frame = art.background.copy()
        parent = next((previous for previous in scenery
                       if room in (terrain.neighbor(previous, direction)
                                   for direction in DIRECTIONS)), None)
        if parent is not None and getattr(art, 'retained_mask', None) is not None:
            frame.paste(scenery[parent], (0, 0), art.retained_mask)
        frame = renderer.animated_layer(frame, room, harbor, desert=desert, caverns=world)
        if renderer.level.kind == 2:
            frame = draw_temple_flame(frame, room, state.flame, level_number=renderer.level.number)
        frame = Image.alpha_composite(frame, art.foreground)
        scenery[room] = frame.copy()
        if enemies is not None:
            from pop2.terrain import floor_y

            artwork, actors = enemies
            for actor in actors.get(room, ()):
                layer = Image.new('RGBA', frame.size)
                ground = floor_y(actor.row)
                artwork.draw(layer, actor.state, ground, actor.palette_variant)
                bounds = artwork.bounds(actor.state, ground)
                record = artwork.record(actor.state)
                # Use the current room's actor-aware masks, including the
                # corrected cavern redraw ordering, not a flattened PNG mask.
                mask = art.actor_mask(actor.row, bounds[3], actor.state, bounds, record)
                layer.putalpha(ImageChops.multiply(layer.getchannel('A'), ImageChops.invert(mask)))
                frame = Image.alpha_composite(frame, layer)
                if renderer.level.kind in (2, 3):
                    frame = art.draw_actor_foreground(frame, actor.state, bounds)
        frame = renderer.animated_layer(frame, room, harbor, front=True, desert=desert, caverns=world)
        yield room, frame.crop((0, 0, *ROOM_SIZE)).convert('RGB')


def scaled_room(source, size):
    """A room picture at ``size``: smoothed when made smaller, its pixels kept when larger.

    The rooms' art is 510x360 and has no larger version. A map of few rooms in
    a big window (level 2's three shore rooms at 3440x1440 are about 1120
    pixels across) enlarged it smoothly, which looked blurred: it is enlarged
    by whole pixels first, as the game window does, then brought down to the
    size by averaging, so that no pixel is wider than its neighbours.
    """
    if size[0] <= source.width and size[1] <= source.height:
        return source.resize(size, Image.Resampling.LANCZOS)
    factor = math.ceil(max(size[0] / source.width, size[1] / source.height))
    enlarged = source.resize((source.width * factor, source.height * factor), Image.Resampling.NEAREST)
    return enlarged.resize(size, Image.Resampling.BOX)


@dataclass(frozen=True)
class DevelopmentMap:
    image: Image.Image
    rooms: dict
    positions: dict
    enemy_rooms: frozenset = frozenset()
    source_frames: dict = field(default_factory=dict, repr=False, compare=False)
    scaled_images: dict = field(default_factory=dict, repr=False, compare=False)
    start: str | None = None
    exits: frozenset = frozenset()
    starts: frozenset = frozenset()

    @property
    def bounds(self):
        """The box the rooms cover in the overview picture."""
        rects = self.rooms.values()
        if not rects:
            return 0, 0, self.image.width, self.image.height
        return (min(rect[0] for rect in rects), min(rect[1] for rect in rects),
                max(rect[2] for rect in rects), max(rect[3] for rect in rects))

    def transform(self, size):
        """(scale, offset) that fits the rooms, not the overview's margins, centred in ``size``.

        A long level's strip of rooms then uses all of a wide area instead of
        the overview's fixed proportions.
        """
        left, top, right, bottom = self.bounds
        scale = min(size[0] / (right - left), size[1] / (bottom - top))
        return scale, ((size[0] - (right - left) * scale) / 2 - left * scale,
                       (size[1] - (bottom - top) * scale) / 2 - top * scale)

    def detail(self, size):
        if size == self.image.size and self.transform(size) == (1, (0, 0)):
            return self.image
        if size not in self.scaled_images:
            image = Image.new('RGB', size, '#101010')
            scale, (ox, oy) = self.transform(size)
            for label, rect in self.rooms.items():
                left, top, right, bottom = (round(value * scale + offset) for value, offset
                                            in zip(rect, (ox, oy, ox, oy)))
                source = self.source_frames.get(label)
                if source is None:
                    source = self.image.crop(rect)
                image.paste(scaled_room(source, (max(1, right - left), max(1, bottom - top))),
                            (left, top))
            # Native menu and HD presentation alternate on every redraw.
            if len(self.scaled_images) >= 2:
                del self.scaled_images[next(iter(self.scaled_images))]
            self.scaled_images[size] = image
        return self.scaled_images[size]

    def hit(self, x, y):
        return next((label for label, (left, top, right, bottom) in self.rooms.items()
                     if left <= x < right and top <= y < bottom), None)

    def move(self, label, direction):
        dx, dy = DIRECTIONS[direction]
        x, y = self.positions[label]
        candidates = [(other, (ox - x) * dx + (oy - y) * dy,
                        abs((ox - x) * dy - (oy - y) * dx))
                      for other, (ox, oy) in self.positions.items()]
        return min((candidate for candidate in candidates if candidate[1] > 0),
                   key=lambda candidate: (candidate[2], candidate[1]),
                   default=(label, 0, 0))[0]


def level_landmarks(level, terrain, labels):
    """Return the level's Start and End labels for the development map."""
    # An exit opens only through a plate link (LEVL +0x1680). Level six's
    # room-1 door has none and its room-3 door is the cliff's entrance.
    data = getattr(level, 'data', None)
    linked = ({(struct.unpack_from('>h', data, 0x1680 + index * 10)[0] - 1,
                struct.unpack_from('>h', data, 0x1682 + index * 10)[0]) for index in range(256)}
              if data is not None else set())
    exits = {room for room in labels if room != level.start_room
             and any(terrain.tile(room, cell % 10, cell // 10).kind == 17 and (room, cell) in linked
                     for cell in range(30))}
    if level.number == 1:
        from pop2.harbor import SHIP_ROOM

        exits.add(SHIP_ROOM)
    elif level.number == 2:
        # Three open-shore rooms: a start and an end marker only clutter the
        # picture (the exit is the stone chamber's own door), so none are drawn.
        return None, frozenset()
    elif level.number == 13:
        # Only native room 32 is marked as the level ending on the map.
        exits.intersection_update({31})
    return labels.get(level.start_room), frozenset(labels[room] for room in exits if room in labels)


def build_development_map(level, include_enemies=True):
    preview, _ = map_and_labels(level, include_enemies)
    return preview


def map_and_labels(level, include_enemies=True):
    """Keep the internal room mapping. F3 labels need not match room IDs."""
    renderer = LevelRenderer(level, preload_room=False)
    terrain = LevelMap(level.data)
    entries = renderer.screen_entries()
    positions = {room: point for room, point in map_positions(terrain).items()
                 if room in entries.values()}
    if not positions:
        raise ValueError('This level has no supported map rooms')
    left = min(x for x, _y in positions.values())
    top = min(y for _x, y in positions.values())
    columns = max(x for x, _y in positions.values()) - left + 1
    rows = max(y for _x, y in positions.values()) - top + 1
    scale = min(MAP_SIZE[0] / (columns * ROOM_SIZE[0]),
                MAP_SIZE[1] / (rows * ROOM_SIZE[1]))
    width, height = round(columns * ROOM_SIZE[0] * scale), round(rows * ROOM_SIZE[1] * scale)
    origin = (MAP_SIZE[0] - width) // 2, (MAP_SIZE[1] - height) // 2
    image = Image.new('RGB', MAP_SIZE, '#101010')
    rooms, frames, labels = {}, {}, {room: label for label, room in entries.items()}
    enemies = map_enemies(level, positions) if include_enemies else None
    for room, frame in clean_room_frames(renderer, terrain, positions, enemies):
        x, y = positions[room]
        # Shared rounded grid edges prevent one-pixel seams or hit-test gaps.
        x1 = origin[0] + round((x - left) * ROOM_SIZE[0] * scale)
        y1 = origin[1] + round((y - top) * ROOM_SIZE[1] * scale)
        x2 = origin[0] + round((x - left + 1) * ROOM_SIZE[0] * scale)
        y2 = origin[1] + round((y - top + 1) * ROOM_SIZE[1] * scale)
        image.paste(frame.resize((x2 - x1, y2 - y1), Image.Resampling.LANCZOS), (x1, y1))
        rooms[labels[room]] = x1, y1, x2, y2
        frames[labels[room]] = frame
    start, exits = level_landmarks(level, terrain, {room: labels[room] for room in positions})
    starts = {start} if start is not None else set()
    alternate = (renderer.cavern_program or {}).get('alternate_entry')
    if alternate is not None and alternate['room'] in positions:
        starts.add(labels[alternate['room']])
    preview = DevelopmentMap(image, rooms, {labels[room]: point for room, point in positions.items()},
                             frozenset(labels[room] for room, actors in enemies[1].items() if actors)
                             if enemies is not None else frozenset(), frames, start=start, exits=exits,
                             starts=frozenset(starts))
    return preview, {room: labels[room] for room in positions}


def read_map(path, fingerprint):
    """Read a validated atlas without loading a level or drawing a missing map."""
    from pop2.preview_cache import read_preview

    cached = read_preview(path, fingerprint)
    if cached is not None:
        try:
            metadata, images = cached
            rooms = {label: tuple(rect) for label, rect in metadata['rooms'].items()}
            positions = {label: tuple(point) for label, point in metadata['positions'].items()}
            frames = {label: images[label] for label in rooms}
            start, exits = metadata['start'], frozenset(metadata['exits'])
            starts = frozenset(metadata.get('starts', ()))
            if (images['overview'].size != MAP_SIZE or not rooms or set(rooms) != set(positions)
                    or any(len(rect) != 4 or not 0 <= rect[0] < rect[2] <= MAP_SIZE[0]
                           or not 0 <= rect[1] < rect[3] <= MAP_SIZE[1] for rect in rooms.values())
                    or any(len(point) != 2 or any(type(v) is not int for v in point)
                           for point in positions.values())
                    or any(frame.size != ROOM_SIZE for frame in frames.values())
                    or start is not None and start not in rooms or not exits.issubset(rooms)
                    or not starts.issubset(rooms)):
                raise ValueError('Invalid cached map geometry')
            return DevelopmentMap(images['overview'], rooms, positions,
                                  frozenset(metadata['enemies']), frames, start=start, exits=exits,
                                  starts=starts)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            pass
    return None


def read_map_details(number, sizes, fingerprint=None):
    """Fit a private copy of a cached F3 map without touching the live scene."""
    from pop2.paths import ASSET_DIR
    from pop2.preview_cache import preview_fingerprint

    if fingerprint is None:
        fingerprint = preview_fingerprint()
    atlas = read_map(ASSET_DIR / '.developer-cache' / f'level-{number}.zip', fingerprint)
    if atlas is not None:
        for size in sizes:
            atlas.detail(size)
    return fingerprint, atlas


def cached_development_map(level, fingerprint, directory=None):
    from pop2.paths import ASSET_DIR
    from pop2.preview_cache import write_preview

    path = (directory or ASSET_DIR / '.developer-cache') / f'level-{level.number}.zip'
    cached = read_map(path, fingerprint)
    if cached is not None:
        return cached
    result = build_development_map(level)
    write_preview(path, fingerprint,
                  dict(rooms=result.rooms, positions=result.positions, enemies=sorted(result.enemy_rooms),
                       start=result.start, exits=sorted(result.exits), starts=sorted(result.starts)),
                  dict(overview=result.image, **result.source_frames))
    return result


def warm_development_maps(levels=(1, 2, 3, 4, 5, 6, 7, 8, 9), directory=None):
    """Prepare the cached F3 map of every available level.

    A code or asset update invalidates the cache; rebuilding a cavern map
    takes about half a second, so the game does it in a background process
    at startup instead of when the map is first opened.
    """
    from pop2.caverns import scenery_available
    from pop2.game_session import GameResources
    from pop2.preview_cache import preview_fingerprint

    resources, fingerprint = GameResources.load(), preview_fingerprint()
    for number in levels:
        if number >= 6 and not scenery_available(number):
            continue
        try:
            cached_development_map(resources.level(number), fingerprint, directory)
        except ValueError:
            continue  # No supported map rooms.


def start_map_warmup():
    """Run `warm_preview_caches` (the Cutscene Viewer's covers, then these maps) in a
    low-priority process; returns it."""
    import subprocess
    import sys

    from pop2.paths import PROJECT_DIR
    from pop2.child_process import worker_command, worker_environment

    options = {}
    if sys.platform == 'win32':
        options['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    try:
        return subprocess.Popen(worker_command('pop2.development_map', '--warm'), cwd=PROJECT_DIR,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=worker_environment(), **options)
    except OSError:
        return None  # The map is then prepared when it is opened.


if __name__ == '__main__':
    import sys

    if sys.argv[1:] == ['--warm']:
        from pop2.preview_cache import warm_preview_caches

        warm_preview_caches()
