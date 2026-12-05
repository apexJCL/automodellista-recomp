#!/usr/bin/env python3
"""The baseline runs of the jp_handling A/B (openspec change
am-jp-handling, design D10): a closed-loop driver that steps the player's
car through each test from its own telemetry, the same program on every
side, and the measures each test gives.

Open-loop recordings (a PCSX2 .p2m2, a recomp pad script) replay the same
presses at the same frames, but two cars with different handling are
somewhere else by the time a press lands: a brake press timed for 100
km/h on one disc lands at 104 km/h on the other. The driver instead acts
on the state it reads: full throttle from rest, a heading hold on the
straight, the brakes at a distance, a speed hold before the step steer.
The menus up to the grid are still a fixed route (a pad script on the
recomp, a savestate in PCSX2); from the grid on, the driver drives.

  # PCSX2 on the same Windows session (PINE slot 28011, a keyboard pad):
  python am_drive.py pine --build jp --test straight --state 1 --out jp.csv
  # The recomp, from its RECOMP_TRACE=jp_tel log, pressing through
  # RECOMP_PAD_LIVE:
  uv run python scripts/am_drive.py log --log run.log --live live.txt \\
      --test straight --out xbox.csv
  # The measures of a run:
  uv run python scripts/am_drive.py measure jp.csv

The reference: Time Attack at Suzuka from its grid, which stands about
220 m before the first corner. `straight` covers 0-100 km/h, the time to
100 m, the speed at the brakes 130 m from rest, then the distance from 100
km/h to rest; `step` is run 5 (a step steer at 80 km/h, the yaw-rate
curve); `circle` holds full lock at 60 km/h (the yaw rate and radius it
settles to). Two tests follow a course line, the CPU drivers' line read
from game memory (`line`, PCSX2; the U.S. disc's lane 0 drives every
side): `long` is run 1, from the grid to the start of the course's
longest straight (616 m on), a stop there, then 0-400 m and the speed at
the brakes 540 m from rest; `corner` is one try of run 4, the S 175-345 m
past the grid at a set speed on the throttle alone, and a sweep of tries
gives the highest speed the car carries through it on the line.

  python am_drive.py line --build us --out line-us.csv   # PCSX2, in a race
  python am_drive.py pine --build us --test corner --line line-us.csv \\
      --corner-kmh 120 --corner-s1 345 --state 2 --car 73 --out c.csv

Standard library only; the PINE side needs Windows for its key presses.
"""

import argparse
import collections
import csv
import glob
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import am_pine_tel as tel  # noqa: E402

FPS = 60.0  # both consoles run the race at 60 frames a second

TESTS = ("straight", "step", "circle", "long", "corner", "lap")

# One action a frame: the driver's output, the same on every side.
THROTTLE, BRAKE, LEFT, RIGHT = "throttle", "brake", "left", "right"
# The left stick held right at a set throw (--stick): the step's and the
# circle's lock on the stick instead of the d-pad. Its throw is the side's
# own: lx=<v> in the recomp's live pad file (--stick-lx, and --stick-ly for
# a diagonal), and in PCSX2 a key bound to the stick's right (and up), its
# throw set by the pad's AxisScale (notes/am-handling/pcsx2/ini.ps1).
STICK = "stick"


def heading(dx, dz):
    """The course heading of a move in the ground plane, radians."""
    return math.atan2(dx, dz)


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def load_line(path, lane=0):
    """A course line from a CSV of lane,i,x,z rows (the CPU drivers' lines
    of a course, read from game memory by `am_drive.py line` in PCSX2;
    kept under runs/, never committed: it is game data)."""
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(f) if int(r["lane"]) == lane]
    rows.sort(key=lambda r: int(r["i"]))
    return [(float(r["x"]), float(r["z"])) for r in rows]


class Line:
    """A closed course line resampled every `step` metres: the arc length
    s of a point, its heading and curvature, and where a car stands on it.

    The CPU drivers' table holds a point every 5-40 m, denser in the
    corners; resampling gives every measure a fixed spacing. A car's
    offset is signed: positive on the side a LEFT press turns towards
    (heading() grows to the left: a held RIGHT makes the course's angle
    fall, on every side)."""

    def __init__(self, pts, step=1.0):
        self.step = step
        out = []
        n = len(pts)
        carry = 0.0
        for i in range(n):
            (ax, az), (bx, bz) = pts[i], pts[(i + 1) % n]
            seg = math.hypot(bx - ax, bz - az)
            t = carry
            while t < seg:
                out.append((ax + (bx - ax) * t / seg, az + (bz - az) * t / seg))
                t += step
            carry = t - seg
        self.p = out
        self.n = len(out)
        self.length = self.n * step
        w = max(1, int(round(5.0 / step)))  # headings over 10 m
        self.h = [
            heading(
                out[(i + w) % self.n][0] - out[i - w][0], out[(i + w) % self.n][1] - out[i - w][1]
            )
            for i in range(self.n)
        ]

    def point(self, s):
        return self.p[int(round(s / self.step)) % self.n]

    def heading_at(self, s):
        return self.h[int(round(s / self.step)) % self.n]

    def curvature(self, s, span=20.0):
        """The turn per metre over span metres around s (1/radius, signed
        like heading())."""
        a = self.heading_at(s - span / 2)
        b = self.heading_at(s + span / 2)
        return wrap(b - a) / span

    def locate(self, x, z, hint=None, window=80.0):
        """(s, offset) of the line's point nearest (x, z): a full search, or
        within window metres of the hint (a car moves a few metres a
        frame, and the line passes near itself at a crossover)."""
        if hint is None:
            idx = range(self.n)
        else:
            c = int(round(hint / self.step))
            k = int(window / self.step)
            idx = (i % self.n for i in range(c - k, c + k + 1))
        best, bi = None, 0
        for i in idx:
            px, pz = self.p[i]
            d = (px - x) ** 2 + (pz - z) ** 2
            if best is None or d < best:
                best, bi = d, i
        px, pz = self.p[bi]
        h = self.h[bi]
        # The left of the heading: where heading() turns to as it grows.
        off = (x - px) * math.cos(h) - (z - pz) * math.sin(h)
        return bi * self.step, off

    def ahead(self, s0, s1):
        """The distance from s0 forward to s1 around the loop."""
        return (s1 - s0) % self.length

    def straights(self, radius=800.0, span=40.0):
        """The runs of line whose radius stays above `radius` (over span
        metres), longest first, as (start s, length)."""
        k = 1.0 / radius
        ok = [abs(self.curvature(i * self.step, span)) < k for i in range(self.n)]
        if all(ok):
            return [(0.0, self.length)]
        start = ok.index(False)  # begin on a corner, so no run wraps
        runs, run0 = [], None
        for j in range(1, self.n + 1):
            i = (start + j) % self.n
            if ok[i] and run0 is None:
                run0 = j
            elif not ok[i] and run0 is not None:
                runs.append((((start + run0) % self.n) * self.step, (j - run0) * self.step))
                run0 = None
        return sorted(runs, key=lambda r: -r[1])

    def speed_plan(self, lat, brake, span=30.0, vmax=400.0):
        """The lap's target speed at each point, km/h: the speed a lateral
        acceleration of `lat` m/s^2 allows on the line's radius (over span
        metres), capped at vmax, then lowered ahead of each corner to what a
        deceleration of `brake` m/s^2 brings down in time. Two passes back
        round the loop, so the corners just after the grid reach the last
        straight before it."""
        cap = vmax / 3.6
        v = []
        for i in range(self.n):
            k = abs(self.curvature(i * self.step, span))
            v.append(min(cap, math.sqrt(lat / k)) if k > 0 else cap)
        for j in range(2 * self.n):
            i = self.n - 1 - j % self.n
            nxt = v[(i + 1) % self.n]
            v[i] = min(v[i], math.sqrt(nxt * nxt + 2.0 * brake * self.step))
        return [x * 3.6 for x in v]

    def plan_at(self, plan, s):
        return plan[int(round(s / self.step)) % self.n]


