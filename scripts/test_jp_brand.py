#!/usr/bin/env python3
""" "Auto Modellista: International" (openspec change am-jp-handling, design
D13): jp_brand.c, which the JP handling mod hands the title logo's tiles
and the title call's reads, run on synthetic input through
scripts/c/jp_brand_check.c. The tile loses "U.S.-tuned" and gets
"international" in its own gold, leaving everything off the arc alone; the
call's frames from the cut to the clip's end read as zero for any piece
size that keeps the header whole, and only when the header is the clip's.
Needs a C compiler only, no game file.

  uv run pytest scripts/test_jp_brand.py
"""

import os
import re
import subprocess

import pytest
from test_jp_friction_us import compiler

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src", "jp_handling")
HARNESS = os.path.join(HERE, "c", "jp_brand_check.c")


def test_jp_brand(tmp_path):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path / "jp_brand_check")
    cmd = cc.split() + ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", SRC, "-o", exe]
    cmd += [HARNESS, os.path.join(SRC, "jp_brand.c"), "-lm"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    p = subprocess.run([exe], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "0 failed" in p.stdout


def test_brand_never_fails_the_mod():
    """The branding degrades, never fails init (review of M5): a toolkit
    that refuses host_image or file_read (full slots) keeps the U.S. title
    with a line, and the handling runs on. jp_mod.c needs the toolkit's
    runtime and guest memory, so this reads its source: brand_init returns
    nothing for init to test, and brand_image answers only once both
    entries are in."""
    with open(os.path.join(SRC, "jp_mod.c"), encoding="utf-8") as f:
        src = f.read()
    defs = re.findall(r"^static (\w+) brand_init\(", src, re.M)
    assert defs and all(d == "void" for d in defs), defs
    calls = re.findall(r"^(.*)\bbrand_init\(api\)", src, re.M)
    assert calls == ["    "], calls
    image = src[src.index("static int brand_image(") :]
    image = image[: image.index("\n}\n")]
    assert "s_brand_api" in image
