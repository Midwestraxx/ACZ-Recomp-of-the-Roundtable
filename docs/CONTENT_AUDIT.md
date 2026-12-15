# Content audit: no material from the game

The repository holds no code, data or text from Ace Combat Zero (SLUS-21346),
a Bandai Namco Entertainment title. A script checks this against your own copy
of the game, so anyone can repeat the audit and get the same result.

- Tool: `tools/audit/content_audit.py`
- Last run: 2026-12-15, for version 1.1, on 333 tracked files (255 checked line by
  line, about 68,000 lines; the 78 in `third_party/` are listed with their licences)
- Result: **PASS, 0 findings**, and no pattern match in any earlier version of
  any file in the history

This is a technical audit, not legal advice.

## The standard

The repository may refer to the game only in ways that copy nothing from it:

| Allowed | Not allowed |
|---|---|
| Addresses of the game's functions and data, and offsets into its structures | The game's executable, recompiled code, VU1 microcode or data files |
| A hash of a few words at an address, to confirm that a hook sits on the code it was written for | Copies of the game's instruction words |
| Disc file paths the loader must open and the save directory name the memory card format requires | Searching guest memory for a byte pattern or string |
| Names the project gives to functions after reading what they do | Microcode or code written out instruction by instruction as C |
| Hardware and SDK interfaces (GS registers, EE kernel calls, Sony library function names) | The game's text, strings, file name lists, or its own class and function names |

Everything made from the game (the recompiled code, the VU1 programs, archive
name lists, texture dumps) is made on your machine from your disc and is
ignored by git (`.gitignore`, "Game data and anything derived from it").

## What is checked

The tool reads the executable from your disc image (writing nothing) and keeps
nothing from it. It checks every line of every tracked file outside
`third_party/`:

| Check | Fails on |
|---|---|
| `inventory` | binary files other than the project's compiled shaders; game file types (`.iso`, `.elf`, `.pac`, memory card images, ...); recompiler output; archive name lists made from the disc |
| `elf-string` | text of 8 or more characters that also appears in the executable |
| `elf-word` | an 8-digit hex value equal to a word of the game's code or VU microcode that occurs at most twice in it |
| `elf-seq` | two adjacent values that are consecutive words of the game's code |
| `elf-ident` | a class or `Class::method` name from the executable's strings or type information |
| `prologue` | a MIPS stack-frame instruction word, the usual way to fingerprint a function |
| `fixed-read` | a fixed game address read and compared with a stored constant |
| `vu-transcription` | VU microcode written out as C |
| `pseudocode` | decompiler output |
| `asm-listing` | three or more lines of MIPS assembly in a row |
| `hex-blob` | long runs of hex or base64 |
| `class-ident` | a `Class::method` name that is not the project's, a library's or a cited public source's |
| `ida-label` | an IDA label made from a string, in JSON data |

## Matches that are allowed

Every run lists these with their reason; the list is part of the tool and is
reviewed with it.

- Ordinary English words and C conventions: "function", "variable", a line of
  dashes, hex digit tables, a time format.
- Names every PS2 program shares: toolchain section names (`.reginfo`, ...)
  and EE kernel calls (`CreateThread`, `CreateSema`).
- The memory card save directory names, which the card format requires; they
  are also used to import your own PCSX2 saves.
- A few of the project's own identifiers that happen to match, and four
  hardware values (the scratchpad base address and VU instruction encodings in
  the emulator's self-test).
- The 12 compiled shaders in `runtime/shaders/spv/`, built from the project's
  own GLSL beside them. `tools/check_shaders.py` recompiles them and fails on
  any difference.

14 more 32-bit constants (such as 1.0 and common bit masks) are used 41 times;
each occurs 3 or more times in the game's code, so they are ordinary values.

## What still refers to the game

- Addresses of functions and data, with offsets into the game's structures.
- The SHA-256 of the US executable, so setup can recognise a supported disc.
- Disc file paths and the save directory names.
- Function names the project chose, and descriptions of what code at an
  address does, in the project's own words.
- For mods: their names, authors and links, checksums of a few of their
  pictures, and the layout of the cutscene mod's archive, so that the installers
  can read your own downloads. No mod's files are included.
- Sony PS2 SDK function names (`sceGsSyncV`, ...), which name the interface
  the runtime provides; no SDK code is included.

## Limits

- The checks find copied code, data and text. They cannot judge how closely a
  hand-written function follows the logic of the game function it replaces;
  such code was written from reading and measuring the game, in the project's
  own words.
- `elf-string` covers printable ASCII text of 8 or more characters. Shorter
  strings and Japanese text are covered only by the other checks.

## Reproducing this audit

From the repository root, with Python 3 and git:

```
python tools/audit/content_audit.py --iso "C:\path\to\Ace Combat Zero - The Belkan War (USA).iso"
python tools/audit/content_audit.py --elf C:\path\to\SLUS_213.46 --history --json out\audit.json
```

The first prints `Result: PASS` and exits 0 when there are no findings.
`--history` also checks every earlier version of every file; `--json` writes
every finding and allowed match.
