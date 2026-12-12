"""Shared loading helpers for porting AC5 symbols to another game."""
import json, os, struct, sys, re
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "tools"))
from ps2recomp.elf import ElfFile
from ps2recomp.analysis import Program
from ps2recomp import r5900

# Your own executables, named by environment variable (nothing is bundled).
AC5_ELF = os.environ.get("AC5_ELF", "SLUS_208.51")
ZERO_ELF = os.environ.get("ZERO_ELF", "SLUS_213.46")

def jload(name):
    with open(os.path.join(REPO, name)) as fp:
        return json.load(fp)

class Image:
    def __init__(self, path, ida_db=None):
        self.elf = ElfFile(path)
        p = Program(self.elf, ida_db, log=lambda *a: None)
        p.seed()
        p.partition()
        self.recovered = set(p.functions)
        self.p = p
        self.starts = sorted(self.recovered | self._unreferenced())
        self.index = {a: i for i, a in enumerate(self.starts)}
        text = p.text
        self.lo, self.hi = p.lo, p.hi

    def _unreferenced(self):
        """Functions nothing calls directly stay uncovered in the recompiler's
        partition. Split them out (for matching only): one ends at a jr/j
        that no earlier forward branch jumps past."""
        out = set()
        for lo, hi in self.p.uncovered_ranges():
            start, reach = None, 0
            a = lo
            while a < hi:
                i = self.p.insns[a]
                if start is None:
                    if i.word == 0:
                        a += 4
                        continue
                    start, reach = a, a
                    out.add(a)
                if i.cat in (r5900.CAT_BRANCH, r5900.CAT_BRANCH_LIKELY):
                    reach = max(reach, i.btarget)
                if (i.name in ("JR", "J")) and reach <= a + 4:
                    start = None
                    a += 8
                    continue
                a += 4
        # A "j" into the instruction after another function's return is a
        # tail call to a separate function (the partition absorbs it).
        w = self.p.words
        for i in self.p.insns.values():
            if i.name != "J" or i.target in self.recovered:
                continue
            b = i.target - 4
            while w.get(b) == 0:
                b -= 4
            if 0x03E00008 in (w.get(b), w.get(b - 4)):
                out.add(i.target)
        return out

    def add_start(self, a):
        """Register a boundary found by hand."""
        if a not in self.index:
            self.starts = sorted(self.starts + [a])
            self.index = {x: i for i, x in enumerate(self.starts)}

    def end(self, a):
        """End of the function body: next start, trailing nop padding removed."""
        i = self.index[a]
        e = self.starts[i + 1] if i + 1 < len(self.starts) else self.hi
        while e > a + 4 and self.p.words.get(e - 4) == 0:
            e -= 4
        return e

    def words(self, a):
        return [self.p.words[x] for x in range(a, self.end(a), 4)]

    def insns(self, a):
        return [self.p.insns[x] for x in range(a, self.end(a), 4)]

    def calls(self, a):
        out = []
        for i in self.insns(a):
            if i.name == "JAL" or (i.name == "J" and not (a <= i.target < self.end(a))):
                out.append(i.target)
        return out

    def cstr(self, a, n=120):
        for s in self.elf.sections:
            if s.addr and s.data and s.addr <= a < s.addr + len(s.data) and not s.is_exec:
                b = s.data[a - s.addr:a - s.addr + n].split(b"\0")[0]
                if len(b) >= 4 and all(32 <= c < 127 or c in (9, 10, 13) for c in b):
                    return b.decode()
        return None

    def consts(self, a):
        """(addresses/constants formed by lui+lo pairs and small li immediates)."""
        hi = {}
        out = []
        for w in self.words(a):
            op, rs, rt, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
            simm = imm - 0x10000 if imm & 0x8000 else imm
            if op == 15:
                hi[rt] = imm << 16
            elif op == 9 and rs in hi:
                out.append((hi[rs] + simm) & 0xFFFFFFFF)
                if rt != rs: hi.pop(rt, None)
                else: hi.pop(rs)
            elif op == 13 and rs in hi:
                out.append(hi[rs] | imm)
                hi.pop(rs)
            elif op in (9, 13) and rs == 0:
                out.append(simm & 0xFFFFFFFF if op == 9 else imm)
                hi.pop(rt, None)
            elif op in (35, 43, 32, 36, 33, 37, 55, 63) and rs in hi:
                out.append((hi[rs] + simm) & 0xFFFFFFFF)
        return out

    def strings(self, a):
        return [s for s in (self.cstr(c) for c in self.consts(a)) if s]

    def syscall(self, a):
        """Syscall number if the function is a kernel stub."""
        w = self.words(a)
        if len(w) <= 4:
            v = None
            for x in w:
                if x >> 16 == 0x2403:
                    v = x & 0xFFFF
                    v = v - 0x10000 if v & 0x8000 else v
                if x == 0x0000000C:
                    return v
        return None

def load_ac5():
    return Image(AC5_ELF, os.path.join(REPO, "config/ida_db.json"))

# Boundaries read by hand: code after a function that never returns (the
# cdvd callback thread loop) that nothing references.
ZERO_HAND_STARTS = (0x30BC68,)

def load_zero():
    img = Image(ZERO_ELF)
    for a in ZERO_HAND_STARTS:
        img.add_start(a)
    return img

def ac5_names():
    sdk = {int(k, 16): v for k, v in jload("config/sdk_symbols.json").items()}
    man = {int(k, 16): v for k, v in jload("config/manual_symbols.json").items()}
    out = {}
    for a, v in sdk.items(): out[a] = (v["name"], v.get("lib", ""))
    for a, v in man.items(): out[a] = (v["name"], v.get("src", ""))
    return out
