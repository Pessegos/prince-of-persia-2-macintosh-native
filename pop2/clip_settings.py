"""Player choices for video only. None of these become part of a replay."""

from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import re

from pop2.audio import MAC_MUSIC, DOS_SB_MUSIC, DOS_MT32_MUSIC, DOS_SPEAKER_MUSIC, DOS_MUSIC_SOURCES, dos_music
from pop2.ghost_files import write_bytes
from pop2.paths import ASSET_DIR
from pop2.slang import PRESETS


EFFECTS = 'effects'
LABELS = {
    MAC_MUSIC: 'Macintosh',
    DOS_SB_MUSIC: 'DOS - Sound Blaster',
    DOS_MT32_MUSIC: 'DOS - Roland MT-32',
    DOS_SPEAKER_MUSIC: 'DOS - PC Speaker',
    EFFECTS: 'Effects only',
}
SCALES = (2, 4, 6)
QUALITIES = ('Compact', 'High', 'Maximum')
ENCODERS = ('Auto', 'CPU', 'GPU')
FILTERS = ('original', 'crt_mac', 'crt_arcade', *PRESETS)

# Approximate video megabits/sec at 2x, 4x and 6x. A mask varies at
# output resolution even inside a single flat pixel of the game.
# The two columns are High (4:2:0) and Maximum (normally 4:4:4).
VIDEO_RATES = {
    'original':        ((.8, 1.3, 3.8), (1.3, 1.6, 4.4)),
    'crt_mac':         ((1.1, 2.4, 5.4), (1.8, 5.2, 12.0)),
    'crt_arcade':      ((1.3, 3.5, 8.0), (2.1, 7.3, 16.0)),
    'shader_aperture': ((1.4, 3.2, 6.7), (2.7, 7.8, 16.0)),
    'shader_royale':   ((1.6, 4.4, 11.0), (3.2, 12.0, 27.0)),
}


def installed_sources(directory=ASSET_DIR / 'audio'):
    """Offline mixing also works when the computer has no audio device."""
    if not (directory / 'manifest.json').is_file():
        return (EFFECTS,)
    dos = [s for s in DOS_MUSIC_SOURCES if dos_music(directory, s)]
    return (MAC_MUSIC, *dos, EFFECTS)


@dataclass(frozen=True)
class Settings:
    scale: int = 4
    quality: str = 'High'
    encoder: str = 'Auto'
    # The first track plays by default, including in single-track players.
    tracks: tuple = (EFFECTS,)
    # A custom choice remembers its identity, never a path to load automatically.
    filter: str = 'original'

    def __post_init__(self):
        if (type(self.scale) is not int or self.scale not in SCALES or self.quality not in QUALITIES
                or self.encoder not in ENCODERS or not isinstance(self.tracks, tuple)
                or not 1 <= len(self.tracks) <= len(LABELS)
                or not all(isinstance(t, str) and t in LABELS for t in self.tracks)
                or len(set(self.tracks)) != len(self.tracks)
                or not isinstance(self.filter, str)
                or (self.filter not in FILTERS and not re.fullmatch('(slang|progressive):[a-f0-9]{64}', self.filter))):
            raise ValueError('Invalid video settings')

    def include(self, key, *, primary=False):
        rest = tuple(t for t in self.tracks if t != key)
        if primary:
            return replace(self, tracks=(key, *rest))
        if key in self.tracks:
            return replace(self, tracks=rest) if rest else self
        return replace(self, tracks=(*rest, key))

    def available(self, sources):
        remaining = tuple(t for t in self.tracks if t == EFFECTS or t in sources)
        return replace(self, tracks=remaining or (EFFECTS,))

    @classmethod
    def parse(cls, values):
        if not isinstance(values, dict) or not isinstance(values.get('tracks'), list):
            raise ValueError('Invalid video settings')
        return cls(**{**values, 'tracks': tuple(values['tracks'])})

    @classmethod
    def read(cls, path=None):
        from pop2.hall_of_fame import HALL_PATH

        try:
            target = Path(path or HALL_PATH).with_name('video-settings.json')
            return cls.parse(json.loads(target.read_text(encoding='utf-8')))
        except (ValueError, TypeError, OSError):
            return cls()

    def save(self, path=None):
        from pop2.hall_of_fame import HALL_PATH

        try:
            target = Path(path or HALL_PATH).with_name('video-settings.json')
            write_bytes(target, json.dumps(asdict(self)).encode('utf-8'))
        except OSError:
            pass  # A read-only profile must still allow export to another drive.

    def video_rate(self):
        # A custom preset can do anything. Budget for a dense CRT mask.
        high, maximum = VIDEO_RATES.get(self.filter, VIDEO_RATES['shader_royale'])
        index = SCALES.index(self.scale)
        if self.quality == 'Maximum':
            return maximum[index]
        if self.quality == 'Compact':
            return high[index] * (.65 if self.filter == 'original' else .55)
        return high[index]

    def size(self, seconds):
        """Approximate MB, not a byte limit. Variable quality depends on motion."""
        # The first full picture of a filtered clip can cost several
        # seconds of ordinary frames, even for a cut lasting just one tick.
        if not seconds:
            return 0
        overhead = 1.3 if self.filter == 'original' else 3.8
        if self.filter != 'original' and self.scale == 2 and self.quality != 'Maximum':
            overhead = 1.5
        picture_bits = self.video_rate() * (seconds + overhead)
        return (picture_bits + seconds * .16 * len(self.tracks)) / 8
