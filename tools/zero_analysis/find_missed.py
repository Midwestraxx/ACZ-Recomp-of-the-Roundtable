"""List function prologues that the generated function table does not claim.

  python tools/zero_analysis/find_missed.py <elf> generated-zero

A candidate starts with `addiu sp,sp,-N`, follows the end of earlier code
(jr/branch-always/j plus delay slot, then any nop padding) and has no entry in
ps2_func_table.c.  An indirect call to such an address fails at run time.

`--add config/zero/ida_seeds.json` adds them to the seed file.  Run it again
after tools/zero_analysis/recover.py, which rewrites that file.
"""
import json
import re
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ps2recomp.elf import ElfFile  # noqa: E402

elf = ElfFile(sys.argv[1])
lo, hi = elf.text_ranges()[0]
table = {int(m, 16) for m in re.findall(
    r"\{ 0x([0-9A-F]{8})u,", open(sys.argv[2] + "/ps2_func_table.c").read())}


def ends_flow(w):
    if w == 0x03E00008:                       # jr ra
        return True
    if w >> 26 == 2:                          # j
        return True
    return w >> 16 == 0x1000                  # beq zero,zero


found = []
for a in range(lo + 16, hi, 4):
    w = elf.word(a)
    if w >> 16 != 0x27BD or not w & 0x8000 or a in table:
        continue
    p = a - 4
    while p > lo and elf.word(p) == 0:
        p -= 4
    # p is the delay slot of the closing instruction, or that instruction when
    # the delay slot is a nop swallowed by the padding walk.
    if ends_flow(elf.word(p - 4)) or ends_flow(elf.word(p)):
        found.append(a)
print(len(found))
for a in found:
    print("0x%08X" % a)
if "--add" in sys.argv:
    path = sys.argv[sys.argv.index("--add") + 1]
    with open(path) as fp:
        seeds = json.load(fp)
    seeds["ptr"] = sorted(set(seeds.get("ptr", [])) | set(found))
    with open(path, "w", newline="\n") as fp:
        json.dump(seeds, fp)
        fp.write("\n")
