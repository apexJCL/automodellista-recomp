#!/usr/bin/env python3
"""Tests for scripts/am_jp_offsets.py and src/jp_handling/jp_player_map.h
(openspec change am-jp-handling, design D6).

- the pairing on two synthetic ELFs (no game bytes): a field that moved,
  one that did not, a rewritten routine left out, the overrides, the
  ambiguous mark, the sha256 refusal;
- every JPX(0x..) the ports name is in the header and not ambiguous, so a
  port reads no field the map could not place;
- the header holds offsets only (no game data);
- with the two PS2 ELFs at hand (AM_JP_ELF and AM_US_ELF, a developer's
  own), the committed header is the one the script makes.

  uv run pytest scripts/test_jp_offsets.py
"""

import glob
import os
import re
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

import am_jp_offsets as off  # noqa: E402

HEADER = os.path.join(ROOT, "src", "jp_handling", "jp_player_map.h")
PORTS = os.path.join(ROOT, "src", "jp_handling")

A0, V0, V1, SP = 4, 2, 3, 29


def lw(rt, base, imm):
    return (0x23 << 26) | (base << 21) | (rt << 16) | (imm & 0xFFFF)


def sw(rt, base, imm):
    return (0x2B << 26) | (base << 21) | (rt << 16) | (imm & 0xFFFF)


def addu(rd, rs, rt):
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x21


JR_RA = 0x03E00008
NOP = 0


