"""Measure colour banding in a smooth patch of a PPM picture (standard library).

  python tools/debug/dev.py bandstat FILE.ppm X Y W H

Pick a patch that should be one slow gradient (clear sky, haze): no edges, HUD
or cloud detail.  Reports, per channel:
  steps      differences between vertical neighbours: share that are 0, 1, 2, 3+
  flat run   mean and longest vertical run of one unchanged value, in pixels
  residual   RMS distance, in 8-bit levels, of 6x6 block means from a cubic
             surface fitted to them.  Block means average dither away, so what
             is left is the staircase (plus any real detail in the patch).
"""
import sys

BLOCK = 6


def load(path):
    data = open(path, "rb").read()
    magic, size, _, pixels = data.split(b"\n", 3)
    assert magic == b"P6", "not a binary PPM"
    w, h = map(int, size.split())
    return w, h, pixels


def solve(m, v):
    n = len(v)
    a = [row[:] + [v[i]] for i, row in enumerate(m)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        a[c], a[p] = a[p], a[c]
        for r in range(n):
            if r != c and a[c][c]:
                f = a[r][c] / a[c][c]
                a[r] = [x - f * y for x, y in zip(a[r], a[c])]
    return [a[i][n] / a[i][i] for i in range(n)]


def residual(points):
    """RMS of z minus the least-squares cubic in x, y (both -1..1)."""
    basis = [[x ** i * y ** j for i in range(4) for j in range(4 - i)]
             for x, y, _ in points]
    n = len(basis[0])
    m = [[sum(b[i] * b[j] for b in basis) for j in range(n)] for i in range(n)]
    v = [sum(b[i] * p[2] for b, p in zip(basis, points)) for i in range(n)]
    k = solve(m, v)
    err = sum((p[2] - sum(c * t for c, t in zip(k, b))) ** 2
              for b, p in zip(basis, points))
    return (err / len(points)) ** 0.5


def measure(path, x0, y0, w, h):
    iw, ih, px = load(path)
    assert x0 + w <= iw and y0 + h <= ih, "patch outside the picture"
    out = []
    for c, name in enumerate("RGB"):
        cols = [[px[((y0 + y) * iw + x0 + x) * 3 + c] for y in range(h)]
                for x in range(w)]
        steps = [0, 0, 0, 0]
        runs = []
        for col in cols:
            run = 1
            for a, b in zip(col, col[1:]):
                steps[min(abs(b - a), 3)] += 1
                if a == b:
                    run += 1
                else:
                    runs.append(run)
                    run = 1
            runs.append(run)
        pts = []
        for by in range(h // BLOCK):
            for bx in range(w // BLOCK):
                s = sum(cols[bx * BLOCK + i][by * BLOCK + j]
                        for i in range(BLOCK) for j in range(BLOCK))
                pts.append((2.0 * bx / (w // BLOCK - 1) - 1,
                            2.0 * by / (h // BLOCK - 1) - 1, s / BLOCK ** 2))
        total = sum(steps)
        out.append("%s  steps 0/1/2/3+ %5.1f %5.1f %4.1f %4.1f %%   flat run "
                   "mean %5.1f longest %3d px   residual %.3f"
                   % (name, *[100.0 * s / total for s in steps],
                      sum(runs) / len(runs), max(runs), residual(pts)))
    return out


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    print("\n".join(measure(sys.argv[1], *map(int, sys.argv[2:6]))))
