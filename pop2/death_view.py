"""Heatmap, room inspection and cause filters in the Hall's 4:3 panel."""

from functools import lru_cache
from math import hypot

from PIL import Image, ImageDraw

from pop2.death_map import OVERVIEW, CLOSEUP
from pop2.death_page import MAP_X, MAP_Y, ROOM_X, ROOM_Y, PER_PAGE
from pop2.death_report import CAUSES, by_frequency
from pop2.menu_theme import c
from pop2.statistics_view import BACK, MIDDLE, MODE, MODES, plural


def death_controls(page):
    panel = page.panel
    for i, key in enumerate(page.controls):
        if key == 'back':
            yield key, BACK
        elif key in ('previous', 'next'):
            x = 48 if key == 'previous' else 433
            yield key, (x, 33, x + 31, 59)
        elif key == 'origin':
            yield key, MODE
        elif key == 'practice':
            yield key, (315, 33, 423, 59)
        elif key in ('cause', 'retry'):
            yield key, MIDDLE
        elif key == 'spot':
            if panel.screen == 'close':
                yield key, (ROOM_X, ROOM_Y, ROOM_X + CLOSEUP[0], ROOM_Y + CLOSEUP[1])
            else:
                yield key, (MAP_X, MAP_Y, MAP_X + OVERVIEW[0], MAP_Y + OVERVIEW[1])
        elif panel.screen == 'levels':
            col, row = divmod(i, 7)
            x, y = 48 + col * 214, 121 + row * 22
            yield key, (x, y - 10, x + 202, y + 10)
        elif panel.screen == 'causes':
            y = 98 + 26 * i
            yield key, (48, y - 12, 464, y + 12)


def percentage(n, total):
    if not total:
        return '-'
    if n and n * 100 < total:
        return '<1%'
    rounded = (200 * n + total) // (2 * total)
    return '>99%' if rounded == 100 and n < total else f'{rounded}%'


def tint_row(view, key, index):
    box = view.boxes[key]
    left, top, _, bottom = box
    if key == view.page.focus:
        view.draw.rectangle(box, fill=c('#303030'))
        view.draw.rectangle((left, top, left + 2, bottom), fill=view.gold)
        return view.gold
    if index % 2 == 0:
        view.draw.rectangle(box, fill=c('#1c1c1c'))
    return view.white


def levels(view, panel):
    view.title('Deaths')
    view.text(plural(panel.total, 'death') + '    /    ' + (CAUSES.get(panel.cause) or 'All causes'),
              256, 73, view.gold, width=410)
    for x in (48, 262):
        view.text('Lvl', x + 6, 99, view.muted, 'left')
        view.text('Deaths', x + 119, 99, view.muted, 'right')
        view.text('Share', x + 196, 99, view.muted, 'right')
        view.draw.line((x, 109, x + 202, 109), fill=c('#626262'))
    for i, number in enumerate(panel.levels):
        left, top, _, _ = view.boxes[number]
        n = panel.level_count(number)
        ink = tint_row(view, number, i % 7)
        if not n and number != view.page.focus:
            ink = view.muted
        view.text(number, left + 29, top + 10, ink, 'right')
        view.text(f'{n:,}', left + 119, top + 10, ink, 'right', 81)
        view.text(percentage(n, panel.total), left + 196, top + 10, ink, 'right', 65)
    view.hint('Select a level to see the map.' if panel.total else 'No deaths recorded yet.')


