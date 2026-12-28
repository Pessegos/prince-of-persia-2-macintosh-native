"""Reconstruct the user's chosen covers from their imported game resources.

The rectangles refer to an exact 8x enlargement of the native frame, retaining
the half/one-pixel offsets of the supplied crops. No original artwork is shipped.
The covers are kept on disk (.developer-cache) until the code or the imported
files change; the game launches a background process that draws again the ones
gone stale (warm_cutscene_covers), so that the viewer's first opening does not.
This module does not need Tk: that process may run without it.
"""

from PIL import Image, ImageOps

from pop2.cutscenes import CHAPTERS, chapter_available, chapter_range
from pop2.paths import ASSET_DIR
from pop2.playback_preview import PlaybackPreviews


COVER_SIZE = (1024, 576)
COVER_SHOTS = {
    'opening': (33.5, (512, 552, 3584, 2280)),
    'opening_titles': (8.5, (0, 384, 4096, 2688)),
    'opening_story': (62, (512, 496, 3584, 2224)),
    'voyage': (4.5, (512, 496, 3584, 2224)),
    'discovery': (75, (512, 548, 3584, 2276)),
    'tree1': (4.5, (512, 516, 3584, 2244)),
    'carpet': (14.5, (0, 616, 4096, 2920)),
    'vision': (23, (0, 625, 4080, 2920)),
    'horse': (2, (0, 0, 4080, 2295)),
    'tower': (5, (0, 0, 4080, 2295)),
    # Keep the approved unlit pose after the NIS 5 playback timing change.
    'spell': (6.4, (0, 777, 4080, 3072)),
    'happy': (39, (0, 284, 4080, 2579)),
}


def selected_cover(player, key):
    seconds, crop = COVER_SHOTS[key]
    player.advance(seconds)
    frame = player.frame().convert('RGB')
    frame = frame.resize((frame.width * 8, frame.height * 8), Image.Resampling.NEAREST).crop(crop)
    # Retain the supplied composition and proportions inside the card area.
    picture = ImageOps.contain(frame, COVER_SIZE, method=Image.Resampling.NEAREST)
    result = Image.new('RGB', COVER_SIZE, '#101010')
    result.paste(picture, ((result.width - picture.width) // 2,
                          (result.height - picture.height) // 2))
    return result


def chapter_player(chapter, assets, audio=None, *, ambience=None, variant=None, prince=None,
                   horse_meteor=False, carry=None, timing_audio=None):
    from pop2.intro import IntroPlayer, game_song

    # A silent reader still needs the selected arrangement's lengths and markers.
    timing_audio = timing_audio or audio
    music = None
    if chapter.key == 'carpet':
        # FlyinRug starts in gameplay. Use its recorded playhead in the Hall,
        # or its first film marker when watching the chapter on its own.
        from pop2.carpet import OPEN_SONG

        song = game_song(OPEN_SONG, audio=timing_audio)
        elapsed = song['markers']['a']
        if carry and carry[0] == OPEN_SONG and 0 <= carry[1] < song['duration']:
            elapsed = carry[1]
        music = OPEN_SONG, elapsed, song
    elif chapter.key == 'vision' and carry and carry[0] == 181:
        # As in start_vision, the collapse music finishes over the throne.
        song = game_song(181, audio=timing_audio)
        if 0 <= carry[1] < song['duration']:
            music = 181, carry[1], song
    if music and audio is not None:
        audio.play_intro(music[0], 0, offset=music[1])
    start, end = chapter_range(chapter, assets.program)
    if variant is not None and str(variant) not in (assets.program.get('variants') or {}):
        variant = None  # Older imports can have only the default operations.
    player = IntroPlayer(assets, None if start else audio, music, variant=variant, prince=prince,
                         ambience=ambience, horse_meteor=horse_meteor, timing_audio=timing_audio)
    if start:
        # Reconstruct palette/animation and cue clocks silently; resume only
        # sounds still active at this chapter boundary, on private channels.
        player.seek_operation(start, timing_audio=timing_audio)
        player.audio = audio
        if audio is not None:
            resume_chapter_audio(player, audio)
    if end is not None:
        player.operations = player.operations[:end]
    return player


def resume_chapter_audio(player, audio):
    """Only start sounds crossing this instant, including a song carried into the film."""
    for kind, (cue, began, duration) in player.playing.items():
        elapsed = player.time - began
        if 0 <= elapsed < duration:
            audio.play_intro(cue, kind, offset=elapsed)


class ChapterPreviews(PlaybackPreviews):
    frame_sizes = frozenset(((510, 384), (1024, 576)))

    def snapshot(self, index, players=None):
        from pop2.intro import IntroAssets

        chapter = CHAPTERS[index]
        stage = chapter.program.removesuffix('.json')
        if stage not in self.assets:
            self.assets[stage] = IntroAssets(self.directory, program_name=chapter.program)
        player = chapter_player(chapter, self.assets[stage])
        if chapter.key in COVER_SHOTS:
            return selected_cover(player, chapter.key)
        if chapter.key == 'opening':
            first_text = next(i for i, operation in enumerate(player.operations)
                              if operation['op'] == 'text' and operation['args'][1])
            player.seek_operation(first_text)
        player.advance(chapter.preview_seconds)
        return player.frame().crop((0, 0, 510, 384)).convert('RGB')


COVER_NAMESPACE = 'cutscene-covers-v1'


def cover_provider(fingerprint, resources=None, directory=ASSET_DIR):
    """The covers of every chapter, read from the disk cache or drawn (and kept there)."""
    from pop2.playback_navigation import PlaybackPart

    parts = tuple(PlaybackPart(chapter.title, chapter.program.removesuffix('.json'),
                               round(chapter.preview_seconds * 1000)) for chapter in CHAPTERS)
    return ChapterPreviews(resources, parts, None, fingerprint, directory, namespace=COVER_NAMESPACE)


def read_cached_covers(fingerprint=None, directory=ASSET_DIR):
    """Read ahead on a worker with its own provider and no player or UI state."""
    from pop2.preview_cache import preview_fingerprint

    if fingerprint is None:
        fingerprint = preview_fingerprint(directory)
    provider = cover_provider(fingerprint, directory=directory)
    complete = True
    for index, chapter in enumerate(CHAPTERS):
        if chapter_available(chapter, directory) and provider.group((index,), cached_only=True) is None:
            complete = False
    return provider, complete


def warm_cutscene_covers(directory=ASSET_DIR, fingerprint=None):
    """Draw the covers of the imported chapters whose cached ones are stale or missing:
    after an update or an import, all of them took about two and a half seconds on the
    viewer's first opening."""
    from pop2.preview_cache import preview_fingerprint

    provider = cover_provider(preview_fingerprint(directory) if fingerprint is None else fingerprint,
                              directory=directory)
    for index, chapter in enumerate(CHAPTERS):
        if chapter_available(chapter, directory):
            try:
                provider.group((index,))
            except (OSError, ValueError, KeyError, RuntimeError):
                continue   # the viewer reports it
