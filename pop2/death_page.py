"""Navigation and lazy loading for the two Deaths entry points."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from pop2.campaign_timer import CAMPAIGN_LEVELS
from pop2.death_map import Scenery, scenery
from pop2.death_report import DeathReport, by_frequency, read_deaths
from pop2.ghost_page import cycle


MAP_X, MAP_Y = 48, 86
ROOM_X, ROOM_Y = 48, 66
PER_PAGE = 7
# Drawing a cold level can take a second. Keep it off both Tk and the save queue.
_PREVIEWS = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Hall maps')


def load_map(request, path, mode, number, resources):
    report = request.result() if request else read_deaths(path, mode, number)
    art = None
    if number and not report.error and resources:
        try:
            art = scenery(resources.level(number))
        except (OSError, ValueError, KeyError, IndexError, MemoryError):
            pass  # Totals and causes still work without pictures.
    return report, art


@dataclass
class DeathPage:
    screen: str = 'levels'
    level: int | None = None
    summary: DeathReport | None = None
    report: DeathReport | None = None
    art: Scenery | None = None
    layer: object = None
    cause: str | None = None
    summary_cause: str | None = None
    source: str = ''
    offset: int = 0
    spots: list = field(default_factory=list)
    index: int = 0
    return_spot: tuple[int, str] | None = None
    unlinked: bool = False
    can_practise: bool = False

    def load(self, page, hall, level):
        self.level = level
        self.can_practise = not hall.speed.practicing
        self.screen = 'map' if level else 'levels'
        self.art, self.spots, self.index = None, [], 0
        page.focus = 'back'
        resources = hall.speed.ghost.resources
        if not hall.career_store and not resources:
            self.loaded(page, read_deaths(page.path(hall), page.mode, level), None)
            return 'changed'
        try:
            request = hall.career_store.death_snapshot(page.mode, level) if hall.career_store else None
            page.pending = _PREVIEWS.submit(load_map, request, page.path(hall), page.mode, level, resources)
        except RuntimeError:
            self.loaded(page, DeathReport(page.mode, level, error='Locations unavailable'), None)
            return 'changed'
        return 'read_statistics'

    def loaded(self, page, report, art):
        report.reconcile(page.profile)
        self.report, self.art = report, art
        if not self.level:
            self.summary = report
        if report.error:
            page.focus = 'back'
        elif self.level:
            self.refresh(page)
        else:
            page.focus = self.levels[0]

    @property
    def totals(self):
        return self.report.totals

    @property
    def total(self):
        counts = self.totals
        return counts[self.cause] if self.cause else counts.total()

    def level_count(self, number):
        row = self.summary.counts[number]
        return row[self.cause] if self.cause else row.total()

    @property
    def levels(self):
        return sorted(CAMPAIGN_LEVELS, key=lambda n: (-self.level_count(n), n))

    @property
    def causes(self):
        counts = self.totals
        if self.cause:
            counts.setdefault(self.cause, 0)
        return ['all', *by_frequency(counts)]

    @property
    def selected(self):
        return self.spots[self.index] if self.spots else None

    @property
    def controls(self):
        if self.report.error:
            return ['retry', 'back']
        if self.screen == 'levels':
            return [*self.levels, 'cause', 'back']
        if self.screen == 'causes':
            items = self.causes[self.offset:self.offset + PER_PAGE]
            if self.offset:
                items.append('previous')
            if self.offset + PER_PAGE < len(self.causes):
                items.append('next')
            return [*items, 'back']
        items = []
        if self.spots:
            items.append('spot')
            if len(self.spots) > 1:
                items.extend(('previous', 'next'))
        if self.can_practise:
            items.append('practice')
        return [*items, 'origin', 'cause', 'back']

    def select(self, index):
        self.index = index
        self.return_spot = None
        self.unlinked = False

    def refresh(self, page):
        self.layer = None
        self.spots = (self.report.hotspots(self.art.rooms, origins=page.origins, cause=self.cause)
                      if self.art else [])
        self.select(0)
        page.focus = 'spot' if self.spots else 'cause'
        if not self.spots:
            self.screen = 'map'

    def origin(self, page):
        old, position = self.selected, (self.index, self.screen)
        previous, missing = self.return_spot, self.unlinked
        page.origins = not page.origins
        self.refresh(page)
        if previous is not None:
            # Several ledges can share one landing. A second press goes
            # back to the exact spot until the player selects another.
            self.index = previous[0]
            if missing:
                self.screen = previous[1]
        elif old:
            self.return_spot = position
            self.index = max(range(len(self.spots)), key=lambda i: old.links[self.spots[i].cell], default=0)
            if not self.selected or not old.links[self.selected.cell]:
                self.unlinked = True
                self.screen = 'map'
        page.focus = 'origin'

    def nearby(self, x, y):
        """Use the nearest marker, including tiny adjacent tiles in narrow maps."""
        close = self.screen == 'close'
        nearest, distance = None, (16 if close else 9) ** 2
        x0, y0 = (ROOM_X, ROOM_Y) if close else (MAP_X, MAP_Y)
        for i, spot in enumerate(self.spots):
            if close and spot.room != self.selected.room:
                continue
            sx, sy = self.art.position(spot, close)
            d = (x - x0 - sx) ** 2 + (y - y0 - sy) ** 2
            if d < distance:
                nearest, distance = i, d
        return nearest

    def hover(self, target, x, y):
        if target == 'spot' and x is not None and y is not None:
            index = self.nearby(x, y)
            if index is not None and (index != self.index or self.unlinked):
                self.select(index)
                return True
        return False

    def turn(self, page, step):
        if self.report.error:
            return False
        if self.screen == 'levels':
            levels = self.levels
            page.focus = cycle(levels, page.focus, step * 7) if page.focus in levels else levels[0]
        elif self.screen == 'causes':
            last = (len(self.causes) - 1) // PER_PAGE * PER_PAGE
            self.offset = max(0, min(last, self.offset + step * PER_PAGE))
            page.focus = self.causes[self.offset]
        elif self.spots:
            self.select((self.index + step) % len(self.spots))
            if self.screen == 'map':
                page.focus = 'spot'
        else:
            return False
        return True

    def end(self, page, last):
        if self.report.error:
            return
        if self.screen == 'levels':
            page.focus = self.levels[-1 if last else 0]
        elif self.screen == 'causes':
            self.offset = (len(self.causes) - 1) // PER_PAGE * PER_PAGE if last else 0
            page.focus = self.causes[-1 if last else 0]
        elif self.spots:
            self.select(len(self.spots) - 1 if last else 0)

    def activate(self, page, hall, x=None, y=None):
        key = page.focus
        if key == 'retry':
            return self.load(page, hall, self.level)
        if key in ('previous', 'next'):
            self.turn(page, -1 if key == 'previous' else 1)
        elif key == 'practice':
            hall.speed.show_practice(level=self.level)
        elif key == 'origin':
            self.origin(page)
        elif key == 'cause':
            self.source, self.screen = self.screen, 'causes'
            page.focus = self.cause or 'all'
            self.offset = self.causes.index(page.focus) // PER_PAGE * PER_PAGE
        elif self.screen == 'causes':
            self.cause = None if key == 'all' else key
            if self.level:
                self.screen = 'map'
                self.refresh(page)
            else:
                self.screen = 'levels'
                page.focus = self.levels[0]
        elif self.screen == 'levels':
            self.summary_cause = self.cause
            # A cause with no records on this level must still be removable.
            return self.load(page, hall, key)
        elif key == 'spot':
            if x is not None and y is not None:
                index = self.nearby(x, y)
                if index is None:
                    return 'changed'
                if index != self.index or self.unlinked:
                    self.select(index)
            elif self.unlinked:
                self.select(self.index)
            if self.screen == 'map':
                self.screen, page.focus = 'close', 'back'
            elif x is None:
                self.back(page)
        return 'changed'

    def back(self, page):
        if self.screen == 'causes':
            self.screen, page.focus = self.source, 'cause'
        elif self.screen == 'close':
            self.screen, page.focus = 'map', 'spot'
        elif self.screen == 'map' and self.summary is not None:
            self.report, self.cause = self.summary, self.summary_cause
            self.screen, page.focus, self.level = 'levels', self.level, None
            self.spots, self.art, self.layer = [], None, None
        else:
            return False
        return True
