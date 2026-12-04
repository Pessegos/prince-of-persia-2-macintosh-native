"""Capture the Flame campaign in the Windows port without claiming desktop focus."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from pop2.coordinates import native_x, scene_x
from pop2.enemy_profiles import QuickDrawRandom
from pop2.hall_of_fame import load_hall
from pop2.intro import IntroAssets, IntroPlayer
from tests.test_final_whole_route import RIGHT_PALACE_ROUTE, ROOF_ROUTE, WholeRouteTests
from tools import audit_temple_routes as audit
from tools.audit_temple_routes import Harness
from tools.replay_final_palace_visual import KEYS, keys, replay_scene
from tools.replay_flame_altar import actor


RETURN_HOLDS = (
    (2, 14), (6, 3), (2, 14), (0, 12), (2, 23), (22, 3),
    (18, 12), (20, 18), (0, 11), (2, 87), (22, 3), (18, 14),
    (16, 4), (20, 24), (0, 4), (0, 240),
)


def temple_input():
    return [mask for mask, count in RETURN_HOLDS for _ in range(count)]


def temple_return(harness, capture):
    # Give the Windows exit music and asynchronous NIS 3 time to finish.
    tape = temple_input() + [0] * 420
    scene = harness.scene
    scene.present_viewport = lambda: None
    scene.jump_to_room(3, row=1, x=scene_x(612), facing=0, redraw=False)
    scene.combat.player.life, scene.combat.player.max_life = 4, 4
    scene.sequence_state.sequence_mode = 13
    scene.sequence_state.selected_sequence_id = 47
    scene.combat._load_room(1)
    scene.combat.room_encounters[1][0].clear()
    scene.game.caverns.plates.foreground[(31, 12)] = 79
    scene.with_intro = True
    scene.combat.rng = QuickDrawRandom(1)
    scene.combat.world_frame = 0
    trace = []
    mask = 0

    def record():
        frame = len(trace) - 1
        caverns = scene.game.caverns
        shadow = caverns.shadow
        kid = actor(scene.sequence_state, scene.terrain_motion.row)
        kid.update(life=scene.combat.player.life, capacity=scene.combat.player.max_life)
        trace.append(dict(frame=frame, room=scene.room_id+1, mask=mask, prince=kid,
                          altar=caverns.altar, flame=caverns.flame, display=scene.combat.world_frame,
                          rng=getattr(scene.combat.rng, 'seed', None), prompt=scene.death.prompt_visible,
                          nis=getattr(scene.intro, 'program_kind', None), level=scene.game.level.number,
                          shadow=None if shadow is None else actor(shadow.state, shadow.motion.row),
                          opponents=[{**actor(guard.state, guard.row), 'life': guard.life}
                                     for guard in scene.combat.visible_guards()]))
        scene.screenshot_viewport.save(capture / f'w{frame:04}.png')

    update = scene.advance_animation

    def advance():
        update()
        record()

    scene.advance_animation = advance
    scene.render()
    record()
    for target in tape:
        previous, current = keys(mask), keys(target)
        mask = target
        before = len(trace)
        harness.clock.now += 0.101
        for key in previous:
            if key not in current:
                audit.press(harness, key, False)
        for key in current:
            if key not in previous:
                audit.press(harness, key, True)
        for deferred in harness.pending:
            deferred()
        harness.pending.clear()
        if len(trace) == before:
            advance()
        if len(trace) != before + 1:
            raise RuntimeError(f'{before-1}: an extra input update')
        if scene.game.level.number == 14:
            break
    (capture / 'trace.json').write_text(json.dumps(trace, indent=2))
    print(len(trace), 'Windows frames')


def roof(h, output, crystal_seed=None, crystal_approach='tapR'):
    scene = h.scene
    scenario = WholeRouteTests()
    h.number = 14
    scene.present_viewport = lambda: None
    scene.combat.player.life = scene.combat.player.max_life = 12
    scene.combat.rng = QuickDrawRandom(1300601360)
    scene.combat.world_frame = 176
    scene.sequence_state.sequence_mode = 0
    update = scene.advance_animation
    send_key = audit.press
    held = set()
    rows = []
    game_frames = []

    def input_edge(_harness, key, down):
        if down:
            held.add(key)
        else:
            held.discard(key)
        send_key(_harness, key, down)

    def observe(mask=None):
        index = len(rows)
        intro = getattr(scene.intro, 'program_kind', None)
        sample = dict(index=index, phase=intro, held=mask, room=scene.room_id + 1,
                      kid=actor(scene.sequence_state, scene.terrain_motion.row), world=scene.combat.world_frame,
                      seed=scene.combat.rng.seed, hp=scene.combat.player.life, max_hp=scene.combat.player.max_life,
                      opponents=[{**actor(guard.state, guard.row), 'life': guard.life,
                                  'cell': guard.guard_record.cell, 'room': guard.room + 1}
                                 for room in range(5, 8)
                                 for guard in scene.combat.room_encounters.get(room, ((), ()))[0]],
                      scenery={cell: word for (room, cell), word in scene.game.caverns.final_scenery.items()
                               if room == scene.room_id})
        if intro is not None:
            sample.update(cutscene_step=scene.intro.position, time=scene.intro.time)
        if mask is not None:
            game_frames.append(index)
        rows.append(sample)
        scene.screenshot_viewport.save(output / f'w{index:04}.png')

    def advance():
        nonlocal crystal_seed
        state = scene.sequence_state
        if crystal_seed is not None and (scene.room_id, state.action, native_x(state.target_x)) == (4, 54, 713):
            # A separate alignment before native room 6. The baseline
            # roof entry replay reaches this state without a seed write.
            scene.combat.rng = QuickDrawRandom(crystal_seed)
            scene.combat.world_frame = 407
            (output / 'crystal-join.json').write_text(json.dumps({
                'native_update': 2230, 'x': 713, 'y': 226, 'pose': 54, 'room': 5,
                'display': 407, 'seed': crystal_seed,
            }, indent=2), encoding='utf-8')
            crystal_seed = None
        mask = None if scene.intro is not None else sum(1 << index for index, key in enumerate(KEYS) if key in held)
        update()
        observe(mask)

    scene.advance_animation = advance
    scene.render()
    observe()
    with patch.object(audit, 'press', input_edge):
        try:
            audit.settle(h, 300)
            scenario.play_moves(h, ROOF_ROUTE)
            scenario.play_to_palace(h, crystal_approach)
            scenario.play_moves(h, RIGHT_PALACE_ROUTE)
        except AssertionError as mismatch:
            (output / 'route-stop.txt').write_text(str(mismatch), encoding='utf-8')
        finally:
            (output / 'trace.json').write_text(json.dumps(rows, indent=2))
            (output / 'tape.txt').write_text(''.join(f'{rows[index]["held"]}\n' for index in game_frames))
            print(f'{len(rows)} samples, {len(game_frames)} gameplay updates')


def intro_view(player):
    viewport = Image.new('RGBA', (512, 384), (0, 0, 0, 255))
    viewport.paste(player.frame().crop((0, 0, 510, 384)), (1, 0))
    return viewport


def cutscene(kind, output):
    player = IntroPlayer(IntroAssets(program_name=kind + '.json'))
    stack = defaultdict(int)
    rows = []
    execute = player.execute

    def capture(op, args):
        execute(op, args)
        idx = player.position - 1
        if op != 'wait' or idx < 0:
            return
        actual = player.operations[idx]
        if actual['op'] != 'wait':
            return
        pc = actual.get('pc', 0)
        viewport = intro_view(player)
        name = f'{pc:04x}-{stack[pc]:04}.png'
        viewport.save(output/name)
        rows.append(dict(t=player.time, pc=pc, index=stack[pc], ticks=args[0], image=name))
        stack[pc] += 1
    player.execute = capture
    for _ in range(12000):
        if player.done:
            break
        player.advance(1 / 60)
    if not player.done:
        raise RuntimeError(f'{kind} did not finish in 200 seconds')
    (output / 'trace.json').write_text(json.dumps(rows, indent=2))
    print(kind, len(rows), {hex(k):v for k,v in stack.items()}, flush=True)


def ending(h, root, hall_path, indices=False):
    s = h.scene
    s.with_intro = True
    s.present_viewport = lambda: None
    advance = s.advance_animation
    def save_initial(frame, image):
        if frame == 195:
            image.save(root / 'initial.png')

    data = replay_scene(h, None, save_initial)
    assert data[-1]['nis'] == 'happy'
    s.advance_animation = advance
    scene = s.intro
    original = scene.execute
    rows = []
    counts = {}

    def capture(op, args):
        original(op, args)
        idx = scene.position - 1
        if op != 'wait' or idx < 0 or scene.operations[idx]['op'] != 'wait':
            return
        pc = scene.operations[idx]['pc']
        seq = counts.get(pc, 0)
        name = f'{pc:04x}-{seq:04}.png'
        frame = intro_view(scene)
        frame.save(root / name)
        if indices:
            viewport = Image.new('L', (512, 384), 255)
            viewport.paste(scene.display.crop((0, 0, 510, 384)), (1, 0))
            viewport.save(root / f'indices-{name}')
        counts[pc] = seq + 1
        rows.append(dict(pc=pc,index=seq,image=name,t=scene.time,op=idx,dialog=scene.happy.copy()))
    scene.execute = capture
    for _ in range(6000):
        if s.game_menu is not None:
            break
        h.clock.now += 1 / 60
        s.advance_animation()
    else:
        raise RuntimeError('No Hall of Fame after 100 seconds')
    assert s.game_menu.page == 'hall'
    s.native_viewport.save(root / 'hall-name.png')

    def tap(keysym, char):
        event = SimpleNamespace(keysym=keysym, char=char, state=0)
        s.dev_key_press(event)
        s.dev_key_release(event)

    for char in 'Kid':
        tap(char, char)
    tap('Return', '\r')
    assert s.game_menu.hall_page.confirming
    s.native_viewport.save(root / 'hall-confirm.png')
    tap('Return', '\r')
    s.native_viewport.save(root / 'hall-saved.png')
    loaded = load_hall(hall_path)
    print('score',loaded,flush=True)
    assert loaded[0].name == 'Kid' and loaded[0].minutes == 75, loaded
    tap('Return', '\r')
    assert s.game_menu is None and s.intro is not None and s.attract_stage == 'intro'
    for _ in range(80):
        if s.intro.time > 0.5:
            break
        h.clock.now += 1 / 60
        s.advance_animation()
    s.native_viewport.save(root / 'intro-return.png')
    (root / 'trace.json').write_text(json.dumps(rows, indent=2))
    continuity = {'score': {'name': loaded[0].name, 'minutes': loaded[0].minutes},
                  'returned_to': s.attract_stage, 'intro_time': s.intro.time}
    (root / 'continuity.json').write_text(json.dumps(continuity, indent=2), encoding='utf-8')
    print(f'Windows ending {len(rows)} captures and resumed intro {s.intro.time:.3f}s', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('return-tape', 'roof-entry-tape', 'return', 'roof',
                                          'tower', 'final_spell', 'ending'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--indices', action='store_true', help='also save Windows NIS 11 palette indices')
    parser.add_argument('--crystal-seed', type=int, help='stage a room-5 seed before the cut into room 6')
    parser.add_argument('--crystal-approach', default='tapR', choices=('tapR', 'stepR'))
    args = parser.parse_args()
    output = args.output
    if args.stage.endswith('-tape'):
        output.parent.mkdir(parents=True, exist_ok=True)
        mask_values = temple_input() if args.stage == 'return-tape' else [4] + [0] * 399
        output.write_text(''.join(f'{mask}\n' for mask in mask_values), encoding='ascii')
        return
    output.mkdir(parents=True, exist_ok=True)
    if args.stage in ('tower', 'final_spell'):
        cutscene(args.stage, output)
        return
    with TemporaryDirectory(prefix='pop2-flame-campaign-') as user_data, \
            patch.dict('os.environ', POP2_USER_DATA=user_data):
        score = Path(user_data) / 'hall.json'
        with patch('pop2.hall_of_fame.HALL_PATH', score):
            level = 13 if args.stage == 'return' else 14
            harness = Harness(level, peaceful=False, draw=True)
            try:
                if args.stage == 'ending':
                    ending(harness, output, score, args.indices)
                elif args.stage == 'return':
                    temple_return(harness, output)
                else:
                    roof(harness, output, args.crystal_seed, args.crystal_approach)
            finally:
                harness.close()


if __name__ == '__main__':
    main()
