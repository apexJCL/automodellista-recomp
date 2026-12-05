/*
 * pedals_mod.c - the pedals mod (pedals_mod.h; openspec change
 * am-analog-pedals): a pad's analog triggers as throttle and
 * brake.
 *
 * On a pad the game has on/off pedals. The key config turns the bound
 * button into a logical bit from a quarter of its travel (XInput 64 of
 * 255: pressure v >> 1 above 31, sub_001231D0). accel_function (sub_000D3800)
 * then ramps the throttle byte player+0x12A by 12 a frame, and brake_func
 * (sub_000D13A0) ramps the brake byte +0x12B by 8. Only a wheel reads the
 * pressure. The physics is already linear in both bytes.
 *
 * The mod does not replace the two functions (design D1). Its pre hook
 * sets the bit and the previous byte so that the stock step lands on the
 * trigger's value: +0x12A = t - 12 with the bit set gives t. Then the
 * original runs. The overrides, the tail to rpm_control and the brake-force
 * factor stay the game's own code. The post puts the input word's bit back
 * as the game set it. Replays and ghosts record the car's pose and flags,
 * not these bytes or the inputs (design D5), so an analog lap replays as
 * driven.
 *
 * The target moves no faster than the stock steps (+12 and -12 a frame on
 * the throttle, +8 on the brake, which stock drops to 0 at once), so a
 * digital source (a key, a touch pedal, a modern pad's A) drives exactly
 * as stock, and a trigger can only be slower than the bit, never faster.
 *
 * Off (the default) the toolkit never calls the hooks and nothing changes.
 */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include "pedals_mod.h"
#include "pedals_curve.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    if XBOX_MOD_API_VERSION >= 12
#      define PEDALS_MOD 1
#    endif
#  endif
#endif

#ifdef PEDALS_MOD
#include "enhance_menu.h"
#include "recomp_env.h"

#define VA_ACCEL_FUNCTION   0x000D3800u     /* accel_function, player in eax */
#define VA_BRAKE_FUNC       0x000D13A0u     /* brake_func, player in eax */

/* Player fields. */
#define PL_THROTTLE     0x12Au  /* u8, 0..127 */
#define PL_BRAKE        0x12Bu  /* s8, 0..127 */
#define PL_SPEED        0x17Cu  /* f32, km/h (player_replay: 216 x m/frame) */
#define PL_SLOT         0x6F0u  /* s8, the human slot: input, config, port */
#define PL_AUTO_A       0x6F1u  /* both 0: the player drives (the stock */
#define PL_AUTO_B       0x71Au  /* release path tests the same two) */
#define PL_INPUT        0x6D4u  /* u32, the slot's input struct */

/* The human slots' input structs: +8 the logical bits. */
#define VA_INPUT_TABLE  0x00911F20u
#define INPUT_STRIDE    0x8Cu
#define INPUT_BITS      8u
#define BIT_ACCEL       0x10u
#define BIT_BRAKE       0x100u
/* The pads' state: +2 the device, 4 a wheel (ps2LgCheck, sub_000ACCE0). */
#define VA_PAD_DEVICE   0x008D2962u
#define DEVICE_WHEEL    4u
#define SLOTS           4

/* Design D3: the bound button's XInput byte, by the game's own chain. */
#define VA_SLOT_PORT    0x004191D8u     /* u8 per slot, 0xFF no pad */
#define VA_KEY_CONFIG   0x00918CC0u     /* 0x24 bytes per slot */
#define KEY_CONFIG_SIZE 0x24u
#define VA_ACTION_BYTE  0x00393A68u     /* u8 per action: its config byte */
#define VA_BUTTON_MASK  0x00393A10u     /* u32 per button: its PS2 bit */
#define BUTTONS         9
#define VA_ANALOG_SRC   0x0030FC44u     /* u32 per PS2 bit, 8 apart: index + 1, 0 digital */
#define VA_XINPUT       0x00779A02u     /* bAnalogButtons[8] per port */
#define XINPUT_STRIDE   0xDCu
#define PORTS           4

enum { PEDAL_ACCEL, PEDAL_BRAKE, PEDALS };

struct pedal {
    const char *name;
    uint32_t va;
    uint32_t action;    /* the key config's action: 0 accelerate, 2 brake */
    uint32_t bit;
    uint32_t field;
    int step;           /* the stock step on the bit */
};

static const struct pedal k_pedals[PEDALS] = {
    [PEDAL_ACCEL] = { "accel", VA_ACCEL_FUNCTION, 0, BIT_ACCEL, PL_THROTTLE, 12 },
    [PEDAL_BRAKE] = { "brake", VA_BRAKE_FUNC, 2, BIT_BRAKE, PL_BRAKE, 8 },
};

