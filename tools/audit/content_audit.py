"""Content audit: check that the repository holds no material taken from the game.

Run from the repository root, with your own copy of the game:

    python tools/audit/content_audit.py --elf C:\\path\\to\\SLUS_213.46
    python tools/audit/content_audit.py --iso "C:\\path\\to\\game.iso"
    python tools/audit/content_audit.py --iso ... --history --json out/audit.json

The executable is only read (from the file, or straight out of the disc image);
nothing from it is written, and nothing from the game is stored in this script.
Every tracked file outside third_party/ is checked line by line:

  inventory    binary files, game file types, recompiler output and archive
               name lists made from the disc
  elf-string   text that also appears in the game's executable (8+ characters)
  elf-word     8-digit hex tokens equal to a word of the game's code that occurs
               at most twice in it (common constants are reported as counts)
  elf-seq      two adjacent tokens that are consecutive words of the game's code
  elf-ident    C++ class names and Class::method names found in the executable
  prologue     MIPS stack-frame instruction words (signatures of functions)
  fixed-read   a fixed game address read and compared with a stored constant
  vu-transcription  VU microcode written out as C (immediates, lq/sq sequences)
  pseudocode   decompiler output
  asm-listing  three or more consecutive lines of MIPS assembly
  hex-blob     long runs of hex literals, hex digits or base64
  class-ident  Class::method identifiers that are not the project's
  ida-label    IDA's string-derived labels (aSomeText) in JSON data

Exit status 0 means no FAIL finding.  --history also runs the pattern checks on
every file version reachable from HEAD and reports what earlier commits held.
"""
import argparse
import collections
import json
import os
import re
import struct
import subprocess
import sys

SELF = "tools/audit/content_audit.py"
THIRD_PARTY = "third_party/"

# Text found both in the executable and in the repository that is not the
# game's material.  Each entry says why.
ALLOWED_STRINGS = {
    "function": "English word",
    "variable": "English word",
    "undefined": "English word",
    "prototype": "English word",
    "constructor": "English word",
    "--------": "punctuation (table rules)",
    "_visible": "suffix of the project's own UI variable names",
    "BACKSPACE": "key name in the project's key table",
    "IIIIIIII": "Python struct format in a project tool",
    "0123456789abcdef": "hex digit table",
    "0123456789ABCDEF": "hex digit table",
    "%H:%M:%S": "C library time format",
    ".gcc_except_table": "toolchain ELF section name",
    ".eh_frame": "toolchain ELF section name",
    ".reginfo": "toolchain ELF section name",
    "CreateThread": "PS2 kernel system call name (hardware API)",
    "CreateSema": "PS2 kernel system call name (hardware API)",
    "BASLUS-21346ACZ": "save directory name the memory card format requires; "
                       "used to import the user's own saves",
    "BASLUS-20851AC5": "save directory name of the AC5 build, same use",
}

# Rare words of the game's code that also occur in the repository as the
# project's own values.  Each entry says why.
ALLOWED_WORDS = {
    0x70000000: "EE scratchpad base address (hardware memory map)",
    0x24000FFF: "VU FCAND instruction encoding written for the emulator self-test",
    0x26FFFFBE: "VU FCOR instruction encoding written for the emulator self-test",
    0x08000000: "VU T-bit mask (instruction format)",
}

# Files whose fixed-address comparisons are not checks of the game's content.
ALLOWED_FIXED_READ = {
    "tools/settings_test.c": "test of the widescreen setting: compares guest RAM "
                             "with the patch's own values (a public PCSX2 patch) "
                             "and with synthetic stand-ins it wrote itself",
}

# Namespaces in Class::member form that are not the game's.
PROJECT_NAMESPACES = {
    "ImGui": "Dear ImGui API (third-party library)",
    "Vulkan": "CMake imported target",
    "Threads": "CMake imported target",
    "std": "C++ standard library",
    "FPRoundMode": "PCSX2 setting name, cited as a public source",
}

FORBIDDEN_NAME = re.compile(
    r"(^|/)(ps2_code_\d+\.c|ps2_func_table\.c|ps2_funcs\.h|ps2_image\.(c|bin)"
    r"|ps2_symbols\.c|ps2_vu1_progs\.inc|SLUS_\d+\.\d+|pac_names[^/]*\.txt)$"
    r"|\.(iso|elf|irx|pac|tbl|gim|tm2|pss|vag|p3d|pbd|wad|ps2mc|mcd|spv|png|jpg|dds)$",
    re.I)
ADDR_LO, ADDR_HI = 0x00080000, 0x02000000   # guest RAM addresses: allowed

# The project's own shaders, compiled to SPIR-V so players need no shader
# compiler. Allowed only in runtime/shaders/spv, named after a shader source
# beside it, and starting with the SPIR-V magic number; tools/check_shaders.py
# recompiles the sources and fails on any byte of difference.
SPV_DIR = "runtime/shaders/spv/"
SPV_MAGIC = b"\x03\x02\x23\x07"


