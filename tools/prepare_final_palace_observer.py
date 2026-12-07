"""Build the palace observer sources in a fresh copy of Mini vMac DX.

This observer is for the game's own local System 7 replay. It reads the 8-bit
video buffer at the original frame boundaries. The guest drawing routines,
QuickDraw, and Sound Manager run without substitutions during the tape.
The script does not copy or modify a ROM, disk image or game resource.
"""

import argparse
from pathlib import Path
from shutil import copytree


CPU_OBSERVER = r'''
extern void PalaceBootKey(ui3r code, blnr down);
extern void CapturePalaceVideo(int frame);

LOCALPROC PlacePalace(CPTR app)
{
	static const short standing[31] = {10, 0, 574, 106, 0, 15, 0, 0, 0, 0, 0,
		8, 0, 0, -1, 12, 12, 0, 3, 2, 13, 0, 0, 0, 0, 0, 13};
	static const short jaffar[19] = {0, 622, -1, 1, 2, 3, 1, 0, 0, 3, 0, 0, 3, 3, 0, 0, 0, 0, 0};
	CPTR map = get_long(app-0x5014);
	CPTR bank = map+0x20e6+8*0xc0;
	unsigned i;
	if (get_word(map+0x2186) != 6 || get_word(map+0x21a4) != 0 || get_word(bank) != 0) exit(3);
	for (i=0; i<31; ++i) put_word(app-0x50d2+i*2, standing[i]);
	for (i=0; i<19; ++i) put_word(bank+2+i*2, jaffar[i]);
	put_word(bank, 1);
	put_word(map+0x20e6+6*0xc0, 0);
	put_long(app-0x18fc, 1);
}

LOCALPROC PalaceActor(FILE *log, CPTR actor)
{
	unsigned i;
	for (i=0; i<31; ++i) fprintf(log, " %d", (short)get_word(actor+i*2));
}

LOCALPROC PalaceState(FILE *log, CPTR app, int frame, int mask)
{
	CPTR map = get_long(app-0x5014);
	CPTR fire = get_long(app-0x4496);
	unsigned room, i, j;
	fprintf(log, "frame %d mask %d tick %lu view %d turns %d rng %lu qd-rng %lu next %d",
		frame, mask, (unsigned long)get_long(0x16a), (short)get_word(app-0x4fc2),
		(short)get_word(app-0x5004), (unsigned long)get_long(app-0x18fc),
		(unsigned long)get_long(0x156), (short)get_word(app-0x4f92));
		fprintf(log," scenery %d",(short)get_word(app-0x349a));
	for (i=0;i<30;++i) {
		CPTR cell = map+0x780 + (get_word(app-0x4fc2)-1)*120 + i*4;
		fprintf(log," %04x/%04x",(unsigned)get_word(cell)&0xffff,(unsigned)get_word(cell+2)&0xffff);
	}
	fputs(" prince",log);
	PalaceActor(log,app-0x50d2);
	for (room=7; room<=8; ++room) {
		CPTR bank = map+0x20e6+room*0xc0;
		for (i=0; i<get_word(bank) && i<5; ++i) {
			CPTR rec = bank+2+i*38;
			unsigned slot=get_word(rec+14);
			fprintf(log, " bank %u", room);
			for (j=0; j<19; ++j) fprintf(log, " %d", (short)get_word(rec+j*2));
			if (slot<5) PalaceActor(log,app-0x5208+slot*62);
		}
	}
	if (get_word(app-0x4490) && fire) {
		unsigned count=get_word(app-0x4490);
		for (i=0; i<count && i<30; ++i) {
			if (get_word(fire+i*16+10) == 12) {
				fputs(" fire",log);
				for (j=0; j<8; ++j) fprintf(log, " %d", (short)get_word(fire+i*16+j*2));
			}
		}
	}
	for (i=0;i<get_word(app-0x4826) && i<30;++i) {
		CPTR object=get_long(app-0x4cb2)+i*28;
		unsigned kind=get_word(object+12);
		if (kind==5 || kind==14 || kind==140) {
			fputs(" object",log);
			for (j=0; j<14; ++j) fprintf(log, " %d", (short)get_word(object+j*2));
		}
	}
	fputc('\n', log);
	fflush(log);
}


LOCALPROC PalaceRect(FILE *log, CPTR rect)
{
	unsigned i;
	for (i=0; i<4; ++i) fprintf(log, " %d", (short)get_word(rect+i*2));
}

LOCALPROC PalaceForeground(FILE *log, int frame, CPTR pc, CPTR app)
{
	CPTR code3 = get_word(app+0x322)==0x4ef9 ? get_long(app+0x324)-0x0130 : 0;
	CPTR code5 = get_word(app+0x3e2)==0x4ef9 ? get_long(app+0x3e4)-0x19f8 : 0;
	CPTR sp = m68k_areg(7);
	CPTR a6 = m68k_areg(6);
	if (code5 && pc == code5+0x19f8) {
		fprintf(log,"%d mark from=%lx cb=%lx index=%d rect",frame,
			(unsigned long)get_long(sp),(unsigned long)(get_long(sp+4)-app),
			(short)get_word(sp+12));
		PalaceRect(log,get_long(sp+8));
	} else if (code5 && pc == code5+0x492a) {
		fprintf(log,"%d intersect cell=%d rect",frame,(short)get_word(a6+12));
		PalaceRect(log,a6-8);
	} else if (code3 && pc == code3+0x1f30) {
		fprintf(log,"%d front cell=%d rect",frame,(short)get_word(a6+8));
		PalaceRect(log,app-0x4600);
	} else if (code3 && pc == code3+0x301e) {
		CPTR item = get_long(a6+8);
		CPTR front = get_long(app-0x4ca6);
		if (item < front || item >= front+38*get_word(app-0x482c)) return;
		fprintf(log,"%d redraw index=%d point=%d,%d rect",frame,
			(short)get_word(item+24),(short)get_word(item+26),(short)get_word(item+28));
		PalaceRect(log,item+30);
	} else if (code3 && pc == code3+0x40b2) {
		fprintf(log,"%d obj kind=%d shape=%d rect",frame,(short)m68k_dreg(3),
			(short)get_word(app-0x34c0));
		PalaceRect(log,app-0x34bc);
	} else if (code3 && pc == code3+0x3322) {
		fprintf(log,"%d full object pass",frame);
	} else {
		return;
	}
	fputc('\n',log);
}

LOCALPROC ObservePalaceUpdate(void)
{
	static FILE *log = NULL;
	static FILE *foreground = NULL;
	static int initial = 1;
	static CPTR code2 = 0;
	static CPTR code15 = 0;
	static CPTR code4 = 0;
	static CPTR code6 = 0;
	static CPTR code16 = 0;
	static int bedroom = 0;
	static CPTR app = 0;
	static ui5r first = 0;
	static int menu = 0;
	static int requested = 0;
	static int lastMode = -99;
	static unsigned events = 0;
	static ui5r lastKey = 0;
	static ui5r keyDownAt = 0;
	static unsigned char tape[1200];
	static int length = 0;
	static int phase = 0;
	static int frame = -1;
	static int mask = 0;
	static int drew = 0;
	CPTR pc;
	if (initial) {
		FILE *input;
		int keymask;
		initial = 0;
		log = fopen("palace-trace.txt", "w");
		if (getenv("POP2_PALACE_FOREGROUND_TRACE"))
			foreground = fopen("palace-foreground.txt", "w");
		input = fopen("tape.txt", "r");
		if (log == NULL || input == NULL) exit(2);
		while (length < sizeof(tape) && fscanf(input, "%d", &keymask) == 1) {
			if (keymask < 0 || keymask > 63) exit(2);
			tape[length++] = keymask;
		}
		fclose(input);
		if (!length) exit(2);
		fprintf(log, "cpu_started input_frames=%d\n",length);
		fflush(log);
	}
	pc = m68k_getpc() - 2;
	if (!code2 && do_get_mem_word(V_pc_p - 2) == 0x4e56
		&& do_get_mem_word(V_pc_p) == 0xff64 && do_get_mem_long(V_pc_p + 2) == 0x48e71f30) {
		code2 = pc - 0x3008;
		app = m68k_areg(5);
		first = get_long(0x16a);
		fprintf(log, "handle_event pc=%lx a5=%lx tick=%lu\n", (unsigned long) pc,
			(unsigned long) app, (unsigned long) first);
		fflush(log);
	}
	if (code2 && m68k_areg(5) == app && (pc == code2 + 0x3008 || pc == code2 + 0x45f6)) {
		ui5r dt = get_long(0x16a) - first;
		int mode = (short)get_word(app - 0x5000);
		if (mode != lastMode || (++events % 1024) == 0) {
			lastMode = mode;
			fprintf(log, "event_loop tick=%lu calls=%u mode=%d level=%d campaign=%d\n", (unsigned long) dt,
				events, mode, (short)get_word(app-0x4fd2), (short)get_word(app-0x4faa));
			fflush(log);
		}
		if (lastKey && dt - keyDownAt >= 8) {
			PalaceBootKey((ui3r)lastKey, falseblnr);
			if (lastKey == MKC_N) PalaceBootKey(MKC_Command, falseblnr);
			lastKey = 0;
		} else if (!requested && !lastKey && dt > 120 && dt - keyDownAt > 120 && menu < 15) {
			lastKey = mode == 1 ? MKC_Space : MKC_N;
			if (lastKey == MKC_N) PalaceBootKey(MKC_Command, trueblnr);
			PalaceBootKey((ui3r)lastKey, trueblnr);
			fprintf(log, "host_key code=%lx tick=%lu mode=%d\n", (unsigned long)lastKey, (unsigned long) dt, mode);
			fflush(log);
			keyDownAt = dt;
			++menu;
		}
	}

	if (!code2 || m68k_areg(5) != app) return;
	if (pc == code2+0x6100 && !requested && get_word(app-0x4fd2)==1 && (short)get_word(app-0x5000)==-1) {
		put_word(app-0x4f92, 14);
		put_word(app-0x4fac, 1);
		requested=1;
		fputs("request level 14\n",log);
		fflush(log);
	}
	if (requested && !phase && pc == code2+0x5c16 && get_word(get_long(app-0x5014)+0x218a)==14) {
		put_word(app-0x4f98,12);
		put_word(app-0x27d2,1);
	}
	if (requested && !phase && pc == code2+0x5f9e && get_word(get_long(app-0x5014)+0x218a)==14) {
		CPTR kid = app-0x50d2;
		put_word(kid+4,433);
		put_word(kid+6,226);
		put_word(kid+14,1);
		put_word(kid+22,4);
		phase=-1;
	}
	if (phase==-1 && pc == code2+0x6298 && get_word(app-0x2b70)==208) {
		PlacePalace(app);
		put_word(app-0x4fc4,8);
		phase=1;
		fputs("placed after native room 4 palette initialization\n",log);
		fflush(log);
	}
	if (phase<=0) return;
	if (pc == code2+0x6100 && get_word(app-0x4fd2) == 14) {
		if (frame < 0) {
			put_long(app-0x18fc,1);
			put_long(0x156,1);
			PalaceState(log,app,-1,0);
			CapturePalaceVideo(-1);
		}
		++frame;
		if (frame >= 360) exit(4);
		mask = frame < length ? tape[frame] : 0;
		drew = 0;
	}
	if (foreground && ((frame >= 142 && frame <= 148) || (frame >= 168 && frame <= 194)))
		PalaceForeground(foreground,frame,pc,app);
	if (frame >= 0 && pc == code2+0x5620) {
		unsigned arrows = ((mask&1)?8:0) | ((mask&2)?16:0) | ((mask&4)?64:0) | ((mask&8)?32:0);
		put_word(0x182, (get_word(0x182) & ~0x78) | arrows);
		put_word(0x17a, (get_word(0x17a) & ~9) | ((mask&16)?1:0) | ((mask&32)?8:0));
	}
	if (!code4 && get_word(app+0x0802)==0x4ef9) code4=get_long(app+0x0804)-0x2630;
	if (!code6 && get_word(app+0x0762)==0x4ef9) code6=get_long(app+0x0764)-0x1600;
	if (code6 && frame >= 155 && (pc == code6+0x1600 || pc == code6+0x1674 || pc == code6+0x16b4 || pc == code6+0x16de || pc == code6+0x16e2 || pc == code6+0x1708 || pc == code6+0x1bf2)) {
		fprintf(log,"jump f=%d pc=%lx type=%d x=%d room=%d col=%d facing=%d d0=%d space=%d type2=%d\n",frame,
			(unsigned long)(pc-code6),(short)get_word(app-0x504e),(short)get_word(app-0x5052),(short)get_word(app-0x5040),
			(short)get_word(app-0x504a),(short)get_word(app-0x5054),(short)m68k_dreg(0),(short)get_word(app-0x34ae),(short)get_word(app-0x3484));
		fflush(log);
	}
	if (code4 && frame >= 44 && pc == code4+0x26aa) {
		CPTR obj = get_long(app-0x4cb2)+(get_word(app-0x4826)-1)*28;
		unsigned j;
		fprintf(log,"flame f=%d counter=%d temp-x=%d width=%d",frame,(short)get_word(app-0x349a),
			(short)get_word(app-0x3562),(short)get_word(m68k_areg(6)-2));
		for (j=0; j<14; ++j) fprintf(log," %d",(short)get_word(obj+j*2));
		fputc('\n',log);
		fflush(log);
	}

	if (frame >= 0 && (pc == code2+0x6170 || (pc == code2+0x6200 && !drew))) {
		PalaceState(log,app,frame,mask);
		CapturePalaceVideo(frame);
		drew=1;
	}
	if (frame >= 0 && pc == code2+0x0298) {
		int nis=get_word(m68k_areg(7)+4);
		fprintf(log,"nis=%d after=%d\n",nis,frame);
		fflush(log);
		if (nis == 11) phase=2;
	}
	if (phase==2 && !code15 && get_word(app+0x0efa)==0x4ef9) code15 = get_long(app+0x0efc)-4;
	if (code15 && pc == code15+0x454c) CapturePalaceVideo(1001);
	if (code15 && pc == code15+0x09d8) bedroom=1;
	if (bedroom && !code16 && get_word(app+0x0f5a)==0x4ef9) code16=get_long(app+0x0f5c)-0x100c;
	if (bedroom && code16 && (pc == code16+0x12d4 || pc == code16+0x1464)) {
		CapturePalaceVideo(1000);
		fprintf(log,"nis_first_copy_complete pc=%lx\n",(unsigned long)(pc-code16));
		fflush(log);
		exit(0);
	}
}
'''

