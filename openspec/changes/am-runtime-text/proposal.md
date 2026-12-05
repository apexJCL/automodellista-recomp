# Proposal: crisp run-time text for Auto Modellista

## Why
At render scale 2 to 4, Auto Modellista's run-time text stays at the
console's pixel size. That covers the car descriptions, the menu captions
and the help lines, in English and in Japanese. A texture pack cannot
hold this text, because the game draws it as it runs, into a glyph cache
page whose bytes change with every screen.

The assessment (2026-12-03; runs `runs/am-runtime-text/`)
found:

- **Writer.**
  - `sub_00124C60` reads a string as UTF-8, or as Shift-JIS when the
    dashboard language is Japanese.
  - `sub_00124000` gives each new character a 22x22 cell, 11x11 cells to
    a 256x256 P8 page, at most 242 glyphs on two pages. It queues one
    sprite per character that samples its cell at 1:1.
  - `sub_00124AC0` (UTF-8) or `sub_00124880` (SJIS) copies the glyph's
    2-bit 20x20 bitmap into the cell unchanged. XGSwizzleRect then writes
    the page (guest 0x80E92000 for the first one).
- **Glyph source.**
  - Latin: `cleB1020.bin`. It holds a 0x1100-byte UTF-8 page table, then
    215 glyphs.
  - Japanese: `s20rm04.bin`, 7808 glyphs in JIS X 0208 order.
  - Both sit in `afs01_*`, are the same in all regions, and are already
    2 bits per pixel with the border (palette index 1), the
    anti-aliasing (2) and the white (3) baked in. The stock glyphs are
    exactly 20x20: no finer source exists.
- **Path to the screen.**
  - The quads sample the page directly, point-filtered. There is no copy
    or render target in between.
  - A 3x page swapped in through a pack reached the screen 1:1 at render
    scale 3. Every host texel landed on one host pixel on a fixed grid.

## What changes
- **Toolkit (shared, generic):**
  - **Host image hook:** "a provider supplies the host image of a guest
    texture". Metal and D3D11 ask the providers before the pack lookup,
    and an answer goes up at its own size. With no provider the upload
    is stock.
  - **First provider, the glyph-page compositor:**
    - It is driven by a glyph file (`.xrgl`) that the CLI builds.
    - It recognises a glyph-cache page by its shape, then each cell by
      the hash of its bitmap.
    - Each known cell is drawn from the glyph's image at the live render
      scale, coloured with the palette the game has bound, so per-style
      palettes still work.
    - Unknown cells go through the integer xBR in C.
    - It is switched by the config key `textures.glyphs`
      (`RECOMP_TEXTURES_GLYPHS`): unset means stock.
- **CLI (shared, data-driven):**
  - `enhance glyphs` reads the game's glyph files as `[enhance.glyphs]`
    describes them and draws every glyph the game can show.
  - The outlines are BIZ UDGothic Bold, fetched at build time from
    google/fonts at a pinned commit with its OFL text, checked by sha256
    and cached; nothing ships it. Each set gets one scale, squeeze, weight and
    placement, with no fitting per glyph.
  - It writes `dist/enhance/glyphs/glyphs.xrgl` at the requested render
    scales.
  - For a JIS set it draws only the characters the game's text uses.
- **AM (game.toml, docs):**
  - `[enhance.glyphs]` describes the two sets.
  - `docs/env.md` lists `RECOMP_TEXTURES_GLYPHS` and the Japanese A/B
    key (`RECOMP_SYSTEM_LANGUAGE=ja`).
  - The feature is opt-in and off by default: `textures.glyphs` is unset.

## Not in this change
- The HUD and font-atlas redraw step.
- GLES. It has neither render scale nor packs yet: the hook is announced
  as ignored there, and the gap is listed in TASKS.
- `alTN1020.bin`, an Arial-like face with the same layout. No run showed
  it in use. The same set row covers it once one does.

## Impact
- When off, nothing changes: no provider is registered, and the upload
  path costs one load and one branch.
- When on, a P8 256x256 upload costs one unswizzle and one scan. A page
  that changes costs about 1 ms of CPU at scale 3, only when it changes.
