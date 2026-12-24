/*
 * wheel_ffb_mod.h - the wheel_ffb mod: force feedback on a bound steering
 * wheel from the car's physics.
 *
 * It does nothing without a bound wheel with a force output. Off, or
 * without the layer, or with a toolkit before mod API v17, the toolkit's
 * default holds: the game's pad rumble on the wheel and the player's own
 * centring spring.
 */
#ifndef AM_WHEEL_FFB_MOD_H
#define AM_WHEEL_FFB_MOD_H

/* The table entry main.c registers before xbox_enhance_init; NULL when
 * the mod API v17 is not built. */
const void *wheel_ffb_mod(void);

#endif
