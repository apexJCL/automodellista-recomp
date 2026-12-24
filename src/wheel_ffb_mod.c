/*
 * wheel_ffb_mod.c - the wheel_ffb mod (wheel_ffb_mod.h): the
 * PS2 GT Force's force feedback, rebuilt for any wheel.
 *
 * The PS2 releases drove a Logitech GT Force from car_move every frame
 * (gt_force_control): a spring from the tyres and a sine from the game's
 * rumble request. The Xbox build dropped the call but still writes every
 * field it read (docs/wheel-ffb-reference.md). So the mod needs no hook:
 * its on_frame reads the human cars' state after car_move, runs the model
 * (wheel_ffb_model.c) and hands the toolkit one frame per wheel (ffb_set)
 * and the jolts (ffb_jolt). The toolkit turns those into the device's own
 * effects, or emulates them, and scales them by the player's Wheel page.
 *
 * Forces run while a human drives in a race mode and the game is not held
 * (the reference's gate). Outside that (menus, the pause menu, replays,
 * the computer driving) the frame eases to a plain centring and then the
 * mod stops sending, so the toolkit's centring spring, the player's
 * Centring row, holds the wheel.
 *
 * The switch applies at restart: ffb_claim is an init-time call, and a
 * claim makes the toolkit stop passing the pad rumble to the wheel. Off,
 * the mod never inits, never claims, and the toolkit's default (the pad
 * rumble on the wheel, its own centring) is what the wheel gets.
 */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "wheel_ffb_mod.h"
#include "wheel_ffb_model.h"
#include "wheel_steer_mod.h"
#include "jp_handling/jp_mod.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    if XBOX_MOD_API_VERSION >= 17
#      define WHEEL_FFB_MOD 1
#    endif
#  endif
#endif

#ifdef WHEEL_FFB_MOD
#include "enhance_menu.h"
#include "recomp_env.h"

#define VA_PLAYER_WORK      0x00911C60u     /* u32 per car, slot 0 the player's */
#define PLAYERS             8
#define VA_RACE_STATE_PTR   0x00918DA0u
#define RS_MODE             0x43u   /* 1, 3, 5 race modes; 0 the pause menu */
#define RS_COURSE           0xC2u
#define VA_HOLD             0x00899BE8u     /* u8, the console's hold (pad pulled) */
#define VA_SLOT_PORT        0x004191D8u
#define SLOTS               4
#define PORTS               4
/* stgae_material_data: 16 bytes a course, +0 the surfaces, +8 the ground
 * rows (40 bytes each: +0x10 the rumble level, u32; +0x18 the grip, f32).
 * Row 0 is the road. */
#define VA_STAGE_MATERIAL   0x0032C698u
#define STAGES              20
#define GROUND_ROW          40u
#define ROW_RUMBLE          0x10u
#define ROW_GRIP            0x18u

#define PL_GROUND       0x124u  /* u8 x4 */
#define PL_CAR_HIT      0x14Eu
#define PL_LOAD_STATIC  0x164u
#define PL_LOAD_F       0x16Cu
#define PL_SPEED        0x17Cu
#define PL_LOCK         0x1F0u
#define PL_VIB          0x214u
#define PL_VIB_FRAMES   0x218u
#define PL_SLIP_F       0x230u
#define PL_IMPACT       0x4ACu
#define PL_STEER_L      0x60Cu
#define PL_SURFACE      0x614u  /* u32, + 0x18 a wheel */
#define WHEEL_STRIDE    0x18u
#define PL_SLOT         0x6F0u
#define PL_AUTO_A       0x6F1u
#define PL_AUTO_B       0x71Au

enum { SET_ENABLE, SET_SPRING, SET_ALIGNING, SET_ROAD, SET_HITS, SET_LIGHT, SET_N };

static const char *const k_offon[] = { "off", "on", NULL };
static const char *const k_spring[] = { "auto", "us", "jp", "off", "us_ps2", NULL };

