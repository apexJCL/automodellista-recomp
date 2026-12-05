#!/usr/bin/env python3
"""Tests for scripts/am_drive.py (openspec change am-jp-handling, design
D10): the driver's phases on a simulated car, the measures on known
motion, and the recomp side's live pad lines.

  uv run pytest scripts/test_drive.py
"""

import csv
import io
import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import am_drive as drv  # noqa: E402
import am_pine_tel as tel  # noqa: E402


class Car:
    """A point car on a flat plane: throttle adds 1 km/h a frame, the brake
    takes 2, a held direction turns it 0.02 rad a frame, idle loses 0.1."""

    def __init__(self, grid_frames=40, car=73, flyby=0):
        self.frame = 1000
        self.spd = 0.0
        self.hdg = 0.3
        self.x = self.z = 0.0
        self.grid = grid_frames
        self.car = car
        self.slip = 0.0
        self.yaw = 0.0
        self.flyby = 1000 + grid_frames + flyby

    def row(self):
        on_grid = self.frame >= 1000 + self.grid
        return {
            "frame": self.frame,
            "mode": "us",
            "car": self.car,
            "gear": 2 if on_grid else 0,
            "spd": self.spd,
            "rpm": 800.0 if on_grid else 0.0,
            "yaw": self.yaw,
            "slip": self.slip,
            "x": self.x,
            "y": 0.0,
            "z": self.z,
            "vx": 0.0,
            "vy": 0.0,
            "vz": 0.0,
            "grip_f": 0.0,
            "grip_r": 0.0,
        }

    def step(self, acts):
        if self.frame < self.flyby:
            acts = set()
        if drv.THROTTLE in acts:
            self.spd += 1.0
        elif drv.BRAKE in acts:
            self.spd = max(0.0, self.spd - 2.0)
        else:
            self.spd = max(0.0, self.spd - 0.1)
        self.yaw = 0.0
        if self.spd > 0:
            if drv.RIGHT in acts:
                self.yaw -= 0.02
            if drv.LEFT in acts:
                self.yaw += 0.02
        self.hdg += self.yaw
        d = self.spd / 216.0
        self.x += d * math.sin(self.hdg)
        self.z += d * math.cos(self.hdg)
        self.frame += 1


def drive(test, car=None, **kw):
    car = car or Car()
    d = drv.Driver(test, car=73, **kw)
    out = io.StringIO()
    w = csv.DictWriter(out, drv.OUT_COLUMNS)
    w.writeheader()

    def rows():
        while True:
            yield car.row()

    acts_seen = []

    def press(acts):
        acts_seen.append(set(acts))
        car.step(acts)

    n = drv.run_rows(d, rows(), press, w, max_frames=5000)
    out.seek(0)
    return d, n, list(csv.DictReader(out)), acts_seen


def test_straight_runs_through_its_phases():
    d, n, rows, _ = drive("straight", brake_at_m=130.0)
    assert d.done and d.phase == "end"
    phases = [r["phase"] for r in rows]
    # Waits out the menus' preview and the grid, then each phase in order.
    order = [p for i, p in enumerate(phases) if i == 0 or p != phases[i - 1]]
    assert order == ["wait", "probe", "rest", "accel", "brake", "end"]
    m = drv.measure(rows)
    # 1 km/h a frame: 100 km/h 100 frames after the first move.
    assert m["t_0_100"] == pytest.approx(100 / drv.FPS, abs=1 / drv.FPS)
    assert m["d_brake"] == pytest.approx(130.0, abs=1.0)
    # 2 km/h a frame from 100: 50 frames, v^2/2a in metres.
    assert m["t_100_0"] == pytest.approx(50 / drv.FPS, abs=1 / drv.FPS)
    assert m["d_100_0"] == pytest.approx(sum((100 - 2 * k) / 216.0 for k in range(1, 51)), rel=0.05)


def test_the_menu_preview_is_not_the_grid():
    # Neutral and the engine off: a car standing still on a menu.
    car = Car(grid_frames=200)
    d, _, rows, _ = drive("straight", car=car)
    first = next(r for r in rows if r["phase"] == "probe")
    assert int(first["frame"]) >= 1000 + 200 + d.settle_frames - 1


