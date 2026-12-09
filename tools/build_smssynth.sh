#!/bin/sh
# Build the MIDI renderer (smssynth) for Linux or macOS from upstream source.
#
# Windows uses the vendored smssynth.exe from resource_dasm v2026-09-03. This
# builds the same release (and the phosg revision of that day) natively and
# installs it as vendor/smssynth/smssynth. It is only needed to import the
# game files; gameplay never starts it.
#
# Needs: git, cmake (3.22+), a C++23 compiler (GCC 13+ or Clang/Xcode 15+)
# and zlib headers. Debian/Ubuntu: sudo apt install git cmake g++ zlib1g-dev
# Fedora: sudo dnf install git cmake gcc-c++ zlib-devel
# Arch/SteamOS: sudo pacman -S git cmake gcc zlib   macOS: xcode-select --install; brew install cmake
#
# SMSSYNTH_STATIC_RUNTIME=1 links libstdc++ statically (portable Linux builds).
set -eu

RESOURCE_DASM_TAG=v2026-09-03
PHOSG_COMMIT=870392c052327950fc5c907076fb051d3316a7ad

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
WORK=${SMSSYNTH_WORK:-"$ROOT/rendered/smssynth-build"}
TARGET="$ROOT/vendor/smssynth/smssynth"
JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 2)

for tool in git cmake c++; do
    command -v "$tool" >/dev/null 2>&1 || { echo "Missing $tool (see the top of $0)." >&2; exit 1; }
done

rm -rf "$WORK"
mkdir -p "$WORK"
cd "$WORK"
git clone --quiet https://github.com/fuzziqersoftware/phosg.git phosg
git -C phosg checkout --quiet "$PHOSG_COMMIT"
git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$RESOURCE_DASM_TAG" \
    https://github.com/fuzziqersoftware/resource_dasm.git resource_dasm

# Upstream treats every warning as an error; a newer compiler than upstream's
# must not stop the build over a new warning.
for list in phosg/CMakeLists.txt resource_dasm/CMakeLists.txt; do
    sed -e 's/ -Werror//g' -e 's| /WX||g' "$list" > "$list.tmp" && mv "$list.tmp" "$list"
done

LINK=""
if [ "${SMSSYNTH_STATIC_RUNTIME:-0}" = 1 ] && [ "$(uname -s)" = Linux ]; then
    LINK="-static-libstdc++ -static-libgcc"
fi

cmake -S phosg -B phosg/build -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$WORK/prefix" -DCMAKE_EXE_LINKER_FLAGS="$LINK" >/dev/null
cmake --build phosg/build --parallel "$JOBS" >/dev/null
cmake --install phosg/build >/dev/null

cmake -S resource_dasm -B resource_dasm/build --no-warn-unused-cli -DCMAKE_BUILD_TYPE=Release -DDISABLE_SDL=1 \
    -DCMAKE_PREFIX_PATH="$WORK/prefix" -Dphosg_DIR="$WORK/prefix/lib/cmake/phosg" \
    -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_EXE_LINKER_FLAGS="$LINK" >/dev/null
cmake --build resource_dasm/build --parallel "$JOBS" --target smssynth >/dev/null

cp resource_dasm/build/smssynth "$TARGET.tmp"
chmod 755 "$TARGET.tmp"
mv "$TARGET.tmp" "$TARGET"
cd "$ROOT"
rm -rf "$WORK"
echo "Installed $TARGET"
