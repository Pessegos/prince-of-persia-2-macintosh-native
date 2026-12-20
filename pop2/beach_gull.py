"""Hand-pixelled poses for the gull on the wreckage, facing right.

Coordinates are relative to the wood under the feet. The small and medium
drawings have their own silhouettes so a leg or the eye never disappears
in a resize. Each layer uses the beach colours in PERCH_INKS.
"""


def patch(x, y, *rows):
    return {(x + i, y + j): ink for j, row in enumerate(rows)
            for i, ink in enumerate(row) if ink != '.'}


def big():
    # Keep the standing pose. The head can look down the timber or
    # turn back over the wing while the feet stay on the same board.
    feet = patch(-1, -2, '.L.L.', '.L.L.', 'LL.LL')
    back = patch(-9, -10,
                 '.......GGGGGWWWW',
                 '.....GGGGGGGGWWWW',
                 '....GGGGGGGGGGWWWW',
                 '...KGGGGGGGGGgWWWW',
                 '..KKKgGGGGGGgWWWWw',
                 '.KKWKKggggggWWWWw',
                 'KKK...wwWWWWWWww',
                 '.......wwwwwww')
    head = patch(1, -16, '.WWW', 'WWWWW', 'WWWWkW', 'WWWWWWYYY', '.WWWW.Ry', '.wWWW')
    neck = patch(2, -11, 'wWWW', 'wWWWW')
    stand = back | head | feet
    low = patch(2, -15, '.WWW', 'WWWWW', 'WWWWkW', 'wWWWWWYY', '.WWWWW.Ry')
    glance = patch(3, -14, '.WWW', 'WWWWW', 'WWWWkW', 'wWWWWWY', 'wWWWW.RY', '.wWW...y')
    tucked = patch(-1, -15, '..WWWW', '.WWWWWW', 'WkWWWWW', 'WWWWWWw', 'YY.WWW', 'R..WWW')
    comb = patch(-2, -13, '..WWWW', '.WWWWWW', 'WkWWWWW', 'YWWWWWw', 'RY..WW', '.y')
    across = patch(-6, -14,
                   '......WWW',
                   '.....WWWWW',
                   '.....WWWkW',
                   '.....WWWWYYY',
                   '....wWWWW.Ry',
                   '...GwWWWWW',
                   '..GGGWWWWWW',
                   '.GGGGWWWWWW',
                   'KGGGWWWWWWw',
                   'KKggWWWWWw',
                   'K..wwWWWww',
                   '....wwwww')
    poses = {
        'stand': stand,
        'lower': back | neck | low | feet,
        'look': back | glance | feet,
        'peek': back | neck | patch(0, -16, '..WWW', '.WWWWW', '.kWWWk', '.WWYWW', '..WyW', '..WWW') | feet,
        'back': back | neck | tucked | feet,
        'preen': back | neck | comb | feet,
        'turn': across | feet,
        'front': patch(-4, -15,
                       '...WWW', '..WWWWW', '..kWWWk', '..WWYWW', '...WyW', '...WWW',
                       '.GWWWWWG', 'GGWWWWWGG', 'GGWWWWWGG', 'GgWWWWWgG',
                       'KgWWWWWgK', '.gwwwwwg', '..wwwww', '..L...L', '..L...L', '.LL...LL'),
    }
    # Flight body with a low neck, tapered tail and a shadow under the keel.
    body = patch(-10, -11,
                 '...............WWW',
                 '..............WWWWW',
                 '..........GG..WWWWkW',
                 'W......GGGwwWWWWWWWWYYY',
                 'WWWGGGGGGGWWWWWWWWW.Ry',
                 '.WWWWWWWWWWWWWWWWWw',
                 '....wwWWWWWWWWWWWw',
                 '.......wwwwwwwwww',
                 '.........wwwwww')
    # The far wing is shaded. The near wing bends at the wrist, with
    # black primaries and a narrow white trailing edge.
    high = patch(-9, -22,
                 'KK', '.KKKG', '..KGGGG', '...WGGGGG', '.....WGGGGG', '......WGGGGG',
                 '.......WGGGGG', '.......WGGGGG', '.......WGGGGg', '.......WGGGGg',
                 '.......WGGGg', '......WWGGGg', '......WGGGg', '.......wgg', '........w')
    raised = patch(-11, -17,
                   'KKKK', '..KKKGGG', '....WGGGGGGG', '......WWGGGGGG', '........WGGGGGG',
                   '.........WGGGGg', '.........WGGGg', '........WGGGg', '.........wgg')
    flat = patch(-13, -12,
                 '......GGGGGGG', '..KKKGGGGGGGGGG', 'KKK..WWWGGGGGGGG',
                 '.........WWGGGGg', '............wgg')
    sail = patch(-13, -11,
                 '.........GGGG', '.....GGGGGGGGGG', '..KKGGGGGGGGGGGg', 'KKK...WWWWwwggg')
    push = patch(-12, -9,
                 '...........Gggg', '........GGGGGGg', '.....GGGGGGGGg', '...KGGGGGGGGg',
                 '.KKKGWWWWww', 'KK')
    down = patch(-9, -8,
                 '........GGGg', '.......WGGGg', '.......WGGGG', '......WGGGGg',
                 '......WGGGG', '.....WGGGGg', '....WGGGGg', '...WGGGGg', '..WGGGG',
                 '.KKKG', 'KKK', 'K')
    draw = patch(-10, -8,
                 '........GGGGG', '......GGGGGGG', '....WGGGGGGG', '..WGGGGGGG',
                 '.WGGGGGGG', 'KKKGgg', 'KKK', 'K')
    far_high = patch(0, -20, '.....KK', '....KK', '....gg', '...ggg', '..gggg',
                     '.ggggg', '.gggg', '.gggg', '.ggg', 'gggg', 'ggg', 'gg')
    far_raised = patch(1, -16, '.......KKK', '.....ggggK', '...ggggg', '..gggg',
                       '.gggg', 'gggg', 'ggg', 'gg')
    far_level = patch(1, -13, '....ggggKK', '..ggggg..KK', '.gggg', 'gggg')
    far_low = patch(1, -7, 'gggg', '..gggg', '...ggggg', '.....gggg', '.......ggg',
                    '.........KK', '..........K')
    far_down = patch(1, -6, 'gggg', 'ggggg', '.gggg', '..gggg', '...ggg', '....ggg',
                     '.....gg', '......KK', '.......K')
    poses.update(up=far_high | body | high,
                 reach=far_raised | body | raised,
                 level=far_level | body | flat,
                 glide=far_level | body | sail,
                 push=far_low | body | push,
                 down=far_down | body | down,
                 draw=far_low | body | draw)
    # Pitch up, spread the tail, extend the feet, take the weight, fold.
    breast = patch(-9, -12,
                   '..............WWW',
                   '............WWWWW',
                   '...........WWWWkW',
                   '..........GWWWWWWYYY',
                   '........GGGWWWWW.Ry',
                   '......GGGWWWWWWWW',
                   '...WWWWWWWWWWWWWw',
                   'WWWWWWWWWWWWWWWw',
                   'KWWwwwwWWWWWWww',
                   '..K....wwwwww')
    brake = patch(-11, -20,
                  'KK', '.KKK', '..KKGG', '...GGGGG', '....WGGGG', '.....WGGGG',
                  '......WGGGG', '......WGGGGG', '.......WGGGGG', '.......WGGGGG',
                  '........WGGGG', '........WGGGG', '.........WGGG', '..........gg')
    spread = patch(-10, -17,
                   'KKK', 'KKKKGG', '..KKGGGG', '....WGGGGG', '.....WGGGGG',
                   '.....WGGGGGG', '......WGGGGG', '......WGGGGG', '.......WGGGG',
                   '.......WGGG', '.........g')
    half = patch(-1, -15, '....KK', '...ggg', '..ggg', '.ggg', 'ggg', 'ggg', 'gg')
    toes = patch(0, -2, 'L..L', '.L..L', '.LL.LL')
    # Draw the whole silhouette as the far wing slips behind the neck.
    # Layering a raised wing over the standing back would show two sets
    # of black tips on the near side. Keep the toes planted throughout.
    contact = patch(-10, -16,
                    '................KK',
                    'KKKK..........gggg',
                    '.KKKGGGG.....gggg',
                    '...WGGGGGGG.gggWWW',
                    '.....WGGGGGGggWWWWW',
                    '......WGGGGGGWWWWkW',
                    '......WGGGGGgWWWWWYYY',
                    '.......WGGGGGWWWW.Ry',
                    '.......WGGGGgWWWWW',
                    '......WWwgggWWWWWW',
                    '...WWWWWWWWWWWWWWw',
                    '.WWWWWWWWWWWWWWWw',
                    '.KwWWwwwWWWWWWWw',
                    '........wwwwwww')
    sweep = patch(-11, -14,
                  '..............WWW',
                  '...........ggWWWWW',
                  'KKKKGG...ggggWWWWkW',
                  '.KKGGGGGGGGGgwWWWWWYY',
                  '...WWGGGGGGGGGWWWW.Ry',
                  '......WGGGGGGGgWWW',
                  '.......WGGGGGGgWWWW',
                  '.......WWgggggWWWWW',
                  '.....WWWWWWWWWWWWWw',
                  '..WWWWWWWWWWWWWWWw',
                  '..KwWWwwwWWWWWWww',
                  '.........wwwwwww')
    fold = patch(-10, -10,
                 '.....GGGGGGGwWWWW',
                 'KKKGGGGGGGGGGGWWWW',
                 'KKKGGGGGGGGGGGGWWWW',
                 '..WWGGGGGGGGGGgWWWW',
                 '....WWggGGGGGgWWWWw',
                 '.WWWWwwwwggggWWWWw',
                 '.KwW...wwWWWWWWww',
                 '........wwwwwww')
    tuck = patch(-9, -10,
                 '......GGGGGwWWWW',
                 '....GGGGGGGGGWWWW',
                 '...GGGGGGGGGGGWWWW',
                 '.KKGGGGGGGGGGgWWWW',
                 'KKKKggGGGGGGgWWWWw',
                 'KWWwKKggggggWWWWw',
                 'KwW...wwWWWWWWww',
                 '.......wwwwwww')
    poses.update(
        flare=far_high | breast | brake,
        land=far_raised | breast | spread | toes,
        settle=half | back | neck | glance | spread | feet,
        contact=contact | feet,
        sweep=sweep | feet,
        fold=fold | neck | low | feet,
        tuck=tuck | neck | low | feet,
        spring=far_high | breast | high | feet,
    )
    return poses