class Driver:
    """A test as a phase machine over the per-frame rows (am_pine_tel's
    columns). step(row) returns the set of actions held this frame; the
    phase and the actions go into the run's CSV beside the row.

    The heading hold steers by taps: the game ramps the wheel while a
    direction is held, so a short press past a dead band keeps a straight
    line on either side. steer_sign maps a heading error to a direction
    (+1: a positive error, the target left of the course, is corrected
    with LEFT: a held RIGHT makes heading() fall on every side).

    `long` and `corner` follow a course line (Line) by pure pursuit: the
    car's course is steered at a point a little way ahead on the line,
    with the turn the yaw rate is already making taken off, so the taps
    stop before the course overshoots. `long` drives from the grid to the
    start of the course's longest straight at approach_kmh, stops there,
    and runs run 1 from rest (0-400 m, the speed at the brakes long_brake_m
    from rest). `corner` is run 4's single try: from the grid to corner_kmh,
    held on the line into the corner (corner_s0..corner_s1 metres from the
    grid) with the throttle only; the run's offset from the line in the
    corner says whether the car held it. The highest speed that holds is a
    sweep of tries (design D10). `lap` drives whole laps of the line from
    the grid's rest (lap 1 standing, the rest flying, each from the grid to
    the grid): the same pursuit, and the pedals hold a speed plan from the
    line's radii (Line.speed_plan, lap_lat and lap_brake), the same on
    every side, so two cars differ in where the plan is more than they can
    take, not in the driver. A car that stalls or turns back ends the run
    (`stuck`)."""

    def __init__(
        self,
        test,
        brake_at_m=130.0,
        step_kmh=80.0,
        step_frames=90,
        circle_kmh=60.0,
        circle_frames=120,
        steer_sign=1,
        dead_band_deg=0.4,
        settle_frames=30,
        car=None,
        after_frame=0,
        line=None,
        approach_kmh=50.0,
        long_brake_m=540.0,
        corner_kmh=80.0,
        corner_s0=175.0,
        corner_s1=290.0,
        lead_frames=8.0,
        delay=0,
        look_s=0.6,
        laps=2,
        lap_lat=20.0,
        lap_brake=10.0,
        lap_vmax=400.0,
        stick=False,
    ):
        if test not in TESTS:
            raise ValueError("unknown test %r" % test)
        if test in ("long", "corner", "lap") and line is None:
            raise ValueError("%s follows a course line" % test)
        self.test = test
        self.brake_at_m = brake_at_m
        self.step_kmh = step_kmh
        self.step_frames = step_frames
        self.circle_kmh = circle_kmh
        self.circle_frames = circle_frames
        self.steer_sign = steer_sign
        self.dead_band = math.radians(dead_band_deg)
        self.settle_frames = settle_frames
        # The grid, not an attract demo: the reference car, after the menus.
        self.car = car
        self.after_frame = after_frame
        self.phase = "wait"
        self.idle = 0.0
        self.still = 0
        self.start = None
        self.path = []  # (x, z) since the start, for the heading
        self.dist = 0.0
        self.target = None
        self.count = 0
        self.done = False
        self.line = line
        self.approach_kmh = approach_kmh
        self.long_brake_m = long_brake_m
        self.corner_kmh = corner_kmh
        self.corner_s0 = corner_s0
        self.corner_s1 = corner_s1
        self.lead = lead_frames
        self.delay = delay  # run_rows' delay: the press lands this much later
        self.look_s = look_s  # the pursuit point: this many seconds ahead
        self.s = None  # the car's place on the line, and its offset
        self.off = 0.0
        self.grid_s = None
        self.go_s = None  # `long`: where the standing start is
        self.trail = []  # the last few positions, for the course
        self.held = 0  # frames the current steering press has lasted
        self.spds = []  # the last few speeds, for the delayed speed hold
        self.steered = (None, None)  # (frame, press) of the last _follow
        self.laps = laps
        self.lap_lat = lap_lat
        self.lap_brake = lap_brake
        self.lap_vmax = lap_vmax
        self.lock_act = STICK if stick else RIGHT
        self.plan = None  # `lap`: the target speed per point of the line
        self.run_s = 0.0  # `lap`: metres along the line since the grid
        self.slow = 0  # `lap`: frames below a walking pace since the start

    def _follow(self, row, acts):
        """Pure pursuit on the line: a tap towards the point look metres
        ahead, past a dead band, with the yaw rate's turn over the lead
        taken off (the wheel ramps while a direction is held, and keeps its
        angle a few frames after). Once a frame: a phase that ends on this
        row hands it to the next, which steers with the same press."""
        if self.steered[0] == row["frame"]:
            if self.steered[1]:
                acts.add(self.steered[1])
            return
        self.steered = (row["frame"], None)
        x, z = row["x"], row["z"]
        self.s, self.off = self.line.locate(x, z, self.s)
        self.spds.append(row["spd"])
        del self.spds[:-4]
        self.trail.append((x, z))
        del self.trail[:-4]
        ox, oz = self.trail[0]
        if math.hypot(x - ox, z - oz) < 0.05:
            return
        course = heading(x - ox, z - oz)
        look = max(8.0, row["spd"] / 3.6 * self.look_s)
        tx, tz = self.line.point(self.s + look)
        err = wrap(heading(tx - x, tz - z) - course) - row["yaw"] * (self.lead + self.delay)
        want = None
        if abs(err) > self.dead_band:
            want = LEFT if err * self.steer_sign > 0 else RIGHT
        # On a straight at speed, taps only: a press held there winds the
        # wheel up for frames after the error turns, and the car weaves on
        # the line from side to side, scrubbing speed (seen on the U.S.
        # disc at 120 km/h). In a bend the wheel has to stay held.
        straight = abs(self.line.curvature(self.s + look)) < 1.0 / 300.0
        if want and straight and row["spd"] > 60.0:
            if self.held >= 2:
                want = None
        self.held = self.held + 1 if want else 0
        self.steered = (row["frame"], want)
        if want:
            acts.add(want)

    def _from_grid(self):
        """Metres along the line from the grid; a creep back off the grid
        is a few metres less than nothing, not a lap ahead."""
        d = self.line.ahead(self.grid_s, self.s)
        return d - self.line.length if d > self.line.length / 2 else d

    def _hold_speed(self, spd, want, acts, brake=True):
        # The speed the press will meet: delay frames on at the last few
        # frames' rate (without it a delayed hold swings 10 km/h about its
        # target, braking and accelerating in turn).
        if self.delay and len(self.spds) > 1:
            spd += (self.spds[-1] - self.spds[0]) / (len(self.spds) - 1) * self.delay
        if spd < want - 1.0:
            acts.add(THROTTLE)
        elif brake and spd > want + 3.0:
            acts.add(BRAKE)

    def _on_line(self, row):
        """The phases of `long` and `corner` after the rest; None when the
        run moves on to the brakes."""
        spd = row["spd"]
        acts = set()
        if self.grid_s is None:
            self.s, _ = self.line.locate(row["x"], row["z"])
            self.grid_s = self.s
            if self.test == "long":
                self.go_s = self.line.straights()[0][0]
        if self.phase == "rest":
            self.phase = {"long": "approach", "lap": "lap1"}.get(self.test, "accel")
        if self.phase.startswith("lap"):
            return self._lap(row)
        if self.phase == "approach":
            self._follow(row, acts)
            # Stop at the straight's start: the brakes from approach speed
            # take a few metres, so they come on a little before it.
            if self.line.ahead(self.s, self.go_s) < 12.0:
                self.phase = "stop"
                self.count = 0
            else:
                self._hold_speed(spd, self.approach_kmh, acts)
                return acts
        if self.phase == "stop":
            acts = {BRAKE}
            self._follow(row, acts)
            self.count = self.count + 1 if spd == 0.0 else 0
            if self.count < self.settle_frames:
                return acts
            self.phase = "accel"
            self.start = None
            self.dist = 0.0
            self.path = []
            acts = set()
        if self.phase == "accel":
            if self.start is None and spd > 0.0:
                self.start = row["frame"]
            if self.path:
                px, pz = self.path[-1]
                self.dist += math.hypot(row["x"] - px, row["z"] - pz)
            self.path.append((row["x"], row["z"]))
            del self.path[:-2]
            acts = {THROTTLE}
            self._follow(row, acts)
            if self.start is not None and row["frame"] - self.start > 1800:
                return None
            if self.test == "long" and self.dist >= self.long_brake_m:
                return None
            if self.test == "corner" and spd >= self.corner_kmh:
                self.phase = "hold"
            elif self.test == "corner" and self._from_grid() >= self.corner_s0:
                # Too fast a target for the run up: into the corner at the
                # speed it reached (v_corner_in says so).
                self.phase = "corner"
            else:
                return acts
        from_grid = self._from_grid()
        if self.phase == "hold":
            acts = set()
            self._follow(row, acts)
            if from_grid < self.corner_s0:
                self._hold_speed(spd, self.corner_kmh, acts)
                return acts
            self.phase = "corner"
        if self.phase == "corner":
            # The corner on the throttle alone: a car that cannot hold the
            # line at this speed shows it in the offset, not in a brake.
            acts = set()
            self._follow(row, acts)
            if from_grid < self.corner_s1:
                self._hold_speed(spd, self.corner_kmh, acts, brake=False)
                return acts
        return None

    def _lap(self, row):
        """A lap phase (lapN, N from 1): the pursuit, and the pedals on the
        plan's speed a quarter second ahead (a press lands a frame or two
        late and the brakes take a few more to bite). None once the last
        lap ends at the grid, or when the car is stuck."""
        if self.plan is None:
            self.plan = self.line.speed_plan(self.lap_lat, self.lap_brake, vmax=self.lap_vmax)
        spd = row["spd"]
        acts = set()
        prev = self.s
        self._follow(row, acts)
        d = self.line.ahead(prev, self.s)
        self.run_s += d - self.line.length if d > self.line.length / 2 else d
        if self.start is None and spd > 0.0:
            self.start = row["frame"]
        if self.start is not None:
            # Stalled against a wall, or round and back down the line.
            self.slow = self.slow + 1 if spd < 3.0 else 0
            if self.slow > 180 or self.run_s < (int(self.phase[3:]) - 1) * self.line.length - 50.0:
                self.phase = "stuck"
                return None
        n = int(self.phase[3:])
        if self.run_s >= n * self.line.length:
            if n >= self.laps:
                return None
            self.phase = "lap%d" % (n + 1)
        want = self.line.plan_at(self.plan, self.s + spd / 3.6 * 0.25)
        self._hold_speed(spd, want, acts)
        return acts

    def _hold_heading(self, row, acts):
        x, z = row["x"], row["z"]
        if self.path:
            px, pz = self.path[-1]
            self.dist += math.hypot(x - px, z - pz)
        self.path.append((x, z))
        if self.target is None:
            # The line the car takes in its first 10 m from rest.
            if self.dist >= 10.0:
                sx, sz = self.path[0]
                self.target = heading(x - sx, z - sz)
            return
        if len(self.path) < 6:
            return
        ox, oz = self.path[-6]
        if math.hypot(x - ox, z - oz) < 0.05:
            return
        err = wrap(self.target - heading(x - ox, z - oz))
        if abs(err) > self.dead_band:
            acts.add(LEFT if err * self.steer_sign > 0 else RIGHT)

    def step(self, row):
        """The actions for this frame. A phase that ends on this row hands
        the row to the next, so every row's actions are its phase's own."""
        spd = row["spd"]
        want = self.step_kmh if self.test == "step" else self.circle_kmh
        if self.phase == "wait":
            # The grid: the car stands still while the count runs.
            # The menus' car preview sits in the same slot, in neutral with
            # the engine off; on the grid it idles in gear.
            ok = (
                row["frame"] >= self.after_frame
                and (self.car is None or row["car"] == self.car)
                and row["gear"] > 0
                and row["rpm"] > 0.0
            )
            self.still = self.still + 1 if ok and spd == 0.0 else 0
            if self.still < self.settle_frames:
                return set()
            self.idle = row["rpm"]
            self.phase = "probe"
            self.count = 0
        if self.phase == "probe":
            # The grid takes the throttle only once the fly-by around it
            # ends (before that, the engine revs in place: a launch at 9000
            # rpm). Taps until the car creeps, then a stop and a rest: every
            # side starts from rest at idle, the savestate's or the grid's.
            if spd == 0.0:
                self.count += 1
                return {THROTTLE} if self.count % 20 < 3 else set()
            self.phase = "rest"
            self.count = 0
        if self.phase == "rest":
            ok = spd == 0.0 and row["rpm"] <= self.idle * 1.02
            self.count = self.count + 1 if ok else 0
            if self.count < self.settle_frames:
                return {BRAKE}
            if self.line is None:
                self.phase = "accel"
        if self.line is not None and self.phase not in ("brake", "end", "stuck"):
            acts = self._on_line(row)
            if acts is not None:
                return acts
            if self.phase != "stuck":
                self.phase = "brake"
            self.count = 0
        if self.phase == "accel":
            if self.start is None and spd > 0.0:
                self.start = row["frame"]
            acts = {THROTTLE}
            self._hold_heading(row, acts)
            if self.start is not None and row["frame"] - self.start > 1200:
                # Off the road or stuck: stop the run, measure what came.
                self.phase = "brake"
            elif self.test == "straight" and self.dist >= self.brake_at_m:
                self.phase = "brake"
            elif self.test != "straight" and spd >= want:
                self.phase = "hold"
                self.count = 0
            else:
                return acts
        if self.phase == "hold":
            # A speed hold on the line, then the input.
            if self.count < 30:
                self.count += 1
                acts = {THROTTLE} if spd < want else set()
                self._hold_heading(row, acts)
                return acts
            self.phase = "steer"
            self.count = 0
        if self.phase == "steer":
            frames = self.step_frames if self.test == "step" else self.circle_frames
            if self.count < frames:
                # Full lock to the right (or the stick's throw), the speed
                # hold kept on.
                self.count += 1
                lock = self.lock_act
                return {lock, THROTTLE} if spd < want else {lock}
            self.phase = "brake"
            self.count = 0
        if self.phase in ("brake", "stuck"):
            if self.line is not None:
                acts = {BRAKE}
                self._follow(row, acts)
                if spd == 0.0:
                    self.count += 1
                    if self.count >= self.settle_frames:
                        self.done = True
                        if self.phase == "brake":
                            self.phase = "end"
                else:
                    self.count = 0
                return acts
            if spd == 0.0:
                self.count += 1
                if self.count >= self.settle_frames:
                    self.phase = "end"
                    self.done = True
            else:
                self.count = 0
            return {BRAKE}
        return set()


