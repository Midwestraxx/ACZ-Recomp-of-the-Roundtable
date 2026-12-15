"""Tests for install_movies.py with made-up archives (no game or mod data).

    python -I tools/movies/test_install_movies.py
"""
import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import install_movies as im   # noqa: E402

START, GROW, LAST = 0xFFFFFF01, 0x9E3779B1, 0x12345678


def make_arc(files, version=0):
    names = b''.join(n.encode() + b'\0' for n in files)
    entry = 12 if version else 8
    at = 16 + len(names) + len(files) * entry
    table, data = b'', b''
    for body in files.values():
        table += struct.pack('<II', at + len(data), len(body))
        table += struct.pack('<I', len(body)) if version else b''
        data += body
    plain = struct.pack('<IIII', 0x414758E1, len(files), len(names), version) + names + table + data
    plain += b'\0' * (-len(plain) % 4)
    words = struct.unpack('<%dI' % (len(plain) // 4), plain)
    body = struct.pack('<%dI' % len(words), *[w ^ ((START + GROW * i) & 0xFFFFFFFF)
                                              for i, w in enumerate(words)])
    return (struct.pack('<III', 0x454758C3, START ^ LAST ^ 0x5DF38C35, GROW ^ LAST ^ 0x4CE49F4D)
            + body + struct.pack('<II', LAST, 0))


def pack(extra=()):
    """36 cutscenes and 17 briefings, odd sizes, some in several languages."""
    files = {}
    for i in range(35):
        files['work/cut/c%02d.webm' % i] = im.WEBM + b'cut %d' % i + b'x' * i
    for tail in ('', '_eu', '_us'):
        files['work/cut/z%s.webm' % tail] = im.WEBM + b'last' + tail.encode()
    for i in range(17):
        files['work/briefing/b%02d.webm' % i] = im.WEBM + b'brief %d' % i
        if i != 3:
            files['work/briefing/e/b%02d.webm' % i] = im.WEBM + b'english %d' % i
    files.update(extra)
    return files


class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dest = os.path.join(self.tmp, 'movie_replacements')
        self.arc = os.path.join(self.tmp, 'b.arc')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, data):
        with open(self.arc, 'wb') as f:
            f.write(data)

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = im.main(list(args) + ['--dest', self.dest])
        return code, out.getvalue()

    def got(self, number):
        with open(os.path.join(self.dest, 'movie%02d.webm' % number), 'rb') as f:
            return f.read()

    def check_all(self):
        self.assertEqual(len(os.listdir(self.dest)), 53)
        self.assertEqual(self.got(0), im.WEBM + b'cut 0')
        self.assertEqual(self.got(34), im.WEBM + b'cut 34' + b'x' * 34)
        self.assertEqual(self.got(35), im.WEBM + b'last_us')
        self.assertEqual(self.got(36), im.WEBM + b'english 0')
        self.assertEqual(self.got(39), im.WEBM + b'brief 3')       # no English one
        self.assertEqual(self.got(52), im.WEBM + b'english 16')

    def test_arc(self):
        for version in (0, 1):
            self.write(make_arc(pack(), version))
            code, out = self.run_it(self.arc, '--replace')
            self.assertEqual(code, 0, out)
            self.check_all()

    def test_small_steps(self):
        # Files that start and end inside, and cross, the pieces it works in.
        with mock.patch.object(im, 'STEP', 5):
            self.write(make_arc(pack()))
            code, out = self.run_it(self.tmp)
        self.assertEqual(code, 0, out)
        self.check_all()

    def test_download(self):
        with zipfile.ZipFile(os.path.join(self.tmp, 'mod.zip'), 'w') as z:
            z.writestr('folder/b.arc', make_arc(pack()))
        with zipfile.ZipFile(os.path.join(self.tmp, 'another.zip'), 'w') as z:
            z.writestr('readme.txt', 'x')
        code, out = self.run_it(self.tmp)
        self.assertEqual(code, 0, out)
        self.check_all()
        self.assertEqual([n for n in os.listdir(self.tmp) if n.startswith('.install-')], [])

    def test_dry_run_and_keep(self):
        self.write(make_arc(pack()))
        self.assertEqual(self.run_it(self.arc, '--dry-run')[0], 0)
        self.assertFalse(os.path.exists(self.dest))
        os.makedirs(self.dest)
        with open(os.path.join(self.dest, 'movie07.webm'), 'wb') as f:
            f.write(b'mine')
        code, out = self.run_it(self.arc)
        self.assertEqual(code, 0)
        self.assertIn('1 already there', out)
        self.assertEqual(self.got(7), b'mine')

    def test_refused(self):
        good = make_arc(pack())
        for data, why in ((b'PK' + b'\0' * 60, 'not a mod archive'), (b'', 'too small'),
                          (good[:len(good) // 2], ''),
                          (make_arc(pack({'work/data.bin': b'x'})), 'other things than videos'),
                          (make_arc(pack({'work/cut/new.webm': im.WEBM})), '37 cutscenes'),
                          (make_arc(pack({'work/cut/c00.webm': b'text'})), 'not a WebM')):
            self.write(data)
            code, out = self.run_it(self.arc)
            self.assertEqual(code, 1, out)
            self.assertIn(why, out)
            self.assertFalse(os.path.exists(self.dest))


if __name__ == '__main__':
    unittest.main()
