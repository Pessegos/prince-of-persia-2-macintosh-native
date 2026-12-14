"""The DOS release's Sound Blaster music, played as PRINCE.EXE plays it.

The DOS game (1.0 to 1.1) keeps its songs as standard MIDI files in
MIDISND.DAT and NISMIDI.DAT. On an AdLib or Sound Blaster card it plays
them with its own sequencer (recovered below from PRINCE.EXE 1.0) through
Broderbund's FM driver (SNDDRVRS/MSB_PRO.DRV; MSBLAST.DRV and MADLIB.DRV
are the same code), which programs the card's OPL2 chip from the 128
patches of SNDDRVRS/PRESET33.DEF. The import runs that driver itself in an
x86 emulator and the OPL2 chip in Nuked OPL3 (pop2.opl), and keeps the
result as WAV files: nothing is synthesized during play.

On a Roland MT-32 (or a CM-32L or LAPC-I) the same songs play their MT-32
parts through Broderbund's MPU-401 driver (SNDDRVRS/MMPU401.DRV), after the
game has played SNDDRVRS/PRESET40.DEF, a song of SysEx messages that sets the
module up. The import runs that driver too and gives the bytes it sends to
the MPU-401 to Munt's MT-32 emulator (pop2.mt32), with the player's own
Roland ROMs. docs/DOS_AUDIO.md has the research and the files a player needs.
"""

from bisect import bisect_left
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import struct
import threading

import numpy as np

# Setup.cfg's music type for an AdLib, Sound Blaster or Pro Audio Spectrum
# (ds:1fa2): the custom SysEx commands addressed to it apply.
FM_DEVICE = 33
# The type for a Roland MT-32, LAPC-I or CM-32L, which plays PRESET40.DEF.
MT32_DEVICE = 40
TIMER_RATE = 240          # the sequencer's interrupts per second (ds:1fac)
DEFAULT_TEMPO = 500000    # microseconds per quarter note until a tempo event (ds:2057)
SAMPLE_RATE = 48000
# The driver's functions (AL 0-7 at entry 0100): 4 silences every voice
# (0x040e), 5 sets the volume (0 to 15), 6 loads the patch bank.
RESET, VOLUME, PRESETS = 4, 5, 6
FULL_VOLUME = 15          # 1:471e, called with 15 (sound on) or 0 (off)
FM_DRIVERS = ('MSB_PRO.DRV', 'MSBLAST.DRV', 'MADLIB.DRV')
FM_PRESETS = 'PRESET33.DEF'
MIDI_DRIVERS = ('MMPU401.DRV',)
MT32_PRESETS = 'PRESET40.DEF'
DRIVER_MAGIC = 0x12349876
INSTALLER_ARCHIVE = b'1.0'


class DosFilesMissing(ValueError):
    pass


# Reading the DOS files from an installed folder, a CD image or the CD's
# installer archive.

def _upper(name):
    return name.replace('\\', '/').upper()


@dataclass
class DosGame:
    """The DOS files the music needs, by upper-case name: the game folder's
    own files (MIDISND.DAT) and its driver folder's (SNDDRVRS/MSB_PRO.DRV).
    `origin` names where they came from, without the folders above it."""
    files: dict
    origin: str

    def read(self, name):
        loader = self.files.get(_upper(name))
        return None if loader is None else loader()

    def has(self, name):
        return _upper(name) in self.files


def _folder_files(folder):
    files = {}
    for path in Path(folder).iterdir():
        if path.is_file():
            files[_upper(path.name)] = path.read_bytes
        elif path.is_dir() and path.name.upper() == 'SNDDRVRS':
            for item in path.iterdir():
                if item.is_file():
                    files[f'SNDDRVRS/{item.name.upper()}'] = item.read_bytes
    return files


def _find_folder(folder, depth=3):
    """The folder at or below `folder` that holds MIDISND.DAT."""
    folder = Path(folder)
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return None
    if any(entry.is_file() and entry.name.upper() == 'MIDISND.DAT' for entry in entries):
        return folder
    if depth:
        for entry in entries:
            if entry.is_dir():
                found = _find_folder(entry, depth - 1)
                if found is not None:
                    return found
    return None


class _Image:
    """Random access to a disk image without reading all of it."""

    def __init__(self, path):
        self.path = Path(path)

    def read(self, offset, size):
        with self.path.open('rb') as handle:
            handle.seek(offset)
            return handle.read(size)


