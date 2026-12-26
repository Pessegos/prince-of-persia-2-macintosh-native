"""Replay library navigation inside the Hall. Only explicit choices change a race."""

from dataclasses import dataclass, field

from pop2 import ghost_files, replay_files
from pop2.hall_history import MAX_ENTRIES, Finish, recent
from pop2.replay_notes import Note, change_note, read_notes
from pop2.speedrun import COMMUNITY


@dataclass(frozen=True)
class FavoriteRow:
    index: int


@dataclass
class ReplayLibrary:
    view: str = ''
    tab: str = 'mine'
    page: int = 0
    rows: list = field(default_factory=list)
    selected: Finish | None = None
    notes: dict = field(default_factory=dict)
    notes_error: bool = False
    notice: str = ''
    failed: bool = False

    TABS = ('mine', 'imported', 'favorites')

    def load(self, hall):
        try:
            self.notes = read_notes(hall.path)
            self.notes_error = False
        except (OSError, ValueError):
            self.notes_error = True

    def note(self, finish):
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
        if self.tab == 'mine' and not self.own(hall) and hall.speed.imports:
            self.tab = 'imported'
        return self.show(hall, self.tab)

    def show(self, hall, tab, index=0):
        self.view, self.tab, self.selected = 'list', tab, None
        if tab == 'favorites':
            both = self.own(hall) + hall.speed.imports
            self.rows = recent([f for f in both if self.note(f).favorite])
        else:
            self.rows = self.own(hall) if tab == 'mine' else hall.speed.imports
        self.page, hall.focus = divmod(min(index, max(0, len(self.rows) - 1)), MAX_ENTRIES)
        if not self.rows:
            hall.focus = 'import'
        return self.message()

    def turn_page(self, hall, step):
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
        if self.view == 'remove':
            return ['cancel', 'confirm']
        if self.view == 'levels':
            return ['compare', 'back'] if hall.can_compare else ['back']
        if self.view == 'detail':
            items = ['rename', 'favorite', 'replay', 'highlights']
            if self.selected.ranked:
                items.append('ghost')
            items.append('levels')
            if hall.can_compare:
                items.append('compare')
            items.append('export')
            if self.selected.shared:
                items.append('remove')
            return [*items, 'back']
        items = list(range(len(self.visible)))
        if self.page:
            items.append('prev')
        if self.page + 1 < self.pages:
            items.append('next')
        return [*items, 'import', 'back']

    def change(self, hall, finish, **values):
        try:
            self.notes = change_note(finish, hall.path, **values)
            self.notes_error = False
            return True
        except (OSError, ValueError):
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
        if self.view in ('remove', 'levels'):
            hall.focus = 'remove' if self.view == 'remove' else 'levels'
            self.view = 'detail'
        elif self.view == 'detail':
            return self.show(hall, self.tab, self.rows.index(self.selected))
        else:
            self.view, hall.focus = '', 'replays'
        return self.message()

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
        if self.view == 'list':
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
        if self.view == 'list':
            if key in self.TABS:
                return self.show(hall, key)
            if key in ('prev', 'next'):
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
                return hall.watch_finish(self.visible[key.index])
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
            return hall.watch_finish(self.selected, highlights=key == 'highlights')
        return 'changed'
