"""Build an ida_db.json-compatible function database from the ELF alone.

    $env:PYTHONPATH="tools"
    python tools/zero_analysis/recover.py <elf> --db config/zero/ida_db.json
        --seeds config/zero/ida_seeds.json [--report report.json]

Only the executable is read.  Evidence for a function entry, strongest first:
.eh_frame FDEs, the ELF entry, JAL targets, .ctors/.dtors, then (only where the
address also looks like a function start) data pointers, lui/addiu code
addresses, J targets, and finally code found in the gaps that remain.
Exception landing pads come from .gcc_except_table.
"""
import argparse
import bisect
import collections
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import switches as swmod                                          # noqa: E402
from ps2recomp.analysis import Program                            # noqa: E402
from ps2recomp.elf import ElfFile                                 # noqa: E402
from ps2recomp.r5900 import (CAT_BRANCH, CAT_BRANCH_LIKELY,       # noqa: E402
                             CAT_INVALID, CAT_JUMP, CAT_JUMPR)

NOT_POINTER_DATA = (".eh_frame", ".gcc_except_table", ".ctors", ".dtors",
                    ".reginfo")


# ---- .eh_frame / .gcc_except_table --------------------------------------
def uleb(d, p):
    r = s = 0
    while True:
        b = d[p]
        p += 1
        r |= (b & 127) << s
        s += 7
        if not b & 128:
            return r, p


def parse_eh_frame(elf):
    """[(start, size, lsda_addr_or_0)] from the GCC .eh_frame section."""
    sec = elf.section(".eh_frame")
    if not sec or not sec.data:
        return []
    d, p, cies, out = sec.data, 0, {}, []
    while p + 8 <= len(d):
        length = struct.unpack_from("<I", d, p)[0]
        if length == 0:
            p += 4
            continue
        cie_id = struct.unpack_from("<I", d, p + 4)[0]
        if cie_id == 0:
            end = d.index(b"\0", p + 9)
            cies[p] = d[p + 9:end].decode("latin1")
        elif length >= 12:
            aug = cies.get(p + 4 - cie_id, "")
            start, size = struct.unpack_from("<II", d, p + 8)
            lsda = 0
            if aug.startswith("z") and "L" in aug:
                n, q = uleb(d, p + 16)
                if n >= 4:
                    lsda = struct.unpack_from("<I", d, q)[0]
            out.append((start, size, lsda))
        p += 4 + length
    return out


def landing_pads(elf, fdes):
    """Exception landing pads named by each FDE's language-specific data."""
    sec = elf.section(".gcc_except_table")
    pads = {}
    if not sec:
        return pads
    d = sec.data
    for start, size, lsda in fdes:
        if not (sec.addr <= lsda < sec.addr + len(d)):
            continue
        p = lsda - sec.addr
        lp_enc = d[p]
        p += 1
        if lp_enc != 0xFF:
            raise ValueError("unsupported LPStart encoding %02x" % lp_enc)
        tt_enc = d[p]
        p += 1
        if tt_enc != 0xFF:
            _, p = uleb(d, p)
        cs_enc = d[p]
        p += 1
        if cs_enc != 0x01:
            raise ValueError("unsupported call-site encoding %02x" % cs_enc)
        n, p = uleb(d, p)
        end = p + n
        while p < end:
            _, p = uleb(d, p)
            _, p = uleb(d, p)
            pad, p = uleb(d, p)
            _, p = uleb(d, p)
            if pad:
                if pad >= size or pad & 3:
                    raise ValueError("landing pad outside FDE at %08X" % start)
                pads[start + pad] = start
    return pads


