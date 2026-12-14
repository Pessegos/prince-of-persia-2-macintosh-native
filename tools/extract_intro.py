"""Recover the opening scene program and audio during game import.

Only the CODE 15 coordinators execute here. Their drawing, sound and timing
calls become a portable scene program; no Macintosh CPU runs in the game.
"""

from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import struct

import mido
import numpy as np

from pop2.audio_formats import Sample, digitized_sound, mohawk_resources
from pop2.audio import scene_sound_key
from pop2.mac_resources import get_data_fork, parse_resource_fork
from pop2.mac_resources import get_resource_fork
from pop2.intro import FINAL_SPELL_TIMING, STORY_RECT, ScriptAnimation, fade_ticks, voyage_operations
from tools.extract_audio import render_midi
from tools.extract_enemy_profiles import expand_a5_data


def recover_dissolve(data):
    """Recover pixel order from the game's cached DSLV pointer offsets."""
    if len(data) < 28:
        raise ValueError("Truncated intro dissolve table")
    top, left, bottom, right = struct.unpack_from(">4h", data, 4)
    columns = (right - left + 1) // 4
    count = columns * (bottom - top)
    if columns < 1 or bottom <= top or len(data) != 20 + (count + 1) * 8:
        raise ValueError("Invalid intro dissolve table size")
    sources = [source for source, _destination in struct.iter_unpack(">2I", data[20:-8])]
    sorted_sources = sorted(sources)
    if len(sources) <= columns:
        raise ValueError("Intro dissolve table needs at least two rows")
    stride = sorted_sources[columns] - sorted_sources[0]
    if stride < columns * 4:
        raise ValueError("Invalid intro dissolve source stride")
    base = top * stride + left
    order = []
    for source in sources:
        row, x = divmod(source - base, stride)
        if not 0 <= row < bottom - top or x % 4 or not 0 <= x < columns * 4:
            raise ValueError("Invalid intro dissolve source offset")
        order.append(row * columns + x // 4)
    if set(order) != set(range(count)):
        raise ValueError("Intro dissolve table is not a permutation")
    return {"rect": [top, left, bottom, left + columns * 4], "order": order}


def extract_dissolve(image):
    # Prince2.opt is optional: the Macintosh game creates it on first run.
    try:
        cache = parse_resource_fork(get_resource_fork(image, "Prince2.opt", None))
    except (FileNotFoundError, ValueError):
        return None
    for resource in cache.get("DSLV", {}).values():
        try:
            pattern = recover_dissolve(resource["data"])
        except (ValueError, struct.error):
            continue
        if tuple(pattern["rect"]) == STORY_RECT:
            return pattern
    return None


def recover_scenes(program, nis, entries=(0x45c2, 0x4ee8), arguments=(), a5_words=None,
                   callbacks=None, files=None, resident=None, memory=None, inline=(), follow=None,
                   rect_out=False):
    """Run CODE 15 coordinators. ``arguments`` are the Pascal word arguments
    after the return address, ``a5_words`` preset A5-relative globals and
    ``callbacks`` maps an A5 jump-table offset to an animation callback name.

    ``files`` maps the A5 offset of a resource-file record to (id offset,
    parsed resources). While the coordinator has such a file open (open
    17:3260, close 17:322e) its SHAP/CTBL take precedence, like the Resource
    Manager's search order, and are emitted as id + offset.

    ``resident`` lists (id offset, parsed resources) of the game's own open
    files (Kid, Prince, the environment), searched after NIS. ``memory``
    presets absolute addresses, ``inline`` names CODE 15 helpers that run
    instead of being recognized, and ``follow`` tags the operations of a call
    at a CODE 15 offset (for drawing that follows the Prince's position)."""
    from unicorn import Uc, UcError, UC_ARCH_M68K, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
    from unicorn.m68k_const import (
        UC_M68K_REG_A5, UC_M68K_REG_A7, UC_M68K_REG_PC, UC_M68K_REG_D0,
        UC_M68K_REG_D1, UC_CPU_M68K_M68000,
    )

    resources = parse_resource_fork(program)
    code = resources["CODE"][15]["data"]
    data = expand_a5_data(resources)
    resources_all = nis if isinstance(nis, dict) else parse_resource_fork(nis)
    files = files or {}
    shapes = dict(resources_all["SHAP"])
    resident = resident or ()
    for offset, extra in (*files.values(), *resident):
        shapes.update({offset + key: value for key, value in extra.get("SHAP", {}).items()})
    callbacks = callbacks or {}
    opened = []
    files_by_offset = {offset: extra for offset, extra in files.values()}

    def resolve(kind, resource_id):
        for record in reversed(opened):
            offset, extra = files[record]
            if resource_id in extra.get(kind, {}):
                return offset + resource_id
        if resource_id not in resources_all.get(kind, {}):
            for offset, extra in resident:
                if resource_id in extra.get(kind, {}):
                    return offset + resource_id
        return resource_id
    scenes = []
    for entry in entries:
        if code[entry:entry + 2] != b"\x4e\x56":
            raise ValueError("Unsupported Macintosh opening coordinator")
        if entry == 0x4ee8:
            scenes.append({"op": "title", "args": [], "pc": 0x6f1a})
            scenes.append({"op": "fade_both", "args": [0x90001], "pc": 0x6fac})
        base, a5, stack, end = 0x10000, 0x80000, 0xf0000, 0xff000
        cpu = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN)
        cpu.ctl_set_cpu_model(UC_CPU_M68K_M68000)
        cpu.mem_map(0, 0x1000000)
        cpu.mem_write(base, code)
        cpu.mem_write(a5 - len(data), data)
        cpu.mem_write(a5 - 0x521e, b"\1")
        cpu.mem_write(stack, struct.pack(">I", end))
        for index, value in enumerate(arguments):
            cpu.mem_write(stack + 4 + index * 2, struct.pack(">h", value))
        for offset, value in (a5_words or {}).items():
            cpu.mem_write(a5 - offset, struct.pack(">h", value))
        for address, value in (memory or {}).items():
            cpu.mem_write(address, value)
        cpu.reg_write(UC_M68K_REG_A5, a5)
        cpu.reg_write(UC_M68K_REG_A7, stack)
        pointers, handles, palettes = {}, {}, {0x900000 + 25001 * 8: 25001}
        cpu.mem_write(a5 - 0x2454, struct.pack(">I", 0x900000 + 25001 * 8))
        pool = 0x200000
        operations = []
        # FreeShpInfo 17:5fd0 orientations, SaveRect 17:520a handles.
        mirrored, saved, panel = set(), {}, []
        fore_color = []

        def word(address):
            return struct.unpack(">h", cpu.mem_read(address, 2))[0]

        def long(address):
            return struct.unpack(">I", cpu.mem_read(address, 4))[0]

        def rectangle(pointer):
            return list(struct.unpack(">4h", cpu.mem_read(pointer, 8)))

        def emit(op, *args):
            operations.append({"op": op, "args": list(args), "pc": address_now - base})
            if (follow or {}).get(address_now - base):
                operations[-1]["follow"] = follow[address_now - base]

        address_now = base

        def hook(cpu, address, size, user):
            nonlocal pool, address_now
            address_now = address
            instruction = bytes(cpu.mem_read(address, 4))
            opcode = instruction[:2]
            if instruction[0] & 0xf0 == 0xa0:
                if opcode == b"\xa8\xa2" and fore_color:
                    # QuickDraw PaintRect(rect) in SetForeColor's colour
                    # (17:0eae), as HappyEnding 15:3c9e-3cac clears the
                    # screen. The trap removes its argument.
                    sp = cpu.reg_read(UC_M68K_REG_A7)
                    emit("fill", fore_color[0], rectangle(long(sp)))
                    cpu.reg_write(UC_M68K_REG_A7, sp + 4)
                cpu.reg_write(UC_M68K_REG_PC, address + 2)
                return
            if opcode not in (b"\x4e\xad", b"\x4e\xba", b"\x4e\x90"):
                return
            sp = cpu.reg_read(UC_M68K_REG_A7)
            w = lambda offset=0: word(sp + offset)
            l = lambda offset=0: long(sp + offset)
            result = 0
            if opcode == b"\x4e\x90":
                # Pascal SetClip(Rect*) removes its own argument.
                emit("clip", rectangle(l()))
                cpu.reg_write(UC_M68K_REG_A7, sp + 4)
                cpu.reg_write(UC_M68K_REG_PC, address + 2)
                return
            displacement = struct.unpack(">h", instruction[2:4])[0]
            if opcode == b"\x4e\xba":
                target = address + 2 + displacement - base
                if target in inline:
                    return
                if target in (0x0170, 0x0bf4) and word(a5 - 0x27dc) and w() and not panel:
                    # 15:026e-028c: while NIS 6 runs (a5-0x27dc), the text
                    # panel is the rectangle saved at a5-0x27da, drawn with
                    # colours 1 and 2 instead of SHAP 25002 and 3/14.
                    panel.append(saved[long(a5 - 0x27da)])
                    emit("text_panel", panel[0])
                if target in (0x331e, 0x0c98):
                    # 15:0c98 draws a SHAP of an open file, as AddNIS does.
                    shape_id = resolve("SHAP", w())
                    emit("shape", shape_id, w(2), w(4), w(6))
                    if target == 0x331e and rect_out and l(8) and shape_id in shapes:
                        # AddNIS's rectangle result: the drawn shape's bounds.
                        _, _, width, height = struct.unpack(">HhhH", shapes[shape_id]["data"][:8])
                        cpu.mem_write(l(8), struct.pack(">4h", w(4), w(2), w(4) + height, w(2) + width))
                elif target == 0x0b32:
                    emit("fill", w(4) & 255, rectangle(l(6)))
                elif target == 0x32f4:
                    emit("copy", rectangle(l()))
                elif target == 0x0bce:
                    emit("dissolve", w())
                elif target == 0x0170:
                    initial = word(a5 - 0x2460) if word(a5 - 0x245e) else 0
                    emit("text", w(), w(2), initial, word(a5 - 0x2462), word(a5 - 0x2464))
                    cpu.mem_write(a5 - 0x245e, b"\0\0")
                elif target == 0x0bf4:
                    emit("sound", w(4), 1)
                    initial = word(a5 - 0x2460) if word(a5 - 0x245e) else 0
                    emit("text", w(), w(2), initial, word(a5 - 0x2462), word(a5 - 0x2464))
                    cpu.mem_write(a5 - 0x245e, b"\0\0")
                    emit("wait_sound", w(4), 1)
                elif target == 0x26fc:
                    palette_id = resolve("CTBL", w())
                    emit("palette", palette_id, w(2), l(4))
                    for flag, offset in ((1, 0x2454), (2, 0x2450)):
                        if w(2) & flag:
                            pointer = 0x900000 + palette_id * 8
                            palettes[pointer] = palette_id
                            cpu.mem_write(a5 - offset, struct.pack(">I", pointer))
                elif target == 0x24a0:
                    emit("brightness", w(), w(2))
                elif target == 0x2a3e:
                    emit("fade_both", l())
                elif target == 0x29ea:
                    emit("fade_in_both", l())
                elif target == 0x2a90:
                    emit("flash", w(), l(2), l(6), l(10), l(14))
                elif target == 0x2b70:
                    emit("wait_current", w())
                elif target == 0x042a:
                    # FlipHorses 15:042a(direction): FreeShpInfo on the
                    # animation's shapes 301-360 (the horse).
                    emit("flip_horses", w())
                elif target == 0x047a:
                    # FlipKids 15:047a(direction, first): shapes first-262.
                    emit("flip_kids", w(), w(2))
                elif target == 0x66bc:
                    # FlipKid 15:66bc(direction): the animation's shape 16.
                    emit("flip_kids", w(), 16, 16)
                elif target == 0x2d60:
                    # MakeDisolveData 15:2d60 frees the dissolve data: a
                    # dissolve then copies the whole screen at once (15:2c06).
                    emit("dissolve_area", None)
                elif target == 0x2c40:
                    # InitDissolve 15:2c40: mode 1 the picture (0, 0, 365,
                    # 512), mode 2 the rectangle at a5-0x22fc, else STORY_RECT.
                    emit("dissolve_area", [0, 0, 365, 512] if w() == 1 else rectangle(a5 - 0x22fc)
                         if w() == 2 else list(STORY_RECT))
                elif target not in (0x0c36, 0x0c82, 0x29a0):
                    raise ValueError(f"Unrecognized opening helper {target:#x}")
            else:
                target = displacement
                if target == 0x10f2:
                    cpu.mem_write(l(), struct.pack(">4h", 0, 0, 384, 510))
                elif target == 0x10fa:
                    # MoveRect 17:1b4e (17:1b12 first moves it to the origin).
                    top, left, bottom, right = rectangle(l())
                    dx, dy = w(4), w(6)
                    cpu.mem_write(l(), struct.pack(">4h", dy, dx, bottom - top + dy, right - left + dx))
                elif target == 0x1262:
                    resource_id = resolve("SHAP", w())
                    if resource_id not in shapes:
                        raise ValueError(f"Opening SHAP {resource_id} is missing")
                    if resource_id not in handles:
                        shape = shapes[resource_id]["data"]
                        handle, pointer = pool, pool + 4
                        pool += (len(shape) + 7) & ~3
                        cpu.mem_write(handle, struct.pack(">I", pointer))
                        cpu.mem_write(pointer, shape)
                        pointers[pointer] = resource_id
                        handles[resource_id] = handle
                    result = handles[resource_id]
                elif target == 0x126a:
                    # FreeShpInfo 17:5fd0(shape, 1): mirrored, from the
                    # stored orientation (header bits $30, here always 0).
                    if struct.unpack(">H", cpu.mem_read(l(), 2))[0] & 0x30 or w(4) & 3 not in (0, 1):
                        raise ValueError("Unsupported scene shape orientation")
                    (mirrored.add if w(4) & 3 else mirrored.discard)(l())
                elif target == 0x125a:
                    emit("shape", pointers[l()], w(8), w(10), w(12) | (256 if l() in mirrored else 0))
                    if l(16):
                        _, _, width, height = struct.unpack(">HhhH", shapes[pointers[l()]]["data"][:8])
                        cpu.mem_write(l(16), struct.pack(">4h", w(10), w(8), w(10) + height, w(8) + width))
                elif target == 0x1172:
                    emit("timer", w(), l(2))
                elif target == 0x117a:
                    emit("wait_timer", w())
                elif target == 0x118a:
                    emit("wait", w(2))
                elif target in (0xfa2, 0xfda):
                    emit("sound", w(2) if target == 0xfa2 else w(), l(4) if target == 0xfa2 else w(2))
                elif target == 0x1002:
                    emit("cue", w())
                elif target == 0x100a:
                    emit("wait_sound", w(), w(2))
                elif target == 0xf5a:
                    callback = callbacks.get(l(6) - a5) if l(6) else None
                    if (l(6) and callback is None) or w(16) not in (6, 0x0c, 0x0e, 0x14, 0x1c):
                        raise ValueError(f"Unsupported scene animation callback or flags {w(16):#x}")
                    # PlayTheAnimation 16:10ba-10e8: flag 2 places the
                    # animation at the given point, flag 16 at the ANI
                    # bounds' top-left, otherwise at the origin.
                    # An animation of an open scene file keeps its id offset.
                    animation_id = resolve("ANI ", w() + w(2))
                    first = animation_id - w(2)
                    header = (resources_all["ANI "] if animation_id == w() + w(2)
                              else files_by_offset[animation_id - w() - w(2)]["ANI "])[w() + w(2)]
                    top, left, bottom, right = struct.unpack_from('>4h', header['data'])
                    if w(16) & 2:
                        x, y = w(20), w(22)
                    elif w(16) & 16:
                        x, y = left, top
                    else:
                        x = y = 0
                    bounds = [max(0, y), max(0, x), min(384, y + bottom - top), min(512, x + right - left)]
                    if w(18):
                        # 16:11b8-11ce: PaintRect of the animation's bounds
                        # within the screen in palette index $1a.
                        emit("fill", w(18) & 255, bounds)
                    emit("animation", first, w(2), x, y, *([callback] if callback else []))
                    if w(16) & 8:
                        operations[-1]["flags"] = w(16)
                    elif w(18):
                        # 16:13be-13d2: without flag 8 every frame first
                        # paints the bounds again.
                        operations[-1]["erase"] = [w(18) & 255, bounds]
                    if opened:
                        # The Resource Manager's search order for its shapes.
                        operations[-1]["search"] = [files[record][0] for record in reversed(opened)] + [0]
                elif target in (0x1332, 0x133a):
                    emit("fade", palettes.get(l(), 0), target == 0x1332, l(8))
                elif target == 0xfc2:
                    emit("stop", w())
                elif target == 0xfb2:
                    emit("stop", 1)
                elif target == 0x13d2:
                    # Runtime signed long division 19:4bb0: d0 / d1 -> d0.
                    signed = lambda value: value - (1 << 32) if value & (1 << 31) else value
                    dividend = signed(cpu.reg_read(UC_M68K_REG_D0))
                    divisor = signed(cpu.reg_read(UC_M68K_REG_D1))
                    quotient = abs(dividend) // abs(divisor)
                    result = (-quotient if (dividend < 0) != (divisor < 0) else quotient) & 0xffffffff
                elif target in (0x11a2, 0x119a) and a5 - l() in files:
                    # Open (17:3260) or close (17:322e) a scene resource file.
                    record = a5 - l()
                    if record in opened:
                        opened.remove(record)
                    if target == 0x11a2:
                        opened.append(record)
                elif target == 0x2e2:
                    # SetKidPalette 3:5f1c: Kid CTBL 25000 + environment at 16.
                    emit("palette_at", 25000 + w(), 16)
                elif target == 0x1222:
                    # 17:4fe4 CopyBits: show the given rectangle.
                    emit("copy", rectangle(l(8)))
                elif target == 0x122a and l() == l(4) == a5 - 0x523e:
                    # 17:5048 CopyBits within the offscreen: source -> target.
                    emit("blit", rectangle(l(8)), rectangle(l(12)))
                elif target == 0x12da:
                    # 17:6dd6: PaintRect(rect) in palette index `color`.
                    emit("fill", w(4) & 255, rectangle(l()))
                elif target == 0x1342:
                    # SetForeColor 17:0eae(index): PaintRect's colour.
                    fore_color[:] = [w() & 255]
                elif target == 0x132a:
                    # SetSHAPColors 17:0a52 loads CTBL(id at sp+4) and
                    # ShowColors immediately displays its original indices.
                    # It does not replace either NIS fade-table handle.
                    emit("palette", resolve("CTBL", w(4)), 64, 0)
                elif target == 0x132:
                    # DrawRoomFromNIS 2:03d4(level, room): a game room as the
                    # scene's picture (not a scene operation the port plays).
                    emit("game_room", w(), w(2))
                elif target == 0x26a:
                    # 3:51fa(environment, ...): the environment's palettes.
                    emit("game_palettes", w(), w(2))
                elif target == 0x135a:
                    # ShowNthvRGB 17:130e: entry (byte at +8) := red, green, blue.
                    emit("rgb", *bytes(cpu.mem_read(sp + 8, 8))[::2])
                elif target == 0x25a:
                    # PoPSetPalette 3:508a(id, first).
                    emit("set_palette", resolve("CTBL", w()), w(2))
                elif target == 0x12a2:
                    # RemapCTBL 17:6a78 of the current (1) or target (2) table.
                    slot = 1 if l() == long(a5 - 0x2454) else 2 if l() == long(a5 - 0x2450) else 0
                    if not slot:
                        raise ValueError("Unsupported scene palette remap")
                    emit("remap", slot, w(4))
                elif target == 0x1362:
                    # CombineCtabs 17:1520(current, target) -> the new current.
                    emit("combine")
                    result = 0x9f0000
                elif target == 0x13a2:
                    # FadeOutAllColors 17:1a78.
                    emit("fade_out_all", l(4))
                elif target == 0x123a:
                    # SaveRect 17:520a: the offscreen pixels under a rectangle.
                    result = 0xa00000 + len(saved) * 8
                    saved[result] = len(saved) + 1
                    emit("save_rect", saved[result], rectangle(l()))
                elif target == 0x1242:
                    # RestoreRectKeep 17:544a.
                    emit("restore_rect", saved[l()])
                elif target == 0xff2 and address - base == 0x0aec:
                    # TransFuncJaffarMagic 15:0ae4-0b0c: when SoundIdOn is
                    # false and a5-0x245a is clear, StartSndId(30500, 1)
                    # and set the flag. The probe reports it playing.
                    if word(base + 0x0b00) != 0x3f3c or word(base + 0x0afc) != 0x7001:
                        raise ValueError("Unsupported spell sound order")
                    emit("sound_after", w(), w(2), word(base + 0x0b02), 1)
                    result = 1
                elif target == 0xff2:
                    # SoundIdOn 16:25b0: the scene restarts the sound when it
                    # has ended; it is reported as playing here.
                    emit("ensure_sound", w(), w(2))
                    result = 1
                elif target not in (0xf8a, 0xfea, 0x1012, 0x11fa, 0x1202, 0x11a2, 0x119a, 0x124a):
                    raise ValueError(f"Unrecognized opening API {target:#x}")
            cpu.reg_write(UC_M68K_REG_D0, result)
            cpu.reg_write(UC_M68K_REG_PC, address + 4)

        cpu.hook_add(UC_HOOK_CODE, hook)
        try:
            cpu.emu_start(base + entry, end, count=100000)
        except UcError as error:
            raise ValueError("Unsupported Macintosh opening code") from error
        if cpu.reg_read(UC_M68K_REG_PC) != end:
            raise ValueError("Opening coordinator did not terminate")
        scenes.extend(operations)
    return scenes


