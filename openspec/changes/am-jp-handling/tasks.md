# Tasks: the original JP handling as an opt-in mode

Each milestone ships a build that a player can try with the mod on, and
leaves stock unchanged with it off.

## 0. Toolkit (own branch, toolkit worktree off posix-host/portability)
- [x] 0.1 Mod API v12: `in_eax`, `in_ebx`, `in_esi`, `in_edi`, `in_ebp` in
  `struct xbox_mod_call`, filled at entry (design D4); `mod.h` and
  `docs/runtime/mod-howto.md`.
- [x] 0.2 A ctest: a hook on a lifted function that takes `eax` reads it.
  Done in `tests/mod_hook` with a stand-in body (`sub_plain`), not a lifted
  one: it sets the `g_*` globals generated code keeps `eax`, `ebx`, `esi`
  and `edi` in, and checks that `recomp_hook_run` copies them, that every
  pre and post reads the entry values, and that writes are dropped. No
  generated body runs. The first real check is 3.1: a hook on
  `car_moment_func` or `brake_func` reads `in_eax` as the player pointer;
  record it there.
- [x] 0.3 Gates (design D11), review, merge; the game builds against
  the local toolkit (`XBOXRECOMP_DIR`) until the next pin round.
  Done: mod-api-v12 at d5ccb49a merged into posix-host/portability as
  6a44a495 (2026-12-02); gates: the full posix_ctest (201
  pass), build-all BLiNX 2 and 1 on macOS and native Windows, the BLiNX 2
  golden on Metal and PC D3D11. Later JP toolkit work goes on
  `am-jp-toolkit` off posix-host/portability.

## 1. Groundwork
- [x] 1.1 Prove the map (design D3): for each root, its callees, field
  offsets and float constants against the US routine, every Xbox caller,
  and a trace run showing one call per car per frame. Place `get_tune_ps`,
  `get_tune_car_weight`, `set_car_base_data`, `set_def_weight`.
  Done (D3): every root checked, a new root R10 `get_weight_move`
  (0x0D35F0, the weight transfer: JP 0.1, U.S. 0.2), R8 reduced to the
  engine (the tune routines are display only), R9 to 0x0D3A20, R4 adds
  `traction_control`. Trace (`RECOMP_TRACE=jp_tel`, the race route, eight
  cars): each root once per car and frame (`traction_control` twice,
  `engine_parts_eff_func` and `rpm_control_for_speed` at most once).
  Placed: `get_tune_ps` 0x0C75F0, `get_tune_car_weight` 0x0C6C70,
  `set_car_base_data` 0x0C25E0, `set_def_weight` 0x0C24E0 (no port: the
  same values but for `dod_a_00`, which JP lacks).
- [x] 1.2 Record each root's convention, return and `ret n` (design D4);
  the hook slots in `game.toml` `[mods]`; `analyze`, `recomp`.
  Done: the D4 table; 14 slots (`set_car_base_data`, `set_def_weight`,
  R1-R10 and `traction_control`), all void with `ret` 0, all `no_st0`;
  `config/hook_functions.json` regenerated.
- [x] 1.3 `scripts/am_jp_offsets.py`, `src/jp_handling/jp_player_map.h`,
  `scripts/test_jp_offsets.py` (design D6).
  Done: the tests pair two synthetic ELFs, check that every `JPX()` the
  ports name is placed and not ambiguous and that the header holds offsets
  only; with `AM_JP_ELF` and `AM_US_ELF` set, the committed header is the
  script's output (checked).
- [x] 1.4 `scripts/am_jp_import.py` and `scripts/test_jp_import.py` on a
  synthetic ISO (design D7).
  Done, and checked on the real discs on the PC: the JP image copies a
  file with the known sha256, the U.S. image is refused. The default
  path's move to the data directory is open for 2.1 (D7).
