/*
 * jp_moment.c - R5, the JP car_moment_func (0x2E38F0) and its subtree up
 * to set_x_alpha_to_speed_x, written from the JP MIPS (jp_dynamics.h;
 * openspec change am-jp-handling, design D3, D5, D6).
 *
 * The U.S. retune replaced the integrator: JP adds the yaw acceleration
 * (set_angle_alpha_to_angle_speed) and the body's accelerations
 * (set_x_alpha_to_speed_x) to a yaw rate and a velocity kept per frame,
 * then moves the car (set_car_matrix); the U.S. euler_method keeps them per
 * second, divides by 60, and has the forces in kgf (x 9.8). Its tyre terms
 * changed too: get_slip_deg_func, get_cornering_force_func (JP scales the
 * side force by 0.9 and fades both in below 1/12 m a frame) and
 * get_alpha_vec (JP divides by a gear's factor, 2.5 in every gear).
 *
 * Here every field is in JP's units: the caller (jp_mod.c) turns the Xbox's
 * per-second yaw rate and velocity into per-frame ones before, and back
 * after, since unported Xbox code reads them (design D6). set_car_matrix is
 * not here: the caller runs the Xbox's, which moves the car the same way
 * once the units are back (see jp_dynamics.h).
 *
 * Floats are single precision step by step, each product its own statement
 * (no fused multiply-add), the fl* calls as jp_fl.h has them.
 */
#include "jp_dynamics.h"
#include "jp_fl.h"
#include "jp_player_map.h"

/* The MIPS's constants, by their bits (lui/ori pairs). */
static float k(uint32_t bits)
{
    float v;
    memcpy(&v, &bits, sizeof v);
    return v;
}
#define K_DEG       k(0x3C8EFA35u)   /* pi / 180 */
#define K_STILL     k(0x3972B9D7u)   /* 1/4320 m a frame: 0.05 km/h */
#define K_FADE      k(0x3DAAAAABu)   /* 1/12 m a frame: 18 km/h */
#define K_SIDE      k(0x3F666666u)   /* 0.9 */
#define K_LON_DRAG  k(0x3E99999Au)   /* 0.3: the tyres' drag on z */

int jp_moment_ok(const uint8_t *pl)
{
    return pl[JPX(0x5E1)] < JP_GRADES && pl[JPX(0x120)] < JP_GEARS;
}

static int mode_slide(const uint8_t *pl)
{
    return pl[JPX(0x34)] == 3 || (int8_t)pl[JPX(0x6E1)] == 2;
}

/* get_slip_deg_func: each axle's slip angle, the body's plus the yaw's
 * sweep at the axle; the front less the wheels' steer (0x5FC, degrees). */
static void slip_deg(uint8_t *pl, int rear)
{
    float vz = jp_rf(pl, JPX(0x288)), d;

    if (vz == 0.0f) {
        jp_wf(pl, rear ? JPX(0x234) : JPX(0x230), 0.0f);
        return;
    }
    if (rear) {
        float y = jp_rf(pl, JPX(0x23C)) * jp_rf(pl, JPX(0x1D4));
        d = jp_atan2(y, jp_abs(vz));
        jp_wf(pl, JPX(0x234), jp_rf(pl, JPX(0x254)) - d);
        return;
    }
    {
        float y = jp_rf(pl, JPX(0x23C)) * jp_rf(pl, JPX(0x1D0));
        float steer, s;
        d = jp_atan2(y, jp_abs(vz));
        jp_wf(pl, JPX(0x230), jp_rf(pl, JPX(0x254)) + d);
        steer = jp_rf(pl, JPX(0x5FC));
        if (jp_rf(pl, JPX(0x288)) < 0.0f)
            steer = -steer;
        s = K_DEG * steer;
        jp_wf(pl, JPX(0x230), jp_rf(pl, JPX(0x230)) - s);
    }
}

/* get_car_slip_rad: the body's slip angle, atan2 of the velocity's x over
 * |z|. In the slide mode (byte 0x34 is 3, or 0x6E1 is 2) the yaw
 * acceleration is the slip's change instead of the axles' slip angles. */
static void car_slip_rad(uint8_t *pl)
{
    float v[3], before = 0.0f, vz;

    v[0] = jp_rf(pl, JPX(0x280));
    v[1] = jp_rf(pl, JPX(0x284));
    v[2] = jp_rf(pl, JPX(0x288));
    if (jp_vec_len(v) < K_STILL)
        jp_wf(pl, JPX(0x23C), 0.0f);
    if (mode_slide(pl))
        before = jp_rf(pl, JPX(0x254));
    vz = jp_rf(pl, JPX(0x288));
    if (vz == 0.0f)
        jp_wf(pl, JPX(0x254), 0.0f);
    else
        jp_wf(pl, JPX(0x254), jp_atan2(jp_rf(pl, JPX(0x280)), jp_abs(vz)));
    if (mode_slide(pl)) {
        jp_wf(pl, JPX(0x240), jp_rf(pl, JPX(0x254)) - before);
        return;
    }
    slip_deg(pl, 0);
    slip_deg(pl, 1);
}

