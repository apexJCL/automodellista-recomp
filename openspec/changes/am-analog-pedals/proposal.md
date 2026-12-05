# Proposal: analog throttle and brake from the triggers

## Why

On a pad, Auto Modellista has on/off pedals. The key config turns the
trigger into the accelerate bit (0x10) or the brake bit (0x100) from a
quarter of its travel (XInput 64 of 255). accel_function
(`sub_000D3800`) then ramps the throttle byte player+0x12A by 12 a
frame up to 127. brake_func (`sub_000D13A0`) ramps the brake byte +0x12B by 8. Only a wheel (device type 4) reads the pressure
(notes/am-controls/FINDINGS.md). The physics already scales
linearly with the bytes (`sub_000D5140`, force × throttle/127). The
computer's cars already drive at partial throttle. Players with a modern
pad's analog triggers want partial throttle and braking. The user approved
the feature on 2026-12-03.

## What changes

- A new opt-in mod, `pedals` (`src/pedals_mod.c`), off by default. When on,
  a human pad player's throttle and brake bytes follow the trigger (or any
  analog button bound to accelerate or brake) on the 0..127 scale. The
  value passes through a dead zone and a response curve, which are
  settings.
- Settings: `mods."pedals.enable"` (off|on), `mods."pedals.dead_zone"`
  (percent, 0..50, default 8) and `mods."pedals.curve"` (exponent, 0.5..3.0,
  default 1.0). They have env rows `RECOMP_PEDALS`,
  `RECOMP_PEDALS_DEAD_ZONE` and `RECOMP_PEDALS_CURVE`, and appear on the
  in-game menu's Mods page, which the mod API builds from the descriptor.
- No change when the mod is off: its hooks are not called.

## Not changed

- The layout presets. am-controls owns them.
- Wheels, the computer's cars, and players under autopilot (+0x6F1 or
  +0x71A set) keep the stock code.
- A digital button bound to accelerate or brake (the d-pad, Start)
  keeps the stock ramp.
- Replays and ghosts. They record the car's pose and a few flags, not the
  inputs or +0x12A/+0x12B (design D5), so an analog lap replays as driven.
