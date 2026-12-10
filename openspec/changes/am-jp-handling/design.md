# Design: the original JP handling as an opt-in mode

The spike's evidence and scripts are in the workspace's
`notes/am-handling/FINDINGS.md` and `runs/am-jp-handling/` (never
published). Xbox addresses are the US release's (title 0x4343000E). PS2
names come from the symbol tables both PS2 executables ship
(`SLPM_651.24`: 21,794 symbols; `SLUS_206.42`: 29,592).

## D1. The Xbox release is U.S. Tuned

- The 69 per-car structs (`<maker>_<x>_NN_status`, 912 bytes, stride
  0x390) sit at VA 0x32C7D8 (file 0x321698); `car_status_tbl` is at
  0x33BDA8 and is indexed by the car id at player +0x706, as on the US disc.
  64 structs are byte-identical to SLUS-20642. Five (nis_a_04, che_a_00/01,
  maz_b_04, toy_b_01) differ in 2 to 5 fields.
- The US global tables are in the XBE's `.data`, byte for byte:
  `tire_side_force_param` 0x32AC98, `*_tire_stage_adjust_tbl` around
  0x32ACB8, `brake_pad_spec_tbl` 0x32AF68, `sus_dumper_rate_tbl` 0x32B018,
  `final_gear_eff_tbl` 0x32B0A0, the steering-lock tables 0x32B290 and
  0x32B3A0, `cpu_grip_stg_adjust_tbl` 0x35E440, `cpu_slip_brake_tbl`
  0x35E488.
- The vehicle code is the US code, compiled by MSVC: the Xbox functions
  call the same callees in the same order as the US MIPS, so the map in D3
  came from aligning call lists from a few anchors (the table references
  above, then `car_move` = sub_000D5380).

## D2. Where JP and U.S. Tuned differ

**Code** (masked opcode diff, 63 dynamics routines; 27 below 0.9
similarity):

- The integrator. JP `car_moment_func` calls `motion_dynamics_func` (360
  bytes of MIPS), then `set_angle_alpha_to_angle_speed`,
  `set_x_alpha_to_speed_x` and `set_car_matrix`. US replaces the last three
  with `euler_method` (1196 bytes, which calls `set_car_matrix`) and grows
  `motion_dynamics_func` to 1320 bytes.
- The tyre model: `friction_circle_control` (736 → 1508 bytes; US adds
  `get_tire_slip`), `get_cornering_force_func` (552 → 1068),
  `get_slip_deg_func`, `get_alpha_vec`, `traction_control`.
- Steering: JP `steering_func` (1300 bytes) calls `sat_control`, the
  self-aligning torque; US (840 bytes) has neither.
- Smaller changes: `add_brake_friction`, `get_rolling_friction`,
  `get_tune_torque`, `get_tune_ps`, `get_tune_car_weight`,
  `engine_eff_control`, `rpm_control_for_speed`.
- The CPU drivers: JP `em_stearing_func` and `em_acc_limit` (from
  `enemy_sw_set`), US `cpu_grip_func` (from `cpu_input`) and the
  `cpu_fake_brake_*` tables.

**Data** (all in the ELF's `.data`; the AFS archives differ only by
repacking and re-recorded voice):

- `tire_grip_spec`: JP 0.96 for all four tyre grades, US 1.00 / 1.13 /
  1.24 / 1.35. `race_tire_stage_adjust_tbl` JP 1.2-1.8, US about 1.0.
  `tire_side_force_param` JP 2.73-5.73 by grade, US flat 3.581.
- JP-only, read only by JP-only code: `{normal,race,rad,s_tire_}drive_friction_tbl`,
  `*_adjust_limit_param`, `drv_grip_tbl`, `drive_friction_tbl`,
  `tire_sat_spec`, `drive_adjust_limit_param`.
- Steering lock: the `*_steer_max_deg_tbl` and `gtforce_*_max_deg_tbl`
  tables are 256 bytes in JP, 132 in US.
- Per car (`*_status`, same 912-byte layout): +0x184 rev limit (52 cars
  raised in US), +0x1AC final drive (25 cars), +0x1B0..+0x1C0 the per-gear
  speed table (set on all 60 JP cars, zero in US), +0x004 flag bytes (US
  adds bits; keep the Xbox ones). Mass, tyre and suspension fields are
  equal on all but one or two cars.

## D3. Hook roots and the routine list

`accel` (sub_000D5310) is the per-frame force step. It calls, in the same
order on both discs: `resistance_control`, `get_driving_force_from_rpm`,
`add_brake_friction`, `get_friction_circle`, `driving_force_control`,
`car_moment_func`, `set_effect`. Each changed subtree hangs from one of
those calls or from `car_move`, so the mod hooks the subtree roots and
ports their whole JP subtree; the Xbox callees below a root are then never
reached in JP mode and need no hook.

| Root | Xbox VA | JP routines the port carries (JP MIPS bytes) |
|---|---|---|
| R1 `resistance_control` | 0x0D1050 | `gradient_resistance` 484, `get_rolling_friction` 440, `get_air_friction` 424, `get_acc_friction` 56 |
| R2 `add_brake_friction` | 0x0CCD30 | itself 172 |
| R3 `get_friction_circle` | 0x0D0F50 | `friction_circle_control` 736 (US `get_tire_slip` 0x0CC590 drops out) |
| R4 `driving_force_control` | 0x0D10D0 | `traction_control` 640 (0x0CC350, also hooked: the replay path R9 calls it too) |
| R5 `car_moment_func` | 0x0D52D0 | `get_car_slip_rad` 256, `get_slip_deg_func` 300, `get_side_force_func` 228, `get_cornering_force_func` 552, `get_alpha_vec` 248, `motion_dynamics_func` 360, `set_angle_alpha_to_angle_speed` 20, `set_x_alpha_to_speed_x` 832, `set_car_matrix` 640, `up_inertia_moment` 72 |
| R6 `steering_func` | 0x0D0BD0 | `sat_control` 336, `get_max_steer_deg` 1184 (0x0CB0A0), `steering_effect_func` 416 (0x0CAFA0) |
| R7 `brake_func` | 0x0D13A0 | itself 1208 |
| R8 engine | 0x0D39B0, 0x0D12A0 | `engine_parts_eff_func` 192 and its `engine_eff_control` 132 (0x0D1080, called from 0x0D39B0 only), `rpm_control_for_speed` 436 |
| R9 replay path | 0x0D3A20 | `driving_force_from_rpm_for_replay` 556; its changed callees are R2, R4's `traction_control` and R8, hooked themselves; `get_side_force_func_for_replay` (0x0CFCB0) did not change (similarity 1.00) |
| R10 `get_weight_move` | 0x0D35F0 | itself 556: the axle loads (+0x16C, +0x170). JP moves weight by 0.1 where U.S. moves it by 0.2 (the one float that changed), and U.S. skips the move while byte +0x6F1 or +0x71A is set. Ported (task 5.6) with `get_koubai_weight` 168, `suspension_control` 200 and `get_suspension_friction` 308 (unchanged, similarity 1.00, but they return floats, which a guest call does not give back), `sus_eff_center_grav_tbl` in the bundle. `get_car_pitch` (unchanged) and `get_car_roll` stay the Xbox's, guest-called after the port (`get_car_pitch` takes the player in esi, which every caller sets). `get_car_roll` (similarity 0.49) writes only the body roll +0x204, which the cameras, the foot work and the effects read: not ported |

About 18 KB of JP MIPS in all, about 4,500 instructions.

The map was derived, then checked (task 1.1): for each root, its callees,
its player-field offsets and its float constants against the US routine
(`runs/am-jp-handling/verify.txt`, private), every Xbox caller, and the
trace run below. R10 was found then: the first map had no root for the
weight transfer.

Task 1.1 also placed the rest. `get_tune_ps` is 0x0C75F0 and
`get_tune_car_weight` 0x0C6C70 (its callee `conv_custom_to_info` 0x0C2B90
and its place in `ctune_model_0013`'s call list). Both, and
`get_tune_torque` and `get_tune_after_torque`, are called only by the tune
and spec screens (`ctune_model_0013`, `list_contents_write`,
`spec_disp_write`, on both discs): display, not handling, so they are out
of R8, and in JP mode those screens show the U.S. figures (a follow-up if
it matters). `set_car_base_data` is 0x0C25E0 and `set_def_weight`
0x0C24E0, called once per car at race start by `player_status_init`. They
compute the same values on both discs (JP's `-x` is U.S.'s `|x|` for the
axle positions every car has), except that U.S. swaps +0x1D0 and +0x1D4
for car 0x1C2, `dod_a_00`, one of the nine cars JP lacks (D9.1) and the
race route's default car. No port: the JP mode keeps the Xbox routines.
`cpu_grip_func` is sub_00046710 (it reads `cpu_grip_stg_adjust_tbl`).

Other routines that changed and are not ported: the tyre sounds and
effects (`tire_squeal_se_func`, `wheel_spin_se_func`, `tire_eff_se_func`,
`car_slip_effect`), the drawing (`tire_trans`, `set_player_prio`, ...),
`set_player_pos` (the grid), `car_move_net1` (system link, refused in JP
mode, D9.4) and `gt_force_control` (task 4.1: nothing to port, below).

**R6, the steering** (task 4.1). JP `steering_func` against the U.S. one
(and the Xbox's, sub_000D0BD0, which is the U.S. code on the Xbox's
controller):

- The lock. `get_max_steer_deg` (Xbox sub_000CB0A0) reads a table by drive
  type (byte 0x128: 0 front drive, 2 four-wheel drive, 1, 3 and 4 the
  rest) and controller (a pad's, or the GT Force's `gtforce_*`): JP's 32
  rows of {slope, base} per 10 km/h (34 degrees at rest, 3 from 300 km/h),
  the U.S. 16. The U.S. lock is about twice JP's at 60-80 km/h, which is
  M2's step and circle (D10). JP takes the car as standing below 1/108 m a
  frame of the velocity's z (2 km/h; the U.S. reads the speed) and then
  sets 0x228, the stick's lock for the drawn wheels at rest.
- The d-pad: a press turns the wheels 1 degree a frame (U.S. 2.29), and
  with nothing pressed they go back 2 a frame (U.S. 2.13). The U.S. also
  snaps them to the centre when a press goes against the slip angle.
- `sat_control`, the self-aligning torque, is JP only. It writes 0x238,
  which no JP routine reads: its result is dropped by `steering_func`, and
  JP's `gt_force_control` drives the GT Force's centring spring from the
  speed and the wheel's own position, and its effects from 0x214/0x218.
  The Xbox's `gt_force_control` (sub_000CF520) drives the pad's rumble
  from 0x214/0x218 only, which both builds write the same way. So the
  force feedback needs no port; the SAT goes to `jp_tel` (`sat=`). The
  Xbox struct has no 0x238 (the map places none), so the mod keeps it in
  its own per-player slot (D6).
- The drawn front wheels (0x4BC, `get_tire_mat`): JP sets them to the last
  frame's angle while the car moves (and draws the angle itself then) and
  turns them by the stick at rest; the U.S. eases them toward the angle by
  a fifteenth a frame and draws them always. The port writes JP's 0x4BC;
  the Xbox draws it, so the wheels turn a frame late.
- `steering_effect_func`, the surfaces' shake (+0x0C of the ground rows
  times a tenth of `ran_suu(1)`'s last digit), is the same code on both.
  JP's rows equal the Xbox's on every JP course (checked row by row); the
  U.S.-only courses take the Xbox's rows (D7). The port draws `ran_suu`
  (0xE5970) with a guest call where the Xbox's would, one a frame per
  player car, so the random sequence stays the stock one.
- The controller. The PS2 code reads the stick's magnitude past 40 over
  87 and its angle's half, and shapes the GT Force's position by a sine
  with a dead band; the Xbox's reads the stick's x (magnitude times the
  angle's |cosine|) past 32 over 95, and a wheel (device 4, sub_000ACCE0)
  linearly over 127. The port reads the d-pad and the wheel as the Xbox
  does and gives JP's code what it asks (`struct jp_steer_in`): JP's lock,
  step and return on the Xbox's input mapping. A wheel takes the
  `gtforce_*` tables, as the Xbox's routine does for its wheel.
- The stick in JP mode takes the PS2's curve (the user, 2026-12-04, task
  4.4; `jp_steer_decode`, `JP_STICK_PS2`). The Xbox's pad layer
  (sub_000F98D0) puts sThumbLX over 32767.5, drops its first 0.24 and
  spreads the rest over 0.76, x 127.5, truncated: a half throw (16384) is
  x 43, which `steering_func` takes past 32 over 95, 0.116 of the lock;
  the PS2 pad at the same throw reads 63 past 40 over 87, 0.264. So the
  mod scales the raw axis onto the PS2 stick's range, the tilt |raw| x
  127 / 32767 (PCSX2's mapping: a half throw is the byte 191), and reads
  it as JP does, past 40 over 87, right of centre steering negative. The
  raw axis is the game's per-frame copy of the slot's port (0x779A00 +
  0xDC a port, sThumbLX at +0x0A; the slot's port at 0x4191D8). It counts
  when the Xbox's read of it is the pad's x within 1, or the pad's x is 0
  with the read under the Xbox's dead zone (sub_000ACD97 clears the pad
  below a magnitude of 32, a band where the PS2 already steers: raw 12000
  is x 21 but a tilt of 46). Otherwise (no port, or an input the game fed
  the pad itself) the tilt is taken back from the pad's x at the middle of
  its step, within a tilt of 1. U.S. mode and the mod off keep the
  Xbox's curve (they never reach this read).
  `scripts/test_jp_steer_input.py` checks it: the half and full throws,
  every raw value against the Xbox read and JP's PS2 read, the band in
  the Xbox's dead zone, the fallback, and the d-pad and wheel unchanged.
- The stick's whole tilt (release prep's review minor (a), task 4.5). Task
  4.4 read the x alone. JP's `steering_func` reads the PS2 pad's
  magnitude (+0x4C of the pad at player +0x6C4) and its angle in whole
  degrees (+0x4E), which `update_pad_stick_dir` (0x134EF0, called by
  `tarPADRead` with the stick's dead zone, 1 at boot from
  `ps2PadShotConf_Basic`) makes from the stick's x and y (each byte less
  0x80, held to -127): the magnitude is trunc(sqrt(x^2 + y^2)) in double
  (soft-float), held to 127; the angle is atan2(-y, x) to float, plus
  2 pi below 0, over 2 pi, times 360, truncated, in the EE's
  round-toward-zero float ops. `steering_func` steers right (negative)
  when the angle is below 91 or from 270. So on the PS2 a diagonal steers
  by its whole tilt, and the stick straight up (90) steers right. Straight
  down is 3 pi / 2, which comes out one float step under 0.75 of the turn,
  269, so it steers left (PCSX2's stick at rest is x -1, where down is
  269 by any rounding; PCSX2 read 90 for up and 269 for down and steered
  right and left, D10 "Stick settings"). The mod now reads the same from the Xbox
  stick's raw x and y (sThumbLY at +0x0C of the port's copy, up positive,
  scaled onto the PS2's range as the x is), when the raw axes are what
  the pad came from: the Xbox's read of each within 1 of the pad's x and
  y (+0x32, which `sub_001231D0` takes by -127.5, so down is positive),
  or a cleared pad (x, y and magnitude 0) under a raw stick whose reads'
  length is inside the Xbox's dead zone of 32 (on the x axis alone, task
  4.4's band). The y check is the stick settings review's: without it a
  raw x near 0 under a pad the game zeroed or fed itself let a stick held
  up or down steer at full lock. The fallback from the pad's x stays
  x-only. On the
  x axis the read is task 4.4's bit for bit (against bc65e1e's C on
  600,000 cases, and in the tests). Checked against the JP disc with a
  diagonal in D10, "Stick settings".
