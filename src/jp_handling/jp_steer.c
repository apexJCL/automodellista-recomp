/*
 * jp_steer.c - R6, the JP steering_func (0x2DAB80) with get_max_steer_deg
 * (0x2DB240), sat_control (0x2E29E0) and steering_effect_func (0x2DB0A0),
 * written from the JP MIPS (jp_dynamics.h; openspec change am-jp-handling,
 * design D3, D5, D6).
 *
 * The U.S. retune changed the steering in three ways the driver feels:
 *  - the lock: get_max_steer_deg reads a table by drive type and speed,
 *    32 rows of 10 km/h in JP (34 degrees at rest, 3 from 300 km/h), 16 in
 *    U.S. Tuned, which steers about twice JP's angle at 60-80 km/h;
 *  - the d-pad: a press turns the wheels a degree a frame where the U.S.
 *    turns them 2.29, and nothing pressed brings them back 2 a frame (U.S.
 *    2.13); the U.S. also snaps them to the centre when a press goes
 *    against the slide, which JP does not;
 *  - JP's sat_control, the self-aligning torque, which the U.S. dropped.
 *    No other JP routine reads it (gt_force_control's wheel spring follows
 *    the speed and the wheel's own position), so it changes nothing on the
 *    road; it is kept for the telemetry.
 * The drawn wheels (0x4BC): JP sets them to the last frame's angle while
 * the car moves and turns them by the stick at rest, the U.S. eases them
 * toward the angle by a fifteenth a frame; get_tire_mat draws them.
 * steering_effect_func, the surfaces' shake, is the same on both builds.
 *
 * The controller is decoded by the caller (struct jp_steer_in): the Xbox's
 * pad and wheel differ from the PS2's (the Xbox's stick is read by its
 * angle's cosine, its wheel linearly, where the PS2 code reads the stick's
 * magnitude and shapes the GT Force's travel). The mod reads the d-pad and
 * the wheel as the Xbox's steering_func does, and in JP mode reads the
 * stick as the PS2 does (jp_steer_decode, JP_STICK_PS2: its whole tilt on
 * the PS2's curve), so a part tilt steers as far as on the JP disc, or on
 * the player's own curve (JP_STICK_CUSTOM).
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
#define K_STAND     k(0x3C17B426u)   /* 1/108 m a frame: 2 km/h */
#define K_TOP       300.0f           /* km/h: the tables' last word from here */
#define K_ROW       10.0f            /* km/h a table row */
#define K_SAT_SLIP  k(0x3E567750u)   /* 0.20944 rad: 12 degrees */
#define K_SAT_DIV   k(0xBC33ABB1u)   /* -0.0109662 */
#define K_SAT_19    k(0x3E428F5Cu)   /* 0.19 */
#define K_SAT_17    17.0f
#define K_PAD_STEP  1.0f             /* degrees a frame a d-pad press turns */
#define K_CENTRE    2.0f             /* degrees a frame back to the centre */

int jp_steer_cpu(const uint8_t *pl)
{
    return (int8_t)pl[JPX(0x6E1)] != 0 || pl[JPX(0x70A)] != 0;
}

static uint32_t ru(const uint8_t *pl, uint32_t off)
{
    uint32_t v;
    memcpy(&v, pl + off, sizeof v);
    return v;
}

int jp_steer_ok(const uint8_t *pl, uint32_t n)
{
    if (pl[JPX(0x128)] > 4 || pl[JPX(0x5E1)] >= JP_GRADES || jp_rf(pl, JPX(0x17C)) < 0.0f)
        return 0;
    if (jp_rf(pl, JPX(0x270)) == 0.0f && ru(pl, JPX(0x604)) >= n)
        return 0;
    if (jp_rf(pl, JPX(0x274)) == 0.0f && ru(pl, JPX(0x61C)) >= n)
        return 0;
    return 1;
}

/* The table by drive type: 0 front drive, 2 four-wheel drive, 1, 3 and 4
 * the rest (jp_steer_ok refuses others). */
static const float *steer_table(const struct jp_tables *t, unsigned type, int wheel)
{
    int i = type == 0 ? JP_STEER_FF : type == 2 ? JP_STEER_4WD : JP_STEER_FR;

    return t->steer_max[wheel ? i + JP_STEER_GT_FF : i];
}

