#!/usr/bin/env python3
"""Tests for the setup script's ISO reader and hash check.  They build a tiny
synthetic disc image in a temporary folder, so no game data is needed.

    python tools/setup/test_setup.py
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import setup_aczero as sa   # noqa: E402


def both16(n):
    return struct.pack("<H", n) + struct.pack(">H", n)


def both32(n):
    return struct.pack("<I", n) + struct.pack(">I", n)


def record(name, lba, size, is_dir):
    nm = name.encode("ascii")
    ln = 33 + len(nm)
    ln += ln & 1
    b = bytearray(ln)
    b[0] = ln
    b[2:10] = both32(lba)
    b[10:18] = both32(size)
    b[25] = 2 if is_dir else 0
    b[28:32] = both16(1)
    b[32] = len(nm)
    b[33:33 + len(nm)] = nm
    return bytes(b)


def build_iso(files, subdir_files=None):
    """files: {name: bytes} in the root, plus subdir_files in directory DIR.
    Plain 2048-byte sectors."""
    sectors = {}
    nxt = 20

    def put(data):
        nonlocal nxt
        lba = nxt
        n = max(1, (len(data) + 2047) // 2048)
        for i in range(n):
            sectors[lba + i] = data[i * 2048:(i + 1) * 2048].ljust(2048, b"\0")
        nxt += n
        return lba

    def dirdata(self_lba, parent_lba, entries):
        d = record("\x00", self_lba, 2048, True) + record("\x01", parent_lba, 2048, True)
        for e in entries:
            d += e
        assert len(d) < 2048
        return d

    sub_entries = []
    for name, data in (subdir_files or {}).items():
        sub_entries.append(record(name + ";1", put(data), len(data), False))
    sub_lba = nxt
    nxt += 1
    root_lba = nxt
    nxt += 1
    sectors[sub_lba] = dirdata(sub_lba, root_lba, sub_entries).ljust(2048, b"\0")
    entries = []
    for name, data in files.items():
        entries.append(record(name + ";1", put(data), len(data), False))
    if subdir_files is not None:
        entries.append(record("DIR", sub_lba, 2048, True))
    sectors[root_lba] = dirdata(root_lba, root_lba, entries).ljust(2048, b"\0")

    pvd = bytearray(2048)
    pvd[0] = 1
    pvd[1:6] = b"CD001"
    pvd[6] = 1
    pvd[40:72] = b"TESTDISC".ljust(32)
    pvd[156:190] = record("\x00", root_lba, 2048, True)[:34]
    sectors[16] = bytes(pvd)
    term = bytearray(2048)
    term[0] = 255
    term[1:6] = b"CD001"
    sectors[17] = bytes(term)

    out = bytearray(2048 * nxt)
    for lba, data in sectors.items():
        out[lba * 2048:(lba + 1) * 2048] = data
    return bytes(out)


def write_tmp(data):
    fd, path = tempfile.mkstemp(suffix=".iso")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path


class IsoTests(unittest.TestCase):
    def setUp(self):
        self.paths = []

    def tearDown(self):
        for p in self.paths:
            os.remove(p)

    def iso(self, *a, **k):
        p = write_tmp(build_iso(*a, **k))
        self.paths.append(p)
        return p

    def test_find_and_read_plain(self):
        payload = os.urandom(5000)         # spans three sectors
        p = self.iso({"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLUS_999.99;1\r\n", "SLUS_213.46": payload},
                     subdir_files={"INNER.BIN": b"abc"})
        iso = sa.Iso9660(p)
        try:
            self.assertEqual(iso.volume_id, "TESTDISC")
            self.assertEqual(iso.read_file("SLUS_213.46"), payload)
            self.assertEqual(iso.read_file("slus_213.46"), payload)   # case-insensitive
            self.assertEqual(iso.read_file("DIR/INNER.BIN"), b"abc")
            self.assertIsNone(iso.find("NOPE"))
            self.assertEqual(sa.read_boot_name(iso), "SLUS_999.99")
        finally:
            iso.close()

    def test_raw_sectors(self):
        for off in (16, 24):
            payload = os.urandom(3000)
            p = write_tmp(build_iso_raw(payload, off))
            self.paths.append(p)
            iso = sa.Iso9660(p)
            try:
                self.assertEqual(iso.read_file("SLUS_213.46"), payload)
            finally:
                iso.close()

    def test_not_an_iso(self):
        p = write_tmp(b"\0" * 100000)
        self.paths.append(p)
        with self.assertRaises(sa.IsoError):
            sa.Iso9660(p)

    def test_archive_is_refused(self):
        for head, name in ((b"PK\x03\x04", "ZIP"), (b"7z\xbc\xaf\x27\x1c", "7z"),
                           (b"Rar!\x1a\x07\x00", "RAR")):
            p = write_tmp(head + b"\0" * 100000)
            self.paths.append(p)
            with self.assertRaises(sa.SetupError) as cm:
                sa.load_exe_from_iso(p)
            self.assertIn("%s archive" % name, str(cm.exception))
            self.assertIn("Extract", str(cm.exception))

    def test_wrong_region_message(self):
        p = self.iso({"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLES_999.99;1\r\n", "SLES_999.99": b"x"})
        with self.assertRaises(sa.SetupError) as cm:
            sa.load_exe_from_iso(p)
        self.assertIn("SLES_999.99", str(cm.exception))
        self.assertIn("North American", str(cm.exception))

    def test_hash_mismatch_stops(self):
        p = self.iso({"SLUS_213.46": b"not the real executable"})
        with self.assertRaises(sa.SetupError) as cm:
            sa.load_exe_from_iso(p)
        self.assertIn("not the supported build", str(cm.exception))


def build_iso_raw(payload, off):
    plain = build_iso({"SLUS_213.46": payload})
    n = len(plain) // 2048
    out = bytearray(2352 * n)
    for i in range(n):
        out[i * 2352 + off:i * 2352 + off + 2048] = plain[i * 2048:(i + 1) * 2048]
    return bytes(out)


class HashTests(unittest.TestCase):
    def test_check_exe_size_then_hash(self):
        self.assertIn("size", sa.check_exe(b"short"))
        wrong = b"\0" * sa.EXPECTED_SIZE
        self.assertIn("SHA-256", sa.check_exe(wrong))
        self.assertEqual(sa.sha256_hex(b"abc"), hashlib.sha256(b"abc").hexdigest())

    def test_expected_constants_are_sane(self):
        self.assertEqual(len(sa.EXPECTED_SHA256), 64)
        int(sa.EXPECTED_SHA256, 16)
        # The same value the project's own build script checks.
        with open(os.path.join(sa.REPO, "scripts", "build_zero.ps1"), encoding="utf-8") as f:
            self.assertIn(sa.EXPECTED_SHA256, f.read())


class ChangedSources(unittest.TestCase):
    def test_old_dates_do_not_hide_a_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, out = os.path.join(tmp, "repo"), os.path.join(tmp, "out")
            names = ["CMakeLists.txt", "runtime/a.c", "runtime/b.c"]

            def write(name, text):
                path = os.path.join(repo, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(text)
                os.utime(path, (1e9, 1e9))        # as a zip's files: years old

            def dated():
                return [n for n in names if os.path.getmtime(os.path.join(repo, n)) > 1.5e9]
            for n in names:
                write(n, "one")
            ctx = sa.Ctx(sa.parse(["--out", out]))
            os.makedirs(ctx.gen)
            open(os.path.join(ctx.gen, "ps2_image.bin"), "w").close()
            with mock.patch.object(sa, "REPO", repo), \
                    mock.patch.object(sa, "configure_and_build") as build, \
                    mock.patch.object(sa, "say"):
                sa.stage_build(ctx)               # the first build: dates are left alone
                self.assertEqual(dated(), [])
                os.makedirs(os.path.dirname(ctx.game))
                open(ctx.game, "w").close()
                sa.stage_build(ctx)
                self.assertEqual(dated(), [])
                write("runtime/a.c", "two")
                build.side_effect = sa.SetupError("cut off")
                self.assertRaises(sa.SetupError, sa.stage_build, ctx)
                self.assertEqual(dated(), ["runtime/a.c"])
                os.utime(os.path.join(repo, "runtime/a.c"), (2e9, 2e9))
                self.assertRaises(sa.SetupError, sa.stage_build, ctx)
                # Resuming does not make what was built meanwhile old again.
                self.assertEqual(os.path.getmtime(os.path.join(repo, "runtime/a.c")), 2e9)
                os.remove(ctx.p(".setup", "sources.json"))    # built by version 1.0
                build.side_effect = None
                sa.stage_build(ctx)
                self.assertEqual(dated(), names)


class DryRunTest(unittest.TestCase):
    def test_dry_run_writes_nothing(self):
        iso = write_tmp(build_iso({"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLES_1.00;1\r\n",
                                   "SLES_1.00": b"x"}))
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out")
            r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "setup_aczero.py"),
                                "--dry-run", "--iso", iso, "--out", out, "--stage", "iso"],
                               capture_output=True, text=True)
            os.remove(iso)
            self.assertEqual(r.returncode, 1)          # wrong region: clear stop
            self.assertIn("not the supported disc", r.stdout)
            self.assertFalse(os.path.exists(out))

    def test_dry_run_full_walkthrough_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out")
            subprocess.run([sys.executable, "-B", os.path.join(HERE, "setup_aczero.py"),
                            "--dry-run", "--out", out, "--stage", "summary"],
                           capture_output=True, text=True)
            self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
