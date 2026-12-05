#!/usr/bin/env python3
"""Tests for the pedals mod (openspec change am-analog-pedals).

- src/pedals_curve.h, built with the host's C compiler: the dead zone, the
  ends of travel, a linear and a curved response, and the clamps on the
  settings (design D4). Skips without a compiler;
- the mod's settings name env rows that src/env/recomp_env_game.h has, and
  docs/env.md lists each;
- config.default.toml ships the mod off;
- game.toml gives both hooked functions a slot and keeps them out of st0.

  uv run pytest scripts/test_pedals_curve.py
"""

import math
import os
import re
import shutil
import subprocess

import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
CURVE_H = os.path.join(ROOT, "src", "pedals_curve.h")
MOD_C = os.path.join(ROOT, "src", "pedals_mod.c")
ENV_H = os.path.join(ROOT, "src", "env", "recomp_env_game.h")
ENV_MD = os.path.join(ROOT, "docs", "env.md")
GAME_TOML = os.path.join(ROOT, "game.toml")
DEFAULTS = os.path.join(ROOT, "packaging", "config.default.toml")

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pedals_curve.h"
int main(int argc, char **argv)
{
    int i;
    if (argc > 1 && !strcmp(argv[1], "rate")) {
        for (i = 2; i + 3 < argc; i += 4)
            printf("%d\n", pedals_rate(atoi(argv[i]), atoi(argv[i + 1]), atoi(argv[i + 2]),
                                       atoi(argv[i + 3])));
        return 0;
    }
    for (i = 1; i + 2 < argc; i += 3)
        printf("%u\n", pedals_curve((uint8_t)atoi(argv[i]), atof(argv[i + 1]),
                                   atof(argv[i + 2])));
    return 0;
}
"""


def reference(v, dz, curve):
    """The curve as design D4 states it."""
    dz = min(max(dz / 100.0, 0.0), 0.5)
    if not curve >= 0.1:
        curve = 1.0
    x = (v / 255.0 - dz) / (1.0 - dz)
    if x <= 0.0:
        return 0
    if x >= 1.0:
        return 127
    return int(math.floor(127.0 * x**curve + 0.5))


@pytest.fixture(scope="module")
def curve(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        pytest.skip("no C compiler")
    d = tmp_path_factory.mktemp("pedals")
    src = d / "driver.c"
    exe = d / "driver"
    src.write_text(DRIVER)
    subprocess.run(
        [cc, "-std=c11", "-O1", "-I", os.path.dirname(CURVE_H), str(src), "-o", str(exe), "-lm"],
        check=True,
    )

    def run(cases, mode=None):
        args = ([mode] if mode else []) + [str(x) for case in cases for x in case]
        out = subprocess.run([str(exe), *args], check=True, capture_output=True, text=True)
        return [int(x) for x in out.stdout.split()]

    return run


def test_ends_and_dead_zone(curve):
    # Up, inside the dead zone (8% is v 20.4), the first step past it, and
    # full travel.
    assert curve([(0, 8, 1.0), (20, 8, 1.0), (22, 8, 1.0), (255, 8, 1.0)]) == [0, 0, 1, 127]
    # No dead zone: two XInput steps make one of the game's; full is 127 at
    # any curve.
    assert curve([(2, 0, 1.0), (255, 0, 2.5), (255, 50, 0.5)]) == [1, 127, 127]


def test_partial_travel_is_partial(curve):
    # The verification's three presses (design D4, tasks 3.1), linear.
    got = curve([(64, 0, 1.0), (128, 0, 1.0), (191, 0, 1.0)])
    assert got == [32, 64, 95]
    # Monotonic over the whole travel, at the default settings.
    seq = curve([(v, 8, 1.0) for v in range(256)])
    assert all(a <= b for a, b in zip(seq, seq[1:]))
    assert seq[-1] == 127


def test_curve_shapes_the_start(curve):
    linear, curved, soft = curve([(128, 0, 1.0), (128, 0, 2.0), (128, 0, 0.5)])
    assert curved < linear < soft


def test_matches_design(curve):
    cases = [
        (v, dz, c)
        for v in range(0, 256, 7)
        for dz in (0, 8, 25, 50, 70, -5)
        for c in (0.5, 1.0, 1.7, 3.0, 0.0)
    ]
    assert curve(cases) == [reference(*c) for c in cases]


def test_rate_follows_the_stock_steps(curve):
    # (t, prev, step, fall): a digital press ramps the throttle 0, 12, 24 ...
    # and the brake 0, 8, 16 ... as stock; a partial target is reached in
    # those steps and held.
    assert curve([(127, 0, 12, 1), (127, 120, 12, 1), (127, 0, 8, 0)], "rate") == [12, 127, 8]
    assert curve([(58, 48, 12, 1), (58, 58, 12, 1), (24, 30, 8, 0)], "rate") == [58, 58, 24]
    # The throttle's release falls 12 a frame and snaps to 0 below 12, as
    # the release path does; the brake's drops at once.
    assert curve([(0, 127, 12, 1), (0, 11, 12, 1), (30, 50, 12, 1)], "rate") == [115, 0, 38]
    assert curve([(0, 127, 8, 0), (5, -3, 8, 0)], "rate") == [0, 5]


def test_settings_have_env_rows_and_docs():
    mod = open(MOD_C).read()
    env_h = open(ENV_H).read()
    env_md = open(ENV_MD).read()
    names = re.findall(r'"(RECOMP_PEDALS[A-Z_]*)"', mod)
    assert sorted(names) == ["RECOMP_PEDALS", "RECOMP_PEDALS_CURVE", "RECOMP_PEDALS_DEAD_ZONE"]
    for n in names:
        assert f'"{n}"' in env_h, n
        assert f"`{n}`" in env_md, n
    assert "RENV_PEDALS_TRACE" in mod and '"pedals"' in env_h


def test_off_by_default():
    with open(DEFAULTS, "rb") as f:
        mods = tomllib.load(f)["mods"]
    assert mods["pedals.enable"] == "off"


def test_hook_slots():
    with open(GAME_TOML, "rb") as f:
        mods = tomllib.load(f)["mods"]
    for va in ("0x000D3800", "0x000D13A0"):
        assert va in mods["hook_functions"], va
        assert va in mods["no_st0"], va
