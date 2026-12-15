#!/usr/bin/env python3
"""Install the "FMV's Remastered" cutscenes for the AC Zero port from the mod
you downloaded.

    python tools/movies/install_movies.py SOURCE [--dest FOLDER]
                                          [--dry-run] [--replace]

SOURCE is the mod's download (.7z, .zip or .rar), the b.arc inside it, or a
folder that holds either.  Nothing in SOURCE is changed.

The mod, by brucecrossan, was made for the PC version:
    https://www.nexusmods.com/acecombatzerothebelkanwar/mods/6
Its videos are copied out unchanged, under the names this port looks for
(movie00.webm to movie52.webm), into movie_replacements in the game folder.
Only video packs of that shape are read: an archive with anything else in it is
refused.  No videos come with this project.

A file already there is kept unless --replace is given.  Nothing is deleted.
Python 3 standard library only; a .7z or .rar also needs 7-Zip or Windows 10/11.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'texpacks'))
from install_packs import ARCHIVES, Archive, existing_parent  # noqa: E402
from texpack_check import default_folder  # noqa: E402

CUTSCENES, BRIEFINGS = 36, 17           # movies 0-35 and 36-52
WEBM = b'\x1a\x45\xdf\xa3'
MASK = 0xFFFFFFFF
STEP = 1 << 18                          # words handled at a time (1 MB)


class PackError(Exception):
    pass


class Arc:
    """A mod archive.  12 bytes of header (magic, two words), the body, and 8
    bytes at the end (a word and a checksum).  The body is XORed, word by word,
    with a sequence that starts at one number and grows by another; both come
    from the header and the last bytes.  The body starts with a magic, a count,
    the size of the names and a version, then the names and one entry a file:
    its offset and size (and its packed size in version 1)."""

    def __init__(self, path):
        self.f = open(path, 'rb')
        try:
            self.read_index(os.path.getsize(path))
        except BaseException:
            self.f.close()
            raise

    def read_index(self, size):
        if size < 36:
            raise PackError('too small to be a mod archive')
        magic, a, b = struct.unpack('<III', self.f.read(12))
        if magic != 0x454758C3:
            raise PackError('not a mod archive')
        self.f.seek(size - 8)
        last = struct.unpack('<I', self.f.read(4))[0]
        self.start = a ^ last ^ 0x5DF38C35
        self.grow = b ^ last ^ 0x4CE49F4D
        # The grown part of the sequence over one step, as one long number.
        ramp = struct.pack('<%dI' % STEP, *[(self.grow * i) & MASK for i in range(STEP)])
        self.ramp = int.from_bytes(ramp, 'little')
        self.ones = int.from_bytes(b'\x01\0\0\0' * STEP, 'little')
        self.top = self.ones << 31
        self.low = self.ones * 0x7FFFFFFF
        self.body = size - 20
        magic, count, names, version = struct.unpack('<IIII', self.read(0, 16))
        if magic != 0x414758E1 or version > 1:
            raise PackError('an archive of a kind this tool does not know')
        entry = 12 if version else 8
        if 16 + names + count * entry > self.body:
            raise PackError('damaged: its index does not fit')
        texts = self.read(16, names).split(b'\0')
        if len(texts) < count:
            raise PackError('damaged: names are missing')
        table = self.read(16 + names, count * entry)
        self.files = {}
        for i in range(count):
            at, full = struct.unpack_from('<II', table, i * entry)
            held = struct.unpack_from('<I', table, i * entry + 8)[0] if version else full
            if at + held > self.body:
                raise PackError('damaged: a file runs past the end')
            self.files[texts[i].decode('utf-8', 'replace')] = (at, full, held)

    def close(self):
        self.f.close()

    def chunks(self, at, size):
        """The plain bytes of size bytes of the body from at, in pieces."""
        word, skip, left = at // 4, at % 4, size
        self.f.seek(12 + at - skip)
        while left > 0:
            raw = self.f.read(min(STEP * 4, left + skip))
            if len(raw) <= skip:
                raise PackError('damaged: it ends too soon')
            first = (self.start + self.grow * word) & MASK
            # Add first to every word of the ramp, each word on its own.
            f = self.ones * first
            key = ((self.ramp & self.low) + (f & self.low)) ^ ((self.ramp ^ f) & self.top)
            part = key & ((1 << (8 * len(raw))) - 1)
            plain = (int.from_bytes(raw, 'little') ^ part).to_bytes(len(raw), 'little')
            yield plain[skip:]
            left -= len(raw) - skip
            word, skip = word + STEP, 0

    def read(self, at, size):
        return b''.join(self.chunks(at, size))


def movie_numbers(names):
    """{movie number: name in the archive}.  The mod keeps the game's order, so
    the sorted names are the numbers.  Where a video comes in several
    languages, the US one (or the briefing's English one) is taken."""
    cut, brief = {}, {}
    for name in names:
        parts = name.replace('\\', '/').split('/')
        stem, ext = os.path.splitext(parts[-1])
        folders = [p.lower() for p in parts[:-1]]
        if ext.lower() != '.webm':
            raise PackError('it holds other things than videos (%s), so it is not a cutscene '
                            'pack' % (ext or 'a file without an extension'))
        if 'briefing' in folders:
            english = folders[-1] == 'e'
            if english or stem not in brief:
                brief[stem] = name
        else:
            cut[stem] = name
    for stem in [s for s in cut if s.lower().endswith('_us')]:
        base = stem[:-3]
        for other in [s for s in cut if s != stem and (s == base or s.startswith(base + '_'))]:
            del cut[other]
    if len(cut) != CUTSCENES or len(brief) != BRIEFINGS:
        raise PackError('it has %d cutscenes and %d briefings where the game has %d and %d: a '
                        'version of the mod this tool does not know'
                        % (len(cut), len(brief), CUTSCENES, BRIEFINGS))
    ordered = [cut[s] for s in sorted(cut)] + [brief[s] for s in sorted(brief)]
    return dict(enumerate(ordered))


def install(path, dest, dry, replace):
    arc = Arc(path)
    try:
        movies = movie_numbers(arc.files)
        todo, kept = [], 0
        for number, name in movies.items():
            at, full, held = arc.files[name]
            if full != held:
                raise PackError('its videos are packed in a way this tool does not read')
            if arc.read(at, min(4, full)) != WEBM:
                raise PackError('%s is not a WebM video' % name)
            out = os.path.join(dest, 'movie%02d.webm' % number)
            if os.path.isfile(out) and not replace:
                kept += 1
            else:
                todo.append((at, full, out))
            mp4 = out[:-5] + '.mp4'
            if os.path.isfile(mp4):
                print('  %s is there too, and the game uses it first' % os.path.basename(mp4))
        need = sum(t[1] for t in todo)
        print('  %d videos, %.1f GB to copy; %d already there%s'
              % (len(movies), need / 2**30, kept,
                 ' (--replace copies them again)' if kept else ''))
        if dry or not todo:
            return
        os.makedirs(dest, exist_ok=True)
        if need + (256 << 20) > shutil.disk_usage(dest).free:
            raise PackError('not enough free space on the drive of %s' % dest)
        for i, (at, full, out) in enumerate(todo):
            try:
                with open(out + '.part', 'wb') as f:
                    for piece in arc.chunks(at, full):
                        f.write(piece)
                os.replace(out + '.part', out)
            finally:
                if os.path.exists(out + '.part'):
                    os.remove(out + '.part')
            print('\r  copied %d of %d' % (i + 1, len(todo)), end='', flush=True)
        print()
    finally:
        arc.close()


def find(source):
    """The mod archive, or the download it is in, that SOURCE means."""
    if os.path.isfile(source):
        return source
    if not os.path.isdir(source):
        raise PackError('%s is not there' % source)
    arcs, packed = [], []
    for name in sorted(os.listdir(source)):
        full = os.path.join(source, name)
        if name.lower() == 'b.arc':
            arcs.append(full)
        elif name.lower().endswith(ARCHIVES):
            try:
                if any(os.path.basename(n).lower() == 'b.arc' for n, _ in Archive(full).names()):
                    packed.append(full)
            except Exception:           # another download, or a damaged one
                continue
    if not arcs + packed:
        raise PackError('no b.arc, nor a download that holds one, in %s' % source)
    return (arcs + packed)[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description='Install the "FMV\'s Remastered" cutscenes.')
    ap.add_argument('source', help="the mod's download, its b.arc, or their folder")
    ap.add_argument('--dest', help="movie_replacements folder (default: the game folder's, "
                    'beside texture_replacements)')
    ap.add_argument('--dry-run', action='store_true', help='show what would be copied')
    ap.add_argument('--replace', action='store_true', help='copy again what is already there')
    a = ap.parse_args(argv)
    dest = os.path.abspath(a.dest or os.path.join(os.path.dirname(os.path.abspath(
        default_folder())), 'movie_replacements'))
    work = None
    try:
        path = find(os.path.abspath(a.source))
        print('Reading %s' % path)
        if path.lower().endswith(ARCHIVES):
            inside = Archive(path)
            hit = [(n, s) for n, s in inside.names() if os.path.basename(n).lower() == 'b.arc']
            if not hit:
                raise PackError('there is no b.arc in it')
            near = existing_parent(dest)
            if (hit[0][1] or 0) + (256 << 20) > shutil.disk_usage(near).free:
                raise PackError('not enough free space on the drive of %s to unpack it' % dest)
            print('  unpacking it first (%.1f GB, removed again afterwards)'
                  % ((hit[0][1] or 0) / 2**30))
            work = tempfile.mkdtemp(prefix='.install-', dir=near)
            path = inside.extract([hit[0][0]], work)[hit[0][0]]
        print('Installing into %s%s' % (dest, ' (dry run: no video is written)' if a.dry_run else ''))
        install(path, dest, a.dry_run, a.replace)
    except (PackError, RuntimeError, OSError, KeyError) as e:
        print('Not installed: %s' % e)
        return 1
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
    if not a.dry_run:
        print('Done. The game uses them from its next start; to turn them off, rename the folder.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