def expand_animations(operations, nis, callbacks=None, *, callbacks_on_redraw=False):
    """Flatten persistent-background PlayTheAnimation flags 6.

    PlayTheAnimation 16:13d4-13f8 draws a frame, then calls the callback with
    the displayed frame number before copying it to the screen (16:140a).
    ``callbacks`` maps a callback name to {frame: operations}; frames without
    operations return zero, as TreeFunc does for every frame except two.
    In NIS 5 the callback counts redraws (16:135e, 13ee, 1464).
    Script steps that write no layer still advance the animation clock."""
    resources = nis if isinstance(nis, dict) else parse_resource_fork(nis)
    callbacks = callbacks or {}
    result = []
    for item in operations:
        if item['op'] != 'animation':
            result.append(item)
            continue
        base, index, x, y, *callback = item['args']
        frame_operations = callbacks[callback[0]] if callback else {}
        frame = 0
        header = resources['ANI '][base + index]['data']
        if len(header) != 18:
            raise ValueError('Unsupported scene ANI header')
        _top, _left, _bottom, _right, layers, script_id, *_rest = struct.unpack('>9h', header)
        if not 1 <= layers <= 24:
            raise ValueError('Unsupported scene animation layer count')
        # Resources of an opened scene file carry an id offset of 100000 * n.
        offset = base - base % 100000
        animation = ScriptAnimation(resources['SCRP'][script_id + offset]['data'], layers)

        def emit(op, *args):
            result.append({'op': op, 'args': list(args), 'pc': item['pc']})

        # Flag 8 (16:121c, 16:1378-13bc): the background is saved before the
        # first frame, and each frame first restores it under the previous
        # frame's layers; the copy to the screen then covers both.
        restore = bool(item.get('flags', 0) & 8)
        previous = []
        if restore:
            emit('save_background')
        # FreeShpInfo 17:5fd0 marks shapes mirrored (direction & 3) or not.
        mirrored = set()

        def flip(first, last, direction):
            shapes = set(range(first, last + 1))
            mirrored.update(shapes) if direction & 3 else mirrored.difference_update(shapes)

        def add_frame_operations(frame):
            blocked_ticks = 0
            for operation in frame_operations.get(frame, ()):
                if operation['op'] == 'flip_horses':
                    flip(301, 360, operation['args'][0])
                elif operation['op'] == 'flip_kids':
                    direction, first, *last = operation['args']
                    flip(first, last[0] if last else 262, direction)
                else:
                    result.append(operation)
                    if callbacks_on_redraw and operation['op'] == 'fade':
                        blocked_ticks += fade_ticks(operation['args'][2])
            return blocked_ticks

        # A callback's frame 0 runs before the first frame is drawn.
        add_frame_operations(0)
        while not animation.done:
            redraw = animation.step()
            for opcode, argument in animation.events:
                if opcode == 3 and argument:
                    emit('sound', argument, 1)
                elif opcode == 2:
                    raise ValueError('Scene animation notify requires a callback')
            animation.events.clear()
            if animation.done:
                break
            if callbacks_on_redraw and not redraw:
                emit('wait', animation.interval)
                continue
            rectangles = []
            for rectangle in previous:
                emit('restore', rectangle)
            erase = item.get('erase')
            if erase is not None:
                emit('fill', *erase)
                rectangles.append(erase[1])
            for shape, dx, dy, flags in animation.layers:
                if not shape:
                    continue
                shape_id = next((offset + base % 100000 + shape
                                 for offset in item.get('search', (base - base % 100000,))
                                 if offset + base % 100000 + shape in resources['SHAP']),
                                base + shape)
                data = resources['SHAP'][shape_id]['data']
                _encoding, _stride, width, height = struct.unpack_from('>HhhH', data)
                mirror = 256 if shape in mirrored else 0
                emit('shape', shape_id, x + dx, y + dy, flags | mirror)
                rectangles.append([y + dy, x + dx, y + dy + height, x + dx + width])
            frame += 1
            blocked_ticks = add_frame_operations(frame)
            for rectangle in previous + rectangles:
                emit('copy', rectangle)
            if restore:
                previous = rectangles
            # Maintain already set the deadline for the next script step
            # (16:0454-0464). A blocking callback consumes time before it.
            emit('wait', max(0, animation.interval - blocked_ticks))
    return result