def test_another_car_is_not_driven():
    car = Car(car=450)
    d = drv.Driver("straight", car=73)
    for _ in range(100):
        d.step(car.row())
        car.step(set())
    assert d.phase == "wait"


def test_the_heading_hold_keeps_the_line():
    d, _, rows, acts = drive("straight", brake_at_m=130.0)
    # Pushed off line by a step to the left, then held: the end of the
    # run lies on the first 10 m's line.
    sx, sz = float(rows[0]["x"]), float(rows[0]["z"])
    ex, ez = float(rows[-1]["x"]), float(rows[-1]["z"])
    assert drv.wrap(drv.heading(ex - sx, ez - sz) - 0.3) == pytest.approx(0.0, abs=0.02)


def test_step_steer_holds_speed_then_steers():
    d, _, rows, acts = drive("step")
    assert d.done
    steer = [r for r in rows if r["phase"] == "steer"]
    assert len(steer) == d.step_frames
    assert all("right" in r["acts"] for r in steer)
    hold = [float(r["spd"]) for r in rows if r["phase"] == "hold"]
    assert min(hold) >= 79.0 and max(hold) <= 81.5
    m = drv.measure(rows)
    # 0.02 rad a frame to the right, no slip.
    assert m["yaw_final"] == pytest.approx(-0.02, abs=0.002)
    assert m["yaw_kin_final"] == pytest.approx(-0.02, abs=0.002)
    assert m["radius_m"] == pytest.approx((80 / 3.6) / (0.02 * drv.FPS), rel=0.1)
    # The lateral acceleration is v^2 / r, and the speed it was taken at.
    v = m["v_final"] / 3.6
    assert m["a_lat"] == pytest.approx(v * v / m["radius_m"], rel=1e-9)
    assert 79.0 <= m["v_final"] <= 81.5


def test_measure_without_braking_from_100():
    d, _, rows, _ = drive("circle")
    m = drv.measure(rows)
    assert "d_100_0" not in m
    assert m["v_steer_in"] >= 60.0


def test_kinematic_yaw_takes_the_slip_off():
    # A car that turns its nose but not its path: the yaw rate is the
    # slip's rate, with the struct's sign.
    rs = []
    for i in range(20):
        rs.append({"x": 0.0, "z": i * 0.5, "slip": -0.01 * i})
    assert drv.kinematic_yaw(rs, 10) == pytest.approx(0.01)


def test_live_press_writes_timed_lines(tmp_path):
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p))
    lp({drv.THROTTLE, drv.RIGHT})
    lp(set())
    lp({drv.BRAKE})
    lp.f.close()
    # f0: pressed now on the flip clock, one line per action (an untimed
    # line waits out the one before it and a 200 ms gap).
    assert p.read_text().splitlines() == ["f0:right:1", "f0:a:1", "f0:x:1"]


def test_live_press_holds_a_held_action_longer(tmp_path):
    # A tap of two frames stays two flips; from a pedal's third frame on
    # each line holds two, so a line that misses its read leaves no gap.
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p))
    for acts in (
        {drv.RIGHT},
        {drv.RIGHT},
        set(),
        {drv.THROTTLE},
        {drv.THROTTLE},
        {drv.THROTTLE, drv.LEFT},
        {drv.THROTTLE},
    ):
        lp(acts)
    lp.f.close()
    assert p.read_text().splitlines() == [
        "f0:right:1",
        "f0:right:1",
        "f0:a:1",
        "f0:a:1",
        "f0:left:1",
        "f0:a:2",
        "f0:a:2",
    ]


def test_step_steer_on_the_stick():
    # --stick: the same step, its lock on the stick instead of the d-pad.
    d, _, rows, _ = drive("step", stick=True)
    steer = [r for r in rows if r["phase"] == "steer"]
    assert len(steer) == d.step_frames
    assert all("stick" in r["acts"] and "right" not in r["acts"] for r in steer)
    assert not any("stick" in r["acts"] for r in rows if r["phase"] != "steer")


