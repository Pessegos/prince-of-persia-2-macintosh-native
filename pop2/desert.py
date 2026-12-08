"""Original CUST scenery for the desert shore and stone chamber."""

from dataclasses import dataclass
import struct

from PIL import Image, ImageChops

from pop2.desert_retouch import CHAMBER_LIFT, retouched_background
from pop2.render_opening import (
    OpeningRoom, ROOM_HEIGHT, ROOM_WIDTH, decode_ctbl, decode_shap,
)

# DesertFunc 18:0180-01d8 rotates these three independent CLUT ranges.
SHORE_CYCLES = ((222, 7), (229, 11), (240, 5))
SHORE_INDEX_PALETTE = {index: (index, index, index, 255) for index in range(256)}
SHORE_INK = [index if 222 <= index < 245 else 0 for index in range(256)]


def shore_inks(indices):
    overlay = indices.point(SHORE_INK).convert('P')
    overlay.info['transparency'] = 0
    return overlay


def shore_palette(palette, phase):
    colors = bytearray(256 * 3)
    for start, count in SHORE_CYCLES:
        for offset in range(count):
            entry = (start + offset) * 3
            colors[entry:entry + 3] = bytes(palette[start + (offset + phase) % count][:3])
    return bytes(colors)


def draw_shore_inks(frame, overlay, colors, position):
    image = overlay.copy()
    image.putpalette(colors)
    frame.alpha_composite(image.convert('RGBA'), position)


def different_colors(first, second):
    red, green, blue, _ = ImageChops.difference(first, second).split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue).point([0] + [255] * 255)