VIDEO_OBSERVER = r'''
extern ui3p VidMem;
void CapturePalaceVideo(int frame);
void CapturePalaceVideo(int frame)
{
	char name[40];
	FILE *image;
	int x, y;
	if (!UseColorMode) exit(5);
	snprintf(name, sizeof(name), "m%04d.ppm", frame);
	image = fopen(name, "wb");
	if (!image) exit(5);
	fprintf(image, "P6\n%d %d\n255\n", vMacScreenWidth, vMacScreenHeight);
	for (y=0; y<vMacScreenHeight; ++y) {
		unsigned char rgb[3*vMacScreenWidth];
		for (x=0; x<vMacScreenWidth; ++x) {
			unsigned index = VidMem[y*vMacScreenByteWidth + x];
			rgb[3*x]=CLUT_reds[index]>>8;
			rgb[3*x+1]=CLUT_greens[index]>>8;
			rgb[3*x+2]=CLUT_blues[index]>>8;
		}
		fwrite(rgb, 1, sizeof(rgb), image);
	}
	fclose(image);
}
'''


BOOT_KEYS = r'''
#include <stdio.h>
#include <stdlib.h>

void PalaceBootKey(ui3r code, blnr down);
void PalaceBootKey(ui3r code, blnr down)
{
	Keyboard_UpdateKeyMap(code, down);
}
'''



