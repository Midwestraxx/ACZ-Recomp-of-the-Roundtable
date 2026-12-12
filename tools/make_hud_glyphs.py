"""Make Ace Combat Zero's in-mission button symbols match an Xbox pad.

The HUD draws its square and triangle as characters of its 256x256 font sheet,
so the 32x32 button replacements don't reach them.  This takes that sheet as
saved by a frame capture (colour and alpha PPMs), redraws the two characters
and writes it as a replacement file under the sheet's PCSX2 name:

  python -I tools/make_hud_glyphs.py CAPTURE/tex_N.ppm CAPTURE/tex_N_a.ppm OUT_DIR

The layout follows this port's default pad with the PS2 Square action on the
View button: square becomes the View icon, triangle becomes Y.  The output holds
the game's artwork: keep it out of git and don't share it."""
import pathlib
import struct
import sys
import zlib

NAME = "d00645d18395b834-c3c4161ae78bdabb-00002214.png"
VIEW = ["######...",
        "#....#...",
        "#....#...",
        "#....#...",
        "#..######",
        "####....#",
        "...#....#",
        "...#....#",
        "...#....#",
        "...######"]
LETTER_Y = ["##......##",
            "##......##",
            ".##....##.",
            "..##..##..",
            "...####...",
            "....##....",
            "....##....",
            "....##....",
            "....##....",
            "....##...."]
# art, left, top, width of the cell to clear (the character it replaces)
GLYPHS = [(VIEW, 187, 222, 9), (LETTER_Y, 176, 222, 10)]


def ppm(path):
    _, size, _, px = pathlib.Path(path).read_bytes().split(b"\n", 3)
    w, h = map(int, size.split())
    return w, h, px


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    w, h, rgb = ppm(sys.argv[1])
    _, _, alpha = ppm(sys.argv[2])
    if (w, h) != (256, 256):
        sys.exit("expected the 256x256 font sheet, got %dx%d" % (w, h))
    a = bytearray(alpha[0::3])
    # Refuse a different sheet: both cells must hold an outline shape now.
    for _, left, top, width in GLYPHS:
        lit = sum(a[(top + y) * w + left + x] > 128 for y in range(10) for x in range(width))
        if not 12 <= lit <= 60:
            sys.exit("the cell at %d,%d does not look like a button character" % (left, top))
    for art, left, top, width in GLYPHS:
        for y in range(10):
            for x in range(width):
                a[(top + y) * w + left + x] = 255 if art[y][x] == "#" else 0
    rows = []
    for y in range(h):
        line = bytearray(b"\0")
        for x in range(w):
            i = y * w + x
            # A replacement's alpha is on the PS2 scale (128 is opaque); the
            # loader doubles it.
            line += rgb[i * 3:i * 3 + 3] + bytes([(a[i] + 1) // 2])
        rows.append(bytes(line))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    out = pathlib.Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    (out / NAME).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
    print(out / NAME)


main()
