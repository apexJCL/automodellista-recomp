#!/usr/bin/env python3
"""The Xbox controller as the JP steering reads it (openspec change
am-jp-handling, design D3 "R6, the steering"; the M3 review): the mod
decodes the Xbox's stick, d-pad and wheel (jp_steer_decode,
src/jp_handling/jp_steer.c, through scripts/c/jp_steer_input.c) into what
JP's steering_func asks for. The unit vectors of test_jp_dynamics.py
start from that decode; this checks the decode itself.

The reference is the Xbox's own steering_func (sub_000D0BD0, the lifted
code in src/recomp/gen), its controller read step by step in float32:

  - a wheel (the slot's device 4): the wheels' target -(pos / 127) x lock;
  - the d-pad (bits 4 and 8): a step of +2.2857 a frame, -2.2857 for 8;
  - the stick: x = |cos(angle)| x mag; past the dead zone (32, 0 when the
    pad's own device is 4) the target is (x - 32) / (127 - 32) x lock,
    times -1 when cos(angle) > 0.

The decode passes when JP's steering_func, given it, steers to the
Xbox's target at the same lock, bit for bit (analog: frac x lock, negated
for neg; a wheel: frac x -lock), and its d-pad step has the Xbox's sign.
So the stick's read is linear in its magnitude past the dead zone and
the signs are the Xbox's: the d-pad's right, the stick at angle 0 and a
wheel turned to positive all steer negative.

JP mode reads the stick on the PS2's curve instead (the user, 2026-12-04,
task 4.4): the raw axis (the game's copy of sThumbLX) scaled onto the PS2
stick's range, |raw| x 127 / 32767 as PCSX2 maps a host axis (a half
throw is the PS2's 191, a tilt of 63), then JP's steering_func's read of
the PS2 stick (scripts/c/jp_dynamics_vectors.c, pad_ps2): past 40, over
87. The raw axis counts when the Xbox's own read of it (sub_000F98D0: over
32767.5, past 0.24 over 0.76, x 127.5, truncated) is the pad's x; else
the tilt comes back from the pad's x. The d-pad and the wheel keep the
Xbox's read. Needs a C compiler only, no game file.

  uv run pytest scripts/test_jp_steer_input.py
"""

import math
import os
import random
import struct
import subprocess

import pytest
from test_jp_friction_us import bits, compiler, f32

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src", "jp_handling")
HARNESS = os.path.join(HERE, "c", "jp_steer_input.c")
CASES = 2000
FULL = 127.0  # the Xbox's 0x3007D8
DEAD = 32.0
WHEEL_DEV = 4
NONE, DIGITAL, ANALOG, WHEEL = range(4)
XBOX_PAD_STEP = f32(2.2857143878936768)  # 0x40124925


