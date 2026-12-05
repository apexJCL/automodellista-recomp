#!/usr/bin/env python3
"""Tests for the texture pack's tables (openspec change texture-pack):
game.toml [enhance.textures] and config/enhance-textures.toml.

- the sources, the archives and the readers' keys are the ones design D1 to
  D3 found (afs with lz16w and offsets, TIM2 alpha as stored, the 16-bit
  CLUTs left to their recolour entries);
- each texture family of the survey's census falls in exactly the class
  design D6 gives it, by the CLI's precedence (font, text, ui, world), and
  every pattern takes at least one of them;
- the tracked config holds names and numbers only, never a program.

  uv run pytest scripts/test_enhance_textures.py

The names are made up from the census's file names (notes in the
workspace), never read from the game's files.
"""

import fnmatch
import os

import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (picture name, class) per family of the census (design D6).
FAMILIES = [
    ("src/afs/afs01_xu.afs/font.bin/0", "font"),
    ("src/afs/afs01_xu.afs/demo01_xu.bin/3", "text"),
    ("src/afs/afs01_xj.afs/dm_car0a_xj.bin/2/clut", "text"),
    ("src/afs/afs01_xp.afs/tune03_xp.bin/0", "text"),
    ("src/afs/afs01_xu.afs/dm01_spr_e.bin/0", "text"),
    ("src/afs/afs01_xu.afs/dm04_spr_k.bin/0", "text"),
    ("src/afs/afs01_xu.afs/dm04_spr_n.bin/0", "text"),
    ("src/afs/afs01_xu.afs/menu_item00_xu.bin/1", "text"),
    ("src/afs/afs01_xu.afs/stg003_e.bin/2", "text"),
    ("src/afs/afs01_xu.afs/demo2e.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/dm02_spr.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/pad_spr_xb.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/cap_logo_spr.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/loading.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/nintendo.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/yn00tex.bin", "ui"),
    ("src/afs/afs01_xu.afs/mtr_450.bin/0", "ui"),
    ("src/afs/afs01_xu.afs/cockpit.bin/5", "ui"),
    ("src/afs/afs01_xu.afs/stg001xb_q.bin/18", "world"),
    ("src/afs/afs01_xu.afs/stg013ab.bin/4/clut", "world"),
    ("src/afs/afs01_xu.afs/test_stgxb.bin/1", "world"),
    ("src/afs/afs01_xu.afs/car450.bin/27", "world"),
    ("src/afs/afs01_xu.afs/car_com.bin/0", "world"),
    ("src/afs/afs01_xu.afs/car_ch_wheel.bin/160/clut", "world"),
    ("src/afs/afs01_xu.afs/_x_envtex01.bin/2", "world"),
    ("src/afs/afs01_xu.afs/_x_effect.bin/1", "world"),
    ("src/afs/afs01_xu.afs/stg_eft.bin/3", "world"),
    ("src/afs/afs01_xu.afs/rain.bin/0", "world"),
    ("src/afs/afs01_xu.afs/ncw_tex000.bin/1", "world"),
    ("src/afs/afs02.afs/rs_deftex_xbox.bin/2", "world"),
]
ORDER = ("font", "text", "ui", "world")


def _table():
    with open(os.path.join(ROOT, "game.toml"), "rb") as f:
        return tomllib.load(f)["enhance"]["textures"]


def _class_of(name, classes):
    for c in ORDER:
        if any(fnmatch.fnmatchcase(name, p) for p in classes.get(c, [])):
            return c
    return None


def test_the_readers_are_the_surveys():
    t = _table()
    assert t["sources"] == ["afs", "dump"]
    assert t["codec"] == "lz16w" and t["split"] == "offsets"
    assert t["tim2_alpha"] == "as-is" and t["tim2_clut16"] == "none"
    # The game opens every region's afs01 and reads its language's.
    assert sorted(a for a in t["afs"] if "afs01" in a) == [
        "src/afs/afs01_xj.afs",
        "src/afs/afs01_xp.afs",
        "src/afs/afs01_xu.afs",
    ]


def test_each_family_has_its_class():
    classes = _table()["classes"]
    got = {n: _class_of(n, classes) for n, _ in FAMILIES}
    assert got == {n: c for n, c in FAMILIES}


def test_every_pattern_takes_a_family():
    classes = _table()["classes"]
    names = [n for n, _ in FAMILIES]
    for c, pats in classes.items():
        for p in pats:
            assert any(fnmatch.fnmatchcase(n, p) for n in names), (c, p)


def test_patterns_are_lower_case_with_slashes():
    t = _table()
    for pats in list(t["classes"].values()) + [t["preview"]]:
        for p in pats:
            assert p == p.lower() and "\\" not in p, p


def test_the_tracked_config_names_no_program():
    with open(os.path.join(ROOT, "config", "enhance-textures.toml"), "rb") as f:
        doc = tomllib.load(f)
    assert doc["schema"] == 1
    for table in doc.get("upscaler", {}).values():
        for k in ("template", "binary", "path", "model", "model_dir"):
            assert k not in table


def test_the_treatment_is_the_users():
    # The HUD and font through xBR 4x, the text sheets at 2x (design D11),
    # the world through high-fidelity-4x sharpened (D10).
    with open(os.path.join(ROOT, "config", "enhance-textures.toml"), "rb") as f:
        cls = tomllib.load(f)["class"]
    for c in ("ui", "font"):
        assert cls[c] == {"scale": 4, "upscaler": "xbr", "mips": "guest"}, c
    assert cls["text"] == {"scale": 2, "upscaler": "xbr", "mips": "guest"}
    assert cls["world"]["upscaler"] == "high-fidelity-4x"
    assert cls["world"]["sharpen"] == {"radius": 1, "amount": 0.75}
