/*
 * jp_brand.c - "Auto Modellista: International" (jp_brand.h; design D13).
 */
#include "jp_brand.h"

#include <math.h>
#include <string.h>

/* demo01_xu.bin pictures 3 (the logo's top left), 0 (its top right) and 1
 * (the bottom right, which holds a small copy of the logo), as the pack
 * hashes them (P8 with the title's palette). */
const uint64_t jp_brand_tile_hash[JP_BRAND_TILES] = {
    0x53177A294C58F76Eull, 0x35938B531A3FC5B3ull, 0x6A73886DACE3A384ull
};

/* Each tile's place in the title's 512 x 512 layout. */
static const float k_tile_at[JP_BRAND_TILES][2] = { { 0, 0 }, { 256, 0 }, { 256, 256 } };

#define TILE 256u

/* The arcs "U.S.-tuned" sits on, in the layout's pixels, fitted to the
 * tiles' gold (design D13): the centre, the lowercase letters' baseline
 * radius and the size (1 for the logo, 0.357 for its small copy). The
 * text spans -134.6 to -41.2 degrees (screen angles, y down, -90 up). */
struct arc {
    float cx, cy, r0, k;
};
static const struct arc k_arcs[] = {
    { 254.6f, 195.8f, 140.5f, 1.0f },
    { 447.1f, 480.5f, 50.2f, 0.357f },
};
#define ARCS (sizeof k_arcs / sizeof k_arcs[0])

#define DEG (3.14159265358979f / 180.0f)
#define TEXT_MID (-87.9f * DEG)         /* the old text's middle */
#define ERASE_A0 (-142.0f * DEG)        /* the erase's sector, with a margin */
#define ERASE_A1 (-34.0f * DEG)
#define ERASE_IN 8.0f                   /* below the baseline, layout px at k 1 */
#define ERASE_OUT 34.0f                 /* above it: "U.S.-tuned"'s caps reach 28 */
#define X_HEIGHT 21.0f                  /* the new text's, layout px at k 1 */

/* ---- the font ----
 *
 * Ours, after the logo's own lettering ("U.S.-tuned" and "auto
 * modellista"): a squared, heavy, slanted sans whose stems are heavier
 * than its bars, with rounded outer corners and flat-cut ends. Each
 * letter is strokes on a grid whose unit is the x-height, baseline at 0:
 * polylines through the strokes' centres, corners rounded (a quadratic
 * curve through the corner), drawn with a pen whose half-width is STEM
 * across a vertical stroke and BAR across a horizontal one (an elliptical
 * pen: y scaled by STEM / BAR before the distance). A stroke's free ends
 * are cut square, at the grid point given.
 *
 * Measured on the stock title (PC run m5/off1, frame 118): the old text's
 * x-height is about 18 layout px, its stems about 5.5 and its bars about
 * 4.3. "international" is 13 letters where "U.S.-tuned" is 10 glyphs, so
 * its letters are narrower; the stems and bars keep the old weight, and
 * the three bars of "a" and "e" leave counters of 0.18 x-height (3.5
 * texels at render scale 1) between them: open at 640 x 480
 * (scripts/c/jp_brand_check.c counts them). */
#define STEM 0.18f                      /* half-widths, x-heights */
#define BAR 0.11f
#define ROUND 0.25f
#define WIDE 1.0f
#define TRACK 0.12f
#define SLANT 0.20f                     /* the logo's italic, about 11 degrees */
#define ASPECT (STEM / BAR)

struct pt {
    float x, y;
};
struct stroke {
    const struct pt *p;
    int n;
    int closed;
};
struct glyph {
    char c;
    float adv;
    const struct stroke *s;
    int n;
};

