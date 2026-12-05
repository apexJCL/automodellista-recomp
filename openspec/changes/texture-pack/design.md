# Design: texture pack for Auto Modellista

The evidence is in `notes/am-texpack/` (probes, their outputs, and
`README.md`) and `runs/am-texpack/` (the dump `dump/race1`, the inventory,
the `pack-ui` pack, and the Metal run `packrun/ui1`). None of it is
committed: it is derived from the owner's dump.

## D1. The archives: CRI AFS, with names
- The layout is `AFS\0`, a u32 count, then one (u32 offset, u32 size) pair
  per entry, then the name table's (offset, size). Each name row is 0x30
  bytes: a 32-byte name, six u16 date fields and a u32 size. All five
  archives have a name table.
- `afs00` holds ADX audio and SFD movies, with no textures. `afs02` holds
  SFD movies and tables, and `rs_deftex_xbox.bin` (4 TIM2). `afs01_xj`,
  `afs01_xp` and `afs01_xu` (729 entries each) hold all the game data. Their
  names carry the region suffix (`demo01_xu.bin`).
- The game opens all three `afs01` archives at boot (`[FILE]` lines in the
  run) and reads the one for the language.
- AFS is CRI's generic archive, used by many Sega, Capcom and CRI-middleware
  titles. **Decision:** the reader goes in the CLI as an `afs` source, game
  agnostic: `afs = ["src/afs/afs01_*.afs", ...]` in `[enhance.textures]`.
  An entry is named `<archive>/<name>` (`afs01_xu.afs/car000.bin`). A missing
  name table falls back to `#<index>`.

## D2. The entries: AM's LZ and offset-table packed files
- A **packed file** starts with a table of u32 offsets. Its first offset is
  the table's length, `0xFFFFFFFF` marks an unused slot, and the subfiles
  follow in order. 24 entries of `afs01_xu` are stored raw like this.
- 411 entries are compressed. The stream is a series of groups: a u16 LE
  flag word, then 16 items, with item 0 under bit 15.
  - A clear bit is a literal u16.
  - A set bit is a token u16 LE `t`: copy `t >> 11` words from `t & 0x7FF`
    words back.
  - A length of 0 takes the next u16 as the length, in words.
  - A distance of 0 ends the stream.
  
  All 411 decode to well-formed tables (`notes/am-texpack/amlz.py`,
  `lz_afs01_xu.txt`).
- The hook protocol (version 1) gives byte ranges, never bytes. It cannot
  describe a compressed entry.
- **Decision:** the codec and the splitter go in the CLI. Each is named by
  its form, not by the game: `codec = "lz16w"` and `split = "offsets"`.
  Like any format reader, each comes with unit tests on synthetic streams.
  Decided (Q1; the user, 2026-12-03): the codec is in the CLI. A hook
  protocol 2 that returns decoded bytes is not made.
- A subfile is named `<entry>/<index>` (`afs01_xu.afs/car000.bin/28`).
  Rules can then match a whole file (`*/car0*.bin/*`). An entry that does not
  decode, or whose table is not well formed, is listed under "no hash" with
  the reason, never guessed at. This covers the sound banks, the movies and
  the ghosts.

## D3. The pictures: TIM2, indexed, uploaded as P8
- TIM2 is the file header (`TIM2`, version, alignment, picture count), then
  one picture header per picture: sizes, CLUT colours, image type, CLUT type,
  width, height and the GS registers. The image follows, then the CLUT.
- In `afs01_xu` and `afs02` there are 4,909 pictures by table walk, and
  5,043 by a magic scan that also finds nested ones:
  - 3,997 are 8-bit with a 16-bit CLUT, 909 are 8-bit with a 32-bit CLUT,
    and 3 are 4-bit;
  - 4,905 have one level;
  - the sizes are 32x32 to 512x512.
  
  About 1,945 are distinct per region, and 2,023 over the three regions.
  The track files are stored four times (`stgNNNxb`, `ab`, `_q`).
