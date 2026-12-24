/*
 * wheel_ffb_model.h - the wheel_ffb mod's force model (wheel_ffb_mod.c;
 * The tracker item), pure: no guest memory, no clock, no mod API. One step a guest
 * frame from the car's state to the frame the toolkit's ffb_set takes
 * (struct xbox_ffb_frame's fields) and an optional jolt. Built alone by
 * scripts/test_wheel_ffb.py.
 *
 * docs/wheel-ffb-reference.md is the source: the PS2 GT Force's springs
 * (U.S. from the tyres, JP from the wheel's position and the speed) and
 * its effect from the game's rumble request, which the Xbox build dropped
 * but whose inputs it still writes. On top, what the PS2 did not have:
 * a self-aligning torque from the front slip, the course's surface
 * texture, jolts for wall and car hits, and a light wheel in the air and on
 * low grip. Each has its own gain, so a tester can take any of them out.
 *
 * Units: angles in the game's degrees (front wheels, left positive), the
 * outputs in the toolkit's (force -1..1 of the device's maximum, right
 * positive; spring and damper 0..1; spring_centre -1..1 in the wheel's
 * steer units). The player's Strength, Spring, Damper and Rumble rows scale
 * them after, in the toolkit.
 */
#ifndef AM_WHEEL_FFB_MODEL_H
#define AM_WHEEL_FFB_MODEL_H

#include <stdint.h>

/* US_PS2 is the U.S. spring exactly as the PS2 wrote it, slide branch
 * included; US holds the rim at the plain centring in a slide instead
 * (wffb_step). Appended, so the settings' indices stay. */
enum { WFFB_SPRING_AUTO = 0, WFFB_SPRING_US, WFFB_SPRING_JP, WFFB_SPRING_OFF,
       WFFB_SPRING_US_PS2 };

struct wffb_cfg {
    int spring;             /* WFFB_SPRING_*; auto is jp in a JP race, us otherwise */
    float aligning;         /* 0..1, the self-aligning torque's gain */
    float road;             /* 0..1, the rumble request and the surfaces */
    float hits;             /* 0..1, the jolts */
    int lightness;          /* the light wheel in the air and on low grip */
};

/* One guest frame of the player's car (docs/wheel-ffb-reference.md's
 * addresses; the mod reads them). */
struct wffb_car {
    int driving;            /* a human drives, in a race mode, not held */
    int jp_race;            /* the jp_handling mod runs this race */
    float speed_kmh;        /* +0x17C */
    float steer_deg;        /* +0x60C */
    float lock_deg;         /* +0x1F0 */
    float slip_f_rad;       /* +0x230 */
    float load_ratio;       /* +0x16C / +0x164; 1 at rest, 0 unknown */
    uint8_t ground[4];      /* +0x124..: 1 on the ground */
    uint32_t vib;           /* +0x214, the rumble request */
    uint32_t vib_frames;    /* +0x218 */
    int car_hit;            /* +0x14E */
    float impact;           /* +0x4AC */
    int surf_rumble;        /* the front wheels' surface rumble level, 0..7 */
    float surf_grip;        /* the front surfaces' grip over the road's, 1 normal */
    float deg_to_steer;     /* steer units a degree of the front wheels */
    int direct;             /* the rim steers the front wheels linearly (wheel_steer) */
    float wheel_steer;      /* the wheel's own steer, -1..1, right + (JP spring) */
};

struct wffb_state {
    float centre;           /* the spring's centre sent last (rate-limited) */
    float k;                /* its stiffness sent last */
    float force;            /* the constant sent last */
    float light;            /* 1 normal, down to WFFB_AIR_LIGHT */
    float gate;             /* 0..1: eases in as a race starts, out as it stops */
    float prev_slip;
    uint32_t prev_vib;
    int prev_hit;
    int air_frames;
    int land_frames;
    int idle_frames;        /* frames since the gate closed */
    int started;
};

struct wffb_out {
    int send;               /* 0: send nothing (the toolkit's centring then) */
    float force, spring, spring_centre, damper, vibrate, vibrate_hz;
    float jolt;             /* 0, or a one-shot pull -1..1 */
    uint32_t jolt_ms;
    int spring_kind;        /* WFFB_SPRING_US, _US_PS2, _JP or _OFF in use */
};

/* Constants a tester may move; scripts/test_wheel_ffb.py pins the shapes. */
#define WFFB_US_SPLIT       12.0f   /* deg of steer + slip inside which the US spring centres */
#define WFFB_US_SLIDE       40.0f   /* deg of front slip past which the PS2 pins it to the stop */
#define WFFB_US_PEAK        20.0f   /* deg of front slip where it is stiffest */
#define WFFB_GT_UNITS       254.0f  /* the GT Force's centre span, each side */
#define WFFB_SAT_PEAK       7.0f    /* deg of front slip where the aligning torque peaks */
#define WFFB_SAT_FLOOR      0.25f   /* what is left of it in a full slide */
#define WFFB_SAT_SPEED      100.0f  /* km/h where it reaches full */
#define WFFB_AIR_LIGHT      0.2f    /* spring and torque in the air */
#define WFFB_GRIP_MIN       0.4f    /* the lightest a low-grip surface makes it */
#define WFFB_FX_HZ          11.0f   /* the PS2 effect's sine: a period of about 90 ms */
#define WFFB_TEXTURE_HZ     20.0f
#define WFFB_TEXTURE_MAX    0.3f
#define WFFB_CENTRE_RATE    0.1f    /* the most the spring's centre moves a frame */
#define WFFB_GATE_FRAMES    15      /* the ease in and out */
#define WFFB_IDLE_FRAMES    30      /* frames sent after the gate closes */
#define WFFB_PLAIN_K        (100.0f / 255.0f)  /* the PS2's soft centring */

void wffb_init(struct wffb_state *s);
/* The US spring's centre (GT units, + right) and stiffness (0..255), and
 * JP's, as docs/wheel-ffb-reference.md states them. */
void wffb_us_spring(float steer_deg, float slip_f_rad, float lock_deg, float *centre, float *k);
void wffb_jp_spring(float wheel_pos, float speed_kmh, float *centre, float *k);
/* The aligning torque's shape over the front slip in degrees: 0 at 0,
 * 1 at the peak, down to the floor in a slide. Odd. */
float wffb_sat_shape(float slip_deg);
void wffb_step(const struct wffb_cfg *cfg, const struct wffb_car *car, struct wffb_state *s,
               struct wffb_out *out);

#endif
