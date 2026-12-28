"""Prepare the pages reached from F1 while F1 is shown, so that their first opening is quick.

The first opening of the screenshots, saves and Cutscene Viewer pages used to
paint the theme's frame, read the newest screenshots, decode the saves'
previews and fit the chapters' covers. While the F1 menu is open the game is
paused. Wait for a break in navigation, read cached artwork off Tk and
prepare the pages in steps between events. Leaving F1 stops the steps.
An outstanding cover read can serve the next opening. This fills the caches those
pages already keep (the theme's frames, SHARED_READS, LAST_SCANS, the saves
read by list_slots and the viewer's covers). It draws the saves pages' ground
over the paused game, which they take up (save_page_grounds), the saves page
that F1's Save game opens (prepare_save_page), and the Cutscene Viewer's page
over it and its shelf of cards, with the shelf's photo, which the viewer opened
from this F1 shows as they are (take_cutscene_shelf). Last, it makes a photo of
the wide pages' size, which the first of them writes into, with that saves page
in it, which then opens on it as it is (prepare_page_photo). Dev tools, while
shown, prepare their own Cutscene Viewer's covers and cards the same way
(schedule_dev_warmup).
"""

from concurrent.futures import ThreadPoolExecutor
import logging
import time

from PIL import Image

from pop2.game_ui import fit_menu_viewport, fit_viewport

LOG = logging.getLogger(__name__)
PREVIEWS = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Menu previews')
FIRST_DELAY_MS = 150   # let the first menu input through before speculative work
STEP_DELAY_MS = 1
READ_PATIENCE = 3.0   # seconds to wait for the screenshot reads before giving up


def page_size(width, height, wide):
    """The picture a page is drawn on at the window's resolution, as present_viewport sizes it."""
    return fit_menu_viewport(width, height)[0] if wide else fit_viewport(width, height)[0]


def read_page_files():
    """Load the two pages' modules, icon and saved previews without touching Tk."""
    from pop2.save_slots import SAVE_DIRECTORY, SaveBrowser, list_slots, rename_quill
    from pop2.screenshot_gallery import ScreenshotGallery

    try:
        rename_quill()
    except (OSError, ValueError):
        pass
    try:
        slots = list_slots(SAVE_DIRECTORY)
    except OSError:
        slots = ()
    return ScreenshotGallery, SaveBrowser, slots


def warm_steps(scene):
    """The warm-up as a generator: each ``next`` does one small piece of work."""
    from pop2 import menu_theme

    pending = PREVIEWS.submit(read_page_files)
    try:
        while not pending.done():
            yield 12
        ScreenshotGallery, SaveBrowser, slots = pending.result()
    finally:
        pending.cancel()

    width, height = scene.canvas.winfo_width(), scene.canvas.winfo_height()
    if width <= 1 or height <= 1:
        return
    font = scene.ui_font
    theme = menu_theme.current()
    done = getattr(scene, 'menu_warm_keys', None)
    if done is None:
        done = scene.menu_warm_keys = set()
    native = Image.new('RGBA', (512, 384), (0, 0, 0, 255))

    # Screenshots: the folder's listing, the newest thumbnails, the selected picture and the lava.
    gallery = ScreenshotGallery.from_settings(scene.screenshot_settings)
    try:
        wide = ScreenshotGallery.wide_layout(width, height)[0]
        size = page_size(width, height, wide)
        gallery.prepare_preview_size(size)
        yield
        deadline = time.perf_counter() + READ_PATIENCE
        while gallery.applied_scan != gallery.scan_key and time.perf_counter() < deadline:
            gallery.poll()
            yield
        gallery.request_opening_pictures()
        yield
        key = 'screenshots', theme.name, size
        if key not in done:
            menu_theme.prepare_panel(*gallery.framed(size))
            yield
        while gallery.reads.pending and time.perf_counter() < deadline:
            if gallery.poll():
                # The wide layout can show more thumbnails than the read queue holds.
                gallery.request_opening_pictures()
            yield
        gallery.poll()
        if key not in done:
            gallery.draw(native, font)                # the page's frame at the game's resolution
            done.add(key)
            yield
    finally:
        gallery.close()

    # Prepare the saved page with this listing. Opening it still checks for
    # changed files before taking the page (open_save_browser).
    wide = SaveBrowser.wide_layout(width, height)[0]
    size = page_size(width, height, wide)
    if ('saves', theme.name, size) not in done:
        browser = SaveBrowser(())
        browser.draw(Image.new('RGBA', size, (0, 0, 0, 255)), font, visible=True)
        yield
        browser.draw(native, font)
        done.add(('saves', theme.name, size))
        yield
    if hasattr(scene, 'save_page_source'):
        # The page's ground over this pause's picture, which the saves pages take up.
        source = scene.save_page_source(width, height)[3]
        yield
        SaveBrowser((), ground_cache=scene.save_page_grounds()).draw(
            source, font, visible=True, background_key=scene.menu_picture_key())
        yield
    saves = scene.prepare_save_page(width, height, slots=slots) if hasattr(scene, 'prepare_save_page') else None
    yield

    size = fit_menu_viewport(width, height)[0]
    page = None
    if hasattr(scene, 'cutscene_preview'):
        page = yield from cutscene_steps(scene, size, font, theme, done)
    # A photo of the wide pages' size, for the first of them that F1 opens to write into:
    # with the saves page in it, which opens on it as it is.
    if hasattr(scene, 'prepare_page_photo'):
        yield
        if saves is not None and saves.frame.size == size:
            yield from scene.prepare_page_photo(saves.frame, saves)
        else:
            yield from scene.prepare_page_photo(page if page is not None else Image.new('RGB', size, (8, 8, 8)))


