# Coding rules

What the cleaned code already follows and new code must keep to. The developer
build is `cmake -DPS2_DIAG=ON`.

## Where code goes

- `runtime/src/`, `runtime/include/`: what the shipped game runs: the console
  stand-ins, the renderer (`ps2_video.c`, `ps2_gs.c`, `ps2_vk_*.c`), settings
  and the menu. A normal build contains nothing else.
- `runtime/shaders/`: GLSL, compiled at build time. A shader change that alters
  what a check reads also updates that `tools/check_*.py`.
- `runtime/diag/`: tracers, capture, scripted screenshots, pacing aids, watches
  and developer keys. Compiled only with `-DPS2_DIAG=ON`. Product code reaches
  them through the empty inline stubs in `runtime/include/ps2_diag.h`, so the
  normal build has no cost and ignores their switches.
- `tools/`: everything that runs on the developer's machine and is not shipped:
  recompiler (`ps2recomp/`, `vurecomp/`), setup (`setup/`), texture pack tools
  (`texpacks/`), checks and tests (`check_*.py`, `test_*.py`).
- `tools/debug/`: analysis helpers, all behind `python tools/debug/dev.py`. A
  new helper is a module in `tools/debug/cmds/` plus one line in `dev.py`.
  A script for one finished investigation is not kept.
- `config/zero/`: the AC Zero tables (function boundaries, symbols, overrides,
  hooks). `config/` itself is the original project's AC5 data.

## PS2_DIAG rule

- A test or diagnostic aid never lives in product code. Put it in
  `runtime/diag/` with a stub in `ps2_diag.h`.
- Diagnostic code must not write `ps2_cfg` (a later menu change would save it):
  give the aid an override that the accessor reads, as `timing_env()` does.
- Environment switches are named `PS2_*`, read through `PS2_DEVENV` (developer
  build only) or `PS2_ENV`. A set override wins
  over the menu and greys the control out.
- Capture requests from another thread set a flag; the graphics thread does the
  work. Anything shared without a lock is a bug.

## Game data stays out of the repo

- The repo holds source, configs, patches, shaders, tools and notes. It never
  holds the disc, `SLUS_213.46`, code recompiled from it, textures, pictures,
  captures, snapshots, saves or memory dumps. `.gitignore` covers `build/`,
  `generated*/`, `captures/`, `*.ppm`, `*.png`, `*.bin`; do not work around it.
- `tools/setup/setup_aczero.py` takes the user's own disc, extracts the
  executable into the output folder and recompiles it there using the tables in
  `config/zero`. Fixes to the game's behaviour are therefore overrides, hooks
  and patches described in `config/` and `runtime/` that setup applies to the
  user's own output, never edited copies of generated code.
- Tests and docs use synthetic data, or skip when the disc or generated code is
  missing. Docs quote hashes, addresses and sizes, not game assets.

## Style and process

- C is C23, built with gcc 15 or newer; keep to the surrounding style
  (4 spaces, `ps2_` prefix for public names, `static` for the rest). Python is
  standard library only wherever the existing tool is.
- One change per commit: one removal, move or fix, no behaviour change mixed
  into a move. Say in the message what was verified.
- Every commit builds `aczero` and `gsreplay` with and without `PS2_DIAG`, and
  passes `python tools/run_checks.py` (set `PATH` to `C:\msys64\ucrt64\bin`;
  `--zero-generated DIR` names the generated code). Missing build coverage is
  how the `gsreplay` link once broke.
- New behaviour needs a test in `tools/` (a `test_*.py` or `check_*.py`, or a C
  test linked against the runtime file, as `texstore_test.c` does). A bug fix
  gets a test that fails without it. Settings changes extend
  `tools/test_settings.py`.
- A release needs `PS2_VERSION` in `runtime/include/ps2_version.h` raised, the tag
  `v` + that number, and one zip named `ACZ-Recomp-of-the-Roundtable-V<number>.zip`
  attached to it, with the project inside a single folder. The updater checks all
  three. The README's download link names the same zip.
- New options are off by default until tested, appear under the Trial tab, and
  document what was measured and what was not (MEASURED, CODE, INFERRED).
- Notes for a finished study are shortened to findings and numbers that explain
  a decision, and kept with the development notes, outside the repository.
  Credit and licence text
  (`NOTICE`) is never trimmed.
