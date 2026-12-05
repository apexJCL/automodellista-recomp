/*
 * jp_friction_vectors.c - the R3 port on the unit vectors of
 * scripts/test_jp_friction.py (openspec change am-jp-handling, task 2.4).
 *
 * Runs on the bundled JP tables (jp_bundle.c, task 5.5), one case a line
 * on stdin, each field of the player state the routine reads, as the JP
 * offsets name them (floats as their hex bits):
 *   grade row f16c f170 m604 m61c m634 m64c b6e1 b70a f7ec b144 f17c b138 f1ac f1b0 stage xn
 * and prints the grips it leaves at 0x1AC and 0x1B0 as hex bits, or
 * "notok" when jp_friction_ok refuses the state. xn is the Xbox stage's
 * surface count (jp_stage_surfaces): past JP's, a surface reads the rows
 * after JP's, as the MIPS does.
 */
#include <stdio.h>
#include <string.h>

#include "jp_friction.h"
#include "jp_player_map.h"

static void put32(uint8_t *p, unsigned off, unsigned v)
{
    memcpy(p + off, &v, 4);
}

int main(void)
{
    static struct jp_tables t;
    static uint8_t pl[0x1000];
    unsigned g, row, lf, lr, m0, m1, m2, m3, a, b, f7ec, c144, f17c, b138, i1ac, i1b0, xn;
    int stage;

    t = jp_bundled;
    while (scanf("%u %u %x %x %u %u %u %u %u %u %x %u %x %u %x %x %d %u", &g, &row, &lf, &lr,
                 &m0, &m1, &m2, &m3, &a, &b, &f7ec, &c144, &f17c, &b138, &i1ac, &i1b0, &stage,
                 &xn) == 18) {
        struct jp_surfaces sf;
        unsigned o0, o1;

        memset(&sf, 0, sizeof sf);
        if (stage >= 0 && stage < JP_STAGES)
            jp_stage_surfaces(&t, stage, xn, &sf);
        memset(pl, 0, sizeof pl);
        pl[JPX(0x5E1)] = (uint8_t)g;
        pl[JPX(0x128)] = (uint8_t)row;
        put32(pl, JPX(0x16C), lf);
        put32(pl, JPX(0x170), lr);
        put32(pl, JPX(0x604), m0);
        put32(pl, JPX(0x61C), m1);
        put32(pl, JPX(0x634), m2);
        put32(pl, JPX(0x64C), m3);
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
        printf("%08x %08x\n", o0, o1);
    }
    return 0;
}
