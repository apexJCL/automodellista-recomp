#!/usr/bin/env python3
"""The R3 port's unit vectors (openspec change am-jp-handling, design D5,
task 2.4): JP get_friction_circle (friction_circle_control for the front,
then the rear) run in scripts/jp_mips.py on random player states, and the
C port (src/jp_handling/jp_friction.c, through scripts/c/
jp_friction_vectors.c) on the same states, compared bit for bit at 0x1AC
and 0x1B0.

The states cover every branch the routine has: each tyre grade, each
stage and surface, each row of byte 0x128's scale pairs, the 0x7EC factor
on and off (bytes 0x6E1 and 0x70A), the 0x144 boost, the rear's fade-in
over byte 0x138 at rest, at the 0.1 threshold and moving. On the stages
where the Xbox has more floor types than JP's count (XBOX_SURFACES), the
surfaces run to the Xbox's count: the MIPS reads the rows after JP's, and
the port must read the same (jp_stage_surfaces, design D7).

The port runs on the bundled tables (src/jp_handling/jp_bundle.c, task
5.5). The MIPS needs the JP code, from the developer's own SLPM_651.24
(AM_JP_ELF), and a C compiler (cc, or CC): the vectors skip without them.
The compile (-Wall -Wextra -Werror) and the range checks run whenever a
compiler is there.

  AM_JP_ELF=/path/SLPM_651.24 uv run pytest scripts/test_jp_friction.py
"""

import os
import random
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

import jp_mips as mips  # noqa: E402

SRC = os.path.join(ROOT, "src", "jp_handling")
HARNESS = os.path.join(HERE, "c", "jp_friction_vectors.c")
CASES = 1000
# The JP build's stage byte: a pointer at gp+0x1EA4, its byte +0xC2.
GP_STAGE_PTR, STAGE_BYTE = 0x1EA4, 0xC2
PL, GL = 0x01000000, 0x01100000
# The Xbox's surface counts where they pass JP's (stgae_material_data at
# 0x32C698 in the XBE: counts only, no game bytes).
XBOX_SURFACES = {2: 6, 5: 6, 6: 6, 11: 5, 12: 5}


