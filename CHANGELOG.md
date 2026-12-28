# Changelog

What changed for players in each release, newest first, in the style of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). A release tag's
section is its GitHub release notes: before tagging vYYYY.MM.N, add
`## [YYYY.MM.N] - YYYY-MM-DD` with the changes (Added, Changed, Fixed,
Removed). .github/workflows/release-wizard.yml stops when the tag has none,
and builds the wizard from game.toml's `[wizard]` table.

## [Unreleased]

## [2026.12.6] - 2026-12-27

**No more freezes at a menu change, Auto Modellista on your own Android
phone, and the game's text in your language.**

### Fixed
- **No more freeze at a menu change:** now and then, mostly on Android, the
  game stopped drawing at a menu change while its music kept looping. The
  game's controller code and the Xbox's USB handler could run at once;
  they now take turns, as on the Xbox's single CPU.
- A render scale higher than your screen smooths edges instead of only
  costing speed: 5x or 6x on a 1440p screen looked the same as 4x. In a
  window or desktop fullscreen on Windows, macOS and Linux; in the Steam
  Deck's Game Mode, Steam scales the picture as before.

### Added
- **Play in your language:** a Language row on the menu's Game page picks
  English, Japanese, German, French, Spanish or Italian, the languages on
  the disc (from the next start). The help lines and the garage mail
  follow it; the menus' labels stay English, as on the Xbox.
- **Android, early:** build Auto Modellista for your own arm64 phone or
  tablet (Android 11 or later) from your own copy of the game, on your
  Windows PC, Mac or Linux PC. The wizard has an "Android phone or tablet"
  card: tick the Android SDK licence on Review, build, then plug the phone
  in and "Install and copy the game". It draws with OpenGL ES 3, plays
  with a controller or with on-screen touch controls laid out for racing
  (the stick to steer, the pedals under the right thumb), and Back opens
  the in-game menu. There is no APK to download: each player builds
  their own, and it stays on their own devices. It asks the phone for a
  60 Hz display mode, and the render scale is capped by the device's
  memory. [docs/android.md](docs/android.md) has the steps.
- **Tilt steering (phones and tablets):** Menu > Controls > Tilt steering
  steers by turning the device like a wheel. Off by default; it steers
  only while you drive, re-centres on the grid at each countdown, and a
  controller or the touch stick takes over whenever you use them.

### Changed
- The wizard's render scale slider goes up to 8, and the wizard can
  build the texture pack for the menus, the HUD and the text into your
  bundle (Options > Texture pack).
- The README lists the texture pack steps one by one, from the wizard's
  build folder to the menu's Pack page, and says how to turn the keyboard
  on (it is off by default except on a Mac).

### For developers

- **Pins:** xboxrecomp-cli v0.31.0 and toolkit blinx2-v0.18.2, up from
  v0.30.0 and blinx2-v0.18.1 (2026.12.5). gen/ regenerates on the next
  build (the CLI's generation key now covers middleware ranges; this game
  declares none).
- **`RECOMP_DISPATCH_GATE` on by default:** the one-CPU DISPATCH gate
  BLiNX 1, BLiNX 2 and Burnout 3 already run. Without it the kernel's
  timer thread ran XAPI's USB DPC while a title thread at DISPATCH_LEVEL
  cancelled a transfer and freed its descriptors, and the DPC looped on
  the broken chain (2 hangs in about 60 phone boots; none in 24 with the
  gate, no race speed cost). `=0` is the A/B.
- **Toolkit blinx2-v0.18.2:** netplay LAN discovery and the session mod
  hold-off; time-stretched session audio (WSOLA, bit-exact at tempo 1);
  occlusion counts at guest resolution above 1x (`occ_grid`); the
  occlusion settle budget follows `render.scale` (8 ms a 1x step, at most
  32 ms); the present averages a shrunk frame (D3D11, Metal); `det.pipe`
  and deterministic scheduling; Android asks for a 60 Hz display mode and
  caps `render.scale` by memory.
