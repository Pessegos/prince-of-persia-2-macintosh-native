#!/bin/sh
# Run in an empty build directory with the source archives from the ZIP.
# This same script ships in the corresponding-source ZIP and works offline.
set -eu
export LC_ALL=C
unset PKG_CONFIG_PATH
prefix=$PWD/prefix
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
jobs=${JOBS:-4}
vpx_target=generic-gnu
case "$(uname -s)" in
    MINGW*|MSYS*)
        # Strip at link time. A separate GNU strip pass adds the current
        # time back into the PE header even with --no-insert-timestamp.
        tar -xf libvpl-2.15.0.tar.gz
        # Include the MinGW headers before VPL's compatibility macros.
        cmake -S libvpl-2.15.0 -B vpl -G Ninja -DCMAKE_BUILD_TYPE=Release \
            -DCMAKE_CXX_STANDARD=17 -DBUILD_SHARED_LIBS=OFF -DINSTALL_EXAMPLES=OFF \
            -DCMAKE_INSTALL_PREFIX="$prefix" '-DCMAKE_CXX_FLAGS=-include windows.h'
        cmake --build vpl -j "$jobs"
        cmake --install vpl
        sed -i 's/^Libs.private:.*/Libs.private: -lstdc++/' "$prefix/lib/pkgconfig/vpl.pc"
        vpx_target=x86_64-win64-gcc
        set -- --enable-mediafoundation --enable-w32threads --disable-stripping \
            --enable-libvpl --enable-d3d11va --enable-dxva2 \
            --enable-encoder=h264_mf,aac_mf,h264_qsv '--extra-ldflags=-static -s -Wl,--no-insert-timestamp'
        program=ffmpeg.exe ;;
    Darwin)
        export MACOSX_DEPLOYMENT_TARGET=${MACOSX_DEPLOYMENT_TARGET:-13.3}
        set -- --enable-audiotoolbox --enable-videotoolbox --enable-pthreads --disable-x86asm \
            --enable-encoder=h264_videotoolbox,aac_at
        program=ffmpeg ;;
    Linux)
        vpx_target=x86_64-linux-gcc
        set -- --enable-pthreads
        program=ffmpeg ;;
    *) echo 'Build on Windows with MSYS2, macOS or Linux.' >&2; exit 1 ;;
esac

if test "$vpx_target" != generic-gnu; then
    tar -xf nv-codec-headers-12.1.14.1.tar.gz
    make -C nv-codec-headers-n12.1.14.1 PREFIX="$prefix" install
    tar -xf mingw-w64-x86_64-amf-headers-1.5.3-1-any.pkg.tar.zst mingw64/include/AMF mingw64/share/licenses
    set -- "$@" --enable-ffnvcodec --enable-nvenc --enable-amf \
        --enable-encoder=h264_nvenc,h264_amf --extra-cflags=-I../mingw64/include
fi

tar -xf libvpx-1.17.0.tar.gz
tar -xf opus-1.6.1.tar.gz
tar -xf ffmpeg-9.1.tar.xz
mkdir vpx opus
# VP9 realtime encoding. Dispatch at runtime on x64, portable C on macOS.
(
    cd vpx
    # libvpx embeds its configure line. Pass the private install path to
    # make instead of recording the build machine's directory in the binary.
    ../libvpx-1.17.0/configure --target="$vpx_target" \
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
        --disable-shared --enable-static --enable-small --enable-ffmpeg \
        --enable-protocol=file,pipe --enable-demuxer=matroska,rawvideo,pcm_s16le \
        --enable-decoder=rawvideo,pcm_s16le --enable-filter=scale,aresample \
        --enable-muxer=mp4 --enable-bsf=setts --pkg-config-flags=--static \
        --enable-libopus --enable-libvpx --enable-encoder=libvpx_vp9,libopus "$@"
    make -j"$jobs" "$program"
)