- The run's dump shows the upload: **P8, swizzled**, levels 1, with the
  TIM2 indices unchanged (Xbox swizzle of the linear index plane).
  - The plane hash from the file is the dump's `plane_hash` for 104 of the
    119 planes.
  - The CLUT is CSM1, the PS2 order: in each 32 entries, 8..15 and 16..23
    are swapped. With that undone and alpha taken as stored (0..255 on this
    port, not the PS2's 0..128), the file's 32-bit CLUT gives the exact hash
    (92 pictures).
- Not matched from files:
  - **Car bodies:** the game binds the paint palette the player picked
    (`car*.bin` subfile 27 in orange). The recolour entry serves every paint.
  - **16-bit CLUTs (`mtr_*`, the gauges):** the game's 5551 expansion is not
    a plain shift. Each 5-bit field reads one step lower than a
    `(v << 3) | (v >> 2)` expansion (`pal_cmp` output in the notes). Until
    that is settled, these get recolour entries, plus exact entries from a
    dump.
  - **Run-time text:** 8 pages at guest 0x80E92000 hold text the game draws
    into one P8 page (the car descriptions, menu captions). The dump marks
    the address volatile. No pack entry can hold them: the content changes
    with the text.
  - **Not atlases after all:** the survey found 7 UI pages it took for
    atlases built at load (car icons, ps/rpm, 1P/2P, the logo, the course
    card). Round 2's reader names all 7 from `afs01_xp`, the PAL archive
    the survey's probe did not read (D8).
- **Decision:** a CLI TIM2 reader, game agnostic. For 8- and 4-bit
  pictures it yields the indices and the CLUT. It feeds the same P8 path
  as the TGA and `paired` sources:
  - a recolour entry under the plane hash;
  - an exact entry under the file's own CLUT.
  
  The rest of the CLI already knows recolour entries (pack version 5). A
  4-bit picture is expanded to one index per byte, which the dump confirms
  only for 8-bit. Its exact entry waits for a dump.
- Two CLUT facts are per game, so they become `[enhance.textures]` keys
  with PS2 defaults:
  - `tim2_alpha = "as-is" | "ps2"` (0..128 doubled);
  - `tim2_clut16 = "5551" | "none"`: `none` gives a 16-bit CLUT picture
    its recolour entry only. Decided (Q3; the user, 2026-12-03): AM's
    gauges ship as recolour entries now (`tim2_clut16 = "none"`), and get
    exact entries once the expansion is settled.
  
  AM sets `tim2_alpha = "as-is"`.

## D4. How names and region archives join
- The three region archives give the same names apart from the suffix. A
  picture that is the same in all three has one hash and one entry. The CLI
  already merges equal hashes. A picture that differs by region (about 100:
  the menu art with English or Japanese text) is its own entry in each
  region. The pack takes all three. They cost little, and the runtime picks
  by hash, so the game's language choice needs no pack setting.
- The survey's run read the PAL archive (`afs01_xp`: its `demo01_xp`,
  `demo03_xp` and `demo05_xp` art was drawn), so which region a player's
  game reads is the console's setting, not the disc's: one more reason to
  take all three.
- The duplicate track files (`xb`, `ab`, `_q`) hash alike, so each picture
  is built once.

## D5. Dump-only first pack (no CLI change)
- `sources = ["dump"]` works today with the workspace CLI. Done once on the
  Mac (Metal, headless, `SDL_AUDIODRIVER=dummy`, the pad script
  `runs/am-release/race.txt`: intro, menus, a race):
  - 120 textures, 23 MB;
  - inventory: 247 entries, all unnamed;
  - estimate `ui`: 24 entries, 32.5 MB at 2x;
  - estimate `all`: 117 MB with BC;
  - `build --preset ui`: 3 s, a version 5 pack with 16 recolour entries;
  - a Metal run at render scale 2 with it: the pack loads (`24 ui, v5`), 17
    hits, and the car select draws right.
- Limits:
  - The pack covers only what someone played. One race on one course
    dumped 2 track files out of 18.
  - AM draws its menu art on 3D meshes (the TV frames, the cards: am-hud-fix
    D1), so `drawn_2d` puts most menus in `world`. A dump-only `ui` preset
    takes only the HUD sprites.
  - Entries have no names, so the owner's rules go by hash.
- **Decision:** document the dump-only path as the stopgap in AM's docs, and
  make the AFS and TIM2 sources the real pack. Dumps stay in the sources for
  the atlases, the paint colours seen and the 16-bit CLUTs (`sources =
  ["afs", "dump"]`).

