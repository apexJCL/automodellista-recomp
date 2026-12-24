/*
 * wheel_tel.c - the wheel telemetry (wheel_tel.h): one
 * [WHEEL_TEL] line a guest frame with the player's car state that a force
 * feedback model reads, by the addresses docs/wheel-ffb-reference.md
 * documents. scripts/am_wheel_tel.py turns the lines into a CSV.
 *
 * It only reads guest memory, from an on_frame callback (no hook, so no
 * hook slot and no regeneration): the car fields hold between car_move
 * calls, and the events the game latches (the rumble request at +0x214,
 * the car hit flag at +0x14E) last at least the frame they are set in.
 *
 * Diagnostic only: in the mods' table only with RECOMP_TRACE=wheel_tel, and
 * with no settings, so it has no Mods page entry and changes nothing.
 */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "wheel_tel.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    if XBOX_MOD_API_VERSION >= 12
#      define WHEEL_TEL_MOD 1
#    endif
#  endif
#endif

#ifdef WHEEL_TEL_MOD
#include "recomp_env.h"

/* player_work: slot 0 is the human player's car (jp_mod.c). */
#define VA_PLAYER_WORK      0x00911C60u
/* The race state (0x9120E0, by this pointer): +0x3A the race kind (3 a
 * system link race), +0x43 the key config mode (1 and 5 the race modes),
 * +0xC2 the course. The other bytes are logged to name the race's phase. */
#define VA_RACE_STATE_PTR   0x00918DA0u
/* Not the pause menu (the race state's +0x43 drops to 0 there; run ol1,
 * The tracker item): sub_000F2050 sets it and pauses the sound channels,
 * sub_000F20A0 clears it and resumes them, and vibration_req (sub_000E5FA0)
 * sends no new rumble while it is set. Most likely the pause the console
 * makes when a controller is pulled; logged as hold=. */
#define VA_HOLD             0x00899BE8u

/* Player fields (Xbox offsets; docs/wheel-ffb-reference.md). */
#define PL_POS          0x060u  /* f32 x3, world position */
#define PL_GEAR         0x120u  /* u8 */
/* u8 x4, per wheel: 1 while the tyre is at or below the ground under it,
 * 0 in the air (get_tire_ground_type, sub_000CBAD0; car_move sets all four
 * to 1 before it). */
#define PL_GROUND       0x124u
#define PL_THROTTLE     0x12Au  /* u8 0..127 */
#define PL_BRAKE        0x12Bu  /* s8 0..127 */
#define PL_CAR_HIT      0x14Eu  /* u8, a car to car contact this frame */
#define PL_RPM          0x150u  /* f32 */
#define PL_LOAD_F       0x16Cu  /* f32, the front axle's load */
#define PL_LOAD_R       0x170u  /* f32, the rear axle's */
#define PL_SPEED        0x17Cu  /* f32 km/h */
#define PL_LAT_F        0x1A4u  /* f32, the front axle's cornering force */
#define PL_LAT_R        0x1A8u
#define PL_GRIP_F       0x1ACu  /* f32, the front axle's friction circle */
#define PL_GRIP_R       0x1B0u
#define PL_REV_LIMIT    0x1E0u  /* f32 rpm */
#define PL_LOCK         0x1F0u  /* f32 degrees, this frame's steering lock */
#define PL_VIB          0x214u  /* u32: the rumble level | 0x80 while one runs */
#define PL_VIB_FRAMES   0x218u  /* u32: its frames left */
#define PL_SLIP_F       0x230u  /* f32 rad, the front axle's slip angle */
#define PL_SLIP_R       0x234u
#define PL_YAW_RATE     0x23Cu  /* f32 rad/s */
#define PL_BODY_SLIP    0x254u  /* f32 rad */
/* f32 x4, per wheel: the distance rolled on its surface since the last
 * bump (set_ground_efect_y, sub_000D2410: at the surface row's spacing it
 * fires a bump, the ground rumble and the steering shake, and restarts). */
#define PL_BUMP_DIST    0x270u
#define PL_VEL          0x280u  /* f32 x3, the velocity in the car's frame */
#define PL_IMPACT       0x4ACu  /* f32, the car hit's size */
#define PL_WHEEL        0x600u  /* the wheels: 0x18 bytes each, four */
#define WHEEL_STRIDE    0x18u
#define WHEEL_STEER     0x0Cu   /* f32 degrees (front wheels), + left */
#define WHEEL_SURFACE   0x14u   /* u32, the surface row under the wheel */
#define PL_INPUT        0x6D4u  /* u32, the slot's pad struct */
#define PL_SLOT         0x6F0u  /* s8 */
#define PL_AUTO_A       0x6F1u  /* both 0: a human drives */
#define PL_AUTO_B       0x71Au

/* The slot's input struct (*(player+0x6D4) = 0x911F20 + slot x 0x8C): +0x30
 * the wheel's position or the stick's x (-127..127), +0x34 a word whose bit
 * 0x4000 sends the rumble to a wheel instead of the pad. Its +2 is logged
 * as dev=, but the device ps2LgCheck tests (4 a wheel) is the raw pad's,
 * 0x8D2960 + slot x 0x8C, +2. */
#define PAD_DEVICE      0x02u
#define PAD_X           0x30u
#define PAD_FLAGS       0x34u

static const struct xbox_mod_api *s_api;
static uint32_t s_frame;

static uint8_t *g(uint32_t va) { return (uint8_t *)(s_api->mem + va); }
static uint32_t g32(uint32_t va)
{
    uint32_t v;
    memcpy(&v, g(va), sizeof v);
    return v;
}
static float gf(uint32_t va)
{
    float v;
    memcpy(&v, g(va), sizeof v);
    return v;
}
static int ok_va(uint32_t va) { return va >= 0x10000u && va < 0x04000000u; }

