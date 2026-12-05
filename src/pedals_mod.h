/*
 * pedals_mod.h - the pedals mod: a pad's analog triggers as partial
 * throttle and braking (openspec change am-analog-pedals).
 *
 * Off by default. Without the layer, or with a toolkit before mod API v12,
 * pedals_mod is NULL and the game's pedals stay on/off.
 */
#ifndef AM_PEDALS_MOD_H
#define AM_PEDALS_MOD_H

/* The table entry main.c registers before xbox_enhance_init; NULL when
 * the mod API v12 is not built. */
const void *pedals_mod(void);

#endif