float jp_max_steer_deg(uint8_t *pl, const struct jp_tables *t, float vz, int wheel)
{
    const float *tb = steer_table(t, pl[JPX(0x128)], wheel);
    float speed, x;
    int32_t i;

    pl[JPX(0x4B8)] = 0;
    jp_wf(pl, JPX(0x228), 0.0f);
    if (jp_abs(vz) < K_STAND) {
        pl[JPX(0x4B8)] = 1;
        jp_wf(pl, JPX(0x228), tb[1]);
        return 0.0f;
    }
    speed = jp_rf(pl, JPX(0x17C));
    if (!(speed < K_TOP))
        return tb[2 * JP_STEER_ROWS - 1];
    x = speed / K_ROW;
    i = (int32_t)jp_floor(x);
    x = (float)i;
    x = K_ROW * x;
    x = speed - x;
    x = tb[2 * i] * x;
    return tb[2 * i + 1] + x;
}

void jp_sat_control(const uint8_t *pl, const struct jp_tables *t, float *sat)
{
    float spec = t->sat_spec[pl[JPX(0x5E1)]];
    float a = jp_abs(jp_rf(pl, JPX(0x230))), p, curve, load, s;

    if (!(a < K_SAT_SLIP)) {
        *sat = 0.0f;
        return;
    }
    /* mula.s then msub.s: the square, less the product, each rounded. */
    curve = a * a;
    p = a * K_SAT_SLIP;
    curve = curve - p;
    load = jp_rf(pl, JPX(0x16C)) / jp_rf(pl, JPX(0x164));
    load = spec * load;
    s = load / K_SAT_DIV;
    s = s * curve;
    s = s / K_SAT_17;
    s = s / K_SAT_19;
    if (jp_rf(pl, JPX(0x230)) < 0.0f)
        s = -s;
    *sat = s;
}

/* steering_effect_func: half the shake of the surfaces under the wheels
 * that touch them (0x270, 0x274 zero), times a tenth of ran_suu's last
 * digit, its sign by its low bit. */
static void shake_step(uint8_t *pl, uint16_t rnd, const float *shake)
{
    float s = 0.0f, q;

    if (jp_rf(pl, JPX(0x270)) == 0.0f)
        s = shake[ru(pl, JPX(0x604))];
    if (jp_rf(pl, JPX(0x274)) == 0.0f)
        s = s + shake[ru(pl, JPX(0x61C))];
    s = s / 2.0f;
    q = (float)(rnd % 10u);
    q = q / 10.0f;
    if (rnd & 1u)
        q = -q;
    s = s * q;
    jp_wf(pl, JPX(0x5FC), jp_rf(pl, JPX(0x5FC)) + s);
}

/* Nothing pressed: off by K_CENTRE a frame toward 0, or to 0 when closer. */
static float centre(float v)
{
    float step = v <= 0.0f ? K_CENTRE : -K_CENTRE;

    if (jp_abs(v) < jp_abs(step))
        return 0.0f;
    return v + step;
}

/* The Xbox's pad layer (sub_000F98D0): the axis over 32767.5, its first
 * 0.24 a dead zone and the rest over 0.76, each step a float; then x
 * 127.5 and _ftol's truncation (sub_00123340). */
#define XBOX_AXIS_DEAD 0.24f
#define XBOX_AXIS_SPAN 0.76f
#define XBOX_AXIS_FULL 127.5f

int jp_xbox_stick_x(int raw)
{
    float r = ((float)raw + 0.5f) / 32767.5f, a = jp_abs(r), f;

    f = (a - XBOX_AXIS_DEAD) / XBOX_AXIS_SPAN;
    if (!(f > 0.0f))
        return 0;
    if (r < 0.0f)
        f = -f;
    return (int)(f * XBOX_AXIS_FULL);
}

/* PCSX2 puts a host axis on the PS2 byte as 0x80 + axis x 127 / 32767 (a
 * half throw, 16384, is 191); JP's pad read takes the byte less 0x80,
 * held to -127. */
int jp_ps2_tilt_raw(int raw)
{
    int t = (raw < 0 ? -raw : raw) * 127 / 32767;

    return t > 127 ? 127 : t;
}

