"""Browse a paused recording without moving its camera or mixing preview audio."""

from bisect import bisect_left

from PIL import Image

from pop2 import menu_theme
from pop2.campaign_timer import format_time
from pop2.ghost_markers import symbol
from pop2.ghost_preview import Thumbnail
from pop2.hall_view import CLOSE, NEXT, PANEL, PREV, HallView
from pop2.menu_theme import c
from pop2.preferences import REPLAY_MARKERS, remember
from pop2.render_opening import ROOM_ORIGIN_X, VIEWPORT_HEIGHT, VIEWPORT_WIDTH


ROWS = 5


class HighlightMenu:
    def __init__(self, viewer):
        self.resume = viewer.playing
        self.autoplay = False
        self.has_story = bool(viewer.stories)
        viewer.playing = viewer.dragging = False
        viewer.near_bar = False
        viewer.last = None
        viewer.preview.hide()
        viewer.sync_sound()
        self.update_picture(viewer)
        self.only_bookmarks = False
        self.refresh(viewer)

    def update_picture(self, viewer):
        self.background = Image.new('RGBA', (VIEWPORT_WIDTH, VIEWPORT_HEIGHT), 'black')
        self.current = None
        if viewer.result and not viewer.error:
            self.background.alpha_composite(viewer.result[0], (ROOM_ORIGIN_X, 0))
            self.current = Thumbnail(viewer.result[0])

    def refresh(self, viewer):
        data = viewer.highlights
        if not data.bookmarks.points:
            self.only_bookmarks = False
        if self.only_bookmarks:
            self.rows = [m for m in data.moments if m.kind == 'bookmark']
        else:
            # Keep the ship, pickups and close calls reachable in a quiet
            # first run. Level exits need no extra icons on the bar.
            chapters = [c.moment for c in data.clips if c.moment.kind in ('life', 'sword', 'danger')
                        or c.moment.kind == 'end' and len(data.events) == 1]
            self.rows = sorted([*data.moments, *chapters], key=lambda m: m.tick)
        self.pages = (len(self.rows) + ROWS - 1) // ROWS
        index = bisect_left(self.rows, viewer.tick, key=lambda mark: mark.tick)
        self.page = min(index // ROWS, self.pages - 1)
        self.has_bookmarks = bool(data.bookmarks.points)

    @property
    def visible(self):
        return self.rows[self.page * ROWS:(self.page + 1) * ROWS]

    @property
    def controls(self):
        items = {'reel': (48, 66, 219, 97), 'bookmark': (227, 66, 389, 97), 'tools': (397, 66, 464, 97)}
        for i in range(len(self.visible)):
            y = 106 + i * 30
            items[i] = (48, y, 277, y + 27)
        if self.page:
            items['prev'] = PREV
        if self.page + 1 < self.pages:
            items['next'] = NEXT
        if self.has_bookmarks:
            items['favorites'] = (189, 294, 337, 325)
        if self.has_story:
            items['cutscenes'] = (158, 33, 299, 59)
        items['markers'] = (306, 33, 464, 59)
        items['back'] = CLOSE
        return items

    def close(self, page, *, resume=True):
        viewer = page.ghost.viewer
        viewer.preview.hide()
        viewer.panel = None
        viewer.playing = self.resume and resume
        viewer.last = None
        viewer.sync_sound()
        page.focus = 'play'
        return 'changed'

    def focus(self, page, target):
        if target is None or target == page.focus:
            return False
        page.focus = target
        viewer = page.ghost.viewer
        viewer.notice = ''
        if isinstance(target, int):
            mark = self.visible[target]
            viewer.preview_moment(256, mark, mark.label)
        else:
            viewer.preview.hide()
        return True

    def locate(self, page, moment):
        """A crowded marker opens on its leading moment, with its neighbours accessible."""
        self.autoplay = True
        self.page, index = divmod(self.rows.index(moment), ROWS)
        self.focus(page, index)

    def turn(self, page, delta):
        if not 0 <= self.page + delta < self.pages:
            return False
        self.page += delta
        page.ghost.viewer.preview.hide()
        arrow = 'next' if delta > 0 else 'prev'
        page.focus = arrow if arrow in self.controls else 'reel'
        return True

    def key(self, page, key, backwards):
        if key.lower() in ('p', 'e'):
            return page.ghost.tool(page, key.lower(), exact=backwards)
        if key.lower() == 'h':
            return self.close(page)
        if key.lower() == 'b':
            page.focus = 'bookmark'
            return self.activate(page)
        if key in ('Return', 'KP_Enter', 'space'):
            return self.activate(page)
        if key in ('Home', 'End', 'Prior', 'Next'):
            self.turn(page, {'Home': -self.page, 'End': self.pages - 1 - self.page,
                             'Prior': -1, 'Next': 1}[key])
        elif key in ('Tab', 'Up', 'Down', 'Left', 'Right'):
            items = list(self.controls)
            step = -1 if key in ('Up', 'Left') or key == 'Tab' and backwards else 1
            self.focus(page, items[(items.index(page.focus) + step) % len(items)])
        return 'changed'

    def activate(self, page, *, step=1, x=None):
        key = page.focus
        viewer = page.ghost.viewer
        viewer.preview.hide()
        if key == 'back':
            return self.close(page)
        if key == 'tools':
            return page.ghost.tool(page, 'tools')
        if key == 'reel':
            self.close(page, resume=False)
            viewer.watch_highlights()
        elif key == 'bookmark':
            viewer.bookmark()
            self.refresh(viewer)
        elif key == 'cutscenes':
            viewer.toggle_cutscenes()
        elif key == 'markers':
            modes = tuple(REPLAY_MARKERS)
            viewer.markers = modes[(modes.index(viewer.markers) + step) % len(modes)]
            remember(replay_markers=viewer.markers)
        elif key == 'favorites':
            self.only_bookmarks = not self.only_bookmarks
            self.refresh(viewer)
        elif key in ('prev', 'next'):
            self.turn(page, 1 if key == 'next' else -1)
        elif isinstance(key, int):
            self.close(page, resume=False)
            viewer.show_moment(self.visible[key], play=self.autoplay)
        return 'changed'


def hint(viewer, focus):
    data = viewer.highlights
    if viewer.notice:
        return viewer.notice
    if isinstance(focus, int):
        mark = viewer.panel.visible[focus]
        if mark.span:
            return 'Largest gain on this level.' if mark.kind == 'gain' else 'Largest loss on this level.'
        if mark.kind in ('gain', 'loss'):
            return 'Compared with your previous best run.'
        if mark.kind == 'best':
            return 'Your fastest time here up to this victory.'
        return 'Play this highlight.' if viewer.panel.autoplay else 'Jump to this moment and pause.'
    if data.bookmarks.error:
        return data.bookmarks.error
    if focus == 'bookmark':
        return ('Saved beside this replay.' if data.bookmarks.path else 'Kept only while watching this attempt.')
    if focus == 'cutscenes':
        return 'C turns scenes on or off in full replays.'
    if focus == 'tools':
        return 'P   Practice from here      E   Export clip'
    if focus == 'markers':
        return {'auto': 'Show when paused or near the bar.',
                'always': 'Keep symbols visible during playback.',
                'off': 'Hide symbols and keep the list.'}[viewer.markers]
    if focus == 'back':
        return 'Return to the same point in the replay.'
    if focus == 'favorites':
        return 'Show all moments.' if viewer.panel.only_bookmarks else 'Show just your bookmarks.'
    clips = f'{len(data.clips)} clips' if len(data.clips) != 1 else '1 clip'
    duration = sum(clip.stop - clip.start for clip in data.clips)
    return f'{clips} from the full replay   /   {format_time(duration).split(".")[0]}'


def draw_highlights(menu, font):
    page = menu.hall_page.speed
    viewer = page.ghost.viewer
    panel, data = viewer.panel, viewer.highlights
    if hasattr(panel, 'draw'):
        return panel.draw(menu, font)
    view = HallView(menu, panel.background, font)
    view.page = page
    if panel.has_story:
        view.title('Highlights', center=99, radius=53)
        view.button('cutscenes', 'Cutscenes  ' + ('On' if viewer.cutscenes else 'Off'))
    else:
        view.title('Highlights', center=172, radius=124)
    view.button('markers', 'Markers  ' + REPLAY_MARKERS[viewer.markers])
    view.button('reel', 'Watch highlights')
    view.button('bookmark', 'Remove bookmark' if viewer.tick in data.bookmarks.points else 'Add bookmark')
    view.button('tools', 'Tools')
    for i, mark in enumerate(panel.visible):
        left, top, right, bottom = view.boxes[i]
        chosen = page.focus == i
        view.draw.rectangle(view.boxes[i], fill=c('#303030' if chosen else '#1c1c1c'),
                            outline=view.gold if chosen else None)
        y = (top + bottom) // 2
        view.image.alpha_composite(symbol(mark.kind), (left + 7, y - 4))
        view.text(format_time(mark.elapsed), left + 22, y, view.gold if chosen else view.muted, 'left', 77)
        view.text(mark.label, right - 7, y, view.white, 'right', 125)

    preview = viewer.preview
    preview.dirty = False
    if isinstance(page.focus, int):
        mark = panel.visible[page.focus]
        levels, tick = mark.levels, mark.elapsed
        picture = preview.cache.get(preview.target.sample) if preview.target else None
    else:
        levels, tick = str(viewer.track.section_at(viewer.tick).number), viewer.elapsed
        picture = panel.current
    x, y = 292, 108
    rect = (x, y, x + 170, y + 122)
    view.draw.rectangle((x - 2, y - 2, x + 171, y + 123), fill='black', outline=c('#626262'))
    if picture is not None:
        view.image.alpha_composite(picture.small, (x, y))
        box = (x - ROOM_ORIGIN_X, y, x + 170 - ROOM_ORIGIN_X, y + 122)
        view.image.info['replay_preview'] = box, picture
    else:
        view.text('...' if preview.waiting else 'No preview', 377, 168, view.muted)
    view.text('Level ' + levels, x, 246, view.white, 'left', 78)
    view.text(format_time(tick), x + 170, 246, view.gold, 'right', 88)
    view.text(hint(viewer, page.focus), 256, 273, view.muted, width=412)
    if panel.pages > 1:
        view.text(f'{panel.page + 1}/{panel.pages}', 113, 309, view.white, width=64)
        if panel.page:
            view.arrow_button('prev', -1)
        if panel.page + 1 < panel.pages:
            view.arrow_button('next', 1)
    if panel.has_bookmarks:
        view.button('favorites', 'All moments' if panel.only_bookmarks else 'Bookmarks')
    view.button('back', 'Back')
    menu_theme.watermark(view.image, PANEL, avoid=(rect,))
    return view.image
