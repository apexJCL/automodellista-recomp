# Auto Modellista on an iPhone or iPad

You can build Auto Modellista for your own iPhone or iPad on your own
Mac, and play it there with the on-screen touch controls or a game
controller. The steps are the same for both; where this guide says iPad,
an iPhone works too. There is no
download for either: no App Store, no TestFlight and no app file from this
project. Each
player builds and signs the app with their own Apple account, from their
own copy of the game, and the app never leaves their devices.

It is new and still being tested. It has been played on an iPhone 17 Pro,
with a pad and with the touch controls: races, saves and sound. On an iPad
Pro with an M4 chip it boots to the title the same way.

## What you need

- A Mac with Apple silicon and Xcode (from the App Store). Open Xcode once,
  so that it can finish installing.
- An iPhone on iOS 17 or later. An iPhone 17 Pro has been checked; there
  a race used under 400 MB of memory. An iPhone with less memory may not give the 4 GB of address space; then
  the app says so and closes, and the paid account's address-space option
  below may help.
- Or an iPad on iPadOS 17 or later; one with an M-series chip is
  recommended. The game reserves 4 GB of address space (not memory)
  when it starts. If the iPad cannot give it, the app
  says so and closes, and the same option may help.
- A USB-C cable for the first install.
- An Apple account signed in to Xcode (Xcode > Settings > Accounts). Pick
  one of these:
  - **A paid Apple Developer Program membership (recommended).** The app
    stays signed for a year, and the build can ask for a larger address
    space (`-DIOS_EVA=ON`, below).
  - **A free Apple account.** This works too, but the app stops opening
    after 7 days. Rebuild and install it again to sign it for 7 more days.
    Your game files and saves stay where they are.