#define X STEM
#define Y BAR
#define W WIDE
static const struct pt k_n[] = { { X, 0 }, { X, 1 - Y }, { W - X, 1 - Y }, { W - X, 0 } };
static const struct pt k_i[] = { { X, 0 }, { X, 1 } };
static const struct pt k_dot[] = { { X, 1.20f }, { X, 1.42f } };
static const struct pt k_l[] = { { X, 0 }, { X, 1.42f } };
static const struct pt k_t[] = { { 0.30f, 1.32f }, { 0.30f, Y }, { 0.76f, Y } };
static const struct pt k_tbar[] = { { 0, 1 - Y }, { 0.72f, 1 - Y } };
/* "e": the bar across the middle, up the right, over the top, down the
 * left and out along the bottom; the lower right stays open. The bar
 * sits a little low, so the closed counter above it is the larger. */
static const struct pt k_e[] = { { X, 0.46f }, { W - X, 0.46f }, { W - X, 1 - Y }, { X, 1 - Y },
                                 { X, Y }, { W, Y } };
static const struct pt k_r[] = { { X, 0 }, { X, 1 - Y }, { 0.80f, 1 - Y } };
/* "a": the top bar and the right stem, then the bowl below the middle. */
static const struct pt k_a[] = { { 0.12f, 1 - Y }, { W - X, 1 - Y }, { W - X, 0 } };
static const struct pt k_abowl[] = { { W - X, 0.5f }, { X, 0.5f }, { X, Y }, { W - X, Y } };
static const struct pt k_o[] = { { X, Y }, { X, 1 - Y }, { W - X, 1 - Y }, { W - X, Y } };

static const struct stroke k_sn[] = { { k_n, 4, 0 } };
static const struct stroke k_si[] = { { k_i, 2, 0 }, { k_dot, 2, 0 } };
static const struct stroke k_sl[] = { { k_l, 2, 0 } };
static const struct stroke k_st[] = { { k_t, 3, 0 }, { k_tbar, 2, 0 } };
static const struct stroke k_se[] = { { k_e, 6, 0 } };
static const struct stroke k_sr[] = { { k_r, 3, 0 } };
static const struct stroke k_sa[] = { { k_a, 3, 0 }, { k_abowl, 4, 0 } };
static const struct stroke k_so[] = { { k_o, 4, 1 } };

static const struct glyph k_font[] = {
    { 'n', W, k_sn, 1 }, { 'i', 2 * X, k_si, 2 }, { 'l', 2 * X, k_sl, 1 },
    { 't', 0.78f, k_st, 2 }, { 'e', W, k_se, 1 }, { 'r', 0.82f, k_sr, 1 },
    { 'a', W, k_sa, 2 }, { 'o', W, k_so, 1 },
};
#undef X
#undef Y
#undef W

static const char k_text[] = "international";
#define TEXT_N (sizeof k_text - 1)

/* The text as segments, each glyph's own run, placed along x; y is
 * scaled by ASPECT, so the pen is round in that space. cap: 1 when a is
 * a free end (cut square), 2 when b is. */
#define SEG_MAX 512
struct seg {
    float ax, ay, bx, by;
    int cap;
};
static struct seg s_seg[SEG_MAX];
static int s_nseg;
static int s_gseg[TEXT_N + 1];          /* glyph g's segments: s_gseg[g] .. [g + 1] */
static float s_gx[TEXT_N + 1];          /* glyph g's left edge; [TEXT_N]: the width */
static int s_built;

static void add_seg(float ax, float ay, float bx, float by, int cap)
{
    if (s_nseg < SEG_MAX) {
        s_seg[s_nseg].ax = ax;
        s_seg[s_nseg].ay = ay * ASPECT;
        s_seg[s_nseg].bx = bx;
        s_seg[s_nseg].by = by * ASPECT;
        s_seg[s_nseg].cap = cap;
        s_nseg++;
    }
}

/* A polyline's corners rounded: each corner's two sides are cut back by
 * up to ROUND and joined by a quadratic curve through the corner, four
 * segments. An open polyline's first and last points are its free ends. */
