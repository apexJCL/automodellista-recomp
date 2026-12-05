/*
 * jp_brake.c - R2, the JP add_brake_friction (0x2DE7A0), and R7, what JP's
 * brake_func (0x2DE260) changes from the Xbox's (jp_dynamics.h; openspec
 * change am-jp-handling, design D3).
 *
 * brake_func reads the pad (and on the PS2 the wheel) and turns the brake
 * level into a force, 0x1C4. The Xbox's reads the Xbox pad's analog
 * trigger, which the JP mode keeps; the U.S. build then doubles the force
 * on every path, and on the computer's path doubles it again in brake mode
 * 3 and zeroes it in mode 4 (U.S. only). jp_brake_after puts JP's force
 * back after it. The 0x146 counter of the U.S. mode 4 is left as it is.
 */
#include "jp_dynamics.h"
#include "jp_fl.h"
#include "jp_player_map.h"

static float k(uint32_t bits)
{
    float v;
    memcpy(&v, &bits, sizeof v);
    return v;
}

int jp_brake_pads(uint8_t *pl, const struct jp_tables *t, unsigned grade_f, unsigned grade_r)
{
    if (grade_f >= JP_PADS || grade_r >= JP_PADS)
        return 0;
    jp_wf(pl, JPX(0x160), t->brake_pad[grade_f]);
    jp_wf(pl, JPX(0x4A4), t->brake_pad[grade_r]);
    return 1;
}

void jp_add_brake_friction(uint8_t *pl)
{
    float half;
    unsigned hold = pl[JPX(0x138)];

    half = jp_rf(pl, JPX(0x1C4)) / 2.0f;
    jp_wf(pl, JPX(0x394), half * jp_rf(pl, JPX(0x160)));
    half = jp_rf(pl, JPX(0x1C4)) / 2.0f;
    jp_wf(pl, JPX(0x398), half * jp_rf(pl, JPX(0x4A4)));
    if (hold) {
        float h = jp_rf(pl, JPX(0x170)) / 4.0f;
        h = h * (float)(int)(hold / 60u);
        h = h / 2.0f;
        jp_wf(pl, JPX(0x394), jp_rf(pl, JPX(0x394)) + h);
        jp_wf(pl, JPX(0x398), jp_rf(pl, JPX(0x398)) + h);
    }
}

void jp_brake_after(uint8_t *pl)
{
    float f, x, m;

    if ((int8_t)pl[JPX(0x6E1)] == 0 && pl[JPX(0x70A)] == 0) {
        jp_wf(pl, JPX(0x1C4), jp_rf(pl, JPX(0x1C4)) / 2.0f);
        return;
    }
    /* 6480 / (64 r) x level / 127 x mass / 1250, the constants' bits as the
     * MIPS loads them. */
    f = k(0x42800000u) * jp_rf(pl, JPX(0x158));
    f = k(0x45CA8001u) / f;
    x = (float)(int8_t)pl[JPX(0x12B)];
    x = x / k(0x42FE0000u);
    f = f * x;
    m = jp_rf(pl, JPX(0x15C)) / k(0x449C4000u);
    f = f * m;
    if (pl[JPX(0x145)] == 3)
        f = f * 2.0f;
    jp_wf(pl, JPX(0x1C4), f);
}