OUT_COLUMNS = tel.COLUMNS + ["phase", "acts", "s", "off"]


def run_rows(driver, rows, press, writer, max_frames=7200, delay=0):
    """Feeds each new frame's row to the driver and its actions to press;
    stops when the test ends or after max_frames rows.

    A press with a `lock` attribute is told before each frame whether the
    driver is holding a lock (the step's and the circle's `steer` phase).

    delay: the actions decided on frame f take effect on frame f + delay,
    on every side alike. An action written at once lands as soon as the
    side reads it (the recomp's live pad file: the next flip's read, or
    the one after; it was every 50 ms, 0-3 frames late); a flip-timed line written delay frames ahead lands on its flip (a
    press that `timed` says it schedules itself), and PCSX2's keys wait
    out the same delay in a queue here. A fixed delay the driver knows of
    replaces a lag it cannot see."""
    last, n = None, 0
    queue = collections.deque()
    timed = delay and getattr(press, "timed", False)
    for row in rows:
        if row["frame"] == last:
            continue
        last = row["frame"]
        acts = driver.step(row)
        if hasattr(press, "lock"):
            press.lock = driver.phase == "steer"
        if timed:
            press(acts, row["frame"] + delay)
        elif delay:
            queue.append((row["frame"] + delay, acts))
            due = set()
            while queue and queue[0][0] <= row["frame"]:
                due = queue.popleft()[1]
            press(due)
        else:
            press(acts)
        out = dict(row)
        out["phase"] = driver.phase
        out["acts"] = "+".join(sorted(acts))
        # The place on the course line, from the grid, for the tests that
        # follow one.
        if getattr(driver, "grid_s", None) is not None and driver.s is not None:
            out["s"] = "%.1f" % driver.line.ahead(driver.grid_s, driver.s)
            out["off"] = "%.2f" % driver.off
        writer.writerow(out)
        n += 1
        if driver.done or n >= max_frames:
            break
    press(set())
    return n


