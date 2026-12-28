# Environment variables

The runtime reads every variable through one table, `RECOMP_ENV_KEYS` in the
toolkit's `src/platform/recomp_env.h`, once at startup; the toolkit's own keys
are documented there (`RECOMP_TRACE=help` or `RECOMP_DEBUG=help` prints the
whole table). This page lists what this game adds in
`src/env/recomp_env_game.h`, which the toolkit table pulls in when the
`recomp_env` target defines `RECOMP_ENV_HAVE_GAME_KEYS` (CMakeLists.txt sets
it), and the toolkit keys whose meaning here depends on this game's HUD
table.

## Toolkit defaults this game changes

`RECOMP_ENV_GAME_DEFAULTS` in `src/env/recomp_env_game.h` sets these toolkit
keys when neither the variable nor its old spelling is set; setting the
variable still wins (`=0` is the A/B). `RECOMP_VBLANK` is the exception: as in
BLiNX 1 and KUF, `src/main.c` sets it before the runtime starts, and an
explicit value still wins.

| Name | Default here | Why |
|---|---|---|
| `RECOMP_GUEST_LOCK` | `1` | CRI's ADX manager keeps its threads apart by thread priority and SuspendThread alone, which host threads running side by side break: the boot froze in the ADX lock, or the mwidle wake gave up ("1060102 adxm_goto_mwidle_border") and the game halted. One guest thread at a time is the console's one CPU. Alone it still hung 3 of 6 headless Mac runs |
| `RECOMP_DEBUG=guest_sched` | `1` | with the lock, the guest CPU follows the title's thread priorities and counts another thread's suspend: 6 of 6 headless Mac runs passed. A Deck (Proton) run of the PC-built exe reached the race with no ADX error; the native PC D3D11 run is a task in `openspec/changes/bootstrap/tasks.md` |
| `RECOMP_DISPATCH_GATE` | `1` | the one-CPU DISPATCH gate, as in BLiNX 1, BLiNX 2 and Burnout 3: a title thread at DISPATCH_LEVEL and a DPC never run at once, as on the console. Without it XAPI's USB DPC (sub_002BA3C0) walked an endpoint's TD chain while a title thread cancelled a transfer on it, and its error-retire loop (sub_002B9F67) never ended: the timer thread at 100% of a core, no more frames, the audio ring looping, at a menu change (2 hangs in about 60 phone boots without it, none in 24 with it and two cores kept busy). `=0` is the A/B |
| `RECOMP_VBLANK` | `paced` | the 60 Hz vblank schedule. Since toolkit v0.16 `1` is the plain tick, which ran at about 42 Hz on the Mac and slowed play and the race-start audio; `=0` turns the vblank thread off |

## Config

