"""Read words from a snapshot's ram.bin (sparse 'PS2RAM01' format).

  python tools/debug/dev.py snapram out/snap_NNN/ram.bin ADDR [COUNT]   (hex address)
"""
import struct
import sys


class Ram:
    def __init__(self, path):
        d = open(path, "rb").read()
        assert d[:8] == b"PS2RAM01", "not a snapshot ram.bin"
        shift, _, present = struct.unpack_from("<III", d, 8)
        self.size = 1 << shift
        ids = struct.unpack_from("<%dI" % present, d, 32)
        base = 32 + 4 * present
        self.blocks = {b: d[base + i * self.size:base + (i + 1) * self.size]
                       for i, b in enumerate(ids)}

    def word(self, a):
        a &= 0x1FFFFFFF
        block = self.blocks.get(a // self.size)
        return struct.unpack_from("<I", block, a % self.size)[0] if block else 0


if __name__ == "__main__":
    ram, addr = Ram(sys.argv[1]), int(sys.argv[2], 16)
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    for i in range(0, n, 4):
        print("%08X " % (addr + i * 4)
              + " ".join("%08X" % ram.word(addr + (i + j) * 4) for j in range(min(4, n - i))))
