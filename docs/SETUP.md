# Setting up Ace Combat Zero from your own disc

You need Windows 10 or 11 (64-bit), a graphics driver with Vulkan (any
current AMD, NVIDIA or Intel driver), your own disc image of the North American
release (executable `SLUS_213.46`), an internet connection for the first run,
and about 3 GB of free disk space.

The disc image must be an extracted `.iso`. If it came in a `.zip`, `.7z` or
`.rar`, extract it first (right-click > Extract All for a `.zip`; 7-Zip for the
others); setup refuses an archive and asks again. Keep the `.iso` where it is
after setup: the game reads it each time it starts. If you move it, put its
new path on the first line of `disc_path.txt` next to `AceCombatZero.exe`.

**Double-click `Setup-ACZero.bat`** in the repository folder. It:

1. downloads the build tools into `.tools\msys64` inside this folder, if you do
   not already have MSYS2. They are a private copy of MSYS2 with GCC, CMake,
   Ninja, SDL3, zlib, the Vulkan headers and Python: about 40 MB for the base
   (checked against a fixed SHA-256) and about 300 MB of packages. Nothing is
   installed in Windows and no administrator rights are needed;
2. asks for your ISO and builds the game from it (`setup_aczero.py`, below);
3. offers to delete `.tools` afterwards. The game does not need it; setup
   downloads it again if you ever rebuild.

Then double-click `build\aczero\AceCombatZero.exe`. Options for the batch file:
`-Iso <path>`, `-Jobs N`, `-Yes` (answer yes to every question), `-DryRun`,
`-KeepTools`, `-RemoveTools`, `-ShaderCompiler` (see "Changing the shaders").

No Vulkan SDK is needed: the shaders come compiled in `runtime/shaders/spv`
(built from the project's own sources in `runtime/shaders`; the shader
compiler gives the same bytes on every machine, and `tools/check_shaders.py`
checks that they match).

## Updating

The game looks for a newer release when it starts (F4 > Quick turns that off) and
offers an **Update** button at the top of the settings menu. The button closes
the game and runs `tools/setup/update_windows.ps1`, which you can also start by
double-clicking `Update-ACZero.bat`. It:

1. downloads the release's zip from this project's GitHub page into
   `build\update` and checks it against the SHA-256 GitHub gives for it;
2. replaces the project files that changed, keeping the old ones in
   `build\update\version-<old>`;
3. runs the new version's `Setup-ACZero.bat` steps with the disc image named in
   `build\aczero\disc_path.txt`. Only what changed is built again. Build tools
   it has to download are removed afterwards; tools you kept stay;
4. offers to start the game.

Saves, settings, texture packs and movies are not touched. If a step fails, the
old project files and the old game are put back. If the window is closed or the
PC is turned off during the build, the next run finishes it first, and the menu
says so. If you changed project files yourself, your versions are in the
`version-<old>` folder.

`Update-ACZero.bat -Zip "C:\path\to\release.zip"` installs a release you
downloaded yourself. A git checkout is left alone: use `git pull`, then
`Setup-ACZero.bat`.

Version 1.0 has no updater. Extract the new zip over the old folder, replace the
files, and run `Setup-ACZero.bat` again.

## Using tools you already have

The repository stores only our source, configs, patches and tools. The game's
executable, the C code generated from it, and the build all live in a separate
output folder. With the tools below installed, run the setup script directly
from a PowerShell terminal in a checkout of this repository:

```powershell
python tools\setup\setup_aczero.py --iso "C:\path\to\Ace Combat Zero - The Belkan War (USA).iso"
```

Add `--dry-run` first to see what it would do: it checks your tools and reads
the disc, but writes nothing. `setup_aczero.py` itself never downloads or
installs anything; if something is missing, it says what and how to get it,
then stops. `Setup-ACZero.bat` uses an MSYS2 in `MSYS2_ROOT` or `C:\msys64` when
there is one, and asks before installing packages in it.