| Name | Meaning | Read at |
|---|---|---|
| `RECOMP_HUD` | `mods."hud.enable"`: `off` or `on` (default, `packaging/config.default.toml`); enhancements layer only. `on` turns on the `hud` mod (`src/hud_mod.c`, openspec change am-widescreen): on a wide `display.aspect` the race HUD moves to the frame's edges as `config/hud.toml` says. At 4:3 the mod inits and its hooks run but change nothing, its guest block included. Set by env, the setting is read-only on the Mods page | `src/hud_mod.c` |
| `RECOMP_TRIGGERS` | `mods."triggers.enable"`: `off` or `on` (default, `packaging/config.default.toml`); enhancements layer only, read at start. `on` turns on the `triggers` mod (`src/triggers_mod.c`, openspec change am-trigger-layout): when the game sets a new player's controls at boot (sub_000E7360) it puts in controller type C (the right trigger accelerates, the left brakes) from the game's own preset table instead of type A. A save loaded after that keeps its own type. Its built-in default is `off` (the descriptor's `def` is 0): only `config.default.toml` turns it on, so a run with `RECOMP_CONFIG=none` (goldens, benches) is stock with no key, and `RECOMP_TRIGGERS=off` forces stock anywhere | `src/triggers_mod.c` |
| `RECOMP_PEDALS` | `mods."pedals.enable"`: `off` (default) or `on`; enhancements layer only. `on` turns on the `pedals` mod (`src/pedals_mod.c`, openspec change am-analog-pedals): for a human player on a pad, the analog button bound to accelerate or brake (normally a trigger) sets the throttle (player+0x12A) and the brake (+0x12B) on the game's 0..127 scale, instead of the stock on/off ramp. Wheels, the computer's cars and digital buttons keep the stock code. Set by env, the setting is read-only on the Mods page | `src/pedals_mod.c` |
| `RECOMP_PEDALS_DEAD_ZONE` | `mods."pedals.dead_zone"`: percent of trigger travel, 0 to 50 (default 8), before the pedal moves | `src/pedals_mod.c` |
| `RECOMP_PEDALS_CURVE` | `mods."pedals.curve"`: the response exponent, 0.5 to 3.0 in steps of 0.1 (default 1.0, linear). Above 1, the start of the travel gets finer steps | `src/pedals_mod.c` |
| `RECOMP_AM_WHEEL_STEER` | `mods."wheel_steer.enable"`: `off` or `on` (default, `packaging/config.default.toml`), as words: another value, `0` included, leaves the default, `on`; enhancements layer only, live. `on` turns on the `wheel_steer` mod (`src/wheel_steer_mod.c`): for a human's car whose port has a bound steering wheel in direct steering mode (the toolkit's Wheel page; its default, auto, is direct while this mod is on), steering_func (0xD0BD0) runs the game's own wheel path for the call (the pad's device 4, its x from the wheel), so the rim's whole travel steers with no stick dead zone, under both the U.S. and the JP handling. Pads, touch, the pad mode and runs with no wheel are unchanged | `src/wheel_steer_mod.c` |
| `RECOMP_AM_WHEEL_STEER_RESPONSE` | `mods."wheel_steer.response"`: `game` (default): the wheel's steer (its angle over half the steering lock) times the game's lock, which narrows with speed, as the Xbox's own wheel; `fixed`: the rim's angle over `ratio`, held to the game's lock. Live | `src/wheel_steer_mod.c` |
| `RECOMP_AM_WHEEL_STEER_RATIO` | `mods."wheel_steer.ratio"`: with `response` `fixed`, degrees of rim per degree of the front wheels, 5 to 30 in steps of 0.5 (default 15) | `src/wheel_steer_mod.c` |
| `RECOMP_AM_WHEEL_FFB` | `mods."wheel_ffb.enable"`: `off` or `on` (default), as words: another value, `0` included, leaves the default, `on`; enhancements layer only, read at start (the force driver is claimed at init, so the Mods page's switch takes effect at restart). `on` turns on the `wheel_ffb` mod (`src/wheel_ffb_mod.c`): each frame a human drives a race with a bound wheel that has a force output, the car's forces go to the wheel through the toolkit's `ffb_set` and `ffb_jolt` (mod API v17): the PS2 GT Force's spring (U.S. or JP), a self-aligning torque from the front slip, the game's rumble request and the rough surfaces as vibration, jolts on wall and car hits, and a light wheel in the air and on low grip (`docs/wheel-ffb-reference.md`). Outside a race, in the pause menu and in replays the forces ease out and the toolkit's own centring holds the wheel. `off`: the toolkit's default, the game's pad rumble on the wheel and its centring spring. The player's Wheel page rows (Strength, Spring, Damper, Rumble, Invert) scale it | `src/wheel_ffb_mod.c` |
| `RECOMP_AM_WHEEL_FFB_SPRING` | `mods."wheel_ffb.spring"`: the centring spring. `auto` (default): `jp` in a JP handling race, `us` otherwise. `us`: the U.S. game's, centred on where the front tyres travel (steer plus slip), stiffer with front slip up to 20 degrees, light again by 40; past 40 degrees of front slip it holds the plain centring (100 of 255) where the PS2 pinned the rim to a stop. The centre follows the tyres only while `wheel_steer` steers the car (the rim then maps linearly to the front wheels); on the pad path (the Wheel page's Pad mode, `wheel_steer` off) it centres straight with the same stiffness. `us_ps2`: the U.S. spring exactly as the PS2 binary wrote it, its slide branch included (past 40 degrees the centre goes to the stop on the tyres' side at 127: a yank to full lock on a wheel with a hardware spring). `jp`: the JP game's, from the wheel's own position, stiffer with speed from 60 km/h. `off`: no spring from the game (the aligning torque alone). Live | `src/wheel_ffb_mod.c` |
| `RECOMP_AM_WHEEL_FFB_ALIGNING` | `mods."wheel_ffb.aligning"`: the front tyres' self-aligning torque, 0 to 100 percent in steps of 5 (default 50): it grows with the front slip to a peak at 7 degrees and falls to a quarter in a slide, with the speed up to 100 km/h and with the front axle's load | `src/wheel_ffb_mod.c` |
| `RECOMP_AM_WHEEL_FFB_ROAD` | `mods."wheel_ffb.road"`: 0 to 100 percent (default 100) of the vibration: the game's rumble request (bumps, kerbs, walls, the rev limit, car hits) as the PS2's sine, and the rumble level of the surface under the front wheels as a finer texture | `src/wheel_ffb_mod.c` |
| `RECOMP_AM_WHEEL_FFB_HITS` | `mods."wheel_ffb.hits"`: 0 to 100 percent (default 100) of the jolts: a new wall level in the rumble request, or the car hit flag (player+0x14E) rising with its size (+0x4AC) | `src/wheel_ffb_mod.c` |
| `RECOMP_AM_WHEEL_FFB_LIGHT` | `mods."wheel_ffb.lightness"`: `off` or `on` (default), as words (`0` leaves `on`): the spring and the torque drop to a fifth with all four tyres off the ground, and follow the front surfaces' grip over the road's (down to 40 percent) | `src/wheel_ffb_mod.c` |
| `RECOMP_AM_JP_HANDLING` | `mods."jp_handling.enable"`: `off` (default, `packaging/config.default.toml`) or `on`; enhancements layer only. `on` turns on the `jp_handling` mod (`src/jp_handling/`, openspec change am-jp-handling): each race from the next one runs the JP release's routines in place of the U.S. Tuned ones (the tyre grip, the dynamics, the weight transfer, the brakes, the engine, the steering), on the JP tables bundled with the game (`src/jp_handling/jp_bundle.c`), and each car's JP engine and gearing words go into the guest's `*_status` structs while a JP race runs and back once the cars stop. While it is on, the time attack records are the JP set, kept in `jp/jp_records` beside the saves and never in the game's save (which keeps the U.S. Tuned times); a system link race always runs U.S. Tuned. Nothing is needed from the JP disc | `src/jp_handling/jp_mod.c` |
| `RECOMP_AM_JP_STICK` | `mods."jp_handling.stick"`: how the left stick steers in a JP race (task 4.5); the d-pad, a wheel, a U.S. race and the mod off never read it. `ps2` (default): the JP disc's read. The stick's whole tilt (the magnitude of x and y, each scaled onto the PS2 stick's 0..127) past 40 of 127 (about 31%), then evenly to full lock, and right or left by the angle's half, so a diagonal steers further and straight up steers right. `xbox`: the Xbox game's own curve, the x alone past its dead zone. `custom`: the PS2's read with the three settings below; at their defaults it is `ps2` exactly. Live | `src/jp_handling/jp_mod.c` |
| `RECOMP_AM_JP_STICK_DEAD_ZONE` | `mods."jp_handling.stick_dead_zone"`: with `stick` `custom`, percent of the stick's tilt, 0 to 50 (default 31, the PS2's 40 of 127), before the wheels turn; rounded up to the PS2 stick's next step | `src/jp_handling/jp_mod.c` |
| `RECOMP_AM_JP_STICK_CURVE` | `mods."jp_handling.stick_curve"`: with `stick` `custom`, the response exponent on the tilt past the dead zone, 0.5 to 3.0 in steps of 0.1 (default 1.0, linear as on the PS2). Above 1, the first part of the tilt gets finer steps | `src/jp_handling/jp_mod.c` |
| `RECOMP_AM_JP_STICK_FULL_LOCK` | `mods."jp_handling.stick_full_lock"`: with `stick` `custom`, percent of the stick's tilt, 50 to 100 (default 100, the stick's edge), at which the wheels reach full lock; at least one step past the dead zone | `src/jp_handling/jp_mod.c` |
| `RECOMP_AM_JP_XBOX_CARS` | `mods."jp_handling.xbox_cars"`: the drivetrain of the nine Xbox-only cars (the Acura, Hyundai, Chevrolet, Ford, Dodge and Shelby cars) in a JP race; the JP release's cars, a U.S. race and the mod off never read it (design D9.1). `xbox` (default): the Xbox's traction control and engine brake (`driving_force_control`), `rpm_control_for_speed`, `rev_control` and free-rev step. `xbox_traction`: the Xbox's traction control, `rpm_control_for_speed` and `rev_control`, under JP's free-rev step. `jp_engine`: JP's traction control, rpm and rev limiter on the car's Xbox gearing. `xbox_engine`: JP's traction control, the Xbox's rpm, rev limiter and free-rev step. Read at each race start | `src/jp_handling/jp_mod.c` |
| `RECOMP_AM_JP_ELF` | `mods."jp_handling.elf"`: optional, a cross-check only. The path of your own JP ELF, `SLPM_651.24` from the JP disc (SLPM-65124; 4,733,188 bytes, its sha256 checked): when it is there, the mod compares the bundled tables with it once a run and logs one `[MOD jp_handling]` line if they differ (it runs on the bundle either way). Empty (default): `jp/SLPM_651.24` in the game's data folder, the emulated hard disk beside the saves that an update leaves alone (`RECOMP_HDD_DIR`, else `xboxrecomp/4343000e` under `%LOCALAPPDATA%` on Windows and `$XDG_DATA_HOME` or `~/.local/share` elsewhere), where `scripts/am_jp_import.py` copies it; then `<game files>/jp/SLPM_651.24` (a developer's tree, `RECOMP_GAME_FILES` or `game_files`). The Mods page's "JP tables" line says whether a file was found and matched | `src/jp_handling/jp_mod.c` |