- **CLI v0.31.0:** `[[pipeline.middleware]]`, third-party ranges whose
  functions read as the library's in gen; the new-game
  `config.default.toml` carries `det.pipe`.
- **`android` in every target list:** `[build]`, `[package]` and
  `[wizard] targets`; the `[android]` defaults fit (package id
  `com.example.automodellista`, label AutoModellista), so the table is
  left out, as in BLiNX 1. `packaging/android/` (launch defaults
  and README.part) and a `[touch]` racing layout and `[tilt]` (axis
  `left_x`, off) in config.default.toml. On Android the title is
  libmain.so and its entry is `recomp_title_main` (openspec change
  `am-android`).
- **Not yet on OpenGL ES:** texture packs, run-time text (glyphs, so the
  JP handling mod's International title images show the stock ones),
  ambient occlusion and the post shaders; touch play has no rumble. The
  game draws in full without them.
- **`tilt_race`:** a hidden mod (mod API v16) that opens tilt only while
  the player drives and re-centres it at the countdown's start and its
  "1"; Controls > Tilt steering is the one switch.

## [2026.12.5] - 2026-12-25

**A toolkit and CLI update: a D3D11 renderer fix for one-frame glitches, and
cleaner analysis.**

- **No more one-frame slabs on Windows and the Steam Deck:** the D3D11
  renderer could hand a big batch of models a half-written vertex buffer
  when its ring wrapped mid-batch, so a skinned model could flash as a
  screen-wide slab for a frame (seen on BLiNX 1's ice stages). A batch
  now always gets one unbroken piece of the ring.

### For developers

- **Pins:** xboxrecomp-cli v0.30.0 and toolkit blinx2-v0.18.1, up from
  v0.29.0 and blinx2-v0.18.0 (2026.12.4). gen/ regenerates on the next
  build: the analysis no longer lifts switch-table runs as code (5 such
  starts in this game; no real function changes).
- **Toolkit blinx2-v0.18.1:** the D3D11 vertex ring never wraps inside a
  batch (one map per batch for all its streams and indices, grown for a
  batch larger than the ring; Metal waits for its last command buffer
  before resetting its rings; `RECOMP_PB_RING_STRESS=N` forces wraps);
  switch-table runs and `not_function` seeds stay out of the function
  list; `div`/`idiv` are defined for a zero divisor and `INT_MIN / -1`;
  `tools/translation_coverage` and `tools/ghidra_naming`; mod API v18.
- **CLI v0.30.0:** `derive` (tiered names from the names a game already
  has, and from a peer game of the same engine), `xdklib` and `xbsdb`
  (XDK library names), `gen_diff` (a regeneration changed names only)
  and `cross_match`; `[pipeline] names` may be the symbol map itself.

## [2026.12.4] - 2026-12-24

**Force feedback for your wheel: Auto Modellista now pushes back.**

- **Force feedback on wheels:** with a bound wheel, the car now pushes
  back through it: a spring that centres the wheel and holds in a slide,
  plus the road's bumps and the tyres' grip, modelled on the PS2 version's
  GT Force support. The menu's Wheel page sets it up and has a test pull.
  On macOS and Linux (the Steam Deck included) for now, like wheel input;
  Windows comes later. This is a first version: tell me how it feels on
  your wheel.
- **Direct wheel steering:** a bound wheel now drives the steering input
  directly, with no stick emulation in between.
- **Your console saves import from an ordinary zip:** the menu's saves
  import refused zips made with Windows' or macOS' own "Compress", since
  those compress their files. It now reads them, with the same size and
  integrity checks as before.
- **Windows builds get past certificate errors:** when setup's download
  failed Python's certificate check (an expired cross-signed certificate,
  or antivirus HTTPS scanning) the build stopped at NSIS or llvm-mingw.
  It now retries through Windows' own downloader, and every file is still
  checked against its pinned sha256.
- **The macOS wizard finds Homebrew when opened from Finder:** it read
  sdl3, openssl and libepoxy as missing even when they were installed, so
  macOS stayed greyed out. It now finds Homebrew, and runs one install at
  a time.

### For developers

- **Pins:** xboxrecomp-cli v0.29.0 and toolkit blinx2-v0.18.0, up from
  v0.28.0 and blinx2-v0.17.5 (2026.12.3). gen/ regenerates on the next
  build: upstream's narrow `div`/`idiv` replace this fork's lift (same
  code, other text), and every build now compiles with
  `-ffp-contract=off`.
- **Toolkit blinx2-v0.18.0:** upstream xboxrecomp v0.19.0 merged (where
  both sides fixed the same thing, upstream's fix is taken; this fork
  keeps its own pushbuffer executor); cross-host determinism for online
  co-op (vendored musl x87 transcendentals, exact `rcpss`/`rsqrtss`, x86
  default NaNs on arm64, occlusion results always waited for in the
  deterministic mode, `tools/det/compare.py`); wheel force feedback with
  a Wheel page and mod API v17; the touch layout editor
  (`touch.active_layout`); deflated entries in the saves import;
  `ARRAY_ELEMENT16` index runs in the walker (about 14% less walker time
  in heavy scenes); and the `rol`/`ror` by `cl` carry fix.
- **CLI v0.29.0:** `det replay` and `det compare`, the cross-host
  determinism gate for online co-op; `report` reads deflated save zips;
  Windows downloads retry a failed certificate check through
  `curl.exe` (Schannel); the macOS wizard finds Homebrew from a Finder
  launch.
- I took upstream's fixes wherever both sides had fixed the same bug, and
  left upstream's software rasteriser and fixed-function work out: they
  are written for upstream's own pushbuffer executor, which this fork
  does not use.

## [2026.12.3] - 2026-12-09

**The nine Xbox-only cars pull again at the top end with the JP
handling, wheels and pedal sets as controllers on the Mac and Linux, and
a wizard that builds on exFAT and FAT32 drives.**

### Added

- **Wheels and joysticks:** a wheel, pedal set or flight stick that is
  not a gamepad can now drive the game. On the menu's "Wheels and
  joysticks" page, turn the wheel or press a pedal to bind it, then set
  its range, dead zone and direction. On macOS and Linux (the Steam Deck
  included) for now; Windows comes later. A device you never bind is
  left alone.

### Changed

- **JP handling:** the mod's help and the docs now say what it does on
  the nine Xbox-only cars (Acura, Hyundai, Chevrolet, Ford, Dodge and
  Shelby): the JP grip, steering, dynamics and brakes, with their Xbox
  car data and drivetrain, since the JP release never had them.
- **Fewer draw calls in busy scenes:** batches of triangles stay merged
  when the game sets the same state again, on every renderer.
- **Render scale past 4x:** the menu's Render scale is no longer capped
  at 4x; the factor is yours to pick. Only your GPU's limits lower it
  (its largest texture size), and each step costs more video memory and
  speed.

### Fixed

- **JP handling:** the nine Xbox-only cars pull again at the top end.
  The JP traction control, made for cars of 280 PS at most, held back
  their 355 to 507 PS from about 150 km/h, and their revs followed the
  road speed a fifth low, so the Viper topped out near 240 km/h and
  never reached 6th. They now keep the Xbox's traction control, revs and
  rev limiter: the Viper reaches 6th and laps Suzuka about 5 s faster.
  The mod's new **Xbox-only cars** setting picks one of four drivetrains
  for them (`jp_handling.xbox_cars`, docs/playing.md).
- **The wizard builds on exFAT and FAT32 drives:** a build folder on
  such a drive (a USB stick or an SD card, say) made the wizard stop and
  say the release had moved. It now builds there (issue #2).
- **Closer to the console:** when the game tests for zero right after
  two code paths meet, the recompiler now reads the result instead of a
  register the game has just overwritten, so the choices made that way
  come out as on the Xbox. It also locks `xchg` on memory as the console
  does, leaves the flags alone after a shift by zero, and fills memory
  in checked blocks. The game regenerates with these fixes when it
  builds.

### For developers

- **Pins:** xboxrecomp-cli v0.28.0 and toolkit blinx2-v0.17.5, up from
  v0.27.0 and blinx2-v0.17.4 (2026.12.2). The lifter changes the
  generated code, so gen/ regenerates on the next build.
- **Toolkit blinx2-v0.17.5:** the lifter fixes (the zero-flag join,
  atomic `xchg` on memory, shifts by `cl` at a zero count, single reads
  for memory read-modify-write and `div`), wheels and joysticks on the
  SDL hosts (`input.joysticks`), tilt steering for games that opt in
  (mod API v15), hidden mods (mod API v16), one wake per guest CPU
  hand-off, and for the GLES backend shader warm-up, shared occlusion
  fences, ranged draws, a zero-copy present on Android and the opt-in
  ASTC stock-texture cache (`textures.stock`); and `render.scale` with
  no fixed top (only the GPU's limits lower it).
- **CLI v0.28.0:** drop-in mod packages (`mods`), `enhance textures
  stock` (the ASTC cache for phones), release APKs by default (`build
  android --debuggable` on request), exact 0 and 255 alpha after the
  upscale, the wizard's headless `--prepare` and `--play` for
  RecompLauncher, and the wizard on drives that record no owner.

## [2026.12.2] - 2026-12-04

**Auto Modellista: International: three opt-in extras, the Japanese PS2
handling, analog pedals on the triggers, and sharp menus at high render
scales from a texture pack and run-time text built from your own game
files. New players now start with the triggers on accelerate and
brake.**

### Added

- **JP handling (opt-in).** Mods > Handling: JP original runs the original
  Japanese PS2 release's handling (SLPM-65124) in place of the Xbox's
  U.S. Tuned physics: its tyre grip, dynamics, weight transfer, brakes,
  engine and steering, on its tables, which come with the game. You need
  only the Xbox game; your own JP disc's executable is an optional
  cross-check (`scripts/am_jp_import.py`). From the next race; off by
  default, and off the game is unchanged.
  - Every car drives on JP physics, the Xbox-only cars on their own data,
    with the JP stock parts; the computer drivers keep the Xbox's driving.
  - JP time attack records go to `jp/jp_records` in the data folder,
    never into the game's save.
  - System link races always run U.S. Tuned.
  - The left stick steers on the PS2 stick's curve, so a part tilt turns
    the wheels as far as on the JP disc; the d-pad is unchanged. As on the
    PS2, the stick's whole tilt counts, so a diagonal steers further.
  - Stick settings on the mod's page, live: the PS2's response (the
    default), the Xbox game's, or your own dead zone, response curve and
    tilt for full lock.
  - Measured against the JP disc in PCSX2 on Suzuka with three cars:
    acceleration, top speeds and lap times within 1%, cornering speed
    within 3%, the step steer's radius within the JP disc's spread; stops
    are a few percent short. Wheels are read linearly; a real-wheel check
    is still to come.
  - While it is on, the game is **Auto Modellista: International**: the
    title logo reads "international" where it read "U.S.-tuned" (drawn
    from your own game's logo, on Metal and D3D11), the title call says
    "Auto Modellista!" without "U.S. tuned", and the window and the
    menu are named so. The rest of the intro is unchanged.
- **Analog pedals (opt-in).** Mods > Analog pedals makes a pad's
  triggers work like a wheel's pedals: a light press gives light throttle
  or braking, with a dead zone and a response curve on the mod's page.
  It needs the triggers on accelerate and brake (controller type C, below).
  A key, a touch pedal or an on/off button drives as before, and replays
  and ghosts show the lap as driven. Off by default.
- **Texture pack (opt-in).** Build an upscaled texture pack from your own
  game files with `./automodellista enhance textures build` (the CLI reads
  the textures straight from the game's archives) and pick it on the
  menu's Pack page. The HUD and the font go through xBR at 4x, the menu
  art with text through xBR at 2x, and the tracks and cars through
  Upscayl's high-fidelity-4x model, then sharpened. No pack is
  distributed, and without one the game is unchanged. `docs/playing.md`
  has the steps.
- **Run-time text at the render scale (opt-in).** The menus' captions,
  the car descriptions and the help lines, which the game draws as it
  runs and no texture pack can hold, are redrawn sharp at render scale 2
  or more, in English and Japanese, in the game's own colours. Build the
  glyph file from your own game files with
  `./automodellista enhance glyphs` (it fetches the open-licensed BIZ
  UDGothic font once) and set `[textures] glyphs`; `docs/playing.md` has
  the steps. Metal and D3D11; off by default, and off the game is
  unchanged.

### Changed

- **Controls:** a player with no save starts on the game's controller
  type C: the right trigger accelerates and the left brakes (the Xbox
  started on type A, A and X). A save keeps the type it chose. The
  triggers are on/off, as the game reads a pad. `mods."triggers.enable" =
  "off"` keeps type A for new players.

### Fixed

- **Linux and Steam Deck (native):** a race at start that could lose the
  game's RAM mirrors is closed.
- **A missing GPU backend** (D3D11 on a Mac without DXVK-native, for
  instance) now falls back to the CPU renderer with one log line instead
  of failing to start.

### For developers

- `game.toml` has an `[enhance.textures]` table: the AFS archives, the
  `lz16w` codec and the `offsets` split the CLI reads the textures with,
  and the font, text, ui and world classes by file name (openspec change
  `texture-pack`). `config/enhance-textures.toml` holds each class's
  scale, upscaler and mips.
- `RECOMP_AM_JP_HANDLING`, `RECOMP_AM_JP_ELF`, the stick settings'
  `RECOMP_AM_JP_STICK*` rows and the `jp_tel` trace (`docs/env.md`);
  `scripts/am_jp_bundle.py` makes the bundled tables from SLPM_651.24,
  and the unit vectors check every port bit for bit against the JP MIPS
  code.
- `RECOMP_TRIGGERS` (`mods."triggers.enable"`; off when built in, on in
  `packaging/config.default.toml`), and `RECOMP_PEDALS`,
  `RECOMP_PEDALS_DEAD_ZONE` and `RECOMP_PEDALS_CURVE` (`docs/env.md`).
- `game.toml` has an `[enhance.glyphs]` table for `xbr enhance glyphs`:
  the glyph-cache page's layout (256x256 P8, 22x22 cells, 2-bit 20x20
  glyphs) and the two glyph sets, the UTF-8 one (`cleb1020.bin`) and the
  Shift-JIS one (`s20rm04.bin`), with the stock metrics the redrawn glyphs
  match (openspec change `am-runtime-text`). `RECOMP_TEXTURES_GLYPHS`,
  the `glyphs` trace and `RECOMP_SYSTEM_LANGUAGE` are in `docs/env.md`.
- Texture packs and the glyph file do not apply on the toolkit's OpenGL ES
  backend. That backend is the toolkit's Android path, and Android is not
  an Auto Modellista target; every Auto Modellista platform draws on
  D3D11 or Metal.
- **Pins:** xboxrecomp-cli v0.27.0 and toolkit blinx2-v0.17.4, up from
  v0.25.0 and blinx2-v0.17.2 (2026.12.1).
  - blinx2-v0.17.3 brought mod API v13 (host images, and file reads that
    follow a mod's state), which the "International" title logo needs.
  - blinx2-v0.17.4 brings mod API v14 (the mods build against it; none
    needs its additions yet) and a fix to how the recompiler lifts
    `rep stos`: fills are range-checked, and `rep stosd` and `rep stosw`
    no longer reload their registers for every element. The generated
    code regenerates with it. Merged draw batches also stay merged across
    state writes that return to the same state, so frames take fewer
    draw calls.
  - CLI v0.26.0 reads the textures straight from the AFS archives and
    their TIM2 images, and builds the glyph pages; both features above
    need it. v0.27.0 adds level-0 keys to the packs it builds, which the
    toolkit looks up after an exact miss. I have not measured them on
    Auto Modellista: my pack check got no level-0 hits.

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