def medium():
    feet = patch(1, 0, 'L.L')
    back = patch(-5, -5, '.....wWWW', '..GGGGGWWW', '.GGGGGGGWWw', 'KKGGGGGGWw', '.KKgGGwww')
    stand = back | patch(1, -9, '.WW', 'WWWW', 'WWkYY', '.WW') | feet
    low = back | patch(1, -8, '..WW', '.WWWW', '.WWkYY', '.WWW') | feet
    glance = back | patch(2, -7, '.WW', 'WWWW', 'WWkY', 'WW..Y') | feet
    body = patch(-6, -7, '..........WW', '.........WWWW', '......GGGWWkYY',
                 'W...GGGGWWWW', 'WWWWWWWWWWWw', '.wwwWWWWWWw', '....wwwwww')
    high = patch(-5, -14, 'KK', 'KKG', '.WGG', '..WGG', '..WGGG', '...WGGG',
                 '...WGGG', '....WGGG', '.....GG', '.....g')
    raised = patch(-7, -11, 'KK', '.KGGG', '...GGGG', '....WGGGG', '.....WGGG',
                   '......WGG', '.......g')
    flat = patch(-8, -8, 'KKKGGG', '..WGGGGGG', '.....WWGGG', '........gg')
    down = patch(-6, -5, '.....GGGG', '....WGGG', '...WGGG', '..WGGG',
                 '..WGG', '.KGG', 'KK', 'K')
    push = patch(-7, -5, '......GGGG', '....GGGGG', '..KGGGG', 'KKK')
    far = patch(1, -12, '....KK', '...gg', '..gg', '.ggg', 'ggg', 'gg', 'gg', 'g')
    far_level = patch(1, -9, '....ggKK', '..ggg', 'ggg', 'gg')
    far_low = patch(1, -3, 'ggg', '..gg', '...g', '....KK')
    brake = patch(-5, -8, '........WW', '.......WWWW', '......GWWkYY',
                  '....GGGWWWW', '...GGWWWWW', 'WWWWWWWWWw', 'Kwwwwwww', '......L.LL')
    contact = patch(-7, -10, '..........KK', 'KK.......gg', '.KGGG...ggWW',
                    '...GGGGGgWWWW', '....WGGGGWWkYY', '.....WGGGWWWW',
                    '....WWggWWWW', '..WWWWWWWWWw', '..KwwWWWWWw', '......wwww')
    sweep = patch(-7, -7, 'KKGG....ggWW', '..GGGGGGgWWWW', '....WGGGGWWkYY',
                  '.....WGGGWWW', '..WWWWwwWWWw', '..KwwWWWWWw', '......wwww')
    fold = patch(-6, -8, '.........WW', '........WWWW', 'KKGGG...WWkYY', '.WGGGGGGWWW',
                 '...WGGGGGWW', '..WWgGGGGWWw', '.KwwWWWWWWw', '....wwwww')
    tuck = patch(-5, -8, '........WW', '.......WWWW', '.......WWkYY', '....GGwWWW',
                 '..GGGGGWWW', 'KKGGGGGGWWw', 'KwGGGGGGWw', '.KwgGGwww')
    return dict(stand=stand, lower=low, look=glance,
                peek=back | patch(0, -9, '.WWW', '.kWk', '.WYW', '..WW') | feet,
                back=back | patch(-1, -8, '.WW', 'WWWW', 'YkWW', '..WW') | feet,
                preen=back | patch(-1, -7, '.WW', 'WWWW', 'YkWW', '.Y') | feet,
                front=patch(-3, -9, '..WWW', '..kWk', '..WYW', '..WWW', '.GWWWG', 'GGWWWGG',
                            'GgWWWgG', 'KgWWWgK', '..www', '.L...L'),
                turn=patch(-3, -8, '...WW', '..WWWW', '..WWkY', '..wWW', '.GWWWW',
                           'GGWWWW', 'KgWWWw', '..www') | feet,
                up=far | body | high, reach=far_level | body | raised, level=far_level | body | flat,
                glide=far_level | body | patch(-8, -7, '...GGGGG', '.KKGGGGGG', 'K.....wwgg'),
                push=far_low | body | push, down=far_low | body | down,
                draw=far_low | body | patch(-6, -5, '.....GGG', '...GGGGG', '..GGGG', 'KKG', 'K'),
                flare=far | brake | high, land=far | brake | raised,
                settle=glance | flat, spring=far | brake | high,
                contact=contact | feet, sweep=sweep | feet, fold=fold | feet, tuck=tuck | feet)