- The stick's settings (the user, 2026-12-04, task 4.5): the player picks
  the stick's response in a JP race on the mod's page, live (D8):
  `ps2` (the default, the read above), `xbox` (the Xbox's own read, U.S.
  mode's: the x past 32 over 95) and `custom`: the PS2's read with the
  player's dead zone, exponent and full lock tilt (`struct jp_stick`,
  `jp_stick_set`). The dead zone and the full lock are percent of the
  tilt, each rounded up to the PS2 stick's next step (31% is 39.37, so
  40, the PS2's; 100% is 127), the full lock at least a step past the
  dead zone; past the dead zone the share is (tilt - dead) / (lock -
  dead), to the power of the exponent, and 1 from the full lock on. At
  the defaults (31, 1.0, 100) the arithmetic is the PS2 preset's, so
  `custom` is `ps2` bit for bit. The d-pad, a wheel, U.S. mode and the mod
  off never read the settings.
- The computer's cars: JP returns at once (their drivers set the angle);
  the Xbox eases their drawn wheels. The mod leaves them to the Xbox's
  routine, which writes nothing else.
- The Xbox's routine stores the lock at +0x1F0 (the U.S. one did, for its
  `gt_force_control`; nothing on the Xbox reads it); the port stores JP's
  there.

The trace run of task 1.1 (RECOMP_TRACE=jp_tel, the race route
`runs/am-release/race.txt`, eight cars, the mod on): in every 600-frame
window each root ran exactly once per car and frame (4,800 of 4,800
car-frames), `traction_control` twice (the front, then the rear),
`engine_parts_eff_func` and `rpm_control_for_speed` at most once (their
callers skip them on some frames), and `set_car_base_data` and
`set_def_weight` once per car at each race start. A port that replaces a
root therefore steps each car once per frame.

Below a root the JP code calls routines that did not change (`flSin`,
`flAbs`, `flvecNormalize`, `wall_hit_adjust2`, `wall_hit_vibration`,
`get_player_speed`, `set_effect`, `ps2LgCheck`). The port calls their Xbox
versions with `guest_call` (the fl* library is 0x105930..0x1067D0, e.g.
`flSin` 0x1067B0, `flCos` 0x106490, `flAbs` 0x106260), or does the maths
in C where the guest routine is a pure function (D6).

## D4. Calling conventions and the toolkit change

MSVC compiled these routines with custom conventions: `car_moment_func`,
`accel`, `driving_force_control` and `resistance_control` take the player
in `eax` (`esi = eax` at entry); `brake_func` in `eax` too (`edi = eax`);
`add_brake_friction` in `ecx`, `set_car_base_data` in `edi`;
`get_friction_circle` takes a stack argument. A v11 hook sees `ecx`, `edx`
and `esp` at entry but not `eax` (`recomp_hook_run.c` zeroes the struct
and fills `eax` only after the body).

The toolkit change (mod API v12): `struct xbox_mod_call` gains `in_eax`,
`in_ebx`, `in_esi`, `in_edi` and `in_ebp`, filled at entry and read-only.
New fields go at the end and the version check guards them, so v11 mods
are unchanged. A ctest hooks a lifted function that takes `eax` and checks
the value. That change is spec'd and reviewed in the toolkit worktree as
its own branch and merges first.

Task 1.2 recorded each root's convention, return and `ret n` (from the
XBE's code: the registers read before a write at entry, every `ret`, and
what each caller does after the call), in `game.toml` `[mods]` too:

| Root | Xbox VA | The player in | Other arguments | Return | `ret n` |
|---|---|---|---|---|---|
| `set_car_base_data` | 0x0C25E0 | `edi` | | void | 0 |
| `set_def_weight` | 0x0C24E0 | `eax` | | void | 0 |
| R1 `resistance_control` | 0x0D1050 | `eax` | | void (ends in a tail `jmp` to a void callee) | 0 |
| R2 `add_brake_friction` | 0x0CCD30 | `ecx` | | void | 0 |
| R3 `get_friction_circle` | 0x0D0F50 | stack arg 0 (cdecl) | | void | 0 |
| R4 `traction_control` | 0x0CC350 | `esi` | the axle (0 front, 2 rear), stack arg 0 | void | 0 |
| R4 `driving_force_control` | 0x0D10D0 | `eax` | | void | 0 |
| R5 `car_moment_func` | 0x0D52D0 | `eax` | | void | 0 |
| R6 `steering_func` | 0x0D0BD0 | `eax` | | void | 0 |
| R7 `brake_func` | 0x0D13A0 | `eax` | | void | 0 |
| R8 `engine_parts_eff_func` | 0x0D39B0 | `eax` | | void | 0 |
| R8 `rpm_control_for_speed` | 0x0D12A0 | stack arg 0 (cdecl) | | void (ends in a tail `jmp`) | 0 |
| R9 `driving_force_from_rpm_for_replay` | 0x0D3A20 | stack arg 0 (cdecl) | | void | 0 |
| R10 `get_weight_move` | 0x0D35F0 | stack arg 0 (cdecl) | a float, stack arg 1 | void | 0 |

None returns a float: every `ret` follows an `fstp`, a `pop` or a call
whose result no caller reads, and no caller reads `st0` after the call.
`analyze` cannot settle that (it loses the x87 depth in their callees), so
all are in `no_st0`. The callees below a root keep their own conventions:
`friction_circle_control` (0x0CB6F0) takes the player in `esi` and the
axle on the stack, `engine_eff_control` (0x0D1080) the player in `esi`.

## D5. Porting the MIPS

- One C file per root under `src/jp_handling/` (`jp_resist.c`,
  `jp_friction.c`, `jp_moment.c`, `jp_steer.c`, `jp_brake.c`,
  `jp_engine.c`, `jp_replay.c`), written from the JP disassembly with the
  symbols and a Ghidra decompile of the JP ELF as a reference (Ghidra
  12.2, MIPS R5900; the decompile is a reading aid, the MIPS is the
  source). No PS2 code is shipped: the port is new C that computes the same
  thing.
- Floats stay `float` with explicit single-precision steps. The EE's FPU
  is not IEEE (round toward zero, no denormals, no inf or NaN; `max` on
  overflow). The port does not emulate the rounding bit-exactly, which the
  A/B tolerances in D10 absorb. It flushes no denormals and clamps nothing
  so far: R3's products of loads, grips and scales stay far from both ends
  of the range. A port whose JP code can overflow or underflow (the
  integrator of R5 is the candidate) flushes and clamps there. If the A/B
  shows drift from rounding, a `jp_fpu.h` with round-to-zero multiplies
  and adds is the fallback.
- Guest memory goes through the mod API's `mem` base with the offset map
  (D6). The port never holds a host pointer into guest memory across a
  `guest_call`.
- Each root's pre hook: if the mod is active and the race is a JP-mode
  race (D9), run the port and set `skip`; else return and the Xbox code
  runs. A root whose U.S. routine writes only what the JP one writes, and
  whose JP result does not read those fields back, may instead run as a
  post hook that overwrites them. R3 does this: the U.S.
  `get_friction_circle` runs (its `get_tire_slip` feeds the wheel-spin
  smoke and sound, 0x220 and 0x224), the U.S. `friction_circle_control`
  stores only 0x1AC and 0x1B0, and the post writes the JP grips over
  them; JP's values do not depend on what was there before.

## D6. The player struct: JP offsets to Xbox offsets

The Xbox player struct is the US one (the car id at +0x706, the same
field stores as the US MIPS). JP's differs. Aligning the instructions of
the routines that did not change (similarity 0.95 and over) and pairing
their load and store offsets gives the map:

| JP offsets | Xbox offset | Notes |
|---|---|---|
| 0x100..0x4B8 | same | the dynamics state; a few single slots move (0x141, 0x167, 0x16A, 0x220, 0x224, 0x2B8..0x378) |
| 0x4F8..0x71C | +0x4 or +0x10 by sub-range | the car id 0x6F6 → 0x706 |
| 0x7F0..0xAA8 | +0xB0 | |

`scripts/am_jp_offsets.py` makes the full map from the two ELFs (the JP
one the developer supplies, the US one from their US disc or the spike's
run directory) and writes `src/jp_handling/jp_player_map.h`: offsets only,
no game data. Every offset a ported routine touches must be in the map;
`scripts/test_jp_offsets.py` checks that against the ports' sources. A
field JP reads that US no longer has (the JP-only state the removed
routines kept) gets a slot in the mod's own per-player block (its
`guest_alloc` page, 8 players), not in the guest struct.

A field can keep its offset and change its unit. The yaw rate at +0x23C
is per frame on the JP disc (`set_angle_alpha_to_angle_speed` adds the
yaw acceleration +0x240 each frame) and per second in the U.S. code and
on the Xbox (`euler_method` writes it). Measured in the D10 runs (task
1.5): the field is 0.99x the course rate less the slip rate on the JP
disc and 60x on the U.S. one, on every step and circle run. The R5 port
(task 3.1) writes the U.S. unit back at its boundary, since unported
Xbox code reads the field (`car_slip_effect`, `tire_squeal_se_func`,
`tire_eff_se_func`, `wall_reflection`, `player_hit_check2`,
`cpu_expect`, `net_expect2`), and keeps the JP unit inside. Every other
field a port shares gets the same check before 3.1 relies on it.

## D7. The JP data: bundled, the player's ELF a cross-check

**Bundled** (task 5.5; the user, 2026-12-03, after M2). The JP data the
ports read ships with the game, so a player needs only the Xbox game. It
is a deliberate exception to the never-publish-game-data rule, for this
mod's tuning data only: `struct jp_tables` (`src/jp_handling/jp_tables.h`),
whole (8,552 bytes, 425 of its 512 car words used), and nothing else of
the JP disc (no code, models, textures or audio). It holds:

- the global tables of D2, whole (not a diff against the Xbox's; the user,
  2026-12-03): `tire_grip_spec`, `tire_stage_adjust_tbl`, the surfaces'
  rows of `stgae_material_data` (grip, rolling resistance, shake),
  `friction_circle_control`'s axle scales, `tire_side_force_param`,
  `get_alpha_vec`'s gear table, `drive_friction_tbl`,
  `drive_adjust_limit_param`, `brake_pad_spec_tbl`, `engine_spec_tbl`,
  `cpu_spec_tbl`, the six steering-lock tables, `tire_sat_spec` and
  `sus_eff_center_grav_tbl` (R10);
- the per-car words of the 60 `*_status` structs the mod writes into the
  guest's structs for a JP race: the 425 words `jp_car_fields.h` lists
  (task 2.3: the rev limit, the final drive, the gear speeds and a few
  engine and suspension words), each word's whole JP value. The list is
  the set of words the mod writes; the rest of each struct the JP and
  U.S. discs share, and the Xbox's stays.

`scripts/am_jp_bundle.py SLPM_651.24` makes `src/jp_handling/jp_bundle.c`,
one `const struct jp_tables jp_bundled`, from the ELF (size and sha256
`2b28c6119ef39f0f7affa7288a22d4b44a6b7729195fd719af37de6a2cfef011`
checked, SLPM-65124, 4,733,188 bytes): it reads the tables by symbol as
`jp_tables.c` does, and writes each float as a C hex-float literal (exact,
the same text on any host), with a header comment naming the file and its
sha256. The same ELF gives the same bytes; `--check` makes the source
again and compares it with the committed one. `scripts/test_jp_bundle.py`
checks, on a synthetic ELF of random tables, that the script's tables are
the ones `jp_tables_parse` reads from the same file (the bundle compiled
against the loader, bit for bit) and that a changed word is found; with
the developer's own ELF (`AM_JP_ELF`), that the committed bundle is the
script's output and equals the loader's tables, every word. The unit
vectors (`test_jp_friction.py`, `test_jp_dynamics.py`) run the ports on
the bundle; the JP MIPS they compare with still comes from that ELF.

**The player's ELF, optional** (a cross-check, never required). The mod
runs on the bundle whether or not a file is there. With the mod on, once
the game's paths are up (D8), it looks for the file at
`mods."jp_handling.elf"` (env `RECOMP_AM_JP_ELF`; default
`jp/SLPM_651.24` under the game's data directory, then under the game
files), reads it with `jp_tables_load` (the size and sha256 checked) and
compares it with the bundle word by word (`jp_tables_diff`). It logs one
`[MOD jp_handling]` line: the file matches, differs (how many words and
the first), or, at a path the player set, is missing, another file or
unreadable. A missing file at the default path is silent. The Mods page's
"JP tables" line says the same. Before task 5.5 the mod read its tables
from the file and stayed dormant without it.

**The courses' surfaces** (R3). A wheel's floor type comes from the
course geometry (`get_tire_ground_type`: `GetFloorType`, masked to 0..63)
and indexes the stage's rows of `stgae_material_data` with no bound, on
both builds. The U.S. retune moved the stage grip into those rows (1.3 to
1.45 on the road surfaces where JP has 1.0) and flattened
`tire_stage_adjust_tbl` to about 1.0, so JP's adjust over the Xbox's rows
counts that grip twice (about 30% too much on E.Tokyo with sport tyres).
On JP's courses the port therefore takes JP's rows. Where the Xbox stage
has more floor types than JP's count, a type past it reads the rows that
follow in JP's `.data`, as the JP code would (`jp_stage_surfaces`; the
unit vectors run those indices against the MIPS):

| Stage | Course (Xbox) | JP | Xbox | JP mode reads |
|---|---|---|---|---|
| 0 | US Speed Way | the test course: 4 rows, 1.0/1.0/0.95/0.9 | 4: 1.0/1.0/0.95/0.5 | the Xbox's 4, U.S. adjust |
| 2 | US Dirt Track | not raced (`stage_conv_tbl` 255); stage 0's rows | 6: 0.5-0.6 | the Xbox's 6, U.S. adjust |
| 5, 6 | E.Tokyo (Fine), <R> | not raced; stage 0's rows | 6: 1.24-1.3, 1.0 | the Xbox's 6, U.S. adjust |
| 11, 12 | Osaka Hi.Way, <R> | 4 rows, all 1.0 | 5 (the U.S. disc has 4): 1.34, 1.0 | JP's 4, then 1.0; JP adjust |

Osaka is a JP course whose rows are all 1.0, so the extra type reads 1.0
like the rest.