## Trace

| Name | Meaning | Read at |
|---|---|---|
| `pedals` | `RECOMP_TRACE=pedals`: with the pedals mod on, one frame in 30, each pedal's `[MOD pedals]` lines: the XInput byte `v` and the target `t`, then the throttle, brake and speed (player+0x17C) after the game's step. The mod always logs the bound button's chain (slot, port, button, PS2 bit, analog source) once per change | `src/pedals_mod.c` |
| `wheel_steer` | `RECOMP_TRACE=wheel_steer`: with the `wheel_steer` mod steering, one `[MOD wheel_steer]` line per steered steering_func call: `f=` (the frame count of `[WHEEL_TEL]`), the wheel's steer and angle, the pad x the mod set, the lock, the angle the game made from it and the angle written | `src/wheel_steer_mod.c` |
| `wheel_ffb` | `RECOMP_TRACE=wheel_ffb`: one `[WHEEL_FFB]` line a frame per wheel while the `wheel_ffb` mod sends or a race runs: `f=` (the `[WHEEL_TEL]` frame count), the port, the gate, the spring in use, the inputs (speed, steer, lock, front slip, air frames, lightness, surface grip and rumble level) and the frame (force, spring stiffness and centre, damper, vibration and its Hz, jolt), with the wheel's angle, steer, mode and force caps. `scripts/am_wheel_tel.py csv` joins them onto the `[WHEEL_TEL]` rows as `ffb_*` columns | `src/wheel_ffb_mod.c` |
| `wheel_tel` | `RECOMP_TRACE=wheel_tel`: the wheel telemetry (`src/wheel_tel.c`), a diagnostic for the force feedback work. Only with this trace is the `wheel_tel` mod in the table (no Mods page entry, no settings). Each guest frame one `[WHEEL_TEL]` line on the player's car (`player_work` slot 0): the hold byte (0x899BE8, not the pause menu), the race state bytes (`mode`, +0x43, is 0 in the pause menu), the drive flags, the pad's device and x, speed, rpm, gear, pedals, the front wheels' steer angle and the lock, both axles' slip angles, loads, cornering forces and grips, the body slip and yaw rate, each wheel's surface row, contact byte and bump distance, the car hit flag and size, and the game's rumble request (+0x214, +0x218). `scripts/am_wheel_tel.py csv` turns a log into a CSV; the fields are in `docs/wheel-ffb-reference.md` | `src/wheel_tel.c` |
| `RECOMP_TRACE=jp_tel` | the `jp_handling` mod's telemetry (openspec change am-jp-handling, design D10), `[JP_TEL]` lines: each frame, the player's car (`player_work` slot 0): its id, gear, speed (km/h), rpm, yaw rate, slip angle, position, velocity in the car's frame and both axles' grips, the columns `scripts/am_pine_tel.py` reads from PCSX2; its tuning, as hex: its `car_info` slot (the parts and settings) and the unlock bits when they change (`info`, `unlocks`), and its player struct at the first frame it moves, the race's start (`player`); in both modes, so with the mod on, or off with the in-game menu enabled (the default), which inits it dormant. With the mod on, also: every 600 frames, how often each hook root ran per car and frame (`calls ... 0= 1= 2= 3+=`, task 1.1), and in a JP race the grips of every car twice a second, as the U.S. routine left them and as the JP port wrote them; at each swap of the time attack records, each course's best row (name, car, time in ms, the word after it) of the U.S. set and the JP set (`records us`, `records jp`, and `records jp-out` as the JP set goes to `jp_records`) | `src/jp_handling/jp_mod.c` |