static void add_stroke(const struct stroke *s, float x0)
{
    struct pt q[16];
    int n = s->n, i, k, m = 0, first = 1;
    float lx, ly;

    for (i = 0; i < n && m < 12; i++)
        q[m++] = s->p[i];
    if (s->closed)
        q[m++] = s->p[0];
    lx = x0 + q[0].x;
    ly = q[0].y;
    for (i = 1; i < m; i++) {
        int corner = i < m - 1 || s->closed;
        int cap = first && !s->closed ? 1 : 0;
        struct pt a = q[i - 1], c = q[i], b = q[i < m - 1 ? i + 1 : 1];
        float ia = hypotf(c.x - a.x, c.y - a.y), ib = hypotf(b.x - c.x, b.y - c.y), t;
        first = 0;
        if (!corner || ia <= 0 || ib <= 0) {
            add_seg(lx, ly, x0 + c.x, c.y, cap | (!s->closed && i == m - 1 ? 2 : 0));
            lx = x0 + c.x;
            ly = c.y;
            continue;
        }
        t = ROUND;
        if (t > 0.5f * ia)
            t = 0.5f * ia;
        if (t > 0.5f * ib)
            t = 0.5f * ib;
        {
            float sx = c.x - (c.x - a.x) / ia * t, sy = c.y - (c.y - a.y) / ia * t;
            float ex = c.x + (b.x - c.x) / ib * t, ey = c.y + (b.y - c.y) / ib * t;
            add_seg(lx, ly, x0 + sx, sy, cap);
            lx = x0 + sx;
            ly = sy;
            for (k = 1; k <= 4; k++) {
                float u = k / 4.0f, v = 1 - u;
                float px = v * v * sx + 2 * u * v * c.x + u * u * ex;
                float py = v * v * sy + 2 * u * v * c.y + u * u * ey;
                add_seg(lx, ly, x0 + px, py, 0);
                lx = x0 + px;
                ly = py;
            }
        }
    }
}

static void build(void)
{
    size_t g;
    float x = 0;
    if (s_built)
        return;
    s_nseg = 0;
    for (g = 0; g < TEXT_N; g++) {
        const struct glyph *f = NULL;
        size_t k;
        int j;
        for (k = 0; k < sizeof k_font / sizeof k_font[0]; k++)
            if (k_font[k].c == k_text[g])
                f = &k_font[k];
        s_gx[g] = x;
        s_gseg[g] = s_nseg;
        if (!f)
            continue;
        for (j = 0; j < f->n; j++)
            add_stroke(&f->s[j], x);
        x += f->adv + TRACK;
    }
    s_gx[TEXT_N] = x - TRACK;
    s_gseg[TEXT_N] = s_nseg;
    s_built = 1;
}

/* The distance from (x, y) to segment s, with the vector from its nearest
 * point; a square-cut end has nothing beyond it. */
static float seg_dist(const struct seg *s, float x, float y, float *ex, float *ey)
{
    float dx = s->bx - s->ax, dy = s->by - s->ay, l = dx * dx + dy * dy, t = 0;
    if (l > 0) {
        t = ((x - s->ax) * dx + (y - s->ay) * dy) / l;
        if ((t < 0 && (s->cap & 1)) || (t > 1 && (s->cap & 2)))
            return 1e9f;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
    }
    *ex = x - (s->ax + t * dx);
    *ey = y - (s->ay + t * dy);
    return hypotf(*ex, *ey);
}

/* The signed distance from (u, v), in x-heights along the text (baseline
 * at v 0, the first letter's left at u 0), to the edge of the letters'
 * ink: negative inside. The glyph under u and its neighbours count. The
 * pen's distance is in the scaled space; divided by its gradient it is
 * a distance in (u, v), so the edge is anti-aliased evenly whichever way
 * it runs. */