def extract_scene_audio(image, operations, directory, progress=lambda _text: None, *, banked=False, shared_audio=None):
    directory = Path(directory).resolve()
    # Read the bank and game MIDI files in place. Each concurrent
    # scene keeps its outputs private and names its own synth scratch files.
    source = directory / "audio" if shared_audio is None else Path(shared_audio)
    prefix = "" if shared_audio is None else f"{directory.name}."
    banks = {
        0: mohawk_resources(get_data_fork(image, "NISMIDI.dat"))["MIDI"],
        1: mohawk_resources(get_data_fork(image, "NISDIGI.dat"))["snd "],
    }
    native_voices = set(banks[1])
    fallback = mohawk_resources(get_data_fork(image, "DigiSnd.dat"))["snd "]
    banks[1] = {**fallback, **banks[1]}
    manifest_path = directory / "audio/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="ascii"))
    audio = {}
    sounds = {tuple(item["args"]) for item in operations
              if item["op"] == "sound" and not item.get("song")}
    sounds |= {tuple(item["args"][2:]) for item in operations if item["op"] == "sound_after"}
    def names(resource_id, kind):
        key = scene_sound_key(resource_id, kind) if banked else str(resource_id)
        stem = key if banked else f"intro-{resource_id}"
        return key, stem, f"{stem}.wav"

    # Each song is a separate renderer process: render them side by side,
    # each with its own working files.
    with ThreadPoolExecutor(8) as renderers:
        renders = {}
        for resource_id, kind in sorted(sounds):
            if kind == 0:
                _key, stem, filename = names(resource_id, kind)
                (directory / "audio" / f"{stem}.mid").write_bytes(banks[kind][resource_id])
                renders[resource_id, kind] = renderers.submit(
                    render_midi, source, directory / "audio" / f"{stem}.mid", directory / "audio" / filename,
                    work=f"{prefix}{stem}.")
    for resource_id, kind in sorted(sounds):
        progress(f"Preparing intro audio {resource_id}...")
        key, stem, filename = names(resource_id, kind)
        output = directory / "audio" / filename
        data = banks[kind][resource_id]
        markers = {}
        entry = {"file": filename, "priority": 0, "mode": 2,
                 "kind": "midi" if kind == 0 else "pcm", "resource_id": resource_id}
        if kind == 0:
            midi = mido.MidiFile(file=io.BytesIO(data))
            entry.update(source_archive="NISMIDI.dat", duration=midi.length)
            elapsed = 0.0
            for event in midi:
                elapsed += event.time
                if event.type == "cue_marker":
                    markers[event.text.strip()] = elapsed
            duration = renders[resource_id, kind].result()
            entry["playback_duration"] = duration
        else:
            sample = digitized_sound(data)
            pcm = ((np.frombuffer(sample.pcm, dtype=np.uint8).astype(np.int16) - 128) * 64).astype("<i2").tobytes()
            output.write_bytes(Sample(pcm, sample.rate, sample.channels, 2).wav())
            duration = len(sample.pcm) / sample.channels / sample.rate
            entry.update(duration=duration, source_archive=(
                "NISDIGI.dat" if resource_id in native_voices else "DigiSnd.dat"))
        audio[key] = {"duration": duration, "markers": markers, "kind": kind}
        manifest.setdefault('scene_cues' if banked else 'cues', {})[key] = entry
    for cue in sorted({item["args"][0] for item in operations if item.get("song")}):
        # A game song (MIDISnd 9752 + cue), prepared by the audio import.
        elapsed, markers = 0.0, {}
        for event in mido.MidiFile(source / f"cue-{cue}.mid"):
            elapsed += event.time
            if event.type == "cue_marker":
                markers[event.text.strip()] = elapsed
        audio[str(cue)] = {"duration": manifest["cues"][str(cue)]["duration"], "markers": markers, "kind": 0}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="ascii")
    (directory / "audio/playback.mid").unlink(missing_ok=True)
    return audio


