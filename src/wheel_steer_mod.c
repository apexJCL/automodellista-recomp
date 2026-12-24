/*
 * wheel_steer_mod.c - the wheel_steer mod (wheel_steer_mod.h):
 * direct steering from a bound wheel.
 *
 * A host wheel reaches the title as a pad's left stick. The Xbox reads the
 * stick past the XInput layer's 24% dead zone (sub_000F98D0) and then past
 * steering_func's own 32 of 127, by the cosine of its angle, so the first
 * quarter of the rim's travel does nothing and the rest is bent. The game
 * has a wheel path too: when ps2LgCheck (sub_000ACCE0) finds device 4 on
 * the slot's pad, steering_func (sub_000D0BD0) turns the front wheels to
 * -(pad x / 127) * lock, linearly, adds the course's shake and holds the
 * angle to the lock. That is what an Xbox wheel got.
 *
 * The mod uses that path. Its pre hook on steering_func, for a human's car
 * whose port has a bound wheel in direct mode, sets the slot's raw pad
 * device to 4 and its input's x from the wheel (wheel_steer.h), and the
 * post puts both back,
 * so nothing else in the frame sees a wheel: the pedals, the rumble's
 * wheel bit and the menus read the pad as it was. The post also replaces
 * the pad's 1/127 step with the exact angle, keeping the shake.
 *
 * Both handlings take it: the Xbox's steering_func runs the wheel path,
 * and the jp_handling mod's pre (after this one in the table) reads the
 * same pad and runs JP's wheel path (jp_steer.c, JP_STEER_WHEEL, which
 * also takes the GT Force's lock table, as the JP disc did with a wheel).
 * Both store the lock at +0x1F0 before the post reads it.
 *
 * The toolkit decides the mode (wheel-page-ffb D5): with no wheel bound,
 * the steering mode Pad, the menu open or a pad script holding the port,
 * wheel_read reports no wheel, direct 0 or steer 0, and the call is left
 * as the game makes it.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "wheel_steer_mod.h"
#include "wheel_steer.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    if XBOX_MOD_API_VERSION >= 17
#      define WHEEL_STEER_MOD 1
#    endif
#  endif
#endif

#ifdef WHEEL_STEER_MOD
#include "enhance_menu.h"
#include "recomp_env.h"

#define VA_STEERING_FUNC    0x000D0BD0u     /* steering_func, player in eax */

#define PL_LOCK         0x1F0u  /* f32 degrees, this frame's lock */
#define PL_STEER_L      0x60Cu  /* f32 degrees, the front wheels, + left */
#define PL_STEER_R      0x624u
#define PL_INPUT        0x6D4u  /* u32, the slot's input (0x911F20 + slot * 0x8C,
                                   sub_000C27E0): +0x30 the steering x */
#define PL_SLOT         0x6F0u  /* s8 */
#define PL_AUTO_A       0x6F1u  /* both 0: a human drives (steering_func's */
#define PL_AUTO_B       0x71Au  /* own test) */

/* Two structs per slot, 0x8C bytes each: the raw pads, whose +0x02 device
 * ps2LgCheck tests (4 a wheel), and the input the player's +0x6D4 points
 * at, whose +0x30 steering_func reads (a wheel's position or the stick's
 * x). The jp_handling mod reads the same two. */
#define VA_PADS         0x008D2960u
#define VA_INPUT_TABLE  0x00911F20u
#define PAD_SIZE        0x8Cu
#define PAD_DEVICE      0x02u   /* u16 in the raw pad */
#define PAD_X           0x30u   /* s16 in the input */
#define DEVICE_WHEEL    4u
#define VA_SLOT_PORT    0x004191D8u     /* u8 per slot, 0xFF no pad */
#define SLOTS           4
#define PORTS           4

enum { SET_ENABLE, SET_RESPONSE, SET_RATIO, SET_N };

static const char *const k_offon[] = { "off", "on", NULL };
static const char *const k_response[] = { "game", "fixed", NULL };

