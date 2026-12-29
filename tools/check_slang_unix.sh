#!/bin/sh
# Native OpenGL checks for a clean checkout, without game files.
set -eu
rustup toolchain install 1.101.0 --profile minimal --no-self-update
RUSTUP_TOOLCHAIN=1.101.0 python -m tools.build_slang_unix --with-presets
export TEST_SLANG_RUNTIME="$(python -c 'from tools.build_slang_unix import LIBRARY; print(LIBRARY)')"
export TEST_SLANG_ROOT="$PWD/shaders/shaders_slang"
export POP2_SLANG_DEBUG=1
python -m unittest -v tests.test_shader_menu tests.test_slang_unix tests.test_slang_preset tests.test_slang_worker tests.test_clip_filters
if [ "$(uname -s)" = Linux ]; then
    python -m unittest -v tests.test_clip_planes
else
    python -m unittest -v tests.test_clip_planes.VideoPlaneTests.test_external_file_reaches_both_video_formats
fi
