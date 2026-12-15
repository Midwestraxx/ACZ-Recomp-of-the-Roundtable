# Remastered cutscenes

This port can show sharper pictures in place of the game's own cutscenes and
briefings. **No videos come with this project.**

## What is supported

**Ace Combat Zero FMV's Remastered** by brucecrossan, made for the PC version:
<https://www.nexusmods.com/acecombatzerothebelkanwar/mods/6>. Download it from that page, follow the author's terms, and do not share
the videos.

Only the picture is replaced. The sound, the subtitles, skipping and the timing
stay the PS2 game's own.

## Installing

From the project root (the folder with the README), give the installer the file
you downloaded. It does not need to be unpacked:

```
python tools\movies\install_movies.py "D:\Downloads\<the mod's file>.7z"
```

- It copies 53 videos, about 1.2 GB, into `movie_replacements` in the game
  folder, the one with `AceCombatZero.exe`. Unpacking the download needs about
  1.7 GB more for a moment.
- `--dry-run` shows what would be copied. `--dest FOLDER` puts the videos
  somewhere else. Videos already there are kept unless you add `--replace`.
- It also takes the `b.arc` file from inside the download, or a folder with
  either. It reads only this kind of video pack; other `.arc` mods are refused.

Start the game again afterwards. The opening movie plays if you wait at the
title screen.

**To turn them off**, rename or delete the `movie_replacements` folder.

## What was tested

All 53 videos were compared with the disc's. Most stay within a few pictures of
the original; the ending drifts the most, by about 0.2 seconds. The opening, the
first cutscene and the first briefing were played in the game, at full speed.
The others have not all been watched in the game: please report one that looks
wrong, with its scene.

## Your own videos

The game looks for these files, whatever made them:

```
movie_replacements\movieNN.mp4      (H.264; used first if both are there)
movie_replacements\movieNN.webm     (VP9)
```

- `NN` is the game's own movie number: `00` to `35` are the cutscenes (`00` is
  the opening), `36` to `52` the briefings.
- The video must show the same pictures as the original at the same times: 29.97
  a second, or 59.94. Its sound is not used.
- Up to 4096 pixels a side. The environment variable `PS2_MOVIE_DIR` points the
  game to another folder.

## Troubleshooting

| What you see | Check |
|---|---|
| The original movies play | `movie_replacements` is beside `AceCombatZero.exe`, and the names are as above |
| `cannot be played` in `aczero_log.txt` | Windows has no decoder for the file. `.webm` needs "VP9 Video Extensions" from the Microsoft Store (most PCs have it). Windows "N" editions also need Microsoft's Media Feature Pack |
| The original comes back part of the way through | The video is shorter than the game's movie |
