#!/usr/bin/env python3
"""The wheel telemetry harness (docs/wheel-ffb-reference.md): the
[WHEEL_TEL] lines a RECOMP_TRACE=wheel_tel run logs (src/wheel_tel.c), as a
CSV a frame, a summary of the events a force feedback model reacts to, and
the force model run over the CSV, so the model can be checked and tuned
without a physical wheel.

  # A log to a CSV (one row a guest frame, the player's car):
  uv run python scripts/am_wheel_tel.py csv game-stdio.log --out lap.csv
  # What the run went through: speed, slip, surfaces, rumble, hits, pause:
  uv run python scripts/am_wheel_tel.py summary lap.csv
  # The reference force model (docs/wheel-ffb-reference.md) a frame, as
  # columns added to the CSV (spring centre and strength, effect level):
  uv run python scripts/am_wheel_tel.py model lap.csv --out lap-ffb.csv
  # With RECOMP_TRACE=wheel_tel,wheel_ffb,wheel_steer the wheel_ffb mod's
  # [WHEEL_FFB] lines and the wheel_steer mod's lines join their frame's row
  # (ffb_* and ws_* columns); check the forces against the car and the
  # reference:
  uv run python scripts/am_wheel_tel.py check lap.csv

The run itself: scripts/am_wheel_lap.pad (open loop, the same presses at
the same flips every run) or am_drive.py's closed-loop lap, with
RECOMP_TRACE=wheel_tel (docs/wheel-ffb-reference.md, "The harness").

Standard library only.
"""

import argparse
import csv
import math
import re
import sys

# The groups a [WHEEL_TEL] key expands to, by its comma-separated values.
GROUPS = {
    "rs": ("rs0", "rs1", "rs2", "rs34", "rs36"),
    "auto": None,  # "a/b"
    "steer": None,  # "left/right"
    "vel": ("vx", "vy", "vz"),
    "surf": ("surf0", "surf1", "surf2", "surf3"),
    "gnd": ("gnd0", "gnd1", "gnd2", "gnd3"),
    "bump": ("bump0", "bump1", "bump2", "bump3"),
    "pos": ("px", "py", "pz"),
}
SLASHED = {"auto": ("auto_a", "auto_b"), "steer": ("steer_l", "steer_r")}
HEX = {"rs0", "rs1", "rs2", "rs34", "rs36", "padf", "vib"}

LINE = re.compile(r"\[WHEEL_TEL\] (f=.*)$")
# The mods' own trace lines (RECOMP_TRACE=wheel_ffb, wheel_steer): their
# columns join the [WHEEL_TEL] row of the same f= with these prefixes.
JOINED = (
    (re.compile(r"\[WHEEL_FFB\] (f=.*)$"), "ffb_"),
    (re.compile(r"\[MOD wheel_steer\] (f=.*)$"), "ws_"),
)


def parse_line(text):
    """One [WHEEL_TEL] line as {column: value}, or None for any other
    line. Hex columns (the race state bytes, the pad flags, the rumble
    byte) become ints; the rest ints or floats."""
    m = LINE.search(text.rstrip("\n"))
    if not m:
        return None
    row = {}
    for tok in m.group(1).split():
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        if k in SLASHED:
            names, vals = SLASHED[k], v.split("/")
        elif GROUPS.get(k):
            names, vals = GROUPS[k], v.split(",")
        else:
            names, vals = (k,), (v,)
        if len(names) != len(vals):
            return None
        for n, x in zip(names, vals):
            row[n] = _num(x, n in HEX)
    return row if "f" in row else None


def _num(x, hexa):
    if hexa:
        return int(x, 16)
    try:
        return int(x)
    except ValueError:
        try:
            return float(x)
        except ValueError:
            return x


