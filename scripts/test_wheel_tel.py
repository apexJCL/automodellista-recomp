#!/usr/bin/env python3
"""Tests for the wheel telemetry harness: scripts/am_wheel_tel.py
on synthetic [WHEEL_TEL] lines (the format src/wheel_tel.c writes), the
reference force model's corners (docs/wheel-ffb-reference.md), the pad
route's grammar, and the trace's env rows.

  uv run pytest scripts/test_wheel_tel.py
"""

import io
import os
import re

import am_wheel_tel as wt
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


def line(f=100, **kw):
    v = dict(
        hold=0,
        rs="01,00,00,40,00",
        kind=0,
        mode=1,
        course=4,
        auto="0/0",
        slot=0,
        dev=1,
        padf="0000",
        padx=0,
        spd="80.000",
        rpm="5000.0",
        lim="8000",
        gear=3,
        thr=127,
        brk=0,
        steer="0.000/0.000",
        lock="20.000",
        slipf="0.00000",
        slipr="0.00000",
        beta="0.00000",
        yaw="0.00000",
        vel="0.0,0.0,22.2",
        latf="0.00",
        latr="0.00",
        gripf="100.00",
        gripr="100.00",
        loadf="600.00",
        loadr="500.00",
        surf="0,0,0,0",
        gnd="1,1,1,1",
        bump="0.000,0.000,0.000,0.000",
        hit=0,
        imp="0.000",
        vib="00",
        vibn=0,
        pos="1.0,2.0,3.0",
    )
    v.update(kw)
    return "noise [WHEEL_TEL] f=%d " % f + " ".join("%s=%s" % kv for kv in v.items()) + "\n"


def test_parse_line_expands_groups():
    r = wt.parse_line(line(f=7, steer="1.500/1.250", vib="93", vibn=5, surf="0,0,3,3"))
    assert r["f"] == 7
    assert (r["steer_l"], r["steer_r"]) == (1.5, 1.25)
    assert r["vib"] == 0x93 and r["vibn"] == 5
    assert (r["surf0"], r["surf2"]) == (0, 3)
    assert r["rs34"] == 0x40
    assert (r["vx"], r["vz"]) == (0.0, 22.2)
    assert r["auto_a"] == 0 and r["auto_b"] == 0


def test_parse_ignores_other_lines_and_bad_groups():
    assert wt.parse_line("[JP_TEL] f=1 spd=2\n") is None
    assert wt.parse_line(line(surf="0,0,0")) is None


def test_csv_round_trip(tmp_path):
    rows = wt.read_log([line(f=1), "other\n", line(f=2, spd="90.500")])
    p = tmp_path / "t.csv"
    with open(p, "w", newline="") as f:
        assert wt.write_csv(rows, f) == 2
    back = wt.read_csv(str(p))
    assert [r["f"] for r in back] == [1, 2]
    assert back[1]["spd"] == 90.5


def test_rumble_events_and_summary():
    rows = wt.read_log(
        [
            line(f=1),
            line(f=2, vib="b0", vibn=10),  # a wall hit, level 3
            line(f=3, vib="b0", vibn=9),
            line(f=4, vib="b2", vibn=9),  # ground level 2 joins it
            line(f=5, vib="00", vibn=0),
            line(f=6, vib="85", vibn=10, hit=1, imp="40.0"),  # a car hit
            line(f=7, mode=0),
        ]
    )
    ev = wt.rumble_events(rows)
    assert [(e[0], e[3], e[4]) for e in ev] == [(2, 3, 0), (4, 3, 2), (6, 0, 5)]
    out = io.StringIO()
    wt.summary(rows, out)
    s = out.getvalue()
    assert "held 1" in s and "car hit frames 1" in s and "rumble requests 3" in s


def test_airborne_needs_all_four_wheels_up():
    assert wt.airborne(wt.parse_line(line(gnd="0,0,0,0")))
    assert not wt.airborne(wt.parse_line(line(gnd="0,0,1,0")))


def test_model_us_corners():
    # Inside 12 degrees of steer plus slip: centred, strength 100.
    assert wt.model_us(5.0, 0.0, 30.0) == (0, 100)
    # Proportional: 255 / lock per degree, against the angle.
    assert wt.model_us(15.0, 0.0, 30.0) == (-127, 100)
    # Strongest at 20 degrees of front slip, back to 100 at 40.
    import math

    assert wt.model_us(0.0, math.radians(20.0), 30.0)[1] == 255
    assert wt.model_us(0.0, math.radians(39.99), 30.0)[1] in (100, 101)
    # Past 40: full centre the angle's way, strength 127.
    assert wt.model_us(-10.0, math.radians(-45.0), 30.0) == (-255, 127)
    # The angle is held to the lock.
    assert wt.model_us(80.0, 0.0, 30.0) == (-255, 100)


def test_model_jp_corners():
    # Inside the 30 dead band: the calibrated centre, 127 plus the speed's.
    assert wt.model_jp(10, 50.0) == (0, 127)
    assert wt.model_jp(0, 200.0) == (0, 227)
    # Past it the centre jumps half way, then full at 127.
    c, k = wt.model_jp(127, 60.0)
    assert c == -200 and k == 207
    c, k = wt.model_jp(-30, 60.0)
    assert c == 99 and k == 166


