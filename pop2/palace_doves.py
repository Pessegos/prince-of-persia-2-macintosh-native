"""The palace flock at the opening crash, on the level-one clock."""

import math
import random
from dataclasses import dataclass


EDGE_SPOTS = (429, 436, 443, 450, 457, 464)
POSES = dict(
    stand=(
        '.......SS..',
        '......SKSB.',
        '......GSW..',
        '...SSSSSW..',
        '.SGGGUSSW..',
        'UDDMUUGG...',
        '.....P.P...'),
    listen=(
        '.......SS..',
        '......SKSB.',
        '......GSW..',
        '.....UGSW..',
        '..GSSSSSW..',
        'SUGGUGSW...',
        '.DDUMUU....',
        '.....P.P...'),
    lean=(
        '........SS.',
        '....SSGSKSB',
        '..GSSGGSW..',
        'SUGGUGSW...',
        '.DDMMUU....',
        '.....P.P...'),
    open=(
        '..SS.......',
        '..GSW..U...',
        '...GSWUGSS.',
        '....SSGSKSB',
        '...UGSSSW..',
        '..GSSUGW...',
        '.SDDMUU....',
        '.....P.P...'),
    spring=(
        '.S.........',
        '.GSS..U....',
        '..USW.G....',
        '...USWUGSS.',
        '....SSGSKSB',
        '...UGSSSW..',
        '..GSSUGSW..',
        '.SDDMUU....',
        '.....P.P...'),
    lift=(
        '.S.........',
        '.GSS.......',
        '..GSW.U....',
        '...SSUGS...',
        '...UGWUGSS.',
        '....SWSSESB',
        '..GSSSGSW..',
        '.SDDUGU....',
        '...P.......',
        '...........',
        '...........'),
    high=(
        '.S.........',
        '.GSS.......',
        '..GSW.U....',
        '...WSUGS...',
        '...UGWUGSS.',
        '....SWSSESB',
        '..GSSUGSW..',
        'SGUDDUGG...',
        '.U.........',
        '...........',
        '...........'),
    down=(
        '...........',
        '...........',
        '...........',
        '...........',
        '........SS.',
        '....GWSSESB',
        '..GSWWGSW..',
        'SGUDSSUG...',
        '.D..GSW....',
        '.....GS....',
        '......S....'),
    sweep=(
        '...........',
        '...........',
        '...........',
        '...........',
        '........SS.',
        '....GWSSESB',
        '..GSWWWGW..',
        'SGUGWSUG...',
        '.D.GSS.....',
        '...GS......',
        '...S.......'),
    draw=(
        '...........',
        '...........',
        '...........',
        '...SS......',
        '.SGWWG..SS.',
        '.UDUGWSSESB',
        '..GSSUGSW..',
        'SGUDDUGG...',
        '.U.........',
        '...........',
        '...........'),
    tip=(
        '...S.......',
        '...SS......',
        '...GW.U....',
        '...GWSGS...',
        '....WWUGSS.',
        '....SWSSESB',
        '..GSSUGSW..',
        'SGUDDUGG...',
        '.U.........',
        '...........',
        '...........'))

# Reaction delays from the window outwards (the first airborne cel is
# one tick later), launch angle adjustment, levelling rate, speed and
# likelihood of a full recovery beat. Each pattern also fits five doves
# when the first or the last perch is empty.
TAKEOFFS = (
    ((3, 2, 2, 3, 4, 4),  3, .144, 12.9, .40),  # inside pair
    ((4, 4, 3, 3, 2, 2), -4, .184, 13.2, .55),  # far end first
    ((4, 3, 2, 2, 3, 4),  5, .137, 12.5, .62),  # centre opens
    ((3, 2, 4, 3, 2, 4), -2, .171, 13.1, .32),  # two staggered pairs
    ((3, 2, 3, 2, 5, 3),  1, .153, 12.7, .54),  # one hangs back
    ((4, 3, 2, 3, 4, 3), -5, .196, 13.3, .66),  # low dash behind a leader
    ((3, 4, 3, 4, 2, 3),  4, .132, 12.7, .43),  # the outer bird turns up
    ((2, 3, 4, 3, 2, 3), -3, .159, 12.4, .37),  # two ends rise
    ((3, 3, 3, 2, 3, 3),  0, .165, 13.4, .31),  # a tight burst
    ((5, 3, 2, 4, 2, 3),  2, .181, 12.6, .61),  # the last bird by the corner
)


