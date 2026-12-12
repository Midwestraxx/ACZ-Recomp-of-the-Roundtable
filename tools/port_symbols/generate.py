"""Write config/zero/{sdk_symbols,manual_symbols,overrides,hooks}.json.

    python tools/port_symbols/generate.py [--report out.json]

sdk_symbols.json    automatic ports, graded by the strict comparison.
manual_symbols.json entries confirmed by reading the disassembly (see the
                    tables below).
overrides.json      only hand entries that Zero actually references.
A lib string containing "(aligned)" marks a candidate only; the recompiler
refuses to override such a name.
"""
import json, os, re, struct, sys
from common import *
import match, verify

# ---- facts established by reading disassembly -----------------------------
# AC5 address -> Zero address where the automatic alignment has no answer.
PAIR_FIX = {
    0x33DBB0: 0x30BB98,   # _sceCd_cbLoop (identical)
    0x33DB10: 0x30BAF8,   # _sceCd_cd_callback (identical)
    0x33DD50: 0x30BD08,   # _sceCd_cd_read_intr (identical)
    0x33DC80: 0x30BC68,   # sceCdInitEeCB (rewritten body, same arguments)
}
# Present in AC5, not linked into Zero.
ABSENT = {
    "sceCdRead", "sceCdReadIOPm", "sceCdGetToc", "sceCdSeek",
    "sceCdGetError", "sceCdStatus", "sceCdBreak",
}
# Identified in Zero only (no AC5 symbol).
ZERO_ONLY = {
    0x30D0D8: ("sceCdReadClock",
               "libcdvd; hand: S-command 1, copies 8-byte sceCdCLOCK to a0"),
}
# scePad2End is only reached by a jump; it is a function in config/zero/ida_db.json.
EXTRA_OVERRIDES = {"sceCdReadClock": "hle_sceCdReadClock",
                   "scePad2End": "hle_scePad2End"}
# config/overrides.json keys given as AC5 addresses -> name used for Zero.
CANON = {"0x0033E920": "sceCdInit", "0x0033E3C8": "sceCdSearchFile",
         "0x0033EDF8": "sceCdDiskReady"}
HAND_NOTE = "hand-verified cross-game"


def references(img, targets):
    """target -> addresses that jump to it, form its address or store it."""
    refs = {t: set() for t in targets}
    for i in img.p.insns.values():
        if i.name in ("J", "JAL") and i.target in refs:
            refs[i.target].add(i.addr)
        if (i.cat in (r5900.CAT_BRANCH, r5900.CAT_BRANCH_LIKELY)
                and i.btarget in refs
                and not (i.btarget <= i.addr < img.end(i.btarget))):
            refs[i.btarget].add(i.addr)
    hi = {}
    for a in range(img.lo, img.hi, 4):
        w = img.p.words[a]
        op, rs, rt, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
        if op == 15:
            hi[rt] = (imm << 16, a)
        elif op in (9, 13) and rs in hi and a - hi[rs][1] < 64:
            v = hi[rs][0] + (imm - 0x10000 if op == 9 and imm & 0x8000 else imm)
            if v in refs:
                refs[v].add(a)
    for s in img.elf.sections:
        if s.addr and s.data and not s.is_exec:
            for o in range(0, len(s.data) - 3, 4):
                v = struct.unpack_from("<I", s.data, o)[0]
                if v in refs:
                    refs[v].add(s.addr + o)
    return refs


def source_object(lib):
    m = re.match(r"[\w.]+\.[ao]\b", lib)
    return m.group(0) if m else "AC5 hand symbol"


