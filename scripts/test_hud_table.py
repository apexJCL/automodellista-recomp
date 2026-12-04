#!/usr/bin/env python3
"""Tests for the hud mod's table, config/hud.toml (openspec change
am-widescreen).

- every site's ret_va follows a direct call to one of the 2D library's
  entries (the calls src/hud_mod.c hands the layer) or to a wrapper, and
  every wrapper has a hook slot in game.toml, read against the
  analysis (analysis/disasm/: xrefs.json, functions.json and the listing);
- the [[projection]] and [[split]] rows (openspec change am-hud-fix):
  their fn has a hook slot and starts a function, a projection's caller
  follows a call to its fn and its chain follows calls to a wrapper;
- no duplicate sites, groups, projections or splits; known kinds and
  groups; every group used; a projection's group moves by an edge offset,
  a split's bounds are ordered (these structural checks need no
  analysis);
- the canvas and the layout are the ones src/hud_mod.c builds (design D2,
  D3), and its draw table names the entries game.toml hooks;
- config.default.toml ships the mod on and the two display keys;
- config/hook_functions.json agrees with game.toml [mods].

  uv run pytest scripts/test_hud_table.py

The analysis is not in the repository: the tests that read it skip without
it (run `./automodellista analyze`).
"""

import json
import os
import re
import sys

import pytest

tomllib = pytest.importorskip("tomllib")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
TABLE = os.path.join(ROOT, "config", "hud.toml")
GAME_TOML = os.path.join(ROOT, "game.toml")
DEFAULTS = os.path.join(ROOT, "packaging", "config.default.toml")
HOOK_JSON = os.path.join(ROOT, "config", "hook_functions.json")
MOD_C = os.path.join(ROOT, "src", "hud_mod.c")
ENV_H = os.path.join(ROOT, "src", "env", "recomp_env_game.h")
DISASM = os.path.join(ROOT, "analysis", "disasm")

# The 2D library's twelve entries (design D2), in src/hud_mod.c's order.
ENTRIES = [
    0x0010E180,
    0x0010E1E0,
    0x0010E210,
    0x0010E270,
    0x0010E2A0,
    0x0010E2D0,
    0x0010E300,
    0x0010E4B0,
    0x0010E540,
    0x0010E690,
    0x0010E6C0,
    0x0010E6F0,
]
KINDS = {"centre", "center", "left", "right", "proportional", "world", "stretch"}
# The kinds a [[projection]] row may take its offset from: the toolkit
# refuses the others (docs/runtime/config.md, "HUD table").
PROJECTION_KINDS = {"centre", "center", "left", "right"}

_LINE_RE = re.compile(r"^  0x([0-9A-Fa-f]{8})  ([0-9a-fA-F]+)\s")


def load(path=TABLE):
    with open(path, "rb") as f:
        return tomllib.load(f)


def hooked():
    with open(GAME_TOML, "rb") as f:
        g = tomllib.load(f)
    return {int(v, 16) for v in g["mods"]["hook_functions"]}


def struct_errors(doc):
    """The checks that need no analysis: one line per bad row."""
    errs = []
    groups = {}
    for g in doc.get("group", []):
        if g["name"] in groups:
            errs.append("group %s: duplicate" % g["name"])
        if g.get("kind") not in KINDS:
            errs.append("group %s: unknown kind %r" % (g["name"], g.get("kind")))
        # The toolkit refuses full on groups that already stretch or keep
        # their place (docs/runtime/config.md, "HUD table").
        if "full" in g:
            if g.get("kind") in ("stretch", "world"):
                errs.append("group %s: full is for groups that move or keep" % g["name"])
            elif g["full"] not in ("stretch", "keep"):
                errs.append("group %s: full must be stretch or keep" % g["name"])
        groups[g["name"]] = g
    seen, used = set(), set()
    for s in doc.get("site", []):
        ret = s["ret_va"]
        if ret in seen:
            errs.append("site 0x%08X: duplicate" % ret)
        seen.add(ret)
        if ("group" in s) == ("kind" in s):
            errs.append("site 0x%08X: needs a group or a kind, not both" % ret)
        if "group" in s:
            used.add(s["group"])
            if s["group"] not in groups:
                errs.append("site 0x%08X: unknown group %s" % (ret, s["group"]))
        if "kind" in s and s["kind"] not in KINDS:
            errs.append("site 0x%08X: unknown kind %r" % (ret, s["kind"]))
    names = set()
    for p in doc.get("projection", []):
        what = "projection %s" % p["name"]
        if p["name"] in names:
            errs.append("%s: duplicate" % what)
        names.add(p["name"])
        if p.get("order") not in ("row", "column"):
            errs.append("%s: order must be row or column" % what)
        g = groups.get(p.get("group"))
        if g is None:
            errs.append("%s: unknown group %s" % (what, p.get("group")))
        else:
            used.add(p["group"])
            if g.get("kind") not in PROJECTION_KINDS:
                errs.append("%s: group %s does not move by an edge offset" % (what, p["group"]))
    for sp in doc.get("split", []):
        what = "split %s" % sp["name"]
        if sp["name"] in names:
            errs.append("%s: duplicate" % what)
        names.add(sp["name"])
        x0, y0, x1, y1 = sp["bbox"]
        if not (x0 < x1 and y0 < y1):
            errs.append("%s: bbox out of order" % what)
        if not 8 <= sp["stride"] <= 256 or not 1 <= sp["count"] <= 1024:
            errs.append("%s: stride or count out of range" % what)
        if not sp["px_per_unit"] > 0:
            errs.append("%s: px_per_unit must be positive" % what)
    for name in groups:
        if name not in used:
            errs.append("group %s: no site uses it" % name)
    return errs


