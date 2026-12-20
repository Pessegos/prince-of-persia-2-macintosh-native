"""The Persian kitten on the rug in the level-one market."""

import random
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image


MARKET = 14
ORIGIN = (342, 228)
# Market palette, Rooftops CTBL 3501.
INKS = {
    'k': (33, 24, 16), 'e': (49, 33, 24), 'd': (67, 50, 43), 'c': (92, 75, 67),
    'b': (100, 83, 75), 'u': (141, 116, 92), 'r': (159, 133, 108), 's': (202, 176, 141),
    'f': (218, 206, 163), 'w': (237, 220, 184), 'W': (246, 237, 194), 'n': (149, 75, 59),
    'a': (237, 184, 116), 'p': (184, 125, 92), 'o': (59, 50, 50), 'z': (27, 27, 36),
    'v': (36, 43, 92), 'h': (50, 59, 92), 'j': (17, 27, 92), 't': (116, 100, 92),
}


def draw(canvas, x, y, *rows, flip=False):
    for j, row in enumerate(rows):
        for i, key in enumerate(row[::-1] if flip else row):
            if key != '.':
                canvas.putpixel((x + i, y + j), INKS[key])


# Seat on the rug. Near side catches a little reflected blue.
def coat(canvas, x, y, rise, alert, tail):
    def part(i, j, *rows):
        draw(canvas, x + i, y + j, *rows)

    part(0, 14,
        '....vvjjjvvvjjvvvvvvj...',
        '.jvvzzzzzzzzzzzzzzozzvv.',
        '...jvhozzzozzzzzzzzzv...',
        '......j.jvvvvjj.j.......')
    part(0, 6,
        '.....dddeeddd...........',
        '...dsfwwwwwwfsd.........',
        '..sfwWWwwwwwffsd........',
        '.dfwWwwwfffffwwsr.......',
        '.swwwffffsfwffwfsd......',
        'dfwffffsfsswwwfffrd.....',
        'dfffssfsssrfwffsfsscd...',
        '.rssrrsruussssrsssrrcd..',
        '..cruruubrruurruuubcc...',
        '....oddddoddddooodoo....')
    if rise:
        part(4, 5,
            '..ddeedd....',
            '.sfwwwwfsd..',
            'fwWWwwwfff..')
    part(12, 9,
        '...dfsssd...',
        '..dswwffsc..',
        '..rwwwwwsr..',
        '..fwffwfsc..',
        '.dffssrssbc.',
        'dsWWwcdwWfsd',
        '.drruddrsud.')
    if alert:
        part(13, 7,
            '...dsssrd.',
            '..dsfwffs.',
            '..sWWWwfrd',
            '.swwwfffsc',
            '.fwfsfsfuc',
            '.fsfrfsusc',
            '.rsusrruuc')
    # Bushy tail wraps around to the forepaws.
    part(0, 11,
        'ufwwfssc.........',
        'sffssrrbd........',
        'rfsruubbbuddd....',
        'dussrsrrruuccd...',
        '.dbrrruutbcccd...',
        '...ocdbbbccdd....')
    if tail == 1:
        part(10, 12, '....bc..', 'bbucucd.', 'uubcbkd.', 'ccddd...')
    if tail == 2:
        part(10, 11, '....cd..', '...bucd.', 'bbucbd..', 'uuccd...', 'cdd.....')

REST = (
    '.f.......s.',
    '.ws.....sf.',
    '.wpfwwwfps.',
    '.sfffffssr.',
    'sfsrusuusfs',
    'wfkkusukkfw',
    'rfsswnwssfr',
    '.rswfsfwsr.',
    '...ucrcu...')
TURN = (
    '..w......f.',
    '..ws....sf.',
    '..wnswwspf.',
    '.sfwwwwwfs.',
    '.sfffssfsfd',
    'sfwsrddsruc',
    'rfwsaWksbka',
    'srfwsrfnsfs',
    '.rfwwfwfws.',
    '..rffswfr..',
    '...urfrr...')