def main():
    A, Z, mapping, rows = match.run()
    ac, zi = A.img, Z.img
    names = ac5_names()
    mapping.update(PAIR_FIX)

    # AC5 library functions outside the contiguous block: accept only a unique
    # strictly identical Zero function.
    normal = {}
    for z in zi.starts:
        normal.setdefault(tuple(verify.normalise(zi, z)), []).append(z)
    outside = {}
    for a in names:
        if a in mapping or a not in ac.index or a in A.funcs:
            continue
        na = tuple(verify.normalise(ac, a))
        if len(na) >= 6 and len(normal.get(na, ())) == 1:
            outside[a] = normal[na][0]
    mapping.update(outside)

    sdk = {}
    stats = dict(identical=0, similar=0, candidate=0, dropped=0)
    for a, (name, lib) in sorted(names.items()):
        z = mapping.get(a)
        if z is None or name in ABSENT:
            stats["dropped"] += 1
            continue
        la, lz, diffs, bad = verify.compare(ac, zi, a, z, mapping)
        if a in outside:
            sim, graph = 1.0, None
        else:
            sim = match.base_score(A, Z, a, z)
            graph = match.graph_score(A, Z, a, z, mapping)
        same = normal.get(tuple(verify.normalise(zi, z)), [])
        rivals = [y for y in same
                  if not verify.compare(ac, zi, a, y, mapping)[3]]
        if (not diffs and not bad and la >= 6
                and (len(rivals) <= 1 or (graph or 0) >= 0.9)):
            grade = "identical"
        elif sim >= 0.75 and ((graph is not None and graph >= 0.4)
                              or sim > 1.0 or (sim >= 0.9 and la >= 20)):
            grade = "similar"
        elif sim >= 0.75:
            grade = "candidate"
        else:
            stats["dropped"] += 1
            continue
        if "(aligned)" in lib:
            grade = "candidate"          # AC5's own name was only aligned
        stats[grade] += 1
        tag = "%s; from AC5 %06X: %s" % (source_object(lib), a, grade)
        if grade == "candidate":
            tag += " (aligned)"
        if z in sdk:
            raise ValueError("two AC5 names on %08X" % z)
        sdk[z] = dict(name=name, lib=tag,
                      words=lz if grade == "identical" else 0)

    ov = jload("config/overrides.json")
    byname = {v[0]: a for a, v in names.items()}
    hand, handlers = {}, {}
    for key, handler in ov.items():
        name = CANON.get(key, key)
        a = int(key, 16) if key.startswith("0x") else byname[key]
        if name in ABSENT:
            continue
        hand[mapping[a]] = (name, a)
        handlers[mapping[a]] = handler
    for z, (name, _why) in ZERO_ONLY.items():
        hand[z] = (name, None)
        if name in EXTRA_OVERRIDES:
            handlers[z] = EXTRA_OVERRIDES[name]

    manual = {}
    for z, (name, a) in sorted(hand.items()):
        src = ZERO_ONLY[z][1] if a is None else "AC5 %06X; %s" % (a, HAND_NOTE)
        manual[z] = dict(name=name, src=src)
        sdk.pop(z, None)
    # Candidates shown to be wrong.  2FC300 is the SignalSema syscall stub
    # (v1 = 0x42), not scePrintf.
    sdk.pop('0x002FC300', None)
    sdk.pop(0x002FC300, None)
    # a hand name must be unique, or the by-name override lookup is refused
    hand_names = {n for n, _ in hand.values()}
    for z, v in sdk.items():
        if v["name"] in hand_names:
            raise ValueError("duplicate hand name %s at %08X" % (v["name"], z))

    refs = references(zi, list(handlers))
    dead = sorted(z for z in handlers if not refs[z])
    # Referenced only by a tail jump, which the baseline partition folds into
    # the caller: not a recovered function without an analysis database.
    unrecovered = sorted(z for z in handlers
                         if refs[z] and z not in zi.recovered)
    live = {z: h for z, h in handlers.items()
            if z not in dead and z not in unrecovered}
    overrides = {hand[z][0]: live[z] for z in sorted(live)}

    out = os.path.join(REPO, "config", "zero")
    os.makedirs(out, exist_ok=True)

    def dump(fn, obj):
        with open(os.path.join(out, fn), "w", newline="\n") as fp:
            json.dump(obj, fp, indent=1)
            fp.write("\n")

    dump("sdk_symbols.json", {"0x%08X" % k: v for k, v in sorted(sdk.items())})
    dump("manual_symbols.json",
         {"0x%08X" % k: v for k, v in sorted(manual.items())})
    dump("overrides.json", overrides)
    dump("hooks.json", {})
    print("sdk:", len(sdk), stats, "outside-block unique:", len(outside))
    print("manual:", len(manual), "overrides:", len(overrides))
    print("unreferenced (dead), left out:",
          ["%s@%06X" % (hand[z][0], z) for z in dead])
    print("referenced but not recovered by the baseline, left out:",
          ["%s@%06X from %s" % (hand[z][0], z,
                                ["%06X" % r for r in sorted(refs[z])])
           for z in unrecovered])

    if "--report" in sys.argv:
        rep = []
        for z, (name, a) in sorted(hand.items()):
            r = dict(name=name, zero="%06X" % z, ac5=a and "%06X" % a,
                     handler=handlers.get(z),
                     refs=sorted("%06X" % x for x in refs.get(z, ())),
                     live=z in live)
            if a is not None:
                la, lz, diffs, bad = verify.compare(ac, zi, a, z, mapping)
                r.update(la=la, lz=lz, bad=bad,
                         ndiff=sum(max(d[2] - d[1], d[4] - d[3])
                                   for d in diffs))
            rep.append(r)
        with open(sys.argv[sys.argv.index("--report") + 1], "w") as fp:
            json.dump(rep, fp, indent=1)


if __name__ == "__main__":
    main()
