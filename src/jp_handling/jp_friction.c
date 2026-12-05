/*
 * jp_friction.c - JP friction_circle_control, written from the JP MIPS at
 * 0x2DBDB0 (jp_friction.h). Every field is named by its JP offset through
 * JPX (jp_player_map.h), so a field the map lacks does not compile.
 *
 * Against the U.S. routine (the Xbox one, sub_000CB6F0), JP:
 *  - takes the tyre grade's grip from its own tire_grip_spec and the
 *    stage's surfaces at +0x18 only (U.S. takes +0x20 in the cases JP
 *    multiplies by 0x7EC), times tire_stage_adjust_tbl, which the U.S.
 *    build flattened to about 1 and moved into the surfaces. So the
 *    surfaces are JP's (jp_stage_surfaces), not the Xbox's: the Xbox's
 *    carry the U.S. stage grip, which JP's adjust would count twice. The
 *    exception is the four courses JP never raced (jp_stage_us_only),
 *    which take the Xbox's rows and the U.S. adjust together, as the U.S.
 *    routine does (its +0x20 column under the 0x7EC flags too), under
 *    JP's grip spec;
 *  - multiplies both axles by 1.3 once more, then by the constant pair of
 *    byte 0x128's row (both axles on every call, so the front takes its
 *    scale twice: kept, as JP does it);
 *  - has none of the U.S. slip-angle terms (p_scs_*, 0x254), nor the slip
 *    ratio scale from get_tire_slip, nor the 0x194 term;
 *  - fades the rear in over 60 counts of byte 0x138, not 10.
 * Floats are single precision step by step, as the EE's FPU; its
 * rounding (toward zero) is not copied (design D5). Each product is its
 * own statement, so no compiler fuses one into a multiply-add and the
 * hosts agree.
 */
#include "jp_friction.h"
#include "jp_player_map.h"

#include <string.h>

static float rf(const uint8_t *pl, uint32_t off)
{
    float v;
    memcpy(&v, pl + off, sizeof v);
    return v;
}

static void wf(uint8_t *pl, uint32_t off, float v)
{
    memcpy(pl + off, &v, sizeof v);
}

static uint32_t rw(const uint8_t *pl, uint32_t off)
{
    uint32_t v;
    memcpy(&v, pl + off, sizeof v);
    return v;
}

void jp_stage_surfaces(const struct jp_tables *t, int stage, uint32_t xbox_n,
                       struct jp_surfaces *sf)
{
    uint32_t n = t->stage[stage].n;

    if (xbox_n > n)
        n = xbox_n < t->stage[stage].rows ? xbox_n : t->stage[stage].rows;
    memset(sf, 0, sizeof *sf);
    sf->grip = t->stage[stage].grip;
    sf->n = n;
}

int jp_stage_us_only(int stage)
{
    return stage == 0 || stage == 2 || stage == 5 || stage == 6;
}

void jp_stage_surfaces_us(uint32_t n, const float *grip18, const float *grip20,
                          const float adjust[JP_GRADES], struct jp_surfaces *sf)
{
    uint32_t i;

    memset(sf, 0, sizeof *sf);
    if (n > JP_MAT_MAX)
        n = JP_MAT_MAX;
    for (i = 0; i < n; i++) {
        sf->us_grip[i] = grip18[i];
        sf->us_grip_flag[i] = grip20[i];
    }
    for (i = 0; i < JP_GRADES; i++)
        sf->us_adjust[i] = adjust[i];
    sf->n = n;
    sf->us = 1;
}

int jp_friction_ok(const uint8_t *pl, int stage, const struct jp_surfaces *sf)
{
    static const uint32_t wheels[4] = { JPX(0x604), JPX(0x61C), JPX(0x634), JPX(0x64C) };
    int i;

    if (pl[JPX(0x5E1)] >= JP_GRADES || stage < 0 || stage >= JP_STAGES)
        return 0;
    if (pl[JPX(0x128)] >= JP_AXLE_ROWS || !sf || (!sf->us && !sf->grip))
        return 0;
    for (i = 0; i < 4; i++)
        if (rw(pl, wheels[i]) >= sf->n)
            return 0;
    return 1;
}

/* friction_circle_control(player, axle): axle 0 the front, 2 the rear. */
static void fcc(uint8_t *pl, int rear, int stage, const struct jp_tables *t,
                const struct jp_surfaces *sf)
{
    unsigned grade = pl[JPX(0x5E1)], row;
    uint32_t out = rear ? JPX(0x1B0) : JPX(0x1AC);
    int flag = (int8_t)pl[JPX(0x6E1)] != 0 || pl[JPX(0x70A)] != 0;
    const float *rows = sf->grip;
    float grip, load, surf, g, adjust;

    if (sf->us) {
        rows = flag ? sf->us_grip_flag : sf->us_grip;
        adjust = sf->us_adjust[grade];
    } else {
        adjust = t->stage_adjust[grade][stage];
    }
    grip = t->grip_spec[grade];
    if (rear) {
        load = rf(pl, JPX(0x170));
        surf = (rows[rw(pl, JPX(0x634))] + rows[rw(pl, JPX(0x64C))]) / 2.0f;
    } else {
        load = rf(pl, JPX(0x16C));
        surf = (rows[rw(pl, JPX(0x604))] + rows[rw(pl, JPX(0x61C))]) / 2.0f;
    }
    g = 0.0f + load;
    g = g * grip;
    g = g * surf;
    g = g * adjust;
    if (flag)
        g = g * rf(pl, JPX(0x7EC));
    wf(pl, out, g);

    if (pl[JPX(0x144)] != 0)
        wf(pl, out, rf(pl, out) * 1.3f);
    wf(pl, out, rf(pl, out) * 1.3f);

    row = pl[JPX(0x128)];
    wf(pl, JPX(0x1AC), rf(pl, JPX(0x1AC)) * t->axle_scale[row][0]);
    wf(pl, JPX(0x1B0), rf(pl, JPX(0x1B0)) * t->axle_scale[row][1]);

    /* The rear's grip comes back over 60 counts of byte 0x138 once the car
     * moves: 0.3 of it at once, the rest in proportion (mula.s, madd.s). */
    if (rear && rf(pl, JPX(0x17C)) > 0.1f && pl[JPX(0x138)] != 0) {
        float x = rf(pl, JPX(0x1B0));
        float r = (float)(60 - (int)pl[JPX(0x138)]) / 60.0f;
        float acc = 0.3f * x;
        float k = 0.7f * r;
        float m = x * k;   /* its own statement: no fused multiply-add */
        wf(pl, JPX(0x1B0), acc + m);
    }
}

void jp_friction_circle(uint8_t *pl, int stage, const struct jp_tables *t,
                        const struct jp_surfaces *sf)
{
    fcc(pl, 0, stage, t, sf);
    fcc(pl, 1, stage, t, sf);
}
