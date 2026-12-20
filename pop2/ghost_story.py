"""Story breaks on a victory's existing clock. No film time belongs to the race."""

from bisect import bisect_right
from operator import itemgetter

from pop2.cutscenes import CHAPTERS, CutsceneChapter
from pop2.ghost_pose import BRANCH, RETRY
from pop2.ghost_track import FRAME, Pose
from pop2.story_progress import FRAMES_PER_MINUTE, MAX_STORY_MINUTES, StoryProgress


CHAPTER = {chapter.key: chapter for chapter in CHAPTERS}
# The warning can precede a restart, and the vision occurs inside level 8.
EXITS = {chapter.after_level: chapter for chapter in CHAPTERS
         if chapter.after_level and chapter.key not in ('tree1', 'vision')}


def tree(stage):
    if stage == 0:
        return CHAPTER['tree1']
    # Later reminders are not chapters in the collection. Only the seven
    # fixed variants can follow a restart or exit, never the time-up film.
    return CutsceneChapter(f'tree{stage + 1}', 'The Tree', f'tree-{stage + 1}.json')


def trees(part, following):
    """The story clock spends one frame per sample, even in a slower fight."""
    entrance = part.entrance
    if not -1 <= entrance.stage <= 7:
        return
    if part.number != 4 and not (0 < entrance.minutes <= MAX_STORY_MINUTES
                                 and 0 < entrance.remaining <= FRAMES_PER_MINUTE):
        return  # Missing diagnostics are not evidence of a late first warning.
    story = StoryProgress(tree_stage=entrance.stage)
    expiry = (entrance.minutes - 1) * FRAMES_PER_MINUTE + entrance.remaining
    for visit in part.visits:
        if not part.pose_at(visit.tick).flags & RETRY:
            continue
        frames = bisect_right(part.ends, visit.tick)
        if not story.clock_started:
            # Nothing was spent before the first warning.
            expiry += frames
        elif expiry <= frames:
            continue
        else:
            story.minutes = 1 + (expiry - frames - 1) // FRAMES_PER_MINUTE
        if story.select_scene(part.number, part.number) is not None:
            yield part.start + visit.tick, tree(story.tree_stage)
    if following and part.number not in EXITS:
        # A recorded entrance is stronger evidence than a reconstructed
        # countdown, especially in an assisted run with time adjustments.
        stage = following.entrance.stage
        if part.number == 4 and stage == -1:
            stage = 0
        if story.tree_stage < stage <= 7:
            yield following.start, tree(stage)


def visions(part):
    from pop2.environments import THRONE_COLLAPSE_SEQUENCE, THRONE_ROOM, THRONE_WAKE_SEQUENCE

    last = None
    for index, values in enumerate(FRAME.iter_unpack(part.data)):
        pose = Pose(*values)
        if (last and last.room == pose.room == THRONE_ROOM and last.action == 185
                and last.sequence == THRONE_COLLAPSE_SEQUENCE and pose.sequence == THRONE_WAKE_SEQUENCE
                and not pose.flags & BRANCH):
            yield part.start + part.ends[index - 1], CHAPTER['vision']
        last = pose


def story_cues(track):
    """Return each scene with the first tick *after* it. No simulation or I/O."""
    cues = []
    for n, part in track.levels.items():
        following = track.levels.get(n + 1)
        if following and n in EXITS:
            cues.append((following.start, EXITS[n]))
        if n >= 4:
            cues.extend(trees(part, following))
        if n == 8:
            cues.extend(visions(part))
        if n == 14:
            # Jaffar's spell moves the Prince from native room 2 to 4,
            # restarting him in guard stance. A restore can also move him.
            for previous, visit in zip(part.visits, part.visits[1:]):
                if previous.room == 1 and visit.room == 3:
                    pose = part.pose_at(visit.tick)
                    if pose.sequence == 55 and not pose.flags & BRANCH:
                        cues.append((part.start + visit.tick, CHAPTER['spell']))
            cues.append((track.ticks, CHAPTER['happy']))
    return sorted(cues, key=lambda row: row[0])


def crossed(cues, previous, current):
    """Only walking forward through a cut plays it, never landing after it."""
    i = bisect_right(cues, previous, key=itemgetter(0))
    if i < len(cues) and cues[i][0] <= current:
        return cues[i]
