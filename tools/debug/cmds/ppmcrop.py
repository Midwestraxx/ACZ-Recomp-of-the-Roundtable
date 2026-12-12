"""Crop a PPM and enlarge it.  ppmcrop SRC DST x y w h scale (x..h as fractions)"""
import pathlib, struct, sys, zlib
d = pathlib.Path(sys.argv[1]).read_bytes()
_, size, _, px = d.split(b'\n', 3)
W, H = map(int, size.split())
fx, fy, fw, fh = map(float, sys.argv[3:7])
k = int(sys.argv[7])
x0, y0, w, h = int(fx * W), int(fy * H), int(fw * W), int(fh * H)
rows = []
for y in range(h):
    line = px[((y0 + y) * W + x0) * 3:((y0 + y) * W + x0 + w) * 3]
    wide = b''.join(line[i:i + 3] * k for i in range(0, len(line), 3))
    rows += [wide] * k


def chunk(n, data):
    return struct.pack('>I', len(data)) + n + data + struct.pack('>I', zlib.crc32(n + data))


pathlib.Path(sys.argv[2]).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w * k, h * k, 8, 2, 0, 0, 0))
    + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + r for r in rows))) + chunk(b'IEND', b''))
print(W, H)
