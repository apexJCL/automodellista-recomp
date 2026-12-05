/*
 * triggers_mod.c - the triggers mod (triggers_mod.h; openspec change
 * am-trigger-layout).
 *
 * A fresh player's pad starts on the game's controller layout type A:
 * A accelerates, X brakes. Type C, one pick away in the options, has the
 * right trigger on the throttle and the left on the brake, as every
 * racing game since. The mod makes type C the layout a player starts
 * with, and nothing more.
 *
 * Each player's controls are 0x24 bytes at 0x918CC0 + p * 0x24, the
 * pad's record first: byte 2 the layout type (0 A, 1 B, 2 C, 3 custom),
 * bytes 3..10 the button of each action, accelerate at 3 and brake at 4
 * (design D1). The presets are one table at 0x393968, a dword a row (11
 * rows, one per record byte) whose four bytes are types A, B, C and
 * custom. At boot sub_000E7360 copies type A's column into
 * both players' pad records; the options menu copies type t's column when
 * the player picks t; loading a save copies the save's bytes over the
 * records (design D2). So the post of sub_000E7360 writing type C's
 * column is a new player picking type C, byte for byte, and a save
 * loaded after it brings back its own layout.
 *
 * The triggers stay on/off: the game turns a trigger past a quarter of
 * its travel into the button and ramps the throttle to full (the pad
 * path of accel_function sub_000D3800). Gradual pedals are another mod's.
 */
#include <stddef.h>
#include <stdint.h>
#include "triggers_mod.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    define TRIGGERS_MOD 1
#  endif
#endif

#ifdef TRIGGERS_MOD
#include "enhance_menu.h"

#define VA_DEFAULTS   0x000E7360u   /* the controls' boot defaults */
#define VA_CONTROLS   0x00918CC0u   /* player 0's controls */
#define CONTROLS_SIZE 0x24u         /* a player's: pad, wheel, third record */
#define N_PLAYERS     2u            /* what sub_000E7360 fills */
#define VA_PRESETS    0x00393968u   /* the pad presets: a dword a row, a byte a type */
#define N_ROWS        11u           /* a pad record's bytes */
#define ROW_TYPE      2u
#define ROW_ACCEL     3u
#define ROW_BRAKE     4u
#define TYPE_A        0u
#define TYPE_C        2u
#define BTN_LT        4u            /* indices into the mask table 0x393A10 */
#define BTN_RT        5u

enum { SET_ENABLE, SET_N };

static const char *const k_offon[] = { "off", "on", NULL };

/* def 0, so a run with no config files (RECOMP_CONFIG=none, the goldens)
 * is stock; packaging/config.default.toml turns it on for players, as the
 * user wants (design D4). A save keeps the layout it chose either
 * way. Read at start: the defaults are written once, at boot. */
static const struct xbox_mod_setting k_set[SET_N] = {
    /* name, key, env, aliases, label, help, unit, kind, live, flags,
     * def, lo, hi, step, choices */
    [SET_ENABLE] = { "enable", NULL, "RECOMP_TRIGGERS", NULL, "Triggers accelerate and brake",
      "A new player starts on the game's controller type C: the right"
      " trigger accelerates and the left one brakes. A save keeps the type"
      " it chose in the game's controller settings. The triggers are on/off:"
      " past a quarter of the way is full throttle, as the game reads a pad."
      " Applies at the next start.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE_RESTART, XBOX_SET_ENABLE, 0, 0, 0, 0, k_offon },
};

static const struct xbox_mod_desc k_desc = {
    XBOX_MOD_DESC_VERSION, sizeof k_desc, "Triggers accelerate and brake",
    "New players start on controller type C: right trigger throttle, left trigger brake",
    NULL, "1", k_set, SET_N, NULL, 0
};

static const struct xbox_mod_api *s_api;
static const struct xbox_mod s_mod;

static uint8_t preset(unsigned row, unsigned type)
{
    return *(const uint8_t *)(s_api->mem + VA_PRESETS + row * 4u + type);
}

static void post_defaults(struct xbox_mod_call *c, void *user)
{
    unsigned p, r, n = 0;

    (void)c;
    (void)user;
    /* Another release has other tables: type A must be what this one
     * starts on (rows 0-3: 0, 8, 0, 0), type C the triggers, and the two
     * must agree on rows 0 and 1, which are options, not the layout (the
     * mod changes the layout alone; design D3). */
    if (preset(0, TYPE_A) != 0 || preset(1, TYPE_A) != 8 || preset(ROW_TYPE, TYPE_A) != TYPE_A
        || preset(ROW_ACCEL, TYPE_A) != 0
        || preset(0, TYPE_C) != preset(0, TYPE_A) || preset(1, TYPE_C) != preset(1, TYPE_A)
        || preset(ROW_ACCEL, TYPE_C) != BTN_RT || preset(ROW_BRAKE, TYPE_C) != BTN_LT
        || preset(ROW_TYPE, TYPE_C) != TYPE_C) {
        s_api->log(&s_mod, "the presets at 0x%06X are not this release's: layout left as the game set it",
                   VA_PRESETS);
        return;
    }
    for (p = 0; p < N_PLAYERS; p++) {
        uint8_t *rec = (uint8_t *)(s_api->mem + VA_CONTROLS + p * CONTROLS_SIZE);
        /* What the function just wrote: type A. Anything else is not a
         * fresh player's and stays. */
        if (rec[ROW_TYPE] != TYPE_A)
            continue;
        for (r = 0; r < N_ROWS; r++)
            rec[r] = preset(r, TYPE_C);
        n++;
    }
    if (n) {
        s_api->active(&s_mod, 1);
        s_api->log(&s_mod, "new players start on controller type C (RT accelerates, LT brakes); a save keeps its own");
    }
}

static int init(const struct xbox_mod_api *api)
{
    if (api->size < offsetof(struct xbox_mod_api, active) + sizeof api->active)
        return 1;   /* no hooks: the game's own defaults */
    s_api = api;
    if (!api->hook(VA_DEFAULTS, NULL, post_defaults, 0, NULL))
        return 1;   /* no slot: game.toml [mods] lost 0x000E7360 */
    api->active(&s_mod, 0);
    return 0;
}

static const struct xbox_mod s_mod = {
    "triggers", init, NULL, &k_desc, XBOX_MOD_NEED_HOOK, NULL
};

const void *triggers_mod(void)
{
    return &s_mod;
}
#else /* no mod API: stock */
const void *triggers_mod(void)
{
    return NULL;
}
#endif
