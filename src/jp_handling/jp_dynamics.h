/*
 * jp_dynamics.h - milestones 2 and 3's ports (openspec change
 * am-jp-handling, tasks 3.1-3.3 and 4.1, design D3 and D5): the JP
 * integrator and its tyre terms (R5), the drive force's traction limit
 * (R4), the brakes (R2, R7), the engine (R8), the resistances (R1) and the
 * steering (R6). Each takes pl, the host address of
 * an Xbox player struct, and names its fields by their JP offsets through
 * JPX (jp_player_map.h).
 *
 * Where the JP routine is the U.S. one with a few constants or a table
 * changed (R1, R7, the engine brake), the Xbox routine runs and a function
 * here puts JP's numbers over its result: the comment of each says what
 * the two builds differ in, which is all that it changes.
 */
#ifndef JP_DYNAMICS_H
#define JP_DYNAMICS_H

#include <stdint.h>
#include "jp_tables.h"

/* ---- R5 car_moment_func (jp_moment.c) ---------------------------------- */

/* Whether the indices R5 reads are in range: the tyre grade (0x5E1) and
 * the gear (0x120). */
int jp_moment_ok(const uint8_t *pl);

/* get_car_slip_rad, get_side_force_func and get_cornering_force_func for
 * both axles, get_alpha_vec, motion_dynamics_func (with up_inertia_moment),
 * set_angle_alpha_to_angle_speed and set_x_alpha_to_speed_x: everything JP
 * car_moment_func does before set_car_matrix. The yaw rate (0x23C) and the
 * velocity (0x280..0x288) must be per frame, as JP keeps them; the
 * accelerations it writes (0x240, 0x244, 0x28C..0x294) are per frame per
 * frame. Call only after jp_moment_ok. */
void jp_car_moment(uint8_t *pl, const struct jp_tables *t);

/* ---- R4 driving_force_control (jp_drive.c) ----------------------------- */

/* Whether the tyre grade (0x5E1) and byte 0x128's row are in range. */
int jp_traction_ok(const uint8_t *pl);

/* traction_control for the front, then the rear: each axle's drive force
 * (0x1B4, 0x1B8) past what its grip takes (drive_friction_tbl) is cut to a
 * tenth, and what the grip leaves to the side (drive_adjust_limit_param)
 * goes to 0x248 and 0x24C. */
void jp_driving_force(uint8_t *pl, const struct jp_tables *t);

/* JP's get_driving_force_from_rpm brakes the engine with -0.4 of the drive
 * force off the throttle, the U.S. one (the Xbox's, which runs) with -0.2:
 * off the throttle (byte 0x123 clear) this doubles 0x188, 0x1B4 and 0x1B8,
 * which the rest of that routine only scales and splits. */
void jp_engine_brake(uint8_t *pl);

/* ---- R2 add_brake_friction, R7 brake_func (jp_brake.c) ----------------- */

/* JP's set_parts_effect sets the brake pads' factors (0x160 front, 0x4A4
 * rear) once a race from brake_pad_spec_tbl; the U.S. add_brake_friction
 * sets them each frame from its own table, about four times JP's (and
 * 7.5 for the CPU's cars). grade_f and grade_r: the car's car_info +0x11
 * and +0x12. 0 when a grade is past the table. */
int jp_brake_pads(uint8_t *pl, const struct jp_tables *t, unsigned grade_f, unsigned grade_r);

/* add_brake_friction: the brake force (0x1C4) on each axle by its pad
 * factor (0x394, 0x398), plus the rear's hold at rest (byte 0x138, over
 * 60 counts, a second, where the U.S. takes 10). */
void jp_add_brake_friction(uint8_t *pl);

/* After the Xbox brake_func: its brake force (0x1C4) is twice JP's on
 * every path (an fadd the U.S. build added). The player's (bytes 0x6E1 and
 * 0x70A clear) is halved; a computer driver's is JP's formula on the brake
 * level the Xbox routine left (byte 0x12B), since there the U.S. code also
 * doubles it again or zeroes it by the U.S.-only brake modes. */
void jp_brake_after(uint8_t *pl);

/* ---- R8 the engine (jp_engine.c) --------------------------------------- */

