# Design: crisp run-time text for Auto Modellista

## D1. The host image hook (toolkit, `src/kernel/nv2a_host_image.{h,c}`)
- **Provider.** A provider is a function and a user pointer. It gets
  guest memory, the stage (`struct nv2a_stage`: offset, format, size,
  palette), the stage hash and the live `render.scale`.
- **Answer.** It answers with a single-level A8R8G8B8 image at any size,
  or declines. The image stays valid until that provider's next call.
- **Order.** There are at most 4 providers, asked in the order they were
  added. The first answer wins.
- **Placement.** It lives in the kernel library beside `nv2a_tex_pack`,
  so the backends never link the enhancements layer.
- **Metal and D3D11.** `tex_upload` asks the providers first, then the
  pack.
  - The upload's scale is `nv2a_stage_pack_scale(guest w, host w)`. So
    the LOD, `render.snap_2d` (which leaves pack-scaled textures alone)
    and the mip handling treat the answer as a pack entry.
  - `tex_dump` still writes the guest texels.
  - A device that refuses the size falls back to the guest texels.
  - A raw-YUV stage is never offered.
- **When the answer changes without new texels.** A provider added or
  removed, or a new `render.scale` seen at the flip (`nv2a_host_image_flip`
  in the walker, beside `nv2a_tex_pack_flip`), bumps the pack generation
  (`nv2a_tex_pack_bump_gen`). Every cached texture then goes up again.
- **GLES** has neither render scale nor packs (`opts_drop` on the
  `gles/backend` branch, which is not in `posix-host/portability` yet).
  When it merges, its `opts_drop` adds `textures.glyphs` to the keys it
  announces as ignored; until then the gap is listed in TASKS.

## D2. The glyph file (`.xrgl`, little-endian, `docs/formats/glyph-pages.md`)
**Header, 80 bytes:**

| Offset | Field |
|---|---|
| 0 | `"XRGL"` |
| 4 | u32 version 1 |
| 8 | u32 page w, u32 page h |
| 16 | u32 guest format: `0x0B` (P8) |
| 20 | u32 cell w, u32 cell h |
| 28 | u32 glyph w, u32 glyph h |
| 36 | u32 max index (3) |
| 40 | u32 scale count (1 to 4), u32 scales[4] |
| 60 | u32 glyph count |
| 64 | u8 ramp[4]: the transparent, border, AA and fill indices (AM: 0, 1, 2, 3) |
| 68 | 12 reserved bytes, 0 |

The index starts at offset 80.

**Index:** one 16-byte row per glyph, sorted by key: u64 key, u64 payload
offset.
- The key is `nv2a_tex_hash` (the pack's hash, seed `NV2A_TEX_HASH_SEED`)
  over the glyph's `glyph w x glyph h` index bytes, one byte per texel,
  row-major.

**Payload:** for each scale in header order, a `(cell w x S) x (cell h x S)`
byte image. Each byte is a level on one ramp:
- 0 is index 0, transparent.
- 1 to 127 are border coverage over transparent: indices 0 and 1, weight
  `v * 255 / 127`. When index 0's alpha is 0 the border keeps its RGB and
  only its alpha fades: the blend runs on straight alpha, and fading the
  RGB too would darken the fringe.
- 128 to 255 are fill coverage over the border, through the AA index:
  `t = (v - 128) / 127`. Below 0.5 it is indices 1 and 2, weight
  `2t * 255`; from 0.5 it is indices 2 and 3, weight `(2t - 1) * 255`.

At upload, each (i0, i1, w) is coloured with the bound palette through
`nv2a_tex_pack_recolour_texels`, the v5 recolour entries' blend. So a
style's palette (white, grey, any colour) is what the text shows, as at
stock. One byte per pixel keeps a 2000-glyph Japanese set at scales 2 to 4
near 26 MB.

## D3. The compositor (toolkit, `src/kernel/nv2a_glyph_pages.{h,c}`)
- **Cheap refusal.** It refuses at once unless the stage matches the
  file's format and size and has one level.
- **Shape check.** It unswizzles the indices (`xbox_unswizzle_rect`). A
  glyph-cache page has:
  - no index above max;
  - only zeros in each cell's gutter (the columns and rows past the
    glyph box) and past the last full cell;
  - at least one cell found in the index.

  Anything else is declined, so it is uploaded as stock. AM's own P8
  256x256 art has indices above 3 and is never taken.
