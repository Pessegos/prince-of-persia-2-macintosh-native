"""Private, read-only scenery for the Hall. Never touch the live renderer."""

from dataclasses import dataclass
from functools import lru_cache

from PIL import Image

from pop2.development_map import ROOM_SIZE, map_and_labels, scaled_room


OVERVIEW = (416, 176)
CLOSEUP = (282, 199)


@dataclass(frozen=True)
class Scenery:
    overview: Image.Image
    rooms: dict
    details: dict

    def position(self, spot, close=False):
        left, top, right, bottom = (0, 0, *CLOSEUP) if close else self.rooms[spot.room]
        width, height = ROOM_SIZE
        return (left + spot.x * (right - left) // width, top + spot.y * (bottom - top) // height)


@lru_cache(maxsize=2)
def scenery(level):
    """Match the rounded F3 room edges, then retain only the two display scales."""
    preview, labels = map_and_labels(level, include_enemies=False)
    scale, (ox, oy) = preview.transform(OVERVIEW)
    rooms, details = {}, {}
    for number, label in labels.items():
        rooms[number] = tuple(round(v * scale + off) for v, off in
                              zip(preview.rooms[label], (ox, oy, ox, oy)))
        details[number] = scaled_room(preview.source_frames[label], CLOSEUP)
    return Scenery(preview.detail(OVERVIEW), rooms, details)
