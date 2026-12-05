#!/usr/bin/env python3
"""Milestones 2 and 3's unit vectors (openspec change am-jp-handling,
design D5 and D10, tasks 3.1-3.3 and 4.1): each JP routine run in scripts/jp_mips.py on
random player states, and its C port (src/jp_handling/, through
scripts/c/jp_dynamics_vectors.c) on the same states, compared bit for bit
on every field the routine writes.

  - R5 car_moment_func: get_car_slip_rad (both modes), the side and
    cornering forces of both axles, get_alpha_vec, motion_dynamics_func,
    the integrator (set_car_matrix, which the port leaves to the Xbox's, is
    left out on both sides);
  - R4 driving_force_control (traction_control for both axles);
  - R2 add_brake_friction; R7 the computer's path of brake_func;
  - R8 engine_eff_control and rpm_control_for_speed with rev_control, on
    the JP cars' own words;
  - R1 get_rolling_friction on JP's surfaces;
  - R6 steering_func on a PS2 pad (the d-pad, the stick, nothing pressed),
    with get_max_steer_deg (a pad's tables and a GT Force's), sat_control
    and steering_effect_func (ran_suu and ps2LgCheck stand in);
  - R10 get_weight_move with get_koubai_weight and suspension_control
    (get_car_pitch and get_car_roll, which the port leaves to the Xbox's,
    stand in).

The fl* calls (flSin, flAbs, ...) are the same functions on both sides
(jp_mips.FL_STUBS, src/jp_handling/jp_fl.h). The states are the player
struct's JP offsets; the C side gets them at the Xbox offsets
jp_player_map.h gives, as the ports read them.

The ports run on the bundled tables (src/jp_handling/jp_bundle.c, task
5.5); the MIPS needs the JP code, from the developer's own SLPM_651.24
(AM_JP_ELF), and a C compiler: the vectors skip without them.
scripts/test_jp_bundle.py checks the bundle against the same ELF. The
compile alone runs whenever a compiler is there.

  AM_JP_ELF=/path/SLPM_651.24 uv run pytest scripts/test_jp_dynamics.py
"""

import os
import random
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

import jp_mips as mips  # noqa: E402
from test_jp_friction import compiler, jp_elf  # noqa: E402

SRC = os.path.join(ROOT, "src", "jp_handling")
HARNESS = os.path.join(HERE, "c", "jp_dynamics_vectors.c")
CASES = 400
PL, GL = 0x01000000, 0x01100000
GP_STATE_PTR = 0x1EA4  # the JP race state: byte +0xC2 the course, +0x167 the override


