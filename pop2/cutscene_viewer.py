"""Isolated story replay: private players and audio channels over a paused game."""

from dataclasses import dataclass
from functools import partial
import logging
import math
from struct import error as StructError
import time
from tkinter import TclError

from PIL import Image

from pop2.audio import DOS_SPEAKER_MUSIC, scene_sound_key
from pop2.cutscene_bar import ChapterBar
from pop2.cutscene_covers import chapter_player, cover_provider, resume_chapter_audio
from pop2.cutscene_scrub import ChapterScrub
from pop2.cutscene_timeline import ChapterTimeline
from pop2.cutscenes import CHAPTER_BY_KEY, CHAPTERS, CutsceneCollection, chapter_available, chapter_range
from pop2.display_filters import screen_filter
from pop2.scene_music import crossfade_music


LOG = logging.getLogger(__name__)
FILM_ERRORS = (OSError, ValueError, LookupError, RuntimeError, TypeError, StopIteration, ArithmeticError, StructError)


class ReplayAudio:
    """Borrow decoded sounds, never the paused game's channels or audio state."""

    def __init__(self, engine, enabled=True):
        self.playback = self
        self.channels = {}
        self.engine = engine
        self.music_source = getattr(engine, 'music_source', None)
        self.music_tail = None
        self.scrub = None
        self.alternates = {}
        self.mixer = None
        self.enabled = enabled
        backend = getattr(engine, 'playback', None)
        mixer = getattr(backend, 'mixer', None)
        if mixer is None or not mixer.get_init():
            return
        count = mixer.get_num_channels()
        if not isinstance(count, int):  # Window-free/audio test backends.
            return
        self.mixer, self.first_channel = mixer, count
        self.sounds = backend.sounds
        mixer.set_num_channels(count + 2)
        self.channels = {bus: mixer.Channel(count + index) for index, bus in enumerate(('music', 'effect'))}
        # The Options page's volumes, as the game's own buses play.
        bus_volume = getattr(engine, 'bus_volume', None)
        if callable(bus_volume):
            for bus, channel in self.channels.items():
                channel.set_volume(bus_volume(bus))

    def music_source_available(self, source):
        return self.engine is not None and self.engine.music_source_available(source)

    def set_music_source(self, source):
        if source == self.music_source or not self.music_source_available(source):
            return False
        if self.scrub is not None:
            # Silence the old bank now. Keep the last pointer sample until
            # the next motion so a single step can preview the new source.
            self.scrub.stop()
        if source == DOS_SPEAKER_MUSIC:
            self.stop('effect')
        self.music_source = source
        self.alternates.clear()
        return True

    def song_metadata(self, cue):
        if hasattr(self.engine, 'song_metadata'):
            return self.engine.song_metadata(cue, source=self.music_source)

    def scene_metadata(self, sounds):
        if hasattr(self.engine, 'scene_metadata'):
            return self.engine.scene_metadata(sounds, source=self.music_source)
        return dict(sounds)

    def sample_key(self, resource_id, kind):
        key = scene_sound_key(resource_id, kind)
        return key if key in self.sounds else resource_id

    def sample(self, cue):
        if self.music_source == getattr(self.engine, 'music_source', None):
            return self.sounds[cue]
        # A private choice must not replace the bank or stop voices under a paused game.
        if cue not in self.alternates:
            entry = self.engine.soundtrack_entry(cue, self.music_source)
            original = self.engine.soundtrack_entry(cue, self.engine.music_source)
            if entry is None or entry is original:
                return self.sounds[cue]
            self.alternates[cue] = self.sounds.alternate(
                cue, self.engine.directory / entry['file'], entry.get('music_db', 0))
        return self.alternates[cue]

    def switch_scene_song(self, resource_id, offset):
        if not self.channels or not self.enabled or not self.channels['music'].get_busy():
            return False
        cue = self.sample_key(resource_id, 0)
        entry = self.engine.soundtrack_entry(cue, self.music_source)
        if not entry or entry.get('silent'):
            return False
        return crossfade_music(self, self.sample(cue), offset, self.engine.bus_volume('music'))

    def play_intro(self, resource_id, kind, offset=0):
        if not self.channels or not self.enabled:
            return
        sound = self.sample(self.sample_key(resource_id, kind))
        if offset:
            rate, bits, channels = self.mixer.get_init()
            start = int(max(0, offset) * rate) * (abs(bits) // 8) * channels
            remaining = memoryview(sound).cast('B')[start:]
            if not remaining:
                self.stop('music' if kind == 0 else 'effect')
                return
            sound = self.mixer.Sound(buffer=remaining)
        self.channels['music' if kind == 0 else 'effect'].play(sound)

    def stop(self, bus):
        if bus in self.channels:
            self.channels[bus].stop()
        if bus == 'music' and self.music_tail is not None:
            self.music_tail.stop()

    def pause(self, paused):
        for channel in self.channels.values():
            (channel.pause if paused else channel.unpause)()
        if self.music_tail is not None:
            (self.music_tail.pause if paused else self.music_tail.unpause)()

    def scrub_to(self, root, timeline, position, now):
        if not self.enabled or not self.channels:
            return
        if self.scrub is None:
            device = self.mixer.get_init()
            if not device or device[1] != -16 or not any(c.get_volume() for c in self.channels.values()):
                return
            # Pressing the button establishes the origin. A click alone has
            # no preview sound, even when it jumps across the whole chapter.
            self.scrub = ChapterScrub(root, self, timeline, position, now)
            return
        if self.scrub.sound.timeline is not timeline:
            last, previous = self.scrub.motion.samples[-1]
            fraction = previous / self.scrub.sound.timeline.duration
            self.scrub = ChapterScrub(root, self, timeline, fraction * timeline.duration, last)
        self.scrub.move(position, now)

    def stop_scrub(self):
        if self.scrub is not None:
            self.scrub.stop()
            self.scrub = None

    def close(self):
        self.stop_scrub()
        if not self.channels:
            return
        channels = list(self.channels.values())
        if self.music_tail is not None:
            channels.append(self.music_tail)
        self.channels.clear()
        self.alternates.clear()
        self.music_tail = None
        if self.mixer is not None and self.mixer.get_init():
            for channel in channels:
                channel.stop()
            if self.mixer.get_num_channels() == self.first_channel + len(channels):
                self.mixer.set_num_channels(self.first_channel)


@dataclass
class CutsceneReplay:
    chapter: object
    player: object
    audio: object
    last_at: float
    paused: bool = False
    started_at: float = 0.0
    route: object = None
    backdrop: object = None
    bar: ChapterBar | None = None
    queued_audio: bool = False

    @property
    def dragging(self):
        return self.bar is not None and self.bar.dragging

    def timeline(self):
        # A soundtrack hotkey can change the length of this chapter or its
        # start within the opening. Leave the playing interpreter untouched.
        bar = self.bar
        if bar.timeline.source != self.audio.music_source:
            reader = chapter_player(self.chapter, self.player.assets, timing_audio=self.audio,
                                    ambience=self.player.ambience)
            bar.timeline = ChapterTimeline(reader)
            bar.picture = None
        return bar.timeline

    def seek(self, seconds):
        if not self.queued_audio:
            self.audio.stop('music')
            self.audio.stop('effect')
        self.queued_audio = True
        self.player = self.timeline().at(seconds)
        self.player.audio = self.audio

    def resume_audio(self):
        if self.queued_audio:
            if self.player.pending_soundtrack:
                # The player was parked silently at a seek point. There is
                # no running channel to crossfade when resuming this picture.
                self.seek(self.timeline().elapsed(self.player))
            if not self.player.done:
                resume_chapter_audio(self.player, self.audio)
            self.queued_audio = False
        else:
            self.audio.pause(False)
            if self.player.pending_soundtrack:
                self.player.change_soundtrack()


OPENING_ORDER = ('opening', 'opening_titles', 'opening_story')


class CutsceneControls:
    def init_cutscene_viewer(self):
        self.cutscene_collection = CutsceneCollection()
        self.cutscene_fresh = set()   # chapters unlocked by playing them since the viewer was last open
        self.cutscene_campaign_active = True
        self.cutscene_replay = None
        self.cutscene_after_id = None
        self.cutscene_gallery_after_id = None
        self.cutscene_watch = None   # (chapter key, its player) while a campaign scene plays

    def mark_cutscene_seen(self, key):
        if not getattr(self, 'cutscene_campaign_active', True):
            return
        collection = getattr(self, 'cutscene_collection', None)
        if collection is None:
            collection = self.cutscene_collection = CutsceneCollection()
        before = set(collection.seen)
        collection.unlock_through(key)
        if not hasattr(self, 'cutscene_fresh'):
            self.cutscene_fresh = set()
        # Only a chapter this play opens is revealed. The introduction that
        # follows the victory replays the opening of a collection that already
        # holds it: revealing its chapters again showed them locked.
        self.cutscene_fresh |= (collection.seen - before) - collection.revealed

    def watch_cutscene(self, key):
        """A chapter begins in the campaign: it is unlocked at once, and the
        viewer reveals it the next time it opens. The opening is one program in
        three chapters, so each of them is unlocked as it begins: the first
        version unlocked all three as the introduction began. Unlocking a scene
        only once it had ended was tried and rejected by the user: the happy
        ending, last of all, would then appear only in the game that follows."""
        self.update_cutscene_watch()
        self.cutscene_watch = None
        if key not in OPENING_ORDER:
            self.mark_cutscene_seen(key)
            return
        self.cutscene_watch = key, getattr(self, 'intro', None)
        self.update_cutscene_watch()

    def watch_story_scene(self, program_name):
        chapter = next((chapter for chapter in CHAPTERS if chapter.program == program_name), None)
        if chapter is not None:
            self.watch_cutscene(chapter.key)

    def reset_cutscene_tracking(self):
        """Drop the previous campaign's playing chapter and pending reveals."""
        self.cutscene_watch = None
        self.cutscene_fresh = set()

    def update_cutscene_watch(self):
        """Unlock each of the opening's chapters that has begun; the ones a skip
        passes over count as well, as a loaded save always has all three."""
        watch = getattr(self, 'cutscene_watch', None)
        if watch is None:
            return
        key, player = watch
        order = OPENING_ORDER[OPENING_ORDER.index(key):]
        playing = (player is not None and getattr(self, 'intro', None) is player
                   and not getattr(player, 'done', False))
        if not playing:
            self.cutscene_watch = None
            for chapter in order:
                self.mark_cutscene_seen(chapter)
            return
        program = {'operations': player.operations}
        for chapter in order:
            start = chapter_range(CHAPTER_BY_KEY[chapter], program)[0]
            if start and player.position <= start:   # not begun yet
                self.cutscene_watch = chapter, player
                return
            self.mark_cutscene_seen(chapter)
        self.cutscene_watch = None

    def open_cutscene_viewer(self, *, developer=False):
        from pop2.cutscene_gallery import CutsceneGallery

        if self.game_menu is None:
            self.open_game_menu(render=False)
        self.dispose_screenshot_gallery()
        self.cancel_cutscene_gallery_tick()
        self.game_menu.show_page('cutscenes')
        self.game_menu.return_to_menu = True
        # The covers, cards and text drawn last time are kept for the next opening.
        caches = getattr(self, 'cutscene_viewer_caches', None)
        if caches is None:
            caches = self.cutscene_viewer_caches = {'text_cache': {}, 'image_cache': {}, 'card_cache': {}}
        gallery = self.game_menu.cutscene_viewer = CutsceneGallery(
            self.cutscene_collection, self.cutscene_preview, developer=developer, **caches)
        gallery.select_latest()   # a reveal below selects its first chapter instead
        self.pause_resume_keys.update(self.window_keys_down)
        # Warm the source thumbnails before scrolling begins: loading a newly
        # exposed story program must not stall the moving shelf. Locked
        # chapters need theirs too, for the veiled blocks they show.
        for index, chapter in enumerate(CHAPTERS):
            if chapter_available(chapter):
                try:
                    self.cutscene_preview(index)
                except (OSError, ValueError, KeyError, RuntimeError):
                    pass  # The card and replay action provide the import error.
        self.update_cutscene_watch()
        fresh = getattr(self, 'cutscene_fresh', set())
        # Reveal only chapters present in the current collection.
        fresh &= self.cutscene_collection.seen
        if not developer and fresh:
            gallery.begin_reveal(index for index, chapter in enumerate(CHAPTERS) if chapter.key in fresh)
            self.cutscene_collection.revealed |= fresh
            fresh.clear()
        self.take_cutscene_shelf(gallery)
        self.redraw_menu()   # from F1, over the game's picture kept under the menu
        self.cutscene_viewer_ground = self.screenshot_viewport, gallery.background_cache
        if gallery.reveal:
            self.schedule_cutscene_gallery()

    def take_cutscene_shelf(self, gallery):
        """Give a viewer just opened the page's ground and its shelf of cards as they were
        drawn last while the menu was open (by F1's warm-up or a viewer left for F1): at
        3440x1440 they took about 45 ms to draw. Their keys say what they were drawn for:
        a viewer that differs draws its own. A shelf on which chapters are being revealed
        is the viewer's own, drawn with the veils it reveals."""
        ground = getattr(self, 'cutscene_viewer_ground', None)
        if ground is not None and ground[0] is self.screenshot_viewport:
            gallery.background_cache = ground[1]
        if not gallery.reveal:
            gallery.grid_cache = getattr(self, 'cutscene_viewer_shelf', None)

    def keep_cutscene_shelf(self, gallery):
        """Remember the viewer's shelf once no chapter on it is being revealed."""
        if gallery.grid_cache is not None and not gallery.reveal and not gallery.reveal_drawn:
            self.cutscene_viewer_shelf = gallery.grid_cache

    def prepare_cutscene_shelf_photo(self):
        """The photo of the shelf the viewer would show now, made with the pixels Tk prepares
        for the window (about 40 ms at 3440x1440), so that the viewer shows it at once."""
        from PIL import ImageTk
        from pop2.window_controls import game_display, photo_holder

        if screen_filter(game_display(self, background=True)[0]):
            return  # the tube's grille stays fixed while the shelf moves

        shelf = getattr(self, 'cutscene_viewer_shelf', None)
        kept = getattr(self, '_cutscene_gallery_grid_photo', None)
        if shelf is None or kept is not None and kept[0] is shelf[1]:
            return
        photo = ImageTk.PhotoImage(shelf[1])
        self.drop_cutscene_shelf_holder()
        self._cutscene_gallery_grid_photo = shelf[1], photo
        self._cutscene_shelf_holder = photo_holder(self.canvas, photo)

    def drop_cutscene_shelf_holder(self):
        holder = getattr(self, '_cutscene_shelf_holder', None)
        self._cutscene_shelf_holder = None
        if holder is not None:
            try:
                holder.destroy()
            except TclError:
                pass

    def active_cutscene_gallery(self):
        menu = getattr(self, 'game_menu', None)
        if menu is not None and menu.page == 'cutscenes' and self.cutscene_replay is None:
            return menu.cutscene_viewer
        return None

    def redraw_cutscene_gallery(self):
        self.present_viewport()
        self.schedule_cutscene_gallery()

    def cancel_cutscene_gallery_tick(self):
        pending = getattr(self, 'cutscene_gallery_after_id', None)
        self.cutscene_gallery_after_id = None
        if pending is not None:
            try:
                self.root.after_cancel(pending)
            except TclError:
                pass

    def schedule_cutscene_gallery(self):
        from pop2.display_refresh import window_refresh_rate
        from pop2.menu_animation import MenuFrameClock

        gallery = self.active_cutscene_gallery()
        if gallery is None or getattr(self, 'cutscene_gallery_after_id', None) is not None:
            return
        previous = time.perf_counter()
        clock = MenuFrameClock(previous, refresh_hz=window_refresh_rate(self.root))
        monitor_check = previous + 1

        def tick():
            nonlocal previous, monitor_check
            self.cutscene_gallery_after_id = None
            if self.active_cutscene_gallery() is not gallery:
                return
            now = time.perf_counter()
            if now >= monitor_check:
                clock.refresh_hz = window_refresh_rate(self.root)
                monitor_check = now + 1
            moving = gallery.advance(now - previous)
            previous = now
            if gallery.reveal_cue:
                gallery.reveal_cue = False
                self.play_menu_sound('reveal')
            self.present_viewport()
            if moving:
                def painted():
                    self.cutscene_gallery_after_id = None
                    if self.active_cutscene_gallery() is not gallery:
                        return
                    finished = time.perf_counter()
                    self.cutscene_gallery_after_id = self.root.after(clock.delay(finished, finished - now), tick)

                # Tk paints canvas items in idle handlers queued by present().
                # Include that work in the budget; a hidden photo update alone
                # does not measure the visible window's GDI rendering cost.
                self.cutscene_gallery_after_id = self.root.after_idle(painted)

        self.cutscene_gallery_after_id = self.root.after(clock.delay(previous), tick)

    def cutscene_gallery_frame(self, size, *, capture=False):
        from copy import copy
        from pop2.window_controls import display_page

        gallery = self.active_cutscene_gallery()
        if capture:
            # An export size must not change live hit boxes, hover or a drag.
            gallery = copy(gallery)
            for name in ('text_cache', 'image_cache', 'card_cache'):
                setattr(gallery, name, getattr(gallery, name).copy())
            gallery.grid_in_place = False   # the live viewer's shelf is not its to draw over
        frame = self.draw_screenshot_notice(gallery.draw(self.cutscene_gallery_source(size, keep=not capture),
            self.ui_font, visible=True, background_key=self.menu_picture_key()), visible=True, uniform=True)
        frame = display_page(self, frame)
        return frame if frame.mode == 'RGB' else frame.convert('RGB')

    def cutscene_gallery_source(self, size, keep=True):
        """The picture the viewer's page is drawn over: the game's, as the window shows it,
        in a window-sized black picture."""
        from pop2.game_ui import fit_menu_viewport

        window = self.canvas.winfo_width(), self.canvas.winfo_height()
        fitted, position = fit_menu_viewport(*window)
        if size != fitted:  # PNG export or a page prepared at another resolution
            window, position = size, (0, 0)
        return self.menu_picture('_cutscene_gallery_source', size, position, window, keep=keep)

    def present_cutscene_gallery(self, size, position):
        from PIL import ImageTk
        from pop2.cutscene_strip import CrtShelf, CutsceneStrip
        from pop2.window_controls import display_page, game_display, page_renderer, put_patch

        gallery = self.active_cutscene_gallery()
        if gallery is None:
            if getattr(self, 'game_menu', None) is not None and getattr(self, 'cutscene_replay', None) is None:
                self.park_cutscene_gallery()
            else:
                self.release_cutscene_gallery()
            return False
        previous = getattr(self, '_cutscene_gallery_frame', None)

        def appearance():
            return (self.menu_picture_key(), id(self.ui_font), gallery.index, gallery.focus,
                    gallery.error, gallery.collection.error, frozenset(gallery.collection.seen),
                    gallery.developer, gallery.chapters, getattr(self, 'screenshot_toast', None))

        # A reveal changes one card on every frame: bring the cached grid up to
        # date here, and below copy just those cards into the retained photo.
        gallery.refresh_reveal(self.ui_font, size[1] / 384, size[1] / 384)
        look = appearance()
        shown = (previous is not None and previous[0] is gallery and previous[1].size == size
                 and previous[2] is self.image_ref and getattr(self, 'screenshot_toast', None) is None
                 and gallery.background_cache is not None and gallery.grid_cache is not None)
        fast = (shown and previous[5] == look and previous[3][0] == gallery.background_cache[0]
                and previous[4][3] == gallery.grid_cache[0])
        message = None
        if shown and not fast and previous[5][:2] + previous[5][4:] == look[:2] + look[4:]:
            # Only the selection moved: the shelf is drawn over at the card reached and the one
            # left, and so is its photo below, and the page's photo only where its message
            # changed. Under the strip, the page's photo is not seen (as while it scrolls).
            gallery.prepare(self.cutscene_gallery_source(size), self.ui_font, visible=True,
                            background_key=self.menu_picture_key())
            redrawn = gallery.ground_redrawn
            if previous[3][0] == gallery.background_cache[0]:
                fast = True
            elif redrawn is not None and redrawn[0] == previous[3][0]:
                fast, message = True, redrawn[1]
        # Stable scroll frames use only retained Tk pixels. Rebuilding the
        # complete PIL viewport here spent most of the animation's frame budget.
        frame = None if fast else self.cutscene_gallery_frame(size)
        state = gallery.background_cache[0], getattr(self, 'screenshot_toast', None)
        sx = sy = size[1] / 384
        moving = (round(gallery.display_scroll * sx), gallery.scroll_target > 0,
                  gallery.scroll_target < gallery.max_scroll, gallery.grid_cache[0], gallery.display_scroll)
        grid_photo = getattr(self, '_cutscene_gallery_grid_photo', None)
        patches = gallery.take_reveal_patches()
        strip = getattr(self, '_cutscene_gallery_strip', None)
        if strip is None:
            strip = self._cutscene_gallery_strip = CutsceneStrip(self)
        profile = game_display(self)[0]
        crt = screen_filter(profile)
        offset = moving[0] + round(gallery.GRID_PADDING * sx)
        box = (round((gallery.STRIP[0] - 1) * sx), round(gallery.STRIP[1] * sy),
               round((gallery.STRIP[2] - 1) * sx), round(gallery.STRIP[3] * sy))
        if strip.crt is not None and (strip.crt.grid is not gallery.grid_cache[1] or strip.crt.profile != profile):
            strip.drop_crt()
        if crt:
            if strip.crt is None:
                self.drop_cutscene_shelf_holder()
                self._cutscene_gallery_grid_photo = None
                strip.clear_overlays()
                strip.crt = CrtShelf(strip.canvas, page_renderer(self, profile), profile, gallery.grid_cache[1],
                                     box[1], size[1])
            photo = strip.crt.photo(strip, box, offset, patches, gallery.hover_border(sx))
        elif grid_photo is None or grid_photo[0] is not gallery.grid_cache[1]:
            grid_photo = self._cutscene_gallery_grid_photo = (
                gallery.grid_cache[1], ImageTk.PhotoImage(gallery.grid_cache[1]))
            strip.clear_overlays()   # the new photo already shows every card as it is
        else:
            for x, y, card, revealing in patches:
                if revealing:
                    # A card still being revealed is shown over the strip until it settles.
                    strip.overlay((x, y), card)
                    continue
                put_patch(grid_photo[1], card, x, y)
                strip.drop_overlay((x, y))
        if (previous is not None and previous[0] is gallery and previous[1].size == size
                and previous[2] is self.image_ref):
            if fast:
                if message is not None:
                    pixels = display_page(self, gallery.background_cache[1].crop(message), message[:2], size[1])
                    put_patch(self.image_ref, pixels, *message[:2])
                # The shelf shown (moving[3]) does not change the scroll's controls.
                if previous[4][:3] + previous[4][4:] != moving[:3] + moving[4:]:
                    regions = [gallery.TRACK]
                    if previous[4][1:3] != moving[1:3]:
                        regions += [gallery.PREVIOUS, gallery.NEXT]
                    for rect in regions:
                        region = (round((rect[0] - 1) * sx), round(rect[1] * sy),
                                  round((rect[2] - 1) * sx) + 1, round(rect[3] * sy) + 1)
                        pixels = gallery.background_cache[1].crop(region)
                        gallery.draw_scroll_controls(pixels, sx, sy, ox=1, origin=region[:2])
                        put_patch(self.image_ref, display_page(self, pixels, region[:2], size[1]), *region[:2])
            else:
                # Resize, toast and error changes are infrequent. Repaint
                # their complete frame; the parent photo can predate a scroll.
                self.image_ref.paste(frame)
        else:
            # The page's photo is not written where the strip lies over it, or, new, stays
            # blank there: Tk prepares only the rest for the window.
            self.show_photo(frame, position, hidden=None if getattr(self, 'screenshot_toast', None) else box)
        item = self.canvas.find_all()[0]
        if tuple(self.canvas.coords(item)) != tuple(position):
            # Even identical "coords" assignments invalidate the whole Tk
            # item. Leave the large static background alone while scrolling.
            self.canvas.coords(item, *position)
        if getattr(self, 'screenshot_toast', None) is not None:
            # Toasts can overlap the strip; the full renderer owns that frame.
            strip.hide()
        else:
            region = tuple(a + b for a, b in zip(box, position * 2))
            strip.show(region, photo if crt else grid_photo[1], offset)
            strip.highlight(None if crt else gallery.hover_border(sx))
        self._cutscene_gallery_frame = (gallery, previous[1] if fast else frame,
                                       self.image_ref, state, moving, appearance())
        self.keep_cutscene_shelf(gallery)
        self.frame_place = 'scaled', gallery.framed(size), position, size   # its frame's moving parts
        return True

    def park_cutscene_gallery(self):
        """The menu shows another page: the viewer's strip is hidden, and kept with the photo
        of its shelf for the viewer opened again while the menu is open."""
        strip = getattr(self, '_cutscene_gallery_strip', None)
        if strip is not None:
            strip.hide()
            strip.drop_crt()  # don't keep three large photos or prepare them while away
        self._cutscene_gallery_frame = None

    def release_cutscene_gallery(self):
        """Take the viewer's strip off the window and drop the pictures kept for it."""
        self.dispose_cutscene_strip()
        self.drop_cutscene_shelf_holder()
        self._cutscene_gallery_frame = None
        self._cutscene_gallery_source = None
        self._cutscene_gallery_grid_photo = None
        self.cutscene_viewer_ground = self.cutscene_viewer_shelf = None

    def dispose_cutscene_strip(self):
        strip = getattr(self, '_cutscene_gallery_strip', None)
        self._cutscene_gallery_strip = None
        if strip is not None:
            try:
                strip.close()
            except TclError:
                pass  # Root destruction may already have destroyed its children.

    def cutscene_preview_provider(self):
        provider = getattr(self, '_cutscene_previews', None)
        if provider is None:
            provider = self._cutscene_previews = cover_provider(self.preview_fingerprint(), self.resources)
        return provider

    def cutscene_preview(self, index):
        return self.cutscene_preview_provider().group((index,))[index]

    def start_cutscene_replay(self):
        gallery = self.game_menu.cutscene_viewer
        if gallery.unlocked:
            self.play_chapter(gallery.chapter)

    def play_chapter(self, chapter, *, route=None):
        """Borrow the same private film player for the gallery and Hall victories."""
        from pop2.intro import IntroAssets

        audio = None
        try:
            provider = self.cutscene_preview_provider()
            stage = chapter.program.removesuffix('.json')
            if stage not in provider.assets:
                provider.assets[stage] = IntroAssets(program_name=chapter.program)
            audio = ReplayAudio(self.audio, getattr(self, 'sound_enabled', True))
            assets = provider.assets[stage]
            bar = None
            if route:
                player = chapter_player(chapter, assets, audio, **route.scene_options(chapter))
            else:
                player = chapter_player(chapter, assets, timing_audio=audio,
                                        ambience=lambda: getattr(self, 'cave_ambience_enabled', False))
                # Finish the silent pass before starting either channel.
                bar = ChapterBar(player)
                player.audio = audio
                resume_chapter_audio(player, audio)
        except FILM_ERRORS + (AttributeError,):
            # Invalid JSON structures can also fail while reading nested
            # dictionaries in an imported program.
            if audio is not None:
                audio.close()
            LOG.exception('Could not open cutscene %s', chapter.key)
            self.return_from_chapter(route, 'Could not play this cutscene. Try importing the game again.')
            return
        self.cancel_cutscene_gallery_tick()
        now = time.perf_counter()
        self.cutscene_replay = CutsceneReplay(chapter, player, audio, now, started_at=now, route=route,
                                             backdrop=self.screenshot_viewport if route else None, bar=bar)
        if route:
            # Closing the viewer must first release the two film channels
            # above its own mixer bank, even during root destruction.
            route.pending = partial(self.stop_cutscene_replay, render=False)
        self.pause_resume_keys.update(self.window_keys_down)
        try:
            self.render()
            self.schedule_cutscene_replay()
        except FILM_ERRORS:
            LOG.exception('Could not display cutscene %s', chapter.key)
            self.stop_cutscene_replay(error='Could not display this cutscene. Try importing the game again.')

    def schedule_cutscene_replay(self):
        replay = getattr(self, 'cutscene_replay', None)
        if replay is None or replay.paused or replay.dragging or self.cutscene_after_id is not None:
            return
        delay = min(0.05, replay.player.next_update_delay())
        if replay.bar and replay.bar.animating(replay.last_at):
            # Fades and previews share the film's clock, even on a held picture.
            delay = min(delay, 1 / 60) - (time.perf_counter() - replay.last_at)
        delay = max(1, math.ceil(delay * 1000))
        self.cutscene_after_id = self.root.after(delay, self.advance_cutscene_replay)

    def advance_cutscene_replay(self):
        self.cutscene_after_id = None
        replay = self.cutscene_replay
        if replay is None or replay.paused or replay.dragging:
            return
        now = time.perf_counter()
        try:
            replay.player.advance(max(0, now - replay.last_at))
            replay.last_at = now
            if not replay.player.done:
                self.render()
                self.schedule_cutscene_replay()
                return
        except FILM_ERRORS:
            LOG.exception('Could not finish cutscene %s', replay.chapter.key)
            self.stop_cutscene_replay(error='Could not finish this cutscene. Try importing the game again.')
            return
        self.stop_cutscene_replay()

    def cancel_cutscene_tick(self):
        pending = getattr(self, 'cutscene_after_id', None)
        self.cutscene_after_id = None
        if pending is not None:
            try:
                self.root.after_cancel(pending)
            except TclError:
                pass

    def pause_cutscene_replay(self, paused):
        replay = getattr(self, 'cutscene_replay', None)
        if replay is None or (replay.paused == paused and not replay.dragging):
            return
        if replay.dragging:
            # Focus can leave while the newest drag event still awaits paint.
            replay.paused = True
            self.release_cutscene_seek(None)
            return
        replay.paused = paused
        self.cancel_cutscene_tick()
        if paused:
            replay.audio.pause(True)
        else:
            if replay.bar:
                replay.bar.hold(time.perf_counter())
            self.resume_cutscene_clock()
        if self.cutscene_replay is not None:
            self.render()

    def resume_cutscene_clock(self):
        replay = self.cutscene_replay
        try:
            replay.resume_audio()
            replay.last_at = time.perf_counter()
            self.schedule_cutscene_replay()
        except FILM_ERRORS:
            LOG.exception('Could not resume cutscene %s', replay.chapter.key)
            self.stop_cutscene_replay(error='Could not resume this cutscene. Try importing the game again.')

    def move_cutscene_pointer(self, point, held=True):
        replay = self.cutscene_replay
        bar = replay.bar
        if bar.dragging and not held:
            # The button came up elsewhere. Keep the last held position.
            self.release_cutscene_seek(None)
            return
        if bar.dragging and point is None:
            return
        changed = bar.move(point, time.perf_counter(), paused=replay.paused)
        # Live playback will paint the latest request on the next film tick.
        # Coalesce motion events while paused or dragging, too.
        if changed and (replay.paused or bar.dragging) and self.cutscene_after_id is None:
            self.cutscene_after_id = self.root.after_idle(self.refresh_cutscene_bar)

    def refresh_cutscene_bar(self):
        self.cutscene_after_id = None
        replay = self.cutscene_replay
        if replay is None or replay.bar is None:
            return
        if replay.dragging:
            self.seek_cutscene(replay.bar.target())
        else:
            self.render_cutscene_replay()

    def begin_cutscene_seek(self, point):
        replay = self.cutscene_replay
        bar = replay.bar
        now = time.perf_counter()
        if bar is None or not bar.visible(now, replay.paused) or not bar.hit(point):
            return False
        bar.dragging = True
        bar.move(point, now)
        self.seek_cutscene(bar.target())
        return True

    def release_cutscene_seek(self, point):
        bar = self.cutscene_replay.bar
        now = time.perf_counter()
        if point is not None:
            bar.move(point, now)
        seconds = bar.target()
        bar.dragging = False
        bar.hold(now)
        bar.move(point, now)
        self.seek_cutscene(seconds)

    def seek_cutscene(self, seconds):
        replay = self.cutscene_replay
        self.cancel_cutscene_tick()
        try:
            now = time.perf_counter()
            if not replay.dragging:
                replay.audio.stop_scrub()
            replay.seek(seconds)
            if replay.dragging:
                replay.audio.scrub_to(self.root, replay.bar.timeline, seconds, now)
            elif not replay.paused:
                self.resume_cutscene_clock()
            if self.cutscene_replay is not None:
                self.render_cutscene_replay()
        except FILM_ERRORS:
            LOG.exception('Could not seek cutscene %s', replay.chapter.key)
            self.stop_cutscene_replay(error='Could not seek this cutscene. Try importing the game again.')

    def return_from_chapter(self, route, error):
        if route is None:
            if error:
                self.game_menu.cutscene_viewer.error = error
            self.render()
            return
        if error:
            route.notice = 'Cutscene unavailable'
            route.notice_until = time.monotonic() + 2
        route.playing = route.position < route.total
        self.redraw_menu()
        self.schedule_route_viewer(route)

    def stop_cutscene_replay(self, render=True, *, error=''):
        replay = getattr(self, 'cutscene_replay', None)
        self.cancel_cutscene_tick()
        self.cutscene_replay = None
        if replay is not None:
            if replay.route:
                replay.route.pending = None
                self.screenshot_viewport = replay.backdrop
            replay.audio.close()
            source = replay.audio.music_source
            if (source is not None and source != self.audio.music_source
                    and self.audio.set_music_source(source)
                    and hasattr(self.intro, 'change_soundtrack')):
                self.intro.change_soundtrack(paused=True)
        self.pause_resume_keys.update(self.window_keys_down)
        if render:
            if replay is not None and replay.bar:
                self.set_window_cursor('')
            self.return_from_chapter(replay.route if replay else None, error)

    def destroy_cutscene_viewer(self, event):
        if event.widget is self.root:
            self.dispose_cutscene_strip()
            self.cancel_cutscene_gallery_tick()
            self.stop_cutscene_replay(render=False)

    def cutscene_replay_key(self, event, repeated, alt):
        replay = getattr(self, 'cutscene_replay', None)
        if replay is None:
            return False
        if not repeated:
            if event.keysym == 'Return' and alt:
                self.toggle_fullscreen()
            elif (replay.bar and not replay.dragging and event.keysym in ('Left', 'Right')
                  and not alt and not event.state & (0x4 | 0x40)):
                replay.bar.move(None, time.perf_counter(), paused=replay.paused)
                elapsed = replay.timeline().elapsed(replay.player)
                self.seek_cutscene(elapsed + (5 if event.keysym == 'Right' else -5))
            elif (event.keysym.lower() == 'c' and self.cutscene_replay.route
                  and not alt and not event.state & (0x4 | 0x40)):
                self.cutscene_replay.route.toggle_cutscenes()
                self.stop_cutscene_replay()
            elif alt and event.keysym.lower() == 'a' and self.cutscene_replay.route:
                route = self.cutscene_replay.route
                route.cycle_ambience()
                message, route.notice = route.notice, ''
                self.show_hud_notice(message, seconds=2, cutscene=True)
            elif event.keysym == 'Escape':
                self.pause_cutscene_replay(not self.cutscene_replay.paused)
            elif event.keysym in ('space', 'BackSpace', 'F1'):
                self.stop_cutscene_replay()
        return True

    def render_cutscene_replay(self):
        replay = getattr(self, 'cutscene_replay', None)
        if replay is None:
            return False
        viewport = Image.new('RGBA', (512, 384), 'black')
        viewport.paste(replay.player.frame().crop((0, 0, 510, 384)), (1, 0))
        self.screenshot_viewport = viewport.copy()
        if replay.paused and not replay.dragging:
            viewport = self.draw_cutscene_pause(viewport)
        bar = replay.bar
        now = time.perf_counter()
        if bar and bar.visible(now, replay.paused):
            self.set_window_cursor('hand2' if bar.pointer is not None else '')
            replay.timeline()
            if bar.pointer is not None and not bar.dragging and bar.picture is None:
                try:
                    bar.preview()
                except FILM_ERRORS + (MemoryError,):
                    # A failed thumbnail must not interrupt the film.
                    LOG.exception('Could not preview cutscene %s', replay.chapter.key)
                    bar.clear_preview()
            bar.draw(viewport, self.ui_font, replay.player, now, replay.paused)
            viewport.info['screenshot_notice_y'] = 26 if getattr(self, 'cutscene_notice', None) is not None else 4
            self.draw_cutscene_notice(viewport, top=0)
        else:
            if bar:
                bar.clear_preview()
                self.set_window_cursor('none')
            self.draw_cutscene_notice(viewport)
        self.native_viewport = self.draw_screenshot_notice(viewport)
        self.present_viewport()
        if (bar and replay.paused and bar.picture is not None and bar.card.changing(now)
                and self.cutscene_after_id is None):
            # Only the inset moves during pause. Stop requesting frames as
            # soon as it settles, without ever advancing the film or sound.
            delay = 1 / 60 - (time.perf_counter() - now)
            self.cutscene_after_id = self.root.after(max(1, math.ceil(delay * 1000)), self.refresh_cutscene_bar)
        return True
