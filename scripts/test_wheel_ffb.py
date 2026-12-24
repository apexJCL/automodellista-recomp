#!/usr/bin/env python3
"""Tests for the wheel_ffb mod's force model.

- src/wheel_ffb_model.c, built with the host's C compiler (skips without
  one):
  - the U.S. and JP springs match the PS2 reference as
    scripts/am_wheel_tel.py states it (docs/wheel-ffb-reference.md);
  - the aligning torque: its sign against the front slip, its growth with
    speed and load, the light wheel past its peak;
  - the light wheel in the air and on low grip, the landing;
  - the effects from the game's rumble request (the PS2's magnitudes), the
    surface texture;
  - the jolts on a new wall level and a car hit, once each;
  - the gate: nothing before a race, eased in and out, nothing sent after;
- the mod's settings have env rows and docs, the defaults file lists them.

  uv run pytest scripts/test_wheel_ffb.py
"""

import math
import os
import re
import shutil
import subprocess

import am_wheel_tel as wt
import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC = os.path.join(ROOT, "src")
MODEL_C = os.path.join(SRC, "wheel_ffb_model.c")
MOD_C = os.path.join(SRC, "wheel_ffb_mod.c")
ENV_H = os.path.join(SRC, "env", "recomp_env_game.h")
ENV_MD = os.path.join(ROOT, "docs", "env.md")
DEFAULTS = os.path.join(ROOT, "packaging", "config.default.toml")

# The driver: "us steer slip lock", "jp pos speed", "sat slip", or a run:
# "cfg spring aligning road hits light" then "car k=v ..." lines, one step
# each, printing the frame.
DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "wheel_ffb_model.h"

static struct wffb_cfg cfg = { WFFB_SPRING_US, 0.5f, 1.0f, 1.0f, 1 };
static struct wffb_state st;

static void car_line(char *p)
{
    struct wffb_car c;
    struct wffb_out o;
    char *tok;

    memset(&c, 0, sizeof c);
    c.driving = 1;
    c.load_ratio = 1.0f;
    c.surf_grip = 1.0f;
    c.ground[0] = c.ground[1] = c.ground[2] = c.ground[3] = 1;
    c.direct = 1;
    for (tok = strtok(p, " \t\n"); tok; tok = strtok(NULL, " \t\n")) {
        char *eq = strchr(tok, '=');
        float v;
        if (!eq)
            continue;
        *eq = 0;
        v = strtof(eq + 1, NULL);
        if (!strcmp(tok, "drv")) c.driving = (int)v;
        else if (!strcmp(tok, "jp")) c.jp_race = (int)v;
        else if (!strcmp(tok, "spd")) c.speed_kmh = v;
        else if (!strcmp(tok, "steer")) c.steer_deg = v;
        else if (!strcmp(tok, "lock")) c.lock_deg = v;
        else if (!strcmp(tok, "slip")) c.slip_f_rad = v;
        else if (!strcmp(tok, "load")) c.load_ratio = v;
        else if (!strcmp(tok, "air")) c.ground[0] = c.ground[1] = c.ground[2] = c.ground[3] = v ? 0 : 1;
        else if (!strcmp(tok, "vib")) c.vib = (uint32_t)strtoul(eq + 1, NULL, 16);
        else if (!strcmp(tok, "vibn")) c.vib_frames = (uint32_t)v;
        else if (!strcmp(tok, "hit")) c.car_hit = (int)v;
        else if (!strcmp(tok, "imp")) c.impact = v;
        else if (!strcmp(tok, "srum")) c.surf_rumble = (int)v;
        else if (!strcmp(tok, "grip")) c.surf_grip = v;
        else if (!strcmp(tok, "d2s")) c.deg_to_steer = v;
        else if (!strcmp(tok, "ws")) c.wheel_steer = v;
        else if (!strcmp(tok, "direct")) c.direct = (int)v;
    }
    if (c.deg_to_steer == 0.0f && c.lock_deg > 0.0f)
        c.deg_to_steer = 1.0f / c.lock_deg;
    wffb_step(&cfg, &c, &st, &o);
    printf("%d %.6f %.6f %.6f %.6f %.6f %.2f %.6f %u %d\n", o.send, o.force, o.spring,
           o.spring_centre, o.damper, o.vibrate, o.vibrate_hz, o.jolt, o.jolt_ms, o.spring_kind);
}

