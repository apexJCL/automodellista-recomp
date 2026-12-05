/*
 * jp_dynamics_vectors.c - milestones 2 and 3's ports on the unit vectors
 * of scripts/test_jp_dynamics.py (openspec change am-jp-handling, tasks
 * 3.1-3.3 and 4.1).
 *
 * Runs on the bundled JP tables (jp_bundle.c, task 5.5), one case a line
 * on stdin:
 *   ROUTINE P0 P1 P2 P3 P4 ; SET... ; GET...
 * SET is OFF:SIZE:HEX (a field of the Xbox player struct; the test turns
 * the JP offsets into the Xbox ones with jp_player_map.h), GET is OFF:SIZE.
 * P0..P4 are the routine's other inputs, as hex words (floats as their
 * bits). Prints each GET as hex, or "notok" when the port's check refuses
 * the state. ROUTINE:
 *   moment   jp_car_moment
 *   drive    jp_driving_force
 *   abf      jp_add_brake_friction
 *   brake    jp_brake_after
 *   eff      jp_engine_eff (P0 the engine grade, P1 the cpu grade)
 *   rpm      jp_rpm_for_speed (P0..P4: ratio final eff limit release)
 *   roll     jp_rolling_friction (P0 rear, P1 the stage: JP's rows)
 *   maxdeg   jp_max_steer_deg (P0 the wheel; vz the struct's 0x288, as JP
 *            keeps it); its result goes to RESULT_OFF
 *   sat      jp_sat_control; the SAT goes to SAT_OFF
 *   steer    jp_steering on a PS2 pad (P0 its buttons, P1 the stick's
 *            magnitude, P2 its angle, as JP's steering_func reads them), P3
 *            ran_suu's value, P4 the stage (JP's rows); the SAT to SAT_OFF,
 *            the lock to RESULT_OFF
 *   steerlg  the same on a GT Force: P0 the wheel's raw position (+0x48),
 *            P1 its calibration's low and high ends (16 bits each), P2 its
 *            centre, P3 and P4 as for steer
 *   weight   jp_weight_move (P0 the acceleration, P1 the damper grade)
 * The JP struct keeps the SAT at 0x238 and the Xbox's has no such field:
 * here it goes to the buffer's 0x238, which the test reads as JP's.
 */
#include <stdio.h>
#include <string.h>

#include "jp_dynamics.h"
#include "jp_fl.h"
#include "jp_player_map.h"

#define SAT_OFF    0x238u
#define RESULT_OFF 0xFFCu

/* JP's steering_func's own reading of a PS2 pad (no GT Force): the d-pad
 * (+0x0C bits 4 and 8), else the stick past a magnitude (+0x4C) of 40, its
 * sign by the angle (+0x4E) in degrees. */
static void pad_ps2(struct jp_steer_in *in, unsigned buttons, int mag, int angle)
{
    memset(in, 0, sizeof *in);
    if (buttons & 0xCu) {
        in->kind = JP_STEER_DIGITAL;
        in->neg = (buttons & 8u) != 0;
    } else if (mag >= 41) {
        in->kind = JP_STEER_ANALOG;
        in->frac = (float)(mag - 40) / 87.0f;
        in->neg = angle < 91 || angle >= 270;
    }
}

/* JP's shaping of a GT Force's position (steering_func, ps2LgCheck true):
 * the raw position against the calibration's centre (0.6 of it) and ends,
 * to -127..127, then 127 x sin(pi/2 x that / 127), a dead band of 6, and
 * over 127. The Xbox's wheel is read linearly instead (jp_mod.c). */
static float wheel_ps2(int raw, int lo, int hi, int centre)
{
    float c = 0.6f * (float)centre, x = (float)raw - c, d, s;

    if (x < 0.0f) {
        d = (float)lo - c;
        d = x / d;
        x = -127.0f * d;
    } else {
        d = (float)hi - c;
        d = x / d;
        x = 127.0f * d;
    }
    if (x < -127.0f)
        x = -127.0f;
    if (!(x <= 127.0f))
        x = 127.0f;
    d = x / 127.0f;
    d = 3.14159274f * d;
    d = 0.5f * d;
    s = jp_sin(d);
    s = 127.0f * s;
    if (jp_abs(s) < 6.0f)
        return 0.0f;
    if (s < 0.0f)
        d = 6.0f + s;
    else
        d = s - 6.0f;
    return d / 127.0f;
}

static float f_of(unsigned u)
{
    float f;
    memcpy(&f, &u, sizeof f);
    return f;
}

