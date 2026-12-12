"""Synthetic depth test of runtime/shaders/ao.frag, with and without the halo fix.

A CPU port of the sampling loop (keep it in step with the shader).  Distance and
fog fades are left out.  Prints the darkening in percent at strength 0.4, in
pixels of a 3x render, and exits with 1 if a check fails.  No packages needed.

dev.py aohalotest [SCALE]       (internal resolution scale, default 3)
"""
import math
import sys

SCALE = int(sys.argv[1]) if len(sys.argv) > 1 else 3
RADIUS, GAIN, RANGE, BIAS, DARK = 8.0 * SCALE, 65.0, 0.25, 0.004, 0.4


def smooth(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def unbroken(dc, r0, r1, h0, h1):
    q0, q1 = (h0 - dc) / dc, (h1 - dc) / dc
    broken = abs(r0 - 2 * q0) + abs(r1 - 2 * q1)
    q = max(broken - 0.5 * BIAS, 0.0) / max(abs(r0 + r1), 1e-6)
    return 1.0 - smooth(0.4, 0.75, q)


def dark(depth, x, y, fix):
    def at(px, py):
        return depth(math.floor(px), math.floor(py))
    px, py = x + 0.5, y + 0.5
    dc = at(px, py)
    occ = count = 0.0
    for ring in range(3):
        radius = RADIUS / (1 << ring)
        for k in range(8):
            a = (k + 0.33 * ring) * 3.14159265 / 8.0
            v = (math.cos(a) * radius, math.sin(a) * radius)
            if fix:
                o = [2 * math.floor(0.5 * c + 0.5) for c in v]
            else:
                o = [math.floor(c + 0.5) for c in v]
            d0, d1 = at(px + o[0], py + o[1]), at(px - o[0], py - o[1])
            count += 1
            if d0 <= 0 or d1 <= 0:
                continue
            r0, r1 = (d0 - dc) / dc, (d1 - dc) / dc
            keep = 1.0 - smooth(0.5 * RANGE, RANGE, max(abs(r0), abs(r1)))
            xx = max(0.5 * (r0 + r1) - BIAS, 0.0) * GAIN
            if fix and xx > 0 and keep > 0:
                keep *= unbroken(dc, r0, r1,
                                 at(px + 0.5 * o[0], py + 0.5 * o[1]),
                                 at(px - 0.5 * o[0], py - 0.5 * o[1]))
            occ += xx * xx / (xx * xx + 0.5) * keep
    return 100 * DARK * min(max(2 * occ / count, 0.0), 1.0)


D = 2e-4                                    # background depth
XS = (0, 1, 2, 4, 6, 9, 12, 16, 20, 23)     # pixels from the feature
failed = []


def row(name, depth, xs=XS, check=None):
    old = [dark(depth, x, 0, False) for x in xs]
    new = [dark(depth, x, 0, True) for x in xs]
    print('%-34s old %s' % (name, ' '.join('%5.1f' % v for v in old)))
    print('%-34s fix %s' % ('', ' '.join('%5.1f' % v for v in new)))
    if check and not check(old, new):
        failed.append(name)


print('darkening %% at pixel distance %s, scale %d' % (list(XS), SCALE))
row('tilted plane', lambda x, y: D * (1 + .002 * x + .003 * y),
    check=lambda o, n: max(o + n) < .01)

# Creases: both sides straight, nearer away from the line x = 0.  s = relative
# depth change per pixel on each side.
for s in (.001, .002, .004):
    row('crease, V, %.3f per px' % s, lambda x, y, s=s: D * (1 + s * abs(x)),
        check=lambda o, n: n[0] >= .9 * o[0])
row('crease, flat to rising .006', lambda x, y: D * (1 + .006 * max(x, 0)),
    check=lambda o, n: n[0] >= .9 * o[0])
row('V .002 on tilted ground',
    lambda x, y: D * (1 + .002 * abs(x) + .001 * x + .002 * y),
    check=lambda o, n: n[0] >= .8 * o[0])

# Steps: a nearer object covers x < 0; x >= 0 is background beside it.
for j in (.01, .02, .04, .08, .11, .2):
    row('step %.2f, flat background' % j,
        lambda x, y, j=j: D * (1 + j) if x < 0 else D,
        check=lambda o, n: max(n) <= max(1.0, .1 * max(o)))
row('step .04, tilted background',
    lambda x, y: D * ((1.04 if x < 0 else 1) + .001 * x + .002 * y),
    check=lambda o, n: max(n) <= max(1.0, .1 * max(o)))
for w in (3, 6, 12):
    row('beside a %d px card, step .05' % w,
        lambda x, y, w=w: D * 1.05 if -w <= x < 0 else D,
        check=lambda o, n: max(n) <= max(1.0, .1 * max(o)))
# A gap between two nearer objects, both sides stepping: also not a crease.
row('left of a 24 px gap, step .04',
    lambda x, y: D if 0 <= x < 24 else D * 1.04)
# A tree-like round card on flat ground, ring just outside it.
row('round card r=20, step .05 (outward)',
    lambda x, y: D * 1.05 if (x + 20) ** 2 + y ** 2 < 400 else D)
# 24-bit integer depth far away: rounding must not make or hide shading.
q = 1.0 / (1 << 24)
row('tilted plane, 24-bit steps at 5e-5',
    lambda x, y: math.floor(5e-5 * (1 + .002 * x + .003 * y) / q) * q)

# Whole-area totals round a crease, to say how much of its width survives.
for s in (.001, .002, .004):
    t = [sum(dark(lambda x, y: D * (1 + s * abs(x)), i, 0, f)
             for i in range(-int(RADIUS), int(RADIUS) + 1)) for f in (False, True)]
    print('V %.3f: summed darkening across the crease, fix / old = %.2f' % (s, t[1] / t[0]))
print('FAILED: ' + ', '.join(failed) if failed else 'all checks passed')
sys.exit(bool(failed))
