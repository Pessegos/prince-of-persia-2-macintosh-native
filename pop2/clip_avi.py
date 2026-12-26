"""Short interleaved MJPEG + stereo PCM clips for players without FFmpeg."""

from io import BytesIO
from struct import pack

from pop2.clip_audio import RATE
from pop2.render_opening import VIEWPORT_HEIGHT as HEIGHT, VIEWPORT_WIDTH as WIDTH


def _chunk(tag, data):
    return tag + pack('<I', len(data)) + data + bytes(len(data) & 1)


def _stream(kind, codec, scale, rate, count, buffer, sample_size, info):
    right, bottom = (WIDTH, HEIGHT) if kind == b'vids' else (0, 0)
    header = pack('<4s4sIHH8I4h', kind, codec, 0, 0, 0, 0, scale, rate, 0, count, buffer,
                  0xffffffff, sample_size, 0, 0, right, bottom)
    return _chunk(b'LIST', b'strl' + _chunk(b'strh', header) + _chunk(b'strf', info))


def _header(fps, count, audio_size, largest):
    main = pack('<14I', round(1_000_000 / fps), fps * largest + RATE * 4, 0, 0x110,
                count, 0, 2, largest, WIDTH, HEIGHT, 0, 0, 0, 0)
    bitmap = pack('<IiiHH4sIiiII', 40, WIDTH, HEIGHT, 1, 24, b'MJPG', WIDTH * HEIGHT * 3, 0, 0, 0, 0)
    video = _stream(b'vids', b'MJPG', 1, fps, count, largest, 0, bitmap)
    wave = pack('<HHIIHHH', 1, 2, RATE, RATE * 4, 4, 16, 0)
    sound = _stream(b'auds', bytes(4), 4, RATE * 4, audio_size // 4, RATE * 4 // fps, 4, wave)
    return _chunk(b'LIST', b'hdrl' + _chunk(b'avih', main) + video + sound)


def write_avi(path, frames, fps, pcm):
    # Seek back to fill lengths and the largest buffer. Only the small idx1
    # table and the current picture are held in memory while encoding.
    with path.open('wb') as stream:
        index = bytearray()
        stream.write(b'RIFF\0\0\0\0AVI ' + _header(fps, 0, len(pcm), 0))
        stream.write(b'LIST\0\0\0\0')
        movi = stream.tell()
        stream.write(b'movi')

        def write(tag, data):
            index.extend(pack('<4sIII', tag, 0x10 if data else 0, stream.tell() - movi, len(data)))
            stream.write(_chunk(tag, data))

        count = largest = 0
        size = RATE * 4 // fps
        total = len(pcm) // size
        for image, copies in frames:
            encoded = BytesIO()
            image.save(encoded, 'JPEG', quality=96, subsampling=0)
            data = encoded.getvalue()
            largest = max(largest, len(data))
            for i in range(copies):
                # An empty AVI video chunk holds the previous picture.
                # Mixing 10 and 12 Hz then needs one JPEG per game frame
                # instead of 60 per second. Keep both final samples explicit
                # so readers measuring the last interval end on the right tick.
                write(b'00dc', data if i == 0 or count >= total - 2 else b'')
                write(b'01wb', pcm[count * size:(count + 1) * size])
                count += 1
        length = stream.tell() - movi
        stream.write(_chunk(b'idx1', index))
        size = stream.tell() - 8
        stream.seek(4)
        stream.write(pack('<I', size) + b'AVI ' + _header(fps, count, len(pcm), largest))
        stream.write(b'LIST' + pack('<I', length))