def small():
    feet = patch(0, 0, 'L.L')
    back = patch(-4, -4, '....wWW', '.GGGWWW', 'KGGGGWw', '.KGGww')
    stand = back | patch(0, -6, '.WW', 'WWkY') | feet
    low = back | patch(1, -5, 'WW', 'WkY') | feet
    glance = back | patch(1, -5, 'WW', 'WkW', '..Y') | feet
    look_back = back | patch(-1, -5, '.WW', 'YkW') | feet
    body = patch(-4, -5, '......WW', '....GGWkY', 'WWGGGWWW', '.WWWWWWw', '...www')
    high = patch(-3, -10, 'KK', '.KG', '.WGG', '..WGG', '...GG', '...GG', '...g')
    raised = patch(-4, -8, 'KK', '.KGG', '..WGGG', '...WGG', '....g')
    flat = patch(-5, -6, 'KKGG', '..WGGG', '....wG')
    low_wing = patch(-4, -4, '....GG', '...GGG', '..WGG', '.WGG', '.KG', 'K')
    push = patch(-4, -4, '....GG', '..GGGG', 'KKG')
    far = patch(0, -9, '...K', '..g', '.gg', 'gg', 'g')
    far_level = patch(0, -7, '..ggK', 'ggg', 'g')
    far_low = patch(1, -2, 'gg', '..g', '...K')
    contact = patch(-5, -7, '.KK....K', '..KGG.g', '...WGGgWW', '....WGGWkY',
                    '.WWWWGWWW', '..WWWWWWw', '....www')
    sweep = patch(-5, -6, 'KKG', '..GGGGWW', '...WGGWkY', '..WWGGWW',
                  '.KWWWWWw', '....www')
    fold = patch(-5, -5, '......WW', 'KKGGGwWkY', '..WGGGWW', '.KWWWWWw', '...wwww')
    tuck = patch(-4, -6, '.....WW', '....WWkY', '...GwWW', 'KKGGWWW', '.KGGGWw', '.wGGww')
    return dict(stand=stand, lower=low, look=glance, peek=low, back=look_back, preen=look_back,
                front=patch(-2, -6, '.WWW', '.kWk', '.WYW', 'GWWWG', 'GWWWG', '.www', '.L.L'),
                turn=patch(-2, -5, '..WW', '.WWkY', '.GWW', 'GWWW', 'Kww') | feet,
                up=far | body | high, reach=far_level | body | raised, level=far_level | body | flat,
                glide=far_level | body | patch(-5, -5, '..GGGG', 'KK..wGG'),
                push=far_low | body | push, down=far_low | body | low_wing, draw=far_low | body | push,
                flare=far | body | high, land=far | body | raised | feet,
                settle=low | flat, spring=far | body | high | feet,
                contact=contact | feet, sweep=sweep | feet, fold=fold | feet, tuck=tuck | feet)


