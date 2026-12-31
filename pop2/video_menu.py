"""Choose a video and its soundtracks without changing the saved replay."""

from dataclasses import replace

from pop2 import menu_theme
from pop2.campaign_timer import format_time
from pop2.clip_estimate import Footage
from pop2.clip_filters import available_filters
from pop2.clip_settings import EFFECTS, ENCODERS, LABELS, QUALITIES, SCALES, Settings, installed_sources
from pop2.clip_story import movie_cues
from pop2.clip_video import Clip, encoder
from pop2.ghost_files import FILE_ERRORS
from pop2.ghost_page import AMBIENCE_MODES, cycle
from pop2.ghost_tools import ToolPage
from pop2.hall_view import CLOSE, DETAILS, FILTER, PANEL, HallView
from pop2.menu_theme import c
from pop2.speedrun_hud import timer_text


ROWS = ('range', 'scale', 'filter', 'ambience', 'quality', 'encoder', 'audio')
CYCLES = {'scale': SCALES, 'quality': QUALITIES, 'encoder': ENCODERS}
CRT_HINTS = {'crt_mac': 'Fine lines.', 'crt_arcade': 'Bold scanlines.',
             'shader_aperture': 'Fine mask.', 'shader_royale': 'Soft glow.'}
EXPORTS = (331, 33, 464, 59)


def row(i):
    y = 69 + 36 * i
    return 48, y, 464, y + 29


def option_row(i):
    y = 66 + 27 * i
    return 48, y, 464, y + 23


def estimate(megabytes):
    if megabytes >= 1000:
        return f'About {megabytes / 1000:.1f} GB'
    if megabytes < 1:
        return 'Under 1 MB'
    return f'About {round(megabytes)} MB'


def filter_hint(settings):
    if settings.filter == 'original':
        return 'Clean pixels. Sharp looks the same here.'
    effect = CRT_HINTS.get(settings.filter)
    if not effect:
        return 'Your shader from Display settings.'
    if settings.quality == 'Maximum':
        return f'{effect} 4:4:4 when available.'
    return f'{effect} Try Maximum for CRT colours.'


def quality_hint(settings):
    if settings.quality == 'Compact':
        return 'Smaller files. May take longer.'
    if settings.quality == 'High':
        return 'Recommended for sharing and YouTube.'
    if settings.filter == 'original':
        return 'Best fidelity. Subtle gains over High.'
    if settings.filter in CRT_HINTS:
        return 'Recommended for fine CRT colours.'
    return 'Preserves fine colour detail.'