@dataclass(frozen=True)
class BeachScene:
    room: OpeningRoom
    planks: tuple

    @classmethod
    def read(cls, resources, room_id):
        data = resources["CUST"][4000 + room_id * 25]["data"]
        if len(data) < 30:
            raise ValueError("Truncated custom beach scene")
        kind, first_shape = struct.unpack_from(">2H", data)
        count = struct.unpack_from(">H", data, 28)[0]
        if kind != 8 or len(data) != 30 + count * 32:
            raise ValueError("Unsupported custom beach scene")
        palette = decode_ctbl(resources["CTBL"][3500]["data"])
        background = Image.new("RGBA", (ROOM_WIDTH, ROOM_HEIGHT), (0, 0, 0, 255))
        planks = []
        for offset in range(30, len(data), 32):
            index, bottom, x, draw_pass, flags = struct.unpack_from(">5h", data, offset)
            if flags not in (0, 16):
                raise ValueError("Unsupported beach drawing flags")
            sprite = decode_shap(resources["SHAP"][first_shape + index]["data"], palette)
            position = x, bottom - sprite.height
            if draw_pass == 0:
                background.paste(sprite, position, sprite)
            elif draw_pass == 11:
                planks.append((sprite, position))
            else:
                raise ValueError("Unsupported beach drawing pass")
        if len(planks) != 3:
            raise ValueError("Missing beach plank animation")
        empty = Image.new("RGBA", background.size)
        masks = {row: Image.new("L", background.size) for row in range(-1, 5)}
        return cls(OpeningRoom(background, empty, masks, (), (), room_id, 1), tuple(planks))

    def draw(self, frame, frame_number):
        # Anim/DrawDsrtPlanks 18:0808-08b4: six steps, two per image.
        sprite, position = self.planks[(frame_number % 6) // 2]
        frame.paste(sprite, position, sprite)
        return frame


@dataclass(frozen=True)
class DesertScene:
    room: OpeningRoom
    records: tuple
    shapes: dict
    kind: int
    first_shape: int
    water: Image.Image | None = None
    plank_water: tuple = ()
    palette: dict | None = None

    def draw_sand(self, frame, frame_number, bounds):
        if self.kind != 6:
            return frame
        # SetupSand 18:0546-05b2 alternates CUST 4/5, centered on the actor.
        record = self.records[4 + (frame_number & 1)]
        sprite = self.shapes[self.first_shape + record[0]]
        left = bounds[0] + ((bounds[2] - bounds[0] + 1) >> 1) - (sprite.width >> 1)
        frame.paste(sprite, (left, 243 - sprite.height), sprite)
        return frame

    @classmethod
    def read(cls, resources, room_id, retouch=True):
        data = resources['CUST'][4000 + room_id * 25]['data']
        kind, first_shape = struct.unpack_from('>2H', data)
        count = struct.unpack_from('>H', data, 28)[0]
        if kind not in (6, 7, 8) or len(data) != 30 + count * 32:
            raise ValueError('Unsupported desert custom room')
        records = tuple(struct.iter_unpack('>16h', data[30:]))
        palette = decode_ctbl(resources['CTBL'][1000 if kind == 6 else 3500]['data'])
        if kind == 6:
            # Index 247 is the unpainted entrance under the movable exit.
            palette[247] = (0, 0, 0, 255)
        shapes = {first_shape + record[0]: decode_shap(
            resources['SHAP'][first_shape + record[0]]['data'], palette) for record in records}
        if kind == 6:
            for index in range(16, 25):
                shapes[first_shape + index] = decode_shap(resources['SHAP'][first_shape + index]['data'], palette)
        background = Image.new('RGBA', (ROOM_WIDTH, ROOM_HEIGHT), (0, 0, 0, 255))
        foreground = Image.new('RGBA', background.size)
        shore = kind in (7, 8)
        indices = Image.new('L', background.size)
        for record in records:
            index, bottom, x, draw_pass = record[:4]
            if draw_pass in (0, 1):
                sprite = shapes[first_shape + index]
                layer = foreground if draw_pass == 1 else background
                layer.paste(sprite, (x, bottom - sprite.height), sprite)
                if draw_pass == 0:
                    indexed = decode_shap(resources['SHAP'][first_shape + index]['data'], SHORE_INDEX_PALETTE)
                    indices.paste(indexed.getchannel('R'), (x, bottom - sprite.height), indexed.getchannel('A'))
        original = background
        if retouch:
            background = retouched_background(room_id, background)
        masks = {row: foreground.getchannel('A') for row in range(-1, 5)}
        room = OpeningRoom(background, foreground, masks, (), (), room_id, 1)
        if background is not original:
            edited = different_colors(original, background)
            if not shore:
                # The approved chamber lift moves the native lagoon. Carry
                # its source inks where the edited pixels match that lift.
                raised = Image.new('RGBA', original.size)
                raised.paste(original, (0, -CHAMBER_LIFT))
                moved = ImageChops.subtract(edited, different_colors(raised, background))
                lifted_inks = Image.new('L', indices.size)
                lifted_inks.paste(indices, (0, -CHAMBER_LIFT))
                indices.paste(0, mask=edited)
                indices.paste(lifted_inks, (0, 0), moved)
            else:
                indices.paste(0, mask=edited)
        if not shore:
            return cls(room, records, shapes, kind, first_shape, shore_inks(indices), palette=palette)
        plank_start = 2 if kind == 7 else 1
        plank_water = tuple(shore_inks(decode_shap(
            resources['SHAP'][first_shape + record[0]]['data'], SHORE_INDEX_PALETTE).getchannel('R'))
            for record in records[plank_start:plank_start + 3])
        return cls(room, records, shapes, kind, first_shape, shore_inks(indices), plank_water, palette)

    def draw(self, frame, frame_number, state, front=False):
        first = self.first_shape

        def shape(index, bottom, x, clip_bottom=None):
            sprite = self.shapes[first + index]
            top = bottom - sprite.height
            if clip_bottom is not None and bottom > clip_bottom:
                sprite = sprite.crop((0, 0, sprite.width, clip_bottom - top))
            frame.paste(sprite, (x, top), sprite)

        if front:
            return frame
        phase = frame_number // 3 if self.plank_water else 0
        if state is not None:
            phase = state.palette_phase
        colors = shore_palette(self.palette, phase) if self.water is not None and phase else None
        if colors is not None:
            draw_shore_inks(frame, self.water, colors, (0, 0))
        if self.kind in (7, 8):
            plank = frame_number % 6 // 2
            record = self.records[(2 if self.kind == 7 else 1) + plank]
            shape(record[0], record[1], record[2])
            if colors is not None:
                sprite = self.shapes[first + record[0]]
                draw_shore_inks(frame, self.plank_water[plank], colors, (record[2], record[1] - sprite.height))
        elif state is not None:
            # DrawDsrtExit (18:074c) moves CUST X, leaving Y and the
            # foreground cliff fixed. Both moving pieces use background pass 11.
            door, symbol = self.records[2], self.records[16]
            shape(door[0], door[1], door[2] - state.gate * 3)
            shape(16 + state.symbol, symbol[1], symbol[2] - state.gate * 3)
            for index, stone in enumerate(state.stones):
                if stone.phase:
                    record = self.records[stone.phase + 2]
                    # DrawCustomRoomImg (3:2476–2486) intersects the stone
                    # with its tile redraw bounds, which end at Y245.
                    shape(record[0], 240 + record[1], (index + 2) * 51 + record[2], clip_bottom=245)
                if index == state.marked_stone and stone.phase >= 9:
                    mark = self.records[17 if stone.phase == 9 else 18]
                    bottom = (mark[1] if stone.phase == 9
                              else max(-6, (12 - stone.phase) * 2 - 6))
                    shape((22 if stone.phase == 9 else 19) + state.symbol,
                          240 + bottom, (index + 2) * 51 + mark[2])
        return frame
