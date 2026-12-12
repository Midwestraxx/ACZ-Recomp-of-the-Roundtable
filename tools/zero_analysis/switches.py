"""Jump-table recovery for GCC-built MIPS R5900 executables.

The register feeding each `jr` (not `jr $ra`) is sliced backwards over the
control-flow graph.  A switch is accepted when it is a word load from
`constant + (index << 2)`.  The entry count comes from the `sltiu` range check
that guards the dispatch (or an `andi` mask on the index).
"""
from ps2recomp.r5900 import (CAT_BRANCH, CAT_BRANCH_LIKELY, CAT_JUMP,
                             CAT_JUMPR)

BRANCH_CATS = (CAT_BRANCH, CAT_BRANCH_LIKELY)
CALLEE_SAVED = {16, 17, 18, 19, 20, 21, 22, 23, 28, 29, 30}
ITYPE_RT = {"ADDI", "ADDIU", "SLTI", "SLTIU", "ANDI", "ORI", "XORI", "LUI",
            "DADDI", "DADDIU", "LB", "LBU", "LH", "LHU", "LW", "LWU", "LWL",
            "LWR", "LD", "LDL", "LDR", "LQ"}
NO_GPR_WRITE = {"NOP", "SYNC", "MTHI", "MTLO", "MTSA", "MTSAB", "MTSAH",
                "BREAK", "SYSCALL", "MTHI1", "MTLO1", "PMTHI", "PMTLO",
                "PMTHL", "TGE", "TGEU", "TLT", "TLTU", "TEQ", "TNE"}


def written_gpr(i):
    """GPR number written by instruction i, or None."""
    if i.word == 0:
        return None
    n = i.name
    if i.cat in BRANCH_CATS:
        return 31 if i.writes_ra else None
    if i.cat == CAT_JUMP:
        return 31 if n == "JAL" else None
    if i.cat == CAT_JUMPR:
        return i.rd if n == "JALR" else None
    if i.op == 0:
        if n in NO_GPR_WRITE:
            return None
        if n in ("MULT", "MULTU"):          # R5900 three-operand multiply
            return i.rd or None
        if n in ("DIV", "DIVU"):
            return None
        return i.rd or None
    if i.op == 0x1C:
        if n in NO_GPR_WRITE or n.startswith("DIV") or n.startswith("PDIV"):
            return None
        return i.rd or None
    if n in ITYPE_RT:
        return i.rt or None
    if n in ("MFC0", "MFC1", "CFC1", "QMFC2", "CFC2"):
        return i.rt or None
    return None


def is_uncond(i):
    """Control never falls through past this transfer's delay slot."""
    if i.name == "J":
        return True
    if i.name == "JR":
        return True
    if i.name in ("BEQ", "BEQL") and i.rs == i.rt:
        return True
    return False


