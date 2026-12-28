"""Small in-game clock, kept out of the clean screenshot and the health meters."""

from PIL import Image, ImageDraw

from pop2.speedrun import signed_time


def draw_retry(viewport, font, top, prompt, key, hovered, color):
    """Centre both actions on the original baseline. Only the replay is clickable."""
    gold = (255, 183, 93, 255)
    shortcut = font.text(key, (255, 251, 213, 255) if hovered else gold)
    label = font.text(' to replay', gold if hovered else color)
    gap = 46
    left = (viewport.width - prompt.width - gap - shortcut.width - label.width) // 2
    start = left + prompt.width + gap
    end = start + shortcut.width + label.width
    ink = prompt.getbbox()
    y = top + (viewport.height - top - (ink[3] - ink[1])) // 2 - ink[1]
    viewport.alpha_composite(prompt, (left, y))
    viewport.alpha_composite(shortcut, (start, y))
    viewport.alpha_composite(label, (start + shortcut.width, y))

    # A two-tone ruby with a gold rim and a glint on the upper facet.
    draw = ImageDraw.Draw(viewport)
    cx, cy = start - gap // 2 - 1, y + 6
    for dy in range(-4, 5):
        half = 4 - abs(dy)
        draw.line((cx - half, cy + dy, cx + half, cy + dy), fill=color if dy < 0 else gold)
        if half:
            draw.line((cx - half + 1, cy + dy, cx + half - 1, cy + dy),
                      fill=(250, 109, 40, 255) if dy < 0 else (175, 32, 20, 255))
    draw.point(((cx - 1, cy - 1), (cx - 1, cy - 2), (cx, cy - 2)), fill=color)
    if hovered:
        draw.line((start + 1, viewport.height - 1, end - 2, viewport.height - 1), fill=gold)
    return start - 14, top, end + 14, viewport.height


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


def practice_prompt(width, font, play, color, meters):
    """Keep both actions legible between the actual bottle strips."""
    label = timer_text(font, f'{play} to play   /   Alt-N to return', color)
    _, capacity, halves = meters
    left = 8 + 12 * capacity
    right = width - 8 - 12 * ((halves + 1) // 2)
    if right <= left:
        return label, (width - label.width) // 2
    if label.width > right - left:
        label = label.resize((right - left, label.height), Image.Resampling.NEAREST)
    return label, max(left, min((width - label.width) // 2, right - label.width))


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
