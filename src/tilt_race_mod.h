/*
 * tilt_race_mod.h - the tilt_race mod: tilt steering steers only while
 * the player drives (the menus read the left stick as a d-pad), and takes
 * the way the phone is held on the grid as straight ahead (toolkit tilt
 * steering, cat openspec change tilt-steering D10).
 *
 * Without mod API v15 tilt_race_mod is NULL; with tilt off (every desktop,
 * and a phone until the player turns it on) its calls change nothing. From
 * v16 it is hidden: not on the Mods page, and mods.tilt_race does nothing;
 * Controls > Tilt steering is the only switch.
 */
#ifndef AM_TILT_RACE_MOD_H
#define AM_TILT_RACE_MOD_H

/* The table entry main.c registers before xbox_enhance_init; NULL when
 * the mod API is not built or is older than v15. */
const void *tilt_race_mod(void);

#endif
