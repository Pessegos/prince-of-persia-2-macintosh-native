"""Insert the Hall viewer's untimed chapters on an independent MP4 clock."""

from dataclasses import dataclass
from math import ceil
from struct import error as StructError
from types import SimpleNamespace

from PIL import Image

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.clip_audio import SAMPLES
from pop2.clip_scene_audio import SceneAudio
from pop2.clip_video import StoryError
from pop2.cutscene_covers import chapter_player
from pop2.cutscene_timeline import ChapterTimeline
from pop2.cutscenes import CutsceneChapter
from pop2.ghost_sound import Soundtrack
from pop2.ghost_story import scene_options, story_cues
from pop2.intro import IntroAssets, IntroPlayer, MAC_TICKS_PER_SECOND
from pop2.paths import ASSET_DIR
from pop2.render_opening import ROOM_ORIGIN_X, ROOM_WIDTH, VIEWPORT_HEIGHT, VIEWPORT_WIDTH


FILM_ERRORS = (OSError, ValueError, LookupError, RuntimeError, TypeError, StopIteration,
               ArithmeticError, StructError, AttributeError)
INTRO = CutsceneChapter('intro', 'Introduction', 'intro.json')
CREDITS = CutsceneChapter('credits', 'Credits', 'attract.json')


def movie_cues(breaks):
    """Keep the replay's cuts intact. Only a victory ends with the original credits."""
    if not breaks:
        return []
    result = [(0, INTRO), *breaks]
    at, last = breaks[-1]
    if last.key == 'happy':
        result.append((at, CREDITS))
    return result


def _player(chapter, options, audio):
    if chapter == CREDITS:
        from pop2.attract import CreditsAssets, CreditsPlayer, read_attract

        return CreditsPlayer(CreditsAssets(read_attract(ASSET_DIR / chapter.program)))
    assets = IntroAssets(program_name=chapter.program)
    if chapter == INTRO:
        # The gallery splits this into three clips and skips the wait after
        # the title. Play the continuous opening with its original sound clock.
        return IntroPlayer(assets, timing_audio=audio)
    return chapter_player(chapter, assets, timing_audio=audio, **options)


def _spans(player, seconds=None):
    """Keep palette fades and moving overlays. A held picture costs at most
    one packet per second, even while the narrator is speaking.
    """
    base = player.time
    # Credits have their own clock. Include the first fully black picture
    # when their final fade ends instead of cutting a tick short.
    stop = None if seconds is None else ceil(seconds * TICKS_PER_SECOND - 1e-8)
    first, tick = 0, 1
    revision = player.revision
    while (not player.done if stop is None else tick < stop):
        player.advance(max(0, base + tick / TICKS_PER_SECOND - player.time))
        if player.revision != revision or tick - first >= TICKS_PER_SECOND:
            yield first, tick - first
            first, revision = tick, player.revision
        tick += 1
    yield first, tick - first


@dataclass(frozen=True)
class Scene:
    at: int  # First gameplay tick AFTER the film, or the end of the run.
    chapter: object
    options: dict
    spans: tuple
    cues: dict
    fade_out: float = 0
    handoff: tuple | None = None

    @property
    def ticks(self):
        return sum(self.spans[-1])

    @classmethod
    def prepare(cls, reader, chapter, audio):
        # Discard each interpreter, its art and seek checkpoints before
        # loading the next. The encoder needs the count and final duration
        # in advance, including when a device retry replays the whole job.
        try:
            options = {} if chapter in (INTRO, CREDITS) else scene_options(reader, chapter)
            player = _player(chapter, options, audio)
            if chapter == CREDITS:
                spans = tuple(_spans(player))
                program = player.assets.program
                cues = {0: [(program['song'], 0, player.time)], 1: []}
                return cls(reader.position, chapter, options, spans, cues,
                           program['fade_ticks'] / MAC_TICKS_PER_SECOND)
            timeline = ChapterTimeline(player)
            spans = tuple(_spans(player, timeline.duration))
            handoff = audio.handoff(chapter, timeline, sum(spans[-1]))
            return cls(reader.position, chapter, options, spans, timeline.cues, handoff=handoff)
        except FILM_ERRORS as error:
            raise StoryError(chapter.key) from error

    def pictures(self, audio):
        try:
            player = _player(self.chapter, self.options, audio)
            base = player.time
            end = 0
            for tick, duration in self.spans:
                if tick + duration > end:
                    start, end = tick, min(tick + 4 * TICKS_PER_SECOND, self.ticks)
                    sound = audio.window(self.cues, start, end, fade_out=self.fade_out)
                a, b = (tick - start) * SAMPLES * 4, (tick + duration - start) * SAMPLES * 4
                player.advance(max(0, base + tick / TICKS_PER_SECOND - player.time))
                # The viewer centres the 510 painted columns of the 512-wide
                # NIS surface. Match it before applying the same filter as gameplay.
                frame = Image.new('RGB', (VIEWPORT_WIDTH, VIEWPORT_HEIGHT))
                frame.paste(player.frame().crop((0, 0, ROOM_WIDTH, VIEWPORT_HEIGHT)), (ROOM_ORIGIN_X, 0))
                yield frame, duration, [pcm[a:b] for pcm in sound]
        except FILM_ERRORS as error:
            raise StoryError(self.chapter.key) from error


def prepare(clip, intervals, mixer, progress):
    # Derive the chapters locally from the frozen run, never accept paths
    # or chapter IDs from a replay. A partial visit to 14 is not a win.
    cues = story_cues(clip.track, victory=clip.story == 'victory')
    starts = {tick for tick, _ in intervals}
    starts.add(clip.stop)
    if not cues or any(at not in starts or at <= 0 for at, _ in cues):
        raise StoryError('No matching story break')
    sound = Soundtrack(clip.track, None, scenes=cues)
    audio = SceneAudio(mixer)
    result = []
    for at, chapter in movie_cues(cues):
        if progress:
            progress(0)
        reader = SimpleNamespace(track=clip.track, position=at, sound=sound, ambience=clip.ambience)
        result.append(Scene.prepare(reader, chapter, audio))
    return result


def interleave(game, scenes, mixer):
    """Gameplay keeps its original reader and sample positions across a cut."""
    audio = SceneAudio(mixer)
    films = iter(scenes)
    scene = next(films, None)
    for tick, picture, duration, sound in game:
        while scene and scene.at == tick:
            yield from scene.pictures(audio)
            scene = next(films, None)
        yield picture, duration, sound
    while scene:
        yield from scene.pictures(audio)
        scene = next(films, None)