def test_live_press_writes_the_stick_at_its_throw(tmp_path):
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p), stick_lx=16384)
    lp.lock = True
    lp({drv.STICK, drv.THROTTLE})
    lp.f.close()
    assert p.read_text().splitlines() == ["f0:lx=16384:2", "f0:a:1"]
    p2 = tmp_path / "live2.txt"
    lp = drv.LivePress(str(p2))
    lp({drv.STICK})
    lp.f.close()
    assert p2.read_text().splitlines() == ["f0:lx=32767:1"]
    # A diagonal: both axes in one press.
    p3 = tmp_path / "live3.txt"
    lp = drv.LivePress(str(p3), stick_lx=16384, stick_ly=16384)
    lp({drv.STICK})
    lp.f.close()
    assert p3.read_text().splitlines() == ["f0:lx=16384+ly=16384:1"]


def test_live_press_writes_the_brake_at_its_depth(tmp_path):
    # A partial brake for the pedals mod: the button with its depth; a
    # full one (255, the default) stays the plain press.
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p), brake_depth=128)
    lp({drv.BRAKE})
    lp.f.close()
    assert p.read_text().splitlines() == ["f0:x=128:1"]
    p2 = tmp_path / "live2.txt"
    lp = drv.LivePress(str(p2), brake_depth=255)
    lp({drv.BRAKE})
    lp.f.close()
    assert p2.read_text().splitlines() == ["f0:x:1"]


def test_live_press_holds_a_direction_longer_when_held_or_in_a_lock(tmp_path):
    # A heading tap that ended a frame late would wind the wheel up: a tap
    # of one or two frames holds one flip a line. A press held longer (a
    # bend) holds two from its third frame, so it reaches the game on every
    # frame; a held lock (the step's and the circle's steer phase) holds two
    # from its first.
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p))
    for _ in range(3):
        lp({drv.RIGHT})
    lp(set())
    lp.lock = True
    lp({drv.LEFT})
    lp.f.close()
    assert p.read_text().splitlines() == ["f0:right:1"] * 2 + ["f0:right:2", "f0:left:2"]


def test_run_rows_tells_the_press_of_a_lock():
    # The step test: the speed hold's taps, then full lock in the steer phase.
    car = Car()
    d = drv.Driver("step", car=73)
    w = csv.DictWriter(io.StringIO(), drv.OUT_COLUMNS)

    def rows():
        while True:
            yield car.row()

    class Press:
        lock = False
        seen = []

        def __call__(self, acts, at=None):
            self.seen.append((self.lock, d.phase))
            car.step(acts)

    press = Press()
    drv.run_rows(d, rows(), press, w, max_frames=5000)
    assert d.done
    assert any(lock for lock, _ in press.seen)
    assert all(lock == (phase == "steer") for lock, phase in press.seen[:-1])


def test_live_press_hold_is_settable(tmp_path):
    # A runtime that reads the live file every 50 ms needs a line to last
    # five flips, or a press lapses before the next read.
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p), hold=5)
    lp({drv.THROTTLE})
    lp.f.close()
    assert p.read_text().splitlines() == ["f0:a:5"]


def test_follow_log_reads_appended_rows(tmp_path):
    log = tmp_path / "run.log"
    log.write_text("[JP_TEL] f=1 mode=us car=73 old line\n")
    line = (
        "[JP_TEL] f=10 mode=us car=73 gear=2 spd=1.0000 rpm=900.00 yaw=0.6000000"
        " slip=0.0000000 pos=1.0000,2.0000,3.0000 vel=0.00000,0.00000,0.00000"
        " grip=1.00/2.00\n"
    )
    it = drv.follow_log(str(log), timeout=2.0)
    with open(log, "a") as f:
        f.write(line)
    row = next(it)
    assert row["frame"] == 10 and row["car"] == 73
    # The Xbox struct's yaw rate is per second; the row's per frame.
    assert row["yaw"] == pytest.approx(0.01)
    assert list(row) == tel.COLUMNS


def test_the_fly_by_is_waited_out():
    # The grid ignores the throttle for 300 frames: the run starts after
    # it, from rest, with the same measures.
    car = Car(flyby=300)
    d, _, rows, _ = drive("straight", car=car, brake_at_m=130.0)
    assert d.done
    accel = [r for r in rows if r["phase"] == "accel"]
    assert int(accel[0]["frame"]) > car.flyby
    assert float(accel[0]["spd"]) == 0.0
    m = drv.measure(rows)
    assert m["t_0_100"] == pytest.approx(100 / drv.FPS, abs=1 / drv.FPS)