/* Whether JP's engine_parts_eff_func runs its tail (turbo_control2,
 * muff_control, engine_eff_control) for this car: not for the computer's
 * (bytes 0x6E1, 0x70A), where the U.S. one does. */
int jp_engine_tail_runs(const uint8_t *pl);

/* engine_eff_control: 0x188 times 1 + (engine_spec_tbl[engine] - 1) x
 * cpu_spec_tbl[cpu], from car_info +0x19 and +0x18. 0 when a grade is past
 * its table (nothing written). */
int jp_engine_eff(uint8_t *pl, const struct jp_tables *t, unsigned engine, unsigned cpu);

/* The car's words rpm_control_for_speed and rev_control read: its
 * *_status struct's gear ratio (+0x18C + 4 x gear), final drive (+0x1AC),
 * rev limit (+0x184) and the rpm the limiter lets go at (+0x188), and
 * final_gear_eff_tbl's entry for car_info +0x1C. */
struct jp_rpm_car {
    float ratio, final, eff, limit, release;
};

/* rpm_control_for_speed with its rev_control: the rpm the wheels turn the
 * engine at (0x150), jumped to when above, eased toward (a tenth a frame)
 * when below; the U.S. build eases both ways and scales it by 0.5 where JP
 * divides by 1.57. JP's limiter cuts the fuel (byte 0x122) from the rev
 * limit until the rpm falls back to +0x188 (byte 0x140 holds it); the
 * U.S. one cuts it only while at the limit. */
void jp_rpm_for_speed(uint8_t *pl, const struct jp_rpm_car *car);

/* ---- R1 resistance_control (jp_resist.c) ------------------------------- */

/* After the Xbox resistance_control, which is the U.S. code: JP's
 * gradient_resistance scales the slope's pull (0x18C, 0x190) by 0.25 and
 * then 1.2, which the U.S. dropped. */
void jp_gradient_after(uint8_t *pl);

/* JP's get_rolling_friction for the axle (rear: 0 front, 1 rear): half
 * the axle's load times the mean of its wheels' surfaces' resistance
 * (+0x1C of the stage's rows; JP's are higher off the road), signed
 * against the velocity's z, at 0x19C or 0x1A0; nothing when neither of
 * the axle's two ground bytes (0x124/0x125, 0x126/0x127) is set, or the
 * car stands (0x17C zero), where the Xbox's result (the same as JP's)
 * stays. roll holds n rows; 0 when a wheel's surface is past them. */
int jp_rolling_friction(uint8_t *pl, int rear, const float *roll, uint32_t n);

/* ---- R6 steering_func (jp_steer.c) ------------------------------------ */

/* What the controller asks of the steering this frame, as JP's
 * steering_func reads it: a wheel (frac its position, -1..1 over its
 * range), the d-pad, the stick (frac past its dead zone over its travel),
 * or nothing (the wheels go back to the centre). neg turns the d-pad's
 * step and the stick's angle the other way: the d-pad's bit 8 (the U.S.
 * and Xbox pads have the same bits), the stick's half (on the Xbox, its x
 * past 0). The caller decodes its own controller into it: the
 * Xbox's pad and wheel by jp_steer_decode (jp_mod.c), the PS2's as JP's
 * steering_func does (the unit vectors). tilt and from_raw are only for
 * the telemetry: the PS2 stick's tilt a JP_STICK_PS2 or JP_STICK_CUSTOM
 * decode took (-1 otherwise), and whether from the raw axes. */
enum { JP_STEER_NONE, JP_STEER_DIGITAL, JP_STEER_ANALOG, JP_STEER_WHEEL };
struct jp_steer_in {
    int kind;
    int neg;
    float frac;
    int tilt;
    int from_raw;
};

/* The Xbox controller's fields its steering_func (sub_000D0BD0) reads,
 * from the player's pad (player +0x6D4 on the Xbox), and the port's raw
 * stick behind them. */
#define JP_XBOX_WHEEL      4u    /* the device type of a wheel (pad +0x02) */
#define JP_XBOX_STICK_DEAD 32.0f /* the stick's dead zone, none on a wheel */
/* The PS2 stick as JP's steering_func reads it: the tilt (0..127, the
 * stick's magnitude) past 40, over the other 87. */
