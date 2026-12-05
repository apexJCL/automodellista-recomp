# Tasks: am-trigger-layout

## 1. Spec
- [x] 1.1 Proposal, design, tasks; the presets and their default
      (design D1, D2).

## 2. The mod
- [x] 2.1 Hook slot 0x000E7360 in game.toml; `analyze` and `recomp`.
- [x] 2.2 `src/triggers_mod.c`: the post hook, the guards, the setting.
- [x] 2.3 The env row (`RECOMP_TRIGGERS`), the config key, main.c's
      table, CMake.

## 3. Docs
- [x] 3.1 playing.md: the controls; env.md: the row; ios.md: the touch
      triggers.

## 4. Checks
- [x] 4.1 Mac build; `uv run pytest scripts`; ruff.
- [x] 4.2 Mac Metal, empty save dir, default on: type C, RT accelerates.
- [x] 4.3 The same with the key off: stock (type A).
- [x] 4.4 A type-A save loaded with the mod on keeps type A.

## Results (am-controls, 2026-12-03; runs/am-controls/, Mac Metal, silent)
- 4.1: Mac build (toolkit 3565d5b7, CLI 966ea14); `uv run pytest scripts`
  28 passed; ruff check and format clean.
- 4.2 `on-fresh2`: `[MOD triggers]` line; kernel_watch 0x918CC0
  0 -> 0x05020800 at boot, records = type C's column for both players;
  RT alone drives the car to 166 km/h. `on-fresh` (older route, A taps on
  the grid put the AT box in R, A being a gear on type C): RT drove it
  backwards at 110 km/h.
- 4.3 `off-fresh2` (RECOMP_TRIGGERS=off, the same route as on-fresh2):
  no mod line, 0x918CC0 0 -> 0x00000800 (type A, both players), RT alone
  leaves the car at 0 km/h in gear 1 for the whole race: stock.
- 4.4 `on-load`: a save made with the key off (type A), key on: the mod
  writes type C at boot (0x05020800), the save's load puts type A back
  (0x00000800, both players' records = type A's column); RT alone leaves
  the car at 0 km/h.
- Review fixes (review): the descriptor's def is 0 and only
  config.default.toml turns the mod on (design D4). Short boot check
  (`runs/am-controls/def-check/`, 45 s, no frame dumps): the shipped
  config gives `mods.triggers.enable=on` and 0x918CC0 0 -> 0x05020800
  (type C); `RECOMP_CONFIG=none` gives `=off` and 0 -> 0x00000800 (type
  A, stock). `uv run pytest scripts` 29 passed; ruff clean; Mac build.
