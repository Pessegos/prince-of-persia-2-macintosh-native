"""The Display page's local shader session. No shader runs in the Tk process."""

import logging
import re
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from pop2.game_ui import VISIBLE_SIZE, VISIBLE_VIEWPORT, fit_viewport
from pop2.paths import restored, stored
from pop2.preferences import DISPLAY_FILTERS, remember

from . import installation, local_path, present
from .abi import ShaderError
from .worker import Presenter

LOG = logging.getLogger(__name__)
PRESETS = {'shader_aperture': ('crt-aperture.slangp', 'CRT Aperture'),
           'shader_royale': ('crt-royale.slangp', 'CRT Royale')}
RESERVED = {*DISPLAY_FILTERS.values(), *(label for _, label in PRESETS.values())}
ERRORS = {
    'runtime': ('Shader runtime unavailable.', 'Check librashader.dll (0.12.0).'),
    'missing': ('Preset or resource missing.', 'Check the selected folder.'),
    'changed': ('The preset files have changed.', 'Preview again before applying.'),
    'preset': ('Unsupported shader preset.', 'Check its files and settings.'),
    'temporal': ('This preset uses past frames.', 'Frame history is unsupported.'),
    'size': ('The shader image is too large.', 'Try a smaller window.'),
    'compile': ('Could not compile this shader.', 'Try another preset.'),
    'draw': ('Could not draw this shader.', 'Try a smaller window.'),
    'timeout': ('Shader stopped responding.', 'Try another preset.'),
    'lost': ('Shader process stopped.', 'Choose the preset to retry.'),
    'folder': ('Choose a local .slangp file.', 'Only use presets you trust.'),
}


def prepare_display(scene):
    """Prepare only the game's own GL programs before the first animation deadline."""
    if sys.platform != 'win32' or getattr(scene, 'display_renderer', None) is not None:
        return
    import numpy as np
    from PIL import Image

    from pop2.display_filters import DisplayRenderer

    scene.display_renderer = DisplayRenderer()
    try:
        gpu = scene.display_renderer.page_context()
        gpu.interface(Image.new('RGBA', (2, 1)), False, (0, 0), 1, pattern=np.ones((1, 2, 3), np.float32))
    except Exception:
        LOG.warning('Could not prepare the optional screen pattern at startup', exc_info=True)


def enable(scene, saved):
    """A preset or preferences file cannot supply the DLL."""
    paths = getattr(scene, 'shader_installation', None) or installation()
    if paths:
        scene.shaders = ShaderSession(scene, *paths)
        scene.shaders.restore(saved)


def menu_label(name, font, width, suffix=''):
    """Keep both ends of a long file name, e.g. the distinguishing -fast."""
    fallback = ord('?') if ord('?') in font.glyphs else ord('-')
    chars = bytes(c if c in font.glyphs else fallback for c in name.encode('mac_roman', errors='replace'))
    advances = [font.glyphs[c][2] for c in chars]
    width -= font.text(suffix).width if suffix else 0
    if sum(advances) <= width:
        return chars.decode('mac_roman') + suffix
    width -= font.text('...').width
    head = used = 0
    while used + advances[head] <= width * .55:
        used += advances[head]
        head += 1
    tail = len(chars)
    while used + advances[tail - 1] <= width:
        tail -= 1
        used += advances[tail]
    return (chars[:head] + b'...' + chars[tail:]).decode('mac_roman') + suffix


def menu_name(path, font, taken=()):
    stem = path.stem.replace('_', ' ').replace('+', '-').strip() or 'Preset'
    occupied = {v.casefold() for v in (*RESERVED, *taken)}
    label = menu_label(stem, font, 125)
    number = 1
    while label.casefold() in occupied:
        number += 1
        label = menu_label(stem, font, 125, f' ({number})')
    return label


@dataclass
class Selection:
    key: str
    name: str
    action: str
    path: Path
    worker: Presenter
    screens: dict = field(default_factory=dict)

    def saved(self):
        return {'path': stored(self.path), 'progressive': self.action == 'shader_royale',
                'fingerprint': self.worker.fingerprint}


def _finish(cleanup):
    try:
        cleanup()
    except (OSError, RuntimeError, BufferError):
        LOG.warning('Could not release the external shader', exc_info=True)