- [x] 1.5 PCSX2 telemetry over PINE and the recomp's `jp_tel` trace row;
  the reference car, course and input recordings; baseline runs of JP
  (PCSX2), US (PCSX2) and the recomp with the mod off (design D10).
  Done: `jp_tel` writes the player's car each frame in both modes (the
  fields of D10); `scripts/am_pine_tel.py` (tests in
  `scripts/test_pine_tel.py`) reads the same columns over PINE, and from a
  recomp log. The reference (D10): Time Attack at Suzuka from its grid,
  the Honda Integra Type R DC5 (car 73 on every disc), stock, AT. The
  inputs are a closed-loop driver, `scripts/am_drive.py` (tests in
  `scripts/test_drive.py`), not frame-timed recordings: the menus are a
  savestate in PCSX2 (slot 2 of each disc, on the PC) and
  `scripts/am_drive_nav.pad` on the recomp, and the driver drives from
  the grid on every side. Baselines: `straight`, `step` and `circle`, three
  runs each on the JP and U.S. discs in PCSX2, one each on the recomp with
  the mod off; the table is in D10. The recomp matches the U.S. disc on
  the straight (within 1%); its step and circle enter 2-5 km/h faster (its
  actions land about three frames later), to fix before the A/B of 2.4.
  The yaw rate (+0x23C) is live in a driven run: per frame on the JP disc,
  per second on the U.S. one and the Xbox (D6, a unit the R5 port keeps at
  its boundary, task 3.1).
  Runs 1 and 4 follow the course: `am_drive.py line` reads the CPU
  drivers' line over PINE (the U.S. disc's drives every side), `long`
  (run 1: 0-400 m and the speed at the brakes on the longest straight)
  and `corner` (run 4: a sweep of set speeds through the S after the
  grid) follow it. PCSX2 baselines on both discs are in D10 (JP: 0-400 m
  11.08 s, 184 km/h at 540 m, carries 135-139 km/h through the S and
  leaves it from 155 in; U.S.: 11.8 s, 206 km/h, carries 101-103.5 and
  slides). The heading hold's steering sign was wrong; no earlier run
  tapped, so their numbers stand.
  The live pad file is now read once a flip (toolkit mod-api-v12
  c1731789, `pad: read the live pad file once per frame`), and the
  driver's live hold is per action (D10): with it the recomp's step
  matches the U.S. disc (the 2-5 km/h entry gap was the 50 ms poll) and
  run 1 does too (0-400 m 11.77 s, 205.8 km/h at the brakes;
  U.S. 11.77-11.80, 205.7-205.9). The circle still enters at 64 against
  PCSX2's 60: the recomp's AT shifts up off the throttle where the PS2
  holds second (game behaviour, not input).
  The setups the user added on 2026-12-02 (D10): `dc5-tuned` (the
  arcade "auto tuning") and `supra` (the Supra JZA80, car 0 on every
  disc). Every setup has every run on every side (PCSX2 slots 2-4 on both
  discs; the recomp's `h4*` runs, driver 9416e3f); the tables are in D10.
  The recomp is the U.S. disc on all three, but for the circle's entry
  (its AT upshifts off the throttle) and the tuned DC5's run 4 at
  130-140 km/h, where it slides in four tries of six and the U.S. car
  does not.
  `dc5-tuned` keeps the arcade auto tuning (the user, 2026-12-02). Read
  from the car (D10; `jp_tel`'s `info`, `unlocks` and `player` lines,
  PCSX2 over PINE): the race's `car_info` slot, the unlock bits and the
  player struct are the same for `dc5` and `dc5-tuned` on every side,
  since the race load writes over what the auto tuning set, and the
  Xbox's are the U.S. disc's. The baseline stands. The tuned route's
  slides at 130-140 are the recomp's: 4 tries of 12 over both routes
  against none of 4 on the U.S. disc; follow-up the tracker item (physics or
  input timing).
## 2. Milestone 1: the tables and one routine
- [x] 2.1 The `jp_handling` mod: settings (design D8), the env rows,
  `docs/env.md`, `packaging/config.default.toml`, the Mods page row.
  Done: `mods."jp_handling.enable"` (off by default, `RECOMP_AM_JP_HANDLING`)
  and `mods."jp_handling.elf"` (`RECOMP_AM_JP_ELF`); the Mods page row
  "Handling: JP original" and a "JP ELF" line naming the path read and
  whether it was found, missing or another file. The ELF's default moved
  to the game's data folder (beside the saves; D7's open point), then
  `game_files/jp/`; `scripts/am_jp_import.py` copies it there, checked on
  the PC on the real JP disc (the U.S. one refused). Run with the menu
  off and the mod off, the mod is not inited at all (`mods=none`).
  The M1 review found the default unused with the mod on from the start:
  the mods init before the game's paths, so the read missed the data
  folder and never retried. Now the read waits for the paths (design D8).
  Checked on the Mac build (am-wf-m1-fix1): `RECOMP_AM_JP_ELF` unset, the
  mod on from the start, a data folder (`RECOMP_HDD_DIR`) into which
  `am_jp_import.py` copied the ELF by its default, the race route:
  "the JP ELF: <data folder>/jp/SLPM_651.24, tables read (425 car
  words)", then the JP race start.