def extract_intro(image, program, nis, directory, progress=lambda _text: None, *, shared_audio=None):
    directory = Path(directory)
    operations = recover_scenes(program, nis)
    audio = extract_scene_audio(image, operations, directory, progress, shared_audio=shared_audio)
    a5 = expand_a5_data(parse_resource_fork(program))
    title_rects = [list(struct.unpack_from(">4h", a5, len(a5) - offset)) for offset in (0x22f4, 0x22ec)]
    result = {"schema": 1, "operations": operations, "audio": audio, "title_rects": title_rects}
    pattern = extract_dissolve(image)
    if pattern is not None:
        result["dissolve"] = pattern
    (directory / "intro.json").write_text(json.dumps(result, indent=2) + "\n", encoding="ascii")


def extract_ending(image, program, nis, directory, progress=lambda _text: None, *, shared_audio=None):
    """CheckPlayNIS selects NIS 9 for the level 1 -> 2 transition."""
    directory = Path(directory)
    operations = voyage_operations(recover_scenes(program, nis, entries=(0x0cf2,)))
    audio = extract_scene_audio(image, operations, directory, progress, shared_audio=shared_audio)
    result = {"schema": 1, "operations": operations, "audio": audio}
    (directory / "ending.json").write_text(json.dumps(result, indent=2) + "\n", encoding="ascii")


