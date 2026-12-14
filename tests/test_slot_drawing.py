import unittest


def scene(commands):
    """A fake recover_room result: [(slot, layer, shape, kind), ...]."""
    return {'commands': [[layer, shape, 0, 0, 16, 0, [0, 0, 1, 1], 4, slot[1], slot[0]]
                         for slot, layer, shape, _kind in commands],
            'slots': [[list(slot), kind] for slot, _layer, _shape, kind in commands]}


class SlotDrawingTests(unittest.TestCase):
    def test_sparse_probes_keep_border_reads_and_only_record_changed_slots(self):
        from tools.extract_slots import slot_dependencies

        edge, adjacent, fixed = (-1, 1, 1), (-1, 2, 1), (2, 7, 0)
        probes = []

        def render(states, only=None, *, track=False):
            entries = [(adjacent, 'front', 9, 3), (fixed, 'back', 3, 5)]
            if not states[0]:
                entries.append((edge, 'front', 1, 3))
            if only is not None:
                self.assertTrue(track)
                probes.append(only)
                entries = [item for item in entries if item[0] in only]
            result = scene(entries)
            result['reads'] = {edge: {(0, 7)}, adjacent: {(0, 8)}}
            if states[0]:
                result['reads'][edge].add((0, 9))
            return {'commands': result}

        cells = [{(0, 7)}, {(0, 9)}]
        changes = {}
        ref = slot_dependencies(render, [2, 2], cells, changes=changes)
        sparse = {}
        self.assertEqual(slot_dependencies(render, [2, 2], cells, changes=sparse, sparse=True), ref)
        self.assertEqual(probes, [{edge, adjacent}])
        self.assertEqual(sparse, changes)
        self.assertEqual(sparse, {(0, 1, 'commands', edge): []})

    def test_unknown_resource_or_output_uses_complete_drawings(self):
        from unittest.mock import patch
        from tools import extract_slots as slots

        contexts = dict.fromkeys(range(3, 15))
        for fingerprint, calls in (('other resources', [False]), (slots.DRAWING_INPUTS, [True, False])):
            with (patch.object(slots, '_drawing_inputs', return_value=fingerprint),
                  patch.object(slots, '_parallel_slot_rooms',
                               side_effect=lambda *a, sparse: 'partial' if sparse else 'complete') as draw):
                self.assertEqual(slots.parallel_slot_rooms(contexts, 2), 'complete')
                self.assertEqual([call.kwargs['sparse'] for call in draw.call_args_list], calls)

    def test_compose_keeps_drawer_order_then_dumptable_layers(self):
        from pop2.slot_drawing import compose

        fragments = {(0, 0, 1): [[['front', 1], 3]], (0, 0, 0): [[['back', 2], 5], [['back', 3], 0]],
                     (2, 4, 0): [[['back', 4], 5]]}
        # Rows 2 before 0; back-wall records (kind 0) before other back items.
        self.assertEqual(compose(fragments), [['back', 3], ['back', 4], ['back', 2], ['front', 1]])

    def test_slot_tables_reproduce_an_interaction_of_two_cells(self):
        from pop2.slot_drawing import compose_list
        from tools.extract_slots import room_slot_lists

        def render(states, only=None):
            a, b = states
            items = [((2, 0, 0), 'back', 10, 5), ((1, 3, 0), 'back', 20 + a, 5)]
            if a and b:
                # A lip drawn only when both cells change, read from both.
                items.append(((0, 5, 1), 'front', 30, 3))
            # `only` runs just those slots' drawers, as recover_room does.
            result = scene([item for item in items if only is None or item[0] in only])
            result['reads'] = {(0, 5, 1): {(0, 1), (0, 2)}, (1, 3, 0): {(0, 1)}}
            return {'commands': result}

        lists = room_slot_lists(render, [2, 3], [{(0, 1)}, {(0, 2)}])
        for states in ((0, 0), (1, 0), (0, 2), (1, 1), (1, 2)):
            self.assertEqual(compose_list(lists['commands'], states), render(states)['commands']['commands'],
                             states)

    def test_room_tables_reuse_single_draws_including_disappearing_fragments(self):
        from pop2.slot_drawing import compose_list
        from tools.extract_slots import room_slot_lists

        calls = []
        slot = (0, 3, 0)

        def render(states, only=None):
            calls.append((states, only))
            a, b = states
            result = scene([(slot, 'back', 40 + b, 5)] if not a or b else [])
            result['reads'] = {slot: {(0, 1), (0, 2)}}
            return {'commands': result}

        table = room_slot_lists(render, [2, 2], [{(0, 1)}, {(0, 2)}])['commands']
        self.assertEqual(calls, [((0, 0), None), ((1, 0), None), ((0, 1), None),
                                 ((1, 1), frozenset({slot}))])
        self.assertEqual(list(table['tables'][0][2]), ['0,0', '0,1', '1,0', '1,1'])
        self.assertEqual(compose_list(table, (1, 0)), [])
        self.assertEqual(compose_list(table, (1, 1))[0][1], 41)

    def test_scythe_animation_keeps_the_rubble_on_each_struck_half(self):
        import struct

        from pop2.scythes import SCYTHE_STATES
        from tools.extract_slots import room_renderer

        level = bytearray(0x2200)
        struct.pack_into('>2H', level, 25 * 2, 12, 13)
        left, right = (0, 25), (0, 26)
        offsets = [0x780 + cell * 4 for _, cell in (left, right)]
        context = {
            'program': None, 'caverns': None, 'prince': None, 'level': bytes(level),
            'choices': {left: ((12, 0), (12, 0x20)), right: ((13, 0), (13, 0x20))},
            'clears': {}, 'entry': None, 'pairs': [(right, left)], 'source': None,
            'rects': {}, 'groups': [], 'planks': [],
        }
        _record, render, _counts, _cells = room_renderer(context, 0, recover=None)
        for left_rubble, right_rubble in ((1, 0), (0, 1), (1, 1)):
            for index, phase in enumerate(SCYTHE_STATES):
                with self.subTest(left=left_rubble, right=right_rubble, phase=phase):
                    drawn_level = render.scene_level((left_rubble, right_rubble, index))
                    self.assertEqual([struct.unpack_from('>H', drawn_level, offset)[0] for offset in offsets],
                                     [phase | left_rubble * 0x20, phase | right_rubble * 0x20])

    def test_dependencies_from_parts_of_the_single_renders_equal_the_whole(self):
        from tools.extract_slots import merge_dependencies, single_states, slot_dependencies

        def render(states, only=None):
            a, b, c = states
            items = [((1, 3, 0), 'back', 20 + a, 5), ((0, 4, 0), 'back', 40 + c, 5)]
            if b == 2:
                items.append(((0, 5, 1), 'front', 30, 3))
            result = scene(items)
            result['reads'] = {(2, 0, 0): {(0, 9)}}
            return {'commands': result}

        counts, cells = [2, 3, 4], [{(0, 1)}, {(0, 2)}, {(0, 9)}]
        base, whole = slot_dependencies(render, counts, cells)
        singles = single_states(counts)
        self.assertEqual(len(singles), 1 + 2 + 3)
        parts = [slot_dependencies(render, counts, cells, singles[start:start + 2])
                 for start in range(0, len(singles), 2)]
        self.assertTrue(all(part[0] == base for part in parts))
        self.assertEqual(merge_dependencies(part[1] for part in parts), whole)
        self.assertEqual(whole['commands'], {(1, 3, 0): (0,), (0, 5, 1): (1,), (0, 4, 0): (2,),
                                             (2, 0, 0): (2,)})

    def test_a_crevice_revealed_on_screen_keeps_the_covered_drawing_plus_its_redraw(self):
        from pop2.caverns import slot_variant

        def table(slot, covered, revealed):
            return [list(slot), [0], {'0': covered, '1': revealed}]

        empty = {'base': [], 'tables': []}
        room = {'units': [[0]], 'counts': [2], 'door': False, 'cells': [[3, 14]], 'crevices': [0],
                'redraws': {'0': [['back', 9, 0, 0]]},
                'lists': {'commands': {'base': [], 'tables': [table((1, 4, 0), [[['back', 1, 0, 0], 0]],
                                                                   [[['back', 2, 0, 0], 0]])]},
                          'floor_redraw': empty, 'climb_source': empty, 'climb_141': empty}}
        metadata = {'climb': {'source': 135, 'rects': {}}}
        whole = slot_variant(metadata, room, '1')
        self.assertEqual(whole['commands'], [['back', 2, 0, 0]])
        redrawn = slot_variant(metadata, room, '1', redrawn={(3, 14)})
        self.assertEqual(redrawn['commands'], [['back', 1, 0, 0], ['back', 9, 0, 0]])
        self.assertEqual(redrawn['redraw_start'], 1)

    def test_a_reveal_marks_visible_run_cells_and_the_cell_right_of_its_end(self):
        # 7:344a -> IsVisibleRoomCell 5:3960 and 5:1936 (left room: -9).
        from types import SimpleNamespace
        from tools.extract_slots import crevice_dirty_cells

        foreground = {(16, 18): 0x82, (16, 19): 0x81, (17, 10): 0x80}
        terrain = SimpleNamespace(
            neighbor=lambda room, side: {(17, 'left'): 16, (16, 'right'): 17}.get((room, side)),
            tile=lambda room, column, row: SimpleNamespace(foreground=foreground.get((room, row * 10 + column), 0)))
        self.assertEqual(crevice_dirty_cells(terrain, 17, [(16, 18), (16, 19), (17, 10)]), [10, 11])
        # Room 17's end is not visible from 16; its right neighbour maps by +9.
        self.assertEqual(crevice_dirty_cells(terrain, 16, [(16, 18), (16, 19), (17, 10)]), [18, 19, 20])

    def test_rest_and_unknown_rooms_use_the_base_drawing(self):
        from pop2.caverns import slot_variant

        self.assertIsNone(slot_variant({}, None, '01'))
        room = {'units': [[0], [1]], 'counts': [3, 3], 'door': False, 'cells': [[0, 1], [0, 2]], 'lists': {}}
        self.assertIsNone(slot_variant({}, room, '00'))


if __name__ == '__main__':
    unittest.main()
