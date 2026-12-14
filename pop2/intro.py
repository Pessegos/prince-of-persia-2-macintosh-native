"""Native playback of the Macintosh opening scene program."""

from itertools import groupby
import json
import logging
import math
from pathlib import Path
import random
import struct
import time

import numpy as np
from PIL import Image, ImageOps

from pop2.audio import DOS_SPEAKER_MUSIC, scene_sound_key
from pop2.game_ui import MacintoshFont
from pop2.horse_desert import (
    DESERT_SHOTS, GALLOP_DUNE, GALLOP_FRAME_TICKS, GALLOP_GROUND, HORSE_GALLOP_BACKDROP, HORSE_GORGE_BACKDROP,
    HORSE_STATUE_BACKDROP, gallop_scroll, reading_horse_desert,
)
from pop2.mac_resources import parse_resource_fork
from pop2.paths import ASSET_DIR
from pop2.scene_music import matching_position
from pop2.ruins_ambience import HORSE_AMBIENCE_TICKS_PER_SECOND
from pop2.stepwise import completed


SIZE = (512, 384)
CARPET_CLIFF_SHAPE, CARPET_CLIFF_PALETTE = 404650, 403502
# Backdrop shape to sky palette for the horse, dunes, gorge and temple exterior.
TEMPLE_EXTERIOR = 625371
HORSE_SKY_PALETTES = {HORSE_STATUE_BACKDROP: 403500, HORSE_GALLOP_BACKDROP: 625379, HORSE_GORGE_BACKDROP: 403500,
                     TEMPLE_EXTERIOR: TEMPLE_EXTERIOR}
TEMPLE_EXTERIOR_SKY = frozenset({206, 216})
# Classic Macintosh VBL clock, also used by Mini vMac's host timer.
MAC_TICKS_PER_SECOND = 60.14742
FINAL_SPELL_TIMING = 2
STORY_RECT = (62, 64, 292, 448)
OPERATIONS = {
    "shape": 4, "fill": 2, "copy": 1, "clip": 1, "dissolve": 1,
    "text": 5, "sound": 2, "wait_sound": 2, "wait_current": 1,
    "timer": 2, "wait_timer": 1, "wait": 1, "cue": 1, "palette": 3,
    "brightness": 2, "fade": 3, "fade_both": 1, "flash": 5, "stop": 1,
    "title": 0, "fade_in_both": 1, "palette_at": 2, "save_background": 0, "restore": 1,
    # The vision at the throne (NIS 6).
    "rgb": 4, "set_palette": 2, "remap": 2, "combine": 0, "fade_out_all": 1,
    "save_rect": 2, "restore_rect": 1, "ensure_sound": 2, "dissolve_area": 1, "text_panel": 1,
    # Jaffar's spell (NIS 5): one sound once another has ended.
    "sound_after": 4,
    "fade_in_all": 1,
    "blit": 2,
    # NISTemple's last shot: DrawRoomFromNIS 2:03d4(level, room).
    "game_room": 2,
    # NIS 11: HappyFunc 15:411a's frames and the end of its animation.
    "happy_frame": 1, "happy_end": 0,
}


def voyage_operations(operations):
    # NIS 9 calls SetSoundId(26005, 1) at both 15:1096 and 15:10f0.
    # The second request has no Sound Manager start in System 7.
    return [item for item in operations
            if not (item.get('pc') == 0x10f0 and item['op'] == 'sound' and item['args'] == [26005, 1])]


def read_program(path):
    path = Path(path)
    data = json.loads(path.read_text(encoding="ascii"))
    if data.get("schema") != 1 or not isinstance(data.get("audio"), dict):
        raise ValueError("Intro data needs to be imported again")
    if data.get("kind") == "final_spell" and data.get("timing") != FINAL_SPELL_TIMING:
        raise ValueError("The Final Battle timing needs to be imported again")
    programs = [data.get("operations"), *(data.get("variants") or {}).values()]
    for operations in programs:
        if not isinstance(operations, list) or not operations:
            raise ValueError("Intro scene program is empty")
        for item in operations:
            if (not isinstance(item, dict) or item.get("op") not in OPERATIONS
                    or not isinstance(item.get("args"), list)
                    or len(item["args"]) != OPERATIONS[item["op"]]):
                raise ValueError("Invalid intro scene instruction")
    for items in (data.get("happy_frames") or {}).values():
        if not isinstance(items, list) or any(
                not isinstance(item, dict) or item.get("op") not in OPERATIONS
                or item["op"] in ("happy_frame", "happy_end")
                or len(item.get("args", ())) != OPERATIONS[item["op"]] for item in items):
            raise ValueError("Invalid intro scene instruction")
    if path.name == 'ending.json':
        data['operations'] = voyage_operations(data['operations'])
    operations = data['operations']
    if (any(item.get('pc') == 0x0758 and item['op'] == 'palette'
            and item['args'] == [26028, 114, 0x40001] for item in operations)
            and not any(item.get('pc') == 0x0642 for item in operations)):
        # Older tree-9 imports omitted SetSHAPColors(CTBL26028) 15:0642.
        # Its red/gold title colours must already be visible over the tree,
        # independently of the tree palette that fades out at 15:0758.
        for index, item in enumerate(operations):
            if item.get('pc') == 0x062c and item['op'] == 'palette':
                operations.insert(index + 1, {
                    'op': 'palette', 'args': [26028, 64, 0], 'pc': 0x0642})
                break
    if data.get('kind') == 'temple':
        # Imports before the horse-scene repair appended a synthetic wait
        # after ANI 25012. Native 16:14c4 ends on isRunning == 0; the cue
        # checked by TransFunc5 is an early exit, not a required wait.
        data['operations'] = [item for item in data['operations']
                              if not (item['op'] == 'cue' and item['args'] == [97]
                                      and item.get('pc') == 0x615e)]
        # Start ToTempl2 335ms before takeoff (ANI25013 frame34 / Horse333):
        # the user's initial85ms alignment plus another15 frames at60fps.
        # Native TransFunc6 starts this same song25006 on frame2.
        takeoff = next((item for item in data['operations'] if item['op'] == 'shape'
                        and item.get('pc') == 0x6234 and item['args'][0] == 725333), None)
        if takeoff is not None:
            data['operations'] = [item for item in data['operations']
                                  if not (item['op'] == 'sound' and item['args'] == [25006, 0]
                                          and item.get('pc') == 0x6592)]
            index = data['operations'].index(takeoff)
            lead_ticks = (.085 + 15 / 60) * MAC_TICKS_PER_SECOND
            for wait_index in range(index - 1, -1, -1):
                wait = data['operations'][wait_index]
                if wait['op'] != 'wait':
                    continue
                if wait.get('pc') != takeoff.get('pc'):
                    raise ValueError('Horse music lead extends before its animation')
                if wait['args'][0] >= lead_ticks:
                    break
                lead_ticks -= wait['args'][0]
            else:
                raise ValueError('Horse animation has no interval for its music lead')
            # Preserve the full wait and all picture timestamps. Only the
            # sound starts partway through an earlier displayed frame.
            data['operations'][wait_index:wait_index + 1] = [
                {**wait, 'args': [wait['args'][0] - lead_ticks]},
                {'op': 'sound', 'args': [25006, 0], 'pc': 0x6592},
                {**wait, 'args': [lead_ticks]}]
        entry = [index for index, item in enumerate(data['operations'])
                 if item.get('pc') == 0x6318]
        if entry:
            # ANI25014's distant rider must go behind the right jamb.
            # The marked reference places its inner edge at picture x362.
            first, last = entry[0], entry[-1]
            data['operations'] = [
                *data['operations'][:first],
                {'op': 'clip', 'args': [[0, 0, 365, 362]], 'pc': 0x6318},
                *data['operations'][first:last + 1],
                {'op': 'clip', 'args': [[0, 0, 365, 510]], 'pc': 0x632e},
                *data['operations'][last + 1:]]
        room = next((index for index, item in enumerate(data['operations'])
                     if item['op'] == 'game_room' and item['args'] == [10, 22]), None)
        if room is not None and not any(item['op'] == 'fade_in_all' for item in data['operations']):
            first_wait = next(index for index in range(room + 1, len(data['operations']))
                              if data['operations'][index]['op'] == 'wait')
            # User-approved reveal: draw the room and first rider pose under
            # black, then use the exterior's 25-tick fade while they animate.
            data['operations'].insert(first_wait, {
                'op': 'fade_in_all', 'args': [0x40001], 'pc': 0x63cc})
    elif data.get('kind') == 'tower':
        # After the dismount, use the level-14 entry's mirrored Kid SHAP
        # 25016 (action 15) at the gameplay anchor. The old pose's copy and
        # restore rectangles already enclose it.
        operations = [{**item, 'args': [925016, 277, 148, 16 | 256]}
                      if (item['op'] == 'shape' and item.get('pc') == 0x7522
                          and item['args'][0] == 725314) else item for item in operations]
        data['operations'] = clip_tower_flight(align_tower_statue_flash(operations))
    elif data.get('kind') == 'happy':
        operations = clip_happy_epilogue(happy_redraw_callbacks(operations))
        # PlayTheAnimation 16:1174-117c caps ANI 31001 at line 365.
        # The static bedroom backdrop and the later epilogue fill the window.
        bedroom = [index for index, item in enumerate(operations) if item.get('pc') == 0x4570]
        if bedroom:
            first, last = bedroom[0], bedroom[-1] + 1
            data['operations'] = [
                *operations[:first],
                {'op': 'clip', 'args': [[0, 0, 365, 512]], 'pc': 0x4570},
                *operations[first:last],
                {'op': 'clip', 'args': [[0, 0, SIZE[1], SIZE[0]]], 'pc': 0x4574},
                *operations[last:]]
        else:
            data['operations'] = operations
    return data


