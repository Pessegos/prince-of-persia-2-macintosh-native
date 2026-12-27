"""Replay library navigation inside the Hall. Only explicit choices change a race."""

from dataclasses import dataclass, field

from pop2 import ghost_files, replay_files, unfinished
from pop2.current_run import CurrentRun
from pop2.hall_history import MAX_ENTRIES, Finish, recent
from pop2.replay_notes import Note, change_note, read_notes
from pop2.speedrun import COMMUNITY
from pop2.video_history import VideoHistory


@dataclass(frozen=True)
class FavoriteRow:
    index: int


@dataclass
class ReplayLibrary:
    view: str = ''
    tab: str = 'mine'
    page: int = 0
    rows: list = field(default_factory=list)
    selected: Finish | unfinished.Unfinished | None = None
    current: CurrentRun | None = None
    saved: list = field(default_factory=list)
    notes: dict = field(default_factory=dict)
    notes_error: bool = False
    notice: str = ''
    failed: bool = False
    videos: VideoHistory = field(default_factory=VideoHistory)

    TABS = ('mine', 'imported', 'unfinished', 'favorites')

    @property
    def private(self):
        return isinstance(self.selected, unfinished.Unfinished)

    def load(self, hall, *, preview=False):
        # Only the library needs the full list. Refresh it on every visit.
        self.saved = unfinished.saved(hall.path, first_only=preview)
        try:
            self.notes = read_notes(hall.path)
            self.notes_error = False
        except (OSError, ValueError):
            self.notes_error = True

    def note(self, finish):
        if isinstance(finish, unfinished.Unfinished):
            return finish.note
        return self.notes.get(finish.key, Note())

    def name(self, finish):
        return self.note(finish).title or finish.name

    def message(self, value='', *, failed=False):
        self.notice, self.failed = value, failed
        return 'changed'

    @property
    def pages(self):
        return max(1, (len(self.rows) + MAX_ENTRIES - 1) // MAX_ENTRIES)

    @property
    def visible(self):
        start = self.page * MAX_ENTRIES
        return self.rows[start:start + MAX_ENTRIES]

    @staticmethod
    def own(hall):
        return [f for f in hall.newest if f.key in hall.speed.ghost.ids]

    def open(self, hall):
        self.load(hall)
        if self.tab == 'mine' and not self.own(hall):
            if self.saved:
                self.tab = 'unfinished'
            elif hall.speed.imports:
                self.tab = 'imported'
        return self.show(hall, self.tab)

    def show(self, hall, tab, index=0):
        self.view, self.tab, self.selected = 'list', tab, None
        if tab == 'favorites':
            rows = self.own(hall) + hall.speed.imports + self.saved
            self.rows = sorted((f for f in reversed(rows) if self.note(f).favorite),
                               key=recorded_at, reverse=True)
        elif tab == 'unfinished':
            self.rows = self.saved
        else:
            self.rows = self.own(hall) if tab == 'mine' else hall.speed.imports
        self.page, hall.focus = divmod(min(index, max(0, len(self.rows) - 1)), MAX_ENTRIES)
        if not self.rows:
            hall.focus = 'current' if self.current else 'import'
        return self.message()

    def turn_page(self, hall, step):
        if self.view == 'exports':
            return self.videos.step(hall, -step)
        if self.view != 'list' or not self.rows or not 0 <= self.page + step < self.pages:
            return False
        self.page += step
        hall.focus = 0
        self.message()
        return True

    def detail(self, hall, finish):
        self.selected = finish
        self.view, hall.focus = 'detail', 'replay'
        return self.message()

    def controls(self, hall):
        if self.view == 'exports':
            return list(self.videos.controls)
        if self.view == 'current':
            items = ['watch_current']
            if self.current.completed:
                items.append('last_level')
            if self.current.death:
                items.append('last_death')
            return [*items, 'save_replay', 'back']
        if self.view == 'remove':
            return ['cancel', 'confirm']
        if self.view == 'levels':
            return ['compare', 'back'] if hall.can_compare else ['back']
        if self.view == 'detail':
            items = ['rename', 'favorite', 'replay', 'highlights']
            if self.private:
                return [*items, 'remove', 'back']
            if self.selected.ranked:
                items.append('ghost')
            items.append('levels')
            if hall.can_compare:
                items.append('compare')
            items.append('export')
            if self.selected.shared:
                items.append('remove')
            return [*items, 'back']
        items = ['current'] if self.current else []
        items.append('exports')
        items.extend(range(len(self.visible)))
        if self.page:
            items.append('prev')
        if self.page + 1 < self.pages:
            items.append('next')
        return [*items, 'import', 'back']

    def change(self, hall, finish, **values):
        try:
            if isinstance(finish, unfinished.Unfinished):
                updated = unfinished.change_note(finish, hall.path, **values)
                self.saved[self.saved.index(finish)] = updated
                self.rows[self.rows.index(finish)] = updated
                if self.selected == finish:
                    self.selected = updated
                return True
            self.notes = change_note(finish, hall.path, **values)
            self.notes_error = False
            return True
        except ghost_files.FILE_ERRORS:
            self.message('Could not save your library changes.', failed=True)
            return False

    def favorite(self, hall, finish):
        enabled = not self.note(finish).favorite
        if self.change(hall, finish, favorite=enabled):
            if self.view == 'list' and self.tab == 'favorites':
                self.show(hall, self.tab, self.rows.index(finish))
            self.message('Added to Favorites.' if enabled else 'Removed from Favorites.')
        return 'changed'

    def finish_name(self, hall, *, save):
        if save and not self.change(hall, self.selected, title=hall.draft.strip()):
            hall.error = self.notice
            return 'changed'
        hall.keyboard, hall.selected_name, hall.error = False, False, ''
        hall.draft, hall.caret = self.previous_name
        self.view, hall.focus = 'detail', 'rename'
        return self.message('Local name saved.' if save else '')

    def back(self, hall):
        if self.view == 'rename':
            return self.finish_name(hall, save=False)
        if self.view == 'exports' and self.videos.back(hall):
            return 'changed'
        if self.view in ('current', 'exports'):
            self.view, hall.focus = 'list', self.view
        elif self.view in ('remove', 'levels'):
            hall.focus = 'remove' if self.view == 'remove' else 'levels'
            self.view = 'detail'
        elif self.view == 'detail':
            return self.show(hall, self.tab, self.rows.index(self.selected))
        else:
            self.view, hall.focus = '', 'replays'
        return self.message()

    def watch(self, hall, item, *, highlights=False):
        if not isinstance(item, unfinished.Unfinished):
            return hall.watch_finish(item, highlights=highlights)
        ghost = hall.speed.ghost
        try:
            track = unfinished.read(item, ghost.resources, hall.path)
        except ghost_files.FILE_ERRORS:
            return self.message('Cannot open this unfinished replay.', failed=True)
        return ghost.watch(hall.speed, track, saved=item, highlights=highlights)

    def current_action(self, hall, key):
        live, ghost = self.current, hall.speed.ghost
        if key == 'save_replay':
            try:
                info, new = unfinished.save(live, ghost.resources, hall.path)
            except ghost_files.FILE_ERRORS:
                return self.message('Could not save this replay.', failed=True)
            self.saved = [info, *(f for f in self.saved if f.key != info.key)]
            self.saved.sort(key=recorded_at, reverse=True)
            self.show(hall, 'unfinished', self.saved.index(info))
            self.detail(hall, info)
            return self.message('Saved in Unfinished.' if new else 'Already in Unfinished.')
        if key == 'watch_current':
            return ghost.watch(hall.speed, live.replay, ending=live.ending)
        if key == 'last_level' and live.completed:
            return ghost.watch(hall.speed, live.last_level(), ending='end')
        if key == 'last_death' and live.death:
            return ghost.watch(hall.speed, live.last_death(), ending='death')
        return 'changed'

    def receive(self, hall, path):
        try:
            finish, new = replay_files.import_replay(path, hall.speed.ghost.resources, hall.path)
        except replay_files.PrivateRecording:
            return self.message('Use Export in the original Hall first.', failed=True)
        except ghost_files.FILE_ERRORS:
            return self.message('Cannot import. Check file and version.', failed=True)
        hall.speed.imports = recent([f for f in hall.speed.imports if f.key != finish.key] + [finish])
        hall.speed.ghost.ids.add(finish.key)
        self.show(hall, 'imported', hall.speed.imports.index(finish))
        self.detail(hall, finish)
        self.message('Imported. Your scores are unchanged.' if new else 'Already in your library.')
        return self.refresh_community(hall)

    @staticmethod
    def refresh_community(hall):
        if hall.speed.clock.choice == COMMUNITY:
            hall.speed.clock.refresh(hall.history)
            return 'refresh_ultimate'
        return 'changed'

    def send(self, hall, path):
        try:
            replay_files.export_replay(self.selected or hall.detail, path, hall.speed.ghost.resources, hall.path)
        except replay_files.ProtectedPath:
            return self.message('Choose a new .p2r outside the library.', failed=True)
        except ghost_files.FILE_ERRORS:
            return self.message('Could not export this replay.', failed=True)
        return self.message('Replay exported.')

    def remove(self, hall):
        finish = self.selected
        index = self.rows.index(finish)
        if self.private:
            try:
                complete = unfinished.remove(finish, hall.path)
            except ghost_files.FILE_ERRORS:
                self.back(hall)
                return self.message('Could not delete this replay.', failed=True)
            self.saved.remove(finish)
            self.show(hall, self.tab, index)
            if not complete:
                return self.message('Replay deleted. Bookmarks remain.', failed=True)
            return self.message('Replay deleted.')
        try:
            replay_files.remove_import(finish, hall.path)
        except ghost_files.FILE_ERRORS:
            self.back(hall)
            return self.message('Could not remove this copy.', failed=True)
        speed = hall.speed
        speed.imports = [f for f in speed.imports if f.key != finish.key]
        speed.ghost.ids.discard(finish.key)
        self.show(hall, self.tab, index)
        if speed.clock.choice == finish.key:
            speed.clock.choice, speed.clock.target = 'clock', None
            self.message('Copy removed. Target set to Clock only.')
            return 'speedrun_update'
        self.message('Library copy removed.')
        return self.refresh_community(hall)

    def key(self, hall, key, backwards):
        if key == 'Escape':
            return self.back(hall)
        if key in ('Return', 'KP_Enter', 'space'):
            return self.activate(hall)
        if self.view == 'exports' and key in ('Prior', 'Next'):
            self.videos.step(hall, 1 if key == 'Prior' else -1)
            return 'changed'
        if self.view == 'list':
            if key.lower() == 'c' and self.current:
                hall.focus = 'current'
                return self.activate(hall)
            if key in ('Left', 'Right'):
                i = self.TABS.index(self.tab) + (-1 if key == 'Left' else 1)
                return self.show(hall, self.TABS[i % len(self.TABS)])
            if key in ('Home', 'End', 'Prior', 'Next'):
                step = {'Home': -self.page, 'End': self.pages - 1 - self.page, 'Prior': -1, 'Next': 1}
                self.turn_page(hall, step[key])
                return 'changed'
            if key.lower() == 'f' and hall.focused_row is not None:
                return self.favorite(hall, self.visible[hall.focused_row])
        if self.view == 'detail':
            action = {'f': 'favorite', 'g': 'ghost', 'e': 'export', 'n': 'rename'}.get(key.lower())
            if action in hall.controls:
                hall.focus = action
                return self.activate(hall)
        if key in ('Tab', 'Up', 'Down', 'Left', 'Right'):
            hall.move(-1 if key in ('Up', 'Left') or key == 'Tab' and backwards else 1)
            self.message()
        return 'changed'

    def activate(self, hall):
        from pop2.hall_of_fame import ReplayRow

        key = hall.focus
        self.message()
        if key in ('back', 'cancel'):
            return self.back(hall)
        if self.view == 'exports':
            return self.videos.activate(hall)
        if self.view == 'current':
            return self.current_action(hall, key)
        if self.view == 'list':
            if key in self.TABS:
                return self.show(hall, key)
            if key == 'current' and self.current:
                self.view, hall.focus = 'current', 'watch_current'
            elif key == 'exports':
                self.view = 'exports'
                self.videos.open(hall)
            elif key in ('prev', 'next'):
                self.turn_page(hall, 1 if key == 'next' else -1)
            elif key == 'import':
                return 'replay_import'
            elif isinstance(key, int):
                return self.detail(hall, self.visible[key])
            elif isinstance(key, FavoriteRow):
                hall.focus = key.index
                return self.favorite(hall, self.visible[key.index])
            elif isinstance(key, ReplayRow):
                hall.focus = key.index
                return self.watch(hall, self.visible[key.index])
            return 'changed'
        if self.view == 'remove':
            return self.remove(hall) if key == 'confirm' else 'changed'
        if key == 'compare':
            return hall.speed.compare(self.selected, hall.history, prefer_imports=not self.selected.shared)
        if key == 'levels':
            self.view, hall.focus = 'levels', 'back'
        elif key == 'favorite':
            return self.favorite(hall, self.selected)
        elif key == 'rename':
            self.previous_name = hall.draft, hall.caret
            hall.draft = self.name(self.selected)
            hall.caret, hall.selected_name = len(hall.draft), True
            hall.lowercase = False
            self.view, hall.focus = 'rename', 'name'
        elif key == 'export':
            return 'replay_export'
        elif key == 'remove':
            self.view, hall.focus = 'remove', 'cancel'
        elif key == 'ghost':
            hall.speed.open(hall.history)
            return hall.speed.ghost.open(hall.speed, self.selected)
        elif key in ('replay', 'highlights'):
            return self.watch(hall, self.selected, highlights=key == 'highlights')
        return 'changed'


def recorded_at(item):
    return item.saved_at if isinstance(item, unfinished.Unfinished) else item.victory.finished_at