def compiler():
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
    return cc if cc and shutil.which(cc.split()[0]) else None


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path_factory.mktemp("fcc") / "jp_friction_vectors")
    cmd = cc.split() + [
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-ffp-contract=off",
        "-I",
        SRC,
        "-o",
        exe,
        HARNESS,
        os.path.join(SRC, "jp_friction.c"),
        os.path.join(SRC, "jp_tables.c"),
        os.path.join(SRC, "jp_bundle.c"),
        os.path.join(SRC, "jp_sha256.c"),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return exe


def test_the_port_compiles_alone(harness):
    assert os.path.exists(harness)


def jp_elf():
    p = os.environ.get("AM_JP_ELF")
    if not (p and os.path.exists(p)):
        pytest.skip("set AM_JP_ELF to your own SLPM_651.24")
    return p


def surfaces(elf):
    """Each stage's surface count, from stgae_material_data (16-byte rows,
    the count first), so the cases pick surfaces in range."""
    va, _size = elf.sym["stgae_material_data"]
    m = mips.Mem(elf)
    return [m.r(va + 16 * s, 4) for s in range(20)]


def case(rng, counts):
    f = mips.f2u
    st = rng.randrange(20)
    n = max(counts[st], XBOX_SURFACES.get(st, 0))
    return dict(
        g=rng.randrange(4),
        row=rng.randrange(5),
        lf=f(rng.uniform(100, 9000)),
        lr=f(rng.uniform(100, 9000)),
        m=[rng.randrange(n) for _ in range(4)],
        a=rng.choice([0, 0, 1, 0xFF]),
        b=rng.choice([0, 0, 1]),
        f7ec=f(rng.uniform(0.2, 2)),
        c144=rng.choice([0, 1]),
        f17c=rng.choice([f(rng.uniform(0, 0.1)), f(rng.uniform(0.1, 90)), f(0.1)]),
        b138=rng.choice([0, 0, rng.randrange(61)]),
        i1ac=f(rng.uniform(0, 5000)),
        i1b0=f(rng.uniform(0, 5000)),
        st=st,
        xn=n,
    )


def run_mips(elf, c):
    mem = mips.Mem(elf)
    gp = elf.sym["_gp"][0]
    mem.w(gp + GP_STAGE_PTR, GL, 4)
    mem.wb(GL + STAGE_BYTE, c["st"])
    mem.wb(PL + 0x5E1, c["g"])
    mem.wb(PL + 0x128, c["row"])
    mem.w(PL + 0x16C, c["lf"], 4)
    mem.w(PL + 0x170, c["lr"], 4)
    for off, v in zip((0x604, 0x61C, 0x634, 0x64C), c["m"]):
        mem.w(PL + off, v, 4)
    mem.wb(PL + 0x6E1, c["a"])
    mem.wb(PL + 0x70A, c["b"])
    mem.w(PL + 0x7EC, c["f7ec"], 4)
    mem.wb(PL + 0x144, c["c144"])
    mem.w(PL + 0x17C, c["f17c"], 4)
    mem.wb(PL + 0x138, c["b138"])
    mem.w(PL + 0x1AC, c["i1ac"], 4)
    mem.w(PL + 0x1B0, c["i1b0"], 4)
    mips.run(mem, elf.sym["get_friction_circle"][0], (PL, 0), gp=gp)
    return "%08x %08x" % (mem.r(PL + 0x1AC, 4), mem.r(PL + 0x1B0, 4))


def line(c):
    return "%d %d %x %x %d %d %d %d %d %d %x %d %x %d %x %x %d %d" % (
        c["g"],
        c["row"],
        c["lf"],
        c["lr"],
        *c["m"],
        c["a"],
        c["b"],
        c["f7ec"],
        c["c144"],
        c["f17c"],
        c["b138"],
        c["i1ac"],
        c["i1b0"],
        c["st"],
        c["xn"],
    )


def test_the_port_is_the_mips_bit_for_bit(harness):
    path = jp_elf()
    elf = mips.Elf(path)
    counts = surfaces(elf)
    rng = random.Random(1)
    cases = [case(rng, counts) for _ in range(CASES)]
    want = [run_mips(elf, c) for c in cases]
    p = subprocess.run(
        [harness], input="\n".join(map(line, cases)) + "\n", capture_output=True, text=True
    )
    assert p.returncode == 0, p.stderr
    got = p.stdout.split("\n")[:CASES]
    bad = [(i, w, g_) for i, (w, g_) in enumerate(zip(want, got)) if w != g_]
    assert not bad, "%d of %d differ, first %s (case %s)" % (
        len(bad),
        CASES,
        bad[0],
        line(cases[bad[0][0]]),
    )


def test_a_state_out_of_range_is_refused(harness):
    ok = "0 0 3f800000 3f800000 0 0 0 0 0 0 3f800000 0 0 0 0 0 0 0"
    cases = [
        ok,
        ok.replace("0 0 3f8", "4 0 3f8", 1),  # a tyre grade past the table
        ok.replace("0 0 3f8", "0 5 3f8", 1),  # byte 0x128 past its rows
        ok[: -len(" 0 0")] + " 20 0",  # a stage past the table
        "0 0 3f800000 3f800000 99 0 0 0 0 0 3f800000 0 0 0 0 0 0 99",  # a surface
        "0 0 3f800000 3f800000 4 0 0 0 0 0 3f800000 0 0 0 0 0 5 0",  # past JP's count
        "0 0 3f800000 3f800000 5 0 0 0 0 0 3f800000 0 0 0 0 0 5 6",  # the Xbox's six
    ]
    p = subprocess.run([harness], input="\n".join(cases) + "\n", capture_output=True, text=True)
    out = p.stdout.split("\n")
    assert out[0] != "notok"
    assert out[1:6] == ["notok"] * 5
    assert out[6] != "notok"
