/*
 * wheel_steer.h - the direct steering mod's maths (wheel_steer_mod.c;
 * The tracker item), pure so scripts/test_wheel_steer.py builds it with the host's
 * compiler.
 *
 * The Xbox steering_func (sub_000D0BD0) has a wheel path of its own: when
 * ps2LgCheck says the slot's pad is a wheel (pad +0x02 == 4), the front
 * wheels turn to -(pad x / 127) * lock, linearly, then the surface shake is
 * added and the angle held to the lock. A host wheel reaches the game as a
 * pad's stick instead, through the XInput layer's 24% dead zone and the
 * stick path's 32/127, so its first quarter of travel does nothing. The mod
 * puts the wheel on the game's own wheel path for the call, and these
 * functions say what to write and how to take the pad's 1/127 steps out
 * afterwards.
 *
 * Angles are the game's: degrees of the front wheels, left positive. The
 * host's steer and angle are right positive.
 */
#ifndef AM_WHEEL_STEER_H
#define AM_WHEEL_STEER_H

#include <math.h>

#define WHEEL_STEER_PAD_FULL 127    /* the pad's x at full lock (0x3007D8) */

enum { WHEEL_STEER_GAME = 0, WHEEL_STEER_FIXED = 1 };

#define WHEEL_STEER_RATIO_MIN 5.0f
#define WHEEL_STEER_RATIO_MAX 30.0f

static inline float wheel_steer_clamp(float v, float lim)
{
    if (!(lim > 0.0f))
        return 0.0f;
    return v > lim ? lim : v < -lim ? -lim : v;
}

/* The front wheels' angle the wheel asks for at this frame's lock.
 * game: the wheel's steer (its travel over half the steering lock) times
 * the game's lock for this speed, as the Xbox's own wheel; the lock
 * narrows with speed, so the rim's travel always spans it. fixed: a real
 * car's ratio, the rim's angle over ratio, held to the lock. */
static inline float wheel_steer_target(int response, float steer, float angle_deg,
                                       float ratio, float lock)
{
    if (response == WHEEL_STEER_FIXED) {
        if (!(ratio >= WHEEL_STEER_RATIO_MIN))
            ratio = WHEEL_STEER_RATIO_MIN;
        return wheel_steer_clamp(-angle_deg / ratio, lock);
    }
    if (steer > 1.0f)
        steer = 1.0f;
    if (steer < -1.0f)
        steer = -1.0f;
    return wheel_steer_clamp(-steer * lock, lock);
}

/* The pad x for the game's wheel path: target's step toward 0, so the
 * game's own angle never passes the target. Where the shake pushes that
 * angle into the lock's hold, the hold is then the right answer too, and
 * wheel_steer_refine can give it exactly. lock is the one the pre sees
 * (last frame's: the call stores this frame's first); with none (at rest
 * the lock is 0) the steer itself, so the drawn wheels at rest still follow
 * the rim on the JP path. */
static inline int wheel_steer_pad_x(int response, float steer, float angle_deg,
                                    float ratio, float lock)
{
    float f;
    int x;

    if (response == WHEEL_STEER_FIXED && lock > 0.0f)
        f = -wheel_steer_target(response, steer, angle_deg, ratio, lock) / lock;
    else
        f = steer;
    f = f * (float)WHEEL_STEER_PAD_FULL;
    if (f > (float)WHEEL_STEER_PAD_FULL)
        f = (float)WHEEL_STEER_PAD_FULL;
    if (f < -(float)WHEEL_STEER_PAD_FULL)
        f = -(float)WHEEL_STEER_PAD_FULL;
    x = (int)f;     /* toward 0 */
    return x;
}

/* After the call: v is the angle the game wrote (its wheel path from pad
 * x, the shake, the lock's hold), lock this frame's. What the game added
 * to its own -(x/127)*lock is the shake; the same shake on the exact
 * target, held to the lock, is the angle. So the pad's 1/127 steps never
 * reach the car, and the shake the course gives stays. When the hold cut
 * the shake, the target (past the pad's angle, wheel_steer_pad_x) is held
 * there too. */
static inline float wheel_steer_refine(float v, int x, float lock, float target)
{
    float base = -((float)x / (float)WHEEL_STEER_PAD_FULL) * lock;

    return wheel_steer_clamp(v - base + target, lock);
}

#endif
