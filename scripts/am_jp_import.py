#!/usr/bin/env python3
"""Copy the JP release's executable, SLPM_651.24, from your own Auto
Modellista JP disc (SLPM-65124) to where the jp_handling mod looks for it
(openspec change am-jp-handling, design D7).

Optional: the mod runs on the JP handling tables bundled with the game
(src/jp_handling/jp_bundle.c). With the file in place, it also checks the
bundle against it once a run and logs any difference. A developer makes
the bundle from the same file (scripts/am_jp_bundle.py). Give it a disc
image (.iso, 2048-byte sectors, as a DVD reader dumps it) or the file
itself:

  uv run python scripts/am_jp_import.py /path/to/am-jpn.iso
  uv run python scripts/am_jp_import.py /path/to/SLPM_651.24 --dest DIR

It reads the image's ISO 9660 file system, finds SLPM_651.24 at the disc's
top, checks its size and sha256 against the one known release, and copies
it to DEST/jp/SLPM_651.24. DEST is the game's data folder by default, the
emulated hard disk beside its saves, which an update of the game leaves
alone: RECOMP_HDD_DIR when set, else xboxrecomp/4343000e under
%LOCALAPPDATA% on Windows and $XDG_DATA_HOME or ~/.local/share elsewhere,
where the mod looks first. An installed game's launcher may set
RECOMP_HDD_DIR elsewhere: the menu's Mods page, under the JP handling
row, names the path the mod looked at; pass its folder as --dest. A
developer build also looks in game_files/ (--dest game_files). Elsewhere,
set mods."jp_handling.elf" in config/config.toml to its path, as the
script prints. Nothing is written when a check fails.

Standard library only.
"""

import argparse
import hashlib
import json
import os
import struct
import sys

ELF_NAME = "SLPM_651.24"
JP_SIZE = 4733188
JP_SHA256 = "2b28c6119ef39f0f7affa7288a22d4b44a6b7729195fd719af37de6a2cfef011"

SECTOR = 2048
# The Primary Volume Descriptor is the first descriptor, at sector 16.
PVD_SECTOR = 16
# Directories deeper than this are not searched: the ELF is at the top.
MAX_DIRS = 4096

HERE = os.path.dirname(os.path.abspath(__file__))
# The Xbox title id: the toolkit's hard disk folder for this game.
TITLE_ID = "4343000e"


def data_dir(env=None, windows=None):
    """The game's data folder as the toolkit picks it (kernel_path.c,
    xbox_path_init): where jp_handling looks first for jp/SLPM_651.24."""
    env = os.environ if env is None else env
    windows = os.name == "nt" if windows is None else windows
    if env.get("RECOMP_HDD_DIR"):
        return env["RECOMP_HDD_DIR"]
    if windows:
        base = env.get("LOCALAPPDATA") or os.path.join(
            env.get("USERPROFILE", "."), "AppData", "Local"
        )
    else:
        base = env.get("XDG_DATA_HOME") or os.path.join(env.get("HOME", "."), ".local", "share")
    return os.path.join(base, "xboxrecomp", TITLE_ID)


class JpImportError(Exception):
    """A check failed; the message says which, for the player."""


def _records(f, lba, size):
    """The directory records of the directory at sector lba, size bytes.
    Each is (name, lba, size, is_dir); records never cross a sector, so a
    zero length byte ends the sector."""
    f.seek(lba * SECTOR)
    data = f.read(size)
    if len(data) < size:
        raise JpImportError("the image ends inside a directory: is it whole?")
    out = []
    for base in range(0, size, SECTOR):
        o = base
        end = min(base + SECTOR, size)
        while o < end:
            n = data[o]
            if n == 0:
                break
            if n < 34 or o + n > end:
                raise JpImportError("a bad directory record at sector %d" % lba)
            ext = struct.unpack_from("<I", data, o + 2)[0]
            length = struct.unpack_from("<I", data, o + 10)[0]
            flags = data[o + 25]
            nlen = data[o + 32]
            name = data[o + 33 : o + 33 + nlen]
            o += n
            if name in (b"\0", b"\1"):
                continue
            text = name.decode("ascii", "replace")
            if ";" in text:
                text = text.split(";", 1)[0]
            out.append((text.rstrip("."), ext, length, bool(flags & 2)))
    return out


def find_in_iso(path, name=ELF_NAME):
    """(offset, size) of the file name in the ISO 9660 image at path,
    searched from the root, the top level first."""
    with open(path, "rb") as f:
        f.seek(PVD_SECTOR * SECTOR)
        pvd = f.read(SECTOR)
        if len(pvd) < SECTOR or pvd[0] != 1 or pvd[1:6] != b"CD001":
            raise JpImportError("%s: not an ISO 9660 disc image" % path)
        root = pvd[156 : 156 + 34]
        todo = [(struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0])]
        seen = set()
        while todo and len(seen) < MAX_DIRS:
            lba, size = todo.pop(0)
            if lba in seen:
                continue
            seen.add(lba)
            for text, ext, length, is_dir in _records(f, lba, size):
                if is_dir:
                    todo.append((ext, length))
                elif text.upper() == name.upper():
                    return ext * SECTOR, length
    raise JpImportError("%s: no %s on this disc; is it the JP release (SLPM-65124)?" % (path, name))


def read_elf(src):
    """The JP ELF's bytes from a disc image or from the file itself."""
    with open(src, "rb") as f:
        head = f.read(4)
    if head == b"\x7fELF":
        with open(src, "rb") as f:
            return f.read(JP_SIZE + 1)
    off, size = find_in_iso(src)
    if size != JP_SIZE:
        raise JpImportError(
            "%s on this disc is %d bytes, not %d: another release" % (ELF_NAME, size, JP_SIZE)
        )
    with open(src, "rb") as f:
        f.seek(off)
        data = f.read(size)
    if len(data) != size:
        raise JpImportError("the image ends inside %s: is it whole?" % ELF_NAME)
    return data


def check(data, want_sha=JP_SHA256, want_size=JP_SIZE):
    if len(data) != want_size:
        raise JpImportError(
            "%d bytes, not %d: not SLPM-65124's %s" % (len(data), want_size, ELF_NAME)
        )
    got = hashlib.sha256(data).hexdigest()
    if got != want_sha:
        raise JpImportError("sha256 %s, not %s: not SLPM-65124's %s" % (got, want_sha, ELF_NAME))


def import_elf(src, dest, want_sha=JP_SHA256, want_size=JP_SIZE):
    """Copy the checked ELF to dest/jp/SLPM_651.24; returns that path."""
    data = read_elf(src)
    check(data, want_sha, want_size)
    out_dir = os.path.join(dest, "jp")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, ELF_NAME)
    tmp = out + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", help="the JP disc image (.iso) or SLPM_651.24")
    ap.add_argument(
        "--dest",
        default=None,
        help="the folder that gets jp/SLPM_651.24 (default: the game's data folder)",
    )
    a = ap.parse_args(argv)
    default = a.dest is None
    if default:
        a.dest = data_dir()
    try:
        out = import_elf(a.source, a.dest)
    except (JpImportError, OSError) as e:
        print("am_jp_import: %s" % e, file=sys.stderr)
        return 1
    out = os.path.abspath(out)
    print("%s: checked (SLPM-65124) and copied" % out)
    if not default and os.path.abspath(a.dest) != os.path.abspath(
        os.path.join(HERE, "..", "game_files")
    ):
        print('set in config/config.toml under [mods]: "jp_handling.elf" = %s' % json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