def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unsupported emulator source around {old.splitlines()[0]!r}')
    return text.replace(old, new, 1)


def prepare(source, destination, *, cpu_observer=None, video_observer=None, capture_audio=False,
            mute_audio=False, input_glue=''):
    source, destination = source.resolve(), destination.resolve()
    if destination.exists() or source in destination.parents:
        raise ValueError('Use a new destination outside the Mini vMac source tree')
    cpu = (source / 'src/MINEM68K.c').read_text(encoding='ascii')
    video = (source / 'src/OSGLUWIN.c').read_text(encoding='ascii')
    configuration = (source / 'cfg/CNFGGLOB.h').read_text(encoding='ascii')
    if any(field not in configuration for field in ('vMacScreenWidth 640', 'vMacScreenHeight 400', 'vMacScreenDepth 3')):
        raise ValueError('Use the 640x400, 8-bit Macintosh II Mini vMac configuration')
    cpu = replace_once(cpu, '#include "MINEM68K.h"', '#include "MINEM68K.h"\n#include <stdio.h>\n#include <stdlib.h>')
    loop = 'LOCALPROC m68k_go_MaxCycles(void)'
    cpu = replace_once(cpu, loop, 'FORWARDPROC ObservePalaceUpdate(void);\n\n' + loop)
    cpu = replace_once(cpu, '\t\tV_regs.CurDecOpY = y;', '\t\tV_regs.CurDecOpY = y;\n\t\tObservePalaceUpdate();')
    decoder = 'LOCALFUNC ui5b my_reg_call get_disp_ea(ui5b base)'
    observer = CPU_OBSERVER if cpu_observer is None else cpu_observer
    if capture_audio:
        from tools.system7_audio_observer import cpu_with_audio, video_with_audio

        observer = cpu_with_audio(observer)
        video = video_with_audio(video, mute=mute_audio)
    cpu = replace_once(cpu, decoder, observer + '\n' + decoder)
    video = replace_once(video, '#include "COMOSGLU.h"', '#include "COMOSGLU.h"\n' + BOOT_KEYS + input_glue)
    video = video.replace('MyWStyle = WS_VISIBLE | ', 'MyWStyle = ')
    video = replace_once(video, '\t\tShowWindow(NewMainWindow, SW_SHOW /* CmdShow */);\n'
                         '\t\t(void) BringWindowToTop(NewMainWindow);\n'
                         '\t\t(void) SetForegroundWindow(NewMainWindow);',
                         '\t\tShowWindow(NewMainWindow, SW_HIDE);')
    painter = 'LOCALPROC HaveChangedScreenBuff(si4b top, si4b left,\n\tsi4b bottom, si4b right)\n{'
    video = replace_once(video, painter, (video_observer or VIDEO_OBSERVER) + '\n' + painter)
    destination.mkdir(parents=True)
    for directory in ('src', 'cfg'):
        copytree(source / directory, destination / directory)
    for filename in ('COPYING.txt', 'Makefile'):
        (destination / filename).write_bytes((source / filename).read_bytes())
    (destination / 'src/MINEM68K.c').write_text(cpu, encoding='ascii')
    (destination / 'src/OSGLUWIN.c').write_text(video, encoding='ascii')
    if capture_audio:
        # Match the working PoP2 Mini vMac DX configuration. At 32x the
        # System 7 driver in the reference setup does not feed the ASC FIFO.
        config = destination / 'cfg/CNFGRAPI.h'
        text = config.read_text(encoding='ascii')
        config.write_text(text.replace('#define WantInitSpeedValue 5\n',
                                       '#define WantInitSpeedValue 4\n'), encoding='ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    args = parser.parse_args()
    prepare(args.source, args.destination)


if __name__ == '__main__':
    main()