| Tool | Notes |
| --- | --- |
| MSYS2 UCRT64 | https://www.msys2.org/. Default location `C:\msys64`; otherwise pass `--msys2 DIR` or set `MSYS2_ROOT`. |
| gcc 15 or newer | The generated code needs the `musttail` attribute. |
| cmake, ninja, pkgconf, SDL3, zlib, Vulkan headers and loader | In an "MSYS2 UCRT64" shell: `pacman -S --needed mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja mingw-w64-ucrt-x86_64-pkgconf mingw-w64-ucrt-x86_64-sdl3 mingw-w64-ucrt-x86_64-zlib mingw-w64-ucrt-x86_64-vulkan-headers mingw-w64-ucrt-x86_64-vulkan-loader` |
| Python 3.8+ | https://www.python.org/downloads/, or `mingw-w64-ucrt-x86_64-python` in MSYS2. |
| glslc (optional) | Only to change shaders: the Vulkan SDK or `mingw-w64-ucrt-x86_64-shaderc`. After a change, run `python tools\check_shaders.py --update` and commit `runtime/shaders/spv`. |
| Your disc image | North American release only (executable `SLUS_213.46`). |

## Changing the shaders

The shaders are the project's own GLSL in `runtime/shaders/` (`gs.*` draws the
game's graphics, `present.*` puts the picture on screen with the
post-processing, `ao.frag` is the ambient occlusion, and so on). The game reads
the compiled files from the `shaders` folder next to `aczero.exe`.

What you need: the shader compiler `glslc`, from either

- `Setup-ACZero.bat -ShaderCompiler`: adds MSYS2's `shaderc` package to the
  private tools in `.tools` and keeps them; or