int main(void)
{
    static struct jp_tables t;
    static uint8_t pl[0x1000];
    static char line[8192];

    t = jp_bundled;
    while (fgets(line, sizeof line, stdin)) {
        char name[16], *sets, *gets, *tok;
        unsigned p[5], off, size, v;
        int ok = 1, first = 1;

        sets = strchr(line, ';');
        gets = sets ? strchr(sets + 1, ';') : NULL;
        if (!gets || sscanf(line, "%15s %x %x %x %x %x", name, &p[0], &p[1], &p[2], &p[3],
                            &p[4]) != 6)
            return 2;
        *sets++ = 0;
        *gets++ = 0;
        memset(pl, 0, sizeof pl);
        for (tok = strtok(sets, " \n"); tok; tok = strtok(NULL, " \n")) {
            if (sscanf(tok, "%x:%u:%x", &off, &size, &v) != 3 || off + size > sizeof pl)
                return 3;
            memcpy(pl + off, &v, size);
        }
        if (!strcmp(name, "moment")) {
            if ((ok = jp_moment_ok(pl)))
                jp_car_moment(pl, &t);
        } else if (!strcmp(name, "drive")) {
            if ((ok = jp_traction_ok(pl)))
                jp_driving_force(pl, &t);
        } else if (!strcmp(name, "abf")) {
            jp_add_brake_friction(pl);
        } else if (!strcmp(name, "brake")) {
            jp_brake_after(pl);
        } else if (!strcmp(name, "eff")) {
            ok = jp_engine_eff(pl, &t, p[0], p[1]);
        } else if (!strcmp(name, "rpm")) {
            struct jp_rpm_car car = { f_of(p[0]), f_of(p[1]), f_of(p[2]), f_of(p[3]),
                                      f_of(p[4]) };
            jp_rpm_for_speed(pl, &car);
        } else if (!strcmp(name, "roll")) {
            if (p[1] >= JP_STAGES)
                return 4;
            ok = jp_rolling_friction(pl, (int)p[0], t.stage[p[1]].roll, t.stage[p[1]].n);
        } else if (!strcmp(name, "maxdeg")) {
            if ((ok = jp_steer_ok(pl, JP_MAT_MAX))) {
                float r = jp_max_steer_deg(pl, &t, jp_rf(pl, JPX(0x288)), (int)p[0]);
                memcpy(pl + RESULT_OFF, &r, 4);
            }
        } else if (!strcmp(name, "sat")) {
            float sat;
            if ((ok = jp_steer_ok(pl, JP_MAT_MAX))) {
                jp_sat_control(pl, &t, &sat);
                memcpy(pl + SAT_OFF, &sat, 4);
            }
        } else if (!strcmp(name, "steer") || !strcmp(name, "steerlg")) {
            struct jp_steer_in in;
            int lg = name[5] == 'l';
            float sat, r;
            if (p[4] >= JP_STAGES)
                return 4;
            if (lg) {
                memset(&in, 0, sizeof in);
                in.kind = JP_STEER_WHEEL;
                in.frac = wheel_ps2((int16_t)p[0], (int16_t)(p[1] & 0xFFFFu),
                                    (int16_t)(p[1] >> 16), (int16_t)p[2]);
            } else {
                pad_ps2(&in, p[0], (int16_t)p[1], (int16_t)p[2]);
            }
            if ((ok = !jp_steer_cpu(pl) && jp_steer_ok(pl, t.stage[p[4]].rows))) {
                r = jp_steering(pl, &t, jp_rf(pl, JPX(0x288)), &in, lg, (uint16_t)p[3],
                                t.stage[p[4]].shake, &sat);
                memcpy(pl + SAT_OFF, &sat, 4);
                memcpy(pl + RESULT_OFF, &r, 4);
            }
        } else if (!strcmp(name, "weight")) {
            if ((ok = p[1] < JP_DAMPERS))
                jp_weight_move(pl, &t, f_of(p[0]), p[1]);
        } else {
            return 5;
        }
        if (!ok) {
            printf("notok\n");
            continue;
        }
        for (tok = strtok(gets, " \n"); tok; tok = strtok(NULL, " \n")) {
            if (sscanf(tok, "%x:%u", &off, &size) != 2 || off + size > sizeof pl)
                return 6;
            v = 0;
            memcpy(&v, pl + off, size);
            printf(first ? "%x" : " %x", v);
            first = 0;
        }
        printf("\n");
    }
    return 0;
}