int main(void)
{
    char line[1024];
    float a, b, c, ce, k;
    wffb_init(&st);
    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "us %f %f %f", &a, &b, &c) == 3) {
            wffb_us_spring(a, b, c, &ce, &k);
            printf("%.0f %.0f\n", ce, k);
        } else if (sscanf(line, "jp %f %f", &a, &b) == 2) {
            wffb_jp_spring(a, b, &ce, &k);
            printf("%.0f %.0f\n", ce, k);
        } else if (sscanf(line, "sat %f", &a) == 1) {
            printf("%.6f\n", wffb_sat_shape(a));
        } else if (!strncmp(line, "cfg ", 4)) {
            int sp, li;
            float al, ro, hi;
            if (sscanf(line + 4, "%d %f %f %f %d", &sp, &al, &ro, &hi, &li) == 5) {
                cfg.spring = sp; cfg.aligning = al; cfg.road = ro; cfg.hits = hi; cfg.lightness = li;
            }
        } else if (!strncmp(line, "reset", 5)) {
            wffb_init(&st);
        } else if (!strncmp(line, "car", 3)) {
            car_line(line + 3);
        }
    }
    return 0;
}
"""

AUTO, US, JP, OFF, US_PS2 = 0, 1, 2, 3, 4
FIELDS = ("send", "force", "spring", "centre", "damper", "vib", "hz", "jolt", "ms", "kind")


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        pytest.skip("no C compiler")
    d = tmp_path_factory.mktemp("wheel_ffb")
    src = d / "driver.c"
    exe = d / "driver"
    src.write_text(DRIVER)
    subprocess.run(
        [cc, "-std=c11", "-O1", "-Wall", "-ffp-contract=off", "-I", SRC, str(src), MODEL_C]
        + ["-o", str(exe), "-lm"],
        check=True,
    )

    def run(lines):
        out = subprocess.run(
            [str(exe)], input="\n".join(lines) + "\n", check=True, capture_output=True, text=True
        )
        return out.stdout.split("\n")[:-1]

    return run


def frames(model, lines):
    """Run a scenario; each car line's frame as a dict."""
    rows = []
    for text in model(lines):
        v = text.split()
        rows.append(
            {k: (int(x) if k in ("send", "ms", "kind") else float(x)) for k, x in zip(FIELDS, v)}
        )
    return rows


def cfg(spring=US, aligning=0.5, road=1.0, hits=1.0, light=1):
    return "cfg %d %g %g %g %d" % (spring, aligning, road, hits, light)


def car(**kw):
    return "car " + " ".join("%s=%s" % (k, v) for k, v in kw.items())


def settle(n=20, **kw):
    """n frames of one state: past the gate's ease in."""
    return [car(**kw)] * n


# ---- the PS2 springs ---------------------------------------------------


def test_us_spring_matches_reference(model):
    cases = []
    for steer in (-30.0, -14.0, -5.0, 0.0, 3.0, 12.5, 20.0, 31.0):
        for slip_deg in (-50.0, -41.0, -25.0, -13.0, -2.0, 0.0, 6.0, 19.0, 33.0, 45.0):
            for lock in (32.0, 18.0, 5.0):
                cases.append((steer, math.radians(slip_deg), lock))
    got = model(["us %r %r %r" % c for c in cases])
    for c, line in zip(cases, got):
        ce, k = (float(x) for x in line.split())
        rc, rk = wt.model_us(*c)
        # The reference is in double, the model in float: a truncation's
        # edge may land one unit apart.
        assert abs(ce - rc) <= 1 and abs(k - rk) <= 1, (c, ce, k, rc, rk)


