/*
 * pedals_curve.h - the pedals mod's response (openspec change
 * am-analog-pedals, design D4): an XInput analog byte to the game's
 * throttle or brake byte, 0..127.
 *
 * Pure and header-only, so scripts/test_pedals_curve.py builds it alone.
 */
#ifndef PEDALS_CURVE_H
#define PEDALS_CURVE_H

#include <math.h>
#include <stdint.h>

/* v: 0..255 as XInput reports it. dead_zone: percent of travel, 0..50,
 * below which the pedal is up. curve: the exponent on what is left; 1 is
 * linear, above 1 gives the first part of the travel finer steps (the
 * game's force is linear in the byte, sub_000D5140). */
static inline uint8_t pedals_curve(uint8_t v, double dead_zone, double curve)
{
    double dz = dead_zone / 100.0, x;

    if (dz < 0.0)
        dz = 0.0;
    if (dz > 0.5)
        dz = 0.5;
    if (!(curve >= 0.1))
        curve = 1.0;
    x = ((double)v / 255.0 - dz) / (1.0 - dz);
    if (x <= 0.0)
        return 0;
    if (x >= 1.0)
        return 127;
    return (uint8_t)floor(127.0 * pow(x, curve) + 0.5);
}

/* The pedal's target t limited to the stock rate (review S1): up by at
 * most step a frame from prev, and with fall (the throttle) down by at most
 * 12, to 0 below 12 as the release path's |x| < 12 does. Stock drops the
 * brake to 0 at once (fall 0). A digital source then drives as stock. */
static inline int pedals_rate(int t, int prev, int step, int fall)
{
    if (prev < 0)
        prev = 0;
    if (t > prev + step)
        t = prev + step;
    if (fall && t < prev)
        t = prev >= 12 ? (t > prev - 12 ? t : prev - 12) : 0;
    return t;
}

#endif
