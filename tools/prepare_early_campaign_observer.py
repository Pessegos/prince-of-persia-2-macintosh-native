"""Observe a normal New Game in the preserved Macintosh executable."""

import argparse
from pathlib import Path

from tools.prepare_final_palace_observer import prepare, replace_once
from tools.prepare_temple_route_observer import observer_source


def new_game_observer(capture, seed=None):
    code = observer_source(1, health=3, pose=43, capture=capture)
    code = replace_once(code, '\n\tfputs(" prince",log);', r'''
	if (get_word(app-0x4fd2)==1)
		fprintf(log," glass_phase=%d glass_active=%d curtain_phase=%d",
			(short)get_word(app-0x4498), (short)get_word(app-0x44a0),
			(short)get_word(app-0x4818));
	fputs(" prince",log);''')
    start = code.index('\tif (pc == code2+0x6100 && !requested')
    stop = code.index('\tif (phase<=0)', start)
    # Keep the original application mode and new-game setup, including the
    # window sequence, health, checkpoint, and both random streams.
    code = code[:start] + r'''
	if (!requested && pc == code2+0x6100 &&
			get_word(app-0x4fd2)==1 && (short)get_word(app-0x5000)==-1) {
		requested=phase=1;
		fputs("ordinary New Game, level 1\n",log);
		fflush(log);
	}
''' + code[stop:]
    code = replace_once(code, '\n\t\t\tput_long(app-0x18fc,1);', '' if seed is None else
                        f'\n\t\t\tput_long(app-0x18fc,{seed}UL);'
                        f'\n\t\t\tfputs("supplied gameplay seed {seed} at entry\\n", log);')
    code = replace_once(code, '\n\t\t\tput_long(0x156,1);', '')
    code = replace_once(code, '\n\t\tif (get_word(app-0x4f92) == 2) exit(0);', '')
    code = replace_once(code, '\tif (phase<=0) return;', r'''
	if (get_word(app-0x4fd2)==1 && get_word(app+0x1f82)==0x4ef9) {
		CPTR code23=get_long(app+0x1f84)-0x0c84;
		if (pc == code23+0x0cf2)
			fprintf(log,"curtain frame=%d shape=%d\n",frame,3588+(short)m68k_dreg(3));
		if (pc == code23+0x1436)
			fprintf(log,"glass frame=%d shape=%d point=%d,%d\n",frame,
				3500+(short)m68k_dreg(3), (short)get_word(app-0x34c4),
				(short)get_word(app-0x34c2));
	}
	if (phase<=0) return;
	/* Draw the real level-two entry, after the campaign handoff. */
	if (get_word(app-0x4fd2)==2 && pc == code2+0x6100) {
		fputs("entered level 2\n",log);
		PalaceState(log,app,frame+1,0);
		CapturePalaceVideo(frame+1);
		exit(0);
	}
''')
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    parser.add_argument('--capture', type=int, nargs=2, default=(0, 0), metavar=('FIRST', 'LAST'),
                        help='inclusive video and drawing-trace range')
    parser.add_argument('--seed', type=int, help='supply a captured gameplay seed at the first key sample')
    args = parser.parse_args()
    if not 0 <= args.capture[0] <= args.capture[1] < 16000:
        parser.error('--capture must be an ascending range of tape updates')
    if args.seed is not None and not 0 < args.seed < 2**31 - 1:
        parser.error('--seed must be a positive QuickDraw seed below 2147483647')
    prepare(args.source, args.destination, cpu_observer=new_game_observer(args.capture, args.seed),
            capture_audio=True, mute_audio=True)


if __name__ == '__main__':
    main()
