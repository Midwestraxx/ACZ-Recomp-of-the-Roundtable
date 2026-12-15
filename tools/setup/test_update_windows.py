"""Tests for update_windows.ps1 on a made-up project folder: no network, no
game data, and a stand-in for the new version's setup.

    python tools/setup/test_update_windows.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 'runtime/include/ps2_version.h'
SETUP = 'tools/setup/setup_windows.ps1'
# Stands in for the build: "builds" the program, then ends with the given code.
BUILD = r'''param([string]$Iso, [switch]$Yes, [switch]$KeepTools, [switch]$RemoveTools)
$game = Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'build\aczero'
Set-Content (Join-Path $game 'build\zero\aczero.exe') 'new program' -NoNewline
Set-Content (Join-Path $game 'iso_given.txt') $Iso -NoNewline
exit %d
'''


def version(v):
    return '#define PS2_VERSION      "%s"\n' % v


class Update(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='update test ')
        self.root = os.path.join(self.tmp, 'project folder')
        self.iso = os.path.join(self.tmp, 'my disc.iso')
        self.put('../my disc.iso', 'disc')
        self.old = {VERSION: version('1.1'), SETUP: 'old setup', 'Setup-ACZero.bat': 'x',
                    'CMakeLists.txt': 'same', 'runtime/src/a.c': 'old a'}
        for name, text in self.old.items():
            self.put(name, text)
        shutil.copy(os.path.join(HERE, 'update_windows.ps1'), os.path.join(self.root, 'tools', 'setup'))
        self.put('build/aczero/disc_path.txt', self.iso + '\n')
        self.put('build/aczero/build/zero/aczero.exe', 'old program')
        self.put('build/aczero/build/zero/aczero_settings.ini', 'mine')
        self.put('build/aczero/AceCombatZero.exe', 'launcher')
        self.put('build/aczero/saves-aczero/card0', 'save')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, name, text):
        p = os.path.normpath(os.path.join(self.root, name))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', newline='') as f:
            f.write(text)

    def get(self, name):
        with open(os.path.join(self.root, name)) as f:
            return f.read()

    def update(self, files):
        path = os.path.join(self.tmp, 'release.zip')
        with zipfile.ZipFile(path, 'w') as z:
            for name, text in files.items():
                z.writestr(zipfile.ZipInfo('Project-V1.2/' + name, (2020, 1, 1, 0, 0, 0)), text)
        r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                            os.path.join(self.root, 'tools', 'setup', 'update_windows.ps1'),
                            '-Zip', path, '-NoStart', '-Yes'],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout

    def release(self, code=0, **more):
        return dict(self.old, **{VERSION: version('1.2'), SETUP: BUILD % code,
                                 'runtime/src/a.c': 'new a', 'runtime/src/b.c': 'b'})

    def unchanged(self):
        for name, text in self.old.items():
            self.assertEqual(self.get(name), text, name)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'runtime/src/b.c')))
        self.assertEqual(self.get('build/aczero/build/zero/aczero.exe'), 'old program')
        self.assertFalse(os.path.exists(os.path.join(self.root, 'build/update/unfinished.txt')))
        self.own_files()

    def own_files(self):
        self.assertEqual(self.get('build/aczero/build/zero/aczero_settings.ini'), 'mine')
        self.assertEqual(self.get('build/aczero/saves-aczero/card0'), 'save')

    def test_updates(self):
        same = os.path.join(self.root, 'CMakeLists.txt')
        before = os.path.getmtime(same)
        started = os.path.getmtime(self.iso)
        code, out = self.update(self.release())
        self.assertEqual(code, 0, out)
        self.assertEqual(self.get('runtime/src/a.c'), 'new a')
        self.assertEqual(self.get('runtime/src/b.c'), 'b')
        self.assertEqual(self.get(VERSION), version('1.2'))
        self.assertEqual(self.get('build/aczero/build/zero/aczero.exe'), 'new program')
        self.assertEqual(self.get('build/aczero/iso_given.txt'), self.iso)
        self.assertEqual(self.get('build/update/version-1.1/project/runtime/src/a.c'), 'old a')
        self.own_files()
        # The build goes by dates: a changed file is new, the others are not.
        self.assertEqual(os.path.getmtime(same), before)
        self.assertGreaterEqual(os.path.getmtime(os.path.join(self.root, 'runtime/src/a.c')), started)

    def test_failed_build_is_undone(self):
        code, out = self.update(self.release(3))
        self.assertEqual(code, 1, out)
        self.assertIn('Version 1.1 is back', out)
        self.unchanged()

    def test_cut_off_update_is_finished(self):
        self.put('build/update/unfinished.txt', '1.1')
        self.put(SETUP, BUILD % 0)
        code, out = self.update({'readme.txt': 'x'})      # nothing newer to install
        self.assertIn('was cut off', out)
        self.assertEqual(self.get('build/aczero/build/zero/aczero.exe'), 'new program')
        self.assertFalse(os.path.exists(os.path.join(self.root, 'build/update/unfinished.txt')))

    def test_refused(self):
        older = dict(self.release(), **{VERSION: version('1.0')})
        outside = dict(self.release(), **{'../../evil.txt': 'x'})
        into_build = dict(self.release(), **{'build/aczero/saves-aczero/card0': 'x'})
        other = {'readme.txt': 'x'}
        for files in (older, outside, into_build, other):
            code, out = self.update(files)
            self.assertEqual(code, 1, out)
            self.unchanged()
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'evil.txt')))

    def test_git_checkout_is_left_alone(self):
        self.put('.git/HEAD', 'x')
        code, out = self.update(self.release())
        self.assertEqual(code, 1)
        self.assertIn('git pull', out)
        self.unchanged()

    def test_disc_moved(self):
        os.remove(self.iso)
        code, out = self.update(self.release())
        self.assertEqual(code, 1)
        self.assertIn('disc image is not at', out)
        self.unchanged()


if __name__ == '__main__':
    if os.name != 'nt':
        sys.exit('skipped: Windows only')
    unittest.main()
