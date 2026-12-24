#!/usr/bin/env python3
"""Tests for the wheel_steer mod (direct steering from a wheel).

- src/wheel_steer.h, built with the host's C compiler, against steering_func's
  wheel path as the disassembly has it (sub_000D0BD0: -(pad x / 127) * lock,
  the shake added, the angle held to the lock): the angle the car gets is the
  wheel's exact target plus the course's shake, for both responses, at every
  lock including 0. Skips without a compiler;
- the mod is before jp_handling in main.c's table (both hook steering_func,
  and JP's pre reads the pad this one sets), the hook has its slot, the
  settings have env rows and docs, the defaults file lists them.

  uv run pytest scripts/test_wheel_steer.py
"""

import os
import re
import shutil
import struct
import subprocess

import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC = os.path.join(ROOT, "src")
MOD_C = os.path.join(SRC, "wheel_steer_mod.c")
MAIN_C = os.path.join(SRC, "main.c")
ENV_H = os.path.join(SRC, "env", "recomp_env_game.h")
ENV_MD = os.path.join(ROOT, "docs", "env.md")
GAME_TOML = os.path.join(ROOT, "game.toml")
DEFAULTS = os.path.join(ROOT, "packaging", "config.default.toml")

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include "wheel_steer.h"
/* Lines: response steer angle ratio lock_pre lock shake. Prints the pad x,
 * the target, the game's angle from that x and the refined angle. */