# --- the recomp: its log in, its live pad file out -----------------------

# The Xbox pad: A is the throttle, X the brake, the d-pad steers.
XBOX_KEYS = {THROTTLE: "a", BRAKE: "x", LEFT: "left", RIGHT: "right", STICK: "lx=32767"}


def follow_log(path, timeout=600.0, poll=0.004, from_start=False):
    """The [JP_TEL] rows appended to a growing recomp log from now on (or
    from its start: a log the run has only just made)."""
    f = open(path, errors="replace")
    if not from_start:
        f.seek(0, os.SEEK_END)
    return _follow(f, time.monotonic() + timeout, poll)


def wait_new_log(pattern, before, timeout=120.0, poll=0.25):
    """The newest file matching a glob that is not in `before` (the matches
    when the driver started), once one is: a bench run on the PC writes its
    log to a directory named by its start (bench-logs/<stamp>/game-stdio.log),
    so the driver, started on the PC beside it, waits for the run's own log.
    A file's time cannot tell: an earlier run still going (one whose
    controller gave up on a lock wait) keeps writing its log. None at the
    timeout."""
    end = time.monotonic() + timeout
    while True:
        new = []
        for path in set(glob.glob(pattern)) - before:
            try:
                new.append((os.stat(path).st_mtime, path))
            except OSError:
                continue
        if new:
            return max(new)[1]
        if time.monotonic() >= end:
            return None
        time.sleep(poll)