## D6. Classes for AM
Each class is set by name pattern, over `<archive>/<entry>/<index>`. The
dump's 2D/3D split is in `notes/am-texpack/classes_race1.txt`.

| Class | Files | What |
|---|---|---|
| `font` | `*/font.bin/*` | the 128x64 Latin font page |
| `text` | `*_xj.bin/*`, `*_xp.bin/*`, `*_xu.bin/*`, `*_e.bin/*`, `*_k.bin/*`, `*_n.bin/*` | menu art with region text (demo, dm_car, dress, tune, gr_item, menu_item, the `_e` sprites) |
| `ui` | `*/demo*.bin/*`, `*/dm*_spr*.bin/*`, `*/pad_*spr*.bin/*`, `*/cap_logo_spr.bin/*`, `*/loading.bin/*`, `*/nintendo.bin/*`, `*/yn00tex.bin`, `*/mtr_*.bin/*`, `*/cockpit.bin/*` | menus, the loading card, the gauge cluster (mtr_: 69 meters × 4 pictures), the cockpit HUD; `yn00tex.bin` is a bare TIM2, not a packed file, so its pattern has no `/*` |
| `world` | `*/stg*.bin/*` (stg_eft too), `*/test_stg*.bin/*`, `*/car[0-9]*.bin/*`, `*/car_com.bin/*`, `*/car_ch_wheel.bin/*`, `*/_x_envtex*.bin/*`, `*/_x_effect.bin/*`, `*/rain.bin/*`, `*/ncw_tex*.bin/*`, `*/rs_deftex_xbox.bin/*` | tracks, cars, wheels, environment maps, effects. The list also keeps out every named world entry it does not match |

- Text in the region files is detected by name, not by "differs across
  regions". Many of a `demo*_xu` file's pictures are the same in every
  region, and those are art, not text. A later refinement could mark as
  `text` only the pictures whose digests differ by region. Decided (Q4;
  the user, 2026-12-03): the text class goes by file name.
- The gauges (`mtr_*`) are `ui`. They are drawn as a screen-space model,
  which the hud mod moves (am-hud-fix D1). Their texture is the one the
  player reads at speed.
- Movies (SFD), the run-time text page and the 320x448 linear copies are not
  packable and are left out with their reason.

## D7. Treatment (tracked config/enhance-textures.toml)
- The CLI's defaults: `ui` through `xbr` at the render scale, `text` at 2x
  BC3, `font` at 4x `xbr`, `world` `lanczos` 2x with `auto` encode. Since
  D11, `ui` and `font` go through `xbr` at 4x and `text` through `xbr` at
  2x.
- The cel-shaded look (flat fills, black outlines) may suit `xbr` for
  `world` too. Decided (Q2; the user, 2026-12-03): `enhance textures
  compare` on a track tile and a car body first, and the user picks the
  world upscaler from the grid. Until then the config keeps the CLI's
  default.
- Car bodies: `edges = "clamp"` (UV islands). Tracks keep the recorded or
  `wrap` default.

## D8. Gates
- **CLI:** `uv run pytest tests` and `uv run ruff check . && uv run ruff
  format --check .` in `xboxrecomp-cli/`. New tests cover:
  - AFS with and without a name table;
  - `lz16w` on hand-made streams (literal, short token, long token, end
    mark, a bad distance);
  - the offset-table splitter;
  - TIM2 8-bit and 4-bit with 16- and 32-bit CLUTs, and CSM1 order;
  - a synthetic plane hash checked against `tex_hash(swizzle(...))`.
- **AM:** `uv run pytest scripts`, `uv run ruff check . && uv run ruff
  format --check .`. Add a `scripts/test_*` case that game.toml's
  `[enhance.textures]` parses and its class patterns are disjoint.
- **Inventory on the owner's dump:** at least 95% of the dumped planes that
  a file can hold are named by the AFS source. Measured with the CLI's
  `afs` source over all four archives (round 2): 111 of 119 dumped planes
  (93.3%) are named, and the 8 left are all the run-time text page at
  guest 0x80E92000, which no file holds (volatile; D3). That is 111 of
  111 (100%) of the file-held planes. The 7 "assembled atlases" of the
  survey were not assembled: they are the PAL archive's (`afs01_xp`)
  menu art, which the survey's probe (`afs01_xu` only) did not read.
