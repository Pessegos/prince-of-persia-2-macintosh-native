"""Cavern jump endings drawn independently of collision and foot placement."""

from dataclasses import dataclass, replace

from PIL import Image

from pop2.opponent_generation import character_column
from pop2.sequence_runtime import SequenceState
from pop2.terrain import TILE_HEIGHT, floor_contact_x


@dataclass(frozen=True)
class JumpEnd:
    state: SequenceState
    room: int
    row: int


def capture_jump_end(motion, state):
    # CheckFloor consumes pose44 when StartFall immediately advances SEQS21.
    # Retain its pre-alignment drawing point for this bottom-edge transition.
    if (motion.row != 2 or motion.dead or state.actor_type != 0 or state.level_kind != 3
            or state.source_sequence_id != 4 or state.action != 44):
        return None
    return JumpEnd(replace(state, sound_events=[], sequence_events=[]), motion.room, motion.row)


def descent_drawing(previous, motion, state):
    if (previous is None or not motion.falling or motion.dead
            or motion.room != previous.room or motion.row != previous.row + 1
            or state.source_sequence_id != 21 or state.action != 102):
        return None
    # The simulation has advanced its supporting row. Express the retained
    # drawing in that row's coordinates without moving the physical actor.
    return replace(previous.state,
                   current_y=previous.state.current_y + (previous.row - motion.row) * TILE_HEIGHT)


# SEQS 47 normally brings the Prince to his feet. Over a gap, use its three
# updates to catch the lip with a boot, slip and reach into the normal fall.
# Each entry gives the drawing's FRAM anchor, forward offset and drop.
WALL_SLIP = ((37, 6, 0), (55, -10, 3), (102, -16, 11))


def wall_slip_drawing(jump, previous, motion, state, level_map, frames):
    """Only carry a running jump through consecutive unsupported bump poses."""
    if (state.source_sequence_id != 47 or not 50 <= state.action <= 52
            or motion.dead or motion.falling or state.sequence_mode == 13):
        return None
    step = state.action - 50
    if step == 0:
        if jump is None or jump.room != motion.room or jump.row != motion.row:
            return None
    elif (previous is None or previous.source_sequence_id != 47
          or previous.action != WALL_SLIP[step - 1][0]):
        return None
    foot = floor_contact_x(state.target_x, state.facing, frames[state.action])
    if level_map.supports(motion.room, character_column(foot), motion.row):
        return None
    action, forward, drop = WALL_SLIP[step]
    x = state.target_x + (forward if state.facing else -forward)
    return replace(state, action=action, current_x=x, target_x=x, current_y=state.current_y + drop)


def wall_slip_sprite(action, sprite):
    """Join the original left-facing Kid drawings before mirroring and clipping."""
    base = sprite(action)
    image = Image.new('RGBA', base.size)
    if action == 37:
        # Pin the boot at the lip. The knee gives two pixels as the
        # hips carry forward and down.
        legs = sprite(43)
        image.paste(base.crop((0, 0, 55, 35)), (5, 2))
        image.paste(base.crop((39, 35, 55, 41)), (44, 37))
        image.alpha_composite(legs, (9, 37), (11, 27, 54, 41))
        image.paste(legs.crop((0, 43, 25, 67)), (0, 51))
        image.alpha_composite(legs, (23, 51), (25, 41, 54, 53))
    elif action == 55:
        # The toe turns down the slope. Keep the other knee bent until
        # the leg can swing underneath him in the fall.
        legs = sprite(37)
        image.paste(legs.crop((0, 41, 60, 49)), (0, 41))
        image.paste(legs.crop((0, 49, 25, 75)), (0, 49))
        image.paste(sprite(53).crop((21, 50, 50, 65)), (25, 49))
        # Head and shoulders lag the recoil of the waist. Dropping the
        # chest here avoids holding him up for a beat and then snapping down.
        image.paste(base.crop((8, 0, 61, 16)), (0, 5))
        image.paste(base.crop((6, 16, 61, 19)), (0, 21))
        image.paste(base.crop((4, 19, 61, 36)), (0, 24))
        image.alpha_composite(base, (10, 41), (14, 36, 22, 39))
    else:
        # Raise the trailing arm about the shoulder. The leading hand
        # opens below shoulder height before the full reach in pose 102.
        image.paste(sprite(55).crop((39, 17, 61, 32)), (34, 17))
        image = image.rotate(16, center=(35, 21))
        image.alpha_composite(base)
        # The back foot is still tucked up, one beat behind the front.
        image.paste((0, 0, 0, 0), (29, 64, 57, 71))
        image.paste(sprite(53).crop((21, 50, 50, 65)), (28, 49))
        forearm = sprite(56)
        image.paste((0, 0, 0, 0), (0, 17, 21, 26))
        image.paste(forearm.crop((0, 23, 16, 30)), (5, 20))
        image.paste(forearm.crop((0, 30, 12, 37)), (5, 27))
    return image
