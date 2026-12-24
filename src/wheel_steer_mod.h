/*
 * wheel_steer_mod.h - the wheel_steer mod: a bound steering wheel steers
 * the car directly, on the game's own wheel path, instead of through the
 * stick's dead zones.
 *
 * It does nothing without a bound wheel in direct mode (the toolkit's
 * Wheel page; its auto mode is direct while this mod is on). Without the
 * layer, or with a toolkit before mod API v17, wheel_steer_mod is NULL.
 */
#ifndef AM_WHEEL_STEER_MOD_H
#define AM_WHEEL_STEER_MOD_H

/* The table entry main.c registers before xbox_enhance_init; NULL when
 * the mod API v17 is not built. It goes before jp_mod: both pre hooks run
 * on steering_func, in table order, and JP's reads the pad this one sets. */
const void *wheel_steer_mod(void);

/* The wheel's steer units a degree of the front wheels, by the mod's
 * response: 1 / lock_game for game (and the pad path, roughly), ratio over
 * half the wheel's steering lock for fixed. The wheel_ffb mod puts its
 * spring's centre on the rim with it. Any thread. */
float wheel_steer_deg_to_steer(float lock_game, float lock_wheel);

/* 1 while the mod steers the car on this port (0..3) through the game's
 * wheel path, so the rim maps linearly to the front wheels; 0 on the pad
 * path (the Wheel page's Pad mode, the mod off, no wheel), where the rim
 * goes through the stick's dead zone and curve instead. Guest thread. */
int wheel_steer_steering(int port);

#endif
