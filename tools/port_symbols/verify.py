"""Strict pairwise check of AC5 function -> Zero function.

Compares raw instruction words. Only these may differ without being reported:
jal/j targets (the callees are compared by identity instead), lui halves of
guest addresses, and the low halves that complete such an address (or gp
offsets). Every other difference (registers, constants, RPC function numbers,
struct offsets, branch offsets, instruction count) is listed.

    python tools/port_symbols/verify.py pairs.json
pairs.json: [[ac5_addr, zero_addr, label], ...]  (hex strings)
"""
import difflib, json, sys
from common import *

def normalise(img, a):
    out, hi = [], set()
    for i in img.insns(a):
        w = i.word
        op, rs, rt, rd = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        imm = w & 0xFFFF
        if op in (2, 3):
            out.append(w & 0xFC000000); continue
        if op == 15 and 0x10 <= imm < 0x100:
            hi.add(rt); out.append(w & 0xFFFF0000); continue
        if (op in (9, 13) or op >= 32 or op in (26, 27, 30, 31)) and (rs in hi or rs == 28):
            out.append(w & 0xFFFF0000)
            if op < 40: hi.discard(rt)
            continue
        if op == 0 and (w & 63) in (0x21, 0x2D, 0x25) and (rs in hi or rt in hi):
            hi.add(rd)
        elif op in (8, 9, 13, 24, 25) or 32 <= op < 40 or op in (55, 30):
            hi.discard(rt)
        out.append(w)
    return out

def compare(A, Z, a, z, mapping):
    x, y = normalise(A, a), normalise(Z, z)
    diffs = [op for op in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
             if op[0] != "equal"]
    ca, cz = A.calls(a), Z.calls(z)
    bad_calls = []
    if len(ca) != len(cz):
        bad_calls.append("call count %d/%d" % (len(ca), len(cz)))
    else:
        for p, q in zip(ca, cz):
            if mapping.get(p) not in (None, q):
                bad_calls.append("%06X->%06X expected %06X" % (p, q, mapping[p]))
    return len(x), len(y), diffs, bad_calls

if __name__ == "__main__":
    A, Z = load_ac5(), load_zero()
    pairs = [(int(a, 16), int(z, 16), n) for a, z, n in json.load(open(sys.argv[1]))]
    mapping = {a: z for a, z, _ in pairs}
    for a, z, n in pairs:
        la, lz, diffs, bad = compare(A, Z, a, z, mapping)
        nd = sum(max(d[2] - d[1], d[4] - d[3]) for d in diffs)
        print("%-28s %06X %06X words %d/%d differing %d %s" %
              (n, a, z, la, lz, nd, ("CALLS " + "; ".join(bad)) if bad else ""))