def extract_discovery(image, program, nis, directory, progress=lambda _text: None, *, shared_audio=None):
    """CheckPlayNIS selects Discovery (NIS 10) when leaving level 3."""
    directory = Path(directory)
    operations = expand_animations(recover_scenes(program, nis, entries=(0x1a76,)), nis)
    audio = extract_scene_audio(image, operations, directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'operations': operations, 'audio': audio}
    (directory / 'discovery.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


# NISCarpet (NIS 1, CheckPlayNIS(5, 6)) opens these files (A5 file records)
# over NIS.rsrc; the scene program shows their resources as id + offset.
CARPET_FILES = {0x26ce: ('TNIS1.rsrc', 100000), 0x26c8: ('TNIS2.rsrc', 200000),
                0x26c2: ('TNIS3.rsrc', 300000), 0x470c: ('Ruins.rsrc', 400000),
                0x4712: ('Caverns.rsrc', 500000)}
CARPET_CALLBACKS = {0xe7a: ('carpet1', 0x19c2), 0xe82: ('carpet2', 0x1a44)}


def carpet_resources(nis, files):
    """NIS.rsrc plus each carpet file's resources at its id offset."""
    merged = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for name, offset in CARPET_FILES.values():
        for kind, items in parse_resource_fork(files[name]).items():
            merged.setdefault(kind, {}).update({offset + key: value for key, value in items.items()})
    return merged


def recover_carpet(program, nis, files):
    """NISCarpet 15:1630 (the 15:07c8 dispatcher's NIS 1) and its callbacks.

    TransFunc1 15:19c2 shows the drawn screen on frame 1, then waits for music
    cue 97 and fades in the current palette on frame 2; TransFunc3 15:1a44
    waits for cue 99 on frame 1. Their fade reads the palette the coordinator
    last loaded (a5-0x2450), so each animation gets its own copy.
    """
    parsed = {record: (offset, parse_resource_fork(files[name]))
              for record, (name, offset) in CARPET_FILES.items()}
    names = {offset: name for offset, (name, _entry) in CARPET_CALLBACKS.items()}
    operations = recover_scenes(program, nis, entries=(0x1630,), callbacks=names, files=parsed)
    callbacks, palette = {}, 0
    for item in operations:
        if item['op'] == 'palette' and item['args'][1] & 2:
            palette = item['args'][0]
        if item['op'] == 'animation' and len(item['args']) == 5:
            name = f"{item['args'][4]}:{palette}"
            entry = next(entry for callback, entry in CARPET_CALLBACKS.values() if callback == item['args'][4])
            frames = {}
            for frame in (1, 2):
                frame_operations = recover_scenes(program, nis, entries=(entry,), arguments=(frame,),
                                                  files=parsed)
                for operation in frame_operations:
                    if operation['op'] == 'fade' and operation['args'][0] == 0:
                        operation['args'][0] = palette
                if frame_operations:
                    frames[frame] = frame_operations
            callbacks[name] = frames
            item['args'][4] = name
    return expand_animations(operations, carpet_resources(nis, files), callbacks)


def extract_carpet(image, program, nis, files, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write the carpet scene shown between levels five and six."""
    directory = Path(directory)
    operations = recover_carpet(program, nis, files)
    audio = extract_scene_audio(image, operations, directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'resource_files': {name: offset for name, offset in CARPET_FILES.values()},
              'operations': operations, 'audio': audio}
    (directory / 'carpet.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


# The vision at the throne (NIS 6, 15:66f4) opens ThroneNIS.rsrc (A5 file
# record -0x26aa) and draws the game's own Kid, Prince and Ruins shapes.
THRONE_FILES = {0x26aa: ('ThroneNIS.rsrc', 600000)}
THRONE_RESIDENT = (('Ruins.rsrc', 400000), ('Kid.rsrc', 700000), ('Prince.rsrc', 800000))
# The Prince at a reference position: native X (207 origin; the collapse
# facing right ends there) and Y, row 2's floor (SetCharFloor 4:31fa).
THRONE_PRINCE = (474, 346)
# Game songs are MIDISnd 9752 + cue (5:4d58).
SONG_BASE, SONG_COUNT = 9752, 301


def throne_resources(nis, files):
    """NIS.rsrc plus the throne scene's and the game's files at their offsets."""
    merged = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for name, offset in (*THRONE_FILES.values(), *THRONE_RESIDENT):
        for kind, items in parse_resource_fork(files[name]).items():
            merged.setdefault(kind, {}).update({offset + key: value for key, value in items.items()})
    return merged


def recover_throne(program, nis, files, facing):
    """NIS 6 for a Prince facing right (native facing 0) or left (-1).

    15:6c66 draws the collapsed Prince (Kid SHAP 25081, mirrored by
    FreeShpInfo when he faces right) at his X/Y and the sword (Prince SHAP
    1011); 15:6efc places the apparition's rectangle at his X. Those calls
    are tagged ``follow`` ('xy' or 'x') against THRONE_PRINCE. 15:6d46 (the
    environment is 4) redraws the throne room from Ruins SHAP 4200-4207.
    The game's level record is supplied at 0x700000: environment 4 at
    +0x2186 and level 8 at +0x218a."""
    x, y = THRONE_PRINCE
    operations = recover_scenes(
        program, nis, entries=(0x66f4,),
        files={record: (offset, parse_resource_fork(files[name]))
               for record, (name, offset) in THRONE_FILES.items()},
        resident=tuple((offset, parse_resource_fork(files[name])) for name, offset in THRONE_RESIDENT),
        a5_words={0x5014: 0x70, 0x5012: 0, 0x50ce: x, 0x50d0: facing, 0x50cc: y},
        memory={0x702186: struct.pack('>h', 4), 0x70218a: struct.pack('>h', 8)},
        inline=(0x6c66, 0x6d46, 0x6e24, 0x6e9e, 0x6efc),
        follow={0x6cc4: 'xy', 0x6ed8: 'x', 0x6862: 'x', 0x684c: 'x'})
    for item in operations:
        if (item['op'] in ('sound', 'wait_sound', 'ensure_sound') and item['args'][1] == 0
                and SONG_BASE <= item['args'][0] < SONG_BASE + SONG_COUNT):
            item['args'][0] -= SONG_BASE
            item['song'] = True
    # The screen before the scene: the game's throne room. The port draws it
    # with the scene's own room redraw (15:6d46-6d2c) and the room palette
    # (Ruins CTBL 3500 at 64 and 3501 at 48, Kid 25004 at 16, Prince 1004
    # at 240); the Macintosh shows the game's last frame.
    start = next(index for index, item in enumerate(operations) if item['pc'] == 0x6d66)
    end = next(index for index, item in enumerate(operations) if item['op'] == 'set_palette')
    # NIS(6)'s common prologue 15:006a-0072 calls InitDissolve(1), before
    # entering 15:66f4. The coordinator alone does not include this setup.
    prelude = [{'op': 'dissolve_area', 'args': [[0, 0, 365, 512]], 'pc': 0x006e}]
    prelude += [{'op': 'set_palette', 'args': [resource, first], 'pc': None}
               for resource, first in ((403500, 64), (403501, 48), (725004, 16), (801004, 240))]
    prelude += [dict(item) for item in operations[start:end]]
    # Below the 365-line picture the game's status line stays; the port
    # shows it black.
    prelude.append({'op': 'fill', 'args': [255, [365, 0, 384, 512]], 'pc': None})
    prelude.append({'op': 'copy', 'args': [[0, 0, 384, 512]], 'pc': None})
    return prelude + operations


def extract_throne(image, program, nis, files, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write the vision at the throne in level eight (both facings)."""
    directory = Path(directory)
    variants = {str(facing): recover_throne(program, nis, files, facing) for facing in (0, -1)}
    audio = extract_scene_audio(image, [item for operations in variants.values() for item in operations],
                                directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'kind': 'throne',
              'resource_files': {name: offset for name, offset in (*THRONE_FILES.values(), *THRONE_RESIDENT)},
              'prince': list(THRONE_PRINCE), 'variants': variants, 'operations': variants['-1'],
              'audio': audio}
    (directory / 'throne.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


# NISTemple (NIS 2, CheckPlayNIS(9, 10)): the ride from level nine to the
# temple. It opens Ruins, Horse and TempleNIS (A5 file records) and animates
# with TransFunc4-8, whose frame 0 calls FlipHorses(1).
TEMPLE_FILES = {0x470c: ('Ruins.rsrc', 400000), 0x26a4: ('Horse.rsrc', 700000),
                0x269e: ('TempleNIS.rsrc', 600000)}
TEMPLE_CALLBACKS = {0xeb2: ('temple4', 0x640a), 0xeba: ('temple5', 0x64ee), 0xec2: ('temple6', 0x656a),
                    0xeca: ('temple7', 0x65ac), 0xed2: ('temple8', 0x65d4)}
TEMPLE_CALLBACK_FRAMES = range(0, 64)


# The game's own Prince.rsrc stays open below them (its SHAP 25360 is the
# horse's last frame), and Kid.rsrc (the Prince of the last shot).
TEMPLE_RESIDENTS = (('Prince.rsrc', 800000), ('Kid.rsrc', 900000))


def temple_resources(nis, files):
    merged = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for name, offset in (*TEMPLE_FILES.values(), *TEMPLE_RESIDENTS):
        for kind, items in parse_resource_fork(files[name]).items():
            merged.setdefault(kind, {}).update({offset + key: value for key, value in items.items()})
    return merged


def recover_temple(program, nis, files):
    """NISTemple 15:5fd4, including its last shot.

    The last shot, DrawRoomFromNIS 2:03d4(10, 22), draws level ten's room 22
    (the temple; the player draws the exported room) and TransFunc8 animates
    the horse and the Prince over it. TransFunc5 can end the gallop early
    at music cue 97 (a5-0x1f6e). The SCRP terminator also ends it normally;
    that does not require waiting for the music cue.
    """
    parsed = {record: (offset, parse_resource_fork(files[name]))
              for record, (name, offset) in TEMPLE_FILES.items()}
    names = {offset: name for offset, (name, _entry) in TEMPLE_CALLBACKS.items()}
    resident = tuple((offset, parse_resource_fork(files[name])) for name, offset in TEMPLE_RESIDENTS)
    operations = recover_scenes(program, nis, entries=(0x5fd4,), callbacks=names, files=parsed,
                                resident=resident, inline=(0x3384,), rect_out=True)
    # 3:51fa opens the environment's file; the room's palette comes with
    # the room (DrawRoomFromNIS 2:047c-048a: CTBL 3500 at 64 for level ten).
    operations = [item for item in operations if item['op'] != 'game_palettes']
    for item in operations:
        if 'search' in item:
            item['search'] = [*item['search'], *(offset for _name, offset in TEMPLE_RESIDENTS)]
    resources = temple_resources(nis, files)
    nis_resources = parse_resource_fork(nis)

    def scene_file_id(item):
        # A callback runs while the scene's files are open: search them
        # like the Resource Manager (last opened first), then NIS, then the
        # game's Prince.rsrc.
        kind = {'palette': 'CTBL', 'shape': 'SHAP'}.get(item['op'])
        if kind is None or item['args'][0] >= 100000 or item['args'][0] in nis_resources.get(kind, {}):
            return item
        for offset in (600000, 700000, 400000, *(offset for _name, offset in TEMPLE_RESIDENTS)):
            if offset + item['args'][0] in resources.get(kind, {}):
                return {**item, 'args': [offset + item['args'][0], *item['args'][1:]]}
        return item

    callbacks = {}
    for name, entry in TEMPLE_CALLBACKS.values():
        frames = {}
        for frame in TEMPLE_CALLBACK_FRAMES:
            frame_operations = recover_scenes(program, nis, entries=(entry,), arguments=(frame,),
                                              files=parsed, resident=resident)
            if frame_operations:
                frames[frame] = [scene_file_id(item) for item in frame_operations]
        callbacks[name] = frames
    return expand_animations(operations, resources, callbacks)


def extract_temple(image, program, nis, files, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write the ride to the temple shown after level nine."""
    directory = Path(directory)
    operations = recover_temple(program, nis, files)
    audio = extract_scene_audio(image, operations, directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'kind': 'temple',
              'resource_files': {name: offset for name, offset in (*TEMPLE_FILES.values(), *TEMPLE_RESIDENTS)},
              'operations': operations, 'audio': audio}
    (directory / 'temple.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


# NIS 3 (CheckPlayNIS(13, 14), the 15:07c8 dispatcher's third entry
# 15:7226, unmapped in the listing): the tower after the temple. It opens
# Horse and TowerNIS (A5 file records -0x26a4/-0x26b6) and animates with
# TransFunc9-11. RestartGame has already opened level fourteen's
# environment: its last shot draws Final.rsrc SHAP 4000/4001 with Final CTBL
# 3500 at 64 and Kid CTBL 25006.
TOWER_FILES = {0x26a4: ('Horse.rsrc', 700000), 0x26b6: ('TowerNIS.rsrc', 1000000)}
TOWER_CALLBACKS = {0xee2: ('tower9', 0x755a), 0xeea: ('tower10', 0x759e), 0xef2: ('tower11', 0x75e2)}
TOWER_RESIDENTS = (('Prince.rsrc', 800000), ('Kid.rsrc', 900000), ('Final.rsrc', 1100000))
TOWER_CALLBACK_FRAMES = range(0, 64)


def tower_resources(nis, files):
    merged = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for name, offset in (*TOWER_FILES.values(), *TOWER_RESIDENTS):
        for kind, items in parse_resource_fork(files[name]).items():
            merged.setdefault(kind, {}).update({offset + key: value for key, value in items.items()})
    return merged


def recover_tower(program, nis, files):
    """NIS 3, 15:7226, with TransFunc9 (song 25009, until cue 97), TransFunc10
    (a fade on frame 2) and TransFunc11 (palettes on frames 40-42)."""
    parsed = {record: (offset, parse_resource_fork(files[name]))
              for record, (name, offset) in TOWER_FILES.items()}
    names = {offset: name for offset, (name, _entry) in TOWER_CALLBACKS.items()}
    resident = tuple((offset, parse_resource_fork(files[name])) for name, offset in TOWER_RESIDENTS)
    operations = recover_scenes(program, nis, entries=(0x7226,), callbacks=names, files=parsed,
                                resident=resident)
    operations = [item for item in operations if item['op'] != 'game_palettes']
    nis_resources = parse_resource_fork(nis)
    # 15:26fc keeps a palette in a5-0x2454 when its flags word has bit 0
    # (index 69 here, not 82): TransFunc10's fade on frame 2 reads it.
    faded, palette = {}, 0
    for item in operations:
        if 'search' in item:
            item['search'] = [*item['search'], *(offset for _name, offset in TOWER_RESIDENTS)]
        if item['op'] == 'palette' and item['args'][1] & 1:
            palette = item['args'][0]
        if item['op'] == 'animation' and len(item['args']) == 5:
            faded[item['args'][4]] = palette

    def scene_file_id(item):
        # A callback runs while the coordinator's files are open: TowerNIS
        # (opened last), Horse, then NIS and the game's files.
        kind = {'palette': 'CTBL', 'shape': 'SHAP'}.get(item['op'])
        if kind is None or item['args'][0] >= 100000 or item['args'][0] in nis_resources.get(kind, {}):
            return item
        for offset in (1000000, 700000, *(offset for _name, offset in TOWER_RESIDENTS)):
            if offset + item['args'][0] in resources.get(kind, {}):
                return {**item, 'args': [offset + item['args'][0], *item['args'][1:]]}
        return item

    resources = tower_resources(nis, files)
    callbacks = {}
    for name, entry in TOWER_CALLBACKS.values():
        frames = {}
        for frame in TOWER_CALLBACK_FRAMES:
            frame_operations = recover_scenes(program, nis, entries=(entry,), arguments=(frame,),
                                              files=parsed, resident=resident)
            for operation in frame_operations:
                if operation['op'] == 'fade':
                    operation['args'][0] = faded.get(name, operation['args'][0])
            if frame_operations:
                frames[frame] = [scene_file_id(item) for item in frame_operations]
        callbacks[name] = frames
    return expand_animations(operations, resources, callbacks)


def extract_tower(image, program, nis, files, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write the tower scene shown after level thirteen."""
    directory = Path(directory)
    operations = recover_tower(program, nis, files)
    audio = extract_scene_audio(image, operations, directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'kind': 'tower',
              'resource_files': {name: offset for name, offset in (*TOWER_FILES.values(), *TOWER_RESIDENTS)},
              'operations': operations, 'audio': audio}
    (directory / 'tower.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


def recover_final_spell(program, nis, happy):
    """NIS 5 (15:0880), called from CODE 9:071a on final room 2.

    Happy.rsrc is the resource file's original name; the scene callback is
    TransFuncJaffarMagic (15:09fa). Its name alone does not identify the scene.
    """
    offset = 1000000
    opened = {0x26b0: (offset, parse_resource_fork(happy))}
    resources = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for kind, items in opened[0x26b0][1].items():
        resources.setdefault(kind, {}).update({offset + key: value for key, value in items.items()})
    operations = recover_scenes(program, nis, entries=(0x0880,), files=opened,
                                callbacks={0xf12: 'jaffar_magic'})
    palette = next(item['args'][0] for item in operations if item['op'] == 'palette')
    animation = next(item for item in operations if item['op'] == 'animation')
    base, index = animation['args'][:2]
    header = resources['ANI '][base + index]['data']
    layers, script_id = struct.unpack_from('>2h', header, 8)
    script = ScriptAnimation(resources['SCRP'][offset + script_id]['data'], layers)
    frames = 0
    while not script.done:
        script.step()
        frames += 1
    callbacks = {}
    for frame in range(frames + 1):
        items = recover_scenes(program, nis, entries=(0x09fa,), arguments=(frame,), files=opened)
        for item in items:
            # 15:08a0 stores the selected CTBL at a5-0x2454; isolated frame
            # probes otherwise see the harness's empty palette pointer.
            if item['op'] == 'fade' and item['args'][0] == 0:
                item['args'][0] = palette
        if items:
            callbacks[frame] = items
    operations = expand_animations(operations, resources, {'jaffar_magic': callbacks},
                                   callbacks_on_redraw=True)
    # The scene returns to native room 4, whose CUST enter hook (CODE
    # 9:1ab4-1b06) erases the screen and waits on sound 30500, started near
    # the scene's end (15:0afc-0b08): the black screen stays until it ends.
    operations.append({'op': 'wait_sound', 'args': [30500, 1], 'pc': 0x1afe, 'code': 9})
    return operations


def extract_final_spell(image, program, nis, happy, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write the Jaffar spell scene without changing the gameplay trigger."""
    directory = Path(directory)
    operations = recover_final_spell(program, nis, happy)
    audio = extract_scene_audio(image, operations, directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'kind': 'final_spell', 'timing': FINAL_SPELL_TIMING,
              'resource_files': {'Happy.rsrc': 1000000},
              'operations': operations, 'audio': audio}
    (directory / 'final_spell.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


# HappyEnding (NIS 11, 15:3c76) keeps Happy.rsrc open (A5 file record
# -0x26b0). PlayTheAnimation calls TransFuncSetCTABframe1 (15:09c0, A5
# jump-table offset 0xf0a) for the victory bedroom and HappyFunc (15:411a,
# offset 0xeaa) for the long epilogue animation.
HAPPY_OFFSET = 1000000
HAPPY_FILES = {0x26b0: ('Happy.rsrc', HAPPY_OFFSET)}
HAPPY_CALLBACKS = {0xf0a: ('bedroom', 0x09c0), 0xeaa: ('happy', 0x411a)}
# The HappyFunc state a per-frame probe must not see: no frame offset
# (a5-0x2340), a pending dialog delay (a5-0x2344) and a digitized voice
# playing (a5-0x1f7c), so only the frame switch 15:4124-4414 emits.
HAPPY_FRAME_STATE = {0x2340: 0, 0x2342: 0, 0x2344: 1, 0x1f6e: 0, 0x1f7c: 1}


def happy_resources(nis, happy):
    merged = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for kind, items in parse_resource_fork(happy).items():
        merged.setdefault(kind, {}).update({HAPPY_OFFSET + key: value for key, value in items.items()})
    return merged


def recover_happy(program, nis, happy):
    """NIS 11 (the 15:00fa dispatcher's HappyEnding 15:3c76), the epilogue
    after Jaffar's defeat. Returns the scene program and HappyFunc's frame
    switch as {frame: operations}.

    The coordinator first runs 15:44e2, the victory bedroom (ANI 31001 with
    TransFuncSetCTABframe1), then the Princess, the text panels and ANI
    30004 with HappyFunc. HappyFunc's persistent state (its frame offset at
    a5-0x2340, the dialog index/delay at a5-0x2342/-0x2344, the playing
    voice a5-0x1f7c and music cue a5-0x1f6e) depends on the sound
    playback, so the animation's frames carry `happy_frame` steps that the
    player resolves against this table (pop2.intro.IntroPlayer)."""
    parsed = {record: (offset, parse_resource_fork(happy)) for record, (_name, offset) in HAPPY_FILES.items()}
    names = {offset: name for offset, (name, _entry) in HAPPY_CALLBACKS.items()}
    operations = recover_scenes(program, nis, entries=(0x3c76,), files=parsed, inline=(0x44e2,),
                                callbacks=names)
    resources = happy_resources(nis, happy)
    happy_ids = {kind: set(items) for kind, items in parse_resource_fork(happy).items()}

    def scene_file_id(item):
        # The callbacks run while Happy.rsrc is open: it is searched first.
        kind = {'palette': 'CTBL', 'shape': 'SHAP'}.get(item['op'])
        if kind is None or item['args'][0] >= HAPPY_OFFSET or item['args'][0] not in happy_ids.get(kind, ()):
            return item
        return {**item, 'args': [HAPPY_OFFSET + item['args'][0], *item['args'][1:]]}

    frames = {}
    for item in operations:
        if item['op'] == 'animation' and len(item['args']) == 5:
            base, index = item['args'][:2]
            layers, script_id = struct.unpack_from('>2h', resources['ANI '][base + index]['data'], 8)
            script = ScriptAnimation(resources['SCRP'][base - base % 100000 + script_id]['data'], layers)
            count = 0
            while not script.done:
                if script.step() and not script.done:
                    count += 1
            frames[item['args'][4]] = count
    bedroom = {}
    for frame in range(frames['bedroom'] + 1):
        items = recover_scenes(program, nis, entries=(0x09c0,), arguments=(frame,), files=parsed)
        if items:
            bedroom[frame] = [scene_file_id(entry) for entry in items]
    table = {}
    for frame in range(frames['happy'] + 1):
        items = [scene_file_id(entry) for entry in recover_scenes(
            program, nis, entries=(0x411a,), arguments=(frame,), files=parsed, a5_words=HAPPY_FRAME_STATE)
            # 15:447e-4496 SoundIdOn ends the animation instead (`happy_after`).
            if entry['pc'] != 0x448c]
        if items:
            table[frame] = items
    steps = {frame: [{'op': 'happy_frame', 'args': [frame], 'pc': 0x411a}] for frame in range(frames['happy'] + 1)}
    operations = expand_animations(operations, resources, {'bedroom': bedroom, 'happy': steps},
                                   callbacks_on_redraw=True)
    # The end of HappyFunc's animation, where its -1 result leaves it.
    last = max(index for index, item in enumerate(operations) if item['pc'] == 0x40ae)
    operations.insert(last + 1, {'op': 'happy_end', 'args': [], 'pc': 0x40ae})
    return operations, table


def extract_happy(image, program, nis, happy, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write NIS 11, the epilogue after the final victory."""
    directory = Path(directory)
    operations, table = recover_happy(program, nis, happy)
    sounds = [*operations, *(item for items in table.values() for item in items),
              # HappyDialog's voices (15:4434-443e): 30004 + line, digitized.
              *({'op': 'sound', 'args': [30004 + line, 1]} for line in range(5))]
    audio = extract_scene_audio(image, sounds, directory, progress, banked=True, shared_audio=shared_audio)
    result = {'schema': 1, 'kind': 'happy',
              'resource_files': {'Happy.rsrc': HAPPY_OFFSET},
              'operations': operations, 'happy_frames': {str(frame): items for frame, items in table.items()},
              'audio': audio}
    (directory / 'happy.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')


TREE_VARIANTS = range(1, 10)


def tree_resources(nis, nistree):
    """Overlay NISTree's SHAP/CTBL/ANI/SCRP on NIS; TEXT 26000 stays in NIS."""
    merged = {kind: dict(items) for kind, items in parse_resource_fork(nis).items()}
    for kind, items in parse_resource_fork(nistree).items():
        overlap = set(merged.get(kind, {})) & set(items)
        if overlap:
            raise ValueError(f"NISTree {kind} resources collide with NIS: {sorted(overlap)}")
        merged.setdefault(kind, {}).update(items)
    return merged


def recover_tree(program, resources, variant):
    """TreeCheck 15:0568 for one variant (NIS 12..20 -> 1..9, 15:0102).

    TreeFunc 15:04d0 runs from PlayTheAnimation with the displayed frame
    number. Only frame 2 does work, reading the variant from a5-0x245c."""
    a5_words = {0x245c: variant}
    callback = recover_scenes(program, resources, entries=(0x04d0,), arguments=(2,),
                              a5_words=a5_words)
    operations = recover_scenes(program, resources, entries=(0x0568,), arguments=(variant,),
                                a5_words=a5_words, callbacks={0xf02: 'tree'})
    return expand_animations(operations, resources, {'tree': {2: callback}})


def extract_trees(image, program, nis, nistree, directory, progress=lambda _text: None, *, shared_audio=None):
    """Write the nine native tree scenes as portable scene programs."""
    directory = Path(directory)
    resources = tree_resources(nis, nistree)
    for variant in TREE_VARIANTS:
        progress(f'Preparing tree scene {variant}...')
        operations = recover_tree(program, resources, variant)
        audio = extract_scene_audio(image, operations, directory, progress, banked=True, shared_audio=shared_audio)
        result = {'schema': 1, 'operations': operations, 'audio': audio}
        (directory / f'tree-{variant}.json').write_text(json.dumps(result, indent=2) + '\n',
                                                         encoding='ascii')
