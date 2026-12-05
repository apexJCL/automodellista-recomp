#!/usr/bin/env python3
"""Tests for scripts/am_jp_car_fields.py and src/jp_handling/jp_car_fields.h
(openspec change am-jp-handling, design D7, task 2.3).

- the list on two synthetic ELFs (no game bytes): a changed word is listed,
  an equal one and +0x004 are not, a struct two car ids share is listed
  once at its first id, a car with no change is left out, and a table whose
  entries name other structs in the two builds is refused;
- the header holds car indices and offsets only, within the bounds
  jp_tables.h gives (JP_CAR_IDS, JP_CAR_WORDS) and inside a 912-byte struct;
- with the two PS2 ELFs at hand (AM_JP_ELF and AM_US_ELF, a developer's
  own), the committed header is the one the script makes.

  uv run pytest scripts/test_jp_car_fields.py
"""

import os
import re
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

import am_jp_car_fields as cf  # noqa: E402

HEADER = os.path.join(ROOT, "src", "jp_handling", "jp_car_fields.h")
TABLES_H = os.path.join(ROOT, "src", "jp_handling", "jp_tables.h")
BASE = 0x300000


def make_elf(path, objects):
    """A 32-bit little-endian ELF: one .data section holding the objects
    ({name: bytes}, in order) and a symbol table with one object symbol
    each. Returns {name: va}."""
    data, syms, va = b"", [], {}
    for name, body in objects.items():
        va[name] = BASE + len(data)
        syms.append((name, va[name], len(body)))
        data += body
    strtab = b"\0"
    symtab = bytes(16)
    for name, value, size in syms:
        symtab += struct.pack("<IIIBBH", len(strtab), value, size, 0x11, 0, 1)
        strtab += name.encode() + b"\0"
    shstr = b"\0.data\0.symtab\0.strtab\0.shstrtab\0"
    o_data = 0x34
    o_sym = o_data + len(data)
    o_str = o_sym + len(symtab)
    o_shs = o_str + len(strtab)
    o_sh = (o_shs + len(shstr) + 3) & ~3
    sh = [
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        (1, 1, 3, BASE, o_data, len(data), 0, 0, 4, 0),
        (7, 2, 0, 0, o_sym, len(symtab), 3, 1, 4, 16),
        (15, 3, 0, 0, o_str, len(strtab), 0, 0, 1, 0),
        (23, 3, 0, 0, o_shs, len(shstr), 0, 0, 1, 0),
    ]
    eh = bytearray(0x34)
    eh[0:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<HHI", eh, 0x10, 2, 8, 1)
    struct.pack_into("<I", eh, 0x20, o_sh)
    struct.pack_into("<HHHHHH", eh, 0x28, 0x34, 0, 0, 40, len(sh), 4)
    body = (bytes(eh) + data + symtab + strtab + shstr).ljust(o_sh, b"\0")
    for s in sh:
        body += struct.pack("<10I", *s)
    with open(path, "wb") as f:
        f.write(body)
    return va


def status(words):
    """A 912-byte status struct, zero but for {offset: word}."""
    b = bytearray(cf.STATUS_SIZE)
    for off, w in words.items():
        struct.pack_into("<I", b, off, w)
    return bytes(b)


def build(path, structs, order):
    """structs: {name: bytes}; order: the table's entries by name (None:
    a null entry). The table is placed after the structs, as the PS2
    builds place it, so its pointers are known when it is written."""
    va = make_elf(path, dict(structs, car_status_tbl=bytes(4 * len(order))))
    ptrs = [va[n] if n else 0 for n in order]
    tbl = struct.pack("<%dI" % len(ptrs), *ptrs)
    return make_elf(path, dict(structs, car_status_tbl=tbl))


@pytest.fixture
def pair(tmp_path):
    jp = {
        "toy_a_00_status": status({0x004: 1, 0x184: 7000, 0x1AC: 41, 0x1B0: 60}),
        "nis_a_00_status": status({0x184: 8000}),
        "maz_a_00_status": status({0x184: 9000}),
    }
    us = {
        # +0x004: U.S. flag bits, kept; +0x184 and +0x1B0 changed; +0x1AC equal.
        "toy_a_00_status": status({0x004: 3, 0x184: 7200, 0x1AC: 41}),
        "nis_a_00_status": status({0x184: 8000}),
        "maz_a_00_status": status({0x184: 9100}),
    }
    order = ["toy_a_00_status", None, "nis_a_00_status", "maz_a_00_status", "toy_a_00_status"]
    pj, pu = str(tmp_path / "jp.elf"), str(tmp_path / "us.elf")
    build(pj, jp, order)
    # The U.S. table may run longer (the Xbox-only cars come after).
    build(pu, us, order + [None])
    return pj, pu


def test_lists_the_changed_words(pair):
    jp, us = pair
    got = cf.car_fields(cf.read_objects(jp), cf.read_objects(us))
    assert got == [(0, "toy_a_00_status", [0x184, 0x1B0]), (3, "maz_a_00_status", [0x184])]


def test_refuses_a_table_that_names_other_structs(tmp_path):
    s = {"a_status": status({}), "b_status": status({})}
    pj, pu = str(tmp_path / "jp.elf"), str(tmp_path / "us.elf")
    build(pj, s, ["a_status", "b_status"])
    build(pu, s, ["b_status", "a_status"])
    with pytest.raises(ValueError, match=r"car_status_tbl\[0\]"):
        cf.car_fields(cf.read_objects(pj), cf.read_objects(pu))


def test_refuses_a_shorter_us_table(tmp_path):
    s = {"a_status": status({})}
    pj, pu = str(tmp_path / "jp.elf"), str(tmp_path / "us.elf")
    build(pj, s, ["a_status", "a_status"])
    build(pu, s, ["a_status"])
    with pytest.raises(ValueError, match="shorter"):
        cf.car_fields(cf.read_objects(pj), cf.read_objects(pu))


def test_main_writes_the_header(pair, tmp_path, capsys):
    jp, us = pair
    out = tmp_path / "h.h"
    assert cf.main([jp, us, "--out", str(out), "--any-elf"]) == 0
    text = out.read_text()
    assert "#define JP_CAR_FIELDS 3" in text
    assert "{ 0, 0x184 }, { 0, 0x1B0 }," in text
    assert "{ 3, 0x184 }," in text
    assert "2 cars, 3 words" in capsys.readouterr().out


def test_main_refuses_other_elfs(pair, tmp_path):
    jp, us = pair
    assert cf.main([jp, us, "--out", str(tmp_path / "h.h")]) == 1
    assert not (tmp_path / "h.h").exists()


def define(path, name):
    with open(path, encoding="utf-8") as f:
        m = re.search(r"#define %s +(\d+)" % name, f.read())
    assert m, name
    return int(m.group(1))


def test_the_header_holds_indices_and_offsets_only():
    with open(HEADER, encoding="utf-8") as f:
        text = f.read()
    body = text[text.index("= {") + 3 : text.index("};")]
    # Comments name the structs; everything else is {car, offset} pairs.
    rest = re.sub(r"/\* \w+_status \*/", "", body)
    pairs = re.findall(r"\{ (\d+), 0x([0-9A-F]{3}) \},", rest)
    assert re.sub(r"\{ \d+, 0x[0-9A-F]{3} \},", "", rest).strip() == ""
    assert len(pairs) == define(HEADER, "JP_CAR_FIELDS")
    assert len(pairs) <= define(TABLES_H, "JP_CAR_WORDS")
    ids = define(TABLES_H, "JP_CAR_IDS")
    seen = set()
    for car, off in pairs:
        car, off = int(car), int(off, 16)
        assert car < ids
        assert off % 4 == 0 and off + 4 <= cf.STATUS_SIZE and off not in cf.KEEP
        assert (car, off) not in seen
        seen.add((car, off))


def test_the_header_is_the_scripts():
    jp, us = os.environ.get("AM_JP_ELF"), os.environ.get("AM_US_ELF")
    if not (jp and us and os.path.exists(jp) and os.path.exists(us)):
        pytest.skip("set AM_JP_ELF and AM_US_ELF to your own PS2 ELFs")
    fields = cf.car_fields(cf.read_objects(jp), cf.read_objects(us))
    with open(HEADER, encoding="utf-8") as f:
        assert f.read() == cf.render(fields)
