# Auto Modellista

<!-- xbr:badges -->
[![Release](https://img.shields.io/github/v/release/apexJCL/automodellista-recomp)](https://github.com/apexJCL/automodellista-recomp/releases/latest) ![Windows](https://img.shields.io/badge/Windows-x64-0078D6) ![macOS](https://img.shields.io/badge/macOS-Apple%20silicon-000000?logo=apple) ![Linux](https://img.shields.io/badge/Linux-testing-FCC624?logo=linux&logoColor=black) ![Steam Deck](https://img.shields.io/badge/Steam%20Deck-Proton-1A9FFF?logo=steamdeck)
<!-- /xbr:badges -->

![A red Viper GTS at 125 km/h down the main straight at Suzuka in Time Attack, the lap times at the left edge and the gauge cluster at the right, 16:9 at render scale 3 with the texture pack](docs/images/hero.png)

Capcom's cel-shaded racer, recompiled from the Xbox disc into a game for
Windows, a Mac, the Steam Deck and Linux. You build it from your own
copy, and it plays from the title screen to the race.

## Highlights

- **Auto Modellista: International.** The Xbox release's U.S. Tuned cars
  and courses with the original Japanese PS2 release's handling, one
  switch in the in-game menu. Measured against the JP disc in PCSX2 on
  Suzuka, lap times come within 1%. [More](#handling-jp-original)
- **Windows, macOS, Steam Deck and Linux.** Not an emulator: the game's
  code is recompiled into a native program (only the Xbox audio chip is
  emulated). A wizard builds it from your own disc. The Steam Deck and
  Linux PCs run the Windows build under Proton; a native Linux build is
  in testing. [Get started](#get-started)
- **Widescreen with the HUD at the screen edges.** 16:9, 16:10 or 21:9
  show more of the track, and the gauges, times, lap count and course map
  move out to the edges. [More](#hud-at-the-screen-edges)
- **Render scale, anisotropic filtering and CRT shaders.** Any multiple of
  the Xbox's 640x480 your GPU can draw, filtering up to 16x, and
  crt-lottes, crt-hyllian or fsr over the picture. [More](#render-scale)
- **An upscaled texture pack and redrawn menu text.** You build both from
  your own game files: the HUD, the menus, the tracks and the cars
  upscaled, and the menus' text redrawn sharp. [More](#texture-pack-and-menu-text)
- **Analog throttle and brake on the triggers.** New players start with
  the triggers on accelerate and brake, and Analog pedals makes a light
  press give light throttle. [More](#analog-pedals)
- **An in-game menu.** F10, or Back+L3 held on a pad, opens every option
  over the running game; most apply at once. [More](#the-in-game-menu)

## Get started

You need your own copy of the game: there is no game data or game code
in this repository or its releases. Everything the builder makes from it
stays on your machines.

<!-- xbr:readme:download -->
> [!TIP]
> **Get the builder:** download the wizard for your computer from the
> [latest release](https://github.com/apexJCL/automodellista-recomp/releases/latest),
> point it at your own disc image, and it builds and installs the game for you.
>
> | Your computer | Download |
> |---|---|
> | Windows 10 or 11 (x86-64) | `automodellista-wizard-<version>-windows-x64.zip` |
> | Mac (Apple silicon) | `automodellista-wizard-<version>-macos-arm64.zip` |
> | Steam Deck or Linux PC | `automodellista-wizard-<version>-linux-x64.tar.gz` |
<!-- /xbr:readme:download -->

<!-- xbr:readme:release -->
> [!IMPORTANT]
> **Supported game version.** This port is built for one release of
> Auto Modellista only:
>
> | | |
> |---|---|
> | Title | auto modellista |
> | Title ID | `0x4343000E` |
> | Region | region-free |
> | Version | 2 |
> | `default.xbe` sha256 | `581b44ace4726240610ab506147fc4277f9f07ab478f314efb047fb3b5a59378` |
>
> The wizard checks your copy on its Dump page before it builds; by hand,
> `./automodellista fingerprint /path/to/your/disc.iso` says the same. Another
> region or version is **not supported**: it warns "another release", and
> the game may crash or misbehave. A modded copy warns too.
<!-- /xbr:readme:release -->

## How the builder works

<!-- xbr:readme:wizard -->
- Checks your computer and fetches the build tools it needs, each download
  checked against a known checksum. It sends nothing of yours.
- Checks your disc image or game folder, and says before building when it
  is another release or a modded copy.
- Builds an installer for this computer, or for another one: a Windows setup
  program, a Mac app (`.dmg`) or a Steam Deck bundle that adds the game to
  Steam.
- Lets you pick the basic options before building:
  - Render scale
  - Texture pack
  - Start fullscreen
- Makes small updates for a device that already has a build, and reuses
  most of the work when you build again.
<!-- /xbr:readme:wizard -->

Step by step, with the SmartScreen and Gatekeeper prompts, and the by-hand
route: [docs/playing.md](docs/playing.md#build-the-game).

## Status

**Released and playable.** From the title screen to the race: the menus,
the course, car and tuning screens, and races on Suzuka and the U.S.
speedway run with sound, at 4:3 or widescreen. Nobody has played a full
season on the port yet: if something stops you, [report it](#report-a-bug).

| You play on | What the wizard builds | Graphics | State |
|---|---|---|---|
| Windows 10 or 11 (x86-64) | the Windows wizard: a setup program | Direct3D 11 | Plays from the title to a race; races on Suzuka and the U.S. speedway checked. |
| Steam Deck, or a Linux PC (Proton) | the Linux wizard: a Steam Deck bundle that adds the game to Steam | Direct3D 11 (DXVK) | Plays from the title to a race. |
| Mac (Apple silicon) | the Mac wizard: a Mac app (`.dmg`) | Metal | Plays from the title to a race, built from source; the Mac app is not tried by hand yet. |
| Steam Deck, or a Linux PC (native, testing) | not in the wizard yet; built by hand | Direct3D 11 over Vulkan (DXVK-native) | Tested by hand on a Steam Deck: plays, with the trigger and pedal mods; details in [docs/playing.md](docs/playing.md#platforms). |

**Release 2026.12.2** added the texture pack and the redrawn menu text,
the triggers on the throttle and the brake for new players, Analog
pedals, and Handling: JP original. 2026.12.1 put the gauge cluster and
the menus' TV at the screen edges on a wide screen. Every change:
[CHANGELOG.md](CHANGELOG.md).

Top known issues (all of them: [docs/playing.md](docs/playing.md#known-issues)):

- Play past the first races is not checked yet: expect crashes, and
  report them.
- On a wide screen with the HUD mod on, the replay's panels stay in the
  middle 4:3 area.
- Handling: JP original is checked on pads only; a run on a real
  steering wheel is still to come.

## Features in detail

### The in-game menu

F10 on the keyboard (Guide+A, or Back+L3 held on a pad) opens a menu over
the game while it keeps running. Its pages include Render (scale,
aspect, filtering), Shaders, Pack (the texture pack), Audio (volume),
Mods, Stats, Controls, Saves and Files. Most settings apply at once; Save
keeps what you changed.

![The in-game menu's Render page over a Time Attack run at Suzuka, 16:9](docs/images/menu.png)

### Mods and enhancements

Every mod is off, or at the Xbox's setting, unless the table says
otherwise (the HUD at the screen edges, and the triggers). Open the
in-game menu, go to the page in the table and change the option; most
apply at once, and Save keeps them for the next start. The wizard also
asks for the render scale before it builds.

| Mod | Menu page | What it does | Default |
|---|---|---|---|
| **Render scale** | Render | Draws the 3D at a whole multiple of the Xbox's 640x480, with no fixed top: sharper, slower. | 1 |
| **Language** | Game | The language the game is told the console is set to: English, Japanese, German, French, Spanish or Italian. The help lines and the garage mail follow it; the menus' labels stay English (from the next start). | English |
| **Aspect ratio** | Render | Widescreen: 16:9, 16:10 or 21:9 show more at the sides instead of stretching the picture (from the next start). | 4:3 |
| **Anisotropic filtering** | Render | Sharper ground and walls seen at a slant: 2, 4, 8 or 16. | 0 |
| **Overscan crop** | Render | Crops the border an old TV hid, and zooms the rest (4:3 only). | 0 |
| **2D on guest grid** | Render | Keeps 2D art on the Xbox's pixel grid at render scale 2 and up, so tiled menus and HUD show no seams. | off |
| **Scaling filter** | Render | How the picture is stretched to the window: nearest is crisp, linear smooth, integer whole multiples only. | nearest |
| **HUD margin** | Render | Pulls the HUD in from the screen edges on a wide picture (0 to 64). | 0 |
| **Profile** | Shaders | A shader over the picture: crt-lottes, crt-lottes-fast or crt-hyllian for an old TV's look, fsr to upscale. | Off |
| **Texture pack** | Pack | Larger textures for the HUD, the menus, the tracks and the cars, from a pack you build from your own game files. | none |
| **HUD at the screen edges** | Mods | On a wide screen, the race HUD's position, lap times, lap count, course map and gauge cluster (tachometer, gear and speed) move out to the edges, and the menus' TV widens to both edges. | on |
| **Triggers accelerate and brake** | Mods | A new player starts on the game's controller type C: the right trigger accelerates and the left brakes (from the next start). | on |
| **Analog pedals** | Mods | Partial throttle and braking from a pad's triggers, as a wheel's pedals; dead zone and response curve. | off |
| **Direct wheel steering** | Mods | A bound steering wheel turns the car's wheels directly, on the game's own wheel path, with no stick dead zone; game or fixed-ratio response. Only with a wheel bound. | on |
| **Wheel force feedback** | Mods | The car's forces on a force feedback wheel, as the PS2 game's GT Force: centring, tyre pull, road, kerbs and hits, a light wheel in the air (from the next start). Only with a wheel bound. | on |
| **Handling: JP original** | Mods | The original Japanese PS2 release's handling in place of U.S. Tuned, from the next race; the game is then *Auto Modellista: International*. | off |

### Render scale

The Xbox drew every game at 640x480. Render scale 3 draws the 3D at
1920x1440; Render > Render scale changes it while you play.

![The Viper and the rev counter at render scale 1, as on the Xbox, and at render scale 3: the jagged edges on the car body and the road lines go smooth](docs/images/pair-scale.png)

### Aspect ratio

Render > Aspect ratio > 16:9 keeps the game's height of view and shows
more at the sides; it takes effect at the next start.

![The main straight at 4:3 and at 16:9, where the wider view shows more of the track at both sides and the HUD moves out to the edges](docs/images/pair-aspect.png)

### Anisotropic filtering

Render > Anisotropic filtering > 16 keeps a texture sharp where it runs
away from the camera, as a road or a floor does.

![The grid's road markings at render scale 3 with anisotropic filtering 0, as on the Xbox, and 16: the far road markings and skid marks stay sharp instead of fading into blur](docs/images/pair-aniso.png)

### Overscan crop

A still shows only a zoom. Its origin: a TV of the time hid a band around
the picture, so console games kept their HUD away from the border, and
some left junk there. Overscan crop cuts that band and fills the window
with the rest. It works at 4:3 only.

### 2D on guest grid

Above render scale 1 the 3D gets sharper, but 2D art made of tiles (menus,
the HUD, fonts) can show thin seams where the tiles meet, because each tile
now samples between the Xbox's pixels. This keeps 2D on the Xbox's own
pixel grid, as at scale 1: no seams, blockier 2D art.

*No picture here: auto modellista draws its menus and race HUD as whole
sprites with no tiled edges, so at render scale 3 they look the same with
the option off and on. The option is there for games whose 2D art is built
from tiles that open seams at higher scales.*

### Scaling filter

The Xbox drew for a TV; a window is larger, so the picture is stretched to
fit. Nearest keeps every pixel sharp, linear blends them for a softer
picture, and integer scales by whole multiples only, with a border, so
every pixel is the same size.

![The grid at Suzuka stretched to a full screen with the nearest filter, as on the Xbox, and a second later with linear](docs/images/pair-filter.png)

### HUD margin

With HUD at the screen edges on a wide picture, the HUD sits at the very
edge of the screen. HUD margin pulls it back in, in steps of 4 of the
Xbox's pixels, for a TV that crops its border or for a picture that reads
better nearer the middle.

![The main straight at 16:9 with HUD margin 0, and with 32, the lap times and the lap count pulled in from the edges](docs/images/pair-hud-margin.png)

### Profile

Shaders > Profile > crt-lottes draws the picture like an old TV, with
scanlines and a shadow mask; crt-hyllian is another look, and fsr is
AMD's upscaler instead. The Shaders page tunes each one, and saves a
chain of them as a profile of your own.

![The grid without a shader and with crt-lottes: scanlines and a shadow mask over the whole picture](docs/images/pair-crt.png)

### HUD at the screen edges

The game placed its race HUD for a 4:3 TV. On a wide screen, Mods > HUD
at the screen edges moves the position, the lap times, the lap count, the
course map and the gauge cluster (the tachometer, the gear and the speed)
out to the edges, and widens the menus' TV to both edges with its rounded
corners kept. It does nothing at 4:3, and is on by default because at 4:3
it draws the stock frame.

![The main straight at Suzuka at 16:9 with the HUD in the 4:3 middle, and with the lap times, lap count, course map and gauge cluster out at the edges](docs/images/pair-hud-edges.png)

### Triggers accelerate and brake

The Xbox started a new save on controller type A: A accelerates and X
brakes. The game's own type C, the layout racing
games use today, was one pick away in its controller settings. With this
mod on, a player with no save starts on type C: the right trigger
accelerates, the left brakes, the left stick steers. A save keeps the type
it chose, so an older save stays on its layout until you pick type C in
the game's controller settings; a new player's first save stores type C.
On the keyboard (off by default except on a Mac; see the gotchas below),
3 accelerates and 1 brakes. Mods > Triggers accelerate
and brake > off keeps new players on type A, from the next start.

The triggers stay on or off, as the game reads a pad: past a quarter of
their travel is full throttle. For gradual pedals, turn on Analog pedals.

### Analog pedals

The game reads how far a steering wheel's pedals are pressed, but on a
pad it turns the accelerator and the brake into switches: past a quarter
of the travel, the car ramps to full throttle in about a fifth of a
second. Mods > Analog pedals > on makes the triggers work like a wheel's
pedals, so a light press gives light throttle or braking. Its page sets
the dead zone (how far a trigger travels before the pedal moves) and the
response curve (1 is linear; higher gives finer control early in the
travel).

It needs the triggers on the throttle and the brake (controller type C,
above). A keyboard key, or a button that is only on or off,
drives exactly as without the mod, and replays and ghosts show the lap as
you drove it.

### Steering wheels

Bind a wheel on the menu's Controls page (Wheels and joysticks); its own
Wheel page then sets the rotation, the steering lock, the force feedback
strength and the centring. Two mods do the game's side, and both do
nothing until a wheel is bound:

- **Direct wheel steering** puts the wheel on the game's own wheel path,
  as the Xbox wheel had it: the rim's whole travel steers, with none of
  the stick's dead zone. Response `game` spans the game's lock, which
  narrows with speed; `fixed` gives a car's steering ratio. It works with
  the U.S. and the JP handling. The Wheel page's Steering mode, Pad, puts
  the wheel back on the stick.
- **Wheel force feedback** rebuilds the PS2 release's GT Force feedback,
  which the Xbox release dropped: the centring from the front tyres (or
  the JP release's, in a JP race), the tyres' pull that goes light as the
  front slides, the bumps, kerbs and rough ground, jolts on wall and car
  hits, and a light wheel in the air. Outside a race and in the pause menu
  the wheel just centres. Off, the wheel gets the game's pad rumble.

Neither has been tried on a physical wheel yet: the forces are checked on
recorded runs. If a wheel pulls the wrong way, set Invert force on its
Wheel page, and report it.

### Handling: JP original

The Xbox release drives with the "U.S. Tuned" physics of the U.S. PS2
release. The original Japanese PS2 release handles differently: more
grip through fast corners, less steering lock at speed, a slower
steering wheel on the d-pad, a smaller weight transfer and its own tyre,
brake and engine numbers. Mods > Handling: JP original > on brings that
handling to the Xbox game, with its cars and courses. It takes effect at
the next race, and off, the game is unchanged.

![The in-game menu's Mods page with Handling: JP original picked, below the HUD, trigger and pedal mods](docs/images/menu-mods.png)

- **What it ports:** the JP release's car dynamics, tyre grip, weight
  transfer, brakes, engine and rev control, and steering, each car's JP
  engine and gearing data, and the JP stock tyres and brakes. The nine
  cars new on the Xbox (the Acura, Hyundai, Chevrolet, Ford, Dodge and
  Shelby cars) run the JP grip, steering, dynamics and brakes but keep
  their Xbox car data (power, gearing, weight) and drivetrain (traction
  control, revs and rev limiter; a setting picks another), since the JP
  release never tuned them
  ([docs/playing.md](docs/playing.md#jp-handling-opt-in) lists them).
  Computer drivers keep the Xbox's driving.
- **You need only the Xbox game:** the JP handling tables come with the
  port. If you own the JP disc, its executable is an optional
  cross-check of those tables ([docs/playing.md](docs/playing.md#jp-handling-opt-in)
  has the steps); the mod runs on its own tables either way.
- **How close it is:** measured against the JP disc, the DC5 runs 0 to
  100 km/h in 2.92 s, as on the disc; a lane change takes 16.0 to 16.6 m
  against the disc's 16.1 to 16.6 m; and lap times on Suzuka with three cars
  come within 1% of the disc's.
- **The left stick** steers as the PS2 stick did: nothing in the first
  third of its tilt, then evenly to full lock, and its whole tilt counts,
  so a diagonal steers further than sideways alone. The mod's page
  (Mods > Handling: JP original, A) changes that live, even mid-race: Stick
  steering picks ps2 (the default), xbox (the Xbox game's own curve) or
  custom, with your own stick dead zone, response curve and full-lock
  point. The d-pad steers the same either way.
- **Records:** while it is on, time attack records go to a separate JP
  set, so the game's save keeps the U.S. Tuned times and the two never
  mix.
- **System link races always run U.S. Tuned:** both consoles must drive
  the same physics, and a message says so when such a race starts.
- **Auto Modellista: International:** while it is on, the title logo
  reads "international" where it read "U.S.-tuned" (redrawn from your own
  game's logo), the title call says "Auto Modellista!" without "U.S.
  tuned", and the window and the menu carry the name. The opening movie's
  last shot still shows the U.S.-tuned logo.

![The title screen with the mod off, the Xbox's U.S.-tuned logo, and on, the international logo](docs/images/pair-jp-handling.png)

### Texture pack and menu text

At render scale 2 or more the 3D is sharp, but the textures are still the
game's own, stretched. A texture pack replaces them with larger ones: the
HUD, the gauges and the font through xBR at 4x, the menu art at 2x, and
the tracks and cars through Upscayl. The menus' captions and help lines
are drawn at run time, so a glyph file redraws them sharp instead. You
build both from your own game files; no pack is distributed, and it stays
on your machines like the game.

**With the wizard:** on its Options page, set Texture pack to `ui`. The
wizard builds the pack for the menus, the HUD and the text (about 2.6 GB,
and some extra build time) and puts it in your bundle, already turned on.
Play at render scale 2 or more: at 1 the larger textures have no pixels to
show in. The menu's Pack page turns it off and on again.

**By hand (advanced):** for the tracks and the cars too, or the menus'
text redrawn sharp. You need [uv](https://docs.astral.sh/uv/getting-started/installation/),
Python 3.9 or newer and git installed and on your PATH (on Windows:
`winget install --id=astral-sh.uv -e` and `winget install --id=Git.Git -e`,
plus Python from python.org; on a Mac: `brew install uv git`; on Linux:
the uv install script from its page, or your distribution's uv
package);
the wizard keeps its own copies in its tools folder, which a terminal does
not see.

1. Build the game once with the wizard. Its build folder (the one you
   picked; by default `%LOCALAPPDATA%\automodellista-recomp` on Windows,
   `~/Library/Application Support/automodellista-recomp` on a Mac,
   `~/.local/share/automodellista-recomp` on Linux and the Steam Deck)
   now holds a `src` folder: open a terminal there. On Windows, open `src`
   in Explorer, type `cmd` in the address bar and press Enter. On a Mac or
   Linux: `cd "<build folder>/src"`.
2. Build the pack (`./automodellista` in place of `automodellista.cmd` on
   a Mac or Linux):

   ```
   automodellista.cmd enhance textures build --preset ui
   ```

   `--preset all` adds the tracks and the cars (about 3.5 GB); it needs
   [Upscayl](https://upscayl.org), named as
   [docs/playing.md](docs/playing.md#texture-pack) shows.
3. The pack is `dist\enhance\textures\textures.pack` inside `src`. Copy
   it into a `textures` folder beside the game's `config` folder (make the
   folder if it is not there):

   | Platform | Copy `textures.pack` to |
   |---|---|
   | Windows | `%LOCALAPPDATA%\AutoModellista\textures\` |
   | macOS | `~/Library/Application Support/AutoModellista/textures/` |
   | Steam Deck (Proton) | `~/Games/AutoModellista/textures/` |
   | Linux native, installed with `install.sh` | `~/Games/AutoModellista-linux/textures/` |

4. Start the game, open the menu (F10, or Back+L3 on a pad), go to the
   Pack page and pick `textures.pack`. Use render scale 2 or more.
5. Optional, the menus' text redrawn sharp: run
   `automodellista.cmd enhance glyphs`, copy
   `dist\enhance\glyphs\glyphs.xrgl` into the same `textures` folder, and
   add these two lines to `config\config.toml` (it applies at the next
   start):

   ```toml
   [textures]
   glyphs = "glyphs.xrgl"
   ```

More detail: [docs/playing.md](docs/playing.md#texture-pack).

![The gauge cluster at render scale 3 without the pack, its digits and dial stretched from the Xbox's pixels, and with the pack, the same art redrawn at 4x](docs/images/pair-texpack.png)

### Showcase

Time Attack at Suzuka, 16:9 at render scale 3, with a texture pack built
from the game's own files.

![The Viper on the start line at Suzuka as the countdown reaches 1, the lap times at the left edge and the gauge cluster at the right](docs/images/still-grid.png)

![Second gear off the line at 48 km/h, toward the auto modellista bridge over the main straight](docs/images/still-launch.png)

![166 km/h in fourth into the first corner, speed lines across the sky and the Ferris wheel ahead](docs/images/still-speed.png)

## Build requirements and common gotchas

- About 15 GB free for the build, plus room for the installer.
- A Windows 10 or 11 PC, an Apple silicon Mac, or a Steam Deck or Linux PC
  (in Desktop Mode on the Deck).
- An internet connection for the first build (the tools download once).
- Your copy is the supported version (the box above).

The failures players hit most:

- **"Another release":** your disc is another region or revision than the
  one this port is made from. The build may stop, or the game misbehave.
- **Mac: "the app is damaged" or cannot be opened:** that is Gatekeeper.
  Right-click the app and pick Open, once.
- **Steam Deck: the first launch shows only a notice for a few minutes:**
  it is downloading Proton; the notice closes when the game starts.
- **The game takes no input:** a controller drives it; the keyboard is off
  by default except on a Mac. To play on the keyboard, add these lines to
  `config/config.toml` in the game's data folder:

  ```toml
  [input]
  keyboard = true
  ```

  On a Steam Deck, start the game from its Steam entry (the wizard adds
  one), not from its folder: only then does Steam hand the Deck's controls
  to the game.

The rest: [docs/playing.md](docs/playing.md#troubleshooting).

## Report a bug

[Open a bug report](https://github.com/apexJCL/automodellista-recomp/issues/new?template=bug_report.yml):
the form asks for what I need (your game version, the build version, where
you play, your settings and the logs). Never attach game files, a disc
image, a save or a built bundle. Problems with the wizard or the `./automodellista`
commands themselves go to
[xboxrecomp-cli's issues](https://github.com/apexJCL/xboxrecomp-cli/issues).

## More documentation

| Document | For |
|---|---|
| [docs/playing.md](docs/playing.md) | building by hand, installing, the options, the in-game menu, known issues, troubleshooting |
| [docs/developers.md](docs/developers.md) | how the port works, building from source, the toolchain and its pins, contributing |
| [CHANGELOG.md](CHANGELOG.md) | what changed for players in each release |

**Sister project.** [BLiNX 2: Masters of Time & Space](https://github.com/apexJCL/blinx2-recomp)
is recompiled with the same toolkit and build wizard, and is the furthest along.

## Legal

This repository contains **no game data and no game code**: no game files,
assets or saves, and no lifted (recompiled) game code. `src/recomp/gen/` is
generated on your machine by the pipeline and is never committed.

To build it you need your own legally obtained copy of Auto Modellista.
The game and its assets belong to their respective owners; this project
is not affiliated with them. A bundle made by `automodellista package`
contains your copy of the game and code generated from it: it is for
your own machines only, and is not yours to redistribute.

### License and credits

MIT, see [LICENSE](LICENSE). Parts of `src/main.c`, `src/recomp_manual.c`
and `CMakeLists.txt` started from xboxrecomp's MIT-licensed new-game
templates; the license file carries that notice too. The toolkit that the
build links in statically carries LGPL-2.1 APU code extracted from xemu: if
you distribute a built binary, read [NOTICE](NOTICE) first.

Built on [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) by sp00nz,
through the [apexJCL/xboxrecomp](https://github.com/apexJCL/xboxrecomp) fork, and on
[xboxrecomp-cli](https://github.com/apexJCL/xboxrecomp-cli).
