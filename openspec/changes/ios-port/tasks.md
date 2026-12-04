# Tasks: Auto Modellista on iPhone and iPad

## 1. Build (branch ios/ITEM, wt/am-ios)
- [x] 1.1 Per-game iOS branch: CMake, sdl3 pin, `recomp_title_main`,
  `packaging/ios/launch.env.default.ios` (D1)
- [x] 1.2 `automodellista setup --ios` with the local CLI: SDL3 for both
  SDKs, the app icon
- [x] 1.3 Regenerate `src/recomp/gen` in the worktree (D4)
- [x] 1.4 Device build links and signs (team on the command line only).
  The first link missed `sub_002077A0_gen`: the main checkout's gen was
  older than main; regenerating in the worktree fixed it (D4)

## 2. iPhone (zoidberg)
- [x] 2.1 Install, copy `game_files/` (1.5 GB), boot to the title
  (`runs/ios-am-ITEM/boot1/`: 60 fps, vblank 16.7 ms flat, 4500
  presents in 75 s, Metal 0 compile errors; kernel bridge 183/183)
- [x] 2.2 Footprint and available memory at the title and in a race (D2):
  243-297 MB at boot (297 MB with render.scale 2 and aniso 16); the peak
  reading was 355 MB (sampled about every 30 s) in a run with a race; at
  least 3020 MB available throughout (`runs/ios-am-ITEM/user-round/`,
  four runs)
- [x] 2.3 A race with a pad (8BitDo Ultimate 2, connected mid-run: touch
  hid) and a race with touch. No `touch.hide` needed. The user: touch
  works but "may need some adjustment for deadzone and all"
- [x] 2.4 Home and back (background gate and resume logged); a save
  across a relaunch (the user: restarted without issues)
- [x] 2.5 Audio on the stub mix (D3): the user, "sound, engine, menus" play
- [x] 2.6 The user plays it (2026-12-03): "Game plays nice"; "touch
  controls are not cut off"

## 3. iPad
- [x] 3.1 Same build boots on akkorokamui (iPad Pro 11" M4), 2026-12-03:
  early window adopted, steady 60 fps on the title or attract screen with
  no input (vblank 16.7 ms flat), touch controls up, `phys_footprint`
  320-321 MB with about 4.8 GB available
  (`runs/ios-am-ITEM/ipad-boot/`)

## 4. Docs and gates
- [x] 4.1 `docs/ios.md`, README line, `docs/env.md`
- [x] 4.2 Mac build against the toolkit branch and a 50 s Metal run
  (`runs/ios-am-ITEM/mac-gate/`: vblank 16.7 ms flat, 0 compile
  errors); pytest scripts 23 passed, ruff clean (D5)
- [ ] 4.3 Review; fixes back on the branch
- [ ] 4.4 Squash merge to AM main; TASKS updated; worktree removed
- [ ] 4.5 Before README and `docs/ios.md` go public: move `[cli]` and
  `[toolkit]` to releases with the iOS layer (`setup --ios`,
  `xboxrecomp_ios_app`) and the safe-area fix. The pinned CLI v0.24.0 and
  toolkit blinx2-v0.17.0 have neither, so a fresh clone cannot follow the
  guide until then. Until the pins move, the iOS build needs
  `XBOXRECOMP_DIR` and `XBOXRECOMP_CLI_DIR`

## 5. Toolkit finding: the overlay ignored the safe area
- [x] 5.1 The user, 2026-12-03: the Dynamic Island covered the left side of
  the in-game menu. The touch controls kept to SDL's safe area, but every
  other overlay layer used the whole drawable. Fixed in the toolkit for
  every game (branch `ios/overlay-safe-area`, f642ba2e):
  `nv2a_overlay_safe_place`, used by Metal and the SDL renderer; desktop
  placement unchanged; ctest `overlay` test_safe_place. POSIX ctests 0
  FAIL. The user saw the menu clear of the island on the iPhone.
