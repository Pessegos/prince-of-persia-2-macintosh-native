"""Personal replay positions. A recording never depends on its bookmarks."""

import json

from pop2.ghost_files import FINISH_ID, SHARED_ID, directory
from pop2.hall_history import updating, write_json


MAX_BOOKMARKS = 128
FILE_LIMIT = 8192


class Bookmarks:
    """One saved replay per file. A temporary view keeps points in memory."""

    def __init__(self, total, finish=None, hall=None):
        self.total = total
        self.path = None
        self.recording = None
        self.points = ()
        self.error = ''
        if finish:
            from pop2.unfinished import Unfinished, path_for

            self.ident = finish.key
            if total != finish.ticks:
                raise ValueError('Mismatched recording')
            if isinstance(finish, Unfinished):
                self.recording = path_for(self.ident, hall)
                self.path = self.recording.with_suffix('.bookmarks.json')
            else:
                pattern = SHARED_ID if finish.shared else FINISH_ID
                if not pattern.fullmatch(self.ident):
                    raise ValueError('Mismatched recording')
                self.path = directory(hall) / (self.ident + '.bookmarks.json')
            try:
                self.points = self.read()
            except (OSError, ValueError, RecursionError):
                self.error = 'Could not read bookmarks.'

    def read(self):
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(FILE_LIMIT + 1)
        except FileNotFoundError:
            return ()
        if len(raw) > FILE_LIMIT:
            raise ValueError('Bookmarks too large')
        data = json.loads(raw.decode('utf-8'))
        if (not isinstance(data, dict) or set(data) != {'schema', 'id', 'total', 'points'}
                or type(data['schema']) is not int or data['schema'] != 1
                or data['id'] != self.ident or type(data['total']) is not int or data['total'] != self.total
                or not isinstance(data['points'], list) or len(data['points']) > MAX_BOOKMARKS
                or any(type(t) is not int or not 0 <= t < self.total for t in data['points'])
                or data['points'] != sorted(set(data['points']))):
            raise ValueError('Invalid bookmarks')
        return tuple(data['points'])

    def change(self, tick):
        """Apply the requested add/remove to the latest file under the Hall lock."""
        if type(tick) is not int or not 0 <= tick < self.total:
            raise ValueError('Bookmark outside replay')
        remove = tick in self.points

        def changed(points):
            if remove:
                return tuple(t for t in points if t != tick)
            if tick not in points and len(points) == MAX_BOOKMARKS:
                return None
            return tuple(sorted({*points, tick}))

        self.error = ''
        try:
            if self.path is None:
                result = changed(self.points)
            else:
                # Deleting an unfinished run and editing its bookmarks share
                # a lock. A second window cannot recreate an orphan file.
                with updating(self.path.parent / 'library.json' if self.recording else self.path):
                    if self.recording and not self.recording.is_file():
                        raise ValueError('Recording removed')
                    latest = self.read()
                    result = changed(latest)
                    if result is not None and latest != result:
                        write_json(self.path, dict(schema=1, id=self.ident, total=self.total, points=result))
                    self.points = latest
        except (OSError, ValueError, RecursionError):
            self.error = 'Could not save bookmarks.'
            return False
        if result is None:
            self.error = 'Bookmark list full. Remove one first.'
            return False
        self.points = result
        return True
