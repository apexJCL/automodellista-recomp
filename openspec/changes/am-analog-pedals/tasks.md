# Tasks: analog throttle and brake

## 1. Checks
- [x] 1.1 Replays and ghosts: what they record (design D5).
- [x] 1.2 sub_000EC0D0 and system link (design D5).
- [x] 1.3 JP handling hooks (design D5).

## 2. The mod
- [x] 2.1 `src/pedals_curve.h`: the dead zone and the curve (design D4).
- [x] 2.2 `src/pedals_mod.c`: the descriptor (enable, dead_zone, curve), the
  pre and post hooks on accel_function and brake_func (design D1-D3).
- [x] 2.3 game.toml hook slots and no_st0. Regenerate gen/.
- [x] 2.4 env rows (`src/env/recomp_env_game.h`), `docs/env.md`,
  `docs/playing.md`, `packaging/config.default.toml`.
- [x] 2.5 `scripts/test_pedals_curve.py`.

## 3. Verification (Mac, Metal, silent)
- [x] 3.1 Pad scripts at 25%, 50% and 100% throttle: +0x12A and the speed.
  The same for the brake. The fresh save binds accelerate to A and brake to
  X (the mod's chain line: button 0 source 1, button 2 source 3), so the
  scripts press A and X at a depth (`runs/am-pedals/drive_*.txt`). Dead
  zone 8, linear: A at 64/128/255 gives throttle 24/58/127, reaching 98,
  166 and 216 km/h after 15 s from the grid. X at the same depths gives
  brake 24/58/127 (`runs/am-pedals/on{64,128,255}/log.txt`, summary.py).
  At 216 km/h the car meets the first corner's wall, and the game's own
  override sets brake 127 and throttle 0 for the hooked call. The
  overrides survive the hooks.
- [ ] 3.2 A replay of an analog lap matches the lap. Not run end to end.
  The pause menu (continue, retry, display, exit; `runs/am-pedals/pause`)
  has no replay, and the open-loop scripts cannot drive the three laps
  that lead to one. Covered statically instead (design D5): the recorder
  stores the pose and flags, and the mod leaves the flags to the stock
  steps. Open for a closed-loop driver (am_drive.py on the am-jp-handling
  branch) or a hand-played lap.
- [x] 3.3 Mod off: stock behaviour. With A at 128 the game reads a
  press, and the throttle is 127. The car reaches 204.6 km/h at the same
  report where the mod-on full-press run shows 203.5
  (`runs/am-pedals/off128`, `[ENHANCE] mods=none`). AM has no goldens to
  run; the hooks are not called while the mod is off (mod API).

## 4. Review (2026-12-03)
- [x] 4.1 Rebased on AM main c6e7f0d (the tracker item's trigger layout); hook lists
  merged, gen regenerated.
- [x] 4.2 S1: pedals_rate holds the target to the stock steps; digital input
  drives as stock (`scripts/test_pedals_curve.py`).
- [x] 4.3 S2: the key-config mode (1 or 5) and raw-pad bit 0x1000 gates.
- [x] 4.4 S3: type C (RECOMP_TRIGGERS=on, no save), RT bound
  (button 5, source 8). RT at 128 gives throttle 58 and LT at 128 brake 58.
  RT at 40, where the stock bit is off, gives throttle 11 and 52.8 km/h
  after 15 s, and LT at 40 gives brake 11 (`runs/am-pedals/trig{128,40}`).