def _iso_entries(image, lba, size, depth=0):
    """{upper-case path: (offset, size)} of an ISO 9660 directory tree."""
    found = {}
    data = image.read(lba * 2048, size)
    position = 0
    while position < len(data):
        length = data[position]
        if length == 0:
            # Records never cross a sector: the rest of this one is padding.
            position = (position // 2048 + 1) * 2048
            continue
        record = data[position:position + length]
        position += length
        if len(record) < 34:
            break
        extent, extent_size = struct.unpack_from('<I', record, 2)[0], struct.unpack_from('<I', record, 10)[0]
        name = record[33:33 + record[32]]
        if name in (b'\0', b'\1'):
            continue
        name = name.split(b';')[0].rstrip(b'.').decode('latin-1').upper()
        if record[25] & 2:
            if depth < 4:
                for path, item in _iso_entries(image, extent, extent_size, depth + 1).items():
                    found[f'{name}/{path}'] = item
        else:
            found[name] = (extent * 2048, extent_size)
    return found


def _archive_files(data_at, size):
    """The files of the DOS CD's installer archive (PRINCE2/PRINCE1 on the
    Prince of Persia CD Collection): "1.01", a directory, then each file's
    bytes in directory order, uncompressed. `data_at(offset, size)` reads
    the archive."""
    header = data_at(0, 7)
    if len(header) < 7 or not header.startswith(INSTALLER_ARCHIVE) or header[4] != 0:
        return None
    directory_size = struct.unpack_from('<H', header, 5)[0]
    directory = data_at(7, directory_size)
    files, path, position = {}, [], 0
    offset = 7 + directory_size
    while position < len(directory):
        kind = directory[position]
        if kind in (1, 2):
            name = directory[position + 1:position + 14].split(b'\0')[0].decode('latin-1').upper()
            if kind == 1:
                path.append(name)
                position += 14
                continue
            length = struct.unpack_from('<I', directory, position + 14)[0]
            position += 18
            if offset + length > size:
                return None
            files['/'.join((*path, name))] = (offset, length)
            offset += length
        elif kind == 3:
            if path:
                path.pop()
            position += 1
        else:
            break
    return files


def _game_files(entries, reader):
    """The music's files among {path: where}: those of the folder holding
    MIDISND.DAT and of its SNDDRVRS folder, each read by reader(*where)."""
    homes = [path[:-len('MIDISND.DAT')] for path in entries if path.split('/')[-1] == 'MIDISND.DAT']
    if not homes:
        return None
    home = min(homes, key=len)
    files = {}
    for path, where in entries.items():
        if not path.startswith(home):
            continue
        name = path[len(home):]
        if '/' not in name or name.startswith('SNDDRVRS/') and name.count('/') == 1:
            files[name] = lambda where=where: reader(*where)
    return files


# A ZIP member at most this large is looked into for the CD's installer archive.
ZIP_ARCHIVE_LIMIT = 64 * 1024 * 1024


def _zip_files(path):
    """The music's files in a ZIP of the DOS game (its folder zipped, at any
    depth, or the CD's installer archive in it), or None. Each file is read
    from the ZIP when it is needed; the ZIP is not kept open."""
    import zipfile

    def read(member):
        with zipfile.ZipFile(path) as archive:
            return archive.read(member)

    with zipfile.ZipFile(path) as archive:
        members = [info for info in archive.infolist() if not info.is_dir()]
        entries = {_upper(info.filename).strip('/'): (info.filename,) for info in members}
        files = _game_files(entries, read)
        if files:
            return files, path.name
        for info in sorted(members, key=lambda item: item.filename):
            if info.file_size > ZIP_ARCHIVE_LIMIT:
                continue
            with archive.open(info) as member:
                if not member.read(len(INSTALLER_ARCHIVE)) == INSTALLER_ARCHIVE:
                    continue
            data = archive.read(info)
            found = _archive_files(lambda at, count: data[at:at + count], len(data))
            files = found and _game_files(found, lambda at, count: data[at:at + count])
            if files:
                return files, f'{path.name} ({info.filename})'
    return None


def open_dos_game(path):
    """The DOS music files of a folder, a ZIP of the game, a CD image (ISO
    9660), the CD's installer archive or any file in the game's folder (its
    PRINCE.EXE); DosFilesMissing when `path` holds none."""
    import zipfile

    path = Path(path)
    if path.is_dir():
        folder = _find_folder(path)
        if folder is None:
            raise DosFilesMissing(f'No DOS Prince of Persia 2 files (MIDISND.DAT) in {path}')
        return DosGame(_folder_files(folder), folder.name)
    # A CD image first: one can end with a ZIP's directory (its last file).
    game = _image_game(path)
    if game is not None:
        return game
    if zipfile.is_zipfile(path):
        try:
            found = _zip_files(path)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
            # A damaged ZIP, or one compressed or encrypted in a way Python cannot read.
            raise DosFilesMissing(f'{path.name} cannot be read: {error}') from error
        if found is None:
            raise DosFilesMissing(f'No DOS Prince of Persia 2 files (MIDISND.DAT) in {path}')
        return DosGame(*found)
    # A file of the game's folder (or of its SNDDRVRS folder).
    for folder in (path.parent, path.parent.parent):
        if _find_folder(folder, depth=0) == folder:
            return DosGame(_folder_files(folder), folder.name)
    raise DosFilesMissing(f'No DOS Prince of Persia 2 files (MIDISND.DAT) in {path}')


def _image_game(path):
    """The DOS game in a CD image or the CD's installer archive, or None."""
    image = _Image(path)
    size = path.stat().st_size
    archive = _archive_files(image.read, size)
    if archive is not None:
        files = _game_files(archive, image.read)
        if files:
            return DosGame(files, path.name)
    descriptor = image.read(16 * 2048, 2048)
    if descriptor[1:6] == b'CD001':
        root = descriptor[156:190]
        entries = _iso_entries(image, struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0])
        files = _game_files(entries, image.read)
        if files:
            return DosGame(files, path.name)
        # The CD Collection installs the DOS game from an archive.
        for name, (offset, length) in sorted(entries.items()):
            archive = _archive_files(lambda at, count, base=offset: image.read(base + at, count), length)
            if archive:
                files = _game_files(archive, lambda at, count, base=offset: image.read(base + at, count))
                if files:
                    return DosGame(files, f'{path.name} ({name})')
    return None