def cutscene_viewer(scene, developer=False):
    """A Cutscene Viewer as it opens, drawing into the caches the opened one takes up."""
    from pop2.cutscene_gallery import CutsceneGallery

    caches = getattr(scene, 'cutscene_viewer_caches', None)
    if caches is None:
        caches = scene.cutscene_viewer_caches = {'text_cache': {}, 'image_cache': {}, 'card_cache': {}}
    viewer = CutsceneGallery(scene.cutscene_collection, scene.cutscene_preview, developer=developer, **caches)
    viewer.select_latest()   # as the viewer opens
    return viewer


def cover_steps(scene):
    """Read the cache key and covers off Tk. Only Tk adopts the completed result."""
    from pop2.cutscene_covers import read_cached_covers

    if getattr(scene, '_cutscene_previews', None) is not None:
        scene.cover_read = None
        return True
    pending = getattr(scene, 'cover_read', None)
    if pending is None:
        pending = scene.cover_read = PREVIEWS.submit(
            read_cached_covers, getattr(scene, 'development_preview_fingerprint', None))
    while not pending.done():
        yield 12
    scene.cover_read = None
    provider, complete = pending.result()
    if getattr(scene, '_cutscene_previews', None) is not None:
        return True  # the viewer was opened while the read was in flight
    if getattr(scene, 'development_preview_fingerprint', provider.fingerprint) != provider.fingerprint:
        return False
    if not complete and getattr(scene, 'warming_previews', False):
        # A fresh installation can still be building the cache in the launch
        # process. Don't replay films on the UI thread just to warm a menu.
        return False
    scene.development_preview_fingerprint = provider.fingerprint
    provider.resources = scene.resources
    scene._cutscene_previews = provider
    return True


def card_steps(scene, viewer, size, font):
    """The chapters' covers (read from the disk cache, or drawn), then each of the viewer's
    cards at this size with its cover fitted: one per step."""
    from pop2.cutscenes import CHAPTERS, chapter_available

    if not (yield from cover_steps(scene)):
        return False
    for index, chapter in enumerate(CHAPTERS):
        if chapter_available(chapter):
            try:
                scene.cutscene_preview(index)
            except (OSError, ValueError, KeyError, RuntimeError):
                pass
            yield
    viewer.layout(size, visible=True)
    scale = size[1] / 384
    for index in range(len(viewer.chapters)):
        viewer.card_image(index, font, scale, scale)
        yield
    return True