static const struct xbox_mod_setting k_set[SET_N] = {
    /* name, key, env, aliases, label, help, unit, kind, live, flags,
     * def, lo, hi, step, choices */
    [SET_ENABLE] = { "enable", NULL, "RECOMP_AM_WHEEL_STEER", NULL, "Direct wheel steering",
      "A bound steering wheel turns the car's wheels directly, as the game's own"
      " wheel did, with no stick dead zone. Only with a wheel bound and its"
      " steering mode Auto or Direct (the Wheel page); pads are unchanged.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, XBOX_SET_ENABLE, 1, 0, 0, 0, k_offon },
    [SET_RESPONSE] = { "response", NULL, "RECOMP_AM_WHEEL_STEER_RESPONSE", NULL, "Response",
      "game: the rim's travel spans the game's lock, which narrows with speed, as"
      " the Xbox wheel. fixed: a real car's steering ratio, held to the lock.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, 0, 0, 0, 0, 0, k_response },
    [SET_RATIO] = { "ratio", NULL, "RECOMP_AM_WHEEL_STEER_RATIO", NULL, "Steering ratio",
      "With the fixed response: degrees of rim per degree of the front wheels.",
      ":1", XBOX_SET_FLOAT, ENHANCE_LIVE, 0, 15.0, WHEEL_STEER_RATIO_MIN,
      WHEEL_STEER_RATIO_MAX, 0.5, NULL },
};

static const struct xbox_mod_desc k_desc = {
    XBOX_MOD_DESC_VERSION, sizeof k_desc, "Direct wheel steering",
    "A steering wheel steers the car directly, past the stick's dead zones", NULL, "1",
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
static void wf(uint32_t va, float v) { memcpy(g(va), &v, sizeof v); }
static int ok_va(uint32_t va) { return va >= 0x10000u && va < 0x04000000u; }

/* What the pre changed, put back by the post (matched by esp; steering_func
 * never nests, and runs on the guest's thread). */
static _Thread_local struct {
    uint32_t esp, pad, dev_va;
    uint16_t dev;
    int16_t x;
    int armed, set_x, response, port;
    float steer, angle, ratio;
} t_call;

static volatile uint32_t s_frame;
static uint32_t s_steered_frame;    /* the last frame a call was steered */
static volatile uint32_t s_port_frame[PORTS];   /* the same, per port */
static int s_active;
static int s_trace;

static void on_frame(void *user)
{
    int on;

    (void)user;
    s_frame++;
    /* Listed in mods= only while it steers (a second without is off). */
    on = s_steered_frame && s_frame - s_steered_frame < 60u;
    if (on != s_active) {
        s_active = on;
        s_api->active(&s_mod, on);
        s_api->log(&s_mod, on ? "steering from the wheel" : "not steering (no wheel in direct mode)");
    }
}

static void pre_steering(struct xbox_mod_call *c, void *user)
{
    struct xbox_wheel_state w;
    uint32_t pl = c->in_eax, pad;
    uint8_t *pp;
    int slot, port;
    uint16_t dev;
    int16_t x;

    (void)user;
    t_call.armed = 0;
    if (!ok_va(pl))
        return;
    pp = g(pl);
    if (pp[PL_AUTO_A] || pp[PL_AUTO_B])
        return;
    slot = (int8_t)pp[PL_SLOT];
    if (slot < 0 || slot >= SLOTS)
        return;
    pad = g32(pl + PL_INPUT);
    if (pad != VA_INPUT_TABLE + PAD_SIZE * (uint32_t)slot)
        return;
    port = *g(VA_SLOT_PORT + (uint32_t)slot);
    if (port >= PORTS)
        return;
    memset(&w, 0, sizeof w);
    w.size = sizeof w;
    if (s_api->wheel_read((uint32_t)port, &w) != 0 || !w.present || !w.direct)
        return;
    t_call.dev_va = VA_PADS + PAD_SIZE * (uint32_t)slot + PAD_DEVICE;
    memcpy(&dev, g(t_call.dev_va), sizeof dev);
    memcpy(&x, g(pad + PAD_X), sizeof x);
    t_call.esp = c->esp;
    t_call.pad = pad;
    t_call.dev = dev;
    t_call.x = x;
    t_call.port = port;
    t_call.response = (int)s_api->setting(&k_desc, SET_RESPONSE);
    t_call.ratio = (float)s_api->setting(&k_desc, SET_RATIO);
    t_call.steer = w.steer;
    /* angle_deg is the rim's own even with the menu open; steer is 0 then,
     * and the fixed response must let go too. */
    t_call.angle = w.steer == 0.0f ? 0.0f : w.angle_deg;
    t_call.set_x = wheel_steer_pad_x(t_call.response, t_call.steer, t_call.angle,
                                     t_call.ratio, gf(pl + PL_LOCK));
    t_call.armed = 1;
    {
        uint16_t d4 = DEVICE_WHEEL;
        int16_t sx = (int16_t)t_call.set_x;
        memcpy(g(t_call.dev_va), &d4, sizeof d4);
        memcpy(g(pad + PAD_X), &sx, sizeof sx);
    }
}

static void post_steering(struct xbox_mod_call *c, void *user)
{
    uint32_t pl = c->in_eax;
    float lock, v, target, out;

    (void)user;
    if (!t_call.armed || t_call.esp != c->esp)
        return;
    t_call.armed = 0;
    memcpy(g(t_call.dev_va), &t_call.dev, sizeof t_call.dev);
    memcpy(g(t_call.pad + PAD_X), &t_call.x, sizeof t_call.x);
    if (!ok_va(pl))
        return;
    lock = gf(pl + PL_LOCK);
    v = gf(pl + PL_STEER_L);
    target = wheel_steer_target(t_call.response, t_call.steer, t_call.angle, t_call.ratio, lock);
    out = wheel_steer_refine(v, t_call.set_x, lock, target);
    wf(pl + PL_STEER_L, out);
    wf(pl + PL_STEER_R, out);
    s_steered_frame = s_frame ? s_frame : 1u;
    s_port_frame[t_call.port] = s_steered_frame;
    /* RECOMP_TRACE=wheel_steer: each steered call, by on_frame's count
     * (the f= of [WHEEL_TEL] and [WHEEL_FFB] lines). car_move runs before
     * the frame's on_frame, which counts it: so this frame is the count
     * plus one. */
    if (s_trace)
        s_api->log(&s_mod, "f=%u steer=%.4f angle=%.2f padx=%d lock=%.3f game=%.3f out=%.3f",
                   s_frame + 1u, (double)t_call.steer, (double)t_call.angle, t_call.set_x,
                   (double)lock, (double)v, (double)out);
}

/* The Mods page's switch. The hooks follow the mod's state, and each call
 * puts the pad back before it returns, so nothing is left to undo; the
 * toolkit's auto mode goes back to Pad while the mod is off. */
static void on_enable(int on, void *user)
{
    (void)on;
    (void)user;
}

static int init(const struct xbox_mod_api *api)
{
    if (api->version < 17u ||
        api->size < offsetof(struct xbox_mod_api, wheel_read) + sizeof api->wheel_read)
        return 1;   /* no wheel_read */
    s_api = api;
    s_trace = recomp_env_on(RENV_AM_WHEEL_STEER_TRACE);
    if (!api->on_frame(on_frame, NULL))
        return 1;
    if (!api->hook(VA_STEERING_FUNC, pre_steering, post_steering, 0, NULL))
        return 1;
    if (api->wheel_direct(&s_mod) != 0)
        return 1;
    api->on_enable(on_enable, NULL);
    api->active(&s_mod, 0);
    return 0;
}

static const struct xbox_mod s_mod = {
    "wheel_steer", init, NULL, &k_desc, XBOX_MOD_NEED_HOOK, NULL
};

const void *wheel_steer_mod(void)
{
    return &s_mod;
}

int wheel_steer_steering(int port)
{
    uint32_t f;

    if (port < 0 || port >= PORTS)
        return 0;
    f = s_port_frame[port];
    /* car_move steers before the frame's on_frame counts it, and the
     * reader's on_frame may run before or after this mod's: two frames of
     * slack, and a car the mod skipped for longer is on the pad path. */
    return f != 0u && s_frame - f <= 2u;
}

float wheel_steer_deg_to_steer(float lock_game, float lock_wheel)
{
    float ratio;

    if (s_api && (int)s_api->setting(&k_desc, SET_RESPONSE) == WHEEL_STEER_FIXED &&
        lock_wheel > 0.0f) {
        ratio = (float)s_api->setting(&k_desc, SET_RATIO);
        if (!(ratio >= WHEEL_STEER_RATIO_MIN))
            ratio = WHEEL_STEER_RATIO_MIN;
        return ratio / (0.5f * lock_wheel);
    }
    return lock_game > 0.0f ? 1.0f / lock_game : 0.0f;
}
#else /* no mod API v17: stock */
const void *wheel_steer_mod(void)
{
    return NULL;
}

int wheel_steer_steering(int port)
{
    (void)port;
    return 0;
}

float wheel_steer_deg_to_steer(float lock_game, float lock_wheel)
{
    (void)lock_wheel;
    return lock_game > 0.0f ? 1.0f / lock_game : 0.0f;
}
#endif
