"""Score recover.py against AC5's IDA export, which recover.py never reads.

    python tools/zero_analysis/validate_ac5.py <SLUS_208.51> <outdir>
"""
import bisect
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import recover                                                    # noqa: E402
from ps2recomp.elf import ElfFile                                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))


def pr(label, mine, truth):
    tp = len(mine & truth)
    print("%-44s mine %6d  truth %6d  tp %6d  precision %6.2f%%  recall %6.2f%%"
          % (label, len(mine), len(truth), tp,
             100.0 * tp / max(1, len(mine)), 100.0 * tp / max(1, len(truth))))


def main():
    elf_path, out = sys.argv[1], sys.argv[2]
    db = os.path.join(out, "db.json")
    seeds = os.path.join(out, "seeds.json")
    recover.main([elf_path, "--db", db, "--seeds", seeds,
                  "--report", os.path.join(out, "report.json")])
    elf = ElfFile(elf_path)
    gt_db = os.path.join(ROOT, "config", "ida_db.json")
    gt_seeds = os.path.join(ROOT, "config", "ida_seeds.json")
    gt = json.load(open(gt_db))
    my = json.load(open(db))

    print("== switches ==")
    g = {s["ea"]: set(s["targets"]) for s in gt["switches"]}
    m = {s["ea"]: set(s["targets"]) for s in my["switches"]}
    pr("sites", set(m), set(g))
    pr("(site, target) pairs, all sites",
       {(a, t) for a in m for t in m[a]}, {(a, t) for a in g for t in g[a]})
    pr("(site, target) pairs, shared sites",
       {(a, t) for a in set(m) & set(g) for t in m[a]},
       {(a, t) for a in set(m) & set(g) for t in g[a]})
    print("shared sites with identical target sets: %d/%d"
          % (sum(m[a] == g[a] for a in set(m) & set(g)), len(set(m) & set(g))))
    chunks = sorted((c[0], c[1]) for f in gt["functions"] for c in f["chunks"])
    starts = [c[0] for c in chunks]

    def in_ida_chunk(a):
        k = bisect.bisect_right(starts, a) - 1
        return k >= 0 and a < chunks[k][1]

    for a in sorted(set(m) - set(g)):
        print("  site not in truth: %08X (inside an IDA function: %s)"
              % (a, in_ida_chunk(a)))

    print("== function entries ==")
    gf = {f["ea"] for f in gt["functions"] if elf.section(".text").addr
          <= f["ea"] < elf.section(".text").addr + elf.section(".text").size}
    mf = {f["ea"] for f in my["functions"]}
    pr("database functions vs IDA functions", mf, gf)
    truth_prog = recover.recompiler_partition(elf, gt_db, gt_seeds)
    mine_prog = recover.recompiler_partition(elf, db, seeds)
    tf, rf = set(truth_prog.functions), set(mine_prog.functions)
    pr("final recompiler entries", rf, tf)
    pr("my db functions vs truth final entries", mf, tf)
    origin = {f["ea"]: f["source"] for f in my["functions"]}
    by = collections.defaultdict(lambda: [0, 0, 0, 0])
    for a, why in origin.items():
        row = by[why]
        row[0] += 1
        if a in gf:
            row[1] += 1
        elif a in tf:
            row[2] += 1
        elif not in_ida_chunk(a):
            row[3] += 1
    print("by evidence: total / IDA function / other truth entry / "
          "outside all IDA functions / remainder (inside an IDA function)")
    for why, (n, f, t, o) in sorted(by.items()):
        print("  %-14s %5d %5d %5d %5d %5d" % (why, n, f, t, o, n - f - t - o))
    missed = gf - rf
    print("IDA functions that are not final entries: %d %s"
          % (len(missed), ["%08X" % a for a in sorted(missed)[:40]]))
    miss2 = tf - rf
    seeds_truth = json.load(open(gt_seeds))
    indirect = set(seeds_truth["ptr"]) | set(seeds_truth["xref"])
    print("truth final entries missing from mine: %d (of them IDA ptr/xref "
          "seeds: %d)" % (len(miss2), len(miss2 & indirect)))
    print("   " + " ".join("%08X" % a for a in sorted(miss2)[:60]))
    print("   of those, not even translated by mine: %d"
          % sum(a not in mine_prog.owner for a in miss2))

    print("== instructions translated ==")
    tc, mc = set(truth_prog.owner), set(mine_prog.owner)
    pr("all instructions", mc, tc)
    nz = {a for a, w in mine_prog.words.items() if w}
    pr("non-zero instructions", mc & nz, tc & nz)
    extra = (mc - tc) & nz
    print("non-zero words only mine translates: %d, of which inside an IDA "
          "function: %d" % (len(extra), sum(map(in_ida_chunk, extra))))
    lost = (tc - mc) & nz
    print("non-zero words only truth translates: %d %s"
          % (len(lost), ["%08X" % a for a in sorted(lost)[:20]]))
    print("coverage: mine %.3f%%  truth %.3f%%" % (
        mine_prog.stats["coverage"], truth_prog.stats["coverage"]))
    print("delay-slot entries: mine %s truth %s" % (
        [(hex(a), hex(b)) for a, b in mine_prog.pathological_delay_slots()],
        len(truth_prog.pathological_delay_slots())))


if __name__ == "__main__":
    main()