def own_shader(path, raw=None):
    if not (path.startswith(SPV_DIR) and path.endswith(".spv")):
        return False
    if "/" in path[len(SPV_DIR):]:
        return False
    if not os.path.isfile("runtime/shaders/" + path[len(SPV_DIR):-4]):
        return False
    return raw is None or raw[:4] == SPV_MAGIC
HEX8 = re.compile(r"(?<![0-9A-Za-z_])(?:0x)?([0-9A-Fa-f]{8})(?:[uUlL]{0,3})(?![0-9A-Za-z_])")

PATTERNS = {
    "prologue": re.compile(
        r"0x(27BD|67BD|FFB[0-9A-F]|FFBF|AFB[0-9A-F]|AFBF|7FB[0-9A-F])[0-9A-Fa-f]{4}u?\b"),
    "fixed-read": re.compile(
        r"ps2_r(8|16|32|64)\(\s*(0x00[0-9A-Fa-f]{6}u?|F_\w+|A_\w+|AC5_\w+)[^;]*?\)\s*"
        r"(==|!=)\s*(0x[0-9A-Fa-f]{5,}|\w+_w\[|\w+_code\[)"),
    "vu-transcription": re.compile(r"\bimm\(0x[0-9A-Fa-f]{8}"),
    "pseudocode": re.compile(
        r"\b(_DWORD|_QWORD|__int(8|16|32|64)|LOWORD|HIWORD|LOBYTE|HIBYTE)\b"
        r"|\*\(_(DWORD|WORD|BYTE)\b"),
    "hex-blob": re.compile(
        r"(0x[0-9A-Fa-f]+\s*,\s*){16,}|[0-9A-Fa-f]{96,}|[A-Za-z0-9+/]{120,}={0,2}"),
    "class-ident": re.compile(
        r"\b(C[A-Z][a-z]+[A-Za-z0-9]*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)::~?_?[A-Za-z]\w*"),
}
VU_CALL = re.compile(r"\bvp_(lq|sq|ilw|isw)\(")
ASM = re.compile(
    r"^\s*(?:[0-9A-Fa-f]{6,8}[:\s]+)?(addiu|daddiu|addu|daddu|lw|sw|ld|sd|lq|sq|lui"
    r"|ori|jal|jr|beq|bne|beql|bnel|lwc1|swc1|mtc1|mfc1|sll|srl|sra|slt|sltu|andi"
    r"|lbu|lhu|sb|sh|nop|move|vadd|vmul|lqc2|sqc2)\b\s+\$?(zero|at|v[01]|a[0-3]"
    r"|t[0-9]|s[0-8]|k[01]|gp|sp|fp|ra|f\d+|vf\d+|vi\d+)\b", re.I)
IDA_LABEL = re.compile(r"^a[A-Z0-9][A-Za-z0-9]{3,}(_\d+)?$")
HEXONLY = re.compile(r"^[0-9A-Fa-f]+$")


# ---- the game's executable ------------------------------------------------

