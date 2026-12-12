import os

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PARENT = os.path.dirname(ROOT)

# Ace Combat Zero (US, SLUS-21346): the recompiler inputs and its output.
CONFIG = os.path.join(ROOT, "config", "zero")
SHARED_CONFIG = os.path.join(ROOT, "config")
GENERATED = os.path.join(ROOT, "generated-zero")

ELF_NAME = "SLUS_213.46"

# The disc image or extracted tree, for the tools that read files from it.
DISC = os.environ.get("ZERO_DISC") or os.path.join(PARENT, "disc")

# The executable itself, copied off the user's own disc.
GAME = os.environ.get("ZERO_ELF") or os.path.join(PARENT, ELF_NAME)

PS2SDK = os.environ.get("PS2SDK_DIR") or os.path.join(PARENT, "PS2SDK")
SDK_LIBS = os.path.join(PS2SDK, "sce", "ee", "lib")


def config(name):
    return os.path.join(CONFIG, name)


def shared_config(name):
    return os.path.join(SHARED_CONFIG, name)


def require(path, what, hint):
    if not os.path.exists(path):
        raise SystemExit("%s not found:\n    %s\n%s" % (what, path, hint))
    return path


GAME_HINT = ("Set ZERO_ELF to SLUS_213.46 copied from your own disc, or put it\n"
             "beside the repo.")
SDK_HINT = ("Set PS2SDK_DIR to a PS2SDK checkout.  Only the signature matcher\n"
            "needs it, and its output is already in config/zero/sdk_symbols.json\n"
            "-- you only need the SDK to regenerate that.")


def game():
    return require(GAME, "The game executable (SLUS_213.46)", GAME_HINT)


def sdk_libs():
    return require(SDK_LIBS, "The PS2SDK EE libraries", SDK_HINT)
