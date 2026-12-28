"""Only read already loaded actors and mechanisms. Never run a controller."""

from pop2.combat_art import slab_crush_draw_state
from pop2.environments import environment_for
from pop2.final_scenery import CRYSTAL_ROOM
from pop2.ghost_air import feet_row, observe
from pop2.ghost_stage import (AMBIENCE, ARMED, DOS_INK, FALLING, HEADS, NO_NECK, NO_PIECE,
                              ON_LEDGE, SERPENT, WALL_SLIP, puffs)
from pop2.opponent_selection import nearest_opponent


def state_words(state):
    return (state.source_sequence_id, state.action, state.target_x, state.current_y,
            state.facing, state.animation_state, state.actor_type, state.sequence_mode, state.hit_flash)


def cast(scene, displayed):
    combat, kid = scene.combat, scene.sequence_state
    env = environment_for(scene)
    flags = 0
    if scene.potion_colors == 'dos':
        flags |= DOS_INK
    if scene.cave_ambience_enabled:
        flags |= AMBIENCE
    if scene.terrain_motion.falling:
        flags |= FALLING
    if scene.ledge_climbing or scene.ledge_hanging:
        flags |= ON_LEDGE
    state, height, custom = displayed if displayed is not None else env.drawn_player(kid)
    if scene.sword_drawn:
        flags |= ARMED
    if custom is not None:
        flags |= WALL_SLIP
    # visible_ruins() can load a bank after restore. Even that first load
    # belongs to the game, never to the recorder.
    ruins = getattr(combat, 'ruins', None)
    others = []
    if ruins is not None:
        flags |= HEADS
        others = ruins.living(combat.player.room)
        if kid.animation_state == 10:
            target = nearest_opponent(combat.player, [a for a in others if a.alive])
            if target and target.state.actor_type == 11:
                flags |= SERPENT
    flash = getattr(scene, 'palette_flash', None)
    move = scene.terrain_motion
    player = (*state_words(kid), scene.action, scene.player_x, move.room, move.row,
              env.draw_sag(combat.player), -1 if flash is None else flash, flags)
    groups = {'player': [player]}
    if height is not None:
        groups['adjusted'] = [(state.action, state.target_x, state.current_y, height)]
    if scene.peaceful:
        return groups
    guards = []
    crush = getattr(scene, 'slab_crush_poses', {})
    for guard in (*combat.visible_guards(), *others):
        state = slab_crush_draw_state(guard, crush)
        neck = getattr(getattr(guard, 'ruins', None), 'neck', None)
        piece = getattr(getattr(guard, 'flame_sword', None), 'piece', None)
        guards.append((*state_words(state), guard.row, env.draw_sag(guard),
                       NO_PIECE if piece is None else piece, *(neck or (NO_NECK, 0)),
                       guard.palette_variant))
    groups['guard'] = guards
    if scene.game.level.kind == 3 and 217 <= kid.action <= 226:
        active = combat.active_guards()
        if active:
            groups['exit_y'] = [(active[-1].state.current_y,)]
    return groups


def words(mapping):
    return [(room, cell, value) for (room, cell), value in mapping.items()]


def tiles(mapping):
    return [(room, cell, kind, value) for (room, cell), (kind, value) in mapping.items()]


def cave(groups, scene, state):
    room = scene.room_id
    metadata = scene.level_renderer.cavern_program
    lights = metadata.get('torches', {}).get(str(room), ())
    groups['torch'] = [(item['room'], item['cell'], state.torches[key]) for item in lights
                       if (key := (item['room'], item['cell'])) in state.torches]
    groups['potion'] = words(state.potions.phases)
    groups['item'] = tiles(state.potions.tiles)
    groups['loose'] = tiles(state.loose.tiles)
    groups['contact'] = words(state.loose.active)
    groups['falling'] = [(b.room, b.column, b.row, b.y, b.velocity, b.mob_type)
                         for b in state.loose.falling if b.room is not None]
    groups['gate'] = words(state.plates.foreground)
    groups['spike'] = words(state.spikes.foreground)
    groups['scythe'] = words(state.scythes.foreground)
    groups['dart'] = [(d.room, d.x, d.y, d.row, d.dx, d.dy) for d in state.plates.darts.projectiles]
    if state.lava.pools:
        groups['pool'] = [(*key, p.flags) for key, p in state.lava.pools.items()]
        groups['bubble'] = [(*key, *b[1:]) for key, p in state.lava.pools.items()
                            for b in p.bubbles if b[0]]
    groups['plank'] = tuple(state.bridge.planks)
    if state.carpet.counter:
        groups['carpet'] = [(state.carpet.counter, state.carpet.crashed)]
    groups['rock'] = tuple(state.rocks.bank)
    groups['trapdoor'] = tuple(state.trapdoors.drawn)
    if state.flame:
        groups['flame'] = [(state.flame,)]
    if scene.game.level.kind == 6:
        bank = state.final_scenery if room == CRYSTAL_ROOM else state.final_scenery_drawn
        groups['palace'] = [(r, cell, value) for (r, cell), value in bank.items() if r == room]
        # Palace burning sprites can uncover the previous pose's front cells.
        view, tick, marks, old = getattr(scene, 'palace_front_state', (None, None, (), ()))
        if view == (scene.combat, room):
            groups['marks'] = tuple(old if tick == scene.combat.world_frame else marks)
    magic = getattr(state, 'final_magic', None)
    if magic is not None:
        groups['magic'] = [(magic.shadow, magic.flash, magic.palette, scene.combat.player.life)]
        for name, body in (('body', magic.body), ('crushed', magic.rock_crush_body)):
            if body is not None and body.room == room:
                groups[name] = [(*state_words(body.state), body.row)]
        ball = magic.fireball
        if ball is not None and ball.active and ball.room == room:
            groups['fireball'] = [(ball.x, ball.y, ball.row, ball.frame, ball.burst)]
    if state.shadow and state.shadow.motion.room == room:
        groups['shadow'] = [(*state_words(state.shadow.state), state.shadow.motion.row, state.shadow.palette)]
    if state.jinnee and state.jinnee.motion.room == room:
        groups['jinnee'] = [(*state_words(state.jinnee.state), state.jinnee.motion.row)]


def capture(scene, displayed=None):
    groups = cast(scene, displayed)
    if scene.cave_ambience_enabled:
        renderer = scene.level_renderer
        if scene.game.level.number <= 9 and hasattr(renderer, 'effect_seed'):
            observe(groups, renderer)
        step = getattr(renderer, 'ambience_input', None)
        if step and scene.room_id == step[0]:
            _, feet, thuds, shakes = step
            if feet:
                groups['footing'] = [feet_row(feet)]
            groups['thud'] = [(t.left, t.right, t.left_floor, t.right_floor, puffs().index(t.kind),
                               t.slab, t.only, t.forward) for t in thuds]
            groups['shake'] = [(room, kind == 'stamp', row) for room, kind, row in shakes]
    game = scene.game
    if game.caverns is not None:
        cave(groups, scene, game.caverns)
    elif game.desert is not None:
        d = game.desert
        groups['desert'] = [(d.symbol, d.marked_stone, d.gate, d.palette_phase,
                             *(s.phase for s in d.stones))]
    elif game.harbor is not None:
        h = game.harbor
        opening = game.opening
        glass = opening.glass_frame if opening else None
        groups['roof'] = [(h.ship_frame, h.wave_frame, opening.curtain_frame if opening else 8,
                           glass + 1 if glass is not None else 0)]
        groups['splash'] = [(w.room, w.x, w.tumble, w.age) for w in h.water.values() if w.age < 6]
    return groups
