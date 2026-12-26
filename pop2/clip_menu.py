"""Trim a short local video without seeking or resuming the original viewer."""

from bisect import bisect_left, bisect_right
from pathlib import Path
from types import SimpleNamespace
import time

from pop2 import menu_theme
from pop2.campaign_timer import TICKS_PER_SECOND, format_time
from pop2.clip_audio import MAX_SECONDS, MAX_TICKS, preview_sound
from pop2.clip_video import Clip, Export, clean_frame
from pop2.ghost_highlights import clip_for
from pop2.ghost_pictures import ReplayPictures, VIEW_ERRORS
from pop2.ghost_preview import SeekPreview
from pop2.ghost_tools import ToolPage
from pop2.hall_view import CLOSE, PANEL, HallView
from pop2.menu_theme import c
from pop2.render_opening import ROOM_ORIGIN_X


BAR = (48, 233, 464, 252)
_CONTROLS = {
    'preview_clip': (48, 294, 180, 325), 'save_clip': (189, 294, 337, 325), 'back': CLOSE,
    'start': (80, 196, 218, 224), 'stop': (294, 196, 432, 224),
    'reset_trim': (361, 33, 464, 59),
}
_EDGES = {'start_less': (48, 196, 74, 224), 'start_more': (224, 196, 250, 224),
          'stop_less': (262, 196, 288, 224), 'stop_more': (438, 196, 464, 224)}


def suggestion(viewer, mark=None):
    """The reel owns its exact range. Keep a short death, including its impact."""
    track, tick = viewer.track, viewer.tick
    if mark:
        clip = clip_for(mark, track.levels[mark.level])
        return clip.start, clip.stop
    if viewer.reel:
        clip = viewer.reel.clip
        return clip.start, clip.stop
    if viewer.highlights.events[-1].kind == 'death' and track.ticks <= 12 * TICKS_PER_SECOND:
        return 0, track.ticks
    if viewer.selected:
        mark = viewer.selected
        clip = clip_for(mark, track.levels[mark.level])
        return clip.start, clip.stop
    for clip in viewer.highlights.clips:
        if clip.start <= tick < clip.stop:
            return clip.start, clip.stop
    stop = min(track.ticks, tick + 3 * TICKS_PER_SECOND)
    start = max(0, stop - 9 * TICKS_PER_SECOND)
    return start, min(track.ticks, start + 9 * TICKS_PER_SECOND)


