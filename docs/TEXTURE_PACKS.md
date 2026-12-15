# Texture packs

This port can draw your own replacement textures instead of the game's: sharper
aircraft, buildings, menus and ground, or small edits such as Xbox button
prompts. **No textures come with this project.** You bring your own packs.

This page is the whole guide: where packs go, installing them, the names and
sizes they need, which pack wins, and checking a pack.

## Where packs go

1. Make a folder called `texture_replacements` in the game folder, the one
   with `AceCombatZero.exe`: `build\aczero` after `Setup-ACZero.bat`, or the
   repository root after a build by hand. `install_packs.py` and
   `texpack_check.py` find it there by themselves. The environment variable
   `PS2_TEXREP_DIR` points the game somewhere else.
2. Put **each pack in its own folder** inside it:

   ```
   texture_replacements\
       ACZ-pack\            a PCSX2 pack, PNG files
       ground-pack\         Enhancer ground tiles, under ...\terrain\...
       xbox-buttons\        a few small edits
       priority.txt         optional: which pack wins
   ```

3. Start the game. The log (`aczero_log.txt`) says how many files it found,
   for example `texrep: 3562 replacements` and `texrep: 16868 terrain tiles`.
4. F4 > Textures > **Use replacement textures** switches them all on or off.
   The same tab lists the packs, with a switch and the order of each.

Inside a pack folder the files may sit in any subfolders. Folders whose names
start with `_` or `.` are not packs (`_index` is used by the game itself).
Don't put image files straight into `texture_replacements`: keep them in a pack
folder.

## Installing from your downloads

`tools/texpacks/install_packs.py` puts packs in place straight from the files
you downloaded, without unpacking them by hand:

```
python tools\texpacks\install_packs.py D:\Downloads\ACZ-packs --dry-run
python tools\texpacks\install_packs.py D:\Downloads\ACZ-packs
```

Give it a folder of downloads, or the archives themselves (`.zip`, `.7z`,
`.rar`). It opens archives inside archives too. It picks files by their names
and folders, not by how an archive is arranged, so a pack that is re-zipped or
reorganised still installs:

| Download | Installs as |
|---|---|
| PhantomPhanatic's `ACZ(SLUS-21346).7z` | `ACZ-pack` (3,562 files) |
| Enhancer `custom.textures.zip` (GitHub release 0.24, or Nexus "Custom Textures 2.2"; also inside the Enhancer 0.23.6 release zip) | `ground-pack\textures\terrain` (16,868 tiles) and `hud-upgrade-weapon-diagrams` (18 hangar weapon diagrams) |
| OstrichMods `Ace Combat Trilogy - HUD Upgrade.zip` (a zip inside a zip) | `hud-upgrade` (173 files; the AC04 and AC5 parts are left out) |
| ModDB `Xbox_Switch_Buttons.7z` (Xbox & Switch Buttons for Ace Combat Zero) | `xbox-buttons` (5 Xbox prompts, recognised by their bytes; Square and Select swapped in `layout-modern`). The Switch-style pictures are left out |
| PC-only mods (Enhancer plugins, FOV Adjust) | nothing: listed as not used |
| The cutscene mod (FMV's Remastered) | nothing: it has [its own installer](HD_MOVIES.md) |

- `--dry-run` shows the result without writing anything.
- A file already in place with the same bytes is skipped, so running it again
  is safe. A file you changed is kept unless you add `--replace`. Nothing of
  yours is deleted.
- New packs go below the packs listed in `priority.txt`. `hud-upgrade` and
  `ACZ-pack` draw many of the same HUD pieces differently: put the one you
  prefer higher in F4 > Textures.
- With `xbox-buttons` and `ACZ-pack` both installed, the installer also draws
  the button prompts on the mission-result line with Xbox icons,
  from `ACZ-pack`'s own picture of it, for both layouts. It checks that picture
  is the one from PhantomPhanatic's pack first, and needs Pillow
  (`python -m pip install pillow`); without it the rest still installs.
- Version 1.0 of this tool also drew a subtitle letter into a pack folder
  `ACZ-pack-extras`. That was a mistake: it shows a small T in place of every
  space in the subtitles. Running the tool again removes it, and so does
  deleting that folder.
- Renamed downloads and new versions: files are chosen by their own names and
  folders, so a renamed archive or a new version of a pack still installs (a
  pack folder may then be named after the new download). A new version of the
  Xbox addon is recognised by its Xbox folder and prompt names. A new version
  of PhantomPhanatic's pack with a changed result-line picture is reported,
  and the Xbox result line is then not drawn until this tool is updated.
- `.7z` and `.rar` need 7-Zip, or Windows 10/11's own `tar.exe` (found
  automatically). It works in a folder on the destination drive and needs
  about as much free space there as the files it installs (about 3.6 GB for
  everything above).

