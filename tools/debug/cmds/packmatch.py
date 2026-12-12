"""Compare names from a run (PS2_TEXNAMES) with packs.

  7z l -slt PACK | python tools/debug/dev.py packmatch names.txt

Prints how many of the run's textures have a file of exactly that name."""
import collections
import re
import sys


def norm(name):
    return name.lower()


run = {}
for line in open(sys.argv[1]):
    name, size = line.split()
    run[norm(name)] = size
pack = set()
for line in sys.stdin:
    if line.startswith("Path = ") and line.strip().lower().endswith(".png"):
        pack.add(norm(re.split(r"[\\/]", line.strip()[7:])[-1]))

hits = sorted(set(run) & pack)
psm = lambda n: int(n[-12:-4], 16) & 63
print("run names %d, pack names %d, exact matches %d" % (len(run), len(pack), len(hits)))
total = collections.Counter(psm(n) for n in run)
got = collections.Counter(psm(n) for n in hits)
for k in sorted(total):
    print("  format 0x%02x: %d of %d run names matched" % (k, got[k], total[k]))
print("  matched sizes:", dict(collections.Counter(run[n] for n in hits).most_common(10)))
if len(sys.argv) > 2:
    for n in hits:
        if any(n.startswith(p) for p in sys.argv[2:]):
            print("  has", n, run[n])
