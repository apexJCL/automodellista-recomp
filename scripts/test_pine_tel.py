#!/usr/bin/env python3
"""Tests for scripts/am_pine_tel.py (openspec change am-jp-handling,
design D10): a fake PINE server over a synthetic EE memory, and the
recomp's [JP_TEL] lines read back to the same columns.

  uv run pytest scripts/test_pine_tel.py
"""

import csv
import io
import os
import re
import socket
import struct
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import am_pine_tel as tel  # noqa: E402


class FakePine:
    """PINE's Read8/16/32 over a bytearray, on a local port."""

    def __init__(self, mem):
        self.mem = mem
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.reads = 0
        self.t = threading.Thread(target=self.serve, daemon=True)
        self.t.start()

    def serve(self):
        c, _ = self.srv.accept()
        with c:
            while True:
                head = c.recv(4, socket.MSG_WAITALL)
                if len(head) < 4:
                    return
                size = struct.unpack("<I", head)[0]
                body = c.recv(size - 4, socket.MSG_WAITALL)
                out, o = b"", 0
                while o < len(body):
                    op, addr = struct.unpack_from("<BI", body, o)
                    o += 5
                    n = {0: 1, 1: 2, 2: 4}.get(op)
                    if n is None or addr + n > len(self.mem):
                        c.sendall(struct.pack("<IB", 5, 0xFF))
                        break
                    out += bytes(self.mem[addr : addr + n])
                    self.reads += 1
                else:
                    c.sendall(struct.pack("<IB", 5 + len(out), 0) + out)

    def close(self):
        self.srv.close()


def put_f(mem, addr, v):
    struct.pack_into("<f", mem, addr, v)


@pytest.fixture
def jp_mem():
    g = tel.BUILDS["jp"]
    mem = bytearray(0x600000)
    pl = 0x500000
    struct.pack_into("<I", mem, g["player_work"], 0x20000000 | pl)  # kseg1 pointer
    struct.pack_into("<I", mem, g["frame"], 1234)
    struct.pack_into("<H", mem, pl + g["car_id"], 17)
    mem[pl + 0x120] = 3
    put_f(mem, pl + 0x17C, 101.5)
    put_f(mem, pl + 0x150, 6200.0)
    put_f(mem, pl + 0x23C, 0.0125)
    put_f(mem, pl + 0x254, -0.25)
    for k, v in enumerate((10.0, 2.0, -30.0)):
        put_f(mem, pl + 0x60 + 4 * k, v)
    for k, v in enumerate((0.5, 0.0, 0.25)):
        put_f(mem, pl + 0x280 + 4 * k, v)
    put_f(mem, pl + 0x1AC, 1590.0)
    put_f(mem, pl + 0x1B0, 1721.0)
    return mem


def test_reads_a_row(jp_mem):
    srv = FakePine(jp_mem)
    try:
        p = tel.Pine(port=srv.port)
        frame, row = tel.read_row(p, "jp", "jp")
        p.close()
    finally:
        srv.close()
    assert frame == 1234
    assert row["car"] == 17 and row["gear"] == 3
    assert row["spd"] == pytest.approx(101.5)
    assert row["rpm"] == pytest.approx(6200.0)
    assert row["yaw"] == pytest.approx(0.0125)
    assert row["slip"] == pytest.approx(-0.25)
    assert (row["x"], row["y"], row["z"]) == pytest.approx((10.0, 2.0, -30.0))
    assert (row["vx"], row["vz"]) == pytest.approx((0.5, 0.25))
    assert (row["grip_f"], row["grip_r"]) == pytest.approx((1590.0, 1721.0))


def test_no_car_no_row(jp_mem):
    struct.pack_into("<I", jp_mem, tel.BUILDS["jp"]["player_work"], 0)
    srv = FakePine(jp_mem)
    try:
        p = tel.Pine(port=srv.port)
        assert tel.read_row(p, "jp", "jp") == (1234, None)
        p.close()
    finally:
        srv.close()


def test_capture_writes_one_row_per_frame(jp_mem):
    srv = FakePine(jp_mem)
    out = io.StringIO()
    try:
        p = tel.Pine(port=srv.port)
        n = tel.capture(p, "jp", 0.2, csv.DictWriter(out, tel.COLUMNS))
        p.close()
    finally:
        srv.close()
    # The counter never moved: one row.
    assert n == 1


def test_a_refused_read(jp_mem):
    srv = FakePine(jp_mem[:0x1000])
    try:
        p = tel.Pine(port=srv.port)
        with pytest.raises(tel.PineError):
            tel.read_row(p, "jp", "jp")
        p.close()
    finally:
        srv.close()


LOG = """\
[metal] present #300: surface 0x00BAC000
[JP_TEL] f=10589 mode=jp car=450 gear=2 spd=0.4500 rpm=1833.63 yaw=0.0208455 slip=-1.4880848 pos=2244.2495,16.3083,517.0844 vel=-0.09498,0.00000,0.00576 grip=1272.55/1376.51
[JP_TEL] frame=3930 car=0x008B6340 course=1 grade=1 load=753.9/816.1 us=1439.68/1558.55 jp=1590.01/1721.30
[JP_TEL] calls frame=12600 root=brake_func per car and frame: 0=0 1=4800 2=0 3+=0 unmatched=0
[JP_TEL] info f=10832 pl=0x008B8620 va=0x00904AC0 n=4 hex=49000000
[JP_TEL] player f=11948 pl=0x008B6340 va=0x008B6340 n=4 hex=00000000
"""


def test_from_log():
    rows = list(tel.from_log(io.StringIO(LOG)))
    assert len(rows) == 1
    r = rows[0]
    assert list(r) == tel.COLUMNS
    assert (r["frame"], r["mode"], r["car"], r["gear"]) == (10589, "jp", 450, 2)
    assert r["slip"] == pytest.approx(-1.4880848)
    # The Xbox struct keeps the yaw rate per second; the CSV per frame.
    assert r["yaw"] == pytest.approx(0.0208455 / 60.0)
    assert (r["x"], r["z"], r["vx"], r["grip_r"]) == pytest.approx(
        (2244.2495, 517.0844, -0.09498, 1376.51)
    )


def test_the_recomp_writes_the_same_fields():
    # jp_mod.c's write_tel reads the car id, then FIELDS' offsets in order,
    # then the engine's bytes (eng=, which PCSX2's rows do not carry), then
    # the wheels' angle (steer=, task 4.1).
    src = os.path.join(HERE, "..", "src", "jp_handling", "jp_mod.c")
    with open(src, encoding="utf-8") as f:
        text = f.read()
    body = text[text.index("static void write_tel(void)") :]
    body = body[: body.index("\n}\n")]
    offs = [int(h, 16) for h in re.findall(r"JPX\(0x([0-9A-F]+)\)", body)]
    assert offs == [0x6F6] + [o for _, o, _ in tel.FIELDS] + [
        0x122,
        0x123,
        0x130,
        0x133,
        0x140,
        0x154,
        0x5FC,
    ]


def test_main_without_pine(capsys):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    assert tel.main(["--build", "jp", "--port", str(port), "--seconds", "0.1"]) == 1
    assert "no PINE" in capsys.readouterr().err
