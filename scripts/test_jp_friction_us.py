#!/usr/bin/env python3
"""R3 on the courses the JP release never raced (openspec change
am-jp-handling, design D7, task 2.4): stages 0, 2, 5 and 6 (US Speed Way,
US Dirt Track, E.Tokyo Fine and its reverse) take the Xbox's own surface
rows and U.S. stage adjust under JP's tyre grip spec, so each keeps its
U.S. character (the user, 2026-12-03). Every other stage keeps JP's rows
and adjust.

The C port (src/jp_handling/jp_friction.c, through scripts/c/
jp_friction_us.c) runs on synthetic tables and random player states, and
is compared bit for bit with a float32 reference here: the JP routine's
steps (load, grip spec, the two wheels' mean surface, the stage adjust,
the 0x7EC factor, the 0x144 boost, the second 1.3, byte 0x128's scale
pair, the rear's fade-in) with the U.S. routine's surface column (+0x20
under the 0x7EC factor's flags, +0x18 otherwise). Python's float
arithmetic is double; each step's result rounded to float32 is the single
precision result, since a double holds more than twice float's mantissa.
Needs a C compiler only, no game file.

  uv run pytest scripts/test_jp_friction_us.py
"""

import os
import random
import shutil
import struct
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src", "jp_handling")
HARNESS = os.path.join(HERE, "c", "jp_friction_us.c")
CASES = 2000
US_ONLY = (0, 2, 5, 6)
STAGES = 20
# JP's adjust and rows, sentinels the U.S.-only stages must never read.
JP_ADJUST, JP_ROW = 7.0, 9.0


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def compiler():
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
    return cc if cc and shutil.which(cc.split()[0]) else None


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path_factory.mktemp("fcc_us") / "jp_friction_us")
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
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return exe


def tables(rng):
    spec = [f32(rng.uniform(0.8, 1.4)) for _ in range(4)]
    axle = [[f32(rng.uniform(0.7, 1.5)) for _ in range(2)] for _ in range(5)]
    return spec, axle


def case(rng):
    st = rng.choice(US_ONLY + tuple(rng.randrange(STAGES) for _ in range(2)))
    n = rng.randrange(1, 12) if st in US_ONLY else rng.randrange(4, 12)
    flag_a = rng.choice([0, 0, 1, 0xFF])
    flag_b = rng.choice([0, 0, 1])
    return dict(
        g=rng.randrange(4),
        row=rng.randrange(5),
        lf=f32(rng.uniform(100, 9000)),
        lr=f32(rng.uniform(100, 9000)),
        m=[rng.randrange(n if st in US_ONLY else 4) for _ in range(4)],
        a=flag_a,
        b=flag_b,
        f7ec=f32(rng.uniform(0.2, 2)),
        c144=rng.choice([0, 1]),
        f17c=rng.choice([f32(rng.uniform(0, 0.1)), f32(rng.uniform(0.1, 90)), f32(0.1)]),
        b138=rng.choice([0, 0, rng.randrange(61)]),
        i1ac=f32(rng.uniform(0, 5000)),
        i1b0=f32(rng.uniform(0, 5000)),
        st=st,
        n=n,
        g18=[f32(rng.uniform(0.4, 1.5)) for _ in range(n)],
        g20=[f32(rng.uniform(0.4, 1.5)) for _ in range(n)],
        adj=[f32(rng.uniform(0.85, 1.3)) for _ in range(4)],
    )


