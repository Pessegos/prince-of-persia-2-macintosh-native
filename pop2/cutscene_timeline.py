"""Random access to one standalone chapter, in seconds from its first picture."""

from bisect import bisect_right
from copy import copy, deepcopy


def silent_copy(player):
    """Fork the interpreter, sharing its read-only program, artwork and lookup tables.

    The palette, drawing surfaces and clocks keep changing even during a single
    wait. In particular a dissolve writes into its own partially revealed image.
    No checkpoint owns a mixer channel or a cached RGBA frame.
    """
    branch = copy(player)
    branch.audio = branch.frame_cache = None
    for name in ('target', 'display', 'palette', 'loaded', 'playing', 'timers', 'saved_rects',
                 'started_fades', 'inserted', 'happy'):
        setattr(branch, name, getattr(player, name).copy())
    if player.horse_covered is not None:
        branch.horse_covered = player.horse_covered.copy()
    if player.title_animation is not None:
        branch.title_animation = deepcopy(player.title_animation)
    if player.transition and player.transition[0] == 'dissolve':
        branch.transition = deepcopy(player.transition)
    return branch


class ChapterTimeline:
    """Index the actual waits, including narration, music markers and the epilogue.

    Save more pictures where there is more work to redo. A single second of
    the carpet flight can contain hundreds of draws, a long speech just one.
    """

    def __init__(self, player):
        self.source = player.music_source
        self.start = player.time
        self.times = []
        self.checkpoints = []
        self.waits = {}
        self.cues = {0: [], 1: []}
        reader = silent_copy(player)
        while not reader.done:
            elapsed = reader.time - self.start
            if (not self.times or reader.position - self.checkpoints[-1].position >= 192
                    or elapsed - self.times[-1] >= 12):
                self.times.append(elapsed)
                self.checkpoints.append(silent_copy(reader))
            until = reader.wait_until - self.start
            self.waits[reader.position] = elapsed, until
            # Only keep the part of a cue that actually plays. A later stop
            # or replacement can cut it short. A carried song starts before 0.
            for kind, (cue, began, duration) in reader.playing.items():
                start = began - self.start
                end = min(until, start + duration)
                if end > elapsed:
                    track = self.cues[kind]
                    if track and track[-1][:2] == (cue, start):
                        track[-1] = cue, start, end
                    else:
                        track.append((cue, start, end))
            reader.advance(reader.wait_until - reader.time)
        self.duration = reader.time - self.start
        if self.duration <= 0:
            raise ValueError('Empty cutscene')
        # The cliff's fixed star mask is relatively expensive. Share the
        # same immutable points across seeks, including ones before the cliff.
        if reader.carpet_cliff and reader.ambience and reader.ambience():
            stars = reader.opening_star_indices()
            for checkpoint in self.checkpoints:
                checkpoint.carpet_stars = stars

    def at(self, seconds):
        seconds = max(0, min(seconds, self.duration))
        index = bisect_right(self.times, seconds) - 1
        player = silent_copy(self.checkpoints[index])
        player.advance(max(0, self.start + seconds - player.time))
        return player

    def elapsed(self, player):
        # A live soundtrack switch preserves the current picture. The selected
        # arrangement can have different deadlines, even for the previous chapters
        # of the introduction. Align on the wait the player is actually showing.
        if player.done:
            return self.duration
        wait = self.waits.get(player.position)
        if wait is None:
            return min(self.duration, max(0, player.time - self.start))
        start, end = wait
        return min(end, max(start, end - (player.wait_until - player.time)))