def elf_from_iso(path):
    with open(path, "rb") as f:
        def rd(lba, n):
            f.seek(lba * 2048)
            return f.read(n)
        root = rd(16, 2048)[156:190]
        lba, size = struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0]
        d, o = rd(lba, size), 0
        while o < len(d):
            n = d[o]
            if n == 0:
                o = (o // 2048 + 1) * 2048
                continue
            name = d[o + 33:o + 33 + d[o + 32]].decode("latin1").split(";")[0]
            if re.match(r"^S[LC][UEP]S_\d{3}\.\d{2}$", name):
                return rd(struct.unpack_from("<I", d, o + 2)[0],
                          struct.unpack_from("<I", d, o + 10)[0]), name
            o += n
    raise SystemExit("no executable (SLUS_*) in the root of %s" % path)


def load_game(data):
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    entsize, num, shstr = struct.unpack_from("<HHH", data, 0x2E)
    secs = [struct.unpack_from("<10I", data, shoff + i * entsize) for i in range(num)]
    names = data[secs[shstr][4]:secs[shstr][4] + secs[shstr][5]]
    words = []
    for s in secs:
        nm = names[s[0]:names.find(b"\0", s[0])].decode()
        if nm in (".text", ".vutext"):
            words += struct.unpack_from("<%dI" % (s[5] // 4), data, s[4])
    strings = set(m.group().decode("latin1")
                  for m in re.finditer(rb"[\x20-\x7e]{8,}", data))
    idents = set()
    for m in re.finditer(rb"[\x20-\x7e]{4,}", data):
        s = m.group().decode("latin1")
        for c, meth in re.findall(r"\b([A-Za-z_]\w{2,})::(~?[A-Za-z_]\w*)", s):
            idents.update((c, "%s::%s" % (c, meth)))
        r = re.match(r"^(\d+)([A-Za-z_]\w*)$", s)          # RTTI type names
        if r and int(r.group(1)) == len(r.group(2)) and len(r.group(2)) >= 4:
            idents.add(r.group(2))
    # A single plain word (Memory, Unit) or a C++ library name says nothing
    # about where text came from; compound names and Class::method pairs do.
    plain = re.compile(r"^([A-Z][a-z]+|[a-z_]+|basic_\w+)$")
    idents = {i for i in idents if not plain.match(i.split("::")[0])
              and i.split("::")[0] not in PROJECT_NAMESPACES}
    return words, strings, idents


# ---- the repository ---------------------------------------------------------

def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def tracked():
    # Files git tracks and the working tree has (a deletion not yet committed
    # is already gone from what is checked).
    return [p for p in git("ls-files", "-z").decode().split("\0")
            if p and os.path.isfile(p)]


def text_of(raw):
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


class Report:
    def __init__(self):
        self.fail, self.note = [], collections.Counter()
        self.word_counts = collections.Counter()

    def add(self, check, where, what):
        self.fail.append({"check": check, "where": where, "what": what})


def pattern_checks(path, lines, rep, where_fmt="%s:%d"):
    asm_run = []
    vu_ok = path.endswith("rn_vp_int.h")         # where the helpers are defined
    for i, line in enumerate(lines, 1):
        where = where_fmt % (path, i)
        for name, rx in PATTERNS.items():
            m = rx.search(line)
            if not m:
                continue
            if name == "class-ident" and m.group(1) in PROJECT_NAMESPACES:
                continue
            if name == "fixed-read" and path in ALLOWED_FIXED_READ:
                rep.note["fixed-read allowed: %s (%s)" % (path, ALLOWED_FIXED_READ[path])] += 1
                continue
            if name == "hex-blob" and path.endswith(".json") and "sha256" in line:
                continue
            rep.add(name, where, line.strip()[:160])
        if VU_CALL.search(line) and not vu_ok:
            rep.add("vu-transcription", where, line.strip()[:160])
        if ASM.search(line):
            asm_run.append(where)
            if len(asm_run) == 3:
                rep.add("asm-listing", asm_run[0], "3+ consecutive MIPS lines")
        else:
            asm_run = []


def json_checks(path, text, rep):
    try:
        doc = json.loads(text)
    except ValueError:
        return
    found = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if IDA_LABEL.match(k) and not HEXONLY.match(k):
                    found.add(k)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str) and IDA_LABEL.match(o) and not HEXONLY.match(o):
            found.add(o)
    walk(doc)
    for s in sorted(found):
        rep.add("ida-label", path, s)


def game_checks(path, lines, game, rep):
    words, strings, idents = game
    wordset = set(words)
    count = collections.Counter(words)
    nxt = collections.defaultdict(set)
    for a, b in zip(words, words[1:]):
        nxt[a].add(b)
    pref = collections.defaultdict(list)
    for s in strings:
        pref[s[:8]].append(s)
    ident_rx = re.compile(r"\b(%s)\b" % "|".join(
        re.escape(x) for x in sorted(idents, key=len, reverse=True))) if idents else None
    rare = lambda w: w >= 0x10000 and not ADDR_LO <= w < ADDR_HI and w != 0xFFFFFFFF
    for i, line in enumerate(lines, 1):
        where = "%s:%d" % (path, i)
        hits = set()
        for j in range(len(line) - 7):
            for s in pref.get(line[j:j + 8], ()):
                if line.startswith(s, j):
                    hits.add(s)
        for s in hits:
            if not any(s != t and s in t for t in hits):  # longest match only
                if s in ALLOWED_STRINGS:
                    rep.note["elf-string allowed: %r (%s)" % (s, ALLOWED_STRINGS[s])] += 1
                else:
                    rep.add("elf-string", where, s[:120])
        toks = [int(m.group(1), 16) for m in HEX8.finditer(line)]
        for t in toks:
            if t in wordset and rare(t):
                if count[t] <= 2 and t not in ALLOWED_WORDS:
                    rep.add("elf-word", where, "%08X occurs %d time(s) in the game's code: %s"
                            % (t, count[t], line.strip()[:120]))
                elif t in ALLOWED_WORDS:
                    rep.note["elf-word allowed: %08X (%s)" % (t, ALLOWED_WORDS[t])] += 1
                else:
                    rep.word_counts[t] += 1
        for a, b in zip(toks, toks[1:]):
            if rare(a) and rare(b) and b in nxt.get(a, ()):
                rep.add("elf-seq", where, "%08X %08X are consecutive in the game's code" % (a, b))
        if ident_rx:
            for m in ident_rx.finditer(line):
                rep.add("elf-ident", where, m.group(1))


def main():
    ap = argparse.ArgumentParser(prog="content_audit")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--elf", help="the game's executable (your own copy)")
    src.add_argument("--iso", help="your disc image; the executable is read from it")
    ap.add_argument("--history", action="store_true",
                    help="also scan every file version reachable from HEAD")
    ap.add_argument("--json", help="write the findings here as JSON")
    args = ap.parse_args()

    if args.iso:
        data, exe = elf_from_iso(args.iso)
    else:
        data, exe = open(args.elf, "rb").read(), args.elf
    game = load_game(data)
    rep = Report()
    files = tracked()
    own = [p for p in files if not p.startswith(THIRD_PARTY)]
    checked_lines = 0

    shaders = set()
    for p in files:
        if own_shader(p, open(p, "rb").read()):
            shaders.add(p)
            rep.note["shader allowed: %s (compiled from the project's own %s)"
                     % (p, p[len(SPV_DIR):-4])] += 1
            continue
        if FORBIDDEN_NAME.search(p):
            rep.add("inventory", p, "game file type or recompiler output")
    for p in own:
        if p in shaders:
            continue
        raw = open(p, "rb").read()
        text = text_of(raw)
        if text is None:
            if raw:
                rep.add("inventory", p, "binary file")
            continue
        lines = text.splitlines()
        checked_lines += len(lines)
        if p == SELF:
            continue
        pattern_checks(p, lines, rep)
        game_checks(p, lines, game, rep)
        if p.endswith(".json"):
            json_checks(p, text, rep)

    third = sorted(set(p.split("/")[1] for p in files if p.startswith(THIRD_PARTY)))
    licences = {}
    for d in third:
        mine = [p for p in files if p.startswith(THIRD_PARTY + d + "/")]
        named = [p for p in mine if re.search(r"licen[cs]e|copying", p, re.I)]
        licences[d] = named or [p for p in mine if re.search(
            r"copyright", open(p, "rb").read(4096).decode("latin1"), re.I)][:1]

    history = None
    if args.history:
        history = collections.defaultdict(lambda: collections.Counter())
        objs = git("rev-list", "--objects", "HEAD").decode().splitlines()
        blobs = {}
        for line in objs:
            parts = line.split(" ", 1)
            if len(parts) == 2 and not parts[1].startswith(THIRD_PARTY) and parts[1] != SELF:
                blobs[parts[0]] = parts[1]
        for sha, p in blobs.items():
            if git("cat-file", "-t", sha).strip() != b"blob":
                continue
            if FORBIDDEN_NAME.search(p) and not own_shader(p):
                history[p]["inventory"] += 1
            text = text_of(git("cat-file", "-p", sha))
            if text is None:
                continue
            sub = Report()
            pattern_checks(p, text.splitlines(), sub)
            if p.endswith(".json"):
                json_checks(p, text, sub)
            for f in sub.fail:
                history[p][f["check"]] += 1

    by_check = collections.Counter(f["check"] for f in rep.fail)
    print("Content audit of %s" % git("rev-parse", "--short", "HEAD").decode().strip())
    print("  executable: %s (%d code words, %d strings, %d identifiers)"
          % (exe, len(game[0]), len(game[1]), len(game[2])))
    print("  files: %d tracked, %d checked line by line (%d lines), %d third-party"
          % (len(files), len(own), checked_lines, len(files) - len(own)))
    print("  third-party: " + ", ".join("%s (%s)" % (d, ", ".join(licences[d]) or "NO LICENCE FOUND")
                                        for d in third))
    print("\nFAIL findings: %d" % len(rep.fail))
    for f in rep.fail:
        print("  [%s] %s  %s" % (f["check"], f["where"], f["what"]))
    print("\nAllowed matches (not the game's material):")
    for k, n in sorted(rep.note.items()):
        print("  %4d  %s" % (n, k))
    print("\nCommon code words also used as constants: %d distinct, %d uses "
          "(each occurs 3+ times in the game's code)"
          % (len(rep.word_counts), sum(rep.word_counts.values())))
    if history is not None:
        print("\nHistory (every version reachable from HEAD):")
        if not history:
            print("  no pattern matches")
        for p, c in sorted(history.items()):
            print("  %-48s %s%s" % (p, ", ".join("%s %d" % kv for kv in sorted(c.items())),
                                     "" if p in files else "  (removed)"))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fp:
            json.dump({"head": git("rev-parse", "HEAD").decode().strip(),
                       "fail": rep.fail, "allowed": dict(rep.note),
                       "by_check": dict(by_check),
                       "history": {p: dict(c) for p, c in (history or {}).items()}},
                      fp, indent=1)
    print("\nResult: %s" % ("PASS" if not rep.fail else "FAIL"))
    return 1 if rep.fail else 0


if __name__ == "__main__":
    sys.exit(main())