def parse_joined(text):
    """A wheel_ffb or wheel_steer trace line as (f, {prefixed column:
    value}), or None. The force caps (can=) are hex."""
    for rx, pre in JOINED:
        m = rx.search(text.rstrip("\n"))
        if not m:
            continue
        row = {}
        for tok in m.group(1).split():
            if "=" in tok:
                k, v = tok.split("=", 1)
                row[k] = _num(v, k == "can")
        if "f" not in row:
            return None
        f = row.pop("f")
        return f, {pre + k: v for k, v in row.items()}
    return None


def read_log(lines):
    """The rows of a log's [WHEEL_TEL] lines, in order; a frame logged
    twice (a restart of the count) keeps both. The mods' trace lines of a
    frame come before its [WHEEL_TEL] line (wheel_ffb runs before wheel_tel
    in the table, wheel_steer inside car_move) and join it; with no
    [WHEEL_TEL] lines at all, the [WHEEL_FFB] lines are the rows."""
    rows, pending, alone = [], {}, []
    for t in lines:
        r = parse_line(t)
        if r is not None:
            r.update(pending.pop(r["f"], {}))
            rows.append(r)
            continue
        j = parse_joined(t)
        if j is not None:
            pending.setdefault(j[0], {}).update(j[1])
            if "ffb_port" in j[1]:
                alone.append(dict(f=j[0], **j[1]))
    return rows if rows else alone