int main(void)
{
    int r;
    float steer, angle, ratio, lock_pre, lock, shake;
    while (scanf("%d %f %f %f %f %f %f", &r, &steer, &angle, &ratio, &lock_pre, &lock,
                 &shake) == 7) {
        int x = wheel_steer_pad_x(r, steer, angle, ratio, lock_pre);
        float t = wheel_steer_target(r, steer, angle, ratio, lock);
        /* steering_func's wheel path, float by float. */
        float v = (float)x;
        v = v / 127.0f;
        v = v * lock;
        v = -v;
        v = v + shake;
        v = wheel_steer_clamp(v, lock);
        printf("%d %.9g %.9g %.9g\n", x, t, v, wheel_steer_refine(v, x, lock, t));
    }
    return 0;
}
"""


def f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]


@pytest.fixture(scope="module")
def steer(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        pytest.skip("no C compiler")
    d = tmp_path_factory.mktemp("wheel_steer")
    src = d / "driver.c"
    exe = d / "driver"
    src.write_text(DRIVER)
    subprocess.run(
        [cc, "-std=c11", "-O1", "-Wall", "-I", SRC, str(src), "-o", str(exe), "-lm"],
        check=True,
    )

    def run(cases):
        text = "".join(" ".join(str(v) for v in c) + "\n" for c in cases)
        out = subprocess.run([str(exe)], input=text, check=True, capture_output=True, text=True)
        rows = []
        for line in out.stdout.split("\n"):
            if line:
                x, t, v, o = line.split()
                rows.append((int(x), float(t), float(v), float(o)))
        assert len(rows) == len(cases)
        return rows

    return run


def clamp(v, lim):
    if not lim > 0:
        return 0.0
    return max(-lim, min(lim, v))


GAME, FIXED = 0, 1


def test_game_response_spans_the_lock(steer):
    # The rim's whole steer is the whole lock, right steer turns the
    # wheels right (the game's angle is left +), centre is straight.
    rows = steer(
        [
            (GAME, 1.0, 270, 15, 30, 30, 0),
            (GAME, -1.0, -270, 15, 30, 30, 0),
            (GAME, 0.0, 0, 15, 30, 30, 0),
            (GAME, 0.5, 135, 15, 8, 8, 0),
        ]
    )
    assert [r[0] for r in rows] == [127, -127, 0, 63]
    assert rows[0][3] == pytest.approx(-30.0)
    assert rows[1][3] == pytest.approx(30.0)
    assert rows[2][3] == 0.0
    assert rows[3][3] == pytest.approx(-4.0, abs=1e-6)


def test_exact_angle_past_the_pads_steps(steer):
    # Every steer between two of the pad's 1/127 steps reaches the car
    # exactly, with the shake on it and the lock's hold, where the pad x
    # alone would round.
    cases = []
    for i in range(-200, 201, 7):
        s = i / 200.0
        for lock in (32.0, 12.5, 3.2):
            for shake in (0.0, 0.73, -1.9):
                cases.append((GAME, s, s * 270, 15, lock, lock, shake))
    for (_, s, _, _, _, lock, shake), (x, t, v, o) in zip(cases, steer(cases)):
        assert t == pytest.approx(clamp(-s * lock, lock), abs=1e-5)
        assert o == pytest.approx(clamp(t + shake, lock), abs=2e-5)
        # The pad's angle is the target's step toward 0, so the game's own
        # angle is at most one step from the refined one.
        assert abs(-(x / 127.0) * lock) <= abs(t) + 1e-5
        assert abs(v - o) <= lock / 127.0 + 1e-4


def test_fixed_ratio(steer):
    # 15:1, 90 degrees of rim right is 6 degrees of the front wheels right
    # (game -6), whatever the wheel's lock; past the game's lock it holds.
    rows = steer(
        [
            (FIXED, 0.3, 90, 15, 30, 30, 0),
            (FIXED, 0.9, 240, 15, 30, 30, 0),
            (FIXED, 0.3, 90, 15, 5, 5, 0),
            (FIXED, -0.3, -90, 10, 30, 30, 0),
            (FIXED, 0.3, 90, 1, 30, 30, 0),  # under the ratio's floor: 5:1
        ]
    )
    assert rows[0][3] == pytest.approx(-6.0, abs=1e-5)
    assert rows[1][3] == pytest.approx(-16.0, abs=1e-5)
    assert rows[2][3] == pytest.approx(-5.0)
    assert rows[3][3] == pytest.approx(9.0, abs=1e-5)
    assert rows[4][3] == pytest.approx(-18.0, abs=1e-5)
    # The pad x follows the target at the pre's lock.
    assert rows[0][0] == int(6.0 / 30 * 127)


def test_lock_changes_inside_the_call(steer):
    # The pre sees last frame's lock, the call stores this frame's: the
    # refined angle is on this frame's.
    (x, t, v, o) = steer([(FIXED, 0.3, 90, 15, 20, 10, 0.4)])[0]
    assert x == int(6.0 / 20 * 127)
    assert t == pytest.approx(-6.0, abs=1e-5)
    assert o == pytest.approx(-5.6, abs=1e-4)


def test_at_rest(steer):
    # Below 2 km/h the game's lock is 0 and the wheels straight; the pad x
    # still follows the steer (JP turns the drawn wheels by it at rest).
    rows = steer([(GAME, 0.5, 135, 15, 0, 0, 0), (FIXED, -0.5, -135, 15, 0, 0, 0)])
    assert [r[0] for r in rows] == [63, -63]
    assert [r[3] for r in rows] == [0.0, 0.0]


def test_steer_out_of_range_held(steer):
    rows = steer([(GAME, 1.7, 400, 15, 20, 20, 0), (GAME, -3.0, -900, 15, 20, 20, 0)])
    assert [r[0] for r in rows] == [127, -127]
    assert rows[0][3] == pytest.approx(-20.0)
    assert rows[1][3] == pytest.approx(20.0)


def test_table_order_and_hook_slot():
    main = open(MAIN_C).read()
    i_steer = main.index("mods[nm++] = wheel_steer_mod();")
    i_jp = main.index("mods[nm++] = jp_mod();")
    i_ffb = main.index("mods[nm++] = wheel_ffb_mod();")
    assert i_steer < i_jp < i_ffb
    m = re.search(r"static const struct xbox_mod \*mods\[(\d+)\]", main)
    assert int(m.group(1)) >= main.count("mods[nm++] =") + 1  # the NULL end
    with open(GAME_TOML, "rb") as f:
        mods = tomllib.load(f)["mods"]
    assert "0x000D0BD0" in mods["hook_functions"]
    assert "0x000D0BD0" in mods["no_st0"]


def test_pad_restored_in_post():
    # Nothing outside the call may see the wheel: the post writes back the
    # device and x the pre saved, before anything else.
    mod = open(MOD_C).read()
    post = mod[mod.index("static void post_steering") :]
    post = post[: post.index("\n}\n")]
    assert post.index("t_call.dev") < post.index("wf(pl + PL_STEER_L")
    assert post.index("t_call.x") < post.index("wf(pl + PL_STEER_L")


def test_settings_have_env_rows_and_docs():
    mod = open(MOD_C).read()
    env_h = open(ENV_H).read()
    env_md = open(ENV_MD).read()
    names = re.findall(r'"(RECOMP_AM_WHEEL_STEER[A-Z_]*)"', mod)
    assert sorted(names) == [
        "RECOMP_AM_WHEEL_STEER",
        "RECOMP_AM_WHEEL_STEER_RATIO",
        "RECOMP_AM_WHEEL_STEER_RESPONSE",
    ]
    for n in names:
        assert f'"{n}"' in env_h, n
        assert f"`{n}`" in env_md, n
    assert "RENV_AM_WHEEL_STEER_TRACE" in mod and '"wheel_steer"' in env_h
    assert "`wheel_steer`" in env_md


def test_defaults():
    with open(DEFAULTS, "rb") as f:
        mods = tomllib.load(f)["mods"]
    # On: it does nothing until a wheel is bound in direct mode.
    assert mods["wheel_steer.enable"] == "on"
    assert mods["wheel_steer.response"] == "game"
    assert mods["wheel_steer.ratio"] == 15.0


def test_two_structs():
    # ps2LgCheck (sub_000ACCE0) tests the raw pad's device at 0x8D2962 +
    # slot * 0x8C; steering_func reads x from *(player+0x6D4), which
    # sub_000C27E0 sets to 0x911F20 + slot * 0x8C. The first PC run
    # checked the pointer against the raw pads and never steered.
    mod = open(MOD_C).read()
    assert re.search(r"#define VA_PADS\s+0x008D2960u", mod)
    assert re.search(r"#define VA_INPUT_TABLE\s+0x00911F20u", mod)
    pre = mod[mod.index("static void pre_steering") :]
    pre = pre[: pre.index("\n}\n")]
    assert "pad != VA_INPUT_TABLE + PAD_SIZE" in pre
    assert "VA_PADS + PAD_SIZE * (uint32_t)slot + PAD_DEVICE" in pre
