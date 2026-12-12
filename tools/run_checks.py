#!/usr/bin/env python3
"""Build every target and run every check, then print one summary.

    python tools/run_checks.py [--zero-generated DIR] [--ac5-generated DIR]
                               [--build-root DIR] [-j N] [--no-build]

Each game is built with PS2_DIAG off and on, where its recompiled code exists:
generated-zero/ (AC Zero) and generated/ (AC5), or the directories named.  The
build folders are kept under build/checks/, so later runs are incremental.

Then every tools/check_*.py and tools/test_*.py runs, with those of
tools/texpacks and tools/setup.  A check that needs something this machine does
not have is listed as skipped, and a failure already present upstream as a known
failure; neither counts as a pass.  Exit code 1 means something else failed.
test_vfs.py also reads a disc image when ZERO_DISC or AC5_DISC names one.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time

import paths

# Script, text its output must hold, status, reason.
EXPECTED = (
    ('test_analysis.py', 'SLUS_208.51) not found', 'SKIP', 'needs the AC5 disc'),
    ('test_decode.py', 'SLUS_208.51) not found', 'SKIP', 'needs the AC5 disc'),
    ('test_mix.py', 'SLUS_208.51) not found', 'SKIP', 'needs the AC5 disc'),
    ('test_runtime_regressions.py', "No such file or directory: ", 'SKIP',
     'needs the AC5 generated code'),
    ('test_runtime_regressions.py', "no attribute 'delay_slots'", 'KNOWN',
     'upstream: stale fake object in the script (a MinGW link limit follows)'),
)


def run(cmd):
    p = subprocess.run(cmd, cwd=paths.ROOT, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, errors='replace')
    return p.returncode, p.stdout


def show_tail(output, lines=15):
    for line in output.rstrip().splitlines()[-lines:]:
        print('    | ' + line[:200])


def build(game, diag, generated, args):
    name = 'build %s%s' % (game, ' PS2_DIAG' if diag else '')
    if not os.path.exists(os.path.join(generated, 'ps2_func_table.c')):
        return name, 'SKIP', 'no generated code in %s' % generated
    where = os.path.join(args.build_root, game + ('-diag' if diag else ''))
    configure = ['cmake', '-S', paths.ROOT, '-B', where,
                 '-DPS2_GAME=' + game, '-DPS2_DIAG=' + ('ON' if diag else 'OFF'),
                 '-DPS2_GENERATED_DIR=' + generated.replace('\\', '/')]
    if not os.path.exists(os.path.join(where, 'CMakeCache.txt')):
        configure += ['-G', 'Ninja', '-DCMAKE_C_COMPILER=gcc',
                      '-DCMAKE_CXX_COMPILER=g++']
    for step in (configure, ['cmake', '--build', where, '-j', str(args.jobs)]):
        code, output = run(step)
        if code:
            show_tail(output, 30)
            return name, 'FAIL', 'cmake exit code %d' % code
    return name, 'PASS', ''


def check(path):
    name = os.path.relpath(path, paths.ROOT).replace('\\', '/')
    code, output = run([sys.executable, path])
    if code:
        for script, text, status, why in EXPECTED:
            if os.path.basename(path) == script and text in output:
                return name, status, why
        show_tail(output)
        return name, 'FAIL', 'exit code %d' % code
    left_out = re.findall(r'^(AC5|AC Zero): skipped', output, re.MULTILINE)
    if left_out:
        return name, 'PASS', '%s part skipped (no disc)' % ' and '.join(left_out)
    return name, 'PASS', ''


def scripts():
    found = []
    for folder, prefixes in (('', ('check_', 'test_')), ('texpacks', ('test_',)),
                             ('setup', ('test_',))):
        full = os.path.join(paths.TOOLS, folder)
        found += sorted(os.path.join(full, f) for f in os.listdir(full)
                        if f.startswith(prefixes) and f.endswith('.py'))
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--zero-generated',
                    default=os.path.join(paths.ROOT, 'generated-zero'))
    ap.add_argument('--ac5-generated', default=paths.GENERATED)
    ap.add_argument('--build-root',
                    default=os.path.join(paths.ROOT, 'build', 'checks'))
    ap.add_argument('-j', '--jobs', type=int, default=6)
    ap.add_argument('--no-build', action='store_true')
    args = ap.parse_args()

    msys = r'C:\msys64\ucrt64\bin'      # as scripts/build_zero.ps1
    if os.path.isdir(msys) and not shutil.which('gcc'):
        os.environ['PATH'] = msys + os.pathsep + os.environ['PATH']

    results = []

    def note(result):
        results.append(result)
        print('%-6s %-42s %s' % (result[1], result[0], result[2]), flush=True)

    start = time.time()
    if args.no_build:
        note(('build', 'SKIP', '--no-build'))
    else:
        for game, generated in (('aczero', args.zero_generated),
                                ('ac5', args.ac5_generated)):
            for diag in (False, True):
                note(build(game, diag, os.path.abspath(generated), args))
    for path in scripts():
        note(check(path))

    count = {s: sum(1 for r in results if r[1] == s)
             for s in ('PASS', 'FAIL', 'SKIP', 'KNOWN')}
    print('\n%d passed, %d failed, %d skipped, %d known failures (%d s)'
          % (count['PASS'], count['FAIL'], count['SKIP'], count['KNOWN'],
             time.time() - start))
    return 1 if count['FAIL'] else 0


if __name__ == '__main__':
    sys.exit(main())