/* get_side_force_func: the side force's limit (0x248 front, 0x24C rear,
 * what traction_control leaves of the grip) times 1 - e^(-k |slip|), k by
 * tyre grade (tire_side_force_param). */
static void side_force(uint8_t *pl, int rear, const struct jp_tables *t)
{
    float stiff = t->side_force[pl[JPX(0x5E1)]][rear];
    float lim = jp_rf(pl, rear ? JPX(0x24C) : JPX(0x248));
    float slip = jp_rf(pl, rear ? JPX(0x234) : JPX(0x230));
    float x = -jp_abs(slip), e, r;

    x = stiff * x;
    e = jp_exp(x);
    r = lim * e;
    r = lim - r;
    jp_wf(pl, rear ? JPX(0x1C0) : JPX(0x1BC), r);
}

/* get_cornering_force_func: the side force and the rolling resistance of
 * an axle turned through its slip angle into the body's frame: the lateral
 * part (x 0.9, signed against the slip) at 0x1A4/0x1A8 and the size of the
 * longitudinal part at 0x1C8/0x1CC, both faded in below 1/12 m a frame. */
static void cornering_force(uint8_t *pl, int rear)
{
    float side = jp_rf(pl, rear ? JPX(0x1C0) : JPX(0x1BC));
    float roll = jp_rf(pl, rear ? JPX(0x1A0) : JPX(0x19C));
    float a = jp_abs(jp_rf(pl, rear ? JPX(0x234) : JPX(0x230)));
    float c, s, lat, lon, p, vz;
    uint32_t out_lat = rear ? JPX(0x1A8) : JPX(0x1A4);
    uint32_t out_lon = rear ? JPX(0x1CC) : JPX(0x1C8);

    c = jp_cos(a);
    lat = side * c;
    s = jp_sin(a);
    p = roll * s;
    lat = lat - p;
    s = jp_sin(a);
    lon = side * s;
    c = jp_cos(a);
    p = roll * c;
    lon = lon + p;
    lat = jp_abs(lat);
    lon = jp_abs(lon);
    lat = lat * K_SIDE;
    if (!(jp_rf(pl, rear ? JPX(0x234) : JPX(0x230)) <= 0.0f))
        lat = -lat;
    jp_wf(pl, out_lat, lat);
    jp_wf(pl, out_lon, jp_abs(lon));
    vz = jp_abs(jp_rf(pl, JPX(0x288)));
    if (vz < K_FADE) {
        float f = vz / K_FADE;
        jp_wf(pl, out_lat, jp_rf(pl, out_lat) * f);
        jp_wf(pl, out_lon, jp_rf(pl, out_lon) * f);
    }
}

/* get_alpha_vec: the forward acceleration (a frame's change of the
 * velocity's z): the cornering forces through the steer and the slip, the
 * drive forces, the gradient; over the mass times the gear's factor, a
 * frame's worth, plus the yaw's turn of the sideways velocity. */
static void alpha_vec(uint8_t *pl, const struct jp_tables *t)
{
    float steer = jp_rf(pl, JPX(0x5FC)), f, p, s, g;

    p = K_DEG * steer;
    s = jp_sin(p + jp_rf(pl, JPX(0x230)));
    f = jp_rf(pl, JPX(0x1A4)) * s;
    s = jp_sin(jp_rf(pl, JPX(0x230)));
    p = jp_rf(pl, JPX(0x1A8)) * s;
    f = f + p;
    p = K_DEG * steer;
    s = jp_cos(p);
    p = jp_rf(pl, JPX(0x1B4)) * s;
    f = f + p;
    f = f + jp_rf(pl, JPX(0x1B8));
    f = f + jp_rf(pl, JPX(0x190));
    g = jp_rf(pl, JPX(0x15C)) * t->alpha_gear[pl[JPX(0x120)]];
    f = f / g;
    f = f / 60.0f;
    p = jp_rf(pl, JPX(0x23C)) * jp_rf(pl, JPX(0x280));
    f = f + p;
    jp_wf(pl, JPX(0x28C), 0.0f);
    jp_wf(pl, JPX(0x290), 0.0f);
    jp_wf(pl, JPX(0x294), f);
}

/* up_inertia_moment: the yaw inertia from the axle loads and distances. */
static void inertia(uint8_t *pl)
{
    float a = jp_rf(pl, JPX(0x1D0)), b = jp_rf(pl, JPX(0x1D4)), m, n;

    a = a * a;
    m = jp_rf(pl, JPX(0x16C)) * a;
    b = b * b;
    n = jp_rf(pl, JPX(0x170)) * b;
    m = m + n;
    m = m * 1.5f;
    jp_wf(pl, JPX(0x250), m);
}

/* motion_dynamics_func: the sideways acceleration (0x244) and the yaw
 * acceleration (0x240), a frame's worth each. */
