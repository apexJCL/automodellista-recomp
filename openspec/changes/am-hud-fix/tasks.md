# Tasks: Auto Modellista Hor+ HUD fixes

## 1. Investigation (round 1)
- [x] 1.1 16:9 and 4:3 frames on the PC (D3D11), mod on and off: the menus
  and a race (`runs/am-hud-fix/pc/{w169,s43,off169}`).
- [x] 1.2 Name the menu frame defect, with crops (proposal 1).
- [x] 1.3 Find the gauge's camera: sub_0001C3B0, the projection's D3DX call
  at ret 0x0001C458 (design D1, Metal spikes 4–8).
- [x] 1.4 The user picks the menu frame look: (a), nine-slice (the user,
  2026-12-02; design D5).

## 2. Toolkit (branch hud-model-offset, off posix-host/portability)
- [x] 2.1 New rows in the version 1 table: `[[projection]]` parse and validation (fn, out, order,
  caller, chain, group, viewport_w, note). Refuse proportional and world
  groups. Keep v5 tables unchanged. (Toolkit hud-model-offset 19d992f2; the
  table's `version` stays 1, the row is new keys.)
- [x] 2.2 `hud_anchor.c`: the layer hooks each row's fn (pre: the out
  pointer; post: `M[i][0] += d·M[i][3]`, d = 2·dx/viewport_w). Only when the
  layer is active, the caller and chain match, and dx ≠ 0. The trace line.
- [x] 2.3 ctest: a row-order and a column-order matrix, the caller and
  chain scope, layer off is a no-op, a centre group is a no-op.
- [x] 2.4 `docs/runtime/config.md`: the HUD table section gets the
  `[[projection]]` and `[[split]]` rows (no version change).
- [x] 2.5 CLI (`xboxrecomp-cli`, its own worktree and branch, off `main`):
  the HUD table tools know both new rows. Land it before or with the game
  table commit (3.2), and merge it after the toolkit merge.
  - `hudmap/table.py` `validate`/`check_keys`: accept the `projection.N.*`
    and `split.N.*` keys (today they are "unknown key", so
    `hud-map emit --check` refuses a table the toolkit accepts), and mirror
    the toolkit's refusals for each row: `out`/`mesh` location (`mesh`
    takes no `eax`), `order`, group kind (no proportional, world or
    stretch for a projection), `bbox` order and length, `stride`/`x_off`,
    `count` and `px_per_unit` ranges, `vertices` hops (at most 4), and
    duplicate names.
  - emit's hook-slot check: each `[[projection]]` and `[[split]]` fn needs a
    slot in `hook_functions`; report a missing one.
  - emit's merge keeps the `[[projection]]` and `[[split]]` blocks.
  - CLI tests for each of these.
  Done on xboxrecomp-cli hud-table-v6 e81b025 (off main fe93a26): also a
  group's `full`, the rows kept by dumps, propose and the capture's copy;
  the e2e game table (notes/am-hud-fix/e2e-rows.patch) passes validate,
  where main refuses it as unknown keys.
- [x] 2.6 The toolkit side of the nine-slice TV (design D5, D7, D9): a
  per-vertex split of named meshes about the TV's centre, generic and
  table-driven, with its ctest: the `[[split]]` row (hud-model-offset
  5662783e).

## 3. Game (branch am-hud-fix)
- [x] 3.1 `game.toml` `[mods]`: hook_functions and no_st0 get 0x00183875
  and 0x001075D0 (the wrapper, design D8), and 0x00121EC0 (the splits,
  D9). Then analyze and recomp. (am-hud-fix f246ac8) Then 0x0001C3B0
  (the `screen_camera` wrapper, design D11, 593945c).