def stadium(straight=1000.0, radius=100.0, step=5.0):
    """A closed line: two straights joined by half circles, from (0, 0) up
    +z and round to -x: heading() falls in the bends (right turns; the
    games' ground plane is mirrored, heading() grows towards +x)."""
    pts = []
    n = int(straight / step)
    for i in range(n):
        pts.append((0.0, i * step))
    k = int(math.pi * radius / step)
    for i in range(k):
        a = math.pi * i / k
        pts.append((-radius + radius * math.cos(a), straight + radius * math.sin(a)))
    for i in range(n):
        pts.append((-2 * radius, straight - i * step))
    for i in range(k):
        a = math.pi * i / k
        pts.append((-radius - radius * math.cos(a), -radius * math.sin(a)))
    return pts


def test_line_resamples_and_locates():
    line = drv.Line(stadium())
    assert line.length == pytest.approx(2000 + 2 * math.pi * 100, rel=0.01)
    s, off = line.locate(0.0, 250.0)
    assert s == pytest.approx(250.0, abs=1.0) and off == pytest.approx(0.0, abs=0.01)
    # Heading up +z, the side heading() grows towards (a LEFT press) is +x.
    assert line.locate(3.0, 250.0)[1] == pytest.approx(3.0, abs=0.01)
    assert line.locate(-3.0, 250.0)[1] == pytest.approx(-3.0, abs=0.01)
    # The bend turns right at 1/radius a metre.
    assert line.curvature(1000 + 50 * math.pi) == pytest.approx(-1 / 100.0, rel=0.05)
    assert line.ahead(line.length - 10, 20) == pytest.approx(30.0)
    (s0, n), _ = line.straights()[:2]
    assert n == pytest.approx(1000, abs=60)


def test_the_heading_hold_steers_back_to_the_left():
    # A held RIGHT makes heading() fall on every side (the simulated car
    # too): a car pushed right of its line is steered back with LEFT.
    car = Car()
    d = drv.Driver("straight", car=73, brake_at_m=200.0)
    pushed = False
    hdgs = []
    while not d.done:
        row = car.row()
        acts = d.step(row)
        if d.target is not None and not pushed:
            car.hdg -= 0.1  # a knock to the right
            pushed = True
        if d.phase == "accel":
            hdgs.append(car.hdg)
        car.step(acts)
    assert pushed
    # Back on the line's heading, give or take the taps' swing (this car
    # turns at once; with the opposite sign it would run off for good).
    tail = hdgs[-60:]
    assert drv.wrap(sum(tail) / len(tail) - d.target) == pytest.approx(0.0, abs=0.02)


