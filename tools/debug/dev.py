#!/usr/bin/env python3
"""One entry point for the developer helpers in tools/debug/.

  python tools/debug/dev.py --help          list the subcommands
  python tools/debug/dev.py NAME --help     usage of one subcommand (where it has any)
  python tools/debug/dev.py NAME ARGS...    run it

Python subcommands live in tools/debug/cmds/ and run unchanged; the two
PowerShell ones (hiddenrun, watchlive) are started through powershell.
Pictures, draw logs, dumps and recordings are game data: never commit them.
"""
import ast
import os
import runpy
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# name -> (file, group).  The summary is the first docstring line of the file.
COMMANDS = {
    # pictures
    "ppm2png": ("cmds/ppm2png.py", "pictures"),
    "ppmcrop": ("cmds/ppmcrop.py", "pictures"),
    "ppmdiff": ("cmds/ppmdiff.py", "pictures"),
    "pngsheet": ("cmds/pngsheet.py", "pictures"),
    "shotsheet": ("cmds/shotsheet.py", "pictures"),
    "contact-sheet": ("cmds/contact_sheet.py", "pictures"),
    "texsheet": ("cmds/texsheet.py", "pictures"),
    "bandstat": ("cmds/bandstat.py", "pictures"),
    # logs and captures
    "gpusum": ("cmds/gpusum.py", "logs"),
    "jitter": ("cmds/jitter.py", "logs"),
    "drawpasses": ("cmds/drawpasses.py", "logs"),
    "snapram": ("cmds/snapram.py", "logs"),
    "guest": ("cmds/guest.py", "logs"),
    "aohalotest": ("cmds/aohalotest.py", "logs"),
    # texture packs
    "packstat": ("cmds/packstat.py", "packs"),
    "packmatch": ("cmds/packmatch.py", "packs"),
    # running game (Windows)
    "liveprofile": ("cmds/liveprofile.py", "running game"),
    "powerwatch": ("cmds/powerwatch.py", "running game"),
    "watchtime": ("cmds/watchtime.py", "running game"),
    "watchsum": ("cmds/watchsum.py", "running game"),
    "hiddenrun": ("hiddenrun.ps1", "running game"),
    "watchlive": ("watchlive.ps1", "running game"),
}


def summary(path):
    """First line of the script's docstring, or its leading comment."""
    text = open(path, encoding="utf-8").read()
    if path.endswith(".py"):
        doc = ast.get_docstring(ast.parse(text)) or ""
        return doc.strip().splitlines()[0] if doc.strip() else ""
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()
    return ""


def usage():
    out = [__doc__.split("\n\n")[0].strip(), "", "subcommands:"]
    group = None
    for name, (rel, grp) in COMMANDS.items():
        if grp != group:
            group = grp
            out.append("  [%s]" % grp)
        out.append("    %-14s %s" % (name, summary(os.path.join(HERE, rel))[:80]))
    return "\n".join(out)


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") and len(argv) == 1:
        print(usage())
        return 0
    if argv[0] == "help":
        argv = [argv[1], "--help"]
    name, args = argv[0], argv[1:]
    if name not in COMMANDS:
        print("unknown subcommand %r\n\n%s" % (name, usage()), file=sys.stderr)
        return 2
    path = os.path.join(HERE, COMMANDS[name][0])
    if path.endswith(".ps1"):
        return subprocess.call(["powershell", "-NoProfile", "-File", path] + args)
    sys.argv = [name] + args
    sys.path.insert(0, os.path.dirname(path))
    try:
        runpy.run_path(path, run_name="__main__")
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (1 if e.code else 0)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
