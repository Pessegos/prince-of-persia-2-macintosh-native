"""Build a System 7 observer for a bounded replay from a level initializer."""

import argparse
from pathlib import Path

from tools.prepare_final_palace_observer import prepare, replace_once
from tools.prepare_temple_altar_observer import observer_source as altar_observer


TERRAIN_TRACE = r'''
	if (frame >= FIRST && frame <= LAST && (
		pc == code2+0x6376 || pc == code2+0x6396 || pc == code2+0x639a ||
		pc == code2+0x639e || pc == code2+0x63a2 || pc == code2+0x63a6 ||
		(code6 && (pc == code6+0x4918 || pc == code6+0x4c0e)))) {
		int i;
		fprintf(log,"terrain frame=%d site=%d:%04lx d5=%d rectangle",frame,
			(pc >= code2+0x6376 && pc <= code2+0x63a6) ? 2 : 6,
			(unsigned long)((pc >= code2+0x6376 && pc <= code2+0x63a6) ? pc-code2 : pc-code6),
			(short)m68k_dreg(5));
		for (i=0;i<4;++i) fprintf(log," %d",(short)get_word(app-0x3576+i*2));
		fputs(" working",log);
		PalaceActor(log,app-0x5056);
		fputc('\n',log);
		fflush(log);
	}
	if (code4 && frame >= FIRST && frame <= LAST && (
		pc == code4+0x613c || pc == code4+0x6164 || pc == code4+0x616e ||
		pc == code4+0x619c || pc == code4+0x61b2 || pc == code4+0x61e6)) {
		int cell = (short)get_word(app-0x34a8);
		fprintf(log,"gate frame=%d site=4:%04lx room=%d column=%d fg=%04x d0=%d",frame,
			(unsigned long)(pc-code4),(short)get_word(app-0x34aa),cell,
			(unsigned)get_word(app-0x34ae)&0xffff,(short)m68k_dreg(0));
		if (cell >= 0 && cell < 10)
			fprintf(log," current=%04x previous=%04x",
				(unsigned)get_word(app - 0x354a + cell * 2)&0xffff,
				(unsigned)get_word(app - 0x355e + cell * 2)&0xffff);
		fputs(" working",log);
		PalaceActor(log,app-0x5056);
		fputc('\n',log);
		fflush(log);
	}
'''


BIRDHEAD_FIXTURE = r'''
	if (frame >= 0 && !supplied && pc == code2+0x64dc &&
			get_word(app-0x504e)==2 && get_word(app-0x5040)==10) {
		CPTR guard=app-0x5056;
		put_word(guard+2,0);
		put_word(guard+4,416);
		put_word(guard+6,226);
		put_word(guard+10,172);
		put_word(guard+14,2);
		put_word(guard+18,0);
		put_word(guard+20,0);
		put_word(guard+26,0);
		put_word(guard+30,2);
		put_word(guard+36,0);
		put_word(guard+38,82);
		put_word(guard+40,82);
		supplied=1;
		fputs("Supplied SEQS 82 at cursor 0 in the real room-10 guard slot\n",log);
	}
'''