def takeoff_index(seed, attempt):
    # Shuffle each set independently and keep the boundary clear of repeats.
    size = len(TAKEOFFS)
    cycle, slot = divmod(attempt, size)

    def shuffled(n):
        order = list(range(size))
        random.Random(f'{seed}:flock:{n}').shuffle(order)
        return order

    order = shuffled(cycle)
    if cycle:
        recent = shuffled(cycle - 1)[-3:]
        for i in range(3):
            if order[i] in recent:
                j = next(k for k in range(3, size - 3) if order[k] not in recent)
                order[i], order[j] = order[j], order[i]
    return order[slot]


def strokes(rng, early, recovery, length=22):
    # A full recovery spans one extra cel. Offset the onset of the
    # downstroke, keeping a stable head and breast as the wing turns.
    poses = [] if early else ['lift']
    power = rng.choice(('down', 'sweep'))
    while len(poses) < length:
        poses.append(power)
        if rng.random() < (recovery if len(poses) < 5 else min(.89, recovery + .26)):
            poses.append('draw')
        poses.append(rng.choice(('tip', 'high')))
        power = 'sweep' if power == 'down' else 'down'
    return poses


LIFT = {'lift': 0, 'down': .8, 'sweep': .75, 'draw': -.12, 'tip': -.65, 'high': -.65}


@dataclass
class Flight:
    early: bool
    strokes: list
    launch: float
    cruise: float
    ease: float
    kick: float
    age: int = 0

    def gather(self, bird):
        if bird.fright >= 2:
            bird.pose = 'listen'
        else:
            bird.facing = 1
            bird.pose = 'lean' if bird.fright else ('spring' if self.early else 'open')

    def advance(self, bird):
        bird.pose = self.strokes[self.age % len(self.strokes)]
        bird.heading = self.cruise + (self.launch - self.cruise) * math.exp(-self.ease * self.age)
        speed = bird.speed - (bird.speed - self.kick) * math.exp(-.4 * self.age)
        bird.vx = math.cos(bird.heading) * speed
        bird.vy = -math.sin(bird.heading) * speed - LIFT[bird.pose]
        bird.x += bird.vx
        bird.y += bird.vy
        self.age += 1


def launch_flock(birds, origin, window_x, seed, attempt):
    """The perches nearest the glass climb first, the outer ones can fly lower."""
    rng = random.Random(f'{seed}:doves:{attempt}')
    take = takeoff_index(seed, attempt)
    delay, rise, pace, speed, recovery = TAKEOFFS[take]
    climb = rise + rng.uniform(-1.25, 1.25)
    level = pace * rng.uniform(.95, 1.05)
    speed += rng.uniform(-.24, .24)
    for bird in sorted(birds, key=lambda b: b.x):
        perch = EDGE_SPOTS.index(round(bird.x - origin))
        bird.away, bird.refuge, bird.threat = True, None, window_x
        bird.fright = delay[perch]
        early = rng.random() < .46
        beat = strokes(rng, early, recovery)
        outside = EDGE_SPOTS[perch] - EDGE_SPOTS[0]
        upper = outside < 21 or (outside == 21 and bird.fright <= 3)
        arc = climb + rng.uniform(-3.2, 3.2)
        if upper:
            edge = max(0, (outside - 10) / 11)
            launch = math.radians(68 + edge * 7 + arc * (1 - .8 * edge))
            cruise = math.radians(19 + edge * 3 + arc * .7)
            ease = min(.19 - .055 * edge, level * rng.uniform(.88, 1.08))
        else:
            tilt = (39, 50 - max(0, bird.fright - 3) * 2, 56)[perch - 3]
            launch = math.radians(tilt + arc * .38)
            cruise = math.radians(16 + arc * .5)
            ease = level * rng.uniform(1, 1.25)
        kick = rng.uniform(5.6, 7.25) + .25 * (3 - bird.fright)
        if bird.fright == 5 and not upper:
            kick += 1
        bird.speed = speed + rng.uniform(-.6, .6)
        bird.heading = launch
        bird.flight = Flight(early, beat, launch, cruise, ease, kick)
    return take


def separate(birds):
    """Ease converging silhouettes apart without moving the flock's centre."""
    for index, bird in enumerate(birds):
        for other in birds[index + 1:]:
            dx, dy = other.x - bird.x, other.y - bird.y
            distance = math.hypot(dx, dy)
            if 0 < distance < 9:
                step = min(1, (9 - distance) * .5) / distance
                bird.x -= dx * step
                bird.y -= dy * step
                other.x += dx * step
                other.y += dy * step
