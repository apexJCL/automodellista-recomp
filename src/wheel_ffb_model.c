/*
 * wheel_ffb_model.c - the wheel_ffb mod's force model (wheel_ffb_model.h).
 */
#include <math.h>
#include <string.h>
#include "wheel_ffb_model.h"

#define RAD_TO_DEG 57.29577951308232f

static float clampf(float v, float lo, float hi)
{
    return v < lo ? lo : v > hi ? hi : v;
}

/* v moved toward t by at most step. */
static float toward(float v, float t, float step)
{
    if (v < t - step)
        return v + step;
    if (v > t + step)
        return v - step;
    return t;
}

void wffb_init(struct wffb_state *s)
{
    memset(s, 0, sizeof *s);
    s->light = 1.0f;
    s->k = WFFB_PLAIN_K;
    s->idle_frames = WFFB_IDLE_FRAMES + 1;  /* nothing to send before a race */
}

void wffb_us_spring(float steer_deg, float slip_f_rad, float lock_deg, float *centre, float *k)
{
    float slip = slip_f_rad * RAD_TO_DEG, a = steer_deg + slip, s = fabsf(slip);

    if (fabsf(a) > lock_deg)
        a = a > 0.0f ? lock_deg : -lock_deg;
    if (fabsf(a) <= WFFB_US_SPLIT || !(lock_deg > 0.0f)) {
        *centre = 0.0f;
        *k = 100.0f;
        return;
    }
    /* The slide branch keeps a's sign where the other negates it. That is
     * the PS2 binary, not a decompile slip: SLUS-20642 gt_force_control
     * loads +255 for a > 0 and -255 otherwise from the branch delay slots
     * at 0x251938 and 0x251940 (docs/wheel-ffb-reference.md). wffb_step
     * keeps it only for WFFB_SPRING_US_PS2. */
    if (s > WFFB_US_SLIDE) {
        *centre = a > 0.0f ? 255.0f : -255.0f;
        *k = 127.0f;
        return;
    }
    *centre = -truncf(a * (255.0f / lock_deg));
    *k = truncf(s <= WFFB_US_PEAK ? 100.0f + 7.75f * s : 255.0f - 7.75f * (s - WFFB_US_PEAK));
}

void wffb_jp_spring(float wheel_pos, float speed_kmh, float *centre, float *k)
{
    float v = clampf(speed_kmh - 60.0f, 0.0f, 140.0f), d = wheel_pos, s, kk;

    if (fabsf(d) < 30.0f)
        s = 0.0f;
    else if (d < 0.0f)
        s = (64.0f * ((d + 30.0f) / 97.0f) - 63.0f) / 127.0f;
    else
        s = (63.0f + 64.0f * ((d - 30.0f) / 97.0f)) / 127.0f;
    kk = truncf(127.0f + 80.0f * fabsf(s) + (5.0f / 7.0f) * v);
    *centre = truncf(-200.0f * s);
    *k = kk > 255.0f ? 255.0f : kk;
}

/* A tyre's aligning moment is its side force times the pneumatic trail,
 * which shrinks as the contact patch slides: the moment rises with slip,
 * peaks well before the side force does, and falls away. That fall is the
 * light wheel a driver feels as the front lets go. */
float wffb_sat_shape(float slip_deg)
{
    float a = fabsf(slip_deg), f, x;

    if (a <= WFFB_SAT_PEAK) {
        x = a / WFFB_SAT_PEAK;
        f = x * (2.0f - x);
    } else if (a <= 3.0f * WFFB_SAT_PEAK) {
        f = 1.0f - (1.0f - WFFB_SAT_FLOOR) * (a - WFFB_SAT_PEAK) / (2.0f * WFFB_SAT_PEAK);
    } else {
        f = WFFB_SAT_FLOOR;
    }
    return slip_deg < 0.0f ? -f : f;
}

static int airborne(const struct wffb_car *c)
{
    return !c->ground[0] && !c->ground[1] && !c->ground[2] && !c->ground[3];
}

/* The gate closed: ease the game's forces out to the PS2's plain centring
 * for a moment, then send nothing, so the toolkit's own centring (the
 * player's Centring row) holds the wheel through menus and replays. */
