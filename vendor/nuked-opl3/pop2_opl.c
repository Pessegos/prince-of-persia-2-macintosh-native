/* Batch rendering for pop2.opl: one call renders a whole song.
 *
 * Part of the PoP2 port, not of upstream Nuked OPL3. Like the library it
 * links, it may be redistributed under the GNU Lesser General Public
 * License, version 2.1 or later (LICENSE in this folder).
 */
#include <stdint.h>
#include <stdlib.h>

#include "opl3.h"

#if defined(_WIN32)
#define POP2_EXPORT __declspec(dllexport)
#else
#define POP2_EXPORT __attribute__((visibility("default")))
#endif

/* The interface revision pop2.opl expects. */
POP2_EXPORT int pop2_opl_version(void)
{
    return 1;
}

/* Render `frames` stereo frames at `rate` Hz into `out` (interleaved 16-bit).
 * Before frame times[i], register regs[i] (0x000-0x1ff) is written with
 * values[i]; the times ascend. Returns 0, or -1 when out of memory. */
POP2_EXPORT int pop2_opl_render(uint32_t rate, const uint32_t *times, const uint16_t *regs,
                                const uint8_t *values, uint32_t count, int16_t *out,
                                uint32_t frames)
{
    opl3_chip *chip = calloc(1, sizeof *chip);
    uint32_t done = 0, next = 0;

    if (chip == NULL)
        return -1;
    OPL3_Reset(chip, rate);
    /* Inspect the entire song before the first sample. Even one late
       OPL3 write needs all operators running from reset. */
    chip->pop2_opl2_only = 1;
    for (uint32_t i = 0; i < count; ++i) {
        if (regs[i] >= 0x100) {
            chip->pop2_opl2_only = 0;
            break;
        }
    }
    for (;;) {
        while (next < count && times[next] <= done) {
            OPL3_WriteReg(chip, regs[next], values[next]);
            next++;
        }
        if (done >= frames)
            break;
        uint32_t until = next < count && times[next] < frames ? times[next] : frames;
        OPL3_GenerateStream(chip, out + 2 * (size_t)done, until - done);
        done = until;
    }
    free(chip);
    return 0;
}
