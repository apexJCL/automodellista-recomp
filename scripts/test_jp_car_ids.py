#!/usr/bin/env python3
"""The nine Xbox-only cars' drivetrain in JP mode (openspec change
am-jp-handling, design D9.1 and D10 "ITEM"): xbox_only_car in
src/jp_handling/jp_mod.c picks them by car id, past the JP disc's
car_status_tbl, and the Xbox-only cars setting (xbox_cars) picks which of
R4 (driving_force_control), R8's rpm_control_for_speed and the free-rev
step at the race start stay the Xbox's. The default, xbox, keeps all
three: on JP's traction control and rpm the Viper topped out near 230-260
km/h at Suzuka; on the Xbox's it reaches 6th.

  uv run pytest scripts/test_jp_car_ids.py
"""

import os
import re
import struct

import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
MOD_C = os.path.join(ROOT, "src", "jp_handling", "jp_mod.c")
TABLES_H = os.path.join(ROOT, "src", "jp_handling", "jp_tables.h")
XBE = os.path.join(ROOT, "game_files", "default.xbe")
ENV_H = os.path.join(ROOT, "src", "env", "recomp_env_game.h")
ENV_MD = os.path.join(ROOT, "docs", "env.md")
DEFAULTS = os.path.join(ROOT, "packaging", "config.default.toml")

# The 69 *_status structs (design D1): 912 bytes each from 0x32C7D8, and
# the Xbox's car_status_tbl, the U.S. disc's 510 entries.
STATUS_BASE, STATUS_SIZE, STATUSES = 0x32C7D8, 0x390, 69
XBOX_CAR_IDS = 510
# The nine cars the JP disc lacks (design D9.1): acu_b_00, hyu_a_00,
# hyu_b_00, che_a_00, che_a_01, for_a_00, for_a_01, dod_a_00, she_a_00.
XBOX_ONLY = (340, 360, 370, 390, 391, 420, 421, 450, 480)
# Each value of the setting: is (R4, R8, the free-rev step) the Xbox's?
# D10 "ITEM" measured each on the Viper.
PATHS = {
    "xbox": (True, True, True),
    "xbox_traction": (True, True, False),
    "jp_engine": (False, False, False),
    "xbox_engine": (False, True, True),
}


