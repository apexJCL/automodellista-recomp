/*
 * jp_brand_check.c - jp_brand.c on synthetic input (scripts/test_jp_brand.py):
 * a tile drawn like the title logo's top left (the box's blue, a gold
 * arc where "U.S.-tuned" sits, a red disc and a transparent corner) and
 * a fake ADX stream read in pieces; the new text's letters, which must
 * stay apart with their counters open at the render sizes. No game file.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "jp_brand.h"

static int s_checks, s_failed;
#define CHECK(c) do { s_checks++; if (!(c)) { s_failed++; \
    fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

#define BLUE 0xFF1F4C7Au
#define GOLD 0xFFCCAD35u
#define RED  0xFFCB333Au

static int is_gold(uint32_t c)
{
    int r = (c >> 16) & 255, g = (c >> 8) & 255, b = c & 255;
    return g > 120 && b < 90 && r > 150;
}

/* The logo's top-left tile: the arc (centre 254.6, 195.8) a band of gold
 * from radius 142 to 166 over -142 to -90 degrees, cut into "letters". */
static void make_tile(uint32_t *t)
{
    int x, y;
    for (y = 0; y < 256; y++)
        for (x = 0; x < 256; x++) {
            float dx = x + 0.5f - 254.6f, dy = y + 0.5f - 195.8f, r = hypotf(dx, dy);
            float a = atan2f(dy, dx) * 180.0f / 3.14159265f;
            uint32_t c = BLUE;
            if (x < 8 && y < 8)
                c = 0;                              /* the rounded corner */
            else if (hypotf(x - 250.0f, y - 210.0f) < 75.0f)
                c = RED;                            /* the disc */
            else if (r > 142 && r < 166 && a > -142 && a < -90 && ((int)(a * 2) & 3))
                c = GOLD;
            t[y * 256 + x] = c;
        }
}

static void test_tile(void)
{
    static uint32_t src[256 * 256], out[256 * 256], big[512 * 512];
    int x, y, gold_in = 0, gold_out = 0, changed_far = 0, red_kept = 1, alpha_kept = 1;

    CHECK(jp_brand_tile_of(0x53177A294C58F76Eull) == 0);
    CHECK(jp_brand_tile_of(0x6A73886DACE3A384ull) == 2);
    CHECK(jp_brand_tile_of(1) == -1);

    make_tile(src);
    for (y = 0; y < 256; y++)
        for (x = 0; x < 256; x++)
            gold_in += is_gold(src[y * 256 + x]);
    memset(out, 0xAB, sizeof out);
    CHECK(jp_brand_tile(0, src, 256, 256, 1, out) == 1);
    for (y = 0; y < 256; y++)
        for (x = 0; x < 256; x++) {
            uint32_t s = src[y * 256 + x], o = out[y * 256 + x];
            float r = hypotf(x + 0.5f - 254.6f, y + 0.5f - 195.8f);
            gold_out += is_gold(o);
            if ((r < 128 || r > 180) && s != o)
                changed_far++;
            if (s == RED && o != RED)
                red_kept = 0;
            if (s == 0 && o != 0)
                alpha_kept = 0;
        }
    /* "U.S.-tuned" gone, "international" in its gold: fewer gold pixels
     * than the band, but text. Nothing far from the arc, the disc and the
     * transparent corner are untouched. */
    CHECK(gold_in > 1500);
    CHECK(gold_out > 150 && gold_out < gold_in);
    CHECK(changed_far == 0);
    CHECK(red_kept);
    CHECK(alpha_kept);
    /* The band's far left (-141.5 degrees, before "international" starts
     * on the tile) is blue now. */
    {
        float a = -141.5f * 3.14159265f / 180.0f;
        int px = (int)(254.6f + 160 * cosf(a)), py = (int)(195.8f + 160 * sinf(a));
        CHECK(out[py * 256 + px] == BLUE);
    }

    /* Scale 2: the same image, twice the texels; the text's coverage
     * scales with the area. */
    CHECK(jp_brand_tile(0, src, 256, 256, 2, big) == 1);
    {
        int g2 = 0;
        for (y = 0; y < 512 * 512; y++)
            g2 += is_gold(big[y]);
        CHECK(g2 > 3 * gold_out && g2 < 5 * gold_out);
        CHECK(big[0] == 0 && big[511 * 512 + 511] == src[255 * 256 + 255]);
    }

    /* Not the logo's tile: the wrong size, a tile with no box blue on the
     * arc, an index out of range. out is left alone. */
    memset(out, 0xAB, sizeof out);
    CHECK(jp_brand_tile(0, src, 128, 256, 1, out) == 0);
    CHECK(jp_brand_tile(3, src, 256, 256, 1, out) == 0);
    for (y = 0; y < 256 * 256; y++)
        src[y] = RED;
    CHECK(jp_brand_tile(0, src, 256, 256, 1, out) == 0);
    CHECK(out[0] == 0xABABABABu);
}

