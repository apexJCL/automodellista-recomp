/*
 * jp_drive.c - R4, the JP driving_force_control (0x2DD510): its
 * traction_control (0x2DD550) for the front, then the rear, written from
 * the JP MIPS (jp_dynamics.h; openspec change am-jp-handling, design D3).
 *
 * JP limits each axle's drive force by its grip times drive_friction_tbl
 * (by tyre grade and byte 0x128's row), keeps a tenth of what goes past,
 * and leaves the grip the drive and brake forces do not use, scaled by
 * drive_adjust_limit_param, to the side force (0x248, 0x24C), which
 * get_side_force_func reads. The U.S. routine has neither table.
 *
 * Also the engine brake of JP's get_driving_force_from_rpm (jp_engine_brake).
 */
#include "jp_dynamics.h"
#include "jp_fl.h"
#include "jp_player_map.h"

int jp_traction_ok(const uint8_t *pl)
{
    return pl[JPX(0x5E1)] < JP_GRADES && pl[JPX(0x128)] < JP_AXLE_ROWS;
}

static void traction(uint8_t *pl, int rear, const struct jp_tables *t)
{
    unsigned g = pl[JPX(0x5E1)], row = pl[JPX(0x128)];
    uint32_t o_grip = rear ? JPX(0x1B0) : JPX(0x1AC);
    uint32_t o_drive = rear ? JPX(0x1B8) : JPX(0x1B4);
    uint32_t o_brake = rear ? JPX(0x398) : JPX(0x394);
    uint32_t o_side = rear ? JPX(0x24C) : JPX(0x248);
    float grip = jp_rf(pl, o_grip), drive = jp_rf(pl, o_drive);
    float most, d2, g2, rest, used;

    most = grip * t->drive_friction[g][row][rear];
    d2 = drive * drive;
    most = most * most;
    g2 = grip * grip;
    if (most < d2) {
        rest = jp_sqrt(d2 - most);
        rest = rest / 10.0f;
        if (!(jp_rf(pl, o_drive) <= 0.0f))
            jp_wf(pl, o_drive, rest + jp_sqrt(most));
        else
            jp_wf(pl, o_drive, -(rest + jp_sqrt(most)));
    }
    drive = jp_rf(pl, o_drive);
    used = drive + jp_rf(pl, o_brake);
    used = used * used;
    used = used * t->drive_limit[g][row][rear];
    if (g2 < used) {
        jp_wf(pl, o_drive, drive <= 0.0f ? -jp_rf(pl, o_grip) : jp_rf(pl, o_grip));
        jp_wf(pl, o_side, 0.0f);
        return;
    }
    g2 = g2 - used;
    jp_wf(pl, o_side, jp_sqrt(g2));
}

void jp_driving_force(uint8_t *pl, const struct jp_tables *t)
{
    traction(pl, 0, t);
    traction(pl, 1, t);
}

void jp_engine_brake(uint8_t *pl)
{
    if (pl[JPX(0x123)] != 0)
        return;
    jp_wf(pl, JPX(0x188), jp_rf(pl, JPX(0x188)) * 2.0f);
    jp_wf(pl, JPX(0x1B4), jp_rf(pl, JPX(0x1B4)) * 2.0f);
    jp_wf(pl, JPX(0x1B8), jp_rf(pl, JPX(0x1B8)) * 2.0f);
}