int jp_ps2_tilt_x(int x)
{
    float r;

    if (x < 0)
        x = -x;
    if (!x)
        return 0;
    r = XBOX_AXIS_DEAD + XBOX_AXIS_SPAN * (((float)x + 0.5f) / XBOX_AXIS_FULL);
    if (r > 1.0f)
        r = 1.0f;
    return (int)(r * 127.0f);
}

/* The EE's FPU rounds toward zero (and PCSX2's EE by default): a float
 * op's exact result, here in double, cut to float. The ops below are
 * exact in double but the division, whose double rounding can only
 * matter on a tie no stick input reaches. */
static float chop(double d)
{
    float f = (float)d;

    if (fabs((double)f) > fabs(d))
        f = nextafterf(f, 0.0f);
    return f;
}

#define K_2PI k(0x40C90FDBu) /* 6.2831855 */

int jp_ps2_stick_mag(int x, int up)
{
    /* The squares as doubles (the soft-float dpadd), the root truncated. */
    int m = (int)sqrt((double)(x * x) + (double)(up * up));

    return m > 127 ? 127 : m;
}

int jp_ps2_stick_right(int x, int up)
{
    /* The angle from the right, counter-clockwise: atan2 in double, to
     * float (the soft-float routines round to nearest), 2 pi added below
     * 0, then in whole degrees by the FPU (cvt.w.s truncates). Straight
     * up is 90 (right), straight down 269 (left): its 3 pi / 2 comes out
     * a step under 0.75 of the turn. */
    float r = (float)atan2((double)up, (double)x);
    int deg;

    if (r < 0.0f)
        r = chop((double)r + (double)K_2PI);
    r = chop((double)r / (double)K_2PI);
    deg = (int)chop(360.0 * (double)r);
    return deg < 91 || deg >= 270;
}

void jp_stick_set(struct jp_stick *st, int curve, double dead_pct, double expo, double lock_pct)
{
    int d, l;

    st->curve = curve;
    st->dead = JP_PS2_STICK_DEAD;
    st->lock = JP_PS2_STICK_DEAD + JP_PS2_STICK_SPAN;
    st->expo = 1.0f;
    if (curve != JP_STICK_CUSTOM)
        return;
    d = !(dead_pct > 0.0) ? 0 : dead_pct > 50.0 ? 50 : (int)(dead_pct + 0.5);
    l = !(lock_pct < 100.0) ? 100 : lock_pct < 50.0 ? 50 : (int)(lock_pct + 0.5);
    /* Up to the PS2 stick's next step: 31% is 39.37, the PS2's 40. */
    st->dead = (d * 127 + 99) / 100;
    st->lock = (l * 127 + 99) / 100;
    if (st->lock <= st->dead)
        st->lock = st->dead + 1;
    st->expo = expo >= 0.5 && expo <= 3.0 ? (float)expo : 1.0f;
}

/* Whether the raw axes are what the pad came from: the Xbox's read of
 * each within 1 of the pad's x and y (the x87 rounds its steps apart from
 * this file's floats; sub_001231D0 takes the y by -127.5, so down is
 * positive), or the pad cleared (x, y and magnitude 0) with the raw stick
 * inside the Xbox's dead zone, where sub_000ACD97 clears it below a
 * magnitude of 32. That magnitude is taken here as the reads' length
 * (the Xbox's own is not ported; on the x axis alone this is task 4.4's
 * band). A stick held past it under a pad the game zeroed or fed itself
 * is not the pad's, so up or down alone cannot steer it to full lock. */
static int raw_is_pad(const struct jp_xbox_pad *p)
{
    int gx = jp_xbox_stick_x(p->raw_x), gy = -jp_xbox_stick_x(p->raw_y);
    int dx = gx - p->wheel, dy = gy - p->y, r = (int)JP_XBOX_STICK_DEAD;

    if (!p->has_raw)
        return 0;
    if (dx >= -1 && dx <= 1 && dy >= -1 && dy <= 1)
        return 1;
    return p->wheel == 0 && p->y == 0 && p->mag == 0 && gx * gx + gy * gy < r * r;
}

/* A raw axis as the PS2 stick's signed tilt. */
static int ps2_axis(int raw)
{
    int t = jp_ps2_tilt_raw(raw);

    return raw < 0 ? -t : t;
}

