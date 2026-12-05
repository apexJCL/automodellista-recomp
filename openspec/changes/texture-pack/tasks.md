# Tasks: texture pack for Auto Modellista

## 1. Survey (round 1)
- [x] 1.1 AFS layout, names, entry magics (`notes/am-texpack/probe1.txt`;
  design D1).
- [x] 1.2 The LZ and the offset-table packed files, decoded and checked on
  every afs01_xu entry (design D2).
- [x] 1.3 TIM2 census: formats, CLUTs, mips, sizes, region differences
  (design D3, D4).
- [x] 1.4 A Metal dump run (race.txt). File plane hashes match 104 of 119
  dumped planes; exact hashes match for 32-bit CLUTs (design D3).
- [x] 1.5 Dump-only `ui` pack: built, loads and hits on Metal at scale 2
  (design D5).
- [x] 1.6 The user answers Q1 to Q4 (below; the user, 2026-12-03).

## 2. CLI (xboxrecomp-cli, own worktree, branch off `main`)
- [x] 2.1 `enhance/sources/afs.py`: the AFS source (table, name table,
  `#<index>` fallback), globbed archives under `data.game_files`, matched
  case-insensitively like the hook source.
- [x] 2.2 The entry codec `lz16w` and the `offsets` splitter, in their own
  module. Size caps as the hook has (64 MB per entry). A failure is a
  listed note, never an exception that stops the inventory.
- [x] 2.3 `enhance/tim2.py`: TIM2 pictures, 8- and 4-bit, 16- and 32-bit
  CLUTs, CSM1 order, the `tim2_alpha` and `tim2_clut16` keys.
- [x] 2.4 `inventory.candidates`: TIM2 → the P8 path (an exact entry under
  the file CLUT, and a recolour entry for the plane). `build` reads the
  texels and the indices from the same source.
- [x] 2.5 `[enhance.textures]` keys: `afs`, `codec`, `split`, `tim2_alpha`,
  `tim2_clut16`, in `manifest.py` and `docs/manifest.md`.
  `docs/texture-pack.md` gets a "Packed archives" section.
- [x] 2.6 Tests (design D8). Gates: `uv run pytest tests`, ruff check and
  format.
- [ ] 2.7 Settle the 16-bit CLUT expansion against the dump (mtr_450's
  palette in `dump/race1`), then exact entries for the gauges (Q3).
  Deferred: not in round 28. The gauges load through their recolour
  entries (`tim2_clut16 = "none"`), so the pack covers them without it.

- [x] 2.8 The `sharpen` pass for the world class (design D10; branch
  `texpack/sharpen`).
- [x] 2.9 The tracker item: the ncnn and upscayl-bin presets pass `-m {model_dir}`
  (branch `fix/ITEM-ncnn-model-dir`).

## 3. AM (this branch)
- [x] 3.1 `game.toml` `[enhance.textures]`: `sources = ["afs", "dump"]`,
  `afs = ["src/afs/afs01_xj.afs", "src/afs/afs01_xp.afs",
  "src/afs/afs01_xu.afs", "src/afs/afs02.afs"]`, `codec = "lz16w"`,
  `split = "offsets"`, `tim2_alpha = "as-is"`, the classes of design D6,
  and `preview` (a gauge, a menu card, a track tile, a car body). No
  `exclude`: the world name list does that job, since the CLI keeps out
  every named world entry the list does not match (movies, sound, the
  rest).
- [x] 3.2 `config/enhance-textures.toml`: the treatment of design D7 after Q2.
- [x] 3.3 A `scripts/test_*` case: the table parses, and the class patterns
  are disjoint and cover every texture family in the census.
- [x] 3.4 `docs/playing.md`: how an owner builds and enables a pack, and the
  dump-only stopgap (design D5).
- [x] 3.5 Gates: `uv run pytest scripts`, `uv run ruff check . && uv run
  ruff format --check .`.
- [x] 3.7 The world class: high-fidelity-4x with `sharpen` (design D10).
- [x] 3.8 The HUD and font classes through `xbr` at 4x, the text class
  through `xbr` at 2x, all with `guest` mips (design D11).
- [x] 3.6 Pin: AM's `[cli]` moves to the CLI release that has 2.x, at the
  next push round. Done in dec05d5 (round 28): CLI v0.26.0 at d47eec4,
  toolkit blinx2-v0.17.3 at 6d71d3d. The pack was built and checked on
  those pins, with no `XBOXRECOMP_CLI_DIR` or `XBOXRECOMP_DIR`.

## 4. Validation
- [x] 4.1 (111/119 named; 111/111 of the file-held planes: design D8) The inventory on the owner's dump: at least 95% of the dumped planes
  named. Every unnamed one is listed with its reason.
- [x] 4.2 Mac Metal A/B, stock vs the `all` pack at scale 2: the menus, the car
  select, a race (stock frames byte-identical to main). Done on the
  pins with the D11 treatment, cut to the 112 textures the route draws
  (238 MB) to keep the Mac's disk: the pack loads and matches, 50 hits,
  no level-0 key. A full pack on Metal is deferred: it does not fit the
  Mac's 40 GB floor.
- [x] 4.3 PC D3D11 A/B, the same runs (native Windows when up; never switch the
  boot for it). Done on the pins, native Windows, with the `ui` pack
  (2.6 GB): 50 hits, 14948 flips at 59.8/s, 0 present mismatches.
- [ ] 4.4 iPhone load check: the pack on the am-ios build. Log the BC
  capability, the hits, and whether BC entries go up or fall back.
  Deferred: not in round 28.
- [ ] 4.5 Review, then the merge, in this order: the CLI branches
  (afs-tim2, sharpen) merge to CLI main; a CLI release carrying them at a
  push round; then AM's `[cli]` pin moves to that release (3.6) and AM
  merges. AM never merges pinned to an unreleased CLI. The CLI release
  (v0.26.0) and the pin (3.6) are done, and the review ran (its
  fixes are on this branch). The merge is left to the orchestrator.

## Questions, decided (the user, 2026-12-03)
All four as recommended: Q1 (a), Q2 compare first and the user picks,
Q3 recolour now, Q4 by name.

- **Q1. Where the LZ lives.** (a) In the CLI as a named codec (`lz16w`),
  game agnostic, tested on synthetic streams. Or (b) a hook protocol 2 in
  which a game script returns decoded bytes. (b) keeps the codec out of the
  CLI but lets a repo script hand bytes to the CLI, which protocol 1 avoids
  on purpose. *Recommendation: (a).* It is a format reader like DDS or TIM2,
  and other CRI-era Capcom titles may share it.
- **Q2. World treatment.** `lanczos` 2x (the CLI default), `xbr` (suits
  the cel-shaded flat fills and outlines), or a model as BLiNX 2 uses.
  *Recommendation: `xbr` at the render scale for ui, text and the cars'
  decals; try `compare` on a track tile and a car body before fixing
  world.*
- **Q3. The gauges' 16-bit CLUTs.** Ship recolour entries now (they look
  right with whatever palette the game binds), and add exact entries once
  the expansion is settled (task 2.7). *Recommendation: yes, recolour now.*
- **Q4. Text class by name or by region difference.** By name (simple, but
  marks region-file art as text: 2x BC3 instead of ui's raw), or only the
  pictures that differ across the three region archives (exact, needs a CLI
  feature). *Recommendation: by name now; revisit if text art looks soft.*
