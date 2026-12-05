# Tasks: crisp run-time text for Auto Modellista

## 1. Assessment
- [x] 1.1 The writer, the glyph source and the path to the screen. A 3x
  page through a pack reaches the screen 1:1 (comment,
  2026-12-03).
- [x] 1.2 The user's choice: the outline redraw, Japanese in scope, BIZ
  UDGothic Bold, no fitting per glyph (2026-12-03).

## 2. Toolkit (`feat/ITEM-host-image-hook`, off `posix-host/portability`)
- [x] 2.1 `nv2a_host_image.{h,c}`: providers, the generation, the flip
  check.
- [x] 2.2 Metal and D3D11 `tex_upload` ask the providers before the pack.
- [x] 2.3 `nv2a_xbr.c`: integer xBR, levels 1 and 2, scales 2 to 4.
- [x] 2.4 `nv2a_glyph_pages.{h,c}`: the `.xrgl` reader and the
  compositor.
- [x] 2.5 Enhancements: `textures.glyphs` (`RECOMP_TEXTURES_GLYPHS`),
  loaded like the pack, and the log line; `RECOMP_TRACE=glyphs`. GLES is
  not on `posix-host/portability` yet: 5.1.
- [x] 2.6 `docs/formats/glyph-pages.md`, and config.md's row.
- [x] 2.7 ctest `tests/host_image`.

## 3. CLI (`feat/ITEM-glyph-pages`, off `main`)
- [x] 3.1 `enhance/glyphs.py`: the layouts, the metrics, the style, the
  writer.
- [x] 3.2 BIZ UDGothic Bold with its OFL.txt, fetched at build time from
  google/fonts at a pinned commit, checked by sha256 and cached in
  `third_party/fonts/` (never bundled).
- [x] 3.3 `[enhance.glyphs]` in `manifest.py` and `docs/manifest.md`,
  and the `enhance glyphs` command.
- [x] 3.4 Tests: decoders, writer round trip, hash vector, render.

## 4. AM (`feat/ITEM-runtime-text-main`, off main a3c51b5)
- [x] 4.1 game.toml `[enhance.glyphs]`.
- [x] 4.2 `docs/env.md`: `RECOMP_TEXTURES_GLYPHS`, the Japanese A/B.
- [x] 4.3 Mac Metal A/B at scale 3, in English and Japanese, off and on
  (runs/am-runtime-text/ab_*): every cell of every page found (0 xBR),
  the car description, the menu caption and the load prompt aligned and
  unclipped; the prompt's grey style keeps its palette.
- [x] 4.4 Windows build (D3D11, cross-built on the Mac). The user's Deck
  run (2026-12-04): native Linux, D3D11 over dxvk-native, the glyph file
  built from the public pins (toolkit blinx2-v0.17.3, CLI v0.26.0); the
  user confirmed "the text renders nicely now". Native Windows goes to
  the round sweep.

## 5. Follow-ups
- [ ] 5.1 GLES: the hook once GLES has render scale and packs (TASKS).
- [ ] 5.2 `alTN1020.bin`: find its user and add a set row.
