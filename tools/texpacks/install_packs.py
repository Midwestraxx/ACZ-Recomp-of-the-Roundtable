#!/usr/bin/env python3
"""Install texture packs for the AC Zero port from the files you downloaded.

    python tools/texpacks/install_packs.py SOURCE... [--dest FOLDER]
                                           [--dry-run] [--replace]

SOURCE is a downloaded archive (.zip, .7z, .rar) or a folder; a folder is
searched for archives and loose files.  Archives inside archives are opened
too, however deep.  Nothing in a SOURCE is changed.

Files are chosen by their own names and folders, not by the archive's name or
layout, so a pack that is rearranged or re-zipped still installs:
  * PCSX2 replacement names (TEXhash[-CLUThash]-BITS.png), the kind the
    runtime reads.  Files in a folder named after another game's serial (for
    example SLUS-20152, AC04, in a trilogy pack) are left out; SLUS-21346 is
    AC Zero.
  * Ground tiles: <16 hex digits>.jpg/.jpeg/.png inside a folder called
    'terrain' (ACZero Enhancer custom textures).
Everything else (PC-only menu files, DLLs, readme files, fonts made for the PC
port) is listed as not used.

Where the files go, inside --dest (default: texture_replacements):
  * ground tiles: ground-pack/textures/terrain/<map>/<tile> (the layout of the
    Enhancer's own zip)
  * PCSX2 files under '<serial>/replacements/<sub>/...': a pack named <sub>
    (for example hud-upgrade), keeping the folders below it
  * PCSX2 files directly in 'replacements': a pack named after the folder
    above the serial folder, else after the archive (PhantomPhanatic's
    ACZ(SLUS-21346).7z, or its unpacked ACZ-SLUS-21346 folder, becomes ACZ-pack)
  * other PCSX2 files: a pack named after the folder that holds them
    ('For OstrichMods' becomes hud-upgrade-weapon-diagrams)
  * the Xbox pictures of the ModDB addon "Xbox & Switch Buttons for Ace
    Combat Zero" (recognised by their bytes, see xbox_buttons.py): the pack
    xbox-buttons, with the Square and Select prompts swapped in its
    layout-modern folder.  The addon's other button style (Switch) is left
    out.  When xbox-buttons and PhantomPhanatic's
    ACZ-pack are both installed, the mission-result line is drawn with Xbox
    icons from ACZ-pack's own picture (needs Pillow).
  * pictures ACZ-pack is missing (a subtitle letter), drawn from that pack's
    own pictures into the pack ACZ-pack-extras (see pack_extras.py; needs
    Pillow).

A file already in place with the same bytes is skipped.  A file in place with
different bytes is kept, and reported, unless --replace is given.  Nothing is
ever deleted from --dest.  New packs go below the packs listed in
priority.txt; change the order in the game's settings menu (Textures tab).

.zip is read with Python itself.  .7z and .rar need one of: 7-Zip (7z.exe on
PATH or in Program Files), Windows 10/11's own tar.exe, or 7z from MSYS2.
Python 3 standard library only, except Pillow for the result line.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbox_buttons as xb  # noqa: E402
import pack_extras  # noqa: E402
from texpack_check import (COPY_SUFFIX, default_folder, in_terrain_folder,  # noqa: E402
                           parse_pcsx2, terrain_hash)

SERIAL = 'slus-21346'
SERIAL_RE = re.compile(r'^s[lc][uekpa][sm][-_]\d{5}$', re.I)
ARCHIVES = ('.zip', '.7z', '.rar')
JUNK = {'desktop.ini', 'thumbs.db', '.ds_store'}
# Pack folder names, by the archive or folder name they come from (lower case).
ALIASES = {
    'acz(slus-21346)': 'ACZ-pack',
    'acz-slus-21346': 'ACZ-pack',
    'for ostrichmods': 'hud-upgrade-weapon-diagrams',
}
GROUND = 'ground-pack'


# ------------------------------------------------------------- archives ----

def find_7z():
    """[command...] for a program that lists and extracts .7z/.rar, or None."""
    for name in ('7z', '7zz', '7za'):
        p = shutil.which(name)
        if p:
            return ['7z', p]
    for base in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'),
                 r'C:\Program Files'):
        if base and os.path.isfile(os.path.join(base, '7-Zip', '7z.exe')):
            return ['7z', os.path.join(base, '7-Zip', '7z.exe')]
    windir = os.environ.get('SystemRoot') or os.environ.get('windir')
    if windir:
        tar = os.path.join(windir, 'System32', 'tar.exe')
        if os.path.isfile(tar):
            return ['bsdtar', tar]
    here = os.path.dirname(os.path.abspath(__file__))
    for root in (os.environ.get('MSYS2_ROOT'), os.path.join(here, '..', '..', '.tools', 'msys64'),
                 r'C:\msys64'):
        if root:
            for sub in ('usr/bin/7z.exe', 'ucrt64/bin/7z.exe'):
                p = os.path.join(root, sub)
                if os.path.isfile(p):
                    return ['7z', p]
    return None


class Archive:
    """One archive: names() -> [(name, size or None)], and
    extract(names, into) -> {name: path}."""

    def __init__(self, path):
        self.path = path
        self.ext = os.path.splitext(path)[1].lower()

    def names(self):
        if self.ext == '.zip':
            with zipfile.ZipFile(self.path) as z:
                return [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]
        tool = find_7z()
        if not tool:
            raise RuntimeError('no program for %s found: install 7-Zip, or use Windows 10/11 '
                               '(its tar.exe reads .7z)' % self.ext)
        kind, exe = tool
        if kind == '7z':
            out = run([exe, 'l', '-slt', '-ba', '-sccUTF-8', self.path])
            names, cur, is_dir, size = [], None, False, None
            for line in out.splitlines() + ['']:
                if line.startswith('Path = '):
                    cur = line[7:]
                elif line.startswith('Size = ') and line[7:].strip().isdigit():
                    size = int(line[7:])
                elif line.startswith('Attributes = ') and 'D' in line[13:].split('_')[0]:
                    is_dir = True
                elif line.startswith('Folder = +'):
                    is_dir = True
                elif not line.strip():
                    if cur is not None and not is_dir:
                        names.append((cur.replace('\\', '/'), size))
                    cur, is_dir, size = None, False, None
            return names
        names = []
        for line in run([exe, '-tvf', self.path]).splitlines():
            f = line.split(None, 8)
            if len(f) == 9 and not f[0].startswith('d') and not f[8].endswith('/'):
                names.append((f[8], int(f[4]) if f[4].isdigit() else None))
        return names

    def extract(self, names, into):
        """Extract names (as names() gave them) under into; {name: file path}."""
        os.makedirs(into, exist_ok=True)
        got = {}
        if self.ext == '.zip':
            with zipfile.ZipFile(self.path) as z:
                for i, n in enumerate(names):
                    dst = os.path.join(into, '%06d' % i)
                    with z.open(n) as src, open(dst, 'wb') as out:
                        shutil.copyfileobj(src, out, 1 << 20)
                    got[n] = dst
            return got
        kind, exe = find_7z()
        lst = os.path.join(into, '_list.txt')
        with open(lst, 'w', encoding='utf-8') as f:
            f.write('\n'.join(names) + '\n')
        if kind == '7z':
            run([exe, 'x', '-y', '-o' + into, '-scsUTF-8', '-i@' + lst, self.path])
        else:
            run([exe, '-xf', self.path, '-C', into, '-T', lst])
        os.remove(lst)
        for n in names:
            p = os.path.join(into, *n.split('/'))
            if os.path.isfile(p):
                got[n] = p
        return got


def run(cmd):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode:
        raise RuntimeError('%s failed (%d): %s' % (os.path.basename(cmd[0]), r.returncode,
                                                   r.stderr.decode('utf-8', 'replace')[-400:]))
    return r.stdout.decode('utf-8', 'replace')


# ------------------------------------------------------------- choosing ----

def clean_stem(name):
    stem = os.path.splitext(os.path.basename(name))[0]
    return COPY_SUFFIX.sub('', stem).strip()


def pack_name(label):
    low = label.lower()
    if low in ALIASES:
        return ALIASES[low]
    s = re.sub(r'[^\w.()-]+', '-', label).strip('-.')
    return s or 'pack'


def classify(parts):
    """('ground', rel) / ('pcsx2', None) / ('other-game', None) / (None, None)."""
    base = parts[-1]
    low = [p.lower() for p in parts]
    if base.lower() in JUNK or any(p.startswith('__macosx') for p in low):
        return None, None
    if any(SERIAL_RE.match(p) and p.replace('_', '-') != SERIAL for p in low[:-1]):
        return 'other-game', None
    if in_terrain_folder(parts) and terrain_hash(base) is not None:
        i = max(k for k, p in enumerate(low[:-1]) if p == 'terrain')
        return 'ground', ['textures'] + parts[i:]
    if parse_pcsx2(base) is not None:
        return 'pcsx2', None
    return None, None


def place_pcsx2(items, label):
    """[(parts, src)] of one container -> [(pack, rel parts, src)]."""
    out, loose = [], {}
    for parts, src in items:
        low = [p.lower() for p in parts]
        if 'replacements' in low[:-1]:
            i = len(low) - 1 - low[::-1].index('replacements', 1)
            below = parts[i + 1:]
            if len(below) > 1:
                out.append((pack_name(below[0]), below[1:], src))
                continue
            # Directly in replacements: named after the folder that holds the
            # serial folder (or replacements), else after the archive.
            above = [p for p in parts[:i] if not SERIAL_RE.match(p)]
            out.append((pack_name(above[-1] if above else label), below, src))
        else:
            loose.setdefault(low[0] if len(parts) > 1 else '', []).append((parts, src))
    for top, group in loose.items():
        if not top:
            out.extend((pack_name(label), parts, src) for parts, src in group)
            continue
        dirs = [p[:-1] for p, _ in group]
        common = []
        for level in zip(*dirs):
            if all(d.lower() == level[0].lower() for d in level):
                common.append(level[0])
            else:
                break
        for parts, src in group:
            out.append((pack_name(common[-1]), parts[len(common):], src))
    return out


# ------------------------------------------------------------- the walk ----

class Installer:
    def __init__(self, dest, dry_run, replace, log):
        self.dest, self.dry, self.replace, self.log = dest, dry_run, replace, log
        self.work = None
        self.planned = {}            # dest rel path (lower) -> (rel, sha1, source label)
        self.totals = {'new': 0, 'same': 0, 'kept': 0, 'replaced': 0, 'dup': 0, 'conflict': 0}
        self.per_pack = {}

    def tmpdir(self):
        if self.work is None:
            self.work = tempfile.mkdtemp(prefix='.install-', dir=existing_parent(self.dest))
        return tempfile.mkdtemp(dir=self.work)

    def close(self):
        if self.work:
            shutil.rmtree(self.work, ignore_errors=True)

    def source(self, path):
        if os.path.isdir(path):
            self.folder(path)
        elif path.lower().endswith(ARCHIVES):
            self.archive(path, os.path.basename(path))
        else:
            self.log('  %s: not an archive or folder, skipped' % path)

    def folder(self, root):
        label = os.path.basename(os.path.normpath(root))
        files = []
        for r, dirs, fs in os.walk(root):
            dirs[:] = sorted(d for d in dirs if not d.startswith('.install-'))
            for f in sorted(fs):
                full = os.path.join(r, f)
                files.append((os.path.relpath(full, root).replace('\\', '/'), full))
        where = dict(files)
        self.container(label, label, [(n, os.path.getsize(f)) for n, f in files],
                       lambda names: {n: where[n] for n in names}, extracted=False)

    def archive(self, path, shown):
        try:
            arc = Archive(path)
            names = arc.names()
        except (RuntimeError, zipfile.BadZipFile, OSError) as e:
            self.log('  %s: cannot read (%s)' % (shown, e))
            return
        label = clean_stem(path)
        tmp = []

        def fetch(wanted):
            tmp.append(self.tmpdir())
            return arc.extract(wanted, tmp[-1])
        try:
            self.container(shown, label, names, fetch, extracted=True)
        finally:
            for t in tmp:
                shutil.rmtree(t, ignore_errors=True)

    def container(self, shown, label, entries, fetch, extracted):
        """entries: [(rel name, size or None)]; fetch(names) -> {name: file path}.
        extracted: fetch writes temporary copies, which are moved into place."""
        ground, pcsx2, nested, ignored, other = [], [], [], {}, 0
        sizes = dict(entries)
        for name, _ in entries:
            parts = [p for p in name.replace('\\', '/').split('/') if p not in ('', '.')]
            if not parts:
                continue
            if parts[-1].lower().endswith(ARCHIVES):
                nested.append(name)
                continue
            kind, rel = classify(parts)
            if kind == 'ground':
                ground.append((rel, name))
            elif kind == 'pcsx2':
                pcsx2.append((parts, name))
            elif kind == 'other-game':
                other += 1
            else:
                ext = os.path.splitext(parts[-1])[1].lower() or '(none)'
                ignored[ext] = ignored.get(ext, 0) + 1
        buttons, copies, files = [], set(), None
        cands = [(parts, n) for parts, n in pcsx2 if xb.is_candidate(parts[-1])]
        total = sum(sizes.get(n) or 0 for n in sizes)
        if cands and total <= 64 << 20:     # the addon is tiny; big packs are not it
            files = fetch([n for _, n in cands])
            hashes = {n: xb.sha256(files[n]) for _, n in cands if n in files}
            known = any(h in xb.ICONS for h in hashes.values())
            # A changed version of the addon: its pictures are new, but its
            # Xbox folder and the prompt names stay.  Go by folder and name.
            by_folder = not known and any(xb.is_xbox_folder(parts) for parts, _ in cands)
            if by_folder:
                self.log('  %s: Xbox button pictures that are not the known version of the addon; '
                         'installed by their folder and names' % shown)
            if known or by_folder:
                for parts, n in cands:
                    h = hashes.get(n)
                    stem = os.path.splitext(parts[-1])[0].lower()
                    if by_folder and xb.is_xbox_folder(parts) and stem in xb.ICONS.values():
                        h = next(k for k, v in xb.ICONS.items() if v == stem)
                    if h in xb.ICONS:
                        name = xb.ICONS[h]
                        buttons.append((xb.PACK, [name + '.png'], n))
                        if name in xb.MODERN_SWAP:
                            buttons.append((xb.PACK, [xb.MODERN, xb.MODERN_SWAP[name] + '.png'], n))
                            copies.add(n)
                    else:
                        why = xb.LEFT_OUT.get(h, 'another button style')
                        ignored[why] = ignored.get(why, 0) + 1
                pcsx2 = [(parts, n) for parts, n in pcsx2 if not xb.is_candidate(parts[-1])]
        placed = [(GROUND, rel, n) for rel, n in ground] + place_pcsx2(pcsx2, label) + buttons
        summary = {}
        for pack, _, _ in placed:
            summary[pack] = summary.get(pack, 0) + 1
        bits = ['%s %d' % (p, c) for p, c in sorted(summary.items())]
        if other:
            bits.append('other games %d (left out)' % other)
        if ignored:
            bits.append('not used: ' + ', '.join('%s %d' % (e, c)
                                                  for e, c in sorted(ignored.items())))
        if nested:
            bits.append('archives inside %d' % len(nested))
        self.log('  %s: %s' % (shown, '; '.join(bits) if bits else 'nothing'))
        if self.dry:
            for pack, rel, _ in placed:
                self.plan_only(pack, rel)
            want = nested
        else:
            want = [n for _, _, n in placed] + nested
        if not want:
            return
        if extracted:
            need = sum(sizes.get(n) or 0 for n in want)
            free = shutil.disk_usage(existing_parent(self.dest)).free
            if need + (256 << 20) > free:
                self.log('    not enough disk space on the destination drive: needs %.1f GB, '
                         '%.1f GB free; skipped' % (need / 2**30, free / 2**30))
                self.totals['skipped'] = self.totals.get('skipped', 0) + len(want)
                return
        got = dict(files or {})
        rest = [n for n in want if n not in got]
        if rest:                            # 7-Zip refuses an empty list
            got.update(fetch(rest))
        files = got
        for pack, rel, n in ([] if self.dry else placed):
            if n in files:
                self.put(pack, rel, files[n], shown, move=extracted and n not in copies)
        for n in nested:
            if n in files:
                self.archive(files[n], '%s > %s' % (shown, n))

    def plan_only(self, pack, rel):
        rel_path = os.path.join(pack, *rel)
        key = rel_path.replace('\\', '/').lower()
        if key in self.planned:
            self.totals['dup'] += 1
            return
        self.planned[key] = (rel_path, None, '')
        st = self.per_pack.setdefault(pack, {'new': 0, 'same': 0, 'kept': 0, 'replaced': 0})
        what = 'same' if os.path.exists(os.path.join(self.dest, rel_path)) else 'new'
        self.totals[what] += 1
        st[what] += 1

    def put(self, pack, rel, src, shown, move=False):
        rel_path = os.path.join(pack, *rel)
        key = rel_path.replace('\\', '/').lower()
        sha = file_sha1(src)
        st = self.per_pack.setdefault(pack, {'new': 0, 'same': 0, 'kept': 0, 'replaced': 0})
        if key in self.planned:
            if self.planned[key][1] == sha:
                self.totals['dup'] += 1
            else:
                self.totals['conflict'] += 1
                self.log('    two different files for %s: kept the one from %s, not %s'
                         % (rel_path, self.planned[key][2], shown))
            return
        self.planned[key] = (rel_path, sha, shown)
        dst = os.path.join(self.dest, rel_path)
        if os.path.exists(dst):
            if os.path.getsize(dst) == os.path.getsize(src) and file_sha1(dst) == sha:
                what = 'same'
            elif self.replace:
                what = 'replaced'
            else:
                what = 'kept'
        else:
            what = 'new'
        self.totals[what] += 1
        st[what] += 1
        if self.dry or what in ('same', 'kept'):
            return
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if move:
            os.replace(src, dst)
            return
        tmp = dst + '.part'
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)


def existing_parent(path):
    p = os.path.abspath(path)
    while not os.path.isdir(p):
        up = os.path.dirname(p)
        if up == p:
            break
        p = up
    return p


def file_sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def strip_sources(dest, name=xb.STRIP, skip=(xb.PACK,)):
    """[(pack, path)] of every installed copy of a picture (the mission-result
    line by default), whatever the pack folder is called; ACZ-pack first."""
    found = []
    try:
        packs = sorted(os.listdir(dest), key=lambda p: (p != xb.STRIP_SOURCE_PACK, p.lower()))
    except OSError:
        return found
    for pack in packs:
        if pack.startswith(('_', '.')) or pack in skip:
            continue
        for r, dirs, fs in os.walk(os.path.join(dest, pack)):
            dirs[:] = [d for d in dirs if not d.startswith(('_', '.'))]
            for f in fs:
                if f.lower() == name + '.png':
                    found.append((pack, os.path.join(r, f)))
    return found


def result_strip(dest, dry, replace, inst):
    """Draw the Xbox mission-result line when xbox-buttons and PhantomPhanatic's
    picture of that line (in whatever pack folder) are both there."""
    have_buttons = (os.path.isdir(os.path.join(dest, xb.PACK))
                    or any(k.startswith(xb.PACK + '/') for k in inst.planned))
    sources = strip_sources(dest)
    if not have_buttons or not sources:
        return
    print('Xbox mission-result line:')
    match = [(pack, path) for pack, path in sources if xb.sha256(path) == xb.STRIP_SHA256]
    if not match:
        print('  not made: no copy of %s.png (in %s) is the one from PhantomPhanatic\'s pack; '
              'a newer version of that pack needs this tool updated'
              % (xb.STRIP, ', '.join(sorted({p for p, _ in sources}))))
        return
    src_pack, src = match[0]
    outs = [os.path.join(dest, xb.PACK, xb.STRIP + '.png'),
            os.path.join(dest, xb.PACK, xb.MODERN, xb.STRIP + '.png')]
    if all(os.path.isfile(o) for o in outs) and not replace:
        print('  already there (use --replace to draw it again)')
        return
    why = xb.strip_missing()
    if why:
        print('  not made: %s' % why)
        return
    if dry:
        print('  would be drawn from %s\\%s.png' % (src_pack, xb.STRIP))
        return
    xb.make_result_strips(src, outs[0], outs[1])
    print('  drawn from %s\\%s.png (Classic and Modern)' % (src_pack, xb.STRIP))


def extras(dest, dry, replace):
    """Draw the pictures ACZ-pack is missing, from its own installed pictures."""
    todo = []
    for name, (src_name, sha, steps, what) in sorted(pack_extras.EXTRAS.items()):
        match = [p for _, p in strip_sources(dest, src_name, (pack_extras.PACK,))
                 if xb.sha256(p) == sha]
        if match:
            todo.append((name, match[0], steps, what))
    if not todo:
        return
    print('Pictures ACZ-pack is missing (into %s):' % pack_extras.PACK)
    why = xb.strip_missing()
    for name, src, steps, what in todo:
        out = os.path.join(dest, pack_extras.PACK, name + '.png')
        if os.path.isfile(out) and not replace:
            print('  %s: already there' % what)
        elif why:
            print('  %s: not made: %s' % (what, why))
        elif dry:
            print('  %s: would be drawn' % what)
        else:
            pack_extras.draw(src, out, steps)
            print('  %s: drawn' % what)


def listed_packs(dest):
    try:
        with open(os.path.join(dest, 'priority.txt'), encoding='utf-8') as f:
            return [ln.strip().lstrip('-') for ln in f
                    if ln.strip() and not ln.lstrip().startswith('#')]
    except OSError:
        return []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('sources', nargs='+', help='downloaded archives or folders')
    ap.add_argument('--dest', help='texture_replacements folder (default: '
                    './texture_replacements, else the game folder\'s: build/aczero after '
                    'Setup-ACZero.bat, the repository root after a build by hand)')
    ap.add_argument('--dry-run', action='store_true', help='show what would be installed')
    ap.add_argument('--replace', action='store_true',
                    help='overwrite installed files whose bytes differ')
    a = ap.parse_args(argv)
    dest = os.path.abspath(a.dest or default_folder())
    print('Installing into %s%s' % (dest, ' (dry run: nothing is written; "already there" '
                                       'means a file of that name exists)' if a.dry_run else ''))
    if not a.dry_run:
        os.makedirs(dest, exist_ok=True)
    inst = Installer(dest, a.dry_run, a.replace, print)
    try:
        for s in a.sources:
            inst.source(os.path.abspath(s))
    finally:
        inst.close()
    result_strip(dest, a.dry_run, a.replace, inst)
    extras(dest, a.dry_run, a.replace)
    print()
    for pack, st in sorted(inst.per_pack.items()):
        print('  %-30s new %5d   already there %5d   kept (differs) %4d   replaced %4d'
              % (pack, st['new'], st['same'], st['kept'], st['replaced']))
    t = inst.totals
    print('Files: %d new, %d already there, %d kept because they differ%s, %d replaced, '
          '%d duplicates across sources, %d conflicts.'
          % (t['new'], t['same'], t['kept'], ' (use --replace to overwrite)' if t['kept'] else '',
             t['replaced'], t['dup'], t['conflict']))
    if t.get('skipped'):
        print('%d files were skipped for lack of disk space.' % t['skipped'])
    listed = {p.lower() for p in listed_packs(dest)}
    new = sorted(p for p in inst.per_pack if p.lower() not in listed)
    if new and listed:
        print('Not in priority.txt yet, so below the listed packs: %s.  Change the order '
              'in the settings menu (Textures tab).' % ', '.join(new))
    return 1 if not inst.per_pack else 0


if __name__ == '__main__':
    sys.exit(main())