def reference(spec, axle, c):
    """The JP routine's steps in float32, the U.S. data on U.S.-only
    stages; (mode, grip at 0x1AC, grip at 0x1B0)."""
    us = c["st"] in US_ONLY
    flag = c["a"] != 0 or c["b"] != 0
    if us:
        rows = c["g20"] if flag else c["g18"]
        adjust = c["adj"][c["g"]]
    else:
        rows = [JP_ROW] * 16
        adjust = JP_ADJUST
    out = [c["i1ac"], c["i1b0"]]
    for rear in (0, 1):
        load = c["lr"] if rear else c["lf"]
        w = c["m"][2:] if rear else c["m"][:2]
        surf = f32(f32(rows[w[0]] + rows[w[1]]) / 2.0)
        v = f32(0.0 + load)
        v = f32(v * spec[c["g"]])
        v = f32(v * surf)
        v = f32(v * adjust)
        if flag:
            v = f32(v * c["f7ec"])
        if c["c144"]:
            v = f32(v * f32(1.3))
        v = f32(v * f32(1.3))
        out[rear] = v
        out[0] = f32(out[0] * axle[c["row"]][0])
        out[1] = f32(out[1] * axle[c["row"]][1])
        if rear and c["f17c"] > f32(0.1) and c["b138"] != 0:
            x = out[1]
            r = f32(f32(60 - c["b138"]) / 60.0)
            acc = f32(f32(0.3) * x)
            k = f32(f32(0.7) * r)
            out[1] = f32(acc + f32(x * k))
    return "%s %08x %08x" % ("us" if us else "jp", bits(out[0]), bits(out[1]))


def head(spec, axle):
    vals = spec + [v for pair in axle for v in pair] + [JP_ADJUST, JP_ROW]
    return " ".join("%x" % bits(v) for v in vals)


def line(c):
    fixed = "%d %d %x %x %d %d %d %d %d %d %x %d %x %d %x %x %d %d" % (
        c["g"],
        c["row"],
        bits(c["lf"]),
        bits(c["lr"]),
        *c["m"],
        c["a"],
        c["b"],
        bits(c["f7ec"]),
        c["c144"],
        bits(c["f17c"]),
        c["b138"],
        bits(c["i1ac"]),
        bits(c["i1b0"]),
        c["st"],
        c["n"],
    )
    extra = c["g18"] + c["g20"] + c["adj"]
    return fixed + " " + " ".join("%x" % bits(v) for v in extra)


def run(harness, spec, axle, cases):
    text = head(spec, axle) + "\n" + "\n".join(line(c) for c in cases) + "\n"
    p = subprocess.run([harness], input=text, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout.split("\n")[: len(cases)]


def test_us_only_courses_take_the_xbox_rows_and_adjust(harness):
    rng = random.Random(7)
    spec, axle = tables(rng)
    cases = [case(rng) for _ in range(CASES)]
    got = run(harness, spec, axle, cases)
    want = [reference(spec, axle, c) for c in cases]
    bad = [(i, w, g) for i, (w, g) in enumerate(zip(want, got)) if w != g]
    assert not bad, "%d of %d differ, first %s (case %s)" % (
        len(bad),
        CASES,
        bad[0],
        line(cases[bad[0][0]]),
    )
    modes = {c["st"]: g.split()[0] for c, g in zip(cases, got)}
    assert {s for s, m in modes.items() if m == "us"} == set(US_ONLY)


def test_every_grade_grips_the_same_on_a_us_only_course(harness):
    """JP's grip spec is flat and the U.S. adjust is flat on these courses,
    so the grade drops out (accepted by the user)."""
    rng = random.Random(11)
    spec, axle = tables(rng)
    spec = [f32(0.96)] * 4
    base = case(rng)
    base.update(st=5, a=0, b=0, adj=[f32(1.0)] * 4)
    cases = [dict(base, g=g) for g in range(4)]
    got = run(harness, spec, axle, cases)
    assert len(set(got)) == 1 and got[0].startswith("us ")


def test_the_xbox_count_bounds_a_us_only_course(harness):
    rng = random.Random(3)
    spec, axle = tables(rng)
    c = case(rng)
    six = [f32(0.5)] + [f32(0.6)] * 5
    c.update(st=2, n=6, m=[5, 5, 5, 5], g18=six, g20=six)
    over = dict(c, m=[6, 0, 0, 0])
    out = run(harness, spec, axle, [c, over])
    assert out[0].startswith("us ")
    assert out[1] == "notok"
