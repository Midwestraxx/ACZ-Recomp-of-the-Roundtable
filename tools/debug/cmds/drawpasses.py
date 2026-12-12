"""Summarise a PS2_DRAWLOG capture as runs of draws that share a state.

  python tools/debug/dev.py drawpasses build/RUN/drawlog/draws.tsv [--present N] [--min VERTS]
"""
import argparse
import csv

ap = argparse.ArgumentParser()
ap.add_argument("log")
ap.add_argument("--present", type=int)
ap.add_argument("--min", type=int, default=0)
args = ap.parse_args()

rows = list(csv.DictReader(open(args.log), delimiter="\t"))
if args.present is None:                    # the one with the most draws
    count = {}
    for r in rows:
        count[r["present"]] = count.get(r["present"], 0) + 1
    args.present = int(max(count, key=count.get))
rows = [r for r in rows if int(r["present"]) == args.present]

KEY = ("rt", "fbpsm", "fbmask", "abe", "abcd", "fix", "ate", "atst", "aref", "afail",
       "date", "datm", "fba", "ztst", "zw", "tme", "texrt", "tfx", "tcc")
runs = []
for r in rows:
    k = tuple(r[c] if (c not in ("abcd", "fix") or r["abe"] == "1") else "-" for c in KEY)
    if not runs or runs[-1][0] != k:
        runs.append((k, []))
    runs[-1][1].append(r)

CD = {"0": "Cs", "1": "Cd", "2": "0"}
CC = {"0": "As", "1": "Ad", "2": "FIX"}


def blend(k):
    d = dict(zip(KEY, k))
    if d["abe"] != "1":
        return "opaque"
    a, b, c, e = d["abcd"]
    return "(%s-%s)*%s%s+%s" % (CD[a], CD[b], CC[c], "=" + d["fix"] if c == "2" else "", CD[e])


print("present %d: %d draws, %d state runs" % (args.present, len(rows), len(runs)))
for i, (k, rs) in enumerate(runs):
    verts = sum(int(r["verts"]) for r in rs)
    if verts < args.min:
        continue
    d = dict(zip(KEY, k))
    tex = sorted({"%s:%sx%s a%s-%s" % (r["tex"], r["texw"], r["texh"], r["texamin"], r["texamax"])
                  for r in rs if r["tme"] == "1" and r["texrt"] == "0"})
    flags = []
    if d["ate"] == "1":
        flags.append("atest %s/%s fail%s" % (d["atst"], d["aref"], d["afail"]))
    if d["date"] == "1":
        flags.append("DATE m%s" % d["datm"])
    if d["fba"] == "1":
        flags.append("FBA")
    if d["fbmask"] != "00000000":
        flags.append("mask " + d["fbmask"])
    if d["texrt"] != "0":
        flags.append("samples-rt %s" % d["texrt"])
    print("%4d rt%s/%s v=%-6d y=%4.0f..%-4.0f z%s%s %-22s %s va=%g..%g%s %s%s" % (
        i, d["rt"], d["fbpsm"], verts,
        min(float(r["y0"]) for r in rs), max(float(r["y1"]) for r in rs),
        d["ztst"], "w" if d["zw"] == "1" else "",
        blend(k), "tfx%s%s" % (d["tfx"], "a" if d["tcc"] == "1" else "") if d["tme"] == "1" else "flat",
        min(float(r["vamin"]) for r in rs), max(float(r["vamax"]) for r in rs),
        "", " ".join(flags), (" tex[%d] %s" % (len(tex), "; ".join(tex[:3]))) if tex else ""))
