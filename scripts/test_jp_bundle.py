#!/usr/bin/env python3
"""Tests for scripts/am_jp_bundle.py and src/jp_handling/jp_bundle.c
(openspec change am-jp-handling, design D7, task 5.5).

- on a synthetic ELF (random tables, no game bytes): the script's tables
  are the ones src/jp_handling/jp_tables.c reads from the same file, bit
  for bit (the bundle it writes, compiled, against jp_tables_parse), the
  same file gives the same text, and a changed word is found;
- the script refuses a file that is not SLPM_651.24;
- the committed bundle names its source and that file's sha256;
- with the developer's own SLPM_651.24 (AM_JP_ELF): the committed bundle
  is the script's output (--check), and every word of it is what the
  mod's loader reads from the ELF. Skipped without it.

  uv run pytest scripts/test_jp_bundle.py
"""

import os
import random
import struct
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

import am_jp_bundle as bundle  # noqa: E402
from test_jp_friction import compiler  # noqa: E402

SRC = os.path.join(ROOT, "src", "jp_handling")
CHECK = os.path.join(HERE, "c", "jp_bundle_check.c")
COMMITTED = os.path.join(SRC, "jp_bundle.c")
BASE = 0x00390000
END = 0x00410000


class Synth:
    """A 32-bit little-endian ELF with one .data section from BASE to END
    and object symbols placed in it: the tables jp_tables.c reads, filled
    with random floats."""

    def __init__(self, rng):
        self.rng = rng
        self.data = bytearray(END - BASE)
        self.syms = []
        self.next = 0x003A0000

    def put(self, name, blob, va=None):
        if va is None:
            va, self.next = self.next, (self.next + len(blob) + 15) & ~15
        self.data[va - BASE : va - BASE + len(blob)] = blob
        self.syms.append((name, va, len(blob)))
        return va

    def floats(self, n, lo=0.0, hi=2.0):
        return struct.pack("<%df" % n, *[self.rng.uniform(lo, hi) for _ in range(n)])

    def build(self, fields):
        b = bundle
        self.put("tire_grip_spec", self.floats(b.GRADES))
        rows = [self.put("adj%d" % g, self.floats(b.STAGES)) for g in range(b.GRADES)]
        self.put("tire_stage_adjust_tbl", struct.pack("<4I", *rows))
        self.put("@610", self.floats(2 * b.AXLE_ROWS), va=b.AXLE_SCALE_VA)
        # The surfaces back to back, as in JP's .data: a floor type past a
        # stage's count reads the next stage's rows.
        mats, counts = [], []
        for _s in range(b.STAGES):
            n = self.rng.randrange(1, 12)
            counts.append(n)
            mats.append(self.put("mat%d" % _s, self.floats(10 * n, 0.0, 1.5)))
        self.put(
            "stgae_material_data",
            b"".join(struct.pack("<4I", n, 0, p, 0) for n, p in zip(counts, mats)),
        )
        self.put("tire_side_force_param", self.floats(2 * b.GRADES, 1, 20))
        self.put("@3059", self.floats(b.GEARS), va=b.ALPHA_GEAR_VA)
        for name in ("drive_friction_tbl", "drive_adjust_limit_param"):
            ps = [self.put("%s%d" % (name, g), self.floats(2 * b.AXLE_ROWS)) for g in range(4)]
            self.put(name, struct.pack("<4I", *ps))
        self.put("brake_pad_spec_tbl", self.floats(b.PADS))
        self.put("engine_spec_tbl", self.floats(b.ENGINES))
        self.put("cpu_spec_tbl", self.floats(b.CPU_SPECS))
        for name in b.STEER_TABLES:
            self.put(name, self.floats(2 * b.STEER_ROWS, -1, 40))
        self.put("tire_sat_spec", self.floats(b.GRADES))
        self.put("sus_eff_center_grav_tbl", self.floats(b.DAMPERS))
        tbl = [0] * b.CAR_IDS
        for car in sorted({c for c, _o in fields}):
            raw = bytes(self.rng.randrange(256) for _ in range(b.STATUS_SIZE))
            tbl[car] = self.put("car%d_status" % car, raw)
        self.put("car_status_tbl", struct.pack("<%dI" % b.CAR_IDS, *tbl))
        return self.elf()

    def elf(self):
        strtab = bytearray(b"\0")
        symtab = bytearray(16)
        for name, va, size in self.syms:
            symtab += struct.pack("<IIIBBH", len(strtab), va, size, 0x11, 0, 1)
            strtab += name.encode() + b"\0"
        data_off = 0x1000
        sym_off = data_off + len(self.data)
        str_off = sym_off + len(symtab)
        sh_off = (str_off + len(strtab) + 3) & ~3
        sh = [
            (0,) * 10,
            (0, 1, 3, BASE, data_off, len(self.data), 0, 0, 16, 0),  # .data
            (0, 2, 0, 0, sym_off, len(symtab), 3, 1, 4, 16),  # .symtab
            (0, 3, 0, 0, str_off, len(strtab), 0, 0, 1, 0),  # .strtab
        ]
        hdr = bytearray(52)
        hdr[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHI", hdr, 16, 2, 8, 1)
        struct.pack_into("<I", hdr, 0x20, sh_off)
        struct.pack_into("<HHHHHH", hdr, 0x28, 52, 0, 0, 40, len(sh), 0)
        out = bytearray(hdr) + bytes(data_off - len(hdr)) + self.data + symtab + strtab
        out += bytes(sh_off - len(out))
        for s in sh:
            out += struct.pack("<10I", *s)
        return bytes(out)


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    d = Synth(random.Random(55)).build(bundle.car_fields())
    path = tmp_path_factory.mktemp("bundle") / "synth.elf"
    path.write_bytes(d)
    return str(path)


def build_check(tmp, bundle_c):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = os.path.join(str(tmp), "jp_bundle_check")
    cmd = cc.split() + ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", SRC]
    cmd += ["-o", exe, CHECK, bundle_c, os.path.join(SRC, "jp_tables.c")]
    cmd += [os.path.join(SRC, "jp_sha256.c")]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return exe


def check(exe, *args):
    p = subprocess.run([exe, *args], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def test_the_bundle_is_what_the_loader_reads(synth, tmp_path):
    out = tmp_path / "jp_bundle.c"
    assert bundle.main([synth, "--any-elf", "--out", str(out)]) == 0
    exe = build_check(tmp_path, str(out))
    assert check(exe, "--any", synth) == "same"


def test_the_same_file_gives_the_same_text(synth, tmp_path):
    a = bundle.make(synth, any_elf=True)
    assert a == bundle.make(synth, any_elf=True)
    out = tmp_path / "b.c"
    out.write_text(a, newline="\n")
    assert bundle.main([synth, "--any-elf", "--out", str(out), "--check"]) == 0


def test_a_changed_word_is_found(synth, tmp_path):
    out = tmp_path / "jp_bundle.c"
    assert bundle.main([synth, "--any-elf", "--out", str(out)]) == 0
    exe = build_check(tmp_path, str(out))
    d = bytearray(open(synth, "rb").read())
    e = bundle.Elf(bytes(d))
    va, _n = e.sym("sus_eff_center_grav_tbl")
    d[0x1000 + va - BASE] ^= 1
    bad = tmp_path / "bad.elf"
    bad.write_bytes(bytes(d))
    assert check(exe, "--any", str(bad)) == "differ 1 sus_eff[0]"
    assert bundle.main([str(bad), "--any-elf", "--out", str(out), "--check"]) == 1


def test_another_file_is_refused(synth, tmp_path):
    assert bundle.main([synth, "--out", str(tmp_path / "x.c")]) == 2
    assert not (tmp_path / "x.c").exists()


def test_the_committed_bundle_names_its_source():
    with open(COMMITTED, encoding="utf-8") as f:
        text = f.read()
    assert "from SLPM_651.24," in text and "sha256 %s." % bundle.JP_SHA256 in text
    assert 'jp_bundled_sha256[] = "%s"' % bundle.JP_SHA256 in text


def own_elf():
    p = os.environ.get("AM_JP_ELF")
    if not p or not os.path.exists(p):
        pytest.skip("set AM_JP_ELF to your own SLPM_651.24")
    return p


def test_the_committed_bundle_is_the_scripts_output():
    assert bundle.main([own_elf(), "--check"]) == 0


def test_the_committed_bundle_is_the_elfs_tables(tmp_path):
    exe = build_check(tmp_path, COMMITTED)
    assert check(exe, own_elf()) == "same"