static float text_edge(float u, float v)
{
    int g = 0, a, b, i;
    float x = u - v * SLANT, y = v * ASPECT, d = 1e9f, ex = 0, ey = 0, gu, gv;
    while (g < (int)TEXT_N - 1 && x >= s_gx[g + 1])
        g++;
    a = g > 0 ? g - 1 : 0;
    b = g < (int)TEXT_N - 1 ? g + 2 : (int)TEXT_N;
    for (i = s_gseg[a]; i < s_gseg[b]; i++) {
        /* Set before the call: gcc cannot see that a cut end's 1e9 never
         * wins, and warns under gcc -O2 -Werror. */
        float qx = 0, qy = 0, e = seg_dist(&s_seg[i], x, y, &qx, &qy);
        if (e < d) {
            d = e;
            ex = qx;
            ey = qy;
        }
    }
    if (d >= 1e8f)
        return 1e9f;
    if (d <= 1e-6f)
        return -STEM;
    /* d(u, v) = |(u - v SLANT, v ASPECT) - q|: its gradient. */
    gu = ex / d;
    gv = (ey * ASPECT - ex * SLANT) / d;
    return (d - STEM) / sqrtf(gu * gu + gv * gv);
}

float jp_brand_text_width(void)
{
    build();
    return s_gx[TEXT_N] + SLANT * 1.42f;
}

float jp_brand_text_ink(float u, float v, float px)
{
    float c;
    build();
    if (u < -1 || u > s_gx[TEXT_N] + 1 || px <= 0)
        return 0;
    c = 0.5f - text_edge(u, v) / px;
    return c < 0 ? 0 : c > 1 ? 1 : c;
}

/* ---- the tile ---- */

static int ch(uint32_t c, int s)
{
    return (int)((c >> s) & 0xFFu);
}

/* "U.S.-tuned" and its edges against the box's blue bg: the gold raises
 * green and lowers blue; the red disc and the white "a" never pass. */
static int is_text(uint32_t c, uint32_t bg)
{
    int r = ch(c, 16), g = ch(c, 8), b = ch(c, 0);
    return g >= ch(bg, 8) + 12 && b <= ch(bg, 0) + 10 && r - g < 60;
}

/* The most common colour among those keep() accepts (a palettised tile has
 * few), or 0 when fewer than min pixels do. */
struct tally {
    uint32_t c[64];
    int n[64];
    int used, total;
};
static void tally_add(struct tally *t, uint32_t c)
{
    int i;
    t->total++;
    for (i = 0; i < t->used; i++)
        if (t->c[i] == c) {
            t->n[i]++;
            return;
        }
    if (t->used < 64) {
        t->c[t->used] = c;
        t->n[t->used++] = 1;
    }
}
static uint32_t tally_mode(const struct tally *t, int min)
{
    int i, best = -1;
    if (t->total < min)
        return 0;
    for (i = 0; i < t->used; i++)
        if (best < 0 || t->n[i] > t->n[best])
            best = i;
    return best < 0 ? 0 : t->c[best];
}

static int in_sector(const struct arc *a, float x, float y, float in, float out)
{
    float dx = x - a->cx, dy = y - a->cy, r = hypotf(dx, dy), th;
    if (r < a->r0 - in * a->k || r > a->r0 + out * a->k)
        return 0;
    th = atan2f(dy, dx);
    return th >= ERASE_A0 && th <= ERASE_A1;
}

static uint32_t mix(uint32_t a, uint32_t b, float t)
{
    uint32_t o = 0;
    int s;
    for (s = 0; s < 32; s += 8) {
        float v = ch(a, s) + (ch(b, s) - ch(a, s)) * t;
        o |= (uint32_t)(int)(v + 0.5f) << s;
    }
    return o;
}

/* Bilinear, on premultiplied alpha so a transparent texel's colour never
 * bleeds into the logo's edge. */