# DOS DAT archives (version 2, as the Princed project documents them).

def dat_resources(data):
    """{(tag, id): bytes} of a DOS DAT archive. Each resource follows its
    checksum byte, which makes all its bytes sum to 0xff."""
    try:
        index_offset, index_size = struct.unpack_from('<IH', data, 0)
        index = data[index_offset:index_offset + index_size]
        masters = struct.unpack_from('<H', index, 0)[0]
        resources = {}
        for master in range(masters):
            tag = index[2 + 6 * master:6 + 6 * master][::-1].decode('latin-1').strip('\0').lower()
            section = struct.unpack_from('<H', index, 6 + 6 * master)[0]
            for item in range(struct.unpack_from('<H', index, section)[0]):
                resource_id, offset, size = struct.unpack_from('<HIH', index, section + 2 + 11 * item)
                if offset + 1 + size > len(data):
                    raise ValueError(f'resource {tag} {resource_id} is cut short')
                if sum(data[offset:offset + 1 + size]) & 0xff != 0xff:
                    raise ValueError(f'resource {tag} {resource_id} is damaged (checksum)')
                resources[tag, resource_id] = bytes(data[offset + 1:offset + 1 + size])
    except struct.error as error:
        raise ValueError(f'not a DOS DAT archive: {error}') from error
    return resources


def songs(resources):
    """{id: standard MIDI file} of a DAT's sounds. A sound's first byte is
    its kind (0 PC speaker, 1 digitized, 2 MIDI; 0x80 marks a loop)."""
    return {resource_id: body[1:] for (tag, resource_id), body in resources.items()
            if tag == 'snd' and body[:1] and body[0] & 0x7f == 2 and body[1:5] == b'MThd'}


def track_name(song):
    """A song's first track name in lower case without its extension
    ('RoofA.mff' -> 'roofa'): the Macintosh and DOS songs share them."""
    for track in midi_tracks(song)[2]:
        position, status = 0, 0
        while position < len(track):
            _delta, position = read_number(track, position)
            byte = track[position]
            if byte == 0xff:
                kind = track[position + 1]
                length, position = read_number(track, position + 2)
                if kind == 3:
                    return track[position:position + length].decode('latin-1').strip().split('.')[0].lower()
                position += length
            elif byte in (0xf0, 0xf7):
                length, position = read_number(track, position + 1)
                position += length
            else:
                if byte & 0x80:
                    status, position = byte, position + 1
                position += 1 if status & 0xf0 in (0xc0, 0xd0) else 2
    return ''


# PRINCE.EXE's sequencer.

def read_number(data, position):
    """A variable-length number as 1:451e reads it: (value, next position).

    Each continuation byte shifts the 32-bit value with two separate 16-bit
    shifts, so a bit crossing the halves is lost (only numbers of four bytes
    are affected). Reading past the end raises IndexError."""
    value = 0
    while True:
        byte = data[position]
        position += 1
        value = ((value << 8) & 0xffffffff) | ((byte << 1) & 0xff)
        if byte & 0x80:
            value = ((value >> 16) >> 1) << 16 | (value & 0xffff) >> 1
        else:
            return value >> 1, position


def midi_tracks(song):
    """(format, division, [track bytes]) as 1:41bf finds them: each MTrk by
    the low 16 bits of its length; other chunks are skipped."""
    if song[:4] != b'MThd' or len(song) < 14:
        raise ValueError('not a standard MIDI file')
    header = struct.unpack_from('>H', song, 6)[0]
    form, count, division = struct.unpack_from('>HHH', song, 8)
    if form > 1 or division & 0x8000 or not division:
        raise ValueError('the DOS sequencer plays only MIDI formats 0 and 1 with a beat division')
    position, tracks = 8 + header, []
    while len(tracks) < count:
        if position + 8 > len(song):
            raise ValueError('a MIDI track is missing')
        tag, length = song[position:position + 4], struct.unpack_from('>H', song, position + 6)[0]
        start = position + 8
        position = start + length
        if tag == b'MTrk':
            tracks.append(song[start:position])
    return form, division, tracks


def ticks_per_interrupt(tempo, division):
    """MIDI ticks per timer interrupt, 16.16 fixed point, rounded as 1:4352
    computes it (three truncating 16.16 divisions)."""
    def divide(numerator, denominator):
        return (numerator << 16) // denominator if denominator else 0xffffffff

    per_tick = divide(tempo << 8, division << 16)
    per_interrupt = divide(1_000_000 << 8, TIMER_RATE << 16)
    return min(divide(per_interrupt, per_tick), 0xffffffff) if per_tick else 0xffffffff


@dataclass
class Performance:
    """A song as the sequencer plays it: the driver calls of each timer
    interrupt (0: the song's start), its cue points and its last interrupt."""
    calls: list = field(default_factory=list)      # (interrupt, ('channel', al, ah, dl, dh) | ('sysex', al, ah, data))
    markers: list = field(default_factory=list)    # (interrupt, text of the FF 07 event)
    end: int = 0
    # (interrupt, MIDI ticks played by then) for each interrupt that advanced.
    clock: list = field(default_factory=list)

    def seconds_at(self, tick):
        """When an event at `tick` plays (the first interrupt that reaches it)."""
        if tick <= 0:
            return 0.0
        index = bisect_left(self.clock, tick, key=lambda item: item[1])
        interrupt = self.clock[index][0] if index < len(self.clock) else self.end
        return min(interrupt, self.end) / TIMER_RATE