class Recovery:
    def __init__(self, elf, log=print):
        self.elf, self.log = elf, log
        self.prog = Program(elf, None, log=lambda *a: None)
        self.insns = self.prog.insns
        self.in_text = self.prog.in_text
        self.fdes = [f for f in parse_eh_frame(elf)
                     if self.in_text(f[0]) and f[1]]
        self.pads = landing_pads(elf, self.fdes)
        self.switches, self.unresolved = swmod.recover(
            elf, self.insns, self.in_text)
        self.slicer = swmod.Slicer(self.insns)
        for jr, s in self.switches.items():
            for t in set(s.targets):
                self.slicer.table_targets.setdefault(t, []).append(jr)
        self.case_targets = {t for s in self.switches.values()
                             for t in s.targets}
        self.table_slots = {s.table + 4 * k for s in self.switches.values()
                            for k in range(s.count)}
        self.origin = {}                # entry -> first evidence
        self.rejected = collections.defaultdict(list)
        self.fde_starts = sorted(f[0] for f in self.fdes)
        self.fde_size = {f[0]: f[1] for f in self.fdes}

    # ---- tests -----------------------------------------------------------
    def add(self, a, why):
        if a not in self.origin:
            self.origin[a] = why

    def inside_fde(self, a):
        """True if a lies strictly inside a function described by .eh_frame."""
        k = bisect.bisect_right(self.fde_starts, a) - 1
        if k < 0:
            return False
        s = self.fde_starts[k]
        return s < a < s + self.fde_size[s]

    def is_delay_slot(self, a):
        p = self.insns.get(a - 4)
        return p is not None and p.has_delay_slot

    def is_prologue(self, a):
        i = self.insns.get(a)
        return (i is not None and i.name in ("ADDIU", "DADDIU")
                and i.rs == 29 and i.rt == 29 and i.simm < 0)

    def boundary_before(self, a):
        """Nothing can fall through into a (ignoring alignment padding)."""
        if self.is_delay_slot(a):
            return False
        q = a - 4
        while q in self.insns and self.insns[q].word == 0:
            ctl = self.insns.get(q - 4)
            if ctl is not None and ctl.has_delay_slot:
                return swmod.is_uncond(ctl)     # q is its (nop) delay slot
            q -= 4
        if q not in self.insns:
            return True
        ctl = self.insns.get(q - 4)
        if ctl is not None and ctl.has_delay_slot and swmod.is_uncond(ctl):
            return True
        return self.insns[q].name == "ERET"

    def looks_like_start(self, a):
        if not self.in_text(a) or a & 3 or self.is_delay_slot(a):
            return False
        if self.insns[a].word == 0:
            return False
        return self.boundary_before(a) or self.is_prologue(a)

    def walk(self, a, covered=(), limit=20000):
        """Decode the flow from a.  -> (valid, ends_by_itself, addresses)."""
        work, seen, ends = [a], set(), False
        merged = False
        while work:
            x = work.pop()
            if x in seen:
                continue
            if x != a and x in self.origin and x in covered:
                ends = True                  # leaves through a known function
                continue
            if x in covered:
                merged = True
                continue
            if not self.in_text(x) or len(seen) > limit:
                return False, False, seen
            i = self.insns[x]
            if i.cat == CAT_INVALID:
                return False, False, seen
            seen.add(x)
            if not i.has_delay_slot:
                if i.name == "ERET":
                    ends = True
                    continue
                work.append(x + 4)
                continue
            ds = self.insns.get(x + 4)
            if ds is None or ds.has_delay_slot or ds.cat == CAT_INVALID:
                return False, False, seen
            seen.add(x + 4)
            if i.cat in (CAT_BRANCH, CAT_BRANCH_LIKELY):
                if not self.in_text(i.btarget):
                    return False, False, seen
                work.append(i.btarget)
                if not swmod.is_uncond(i):
                    work.append(x + 8)
            elif i.cat == CAT_JUMP:
                if not self.in_text(i.target):
                    return False, False, seen
                if i.name == "JAL":
                    work.append(x + 8)
                else:
                    ends = True                  # tail call or local jump
                    work.append(i.target)
            elif i.cat == CAT_JUMPR:
                if i.name == "JALR":
                    work.append(x + 8)
                elif i.rs == 31:
                    ends = True
                elif x in self.switches:
                    work.extend(self.switches[x].targets)
                else:
                    return False, False, seen
        return True, ends and not merged, seen

    def after_noreturn_call(self, a):
        """8-aligned, and the code before it (minus padding) ends in a call.

        Such a call never returns if a separate function starts here."""
        if a % 8 or self.is_delay_slot(a):
            return False
        q = a - 4
        while q in self.insns and self.insns[q].word == 0:
            c = self.insns.get(q - 4)
            if c is not None and c.has_delay_slot:
                break
            q -= 4
        return any(self.insns.get(c) is not None
                   and self.insns[c].name in ("JAL", "JALR")
                   for c in (q - 4, q))

    def after_padding(self, a):
        """16-aligned and preceded by alignment fill (hand-written asm)."""
        return (a % 16 == 0 and not self.is_delay_slot(a)
                and all(self.insns.get(x) is not None
                        and self.insns[x].word == 0 for x in (a - 4, a - 8))
                and not self.is_delay_slot(a - 8))

    def acceptable_pointer(self, v):
        """May an address that is only referenced as a value be an entry?"""
        if v in self.case_targets or self.inside_fde(v):
            return False
        if self.insns[v].word == 0:
            return False
        if not (self.looks_like_start(v) or self.after_noreturn_call(v)
                or self.after_padding(v)):
            return False
        return self.walk(v)[0]

    # ---- evidence --------------------------------------------------------
    def strong_entries(self):
        if self.in_text(self.elf.entry):
            self.add(self.elf.entry, "elf-entry")
        for f in self.fdes:
            self.add(f[0], "eh_frame")
        for a, i in self.insns.items():
            if i.name == "JAL" and self.in_text(i.target):
                self.add(i.target, "jal")
        for name in (".ctors", ".dtors"):
            s = self.elf.section(name)
            if not s:
                continue
            for k in range(0, len(s.data) - 3, 4):
                v = struct.unpack_from("<I", s.data, k)[0]
                if v & 3 == 0 and self.in_text(v):
                    self.add(v, "ctors")

    def data_pointers(self):
        out = set()
        for sec in self.elf.sections:
            if (not sec.is_alloc or sec.is_exec or not sec.data
                    or not sec.addr or sec.name in NOT_POINTER_DATA):
                continue
            for k in range(0, len(sec.data) - 3, 4):
                v = struct.unpack_from("<I", sec.data, k)[0]
                if v & 3 or not self.in_text(v) or sec.addr + k in self.table_slots:
                    continue
                if v in out or v in self.origin:
                    out.add(v)
                elif self.acceptable_pointer(v):
                    out.add(v)
                    self.add(v, "data-pointer")
                elif v not in self.case_targets:
                    self.rejected["data-pointer"].append(v)
        return out

    def code_constants(self):
        out = set()
        for a, i in self.insns.items():
            if i.name not in ("ADDIU", "DADDIU", "ORI"):
                continue
            if i.rs in (0, 28, 29) or i.rt == 0:
                continue
            defs, _ = self.slicer.reaching_defs(i.rs, a, limit=120)
            his = {self.insns[d].imm for d in defs
                   if self.insns[d].name == "LUI"}
            if not his:
                continue
            for hi in his:
                low = i.imm if i.name == "ORI" else i.simm
                v = ((hi << 16) + low) & 0xFFFFFFFF
                if v & 3 or not self.in_text(v):
                    continue
                if v in self.origin:
                    out.add(v)
                elif self.acceptable_pointer(v):
                    out.add(v)
                    self.add(v, "code-address")
                else:
                    self.rejected["code-address"].append(v)
        return out

    def jump_targets(self):
        """A `j` that crosses a known function start is a tail call."""
        known = sorted(self.origin)
        for a, i in sorted(self.insns.items()):
            if i.name != "J" or not self.in_text(i.target):
                continue
            t = i.target
            if t in self.origin:
                continue
            lo, hi = min(a, t), max(a, t)
            k = bisect.bisect_right(known, lo)
            if k >= len(known) or known[k] > hi:
                continue
            if self.acceptable_pointer(t) and self.boundary_before(t):
                self.add(t, "j-target")

    def flow_cover(self, roots, covered):
        """Add to `covered` everything the recompiler reaches from roots.

        Coverage does not depend on which function owns an instruction, so
        this is much cheaper than Program.partition()."""
        work = list(roots)
        while work:
            a = work.pop()
            if a in covered or not self.in_text(a):
                continue
            covered.add(a)
            i = self.insns[a]
            if not i.has_delay_slot:
                work.append(a + 4)
                continue
            if self.in_text(a + 4):
                covered.add(a + 4)
            if i.cat in (CAT_BRANCH, CAT_BRANCH_LIKELY):
                work.extend((i.btarget, a + 8))
            elif i.name == "J":
                work.append(i.target)
            elif i.name in ("JAL", "JALR"):
                work.append(a + 8)
            elif a in self.switches:
                work.extend(self.switches[a].targets)

    def uncovered(self, covered):
        run = None
        for lo, hi in self.prog.text:
            for a in range(lo, hi, 4):
                if a not in covered:
                    if run is None:
                        run = a
                elif run is not None:
                    yield run, a
                    run = None
            if run is not None:
                yield run, hi
                run = None

    def gap_functions(self):
        covered = set()
        self.flow_cover(self.origin, covered)
        for rounds in range(1, 41):
            found = 0
            for lo, hi in list(self.uncovered(covered)):
                for s in range(lo, hi, 4):
                    if (s in covered or s in self.origin
                            or s in self.case_targets):
                        continue
                    if not self.looks_like_start(s) or self.inside_fde(s):
                        continue
                    if not (self.is_prologue(s) or s % 8 == 0):
                        continue
                    ok, own_end, _ = self.walk(s, covered)
                    if ok and (own_end or self.is_prologue(s)):
                        self.add(s, "gap")
                        self.flow_cover([s], covered)
                        found += 1
            self.log("gap round %d: %d functions" % (rounds, found))
            if not found:
                break

    def run(self):
        self.strong_entries()
        self.ptr = self.data_pointers()
        self.xref = self.code_constants()
        self.jump_targets()
        self.gap_functions()
        for pad in self.pads:
            self.xref.add(pad)

    # ---- output ----------------------------------------------------------
    def database(self, path):
        entries = set(self.origin)
        # Function extents with switch cases kept inside their function.
        p = self.prog
        p.switches = {a: sorted(set(s.targets))
                      for a, s in self.switches.items()}
        p.entries = set(entries)
        p.partition()
        funcs, owner_of = [], {}
        for ea in sorted(entries):
            fn = p.functions[ea]
            addrs = sorted(set(fn.addrs)
                           | {d for d in fn.delay_slots if p.owner.get(d) == ea})
            chunks = []
            for a in addrs:
                if chunks and chunks[-1][1] == a:
                    chunks[-1][1] = a + 4
                else:
                    chunks.append([a, a + 4])
            for a in addrs:
                owner_of[a] = ea
            funcs.append(dict(ea=ea, name="sub_%X" % ea, chunks=chunks,
                              flags=0, noret=False, thunk=False, lib=False,
                              source=self.origin[ea]))
        sws = []
        for jr, s in sorted(self.switches.items()):
            sws.append(dict(ea=jr, func=owner_of.get(jr, 0), jumps=s.table,
                            ncases=s.count, elbase=0, startea=s.guard,
                            targets=list(dict.fromkeys(s.targets)),
                            source=s.how))
        segs = [dict(name=s.name, start=s.addr, end=s.addr + s.size,
                     perm=4 | (2 if s.flags & 1 else 0) | (1 if s.is_exec else 0),
                     type=2 if s.is_exec else 3, bitness=1)
                for s in self.elf.sections if s.is_alloc and s.addr and s.size]
        lo, hi = self.elf.image()[0], max(s["end"] for s in segs)
        meta = dict(imagebase=lo, entry=self.elf.entry, min_ea=lo, max_ea=hi,
                    input=os.path.basename(self.elf.path),
                    generator="tools/zero_analysis/recover.py (no IDA)")
        with open(path, "w", newline="\n") as fp:
            json.dump(dict(meta=meta, segments=segs, functions=funcs,
                           switches=sws, names={}), fp)

    def seeds(self, path):
        data = dict(xref=sorted(self.xref), ptr=sorted(self.ptr),
                    flow=[], landing_pads=sorted(self.pads))
        with open(path, "w", newline="\n") as fp:
            json.dump(data, fp)


