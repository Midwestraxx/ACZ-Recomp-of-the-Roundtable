from pathlib import Path
import os
import subprocess

root = Path(__file__).resolve().parents[1]
out = root / 'out' / 'settings_test'
out.mkdir(parents=True, exist_ok=True)
exe = out / 'settings_test.exe'
ini = out / 'settings_test.ini'

for extra in ([], ['-DPS2_GAME_ACZERO=1']):
    subprocess.run(['gcc', '-std=gnu2x', '-O1', '-fno-strict-aliasing', '-fwrapv',
                    '-Wall', '-Wextra', '-Wno-unused-parameter',
                    '-I' + str(root / 'runtime/include'),
                    str(root / 'tools/settings_test.c'),
                    str(root / 'runtime/src/ps2_settings.c'),
                    str(root / 'runtime/src/ps2_aspect_rule.c'),
                    str(root / 'runtime/src/ps2_mission.c'),
                    # stands in for the game's two words (synthetic 0x11112222,
                    # 0x33334444): ps2_code_hash() of them
                    '-DPS2_WS_ORIG_HASH=0x90285533D63FE22DULL',
                    *extra, '-lSDL3', '-lm', '-o', str(exe)], check=True)
    if ini.exists():
        ini.unlink()
    subprocess.run([str(exe)], check=True, env=dict(os.environ, PS2_SETTINGS_FILE=str(ini)))
