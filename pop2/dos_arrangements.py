"""The port's own DOS arrangements of two Macintosh songs the DOS release
lacks (a port exception: docs/DOS_AUDIO.md, "The port's arrangements").

The DOS release has two rooftop songs where the Macintosh has four: its roofc
and roofd (MIDISND 10248 and 10249) are put together from halves of roofa
and roofb, the melodies too, where the Macintosh RoofC and RoofD have
melodies of their own over the same halves. Here those DOS songs take the
Macintosh melodies, written the way roofa and roofb carry the same Macintosh
parts; every other event of the DOS song is kept. The result goes to the
same sequencer and drivers as the DOS songs.
"""

from collections import defaultdict
import io

from pop2.dos_audio import midi_tracks, read_number

# A note-off before the events of its tick, a note-on after them.
OFF, KEPT, ON = 0, 1, 2
END_OF_TRACK = b'\xff\x2f'
LOUDEST = 120                 # about the loudest note of the DOS parts copied

# The rooftops. roofa and roofb carry the Macintosh lead (program 0) on
# channel 1 and its program 7 part on channel 2, both played by the FM and
# the MT-32 versions: each note with its octave above (a chord the Macintosh
# already plays in octaves as it is), an octave down where the octave above
# would pass their highest note, 92; each as long as 0.9 of the time to the
# next onset, at most 216 ticks (480 to the beat); the velocities scaled to
# their leads' mean, 86, without passing 120; onsets on the sixteenths.
ROOF_CHANNELS = {0: 1, 7: 2}
ROOF_MEAN = 86.0
ROOF_TOP = 92
ROOF_LONGEST = 216
SIXTEENTH = 120
GRID_SLACK = 10               # ticks: a few of the Macintosh RoofD's onsets lie just off the grid


def track_events(track):
    """[(tick, raw event)] of a MIDI track, running status written out."""
    events, position, status, now = [], 0, 0, 0
    while position < len(track):
        delta, position = read_number(track, position)
        now += delta
        byte = track[position]
        if byte == 0xff:
            length, start = read_number(track, position + 2)
            events.append((now, bytes(track[position:start + length])))
            position = start + length
        elif byte in (0xf0, 0xf7):
            length, start = read_number(track, position + 1)
            events.append((now, bytes(track[position:start + length])))
            position = start + length
        else:
            if byte & 0x80:
                status, position = byte, position + 1
            size = 1 if status & 0xf0 in (0xc0, 0xd0) else 2
            events.append((now, bytes([status]) + bytes(track[position:position + size])))
            position += size
    return events


def variable_number(value):
    groups = [value & 0x7f]
    value >>= 7
    while value:
        groups.append(0x80 | value & 0x7f)
        value >>= 7
    return bytes(reversed(groups))


def _single_track(song):
    """The events of a format 0 song that ends with its end of track."""
    form, _division, tracks = midi_tracks(song)
    if form != 0 or len(tracks) != 1:
        raise ValueError('the DOS song is not a format 0 song')
    events = track_events(tracks[0])
    if not events or events[-1][1][:2] != END_OF_TRACK:
        raise ValueError('the DOS song does not end with its end of track')
    return events


def _written(song, body, end):
    """`song` with its track made of `body` ([(tick, order, raw)], put in
    order of tick, then OFF, KEPT, ON, in the given order among equals) and
    `end`, its end of track as (tick, raw), last."""
    if any(tick > end[0] for tick, *_rest in body):
        raise ValueError('an arranged note passes the end of the DOS song')
    data, now = bytearray(), 0
    for tick, raw in [(tick, raw) for tick, _order, raw in sorted(body, key=lambda item: item[:2])] + [end]:
        data += variable_number(tick - now) + raw
        now = tick
    if len(data) > 0xffff:
        raise ValueError('the arranged track is too long for the DOS sequencer')   # it reads 16 bits
    header = song[:8 + int.from_bytes(song[4:8], 'big')]
    return header + b'MTrk' + len(data).to_bytes(4, 'big') + bytes(data)


def _note(events, start, stop, channel, pitch, velocity):
    events.append((start, ON, bytes([0x90 | channel, pitch, velocity])))
    events.append((stop, OFF, bytes([0x80 | channel, pitch, 0x40])))


def _mac_messages(mac):
    """(tick, program, message) of a Macintosh song's note messages, in the
    order of their ticks."""
    import mido

    midi = mido.MidiFile(file=io.BytesIO(mac))
    if midi.ticks_per_beat != 480:
        raise ValueError('the Macintosh song is not at 480 ticks to the beat')
    programs, tick = {}, 0
    for message in mido.merge_tracks(midi.tracks):
        tick += message.time
        if message.type == 'program_change':
            programs[message.channel] = message.program
        elif message.type in ('note_on', 'note_off'):
            yield tick, programs.get(message.channel), message


def _scale(velocities, mean):
    return min(mean / (sum(velocities) / len(velocities)), LOUDEST / max(velocities))


def _velocity(velocity, scale):
    return max(1, min(127, round(velocity * scale)))


def rooftop(dos, mac):
    """The DOS rooftop song `dos` with the melody of the Macintosh song `mac`
    on channels 1 and 2 in place of its own."""
    events = _single_track(dos)
    end = events[-1][0]
    slots = defaultdict(dict)
    for tick, program, message in _mac_messages(mac):
        if program in ROOF_CHANNELS and message.type == 'note_on' and message.velocity:
            grid = round(tick / SIXTEENTH) * SIXTEENTH
            start = grid if abs(tick - grid) <= GRID_SLACK else tick
            chord = slots[program].setdefault(start, {})
            chord[message.note] = max(chord.get(message.note, 0), message.velocity)
    if 0 not in slots:
        raise ValueError('the Macintosh song has no lead')
    parts = {program: sorted((start, sorted(chord), max(chord.values())) for start, chord in starts.items())
             for program, starts in slots.items()}
    scale = _scale([velocity for _start, _pitches, velocity in parts[0]], ROOF_MEAN)
    body = [(tick, KEPT, raw) for tick, raw in events[:-1]
            if not (raw[0] < 0xf0 and raw[0] & 0xf0 in (0x80, 0x90) and raw[0] & 0x0f in ROOF_CHANNELS.values())]
    for program, chords in parts.items():
        channel = ROOF_CHANNELS[program]
        shift = -12 if max(max(pitches) for _start, pitches, _velocity in chords) + 12 > ROOF_TOP else 0
        onsets = [start for start, _pitches, _velocity in chords]
        following = dict(zip(onsets, onsets[1:]))
        for start, pitches, velocity in chords:
            if start >= end:
                continue
            length = min(ROOF_LONGEST, round(0.9 * (following.get(start, end + 2 * SIXTEENTH) - start)))
            stop = min(start + max(length, 1), end)
            pitches = {pitch + shift for pitch in pitches}
            if not any(pitch + 12 in pitches for pitch in pitches):
                pitches |= {pitch + 12 for pitch in pitches}
            for pitch in sorted(pitches):
                _note(body, start, stop, channel, pitch, _velocity(velocity, scale))
    return _written(dos, body, events[-1])


# {DOS MIDISND resource: (the Macintosh cue whose song it takes, arrangement)}
ARRANGEMENTS = {10248: (42, rooftop), 10249: (43, rooftop)}


def arranged(resource_id, dos, mac):
    """The port's arrangement of DOS song `resource_id` (MIDISND.DAT) from
    the Macintosh song `mac`, or None when it has none."""
    if resource_id not in ARRANGEMENTS:
        return None
    return ARRANGEMENTS[resource_id][1](dos, mac)
