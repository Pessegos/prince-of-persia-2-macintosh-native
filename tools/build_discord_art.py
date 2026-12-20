"""Render candidate Rich Presence pictures locally from a Macintosh import."""

from contextlib import closing
from pathlib import Path
from random import Random
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from pop2.animation_data import shape_id_for_action
from pop2.combat_art import HealthArtwork
from pop2.game_session import GameResources
from pop2.harbor import Harbor
from pop2.paths import CODE_DIR, OUTPUT_DIR
from pop2.presence import CAVERN_ART, CHAPTER_ART, RUINS_ART, STATUS_ICONS, TEMPLE_ART, TOWER_ART, TREE_ART
from pop2.render_opening import (
    build_opening_room, character_sprite_top, decode_ctbl, decode_shap, draw_harbor,
    kid_palette_for_level, load_resource_file,
)
from pop2.terrain import floor_y
from pop2.temple_shadow import FLAME_PALETTE


LEVEL_ONE_SELECTION = {'palace': 'leap', 'harbor': 'push'}

# Native (left, top, side) at the gallery's chapter times. The horse
# and the first tree already have pictures in their respective exports.
CHAPTER_CROPS = {
    'opening': (184, 62, 230), 'opening_titles': (63, 0, 384),
    'opening_story': (96, 62, 230), 'voyage': (246, 62, 230),
    'discovery': (140, 62, 230), 'carpet': (169, 126, 232),
    'vision': (153, 126, 236), 'tower': (18, 1, 218),
    'spell': (87, 0, 384), 'happy': (116, 34, 274),
}


def voyage():
    # The opening painting of The Voyage, before the frame and caption.
    resources = load_resource_file('NIS.rsrc')
    return decode_shap(resources['SHAP'][28001]['data'], decode_ctbl(resources['CTBL'][28001]['data']))


def rooftops(number, *, harbor=None, prince=None):
    """Draw a one-based rooftop room with the ship's two passes around the actor."""
    room_id = number - 1
    room = build_opening_room(room_id=room_id)
    if harbor is None:
        harbor = Harbor()
    frame = draw_harbor(room.background, room_id, harbor)
    frame = Image.alpha_composite(frame, room.foreground)
    if prince is not None:
        sprite, x, y, row = prince
        # The edge of the roof covers the toe just as the Prince takes off.
        cover = room.actor_mask(row).crop((x, y, x + sprite.width, y + sprite.height))
        frame.paste(sprite, (x, y), ImageChops.subtract(sprite.getchannel('A'), cover))
    return draw_harbor(frame, room_id, harbor, front=True)


def action_pictures():
    resources = GameResources.load()
    palette = kid_palette_for_level(resources.kid, resources.level(1).kind)

    def pose(action, x, dy, row=1):
        # These left-facing frames have no sword attachment.
        record = resources.frames[action]
        shape = shape_id_for_action(resources.frames, resources.first_shape_id, action)
        body = decode_shap(resources.kid['SHAP'][shape]['data'], palette)
        top = character_sprite_top(floor_y(row) + dy + record.offset_y, body.height)
        return body, x - record.offset_x, top, row

    # Macintosh demo 250, frames 407–409 (zero-based). The same jump works in play.
    leap = rooftops(1, prince=pose(41, 214, -26))
    yield 'palace', 'leap', leap, (149, 80, 208)
    yield 'palace', 'takeoff', rooftops(1, prince=pose(40, 244, -6)), (152, 88, 214)
    yield 'palace', 'descent', rooftops(1, prince=pose(42, 181, -28)), (134, 83, 210)
    yield 'palace', 'close', leap, (163, 91, 178)

    # Keep the ship and waves at the phases observed during the running grab.
    grip = rooftops(19, harbor=Harbor(ship_frame=31, wave_frame=3), prince=pose(80, 55, 0, row=2))
    jump = rooftops(19, harbor=Harbor(ship_frame=23, wave_frame=3), prince=pose(41, 163, -26))
    push = rooftops(19, harbor=Harbor(ship_frame=22, wave_frame=2), prince=pose(40, 193, -6))
    yield 'harbor', 'grip', grip, (0, 188, 149)
    yield 'harbor', 'jump', jump, (80, 76, 237)
    yield 'harbor', 'push', push, (69, 60, 231)
    yield 'harbor', 'stern', grip, (0, 93, 253)


