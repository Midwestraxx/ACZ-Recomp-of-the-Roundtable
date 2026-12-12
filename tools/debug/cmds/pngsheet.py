"""Enlarge 8-bit RGBA PNGs side by side on grey.  pngsheet OUT FILE..."""
import pathlib, struct, sys, zlib


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def load(path):
    d = pathlib.Path(path).read_bytes()
    off, idat, w, h = 8, b'', 0, 0
    while off + 12 <= len(d):
        n = struct.unpack('>I', d[off:off + 4])[0]
        kind, body = d[off + 4:off + 8], d[off + 8:off + 8 + n]
        if kind == b'IHDR':
            w, h = struct.unpack('>II', body[:8])
        elif kind == b'IDAT':
            idat += body
        off += 12 + n
    raw = zlib.decompress(idat)
    prev, rows = bytearray(w * 4), []
    for y in range(h):
        f = raw[y * (w * 4 + 1)]
        row = bytearray(raw[y * (w * 4 + 1) + 1:(y + 1) * (w * 4 + 1)])
        for i in range(len(row)):
            a = row[i - 4] if i >= 4 else 0
            b = prev[i]
            c = prev[i - 4] if i >= 4 else 0
            row[i] = (row[i] + (0, a, b, (a + b) // 2, paeth(a, b, c))[f]) & 255
        rows.append(row)
        prev = row
    return w, h, rows


K = 6
imgs = [load(p) for p in sys.argv[2:]]
H = max(i[1] for i in imgs) * K
out = [bytearray() for _ in range(H)]
for w, h, rows in imgs:
    for y in range(H):
        for x in range(w * K):
            if y // K < h:
                r, g, b, a = rows[y // K][x // K * 4:x // K * 4 + 4]
                out[y] += bytes((v * a + 110 * (255 - a)) // 255 for v in (r, g, b))
            else:
                out[y] += b'\x6e\x6e\x6e'
        out[y] += b'\xff\x00\xff' * 8


def chunk(k, data):
    return struct.pack('>I', len(data)) + k + data + struct.pack('>I', zlib.crc32(k + data))


pathlib.Path(sys.argv[1]).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', len(out[0]) // 3, H, 8, 2, 0, 0, 0))
    + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in out))) + chunk(b'IEND', b''))
for p in sys.argv[2:]:
    print(pathlib.Path(p).name)
