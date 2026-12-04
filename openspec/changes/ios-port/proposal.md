# Proposal: Auto Modellista on iPhone and iPad

## Why
The toolkit's iOS layer is proven on BLiNX 1 (M1, the tracker item M2,
The tracker item touch controls, iPhone family in toolkit 7c1c4526). BLiNX 1 runs
smoothly on an iPhone 17 Pro. The user asked (2026-12-03) to bring Auto
Modellista to the iPhone next. The tracker item keeps BLiNX 2.

The layer was built so that a game's iOS support is its entry point and its
packaging. This change checks that claim on a second game, and finds what
Auto Modellista needs beyond it.

## What changes
- **AM only, no toolkit code expected.** The same per-game branch as BLiNX 1
  (blinx 7f8bff6):
  - `CMakeLists.txt`: OpenSSL off on iOS; the `if(IOS)` SDL3 block (from
    `external/sdl3-ios`, built by `automodellista setup --ios`); the
    `xboxrecomp_ios_app` call (bundle id `com.example.automodellista`,
    `IOS_EVA` OFF, the team on the configure line only).
  - `game.toml` `[toolchain] sdl3 = "3.4.18"`, and its row in
    `config/setup-pins.json`.
  - `src/main.c` exports `recomp_title_main` on iOS.
  - `packaging/ios/launch.env.default.ios`.
- **Docs:** `docs/ios.md`, the player guide (from blinx `docs/ipad.md`);
  a README line; `docs/env.md` notes.
- **Touch:** a `touch.hide` default for AM if a control the game never
  reads gets in the way (follow-up).
- Anything the device shows that the layer misses goes to the toolkit as a
  shared fix (CLAUDE.md, shared layer first), not to AM.

## Known differences on iOS
- **No audio DSP**. On the Mac, AM runs its own mix and reverb on
  the emulated DSP. On iOS it plays the stub mix. How far that is from the
  game's mix is measured on the device (design D3).
- Self-build only, never distributed. The guide says so, as BLiNX 1's does.

## Out of scope
- BLiNX 2. The JP handling mod: it reaches iOS with no
  extra work once merged, since it is plain C in the game repo.
- Moving AM's toolkit and CLI pins: until the next push round, the iOS build
  needs `XBOXRECOMP_DIR` and `XBOXRECOMP_CLI_DIR` (as BLiNX 1 did).
