"""Reproduce the selected display filter in the private video renderer."""

from bisect import bisect_right
from pathlib import Path
import time

from pop2.display_filters import TUBES
from pop2.game_ui import VISIBLE_SIZE, VISIBLE_VIEWPORT
from pop2.slang import PRESETS, SHIPPED, installation, local_path, preset_root


class FilterError(Exception):
    """Stop this job, rather than saving a different filter or retrying every encoder."""


def available_filters(session):
    """Return display labels and trusted paths only for explicitly accepted custom choices."""
    from pop2.preferences import DISPLAY_FILTERS

    choices = {k: (DISPLAY_FILTERS[k], '') for k in ('original', *TUBES)}
    if session is not None:
        for key in session.shortcuts:
            choices[key] = PRESETS[key][1], ''
        for item in session.prepared:
            digest = item.worker.fingerprint
            if SHIPPED.get(item.action) == digest:
                continue
            # A locally modified shortcut may have been accepted in Display.
            # Offer that version once, with its own verified identity.
            choices.pop(item.action, None)
            kind = 'progressive' if item.action == 'shader_royale' else 'slang'
            choices[f'{kind}:{digest}'] = item.name, str(item.path)
    return choices


def _external(clip, source, size, packing):
    from pop2.slang.worker import Presenter

    paths = installation()
    if not paths:
        raise FilterError('runtime')
    library, root = paths
    key = clip.settings.filter
    if key in PRESETS:
        if not root:
            raise FilterError('missing')
        path, digest = root / 'crt' / PRESETS[key][0], SHIPPED[key]
        progressive = key == 'shader_royale'
    else:
        kind, digest = key.split(':')
        path = Path(clip.shader_path)
        if not local_path(path) or path.suffix.lower() != '.slangp':
            raise FilterError('missing')
        progressive = kind == 'progressive'
        if progressive and (not root or path != root / 'crt' / PRESETS['shader_royale'][0]):
            raise FilterError('changed')
    return Presenter(library, preset_root(root, path), path, source, size,
                     progressive=progressive, expected=digest, packing=packing)


def _frame_index(track, start):
    # A custom shader may use FrameCount. A trim must start at the same
    # phase as the corresponding picture in Full run, including a cut pose.
    part = track.section_at(start)
    before = sum(len(p.ends) for p in track.levels.values() if p.start < part.start)
    return before + bisect_right(part.ends, start - part.start)


class VideoFilter:
    """One private context per attempt. Open lazily on the first actual picture."""

    def __init__(self, clip, packing, progress):
        self.clip = clip
        self.key = clip.settings.filter
        self.packing = packing
        self.size = tuple(v * clip.settings.scale for v in VISIBLE_SIZE)
        self.progress = progress
        self.number = _frame_index(clip.track, clip.start)
        self.renderer = None

    def close(self):
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None

    def _open(self, source):
        if self.key in TUBES:
            from pop2.clip_planes import VideoPlanes
            from pop2.display_gl import FilterContext

            self.planes = VideoPlanes(self.packing)
            self.renderer = FilterContext(VISIBLE_SIZE)
        else:
            self.renderer = _external(self.clip, source, self.size, self.packing)
            while not self.renderer.ready():
                if self.progress:
                    self.progress(0)
                time.sleep(.02)

    def render(self, image):
        from pop2.clip_video import Cancelled

        source = image.crop(VISIBLE_VIEWPORT)
        try:
            if self.renderer is None:
                self._open(source)
            if self.key in TUBES:
                return self.renderer.render(source, self.size, TUBES[self.key], self.key == 'crt_arcade',
                                            video=self.planes)
            data = self.renderer.render(source, self.size, self.number, timeout=5)
            self.number += 1
            return data
        except (Cancelled, FilterError):
            raise
        except Exception as exc:
            # Driver exceptions vary by platform. Never fall back to unfiltered frames.
            raise FilterError(str(exc)) from exc