SIDE = (
    '...w.....f.',
    '...ws...sf.',
    '..swnuwwsf.',
    '..swwwwwfr.',
    '.sfwwfssru.',
    '.fwffrsudc.',
    'swwffsbakWd',
    'rfwsfbsfwwn',
    '.rffswfwfrd',
    '..sfwwwsud.',
    '...rsfrud..')
# Tilt the chin up towards the high ledge and level it with the landing.
HIGH = (
    '......f....',
    '.w...swfs..',
    '.wsfwwffuc.',
    '.swnwsbukc.',
    'sfwwfsraWwn',
    'sfwwwfusswr',
    'rwwfsfswfsd',
    '.rfffwwfrd.',
    '.ssfwfffs..',
    '..rswfssu..',
    '...rufru...')
MID = (
    '........f..',
    '..w...ssf..',
    '..wsfwwwsr.',
    '..snpwwfsu.',
    '.swwfffudc.',
    '.fwffsbakWd',
    'swwffbsfwwn',
    'rfwsfsfwfrd',
    '.rffswwfud.',
    '..sfwwsru..',
    '...rsfru...')
SQUINT = (
    '.w.......f.',
    '.ws.....sw.',
    '.wnsfffspw.',
    '.fswwwwwsf.',
    'sfsssfssssf',
    'ffrrrfrrrff',
    'wfkkufukkfw',
    'fssfsnsfssf',
    '.swffsfwwr.',
    '..rfsffsr..',
    '....ursu...')

# In the sleepy variant the nose and chin stay put on the front paws.
# Amber highlights move one pixel as the gaze drops towards the street.
EYES = {
    'crack': ('sfsrusursfs', 'wfkausukafw'),
    'high':  ('sfkWssrkWfs', 'wfbarsrbafw'),
    'level': ('sfrcrsrcrfs', 'wfkWasrkWfw'),
    'close': ('sfsrusuusfs', 'wfdkusudkfw'),
}


@lru_cache(maxsize=64)
def picture(pose, lift, ear, tail, eyes):
    """Ink the silhouette before moving the near ear or opening the eyes."""
    buffer = Image.new("RGB", (34, 23))
    coat(buffer, 4, 3, lift, pose not in ('rest', 'low'), tail)
    face, px, py, flip = {
        'rest': (REST, 13, 5, False),
        'low': (REST, 13, 4, False),
        'up': (SQUINT, 13, 2, False),
        'across': (TURN, 12, 0, True),
        'left': (SIDE, 11, -1, True),
        'roof': (HIGH, 11, -1, True),
        'mid': (MID, 11, -1, True),
        'rouse': (TURN, 12, 2, True),
        'wait': (SIDE, 11, 0, True),
        'soft': (SIDE, 11, 0, True),
        'drop': (TURN, 12, 1, True),
        'blink': (SQUINT, 13, 2, False),
    }[pose]
    if pose == 'soft':
        face = face[:6] + ('swwffsukksc',) + face[7:]
    if pose == 'drop':
        face = face[:6] + ('rfwskkuscks',) + face[7:]
    if ear:
        face = ('.........s.', 'wfs.....sf.', '.spfwwwfps.') + face[3:]
    draw(buffer, 4 + px, 3 + py, *face, flip=flip)
    sprite = Image.new("RGBA", (30, 23))
    for j in range(1, 22):
        for i in range(2, 32):
            ink = buffer.getpixel((i, j))
            if not any(ink):
                if j >= 17 or not any(any(buffer.getpixel(pos)) for pos in
                                      ((i, j - 1), (i - 1, j), (i + 1, j), (i, j + 1))):
                    continue
                ink = INKS['e' if i > 17 else 'd']
            sprite.putpixel((i - 2, j), (*ink, 255))
    if pose == 'rest':
        if eyes:
            draw(sprite, 15, 12, *EYES[eyes])
        if ear == 2:
            for j, row in enumerate(('....', '....', 'dedd', 'swws', 'depf')):
                for i, mark in enumerate(row):
                    if mark != '.':
                        sprite.putpixel((13 + i, 6 + j), (*INKS[mark], 255))
                    elif i >= 2:
                        sprite.putpixel((13 + i, 6 + j), (0, 0, 0, 0))
    return sprite