static void upscale(const uint32_t *src, uint32_t w, uint32_t h, unsigned s, uint32_t *out)
{
    uint32_t x, y;
    if (s == 1) {
        memcpy(out, src, (size_t)w * h * 4);
        return;
    }
    for (y = 0; y < h * s; y++) {
        float fy = (y + 0.5f) / s - 0.5f;
        int y0 = (int)floorf(fy), y1;
        float ty = fy - y0;
        y1 = y0 + 1;
        y0 = y0 < 0 ? 0 : y0;
        y1 = y1 > (int)h - 1 ? (int)h - 1 : y1;
        for (x = 0; x < w * s; x++) {
            float fx = (x + 0.5f) / s - 0.5f, acc[4] = { 0, 0, 0, 0 }, a;
            int x0 = (int)floorf(fx), x1, k;
            float tx = fx - x0;
            const uint32_t *c[4];
            float wt[4];
            x1 = x0 + 1;
            x0 = x0 < 0 ? 0 : x0;
            x1 = x1 > (int)w - 1 ? (int)w - 1 : x1;
            c[0] = &src[(size_t)y0 * w + x0];
            c[1] = &src[(size_t)y0 * w + x1];
            c[2] = &src[(size_t)y1 * w + x0];
            c[3] = &src[(size_t)y1 * w + x1];
            wt[0] = (1 - tx) * (1 - ty);
            wt[1] = tx * (1 - ty);
            wt[2] = (1 - tx) * ty;
            wt[3] = tx * ty;
            for (k = 0; k < 4; k++) {
                float al = ch(*c[k], 24) / 255.0f * wt[k];
                acc[0] += al * ch(*c[k], 16);
                acc[1] += al * ch(*c[k], 8);
                acc[2] += al * ch(*c[k], 0);
                acc[3] += al;
            }
            a = acc[3];
            if (a <= 0) {
                out[(size_t)y * w * s + x] = 0;
                continue;
            }
            out[(size_t)y * w * s + x] = (uint32_t)(int)(a * 255 + 0.5f) << 24
                | (uint32_t)(int)(acc[0] / a + 0.5f) << 16
                | (uint32_t)(int)(acc[1] / a + 0.5f) << 8 | (uint32_t)(int)(acc[2] / a + 0.5f);
        }
    }
}

int jp_brand_tile_of(uint64_t hash)
{
    unsigned i;
    for (i = 0; i < JP_BRAND_TILES; i++)
        if (jp_brand_tile_hash[i] == hash)
            return (int)i;
    return -1;
}