def make_elf(path, funcs):
    """A 32-bit little-endian MIPS ELF: one .text section, a symbol table
    with one function symbol per {name: [word, ...]} entry."""
    text = b""
    syms = []
    base = 0x100000
    for name, words in funcs.items():
        syms.append((name, base + len(text), 4 * len(words)))
        text += struct.pack("<%dI" % len(words), *words)
    strtab = b"\0"
    symtab = bytes(16)
    for name, value, size in syms:
        symtab += struct.pack("<IIIBBH", len(strtab), value, size, 0x12, 0, 1)
        strtab += name.encode() + b"\0"
    shstr = b"\0.text\0.symtab\0.strtab\0.shstrtab\0"
    o_text = 0x34
    o_sym = o_text + len(text)
    o_str = o_sym + len(symtab)
    o_shs = o_str + len(strtab)
    o_sh = (o_shs + len(shstr) + 3) & ~3
    sh = [
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        (1, 1, 6, base, o_text, len(text), 0, 0, 4, 0),
        (7, 2, 0, 0, o_sym, len(symtab), 3, 1, 4, 16),
        (15, 3, 0, 0, o_str, len(strtab), 0, 0, 1, 0),
        (23, 3, 0, 0, o_shs, len(shstr), 0, 0, 1, 0),
    ]
    eh = bytearray(0x34)
    eh[0:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<HHI", eh, 0x10, 2, 8, 1)
    struct.pack_into("<I", eh, 0x20, o_sh)
    struct.pack_into("<HHHHHH", eh, 0x28, 0x34, 0, 0, 40, len(sh), 4)
    body = bytes(eh) + text + symtab + strtab + shstr
    body = body.ljust(o_sh, b"\0")
    for s in sh:
        body += struct.pack("<10I", *s)
    with open(path, "wb") as f:
        f.write(body)
    return path


def routine(car_id_off, speed_off=0x17C):
    """A routine as both builds have it, but for the car id's offset."""
    return [
        lw(V0, A0, car_id_off),
        lw(V1, A0, speed_off),
        addu(V0, V0, V1),
        sw(V0, A0, 0x150),
        lw(V1, SP, 0x10),  # a stack slot: no field
        JR_RA,
        NOP,
    ]


@pytest.fixture
def elfs(tmp_path):
    jp = {
        "car_move": routine(0x6F6),
        "accel": routine(0x6F6),
        # Rewritten between the builds: below MIN_RATIO, left out.
        "steering_func": [lw(V0, A0, 0x500 + 4 * i) for i in range(10)] + [JR_RA, NOP],
        "jp_only_routine": routine(0x6F6),
    }
    us = {
        "car_move": routine(0x706),
        "accel": routine(0x706),
        "steering_func": [addu(V0, V1, V0)] * 10 + [lw(V0, A0, 0x900), JR_RA, NOP],
    }
    return (
        make_elf(str(tmp_path / "jp.elf"), jp),
        make_elf(str(tmp_path / "us.elf"), us),
    )


def test_read_elf(elfs):
    jp = off.read_elf(elfs[0])
    assert set(jp) == {"car_move", "accel", "steering_func", "jp_only_routine"}
    assert jp["accel"] == routine(0x6F6)


def test_read_elf_refuses_another_file(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"MZ" + bytes(100))
    with pytest.raises(ValueError, match="not a 32-bit"):
        off.read_elf(str(p))


def test_pairs_moved_and_kept_fields(elfs):
    m = off.make_map(off.pair_offsets(off.read_elf(elfs[0]), off.read_elf(elfs[1])))
    assert m[0x6F6][:3] == (0x706, 2, 2)
    assert m[0x17C][:3] == (0x17C, 2, 2)
    assert m[0x150][:3] == (0x150, 2, 2)
    # steering_func was rewritten: its 0x500.. loads pair nothing.
    assert 0x500 not in m and 0x504 not in m
    # The stack slot names no field.
    assert 0x10 not in m or m[0x10][3]
    # The overrides are always there, with their reason.
    for jo, (xo, why) in off.OVERRIDES.items():
        assert m[jo] == (xo, 0, 0, why)


def test_render_marks_ambiguous():
    text = off.render({0x20: (0x20, 2, 5, ""), 0x24: (0x24, 4, 4, ""), 0x7EC: (0x89C, 0, 0, "x")})
    assert "#define JPX_0x20 0x20u /* 2/5 ambiguous */" in text
    assert "#define JPX_0x24 0x24u /* 4/4 */" in text
    assert "#define JPX_0x7EC 0x89Cu /* x */" in text


def test_main_checks_the_hashes(elfs, tmp_path, capsys):
    out = str(tmp_path / "map.h")
    assert off.main([elfs[0], elfs[1], "--out", out]) == 1
    assert "sha256" in capsys.readouterr().err
    assert not os.path.exists(out)
    assert off.main([elfs[0], elfs[1], "--out", out, "--any-elf"]) == 0
    with open(out) as f:
        text = f.read()
    assert "#define JPX_0x6F6 0x706u /* 2/2 */" in text


def header_map():
    m = {}
    with open(HEADER, encoding="utf-8") as f:
        for line in f:
            mm = re.match(r"#define JPX_0x([0-9A-F]+) 0x([0-9A-F]+)u /\* (.*) \*/$", line)
            if mm:
                m[int(mm[1], 16)] = (int(mm[2], 16), mm[3])
    return m


def test_header_is_offsets_only():
    allowed = re.compile(
        r"^(/\*.*|\s\*.*|\s\*/|#ifndef JP_PLAYER_MAP_H|#define JP_PLAYER_MAP_H|"
        r"#define JPX\(jp_off\) JPX_##jp_off|#define JPX_0x[0-9A-F]+ 0x[0-9A-F]+u /\* .* \*/|"
        r"#endif|)$"
    )
    with open(HEADER, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            assert allowed.match(line.rstrip("\n")), "line %d: %r" % (n, line)
    m = {}
    with open(HEADER, encoding="utf-8") as f:
        for line in f:
            mm = re.match(r"#define JPX_0x([0-9A-F]+) 0x([0-9A-F]+)u", line)
            if mm:
                m[int(mm[1], 16)] = (int(mm[2], 16), "")
    assert m, "no offsets"
    # MIPS immediates: a field offset is under 0x8000 (positive, 16 bits).
    assert all(jo < 0x8000 and x < 0x8000 for jo, (x, _) in m.items())


def test_the_ports_name_only_placed_offsets():
    m = header_map()
    used = {}
    for p in sorted(glob.glob(os.path.join(PORTS, "*.[ch]"))):
        if os.path.basename(p) == "jp_player_map.h":
            continue
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                for h in re.findall(r"\bJPX\(0x([0-9A-Fa-f]+)\)", line):
                    used.setdefault(int(h, 16), "%s:%d" % (os.path.basename(p), n))
    assert used, "no port names a field"
    missing = {"0x%X" % k: v for k, v in used.items() if k not in m}
    assert not missing, "not in jp_player_map.h: %s" % missing
    ambiguous = {"0x%X" % k: v for k, v in used.items() if m[k][1].endswith("ambiguous")}
    assert not ambiguous, "ambiguous in the map (add an override): %s" % ambiguous


def test_the_header_is_the_scripts():
    jp, us = os.environ.get("AM_JP_ELF"), os.environ.get("AM_US_ELF")
    if not (jp and us and os.path.exists(jp) and os.path.exists(us)):
        pytest.skip("set AM_JP_ELF and AM_US_ELF to your own PS2 ELFs")
    m = off.make_map(off.pair_offsets(off.read_elf(jp), off.read_elf(us)))
    with open(HEADER, encoding="utf-8") as f:
        assert f.read() == off.render(m)