/* ---- the letters' clearance ----
 *
 * "international" flat at the logo's x-height (21 texels a render scale
 * step): its ink (coverage 1/2 or more) is 15 pieces, the 13 letters and
 * the two dots of "i", so no two letters run together; its clear
 * background (coverage under 2%) has exactly 4 holes, the counters of
 * "e", "a", "o" and "a" ("e"'s lower right is open, so it is not a
 * second hole), each at least 2 texels each way and 4 in all at scale 1.
 * A counter that fills in (the first font's "a" and "e", whose bars
 * left no gap: "internotionol") fails here. */
#define RW 1100
#define RH 170
static uint8_t s_ink[RH][RW], s_seen[RH][RW];
static int s_qx[RW * RH], s_qy[RW * RH];

/* The component of (x, y) whose s_ink is `want`, 8- or 4-connected:
 * its area and bounding box; touch: it reaches the raster's border. */
static int flood(int w, int h, int x0, int y0, int want, int conn8, int *bw, int *bh, int *touch)
{
    int n = 0, head = 0, minx = x0, maxx = x0, miny = y0, maxy = y0;
    s_seen[y0][x0] = 1;
    s_qx[n] = x0;
    s_qy[n++] = y0;
    *touch = 0;
    while (head < n) {
        int x = s_qx[head], y = s_qy[head++], dx, dy;
        if (x == 0 || y == 0 || x == w - 1 || y == h - 1)
            *touch = 1;
        minx = x < minx ? x : minx;
        maxx = x > maxx ? x : maxx;
        miny = y < miny ? y : miny;
        maxy = y > maxy ? y : maxy;
        for (dy = -1; dy <= 1; dy++)
            for (dx = -1; dx <= 1; dx++) {
                int nx = x + dx, ny = y + dy;
                if ((!dx && !dy) || (!conn8 && dx && dy) || nx < 0 || ny < 0 || nx >= w || ny >= h)
                    continue;
                if (s_seen[ny][nx] || s_ink[ny][nx] != want)
                    continue;
                s_seen[ny][nx] = 1;
                s_qx[n] = nx;
                s_qy[n++] = ny;
            }
    }
    *bw = maxx - minx + 1;
    *bh = maxy - miny + 1;
    return n;
}

static void test_clearance(void)
{
    unsigned scale;
    for (scale = 1; scale <= JP_BRAND_MAX_SCALE; scale++) {
        float xh = 21.0f * scale, px = 1.0f / xh;
        int w = (int)((jp_brand_text_width() + 0.5f) * xh) + 2, h = (int)(1.9f * xh) + 2;
        int x, y, pieces = 0, holes = 0, small = 0, bw, bh, touch;
        if (w > RW || h > RH) {
            CHECK(!"the raster is too small");
            return;
        }
        for (y = 0; y < h; y++)
            for (x = 0; x < w; x++) {
                float c = jp_brand_text_ink((x + 0.5f) * px - 0.25f, (h - y - 0.5f) * px - 0.25f, px);
                /* 2: ink; 1: neither (an edge); 0: clear. */
                s_ink[y][x] = c >= 0.5f ? 2 : c >= 0.02f ? 1 : 0;
            }
        memset(s_seen, 0, sizeof s_seen);
        for (y = 0; y < h; y++)
            for (x = 0; x < w; x++)
                if (!s_seen[y][x] && s_ink[y][x] == 2) {
                    flood(w, h, x, y, 2, 1, &bw, &bh, &touch);
                    pieces++;
                }
        memset(s_seen, 0, sizeof s_seen);
        for (y = 0; y < h; y++)
            for (x = 0; x < w; x++)
                if (!s_seen[y][x] && s_ink[y][x] == 0) {
                    int n = flood(w, h, x, y, 0, 0, &bw, &bh, &touch);
                    if (touch)
                        continue;
                    holes++;
                    if (n < (int)(4 * scale * scale) || bw < (int)(2 * scale)
                        || bh < (int)(2 * scale))
                        small++;
                }
        if (pieces != 15 || holes != 4 || small)
            fprintf(stderr, "scale %u: %d pieces, %d holes, %d too small\n", scale, pieces,
                    holes, small);
        CHECK(pieces == 15);
        CHECK(holes == 4);
        CHECK(small == 0);
    }
}

