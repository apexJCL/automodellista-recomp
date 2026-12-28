# Proposal: Auto Modellista on Android, drawn with OpenGL ES (am-android)

## Why
BLiNX 1 is the reference Android port (blinx main 9bf3c62: the APK, the
OpenGL ES 3 backend, the launch page, the wizard's Android target). The
user asked (2026-12-04) for Auto Modellista as an APK for the same phone
(Moto Edge 20 Lite, Mali-G57), drawn on the GLES backend. As with the iOS
port (ios-port), the layer was built so that a game's Android support is
its entry point and its packaging; this change checks that on a second
game.

## What changes
AM only, no toolkit or CLI code (shared layer first: a gap found there is a
follow-up in the toolkit or CLI, not AM code):

- `CMakeLists.txt`: OpenSSL off on Android; the `if(ANDROID)` SDL3 block
  (external/sdl3-android, built by `automodellista setup --android`); the
  title as a shared library (libmain.so) on Android; the
  `xboxrecomp_android_app` call (package `com.example.automodellista`,
  label AutoModellista, the launcher icon from the player's XBE).
- `src/main.c` exports `recomp_title_main` on Android, as on iOS.
- `packaging/android/launch.env.default.android`: the keyboard and the log
  count only. The renderer is left to the build (GLES where the device has
  ES 3, else the CPU renderer); nothing forces `RECOMP_PB_BACKEND=cpu`.
- `game.toml`: `android` in `[build] targets` (the `[android]` defaults,
  package `com.example.automodellista` and label AutoModellista, fit, so
  no table, as in BLiNX 1); since the pins reached CLI v0.30.0 and toolkit blinx2-v0.18.1
  (round 31), `android` in `[package]` and `[wizard]` targets too, with
  `packaging/android/README.part`.
- `packaging/config.default.toml` `[touch]`: a racing layout for controller
  type C (design D3). It applies wherever the touch controls show, so the
  iPhone and iPad builds get it too.
- `docs/android.md`, the player guide (from blinx's).

## Out of scope
- Installing on or running on the phone: the orchestrator asks the user
  first (the user is playing BLiNX 1 on it).
- Moving AM's `[cli]` and `[toolkit]` pins: the round 31 pins (CLI
  v0.30.0, blinx2-v0.18.1) already carry the Android layer.
- GLES features the backend lacks (design D4): toolkit follow-ups.