def _follow(f, end, poll):
    with f:
        buf = ""
        while time.monotonic() < end:
            chunk = f.read()
            if not chunk:
                time.sleep(poll)
                continue
            buf += chunk
            lines = buf.split("\n")
            buf = lines.pop()
            yield from tel.from_log(lines)


class LivePress:
    """Each frame's actions as live pad lines on the flip clock.

    Untimed (at None): one f0 line per action, pressed when the file is
    next read and held a number of flips. The runtime reads the file once
    a flip (toolkit `pad: read the live pad file once per frame`), but
    about one line in four reaches the file after its frame's read and
    lands on the next frame. So the hold depends on the action (hold=None,
    the default). A pedal holds one flip, and two once it has been down
    for two frames, so a held throttle or brake never misses a frame (one
    flip throughout: the 100-0 stop took 26 m against 17). A direction
    holds one flip, so a steering tap lasts as long as the frames that
    asked for it, as PCSX2's keys give it: a tap that ends a frame late
    winds the wheel up and the heading hold weaves or diverges (two flips
    for every line: run 1's run-up took 273 taps against PCSX2's 45 and
    0-400 m was 0.8 s slow). From its third frame on, a direction holds
    two, as a pedal does: a held press in a bend otherwise reached the game
    on every other frame (two lines landing on one read, then none), and
    JP's steering, which turns the wheels 1 degree a frame and takes them
    back 2 a frame when nothing is pressed, lost 3 degrees in each gap
    (run 4 at 145 km/h with the JP steering ran 13 m wide at half the
    lock; the U.S. steering's 2.29 against 2.13 hid it). A tap of one or
    two frames still holds one flip a line. A held lock (`lock`, set by
    run_rows in the step's and the circle's `steer` phase) holds two from
    its first frame (a lock counted by its length got two flips only from
    its thirtieth: the step's radius 8.2 m against the U.S. disc's 7.0). A runtime that reads the file
    every 50 ms needs a fixed five. Timed (run_rows' delay): the line
    names the flip it is for and holds one flip, so each frame's press is
    that frame's alone; it must reach the file before the flip's read.
    The flip clock is the jp_tel row's frame: the mod counts the frames
    it is called on, once a flip from the boot."""

    timed = True

    def __init__(
        self, path, keys=XBOX_KEYS, hold=None, stick_lx=None, brake_depth=None, stick_ly=None
    ):
        self.f = open(path, "a")
        self.keys = dict(keys)
        if stick_lx is not None:
            self.keys[STICK] = "lx=%d" % stick_lx
        if stick_ly is not None:
            # Both axes in one press: a diagonal (XInput's y, up positive).
            self.keys[STICK] = "%s+ly=%d" % (self.keys[STICK], stick_ly)
        if brake_depth is not None and brake_depth < 255:
            self.keys[BRAKE] = "%s=%d" % (keys[BRAKE], brake_depth)
        self.hold = hold
        self.runs = {}  # action: the frames it has been pressed in a row
        self.lock = False  # the driver holds a lock (run_rows sets it)

    def __call__(self, acts, at=None):
        self.runs = {a: self.runs.get(a, 0) + 1 for a in acts}
        if not acts:
            return
        if at is not None:
            btn = "+".join(self.keys[a] for a in sorted(acts))
            self.f.write("f%d:%s:1\n" % (at, btn))
        else:
            for a in sorted(acts):
                if a in (LEFT, RIGHT, STICK) and self.lock:
                    h = 2
                else:
                    h = 1 if self.runs[a] <= 2 else 2
                hold = self.hold or h
                self.f.write("f0:%s:%d\n" % (self.keys[a], hold))
        self.f.flush()