def xbox_offsets():
    with open(os.path.join(SRC, "jp_player_map.h"), encoding="utf-8") as f:
        return {
            int(a, 16): int(b, 16)
            for a, b in re.findall(r"#define JPX_0x([0-9A-F]+) 0x([0-9A-F]+)u", f.read())
        }


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path_factory.mktemp("m2") / "jp_dynamics_vectors")
    srcs = ["jp_moment.c", "jp_drive.c", "jp_brake.c", "jp_engine.c", "jp_resist.c", "jp_steer.c"]
    srcs += ["jp_weight.c"]
    srcs += ["jp_tables.c", "jp_bundle.c", "jp_sha256.c"]
    cmd = cc.split() + ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ffp-contract=off"]
    cmd += ["-I", SRC, "-o", exe, HARNESS] + [os.path.join(SRC, s) for s in srcs] + ["-lm"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return exe


def test_the_ports_compile_alone(harness):
    assert os.path.exists(harness)


@pytest.fixture(scope="module")
def elf():
    return mips.Elf(jp_elf())


def f(x):
    return mips.f2u(mips.f32(x))


class Case:
    """A state: {jp offset: (size, value)}, the routine's extra inputs
    (params, hex words) and the JP offsets it writes (outs)."""

    def __init__(self, routine, fields, outs, params=(0, 0, 0, 0, 0)):
        self.routine, self.fields, self.outs = routine, fields, outs
        self.params = list(params) + [0] * (5 - len(params))

    def line(self, xo):
        sets = " ".join("%x:%d:%x" % (xo[o], n, v) for o, (n, v) in sorted(self.fields.items()))
        gets = " ".join("%x:%d" % (xo[o], n) for o, n in self.outs)
        return "%s %s ; %s ; %s" % (
            self.routine,
            " ".join("%x" % p for p in self.params),
            sets,
            gets,
        )

    def mem(self, elf):
        m = mips.Mem(elf)
        for o, (n, v) in self.fields.items():
            m.w(PL + o, v, n)
        return m

    def read(self, m):
        return " ".join("%x" % m.r(PL + o, n) for o, n in self.outs)


def run_c(harness, cases, xo):
    p = subprocess.run(
        [harness],
        input="\n".join(c.line(xo) for c in cases) + "\n",
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0, (p.returncode, p.stderr)
    return p.stdout.split("\n")[: len(cases)]


def compare(want, got, cases):
    bad = [i for i, (w, g) in enumerate(zip(want, got)) if w != g]
    assert not bad, "%d of %d differ; first: case %d %s, want %s got %s" % (
        len(bad),
        len(cases),
        bad[0],
        cases[bad[0]].fields,
        want[bad[0]],
        got[bad[0]],
    )


def state_pointer(m, elf, stage=0, override=0):
    gp = elf.sym["_gp"][0]
    m.w(gp + GP_STATE_PTR, GL, 4)
    m.wb(GL + 0xC2, stage)
    m.wb(GL + 0x167, override)
    return gp


# ---- R5 -------------------------------------------------------------------

MOMENT_OUTS = [
    (o, 4)
    for o in (0x23C, 0x240, 0x244, 0x254, 0x230, 0x234, 0x1BC, 0x1C0, 0x1A4, 0x1A8, 0x1C8)
    + (0x1CC, 0x28C, 0x290, 0x294, 0x250, 0x280, 0x284, 0x288)
]


def moment_case(rng):
    u = rng.uniform
    vz = rng.choice([0.0, u(-0.9, 0.9), u(-0.9, 0.9), u(-0.08, 0.08), u(0.0, 0.9)])
    fl = {
        0x280: u(-0.3, 0.3) * rng.choice([0, 1, 1]),
        0x284: u(-0.02, 0.02),
        0x288: vz,
        0x23C: u(-0.05, 0.05),
        0x254: u(-0.5, 0.5),
        0x1D0: u(0.9, 1.5),
        0x1D4: u(0.9, 1.6),
        0x5FC: u(-35, 35),
        0x248: u(0, 1200),
        0x24C: u(0, 1200),
        0x19C: u(-50, 50),
        0x1A0: u(-50, 50),
        0x1B4: u(-800, 800),
        0x1B8: u(-800, 800),
        0x190: u(-100, 100),
        0x15C: u(800, 1600),
        0x16C: u(300, 900),
        0x170: u(300, 900),
        0x394: rng.choice([0.0, u(0, 2000)]),
        0x398: rng.choice([0.0, u(0, 2000)]),
        0x194: u(0, 50),
        0x1C8: u(-9, 9),
        0x1CC: u(-9, 9),
    }
    if rng.random() < 0.05:
        fl[0x280] = fl[0x284] = fl[0x288] = 0.0
    fields = {o: (4, f(v)) for o, v in fl.items()}
    # 0x34 == 3 or 0x6E1 == 2 (and a car at rest) skip the tyre terms:
    # most states take them.
    fields[0x34] = (1, rng.choice([0, 0, 0, 0, 0, 3, 1]))
    fields[0x6E1] = (1, rng.choice([0, 0, 0, 0, 0, 2, 1]))
    fields[0x5E1] = (1, rng.randrange(4))
    fields[0x120] = (1, rng.randrange(8))
    fields[0x138] = (1, rng.choice([0, 0, 5]))
    return Case("moment", fields, MOMENT_OUTS)


def test_r5_car_moment_func_is_the_mips(harness, elf):
    rng = random.Random(5)
    cases = [moment_case(rng) for _ in range(CASES)]
    calls = mips.stubs(elf, extra={"set_car_matrix": lambda *a: None})
    want = []
    for c in cases:
        m = c.mem(elf)
        mips.run(m, elf.sym["car_moment_func"][0], (PL,), gp=elf.sym["_gp"][0], calls=calls)
        want.append(c.read(m))
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


# ---- R4 -------------------------------------------------------------------


def drive_case(rng):
    u = rng.uniform
    fl = {
        0x1AC: u(0, 1500),
        0x1B0: u(0, 1500),
        0x1B4: u(-1500, 1500) * rng.choice([0, 1, 1, 1]),
        0x1B8: u(-1500, 1500) * rng.choice([0, 1, 1, 1]),
        0x394: rng.choice([0.0, u(0, 1000)]),
        0x398: rng.choice([0.0, u(0, 1000)]),
        0x248: u(-5, 5),
        0x24C: u(-5, 5),
    }
    fields = {o: (4, f(v)) for o, v in fl.items()}
    fields[0x5E1] = (1, rng.randrange(4))
    fields[0x128] = (1, rng.randrange(5))
    return Case("drive", fields, [(o, 4) for o in (0x1B4, 0x1B8, 0x248, 0x24C)])


def test_r4_driving_force_control_is_the_mips(harness, elf):
    rng = random.Random(4)
    cases = [drive_case(rng) for _ in range(CASES)]
    calls = mips.stubs(elf)
    want = []
    for c in cases:
        m = c.mem(elf)
        mips.run(m, elf.sym["driving_force_control"][0], (PL,), calls=calls)
        want.append(c.read(m))
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


# ---- R2, R7 ---------------------------------------------------------------


def test_r2_add_brake_friction_is_the_mips(harness, elf):
    rng = random.Random(2)
    cases = []
    for _ in range(CASES):
        u = rng.uniform
        fields = {
            o: (4, f(v))
            for o, v in {
                0x1C4: u(0, 3000),
                0x160: u(0.5, 2),
                0x4A4: u(0.5, 2),
                0x170: u(300, 900),
            }.items()
        }
        fields[0x138] = (1, rng.choice([0, 0, rng.randrange(256)]))
        cases.append(Case("abf", fields, [(0x394, 4), (0x398, 4)]))
    want = []
    for c in cases:
        m = c.mem(elf)
        mips.run(m, elf.sym["add_brake_friction"][0], (PL,))
        want.append(c.read(m))
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


def test_r7_the_computer_drivers_brake_is_the_mips(harness, elf):
    """brake_func's path for a car the computer drives (byte 0x6E1 or 0x70A
    set): the port takes the brake level the Xbox routine leaves (0x12B,
    after the same +8 step), so the MIPS's level after the call feeds it."""
    rng = random.Random(7)
    cases, want = [], []
    for _ in range(CASES):
        cpu = rng.choice([(1, 0), (0, 1), (2, 0)])
        fields = {
            0x158: (4, f(rng.uniform(0.25, 0.35))),
            0x15C: (4, f(rng.uniform(800, 1600))),
            0x6E1: (1, cpu[0]),
            0x70A: (1, cpu[1]),
            0x145: (1, rng.randrange(4)),
            0x12B: (1, rng.randrange(256)),
        }
        c = Case("brake", fields, [(0x1C4, 4)])
        m = c.mem(elf)
        mips.run(m, elf.sym["brake_func"][0], (PL,))
        want.append(c.read(m))
        c.fields[0x12B] = (1, m.r(PL + 0x12B, 1))
        cases.append(c)
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


# ---- R8 -------------------------------------------------------------------


def car_info_va(elf, slot):
    return elf.sym["car_info"][0] + 0x74 * slot


def test_r8_engine_eff_control_is_the_mips(harness, elf):
    rng = random.Random(8)
    cases, want = [], []
    for _ in range(CASES):
        slot, engine, cpu = rng.randrange(8), rng.randrange(6), rng.randrange(4)
        fields = {0x188: (4, f(rng.uniform(-3000, 3000))), 0x6E0: (1, slot)}
        c = Case("eff", fields, [(0x188, 4)], params=(engine, cpu))
        m = c.mem(elf)
        m.wb(car_info_va(elf, slot) + 0x18, cpu)
        m.wb(car_info_va(elf, slot) + 0x19, engine)
        mips.run(m, elf.sym["engine_eff_control"][0], (PL,))
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


def test_r8_rpm_control_for_speed_is_the_mips(harness, elf):
    """On the JP cars' own words: the MIPS reads them from car_status_tbl
    by car_info's car id; the port gets them as the mod reads them from the
    guest's structs, which hold the JP words in a JP race (task 2.3)."""
    rng = random.Random(9)
    m0 = mips.Mem(elf)
    tbl = elf.sym["car_status_tbl"][0]
    cars = [i for i in range(330) if m0.r(tbl + 4 * i, 4)]
    eff_tbl = elf.sym["final_gear_eff_tbl"][0]
    calls = mips.stubs(elf)
    cases, want = [], []
    for _ in range(CASES):
        slot, car, gear = rng.randrange(8), rng.choice(cars), rng.randrange(7)
        fe, override = rng.randrange(34), rng.choice([0, 0, 0, 1])
        u = rng.uniform
        fields = {
            0x6E0: (1, slot),
            0x120: (1, gear),
            0x158: (4, f(u(0.25, 0.35))),
            0x17C: (4, f(rng.choice([0.0, u(0, 250)]))),
            0x150: (4, f(u(700, 9500))),
            0x1E0: (4, f(u(7000, 9500))),
            0x122: (1, rng.choice([0, 1])),
            0x140: (1, rng.choice([0, 0, 1])),
        }
        st = m0.r(tbl + 4 * (30 if override else car), 4)
        params = [
            m0.r(st + 0x18C + 4 * gear, 4),
            m0.r(st + 0x1AC, 4),
            m0.r(eff_tbl + 4 * fe, 4),
            m0.r(st + 0x184, 4),
            m0.r(st + 0x188, 4),
        ]
        c = Case("rpm", fields, [(0x150, 4), (0x122, 1), (0x140, 1)], params=params)
        m = c.mem(elf)
        info = car_info_va(elf, slot)
        m.w(info + 0x1A, car, 2)
        m.wb(info + 0x1C, fe)
        gp = state_pointer(m, elf, override=override)
        mips.run(m, elf.sym["rpm_control_for_speed"][0], (PL,), gp=gp, calls=calls)
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


# ---- R1 -------------------------------------------------------------------


def test_r1_rolling_friction_on_jps_surfaces_is_the_mips(harness, elf):
    rng = random.Random(1)
    m0 = mips.Mem(elf)
    mat = elf.sym["stgae_material_data"][0]
    counts = [m0.r(mat + 16 * s, 4) for s in range(20)]
    cases, want = [], []
    for _ in range(CASES):
        stage, rear = rng.randrange(20), rng.choice([0, 1])
        n = counts[stage]
        u = rng.uniform
        fields = {
            0x17C: (4, f(rng.choice([0.0, u(1, 200), u(1, 200)]))),
            0x16C: (4, f(u(300, 900))),
            0x170: (4, f(u(300, 900))),
            0x288: (4, f(rng.choice([0.0, u(-1, 1)]))),
        }
        for o in (0x124, 0x125, 0x126, 0x127):
            fields[o] = (1, rng.choice([0, 1]))
        for o in (0x604, 0x61C, 0x634, 0x64C):
            fields[o] = (4, rng.randrange(n))
        c = Case("roll", fields, [(0x19C, 4), (0x1A0, 4)], params=(rear, stage))
        m = c.mem(elf)
        gp = state_pointer(m, elf, stage=stage)
        mips.run(m, elf.sym["get_rolling_friction"][0], (PL, 2 * rear), gp=gp)
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


# ---- R10 ------------------------------------------------------------------

WEIGHT_OUTS = [(o, 4) for o in (0x20C, 0x1E4, 0x1E8, 0x16C, 0x170)]


def test_r10_get_weight_move_is_the_mips(harness, elf):
    """The axle loads, the pitch input and both axles' travel, across the
    clamp at 0.1 of the weight, the travel's +-20 and both slope signs.
    The computer's bytes are set at random: JP moves every car's weight."""
    rng = random.Random(10)
    calls = mips.stubs(
        elf,
        extra={
            "get_car_pitch": lambda R, F, m: R.__setitem__(2, 0),
            "get_car_roll": lambda *a: None,
        },
    )
    cases, want = [], []
    for _ in range(CASES):
        u = rng.uniform
        slot, damper = rng.randrange(8), rng.randrange(4)
        acc = rng.choice([0.0, u(-0.003, 0.003), u(-0.02, 0.02), u(-0.02, 0.02)])
        fl = {
            0x158: u(0.25, 0.6),
            0x15C: u(800, 1600),
            0x1D0: u(0.9, 1.6),
            0x1D4: u(0.9, 1.6),
            0x164: u(300, 900),
            0x168: u(300, 900),
            0x200: rng.choice([0.0, u(-12, 12), u(-12, 12)]),
            0x1E4: u(-24, 24),
            0x1E8: u(-24, 24),
            0x180: u(0, 12),
            0x184: u(2, 60),
            0x1F8: u(0, 12),
            0x1FC: u(2, 60),
        }
        fields = {o: (4, f(v)) for o, v in fl.items()}
        fields[0x6E0] = (1, slot)
        fields[0x6E1] = (1, rng.choice([0, 0, 1, 2]))
        fields[0x70A] = (1, rng.choice([0, 0, 1]))
        c = Case("weight", fields, WEIGHT_OUTS, params=(f(acc), damper))
        m = c.mem(elf)
        m.wb(car_info_va(elf, slot) + 0x13, damper)
        mips.run(m, elf.sym["get_weight_move"][0], (PL,), calls=calls, fargs=(acc,))
        want.append(c.read(m))
        cases.append(c)
    # Both sides of each clamp are taken: the move at 0.1 of the weight
    # (0x20C), and a travel at +-20.
    outs = [[mips.u2f(int(x, 16)) for x in w.split()] for w in want]
    lims = [mips.f32(mips.f32(0.1) * mips.u2f(c.fields[0x15C][1])) for c in cases]
    at_lim = sum(1 for o, lim in zip(outs, lims) if abs(o[0]) == lim)
    at_stop = sum(1 for o in outs if 20.0 in (abs(o[1]), abs(o[2])))
    assert 40 < at_lim < CASES - 40 and 40 < at_stop < CASES - 40, (at_lim, at_stop)
    compare(want, run_c(harness, cases, xbox_offsets()), cases)


# ---- R6 -------------------------------------------------------------------

PAD = 0x01200000  # the PS2 pad record steering_func reads through 0x6C4
SAT, RESULT = 0x238, 0xFFC  # the harness's slots (scripts/c/jp_dynamics_vectors.c)


def steer_offsets():
    """The Xbox offsets, and the harness's own slots for the SAT (the Xbox
    struct has no such field) and a routine's result."""
    xo = xbox_offsets()
    xo[SAT] = SAT
    xo[RESULT] = RESULT
    return xo


def returns(fn):
    """A stub that sets v0 to fn()."""

    def stub(R, F, m):
        R[2] = fn() & 0xFFFFFFFF

    return stub


def steer_fields(rng, n=4):
    u = rng.uniform
    vz = rng.choice([u(-0.009, 0.009), u(-0.9, 0.9), u(-0.9, 0.9), 0.0])
    speed = rng.choice([0.0, u(0, 300), u(0, 300), u(300, 330), 10.0 * rng.randrange(31)])
    fl = {
        0x288: vz,
        0x17C: speed,
        0x5FC: rng.choice([0.0, u(-40, 40), u(-3, 3)]),
        0x4BC: rng.choice([0.0, u(-40, 40), u(-3, 3)]),
        0x230: rng.choice([0.0, u(-0.3, 0.3), u(-0.25, 0.25)]),
        0x16C: u(300, 900),
        0x164: u(300, 900),
        0x270: rng.choice([0.0, 0.0, 1.0]),
        0x274: rng.choice([0.0, 0.0, 1.0]),
    }
    fields = {o: (4, f(v)) for o, v in fl.items()}
    fields[0x128] = (1, rng.randrange(5))
    fields[0x5E1] = (1, rng.randrange(4))
    fields[0x6E0] = (1, rng.randrange(2))
    fields[0x604] = (4, rng.randrange(n))
    fields[0x61C] = (4, rng.randrange(n))
    fields[0x6C4] = (4, PAD)
    return fields


def test_r6_get_max_steer_deg_is_the_mips(harness, elf):
    """A pad's tables and, with ps2LgCheck true and the wheel's flag set,
    the GT Force's."""
    rng = random.Random(61)
    cases, want = [], []
    for _ in range(CASES):
        wheel = rng.choice([0, 1])
        c = Case("maxdeg", steer_fields(rng), [(0x4B8, 1), (0x228, 4), (RESULT, 4)], (wheel,))
        m = c.mem(elf)
        m.w(PAD + 0x4C, 0x4000 if wheel else 0, 2)
        calls = mips.stubs(elf, extra={"ps2LgCheck": returns(lambda w=wheel: w)})
        _, F = mips.run(m, elf.sym["get_max_steer_deg"][0], (PL,), calls=calls)
        m.wf(PL + RESULT, F[0])
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, steer_offsets()), cases)


