"""Estimate the finished MP4 from the replay indices, without rendering it."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from math import ceil

from pop2.audio import DOS_MT32_MUSIC, DOS_SB_MUSIC, DOS_SPEAKER_MUSIC
from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.clip_profiles import KEYFRAME_INTERVAL, cpu_profiles, full_colour_profiles
from pop2.clip_settings import EFFECTS, QUALITIES, SCALES


# Rounded video packet sizes in decimal kB (keyframe, ordinary picture).
# See docs/CLIP_ENCODER.md for the sampling method and its limits.
# Each row is one resolution, with Compact, High and Maximum left to right.
# A CRT mask can be much more expensive in 4:4:4 than in 4:2:0.
PICTURES = {
    'original': (
        ((200, 3.6), (310, 8), (510, 6)),
        ((350, 4.5), (530, 5.6), (650, 4.4)),
        ((900, 14), (1500, 22), (1450, 13))),
    'crt_mac': (
        ((210, 2.4), (320, 4.7), (640, 7)),
        ((490, 4.8), (790, 10.5), (2200, 16)),
        ((1100, 10), (1750, 23), (4700, 36))),
    'crt_arcade': (
        ((230, 2.7), (360, 5.4), (750, 8.5)),
        ((840, 6.4), (1300, 14), (3300, 23)),
        ((1850, 13), (3000, 30), (7200, 47))),
    'shader_aperture': (
        ((270, 2.6), (400, 5.1), (1120, 8.8)),
        ((740, 5.5), (1190, 12), (3600, 19.5)),
        ((1450, 10), (2350, 24), (7300, 38))),
    'shader_royale': (
        ((280, 3.1), (420, 6.5), (1060, 13)),
        ((1170, 8.7), (1780, 20), (5300, 42)),
        ((2800, 17), (4400, 39), (12000, 79))),
}

# Clean pixel blocks behave quite differently across software codecs.
# The third number is the kB cost of one unit of story footage. Packaged
# Maximum bypasses Media Foundation and tries lossless VP9 on the CPU.
SOFTWARE_ORIGINAL = {
    'mediafoundation': (
        ((160, 3.5, 160), (230, 7, 250)),
        ((340, 6, 460), (380, 13, 540)),
        ((410, 11, 480), (900, 23, 1200))),
    'vp9': (
        ((230, 5, 100), (350, 10, 180), (335, 6, 510)),
        ((300, 13, 190), (410, 34, 400), (390, 3.5, 850)),
        ((850, 17, 430), (1250, 40, 750), (1100, 11, 1800))),
    'x264': (
        ((180, 2.2, 100), (300, 3.8, 180), (430, 5, 250)),
        ((240, 4, 150), (370, 4.7, 280), (340, 5, 430)),
        ((700, 8, 350), (1100, 13, 660), (1000, 16, 1100))),
}

# Audio seconds by leading score (Macintosh/effects, SB/MT-32, speaker)
# and relative picture cost in keyframes. A fade or pan changes most of
# the screen, whereas a long narration can hold almost the same image.
CHAPTERS = {
    'intro':     (196, 195, 174, 148),
    'voyage':    (54, 57, 44, 42),
    'discovery': (78, 76, 76, 28),
    'tree1':     (20, 20, 18, 24),
    'carpet':    (42, 40, 39, 50),
    'vision':    (74, 75, 63, 27),
    'tree2':     (14, 17, 10, 25),
    'horse':     (34, 34, 34, 39),
    'tower':     (22, 22, 21, 35),
    'spell':     (11, 11, 11, 14),
    'happy':     (65, 68, 63, 76),
    'credits':   (36, 36, 36, 15),
}
TREE_REMINDER = (11, 11, 9, 25)
SCORE_INDEX = {DOS_SB_MUSIC: 1, DOS_MT32_MUSIC: 1, DOS_SPEAKER_MUSIC: 2}

# Approximate ordinary updates after the climb, in the same score order.
# Only the worker reads the local song durations and runs the controllers.
EXITS = {
    1: (81, 105, 38),
    **dict.fromkeys((3, 4), (70, 94, 27)),
    5: (1, 1, 1),
    **dict.fromkeys((6, 7, 8), (208, 210, 149)),
    **dict.fromkeys((10, 11, 12, 13), (150, 167, 98)),
    14: (1, 1, 1),
}


def _profile(settings):
    """Use the first expected encoder without running a hardware probe."""
    if settings.quality == 'Maximum':
        return next(full_colour_profiles(settings), None)
    if settings.encoder == 'CPU':
        return cpu_profiles()[0]


def _picture_costs(settings, profile):
    """kB per keyframe, incremental frame and unit of story footage."""
    scale = SCALES.index(settings.scale)
    quality = QUALITIES.index(settings.quality)
    if settings.filter == 'original' and profile in SOFTWARE_ORIGINAL:
        return SOFTWARE_ORIGINAL[profile][scale][quality]
    # A custom shader has no known output. Allow for a dense CRT mask.
    costs = PICTURES.get(settings.filter, PICTURES['shader_royale'])
    key, delta = costs[scale][quality]
    if settings.filter == 'original':
        return key, delta, key * (.8, .9, 1.5 if settings.scale > 2 else 1)[quality]
    if profile == 'mediafoundation':
        if settings.quality == 'Compact':
            return key * (.7, 1, .5)[scale], delta * (1.2, 1.8, 1.1)[scale], key * (.65, 1.1, .5)[scale]
        return key * .75, delta * 1.2, key * .9
    if profile == 'vp9':
        # A filtered picture loses the repeated blocks of lossless Original.
        if settings.quality == 'Maximum':
            return key * 1.15, (30, 80, 170)[scale], key
        return key * 1.15, delta * 1.7, key * (.5, .7)[quality]
    if profile == 'x264':
        return key * .85, delta * .85, key * (.3, .5, .45)[quality]
    return key, delta, key * (.55, .9, 1)[quality]


def _motion(part, first, stop):
    """Sample at most 32 adjacent pairs, even in a very long room."""
    pairs = stop - first - 1
    if not pairs:
        return 1
    samples = min(32, pairs)
    moving = 0
    for i in range(samples):
        tick = part.ends[first + i * pairs // samples]
        a, b = part.pose_at(tick - 1), part.pose_at(tick)
        if (a.action, a.x, a.bottom) != (b.action, b.x, b.bottom):
            moving += 1
    # Guards, torches and ambient effects continue while the player stands still.
    return min(1, .35 + .8 * moving / samples)


@dataclass(frozen=True)
class Footage:
    seconds: float
    frames: int
    changes: int
    opening: int = 0
    exits: tuple = ()
    chapters: tuple = ()
    detail: float = 1
    motion: float = 1

    @classmethod
    def gameplay(cls, seconds):
        frames = ceil(seconds * 12)
        # A typical campaign changes rooms roughly once every nine seconds.
        return cls(seconds, frames, int(seconds // 9))

    @classmethod
    def recording(cls, track, start, stop, chapters=()):
        """Count pictures intersecting [start, stop), including a partial first pose."""
        keys = tuple(c.key for c in chapters)
        frames = visits = opening = detail = motion = 0
        exits = []
        for n, part in track.levels.items():
            left = max(0, start - part.start)
            right = min(part.ticks, stop - part.start)
            if left >= right:
                continue
            first = bisect_right(part.ends, left)
            after = bisect_left(part.ends, right) + 1
            count = after - first
            frames += count
            motion += count * _motion(part, first, after)
            # The harbour and caverns tend to change more pixels than
            # the ruins. Weight by the part of each level inside the trim.
            detail += count * (1.15 if n <= 5 else .9 if n <= 9 else 1)
            visits += 1 + bisect_left(part.starts, right) - bisect_right(part.starts, left)
            if keys:
                if n in (1, 2):
                    opening += len(part.opening)
                if n in EXITS and (n + 1 in track.levels or n == 14 and 'happy' in keys):
                    exits.append(n)
        if not frames:
            return cls(0, 0, 0)
        return cls((stop - start) / TICKS_PER_SECOND, frames, visits - 1, opening,
                   tuple(exits), keys, detail / frames, motion / frames)

    def megabytes(self, settings):
        if not self.frames:
            return 0
        score = SCORE_INDEX.get(settings.tracks[0], 0)
        holds = sum(EXITS[n][score] for n in self.exits)
        seconds = self.seconds + (self.opening + holds) / 12
        film = 0
        for key in self.chapters:
            chapter = CHAPTERS.get(key, TREE_REMINDER)
            seconds += chapter[score]
            film += chapter[3]

        profile = _profile(settings)
        keyframe, delta, scene = _picture_costs(settings, profile)
        frames = self.frames + self.opening + holds
        keys = ceil(frames / KEYFRAME_INTERVAL)
        # A new room replaces much of the previous picture. Exit waits
        # keep the scenery moving, with fewer changes than ordinary play.
        change = .7 if profile == 'mediafoundation' else .47
        video = keyframe * (keys + change * self.changes)
        video += delta * max(0, self.frames * self.motion + self.opening + .65 * holds - keys)
        # The scenery adjustment was consistent on hardware and CRT
        # encodes. The clean software encoders vary in different rooms.
        if settings.filter != 'original' or profile not in SOFTWARE_ORIGINAL:
            video *= self.detail
        # The worker requests 160 kbit/s per stream. Opus and software
        # AAC can use substantially less during long stretches of silence.
        variable = profile in ('vp9', 'x264')
        audio = sum(11 if variable and t in (EFFECTS, DOS_SPEAKER_MUSIC) else 20 for t in settings.tracks)
        return (video + scene * film + seconds * audio) / 1000
