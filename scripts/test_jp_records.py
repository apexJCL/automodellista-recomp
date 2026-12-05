#!/usr/bin/env python3
"""The JP records file (openspec change am-jp-handling, task 5.2, design
D9.3): jp_records_file.c, which jp_mod.c writes and reads the JP times
through, run in a temp dir by scripts/c/jp_records_check.c. A write
replaces the file in one step (no moment with no file), and a read falls
back to jp_records.tmp when jp_records is missing. Needs a C compiler only.

  uv run pytest scripts/test_jp_records.py
"""

import os
import subprocess

import pytest
from test_jp_friction_us import compiler

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src", "jp_handling")
HARNESS = os.path.join(HERE, "c", "jp_records_check.c")


def test_jp_records(tmp_path):
    cc = compiler()
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path / "jp_records_check")
    cmd = cc.split() + ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", SRC, "-o", exe]
    cmd += [HARNESS, os.path.join(SRC, "jp_records_file.c")]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    d = tmp_path / "hdd"
    d.mkdir()
    p = subprocess.run([exe, str(d)], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "0 failed" in p.stdout