def test_jp_spring_matches_reference(model):
    cases = [(p, s) for p in range(-127, 128, 9) for s in (0.0, 59.0, 80.0, 150.0, 220.0, 300.0)]
    got = model(["jp %r %r" % c for c in cases])
    for c, line in zip(cases, got):
        ce, k = (float(x) for x in line.split())
        rc, rk = wt.model_jp(*c)
        assert abs(ce - rc) <= 1 and abs(k - rk) <= 1, (c, ce, k, rc, rk)


# ---- the aligning torque -----------------------------------------------


def test_sat_shape(model):
    pts = [0, 2, 3.5, 7, 10, 14, 21, 30, 60, -7, -30]
    got = [float(x) for x in model(["sat %r" % p for p in pts])]
    s = dict(zip(pts, got))
    assert s[0] == 0.0
    assert 0 < s[2] < s[3.5] < s[7] == pytest.approx(1.0)
    assert s[7] > s[10] > s[14] > s[21]
    assert s[30] == s[60] == pytest.approx(0.25)
    assert s[-7] == -s[7] and s[-30] == -s[30]


def test_sat_pulls_against_the_slip(model):
    # A steady left turn: the front slip negative (the wheels point left of
    # where they travel): the rim pulls right, toward the centre. And the
    # mirror. With the spring off, the force is the torque alone.
    base = dict(spd=120, steer=4, lock=8)
    left = frames(model, [cfg(spring=OFF)] + settle(slip=math.radians(-4), **base))[-1]
    right = frames(
        model, ["reset", cfg(spring=OFF)] + settle(slip=math.radians(4), **{**base, "steer": -4})
    )[-1]
    assert left["force"] > 0.1
    assert right["force"] == pytest.approx(-left["force"])


def test_sat_grows_with_speed_and_load(model):
    out = []
    for spd, load in ((10, 1.0), (40, 1.0), (80, 1.0), (100, 1.0), (160, 1.0), (100, 1.3)):
        r = frames(
            model,
            ["reset", cfg(spring=OFF)] + settle(spd=spd, slip=math.radians(-5), load=load, lock=8),
        )[-1]
        out.append(r["force"])
    assert 0 < out[0] < out[1] < out[2] < out[3]
    assert out[4] == pytest.approx(out[3])  # full from 100 km/h
    assert out[5] == pytest.approx(out[3] * 1.3)


def test_front_slide_goes_light(model):
    # Past the torque's peak the rim goes light: a slide of 20 degrees pulls
    # less than one of 7.
    def f(deg):
        return frames(
            model, ["reset", cfg(spring=OFF)] + settle(spd=120, slip=math.radians(-deg), lock=8)
        )[-1]["force"]

    assert f(7) > f(14) > f(20) > 0


def test_aligning_gain(model):
    def f(gain):
        return frames(
            model,
            ["reset", cfg(spring=OFF, aligning=gain)] + settle(spd=120, slip=-0.08, lock=8),
        )[-1]["force"]

    assert f(0) == 0.0
    assert f(1.0) == pytest.approx(2 * f(0.5), abs=1e-5)


# ---- the spring on the rim ---------------------------------------------


def test_us_spring_on_the_rim(model):
    # At low speed, a wide lock: steer 20 left and slip -3 put the front
    # tyres' travel 17 degrees left, past the 12 degree band; in the game's
    # response the spring's centre sits at that fraction of the lock, left
    # (negative), as stiff as the slip says.
    r = frames(model, [cfg()] + settle(spd=30, steer=20, slip=math.radians(-3), lock=32))[-1]
    rc, rk = wt.model_us(20, math.radians(-3), 32)
    assert r["centre"] == pytest.approx(rc / 255.0, abs=0.01)
    assert r["centre"] < 0
    assert r["spring"] == pytest.approx(rk / 255.0, abs=0.005)
    # Straight, it is the plain centring, 100 of 255.
    s = frames(model, ["reset", cfg()] + settle(spd=100, lock=8))[-1]
    assert s["centre"] == 0.0 and s["spring"] == pytest.approx(100 / 255.0)
    assert s["kind"] == US