- **Drawing.**
  - The output is `(page w x S)` square, filled with palette index 0
    (AM's is transparent).
  - A found cell gets its glyph's level image at the live scale S,
    coloured with the bound palette.
  - An empty cell stays index 0.
  - An unknown cell, or every cell when the file lacks S, is decoded
    through the palette at 1x and scaled by the integer xBR
    (`nv2a_xbr.c`, a C port of the CLI's `enhance/scaler.py`, levels 1
    and 2, scales 2 to 4). For S above 4 it is xBR 4 then nearest, and
    for S = 1 the provider declines.
- **Cost.** The output buffer is kept and grown. Hashing 121 cells,
  drawing them and colouring a 768x768 page takes about 1 ms. Per-cell
  results are not cached, because the page changes only when a glyph is
  added.
- **Loading.** The enhancements layer loads the file from `textures.glyphs`
  (resolved like `textures.pack`: absolute, the textures folders, or
  beside the executable) and adds the compositor as a provider. A bad
  file is reported, and the run stays stock.
- **Log line:** `textures.glyphs=<file> (<n> glyphs, cell WxH, scales
  a,b,c)`. Under `RECOMP_TRACE=glyphs`, a line per composed page gives
  cells found, unknown and empty.

## D4. The CLI builder (`enhance glyphs`, `xboxrecomp_cli/enhance/glyphs.py`)
`[enhance.glyphs]` in game.toml holds:
- `afs`: the archives (patterns, as in `[enhance.textures]`);
- the geometry: `page`, `cell`, `glyph`, `max_index`;
- `scales` (default [2, 3, 4]);
- `font`: a fetched font's name (fetched once at build time from
  google/fonts at a pinned commit, sha256-checked and cached with its
  OFL.txt in `third_party/fonts/`) or a path to a font file;
- `[[enhance.glyphs.set]]` rows. Each names its entry, its `layout` and
  its metrics.

**Layouts (generic, named by form):**
- `utf8-paged`: a `header`-byte table. Byte `cp >> 8` names a page p,
  and the u16 at `(p * 256 + (cp & 255)) * 2 - 256` is the glyph index
  plus one. Glyphs follow at `header`.
- `jis`: glyph k is JIS X 0208 row `0x21 + k / 94`, cell `0x21 + k % 94`,
  with no header. The rows `roman_row` and `kana_row` map through JIS
  X 0201 (roman: ASCII with 0x5C as ¥ and 0x7E as ‾; kana: the
  half-width katakana 0xA1 to 0xDF). Every other row goes through Shift-JIS
  (cp932) to Unicode.

**Metrics** (guest pixels, one set each; no fitting per glyph):
- `half`: cap height, baseline row and ink centre x of the half-width
  glyphs.
- `full`: ink height and centre (x, y) of a reference full-width
  character.
- `squeeze` (horizontal factor) and `weight` (extra stroke, in guest
  pixels).

