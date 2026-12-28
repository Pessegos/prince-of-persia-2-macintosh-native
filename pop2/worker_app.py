"""Headless import/cache dispatch for the signed bundled Python interpreter."""

import json
import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['--import-assets']:
        from tools.extract_assets import main as extract

        sys.argv = [sys.argv[0], *argv[1:]]
        extract()
    elif len(argv) == 2 and argv[0] == '--check-assets':
        from pop2.asset_import import report_missing

        report_missing(argv[1])
    elif argv[:1] == ['--prepare-dos-music']:   # the Sound page's MT-32 music
        from tools.extract_dos_audio import main as prepare

        sys.exit(prepare(argv[1:]))
    elif argv[:1] == ['--warm-map-cache']:   # the covers too (warm_preview_caches)
        from pop2.preview_cache import warm_preview_caches

        warm_preview_caches()
    elif argv == ['--smoke-runtime']:
        from importlib import import_module
        from pop2.paths import PROJECT_DIR

        for module in ('PIL.Image', 'pygame.mixer', 'numpy', 'mido', 'unicorn'):
            import_module(module)
        print(json.dumps(dict(project=str(PROJECT_DIR), python=sys.version,
                              executable=sys.executable)), flush=True)
    elif argv == ['--smoke-pool']:
        from concurrent.futures import ProcessPoolExecutor
        import os
        from tools.workers import watch_parent

        with ProcessPoolExecutor(2, initializer=watch_parent) as pool:
            children = [future.result() for future in (pool.submit(os.getpid) for _ in range(4))]
        if not children or os.getpid() in children:
            raise RuntimeError('Signed runtime worker pool did not spawn')
        print(json.dumps(dict(worker_processes=len(set(children)))), flush=True)
    elif argv == ['--smoke-native']:
        from unicorn import Uc, UC_ARCH_M68K, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
        from unicorn.m68k_const import UC_CPU_M68K_M68020

        machine = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN)
        machine.ctl_set_cpu_model(UC_CPU_M68K_M68020)
        machine.mem_map(0x1000, 0x1000)
        machine.mem_write(0x1000, bytes.fromhex('4e714e71'))
        calls = []

        def stop(cpu, address, size, user):
            calls.append(address)
            cpu.emu_stop()

        machine.hook_add(UC_HOOK_CODE, stop)
        machine.emu_start(0x1000, 0x1004)
        if calls != [0x1000]:
            raise RuntimeError('Signed runtime native callback/stop failed')

        # The Macintosh test uses Unicorn's generic CPU. The DOS music
        # drivers also need the lazily imported 16-bit x86 port hooks.
        from unicorn import UC_ARCH_X86, UC_HOOK_INSN, UC_MODE_16
        from unicorn.x86_const import UC_X86_INS_OUT

        dos = Uc(UC_ARCH_X86, UC_MODE_16)
        dos.mem_map(0x1000, 0x1000)
        dos.mem_write(0x1000, bytes.fromhex('ba8803 b020 ee'))  # DX=388h, AL=20h, OUT DX,AL
        writes = []

        def output(cpu, port, size, value, user):
            writes.append((port, size, value))

        dos.hook_add(UC_HOOK_INSN, output, None, 1, 0, UC_X86_INS_OUT)
        dos.emu_start(0x1000, 0x1006, count=3)
        if writes != [(0x388, 1, 0x20)]:
            raise RuntimeError('DOS sound driver port callback failed')
        print(json.dumps(dict(native_callback=True, dos_audio=True)), flush=True)
    else:
        raise SystemExit('Unknown import/cache worker mode')