def recompiler_partition(elf, db_path, seeds_path):
    """Repeat what `python -m ps2recomp` does before it emits C."""
    prog = Program(elf, db_path, log=lambda *a: None)
    prog.seed()
    with open(seeds_path) as fp:
        seeds = json.load(fp)
    for key in ("xref", "ptr"):
        prog.entries.update(a for a in seeds[key] if prog.in_text(a))
    prog.partition()
    return prog


def gap_report(r, prog):
    """Classify every byte the recompiler will not translate."""
    out = []
    for lo, hi in prog.uncovered_ranges():
        words = [prog.words[a] for a in range(lo, hi, 4)]
        nz = [a for a in range(lo, hi, 4) if prog.words[a]]
        if not nz:
            kind = "zero-padding"
        else:
            first = nz[0]
            invalid = any(prog.insns[a].cat == CAT_INVALID for a in nz)
            if invalid:
                kind = "undecodable-words"
            elif all(prog.insns[a].name in ("BEQ", "J", "JR", "NOP", "SLL")
                     or prog.insns[a - 4].has_delay_slot for a in nz):
                kind = "dead-jump-or-return-stub"
            elif r.inside_fde(first):
                kind = "unreachable-inside-eh_frame-function"
            else:
                kind = "unreferenced-fragment"
        out.append(dict(start=lo, end=hi, kind=kind,
                        nonzero_words=sum(1 for w in words if w)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("elf")
    ap.add_argument("--db", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--report")
    args = ap.parse_args(argv)
    elf = ElfFile(args.elf)
    r = Recovery(elf)
    r.run()
    for path in (args.db, args.seeds):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    r.database(args.db)
    r.seeds(args.seeds)
    prog = recompiler_partition(elf, args.db, args.seeds)
    total = prog.stats["text_bytes"]
    gaps = gap_report(r, prog)
    zero_words = sum(1 for a, w in prog.words.items()
                     if not w and a not in prog.owner) * 4
    kinds = collections.Counter()
    kind_bytes = collections.Counter()
    for g in gaps:
        kinds[g["kind"]] += 1
        kind_bytes[g["kind"]] += g["end"] - g["start"]
    print("switches: %d (%s)" % (len(r.switches), dict(collections.Counter(
        s.how for s in r.switches.values()))))
    print("unresolved jr (not $ra): %d" % len(r.unresolved))
    for a, why in sorted(r.unresolved.items()):
        print("   %08X  %s" % (a, why))
    print("eh_frame functions: %d, landing pads: %d"
          % (len(r.fdes), len(r.pads)))
    print("database functions: %d %s" % (len(r.origin), dict(
        collections.Counter(r.origin.values()))))
    print("recompiler: %d functions, %d/%d bytes = %.3f%%" % (
        prog.stats["functions"], prog.stats["covered_bytes"], total,
        prog.stats["coverage"]))
    print("uncovered: %d bytes in %d ranges; zero words %d bytes; "
          "coverage of non-zero words %.3f%%" % (
              total - prog.stats["covered_bytes"], len(gaps), zero_words,
              100.0 * prog.stats["covered_bytes"] / (total - zero_words)))
    for k in kinds:
        print("   %-40s %5d ranges %7d bytes" % (k, kinds[k], kind_bytes[k]))
    print("delay-slot entry conflicts: %d" % len(prog.pathological_delay_slots()))
    if args.report:
        with open(args.report, "w") as fp:
            json.dump(dict(
                switches=len(r.switches),
                unresolved_jr={"0x%08X" % a: w for a, w in r.unresolved.items()},
                gaps=gaps,
                rejected={k: sorted(set(v)) for k, v in r.rejected.items()},
                origin={"0x%08X" % a: w for a, w in sorted(r.origin.items())},
                stats={k: v for k, v in prog.stats.items()
                       if k != "seed_table_addrs"}), fp, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
