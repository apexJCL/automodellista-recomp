#!/usr/bin/env python3
"""Tests for scripts/am_jp_import.py (openspec change am-jp-handling,
design D7) on a synthetic ISO 9660 image: no game bytes.

  uv run pytest scripts/test_jp_import.py
"""

import hashlib
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import am_jp_import as imp  # noqa: E402

SECTOR = imp.SECTOR
FAKE = b"\x7fELF" + bytes(range(256)) * 40  # stands in for the ELF


def both(n, fmt):
    """ISO 9660's both-endian field."""
    return struct.pack("<" + fmt, n) + struct.pack(">" + fmt, n)


def record(name, lba, size, is_dir):
    nb = name if isinstance(name, bytes) else name.encode("ascii")
    n = 33 + len(nb)
    n += n & 1
    r = bytearray(n)
    r[0] = n
    r[2:10] = both(lba, "I")
    r[10:18] = both(size, "I")
    r[25] = 2 if is_dir else 0
    r[28:32] = both(1, "H")
    r[32] = len(nb)
    r[33 : 33 + len(nb)] = nb
    return bytes(r)


def directory(self_lba, parent_lba, entries):
    """One sector: '.', '..', then (name, lba, size, is_dir) entries."""
    d = record(b"\0", self_lba, SECTOR, True) + record(b"\1", parent_lba, SECTOR, True)
    for e in entries:
        d += record(*e)
    assert len(d) <= SECTOR
    return d.ljust(SECTOR, b"\0")


def make_iso(path, top=(), sub=(), payload=FAKE):
    """Sectors: 16 the PVD, 17 the terminator, 20 the root, 21 a DATA
    subdirectory, 22 on the payload. top and sub name the payload's files
    in the root and in DATA."""
    nsec = (len(payload) + SECTOR - 1) // SECTOR
    root_entries = [("DATA", 21, SECTOR, True)] + [(n, 22, len(payload), False) for n in top]
    sub_entries = [(n, 22, len(payload), False) for n in sub]
    img = bytearray(SECTOR * (22 + nsec))
    pvd = bytearray(SECTOR)
    pvd[0] = 1
    pvd[1:6] = b"CD001"
    pvd[6] = 1
    pvd[156 : 156 + 34] = record(b"\0", 20, SECTOR, True)
    img[16 * SECTOR : 17 * SECTOR] = pvd
    img[17 * SECTOR : 17 * SECTOR + 6] = b"\xffCD001"
    img[20 * SECTOR : 21 * SECTOR] = directory(20, 20, root_entries)
    img[21 * SECTOR : 22 * SECTOR] = directory(21, 20, sub_entries)
    img[22 * SECTOR : 22 * SECTOR + len(payload)] = payload
    with open(path, "wb") as f:
        f.write(img)
    return path


def fake_sha(data=FAKE):
    return hashlib.sha256(data).hexdigest()


def test_finds_the_elf_at_the_top(tmp_path):
    iso = make_iso(str(tmp_path / "jp.iso"), top=["SYSTEM.CNF;1", "SLPM_651.24;1"])
    off, size = imp.find_in_iso(iso)
    assert (off, size) == (22 * SECTOR, len(FAKE))


def test_finds_it_in_a_subdirectory_and_any_case(tmp_path):
    iso = make_iso(str(tmp_path / "jp.iso"), sub=["slpm_651.24;1"])
    assert imp.find_in_iso(iso) == (22 * SECTOR, len(FAKE))


def test_imports_from_an_image(tmp_path):
    iso = make_iso(str(tmp_path / "jp.iso"), top=["SLPM_651.24;1"])
    imp_size = imp.JP_SIZE
    try:
        imp.JP_SIZE = len(FAKE)  # read_elf's size check
        out = imp.import_elf(iso, str(tmp_path / "dest"), fake_sha(), len(FAKE))
    finally:
        imp.JP_SIZE = imp_size
    assert out == str(tmp_path / "dest" / "jp" / "SLPM_651.24")
    with open(out, "rb") as f:
        assert f.read() == FAKE
    assert not os.path.exists(out + ".part")


