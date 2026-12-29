"""Tools on the active replay. Leave playback, overlays and sound reversible."""

from bisect import bisect_right
from dataclasses import replace
import time

from PIL import Image

from pop2 import menu_theme, practice_points
from pop2.campaign_timer import format_time
from pop2.ghost_pictures import ReplayPictures, VIEW_ERRORS
from pop2.ghost_preview import Thumbnail
from pop2.hall_view import CLOSE, PANEL, HallView
from pop2.menu_theme import c
from pop2.render_opening import ROOM_ORIGIN_X, VIEWPORT_HEIGHT, VIEWPORT_WIDTH


def playable_picture(viewer, tick):
    point = practice_points.select(viewer.track, tick)
    if not point or point.number < 3:
        return point
    # Cave cuts can retain a small piece of the previous room. Carry only
    # the painter's scenery, never a sprite, HUD or comparison overlay.
    part = viewer.track.levels[point.number]
    index = bisect_right(part.ends, point.tick - part.start)
    try:
        reader = viewer
        if viewer.sample != (part, index):
            # Rewinding to the first room of an attempt needs no backdrop.
            if part.scenery_before(part.visit_at(point.tick - part.start)) is None:
                return point
            # A focused highlight or the last playable pose before impact
            # may differ from the current picture. Only the scenery matters
            # here, so skip warming a second copy of the replay's particles.
            reader = ReplayPictures(viewer.track, viewer.resources, ambience=False)
            reader.position = point.tick
            reader.picture()
        if reader.projection is not None:
            renderer = reader.projection.level_renderer
            if renderer.cavern_underlay is not None and renderer.rooms[point.room].retained_mask is not None:
                return replace(point, underlay=renderer.cavern_underlay.copy())
    except VIEW_ERRORS:
        pass  # An optional backdrop cannot prevent playing a valid state.
    return point


def open_tool(page, key, *, exact=False):
    viewer = page.ghost.viewer
    # A numbered row in the star menu previews a different picture without
    # seeking the player. Its shortcuts act on the highlighted moment.
    mark = viewer.panel.visible[page.focus] if viewer.panel and isinstance(page.focus, int) else None
    if key == 'p':
        target = viewer.practice_target(mark, exact=exact)
        if target and target.level_start:
            page.show_practice_from_replay()
            return 'changed'
        viewer.practice_point = None
        if target:
            viewer.practice_point = target.earlier or playable_picture(viewer, target.tick)
        if viewer.practice_point:
            return 'practice_exact' if exact else 'practice_here'
        viewer.notice = 'No practice data at this point.'
        viewer.notice_until = time.monotonic() + 3
    elif key == 'e':
        from pop2.clip_menu import ClipMenu

        viewer.panel = ClipMenu(page, mark=mark)
    else:
        viewer.panel = ToolsMenu(page)
    return 'changed'


class ToolPage:
    def __init__(self, page):
        viewer = page.ghost.viewer
        self.parent = viewer.panel
        self.previous = page.focus
        self.resume = viewer.playing
        viewer.playing = viewer.dragging = viewer.near_bar = False
        viewer.last = None
        viewer.notice = ''
        viewer.preview.hide()
        viewer.sync_sound()
        self.update_picture(viewer)

    def update_picture(self, viewer):
        self.background = Image.new('RGBA', (VIEWPORT_WIDTH, VIEWPORT_HEIGHT), 'black')
        self.current = None
        if viewer.result and not viewer.error:
            self.background.alpha_composite(viewer.result[0], (ROOM_ORIGIN_X, 0))
            self.current = Thumbnail(viewer.result[0])
        if self.parent:
            self.parent.update_picture(viewer)

    def close(self, page):
        viewer = page.ghost.viewer
        viewer.panel = self.parent
        viewer.playing = self.resume
        viewer.last = None
        viewer.notice = ''
        viewer.sync_sound()
        page.focus = self.previous if self.previous in viewer.controls else 'play'
        if self.parent and isinstance(page.focus, int):
            target, page.focus = page.focus, 'reel'
            self.parent.focus(page, target)
        return 'changed'

    def focus(self, page, target):
        if target is None or target == page.focus or target not in self.controls:
            return False
        page.focus = target
        page.ghost.viewer.notice = ''
        return True

    def turn(self, page, delta):
        keys = list(self.controls)
        return self.focus(page, keys[(keys.index(page.focus) + delta) % len(keys)])

    def key(self, page, key, backwards):
        if key in ('Return', 'KP_Enter', 'space'):
            return self.activate(page)
        if key in ('Tab', 'Up', 'Down', 'Left', 'Right'):
            step = -1 if key in ('Up', 'Left') or key == 'Tab' and backwards else 1
            self.turn(page, step)
        return 'changed'


