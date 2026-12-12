"""Convert a snapshot's rt_*.ppm render targets to PNG (standard library only)."""
import struct
import sys
import zlib


def convert(src, dst):
    magic, size, _, px = open(src, "rb").read().split(b"\n", 3)
    assert magic == b"P6", "not a binary PPM"
    w, h = map(int, size.split())
    rows = b"".join(b"\0" + px[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    open(dst, "wb").write(b"\x89PNG\r\n\x1a\n"
                          + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                          + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return sum(1 for i in range(0, len(px), 3) if px[i:i + 3] != b"\0\0\0")


if __name__ == "__main__":
    for src in sys.argv[2:]:
        name = src.replace("\\", "/").rsplit("/", 1)[-1][:-4] + ".png"
        print(name, "non-black pixels:", convert(src, sys.argv[1] + "/" + name))
