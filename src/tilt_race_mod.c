/*
 * tilt_race_mod.c - the tilt_race mod (tilt_race_mod.h).
 *
 * Tilt steering (the toolkit's [tilt], this game's tilt.axis = "left_x")
 * writes the phone's tilt into port 0's left stick. Once a frame this mod
 * reads the game's own race state and:
 *
 * - shuts tilt (api->tilt_gate) unless the player is driving: the
 *   front end, the replay and the other non-race modes read the left
 *   stick as a held, repeating d-pad (sub_000ACD00 with gs+0x43 != 1,
 *   through sub_000ACBE0 past magnitude 32), so a tilted phone would
 *   scroll a menu;
 * - re-centres on the grid, not during the loading screen: as the
 *   countdown starts (gs+0xE8 counts 300 frames down to GO) and again at
 *   its "1" (60 frames left), so straight ahead is the pose the player
 *   holds as the race starts.
 *
 * The state (gs = MEM32(0x918DA0), the pedals mod's pointer): gs+3 the
 * top step (4 a race), gs+4 the race's sub-step (1 countdown and
 * driving), gs+0x3B paused, gs+0x43 the pad mode (1 a race); player 0
 * (MEM32(0x911C60)) drives when +0x6F1 and +0x71A are both 0, as
 * steering_func (0x000D0BD0) tests.
 */
#include <stddef.h>
#include <stdint.h>
#include "tilt_race_mod.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    if XBOX_MOD_API_VERSION >= 15
#      define TILT_RACE_MOD 1
#    endif
#  endif
#endif

#ifdef TILT_RACE_MOD

#define VA_GAME_STATE_PTR   0x00918DA0u
#define GS_STEP             0x03u   /* 4: a race */
#define GS_RACE_STEP        0x04u   /* 1: countdown, then driving */
#define GS_PAUSED           0x3Bu
#define GS_PAD_MODE         0x43u   /* 1: a race; others read the stick as a d-pad */
#define GS_COUNTDOWN        0xE8u   /* u32, frames to GO */
#define COUNTDOWN_ONE       0x3C    /* the "1" sign */
#define VA_PLAYER_WORK      0x00911C60u
#define PL_AUTO_A           0x6F1u  /* both 0: the player drives */
#define PL_AUTO_B           0x71Au

static const struct xbox_mod_api *s_api;
static const struct xbox_mod s_mod;
static int s_gate = -1;     /* the last gate sent; -1 none yet */
static int s_asked;         /* re-centres asked this countdown: 0, 1, 2 */

static uint8_t *g(uint32_t va) { return (uint8_t *)(s_api->mem + va); }
static uint32_t g32(uint32_t va) { return *(volatile uint32_t *)g(va); }
static uint8_t g8(uint32_t va) { return *(volatile uint8_t *)g(va); }
static int guest_ptr(uint32_t p) { return p >= 0x10000u && p < 0x04000000u; }

static void frame(void *user)
{
    uint32_t gs = g32(VA_GAME_STATE_PTR), pl;
    int32_t left = 0;
    int racing = 0, open;

    (void)user;
    if (guest_ptr(gs) && g8(gs + GS_STEP) == 4 && g8(gs + GS_RACE_STEP) == 1
        && g8(gs + GS_PAD_MODE) == 1 && !g8(gs + GS_PAUSED)) {
        /* Signed, so a count that ran past 0 is not a countdown. */
        left = (int32_t)g32(gs + GS_COUNTDOWN);
        if (left < 0)
            left = 0;
        pl = g32(VA_PLAYER_WORK);
        racing = guest_ptr(pl) && !g8(pl + PL_AUTO_A) && !g8(pl + PL_AUTO_B);
    }
    /* The grid: at the countdown's start and at its "1"; a restart counts
     * down again. */
    if (!left)
        s_asked = 0;
    else if (s_asked == 0 || (s_asked == 1 && left <= COUNTDOWN_ONE)) {
        s_asked = left <= COUNTDOWN_ONE ? 2 : 1;
        s_api->tilt_recentre();
    }
    open = racing && !left;
    if (open != s_gate) {
        s_gate = open;
        s_api->tilt_gate(open);
    }
}

/* No descriptor and no settings: with tilt off (every desktop, and a phone
 * until the player turns it on) the calls do nothing, so there is nothing
 * to switch (design D10). The one switch is Controls > Tilt steering. */
static int init(const struct xbox_mod_api *api)
{
    if (api->size < offsetof(struct xbox_mod_api, tilt_gate) + sizeof api->tilt_gate)
        return 1;   /* a toolkit without tilt steering's v15 */
    s_api = api;
    if (!api->on_frame(frame, NULL))
        return 1;
    /* Never in the mods= token: it acts only while tilt is on, which a
     * golden or a desktop never is. */
    api->active(&s_mod, 0);
    return 0;
}

/* Hidden (mod API v16): no Mods page row that reads as the tilt switch,
 * and no mods.tilt_race to turn it off unseen (a player saw it
 * listed on and took it for the switch while tilt was off). A v15 toolkit
 * lists it, as before. */
static const struct xbox_mod s_mod = {
    .name = "tilt_race",
    .init = init,
#if XBOX_MOD_API_VERSION >= 16
    .flags = XBOX_MOD_HIDDEN,
#endif
};

const void *tilt_race_mod(void)
{
    return &s_mod;
}
#else /* no mod API v15: nothing to re-centre */
const void *tilt_race_mod(void)
{
    return NULL;
}
#endif