- Optionally, a game controller paired with the device (Settings >
  Bluetooth), such as an Xbox or PlayStation pad. Without one, on-screen
  touch controls appear (see [Touch controls](#touch-controls)). A
  hardware keyboard also works as player 1.
- Your copy of the game, checked and imported on the Mac as in
  [playing.md](playing.md#build-the-game). That puts the game's files in
  `game_files/` and builds the game for the Mac once, which also produces the
  code the iPhone and iPad build compiles.

## Build and install

In the project folder, in Terminal. First, build SDL3 for the device and the
Simulator (once; it is fetched and checked against a pinned sha256), and
make the app's icon:

```sh
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
./automodellista setup --ios
```

The icon is the one the PC builds get: the title image from your own
`default.xbe`, written to `build-ios-icon/` and never committed. Run this
after the game is imported; before that, the app gets a plain icon.

Then configure and build the app. `TEAMID` is your team's ten-character ID.
Xcode > Settings > Accounts shows your teams; on a free account it is your
"Personal Team". Give it on the command line only; do not write it into the
project.

```sh
cmake -S . -B build-ios -G Xcode \
  -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=iphoneos \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=17.0 \
  -DCMAKE_XCODE_ATTRIBUTE_DEVELOPMENT_TEAM=TEAMID \
  -DIOS_BUNDLE_ID=com.yourname.automodellista
cmake --build build-ios --config Release --target automodellista_recomp -- -allowProvisioningUpdates
```

- `IOS_BUNDLE_ID` must be one no other developer uses. The default,
  `com.example.automodellista`, is fine with a paid team. A free team needs a
  unique one, such as `com.yourname.automodellista`.
- With a paid team, you can add `-DIOS_EVA=ON`. It signs the app with the
  Extended Virtual Addressing entitlement, which gives the app a larger
  address space for its 4 GB window. It does not raise the memory the game
  may use. An iPad Pro M4 and an iPhone 17 Pro hold the window without it,
  so you only need it if the app says it cannot reserve the window. A free
  team cannot sign with it. The first EVA build adds the capability to
  your App ID; if it fails to sign, accept the latest Program License
  Agreement at developer.apple.com and build again.

Connect the iPad with the cable, unlock it, and tap Trust when it asks
whether to trust this computer. Then install:

```sh
xcrun devicectl list devices
xcrun devicectl device install app --device <iPad's identifier> \
  build-ios/Release-iphoneos/automodellista_recomp.app
```

### Developer Mode and trust

The first time, the iPad must allow apps you build yourself:

1. **Developer Mode.** Turn it on in Settings > Privacy & Security >
   Developer Mode. The switch only appears once the iPad has been connected
   to Xcode. The iPad restarts; after the restart, confirm with Turn On.
2. **Trust your account (free accounts).** The first launch says "Untrusted
   Developer". Go to Settings > General > VPN & Device Management, tap your
   Apple account under Developer App, and tap Trust.

## Copy the game files

The game files are not part of the app: you copy them in once, and they
stay through every rebuild and re-sign. Start the app once first, so that
its folders exist. With no game files it shows where they go and which file
it looks for (`game_files/default.xbe`).

Copy the **contents** of `game_files/` from your project folder (the
`default.xbe` and the folders beside it) into the app's `game_files` folder:

- **From the Mac, with Finder.** Select the iPad in Finder's sidebar, open
  the Files tab, and open AutoModellista. Drag the contents of `game_files/` onto
  its `game_files` folder. Leave the iPad connected until the copy is done
  (about 1.5 GB).
- **On the iPad, with the Files app.** Put the files somewhere the Files app
  can reach (iCloud Drive, a USB drive or a network share), then copy them
  to On My iPad (On My iPhone) > AutoModellista > `game_files`.
- **From Terminal:**

  ```sh
  xcrun devicectl device copy to --device <iPad's identifier> \
    --domain-type appDataContainer --domain-identifier com.yourname.automodellista \
    --source game_files --destination Documents/game_files
  ```

Then come back to the app, or tap its screen: it checks again and starts the
game.

## Your data on the iPad

The Files app shows the app's folders under On My iPad (On My iPhone) >
AutoModellista:

| Folder | What it holds |
|---|---|
| `game_files/` | your copy of the game; kept out of iCloud and Finder backups |
| `hdd/` | the Xbox hard disk: **your saves** |
| `config/` | `config.toml` (the settings) and `launch.env` (your own `KEY=value` lines, as on the other platforms) |
| `logs/` | the game's logs, the newest ten |

**Deleting the app deletes all of these**, saves included. To keep your
saves, copy `hdd/` to the Mac with Finder before you delete the app.
Installing a new build over the old one keeps everything.

iOS and iPadOS can end the game while it is in the background (when you switch to
another app). The game writes a save as soon as it makes it, so a save is
lost only if the system ends the game in the middle of writing it.

## Touch controls

With no controller connected, an on-screen Xbox pad appears over the
game: both sticks, the D-pad, A, B, X and Y, both triggers, Black and
White, Back and Start, and a small menu button at the top centre. Several
fingers work at once. Connect a pad and the controls vanish; switch it
off and they come back. A key on a keyboard hides them too, and touching
the screen brings them back.

With controller type C (a new player's default, see playing.md's
Controls) the right trigger is the throttle and the left the brake. The
layout is a racing one: the left stick (steering) large on the left, the
two pedals at the bottom right with the face buttons above them, and no
stick clicks (type C binds none).

The menu button opens the in-game menu (the controls hide while it is
open): tap to pick, drag to scroll. With the controls hidden, Back+L3
held for 0.4 s on a pad opens it as on the other platforms.

The menu's Controls page has a Touch group: **Touch controls** (`auto`,
`on`, `off`), **Touch opacity** and **Touch size**. To move, resize or
hide single controls, edit `config/config.toml` in the game's folder in
Files (see [Your data on the iPad](#your-data-on-the-ipad)):

```toml
[touch]
hide = ["black", "white"]
layout.face = [0.88, 0.50, 190]   # x, y (0 to 1 across the safe area), size in points
```

Every key is described under `[touch]` in the toolkit's
`docs/runtime/config.md`.
`touch.controls = "off"` brings back the "Connect a game controller"
notice in their place.

## Tilt steering

Turn on **Tilt steering** in the menu's Controls page to steer by turning
the iPhone or iPad like a wheel; it is off until then. The way you hold it when
you turn it on, on the grid at each countdown and when you press **CENTRE** (a small
touch button at the top, shown while tilt is on) or **Re-centre** in the
menu is straight ahead. Either landscape works. The same group sets the
tilt for full lock (30 degrees by default), the dead zone, the smoothing
and invert. Tilt steers only while you drive, never the menus. A
connected controller always has the steering; touching the touch stick
takes it, and turning the iPhone or iPad again after letting go gives it back to
tilt. Keys: `[tilt]` in the
toolkit's `docs/runtime/config.md`.

## Differences from the other platforms

- **No DSP audio.** The audio DSP is not supported on iPhone and iPad
  yet: on the other platforms it runs the game's own mix and effects, and
  it needs a code generator that iOS does not allow. The sound is the plain
  mix instead.
- **Touch controls.** See [Touch controls](#touch-controls) above.
- The game pauses in the background and goes on where it was when you come
  back.

## For developers

**Logs.** Pull them with `devicectl`:

```sh
xcrun devicectl device copy from --device <iPad's identifier> \
  --domain-type appDataContainer --domain-identifier com.yourname.automodellista \
  --source Documents/logs --destination ./ipad-logs
```

**Environment keys.** Launch with any `RECOMP_*` key from [env.md](env.md)
without editing `launch.env`:

```sh
xcrun devicectl device process launch --device <iPad's identifier> --terminate-existing \
  --environment-variables '{"RECOMP_TRACE":"pacing"}' com.yourname.automodellista
```

**lldb.** The game traps some of its own memory accesses on purpose (the
Xbox's hardware registers), so a debugger stops on `EXC_BAD_ACCESS` again
and again. Let them through to the game:

```
(lldb) settings set platform.plugin.darwin.ignored-exceptions EXC_BAD_ACCESS
(lldb) process handle SIGBUS -n false -p true -s false
```

**The Simulator.** Configure a second build with
`-DCMAKE_OSX_SYSROOT=iphonesimulator` in `build-ios-sim` (no team needed;
build with `CODE_SIGNING_ALLOWED=NO`), install it with `xcrun simctl
install`, and put the game files in the folder `xcrun simctl
get_app_container <device> com.example.automodellista data` prints, under
`Documents/game_files`. The Simulator passes the Mac's keyboard and pads
through, so the controller notice does not show there.