def test_model_rows_off_when_not_driving():
    rows = wt.read_log([line(f=1, auto="1/0", vib="83", vibn=4), line(f=2, vib="83", vibn=4)])
    m = wt.model_rows(rows)
    assert m[0]["ffb_on"] == 0 and m[0]["fx_level"] == 0
    assert m[1]["ffb_on"] == 1 and m[1]["fx_level"] == 3
    assert abs(m[1]["fx_mag"] - 63 / 127.0) < 1e-9


@pytest.mark.parametrize("name", ["am_wheel_lap.pad", "am_wheel_race.pad"])
def test_pad_route_grammar(name):
    """Every step of the route is f<flip>:<buttons>[:<hold>], buttons from
    the scripted pad's names or a stick axis at a value (pad_script.h)."""
    names = {"a", "b", "x", "y", "up", "down", "left", "right", "start", "back", "lt", "rt"}
    last = -1
    with open(os.path.join(HERE, name)) as f:
        for raw in f:
            t = raw.split("#", 1)[0].strip()
            if not t:
                continue
            m = re.fullmatch(r"f(\d+):([^:]+)(?::(\d+))?", t)
            assert m, t
            at = int(m.group(1))
            assert at > last, t
            last = at
            if m.group(2) == "@end":
                continue
            for b in m.group(2).split("+"):
                a = re.fullmatch(r"(lx|ly|rx|ry)=(-?\d+)", b)
                assert b in names or (a and -32768 <= int(a.group(2)) <= 32767), t


def test_env_rows():
    with open(os.path.join(ROOT, "src", "env", "recomp_env_game.h")) as f:
        assert '"wheel_tel"' in f.read()
    with open(os.path.join(ROOT, "docs", "env.md")) as f:
        assert "`wheel_tel`" in f.read()


# ---- the wheel_ffb and wheel_steer traces ----------


def ffb_line(f=100, **kw):
    v = dict(
        port=0,
        drv=1,
        spring="us",
        spd="80.00",
        steer="0.000",
        lock="20.000",
        slipf="0.00000",
        air=0,
        light="1.000",
        grip="1.000",
        tex=0,
        gate="1.000",
        force="0.0000",
        k="0.3922",
        centre="0.0000",
        damper="0.060",
        vib="0.000",
        hz="20.0",
        jolt="0.000",
        joltms=0,
        wheel="0.00",
        wsteer="0.0000",
        direct=1,
        can="f",
    )
    v.update(kw)
    return "[WHEEL_FFB] f=%d " % f + " ".join("%s=%s" % kv for kv in v.items()) + "\n"


def test_trace_lines_join_their_frame():
    # The mods' lines come before their frame's [WHEEL_TEL] line.
    log = [
        "[MOD wheel_steer] f=5 steer=0.2500 angle=67.50 padx=31 lock=20.000 game=-4.882"
        " out=-5.000\n",
        ffb_line(f=5, force="0.1200", spring="jp", can="b"),
        line(f=5),
        line(f=6),
    ]
    rows = wt.read_log(log)
    assert [r["f"] for r in rows] == [5, 6]
    assert rows[0]["ffb_force"] == 0.12 and rows[0]["ffb_spring"] == "jp"
    assert rows[0]["ffb_can"] == 0xB
    assert rows[0]["ws_padx"] == 31 and rows[0]["ws_out"] == -5.0
    assert "ffb_force" not in rows[1]
    # The [WHEEL_FFB] lines alone are rows too.
    alone = wt.read_log([ffb_line(f=1), ffb_line(f=2)])
    assert [r["f"] for r in alone] == [1, 2] and "spd" not in alone[0]


def test_check_passes_a_sane_run():
    log = []
    for f in range(1, 40):
        slip = -0.02 - 0.001 * f
        spd = 40.0 + 3 * f
        log.append(
            ffb_line(
                f=f,
                spd="%.2f" % spd,
                steer="2.000",
                slipf="%.5f" % slip,
                force="%.4f" % (-slip * spd / 50),
                k="%.4f" % (100 / 255.0),
            )
        )
        log.append(line(f=f, spd="%.3f" % spd, steer="2.000/2.000", slipf="%.5f" % slip))
    # A wall hit with its jolt, then the pause: the forces ease out.
    log.append(
        ffb_line(f=40, spd="60.00", slipf="0.03000", force="-0.1", jolt="-0.229", joltms=120)
    )
    log.append(line(f=40, spd="60.000", slipf="0.03000", vib="a2", vibn=9))
    log.append(ffb_line(f=41, drv=0, gate="0.933", force="0.0500", spring="us"))
    log.append(line(f=41, mode=0))
    log.append(ffb_line(f=42, drv=0, gate="0.000", force="0.0000"))
    log.append(line(f=42, mode=0))
    out = io.StringIO()
    assert wt.check(wt.read_log(log), out) == 0, out.getvalue()
    s = out.getvalue()
    assert "jolts 1, each on a wall level or a car hit: 1" in s


def test_check_fails_a_wrong_sign():
    log = []
    for f in range(1, 10):
        log.append(ffb_line(f=f, spd="90.00", slipf="-0.04000", force="-0.2000"))
        log.append(line(f=f, spd="90.000", slipf="-0.04000"))
    out = io.StringIO()
    assert wt.check(wt.read_log(log), out) >= 1
    assert "FAIL  force against the front slip" in out.getvalue()