def drawings(poses):
    stand = poses['stand']
    belly = max(y for (x, y), ink in stand.items() if ink != 'L')
    poses['rest'] = {(x, y - belly): ink for (x, y), ink in stand.items() if ink != 'L'}
    poses['sit'] = {(x, y + 1): ink for (x, y), ink in stand.items() if y < 0}
    return {name: tuple((x, y, ink) for (x, y), ink in pixels.items()) for name, pixels in poses.items()}


PERCH_GULLS = {'big': drawings(big()), 'medium': drawings(medium()), 'small': drawings(small())}
PERCH_SIZES = {size: 1 - min(y for x, y, _ in gull['stand']) for size, gull in PERCH_GULLS.items()}


# At twelve ticks a second a full stroke takes just over half a second.
# The primaries trail on the way back up. Drift only one pixel per stroke.
BEAT = ('up', 'reach', 'push', 'down', 'draw', 'level', 'reach')
HEAVE = (1, 1, 0, -1, -1, 0, 0)
BRAKE = ('reach', 'up', 'flare', 'flare', 'land', 'land')
TOUCH = ('contact', 'sweep', 'fold', 'tuck')
LOOK = ('lower', 'lower', 'look', 'look', 'look', 'lower')
PREEN = ('peek', 'back', 'back', 'preen', 'preen', 'back', 'preen', 'preen', 'back', 'back', 'peek')
PIVOT = ('turn', 'front', 'turn')