## Naming: what the game looks for

The game finds a replacement only by its file name. Two schemes work.

### PCSX2 names (most packs)

The names PCSX2 gives dumped textures, so a pack made for PCSX2 works as it is:

```
TEXhash-CLUThash-BITS.png          e.g. 1a2b3c4d5e6f7a8b-9c8d7e6f5a4b3c2d-00001554.png
TEXhash-BITS.png                   textures without a palette
TEXhash-CLUThash-rWxH-BITS.png     a region (part) of a texture, e.g. ...-r64x64-00002653.png
```

- The hashes are hexadecimal, up to 16 digits (PCSX2 drops leading zeros).
- `BITS` is always **8** hex digits. It holds the texture's format and size.
- The file must be a real **PNG** with the `.png` extension.
- A region name may have one side 0 (`-r0x448-`): that side is the whole
  texture's.

Where they come from: PCSX2 packs on community sites, and PCSX2's own texture
dumping option (in its graphics settings) if you have PCSX2 and the disc. Packs for other regions of the game (not `SLUS-21346`) will
not match.

**Same-size files.** A PCSX2-named file exactly the size of the original
replaces the game's pixels directly. This is how small edits such as the Xbox
button prompts work. A larger file is loaded beside the original (see sizes
below).

### Enhancer ground tiles

The ground tiles of the PC mod **ACZero Enhancer** (`custom.textures.zip`,
release 0.24) are read as they are:

```
<pack>\...\terrain\...\0123456789ABCDEF.jpg
```

- 16 hex digits, `.jpg`, `.jpeg` or `.png`.
- The file must be inside a folder called **`terrain`** (at any depth in the
  pack). The map folder names in that zip (`m01a`, ...) don't matter.
- Only the zip's `textures\terrain` folder is needed. `install_packs.py`
  (above) takes it straight from the zip.

The Enhancer's other images (menus, pad icons) use a different naming and are
not read.

## Finding the names you need

To make your own replacement you need the name the game uses for that texture.

- **The seen index** (off by default: `[graphics] record_seen_textures = 1`, or
  the Textures tab): the game writes
  `texture_replacements\_index\SLUS-21346_seen.csv`, one line per texture it
  drew: the file name a pack would use (`name`), its kind (`pcsx2`, `region`,
  `terrain`, `override`), its original size and format, and how often it was
  drawn. Play the part of the game you care about, then look there.
- **The game's texture dump** (F4 > Rendering > Textures > "Save textures to
  texture_dumps (this session)") saves what the game draws as PNGs, so you can
  *see* textures. Their names (`<hash>_<W>x<H>.png`) are **not** replacement
  names: don't copy them into a pack. Use them to find a picture, then its name
  in the seen index.
- For testing, `PS2_TEXNAMES=names.txt` makes the game write every PCSX2 name
  it computes, with the original size, to that file.

## Image formats

