# Proposal: Auto Modellista Hor+ HUD fixes

## Why
With `display.aspect = 16:9` and the HUD mod on (am-widescreen), two things
look wrong (the user, 2026-12-02):

1. **The menu frame.** On the main-menu family (main menu, arcade, course
   select, BGM), the blue surround of the TV frame spans guest x -44..684. It
   ends 44 px into each 107 px pad, and the outer 63 px of each edge show the
   stretched backdrop. With the mod off that band is flat grey. With the mod
   on it is white stripes and a gradient. The surround reaches past the 4:3
   columns even with the mod off, so Hor+ boxes it as a 3D batch, not a 2D
   site. Crops: `runs/am-hud-fix/menu-main-43-169on-169off.png`,
   `menu-left-edge-crops.png`, `menu-right-edge-crops.png`.
2. **The speedometer is not right-aligned.** The tachometer, the gear box
   and the LCD box behind the speed digits are a 3D model drawn in screen
   space. Hor+ centres it, so it sits inside the 4:3 columns while the rest of
   the right group (lap count, course map) moves to the right edge. Its speed
   digits, `AT` and `Km/h` are 2D and unlisted, so they stay beside it.
   Crop: `runs/am-hud-fix/gauge-stock-vs-screencam-shift.png` (top).

## What changes
- **Toolkit (shared, table-driven, opt-in):** the HUD table gets a
  `[[projection]]` row. It names a function that writes a projection
  matrix, where the matrix is, and the caller that scopes the row. When the
  HUD layer is active, the layer hooks that function itself and moves the
  matrix's clip-space x by the row's group offset. A screen-space 3D model
  then follows its group the same way the 2D sites do. Nothing changes when
  the layer is off or the table has no such row. There is no mod API change
  and no backend change.
- **Game:** a `[[projection]]` row for the race's screen camera
  (sub_0001C3B0 from the race task), in group `right`. The speed digits site
  (ret 0x00022518) and the `AT` and `Km/h` sites go into group `right`. A
  hook slot for D3DXMatrixPerspectiveFovRH (sub_00183875) goes into
  `game.toml`.
- **Menu frame:** the fix depends on the look the user picks (design D5,
  open question). The tasks list each option.

## Impact
- Toolkit: `src/enhance/hud_anchor.{c,h}`, the table parser, the
  `docs/runtime/config.md` HUD table (new `[[projection]]` and `[[split]]`
  rows; the table stays `version = 1`), and a ctest.
- Game: `config/hud.toml`, `game.toml` `[mods]`, regenerated gen. Opt-in:
  stock behaviour and 4:3 are unchanged.
- Goldens: the game has none yet. The checks are A/B frames at 4:3 and
  16:9 on D3D11 (PC) and Metal (Mac).
