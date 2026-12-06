"""Build private System 7 observers for the Flame campaign replays."""

import argparse
from pathlib import Path

from tools.prepare_final_palace_observer import CPU_OBSERVER, VIDEO_OBSERVER, prepare, replace_once

ANIMATION_STATE = r"""
	if (phase==2 && !code15 && get_word(app+0x0efa)==0x4ef9) code15=get_long(app+0x0efc)-4;
	if (phase==2 && !code16 && get_word(app+0x0f5a)==0x4ef9) code16=get_long(app+0x0f5c)-0x100c;
	if (phase==2 && code16 && pc==code16+0x11b8) {
		CPTR stack = m68k_areg(6);
		fprintf(log,"nis_clip caller=%lx ani=%d offset=%d clip",
			(unsigned long)get_long(stack+4),(short)get_word(stack+8),(short)get_word(stack+10));
		PalaceRect(log,stack-0x30);
		fputs(" source",log);
		PalaceRect(log,stack-0x3c);
		fputc('\n',log);
		fflush(log);
	}
	if (phase==2 && code15 && pc==code15+0x4154) {
		fprintf(log,"happy_index raw=%d effective=%d cue=%d voice=%d\n",
			(short)m68k_dreg(3),(short)get_word(m68k_areg(6)+8),
			(short)get_word(app-0x1f6e),(short)get_word(app-0x1f7c));
		fflush(log);
	}
	if (phase==2 && code15 && (pc==code15+0x759e || pc==code15+0x75e2)) {
		fprintf(log,"tower_callback pc=%lx frame=%d cue=%d\n",(unsigned long)(pc-code15),
			(short)get_word(m68k_areg(7)+4),(short)get_word(app-0x1f6e));
		fflush(log);
	}
"""

TRANSITION = r"""	if (phase==2 && !code16 && get_word(app+0x0f5a)==0x4ef9) code16=get_long(app+0x0f5c)-0x100c;
	if (phase==2 && code16 && (pc == code16+0x12d4 || pc == code16+0x1464)) {
		static int sceneFrame = 1000;
		fprintf(log,"nis_frame %d pc=%lx tick=%lu anim=%ld caller=%lx\n",sceneFrame,
			(unsigned long)(pc-code16),(unsigned long)get_long(0x16a),(long)m68k_dreg(5),
			(unsigned long)get_long(m68k_areg(6)+4));
		CapturePalaceVideo(sceneFrame++);
		fflush(log);
	}
"""

ROOF = r"""	if (phase>=2 && pc == code2+0x6100 && get_word(app-0x4fd2)==14) {
		static FILE *approach = NULL;
		if (frame < 2000) {
			approach = fopen("approach.txt","r");
			if (!approach) exit(2);
			PalaceState(log,app,1999,0);
			CapturePalaceVideo(1999);
			frame=2000;
		} else {
			++frame;
		}
		if (fscanf(approach,"%d",&mask)!=1) exit(0);
		drew=0;
	}

}
"""

CRYSTAL_SEED = r"""
	if (phase==2 && pc == code2+0x6100 && frame == 2230) {
		const char *seed = getenv("POP2_FLAME_CRYSTAL_SEED");
		CPTR kid = app-0x50d2;
		if (seed && get_word(kid+22)==5 && get_word(kid+10)==54 && get_word(kid+4)==713) {
			put_long(app-0x18fc,(ui5r)strtoul(seed,NULL,10));
			fprintf(log,"crystal seed staged after frame %d seed=%s\n",frame,seed);
			fflush(log);
		}
	}
"""

UPPER_JOIN = r"""
	if (phase==2 && pc == code2+0x6100 && frame==3477 && getenv("POP2_FLAME_UPPER_JOIN")) {
		static const short upper[31] = {10, -1, 446, 106, 0, 15, 0, 0, 0, 0, 0,
			7, 0, 0, -1, 12, 12, 0, 3, 2, 13};
		CPTR kid = app-0x50d2;
		unsigned i;
		if (get_word(kid+22)!=7 || get_word(kid+30)!=12) exit(3);
		for (i=0;i<31;++i) put_word(kid+i*2,upper[i]);
		put_word(app-0x349a,1635);
		put_long(app-0x18fc,532236123);
		PalaceState(log,app,3999,0);
		fputs("room 7 upper landing staged after native update 3477\n",log);
		fflush(log);
	}
"""


