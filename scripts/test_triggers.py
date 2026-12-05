#!/usr/bin/env python3
"""Tests for the triggers mod, src/triggers_mod.c (openspec change
am-trigger-layout).

- config.default.toml ships the key on, the descriptor's default is off;
- the setting's env names a row of src/env/recomp_env_game.h;
- the hooked function has a hook slot in game.toml and is no_st0;
- with the dump: the preset table the mod reads holds type C with the
  right trigger on accelerate and the left on brake, and type A with A
  and X (design D1); sub_000E7360 copies type A's column into both
  players' records and ends in a tail jump to sub_000E68E0 (the post the
  mod hooks runs after both).

  uv run pytest scripts/test_triggers.py

The dump is not in the repository: the tests that read it skip without it.
"""

import os
import re
import struct

import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
GAME_TOML = os.path.join(ROOT, "game.toml")
DEFAULTS = os.path.join(ROOT, "packaging", "config.default.toml")
MOD_C = os.path.join(ROOT, "src", "triggers_mod.c")
ENV_H = os.path.join(ROOT, "src", "env", "recomp_env_game.h")
XBE = os.path.join(ROOT, "game_files", "default.xbe")

# The mask table's indices (0x393A10): 0 A, 1 B, 2 X, ..., 4 LT, 5 RT.
BTN_A, BTN_X, BTN_LT, BTN_RT = 0, 2, 4, 5


def mod_source():
    with open(MOD_C, encoding="utf-8") as f:
        return f.read()


def define(name):
    m = re.search(r"#define\s+%s\s+(0x[0-9A-Fa-f]+|\d+)u?" % name, mod_source())
    assert m, name
    return int(m.group(1), 0)


def test_defaults_ship_on_built_in_off():
    # Players get type C from config.default.toml; a run that reads no
    # config file (RECOMP_CONFIG=none: goldens, benches) falls back to the
    # descriptor's def, which must be off so it stays stock (design D4).
    with open(DEFAULTS, "rb") as f:
        cfg = tomllib.load(f)
    m = re.search(r"\[SET_ENABLE\].*?k_offon \}", mod_source(), re.S)
    fields = [v.strip() for v in m.group(0).split(",")]
    default = int(fields[fields.index("XBOX_SET_ENABLE") + 1])
    assert default == 0
    assert cfg["mods"]["triggers.enable"] == "on"


def test_setting_env_has_a_row():
    envs = set(re.findall(r'"(RECOMP_[A-Z_]+)"', mod_source()))
    with open(ENV_H, encoding="utf-8") as f:
        rows = set(re.findall(r'X\(\w+,\s*CONFIG,\s*"(RECOMP_[A-Z_]+)"', f.read()))
    assert envs == {"RECOMP_TRIGGERS"}
    assert envs <= rows


def test_hook_has_a_slot():
    with open(GAME_TOML, "rb") as f:
        mods = tomllib.load(f)["mods"]
    va = define("VA_DEFAULTS")
    assert va in {int(v, 16) for v in mods["hook_functions"]}
    assert va in {int(v, 16) for v in mods["no_st0"]}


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


needs_dump = pytest.mark.skipif(not os.path.isfile(XBE), reason="no dump: game_files/default.xbe")


@needs_dump
def test_presets():
    rd = xbe_reader()
    rows = define("N_ROWS")
    table = rd(define("VA_PRESETS"), rows * 4)

    def cell(row, t):
        return table[row * 4 + t]

    a, c = define("TYPE_A"), define("TYPE_C")
    acc, brk, typ = define("ROW_ACCEL"), define("ROW_BRAKE"), define("ROW_TYPE")
    assert (cell(typ, a), cell(typ, c)) == (a, c)
    assert (cell(acc, c), cell(brk, c)) == (BTN_RT, BTN_LT)
    assert (cell(acc, a), cell(brk, a)) == (BTN_A, BTN_X)
    assert (define("BTN_RT"), define("BTN_LT")) == (BTN_RT, BTN_LT)


@needs_dump
def test_defaults_copy_type_a():
    # sub_000E7360 starts with push esi; mov esi, 0x918CCC (player 0's
    # wheel record); then mov eax, <presets> (column 0, type A).
    rd = xbe_reader()
    code = rd(define("VA_DEFAULTS"), 0x10)
    assert code[:2] == b"\x56\xbe"
    assert struct.unpack_from("<I", code, 2)[0] == define("VA_CONTROLS") + 0xC
    assert code[9] == 0xB8
    assert struct.unpack_from("<I", code, 10)[0] == define("VA_PRESETS") + define("TYPE_A")


@needs_dump
def test_defaults_cover_both_players_and_tail_jump():
    # The loop steps 0x24 a player and stops at 0x918D14 (two players), and
    # the function leaves through jmp sub_000E68E0 at +0x5B.
    rd = xbe_reader()
    va = define("VA_DEFAULTS")
    code = rd(va, 0x60)
    assert code[0x52:0x54] == b"\x81\xfe"
    bound = struct.unpack_from("<I", code, 0x54)[0]
    assert bound == 0x00918D14
    assert bound == define("VA_CONTROLS") + 0xC + define("N_PLAYERS") * define("CONTROLS_SIZE")
    assert code[0x5B] == 0xE9
    rel = struct.unpack_from("<i", code, 0x5C)[0]
    assert va + 0x60 + rel == 0x000E68E0
