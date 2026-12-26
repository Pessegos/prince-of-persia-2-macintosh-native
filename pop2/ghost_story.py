"""Story breaks on a victory's existing clock. No film time belongs to the race."""

from bisect import bisect_right
from operator import itemgetter

from pop2.cutscenes import CHAPTER_BY_KEY, CHAPTERS, CutsceneChapter
from pop2.ghost_pose import BRANCH, MIRROR, RETRY
from pop2.ghost_stage import AMBIENCE
from pop2.ghost_track import FRAME, Pose
from pop2.story_progress import FRAMES_PER_MINUTE, MAX_STORY_MINUTES, StoryProgress


# The warning can precede a restart, and the vision occurs inside level 8.
EXITS = {chapter.after_level: chapter for chapter in CHAPTERS
         if chapter.after_level and chapter.key not in ('tree1', 'vision')}


def tree(stage):
    if stage == 0:
        return CHAPTER_BY_KEY['tree1']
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
            yield part.start + part.ends[index - 1], CHAPTER_BY_KEY['vision']
        last = pose


def story_cues(track, *, victory=True):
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
                        cues.append((part.start + visit.tick, CHAPTER_BY_KEY['spell']))
            if victory:
                cues.append((track.ticks, CHAPTER_BY_KEY['happy']))
    return sorted(cues, key=lambda row: row[0])


def crossed(cues, previous, current):
    """Only walking forward through a cut plays it, never landing after it."""
    i = bisect_right(cues, previous, key=itemgetter(0))
    if i < len(cues) and cues[i][0] <= current:
        return cues[i]


def recorded_air(part, index):
    groups = part.stage.at(index)
    return bool(groups and groups['player'][0][-1] & AMBIENCE)


def saw_meteor(part, override):
    """The horse can be reached on foot or by leaping past the shooting star."""
    from pop2.ruins_ambience import HORSE_ROOM, HORSE_STAR_DELAY_TICKS

    end = len(part.ends)
    for visit in reversed(part.visits):
        start = bisect_right(part.ends, visit.tick)
        if visit.room == HORSE_ROOM and end - start > HORSE_STAR_DELAY_TICKS:
            if override is True:
                return True
            seen = 0
            for i in range(start, end):
                seen = seen + 1 if recorded_air(part, i) else 0
                if seen > HORSE_STAR_DELAY_TICKS:
                    return True
        if part.pose_at(visit.tick).flags & BRANCH:
            break
        end = start
    return False


def scene_options(viewer, chapter):
    """Use the last recorded pose before the break, even at a level exit."""
    tick = int(viewer.position) - 1
    part = viewer.track.section_at(tick)
    local = tick - part.start
    recorded = recorded_air(part, bisect_right(part.ends, local))
    options = {'ambience': lambda: recorded if viewer.ambience is None else viewer.ambience}
    if viewer.sound and chapter.key in ('vision', 'carpet'):
        options['carry'] = viewer.sound.song_before(tick + 1)
    if chapter.key == 'vision':
        from pop2.coordinates import native_x
        from pop2.terrain import floor_y

        pose = part.pose_at(local)
        options.update(variant=0 if pose.flags & MIRROR else -1,
                       prince=(native_x(pose.target_x), floor_y(pose.row) + pose.current_y))
    elif chapter.key == 'horse':
        options['horse_meteor'] = not saw_meteor(part, viewer.ambience)
    return options
