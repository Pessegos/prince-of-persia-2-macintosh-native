/* The port's batch interface to libmt32emu: one call identifies a ROM image,
 * another renders a whole song from the MIDI bytes an MPU-401 sent to the
 * MT-32, each with its time. Distributed under the same licence as
 * libmt32emu, the GNU Lesser General Public License, version 2.1 or later.
 */

#include <cstddef>
#include <cstdint>
#include <cstring>

#include "src/File.h"
#include "src/MidiStreamParser.h"
#include "src/ROMInfo.h"
#include "src/Synth.h"

#if defined _WIN32
#  define POP2_EXPORT extern "C" __declspec(dllexport)
#else
#  define POP2_EXPORT extern "C" __attribute__((visibility("default")))
#endif

using namespace MT32Emu;

namespace {

const int INTERFACE_VERSION = 1;

enum Result {
	OK = 0,
	CONTROL_ROM_UNUSABLE = 1,
	PCM_ROM_UNUSABLE = 2,
	SYNTH_DID_NOT_OPEN = 3,
	BAD_ARGUMENTS = 4
};

// Keeps the library quiet and remembers the last message shown on the LCD.
class Reporter : public ReportHandler {
public:
	char lcd[24];

	Reporter() {
		lcd[0] = 0;
	}

	void printDebug(const char *, va_list) {}

	void showLCDMessage(const char *message) {
		std::strncpy(lcd, message, sizeof lcd - 1);
		lcd[sizeof lcd - 1] = 0;
	}
};

const ROMImage *makeImage(const uint8_t *first, uint32_t firstSize, const uint8_t *second, uint32_t secondSize,
		ArrayFile *&firstFile, ArrayFile *&secondFile) {
	firstFile = new ArrayFile(first, firstSize);
	if (second == NULL) return ROMImage::makeROMImage(firstFile);
	secondFile = new ArrayFile(second, secondSize);
	return ROMImage::makeROMImage(firstFile, secondFile);
}

void freeImage(const ROMImage *image, ArrayFile *firstFile, ArrayFile *secondFile) {
	if (image != NULL) ROMImage::freeROMImage(image);
	delete firstFile;
	delete secondFile;
}

} // namespace

POP2_EXPORT int pop2_mt32_version(void) {
	return INTERFACE_VERSION;
}

/* What a ROM image is, by its size and SHA-1: -1 if libmt32emu does not know
 * it, else 0 for a PCM ROM or 1 for a control ROM. `pairType` receives 0 for a
 * complete image, else the half it is (1 low, 2 high, 3 even bytes, 4 odd
 * bytes); `name` receives libmt32emu's short name ("ctrl_mt32_1_07").
 */
POP2_EXPORT int pop2_mt32_identify(const uint8_t *data, uint32_t size, char *name, uint32_t nameSize,
		int *pairType) {
	if (data == NULL || name == NULL || nameSize == 0 || pairType == NULL) return -1;
	ArrayFile file(data, size);
	const ROMInfo *info = ROMInfo::getROMInfo(&file);
	if (info == NULL || info->type == ROMInfo::Reverb) return -1;
	std::strncpy(name, info->shortName, nameSize - 1);
	name[nameSize - 1] = 0;
	*pairType = int(info->pairType);
	return info->type == ROMInfo::PCM ? 0 : 1;
}

/* Renders `frames` stereo frames at the rate of the accurate analogue
 * output (48000 Hz) into `output`, as floats where 1.0 is a 16-bit sample's
 * full scale. Unlike 16-bit output, they are not clipped.
 *
 * The control and PCM ROMs are each one complete image, or two halves (the
 * second pointer is NULL for a complete image). Event i is the MIDI bytes
 * bytes[offsets[i]] to bytes[offsets[i] + lengths[i]], which reach the MIDI
 * input at times[i], counted in the synthesizer's 32000 Hz samples; times
 * must not decrease. The bytes take the time a MIDI cable takes to carry
 * them (31250 baud), SysEx included. `lcd`, when given, receives the last
 * message shown on the LCD.
 */
POP2_EXPORT int pop2_mt32_render(
		const uint8_t *control, uint32_t controlSize, const uint8_t *control2, uint32_t control2Size,
		const uint8_t *pcm, uint32_t pcmSize, const uint8_t *pcm2, uint32_t pcm2Size,
		const uint32_t *times, const uint32_t *offsets, const uint32_t *lengths, uint32_t count,
		const uint8_t *bytes, float *output, uint32_t frames, char *lcd, uint32_t lcdSize) {
	if (control == NULL || pcm == NULL || output == NULL || (count && (times == NULL || offsets == NULL
			|| lengths == NULL || bytes == NULL))) {
		return BAD_ARGUMENTS;
	}
	ArrayFile *controlFile = NULL, *controlFile2 = NULL, *pcmFile = NULL, *pcmFile2 = NULL;
	const ROMImage *controlImage = makeImage(control, controlSize, control2, control2Size, controlFile, controlFile2);
	const ROMImage *pcmImage = makeImage(pcm, pcmSize, pcm2, pcm2Size, pcmFile, pcmFile2);
	int result = OK;
	if (controlImage == NULL || controlImage->getROMInfo() == NULL
			|| controlImage->getROMInfo()->type != ROMInfo::Control) {
		result = CONTROL_ROM_UNUSABLE;
	} else if (pcmImage == NULL || pcmImage->getROMInfo() == NULL || pcmImage->getROMInfo()->type != ROMInfo::PCM) {
		result = PCM_ROM_UNUSABLE;
	}
	if (result == OK) {
		Reporter reporter;
		Synth synth(&reporter);
		synth.setMIDIEventQueueSize(32768);
		// Floats throughout: the 16-bit renderer clips the loudest songs.
		synth.selectRendererType(RendererType_FLOAT);
		if (!synth.open(*controlImage, *pcmImage, AnalogOutputMode_ACCURATE)
				|| synth.getStereoOutputSampleRate() != 48000) {
			result = SYNTH_DID_NOT_OPEN;
		} else {
			synth.setMIDIDelayMode(MIDIDelayMode_DELAY_ALL);
			DefaultMidiStreamParser parser(synth);
			uint32_t done = 0;
			for (uint32_t index = 0; index < count; index++) {
				// The output runs at 3/2 of the synthesizer's rate: render up to
				// the event, so the queue holds only what is about to play.
				uint64_t due = uint64_t(times[index]) * 3 / 2;
				if (due > frames) due = frames;
				if (due > done) {
					synth.render(output + 2 * size_t(done), uint32_t(due - done));
					done = uint32_t(due);
				}
				parser.setTimestamp(times[index]);
				parser.parseStream(bytes + offsets[index], lengths[index]);
			}
			if (frames > done) synth.render(output + 2 * size_t(done), frames - done);
			synth.close();
			if (lcd != NULL && lcdSize) {
				std::strncpy(lcd, reporter.lcd, lcdSize - 1);
				lcd[lcdSize - 1] = 0;
			}
		}
	}
	freeImage(controlImage, controlFile, controlFile2);
	freeImage(pcmImage, pcmFile, pcmFile2);
	return result;
}
