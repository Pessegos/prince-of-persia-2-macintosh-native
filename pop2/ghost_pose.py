"""A picture of one timed update, independent of the live fighter."""

from typing import NamedTuple
from zlib import crc32


MIRROR = 1
SWORD = 2
SECOND_SWORD = 4
SHADOW = 8
UPSIDE_DOWN = 16
HIDDEN = 32
RETRY = 64
LOADED = 128
BRANCH = RETRY | LOADED
DIED = 256


def valid_player_row(row):
    """Keep the saved player's physical range, including offscreen falls.

    On the rooftops the camera can stay put while a fatal fall reaches
    floor row 6. The displayed pose and its scene packet use this same row.
    """
    return -2 <= row <= 8


class Entrance(NamedTuple):
    seed: int = 0
    steps: int = 0
    minutes: int = 0
    remaining: int = 0
    stage: int = -1
    life: int = 0
    capacity: int = 0
    sword: int = 0
    mode: int = 0
    symbol: int = -1
    marked: int = -1
    assists: int = 0
    flip: int = 0


def random_seed(scene):
    seed = getattr(getattr(scene.combat, 'rng', None), 'seed', None)
    return seed if isinstance(seed, int) else 0


def entrance(scene):
    game = scene.game
    player, story = game.combat.player, game.story
    return Entrance(random_seed(scene), game.runtime.footsteps.count, story.minutes,
                    story.frames_remaining, story.tree_stage, player.life, player.max_life,
                    game.sword_type, player.state.sequence_mode,
                    game.desert.symbol if game.desert else -1, game.desert.marked_stone if game.desert else -1,
                    int(scene.peaceful) | int(scene.god_mode) * 2,
                    game.caverns.potions.flip_timer if game.caverns else 0)


def input_mask(scene):
    held = scene.held_directions
    buttons = (-1 in held, 1 in held, scene.up_held, scene.down_held, scene.shift_held, scene.ctrl_held)
    return sum(1 << bit for bit, down in enumerate(buttons) if down)


class Pose(NamedTuple):
    duration: int
    room: int
    row: int
    action: int
    x: int
    bottom: int
    target_x: int
    current_y: int
    animation_state: int
    sequence: int
    flags: int
    height: int
    inputs: int
    life: int
    capacity: int
    seed: int
    world_frame: int = 0
    check: int = 0


def state_check(scene):
    """A diagnostic sample, never a proof of an input replay."""
    state, game = scene.sequence_state, scene.game
    point = game.checkpoint
    values = (state.sequence_id, state.cursor, state.sequence_mode, state.current_x,
              state.horizontal_velocity, state.vertical_velocity, scene.terrain_motion.room,
              game.story.minutes, game.story.frames_remaining, game.story.tree_stage,
              game.sword_type, game.ruins_entry, point.checkpoint.slot if point else None,
              tuple((g.state.action, g.state.target_x, g.state.current_y, g.life)
                    for g in scene.combat.guards))
    return crc32(repr(values).encode('ascii'))


def sample(scene, duration, *, checkpoint=False):
    """Observe the pose *before* the step billed to the outgoing room.

    The painter uses a different X from the supporting foot. Keep both
    and the already resolved drawing height, including bridge sag.
    """
    from pop2.environments import environment_for

    env = environment_for(scene)
    state, height, _sprite = env.drawn_player(scene.sequence_state)
    action = scene.action if height is None else state.action
    player = scene.combat.player
    bottom = scene.player_floor_y() + state.current_y + scene.frames[action].offset_y + env.draw_sag(player)
    flags = MIRROR if state.facing else 0
    if scene.sword_drawn or state.sequence_mode == 13:
        flags |= SWORD
    if scene.sword_set() == 2:
        flags |= SECOND_SWORD
    if state.actor_type == 1 or getattr(env, 'player_palette', lambda: None)() is not None:
        flags |= SHADOW
    if scene.world_flipped():
        flags |= UPSIDE_DOWN
    if state.sequence_mode in (4, 5, 6, 7, 10, 12):
        flags |= HIDDEN
    return Pose(duration, scene.room_id, scene.terrain_motion.row, action,
                scene.player_x if height is None else state.target_x, bottom, state.target_x,
                state.current_y, state.animation_state, state.source_sequence_id, flags, height or 0,
                input_mask(scene), player.life, player.max_life, random_seed(scene),
                scene.combat.world_frame, state_check(scene) if checkpoint else 0)
