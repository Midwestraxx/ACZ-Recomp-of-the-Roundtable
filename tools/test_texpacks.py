"""Builds and runs tools/texpack_test.c: texture pack registry, priority.txt,
pack.toml, per-file alpha and the seen-texture index on made-up packs; then
tools/texstore_test.c: the decoded-texture store with those replacements."""
from pathlib import Path
import os
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]


def vulkan_include():
    sdk = os.environ.get('VULKAN_SDK')
    if sdk:
        return Path(sdk) / 'Include'
    return Path(shutil.which('gcc')).parent.parent / 'include'


out = root / 'out' / 'texpack_test'
out.mkdir(parents=True, exist_ok=True)
packs = out / 'packs'
if packs.exists():
    shutil.rmtree(packs)
exe = out / 'texpack_test.exe'
src = root / 'runtime' / 'src'
subprocess.run(['gcc', '-std=gnu2x', '-O1', '-fno-strict-aliasing', '-fwrapv',
                '-Wall', '-Wextra', '-Wno-unused-parameter', '-DPS2_GAME_ACZERO=1',
                '-I' + str(root / 'runtime/include'), '-I' + str(root / 'third_party/xxhash'),
                str(root / 'tools/texpack_test.c'), str(src / 'ps2_texrep.c'),
                str(src / 'ps2_texhd.c'), str(src / 'ps2_texseen.c'),
                str(src / 'ps2_settings.c'), '-lSDL3', '-lm', '-o', str(exe)], check=True)
subprocess.run([str(exe), packs.as_posix()], check=True)

# The decoded-texture store itself: ps2_vk_texstore.c, linked as it is.
store_exe = out / 'texstore_test.exe'
store_packs = out / 'store_packs'
if store_packs.exists():
    shutil.rmtree(store_packs)
subprocess.run(['gcc', '-std=gnu2x', '-O1', '-fno-strict-aliasing', '-fwrapv',
                '-DPS2_GAME_ACZERO=1',
                '-I' + str(root / 'runtime/include'), '-I' + str(root / 'third_party/xxhash'),
                '-I' + str(vulkan_include()), '-I' + str(src),
                str(root / 'tools/texstore_test.c'), str(src / 'ps2_vk_texstore.c'),
                str(src / 'ps2_texrep.c'),
                str(src / 'ps2_texhd.c'), str(src / 'ps2_texseen.c'),
                str(src / 'ps2_settings.c'), '-lSDL3', '-lm', '-o', str(store_exe)], check=True)
subprocess.run([str(store_exe), store_packs.as_posix()], check=True)
