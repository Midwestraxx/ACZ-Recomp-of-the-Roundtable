# Setting up Ace Combat Zero from your own disc

One script takes your disc image and produces a working build. The repository
stores only our source, configs, patches and tools. The game's executable, the
C code generated from it, and the build all live in a separate output folder.

```powershell
python tools\setup\setup_aczero.py --iso "C:\path\to\Ace Combat Zero - The Belkan War (USA).iso"
```

Run it from a PowerShell terminal in a checkout of this repository. It needs
only Python 3 (standard library). Add `--dry-run` first to see what it would do:
it checks your tools and reads the disc, but writes nothing.

**One-click alternative:** `Setup-ACZero.bat` (repository root) runs
`tools\setup\setup_windows.ps1`, which checks for every tool in the table below,
offers to install each missing one with winget (it asks first; `-Yes` skips the
questions), asks for the ISO and then runs `setup_aczero.py`. Options:
`-Iso <path>`, `-Jobs N`, `-Yes`, `-DryRun`. It installs MSYS2 to `C:\msys64`
(or `MSYS2_ROOT`), the Vulkan SDK (administrator prompt) and Python 3.13 if
missing.

## What you need installed first

`setup_aczero.py` itself never downloads or installs anything (only
`Setup-ACZero.bat` offers to). If something is missing, it
says exactly what and how to get it, then stops.

| Tool | Notes |
| --- | --- |
| MSYS2 UCRT64 | https://www.msys2.org/. Default location `C:\msys64`; otherwise pass `--msys2 DIR` or set `MSYS2_ROOT`. |
| gcc 15 or newer | The generated code needs the `musttail` attribute. |
| cmake, ninja, pkgconf, SDL3, zlib | In an "MSYS2 UCRT64" shell: `pacman -S --needed mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja mingw-w64-ucrt-x86_64-pkgconf mingw-w64-ucrt-x86_64-sdl3 mingw-w64-ucrt-x86_64-zlib` |
| Vulkan SDK | https://vulkan.lunarg.com/sdk/home. Provides `glslc` and sets `VULKAN_SDK`. Open a new terminal after installing. |
| Python 3.8+ | https://www.python.org/downloads/ |
| Your disc image | North American release only (executable `SLUS_213.46`). |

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

1. `tools`: checks gcc (>= 15), cmake, ninja, pkg-config/SDL3, zlib, glslc and
   the Vulkan SDK.
2. `iso`: reads the disc with a small built-in ISO 9660 reader (read only),
   extracts `SLUS_213.46` only, and checks its size and SHA-256 against the one
   the project's configuration was made from. Another region or a modified
   image stops here with a message; nothing else from the disc is copied.
3. `recomp`: runs the recompiler (`tools/ps2recomp`) with the files in
   `config/zero` into `<out>\generated-zero`. About 60 MB of C. A few minutes.
4. `build`: configures CMake and builds with Ninja, the same flags as
   `scripts\build_zero.ps1`, into `<out>\build\zero`. Shaders are compiled with glslc
   into `build\zero\shaders`.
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
- **Vulkan SDK not found.** Open a new terminal after installing it, and check
  `$env:VULKAN_SDK`.
- **Start over.** Delete `<out>` (your own folder) or use `--force`.

Per-step logs: `<out>\logs`.

## What is and is not in the repository

In the repo: this script, its test, the recompiler and VU1 compiler, the
runtime, `config/zero`, and the launcher source.

Never in the repo: your disc, `SLUS_213.46`, `generated-zero`, the build, the
VU1 captures and the compiled VU1 programs. The script writes only inside
`--out`. The default `build\aczero` is already ignored by git.

## Tests

`python tools\setup\test_setup.py` tests the ISO reader and the hash check on a
tiny synthetic disc built on the fly. It needs no game data.
