# Wheel force feedback: car state and the PS2 GT Force reference

The tracker item, the spike for the steering wheel epic the tracker item (direct
steering, the tracker item the force feedback mod). It is written so the AM mods can
be built and checked without a physical wheel. A tester with a real wheel
tunes the feel later.

Sources:
- the Xbox `default.xbe` disassembly (`analysis/disasm/asm/text.asm`, from
  `automodellista analyze`);
- the player's own PS2 executables, read with their symbol tables: JP
  `SLPM_651.24` and U.S. `SLUS_206.42` (the jp_handling work's inputs);
- runs of the Windows build with `RECOMP_TRACE=wheel_tel` ("Confirmed on a
  run" below).

No PS2 or Xbox code is copied here. The force model is written as
equations, with the constants the routines use. The per-surface tables
stay in the game: the mod reads them from guest memory at run time.

Offsets are into the Xbox player struct. Its address is
`player_work[slot]` (`0x911C60`, a u32 per slot; slot 0 is the human
player's car). The JP and U.S. offsets are the same from 0x100 to 0x4B8
(`src/jp_handling/jp_player_map.h` maps the rest).

## Address table (Xbox, U.S. Tuned code)

### Steering

| What | Where | Type, units | Notes |
|---|---|---|---|
| Steering input | input `+0x30` (input = `*(player+0x6D4)` = `0x911F20 + slot*0x8C`, set by sub_000C27E0) | s16, -127..127 | A wheel's position, or the stick's x. steering_func `0xD0BD0` reads it. The device (4 = wheel) is in a second struct, the raw pad at `0x8D2960 + slot*0x8C`, `+0x02`, which ps2LgCheck `0xACCE0` tests. (Corrected in the tracker item: an earlier version put both in one struct.) |
| Steer angle, front left / front right | `+0x60C`, `+0x624` | f32, degrees, + left | Written by steering_func `0xD0BD0` after the stick curve, the lock clamp and the surface shake. This is "the steering value after the stick curve". The JP handling mod writes the same two fields (JP `0x5FC` and `0x614`, `jp_steer.c` `jp_steering`). |
| Steering lock | `+0x1F0` | f32, degrees | This frame's lock (by speed). The Xbox steering_func still stores it. The U.S. PS2 build stored it for `gt_force_control`, and nothing on the Xbox reads it. |
| Drawn wheel angle | `+0x4BC` | f32, degrees | Display only. |

The game has no float "steer input -1..1" field of its own. The steer
angle over the lock (`+0x60C / +0x1F0`) is the normalised steering after the
curve.

### Speed, engine, pedals

| What | Where | Type, units |
|---|---|---|
| Speed | `+0x17C` | f32, km/h (always >= 0) |
| Velocity in the car's frame | `+0x280`, `+0x284`, `+0x288` | f32 x, y, z; the Xbox keeps them per second |
| Engine rpm, rev limit | `+0x150`, `+0x1E0` | f32 rpm |
| Gear | `+0x120` | u8 |
| Throttle, brake | `+0x12A`, `+0x12B` | u8 0..127, s8 0..127 |

### Tyres (per axle: AM's model is a two-axle "bicycle")

| What | Front | Rear | Type, units |
|---|---|---|---|
| Slip angle | `+0x230` | `+0x234` | f32, radians (get_slip_deg_func: the body slip plus the yaw's sweep at the axle, the front less the steer) |
| Axle load | `+0x16C` | `+0x170` | f32 (game units; `+0x164` is the front's static load, so `+0x16C/+0x164` is the load ratio) |
| Grip (friction circle) | `+0x1AC` | `+0x1B0` | f32 |
| Side force limit, after traction | `+0x248` | `+0x24C` | f32 |
| Side force | `+0x1BC` | `+0x1C0` | f32 |
| Cornering force, lateral, body frame | `+0x1A4` | `+0x1A8` | f32 |
| Body slip angle | `+0x254` | | f32, radians |
| Yaw rate | `+0x23C` | | f32, rad/s |

The game has no per-wheel slip or per-wheel load. A model that wants them
splits the axle values.

### Wheels and surfaces (per wheel, i = 0..3)

The wheel block is `+0x600 + 0x18*i`. Wheels 0 and 1 are the front axle
(they carry the steer angle). Wheels 2 and 3 are the rear.

| What | Where | Type | Notes |
|---|---|---|---|
| Surface under the wheel | `+0x614 + 0x18*i` | u32, the course's surface row | Set by get_all_tire_ground_type `0xD0F70` (get_tire_ground_type `0xCBAD0`, `& 0x3F`). |
| Contact | `+0x124 + i` | u8 | 1 while the tyre is at or below the ground under it, 0 in the air. car_move sets all four to 1 first, then get_tire_ground_type clears a wheel that is above its ground. **Airborne = all four 0.** |
| Distance since the last bump | `+0x270 + 4*i` | f32 | set_ground_efect_y `0xD2410` adds the distance rolled. At the surface row's spacing it fires a bump, the ground rumble and the steering shake, then restarts. It is 0 again when the surface changes. |
| Bump height | `+0x260 + 4*i` | f32 | The row's height times a random tenth. |

Surface rows: `stgae_material_data` at `0x32C698`, 16 bytes per course,
indexed by the course byte (race state `+0xC2`). In a row:
- `+0x08` points to the ground rows, 40 bytes each, indexed by the surface;
- `+0x0C` points to the wall rows, 16 bytes each.

Ground row fields:
- `+0x04`: the bump spacing;
- `+0x08`: the bump height;
- `+0x0C`: the steering shake;
- `+0x10`: the rumble level (0 means no rumble);
- `+0x14`: the rumble frames;
- `+0x18`: the grip;
- `+0x1C`: the rolling resistance.

Wall row fields: `+0x04` the rumble level (in the high nibble on the Xbox),
`+0x08` the rumble frames. Read these at run time; they are game data.

### Contacts and the game's own rumble request

| What | Where | Type | Notes |
|---|---|---|---|
| Rumble request | `+0x214` | u32: `0x80` set while one runs; bits 4-6 the wall level (0..7), bits 0-2 the other level (0..7) | The four sources below write it. A new request replaces the old one only when its level is at least the current `& 0x7F`. |
| Rumble frames left | `+0x218` | u32 | player_vibration_control `0xCF520` counts it down each frame. At 0 it clears `+0x214`. |
| Car to car contact | `+0x14E` | u8 flag | This frame. |
| Car contact size | `+0x4AC` | f32 | > 1 makes a rumble. 60 and up is the maximum. |
| Wall contact | none persistent | | set_car_matrix `0xD31F0` calls wall_hit_adjust2 `0xD2520`. On a hit (al != 0) it calls wall_hit_vibration `0xCF600`, with eax = the wall row and the impact cosine as cdecl arg 0. The only trace left in the struct is the wall nibble of `+0x214`, plus the speed drop. |

The rumble sources (all are called from car_move `0xD5380`, player in esi or edi):
- **wall_hit_vibration** `0xCF600`: no rumble at 5 km/h or below. The
  level is the wall row's. It is scaled by the impact cosine `|c|`: full
  when `|c| >= cos 18 deg`, about 3/4 from `cos 54 deg` to there, and 1/2
  below that. At 100 km/h or below it is also scaled by `(speed-5)/95`.
  The result goes into bits 4-6, keeping the low nibble. The frames come
  from the wall row.
- **ground_hit_vibration** `0xCF730` (at each bump of each wheel): the
  ground row's level. Below 200 km/h it is `trunc(speed*level/200)+1`. The
  frames come from the ground row.
- **rpm_vibration** `0xCF7C0` (rpm_control): the bin is
  `(rpm-800)/((limit-800)/8)`. From the upper half of the range up, it
  makes a level-1 pulse of 1 frame every 16, 12, 8, 4 or 1 frames (tables
  at `0x388894` and `0x3888A4`).
- **car_hit_vibration** `0xCF850`: when `+0x14E` is set and the size
  `m = +0x4AC` is above 1, the level is `trunc(7*(m-1)/59)` (7 from 60
  up), for 10 frames.

player_vibration_control `0xCF520` sends the request to the pad through
vibration_req `0xE5FA0`, as cdecl (port, `+0x214`, `+0x218`). It does not
send it when the slot's pad has the wheel bit (pad `+0x34 & 0x4000`). On
the PS2 that bit sent the force to the GT Force instead. On the Xbox the
GT Force call is gone (see below). flPADShockSet `0x123160` turns the
request into one motor speed for both XInput motors:
- the base is `0x4000`, or `0x2000` when the low level is set;
- add `T[low]` and `T[wall]`, with `T` at `0x39E5A8` (8 u16, 0..49152);
- hold the sum to 65535.

### Race and pause state

| What | Where | Notes |
|---|---|---|
| A human drives | `+0x6F1 == 0 && +0x71A == 0` | The computer's driver and the replay set them. Every PS2 force routine and the pedals mod test the same two. |
| Slot, port | `+0x6F0` (s8 slot), `0x4191D8 + slot` (u8 port, 0xFF none) | |
| Race state | `*(u32*)0x918DA0` (= `0x9120E0`) | `+0x3A` the race kind (3 = system link), `+0x43` the key-config mode (1 and 5 are the race modes; 3 also sends rumble), `+0xC2` the course. |
| Pause menu | race state `+0x43` (the key-config mode) | 1 while racing (from the countdown), 0 in the pause menu and back to 1 on continue (run ol1: Start at f13020 gave 0 from f13022, continue at f13200 gave 1 from f13216). It is 0 in every menu outside a race too. |
| Race phase | race state `+0x02` | 1 in the menus, 2 from the race's load on (f10832 in both runs). |
| Hold | u8 `0x899BE8` | **Not** the pause menu: it stayed 0 through it. sub_000F2050 sets it and pauses the sound channels, and sub_000F20A0 clears it and resumes them. While it is set, vibration_req sends no new rumble. Most likely the pause the console makes when a controller is pulled. Treat non-zero as paused. |

See "Confirmed on a run" for which of these a run showed and which are read
from code only.

## What the Xbox build kept of the PS2 force feedback

The PS2 releases drive a Logitech GT Force through Logitech's PS2 library
(`lgDev*`), wrapped by the game's `ps2Lg*` functions. car_move calls
`gt_force_control` every frame, after `car_hit_vibration` and before
`player_vibration_control`.

On the Xbox, car_move calls `car_hit_vibration` (`0xCF850`) and then
`0xCF520`. `0xCF520` is the rumble half only: player_vibration_control,
with the GT Force half removed. So the spring and the effect calls are
gone, and the per-car inputs they read are still all there. The lock
(`+0x1F0`) and the front slip (`+0x230`) are written every frame, and the
rumble request keeps its PS2 meaning. The mod can rebuild the PS2 forces
from guest memory alone.

### The device layer (both PS2 builds)

- **Spring**: `ps2LgSetSpring(port, centre, k)` holds `centre` to
  -254..254 and `k` to 0..255, and keeps them for the update.
  `ps2LgUSBCheck`, once a frame per wheel (reads and updates alternate),
  sends a condition effect of type 7 (spring): infinite duration, this
  centre, a dead band of 5, both coefficients `k`, both saturations 255.
- **Effect**: `ps2LgSetEffect(port, level & 7, on)`. While `on` (the
  request's frames left, as a byte) is non-zero, a periodic effect runs:
  type 3, a sine, infinite duration, magnitude `16*(level+1) - 1` of 127,
  plus two fixed parameters (90 and 70; most likely the period in ms and a
  phase or offset, which the lgDev struct layout would settle). A change of
  level restarts it. `on` = 0 stops it.
- **Constant**: `ps2LgSetConstant` is used only by `ps2LgUSBCheck` itself,
  as a wiggle when a wheel connects: 75 frames one way, 15 frames, then the
  same the other way, then the spring at the centre with k = 127. No
  gameplay event uses a constant force.
- **Pause**: ACRMain calls `ps2LgPause`. While paused, `ps2LgUSBCheck` sends
  nothing, so the device keeps its last spring and effect.
- **Calibration**: `CS_GT_Config` has 8 bytes per port: s16 left limit,
  s16 right limit, s16 centre (`gtforce_calibration_main`). The options
  byte `CS_Option_Work+0x13` turns the dynamic spring on. Off, the wheel
  only gets the plain centre spring (k = 127). A per-port key-config byte
  (`CS_GT_Vibration_ok_check`) turns the effects on.

### When the forces apply (both builds)

All of these must hold:
- a human drives: `+0x6E1/+0x6F1 == 0` and `+0x70A/+0x71A == 0`;
- the slot has a GT Force (`ps2LgCheck`);
- the slot's pad has the wheel bit.

In a system link race only the local car counts (port 0). Otherwise the
wheel gets the plain centre spring and no effect. The effect also needs
the key-config mode `== 1` (a race).

### JP spring (SLPM-65124 `gt_force_control`)

JP centres the wheel on its own position and stiffens it with speed. It
reads none of the tyre state:

```
v  = clamp(speed_kmh - 60, 0, 140)
d  = wheel_raw - trunc(0.6 * cal_centre)        // the GT Force's position, about +-127
if |d| < 30:   s = 0
elif d < 0:    s = (64 * (d + 30) / 97 - 63) / 127     // -1 .. -0.496
else:          s = (63 + 64 * (d - 30) / 97) / 127     // 0.496 .. 1
k      = 127 + 80 * |s| + (5/7) * v                    // 127 .. 307, the device holds it to 255
centre = cal_centre - 200 * s
spring(centre, k)          // with the option off: spring(cal_centre, 127)
```

So:
- inside a band of +-30 from the centre, the spring is centred with k =
  127 plus the speed term;
- past the band, the spring's centre jumps about 100 units to the far side
  and moves on to 200, so the pull back gets stronger the further the
  wheel is turned;
- from 60 to 200 km/h, k gains up to 100.

There is no self-aligning torque. The JP handling's `sat_control` writes
`+0x238`, which nothing reads.

### U.S. spring (SLUS-20642 `gt_force_control`; Xbox = U.S. code)

The U.S. retune replaced the JP spring with one from the tyres:

```
slip  = degrees(front_slip_angle)         // +0x230
a     = steer_deg + slip                   // +0x60C: where the front tyres travel
a     = clamp(a, -lock, lock)              // +0x1F0
if |a| <= 12:        centre_off = 0;   k = 100
elif |slip| > 40:    centre_off = (a > 0 ? 255 : -255);   k = 127
else:
    centre_off = -trunc(a * 255 / lock)
    k = (|slip| <= 20) ? 100 + 7.75*|slip|          // 100 -> 255 at 20 deg
                       : 255 - 7.75*(|slip| - 20)   // back to 100 at 40 deg
centre = clamp(cal_centre + centre_off, cal_left + 1, cal_right - 1)
spring(centre, k)          // with the option off: spring(cal_centre, 127)
```

The spring centres the wheel on the direction the front tyres travel (the
steer plus their slip):
- within 12 degrees of straight it stays a soft centring (100);
- the centring stiffens with front slip, up to 20 degrees, and fades by 40:
  the "light wheel" of a front-end slide;
- past 40 degrees of slip it pins to the stop at 127. Note the sign
  there: in the slide branch the centre goes the same way as `a`, where
  the proportional branch negates it. That is the routine as written,
  checked in the SLUS-20642 disassembly (2026-12-08, review):
  at 0x251924 `a <= 0` branches with `s0 = -255` in the delay slot
  (0x251938), and `a > 0` falls to `b` with `s0 = +255` in its delay slot
  (0x251940); the proportional branch at 0x251950 does `negu`. On the GT
  Force's 200 degrees that was a nudge; on a 900 degree rim with a
  hardware spring it yanks the rim to a lock as the car spins. So the
  mod's `us` spring keeps the plain centring (0, 100) past 40 degrees,
  and `us_ps2` keeps the branch as written.

Sign: the routine negates the angle, so centre_off has the opposite sign
of `a`. Whether positive GT Force units are right or left was not
checkable without a wheel. Check it on the first real-wheel test: at a
steady left turn the wheel must pull back toward the centre, not further
in.

### Effects (both builds, and the Xbox rumble)

```
req    = +0x214;  frames = +0x218
on     = (req & 0x80) && frames > 0
level  = max((req >> 4) & 7, req & 7)    // the PS2 sends req & 7; on the Xbox the wall level sits in bits 4-6
sine(magnitude = (16*level + 15)/127, period about 90 ms) while on
```

The game makes the request: walls, ground bumps, the rev limiter and car
hits, by the rules in "Contacts and the game's own rumble request". A mod
only has to read `+0x214` and `+0x218` each frame. It does not have to
recompute them.

## Force model for the AM mod

This is a reimplementation plan, not a port. Run it once a frame for
`player_work[0]`, after car_move. An `on_frame` callback is enough: every
input is a field that holds until the next car_move, so no new hook slot
and no regeneration are needed. Forces are on only when all of these hold:
- `+0x6F1 == 0 && +0x71A == 0` (a human drives);
- the race state's mode (`+0x43`) is 1, 3 or 5 (0 is the pause menu);
- `*(u8*)0x899BE8 == 0` (not held);
- the slot's port has a bound wheel.

When they do not hold (menus, replay, pause), ease to the plain centre
spring over a few frames and stop the effects. Do not freeze the device
the way the PS2 did.

1. **Centring spring**: by default the U.S. spring above, since the Xbox
   runs U.S. physics. With the JP handling mod on, offer the JP spring
   (the host knows the wheel's position: the tracker item's input). Map to the
   toolkit's normalised API: `centre = centre_units / 254` from
   the player's calibrated centre, `k = k_units / 255`. Scale both by a
   user strength setting.
2. **Periodic effects**: from the rumble request, as above. The
   magnitude is `(16*level+15)/127` times a user "road effects" setting.
   Keep the wall level apart from the rest (bits 4-6 and bits 0-2): give a
   wall hit a short constant jolt instead of the sine, if the tester
   prefers it. That is an extension: the PS2 used the same sine for
   everything.
3. **Extensions the PS2 did not have** (each a setting, off at first):
   - airborne (`+0x124..0x127` all 0): drop k to about 20%, since the
     wheels unload;
   - surface texture: a small damper, or a sine scaled by the surface row's
     shake (`+0x0C`) while the front wheels are on it;
   - car hits: a constant force pulse with the size of `+0x4AC`, signed by
     the side of the contact. The side needs the other car's position.
     This is not mapped yet.
4. **Limits**: clamp the total to 0..1. Rate-limit centre changes, since
   the U.S. spring jumps at the 12 and 40 degree edges. Stop everything
   on focus loss and on exit.

## The harness (no wheel needed)

- `RECOMP_TRACE=wheel_tel` logs one `[WHEEL_TEL]` line a guest frame with
  every field above (`src/wheel_tel.c`). It is a diagnostic mod: only in
  the table with the trace, with no settings and no hooks.
- `scripts/am_wheel_lap.pad` is an open-loop drive. It goes from boot to
  the Time Attack grid (Suzuka, Integra DC5, AT; the HDD must hold a save),
  then:
  - a straight;
  - a half-lock left turn;
  - full right lock through the run-off into the wall;
  - the brakes;
  - a pause and continue;
  - stick flicks at speed.

  The presses are flip-timed, so they land at the same flips every run.
- `scripts/am_wheel_race.pad` is the same idea in a single race against
  7 computer cars (the route from runs; Dodge Viper). It gives
  the car hits: throttle into the pack, then a wide line into the first
  corner's run-off and wall.
- `scripts/am_drive.py log --test lap --line line-us.csv` is the
  closed-loop lap. It drives the whole course from `[JP_TEL]`. Run it with
  `RECOMP_TRACE=jp_tel,wheel_tel` and both telemetries come from one log.
- `scripts/am_wheel_tel.py`:
  - `csv LOG --out X.csv`: one row a frame;
  - `summary X.csv`: speed and slip ranges, wheel-frames per surface
    row, airborne frames, car hits, every rumble request with its wall and
    other levels;
  - `model X.csv --out Y.csv`: the reference model's columns per frame
    (`ffb_on`, `us_centre`, `us_k`, `jp_centre`, `jp_k`, `fx_level`,
    `fx_mag`). The FFB mod's unit tests and a later A/B can compare
    against these columns.

On the PC (native Windows, D3D11), the run env is:
- `RECOMP_PB_BACKEND=d3d11 RECOMP_CONFIG=none RECOMP_HOST_PAD=0 RECOMP_KEYBOARD=0 RECOMP_MOUSE=0`
- `RECOMP_MENU=1 RECOMP_TRACE=wheel_tel,jp_tel`
- `RECOMP_HDD_DIR=<a copy of a save HDD> RECOMP_PAD_SCRIPT=@am_wheel_lap.pad`

A PCSX2 force feedback log of the PS2 discs was not taken. The player's
discs and PCSX2 2.8.2 are on the PC from the jp_handling work. PCSX2's
emulated wheel sends its forces to an SDL haptic device, so without a
wheel there is nothing to capture short of patching PCSX2. The model above
comes from the code alone.

## Confirmed on a run

PC, native Windows D3D11, build `wheel/am` 6e18457 (toolkit 38d5f8fa,
gen regenerated), `RECOMP_TRACE=wheel_tel,jp_tel`, a copy of the
jp_handling bench's save HDD. CSVs (private, never published):
`runs/wheel-ffb/ol1.csv` (Time Attack, `am_wheel_lap.pad`) and
`runs/wheel-ffb/race1.csv` (an 8-car race, `am_wheel_race.pad`).

| Field | Seen |
|---|---|
| Speed `+0x17C` | 0 to 104 km/h (Integra, TA) and 219 km/h (Viper), smooth. A wall hit at f12115 (ol1) drops it 104 -> 62 in a frame. |
| Steer `+0x60C/+0x624`, pad `+0x30` | Stick lx = -16000 gives pad x -41 and steer +3.03 deg (left positive) at 70-100 km/h. At rest (below 2 km/h) the steer and the lock are 0. lx = +-14000 gives pad x +-31, inside the Xbox stick's own dead zone of 32, so no steer (race1). The steering shake shows on gravel: the steer jumps 2.66-3.19 deg frame to frame while the pad is still. |
| Lock `+0x1F0` | 32 deg at low speed. |
| Slip `+0x230/+0x234`, body `+0x254` | -0.10 rad in the left turn, -0.85 after the wall hit, up to 2.8 rad in a spin. |
| Loads `+0x16C/+0x170`, cornering force `+0x1A4` | Vary with the turn and the bumps (front load 723 -> 755 after the hit). |
| Surface `+0x614+0x18i` | Row 0 on the road. Row 2 (ol1) and row 3 (race1) in the run-off: the front left wheel changes first (f12102), then the others, as the car crosses the edge. |
| Contact `+0x124+i` | 1 on the road. It flickers per wheel on the run-off bumps and on the inner wheels in a turn. All four 0 only in short blips at speed (17 frames in race1, each 2-4 frames on the downhill after the start). Pre-race frames read 0 because car_move has not run yet. |
| Bump distance `+0x270+4i` | 0 to 0.2 on the gravel, restarting at each bump, with a level-1 ground rumble about every 2-3 frames. |
| Rumble `+0x214/+0x218` | Ground: `0x82` for 3 frames on entering the run-off, then `0x81` x 3 frames per bump. Wall: `0xA2` (wall 2, other 2) for 9 frames at the hit (ol1), `0xB3` in race1. Car: `0x87` for 9 frames at the car hit. The count is 10 and the same frame's countdown takes one. rpm pulses did not show at these revs. |
| Car hit `+0x14E/+0x4AC` | Set for 8 frames from f12095 (race1). The size is 1588 at 104 km/h, so the game's level saturates at 7 (anything over 60). |
| Pause | `+0x43` 1 -> 0 -> 1 around the pause menu. `0x899BE8` stayed 0. |
| Drive flags `+0x6F1/+0x71A` | 0 for the player throughout. Not seen set: no replay was run. |

The closed-loop lap (`am_drive.py --test lap`, Integra, `--lap-lat 20`,
run lap1) ran with the trace. Its driver steers with the d-pad, so the
steer went -30..+32 deg with pad x 0. It left the line in the first S,
about f12270, and spent the rest of the 720 s stuck in the run-off
(surface row 2), so it gives no full lap. Two things to try: the tracker item
recipe (Dodge Viper, `am_drive_nav_dodge.pad`, `--car 450 --lap-lat
18`), or the open-loop pads. Even so, the model over it (`model`) gives
U.S. spring strengths from 100 to 225 and centres from -255 to 0 while
the car slid.

Not confirmed on a run:
- the hold byte's real trigger;
- a replay's drive flags;
- the rpm rumble;
- a system link race;
- airborne over a real jump (Suzuka has none);
- the GT Force spring's sign (it needs a wheel);
- the lgDev periodic parameters (90, 70).