def happy_redraw_callbacks(operations):
    # PlayTheAnimation 16:1366-136a skips the callback when SCRP didn't
    # redraw. Older ANI 30004 imports count an idle step before redraw 2.
    if not any(item['op'] == 'happy_frame' and item['args'] == [285] for item in operations):
        return operations
    corrected = []
    for item in operations:
        if item['op'] == 'happy_frame':
            frame = item['args'][0]
            if frame == 2:
                continue
            if frame > 2:
                item = {**item, 'args': [frame - 1]}
        corrected.append(item)
    return corrected



def clip_happy_epilogue(operations):
    # PlayTheAnimation 16:118c-11b6 installs the ANI 30004 clip for its
    # layers and the background restore. HappyFunc 15:42da-4354 can
    # draw outside it. Keep those pixels available to the display copies.
    epilogue_pc = 0x40ae
    top, left, bottom, right = 106, 0, 248, 510
    clipped = []
    def is_layer(item):
        return item.get('pc') == epilogue_pc and item['op'] == 'shape'

    for layers, items in groupby(operations, key=is_layer):
        if layers:
            clipped.append({'op': 'clip', 'args': [[top, left, bottom, right]], 'pc': epilogue_pc})
            clipped.extend(items)
            clipped.append({'op': 'clip', 'args': [[0, 0, SIZE[1], SIZE[0]]], 'pc': epilogue_pc})
            continue
        for item in items:
            if item.get('pc') == epilogue_pc and item['op'] == 'restore':
                y1, x1, y2, x2 = item['args'][0]
                rect = [max(top, y1), max(left, x1), min(bottom, y2), min(right, x2)]
                if rect[0] >= rect[2] or rect[1] >= rect[3]:
                    continue
                item = {**item, 'args': [rect]}
            clipped.append(item)
    return clipped


def clip_tower_flight(operations):
    # PlayTheAnimation 16:118c-11b6 intersects the ANI bounds with the
    # game rect and installs that clip before drawing the layers.
    sky_pc = 0x73f6
    sky_erase = [81, 0, 246, 509]
    sky_bounds = [81, 0, 246, 510]
    # Let the middle shot animate through the last visible column. The
    # erase and its copy must cover that column too, including empty frames.
    operations = [
        {**item, 'args': [*item['args'][:-1], sky_bounds]}
        if (item.get('pc') == sky_pc and item['op'] in ('fill', 'copy')
            and item['args'][-1] == sky_erase) else item
        for item in operations
    ]
    for pc, bounds in ((0x7302, [36, 26, 225, 510]), (sky_pc, sky_bounds)):
        indices = [index for index, item in enumerate(operations) if item.get('pc') == pc]
        if indices:
            first, last = indices[0], indices[-1] + 1
            operations = [*operations[:first],
                          {'op': 'clip', 'args': [bounds], 'pc': pc},
                          *operations[first:last],
                          {'op': 'clip', 'args': [[0, 0, SIZE[1], SIZE[0]]], 'pc': pc},
                          *operations[last:]]
    return operations


def align_tower_statue_flash(operations):
    # The flattened callbacks can load and restore the white palette while
    # the animated horse still uses inks 32–46. Present the existing flash
    # on the statue's inks instead, without changing animation or sound waits.
    flash = {item.get('pc'): (index, item) for index, item in enumerate(operations)
             if item['op'] == 'palette' and item.get('pc') in (0x761a, 0x7638)}
    statue = next((index for index, item in enumerate(operations)
                   if item['op'] == 'shape' and item['args'][0] == 825360), None)
    if len(flash) != 2 or statue is None or max(index for index, _ in flash.values()) >= statue:
        return operations
    waits = [index for index in range(statue + 1, len(operations))
             if operations[index]['op'] == 'wait' and operations[index].get('pc') == 0x7522]
    if len(waits) < 3:
        return operations
    white, gold = flash[0x761a], flash[0x7638]
    before_wait = {waits[1]: white[1], waits[2]: gold[1]}
    result = []
    for index, item in enumerate(operations):
        if index in before_wait:
            result.append(before_wait[index])
        if index not in (white[0], gold[0]):
            result.append(item)
    return result


def indexed_shape(data, allow_trailing=False):
    flags, stride, width, height = struct.unpack_from(">HhhH", data)
    if not 0 < width <= 2048 or not 0 < height <= 2048:
        raise ValueError("Invalid intro SHAP dimensions")
    compression = flags >> 8 & 15
    body = data[12:]
    if compression == 1:
        cursor, pixels = 0, bytearray()
        for _ in range(height):
            size = struct.unpack_from(">H", body, cursor)[0]
            cursor += 2
            end, row = cursor + size, bytearray()
            while cursor < end:
                token = body[cursor]
                cursor += 1
                count = (token & 127) + 1
                if token & 128:
                    row.extend([body[cursor]] * count)
                    cursor += 1
                else:
                    row.extend(body[cursor:cursor + count])
                    cursor += count
            if cursor != end or len(row) != width:
                raise ValueError("Invalid intro SHAP row")
            pixels.extend(row)
        if not allow_trailing and len(body) - cursor not in (0, 2):
            raise ValueError("Trailing intro SHAP data")
    elif compression == 0 and stride >= width and len(body) == stride * height:
        pixels = b"".join(body[y * stride:y * stride + width] for y in range(height))
    else:
        raise ValueError("Unsupported intro SHAP encoding")
    return Image.frombytes("L", (width, height), bytes(pixels))


def palette_colors(data):
    count = struct.unpack_from(">H", data)[0]
    if len(data) != 2 + count * 4:
        raise ValueError("Invalid intro CTBL")
    return {data[i + 3]: tuple(data[i:i + 3]) for i in range(2, len(data), 4)}


def text_strings(data):
    count = data[0]
    strings = data[1:].split(b"\0")
    if len(strings) <= count:
        raise ValueError("Truncated intro TEXT")
    return [value.decode("mac_roman") for value in strings[:count]]