static void closed(struct wffb_state *s, struct wffb_out *out)
{
    s->gate = clampf(s->gate - 1.0f / WFFB_GATE_FRAMES, 0.0f, 1.0f);
    if (s->idle_frames <= WFFB_IDLE_FRAMES)
        s->idle_frames++;
    s->prev_hit = 0;
    s->prev_vib = 0;
    s->air_frames = 0;
    s->land_frames = 0;
    if (s->idle_frames > WFFB_IDLE_FRAMES) {
        s->started = 0;
        return;
    }
    s->centre = toward(s->centre, 0.0f, WFFB_CENTRE_RATE);
    s->k = toward(s->k, WFFB_PLAIN_K, 1.0f / WFFB_GATE_FRAMES);
    s->force *= s->gate;
    out->send = 1;
    out->force = s->force;
    out->spring = s->k;
    out->spring_centre = s->centre;
    out->damper = 0.1f;
    out->spring_kind = WFFB_SPRING_US;
}

void wffb_step(const struct wffb_cfg *cfg, const struct wffb_car *car, struct wffb_state *s,
               struct wffb_out *out)
{
    float slip = car->slip_f_rad * RAD_TO_DEG, cu = 0.0f, ku = 0.0f, centre = 0.0f, k = 0.0f;
    float light_to = 1.0f, sv, load, force, fx = 0.0f, tex = 0.0f, land = 0.0f, d;
    uint32_t lvl = 0, wall = 0, prev_wall;
    int kind = cfg->spring, air, on;

    memset(out, 0, sizeof *out);
    if (!car->driving) {
        closed(s, out);
        return;
    }
    s->idle_frames = 0;
    s->gate = clampf(s->gate + 1.0f / WFFB_GATE_FRAMES, 0.0f, 1.0f);
    if (!s->started) {
        /* The first race frame: no jolt from the menus' leftovers. */
        s->started = 1;
        s->prev_slip = car->slip_f_rad;
        s->prev_hit = car->car_hit;
        s->prev_vib = car->vib;
    }

    /* The spring (docs: "U.S. spring", "JP spring"). */
    if (kind == WFFB_SPRING_AUTO)
        kind = car->jp_race ? WFFB_SPRING_JP : WFFB_SPRING_US;
    if (kind == WFFB_SPRING_US || kind == WFFB_SPRING_US_PS2) {
        wffb_us_spring(car->steer_deg, car->slip_f_rad, car->lock_deg, &cu, &ku);
        /* In a slide the PS2 pins the centre to a stop at k 127: on the GT
         * Force's 200 degrees a nudge, on a 900 degree wheel with a
         * hardware spring a yank to full lock as the car spins. us keeps
         * the PS2's plain centring there; us_ps2 is the routine as is. */
        if (kind == WFFB_SPRING_US && fabsf(slip) > WFFB_US_SLIDE) {
            cu = 0.0f;
            ku = WFFB_PLAIN_K * 255.0f;
        }
        /* GT units span the stops, which the game's wheel path puts at the
         * lock: so cu / 255 of the lock, in the wheel's steer units. That
         * holds only while wheel_steer drives the game's wheel path; on the
         * pad path the rim goes through the stick's dead zone and curve,
         * so the front wheels' angle says nothing of where the rim is,
         * and a centre placed by it would pull the rim against the
         * driver. There the spring centres straight, with the same k. */
        if (car->direct)
            centre = cu / 255.0f * car->lock_deg * car->deg_to_steer;
        k = ku / 255.0f;
    } else if (kind == WFFB_SPRING_JP) {
        wffb_jp_spring(car->wheel_steer * 127.0f, car->speed_kmh, &cu, &ku);
        /* JP's centre is about the wheel's own travel, not the car's. */
        centre = cu / WFFB_GT_UNITS;
        k = ku / 255.0f;
    }
    centre = clampf(centre, -1.0f, 1.0f);
    out->spring_kind = kind;

    /* The light wheel: the tyres unloaded in the air, or a surface with
     * less grip than the road. */
    air = airborne(car);
    if (air) {
        s->air_frames++;
    } else {
        if (s->air_frames >= 6)
            s->land_frames = 6;
        s->air_frames = 0;
    }
    if (cfg->lightness) {
        if (s->air_frames >= 2)
            light_to = WFFB_AIR_LIGHT;
        else if (car->surf_grip > 0.0f)
            light_to = clampf(car->surf_grip, WFFB_GRIP_MIN, 1.0f);
    }
    s->light = toward(s->light, light_to, 0.25f);

