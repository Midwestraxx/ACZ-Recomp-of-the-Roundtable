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
from unittest import mock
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

    def buttons_addon(self):
        """A stand-in for the Xbox & Switch Buttons addon: the real pictures are
        not in the repository, so the known hashes are pointed at made-up bytes."""
        import hashlib
        xb = ip.xb
        view, x_icon, sheet = b'view icon', b'x icon', b'1x hud sheet'
        select_n, square_n = sorted(xb.MODERN_SWAP)
        sheet_n = 'd00645d18395b834-c3c4161ae78bdabb-00002214'
        sha = lambda d: hashlib.sha256(d).hexdigest()
        patches = [mock.patch.object(xb, 'ICONS', {sha(view): select_n, sha(x_icon): square_n}),
                   mock.patch.object(xb, 'LEFT_OUT', {sha(sheet): 'the HUD sheet'})]
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)
        # Same names in both styles; the folders are named the other way round
        # on purpose: the bytes decide, not the folder or the name.
        self.write('Xbox_Switch_Buttons.zip', zip_bytes({
            'Xbone/%s.png' % square_n: view, 'Xbone/%s.png' % select_n: x_icon,
            'Xbone/%s.png' % sheet_n: sheet,
            'Switch/%s.png' % select_n: b'switch minus', 'Switch/%s.png' % square_n: b'switch y'}))
        return select_n, square_n, view, x_icon

    def test_xbox_buttons_by_their_bytes(self):
        select_n, square_n, view, x_icon = self.buttons_addon()
        code, out = run([self.src], self.dest)
        self.assertEqual(code, 0)
        self.assertEqual(tree(self.dest), {
            'xbox-buttons/%s.png' % select_n: view, 'xbox-buttons/%s.png' % square_n: x_icon,
            'xbox-buttons/layout-modern/%s.png' % square_n: view,
            'xbox-buttons/layout-modern/%s.png' % select_n: x_icon})
        self.assertIn('another button style 2', out)
        self.assertIn('the HUD sheet 1', out)
        self.assertNotIn('result line', out)        # no ACZ-pack, so no strip

    def test_result_strip_needs_the_right_picture(self):
        self.buttons_addon()
        strip = os.path.join(self.dest, 'ACZ-pack', ip.xb.STRIP + '.png')
        os.makedirs(os.path.dirname(strip))
        with open(strip, 'wb') as f:
            f.write(b'some other picture')
        code, out = run([self.src], self.dest)
        self.assertIn("is the one from PhantomPhanatic's pack", out)
        self.assertFalse(os.path.exists(os.path.join(self.dest, 'xbox-buttons', ip.xb.STRIP + '.png')))

    def test_xbox_buttons_new_version_by_folder(self):
        # A later version of the addon with redrawn pictures: no known hash,
        # so the Xbox folder and the prompt names decide.
        select_n, square_n = sorted(ip.xb.MODERN_SWAP)
        sheet_n = 'd00645d18395b834-c3c4161ae78bdabb-00002214'
        self.write('Xbox Switch Buttons v2.zip', zip_bytes({
            'Xbox Series/%s.png' % select_n: b'new view', 'Xbox Series/%s.png' % square_n: b'new x',
            'Xbox Series/%s.png' % sheet_n: b'sheet',
            'Switch/%s.png' % select_n: b'minus'}))
        code, out = run([self.src], self.dest)
        self.assertIn('not the known version', out)
        self.assertEqual(tree(self.dest), {
            'xbox-buttons/%s.png' % select_n: b'new view', 'xbox-buttons/%s.png' % square_n: b'new x',
            'xbox-buttons/layout-modern/%s.png' % square_n: b'new view',
            'xbox-buttons/layout-modern/%s.png' % select_n: b'new x'})

    def test_result_strip_from_a_renamed_pack(self):
        self.buttons_addon()
        strip = os.path.join(self.dest, 'ACZ-pack-v2', 'sub', ip.xb.STRIP + '.png')
        os.makedirs(os.path.dirname(strip))
        with open(strip, 'wb') as f:
            f.write(b'picture')
        import hashlib
        with mock.patch.object(ip.xb, 'STRIP_SHA256', hashlib.sha256(b'picture').hexdigest()), \
                mock.patch.object(ip.xb, 'strip_missing', lambda: None), \
                mock.patch.object(ip.xb, 'make_result_strips') as make:
            run([self.src], self.dest)
        self.assertEqual(make.call_args[0][0], strip)

    @unittest.skipUnless(ip.find_7z() and ip.find_7z()[0] == '7z', 'needs 7-Zip')
    def test_xbox_buttons_from_7z(self):
        # The addon ships as a .7z in which every file is needed for the hash
        # check; the installer must not then ask 7-Zip for an empty list.
        select_n, square_n, view, x_icon = self.buttons_addon()
        os.remove(os.path.join(self.src, 'Xbox_Switch_Buttons.zip'))
        stage = os.path.join(self.tmp, 'stage', 'Xbox & Switch Buttons')
        for sub, name, data in (('Xbone', select_n, view), ('Xbone', square_n, x_icon),
                                ('Switch', select_n, b'switch minus')):
            os.makedirs(os.path.join(stage, sub), exist_ok=True)
            with open(os.path.join(stage, sub, name + '.png'), 'wb') as f:
                f.write(data)
        subprocess.run([ip.find_7z()[1], 'a', '-bd', os.path.join(self.src, 'Xbox_Switch_Buttons.7z'),
                        'Xbox & Switch Buttons'], cwd=os.path.join(self.tmp, 'stage'),
                       stdout=subprocess.DEVNULL, check=True)
        code, out = run([self.src], self.dest)
        self.assertEqual(code, 0, out)
        self.assertEqual(read(os.path.join(self.dest, 'xbox-buttons', select_n + '.png')), view)
        self.assertEqual(read(os.path.join(self.dest, 'xbox-buttons', 'layout-modern',
                                           square_n + '.png')), view)

    @unittest.skipIf(ip.xb.strip_missing(), 'needs Pillow and the Windows fonts')
    def test_missing_letter_drawn_from_the_pack(self):
        from PIL import Image
        import hashlib
        src = os.path.join(self.dest, 'ACZ-pack', 'src-letter.png')
        os.makedirs(os.path.dirname(src))
        im = Image.new('RGBA', (128, 128), (0, 0, 0, 0))
        im.paste(Image.new('RGBA', (48, 72), (240, 240, 240, 128)), (1, 24))
        im.save(src)
        extras = {'out-letter': ('src-letter', hashlib.sha256(read(src)).hexdigest(),
                                 {'canvas': (128, 128), 'size': (38, 58), 'at': (0, 20)},
                                 'a letter')}
        with mock.patch.object(ip.pack_extras, 'EXTRAS', extras):
            code, out = run([self.src], self.dest)
            again = run([self.src], self.dest)[1]
        self.assertIn('a letter: drawn', out)
        self.assertIn('a letter: already there', again)
        got = Image.open(os.path.join(self.dest, 'ACZ-pack-extras', 'out-letter.png'))
        self.assertEqual(got.getchannel('A').getbbox(), (0, 20, 38, 78))
        # A different source picture is not used.
        with open(src, 'wb') as f:
            f.write(b'changed')
        os.remove(os.path.join(self.dest, 'ACZ-pack-extras', 'out-letter.png'))
        with mock.patch.object(ip.pack_extras, 'EXTRAS', extras):
            out = run([self.src], self.dest)[1]
        self.assertNotIn('a letter', out)

    @unittest.skipIf(ip.xb.strip_missing(), 'needs Pillow and the Windows fonts')
    def test_result_strip_drawn(self):
        from PIL import Image
        import hashlib
        self.buttons_addon()
        strip = os.path.join(self.dest, 'ACZ-pack', ip.xb.STRIP + '.png')
        os.makedirs(os.path.dirname(strip))
        Image.new('RGBA', (2048, 256), (200, 180, 90, 128)).save(strip)
        with mock.patch.object(ip.xb, 'STRIP_SHA256', hashlib.sha256(read(strip)).hexdigest()):
            code, out = run([self.src], self.dest)
            again = run([self.src], self.dest)[1]
        self.assertIn('drawn from ACZ-pack', out)
        self.assertIn('already there', again)
        for sub in ('', 'layout-modern/'):
            im = Image.open(os.path.join(self.dest, 'xbox-buttons', sub + ip.xb.STRIP + '.png'))
            self.assertEqual(im.size, (2048, 256))
        classic = read(os.path.join(self.dest, 'xbox-buttons', ip.xb.STRIP + '.png'))
        modern = read(os.path.join(self.dest, 'xbox-buttons', 'layout-modern', ip.xb.STRIP + '.png'))
        self.assertNotEqual(classic, modern)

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
