"""Player-facing story chapters and progress stored with campaign saves."""

from dataclasses import dataclass, field
from pathlib import Path

from pop2.paths import ASSET_DIR


@dataclass(frozen=True)
class CutsceneChapter:
    key: str
    title: str
    program: str
    preview_seconds: float = 6
    after_level: int | None = None


# Complete story programs, with the long opening split at natural boundaries.
# Only the first tree has the mother's warning. Later reminders and time
# expiry stay outside the collection, as do the demo and credits.
CHAPTERS = (
    CutsceneChapter('opening', 'The Young Lovers', 'intro.json', 5),
    CutsceneChapter('opening_titles', 'The Title Screen', 'intro.json', 6),
    CutsceneChapter('opening_story', 'The Palace Escape', 'intro.json', 8),
    CutsceneChapter('voyage', 'The Voyage', 'ending.json', 5, 1),
    CutsceneChapter('discovery', 'The Sleeping Princess', 'discovery.json', 10, 3),
    CutsceneChapter('tree1', "The Mother's Warning", 'tree-1.json', 4.5, 4),
    CutsceneChapter('carpet', 'The Magic Carpet', 'carpet.json', 5, 5),
    CutsceneChapter('vision', "The Mother's Vision", 'throne.json', 20, 8),
    CutsceneChapter('horse', 'The Statue Awakens', 'temple.json', 5, 9),
    CutsceneChapter('tower', 'The Flight Home', 'tower.json', 6, 13),
    # Level 14: Jaffar's spell in the palace (NIS 5) and NIS 11 after his fall.
    CutsceneChapter('spell', 'The Final Battle', 'final_spell.json', 5),
    CutsceneChapter('happy', 'Happily Ever After?', 'happy.json', 38),  # the epilogue's cliffhanger
)
OPENING_KEYS = frozenset(('opening', 'opening_titles', 'opening_story'))
CHAPTER_BY_KEY = {chapter.key: chapter for chapter in CHAPTERS}
CHAPTER_KEYS = frozenset(CHAPTER_BY_KEY)


def ordered_seen(keys):
    """Story unlocks form a chronological prefix, never isolated debug scenes."""
    seen = set()
    for chapter in CHAPTERS:
        if chapter.key not in keys:
            break
        seen.add(chapter.key)
    return seen


@dataclass
class CutsceneCollection:
    # A new game starts with every chapter locked, the opening's three too:
    # each unlocks once the introduction has played it (they were open from
    # the start at first).
    seen: set = field(default_factory=set)
    error: str = ''
    # Chapters the viewer has already shown being revealed in this game. Not saved.
    revealed: set = field(default_factory=set, compare=False)

    @classmethod
    def from_saved(cls, keys, *, clock_started=False):
        # A campaign is saved in play, after its introduction.
        seen = set(keys) | OPENING_KEYS
        # Older lists went straight from discovery to the carpet. Fill this
        # one gap before enforcing the prefix, including after a victory
        # when the clock has reset but the collection has been kept.
        if clock_started or 'carpet' in seen:
            seen.add('tree1')
        return cls(ordered_seen(seen))

    def saved_keys(self, *, clock_started):
        # Older builds reject unknown chapter keys. Omit the redundant key
        # whenever the clock or carpet already records the warning.
        if clock_started or 'carpet' in self.seen:
            return sorted(self.seen - {'tree1'})
        return sorted(self.seen)

    def unlock(self, *keys):
        self.seen = ordered_seen(self.seen | CHAPTER_KEYS.intersection(keys))

    def unlock_through(self, key):
        """A scene seen in play also opens the story before it.

        Every chapter is a mandatory scene, so in a normal campaign the earlier
        ones are already there. After a developer warp they are not, and the
        collection still stays one story told in order, with no gaps.
        """
        keys = [chapter.key for chapter in CHAPTERS]
        if key in keys:
            self.unlock(*keys[:keys.index(key) + 1])

    def admit_saved_progress(self, game):
        """Earlier mandatory scenes in an older save have already been reached.

        This is called only after loading a validated campaign save, never for
        developer room/level jumps or a gallery replay.
        """
        level = game.level.number
        keys = [chapter.key for chapter in CHAPTERS   # the introduction came first
                if chapter.key in OPENING_KEYS
                or (chapter.after_level is not None and level > chapter.after_level)]
        if level == 4 and game.story.clock_started:
            keys.append('tree1')
        if level == 8 and (getattr(game.caverns, 'throne_seen', False)
                           or getattr(game.caverns, 'throne_done', False)):
            keys.append('vision')
        self.unlock(*keys)


def chapter_available(chapter, directory=ASSET_DIR):
    return (Path(directory) / chapter.program).is_file()


def chapter_range(chapter, program):
    """Half-open boundaries from the imported title and story setup operations."""
    if chapter.program != 'intro.json':
        return 0, None
    operations = program['operations']
    title = next(i for i, operation in enumerate(operations) if operation['op'] == 'title')
    setup = next(i for i in range(title + 1, len(operations)) if operations[i]['op'] == 'fill')
    narration = next(i for i in range(setup, len(operations))
                     if operations[i]['op'] == 'text' and operations[i]['args'][1])
    music = next(i for i in range(narration - 1, setup - 1, -1)
                 if operations[i]['op'] == 'sound' and operations[i]['args'][1] == 0)
    # The setup between these chapters waits for the preceding title's music
    # over an empty frame. Reconstruct it silently; start the story with its
    # own song and reveal, retaining all narration and subsequent animation.
    return {'opening': (0, title), 'opening_titles': (title, setup),
            'opening_story': (music, None)}[chapter.key]
