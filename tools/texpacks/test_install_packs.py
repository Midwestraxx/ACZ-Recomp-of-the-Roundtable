"""Tests for install_packs.py with tiny made-up archives (no game data).

    python -I tools/texpacks/test_install_packs.py
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import install_packs as ip   # noqa: E402

A = 'a1b2c3d4e5f60718-1122334455667788-00002653.png'   # PCSX2 names
B = '544d335a6f49436-367d0570f6914b9f-00001993.png'    # 15 hex digits
C = '201e77548a217d7c-72fd80ce708287f5-00001dd3.png'
TILE = '0123456789ABCDEF.jpg'


def zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def run(sources, dest, *extra):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = ip.main(list(extra) + ['--dest', dest] + sources)
    return code, out.getvalue()


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def tree(root):
    got = {}
    for r, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(r, f)
            got[os.path.relpath(p, root).replace('\\', '/')] = read(p)
    return got


class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, 'downloads')
        self.dest = os.path.join(self.tmp, 'texture_replacements')
        os.makedirs(self.src)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data):
        p = os.path.join(self.src, name)
        with open(p, 'wb') as f:
            f.write(data)
        return p

    def test_layouts(self):
        # A trilogy pack zipped inside a zip, with other games' folders.
        inner = zip_bytes({
            'v1/changelog.txt': b'x',
            'v1/SLUS-21346/replacements/hud-upgrade/icons/' + B: b'zero',
            'v1/SLUS-21346/replacements/hud-upgrade/icons/desktop.ini': b'x',
            'v1/SLUS-20152/replacements/hud-upgrade/' + A: b'ac04',
        })
        self.write('Trilogy HUD.zip', zip_bytes({'Trilogy HUD/v1.zip': inner}))
        # A pack whose files sit directly in replacements, renamed by a browser.
        self.write('ACZ(SLUS-21346) (1).zip',
                   zip_bytes({'SLUS-21346/replacements/' + A: b'pp'}))
        # Ground tiles and loose PCSX2 files in a folder, plus PC-only files.
        self.write('Custom Textures 2 2.zip', zip_bytes({
            'textures/terrain/m01a/' + TILE: b'tile',
            'textures/menus/Title/entry_000.png': b'menu',
            'For OstrichMods/' + C: b'diagram',
            'For OstrichMods/mpbm_desc.png': b'x',
        }))
        code, out = run([self.src], self.dest)
        self.assertEqual(code, 0, out)
        got = tree(self.dest)
        self.assertEqual(got, {
            'hud-upgrade/icons/' + B: b'zero',
            'ACZ-pack/' + A: b'pp',
            'ground-pack/textures/terrain/m01a/' + TILE: b'tile',
            'hud-upgrade-weapon-diagrams/' + C: b'diagram',
        })
        self.assertIn('other games 1 (left out)', out)
        self.assertFalse([d for d in os.listdir(self.tmp) if d.startswith('.install-')])

    def test_folder_of_unpacked_packs(self):
        # Packs already unpacked side by side, as a downloads folder holds them.
        files = {
            'ACZ-SLUS-21346/SLUS-21346/replacements/' + A: b'pp',
            'Enhancer/mods/custom textures/For OstrichMods/' + C: b'diagram',
            'Custom_Textures_2_2/For OstrichMods/' + C: b'diagram',
            'Custom_Textures_2_2/textures/terrain/m01a/' + TILE: b'tile',
            'MyPack/aircraft/' + B: b'b',
            'MyPack/ui/' + A: b'a',
            'loose/' + A: b'x',
        }
        for name, data in files.items():
            p = os.path.join(self.src, *name.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(data)
        code, out = run([self.src], self.dest)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(tree(self.dest)), sorted([
            'ACZ-pack/' + A,
            'hud-upgrade-weapon-diagrams/' + C,
            'ground-pack/textures/terrain/m01a/' + TILE,
            'MyPack/aircraft/' + B,
            'MyPack/ui/' + A,
            'loose/' + A,
        ]))
        self.assertIn('1 duplicates', out)

    def test_again_and_differs(self):
        self.write('p.zip', zip_bytes({'SLUS-21346/replacements/' + A: b'one'}))
        run([self.src], self.dest)
        code, out = run([self.src], self.dest)
        self.assertIn('0 new, 1 already there', out)
        path = os.path.join(self.dest, 'p', A)
        with open(path, 'wb') as f:
            f.write(b'edited')
        run([self.src], self.dest)
        self.assertEqual(read(path), b'edited')       # kept
        run([self.src], self.dest, '--replace')
        self.assertEqual(read(path), b'one')

    def test_same_file_twice_and_conflict(self):
        self.write('a.zip', zip_bytes({'pack/' + A: b'x'}))
        self.write('b.zip', zip_bytes({'pack/' + A: b'x'}))
        _, out = run([self.src], self.dest)
        self.assertIn('1 duplicates', out)
        self.write('c.zip', zip_bytes({'pack/' + A: b'y'}))
        _, out = run([self.src], os.path.join(self.tmp, 'other'))
        self.assertIn('1 conflicts', out)

    def test_dry_run_writes_nothing(self):
        self.write('p.zip', zip_bytes({'x/' + A: b'1'}))
        code, out = run([self.src], self.dest, '--dry-run')
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.dest))
        self.assertIn('1 new', out)

    def test_nothing_usable(self):
        self.write('mod.zip', zip_bytes({'mods/x.dll': b'x', 'readme.txt': b'x'}))
        code, out = run([self.src], self.dest)
        self.assertEqual(code, 1)
        self.assertIn('not used', out)

    @unittest.skipUnless(ip.find_7z() and ip.find_7z()[0] == '7z', 'needs 7-Zip')
    def test_7z(self):
        stage = os.path.join(self.tmp, 'stage', 'SLUS-21346', 'replacements')
        os.makedirs(stage)
        with open(os.path.join(stage, A), 'wb') as f:
            f.write(b'seven')
        subprocess.run([ip.find_7z()[1], 'a', '-bd', os.path.join(self.src, 'ACZ(SLUS-21346).7z'),
                        'SLUS-21346'], cwd=os.path.join(self.tmp, 'stage'),
                       stdout=subprocess.DEVNULL, check=True)
        run([self.src], self.dest)
        self.assertEqual(tree(self.dest), {'ACZ-pack/' + A: b'seven'})


if __name__ == '__main__':
    unittest.main()