void jp_steer_decode(const struct jp_xbox_pad *p, int wheel, float full,
                     const struct jp_stick *st, struct jp_steer_in *in)
{
    float dz, c, x;

    in->kind = JP_STEER_NONE;
    in->neg = 0;
    in->frac = 0.0f;
    in->tilt = -1;
    in->from_raw = 0;
    if (wheel) {
        in->kind = JP_STEER_WHEEL;
        in->frac = (float)p->wheel / full;
        return;
    }
    if (p->buttons & 0xCu) {
        in->kind = JP_STEER_DIGITAL;
        in->neg = (p->buttons & 8u) != 0;
        return;
    }
    if (st->curve != JP_STICK_XBOX && p->dev != JP_XBOX_WHEEL) {
        int t, right;

        if (raw_is_pad(p)) {
            int ax = ps2_axis(p->raw_x), up = ps2_axis(p->raw_y);
            t = jp_ps2_stick_mag(ax, up);
            right = jp_ps2_stick_right(ax, up);
            in->from_raw = 1;
        } else {
            t = jp_ps2_tilt_x(p->wheel);
            right = p->wheel > 0;
        }
        in->tilt = t;
        if (t > st->dead) {
            float f = 1.0f;
            /* The PS2's (t - 40) / 87.0f at the PS2's dead and lock. */
            if (t < st->lock)
                f = (float)(t - st->dead) / (float)(st->lock - st->dead);
            if (st->expo != 1.0f)
                f = (float)pow((double)f, (double)st->expo);
            in->kind = JP_STEER_ANALOG;
            in->frac = f;
            in->neg = right;
        }
        return;
    }
    dz = p->dev == JP_XBOX_WHEEL ? 0.0f : JP_XBOX_STICK_DEAD;
    c = jp_cos(p->angle);
    x = jp_abs(c) * (float)p->mag;
    if (x > dz) {
        float span = full - dz;
        x = x - dz;
        in->kind = JP_STEER_ANALOG;
        in->frac = x / span;
        in->neg = c > 0.0f;
    }
}

float jp_steering(uint8_t *pl, const struct jp_tables *t, float vz,
                  const struct jp_steer_in *in, int wheel, uint16_t rnd,
                  const float *shake, float *sat)
{
    float max = jp_max_steer_deg(pl, t, vz, wheel), v;
    int stand;

    stand = pl[JPX(0x4B8)] != 0;
    if (!stand)
        jp_wf(pl, JPX(0x4BC), jp_rf(pl, JPX(0x5FC)));
    jp_sat_control(pl, t, sat);
    switch (in->kind) {
    case JP_STEER_WHEEL: {
        float neg_max = -max, f = in->frac;
        if (stand) {
            v = -f;
            v = jp_rf(pl, JPX(0x228)) * v;
            jp_wf(pl, JPX(0x4BC), v);
        }
        f = f * neg_max;
        if (!(jp_abs(f) <= max))
            f = f <= 0.0f ? neg_max : max;
        jp_wf(pl, JPX(0x5FC), f);
        break;
    }
    case JP_STEER_DIGITAL:
        v = K_PAD_STEP;
        if (in->neg)
            v = v * -1.0f;
        jp_wf(pl, JPX(0x5FC), jp_rf(pl, JPX(0x5FC)) + v);
        break;
    case JP_STEER_ANALOG:
        v = in->frac * max;
        if (in->neg)
            v = v * -1.0f;
        jp_wf(pl, JPX(0x5FC), v);
        if (stand) {
            v = in->frac * jp_rf(pl, JPX(0x228));
            if (in->neg)
                v = v * -1.0f;
            jp_wf(pl, JPX(0x4BC), v);
        }
        break;
    default:
        jp_wf(pl, JPX(0x5FC), centre(jp_rf(pl, JPX(0x5FC))));
        if (stand)
            jp_wf(pl, JPX(0x4BC), centre(jp_rf(pl, JPX(0x4BC))));
        break;
    }
    shake_step(pl, rnd, shake);
    v = jp_rf(pl, JPX(0x5FC));
    if (!(jp_abs(v) <= jp_abs(max)))
        jp_wf(pl, JPX(0x5FC), v < 0.0f ? -max : max);
    jp_wf(pl, JPX(0x614), jp_rf(pl, JPX(0x5FC)));
    return max;
}