class RampCar(Car):
    """The simulated car with the games' d-pad wheel: a held direction
    ramps the turn rate up to 0.02 rad a frame over five frames, a release
    lets it back at the same rate."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.wheel = 0.0

    def step(self, acts):
        want = (0.02 if drv.LEFT in acts else 0.0) - (0.02 if drv.RIGHT in acts else 0.0)
        self.wheel += max(-0.004, min(0.004, want - self.wheel))
        # The pedals as before, then the turn from the wheel, not the press.
        super().step(acts - {drv.LEFT, drv.RIGHT})
        if self.spd > 0:
            self.yaw = self.wheel
            self.hdg += self.wheel


def at_grid(line, s):
    car = RampCar(grid_frames=40)
    car.x, car.z = line.point(s)
    car.hdg = line.heading_at(s)
    return car


def drive_line(test, car, line, **kw):
    d = drv.Driver(test, car=73, line=line, **kw)
    out = io.StringIO()
    w = csv.DictWriter(out, drv.OUT_COLUMNS)
    w.writeheader()

    def rows():
        while True:
            yield car.row()

    n = drv.run_rows(d, rows(), car.step, w, max_frames=20000)
    out.seek(0)
    return d, n, list(csv.DictReader(out))


def phases(rows):
    ps = [r["phase"] for r in rows]
    return [p for i, p in enumerate(ps) if i == 0 or p != ps[i - 1]]


def test_corner_holds_the_line_through_a_bend():
    line = drv.Line(stadium(straight=600.0, radius=60.0))
    car = at_grid(line, 300.0)
    d, _, rows = drive_line(
        "corner", car, line, corner_kmh=50.0, corner_s0=300.0, corner_s1=300.0 + 60 * math.pi
    )
    assert d.done
    assert phases(rows) == ["wait", "probe", "rest", "accel", "hold", "corner", "brake", "end"]
    m = drv.measure(rows)
    assert m["v_corner_in"] == pytest.approx(50.0, abs=4.0)
    # The simulated car turns up to 0.02 rad a frame: a 60 m bend at 50
    # km/h needs a third of that, so it holds the line.
    assert m["off_max"] < 1.5
    corner = [r for r in rows if r["phase"] == "corner"]
    assert float(corner[0]["s"]) == pytest.approx(300.0, abs=2.0)


def test_corner_too_fast_for_the_run_up_enters_anyway():
    line = drv.Line(stadium(straight=600.0, radius=60.0))
    car = at_grid(line, 500.0)
    # 1 km/h a frame: about 210 km/h by the corner, 100 m on.
    d, _, rows = drive_line("corner", car, line, corner_kmh=300.0, corner_s0=100.0, corner_s1=150.0)
    assert "hold" not in phases(rows)
    m = drv.measure(rows)
    assert m["v_corner_in"] < 300.0


def test_long_stops_at_the_straight_then_runs_from_rest():
    line = drv.Line(stadium(straight=1000.0, radius=100.0))
    # The grid halfway down the far straight: the approach takes the bend.
    car = at_grid(line, 1000 + 100 * math.pi + 500)
    d, _, rows = drive_line("long", car, line, approach_kmh=50.0, long_brake_m=450.0)
    assert d.done
    assert phases(rows) == ["wait", "probe", "rest", "approach", "stop", "accel", "brake", "end"]
    go = d.go_s
    first = next(r for r in rows if r["phase"] == "accel")
    assert float(first["spd"]) == 0.0
    s_first, _ = line.locate(float(first["x"]), float(first["z"]))
    assert line.ahead(go, s_first) < 10.0 or line.ahead(s_first, go) < 15.0
    m = drv.measure(rows)
    # 1 km/h a frame: n frames cover n^2/432 m, 400 m in about 416.
    assert m["t_0_400m"] == pytest.approx(416 / drv.FPS, abs=2 / drv.FPS)
    assert m["d_brake"] == pytest.approx(450.0, abs=2.0)
    accel = [abs(float(r["off"])) for r in rows if r["phase"] == "accel"]
    assert max(accel) < 1.0


def test_speed_plan_takes_the_bends_and_brakes_for_them():
    line = drv.Line(stadium(straight=1000.0, radius=100.0))
    plan = line.speed_plan(10.0, 10.0, vmax=200.0)
    # Mid-bend: sqrt(10 m/s^2 x 100 m) = 31.6 m/s; mid-straight: the cap.
    mid_bend = 1000.0 + 50.0 * math.pi
    assert line.plan_at(plan, mid_bend) == pytest.approx(math.sqrt(1000.0) * 3.6, rel=0.05)
    assert line.plan_at(plan, 500.0) == pytest.approx(200.0)
    # Before the bend the plan falls no faster than the brakes allow: v^2
    # changes by 2 x 10 m/s^2 a metre at most.
    for s in range(700, 1000):
        a = line.plan_at(plan, s) / 3.6
        b = line.plan_at(plan, s + 1) / 3.6
        assert a * a - b * b <= 2 * 10.0 * line.step + 1e-6


def test_lap_drives_two_laps_on_the_plan():
    line = drv.Line(stadium(straight=600.0, radius=80.0))
    car = at_grid(line, 300.0)
    d, _, rows = drive_line("lap", car, line, laps=2, lap_lat=8.0, lap_brake=8.0)
    assert d.done
    assert phases(rows) == ["wait", "probe", "rest", "lap1", "lap2", "brake", "end"]
    m = drv.measure(rows)
    # The flying lap beats the standing one, and the car keeps to the line.
    assert m["t_lap2"] < m["t_lap1"]
    assert m["lap2_off_max"] < 2.0
    assert sum(m["t_lap2_s%d" % k] for k in range(1, 5)) == pytest.approx(m["t_lap2"], abs=0.02)
    # Deep in the bends the pedals hold the plan: sqrt(8 x 80) m/s, 91
    # km/h (near the exits the car speeds up for the straight ahead).
    bend = [
        float(r["spd"])
        for r in rows
        if r["phase"] == "lap2"
        and abs(line.curvature(d.grid_s + float(r["s"]), span=120.0)) > 1 / 85.0
    ]
    assert bend and max(bend) < 91.0 + 5.0
    # Two laps of the line, give or take the stop.
    assert d.run_s == pytest.approx(2 * line.length, abs=5.0)


class StallCar(RampCar):
    """The ramp car, stopped dead (a wall) from a given frame."""

    def __init__(self, stall_at, **kw):
        super().__init__(**kw)
        self.stall_at = stall_at

    def step(self, acts):
        super().step(acts)
        if self.frame >= self.stall_at:
            self.spd = 0.0


def test_a_stalled_lap_ends_stuck_and_untimed():
    line = drv.Line(stadium(straight=600.0, radius=80.0))
    car = StallCar(stall_at=1600, grid_frames=40)
    car.x, car.z = line.point(300.0)
    car.hdg = line.heading_at(300.0)
    d, _, rows = drive_line("lap", car, line, laps=2)
    assert d.done
    assert phases(rows)[-2:] == ["lap1", "stuck"]
    m = drv.measure(rows)
    assert "t_lap1" not in m
    assert "lap1_off_max" in m


def test_delay_lands_each_press_that_many_frames_later():
    car = Car()
    d = drv.Driver("straight", car=73, brake_at_m=130.0, delay=4)
    out = io.StringIO()
    w = csv.DictWriter(out, drv.OUT_COLUMNS)
    w.writeheader()
    pressed = {}

    def rows():
        while True:
            yield car.row()

    def press(acts):
        pressed[car.frame] = set(acts)
        car.step(acts)

    drv.run_rows(d, rows(), press, w, max_frames=5000, delay=4)
    out.seek(0)
    decided = {int(r["frame"]): set(r["acts"].split("+")) - {""} for r in csv.DictReader(out)}
    end = max(pressed)  # the release after the run, not a decision
    checked = 0
    for f, acts in decided.items():
        if f + 4 < end:
            assert pressed[f + 4] == acts
            checked += 1
    assert d.done and checked > 300


def test_live_press_writes_flip_timed_lines_with_a_delay(tmp_path):
    p = tmp_path / "live.txt"
    lp = drv.LivePress(str(p))
    assert lp.timed
    rows = [dict(Car().row(), frame=f) for f in (500, 501, 502)]

    class Fixed:
        phase = "x"
        done = False
        grid_s = None
        s = None

        def __init__(self):
            self.acts = iter([{drv.THROTTLE}, set(), {drv.BRAKE, drv.LEFT}])

        def step(self, row):
            return next(self.acts)

    w = csv.DictWriter(io.StringIO(), drv.OUT_COLUMNS)
    drv.run_rows(Fixed(), iter(rows), lp, w, max_frames=3, delay=5)
    lp.f.close()
    # Each frame's actions for its flip five on, held that one flip.
    assert p.read_text().splitlines() == ["f505:a:1", "f507:x+left:1"]


def test_a_log_glob_waits_for_the_runs_own_log(tmp_path):
    old = tmp_path / "a" / "game-stdio.log"
    old.parent.mkdir()
    old.write_text("an earlier run, still writing\n")
    pattern = str(tmp_path / "*" / "game-stdio.log")
    before = set(drv.glob.glob(pattern))
    with open(old, "a") as f:
        f.write("more\n")  # newer than the driver's start, but not its run
    assert drv.wait_new_log(pattern, before, timeout=0.3, poll=0.05) is None
    new = tmp_path / "b" / "game-stdio.log"
    new.parent.mkdir()
    new.write_text(
        "boot\n[JP_TEL] f=10 mode=jp car=73 gear=2 spd=1.0000 rpm=900.00 yaw=0.6000000"
        " slip=0.0000000 pos=1.0000,2.0000,3.0000 vel=0.00000,0.00000,0.00000"
        " grip=1.00/2.00\n"
    )
    got = drv.wait_new_log(pattern, before, timeout=1.0, poll=0.05)
    assert got == str(new)
    # A new log is read from its start: its rows may predate the driver.
    row = next(drv.follow_log(got, timeout=1.0, from_start=True))
    assert row["frame"] == 10
