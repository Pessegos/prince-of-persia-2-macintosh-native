"""Build a hidden System 7 observer for the level-13 altar acquisition."""

import argparse
from pathlib import Path

from tools.prepare_final_palace_observer import CPU_OBSERVER, prepare, replace_once


PLACE_ALTAR = r'''LOCALPROC PlaceAltar(CPTR app)
{
	static const short standing[31] = {10, -1, 625, 226, 0, 15, 0, 1, 0, 0, 0,
		4, 0, 0, -1, 1, 12, 0, 3, 2, 2};
	unsigned i;
	for (i=0; i<31; ++i) put_word(app-0x50d2+i*2, standing[i]);
	put_long(app-0x18fc,1);
	put_long(0x156,1);
}

'''


def observer_source():
    start = CPU_OBSERVER.index('LOCALPROC PlacePalace(')
    end = CPU_OBSERVER.index('LOCALPROC PalaceActor(', start)
    code = CPU_OBSERVER[:start] + PLACE_ALTAR + CPU_OBSERVER[end:]
    code = replace_once(code, 'room=7; room<=8;', 'room=4; room<=4;')
    code = replace_once(code, 'scenery %d",(short)get_word(app-0x349a)',
                        'scenery %d altar=%d method=%d timer=%d",(short)get_word(app-0x349a), '
                        '(short)get_word(app-0x4fd4), (short)get_word(app-0x500e), '
                        '(short)get_word(app-0x4fcc)')
    code = replace_once(code, 'put_word(app-0x4f92, 14);', 'put_word(app-0x4f92, 13);')
    code = replace_once(code, 'request level 14', 'request level 13')
    code = code.replace('get_word(get_long(app-0x5014)+0x218a)==14',
                        'get_word(get_long(app-0x5014)+0x218a)==13')
    start = code.index('\t\tCPTR kid = app-0x50d2;')
    end = code.index('\tif (phase<=0)', start)
    code = code[:start] + r'''
		PlaceAltar(app);
		phase=1;
		fputs("placed above the chasm in native room 4\n", log);
		fflush(log);
	}
''' + code[end:]
    code = replace_once(code, 'get_word(app-0x4fd2) == 14', 'get_word(app-0x4fd2) == 13')
    code = replace_once(code, 'if (frame >= 360) exit(4);', 'if (frame >= length) exit(0);')
    code = replace_once(code, '((frame >= 142 && frame <= 148) || (frame >= 168 && frame <= 194))',
                        '(frame >= 195 && frame <= 209)')
    code = replace_once(code, '\n\t\tCPTR front = get_long(app-0x4ca6);', '')
    code = replace_once(code, 'if (item < front || item >= front+38*get_word(app-0x482c)) return;',
                        'if (get_word(item+24)<4075 || get_word(item+24)>4091) return;')
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='clean Mini vMac DX 5952ad7 source directory')
    parser.add_argument('destination', type=Path, help='new directory for the instrumented build')
    args = parser.parse_args()
    prepare(args.source, args.destination, cpu_observer=observer_source())


if __name__ == '__main__':
    main()