    /* The aligning torque: it turns the front wheels toward where they
     * travel, so the rim pulls against the slip (right + is -slip, as slip
     * and steer are left +). None at rest, full from WFFB_SAT_SPEED, more
     * with the front axle's load. */
    sv = clampf(car->speed_kmh / WFFB_SAT_SPEED, 0.0f, 1.0f);
    load = car->load_ratio > 0.0f ? clampf(car->load_ratio, 0.0f, 1.5f) : 1.0f;
    force = -wffb_sat_shape(slip) * sv * load * clampf(cfg->aligning, 0.0f, 1.0f);
    force *= s->light;
    k *= s->light;

    /* Effects (docs: "Effects"): the game's rumble request as the PS2's
     * sine; the course's rough surfaces as a finer texture; a landing. */
    on = (car->vib & 0x80u) && car->vib_frames > 0;
    if (on) {
        wall = (car->vib >> 4) & 7u;
        lvl = wall > (car->vib & 7u) ? wall : (car->vib & 7u);
    }
    if (lvl)
        fx = (16.0f * (float)lvl + 15.0f) / 127.0f;
    if (car->surf_rumble > 0 && !air)
        tex = WFFB_TEXTURE_MAX * (float)car->surf_rumble / 7.0f *
              clampf(car->speed_kmh / 80.0f, 0.0f, 1.0f);
    if (s->land_frames > 0) {
        land = 0.5f;
        s->land_frames--;
    }
    out->vibrate = fx > tex ? fx : tex;
    if (land > out->vibrate)
        out->vibrate = land;
    out->vibrate *= clampf(cfg->road, 0.0f, 1.0f);
    out->vibrate_hz = fx >= tex && fx > 0.0f ? WFFB_FX_HZ : WFFB_TEXTURE_HZ;

    /* Jolts: a new wall level in the request (wall hits leave nothing
     * else), or the car hit flag rising. The game gives no side for
     * either, so the jolt goes the way the hit moved the front slip:
     * the aligning torque's own sign, so one Invert fixes both. */
    prev_wall = (s->prev_vib & 0x80u) ? (s->prev_vib >> 4) & 7u : 0u;
    {
        float mag = 0.0f;
        uint32_t ms = 150;
        if (on && wall > prev_wall) {
            mag = (float)wall / 7.0f;
            ms = 120;
        }
        if (car->car_hit && !s->prev_hit && car->impact > 1.0f) {
            float m = clampf((car->impact - 1.0f) / 59.0f, 0.0f, 1.0f);
            if (m > mag) {
                mag = m;
                ms = 150;
            }
        }
        d = car->slip_f_rad - s->prev_slip;
        if (mag > 0.0f && cfg->hits > 0.0f) {
            float dir = d > 1e-4f ? -1.0f : d < -1e-4f ? 1.0f : (slip > 0.0f ? -1.0f : 1.0f);
            out->jolt = dir * 0.8f * mag * clampf(cfg->hits, 0.0f, 1.0f) * s->gate;
            out->jolt_ms = ms;
        }
    }
    s->prev_slip = car->slip_f_rad;
    s->prev_hit = car->car_hit;
    s->prev_vib = car->vib;

    /* The centre jumps at the U.S. spring's 12 and 40 degree edges: a wheel
     * that snapped there would kick the hands. The gate eases the whole
     * frame in from the plain centring as a race starts. */
    s->centre = toward(s->centre, centre, WFFB_CENTRE_RATE);
    s->k = WFFB_PLAIN_K + (k - WFFB_PLAIN_K) * s->gate;
    s->force = force * s->gate;
    out->send = 1;
    out->force = s->force;
    out->spring = s->k;
    out->spring_centre = s->centre;
    /* A little damping always, more at parking speed, where a real car's
     * tyres scrub. */
    out->damper = 0.06f + 0.14f * (1.0f - clampf(car->speed_kmh / 30.0f, 0.0f, 1.0f));
    out->vibrate *= s->gate;
}
