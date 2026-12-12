#!/usr/bin/env python3
"""vurecomp.recipe round trip on made-up data: no game files needed."""
import json
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from vurecomp import recipe


def main():
    rnd = random.Random(1)
    exe = bytes(rnd.randrange(256) for _ in range(20000))
    # An image assembled from two separate ranges of the "executable".
    code = exe[1000:1400] + exe[9000:9160]
    lo, hi = 64, 64 + len(code)
    image = bytes(lo) + code + bytes(recipe.IMAGE_SIZE - hi)
    with tempfile.TemporaryDirectory() as d:
        cap, out = os.path.join(d, "cap"), os.path.join(d, "out")
        os.makedirs(cap)
        with open(os.path.join(d, "exe"), "wb") as f:
            f.write(exe)
        with open(os.path.join(cap, "a.bin"), "wb") as f:
            f.write(image)
        program = {"crc": "abc", "image": "a.bin", "code_lo": lo, "code_hi": hi,
                   "entries": [{"pc": lo, "count": 3}], "instructions": 7}
        with open(os.path.join(cap, "manifest.json"), "w") as f:
            json.dump({"programs": [program]}, f)
        listing = os.path.join(d, "recipe.json")
        recipe.make(os.path.join(d, "exe"), [cap, cap], listing)
        with open(listing) as f:
            stored = json.load(f)["programs"][0]
        assert len(stored["segments"]) == 2, stored["segments"]
        assert stored["instructions"] == 7          # not doubled by a repeat
        recipe.extract(os.path.join(d, "exe"), listing, out)
        with open(os.path.join(out, "vu1_abc.bin"), "rb") as f:
            assert f.read() == image
        with open(os.path.join(d, "other"), "wb") as f:
            f.write(exe[::-1])
        try:
            recipe.extract(os.path.join(d, "other"), listing, out)
        except SystemExit:
            pass
        else:
            raise AssertionError("a different executable must be refused")
    print("vu1 recipe: ok")


if __name__ == "__main__":
    main()
