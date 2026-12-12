"""Summarise a watchtime recording.  python tools/debug/dev.py watchsum FILE [--bin 30]"""
import csv
import statistics as st
import sys

rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
width = int(sys.argv[sys.argv.index("--bin") + 1]) if "--bin" in sys.argv else 30


def num(r, k):
    try:
        return float(r[k])
    except ValueError:
        return None


def sec(r):
    h, m, s = map(int, r["time"].split(":"))
    return h * 3600 + m * 60 + s


def clock(s):
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def mean(g, k):
    v = [x for x in (num(r, k) for r in g) if x is not None]
    return st.mean(v) if v else 0


rows = [r for r in rows if r["fps"]]
front = [r for r in rows if r["fg"] == "1"]
print("%d samples, %d with the game in front" % (len(rows), len(front)))
bins = {}
for r in rows:
    bins.setdefault(sec(r) // width * width, []).append(r)
print("start    front  fps avg/min fields | thread1 avg | gpu avg  other | cpu  speed | vram  ramfree pages max | skipped loads | log")
for key in sorted(bins):
    g = bins[key]
    skipped = sum(int(r["log_skipped"]) for r in g if r["log_skipped"])
    notes = sorted({n.split(" file=")[0][:44] for r in g for n in r["log_notes"].split(" | ")
                    if n and not n.startswith("nustream: open")})
    print("%s %3d%%  %3.0f /%3.0f  %3.0f | %3.0f | %3.0f %3.0f | %3.0f %3.0f | %4.0f %5.0f %5.0f | %4d %4d | %s" % (
        clock(key), 100 * sum(r["fg"] == "1" for r in g) / len(g),
        mean(g, "fps"), min(num(r, "fps") for r in g), mean(g, "fields"),
        mean(g, "t1_pct"), mean(g, "gpu3d_game"), mean(g, "gpu3d_other"),
        mean(g, "cpu_total_pct"), mean(g, "cpu_speed_pct"), mean(g, "vram_mb"),
        mean(g, "ram_free_mb"), max(num(r, "pages_in_s") for r in g), skipped,
        sum(int(r["tex_loads"]) for r in g), "; ".join(notes[:2])))

print("\nsamples in front, grouped by frame rate")
print("fps        n  | thread1 avg, share >=85% | gpu avg, share >=90% | cpu speed | pages/s | loads/sample")
for lo, hi in ((0, 30), (30, 45), (45, 55), (55, 58), (58, 999)):
    g = [r for r in front if lo <= num(r, "fps") < hi]
    if g:
        print("%3d-%-4s %4d | %3.0f  %3.0f%% | %3.0f  %3.0f%% | %3.0f | %4.0f | %.1f" % (
            lo, "" if hi == 999 else hi - 1, len(g), mean(g, "t1_pct"),
            100 * sum(num(r, "t1_pct") >= 85 for r in g) / len(g), mean(g, "gpu3d_game"),
            100 * sum(num(r, "gpu3d_game") >= 90 for r in g) / len(g),
            mean(g, "cpu_speed_pct"), mean(g, "pages_in_s"), mean(g, "tex_loads")))
slow_fields = [r for r in front if num(r, "fields") is not None and num(r, "fields") < 57]
print("\nsamples in front with the game clock under 57 fields/s: %d" % len(slow_fields))
for r in slow_fields[:20]:
    print("  ", r["time"], r["fields"], "fields", r["fps"], "fps")