# --- PCSX2: PINE in, key presses out (Windows) -------------------------------

# The keyboard pad of notes/am-handling/pcsx2/ini.ps1: Cross K, Square J,
# the d-pad on the arrows, the left stick's right on D.
PS2_VK = {THROTTLE: 0x4B, BRAKE: 0x4A, LEFT: 0x25, RIGHT: 0x27, STICK: 0x44}
PINE_SAVESTATE, PINE_LOADSTATE = 0x09, 0x0A


def key_event(user32, vk, down):
    """One key down or up, with its scan code: PCSX2 reads the scan code,
    and the arrows are extended keys (without the flag they are the
    keypad's)."""
    flags = (0 if down else 2) | (1 if vk in (0x25, 0x26, 0x27, 0x28) else 0)
    user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), flags, 0)


class KeyPress:
    """Holds the keys for the actions, through keybd_event (the session's
    foreground window: PCSX2)."""

    def __init__(self, vk=PS2_VK):
        import ctypes

        self.user32 = ctypes.windll.user32
        self.vk = vk
        self.down = set()

    def __call__(self, acts):
        for a in self.down - acts:
            key_event(self.user32, self.vk[a], False)
        for a in acts - self.down:
            key_event(self.user32, self.vk[a], True)
        self.down = set(acts)


def pine_state(pine, op, slot):
    import struct

    pine.s.sendall(struct.pack("<IBB", 6, op, slot))
    size = struct.unpack("<I", pine._recv(4))[0]
    reply = pine._recv(size - 4)
    if not reply or reply[0] != tel.PINE_OK:
        raise tel.PineError("PINE refused the state op %d" % op)


# The course's CPU driving lines (enemy_init: the table at stage_overlay
# plus its first word; get_etbl_adrs, get_etbl_target_point): per lane a
# u16 point count and, at +4, the address of (x, z) float pairs. The lanes
# are 8 bytes apart on the U.S. disc, 12 on the JP one. The first three
# lanes are the course's lines; the rest are not relocated.
ETBL = {"us": (0x4A7AA0, 8), "jp": (0x547B40, 12)}


def read_lines(pine, build, lanes=3):
    base, stride = ETBL[build]
    R32 = tel.PINE_READ32

    def words(addr, n):
        out = []
        for i in range(0, n, 200):
            out += pine.batch([(R32, addr + 4 * k) for k in range(i, min(n, i + 200))])
        return out

    tbl = base + words(base, 1)[0]
    out = []
    for k in range(lanes):
        count, ptr = words(tbl + stride * k, 2)
        count &= 0xFFFF
        v = words(ptr, 2 * count)
        out.append([(tel.as_float(v[2 * i]), tel.as_float(v[2 * i + 1])) for i in range(count)])
    return out


def pine_rows(pine, build, poll=0.001):
    while True:
        frame, row = tel.read_row(pine, build, build)
        if row is not None:
            yield row
        time.sleep(poll)


# --- the measures --------------------------------------------------------------


def kinematic_yaw(rs, i, k=6):
    """The yaw rate at row i in rad/frame, from the positions and the slip
    angle over k frames each side (a PINE read can land twice on a frame,
    so one-frame differences are noisy)."""
    lo, hi = max(0, i - k), min(len(rs) - 1, i + k)
    if hi - i < 1 or i - lo < 1:
        return 0.0

    def course(p, q):
        return math.atan2(q["x"] - p["x"], q["z"] - p["z"])

    a, b, c = rs[lo], rs[i], rs[hi]
    if math.hypot(c["x"] - a["x"], c["z"] - a["z"]) < 0.1:
        return 0.0
    turn = wrap(course(b, c) - course(a, b)) / ((hi - lo) / 2.0)
    return turn - (c["slip"] - a["slip"]) / (hi - lo)