def cutscene_steps(scene, size, font, theme, done):
    """The Cutscene Viewer: its chapters' covers fitted to their cards, then its page over
    this pause's picture, its shelf of cards and the shelf's photo, which the viewer takes
    up. Gives back the page drawn."""
    viewer = cutscene_viewer(scene)
    if ('cutscenes', theme.name, size) not in done:
        if not (yield from card_steps(scene, viewer, size, font)):
            return
    scene.take_cutscene_shelf(viewer)
    page = viewer.draw(scene.cutscene_gallery_source(size), font, visible=True,
                       background_key=scene.menu_picture_key())
    scene.cutscene_viewer_ground = scene.screenshot_viewport, viewer.background_cache
    scene.keep_cutscene_shelf(viewer)
    done.add(('cutscenes', theme.name, size))
    yield
    scene.prepare_cutscene_shelf_photo()
    return page


def next_step(scene, steps):
    """Wait for a pause in navigation before taking another speculative step."""
    last = getattr(scene, 'menu_redrawn_at', None)
    if last is not None:
        remaining = FIRST_DELAY_MS - (time.perf_counter() - last) * 1000
        if remaining > 0:
            return max(1, round(remaining))
    return next(steps) or STEP_DELAY_MS


def schedule_menu_warmup(scene):
    """Start the warm-up for the F1 menu just shown; it ends by itself when F1 is left."""
    cancel_menu_warmup(scene)
    menu = scene.game_menu
    steps = warm_steps(scene)

    def step():
        scene.menu_warmup_after_id = None
        if scene.game_menu is not menu or menu.page != 'menu' or not scene.paused:
            steps.close()
            return
        try:
            delay = next_step(scene, steps)
        except StopIteration:
            return
        except Exception:   # a cache that could not be filled is filled on opening instead
            LOG.debug('Menu warm-up stopped', exc_info=True)
            steps.close()
            return
        scene.menu_warmup_after_id = scene.root.after(delay, step)

    scene.menu_warmup_steps = steps
    scene.menu_warmup_after_id = scene.root.after(FIRST_DELAY_MS, step)


def schedule_dev_warmup(scene):
    """While dev tools are shown, their Cutscene Viewer's covers and cards: its first
    opening from them read every cover and fitted it to its card (about 0.2 s at
    3440x1440). It ends by itself when dev tools close or give way to the viewer."""
    cancel_dev_warmup(scene)
    menu = scene.dev_menu
    if menu is None or not hasattr(scene, 'cutscene_preview'):
        return
    width, height = scene.canvas.winfo_width(), scene.canvas.winfo_height()
    if width <= 1 or height <= 1:
        return
    steps = card_steps(scene, cutscene_viewer(scene, developer=True), fit_menu_viewport(width, height)[0],
                       scene.ui_font)

    def step():
        scene.dev_warmup_after_id = None
        if scene.dev_menu is not menu:
            steps.close()
            return
        try:
            delay = next_step(scene, steps)
        except StopIteration:
            return
        except Exception:   # the viewer draws what is missing on opening
            LOG.debug('Dev tools warm-up stopped', exc_info=True)
            steps.close()
            return
        scene.dev_warmup_after_id = scene.root.after(delay, step)

    scene.dev_warmup_steps = steps
    scene.dev_warmup_after_id = scene.root.after(FIRST_DELAY_MS, step)


def cancel_dev_warmup(scene):
    pending = getattr(scene, 'dev_warmup_after_id', None)
    scene.dev_warmup_after_id = None
    if pending is not None:
        try:
            scene.root.after_cancel(pending)
        except Exception:
            pass
    steps = getattr(scene, 'dev_warmup_steps', None)
    scene.dev_warmup_steps = None
    if steps is not None:
        steps.close()


def cancel_menu_warmup(scene):
    pending = getattr(scene, 'menu_warmup_after_id', None)
    scene.menu_warmup_after_id = None
    if pending is not None:
        try:
            scene.root.after_cancel(pending)
        except Exception:
            pass
    steps = getattr(scene, 'menu_warmup_steps', None)
    scene.menu_warmup_steps = None
    if steps is not None:
        steps.close()