def test_imports_the_file_itself(tmp_path):
    src = tmp_path / "SLPM_651.24"
    src.write_bytes(FAKE)
    out = imp.import_elf(str(src), str(tmp_path / "dest"), fake_sha(), len(FAKE))
    with open(out, "rb") as f:
        assert f.read() == FAKE


def test_refuses_another_release(tmp_path):
    iso = make_iso(str(tmp_path / "us.iso"), top=["SLUS_206.42;1"])
    with pytest.raises(imp.JpImportError, match="no SLPM_651.24"):
        imp.import_elf(iso, str(tmp_path / "dest"), fake_sha(), len(FAKE))
    assert not (tmp_path / "dest").exists()


def test_refuses_another_size_on_the_disc(tmp_path):
    iso = make_iso(str(tmp_path / "jp.iso"), top=["SLPM_651.24;1"])
    with pytest.raises(imp.JpImportError, match="another release"):
        imp.import_elf(iso, str(tmp_path / "dest"))
    assert not (tmp_path / "dest").exists()


def test_refuses_another_hash(tmp_path):
    src = tmp_path / "SLPM_651.24"
    src.write_bytes(FAKE)
    with pytest.raises(imp.JpImportError, match="sha256"):
        imp.import_elf(str(src), str(tmp_path / "dest"), "0" * 64, len(FAKE))
    assert not (tmp_path / "dest").exists()


def test_refuses_what_is_not_a_disc(tmp_path):
    src = tmp_path / "notes.txt"
    src.write_bytes(b"x" * (SECTOR * 20))
    with pytest.raises(imp.JpImportError, match="not an ISO 9660"):
        imp.find_in_iso(str(src))


def test_refuses_a_cut_image(tmp_path):
    iso = make_iso(str(tmp_path / "jp.iso"), top=["SLPM_651.24;1"])
    with open(iso, "r+b") as f:
        f.truncate(22 * SECTOR + 100)
    imp_size = imp.JP_SIZE
    try:
        imp.JP_SIZE = len(FAKE)
        with pytest.raises(imp.JpImportError, match="ends inside"):
            imp.import_elf(iso, str(tmp_path / "dest"), fake_sha(), len(FAKE))
    finally:
        imp.JP_SIZE = imp_size


def test_main_reports_a_failure(tmp_path, capsys):
    src = tmp_path / "SLPM_651.24"
    src.write_bytes(FAKE)
    assert imp.main([str(src), "--dest", str(tmp_path / "dest")]) == 1
    assert "not SLPM-65124" in capsys.readouterr().err


def test_the_known_release():
    # The mod checks the same file (src/jp_handling/jp_tables.h).
    src = os.path.join(HERE, "..", "src", "jp_handling", "jp_tables.h")
    with open(src, encoding="utf-8") as f:
        text = f.read()
    assert '#define JP_ELF_SHA256 "%s"' % imp.JP_SHA256 in text
    assert "#define JP_ELF_SIZE   %du" % imp.JP_SIZE in text


def test_the_default_is_the_games_data_folder():
    # As the toolkit picks it (kernel_path.c xbox_path_init), per title.
    j = os.path.join
    assert imp.data_dir({"RECOMP_HDD_DIR": "/x/hdd"}, windows=False) == "/x/hdd"
    assert imp.data_dir({"XDG_DATA_HOME": "/d", "HOME": "/h"}, windows=False) == j(
        "/d", "xboxrecomp", "4343000e"
    )
    assert imp.data_dir({"HOME": "/h"}, windows=False) == j(
        "/h", ".local", "share", "xboxrecomp", "4343000e"
    )
    assert imp.data_dir({"LOCALAPPDATA": "C:/L"}, windows=True) == j(
        "C:/L", "xboxrecomp", "4343000e"
    )


def test_the_title_id_is_the_games():
    with open(os.path.join(HERE, "..", "game.toml"), encoding="utf-8") as f:
        text = f.read()
    assert "title_id = 0x%s\n" % imp.TITLE_ID.upper() in text
