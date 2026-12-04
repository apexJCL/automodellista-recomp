# Changelog

What changed for players in each release, newest first, in the style of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). A release tag's
section is its GitHub release notes: before tagging vYYYY.MM.N, add
`## [YYYY.MM.N] - YYYY-MM-DD` with the changes (Added, Changed, Fixed,
Removed). .github/workflows/release-wizard.yml stops when the tag has none,
and builds the wizard from game.toml's `[wizard]` table.

## [Unreleased]

## [2026.12.1] - 2026-12-03

**Auto Modellista is released: the first full release, with the gauge
cluster and the menus' TV at the screen edges on wide screens, and a
reworked in-game menu.**

### Changed

- **Wide screens, HUD mod on:** the tachometer, its needle, the gear,
  `AT`, the speed and the lap change's SEIKO lap time now sit at the
  right edge with the lap count and the course map; the start countdown's
  sign, the lap change's gap line and the goal's `finish!` stay in the
  middle. The menus' TV (main menu, course and BGM select, the style,
  colour, transmission, tuning and rule screens, and the results) widens
  to both screen edges with its rounded corners kept, the menu centred.
  At 4:3, or with the mod off, nothing changes.
- **A reworked in-game menu:** sections sit on an icon rail with a help
  pane beside them, and the pad drives it all (LT and RT page between
  sections, the right stick scrolls the help, Start closes). Resetting
  settings on the Files page asks first, and the stock theme is clearer,
  with the Atkinson Hyperlegible face.
- **The Mac wizard has a new file name:**
  `automodellista-wizard-<version>-macos-arm64.zip` (it was
  `-macos.zip`), the name game launchers look for. A wizard you already
  have still finds new releases.
- **Every setting in the settings file:** a new build's
  `config/config.toml` lists the options it left out, each with what it
  does and its stock value: ambient occlusion and its strength and reach,
  2D on the guest grid above scale 1, wide-screen movies (pillarbox,
  stretch or crop), overscan, vsync, shader profiles and the lines a
  shader gets, the master volume and the menu's size. Most are on the
  menu too; the file now says so.

### Fixed

- **Windows builds get past a broken download mirror:** the wizard's
  setup fetched NSIS from whichever SourceForge mirror it was sent to,
  and one with an expired certificate stopped Windows builds in France.
  It now tries four named mirrors, each checked against the same
  sha256.

### For developers

- **Pins:** xboxrecomp-cli v0.25.0 and toolkit blinx2-v0.17.2, up from
  v0.24.0 and blinx2-v0.17.0 (2026.12.0). `config/hud.toml`'s
  `[[projection]]` and `[[split]]` rows need both, so the build no
  longer needs `XBOXRECOMP_DIR` or `XBOXRECOMP_CLI_DIR` set.
- **Toolkit blinx2-v0.17.1:** shadow volumes that count into destination
  alpha skip the Hor+ 2D layer test on both backends; function discovery
  finds the starts the seed lists carried (EH unwind funclets,
  field-store dispatch, `call; int3` ends, tail jumps) and no longer
  starts functions on switch tables or padding; the recompiler removes a
  stale `recomp_stubs_unresolved.c` once nothing is left unresolved.
- **Toolkit blinx2-v0.17.2:** the menu rework (icon rail, help pane,
  pad-first focus, reset dialog, Atkinson Hyperlegible Bold, an opt-in
  game colour theme from `[overlay.theme]`), on-screen touch controls
  for iOS and Android, iPadOS and iPhone builds, `textures.edits` edit
  packs, mod API v12 (entry registers for hooks),
  `XBOX_SET_FOLLOWS_ASPECT`, the HUD table's `[[projection]]` and
  `[[split]]` rows, fixed-function lit colours under vertex programs,
  and a POSIX contiguous-RAM mapping leak fixed.
- **CLI v0.25.0:** launcher listings (`.decompbuddy.json` at every public
  export, `recomplauncher.json` from `[wizard.launcher]`), `enhance
  textures unpack` and `repack`, doctor notes for missing
  `config.default.toml` rows, a WARNING naming unresolved indirect calls
  in golden and bench runs, and goldens must pin the menu and the stats
  overlay off; `setup` falls back to four named SourceForge mirrors when
  the NSIS download fails, `hud-map` knows `[[projection]]` and
  `[[split]]`, and `enhance overlay` makes the menu's game colour
  theme from the owner's dump.

## [2026.12.0] - 2026-12-01