def entry_returns(disasm=DISASM, targets=ENTRIES):
    """The return address of every direct call to one of the targets."""
    targets = set(targets)
    with open(os.path.join(disasm, "xrefs.json"), encoding="utf-8") as f:
        froms = {
            int(x["from"], 16)
            for x in json.load(f)
            if x["type"] == "call" and int(x["to"], 16) in targets
        }
    out = set()
    asm = os.path.join(disasm, "asm")
    for name in sorted(os.listdir(asm)):
        with open(os.path.join(asm, name), encoding="utf-8", errors="replace") as f:
            for line in f:
                m = _LINE_RE.match(line)
                if m and int(m.group(1), 16) in froms:
                    out.add(int(m.group(1), 16) + len(m.group(2)) // 2)
    return out


def wrappers(doc):
    return [w["va"] for w in doc.get("wrapper", [])]


def hooked_fns(doc):
    """The functions the layer hooks for the table itself: wrappers,
    projections and splits. Each needs a slot in game.toml."""
    fns = set(wrappers(doc))
    fns |= {p["fn"] for p in doc.get("projection", [])}
    fns |= {sp["fn"] for sp in doc.get("split", [])}
    return fns


def row_errors(doc, rets):
    errs = struct_errors(doc)
    for s in doc.get("site", []):
        if s["ret_va"] not in rets:
            errs.append("site 0x%08X: does not follow a call to an entry" % s["ret_va"])
    return errs


def table_returns(doc):
    return entry_returns(targets=ENTRIES + wrappers(doc))


def test_canvas_and_layout():
    doc = load()
    assert doc["version"] == 1
    assert doc["canvas"] == {
        "w": 640,
        "h": 480,
        "origin": "top-left",
        "y": "down",
        "view": [0, 0, 640, 480],
        "target": "frame",
        "source": "fixed",
    }
    # hud_mod.c's quad: {x, y, u, v} f32, four vertices.
    assert doc["layout"] == {"stride": 16, "x_off": 0, "u_off": 8, "prim": 4}


def test_mod_hooks_the_entries():
    with open(MOD_C, encoding="utf-8") as f:
        src = f.read()
    vas = [int(v, 16) for v in re.findall(r"\{\s*(0x0010E[0-9A-Fa-f]{3})u?\s*,", src)]
    assert vas == ENTRIES
    assert set(ENTRIES) <= hooked()


def test_hook_json_matches_game_toml():
    # recomp reads config/hook_functions.json; analyze writes it from
    # game.toml [mods]. A game.toml edit without analyze leaves the slots
    # stale, so the two must agree.
    with open(GAME_TOML, "rb") as f:
        mods = tomllib.load(f)["mods"]
    with open(HOOK_JSON, encoding="utf-8") as f:
        js = json.load(f)["mods"]

    def vas(xs):
        return [int(v, 16) for v in xs]

    assert vas(js["hook_functions"]) == vas(mods["hook_functions"])
    assert vas(js["no_st0"]) == vas(mods.get("no_st0", []))
    assert vas(js.get("st0", [])) == vas(mods.get("st0", []))


def test_rows_are_well_formed():
    assert struct_errors(load()) == []


def test_bad_structure_fails():
    doc = load()
    first = doc["site"][0]["ret_va"]
    doc = dict(
        doc,
        group=list(doc["group"])
        + [
            {"name": "unused", "kind": "left"},
            {"name": "wfull", "kind": "world", "full": "stretch"},
            {"name": "badfull", "kind": "left", "full": "wide"},
        ],
        site=list(doc["site"])
        + [
            {"ret_va": first, "kind": "left"},
            {"ret_va": 0x00012346, "kind": "sideways"},
            {"ret_va": 0x00012347, "group": "nosuch"},
            {"ret_va": 0x00012348, "group": "left", "kind": "left"},
        ],
    )
    errs = "\n".join(struct_errors(doc))
    assert "0x%08X: duplicate" % first in errs
    assert "unknown kind 'sideways'" in errs
    assert "unknown group nosuch" in errs
    assert "0x00012348: needs a group or a kind" in errs
    assert "group unused: no site uses it" in errs
    assert "group wfull: full is for groups that move or keep" in errs
    assert "group badfull: full must be stretch or keep" in errs


def test_defaults_ship_the_mod_on():
    with open(DEFAULTS, "rb") as f:
        cfg = tomllib.load(f)
    assert cfg["mods"]["hud.enable"] == "on"
    assert cfg["display"]["aspect"] == "4:3"
    assert cfg["display"]["hud_aspect"] == "display"
    assert cfg["display"]["hud_margin"] == 0


def test_setting_env_has_a_row():
    # The mod API refuses a setting whose env names no row of the table.
    with open(MOD_C, encoding="utf-8") as f:
        envs = set(re.findall(r'"(RECOMP_[A-Z_]+)"', f.read()))
    with open(ENV_H, encoding="utf-8") as f:
        rows = set(re.findall(r'X\(\w+,\s*CONFIG,\s*"(RECOMP_[A-Z_]+)"', f.read()))
    assert envs == {"RECOMP_HUD"}
    assert envs <= rows


needs_analysis = pytest.mark.skipif(
    not os.path.isfile(os.path.join(DISASM, "xrefs.json")), reason="no analysis: run analyze"
)


def test_two_sided_calls_are_left_sites():
    # hud_mod.c mirrors a two-sided call's right pieces so the layer moves
    # them as left ones (design D5): the table must list it as left.
    with open(MOD_C, encoding="utf-8") as f:
        m = re.search(r"k_sides\[\]\s*=\s*\{([^}]*)\}", f.read())
    sides = [int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]+)u?", m.group(1))]
    doc = load()
    groups = {g["name"]: g["kind"] for g in doc["group"]}
    kinds = {s["ret_va"]: s.get("kind") or groups[s["group"]] for s in doc["site"]}
    assert sides
    for ret in sides:
        assert kinds.get(ret) == "left", "0x%08X" % ret


