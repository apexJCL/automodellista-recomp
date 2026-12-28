# Playing Auto Modellista

The player's reference: what you need, building by hand, installing each
bundle, the options and the in-game menu, and what to do when something
goes wrong. The [README](../README.md) has the short route; the
developers' side is in [developers.md](developers.md).

## What you need

| Item | Why |
|---|---|
| Your own, legally obtained copy of Auto Modellista: a disc image (`.iso`) or the extracted folder with `default.xbe` | The game's code and assets come from it. This project does not provide or link to them, and refuses other titles. |
| A build machine: a Mac (Apple silicon), a Linux PC or a Windows PC, with about 15 GB free | The bundle is built from your dump on your machine. A Mac can build every target; Linux builds the Windows, SteamOS and native Linux bundles, Windows the Windows and SteamOS ones. The native Linux bundle needs Docker for its first build (the Steam Runtime sysroot). |
| The build wizard, or [uv](https://docs.astral.sh/uv/getting-started/installation/), git and Python 3.9 or newer | The wizard fetches what it needs itself. By hand, `./automodellista` fetches everything else (CMake, Ninja, the compiler, the toolkit), each download checked against a pinned sha256. |
| A controller (or the keyboard, once turned on) | A pad is player 1. The keyboard is off by default on Windows, the Steam Deck and Linux (on on a Mac): `[input] keyboard = true` in `config/config.toml`, or `RECOMP_KEYBOARD=1` in `config/launch.env`, turns it on. |

## Platforms

| You play on | Bundle | Graphics | Audio | Status |
|---|---|---|---|---|
| Steam Deck, Linux (Proton) | `steamos` (the Windows build, run under Proton through `umu-run`) | Direct3D 11 (DXVK) | XAudio2 (FAudio) | Plays from the title to a race. |
| Steam Deck, or an x86-64 Linux with glibc 2.31+ and Vulkan (testing) | `linux` (the native build, no Proton) | Direct3D 11 over Vulkan (DXVK-native) | SDL3 | Testing; tested by hand on a Steam Deck, where it plays; not in the wizard yet. Shader presets work as on Windows, except that in Steam's Game Mode they draw at the game's 640x480 and gamescope scales the result, so CRT presets show moiré there; `RECOMP_PRESENT_SURFACE=window` in `config/launch.env` draws them at the window's size instead. The keyboard is off by default, as on Windows; `RECOMP_KEYBOARD=1` in `config/launch.env` turns it on. |
| Mac (Apple silicon) | `macos` (`.dmg`) | Metal | SDL3 (CoreAudio) | Plays from the title to a race, built from source; the Mac app is not tried by hand yet. |
| Windows 10 or 11 | `windows` (a setup program) | Direct3D 11 | XAudio2 | Plays from the title to a race; races on Suzuka and the U.S. speedway checked. |

The game draws at 640x480 and 4:3, as on the Xbox; a wide window or screen
is pillarboxed, never stretched. The render scale draws it sharper, and a
wide aspect ratio shows more at the sides (see [Options](#options)).

## Build the game

**The short route: the build wizard.** From the first release on, each
[release](https://github.com/apexJCL/automodellista-recomp/releases) has a small
program for Windows, macOS and Linux (Steam Deck included): download yours,
point it at your disc image, pick the options, and it builds and installs
the game for you. It runs the same commands as below, and offers a small
update build for a device that already has one. Windows SmartScreen and
macOS Gatekeeper warn about it (it is not signed): on Windows, More info >
Run anyway; on macOS, right-click > Open once.

**By hand.** Get this project, then go into its folder (in Terminal on macOS
and Linux, or in PowerShell on Windows):

```sh
git clone https://github.com/apexJCL/automodellista-recomp.git
cd automodellista-recomp
./automodellista /path/to/your/disc.iso
```

In PowerShell that is `.\automodellista C:\path\to\disc.iso`. On Windows, keep the
path short (`C:\g\automodellista`) and run `git config --global core.longpaths true`
once before the clone.

It checks that the disc is Auto Modellista, puts its files in
`game_files/` in this folder (git ignores it), fetches the toolchain, lifts
the game and builds a bundle for this computer: macos on a Mac, steamos on Linux, windows on Windows.
The first run takes a while; later runs only rebuild what changed. The
bundle lands in `dist/`.

```sh
./automodellista package windows|steamos|macos|linux   # the same, for another target
./automodellista doctor      # what this machine has, what it can package, and what to install first
```

Copy the bundle to the machine you play on and install it there:

| Target | Install | Saves, settings and logs |
|---|---|---|
| **Steam Deck / Linux** (`dist/AutoModellista-<v>-steamos.tar`) | In Desktop Mode: `tar -xf AutoModellista-<v>-steamos.tar`, `cd AutoModellista-<v>-steamos`, `./install.sh --steam` (Steam open: it adds "AutoModellista" as a non-Steam game). A stock Deck has no `umu-run`; the installer offers to download it, or run `./install.sh --fetch-umu`. The first launch downloads the Steam Linux Runtime and GE-Proton, which takes a few minutes. Later versions: `./install.sh`; `./install.sh rollback` goes back one. | `~/Games/AutoModellista/{hdd,config,logs}` |
| **macOS** (`dist/AutoModellista-<v>.dmg`) | Open the `.dmg` and drag `AutoModellista.app` to Applications (replace the old one to update). The app is signed ad hoc, not notarized: on another Mac, right-click > Open once, or `xattr -dr com.apple.quarantine /Applications/AutoModellista.app`. | `~/Library/Application Support/AutoModellista/{hdd,config,logs}` |
| **Windows** (`dist/AutoModellista-<v>-windows/`) | Keep the folder together and run `AutoModellista-<v>-setup.exe`. It installs for your user only, with a Start Menu entry. SmartScreen will warn (unsigned, built on your machine): More info > Run anyway. | `%LOCALAPPDATA%\AutoModellista\{hdd,config,logs}` |
| **Native Linux, testing** (`dist/AutoModellista-<v>-linux.tar`) | `tar -xf AutoModellista-<v>-linux.tar`, `cd AutoModellista-<v>-linux`, `./launch.sh`. It runs where you unpack it, with no Proton; `lib/` holds DXVK, vkd3d-shader (LGPL-2.1; its source is named in `LICENSES/BUNDLED-LIBRARIES.md`), SDL3, libepoxy and OpenSSL 1.1. For Game Mode, add `launch.sh` as a non-Steam game with no compatibility tool forced. Shader presets work as on Windows (`librashader.so` beside the game, its licence and source link in `shaders/`). The keyboard is off by default, as on Windows; `RECOMP_KEYBOARD=1` in `config/launch.env` turns it on. The steamos bundle stays the one to play with until this one is the default. | the unpacked folder's `{hdd,config,logs}`, or `$AUTOMODELLISTA_ROOT` |

Saves (`hdd/`), settings (`config/`) and logs (`logs/`) live outside the
program files and survive every update, rollback and uninstall.

**Updating to a new release.** Run the new release's wizard on the same build folder, or by hand `git pull` and then `./automodellista` in this folder.

**A bundle is private.** It contains your copy of the game and code generated
from it. Keep it on your own machines; never share, upload or publish it.

## Options

The game reads its options from `config/config.toml` in the data folder
above. `config.default.toml` (beside the executable,
`packaging/config.default.toml` here) lists every key at its default; copy
a line into your `config.toml` to change it, for example `scale = 2` under
`[render]` to draw at 1280x960. The wizard writes the options you pick
there. Defaults that differ from the Xbox:

- `storage.ram_cache = true`: the game's cache partition lives in memory
  (up to 750 MB of RAM) instead of being rewritten on your disk.
  `ram_cache = false` under `[storage]` puts the files back on the disk.
- `present.surface = "auto"`: in SteamOS Game Mode the game hands gamescope
  the frame to scale instead of a window (`"window"` restores that).
- `mods."triggers.enable" = "on"`: a new player starts on the game's
  controller type C (see [Controls](#controls)). `"off"` is the Xbox's
  type A.

### Controls

A player with no save starts on the game's controller type C, the modern
racing layout: the right trigger accelerates, the left trigger brakes, the
left stick steers, and the face buttons and Black and White take the rest.
On the Xbox a new save started on type A (A accelerates, X brakes); type
C was one pick away. Your save keeps the type it chose, so an older save
stays on its layout: pick type C in the game's controller settings
to change it. `mods."triggers.enable" = "off"` (also on the menu's Mods
page, from the next start) leaves new players on type A. A save you make
keeps whatever type the controls hold then, so a new player's first save
stores type C.

With the keyboard on (above) and no save, the throttle and the brake are
the keys for the triggers: 3 accelerates and 1 brakes (Z, the A button,
was the throttle on type A).

The triggers are on/off, not gradual: the game turns a trigger pressed
past a quarter of its travel into full throttle (or full brake) within a
fraction of a second, as it did on the Xbox with type C. The touch
controls on iPhone and iPad have both triggers, which work the same.

### The in-game menu

F10, Guide+A or Back+L3 held 0.4 s (and, on macOS, an Elite controller's
P1) opens a menu over the game to change these options while it runs,
rebind the host actions and turn mods on or off; Save keeps only what you
changed in `config/config.toml`. The game keeps running behind it and sees
no input. F3 toggles a stats strip (fps, frame ms, pacing, scale, backend)
in the window's top right corner. On a Steam Deck, SteamOS keeps Guide+A
for itself: use Back+L3, or bind R4 to F10 once in Steam Input (the game's
controller settings > Back Grip Buttons > R4 > Keyboard > F10).
`[menu] enabled = false` turns the menu off.

### Analog pedals

On a pad, the game's accelerator and brake are on or off: the trigger
counts as pressed from a quarter of its travel, and the car then ramps
to full throttle in about 11 frames. The `pedals` mod, off by default,
makes the triggers work like a wheel's pedals: a light press gives light
throttle or braking. Turn it on from the menu's Mods page (Analog pedals),
or under `[mods]` in your `config.toml`:

```toml
[mods]
"pedals.enable" = "on"
"pedals.dead_zone" = 8    # percent of travel before the pedal moves, 0..50
"pedals.curve" = 1.0      # 1 linear; up to 3.0 for finer control early on
```

It applies to whichever analog button is bound to accelerate or brake in
the game's controller setup (a trigger, or A, B, X, Y, Black or White).
Modern pads report A, B, X and Y as fully pressed or released, so it
needs the triggers on accelerate and brake: controller type C, which
new players start on (above).
With a d-pad direction bound there, or with a wheel, the game's own
pedals stay. The pedal moves no faster than the game's own ramp, so a
keyboard key, a touch pedal or a modern pad's A and X drive exactly as
without the mod.
Replays and ghosts record the car's path, so they show the lap as you
drove it.

### Steering wheels

Bind a wheel on the menu's Controls page (Wheels and joysticks); its own
Wheel page sets the rotation, the steering lock, the force feedback
strength and the centring. Two mods, both on by default, do the game's
side. Neither does anything until a wheel is bound, so pads and touch are
unchanged:

```toml
[mods]
"wheel_steer.enable" = "on"     # direct steering (the Wheel page's mode Auto or Direct)
"wheel_steer.response" = "game" # "game": the rim spans the game's lock; "fixed": a ratio
"wheel_steer.ratio" = 15.0      # with "fixed": degrees of rim per degree of the wheels
"wheel_ffb.enable" = "on"       # the car's forces (read at start: the switch applies at restart)
"wheel_ffb.spring" = "auto"     # "us", "jp", "auto" (jp in a JP race), "off" or "us_ps2"
"wheel_ffb.aligning" = 50       # percent: the front tyres' pull
"wheel_ffb.road" = 100          # percent: bumps, kerbs, rough ground
"wheel_ffb.hits" = 100          # percent: wall and car hits
"wheel_ffb.lightness" = "on"    # light in the air and on low grip
```

- **Direct steering.** On a pad the game reads the stick past a dead zone
  of about a quarter of its travel. A wheel bound to the stick would do
  nothing for its first quarter turn. The game has its own wheel path, the
  one the Xbox wheel used: the front wheels follow the rim linearly, to the
  game's lock, which narrows with speed. The `wheel_steer` mod puts a
  bound wheel on that path, under both the U.S. and the JP handling (the
  JP handling then takes the JP release's lock table for a wheel, as the
  JP disc did with a GT Force). `fixed` gives a car's steering ratio
  instead: 15 degrees of rim turn the wheels 1 degree, up to the game's
  lock. The Wheel page's Steering mode, Pad, keeps the wheel on the stick.
- **Force feedback.** The PS2 releases drove a Logitech GT Force; the
  Xbox release dropped that code but keeps every value it read. The
  `wheel_ffb` mod rebuilds it (`docs/wheel-ffb-reference.md`):
  - the centring spring: the U.S. release's, centred on where the front
    tyres travel and stiffer as they slip, or in a JP handling race the JP
    release's, from the wheel's position and stiffer with speed. With
    direct steering off the U.S. spring centres straight, and in a big
    slide it holds a plain centring where the PS2 threw the rim to a stop
    (`us_ps2` keeps the PS2's as is);
  - the tyres' self-aligning pull, which grows with speed and cornering and
    goes light as the front slides;
  - the game's own rumble (bumps, kerbs, walls, the rev limit) as the PS2's
    vibration, and a finer texture on gravel and grass;
  - jolts on wall and car hits;
  - a light wheel in the air and on low grip.

  In menus, the pause menu and replays it eases out, and the wheel keeps
  the Wheel page's centring. Off (from the next start), the wheel gets the
  game's pad rumble and that centring. The Wheel page's Strength, Spring,
  Damper, Rumble and Invert rows scale it all.
- **Not tried on a physical wheel yet.** The forces were checked on
  scripted laps with a recorded wheel. Which way a force pulls on a real
  wheel is the first thing to check: at a steady left turn the rim must
  pull back to the centre. If it pulls further in, set Invert force on the
  Wheel page and report it.

### JP handling (opt-in)

The Xbox release drives with the U.S. Tuned physics of the U.S. PS2
release. The original Japanese PS2 release (SLPM-65124) handles
differently: more grip through fast corners, less steering lock at speed,
a slower steering wheel on the d-pad, a smaller weight transfer and its
own tyre, brake and engine numbers. Mods > **Handling: JP original** (`mods."jp_handling.enable" =
"on"` in `config.toml`) runs the JP release's handling routines in place
of the U.S. ones. It is off by default, and off the game is unchanged.

- **You need only the Xbox game.** The JP handling tables come with the
  game. Nothing is needed from the JP disc.
- **The JP disc is an optional cross-check.** If you own it, copy its
  executable to the game's data folder, and the mod checks the bundled
  tables against it once a run (one log line if they differ; it runs on
  the bundle either way):

  ```sh
  uv run python scripts/am_jp_import.py /path/to/your/am-jpn.iso
  ```

  The script checks that the image is SLPM-65124 and refuses any other
  disc. An installed game may keep its data elsewhere: the Mods page's
  "JP tables" line names the path the mod looked at; pass its folder as
  `--dest`, or set `mods."jp_handling.elf"` to the file's path.
- **It takes effect at the next race.** Turning it off during a race puts
  the U.S. handling back at once.
- **Every car** drives on JP physics and starts with the JP release's
  stock parts (tyres and brakes) instead of the U.S. ones. Computer
  drivers keep the Xbox's driving.
- **The nine Xbox-only cars** never came out in Japan, so the JP release
  has no tuning for them:

  | Maker | Car |
  |---|---|
  | Acura | Integra Type R |
  | Hyundai | Accent WRC, Tiburon |
  | Chevrolet | Camaro Z28, Corvette (C5) |
  | Ford | Mustang GT, Ford GT |
  | Dodge | Viper GTS |
  | Shelby | Cobra 427 Competition |

  The JP code drives their grip, sliding, steering lock, brakes and weight
  transfer, as on every car. They keep the Xbox's car data (power, gearing,
  weight) and drivetrain: traction control, engine braking, how the revs
  follow the road speed, and the rev limiter. Their power and gearing were
  tuned for that drivetrain. The JP release's cars stop at 280 PS, and its
  traction control holds back the Viper's 456 PS or the Ford GT's 507 from
  about 150 km/h, so on the JP drivetrain these cars topped out near
  230-260 km/h. So they handle the JP way and pull the Xbox way: a mix of
  the two releases, likely less balanced in JP mode than the cars the JP
  release tuned.

  The mod's page has an **Xbox-only cars** setting for their drivetrain,
  applied at the next race. The Viper's top speed at Suzuka is given for each:

  | Value | Traction control | Revs and rev limiter | Viper |
  |---|---|---|---|
  | `xbox` (default) | Xbox | Xbox | 264 km/h, reaches 6th |
  | `xbox_traction` | Xbox | Xbox, with JP free revving | 312 km/h, never 6th |
  | `jp_engine` | JP | JP | 230 km/h |
  | `xbox_engine` | JP | Xbox | 223 km/h |

  ```toml
  [mods]
  "jp_handling.xbox_cars" = "xbox"   # "xbox_traction", "jp_engine", "xbox_engine"
  ```
- **Records.** While the mod is on, the time attack records are a separate
  JP set in `jp/jp_records` in the data folder. The game's save keeps the
  U.S. Tuned times, so the two sets never mix.
- **System link races always run U.S. Tuned**: both consoles must drive the
  same physics. A message says so when such a race starts.
- **Replays and ghosts** play back in either mode.
- **The left stick** steers as the PS2 stick did while the mod is on:
  nothing in the first third of its tilt, then evenly to full lock, as on
  the JP disc. A half tilt turns the wheels about a quarter of the lock
  (the Xbox's own curve gives about an eighth). As on the PS2, the
  stick's whole tilt counts, not only its sideways part: a diagonal
  steers further than sideways alone, and pushing the stick straight up
  steers right. Off, or in a U.S. race, the stick keeps the Xbox's curve.
  The d-pad is the same either way.
- **Auto Modellista: International.** While the mod is on, the title
  logo reads "international" in place of "U.S.-tuned", the voice at the
  title says "Auto Modellista!" without "U.S. tuned", and the window and
  the menu carry the name. The logo is redrawn from your own game's
  logo when the title screen loads (Metal and D3D11; the CPU and GLES
  renderers keep the stock logo). The opening movie's last shot still
  shows the U.S.-tuned logo.
- **Stick settings.** The mod's page (Mods > Handling: JP original, A)
  lets you tune the stick. The changes apply at once, even mid-race:
  - **Stick steering**: `ps2` (the default, as above), `xbox` (the Xbox
    game's own curve, sideways tilt only), or `custom`.
  - With `custom`: **Stick dead zone** (0 to 50% of the tilt, default
    31, the PS2's), **Stick response curve** (0.5 to 3.0, default 1,
    linear as on the PS2; higher gives finer control near the centre)
    and **Stick full lock at** (50 to 100% of the tilt, default 100, the
    stick's edge). At its defaults, `custom` steers exactly as `ps2`.

  ```toml
  [mods]
  "jp_handling.stick" = "custom"   # "ps2", "xbox" or "custom"
  "jp_handling.stick_dead_zone" = 10
  "jp_handling.stick_curve" = 1.5
  "jp_handling.stick_full_lock" = 90
  ```

- **Steering wheels** are read linearly over their travel. The mode is
  checked on pads (the d-pad and the stick) and on scripted laps with a
  recorded wheel; a run on a real wheel is still to come.

## Texture pack

At render scale 2 or more the 3D is sharp, but the textures are still the
game's own, stretched. A texture pack replaces them with larger versions.
The CLI reads the game's textures straight from its archives (`src/afs/`),
so a pack needs no dump to name them:
- the menus, the gauges, the cockpit and the font page through xBR at 4x,
  which keeps the digits' and letters' strokes square, and the menu art
  with text through xBR at 2x;
- the tracks and cars at 2x through Upscayl's high-fidelity-4x model, then
  sharpened. Install [Upscayl](https://upscayl.org) and name its
  `upscayl-bin` and the model in `config/enhance-textures.local.toml`:

  ```toml
  [upscaler.high-fidelity-4x]
  path = "/Applications/Upscayl.app/Contents/Resources/bin/upscayl-bin"
  model = "high-fidelity-4x"
  ```

  Both lines matter: without `model` the preset runs its default model,
  `upscayl-standard-4x`, and the pack records it under the
  high-fidelity-4x name. Without Upscayl, `--preset ui` still builds.

The pack is optional and off by default. No pack is distributed: you make
your own from your own game files, and it stays on your machines like the
game. A dump adds what no archive holds (dump with
`RECOMP_DEBUG=tex_dump=DIR`). The menus' captions, car descriptions and
help lines are drawn by the game at run time, so no pack holds them; a
glyph file redraws them sharp instead, in English and Japanese:
`./automodellista enhance glyphs` builds `dist/enhance/glyphs/glyphs.xrgl`
from your game files. Copy it into the `textures` folder beside your
`config` folder and set `[textures] glyphs = "glyphs.xrgl"` in
`config/config.toml`. It needs render scale 2 or more and is read at
start (there is no menu row for it).

```sh
./automodellista enhance textures inventory --dump DIR   # every texture and its runtime hash
./automodellista enhance textures build --preset ui      # the menus, the HUD and the text (about 2.6 GB)
./automodellista enhance textures build --preset all     # and the tracks and cars (about 3.5 GB)
./automodellista package windows --texture-pack          # or steamos, macos: the pack in the bundle, on
```

To use a pack you built, put the `.pack` file in a `textures` folder beside
your `config` folder and pick it on the in-game menu's Pack page, or set
`[textures] pack` in `config/config.toml` (or `RECOMP_TEXTURES_PACK`). The
CLI's `docs/texture-pack.md` has the rest.

## Known issues

- On a wide screen with the HUD mod on, the replay's panels stay in the
  middle 4:3 area.
- Play past the first races is not checked yet: expect crashes, and
  report them.

## Troubleshooting

- **The wizard or `./automodellista` says "another release".** Your disc is
  another region or revision than the one in the README's supported version box. The build may fail or the game
  misbehave; see the README's supported version box.
- **macOS: "the app is damaged" or cannot be opened.** Gatekeeper: right-click
  the app and pick Open, once, or `xattr -dr com.apple.quarantine /Applications/AutoModellista.app`.
- **Steam Deck: the first launch shows only a notice for a few minutes.**
  It is downloading the Steam Linux Runtime and GE-Proton; the game starts
  when that is done.
- **Windows: SmartScreen warns about the wizard or the setup program.**
  It is not signed: More info > Run anyway.
- **The game takes no input.** The keyboard is off by default except on a
  Mac: turn it on with `[input] keyboard = true` in `config/config.toml`
  (or `RECOMP_KEYBOARD=1` in `config/launch.env`). A pad works without
  it. On a Steam Deck, start the game from its Steam entry (the wizard
  adds it), in Game Mode or Desktop Mode: started from the folder, Steam
  keeps the Deck's controls for the desktop and the game sees no pad.
  The log (`logs/game-*.log`) says `host pad added` when a pad reaches
  the game.

## Reporting a bug

[Open a bug report](https://github.com/apexJCL/automodellista-recomp/issues/new?template=bug_report.yml) on this repository: the form asks for everything below.
Say which platform and bundle version you run (the version is in the
bundle's name and in `logs/`), what you did, and attach the newest
`logs/game-*.log` and `logs/xbox_kernel.log` from the data folder. Never
attach your game files, a save or the bundle itself. Problems with the wizard or the
`./automodellista` commands themselves go to
[xboxrecomp-cli's issues](https://github.com/apexJCL/xboxrecomp-cli/issues).