class _Track:
    __slots__ = ('data', 'position', 'counter', 'status')

    def __init__(self, data):
        self.data, self.position, self.counter, self.status = data, 0, 0, 0


def _signed(value):
    value &= 0xffffffff
    return value - 0x100000000 if value & 0x80000000 else value


def perform(song, device=FM_DEVICE, limit_seconds=3600):
    """`song` as PRINCE.EXE 1.0's sequencer (1:4190-4537) plays it.

    Timer interrupts come TIMER_RATE times a second; each one advances a
    16.16 tick accumulator and plays the events now due, track by track. A
    tempo event of the first track changes the rate (its two low bytes read
    swapped, as 1:450f reads them), the first track's end ends the song,
    and the custom SysEx commands 00 00 34 <device> <command> for `device`
    (or 0) mute, unmute or redirect channels instead of reaching the driver.
    """
    _form, division, data = midi_tracks(song)
    tracks = [_Track(item) for item in data]
    performance = Performance()
    channels = list(range(16))     # ds:2065: target channel, 0x80 mutes its notes
    state = {'rate': ticks_per_interrupt(DEFAULT_TEMPO, division), 'block15': False, 'now': 0}

    def play(index, track):
        """1:4398: the events now due on `track`; True when the song ends."""
        payload = track.data
        try:
            while True:
                byte = payload[track.position]
                track.position += 1
                if byte == 0xff:
                    kind = payload[track.position]
                    length, start = read_number(payload, track.position + 1)
                    if kind == 0x2f:
                        track.position -= 1
                        if index == 0:
                            return True
                        track.counter = 0x7fffffff
                        return False
                    if kind == 0x07 and length:
                        text = payload[start:start + length].decode('latin-1').strip()
                        performance.markers.append((state['now'], text))
                    elif kind == 0x51 and index == 0 and length >= 3:
                        # The tempo's high byte, then its other two as a little-endian word.
                        tempo = payload[start] << 16 | payload[start + 2] << 8 | payload[start + 1]
                        state['rate'] = ticks_per_interrupt(tempo, division)
                    track.position = start + length
                elif byte >= 0xf0:
                    length, start = read_number(payload, track.position)
                    message = payload[start:start + length]
                    track.position = start + length
                    if (message[:3] == b'\0\0\x34' and len(message) >= 5
                            and message[3] in (0, device)):
                        command = message[4]
                        argument = message[5] if len(message) > 5 else 0
                        if command == 0:
                            performance.calls.append((state['now'], ('sysex', 0xf0, argument, message)))
                        elif command == 1 and argument < 16:
                            channels[argument] |= 0x80
                        elif command == 2 and argument < 16:
                            channels[argument] &= 0x7f
                        elif command == 3 and argument < 16:
                            target = message[6] if len(message) > 6 else 0
                            channels[argument] = channels[argument] & 0x80 | target
                        elif command == 4:
                            # Fifteen entries: channel 15 keeps its target.
                            for channel in range(15):
                                channels[channel] = channels[channel] & 0x80 | channel
                        elif command == 5:
                            # As many entries as the message has bytes.
                            for channel in range(min(16, length)):
                                channels[channel] = (channels[channel] & 0x7f if argument
                                                     else channels[channel] | 0x80)
                        elif command in (6, 7):
                            state['block15'] = command == 6
                    else:
                        performance.calls.append((state['now'], ('sysex', byte, 0, message)))
                else:
                    if byte & 0x80:
                        track.status = byte
                    else:
                        track.position -= 1
                        byte = track.status
                        if not byte:
                            raise ValueError('running status without a status byte')
                    kind, channel = byte & 0xf0, byte & 0x0f
                    first = payload[track.position]
                    track.position += 1
                    second = 0
                    if kind not in (0xc0, 0xd0):
                        second = payload[track.position]
                        track.position += 1
                    target = channels[channel]
                    if not (kind == 0x90 and target & 0x80) and not (
                            target & 0x0f == 15 and state['block15']):
                        performance.calls.append((state['now'], ('channel', kind, target & 0x0f, first, second)))
                delta, track.position = read_number(payload, track.position)
                track.counter = _signed(track.counter + delta)
                if track.counter > 0:
                    return False
        except IndexError as error:
            raise ValueError('a MIDI track ends without an end-of-track event') from error

    # 1:421e sets each track up in turn and plays its first events at once.
    for index, track in enumerate(tracks):
        try:
            track.counter, track.position = read_number(track.data, 0)
        except IndexError as error:
            raise ValueError('an empty MIDI track') from error
        if track.counter == 0:
            play(index, track)
    fraction, played, limit = 0, 0, limit_seconds * TIMER_RATE
    while True:
        state['now'] += 1
        if state['now'] > limit:
            raise ValueError('the song does not end')
        fraction += state['rate'] & 0xffff
        ticks = (state['rate'] >> 16) + (fraction >> 16)
        fraction &= 0xffff
        if not ticks:
            continue
        played += ticks
        performance.clock.append((state['now'], played))
        for index, track in enumerate(tracks):
            track.counter = _signed(track.counter - ticks)
            if track.counter <= 0 and play(index, track):
                performance.end = state['now']
                return performance


# Broderbund's FM driver, in an x86 emulator.

