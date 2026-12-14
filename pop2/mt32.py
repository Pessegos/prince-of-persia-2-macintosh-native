"""The Roland MT-32 sound module (Munt's libmt32emu).

vendor/munt holds the emulator and its build (tools/build_mt32.py): the
vendored DLL on Windows, a library built from the same source on Linux and
macOS. It needs Roland's control and PCM ROMs, which the player supplies and
which are never part of the port. It is used while importing the DOS music,
never during play.
"""

import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import sys

import numpy as np

LIBRARY_DIR = Path(__file__).resolve().parents[1] / 'vendor' / 'munt'
LIBRARY_NAME = ('pop2mt32.dll' if sys.platform == 'win32' else
                'libpop2mt32.dylib' if sys.platform == 'darwin' else 'libpop2mt32.so')
INTERFACE = 1
# The rate of the accurate analogue output, and the synthesizer's own.
OUTPUT_RATE = 48000
SYNTH_RATE = 32000
# Sizes of the ROM images libmt32emu knows: halves, whole control ROMs
# (64 KiB, 128 KiB for the 2.0x MT-32s) and PCM ROMs (512 KiB, 1 MiB).
ROM_SIZES = (32768, 65536, 131072, 262144, 524288, 1048576)
ERRORS = {1: 'the control ROM is not one the emulator can use',
          2: 'the PCM ROM is not one the emulator can use',
          3: 'the MT-32 emulator did not start with these ROMs',
          4: 'the MT-32 emulator was called without its data'}
_library = None


class Mt32Unavailable(RuntimeError):
    pass


def library_path():
    """The emulator library, or None. POP2_MT32 names another copy."""
    candidates = [LIBRARY_DIR / LIBRARY_NAME]
    if os.environ.get('POP2_MT32'):
        candidates.insert(0, Path(os.environ['POP2_MT32']))
    return next((path for path in candidates if path.is_file()), None)


def load():
    global _library
    if _library is not None:
        return _library
    path = library_path()
    if path is None:
        hint = '' if sys.platform == 'win32' else '; build it with: python -m tools.build_mt32'
        raise Mt32Unavailable(f'The MT-32 emulator is missing (vendor/munt/{LIBRARY_NAME}){hint}')
    try:
        library = ctypes.CDLL(str(path))
    except OSError as error:
        raise Mt32Unavailable(f'The MT-32 emulator cannot be loaded: {error}') from error
    library.pop2_mt32_version.restype = ctypes.c_int
    if library.pop2_mt32_version() != INTERFACE:
        raise Mt32Unavailable(f'{path} is a different build; rebuild it with: python -m tools.build_mt32')
    library.pop2_mt32_identify.restype = ctypes.c_int
    library.pop2_mt32_identify.argtypes = (ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32,
                                           ctypes.POINTER(ctypes.c_int))
    library.pop2_mt32_render.restype = ctypes.c_int
    library.pop2_mt32_render.argtypes = (
        ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32,
        ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32)
    _library = library
    return library


def available():
    try:
        load()
    except Mt32Unavailable:
        return False
    return True


# ROMs.

@dataclass(frozen=True)
class Rom:
    """A ROM image libmt32emu recognised by its size and SHA-1."""
    name: str          # libmt32emu's short name, as 'ctrl_mt32_1_07' or 'pcm_cm32l_h'
    control: bool      # a control ROM (else a PCM ROM)
    part: int          # 0 a whole image, else the half it is (1 low, 2 high, 3 even, 4 odd bytes)
    data: bytes


def identify(data):
    """The Rom `data` is, or None."""
    if len(data) not in ROM_SIZES:
        return None
    library = load()
    name, part = ctypes.create_string_buffer(64), ctypes.c_int()
    kind = library.pop2_mt32_identify(bytes(data), len(data), name, len(name), ctypes.byref(part))
    if kind < 0:
        return None
    return Rom(name.value.decode('ascii'), kind == 1, part.value, bytes(data))


@dataclass(frozen=True)
class RomSet:
    """A control and a PCM ROM, each whole or as two halves."""
    control: tuple
    pcm: tuple

    @property
    def model(self):
        """The control ROM's name without its half: 'ctrl_mt32_1_07'."""
        name = self.control[0].name
        return name[:-2] if self.control[0].part else name

    @property
    def cm32l(self):
        return '_cm32l' in self.model or '_cm32ln' in self.model


# Preference among the models: the game's setup names the MT-32 first, and
# shows its own message on the MT-32's display. Games of its time were made
# for the later MT-32 firmware (2.0x), which takes SysEx faster than the
# 1.0x units, so those come first; then the CM-32L family (LAPC-I), which
# plays the same songs with a few different sounds; the 1.0x units last.
MODEL_ORDER = ('ctrl_mt32_2_07', 'ctrl_mt32_2_06', 'ctrl_mt32_2_04', 'ctrl_mt32_2_03',
               'ctrl_cm32l_1_02', 'ctrl_cm32l_1_00', 'ctrl_cm32ln_1_00',
               'ctrl_mt32_1_07', 'ctrl_mt32_bluer', 'ctrl_mt32_1_06', 'ctrl_mt32_1_05', 'ctrl_mt32_1_04')


