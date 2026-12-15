# Release notes: ps2recomp, Ace Combat Zero

> This project is free and is never sold. The only official source is
> <https://github.com/Midwestraxx/ACZ-Recomp-of-the-Roundtable>; if you paid for it, you were scammed. It is not affiliated with
> or endorsed by Bandai Namco, and it includes no game files: you need your
> own copy of the PS2 disc. Builds from other sites are not from this project
> and may be modified or unsafe.

## Version 1.1

**New**

- **Remastered cutscenes:** the pictures of all 53 movies can be replaced, and
  `tools/movies/install_movies.py` installs brucecrossan's *FMV's Remastered*
  from your own download. See `docs/HD_MOVIES.md`.
- **Wider field of view** in flight, up to 30 degrees, in every camera view (F4
  > Display; off by default).
- **Cobra and kulbit** (F4 > Trial; off by default). The idea, behaviour and
  starting values are from the PC mod ACZ Enhanced Gunplay by Volcano Water,
  Gamingroach and SuperOstrich.
- **Updates:** the game looks for a new version when it starts, and can download
  it and rebuild itself (README, "Updating"). It can be turned off.
- **Start message:** for the first 10 seconds, the top right of the screen says
  how to open the menu and whether a newer version is available.

**Fixed**

- **A small T in place of every space in the subtitles.** Version 1.0's texture
  installer caused this for players who installed PhantomPhanatic's pack with it
  and had Pillow. It drew a letter under the name of the font's space. To fix it,
  run `install_packs.py` again, or delete the folder
  `texture_replacements\ACZ-pack-extras`.

**Known limits**

- Not every remastered cutscene has been watched in the game yet. The ending's
  picture drifts by about 0.2 seconds.
- The results screen after a mission still has a black background in place of the
  replay.

**Coming from 1.0:** extract the new zip over the old folder, replace the files,
and run `Setup-ACZero.bat` again. Saves and settings stay.

## What this is built on

This repository continues **ps2recomp: Ace Combat 5** by **sal063**
(<https://github.com/sal063/Ace-Combat-5-Static-recompilation>, Apache-2.0). The
first commit of this branch is sal063's code as of their commit `625ac19`
("Performence overhaul").

## How this release is laid out

The port is applied on top of that first commit as a short
series of themed commits.

## What was added to the original project in version 1.0

- **AC Zero port.** Per-game addresses in `runtime/include/ps2_game.h`,
  recompiler inputs in `config/zero/`, and analysis of the AC Zero
  executable in `tools/zero_analysis/`. The AC Zero tables were first
  carried over from the original project's AC5 ones.
- **Ace Combat Zero only.** The last commit removes the AC5 build target and
  the code that only worked with AC5's executable (symbol-porting tools,
  AC5 hooks, the AC5 widescreen patch, the native renderer's AC5 layers).
  The commit before it still has them.
- **Boot and save fixes found while bringing AC Zero up:** module lookup by
  name, NUFILE completion size, thread priority of the main thread, memory
  card detection and completion timing, a larger GS page shadow pool, texture
  store eviction instead of dropping new textures, and an optional setting to
  keep the draws of fields the renderer had not taken yet.
- **VU1 microprograms** of AC Zero compiled to C (optional step, local only).
- **Settings menu:** ambient occlusion (experimental) with fog fade, aircraft
  shine and floor glint sliders, debanding, texture dump and replacement
  (PCSX2-named packs, optional HD detail), and the **Timing** and **Trial**
  tabs. A new install starts on the High preset (3x) on a graphics card, Medium
  (2x) on integrated graphics, in borderless
  fullscreen, with Normal debanding, ambient occlusion at 0.35 and the Replay
  jet fix on; the full list is in the README.
- **Trial options:** smaller transparency copies, skipping repeated texture
  conversion, Replay jet fix.
- **Textures tab:** keep the game's shading on ground-tile packs (on), and a
  flat pause-menu shade for packs that show a grid there (on for the pause
  menu only by default; the radar keeps the pack's look unless set to Flat).
- **Controls:** analog L1/R1/L2/R2 (JackerGamer, upstream pull request #21),
  Modern (default) and Classic controller layouts, F12 screenshots, Esc asks before
  quitting (JackerGamer, #20), debugging keys behind a setting.
- **Saves:** import an AC Zero save from a PCSX2 memory card with
  `tools/import_pcsx2_save.py` (JackerGamer, #23).
- **Sound:** an optional 5.1 upmix (F4 > Audio, needs a 6-channel device),
  with the game's own Sound option set to Surround for 5.1 and Stereo
  otherwise (Match the game's Sound option),
  and a fix: the sound driver started in mono mode, so every sound was mono
  even with the game's Sound option on Surround.
- **Setup:** `Setup-ACZero.bat` and `tools/setup/setup_aczero.py` build the
  game from the player's own disc image (`docs/SETUP.md`). The batch file
  downloads a private copy of the build tools (MSYS2, checked against a fixed
  SHA-256) into `.tools` when none are installed: no installs, no
  administrator rights. The compiled shaders are in the repository, so no
  Vulkan SDK is needed (`tools/check_shaders.py` keeps them in step).
- **Content audit:** `tools/audit/content_audit.py` checks every tracked file
  and every commit for material from the game (`docs/CONTENT_AUDIT.md`).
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
