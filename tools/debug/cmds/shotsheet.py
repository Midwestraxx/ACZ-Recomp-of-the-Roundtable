"""Grid of PPM shots at 1/4 size.  shotsheet DIR OUT_PREFIX"""
import pathlib, struct, sys, zlib


def load(p):
    d = p.read_bytes()
    _, size, _, px = d.split(b'\n', 3)
    w, h = map(int, size.split())
    return w, h, px


def png(path, w, rows):
    def chunk(k, d):
        return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    pathlib.Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, len(rows), 8, 2, 0, 0, 0))
        + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + r for r in rows))) + chunk(b'IEND', b''))


files = sorted(pathlib.Path(sys.argv[1]).glob('*.ppm'))
COLS, PER = 4, 16
for s in range(0, len(files), PER):
    tiles = []
    for f in files[s:s + PER]:
        w, h, px = load(f)
        k = max(1, w // 384)
        tiles.append((w // k, h // k, [b''.join(px[(y * k * w + x * k) * 3:(y * k * w + x * k) * 3 + 3] for x in range(w // k)) for y in range(h // k)]))
    tw, th = max(t[0] for t in tiles), max(t[1] for t in tiles)
    rows = []
    for r in range(0, len(tiles), COLS):
        group = tiles[r:r + COLS]
        for y in range(th):
            line = b''
            for i in range(COLS):
                if i < len(group) and y < group[i][1]:
                    line += group[i][2][y] + b'\xff\0\xff' * (tw - group[i][0])
                else:
                    line += b'\0' * tw * 3
                line += b'\0\xff\0' * 4
            rows.append(line)
        rows += [b'\0\xff\0' * ((tw + 4) * COLS)] * 4
    name = '%s%d.png' % (sys.argv[2], s // PER + 1)
    png(name, (tw + 4) * COLS, rows)
    print(name, files[s].stem, '..', files[min(s + PER, len(files)) - 1].stem)