- [x] 3.2 Level-1 capture over a race: name the `AT` and `Km/h` sites
  (round 1, design D7: none apart from 0x00022518's five quads; the rest is
  the model's).
  `config/hud.toml`: the `[[projection]]` row for the screen camera, and
  0x00022518 plus those sites in group `right`. Fix the comment that cites
  D6. (f246ac8; round 1's capture named no site but 0x00022518, and the
  PC frames show `AT` and `Km/h` moving with the model, D10.)
- [x] 3.3 A whole race at 16:9 (countdown to results): nothing else moves
  with the screen camera (design D4 risk). The countdown is fixed (D11,
  game 593945c): it sets the screen camera itself, and the row now names
  only the race loop's call, so its sign stays centred on D3D11 and Metal
  (D13). Round 3 (D14): open-loop scripts did not get round turn 1, and
  statically every race-message task that draws a model sets its own
  camera. Round 4 (D15): a closed-loop driver over RECOMP_PEEK and
  RECOMP_PAD_LIVE ran a 1-lap and a 2-lap race on the PC (D3D11) to the
  replay. The goal's `finish!` model, the results TV and the replay are
  drawn as stock draws them; the gauge cluster stays at the right edge
  throughout. Review fix (D16): the lap change was not stock. Its SEIKO
  lap time sits over the tachometer in stock (`r9/pc/off1`) and stayed
  behind when the gauge moved; its three sites (sub_0007D1F0) now join
  group `right`, and the centred gap line (sub_0007C0F0) stays
  unlisted.
- [x] 3.4 `scripts/test_hud_table.py`: the new rows (projection and
  split structure, hook slots and no_st0, the gauge's shared group, the
  TV meshes' nesting, the projection's caller and chain against the
  analysis).

## 4. Menu frame (look (a), nine-slice; design D5)
- [x] 4.1 The striped band in the pads: not a separate backdrop draw. It
  is the surround mesh 0x81000440 itself, drawn into the padded offscreen
  target (skipping it removes the blue and the stripes together, D7), so
  the split covers it (design D5, D9).
- [x] 4.2 Level-0 capture on the main menu (Begin, DrawVertices,
  DrawIndexedVertices), driven past the attract movie: the surround's,
  the bezel's and the screen's draws, their chain and camera (design D7:
  three meshes of the mesh renderer in an offscreen 640x448 target).
- [x] 4.5 Name the TV meshes of the other menu screens (course and car
  select, BGM) and how the table identifies them (design D7). Course and
  BGM select share the main menu's (PC, D10). The car family draws two
  nested pairs, each a 102- and a 186-vertex strip with the same bounds,
  told apart by the record's vertex count (`count_at`, toolkit b1a81cc1);
  four rows at the main menu's `px_per_unit` (D12, game 56bf3d1).
- [x] 4.3 (main menu, course and BGM select, D9 rows, f246ac8; the car
  family, D12 rows, 56bf3d1; Metal and PC, D13; the white face the wider
  TV shows was approved by the user "for now", 2026-12-03, D12) At 16:9 with the mod on: the blue surround reaches both screen
  edges; the rounded screen and the dark bezel keep their corners' shape
  and size, only the straight top and bottom edges stretch; the menu
  content stays centred. The main-menu family (main menu, arcade, course
  and car select, BGM).
- [x] 4.4 At 4:3 and with the mod off, the menus are stock (task 5.1).

## 5. Checks
- [x] 5.1 4:3 with the mod on and off, and 16:9 with the mod off: frames
  equal to main's build (stock unchanged). PC D3D11, 4:3 mod on and 16:9
  mod off against main's build: timing-only differences, as main against
  itself (D10). 4:3 with the mod off was not run apart: at 4:3 the layer
  is inactive with the mod on or off, and the mod-on run covers it.
- [x] 5.2 16:9 with the mod on, D3D11 (PC) and Metal (Mac): the gauge
  cluster, digits and labels at the right edge; the menus per 1.4.
  Game round 1 (D10): both backends agree on the gauge and the main-menu
  family; open on the countdown (3.3) and the car-family TVs (4.5). Round 1
  has Metal frames only (`runs/am-hud-fix/r1/`); before the merge, capture
  the main menu and the race gauge on the PC (D3D11) with the game rows,
  to confirm that the two backends agree.
- [x] 5.4 Speed: a race at 16:9, mod on and off, with the `[[split]]` rows
  loaded (sub_00121EC0 draws every race mesh): flips/s on Metal and D3D11,
  against the 25% rule. The layer scans a buffer's bounds once and then
  keeps a miss cache (toolkit, review fix), so the cost per mesh draw is
  the pointer hops and six reads. Second review fix (toolkit 0bfd3771):
  the cache has two ways per set, a row's bounds scan stops at the first
  vertex past bbox ± tol, and a full live table reclaims a split mesh only
  for a buffer a row picks.
- [x] 5.3 Gates: the Mac build, the targeted ctests (the full POSIX suite
  is left to the orchestrator), `uv run pytest scripts`, ruff, and the
  toolkit's `pytest tools/recomp tools/disasm` if tools change. Windows exe
  natively on the PC.
  - Toolkit side done on hud-model-offset 9095542b (review fixes 3: a split
    moves by the frame's ratio pad, `nv2a_host_pad_ratio`, with a
    square-frame ctest case): hud_anchor ctest 724 checks pass; build-all
    TOOLKIT=the worktree, WIN_BUILD_HOST=bench host-win, BLiNX 2 and BLiNX 1
    pass on macOS and Windows (Linux skipped, PC on Windows;
    runs/build-all/20261202-164109); BLiNX 2 goldens pass on Metal,
    natively on D3D11 on the PC, and on D3D11 under Proton on the Deck
    (runs/am-hud-fix/r4/). Open for the orchestrator: the full
    `tests/posix_ctest.sh`. Open for the game: 3.x, 4.3-4.5, 5.1, 5.2, 5.4
    and CLI 2.5.
  - Game round 2 (D13): toolkit b1a81cc1 (count_at): hud_anchor ctest 743
    checks pass. CLI a23f718: `uv run pytest tests/test_hudmap.py` (216),
    ruff clean. Game 56bf3d1: `uv run pytest scripts`, ruff, `hud-map emit
    --check` with the CLI worktree, the Mac build, and the Windows exe built
    natively on the PC. 5.4 measured (D13): no drop on either backend.
    Toolkit b1a81cc1: build-all (TOOLKIT=the worktree, WIN_BUILD_HOST=
    bench host-win) passes BLiNX 2 and BLiNX 1 on macOS and Windows (Linux
    skipped, PC on Windows; runs/build-all/20261202-205825); BLiNX 2
    goldens pass on Metal (a clone of build-all's macOS build, after a
    first run whose build-matrix tree another session rebuilt mid-golden),
    natively on D3D11 on the PC, and on D3D11 under Proton on the Deck
    (runs/am-hud-fix/r6/tk/). Open for the orchestrator: the full
    `tests/posix_ctest.sh`.
  - Review fix 1 (D16, the SEIKO sites): `uv run pytest scripts` (23),
    ruff, `hud-map emit --check` with the CLI worktree, the Mac build, and
    the Windows exe built natively on the PC; the lap change on D3D11 at
    16:9 with the mod off (`r9/pc/off1`) and on (`r9/pc/on2`).
- [ ] 5.5 Follow-up after the merge (not a merge gate): a race to the
  results on Metal (Mac). The lap change, the goal, the results screen's
  split and the replay were seen only on D3D11 (PC; D15, D16). Low risk:
  the rows are backend-independent and Metal agrees on the menus and the
  gauge.
- [ ] 5.6 Follow-up: run the mode that sets the byte at
  `[[0x918DA0]+0x40]` (likely split screen), which draws the lap change's
  SEIKO block with sub_0007D290 instead of sub_0007D1F0 (design D16), and
  list its sites in group `right` if it sits over the tachometer as the
  other one does.

## 6. Merge
- [ ] 6.1 Merge order: toolkit hud-model-offset, then CLI hud-table-v6,
  then this branch. The game's `config/hud.toml` needs toolkit b1a81cc1
  or later and CLI a23f718 or later. The pinned toolkit (blinx2-v0.17.0)
  refuses the new rows' keys as `unknown key` and keeps nothing of a
  refused table, so at the current pins every HUD move stops, the old
  am-widescreen rows too; the pinned CLI (v0.24.0) refuses the table in
  `hud-map emit --check`. The `[toolkit]` and `[cli]` pins move at the
  next push round; until then build game main with `XBOXRECOMP_DIR` and
  `XBOXRECOMP_CLI_DIR` (CHANGELOG, For developers).