def test_us_spring_on_the_pad_path_centres_straight(model):
    # Without wheel_steer (the Wheel page's Pad mode, the mod off) the rim
    # reaches the car through the stick's dead zone and curve: the front
    # wheels' angle does not place the rim, so the spring centres straight,
    # as stiff as the slip says.
    state = dict(spd=30, steer=20, slip=math.radians(-3), lock=32)
    r = frames(model, [cfg()] + settle(**state, direct=0))[-1]
    rc, rk = wt.model_us(20, math.radians(-3), 32)
    assert rc != 0
    assert r["centre"] == 0.0
    assert r["spring"] == pytest.approx(rk / 255.0, abs=0.005)
    # And again on the wheel path, from the same state.
    d = frames(model, [car(**state, direct=1)] * 20)[-1]
    assert d["centre"] == pytest.approx(rc / 255.0, abs=0.01)


def test_us_slide_holds_the_plain_centring(model):
    # Past 40 degrees of front slip the PS2 pins the centre to the stop on
    # a's side at 127 (us_ps2, the binary as is). us keeps the plain
    # centring there, so a spin does not throw the rim to a lock.
    state = dict(spd=60, steer=10, slip=math.radians(-45), lock=32)
    rc, rk = wt.model_us(10, math.radians(-45), 32)
    assert (rc, rk) == (-255, 127)
    us = frames(model, [cfg(spring=US)] + settle(**state))[-1]
    assert us["centre"] == 0.0 and us["spring"] == pytest.approx(100 / 255.0)
    assert us["kind"] == US
    ps2 = frames(model, ["reset", cfg(spring=US_PS2)] + settle(**state))[-1]
    assert ps2["centre"] == pytest.approx(-1.0)
    assert ps2["spring"] == pytest.approx(127 / 255.0, abs=0.005)
    assert ps2["kind"] == US_PS2
    # Below the slide both agree with the PS2.
    mid = dict(spd=60, steer=10, slip=math.radians(-25), lock=32)
    a = frames(model, ["reset", cfg(spring=US)] + settle(**mid))[-1]
    b = frames(model, ["reset", cfg(spring=US_PS2)] + settle(**mid))[-1]
    assert a["centre"] == b["centre"] and a["spring"] == b["spring"]


def test_spring_choices_append_only():
    # setting() gives the choice's index, which is the model's enum: new
    # springs go at the end.
    mod = open(MOD_C).read()
    assert '{ "auto", "us", "jp", "off", "us_ps2", NULL }' in mod


def test_spring_centre_rate_limited(model):
    # The U.S. spring jumps at its 12 degree edge; the centre moves at most
    # 0.1 a frame.
    rows = frames(
        model,
        [cfg()]
        + settle(spd=30, lock=32)
        + [car(spd=30, steer=25, slip=math.radians(-1), lock=32)] * 12,
    )
    cs = [r["centre"] for r in rows]
    assert all(abs(b - a) <= 0.1 + 1e-6 for a, b in zip(cs, cs[1:]))
    assert cs[-1] == pytest.approx(wt.model_us(25, math.radians(-1), 32)[0] / 255.0, abs=0.01)


def test_fixed_ratio_puts_the_centre_on_the_rim(model):
    # With a 15:1 ratio on a 540 degree lock, a degree of the front wheels
    # is 15/270 of the steer: the same tyres' travel is further out on the
    # rim than in the game's response at a 32 degree lock... and held to it.
    r = frames(model, [cfg()] + settle(30, spd=30, steer=14, slip=0.0, lock=32, d2s=15.0 / 270))[-1]
    assert r["centre"] == pytest.approx(-14 * 15.0 / 270, abs=0.01)


def test_jp_spring_auto(model):
    # auto takes JP's spring in a JP race, from the wheel's own position.
    r = frames(model, [cfg(spring=AUTO)] + settle(30, spd=150, ws=0.6, lock=8, jp=1))[-1]
    rc, rk = wt.model_jp(0.6 * 127, 150)
    assert r["kind"] == JP
    assert r["centre"] == pytest.approx(rc / 254.0, abs=0.01)
    assert r["spring"] == pytest.approx(rk / 255.0, abs=0.005)
    u = frames(model, ["reset", cfg(spring=AUTO)] + settle(spd=150, lock=8, jp=0))[-1]
    assert u["kind"] == US


