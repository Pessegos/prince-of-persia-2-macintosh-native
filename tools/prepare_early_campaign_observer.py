"""Observe a normal New Game in the preserved Macintosh executable."""

import argparse
from pathlib import Path

from tools.prepare_final_palace_observer import prepare, replace_once
from tools.prepare_flame_campaign_observer import TRANSITION
from tools.prepare_temple_route_observer import observer_source


VOYAGE_PANELS = r'''
	if (phase==2 && code15 && pc >= code15+0x0d00 && pc <= code15+0x1600) {
		static int panel=24000;
		unsigned site=pc-code15;
		switch (site) {
			/* The next instruction after each copy or text call. */
			case 0x0dce: case 0x0e38: case 0x0eb2: case 0x0ebc:
			case 0x0f1e: case 0x0f6c: case 0x0f8c: case 0x1042:
			case 0x10a8: case 0x110e: case 0x1132: case 0x120c:
			case 0x12a4: case 0x1300: case 0x1374: case 0x13de:
			case 0x1474: case 0x1532: case 0x1588: case 0x15d2:
				fprintf(log,"voyage_panel %d pc=%04x tick=%lu\n",panel,site,
					(unsigned long)get_long(0x16a));
				CapturePalaceVideo(panel++);
				fflush(log);
				break;
			case 0x1096: case 0x10f0:
				fprintf(log,"voyage_thunder pc=%04x tick=%lu voice=%d\n",site,
					(unsigned long)get_long(0x16a),(short)get_word(app-0x1f7c));
				break;
		}
	}
'''


def new_game_observer(capture, seed=None, retry_at=None, story_video=False, last_level=1):
    code = observer_source(1, health=3, pose=43, capture=capture)
    code = replace_once(code, '\n\tfputs(" prince",log);', r'''
	if (get_word(app-0x4fd2)==1)
		fprintf(log," glass_phase=%d glass_active=%d",
			(short)get_word(app-0x4498), (short)get_word(app-0x44a0));
	if (get_word(app-0x4fd2)==2)
		fprintf(log," desert_symbol=%d desert_marked=%d desert_contact=%d desert_failed=%d",
			(short)get_word(app-0x3464), (short)get_word(app-0x3462),
			(short)get_word(app-0x33e0), (short)get_word(app-0x3460));
	fprintf(log," level=%d",(short)get_word(app-0x4fd2));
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
    if story_video:
        code = replace_once(code, 'if (nis == 11) phase=2;', 'if (nis == 9) phase=2;')
        code = replace_once(code, '\tstatic int bedroom = 0;\n', '')
        # Reserve a separate range from the gameplay tape for the voyage.
        start = code.index('\tif (code15 && pc == code15+0x454c)')
        code = (code[:start] + TRANSITION.replace('sceneFrame = 1000', 'sceneFrame = 20000')
                + VOYAGE_PANELS + '}\n')
    if retry_at is not None:
        code = replace_once(code, '\tstatic int requested = 0;',
                            '\tstatic int requested = 0;\n\tstatic int retrySent = 0;')
        anchor = '\t\t} else if (!requested && !lastKey'
        code = replace_once(code, anchor, r'''
		} else if (frame >= RETRY_AT && !retrySent && !lastKey && !get_word(app-0x50b4)) {
			retrySent=1;
			lastKey=MKC_Space;
			keyDownAt=dt;
			PalaceBootKey(MKC_Space, trueblnr);
			fprintf(log,"retry_key after=%d tick=%lu\n",frame,(unsigned long)dt);
			fflush(log);
'''.lstrip('\n').replace('RETRY_AT', str(retry_at)) + anchor)
    code = replace_once(code, '\tstatic int phase = 0;',
                        '\tstatic int phase = 0;\n\tstatic int level = 1;\n\tstatic int tapeStart = 0;')
    code = replace_once(code, 'pc == code2+0x6100 && get_word(app-0x4fd2) == 1',
                        'pc == code2+0x6100 && get_word(app-0x4fd2) == level')
    code = replace_once(code, 'if (frame >= length) exit(0);', 'if (frame-tapeStart >= length) exit(0);')
    code = replace_once(code, 'mask = frame < length ? tape[frame] : 0;', 'mask = tape[frame-tapeStart];')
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
	if (pc == code2+0x6100 && get_word(app-0x4fd2)==level+1) {
		FILE *input;
		char name[24];
		int keymask;
		++level;
		++frame;
		fprintf(log,"entered level %d\n",level);
		PalaceState(log,app,frame,0);
		CapturePalaceVideo(frame);
		if (level > LAST_LEVEL) exit(0);
		phase=1;
		tapeStart=frame+1;
		snprintf(name,sizeof(name),"tape-%02d.txt",level);
		input=fopen(name,"r");
		if (!input) exit(2);
		length=0;
		while (length < sizeof(tape) && fscanf(input,"%d",&keymask)==1) {
			if (keymask<0 || keymask>63) exit(2);
			tape[length++]=keymask;
		}
		fclose(input);
		if (!length) exit(2);
	}
'''.replace('LAST_LEVEL', str(last_level)))
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    parser.add_argument('--capture', type=int, nargs=2, default=(0, 0), metavar=('FIRST', 'LAST'),
                        help='inclusive video and drawing-trace range')
    parser.add_argument('--seed', type=int, help='supply a captured gameplay seed at the first key sample')
    parser.add_argument('--retry-at', type=int, help='press Space after this update if the Prince is dead')
    parser.add_argument('--story-video', action='store_true', help='capture the voyage image copies')
    parser.add_argument('--last-level', type=int, choices=range(1, 10), default=1,
                        help='continue through this level, using tape-NN.txt after each handoff')
    args = parser.parse_args()
    if not 0 <= args.capture[0] <= args.capture[1] < 16000:
        parser.error('--capture must be an ascending range of tape updates')
    if args.seed is not None and not 0 < args.seed < 2**31 - 1:
        parser.error('--seed must be a positive QuickDraw seed below 2147483647')
    if args.retry_at is not None and not 0 <= args.retry_at < 16000:
        parser.error('--retry-at must be an update in the tape')
    prepare(args.source, args.destination,
            cpu_observer=new_game_observer(args.capture, args.seed, args.retry_at, args.story_video,
                                          args.last_level),
            capture_audio=True, mute_audio=True)


if __name__ == '__main__':
    main()
