# Change: the original JP handling as an opt-in mode

## Why

Issue #1 asks for the handling of the Japanese PS2 original (SLPM-65124,
2002) as an option beside the U.S. Tuned handling the Xbox release ships,
keeping the Xbox cars and courses. Spike the tracker item settled what that takes:

- The Xbox release is U.S. Tuned. 64 of its 69 per-car structs are
  byte-identical to the US PS2 disc's (SLUS-20642), and so are the global
  tyre, steering and gearing tables (design D1).
- U.S. Tuned rewrote the physics code, not only its tuning: 27 of the 63
  dynamics routines changed, the integrator among them, and JP's
  self-aligning torque is gone (design D2). A table swap over the U.S. Tuned
  code is therefore not the JP handling.

So the JP mode runs ported JP routines in place of their Xbox counterparts,
fed by the JP release's handling tables, bundled with the game (design D7;
first read from the player's own JP executable, bundled since task 5.5).

## What changes

- **A `jp_handling` mod** (`src/jp_handling/`, registered in `src/main.c`):
  C ports of the JP vehicle routines (design D3, D5) that replace the Xbox
  ones through skip hooks (mod API `hook` + `XBOX_MOD_HOOK_MAY_SKIP`) at
  14 hook roots, most of them called from `accel` and `car_move`. It is off by default; while
  it is off no hook skips and no guest byte changes.
- **Hook slots** (`game.toml` `[mods]`): the roots' VAs, with `no_st0` or
  the x87 return where the function returns a float (design D4).
  `config/hook_functions.json` comes from `analyze`.
- **A toolkit change** (mod API v12, in the toolkit worktree off
  `posix-host/portability`): `struct xbox_mod_call` gains the entry values
  of `eax`, `ebx`, `esi`, `edi` and `ebp`. The game's vehicle code passes
  the player in `eax` (MSVC custom conventions), which v11 does not show a
  hook (design D4). Every game gets it; no per-game code.
- **The JP data, bundled** (design D7, D8; the user, 2026-12-03): the JP
  handling tables the ports read and the per-car words of the 60
  `*_status` structs (about 8 KB of tuning numbers) are a checked-in C
  source, `src/jp_handling/jp_bundle.c`, that
  `scripts/am_jp_bundle.py` makes from `SLPM_651.24` (sha256-checked; the
  same file gives the same bytes). A deliberate exception to the
  never-publish-game-data rule for this tuning data only: no code,
  models, textures or audio of the JP disc ship. The player needs only
  the Xbox game. With their own `SLPM_651.24` at
  `mods."jp_handling.elf"` (or where `scripts/am_jp_import.py` copies it),
  the mod checks the bundle against it and logs any difference; never
  required.
- **Settings and docs**: two env rows in `src/env/recomp_env_game.h`
  (`RECOMP_AM_JP_HANDLING`, `RECOMP_AM_JP_ELF`), `docs/env.md`,
  `packaging/config.default.toml` (`mods."jp_handling.enable" = "off"`), a
  Mods page row ("Handling: U.S. Tuned / JP original"), `docs/playing.md`
  (the mode, and the optional ELF check), `CHANGELOG.md`.
- **Tests**: `scripts/test_jp_import.py` (the ISO reader and the checksum
  refusal, on a synthetic image), `scripts/test_jp_bundle.py` (the bundle
  is the loader's tables of the same ELF, bit for bit), `scripts/test_jp_offsets.py` (the
  struct map is complete for the ported routines), and C unit tests of the
  ported routines against vectors captured from PCSX2 (design D10).

## Out of scope

- The JP original's cars, courses, menus or audio. Only handling.
- Online play. Xbox Live is gone; system link is covered by a policy
  (design D9), not by new netcode.
- A JP-only U.S. Tuned disc (SLPM-65286): none was available, and the Xbox
  stock handling already is U.S. Tuned.

## Pass bar

- With the mod off: the frames and the race telemetry match the build of
  main on the same toolkit (the stock check), and the goldens pass once the
  game has them.
- With the mod on, on the PC (D3D11), for the reference car and course
  (design D10): top speed within 1%, 0-100 km/h within 3%, steady-state
  cornering speed on the reference corner within 3%, and the yaw response
  to the scripted step steer of the same shape, against SLPM-65124 in PCSX2.
- Metal agrees with D3D11 on the telemetry (the mod is CPU-side; the
  renderer does not enter into it).
