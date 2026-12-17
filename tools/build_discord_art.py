"""Render candidate Rich Presence pictures locally from a Macintosh import."""

from PIL import Image

from pop2.harbor import Harbor
from pop2.paths import OUTPUT_DIR
from pop2.render_opening import build_opening_room, decode_ctbl, decode_shap, draw_harbor, load_resource_file


def voyage():
    # The opening painting of The Voyage, before the frame and caption.
    resources = load_resource_file('NIS.rsrc')
    return decode_shap(resources['SHAP'][28001]['data'], decode_ctbl(resources['CTBL'][28001]['data']))


def rooftops(number):
    """Draw a one-based rooftop room with its ship and water, without actors."""
    room_id = number - 1
    room = build_opening_room(room_id=room_id)
    harbor = Harbor()
    frame = draw_harbor(room.background, room_id, harbor)
    frame = Image.alpha_composite(frame, room.foreground)
    return draw_harbor(frame, room_id, harbor, front=True)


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


def build_pictures(directory=OUTPUT_DIR / 'discord-art'):
    for location, name, frame, (x, y, side) in level_one_pictures():
        path = directory / location / f'{name}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        region = frame.crop((x, y, x + side, y + side)).convert('RGB')
        region.resize((1024, 1024), Image.Resampling.NEAREST).save(path, optimize=True)
        yield path


if __name__ == '__main__':
    for picture in build_pictures():
        print(picture.relative_to(OUTPUT_DIR))
