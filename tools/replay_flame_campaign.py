"""Capture the Flame campaign in the Windows port without claiming desktop focus."""

import argparse
from collections import defaultdict
from contextlib import nullcontext
import json
from hashlib import sha256
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from pop2.coordinates import native_x, scene_x
from pop2.enemy_profiles import QuickDrawRandom
from pop2.hall_of_fame import load_hall
from pop2.intro import MAC_TICKS_PER_SECOND, IntroAssets, IntroPlayer
from tests.test_final_whole_route import RIGHT_PALACE_ROUTE, ROOF_ROUTE, WholeRouteTests
from tools import audit_temple_routes as audit
from tools.audit_temple_routes import Harness
from tools.replay_audio import capture_replay_audio
from tools.replay_final_palace_visual import KEYS, keys, replay_scene
from tools.replay_flame_altar import actor


TEMPLE_SCENERY_SEED = 1
RETURN_HOLDS = (
    (2, 14), (6, 3), (2, 14), (0, 12), (2, 23), (22, 3),
    (18, 12), (20, 18), (0, 11), (2, 87), (22, 3), (18, 14),
    (16, 4), (20, 24), (0, 4), (0, 240),
)


def temple_input():
    return [mask for mask, count in RETURN_HOLDS for _ in range(count)]


def temple_return(harness, capture, *, corridor_join=False, sound=None):
    # Give the Windows exit music and asynchronous NIS 3 time to finish.
    tape = temple_input() + [0] * 420
    if corridor_join:
        # Windows enters room 28 one update earlier. Continue from the
        # corresponding native input immediately after the room cut.
        del tape[123]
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
        candle_keys = ((record['room'], record['cell']) for record in
                       scene.level_renderer.cavern_program.get('torches', {}).get(str(scene.room_id), ()))
        torches = {f'{room + 1}:{cell}': caverns.torches[room, cell]
                   for room, cell in candle_keys if (room, cell) in caverns.torches}
        flasks = {cell: word for (room, cell), word in caverns.potions.phases.items() if room == scene.room_id}
        trace.append(dict(frame=frame, room=scene.room_id + 1, mask=mask, prince=kid,
                          altar=caverns.altar, flame=caverns.flame, display=scene.combat.world_frame,
                          rng=getattr(scene.combat.rng, 'seed', None), prompt=scene.death.prompt_visible,
                          nis=getattr(scene.intro, 'program_kind', None), level=scene.game.level.number,
                          torches=torches, flasks=flasks, torch_rng_seed=TEMPLE_SCENERY_SEED,
                          prince_bounds=scene.player_bounds(),
                          shadow=None if shadow is None else actor(shadow.state, shadow.motion.row),
                          opponents=[{**actor(guard.state, guard.row), 'life': guard.life}
                                     for guard in scene.combat.visible_guards()]))
        scene.screenshot_viewport.save(capture / f'w{frame:04}.png')

    update = scene.advance_animation

    def advance():
        if sound is not None:
            interval = .101 if scene.intro is not None else scene.current_animation_interval_ms() / 1000
            sound.update(len(trace) - 1, scene.game.level.number, interval=interval)
        update()
        state = scene.sequence_state
        if corridor_join and scene.combat.world_frame == 123 and scene.game.level.number == 13:
            if (scene.room_id, state.action, native_x(state.target_x)) != (27, 7, 220):
                raise RuntimeError('The room-28 join requires pose 7 at native X220')
            state.target_x -= 3
            state.current_x -= 3
            scene.player_x = state.target_x
            scene.combat.rng = QuickDrawRandom(1902737335)
            scene.combat.world_frame = 124
            scene.render()
            (capture / 'corridor-join.json').write_text(json.dumps({
                'native_update': 123, 'windows_update': 122, 'room': 28, 'x': 217, 'y': 226,
                'pose': 7, 'mode': 13, 'life': 4, 'max_life': 4, 'seed': 1902737335, 'display': 124,
            }, indent=2), encoding='utf-8')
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


def replay_roof_keys(harness, tape):
    from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

    scene = harness.scene
    # A recorded mask owns one gameplay update. NIS redraws run on their own
    # clock between masks, and a fresh key cannot trigger an extra update.
    scene.advance_animation_now = lambda: None
    previous = 0
    for mask in tape:
        for edges, pressed in ((previous & ~mask, False), (mask & ~previous, True)):
            for key in SAMPLE_EDGE_ORDER:
                if edges & KEY_BITS[key]:
                    audit.press(harness, key, pressed)
        harness.tick()
        for _ in range(400):
            if scene.intro is None:
                break
            harness.tick()
        else:
            raise RuntimeError('The roof cutscene did not return to gameplay')
        previous = mask


def roof(h, output, crystal_seed=None, crystal_approach='tapR', *, sound=None, tape=None):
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
        if sound is not None:
            interval = .101 if scene.intro is not None else scene.current_animation_interval_ms() / 1000
            sound.update(len(rows) - 1, scene.game.level.number, interval=interval)
        update()
        observe(mask)

    scene.advance_animation = advance
    scene.render()
    observe()
    with patch.object(audit, 'press', input_edge):
        try:
            if tape is None:
                audit.settle(h, 300)
                scenario.play_moves(h, ROOF_ROUTE)
                scenario.play_to_palace(h, crystal_approach)
                scenario.play_moves(h, RIGHT_PALACE_ROUTE)
            else:
                replay_roof_keys(h, tape)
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



