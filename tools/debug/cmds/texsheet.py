"""Tile dumped textures into contact sheets for browsing (standard library).

  python tools/debug/dev.py texsheet DIR OUT_DIR [--size WxH] [--max N]
Alpha is ignored, so the stored colours show.  Reads only PNGs written by the
runtime (RGBA, no row filter).  Sheets hold game artwork: don't share them."""
import argparse
import pathlib
import struct
import zlib

CELL, COLS, ROWS = 128, 10, 8


def load(path):
    d = path.read_bytes()
    off, idat, w, h = 8, b"", 0, 0
    while off + 12 <= len(d):
        n = struct.unpack(">I", d[off:off + 4])[0]
        kind, body = d[off + 4:off + 8], d[off + 8:off + 8 + n]
        if kind == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            idat += body
        off += 12 + n
    return w, h, zlib.decompress(idat)


def png(path, w, rows):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", w, len(rows), 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + r for r in rows)))
                     + chunk(b"IEND", b""))


ap = argparse.ArgumentParser()
ap.add_argument("folder", type=pathlib.Path)
ap.add_argument("out", type=pathlib.Path)
ap.add_argument("--size", help="only this size, such as 512x512")
ap.add_argument("--max", type=int, default=COLS * ROWS * 4)
args = ap.parse_args()

files = sorted(args.folder.glob("*.png"), key=lambda p: p.stat().st_mtime_ns)
if args.size:
    files = [p for p in files if p.stem.split("_")[1] == args.size]
if len(files) > args.max:                       # spread over the whole run
    files = [files[i * len(files) // args.max] for i in range(args.max)]
args.out.mkdir(parents=True, exist_ok=True)
tag = args.size or "all"
for s in range(0, len(files), COLS * ROWS):
    width = COLS * (CELL + 4)
    canvas = [bytearray(b"\xff\x00\xff" * width) for _ in range(ROWS * (CELL + 4))]
    for i, path in enumerate(files[s:s + COLS * ROWS]):
        w, h, raw = load(path)
        step = max(1.0, w / CELL, h / CELL)
        x0, y0 = i % COLS * (CELL + 4), i // COLS * (CELL + 4)
        for y in range(int(h / step)):
            line = int(y * step) * (w * 4 + 1) + 1
            for x in range(int(w / step)):
                at = line + int(x * step) * 4
                canvas[y0 + y][(x0 + x) * 3:(x0 + x) * 3 + 3] = raw[at:at + 3]
    name = args.out / ("tex_%s_%02d.png" % (tag, s // (COLS * ROWS) + 1))
    png(name, width, [bytes(r) for r in canvas])
    print(name)
