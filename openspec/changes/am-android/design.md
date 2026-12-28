# Design: am-android

## D1. The build is BLiNX 1's
The same per-game pieces as blinx 3de68cc and e8aa14b, with AM's names.
`automodellista setup --android --accept-android-sdk-license` reuses the
Mac's Android SDK and NDK (`~/Library/Android/sdk`) and builds SDL3 3.4.18
(game.toml `[toolchain] sdl3`) and dsp56300 for arm64 into the game's
ignored `external/` and `third_party/`, plus the icon from the XBE. Then
`automodellista analyze && automodellista recomp` against the toolkit tip
(the gen must come from the toolkit the APK links: ios-port D4 found a
stale gen missing a function), and `automodellista build android`
under the Mac build lock.

## D2. Game defaults on Android
- `recomp_env_game.h`'s defaults (GUEST_LOCK, GUEST_SCHED: the CRI ADX
  handshake) are compiled into libmain.so, so they hold on Android. The
  occ_sema_defer opt-out was dropped from AM on 2026-11-13 (AM
  issues no visibility queries); nothing to carry.
- `[build] stock_cmake` turns the DSP on; the toolkit links the Android
  dsp56300 archive when setup built it, so AM's own mix and reverb run on
  the phone (iOS still has none).
- Memory: AM uses the toolkit's 4 GB window and 64 MB guest RAM with no
  game-specific mapping. The toolkit maps it with 4 KB pages; 16 KB-page
  devices are refused at start (toolkit follow-up). On the iPhone a race
  used under 400 MB; `storage.ram_cache` (up to 750 MB, filled only by what
  the game writes to Z:) stays at the game's default.
- The launch page (prelaunch.show) defaults on for Android, as for BLiNX 1.

## D3. The touch layout
Controller type C (mods."triggers.enable", on by default) binds RT
(accelerate), LT (brake), A, B, X, Y, Black and White
(am-trigger-layout D1). The toolkit's generic pad puts the triggers at the
top corners; for a racing game the right thumb wants the pedals. The
`[touch]` defaults: the left stick large on the left (steering), the dpad
and the right stick small along the bottom, LT then RT at the bottom right,
the face cluster above them, Black beside the face cluster and White at the
top left; L3 and R3 hidden (no action on type C). Checked with the
toolkit's `xbox_TouchLayoutResolve` for overlaps and the safe-area bounds
at the iPad Pro 13, iPhone 17 Pro, Moto Edge 20 Lite (870x411 pt), a
16:9 window and a 640x330 phone: no overlap. A player's `config.toml`
replaces any control's place.

## D4. GLES gaps that touch AM
GLES is an opt-in subset until its gaps close; each is announced at run
time or listed here:
- Host images: the jp_handling mod's "International" branding
  draws on D3D11 and Metal only; on GLES the stock images show.
- Texture packs on GLES (gles-backend follow-up d): AM's
  `enhance textures` pack does not load on the phone.
- AO and post shaders (P6 7.3): not on GLES.
- Shadow-map stages (a depth texture read with a compare) are skipped with
  one line. The Deck smoke (tasks 2.2) printed none and skipped no draw
  through the intro and the attract race; a race the player drives may
  still meet one.