static void on_frame(void *user)
{
    uint32_t pl = g32(VA_PLAYER_WORK), gs = g32(VA_RACE_STATE_PTR), pad;
    char line[1024];
    int n, i, pad_x = 0, dev = -1, pflags = 0;

    (void)user;
    s_frame++;
    if (!ok_va(pl) || !ok_va(gs))
        return;
    pad = g32(pl + PL_INPUT);
    if (ok_va(pad)) {
        int16_t x;
        uint16_t d, w;
        memcpy(&x, g(pad + PAD_X), sizeof x);
        memcpy(&d, g(pad + PAD_DEVICE), sizeof d);
        memcpy(&w, g(pad + PAD_FLAGS), sizeof w);
        pad_x = x;
        dev = d;
        pflags = w;
    }
    /* One write a line: other threads log to stderr too. */
    n = snprintf(line, sizeof line,
                 "[WHEEL_TEL] f=%u hold=%u rs=%02x,%02x,%02x,%02x,%02x kind=%u mode=%u course=%u"
                 " auto=%u/%u slot=%d dev=%d padf=%04x padx=%d spd=%.3f rpm=%.1f lim=%.0f gear=%u"
                 " thr=%u brk=%d steer=%.3f/%.3f lock=%.3f slipf=%.5f slipr=%.5f beta=%.5f"
                 " yaw=%.5f vel=%.4f,%.4f,%.4f latf=%.2f latr=%.2f gripf=%.2f gripr=%.2f"
                 " loadf=%.2f loadr=%.2f",
                 s_frame, *g(VA_HOLD), *g(gs + 0x00u), *g(gs + 0x01u), *g(gs + 0x02u),
                 *g(gs + 0x34u), *g(gs + 0x36u), *g(gs + 0x3Au), *g(gs + 0x43u), *g(gs + 0xC2u),
                 *g(pl + PL_AUTO_A), *g(pl + PL_AUTO_B), (int8_t)*g(pl + PL_SLOT), dev, pflags,
                 pad_x, gf(pl + PL_SPEED), gf(pl + PL_RPM), gf(pl + PL_REV_LIMIT),
                 *g(pl + PL_GEAR), *g(pl + PL_THROTTLE), (int8_t)*g(pl + PL_BRAKE),
                 gf(pl + PL_WHEEL + WHEEL_STEER),
                 gf(pl + PL_WHEEL + WHEEL_STRIDE + WHEEL_STEER), gf(pl + PL_LOCK),
                 gf(pl + PL_SLIP_F), gf(pl + PL_SLIP_R), gf(pl + PL_BODY_SLIP),
                 gf(pl + PL_YAW_RATE), gf(pl + PL_VEL), gf(pl + PL_VEL + 4u),
                 gf(pl + PL_VEL + 8u), gf(pl + PL_LAT_F), gf(pl + PL_LAT_R),
                 gf(pl + PL_GRIP_F), gf(pl + PL_GRIP_R), gf(pl + PL_LOAD_F),
                 gf(pl + PL_LOAD_R));
    if (n < 0 || n >= (int)sizeof line)
        return;
    n += snprintf(line + n, sizeof line - (size_t)n, " surf=%u,%u,%u,%u",
                  g32(pl + PL_WHEEL + WHEEL_SURFACE),
                  g32(pl + PL_WHEEL + WHEEL_STRIDE + WHEEL_SURFACE),
                  g32(pl + PL_WHEEL + 2u * WHEEL_STRIDE + WHEEL_SURFACE),
                  g32(pl + PL_WHEEL + 3u * WHEEL_STRIDE + WHEEL_SURFACE));
    n += snprintf(line + n, sizeof line - (size_t)n, " gnd=%u,%u,%u,%u bump=",
                  *g(pl + PL_GROUND), *g(pl + PL_GROUND + 1u), *g(pl + PL_GROUND + 2u),
                  *g(pl + PL_GROUND + 3u));
    for (i = 0; i < 4 && n < (int)sizeof line; i++)
        n += snprintf(line + n, sizeof line - (size_t)n, i ? ",%.3f" : "%.3f",
                      gf(pl + PL_BUMP_DIST + 4u * (uint32_t)i));
    if (n >= (int)sizeof line)
        return;
    n += snprintf(line + n, sizeof line - (size_t)n,
                  " hit=%u imp=%.3f vib=%02x vibn=%u pos=%.3f,%.3f,%.3f\n",
                  *g(pl + PL_CAR_HIT), gf(pl + PL_IMPACT), g32(pl + PL_VIB) & 0xFFu,
                  g32(pl + PL_VIB_FRAMES), gf(pl + PL_POS), gf(pl + PL_POS + 4u),
                  gf(pl + PL_POS + 8u));
    if (n < 0 || n >= (int)sizeof line)
        return;
    fwrite(line, 1, (size_t)n, stderr);
}

static int init(const struct xbox_mod_api *api)
{
    if (api->version < 12u)
        return 1;
    s_api = api;
    return api->on_frame(on_frame, NULL) ? 0 : 1;
}

/* A trace-only diagnostic with no settings: hidden (v16) so the Mods page
 * does not list a switch that does nothing; RECOMP_TRACE=wheel_tel is
 * what puts it in the table. */
static const struct xbox_mod s_mod = {
    .name = "wheel_tel", .init = init,
#if XBOX_MOD_API_VERSION >= 16
    .flags = XBOX_MOD_HIDDEN,
#endif
};

const void *wheel_tel_mod(void)
{
    return recomp_env_on(RENV_AM_WHEEL_TEL) ? &s_mod : NULL;
}
#else /* no mod API v12 */
const void *wheel_tel_mod(void)
{
    return NULL;
}
#endif
