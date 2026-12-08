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


MANUAL_MOUSE = r'''
void CampaignMouse(ui4r x, ui4r y, blnr down);
void CampaignMouse(ui4r x, ui4r y, blnr down)
{
	MyMousePositionSet(x,y);
	MyMouseButtonSet(down);
}
'''


MANUAL_INPUT = r'''
extern void CampaignMouse(ui4r x, ui4r y, blnr down);

LOCALPROC ObserveManual(FILE *log, CPTR code2, CPTR pc)
{
	static ui5r at = 0;
	static int stage = 0, x = 0, y = 0, retries = 0;
	ui5r now = get_long(0x16a);
	if (stage==0 && pc==code2+0x1b4c) {
		CPTR stack = m68k_areg(6);
		int page=(short)get_word(stack-8), symbol=(short)get_word(stack-6);
		if (page<1 || page>19 || symbol<0 || symbol>9) exit(7);
		x=64+105+76*(symbol%5);
		y=8+156+76*(symbol/5);
		at=now;
		stage=1;
		retries=0;
		CampaignMouse(x,y,falseblnr);
		fprintf(log,"manual page=%d symbol=%d point=%d,%d tick=%lu\n",
			page,symbol,x,y,(unsigned long)now);
		CapturePalaceVideo(24999);
		fflush(log);
	} else if (stage==1 && now-at>=5) {
		CampaignMouse(x,y,trueblnr);
		stage=2;
	} else if (stage==2 && now-at>=12) {
		CampaignMouse(x,y,falseblnr);
		stage=3;
	} else if (pc==code2+0x1b50) {
		fprintf(log,"manual chosen=%d tick=%lu\n", (short)m68k_dreg(0),(unsigned long)now);
		fflush(log);
		stage=0;
	} else if (stage==3 && now-at>=60 && pc==code2+0x1e2c && retries<2) {
		++retries;
		at=now;
		stage=1;
		CampaignMouse(x,y,falseblnr);
		fprintf(log,"manual retry=%d tick=%lu\n",retries,(unsigned long)now);
		fflush(log);
	}
}
'''


FILE_TRIAL = r'''
LOCALPROC ObserveFileTrial(FILE *log, CPTR app, CPTR code2, CPTR pc,
	int frame, int commands, ui5r *lastKey)
{
	static int dialog=0, step=0;
	static ui5r started=0;
	ui5r now=get_long(0x16a);
	blnr inApp=(m68k_areg(5)==app);
	if (inApp && (pc==code2+0xe36 || pc==code2+0xe5c)) {
		dialog=commands;
		started=now;
		step=0;
		if (*lastKey) {
			PalaceBootKey((ui3r)*lastKey,falseblnr);
			PalaceBootKey(MKC_Command,falseblnr);
			*lastKey=0;
		}
		fprintf(log,"file_dialog which=%d frame=%d\n",dialog,frame);
	} else if (inApp && pc==code2+0xe62) {
		PalaceBootKey(MKC_Return,falseblnr);
		fprintf(log,"file_return which=%d good=%d frame=%d\n",
			dialog,(int)get_byte(m68k_areg(2)),frame);
		dialog=step=0;
		fflush(log);
	} else if (dialog && step==0 && now-started>=50) {
		CapturePalaceVideo(25000+dialog);
		PalaceBootKey(dialog==1?MKC_Return:MKC_Down,trueblnr);
		step=1;
	} else if (dialog && step==1 && now-started>=58) {
		PalaceBootKey(dialog==1?MKC_Return:MKC_Down,falseblnr);
		step=2;
	} else if (dialog==2 && step==2 && now-started>=75) {
		CapturePalaceVideo(25003);
		PalaceBootKey(MKC_Return,trueblnr);
		step=3;
	}
}
'''


