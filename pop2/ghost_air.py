"""Visual inputs for optional ambience, independent of the run's clock and RNG."""

PHASES = (None, 'window', 'fall', 'landing', 'rise', 'done')
ABSENT = -32768
WINDOW = ('flock', 'nearby', 'strides')


def feet_row(feet):
    return (feet.x, feet.foot, feet.floor, feet.down, feet.falling,
            feet.speed, feet.action, feet.grounded, feet.sequence, feet.height)


def window(groups, events, keys, age):
    if events is None:
        return
    x, y = (ABSENT, ABSENT) if events.prince is None else (round(v * 2) for v in events.prince)
    groups.setdefault('flock', []).append((age, PHASES.index(events.opening), events.opening_tick,
                                           x, y, events.fighting))
    if events.guards:
        groups.setdefault('nearby', []).extend((age, *guard) for guard in events.guards)
    if events.steps:
        groups.setdefault('strides', []).extend(
            (age, keys[s.key], s.x, s.floor, *s.pose, ABSENT if s.fall_speed is None else s.fall_speed, s.watching)
            for s in events.steps)


def observe(groups, renderer):
    """Reuse the read-only inputs of the frame just drawn, including idle room loads."""
    tick = renderer.effect_tick
    groups['air'] = [(renderer.effect_seed, tick)]
    if renderer.rooftop_world is not None:
        groups['outdoors'] = [(renderer.rooftop_seed, renderer.rooftop_attempt - 1, renderer.dove_take)]
        window(groups, renderer.effect_events, renderer.effect_keys, 0)
    elif renderer.beach_world is not None:
        groups['outdoors'] = [(renderer.beach_seed, 0, 0)]
    elif (cave := renderer.ambience) is not None and hasattr(cave, 'ledge_grit'):
        if renderer.level.number >= 6:
            from pop2.ghost_sky import observe_ruins

            observe_ruins(groups, renderer)
        else:
            if cave.tick == 1:
                groups['cave_entry'] = [(cave.room,)]
            groups['firelight'] = [(i, f.frame) for i, f in enumerate(cave.flickers) if f.tick == cave.tick]
        # Ledge grit inherits a random stream across cuts.
        # At most four grains once on impact, never the frame's pixels.
        groups['chips'] = [(edge.x, edge.y, edge.side, *grain)
                           for edge in cave.ledge_grit.breaks if not edge.age for grain in edge.grains]
    if renderer.effect_joins:
        groups['joined'] = [(at, room) for room, at in renderer.effect_joins.items() if at >= tick - 1]


def opening(groups, renderer):
    """Only on the first packet of an attempt, before the race clock starts."""
    if 'outdoors' not in groups or not renderer.effect_opening:
        return
    seed, tick = groups['air'][0]
    if seed != renderer.effect_seed or tick > len(renderer.effect_opening):
        return
    groups['joined'] = [(at, room) for room, at in renderer.effect_joins.items() if at <= tick]
    for index, (footing, events, keys) in enumerate(renderer.effect_opening[:max(0, tick - 1)], 1):
        age = tick - index
        if footing:
            groups.setdefault('get_up', []).append((age, *feet_row(footing)))
        window(groups, events, keys, age)


def before(original, tick):
    """One forced opening step, also used to put the opening in a story video."""
    seed, end = original['air'][0]
    age = end - tick
    groups = {'air': [(seed, tick)], 'outdoors': original['outdoors']}
    groups['joined'] = [(at, room) for at, room in original.get('joined', ()) if tick - 1 <= at <= tick]
    for name in WINDOW:
        groups[name] = [(0, *row[1:]) for row in original.get(name, ()) if row[0] == age]
    for when, *row in original.get('get_up', ()):
        if when == age:
            groups['footing'] = [tuple(row)]
            break
    return groups


def join(renderer, groups, tick):
    """A flock and tide can move in other rooms before the first visit there."""
    for at, room in groups.get('joined', ()):
        if at > tick or room in renderer.effect_joins:
            continue
        if renderer.level.number == 1:
            if room not in renderer.supported_rooms_cache():
                continue
        elif room not in renderer.beach_strip():
            continue
        read, make = renderer.ambience_kind()
        if room not in renderer.ambience_air:
            renderer.ambience_air[room] = read(renderer.level.number, room, renderer.room(room))
        make(room, renderer.ambience_air[room])


def grit_mask(ambience, groups):
    """Only these pixels of the preceding drawing were hit by falling grit."""
    import numpy
    from pop2.ruins_ambience import HEIGHT, WIDTH

    ambience.prince_mask = None
    if groups.get('grains'):
        mask = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        for x, y in groups['grains']:
            if x < WIDTH and y < HEIGHT:
                mask[y, x] = True
        ambience.prince_mask = mask


def ledge_chips(cave, groups):
    """Keep the original impact even when the approach was in another cave."""
    from pop2.ledge_grit import LedgeBreak

    grit = cave.ledge_grit
    if grit.breaks and not grit.breaks[-1].age:
        grit.breaks.pop()
    if rows := groups.get('chips'):
        grit.breaks.append(LedgeBreak(*rows[0][:3], tuple(row[3:] for row in rows)))


def watchers(environment, groups):
    """Draw even on a repeated picture, without giving the guard another tick."""
    keys = {x: key for age, key, x, *_, watching in groups.get('strides', ()) if not age and watching}

    def draw_guard(layer, guard, bounds):
        key = keys.get(guard.state.target_x)
        if key is not None and environment.dock_stance(guard):
            return environment.draw_dock_guard(layer, guard, bounds, key)
        return None

    environment.draw_ambient_guard = draw_guard


def rooftop_events(scene, environment, groups):
    """The actual sequence of a linked run can differ from its displayed sequence."""
    from copy import copy
    from dataclasses import replace

    from pop2.rooftop_ambience import GuardStep, RooftopEvents

    fields = next((r for r in groups.get('flock', ()) if not r[0]), None)
    if not fields:
        return RooftopEvents()
    _, phase, tick, px, py, fighting = fields
    centre = (px / 2, py / 2) if px != ABSENT else None
    guards = tuple((x, y) for age, x, y in groups.get('nearby', ()) if not age)
    steps = []
    for age, key, x, floor, sequence, action, speed, watching in groups.get('strides', ()):
        if age:
            continue
        fall = None if speed == ABSENT else speed
        contact = None
        for guard in scene.combat.guards:
            state = guard.state
            if (state.target_x, state.action) == (x, action):
                # Compute the mask from the local artwork for this guard, never a file-supplied sprite ID.
                linked = copy(guard)
                linked.state = replace(state, sequence_id=sequence)
                contact = environment.drawn_step(linked, key, scene.room_id, fall, watching).contact
                break
        steps.append(GuardStep(key, x, floor, (sequence, action), fall, contact, watching))
    left, top, *_ = scene.player_bounds()
    contact = environment.plaster_contact(scene.terrain_motion.row, left, top)
    return RooftopEvents(PHASES[phase], tick, centre, contact, guards, fighting, tuple(steps))
