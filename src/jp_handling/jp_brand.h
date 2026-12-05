/*
 * jp_brand.h - "Auto Modellista: International" (openspec change
 * am-jp-handling, design D13): what the JP handling mod changes in what
 * the game shows and says while it is on.
 *
 * - The title logo: the two top tiles of the title screen and the small
 *   copy of the logo lose "U.S.-tuned" and get "international" on the
 *   same arc, drawn from the tile as the game made it (the player's own
 *   art) in a stroke font of ours, at the render scale.
 * - The title call: NA_0181.adx in afs00.afs says "Auto Modellista,
 *   U.S. tuned!"; its frames from 1.90 s (the gap between the two) are
 *   zeroed as they are read, so it says "Auto Modellista!".
 *
 * Pure: no mod API, no guest memory, so scripts/c/jp_brand_check.c can
 * test it on synthetic tiles and streams. jp_mod.c registers it.
 */
#ifndef JP_BRAND_H
#define JP_BRAND_H

#include <stddef.h>
#include <stdint.h>

/* The title tiles the logo is on, by pack hash (demo01_xu.bin pictures 3,
 * 0 and 1; the same pictures as _xj and _xp, so every language). */
#define JP_BRAND_TILES 3u
extern const uint64_t jp_brand_tile_hash[JP_BRAND_TILES];

/* The largest render scale drawn at; a larger one is drawn at this. */
#define JP_BRAND_MAX_SCALE 4u

/* Tile `tile` (an index into jp_brand_tile_hash) as the game made it,
 * src (A8R8G8B8, w x h, 256 x 256), into out at scale (out holds
 * (w * scale) x (h * scale) texels): the logo's "U.S.-tuned" erased and
 * "international" drawn. Returns 0 (out untouched) when the tile is not
 * the size the logo needs or no part of the logo's arc is on it. */
int jp_brand_tile(int tile, const uint32_t *src, uint32_t w, uint32_t h, unsigned scale,
                  uint32_t *out);

/* The index of hash in jp_brand_tile_hash, or -1. */
int jp_brand_tile_of(uint64_t hash);

/* "international" laid flat, as jp_brand_tile bends it onto the arc: the
 * ink's coverage (0..1) of a pixel px x-heights wide at (u, v), u along
 * the text from its first letter's left, v up from the baseline, both in
 * x-heights; and the text's width, its slant included. The checks count
 * its letters and counters at the render sizes with these. */
float jp_brand_text_ink(float u, float v, float px);
float jp_brand_text_width(void);

/* The title call's cut (afs00.afs). The filter sees each read: off is the
 * file offset of buf[0]. A read over the clip's header checks it (the
 * place, mono 48 kHz 4-bit ADX, 187944 samples) and arms or disarms the
 * cut; while armed, the clip's frames from the cut on read as zero.
 * Returns the bytes zeroed. */
struct jp_brand_adx {
    int armed;          /* the header matched at the last read over it */
    int said;           /* the header was seen (matched or not) */
    int mismatch;       /* the last header read did not match */
};
#define JP_BRAND_ADX_AT       0x1A382800u   /* NA_0181.adx, afs00.afs entry 232 */
#define JP_BRAND_ADX_DATA     36u           /* the header's data offset + 4 */
#define JP_BRAND_ADX_FRAME    18u           /* one mono frame: 32 samples */
#define JP_BRAND_ADX_SAMPLES  187944u
#define JP_BRAND_ADX_CUT      2850u         /* frame of sample 91200, 1.90 s */
uint32_t jp_brand_adx_read(struct jp_brand_adx *st, uint64_t off, uint8_t *buf, uint32_t len);

#endif /* JP_BRAND_H */