| Format | Where it works |
|---|---|
| PNG, 8 bits per channel, RGBA or RGB | everywhere |
| JPEG (`.jpg`, `.jpeg`) | ground tiles only |
| DDS, BMP, TGA, WebP and others | not read: convert to PNG |

The file's contents must match its extension. Images may be up to 4096x4096.
16-bit and interlaced PNGs have not been tried; save as 8-bit, not interlaced.

## Sizes

- A replacement must be **at least the original size** on both sides. A smaller
  file is skipped.
- Use **whole multiples** of the original with the same shape: **2x or 4x** is
  recommended (a 32x32 texture gets a 64x64 or 128x128 file). Other sizes work,
  but look softer.
- **`texture_max_scale`** (F4 > Textures > HD texture detail: 1, 2 or 4;
  default 4): files bigger than that multiple are shrunk while loading. You save
  memory, not loading time. "Up to 2x" uses a quarter of the memory of 4x.
- **`texture_budget_mb`** (F4 > Textures > Automatic HD texture memory; default
  automatic, `-1`): how much graphics memory larger files may use. Automatic is
  the card's memory less 2 GB or a fifth, whichever is larger, and at most three
  quarters of what Windows allows the game (the "available" figure other games
  show; on a 16 GB card Windows allowed 15.4 GB on an idle desktop, so about
  11.5 GB); integrated graphics, which share the
  computer's memory, get a quarter of it, at most 2 GB. Untick it to set an
  amount. With either, the game checks once a second that it stays under 85% of
  what Windows allows it; when other programs leave less, textures not drawn
  lately are dropped until it fits, and the limit lifts when memory frees up. A
  GPU allocation that fails does the same and is tried again. Only what is drawn is
  loaded; when the budget is full, textures not drawn for a while are dropped
  and reloaded later (the original shows until they return), so a larger budget
  means fewer reloads. A full PCSX2 pack would need about 16 GB if everything
  were loaded at once; it does not need to fit.

## Alpha (transparency) and water

On the PS2, alpha 128 means fully opaque. PCSX2 packs keep that convention, so
their PNGs look half transparent in an image viewer. That is normal.

- Read that way, raw alpha 127 or more counts as opaque and lower values are
  doubled, so a PNG saved with ordinary 0..255 alpha would lose its
  half-transparent edges.
- The game therefore decides per file from its pixels. A pack can state the
  convention in `pack.toml` (`alpha = "pcsx2-128"` or `"full-255"`), or fix it
  for single files in an `[alpha_files]` section.
- **Water masks.** On ground, alpha marks where water is. Ground tiles always
  keep the game's own alpha, whatever the file holds, and so does any texture
  whose original alpha is only a two-value mask. You can't move a shoreline
  with a replacement.

## Which pack wins: priority.txt

When two packs hold the same name, one wins:

1. folders listed in `texture_replacements\priority.txt`, first line highest;
2. then `xbox-buttons`, if it is not listed;
3. then every other folder, by name.

```
# my order (lines starting with # are notes)
xbox-buttons
ACZ-pack
-old-test-pack
```

A line starting with `-` **disables** that pack.

Within one pack, if the same name appears twice, the first by path wins.

## pack.toml (optional)

A pack may carry a `pack.toml` in its folder. Everything in it is optional:

```toml
name = "My HD aircraft"
author = "your name"
version = "1.2"
source = "where you downloaded it"
licence = "personal use only"
alpha = "pcsx2-128"        # or "full-255"
priority = 10              # a hint; priority.txt decides
notes = "Needs the ground pack for the airbase."
```

The game shows it in the Textures tab and uses `alpha`, `priority` and
`[alpha_files]`.

## Button prompts for the Modern controller layout

The F4 menu's "Controller layout" can be Classic (PS2) or Modern, which swaps
L1/L2, R1/R2 and Square/Select. A button-prompt pack can follow it: put the
swapped pictures, under the same file names, in a folder named `layout-modern`
inside the pack (for example `xbox-buttons/layout-modern/`). Those files are
used only while Modern is picked, and then win over the pack's own files of the
same name; changing the layout rescans the packs at once. Keep the Classic
pictures in the main folder.