def test_r6_sat_control_is_the_mips(harness, elf):
    rng = random.Random(62)
    cases, want = [], []
    calls = mips.stubs(elf)
    for _ in range(CASES):
        c = Case("sat", steer_fields(rng), [(SAT, 4)])
        m = c.mem(elf)
        mips.run(m, elf.sym["sat_control"][0], (PL,), calls=calls)
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, steer_offsets()), cases)


STEER_OUTS = [(0x5FC, 4), (0x614, 4), (0x4BC, 4), (0x4B8, 1), (0x228, 4), (SAT, 4)]


def test_r6_steering_func_is_the_mips(harness, elf):
    """The player's car on a PS2 pad, every path but the GT Force's: the
    d-pad, the stick (past its dead zone or not), at rest and moving, on
    every stage's JP surfaces."""
    rng = random.Random(6)
    m0 = mips.Mem(elf)
    mat = elf.sym["stgae_material_data"][0]
    counts = [m0.r(mat + 16 * s, 4) for s in range(20)]
    cases, want = [], []
    for _ in range(CASES):
        stage = rng.randrange(20)
        buttons = rng.choice([0, 0, 4, 8, 12])
        mag, angle = rng.choice([0, 30, 41, rng.randrange(128)]), rng.randrange(360)
        rnd = rng.randrange(0x10000)
        c = Case(
            "steer",
            steer_fields(rng, counts[stage]),
            STEER_OUTS,
            (buttons, mag, angle, rnd, stage),
        )
        m = c.mem(elf)
        m.w(PAD + 0x0C, buttons, 4)
        m.w(PAD + 0x4C, mag, 2)
        m.w(PAD + 0x4E, angle, 2)
        gp = state_pointer(m, elf, stage=stage)
        extra = {"ps2LgCheck": returns(lambda: 0), "ran_suu": returns(lambda r=rnd: r)}
        mips.run(m, elf.sym["steering_func"][0], (PL,), gp=gp, calls=mips.stubs(elf, extra=extra))
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, steer_offsets()), cases)


