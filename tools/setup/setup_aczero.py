#!/usr/bin/env python3
"""One-stop setup for the Ace Combat Zero static recompilation (Windows).

Takes your own disc image and produces a working build under --out.  Nothing
from the game is ever stored in the repository: the executable is extracted
into --out, the recompiler writes its C output there, and the build lives
there too.  Python 3 standard library only.

    python tools/setup/setup_aczero.py --iso "C:\\path\\to\\game.iso"
    python tools/setup/setup_aczero.py --dry-run --iso "C:\\path\\to\\game.iso"
    python tools/setup/setup_aczero.py --stage vu1-capture      (second pass)
    python tools/setup/setup_aczero.py --stage vu1-build

See docs/SETUP.md.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

EXE_NAME = "SLUS_213.46"
# Size and SHA-256 of the US executable the project's config was made from.
EXPECTED_SIZE = 3293064
EXPECTED_SHA256 = "34ee58ca92a6e8913aa84b6dc5af3534b878a44ca4e33173e962c6090ea243c1"
BASE_DLLS = ["SDL3.dll", "libwinpthread-1.dll", "libiconv-2.dll"]

STAGES = ["tools", "iso", "recomp", "build", "package", "vu1-build", "summary"]
EXTRA_STAGES = ["vu1-capture", "vu1-verify"]   # interactive, only on request
ALL_STAGES = STAGES + EXTRA_STAGES

PACMAN_LINE = ("pacman -S --needed mingw-w64-ucrt-x86_64-gcc "
               "mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja "
               "mingw-w64-ucrt-x86_64-pkgconf mingw-w64-ucrt-x86_64-sdl3 "
               "mingw-w64-ucrt-x86_64-zlib mingw-w64-ucrt-x86_64-vulkan-headers "
               "mingw-w64-ucrt-x86_64-vulkan-loader")


class SetupError(Exception):
    pass


def say(msg=""):
    print(msg, flush=True)


# --------------------------------------------------------------------------
# ISO 9660 (read only)
# --------------------------------------------------------------------------
class IsoError(SetupError):
    pass


class Iso9660:
    """Minimal read-only ISO 9660 reader.  Handles plain 2048-byte sector
    images and raw 2352-byte (MODE1 or MODE2 form 1) images."""

    LAYOUTS = ((2048, 0), (2352, 16), (2352, 24))   # (sector size, data offset)

    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        self.sector = self.off = None
        for size, off in self.LAYOUTS:
            sec = self._raw(16, size, off)
            if sec[:6] == b"\x01CD001":
                self.sector, self.off = size, off
                break
        if self.sector is None:
            self.f.close()
            raise IsoError("%s is not an ISO 9660 disc image (no CD001 "
                           "descriptor at sector 16)" % path)
        # Walk the volume descriptors for the primary one.
        n = 16
        while True:
            sec = self.read_sector(n)
            if sec[1:6] != b"CD001":
                raise IsoError("damaged volume descriptor table")
            if sec[0] == 1:
                break
            if sec[0] == 255:
                raise IsoError("no primary volume descriptor")
            n += 1
        self.volume_id = sec[40:72].decode("ascii", "replace").strip()
        self.root = self._record(sec[156:190])

    def close(self):
        self.f.close()

    def _raw(self, lba, size, off):
        self.f.seek(lba * size + off)
        return self.f.read(2048)

    def read_sector(self, lba):
        return self._raw(lba, self.sector, self.off)

    def read_extent(self, lba, length):
        out = bytearray()
        while len(out) < length:
            sec = self.read_sector(lba)
            if len(sec) < 2048:
                raise IsoError("image is truncated")
            out += sec
            lba += 1
        return bytes(out[:length])

    @staticmethod
    def _record(b):
        # (lba, size, is_dir, name)
        ln = b[0]
        if ln == 0:
            return None
        lba = struct.unpack_from("<I", b, 2)[0]
        size = struct.unpack_from("<I", b, 10)[0]
        flags = b[25]
        nlen = b[32]
        name = b[33:33 + nlen]
        if name == b"\x00":
            name = "."
        elif name == b"\x01":
            name = ".."
        else:
            name = name.decode("ascii", "replace")
            name = name.split(";")[0]
            if name.endswith(".") and len(name) > 1:
                name = name[:-1]
        return (lba, size, bool(flags & 2), name, ln)

    def listdir(self, rec):
        lba, size = rec[0], rec[1]
        data = self.read_extent(lba, size)
        pos, out = 0, []
        while pos < len(data):
            ln = data[pos]
            if ln == 0:                           # padding to the next sector
                pos = (pos // 2048 + 1) * 2048
                continue
            r = self._record(data[pos:pos + ln])
            pos += ln
            if r and r[3] not in (".", ".."):
                out.append(r)
        return out

    def find(self, path):
        """Look up a '/'-separated path, case-insensitively."""
        rec = self.root
        for part in [p for p in path.replace("\\", "/").split("/") if p]:
            if not rec[2]:
                return None
            for r in self.listdir(rec):
                if r[3].upper() == part.upper():
                    rec = r
                    break
            else:
                return None
        return rec

    def read_file(self, path):
        rec = self.find(path)
        if rec is None or rec[2]:
            raise IsoError("%s not found on the disc" % path)
        return self.read_extent(rec[0], rec[1])


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def check_exe(data):
    """Return None if `data` is the supported executable, else a message."""
    if len(data) != EXPECTED_SIZE:
        return ("size is %d bytes, expected %d" % (len(data), EXPECTED_SIZE))
    h = sha256_hex(data)
    if h != EXPECTED_SHA256:
        return "SHA-256 is %s, expected %s" % (h, EXPECTED_SHA256)
    return None


def read_boot_name(iso):
    """Name of the boot executable from SYSTEM.CNF, for the error message."""
    try:
        txt = iso.read_file("SYSTEM.CNF").decode("ascii", "replace")
    except SetupError:
        return None
    m = re.search(r"BOOT2\s*=\s*cdrom0:\\?([^;\r\n]+)", txt, re.I)
    return m.group(1).strip() if m else None


# Compressed archives a disc image often comes in.  The game reads the disc
# each time it starts, so the image has to be extracted, not read from these.
ARCHIVES = ((b"PK\x03\x04", "ZIP"), (b"7z\xbc\xaf\x27\x1c", "7z"),
            (b"Rar!\x1a\x07", "RAR"))


def archive_kind(path):
    """Name of the archive format `path` is in, or None."""
    with open(path, "rb") as f:
        head = f.read(8)
    for magic, name in ARCHIVES:
        if head.startswith(magic):
            return name
    return None


def load_exe_from_iso(iso_path):
    """Return the verified bytes of SLUS_213.46 from the disc image."""
    kind = archive_kind(iso_path)
    if kind:
        raise SetupError(
            "%s is a %s archive, not a disc image. Extract the .iso from it "
            "first (Windows can extract a ZIP with right-click > Extract All; "
            "7z and RAR need 7-Zip), then give the path of the .iso. Keep "
            "the .iso where it is afterwards: the game reads it each time it "
            "starts." % (iso_path, kind))
    iso = Iso9660(iso_path)
    try:
        if iso.find(EXE_NAME) is None:
            boot = read_boot_name(iso)
            raise SetupError(
                "%s is not the supported disc: there is no %s in its root "
                "(volume '%s', boot file %s). Only the North American "
                "release of Ace Combat Zero: The Belkan War is supported."
                % (iso_path, EXE_NAME, iso.volume_id, boot or "unknown"))
        data = iso.read_file(EXE_NAME)
    finally:
        iso.close()
    why = check_exe(data)
    if why:
        raise SetupError(
            "%s on this disc is not the supported build: %s. Another release "
            "or a modified disc image cannot be used, because the recompiler "
            "configuration is specific to this exact executable." % (EXE_NAME, why))
    return data


# --------------------------------------------------------------------------
# Context, state markers, processes
# --------------------------------------------------------------------------
class Ctx:
    def __init__(self, args):
        self.args = args
        self.dry = args.dry_run
        self.out = os.path.abspath(args.out)
        self.jobs = args.jobs
        self.msys = os.path.abspath(
            args.msys2 or os.environ.get("MSYS2_ROOT") or "C:\\msys64")
        self.mbin = os.path.join(self.msys, "ucrt64", "bin")
        self.tools = {}

    def p(self, *parts):
        return os.path.join(self.out, *parts)

    @property
    def exe_path(self):
        return self.p("exe", EXE_NAME)

    @property
    def gen(self):
        return self.p("generated-zero")

    @property
    def bdir(self):
        return self.p("build", "zero")

    @property
    def game(self):
        return os.path.join(self.bdir, "aczero.exe")

    @property
    def inc(self):
        return os.path.join(self.gen, "ps2_vu1_progs.inc")

    def env(self):
        e = dict(os.environ)
        extra = [self.mbin]
        vk = os.environ.get("VULKAN_SDK")
        if vk:
            extra.append(os.path.join(vk, "Bin"))
        e["PATH"] = os.pathsep.join(extra + [e.get("PATH", "")])
        e["PYTHONPATH"] = os.path.join(REPO, "tools")
        e["PYTHONDONTWRITEBYTECODE"] = "1"
        return e

    # stage markers: <out>/.setup/<stage>.json
    def marker(self, stage):
        return self.p(".setup", stage + ".json")

    def done(self, stage, fp=""):
        try:
            with open(self.marker(stage)) as f:
                return json.load(f).get("fingerprint") == fp
        except (OSError, ValueError):
            return False

    def mark(self, stage, fp=""):
        os.makedirs(self.p(".setup"), exist_ok=True)
        with open(self.marker(stage), "w") as f:
            json.dump({"fingerprint": fp, "finished":
                       datetime.datetime.now().isoformat(timespec="seconds")}, f)


def is_inside(path, root):
    path, root = os.path.abspath(path), os.path.abspath(root)
    return os.path.commonpath([path, root]) == root


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hash(paths):
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.encode())
        if os.path.isfile(p):
            h.update(file_hash(p).encode())
    return h.hexdigest()


def run(ctx, cmd, log, cwd=None, env=None, quiet_progress=True):
    """Run a command, teeing output to a log file under --out.  Returns the
    exit code.  Ninja progress lines are thinned out on the console."""
    say("  $ " + " ".join('"%s"' % c if " " in c else c for c in cmd))
    if ctx.dry:
        return 0
    os.makedirs(os.path.dirname(log), exist_ok=True)
    n = 0
    with open(log, "w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.Popen(cmd, cwd=cwd, env=env or ctx.env(),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:
            lf.write(line)
            s = line.rstrip()
            if quiet_progress and re.match(r"\[\d+/\d+\]", s):
                n += 1
                if n % 25:
                    continue
            say("    " + s)
        p.wait()
    if p.returncode:
        say("  (full output: %s)" % log)
    return p.returncode


# --------------------------------------------------------------------------
# Stage: tools
# --------------------------------------------------------------------------
def probe(cmd, env):
    try:
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def stage_tools(ctx):
    say("Checking build tools (nothing is downloaded or installed).")
    env = ctx.env()
    problems = []
    found = {}

    def which(name):
        return shutil.which(name, path=env["PATH"])

    if sys.version_info < (3, 8):
        problems.append(("python 3.8+", "Install Python 3 from https://www.python.org/downloads/"))
    found["python"] = sys.executable

    msys_hint = ("Install MSYS2 (https://www.msys2.org/), open the 'MSYS2 UCRT64' "
                 "shell, and run:\n      " + PACMAN_LINE +
                 "\n    If MSYS2 is not in C:\\msys64, pass --msys2 DIR or set MSYS2_ROOT.")
    gcc = which("gcc")
    if not gcc:
        problems.append(("gcc (>= 15, UCRT64)", msys_hint))
    else:
        rc, ver = probe([gcc, "-dumpfullversion"], env)
        m = re.match(r"(\d+)\.", ver) if rc == 0 else None
        if not m:
            problems.append(("gcc", "could not run %s -dumpfullversion" % gcc))
        elif int(m.group(1)) < 15:
            problems.append(("gcc >= 15 (found %s)" % ver,
                             "The generated code needs the musttail attribute. "
                             "Update MSYS2 UCRT64:  pacman -Syu  then  "
                             "pacman -S mingw-w64-ucrt-x86_64-gcc"))
        else:
            found["gcc"] = "%s (%s)" % (gcc, ver)
            found["_gcc"] = gcc
            cxx = which("c++") or which("g++")
            if not cxx:
                problems.append(("c++ (g++)", msys_hint))
            else:
                found["_cxx"] = cxx
    for tool, pkg in (("cmake", "cmake"), ("ninja", "ninja"),
                      ("pkg-config", "pkgconf")):
        exe = which(tool)
        if not exe:
            problems.append((tool, msys_hint if tool != "pkg-config" else
                             "pacman -S mingw-w64-ucrt-x86_64-pkgconf (MSYS2 UCRT64 shell)"))
        else:
            found[tool] = exe
    if "pkg-config" in found:
        rc, _ = probe([found["pkg-config"], "--exists", "sdl3"], env)
        if rc:
            problems.append(("SDL3 development files (pkg-config sdl3)",
                             "pacman -S mingw-w64-ucrt-x86_64-sdl3 (MSYS2 UCRT64 shell)"))
    if not os.path.isfile(os.path.join(ctx.msys, "ucrt64", "lib", "libz.a")):
        problems.append(("zlib static library (libz.a)",
                         "pacman -S mingw-w64-ucrt-x86_64-zlib (MSYS2 UCRT64 shell)"))
    # Shaders: glslc is optional; without it the build uses the compiled
    # copies in runtime/shaders/spv (the same bytes glslc gives).
    glslc = which("glslc")
    found["glslc"] = glslc or "not installed: using runtime/shaders/spv"
    # Vulkan headers and import library: MSYS2's packages or the Vulkan SDK.
    vk = os.environ.get("VULKAN_SDK")
    ucrt = os.path.join(ctx.msys, "ucrt64")
    if os.path.isfile(os.path.join(ucrt, "include", "vulkan", "vulkan.h")) and \
            os.path.isfile(os.path.join(ucrt, "lib", "libvulkan-1.dll.a")):
        found["vulkan"] = "MSYS2 vulkan-headers and vulkan-loader"
    elif vk and os.path.isfile(os.path.join(vk, "Include", "vulkan", "vulkan.h")):
        found["vulkan"] = "Vulkan SDK " + vk
    else:
        problems.append(("Vulkan headers",
                         "pacman -S --needed mingw-w64-ucrt-x86_64-vulkan-headers "
                         "mingw-w64-ucrt-x86_64-vulkan-loader (MSYS2 UCRT64 shell)"))
    for mod in ("ps2recomp", "vurecomp"):
        if not os.path.isdir(os.path.join(REPO, "tools", mod)):
            problems.append(("tools/" + mod, "This script must run from a full checkout."))

    for k, v in found.items():
        if not k.startswith("_"):
            say("  ok       %-11s %s" % (k, v))
    if problems:
        say("")
        say("Missing or unusable:")
        for what, how in problems:
            say("  MISSING  %s\n    %s" % (what, how))
        if not ctx.dry:
            raise SetupError("install the items above, then run this script again "
                             "(it resumes where it stopped).")
        say("  (dry run: continuing)")
    ctx.tools = found


# --------------------------------------------------------------------------
# Stage: iso
# --------------------------------------------------------------------------
def stage_iso(ctx):
    iso = ctx.args.iso or os.environ.get("ACZERO_ISO")
    if not iso:
        raise SetupError("no disc image given. Use --iso PATH (or set ACZERO_ISO).")
    iso = os.path.abspath(iso)
    if not os.path.isfile(iso):
        raise SetupError("disc image not found: %s" % iso)
    st = os.stat(iso)
    fp = "%s|%d|%d" % (iso, st.st_size, st.st_mtime_ns)
    ctx.iso = iso
    if (not ctx.dry and ctx.done("iso", fp) and os.path.isfile(ctx.exe_path)
            and file_hash(ctx.exe_path) == EXPECTED_SHA256):
        say("Disc image already read; %s verified. (skipping)" % EXE_NAME)
        return
    say("Reading %s (read only)." % iso)
    data = load_exe_from_iso(iso)
    say("  %s: %d bytes, SHA-256 matches the supported US release." % (EXE_NAME, len(data)))
    if ctx.dry:
        say("  would write %s" % ctx.exe_path)
        return
    os.makedirs(os.path.dirname(ctx.exe_path), exist_ok=True)
    with open(ctx.exe_path, "wb") as f:
        f.write(data)
    with open(ctx.p("disc_path.txt"), "w", encoding="utf-8") as f:   # read by the launcher
        f.write(iso + "\n")
    ctx.mark("iso", fp)


# --------------------------------------------------------------------------
# Stage: recomp
# --------------------------------------------------------------------------
def recomp_inputs():
    cfg = os.path.join(REPO, "config", "zero")
    files = [os.path.join(cfg, n) for n in os.listdir(cfg) if n.endswith(".json")]
    rec = os.path.join(REPO, "tools", "ps2recomp")
    files += [os.path.join(rec, n) for n in os.listdir(rec) if n.endswith(".py")]
    return files


def stage_recomp(ctx):
    cfg = lambda n: os.path.join(REPO, "config", "zero", n)
    cmd = [sys.executable, "-B", "-m", "ps2recomp", ctx.exe_path, "-o", ctx.gen,
           "--ida-db", cfg("ida_db.json"), "--ida-seeds", cfg("ida_seeds.json"),
           "--symbols", cfg("sdk_symbols.json"), "--symbols", cfg("manual_symbols.json"),
           "--overrides", cfg("overrides.json"), "--hooks", cfg("hooks.json"),
           "--report", ctx.p("logs", "recomp_report.json")]
    fp = tree_hash(recomp_inputs()) + EXPECTED_SHA256
    if (not ctx.dry and ctx.done("recomp", fp)
            and os.path.isfile(os.path.join(ctx.gen, "ps2_image.bin"))):
        say("Recompiler output is current. (skipping)")
        return
    say("Recompiling the game's code to C (a few minutes, one core).")
    if not ctx.dry and not os.path.isfile(ctx.exe_path):
        raise SetupError("%s has not been extracted yet; run the iso stage." % EXE_NAME)
    # Only files inside our own output folder are ever removed.
    if not ctx.dry and os.path.isdir(ctx.gen):
        for n in os.listdir(ctx.gen):               # stale split files from an older run
            if re.match(r"ps2_code_.*\.c$", n):
                os.remove(os.path.join(ctx.gen, n))
    if run(ctx, cmd, ctx.p("logs", "recomp.log"), cwd=REPO):
        raise SetupError("the recompiler failed (see %s)" % ctx.p("logs", "recomp.log"))
    if not ctx.dry:
        if not os.path.isfile(os.path.join(ctx.gen, "ps2_image.bin")):
            raise SetupError("the recompiler finished but wrote no ps2_image.bin")
        ctx.mark("recomp", fp)


# --------------------------------------------------------------------------
# Stage: build
# --------------------------------------------------------------------------
def configure_and_build(ctx):
    t = ctx.tools
    gcc = t.get("_gcc", os.path.join(ctx.mbin, "gcc.exe"))
    cxx = t.get("_cxx", os.path.join(ctx.mbin, "c++.exe"))
    cmd = [t.get("cmake", "cmake"), "-S", REPO, "-B", ctx.bdir, "-G", "Ninja",
           "-DCMAKE_BUILD_TYPE=Release", "-DPS2_GAME=aczero",
           "-DPS2_GENERATED_DIR=" + ctx.gen.replace("\\", "/"),
           "-DCMAKE_C_COMPILER=" + gcc.replace("\\", "/"),
           "-DCMAKE_CXX_COMPILER=" + cxx.replace("\\", "/")]
    if "ninja" in t:
        cmd.append("-DCMAKE_MAKE_PROGRAM=" + t["ninja"].replace("\\", "/"))
    if run(ctx, cmd, ctx.p("logs", "configure.log")):
        raise SetupError("CMake configure failed (see %s)" % ctx.p("logs", "configure.log"))
    say("Building with %d job(s). This is the long step: the generated C is about "
        "60 MB of source. Close other heavy programs; it is safe to stop (Ctrl+C) "
        "and run the script again, ninja resumes." % ctx.jobs)
    cmd = [t.get("cmake", "cmake"), "--build", ctx.bdir, "--target", "aczero",
           "--", "-j%d" % ctx.jobs]
    if run(ctx, cmd, ctx.p("logs", "build.log")):
        raise SetupError("the build failed (see %s). If it ran out of memory, "
                         "retry with --jobs 1." % ctx.p("logs", "build.log"))
    if not ctx.dry and not os.path.isfile(ctx.game):
        raise SetupError("build finished but %s is missing" % ctx.game)


def source_hashes():
    """{path inside the repository: hash} of everything the build compiles."""
    files = [os.path.join(REPO, "CMakeLists.txt")]
    for top in ("runtime", "third_party", os.path.join("tools", "launcher")):
        for root, _, names in os.walk(os.path.join(REPO, top)):
            files += [os.path.join(root, n) for n in names]
    return {os.path.relpath(f, REPO).replace("\\", "/"): file_hash(f) for f in files}


def date_changed_sources(ctx, now):
    """Ninja goes by dates, and files from a release's zip carry the date they
    were made, which can be older than the last build.  Give every file that is
    not the one last built today's date (all of them after a build by version
    1.0, which kept no list)."""
    if not os.path.isfile(ctx.game):
        return 0
    try:
        with open(ctx.p(".setup", "sources.json")) as f:
            before = json.load(f)
    except (OSError, ValueError):
        before = {}
    changed = [f for f, h in now.items() if before.get(f) != h]
    for f in changed:
        os.utime(os.path.join(REPO, f))
    return len(changed)


def stage_build(ctx):
    if not ctx.dry and not os.path.isfile(os.path.join(ctx.gen, "ps2_image.bin")):
        raise SetupError("generated code is missing; run the recomp stage first.")
    if not ctx.dry:
        now = source_hashes()
        n = date_changed_sources(ctx, now)
        if n:
            say("%d project files are new or changed since the last build." % n)
        # Kept before building: with their dates right, ninja can resume.
        os.makedirs(ctx.p(".setup"), exist_ok=True)
        with open(ctx.p(".setup", "sources.json"), "w") as f:
            json.dump(now, f)
    configure_and_build(ctx)
    if not ctx.dry:
        ctx.mark("build", "")


# --------------------------------------------------------------------------
# Stage: package (DLLs, launcher)
# --------------------------------------------------------------------------
SYSTEM_DLL = re.compile(r"^(kernel32|user32|gdi32|advapi32|shell32|ole32|oleaut32|"
                        r"msvcrt|ucrtbase|ws2_32|winmm|imm32|setupapi|version|"
                        r"cfgmgr32|combase|rpcrt4|shlwapi|bcrypt|crypt32|hid|"
                        r"windowscodecs|comdlg32|comctl32|dwmapi|uxtheme|ntdll|"
                        r"vulkan-1|api-ms-.*|d3d.*|dxgi|winhttp|iphlpapi|dbghelp)\.dll$", re.I)


def needed_dlls(ctx, binary):
    objdump = ctx.tools.get("objdump") or shutil.which("objdump", path=ctx.env()["PATH"])
    if not objdump:
        return []
    rc, out = probe([objdump, "-p", binary], ctx.env())
    return re.findall(r"DLL Name:\s*(\S+)", out) if rc == 0 else []


def stage_package(ctx):
    say("Copying runtime DLLs next to the game and building the launcher.")
    names = list(BASE_DLLS)
    if not ctx.dry:
        queue = [ctx.game]
        seen = set()
        while queue:
            for d in needed_dlls(ctx, queue.pop()):
                if d.lower() in seen or SYSTEM_DLL.match(d):
                    continue
                seen.add(d.lower())
                src = os.path.join(ctx.mbin, d)
                if os.path.isfile(src):
                    queue.append(src)
                    if d not in names:
                        names.append(d)
    for d in names:
        src = os.path.join(ctx.mbin, d)
        say("  %s" % d)
        if ctx.dry:
            continue
        if not os.path.isfile(src):
            raise SetupError("%s not found in %s (the game exits silently without it). "
                             "Reinstall the MSYS2 packages listed in docs/SETUP.md." % (d, ctx.mbin))
        shutil.copy2(src, os.path.join(ctx.bdir, d))
    lsrc = os.path.join(REPO, "tools", "launcher", "launcher.c")
    ldst = ctx.p("AceCombatZero.exe")
    gcc = ctx.tools.get("_gcc", os.path.join(ctx.mbin, "gcc.exe"))
    cmd = [gcc, "-O2", "-municode", "-mwindows", "-static", lsrc, "-o", ldst]
    if ctx.dry or not os.path.isfile(ldst) or os.path.getmtime(ldst) < os.path.getmtime(lsrc):
        if run(ctx, cmd, ctx.p("logs", "launcher.log")):
            raise SetupError("could not build the launcher (see %s)" % ctx.p("logs", "launcher.log"))
    if not ctx.dry:
        ctx.mark("package", "")


# --------------------------------------------------------------------------
# VU1 stages
# --------------------------------------------------------------------------
def capture_dirs(ctx):
    root = ctx.p("vu_captures")
    if not os.path.isdir(root):
        return []
    return [os.path.join(root, n) for n in sorted(os.listdir(root))
            if os.path.isfile(os.path.join(root, n, "manifest.json"))]


def run_game(ctx, extra_env, log):
    env = ctx.env()
    env.update(extra_env)
    iso = open(ctx.p("disc_path.txt"), encoding="utf-8").readline().strip()
    cmd = [ctx.game, "--data", "generated-zero", "--disc", iso, "--watchdog", "0"]
    say("  $ " + " ".join('"%s"' % c if " " in c else c for c in cmd))
    with open(log, "w", encoding="utf-8", errors="replace") as lf:
        return subprocess.call(cmd, cwd=ctx.out, env=env, stdout=lf, stderr=subprocess.STDOUT)


def require_built(ctx):
    if not os.path.isfile(ctx.game):
        raise SetupError("the game is not built yet. Run the script without --stage first.")
    if not os.path.isfile(ctx.p("disc_path.txt")):
        raise SetupError("disc_path.txt is missing; run the iso stage first.")


def stage_vu1_capture(ctx):
    say("VU1 capture (second pass, step 1 of 2).")
    say("  The game starts with recording on. Play through menus, the hangar and as many\n"
        "  missions as you like (later missions use more programs), then QUIT NORMALLY\n"
        "  (Esc in game). The programs are written only on a normal exit.\n"
        "  A 30-90 minute session is typical; every session adds to the earlier ones.")
    if ctx.dry:
        say("  would run %s with PS2_VU_CENSUS=1 in %s" % (ctx.game, ctx.out))
        return
    require_built(ctx)
    if not ctx.args.yes:
        if input("  Start the game now? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SetupError("cancelled.")
    mf = ctx.p("out", "vu_programs", "manifest.json")
    if os.path.isfile(mf):                       # keep an old unfiled recording
        os.replace(mf, mf + ".old")
    os.makedirs(ctx.p("logs"), exist_ok=True)
    code = run_game(ctx, {"PS2_VU_CENSUS": "1"}, ctx.p("logs", "capture.log"))
    if not os.path.isfile(mf):
        raise SetupError("NOTHING WAS CAPTURED (exit code %s). The game must be closed "
                         "normally. Log: %s" % (code, ctx.p("logs", "capture.log")))
    # Highest number + 1, not the count: earlier captures may have been deleted.
    n = 1 + max([int(os.path.basename(d)) for d in capture_dirs(ctx)
                 if os.path.basename(d).isdigit()], default=0)
    dst = ctx.p("vu_captures", "%03d" % n)
    shutil.copytree(ctx.p("out", "vu_programs"), dst)
    say("  Capture %d saved in %s" % (n, dst))
    say("  Next: python tools/setup/setup_aczero.py --stage vu1-build   (or --out ... if you used it)")


def merge_captures(dirs, dst):
    """Union of captures: one entry per image, entry points combined, counts
    added.  Sources are left untouched."""
    os.makedirs(dst)
    merged = {}
    for s in dirs:
        with open(os.path.join(s, "manifest.json"), encoding="utf-8") as f:
            progs = json.load(f)["programs"]
        for p in progs:
            m = merged.get(p["crc"])
            if m is None:
                merged[p["crc"]] = p
                shutil.copyfile(os.path.join(s, p["image"]), os.path.join(dst, p["image"]))
                continue
            for k in ("activations", "instructions", "xgkicks"):
                m[k] = m.get(k, 0) + p.get(k, 0)
            m["code_lo"] = min(m["code_lo"], p["code_lo"])
            m["code_hi"] = max(m["code_hi"], p["code_hi"])
            e = {x["pc"]: x["count"] for x in m["entries"]}
            for x in p["entries"]:
                e[x["pc"]] = e.get(x["pc"], 0) + x["count"]
            m["entries"] = [{"pc": a, "count": b} for a, b in sorted(e.items())]
    with open(os.path.join(dst, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"programs": list(merged.values()), "dropped": 0}, f, indent=1)
    return len(merged)


def programs_from_disc(ctx):
    """Capture "000": the VU1 programs the recipe lists, cut out of the user's
    own executable, so a first build needs no play session."""
    recipe = os.path.join(REPO, "config", "zero", "vu1_recipe.json")
    if ctx.dry:
        say("  would rebuild the listed VU1 programs from your executable")
        return
    cmd = [sys.executable, "-B", "-m", "vurecomp.recipe", "extract",
           ctx.exe_path, recipe, ctx.p("vu_captures", "000")]
    if run(ctx, cmd, ctx.p("logs", "vu1_recipe.log"), cwd=os.path.join(REPO, "tools")):
        raise SetupError("could not read the VU1 programs from the executable (see %s)"
                         % ctx.p("logs", "vu1_recipe.log"))


def stage_vu1_build(ctx):
    programs_from_disc(ctx)
    dirs = capture_dirs(ctx)
    fp = "|".join("%s:%s" % (os.path.basename(d), file_hash(os.path.join(d, "manifest.json")))
                  for d in dirs)
    if not dirs:
        return                                     # dry run on a fresh folder
    if not ctx.dry and ctx.done("vu1-build", fp) and os.path.isfile(ctx.inc):
        say("VU1 programs are current for %d capture(s). (skipping)" % len(dirs))
        return
    say("VU1: merging %d capture(s), compiling, rebuilding." % len(dirs))
    merged = ctx.p("vu_merged")
    if ctx.dry:
        say("  would merge into %s, run vurecomp -> %s, rebuild" % (merged, ctx.inc))
        return
    if os.path.isdir(merged):
        shutil.rmtree(merged)                      # our own folder under --out
    n = merge_captures(dirs, merged)
    say("  %d distinct images in the union" % n)
    if os.path.isfile(ctx.inc):
        shutil.copyfile(ctx.inc, ctx.inc + ".bak")
    cmd = [sys.executable, "-B", "-m", "vurecomp", "--programs", merged, "-o", ctx.inc]
    if run(ctx, cmd, ctx.p("logs", "vurecomp.log"), cwd=REPO, quiet_progress=False):
        raise SetupError("vurecomp failed (see %s)" % ctx.p("logs", "vurecomp.log"))
    # Ninja does not know ps2_vu.c includes a file that did not exist before:
    # drop its object so the next build recompiles it.
    for root, _, files in os.walk(ctx.bdir):
        for fn in files:
            if fn in ("ps2_vu.c.obj", "ps2_vu.c.o"):
                os.remove(os.path.join(root, fn))
    configure_and_build(ctx)
    ctx.mark("vu1-build", fp)
    say("  Rebuilt with compiled VU1 programs. To prove them correct, run --stage vu1-verify.")


def stage_vu1_verify(ctx):
    say("VU1 verify: the game runs every VU1 program both ways and compares.")
    say("  Slow on purpose. Play a few minutes of menus, a mission and Replay, then quit normally.")
    if ctx.dry:
        say("  would run the game with PS2_VU_VERIFY=1 and look for '0 mismatched'")
        return
    require_built(ctx)
    if not os.path.isfile(ctx.inc):
        raise SetupError("no compiled VU1 programs; run --stage vu1-build first.")
    if not ctx.args.yes:
        if input("  Start the game now? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SetupError("cancelled.")
    log = ctx.p("logs", "vu1_verify.log")
    os.makedirs(ctx.p("logs"), exist_ok=True)
    run_game(ctx, {"PS2_VU_VERIFY": "1"}, log)
    with open(log, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    m = re.search(r"vu1 verify: (\d+) activations run BOTH ways and compared, (\d+) mismatched", txt)
    if not m:
        raise SetupError("no verification summary in %s: the game must exit normally." % log)
    runs, bad = int(m.group(1)), int(m.group(2))
    if runs == 0:
        raise SetupError("nothing was verified (0 activations); play further and retry.")
    if bad:
        os.replace(ctx.inc, ctx.inc + ".rejected")
        for root, _, files in os.walk(ctx.bdir):
            for fn in files:
                if fn in ("ps2_vu.c.obj", "ps2_vu.c.o"):
                    os.remove(os.path.join(root, fn))
        try:
            os.remove(ctx.marker("vu1-build"))
        except OSError:
            pass
        raise SetupError("%d of %d activations MISMATCHED. The compiled programs were moved to "
                         "%s.rejected. Run --stage build to return to the interpreter-only "
                         "build and report this." % (bad, runs, ctx.inc))
    say("  %d activations compared, 0 mismatched." % runs)


# --------------------------------------------------------------------------
# Summary
# --------------------------------------------------------------------------
def stage_summary(ctx, skip_vu1):
    say("")
    say("=" * 70)
    say("Setup finished." if not ctx.dry else "Dry run finished (nothing was changed).")
    say("  Game folder : %s" % ctx.out)
    say("  Launcher    : %s" % ctx.p("AceCombatZero.exe"))
    say("  Game exe    : %s (DLLs and shaders alongside)" % ctx.game)
    say("  Generated C : %s (derived from your disc; never commit it)" % ctx.gen)
    say("  Play log    : %s (written on each play)" % ctx.p("aczero_log.txt"))
    say("  Setup logs  : %s" % ctx.p("logs"))
    if not skip_vu1:
        have = os.path.isfile(ctx.inc)
        say("  VU1         : %s" % ("compiled programs in use" if have else
            "interpreter only (playable; slower in later missions)"))
    say("Double-click AceCombatZero.exe to play.")


# --------------------------------------------------------------------------
def default_jobs():
    return max(1, min(6, (os.cpu_count() or 2) // 2))


def parse(argv):
    ap = argparse.ArgumentParser(
        description="Build Ace Combat Zero from your own disc image.",
        epilog="Stages: " + ", ".join(ALL_STAGES))
    ap.add_argument("--iso", help="your disc image (or set ACZERO_ISO)")
    ap.add_argument("--out", default=os.path.join(REPO, "build", "aczero"),
                    help="everything generated goes here (default: <repo>/build/aczero)")
    ap.add_argument("--jobs", type=int, default=default_jobs(),
                    help="parallel compile jobs (default %(default)s; use 1 if memory is tight)")
    ap.add_argument("--skip-vu1", action="store_true", help="ignore the VU1 upgrade entirely")
    ap.add_argument("--stage", choices=ALL_STAGES, help="run only this stage")
    ap.add_argument("--dry-run", action="store_true",
                    help="check tools and the disc, print what would run, write nothing")
    ap.add_argument("--yes", action="store_true", help="do not ask before starting the game")
    ap.add_argument("--msys2", help="MSYS2 root (default: MSYS2_ROOT or C:\\msys64)")
    ap.add_argument("--force", action="store_true", help="ignore stage markers")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    ctx = Ctx(args)
    args.jobs = ctx.jobs = max(1, args.jobs)
    if os.path.abspath(ctx.out) == os.path.abspath(REPO):
        raise SystemExit("--out must be a separate folder, not the repository root")
    if args.force and not ctx.dry and os.path.isdir(ctx.p(".setup")):
        shutil.rmtree(ctx.p(".setup"))
    todo = [args.stage] if args.stage else [s for s in STAGES]
    if args.skip_vu1 and "vu1-build" in todo and not args.stage:
        todo.remove("vu1-build")
    say("Ace Combat Zero setup%s -> %s" % (" (dry run)" if ctx.dry else "", ctx.out))
    try:
        # Later stages need the tool locations, and the iso path for dry runs.
        if "tools" not in todo and args.stage not in ("iso", "recomp", "summary"):
            stage_tools(ctx)
        for s in todo:
            say("")
            say("== stage: %s ==" % s)
            t0 = time.time()
            if s == "tools":
                stage_tools(ctx)
            elif s == "iso":
                stage_iso(ctx)
            elif s == "recomp":
                stage_recomp(ctx)
            elif s == "build":
                stage_build(ctx)
            elif s == "package":
                stage_package(ctx)
            elif s == "vu1-build":
                stage_vu1_build(ctx)
            elif s == "vu1-capture":
                stage_vu1_capture(ctx)
            elif s == "vu1-verify":
                stage_vu1_verify(ctx)
            elif s == "summary":
                stage_summary(ctx, args.skip_vu1)
            say("  (%.0f s)" % (time.time() - t0))
    except SetupError as e:
        say("")
        say("ERROR: %s" % e)
        return 1
    except KeyboardInterrupt:
        say("\nInterrupted. Run the script again to resume.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
