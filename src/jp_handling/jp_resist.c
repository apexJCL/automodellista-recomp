/*
 * jp_resist.c - R1, what the JP resistance_control (0x2DC840) changes from
 * the Xbox's (jp_dynamics.h; openspec change am-jp-handling, design D3).
 * Its five callees are the U.S. code but for two: gradient_resistance
 * (0x2DD7D0) scales its result by 0.25 then 1.2, and get_rolling_friction
 * (0x2DD9C0) reads JP's surfaces. get_air_friction and get_acc_friction
 * are the same code on the same tables in both builds.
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

void jp_gradient_after(uint8_t *pl)
{
    float a = jp_rf(pl, JPX(0x190)), b = jp_rf(pl, JPX(0x18C));

    a = a * 0.25f;
    b = b * 0.25f;
    a = a * k(0x3F99999Au);                             /* 1.2 */
    b = b * k(0x3F99999Au);
    jp_wf(pl, JPX(0x190), a);
    jp_wf(pl, JPX(0x18C), b);
}

int jp_rolling_friction(uint8_t *pl, int rear, const float *roll, uint32_t n)
{
    uint32_t wa, wb;
    float load, r;

    if (jp_rf(pl, JPX(0x17C)) == 0.0f)
        return 1;
    if (rear ? !pl[JPX(0x126)] && !pl[JPX(0x127)] : !pl[JPX(0x124)] && !pl[JPX(0x125)])
        return 1;
    memcpy(&wa, pl + (rear ? JPX(0x634) : JPX(0x604)), 4);
    memcpy(&wb, pl + (rear ? JPX(0x64C) : JPX(0x61C)), 4);
    if (wa >= n || wb >= n)
        return 0;
    load = jp_rf(pl, rear ? JPX(0x170) : JPX(0x16C)) / 2.0f;
    r = roll[wa] + roll[wb];
    r = r / 2.0f;
    load = load * r;
    if (jp_rf(pl, JPX(0x288)) <= 0.0f)
        load = -load;
    jp_wf(pl, rear ? JPX(0x1A0) : JPX(0x19C), load);
    return 1;
}
