# Windows x64 CRT filters

The Windows ZIP includes two independent, editable Slang presets under
`shaders/shaders_slang/`. No RetroArch executable or game data is included.
The game starts with its own Original filter. It can run without this folder.

## CRT Aperture and CRT Royale

The manifest `slang-files.json` lists the SHA-256 of every file copied from
[libretro/slang-shaders at 16d0b66f](https://github.com/libretro/slang-shaders/tree/16d0b66f03744185bdeb674e068f7702047942e6).
The presets, all shader sources and includes, six mask textures and upstream
license and documentation are supplied unchanged. The game sets the Royale
interlace parameter in memory for progressive output.

- CRT Aperture by EasyMode declares GPL without a version number. We distribute
  the preset and shader under GPL version 2. See section 9 of the license.
- CRT Royale by TroggleMonkey, copyright 2014, declares GPL version 2 or later.
  See also the cgwg credit in `src/geometry-functions.h`. The Royale package
  includes configuration, pass wrappers, the [original mask textures](https://github.com/libretro/slang-shaders/commit/8f4886fcc3ff389f6446eed3cb63271d298e60d9)
  and [compatibility macros introduced with its license](https://github.com/libretro/slang-shaders/commit/760d334b53a74337e91fc9293a20525f11ad92ab).
  Files without separate headers are distributed as parts of the respective
  filter. See `crt/shaders/crt-royale/README.TXT` for the author's mask notes.
- The four files in `blurs/shaders/royale/` and four shared headers in
  `include/*.h` carry their own MIT notices, retained in the source files.

The full GNU GPL version 2 text for both presets is at
`shaders/shaders_slang/crt/shaders/crt-royale/LICENSE.TXT`. The filters are
provided without warranty. These terms apply to the filters independently of
the port's MIT license.

## OpenGL runtime and corresponding source

`shaders/librashader.dll` is the OpenGL-only C API of
[librashader 0.12.0](https://github.com/SnowflakePowered/librashader/tree/87e8a97b50516d997defeaa168173dcd185d4022)
by Ronny Chan and contributors. We use its Mozilla Public License 2.0 option.
The upstream source is unchanged. The game loads this library dynamically
in a separate process. Preserve these notices and source when redistributing.

Open **Sources-and-notices.zip** beside this file. It contains

- `source/librashader-0.12.0/` with the workspace sources for this build,
  Cargo.lock and the MPL 2.0 text in LICENSE.md. The alternate GPL text is
  retained. Test images, example presets and non-GL shader assets are omitted.
- The unmodified `source/persy-1.7.1.crate` (MPL 2.0) and
  `source/smartstring-1.0.1.crate` (MPL 2.0 or later). These source archives
  use tar.gz format. Their license texts also appear in `crates/`.
- `crates/INDEX.txt` with versions, declared licenses and upstream links for
  the 131 registry packages in the locked Windows build and build tools.
  Each crate retains its supplied notices, including those for glslang,
  SPIRV-Cross, Unicode and WHATWG. For packages offering Apache 2.0 as an
  alternative to MIT we use Apache 2.0. See `runtime/rust/licenses/Apache-2.0.txt`.
  Additional conditions such as BSD and Unicode notices still apply.
- `runtime/` with Rust standard library credits, MinGW-w64 runtime and
  winpthreads notices, the GCC GPL text and GCC Runtime Library Exception 3.1.
  The C++ runtime is linked statically under that exception.

## Rebuilding the DLL

Use a Windows x64 shell with Rust 1.101.0 for x86_64-pc-windows-gnu and
[WinLibs GCC 16.2.0, POSIX SEH, MSVCRT, release 3](https://github.com/brechtsanders/winlibs_mingw/releases/tag/16.2.0posix-23.1.3-14.0.0-msvcrt-r3)
on PATH. The x64 archive without LLVM has SHA-256
`62af32ea58acdea1318ea5dd8eb7017eaee694dd40b269d52a59c769dcfefb82`.
Use a short working path without spaces. Place the extracted workspace
under `src` and the toolchains under the same working directory.
Cargo downloads dependencies pinned by Cargo.lock on the first build.

```powershell
$base = (Get-Location).Path
$env:CARGO_HOME = "$base\cargo"
$env:SOURCE_DATE_EPOCH = '1704067200'
$env:RUSTFLAGS = "-C link-arg=-static -C link-arg=-Wl,--no-insert-timestamp -C strip=symbols --remap-path-prefix=$base=/build"
$env:CXXFLAGS = "-ffile-prefix-map=$base=/build"
New-Item -ItemType Directory -Path static
foreach ($lib in 'libstdc++.a', 'libwinpthread.a') {
    Copy-Item -LiteralPath (g++.exe "-print-file-name=$lib") -Destination static
}
Set-Location src
cargo rustc --locked --profile optimized --no-default-features --features runtime-opengl -p librashader-capi -- -L "native=$base/static"
objdump -p target/optimized/librashader_capi.dll | Select-String 'DLL Name|filter_chain_create'
```

Only Windows system imports and the OpenGL chain creation export should
appear. Rename the result to `librashader.dll`. The official build pins
the shipped size and SHA-256 in `pop2/slang/abi.py`. For a custom build,
review the binary and update those constants in your own source checkout.

To refresh the notice archive, run the port's `vendor/librashader/collect.py`
with Python 3.12 after compiling. Pass the extracted workspace, Cargo registry
cache directory containing the .crate files, Rust share/doc directory,
MSYS2 MinGW64 share/licenses directory and output ZIP path, in that order.
Review changes in the dependency graph and update the notice checksum in
`tools/build_slang.py` before rebuilding the game.
