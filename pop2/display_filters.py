"""Presentation of the visible Macintosh raster, after scene composition.

The two tubes use the same beam, mask and light scatter as the approved
stills. All distances are in source pixels except the phosphor mask, whose
phase is locked to the output raster. No state carries over between frames.
"""

import logging

from PIL import Image


LOG = logging.getLogger(__name__)

# Near and wide light scatter on the native raster.
TUBES = {
    'crt_mac': (.0138, .0024),
    'crt_arcade': (.042, .0062),
}


def screen_filter(profile):
    """Pages at output resolution have a stationary screen pattern."""
    return profile in TUBES or profile.startswith('slang:')


def interface_period(profile):
    """Horizontal repeat of the screen pattern on 1:1 pages."""
    return 2 if profile == 'crt_mac' else 3


class DisplayRenderer:
    """One lazy offscreen renderer per game window. Tk keeps the window and input."""

    def __init__(self):
        self.gpu = None
        self.unavailable = False

    def render(self, source, size, profile, *, dib=False):
        if self.unavailable or profile == 'original' or (
                profile == 'sharp' and size[0] % source.width == size[1] % source.height == 0):
            return source.resize(size, Image.Resampling.NEAREST)
        try:
            if self.gpu is None or self.gpu.source.size != source.size:
                self.close()
                from pop2.display_gl import FilterContext
                self.gpu = FilterContext(source.size)
            return self.gpu.render(source, size, TUBES.get(profile), profile == 'crt_arcade', dib=dib)
        except Exception:
            # Never keep retrying a failed driver on each game tick. Full software
            # CRT processing alone can take longer than several game updates.
            self._failed()
            return source.resize(size, Image.Resampling.NEAREST)

    def interface(self, image, profile, origin, height):
        """A finished page or patch, with filter coverage in the alpha channel.
        At 1:1 Sharp has no fractional source edges to resample."""
        if not self.unavailable and profile in TUBES:
            try:
                return self.page_context().interface(image, profile == 'crt_arcade', origin, height)
            except Exception:
                self._failed()
        return image.convert('RGB') if image.info.get('filter_coverage') else image

    def page_context(self):
        if self.gpu is None:
            from pop2.display_gl import FilterContext
            self.gpu = FilterContext((510, 384))
        return self.gpu

    def _failed(self):
        LOG.warning("Display filter unavailable, using Original", exc_info=True)
        self.unavailable = True
        self.close()

    def close(self):
        gpu, self.gpu = self.gpu, None
        if gpu is not None:
            try:
                gpu.close()
            except Exception:
                LOG.warning("Could not release display context", exc_info=True)