**The four U.S.-only courses** (stages 0, 2, 5, 6; the user, 2026-12-03,
option 2 of three). They are the U.S. release's own courses: JP has no
surfaces for them, only the test course's rows its `stage_conv_tbl`
points at, which would drive the Dirt Track like tarmac (1.0 against the
Xbox's 0.5-0.6). There the JP routine runs on the Xbox's own surface rows
and the U.S. `tire_stage_adjust_tbl` (both read from guest memory at the
first JP race, `jp_stage_surfaces_us`), under JP's `tire_grip_spec`, so
each course keeps its U.S. character, as the nine Xbox-only cars keep
their own data (D9.1). The surface column is the U.S. routine's: +0x20
when the 0x7EC factor's flags (JP 0x6E1, 0x70A) are set, +0x18 otherwise
(on E.Tokyo they differ, 1.34 against 1.3). The rest is JP's: the 0x7EC
factor, the two 1.3 steps, byte 0x128's scale pair, the rear's fade-in.
JP's grip spec is flat (0.96) and the U.S. adjust is 1.0 on these stages
for every grade, so the four tyre grades grip the same there (accepted).
The alternatives were JP's placeholder rows and adjust (option 1, what
the JP code computes) and the Xbox's rows under JP's adjust (counting the
U.S. stage grip twice). `scripts/test_jp_friction_us.py` checks the port
on synthetic tables against a float32 reference; there is no JP code to
compare with on these courses. The `jp_tel` grip line says `rows=xbox`
or `rows=jp`.
On the PC (task 2.4) the Dirt Track read `rows=xbox` and grips at rest
of load x 0.96 x 0.5 x 1.0 x 1.3 (455.66/274.42); Osaka read `rows=jp`,
and its grips match PCSX2's on the JP disc bit for bit once the tyre
grade is the same. The race gives the Xbox's stock DC5 grade 1 (radial,
from the U.S. part grades the race load writes into `car_info`, D10)
and the JP disc's grade 0, so at Osaka the JP mode grips 1.1x the JP
disc (JP's adjust for grade 1). The JP mode now gives the car the JP
disc's stock parts (the user, 2026-12-03; task 3.4, "Stock parts" below),
so the stock DC5 races grade 0 as on the JP disc.

**Stock parts** (task 3.4; the user's answer of 2026-12-03: (a), the JP
disc's stock part settings). The car select's stock reset is
`sel_parts_set` (U.S. 0x22AFD0, JP 0x2BE320, Xbox 0xB8640), called from
`select_exit`. On every path that resets the player's slot (by
`select_w` +0xA, 0-2; the slot is three times the player's index) the
U.S. and Xbox builds call `parts_data_sub(slot, 1)` (U.S. 0x22B5E0, Xbox
0xB3D60: the kind in eax, the slot cdecl argument 0, a plain `ret`).
It writes the slot from `parts_data_tbl`'s row for the kind (12 bytes a
row; Xbox 0x386670, the U.S. ELF's bytes): the tyre grade to +0x0E, the
brake kit grade to +0x10, `get_brake_ratio(grade, setting)` (0 for grade
0, else (grade-1) x 11 + 1 + setting) to the front and rear pad settings
+0x11/+0x12, the damper grade and its two settings (+0x13..+0x15), the
gears (+0x1C) and zeros. Row 0 is all zeros, row 1 is 01 02 and zeros, so
the U.S. car races radial tyres, brake kit 2 and pads 0x0C. The JP
disc's `sel_parts_set` calls `clear_parts_work_sub` (0x2BE920) there
instead, which writes exactly what row 0 would. So the four bytes in which the race's
JP and U.S. slots differ (D10) are this one call's kind; +0x10, the byte
not placed before, is the brake kit grade, and +0x0F is cleared on both.
The mod hooks `parts_data_sub` (a slot that is not a root): with the JP
ELF read and kind 1, its post sets +0x0E, +0x10, +0x11 and +0x12 to 0, as
the JP reset leaves them. It changes nothing else, and only this write,
so no part the player chose is lost by it: the garage's paths through
`sel_parts_set` (+0xA past 2) never call it, and the arcade auto tuning
writes the slot before the reset, which overwrites it on every disc (on
the PC, `dc5-tuned`: 03 00 03 1d 1d at f10302, then the JP zeros at the
car select; the U.S. disc and the Xbox write 01 00 02 0c 0c there, the
JP disc 0). The switch off puts the U.S. bytes back in each slot that
still holds the same car and the JP zeros; on again, a slot keeps the
U.S. parts to the next car select. The computer's cars are not set by
this call (`gr_race_enemy_setting`) and keep the Xbox's (D9.2).

Per-car fields go into the guest structs when a JP race starts (the
`set_car_base_data` call, R8) and back to the Xbox values when it ends,
from a copy taken at mod init. Between races the guest `.data` is stock.
Xbox car ids map to JP structs by name: the Xbox `car_status_tbl`
entries point at structs whose US names are known from the US symbol
table and the byte match of D1.

`scripts/am_jp_import.py <image-or-elf> [--dest DIR]` reads ISO 9660 with
the standard library (2048-byte sectors), finds `SLPM_651.24`, checks its
size and hash and copies it to `DIR/jp/` (default `game_files/`, where a
developer build looks); with another `--dest` it prints the
`mods."jp_handling.elf"` line to set. Since task 5.5 it is for the
cross-check only (and for a developer, the file `am_jp_bundle.py` reads);
a player needs neither. Open for task 2.1: an installed
game's game files sit inside the bundle (the macOS app's Resources), so
the default path should move to the data directory (`hdd/`, `config/`,
`logs/`'s parent), which survives updates; the script's default follows.

## D8. Settings

- `mods."jp_handling.enable"`: `off` (default) or `on`, env
  `RECOMP_AM_JP_HANDLING`, the mod's switch (`XBOX_SET_ENABLE`). Live, but
  it takes full effect at the next race start (a race never mixes models
  by choice). Turned on mid-race, it waits for the next race. Turned off
  mid-race, its hooks stop at once (the toolkit runs no hook of a disabled
  mod) and the Xbox car words go back, but what `set_car_base_data`
  copied from the JP words into the player structs at the race's start
  stays until the next race: the rest of that race has the JP gearing on
  the U.S. grip. The setting's help says it takes full effect at the next
  race. Latching the mode to the race's end would need hooks that run
  while the mod is off.
- The ELF (D7's optional cross-check) is read once the game's paths are
  set up: the mods init before `xbox_path_init`, so with the mod on from
  the start the read waits for the first frame (or race start) at which
  the data folder is known.
- `mods."jp_handling.elf"`: the path, through `cfg_string`; optional.
- The stick in a JP race (task 4.5; D3, "The stick's settings"), live
  (`ENHANCE_LIVE`, read at init and taken through `on_setting`, one
  `[MOD jp_handling] stick:` line when the decode's values change):
  `mods."jp_handling.stick"`, `ps2` (default), `xbox` or `custom`, env
  `RECOMP_AM_JP_STICK`; with `custom`, `stick_dead_zone` (0..50%, step 1,
  default 31), `stick_curve` (0.5..3.0, step 0.1, default 1.0) and
  `stick_full_lock` (50..100%, step 1, default 100), env
  `RECOMP_AM_JP_STICK_DEAD_ZONE`, `_CURVE` and `_FULL_LOCK`. The labels
  and units mirror the pedals mod's dead zone and curve.
- The Mods page row: "Handling: U.S. Tuned / JP original", with a status
  line ("JP tables": bundled, and the ELF's check: matches, differs,
  missing, wrong file).
- Both env rows in `src/env/recomp_env_game.h` and `docs/env.md`;
  `packaging/config.default.toml` gets the off default.

## D9. Policies (the open questions, with the recommended answers)

1. **The nine cars with no JP data** (acu_b_00, che_a_00/01, dod_a_00,
   for_a_00/01, hyu_a_00, hyu_b_00, she_a_00; car ids 340, 390, 391, 450,
   420, 421, 360, 370, 480): JP grip, steering, dynamics, brakes and
   weight transfer, and the JP global tables, on the car's own Xbox data;
   but by default the Xbox drivetrain (the user, 2026-12-08):
   the Xbox's `driving_force_control` (R4: its traction control and
   engine brake), `rpm_control_for_speed` and `rev_control` (R8) and
   free-rev step (0x154 stays 100). `xbox_only_car` in `jp_mod.c` picks
   them by car id (330 or more, the JP disc's table size, unless the
   +0x117 override puts every car on entry 30). `engine_eff_control`,
   `turbo_control2` and `muff_control` stay JP's. The docs and the Mods
   page say so.
   The setting **Xbox-only cars** (`xbox_cars`, `RECOMP_AM_JP_XBOX_CARS`,
   read at each race start) offers the four drivetrains measured (the
   user, 2026-12-08). Each says which of R4, R8 and the step stay the
   Xbox's:

   | Value | R4 | R8 (revs and rev limiter) | Step |
   |---|---|---|---|
   | `xbox` (default) | Xbox | Xbox | Xbox (100) |
   | `xbox_traction` | Xbox | Xbox | JP (2) |
   | `jp_engine` | JP | JP, on the Xbox table's words | JP |
   | `xbox_engine` | JP | Xbox | Xbox |

   `jp_engine` needs `car_status_of` to read the Xbox table's 510 entries,
   not JP's 330; no JP car's id lies past 330, so that changes nothing
   for them. Main's mix (JP R4, Xbox R8, JP step) is not offered: it was
   the bug.
   Why: their power and gearing were tuned for the U.S. drivetrain. JP's
   traction control caps an axle's drive force at grip x
   `drive_friction_tbl` (0.6 on the JP stock tyres) plus a tenth of the
   rest; the JP release's cars stop at 280 PS, but these make 355 to 507
   PS and hit the cap from about 150 km/h. And JP's rpm on their gearing
   shifts them early into a gear they cannot pull. Before the tracker item they ran
   JP's R4 and, by accident, the Xbox's `rpm_control_for_speed` (the bound
   of JP's 330 ids) under JP's free-rev step: a mix that revved a
   fifth low and never reached 6th. A player reported the Viper topping out
   near 240 km/h against 300 with the mod off. D10, "ITEM", has the
   four drivetrains measured.
2. **CPU drivers**: the CPU cars run the same physics as the player, so in
   JP mode they run the JP model too, with the Xbox AI (`cpu_grip_func`)
   unchanged at first. If the A/B shows them spinning or too slow, port JP
   `em_stearing_func` and `em_acc_limit` (milestone 4).
3. **Ghosts, records and replays**: the proposal took a ghost to replay
   inputs through the physics, so that a U.S. Tuned ghost would desync
   under JP physics. Milestone 4 found otherwise, on both discs: a ghost
   and a replay are keyframes of the car's place, turn and a few flags
   (`make_ghost_data2_func` stores the gear, the steer angle and the
   lamp, smoke and slip flags; `play_ghost_data_func` and
   `play_replay_data_func` play them back through `cQuaSpline` and
   `cVerSpline`). Playback recomputes only what is drawn and heard: the
   engine's rpm (`rpm_control_for_speed`, R9's
   `driving_force_from_rpm_for_replay`), the body's pitch and roll
   (`get_weight_move` from `set_player_replay_status`), the slip angle
   and the friction circle. So nothing desyncs: a ghost or a replay runs
   the same line in either mode, and only its rpm, sound and body
   movement follow the mode the playback runs in.
   - Replays (task 5.1): the replay after a race plays in that race's mode,
     since the mode is fixed until the next race start. A saved replay
     carries no mode and has no spare field to hold one, so it plays in
     the mode the switch is in: the same line, the other mode's rpm and
     body movement. That is the whole difference, so the mod does not try
     to tag replays.
   - Records (task 5.2): kept apart, since a JP time and a U.S. Tuned time
     are not the same contest. The records are `RankingWork` (0x9181C0,
     0xAA0 bytes: 17 courses of five 0x20-byte rows), which the save's
     `GameData` carries. While the mod is on, `RankingWork` holds the JP
     set, so the game reads and writes JP times as ever, and the U.S. set
     waits in the mod. Three hooks, none of them roots:
     `ranking_default` (0xDA390, the defaults from the tables 0x389AA0
     points at) and `game_load_set` (0xE8980, out of the save) put the JP
     set in after the game fills the table; `game_save_set` (0xE8880,
     into the save) puts the U.S. set in for the copy and the JP set back
     after it, and writes the JP set to `jp_records` beside the hard
     disk's root (`<hdd>/jp/jp_records`: an 8-byte tag, then the table;
     the defaults when it is missing or not one; `jp_records_file.c`
     writes `jp_records.tmp` and replaces the file with it in one step,
     and reads the `.tmp` when the file is missing, so a crash never
     loses the set). The switch off puts the
     U.S. set back and writes the JP file. So the stock save only ever
     holds U.S. times, and JP times are kept when, and only when, the game
     saves, as the stock times are. The mod off from the start never runs
     the hooks. (The three names are this change's; the Xbox has no
     symbols.)
   - Ghosts: the time attack ghost lives in memory for the session (the
     save's `GameData` does not carry one; a saved replay does). Since it
     is keyframes, a ghost from the other mode still runs its own line, a
     fair target only in its own mode; the mod leaves it, and the records
     stay split.
4. **System link**: in JP mode, a system link race runs U.S. Tuned, since
   the two consoles would simulate different physics, and allowing JP when
   both sides are in JP mode needs a handshake the game does not have.
   Task 5.3 found where the game tells a link race: the race state's byte
   +0x3A (0x918DA0's struct) is 3, and `player_move` (0xC3250) sends the
   remote cars through `car_move_net1` on it, as the U.S. disc's does. At
   such a race's start the mod keeps the stock handling for that race (it
   puts the Xbox car words and the U.S. stock parts back, and its hooks
   pass every call to the stock routines until the next race start) and
   says so once, in the log and a toast. Greying the menu entry, as first
   planned, would need the Xbox menu's code mapped for one note, so the
   refusal is at the race start instead: the player's link race runs, in
   the stock mode.
5. **JP tyre grades**: yes. The JP mode restores the JP tyre-grade
   behaviour (`tire_grip_spec`, the stage tables, the drive-friction
   tables). It is part of the JP handling, and U.S. Tuned's grip spread is
   most of what players call its feel.
6. **How the player supplies the disc**: the config path plus the import
   script (D7). Superseded by the bundle (task 5.5, the user 2026-12-03):
   the player supplies nothing; the path and the script remain for the
   optional cross-check. A generic CLI verb for extra player-supplied
   files (`[[aux]]` in game.toml, one hash each) stays a CLI follow-up for
   a game that needs one.

## D10. Validation

- **Reference**: SLPM-65124 in PCSX2 2.8.2 on the PC
  (the PC's PCSX2 install, BIOS SCPH-39001), PCSX2's PINE interface on to
  read the player struct each frame (speed, rpm, gear, yaw rate, slip
  angle, position) into a CSV.
- **Recomp side**: a `jp_tel` trace row writing the same fields from the
  Xbox struct through the offset map, in both modes.
- **The fields** (task 1.5), at the same offsets in the JP, U.S. and Xbox
  structs but the car id: gear +0x120 (byte), speed +0x17C (km/h, 216 x
  the distance per frame, `get_player_speed`), rpm +0x150, yaw rate
  +0x23C, slip angle +0x254 (`get_car_slip_rad`), position +0x60..+0x68,
  velocity in the car's frame +0x280..+0x288, the axle grips +0x1AC and
  +0x1B0. The reference car is `player_work[0]` (JP 0x40C750, U.S.
  0x53F170, Xbox 0x911C60); a PCSX2 row is taken when `flFrame` (JP
  0x40B694, U.S. 0x3B53D8) moves. `scripts/am_pine_tel.py` writes the CSV
  from PINE, and from a recomp log (`--from-log`) in the same columns.
- **The runs** (task 1.5): Time Attack at Suzuka (on all three discs),
  from its grid, with each of the three setups below, style normal, the
  first colour, AT. The grid stands
  about 220 m before the first corner, at the same coordinates on every
  side (1140.02, 51.79, 324.94), so each test fits that run of straight:
  1. `straight`: full throttle from rest on a heading hold, the brakes
     130 m from rest, held to rest: 0-100 km/h, the time to 100 m and the
     speed there, the speed at the brakes, and 100-0 km/h (time and
     distance from the frame the speed falls through 100);
  2. `step` (run 5): 80 km/h held for 30 frames on the line, then full
     right lock for 90 frames with the speed hold on: the yaw-rate curve
     (peak, final, overshoot, the time to peak and to settle within 5%),
     the slip angle and the radius it settles to, the speed it ends at;
  3. `circle`: the same at 60 km/h for 120 frames;
  4. `long` (run 1): from the grid along the course line at 50 km/h to
     the start of the course's longest straight (616 m on; 673 m with no
     radius under 800 m), a stop there, then full throttle from rest:
     0-400 m (time, speed there) and the speed at the brakes 540 m from
     rest (the straight's end less the stop from 205 km/h), then 100-0;
  5. `corner` (run 4): from the grid at full throttle to a set speed,
     held on the line to the S 175-345 m past the grid (a right of about
     52 m radius into a left of about 37 m), then through it on the
     throttle alone (no brake: a car too fast for the line slides off it
     or scrubs its speed). A try gives the speed into the S, the least
     in it (the speed it carries) and its greatest offset from the line.
     A sweep of set speeds (100-160 km/h) gives run 4's measures: the
     highest carried speed of the tries that hold the line (offset under
     3 m, slip under 1 rad), and the highest speed in that holds.
- **The setups** (the user's choice, 2026-12-02): three, and every run
  above on each of them on all three sides (the JP disc and the U.S. disc
  in PCSX2, the recomp with the mod off):
  1. `dc5`: the Honda Integra Type R DC5 (car 73 on every disc), stock,
     no tuning.
  2. `dc5-tuned`: the same DC5 with one tuning preset. Run so far with
     the arcade tuning screen's "auto tuning" ("Recommended tuning is
     automatically performed"), between the transmission and the rule
     screens, on every side: one fixed preset, no choices, no save. It
     barely changes the car (below). The user's wording was a garage
     tuning preset on each disc's save: garage life starts with a new
     garage on each card (none exists on the PC's cards), and its easy
     tune (`easy_tune_*`, on both discs) asks for a course, a speed and
     a tyre. The user's choice (2026-12-02): D10 keeps the arcade auto
     tuning, the same menu choice on every disc. Read from the car (task
     1.5, below), it does not reach the race: the car that races is the
     stock DC5 on every side, so `dc5-tuned` repeats `dc5` through
     another menu route.
  3. `supra`: the Toyota Supra JZA80 (car 0 on every disc, `toy_a_00`),
     stock, no tuning. A second car that is rear-wheel drive and unlike
     the DC5 in every way the runs measure: the drive-type byte (+0x0 of
     its `*_status`: 0 FF, 1 FR, 2 4WD, 3 RR, 4 MR on the ten cars of
     known layout checked) is 1 on both discs where the DC5's is 0,
     and it weighs 1510 kg with 280 PS (+0x8, +0x170) against the DC5's
     1170 kg and 220 PS. It is one of the 60 cars on all three discs, and
     its struct is the U.S. one byte for byte on the Xbox (D1), so the
     recomp side needs no per-car caveat. The S2000 and the S15 are FR
     too but lighter and closer to the DC5; the AE86 (130 PS) is too
     slow for run 4's sweep, which the 220 PS DC5 on the U.S. disc ends
     at 147 km/h for want of run-up.
  The menus to each grid: in PCSX2 a savestate per disc and setup (slot
  2 `dc5`, 3 `dc5-tuned`, 4 `supra`; on the PC only), on the recomp a
  flip-clock pad script per setup under `scripts/`.
- **The course line**: the CPU drivers' lines (enemy_init: the table at
  `stage_overlay` plus its first word; `get_etbl_adrs`,
  `get_etbl_target_point`), three lanes of (x, z) points, 5-40 m apart.
  `am_drive.py line` reads them over PINE in a race (U.S. 0x4A7AA0,
  lanes 8 bytes apart; JP 0x547B40, 12 bytes apart). Suzuka's lane 0 is
  5894 m round and passes through the grid (0.04 m off); the JP disc's
  lines are a different line on the same course (up to 13.7 m off the
  U.S. one), so the U.S. disc's lane 0 drives every side, kept under
  `runs/` (game data, never committed). The driver resamples it every
  metre and follows it by pure pursuit: the course steered at a point
  0.6 s ahead (8 m at least), the turn the yaw rate makes over 8 frames
  taken off, past a 0.4 degree dead band; on a straight above 60 km/h a
  press lasts two frames at most (a held press winds the wheel up and the
  car weaves, scrubbing speed: one U.S. run of `long` lost 0.6 s to it).
  A held RIGHT makes the course's angle (atan2(dx, dz)) fall on every
  side; the heading hold had the sign the wrong way round, which no
  earlier run showed (none of the `straight`, `step` and `circle` runs
  tapped: the grid's straight needed no correction).
- **The driver** (`scripts/am_drive.py`): a closed-loop program, the same
  on every side, steps the car from its own telemetry: it waits out the
  grid (the menus' preview of the car sits in the same slot, in neutral
  with the engine off), holds the heading of the first 10 m by taps of
  the d-pad (the game ramps the wheel while a direction is held), and
  brakes and steers at a distance or a speed, not at a frame. Open-loop
  recordings (`.p2m2`, a recomp pad script) press at the same frames, and
  two cars with different handling are elsewhere by then: a brake timed
  for 100 km/h on one disc lands at 104 on the other. Only the menus are
  a fixed route: in PCSX2 a savestate at the grid (slots 2-4 of each
  disc, one per setup, on the PC only: they hold game memory), on the
  recomp a flip-clock pad script per setup (`scripts/am_drive_nav.pad`,
  `am_drive_nav_tuned.pad`, `am_drive_nav_supra.pad`) from boot to the
  grid. PCSX2's keyboard pad (Cross throttle, Square brake, the arrows)
  and the recomp's live pad file (`RECOMP_PAD_LIVE`, A throttle, X
  brake, the d-pad) carry the driver's actions. The toolkit reads the
  live file once a flip (mod-api-v12, `pad: read the live pad file once
  per frame`; it was every 50 ms). The driver writes one `f0:` line per
  action a frame; about one in four reaches the file after its frame's
  read and lands on the next, so the hold is per action: a pedal holds
  one flip, and two once it has been down two frames (a held pedal never
  misses a frame); a direction holds two in the step's and the circle's
  lock and one everywhere else, so a steering tap stays as long as the
  frames that asked for it (a tap that ends a frame late winds the wheel
  up, and the heading hold weaves or diverges). `am_drive.py measure` gives the measures of each
  run's CSV.
- **The yaw rate**: +0x23C is per frame on the JP disc and per second on
  the U.S. one and the Xbox (D6); `am_pine_tel.py` writes rad/frame on
  every side. `measure` checks it against the motion (the course rate
  less the slip rate): they agree on every run.
- **Baselines** (PCSX2 2.8.2 on the PC, three runs each, the spread
  shown; the recomp with the mod off on the Mac, one run each, toolkit
  c1731789 and the driver at 9416e3f). `dc5`:

  | Measure | JP (PCSX2) | U.S. (PCSX2) | Xbox recomp, mod off |
  |---|---|---|---|
  | 0-100 km/h (s) | 2.92 | 3.63-3.65 | 3.68 |
  | to 100 m (s) / speed there (km/h) | 4.58-4.62 / 136.3-136.7 | 4.98-5.02 / 123.6 | 5.03 / 123.5 |
  | speed at the brakes, 130 m (km/h) | 148.0 | 133.6 | 133.5 |
  | 100-0 km/h (m / s) | 24.8 / 1.73-1.75 | 16.8-16.9 / 1.23-1.25 | 16.8 / 1.23 |
  | step: speed in (km/h) | 80.8-81.2 | 80.8-80.9 | 81.4 |
  | step: yaw rate final / peak (rad/frame) | -0.022..-0.023 / -0.023..-0.024 | -0.041 / -0.045..-0.046 | -0.041 / -0.045 |
  | step: slip at the end (rad) / speed out (km/h) | 0.04-0.05 / 80-82 | 0.37-0.39 / 50-51 | 0.36 / 52 |
  | step: radius (m) | 16.1-16.6 | 6.9-7.0 | 7.1 |
  | circle: speed in (km/h) | 60.7-61.4 | 61.2-61.3 | 64.4 |
  | circle: yaw rate final (rad/frame) / slip (rad) | -0.023 / -0.02..-0.03 | -0.056..-0.057 / 0.53-0.57 | -0.053 / 0.45 |
  | circle: speed out (km/h) / radius (m) | 59-60 / 12.1-12.2 | 25.2-25.7 / 3.2-3.3 | 29.3 / 3.7 |
  | run 1 `long`: 0-400 m (s) / speed there (km/h) | 11.08 / 180.2-182.0 | 11.77-11.78 / 189.8-190.3 (one try 12.38) | 11.77 / 190.3 |
  | run 1: speed at the brakes, 540 m from rest (km/h) | 184.0-184.1 | 205.4-205.7 | 205.8 |
  | run 4 `corner`: highest carried speed (km/h; set speed) | 135-139 (145) | 101-103.5 (110-120) | 105.7 (120) |
  | run 4: highest set speed that holds / the first that leaves | 150 / 155 (off 6-9.5 m) | every speed it reaches, 147 / none; one try of three at 147 spun | 140 / 150: at 147 in it spun (slip 1.15 rad, 59 out) |

  `dc5-tuned` (the arcade auto tuning; recomp straight and step the same
  way):

  | Measure | JP (PCSX2) | U.S. (PCSX2) | Xbox recomp, mod off |
  |---|---|---|---|
  | 0-100 km/h (s) / to 100 m (s) | 2.90-2.92 / 4.58-4.60 | 3.63-3.67 / 5.00-5.02 | 3.62 / 4.97 |
  | 100-0 km/h (m / s) | 24.4-24.8 / 1.72-1.73 | 16.9 / 1.23-1.25 | 16.9 / 1.23 |
  | step: in / yaw final, peak / slip / radius | 80.6-81.5 / -0.022..-0.023, -0.023..-0.024 / 0.04 / 16.3-16.7 | 80.9 / -0.041, -0.045..-0.046 / 0.37-0.38 / 7.0-7.1 | 81.9 / -0.041, -0.045 / 0.37 / 7.1 |
  | circle: in / yaw final / slip / radius | 59.9-61.0 / -0.023 / 0.02 / 12.0-12.3 | 61.1-61.3 / -0.056..-0.057 / 0.55-0.56 / 3.3 | 64.9 / -0.054 / 0.50 / 3.7 |
  | run 1: 0-400 m (s) / at the brakes, 540 m (km/h) | 11.07-11.10 / 184.1 | 11.73-11.75 / 205.7-205.8 | 11.73 / 205.7 |
  | run 4: carried (set) / holds / leaves | 133.9 (140) / 150 / 155 | 102.1 (110) / 155 / 160 (spins at 147 in) | 100.9 (110) / 120 / 130: slides at 130-140 in 4 tries of 6 (below) |

  `supra` (car 0, the Supra JZA80):

  | Measure | JP (PCSX2) | U.S. (PCSX2) | Xbox recomp, mod off |
  |---|---|---|---|
  | 0-100 km/h (s) / to 100 m (s) / speed there | 3.28-3.30 / 4.80-4.82 / 133.1-133.2 | 4.00 / 5.23-5.25 / 121.2 | 4.02 / 5.23 / 121.1 |
  | speed at the brakes, 130 m / 100-0 km/h (m / s) | 149.6-149.7 / 25.0 / 1.75 | 130.1 / 17.3-17.9 / 1.27-1.28 | 130.2 / 17.6 / 1.28 |
  | step: in / yaw final, peak / slip / radius | 79.3-81.5 / -0.024, -0.024 / 0.10 / 15.3-15.6 | 79.9-80.1 / -0.039, -0.042..-0.043 / 0.41-0.42 / 7.3-7.4 | 81.1 / -0.039, -0.042 / 0.40 / 7.6 |
  | circle: in / yaw final / slip / speed out / radius | 59.7-60.9 / -0.022..-0.023 / 0.00-0.01 / 59-62 / 12.4 | 61.2-61.7 / -0.052..-0.053 / 0.59 / 21-22 / 3.1 | 61.9 / -0.053 / 0.58 / 20 / 2.9 |
  | run 1: 0-400 m (s) / speed there / at the brakes, 540 m | 10.98-11.00 / 196.8-198.0 / 205.5-206.0 | 12.13-12.15 / 188.7-189.0 / 204.3-204.5 | 12.08 / 188.7 / 204.2 |
  | run 4: carried (set) / holds / leaves | 132.9 (145) / 145 / 150 | 102.6 (110) / every speed (run-up caps at 145) / none | 100.3 (110) / 150 / 160 (spun at 145 in); one try at 120 went 3.1 m off |

  The Supra is the contrast the DC5 lacks: on the JP disc a rear-drive
  car that is quicker than the DC5 to 400 m and still pulling at 540 m
  (206 against 184 km/h), and on the U.S. disc slower to 100 than the
  DC5 (4.00 against 3.64 s) with the same slide at full lock. The tuned
  DC5 is within the stock car's spread on every side but one: the JP
  run 4 carries less (133.9 against 139.2) and the U.S. 0-400 m is 0.04 s
  quicker. The auto tuning does not change the car at all (below): these
  gaps are the spread of runs of one car.

  Run 4 near the limit is one try a speed on the recomp, three in PCSX2
  only at the limits, and the bar (3 m off the line, or slip over 1 rad)
  sits inside the spread there: from 145-148 km/h in (every side's
  run-up limit), the U.S. car spins in one try in three, and the recomp
  in one try each at 147 (DC5) and 145 (Supra). The recomp's tuned DC5
  went 3.5-3.9 m off with slip 0.8 rad at 130 and 140, where the U.S.
  tuned car stayed under 2.1 m and 0.43 rad (one try each). Two more
  tries each: 130 gave 4.8 m / 1.21 rad and 1.6 m / 0.49 rad, 140 gave
  2.6 m / 0.84 and 2.5 m / 0.63. So the recomp's tuned DC5 slides more
  at 130-140 than the U.S. one (and than its own stock DC5, 0.45 rad),
  in four tries of six, while every other measure matches.

  The tuning, read from the car (task 1.5). The arcade auto tuning
  (`easy_tune_data_set`, U.S. 0x2C4190, Xbox 0x57930) writes the
  player's `car_info` slot (0x74 bytes of parts and settings, the slot
  the player's +0x6F0, JP +0x6E0; U.S. 0x4DCDD0, JP 0x56FBB0, Xbox
  0x904AC0) from `easy_tune_type_tbl` by course, and steps each part's
  grade down while `secret_check` finds it locked (the unlock bits,
  `CS_Option_Work` +0x1C..+0x27; U.S. 0x503CBC, Xbox 0x91807C). The
  Xbox's two tables are the U.S. ELF's byte for byte. Read at the grid
  (PCSX2 slots 2 and 3 over PINE, `runs/am-jp-handling/pcdump.py`) and
  on the recomp as the race starts (`RECOMP_TRACE=jp_tel`'s `info`,
  `unlocks` and `player` lines): the race's `car_info`, the unlock bits
  (all clear) and the player struct are the same for `dc5` and
  `dc5-tuned` on every side. The race load writes `car_info`
  +0x0E/+0x10/+0x11/+0x12 over what the auto tuning set (on the recomp
  03 03 1d 1d, then 01 02 0c 0c): 01 02 0c 0c on the U.S. disc and the
  Xbox, 0 on the JP disc, the four bytes in which the JP and U.S. slots
  differ. The U.S. and Xbox slots are equal, and so are their player
  structs but for pointers and the state of a moving car. So the
  Xbox's tuning is the U.S. one, the baseline stands, and `dc5-tuned`
  is a second set of `dc5` runs through another menu route. Its slides
  are the recomp's: four more tries at 130 (two through each route,
  alternated, `h5t-` and `h5d-corner-130-r1/r2`) all held (under 1.9 m, slip
  0.38-0.55), so the recomp's DC5 slides at 130-140 in 4 tries of 12,
  and the U.S. disc in none of 4. Whether that is the physics or the
  input (a live line in four lands a frame late) is a follow-up,
  the tracker item. Run 4's A/B on the recomp takes several tries a speed until
  it is settled.

  The JP car accelerates harder, stops longer, and holds full lock at 80
  and 60 km/h with a small slip angle; the U.S. car turns about twice as
  hard at full lock, slides (0.4-0.6 rad) and scrubs off speed. PCSX2's
  repeats agree to a frame. The recomp with the mod off is the U.S. disc
  on all three setups, within the PCSX2 spread or 1% on the straight,
  the step and run 1. The one gap left is the circle's entry (64-65 km/h
  against 61): the driver holds 60 km/h, lifts, and the recomp's AT
  shifts from second to third while the PS2's stays in second and engine
  brakes, so the recomp's car enters faster and slides a little less.
  The gap is in the game, not the input. The input gap is gone: the 50 ms
  live poll landed actions about three frames late and made the step and
  circle enter 2-5 km/h fast and the line-following driver weave (`long`:
  634 steering taps on the straight against about 150 in PCSX2, 0-400 m
  in 12.9 s against 11.8). A fixed delay on both sides (`--delay`,
  flip-timed live lines and a key queue in PCSX2) does not fix it: the
  PCSX2 driver then weaves as well (0-100 in 4.7-5.0 s against 3.67 with
  `--delay 5`). The data: `runs/am-jp-handling/ta/` (private): `pc4` and
  `r5/pc` (PCSX2: `d-*` the DC5, `t-*` the tuned DC5, `s-*` the Supra),
  `lap/` for the DC5's runs 1 and 4 (`l-*`, `f1*-*`; the `s1-*` and `c-*`
  sweeps came before the two-frame tap rule, the `d*` runs are the delay
  trials), and `h4d-*`, `h4t-*`, `h4s-*` for the recomp; the `y-*`,
  `z*`, `h1*` and `v30-*` recomp runs came before the live hold's
  final rule. The tuning dumps: `tune/` (PCSX2) and `h5*` (the recomp).
- **Unit vectors**: for each ported routine, the JP MIPS from the
  developer's own `SLPM_651.24` runs in `scripts/jp_mips.py` (a small
  R5900 interpreter that knows only the instructions the ports use) on
  random synthetic states, and the C port on the same states through a
  harness under `scripts/c/`; the outputs match bit for bit
  (`scripts/test_jp_friction.py`, 1000 states for R3). It skips without
  `AM_JP_ELF`, and keeps no game data: the states are random and the JP
  code is read from the player's file. Capturing states from PCSX2 was
  the first plan; the interpreter covers every branch and needs no
  emulator on the test host.