def test_r6_steering_func_on_a_gt_force_is_the_mips(harness, elf):
    """The GT Force's path: JP shapes the wheel's position (the harness has
    that shaping; the mod reads the Xbox's wheel its own way), and the rest
    is the port's: the lock from the wheel's tables, the drawn wheels at
    rest, the clamp."""
    rng = random.Random(66)
    gp_cal = 0x1D00  # the wheels' calibration: low, high, centre (16 bits each), 8 a slot
    cases, want = [], []
    for _ in range(CASES):
        stage, rnd = rng.randrange(20), rng.randrange(0x10000)
        lo, hi = rng.randrange(-40, 10), rng.randrange(200, 260)
        centre, raw = rng.randrange(180, 230), rng.randrange(-30, 280)
        fields = steer_fields(rng)
        fields[0x6E0] = (1, 0)
        c = Case(
            "steerlg",
            fields,
            STEER_OUTS,
            (raw & 0xFFFF, (lo & 0xFFFF) | (hi & 0xFFFF) << 16, centre, rnd, stage),
        )
        m = c.mem(elf)
        m.w(PAD + 0x4C, 0x4000, 2)
        m.w(PAD + 0x48, raw & 0xFFFF, 2)
        gp = state_pointer(m, elf, stage=stage)
        m.w(gp + gp_cal, lo & 0xFFFF, 2)
        m.w(gp + gp_cal + 2, hi & 0xFFFF, 2)
        m.w(gp + gp_cal + 4, centre, 2)
        extra = {"ps2LgCheck": returns(lambda: 1), "ran_suu": returns(lambda r=rnd: r)}
        mips.run(m, elf.sym["steering_func"][0], (PL,), gp=gp, calls=mips.stubs(elf, extra=extra))
        want.append(c.read(m))
        cases.append(c)
    compare(want, run_c(harness, cases, steer_offsets()), cases)


