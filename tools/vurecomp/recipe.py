"""Rebuild VU1 microprogram images from the game's own executable.

The images vurecomp compiles are game code, so the repository cannot hold them.
Their instructions are stored in the executable, though, so it holds a recipe
instead: for each image, which ranges of the executable go where, plus the
entry points seen while playing.  Numbers only.

    # maintainer, once, from captured play sessions
    python -m vurecomp.recipe make EXE CAPTURE_DIR... -o config/zero/vu1_recipe.json
    # anyone, from their own disc (the setup script does this)
    python -m vurecomp.recipe extract EXE config/zero/vu1_recipe.json OUT_DIR

An extracted OUT_DIR looks like a capture: manifest.json plus one image each.
Only code_lo..code_hi is filled; the rest of an image is zero.
"""
import argparse
import hashlib
import json
import os

IMAGE_SIZE = 16384
PAIR = 8                                    # one VU instruction pair, bytes
KEEP = ("crc", "code_lo", "code_hi", "entries", "activations", "instructions",
        "xgkicks")


def locate(exe, code):
    """[[offset_in_code, offset_in_exe, length]], taking the longest run first."""
    segments, pos = [], 0
    while pos < len(code):
        best_len, best_at = 0, -1
        at = exe.find(code[pos:pos + PAIR])
        while at >= 0:
            n = PAIR
            while pos + n < len(code) and exe[at + n:at + n + PAIR] == code[pos + n:pos + n + PAIR]:
                n += PAIR
            if n > best_len:
                best_len, best_at = n, at
            at = exe.find(code[pos:pos + PAIR], at + 1)
        if best_at < 0:
            raise SystemExit("instruction pair at +0x%X is not in the executable" % pos)
        segments.append([pos, best_at, best_len])
        pos += best_len
    return segments


def merge(dirs):
    """One entry per image over all captures, with the image bytes."""
    out = {}
    for d in dirs:
        with open(os.path.join(d, "manifest.json"), encoding="utf-8") as f:
            programs = json.load(f)["programs"]
        for p in programs:
            m = out.get(p["crc"])
            if m is None:
                m = out[p["crc"]] = {k: p[k] for k in KEEP if k in p}
                with open(os.path.join(d, p["image"]), "rb") as f:
                    m["image_bytes"] = f.read()
                continue
            # The same image seen again: widest code range, union of entries,
            # largest counts (re-running a route must not inflate them).
            m["code_lo"] = min(m["code_lo"], p["code_lo"])
            m["code_hi"] = max(m["code_hi"], p["code_hi"])
            for k in ("activations", "instructions", "xgkicks"):
                m[k] = max(m.get(k, 0), p.get(k, 0))
            seen = {e["pc"]: e["count"] for e in m["entries"]}
            for e in p["entries"]:
                seen[e["pc"]] = max(seen.get(e["pc"], 0), e["count"])
            m["entries"] = [{"pc": a, "count": b} for a, b in sorted(seen.items())]
    return [out[k] for k in sorted(out)]


def make(exe_path, dirs, out_path):
    with open(exe_path, "rb") as f:
        exe = f.read()
    programs = merge(dirs)
    for p in programs:
        code = p.pop("image_bytes")[p["code_lo"]:p["code_hi"]]
        p["segments"] = locate(exe, code)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"exe_sha256": hashlib.sha256(exe).hexdigest(),
                   "programs": programs}, f, separators=(",", ":"))
        f.write("\n")
    print("%s: %d programs, %d segments" %
          (out_path, len(programs), sum(len(p["segments"]) for p in programs)))


def extract(exe_path, recipe_path, out_dir):
    with open(exe_path, "rb") as f:
        exe = f.read()
    with open(recipe_path, encoding="utf-8") as f:
        recipe = json.load(f)
    if hashlib.sha256(exe).hexdigest() != recipe["exe_sha256"]:
        raise SystemExit("this executable is not the one the recipe was made from")
    os.makedirs(out_dir, exist_ok=True)
    programs = []
    for p in recipe["programs"]:
        image = bytearray(IMAGE_SIZE)
        for to, at, n in p["segments"]:
            image[p["code_lo"] + to:p["code_lo"] + to + n] = exe[at:at + n]
        entry = {k: p[k] for k in KEEP if k in p}
        entry["image"] = "vu1_%s.bin" % p["crc"]
        with open(os.path.join(out_dir, entry["image"]), "wb") as f:
            f.write(image)
        programs.append(entry)
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"programs": programs, "dropped": 0}, f, indent=1)
    print("%s: %d program images rebuilt from the executable" % (out_dir, len(programs)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("exe")
    m.add_argument("captures", nargs="+")
    m.add_argument("-o", "--out", required=True)
    x = sub.add_parser("extract")
    x.add_argument("exe")
    x.add_argument("recipe")
    x.add_argument("out_dir")
    a = ap.parse_args()
    if a.cmd == "make":
        make(a.exe, a.captures, a.out)
    else:
        extract(a.exe, a.recipe, a.out_dir)


if __name__ == "__main__":
    main()
