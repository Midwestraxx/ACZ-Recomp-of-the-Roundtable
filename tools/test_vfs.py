"""Tests for runtime/src/ps2_vfs.c.

Runs on whatever is there: a synthetic flat archive always; AC5 if AC5_DISC
(or paths.DISC) gives an extracted tree and/or its .iso; AC Zero if ZERO_DISC
gives either.  VFS_TEST_OUT moves the output directory, which can grow to about
100 MB.  AC5_DISC and ZERO_DISC may name the .iso itself.
"""
from pathlib import Path
import os
import shutil
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths
from modkit.pac import Archive, open_disc, pad_sectors

root = Path(paths.ROOT)
out = Path(os.environ.get('VFS_TEST_OUT') or root / 'out' / 'vfs_test')
out.mkdir(parents=True, exist_ok=True)
exe = out / 'vfs_test.exe'
# AC5's DATA.PAC name list is made from the user's own disc and is not in the
# repository: python -m modkit.export_names --disc DIR --names datapack.bin
# -o config/pac_names.txt
names = Path(os.environ.get('PS2_MOD_NAMES') or root / 'config' / 'pac_names.txt')

subprocess.run(['gcc', '-std=gnu2x', '-O2', '-fno-strict-aliasing', '-fwrapv',
                '-Wall', '-Wextra', '-Wno-unused-parameter',
                '-I' + str(root / 'runtime/include'),
                str(root / 'tools/vfs_test.c'),
                str(root / 'runtime/src/ps2_vfs.c'),
                '-o', str(exe)], check=True)

ac5_env = dict(os.environ, PS2_MOD_NAMES=str(names))
# No PS2_MOD_NAMES, and run from the repo, where AC5's config/pac_names.txt may
# be: a flat archive must not pick it up.
flat_env = {k: v for k, v in os.environ.items() if k != 'PS2_MOD_NAMES'}


def run(env, *args, show=True):
    r = subprocess.run([str(exe), *map(str, args)], env=env, cwd=root,
                       capture_output=True, text=True)
    if show:
        sys.stdout.write(r.stdout)
    if r.returncode:
        if not show:
            sys.stdout.write(r.stdout)
        raise SystemExit('vfs_test %s failed (%d)' % (args[0], r.returncode))
    return r.stdout


