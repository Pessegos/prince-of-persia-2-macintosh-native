"""Local timed finishes. The Macintosh table keeps its own file and scoring."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import islice
import json
import os
from pathlib import Path
import sys
import tempfile
import unicodedata
from uuid import UUID

from pop2.campaign_timer import CAMPAIGN_LEVELS, CampaignTimer, Victory
from pop2.story_progress import FRAMES_PER_MINUTE, MAX_STORY_MINUTES


NAME_LIMIT = 23
REFUSED = frozenset('<>\0')
MAX_ENTRIES = 5


def clean_name(name):
    printable = (char for char in name if char not in REFUSED and char.isprintable())
    return ''.join(islice(printable, NAME_LIMIT))


def player_key(name):
    return unicodedata.normalize('NFC', name).casefold()


@dataclass(frozen=True)
class Finish:
    name: str
    victory: Victory
    # Local library identity only. Never part of a score or a shared result.
    shared: str = ''

    @property
    def key(self):
        return 'import-' + self.shared if self.shared else self.victory.id

    @property
    def player(self):
        return player_key(self.name)

    @property
    def campaign(self):
        return self.victory.campaign

    @property
    def ticks(self):
        return self.campaign.total.ticks

    @property
    def partial(self):
        run = self.campaign
        return run.partial or any(n not in run.levels or not run.levels[n].ticks for n in CAMPAIGN_LEVELS)

    @property
    def ranked(self):
        return not self.campaign.assisted and not self.partial

    def to_record(self):
        win = self.victory
        return dict(id=win.id, finished_at=win.finished_at.isoformat(), name=self.name,
                    minutes=win.minutes, frames_remaining=win.frames_remaining,
                    campaign=self.campaign.to_record())

    @classmethod
    def from_record(cls, row):
        if not isinstance(row, dict) or set(row) != {
                'id', 'finished_at', 'name', 'minutes', 'frames_remaining', 'campaign'}:
            raise ValueError('Unknown finish format')
        name, minutes, frames = row['name'], row['minutes'], row['frames_remaining']
        if (not isinstance(name, str) or not name or name != clean_name(name).strip()
                or type(minutes) is not int or not 1 <= minutes <= MAX_STORY_MINUTES
                or type(frames) is not int or not 1 <= frames <= FRAMES_PER_MINUTE
                or not isinstance(row['id'], str) or UUID(row['id']).hex != row['id']
                or not isinstance(row['finished_at'], str)):
            raise ValueError('Invalid finish')
        when = datetime.fromisoformat(row['finished_at'])
        if when.tzinfo is None or not 2 <= when.year <= 9998:
            raise ValueError('Invalid finish date')
        utc = when.astimezone(timezone.utc)
        if not 2 <= utc.year <= 9998:
            raise ValueError('Invalid UTC finish date')
        return cls(name, Victory(CampaignTimer.from_record(row['campaign']), minutes, frames, row['id'], utc))


def recent(finishes):
    """Newest first. For equal timestamps the later insertion wins."""
    return sorted(reversed(finishes), key=lambda f: f.victory.finished_at, reverse=True)


def ranking(finishes, *, uninterrupted=False):
    """Full ranking, including the place of a finish outside the top five."""
    eligible = (f for f in recent(finishes) if not f.shared and f.ranked
                and not (uninterrupted and f.campaign.loads))
    return sorted(eligible, key=lambda f: f.ticks)


@dataclass(frozen=True)
class Comparison:
    first: bool
    previous_best: int | None
    rank: int | None


def compare(finish, history, *, uninterrupted=False):
    """Personal best at the time of this finish, and its place on today's board."""
    # The history is in recording order. An older personal best should still
    # be recognisable when the player opens it after improving on it.
    previous = []
    for other in history:
        if other.victory.id == finish.victory.id:
            break
        if other.player == finish.player:
            previous.append(other)
    if not finish.ranked or uninterrupted and finish.campaign.loads:
        return Comparison(not previous, None, None)
    best = min((f.ticks for f in previous if f.ranked and not (uninterrupted and f.campaign.loads)),
               default=None)
    board = ranking(history, uninterrupted=uninterrupted)
    position = next((i for i, f in enumerate(board, 1)
                     if f.victory.id == finish.victory.id), None)
    return Comparison(not previous, best, position)


def read_history(path):
    """An absent history is empty. Never replace a damaged or newer history."""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    except RecursionError as exc:
        raise ValueError('Invalid history') from exc
    if (not isinstance(data, dict) or set(data) != {'schema', 'finishes'}
            or type(data['schema']) is not int or data['schema'] != 1
            or not isinstance(data['finishes'], list)):
        raise ValueError('Unknown history format')
    finishes = [Finish.from_record(item) for item in data['finishes']]
    if len({f.victory.id for f in finishes}) != len(finishes):
        raise ValueError('Repeated victory in history')
    return finishes


def write_json(path, data):
    """Replace only after the complete file has reached disk, on the same volume."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.pop2-hall-', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, separators=(',', ':'), allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def updating(path):
    """Serialise the read/append/replace step even across two running copies.

    The OS releases the lock on close. Keep the same inode for all writers.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a+b') as handle:
        if sys.platform == 'win32':
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def append_finish(path, finish):
    """Under updating(), re-read the file and accept at most one name per victory."""
    if finish.shared:
        raise ValueError('Imported replays cannot enter History')
    history = read_history(path)
    existing = next((item for item in history if item.victory.id == finish.victory.id), None)
    if existing is not None:
        return history, existing, False
    # Validate what we are about to write and detach the recorded counters
    # from any live references held by the previous game.
    result = Finish.from_record(finish.to_record())
    history.append(result)
    write_json(path, {'schema': 1, 'finishes': [item.to_record() for item in history]})
    return history, result, True
