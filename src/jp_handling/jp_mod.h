/*
 * jp_mod.h - the jp_handling mod: the JP release's handling as an opt-in
 * mode (openspec change am-jp-handling).
 *
 * Without the layer, or with a toolkit before mod API v12, jp_mod is NULL
 * and nothing of the game changes.
 */
#ifndef AM_JP_MOD_H
#define AM_JP_MOD_H

/* The table entry main.c registers before xbox_enhance_init; NULL when the
 * mod API v12 is not built. */
const void *jp_mod(void);

#endif
