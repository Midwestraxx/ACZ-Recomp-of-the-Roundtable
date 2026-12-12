"""Summarise a PCSX2 texture replacement pack from its file names alone.

  7z l -slt PACK | python tools/debug/dev.py packstat

Names are TEX0hash[-CLUThash][-rWxH]-bits.png.  bits holds the pixel format
(6 bits), log2 width (4) and log2 height (4).  Nothing is extracted."""
import collections
import re
import sys

PSM = {0x00: "CT32", 0x01: "CT24", 0x02: "CT16", 0x0A: "CT16S", 0x13: "T8",
       0x14: "T4", 0x1B: "T8H", 0x24: "T4HL", 0x2C: "T4HH"}
NAME = re.compile(r"([0-9a-f]{1,16})(-[0-9a-f]{1,16})?(-r(\d+)x(\d+))?-([0-9a-f]{8})\.(png|dds)$")

formats, sizes, regions, palettes = (collections.Counter() for _ in range(4))
total = other = 0
for line in sys.stdin:
    if not line.startswith("Path = "):
        continue
    base = re.split(r"[\\/]", line.strip()[7:])[-1].lower()
    if not base.endswith((".png", ".dds")):
        continue
    m = NAME.match(base)
    if not m:
        other += 1
        continue
    total += 1
    bits = int(m.group(6), 16)
    formats[PSM.get(bits & 63, hex(bits & 63))] += 1
    sizes["%dx%d" % (1 << (bits >> 6 & 15), 1 << (bits >> 10 & 15))] += 1
    regions["region" if m.group(3) else "whole"] += 1
    if m.group(2):
        palettes[m.group(2)] += 1

print("recognised %d, other names %d" % (total, other))
print("formats", dict(formats.most_common()))
print("sizes", dict(sizes.most_common(8)))
print("regions", dict(regions))
print("with a palette hash %d, distinct palettes %d" % (sum(palettes.values()), len(palettes)))
