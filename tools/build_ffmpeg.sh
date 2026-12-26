#!/bin/sh
# Run in a new directory containing the three original source archives.
# This same script ships in the corresponding-source ZIP and works offline.
set -eu
export LC_ALL=C
unset PKG_CONFIG_PATH
prefix=$PWD/prefix
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
jobs=${JOBS:-4}
case "$(uname -s)" in
    MINGW*|MSYS*)
        # Strip at link time. A separate GNU strip pass adds the current
        # time back into the PE header even with --no-insert-timestamp.
        set -- --enable-mediafoundation --enable-w32threads --disable-stripping \
            --enable-encoder=h264_mf,aac_mf '--extra-ldflags=-static -s -Wl,--no-insert-timestamp'
        program=ffmpeg.exe ;;
    Darwin)
        export MACOSX_DEPLOYMENT_TARGET=${MACOSX_DEPLOYMENT_TARGET:-13.3}
        set -- --enable-audiotoolbox --enable-videotoolbox --enable-pthreads \
            --enable-encoder=h264_videotoolbox,aac_at
        program=ffmpeg ;;
    Linux)
        set -- --enable-pthreads
        program=ffmpeg ;;
    *) echo 'Build on Windows with MSYS2, macOS or Linux.' >&2; exit 1 ;;
esac

tar -xf libvpx-1.17.0.tar.gz
tar -xf opus-1.6.1.tar.gz
tar -xf ffmpeg-9.1.tar.xz
mkdir vpx opus
# Only VP9 realtime encoding. The portable C target needs no assembler
# or special CPU, including on Apple silicon.
(
    cd vpx
    # libvpx embeds its configure line. Pass the private install path to
    # make instead of recording the build machine's directory in the binary.
    ../libvpx-1.17.0/configure --target=generic-gnu \
        --enable-small --enable-pic --disable-examples --disable-tools \
        --disable-unit-tests --disable-docs --disable-libyuv --disable-webm-io \
        --disable-vp8 --disable-vp9-decoder --disable-vp9-highbitdepth \
        --disable-shared --enable-realtime-only
    make -j"$jobs" PREFIX="$prefix"
    make install PREFIX="$prefix" DIST_DIR="$prefix"
)
(
    cd opus
    ../opus-1.6.1/configure --prefix="$prefix" CFLAGS=-Os --disable-shared \
        --enable-static --disable-doc --disable-extra-programs --disable-intrinsics --disable-rtcd
    make -j"$jobs"
    make install
)
(
    # Build in-tree to keep __FILE__ relative in FFmpeg's diagnostics.
    cd ffmpeg-9.1
    ./configure \
        --disable-everything --disable-autodetect --disable-network --disable-doc \
        --disable-debug --disable-avdevice --disable-ffplay --disable-ffprobe \
        --disable-shared --enable-static --enable-small --disable-x86asm --enable-ffmpeg \
        --enable-protocol=file,pipe --enable-demuxer=rawvideo,pcm_s16le \
        --enable-decoder=rawvideo,pcm_s16le --enable-filter=scale,aresample \
        --enable-muxer=mp4 --enable-bsf=setts --pkg-config-flags=--static \
        --enable-libopus --enable-libvpx --enable-encoder=libvpx_vp9,libopus "$@"
    make -j"$jobs" "$program"
)