class Slicer:
    def __init__(self, insns):
        self.insns = insns
        self.branch_to = {}
        for a, i in insns.items():
            if i.cat in BRANCH_CATS:
                self.branch_to.setdefault(i.btarget, []).append(a)
            elif i.name == "J":
                self.branch_to.setdefault(i.target, []).append(a)
        self.table_targets = {}      # filled in as switches are recovered

    def preds(self, a):
        """Instructions that can execute immediately before the one at a."""
        out = []
        ctl = self.insns.get(a - 8)
        if (a - 4) in self.insns:
            if ctl is not None and ctl.has_delay_slot:
                if not is_uncond(ctl):
                    # a likely branch annuls its delay slot when not taken
                    out.append(a - 8 if ctl.cat == CAT_BRANCH_LIKELY else a - 4)
            else:
                out.append(a - 4)
        for b in self.branch_to.get(a, ()):
            out.append(b + 4)
        # a case label of an already recovered switch
        for jr in self.table_targets.get(a, ()):
            out.append(jr + 4)
        return out

    def reaching_defs(self, reg, at, limit=600):
        found, unknown = set(), False
        seen = set()
        work = list(self.preds(at))
        if not work:
            unknown = True
        while work:
            p = work.pop()
            if p in seen:
                continue
            seen.add(p)
            if len(seen) > limit:
                unknown = True
                break
            i = self.insns[p]
            if written_gpr(i) == reg:
                found.add(p)
                continue
            if i.name in ("JAL", "JALR") and reg not in CALLEE_SAVED:
                unknown = True          # value produced or clobbered by a call
                continue
            nxt = self.preds(p)
            if not nxt:
                unknown = True
            work.extend(nxt)
        return sorted(found), unknown

    # ---- symbolic values -------------------------------------------------
    def value(self, reg, at, depth=0, stack=frozenset()):
        if reg == 0:
            return ("c", 0)
        if depth > 12:
            return ("u", "deep")
        defs, unknown = self.reaching_defs(reg, at)
        vals = []
        for d in defs:
            if (d, reg) in stack:
                continue
            v = self.def_value(d, depth + 1, stack | {(d, reg)})
            if v not in vals:
                vals.append(v)
        if len(vals) == 1:
            return vals[0]
        if not vals:
            return ("u", "arg-or-call")
        known = [v for v in vals if v[0] != "u"]
        if len(known) == 1:
            return known[0]
        return ("phi", tuple(vals))

    def def_value(self, d, depth, stack):
        i = self.insns[d]
        n = i.name

        def v(r):
            return self.value(r, d, depth, stack)

        if n == "LUI":
            return ("c", (i.imm << 16) & 0xFFFFFFFF)
        if n in ("ADDIU", "DADDIU", "ADDI"):
            return add(v(i.rs), ("c", i.simm & 0xFFFFFFFF))
        if n == "ORI":
            x = v(i.rs)
            if x[0] == "c":
                return ("c", x[1] | i.imm)
            return ("u", "ori")
        if n == "ANDI":
            return ("andi", i.imm)
        if n in ("ADDU", "DADDU", "ADD", "OR"):
            if i.rt == 0:
                return v(i.rs)
            if i.rs == 0:
                return v(i.rt)
            if n == "OR":
                return ("u", "or")
            return add(v(i.rs), v(i.rt))
        if n == "SLL":
            return ("sll", i.sa, i.rt, d)
        if n in ("LW", "LWU"):
            return ("lw", add(v(i.rs), ("c", i.simm & 0xFFFFFFFF)), d)
        return ("u", n)


def add(a, b):
    ts = []
    c = 0
    for x in (a, b):
        parts = x[1] if x[0] == "sum" else (x,)
        for p in parts:
            if p[0] == "c":
                c = (c + p[1]) & 0xFFFFFFFF
            else:
                ts.append(p)
    if not ts:
        return ("c", c)
    if c:
        ts.append(("c", c))
    if len(ts) == 1:
        return ts[0]
    return ("sum", tuple(ts))


def split_table_load(v):
    """('lw', base + index*4) -> (base, sll_term) or None."""
    if v[0] != "lw":
        return None
    a = v[1]
    if a[0] != "sum":
        return None
    consts = [p for p in a[1] if p[0] == "c"]
    others = [p for p in a[1] if p[0] != "c"]
    if len(consts) != 1 or len(others) != 2 and len(others) != 1:
        return None
    if len(others) != 1:
        return None
    idx = others[0]
    if idx[0] == "sll" and idx[1] == 2:
        return consts[0][1], idx
    if idx[0] == "phi" and all(p[0] == "sll" and p[1] == 2 for p in idx[1]):
        return consts[0][1], idx[1][0]
    return None


