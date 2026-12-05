/*
 * jp_engine.c - R8, the JP engine (jp_dynamics.h; openspec change
 * am-jp-handling, design D3): engine_eff_control (0x2DD250), the part of
 * engine_parts_eff_func (0x2DCC90) that differs, and rpm_control_for_speed
 * (0x2DE0A0) with its rev_control (0x2E35B0), written from the JP MIPS.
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

int jp_engine_tail_runs(const uint8_t *pl)
{
    return (int8_t)pl[JPX(0x6E1)] == 0 && pl[JPX(0x70A)] == 0;
}

int jp_engine_eff(uint8_t *pl, const struct jp_tables *t, unsigned engine, unsigned cpu)
{
    float f;

    if (engine >= JP_ENGINES || cpu >= JP_CPU_SPECS)
        return 0;
    f = t->engine_spec[engine] - 1.0f;
    f = f * t->cpu_spec[cpu];
    f = 1.0f + f;
    jp_wf(pl, JPX(0x188), jp_rf(pl, JPX(0x188)) * f);
    return 1;
}

void jp_rpm_for_speed(uint8_t *pl, const struct jp_rpm_car *car)
{
    float turn, want, rpm, f;

    turn = k(0x433C7EDDu) * jp_rf(pl, JPX(0x158));    /* 60 x pi: a revolution */
    turn = jp_rf(pl, JPX(0x17C)) / turn;
    f = car->final * car->ratio;
    f = f * car->eff;
    f = 1000.0f * f;
    want = turn * f;
    want = want / k(0x3FC8F5C3u);                       /* 1.57 */
    rpm = jp_rf(pl, JPX(0x150));
    if (!(want <= rpm)) {
        f = want - rpm;
        jp_wf(pl, JPX(0x150), rpm + f);
    } else {
        f = want - rpm;
        f = k(0x3DCCCCCDu) * f;                         /* 0.1 */
        jp_wf(pl, JPX(0x150), rpm + f);
    }
    if (!(jp_rf(pl, JPX(0x150)) < jp_rf(pl, JPX(0x1E0)))) {
        jp_wf(pl, JPX(0x150), jp_rf(pl, JPX(0x1E0)));
        pl[JPX(0x122)] = 0;
    }
    if (jp_rf(pl, JPX(0x150)) <= 800.0f)
        jp_wf(pl, JPX(0x150), 800.0f);

    /* rev_control */
    if (car->limit <= jp_rf(pl, JPX(0x150)))
        pl[JPX(0x140)] = 1;
    if (pl[JPX(0x140)]) {
        if (car->release < jp_rf(pl, JPX(0x150)))
            pl[JPX(0x122)] = 0;
        else
            pl[JPX(0x140)] = 0;
    }
}
