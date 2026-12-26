"""The Hall of Fame. Classic keeps the minutes left when Jaffar falls.

Recovered from CODE 2 (HallOfFameDialog 2:1f2c, InitHallOfFame 2:275c,
HOFAddPlayer 2:260c, GetHallOfFameName 2:2220, ShowHallOfFame 2:28c2):

- The table holds at most five entries (2:27ec-27f0, 2:26fc). Each is a
  Pascal name and a word: the minutes still left on the clock (a5-0x4fce,
  counted down by KeepTime), so a higher number is better.
- A new score goes before the first entry it equals or beats (2:2674-26aa).
  When the table is full a score below all five still takes fifth place
  (2:2706-270c).
- The name is typed into the new row; '<', '>' and NUL are refused and a
  name stays below 24 characters (2:2416-245e). Return asks whether this
  is the name to insert (2:235e-237e); an empty name is not written
  (2:254c-2560, 2:1f88).

The port keeps the table as JSON beside the player's saves instead of the
Macintosh Hall of Fame file (2:29de, creator 'PRNc').
"""

from dataclasses import dataclass, field
import json
from pathlib import Path

from pop2.campaign_timer import Victory
from pop2.hall_history import (
    MAX_ENTRIES, NAME_LIMIT, Comparison, Finish, append_finish, clean_name, compare,
    ranking, read_history, recent, updating, write_json,
)
from pop2.paths import USER_DATA_DIR
from pop2.replay_library import FavoriteRow, ReplayLibrary
from pop2.speedrun_page import SpeedrunPage
from pop2.statistics_page import StatisticsPage


HALL_PATH = (USER_DATA_DIR if USER_DATA_DIR is not None else
             Path.home() / 'Saved Games' / 'PoP2 Macintosh Native') / 'hall_of_fame.json'


@dataclass(frozen=True)
class Entry:
    name: str
    minutes: int


def _read_classic(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    except RecursionError as exc:
        raise ValueError('Invalid Classic table') from exc
    rows = data.get('entries') if isinstance(data, dict) else None
    if (not isinstance(rows, list) or len(rows) > MAX_ENTRIES
            or type(data.get('schema', 1)) is not int or data.get('schema', 1) != 1):
        raise ValueError('Invalid Classic table')
    entries = []
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get('name'), str)
                or not isinstance(row.get('minutes'), int) or isinstance(row.get('minutes'), bool)):
            raise ValueError('Invalid Classic score')
        entries.append(Entry(clean_name(row['name']), row['minutes']))
    return entries


def load_hall(path=None):
    """The original reader treats an unreadable table as empty (2:27e8-27f8)."""
    try:
        return _read_classic(Path(path or HALL_PATH))
    except (OSError, ValueError):
        return []


def save_hall(entries, path=None):
    document = {'schema': 1, 'entries': [{'name': entry.name, 'minutes': entry.minutes}
                                         for entry in entries[:MAX_ENTRIES]]}
    write_json(Path(path or HALL_PATH), document)


def history_path(path=None):
    classic = Path(path or HALL_PATH)
    return classic.with_name(classic.stem + '_history.json')


def record_finish(finish, path=None):
    """Commit History first. A problem with Classic must not cost a new record."""
    classic = Path(path or HALL_PATH)
    target = history_path(classic)
    with updating(target):
        history, result, inserted = append_finish(target, finish)
        try:
            entries = _read_classic(classic)
            if inserted:
                entries, index = add_player(entries, result.victory.minutes)
                entries[index] = Entry(result.name, result.victory.minutes)
                save_hall(entries, classic)
        except (OSError, ValueError):
            entries = None
    return history, result, entries


def add_player(entries, minutes):
    """HOFAddPlayer 2:260c: (new table, row of the new, unnamed entry)."""
    entries = list(entries)
    position = 0
    while position < len(entries) and minutes < entries[position].minutes:
        position += 1
    if len(entries) >= MAX_ENTRIES:
        position = min(position, MAX_ENTRIES - 1)
        entries = entries[:MAX_ENTRIES - 1]
    entries.insert(position, Entry('', minutes))
    return entries, position


