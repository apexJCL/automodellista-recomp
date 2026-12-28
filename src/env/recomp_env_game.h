/*
 * recomp_env_game.h - this game's own environment rows, added to the
 * toolkit's table (xboxrecomp src/platform/recomp_env.h, which includes this
 * file when RECOMP_ENV_HAVE_GAME_KEYS is defined; CMakeLists.txt sets it on
 * the recomp_env target). Inventory with meanings: docs/env.md.
 */
#ifndef RECOMP_ENV_GAME_H
#define RECOMP_ENV_GAME_H

/* Toolkit keys this game changes the default of; an explicit variable still
 * wins (recomp_env.h, RECOMP_ENV_GAME_DEFAULTS; =0 is the A/B).
 *
 * GUEST_LOCK and GUEST_SCHED: one guest thread runs guest code at a time, as
 * on the console's one CPU, and that CPU goes by the title's thread
 * priorities. CRI's ADX manager (adxm_*, 0x1AF4F0..0x1AFE10; its lock is
 * sub_001AF4F0, the counterpart of JSRF sub_0013B0A0 and BLiNX 2
 * sub_002ACBA0) keeps its threads apart by priority and SuspendThread alone:
 * the lock raises the caller's priority and resumes a busy thread, the
 * unlock suspends that thread from outside, and sub_001AF590 wakes the
 * "mwidle" thread by raising its priority and resuming it until that thread
 * clears 0x795840. On several host cores the threads run side by side and a
 * suspend from another thread stops nothing (POSIX), so the handshake raced:
 * the boot froze in the lock loop, or after Start at the title the wake gave
 * up after 3,000,000 tries ("1060102: Internal Error:
 * adxm_goto_mwidle_border") and the title's error callback halted the game.
 * The lock alone, FIFO and blind to priority, still hung 3 of 6 headless
 * runs; with guest_sched the guest CPU honours the priority and counts the
 * foreign suspend, and 6 of 6 passed.
 *
 * DISPATCH_GATE: the one-CPU DISPATCH gate, as BLiNX 1, BLiNX 2 and Burnout 3
 * have it. The guest CPU lock leaves DPCs out (the timer thread runs them
 * beside the guest), so without the gate XAPI's USB DPC (sub_002BA3C0, the
 * OHCI done queue; XPP section) walked an endpoint's TD chain while a title
 * thread at DISPATCH_LEVEL cancelled a transfer on it and freed its TDs. The
 * error-retire loop in sub_002B9F67 then followed a chain that never ends:
 * the timer thread spun at 100% of a core, vblanks and DPCs stopped, the
 * game froze at a menu change and the APU replayed its ring (2
 * hangs in about 60 boots on a phone without the gate, none in 24 with it
 * and two cores kept busy). On the console the raise to DISPATCH keeps the
 * DPC out; the gate does that here. */
/* The mods' settings name their env rows, and the mod API refuses a
 * setting whose row is missing (src/hud_mod.c, src/triggers_mod.c,
 * src/pedals_mod.c, src/jp_handling/jp_mod.c, src/wheel_steer_mod.c,
 * src/wheel_ffb_mod.c). */
