# Change: the modern trigger layout for new players

## Why

A new player's pad accelerates with A and brakes with X: the game's
controller layout type A, the one a fresh save starts with. Every racing
game since has the right trigger on the throttle and the left on the
brake, and Auto Modellista has that layout too: type C in the options'
controller settings (the user found it). The user approved on 2026-12-03
making it the default for new players (findings,
`notes/am-controls/FINDINGS.md`).

The triggers stay on/off: the game turns any trigger value of 64 or more
(a quarter of the travel) into the accelerate or brake button and ramps
the throttle to full in about 0.2 s (accel_function sub_000D3800,
brake_func sub_000D13A0). That is the game's own pad handling, and type C
on the console behaves the same. Gradual pedals are the tracker item's mod.

## What changes

- **The `triggers` mod** (`src/triggers_mod.c`, over the toolkit's mod
  API): when the game fills a fresh player's controls with its defaults
  (sub_000E7360, at boot), the mod puts in type C instead, from the game's
  own preset table. A save loaded after that brings back the layout it
  chose, type A included; nothing else is written.
- **The key** `mods."triggers.enable"` (`off` | `on`), env
  `RECOMP_TRIGGERS`, on the Mods page. Shipped `on`
  (`packaging/config.default.toml`; design D4 says why). Its help says the
  triggers are on/off.
- **A hook slot** for 0x000E7360 (`game.toml` `[mods]`).
- **Docs:** playing.md's controls, env.md's row, ios.md's touch line.

## What does not change

- An existing save's layout: the game restores it on load.
- The wheel's layout (the record's second part) and the third record.
- The game's pad path, the threshold and the throttle ramp.
- The touch controls: the on-screen pad has both triggers, which drive
  the same actions as a pad's.
- With the key off, or a build without the enhancements layer, the boot
  is stock.