#define JP_PS2_STICK_DEAD  40
#define JP_PS2_STICK_SPAN  87
struct jp_xbox_pad {
    uint16_t dev;     /* +0x02, the device type */
    uint32_t buttons; /* +0x08: 4 the d-pad's left, 8 its right */
    int16_t wheel;    /* +0x30, a wheel's position; on a pad the stick's x */
    int16_t y;        /* +0x32, on a pad the stick's y, down positive */
    int16_t mag;      /* +0x34, the stick's magnitude (0..full) */
    float angle;      /* +0x38, the stick's angle (radians, 0 right) */
    int16_t raw_x;    /* the port's XInput sThumbLX, the game's copy */
    int16_t raw_y;    /* its sThumbLY, up positive */
    int has_raw;      /* raw_x and raw_y were read (the slot has a port) */
};

/* The stick's response (task 4.5; the player's settings, jp_mod.c):
 *  - JP_STICK_XBOX: the Xbox game's own read (U.S. mode's, and the unit
 *    tests' reference);
 *  - JP_STICK_PS2: the JP disc's, the tilt past 40 over 87 (task 4.4, the
 *    user, 2026-12-04; the default);
 *  - JP_STICK_CUSTOM: the PS2's read with the player's dead zone, curve
 *    and full lock tilt; at its defaults the PS2's, bit for bit.
 * dead, lock and expo are PS2 tilts and an exponent (jp_stick_set). */
enum { JP_STICK_XBOX, JP_STICK_PS2, JP_STICK_CUSTOM };
struct jp_stick {
    int curve;  /* JP_STICK_* */
    int dead;   /* the tilt at and below which the stick rests (PS2 40) */
    int lock;   /* the tilt from which the wheels are at full lock (PS2 127) */
    float expo; /* the exponent on the share past dead (PS2 1, linear) */
};

/* The stick's response from the settings: curve a JP_STICK_*; for
 * JP_STICK_CUSTOM the dead zone and the full lock tilt in percent of the
 * stick's travel (0..50 and 50..100, rounded to whole percent), each up
 * to the PS2 stick's next step (31 is 40 of 127, the PS2's; 100 is 127),
 * the full lock at least a step past the dead zone, and the exponent
 * (0.5..3.0, 1 linear). JP_STICK_PS2 and JP_STICK_XBOX take none. */
void jp_stick_set(struct jp_stick *st, int curve, double dead_pct, double expo, double lock_pct);

/* The Xbox's controller as what JP's steering_func asks of it: a wheel
 * (wheel set: the slot's device is a wheel) read linearly over its travel,
 * frac = wheel / full (JP shapes the GT Force's by a sine and a dead band
 * of its own); else the d-pad; else the stick; else nothing. The Xbox
 * steers to frac x the lock, negated for neg (and always for a wheel), as
 * JP's steering_func does with what this gives. full is the Xbox's stick
 * range (127, at 0x3007D8).
 * The stick by st->curve:
 *  - JP_STICK_XBOX, as the Xbox's steering_func reads it: its x (the
 *    magnitude times its angle's |cosine|) past the dead zone over the
 *    rest of full, neg when the cosine is past 0;
 *  - JP_STICK_PS2 and JP_STICK_CUSTOM: the raw axes scaled onto the PS2
 *    stick's range (each |raw| x 127 / 32767, as PCSX2 maps a host axis),
 *    then JP's read of them (update_pad_stick_dir, steering_func): the
 *    tilt is the magnitude, trunc(sqrt(x^2 + y^2)) held to 127, and the
 *    stick steers past st->dead, by (tilt - dead) / (lock - dead) to the
 *    power expo, 1 from lock on, neg when the angle is in the right half
 *    (0 to 90 degrees and 270 to 359, as JP's angle in whole degrees
 *    falls). So a diagonal steers further than its x, and the stick
 *    straight up steers right, as on the JP disc (design D3, "The stick
 *    in JP mode"). The raw axes are used when they are what the pad's x
 *    came from this frame (the game's own read of raw_x gives the same x
 *    within 1, or the pad's x is 0 inside the Xbox's dead zone); else (no
 *    port, or an input the game fed the pad itself) the tilt is taken back
 *    from the pad's x through the Xbox's read, the x alone. */
