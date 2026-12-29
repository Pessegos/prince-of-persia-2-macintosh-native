#!/bin/sh
# A native OpenGL worker and a private preset collection, without game files.
set -eu
rustup toolchain install 1.101.0 --profile minimal --no-self-update
RUSTUP_TOOLCHAIN=1.101.0 python -m tools.build_slang_unix --with-presets
export TEST_SLANG_RUNTIME="$(python -c 'from tools.build_slang_unix import LIBRARY; print(LIBRARY)')"
export TEST_SLANG_ROOT="$PWD/shaders/shaders_slang"
export POP2_SLANG_DEBUG=1
python -m unittest -v tests.test_shader_menu tests.test_slang_unix tests.test_slang_preset tests.test_slang_worker tests.test_clip_filters