The outline is the font's own glyph, at one scale per set. Half-width
Latin letters are centred on the stock ink centre (5.0 for cleB1020,
4.9 for s20rm04's row 0x29), which keeps the stock rhythm.

**Style:**
- The fill is the font's coverage at S times.
- The border is that coverage dilated by one guest pixel (S host
  pixels), which keeps the stock look: a 1-pixel blue-grey border, the
  AA between, white inside.

**Which glyphs:**
- Every glyph of a `utf8-paged` set (215).
- For a `jis` set with `codes = "text"`: every glyph of the non-kanji
  rows (0x21 to 0x2F, the JIS X 0201 rows among them), and the kanji whose
  characters appear in the game's text: Shift-JIS runs that hold at least
  two kana, in `default.xbe` (menus, car descriptions) and in the archive
  entries the set's `text_entries` names. For AM those are `ask.bin` (the
  help) and `mail_tbl01.bin` and `mail_tbl02.bin` (the mails); the other
  entries that scan as Shift-JIS are image data.
- For AM that is 1901 of 7808 glyphs: 762 non-kanji and 1139 kanji.
  `default.xbe` alone gives 723 kanji; the three tables add 416.
- A glyph whose bitmap is empty, or has no outline in the font, is left
  out, so the runtime uses xBR for it.
- Two glyphs with the same bitmap share one entry; the first wins, and
  the CLI says so.

**Font:**
- BIZ UDGothic Bold (Morisawa, OFL 1.1) is fetched at build time, never
  shipped: from google/fonts at commit
  01ac47e0b1cddbc298334c69a5dfafb0205ffa28, `ofl/bizudgothic/`.
- The font and its `OFL.txt` are each pinned by sha256 in the CLI
  (`BIZUDGothic-Bold.ttf` 98a528b6…13f3, `OFL.txt` e753d715…28bc); a
  mismatch is refused.
- They are cached in the game's `third_party/fonts/`, which is gitignored.
  Another font can be given with `--font`.

**Output:** `dist/enhance/glyphs/glyphs.xrgl`, plus a preview PNG of each
set at the first scale.

## D5. AM
- **game.toml `[enhance.glyphs]`:**
  - `afs01_xu.afs` only (the glyph files are byte-identical in xj and xp);
  - page 256x256, cell 22x22, glyph 20x20, bpp 2, max index 3, ramp
    0 1 2 3, all named in game.toml rather than left to CLI defaults;
  - set `latin`: `cleB1020.bin`, utf8-paged, header 0x1100, half cap 12,
    baseline 17, centre 5.0;
  - set `japanese`: `s20rm04.bin`, jis, `roman_row = 0x29`,
    `kana_row = 0x2A`, half cap 14, baseline 17, centre 4.9, full
    reference 国 with ink 16 and centre (10, 9.75); `codes = "text"`
    with `text_entries` `ask.bin`, `mail_tbl01.bin` and `mail_tbl02.bin`
    (1901 glyphs, 1139 of them kanji).
- **Enabling it:** `textures.glyphs = "glyphs.xrgl"`, with the file in
  the textures folder. It is off by default (unset).
- **Japanese A/B:** `RECOMP_SYSTEM_LANGUAGE=ja`. XGetLanguage
  (`sub_001799E1`, XC_LANGUAGE) returns 2, and the game takes the SJIS
  path.

## D6. Checks
- **ctest `tests/host_image`:**
  - provider order, a decline, the generation bumps (add, remove, a new
    scale);
  - a written `.xrgl` loaded and every refusal;
  - a synthetic swizzled page composed at 2x and 3x:
    - found cells exact against the recolour formula;
    - an unknown cell through xBR;
    - an empty cell transparent;
  - a page with an index of 4, or a dirty gutter, declined;
  - xBR on a flat image stays flat, and a diagonal gets its blend.
- **CLI pytest:**
  - the utf8-paged and jis decoders;
  - JIS X 0201 rows;
  - writer and reader round trip;
  - the key matching the C hash vector;
  - a small render with the fetched font (skipped when it is not cached);
  - the manifest keys.
- **Runs (Mac Metal, headless, silent, render scale 3), off and on in
  English and Japanese:**
  - the car-select description;
  - a menu caption;
  - one more text screen.

  Crops checked for alignment and clipping.
- **D3D11:** a Windows build. The PC run belongs to the round's sweep.
