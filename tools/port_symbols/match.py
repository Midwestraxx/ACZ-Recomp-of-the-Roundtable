"""Cross-game matcher for the Sony library region (AC5 libs 2.8 -> Zero 3.0).

Evidence used per candidate pair:
  * relaxed instruction similarity (addresses, jump targets and
    non-stack immediates of address-forming instructions masked)
  * referenced strings and small constants (RPC server ids, function numbers)
  * syscall number of kernel stubs
  * call-graph neighbourhood: callees at aligned positions, callers
  * link order (monotonic alignment inside the library region)

Writes a candidate report only. Nothing here is trusted as an override
target until it has been read by hand (see verify.py).

    python tools/port_symbols/match.py [out.json]
"""
import collections, difflib, json, sys
from common import *

AC5_RANGE = (0x32C300, 0x346FD8)   # libgraph .. libipu
ZERO_RANGE = (0x2F9800, 0x316B00)

def token(ins):
    w, op = ins.word, ins.word >> 26
    rs, rt = (w >> 21) & 31, (w >> 16) & 31
    imm = w & 0xFFFF
    if w == 0:
        return "nop"
    if op in (2, 3):
        return ins.name
    if op == 0 or op == 0x1C:
        return w
    if op == 15:                      # lui: keep hardware / RPC-id halves
        return ("lui", rt, imm if imm >= 0x1000 else 0)
    if op in (9, 13, 25):
        if rs == 29:                  # stack frame offsets move between builds
            return ("sp", ins.name)
        if rs == 0:
            return ("li", rt, imm)
        return (ins.name, rs, rt)
    if 32 <= op <= 63 or op in (26, 27, 30, 31):
        return (ins.name, rt if rs != 29 else 0, "sp" if rs == 29 else rs)
    if ins.cat in (r5900.CAT_BRANCH, r5900.CAT_BRANCH_LIKELY):
        return (ins.name, rs, rt)
    return (w >> 16, imm)

class Lib:
    def __init__(self, img, lo, hi):
        self.img = img
        self.funcs = [a for a in img.starts if lo <= a < hi]
        self.tok = {a: [token(i) for i in img.insns(a)] for a in self.funcs}
        self.str = {a: frozenset(img.strings(a)) for a in self.funcs}
        self.sys = {a: img.syscall(a) for a in self.funcs}
        self.ids = {a: frozenset(c for c in img.consts(a)
                    if 0x80000100 <= c < 0x80002000) for a in self.funcs}
        self.calls = {a: img.calls(a) for a in self.funcs}
        self.callers = collections.Counter(t for a in img.starts for t in img.calls(a))

def base_score(A, Z, a, z, cache={}):
    if (a, z) not in cache:
        sa, sz = A.sys[a], Z.sys[z]
        if sa is not None or sz is not None:
            s = 1.0 if sa == sz else 0.0
        else:
            x, y = A.tok[a], Z.tok[z]
            if min(len(x), len(y)) * 3 < max(len(x), len(y)):
                s = 0.0
            else:
                s = difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()
            if A.str[a] and Z.str[z]:
                j = len(A.str[a] & Z.str[z]) / len(A.str[a] | Z.str[z])
                s = s + 0.6 * j if j else s - 0.1
            if A.ids[a] or Z.ids[z]:
                s += 0.3 if A.ids[a] == Z.ids[z] else -0.2
        cache[(a, z)] = s
    return cache[(a, z)]

def graph_score(A, Z, a, z, mapping):
    """Agreement of mapped callees (in call order); -1..1, None if no signal."""
    ca = [mapping.get(t) for t in A.calls[a]]
    known = [c for c in ca if c is not None]
    if not known:
        return None
    cz = Z.calls[z]
    sm = difflib.SequenceMatcher(None, ca, cz, autojunk=False)
    hit = sum(b.size for b in sm.get_matching_blocks())
    return hit / max(len(known), 1) * 2 - 1

def align(A, Z, mapping):
    """Monotonic (Needleman-Wunsch) alignment of the two function lists."""
    fa, fz = A.funcs, Z.funcs
    n, m = len(fa), len(fz)
    W = [[0.0] * m for _ in range(n)]
    for i, a in enumerate(fa):
        for j, z in enumerate(fz):
            s = base_score(A, Z, a, z)
            g = graph_score(A, Z, a, z, mapping) if s > 0.3 else None
            if g is not None:
                s += 0.35 * g
            tiny = len(A.tok[a]) < 8
            W[i][j] = (s - 0.5) * (0.3 if tiny else min(3.0, 0.5 + len(A.tok[a]) / 30))
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = max(D[i-1][j], D[i][j-1], D[i-1][j-1] + W[i-1][j-1])
    i, j, out = n, m, {}
    while i and j:
        if W[i-1][j-1] > 0 and D[i][j] == D[i-1][j-1] + W[i-1][j-1]:
            out[fa[i-1]] = fz[j-1]; i -= 1; j -= 1
        elif D[i][j] == D[i-1][j]:
            i -= 1
        else:
            j -= 1
    return out

def run():
    A = Lib(load_ac5(), *AC5_RANGE)
    Z = Lib(load_zero(), *ZERO_RANGE)
    mapping = {}
    for _ in range(4):
        new = align(A, Z, mapping)
        # seed the call graph with order-free strong matches too
        if new == mapping:
            break
        mapping = new
    names = ac5_names()
    rows = []
    for a in A.funcs:
        ranked = sorted(((base_score(A, Z, a, z) +
                          0.35 * (graph_score(A, Z, a, z, mapping) or 0), z)
                         for z in Z.funcs), reverse=True)[:4]
        z = mapping.get(a)
        rows.append(dict(
            ac5="0x%06X" % a, name=names.get(a, ("",))[0], words=len(A.tok[a]),
            zero="0x%06X" % z if z else None,
            sim=round(base_score(A, Z, a, z), 3) if z else None,
            zwords=len(Z.tok[z]) if z else None,
            graph=graph_score(A, Z, a, z, mapping) if z else None,
            best=[["0x%06X" % y, round(s, 3)] for s, y in ranked]))
    return A, Z, mapping, rows

if __name__ == "__main__":
    A, Z, mapping, rows = run()
    ov = jload("config/overrides.json")
    nm = {v[0]: a for a, v in ac5_names().items()}
    ova = {(int(k, 16) if k.startswith("0x") else nm[k]): k for k in ov}
    for r in rows:
        r["override"] = ova.get(int(r["ac5"], 16))
    if len(sys.argv) > 1:
        json.dump(rows, open(sys.argv[1], "w"), indent=1)
    for r in rows:
        mark = "OV " if r["override"] else "   "
        alt = "" if r["zero"] == r["best"][0][0] else "alt " + str(r["best"][:2])
        print(mark, r["ac5"][2:], r["words"], (r["name"] or "-")[:30],
              r["zero"] and r["zero"][2:], r["zwords"], r["sim"],
              "" if r["graph"] is None else "g%.2f" % r["graph"], alt)