class ShaderSession:
    """Hold the active filter until a complete preview is explicitly accepted."""

    def __init__(self, scene, library, root):
        self.scene = scene
        self.library = Path(library)
        self.root = Path(root) if root else None
        self.shortcuts = tuple(tag for tag, (file, _) in PRESETS.items()
                               if self.root and present(self.root / 'crt' / file))
        self.active = self.candidate = self.loading = None
        self.prepared = []
        self.cleanup = None
        self.owner = self.timer = self.notice = None
        self.last_path = self.previous_frame = None
        self.number = self.serial = 0
        self.error = ()
        self.choosing = False
        self.screen_failed = False

    def restore(self, saved):
        """Only reopen previously applied, byte-identical local resources."""
        if not isinstance(saved, dict):
            return
        path, digest = saved.get('path'), saved.get('fingerprint')
        if not isinstance(path, str) or not path or not isinstance(digest, str):
            return
        if not re.fullmatch('[0-9a-f]{64}', digest) or type(saved.get('progressive')) is not bool:
            return
        path = restored(path)
        if not local_path(path) or path.suffix.lower() != '.slangp':
            return
        action = 'shader_file'
        if self.root is not None:
            for tag, (file, _) in PRESETS.items():
                if path == self.root / 'crt' / file and saved['progressive'] == (tag == 'shader_royale'):
                    action = tag
        if saved['progressive'] and action != 'shader_royale':
            return
        self._start(action, path, digest)

    def sync(self, menu):
        """Send only mode keys and text to the page. Drop abandoned previews."""
        if self.owner is not None and (menu is not self.owner or menu.page != 'display' or not menu.shader_picker):
            self.cancel()
        if menu.page != 'display':
            return
        menu.shader_enabled = True
        menu.shader_shortcuts = self.shortcuts
        menu.shader_names = {s.key: s.name for s in (self.active, self.candidate) if s}
        menu.shader_selected = self.active.action if self.active else ''
        menu.shader_filename = (menu_label(self.active.path.name, self.scene.ui_font, 322)
                                if menu.shader_selected == 'shader_file' else '')
        menu.shader_loading = self.loading.name if self.loading else ''
        if self.active:
            menu.display_filter = self.active.key
        if self.error:
            menu.shader_error, self.error = self.error, ()

    def _browse(self):
        from tkinter import filedialog

        scene = self.scene
        initial = self.last_path.parent if self.last_path else self.root / 'crt' if self.root else None
        self.choosing = True
        try:
            choice = filedialog.askopenfilename(
                parent=scene.root, title='Choose a trusted Slang preset',
                initialdir=str(initial) if initial and initial.is_dir() else str(Path.home()),
                filetypes=[('Slang presets', '*.slangp')])
            return Path(choice) if choice else None
        finally:
            self.choosing = False
            scene.pause_resume_keys.update(scene.window_keys_down)

    def choose(self, action):
        scene = self.scene
        menu = scene.game_menu
        if self.choosing or not menu:
            return
        if action == 'shader_cancel':
            if self.loading and self.owner is None:
                remember(external_shader={})
            self.cancel()
            scene.redraw_menu()
            return
        if not menu.shader_picker:
            return
        self.cancel()
        try:
            if action == 'shader_file':
                path = self._browse()
            else:
                path = self.root / 'crt' / PRESETS[action][0] if self.root else None
                if path is None:
                    self.error = ERRORS['missing']
        except (OSError, tk.TclError):
            path = None
            self.error = ERRORS['folder']
        if scene.game_menu is not menu or not menu.shader_picker or scene.shaders is not self:
            return
        if path:
            self.owner = menu
            self._start(action, path)
        scene.redraw_menu()

    def _start(self, action, path, expected=''):
        try:
            if not local_path(path) or path.suffix.lower() != '.slangp':
                raise ShaderError('folder')
            self.last_path = path
            # A collection may legitimately reference shared folders above crt/.
            # Otherwise a manually chosen preset gets just its containing directory.
            root = self.root if self.root and path.is_relative_to(self.root) else next(
                (p for p in path.parents if p.name.lower() == 'shaders_slang'), path.parent)
            scene = self.scene
            name = PRESETS[action][1] if action in PRESETS else menu_name(path, scene.ui_font)
            w, h = scene.canvas.winfo_width(), scene.canvas.winfo_height()
            size = fit_viewport(w, h, integer=scene.integer_scaling)[0] if min(w, h) > 1 else VISIBLE_SIZE
            source = scene.screenshot_viewport.crop(VISIBLE_VIEWPORT)
            worker = Presenter(self.library, root, path, source, size,
                               progressive=action == 'shader_royale', expected=expected)
            self.serial += 1
            self.loading = Selection(f'slang:{self.serial}', name, action, path, worker)
            self.timer = scene.root.after(16, self.poll)
        except (OSError, ValueError, RuntimeError) as exc:
            self._failed(exc, restoring=bool(expected))

    def poll(self):
        self.timer = None
        if self.loading is None:
            return
        scene, menu = self.scene, self.owner
        if menu is not None and (scene.game_menu is not menu or menu.page != 'display' or not menu.shader_picker):
            self.cancel()
            return
        try:
            if not self.loading.worker.ready():
                self.timer = scene.root.after(16, self.poll)
                return
        except (OSError, ValueError, RuntimeError) as exc:
            self._failed(exc, restoring=menu is None)
            if menu:
                scene.redraw_menu()
            return
        if menu is None:
            page = scene.game_menu
            self._accept(self.loading)
            self.loading = None
            if page:
                scene.redraw_menu()
            else:
                scene.present_viewport()
        else:
            trial, self.loading = self.loading, None
            if self.active and trial.saved() == self.active.saved():
                # Reselecting the same unchanged preset needs only one slot
                # in the comparison and only one live rendering process.
                self._retire(trial)
                menu.preview_filter = self.active.key
            else:
                if self.active and trial.name == self.active.name:
                    trial.name = menu_name(trial.path, scene.ui_font, (self.active.name,))
                self.candidate = trial
                menu.preview_filter = trial.key
            menu.preview_integer = scene.integer_scaling
            scene.redraw_menu()

    def _failed(self, exc, *, restoring=False):
        reason = str(exc) if isinstance(exc, ShaderError) else 'draw' if isinstance(exc, ValueError) else 'lost'
        self.error = ERRORS.get(reason, ERRORS['lost'])
        LOG.warning('External shader unavailable (%s)', reason)
        self.cancel()
        if restoring:
            remember(external_shader={})
        if self.notice is None:
            self.notice = self.scene.root.after_idle(self._report)

    def _report(self):
        self.notice = None
        if not self.error:
            return
        if getattr(self.scene.game_menu, 'page', None) == 'display':
            self.scene.redraw_menu()
        elif self.scene.game_menu is None:
            self.scene.show_toast(self.error[0])

    def _accept(self, selection):
        """Keep two explicitly accepted chains in stable shortcut order."""
        for item in self.prepared:
            if item.path == selection.path and item.action == selection.action:
                self._drop(item)
                break
        if len(self.prepared) == 2:
            self._drop(next(item for item in self.prepared if item is not self.active))
        self.prepared.append(selection)
        self.active = selection

    def _retire(self, selection):
        # Stop using the mapping on the Tk thread. Neither the driver's
        # shutdown nor deletion of the private snapshot should delay input.
        if self.cleanup is None:
            self.cleanup = ThreadPoolExecutor(max_workers=2, thread_name_prefix='Slang cleanup')
        selection.worker.close(defer=lambda finish: self.cleanup.submit(_finish, finish))

    def _drop(self, selection):
        self.prepared.remove(selection)
        if self.active is selection:
            self.active = None
        self._retire(selection)

    def _clear(self):
        for selection in self.prepared:
            self._retire(selection)
        self.prepared.clear()
        self.active = None

    def _save(self):
        remember(display_filter=self.scene.display_filter, integer_scaling=self.scene.integer_scaling,
                 external_shader=self.active.saved() if self.active else {})

    def cycle(self, step):
        """Select a ready mode without reading files or compiling a preset."""
        scene, menu = self.scene, self.scene.game_menu
        if self.choosing or self.loading:
            return
        if menu and menu.preview_filter:
            scene.apply_game_action(menu.key('Left' if step < 0 else 'Right'))
            return
        if menu and menu.dropdown:
            return
        unavailable = getattr(getattr(scene, 'display_renderer', None), 'unavailable', False)
        modes = ['original'] if unavailable else list(DISPLAY_FILTERS)
        modes.extend(item.key for item in self.prepared)
        current = self.active.key if self.active else 'original' if unavailable else scene.display_filter
        key = modes[(modes.index(current) + step) % len(modes)]
        if key in DISPLAY_FILTERS:
            self.active = None
            scene.display_filter = key
            label = DISPLAY_FILTERS[key]
        else:
            choice = next(item for item in self.prepared if item.key == key)
            try:
                if not choice.worker.ready():
                    raise ShaderError('lost')
            except (OSError, ValueError, RuntimeError) as exc:
                self._drop(choice)
                self._failed(exc)
                return
            self.active = choice
            label = choice.name
        self._save()
        if menu and menu.page in ('display', 'screenshots'):
            menu.shader_error = ()
            scene.redraw_menu()
        else:
            scene.show_toast(f'Filter: {label}', milliseconds=1500)

    def apply(self, profile, integer, *, scale_only=False):
        """Keep the saved built-in choice as the external shader's fallback."""
        scene = self.scene
        if self.candidate and profile == self.candidate.key:
            try:
                if not self.candidate.worker.ready():
                    raise ShaderError('lost')
            except (OSError, ValueError, RuntimeError) as exc:
                self._failed(exc)
                return
            self._accept(self.candidate)
            self.candidate = None
        self.cancel()
        scene.integer_scaling = integer
        if profile in DISPLAY_FILTERS and not scale_only:
            self._clear()
            scene.display_filter = profile
        self._save()

    def _visible(self, profile):
        return next((s for s in (self.candidate, self.active) if s and s.key == profile), None)

    def render(self, source, size, profile, *, dib):
        choice = self._visible(profile)
        if not choice:
            return None
        # A capture, pause, resize or repeated presentation of the same native
        # frame must not advance a preset's frame counter.
        scene = self.scene
        if not scene.paused and scene.screenshot_viewport is not self.previous_frame:
            self.number += 1
            self.previous_frame = scene.screenshot_viewport
        try:
            return choice.worker.render(source, size, self.number, dib=dib)
        except (OSError, ValueError, RuntimeError) as exc:
            active_lost = choice is self.active
            if active_lost:
                self._drop(choice)
            self._failed(exc, restoring=active_lost)
            if scene.game_menu:
                scene.game_menu.preview_filter = ''
            return None

    def pattern(self, profile, height):
        choice = self._visible(profile)
        if self.screen_failed or not choice:
            return None
        if height not in choice.screens:
            from .screen import screen_pattern
            try:
                pattern = screen_pattern(choice.worker, height, self.number)
            except (OSError, ValueError, RuntimeError):
                # A very large page need not disable a smaller game viewport.
                LOG.warning('Could not measure the shader screen pattern', exc_info=True)
                pattern = None
            if len(choice.screens) >= 3:
                del choice.screens[next(iter(choice.screens))]
            choice.screens[height] = pattern
        return choice.screens[height]

    def interface(self, image, profile, origin, height):
        pattern = self.pattern(profile, height)
        if pattern is not None:
            from pop2.display_filters import DisplayRenderer

            if getattr(self.scene, 'display_renderer', None) is None:
                self.scene.display_renderer = DisplayRenderer()
            renderer = self.scene.display_renderer
            if not renderer.unavailable:
                try:
                    return renderer.page_context().interface(image, False, origin, height, pattern=pattern)
                except Exception:
                    # The optional pattern must never disable the built-in CRTs.
                    self.screen_failed = True
                    LOG.warning('Could not draw the shader screen pattern', exc_info=True)
        # All RGBA page pixels use alpha for effect coverage. A dragged
        # thumbnail has zero coverage too, even without the page metadata.
        return image.convert('RGB') if image.mode == 'RGBA' else image

    def cancel(self):
        if self.timer is not None:
            self.scene.root.after_cancel(self.timer)
            self.timer = None
        for s in (self.loading, self.candidate):
            if s:
                self._retire(s)
        self.candidate = self.loading = self.owner = None

    def leave(self):
        if self.owner is not None:
            self.cancel()

    def close(self):
        self.cancel()
        if self.notice is not None:
            self.scene.root.after_cancel(self.notice)
            self.notice = None
        self._clear()
        if self.cleanup is not None:
            self.cleanup.shutdown()
            self.cleanup = None
        self.previous_frame = None