def level_one_pictures():
    # Left, top and side in native pixels, relative to each source.
    view = voyage()
    yield 'palace', 'domes', view, (10, 3, 171)
    yield 'harbor', 'sails', view, (168, 0, 216)
    yield 'palace', 'window', rooftops(4), (91, 0, 290)
    yield 'palace', 'arch', rooftops(2), (74, 82, 158)
    yield 'palace', 'roofs', rooftops(1), (135, 99, 256)
    yield 'harbor', 'ship', rooftops(19), (0, 0, 360)
    yield 'harbor', 'pier', rooftops(16), (198, 29, 312)
    yield 'harbor', 'market', rooftops(15), (0, 16, 344)
    yield from action_pictures()


def badge_pictures():
    """Local alternatives for ordinary play before the story clock starts."""
    resources = GameResources.load()
    kid = resources.kid
    palette = kid_palette_for_level(kid, resources.level(1).kind)
    meter = HealthArtwork(kid, palette, resources.first_shape_id)
    yield 'life', meter.icons[300], 54, '#efe1bc'

    # The Prince's casting flame uses palette entries 224–239 for indices 1–16.
    colors = decode_ctbl(kid['CTBL'][FLAME_PALETTE]['data'])
    flame = decode_shap(kid['SHAP'][4094]['data'], {i - 223: rgba for i, rgba in colors.items()})
    yield 'flame', flame, 13, '#141339'

    play = Image.new('RGBA', (20, 22))
    draw = ImageDraw.Draw(play)
    draw.polygon(((2, 0), (19, 10), (19, 11), (2, 21)), fill='#ffb840')
    draw.polygon(((2, 0), (19, 10), (2, 10)), fill='#fff6bd')
    draw.line(((2, 1), (2, 20)), fill='#ffed9a', width=2)
    yield 'play', play, 30, '#093e38'


def build_status_icons(directory=OUTPUT_DIR / 'discord-art' / 'status'):
    """Keep the portal upload separate from the unused badge studies."""
    directory.mkdir(parents=True, exist_ok=True)
    for key in STATUS_ICONS:
        filename = f'{key}.png'
        yield copyfile(CODE_DIR / 'docs' / 'discord' / filename, directory / filename)