## Switching packs while playing

Use the Textures tab, or edit `priority.txt` or the pack folders while the game
runs and press **Rescan packs**; no restart is needed. Larger textures change at
once; same-size ones as the game reloads them.

## Checking a pack

`tools/texpacks/texpack_check.py` (Python 3, nothing to install) looks over the
whole folder without changing it:

```powershell
python tools\texpacks\texpack_check.py texture_replacements
```

It reports, for each pack: the naming scheme, counts and formats; names the game
won't recognise, with the reason and a suggested fix; wrong extensions, empty or
damaged files; duplicates; which pack wins each clash under `priority.txt`;
problems in `pack.toml`; an alpha hint from a sample of PNGs; and size checks
(the scale of each file, wrong shapes, files above `texture_max_scale`). With the
seen index present it also says how much of what you played has a replacement,
weighted by how often it was drawn, and which frequent textures have none.

Options: `--json` for machine-readable output, `--max-scale` and `--budget-mb`
to match your settings, `--index FILE` for an index elsewhere. `--fix-names
NEW_FOLDER` copies everything to a new folder and renames the files it can fix
there (copy suffixes like ` (1)`, short `BITS`, ground tiles outside a
`terrain` folder, a wrong extension). Your original folder is never changed.

## Troubleshooting

| What you see | Check |
|---|---|
| A small T in place of every space in the subtitles | Left by version 1.0: delete the folder `ACZ-pack-extras`, then F4 > Textures > Rescan packs |
| Nothing changes | F4 > Textures > Use replacement textures is on; the log shows `texrep: N replacements`; the pack is a folder inside `texture_replacements` |
| Log shows 0 replacements | The names: run the checker |
| Some textures stay original | The pack doesn't have them (the seen index shows what's missing), or the file is smaller than the original |
| Your edit loses to another pack | List your pack first in `priority.txt` |
| Textures sharpen a moment late, or stutter | Normal while loading; try HD texture detail "Up to 2x" and restart |
| Memory runs short | Lower HD texture memory, or "Up to 2x" |
| Hard or dark edges on an edited image | The PNG uses 0..255 alpha; see Alpha |
| `could not read` in the log | Damaged file, or JPEG data in a `.png`: run the checker |

## Legal and credits

- Packs contain artwork derived from the game (Bandai Namco). **Don't
  redistribute game artwork**, including through this project; don't commit
  packs to a repository or attach them to bug reports.
- Packs are personal-use downloads from their authors. Follow each author's
  terms, and credit pack authors when you mention or show their work.
- Optional packs already credited in `NOTICE` (get them from their authors):
  - PhantomPhanatic's PCSX2 HD pack for the game (`ACZ(SLUS-21346).7z`):
    <https://www.reddit.com/r/acecombat/comments/1h9ajb5/ac04_and_acz_hd_texture_packs/>
  - ACZero Enhancer ground tiles by Mr.Hammerhed, Edelweiß and contributors
    (`custom.textures.zip` from release 0.24, `textures\terrain` only):
    <https://github.com/MrHammerhed/ACZero_Enhancer/releases/tag/0.24>
  - OstrichMods Ace Combat PS2 Trilogy HD HUD pack:
    <https://ostrichmods.com/trilogy.html>
  - Xbox & Switch Buttons for Ace Combat Zero by highexplosiveautism (ModDB):
    <https://www.moddb.com/games/ace-combat-zero-the-belkan-war/addons/xbox-switch-buttons-for-ace-combat-zero>
  - The 18 hangar weapon diagrams in the Enhancer zip's `For OstrichMods`
    folder (by the ACZero Enhancer project, as an add-on to the HUD pack).
  - The Enhancer on Nexus Mods:
    <https://www.nexusmods.com/acecombatzerothebelkanwar/mods/2>
