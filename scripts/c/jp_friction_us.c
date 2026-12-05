/*
 * jp_friction_us.c - the R3 port on synthetic tables, for
 * scripts/test_jp_friction_us.py (openspec change am-jp-handling, design
 * D7, task 2.4): the courses JP never raced take the Xbox's rows and U.S.
 * stage adjust under JP's grip spec. Needs no game file.
 *
 * stdin, floats as their hex bits. The first line, the JP tables:
 *   spec0..spec3 axle00 axle01 .. axle40 axle41 jp_adjust jp_row
 * (tire_grip_spec by grade, the five scale pairs, one value for every
 * entry of JP's tire_stage_adjust_tbl and one for every row of every
 * stage, JP_MAT_MAX rows of which n = 4). Then one case a line:
 *   grade row f16c f170 m604 m61c m634 m64c b6e1 b70a f7ec b144 f17c b138
 *   f1ac f1b0 stage n g18[n] g20[n] adj0..adj3
 * with n the Xbox stage's rows, g18 and g20 their two grip columns and adj
 * the U.S. stage adjust by grade. Prints "us" or "jp" (jp_stage_us_only),
 * then the grips left at 0x1AC and 0x1B0, or "notok".
 */
#include <stdio.h>
#include <string.h>

#include "jp_friction.h"
#include "jp_player_map.h"

static void put32(uint8_t *p, unsigned off, unsigned v)
{
    memcpy(p + off, &v, 4);
}

static float f32(unsigned v)
{
    float f;
    memcpy(&f, &v, 4);
    return f;
}

int main(void)
{
    static struct jp_tables t;
    static uint8_t pl[0x1000];
    unsigned spec[JP_GRADES], axle[JP_AXLE_ROWS][2], jadj, jrow;
    unsigned g, row, lf, lr, m[4], a, b, f7ec, c144, f17c, b138, i1ac, i1b0, n, i, j;
    int stage;

    for (i = 0; i < JP_GRADES; i++)
        if (scanf("%x", &spec[i]) != 1)
            return 1;
    for (i = 0; i < JP_AXLE_ROWS; i++)
        if (scanf("%x %x", &axle[i][0], &axle[i][1]) != 2)
            return 1;
    if (scanf("%x %x", &jadj, &jrow) != 2)
        return 1;
    for (i = 0; i < JP_GRADES; i++) {
        t.grip_spec[i] = f32(spec[i]);
        for (j = 0; j < JP_STAGES; j++)
            t.stage_adjust[i][j] = f32(jadj);
    }
    for (i = 0; i < JP_AXLE_ROWS; i++) {
        t.axle_scale[i][0] = f32(axle[i][0]);
        t.axle_scale[i][1] = f32(axle[i][1]);
    }
    for (j = 0; j < JP_STAGES; j++) {
        t.stage[j].n = 4;
        t.stage[j].rows = JP_MAT_MAX;
        for (i = 0; i < JP_MAT_MAX; i++)
            t.stage[j].grip[i] = f32(jrow);
    }

    while (scanf("%u %u %x %x %u %u %u %u %u %u %x %u %x %u %x %x %d %u", &g, &row, &lf, &lr,
                 &m[0], &m[1], &m[2], &m[3], &a, &b, &f7ec, &c144, &f17c, &b138, &i1ac, &i1b0,
                 &stage, &n) == 18) {
        struct jp_surfaces sf;
        float g18[JP_MAT_MAX], g20[JP_MAT_MAX], adj[JP_GRADES];
        unsigned v, o0, o1;

        if (n > JP_MAT_MAX)
            return 1;
        for (i = 0; i < n; i++) {
            if (scanf("%x", &v) != 1)
                return 1;
            g18[i] = f32(v);
        }
        for (i = 0; i < n; i++) {
            if (scanf("%x", &v) != 1)
                return 1;
            g20[i] = f32(v);
        }
        for (i = 0; i < JP_GRADES; i++) {
            if (scanf("%x", &v) != 1)
                return 1;
            adj[i] = f32(v);
        }
        memset(&sf, 0, sizeof sf);
        if (stage >= 0 && stage < JP_STAGES) {
            if (jp_stage_us_only(stage))
                jp_stage_surfaces_us(n, g18, g20, adj, &sf);
            else
                jp_stage_surfaces(&t, stage, n, &sf);
        }
        memset(pl, 0, sizeof pl);
        pl[JPX(0x5E1)] = (uint8_t)g;
        pl[JPX(0x128)] = (uint8_t)row;
        put32(pl, JPX(0x16C), lf);
        put32(pl, JPX(0x170), lr);
        put32(pl, JPX(0x604), m[0]);
        put32(pl, JPX(0x61C), m[1]);
        put32(pl, JPX(0x634), m[2]);
        put32(pl, JPX(0x64C), m[3]);
        pl[JPX(0x6E1)] = (uint8_t)a;
        pl[JPX(0x70A)] = (uint8_t)b;
        put32(pl, JPX(0x7EC), f7ec);
        pl[JPX(0x144)] = (uint8_t)c144;
        put32(pl, JPX(0x17C), f17c);
        pl[JPX(0x138)] = (uint8_t)b138;
        put32(pl, JPX(0x1AC), i1ac);
        put32(pl, JPX(0x1B0), i1b0);
        if (!jp_friction_ok(pl, stage, &sf)) {
            printf("notok\n");
            continue;
        }
        jp_friction_circle(pl, stage, &t, &sf);
        memcpy(&o0, pl + JPX(0x1AC), 4);
        memcpy(&o1, pl + JPX(0x1B0), 4);
        printf("%s %08x %08x\n", sf.us ? "us" : "jp", o0, o1);
    }
    return 0;
}