def ending_timeline(output):
    player = IntroPlayer(IntroAssets(program_name='happy.json'))
    execute, update_transition = player.execute, player.update_transition
    rows = []
    previous = None

    def capture(operation, pc):
        nonlocal previous
        image = intro_view(player).convert('RGB')
        digest = sha256(image.tobytes()).hexdigest()
        if previous == digest:
            return
        previous = digest
        name = f'p{len(rows):04}.png'
        image.save(output / name)
        rows.append(dict(operation=operation, pc=pc, tick=player.time * MAC_TICKS_PER_SECOND,
                         image=name, sha256=digest))

    def observe(op, args):
        execute(op, args)
        pc = player.operations[max(0, player.position - 1)]['pc']
        animation = pc in (0x4570, 0x3dea, 0x40ae)
        if op == 'wait' or not animation and op in ('copy', 'text', 'palette', 'fade', 'brightness', 'dissolve'):
            capture(op, pc)

    def advance_palette():
        transition = player.transition
        update_transition()
        if transition is not None:
            pc = player.operations[max(0, player.position - 1)]['pc']
            capture(transition[0], pc)

    player.execute = observe
    player.update_transition = advance_palette
    while not player.done:
        player.advance(1 / MAC_TICKS_PER_SECOND)
    (output / 'trace.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
    print(f'{len(rows)} Windows NIS 11 picture changes')

def ending(h, root, hall_path, indices=False, *, sound=None):
    s = h.scene
    s.with_intro = True
    s.present_viewport = lambda: None
    advance = s.advance_animation
    def save_initial(frame, image):
        if frame == 195:
            image.save(root / 'initial.png')

    data = replay_scene(h, None, save_initial, sound=sound)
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
    if sound is not None:
        sound.event('ending.enter')
    for frame in range(len(data) - 1, len(data) + 5999):
        if s.game_menu is not None:
            break
        if sound is not None:
            sound.update(frame, 14, interval=1 / 60)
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
    if sound is not None:
        sound.event('ending.resume_intro')
    for frame in range(frame, frame + 80):
        if s.intro.time > 0.5:
            break
        if sound is not None:
            sound.update(frame, 14, interval=1 / 60)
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
                                          'tower', 'final_spell', 'ending', 'ending-timeline'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--indices', action='store_true', help='also save Windows NIS 11 palette indices')
    parser.add_argument('--corridor-join', action='store_true',
                        help='align the Windows state and tape to native update 123 at the room-28 cut')
    parser.add_argument('--crystal-seed', type=int, help='stage a room-5 seed before the cut into room 6')
    parser.add_argument('--crystal-approach', default='tapR', choices=('tapR', 'stepR'))
    parser.add_argument('--roof-tape', type=Path, help='replay shared roof inputs instead of the route macros')
    parser.add_argument('--audio', action='store_true', help='record real-time SDL audio for return, roof or ending')
    args = parser.parse_args()
    if args.audio and args.stage not in ('return', 'roof', 'ending'):
        parser.error('--audio is supported by return, roof and ending')
    roof_tape = None
    if args.roof_tape is not None:
        if args.stage != 'roof':
            parser.error('--roof-tape is supported by roof')
        from tools.replay_early_campaign import read_tape

        roof_tape = read_tape(args.roof_tape, 16000)
    output = args.output
    if args.stage.endswith('-tape'):
        output.parent.mkdir(parents=True, exist_ok=True)
        mask_values = temple_input() if args.stage == 'return-tape' else [4] + [0] * 399
        output.write_text(''.join(f'{mask}\n' for mask in mask_values), encoding='ascii')
        return
    output.mkdir(parents=True, exist_ok=True)
    if args.stage == 'ending-timeline':
        ending_timeline(output)
        return
    if args.stage in ('tower', 'final_spell'):
        cutscene(args.stage, output)
        return
    with TemporaryDirectory(prefix='pop2-flame-campaign-') as user_data, \
            patch.dict('os.environ', POP2_USER_DATA=user_data):
        score = Path(user_data) / 'hall.json'
        with (patch('pop2.hall_of_fame.HALL_PATH', score),
              patch('pop2.cavern_state.random', Random(TEMPLE_SCENERY_SEED)),
              patch('pop2.potions.random', Random(TEMPLE_SCENERY_SEED))):
            level = 13 if args.stage == 'return' else 14
            harness = Harness(level, peaceful=False, draw=True)
            try:
                capture = capture_replay_audio(harness.scene, output) if args.audio else nullcontext()
                with capture as sound:
                    if args.stage == 'ending':
                        ending(harness, output, score, args.indices, sound=sound)
                    elif args.stage == 'return':
                        temple_return(harness, output, corridor_join=args.corridor_join, sound=sound)
                    else:
                        roof(harness, output, args.crystal_seed, args.crystal_approach, sound=sound, tape=roof_tape)
            finally:
                harness.close()


if __name__ == '__main__':
    main()
