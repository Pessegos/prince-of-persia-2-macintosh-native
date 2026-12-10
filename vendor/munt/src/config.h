/* The port's fixed configuration of libmt32emu (upstream generates this file
 * from config.h.in with CMake). The library is compiled into pop2mt32 with the
 * C++ API only and nothing of it exported; pop2_mt32.cpp exports the port's
 * own batch interface.
 */

#ifndef MT32EMU_CONFIG_H
#define MT32EMU_CONFIG_H

#define MT32EMU_VERSION      "2.8.4"
#define MT32EMU_VERSION_MAJOR 2
#define MT32EMU_VERSION_MINOR 8
#define MT32EMU_VERSION_PATCH 4

#define MT32EMU_EXPORTS_TYPE 0

#define MT32EMU_WITH_VERSION_TAGGING 0

#endif /* #ifndef MT32EMU_CONFIG_H */