int jp_brand_tile(int tile, const uint32_t *src, uint32_t w, uint32_t h, unsigned scale,
                  uint32_t *out)
{
    static uint32_t work[TILE * TILE];
    uint32_t bg[ARCS], gold[ARCS];
    float ox, oy;
    unsigned a, x, y, done = 0, ow;

    if (tile < 0 || tile >= (int)JP_BRAND_TILES || !src || !out || w != TILE || h != TILE)
        return 0;
    if (scale < 1)
        scale = 1;
    if (scale > JP_BRAND_MAX_SCALE)
        scale = JP_BRAND_MAX_SCALE;
    build();
    ox = k_tile_at[tile][0];
    oy = k_tile_at[tile][1];
    memcpy(work, src, sizeof work);

    /* Erase: each arc's sector on this tile, its text pixels to its bg. */
    for (a = 0; a < ARCS; a++) {
        const struct arc *r = &k_arcs[a];
        struct tally tb, tg;
        memset(&tb, 0, sizeof tb);
        memset(&tg, 0, sizeof tg);
        for (y = 0; y < TILE; y++)
            for (x = 0; x < TILE; x++) {
                uint32_t c = work[y * TILE + x];
                int R = ch(c, 16), G = ch(c, 8), B = ch(c, 0);
                if (ch(c, 24) < 255 || !in_sector(r, ox + x + 0.5f, oy + y + 0.5f, ERASE_IN,
                                                  ERASE_OUT))
                    continue;
                if (B > R + 40 && B > G + 20)
                    tally_add(&tb, c);
            }
        bg[a] = tally_mode(&tb, (int)(60 * r->k * r->k));
        gold[a] = 0;
        if (!bg[a])
            continue;
        for (y = 0; y < TILE; y++)
            for (x = 0; x < TILE; x++) {
                uint32_t *c = &work[y * TILE + x];
                if (!in_sector(r, ox + x + 0.5f, oy + y + 0.5f, ERASE_IN, ERASE_OUT)
                        || !is_text(*c, bg[a]))
                    continue;
                if (ch(*c, 8) >= ch(bg[a], 8) + 70)
                    tally_add(&tg, *c);
                *c = bg[a];
                done = 1;
            }
        gold[a] = tally_mode(&tg, 4);
    }
    if (!done)
        return 0;
    upscale(work, TILE, TILE, scale, out);

    /* Draw: "international" on each arc whose gold this tile gave. */
    ow = TILE * scale;
    for (a = 0; a < ARCS; a++) {
        const struct arc *r = &k_arcs[a];
        float xh = X_HEIGHT * r->k, len = jp_brand_text_width() * xh;
        float th0 = TEXT_MID - len / (2 * r->r0), px = 1.0f / scale;
        if (!gold[a])
            continue;
        for (y = 0; y < ow; y++)
            for (x = 0; x < ow; x++) {
                float lx = ox + (x + 0.5f) * px, ly = oy + (y + 0.5f) * px;
                float dx = lx - r->cx, dy = ly - r->cy, rr, u, v, cov;
                uint32_t *c;
                if (!in_sector(r, lx, ly, ERASE_IN, ERASE_OUT))
                    continue;
                rr = hypotf(dx, dy);
                u = (atan2f(dy, dx) - th0) * r->r0 / xh;
                v = (rr - r->r0) / xh;
                /* A texel is px layout px, px / xh x-heights. */
                cov = jp_brand_text_ink(u, v, px / xh);
                if (cov <= 0)
                    continue;
                c = &out[(size_t)y * ow + x];
                *c = mix(*c, gold[a], cov);
            }
    }
    return 1;
}

/* ---- the title call ---- */

static uint32_t be32(const uint8_t *p)
{
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

uint32_t jp_brand_adx_read(struct jp_brand_adx *st, uint64_t off, uint8_t *buf, uint32_t len)
{
    const uint64_t at = JP_BRAND_ADX_AT;
    const uint64_t frames = (JP_BRAND_ADX_SAMPLES + 31u) / 32u;
    const uint64_t cut = at + JP_BRAND_ADX_DATA + JP_BRAND_ADX_CUT * (uint64_t)JP_BRAND_ADX_FRAME;
    const uint64_t end = at + JP_BRAND_ADX_DATA + frames * JP_BRAND_ADX_FRAME;
    uint64_t lo, hi;

    if (!st || !buf || !len)
        return 0;
    /* A read over the header: the clip the cut was measured on? A
     * CRI ADX: 0x80 0x00, the data offset (0x20 + 4), type 3, 18-byte
     * frames of 4 bits, one channel, 48000 Hz, 187944 samples. */
    if (off <= at && off + len >= at + 16) {
        const uint8_t *p = buf + (at - off);
        st->armed = p[0] == 0x80 && p[1] == 0x00 && (uint32_t)(p[2] << 8 | p[3]) + 4u
                    == JP_BRAND_ADX_DATA && p[4] == 3 && p[5] == JP_BRAND_ADX_FRAME
                    && p[6] == 4 && p[7] == 1 && be32(p + 8) == 48000u
                    && be32(p + 12) == JP_BRAND_ADX_SAMPLES;
        st->mismatch = !st->armed;
        /* Last, so a reader on another thread that sees it sees the rest. */
        __atomic_store_n(&st->said, 1, __ATOMIC_RELEASE);
    }
    if (!st->armed)
        return 0;
    lo = off > cut ? off : cut;
    hi = off + len < end ? off + len : end;
    if (lo >= hi)
        return 0;
    memset(buf + (lo - off), 0, (size_t)(hi - lo));
    return (uint32_t)(hi - lo);
}