AFTER_RETURN = r"""	if (phase==2 && pc == code2+0x6100 && get_word(app-0x4fd2)==14) {
		static int finalFrame = 2000;
		PalaceState(log,app,finalFrame,0);
		CapturePalaceVideo(finalFrame++);
		if (finalFrame==2020) exit(0);
	}
}
"""

ENDING_TIMELINE = r"""
	static int observeTimeline = -1;
	if (observeTimeline < 0) observeTimeline = getenv("POP2_FLAME_NIS11_TIMELINE") != NULL;
	if (observeTimeline && phase==2 && code15) {
		static int visible = 4000, hall = 0;
		CPTR code17 = get_word(app+0x12b2)==0x4ef9 ? get_long(app+0x12b4)-0x6bb2 : 0;
		if (pc == code2+0x1f2c) hall = 1;
		if (!hall && code17 && pc == code17+0x06c6) {
			CPTR stack = m68k_areg(6);
			CPTR caller = get_long(stack+4);
			fprintf(log,"palette_copy %d tick=%lu first=%d count=%d caller=%lx percent=%d\n",visible,
				(unsigned long)get_long(0x16a),(short)get_word(stack+12),
				(short)get_word(stack+14),(unsigned long)caller,(short)m68k_dreg(4));
			CapturePalaceVideo(visible++);
			fflush(log);
		}
		if (pc == code15+0x3e4c || pc == code15+0x3f34 || pc == code15+0x3f54) {
			int panel = pc == code15+0x3e4c ? 1 : pc == code15+0x3f34 ? 2 : 3;
			fprintf(log,"narrative_panel %d tick=%lu postpc=%lx\n",panel,
				(unsigned long)get_long(0x16a),(unsigned long)(pc-code15));
			CapturePalaceVideo(5000+panel);
			fflush(log);
		}
	}
"""

ENDING = r"""
	if (bedroom && code16 && (pc == code16+0x12d4 || pc == code16+0x1464)) {
		static int sceneFrame = 1000;
		if (sceneFrame == 1001) ++sceneFrame; /* reserved for the black palace handoff */
		fprintf(log,"nis_frame %d pc=%lx tick=%lu anim=%ld caller=%lx\n",sceneFrame,
			(unsigned long)(pc-code16),(unsigned long)get_long(0x16a),(long)m68k_dreg(5),
			(unsigned long)get_long(m68k_areg(6)+4));
		CapturePalaceVideo(sceneFrame++);
		fflush(log);
	}
	if (phase==2 && get_word(app+0x12b2)==0x4ef9) {
		CPTR code17 = get_long(app+0x12b4)-0x6bb2;
		static ui5r alertAt = 0;
		static int accepted = 0;
		ui5r now = get_long(0x16a);
		if (!alertAt && pc == code17+0x6bb2) {
			alertAt = now;
			fputs("native score confirmation\n",log);
			fflush(log);
		}
		if (alertAt && accepted==0 && now-alertAt>=20) {
			CapturePalaceVideo(3003);
			PalaceBootKey(MKC_Return,trueblnr);
			accepted = 1;
		} else if (alertAt && accepted==1 && now-alertAt>=30) {
			PalaceBootKey(MKC_Return,falseblnr);
			accepted = 2;
		}
	}
	if (phase==2 && pc == code2+0x2322) {
		static const unsigned char keys[] = { 'K', 'i', 'd', 13 };
		static unsigned index = 0;
		static ui5r last = 0;
		ui5r now = get_long(0x16a);
		if (!last) { CapturePalaceVideo(3000); last=now; }
		if (index<sizeof(keys) && now-last>=12 && !get_word(app-0x5352)) {
			put_word(app-0x5352,3);
			put_long(app-0x5350,keys[index]);
			put_word(app-0x5344,0);
			fprintf(log,"hall key-down %u tick=%lu\n",(unsigned)keys[index],(unsigned long)now);
			fflush(log);
			++index;
			last = now;
		}
	}
	if (phase==2 && pc == code2+0x202c) CapturePalaceVideo(3001);
	if (phase==2 && pc == code2+0x2a68) {
		fprintf(log,"native FSWrite result=%d actual=%lu requested=%lu\n",
			(short)get_word(m68k_areg(7)),(unsigned long)get_long(m68k_areg(6)-4),
			(unsigned long)m68k_dreg(4));
		fflush(log);
	}
	if (phase==2 && pc == code2+0x2032) {
		fprintf(log,"native score write result=%d minutes=%d\n",
			(short)m68k_dreg(0),(short)get_word(app-0x4fce));
		fflush(log);
	}
	if (phase==2 && pc == code2+0x45c2) {
		phase = 3;
		fprintf(log,"hall returned\n");
		fflush(log);
	}
	if (phase==3 && pc == code2+0x0298) {
		fprintf(log,"after hall NIS %d\n",(short)get_word(m68k_areg(7)+4));
		fflush(log);
		phase = 4;
		code16 = 0;
	}
	if (phase==4 && !code16 && get_word(app+0x0f5a)==0x4ef9) code16=get_long(app+0x0f5c)-0x100c;
	if (phase==4 && code16 && pc == code16+0x1464) {
		CapturePalaceVideo(3002);
		exit(0);
	}
}
"""