def causes(view, panel):
    view.title('Causes', radius=154)
    counts, keys = panel.totals, panel.causes
    total = counts.total()
    scope = f'Level {panel.level}' if panel.level else 'All levels'
    view.text(scope + '    /    ' + plural(total, 'death'), 256, 70, view.muted, width=410)
    for i, key in enumerate(keys[panel.offset:panel.offset + PER_PAGE]):
        _, top, _, _ = view.boxes[key]
        y = top + 12
        ink = tint_row(view, key, i)
        n = total if key == 'all' else counts[key]
        view.text(CAUSES.get(key, 'All causes'), 59, y, ink, 'left', 159)
        if total and n:
            width = max(1, n * 83 // total)
            view.draw.rectangle((227, y - 2, 226 + width, y + 2), fill=view.gold)
        view.text(f'{n:,}', 383, y, ink, 'right', 67)
        view.text(percentage(n, total), 454, y, ink, 'right', 63)
    if len(keys) > PER_PAGE:
        view.hint(f'Page {1 + panel.offset // PER_PAGE} of {(len(keys) + PER_PAGE - 1) // PER_PAGE}')
    else:
        view.hint('Select a cause to filter the map.')


@lru_cache(maxsize=32)
def glow(intensity, close):
    """Small pixel-aligned lights with a shared scale across a level."""
    radius = (8 + intensity // 2) if close else (4 + intensity // 3)
    image = Image.new('RGBA', (2 * radius + 1, 2 * radius + 1))
    pixels = image.load()
    strength = intensity / 15
    for i in range(-radius, radius + 1):
        for j in range(-radius, radius + 1):
            t = max(0, 1 - hypot(i, j) / radius)
            light = t ** 1.4
            pixels[i + radius, j + radius] = (
                255, min(252, int(25 + strength * 360 * light)), round(150 * light * strength),
                min(255, round((400 + 280 * strength) * t ** 1.65)))
    return image


def marker(layer, xy, n, peak, close=False):
    x, y = xy
    brush = glow(max(1, round(15 * (n / peak) ** .5)), close)
    radius = brush.width // 2
    layer.alpha_composite(brush, (x - radius, y - radius))
    draw = ImageDraw.Draw(layer)
    d = int(close or 2 * n >= peak)
    draw.rectangle((x - d, y - d, x + d, y + d), fill='#fffcc3' if d else '#ffba68')


def cursor(view, x, y, radius):
    diamond = ((x, y - radius), (x + radius, y), (x, y + radius), (x - radius, y), (x, y - radius))
    view.draw.line(diamond, fill='#190d12', width=3)
    view.draw.line(diamond, fill='#fff5ab')


def practice_hint(view, panel):
    view.hint(f'Practise from the start of level {panel.level}.')


def overview(view, panel):
    mapped = sum(s.total for s in panel.spots)
    view.text(plural(panel.total, 'death') + f'    /    {mapped:,} mapped', 256, 71, view.gold, width=408)
    if not panel.art:
        view.message('Scenery unavailable', 'You can still browse causes.')
        if view.page.focus == 'practice':
            practice_hint(view, panel)
        return
    if panel.layer is None:
        layer = panel.art.overview.convert('RGBA')
        layer.alpha_composite(Image.new('RGBA', layer.size, (0, 0, 0, 46)))
        for spot in reversed(panel.spots):
            marker(layer, panel.art.position(spot), spot.total, panel.spots[0].total)
        panel.layer = layer
    view.image.paste(panel.layer, (MAP_X, MAP_Y))
    selected = panel.selected
    missing = panel.unlinked and view.page.focus != 'spot'
    if selected and not missing:
        x, y = panel.art.position(selected)
        cursor(view, MAP_X + x, MAP_Y + y, 6)
    if view.page.focus == 'practice':
        practice_hint(view, panel)
    elif missing:
        view.hint('No linked origin on this map.' if view.page.origins else 'No linked impact on this map.')
    elif not panel.total:
        view.hint('No matching deaths on this level.')
    elif not selected:
        view.hint('No positions on the visible map.')
    elif view.page.focus == 'origin':
        view.hint('Last footing when known.' if view.page.origins else 'Position at the moment of death.')
    elif view.page.focus == 'cause':
        view.hint('Choose a cause to filter the map.')
    elif view.page.focus == 'back':
        view.hint('Brighter spots mean more deaths.')
    else:
        kind = by_frequency(selected.counts)[0]
        view.hint(f'Spot {panel.index + 1}/{len(panel.spots)}    ' + plural(selected.total, 'death')
                  + '    ' + CAUSES[kind] + f' {selected.counts[kind]:,}')


def closeup(view, panel):
    spot = panel.selected
    art = panel.art
    frame = art.details[spot.room].convert('RGBA')
    for other in reversed(panel.spots):
        if other.room == spot.room:
            marker(frame, art.position(other, True), other.total, panel.spots[0].total, True)
    view.draw.rectangle((ROOM_X - 1, ROOM_Y - 1, ROOM_X + CLOSEUP[0], ROOM_Y + CLOSEUP[1]),
                        outline=c('#626262'))
    view.image.paste(frame, (ROOM_X, ROOM_Y))
    x, y = art.position(spot, True)
    cursor(view, ROOM_X + x, ROOM_Y + y, 8)
    view.text('At this spot', 402, 78, view.gold, width=122)
    view.text(f'{spot.total:,}', 402, 111, view.gold, width=117, scale=2)
    view.text('death' if spot.total == 1 else 'deaths', 402, 137, view.white)
    view.draw.line((340, 153, 464, 153), fill=c('#626262'))
    kinds = by_frequency(spot.counts)
    items = [(CAUSES[k], spot.counts[k]) for k in kinds]
    if len(items) > 3:
        items = [*items[:2], ('Other', sum(n for _, n in items[2:]))]
    for i, (name, n) in enumerate(items):
        y = 171 + i * 25
        if not i % 2:
            view.draw.rectangle((339, y - 11, 464, y + 11), fill=c('#1c1c1c'))
        width = view.text(f'{n:,}', 460, y, view.white, 'right', 48)
        view.text(name, 343, y, view.muted, 'left', 111 - width)
    view.text(f'Spot {panel.index + 1} of {len(panel.spots)}', 402, 251, view.muted, width=122)
    if view.page.focus == 'practice':
        practice_hint(view, panel)
    else:
        view.hint('Last footing when known.' if view.page.origins else 'Position at the moment of death.')


def draw_deaths(view, panel):
    if view.page.pending is not None:
        view.title('Deaths')
        view.message('Preparing the map...' if panel.level else 'Reading causes...')
        return
    if panel.report.error:
        view.title('Deaths')
        view.message(panel.report.error)
        view.button('retry', 'Try again')
        return
    if panel.screen == 'levels':
        levels(view, panel)
    elif panel.screen == 'causes':
        causes(view, panel)
    else:
        if 'practice' in view.boxes:
            view.title(f'Level {panel.level}  /  Deaths', center=197, radius=112)
            view.button('practice', 'Practice')
        else:
            view.title(f'Level {panel.level}    /    Deaths', radius=160)
        if panel.screen == 'map':
            overview(view, panel)
        else:
            closeup(view, panel)
    for key, direction in (('previous', -1), ('next', 1)):
        if key in view.boxes:
            view.arrow_button(key, direction)
    if 'origin' in view.boxes:
        view.cycle_button('origin', 'Origin' if view.page.origins else 'Impact')
    else:
        view.diamond(57, 309, view.gold, 3)
        view.text(MODES[view.page.mode], 71, 309, view.muted, 'left', 131)
    if 'cause' in view.boxes:
        view.button('cause', '')
        ink = view.gold if view.page.focus == 'cause' else view.white
        view.text(CAUSES.get(panel.cause, 'All causes'), 282, 309, ink, width=128)
        view.draw.polygon(((349, 307), (357, 307), (353, 312)), fill=ink)