def write_csv(rows, out):
    if not rows:
        return 0
    cols = list(rows[0])
    for r in rows[1:]:
        for k in r:
            if k not in cols:
                cols.append(k)
    w = csv.DictWriter(out, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return len(rows)


def read_csv(path):
    with open(path, newline="") as f:
        return [
            {k: _num(v, False) if v != "" else None for k, v in r.items()}
            for r in csv.DictReader(f)
        ]


# ---- the events a model reacts to --------------------------------------


RACE_MODES = (1, 3, 5)


def paused(r):
    """The pause menu, or the hold byte (0x899BE8; logs before 6e18457+1
    call it pause=): the race state's key-config mode is 0 in the pause
    menu (docs, "Race and pause state")."""
    return r["mode"] not in RACE_MODES or r.get("hold", r.get("pause", 0)) != 0


def driving(r):
    """A human drives this frame: the two drive flags clear (the computer's
    driver and the replay set them), in a race mode and not held."""
    return r["auto_a"] == 0 and r["auto_b"] == 0 and not paused(r)


def rumble_events(rows):
    """Each new rumble request the game made (docs, "Rumble"): the frame,
    the request byte, its frames and the two levels in it (wall: bits 4-6;
    ground, rpm or car hit: bits 0-2). A request is new when the frames
    left go up, or the byte changes while some run."""
    ev = []
    prev = None
    for r in rows:
        vib, n = r["vib"], r["vibn"]
        if vib & 0x80 and (
            prev is None or n > prev["vibn"] or (vib != prev["vib"] and prev["vib"] & 0x80)
        ):
            ev.append((r["f"], vib, n, (vib >> 4) & 7, vib & 7))
        prev = r
    return ev


def airborne(r):
    """No wheel on the ground: all four contact bytes clear (the game sets
    one while its tyre is at or below the ground under it)."""
    return all(r["gnd%d" % i] == 0 for i in range(4))


def summary(rows, out=sys.stdout):
    if not rows:
        print("no [WHEEL_TEL] rows", file=out)
        return
    drv = [r for r in rows if driving(r)]
    print(
        "frames %d (f%d..f%d), driven %d, not in a race mode or held %d"
        % (
            len(rows),
            rows[0]["f"],
            rows[-1]["f"],
            len(drv),
            sum(1 for r in rows if paused(r)),
        ),
        file=out,
    )
    if not drv:
        return
    print(
        "speed max %.1f km/h; |front slip| max %.3f rad, |rear| %.3f, |body| %.3f"
        % (
            max(r["spd"] for r in drv),
            max(abs(r["slipf"]) for r in drv),
            max(abs(r["slipr"]) for r in drv),
            max(abs(r["beta"]) for r in drv),
        ),
        file=out,
    )
    print(
        "steer (front left wheel) %.2f..%.2f deg, lock %.2f..%.2f, pad x %d..%d"
        % (
            min(r["steer_l"] for r in drv),
            max(r["steer_l"] for r in drv),
            min(r["lock"] for r in drv),
            max(r["lock"] for r in drv),
            min(r["padx"] for r in drv),
            max(r["padx"] for r in drv),
        ),
        file=out,
    )
    surf = {}
    for r in drv:
        for i in range(4):
            surf[r["surf%d" % i]] = surf.get(r["surf%d" % i], 0) + 1
    print(
        "surfaces (row: wheel-frames): " + ", ".join("%d: %d" % kv for kv in sorted(surf.items())),
        file=out,
    )
    air = sum(1 for r in drv if airborne(r))
    print("airborne frames %d" % air, file=out)
    hits = [r["f"] for r in drv if r["hit"]]
    print(
        "car hit frames %d%s, impact max %.2f"
        % (
            len(hits),
            (" (first f%d)" % hits[0]) if hits else "",
            max(r["imp"] for r in drv),
        ),
        file=out,
    )
    ev = rumble_events(rows)
    print("rumble requests %d" % len(ev), file=out)
    for f, vib, n, wall, low in ev[:40]:
        print("  f%d vib %02x frames %d wall %d other %d" % (f, vib, n, wall, low), file=out)
    if len(ev) > 40:
        print("  ... %d more" % (len(ev) - 40), file=out)


# ---- the reference force model ------------------------------------------

# docs/wheel-ffb-reference.md, "Force model". Units: the spring's centre and
# strength on the GT Force's scale (centre -254..254, strength 0..255), the
# effect's level 0..7 and the constant force -1..1 of full.
US_SAT_SPLIT = 12.0  # degrees of steer plus front slip inside which the wheel centres
US_SLIDE = 40.0  # degrees of front slip past which the spring flips to full
US_PEAK = 20.0  # degrees of front slip where the spring is strongest


def model_us(steer_deg, slip_f_rad, lock_deg):
    """The U.S. PS2 gt_force_control's spring (docs, "U.S. spring"): the
    centre in GT Force units (+ right of the calibrated centre) and the
    strength, from the front wheels' angle, the front slip angle and the
    lock."""
    slip = math.degrees(slip_f_rad)
    a = steer_deg + slip
    if abs(a) > lock_deg:
        a = lock_deg if a > 0 else -lock_deg
    per = 255.0 / lock_deg if lock_deg else 0.0
    if abs(a) <= US_SAT_SPLIT:
        return 0, 100
    if abs(slip) > US_SLIDE:
        return (-255 if a <= 0 else 255), 127
    centre = -int(per * a)
    if abs(slip) <= US_PEAK:
        k = 100.0 + 7.75 * abs(slip)
    else:
        k = 255.0 - 7.75 * (abs(slip) - US_PEAK)
    return centre, int(k)


def model_jp(wheel_pos, speed_kmh):
    """The JP PS2 gt_force_control's spring (docs, "JP spring"): from the
    wheel's own position (-127..127 from the calibrated centre) and the
    speed; the centre is offset from the calibrated centre."""
    v = min(max(speed_kmh - 60.0, 0.0), 140.0)
    d = wheel_pos
    if abs(d) < 30:
        s = 0.0
    elif d < 0:
        s = (64.0 * ((d + 30.0) / 97.0) - 63.0) / 127.0
    else:
        s = (63.0 + 64.0 * ((d - 30.0) / 97.0)) / 127.0
    k = 127.0 + 80.0 * abs(s) + (5.0 / 7.0) * v
    return int(-200.0 * s), min(int(k), 255)


def model_rows(rows):
    """The model's columns for each row: both springs, the effect level the
    game's rumble request asks for, and whether the forces are on."""
    out = []
    for r in rows:
        on = driving(r)
        uc, uk = model_us(r["steer_l"], r["slipf"], r["lock"])
        jc, jk = model_jp(r["padx"], r["spd"])
        vib = r["vib"]
        lvl = max((vib >> 4) & 7, vib & 7) if vib & 0x80 and r["vibn"] else 0
        o = dict(r)
        o.update(
            ffb_on=int(on),
            us_centre=uc if on else 0,
            us_k=uk if on else 127,
            jp_centre=jc if on else 0,
            jp_k=jk if on else 127,
            fx_level=lvl if on else 0,
            fx_mag=(16 * (lvl + 1) - 1) / 127.0 if on and lvl else 0.0,
        )
        out.append(o)
    return out


# ---- the wheel_ffb mod against the car (RECOMP_TRACE=wheel_ffb) ---------


def _sign(x, eps=0.0):
    return 1 if x > eps else -1 if x < -eps else 0


def check(rows, out=sys.stdout):
    """The no-wheel checks of a run with the wheel_ffb trace:
    the forces follow the car, the centring grows with speed, the jolts sit
    on contacts, nothing runs outside a race, and the spring matches the
    PS2 reference where both run. Returns the number of failed checks."""
    fails = 0

    def say(ok, text):
        nonlocal fails
        if not ok:
            fails += 1
        print(("ok    " if ok else "FAIL  ") + text, file=out)

    ffb = [r for r in rows if r.get("ffb_port") is not None]
    if not ffb:
        print("no [WHEEL_FFB] rows (RECOMP_TRACE=wheel_ffb, a bound or phantom wheel)", file=out)
        return 1
    tel = "spd" in ffb[0]
    drv = [r for r in ffb if r["ffb_drv"] and r["ffb_gate"] >= 0.999]
    print(
        "frames %d with the trace, %d driven at full gate, %d sent outside a race"
        % (len(ffb), len(drv), sum(1 for r in ffb if not r["ffb_drv"])),
        file=out,
    )
    # 1. The aligning torque against the front slip, at speed.
    pull = [r for r in drv if r["ffb_spd"] > 40 and abs(r["ffb_slipf"]) > 0.01]
    if pull:
        agree = sum(1 for r in pull if _sign(r["ffb_force"]) == -_sign(r["ffb_slipf"]))
        say(
            agree == len(pull),
            "force against the front slip: %d of %d frames past 40 km/h and 0.01 rad"
            % (agree, len(pull)),
        )
        st = [r for r in pull if abs(r["ffb_steer"]) > 0.5]
        if st:
            same = sum(1 for r in st if _sign(r["ffb_steer"]) == _sign(-r["ffb_slipf"]))
            print(
                "      the slip follows the steer (steer left, slip negative) in %d of %d"
                " steered frames, so the force pulls the rim back to the centre" % (same, len(st)),
                file=out,
            )
    else:
        say(False, "no frames past 40 km/h with front slip")
    # 2. The centring grows with speed: the torque per unit of front slip,
    # by speed band (the aligning torque's speed factor and the JP spring).
    bands = []
    for lo, hi in ((10, 40), (40, 80), (80, 120), (120, 400)):
        b = [
            abs(r["ffb_force"]) / abs(r["ffb_slipf"])
            for r in drv
            if lo <= r["ffb_spd"] < hi and 0.005 < abs(r["ffb_slipf"]) < 0.08
        ]
        if b:
            bands.append((lo, hi, sum(b) / len(b), len(b)))
    for lo, hi, m, n in bands:
        print(
            "      %3d-%3d km/h: |force| / |slip| %.2f per rad (%d frames)" % (lo, hi, m, n),
            file=out,
        )
    if len(bands) >= 2:
        say(
            all(a[2] <= b[2] * 1.05 for a, b in zip(bands, bands[1:])),
            "the pull per unit of slip grows (or holds) with speed",
        )
    # 3. Jolts on contacts.
    jolts = [r for r in ffb if r.get("ffb_jolt", 0)]
    if tel:
        on_contact = 0
        for r in jolts:
            wall = (r["vib"] >> 4) & 7 if r["vib"] & 0x80 else 0
            if wall or r["hit"]:
                on_contact += 1
        say(
            on_contact == len(jolts),
            "jolts %d, each on a wall level or a car hit: %d" % (len(jolts), on_contact),
        )
        hits = [r["f"] for r in rows if r.get("hit") and r.get("imp", 0) > 1 and driving(r)]
        walls = [e for e in rumble_events(rows) if e[3]]
        print(
            "      car hit frames %d, wall rumble requests %d" % (len(hits), len(walls)),
            file=out,
        )
        for r in jolts[:12]:
            print(
                "      f%d jolt %+.3f %dms vib %02x hit %d imp %.1f spd %.1f"
                % (r["f"], r["ffb_jolt"], r["ffb_joltms"], r["vib"], r["hit"], r["imp"], r["spd"]),
                file=out,
            )
    # 4. Outside a race: the game's forces gone within the gate's ease, no
    # vibration, and the frames stop.
    out_ = [r for r in ffb if not r["ffb_drv"]]
    if out_:
        late = [r for r in out_ if r["ffb_gate"] == 0 and abs(r["ffb_force"]) > 1e-6]
        say(not late, "no force once the gate closed (%d frames outside a race)" % len(out_))
        say(all(r["ffb_vib"] == 0 for r in out_), "no vibration outside a race")
    if tel:
        paused_frames = [r for r in rows if paused(r) and r.get("ffb_port") is not None]
        print(
            "      frames the trace sent in a pause or menu: %d (the ease, %d at most)"
            % (len(paused_frames), 31),
            file=out,
        )
    # 5. The spring against the PS2 reference, at full gate on the ground,
    # where the U.S. spring runs and the rim is the game's response.
    if tel:
        diffs = []
        for r in drv:
            if r.get("ffb_spring") not in ("us", "us_ps2") or r["ffb_light"] < 0.999:
                continue
            if r["lock"] <= 0:
                continue
            uc, uk = model_us(r["steer_l"], r["slipf"], r["lock"])
            # us holds the plain centring where the PS2 pins to a stop.
            if r["ffb_spring"] == "us" and abs(math.degrees(r["slipf"])) > US_SLIDE:
                uc, uk = 0, 100
            diffs.append((abs(r["ffb_k"] - uk / 255.0), abs(r["ffb_centre"] - uc / 255.0), r["f"]))
        if diffs:
            dk = max(d[0] for d in diffs)
            dc = sorted(d[1] for d in diffs)
            say(
                dk < 0.01,
                "U.S. spring stiffness vs the PS2 reference: max diff %.4f (%d frames)"
                % (dk, len(diffs)),
            )
            # The centre is rate-limited (0.1 a frame), the reference jumps.
            print(
                "      spring centre vs the reference: median diff %.4f, max %.4f (rate limit)"
                % (dc[len(dc) // 2], dc[-1]),
                file=out,
            )
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("csv", help="a log's [WHEEL_TEL] lines to a CSV")
    c.add_argument("log", nargs="+")
    c.add_argument("--out", required=True)
    s = sub.add_parser("summary", help="the events of a CSV")
    s.add_argument("csv")
    m = sub.add_parser("model", help="the reference force model over a CSV")
    m.add_argument("csv")
    m.add_argument("--out", required=True)
    k = sub.add_parser("check", help="the wheel_ffb mod's forces against the car")
    k.add_argument("csv")
    a = ap.parse_args(argv)
    if a.cmd == "csv":
        rows = []
        for p in a.log:
            with open(p, errors="replace") as f:
                rows += read_log(f)
        with open(a.out, "w", newline="") as f:
            n = write_csv(rows, f)
        print("%d rows -> %s" % (n, a.out))
        return 0 if n else 1
    rows = read_csv(a.csv)
    if a.cmd == "summary":
        summary(rows)
        return 0
    if a.cmd == "check":
        return 1 if check(rows) else 0
    with open(a.out, "w", newline="") as f:
        write_csv(model_rows(rows), f)
    print("%d rows -> %s" % (len(rows), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
