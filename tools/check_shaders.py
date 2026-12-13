#!/usr/bin/env python3
"""Check that runtime/shaders/spv holds exactly the compiled runtime/shaders.

    python tools/check_shaders.py            compare (exit 1 on a difference)
    python tools/check_shaders.py --update   rewrite runtime/shaders/spv

The build uses runtime/shaders/spv when no glslc is installed, so players need
no shader compiler.  glslc (Vulkan SDK or MSYS2's shaderc) gives the same bytes
on every machine, so the copies can be checked exactly.  Run --update after
changing a shader and commit the result.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

import paths

SRC = os.path.join(paths.ROOT, 'runtime', 'shaders')
SPV = os.path.join(SRC, 'spv')
CMAKE = os.path.join(paths.ROOT, 'CMakeLists.txt')


def shader_list():
    text = open(CMAKE, encoding='utf-8').read()
    m = re.search(r'foreach\(SH ([^)]*)\)', text)
    return m.group(1).split()


def find_glslc():
    hints = [os.path.join(os.environ.get('VULKAN_SDK', ''), 'Bin'),
             os.path.join(os.environ.get('MSYS2_ROOT', r'C:\msys64'), 'ucrt64', 'bin')]
    return shutil.which('glslc') or next(
        (os.path.join(h, 'glslc.exe') for h in hints
         if os.path.isfile(os.path.join(h, 'glslc.exe'))), None)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--update', action='store_true')
    args = ap.parse_args()
    names = shader_list()
    glslc = find_glslc()
    if not glslc:
        print('glslc not found (Vulkan SDK or MSYS2 shaderc); cannot compare')
        return 1
    print('glslc: %s' % glslc)
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for sh in names:
            out = os.path.join(tmp, sh + '.spv')
            subprocess.run([glslc, '-O', os.path.join(SRC, sh), '-o', out], check=True)
            new = open(out, 'rb').read()
            dst = os.path.join(SPV, sh + '.spv')
            old = open(dst, 'rb').read() if os.path.isfile(dst) else None
            if new != old:
                bad.append(sh)
                if args.update:
                    os.makedirs(SPV, exist_ok=True)
                    shutil.copyfile(out, dst)
    extra = sorted(set(os.listdir(SPV)) - {s + '.spv' for s in names}) if os.path.isdir(SPV) else []
    for f in extra:
        if args.update:
            os.remove(os.path.join(SPV, f))
    if args.update:
        print('updated %d, removed %d, of %d shaders' % (len(bad), len(extra), len(names)))
        return 0
    for sh in bad:
        print('DIFFERS  %s  (run: python tools/check_shaders.py --update)' % sh)
    for f in extra:
        print('EXTRA    spv/%s has no shader in CMakeLists.txt' % f)
    if bad or extra:
        return 1
    print('ok: %d shaders match runtime/shaders/spv' % len(names))
    return 0


if __name__ == '__main__':
    sys.exit(main())