DRIVER_SEGMENT, PRESET_SEGMENT, MESSAGE_SEGMENT, STACK_SEGMENT = 0x1000, 0x2000, 0x3000, 0x4000
RETURN_ADDRESS = 0x500     # a HLT the driver's far return lands on
MEMORY_SIZE = 0x100000     # the machine's memory: real mode's megabyte
# The emulated drivers' work, one thread at a time. Their port hooks call
# back into Python for every byte the driver writes, and threads taking
# turns there cost more than the work itself (eight threads rendered the
# MT-32 music slower than four). The synthesis, in C, runs on in parallel.
DRIVERS = threading.Lock()


def check_driver(driver):
    if len(driver) < 0x200 or struct.unpack_from('<I', driver, 0x90)[0] != DRIVER_MAGIC:
        raise ValueError('not a Broderbund sound driver')


class _Driver:
    """A Broderbund sound driver loaded in 16-bit Unicorn, called as the game
    calls it: a far call to its entry at 0100 with the function in AL."""

    def __init__(self, driver):
        from unicorn import UC_ARCH_X86, UC_HOOK_INSN, UC_MODE_16, Uc
        from unicorn.x86_const import UC_X86_INS_IN, UC_X86_INS_OUT

        check_driver(driver)
        self.engine = engine = Uc(UC_ARCH_X86, UC_MODE_16)
        engine.mem_map(0, MEMORY_SIZE)
        engine.mem_write(RETURN_ADDRESS, b'\xf4')
        engine.mem_write(DRIVER_SEGMENT * 16, bytes(driver))
        engine.hook_add(UC_HOOK_INSN, self._port_write, None, 1, 0, UC_X86_INS_OUT)
        engine.hook_add(UC_HOOK_INSN, self._port_read, None, 1, 0, UC_X86_INS_IN)

    def _port_write(self, _engine, port, _size, value, _data):
        pass

    def _port_read(self, _engine, _port, _size, _data):
        return 0

    def snapshot(self):
        """The machine's state (its memory and registers), for restore()."""
        return bytes(self.engine.mem_read(0, MEMORY_SIZE)), self.engine.context_save()

    def restore(self, state):
        """Put the machine back as snapshot() found it."""
        memory, context = state
        self.engine.mem_write(0, memory)
        self.engine.context_restore(context)

    def call(self, al, ah=0, dl=0, dh=0, es=0, bx=0, cx=0):
        from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_CX,
                                       UC_X86_REG_DS, UC_X86_REG_DX, UC_X86_REG_ES, UC_X86_REG_IP,
                                       UC_X86_REG_SP, UC_X86_REG_SS)
        engine = self.engine
        stack = 0xfff0 - 4
        engine.mem_write(STACK_SEGMENT * 16 + stack, struct.pack('<HH', RETURN_ADDRESS, 0))
        for register, value in ((UC_X86_REG_SS, STACK_SEGMENT), (UC_X86_REG_SP, stack),
                                (UC_X86_REG_AX, ah << 8 | al), (UC_X86_REG_DX, dh << 8 | dl),
                                (UC_X86_REG_BX, bx), (UC_X86_REG_CX, cx), (UC_X86_REG_ES, es),
                                (UC_X86_REG_DS, 0), (UC_X86_REG_CS, DRIVER_SEGMENT)):
            engine.reg_write(register, value)
        engine.emu_start(DRIVER_SEGMENT * 16 + 0x100, RETURN_ADDRESS, count=1_000_000)
        if engine.reg_read(UC_X86_REG_CS) * 16 + engine.reg_read(UC_X86_REG_IP) != RETURN_ADDRESS:
            raise RuntimeError(f'the sound driver did not return from function {al:#x}')

    def send(self, call):
        if call[0] == 'channel':
            _kind, al, ah, dl, dh = call
            self.call(al, ah=ah, dl=dl, dh=dh)
        else:
            _kind, al, ah, message = call
            self.engine.mem_write(MESSAGE_SEGMENT * 16, bytes(message[:0xfff0]))
            self.call(al, ah=ah, es=MESSAGE_SEGMENT, bx=0, cx=len(message))


class FmDriver(_Driver):
    """MSB_PRO.DRV with its OPL2 port writes kept as (register, value)."""

    def __init__(self, driver, presets, volume=FULL_VOLUME):
        if not presets or len(presets) < 1 + 16 * presets[0]:
            raise ValueError('the FM patch bank is incomplete')
        super().__init__(driver)
        engine = self.engine
        engine.mem_write(PRESET_SEGMENT * 16, bytes(presets))
        self.writes, self.address = [], 0
        # Function 1 (0339) measures the CPU against the timer to size the
        # delay loops after each port write; here the loops run once. Its
        # remaining work: the chip's first writes, the one built-in patch,
        # and the reset (040e).
        engine.mem_write(DRIVER_SEGMENT * 16 + 0x147, struct.pack('<HH', 1, 1))
        self.writes.extend(((0x01, 0x00), (0xbd, 0x00), (0x01, 0x20)))
        engine.mem_write(DRIVER_SEGMENT * 16 + 0x29a, struct.pack('<BHH', 1, 0x29f, DRIVER_SEGMENT))
        self.call(RESET)
        # 1:4580 then loads the patch bank (a count, then 16 bytes each) and
        # sets the volume (1:471e).
        self.call(PRESETS, ah=presets[0], es=PRESET_SEGMENT, bx=1)
        self.call(VOLUME, ah=volume)

    def _port_write(self, _engine, port, _size, value, _data):
        if port in (0x388, 0x220, 0x228):
            self.address = value & 0xff
        elif port in (0x389, 0x221, 0x229):
            self.writes.append((self.address, value & 0xff))

    def take(self):
        writes, self.writes = self.writes, []
        return writes


