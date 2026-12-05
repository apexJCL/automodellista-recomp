/*
 * jp_weight.c - R10, the JP get_weight_move (0x2DB6E0) with its callees
 * get_koubai_weight (0x2DBCC0), suspension_control (0x2DEFF0) and
 * get_suspension_friction (0x2DF0C0) (jp_dynamics.h; openspec change
 * am-jp-handling, design D3).
 *
 * The weight transfer: the longitudinal load moved between the axles from
 * the car's acceleration (+0x80), clamped to a share of the car's weight,
 * plus the slope's share, through the suspension's travel, into the axle
 * loads 0x16C and 0x170 that the tyres read. The U.S. routine clamps the
 * move at 0.2 of the weight where JP clamps at 0.1, and skips the move for
 * the computer's cars (bytes 0x6E1, 0x70A); its three callees here are
 * the same code on both discs (similarity 1.00). They return floats, which
 * a guest call does not give back, so they are ported with it.
 * get_car_pitch and get_car_roll, which follow, are left to the Xbox's
 * (jp_mod.c): the pitch is the same code, the roll writes only the body
 * roll the drawing reads.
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

/* get_suspension_friction: an axle's travel (0x1E4 front, 0x1E8 rear)
 * moved by the force, held to +-20, and the spring's force at it. */
static float suspension_friction(uint8_t *pl, float x, int rear)
{
    uint32_t pos = rear ? JPX(0x1E8) : JPX(0x1E4);
    uint32_t spring = rear ? JPX(0x1F8) : JPX(0x180);
    uint32_t damp = rear ? JPX(0x1FC) : JPX(0x184);
    float p = jp_rf(pl, pos), s, q;

    s = p * jp_rf(pl, spring);
    s = x + s;
    q = s / jp_rf(pl, damp);
    q = -q;
    q = p + q;
    jp_wf(pl, pos, q);
    if (jp_abs(q) <= 20.0f)
        return s;
    if (jp_rf(pl, pos) <= 0.0f) {
        jp_wf(pl, pos, -20.0f);
        return -20.0f * jp_rf(pl, spring);
    }
    jp_wf(pl, pos, 20.0f);
    return 20.0f * jp_rf(pl, spring);
}

/* suspension_control: both axles' travel, and the load the pair moves at
 * the limit lim, signed by the front's travel. */
static float suspension_control(uint8_t *pl, float move, float lim)
{
    float f, r, sum;

    suspension_friction(pl, -move, 0);
    suspension_friction(pl, move, 1);
    f = jp_rf(pl, JPX(0x1E4)) / 20.0f;
    r = jp_rf(pl, JPX(0x1E8)) / 20.0f;
    f = lim * f;
    r = lim * r;
    sum = jp_abs(r) + jp_abs(f);
    sum = sum / 2.0f;
    if (jp_rf(pl, JPX(0x1E4)) < 0.0f)
        sum = sum * -1.0f;
    return sum;
}

/* get_koubai_weight: the slope's share of the load (0x200, the pitch in
 * degrees), from the front's (0x168) or the rear's (0x164) weight. */
static float koubai_weight(const uint8_t *pl)
{
    float a = jp_rf(pl, JPX(0x200)), c, w;

    if (a == 0.0f)
        return 0.0f;
    c = k(0x3C8EFA35u) * a;                             /* pi / 180 */
    c = jp_cos(c);
    if (a <= 0.0f) {
        w = jp_rf(pl, JPX(0x164));
        c = w / c;
        c = c - w;
        return c * -1.0f;
    }
    w = jp_rf(pl, JPX(0x168));
    c = w / c;
    return c - w;
}

void jp_weight_move(uint8_t *pl, const struct jp_tables *t, float acc, unsigned damper)
{
    float wf = jp_rf(pl, JPX(0x1D0)), wr = jp_rf(pl, JPX(0x1D4));
    float w = jp_rf(pl, JPX(0x15C)), base, lim, move, a, sum, moved, lf, lr;

    base = 2.0f * jp_rf(pl, JPX(0x158));
    a = 60.0f * acc;
    a = w * a;
    sum = wf + wr;
    lim = k(0x3DCCCCCDu) * w;                           /* 0.1: the U.S. 0.2 */
    base = base * t->sus_eff[damper];
    base = base / sum;
    move = a * base;
    if (!(jp_abs(move) <= lim))
        move = move <= 0.0f ? -lim : lim;
    jp_wf(pl, JPX(0x20C), -move);
    move = move + koubai_weight(pl);
    if (move < 0.0f)
        lim = lim * -1.0f;
    moved = suspension_control(pl, move, lim);
    lf = jp_rf(pl, JPX(0x15C)) * wr;
    lf = lf / sum;
    jp_wf(pl, JPX(0x16C), lf);
    lr = jp_rf(pl, JPX(0x15C)) * wf;
    lr = lr / sum;
    jp_wf(pl, JPX(0x170), lr);
    /* The U.S. routine skips these two for the computer's cars. */
    jp_wf(pl, JPX(0x16C), jp_rf(pl, JPX(0x16C)) - moved);
    jp_wf(pl, JPX(0x170), jp_rf(pl, JPX(0x170)) + moved);
    if (jp_rf(pl, JPX(0x16C)) <= 0.0f)
        jp_wf(pl, JPX(0x16C), 0.0f);
    if (jp_rf(pl, JPX(0x170)) <= 0.0f)
        jp_wf(pl, JPX(0x170), 0.0f);
    if (!(jp_rf(pl, JPX(0x16C)) < jp_rf(pl, JPX(0x15C))))
        jp_wf(pl, JPX(0x16C), jp_rf(pl, JPX(0x15C)));
    if (!(jp_rf(pl, JPX(0x170)) < jp_rf(pl, JPX(0x15C))))
        jp_wf(pl, JPX(0x170), jp_rf(pl, JPX(0x15C)));
}
