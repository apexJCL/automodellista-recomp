/*
 * jp_fl.h - the PS2 build's fl* maths library as the jp_handling ports use
 * it (openspec change am-jp-handling, design D3 and D5). The JP routines
 * call flSin, flCos, flAbs, flArcTan2, flExp, flSqrt, flFloor and the
 * vector helpers; these are pure functions, so the ports compute them in C
 * rather than calling the Xbox's copies. Each result is rounded to a
 * float once, from the double the C library gives: scripts/jp_mips.py
 * stands in for the same calls the same way, so a port and the MIPS
 * agree bit for bit on the unit vectors. The PS2 library's own
 * approximations differ from these in the last bits, which the A/B
 * tolerances absorb (design D10).
 *
 * The products and sums are separate statements and the ports build with
 * -ffp-contract=off, so no compiler fuses them and the hosts agree.
 */
#ifndef JP_FL_H
#define JP_FL_H

#include <math.h>
#include <stdint.h>
#include <string.h>

static inline float jp_abs(float x) { return fabsf(x); }
static inline float jp_sin(float x) { return (float)sin((double)x); }
static inline float jp_cos(float x) { return (float)cos((double)x); }
static inline float jp_exp(float x) { return (float)exp((double)x); }
static inline float jp_sqrt(float x) { return (float)sqrt((double)x); }
static inline float jp_floor(float x) { return floorf(x); }
/* flArcTan2(y, x): the angle of (x, y), as atan2. */
static inline float jp_atan2(float y, float x) { return (float)atan2((double)y, (double)x); }

/* flvecCalcLength: x*x + y*y + z*z, summed in that order, then the root. */
static inline float jp_vec_len(const float v[3])
{
    float s = v[0] * v[0];
    float t = v[1] * v[1];
    s = s + t;
    t = v[2] * v[2];
    s = s + t;
    return jp_sqrt(s);
}

/* flvecNormalize: each component over the length; a zero vector stays. */
static inline void jp_vec_normalize(float v[3])
{
    float l = jp_vec_len(v);
    if (l == 0.0f)
        return;
    v[0] = v[0] / l;
    v[1] = v[1] / l;
    v[2] = v[2] / l;
}

/* The player struct's fields, by Xbox offset (JPX), unaligned-safe. */
static inline float jp_rf(const uint8_t *pl, uint32_t off)
{
    float v;
    memcpy(&v, pl + off, sizeof v);
    return v;
}

static inline void jp_wf(uint8_t *pl, uint32_t off, float v)
{
    memcpy(pl + off, &v, sizeof v);
}

#endif
