"""Export the Discord application icon from a local Macintosh import."""

from PIL import Image

from pop2.paths import OUTPUT_DIR
from pop2.render_opening import build_opening_room
from tools.build_app_icon import ICON_DIR


def build_discord_icon(output=OUTPUT_DIR / "discord-icon.png"):
    # Native room 12 has an uninterrupted square of sky at the top left.
    # Let the game place the overlapping Rooftops SHAPs with their own palette.
    room = build_opening_room(room_id=11, include_curtain=False)
    sky = room.background.crop((0, 0, 256, 256))
    icon = sky.resize((1024, 1024), Image.Resampling.NEAREST)

    # Each of the Prince's 32 logical pixels spans 23 pixels here. The next
    # integral scale would clip a foot in a circular presentation.
    with Image.open(ICON_DIR / "prince.png") as source:
        prince = source.convert("RGBA").resize((32 * 23, 32 * 23), Image.Resampling.NEAREST)
    margin = (icon.width - prince.width) // 2
    icon.alpha_composite(prince, (margin, margin))

    output.parent.mkdir(parents=True, exist_ok=True)
    icon.convert("RGB").save(output, format="PNG", optimize=True)
    return output


if __name__ == "__main__":
    print(build_discord_icon())
