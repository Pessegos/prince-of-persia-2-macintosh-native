"""The port's own DOS arrangements of three Macintosh songs the DOS release
lacks (a port exception: docs/DOS_AUDIO.md, "The port's arrangements").

The DOS release has two rooftop songs where the Macintosh has four: its roofc
and roofd (MIDISND 10248 and 10249) are put together from halves of roofa
and roofb, the melodies too, where the Macintosh RoofC and RoofD have
melodies of their own over the same halves. Its killhead (10147) is a note
for note copy of snakkill (10149), where the Macintosh KillHead is a song of
its own. Here those DOS songs take the Macintosh notes, written the way the
DOS songs carry the same Macintosh parts (roofa and roofb for the rooftops;
snakkill, KillHead's sibling, and throfire for the killhead); every other
event of the DOS song is kept. The result goes to the same sequencer and
drivers as the DOS songs.
"""

from collections import defaultdict
import io

from pop2.dos_audio import midi_tracks, read_number

# A note-off before the events of its tick, a note-on after them.
OFF, KEPT, ON = 0, 1, 2
END_OF_TRACK = b'\xff\x2f'
# Broderbund's SysEx to the FM device (33): leave channel 9 (the MT-32's
# drums) or 1 alone, as throfire does.
FM_LEAVES_9 = bytes.fromhex('f007000034210109f7')
FM_LEAVES_1 = bytes.fromhex('f007000034210101f7')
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
# The killhead. snakkill carries the Macintosh SnakKill's lead (program 0)
# on channels 1 and 10 and its program 7 part on 2 and 11, an octave up, as
# long and when the Macintosh has them; throfire, the one other song with
# KillHead's two drums (program 9), plays them on the MT-32's rhythm part
# (channel 9) and on FM program 10 (channel 12), 54 ticks long, with the FM
# told to leave channel 9 alone. Each part's velocities are scaled to its
# DOS model's mean (snakkill's channels 1 and 2, throfire's drums), without
# passing 120. The FM plays the lead once (channel 10, as throfire, which
# leaves channel 1 to the MT-32): two copies of it start 2.7 ms apart (the
# driver's writes) and partly cancel, and they fill the chip's nine voices.
KILL_CHANNELS = {0: (1, 10), 7: (2, 11)}
KILL_MEAN = {0: 70.6, 7: 102.5, 9: 81.4}
KILL_DRUMS = {49: (43, 48), 52: (44, 49)}     # Macintosh note: (MT-32 rhythm key, FM note)
KILL_DRUM_TICKS = 54
FM_DRUMS = (12, 10)                           # channel, FM program
# snakkill's bass (program 3, which killhead keeps): sustained octaves on
# channel 3, and on channel 4 (its detuned voice) for the note under the
# brass. F under the opening until the brass's C#; C# from 34 ticks before
# it; C under the final phrase until 290 ticks before the end; velocities
# 91, 91 and 73. Here G under KillHead's opening and its G/G# trill, C# from
# 34 ticks before its brass C# to 44 ticks after its last note, C from that
# last note (a C) to 290 ticks before the end.
BASS_NOTES = ((3, 43, 91), (4, 37, 91), (3, 36, 73))   # channel, lower note, velocity
BASS_LEAD = 34
BASS_HOLD = 44
BASS_RELEASE = 290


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


def killhead(dos, mac):
    """The DOS killhead `dos` (snakkill's notes) with the Macintosh KillHead
    `mac` in their place, and snakkill's bass under it."""
    events = _single_track(dos)
    end = events[-1][0]
    sounding, parts = defaultdict(list), defaultdict(list)
    for tick, program, message in _mac_messages(mac):
        key = message.channel, message.note
        if message.type == 'note_on' and message.velocity:
            sounding[key].append((tick, message.velocity))
        elif sounding[key]:
            start, velocity = sounding[key].pop(0)
            parts[program].append((start, message.note, velocity, tick - start))
    if set(parts) != set(KILL_MEAN) or set(note for _start, note, *_rest in parts[9]) - set(KILL_DRUMS):
        raise ValueError('the Macintosh song is not KillHead')
    body = [(tick, KEPT, raw) for tick, raw in events[:-1] if not (raw[0] < 0xf0 and raw[0] & 0xf0 in (0x80, 0x90))]
    body += [(0, KEPT, bytes([0xc0 | FM_DRUMS[0], FM_DRUMS[1]])), (0, KEPT, FM_LEAVES_9), (0, KEPT, FM_LEAVES_1)]
    for program, notes in parts.items():
        scale = _scale([velocity for _start, _note, velocity, _length in notes], KILL_MEAN[program])
        for start, note, velocity, length in notes:
            velocity = _velocity(velocity, scale)
            if program == 9:
                for channel, pitch in zip((9, FM_DRUMS[0]), KILL_DRUMS[note]):
                    _note(body, start, min(start + KILL_DRUM_TICKS, end), channel, pitch, velocity)
            else:
                for channel in KILL_CHANNELS[program]:
                    _note(body, start, min(start + length, end), channel, note + 12, velocity)
    brass = min(start for start, *_rest in parts[7])
    last = max(start for start, *_rest in parts[0])
    spans = ((0, brass), (brass - BASS_LEAD, last + BASS_HOLD), (last, end - BASS_RELEASE))
    for (channel, low, velocity), (start, stop) in zip(BASS_NOTES, spans):
        for pitch in (low, low + 12):
            _note(body, start, stop, channel, pitch, velocity)
    return _written(dos, body, events[-1])


# {DOS MIDISND resource: (the Macintosh cue whose song it takes, arrangement)}
ARRANGEMENTS = {10248: (42, rooftop), 10249: (43, rooftop), 10147: (137, killhead)}


def arranged(resource_id, dos, mac):
    """The port's arrangement of DOS song `resource_id` (MIDISND.DAT) from
    the Macintosh song `mac`, or None when it has none."""
    if resource_id not in ARRANGEMENTS:
        return None
    return ARRANGEMENTS[resource_id][1](dos, mac)
