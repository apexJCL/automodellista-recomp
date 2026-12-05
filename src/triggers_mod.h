/*
 * triggers_mod.h - the triggers mod: a new player starts on the game's
 * controller type C, the right trigger on the throttle and the left on
 * the brake (openspec change am-trigger-layout).
 *
 * Without the mod API, or with the key off, triggers_mod changes nothing
 * and the boot is stock.
 */
#ifndef AM_TRIGGERS_MOD_H
#define AM_TRIGGERS_MOD_H

/* The table entry main.c registers before xbox_enhance_init; NULL when
 * the mod API is not built. */
const void *triggers_mod(void);

#endif