enum { SET_ENABLE, SET_DEAD_ZONE, SET_CURVE, SET_N };

static const char *const k_offon[] = { "off", "on", NULL };

static const struct xbox_mod_setting k_set[SET_N] = {
    /* name, key, env, aliases, label, help, unit, kind, live, flags,
     * def, lo, hi, step, choices */
    [SET_ENABLE] = { "enable", NULL, "RECOMP_PEDALS", NULL, "Analog pedals",
      "The triggers give partial throttle and braking, as a wheel's pedals."
      " Off, the game's on/off pedals.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, XBOX_SET_ENABLE, 0, 0, 0, 0, k_offon },
    [SET_DEAD_ZONE] = { "dead_zone", NULL, "RECOMP_PEDALS_DEAD_ZONE", NULL, "Dead zone",
      "How far a trigger travels before the pedal moves.",
      "%", XBOX_SET_INT, ENHANCE_LIVE, 0, 8, 0, 50, 1, NULL },
    [SET_CURVE] = { "curve", NULL, "RECOMP_PEDALS_CURVE", NULL, "Response curve",
      "1 is linear. Higher gives finer control early in the travel.",
      NULL, XBOX_SET_FLOAT, ENHANCE_LIVE, 0, 1.0, 0.5, 3.0, 0.1, NULL },
};

static const struct xbox_mod_desc k_desc = {
    XBOX_MOD_DESC_VERSION, sizeof k_desc, "Analog pedals",
    "Partial throttle and braking from a pad's triggers", NULL, "1",
    k_set, SET_N, NULL, 0
};

static const struct xbox_mod_api *s_api;
static const struct xbox_mod s_mod;

static uint8_t *g(uint32_t va) { return (uint8_t *)(s_api->mem + va); }
static uint32_t g32(uint32_t va) { return *(volatile uint32_t *)g(va); }

/* The bit each hooked call found, put back by its post (matched by esp:
 * the two functions never nest, and run on the guest's thread). */
static _Thread_local struct {
    uint32_t esp, input_va, bit;
    int armed, trace;
} t_call[PEDALS];

/* The chain last logged per slot and pedal, so a change logs once. */
static uint32_t s_seen[SLOTS][PEDALS];
static volatile uint32_t s_frame;     /* guest frames, from on_frame */

static void count_frame(void *user)
{
    (void)user;
    s_frame++;
}

/* The game's state: +0x43 the race's key-config mode. sub_000ACD00 runs the
 * key config (sub_000E6910) only in modes 1 and 5; in the others the input
 * word is the raw PS2 word (0xAD0B1), so there is no pedal to read. */
#define VA_GAME_STATE_PTR   0x00918DA0u
#define GS_KEY_MODE         0x43u
/* The slot's copy of the raw pad's +0x34 word (0xACE11): bit 0x1000 makes
 * sub_000E6910 take the 0x918CCC / 0x393B04 mapping, which has no
 * pressure. */
#define VA_PAD_ALT_WORD     0x008D2994u
#define PAD_ALT_MAPPING     0x1000u

/* Design D3: the XInput byte behind the pedal, or -1 for the stock path. */
static int analog_value(uint32_t pl, int slot, const struct pedal *p)
{
    uint32_t port, b, mask, j, src, key, gs;

    gs = g32(VA_GAME_STATE_PTR);
    if (gs < 0x10000u || gs >= 0x04000000u)
        return -1;
    if (*g(gs + GS_KEY_MODE) != 1 && *g(gs + GS_KEY_MODE) != 5)
        return -1;
    if (*(volatile uint16_t *)g(VA_PAD_ALT_WORD + (uint32_t)slot * INPUT_STRIDE)
        & PAD_ALT_MAPPING)
        return -1;
    port = *g(VA_SLOT_PORT + (uint32_t)slot);
    if (port >= PORTS)
        return -1;
    b = (uint32_t)(int32_t)(int8_t)*g(VA_KEY_CONFIG + (uint32_t)slot * KEY_CONFIG_SIZE
                                       + *g(VA_ACTION_BYTE + p->action));
    if (b >= BUTTONS)
        return -1;
    mask = g32(VA_BUTTON_MASK + b * 4u);
    if (!mask || (mask & (mask - 1u)) || mask > 0x8000u)
        return -1;
    for (j = 0; !(mask & (1u << j)); j++)
        ;
    src = g32(VA_ANALOG_SRC + j * 8u);
    key = 0x80000000u | port << 24 | b << 16 | j << 8 | src;
    if (s_seen[slot][p - k_pedals] != key) {
        s_seen[slot][p - k_pedals] = key;
        s_api->log(&s_mod, "%s: player 0x%08X slot %d port %u button %u bit %u source %u%s",
                   p->name, pl, slot, port, b, j, src, src ? "" : " (digital: stock)");
    }
    if (!src || src > 8u)
        return -1;
    return *g(VA_XINPUT + port * XINPUT_STRIDE + (src - 1u));
}

static void pre_pedal(struct xbox_mod_call *c, void *user)
{
    const struct pedal *p = user;
    int k = (int)(p - k_pedals), slot, v, prev, t;
    uint32_t pl = c->in_eax, input_va, bits;
    uint8_t *pp;

    t_call[k].armed = 0;
    if (pl < 0x10000u || pl >= 0x04000000u)
        return;
    pp = g(pl);
    if (pp[PL_AUTO_A] || pp[PL_AUTO_B])
        return;
    slot = (int8_t)pp[PL_SLOT];
    if (slot < 0 || slot >= SLOTS)
        return;
    input_va = *(volatile uint32_t *)(pp + PL_INPUT);
    if (input_va != VA_INPUT_TABLE + (uint32_t)slot * INPUT_STRIDE)
        return;
    if (*(volatile uint16_t *)g(VA_PAD_DEVICE + (uint32_t)slot * INPUT_STRIDE) == DEVICE_WHEEL)
        return;
    if ((v = analog_value(pl, slot, p)) < 0)
        return;
    t = pedals_curve((uint8_t)v, s_api->setting(&k_desc, SET_DEAD_ZONE),
                     s_api->setting(&k_desc, SET_CURVE));
    /* No faster than the stock steps (pedals_rate). */
    prev = p->field == PL_BRAKE ? (int8_t)pp[p->field] : pp[p->field];
    t = pedals_rate(t, prev, p->step, p->field == PL_THROTTLE);
    bits = g32(input_va + INPUT_BITS);
    t_call[k].esp = c->esp;
    t_call[k].input_va = input_va;
    t_call[k].bit = bits & p->bit;
    t_call[k].armed = 1;
    /* RECOMP_TRACE=pedals: both pedals of one guest frame in 30. */
    t_call[k].trace = recomp_env_on(RENV_PEDALS_TRACE) && s_frame % 30u == 0;
    /* One stock step from here lands on t (design D1): the byte wraps
     * below the step, and t <= 127 never reaches the clamp. At 0 the bit
     * is clear and the release path zeroes the byte (accel: |0| < 12). */
    if (t) {
        *(volatile uint32_t *)g(input_va + INPUT_BITS) = bits | p->bit;
        pp[p->field] = (uint8_t)(t - p->step);
    } else {
        *(volatile uint32_t *)g(input_va + INPUT_BITS) = bits & ~p->bit;
        pp[p->field] = 0;
    }
    if (t_call[k].trace)
        s_api->log(&s_mod, "%s: slot %d v %d t %d", p->name, slot, v, t);
}

static void post_pedal(struct xbox_mod_call *c, void *user)
{
    const struct pedal *p = user;
    int k = (int)(p - k_pedals);
    uint32_t bits;
    uint8_t *pp;

    if (!t_call[k].armed || t_call[k].esp != c->esp)
        return;
    t_call[k].armed = 0;
    bits = g32(t_call[k].input_va + INPUT_BITS);
    *(volatile uint32_t *)g(t_call[k].input_va + INPUT_BITS) = (bits & ~p->bit) | t_call[k].bit;
    if (t_call[k].trace) {
        pp = g(c->in_eax);
        s_api->log(&s_mod, "%s: after throttle %u brake %d speed %.1f", p->name,
                   pp[PL_THROTTLE], (int8_t)pp[PL_BRAKE],
                   (double)*(volatile float *)(pp + PL_SPEED));
    }
}

/* The Mods page's switch. The hooks follow the mod's state, and each call
 * puts its bit back before it returns, so nothing is left to undo.
 * Registering it is what makes the switch live. */
static void on_enable(int on, void *user)
{
    (void)on;
    (void)user;
}

static int init(const struct xbox_mod_api *api)
{
    int k;

    if (api->version < 12u)
        return 1;   /* no entry registers: the player is in eax */
    s_api = api;
    if (!api->on_frame(count_frame, NULL))
        return 1;   /* the frame table is full */
    for (k = 0; k < PEDALS; k++)
        if (!api->hook(k_pedals[k].va, pre_pedal, post_pedal, 0, (void *)&k_pedals[k]))
            return 1;
    api->on_enable(on_enable, NULL);
    return 0;
}

static const struct xbox_mod s_mod = {
    "pedals", init, NULL, &k_desc, XBOX_MOD_NEED_HOOK, NULL
};

const void *pedals_mod(void)
{
    return &s_mod;
}
#else /* no mod API v12: stock */
const void *pedals_mod(void)
{
    return NULL;
}
#endif
