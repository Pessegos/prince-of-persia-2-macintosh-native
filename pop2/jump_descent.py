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


def capture_jump_end(motion, state, *, level_number=None):
    if (state.action != 44 or state.source_sequence_id != 4 or motion.dead
            or state.actor_type != 0 or state.level_kind != 3):
        return None
    # Level 5, room 2 also has an unsupported gate stop on the middle floor.
    if motion.row != 2 and (level_number, motion.room, motion.row) != (5, 1, 1):
        return None
    return JumpEnd(replace(state, sound_events=[], sequence_events=[]), motion.room, motion.row)


def descent_drawing(jump, motion, state, previous_drawing=None):
    if not motion.falling or motion.dead or state.action != 102:
        return None
    # Save the reach for the first fall update. Raising this drawing by
    # six pixels lets the head accelerate down into pose 103.
    if (state.source_sequence_id == 7 and previous_drawing is not None
            and previous_drawing.source_sequence_id == 47 and previous_drawing.action == 55):
        return replace(state, current_y=state.current_y - 6)
    # Only bottom-edge falls retain pose 44 when CheckFloor starts SEQS 21.
    if (jump is None or jump.row != 2 or motion.room != jump.room or motion.row != jump.row + 1
            or state.source_sequence_id != 21):
        return None
    # The simulation has advanced its supporting row. Express the retained
    # drawing in that row's coordinates without moving the physical actor.
    return replace(jump.state,
                   current_y=jump.state.current_y + (jump.row - motion.row) * TILE_HEIGHT)


# The visible slope sits four pixels below the sole at the stop anchor.
# Plant the boot for two SEQS 47 updates, then slide down onto the toe.
# Each entry gives the drawing's FRAM anchor, forward offset and drop.
WALL_SLIP = ((37, 6, 4), (37, 6, 4), (55, -9, 9))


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


# Sample the arm's outline, midtone, highlight and shadow from the loaded
# sprite. Each stroke starts at (x, y) and follows that palette (#, m, L, s).
_BALANCE_ARM, _FALL_ARM = (
    # Balance pose
    (((45, 19), (45, 20), (45, 21), (47, 23)), (
        # Keep the trailing hand at its original angle and taper toward the wrist.
        (41, 18, '######'),
        (41, 19, 'smmmms####'),
        (41, 20, 'mmmmmmmmms##'),
        (41, 21, 'LLLLLLLLmmms##'),
        (41, 22, 'mmmmmmmmLLLLms##'),
        (41, 23, 'mssssssmmmLLLmsm##'),
        (41, 24, '#######sssssmmmmms'),
        (48, 25, '#####ssmmm'),
        (53, 26, '###ssm'),
        (56, 27, '###'),
        # Far arm above the belt, preserving the shirt edge.
        (22, 25, 'mms'),
        (21, 26, 'mms'),
        (21, 27, 'Lms'),
        (20, 28, 'Lms'),
        (19, 29, 'Lms'),
        (17, 30, 'Lmms'),
        (15, 31, 'LLmms#'),
        (15, 32, 'mms##'),
        (14, 33, 'ms##'),
        (15, 34, '#'),
    )),
    # First fall pose
    (((20, 20), (20, 21), (20, 22), (20, 24)), (
        (48, 14, '##'),
        (45, 15, '###mLLmm'),
        (41, 16, '####mmLLmms#'),
        (37, 17, '####mmLLLmmmss#'),
        (37, 18, 'mmmLLLmmmmsss##'),
        (37, 19, 'mLLLmmmmss###'),
        (39, 20, 'mmssss##'),
        (39, 21, 'sss###'),
        (39, 22, '###'),
        # Keep the front hand unchanged, roll the lower edge around the elbow.
        (10, 23, 'smm'),
        (10, 24, '###sss'),
        (13, 25, '###'),
    )),
)


def _paint_arm(image, retouch):
    samples, strokes = retouch
    palette = dict(zip('#mLs', (image.getpixel(point) for point in samples)))
    for x, y, stroke in strokes:
        for column, shade in enumerate(stroke, start=x):
            image.putpixel((column, y), palette[shade])


def wall_slip_sprite(pose, sprite):
    """Choose the drawing by simulation pose. Both contact poses use anchor 37."""
    anchor = WALL_SLIP[pose - 50][0] if 50 <= pose <= 52 else pose
    base = sprite(anchor)
    # Allow room behind the shoulder for the arm swing. The renderer
    # anchors the leading edge before mirroring, so the feet stay in place.
    width = {52: 67, 102: 61}.get(pose, base.width)
    image = Image.new('RGBA', (width, base.height))
    if pose == 50:
        # Straighten the torso while the extended leg of 43 is still at
        # the wall. The trailing hand hangs below the waist seam.
        image.paste(base.crop((0, 0, 53, 34)), (7, 0))
        image.paste(base.crop((39, 34, 53, 41)), (46, 34))
        image.alpha_composite(sprite(43).crop((0, 26, 54, 67)), (0, 34))
    elif pose == 51:
        # Keep the front boot of 43 planted. Follow the hip outline above
        # its tucked boot and let the back leg of 53 swing down in its place.
        jump, torso = sprite(43), sprite(49)
        image.paste(jump.crop((0, 26, 45, 38)), (0, 34))
        image.paste(jump.crop((0, 38, 42, 40)), (0, 46))
        image.paste(jump.crop((0, 40, 40, 41)), (0, 48))
        image.paste(jump.crop((0, 41, 25, 67)), (0, 49))
        image.paste(sprite(53).crop((21, 50, 50, 65)), (25, 49))
        # The head lags the shoulders by two pixels. Keep the forward hand
        # of 49 below the waist and open the trailing hand with 43.
        image.paste(torso.crop((0, 0, 39, 16)), (12, 1))
        image.paste(torso.crop((0, 16, 39, 27)), (14, 17))
        image.alpha_composite(torso, (14, 28), (0, 27, 30, 36))
        image.alpha_composite(torso, (14, 37), (0, 36, 11, 40))
        image.paste(jump.crop((50, 21, 65, 29)), (44, 28))
    elif pose == 52:
        # Spread the arms as the torso leans back. The two hands come
        # from 56 and 36, with the rear arm extended at shoulder height.
        torso, legs = sprite(56), sprite(57)
        image.paste(torso.crop((0, 0, 41, 36)), (7, 0))
        image.paste(torso.crop((0, 36, 9, 37)), (7, 36))
        image.paste(sprite(36).crop((27, 12, 53, 24)), (41, 19))
        # Bend the front knee over the last point of contact. The free
        # leg starts to unfold into 102 while the heel lifts off the lip.
        image.alpha_composite(legs, (3, 36), (0, 36, 43, 49))
        image.paste(legs.crop((0, 49, 24, 70)), (3, 49))
        image.paste(sprite(102).crop((29, 49, 57, 71)), (29, 49))
        _paint_arm(image, _BALANCE_ARM)
    else:
        # Sweep the whole rear arm up behind the reaching shoulder. The
        # forward boot turns down into 103 as it clears the stone.
        image.paste(sprite(154).crop((47, 2, 74, 16)), (34, 10))
        image.alpha_composite(base)
        image.paste(sprite(103).crop((13, 59, 32, 70)), (11, 60))
        _paint_arm(image, _FALL_ARM)
    return image
