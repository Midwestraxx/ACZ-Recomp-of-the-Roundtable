"""Frame timing from PS2_PACE_LOG output.

dev.py jitter [--from PRESENT] [--to PRESENT] RUN_DIR...   (folders holding the .tsv
files)."""
import argparse
import csv
import pathlib
import statistics as st

ap = argparse.ArgumentParser()
ap.add_argument('--from', dest='lo', type=int, default=0)
ap.add_argument('--to', dest='hi', type=int, default=10**12)
ap.add_argument('dirs', nargs='+')
a = ap.parse_args()


def rows(path):
    with open(path) as f:
        yield from csv.DictReader(f, delimiter='\t')


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else 0


for d in map(pathlib.Path, a.dirs):
    print('==', d.parent.name if d.name == 'out' else d.name)
    if (d / 'pace_game.tsv').exists():
        G = [r for i, r in enumerate(rows(d / 'pace_game.tsv'))]
        if a.lo:   # the pace log has one row per present call, starting at 0
            G = G[a.lo:a.hi]
        t = [int(r['ns']) for r in G]
        gi = [(y - x) / 1e6 for x, y in zip(t, t[1:])]
        print('  game frames ready: interval ms median %.1f, 95th %.1f, 99th %.1f, max %.0f | over '
              '25 ms: %d, over 50 ms: %d' % (pct(gi, .5), pct(gi, .95), pct(gi, .99), max(gi, default=0),
                                             sum(x > 25 for x in gi), sum(x > 50 for x in gi)))
    if (d / 'pace_render.tsv').exists() and (d / 'pace_game.tsv').exists():
        R = [r for r in rows(d / 'pace_render.tsv') if r['submitted'] == '1' and r['shown'] == '1']
        R = [r for r in R if t and t[0] <= int(r['end_ns']) <= t[-1]]
        e = [int(r['end_ns']) for r in R]
        ri = [(y - x) / 1e6 for x, y in zip(e, e[1:])]
        long = [i for i, x in enumerate(ri) if x > 25]
        spacing = [(e[j + 1] - e[i + 1]) / 1e6 for i, j in zip(long, long[1:])]
        print('  pictures shown: %d | interval ms median %.1f, 95th %.1f, 99th %.1f, max %.0f | over '
              '25 ms: %d, over 50 ms: %d, over 100 ms: %d' % (len(R), pct(ri, .5), pct(ri, .95),
              pct(ri, .99), max(ri, default=0), len(long), sum(x > 50 for x in ri),
              sum(x > 100 for x in ri)))
        if spacing:
            print('    time between long gaps: median %.0f ms; %d of %d are 0.5-1.5 s apart'
                  % (st.median(spacing), sum(500 <= s <= 1500 for s in spacing), len(spacing)))
        worst = sorted(R[1:], key=lambda r: -int(r['total_us']))[:3]
        for r in worst:
            print('    slowest renderer pass %.0f ms: fence %.0f, acquire %.0f, record %.0f, submit '
                  '%.0f, present %.0f | %s uploads, %s fields, %s draws' % (
                      *[int(r[k]) / 1000 for k in ('total_us', 'fence_us', 'acquire_us',
                                                   'record_us', 'submit_us', 'present_us')],
                      r['uploads'], r['fields'], r['draws']))