HORSE_LEAP_START = r'''
	if (phase==1 && frame<0 && get_word(get_long(app-0x5014)+0x218a)==9) {
		if (pc==code2+0x5cf4) {
			CPTR map=get_long(app-0x5014);
			put_word(map+0x2198,8);
			put_word(map+0x219a,3);
			put_word(map+0x219c,0);
		} else if (pc==code2+0x5d6e) {
			put_word(app-0x5052,390); /* local X 183 */
		} else if (pc==code2+0x5e36) {
			m68k_dreg(3)=2; /* ordinary standing sequence */
		}
	}
'''


ENTRY_AMBIENT_SEED = r'''
	if (frame < 0 && get_word(app-0x4fd2)==level && get_word(app+0x3e2)==0x4ef9) {
		static int entryAmbientSeedSet=0;
		CPTR code5=get_long(app+0x3e4)-0x19f8;
		if (!entryAmbientSeedSet && pc==code5+0x50b6) {
			put_long(app-0x18fc,ENTRY_SEED);
			entryAmbientSeedSet=1;
			fputs("supplied RNG seed ENTRY_SEED for the staged entry ambient selection\n",log);
			fflush(log);
		}
	}
'''


def new_game_observer(capture, seed=None, retry_at=None, story_video=False, last_level=1,
                      answer_manual=False, save_restore=None, horse_leap=False, stage_level=None,
                      open_at=None, entry_ambient_seed=None, gameplay_seeds=()):
    if horse_leap:
        stage_level = 9
        story_video = True
    if stage_level is not None:
        last_level = max(last_level, stage_level)
    code = observer_source(1, health=3, pose=43, capture=capture)
    code = replace_once(code, '\n\tfputs(" prince",log);', r'''
	if (get_word(app-0x4fd2)==1)
		fprintf(log," glass_phase=%d glass_active=%d",
			(short)get_word(app-0x4498), (short)get_word(app-0x44a0));
	if (get_word(app-0x4fd2)==2)
		fprintf(log," desert_symbol=%d desert_marked=%d desert_contact=%d desert_failed=%d",
			(short)get_word(app-0x3464), (short)get_word(app-0x3462),
			(short)get_word(app-0x33e0), (short)get_word(app-0x3460));
	fprintf(log," sword_type=%d level=%d",(short)get_word(app-0x500a),(short)get_word(app-0x4fd2));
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
    if entry_ambient_seed is not None:
        anchor = '\tif (!code2 || m68k_areg(5) != app) return;'
        ambient_seed = ENTRY_AMBIENT_SEED.replace('ENTRY_SEED', str(entry_ambient_seed))
        code = replace_once(code, anchor, anchor + ambient_seed)
    if story_video:
        code = replace_once(code, 'if (nis == 11) phase=2;', 'if (nis == 9 || nis == 2) phase=2;')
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
    if answer_manual:
        anchor = 'LOCALPROC ObservePalaceUpdate(void)'
        code = replace_once(code, anchor, MANUAL_INPUT + anchor)
        anchor = '\tif (!code2 || m68k_areg(5) != app) return;'
        code = replace_once(code, anchor, anchor + '\n\tObserveManual(log,code2,pc);')
    if save_restore is not None or open_at is not None:
        if open_at is not None:
            file_due = f'fileCommands==0 && frame>={open_at}'
            file_key = 'fileCommands=2;\n\t\t\tlastKey=MKC_O;'
        else:
            save_at, restore_at = save_restore
            file_due = f'(fileCommands==0 && frame>={save_at}) || (fileCommands==1 && frame>={restore_at})'
            file_key = 'lastKey=fileCommands++==0?MKC_S:MKC_O;'
        anchor = 'LOCALPROC ObservePalaceUpdate(void)'
        code = replace_once(code, anchor, FILE_TRIAL + anchor)
        code = replace_once(code, '\tstatic int requested = 0;',
                            '\tstatic int requested = 0;\n\tstatic int fileCommands = 0;')
        anchor = 'if (lastKey == MKC_N) PalaceBootKey(MKC_Command, falseblnr);'
        code = replace_once(code, anchor, 'if (lastKey == MKC_N || lastKey == MKC_S || lastKey == MKC_O)\n'
                            '\t\t\t\tPalaceBootKey(MKC_Command, falseblnr);')
        anchor = '\t\t} else if (!requested && !lastKey'
        code = replace_once(code, anchor, r'''
		} else if (requested && !lastKey && mode==-1 &&
				(FILE_DUE)) {
			FILE_KEY
			keyDownAt=dt;
			PalaceBootKey(MKC_Command,trueblnr);
			PalaceBootKey((ui3r)lastKey,trueblnr);
			fprintf(log,"file_key frame=%d key=%d tick=%lu\n",frame,(int)lastKey,(unsigned long)dt);
			fflush(log);
'''.lstrip('\n').replace('FILE_DUE', file_due).replace('FILE_KEY', file_key) + anchor)
        anchor = '\tif (!code2 || m68k_areg(5) != app) return;'
        code = replace_once(code, anchor,
                            '\tif (fileCommands) ObserveFileTrial(log,app,code2,pc,frame,fileCommands,&lastKey);\n'
                            + anchor)
    code = replace_once(code, '\tstatic int phase = 0;',
                        '\tstatic int phase = 0;\n\tstatic int level = 1;\n\tstatic int tapeStart = 0;')
    code = replace_once(code, 'pc == code2+0x6100 && get_word(app-0x4fd2) == 1',
                        'pc == code2+0x6100 && get_word(app-0x4fd2) == level')
    code = replace_once(code, 'if (frame >= length) exit(0);', 'if (frame-tapeStart >= length) exit(0);')
    code = replace_once(code, 'mask = frame < length ? tape[frame] : 0;', 'mask = tape[frame-tapeStart];')
    code = replace_once(code, '\tif (phase<=0) return;', r'''
	if (get_word(app-0x4fd2)==1 && get_word(app+0x1f82)==0x4ef9) {
		CPTR code23=get_long(app+0x1f84)-0x0c84;
		if (pc == code23+0x0c66) {
			CPTR rect=m68k_areg(6)-8;
			fprintf(log,"curtain_dirty frame=%d top=%d left=%d bottom=%d right=%d\n",
				frame,(short)get_word(rect),(short)get_word(rect+2),
				(short)get_word(rect+4),(short)get_word(rect+6));
		}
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
    if stage_level is not None:
        pose = 15 if horse_leap or stage_level == 6 else 45
        code = replace_once(code, 'static int level = 1;', f'static int level = {stage_level};')
        # Match the existing bounded observer's explicit level request.
        code = replace_once(code, 'requested=phase=1;',
                            f'requested=phase=1;\n\t\tput_word(app-0x4f92,{stage_level});'
                            '\n\t\tput_word(app-0x4fac,1);')
        code = replace_once(code, 'ordinary New Game, level 1',
                            f'supplied level {stage_level} initializer')
        code = replace_once(code, 'if (get_word(app-0x50c8) != 43) return;',
                            f'if (get_word(app-0x50c8) != {pose}) return;')
    if horse_leap:
        code = replace_once(code, '\tif (phase<=0) return;', HORSE_LEAP_START + '\tif (phase<=0) return;')
    if gameplay_seeds:
        # FrameAdv has displayed this update. The new value belongs to the next
        # input sample. Require the recorded room to keep failed routes intact.
        anchor = '\tif (phase<=0) return;'
        blocks = ''.join(f'''
	if (pc==code2+0x6100 && frame=={frame} && get_word(app-0x4fd2)=={level}
			&& get_word(app-0x4fc2)=={room}) {{
		put_long(app-0x18fc,{value}UL);
		fprintf(log,"supplied gameplay RNG %lu after level=%d frame=%d room=%d\\n",
			(unsigned long){value}UL,{level},frame,{room});
		fflush(log);
	}}
''' for level, frame, room, value in gameplay_seeds)
        code = replace_once(code, anchor, anchor + blocks)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    parser.add_argument('--capture', type=int, nargs=2, default=(0, 0), metavar=('FIRST', 'LAST'),
                        help='inclusive video and drawing-trace range')
    parser.add_argument('--seed', type=int, help='supply a captured gameplay seed at the first key sample')
    parser.add_argument('--retry-at', type=int, help='press Space after this update if the Prince is dead')
    parser.add_argument('--story-video', action='store_true', help='capture the voyage and horse cutscene images')
    parser.add_argument('--last-level', type=int, choices=range(1, 10), default=1,
                        help='continue through this level, using tape-NN.txt after each handoff')
    parser.add_argument('--answer-manual', action='store_true',
                        help='click the requested original manual symbol in the private guest')
    file_menu = parser.add_mutually_exclusive_group()
    file_menu.add_argument('--save-restore', type=int, nargs=2, metavar=('SAVE', 'RESTORE'),
                           help='use the original File menu at these two gameplay updates')
    file_menu.add_argument('--open-at', type=int, metavar='UPDATE',
                           help='open a checkpoint save already on the private guest disk')
    parser.add_argument('--horse-leap', action='store_true',
                        help='stage the short level-9 leap and capture the passage into level 10')
    parser.add_argument('--stage-level', type=int, choices=range(3, 10),
                        help='start a bounded probe at this level initializer')
    parser.add_argument('--entry-ambient-seed', type=int,
                        help='seed the first original ambient draw before a staged level begins')
    parser.add_argument('--gameplay-seed-at', type=int, nargs=4, action='append', default=[],
                        metavar=('LEVEL', 'UPDATE', 'ROOM', 'SEED'),
                        help='supply RNG after a recorded update in its original room for a bounded comparison')
    args = parser.parse_args()
    if not 0 <= args.capture[0] <= args.capture[1] < 16000:
        parser.error('--capture must be an ascending range of tape updates')
    if args.seed is not None and not 0 < args.seed < 2**31 - 1:
        parser.error('--seed must be a positive QuickDraw seed below 2147483647')
    if args.entry_ambient_seed is not None and (
            args.stage_level is None or not 0 < args.entry_ambient_seed < 2**31 - 1):
        parser.error('--entry-ambient-seed needs --stage-level and a positive seed below 2147483647')
    if args.retry_at is not None and not 0 <= args.retry_at < 16000:
        parser.error('--retry-at must be an update in the tape')
    if args.open_at is not None and not 0 <= args.open_at < 16000:
        parser.error('--open-at must be an update in the tape')
    if args.save_restore is not None and not 0 <= args.save_restore[0] < args.save_restore[1] < 16000:
        parser.error('--save-restore needs two ascending updates in the tape')
    for level, frame, room, value in args.gameplay_seed_at:
        if not (1 <= level <= 9 and 0 <= frame < 16000 and 1 <= room <= 32 and 0 < value < 2**31 - 1):
            parser.error('--gameplay-seed-at needs a valid level, update, one-based room and positive QuickDraw seed')
    if len({(level, frame) for level, frame, _, _ in args.gameplay_seed_at}) != len(args.gameplay_seed_at):
        parser.error('--gameplay-seed-at can only set one seed per level and update')
    prepare(args.source, args.destination,
            cpu_observer=new_game_observer(args.capture, args.seed, args.retry_at, args.story_video,
                                          args.last_level, args.answer_manual, args.save_restore,
                                          args.horse_leap, args.stage_level, args.open_at, args.entry_ambient_seed,
                                          args.gameplay_seed_at),
            capture_audio=True, mute_audio=True, input_glue=MANUAL_MOUSE if args.answer_manual else '')


if __name__ == '__main__':
    main()
