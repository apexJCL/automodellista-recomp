/*
 * jp_steer_input.c - jp_steer_decode, the Xbox controller read for JP's
 * steering_func, for scripts/test_jp_steer_input.py (openspec change
 * am-jp-handling, design D3 "R6, the steering", task 4.2's review, tasks
 * 4.4 and 4.5). Needs no game file.
 *
 * stdin, one case a line, floats as their hex bits:
 *   wheel dev buttons wheel_pos pad_y mag angle full curve has_raw raw_x
 *   raw_y dead_pct expo lock_pct
 * (wheel: the slot's device is a wheel; dev the pad's +0x02; wheel_pos
 * the pad's +0x30, on a pad the stick's x; pad_y its +0x32; curve a JP_STICK_*, 0 the
 * Xbox's, 1 the PS2's, 2 custom, with jp_stick_set's dead_pct, expo and
 * lock_pct as decimals). Prints
 *   kind neg frac tilt from_raw dead lock
 * with frac as its hex bits, dead and lock the tilts jp_stick_set made.
 */
#include <stdio.h>
#include <string.h>

#include "jp_dynamics.h"

static float f32(unsigned v)
{
    float f;
    memcpy(&f, &v, 4);
    return f;
}

int main(void)
{
    int wheel, pos, pad_y, mag, curve, has_raw, raw, raw_y;
    unsigned dev, buttons, angle, full;
    double dead, expo, lock;

    while (scanf("%d %x %x %d %d %d %x %x %d %d %d %d %lf %lf %lf", &wheel, &dev, &buttons,
                 &pos, &pad_y, &mag, &angle, &full, &curve, &has_raw, &raw, &raw_y, &dead, &expo,
                 &lock) == 15) {
        struct jp_xbox_pad p;
        struct jp_steer_in in;
        struct jp_stick st;
        unsigned fb;

        p.dev = (uint16_t)dev;
        p.buttons = buttons;
        p.wheel = (int16_t)pos;
        p.y = (int16_t)pad_y;
        p.mag = (int16_t)mag;
        p.angle = f32(angle);
        p.raw_x = (int16_t)raw;
        p.raw_y = (int16_t)raw_y;
        p.has_raw = has_raw;
        jp_stick_set(&st, curve, dead, expo, lock);
        jp_steer_decode(&p, wheel, f32(full), &st, &in);
        memcpy(&fb, &in.frac, 4);
        printf("%d %d %08x %d %d %d %d\n", in.kind, in.neg, fb, in.tilt, in.from_raw, st.dead,
               st.lock);
    }
    return 0;
}