def test_jp_spring_stiffens_with_speed(model):
    ks = [
        frames(model, ["reset", cfg(spring=JP)] + settle(spd=s, lock=8))[-1]["spring"]
        for s in (40, 80, 140, 200)
    ]
    assert ks[0] < ks[1] < ks[2] < ks[3]


# ---- the light wheel ---------------------------------------------------


def test_airborne_goes_light_and_lands(model):
    on = dict(spd=150, slip=-0.06, lock=8)
    rows = frames(model, [cfg()] + settle(**on) + [car(air=1, **on)] * 12 + [car(**on)] * 3)
    ground, air = rows[19], rows[19 + 12]
    assert air["force"] == pytest.approx(ground["force"] * 0.2, rel=0.02)
    assert air["spring"] == pytest.approx(ground["spring"] * 0.2, rel=0.02)
    # The landing: a short buzz.
    assert rows[-3]["vib"] == pytest.approx(0.5) and rows[-3]["hz"] == 20.0
    # Off, the air changes nothing.
    rows = frames(model, ["reset", cfg(light=0)] + settle(**on) + [car(air=1, **on)] * 12)
    assert rows[-1]["force"] == pytest.approx(rows[19]["force"])


def test_low_grip_goes_light(model):
    on = dict(spd=150, slip=-0.06, lock=8)
    road = frames(model, [cfg()] + settle(**on))[-1]
    grass = frames(model, ["reset", cfg()] + settle(grip=0.6, **on))[-1]
    ice = frames(model, ["reset", cfg()] + settle(grip=0.1, **on))[-1]
    assert grass["force"] == pytest.approx(road["force"] * 0.6, rel=0.01)
    assert ice["force"] == pytest.approx(road["force"] * 0.4, rel=0.01)


# ---- effects -----------------------------------------------------------


@pytest.mark.parametrize("vib,level", [(0x81, 1), (0x82, 2), (0x87, 7), (0xA2, 2), (0xB3, 3)])
def test_rumble_request_is_the_ps2_sine(model, vib, level):
    r = frames(
        model, [cfg()] + settle(spd=100, lock=8) + [car(spd=100, lock=8, vib="%x" % vib, vibn=5)]
    )[-1]
    assert r["vib"] == pytest.approx((16 * level + 15) / 127.0, abs=1e-5)
    assert r["hz"] == 11.0
    # Its frames ran out: nothing.
    r = frames(model, ["reset", cfg()] + settle(spd=100, lock=8, vib="82", vibn=0))[-1]
    assert r["vib"] == 0.0


def test_road_gain_and_texture(model):
    r = frames(model, [cfg(road=0.5)] + settle(spd=100, lock=8, vib="84", vibn=5))[-1]
    assert r["vib"] == pytest.approx(0.5 * (16 * 4 + 15) / 127.0, abs=1e-5)
    # A rough surface under the front wheels, no request: the texture, by
    # the row's level and the speed.
    t = frames(model, ["reset", cfg()] + settle(spd=100, lock=8, srum=7))[-1]
    h = frames(model, ["reset", cfg()] + settle(spd=40, lock=8, srum=7))[-1]
    assert t["vib"] == pytest.approx(0.3) and t["hz"] == 20.0
    assert h["vib"] == pytest.approx(0.15)
    # In the air the surface is not felt.
    a = frames(model, ["reset", cfg()] + settle(spd=100, lock=8, srum=7, air=1))[-1]
    assert a["vib"] == 0.0


# ---- jolts -------------------------------------------------------------


def test_wall_hit_jolts_once(model):
    pre = dict(spd=104, slip=-0.02, lock=8)
    rows = frames(
        model,
        [cfg()]
        + settle(**pre)
        + [car(spd=62, slip=0.05, lock=8, vib="a2", vibn=9)]
        + [car(spd=62, slip=0.05, lock=8, vib="a2", vibn=8)] * 3,
    )
    hit = rows[20]
    assert hit["jolt"] != 0 and hit["ms"] == 120
    assert abs(hit["jolt"]) == pytest.approx(0.8 * 2 / 7.0, abs=1e-5)
    # The slip went up (the front pushed right): the jolt goes the way the
    # aligning torque does, left.
    assert hit["jolt"] < 0
    assert all(r["jolt"] == 0 for r in rows[21:])


