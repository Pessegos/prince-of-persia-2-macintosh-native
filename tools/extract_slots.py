"""Per-drawer-slot room drawing: dynamic cells without whole-room variants.

The export harness (`recover_room`) calls the original piece drawers once per
(row, column, pass) slot and then orders the admitted commands with DumpTable's
rule. A room's drawing is therefore the concatenation of its slots' fragments,
re-ordered by that stable rule (`pop2.slot_drawing`). A dynamic cell (a loose
floor, a crevice run, the entrance door) changes only the fragments of the
slots whose drawers read it. Rendering each cell alone finds those slots;
rendering the product of states only over the cells one slot depends on
replaces the product over every cell of the room. Whole-room renders of the
original renderer remain the oracle (`check_room_slots`).
"""

import hashlib
from itertools import product
import json
import struct

from pop2.bridge import BRIDGE_LEVEL, BRIDGE_ROOM, BRIDGE_ROW, BRIDGE_TILE
from pop2.crevices import CREVICE_TILE
from pop2.slot_drawing import PLANK_STATES, compose_list
from pop2.terrain import LevelMap

SCHEMA = 2


def slot_fragments(scene):
    """{slot: [[command, kind], ...]} in admission order."""
    fragments = {}
    for command, (slot, kind) in zip(scene['commands'], scene['slots']):
        fragments.setdefault(tuple(slot), []).append([command, kind])
    return fragments


class LazyScenes(dict):
    """{list name: recover_room result}, each drawn on first use."""

    def __init__(self, makers):
        super().__init__()
        self.makers = makers

    def __missing__(self, name):
        self[name] = self.makers[name]()
        return self[name]

    def items(self):
        return [(name, self[name]) for name in self.makers]


def single_states(counts):
    """(unit, state) for every render that changes one unit from rest."""
    return [(unit, state) for unit, count in enumerate(counts) for state in range(1, count)]


def _probe_slots(resting, owned):
    """The passes which read these cells in the rest drawing."""
    targets = {}
    for name, scene in resting.items():
        reads = scene['reads']
        slots = {slot for slot, cells in reads.items() if cells & owned}
        if slots:
            # Border setup can attribute the next column's input reads
            # to the preceding pass. Keep the border together.
            if any(slot[0] == -1 for slot in slots):
                slots.update(slot for slot in reads if slot[0] == -1)
            targets[name] = frozenset(slots)
    return targets


def slot_dependencies(render, counts, unit_cells=None, singles=None, *, changes=None, sparse=False):
    """Rest fragments and, per list, the units each slot depends on.

    A slot depends on a unit when its drawers read one of the unit's cells
    (`unit_cells`, the result's 'reads') in the rest or a single-unit render,
    or when changing that unit alone changes its fragment. `singles` limits
    the single-unit renders (default `single_states(counts)`); the union over
    a partition of them equals the whole (`merge_dependencies`). When given,
    `changes` keeps just the fragments that differ from rest for reuse.
    """
    rest = (0,) * len(counts)
    resting = render(rest)
    base = {name: slot_fragments(scene) for name, scene in resting.items()}
    dependencies = {name: {} for name in base}

    def add_reads(scenes):
        for name, scene in scenes.items():
            for slot, cells in scene.get('reads', {}).items():
                for unit, owned in enumerate(unit_cells or ()):
                    if cells & owned:
                        dependencies[name].setdefault(tuple(slot), set()).add(unit)

    add_reads(resting)
    probes = {}
    for unit, state in single_states(counts) if singles is None else singles:
        states = list(rest)
        states[unit] = state
        if sparse:
            if unit not in probes:
                probes[unit] = _probe_slots(resting, unit_cells[unit])
            scenes = {name: render(tuple(states), slots, track=True)[name]
                      for name, slots in probes[unit].items()}
        else:
            scenes = render(tuple(states))
        add_reads(scenes)
        for name, scene in scenes.items():
            fragments = slot_fragments(scene)
            drawn = probes[unit][name] if sparse else set(base[name]) | set(fragments)
            for slot in drawn:
                if fragments.get(slot) != base[name].get(slot):
                    dependencies[name].setdefault(slot, set()).add(unit)
                    if changes is not None:
                        changes[unit, state, name, slot] = fragments.get(slot, [])
    return base, {name: {slot: tuple(sorted(units)) for slot, units in slots.items()}
                  for name, slots in dependencies.items()}