#define RECOMP_ENV_GAME_KEYS(X) \
    X(HUD, CONFIG, "RECOMP_HUD", NULL, "enhancements: mods.hud.enable, off|on (the HUD at the edges of a wide display.aspect; on by default)") \
    X(TRIGGERS, CONFIG, "RECOMP_TRIGGERS", NULL, "enhancements: mods.triggers.enable, off|on (a new player starts on controller type C, RT accelerates and LT brakes; a save keeps its own; on by default)") \
    X(PEDALS, CONFIG, "RECOMP_PEDALS", NULL, "enhancements: mods.pedals.enable, off|on (a pad's triggers give partial throttle and braking; off by default)") \
    X(PEDALS_DEAD_ZONE, CONFIG, "RECOMP_PEDALS_DEAD_ZONE", NULL, "enhancements: mods.pedals.dead_zone, 0..50 percent of trigger travel before the pedal moves (default 8)") \
    X(PEDALS_CURVE, CONFIG, "RECOMP_PEDALS_CURVE", NULL, "enhancements: mods.pedals.curve, 0.5..3.0, the response exponent (1 linear, the default)") \
    X(PEDALS_TRACE, TRACE, "pedals", NULL, "the pedals mod: each pedal's trigger byte and target, then throttle, brake and speed, one frame in 30") \
    X(AM_JP_HANDLING, CONFIG, "RECOMP_AM_JP_HANDLING", NULL, "enhancements: mods.jp_handling.enable, off|on (the JP release's handling, on its bundled tables; off by default)") \
    X(AM_JP_STICK, CONFIG, "RECOMP_AM_JP_STICK", NULL, "enhancements: mods.jp_handling.stick, ps2|xbox|custom: the left stick's steering in a JP race (ps2, the default: the JP disc's read; xbox: the Xbox game's curve; custom: the PS2's read with the three stick settings)") \
    X(AM_JP_STICK_DEAD_ZONE, CONFIG, "RECOMP_AM_JP_STICK_DEAD_ZONE", NULL, "enhancements: mods.jp_handling.stick_dead_zone, with stick custom: 0..50 percent of the stick's tilt before the wheels turn (default 31, the PS2's)") \
    X(AM_JP_STICK_CURVE, CONFIG, "RECOMP_AM_JP_STICK_CURVE", NULL, "enhancements: mods.jp_handling.stick_curve, with stick custom: 0.5..3.0, the response exponent past the dead zone (1 linear, the default and the PS2's)") \
    X(AM_JP_STICK_FULL_LOCK, CONFIG, "RECOMP_AM_JP_STICK_FULL_LOCK", NULL, "enhancements: mods.jp_handling.stick_full_lock, with stick custom: 50..100 percent of the stick's tilt at which the wheels reach full lock (default 100)") \
    X(AM_JP_XBOX_CARS, CONFIG, "RECOMP_AM_JP_XBOX_CARS", NULL, "enhancements: mods.jp_handling.xbox_cars, xbox|xbox_traction|jp_engine|xbox_engine: the drivetrain of the nine Xbox-only cars in a JP race (xbox, the default: the Xbox traction control, revs and rev limiter; xbox_traction: the Xbox traction control, revs and rev limiter with JP free revving; jp_engine: JP's all; xbox_engine: JP traction control, Xbox revs and rev limiter); read at race start") \
    X(AM_JP_ELF, CONFIG, "RECOMP_AM_JP_ELF", NULL, "enhancements: mods.jp_handling.elf, optional: your own SLPM_651.24, to check the bundled tables against (default jp/SLPM_651.24 in the game's data folder, then in the game files)") \
    X(AM_WHEEL_STEER, CONFIG, "RECOMP_AM_WHEEL_STEER", NULL, "enhancements: mods.wheel_steer.enable, off|on (a bound steering wheel in direct mode steers the car on the game's own wheel path, with no stick dead zone; on by default, nothing without a wheel)") \
    X(AM_WHEEL_STEER_RESPONSE, CONFIG, "RECOMP_AM_WHEEL_STEER_RESPONSE", NULL, "enhancements: mods.wheel_steer.response, game|fixed (game, the default: the rim's travel spans the game's speed-dependent lock, as the Xbox wheel; fixed: a steering ratio)") \
    X(AM_WHEEL_STEER_RATIO, CONFIG, "RECOMP_AM_WHEEL_STEER_RATIO", NULL, "enhancements: mods.wheel_steer.ratio, 5..30, with response fixed: degrees of rim per degree of the front wheels (default 15)") \
    X(AM_WHEEL_STEER_TRACE, TRACE, "wheel_steer", NULL, "the wheel_steer mod: each steered steering_func call, by frame: the wheel's steer and angle, the pad x it set, the lock, the game's angle and the angle written") \
    X(AM_WHEEL_FFB, CONFIG, "RECOMP_AM_WHEEL_FFB", NULL, "enhancements: mods.wheel_ffb.enable, off|on, at start (a force feedback wheel gets the car's forces, the PS2 GT Force's model rebuilt; off: the toolkit's default, the pad rumble on the wheel; on by default, nothing without a wheel)") \
    X(AM_WHEEL_FFB_SPRING, CONFIG, "RECOMP_AM_WHEEL_FFB_SPRING", NULL, "enhancements: mods.wheel_ffb.spring, auto|us|jp|off: the centring spring (auto, the default: jp in a JP handling race, us otherwise)") \
    X(AM_WHEEL_FFB_ALIGNING, CONFIG, "RECOMP_AM_WHEEL_FFB_ALIGNING", NULL, "enhancements: mods.wheel_ffb.aligning, 0..100 percent, the front tyres' self-aligning torque (default 50)") \
    X(AM_WHEEL_FFB_ROAD, CONFIG, "RECOMP_AM_WHEEL_FFB_ROAD", NULL, "enhancements: mods.wheel_ffb.road, 0..100 percent, the game's rumble and the rough surfaces as vibration (default 100)") \
    X(AM_WHEEL_FFB_HITS, CONFIG, "RECOMP_AM_WHEEL_FFB_HITS", NULL, "enhancements: mods.wheel_ffb.hits, 0..100 percent, the jolts of wall and car hits (default 100)") \
    X(AM_WHEEL_FFB_LIGHT, CONFIG, "RECOMP_AM_WHEEL_FFB_LIGHT", NULL, "enhancements: mods.wheel_ffb.lightness, off|on: the wheel goes light in the air and on low-grip surfaces (default on)") \
    X(AM_WHEEL_FFB_TRACE, TRACE, "wheel_ffb", NULL, "the wheel_ffb mod: one [WHEEL_FFB] line a frame per wheel while it sends: the car's inputs (speed, steer, lock, front slip, air, grip, surface) and the frame it sends (force, spring, centre, damper, vibration, jolt), by the [WHEEL_TEL] frame count") \
    X(AM_WHEEL_TEL, TRACE, "wheel_tel", NULL, "the wheel telemetry (src/wheel_tel.c): one [WHEEL_TEL] line a frame with the player's car state for force feedback (speed, steering, slip, loads, surfaces, rumble requests, pause and race bytes); scripts/am_wheel_tel.py makes a CSV of it") \
    X(AM_JP_TEL, TRACE, "jp_tel", NULL, "the jp_handling mod's telemetry: the player's car each frame (both modes; the mod on, or off with the menu enabled), its car_info slot and unlock bits when they change and its struct as it first moves ([JP_TEL] info, unlocks, player hex lines), the roots' calls per car and frame every 600 frames and the grips twice a second (mod on) ([JP_TEL] lines)")

#define RECOMP_ENV_GAME_DEFAULTS(D) \
    D(GUEST_LOCK, "1") \
    D(GUEST_SCHED, "1") \
    D(DISPATCH_GATE, "1")

#endif
