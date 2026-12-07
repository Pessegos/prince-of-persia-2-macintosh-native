"""System 7 replay instrumentation for the game's audio calls and emulator PCM."""

from tools.prepare_final_palace_observer import replace_once


AUDIO_OBSERVER = r'''
extern unsigned long ReplayAudioSamples(void);

LOCALPROC TraceReplayAudio(FILE *log, CPTR app, CPTR pc, CPTR code2, int frame)
{
	static CPTR code5 = 0, code16 = 0;
	static short resources[2048];
	const char *event = NULL, *bus = NULL;
	CPTR sp = m68k_areg(7), a6 = m68k_areg(6);
	int value = -1, item = 0;
	if (!code5 && get_word(app+0x3e2)==0x4ef9) code5=get_long(app+0x3e4)-0x19f8;
	if (!code16 && get_word(app+0x0fe2)==0x4ef9) code16=get_long(app+0x0fe4)-0x23cc;
	if (code16 && pc == code16+0x1c42) {
		item=(short)get_word(a6+8);
		if (item > 0 && item < 2048) resources[item]=(short)get_word(a6+10);
		return;
	}
	if (pc == code2+0x5620 && frame >= 0) {
		event="update"; bus="-";
	} else if (pc == code2+0x0298 && frame >= 0) {
		event="scene"; bus="-"; value=(short)get_word(sp+4);
	} else if (code5 && pc == code5+0x4d84) {
		event="request"; bus="effect"; value=(short)get_word(sp+4);
	} else if (code5 && pc == code5+0x4d58) {
		event="request"; bus="music"; value=(short)get_word(sp+4);
	} else if (code5 && pc == code5+0x50f6) {
		event="ambient"; bus="music"; value=(short)m68k_dreg(7);
	} else if (code16 && (pc == code16+0x24e4 || pc == code16+0x24ec)) {
		event="start"; bus=pc == code16+0x24e4 ? "music" : "effect";
		item=(short)get_word(a6+8);
	} else if (code16 && (pc == code16+0x2246 || pc == code16+0x228c
			|| pc == code16+0x2098 || pc == code16+0x20aa)) {
		event=(pc == code16+0x2098 || pc == code16+0x20aa) ? "finish" : "stop";
		bus=(pc == code16+0x228c || pc == code16+0x2098) ? "music" : "effect";
		item=(short)get_word(app-(bus[0] == 'm' ? 0x1f7a : 0x1f7c));
		if (item == 0) return;
	}
	if (event != NULL) {
		if (item > 0 && item < 2048 && resources[item]) value=resources[item];
		fprintf(log,"audio %d %d %lu %lu %s %s %d %d\n", (short)get_word(app-0x4fd2),
			frame, (unsigned long)get_long(0x16a), ReplayAudioSamples(), event, bus, value, item);
		fflush(log);
	}
}

'''


PCM_OBSERVER = r'''
static unsigned long replayAudioSamples = 0;
unsigned long ReplayAudioSamples(void);
unsigned long ReplayAudioSamples(void)
{
	return replayAudioSamples;
}

static void CaptureReplayAudio(ui4r count)
{
	static FILE *pcm = NULL;
	if (pcm == NULL) {
		FILE *format = fopen("mac-audio-format.txt", "w");
		pcm = fopen("mac-audio.pcm", "wb");
		if (pcm == NULL || format == NULL) exit(5);
		fprintf(format, "%d %d\n", SOUND_SAMPLERATE, (int)sizeof(*TheSoundBuffer));
		fclose(format);
	}
	if (fwrite(TheSoundBuffer + (TheWriteOffset & kAllBuffMask),
			sizeof(*TheSoundBuffer), count, pcm) != count) exit(5);
	replayAudioSamples += count;
}

'''


def cpu_with_audio(source):
    function = 'LOCALPROC ObservePalaceUpdate(void)'
    source = replace_once(source, function, AUDIO_OBSERVER + function)
    app_ready = '\tif (!code2 || m68k_areg(5) != app) return;'
    return replace_once(source, app_ready, app_ready + '\n\tTraceReplayAudio(log,app,pc,code2,frame);')


def video_with_audio(source, *, mute=False):
    if mute:
        # Keep the Windows device clock while submitting silence after capture.
        convert = '\t\tConvertSoundBlockToNative((tpSoundSamp)'
        source = replace_once(source, convert, '''\
		tpSoundSamp samples = (tpSoundSamp)whdr[CurFillBuffer].lpData;
		unsigned i;
		for (i=0; i<kOneBuffLen; ++i)
			samples[i] = 1U << ((8 * sizeof(*samples)) - 1);
''' + convert)
    end_write = 'GLOBALOSGLUPROC MySound_EndWrite(ui4r actL)\n{'
    return replace_once(source, end_write,
                        PCM_OBSERVER + end_write + '\n\tCaptureReplayAudio(actL);')