def merge_dependencies(parts):
    """The union of `slot_dependencies` results over parts of the singles."""
    merged = {}
    for dependencies in parts:
        for name, slots in dependencies.items():
            merged.setdefault(name, {})
            for slot, units in slots.items():
                merged[name].setdefault(slot, set()).update(units)
    return {name: {slot: tuple(sorted(units)) for slot, units in slots.items()}
            for name, slots in merged.items()}


def combination_jobs(counts, dependencies, base, changes):
    """Seed each table in product order. Only interactions need a new draw.

    The dependency pass rendered the full room at rest and with each unit
    changed alone. A missing change means the rest fragment, whereas an
    explicit empty list means the unit removed the fragment.
    """
    rendered = {}
    jobs = []
    for name, slots in dependencies.items():
        by_set = {}
        for slot, depends in slots.items():
            by_set.setdefault(depends, []).append(slot)
        for depends, members in sorted(by_set.items()):
            members.sort()
            table = rendered[name, depends] = {}
            pending = []
            for combination in product(*(range(counts[unit]) for unit in depends)):
                key = ','.join(map(str, combination))
                active = [(unit, state) for unit, state in zip(depends, combination) if state]
                if len(active) > 1:
                    table[key] = None
                    pending.append(combination)
                elif active:
                    unit, state = active[0]
                    table[key] = {slot: changes.get((unit, state, name, slot), base[name].get(slot, []))
                                  for slot in members}
                else:
                    table[key] = {slot: base[name].get(slot, []) for slot in members}
            if pending:
                jobs.append((name, depends, members, pending))
    return rendered, jobs


def render_combinations(render, counts, name, depends, members, combinations):
    """{combination key: {slot: fragment}} for one dependency set."""
    rest = (0,) * len(counts)
    result = {}
    for combination in combinations:
        states = list(rest)
        for unit, state in zip(depends, combination):
            states[unit] = state
        fragments = slot_fragments(render(tuple(states), frozenset(members))[name])
        result[','.join(map(str, combination))] = {slot: fragments.get(slot, []) for slot in members}
    return result


def assemble_lists(base, dependencies, rendered):
    """The exported lists from rest fragments and rendered combinations.

    `rendered` maps (list name, units) to {combination key: {slot: fragment}}.
    A slot whose drawers read a unit's cells but draw the same fragment in
    every combination is stored once, like an independent slot.
    """
    lists = {}
    for name, slots in dependencies.items():
        tables, constant = [], {}
        by_set = {}
        for slot, depends in slots.items():
            by_set.setdefault(depends, []).append(slot)
        for depends, members in sorted(by_set.items()):
            combinations = rendered[name, depends]
            for slot in sorted(members):
                table = {key: fragments[slot] for key, fragments in combinations.items()}
                values = list(table.values())
                if all(value == values[0] for value in values):
                    constant[slot] = values[0]
                else:
                    tables.append([list(slot), list(depends), table])
        fixed = {slot: fragment for slot, fragment in base[name].items() if slot not in slots}
        fixed.update((slot, fragment) for slot, fragment in constant.items() if fragment)
        lists[name] = {'base': [[list(slot), fragment] for slot, fragment in sorted(fixed.items())],
                       'tables': tables}
    return lists


def room_slot_lists(render, counts, unit_cells=None):
    """Exported lists as a function of unit states.

    `render(states)` returns {list name: recover_room result} for one state
    index per unit (0 is the rest state). Each list becomes {'base': [[slot,
    fragment]...], 'tables': [[slot, units, {states: fragment}]...]}.
    """
    changes = {}
    base, dependencies = slot_dependencies(render, counts, unit_cells, changes=changes)
    rendered, jobs = combination_jobs(counts, dependencies, base, changes)
    for name, depends, members, combinations in jobs:
        rendered[name, depends].update(render_combinations(render, counts, name, depends, members, combinations))
    return assemble_lists(base, dependencies, rendered)


def check_room_slots(lists, render, states):
    """The composed lists equal the original renderer's for these states."""
    scenes = render(tuple(states))
    return all(compose_list(record, states) == scenes[name]['commands'] for name, record in lists.items())


def loose_units(choices, keys, groups):
    """Units over a room's loose cells: a crevice run (7:332a) moves together."""
    units, members, seen = [], [], set()
    for index, key in enumerate(keys):
        if index in seen:
            continue
        group = next((group for group in groups if index in group), (index,))
        seen.update(group)
        members.append(list(group))
        units.append(len(choices[key]))
    return units, members