- **M1 A/B** (task 2.4; the PC, native Windows D3D11, game b37216e on
  toolkit d5ccb49a, `dc5`, the driver on the PC beside the run:
  `notes/am-jp-handling/pc-m1.sh`, runs in `runs/am-jp-handling/m1/pc/`).
  The mod on runs the JP tyre grip (R3 and its tables) and each car's JP
  engine and gearing words; the dynamics, the brakes and the engine are
  still the U.S. routines (M2).

  | Measure | JP (PCSX2) | U.S. (PCSX2) | recomp, mod off | recomp, mod on (M1) |
  |---|---|---|---|---|
  | 0-100 km/h (s) | 2.92 | 3.63-3.65 | 3.62 | 3.52 |
  | to 100 m (s) / speed there (km/h) | 4.58-4.62 / 136.3-136.7 | 4.98-5.02 / 123.6 | 4.97 / 123.5 | 4.92 / 121.8 |
  | speed at the brakes, 130 m (km/h) | 148.0 | 133.6 | 133.7 | 134.3 |
  | 100-0 km/h (m / s) | 24.8 / 1.73-1.75 | 16.8-16.9 / 1.23-1.25 | 17.0 / 1.23 | 17.0 / 1.23 |
  | run 4: highest carried speed (km/h; set speed) | 135-139 (145) | 101-103.5 (110-120) | 105.7 (120; the Mac's, D10) | 104.9 (130) |
  | run 4: set speeds that hold / leave | 150 / 155 | 147 / none | the Mac's 140 / 150; here one try at 130 spun (slip 2.5 rad) | every speed tried: 120, 130, 140, 145, 150 (147.8 in) / none |

  M1 moves the car the expected way, not yet to JP: the gearing pulls
  harder to 100 km/h (3.52 s against 3.62), the JP grip is 5-15% above
  the U.S. at rest (each car's `jp=` against `us=` in the `jp_tel` grip
  lines), and every try with the mod on holds the S up to the run-up's
  top (off at most 2.2 m, slip 0.47 rad), where the mod off spun at 130.
  The carried speed stays the U.S. one (90-105 against JP's 135-139),
  and so does the stop: both come from the U.S. integrator, brakes and
  slip terms, which M2 ports. The pause check: a JP race puts the Xbox
  words back two frames into a pause and the JP words in again as it
  resumes (`cars` lines, the race route with a Start at flip 12000).
- **M2 A/B** (task 3.4, round 1; the PC, native Windows D3D11, `dc5`,
  toolkit d5ccb49a, `notes/am-jp-handling/pc-m2*.sh`, runs in
  `runs/am-jp-handling/m2/pc/`). The mod on runs R1-R5, R7 and R8; the
  steering (R6) is still the U.S. one. Two cars:
  - **Xbox grades** (game 1ac3e91, what the branch ships): the race load's
    U.S. part grades in `car_info` (+0x0E tyre 1, +0x11/+0x12 pads 12).
  - **JP grades** (1ac3e91 with an uncommitted change: the tyre grade
    0x5E1 and both pad grades 0, the JP disc's stock car).

  | Measure | JP (PCSX2) | U.S. (PCSX2) | recomp, mod off | M2, Xbox grades | M2, JP grades |
  |---|---|---|---|---|---|
  | 0-100 km/h (s) | 2.92 | 3.63-3.65 | 3.67 | 2.68 | 2.93-2.95 |
  | to 100 m (s) / speed there (km/h) | 4.58-4.62 / 136.3-136.7 | 4.98-5.02 / 123.6 | 5.02 / 123.6 | 4.43 / 137.7 | 4.60-4.62 / 135.9-136.7 |
  | speed at the brakes, 130 m (km/h) | 148.0 | 133.6 | 133.6 | 148.0 | 148.0 |
  | 100-0 km/h (m / s) | 24.8 / 1.73-1.75 | 16.8-16.9 / 1.23-1.25 | 16.9 / 1.23 | 20.3 / 1.42 | 23.6-23.8 / 1.63-1.65 |
  | run 1: 0-400 m (s) / speed there / at the brakes, 540 m | 11.08 / 180.2-182.0 / 184.0-184.1 | 11.77 / 190 / 205.5 | | | 11.10 / 181.3 / 184.0 |
  | run 4: carried speed (km/h; set) | 135-139 (145) | 101-103.5 | 105.7 (Mac) | 141.7 (145) | 132.1 (145), 128.0 (150), 136.2 (155), 128.6 (140) |
  | run 4: holds / leaves | 150 / 155 (off 6-9.5 m) | 147 / none | 140 / 150 | 145 holds (2.2 m) | every set speed tried holds: 140-155 (off 2.0-2.7 m, slip under 0.23) |
  | step: yaw final, peak (rad/frame) / slip / radius / speed out | -0.022..-0.023, -0.023..-0.024 / 0.04-0.05 / 16.1-16.6 m / 80-82 | -0.041, -0.045 / 0.37-0.39 / 6.9-7.0 / 50-51 | | | -0.043, -0.047 / 0.05 / 7.7 / 75 |
  | circle: yaw final / slip / radius / speed out | -0.023 / 0.02-0.03 / 12.1-12.2 / 59-60 | -0.056 / 0.53-0.57 / 3.2-3.3 / 25 | | | -0.043 / 0.01 / 6.3 / 62 |

  With JP's stock grades the straight and run 1 are the JP disc's: 0-100
  km/h within 1% (2.93-2.95 against 2.92), the speed at both brake points
  within 0.1% (the bar's top speed within 1%), 0-400 m within 0.2%.
  Run 4's carried speed is 128-136 against 135-139 (136.2 at 155 is
  within; 132.1 at JP's own 145 is 2.2% under JP's lowest try), and the
  car holds where the U.S. one spins. The stop is 4% short (23.7 m against
  24.8). With the Xbox's grades the car grips and brakes harder (tyre
  grade 1: JP's adjust 1.1x; pads 1.3 against 1.0): 0-100 km/h 2.68 s
  (8% quick, outside the bar), 20.3 m to stop, and run 4 at 145 carries
  141.7 (2-5% over JP; slip 0.09). So the dynamics port
  matches; the car's parts were the open question (task 3.4; the user
  chose the JP stock parts, round 2 below).

  The step and the circle turn at about twice JP's yaw rate with JP's
  small slip (0.05 rad, where the U.S. car slides at 0.4-0.6) and keep
  their speed. Their radius (7.7 m against 16.4) is the steering lock's,
  R6's `get_max_steer_deg` and the JP steering tables (task 4.1). They
  pass the bar's "same shape" only after milestone 3.

  Found on the PC: JP's `player_status_init` sets rpm_control's free-rev
  step 0x154 to 2 where the U.S. disc and the Xbox set 100 (1ac3e91). With
  100 the engine ran 800 rpm ahead of the wheels, and the car reached the
  brakes at 137 km/h. Run hygiene: Windows' Drive Optimizer on the PC cut
  the game to 45-54 flips/s for an hour (2026-12-03 08:12-09:05). The
  flip-timed nav then missed its screens (one try quit to the dashboard).
  `pc-m2-try.sh` reruns a try that never leaves the grid's wait.

- **M2 A/B, round 2** (task 3.4; the PC, native Windows D3D11, game
  d437e4a with the JP stock parts, toolkit d5ccb49a, exe built on the PC;
  `notes/am-jp-handling/pc-m2-batch2.sh`, runs in
  `runs/am-jp-handling/m2/pc/m2p-*`). One try a run, two at a limit:

  | Measure | `dc5` JP / M2 | `dc5-tuned` JP / M2 | `supra` JP / M2 |
  |---|---|---|---|
  | 0-100 km/h (s) | 2.92 / 2.95 | 2.90-2.92 / 2.90 | 3.28-3.30 / 3.30 |
  | to 100 m (s) / speed there | 4.58-4.62 / 136.3-136.7; 4.62 / 136.1 | 4.58-4.60; 4.58 / 136.2 | 4.80-4.82 / 133.1-133.2; 4.82 / 133.0 |
  | at the brakes, 130 m (km/h) | 148.0 / 148.0 | not run on JP / 148.1 | 149.6-149.7 / 149.6 |
  | 100-0 km/h (m) | 24.8 / 23.8 | 24.4-24.8 / 23.8 | 25.0 / 23.4 |
  | run 1: 0-400 m (s) / speed there | 11.08 / 180.2-182.0; 11.12 / 182.3 | 11.07-11.10; 11.12 / 181.6 | 10.98-11.00 / 196.8-198.0; 11.00 / 197.6 |
  | run 1: at the brakes, 540 m | 184.0-184.1 / 184.1 | 184.1 / 184.1 | 205.5-206.0 / 205.9 |
  | run 4: carried (set) | 135-139 (145) / 135.6 (145) | 133.9 (140) / 135.8 (145), 131.1 (140) | 132.9 (145) / 132.7, 124.7 (145) |
  | run 4: every try (set: carried, off m, slip rad) | holds 150, leaves 155 / 140: 131.7, 2.1, 0.17; 145: 135.6, 2.1, 0.16; 150: 130.0 and 133.6, 1.9, 0.23; 155: 134.0, 2.4, 0.16 | holds 150, leaves 155 / 140: 131.1; 145: 135.8; 150: 135.2; 155: 133.0 (off 1.8-2.4, slip 0.15-0.20) | holds 145, leaves 150 / 140: 130.2, 2.4, 0.22; 145: 124.7, 2.2, 0.32 and 132.7, 2.6, 0.22; 150: 130.9, 2.6, 0.27 |
  | step: yaw final, peak / slip / radius / out | -0.022..-0.023, -0.023..-0.024 / 0.04-0.05 / 16.1-16.6 / 80-82; -0.043, -0.049 / 0.01 / 6.3 / 63 | 16.3-16.7 m; -0.043, -0.047 / 0.04 / 7.8 / 75 | -0.024 / 0.10 / 15.3-15.6; -0.097, -0.106 / 0.62 / 0.8 / 5 (spins) |
  | circle: yaw final / slip / radius / out | -0.023 / 0.02-0.03 / 12.1-12.2 / 59-60; -0.042 / 0.03 / 6.6 / 57 | 12.0-12.3 m; -0.043 / 0.02 / 6.4 / 62 | -0.022..-0.023 / 0.00-0.01 / 12.4 / 59-62; -0.095 / 0.65 / 1.1 / 13 (spins) |

  With the JP stock parts, straight, run 1 and run 4 pass the bar on all
  three setups: 0-100 km/h within 1% (bar 3%), the speed at both brake
  points within 0.1% (bar 1%), 0-400 m within 0.4%, and run 4's carried
  speed within 3% of JP's (`dc5` 135.6 against 135-139, `dc5-tuned` 135.8
  against 133.9, `supra` 132.7 against 132.9; the Supra's first try at
  145 carried 124.7, 6% under, the second 132.7). The stop is 4-6% short
  of JP's (23.4-23.8 m against 24.4-25.0), outside the bar's measures.
  Two gaps in run 4's shape, which the bar does not measure: the M2 cars
  hold at every set speed tried, where JP's DC5 leaves at 155 and its
  Supra at 150; and they carry their speed with a slip of 0.15-0.32 rad.
  Both are steering (R6: the lock, `sat_control`), to recheck in task 4.2.
  The step and the circle are deferred to milestone 3 (R6, the steering
  lock): the front-drive DC5s turn on a 6-8 m radius against JP's 12-17 m
  at JP's small slip, and the rear-drive Supra spins at full lock (slip
  0.6, radius 1 m, 5-13 km/h out) where JP's turns at 0.1 rad: the U.S.
  lock, about twice JP's angle, under JP's grip. Their pass is 4.2's.
  The race's `car_info` on the PC (`jp_tel` `info`): the JP zeros in
  +0x0E..+0x12 at the car select on all three setups, the mod's log
  naming the slot ("car select: slot 0 (car 73) takes the JP stock parts
  (U.S. 01 02 0c 0c)").
  The mod-off check (the same exe): `straight` 0-100 km/h 3.65 s, 100 m in
  5.00 s at 123.4, 133.7 at the brakes, 100-0 in 16.8 m; `step` in 81.3,
  yaw -0.041 / -0.045, slip 0.37, radius 7.0 m, 51 out: the U.S. disc and
  the M1 baseline. `car_info` keeps 01 00 02 0c 0c and the mod writes no
  line (its hooks are off). Run 4 at 140 spun in one try (12.6 m off) and
  slid in the other (3.0 m, slip 0.61, 85.7 carried), where the Mac
  baseline held at 140: the recomp's slides near the limit with the mod
  off, the tracker item (4 tries of 12 at 130-140 before this change), which this
  change does not touch (with the mod off, `parts_data_sub`'s hook slot
  calls nothing, and the bytes are the Xbox's).
  The driver's default of 7200 rows ends `long` before its straight: run
  1 needs 560 s and `--max-frames 12000` (`pc-m2-batch2.sh`).

- **M3 A/B, round 1** (task 4.2; the PC, native Windows D3D11, game
  4164cc8 with R6 and the driver at f4c3e42, toolkit d5ccb49a, exe built on
  the PC; `notes/am-jp-handling/pc-m3-batch1.sh` and `pc-m3-batch2.sh`,
  runs in `runs/am-jp-handling/m3/pc/m3-*`). One try a run, the d-pad as
  on every earlier run:

  | Measure | `dc5` JP / M3 | `dc5-tuned` JP / M3 | `supra` JP / M3 |
  |---|---|---|---|
  | step: yaw final, peak (rad/frame) | -0.022..-0.023, -0.023..-0.024 / -0.022, -0.024 | the same / -0.022, -0.024 | -0.024, -0.024 / -0.024, -0.024 |
  | step: slip / radius / out | 0.04-0.05 / 16.1-16.6 m / 80-82 ; 0.04 / 16.0 / 81.6 | 0.04 / 16.3-16.7 ; 0.05 / 16.6 / 79.5 | 0.10 / 15.3-15.6 ; 0.10 / 15.5 / 78.7 |
  | circle: yaw final / slip / radius / out | -0.023 / 0.02-0.03 / 12.1-12.2 / 59-60 ; -0.023 / 0.02 / 12.7 / 59.1 | -0.023 / 0.02 / 12.0-12.3 ; -0.023 / 0.02 / 12.3 / 61.8 | -0.022..-0.023 / 0.00-0.01 / 12.4 / 59-62 ; -0.023 / 0.01 / 12.4 / 63.8 |
  | straight: 0-100 (s) / 100 m (s, km/h) / brakes 130 m | 2.92 / 4.58-4.62, 136.3-136.7 / 148.0 ; 2.93 / 4.62, 136.4 / 148.0 | | 3.28-3.30 / 4.80-4.82, 133.1-133.2 / 149.6-149.7 ; 3.30 / 4.82, 133.2 / 149.8 |
  | run 4: set: carried, off m, slip rad | holds 150, leaves 155; carried 135-139 (145) ; 140: 130.8, 2.1, 0.14; 145: 134.4, 4.2, 0.15; 150: 129.7, 2.2, 0.14; 155: 128.7, 3.0, 0.14 | holds 150, leaves 155; 133.9 (140) ; 150: 126.3, 1.8, 0.15; 155: 135.5, 3.9, 0.13 | holds 145, leaves 150; 132.9 (145) ; 145: 131.5, 2.3, 0.21; 150: 138.9, 5.5, 0.20 |

  With R6 the step and the circle are the JP disc's on all three setups:
  the yaw rate's final and peak within the JP spread, the slip angle
  JP's, the step's radius within it (16.0-16.6 m against 15.3-16.7) and
  the circle's within 5% (12.3-12.7 against 12.0-12.4); M2 turned on
  6-8 m and the Supra spun. The yaw response has JP's shape: the peak a
  frame-rate tenth over the final at most, as on the JP disc. The
  straight is unchanged from M2 (0-100 km/h within 0.5%). Run 4 now has
  JP's shape as well, where M2 held at every set speed: the Supra holds
  145 (131.5 carried, JP 132.9) and leaves at 150 (5.5 m), as on the JP
  disc; the tuned DC5 holds 150 and leaves at 155 (3.9 m), as JP's; the
  stock DC5 holds 140, 150 and 155 (155 at 3.0 m, on the bar) and went
  4.2 m off at 145, one try a speed where the bar sits inside the spread
  (D10's note on run 4 near the limit). The carried speed is 129-134
  (`dc5`) against JP's 135-139, the best within 1% of JP's lowest; the
  tuned DC5's 126.3 at 150 is 6% under JP's 133.9 at 140 (one try).
  Each car carries its speed with a slip of 0.13-0.21 rad.

  The driver's hold (f4c3e42): the first run 4 tries with R6 went 13-16
  m wide at 145-150 km/h with the wheels at half the lock. The driver
  asked for the same direction every frame, but two live lines often
  landed on one read and none on the next, so the press reached the game
  every other frame, and JP's steering (1 degree a frame on, 2 back off)
  lost 3 degrees a gap; the U.S. steering's 2.29 against 2.13 hid it, and
  PCSX2's keys never gap. A direction now holds two flips from its third
  frame, as a pedal does (`m3-d1-*` are the runs before).

  The mod-off check (the same exe, the new driver): `straight` 0-100 km/h
  3.65 s, 100 m in 5.00 s at 123.5, 133.5 at the brakes, 100-0 in 16.9 m;
  `step` in 81.3, yaw -0.040 / -0.044, slip 0.35, radius 7.1 m, 51 out;
  `circle` in 64.4, yaw -0.052, slip 0.45, radius 3.9 m, 31 out: the U.S.
  disc and the earlier recomp baselines (the circle's entry gap is the
  recomp's AT, as before). The mod writes no line with the mod off.

- **M3 A/B, round 2: the lap** (task 4.2; the PC, game 4164cc8's exe
  as round 1, the driver at 773ddf1 and 229b438; `pcsx2-laps.sh`,
  `pc-m3-lap.sh`, `pc-m3-batch3.sh`, `pc-m3-batch4.sh` in
  `notes/am-jp-handling/`; PCSX2 runs in `runs/am-jp-handling/m3/lap/`,
  the recomp's in `m3/pc/`). `am_drive.py`'s `lap` test drives two laps
  of Suzuka's line (5894 m) from the grid's rest: the pursuit of `long`
  and `corner`, the pedals on a speed plan from the line's radii (over 30
  m) at a lateral limit (`--lap-lat`, m/s^2; 18 and 24 here) and 10 m/s^2
  of braking, the same on every side. Lap 1 is standing, lap 2 flying,
  each from the grid to the grid; `measure` gives each lap's time, its
  quarters (sectors of 1473.5 m from the grid), its offsets from the line
  and its speeds. Two laps on PCSX2 repeat to 0.07 s. Flying laps (s):

  | Setup, plan | JP disc (PCSX2) | M3 | U.S. disc (PCSX2) |
  |---|---|---|---|
  | `dc5`, 18 | 136.08, 136.12 | 135.43, 135.52 | 139.73, 139.88 |
  | `dc5`, 24 | 130.18, 130.25 | 129.77 | |
  | `supra`, 18 | 129.50, 129.52 | 129.72 | |
  | `supra`, 24 | 122.45, 122.50 | 122.65, 122.78 | |
  | `dc5`, 14 | | | 146.92 (one of two; the other spun in lap 2) |

  The flying laps are the JP disc's within 0.5% on every setup and plan
  (the DC5 0.3-0.5% quicker, the Supra 0.1-0.2% slower), the U.S. disc's
  3.7 s slower. The sectors agree within 1.1% (`dc5` at 18: JP 32.70,
  36.12-36.15, 35.15-35.17, 32.08-32.12 against M3 32.47-32.52,
  36.07-36.10, 35.15-35.20, 31.72-31.73; the Supra's within 0.8%), and so
  do the top speeds (DC5 184.0, Supra 214.0-214.5 on both sides) and the
  least speeds (the hairpin: 68 km/h at 18, 75-79 at 24). The slip angle
  against the lateral acceleration, binned by speed over the flying lap,
  is the JP disc's (DC5 at 160-200 km/h and 16 m/s^2: 0.040 against
  0.045-0.046; at 120-160 and 12: 0.041 against 0.043-0.044; the U.S.
  disc's 0.087 and 0.103), so the car makes JP's slip for JP's load.

  Off the line: the JP disc stays within 2.75 m on every lap. M3's DC5
  runs 2.9-5.0 m wide in a fast right-hand kink (4320-4420 m from the
  grid, 175-183 km/h; at 24 also 630-680 m, 179 km/h), and one Supra lap
  1 ran 14 m wide out of the hairpin (3700-3780 m) and came back (its
  flying lap is in the table). The cause is the driver's, read from
  `jp_tel`'s `steer=`: where the line ahead is straighter than 300 m
  radius the driver only taps above 60 km/h (two frames at most, the run
  1 rule against weaving), so the wheels go -1, -2, then 0 (JP returns
  them 2 degrees a frame) and never past 2-3 degrees, a third of the lock
  at that speed (8.2 at 130 km/h, 4.4 at 180). A car that enters the kink
  a little wider than the JP disc's did (the JP disc's laps crossed it
  with half M3's presses, their yaw near nothing in its middle) cannot
  get the angle back under that rule and the offset grows until the line bends enough to
  lift it. The same rule holds the JP disc's car where it lands, so it
  is the closed loop's sensitivity near the line, not the car.
  Checked apart from the driver, a step steer at 130 km/h (45 frames of
  full lock from the grid's straight, `--step-kmh 130 --step-frames 45`):

  | Measure | JP disc (PCSX2, two runs) | M3 (two runs) |
  |---|---|---|
  | yaw final / peak (rad/frame) | -0.016..-0.017 / -0.017..-0.018 | -0.016..-0.017 / -0.017..-0.018 |
  | slip at the end (rad) / radius (m) | 0.107-0.113 / 34.2-36.5 | 0.104-0.109 / 34.8-36.5 |
  | time to peak / overshoot | 0.48-0.58 s / 2-6% | 0.48 s / 4% |

  and the JP disc's wheel read over PINE in the same step
  (`notes/am-jp-handling/steer_probe.py`, player +0x5FC): a degree a
  frame on, the lock 7.94-8.18 at 128-131 km/h, and 2 a frame back to 0
  with nothing pressed, as the port (`jp_tel`) shows on the recomp.

  Run 4 on the stock DC5 at 145 km/h, the retries (one try each in round
  1): M3 holds two of four (2.4 and 2.7 m off, 136.7 and 132.5 carried)
  and leaves twice (4.2 and 6.1 m, 134.4 and 131.9); the JP disc held at
  145 on all five tries (2.0-2.5 m, 134.9-139.2 carried). The carried
  speed of the tries that hold is within JP's spread or 2% under it; the
  tuned DC5 (the same car in the race, D10's setups) held 150 and left at
  155 as JP's. Near run 4's limit the try-to-try spread of the closed loop
  is wider on the recomp, where the live pad file's timing adds to it
  (the driver's hold, round 1), than in PCSX2, whose keys land on their
  frame.

  The mod-off lap: at 18 m/s^2 the U.S. handling is past its limit at
  the S after the grid (the U.S. disc's lap 1 ran 15.6 m wide there, the
  mod-off one 11 m) and the mod-off run spun at 5000 m and stopped
  against a wall; at 14 m/s^2 the U.S. disc spun once in two runs (the
  other's flying lap 146.92 s: 33.38, 40.85, 39.95, 32.73) and the
  mod-off run spun once in its flying lap's third sector (157.08 s; the
  other sectors 33.62, 41.45, 33.17, within 1.5% of the U.S. disc's).
  The plan's speeds suit JP's grip, not U.S. Tuned's twitchier car under
  this driver; the mod-off check of the U.S. disc stays the straight, the
  step and the circle (round 1), with these sectors beside it.

  The wheel: not run (the bench has no wheel: the live pad file is a pad;
  the wheel path is checked only by the unit vectors, through JP's GT
  Force shaping). The user's decision (2026-12-03): the bit-exact unit
  vectors of the wheel path (`scripts/test_jp_dynamics.py`,
  `get_max_steer_deg` and `steering_func` on a GT Force against the JP
  MIPS) close the wheel's A/B for task 4.2. A run on a real wheel, the
  recomp against the JP disc's GT Force, stays open as a follow-up until
  the bench has a wheel; it would also test the Xbox's linear wheel read
  (D3, R6) against JP's shaping on a device rather than in the harness.

- **M4 A/B, round 1** (tasks 5.4-5.6; the PC, native Windows D3D11,
  exes built on the PC: game 0265883 for batch 1, f032372 for batch 2,
  toolkit d5ccb49a; `notes/am-jp-handling/pc-m4-batch1.sh` and
  `pc-m4-batch2.sh`, runs in `runs/am-jp-handling/m4/pc/`). One try a
  run.

  R10 (task 5.6), `dc5`, against M3 (no R10) and the JP disc:

  | Measure | JP disc | M3 | M4 (R10) |
  |---|---|---|---|
  | 0-100 km/h (s) | 2.92 | 2.93-2.95 | 2.92 (2.88-2.90 in the other two runs) |
  | to 100 m (s) / speed there | 4.58-4.62 / 136.3-136.7 | 4.62 / 136.4 | 4.60 / 136.5 |
  | at the brakes, 130 m (km/h) | 148.0 | 148.0 | 148.1 |
  | 100-0 km/h (m) | 24.8 | 23.5 | 23.8 (23.5 in the other two) |
  | run 4 at 140 / 145 / 150: min, out (km/h), off (m), slip | holds 150, leaves 155 | 130.8 / 134.4 / 129.7 carried | 131.8, 132.0, 2.0, 0.13 / 132.4, 134.0, 1.8, 0.15 / 136.2, 138.3, 2.2, 0.12: all hold |
  | flying lap at 18 (s) | 136.08, 136.12 | 135.43, 135.52 | 135.50 (lap 1 138.40) |

  Every measure stays within the bar and within the runs' spread of M3:
  0-100 km/h within 1%, both brake points within 0.1%, the flying lap
  0.43% quick of JP's (M3 0.44-0.48%). The weight transfer is the axle
  loads under acceleration and braking; at JP's 0.1 clamp the stop is
  0.3 m longer than M3's, toward JP's 24.8 m.

  The bundle alone (task 5.5): the same straight with no ELF anywhere the
  mod looks (`NOELF=1`) and with it. With it the log says "the JP ELF ...
  matches the bundled tables"; without it the mod says nothing of an ELF
  and runs. The `jp_tel` lines the tables decide are the same: the 425
  JP car words, the `info` and `unlocks` lines, and every at-rest frame
  on the grid (grip 911.32/548.84, gear, position); the frames that
  differ are the throttle's (the driver's input lands a frame or two
  apart, so the rpm blips differ), as between any two runs. The straight
  measures: 2.88 s and 136.4 km/h at 100 m without, 2.92 and 136.5 with.

  The mod off (the stock check, both exes): 0-100 km/h 3.68 and 3.65 s,
  100 m in 5.03 and 5.00 s at 123.5 and 123.4, 133.5 and 133.7 at the
  brakes, 100-0 in 17.0 and 16.9 m: M3's mod-off straight (3.65, 123.5,
  133.5, 16.9) and the U.S. disc's. The mod writes no line (its hooks,
  the records' three included, never run).

  The computer's cars (task 5.4): the arcade race route
  (`runs/am-release/race.txt`, seven computer cars, 420 s, the player's
  car held on the throttle) with the mod on and off, `jp_tel`'s `cpu`
  lines. In JP mode no computer car spun (no frame past 1 rad of slip;
  the largest slip 0.08-0.28 rad), and they covered 13.1-15.3 km in the
  run, their mean speed moving 140-162 km/h; in U.S. Tuned 13.0-15.0 km,
  139-159 km/h, slip up to 0.36. The fields differ (the game draws the
  opponents), but no car falls behind or leaves the road under JP
  physics with the Xbox AI, so `em_stearing_func` and `em_acc_limit` are
  not ported (D9.2).

  The JP records (task 5.2, f032372): with the mod on the log has
  "records: the JP set in, the defaults" twice at boot (after
  `ranking_default`, then after the save's load; no `jp_records` yet);
  with it off, no line.

- **M4, round 2: the game's save** (task 5.2; the PC, native Windows
  D3D11, game 95de246 built on the PC, toolkit d5ccb49a;
  `notes/am-jp-handling/pc-m4s.sh`, the route `save.pad`: main menu >
  save/load > save > yes, then idle; runs and files in
  `runs/am-jp-handling/m4/save/`). Each run starts from the same bench
  save (`pc-m4s-restore.sh`: the save as it was before the first one,
  and no `<hdd>/jp`).
  - The first save with the mod on found a bug: with the tables bundled
    a player may have no `<hdd>/jp`, and fopen does not make it, so the
    JP set would be lost. 95de246 makes the folder before the write.
  - Mod off: the save runs, the mod writes no line and no `jp_records`.
  - Mod on, no `jp_records` yet: "the JP set in, the defaults" twice at
    boot, then at the save "the JP set written to <hdd>/jp/jp_records"
    and "the JP set in, from jp_records". The save's `GameData` is byte
    for byte the mod-off save's (the file is scrambled, so the two saves
    of one state are what can be compared).
  - Mod on, with a `jp_records` unlike the stock set (the defaults with
    the first Suzuka row's name changed): the boot reads it ("from
    jp_records"), the save writes it back unchanged, and `GameData` is
    again byte for byte the mod-off save's. So the JP set held in
    `RankingWork` goes to its own file and never into the game's save.
  - Not driven: a JP time set in a race and then saved. The swap does
    not depend on how a row got into `RankingWork`, so this is left to
    play.
- **System link** (task 5.3): no real link race can run, since the
  toolkit stubs the Xbox network stack (XNet). The refusal is tested on
  the race state's byte, as in round 1; a real link race waits for
  networking in the toolkit.

- **Release prep: the analog stick** (the M3 review; the PC, native
  Windows D3D11, game af5d6b3's code built on the PC, the driver's
  `--stick`, 5df008e; runs in `runs/am-jp-handling/rel/`). Every earlier
  run steered with the d-pad. The step steer at 80 km/h on `dc5`, its lock
  on the left stick held right: on the recomp through the live pad file's
  `lx=` (the mod on), on the JP disc in PCSX2 through a key bound to the
  stick's right at the pad's AxisScale (`notes/am-jp-handling/
  pcsx2-stick.sh`, `stick_probe.py`, the wheel angle +0x5FC over PINE).
  The decode itself is under test in `scripts/test_jp_steer_input.py`
  (bit for bit against the Xbox's own `steering_func` read).

  | stick throw | recomp: wheel / lock (deg), share | recomp radius, yaw final, peak | JP disc: wheel / lock, share | JP disc radius, yaw final, peak |
  |---|---|---|---|---|
  | full (lx 32767; PS2 255) | -13.01 / 13.01, 1.00 | 16.4 m, -0.022, -0.024 | -12.92 / ~12.95, 1.00 | 16.4-16.8 m, -0.022/-0.023, -0.023/-0.024 |
  | half (lx 16384; PS2 191) | -1.51 / 13.07, 0.116 | 133 m, -0.003, -0.003 | -3.41 / ~12.95, 0.263 | 57.2-57.5 m, -0.006/-0.007, -0.007 |

  At full throw the mod is the JP disc: the wheels go to the lock in one
  frame on both (the d-pad takes 1 degree a frame), the sign is the
  d-pad's (right is negative on both builds), and radius and yaw are the
  same. Part way, they differ by the mapping, not by the physics: the
  Xbox's pad layer gives half throw a magnitude of about 43 of 127
  (inferred from the share: 0.116 x 95 + 32; it fits a raw dead zone near
  8000 of 32767 before the 0-127 scale, not read from the code), and
  `steering_func` takes it past its dead zone of 32 over 95; the JP
  disc reads the PS2 stick's 64 of 127 past 40 over 87, 0.263 of it. So a
  half-tilted Xbox stick steers about 0.44 times as far as the PS2 stick
  at the same tilt. The design reads the Xbox's stick as the Xbox does
  (above, "The controller"); whether JP mode should take the PS2 stick's
  curve instead was the user's (an open question at release prep; the
  user's answer, 2026-12-04: the PS2's curve, below, "Release prep: the
  stick on the PS2's curve").
- **Release prep: the stock check** (task 6.2, the mod off, `straight`,
  `dc5`): D3D11 on the PC (game af5d6b3's code) 0-100 km/h 3.62 s, 100 m
  in 4.97 s at 123.5 km/h, 133.7 at the brakes, 100-0 in 17.05 m; Metal
  on the Mac (c0b190a, headless, `notes/am-jp-handling/
  mac-rel-straight.sh`) 3.63 s, 4.98 s at 123.5, 133.6, 17.07 m. Both are
  M4's mod-off straight and the U.S. disc's; no `[MOD jp_handling]`
  line, every `jp_tel` row `mode=us` and `sat=0.00`.
- **Release prep: a JP time saved and reloaded** (task 5.2's driven case,
  the M4 review; the PC, D3D11, game c0b190a's code, whose `jp_tel`
  prints each records set's best rows at a swap; `notes/am-jp-handling/
  pc-rel-ta.sh`, runs and files in `runs/am-jp-handling/rel/`). From the
  bench save with no `jp_records`, the mod on: Time Attack at Suzuka on
  `dc5`, two laps by `am_drive lap`, then the pause menu's register >
  "End race and record time?" yes, the results (1st, a new record,
  2'15"452-2'15"497 by run), the name entry, the replay's menu > exit, and
  main menu > save/load > save. Suzuka is the rankings' course 1.
  - At the save: `records jp-out` has course 1's first row at 135497 ms
    (2'15"497; HIRO's 2'25"047 moved to second), and "the JP set written
    to <hdd>/jp/jp_records". The name is empty: the scripted name entry
    left it so (the game's behaviour, not the mod's).
  - Reloaded, the mod on (boot and load only): "the JP set in, from
    jp_records"; `records us`, the set the save's `GameData` gave, has
    course 1 at HIRO 2'25"047, every course the defaults; `records jp`
    has 2'15"497 and differs from the U.S. set in that row only.
  - On the grid of the same Time Attack, the HUD's record time reads
    2'15"497 with the mod on and 2'25"047 with it off (frames
    `rel/grid/`). So the JP time is shown from `jp_records` and is absent
    from `GameData`.
- **Release prep: main merged in** (096f067). main's triggers and pedals
  mods share brake_func with R7 (one slot; pedals' pre sets the brake
  byte, the body runs, JP's post sets its brake force). Built against
  posix-host/portability b6f4683f (mod-api-v12 is in it as 6a44a495):
  the Mac build, `pytest scripts` and ruff, the Metal mod-off straight
  (3.63 s, 4.98 s at 123.5, 133.6, 16.96 m), and on the PC (D3D11, the
  exe built on the PC): the mod-off straight 3.65 s, 5.00 s at 123.5,
  133.5, 16.9 m (stock); the mod-on straight 2.92 s, 4.60 s at 136.5,
  148.1, 23.7 m (M4's R10 row: 2.92, 4.60 at 136.5, 148.1, 23.8); the
  mod-on step on the stick at full throw 16.6 m, yaw -0.022 / -0.024
  (before the merge 16.4 m; the JP disc 16.4-16.8).
- **Release prep: the stick on the PS2's curve** (task 4.4, the user's
  answer of 2026-12-04; game bc65e1e, built on the PC, toolkit
  posix-host/portability b6f4683f; native Windows D3D11;
  `notes/am-jp-handling/pc-rel-batch3.sh`, runs in
  `runs/am-jp-handling/rel/r44-*`). The step steer at 80 km/h on `dc5`,
  the lock on the left stick through the live pad file's `lx=`, against
  the JP disc's runs of the first stick round (the JP disc's side is
  unchanged, so not rerun). `jp_tel`'s `stick=` shows the tilt the decode
  took, from the raw axis (`r`) on every frame of both runs.

  | stick throw | recomp: stick=, wheel / lock (deg), share | recomp radius, yaw final, peak | JP disc: wheel / lock, share | JP disc radius, yaw final, peak |
  |---|---|---|---|---|
  | full (lx 32767; PS2 255) | 127r, -13.02 / 13.02, 1.00 | 15.4 m, -0.023, -0.024 | -12.92 / ~12.95, 1.00 | 16.4-16.8 m, -0.022/-0.023, -0.023/-0.024 |
  | half (lx 16384; PS2 191) | 63r, -3.43 / 12.99, 0.264 | 58.6 m, -0.006, -0.007 | -3.41 / ~12.95, 0.263 | 57.2-57.5 m, -0.006/-0.007, -0.007 |

  Both throws are now the JP disc's: at half throw the wheels take the
  JP disc's share of the lock (0.264 against 0.263; the Xbox's curve gave
  0.116 and a 133 m radius), the radius is within 2% of its spread and
  the yaw is the same. At full throw the decode is the same as before
  (frac 1.0) and the yaw final and peak are the JP disc's; the radius
  came out 1 m under the first round's 16.4 m on the same input
  (release prep's review minor (b), task 4.5). Not the decode: the
  wheels were at full lock on all 90 steer frames (`steer=` -13.02 /
  13.02). The radius is taken from the speed and the yaw rate in the
  step's last quarter. The step is 1.5 s long, too short for a steady
  state, and the driver's speed hold is on and off, so the radius
  carries both the speed the hold left and the grip. The driver now
  also gives the lateral acceleration (`a_lat`, the speed times the yaw
  rate), which separates them: by R = v^2 / a_lat, that run's 29.3 m/s^2
  at 76.5 km/h is 15.4 m, and at 80 km/h it would be about 16.8 m. So
  that run's short radius is mostly its low speed; its a_lat is 1-3%
  under the JP disc's 29.7-30.1. The reruns (D10, "Stick settings") show
  the a_lat itself scatters as much: over seven full-throw runs on this
  decode it is 28.2-30.1 m/s^2 (mean 29.2), against 29.7-30.1 (mean
  29.9) on the JP disc's two, four of the seven below the JP disc's
  range and one at its top; the radius spreads 15.4-17.2 m against
  16.4-16.8. On this 1.5 s step the recomp's full-lock grip reads up to
  6% (mean about 2%) under the JP disc's; whether that is a real gap or
  the step's scatter is open (task 4.6: a steady full-lock comparison).
  The M3 step on the d-pad spread as widely (JP 15.3-16.7 m); the circle,
  steady, matched (M3: 12.3-12.7 m against 12.0-12.4).
  - The pedals mod beside JP (both hook brake_func): a JP-mode straight
    with `RECOMP_PEDALS=on`. The log has both mods' lines (pedals: accel
    and brake from analog sources 1 and 3, JP: race start JP handling).
    At a full brake (`x`, 255) the straight is the JP straight without
    pedals: 0-100 in 2.92 s, 100 m in 4.60 s at 136.5, 148.1 at the
    brakes, 100-0 in 23.6 m (the mod-on straight of the main merge: 2.92,
    4.60 at 136.5, 148.1, 23.7). At half brake (`x=128`, the driver's
    `--brake-depth`) the stop takes 33.6 m in 2.20 s against 23.6 m in
    1.65 s: the pedals mod's partial brake byte reaches JP's brake force,
    so both act.
  - Stock (the mod off, the same build): 0-100 in 3.65 s, 100 m in 5.00
    s at 123.4, 133.7 at the brakes, 100-0 in 16.8 m, the U.S. disc's and
    the earlier stock checks'; no `[MOD jp_handling]` line, every row
    `mode=us`, `sat=0.00`, `stick=-`.
- **Stick settings** (task 4.5, the user's request of 2026-12-04, with
  release prep's two review minors; game 2bebe8a, built on the PC,
  toolkit posix-host/portability b6f4683f; native Windows D3D11;
  `notes/am-jp-handling/pc-set-batch1.sh`, PCSX2 probes by
  `stick_probe2.py` and `pcsx2-stick2.sh`, runs in
  `runs/am-jp-handling/set/`). The step steer at 80 km/h on `dc5`, the
  stick through the live pad file, `jp_tel`'s `stick=` the tilt the
  decode took (`r`: from the raw axes) and `steer=` the wheels' angle and
  lock.

  | input | recomp: tilt, share | recomp: radius, yaw final, a_lat | JP disc (PCSX2): pad x, y, magnitude, angle; share | JP disc: radius, yaw final, a_lat |
  |---|---|---|---|---|
  | half diagonal (lx 16384, ly 16384; PS2 x 63, y -64 at AxisScale 0.5) | 89r, 0.563 | 27.9 m, -0.013, 18.1 m/s^2 | 63, -64, 89, 45 degrees; 0.563 | 27.7 m, -0.013, 18.0 m/s^2 |
  | full throw (lx 32767), four runs | 127r, 1.000 | 16.6 m at 77.9 km/h, 17.2 at 79.6, 15.7 at 76.3, 17.0 at 81.5; -0.021/-0.023; 28.2, 28.5, 28.7, 30.1 m/s^2 | (release prep) 1.00 | 16.4-16.8 m, -0.022/-0.023, 29.7-30.1 m/s^2 |
  | straight up, full (lx 0, ly 32767) | 127r, right, 1.000 (91 frames) | 16.0 m at 77.1 km/h, -0.022, 28.6 m/s^2 | -1, -127, 127, 90; right, full lock | - |
  | straight down, full (lx 0, ly -32768) | 127r, left, 1.000 (90 frames) | yaw +0.022/+0.023 until the car met the wall at frame 65 of the step; no radius | -1, 127, 127, 269; left, full lock | - |

  - Minor (a): the JP disc reads the diagonal by its magnitude, 89 (x
    alone would be 63, a share of 0.264), and the PS2 preset now does the
    same: the share and the radius are the JP disc's. Straight up steers
    right and straight down left on the JP disc (PCSX2's stick at x -1),
    and on the recomp at x 0 through `am_drive --stick-ly` (the review
    fixes, below), as the unit tests have it.
  - Live: a half-throw step 300 frames long on the `ps2` preset, with
    `RECOMP_DEBUG=mod_set_at=12200:mods.jp_handling.stick=custom,
    12200:mods.jp_handling.stick_dead_zone=10`. The log has both
    settings at frame 12200 and the mod's line "stick: custom, steers
    past a tilt of 13, full lock from 127, curve 1.0". The share is 0.264
    (23 / 87) on frames 12089-12201 and 0.439 (50 / 114) from frame 12202
    on, the same tilt of 63. The tighter turn took the car into the wall
    a second later (the course, not the mod).
  - Minor (b): not the decode (the wheels at full lock on every frame);
    the 15.4 m run's short radius is mostly its low speed (its a_lat,
    29.3, near the JP disc's). The rerun's 16.6 m inside the JP disc's
    range is no confirmation: it was slow too (77.9 km/h) and its a_lat
    lower (28.2), the two offsetting. The full-throw step's radius is not
    a stable metric over 1.5 s; the a_lat comparison and its open gap are
    above ("Release prep: the stick on the PS2's curve"), the follow-up
    task 4.6.
  - Review fixes (game a97cc90, built on the PC; same toolkit;
    `notes/am-jp-handling/pc-set-batch2.sh`, `set/batch2.log`): the raw y
    now counts only when the pad's y is its read (design D3). Three more
    full-throw steps (the table's last three), straight up and straight
    down (the table), and the half diagonal again: 89r on all 90 frames,
    27.7 m, -0.013, 18.0 m/s^2, as before the fix, so the pad's y is the
    raw y's read on the live path. Mod off: 0-100 in 3.63 s, 100 m in
    4.98 s at 123.5, 133.6 at the brakes, 100-0 in 16.9 m, every row
    `mode=us`, no `[MOD jp_handling]` line.
  - The menu: the mod's page in the overlay (Mods > Handling: JP
    original) with the four stick rows, the PS2's defaults and their
    help (`runs/am-jp-handling/set/menu/07-lock.png`;).
  - Stock (the mod off, the same build): 0-100 in 3.63 s, 100 m in 4.98
    s at 123.5, 133.6 at the brakes, 100-0 in 16.9 m, as the earlier
    stock checks; no `[MOD jp_handling]` line, every row `mode=us`,
    `sat=0.00`, `stick=-`.
- **M5 review: untested paths and the stock checks** (game d56851a,
  toolkit b16e96a9, the exe built on the PC; native Windows D3D11, the
  JP mod on unless said; `notes/am-jp-handling/pc-m5fix-batch.sh`, runs
  in `runs/am-jp-handling/m5/m5f-*`). The critic found two paths with no
  run: a car of the nine (D9.1) and a U.S.-only course other than the
  Dirt Track.
  - An Xbox-only car: Dodge's first car (`dod_a_00`, car 450 = 0x1C2;
    the maker list starts at Dodge, `am_drive_nav_dodge.pad`) at Suzuka,
    `straight`: 0-100 km/h 2.58 s, 100 m in 4.43 s at 152.1 km/h, 167.0
    at the brakes, 100-0 in 21.6 m. Every row is `mode=jp`, with no error
    and no crash; it takes the JP stock parts at the car select, and the
    grip line reads `rows=jp`. One line says that R8 does not run for it:
    `rpm_control_for_speed: an index out of range ... the Xbox routine
    kept`. `car_status_of` refuses car ids of `CAR_IDS` (330) or more, so
    car 450's rpm and rev control stay the Xbox's for the whole race, and
    the other roots run the JP code. The attract demo races the same car,
    so every boot with the mod on logs the line, and the earlier runs on
    this car did too. This is a gap against D9.1: follow-up the tracker item, not
    a gate. Closed by the tracker item: the nine keep the Xbox's R8 by design, and
    the line is gone (below).
  - A U.S.-only course: the DC5 on US Speed Way (course 0, 6 down from
    Suzuka in the Time Attack list, `am_drive_nav_c6.pad`), `straight`:
    0-100 2.88 s, 100 m in 4.57 s at 136.6, 148.0 at the brakes, 100-0
    in 23.7 m. That is the JP straight at Suzuka (2.92, 4.60 at 136.5,
    148.1, 23.7 m). The grip line reads `rows=xbox` (the Xbox's rows,
    U.S. adjust, as "The four U.S.-only courses" says): at rest 911/549
    against the U.S. routine's 730/440. There is no error and no crash.
    A first try at 4 down landed on course 9, a JP course (`rows=jp`):
    2.99 s, 4.65 s at 135.9, 147.9; its 100-0 of 10.9 m is a stop
    against the course, not braking.
  - Mod off (`m5f-off-straight`): 0-100 in 3.65 s, 100 m in 5.00 s at
    123.4, 133.7 at the brakes, 100-0 in 16.8 m. This is inside the
    earlier stock runs (3.62-3.65 s, 4.97-5.00 s, 133.5-133.7,
    16.8-17.07 m). There is no `[MOD jp_handling]` line, and every row is
    `mode=us`.
  - The title, mod off (`m5/shots/off2` at d5e479c, `off3` at d56851a):
    frames 118 and 122 match the stock baseline `attract1` pixel for
    pixel. The title, mod on: `m5/shots/on2` (the final font; `on2a` is
    the first retake) and `on2/logo-crop.png`. The log says the title
    call is cut only with the mod on.
  - Metal on the Mac (d56851a + b16e96a9, headless, silent;
    `notes/am-jp-handling/mac-m5.sh`, `fb_dump` at the flips of the PC's
    frames 110-122, `m5/shots/metal-on`, `metal-off`). With the mod on,
    the logo is the D3D11 one: flip 7081 against the PC's frame 118
    differs in 31 pixels, all within 2%. With the mod off, the frames
    are stock: 30 pixels differ from `attract1`, all within 2%, the same
    backend rounding as the mod on. The log has `[MOD] 1 host image, 1
    file filter` and the cut. The Metal mod-off straight: 3.67 s, 100 m
    in 5.02 s at 123.6, 133.6 at the brakes, 16.9 m (earlier Metal
    runs: 3.63, 4.98, 133.6, 16.96-17.07; one frame later to 100 km/h).
    There is no `[MOD jp_handling]` line, and every row is `mode=us`.
- **The tracker item: the nine Xbox-only cars' top speed** (a player report: the
  Viper, stock, tops out near 237 km/h in 4th with the mod on against 300
  in 5th with it off, on the recording at the U.S. disc's first course).
  Suzuka laps (`am_drive.py lap`, two laps, lap-lat 18) on the PC (native
  Windows D3D11), the mod on; `notes/ITEM/`, runs in `runs/ITEM/`.
  Top speed (km/h), lap 2:

  | Drivetrain of the nine | Viper (car 450) | Corvette (391) |
  |---|---|---|
  | main 239fc77: JP R4, Xbox R8 under JP's step (the mix) | 257.8, 122.0 s | 244.1, 123.8 s |
  | JP R4 and R8 (D9.1 as first written) | 230.0, 140.2 s | 220.2, 126.8 s |
  | JP R4, Xbox R8 and step | 223.2, 127.8 s | 209.4, 131.1 s |
  | Xbox R4, the mix's R8 | 312.1, 111.6 s | |
  | **Xbox R4, R8 and step (this design)** | **264.3, 116.9 s** | **258.8, 118.7 s** |

  The cap: on the mix at 157 km/h the Viper's engine gives 1013 at the
  rear, the cap is 0.6 x 1048 grip, and 704 reaches the road; mod off it
  gets 1158 to 1435 at those speeds. The mix's Viper turns 17.9 rpm per
  km/h in 4th (the Xbox formula at radius 0.4572, final gear efficiency
  1.0), JP's routine 22.7, the Xbox drivetrain 26.6 and mod off 28.6
  (the engine ahead of the wheels).
  It shifts 1-2 at 114 km/h (mod off 76) and would reach 6th only at
  about 394 km/h. With the Xbox drivetrain it shifts at 88, 123, 156, 196
  and 256 km/h and reaches 6th. The DC5 (a JP car) is unchanged: 184.1
  km/h, shifts at 55/84/117/146/181, as on PCSX2's JP disc (184.0). The
  mod-off runs are no reference for these cars: the driver spins them on
  the U.S. handling (Viper 252.7, Corvette 149.0, lap 1 unfinished).
  `scripts/test_jp_car_ids.py` checks that the nine are the structs only
  ids past 330 reach in the Xbox's table, that the setting parses with
  `xbox` the default, and that each value picks its R4, R8 and step.
  The setting's runs, one Viper lap test per value on the final build
  (top speed, lap 2, the 1-2 shift): `xbox` 264.3 km/h in 6th, 116.6 s,
  88; `xbox_traction` 311.7 in 5th, 111.5 s, 125; `jp_engine` 230.0,
  124.4 s, 86; `xbox_engine` 223.3, 127.7 s, 77. Each matches its
  variant's run above (`jp_engine`'s first lap test had an off, 140.2 s).
  The DC5 on the same build: 184.1, 135.6 s, shifts 55/84/117/146/181.
  No run logs "out of range". The first JP race logs `race start:
  Xbox-only cars: <value>`, and so does each race after a change.
- **Stock check**: with the mod off, the telemetry and the frames of the
  same runs match main's build on the same toolkit. For M1 the check
  made is the U.S. disc's: with the mod off the straight matches it
  (above). No same-run comparison against main's build has been made yet
  (the 14 hook slots and their `no_st0` change the generated code with
  the mod on or off; no caller reads st0 after a root, so stock should
  be unchanged); it is task 6.2's, before the merge to main.

Runs and captures go to the PC's scratch dir,
never to the Mac.

## D11. Gates

- Toolkit (v12 hook registers): the Mac build, `tests/posix_ctest.sh` (0
  FAIL) with the new ctest, `sh notes/build-all.sh` with
  `TOOLKIT=<worktree>`, review; it merges before the game's branch
  uses it.
- Game: the Windows build on the PC, the Mac build, `uv run pytest
  scripts`, `uv run ruff check . && uv run ruff format --check .`; the stock
  check (D10) on D3D11 and Metal; the goldens once the game has any, mod
  off; the A/B of D10 for each milestone that changes handling; review
  per merge.

## D12. Risks

- **The map** (D3) is derived. A wrong root makes the mod replace the wrong
  routine. Task 1.1 proves each one before porting.
- **The struct map** (D6) misses a field the JP code keeps that US moved or
  dropped, or places one wrongly. The test of D6 catches a missing offset,
  not a wrong one, and so do the unit vectors: their harness writes the
  state through `JPX()` and the port reads through the same `JPX()`, so a
  wrong entry moves both sides together. A wrong one is caught only by
  checking each field a port reads or writes against the lifted Xbox
  routine that touches the same field (its loads and stores). Each port
  records that check in its task. R3's (task 2.4): every field against
  the Xbox `friction_circle_control` (sub_000CB6F0: 0x5F1, 0x6F1, 0x71A,
  0x89C, 0x614/0x62C/0x644/0x65C, the course byte 0x918DA0+0xC2, the
  surfaces 0x32C6A0), all correct (the M1 review). R6's (task 4.1):
  against the Xbox `steering_func`, `get_max_steer_deg` and
  `steering_effect_func` (sub_000D0BD0, sub_000CB0A0, sub_000CAFA0):
  0x6F1, 0x71A, 0x6F0, 0x6D4, 0x60C, 0x624, 0x4B8, 0x4BC, 0x228, 0x17C,
  0x128, 0x270, 0x274, 0x614, 0x62C (JP 0x6E1, 0x70A, 0x6E0, 0x6C4,
  0x5FC, 0x614, the same, 0x604, 0x61C), all as the map gives them; the
  velocity's z (0x288) is per second there (D6) and the port divides it
  by 60; `sat_control`'s 0x230, 0x16C and 0x164 are R5's and R10's.
  R10's (task 5.6): against the Xbox `get_weight_move`,
  `get_koubai_weight`, `suspension_control` and `get_suspension_friction`
  (sub_000D35F0, sub_000CB650, sub_000D1820, sub_000CD1F0): 0x6F0, 0x80
  (the argument), 0x158, 0x15C, 0x1D0, 0x1D4, 0x20C, 0x16C, 0x170, 0x200,
  0x164, 0x168, 0x1E4, 0x1E8, 0x180, 0x184, 0x1F8, 0x1FC, 0x6C, and
  car_info +0x13 (JP 0x6E0 for the slot, the rest the same), all as the
  map gives them.
- **Feel vs numbers**: PCSX2 timing and the EE's rounding differ from the
  port. The A/B tolerances are on telemetry, not on bits.
- **Inlined callers**: MSVC may have inlined a root into a caller in a
  place the US MIPS does not show (`get_friction_circle` is called from
  `accel`, `car_move_net1` and `player_replay` on the US disc). Task 1.1
  lists every caller in the Xbox code.
- **Saves**: the JP records file must never touch the stock save.
- **Scope creep**: AI and system link are the open-ended parts; they are
  last (milestone 4) and each is behind its own decision.

## D13. Auto Modellista: International (M5, the user 2026-12-03)

With the mod on, the build carries both models (U.S. Tuned in the Xbox
data, the JP handling in the mod), so the game says so: its name becomes
"Auto Modellista: International" wherever it shows it, and the "U.S.
tuned" call and text at the title go. With the mod off nothing changes:
the stock U.S. game. No separate switch: the branding follows the mod's
own state (on, whatever mode a race then picks; a link race that runs
stock, D9.4, leaves it on).

Rules (the user's): nothing from the JP disc beyond the bundled tuning
tables; no audio added, bundled or player-supplied; every image or text
is made at run time from the player's own Xbox files or drawn by us; no
edit of generated code (mod API only); the rest of the Xbox intro stays.

### Where the game says "U.S.-tuned" (survey, PC run m5/attract1)

The boot (Capcom, warning, ESRB, Sofdec and ADX logos), the opening
movie, the title, the attract demo, then the menus (main, car select,
rules, race, pause) on the nav pad. Found:

| # | What | Where it lives | Verdict |
|---|---|---|---|
| 1 | The title logo: "U.S.-tuned" in gold on an arc above the red "a" | A texture: `demo01_xu.bin` pictures 3 (top left) and 0 (top right), P8 256x256 tiles; pack hashes `53177A294C58F76E`, `35938B531A3FC5B3` (the same pictures in `demo01_xj`/`_xp`) | Done (7.2): a host image |
| 2 | A small copy of the logo (about 120x90) in the title's bottom-right tile | `demo01` picture 1, hash `6A73886DACE3A384` | Done with 1; not seen drawn in the screens surveyed |
| 3 | The title call: "Auto Modellista, U.S. tuned!" as the title appears | Audio: `NA_0181.adx` (`afs00.afs` entry 232, 3.9 s, mono 48 kHz; also on the U.S. PS2 disc, not on the JP one), streamed by file reads | Done (7.3): "U.S. tuned" silenced from 1.90 s |
| 4 | The opening movie's last shot: the logo zooms out, "U.S.-tuned" on it | A movie: `opening_j.sfd` (`afs00` 245, the one the runs play), Sofdec MPEG decoded by the game into two 320x448 textures a frame | Follow-up (7.6): a frame's place in the zoom would have to be found per frame |
| 5 | The window's title bar and the in-game menu's header: "Auto Modellista" | Code: `xbox_HostWindowSetTitle` in `src/main.c` | Done (7.4) |
| 6 | The Mods page row "Handling: JP original" and its help | Code: the mod's descriptor | Done (7.4): the help names the branding |
| 7 | Menu labels, the car and tuning select, the records screen: no "U.S." text; a "JP" tag beside JP records or on the tuning select would be new text | Text the game draws at run time from its glyph cache (`cleB1020.bin`), menu art TIM2s, the menu code (not mapped) | Follow-up (7.6) |
| 8 | The XBE certificate name ("auto modellista") and the dashboard art (`titleimage.xbx`, `saveimage.xbx`) | The XBE and two dashboard images; the recomp never shows them in play, and the certificate names the saves | Left as they are: changing them changes the save's title name |
| 9 | "PRESS START", the copyright line and the TM | The same title tiles | Left: stock text, and legal |

### The title logo (1, 2)

A host image (toolkit `nv2a_host_image.h`) answers the upload
of each logo tile while the mod is on: the tile as the game made it,
decoded from guest memory, with the arc's text erased and "international"
drawn on the same arc. Nothing is stored: the tile's own pixels are the
base, so the art is the player's.

- Erase: in the band around the arc (centre (255, 200) in the logo's
  512x512 space, radius 122-178, the text's angles plus a margin), a
  pixel whose green rises above the box's blue by 12 or more is text or
  its edge (the gold is (200, 170, 50)-ish, the blue (31, 74, 122), the
  red "a" disc keeps green near the blue's and never counts). It takes
  its row's blue, the median of the band's other pixels on that row.
- Draw: "international", lowercase as the logo's "auto modellista" and
  "tuned", in a stroke font of our own after the logo's lettering
  (`jp_brand.c`), along the same arc, as wide as the old text. The gold
  is the old text's own colour (the most common gold pixel of the tile),
  its edge anti-aliased into the box's blue as the original's is.
- The font (revised after the M5 review): the first one drew every
  stroke with one round pen of 0.36 x-height, so the three bars of "a"
  and "e" (centres 0.29-0.35 apart) closed their counters and the word
  read "internotionol" (m5/shots/on1). The stock "U.S.-tuned" (m5/off2,
  frame 118, beside the retakes) has an x-height of about 23 layout px,
  stems of about 9 and bars of about 6, slanted about 11 degrees, with
  square-cut ends and rounded outer corners. The font follows it: stems
  heavier than bars (an elliptical pen: 0.36 and 0.22 x-height), free
  ends cut square, slant 0.20, letters 1.0 x-height wide with 0.12
  between them. Thirteen letters must fit where the old text has ten
  glyphs, so the x-height is 21, not 23: the word then spans about 104
  degrees of the 108 the erase clears. A first retake at x-height 19
  with stems of 0.29 (m5/shots/on2a) read correctly but looked light
  beside the original. The counters are 0.17 x-height in "a" and 0.21 in
  "e", whose bar sits low at 0.46: 3.6 and 4.4 texels at render scale 1.
  `scripts/c/jp_brand_check.c` lays the word flat at scales 1-4 and
  requires 15 pieces of ink (no two letters touching) and exactly four
  open counters, each at least 2 texels each way per scale step. The
  first font fails this check. The small copy (k 0.357, an x-height of 7.5
  texels at scale 1) is not held to the check: no surveyed screen draws it.
- Scale: the answer is made at the render scale (render.scale 1..4), the
  tile's pixels bilinear and the letters drawn at that size, so they
  stay sharp. A texture pack's entry for these tiles is then not used
  while the mod is on (the host image comes first).
- The small logo (2) gets the same edit, scaled to its box.
- Metal and D3D11 only (where host images exist); the CPU rasteriser and
  GLES show the stock tile, announced once and a follow-up in TASKS.

### The title call (3)

`NA_0181.adx` says "Auto Modellista" (0-1.85 s), then "U.S. tuned"
(2.0-3.1 s), checked with a speech recogniser on the decoded clip and on
cuts of it (`runs/am-jp-handling/m5/voice/`). The game streams it from
`afs00.afs` at 0x1A382800 (51200 bytes, then 16 KB and 10 KB reads). A
file-read filter on `afs00.afs` (mod API v13) zeroes the clip's ADX
frames from frame 2850 (sample 91200, 1.90 s, in the gap: RMS under 350
against 15000 in the words) to its last one: a zero frame has a zero
scale, so the decoder's output decays from the gap's near-silence to
nothing. The header (offset, the 16 bytes up to the sample count) must
match before any byte is touched; another dump's clip is left alone
with one log line. What is left: "Auto Modellista!", the music unchanged.
Whether the whole clip should go instead is the user's call; cutting
only the two words keeps the rest of the intro as it was.

### The name (5, 6)

With the mod on, the window title and the in-game menu's header read
"Auto Modellista: International" (set at the mod's first frame, since
`main.c` names the window after the mods init, and at each switch);
off, "Auto Modellista". The mod's help on the Mods page says what the
branding changes.

### Toolkit: mod API v13 (branch am-jp-toolkit)

Two entries, both generic and both following the mod's state as hooks
do:

- `host_image(m, hashes, n, fn, user)`: fn answers the host image of a
  texture whose pack hash is listed, given its stock texels (A8R8G8B8,
  decoded from guest memory) and the render scale. The toolkit adds its
  provider while the mod is on and removes it when the mod goes off (at
  the next flip, on the walker, as `nv2a_host_image.h` requires), so a
  mod that is off costs nothing and every texture uploads stock; each
  switch re-uploads the cached textures (the pack generation).
- `file_read(m, path, fn, user)`: fn sees the bytes of each read of a
  guest file whose path ends with `path` (host files; the RAM file
  system is not filtered), with the file offset of the first byte, on
  the reading thread inside the read, and may change them. Off, no
  callback runs and reads are stock.

The game's mod checks the API version: before 13 the branding is
skipped with one line and the handling works as before. A v13 toolkit
that refuses either entry (its slots full) is treated the same way: one
line, the U.S. logo and call, and the mod runs on (the M5 review: a
refusal used to fail the mod's init, handling included). The logo's
image answers nothing unless both entries were taken, so a refused
file read never leaves a half-branded title.
