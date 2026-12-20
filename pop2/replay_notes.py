"""Names and favorites are private to the player, even for imported runs."""

from dataclasses import asdict, dataclass, replace
import json

from pop2.ghost_files import FINISH_ID, SHARED_ID, directory
from pop2.hall_history import clean_name, updating, write_json


@dataclass(frozen=True)
class Note:
    title: str = ''
    favorite: bool = False


def _note(key, data):
    if (not (FINISH_ID.fullmatch(key) or SHARED_ID.fullmatch(key))
            or not isinstance(data, dict) or set(data) != {'title', 'favorite'}
            or type(data['favorite']) is not bool or not isinstance(data['title'], str)
            or data['title'] != clean_name(data['title']).strip()):
        raise ValueError('Invalid replay label')
    return Note(**data)


def read_notes(hall=None):
    try:
        data = json.loads((directory(hall) / 'library.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except RecursionError as exc:
        raise ValueError('Invalid replay library') from exc
    if (not isinstance(data, dict) or set(data) != {'schema', 'notes'}
            or type(data['schema']) is not int or data['schema'] != 1
            or not isinstance(data['notes'], dict)):
        raise ValueError('Unknown replay library')
    return {key: _note(key, note) for key, note in data['notes'].items()}


def change_note(finish, hall=None, **changes):
    """Keep edits by another game window, including to the other field."""
    path = directory(hall) / 'library.json'
    with updating(path):
        notes = read_notes(hall)
        key = finish.key
        note = replace(notes.get(key, Note()), **changes)
        if note == Note():
            notes.pop(key, None)
        else:
            notes[key] = _note(key, asdict(note))
        write_json(path, dict(schema=1, notes={k: asdict(n) for k, n in notes.items()}))
        return notes