def mutate_level(level, choices, keys, members, states, clears):
    """The level bytes for loose-unit states, as the whole-room export did."""
    mutable = bytearray(level)
    indices = [0] * len(keys)
    for group, state in zip(members, states):
        for index in group:
            indices[index] = state
    for key, index in zip(keys, indices):
        kind, foreground = choices[key][index]
        room, cell = key
        struct.pack_into('>H', mutable, room * 60 + cell * 2, kind)
        struct.pack_into('>H', mutable, 0x780 + room * 120 + cell * 4, foreground)
    for key, index in zip(keys, indices):
        if index == 2 and key in clears:
            room, cell = clears[key]
            offset = 0x780 + room * 120 + cell * 4
            struct.pack_into('>H', mutable, offset, struct.unpack_from('>H', mutable, offset)[0] & 0xf0ff)
    return mutable


def slot_context(program, caverns, prince, level, base):
    """What every room of one level's slot export needs (picklable)."""
    from tools.extract_caverns import (
        climbing_bounds, cleared_below_cell, crevice_groups, loose_floor_cells)
    from tools.extract_scythes import scythe_pairs

    terrain = LevelMap(level)
    choices = loose_floor_cells(terrain)
    clears = {key: below for key in choices if choices[key][0][0] == 11
              and (below := cleared_below_cell(terrain, *key)) is not None}
    source, rects = climbing_bounds(program, caverns, prince)
    # Level five's bridge planks (tile 44, native room 10): rest, wobbling
    # up/down (foreground nibble 1/2, OffsetBrgFloorY 8:0772) and fallen
    # (TriggerBrgFloorMob 8:0c3e-0c54: empty, foreground 0xc000).
    planks = [(tile.room, tile.row * 10 + tile.column) for column in range(10)
              if (tile := terrain.tile(BRIDGE_ROOM, column, BRIDGE_ROW)).kind == BRIDGE_TILE
              and struct.unpack_from('>H', level, 0x218a)[0] == BRIDGE_LEVEL]
    return {'program': program, 'caverns': caverns, 'prince': prince, 'level': level,
            'choices': choices, 'clears': clears, 'source': source, 'rects': rects,
            'entry': base.get('entry_exit'), 'groups': crevice_groups(terrain), 'planks': planks,
            'pairs': scythe_pairs(terrain) if struct.unpack_from('>H', level, 0x2186)[0] in (2, 4) else []}