def test_r6_leaves_the_computers_cars_alone(harness, elf):
    """JP's steering_func returns at once for a car the computer drives
    (its driver sets the angle): the port refuses it, and the mod leaves
    such a car to the Xbox's routine, which turns only its drawn wheels."""
    rng = random.Random(60)
    xo = steer_offsets()
    cases = []
    for cpu in ((1, 0), (0, 1), (2, 3)):
        fields = steer_fields(rng)
        fields[0x6E1] = (1, cpu[0])
        fields[0x70A] = (1, cpu[1])
        c = Case("steer", fields, STEER_OUTS, (4, 0, 0, 7, 1))
        m = c.mem(elf)
        before = c.read(m)
        mips.run(m, elf.sym["steering_func"][0], (PL,))
        assert c.read(m) == before
        cases.append(c)
    assert run_c(harness, cases, xo) == ["notok"] * len(cases)


def test_out_of_range_states_are_refused(harness, elf):
    xo = xbox_offsets()
    cases = [
        Case("moment", {0x5E1: (1, 4)}, MOMENT_OUTS),
        Case("moment", {0x120: (1, 8)}, MOMENT_OUTS),
        Case("drive", {0x128: (1, 5)}, [(0x1B4, 4)]),
        Case("eff", {}, [(0x188, 4)], params=(6, 0)),
        Case("eff", {}, [(0x188, 4)], params=(0, 4)),
        Case("roll", {0x17C: (4, f(5)), 0x124: (1, 1), 0x604: (4, 99)}, [(0x19C, 4)], (0, 3)),
        Case("maxdeg", {0x128: (1, 5)}, [(0x228, 4)]),
        Case("maxdeg", {0x5E1: (1, 4)}, [(0x228, 4)]),
        Case("maxdeg", {0x17C: (4, f(-1))}, [(0x228, 4)]),
        Case("steer", {0x604: (4, 99)}, [(0x5FC, 4)], (0, 0, 0, 0, 1)),
        Case("steer", {0x61C: (4, 99)}, [(0x5FC, 4)], (0, 0, 0, 0, 1)),
    ]
    assert run_c(harness, cases, xo) == ["notok"] * len(cases)