@pytest.fixture(scope="module")
def decode(tmp_path_factory):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path_factory.mktemp("steer_in") / "jp_steer_input")
    cmd = cc.split() + ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ffp-contract=off"]
    cmd += ["-I", SRC, "-o", exe, HARNESS, os.path.join(SRC, "jp_steer.c"), "-lm"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr

    def run(cases, full=False):
        lines = [
            "%d %x %x %d %d %d %08x %08x %d %d %d %d %r %r %r"
            % (
                c["wheel"],
                c["dev"],
                c["buttons"],
                c["pos"],
                c["pad_y"],
                c["mag"],
                bits(c["angle"]),
                bits(FULL),
                c["curve"],
                c["has_raw"],
                c["raw"],
                c["raw_y"],
                float(c["dead"]),
                float(c["expo"]),
                float(c["lock"]),
            )
            for c in cases
        ]
        out = subprocess.run(
            [exe], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True
        ).stdout.split("\n")
        res = []
        for line in out[: len(cases)]:
            kind, neg, frac, tilt, from_raw, dead, lock = line.split()
            r = (int(kind), int(neg), struct_f(frac))
            if full == "stick":
                r += (int(dead), int(lock))
            elif full:
                r += (int(tilt), int(from_raw))
            res.append(r)
        return res

    return run


def struct_f(h):
    return struct.unpack("<f", struct.pack("<I", int(h, 16)))[0]


def case(
    wheel=0,
    dev=1,
    buttons=0,
    pos=0,
    pad_y=0,
    mag=0,
    angle=0.0,
    curve=0,
    has_raw=0,
    raw=0,
    raw_y=0,
    dead=31,
    expo=1.0,
    lock=100,
):
    return dict(
        wheel=wheel,
        dev=dev,
        buttons=buttons,
        pos=pos,
        pad_y=pad_y,
        mag=mag,
        angle=f32(angle),
        curve=curve,
        has_raw=has_raw,
        raw=raw,
        raw_y=raw_y,
        dead=dead,
        expo=expo,
        lock=lock,
    )


def xbox_target(c, lock):
    """The Xbox steering_func's read: ("set", target) or ("step", step) or
    None (nothing pressed)."""
    if c["wheel"]:
        v = f32(f32(c["pos"]) / FULL)
        return ("set", -f32(v * lock))
    if c["buttons"] & 0xC:
        return ("step", -XBOX_PAD_STEP if c["buttons"] & 8 else XBOX_PAD_STEP)
    dz = 0.0 if c["dev"] == WHEEL_DEV else DEAD
    cs = f32(math.cos(c["angle"]))
    x = f32(abs(cs) * f32(c["mag"]))
    if not x > dz:
        return None
    v = f32(f32(x - dz) / f32(FULL - dz))
    v = f32(v * lock)
    if cs > 0.0:
        v = -v
    return ("set", v)


def jp_target(d, lock):
    """What JP's steering_func (jp_steering) does with the decode, before
    its clamp to the lock."""
    kind, neg, frac = d
    if kind == WHEEL:
        return ("set", f32(frac * -lock))
    if kind == DIGITAL:
        return ("step", -1.0 if neg else 1.0)
    if kind == ANALOG:
        v = f32(frac * lock)
        return ("set", -v if neg else v)
    return None


def agree(x, j):
    if x is None or j is None:
        return x is j
    if x[0] != j[0]:
        return False
    if x[0] == "step":  # JP's own step size, the Xbox's sign
        return (x[1] < 0) == (j[1] < 0)
    return bits(x[1]) == bits(j[1])


def test_full_stick_and_signs(decode):
    right, left, up, centre, pad_right, pad_left = decode(
        [
            case(mag=127, angle=0.0),
            case(mag=127, angle=math.pi),
            case(mag=127, angle=math.pi / 2),
            case(),
            case(buttons=8),
            case(buttons=4),
        ]
    )
    assert right == (ANALOG, 1, 1.0)
    assert left == (ANALOG, 0, 1.0)
    assert up[0] == NONE and centre[0] == NONE
    # The stick right steers as the d-pad's right does, and left as left.
    assert pad_right[:2] == (DIGITAL, 1) and pad_left[:2] == (DIGITAL, 0)
    assert right[1] == pad_right[1] and left[1] == pad_left[1]


def test_stick_linear_past_dead_zone(decode):
    mags = list(range(0, 128))
    res = decode([case(mag=m, angle=0.0) for m in mags])
    for m, (kind, neg, frac) in zip(mags, res):
        if m <= DEAD:
            assert kind == NONE, m
        else:
            assert kind == ANALOG and neg == 1, m
            assert frac == f32(f32(m - DEAD) / (FULL - DEAD)), m
    fr = [r[2] for r in res if r[0] == ANALOG]
    steps = {round(b - a, 6) for a, b in zip(fr, fr[1:])}
    assert steps == {round(1.0 / (FULL - DEAD), 6)}


def test_stick_on_a_diagonal_reads_its_x(decode):
    # 45 degrees: x = mag x cos 45; at full tilt, (89.8 - 32) / 95.
    (d,) = decode([case(mag=127, angle=math.pi / 4)])
    x = f32(f32(math.cos(f32(math.pi / 4))) * 127.0)
    assert d == (ANALOG, 1, f32(f32(x - DEAD) / (FULL - DEAD)))


def test_wheel_linear_and_overrides(decode):
    res = decode(
        [
            case(wheel=1, dev=WHEEL_DEV, pos=127),
            case(wheel=1, dev=WHEEL_DEV, pos=-127),
            case(wheel=1, dev=WHEEL_DEV, pos=40, buttons=8, mag=127),
            case(wheel=1, dev=WHEEL_DEV, pos=0),
        ]
    )
    assert res[0] == (WHEEL, 0, 1.0)
    assert res[1] == (WHEEL, 0, -1.0)
    assert res[2] == (WHEEL, 0, f32(40 / 127.0))
    assert res[3] == (WHEEL, 0, 0.0)
    assert jp_target(res[0], 30.0) == ("set", -30.0)


def test_dpad_over_stick(decode):
    (d,) = decode([case(buttons=4, mag=127, angle=0.0)])
    assert d[:2] == (DIGITAL, 0)


def test_pad_device_wheel_has_no_dead_zone(decode):
    # The slot is not a wheel, but the pad's own device says one: the
    # Xbox reads the stick with no dead zone.
    (d,) = decode([case(dev=WHEEL_DEV, mag=10, angle=math.pi)])
    assert d == (ANALOG, 0, f32(10.0 / FULL))


def test_random_against_xbox(decode):
    rnd = random.Random(1323)
    cases = []
    for _ in range(CASES):
        w = rnd.random() < 0.15
        cases.append(
            case(
                wheel=int(w),
                dev=WHEEL_DEV if w or rnd.random() < 0.1 else rnd.choice((1, 2, 3)),
                buttons=rnd.choice((0, 0, 0, 0, 4, 8, 12, 1, 0x10)),
                pos=rnd.randint(-127, 127),
                mag=rnd.randint(0, 127),
                angle=rnd.uniform(-math.pi, math.pi),
            )
        )
    res = decode(cases)
    for c, d in zip(cases, res):
        lock = f32(rnd.uniform(3.0, 34.0))
        x, j = xbox_target(c, lock), jp_target(d, lock)
        assert agree(x, j), (c, d, x, j)


# ---- JP mode: the PS2 stick's curve (task 4.4) ----------------------------

PS2_DEAD, PS2_SPAN = 40, 87


def xbox_stick_x(raw):
    """The Xbox's pad layer (sub_000F98D0, then x 127.5 and _ftol in
    sub_00123340), each x87 step stored as a float."""
    r = f32((raw + 0.5) / 32767.5)
    f = f32((abs(r) - f32(0.24)) / f32(0.76))
    if not f > 0.0:
        return 0
    if r < 0.0:
        f = -f
    return int(f * 127.5)


def ps2_tilt(raw):
    """A host axis on the PS2 byte (PCSX2: 0x80 + axis x 127 / 32767), less
    0x80, as JP's pad read takes it."""
    return min(abs(raw) * 127 // 32767, 127)


def ps2_read(tilt, right):
    """JP's steering_func on a PS2 stick (pad_ps2 in jp_dynamics_vectors.c)."""
    if tilt <= PS2_DEAD:
        return (NONE, 0, 0.0)
    return (ANALOG, int(right), f32(f32(tilt - PS2_DEAD) / PS2_SPAN))


def jp_stick(raw, pos=None, has_raw=1, **kw):
    return case(
        curve=1, has_raw=has_raw, raw=raw, pos=xbox_stick_x(raw) if pos is None else pos, **kw
    )


def test_ps2_curve_half_and_full_throw(decode):
    # The release-prep stick step (design D10): a half throw is the PS2's
    # 191 (tilt 63), 0.264 of the lock; the Xbox's own curve gives it 0.116.
    half, full, left, xbox_half = decode(
        [
            jp_stick(16384, mag=43),
            jp_stick(32767, mag=127),
            jp_stick(-32768, mag=127, angle=math.pi),
            case(pos=43, mag=43, angle=0.0),
        ],
        full=True,
    )
    assert xbox_stick_x(16384) == 43
    assert half == (ANALOG, 1, f32(23 / 87.0), 63, 1)
    assert abs(half[2] - 0.2644) < 1e-4
    assert full == (ANALOG, 1, 1.0, 127, 1)
    assert left == (ANALOG, 0, 1.0, 127, 1)
    assert abs(xbox_half[2] - 0.116) < 1e-3 and xbox_half[3:] == (-1, 0)


def test_ps2_curve_sweep_from_raw(decode):
    raws = list(range(-32768, 32768, 61)) + [32767, -1, 0, 1]
    res = decode([jp_stick(r) for r in raws], full=True)
    for r, (kind, neg, frac, tilt, from_raw) in zip(raws, res):
        assert from_raw == 1, r
        assert tilt == ps2_tilt(r), r
        assert (kind, neg, frac) == ps2_read(tilt, r > 0), r


def test_ps2_curve_inside_xbox_dead_zone(decode):
    # The Xbox clears the pad's x below a magnitude of 32 (sub_000ACD97);
    # the PS2 steers from a tilt of 41 there. raw 12000: Xbox x 21, PS2 46.
    (d,) = decode([jp_stick(12000, pos=0)], full=True)
    assert 0 < xbox_stick_x(12000) < 32
    assert d == (ANALOG, 1, f32(6 / 87.0), 46, 1)


def test_ps2_curve_from_pad_x(decode):
    # No raw axis, or one the pad's x did not come from (an input the game
    # fed the pad itself): the tilt comes back from the x, within a step of
    # the raw axis's own.
    raws = [r for r in range(-32768, 32768, 97) if abs(xbox_stick_x(r)) >= 1]
    res = decode([jp_stick(0, pos=xbox_stick_x(r), has_raw=0) for r in raws], full=True)
    for r, (kind, neg, frac, tilt, from_raw) in zip(raws, res):
        assert from_raw == 0, r
        assert abs(tilt - ps2_tilt(r)) <= 1, r
        assert (kind, neg, frac) == ps2_read(tilt, r > 0), r
    # A raw axis at rest under a pad at x 100 (a fed input), and one two
    # steps off the pad's x, are not what the pad came from.
    other, near = decode([jp_stick(0, pos=100), jp_stick(16384, pos=45)], full=True)
    t = int(min(f32(0.24) + f32(0.76) * f32(100.5 / 127.5), 1.0) * 127)
    assert t == 106
    assert other == ps2_read(t, True) + (t, 0)
    assert near[4] == 0


def test_ps2_curve_keeps_dpad_and_wheel(decode):
    rnd = random.Random(4404)
    cases = []
    for _ in range(500):
        w = rnd.random() < 0.4
        c = dict(
            wheel=int(w),
            dev=WHEEL_DEV if w else rnd.choice((1, 2, 3)),
            buttons=rnd.choice((4, 8, 12)) if not w else rnd.choice((0, 4, 8)),
            pos=rnd.randint(-127, 127),
            mag=rnd.randint(0, 127),
            angle=rnd.uniform(-math.pi, math.pi),
            has_raw=1,
            raw=rnd.randint(-32768, 32767),
        )
        cases += [case(curve=0, **c), case(curve=1, **c)]
    res = decode(cases, full=True)
    for xb, ps in zip(res[0::2], res[1::2]):
        assert xb == ps
    # A pad whose own device says wheel keeps the Xbox's read too.
    (d,) = decode([jp_stick(16384, dev=WHEEL_DEV, mag=10, angle=math.pi)])
    assert d == (ANALOG, 0, f32(10.0 / FULL))


# ---- The stick's settings (task 4.5) and its whole tilt (the M4 review) ---

XBOX, PS2, CUSTOM = range(3)
TWO_PI = struct_f("40c90fdb")


def chop(d):
    """A float op on the EE (and PCSX2's EE): the exact result cut to
    float32, toward zero."""
    f = f32(d)
    if abs(f) > abs(d):
        f = struct.unpack("<f", struct.pack("<I", bits(f) - 1))[0]
    return f


def ps2_axis(raw):
    t = ps2_tilt(raw)
    return -t if raw < 0 else t


def ps2_stick(x, up):
    """JP's update_pad_stick_dir (0x134EF0) on the PS2 stick's x and up:
    the magnitude, held to 127, and whether steering_func steers right (its
    angle in whole degrees below 91 or from 270)."""
    mag = min(int(math.sqrt(float(x * x) + float(up * up))), 127)
    r = f32(math.atan2(up, x))
    if r < 0.0:
        r = chop(r + TWO_PI)
    r = chop(r / TWO_PI)
    deg = int(chop(360.0 * r))
    return mag, deg < 91 or deg >= 270


def stick(raw, raw_y=0, curve=PS2, **kw):
    """The stick at raw x and y, the pad's x and y the Xbox's own reads of
    them (sub_001231D0 takes the y by -127.5: down positive)."""
    kw.setdefault("pos", xbox_stick_x(raw))
    kw.setdefault("pad_y", -xbox_stick_x(raw_y))
    return case(curve=curve, has_raw=1, raw=raw, raw_y=raw_y, **kw)


def custom_read(tilt, right, dead, lock, expo):
    if tilt <= dead:
        return (NONE, 0, 0.0)
    f = 1.0 if tilt >= lock else f32(f32(tilt - dead) / f32(lock - dead))
    if expo != 1.0:
        f = f32(math.pow(f, f32(expo)))
    return (ANALOG, int(right), f)


def test_stick_settings_to_tilts(decode):
    # Percent of the stick's tilt up to the PS2 stick's next step: 31 is
    # the PS2's 40, 100 its 127; the full lock stays past the dead zone.
    want = {
        (PS2, 0, 1.0, 50): (40, 127),
        (XBOX, 0, 1.0, 50): (40, 127),
        (CUSTOM, 31, 1.0, 100): (40, 127),
        (CUSTOM, 10, 1.0, 100): (13, 127),
        (CUSTOM, 0, 1.0, 100): (0, 127),
        (CUSTOM, 50, 1.0, 50): (64, 65),
        (CUSTOM, 80, 1.0, 20): (64, 65),
        (CUSTOM, -5, 1.0, 140): (0, 127),
        (CUSTOM, 9.6, 1.0, 79.5): (13, 102),
    }
    res = decode([stick(0, curve=c, dead=d, expo=e, lock=lk) for c, d, e, lk in want], full="stick")
    for k, r in zip(want, res):
        assert r[3:] == want[k], k


def test_ps2_and_custom_defaults_are_task_4_4(decode):
    # On the x axis, the PS2 preset and custom at its defaults are task
    # 4.4's read bit for bit (ps2_read of ps2_tilt, its tests above), on
    # random throws and on every 7th raw value.
    rnd = random.Random(4505)
    raws = [rnd.randint(-32768, 32767) for _ in range(CASES)] + list(range(-32768, 32768, 7))
    ps2 = decode([stick(r) for r in raws], full=True)
    cus = decode([stick(r, curve=CUSTOM) for r in raws], full=True)
    for r, p, c in zip(raws, ps2, cus):
        assert p == ps2_read(ps2_tilt(r), r > 0) + (ps2_tilt(r), 1), r
        assert c == p, r


def test_ps2_and_custom_defaults_agree_everywhere(decode):
    rnd = random.Random(4506)
    xy = [(rnd.randint(-32768, 32767), rnd.randint(-32768, 32767)) for _ in range(CASES)]
    ps2 = decode([stick(x, y) for x, y in xy], full=True)
    cus = decode([stick(x, y, curve=CUSTOM) for x, y in xy], full=True)
    assert ps2 == cus


def test_ps2_reads_the_whole_tilt(decode):
    # JP's steering_func reads the stick's magnitude (pad +0x4C) and its
    # angle's half (+0x4E), from update_pad_stick_dir; the preset takes
    # both from the Xbox stick's x and y.
    rnd = random.Random(4507)
    xy = [(rnd.randint(-32768, 32767), rnd.randint(-32768, 32767)) for _ in range(CASES)]
    res = decode([stick(x, y) for x, y in xy], full=True)
    for (x, y), d in zip(xy, res):
        mag, right = ps2_stick(ps2_axis(x), ps2_axis(y))
        assert d == ps2_read(mag, right) + (mag, 1), (x, y)


def test_ps2_diagonal(decode):
    # Half throw on both axes: each a tilt of 63, the magnitude 89 (x
    # alone: 63, 0.264 of the lock). Full throw on both is held to 127.
    half, full, up, down, up_left, left_up = decode(
        [
            stick(16384, 16384),
            stick(32767, 32767),
            stick(0, 32767),
            stick(0, -32768),
            stick(-500, 32767),
            stick(-32767, 600),
        ],
        full=True,
    )
    assert half == (ANALOG, 1, f32(49 / 87.0), 89, 1)
    assert abs(half[2] - 0.563) < 1e-3
    assert full == (ANALOG, 1, 1.0, 127, 1)
    # Straight up is 90 degrees, the right half; straight down comes out
    # 269 on the EE, the left. Within a degree left of up still steers
    # right (below 91).
    assert up == (ANALOG, 1, 1.0, 127, 1)
    assert down == (ANALOG, 0, 1.0, 127, 1)
    assert ps2_stick(-1, 127)[1] and not ps2_stick(-3, 127)[1]
    assert up_left[:2] == (ANALOG, 1)
    assert left_up[:2] == (ANALOG, 0)


def test_ps2_angle_halves(decode):
    # Every x and up the PS2 stick reaches: right of centre always steers
    # right; left of it steers left but within a degree of straight up.
    for x in range(-127, 128):
        for up in range(-127, 128, 3):
            if not x and not up:
                continue
            right = ps2_stick(x, up)[1]
            if x > 0:
                assert right, (x, up)
            elif x < 0:
                assert right == (up > 0 and math.degrees(math.atan2(up, x)) < 91.0), (x, up)


def test_custom_curve_shape(decode):
    for dead, expo, lock in ((10, 1.0, 100), (31, 2.0, 100), (0, 0.5, 80), (45, 3.0, 60)):
        raws = list(range(0, 32768, 37)) + [32767]
        res = decode(
            [stick(r, curve=CUSTOM, dead=dead, expo=expo, lock=lock) for r in raws], full=True
        )
        (st,) = decode([stick(0, curve=CUSTOM, dead=dead, expo=expo, lock=lock)], full="stick")
        d, lk = st[3:]
        prev = 0.0
        for r, (kind, neg, frac, tilt, _) in zip(raws, res):
            assert tilt == ps2_tilt(r)
            assert (kind, neg, frac) == custom_read(tilt, True, d, lk, expo), (dead, r)
            if tilt <= d:
                assert kind == NONE and frac == 0.0, (dead, r)
            else:
                assert kind == ANALOG and 0.0 < frac <= 1.0, (dead, r)
            if tilt >= lk:
                assert frac == 1.0, (lock, r)
            else:
                assert frac < 1.0, (lock, r)
            assert frac >= prev, (dead, expo, lock, r)
            prev = frac
        # The full lock's tilt in percent of the stick's travel.
        first = next(ps2_tilt(r) for r, x in zip(raws, res) if x[2] == 1.0)
        assert first == lk and abs(lk / 127.0 - lock / 100.0) < 1 / 127.0
    # Above 1 the start of the tilt gets finer steps: at a quarter of the
    # span the share is under a quarter.
    q = 40 + 87 // 4
    raw = next(r for r in range(32768) if ps2_tilt(r) == q)
    lin, curved = decode([stick(raw, curve=CUSTOM), stick(raw, curve=CUSTOM, expo=2.0)])
    assert curved[2] < lin[2] and curved[2] == f32(math.pow(lin[2], 2.0))


def test_custom_half_throw_dead_zone_10(decode):
    # The PC's live check (design D10, "Stick settings"): half throw with
    # a dead zone of 10%: (63 - 13) / 114 of the lock, the PS2's 0.264.
    ps2, cus = decode([stick(16384), stick(16384, curve=CUSTOM, dead=10)], full=True)
    assert ps2[2] == f32(23 / 87.0)
    assert cus == (ANALOG, 1, f32(50 / 114.0), 63, 1)
    assert abs(cus[2] - 0.4386) < 1e-4


def test_xbox_preset_is_the_xbox_read(decode):
    # The Xbox preset in a JP race reads the stick as the Xbox's own
    # steering_func does (xbox_target), raw axes or not, the y ignored.
    rnd = random.Random(4508)
    cases = []
    for _ in range(CASES):
        x, y = rnd.randint(-32768, 32767), rnd.randint(-32768, 32767)
        m = rnd.randint(0, 127)
        cases.append(
            case(
                curve=XBOX,
                has_raw=1,
                raw=x,
                raw_y=y,
                pos=xbox_stick_x(x),
                mag=m,
                angle=rnd.uniform(-math.pi, math.pi),
            )
        )
    res = decode(cases, full=True)
    for c, d in zip(cases, res):
        lock = f32(rnd.uniform(3.0, 34.0))
        assert agree(xbox_target(c, lock), jp_target(d[:3], lock)), (c, d)
        assert d[3:] == (-1, 0)


def test_presets_keep_dpad_and_wheel(decode):
    rnd = random.Random(4509)
    cases = []
    for _ in range(300):
        w = rnd.random() < 0.4
        c = dict(
            wheel=int(w),
            dev=WHEEL_DEV if w else rnd.choice((1, 2, 3)),
            buttons=rnd.choice((4, 8, 12)) if not w else rnd.choice((0, 4, 8)),
            pos=rnd.randint(-127, 127),
            mag=rnd.randint(0, 127),
            angle=rnd.uniform(-math.pi, math.pi),
            has_raw=1,
            raw=rnd.randint(-32768, 32767),
            raw_y=rnd.randint(-32768, 32767),
            dead=rnd.randint(0, 50),
            expo=rnd.choice((0.5, 1.0, 2.3)),
            lock=rnd.randint(50, 100),
        )
        cases += [case(curve=XBOX, **c), case(curve=PS2, **c), case(curve=CUSTOM, **c)]
    res = decode(cases, full=True)
    for i in range(0, len(res), 3):
        assert res[i] == res[i + 1] == res[i + 2]


def test_raw_y_checked_against_the_pad(decode):
    # The y counts only when the pad's y is the Xbox's read of it (the M4
    # stick settings review): a pad the game zeroed (x, y, magnitude 0)
    # under a stick held straight up or down is not the pad's, so it falls
    # back to the pad's x and does not steer; nor does a fed pad whose x
    # matches the raw x but whose y does not.
    zero_up, zero_down, fed, up, down, band = decode(
        [
            stick(0, 32767, pad_y=0),
            stick(0, -32768, pad_y=0),
            stick(0, 32767, pad_y=60, mag=60),
            stick(0, 32767),
            stick(0, -32768),
            stick(9000, 9000, pos=0, pad_y=0),
        ],
        full=True,
    )
    assert zero_up == (NONE, 0, 0.0, 0, 0)
    assert zero_down == (NONE, 0, 0.0, 0, 0)
    assert fed == (NONE, 0, 0.0, 0, 0)
    assert up == (ANALOG, 1, 1.0, 127, 1)
    assert down == (ANALOG, 0, 1.0, 127, 1)
    # Inside the Xbox's dead zone on both axes the cleared pad still takes
    # the raw stick: Xbox reads 5 and -5, PS2 tilts 34 and 34, magnitude 48.
    assert xbox_stick_x(9000) == 5
    assert band == (ANALOG, 1, f32(8 / 87.0), 48, 1)