def source(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def define(text, name):
    m = re.search(r"#define\s+%s\s+(0x[0-9A-Fa-f]+|\d+)u?\b" % name, text)
    assert m, name
    return int(m.group(1), 0)


def body(text, signature):
    rest = text[text.index(signature + "\n{") :]
    return rest[: rest.index("\n}\n")]


def test_the_nine_are_the_ids_past_the_jp_discs_table():
    text = source(MOD_C)
    assert define(text, "CAR_IDS") == define(source(TABLES_H), "JP_CAR_IDS")
    assert define(text, "CAR_IDS") <= min(XBOX_ONLY)
    assert define(text, "XBOX_CAR_IDS") == XBOX_CAR_IDS
    pick = body(text, "static int xbox_only_car(const uint8_t *pl)")
    assert re.search(r"\(uint32_t\)id >= CAR_IDS", pick)
    # The race's override puts every car on entry 30, a JP car.
    assert "0x117u" in pick
    # jp_engine runs JP's R8 on their own Xbox words: past 330.
    status = body(text, "static uint32_t car_status_of(uint32_t info)")
    assert "(uint32_t)id >= XBOX_CAR_IDS" in status


def setting():
    text = source(MOD_C)
    m = re.search(r"\[SET_XBOX_CARS\] = \{(.*?)\},\n", text, re.S)
    assert m
    fields = m.group(1)
    choices = re.search(r"k_xbox_cars\[\] = \{(.*?)\};", text, re.S).group(1)
    names = re.findall(r'"(\w+)"', choices)
    xc = re.search(r"enum \{ (XC_\w+(?:, XC_\w+)*) \};", text).group(1).split(", ")
    return text, fields, names, xc


def test_the_setting_parses():
    text, fields, names, xc = setting()
    assert names == list(PATHS)
    assert xc[: len(names)] == ["XC_XBOX", "XC_TRACTION", "XC_JP_ENGINE", "XC_ENGINE"]
    assert xc[len(names)] == "XC_N"
    assert re.match(
        r'\s*"xbox_cars", NULL, "RECOMP_AM_JP_XBOX_CARS", NULL, "Xbox-only cars"', fields
    )
    assert re.search(r"XBOX_SET_ENUM, ENHANCE_LIVE, 0, XC_XBOX, 0, 0, 0, k_xbox_cars", fields)
    assert "SET_XBOX_CARS, SET_N" in text
    assert re.search(r'X\(AM_JP_XBOX_CARS, CONFIG, "RECOMP_AM_JP_XBOX_CARS"', source(ENV_H))
    assert "`RECOMP_AM_JP_XBOX_CARS`" in source(ENV_MD)
    with open(DEFAULTS, "rb") as f:
        assert tomllib.load(f)["mods"]["jp_handling.xbox_cars"] in names


def test_the_default_is_the_xbox_drivetrain():
    text, fields, names, xc = setting()
    assert names[xc.index("XC_XBOX")] == "xbox"
    assert "static int s_xbox_cars = XC_XBOX;" in text
    with open(DEFAULTS, "rb") as f:
        assert tomllib.load(f)["mods"]["jp_handling.xbox_cars"] == "xbox"
    # An unknown value falls back to the default.
    start = body(text, "static void pre_race_start(struct xbox_mod_call *c, void *user)")
    assert re.search(r"if \(xc < 0 \|\| xc >= XC_N\)\s*xc = XC_XBOX;", start)


def picks(text, fn, value, xc):
    """Evaluates fn's test of s_xbox_cars, for an Xbox-only car."""
    expr = re.search(r"return (.*?) && xbox_only_car\(pl\);", body(text, fn), re.S).group(1)
    env = {name: i for i, name in enumerate(xc)}
    env["s_xbox_cars"] = value
    return eval(expr.replace("||", " or ").replace("&&", " and "), {}, env)


@pytest.mark.parametrize("value", list(PATHS))
def test_each_value_picks_its_path(value):
    text, fields, names, xc = setting()
    got = tuple(
        picks(text, "static int %s(const uint8_t *pl)" % fn, names.index(value), xc)
        for fn in ("xbox_traction", "xbox_rpm", "xbox_step")
    )
    assert got == PATHS[value]


@pytest.mark.parametrize(
    "signature, pick",
    [
        ("static void pre_driving_force(struct xbox_mod_call *c, void *user)", "xbox_traction"),
        ("static void pre_rpm_for_speed(struct xbox_mod_call *c, void *user)", "xbox_rpm"),
    ],
)
def test_r4_and_r8_leave_the_picked_cars_to_the_xbox(signature, pick):
    # Returning before the port, with skip unset, runs the Xbox routine.
    fn = body(source(MOD_C), signature)
    first = re.search(r"\n    if \((.*?)\)\n        return;", fn, re.S)
    assert first and "%s(pl)" % pick in first.group(1)
    assert fn.index("%s(pl)" % pick) < fn.index("c->skip = 1")


def test_the_step_follows_the_pick():
    fn = body(source(MOD_C), "static void pre_race_start(struct xbox_mod_call *c, void *user)")
    write = re.search(r"if \(([^\n]*)\)\n\s*jp_wf\(g\(pl\), JPX\(0x154\), 2\.0f\);", fn)
    assert write and "!xbox_step(g(pl))" in write.group(1)
    # The pick is latched before the step is written.
    assert fn.index("s_xbox_cars = xc;") < fn.index("xbox_step(g(pl))")
    # Every log names the pick: the first JP race's too, on the default.
    assert re.search(r"if \(xc != s_xbox_cars \|\| !s_xbox_cars_told\)\s*s_api->log", fn)
    assert "s_xbox_cars_told = 1;" in fn


def xbe_reader():
    with open(XBE, "rb") as f:
        d = f.read()
    base = struct.unpack_from("<I", d, 0x104)[0]
    n = struct.unpack_from("<I", d, 0x11C)[0]
    sh = struct.unpack_from("<I", d, 0x120)[0] - base
    secs = [struct.unpack_from("<IIIII", d, sh + i * 56)[1:] for i in range(n)]

    def rd(va, size):
        for sva, vsize, raw, rsize in secs:
            if sva <= va and va + size <= sva + min(vsize, rsize):
                return d[raw + va - sva : raw + va - sva + size]
        raise KeyError(hex(va))

    return rd


def is_status(va):
    off = va - STATUS_BASE
    return 0 <= off < STATUSES * STATUS_SIZE and off % STATUS_SIZE == 0


@pytest.mark.skipif(not os.path.isfile(XBE), reason="no dump: game_files/default.xbe")
def test_ids_past_the_jp_table_reach_exactly_the_nine():
    text = source(MOD_C)
    jp_ids = define(text, "CAR_IDS")
    rd = xbe_reader()
    n = XBOX_CAR_IDS
    tbl = struct.unpack("<%dI" % (n + 1), rd(define(text, "VA_CAR_STATUS_TBL"), 4 * (n + 1)))
    assert all(is_status(va) for va in tbl[:n])
    assert not is_status(tbl[n])
    jp_reach = set(tbl[:jp_ids])
    first = {}
    for car, va in enumerate(tbl[:n]):
        first.setdefault(va, car)
    assert sorted(car for va, car in first.items() if va not in jp_reach) == list(XBOX_ONLY)