def measure(rows):
    """The D10 measures of one run's CSV rows (strings or numbers)."""
    rs = []
    for r in rows:
        d = {k: r[k] for k in r}
        for k in ("frame", "spd", "yaw", "slip", "x", "z"):
            d[k] = float(d[k])
        rs.append(d)
    out = {}
    if any(r["phase"].startswith("lap") for r in rs):
        return measure_laps(rs)
    # From the standing start on: `long` reaches its start on the line
    # first (approach, stop), every other test from the grid's rest.
    first = next((i for i, r in enumerate(rs) if r["phase"] == "accel"), None)
    if first is None:
        return out
    moving = rs[first:]
    t0 = None
    dist, px = 0.0, None
    brake_from = None
    for r in moving:
        if px is not None:
            dist += math.hypot(r["x"] - px[0], r["z"] - px[1])
        px = (r["x"], r["z"])
        r["dist"] = dist
        if t0 is None and r["spd"] > 0.0:
            t0 = r["frame"] - 1
            d0 = dist
        if t0 is None:
            continue
        if "t_0_100" not in out and r["spd"] >= 100.0:
            out["t_0_100"] = (r["frame"] - t0) / FPS
        if "t_0_100m" not in out and dist - d0 >= 100.0:
            out["t_0_100m"] = (r["frame"] - t0) / FPS
            out["v_100m"] = r["spd"]
        if "t_0_400m" not in out and dist - d0 >= 400.0 and r["phase"] == "accel":
            out["t_0_400m"] = (r["frame"] - t0) / FPS
            out["v_400m"] = r["spd"]
    accel = [r for r in moving if r["phase"] == "accel"]
    if accel:
        out["v_max"] = max(r["spd"] for r in accel)
        out["d_brake"] = accel[-1].get("dist", 0.0)
    brake = [r for r in moving if r["phase"] in ("brake", "end")]
    if brake and brake[0]["spd"] < 100.0:
        brake = []  # braked from below 100 km/h: no 100-0
    for r in brake:
        if brake_from is None and r["spd"] <= 100.0:
            brake_from = r
        if brake_from is not None and r["spd"] == 0.0:
            out["d_100_0"] = r["dist"] - brake_from["dist"]
            out["t_100_0"] = (r["frame"] - brake_from["frame"]) / FPS
            break
    corner = [r for r in moving if r["phase"] == "corner"]
    if corner:
        # Run 4's try: the speed into the corner, the least in it, and how
        # far the car strayed from the line (it held the line when that
        # stays within the search's tolerance).
        off = [abs(float(r["off"])) for r in corner if r.get("off") not in (None, "")]
        out["v_corner_in"] = corner[0]["spd"]
        out["v_corner_min"] = min(r["spd"] for r in corner)
        out["v_corner_out"] = corner[-1]["spd"]
        out["off_max"] = max(off) if off else float("nan")
        out["slip_max"] = max(abs(r["slip"]) for r in corner)
    steer = [i for i, r in enumerate(moving) if r["phase"] == "steer"]
    if steer:
        # The struct's yaw rate (rad/frame on every side, am_pine_tel), and
        # beside it the one the motion gives as a check: the car's heading
        # is its course less its slip angle (the sign the struct keeps).
        # The check is noisier (a PINE read can land twice on a frame), so
        # the curve's measures come from the struct.
        yaw = [moving[i]["yaw"] for i in steer]
        kin = [kinematic_yaw(moving, i) for i in steer]
        peak = max(yaw, key=abs)
        n = max(1, len(yaw) // 4)
        final = sum(yaw[-n:]) / n
        out["yaw_peak"] = peak
        out["yaw_final"] = final
        out["yaw_kin_final"] = sum(kin[-n:]) / n
        out["t_peak"] = yaw.index(peak) / FPS
        out["overshoot"] = (peak / final - 1.0) if final else float("nan")
        band = 0.05 * abs(final)
        settle = 0
        for i in range(len(yaw) - 1, -1, -1):
            if abs(yaw[i] - final) > band:
                settle = i + 1
                break
        out["t_settle"] = settle / FPS
        out["v_steer_in"] = moving[steer[0]]["spd"]
        out["v_steer_out"] = moving[steer[-1]]["spd"]
        out["slip_final"] = sum(moving[i]["slip"] for i in steer[-n:]) / n
        if final:
            # The steady radius, from the speed and the yaw rate. At full
            # lock the tyres are at their limit, so the radius follows the
            # speed the hold left the car at; a_lat, the lateral
            # acceleration (speed times yaw rate), does not.
            v = sum(moving[i]["spd"] for i in steer[-n:]) / n / 3.6
            out["radius_m"] = abs(v / (final * FPS))
            out["v_final"] = v * 3.6
            out["a_lat"] = abs(v * final * FPS)
    return out


def measure_laps(rs, sectors=4):
    """A `lap` run's measures per lap N: its time t_lapN (lap 1 from the
    first frame the car moves, the others from the grid), its sector times
    t_lapN_sK (the line from the grid cut in `sectors` equal lengths), the
    greatest and the mean offset from the line, the frames more than 3 m
    off it, the greatest slip, and the least and greatest speed. A lap is
    timed only when it ends at the grid: the next lap's phase follows it,
    or the brakes after the last (a stuck run ends in `stuck`)."""
    out = {}
    laps = sorted({int(r["phase"][3:]) for r in rs if r["phase"].startswith("lap")})
    t0 = next((r["frame"] - 1 for r in rs if r["phase"] == "lap1" and r["spd"] > 0.0), None)
    length = max(float(r["s"]) for r in rs if r.get("s") not in (None, "")) + 1.0
    for n in laps:
        lap = [r for r in rs if r["phase"] == "lap%d" % n]
        after = rs[rs.index(lap[-1]) + 1 :]
        ended = bool(after) and after[0]["phase"] in ("lap%d" % (n + 1), "brake")
        start = t0 if n == 1 else lap[0]["frame"]
        moving = [r for r in lap if r["spd"] > 0.0 or n > 1]
        off = [abs(float(r["off"])) for r in lap if r.get("off") not in (None, "")]
        k = "lap%d" % n
        if off:
            out[k + "_off_max"] = max(off)
            out[k + "_off_mean"] = sum(off) / len(off)
            out[k + "_off3_frames"] = sum(1 for o in off if o > 3.0)
        if moving:
            out[k + "_slip_max"] = max(abs(r["slip"]) for r in moving)
            out[k + "_v_max"] = max(r["spd"] for r in moving)
            out[k + "_v_min"] = min(r["spd"] for r in moving)
        if not ended or start is None:
            continue
        out["t_" + k] = (after[0]["frame"] - start) / FPS
        # Sectors: the first frame past each cut, on the lap's own metres
        # (lap 1 starts a metre or two behind the grid: s near the length).
        prev, cut = start, 1
        for r in lap:
            s = float(r["s"]) if r.get("s") not in (None, "") else 0.0
            if s > length - 50.0:
                continue
            while cut < sectors and s >= cut * length / sectors:
                out["t_%s_s%d" % (k, cut)] = (r["frame"] - prev) / FPS
                prev, cut = r["frame"], cut + 1
        if cut == sectors:
            out["t_%s_s%d" % (k, cut)] = (after[0]["frame"] - prev) / FPS
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("pine", "log"):
        p = sub.add_parser(name)
        p.add_argument("--test", choices=TESTS, required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--brake-at", type=float, default=130.0, help="metres from rest")
        p.add_argument("--step-kmh", type=float, default=80.0, help="step: the speed held")
        p.add_argument("--step-frames", type=int, default=90, help="step: frames of full lock")
        p.add_argument("--steer-sign", type=int, default=1, choices=(1, -1))
        p.add_argument("--max-frames", type=int, default=7200)
        p.add_argument("--car", type=int, help="drive only this car id (the grid's)")
        p.add_argument("--after-frame", type=int, default=0, help="start no earlier")
        p.add_argument("--line", help="the course line CSV (`line`), for long and corner")
        p.add_argument("--lane", type=int, default=0)
        p.add_argument("--approach-kmh", type=float, default=50.0)
        p.add_argument("--long-brake", type=float, default=540.0, help="metres from rest")
        p.add_argument("--corner-kmh", type=float, default=80.0)
        p.add_argument("--corner-s0", type=float, default=175.0, help="metres from the grid")
        p.add_argument("--corner-s1", type=float, default=290.0, help="metres from the grid")
        p.add_argument("--lead", type=float, default=8.0, help="frames of yaw taken off")
        p.add_argument("--dead-band", type=float, default=0.4, help="degrees")
        p.add_argument("--look", type=float, default=0.6, help="seconds to the pursuit point")
        p.add_argument(
            "--delay", type=int, default=0, help="frames from a decision to its press, every side"
        )
        p.add_argument("--laps", type=int, default=2, help="lap: laps from the grid")
        p.add_argument(
            "--lap-lat", type=float, default=20.0, help="lap: lateral m/s^2 the plan allows"
        )
        p.add_argument(
            "--lap-brake", type=float, default=10.0, help="lap: m/s^2 the plan brakes at"
        )
        p.add_argument("--lap-vmax", type=float, default=400.0, help="lap: the plan's cap, km/h")
        p.add_argument(
            "--stick",
            action="store_true",
            help="step and circle: lock on the left stick held right, not the d-pad",
        )
    sub.choices["pine"].add_argument("--build", choices=sorted(tel.BUILDS), required=True)
    sub.choices["pine"].add_argument("--state", type=int, help="load this savestate slot first")
    sub.choices["pine"].add_argument("--port", type=int, default=28011)
    sub.choices["log"].add_argument(
        "--log",
        required=True,
        help="the run's log; with * or ?, the newest match made after the driver starts (a PC"
        " bench run's bench-logs/*/game-stdio.log), read from its start",
    )
    sub.choices["log"].add_argument("--live", required=True)
    sub.choices["log"].add_argument(
        "--stick-lx",
        type=int,
        default=32767,
        help="--stick: the left stick's x in the live pad file (-32768..32767, right positive)",
    )
    sub.choices["log"].add_argument(
        "--stick-ly",
        type=int,
        help="--stick: the left stick's y as well, for a diagonal (-32768..32767, up positive)",
    )
    sub.choices["log"].add_argument(
        "--brake-depth",
        type=int,
        default=255,
        choices=range(1, 256),
        metavar="1..255",
        help="the brake button's analog depth in the live pad file (255 a full press; a"
        " partial one reaches the game through the pedals mod)",
    )
    sub.choices["log"].add_argument("--timeout", type=float, default=600.0)
    sub.choices["log"].add_argument(
        "--hold",
        type=int,
        help="flips each live line holds (default: 1; 2 for a pedal from its third"
        " frame and for a held lock; 5 for a 50 ms read)",
    )
    ln = sub.add_parser("line", help="the course's CPU lines from PCSX2, as CSV")
    ln.add_argument("--build", choices=sorted(ETBL), required=True)
    ln.add_argument("--out", required=True)
    ln.add_argument("--port", type=int, default=28011)
    m = sub.add_parser("measure")
    m.add_argument("csv", nargs="+")
    a = ap.parse_args(argv)

    if a.cmd == "line":
        pine = tel.Pine(port=a.port)
        try:
            lanes = read_lines(pine, a.build)
        finally:
            pine.close()
        with open(a.out, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["lane", "i", "x", "z"])
            for k, pts in enumerate(lanes):
                for i, (x, z) in enumerate(pts):
                    w.writerow([k, i, "%.4f" % x, "%.4f" % z])
        print("am_drive: lines of %s points" % [len(p) for p in lanes], file=sys.stderr)
        return 0

    if a.cmd == "measure":
        for path in a.csv:
            with open(path, newline="") as f:
                res = measure(csv.DictReader(f))
            print(path, " ".join("%s=%.3f" % kv for kv in sorted(res.items())))
        return 0

    before = set(glob.glob(a.log)) if a.cmd == "log" else set()
    drv = Driver(
        a.test,
        brake_at_m=a.brake_at,
        step_kmh=a.step_kmh,
        step_frames=a.step_frames,
        steer_sign=a.steer_sign,
        car=a.car,
        after_frame=a.after_frame,
        line=Line(load_line(a.line, a.lane)) if a.line else None,
        approach_kmh=a.approach_kmh,
        long_brake_m=a.long_brake,
        corner_kmh=a.corner_kmh,
        corner_s0=a.corner_s0,
        corner_s1=a.corner_s1,
        lead_frames=a.lead,
        dead_band_deg=a.dead_band,
        delay=a.delay,
        look_s=a.look,
        laps=a.laps,
        lap_lat=a.lap_lat,
        lap_brake=a.lap_brake,
        lap_vmax=a.lap_vmax,
        stick=a.stick,
    )
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, OUT_COLUMNS)
        w.writeheader()
        if a.cmd == "log":
            log, fresh = a.log, any(c in a.log for c in "*?[")
            if fresh:
                log = wait_new_log(a.log, before, a.timeout)
                if log is None:
                    print("am_drive: no %s made in %.0f s" % (a.log, a.timeout), file=sys.stderr)
                    return 1
                print("am_drive: following %s" % log, file=sys.stderr)
            n = run_rows(
                drv,
                follow_log(log, a.timeout, from_start=fresh),
                LivePress(
                    a.live,
                    hold=a.hold,
                    stick_lx=a.stick_lx,
                    brake_depth=a.brake_depth,
                    stick_ly=a.stick_ly,
                ),
                w,
                a.max_frames,
                a.delay,
            )
        else:
            pine = tel.Pine(port=a.port)
            try:
                if a.state is not None:
                    pine_state(pine, PINE_LOADSTATE, a.state)
                    time.sleep(1.0)
                n = run_rows(drv, pine_rows(pine, a.build), KeyPress(), w, a.max_frames, a.delay)
            finally:
                pine.close()
    print("am_drive: %d rows, ended in %s" % (n, drv.phase), file=sys.stderr)
    return 0 if drv.done else 2


if __name__ == "__main__":
    sys.exit(main())