void jp_steer_decode(const struct jp_xbox_pad *p, int wheel, float full,
                     const struct jp_stick *st, struct jp_steer_in *in);

/* The Xbox's own read of a raw stick axis into the pad's x (-127..127):
 * (raw + 0.5) / 32767.5 past 0.24 of the travel over the other 0.76, by
 * 127.5, truncated (sub_000F98D0, sub_00123340). */
int jp_xbox_stick_x(int raw);

/* The PS2 stick's tilt (0..127) for a raw Xbox axis, and for the pad's x
 * (the Xbox's read undone at the middle of x's step). */
int jp_ps2_tilt_raw(int raw);
int jp_ps2_tilt_x(int x);

/* JP's update_pad_stick_dir (0x134EF0) on the PS2 stick's x and up (each
 * -127..127, up the byte's centre less the byte: up positive): the
 * magnitude, held to 127, and whether the angle is in the right half
 * steering_func steers right by. */
int jp_ps2_stick_mag(int x, int up);
int jp_ps2_stick_right(int x, int up);

/* Whether JP's steering_func leaves the car alone: a computer's (bytes
 * 0x6E1, 0x70A), whose steering its driver sets. */
int jp_steer_cpu(const uint8_t *pl);

/* Whether the indices R6 reads are in range: byte 0x128's drive type (a
 * steering table), the tyre grade, and each wheel's surface where
 * steering_effect_func reads it (n rows); the speed is not negative. */
int jp_steer_ok(const uint8_t *pl, uint32_t n);

/* get_max_steer_deg: the steering lock (degrees) at the car's speed
 * (0x17C) from JP's tables, a GT Force's when wheel is set. vz is the
 * velocity's z in JP's unit, m a frame. Below 1/108 m a frame (2 km/h) the
 * car stands: byte 0x4B8 is set, 0x228 gets the lock the stick turns the
 * drawn wheels to, and it returns 0. Call only after jp_steer_ok. */
float jp_max_steer_deg(uint8_t *pl, const struct jp_tables *t, float vz, int wheel);

/* sat_control: the self-aligning torque at the front slip angle (0x230),
 * by tyre grade (tire_sat_spec) and the front load (0x16C over 0x164); 0
 * past 12 degrees of slip. JP stores it at 0x238, which no other JP
 * routine reads (gt_force_control included); the Xbox struct has no such
 * field, so it goes to *sat. */
void jp_sat_control(const uint8_t *pl, const struct jp_tables *t, float *sat);

/* steering_func for the player's car (not jp_steer_cpu): the lock, the
 * SAT, the controller's step (a d-pad press turns the wheel a degree a
 * frame, the U.S. 2.29; with nothing pressed it goes back 2 a frame,
 * the U.S. 2.13), steering_effect_func's shake from the surfaces' +0x0C
 * (shake, n rows) by rnd (ran_suu(1)'s low 16 bits), then the clamp to
 * the lock. Writes the wheels' angle 0x5FC and 0x614, the drawn angle
 * 0x4BC, 0x4B8 and 0x228; returns the lock. Call only after jp_steer_ok. */
float jp_steering(uint8_t *pl, const struct jp_tables *t, float vz,
                  const struct jp_steer_in *in, int wheel, uint16_t rnd,
                  const float *shake, float *sat);

/* ---- R10 get_weight_move (jp_weight.c) -------------------------------- */

/* get_weight_move up to get_car_pitch: the load the car's acceleration acc
 * (its +0x80, the routine's float argument) moves between the axles,
 * clamped at 0.1 of the weight (the U.S. 0.2) and written negated to
 * 0x20C, plus the slope's share (get_koubai_weight), through
 * suspension_control (the travel 0x1E4, 0x1E8) into the axle loads 0x16C
 * and 0x170, each held to 0..0x15C. Every car moves its weight, the
 * computer's too (the U.S. routine skips theirs). The caller then runs
 * get_car_pitch on 0x20C and get_car_roll. damper: car_info +0x13, below JP_DAMPERS. */
void jp_weight_move(uint8_t *pl, const struct jp_tables *t, float acc, unsigned damper);

#endif
