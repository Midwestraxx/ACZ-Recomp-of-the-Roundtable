"""Compare two PPMs: statistics and an amplified difference PNG.  ppmdiff A B OUT [gain]"""
import pathlib, struct, sys, zlib


def load(p):
    _, size, _, px = pathlib.Path(p).read_bytes().split(b'\n', 3)
    w, h = map(int, size.split())
    return w, h, px


w, h, a = load(sys.argv[1])
_, _, b = load(sys.argv[2])
gain = int(sys.argv[4]) if len(sys.argv) > 4 else 6
out = bytearray(len(a))
changed = 0
peak = 0
ys = []
for i in range(0, len(a), 3):
    d = [abs(a[i + c] - b[i + c]) for c in range(3)]
    m = max(d)
    if m > 2:
        changed += 1
        peak = max(peak, m)
        ys.append((i // 3) // w)
    for c in range(3):
        out[i + c] = min(255, d[c] * gain)


def chunk(k, data):
    return struct.pack('>I', len(data)) + k + data + struct.pack('>I', zlib.crc32(k + data))


rows = b''.join(b'\0' + bytes(out[y * w * 3:(y + 1) * w * 3]) for y in range(h))
pathlib.Path(sys.argv[3]).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
    + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
print('changed pixels %d (%.1f%%), peak difference %d/255, rows %s' % (
    changed, 100.0 * changed / (w * h), peak, '%d..%d' % (min(ys), max(ys)) if ys else '-'))
