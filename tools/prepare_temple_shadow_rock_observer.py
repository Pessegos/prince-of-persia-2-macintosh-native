"""Build the System 7 observer for the Temple room 28 Shadow crush."""

import argparse
from pathlib import Path

from tools.prepare_final_palace_observer import prepare, replace_once
from tools.prepare_temple_altar_observer import observer_source as altar_observer


ROCK_TRACE = r'''
	if (frame >= 0 && get_word(app+0x0df2)==0x4ef9) {
		CPTR rockCode=get_long(app+0x0df4)-0x16f6;
		if (pc==rockCode+0x1b04 || pc==rockCode+0x1c34 || pc==rockCode+0x1726 || pc==rockCode+0x1bb8) {
			CPTR kid=(pc==rockCode+0x1726 ? app-0x50d2 : app-0x5056);
			fprintf(log,"rock frame=%d pc=%lx face=%d control=%d kid=%d pose=%d x=%d hp=%d alive=%d seqmode=%d width=%d\n",frame,
				(unsigned long)(pc-rockCode),(short)get_word(app-0x44a6),(short)get_word(app-0x449e),
				(short)get_word(kid+8),(short)get_word(kid+10),(short)get_word(kid+4),
				(short)get_word(kid+30),(short)get_word(kid+28),(short)get_word(kid+52),(short)get_word(app-0x3570));
			fflush(log);
		}
	}
'''


RETURN_TRACE = r'''
	if (frame >= 140 && frame <= 146 && (pc == code2+0x6358
		|| pc == code2+0x63a2 || pc == code2+0x63a6 || pc == code2+0x6512)) {
		CPTR kid=app-0x5056;
		fprintf(log,"return frame=%d pc=%lx type=%d pose=%d x=%d y=%d alive=%d\n",
			frame,(unsigned long)(pc-code2),(short)get_word(kid+8),(short)get_word(kid+10),
			(short)get_word(kid+4),(short)get_word(kid+6),(short)get_word(kid+28));
		fflush(log);
	}
'''


def observer_source():
    code = altar_observer().replace('PlaceAltar', 'PlaceOnRockPlate')
    code = replace_once(code, '{10, -1, 625, 226, 0, 15, 0, 1', '{10, -1, 436, 346, 0, 15, 0, 2')
    code = replace_once(code, '4, 0, 0, -1, 1, 12, 0, 3, 2, 2', '28, 0, 0, -1, 12, 12, 0, 3, 2, 2')
    code = replace_once(code, 'room=4; room<=4;', 'room=28; room<=28;')
    code = replace_once(code, '0x4f92, 13', '0x4f92, 10')
    code = replace_once(code, 'request level 13', 'request level 10')
    for site in ('0x5c16', '0x5f9e'):
        anchor = f'code2+{site} && get_word(get_long(app-0x5014)+0x218a)=='
        code = replace_once(code, anchor + '13', anchor + '10')
    code = replace_once(code, 'get_word(app-0x4fd2) == 13', 'get_word(app-0x4fd2) == 10')
    code = replace_once(code, 'placed above the chasm in native room 4', 'placed on the plate in native room 28')
    anchor = '\n\tif (frame >= 0 && (pc == code2+0x6170'
    code = replace_once(code, '(frame >= 195 && frame <= 209)', '(frame >= 139 && frame <= 146)')
    return replace_once(code, anchor, ROCK_TRACE + RETURN_TRACE + anchor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    args = parser.parse_args()
    prepare(args.source, args.destination, cpu_observer=observer_source())


if __name__ == '__main__':
    main()
