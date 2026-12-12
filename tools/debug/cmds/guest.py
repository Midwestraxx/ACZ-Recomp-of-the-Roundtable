"""Static helpers for debugging the AC Zero guest code.

  python tools/debug/dev.py guest <elf> dis ADDR [ADDR..]      disassemble functions
  python tools/debug/dev.py guest <elf> range LO HI            disassemble a range
  python tools/debug/dev.py guest <elf> callers ADDR [ADDR..]  find jal/j sites

Addresses are hex.  Names come from config/zero/*.json; syscall stubs are named
from config/ee_syscalls.json.  Names marked "(aligned)" are only candidates, so
check a stub's syscall number before trusting its label.
"""
import bisect
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(REPO, "tools"))
from ps2recomp.elf import ElfFile      # noqa: E402
from ps2recomp.r5900 import decode     # noqa: E402

REG = ("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 "
       "s6 s7 t8 t9 k0 k1 gp sp fp ra").split()


def load(*parts):
    with open(os.path.join(REPO, *parts)) as fp:
        return json.load(fp)


elf = ElfFile(sys.argv[1])
LO, HI = elf.text_ranges()[0]
names = {}
for f in ("sdk_symbols", "manual_symbols"):
    for k, v in load("config", "zero", f + ".json").items():
        names[int(k, 0)] = v["name"] if isinstance(v, dict) else v
funcs = sorted(tuple(f["chunks"][0]) for f in load("config", "zero", "ida_db.json")["functions"])
starts = [a for a, _ in funcs]
sysnames = load("config", "ee_syscalls.json")
for p in range(LO, HI - 4, 4):
    w = elf.word(p)
    if w >> 16 == 0x2403 and elf.word(p + 4) == 0x0000000C:
        n = (w & 0xFFFF) - (0x10000 if w & 0x8000 else 0)
        label = "/".join(sysnames.get(str(n), [str(n)]))
        names[p] = "syscall %d %s" % (n, label)


def func_of(a):
    return funcs[bisect.bisect_right(starts, a) - 1]


def dump(lo, hi):
    for p in range(lo, hi, 4):
        w = elf.word(p)
        i = decode(w, p)
        if i.name in ("J", "JAL"):
            ops = "%08X %s" % (i.target, names.get(i.target, ""))
        else:
            ops = "rs=%s rt=%s rd=%s imm=%d" % (
                REG[i.rs], REG[i.rt], REG[(w >> 11) & 31], i.simm)
            if i.name.startswith("B"):
                ops += " -> %08X" % i.btarget
        print("%08X %08X %-8s %s" % (p, w, i.name, ops))


cmd, args = sys.argv[2], [int(a, 16) for a in sys.argv[3:]]
if cmd == "range":
    dump(args[0], args[1])
elif cmd == "dis":
    for a in args:
        s, e = func_of(a)
        print("== %08X %s (function %08X..%08X)" % (a, names.get(s, ""), s, e))
        dump(s, e)
elif cmd == "callers":
    for t in args:
        sites = [p for p in range(LO, HI, 4)
                 if elf.word(p) >> 26 in (2, 3) and (elf.word(p) & 0x3FFFFFF) << 2 == t]
        print("%08X %s: %d sites" % (t, names.get(t, ""), len(sites)))
        for p in sites:
            f = func_of(p)[0]
            print("   %08X in %08X %s" % (p, f, names.get(f, "")))
else:
    sys.exit(__doc__)