@dataclass(frozen=True)
class ReplayRow:
    """The play mark inside a timed row. The row stays one navigation step."""
    index: int


@dataclass
class HallOfFamePage:
    """The menu page. `position` is the row being named after a victory."""
    entries: list = field(default_factory=list)
    position: int | None = None
    draft: str = ''
    caret: int = 0
    confirming: bool = False
    focus: str | int | ReplayRow | FavoriteRow = 'close'
    saved: bool = False
    path: Path | None = None
    victory: Victory | None = None
    history: list = field(default_factory=list)
    tab: str = 'best'
    page: int = 0
    uninterrupted: bool = False
    detail: Finish | None = None
    comparison: Comparison | None = None
    levels: bool = False
    celebrating: bool = False
    keyboard: bool = False
    keyboard_column: int = 0
    lowercase: bool = False
    selected_name: bool = False
    error: str = ''
    history_error: bool = False
    classic_error: bool = False
    replay_error: str = ''
    details_key: str | None = 'Enter'  # None when pointing with the mouse
    speed: SpeedrunPage = field(default_factory=SpeedrunPage)
    library: ReplayLibrary = field(default_factory=ReplayLibrary)
    last_cycle_click: str | None = None
    career_store: object = None
    statistics: StatisticsPage | None = None
    direct_replay: bool = False

    TABS = ('best', 'history', 'classic')
    LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    SPECIAL = ('case', 'space', 'erase', 'done')

    def __post_init__(self):
        from pop2.replay_files import imported

        if self.direct_replay:
            # The retry shortcut needs no results, imports or library scan.
            return
        self.speed.imports = imported(self.path)
        self.library.load(self, preview=True)
        self.index_history()
        if self.position is not None:
            self.focus = 'name'
        elif self.visible:
            self.focus = 0

    def index_history(self):
        from pop2.ghost_files import available

        self.newest = recent(self.history)
        self.best = ranking(self.history)[:MAX_ENTRIES]
        self.continuous = ranking(self.history, uninterrupted=True)[:MAX_ENTRIES]
        self.speed.history = self.history
        self.speed.ghost.path = self.path
        self.speed.ghost.ids = available(self.path) if self.history else set()
        self.speed.ghost.ids.update(f.key for f in self.speed.imports)

    @property
    def has_recording(self):
        return bool(self.detail and self.detail.victory.id in self.speed.ghost.ids)

    @property
    def focused_row(self):
        if isinstance(self.focus, (ReplayRow, FavoriteRow)):
            return self.focus.index
        if isinstance(self.focus, int):
            return self.focus

    def watch_finish(self, finish, *, highlights=False):
        """Read only this recording, independently of race targets and filters."""
        ghost = self.speed.ghost
        track = ghost.recording(finish)
        if track is None:
            # The file can disappear or fail validation after indexing the Hall.
            ghost.ids.discard(finish.key)
            if self.library.view:
                return self.library.message('Recording unavailable. Try importing again.' if finish.shared
                                            else 'Recording unavailable. Your time is safe.', failed=True)
            self.replay_error = finish.victory.id
            if self.detail:
                self.focus = 'continue' if self.celebrating else 'back'
            return 'changed'
        return ghost.watch(self.speed, track, finish=finish, uninterrupted=self.filtered, highlights=highlights)

    @classmethod
    def browse(cls, path=None):
        page = cls(path=path)
        try:
            page.entries = _read_classic(Path(path or HALL_PATH))
        except (OSError, ValueError):
            page.classic_error = True
        try:
            page.history = read_history(history_path(path))
            page.index_history()
        except (OSError, ValueError):
            page.history_error = True
        page.show_tab('best')
        return page

    @classmethod
    def after_victory(cls, minutes, path=None, *, victory=None):
        page = cls.browse(path)
        page.victory = victory
        if victory is not None:
            existing = next((f for f in page.history if f.victory.id == victory.id), None)
            if existing is not None:
                # The ending was delivered twice. Never ask for a second name.
                page.saved = True
                page.open_detail(existing, celebrating=True)
                return page
        page.entries, page.position = add_player(page.entries, minutes)
        page.focus = 'name'
        if victory is not None and page.newest:
            page.draft = page.newest[0].name
            page.caret, page.selected_name = len(page.draft), True
        return page

    def save(self):
        """Only confirmation calls this. Keep the name and allow a retry on failure."""
        if not self.saved or self.detail is not None:
            return False
        try:
            if self.victory is None:
                # The minutes-only caller has no recorded campaign.
                if self.classic_error:
                    raise ValueError('Unreadable Classic table')
                save_hall(self.table(), self.path)
                self.show_tab('classic')
            else:
                result = Finish(self.draft.strip(), self.victory)
                self.history, recorded, classic = record_finish(result, self.path)
                self.history_error = False
                self.classic_error = classic is None
                self.entries = classic if classic is not None else load_hall(self.path)
                self.index_history()
                self.open_detail(recorded, celebrating=True)
        except (OSError, ValueError):
            self.saved = False
            self.keyboard = False
            self.focus = 'name'
            self.error = 'Could not save. Try again.'
            return False
        self.error = ''
        return True

    @property
    def visible(self):
        if self.tab == 'classic':
            return []
        if self.tab == 'best':
            return self.continuous if self.uninterrupted else self.best
        start = self.page * MAX_ENTRIES
        return self.newest[start:start + MAX_ENTRIES]

    @property
    def pages(self):
        return max(1, (len(self.history) + MAX_ENTRIES - 1) // MAX_ENTRIES)

    def show_tab(self, tab, page=0, row=0):
        self.tab, self.page = tab, page
        self.focus = row if self.visible else 'close'

    def change_tab(self, step):
        index = (self.TABS.index(self.tab) + step) % len(self.TABS)
        self.show_tab(self.TABS[index])

    def turn_page(self, delta):
        if self.stats:
            return self.stats.turn_page(delta)
        if self.speed.view:
            return self.speed.turn_page(delta)
        if self.library.view:
            return self.library.turn_page(self, delta)
        target = self.page + delta
        if (self.tab != 'history' or self.detail or self.editing or self.confirming
                or not 0 <= target < self.pages):
            return False
        self.show_tab('history', target)
        return True

    def open_detail(self, finish, *, celebrating=False):
        self.detail, self.celebrating = finish, celebrating
        self.comparison = compare(finish, self.history, uninterrupted=self.filtered)
        self.focus = 'continue' if celebrating else 'back'

    def show_finish(self):
        finish = self.detail
        self.detail, self.celebrating = None, False
        if self.statistics:
            self.focus = self.board_focus
            self.comparison = None
        elif self.tab == 'best' and finish in self.visible:
            self.focus = self.visible.index(finish)
        else:
            page, row = divmod(self.newest.index(finish), MAX_ENTRIES)
            self.show_tab('history', page, row)

    def back(self):
        if self.stats:
            return self.stats.back(self)
        if self.speed.view:
            return self.speed.back()
        if self.library.view:
            return self.library.back(self)
        self.library.message()
        if self.levels:
            self.levels, self.focus = False, 'levels'
        elif self.detail is not None and not self.celebrating:
            self.show_finish()
        else:
            return 'hall_close'
        return 'changed'

    @property
    def filtered(self):
        if self.statistics and self.detail:
            return self.statistics.uninterrupted
        return not self.library.view and self.tab == 'best' and self.uninterrupted

    @property
    def from_victory(self):
        return self.victory is not None or self.position is not None

    @property
    def editing(self):
        return self.library.view == 'rename' or self.position is not None and not self.confirming and not self.saved

    def rows(self):
        """(name, minutes, being named) for each row on show."""
        return [(self.draft if index == self.position and not self.saved else entry.name,
                 entry.minutes, index == self.position and not self.saved)
                for index, entry in enumerate(self.entries)]

    def edit_text(self, key, char=''):
        if key in ('Left', 'Right', 'Home', 'End'):
            self.caret = (0 if key == 'Home' or self.selected_name and key == 'Left' else
                          len(self.draft) if key == 'End' or self.selected_name else
                          max(0, self.caret - 1) if key == 'Left' else min(len(self.draft), self.caret + 1))
            self.selected_name = False
            return
        text = clean_name(char)
        if text or key in ('BackSpace', 'Delete'):
            self.error = ''
        if self.selected_name and (text or key in ('BackSpace', 'Delete')):
            self.draft, self.caret, self.selected_name = '', 0, False
        if key == 'BackSpace':
            if self.caret:
                self.draft = self.draft[:self.caret - 1] + self.draft[self.caret:]
                self.caret -= 1
            return
        if key == 'Delete':
            self.draft = self.draft[:self.caret] + self.draft[self.caret + 1:]
            return
        for char in text:
            if len(self.draft) >= NAME_LIMIT:
                break
            self.draft = self.draft[:self.caret] + char + self.draft[self.caret:]
            self.caret += 1

    @property
    def can_compare(self):
        if self.library.view:
            finish = self.library.selected
            return bool(finish and finish.ranked and (any(f.key != finish.key for f in self.best)
                        or any(f.ranked and f.key != finish.key for f in self.speed.imports)))
        pool = self.continuous if self.filtered else self.best
        return bool(self.detail and self.detail.ranked and (len(pool) > 1 or any(
            f.ranked and not (self.filtered and f.campaign.loads) for f in self.speed.imports)))

    @property
    def controls(self):
        if self.stats:
            return self.stats.controls
        if self.speed.view:
            return self.speed.controls
        if self.library.view and not self.editing:
            return self.library.controls(self)
        if self.levels:
            return ['compare', 'back'] if self.can_compare else ['back']
        if self.detail:
            # Keep Right from Continue/Back on Watch replay, then highlights.
            extra = ['replay', 'highlights', 'ghost', 'export'] if self.has_recording else []
            if self.celebrating:
                return [*extra, 'levels', 'browse', 'continue']
            return [*extra, 'levels', 'race', 'back'] if self.detail.ranked else [*extra, 'levels', 'back']
        if self.editing:
            return ['name', 'letters', 'skip', 'save']
        controls = list(range(len(self.visible)))
        if self.tab == 'best':
            controls.append('filter')
        elif self.tab == 'history':
            if self.page:
                controls.append('prev')
            if self.page + 1 < self.pages:
                controls.append('next')
        # A single direction from the initial selection has always reached
        # Speedrun. Up from the first result, Down from Close on an empty tab.
        header = ['replays', 'statistics', 'speedrun'] if self.visible else ['speedrun', 'statistics', 'replays']
        return [*header, *controls, 'close']

    def move(self, step):
        if isinstance(self.focus, (ReplayRow, FavoriteRow)):
            self.focus = self.focus.index
        controls = self.controls
        if self.focus not in controls:
            self.focus = controls[0]
        else:
            self.focus = controls[(controls.index(self.focus) + step) % len(controls)]

    def key(self, key, char='', backwards=False):
        """Delegate activation and cancellation to the innermost open view."""
        self.last_cycle_click = None
        if self.stats:
            return self.stats.key(self, key, backwards)
        if self.speed.view:
            return self.speed.key(key, backwards)
        if self.confirming:
            if key in ('Left', 'Right', 'Tab', 'Up', 'Down'):
                self.focus = 1 - self.focus
            elif key == 'Escape':
                self.confirming, self.focus = False, 'name'
            elif key in ('Return', 'KP_Enter', 'space'):
                return self.activate()
            return 'changed'
        if self.editing:
            return self.name_key(key, char, backwards)
        if self.library.view:
            return self.library.key(self, key, backwards)
        if key.lower() == 'r' and not self.detail:
            self.focus = 'replays'
            return self.activate()
        if key.lower() == 't' and not self.detail:
            return self.open_statistics()
        if key.lower() == 'e' and self.has_recording and not self.levels:
            self.focus = 'export'
            return self.activate()
        if key.lower() == 's' and not self.detail:
            self.focus = 'speedrun'
            return self.activate()
        if key.lower() == 'g' and self.has_recording and not self.levels:
            self.focus = 'ghost'
            return self.activate()
        if key == 'Escape':
            return self.back()
        if key in ('Return', 'KP_Enter', 'space'):
            return self.activate()
        if key == 'Tab':
            self.move(-1 if backwards else 1)
        elif key in ('Left', 'Right') and not self.detail:
            self.change_tab(-1 if key == 'Left' else 1)
        elif key in ('Up', 'Down', 'Left', 'Right'):
            self.move(-1 if key in ('Up', 'Left') else 1)
        elif key in ('Prior', 'Next'):
            self.turn_page(-1 if key == 'Prior' else 1)
        elif not self.detail and self.tab == 'history' and key in ('Home', 'End'):
            self.show_tab('history', 0 if key == 'Home' else self.pages - 1)
        return 'changed'

    def name_key(self, key, char, backwards):
        if key == 'Insert':
            self.open_keyboard()
        elif key == 'KP_Enter':
            return self.ask()
        elif self.keyboard:
            if key == 'Escape':
                self.keyboard, self.focus = False, 'name'
            elif key in ('Left', 'Right', 'Up', 'Down', 'Tab'):
                self.move_letter(key, backwards)
            elif key == 'Return':
                return self.activate()
            else:
                self.edit_text(key, char)
        elif key == 'Escape':
            return self.back() if self.library.view else 'hall_close'
        elif key == 'Tab':
            self.move(-1 if backwards else 1)
        elif key in ('Up', 'Down') or key in ('Left', 'Right') and self.focus != 'name':
            self.move(-1 if key in ('Up', 'Left') else 1)
        elif key == 'Return':
            return self.activate()
        else:
            self.focus = 'name'
            self.edit_text(key, char)
        return 'changed'

    def open_keyboard(self):
        self.keyboard, self.focus = True, 0
        self.keyboard_column = 0

    def move_letter(self, key, backwards):
        # Three rows of twelve characters above four wide controls.
        if self.focus == 'name':
            self.focus = 0
        if isinstance(self.focus, int):
            row, col = divmod(self.focus, 12)
        else:
            row, col = 3, 3 * self.SPECIAL.index(self.focus) + self.keyboard_column % 3
        if key in ('Up', 'Down'):
            row = (row + (-1 if key == 'Up' else 1)) % 4
        else:
            step = -1 if key == 'Left' or key == 'Tab' and backwards else 1
            col = (col + (3 if row == 3 else 1) * step) % 12
        self.keyboard_column = col
        self.focus = row * 12 + col if row < 3 else self.SPECIAL[col // 3]

    @property
    def letters(self):
        return self.LETTERS.lower() if self.lowercase else self.LETTERS

    def ask(self):
        if self.library.view == 'rename':
            return self.library.finish_name(self, save=True)
        if not self.draft.strip():
            if self.keyboard or self.victory is not None:
                self.error = 'Enter a name to save.'
                if not self.keyboard:
                    self.focus = 'name'
                return 'changed'
            return 'hall_close'
        self.error = ''
        self.confirming, self.keyboard, self.focus = True, False, 1
        return 'changed'

    @property
    def stats(self):
        """Only the front page takes input. Keep the chart or map intact underneath."""
        if not self.detail and not self.speed.view:
            return self.statistics

    def open_statistics(self):
        from pop2.career import category

        # Keep the board selection intact when using the keyboard shortcut.
        self.board_focus = self.focus
        self.statistics = StatisticsPage(mode=category(self.speed.run, self.speed.practicing))
        return self.statistics.open(self)

    def activate(self):
        if self.stats:
            return self.stats.activate(self)
        if self.speed.view:
            return self.speed.activate()
        if self.library.view and not self.editing:
            return self.library.activate(self)
        self.library.message()
        target = self.focus
        if self.confirming:
            self.confirming, self.focus = False, 'name'
            if target == 0:
                return 'changed'
            name = clean_name(self.draft.strip())
            self.entries[self.position] = Entry(name, self.entries[self.position].minutes)
            self.saved, self.focus, self.tab = True, 'close', 'classic'
            return 'hall_saved'
        if self.editing:
            if self.keyboard:
                if target == 'done':
                    return self.ask()
                if target == 'case':
                    self.lowercase = not self.lowercase
                elif target == 'erase':
                    self.edit_text('BackSpace')
                elif target == 'name':
                    self.keyboard = False
                else:
                    self.edit_text('', ' ' if target == 'space' else self.letters[target])
            elif target == 'skip':
                return self.back() if self.library.view else 'hall_close'
            elif target == 'letters':
                self.open_keyboard()
            else:
                return self.ask()
        elif target in ('close', 'continue'):
            return 'hall_close'
        elif target == 'back':
            return self.back()
        elif target == 'speedrun':
            return self.speed.open(self.history)
        elif target == 'statistics':
            return self.open_statistics()
        elif target == 'replays':
            return self.library.open(self)
        elif target == 'export' and self.has_recording:
            return 'replay_export'
        elif isinstance(target, ReplayRow):
            self.focus = target.index
            return self.watch_finish(self.visible[target.index])
        elif target in ('replay', 'highlights') and self.has_recording:
            return self.watch_finish(self.detail, highlights=target == 'highlights')
        elif target == 'ghost' and self.has_recording:
            self.speed.open(self.history)
            return self.speed.ghost.open(self.speed, self.detail)
        elif target == 'race' and self.detail and self.detail.ranked:
            return self.speed.open(self.history, selected=self.detail)
        elif target in self.TABS:
            self.show_tab(target)
        elif target == 'filter':
            self.uninterrupted = not self.uninterrupted
        elif target in ('prev', 'next'):
            self.turn_page(1 if target == 'next' else -1)
        elif target == 'levels':
            self.levels, self.focus = True, 'back'
        elif target == 'compare' and self.can_compare:
            return self.speed.compare(self.detail, self.history, uninterrupted=self.filtered)
        elif target == 'browse':
            self.tab = 'best'
            self.show_finish()
        elif isinstance(target, int):
            self.open_detail(self.visible[target])
        return 'changed'

    def hover(self, target, *, x=None, y=None):
        if self.stats:
            return self.stats.hover(target, x, y)
        if self.speed.view:
            if self.speed.view == 'watch':
                return self.speed.ghost.watch_hover(self.speed, target, x, y)
            if target is not None and target != self.speed.focus:
                self.speed.focus = target
                return True
            return False
        if target is None:
            if isinstance(self.focus, (ReplayRow, FavoriteRow)):
                self.focus = self.focus.index
                return True
            return False
        # Moving onto the already selected time still reveals the mouse hint.
        timed_row = isinstance(target, int) and not self.editing and not self.confirming
        changed = target != self.focus or (timed_row and self.details_key is not None)
        if target != self.focus and self.library.view and not self.editing:
            self.library.message()
        self.focus, self.details_key = target, None
        return changed

    def click(self, target, *, caret=None, double=False, x=None, y=None):
        previous, self.last_cycle_click = self.last_cycle_click, None
        if self.speed.view == 'watch' and not self.speed.ghost.viewer.panel:
            self.speed.ghost.viewer.preview.hide()
        if target is None:
            return 'changed'
        if self.speed.view or self.stats:
            # Tk calls the second quick press a double click. Count it
            # only on the same cycle, never on a newly opened page.
            active = self.stats or self.speed
            cycling = active.is_cycle(target)
            if double and (not cycling or previous != target):
                return 'changed'
            if cycling:
                self.last_cycle_click = target
            active.focus = target
            return self.stats.activate(self, x, y) if self.stats else self.speed.activate(x=x)
        if double and (target == 'close' or self.confirming or self.library.view and not self.editing):
            # A second click on Done can land on Yes, or Back on Close.
            return 'changed'
        self.focus, self.details_key = target, None
        if self.editing and target == 'name':
            self.keyboard = False
            self.selected_name = double and bool(self.draft)
            self.caret = len(self.draft) if caret is None or double else caret
            return 'changed'
        return self.activate()

    def table(self):
        """The entries to write, without an unnamed row."""
        return [entry for entry in self.entries if entry.name]