def fade_ticks(flags):
    # FadeInColors/FadeOutColors 17:0ab6/0d0e: percent step and tick delay.
    step = ((flags >> 16) & 7) if flags > 65535 else 9
    return (100 // max(1, step)) * (flags & 31)


def dissolve_words(pattern=None):
    """DrawDisolveData 15:31ba copies the two words of each shuffled long."""
    top, left, bottom, right = pattern["rect"] if pattern else STORY_RECT
    if not (0 <= left < right <= SIZE[0] and 0 <= top < bottom <= SIZE[1]
            and (right - left) % 4 == 0):
        raise ValueError("Invalid intro dissolve rectangle")
    columns = (right - left) // 4
    count = columns * (bottom - top)
    if pattern:
        order = pattern["order"]
        if (len(order) != count or any(type(value) is not int for value in order)
                or set(order) != set(range(count))):
            raise ValueError("Invalid intro dissolve order")
    else:
        order = list(range(count))
        random.Random(0).shuffle(order)
    groups = np.asarray(order, dtype=np.intp)
    starts = (top + groups // columns) * SIZE[0] + left + (groups % columns) * 4
    # D7 advances for every group: the first pass alternates word offsets
    # 0, 2, 0, 2; the second copies their complements in the same order.
    offsets = np.arange(count, dtype=np.intp) % 2 * 2
    words = np.concatenate((starts + offsets, starts + 2 - offsets))
    return np.column_stack((words, words + 1))


# NIS.rsrc's shapes (NISTree.rsrc's over them), decoded once by their data for all the
# story programs: each program decoded them all again (about 0.1 s). Nothing draws into
# these pictures; a program's own shapes (resource_files) are decoded apart.
STORY_SHAPES = {}


def story_shape(data):
    shape = STORY_SHAPES.get(data)
    if shape is None:
        shape = STORY_SHAPES[data] = indexed_shape(data)
    return shape


# Shapes decoded in one step of reading_intro_assets: about this many milliseconds.
SHAPES_STEP_S = 0.012


def reading_intro_assets(program_name, directory=ASSET_DIR):
    """IntroAssets, read a part at a time: a generator that yields between the parts
    and returns them (as IntroAssets builds them at once)."""
    assets = IntroAssets.__new__(IntroAssets)
    yield from assets.reading(directory, program_name)
    return assets


class IntroAssets:
    def __init__(self, directory=ASSET_DIR, program_name="intro.json"):
        completed(self.reading(directory, program_name))

    def reading(self, directory, program_name):
        """The assets read in parts, as reading_intro_assets has them."""
        directory = Path(directory)
        self.program = read_program(directory / program_name)
        resources = parse_resource_fork((directory / "NIS.rsrc").read_bytes())
        tree = directory / "NISTree.rsrc"
        if tree.is_file():
            # Tree scenes overlay their SHAP/CTBL on NIS; TEXT 26000 stays there.
            for kind, items in parse_resource_fork(tree.read_bytes()).items():
                resources.setdefault(kind, {}).update(items)
        shared = dict(resources.get("SHAP", {}))
        # Scenes that open other resource files (the carpet scene) refer to
        # their SHAP/CTBL as id + offset.
        # The throne scene also draws a few of the game's own shapes: only the
        # drawn ones are decoded.
        drawn = None
        if self.program.get("kind") in ("throne", "temple", "tower", "final_spell", "happy"):
            programs = [*self.program.get("variants", {}).values(), self.program["operations"],
                        *self.program.get("happy_frames", {}).values()]
            drawn = {item["args"][0] for operations in programs
                     for item in operations if item["op"] == "shape"}
        for name, offset in self.program.get("resource_files", {}).items():
            for kind, items in parse_resource_fork((directory / name).read_bytes()).items():
                if kind in ("SHAP", "CTBL"):
                    resources.setdefault(kind, {}).update({
                        offset + key: value for key, value in items.items()
                        if kind == "CTBL" or drawn is None or offset + key in drawn})
        kid = parse_resource_fork((directory / "Kid.rsrc").read_bytes())
        self.kid_palettes = {key: palette_colors(value["data"]) for key, value in kid["CTBL"].items()}
        yield
        # Shapes of the game's own files may carry trailing bytes. The temple's are
        # about 0.2 s of decoding, so a few at a time.
        self.shapes = {}
        began = time.perf_counter()
        for key, value in resources["SHAP"].items():
            if time.perf_counter() - began > SHAPES_STEP_S:
                yield
                began = time.perf_counter()
            self.shapes[key] = (story_shape(value["data"]) if shared.get(key) is value and key < 100000
                                else indexed_shape(value["data"], allow_trailing=key >= 100000))
        kid_offset = self.program.get('resource_files', {}).get('Kid.rsrc')
        if kid_offset is not None:
            # Resident Kid shapes use local inks 1..16. SetKidPalette puts
            # these colours at 16..31 in the shared game/NIS palette.
            for key in kid['SHAP']:
                if kid_offset + key in self.shapes:
                    self.shapes[kid_offset + key] = self.shapes[kid_offset + key].point(
                        lambda ink: ink + 15 if ink else 0)
        self.palettes = {key: palette_colors(value["data"]) for key, value in resources["CTBL"].items()}
        self.strings = {key: text_strings(value["data"]) for key, value in resources["TEXT"].items()}
        prince = parse_resource_fork((directory / "Prince.rsrc").read_bytes())
        self.font = MacintoshFont(prince["NFNT"][24878]["data"])
        title = parse_resource_fork((directory / "Title.rsrc").read_bytes())
        self.title_shapes = {key: indexed_shape(value["data"]) for key, value in title["SHAP"].items()}
        self.title_palette = palette_colors(title["CTBL"][25001]["data"])
        self.title_script = title["SCRP"][25004]["data"]
        self.horse_stars = {}
        self.horse_meteor_frames = ()
        self.horse_desert = None
        if self.program.get("kind") == "temple":
            yield
            yield from self.reading_horse_ambience()

    def prepare_horse_ambience(self):
        completed(self.reading_horse_ambience())

    def reading_horse_ambience(self):
        from pop2.caverns import cavern_room, scenery_available
        from pop2.ruins_ambience import HORSE_ROOM, ruins_air

        if not scenery_available(9):
            return
        art = cavern_room(HORSE_ROOM, level_number=9, retouched=True)
        yield
        air = ruins_air(9, HORSE_ROOM, art)
        yield
        self.horse_stars = self.prepare_horse_stars(air.stars)
        self.horse_meteor_frames = self.prepare_horse_meteor()
        yield
        self.horse_desert = yield from reading_horse_desert(self.shapes, self.palettes, HORSE_SKY_PALETTES, air.dunes)

    def prepare_horse_stars(self, stars):
        """Keep the desert's stars behind the silhouettes in each exterior shot."""
        from pop2.ruins_ambience import (
            BRIGHT, GOLD_BRIGHT, HORSE_ROOM, MID, ROSE_BRIGHT, ROSE_MID, is_sky, nearest_colours, warm_some,
        )

        layers = {}
        for palette_id in set(HORSE_SKY_PALETTES.values()):
            palette = self.palettes[palette_id]
            if palette_id == TEMPLE_EXTERIOR:
                sky = TEMPLE_EXTERIOR_SKY
                backdrop = self.shapes[TEMPLE_EXTERIOR]
                visible = [(x, y, kind) for x, y, kind in stars if backdrop.getpixel((x, y)) in sky]
                # These existing scene inks fade with the shot's two palette tables.
                colours = {MID: 36, BRIGHT: 46, ROSE_MID: 66, ROSE_BRIGHT: 68, GOLD_BRIGHT: 22}
                warmed = warm_some(visible, random.Random(900 + HORSE_ROOM))
                points = [(x, y, colours[kind]) for x, y, kind in warmed]
            else:
                sky = {index for index, colour in palette.items() if is_sky(colour)}
                inks = nearest_colours(palette, {kind.steps[-1] for _, _, kind in stars})
                indices = {colour: index for index, colour in palette.items()}
                points = [(x, y, indices[inks[kind.steps[-1]][:3]]) for x, y, kind in stars]
            layers[palette_id] = sky, points
        return layers

    def prepare_horse_meteor(self):
        """Reuse the playable room's meteor with the statue shot's indexed sky inks."""
        from pop2.ruins_ambience import horse_shooting_star, nearest_colours, shooter_pixels

        meteor = horse_shooting_star()
        palette = self.palettes[HORSE_SKY_PALETTES[HORSE_STATUE_BACKDROP]]
        colours = nearest_colours(palette, (*meteor.kind.colours, meteor.kind.head))
        indices = {colour: index for index, colour in palette.items()}
        inks = {colour: indices[rgba[:3]] for colour, rgba in colours.items()}
        frames = []
        for age in range(meteor.kind.lasts):
            meteor.age = age
            frames.append(tuple((x, y, inks[colour]) for x, y, colour in shooter_pixels(meteor)))
        return tuple(frames)


class ScriptAnimation:
    """ANI/SCRP layer state, with timing in Macintosh vertical-blank ticks."""

    LENGTHS = {0: 2, 1: 2, 2: 4, 3: 4, 4: 4, 5: 6, 6: 8, 7: 6}

    def __init__(self, data, layers=24):
        if len(data) < 4 or struct.unpack_from(">I", data)[0] != len(data) - 4:
            raise ValueError("Invalid intro SCRP length")
        self.data, self.cursor, self.interval = data, 4, 3
        self.layers = [[0, 0, 0, 16] for _ in range(layers)]
        self.next_tick = 0
        self.cycle_start = 0
        self.done = False
        self.events = []

    def step(self):
        redraw = False
        while self.cursor < len(self.data):
            opcode, length = self.data[self.cursor:self.cursor + 2]
            if self.LENGTHS.get(opcode) != length or self.cursor + length > len(self.data):
                raise ValueError("Invalid intro SCRP instruction")
            args = struct.unpack_from(f">{(length - 2) // 2}h", self.data, self.cursor + 2)
            self.cursor += length
            if opcode == 0:
                self.done = True
                return redraw
            if opcode == 1:
                return redraw
            if opcode == 4:
                if args[0] <= 0:
                    raise ValueError("Invalid intro animation interval")
                self.interval = args[0]
            elif opcode in (2, 3):
                self.events.append((opcode, args[0]))
            elif opcode in (5, 6, 7):
                redraw = True
                if not 1 <= args[0] <= len(self.layers):
                    raise ValueError("Invalid intro animation layer")
                layer = self.layers[args[0] - 1]
                if opcode == 5:
                    layer[0] = args[1]
                elif opcode == 6:
                    layer[1:3] = args[1:3]
                else:
                    layer[3] = args[1]
        if not self.done:
            raise ValueError("Intro animation has no terminator")

    def advance(self, tick, repeat=False):
        while not self.done and self.next_tick <= tick + 1e-9:
            self.step()
            if self.done and repeat and self.next_tick > self.cycle_start:
                self.cycle_start = self.next_tick
                self.cursor = 4
                self.layers = [[0, 0, 0, 16] for _ in self.layers]
                self.events.clear()
                self.done = False
            elif not self.done:
                self.next_tick += self.interval


def game_song(cue, directory=ASSET_DIR, audio=None):
    """Duration and cue markers of a prepared game song (its MIDI file), or
    of the version `audio` plays instead (the DOS music)."""
    import mido

    metadata = getattr(audio, 'song_metadata', None)
    found = metadata(cue) if callable(metadata) else None
    if isinstance(found, dict):
        return found
    directory = Path(directory) / "audio"
    manifest = json.loads((directory / "manifest.json").read_text(encoding="ascii"))["cues"]
    elapsed, markers = 0.0, {}
    for event in mido.MidiFile(directory / f"cue-{cue}.mid"):
        elapsed += event.time
        if event.type == "cue_marker":
            markers[event.text.strip()] = elapsed
    return {"duration": manifest[str(cue)]["duration"], "markers": markers, "kind": 0}


# Drawing steps that may run while a cutscene fade changes the palette.
ANIMATION_OPS = frozenset(("shape", "copy", "restore", "wait", "fill", "clip"))


def animated_fade_outs(operations):
    """{wait index: (fade-out index, seconds into that wait)} for the QoL fades.

    A fade-out starts early by its own duration, over the drawing steps and
    fixed waits before it, so it ends where the Mac fade would begin.
    """
    starts = {}
    for index, item in enumerate(operations):
        if item["op"] == "fade_both":
            flags = item["args"][0]
        elif item["op"] == "fade" and not item["args"][1]:
            flags = item["args"][2]
        else:
            continue
        duration, remaining = fade_ticks(flags) / MAC_TICKS_PER_SECOND, 0.0
        for before in range(index - 1, -1, -1):
            step = operations[before]
            if step["op"] not in ANIMATION_OPS:
                break
            if step["op"] == "wait":
                remaining += step["args"][0] / MAC_TICKS_PER_SECOND
                if remaining >= duration - 1e-9:
                    starts[before] = index, remaining - duration
                    break
    return starts


def area_words(rect):
    """Pixel pairs of a dissolve rectangle in a fixed shuffled order. The
    Macintosh builds its own order for the area (15:3878); that exact
    pattern is not reproduced."""
    top, left, bottom, right = (max(0, rect[0]), max(0, rect[1]),
                                min(SIZE[1], rect[2]), min(SIZE[0], rect[3]))
    if top >= bottom or left >= right:
        return np.zeros((0, 2), dtype=np.intp)
    starts = np.array([y * SIZE[0] + x for y in range(top, bottom) for x in range(left, right, 2)],
                      dtype=np.intp)
    order = list(range(len(starts)))
    random.Random(0).shuffle(order)
    starts = starts[order]
    return np.column_stack((starts, np.minimum(starts + 1, starts // SIZE[0] * SIZE[0] + right - 1)))


# Dialogue shares the digitised channel with one-shot effects such as the spell.
SCENE_VOICES = frozenset((
    26001, 26002, 26004, 26005,               # Tree and the same call in the voyage
    *range(27001, 27027),                     # Opening
    28001, 28002, 28003, 28005,               # Voyage
    *range(29001, 29007), 29008, 29009, 29010, 29011,  # Discovery
    30001, 30002, *range(30004, 30009),       # Epilogue
    32001, 32002, 32003, 32004, 32006, 32008,  # Vision
))


class IntroPlayer:
    def __init__(self, assets, audio=None, music=None, variant=None, prince=None, status=None, *,
                 ambience=None, horse_meteor=False, timing_audio=None):
        """`music`: (cue, seconds played, game_song metadata) of a game song
        still playing when the scene starts; its cue markers pace the scene.
        `variant` picks one of the program's variants (the throne scene: the
        Prince's native facing) and `prince` his native X and Y, by which
        the operations tagged `follow` move."""
        self.assets, self.audio = assets, audio
        self.ambience = ambience
        self.carpet_cliff = False
        self.carpet_stars = None
        self.horse_backdrop = None
        self.horse_desert = getattr(assets, 'horse_desert', None) if ambience is not None else None
        self.horse_covered = None
        self.horse_crest_x = 0
        self.horse_gallop_at = None
        self.horse_meteor_frames = assets.horse_meteor_frames if horse_meteor else ()
        self.variant, self.prince = variant, prince
        program = assets.program
        self.operations = program["variants"][str(variant)] if variant is not None else program["operations"]
        self.follow = (0, 0)
        if prince is not None and "prince" in program:
            self.follow = (prince[0] - program["prince"][0], prince[1] - program["prince"][1])
        # The songs' lengths and cue points as `audio` plays them.
        if hasattr(audio, 'begin_scene_music'):
            audio.begin_scene_music(program['audio'])
        timing_audio = timing_audio or audio
        scene_metadata = getattr(timing_audio, 'scene_metadata', None)
        sounds = scene_metadata(program["audio"]) if callable(scene_metadata) else None
        self.sounds = sounds if isinstance(sounds, dict) else program["audio"]
        self.music_source = getattr(timing_audio, 'music_source', None)
        self.voice_silent = self.music_source == DOS_SPEAKER_MUSIC
        self.next_sounds = None
        self.music_wait = None
        self.pending_soundtrack = False
        self.program_kind = program.get("kind") or ("carpet" if "resource_files" in program else None)
        self.status = status.copy() if status is not None else None
        if self.status is None and self.program_kind in ('throne', 'temple'):
            self.status = Image.new('RGBA', (SIZE[0], SIZE[1] - 365), 'black')
        self.position = 0
        self.time = 0.0
        self.done = False
        self.wait_until = 0.0
        self.timers, self.playing = {}, {}
        self.sound_after_done = False
        self.carried_music = {}
        # Game code that runs inside a scene step (an operation's 'code'
        # tag, e.g. CODE 9's room-4 enter hook before its closing wait).
        self.code_hooks = getattr(self, 'code_hooks', {})
        if music is not None:
            cue, played, metadata = music
            self.sounds = {**self.sounds, str(cue): metadata}
            self.playing[0] = self.carried_music[0] = (cue, -played, metadata["duration"])
        self.palette = [(0, 0, 0)] * 256
        self.loaded = {}
        # NIS 2 occupies the 510x365 game picture. Its moving layers can
        # extend below it; those pixels must not enter the black HUD strip
        # or the unused right edge (SetGameRect 17:1ada: width 510).
        self.target = Image.new("L", SIZE, 255 if self.program_kind == 'temple' else 1)
        self.display = self.target.copy()
        self.clip = (0, 0, 510, 365) if self.program_kind == 'temple' else (0, 0, *SIZE)
        self.transition = None
        self.deferred_palette = None
        self.title_animation = None
        self.title_started_at = None
        self.revision = 0
        self.frame_cache = None
        # NIS 11 reaches 15:3dba without a dissolve table. DoDissolve takes
        # the full-picture copy at 15:2c06, then the dialogue starts at once.
        self.dissolve_words = (None if self.program_kind == 'happy'
                               else dissolve_words(assets.program.get("dissolve")))
        self.saved_rects = {}
        self.text_panel = None
        # NIS 11: steps of a HappyFunc frame run before the next program
        # step; HappyFunc's own state, and the third table (a5-0x244c)
        # that GetSetFadeCTAB 15:28a2 loads for BlendCtabs 15:33f4.
        self.inserted = []
        self.happy = {"offset": 0, "line": 0, "delay": 0, "ending": False}
        self.blend_palette = None
        # Keep drawing through the carpet and tower palette fades.
        self.animated_fades = self.program_kind in ("carpet", "tower")
        self.early_fades = animated_fade_outs(self.operations) if self.animated_fades else {}
        self.started_fades = set()
        self.advance(0)

    @staticmethod
    def box(rect):
        top, left, bottom, right = rect
        return left, top, right, bottom

    def changed(self):
        self.revision += 1
        self.frame_cache = None

    def sound(self, resource_id, kind):
        if kind == 0:
            if self.next_sounds is not None:
                self.sounds, self.next_sounds = self.next_sounds, None
            if self.audio is not None:
                self.music_source = getattr(self.audio, 'music_source', None)
        metadata = self.sound_metadata(resource_id, kind)
        self.playing[kind] = (resource_id, self.time, metadata["duration"])
        if self.audio:
            self.audio.play_intro(resource_id, kind)

    def sound_metadata(self, resource_id, kind):
        key = scene_sound_key(resource_id, kind)
        return self.sounds[key] if key in self.sounds else self.sounds[str(resource_id)]

    def sound_end(self, kind, resource_id=None):
        playing = self.playing.get(kind)
        if playing is None or (resource_id is not None and playing[0] != resource_id):
            return self.time
        return playing[1] + playing[2]

    def resume_scene_voice(self, now):
        voice = self.playing.get(1)
        if voice is None:
            return
        resource_id, began, duration = voice
        elapsed = now - began
        if resource_id in SCENE_VOICES and 0 <= elapsed < duration:
            self.audio.play_intro(resource_id, 1, offset=elapsed)

    def change_soundtrack(self, paused=False, lag=0.0):
        """Switch arrangements without moving the picture, timers or dialogue clock."""
        self.pending_soundtrack = paused
        self.next_sounds = None
        target = self.audio.music_source
        now = self.time + lag
        # Speech follows the scene even if the song switch is deferred. Visiting
        # PC Speaker while paused also cuts the voice until the film resumes.
        if target == DOS_SPEAKER_MUSIC:
            self.voice_silent = True
        elif self.voice_silent and not paused:
            self.voice_silent = False
            self.resume_scene_voice(now)
        if paused:
            return
        if target == self.music_source:
            return
        sounds = self.audio.scene_metadata(self.assets.program['audio'])
        playing = self.playing.get(0)
        # Until the mixer accepts the change, even an outstanding cue wait must
        # still follow the old arrangement. The next song always uses the new one.
        self.next_sounds = sounds
        if playing is None or now >= self.sound_end(0):
            return
        cue, start, _ = playing
        key = scene_sound_key(cue, 0)
        if key not in sounds:
            key = str(cue)
        if key not in sounds and 0 in self.carried_music:
            sounds[key] = game_song(cue, audio=self.audio)
        if key not in sounds:
            return
        new = sounds[key]
        offset = matching_position(self.sound_metadata(cue, 0), new, now - start, cue=cue)
        if offset is None:
            return
        try:
            if not self.audio.switch_scene_song(cue, offset):
                return
        except (OSError, RuntimeError):
            logging.getLogger(__name__).exception("Could not switch scene music %s to %s", cue, target)
            return
        self.music_source = target
        self.sounds, self.next_sounds = sounds, None
        start = now - offset
        self.playing[0] = (cue, start, new['duration'])
        if self.music_wait == 'end':
            self.wait_until = max(self.time, self.sound_end(0))
        elif self.music_wait is not None:
            self.wait_until = max(self.time, start + new['markers'][self.music_wait])
            if self.transition is not None and self.transition[0] == 'title':
                self.wait_until = min(self.wait_until, self.title_limit)
                self.transition = ('title', self.transition[1], self.wait_until - self.transition[1], None, None)

    def draw_shape(self, resource_id, x, y, flags):
        shape = self.assets.shapes[resource_id]
        if flags & 256:
            # FreeShpInfo 17:5fd0: the shape mirrored left to right.
            shape = ImageOps.mirror(shape)
        region = (max(x, self.clip[0]), max(y, self.clip[1]),
                  min(x + shape.width, self.clip[2]), min(y + shape.height, self.clip[3]))
        if region[0] >= region[2] or region[1] >= region[3]:
            return
        crop = shape.crop((region[0] - x, region[1] - y, region[2] - x, region[3] - y))
        mask = crop.point([0] + [255] * 255) if flags & 16 else None
        self.target.paste(crop, region[:2], mask)
        if self.program_kind == "carpet" and resource_id == CARPET_CLIFF_SHAPE:
            self.carpet_cliff = True
        elif self.program_kind == "temple" and resource_id in HORSE_SKY_PALETTES:
            if resource_id == HORSE_GALLOP_BACKDROP and self.horse_backdrop != resource_id:
                self.horse_gallop_at = self.time
            self.horse_backdrop = resource_id
            self.horse_covered = None
        elif self.horse_backdrop == HORSE_GALLOP_BACKDROP and self.horse_desert is not None:
            if resource_id == GALLOP_DUNE:
                self.horse_crest_x = x
            elif resource_id == GALLOP_GROUND:
                self.horse_covered = Image.new('L', SIZE)
            elif self.horse_covered is not None:
                # Gallop draws the rocks and rider after the plain. Keep their
                # exact silhouettes, including pixels whose inks match the ground.
                self.horse_covered.paste(255, region, mask)

    def text(self, resource_id, index, initial, dx, dy, dialog=False):
        colors = ((8, 255), (6, 3), (5, 14))
        panel = (0, 297, 512, 384)
        canvas = self.target
        if dialog:
            # HappyDialog 15:44b0 sets a5-0x27de: NISTextDraw 15:0214-026c
            # copies the picture under the panel and writes in entries
            # 253/254 there, then only to the screen (15:03ee-0400).
            canvas = self.target.copy()
            colors = ((8, 255), (6, 253), (5, 254))
        elif self.text_panel is not None:
            # 15:026e-028c (NIS 6): the saved rectangle is the panel and the
            # text uses entries 1 and 2.
            panel, image = self.saved_rects[self.text_panel]
            self.target.paste(image, panel[:2])
            colors = ((8, 255), (6, 1), (5, 2))
        elif 25002 in self.assets.shapes:
            self.target.paste(self.assets.shapes[25002], (0, 297))
        if index:
            # TextInRect (17:294e-29ba) skips leading spaces on each line.
            lines = [line.lstrip(" ") for line in self.assets.strings[resource_id][index - 1].split("\r")]
            font = self.assets.font
            # NISTextDraw 15:0302 and TextInRect 17:28de/2b9a use a
            # baseline, not the top of the NFNT bitmap, to center the lines.
            top = panel[1] + (panel[3] - panel[1]) // 2 - len(lines) * font.height // 2
            top += font.height - 4 - font.ascent
            for n, line in enumerate(lines):
                mask = font.text(line).getchannel("A")
                left = panel[0] + 1 + max(0, (panel[2] - panel[0] - 4 - mask.width) // 2)
                for offset, color in colors:
                    canvas.paste(color, (left + offset, top + n * font.height), mask)
            if initial:
                clip, self.clip = self.clip, (0, 0, *SIZE)
                self.draw_shape(initial, panel[0] + 8 + dx, panel[1] + 30 + dy, 16)
                self.clip = clip
        rect = panel
        self.display.paste(canvas.crop(rect), rect)
        self.changed()

    def fade(self, colors, into, flags, start=None, blocking=True):
        duration = fade_ticks(flags) / MAC_TICKS_PER_SECOND
        target = dict(colors) if into else {index: (0, 0, 0) for index in colors}
        source = {index: self.palette[index] for index in colors}
        start = self.time if start is None else start
        self.transition = ("fade", start, duration, source, target)
        if blocking:
            self.wait_until = start + duration

    def fade_parameters(self, op, args):
        if op == "fade":
            palette, into, flags = args
            return self.assets.palettes.get(palette, {}), into, flags
        colors = {index: color for colors in self.loaded.values() for index, color in colors.items()}
        return colors, op == "fade_in_both", args[0]

    def update_transition(self):
        if self.transition is None:
            return
        kind, start, duration, source, target = self.transition
        progress = 1 if self.time + 1e-9 >= start + duration else max(0, (self.time - start) / duration)
        if kind == "title":
            tick = (self.time - start) * MAC_TICKS_PER_SECOND
            music = self.playing[0]
            markers = self.sound_metadata(music[0], 0)["markers"]
            elapsed = self.time - music[1]
            overlay = 0
            if markers["e"] <= elapsed < markers["f"]:
                overlay = 25373
            elif markers["g"] <= elapsed < markers["h"]:
                overlay = 25374
            brightness = min(1, max(0, (tick - self.title_fade_start) / self.title_fade_ticks))
            changed = self.draw_title(tick, overlay)
            colors = {index: tuple(round(channel * brightness) for channel in color)
                      for index, color in self.assets.title_palette.items()}
            if not changed and all(self.palette[index] == color for index, color in colors.items()) and progress < 1:
                return
            for index, color in colors.items():
                self.palette[index] = color
        elif kind == "fade":
            if self.title_started_at is not None:
                tick = (self.time - self.title_started_at) * MAC_TICKS_PER_SECOND
                self.draw_title(tick, self.title_frame_state[1])
            if self.program_kind in ("final_spell", "happy") and progress < 1:
                # FadeInColors 17:0b52-0b90 and FadeOutColors 17:0da8-0de8
                # truncate the elapsed percentage before scaling the inks.
                elapsed = math.floor((self.time - start) * MAC_TICKS_PER_SECOND + 1e-9)
                percent = elapsed * 100 // round(duration * MAC_TICKS_PER_SECOND)
                initial = source if self.program_kind == "happy" else {}
                for index, color in target.items():
                    self.palette[index] = tuple((start_color * (100 - percent) + end_color * percent) // 100
                                                for start_color, end_color in zip(initial.get(index, (0, 0, 0)),
                                                                                  color))
            else:
                for index, color in target.items():
                    self.palette[index] = tuple(round(a + (b - a) * progress)
                                                for a, b in zip(source[index], color))
            if progress >= 1:
                self.title_started_at = None
        else:
            count = int(progress * len(self.dissolve_words))
            indices = self.dissolve_words[source[0]:count].ravel()
            source[1][indices] = target[indices]
            self.display = Image.fromarray(source[1].reshape(SIZE[1], SIZE[0]))
            source[0] = count
        if progress >= 1:
            self.transition = None
        self.changed()

    def draw_title(self, tick, overlay):
        # QoL: unlike the blocking Mac fades, clouds keep their native cadence.
        # SCRP's two cycles are pixel-identical and repeat seamlessly.
        animation = self.title_animation
        animation.advance(tick, repeat=True)
        state = (animation.cursor, overlay)
        if state == self.title_frame_state:
            return False
        self.title_frame_state = state
        frame = self.title_background.copy()
        for shape, x, y, flags in animation.layers:
            if shape:
                image = self.assets.title_shapes[25000 + shape]
                frame.paste(image, (x, y), image.point([0] + [255] * 255) if flags & 16 else None)
        if overlay:
            image = self.assets.title_shapes[overlay]
            position = self.title_text_positions[overlay - 25373]
            frame.paste(image, position, image.point([0] + [255] * 255))
        self.display = frame
        return True

    def start_title(self):
        self.title_frame_state = None
        self.title_started_at = self.time
        self.title_animation = ScriptAnimation(self.assets.title_script)
        self.title_animation.advance(0)
        self.title_fade_start = self.title_animation.next_tick
        self.title_fade_ticks = fade_ticks(0x40001)
        self.title_clock_delay = max(0, self.title_fade_ticks - self.title_fade_start)
        self.title_background = Image.new("L", SIZE, 160)
        # TitleDrawBack (15:7178) uses signed MOVEQ coordinates.
        for resource_id, x, y in ((25365, 172, -19), (25360, -21, 128),
                                   (25361, -116, 58), (25360, 283, 197), (25361, 96, 163)):
            image = self.assets.title_shapes[resource_id]
            self.title_background.paste(image, (x, y), image.point([0] + [255] * 255))
        # TitleFunc uses these two rectangles to save/restore title overlays.
        self.title_text_positions = [(rect[1], rect[0]) for rect in self.assets.program["title_rects"]]
        self.loaded[2] = self.assets.title_palette
        music = self.playing[0]
        markers = self.sound_metadata(music[0], 0)["markers"]
        # Preserve the Mac scene/audio deadlines, including its blocking fade's
        # delay, independently of the continuously moving cloud clock.
        end = ScriptAnimation(self.assets.title_script)
        end.advance(float("inf"))
        limit = (end.next_tick + self.title_clock_delay) / MAC_TICKS_PER_SECOND
        self.title_limit = self.time + limit
        self.music_wait = 'i'
        duration = min(limit, max(0, music[1] + markers["i"] - self.time))
        self.transition = ("title", self.time, duration, None, None)
        self.wait_until = self.time + duration

    def followed(self, item):
        """Arguments of an operation drawn at the Prince's position."""
        args, tag = item["args"], item.get("follow")
        if not tag or self.follow == (0, 0):
            return args
        dx, dy = self.follow[0], self.follow[1] if tag == "xy" else 0
        if item["op"] == "shape":
            return [args[0], args[1] + dx, args[2] + dy, args[3]]
        if item["op"] == "save_rect":
            top, left, bottom, right = args[1]
            return [args[0], [top + dy, left + dx, bottom + dy, right + dx]]
        if item["op"] == "dissolve_area":
            top, left, bottom, right = args[0]
            return [[top + dy, left + dx, bottom + dy, right + dx]]
        return args

    @staticmethod
    def renumbered(colors, first):
        # RemapCTBL 17:6a78 renumbers the entries first, first + 1, ...
        # unless the first one already has index `first`.
        if next(iter(colors), first) != first:
            colors = {first + offset: color for offset, color in enumerate(colors.values())}
        return colors

    def execute(self, op, args):
        self.music_wait = None
        if op == "rgb":
            # ShowNthvRGB 17:130e shows one entry at once.
            self.palette[args[0]] = tuple(args[1:])
            self.changed()
        elif op == "set_palette":
            for index, color in self.renumbered(self.assets.palettes[args[0]], args[1]).items():
                if 0 <= index < 256:
                    self.palette[index] = color
            self.changed()
        elif op == "remap":
            self.loaded[args[0]] = self.renumbered(self.loaded.get(args[0], {}), args[1])
        elif op == "combine":
            # CombineCtabs 17:1520 becomes the current table (a5-0x2454).
            self.loaded = {1: {**self.loaded.get(1, {}), **self.loaded.get(2, {})}}
        elif op == "fade_out_all":
            self.fade({index: (0, 0, 0) for index in range(256)}, False, args[0])
        elif op == "fade_in_all":
            colors = dict(enumerate(self.palette))
            self.palette = [(0, 0, 0)] * 256
            self.changed()
            self.fade(colors, True, args[0], blocking=False)
        elif op == "save_rect":
            box = self.box(args[1])
            self.saved_rects[args[0]] = box, self.target.crop(box)
        elif op == "restore_rect":
            box, image = self.saved_rects[args[0]]
            self.target.paste(image, box[:2])
        elif op == "ensure_sound":
            if self.sound_end(args[1], args[0]) <= self.time + 1e-9:
                self.sound(*args)
        elif op == "sound_after":
            # TransFuncJaffarMagic 15:0ae4-0b0c: once the watched sound has
            # ended, the next one starts, only once a scene (a5-0x245a).
            if not self.sound_after_done and self.sound_end(args[1], args[0]) <= self.time + 1e-9:
                self.sound_after_done = True
                self.sound(args[2], args[3])
        elif op == "blit":
            # CopyBits 17:5048 within the offscreen picture.
            source, target = self.box(args[0]), self.box(args[1])
            self.target.paste(self.target.crop(source), target[:2])
        elif op == "text_panel":
            self.text_panel = args[0]
        elif op == "dissolve_area":
            self.dissolve_words = None if args[0] is None else area_words(args[0])
        elif op == "dissolve" and self.dissolve_words is None:
            # 15:2c06: without dissolve data the whole screen is copied.
            self.display = self.target.copy()
            self.changed()
        elif op == "shape":
            self.draw_shape(*args)
        elif op == "fill":
            self.target.paste(args[0], self.box(args[1]))
        elif op == "copy":
            box = self.box(args[0])
            self.display.paste(self.target.crop(box), box)
            self.changed()
        elif op == "clip":
            self.clip = self.box(args[0])
        elif op == "dissolve":
            duration = args[0] / MAC_TICKS_PER_SECOND
            self.transition = ("dissolve", self.time, duration,
                               [0, np.array(self.display).ravel()], np.array(self.target).ravel())
            self.wait_until = self.time + duration
        elif op == "text":
            self.text(*args)
        elif op == "sound":
            self.sound(*args)
        elif op == "stop":
            self.playing.pop(args[0], None)
            if self.audio:
                self.audio.playback.stop("music" if args[0] == 0 else "effect")
        elif op == "wait_sound":
            self.wait_until = max(self.time, self.sound_end(args[1], args[0]))
            if args[1] == 0:
                self.music_wait = 'end'
        elif op == "wait_current":
            self.wait_until = max(self.time, self.sound_end(args[0]))
            if args[0] == 0:
                self.music_wait = 'end'
        elif op == "timer":
            self.timers[args[0]] = self.time + args[1] / MAC_TICKS_PER_SECOND
        elif op == "wait_timer":
            self.wait_until = max(self.time, self.timers[args[0]])
        elif op == "wait":
            self.wait_until = self.time + args[0] / MAC_TICKS_PER_SECOND
            early = self.early_fades.get(self.position - 1)
            if early is not None:
                fade, offset = early
                item = self.operations[fade]
                self.fade(*self.fade_parameters(item["op"], item["args"]),
                          start=self.time + offset, blocking=False)
                self.started_fades.add(fade)
        elif op == "cue":
            playing = self.playing.get(0)
            if playing is None and self.program_kind in ("carpet", "temple"):
                return  # 16:26d0 returns at once when no music plays.
            if playing is None:
                raise ValueError("Intro cue without music")
            marker = self.sound_metadata(playing[0], 0)["markers"].get(chr(args[0]))
            if marker is None:
                raise ValueError(f"Missing cue {args[0]} in intro music {playing[0]}")
            self.wait_until = max(self.time, playing[1] + marker)
            self.music_wait = chr(args[0])
        elif op == "game_room":
            # DrawRoomFromNIS 2:03d4(level, one-based room) draws the room
            # offscreen; for level ten 2:047c-048a sets CTBL 3500 at 64.
            from pop2.caverns import room_indices, room_palette

            level, room = args
            self.horse_backdrop = None
            self.target.paste(room_indices(level, room - 1), (0, 0))
            if level == 10:
                colors = room_palette(level)
                if next(iter(colors), 64) != 64:
                    colors = {64 + offset: color for offset, color in enumerate(colors.values())}
                for index, color in colors.items():
                    if 0 <= index < 256:
                        self.palette[index] = color
            # TransFunc8's frame 1 (15:6630-663a) adds the game rectangle
            # (a5-0x4fec) to the animation's copy; the port shows it at once.
            self.display = self.target.copy()
            self.changed()
        elif op == "save_background":
            self.background = self.target.copy()
        elif op == "restore":
            box = self.box(args[0])
            self.target.paste(self.background.crop(box), box[:2])
        elif op == "palette_at":
            # SetKidPalette 3:5f1c -> PoPSetPalette 3:508a(id, 16): RemapCTBL
            # 17:6a78 renumbers the entries first, first + 1, ... unless the
            # first one already has index `first`. Kid CTBLs store 1-16.
            resource_id, first = args
            colors = self.assets.kid_palettes[resource_id]
            if next(iter(colors), first) != first:
                colors = {first + offset: color for offset, color in enumerate(colors.values())}
            for index, color in colors.items():
                if 0 <= index < 256:
                    self.palette[index] = color
            self.changed()
        elif op == "palette":
            resource_id, flags, fade_flags = args
            colors = self.assets.palettes[resource_id]
            if not flags & 3 and flags & 0x1000:
                # GetSetFadeCTAB 15:28a2: the table BlendCtabs mixes in.
                self.blend_palette = colors
                return
            if flags & 32:
                old = self.loaded.get(2, {})
                self.fade(old, False, fade_flags)
                self.deferred_palette = (resource_id, flags & ~32, fade_flags)
                return
            for flag in (1, 2):
                if flags & flag:
                    self.loaded[flag] = colors
            if flags & 64:
                for index, color in colors.items():
                    self.palette[index] = (0, 0, 0) if flags & 4 else color
                self.changed()
        elif op in ("fade", "fade_both", "fade_in_both"):
            if self.position - 1 in self.started_fades:
                # Started early (animated_fade_outs); it ends here.
                self.wait_until = max(self.time, self.transition[1] + self.transition[2]
                                      if self.transition is not None else self.time)
            else:
                colors, into, flags = self.fade_parameters(op, args)
                self.fade(colors, into, flags,
                          blocking=not (self.animated_fades and op == "fade" and into))
        elif op == "brightness":
            flags, percent = args
            if not flags & 3 and flags & 0x6000:
                # SetNISCTAB 15:2640-26c8: BlendCtabs 15:33f4 mixes the
                # current (0x2000) or target (0x4000) table with the third,
                # percent of the first, and shows it at full brightness.
                source = None
                if flags & 0x2000:
                    source = self.loaded.get(1)
                if flags & 0x4000 and self.loaded.get(2):
                    source = self.loaded[2]
                third = self.blend_palette
                if source and third and len(source) == len(third) and flags & 0x10:
                    for (index, color), other in zip(source.items(), third.values()):
                        if 0 <= index < 256:
                            self.palette[index] = tuple((a * percent + b * (100 - percent)) // 100
                                                        for a, b in zip(color, other))
                    self.changed()
                return
            # NIS 5's SetNISCTAB (15:2626) passes the full scale to
            # SetColors, which saturates each channel at 255 (17:058a-05bc).
            if self.program_kind != "final_spell":
                percent = min(100, percent)
            for flag, colors in self.loaded.items():
                if flags & flag:
                    for index, color in colors.items():
                        self.palette[index] = tuple(min(255, channel * percent // 100) for channel in color)
            self.changed()
        elif op == "flash":
            # FadeIndex 15:2a90: 95 down to 0 percent, steps of five.
            index, red, green, blue, delay = args
            source = {index: tuple(channel * 95 // 100 for channel in (red, green, blue))}
            duration = 20 * delay / MAC_TICKS_PER_SECOND
            self.transition = ("fade", self.time, duration, source, {index: (0, 0, 0)})
            self.wait_until = self.time + duration
        elif op == "title":
            self.start_title()
        elif op == "happy_frame":
            self.happy_frame(args[0])
        elif op == "happy_after":
            self.happy_after(args[0])

    # HappyFunc 15:411a, called by PlayTheAnimation with each frame number.
    HAPPY_VOICE, HAPPY_TEXT, HAPPY_LINES = 30004, 30000, 5
    HAPPY_SONG = 30020

    def music_cue(self):
        """a5-0x1f6e: the last cue marker the playing song has passed
        (PoPAudioCallBack 16:2054-208a)."""
        playing = self.playing.get(0)
        if playing is None or self.time >= playing[1] + playing[2]:
            return 0
        markers = self.sound_metadata(playing[0], 0)["markers"]
        passed = [ord(name) for name, at in markers.items()
                  if len(name) == 1 and playing[1] + at <= self.time + 1e-9]
        return max(passed, default=0)

    def happy_frame(self, frame):
        state = self.happy
        if state["ending"]:
            # The callback's -1 left PlayTheAnimation after that frame.
            self.position = next(index for index in range(self.position, len(self.operations))
                                 if self.operations[index]["op"] == "happy_end")
            return
        # 15:4128-4148: between frames 131 and 141, music cue 102 moves
        # the remaining frames on to 142 (once).
        if 0x82 < frame < 0x8e and self.music_cue() >= 0x66 and not state["offset"]:
            state["offset"] = 0x8e - frame
        frame += state["offset"]
        steps = self.assets.program.get("happy_frames", {}).get(str(frame), [])
        self.inserted[:0] = [*steps, {"op": "happy_after", "args": [frame]}]

    def happy_after(self, frame):
        state = self.happy
        # 15:4416-447c: once no voice plays (a5-0x1f7c), the next line of
        # HappyDialog 15:44b0 starts with its voice; a frame passes first.
        if frame > 2 and self.sound_end(1) <= self.time + 1e-9:
            if state["delay"]:
                state["delay"] -= 1
            elif state["line"] < self.HAPPY_LINES:
                self.sound(self.HAPPY_VOICE + state["line"], 1)
                self.text(self.HAPPY_TEXT, state["line"] + 4, 0, 0, 0, dialog=True)
                state["line"] += 1
                state["delay"] = 1
            elif state["line"] < 100:
                self.text(0, 0, 0, 0, 0, dialog=True)
                state["line"] = 100
        # 15:447e-4496: past frame 182 the scene ends with its song.
        if frame > 0xb6 and self.sound_end(0, self.HAPPY_SONG) <= self.time + 1e-9:
            state["ending"] = True

    def seek_operation(self, index, *, timing_audio=None):
        if not 0 <= index < len(self.operations):
            raise ValueError("Intro part is outside the scene program")
        audio = self.audio
        self.__init__(self.assets, ambience=self.ambience, horse_meteor=bool(self.horse_meteor_frames),
                      timing_audio=timing_audio or audio)
        while not self.done and self.position <= index:
            self.advance(max(0, self.wait_until - self.time), stop_position=index + 1)
        self.advance(0)
        self.audio = audio
        if audio is not None:
            audio.reset()
            for kind, (cue, start, duration) in self.playing.items():
                elapsed = self.time - start
                if elapsed < duration:
                    audio.play_intro(cue, kind, offset=elapsed)

    def advance(self, seconds, stop_position=None):
        ambience_state = self.horse_ambience_state()
        self.advance_program(seconds, stop_position)
        if ambience_state != self.horse_ambience_state() and self.ambience():
            # Redraw the overlay even when the animation is holding its picture.
            self.revision += 1

    def horse_ambience_state(self):
        if self.horse_desert is None or self.horse_backdrop not in DESERT_SHOTS:
            return None
        gallop_motion = None
        if self.horse_backdrop == HORSE_GALLOP_BACKDROP:
            elapsed = self.time - self.horse_gallop_at
            local_tick = math.floor(elapsed * HORSE_AMBIENCE_TICKS_PER_SECOND + 1e-9)
            travel = round(gallop_scroll(elapsed * MAC_TICKS_PER_SECOND / GALLOP_FRAME_TICKS))
            gallop_motion = local_tick, travel
        return self.horse_backdrop, self.horse_scene_tick(), gallop_motion

    def horse_scene_tick(self):
        return math.floor(self.time * HORSE_AMBIENCE_TICKS_PER_SECOND + 1e-9)

    def horse_meteor_age(self):
        if self.horse_backdrop != HORSE_STATUE_BACKDROP or not self.horse_meteor_frames:
            return None
        from pop2.ruins_ambience import HORSE_STAR_DELAY_TICKS

        age = self.horse_scene_tick() - HORSE_STAR_DELAY_TICKS
        if 0 <= age < len(self.horse_meteor_frames):
            return age
        return None

    def advance_program(self, seconds, stop_position):
        if seconds < 0:
            raise ValueError("Intro cannot run backwards")
        end = self.time + seconds
        while not self.done:
            if self.wait_until > end + 1e-9:
                self.time = end
                self.update_transition()
                return
            self.time = max(self.time, self.wait_until)
            self.update_transition()
            if self.deferred_palette is not None:
                args = self.deferred_palette
                self.deferred_palette = None
                self.execute("palette", args)
            if self.inserted:
                item = self.inserted.pop(0)
                self.execute(item["op"], item["args"])
                continue
            if self.position >= len(self.operations):
                self.done = True
                return
            if stop_position is not None and self.position >= stop_position:
                return
            item = self.operations[self.position]
            if (self.animated_fades and item["op"] not in ANIMATION_OPS
                    and self.position not in self.started_fades and self.transition is not None
                    and self.transition[0] == "fade"
                    and self.time + 1e-9 < self.transition[1] + self.transition[2]):
                # Palette, sound and cue steps still follow the whole fade.
                self.wait_until = self.transition[1] + self.transition[2]
                continue
            self.position += 1
            hook = self.code_hooks.get(item.get("code"))
            if hook is not None:
                hook()
            self.execute(item["op"], self.followed(item))

    def next_update_delay(self):
        if self.transition is not None and self.transition[0] == "title":
            start = self.transition[1]
            tick = (self.time - start) * MAC_TICKS_PER_SECOND
            if tick >= self.title_fade_start + self.title_fade_ticks:
                next_tick = self.title_animation.next_tick
                deadline = min(start + next_tick / MAC_TICKS_PER_SECOND, self.wait_until)
                music = self.playing[0]
                markers = self.sound_metadata(music[0], 0)["markers"]
                for key in ("e", "f", "g", "h", "i"):
                    cue = music[1] + markers[key]
                    if cue > self.time + 1e-9:
                        deadline = min(deadline, cue)
                return max(0, deadline - self.time)
        if self.transition is not None:
            start = self.transition[1]
            frame = math.floor((self.time - start) * 60 + 1e-9) + 1
            return max(0, min(self.wait_until, start + frame / 60) - self.time)
        return 1 / 60

    def opening_star_indices(self):
        """The gameplay stars, using indices from the cliff's original fade table."""
        from pop2.ruins_ambience import HEIGHT, WIDTH, is_painted_sky, nearest_colours, opening_star_mask, opening_stars

        palette = self.assets.palettes[CARPET_CLIFF_PALETTE]
        backdrop = np.asarray(self.assets.shapes[CARPET_CLIFF_SHAPE])[:HEIGHT, :WIDTH]
        rgb = np.array([palette.get(index, (0, 0, 0)) for index in range(256)], dtype=np.uint8)[backdrop]
        sky = opening_star_mask(is_painted_sky(np.moveaxis(rgb, -1, 0)))
        stars = opening_stars(rgb, sky)
        inks = nearest_colours(palette, {kind.steps[-1] for _, _, kind in stars})
        indices = {colour: index for index, colour in palette.items()}
        return [(x, y, int(backdrop[y, x]), indices[inks[kind.steps[-1]][:3]]) for x, y, kind in stars]

    def frame(self):
        if self.frame_cache is None:
            frame = self.display.convert("P")
            # ShowColors (17:0694), called with entries 1..254 by NIS,
            # leaves the display's black index 255 unchanged.
            frame.putpalette([value for color in self.palette[:255] for value in color] + [0, 0, 0])
            self.frame_cache = frame.convert("RGBA")
            if self.status is not None:
                self.frame_cache.paste(self.status, (0, 365))
        frame = self.frame_cache.copy()
        if self.ambience is None or not self.ambience():
            return frame
        if self.carpet_cliff:
            if self.carpet_stars is None:
                self.carpet_stars = self.opening_star_indices()
            for x, y, background, ink in self.carpet_stars:
                if self.display.getpixel((x, y)) == background:
                    frame.putpixel((x, y), (*self.palette[ink], 255))
        elif self.horse_backdrop is not None:
            layer = self.assets.horse_stars.get(HORSE_SKY_PALETTES[self.horse_backdrop])
            if layer is not None:
                sky, points = layer
                age = self.horse_meteor_age()
                meteor = self.horse_meteor_frames[age] if age is not None else ()
                for x, y, ink in (*points, *meteor):
                    if self.display.getpixel((x, y)) in sky:
                        frame.putpixel((x, y), (*self.palette[ink], 255))
            ambience_state = self.horse_ambience_state()
            gallop = self.horse_backdrop == HORSE_GALLOP_BACKDROP
            if ambience_state is not None and (not gallop or self.horse_covered is not None):
                backdrop, tick, motion = ambience_state
                self.horse_desert.draw(frame, self.display, self.palette, backdrop, tick,
                                       scenery=None if gallop else self.background,
                                       covered=self.horse_covered, crest_x=self.horse_crest_x, gallop_motion=motion)
        return frame