/* ---- the title call ---- */

#define AT JP_BRAND_ADX_AT
#define FRAMES ((JP_BRAND_ADX_SAMPLES + 31u) / 32u)
#define ENTRY (JP_BRAND_ADX_DATA + FRAMES * JP_BRAND_ADX_FRAME + 18u)
#define CUT (JP_BRAND_ADX_DATA + JP_BRAND_ADX_CUT * JP_BRAND_ADX_FRAME)
#define END (JP_BRAND_ADX_DATA + FRAMES * JP_BRAND_ADX_FRAME)
#define BEFORE 4096u

static uint8_t s_file[BEFORE + ENTRY + 4096u];

static void make_adx(int bad)
{
    static const uint8_t hdr[16] = { 0x80, 0x00, 0x00, 0x20, 0x03, 0x12, 0x04, 0x01,
                                     0x00, 0x00, 0xBB, 0x80, 0x00, 0x02, 0xDE, 0x28 };
    size_t i;
    for (i = 0; i < sizeof s_file; i++)
        s_file[i] = (uint8_t)(i * 7 + 1) | 1;      /* never 0 */
    memcpy(s_file + BEFORE, hdr, sizeof hdr);
    if (bad)
        s_file[BEFORE + 15] ^= 1;                   /* another clip's length */
}

/* Read the window as the game does, in pieces of `step`, the file offset
 * of s_file[0] being AT - BEFORE, and count what came back zero. */
static void read_all(struct jp_brand_adx *st, uint8_t *got, uint32_t step)
{
    uint32_t o;
    memcpy(got, s_file, sizeof s_file);
    for (o = 0; o < sizeof s_file; o += step) {
        uint32_t n = sizeof s_file - o < step ? (uint32_t)(sizeof s_file - o) : step;
        jp_brand_adx_read(st, (uint64_t)AT - BEFORE + o, got + o, n);
    }
}

static void test_adx(void)
{
    static uint8_t got[sizeof s_file];
    static const uint32_t steps[] = { 51200, 16384, 10240, 8192, 2048, 777, 18 };
    struct jp_brand_adx st;
    size_t i, k;

    for (k = 0; k < sizeof steps / sizeof steps[0]; k++) {
        int ok = 1;
        make_adx(0);
        memset(&st, 0, sizeof st);
        /* A piece size that splits the header (777, 18 from BEFORE) never
         * arms; the game's reads all start at a sector, the header first. */
        if (BEFORE % steps[k] && (BEFORE % steps[k]) + 16 > steps[k])
            continue;
        read_all(&st, got, steps[k]);
        for (i = 0; i < sizeof s_file; i++) {
            int zero = i >= BEFORE + CUT && i < BEFORE + END;
            if (zero ? got[i] != 0 : got[i] != s_file[i])
                ok = 0;
        }
        CHECK(st.said && st.armed && !st.mismatch);
        CHECK(ok);
    }

    /* Another clip at the place (a different build of the disc): nothing
     * is cut, and it is said. */
    make_adx(1);
    memset(&st, 0, sizeof st);
    read_all(&st, got, 16384);
    CHECK(st.said && !st.armed && st.mismatch);
    CHECK(!memcmp(got, s_file, sizeof s_file));

    /* A read past the header without one first (a seek into the clip):
     * not armed, untouched. */
    make_adx(0);
    memset(&st, 0, sizeof st);
    memcpy(got, s_file, sizeof s_file);
    CHECK(jp_brand_adx_read(&st, (uint64_t)AT + CUT, got + BEFORE + CUT, 4096) == 0);
    CHECK(!memcmp(got, s_file, sizeof s_file));

    /* Armed by a header read, then a later read of the cut's piece alone
     * zeroes exactly the piece. */
    CHECK(jp_brand_adx_read(&st, (uint64_t)AT, got + BEFORE, 16) == 0 && st.armed);
    CHECK(jp_brand_adx_read(&st, (uint64_t)AT + CUT - 10, got + BEFORE + CUT - 10, 30) == 20);
    CHECK(got[BEFORE + CUT - 1] != 0 && got[BEFORE + CUT] == 0 && got[BEFORE + CUT + 19] == 0);
    CHECK(jp_brand_adx_read(NULL, AT, got, 16) == 0);
}

int main(void)
{
    test_tile();
    test_clearance();
    test_adx();
    printf("jp_brand: %d checks, %d failed\n", s_checks, s_failed);
    return s_failed != 0;
}