ENDING_AUDIO_CUES = r"""
	if (phase==2 && code16 && pc==code16+0x208a) {
		fprintf(log,"music_marker tick=%lu marker=%u item=%u\n",
			(unsigned long)get_long(0x16a),(unsigned)(m68k_dreg(0)&255),
			(unsigned)get_word(app-0x1f7a));
	}
	if (phase==2 && code15 && (pc==code15+0x3dac || pc==code15+0x3db0
			|| pc==code15+0x3dba || pc==code15+0x2c06 || pc==code15+0x3dbe
			|| pc==code15+0x3dea || pc==code15+0x3e0e || pc==code15+0x3e12)) {
		fprintf(log,"ending_boundary tick=%lu pc=%lx cue=%u\n",
			(unsigned long)get_long(0x16a),(unsigned long)(pc-code15),
			(unsigned)get_word(app-0x1f6e));
	}
"""

def transition_source(stage):
    source = CPU_OBSERVER
    start = source.index('LOCALPROC PlacePalace(')
    end = source.index('LOCALPROC PalaceActor(', start)
    source = source[:start] + r'''LOCALPROC PlaceExit(CPTR app)
    {
	static const short standing[31] = {10, 0, 336, 226, 0, 15, 0, 1, 0, 0, 0,
		32, 0, 0, -1, 12, 12, 0, 3, 2, 2, 0, 0, 0, 0, 0, 13};
	unsigned i;
	for (i=0; i<31; ++i) put_word(app-0x50d2+i*2, standing[i]);
	put_word(get_long(app-0x5014)+0x780+31*120+12*4,
		(get_word(get_long(app-0x5014)+0x780+31*120+12*4)&0xff00)|79);
	put_long(app-0x18fc,1);
	put_long(0x156,1);
    }

    ''' + source[end:]
    bank_range = 'room=5; room<=8;' if stage == 'roof' else 'room=32; room<=32;'
    source = replace_once(source, 'room=7; room<=8;', bank_range)
    source = replace_once(source, 'scenery %d",(short)get_word(app-0x349a)', 'scenery %d altar=%d method=%d timer=%d",(short)get_word(app-0x349a), (short)get_word(app-0x4fd4), (short)get_word(app-0x500e), (short)get_word(app-0x4fcc)')
    source = replace_once(source, 'put_word(app-0x4f92, 14);', 'put_word(app-0x4f92, 13);')
    source = replace_once(source, 'request level 14', 'request level 13')
    source = source.replace('get_word(get_long(app-0x5014)+0x218a)==14',
                            'get_word(get_long(app-0x5014)+0x218a)==13')
    start = source.index('\t\tCPTR kid = app-0x50d2;')
    end = source.index('\tif (phase<=0)', start)
    source = source[:start] + r'''		PlaceExit(app);
		phase=1;
		fputs("placed by the open stairs in native room 32\n", log);
		fflush(log);
	}
    ''' + source[end:]
    source = replace_once(source, 'get_word(app-0x4fd2) == 14', 'get_word(app-0x4fd2) == 13')
    source = replace_once(source, 'if (frame >= 360) exit(4);', 'if (frame >= length) exit(0);')
    source = replace_once(source, 'if (nis == 11) phase=2;', 'if (nis == 3) phase=2;')
    if stage == 'return':
        source = replace_once(source, '{10, 0, 336, 226', '{10, -1, 612, 226')
        source = replace_once(source, '32, 0, 0, -1, 12, 12, 0, 3, 2, 2, 0, 0, 0, 0, 0, 13',
                              '4, 0, 0, -1, 4, 4, 0, 3, 2, 47, 0, 0, 0, 0, 0, 13')
        source = replace_once(source, 'put_word(get_long(app-0x5014)+0x780+31*120+12*4,',
                                'put_word(get_long(app-0x5014)+0x20e6+2*0xc0,0);\n\tput_word(get_long(app-0x5014)+0x780+31*120+12*4,')
        source = replace_once(source, 'placed by the open stairs in native room 32', 'placed at post-merge reference room 4 X 612')
        source = replace_once(source, '((frame >= 142 && frame <= 148) || (frame >= 168 && frame <= 194))',
                              '(frame >= 222 && frame <= 234)')
        source = replace_once(source, 'if (code5 && pc == code5+0x19f8) {',
            r"""if (code5 && pc == code5+0x0ec6) {
		fprintf(log,"%d exit template rect",frame);
		PalaceRect(log,get_long(sp));
		fprintf(log," trob=%d,%d\n",(short)get_word(app-0x43ec),(short)get_word(app-0x43ee));
		return;
	}
	if (code5 && pc == code5+0x19f8) {""")
        source = replace_once(source, 'if (item < front || item >= front+38*get_word(app-0x482c)) return;',
                              'if ((item < front || item >= front+38*get_word(app-0x482c)) '
                              '&& get_word(item+24)!=3579) return;')
    start = source.index('\tif (code15 && pc == code15+0x454c)')
    continuation = CRYSTAL_SEED + UPPER_JOIN + ROOF if stage == 'roof' else AFTER_RETURN
    return source[:start] + ANIMATION_STATE + TRANSITION + continuation