# MMPU401.DRV's ports (its defaults at 03b4 and 03b6) and the MPU-401's
# replies: a command (reset FF, UART mode 3F) is acknowledged with FE.
MPU_DATA, MPU_COMMAND = 0x330, 0x331
MPU_ACKNOWLEDGE = 0xfe
START = 1                 # MMPU401.DRV function 1 (0229): reset, UART mode, interrupt


class MpuDriver(_Driver):
    """MMPU401.DRV with the MIDI bytes it writes to the MPU-401 kept in order.

    Function 1 resets the interface (FF), puts it in UART mode (3F) and takes
    its interrupt; after that every byte written to the data port goes out on
    the MIDI cable as it is. Channel messages (AL 80-EF, the status from AL |
    AH, then DL and DH) are sent with the length MIDI gives them; F0 sends
    F0 and then CX bytes at ES:BX, F7 those bytes alone. Function 4 sends
    every channel All Notes Off (Bn 7B 00) and a centred pitch bend (En 00
    40); function 5 sets every channel's volume (Bn 07) to eight times the
    game's 0 to 15. The game never calls function 6 (a bank of SysEx
    messages) for an MT-32: it plays PRESET40.DEF instead (1:4105)."""

    def __init__(self, driver, volume=FULL_VOLUME):
        super().__init__(driver)
        self.bytes, self.replies = bytearray(), []
        self.call(START)
        if self.replies or self.bytes:
            raise RuntimeError('the MPU-401 driver did not start as expected')
        # 1:4627: the volume is set once the driver is ready.
        self.call(VOLUME, ah=volume)

    def _port_write(self, _engine, port, _size, value, _data):
        if port == MPU_DATA:
            self.bytes.append(value & 0xff)
        elif port == MPU_COMMAND:
            self.replies.append(MPU_ACKNOWLEDGE)

    def _port_read(self, _engine, port, _size, _data):
        if port == MPU_COMMAND:
            # Bit 6 clear: ready for a byte. Bit 7 clear: a reply to read.
            return 0x00 if self.replies else 0x80
        if port == MPU_DATA:
            return self.replies.pop(0) if self.replies else MPU_ACKNOWLEDGE
        return 0

    def take(self):
        data, self.bytes = bytes(self.bytes), bytearray()
        return data

    def snapshot(self):
        return super().snapshot(), bytes(self.bytes), tuple(self.replies)

    def restore(self, state):
        machine, sent, replies = state
        super().restore(machine)
        self.bytes, self.replies = bytearray(sent), list(replies)


# Rendering.

# The OPL2's level beside the port's sounds. The port plays the game's 8-bit
# samples at 64 times their values, a quarter of the 16-bit scale a Sound
# Blaster's DAC gives them; the chip's own 16-bit output is scaled the same,
# keeping the card's balance of music and effects (as DOSBox mixes them).
# Without the chip's offset (below), the median song sounds about 4 dB
# quieter than its Macintosh version.
FM_GAIN = 0.25
# The driver waits after each port write (MSB_PRO.DRV 08c0, 08cc) in loops
# that its function 1 (0339) sizes against the timer: [0147] after the
# address is a thirtieth of the loops of its counting loop in one timer
# period (divisor 0x13b2), plus 2, and [0149] after the data half that, plus
# 1. Where its waiting loop costs what its counting loop does (a 386 or 486,
# within about 10%), a register is written every 1.5/30 of that period:
# 211 microseconds, and a note (13 registers) takes 2.7 ms. The chip sees
# every write in turn: a voice released and keyed again by one interrupt's
# calls gets its new attack, and the notes of one interrupt start in turn.
WRITE_SECONDS = 1.5 / 30 * 0x13b2 / 1193182
# After the song the driver's reset stops every voice (frequency 0, key
# off). What sounds on (the release of a voice it froze) is kept up to this
# long, then faded; a residue below SILENCE (-60 dBFS) is dropped.
TAIL_SECONDS = 0.5
FADE_SECONDS = 0.005
SILENCE = 32
# The chip's output is not centred on zero: the half and quarter sines of its
# waveforms are positive only, so the sum carries an offset that follows the
# notes (in some songs most of the signal). A card's output is AC-coupled and
# passes none of it. Kept, the offset is a step, a click, whenever the game
# stops a song in the middle. A first-order high-pass this low removes it and
# leaves the music (30 Hz loses 0.1 dB); a new offset decays in 32 ms (1/e).
OFFSET_CUTOFF = 5.0


