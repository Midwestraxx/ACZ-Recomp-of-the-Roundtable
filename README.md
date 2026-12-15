# ACZ-Recomp-of-the-Roundtable

A static recompilation tool, and custom graphics and sound improvements, for Ace Combat Zero maintained by [Midwestraxx](https://github.com/Midwestraxx). It contains no game code or assets, and it builds a Windows version of the game on your own PC from your own PS2 game copy. An unofficial fan project, not made or endorsed by the game's publisher.

## Download

**[Download version 1.1 (zip)](https://github.com/Midwestraxx/ACZ-Recomp-of-the-Roundtable/releases/download/v1.1/ACZ-Recomp-of-the-Roundtable-V1.1.zip)**

Extract it to a folder of its own, then follow [The short way](#the-short-way): double-click `Setup-ACZero.bat` and give it your own disc image. What's new is in the [release notes](docs/RELEASE_NOTES.md); other versions are on the [releases page](https://github.com/Midwestraxx/ACZ-Recomp-of-the-Roundtable/releases). If you already have version 1.0, see [Updating](#updating).

## Notice

- **Not affiliated with Bandai Namco.** Ace Combat is a trademark of Bandai Namco Entertainment; this project is not made, endorsed or supported by them. No game files are included: you need your own copy of the PS2 disc. The [content audit](docs/CONTENT_AUDIT.md) shows that the repository holds no code, data or text from the game, and lets anyone repeat the check.
- **This project is free.** It is never sold. The only official source is <https://github.com/Midwestraxx/ACZ-Recomp-of-the-Roundtable>. If you paid for it, you were scammed; please report the seller to the site that sold it.
- **Copies from anywhere else are not from this project.** Builds, installers or bundles from other sites may be modified or unsafe, and they get no support here.

This project is a derivative of **[ps2recomp: Ace Combat 5](https://github.com/sal063/Ace-Combat-5-Static-recompilation)** by **sal063** (GitHub: [sal063](https://github.com/sal063)), released under the Apache License 2.0. Nearly everything that makes this work comes from that project: the recompiler (`tools/ps2recomp/`), the VU1 recompiler, the runtime that stands in for the PS2 (GS on Vulkan, VU, SPU2, IPU, IOP, memory cards, pads), the native renderer, the settings menu, the mod layer, and the build system. Without it, this project would not exist.

The first commit of this repository is the original project's code as of its commit `625ac19` ("Performence overhaul"). Our work sits on top of it as separate commits. Please star and support the original: <https://github.com/sal063/Ace-Combat-5-Static-recompilation>.

This is an independent project. It is not affiliated with, reviewed by or endorsed by the original developer. See `NOTICE` for the full list of credits and third-party licences, and `docs/RELEASE_NOTES.md` for what was added.

## ps2recomp: Ace Combat Zero

A static recompilation tool for **Ace Combat Zero: The Belkan War** (PS2, NTSC-U, SLUS-21346) on Windows: the recompiler, its configuration for this game, the custom improvements for the game, and the runtime the result runs on. Neither the original nor the recompiled game is part of this repository; you build it yourself from your own disc.

The game's main CPU code isn't emulated. A Python tool reads the original executable and translates every function into C ahead of time. GCC then compiles that together with a runtime that stands in for the rest of the console: the GS (drawn through Vulkan), the VU vector units, SPU2 audio, the IPU for the movies, the IOP modules, memory cards and controllers. What you get at the end is a normal `aczero.exe`.

There's no game code or assets in this repo. You bring your own copy of the game and the recompiler builds the C code from it on your machine, which is why `generated-zero/` is in `.gitignore`.

## Documentation

| To... | Read |
| --- | --- |
| Set up and build the game | [docs/SETUP.md](docs/SETUP.md) (the short way is below) |
| Add HD texture packs | [docs/TEXTURE_PACKS.md](docs/TEXTURE_PACKS.md) |
| Add remastered cutscenes | [docs/HD_MOVIES.md](docs/HD_MOVIES.md) |
| See what changed | [docs/RELEASE_NOTES.md](docs/RELEASE_NOTES.md) |
| Check that no game material is included | [docs/CONTENT_AUDIT.md](docs/CONTENT_AUDIT.md) |
| Write a mod | [mods/README.md](mods/README.md) |
| Contribute code | [CODING_RULES.md](CODING_RULES.md) |
| Credits and licences | [NOTICE](NOTICE), [LICENSE](LICENSE) |

## What you need

- **The game.** The US release, serial SLUS-21346, as an extracted `.iso` file (if it came in a `.zip` or `.7z`, extract it first). Keep the ISO where it is after setup: the game reads it each time it starts. Other regions won't work because the config files are tied to addresses in the US executable.
- **64-bit Windows 10 or 11** and a GPU with a Vulkan driver.
- **An internet connection the first time** and about 3 GB of free disk space.
- **Recommended: HD texture packs.** Optional, but they make the game look far sharper (about 3.6 GB more). See [Supported mods](#supported-mods).

That's all. The build tools are downloaded for you (below). No pre-built game is distributed: every player builds their own from their own disc.

## The short way

Double-click `Setup-ACZero.bat` in the repository folder. It downloads a private copy of the build tools (MSYS2 with GCC, CMake, SDL3, the Vulkan headers and Python) into `.tools` inside this folder, with nothing installed in Windows and no administrator rights. Then it asks for your ISO, checks the executable, recompiles, builds and packages the game, and offers to delete the tools again. Then double-click `build\aczero\AceCombatZero.exe`.

If you already have MSYS2 with the packages listed in [docs/SETUP.md](docs/SETUP.md), the batch file uses it, or you can run the setup script yourself:

```powershell
python tools/setup/setup_aczero.py --iso "C:\path\to\Ace Combat Zero - The Belkan War (USA).iso"
```

Options, the stages, time and disk estimates and troubleshooting are in [docs/SETUP.md](docs/SETUP.md). If you prefer to do it by hand, use the manual steps below; they need the tools in that file's table.

## The manual way

### Step 1: get the executable off the disc

The recompiler only needs one file, `SLUS_213.46`, the game's main executable, which is in the root of the ISO. Mount the ISO in Explorer or open it with 7-Zip, and copy that file somewhere.

Check it:

```powershell
Get-FileHash .\SLUS_213.46 -Algorithm SHA256
```

You should get:

```
34EE58CA92A6E8913AA84B6DC5AF3534B878A44CA4E33173E962C6090EA243C1
```

and the file should be exactly 3,293,064 bytes. If not, stop: you have a different region or a modified executable, and the config files won't line up.

Keep the ISO. The executable is only the code; models, textures, sound and movies are loaded from the disc while you play.

### Step 2: recompile and build

From the root of this repo, in PowerShell:

```powershell
powershell -File scripts\build_zero.ps1 -Elf "C:\path\to\SLUS_213.46"
```

It checks the hash again, recompiles into `generated-zero/`, configures CMake with `-DPS2_GAME=aczero`, builds `build/zero/aczero.exe`, copies the DLLs it needs, and builds the double-click launcher `AceCombatZero.exe`. The script assumes MSYS2 is in `C:\msys64`; edit it if not. Building takes a while (every generated file is one huge function).

The recompiler call it runs is:

```powershell
$env:PYTHONPATH = "tools"
python -m ps2recomp "C:\path\to\SLUS_213.46" -o generated-zero `
    --ida-db config/zero/ida_db.json --ida-seeds config/zero/ida_seeds.json `
    --symbols config/zero/sdk_symbols.json --symbols config/zero/manual_symbols.json `
    --overrides config/zero/overrides.json --hooks config/zero/hooks.json
```

Use all of those flags: the overrides replace SDK functions that talk to hardware a PC doesn't have, and the game doesn't work without them. The config files are address and name tables for the US executable, not game code.

### Step 3: play

```powershell
scripts\play_zero.bat "C:\path\to\Ace Combat Zero - The Belkan War (USA).iso"
```

or directly:

```powershell
.\build\zero\aczero.exe --data generated-zero --disc "C:\path\to\game.iso" --watchdog 0
```

For a double-click start, put the full path of your ISO (or extracted disc folder) on the first line of a file named `disc_path.txt` in the repo root and run `AceCombatZero.exe`. The log goes to `aczero_log.txt`.

Where your stuff goes:

- Saves: `saves-aczero/` (this runtime's own memory card format, not PCSX2 cards). `PS2_SAVE_DIR` moves them. To bring a PCSX2 save over, quit the game and run `python tools/import_pcsx2_save.py path\to\Mcd001.ps2 saves-aczero\card0.ps2mc`; it copies the Ace Combat Zero save folder and backs up the old card first (`--replace` overwrites a save already there).
- Settings: `aczero_settings.ini` next to `aczero.exe`.
- Pipeline cache: `aczero_pipelines.*` next to `aczero.exe`. Deleting it is harmless.

### Optional: recompile the VU1 programs too

By default the runtime interprets the VU1 microprograms the game uploads. You can record the ones it really uses and compile them to C, which is faster. Run `scripts\capture_vu1.bat`, play through the slow scenes, close the game, then follow "VU1 programs" in [docs/SETUP.md](docs/SETUP.md). The result lives in `generated-zero/` and must never be shared.

## Updating

From version 1.1 on, the game looks for a new version each time it starts. If there is one, it says so for a few seconds, and the top of the settings menu (F4) has an **Update** button. The button closes the game, downloads the new version from this project's GitHub page, checks the download, rebuilds the game from the same disc image, and then offers to start it. Saves, settings, texture packs and movies stay as they are. If the build fails, the old version is put back; if it is cut off, the menu offers to finish it.

- **How long it takes:** from a few minutes to about 45, like the first build.
- **Without the game:** double-click `Update-ACZero.bat`.
- **Turning the check off:** F4 > Quick > "Look for a new version at start". The check asks GitHub only for the newest release's number. Nothing is downloaded until you choose Update.
- **From version 1.0**, which has no updater: download the [zip](https://github.com/Midwestraxx/ACZ-Recomp-of-the-Roundtable/releases/download/v1.1/ACZ-Recomp-of-the-Roundtable-V1.1.zip), extract it over the old folder and replace the files, then run `Setup-ACZero.bat` again.

## Supported mods

None of these come with this project: download them from their authors, and follow each author's terms. Please support the authors on their own pages.

### HD texture packs (highly recommended)

The game looks far sharper with them.

| Pack and author | Link | What it does |
| --- | --- | --- |
| **Ace Combat Zero HD texture pack** (PCSX2) by PhantomPhanatic | [Reddit post](https://www.reddit.com/r/acecombat/comments/1h9ajb5/ac04_and_acz_hd_texture_packs/) | Aircraft, buildings, hangar, effects, clouds, HUD frames and font |
| **ACZero Enhancer** ground tiles (`custom.textures.zip`, release 0.24) by Mr.Hammerhed, Edelweiß and contributors | [GitHub release](https://github.com/MrHammerhed/ACZero_Enhancer/releases/tag/0.24) | Upscaled ground for all 18 maps, plus 18 hangar weapon diagrams |
| **Ace Combat Trilogy HUD Upgrade** v1.2.1 by OstrichMods | [ostrichmods.com](https://ostrichmods.com/trilogy.html) | HD HUD, menu font, aircraft and weapon icons, squadron emblems |
| **Xbox & Switch Buttons for Ace Combat Zero** by highexplosiveautism (optional) | [ModDB](https://www.moddb.com/games/ace-combat-zero-the-belkan-war/addons/xbox-switch-buttons-for-ace-combat-zero) | Xbox button prompts; with PhantomPhanatic's pack also installed, the installer redraws the mission-result line with Xbox icons |

- **Where they go:** each pack in its own folder inside `texture_replacements`, in the game folder (the one with `AceCombatZero.exe`: `build\aczero` after `Setup-ACZero.bat`).
- **Install them from your downloads:** from the project root (the folder with this README), run `python tools\texpacks\install_packs.py <folder with the downloaded files>`. It puts each pack in place straight from the `.zip`/`.7z` files. Add `--dry-run` first to see what it would do.
- **Check them:** `python tools\texpacks\texpack_check.py`, also from the project root, looks over the installed packs without changing anything and reports names the game won't recognise, damaged files and which pack wins where two overlap.
- **Turn them on or off:** F4 > Textures (on by default once packs are in place).

More details (naming, sizes, pack order, troubleshooting) are in the [texture pack guide](docs/TEXTURE_PACKS.md).

### Remastered cutscenes (highly recommended)

| Mod and author | Link | What it does |
| --- | --- | --- |
| **Ace Combat Zero FMV's Remastered** by brucecrossan | [Nexus Mods](https://www.nexusmods.com/acecombatzerothebelkanwar/mods/6) | Sharper pictures for all 36 cutscenes and 17 briefings. The PS2 game's own sound, subtitles and skipping stay |

From the project root, run `python tools\movies\install_movies.py <the downloaded file>`. It needs no unpacking by hand. Details are in the [cutscene guide](docs/HD_MOVIES.md).

### Built in, with thanks

These PC mods gave the idea for features that are written anew here. There is nothing to download for them.

| Feature | Where | Idea from |
| --- | --- | --- |
| **Cobra and kulbit** (off by default) | F4 > Trial > "Post-stall manoeuvres" | [ACZ Enhanced Gunplay](https://www.moddb.com/games/ace-combat-zero-the-belkan-war/addons/acz-enhanced-gunplay-mod) by Volcano Water, Gamingroach and SuperOstrich |
| **Wider field of view**, up to 30 degrees (off by default) | F4 > Display | Ace Combat Zero FOV Control by 0x00Aro |

### Not supported

Other mods made for the PC version of the game (`.dll` files, and `.arc` files with anything but the cutscenes above) do not work here.

## Controls and menu

**Controllers are supported.** Anything SDL recognises as a gamepad works without setup, and the keyboard works too.

### Controller

- **Open the settings menu:** press both sticks in at the same time (L3 + R3). Do it again to close it.
- **Buttons:** bottom = X, right = Circle, top = Triangle, Start/Menu = Start. With Modern, left = Select and Back/View = Square; with Classic, left = Square and Back/View = Select.
- **Controller layout** (Quick and Controller tabs of the settings menu):
  - **Modern** (default): swaps L1/L2, R1/R2 and Square/Select compared with the PS2, which puts L1/R1 on the triggers for **analog throttle**.
  - **Classic**: the PS2 layout. The shoulder buttons are L1/R1 and the triggers are L2/R2.
- **Analog triggers:** L1, R1, L2 and R2 all keep a trigger's analog travel, so triggers bound to L1/R1 give analog throttle; bound to anything else they act as buttons. (Thanks to JackerGamer's AC5 pull request #21 for the idea and the first implementation.)
- Every button can be rebound on the Controller tab.

### Keyboard

- **Open the settings menu:** **F4**. Press it again, or **Esc**, to close it.
- **Default keys** (the same as the Ace Combat 5 port; rebind them on the Keyboard tab):
  - D-pad: arrow keys
  - X: **X**, Circle: **S**, Square: **Z**, Triangle: **A**
  - L1: **Q**, R1: **E**, L2: **1**, R2: **3**
  - Start: **Enter**, Select: **Right Shift**
  - Left stick: numpad **8 / 2 / 4 / 6** (**W** also pushes up)
- **Other keys:**
  - **F11** or **Alt+Enter**: toggle fullscreen
  - **F12**: save a screenshot (PNG, in a `screenshots` folder beside the settings file)
  - **Esc**: asks before quitting (Enter quits, Esc cancels), or closes the menu if it is open
- Keyboard triggers are digital. The mouse pointer hides after 2 seconds without mouse use while no menu is open.

### Settings menu

The settings menu has tabs for Display, Rendering, Post-processing, Keyboard, Controller and Analog, as in the AC5 port, plus the AC Zero additions below. A new install starts with: the High preset on a graphics card with its own memory (3x internal resolution, the game's texture filtering, 8x anisotropic filtering, sharp-bilinear scaling, sharpening 0.2) and Medium (2x) on integrated graphics such as tablets and handhelds, picked again at each start until you choose a preset or change a graphics option; HD texture memory sized from the graphics memory; borderless fullscreen, mailbox presentation, Normal debanding, ambient occlusion at strength 0.35 (half that in Missions 17 and 18), the game's own screen option at 16:9 with Aspect on Auto, the Replay jet fix, stereo sound (5.1 upmix is the Speakers option) with the game's own Sound option set to match (Surround for 5.1, Stereo for stereo; a choice made in the game's menu stays until the speakers change), the Modern controller layout, and replacement textures used if you add any (none are included). Everything else that changes the game beyond the original is off.

- **Rendering and Post-processing**: internal resolution, texture and anisotropic filtering, FXAA, sharpening, debanding (Off / Normal / Strong, Normal by default), ambient occlusion (on by default at strength 0.35, still marked experimental, and milder in Missions 17 and 18 through `[ao_missions]` in the settings file), colour controls, texture dumping (off by default) and texture replacement (on, with no effect until you add files; see below).
- **Timing tab (experimental)**: "Wait for graphics at the end of each frame", "Graphics may run behind by 1 or 2 frames" (2 is the usual), "Separate graphics thread" (on by default; needs a restart), "Keep drawing from skipped pictures (risky)", and "Choose the shown picture in step with graphics". A button returns to the usual timing.
- **Display tab**: "Wider field of view" adds up to 30 degrees in flight, in every camera view (off by default). Cutscenes, menus and the hangar keep the game's framing.
- **Trial tab (experimental)**: "Smaller transparency copies" and "Skip repeated texture conversion", both off; "Fix jet jumping in replays", on by default; and "Post-stall manoeuvres: cobra and kulbit", off. With those on, below about 550 km/h (300 knots) and not banked steeply, press L1 and R1 together and pull up: let go for a cobra, keep holding for a kulbit.
- Debugging keys F6-F10 (graphics recording, draw trace, state and frame captures) are off unless "Debugging keys" is ticked on the Keyboard tab; the other developer tools are only in a developer build (`cmake -DPS2_DIAG=ON`).

## Reporting problems

Open an issue on this project's page with: your Windows version, GPU and driver, the exact steps, and `aczero_log.txt` from the failing run (it contains no game data). Please do not attach game files, ISOs, saves from a ripped disc, or screenshots of copyrighted assets you do not want to share. If it works on the AC5 side only, report it to the original project instead.

## What's in here

- `tools/ps2recomp/`, `tools/vurecomp/`, `tools/modkit/`: the recompiler, the VU1 recompiler and the archive reader (from the original project)
- `runtime/`: everything that stands in for the console, the settings menu and the mod layer; `runtime/shaders/` are the GLSL shaders, compiled at build time
- `config/zero/`: the tables for AC Zero (function boundaries, SDK symbols, overrides, hooks); `config/ee_syscalls.json`: EE kernel call names
- `tools/zero_analysis/`: analysis of the AC Zero executable
- `tools/launcher/`: the double-click launcher; `scripts/`: build, play and capture helpers
- `tools/debug/`: development helpers behind one entry point, `python tools/debug/dev.py --help`
- `tools/texpacks/`, `tools/movies/`: the installers for texture packs and remastered cutscenes
- `docs/`: the setup guide, texture pack and cutscene guides, release notes and content audit
- `CODING_RULES.md`: where code goes, the `PS2_DIAG` rule, tests, and keeping game data out of the repo
- `third_party/`: Dear ImGui, Lua, xxHash
- `mods/`: where mods go, see `mods/README.md` (inherited from the original project)

## Legal

Ace Combat is a trademark of Bandai Namco Entertainment. This project isn't affiliated with or endorsed by them. No game files, textures or screenshots are included, and none will be shared.

The code is released under the Apache License 2.0, see `LICENSE`. Third-party components keep their own licences, see `NOTICE`.
