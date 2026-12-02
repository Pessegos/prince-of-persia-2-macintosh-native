"""Replay the route from Shadow reunion through the middle of native level 13."""

import argparse
import json
from pathlib import Path

from tools.probe_crossing_frame import Snapshot
from tools.probe_level11_shadow_route import play, settle
from tools.probe_temple_player_shadow import expect
from tools.probe_temple_shadow_continuous import InputReplay, level13_blade_approach, transform


def reunion(replay):
    level13_blade_approach(replay)
    transform(replay)
    expect(replay.mark(), room=20, row=1, x=423, actor=1, life=4)
    for keys, frames in (('l', 20), ('lu', 3), ('l', 14)):
        replay.advance(keys, frames)
    crossed = replay.mark()
    expect(crossed, frame=398, room=9, row=1, x=427, actor=1, life=4)
    for keys, frames in (('r', 53), ('', 15), ('d', 35)):
        replay.advance(keys, frames)
    rejoined = replay.mark()
    expect(rejoined, frame=501, room=20, row=1, x=446, actor=0, life=4, body=None)
    return dict(crossed=crossed, rejoined=rejoined)


def middle_route(replay):
    replay.advance('ld', 100)
    crawled = settle(replay)
    expect(crawled, frame=609, room=20, row=1, x=145, actor=0, life=4, sequence=124)
    play(replay, 'hopcatchL', 'stepL')
    split = Snapshot(replay.sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    replay.advance('l', 13)
    replay.advance(count=20)
    missed = replay.mark()
    expect(missed, room=16, row=1, life=0, method=3)
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views

    replay.advance('lds', 12)
    hanging = replay.mark()
    expect(hanging, frame=685, room=9, row=2, x=325, pose=91, life=4, body=None, opponents=1)
    replay.advance('d', 15)
    landed = settle(replay)
    expect(landed, frame=728, room=16, row=1, x=338, life=3)
    room1 = play(replay, 'hopcatchR')
    expect(room1, frame=781, room=1, row=0, x=467, life=2)

    climb7 = play(replay, 'runL5', 'descendhangL', 'jump', 'crawlL', 'runL20',
                  'leapL5', 'climb', 'climb')
    expect(climb7, frame=1327, room=7, row=0, x=147, life=1)
    climb10 = play(replay, 'hopL', 'hopcatchL', 'leapcatchR5', 'climb', 'hopcatchR',
                   'climb', 'climb')
    expect(climb10, frame=1667, room=10, row=1, x=202, life=1)
    reach11 = play(replay, 'hopcatchL', 'tapL')
    expect(reach11, frame=1733, room=11, row=1, x=489, life=1)
    play(replay, 'leapL5', 'hopcatchL')
    split = Snapshot(replay.sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    below_shelf = play(replay, 'leapcatchL8')
    expect(below_shelf, frame=1877, room=19, row=2, x=161, life=1)
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views
    reach19 = play(replay, 'stepL')
    expect(reach19, frame=1832, room=19, row=0, x=482, life=1)
    return dict(crawled=crawled, missed=missed, hanging=hanging, landed=landed, room1=room1,
                climb7=climb7, climb10=climb10, reach11=reach11, reach19=reach19,
                below_shelf=below_shelf)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    replay = InputReplay.from_level(program, banks, 13, 12, 12)
    return dict(reunion=reunion(replay), onward=middle_route(replay), views=replay.views)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
