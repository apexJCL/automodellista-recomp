# Design: Auto Modellista on iPhone and iPad

## D1. Reuse BLiNX 1's per-game branch as is
The toolkit owns `main` on iOS (`src/platform/ios_host.m`): the early 4 GB
address-space reservation, the `Documents/` layout, `launch.env`, the
open-file limit and `SDL_RunApp`. `cmake/ios_app.cmake` builds the bundle,
Info.plist, entitlements and icon. AM's branch is the BLiNX 1 diff with the
name, bundle id and bootstrap changed. Any per-game change beyond that is a
finding about the layer, recorded in this spec.

## D2. Memory
The 4 GB guest window is address space, not memory: the hold costs about
2 MB of footprint. What matters on the iPhone is the game's real footprint
against `os_proc_available_memory` (about 2.5 GB on the iPhone 17 Pro; BLiNX
1 uses about 0.9 GB). The run logs both, at the title, in a race, and after
a few Home round trips. If AM comes close to the limit, the texture cache
and the render scale are the first levers, both in the toolkit.

## D3. Audio without the DSP
`XBOXRECOMP_APU_DSP` is off on iOS (the DSP56300 crate is JIT-only, and iOS
refuses executable memory to a self-signed app). AM plays the stub mix. The
device check listens for missing channels (engine, music, menu sounds), not
only missing reverb. A Mac run with `RECOMP_APU_DSP=0` is the reference for
what the stub mix sounds like, without playing sound on the Mac unasked.
If a channel is missing, that is a toolkit stub-mix fix, not an AM change.

## D4. Generated code
`src/recomp/gen/` is not committed. The iOS build compiles the same
generated code as the Mac build: run `automodellista analyze` and
`automodellista recomp` first. The guide's prerequisite (import and build
for the Mac once) covers it.

## D5. Gates
Per the 2026-12-02 rule, builds and runs cover AM only; the release round
sweeps the other games and OSes (build-all, goldens). The device showed one
toolkit gap, the overlay's safe area (tasks section 5): toolkit branch
`ios/overlay-safe-area` merges first with its own gates (targeted ctest
`overlay`, the POSIX ctests, the AM Mac and iPhone runs against it), and
AM's Mac gate ran against that branch (task 4.2). Then:
- AM Mac build and a Metal run to the title (no change expected off iOS).
- `uv run pytest scripts`, `uv run ruff check . && uv run ruff format --check .`.
- iPhone device run: title, a race with a pad, a race with touch, Home and
  back, a save across a relaunch; footprint logged.
- iPad run: boot to the title (same binary, family 1,2).
- No goldens or Proton runs for AM: the change does not alter what the
  game executes on the existing platforms (an `#if TARGET_OS_IPHONE`
  entry rename and an iOS-only CMake branch). AM has no golden scenarios
  yet, and the overlay is not in golden frames.
- Review before the merge.
