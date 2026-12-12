"""Tile shot_*_colour.ppm / _depth.ppm pairs into one PNG (standard library).

  python tools/debug/dev.py contact-sheet DIR [--first N]
Each row is one moment: colour left, depth view right, quarter size."""
import glob
import re
import struct
import sys
import zlib


def load(path):
    d = open(path, "rb").read()
    magic, size, _, px = d.split(b"\n", 3)
    w, h = map(int, size.split())
    return w, h, px


def shrink(w, h, px, k):
    nw, nh = w // k, h // k
    rows = []
    for y in range(nh):
        line = px[y * k * w * 3:(y * k + 1) * w * 3]
        rows.append(b"".join(line[x * k * 3:x * k * 3 + 3] for x in range(nw)))
    return nw, nh, rows


def png(path, w, rows):
    raw = b"".join(b"\0" + r for r in rows)

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    open(path, "wb").write(b"\x89PNG\r\n\x1a\n"
                           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, len(rows), 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


folder = sys.argv[1]
moments = sorted(int(re.search(r"shot_(\d+)_colour", f).group(1))
                 for f in glob.glob(folder + "/shot_*_colour.ppm"))
rows, labels, width = [], [], 0
kinds = (("colour", "ao", "aoonly") if glob.glob(folder + "/shot_*_aoonly.ppm")
         else ("colour", "depth"))
for m in moments:
    pair = []
    for kind in kinds:
        pair.append(shrink(*load("%s/shot_%06d_%s.ppm" % (folder, m, kind)), 5))
    width = sum(p[0] for p in pair) + 8 * (len(pair) - 1)
    for parts in zip(*[p[2] for p in pair]):
        rows.append((b"\xff\x00\xff" * 8).join(parts))
    rows += [b"\x00\xff\x00" * width] * 6
    labels.append(m)
if rows:
    for i in range(0, len(labels), 6):
        part = rows[i * (len(rows) // len(labels)):(i + 6) * (len(rows) // len(labels))]
        png("%s/sheet%d.png" % (folder, i // 6 + 1), width, part)
        print("sheet%d.png frames" % (i // 6 + 1), labels[i:i + 6])
else:
    print("no shot pairs found")