- **Mac Metal A/B:** the menus and a race, without a pack (stock) and with
  the `all` pack at render scale 2. Frames with no pack are byte-identical
  to a build without this change. Silent (`SDL_AUDIODRIVER=dummy`), under
  the Mac lock.
- **PC D3D11 A/B** (native Windows when up, else Proton on the Linux/Proton host or the
  Deck): the same two runs. The pack loads (`[ENHANCE] textures.pack ...`)
  and the hit count is in the log. No goldens change: a golden runs without
  a pack, and this change touches no executed code.
- **iPhone load check:** the `all` pack (BC entries in it) on the iPhone 17
  Pro build of am-ios. The log shows the BC capability
  (`supportsBCTextureCompression`, `s_bc`). With BC, the entries load. With
  no BC, the runtime says "this GPU has no BC textures" once and those
  entries stay at the guest's. Record which, and the hit count.

## D9. The UI pack keeps every region's text (the user, 2026-12-03)
- The `ui` preset builds the text of all three region archives (`afs01_xj`,
  `_xp`, `_xu`), with no single-language build. D4 already takes all three
  for the runtime's sake: the game reads its console's region, and the pack
  picks by hash.
- The size this costs is accepted: the `ui` pack at render scale 2 is
  935.5 MB (1236 entries: 317 ui, 917 text, 2 font), of which text BC3 is
  about 590 MB (round 2 build, `runs/am-texpack/pack-ui`).

## D10. The world upscaler: Upscayl high-fidelity-4x, sharpened (the user, 2026-12-03)
- Picked from the compare grids (`runs/am-texpack/compare2` to `compare4`):
  high-fidelity-4x keeps the plain track walls plain, where
  realesr-general-x4v3, digital-art-4x and the upscayl standard and lite
  models draw dark outlines round every crack, and its decal text keeps its
  glyph shapes (UltraSharp and UltraMix warp some). Its fault is softness:
  slightly under the source's own edge contrast.
- So the world class gets the CLI's `sharpen` pass after the shrink to 2x,
  radius 1, amount 0.75 (xboxrecomp-cli `texpack/sharpen`), which the
  compare4 sweep put between 0.5 (back to the source's crispness) and 1.0
  (crisp text, darker wall stipple). No `dering`: on this model it moved
  values by 1 to 3 levels and changed nothing visible.
- The model runs at its native 4x and the build shrinks to 2x
  (`scales = [4]`), as in the grid. The tool and the model name are the
  machine's (`enhance-textures.local.toml`); the CLI keeps both out of the
  tracked file. The model's licence is Upscayl's and was not checked here;
  packs are never distributed.
- The speed cost is accepted: about 2.5 s per 256x256 texture against 0.5 s
  for realesr-animevideov3, and TTA (`-x`) is not used: 3.4 times the time
  for a slightly softer result.

## D11. The HUD and font through xBR 4x, the text at 2x (the user, 2026-12-04)
- Picked from the font round's grid (`runs/am-texpack/font-compare/`: the
  race HUD sheet `cockpit.bin/5`, the font page `font.bin/0` and the
  run-time glyph page; columns original, xBR 4x, xBR 8x, high-fidelity-4x
  sharpened, and two potrace vector fills). xBR 4x keeps the outlined
  digits' and the letters' strokes square and their outlines whole; the
  model rounds them and greys the white, and the vector fills bend the
  2-texel strokes.
- `config/enhance-textures.toml`: `ui` and `font` at `scale = 4`, `text`
  at `scale = 2`, all with `upscaler = "xbr"` (named for `font`, whose CLI
  default fits a typeface when one is installed) and `mips = "guest"`. At
  render scale 2 the game draws the 4x ones at about half the entry's
  size, and `guest` levels halve the scale so the texel edges stay on the
  guest's, as BLiNX 2's ui, text and font classes do. `text` keeps the
  CLI's BC3 encode. The world stays as D10 decided.
- Why `text` stays at 2x: with all three at 4x the `ui` preset came to
  4.9 GB (text 3.1 GB, ui 1.8 GB, font 1.4 MB), against D9's 935.5 MB at
  the render scale. Almost all of it is the text class's 917 menu sheets;
  at 2x they are about 0.8 GB and the preset about 2.6 GB (the user,
  2026-12-04, after the 4x size was reported).
