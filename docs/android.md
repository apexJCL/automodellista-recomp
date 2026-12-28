# Auto Modellista on an Android phone or tablet (early)

You can build Auto Modellista for your own Android device on your own
Mac, Windows PC or Linux PC, and play it there with the on-screen touch
controls or a game controller. There is no download: no Play Store and no
APK from this project. Each player builds the app from their own copy of
the game, and the app never leaves their devices.

It is early. The Android build draws with OpenGL ES 3 where the device
has it, and otherwise with the CPU renderer, which is much slower. The
sound processor (DSP) runs the game's own mix and effects when setup could
build it (see below); otherwise a simpler mix plays.

## What you need

- A Mac with Apple silicon (and the Command Line Tools), a Windows PC
  (x86_64) or a Linux PC (x86_64). Setup downloads the Android SDK and
  NDK, a JDK when the computer has none from 17 to 27, and Rust for the
  sound processor, each pinned by checksum. The first build downloads
  about 2 GB and needs about 6 GB more disk.
- An arm64 device on Android 11 or later with 4 KB memory pages (most
  devices today). The game reserves 4 GB of address space when it starts;
  if the device cannot give it, the app says so and closes.
- USB debugging on (Settings > About > tap Build number seven times, then
  Developer options > USB debugging) and a USB cable.
- A game controller paired with the device is best. Without one, touch
  controls appear (see [Touch controls](#touch-controls)); a Bluetooth
  keyboard works as player 1. Back opens the game menu.
- Your copy of the game, checked and imported as in
  [playing.md](playing.md#build-the-game). That also builds the code the
  Android build compiles.

## With the build wizard

Pick "Android phone or tablet" on the Platforms page, tick "I accept the
Android SDK License Agreement" on Review, and build. When it is done, the
last page has an "Install on your phone" card: plug the phone in, tap
"Look for my phone", then "Install and copy the game". The steps below
are the same build on the command line.

## Build

```sh
./automodellista setup --android --accept-android-sdk-license
./automodellista analyze && ./automodellista recomp
./automodellista build android
```

The first line installs Google's Android SDK and NDK (in
`ANDROID_SDK_ROOT`, else `~/Library/Android/sdk` on a Mac,
`%LOCALAPPDATA%\Android\Sdk` on Windows, `~/Android/Sdk` on Linux) at the
versions the CLI pins, and builds SDL3, the sound processor, the launcher
icon (the title image from your own `default.xbe`, in
`build-android-icon/`, never committed) and a debug signing key
(`~/.android/debug.keystore`). `--accept-android-sdk-license` accepts
Google's SDK licence; leave it out to read the licence first. The second
line regenerates the game's code for the toolkit you build with. The
third makes `build-android/AutoModellista.apk`. On Windows, run
`automodellista.cmd` for `./automodellista`.

## Install and copy the game files

```sh
./automodellista android install
./automodellista android push-files
./automodellista android run
```

Unlock the phone, tick "Always allow from this computer" and tap Allow
when it asks "Allow USB debugging?". `push-files` copies `game_files/`
(about 1.5 GB) to
`Android/data/com.example.automodellista/files/game_files/` on the device.
If the app starts before the files are there, it shows the command to run
and waits. Saves, settings and logs stay in the same `files` folder.
Updating the app (`android install` again) keeps them; uninstalling it
deletes them.

The first launch opens on the Start page (render scale, aspect and the
common settings); Start game boots the game.

## Touch controls

With no controller connected, an on-screen pad appears over the game,
laid out for racing with controller type C (a new player's default, see
playing.md's Controls): the left stick (steering) large on the left, the
brake (LT) and the throttle (RT) at the bottom right, A, B, X and Y above
them, Black beside them and White at the top left, the D-pad and the right
stick small along the bottom, Back, Start and the menu button at the top
centre. Connect a pad and the controls vanish; switch it off and they come
back. The menu button opens the in-game menu (tap to pick, drag to
scroll).

The menu's Controls page has a Touch group: **Touch controls**, **Touch
opacity** and **Touch size**. To move, resize or hide single controls, put
a `[touch]` section in `files/config/config.toml` on the device (keys in
the toolkit's `docs/runtime/config.md`, Touch controls):

```toml
[touch]
layout.right_trigger = [0.90, 0.75, 160]   # x, y (0 to 1 across the safe area), size in points
```

## Tilt steering

Turn on **Tilt steering** in the menu's Controls page to steer by turning
the phone or tablet like a wheel; it is off until then. The way you hold it when
you turn it on, on the grid at each countdown and when you press **CENTRE** (a small
touch button at the top, shown while tilt is on) or **Re-centre** in the
menu is straight ahead. Either landscape works. The same group sets the
tilt for full lock (30 degrees by default), the dead zone, the smoothing
and invert. Tilt steers only while you drive, never the menus. A
connected controller always has the steering; touching the touch stick
takes it, and turning the phone or tablet again after letting go gives it back to
tilt. Keys: `[tilt]` in the
toolkit's `docs/runtime/config.md`.

## Settings

`files/config/launch.env` takes `KEY=value` lines, as on the other
platforms ([env.md](env.md)); push it with
`adb push launch.env /sdcard/Android/data/com.example.automodellista/files/config/`.
`./automodellista android run --env KEY=value` sets a key for one run. It
passes the keys in the launch intent, which only an APK built with
`./automodellista build android --debuggable` reads (only `RECOMP_*`,
`XBOXRECOMP_*`, `SDL_*` and `LOG_KEEP` keys); the default APK is a release
one, faster on the phone, and ignores them. `RECOMP_PB_BACKEND=cpu` forces
the CPU renderer.

## Differences from the other platforms

- **OpenGL ES is a subset.** Not yet on the phone's renderer: texture
  packs you make with `automodellista enhance textures` (the stock
  textures draw), run-time text (glyphs), so the JP handling mod's
  "International" title images show the stock ones, ambient occlusion
  and the post shaders. The game itself draws in full.
- **Rumble** comes from a connected controller only; the phone does not
  vibrate with the touch controls.
- The game pauses in the background and goes on where it was when you come
  back.

## Logs and screenshots

```sh
./automodellista android logs runs/android-logs
./automodellista android screenshot shot.png
adb logcat -s xbr SDL
```