static void motion_dynamics(uint8_t *pl)
{
    float steer = jp_rf(pl, JPX(0x5FC)), f, p, c, s;

    p = K_DEG * steer;
    c = jp_abs(jp_cos(jp_rf(pl, JPX(0x230)) + p));
    f = jp_rf(pl, JPX(0x1A4)) * c;
    c = jp_abs(jp_cos(jp_rf(pl, JPX(0x234))));
    p = jp_rf(pl, JPX(0x1A8)) * c;
    f = f + p;
    p = K_DEG * steer;
    s = jp_sin(p);
    p = jp_rf(pl, JPX(0x1B4)) * s;
    f = f + p;
    f = f / jp_rf(pl, JPX(0x15C));
    f = f / 60.0f;
    p = jp_rf(pl, JPX(0x23C)) * jp_rf(pl, JPX(0x288));
    f = f - p;
    jp_wf(pl, JPX(0x244), f);

    inertia(pl);
    if (jp_rf(pl, JPX(0x250)) == 0.0f) {
        jp_wf(pl, JPX(0x240), 0.0f);
        return;
    }
    p = K_DEG * steer;
    c = jp_abs(jp_cos(jp_rf(pl, JPX(0x230)) + p));
    p = jp_rf(pl, JPX(0x1D0)) * jp_rf(pl, JPX(0x1A4));
    f = p * c;
    c = jp_abs(jp_cos(jp_rf(pl, JPX(0x234))));
    p = jp_rf(pl, JPX(0x1D4)) * jp_rf(pl, JPX(0x1A8));
    p = p * c;
    f = f - p;
    f = f / 60.0f;
    f = f / jp_rf(pl, JPX(0x250));
    jp_wf(pl, JPX(0x240), f);
}

/* Moves v's component off toward 0 by d, or to 0 when |v| <= |d|. */
static float toward_zero(float v, float d)
{
    if (jp_abs(v) <= jp_abs(d))
        return 0.0f;
    return v <= 0.0f ? v + d : v - d;
}

/* set_x_alpha_to_speed_x: the accelerations into the velocity, then the
 * brakes off its length, the tyres' drag off its x and z, the air's and
 * the road's resistance (0x194) off its z. */
static void x_alpha_to_speed(uint8_t *pl)
{
    float v[3], n[3], len, d, drag, lat, lon, c;

    jp_wf(pl, JPX(0x280), jp_rf(pl, JPX(0x280)) + jp_rf(pl, JPX(0x244)));
    jp_wf(pl, JPX(0x280), jp_rf(pl, JPX(0x280)) + jp_rf(pl, JPX(0x28C)));
    jp_wf(pl, JPX(0x284), jp_rf(pl, JPX(0x284)) + jp_rf(pl, JPX(0x290)));
    jp_wf(pl, JPX(0x288), jp_rf(pl, JPX(0x288)) + jp_rf(pl, JPX(0x294)));
    v[0] = jp_rf(pl, JPX(0x280));
    v[1] = jp_rf(pl, JPX(0x284));
    v[2] = jp_rf(pl, JPX(0x288));
    len = jp_vec_len(v);
    if (!(len <= 0.0f)) {
        n[0] = v[0];
        n[1] = v[1];
        n[2] = v[2];
        jp_vec_normalize(n);
        d = jp_rf(pl, JPX(0x394)) + jp_rf(pl, JPX(0x398));
        d = d / jp_rf(pl, JPX(0x15C));
        d = d / 60.0f;
        if (!(jp_abs(len) <= jp_abs(d)))
            len = len - jp_abs(d);
        else
            len = 0.0f;
        jp_wf(pl, JPX(0x280), n[0] * len);
        jp_wf(pl, JPX(0x284), n[1] * len);
        jp_wf(pl, JPX(0x288), n[2] * len);
    }
    if (pl[JPX(0x138)] != 0) {
        float r = jp_rf(pl, JPX(0x1C8));
        drag = jp_abs(r + r);
    } else {
        drag = jp_abs(jp_rf(pl, JPX(0x1C8)) + jp_rf(pl, JPX(0x1CC)));
    }
    drag = drag / 60.0f;
    drag = drag / jp_rf(pl, JPX(0x15C));
    c = jp_abs(jp_cos(jp_rf(pl, JPX(0x254))));
    lat = 1.0f - c;
    lat = drag * lat;
    c = jp_abs(jp_cos(jp_rf(pl, JPX(0x254))));
    lon = drag * c;
    lon = lon * K_LON_DRAG;
    jp_wf(pl, JPX(0x288), toward_zero(jp_rf(pl, JPX(0x288)), lon));
    jp_wf(pl, JPX(0x280), toward_zero(jp_rf(pl, JPX(0x280)), lat));
    d = jp_rf(pl, JPX(0x194)) / jp_rf(pl, JPX(0x15C));
    d = d / 60.0f;
    jp_wf(pl, JPX(0x288), toward_zero(jp_rf(pl, JPX(0x288)), jp_abs(d)));
}

void jp_car_moment(uint8_t *pl, const struct jp_tables *t)
{
    car_slip_rad(pl);
    side_force(pl, 0, t);
    side_force(pl, 1, t);
    cornering_force(pl, 0);
    cornering_force(pl, 1);
    alpha_vec(pl, t);
    motion_dynamics(pl);
    jp_wf(pl, JPX(0x23C), jp_rf(pl, JPX(0x23C)) + jp_rf(pl, JPX(0x240)));
    x_alpha_to_speed(pl);
}