static const struct xbox_mod_setting k_set[SET_N] = {
    /* name, key, env, aliases, label, help, unit, kind, live, flags,
     * def, lo, hi, step, choices */
    [SET_ENABLE] = { "enable", NULL, "RECOMP_AM_WHEEL_FFB", NULL, "Wheel force feedback",
      "A force feedback wheel feels the car: the tyres' pull, the road, the"
      " kerbs and the hits, as the PS2 game's GT Force did. Only with a wheel"
      " bound. Takes effect at restart: off, the wheel then gets the game's pad"
      " rumble and its own centring.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE_RESTART, XBOX_SET_ENABLE, 1, 0, 0, 0, k_offon },
    [SET_SPRING] = { "spring", NULL, "RECOMP_AM_WHEEL_FFB_SPRING", NULL, "Centring",
      "us: the U.S. game's spring, from the front tyres. jp: the JP game's,"
      " from the wheel's position and the speed. auto: jp in a JP handling"
      " race, us otherwise. off: no spring from the game. us_ps2: the U.S."
      " spring as the PS2 wrote it, which pins the rim to a stop in a slide.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, 0, 0, 0, 0, 0, k_spring },
    [SET_ALIGNING] = { "aligning", NULL, "RECOMP_AM_WHEEL_FFB_ALIGNING", NULL,
      "Tyre pull",
      "The front tyres' self-aligning torque: grows with speed and cornering,"
      " goes light as the front slides.",
      "%", XBOX_SET_INT, ENHANCE_LIVE, 0, 50, 0, 100, 5, NULL },
    [SET_ROAD] = { "road", NULL, "RECOMP_AM_WHEEL_FFB_ROAD", NULL, "Road effects",
      "The game's rumble (bumps, kerbs, walls) and the rough surfaces under"
      " the front wheels.",
      "%", XBOX_SET_INT, ENHANCE_LIVE, 0, 100, 0, 100, 5, NULL },
    [SET_HITS] = { "hits", NULL, "RECOMP_AM_WHEEL_FFB_HITS", NULL, "Collisions",
      "A jolt through the rim when the car hits a wall or another car.",
      "%", XBOX_SET_INT, ENHANCE_LIVE, 0, 100, 0, 100, 5, NULL },
    [SET_LIGHT] = { "lightness", NULL, "RECOMP_AM_WHEEL_FFB_LIGHT", NULL, "Light wheel",
      "The wheel goes light in the air and on low-grip surfaces.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, 0, 1, 0, 0, 0, k_offon },
};

static const struct xbox_mod_desc k_desc = {
    XBOX_MOD_DESC_VERSION, sizeof k_desc, "Wheel force feedback",
    "The car's forces on a force feedback wheel, as the PS2 game's GT Force", NULL, "1",
    k_set, SET_N, NULL, 0
};

static const struct xbox_mod_api *s_api;
static const struct xbox_mod s_mod;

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

static struct wffb_state s_st[PORTS];
static uint32_t s_frame;
static int s_active;
static int s_trace;

/* The front wheels' surface: the higher rumble level of the two on the
 * ground, and their grip over the road's (row 0). Both 0 when the course's
 * rows do not read as expected, which leaves the model at a plain road. */
static void front_surface(uint32_t pl, uint32_t gs, struct wffb_car *car)
{
    int course = (int8_t)*g(gs + RS_COURSE), i, n_on = 0;
    uint32_t n, rows, idx, lvl;
    float road, grip = 0.0f;

    car->surf_rumble = 0;
    car->surf_grip = 0.0f;
    if (course < 0 || course >= STAGES)
        return;
    n = g32(VA_STAGE_MATERIAL + 16u * (uint32_t)course);
    rows = g32(VA_STAGE_MATERIAL + 16u * (uint32_t)course + 8u);
    if (!n || n > 64u || !ok_va(rows))
        return;
    road = gf(rows + ROW_GRIP);
    for (i = 0; i < 2; i++) {
        if (!car->ground[i])
            continue;
        idx = g32(pl + PL_SURFACE + WHEEL_STRIDE * (uint32_t)i) & 0x3Fu;
        if (idx >= n)
            continue;
        lvl = g32(rows + GROUND_ROW * idx + ROW_RUMBLE);
        if (lvl > 7u)
            lvl = 7u;
        if ((int)lvl > car->surf_rumble)
            car->surf_rumble = (int)lvl;
        grip += gf(rows + GROUND_ROW * idx + ROW_GRIP);
        n_on++;
    }
    if (n_on && road > 0.1f && road < 10.0f)
        car->surf_grip = grip / (float)n_on / road;
}

static void read_car(uint32_t pl, uint32_t gs, int driving, int port,
                     const struct xbox_wheel_state *w, struct wffb_car *car)
{
    float stat = gf(pl + PL_LOAD_STATIC);

    memset(car, 0, sizeof *car);
    car->driving = driving;
    if (!driving)
        return;
    car->jp_race = jp_mod_race_jp();
    car->speed_kmh = gf(pl + PL_SPEED);
    car->steer_deg = gf(pl + PL_STEER_L);
    car->lock_deg = gf(pl + PL_LOCK);
    car->slip_f_rad = gf(pl + PL_SLIP_F);
    car->load_ratio = stat > 0.0f ? gf(pl + PL_LOAD_F) / stat : 0.0f;
    memcpy(car->ground, g(pl + PL_GROUND), 4);
    car->vib = g32(pl + PL_VIB);
    car->vib_frames = g32(pl + PL_VIB_FRAMES);
    car->car_hit = *g(pl + PL_CAR_HIT) != 0;
    car->impact = gf(pl + PL_IMPACT);
    car->deg_to_steer = wheel_steer_deg_to_steer(car->lock_deg, w->lock_deg);
    car->wheel_steer = w->steer;
    car->direct = wheel_steer_steering(port);
    front_surface(pl, gs, car);
}

static void trace(int port, const struct wffb_car *car, const struct wffb_state *st,
                  const struct xbox_wheel_state *w, const struct wffb_out *o)
{
    static const char *const kind[] = { "auto", "us", "jp", "off", "us_ps2" };
    char line[512];
    int n;

    /* One write a line, as [WHEEL_TEL]: f= is the same frame count. */
    n = snprintf(line, sizeof line,
                 "[WHEEL_FFB] f=%u port=%d drv=%d spring=%s spd=%.2f steer=%.3f lock=%.3f"
                 " slipf=%.5f air=%u light=%.3f grip=%.3f tex=%d gate=%.3f force=%.4f k=%.4f"
                 " centre=%.4f damper=%.3f vib=%.3f hz=%.1f jolt=%.3f joltms=%u"
                 " wheel=%.2f wsteer=%.4f direct=%d steered=%d can=%x\n",
                 s_frame, port, car->driving, kind[(unsigned)o->spring_kind <= 4u ? o->spring_kind : 0], (double)car->speed_kmh,
                 (double)car->steer_deg, (double)car->lock_deg, (double)car->slip_f_rad,
                 (unsigned)st->air_frames, (double)st->light, (double)car->surf_grip,
                 car->surf_rumble, (double)st->gate, (double)o->force, (double)o->spring,
                 (double)o->spring_centre, (double)o->damper, (double)o->vibrate,
                 (double)o->vibrate_hz, (double)o->jolt, o->jolt_ms, (double)w->angle_deg,
                 (double)w->steer, w->direct, car->direct, w->ffb);
    if (n > 0 && n < (int)sizeof line)
        fwrite(line, 1, (size_t)n, stderr);
}

static void on_frame(void *user)
{
    uint32_t gs = g32(VA_RACE_STATE_PTR), pl;
    uint8_t mode = 0;
    int i, port, sending = 0, seen[PORTS] = { 0 }, game_on;
    struct wffb_cfg cfg;

    (void)user;
    s_frame++;
    cfg.spring = (int)s_api->setting(&k_desc, SET_SPRING);
    cfg.aligning = (float)(s_api->setting(&k_desc, SET_ALIGNING) / 100.0);
    cfg.road = (float)(s_api->setting(&k_desc, SET_ROAD) / 100.0);
    cfg.hits = (float)(s_api->setting(&k_desc, SET_HITS) / 100.0);
    cfg.lightness = s_api->setting(&k_desc, SET_LIGHT) != 0.0;
    if (ok_va(gs))
        mode = *g(gs + RS_MODE);
    game_on = ok_va(gs) && (mode == 1 || mode == 3 || mode == 5) && *g(VA_HOLD) == 0;

    /* Each human car's port, its wheel, its frame. */
    for (i = 0; i < PLAYERS; i++) {
        struct xbox_wheel_state w;
        struct wffb_car car;
        struct xbox_ffb_frame f;
        struct wffb_out o;
        uint8_t *pp;
        int slot;

        pl = g32(VA_PLAYER_WORK + 4u * (uint32_t)i);
        if (!ok_va(pl))
            continue;
        pp = g(pl);
        slot = (int8_t)pp[PL_SLOT];
        if (slot < 0 || slot >= SLOTS || pp[PL_AUTO_A] || pp[PL_AUTO_B])
            continue;
        port = *g(VA_SLOT_PORT + (uint32_t)slot);
        if (port >= PORTS || seen[port])
            continue;
        seen[port] = 1;
        memset(&w, 0, sizeof w);
        w.size = sizeof w;
        if (s_api->wheel_read((uint32_t)port, &w) != 0 || !w.present)
            continue;
        read_car(pl, gs, game_on, port, &w, &car);
        wffb_step(&cfg, &car, &s_st[port], &o);
        if (s_trace && (o.send || car.driving))
            trace(port, &car, &s_st[port], &w, &o);
        if (!o.send)
            continue;
        memset(&f, 0, sizeof f);
        f.size = sizeof f;
        f.force = o.force;
        f.spring = o.spring;
        f.spring_centre = o.spring_centre;
        f.damper = o.damper;
        f.vibrate = o.vibrate;
        f.vibrate_hz = o.vibrate_hz;
        s_api->ffb_set((uint32_t)port, &f);
        if (o.jolt != 0.0f)
            s_api->ffb_jolt((uint32_t)port, o.jolt, o.jolt_ms);
        sending = 1;
    }
    /* A port whose car left (the race ended, a replay took it): its frames
     * ease out too, then stop. */
    for (port = 0; port < PORTS; port++) {
        struct wffb_car car;
        struct wffb_out o;

        if (seen[port] || s_st[port].idle_frames > WFFB_IDLE_FRAMES)
            continue;
        memset(&car, 0, sizeof car);
        wffb_step(&cfg, &car, &s_st[port], &o);
        if (o.send) {
            struct xbox_ffb_frame f;
            memset(&f, 0, sizeof f);
            f.size = sizeof f;
            f.force = o.force;
            f.spring = o.spring;
            f.spring_centre = o.spring_centre;
            f.damper = o.damper;
            s_api->ffb_set((uint32_t)port, &f);
            sending = 1;
        }
    }
    if (sending != s_active) {
        s_active = sending;
        s_api->active(&s_mod, sending);
        s_api->log(&s_mod, sending ? "forces on the wheel" : "no forces (no wheel, or not racing)");
    }
}

static int init(const struct xbox_mod_api *api)
{
    int i;

    if (api->version < 17u ||
        api->size < offsetof(struct xbox_mod_api, ffb_jolt) + sizeof api->ffb_jolt)
        return 1;   /* no ffb_set */
    s_api = api;
    s_trace = recomp_env_on(RENV_AM_WHEEL_FFB_TRACE);
    for (i = 0; i < PORTS; i++)
        wffb_init(&s_st[i]);
    if (!api->on_frame(on_frame, NULL))
        return 1;
    if (api->ffb_claim(&s_mod) != 0)
        return 1;   /* another driver: logged by the toolkit */
    api->active(&s_mod, 0);
    return 0;
}

static const struct xbox_mod s_mod = {
    "wheel_ffb", init, NULL, &k_desc, XBOX_MOD_NEED_STATE, NULL
};

const void *wheel_ffb_mod(void)
{
    return &s_mod;
}
#else /* no mod API v17: stock */
const void *wheel_ffb_mod(void)
{
    return NULL;
}
#endif
