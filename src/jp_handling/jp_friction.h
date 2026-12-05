/*
 * jp_friction.h - R3, the JP friction_circle_control (openspec change
 * am-jp-handling, design D3 and D5): each axle's grip, the friction
 * circle's radius, from the JP tables and the player's state.
 */
#ifndef JP_FRICTION_H
#define JP_FRICTION_H

#include <stdint.h>
#include "jp_tables.h"

/* The surfaces' grip for the stage being raced. On a JP course, JP's rows,
 * n of them (jp_stage_surfaces), under JP's tire_stage_adjust_tbl. On a
 * course the JP release never raced (jp_stage_us_only), the Xbox's own
 * rows and its stage adjust (jp_stage_surfaces_us): us is set, grip is
 * unused, and the rows are copied in, the +0x18 column and the +0x20 one
 * the U.S. routine takes under the 0x7EC factor's flags. */
struct jp_surfaces {
    const float *grip;
    uint32_t n;
    int us;
    float us_grip[JP_MAT_MAX];
    float us_grip_flag[JP_MAT_MAX];
    float us_adjust[JP_GRADES];
};

/* Whether stage is one of the courses the U.S. release added (0 US Speed
 * Way, 2 US Dirt Track, 5 and 6 E.Tokyo Fine and its reverse). JP has no
 * surfaces for them: its stage_conv_tbl points them at the test course's
 * rows. There the JP mode keeps the course's U.S. character (the user,
 * 2026-12-03, design D7): the Xbox's rows and stage adjust, under JP's
 * flat tire_grip_spec, so every tyre grade grips the same there. */
int jp_stage_us_only(int stage);

/* Stage's surfaces as the JP routine reads them on the Xbox's floor types:
 * JP's rows, and where the Xbox stage has more types than JP's count (the
 * courses the U.S. release gave their own surfaces: 2, 5, 6, 11 and 12),
 * the rows past it that JP's .data holds, which the JP code reads for such
 * a type, as it has no bound (design D7). */
void jp_stage_surfaces(const struct jp_tables *t, int stage, uint32_t xbox_n,
                       struct jp_surfaces *sf);

/* A U.S.-only stage's surfaces from the Xbox's data: n rows (at most
 * JP_MAT_MAX are kept), grip18 and grip20 their +0x18 and +0x20 columns,
 * adjust the U.S. tire_stage_adjust_tbl's entry for the stage by grade. */
void jp_stage_surfaces_us(uint32_t n, const float *grip18, const float *grip20,
                          const float adjust[JP_GRADES], struct jp_surfaces *sf);

/* Whether every index the two axles read is in range: the tyre grade, the
 * stage, byte 0x128's scale row, each wheel's surface. When not, the JP
 * routine would read past a table; the caller keeps the Xbox result. */
int jp_friction_ok(const uint8_t *pl, int stage, const struct jp_surfaces *sf);

/* get_friction_circle as JP has it: friction_circle_control for the front
 * (0), then the rear (2), writing the grips at Xbox 0x1AC and 0x1B0. pl is
 * the host address of the Xbox player struct; stage is the course's
 * signed byte. Call only after jp_friction_ok. */
void jp_friction_circle(uint8_t *pl, int stage, const struct jp_tables *t,
                        const struct jp_surfaces *sf);

#endif