def test_car_hit_jolts_by_size(model):
    def jolt(imp, hits=1.0):
        rows = frames(
            model,
            ["reset", cfg(hits=hits)]
            + settle(spd=120, slip=0.01, lock=8)
            + [car(spd=120, slip=-0.03, lock=8, hit=1, imp=imp)] * 3,
        )
        assert all(r["jolt"] == 0 for r in rows[21:])  # the rising edge only
        return rows[20]

    small, big, huge = jolt(20), jolt(60), jolt(1588)
    assert 0 < small["jolt"] < big["jolt"] == pytest.approx(0.8) == huge["jolt"]
    assert big["ms"] == 150
    assert jolt(0.5)["jolt"] == 0  # no rumble in the game either
    assert jolt(60, hits=0)["jolt"] == 0


# ---- the gate ----------------------------------------------------------


def test_nothing_before_a_race(model):
    rows = frames(model, [cfg()] + [car(drv=0)] * 5)
    assert all(r["send"] == 0 for r in rows)


def test_eases_in_and_out(model):
    on = dict(spd=120, slip=-0.06, lock=8, vib="84", vibn=50)
    rows = frames(model, [cfg()] + settle(20, **on) + [car(drv=0)] * 40)
    fs = [r["force"] for r in rows[:20]]
    assert 0 < fs[0] < fs[5] < fs[14] == pytest.approx(fs[19])
    # Paused: the game's forces leave within the gate, the vibration at
    # once, the spring goes to the plain centring; then nothing is sent and
    # the toolkit's own centring holds the wheel.
    off = rows[20:]
    assert all(r["vib"] == 0 for r in off)
    assert off[14]["force"] == 0.0
    assert off[29]["send"] == 1 and off[29]["spring"] == pytest.approx(100 / 255.0)
    assert off[29]["centre"] == 0.0
    assert all(r["send"] == 0 for r in off[31:])
    # Back in the race: eased in again, no jolt from the pause.
    back = frames(model, [car(**on)] * 3)
    assert back[0]["send"] == 1 and back[0]["jolt"] == 0
    assert 0 < back[0]["force"] < fs[19]


# ---- settings ----------------------------------------------------------


def test_settings_have_env_rows_and_docs():
    mod = open(MOD_C).read()
    env_h = open(ENV_H).read()
    env_md = open(ENV_MD).read()
    names = re.findall(r'"(RECOMP_AM_WHEEL_FFB[A-Z_]*)"', mod)
    assert sorted(names) == [
        "RECOMP_AM_WHEEL_FFB",
        "RECOMP_AM_WHEEL_FFB_ALIGNING",
        "RECOMP_AM_WHEEL_FFB_HITS",
        "RECOMP_AM_WHEEL_FFB_LIGHT",
        "RECOMP_AM_WHEEL_FFB_ROAD",
        "RECOMP_AM_WHEEL_FFB_SPRING",
    ]
    for n in names:
        assert f'"{n}"' in env_h, n
        assert f"`{n}`" in env_md, n
    assert "RENV_AM_WHEEL_FFB_TRACE" in mod and '"wheel_ffb"' in env_h
    assert "`wheel_ffb`" in env_md
    # The switch needs a restart: the claim is init-time, and an off mod
    # never claims, so the toolkit's default holds.
    sw = mod[mod.index("[SET_ENABLE]") :]
    assert "ENHANCE_LIVE_RESTART" in sw[: sw.index("},")]


def test_defaults():
    with open(DEFAULTS, "rb") as f:
        mods = tomllib.load(f)["mods"]
    assert mods["wheel_ffb.enable"] == "on"
    assert mods["wheel_ffb.spring"] == "auto"
    assert mods["wheel_ffb.aligning"] == 50
    assert mods["wheel_ffb.road"] == 100
    assert mods["wheel_ffb.hits"] == 100
    assert mods["wheel_ffb.lightness"] == "on"
