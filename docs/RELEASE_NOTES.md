# Release notes: ps2recomp, Ace Combat Zero

## What this is built on

This repository continues **ps2recomp: Ace Combat 5** by **sal063**
(<https://github.com/sal063/Ace-Combat-5-Static-recompilation>, Apache-2.0). The
first commit of this branch is sal063's code as of their commit `625ac19`
("Performence overhaul").

## How this release is laid out

The port is applied on top of that first commit as a short
series of themed commits.

## What was added to the original project

- **AC Zero port.** `PS2_GAME` CMake option (`ac5` or `aczero`), per-game
  addresses in `runtime/include/ps2_game.h`, recompiler inputs in
  `config/zero/`, and the tools used to carry the AC5 symbol work over
  (`tools/zero_analysis/`, `tools/port_symbols/`, `analysis/`).
- **Boot and save fixes found while bringing AC Zero up:** module lookup by
  name, NUFILE completion size, thread priority of the main thread, memory
  card detection and completion timing, a larger GS page shadow pool, texture
  store eviction instead of dropping new textures, and an optional setting to
  keep the draws of fields the renderer had not taken yet.
- **VU1 microprograms** of AC Zero compiled to C (optional step, local only).
- **Settings menu:** ambient occlusion (experimental) with fog fade, aircraft
  shine and floor glint sliders, debanding, texture dump and replacement
  (PCSX2-named packs, optional HD detail), and the **Timing** and **Trial**
  tabs. All off by default, apart from replacement use as noted above.
- **Trial options:** smaller transparency copies, skipping repeated texture
  conversion, tree-edge ambient occlusion fix (draft), Replay jet fix.
- **Tools:** per-step GPU timers (`PS2_GPU_PROFILE=1`), pace and tracking logs,
  scripted hidden test runs (`tools/debug/`), a double-click launcher.
- **Docs** for each of the above, with what was measured and what was not.

## Not included, on purpose

Drafts with unverified claims (among them widescreen, bloom, 10-bit output, a
water glint slider and a detail distance setting) are not part of this release.

## Privacy and content checks

- No game code, assets, ISOs, saves, textures, captures or screenshots are
  tracked. The `config/` tables are addresses and names for the US executable,
  as in the original project.
- Local paths were replaced with placeholders or environment variables.
- `.gitignore` covers generated code (`generated/`, `generated-zero/`), VU1
  programs, ISO/7z/zip/rar, memory cards and saves, settings, caches, logs,
  textures and their dumps/replacements, captures and screenshots, builds.