- [x] 2.2 The ELF loader: hash, symbol table, `jp_tables` (design D7).
  Done: size and sha256, then the tables by symbol (`tire_grip_spec`,
  `tire_stage_adjust_tbl`, `stgae_material_data`, the axle scales,
  `car_status_tbl`'s per-car words), each checked against its symbol's
  size; a failure is missing, another file or unreadable on the Mods page.
- [x] 2.3 The per-car fields: the list from the ports, the swap at race
  start and the restore at race end.
  Done: every word in which a JP `*_status` struct differs from the U.S.
  one but the +0x004 flags: 425 words of 60 cars (rev limit, final drive,
  gear speeds, a few engine and suspension words), in
  `jp_car_fields.h` (car indices and offsets only; made and checked by
  `scripts/am_jp_car_fields.py`, test `scripts/test_jp_car_fields.py`).
  None is one of the 7 words the Xbox changed against the U.S. disc. The
  JP words go in at a JP race's first root, the Xbox ones back once no
  root has run for two frames (race over, paused) or the mod turns off:
  on the PC a pause put them back 2 frames in and the JP words in again
  on resume.
- [x] 2.4 R3 `get_friction_circle` ported (`friction_circle_control`), with
  its unit vectors. A/B: cornering (D10 run 4).
  Done: the port matches the JP MIPS bit for bit on 1000 random states
  (`scripts/test_jp_friction.py` over `scripts/jp_mips.py`, with your
  own ELF). The A/B is D10's "M1 A/B": on the PC (D3D11) the mod on
  holds run 4's S at every set speed to the run-up's top (147.8 km/h),
  carrying the U.S. speed (at most 104.9, at 130) until M2 ports the integrator
  and the slip terms; 0-100 km/h 3.52 s against 3.62 with the mod off.
  With the mod off the straight matches the U.S. disc. That is M1's stock
  check: no same-run comparison of telemetry and frames against main's
  build has been made (task 6.2's, before the merge to main).
  The surfaces (the M1 review, design D7): the port took the Xbox's rows
  on the five stages whose count differs from JP's, under JP's stage
  adjust, which counts the U.S. stage grip twice. It now takes JP's rows
  on every course, a floor type past JP's count reading the rows after
  them as the JP code does; the unit vectors cover those types (2, 5, 6,
  11, 12 to the Xbox's counts) against the MIPS. The U.S.-only courses
  (0, 2, 5, 6), which JP never raced, take option 2 (the user,
  2026-12-03; design D7): the Xbox's rows and U.S. stage adjust under
  JP's flat grip spec (`jp_stage_surfaces_us`, test
  `scripts/test_jp_friction_us.py`: synthetic tables against a float32
  reference, no game file; three mutations each fail it).
  Checked on the PC (D3D11, 29f27b3, the DC5, `straight`, nav pads
  `am_drive_nav_osaka.pad` and `am_drive_nav_dirt.pad`):
  - US Dirt Track (2), mod on: `course=2 rows=xbox floor=0,0,0,0`, grips
    at rest 455.66/274.42 (U.S. 412.58/248.47), i.e. load x 0.96 x 0.5
    (the Xbox's dirt row) x 1.0 (U.S. adjust) x 1.3; JP's placeholder
    rows would have given about twice that. 0-100 km/h 6.27 s.
  - Osaka (11), mod on: `course=11 rows=jp floor=0,0,0,0`, grips at rest
    1002.45/603.72 (U.S. 1105.71/665.91). PCSX2 on the JP disc, the same
    car and course at its grid (stage byte 11, floor types 0, loads
    730.23/439.77 as on the Xbox): 911.32/548.84. The port's formula on
    the JP disc's inputs gives exactly that (730.23 x 0.96 x 1.0 x 1.0 x
    1.3); the 1.1x left is the tyre grade the race gives the car, 1 on
    the Xbox and 0 on the JP disc (JP adjust 1.1 against 1.0 at Osaka):
    the race load writes the U.S. part grades into `car_info` (design
    D10, `car_info` +0x0E..+0x12). Whether the JP mode should also restore
    the JP stock part grades was open (follow-up, not M1's; done in 3.4).
  - Mod off (Suzuka `straight`): 0-100 3.68 s, 100 m in 5.03 s at 123.5
    km/h, 133.5 at the brakes, 100-0 in 16.8 m, no `jp_tel` grip lines:
    the M1 baseline and the U.S. disc (D10).
  The struct-map check (design D12): every field R3 reads and writes was
  checked against the Xbox `friction_circle_control` (sub_000CB6F0) by
  the M1 review; the unit vectors cannot catch a wrong `JPX()` entry.

## 3. Milestone 2: the full dynamics
- [x] 3.1 R5 `car_moment_func` and its subtree (the JP integrator).
  Record here that the hook's `in_eax` is the player pointer (the first
  check of 0.2 on a lifted body). Done (game b731499): `in_eax` is the
  player. On the PC the pre found `player_work[0]` there on every frame of
  every run, and the jp_tel counts show each root once per car and frame.
  The port stops before `set_car_matrix` and guest-calls the Xbox's
  (eax = the player), with the units turned at the boundary (design D6).
- [x] 3.2 R4 `driving_force_control`, R1 `resistance_control`, R2
  `add_brake_friction`, R7 `brake_func`. Done (b731499): R4 and R2 are full
  ports. R1 and R7 are posts that put JP's numbers over the Xbox's
  (gradient x0.25 x1.2 and JP's rolling rows; the brake force halved, or
  JP's formula for a computer's car). JP's -0.4 engine brake goes with R4.
- [x] 3.3 R8 engine and tune. Done (b731499, 1ac3e91): engine_eff_control
  on JP's tables; rpm_control_for_speed with JP's rev_control;
  turbo_control2, muff_control and engine_eff_control skipped for the
  computer's cars (three new hook slots); JP's free-rev step 0x154 = 2
  (player_status_init, found on the PC). "Tune": the tune screens are
  display only (D3).
  The unit vectors (`scripts/test_jp_dynamics.py`) match the JP MIPS bit
  for bit for each of these, 400 states each.
- [x] 3.4 A/B: all five runs of D10 within the pass bar. Round 1 on the PC
  (D10, M2 A/B): straight and run 4 within the bar once the car carries
  JP's stock part grades (an open question to the user, D10); step and
  circle wait on R6 (task 4.1), as the steering lock sets their radius.
  Done for straight, run 1 and run 4 (D10, M2 A/B round 2), their pass
  deferred for step and circle to milestone 3 (task 4.2), as the user
  set (2026-12-03). The user's answer: (a), the JP disc's stock parts.
  Game d437e4a: a post on `parts_data_sub` (0xB3D60, a new hook slot, not
  a root), the car select's stock write, zeroes `car_info` +0x0E (tyre
  grade), +0x10 (the brake kit grade, the byte not placed before), +0x11
  and +0x12 (the pads) where the Xbox writes the U.S. row (01 02 0c 0c),
  as JP's `clear_parts_work_sub` does there. The player's choices are
  told apart by the call: the garage's paths never make it, and the auto
  tuning comes before it and is overwritten on every disc (on the PC,
  `dc5-tuned`: 03 00 03 1d 1d, then the JP zeros). The switch off puts
  the U.S. bytes back. On the PC (D3D11), mod on: `dc5`, `dc5-tuned` and
  `supra` within the bar on straight, run 1 and run 4 (0-100 km/h within
  1%, the brake speeds within 0.1%, 0-400 m within 0.4%, run 4's carried
  speed within 3%); the stop 4-6% short. Step and circle recorded: the
  DC5s turn twice as tight as JP, the Supra spins (U.S. lock, R6). Mod
  off: straight and step the U.S. disc, `car_info` the Xbox's; run 4 at
  140 slid (not this change's).

## 4. Milestone 3: steering and assists
- [x] 4.1 R6 `steering_func` with `sat_control` and the JP steering-lock
  tables; the force-feedback path (`gt_force_control` reads the SAT).
  Done (game 4164cc8; design D3, "R6, the steering"): the player's car runs
  JP's `steering_func`, `get_max_steer_deg` (JP's six lock tables, 32 rows
  of 10 km/h, read from the player's ELF), `sat_control` and
  `steering_effect_func` (its `ran_suu` draw a guest call, one a frame as
  stock), on the Xbox's controller read as the Xbox reads it; the
  computer's cars keep the Xbox routine (their drawn wheels only). The
  force-feedback path needs no port: no JP routine reads the SAT (JP's
  `gt_force_control` drives the GT Force's spring from the speed and the
  wheel's position), and the Xbox's drives the rumble from the effect
  fields both builds write alike; the SAT goes to `jp_tel` (`sat=`). The
  unit vectors (`scripts/test_jp_dynamics.py`, 400 states each) match the
  JP MIPS bit for bit: `get_max_steer_deg` on a pad and a GT Force,
  `sat_control`, `steering_func` on the d-pad, the stick and nothing
  pressed, and on a GT Force through JP's shaping (in the harness; the mod
  reads the Xbox's wheel linearly). The struct-map check is in D12.
- [x] 4.2 A/B: the step steer (D10 run 5) and a lap on the reference
  course, pad and wheel.
  Round 1 (D10, "M3 A/B, round 1"; the PC, D3D11, game 4164cc8 and the
  driver f4c3e42): on the pad, the step and the circle are the JP disc's
  on `dc5`, `dc5-tuned` and `supra` (yaw final and peak within JP's
  spread, step radius 16.0-16.6 m against 15.3-16.7, circle 12.3-12.7
  against 12.0-12.4, JP's slip); run 4 has JP's shape (the Supra leaves
  at 150, the tuned DC5 at 155, as on the JP disc); the straight is
  unchanged. Mod off: straight, step and circle the U.S. disc. The driver
  holds a direction two flips from its third frame (f4c3e42: held presses
  reached the game every other frame).
  Round 2 (D10, "M3 A/B, round 2: the lap"; driver 773ddf1, 229b438):
  the `lap` test (two laps of Suzuka's line on a speed plan from its
  radii, the same on every side) gives flying laps within 0.5% of the JP
  disc's on `dc5` and `supra` at two plans (`dc5` at 18 m/s^2: 135.4-135.5
  s against 136.1; `supra` at 24: 122.7-122.8 against 122.5), the sectors
  within 1.1%, JP's top and hairpin speeds and JP's slip for the lateral
  load; the U.S. disc is 3.7 s slower. M3's DC5 runs up to 5 m wide in a
  180 km/h kink where the driver may only tap (the wheels reach 2-3 of
  the 4.4 degrees); a step steer at 130 km/h is the JP disc's (radius
  34.8-36.5 m against 34.2-36.5, yaw and slip alike), and the JP disc's
  wheel, read over PINE, steps and returns as the port's. Run 4 at 145
  on the stock DC5: two holds in four retries (JP five of five), the
  carried speed within JP's spread or 2% under. The mod-off lap is past
  U.S. Tuned's limit on this plan (it and the U.S. disc spin); the
  mod-off check stays round 1's. The wheel: the user closed its A/B on
  the bit-exact unit vectors of the wheel path (2026-12-03;
  `scripts/test_jp_dynamics.py`: `get_max_steer_deg` and `steering_func`
  on a GT Force, through JP's shaping, against the JP MIPS). Follow-up,
  open: a run on a real wheel, pad file against the JP disc, when the
  bench has one (D10, "The wheel").
- [ ] 4.3 Follow-up: an A/B on a real steering wheel, the
  recomp in JP mode against the JP disc in PCSX2 with the same input,
  when the bench has a wheel (D10, "The wheel"). Not a merge gate.
- [x] 4.4 The analog stick's curve (release prep, D10 "the analog
  stick"): part way the mod read the Xbox's stick curve (half throw:
  0.116 of the lock) where the JP disc reads the PS2's (0.263). The
  user's answer (2026-12-04): JP mode maps the Xbox stick onto the PS2
  curve, the tilt past 40 over 87 after scaling the Xbox axis onto the
  PS2 stick's range; U.S. mode and the mod off keep the Xbox's curve; the
  d-pad and the wheel are unchanged.
  Done (game bc65e1e; design D3 "The stick in JP mode", D10 "Release
  prep: the stick on the PS2's curve"): `jp_steer_decode` takes the raw
  sThumbLX (the game's copy) onto the PS2 range, |raw| x 127 / 32767,
  then JP's read; the x axis only, so the stick pushed forward never
  steers. Unit tests in `scripts/test_jp_steer_input.py` (the throws,
  every raw value, the Xbox's dead-zone band, the fallback from the pad's
  x, the d-pad and wheel unchanged). On the PC the stick step at half
  throw is the JP disc's (share 0.264 against 0.263, radius 58.6 m
  against 57.2-57.5, yaw alike) and at full throw too (yaw alike, radius
  15.4 m against 16.4-16.8, mostly the low speed the driver's hold left:
  task 4.5, where the a_lat comparison leaves a possible 2% grip gap
  open, task 4.6). A JP straight with the pedals mod on: both
  act (full brake: 23.6 m, JP's; half brake 33.6 m). Mod off: stock.
- [x] 4.5 Stick settings (the user, 2026-12-04): the JP mod's page exposes
  the analog stick's steering in a JP race as player settings, live
  (design D3 "The stick's settings", D8): a preset, `ps2` (the default,
  task 4.4's curve), `xbox` (the Xbox game's own) or `custom`; for
  `custom` a dead zone (default 31%, the PS2's), a response exponent
  after it (default 1.0) and the tilt of full lock (default 100%). The
  d-pad, the wheel, U.S. mode and the mod off stay as they are. Defaults
  reproduce task 4.4 bit for bit (unit tests: `ps2` and `custom` at its
  defaults against 4.4's decode on random inputs, `xbox` against the
  Xbox's own read, the custom curve's shape). Env rows, docs/env.md,
  playing.md's JP section, CHANGELOG. On the PC: the mod's page in the
  menu (a screenshot for the user), a half-throw step switched live to
  `custom` with a 10% dead zone, the mod-off stock check. With it, release
  prep's two review minors: (a) the PS2 preset reads the stick's whole
  tilt from x and y, as JP's `steering_func` does (pad +0x4C), checked
  against PCSX2 with a diagonal; (b) the full-throw step's 15.4 m radius
  against the JP disc's 16.4-16.8 m explained and the claim made to
  match.
  Done (game 3e648cb, 2bebe8a; design D3 "The stick's whole tilt" and
  "The stick's settings", D8, D10 "Stick settings"): `struct jp_stick`
  and `jp_stick_set` in jp_steer.c, the four settings on the mod's page
  (`stick`, `stick_dead_zone`, `stick_curve`, `stick_full_lock`), live
  through `on_setting`. The PS2 and custom presets read the stick's
  magnitude and angle half from x and y as `update_pad_stick_dir` does.
  On the x axis the decode is task 4.4's: bit for bit against bc65e1e's
  C on 600,000 cases. 22 tests in `scripts/test_jp_steer_input.py`. On
  the PC: the page's screenshot; a half-throw step switched live from
  `ps2` to `custom` with a 10% dead zone, its share going from 0.264 to
  0.439 at the switch's frame; the half diagonal is the JP disc's
  (magnitude 89, share 0.563, radius 27.9 m against 27.7 m); straight
  up steers right and straight down left in PCSX2 (its stick at x -1)
  and in the unit tests; on the recomp through `--stick-ly` after the
  review (below). (b): not the decode: the wheels were at full lock on
  every frame. The driver now reports `a_lat` and `v_final`. Mod off:
  stock.
  Review fixes (game a97cc90; design D3 "The stick's whole tilt", D10
  "Stick settings"): the raw y counts only when the pad's y (+0x32) is
  its read, so a pad the game zeroed or fed under a stick held up or
  down no longer steers (a unit test; 23 tests). On the PC: straight up
  steers right (127r, 16.0 m, 28.6 m/s^2) and straight down left (127r,
  until the wall) on the recomp; the half diagonal still 89r and 27.7 m.
  (b) restated: the 15.4 m run's a_lat (29.3) is near the JP disc's, so
  its short radius is mostly its speed (76.5 km/h); the rerun's 16.6 m
  inside the JP range is two offsets (77.9 km/h, a_lat 28.2), no
  confirmation. Over seven full-throw runs on this decode the a_lat is
  28.2-30.1 m/s^2 (mean 29.2) against the JP disc's 29.7-30.1 (mean
  29.9, two runs), four of seven below its range; the radius 15.4-17.2
  m against 16.4-16.8. Open in task 4.6. Mod off: stock.
- [ ] 4.6 Follow-up, not a gate, as 4.3. Full-lock grip on
  the stick (follow-up of 4.5's review): over
  the 1.5 s step the recomp's full-lock a_lat reads about 2% (up to 6%)
  under the JP disc's, within the step's scatter. Compare a steady full
  lock on both discs (the circle on the stick at full throw, or a longer
  step with a firmer speed hold), several runs per side, before saying
  the full-lock dynamics match; if the gap holds, find it.

## 5. Milestone 4: AI, ghosts, replays, system link
- [x] 5.1 R9 replay paths; replays play in the mode they were made in.
  Found (design D9.3): replays and ghosts are keyframes on both discs, so
  nothing desyncs; playback recomputes only rpm, sound and body movement.
  The replay after a race plays in its race's mode; a saved replay has no
  mode field and plays in the switch's mode (cosmetic only).
- [x] 5.2 Ghosts and records in JP mode go to `jp_records` (design D9.3).
  `RankingWork` holds the JP set while the mod is on; hooks on
  `ranking_default` 0xDA390, `game_load_set` 0xE8980 and `game_save_set`
  0xE8880 keep the stock save U.S.-only and write `<hdd>/jp/jp_records`.
  The session ghost (memory only, keyframes) is left as it is.
- [x] 5.3 System link refused in JP mode (design D9.4): a race whose
  race state byte +0x3A is 3 runs stock (car words and U.S. parts back),
  with one log line and a toast; no menu greying.
- [x] 5.4 CPU drivers: a race against CPU cars in JP mode; port
  `em_stearing_func` and `em_acc_limit` only if they misbehave (D9.2).
- [x] 5.5 Bundle the JP data (the user, 2026-12-03; design D7 rewritten):
  `scripts/am_jp_bundle.py` (tests `scripts/test_jp_bundle.py`) makes
  `src/jp_handling/jp_bundle.c` from SLPM_651.24 (sha256-checked, the same
  bytes from the same file, `--check`); the mod runs on it and no longer
  goes dormant without the ELF; the player's ELF, when there, is a
  cross-check (one `[MOD jp_handling]` line on a difference); the unit
  vectors run on the bundle; docs and env rows say the ELF is optional.
  Then a JP run on the PC with no ELF gives the same `jp_tel` lines as
  with it (one straight), and the mod-off stock check holds.
- [x] 5.6 R10 `get_weight_move` (found in M2, design D3): JP clamps the
  weight transfer at 0.1 of the weight (the Xbox 0.2) and moves the
  computer's cars' weight too. Port it as M2's routines were (bit-exact
  unit vectors against the JP MIPS on 400 states), record it in D3's
  table and D12's struct-map check, and rerun the straight, corner and
  lap A/B on `dc5` to show it within the bar.
  Results for 5.4-5.6 in D10, "M4 A/B, round 1": R10 within the bar; the
  bundle alone gives the same table-driven `jp_tel` lines; the computer's
  cars hold the road in JP mode, so no `em_*` port. Round 2 (D10, "M4,
  round 2"): a game save with the mod on writes `<hdd>/jp/jp_records`
  (95de246 makes the folder) and leaves `GameData` byte for byte the
  mod-off save's, with the JP set the defaults or a set unlike them; a
  real link race cannot run (the toolkit stubs XNet).

## 6. Release
- [x] 6.1 `docs/playing.md` (how to supply the ELF), `CHANGELOG.md`.
  Done: playing.md's "JP handling (opt-in)" (the Xbox game is all a
  player needs; the JP disc's ELF an optional cross-check through
  `scripts/am_jp_import.py`), the README's Mods row, CHANGELOG
  [Unreleased].
- [x] 6.2 Gates (design D11): the stock check with the mod off on D3D11
  and Metal, the goldens if any, the A/B report attached to the tracker.
  Done (D10, "Release prep"): the mod-off straight on D3D11 (PC) and
  Metal (Mac) before and after main's merge (096f067), M4's and the U.S.
  disc's numbers, no mod line; the game has no goldens; the Mac and PC
  builds, `pytest scripts` (with and without the ELFs) and ruff. No
  toolkit change (the game builds against posix-host/portability), so no
  ctests; the full posix_ctest waits for the user's word on the Mac's
  disk. The A/B report (design.md, D10) is. Also done here:
  the M3 and M4 review minors (the stick's decode under test and the
  stick step against the JP disc, `sat=` 0 outside a JP race, the JP set
  kept in memory over the save, the real wheel as 4.3 and the tracker item, the
  R6 vectors run with AM_JP_ELF and AM_US_ELF, task 5.2's JP time saved
  and reloaded on the PC).

## 7. Milestone 5: Auto Modellista: International (the user, 2026-12-03)
Design D13. The branding follows the mod: on, the game reads "Auto
Modellista: International"; off, stock.
- [x] 7.1 Survey (D13's table): where the game says "U.S.-tuned" or
  names itself, and what else could show both models, each with where it
  lives (texture, audio, movie, string, code) and a verdict.
- [x] 7.2 The title logo (D13 1, 2): a host image for the two top tiles
  and the small logo: "U.S.-tuned" erased, "international" drawn on its
  arc in our own font and the tile's gold, at the render scale. A unit
  test of the edit on a synthetic tile (no game bytes).
  Done: `jp_brand_tile` (`src/jp_handling/jp_brand.c`), tested by
  `scripts/test_jp_brand.py` over `scripts/c/jp_brand_check.c`: the
  erase and draw on a synthetic tile at scales 1 and 2, and the letters'
  clearance at scales 1-4 (15 pieces of ink, the four counters of "e",
  "a", "o", "a" open). The review found the first font's "a" and "e"
  filled in ("internotionol", m5/shots/on1): the font now has stems
  heavier than bars, square-cut ends and the logo's slant (D13), retaken
  in m5/shots/on2.
- [x] 7.3 The title call (D13 3): `NA_0181.adx` silenced from 1.90 s by a
  file-read filter, only after its header matches. A unit test on a
  synthetic ADX stream split over reads as the game's are.
  Done: `jp_brand_adx_read`, tested by `scripts/test_jp_brand.py` over
  `scripts/c/jp_brand_check.c` (piece sizes 51200 down to 18, another
  clip at the place, a seek into the clip). The toolkit runs the filter
  before the read's status block and event say done (toolkit
  kernel_directory_posix's event read).
- [x] 7.4 The name (D13 5, 6): the window title and menu header with the
  mod on; the Mods page help.
  Done: `brand_frame` names the window and the menu's header from the
  guest frame; the enable help says so.
- [x] 7.5 Toolkit, mod API v13 on `am-jp-toolkit` (D13): `host_image` and
  `file_read`, following the mod's state; targeted ctests; docs
  (`mod.h`, `docs/runtime/mod-howto.md`).
  Done: toolkit 0e76cace (`file_read_filter.c`, switched `nv2a_host_image`
  slots, `docs/runtime/config.md` too, reset-statics rows); ctests
  mod_hook, host_image, kernel_directory_posix and the eight other mod
  tests pass. The full posix_ctest waits for the user's word.
- [x] 7.6 Follow-ups recorded (D13 4, 7; CPU and GLES host images) in
  the tracker; the orchestrator records them in the workspace TASKS.
  Done: the tracker item (the movie's last shot, the menus' tags), the tracker item
  (host images on CPU and GLES).
- [x] 7.7 On the PC (D3D11): screenshots of the title with the mod on and
  off, the title call's reads and the cut in the log, and the mod-off
  stock check; `runs/am-jp-handling/m5/`. Gates: Mac and PC builds, the
  game's pytest and ruff, the toolkit's targeted ctests.
  Done: `runs/am-jp-handling/m5/shots/{on1,off1}` (mod on: "international";
  off: stock, frames 118 and 122 equal to the stock baseline attract1
  pixel for pixel); the log says `the title call: "U.S. tuned" cut` only
  with the mod on; the mod-off straight (`m5-off-straight.csv`) v_max
  133.52, 0-100 3.650 s, inside the earlier stock runs' spread, no JP
  row. Mac and PC builds, `pytest scripts`, ruff.
- [x] 7.8 The M5 review's fixes: the logo's letters with open counters
  (7.2); the branding never fails the mod (D13, "Toolkit"); the read
  filter before the read's status and event (toolkit b16e96a9); the
  enable help in release wording with D9.1's note; the untested paths
  (an Xbox-only car, US Speed Way) and Metal.
  Done: D10, "M5 review: untested paths and the stock checks". New
  shots: `m5/shots/on2` and `on2/logo-crop.png`, `metal-on`,
  `metal-off`. Follow-up the tracker item: R8 falls back to the Xbox routine
  for car 450, `dod_a_00` (closed by task 7.9). Gates: the Mac and PC builds, `pytest
  scripts` (also with both ELFs), ruff, and the toolkit's 12 targeted
  ctests.
- [x] 7.9 The tracker item (a player report; closes the tracker item): the nine
  Xbox-only cars keep the Xbox drivetrain by default, R4 and R8's
  `rpm_control_for_speed` and the free-rev step (D9.1, the user's pick of
  four measured), and the setting Xbox-only cars offers all four.
  Done: D10, "ITEM". `xbox_only_car` and the `xbox_cars` setting in
  `jp_mod.c`, its env row, `docs/env.md`, `config.default.toml`,
  `scripts/test_jp_car_ids.py`, the Mods help, `docs/playing.md`, the
  README and the changelog. Gates: the PC build (the Mac's disk was below
  its floor), `pytest scripts`, ruff, a Viper lap per value and the DC5
  control on the final commit.
