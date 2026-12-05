# Proposal: texture pack for Auto Modellista

## Why
BLiNX 1 and BLiNX 2 have the toolkit's upscaled texture packs
(`enhance textures`, the runtime's `textures.pack`). Auto Modellista has
none: it has no `[enhance.textures]` table, and the CLI cannot read its
files. At render scale 2 to 4 the game's 64x64 to 256x256 P8 textures, the
cel-shaded menu art and the gauges look soft beside the sharp geometry.

The survey (notes `notes/am-texpack/`, runs `runs/am-texpack/`) found:

- Every texture lives in the CRI AFS archives `src/afs/afs01_{xj,xp,xu}.afs`
  (one per region; the game opens all three) and `afs02.afs`. The entries
  have names. Most are packed files compressed with the game's LZ.
- The pictures are **TIM2**, Sony's PS2 container, which the Xbox port
  kept: about 4,900 indexed pictures (8-bit, a few 4-bit) with 16- or 32-bit
  CLUTs, single level. About 2,000 are distinct.
- The game uploads each one as **P8, swizzled**, its TIM2 indices
  unchanged. The plane hash of a file picture is the runtime's (104 of the
  119 planes one run dumped). For 32-bit CLUTs, the exact hash also matches.
- A dump alone already builds a working pack. One race run gave 120
  textures, and a `ui` pack built from them loads and hits on Metal. But a
  dump names nothing, and AM draws its menu art through 3D meshes. So
  sorting by draws puts most menus in `world`, and a dump covers only the
  scenes that someone played.

## What changes
- **CLI (shared, no AM code):** three game-agnostic readers behind
  `[enhance.textures]` (design D1 to D4):
  - an `afs` source: the CRI AFS table and its name table;
  - an entry codec, named by its form (`lz16w`, the one AM uses), plus a
    splitter for offset-table packed files;
  - a TIM2 picture reader that gives the existing P8 path (the one the TGA
    and `paired` sources use) its indices and CLUT. Each picture gets a
    recolour entry for its plane, and an exact entry under its own CLUT.
- **AM (game.toml, config):** `[enhance.textures]` with
  `sources = ["afs", "dump"]`, the archives, the codec, and the class
  patterns (design D6). Also a tracked `config/enhance-textures.toml` with
  the default treatment. There is no hook script and no AM code in the CLI.
- **First step, already possible:** a dump-only pack (design D5). It needs
  no CLI change, so an owner can try a `ui` pack today.

## Impact
- CLI: `enhance/sources/afs.py`, `enhance/tim2.py`, a codec module,
  `inventory.candidates`, `docs/texture-pack.md`, `docs/manifest.md` and
  tests. The CLI pin in AM's game.toml moves at the next push round. The
  toolkit pin (blinx2-v0.17.0) already has recolour entries and plane dumps:
  no toolkit change.
- AM: `game.toml` `[enhance.textures]`, `config/enhance-textures.toml`,
  `docs/` (a player paragraph). Opt-in: with no pack, the game is stock.
- Goldens: none change (no pack in a golden run). The checks are A/B frames
  with and without a pack on Metal (Mac) and D3D11 (PC), and the iPhone
  load check.