**A toolkit update: upstream xboxrecomp v0.18.0 and the round's renderer
fixes.**

### For developers

- **Pins:** xboxrecomp-cli v0.24.0 and toolkit blinx2-v0.17.0, up from
  v0.23.0 and blinx2-v0.16.0 (2026.11.3).
- **Toolkit blinx2-v0.17.0:** upstream xboxrecomp v0.18.0 merged (its
  x86-64 MMIO forms, the `+inf` w rule, heap split and 64 KB VA
  alignment by default); mod API v11 (`input_watch`, `placement_delta`,
  `file_watch`); `RECOMP_NT_VA_ALIGN`; Hor+ post passes over the whole
  wide frame; `RECOMP_TRACE=skip`; `prof_buckets.py --top`.

## [2026.11.3] - 2026-11-27

**Auto Modellista, from the title screen to the race on PC, Steam Deck
and Mac.** The first public build: the menus, the course, car and tuning
screens, and a race on the grid, through Direct3D 11 or Metal.

### Added

- **Native Linux.** A native Linux bundle of the Direct3D 11 renderer
  (dxvk-native), so SteamOS no longer needs Proton.
- Vsync (`present.vsync`) and a master volume (`audio.volume`, Audio
  page) on the menu; Back+L3 held opens it as in every game.
- **Windows, Steam Deck and Mac packages**: `package windows`,
  `package steamos` and `package macos` build AutoModellista with your own
  dump inside. Saves and settings live in `%LOCALAPPDATA%\AutoModellista`,
  `~/Games/AutoModellista` or `~/Library/Application Support/AutoModellista`;
  `AUTOMODELLISTA_DATA_DIR` moves them.
- **Options in `config.toml`**: render scale (up to 4x), anisotropic
  filtering, the present filter, fullscreen, and the toolkit's CRT and FSR
  shader presets. The game draws as stock until you set one.
- **Widescreen**: `display.aspect = "16:9"` (or 16:10, 21:9) in
  `config.toml` widens the course (Hor+), and the race HUD's position, lap
  times, lap count and course map move out to the screen's edges (the
  `hud` mod, on by default; `display.hud_aspect` and `display.hud_margin`
  say where the edges are). The tachometer and speed stay beside the
  middle. At 4:3 the game draws as stock.
- **An in-game menu**, on by default: F10, Guide+A or Back+L3 held for a
  moment opens it over the game. F3 shows the stats strip.
- **Game defaults that differ from the toolkit**, each for a measured
  reason (`docs/env.md`, `src/main.c`):
  - `RECOMP_VBLANK=paced`: the plain tick ran at about 42 Hz, so the game
    ran slow and the race start crackled. Paced gives 60 Hz.
  - `RECOMP_GUEST_LOCK=1` with the guest scheduler: CRI's ADX sound
    manager keeps its threads apart by priority, which host threads side
    by side break; without them the boot could hang in the ADX lock.

### For developers

- **Pins:** xboxrecomp-cli v0.23.0 and toolkit blinx2-v0.16.0, up from
  v0.22.0 and blinx2-v0.15.0.
- **Lifter fix:** narrow mul/imul/div/idiv keep their 8- and 16-bit
  registers; without it every menu scrolled on its own.
- **Seeds:** six function starts the analysis missed
  (`config/seed_functions.json`), among them the CRT thread start, the
  x87 exp kernel reached only through `_trandisp`, and the game options'
  type-dispatch thunk at 0x0008E880 (without it, changing the camera mode
  crashed).
- **Toolkit blinx2-v0.16.0:** the dxvk-native D3D11 backend for Linux
  and librashader's D3D11 runtime there; the occlusion settle on the GPU;
  the checkpoint and semaphore defers, on by default; walker decode trims;
  `d3d11_prof` GPU timestamps and `host_prof`; PNG frame dumps on writer
  threads; `recomp --trace-stores`; `RECOMP_TRACE=suspend`; flags assigned
  at joins the recompiler cannot follow; the NOTICE's LGPL list and the
  patched librashader.so.
- **CLI v0.23.0:** `package` for native Linux, with the migration from a
  Proton install; `.recomp.json` for recomp.fyi; `doctor` warns on menu
  drift; `disc run` and `disc list`; `bench golden` ships hdd seeds and
  pad files to native Windows hosts; the build wizard's redesign (welcome,
  update path, help report); `enhance` packs v4 to v6 (recolour, mips,
  detile, dering, tone flattening); `report` replays menu bug reports; a
  disk-floor guard.