def reaction(ticket):
    # One of twenty equally likely tickets per attempt.
    if not 0 <= ticket < 20:
        raise ValueError(ticket)
    return 'watch' if ticket < 12 else 'peek' if ticket < 17 else 'sleep'


def choose(seed, attempt):
    return reaction(random.Random(f'{seed}:market-cat:{attempt}').randrange(20))


@dataclass
class Cat:
    mood: str
    here: int | None = None
    roof: int | None = None
    wake: int | None = None
    ground: int | None = None
    ear_at: int | None = None
    height: int = 0

    def advance(self, now, feet, landed):
        if feet is None:
            return
        if self.here is None:
            self.here = now
        upper = feet.floor < 160
        self.height = feet.floor - feet.height
        if upper and landed and self.roof is None:
            self.roof = now
        if upper and feet.action == 117 and self.wake is None and self.ear_at is None:
            self.ear_at = now
        # The Prince gets to his feet, starts moving, or skips the recovery
        # entirely. Use actual motion, not the length of the reference take.
        if self.wake is None:
            if (upper and (feet.action == 119 or 1 <= feet.action <= 14)) or not upper:
                self.wake = now
        if not upper and feet.on_floor and self.ground is None:
            self.ground = now

    def state(self, now):
        t = now - self.here if self.here is not None else 0
        lift = 10 <= t % 30 <= (17 if t < 30 else 15)
        arrival = now - self.roof if self.roof is not None else -1
        ear = int(arrival in (2, 3))
        if self.wake is None:
            if self.mood != 'sleep' and self.ear_at == now:
                ear = 1
            return 'rest', lift, ear, 0, None

        age = now - self.wake
        # A player who lingers on the roof needn't keep the cat awake.
        end = self.wake + 30
        if self.ground is not None:
            end = min(end, max(self.ground, self.wake + 6))
        after = now - end
        if self.mood == 'sleep':
            # A single flick at the street impact. No head, eyes or tail.
            impact = now - self.ground if self.ground is not None else -1
            return 'rest', lift, {1: 1, 2: 2, 3: 2, 4: 1}.get(impact, ear), 0, None
        if self.mood == 'peek':
            eyes = None
            if age >= 2 and after < 10:
                if age < 4:
                    eyes = 'crack'
                elif after >= 8:
                    eyes = 'close'
                elif after >= 6:
                    eyes = 'crack'
                else:
                    eyes = 'high' if self.height < 155 else 'level'
            return 'rest', lift, ear, 0, eyes

        pose = 'rest'
        tail = 0
        if age < 5:
            pose = ('low', 'up', 'rouse', 'across', 'mid')[age]
        elif after < 2:
            pose = 'roof' if self.height < 130 else 'mid' if self.height < 183 else 'left'
        elif after < 10:
            pose = 'wait'
        elif after < 13:
            pose = 'soft'
        elif after < 15:
            pose = 'drop'
        elif after < 17:
            pose = 'blink'
        elif after < 19:
            pose = 'low'
        if after == 22:
            ear = 1
        if 16 <= after <= 21:
            tail = 2 if after in (18, 19) else 1
        if age < 10:
            lift = 4 <= age <= 8
        elif after < 20:
            lift = False
        return pose, lift, ear, tail, None

    def draw(self, frame, tick):
        sprite = picture(*self.state(tick))
        frame = frame.copy()
        frame.paste(sprite, ORIGIN, sprite)
        return frame