## Toolkit keys the HUD mod reads

These rows are the toolkit's (`src/platform/recomp_env.h`); what they do
here depends on `config/hud.toml`.

| Name | Tier | Meaning here |
|---|---|---|
| `RECOMP_DISPLAY_ASPECT` | config | `display.aspect`: `4:3` (stock), `16:9`, `16:10`, `21:9`. Hor+ widens the course; anything wider than 4:3 activates the `hud` mod's table |
| `RECOMP_DISPLAY_HUD_ASPECT` | config | `display.hud_aspect`: `display` (default, the frame's edges) or a `W:H` from 4:3 up to the display aspect, where the left and right elements stop |
| `RECOMP_DISPLAY_HUD_MARGIN` | config | `display.hud_margin`: guest pixels, 0 (default) to 64, the edge elements move back in |
| `hud` | trace | `[hud.site]` per listed site, `[hud.unlisted]` for 2D draws past the 4:3 columns that no row names, `[hud.skew]` and `[hud.skip]` for calls the layer refused |
| `hud_capture`, `hud_capture_at` | debug | the mapping capture behind `./automodellista hud-map`: `hud_capture=DIR,hud_capture_at=FROM:COUNT`. The game's 2D has no vertex array, so its calls record through the mod's hooks (level 1), with the mod on: the call and its chain, no box (the mod's block is above the 64 MB the capture reads). With the mod off the hooks do nothing and those calls do not record |

## Toolkit keys the run-time text reads

These rows are the toolkit's too. What they do here depends on
`[enhance.glyphs]` in `game.toml` (openspec change am-runtime-text).

| Name | Tier | Meaning here |
|---|---|---|
| `RECOMP_TEXTURES_GLYPHS` | config | `textures.glyphs`: the glyph file `./automodellista enhance glyphs` builds from your game files (`dist/enhance/glyphs/glyphs.xrgl`; copy it to the textures folder). A bare file name is looked for in the `textures` folder beside the `config` folder, then in `<exe dir>/textures`, then beside the executable; a path is relative to the executable's folder. With it set and `render.scale` 2 or more, the glyph-cache pages (guest 0x80E92000 and the second page; the menus, the car descriptions, the help lines) are drawn from BIZ UDGothic Bold at the render scale, in English and Japanese, with each style's own palette. A cell the file lacks is scaled by xBR. Unset (the default) is stock. Not on GLES, and the CPU rasteriser ignores it too (it samples guest memory; the log says so) |
| `glyphs` | trace | a `[GLYPHS]` line per page composed: cells found, unknown (xBR), empty |
| `RECOMP_SYSTEM_LANGUAGE` | config | `system.language`: `ja` makes XGetLanguage (`sub_001799E1`) return 2, so the text takes the Shift-JIS path (`s20rm04.bin`); any other language takes the UTF-8 path (`cleB1020.bin`). The A/B for the Japanese set |

## iOS and iPadOS

There is no launcher script on iOS: the toolkit's entry
(`src/platform/ios_host.m`) does its work before `src/main.c` reads the
environment. It applies `Documents/config/launch.env`, then the app's
`launch.env.default` (from `packaging/ios/launch.env.default.ios`). Each key
is set only when it is unset, so an Xcode scheme or `devicectl
--environment-variables` beats both files, and the player's file beats the
defaults. Then it sets `RECOMP_GAME_FILES=Documents/game_files`,
`RECOMP_HDD_DIR=Documents/hdd`, `RECOMP_CONFIG=Documents/config/config.toml`
and `RECOMP_STDIO_LOG=Documents/logs/game-<time>.log`, each also only when
unset, and keeps the newest `LOG_KEEP` game logs. The defaults above
(`RECOMP_GUEST_LOCK`, `RECOMP_DEBUG=guest_sched`, `RECOMP_DISPATCH_GATE`,
`RECOMP_VBLANK`) apply
there as everywhere. iOS always presents on the display's refresh, and the
audio DSP is off there (no `RECOMP_APU_DSP`): the game plays the plain mix.
No key is new.