def remove_offset(pcm, rate, cutoff=OFFSET_CUTOFF, block=4096, gain=None):
    """`pcm` (frames, channels) through a first-order DC blocker,
    y[n] = x[n] - x[n-1] + a y[n-1], as float64; with `gain`, scaled by it,
    rounded and clipped to int16. Each block is solved at once:
    y[k] = a^k (a y[-1] + sum over j <= k of d[j] / a^j), d the differences.
    Only a block at a time is held in float64, not the whole song."""
    a = np.exp(-2 * np.pi * cutoff / rate)
    pcm = np.asarray(pcm)
    output = np.empty(pcm.shape, dtype=np.float64 if gain is None else np.int16)
    powers = a ** np.arange(block, dtype=np.float64)
    last_input = np.zeros(pcm.shape[1])
    last_output = np.zeros(pcm.shape[1])
    # Reuse a contiguous row for each channel's running sum. Subtract
    # in float64 even for int16 input, before applying gain or clipping.
    work = np.empty((pcm.shape[1], block), dtype=np.float64)
    for start in range(0, len(pcm), block):
        chunk = pcm[start:start + block]
        scale = powers[:len(chunk)]
        filtered = work[:, :len(chunk)]
        filtered[:, 0] = chunk[0] - last_input
        np.subtract(chunk[1:].T, chunk[:-1].T, dtype=np.float64, out=filtered[:, 1:])
        filtered /= scale
        np.cumsum(filtered, axis=1, out=filtered)
        filtered += (a * last_output)[:, None]
        filtered *= scale
        last_input[:] = chunk[-1]
        last_output[:] = filtered[:, -1]
        if gain is not None:
            filtered *= gain
            np.rint(filtered, out=filtered)
            np.clip(filtered, -32768, 32767, out=filtered)
        output[start:start + len(chunk)] = filtered.T
    return output


@dataclass
class RenderedSong:
    pcm: np.ndarray            # int16, (frames, 2)
    duration: float            # seconds to the song's end, as the game counts it
    markers: dict              # {cue point text: seconds}
    performance: Performance