def build_badges(directory=OUTPUT_DIR / 'discord-art' / 'badges'):
    directory.mkdir(parents=True, exist_ok=True)
    for name, sprite, scale, background in badge_pictures():
        # Match the 32-pixel gold rim of the other status badges.
        base = Image.new('RGB', (32, 32), background)
        draw = ImageDraw.Draw(base)
        draw.ellipse((0, 0, 31, 31), fill='#fed584')
        draw.ellipse((1, 1, 30, 30), fill=background)
        image = base.resize((1024, 1024), Image.Resampling.NEAREST)
        symbol = sprite.resize((sprite.width * scale, sprite.height * scale), Image.Resampling.NEAREST)
        image.paste(symbol, ((image.width - symbol.width) // 2, (image.height - symbol.height) // 2), symbol)
        path = directory / f'{name}.png'
        image.save(path, optimize=True)
        yield path


def export_square(frame, crop, path):
    x, y, side = crop
    path.parent.mkdir(parents=True, exist_ok=True)
    region = frame.crop((x, y, x + side, y + side)).convert('RGB')
    region.resize((1024, 1024), Image.Resampling.NEAREST).save(path, optimize=True)
    return path


def build_story_pictures(directory=OUTPUT_DIR / 'discord-art'):
    """Render the additional Discord cards without touching the 16:9 gallery."""
    from pop2.cutscene_covers import COVER_SHOTS, chapter_player
    from pop2.cutscenes import CHAPTERS
    from pop2.intro import IntroAssets, IntroPlayer

    folder = directory / 'story'
    for chapter in CHAPTERS:
        key = chapter.key
        if key in ('horse', 'tree1'):
            continue
        player = chapter_player(chapter, IntroAssets(program_name=chapter.program))
        # The second title fits in a square without clipping the lettering.
        player.advance(12 if key == 'opening_titles' else COVER_SHOTS[key][0])
        frame = player.frame()
        crop = CHAPTER_CROPS[key]
        if key == 'voyage':
            # The painting ends at x=448. Reflect only the background strip
            # at its edge to clear the badge without cropping the rigging.
            left, top, side = crop
            extra = left + side - 448
            strip = frame.crop((448 - extra, top, 448, top + side))
            frame.paste(strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (448, top))
        yield export_square(frame, crop, folder / f'{CHAPTER_ART[key]}.png')

    for variant, name in TREE_ART.items():
        player = IntroPlayer(IntroAssets(program_name=f'tree-{variant}.json'))
        player.advance(2.5)
        yield export_square(player.frame(), (141, 62, 230), folder / f'{name}.png')


def build_pictures(directory=OUTPUT_DIR / 'discord-art'):
    for location, name, frame, crop in level_one_pictures():
        path = directory / location / f'{name}.png'
        yield export_square(frame, crop, path)
        if LEVEL_ONE_SELECTION[location] == name:
            selected = directory / 'selected' / f'{location}.png'
            selected.parent.mkdir(parents=True, exist_ok=True)
            yield copyfile(path, selected)


def replay_pictures(directory, level, route, shots, *, tail=(), **options):
    """Render a few specific viewport frames without changing the player's settings."""
    from tools.replay_early_campaign import read_tape, record

    path = CODE_DIR / 'docs/research/early-campaign-tapes' / f'level{level}-{route}.rle'
    tape = read_tape(path, max(shots) + 1 - len(tail))
    tape.extend(tail)
    # A capture starting at zero also saves the image before the first input (-1).
    capture = [(max(step, 0), max(step, 0)) for step in shots]
    # pop2.paths is imported before record() can redirect user data.
    pictures = []
    with TemporaryDirectory() as folder, patch('pop2.preferences.PREFERENCES_PATH', Path(folder) / 'prefs.json'):
        source = Path(folder)
        report = record(source, [tape], capture=capture, start_level=level, **options)
        for step, (key, expected, crop) in shots.items():
            state = report['start'] if step < 0 else report['frames'][step]
            if state['level'] != level or (state['room'], state['x'], state['pose']) != expected:
                raise RuntimeError(f'Level {level} replay no longer matches {key} at update {step}')
            if key == CHAPTER_ART['horse'] and state['story_position'] != 322:
                raise RuntimeError('The selected horse shot has moved in the ride to the temple')
            if key == 'entrance':
                desert = state['desert']
                if (desert['symbol'], desert['marked'], desert['gate']) != (2, 2, 0):
                    raise RuntimeError('The selected beach door or its symbol has changed')
            with Image.open(source / f'w{step:04d}.png') as frame:
                pictures.append(export_square(frame, crop, directory / 'selected' / f'{key}.png'))
    return pictures


def build_beach_pictures(directory=OUTPUT_DIR / 'discord-art'):
    # Update: asset key, (one-based room, X, pose), (left, top, side) including the viewport border.
    return replay_pictures(directory, 2, 'windows', {
        -1: ('beach', (2, 277, 256), (135, 83, 247)),
        162: ('entrance', (1, 138, 15), (1, 7, 277)),
    }, desert_seed=26)


def build_cavern_pictures(directory=OUTPUT_DIR / 'discord-art'):
    # These are independent level starts. Stop as soon as the chosen frame is drawn.
    for level, route, seed, step, expected, crop in (
        (3, 'windows-responsive', 1887409215, 359, (15, 192, 42), (84, 204, 161)),
        (4, 'windows', 831266149, 973, (28, 323, 36), (301, 185, 180)),
        (5, 'windows-responsive', 1, 2331, (10, 259, 161), (184, 91, 197)),
    ):
        # The combat seed does not control torch flicker or the bridge planks.
        # Reproduce the selected phases with private random streams for this replay.
        with patch('pop2.cavern_state.random', Random(4)), patch('pop2.bridge.random', Random(745)):
            pictures = replay_pictures(directory, level, route, {
                step: (CAVERN_ART[level], expected, crop),
            }, seed=seed)
        yield from pictures


def build_ruins_pictures(directory=OUTPUT_DIR / 'discord-art'):
    # Keep the recorded input timing and guard scheduling for the encounter on the roof.
    for level, route, seed, step, expected, crop in (
        (6, 'windows-scheduled', 1, 1518, (12, 70, 95), (2, 134, 212)),
        (7, 'windows-scheduled', 1, 1285, (28, 440, 171), (318, 69, 193)),
        (8, 'windows-responsive', 1180522138, 4520, (9, 309, 229), (232, 214, 151)),
    ):
        yield from replay_pictures(directory, level, route, {
            step: (RUINS_ART[level], expected, crop),
        }, seed=seed, scheduled_guards=True, clock_after_keys=True)


def build_level_nine_pictures(directory=OUTPUT_DIR / 'discord-art'):
    options = dict(seed=1, scheduled_guards=True, clock_after_keys=True)
    # The upper route jumps straight into the movie. During it the player
    # state still describes the last jump, so check the movie position too.
    yield from replay_pictures(directory, 9, 'windows-responsive', {
        1665: (RUINS_ART[9], (8, 312, 24), (243, 0, 175)),
        1764: (CHAPTER_ART['horse'], (8, -41, 41), (211, 10, 205)),
    }, **options)
    # Take the lower route after update 788. Run left, jump at 888,
    # then release Up while continuing left over the fallen stone.
    left, up = 1, 4
    desert = [left] * 99 + [left | up] * 5 + [left] * 3
    yield from replay_pictures(directory, 9, 'windows-responsive', {
        895: ('desert_dunes', (11, 170, 41), (118, 144, 220)),
    }, tail=desert, **options)


def temple_gaze_layers(level, room_id, x, row, *, facing_right):
    """Stage an upward glance for the artwork only, using Kid pose 298 from SEQS 197."""
    from pop2.caverns import cavern_room

    resources = GameResources.load()
    pose = 298
    record = resources.frames[pose]
    palette = kid_palette_for_level(resources.kid, resources.level(level).kind)
    shape = shape_id_for_action(resources.frames, resources.first_shape_id, pose)
    body = decode_shap(resources.kid['SHAP'][shape]['data'], palette)
    left = x - record.offset_x
    if facing_right:
        left = x + record.offset_x - body.width
        body = body.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    top = character_sprite_top(floor_y(row) + record.offset_y, body.height)
    room = cavern_room(room_id, level_number=level)
    drawing = Image.alpha_composite(room.background, room.foreground)
    return drawing, body, (left, top)


def temple_inscription():
    """Recreate the level 13 Photoshop crop from the local Macintosh import."""
    from pop2.caverns import room_assets

    room, prince, (left, top) = temple_gaze_layers(13, 1, 385, 1, facing_right=False)
    _, temple, palette, _ = room_assets(13, 1)
    frieze = decode_shap(temple['SHAP'][3502]['data'], palette).convert('RGB')

    # The 510-square layout has the room at Y 145 and a 44-row frieze above it.
    # Sample the 617-square crop at (207, 204) in the 1024-square working image.
    # Clamp at each layer's edge, as in the original layered resize.
    source = (2 * np.arange(1024) + 1) * 510 // (2 * 1024)
    side, room_y = 617, 145
    x, y = source[207:207 + side], source[204:204 + side]
    pixels = np.asarray(room.convert('RGB'))[np.maximum(y - room_y, 0)[:, None], x]
    frieze_y = np.minimum(y[:88] - (room_y - 44), 43)
    pixels[:88] = np.asarray(frieze)[frieze_y[:, None], (x + 1) % frieze.width]
    drawing = Image.fromarray(pixels)

    # Move only the Prince, in pixels of the approved crop before final export.
    x0, y0, width, height = 561, 388, 51, 155
    px = (x[x0:x0 + width] - left).clip(0, prince.width - 1)
    py = (y[y0:y0 + height] - room_y - top).clip(0, prince.height - 1)
    body = Image.fromarray(np.asarray(prince)[py[:, None], px])
    drawing.paste(body, (x0 - 170, y0), body)
    return drawing


def build_temple_pictures(directory=OUTPUT_DIR / 'discord-art'):
    """Stage both upward glances and replay the two Temple encounters."""
    from tools.replay_temple_human import record

    # Room art excludes the one-pixel left border of the replay viewport.
    statue, body, position = temple_gaze_layers(10, 11, 209, 2, facing_right=True)
    statue.paste(body, position, body)
    yield export_square(statue, (113, 122, 235), directory / 'selected' / f'{TEMPLE_ART[10]}.png')

    for level, step, expected, crop in (
        (11, 1684, (23, 328, 155), (110, 57, 270)),
        (12, 2397, (7, 318, 162), (256, 2, 142)),
    ):
        key = TEMPLE_ART[level]
        # Fix the candle flicker behind the two guards independently of combat.
        with TemporaryDirectory() as folder, patch('pop2.cavern_state.random', Random(91)), \
                patch('pop2.preferences.PREFERENCES_PATH', Path(folder) / 'prefs.json'):
            source = Path(folder)
            report = record(level, source, capture=(step, step))
            frames = report['frames']
            if len(frames) <= step or tuple(frames[step][field] for field in ('room', 'x', 'pose')) != expected:
                raise RuntimeError(f'Level {level} replay no longer matches {key} at update {step}')
            with Image.open(source / f'w{step:04d}.png') as frame:
                picture = export_square(frame, crop, directory / 'selected' / f'{key}.png')
        yield picture

    inscription = temple_inscription()
    yield export_square(inscription, (0, 0, inscription.width), directory / 'selected' / f'{TEMPLE_ART[13]}.png')


def tower_pose(harness, room_id):
    """Prepare a Tower still in a hidden scene. Room IDs are zero-based."""
    from pop2.enemy_profiles import QuickDrawRandom
    from pop2.final_scenery import SPIDER_ROOM
    from tools import replay_final_palace_visual as palace
    from tools.replay_early_campaign import read_tape
    from tools.replay_flame_campaign import replay_roof_keys

    scene = harness.scene
    if room_id == SPIDER_ROOM:
        # Idle after the recovery detour. The fangs move independently of the Prince.
        scene.jump_to_room(room_id, row=2, x=160, facing=1, redraw=False)
        scene.game.caverns.final_scenery_drawn[room_id, 23] = 0x01E5
        return
    if room_id == 7:
        # Palace replay frame 51, just after separation. Frame -1 precedes input.
        with patch.object(palace, 'TAPE', palace.TAPE[:52]):
            palace.replay_scene(harness, None, None)
        return

    # Same roof entry state as tools.replay_flame_campaign.roof.
    scene.combat.player.life = scene.combat.player.max_life = 12
    scene.combat.rng = QuickDrawRandom(1300601360)
    scene.combat.world_frame = 176
    scene.sequence_state.sequence_mode = 0
    route = CODE_DIR / 'docs/research/flame-roof-shared.rle'
    tape = read_tape(route, {0: 31, 4: 120, 5: 1199}[room_id])
    if room_id == 4:
        # Run continuously towards the queen instead of stopping on the board.
        tape.extend([2] * 8)
    replay_roof_keys(harness, tape)


def build_tower_pictures(directory=OUTPUT_DIR / 'discord-art'):
    """Render the five selected views without changing live gameplay or preferences."""
    from tools.audit_temple_routes import Harness

    # Room ID, (X, pose, actor type), square within the viewport.
    for room_id, expected, crop in (
        (0, (302, 49, 0), (123, 48, 270)),
        (2, (160, 15, 0), (88, 157, 208)),
        (4, (196, 8, 0), (78, 0, 322)),
        (5, (214, 15, 0), (140, 0, 144)),
        (7, (367, 52, 1), (215, 0, 261)),
    ):
        key = TOWER_ART[room_id]
        with TemporaryDirectory() as folder, patch.dict('os.environ', POP2_USER_DATA=folder, POP2_NO_GAMEPAD='1'), \
                patch('pop2.preferences.PREFERENCES_PATH', Path(folder) / 'prefs.json'), \
                patch('pop2.cavern_state.random', Random(1)), patch('pop2.potions.random', Random(1)), \
                closing(Harness(14, peaceful=False, draw=True)) as harness:
            scene = harness.scene
            scene.present_viewport = lambda: None
            with patch.object(scene, 'render', lambda: None):
                tower_pose(harness, room_id)
            state = scene.sequence_state
            if scene.room_id != room_id or (state.target_x, state.action, state.actor_type) != expected:
                raise RuntimeError(f'Level 14 replay no longer matches {key} in room {room_id + 1}')
            scene.render()
            picture = export_square(scene.screenshot_viewport, crop, directory / 'selected' / f'{key}.png')
        yield picture


if __name__ == '__main__':
    for picture in build_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_beach_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_cavern_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_ruins_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_level_nine_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_temple_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_tower_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_story_pictures():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_status_icons():
        print(picture.relative_to(OUTPUT_DIR))
    for picture in build_badges():
        print(picture.relative_to(OUTPUT_DIR))
