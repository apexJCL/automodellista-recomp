#!/usr/bin/env python3
"""The jp_handling mod's roots agree across game.toml [mods],
config/hook_functions.json and src/jp_handling/jp_mod.c's k_roots
(openspec change am-jp-handling, design D3 and D4): every root the mod
names has a slot, returns nothing (no_st0) and pops nothing (ret 0).

  uv run pytest scripts/test_jp_roots.py
"""

import json
import os
import re

import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


def k_roots():
    with open(os.path.join(ROOT, "src", "jp_handling", "jp_mod.c"), encoding="utf-8") as f:
        text = f.read()
    body = text[text.index("static const struct root k_roots[] = {") :]
    body = body[: body.index("};")]
    defs = dict(re.findall(r"#define (VA_\w+)\s+0x([0-9A-F]+)u", text))
    out = []
    for va, name, arg in re.findall(r'\{ (\w+), "(\w+)", (ARG_\w+) \}', body):
        out.append((int(defs[va] if va in defs else va.rstrip("u"), 16), name, arg))
    return out


def test_every_root_has_a_void_slot():
    with open(os.path.join(ROOT, "game.toml"), "rb") as f:
        mods = tomllib.load(f)["mods"]
    slots = [int(v, 16) for v in mods["hook_functions"]]
    no_st0 = {int(v, 16) for v in mods["no_st0"]}
    with open(os.path.join(ROOT, "config", "hook_functions.json"), encoding="utf-8") as f:
        funcs = {int(x["va"], 16): x for x in json.load(f)["functions"]}
    roots = k_roots()
    assert len(roots) == 17
    vas = [va for va, _, _ in roots]
    assert len(set(vas)) == len(vas)
    # Every root has a slot. They follow the other mods' slots in game.toml's
    # order, but for brake_func (R7), which the pedals mod lists first: one
    # slot, both mods' callbacks chained on it. Last come the ones that are
    # not roots: parts_data_sub's (the car select's stock parts) and the JP
    # records' three.
    others = not_roots()
    assert len(set(slots)) == len(slots)
    assert all(va in slots for va in vas)
    shared = {0x000D13A0}  # brake_func, the pedals mod's slot too
    own = [va for va in vas if va not in shared]
    assert slots[-len(own) - len(others) : -len(others)] == own
    assert slots[-len(others) :] == [va for _, va in others]
    for va, name, _ in roots + [(va, name, None) for name, va in others]:
        assert va in no_st0, name
        assert funcs[va]["ret_pop"] == 0 and funcs[va]["x87"] is False, name


def not_roots():
    with open(os.path.join(ROOT, "src", "jp_handling", "jp_mod.c"), encoding="utf-8") as f:
        text = f.read()
    names = ("PARTS_DATA_SUB", "RANKING_DEFAULT", "GAME_LOAD_SET", "GAME_SAVE_SET")
    return [(n, int(re.search(r"#define VA_%s\s+0x([0-9A-F]+)u" % n, text)[1], 16)) for n in names]
