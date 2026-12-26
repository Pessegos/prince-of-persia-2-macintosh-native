"""Small in-game clock, kept out of the clean screenshot and the health meters."""

from PIL import Image, ImageDraw

from pop2.speedrun import signed_time


RETRY_REPLAY = (265, 365, 466, 384)


def draw_retry(viewport, font, prompt, key, hovered):
    """Keep the original retry text and the replay shortcut in the bottom strip."""
    left, top, right, bottom = RETRY_REPLAY
    gold = (255, 183, 93, 255)
    dark = (33, 38, 51, 255)
    paper, ink = (gold, dark) if hovered else (dark, gold)
    draw = ImageDraw.Draw(viewport)
    draw.rectangle((left, top + 1, right - 1, bottom - 2), fill=paper)
    draw.rectangle((left + 3, top + 2, left + 30, bottom - 3), fill=ink)

    def center(image, x):
        x0, y0, x1, y1 = image.getbbox()
        viewport.alpha_composite(image, (x - (x0 + x1) // 2, (top + bottom - y0 - y1) // 2))

    center(prompt, viewport.width - right + prompt.width // 2)
    center(font.text(key, paper), left + 17)
    center(font.text('Watch last death', ink), (left + 31 + right) // 2)


def timer_text(font, label, color):
    """Fixed digit cells prevent jitter. NFNT 23331 uses '+' for a trademark."""
    digits = font.text('0', color).width
    glyphs = []
    for char in label:
        if char in '+-':
            glyph = Image.new('RGBA', (digits, font.height))
            draw = ImageDraw.Draw(glyph)
            draw.rectangle((1, 5, 8, 6), fill=color)
            if char == '+':
                draw.rectangle((4, 2, 5, 9), fill=color)
        else:
            glyph = font.text(char, color)
        glyphs.append((digits if char.isdigit() else glyph.width, glyph))
    line = Image.new('RGBA', (sum(width for width, _ in glyphs), font.height))
    x = 0
    for width, glyph in glyphs:
        line.paste(glyph, (x + (width - glyph.width) // 2, 0))
        x += width
    return line


def draw_timer(viewport, font, top, reading, color):
    """Only paint in the empty centre of the black bar between the two meters."""
    label, delta = reading
    line = timer_text(font, label, color)
    if delta is not None:
        ink = (145, 242, 171, 255) if delta < 0 else (255, 164, 135, 255) if delta > 0 else color
        gap = timer_text(font, signed_time(delta), ink)
        combined = Image.new('RGBA', (line.width + 12 + gap.width, font.height))
        combined.paste(line, (0, 0))
        combined.paste(gap, (line.width + 12, 0))
        lines = (combined, gap)
    else:
        lines = (line,)
    for text in lines:
        left = (viewport.width - text.width) // 2
        area = viewport.crop((left - 3, top, left + text.width + 3, viewport.height))
        if left < 3 or area.convert('RGB').getbbox():
            continue
        y = top + (viewport.height - top) // 2 - 6
        viewport.alpha_composite(text, (left, y))
        return
