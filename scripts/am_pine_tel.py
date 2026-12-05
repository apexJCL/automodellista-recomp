#!/usr/bin/env python3
"""The reference side of the jp_handling A/B (openspec change
am-jp-handling, design D10): the player's car, each frame, read from a
PS2 Auto Modellista in PCSX2 over its PINE interface, as CSV. The same
columns come from the recomp's RECOMP_TRACE=jp_tel lines (--from-log), so
the JP disc in PCSX2, the U.S. disc in PCSX2 and the recomp in either mode
line up column for column.

  # PCSX2: Settings > Advanced > PINE on, slot 28011 (EnablePINE and
  # PINESlot under [EmuCore] in PCSX2.ini); then, on the same machine or
  # through `ssh -L 28011:127.0.0.1:28011 <pc>`:
  uv run python scripts/am_pine_tel.py --build jp --seconds 120 --out jp.csv
  uv run python scripts/am_pine_tel.py --from-log recomp.log --out xbox.csv

Every field is at the same offset in the JP and U.S. player structs but
the car id (src/jp_handling/jp_player_map.h), and the recomp's Xbox struct
is the U.S. one. One field differs in unit: the yaw rate is per frame on
the JP disc and per second on the U.S. one; the CSV's yaw is rad/frame on
every side. A row is written when the game's frame counter (flFrame)
moves and player_work's first slot holds a car. Standard library only.
"""

import argparse
import csv
import re
import socket
import struct
import sys
import time

# Each build's globals, from the symbol tables both PS2 ELFs ship.
BUILDS = {
    # player_work: the eight cars' player structs; flFrame: the frame count.
    # yaw: what +0x23C holds per rad/frame. JP keeps the yaw rate per
    # frame (set_angle_alpha_to_angle_speed); the U.S. code, and so the
    # Xbox, per second (euler_method; measured: the field is 60x the
    # course rate less the slip rate, against 1x on the JP disc).
    "jp": {"player_work": 0x40C750, "frame": 0x40B694, "car_id": 0x6F6, "yaw": 1.0},
    "us": {"player_work": 0x53F170, "frame": 0x3B53D8, "car_id": 0x706, "yaw": 60.0},
}
XBOX_YAW = 60.0  # the recomp's struct is the U.S. one

# (column, offset, kind): f a float, b a byte; the car id is per build.
FIELDS = (
    ("gear", 0x120, "b"),
    ("spd", 0x17C, "f"),
    ("rpm", 0x150, "f"),
    ("yaw", 0x23C, "f"),
    ("slip", 0x254, "f"),
    ("x", 0x60, "f"),
    ("y", 0x64, "f"),
    ("z", 0x68, "f"),
    ("vx", 0x280, "f"),
    ("vy", 0x284, "f"),
    ("vz", 0x288, "f"),
    ("grip_f", 0x1AC, "f"),
    ("grip_r", 0x1B0, "f"),
)
COLUMNS = ["frame", "mode", "car"] + [f[0] for f in FIELDS]

# PINE (PCSX2's IPC): a message is its u32 size, this included, then the
# commands back to back; the answer is its u32 size, a u8 result (0 ok),
# then each command's data in order.
PINE_READ8, PINE_READ16, PINE_READ32 = 0, 1, 2
PINE_OK = 0
EE_MASK = 0x1FFFFFFF  # the EE's kseg mirrors of main memory


class PineError(Exception):
    pass


class Pine:
    def __init__(self, host="127.0.0.1", port=28011, timeout=2.0):
        self.s = socket.create_connection((host, port), timeout=timeout)

    def close(self):
        self.s.close()

    def _recv(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                raise PineError("PINE closed the connection")
            buf += chunk
        return buf

    def batch(self, reads):
        """reads: [(opcode, address)]; returns their values in order."""
        body = b"".join(struct.pack("<BI", op, addr & EE_MASK) for op, addr in reads)
        self.s.sendall(struct.pack("<I", 4 + len(body)) + body)
        size = struct.unpack("<I", self._recv(4))[0]
        reply = self._recv(size - 4)
        if not reply or reply[0] != PINE_OK:
            raise PineError("PINE refused the read (result %r)" % (reply[:1],))
        out, o = [], 1
        for op, _ in reads:
            n = {PINE_READ8: 1, PINE_READ16: 2, PINE_READ32: 4}[op]
            out.append(int.from_bytes(reply[o : o + n], "little"))
            o += n
        return out


def as_float(u32):
    return struct.unpack("<f", struct.pack("<I", u32))[0]


def read_row(pine, build, mode):
    """The row for this frame, or None while player_work has no car."""
    g = BUILDS[build]
    frame, pl = pine.batch([(PINE_READ32, g["frame"]), (PINE_READ32, g["player_work"])])
    if not pl:
        return frame, None
    reads = [(PINE_READ16, pl + g["car_id"])]
    reads += [(PINE_READ8 if k == "b" else PINE_READ32, pl + o) for _, o, k in FIELDS]
    vals = pine.batch(reads)
    row = {"frame": frame, "mode": mode, "car": vals[0]}
    for (name, _, kind), v in zip(FIELDS, vals[1:]):
        row[name] = v if kind == "b" else as_float(v)
    row["yaw"] /= g["yaw"]  # rad/frame on every side
    return frame, row


def capture(pine, build, seconds, writer, mode=None, poll=0.002):
    """Rows until seconds pass; one per frame the counter moves. Returns
    how many were written."""
    mode = mode or build
    last, n = None, 0
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        frame, row = read_row(pine, build, mode)
        if frame != last and row is not None:
            writer.writerow(row)
            n += 1
        last = frame
        time.sleep(poll)
    return n


TEL_RE = re.compile(
    r"\[JP_TEL\] f=(\d+) mode=(\w+) car=(\d+) gear=(\d+) spd=(\S+) rpm=(\S+) yaw=(\S+)"
    r" slip=(\S+) pos=(\S+),(\S+),(\S+) vel=(\S+),(\S+),(\S+) grip=(\S+)/(\S+)"
)


def from_log(lines):
    """The recomp's [JP_TEL] per-frame lines as rows (src/jp_handling/jp_mod.c)."""
    for line in lines:
        m = TEL_RE.search(line)
        if not m:
            continue
        v = m.groups()
        row = {"frame": int(v[0]), "mode": v[1], "car": int(v[2]), "gear": int(v[3])}
        for name, s in zip(COLUMNS[4:], v[4:]):
            row[name] = float(s)
        row["yaw"] /= XBOX_YAW
        yield row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--build", choices=sorted(BUILDS), help="the disc PCSX2 runs")
    src.add_argument("--from-log", help="a recomp log with RECOMP_TRACE=jp_tel")
    ap.add_argument("--out", default="-", help="the CSV (default: stdout)")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=28011)
    a = ap.parse_args(argv)
    f = sys.stdout if a.out == "-" else open(a.out, "w", newline="")
    try:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        if a.from_log:
            with open(a.from_log, errors="replace") as lf:
                n = 0
                for row in from_log(lf):
                    w.writerow(row)
                    n += 1
        else:
            try:
                pine = Pine(a.host, a.port)
            except OSError as e:
                print("am_pine_tel: no PINE at %s:%d (%s)" % (a.host, a.port, e), file=sys.stderr)
                return 1
            try:
                n = capture(pine, a.build, a.seconds, w)
            finally:
                pine.close()
    finally:
        if f is not sys.stdout:
            f.close()
    print("am_pine_tel: %d rows" % n, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