def room_renderer(context, room, recover, progress=lambda _text: None):
    """(room record without lists, render, counts, unit cells), or None."""
    from pop2.scythes import SCYTHE_STATES

    program, caverns, prince, level = (context[key] for key in ('program', 'caverns', 'prince', 'level'))
    choices, clears, entry, pairs = (context[key] for key in ('choices', 'clears', 'entry', 'pairs'))
    source, actions = context['source'], list(context['rects'])
    terrain = LevelMap(level)
    visible = {(tile.room, tile.row * 10 + tile.column)
               for row in range(-1, 4) for column in range(-1, 11)
               if (tile := terrain.tile(room, column, row)).room is not None}
    keys = sorted(visible & choices.keys())
    keys = sorted(set(keys) | {key for key, below in clears.items() if below in visible})
    scythes = [index for index, (key, partner) in enumerate(pairs) if {key, partner} & visible]
    bridge = [key for key in context['planks'] if key in visible]
    if not keys and not scythes and not bridge:
        return None
    groups = [tuple(keys.index(key) for key in group if key in keys)
              for group in context['groups'] if set(group) & set(keys)]
    counts, members = loose_units(choices, keys, groups)
    counts.extend(len(SCYTHE_STATES) for _index in scythes)
    counts.extend(PLANK_STATES for _key in bridge)
    door = entry is not None and room == entry['room']
    if door:
        counts.append(len(entry['frames']))
    cache = {}

    def unit_level(states):
        """The level bytes with these unit states, except the door's phase."""
        loose = states[:len(members)]
        mutable = mutate_level(level, choices, keys, members, loose, clears)
        for index, state in zip(scythes, states[len(members):]):
            for source_room, cell in pairs[index]:
                offset = 0x780 + source_room * 120 + cell * 4
                # MakeRubble (5:2eea) marks each struck half independently.
                # The blade phase and blood can change without masking that rubble.
                foreground = struct.unpack_from('>H', mutable, offset)[0] & 0xff20
                struct.pack_into('>H', mutable, offset, foreground | SCYTHE_STATES[state])
        for (source_room, cell), state in zip(bridge, states[len(members) + len(scythes):]):
            offset = 0x780 + source_room * 120 + cell * 4
            foreground = struct.unpack_from('>H', mutable, offset)[0]
            if state == 3:
                struct.pack_into('>H', mutable, source_room * 60 + cell * 2, 0)
                struct.pack_into('>H', mutable, offset, 0xc000)
            else:
                struct.pack_into('>H', mutable, offset, (foreground & 0xfff0) | state)
        return mutable

    def door_level(mutable, states):
        offset = 0x780 + room * 120 + entry['cell'] * 4
        foreground = struct.unpack_from('>H', level, offset)[0] & 0xff00
        struct.pack_into('>H', mutable, offset, foreground | entry['frames'][states[-1]]['phase'])

    def render(states, only=None, *, track=False):
        """Only the requested slots for probes (tracked) and combinations (untracked)."""
        if only is not None or states not in cache:
            progress(f'Cavern floor slots: room {room + 1}/32, renders {len(cache) + 1}')
            mutable = unit_level(states)

            def draw(*args, mutable=bytes(mutable), **options):
                if only is not None and not track:
                    return recover(program, caverns, mutable, room, prince, *args, only=only, **options)
                if only is not None:
                    options['only'] = only
                reads = {}
                scene = recover(program, caverns, mutable, room, prince, *args, reads=reads, **options)
                scene['reads'] = reads
                return scene

            lists = {'floor_redraw': lambda: draw(floor_redraw=True)}
            if source is not None:
                lists['climb_source'] = lambda: draw(source)
                lists['climb_141'] = lambda: draw(141)
            else:
                for action in actions:
                    lists[f'climb:{action}'] = lambda action=action: draw(action)
            if door:
                door_level(mutable, states)
            lists['commands'] = lambda mutable=bytes(mutable): draw(mutable=mutable)
            if only is not None:
                return LazyScenes(lists)
            cache[states] = LazyScenes(lists)
        return cache[states]

    def scene_level(states):
        """The level bytes the room's scenery (`commands`) is drawn from."""
        mutable = unit_level(states)
        if door:
            door_level(mutable, states)
        return bytes(mutable)

    render.scene_level = scene_level
    unit_cells = [{keys[index] for index in group} | {clears[keys[index]] for index in group
                                                      if keys[index] in clears}
                  for group in members]
    unit_cells.extend(set(pairs[index]) for index in scythes)
    unit_cells.extend({key} for key in bridge)
    if door:
        unit_cells.append({(room, entry['cell'])})
    record = {'cells': [list(key) for key in keys], 'units': members,
              'scythes': [list(pairs[index][0]) for index in scythes],
              'planks': [list(key) for key in bridge],
              'counts': counts, 'door': door}
    crevices = [unit for unit, group in enumerate(members) if choices[keys[group[0]]][0][0] == CREVICE_TILE]
    if crevices:
        record['crevices'] = crevices
    return record, render, counts, unit_cells


