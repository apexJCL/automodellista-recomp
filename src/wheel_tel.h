/*
 * wheel_tel.h - the wheel telemetry: a diagnostic mod that logs the
 * player's car state each frame for the force feedback work (
 * docs/wheel-ffb-reference.md), so the force model can be checked against
 * scripted laps without a physical wheel.
 *
 * Off by default: the mod is only in the table when RECOMP_TRACE=wheel_tel
 * is set, so players never see it and stock runs are unchanged.
 */
#ifndef AM_WHEEL_TEL_H
#define AM_WHEEL_TEL_H

/* The table entry main.c registers before xbox_enhance_init; NULL when the
 * trace is off or the mod API v12 is not built. */
const void *wheel_tel_mod(void);

#endif
