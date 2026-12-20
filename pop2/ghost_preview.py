"""On-demand thumbnails for the replay bar. Only the picture reader runs off the UI thread."""

from bisect import bisect_right
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

from PIL import Image

from pop2.campaign_timer import format_time
from pop2.ghost_pictures import VIEW_ERRORS, ReplayPictures
from pop2.menu_theme import c


SIZE = (170, 122)
CACHE_SIZE = 48  # Less than 4 MiB of RGBA thumbnails, independent of run length.
SWEEP_DISTANCE = SIZE[0] // 4


class Point(NamedTuple):
    x: int
    tick: int
    level: int
    room: int
    sample: int


def thumbnail(reader, tick):
    reader.position = tick
    frame, _, _ = reader.picture()
    return frame.resize(SIZE, Image.Resampling.LANCZOS)


class SeekPreview:
    """Keep the live pointer, the single outstanding read and the last displayed pose separate."""

    def __init__(self, track, resources):
        self.reader = ReplayPictures(track, resources)
        self.worker = self.job = None
        self.cache = OrderedDict()
        self.target = self.reading = self.shown = None
        self.dirty = False

    def hide(self):
        changed = self.target is not None
        self.target = self.reading = self.shown = None
        self.dirty = False
        return changed

    def close(self):
        self.hide()
        if self.worker is not None:
            self.worker.shutdown(wait=False, cancel_futures=True)
        self.worker = self.job = self.reader = None
        self.cache.clear()

    def move(self, x, tick):
        # The end of the bar shows the last pose with the full elapsed time.
        at = min(tick, self.reader.total - 1)
        part = self.reader.track.section_at(at)
        local = at - part.start
        sample = part.start + part.ends[bisect_right(part.ends, local)]
        point = Point(round(x), tick, part.number, part.visit_at(local).room, sample)
        if point == self.target:
            return False
        # A jump to a different part of the bar should show its time immediately.
        if self.shown and abs(point.x - self.shown.x) > SWEEP_DISTANCE:
            self.shown = None
        if self.reading and abs(point.x - self.reading.x) > SWEEP_DISTANCE:
            self.reading = None
        self.target = point
        self.dirty = True
        self.poll()
        return True

    @property
    def waiting(self):
        return self.target is not None and self.target.sample not in self.cache

    def show(self, point, image):
        self.cache[point.sample] = image
        if len(self.cache) > CACHE_SIZE:
            self.cache.popitem(last=False)
        self.shown = point
        self.dirty = True

    def poll(self):
        """One running read, no queue. A sweep only needs the latest pointer position."""
        if self.job is not None and self.job.done():
            job, self.job = self.job, None
            # A jump, cache hit or pointer exit can invalidate a read in flight.
            if self.reading is not None:
                try:
                    picture = job.result()
                except VIEW_ERRORS + (MemoryError,):
                    picture = None  # The time and room are still available.
                self.show(self.reading, picture)
                self.reading = None
        if self.target is None:
            return
        if not self.waiting:
            self.cache.move_to_end(self.target.sample)
            self.shown = self.target
            self.reading = None
        elif self.job is None:
            try:
                if self.worker is None:
                    self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Replay preview')
                self.job = self.worker.submit(thumbnail, self.reader, self.target.tick)
                self.reading = self.target
            except (RuntimeError, OSError, MemoryError):
                self.show(self.target, None)

    def draw(self, image, draw, text, gold, white):
        # Show a completed picture together with its own time and marker while
        # the card follows the mouse. The final request always gets its turn.
        point = self.shown or self.target
        if point is None:
            return
        self.dirty = False
        picture = self.cache.get(point.sample)
        width, height = SIZE
        # The caption stays put as the image arrives. Leave a margin inside
        # both cropped edges of the playfield, even at the ends of the run.
        left = max(6, min(self.target.x - width // 2, 506 - width))
        right = left + width
        bottom = 351
        top = bottom - 19 - (height + 1 if picture is not None else 0)
        draw.rectangle((left - 3, top - 3, right + 2, bottom + 1), fill='black')
        draw.rectangle((left - 2, top - 2, right + 1, bottom), fill=c('#1c1c1c'), outline=gold)
        if picture is not None:
            image.alpha_composite(picture, (left, top))
        text(f'L{point.level} R{point.room + 1}', left + 38, bottom - 10, white, 72)
        text(format_time(point.tick), right - 46, bottom - 10, gold, 88)
        base = max(8, min(503, point.x))
        draw.polygon(((base - 5, 352), (base + 5, 352), (point.x, 359)), fill='black')
        draw.polygon(((base - 3, 352), (base + 3, 352), (point.x, 357)), fill=gold)