def render_song(song, driver, presets, rate=SAMPLE_RATE, gain=FM_GAIN, device=FM_DEVICE):
    from pop2 import opl

    frame = lambda interrupt: interrupt * rate // TIMER_RATE
    spacing = round(WRITE_SECONDS * rate * 1000)      # thousandths of a frame
    with DRIVERS:
        performance = perform(song, device)
        fm = FmDriver(driver, presets)
        # The chip as the game set it up, before the song.
        writes = [(0, register, value) for register, value in fm.take()]
        clock = 0

        def written(interrupt):
            # Each register a write after the one before; the driver's work
            # starts at its interrupt or, still busy, where it left off.
            nonlocal clock
            clock = max(clock, frame(interrupt) * 1000)
            for register, value in fm.take():
                writes.append((clock // 1000, register, value))
                clock += spacing

        fm.call(RESET)                    # 1:41b9: every song starts with a reset
        written(0)
        for interrupt, call in performance.calls:
            fm.send(call)
            written(interrupt)
        end = frame(performance.end)
        fm.call(RESET)                    # 1:429d: the song's end
        written(performance.end)
    tail, fade = round(TAIL_SECONDS * rate), round(FADE_SECONDS * rate)
    pcm = remove_offset(opl.render(writes, end + tail + fade, rate), rate, gain=gain)
    return _finished(pcm, end, tail, fade, performance)


def _finished(pcm, end, tail, fade, performance):
    """The song `pcm` (int16, its end at frame `end`) with what sounds on for
    up to `tail` frames after the end, faded over `fade` frames."""
    sounding = np.flatnonzero(np.abs(pcm[end:end + tail].astype(np.int32)).max(axis=1) >= SILENCE)
    length = end + (int(sounding[-1]) + 1 if len(sounding) else 0) + fade
    pcm = pcm[:length].copy()
    pcm[-fade:] = np.rint(pcm[-fade:] * np.linspace(1, 0, fade)[:, None]).astype(np.int16)
    markers = {}
    for interrupt, text in performance.markers:
        markers.setdefault(text, interrupt / TIMER_RATE)
    return RenderedSong(pcm, performance.end / TIMER_RATE, markers, performance)


# The MT-32 version.

# The MIDI cable's speed: 31250 baud, ten bits a byte.
MIDI_BYTE_SECONDS = 10 / 31250
# Between the module's setup and a song: the game plays PRESET40.DEF while it
# starts and waits for its end (1:4140); the songs come seconds later, after
# the title screens. A second of quiet lets the module finish the setup.
SETUP_GAP_SECONDS = 1.0
# An MT-32 song rings on after the reset that ends it (its notes' release and
# the module's reverb) for up to this long.
MT32_TAIL_SECONDS = 2.0
# The module's output at the Macintosh music's level: at full scale (as
# DOSBox mixes it) the median song is about 9 dB louder than its Macintosh
# version (loudness of the sounding parts), and a few would clip.
MT32_GAIN = 0.35


def setup_song(presets):
    """PRESET40.DEF's song: the file is a sound resource, its kind (2, MIDI)
    and a standard MIDI file."""
    if presets[:1] != b'\x02' or presets[1:5] != b'MThd':
        raise ValueError('PRESET40.DEF is not the MT-32 setup song')
    return presets[1:]


def arrival_seconds(events):
    """When the last of `events`, (interrupt, bytes) in order, has crossed
    the MIDI cable: a byte waits for those before it."""
    arrival = 0.0
    for interrupt, data in events:
        arrival = max(arrival, interrupt / TIMER_RATE) + len(data) * MIDI_BYTE_SECONDS
    return arrival


class _Mt32Start:
    """The game's start on an MT-32, the same before every song: the
    driver's start and the setup song through it, then the gap before the
    song. `driver` is left at that moment, `state` (its snapshot) puts it
    back there."""

    def __init__(self, driver, setup):
        mpu = MpuDriver(driver)
        events = [(0, mpu.take())]
        setup_performance = perform(setup, MT32_DEVICE)
        mpu.call(RESET)                   # 1:41b9: every song starts with a reset
        events.append((0, mpu.take()))
        for interrupt, call in setup_performance.calls:
            mpu.send(call)
            events.append((interrupt, mpu.take()))
        mpu.call(RESET)                   # 1:429d: the setup song's end
        events.append((setup_performance.end, mpu.take()))
        # The song starts when the setup has played and crossed the cable (on
        # an interrupt that falls on a sample of the module's 32 kHz).
        self.start = -(-round((arrival_seconds(events) + SETUP_GAP_SECONDS) * TIMER_RATE) // 3) * 3
        self.events = tuple(events)
        self.driver, self.state = mpu, mpu.snapshot()


@lru_cache(maxsize=4)
def _mt32_start(driver, setup):
    return _Mt32Start(driver, setup)


def mt32_song_start(driver, setup):
    """The interrupt every song starts on, after the game's start (`setup`,
    PRESET40.DEF's song, through the MPU-401 `driver`)."""
    with DRIVERS:
        return _mt32_start(bytes(driver), bytes(setup)).start


def mt32_events(song, driver, setup):
    """The MIDI bytes the MPU-401 sends for `song`, after the game's start:
    ([(interrupt, bytes)], interrupt of the song's start, its Performance).
    Interrupts count from the driver's start, TIMER_RATE a second.

    The start is the same for every song: it goes through the driver once
    (the setup's 20 KB of SysEx cost far more than a song's own calls), and
    the driver is put back as the start left it before each song."""
    with DRIVERS:
        begun = _mt32_start(bytes(driver), bytes(setup))
        mpu, start = begun.driver, begun.start
        mpu.restore(begun.state)
        events = list(begun.events)
        performance = perform(song, MT32_DEVICE)
        mpu.call(RESET)
        events.append((start, mpu.take()))
        for interrupt, call in performance.calls:
            mpu.send(call)
            events.append((start + interrupt, mpu.take()))
        mpu.call(RESET)
        events.append((start + performance.end, mpu.take()))
    return [(interrupt, data) for interrupt, data in events if data], start, performance


def render_mt32_song(song, driver, presets, roms, rate=SAMPLE_RATE, gain=MT32_GAIN):
    """`song` on an MT-32 with `roms` (a pop2.mt32.RomSet), from its start
    after the game's setup song; also the message the module's display
    showed last."""
    from pop2 import mt32

    if rate != mt32.OUTPUT_RATE:
        raise ValueError(f'the MT-32 renders at {mt32.OUTPUT_RATE} Hz')
    events, start, performance = mt32_events(song, driver, setup_song(presets))
    to_synth = lambda interrupt: interrupt * mt32.SYNTH_RATE // TIMER_RATE
    to_frame = lambda interrupt: interrupt * rate // TIMER_RATE
    tail, fade = round(MT32_TAIL_SECONDS * rate), round(FADE_SECONDS * rate)
    first, end = to_frame(start), to_frame(start + performance.end) - to_frame(start)
    pcm, display = mt32.render(roms, [(to_synth(interrupt), data) for interrupt, data in events],
                               first + end + tail + fade)
    # Its output is AC-coupled like a card's: the same high-pass as the FM.
    pcm = remove_offset(pcm[first:], rate, gain=gain * 32768)
    return _finished(pcm, end, tail, fade, performance), display


def fm_files(game):
    """(driver, patch bank) for the FM music from a DosGame."""
    driver = next((game.read(f'SNDDRVRS/{name}') for name in FM_DRIVERS
                   if game.has(f'SNDDRVRS/{name}')), None)
    presets = game.read(f'SNDDRVRS/{FM_PRESETS}')
    if driver is None or presets is None:
        # An installation set up for an FM card keeps its copies as these.
        installed, bank = game.read('MIDI.DRV'), game.read('PRESETS.DEF')
        if installed is not None and bank is not None and installed[:64].strip().decode(
                'latin-1', 'replace').startswith(('Ad Lib', 'Sound Blaster')) and len(bank) == 2049:
            driver, presets = installed, bank
    if driver is None or presets is None:
        raise DosFilesMissing('The DOS files lack the Sound Blaster driver (SNDDRVRS/MSB_PRO.DRV '
                              'and SNDDRVRS/PRESET33.DEF)')
    check_driver(driver)
    return driver, presets


def mt32_files(game):
    """(MPU-401 driver, MT-32 setup song) from a DosGame."""
    driver = next((game.read(f'SNDDRVRS/{name}') for name in MIDI_DRIVERS
                   if game.has(f'SNDDRVRS/{name}')), None)
    presets = game.read(f'SNDDRVRS/{MT32_PRESETS}')
    if driver is None or presets is None:
        # An installation set up for an MT-32 keeps its copies as these.
        installed, bank = game.read('MIDI.DRV'), game.read('PRESETS.DEF')
        if (installed is not None and bank is not None
                and installed[:64].decode('latin-1', 'replace').startswith('Roland MPU-401')
                and bank[:5] == b'\x02MThd' and track_name(bank[1:]) == 'mt-32'):
            driver, presets = installed, bank
    if driver is None or presets is None:
        raise DosFilesMissing('The DOS files lack the MT-32 driver (SNDDRVRS/MMPU401.DRV '
                              'and SNDDRVRS/PRESET40.DEF)')
    check_driver(driver)
    setup_song(presets)
    return driver, presets