def _wholes(roms, control):
    """Each whole image among `roms` of the kind, as a tuple of one or two Roms."""
    found = [(rom,) for rom in roms if rom.control == control and not rom.part]
    # Halves pair by name: ctrl_mt32_1_07_a with _b, pcm_mt32_l with _h.
    halves = [rom for rom in roms if rom.control == control and rom.part]
    pairs = {1: 2, 3: 4}
    for first in halves:
        if first.part in pairs:
            stem = first.name[:-2]
            second = next((rom for rom in halves
                           if rom.part == pairs[first.part] and rom.name[:-2] == stem), None)
            if second is not None:
                found.append((first, second))
    return found


def _pcm_matches(control, pcm):
    cm32l = '_cm32l' in control[0].name
    return pcm[0].name.startswith('pcm_cm32l') == cm32l


def choose(roms):
    """The best RomSet among `roms` (Rom objects), or None."""
    controls = _wholes(roms, True)
    pcms = _wholes(roms, False)

    def rank(control):
        name = control[0].name[:-2] if control[0].part else control[0].name
        return MODEL_ORDER.index(name) if name in MODEL_ORDER else len(MODEL_ORDER)

    for control in sorted(controls, key=rank):
        pcm = next((pcm for pcm in pcms if _pcm_matches(control, pcm)), None)
        if pcm is not None:
            return RomSet(control, pcm)
    return None


def find_roms(*folders):
    """The best RomSet among the files of `folders` (not their subfolders), or None."""
    roms, seen = [], set()
    for folder in folders:
        try:
            entries = sorted(Path(folder).iterdir())
        except OSError:
            continue
        for path in entries:
            try:
                if not path.is_file() or path.stat().st_size not in ROM_SIZES:
                    continue
                rom = identify(path.read_bytes())
            except OSError:
                continue
            if rom is not None and rom.name not in seen:
                seen.add(rom.name)
                roms.append(rom)
    return choose(roms)


def rom_folders():
    """Where the ROMs are looked for unless a folder is named: POP2_MT32_ROMS,
    the folder last chosen on the Sound page, mt32-roms beside the game's
    assets, then the folders DOSBox Staging and DOSBox-X search."""
    from pop2.paths import PROJECT_DIR
    from pop2.preferences import load_preferences

    folders = []
    if os.environ.get('POP2_MT32_ROMS'):
        folders.append(Path(os.environ['POP2_MT32_ROMS']))
    remembered = load_preferences().mt32_roms
    if remembered:
        folders.append(Path(remembered))
    folders.append(PROJECT_DIR / 'mt32-roms')
    home = Path.home()
    if sys.platform == 'win32':
        local = Path(os.environ.get('LOCALAPPDATA', home / 'AppData' / 'Local'))
        folders += [local / 'DOSBox' / 'mt32-roms', local / 'DOSBox-X' / 'mt32-roms']
    elif sys.platform == 'darwin':
        support = home / 'Library' / 'Application Support'
        folders += [support / 'DOSBox' / 'mt32-roms', support / 'dosbox-x' / 'mt32-roms']
    else:
        config = Path(os.environ.get('XDG_CONFIG_HOME', home / '.config'))
        folders += [config / 'dosbox' / 'mt32-roms', config / 'dosbox-x' / 'mt32-roms']
    return folders


# Rendering.

def render(roms, events, frames):
    """`frames` stereo frames (float32, (frames, 2), at OUTPUT_RATE, 1.0 a
    16-bit sample's full scale, unclipped) of an MT-32 receiving `events`,
    (time in SYNTH_RATE samples, MIDI bytes) in time order, and the last
    message its display showed."""
    library = load()
    times = np.ascontiguousarray([time for time, _data in events], dtype=np.uint32)
    if len(times) and np.any(np.diff(times.astype(np.int64)) < 0):
        raise ValueError('MT-32 events must be in time order')
    lengths = np.ascontiguousarray([len(data) for _time, data in events], dtype=np.uint32)
    offsets = np.ascontiguousarray(np.concatenate(([0], np.cumsum(lengths)[:-1])) if len(lengths) else [],
                                   dtype=np.uint32)
    payload = np.frombuffer(b''.join(bytes(data) for _time, data in events) or b'\0', dtype=np.uint8).copy()
    output = np.zeros((frames, 2), dtype=np.float32)
    lcd = ctypes.create_string_buffer(32)
    control, pcm = roms.control, roms.pcm
    second = lambda images: images[1].data if len(images) > 1 else None
    pointer = lambda array: array.ctypes.data if array.size else None
    result = library.pop2_mt32_render(
        control[0].data, len(control[0].data), second(control), len(second(control) or b''),
        pcm[0].data, len(pcm[0].data), second(pcm), len(second(pcm) or b''),
        pointer(times), pointer(offsets), pointer(lengths), len(times), payload.ctypes.data,
        output.ctypes.data, frames, lcd, len(lcd))
    if result:
        raise Mt32Unavailable(ERRORS.get(result, f'the MT-32 emulator failed ({result})'))
    return output, lcd.value.decode('latin-1')