class VideoMenu(ToolPage):
    def __init__(self, hall, shaders=None):
        page = hall.speed
        self.videos = hall.library.videos
        self.path = hall.path
        trim = page.ghost.viewer.panel
        self.mp4 = bool(encoder())
        self.message = ''
        if self.mp4:
            self.sources = installed_sources()
            self.settings = (trim.video_settings or Settings.read(self.path)).available(self.sources)
            self.filters = available_filters(shaders)
            if self.settings.filter not in self.filters:
                self.settings = replace(self.settings, filter='original')
                self.message = 'Previous filter missing. Using Original.'
            breaks = page.ghost.viewer.stories.get(trim.track, ())
            self.chapters = tuple(chapter for _, chapter in movie_cues(breaks))
        else:
            # The built-in AVI writer only exports the trim with game effects.
            self.sources = (EFFECTS,)
            self.settings = Settings(tracks=self.sources)
            self.filters = {}
            self.chapters = ()
        self._footage = {}
        self.ranges = ('Clip', 'Full run') if self.mp4 else ('Clip',)
        if self.chapters:
            self.ranges += ('Full + story',)
        self.range = 'Clip'
        self.section = 'options'
        self.return_focus = 'exports'
        super().__init__(page)
        page.focus = 'save_video'

    def dispose(self):
        self.parent.dispose()

    @property
    def full(self):
        return self.range != 'Clip'

    @property
    def story(self):
        if self.range == 'Full + story':
            return 'victory' if any(c.key == 'happy' for c in self.chapters) else 'run'
        return ''

    @property
    def start(self):
        return 0 if self.full else self.parent.start

    @property
    def stop(self):
        return self.parent.track.ticks if self.full else self.parent.stop

    @property
    def estimated_size(self):
        # The trim and the recording stay fixed until we leave this page.
        # Reuse the sampled poses when changing filters or audio tracks.
        if self.range not in self._footage:
            self._footage[self.range] = Footage.recording(
                self.parent.track, self.start, self.stop, self.chapters if self.story else ())
        return self._footage[self.range].megabytes(self.settings)

    @property
    def cycles(self):
        if self.section != 'options':
            return ()
        return (*CYCLES, 'filter', 'range', 'ambience') if self.mp4 else ('ambience',)

    def cycle_ambience(self, step=1):
        if self.section == 'options':
            self.message = ''
            self.parent.cycle_ambience(step)

    @property
    def controls(self):
        if self.section == 'exports':
            return self.videos.controls
        if self.section == 'tracks':
            items = {}
            for i, key in enumerate(LABELS):
                if key in self.sources:
                    _, y, _, bottom = row(i)
                    items[key] = (48, y, 316, bottom)
                    items['main_' + key] = (325, y, 464, bottom)
            if len(self.sources) > 1:
                items.update(all_tracks=FILTER, solo=DETAILS)
            return {**items, 'back': CLOSE}
        items = {}
        if self.mp4:
            items.update({key: option_row(i) for i, key in enumerate(ROWS)})
        else:
            items['ambience'] = option_row(5)
        items.update(save_video=DETAILS, back=CLOSE)
        items['exports'] = EXPORTS
        return items

    def close(self, page):
        if self.section == 'tracks':
            self.section, page.focus = 'options', 'audio'
        elif self.section == 'exports':
            if not self.videos.back(page):
                self.section, page.focus = 'options', self.return_focus
        else:
            if self.mp4:
                self.parent.video_settings = self.settings
            return super().close(page)
        self.message = ''
        return 'changed'

    def show_exports(self, page, job=None):
        self.section, self.return_focus = 'exports', page.focus
        self.videos.open(page, job)

    def export(self, page, destination):
        viewer = page.ghost.viewer
        name, path = self.filters[self.settings.filter] if self.mp4 else ('', '')
        clip = Clip(self.parent.track, viewer.resources, self.start, self.stop,
                    self.parent.ambience, self.settings, self.full, path, self.story)
        try:
            job = self.videos.queue.submit(clip, destination)
        except FileExistsError:
            self.message = 'Another export is using this file.'
        except FILE_ERRORS + (RuntimeError, MemoryError):
            self.message = 'Cannot export. Try a different folder.'
        else:
            if self.mp4:
                self.settings.save(self.path)
                job.filter_name = name
            self.show_exports(page, job)
            return True
        return False

    def track(self, key):
        current = self.settings
        if key == 'all_tracks':
            others = [t for t in self.sources if t not in current.tracks]
            self.settings = replace(current, tracks=(*current.tracks, *others))
        elif key == 'solo':
            self.settings = replace(current, tracks=current.tracks[:1])
        elif key.startswith('main_'):
            self.settings = current.include(key[5:], primary=True)
        else:
            self.settings = current.include(key)
            if current == self.settings:
                self.message = 'Choose another track first.'

    def activate(self, page, *, step=1, x=None):
        self.message = ''
        key = page.focus
        if key == 'back':
            return self.close(page)
        if self.section == 'exports':
            return self.videos.activate(page)
        if key not in self.controls:
            return 'changed'
        if self.section == 'tracks':
            self.track(key)
        elif key == 'range':
            self.range = cycle(self.ranges, self.range, step)
        elif key == 'ambience':
            self.cycle_ambience(step)
        elif key in CYCLES or key == 'filter':
            choices = self.filters if key == 'filter' else CYCLES[key]
            value = cycle(choices, getattr(self.settings, key), step)
            self.settings = replace(self.settings, **{key: value})
        elif key == 'audio':
            self.section, page.focus = 'tracks', self.settings.tracks[0]
        elif key == 'exports':
            self.show_exports(page)
        elif key == 'save_video':
            return 'save_video'
        return 'changed'

    def focus(self, page, target):
        if super().focus(page, target):
            self.message = ''
            return True
        return False

    def key(self, page, key, backwards):
        if self.section == 'exports' and key in ('Prior', 'Next'):
            self.videos.step(page, 1 if key == 'Prior' else -1)
            return 'changed'
        if key in ('Left', 'Right') and page.focus in self.cycles:
            return self.activate(page, step=-1 if key == 'Left' else 1)
        if self.section == 'tracks':
            main = page.focus.startswith('main_')
            source = page.focus.removeprefix('main_')
            if source in self.sources:
                if key in ('Left', 'Right'):
                    self.focus(page, source if main else 'main_' + source)
                    return 'changed'
                if key in ('Up', 'Down'):
                    index = self.sources.index(source) + (-1 if key == 'Up' else 1)
                    if 0 <= index < len(self.sources):
                        self.focus(page, ('main_' if main else '') + self.sources[index])
                    else:
                        self.focus(page, 'all_tracks' if index > 0 and 'all_tracks' in self.controls else 'back')
                    return 'changed'
        return super().key(page, key, backwards)

    def draw(self, menu, font):
        page = menu.hall_page.speed
        view = HallView(menu, self.background, font)
        view.page = page
        if self.section == 'tracks':
            self.draw_tracks(view, page.focus)
        elif self.section == 'exports':
            self.videos.draw(view)
        else:
            self.draw_options(view, page.focus)
        menu_theme.watermark(view.image, PANEL)
        return view.image

    def draw_tracks(self, view, focus):
        view.title('Audio tracks')
        tracks = self.settings.tracks
        for i, (key, name) in enumerate(LABELS.items()):
            _, y, _, bottom = row(i)
            mid = (y + bottom) // 2
            if key not in self.sources:
                view.text(name, 86, mid, view.muted, 'left', 220)
                view.text('Not installed', 394, mid, view.muted, width=128)
                continue
            view.button(key, '')
            view.draw.rectangle((60, mid - 7, 74, mid + 7), fill=c('#191919'), outline=view.muted)
            if key in tracks:
                view.diamond(67, mid, view.gold, 5)
            view.text(name, 86, mid, view.gold if focus == key else view.white, 'left', 220)
            primary = 'main_' + key
            view.button(primary, '')
            if key == tracks[0]:
                view.diamond(349, mid, view.gold, 4)
                view.text('Main', 402, mid, view.gold)
            else:
                view.text('Set main', 394, mid, view.gold if focus == primary else view.white)
        hint = 'All tracks include game effects.'
        if focus.startswith('main_'):
            hint = 'This track plays first when you open the video.'
        elif focus == 'solo':
            hint = 'Keep just the main track.'
        elif len(self.sources) == 1:
            hint = 'Install music from Sound to add more tracks.'
        view.text(self.message or hint, 256, 265, view.muted, width=412)
        if 'all_tracks' in view.boxes:
            view.button('all_tracks', 'Select all')
            view.button('solo', 'Only main')
        view.button('back', 'Done')

    def draw_options(self, view, focus):
        view.title('Export video', center=243, radius=80)
        view.text('MP4' if self.mp4 else 'AVI', 101, 46, view.white)
        view.button('exports', self.videos.title)
        length = self.stop - self.start
        settings = self.settings
        scale, tracks = settings.scale, settings.tracks
        ambience = self.parent.ambience
        if self.mp4:
            labels = ('Range', 'Resolution', 'Filter', 'Ambient Effects', 'Quality', 'Encoder', 'Audio')
            primary = LABELS[tracks[0]]
            detail, range_hint = format_time(length), 'Full run uses the entire open replay.'
            if self.story:
                count = len(self.chapters)
                detail = '1 scene' if count == 1 else f'{count} scenes'
                range_hint = ('Intro, story, ending and credits.' if self.story == 'victory'
                              else 'Intro and scenes reached so far.')
            elif self.chapters:
                range_hint = ('Gameplay only. Next adds cutscenes.' if self.full
                              else 'Your trim. Cycle for the full replay.')
            values = (self.range + '    ' + detail,
                      f'{scale}x    {512*scale} x {384*scale}', self.filters[settings.filter][0],
                      AMBIENCE_MODES[ambience], settings.quality, settings.encoder,
                      f'{len(tracks)} tracks' if len(tracks) > 1 else primary)
            rows = zip(ROWS, labels, values, strict=True)
            hint = {
                'range': range_hint,
                'scale': 'Larger pictures take more space.',
                'filter': filter_hint(settings),
                'quality': quality_hint(settings),
                'encoder': {'Auto': ('Tries 4:4:4 first, even on the CPU.' if settings.quality == 'Maximum'
                                     else 'Checks local speed and picks an encoder.'),
                            'GPU': 'Uses the CPU if the card cannot encode.',
                            'CPU': ('CPU encoding. Filters still use the GPU.' if settings.filter != 'original'
                                    else 'Encodes on the CPU. Can take longer.')}[settings.encoder],
                'audio': 'Main track    ' + primary,
                'back': 'Return to the trim without losing your cut.',
                'exports': 'Pause, cancel or open your videos.',
            }.get(focus, 'Keep playing while it saves.')
            view.text(estimate(self.estimated_size), 114, 309, view.gold, width=128)
        else:
            view.text('Clip    ' + format_time(length), 256, 101, view.gold, width=400)
            view.text('512 x 384', 256, 143, view.white)
            view.text('Motion JPEG    Effects only', 256, 174, view.white, width=404)
            rows = [('ambience', 'Ambient Effects', AMBIENCE_MODES[ambience])]
            view.text('FFmpeg unavailable. Saving as AVI.', 256, 238, view.muted, width=408)
            hint = 'Keep playing while it saves.'
        for key, label, value in rows:
            view.button(key, '')
            _, top, _, bottom = view.boxes[key]
            y = (top + bottom) // 2
            width = 218 if key == 'ambience' else 127
            view.text(label, 62, y, view.gold if focus == key else view.white, 'left', width)
            if key == 'range' and self.story:
                # The game's '+' glyph is a trademark. Reuse the split timer's sign.
                line = timer_text(view.font, value, view.gold)
                view.image.alpha_composite(line, (450 - line.width, y - 6))
            else:
                view.text(value, 450, y, view.gold, 'right', 251)
        if focus == 'ambience':
            hint = {None: 'Alt-A    Follow changes in the replay.',
                    True: 'Alt-A    Add effects where available.',
                    False: 'Alt-A    Skip ambient effects.'}[ambience]
        view.text(self.message or hint, 256, 265, view.muted, width=412)
        view.button('save_video', 'Export')
        view.button('back', 'Back')