class ToolsMenu(ToolPage):
    def __init__(self, page):
        super().__init__(page)
        viewer = page.ghost.viewer
        self.target = viewer.practice_target()
        self.point = self.target.point(viewer.track) if self.target else None
        self.setup = self.target and self.target.level_start
        page.focus = 'practice_here' if self.point or self.setup else 'export_clip'

    @property
    def controls(self):
        items = {}
        if self.point or self.setup:
            items['practice_here'] = (48, 225, 264, 257)
        items['export_clip'] = (274, 225, 464, 257)
        items['back'] = CLOSE
        return items

    def key(self, page, key, backwards):
        if key.lower() in ('p', 'e'):
            return open_tool(page, key.lower(), exact=backwards)
        return super().key(page, key, backwards)

    def activate(self, page, *, step=1, x=None):
        if page.focus == 'back':
            return self.close(page)
        return open_tool(page, 'p' if page.focus == 'practice_here' else 'e')

    def draw(self, menu, font):
        page = menu.hall_page.speed
        viewer = page.ghost.viewer
        view = HallView(menu, self.background, font)
        view.page = page
        view.title('Replay tools')
        x, y = 55, 74
        rect = (x - 2, y - 2, x + 191, y + 137)
        view.draw.rectangle(rect, fill='black', outline=c('#626262'))
        if self.current:
            view.image.alpha_composite(self.current.fit((190, 136)), (x, y))
            view.image.info['replay_preview'] = (x - ROOM_ORIGIN_X, y, x + 190 - ROOM_ORIGIN_X, y + 136), self.current
        level = viewer.track.section_at(viewer.tick).number
        view.text(f'Level {level}', 362, 93, view.white)
        view.text(format_time(viewer.tick), 362, 126, view.gold, width=184, scale=2)
        view.diamond(362, 154, view.gold, 3)
        if self.point or self.setup:
            view.button('practice_here', 'Practice level' if self.setup else 'Practice from here')
            note = ('Level setup' if self.setup else 'Before the fall' if self.target.before_fall else
                    'Ready to practise' if viewer.tick - self.point.tick < 6 else
                    'Before the impact' if viewer.death_targets is not None else 'Last playable frame')
            view.text(note, 362, 181, view.muted, width=197)
        else:
            view.text('No practice data', 362, 181, view.muted, width=197)
            view.text('Practice from here', 156, 241, view.muted)
        view.button('export_clip', 'Export clip')
        hint = {'practice_here': 'Choose a starting level.' if self.setup else 'Play now. Alt-N to return.',
                'export_clip': 'Trim the video with game sounds.',
                'back': 'Return to highlights.'}[page.focus]
        view.text(viewer.notice or hint, 256, 275, view.muted, width=410)
        if self.target and self.target.before_fall and viewer.practice_target(exact=True):
            hint = 'P  Level' if self.setup else 'P  Before fall'
            shortcuts = f'{hint}    Shift-P exact   E  Export'
        else:
            shortcuts = 'P   Practice      E   Export'
        view.text(shortcuts, 51, 309, view.gold, 'left', 278)
        view.button('back', 'Back')
        menu_theme.watermark(view.image, PANEL, avoid=(rect,))
        return view.image