def test_wrappers_have_hook_slots():
    # The layer refuses a table whose wrapper, projection or split has no
    # hook slot.
    assert hooked_fns(load()) <= hooked()


def test_table_rows_are_no_st0():
    # None of the table's own hooks returns a float: without no_st0 the
    # walk's lost x87 depth breaks the post hook.
    with open(GAME_TOML, "rb") as f:
        no_st0 = {int(v, 16) for v in tomllib.load(f)["mods"]["no_st0"]}
    assert hooked_fns(load()) <= no_st0


def test_gauge_rows():
    # The gauge cluster moves as one (am-hud-fix design D4, D8): the gauge
    # camera's projection and the speed digits share the right group.
    doc = load()
    groups = {g["name"]: g["kind"] for g in doc["group"]}
    (cam,) = [p for p in doc["projection"] if p["name"] == "gauge_camera"]
    (digits,) = [s for s in doc["site"] if s["ret_va"] == 0x00022518]
    assert cam["group"] == digits["group"]
    assert groups[cam["group"]] == "right"


def test_gauge_camera_scope():
    # Only the race main loop's two calls of the screen camera move (design
    # D11): its other callers, the countdown's sign among them, set the
    # same camera for centred models. A chain entry that named the helper's
    # own call (0x0001C458) would match every one of them.
    doc = load()
    (cam,) = [p for p in doc["projection"] if p["name"] == "gauge_camera"]
    names = {w["va"]: w["name"] for w in doc["wrapper"]}
    assert names[0x0001C3B0] == "screen_camera"
    assert cam["chain"] == [0x0003C256, 0x0003C25D]


@needs_analysis
def test_gauge_camera_chain_is_the_race_loop():
    # Both chain entries return from sub_0003C120's calls of the screen
    # camera, and none from its other callers.
    rets = call_returns([0x0001C3B0])
    (cam,) = [p for p in load()["projection"] if p["name"] == "gauge_camera"]
    assert set(cam["chain"]) <= rets
    assert len(rets) > len(cam["chain"])


