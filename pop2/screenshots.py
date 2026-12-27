"""Clean viewport PNGs and local capture preferences."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

from pop2.game_ui import VISIBLE_SIZE, VISIBLE_VIEWPORT
from pop2.paths import OUTPUT_DIR, USER_DATA_DIR, restored, stored


USER_OUTPUT_DIR = USER_DATA_DIR if USER_DATA_DIR is not None else OUTPUT_DIR
SETTINGS_PATH = USER_OUTPUT_DIR / "screenshot-settings.json"


@dataclass
class ScreenshotSettings:
    folder: Path = USER_OUTPUT_DIR / "screenshots"
    scale: int = 3
    include_ui: bool = False
    include_filter: bool = False

    @classmethod
    def load(cls, path=SETTINGS_PATH):
        settings = cls()
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return settings
            folder = data.get("folder")
            if isinstance(folder, str) and folder and restored(folder).is_absolute():
                settings.folder = restored(folder)
            scale = data.get("scale")
            if type(scale) is int and 1 <= scale <= 4:
                settings.scale = scale
            settings.include_ui = data.get("include_ui") is True
            settings.include_filter = data.get("include_filter") is True
        except (OSError, ValueError):
            pass
        return settings

    def save(self, path=SETTINGS_PATH):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"folder": stored(self.folder.resolve()),
                                         "scale": self.scale,
                                         "include_ui": self.include_ui,
                                         "include_filter": self.include_filter}, indent=2), encoding="utf-8")
        temporary.replace(path)


def _capture_pixels(viewport, settings, framed_ui):
    if type(settings.scale) is not int or not 1 <= settings.scale <= 4:
        raise ValueError("Screenshot scale must be between 1 and 4")
    if framed_ui:
        if viewport.height != 384 * settings.scale or viewport.width < 510 * settings.scale:
            raise ValueError("UI screenshot requires a complete menu at the requested scale")
        image = viewport.convert('RGB')
    else:
        source_scale = viewport.width // 512
        if not 1 <= source_scale <= 4 or viewport.size != (512 * source_scale, 384 * source_scale):
            raise ValueError("Screenshot requires the native composition buffer")
        image = viewport.crop(tuple(value * source_scale for value in VISIBLE_VIEWPORT)).convert("RGB")
        if settings.scale != source_scale:
            image = image.resize(tuple(value * settings.scale for value in VISIBLE_SIZE),
                                 Image.Resampling.NEAREST)
    return image


def _write_png(folder, when, write):
    folder = Path(folder).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    stem = "PoP2_" + when.strftime("%Y-%m-%d_%H.%M.%S")
    for index in range(1000):
        path = folder / (stem + (f"_{index}" if index else "") + ".png")
        try:
            stream = path.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                write(stream)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return path
    raise OSError("Could not create a unique screenshot filename")


def save_screenshot(viewport, settings, *, framed_ui=False):
    image = _capture_pixels(viewport, settings, framed_ui)
    return _write_png(settings.folder, datetime.now(), lambda stream: image.save(stream, format="PNG"))


def _encode_png(image):
    with BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()


class PendingPNG:
    """Encode a private, already filtered snapshot. Only the UI publishes the file."""

    def __init__(self, viewport, settings):
        self.folder, self.when = settings.folder, datetime.now()
        # convert('RGB') copies even an RGB frame. A renderer may reuse its storage.
        image = _capture_pixels(viewport, settings, framed_ui=True)
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='PNG')
        try:
            self.encoded = executor.submit(_encode_png, image)
        finally:
            executor.shutdown(wait=False)

    def ready(self):
        return self.encoded.done()

    def save(self):
        data = self.encoded.result()
        return _write_png(self.folder, self.when, lambda stream: stream.write(data))