- your own MSYS2: `pacman -S --needed mingw-w64-ucrt-x86_64-shaderc`; or
- the Vulkan SDK (https://vulkan.lunarg.com/sdk/home).

Then:

1. Edit the shader in `runtime/shaders/`.
2. Rebuild: run `Setup-ACZero.bat` again (it only redoes what changed), or
   `cmake --build build\aczero\build\zero`. When CMake finds `glslc` it
   compiles the shaders from `runtime/shaders/`; without it, it copies the
   ones in `runtime/shaders/spv/`, so an edit has no effect until `glslc` is
   installed. The build's first lines say which (`Shaders: compiled with ...`).
3. Play and check the log (`aczero_log.txt`) for shader or pipeline errors.
   The pipeline cache (`aczero_pipelines.*`) notices the change by itself.
4. To share the change: `python tools\check_shaders.py --update` rewrites
   `runtime/shaders/spv/` from the sources, then commit both. Without
   `--update`, the script fails if the compiled copies no longer match, and
   `tools/run_checks.py` runs it whenever `glslc` is installed.

To add a shader, also add its file name to the `foreach(SH ...)` list in
`CMakeLists.txt` and load it in `runtime/src/ps2_video.c`.

Changing the rest of the runtime (`runtime/src`, C and C++) needs nothing
beyond the tools the setup already uses: edit, then rebuild as in step 2.
`CODING_RULES.md` says where code goes and how it is tested; keep
`.tools` (`-KeepTools`) so rebuilds do not download the tools again.

## Options

| Option | Meaning |
| --- | --- |
| `--iso PATH` | Your disc image (or set `ACZERO_ISO`). Opened read only. |
| `--out DIR` | Where everything goes. Default `build\aczero` inside the repo (git-ignored). |
| `--jobs N` | Parallel compile jobs. Default is half your cores, at most 6. Use `1` if memory is tight. |
| `--stage NAME` | Run just that stage. |
| `--skip-vu1` | Leave the optional VU1 upgrade out of the run and the summary. |
| `--dry-run` | Check and report; write nothing. |
| `--yes` | Do not ask before starting the game in the capture and verify stages. |
| `--msys2 DIR` | MSYS2 root. |
| `--force` | Forget stage markers (only inside `--out`) and redo everything. |

## The stages

A plain run does these in order. Each is safe to repeat; finished work is
skipped, and an interrupted run resumes (ninja continues the build where it
stopped).

1. `tools`: checks gcc (>= 15), cmake, ninja, pkg-config/SDL3, zlib and the
   Vulkan headers; glslc is used when present.
2. `iso`: reads the disc with a small built-in ISO 9660 reader (read only),
   extracts `SLUS_213.46` only, and checks its size and SHA-256 against the one
   the project's configuration was made from. Another region or a modified
   image stops here with a message; nothing else from the disc is copied.
3. `recomp`: runs the recompiler (`tools/ps2recomp`) with the files in
   `config/zero` into `<out>\generated-zero`. About 60 MB of C. A few minutes.
4. `build`: configures CMake and builds with Ninja, the same flags as
   `scripts\build_zero.ps1`, into `<out>\build\zero`. Shaders are compiled with glslc,
   or copied from `runtime/shaders/spv`, into `build\zero\shaders`.
5. `package`: copies `SDL3.dll`, `libwinpthread-1.dll`, `libiconv-2.dll` (and any
   other MSYS2 DLL the exe turns out to need) next to `aczero.exe`, builds the
   `AceCombatZero.exe` launcher in `<out>`, and writes `disc_path.txt`.
6. `vu1-build`: rebuilds the VU1 programs from your executable (below).
7. `summary`: prints where everything is.

Double-click `<out>\AceCombatZero.exe` to play. Logs are written to
`aczero_log.txt` in `<out>`; memory-card saves stay under `<out>` and the settings file next to `aczero.exe`.

### VU1 programs

The PS2's VU1 runs small vector programs that the game uploads while it runs.
Their code is stored in the game's executable, so the `vu1-build` stage cuts
them out of your own disc using `config/zero/vu1_recipe.json` (positions and
entry points only, no game code), translates them to C and rebuilds. No play
session is needed.

The list covers the programs seen in the sessions it was made from. A program it
misses still runs, through the slower interpreter. To add more:

1. `--stage vu1-capture`: starts the game with recording on. Play, then quit
   normally (Esc, then Enter); programs are written only on a normal exit. Sessions are kept
   under `<out>\vu_captures`.
2. `--stage vu1-build`: merges the list with your captures and rebuilds.
3. `--stage vu1-verify` (optional): runs every program both ways and compares.
   It must report 0 mismatched; if not, the compiled set is set aside as
   `.rejected` and `--stage build` gets you back to the interpreter.

The rebuilt programs and captures are derived from the game's own code: they
stay in `<out>`, never in the repository.

## Time and disk

- Disk: about 0.5 GB in `<out>` (generated C 60 MB, build about 160 MB, objects
  and logs). Keep 2 GB free. The disc image is read, never copied or changed.
- Time: recompiler a few minutes. The build is the long part: it took up to
  about 45 minutes with `--jobs 1` and is much shorter with more jobs (each job
  can use 1 GB or more of memory on the big generated files). Everything after
  the first build is incremental.

## Troubleshooting

- **The game exits at once, with no window and no message.** A DLL is missing
  next to `aczero.exe`. The script copies `SDL3.dll`, `libwinpthread-1.dll` and
  `libiconv-2.dll` in the `package` stage; run `--stage package` again, and check
  `<out>\aczero_log.txt`.
- **"is not the supported disc" / "not the supported build".** Another region or
  a modified image. Only the North American release is supported.
- **Tool check fails though MSYS2 is installed.** Pass `--msys2 DIR`. Install the
  packages in a UCRT64 shell, not MSYS or MINGW64.
- **Build runs out of memory.** `--jobs 1`; rerun to resume.
- **Vulkan headers missing.** Install `mingw-w64-ucrt-x86_64-vulkan-headers` and
  `mingw-w64-ucrt-x86_64-vulkan-loader` in MSYS2 (`Setup-ACZero.bat` does this).
- **The tools download fails.** Check the connection and run `Setup-ACZero.bat`
  again; a download that does not match the expected SHA-256 is discarded.
- **Start over.** Delete `<out>` (your own folder) or use `--force`.

Per-step logs: `<out>\logs`.

## What is and is not in the repository

In the repo: this script, its test, the recompiler and VU1 compiler, the
runtime, the shaders (source and compiled), `config/zero`, and the launcher source.

Never in the repo: your disc, `SLUS_213.46`, `generated-zero`, the build, the
VU1 captures and the compiled VU1 programs. The script writes only inside
`--out` (it also freshens the dates of project files that changed since the last
build, so that they are built again). The default `build\aczero` and the `.tools` folder are ignored by git.

## Tests

`python tools\setup\test_setup.py` tests the ISO reader and the hash check on a
tiny synthetic disc built on the fly. It needs no game data.