class ClipMenu(ToolPage):
    def __init__(self, page, *, mark=None):
        self.viewer = page.ghost.viewer
        self.track = self.viewer.track
        self.job = self.play = None
        self.message = ''
        self.previews = {edge: SeekPreview(self.track, self.viewer.resources) for edge in ('start', 'stop')}
        self.original = suggestion(self.viewer, mark)
        self.start, self.stop = self.original
        self.edge = 'start'
        self.percent = 0
        super().__init__(page)
        self.window()
        page.focus = 'preview_clip'

    def window(self):
        middle = (self.start + self.stop) // 2
        self.left = max(0, min(self.track.ticks - MAX_TICKS, middle - MAX_TICKS // 2))
        self.right = min(self.track.ticks, self.left + MAX_TICKS)

    def update_picture(self, viewer):
        super().update_picture(viewer)
        for preview in self.previews.values():
            preview.reset(self.track, viewer.resources, None, ambience=viewer.ambience)
        self.update_previews()

    def update_previews(self):
        self.previews['start'].move(148, self.start)
        self.previews['stop'].move(362, self.stop - 1)

    @property
    def controls(self):
        if self.job:
            return {'back': CLOSE}
        if self.play:
            return {'back': (171, 365, 341, 383)}
        # Include the outside half of both handles. Menu bounds exclude
        # their right edge, even when the final pixel is still visible.
        return {**_CONTROLS, **_EDGES, 'trim': (BAR[0] - 4, BAR[1], BAR[2] + 5, BAR[3])}

    @property
    def waiting(self):
        return bool(self.job or self.play or any(p.waiting or p.dirty for p in self.previews.values()))

    def poll(self, page):
        if self.job:
            if not self.job.worker.is_alive():
                self.message = self.job.status or 'Could not save this clip.'
                self.job = None
                page.focus = 'save_clip'
                return True
            previous, self.percent = self.percent, self.job.progress
            return previous != self.percent
        if self.play:
            if self.play.started is None:
                return True
            tick = self.play.first + int((time.perf_counter() - self.play.started) * TICKS_PER_SECOND)
            if tick >= self.stop:
                self.stop_preview(page)
            else:
                self.play.reader.position = tick
            return True
        for preview in self.previews.values():
            preview.poll()
        return any(p.dirty for p in self.previews.values())

    def start_preview(self, page):
        self.viewer.dragging = False
        self.viewer.sync_sound(stop=True)
        first = self.play.reader.tick if self.play else self.start
        self.stop_sound()
        reader = ReplayPictures(self.track, self.viewer.resources, ambience=self.viewer.ambience)
        reader.position = first
        self.play = SimpleNamespace(reader=reader, first=first, started=None, channel=None)
        page.focus = 'back'

    def stop_sound(self):
        if self.play and self.play.channel is not None:
            self.play.channel.stop()
            self.play.channel = None

    def stop_preview(self, page):
        self.stop_sound()
        self.play = None
        page.focus = 'preview_clip'

    def export(self, page, destination):
        self.viewer.dragging = False
        clip = Clip(self.track, self.viewer.resources, self.start, self.stop, self.viewer.ambience)
        try:
            self.job = Export(clip, Path(destination))
        except (RuntimeError, OSError):
            self.message = 'Could not start the export.'
            return
        self.percent = 0
        page.focus = 'back'

    def dispose(self):
        self.viewer.dragging = False
        self.stop_sound()
        if self.job:
            self.job.cancelled.set()
        for preview in self.previews.values():
            preview.close()

    def close(self, page):
        if self.job:
            self.job.cancelled.set()
            return 'changed'
        if self.play:
            self.stop_preview(page)
            return 'changed'
        self.dispose()
        return super().close(page)

    def set_edge(self, edge, tick):
        if edge == 'start':
            self.start = max(0, self.stop - MAX_TICKS, min(self.stop - 1, tick))
        else:
            self.stop = min(self.track.ticks, self.start + MAX_TICKS, max(self.start + 1, tick))
        self.message = ''
        self.edge = edge
        if self.start < self.left or self.stop > self.right:
            self.window()
        self.update_previews()

    def nudge(self, edge, direction):
        track = self.track
        at = getattr(self, edge)
        # Work in actual frame boundaries, including the 5/6 tick transition.
        tick = at - 1 if direction < 0 else at
        if 0 <= tick < track.ticks:
            part = track.section_at(tick)
            local = at - part.start
            if direction < 0:
                index = bisect_left(part.ends, local)
                chosen = part.ends[index - 1] if index else 0
            else:
                chosen = part.ends[bisect_right(part.ends, local)]
            self.set_edge(edge, part.start + chosen)

    def drag(self, x, *, begin=False):
        ratio = max(0, min(1, (x - BAR[0]) / (BAR[2] - BAR[0])))
        tick = round(self.left + (self.right - self.left) * ratio)
        if begin:
            self.edge = 'start' if tick <= (self.start + self.stop) / 2 else 'stop'
            self.viewer.dragging = True
        self.set_edge(self.edge, tick)

    def turn(self, page, delta):
        if self.job or self.play:
            return False
        self.set_edge(self.edge, getattr(self, self.edge) + delta * TICKS_PER_SECOND)
        return True

    def key(self, page, key, backwards):
        if self.job or self.play:
            if key in ('Return', 'KP_Enter', 'space'):
                return self.close(page)
            return 'changed'
        if key == 'space':
            self.start_preview(page)
        elif key.lower() == 'r':
            self.reset()
        elif key in ('Return', 'KP_Enter'):
            return self.activate(page)
        elif key in ('Prior', 'Next'):
            self.turn(page, -1 if key == 'Prior' else 1)
        elif key in ('Left', 'Right') and page.focus in ('start', 'stop'):
            self.nudge(page.focus, -1 if key == 'Left' else 1)
        elif key in ('Tab', 'Up', 'Down', 'Left', 'Right'):
            items = list(_CONTROLS)
            delta = -1 if key in ('Up', 'Left') or key == 'Tab' and backwards else 1
            index = items.index(page.focus) if page.focus in items else items.index(self.edge)
            self.focus(page, items[(index + delta) % len(items)])
        return 'changed'

    def focus(self, page, target):
        if target in ('start', 'stop'):
            self.edge = target
        return super().focus(page, target)

    def reset(self):
        self.start, self.stop = self.original
        self.window()
        self.update_previews()
        self.message = ''

    def activate(self, page, *, step=1, x=None):
        key = page.focus
        if key == 'back':
            return self.close(page)
        if key == 'save_clip':
            return 'save_clip'
        if key == 'preview_clip':
            self.start_preview(page)
        elif key == 'trim' and x is not None:
            self.drag(x, begin=True)
        elif key in _EDGES:
            self.nudge(key.split('_')[0], -1 if key.endswith('less') else 1)
        elif key == 'reset_trim':
            self.reset()
        return 'changed'

    def draw(self, menu, font):
        page = menu.hall_page.speed
        if self.play:
            try:
                if self.play.reader.ambience != self.viewer.ambience:
                    self.start_preview(page)
                reader = self.play.reader
                frame = clean_frame(reader, reader.tick).convert('RGBA')
                if self.play.started is None:
                    # The first room may take longer to load than a short
                    # clip lasts. Start sound and clock only once it's ready.
                    if self.viewer.sound:
                        try:
                            self.play.channel = preview_sound(self.track, self.play.first, self.stop,
                                                              self.viewer.sound, self.viewer.ambience)
                        except VIEW_ERRORS + (OSError, MemoryError):
                            self.message = 'Sound preview unavailable.'
                    self.play.started = time.perf_counter()
                label = font.text('Stop preview', c('#f4d873'))
                frame.alpha_composite(label, (256 - label.width // 2, 368))
                return frame
            except VIEW_ERRORS:
                self.stop_preview(page)
                self.message = 'Frame unavailable. Adjust the clip.'
        view = HallView(menu, self.background, font)
        view.page = page
        view.title('Export clip', radius=95)
        view.text(format_time(self.stop - self.start), 98, 46, view.gold, width=100)
        if not self.job:
            view.button('reset_trim', 'Reset')
        focus = page.focus
        boxes = []
        for edge, label, x in (('start', 'Start', 64), ('stop', 'End', 278)):
            preview = self.previews[edge]
            preview.dirty = False
            picture = preview.cache.get(preview.target.sample)
            selected = edge == self.edge
            box = (x - 2, 66, x + 171, 191)
            boxes.append(box)
            view.draw.rectangle(box, fill='black', outline=view.gold if selected else c('#626262'))
            if picture is not None:
                view.image.alpha_composite(picture.small, (x, 68))
                rect = (x - ROOM_ORIGIN_X, 68, x - ROOM_ORIGIN_X + 170, 190)
                key = 'replay_preview_end' if 'replay_preview' in view.image.info else 'replay_preview'
                view.image.info[key] = rect, picture
            else:
                view.text('...' if preview.waiting else 'No preview', x + 85, 130, view.muted)
            if not self.job:
                view.button(edge, '')
                view.arrow_button(edge + '_less', -1)
                view.arrow_button(edge + '_more', 1)
            view.text(label + '  ' + format_time(getattr(self, edge)), x + 85, 210,
                      view.gold if selected else view.white, width=130)

        if self.job:
            view.draw.rectangle((48, 239, 464, 247), fill=c('#303030'))
            view.draw.rectangle((48, 239, 48 + round(416 * self.percent / 100), 247), fill=view.gold)
            status = 'Cancelling...' if self.job.cancelled.is_set() else f'Exporting   {self.percent}%'
            view.text(status, 256, 273, view.gold)
            view.button('back', 'Cancel')
        else:
            def at(tick):
                return BAR[0] + round((tick - self.left) / (self.right - self.left) * (BAR[2] - BAR[0]))

            left, right = at(self.start), at(self.stop)
            view.draw.rectangle((48, 240, 464, 245), fill=c('#626262'))
            view.draw.rectangle((left, 240, right, 245), fill=view.gold)
            for x, edge in ((left, 'start'), (right, 'stop')):
                ink = view.white if self.edge == edge else view.gold
                view.draw.rectangle((x - 2, 235, x + 2, 250), fill=ink)
            hint = ('Preview with game effects. No music.' if focus == 'preview_clip' else
                    'Save the game, life and sound effects.' if focus == 'save_clip' else
                    'Return without moving the replay.' if focus == 'back' else
                    'Restore the suggested clip.' if focus == 'reset_trim' else
                    f'Drag or use arrows. Up to {MAX_SECONDS} seconds.')
            view.text(self.message or self.viewer.notice or hint, 256, 273, view.muted, width=412)
            view.button('preview_clip', 'Preview')
            view.button('save_clip', 'Export')
            view.button('back', 'Back')
        menu_theme.watermark(view.image, PANEL, avoid=tuple(boxes))
        return view.image