def approach(age, duration):
    """Two strokes, sail, then open the wings and brake over the timber."""
    left = duration - age
    if 0 < left <= len(BRAKE):
        return BRAKE[-left], 0
    if left <= len(BRAKE) + len(BEAT):
        phase = len(BEAT) + len(BRAKE) - left
    elif age < len(BEAT) * 2:
        phase = age % len(BEAT)
    else:
        # Fit only whole extra strokes between the long glides.
        cruise = (age - 2 * len(BEAT)) % (27 + len(BEAT))
        phase = cruise - 27
        if phase < 0 or left + phase < len(BRAKE) + 2 * len(BEAT):
            return ('glide' if 4 <= cruise < 24 else 'level'), 0
    return BEAT[phase], HEAVE[phase]


def departure(age):
    """Drive up off the boards, then alternate short bursts and longer glides."""
    if age < len(BEAT) * 3:
        return BEAT[age % len(BEAT)]
    cruise = (age - len(BEAT) * 3) % (26 + 2 * len(BEAT))
    if cruise < 26:
        return 'glide' if 3 <= cruise < 23 else 'level'
    return BEAT[(cruise - 26) % len(BEAT)]


def idle(age, offset):
    """Small glances and an occasional preen, independent of the visit RNG."""
    phase = (age - 16 - offset % 14) % 156
    for start, poses in ((0, LOOK), (48, PREEN), (117, LOOK)):
        if start <= phase < start + len(poses):
            return poses[phase - start]
    return 'stand'