def observer_source(level, health, pose, capture, *, birdhead_fall=False, seed_at=None):
    code = altar_observer()
    if birdhead_fall:
        code = replace_once(code, '10, -1, 625, 226', '10, -1, 496, 226')
        code = replace_once(code, '4, 0, 0, -1, 1, 12', '10, 0, 0, -1, 12, 12')
        code = replace_once(code, 'placed above the chasm in native room 4', 'placed on ledge in room 10')
        code = replace_once(code, 'static int drew = 0;', 'static int drew = 0;\n\tstatic int supplied = 0;')
        before_render = '\n\tif (frame >= 0 && (pc == code2+0x6170'
        code = replace_once(code, before_render, BIRDHEAD_FIXTURE + before_render)
    else:
        start = code.index('LOCALPROC PlaceAltar(')
        stop = code.index('LOCALPROC PalaceActor(', start)
        code = code[:start] + code[stop:]
        code = replace_once(code, '\t\tPlaceAltar(app);\n', '')
        code = replace_once(code, 'placed above the chasm in native room 4', f'using original level {level} entry')
    code = replace_once(code, '0x4f92, 13', f'0x4f92, {level}')
    code = replace_once(code, 'request level 13', f'request level {level}')
    for site in ('0x5c16', '0x5f9e'):
        anchor = f'code2+{site} && get_word(get_long(app-0x5014)+0x218a)=='
        code = replace_once(code, anchor + '13', anchor + str(level))
    code = replace_once(code, 'get_word(app-0x4fd2) == 13', f'get_word(app-0x4fd2) == {level}')
    code = replace_once(code, 'put_word(app-0x4f98,12);', f'put_word(app-0x4f98,{health});')
    code = replace_once(code, 'room=4; room<=4;', 'room=get_word(app-0x4fc2); room==get_word(app-0x4fc2);')
    code = replace_once(code, 'CPTR map = get_long(app-0x5014);',
                        'CPTR map = get_long(app-0x5014);\n'
                        '\tCPTR checkpoint = get_long(app-0x5018);')
    code = replace_once(code, '\n\tfor (i=0;i<30;++i) {',
                        '\n\tfprintf(log," checkpoint=%d",checkpoint ? (short)get_word(checkpoint+4) : 0);'
                        '\n\tfor (i=0;i<30;++i) {')
    code = replace_once(code, 'static unsigned char tape[1200]', 'static unsigned char tape[16000]')
    code = replace_once(code, '\t\tif (get_word(item+24)<4075 || get_word(item+24)>4091) return;',
                        '\t\tCPTR front = get_long(app-0x4ca6);\n'
                        '\t\tif (item < front || item >= front+38*get_word(app-0x482c)) return;')
    code = replace_once(code, '\t\tif (frame < 0) {',
                        f'\t\tif (frame < 0) {{\n\t\t\tif (get_word(app-0x50c8) != {pose}) return;')
    if seed_at is not None:
        update, seed = seed_at
        advance = '\t\t++frame;'
        code = replace_once(code, advance, advance
                            + f'\n\t\tif (frame == {update}) {{'
                            + f' put_long(app-0x18fc,{seed}UL);'
                            + f' fputs("supplied game seed {seed} at update {update}\\n", log); }}')
    capture_first, capture_last = capture
    span = f'frame >= {capture_first} && frame <= {capture_last}'
    code = replace_once(code, '\n\tif (code6 && frame >= 155',
                        TERRAIN_TRACE.replace('FIRST', str(capture_first)).replace('LAST', str(capture_last))
                        + '\n\tif (code6 && frame >= 155')
    code = replace_once(code, '(frame >= 195 && frame <= 209)', f'({span})')
    code = replace_once(code, '\t\tCapturePalaceVideo(frame);',
                        f'\t\tif ({span}) CapturePalaceVideo(frame);\n'
                        f'\t\tif (get_word(app-0x4f92) == {level + 1}) exit(0);')
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('level', type=int, choices=range(3, 14))
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    parser.add_argument('--health', type=int, default=12)
    parser.add_argument('--pose', type=int, default=15, help='entry pose immediately before the first key sample')
    parser.add_argument('--capture', type=int, nargs=2, default=(0, 0), metavar=('FIRST', 'LAST'),
                        help='inclusive video capture range within the traced tape')
    parser.add_argument('--audio', action='store_true', help='record native audio events and mono PCM')
    parser.add_argument('--mute-audio', action='store_true', help='mute the host device after recording guest PCM')
    parser.add_argument('--birdhead-fall', action='store_true', help='stage the level-10 room-10 post-hit fall')
    parser.add_argument('--seed-at', type=int, nargs=2, metavar=('UPDATE', 'SEED'),
                        help='align a later native game RNG state for a bounded comparison')
    args = parser.parse_args()
    if not 1 <= args.health <= 12 or not 0 <= args.capture[0] <= args.capture[1] < 16000:
        parser.error('health must be 1–12 and capture must be an ascending range of tape updates')
    if args.birdhead_fall and (args.level, args.health, args.pose) != (10, 12, 15):
        parser.error('The room-10 Birdhead fixture uses level 10, health 12 and entry pose 15')
    if args.seed_at is not None and not (0 <= args.seed_at[0] < 16000 and 0 <= args.seed_at[1] < 2**31):
        parser.error('--seed-at requires an update in the tape and a nonnegative signed 32-bit seed')
    prepare(args.source, args.destination, cpu_observer=observer_source(
        args.level, args.health, args.pose, args.capture, birdhead_fall=args.birdhead_fall,
        seed_at=args.seed_at),
        capture_audio=args.audio, mute_audio=args.mute_audio)


if __name__ == '__main__':
    main()