def observer_source(stage, *, capture_audio=False):
    if stage == 'ending':
        start = CPU_OBSERVER.index('\tif (bedroom && code16 &&')
        audio_cues = ENDING_AUDIO_CUES if capture_audio else ''
        return CPU_OBSERVER[:start] + ANIMATION_STATE + ENDING_TIMELINE + audio_cues + ENDING
    return transition_source(stage)


def video_with_indices():
    code = r"""
	if (frame >= 1000 && getenv("POP2_FLAME_INDICES")) {
		snprintf(name,sizeof(name),"i%04d.pgm",frame);
		image=fopen(name,"wb");
		if (!image) exit(5);
		fprintf(image,"P5\n%d %d\n255\n",vMacScreenWidth,vMacScreenHeight);
		for (y=0;y<vMacScreenHeight;++y)
			fwrite(VidMem+y*vMacScreenByteWidth,1,vMacScreenWidth,image);
		fclose(image);
	}
"""
    end = VIDEO_OBSERVER.rindex('}')
    return VIDEO_OBSERVER[:end] + code + VIDEO_OBSERVER[end:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('return', 'roof', 'ending'))
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    parser.add_argument('--audio', action='store_true', help='record native audio events and mono PCM')
    args = parser.parse_args()
    prepare(args.source, args.destination, cpu_observer=observer_source(args.stage, capture_audio=args.audio),
            video_observer=video_with_indices(), capture_audio=args.audio)


if __name__ == '__main__':
    main()
