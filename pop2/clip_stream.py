"""Send timed pictures and up to five PCM mixes over one private FFmpeg pipe.

A minimal, non-seekable Matroska stream keeps the game clock, including partial
poses at the two trim points. No intermediate video or hour-long WAVs. Only
our own fixed formats and numeric timestamps enter this stream.
"""

from struct import pack, unpack

from pop2.clip_audio import RATE
from pop2.render_opening import VIEWPORT_HEIGHT, VIEWPORT_WIDTH


def _integer(value):
    return value.to_bytes(max(1, (value.bit_length() + 7) // 8), 'big')


def _element(tag, value):
    data = _integer(value) if isinstance(value, int) else value
    return _integer(tag) + pack('>I', 0x10000000 | len(data)) + data


def _track(number, kind, codec, extra):
    return _element(0xae, _element(0xd7, number) + _element(0x73c5, number) +
                    _element(0x83, kind) + _element(0x86, codec) + extra)


def header(mixes, *, scale=1, packing=None):
    ebml = _element(0x1a45dfa3, _element(0x4282, b'matroska') + _element(0x4287, 4) + _element(0x4285, 2))
    segment = bytes.fromhex('18538067 01ffffffffffffff')  # unknown length
    info = _element(0x1549a966, _element(0x2ad7b1, 1000) + _element(0x4d80, b'PoP2') + _element(0x5741, b'PoP2'))
    if packing is None:
        # Original travels at native size. Negative DIB height selects top-down BGR.
        w, h = VIEWPORT_WIDTH, VIEWPORT_HEIGHT
        bitmap = pack('<IiiHHIIIIII', 40, w, -h, 1, 24, 0, w * h * 3, 0, 0, 0, 0)
    else:
        # The filter has already drawn the final picture. FourCC YUV is top-down.
        bits = {'I420': 12, 'I444': 24}[packing]
        w, h = VIEWPORT_WIDTH * scale, VIEWPORT_HEIGHT * scale
        bitmap = pack('<IiiHH4sIIIII', 40, w, h, 1, bits, packing.encode('ascii'), w*h*bits//8, 0, 0, 0, 0)
    # A one- or two-picture clip has too few timestamps to infer a frame
    # rate. Give system encoders a nominal 12 Hz instead of a 1 MHz clock.
    # Each block still carries its exact duration, including partial poses.
    nominal = _element(0x23e383, round(1_000_000_000 / 12))
    # FFmpeg 7 can pass an already-sized picture straight through scale
    # and keep the input colour tags even with explicit output options.
    # Matroska Colour identifies full-range RGB or limited-range BT.709
    # YUV, both with BT.709 transfer characteristics and primaries.
    matrix, levels = (0, 2) if packing is None else (1, 1)
    colour = _element(0x55b0, _element(0x55b1, matrix) + _element(0x55b9, levels) +
                      _element(0x55ba, 1) + _element(0x55bb, 1))
    picture = _element(0xe0, _element(0xb0, w) + _element(0xba, h) + colour)
    video = _track(1, 1, b'V_MS/VFW/FOURCC', nominal + _element(0x63a2, bitmap) + picture)
    fmt = _element(0xe1, _element(0xb5, pack('>d', RATE)) + _element(0x9f, 2) + _element(0x6264, 16))
    audio = b''.join(_track(i + 2, 2, b'A_PCM/INT/LIT', fmt) for i in range(mixes))
    return ebml + segment + info + _element(0x1654ae6b, video + audio)


def packet(stream, number, start, end, data):
    """One block per cluster. Absolute microseconds never accumulate rounding."""
    stamp = _element(0xe7, start)
    duration = _element(0x9b, end - start)
    # Write the small headers separately to avoid copying the entire picture.
    block = pack('>BII', 0xa1, 0x10000000 | (len(data) + 4), (0x80 + number) << 24)
    group = pack('>BI', 0xa0, 0x10000000 | (len(duration) + len(block) + len(data)))
    cluster = pack('>II', 0x1f43b675, 0x10000000 | (len(stamp) + len(group) + len(duration) + len(block) + len(data)))
    stream.write(cluster + stamp + group + duration + block)
    stream.write(data)


def _boxes(file, start, end):
    """Walk only FFmpeg's own finished, non-fragmented output. Skip mdat."""
    while start + 8 <= end:
        file.seek(start)
        size, tag = unpack('>I4s', file.read(8))
        if size == 1:  # large mdat in a long run
            size = unpack('>Q', file.read(8))[0]
        if size < 8 or start + size > end:
            raise ValueError('Incomplete MP4')
        yield tag, file.tell(), start + size
        start += size


def has_full_colour(path):
    """Verify FFmpeg's own 8-bit 4:4:4 output before announcing it as saved."""
    with path.open('rb') as file:
        start, end = 0, path.stat().st_size
        # We map video first. Walk only its sample description. The movie
        # payload can span gigabytes and contain arbitrary lookalike bytes.
        for expected in (b'moov', b'trak', b'mdia', b'minf', b'stbl', b'stsd'):
            for tag, left, right in _boxes(file, start, end):
                if tag == expected:
                    start, end = left, right
                    break
            else:
                return False
        # Skip the full-box flags and entry count, then the fixed fields
        # of the visual sample entry. No probe executable is required.
        for codec, pos, stop in _boxes(file, start + 8, end):
            if codec not in (b'avc1', b'vp09'):
                continue
            for tag, left, right in _boxes(file, pos + 78, stop):
                file.seek(left)
                if codec == b'avc1' and tag == b'avcC' and right - left >= 11:
                    # High 4:4:4 Predictive. FFmpeg writes chroma_format_idc,
                    # both bit depths and zero SPS extensions after the PPS.
                    profile = file.read(2)
                    file.seek(right - 4)
                    return profile == b'\x01\xf4' and file.read(4) == b'\xff\xf8\xf8\x00'
                if codec == b'vp09' and tag == b'vpcC' and right - left >= 12:
                    # Version 1, profile 1, depth 8, chromaSubsampling 3.
                    config = file.read(7)
                    return config[0] == 1 and config[4] == 1 and config[6] >> 1 == 0x43
    return False


def name_tracks(path, titles):
    """Keep handler_name and give mpv a real per-track title too.

    FFmpeg writes -metadata:s:a title as a raw 'name' atom. Many players
    including mpv look for the QuickTime title instead. Reserve four bytes
    in the value so the length and language can be written without moving
    any samples or changing any offsets, even for +faststart and co64.
    """
    with path.open('r+b') as file:
        boxes = list(_boxes(file, 0, path.stat().st_size))
        if not any(tag == b'mdat' for tag, _, _ in boxes):
            raise ValueError('Missing movie data')
        index = 0
        for tag, pos, end in boxes:
            if tag != b'moov':
                continue
            for tag, start, stop in _boxes(file, pos, end):
                if tag != b'trak':
                    continue
                for tag, a, b in _boxes(file, start, stop):
                    if tag != b'udta':
                        continue
                    for tag, left, right in _boxes(file, a, b):
                        if tag != b'name' or index >= len(titles):
                            continue
                        label = titles[index].encode('utf-8')
                        file.seek(left)
                        if right - left != len(label) + 4 or file.read(right - left) != b'PoP2' + label:
                            raise ValueError('Unexpected MP4 track title')
                        file.seek(left - 4)
                        file.write(b'\xa9nam' + pack('>HH', len(label), 0x15c7))  # eng
                        index += 1
        if index != len(titles):
            raise ValueError('Missing MP4 track title')