def find_bound(sl, jr, max_insns=40):
    """Entry count from the guard `sltiu t, idx, N ; beq/bne t, $0`."""
    insns = sl.insns
    seen = set()
    frontier = [(jr, p) for p in sl.preds(jr)]
    dist = 0
    while frontier and dist < max_insns:
        found = []
        nxt = []
        for succ, p in frontier:
            if p in seen:
                continue
            seen.add(p)
            i = insns[p]
            if i.name in ("BEQ", "BEQL", "BNE", "BNEL") and (
                    i.rt == 0 or i.rs == 0) and i.rs != i.rt:
                r = i.rs or i.rt
                defs, _ = sl.reaching_defs(r, p, limit=80)
                hit = [d for d in defs if insns[d].name == "SLTIU"
                       and insns[d].rt == r]
                if hit and len(hit) == len(defs):
                    found.extend((insns[d].simm, d) for d in hit)
                    continue
            nxt.extend((p, q) for q in sl.preds(p))
        if found:
            n, d = max(found)
            if 0 < n <= 4096:
                return n, d
        frontier = nxt
        dist += 1
    return None, None


def describe(v, depth=0):
    if v[0] == "c":
        return "0x%X" % v[1]
    if v[0] == "lw":
        return "lw[%s]" % describe(v[1], depth + 1)
    if v[0] == "sum":
        return "+".join(describe(p, depth + 1) for p in v[1])
    if v[0] == "sll":
        return "(idx<<%d)" % v[1]
    if v[0] == "u":
        return "?%s" % v[1]
    if v[0] == "andi":
        return "andi"
    if v[0] == "phi":
        if depth > 3:
            return "phi"
        return "phi(%s)" % "|".join(describe(p, depth + 1) for p in v[1][:4])
    return v[0]


class SwitchResult:
    def __init__(self, ea, table, count, guard, targets, how):
        self.ea, self.table, self.count = ea, table, count
        self.guard, self.targets, self.how = guard, targets, how


def recover(elf, insns, in_text, func_starts=()):
    """Return ({jr_ea: SwitchResult}, {jr_ea: reason} for the rest)."""
    sl = Slicer(insns)
    jrs = [a for a, i in sorted(insns.items())
           if i.name == "JR" and i.rs != 31 and i.cat == CAT_JUMPR]

    def entry_ok(t):
        if t & 3 or not in_text(t):
            return False
        prev = insns.get(t - 4)
        return not (prev is not None and prev.has_delay_slot)

    switches, rest = {}, {}
    for _round in range(3):             # case labels add CFG edges
        changed = False
        for jr in jrs:
            if jr in switches:
                continue
            v = sl.value(insns[jr].rs, jr)
            alts = v[1] if v[0] == "phi" else (v,)
            got = [x for x in (split_table_load(a) for a in alts) if x]
            if not got:
                rest[jr] = describe(v)
                continue
            bases = {g[0] for g in got}
            if len(bases) != 1:
                rest[jr] = "several table bases: " + describe(v)
                continue
            base, idx = got[0]
            if base & 3 or in_text(base) or not any(
                    s.addr <= base < s.addr + len(s.data)
                    for s in elf.sections if s.is_alloc and s.data):
                rest[jr] = "table base outside data: " + describe(v)
                continue
            count, guard = find_bound(sl, jr)
            how = "sltiu"
            if count is None:
                idxv = sl.value(idx[2], idx[3])
                if idxv[0] == "andi" and (idxv[1] & (idxv[1] + 1)) == 0:
                    count, guard, how = idxv[1] + 1, jr, "andi-mask"
            targets = []
            if count is not None:
                for k in range(count):
                    t = elf.word(base + 4 * k)
                    if not entry_ok(t):
                        break
                    targets.append(t)
                if len(targets) != count:
                    rest[jr] = ("bound %d but only %d valid entries at 0x%X"
                                % (count, len(targets), base))
                    continue
            else:
                # No range check found: take the run of nearby code words.
                how, guard = "unbounded-scan", jr
                for k in range(1024):
                    t = elf.word(base + 4 * k)
                    if not entry_ok(t) or abs(t - jr) > 0x4000:
                        break
                    targets.append(t)
                if len(targets) < 2:
                    rest[jr] = "no bound, no plausible table at 0x%X" % base
                    continue
                count = len(targets)
            switches[jr] = SwitchResult(jr, base, count, guard, targets, how)
            rest.pop(jr, None)
            for t in set(targets):
                sl.table_targets.setdefault(t, []).append(jr)
            changed = True
        if not changed:
            break
    return switches, rest