def crevice_dirty_cells(terrain, room, cells):
    """Cells of `room` whose redraw a crevice reveal marks (RuinSetCreviceRevealed).

    7:344a marks each revealed cell visible in the room (IsVisibleRoomCell
    5:3960: the room itself, the left room's last column) and the right
    neighbour of a run's end (low bits 0, not column 9) through 5:1936,
    which maps the left/right rooms by -9/+9 and the rooms above/below by
    -20/+20 (MarkRedraw 5:18f0 keeps indices 0-29).
    """
    offsets = {room: 0, terrain.neighbor(room, 'left'): -9, terrain.neighbor(room, 'right'): 9,
               terrain.neighbor(room, 'up'): -20, terrain.neighbor(room, 'down'): 20}

    def mark(source, cell):
        return cell + offsets[source] if source in offsets else cell

    dirty = set()
    for source, cell in cells:
        if source == room or source == terrain.neighbor(room, 'left') and cell % 10 == 9:
            dirty.add(mark(source, cell))
        if terrain.tile(source, cell % 10, cell // 10).foreground & 3 == 0 and cell % 10 != 9:
            dirty.add(mark(source, cell + 1))
    return sorted(cell for cell in dirty if 0 <= cell < 30)


def crevice_redraw(context, room, record, unit, recover):
    """The drawing a reveal adds over the displayed room: the dirty cells'
    drawers in per-cell redraw mode (RedrawCell 3:1d3a, a5-0x4832 = 0), all
    other units at rest."""
    keys = [tuple(key) for key in record['cells']]
    members = record['units']
    states = [0] * len(members)
    states[unit] = 1
    level = bytes(mutate_level(context['level'], context['choices'], keys, members, states, context['clears']))
    dirty = crevice_dirty_cells(LevelMap(level), room, [keys[index] for index in members[unit]])
    if not dirty:
        return []
    only = frozenset((cell // 10, cell % 10, draw_pass) for cell in dirty for draw_pass in (0, 5, 11, 1))
    return recover(context['program'], context['caverns'], level, room, context['prince'],
                   only=only, cell_redraw=True)['commands']


def room_slot_scenery(context, room, recover, progress=lambda _text: None):
    """One room's slot export, or None when nothing in it is dynamic."""
    prepared = room_renderer(context, room, recover, progress)
    if prepared is None:
        return None
    record, render, counts, unit_cells = prepared
    record = {**record, 'lists': room_slot_lists(render, counts, unit_cells)}
    if record.get('crevices'):
        record['redraws'] = {str(unit): crevice_redraw(context, room, record, unit, recover)
                             for unit in record['crevices']}
    return record


_worker = {}

# Combinations per worker job: small enough to share a large room's work.
CHUNK = 48
# parallel_slot_rooms' progress, which tools.extract_assets.SceneryProgress follows.
ROOMS_MESSAGE = 'Cavern floor slots: rooms {done}/{total}'
COMBINATIONS_MESSAGE = 'Cavern floor slots: combinations {done}/{total}'
# Levels whose recovery machines a worker keeps.
MACHINE_LEVELS = 2


def _start_worker():
    from tools.workers import watch_parent

    watch_parent()


def _use_contexts(source):
    """Load the contexts file `source` once per worker process."""
    if _worker.get('source') != source:
        import pickle

        with open(source, 'rb') as file:
            contexts = pickle.load(file)
        for machines in _worker.get('machines', {}).values():
            for machine in machines:
                machine.close()
        _worker.update(source=source, contexts=contexts, machines={}, renderers={})


def _worker_renderer(level, room):
    from tools.extract_caverns import CavernRecovery, recover_room

    context = _worker['contexts'][level]
    machines = _worker['machines']
    if level in machines:
        machines[level] = machines.pop(level)  # The most recently used last.
    else:
        # Each machine holds tens of megabytes: keep those of the two levels
        # used last (a worker's jobs come mostly in level order).
        while len(machines) >= MACHINE_LEVELS:
            for machine in machines.pop(next(iter(machines))):
                machine.close()
        # One machine tracks the drawers' reads; renders limited to some
        # slots (`only`) track nothing and run on a machine without the
        # memory hooks, which is much faster.
        machines[level] = tuple(
            CavernRecovery(context['program'], context['caverns'], context['prince'], track_reads=track)
            for track in (True, False))
    key = level, room
    if key not in _worker['renderers']:
        tracking, plain = _worker['machines'][level]

        def recover(*args, reads=None, **options):
            return recover_room(*args, _machine=tracking if reads is not None else plain, reads=reads, **options)

        _worker['renderers'] = {key: room_renderer(context, room, recover)}
    return _worker['renderers'][key]


def _worker_dependencies(source, task):
    _use_contexts(source)
    level, room, singles, sparse = task
    _record, render, counts, unit_cells = _worker_renderer(level, room)
    changes = {}
    base, found = slot_dependencies(render, counts, unit_cells, singles, changes=changes, sparse=sparse)
    return base, found, changes


def _worker_combinations(source, task):
    _use_contexts(source)
    level, room, name, depends, members, combinations = task
    _record, render, counts, _cells = _worker_renderer(level, room)
    return render_combinations(render, counts, name, depends, members, combinations)


def _worker_redraw(source, task):
    from functools import partial
    from tools.extract_caverns import recover_room

    _use_contexts(source)
    level, room, record, unit = task
    _worker_renderer(level, room)  # The level's recovery machine.
    recover = partial(recover_room, _machine=_worker['machines'][level][1])
    return crevice_redraw(_worker['contexts'][level], room, record, unit, recover)


# Verified against the complete export at ba75dbbc for the Macintosh CD
# and HFS. The first digest covers the input resources, the second every
# output slot, including ordering inside the lists. See CD_IMAGE_IMPORT.md.
DRAWING_INPUTS = '4c36a1478a3b0cf91272a5a27ef4c0efb6d81f11ca33ef0029c5e804e974d613'
SLOT_OUTPUT = '290ce77340402bbb2edc0a18109b8ea18e4a1da4f6894312c366ba4035f2cc09'


def _drawing_inputs(contexts):
    """Fingerprint decoded resources, independent of HFS fork layout."""
    from pop2.mac_resources import parse_resource_fork

    forks = {}
    for number in sorted(contexts):
        context = contexts[number]
        art = context['caverns']
        artwork = art if isinstance(art, tuple) else (art,)
        for data in (context['program'], context['prince'], *artwork):
            forks[data] = None
    digest = hashlib.sha256()
    for data in forks:
        fork = hashlib.sha256()
        for kind, group in sorted(parse_resource_fork(data).items()):
            for number, item in sorted(group.items()):
                fork.update(kind.encode('mac_roman'))
                fork.update(struct.pack('>h', number))
                fork.update(hashlib.sha256(item['data']).digest())
        digest.update(fork.digest())
    return digest.hexdigest()


def parallel_slot_rooms(contexts, workers, progress=lambda _text: None, *, pool=None):
    """Use sparse probes only for known drawings and verify the entire result.

    A drawer may admit a new command only when two units change together.
    Neither its rest reads nor the individual changes prove independence
    in general. Keep the complete method for every unverified case.
    """
    if set(contexts) == set(range(3, 15)) and _drawing_inputs(contexts) == DRAWING_INPUTS:
        rooms = _parallel_slot_rooms(contexts, workers, progress, pool, sparse=True)
        if hashlib.sha256(json.dumps(rooms, sort_keys=True).encode('ascii')).hexdigest() == SLOT_OUTPUT:
            return rooms
        progress('Rechecking the complete set of scenery drawings...')
    return _parallel_slot_rooms(contexts, workers, progress, pool, sparse=False)


def _parallel_slot_rooms(contexts, workers, progress, pool, *, sparse):
    """{level: {room: record}} for several levels' contexts, by `workers` processes.

    The single-unit renders of every room are shared out first (dependencies),
    then the remaining multi-unit combinations of each dependency set.
    A room's combinations start as soon as its own dependencies are known.
    `pool`, an existing process pool, runs the jobs instead of a new one.
    """
    from concurrent.futures import ProcessPoolExecutor
    from contextlib import ExitStack
    from pathlib import Path
    import pickle
    from queue import Queue
    import tempfile
    from time import monotonic

    records, tasks = {}, []
    for level, context in contexts.items():
        for room in range(32):
            # Without drawing anything: the room's units and state counts.
            prepared = room_renderer(context, room, recover=None)
            if prepared is not None:
                records[level, room] = prepared[0]
                singles = single_states(prepared[2])
                tasks.extend((level, room, singles[start:start + CHUNK // 4], sparse)
                             for start in range(0, max(len(singles), 1), CHUNK // 4))
    with ExitStack() as stack:
        # The contexts (several megabytes) reach each worker through a file:
        # as pool arguments, every process start would wait for the transfer.
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='pop2-slots-')))
        source = str(directory / 'contexts.pickle')
        Path(source).write_bytes(pickle.dumps(contexts, pickle.HIGHEST_PROTOCOL))
        if pool is None:
            pool = stack.enter_context(ProcessPoolExecutor(workers, initializer=_start_worker))
        finished = Queue()
        submitted = set()

        shown = [0.0]

        def report(text, last=False):
            # Thousands of jobs: at most twenty messages a second.
            now = monotonic()
            if last or now - shown[0] >= 0.05:
                shown[0] = now
                progress(text)

        def submit(kind, key, function, task):
            future = pool.submit(function, source, task)
            submitted.add(future)
            future.add_done_callback(lambda future: finished.put((kind, key, future)))

        try:
            waiting = {}
            for index, task in enumerate(tasks):
                waiting[task[:2]] = waiting.get(task[:2], 0) + 1
                submit('dependencies', (task[:2], index), _worker_dependencies, task)
            for (level, room), record in records.items():
                for unit in record.get('crevices', ()):
                    submit('redraw', ((level, room), unit), _worker_redraw, (level, room, record, unit))
            bases, parts, dependencies, rendered, redraws, changes = {}, {}, {}, {}, {}, {}
            rooms_done = combinations_done = total = 0
            while submitted:
                kind, key, future = finished.get()
                submitted.discard(future)
                if kind == 'dependencies':
                    (room_key, index), (base, found, changed) = key, future.result()
                    rooms_done += 1
                    report(ROOMS_MESSAGE.format(done=rooms_done, total=len(tasks)), rooms_done == len(tasks))
                    bases[room_key] = base
                    parts.setdefault(room_key, {})[index] = found
                    changes.setdefault(room_key, {}).update(changed)
                    waiting[room_key] -= 1
                    if waiting[room_key]:
                        continue
                    dependencies[room_key] = merge_dependencies(
                        part for _index, part in sorted(parts.pop(room_key).items()))
                    # The room's combination jobs, in the order of a serial export.
                    level, room = room_key
                    if sparse:
                        # Only after all parts have arrived do we know
                        # which slots a single-unit draw ever changed.
                        active = {(name, slot) for _, _, name, slot in changes[room_key]}
                        for name, slots in dependencies[room_key].items():
                            for slot in list(slots):
                                if (name, slot) not in active:
                                    del slots[slot]
                    rendered[room_key], jobs = combination_jobs(
                        records[room_key]['counts'], dependencies[room_key], base, changes.pop(room_key))
                    for name, depends, members, combinations in jobs:
                        for start in range(0, len(combinations), CHUNK):
                            job = level, room, name, depends, members, combinations[start:start + CHUNK]
                            submit('combinations', (room_key, name, depends), _worker_combinations, job)
                            total += 1
                elif kind == 'combinations':
                    room_key, name, depends = key
                    rendered[room_key][name, depends].update(future.result())
                    combinations_done += 1
                    if rooms_done == len(tasks):
                        report(COMBINATIONS_MESSAGE.format(done=combinations_done, total=total),
                               combinations_done == total)
                else:
                    redraws[key] = future.result()
        except BaseException:
            # The executor drops the queued jobs itself: cancelling their
            # futures here could stop a breaking pool's manager thread.
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    redraws = {room_key: {str(unit): redraws[room_key, unit] for unit in record['crevices']}
               for room_key, record in records.items() if record.get('crevices')}
    rooms = {level: {} for level in contexts}
    for (level, room), record in records.items():
        rooms[level][room] = {**record, 'lists': assemble_lists(bases[level, room], dependencies[level, room],
                                                                 rendered.get((level, room), {}))}
        if record.get('crevices'):
            rooms[level][room]['redraws'] = redraws[level, room]
    return rooms


def loose_floor_slot_scenery(program, caverns, prince, level, base, progress=lambda _text: None,
                             *, recover=None, workers=1, rooms=None):
    """The loose-floor/crevice/scythe/plank/entrance drawing of every room.

    A room's units are its loose cells (crevice runs together), then its
    scythes (60 states each), its bridge planks, then the entrance door's
    closing frames in the entry room. With `workers` > 1 the rooms are drawn
    by that many processes; the result is identical. `rooms` supplies rooms
    already drawn by `parallel_slot_rooms`.
    """
    from tools.extract_caverns import loose_shift_tables, recover_room

    context = slot_context(program, caverns, prince, level, base)
    result = {'schema': SCHEMA, 'shifts': loose_shift_tables(program, level),
              'cells': {f'{room}:{cell}': values for (room, cell), values in context['choices'].items()},
              'climb': {'source': context['source'],
                        'rects': {str(action): list(rect) for action, rect in context['rects'].items()}},
              'scythe_units': True, 'plank_units': True, 'rooms': {}}
    if struct.unpack_from('>H', level, 0x2186)[0] == 2:
        # Temple loose cells end with their phase-3 shake image (since
        # 2026-11-16; the ruins' have had it from the start).
        result['shake_pairs'] = True
    if rooms is not None:
        pass
    elif workers > 1:
        rooms = parallel_slot_rooms({0: context}, workers, progress)[0]
    else:
        recover = recover or recover_room
        rooms = {room: room_slot_scenery(context, room, recover, progress) for room in range(32)}
    result['rooms'] = {str(room): scene for room, scene in sorted(rooms.items()) if scene is not None}
    return result