def pattern(seed, n):
    block = bytes((seed * 31 + i * 7) & 0xFF for i in range(256))
    return (block * (n // 256 + 1))[:n]


def sources(text):
    """The extracted tree and .iso that exist for a disc setting."""
    if not text:
        return []
    p = Path(text)
    if p.suffix.lower() == '.iso':
        cands = [p.with_suffix(''), p]
    else:
        cands = [p, Path(str(p) + '.iso')]
    return [c for c in cands
            if (c.is_file() if c.suffix.lower() == '.iso'
                else (c / 'BIN' / 'DATA.TBL').is_file())]


# ---- the flat form (AC Zero) ----

def flat_plan(disc, work):
    """Choose members to change, and work out what each must become using
    modkit's own layout code."""
    ar = open_disc(str(disc))
    assert ar.flat, '%s is not a flat archive' % disc
    dirs = [ar.header(i) for i in range(ar.count)]
    present = [[k for k, o in enumerate(d) if o] for d in dirs]
    used = set()

    def pick(what, ok, last=False):
        order = range(ar.count - 1, -1, -1) if last else range(ar.count)
        for m in order:
            if m not in used and ok(m) and ar.entries[m][1] < 16 << 20:
                used.add(m)
                return m
        raise SystemExit('flat plan: no member for ' + what)

    claims, expect, checks = [], [], []
    serial = [0]

    def host(data):
        serial[0] += 1
        p = work / ('f%03d.bin' % serial[0])
        p.write_bytes(data)
        return p

    def claim(path, data, owner='mod', priority=0):
        p = host(data)
        claims.append('%d\t%s\t%s\t%s' % (priority, owner, path, p))
        return p

    def scoped(m, k):
        return 'BIN/DATA.PAC/%04d/#%d' % (m, k)

    def change(m, repl, want_same=False):
        orig = ar.member(m)
        files = Archive.split(orig)
        for k, data in repl.items():
            files[k] = data
            p = claim(scoped(m, k), data)
        new = pad_sectors(Archive.build(files))
        if want_same:
            assert new == orig, 'member %d does not rebuild' % m
        expect.append('%d\t%s' % (m, host(new)))
        # A file's size as served runs to the next one, as it does unmodded.
        for k, data in repl.items():
            checks.append('%s\t%s' % (scoped(m, k), p if k == max(repl) else
                                      host(data)))

    def files_of(m):
        return Archive.split(ar.member(m))

    # The same bytes back through the rebuild: the result must be the disc's.
    for what, ok in (
            ('reclaim', lambda m: len(present[m]) >= 3),
            ('reclaim with absent entries',
             lambda m: present[m] and len(present[m]) < len(dirs[m])),
            ('reclaim, one file', lambda m: len(present[m]) == 1)):
        m = pick(what, ok)
        files = files_of(m)
        change(m, {k: files[k] for k in present[m]}, want_same=True)

    m = pick('grow', lambda m: len(present[m]) >= 3)
    k = present[m][1]
    change(m, {k: pattern(1, len(files_of(m)[k]) + 100001)})

    m = pick('shrink', lambda m: len(present[m]) >= 2 and
             dirs[m][present[m][1]] - dirs[m][present[m][0]] > 8192)
    change(m, {present[m][0]: pattern(2, 100)})

    m = pick('add to an absent entry',
             lambda m: present[m] and len(present[m]) < len(dirs[m]))
    absent = next(k for k, o in enumerate(dirs[m]) if not o)
    checks.append('%s\t-' % scoped(m, len(dirs[m])))
    change(m, {absent: pattern(3, 5000)})

    m = pick('add to an empty directory',
             lambda m: dirs[m] and not present[m])
    change(m, {0: pattern(4, 3000)})

    m = pick('the last member', lambda m: len(present[m]) >= 1, last=True)
    change(m, {present[m][-1]: pattern(5, 3)})

    m = pick('conflict', lambda m: len(present[m]) >= 2)
    k = present[m][0]
    claim(scoped(m, k), pattern(6, 640), 'loser', 0)
    files = files_of(m)
    files[k] = pattern(7, 4800)
    claim(scoped(m, k), files[k], 'winner', 5)
    expect.append('%d\t%s' % (m, host(pad_sectors(Archive.build(files)))))

    # More than the machine's memory: refused, the member stays as on the disc.
    m = pick('too big', lambda m: len(present[m]) >= 1)
    claim(scoped(m, present[m][0]), bytes(33 << 20), 'huge')

    claim('BIN/DATA.PAC/9999/#0', pattern(8, 64), 'bad')
    claim('BIN/DATA.PAC/0000/#999', pattern(8, 64), 'bad')
    for path in ('STREAM/BGM.PAC', 'SMV/BRIEF.PAC', 'mymod/data.bin',
                 'mistitle/backlight.gim'):
        # The last is an AC5 archive name; here it can only be a new file.
        p = claim(path, pattern(len(path), 4096 + len(path)))
        checks.append('%s\t%s' % (path, p))
    ar.close()
    for name, lines in (('plan.txt', claims), ('expect.txt', expect),
                        ('files.txt', checks)):
        (work / name).write_text('\n'.join(lines) + '\n', encoding='ascii',
                                 newline='\n')


def flat_tests(disc, label):
    print('---- flat archive: %s ----' % label)
    work = out / 'flat'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    run(flat_env, 'identity', disc)
    run(flat_env, 'crcs', disc, work / 'orig.crc')
    flat_plan(disc, work)
    text = run(flat_env, 'flatmods', disc, work, show=False)
    for line in text.splitlines():
        if line.startswith(('flatmods:', 'FAIL')):
            print(line)
    for need in ("huge's", "bad's", 'adds \'mistitle/backlight.gim\'',
                 'archive mods stay on'):
        if need == "huge's":
            need = 'more than the machine'
        if need not in text:
            raise SystemExit('flatmods: the log never said %r' % need)
    if 'archive names from' in text:
        raise SystemExit('flatmods: a flat archive loaded a name list')
    shutil.rmtree(work)


def make_synthetic(tree):
    def member(sizes, n=None):
        files = [None if s is None else pattern(20 + i, s)
                 for i, s in enumerate(sizes)]
        return pad_sectors(Archive.build(files))

    members = [
        member([100, 5000, 9000, 20000]),
        struct.pack('<I', 0) + b'\xcc' * 2044,
        member([300, None, 700, None]),
        member([9000, 40, 12000]),
        member([2000]),
        member([None, None]),
        member([48, None, 3000]),
        member([10000, 64]),
        member([512, 512]),
        member([30000, 20, 5]),
        member([16000, 16]),
        member([4096, 100, 200]),
        member([77, 88000]),
        member([1000, 2000, 3000]),
    ]
    table = bytearray(struct.pack('<II', len(members), 0))
    at = 0
    for m in members:
        table += struct.pack('<II', at, len(m))
        at += len(m)
    (tree / 'BIN').mkdir(parents=True, exist_ok=True)
    (tree / 'BIN' / 'DATA.TBL').write_bytes(table)
    (tree / 'BIN' / 'DATA.PAC').write_bytes(b''.join(members))


synthetic = out / 'synthetic'
shutil.rmtree(synthetic, ignore_errors=True)
make_synthetic(synthetic)
flat_tests(synthetic, 'synthetic')

table = bytearray((synthetic / 'BIN' / 'DATA.TBL').read_bytes())
struct.pack_into('<I', table, 8 + 8 * 3, 0)     # member 3 overlaps member 0
(synthetic / 'BIN' / 'DATA.TBL').write_bytes(table)
run(flat_env, 'badtbl', synthetic)
shutil.rmtree(synthetic)

zero = sources(os.environ.get('ZERO_DISC'))
for src in zero:
    flat_tests(src, src.name)
if not zero:
    print('AC Zero: skipped (set ZERO_DISC to the .iso or an extracted tree)')


# ---- the AC5 form ----

ac5 = sources(paths.DISC)
if not ac5:
    print('AC5: skipped (no disc at %s; set AC5_DISC)' % paths.DISC)
    print('vfs: all checks passed (AC5 not run)')
    raise SystemExit(0)
if not names.is_file():
    print('AC5: skipped (no name list at %s; make it with python -m '
          'modkit.export_names --disc DIR --names datapack.bin -o %s)'
          % (names, names))
    print('vfs: all checks passed (AC5 not run)')
    raise SystemExit(0)

work = out / 'work'
work.mkdir(parents=True, exist_ok=True)
for src in ac5:
    print('---- AC5: %s ----' % src.name)
    run(ac5_env, 'identity', src)

files = {
    'noise_a.bin': pattern(1, 12400),
    'noise_hi.bin': pattern(2, 9001),
    'noise_lo.bin': pattern(3, 100),
    'wad.bin': pattern(4, 1001),
    'light_c.bin': pattern(5, 4096),
    'light_s.bin': pattern(6, 777),
    'index3.bin': pattern(7, 33),
    'bgm.bin': pattern(8, 4096 + 5),
    'new.bin': pattern(9, 64),
    'dummy16.bin': pattern(10, 16),
}
for name, data in files.items():
    (work / name).write_bytes(data)
run(ac5_env, 'cat', ac5[0], 'BIN/DATA.TBL', work / 'tbl.bin')

light = [line.split()[0] for line in names.read_text().splitlines()
         if line.endswith(' mistitle/backlight.gim')]
for src in ac5:
    run(ac5_env, 'mods', src, work, light[3])

if len(ac5) == 2:
    probe = ['BIN/DATA.TBL', 'BIN/DATA.PAC', 'BIN/US/BGM.PAC', 'SYSTEM.CNF',
             'SLUS_208.51']
    a = run(ac5_env, 'digest', ac5[0], *probe)
    b = run(ac5_env, 'digest', ac5[1], *probe)
    if a != b:
        raise SystemExit('the .iso and the extracted tree read differently')
    print('digest: .iso and tree agree on %d files and %d members'
          % (len(probe), a.count('member ')))
else:
    print('digest: only one AC5 source, image/tree comparison skipped')
print('vfs: all checks passed')