def test_tv_splits_nest():
    # The three TV meshes (design D7): the surround outside the bezel
    # outside the screen, all centred on x = 0, so one split moves them
    # by the same pad.
    doc = load()
    boxes = {sp["name"]: sp["bbox"] for sp in doc["split"]}
    s, b, i = boxes["tv_surround"], boxes["tv_bezel"], boxes["tv_screen"]
    assert s[0] < b[0] < i[0] and i[2] < b[2] < s[2]
    for x0, _, x1, _ in (s, b, i):
        assert x0 == -x1


def test_car_tv_splits():
    # The car-family TV (design D12): two nested pairs about x = 0, each a
    # 102- and a 186-vertex mesh with the same bounds, told apart by the
    # record's vertex count, at the rule screen's zoom (the main menu's).
    doc = load()
    rows = {sp["name"]: sp for sp in doc["split"]}
    outer = [rows["car_tv_outer_a"], rows["car_tv_outer_b"]]
    inner = [rows["car_tv_inner_a"], rows["car_tv_inner_b"]]
    for pair in (outer, inner):
        assert pair[0]["bbox"] == pair[1]["bbox"]
        assert sorted(r["count"] for r in pair) == [102, 186]
        assert pair[0]["bbox"][0] == -pair[0]["bbox"][2]
    o, i = outer[0]["bbox"], inner[0]["bbox"]
    assert o[0] < i[0] and i[2] < o[2] and o[1] < i[1] and i[3] < o[3]


def test_splits_name_the_vertex_count():
    # Every split row checks the record's count (+0x28), so no row reaches
    # past a shorter mesh's end, and same-bounds meshes keep their rows.
    for sp in load()["split"]:
        assert sp.get("count_at") == 0x28, sp["name"]


def test_bad_rows_new_kinds_fail():
    doc = load()
    cam = dict(doc["projection"][0])
    tv = dict(doc["split"][0])
    doc = dict(
        doc,
        group=list(doc["group"]) + [{"name": "prop", "kind": "proportional"}],
        projection=list(doc["projection"])
        + [
            dict(cam),
            dict(cam, name="p_prop", group="prop"),
            dict(cam, name="p_order", order="diagonal"),
            dict(cam, name="p_nosuch", group="nosuch"),
        ],
        split=list(doc["split"])
        + [
            dict(tv, name="s_box", bbox=[1, 0, -1, 1]),
            dict(tv, name="s_stride", stride=4),
            dict(tv, name="s_px", px_per_unit=0),
        ],
    )
    errs = "\n".join(struct_errors(doc))
    assert "projection gauge_camera: duplicate" in errs
    assert "projection p_prop: group prop does not move" in errs
    assert "projection p_order: order must be row or column" in errs
    assert "projection p_nosuch: unknown group nosuch" in errs
    assert "split s_box: bbox out of order" in errs
    assert "split s_stride: stride or count out of range" in errs
    assert "split s_px: px_per_unit must be positive" in errs


@needs_analysis
def test_rows_follow_entry_calls():
    doc = load()
    assert row_errors(doc, table_returns(doc)) == []


def call_returns(targets, disasm=DISASM):
    return entry_returns(disasm, targets)


@needs_analysis
def test_projection_scope_follows_calls():
    # caller is fn's [esp]: the return of a call to fn. Each chain entry is
    # a wrapper's [esp]: the return of a call to a wrapper (design D8).
    doc = load()
    for p in doc["projection"]:
        assert p["caller"] in call_returns([p["fn"]]), p["name"]
        for ret in p.get("chain", []):
            assert ret in call_returns(wrappers(doc)), "%s 0x%08X" % (p["name"], ret)


@needs_analysis
def test_hooked_fns_start_functions():
    with open(os.path.join(DISASM, "functions.json"), encoding="utf-8") as f:
        starts = {int(x["start"], 16) for x in json.load(f)}
    assert hooked_fns(load()) <= starts


@needs_analysis
def test_bad_rows_fail():
    rets = entry_returns()
    assert rets, "no call to the 2D library found"
    doc = load()
    one_off = min(rets) + 1
    doc = dict(doc, site=list(doc["site"]) + [{"ret_va": one_off, "kind": "left"}])
    errs = "\n".join(row_errors(doc, rets))
    assert "0x%08X: does not follow" % one_off in errs


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
