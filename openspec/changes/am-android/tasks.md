# Tasks: am-android

## 1. Build (branch android/am, wt/am-android)
- [x] 1.1 CMake Android block, libmain.so, `xboxrecomp_android_app`;
  `recomp_title_main` on Android; launch.env.default.android (D1)
- [x] 1.2 game.toml: android in `[build] targets`; `[android]` dropped
  again in 2b (its defaults are the same values, as BLiNX 1 relies on)
- [x] 1.3 `[touch]` racing layout, overlap-checked (D3)
- [x] 1.4 `setup --android` (SDL3, dsp56300, icon) with CLI main
- [x] 1.5 Regenerate gen against toolkit posix-host/portability
- [x] 1.6 `build android`: the APK
- [x] 1.7 docs/android.md

## 2. Checks
- [x] 2.1 The APK holds libmain.so, the DSP linked, the launch.env and
  config defaults; no RECOMP_PB_BACKEND=cpu
- [x] 2.2 Deck Mesa smoke (2026-12-04): Mac cross-build for Linux with
  XBOXRECOMP_PB_GLES=ON, headless in sniper on surfaceless EGL (radeonsi,
  ES 3.2), no input, 150 s: 8212 flips, the intro movie and the attract
  race drawn in full; 0 skipped draws, 0 shader compile errors, 0 context
  losses, no shadow-map line (workspace runs/am-android/deck-gles-boot1)
- [x] 2.3 A desktop build of the changed CMakeLists: the Linux
  cross-build above (the non-Android path)

## 2b. Mergeable on today's mains (branch android/am-merge)
- [x] 2b.1 android/am and tilt/am re-applied on main 4b84705 (wheel mods
  kept; tilt_race last in the mods table, it hooks nothing)
- [x] 2b.2 `android` in `[package]` and `[wizard]` targets,
  packaging/android/README.part, docs/android.md (wizard card, release
  APK), CHANGELOG
- [x] 2b.3 APK and headless wizard `--target android` on the PC
  (2026-12-26, bench host-win, D:/bench/scratch/am-android-bench): `build
  android` on toolkit android/place-resume 32c5cd5b (assets list LF,
  libmain.so with the DSP, [touch] and [tilt] defaults, release APK);
  the dev wizard `--headless --source --target android` on the game's
  own pins: APK packaged (workspace runs/am-android-merge/pc)
- [x] 2b.4 Desktop unchanged: Metal 120 s attract 7154 flips (60/s), PC
  D3D11 120 s 7187 flips (59.9/s), 0 mismatched; tilt_race registered,
  inactive

## 3. On the phone (after the user's word): device acceptance on GLES, open
- [ ] 3.1 Install, push-files, boot to the title on GLES
- [ ] 3.2 A race with touch (the layout) and with a pad
- [ ] 3.3 Sound with the DSP; memory in a race
- [ ] 3.4 Back opens the menu; JP handling, triggers and pedals mods with
  pad and touch; tilt steering; rumble (pad only)
