/*
 * jp_mod.c - the jp_handling mod (jp_mod.h; openspec change am-jp-handling).
 *
 * The Xbox release has the U.S. Tuned handling; the JP PS2 release drove
 * differently, mostly in code (design D1, D2). With the mod on, a race
 * runs the JP routines, ported to C, in place of the Xbox ones, on the JP
 * tables bundled in jp_bundle.c (design D7; the player's own JP ELF, when
 * present, only checks them): R3, the friction circle
 * (jp_friction.c, milestone 1), milestone 2's dynamics (jp_dynamics.h):
 * the integrator R5, the traction R4, the brakes R2 and R7, the engine R8,
 * the resistances R1; milestone 3's steering, R6; and the weight transfer,
 * R10.
 *
 * A race never mixes the models (design D8): the mode is taken at
 * set_car_base_data, once per car at the race's start, and held to the
 * next. Turning the mod off stops its hooks at once, which leaves the
 * stock routines and puts the Xbox car words back; but what
 * set_car_base_data already copied from the JP words into the player
 * structs stays JP until the next race. So off, like on, takes full
 * effect at the next race (the setting's help says so).
 *
 * The per-car words (task 2.3, jp_car_fields.h): the U.S. release retuned
 * the rev limit, the final drive, the gear speeds and a few engine and
 * suspension words of its cars' *_status structs, which code the two
 * builds share reads every frame (rev_control, get_driving_force_from_rpm).
 * A JP race writes the JP words over the guest's structs as it starts and
 * puts the Xbox ones back once the cars stop moving: two frames in which
 * no root ran (the race is over, or paused), or the mod turned off. The
 * first root of a frame that runs again writes them back in, so the guest
 * .data is stock whenever no car is driven.
 *
 * The roots (game.toml [mods], design D3 and D4; k_roots below):
 *  - 0xC25E0 set_car_base_data: the player in edi; the pre takes the mode.
 *  - 0xD0F50 get_friction_circle: cdecl, the player its one argument. It
 *    calls get_tire_slip, then friction_circle_control for the front and
 *    the rear. The post puts the JP grips over the U.S. ones. The JP
 *    get_friction_circle has no get_tire_slip, but its outputs (0x220,
 *    0x224) feed only the U.S. friction circle and the wheel-spin smoke
 *    and sound, so it keeps running and the effects keep working.
 *  - milestone 2's (jp_dynamics.h): R5 car_moment_func, R4
 *    driving_force_control, R2 add_brake_friction, R8 rpm_control_for_speed
 *    and engine_eff_control run the port and skip the Xbox routine; R1
 *    resistance_control and R7 brake_func run the Xbox routine and a post
 *    puts JP's numbers over it; turbo_control2 and muff_control are skipped
 *    for the computer's cars, as JP's engine_parts_eff_func does. The nine
 *    Xbox-only cars keep the Xbox's R4 and rpm_control_for_speed by
 *    default (xbox_only_car, SET_XBOX_CARS).
 *    R5 keeps the yaw rate and the velocity per frame inside (JP's units)
 *    and per second outside (design D6): unported Xbox code reads them.
 *  - 0xD0BD0 steering_func (R6, milestone 3): the player's car runs JP's
 *    (the lock, the d-pad's step, the SAT) on the Xbox's controller, read
 *    as the Xbox reads it; the computer's cars keep the Xbox's routine,
 *    which only turns their drawn wheels (JP's leaves them alone).
 *  - 0xD35F0 get_weight_move (R10, task 5.6): JP's weight transfer, for
 *    every car, then the Xbox's pitch and roll.
 *  - the others are not ported yet; under RECOMP_TRACE=jp_tel a pre counts
 *    every root's calls per car and frame (task 1.1: each root runs once per
 *    car per frame, so a port that replaces it steps the car once).
 *
 * The stock parts (task 3.4): the car select's reset gives the player's
 * car the U.S. stock parts (radial tyres, brake kit grade 2), the JP disc's
 * gives grade 0 of each. A post on parts_data_sub, not a root, writes JP's
 * there as the car is chosen; the switch off puts the U.S. ones back.
 *
 * RECOMP_TRACE=jp_tel also writes the reference car's telemetry each
 * frame, in both modes (design D10): the fields PCSX2's side reads from
 * the JP and U.S. builds over PINE (scripts/am_pine_tel.py), so the runs
 * line up column for column. It needs the mod inited: on, or off with the
 * in-game menu enabled (the default), which inits it dormant.
 */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <direct.h>
#else
#include <sys/stat.h>
#endif
#include "jp_mod.h"
#if defined(RECOMP_ENV_HAVE_ENHANCE_KEYS) && defined(__has_include)
#  if __has_include("mod.h")
#    include "mod.h"
#    if XBOX_MOD_API_VERSION >= 12
#      define JP_MOD 1
#    endif
#  endif
#endif

#ifdef JP_MOD
#include "enhance_menu.h"
#include "recomp_env.h"
#include "jp_brand.h"
#include "jp_records_file.h"
#include "jp_dynamics.h"
#include "jp_fl.h"
#include "jp_friction.h"
#include "jp_player_map.h"
#include "jp_tables.h"
#include "video/video_player.h"   /* xbox_HostWindowSetTitle */

/* The emulated hard disk's root (the toolkit's kernel_path.c). */
extern int xbox_path_hdd_root(char *out, size_t n);

#define VA_SET_CAR_BASE_DATA    0x000C25E0u
#define VA_GET_FRICTION_CIRCLE  0x000D0F50u
#define VA_RESISTANCE_CONTROL   0x000D1050u
#define VA_ADD_BRAKE_FRICTION   0x000CCD30u
#define VA_DRIVING_FORCE        0x000D10D0u
#define VA_CAR_MOMENT_FUNC      0x000D52D0u
#define VA_BRAKE_FUNC           0x000D13A0u
#define VA_RPM_FOR_SPEED        0x000D12A0u
#define VA_TURBO_CONTROL2       0x000CBFA0u
#define VA_MUFF_CONTROL         0x000CC140u
#define VA_ENGINE_EFF_CONTROL   0x000D1080u
#define VA_STEERING_FUNC        0x000D0BD0u
/* R10 get_weight_move: the player cdecl argument 0, its acceleration (the
 * player's +0x80, a float) argument 1, and every caller has the player in
 * esi too. Its tail: get_car_pitch (0xCB310: the pitch input cdecl, the
 * player in esi, the pitch back in eax, for +0x6C) and get_car_roll
 * (0xCB470: the player cdecl). */
#define VA_GET_WEIGHT_MOVE      0x000D35F0u
#define VA_GET_CAR_PITCH        0x000CB310u
#define VA_GET_CAR_ROLL         0x000CB470u
/* ran_suu(n): the game's random numbers, n in its cdecl argument; the low
 * 16 bits of eax. steering_effect_func draws one a frame per player car. */
#define VA_RAN_SUU              0x000E5970u
/* The pads' state, 0x8C bytes a slot: +2 the device (4 a wheel; the
 * Xbox's ps2LgCheck, sub_000ACCE0, tests it by the player's slot). A
 * player's +0x6D4 points at its pad's (JP +0x6C4): +0x08 the buttons (4
 * and 8 the d-pad's turns), +0x30 a wheel's position (on a pad the
 * stick's x), +0x32 the stick's y (down positive), +0x34 its magnitude and
 * +0x38 its angle (radians). */
#define VA_PADS                 0x008D2960u
#define PAD_SIZE                0x8Cu
/* The raw stick behind a slot's pad (JP mode's PS2 curve, task 4.4): the
 * slot's port (u8 per slot, 0xFF none; the pedals mod reads it too), and
 * the game's per-frame copy of each port's XInput state, 0xDC bytes a
 * port (sub_00123650), sThumbLX at +0x0A and sThumbLY at +0x0C. */
#define VA_SLOT_PORT            0x004191D8u
#define VA_XINPUT_COPY          0x00779A00u
#define XINPUT_COPY_SIZE        0xDCu
#define XINPUT_THUMB_LX         0x0Au
#define XINPUT_THUMB_LY         0x0Cu
#define PORTS                   4
/* The stick's and the wheel's full travel (127.0), as the Xbox's
 * steering_func has it (its dead zone is JP_XBOX_STICK_DEAD). */
#define VA_STICK_FULL           0x003007D8u
/* The Xbox struct's own steering lock, which its steering_func stores
 * each frame (the U.S. one did, for gt_force_control; nothing in the
 * Xbox's vehicle code reads it). JP has no such field. */
#define XB_STEER_LOCK           0x1F0u
/* set_car_matrix: the player in eax (design D4's convention; euler_method,
 * which R5 replaces, calls it so). */
#define VA_SET_CAR_MATRIX       0x000D31F0u
/* final_gear_eff_tbl: by car_info +0x1C; the same values in all builds. */
#define VA_FINAL_GEAR_EFF       0x0032B0A0u
#define FINAL_GEAR_EFFS         34u
/* car_status_tbl's entry 30, which every car uses while the race state's
 * byte +0x117 (JP +0x167) is set. */
#define STATUS_OVERRIDE         30u
/* car_status_tbl's entries on the JP disc; the Xbox's 510 hold the nine
 * Xbox-only cars at 340, 360, 370, 390, 391, 420, 421, 450 and 480
 * (design D9.1, xbox_only_car). */
#define CAR_IDS                 330u
#define XBOX_CAR_IDS            510u
/* car_status_tbl: a car id's *_status struct (design D1). */
#define VA_CAR_STATUS_TBL       0x0033BDA8u
/* Frames with no root run before the Xbox's car words go back. */
#define IDLE_FRAMES             2u
/* player_work: the eight cars' player structs, slot 0 the player's
 * (get_noise_level indexes it; JP 0x40C750, U.S. 0x53F170). */
#define VA_PLAYER_WORK          0x00911C60u
#define PLAYERS                 8
/* The race's state; byte +0xC2 is the course (friction_circle_control),
 * byte +0x3A the race's kind: 3 a system link race, where player_move
 * (0xC3250) runs the remote cars through car_move_net1, as the U.S.
 * disc's player_move does on the same byte). */
#define VA_RACE_STATE_PTR       0x00918DA0u
#define RACE_KIND_LINK          3u
/* stgae_material_data: 20 rows of {surfaces, ?, ground effect rows, ?};
 * a ground effect row is 40 bytes, its grip at +0x18 (+0x20 under the
 * 0x7EC factor's flags, in the U.S. routine). */
#define VA_STAGE_MATERIAL       0x0032C698u
#define GROUND_ROW              40u
/* tire_stage_adjust_tbl (U.S.): a pointer per tyre grade to a float per
 * stage (sub_000CB6F0 reads it so). */
#define VA_TIRE_STAGE_ADJUST    0x0032ADF8u
/* car_info: each slot's parts and settings, 0x74 bytes, the slot a player's
 * +0x6F0 (U.S. 0x4DCDD0, JP 0x56FBB0, the same layout). conv_custom_to_info
 * and the arcade auto tuning (easy_tune_data_set, 0x57930) write it and
 * set_car_base_data reads it. The auto tuning steps a part's grade down
 * while secret_check (0x2B270) finds it locked: the unlock bits are
 * CS_Option_Work +0x1C..+0x27 (U.S. 0x503CBC, JP 0x596A4C). */
#define VA_CAR_INFO             0x00904AC0u
#define CAR_INFO_SIZE           0x74u
/* parts_data_sub (U.S. 0x22B5E0): the kind in eax (a signed byte), the
 * car_info slot its cdecl argument 0 (a byte); a plain ret. It writes a
 * slot's stock parts from parts_data_tbl's row for the kind (12 bytes a
 * row; the tyre grade to +0x0E, the brake kit grade to +0x10, then the
 * front and rear pad settings get_brake_ratio makes of it to +0x11 and
 * +0x12, the dampers, the gears) and clears the rest. Its one caller,
 * sel_parts_set (0xB8640, from select_exit), the car select's stock
 * reset, passes kind 1 on every path that resets the player's slot: row 1
 * is 01 02 and zeros, so the U.S. car races radial tyres and brake grade
 * 2 (pads 0x0C). The JP disc's sel_parts_set calls clear_parts_work_sub
 * there instead, which writes what row 0 (all zeros) would. */
#define VA_PARTS_DATA_SUB       0x000B3D60u
/* The records (task 5.2, design D9.3): RankingWork, the time attack
 * rankings, 17 courses of 5 rows of 0x20 bytes, which the save's GameData
 * carries (Save_game_data_set and Load_game_data_set on the U.S. disc).
 * ranking_default (0xDA390) fills it from the 17 default tables that
 * 0x389AA0 points at; game_save_set (0xE8880) copies it into the save
 * buffer and game_load_set (0xE8980) out of it. All three void, ret 0. */
#define VA_RANKING_WORK         0x009181C0u
#define RANKING_SIZE            0xAA0u
#define VA_RANKING_DEFAULTS     0x00389AA0u
#define RANKING_COURSES         17u
#define RANKING_COURSE_SIZE     0xA0u
#define RANKING_NAME            20u /* a row: the name, then the car, the time (ms) and a word */
#define VA_RANKING_DEFAULT      0x000DA390u
#define VA_GAME_SAVE_SET        0x000E8880u
#define VA_GAME_LOAD_SET        0x000E8980u
#define VA_PARTS_DATA_TBL       0x00386670u
#define PARTS_ROW               12u
#define PARTS_KIND_US           1
#define VA_UNLOCKS              0x0091807Cu
#define UNLOCKS_SIZE            12u
/* The player struct's bytes a jp_tel dump prints: past the car id (+0x706). */
#define PLAYER_DUMP             0x710u

enum {
    SET_ENABLE, SET_STICK, SET_STICK_DEAD, SET_STICK_CURVE, SET_STICK_LOCK, SET_XBOX_CARS, SET_N
};

static const char *const k_offon[] = { "off", "on", NULL };
/* The stick's response in a JP race (task 4.5), by SET_STICK's index. */
static const char *const k_stick[] = { "ps2", "xbox", "custom", NULL };
static const int k_stick_curve[] = { JP_STICK_PS2, JP_STICK_XBOX, JP_STICK_CUSTOM };
/* The nine Xbox-only cars' drivetrain (design D9.1), by
 * SET_XBOX_CARS's index: which of R4 (traction control and engine brake),
 * R8's rpm_control_for_speed and the free-rev step (0x154) stay the
 * Xbox's. */
enum { XC_XBOX, XC_TRACTION, XC_JP_ENGINE, XC_ENGINE, XC_N };
static const char *const k_xbox_cars[] = {
    "xbox", "xbox_traction", "jp_engine", "xbox_engine", NULL
};

static const struct xbox_mod_setting k_set[SET_N] = {
    /* name, key, env, aliases, label, help, unit, kind, live, flags,
     * def, lo, hi, step, choices */
    [SET_ENABLE] = { "enable", NULL, "RECOMP_AM_JP_HANDLING", NULL, "JP original handling",
      "Drives as the Japanese PS2 release did, before the U.S. retune, on"
      " its handling tables, which come with the game (docs/playing.md)."
      " Turned on or off, it takes full effect at the next race, and the JP"
      " stock parts at the next car select. It covers the tyre grip, the"
      " dynamics, the weight transfer, the brakes, the engine, the steering,"
      " each car's JP engine and gearing data and the JP stock parts. The"
      " nine cars new on the Xbox, which the JP release never had (the"
      " Acura, Hyundai, Chevrolet, Ford, Dodge and Shelby cars), run the"
      " JP grip, steering, dynamics and brakes but keep their Xbox car data"
      " (power, gearing, weight) and, by default, drivetrain (traction"
      " control, revs and rev limiter), which their power and gearing were"
      " tuned for (Xbox-only cars, below)."
      " Time attack records are kept apart while it is on; system link"
      " races run the stock handling. While it is on, the game is Auto"
      " Modellista: International: the title logo says so, and the title"
      " call no longer says \"U.S. tuned\".",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, XBOX_SET_ENABLE, 0, 0, 0, 0, k_offon },
    /* The left stick in a JP race (task 4.5; design D3, "The stick in JP
     * mode"). The d-pad, a wheel and a U.S. race never read these. */
    [SET_STICK] = { "stick", NULL, "RECOMP_AM_JP_STICK", NULL, "Stick steering",
      "How the left stick steers in a JP race. ps2: as on the JP disc. The"
      " first third of the tilt does nothing, then the wheels turn evenly"
      " to full lock. The stick's whole tilt counts, so a diagonal steers"
      " further than sideways alone, and straight up steers right. xbox:"
      " the Xbox game's own curve, sideways tilt only. custom: the PS2's"
      " read with the three settings below. The d-pad and wheels are not"
      " affected.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, 0, 0, 0, 0, 0, k_stick },
    [SET_STICK_DEAD] = { "stick_dead_zone", NULL, "RECOMP_AM_JP_STICK_DEAD_ZONE", NULL,
      "Stick dead zone",
      "With custom stick steering: how far the stick tilts before the wheels"
      " turn. 31 is the PS2's.",
      "%", XBOX_SET_INT, ENHANCE_LIVE, 0, 31, 0, 50, 1, NULL },
    [SET_STICK_CURVE] = { "stick_curve", NULL, "RECOMP_AM_JP_STICK_CURVE", NULL,
      "Stick response curve",
      "With custom stick steering: 1 is linear, as on the PS2. Higher gives"
      " finer control near the centre.",
      NULL, XBOX_SET_FLOAT, ENHANCE_LIVE, 0, 1.0, 0.5, 3.0, 0.1, NULL },
    [SET_STICK_LOCK] = { "stick_full_lock", NULL, "RECOMP_AM_JP_STICK_FULL_LOCK", NULL,
      "Stick full lock at",
      "With custom stick steering: the tilt at which the wheels reach full"
      " lock. 100 is the stick's edge, as on the PS2.",
      "%", XBOX_SET_INT, ENHANCE_LIVE, 0, 100, 50, 100, 1, NULL },
    [SET_XBOX_CARS] = { "xbox_cars", NULL, "RECOMP_AM_JP_XBOX_CARS", NULL, "Xbox-only cars",
      "The drivetrain of the nine cars the JP release never had. Their"
      " power and gearing were tuned for the Xbox's, and the JP traction"
      " control holds back more than 280 PS. xbox: the Xbox's traction"
      " control, revs and rev limiter (the default; the Viper reaches 6th"
      " and about 265 km/h at Suzuka). xbox_traction: the Xbox's traction"
      " control, revs and rev limiter, with the JP engine's free revving (the fastest,"
      " about 310 km/h, but it never reaches 6th). jp_engine: the JP"
      " traction control, revs and rev limiter (the slowest, about 230"
      " km/h). xbox_engine: the JP traction control, with the Xbox's revs"
      " and rev limiter (about 225 km/h). Takes effect at the next race.",
      NULL, XBOX_SET_ENUM, ENHANCE_LIVE, 0, XC_XBOX, 0, 0, 0, k_xbox_cars },
};

static const struct xbox_mod_desc k_desc = {
    XBOX_MOD_DESC_VERSION, sizeof k_desc, "Handling: JP original",
    "The JP PS2 release's handling, on its bundled tables", NULL, "1",
    k_set, SET_N, NULL, 0
};

static const struct xbox_mod_api *s_api;
static const struct xbox_mod s_mod;
static void brand_frame(void);

/* Where each root takes the player (design D4). */
enum { ARG_EAX, ARG_ECX, ARG_ESI, ARG_EDI, ARG_STACK0 };

struct root {
    uint32_t va;
    const char *name;
    unsigned char arg;
};

/* Every hook slot game.toml gives the mod, in its order. */
static const struct root k_roots[] = {
    { VA_SET_CAR_BASE_DATA, "set_car_base_data", ARG_EDI },
    { 0x000C24E0u, "set_def_weight", ARG_EAX },
    { VA_RESISTANCE_CONTROL, "resistance_control", ARG_EAX },
    { VA_ADD_BRAKE_FRICTION, "add_brake_friction", ARG_ECX },
    { VA_GET_FRICTION_CIRCLE, "get_friction_circle", ARG_STACK0 },
    { 0x000CC350u, "traction_control", ARG_ESI },
    { VA_DRIVING_FORCE, "driving_force_control", ARG_EAX },
    { VA_CAR_MOMENT_FUNC, "car_moment_func", ARG_EAX },
    { VA_STEERING_FUNC, "steering_func", ARG_EAX },
    { VA_BRAKE_FUNC, "brake_func", ARG_EAX },
    { 0x000D39B0u, "engine_parts_eff_func", ARG_EAX },
    { VA_RPM_FOR_SPEED, "rpm_control_for_speed", ARG_STACK0 },
    { 0x000D3A20u, "driving_force_from_rpm_for_replay", ARG_STACK0 },
    { VA_GET_WEIGHT_MOVE, "get_weight_move", ARG_STACK0 },
    { VA_TURBO_CONTROL2, "turbo_control2", ARG_ESI },
    { VA_MUFF_CONTROL, "muff_control", ARG_ESI },
    { VA_ENGINE_EFF_CONTROL, "engine_eff_control", ARG_ESI },
};
#define ROOTS ((int)(sizeof k_roots / sizeof k_roots[0]))
#define CALLS_EVERY 600u        /* frames per summary line */

/* jp_tel's call counts: this frame's, per root and player_work slot (the
 * last: a player struct not in player_work), and the summary's histogram
 * of calls per car per frame (0, 1, 2, 3 or more) over the frames in
 * which the car ran any root. */
static uint16_t s_calls[ROOTS][PLAYERS + 1];
static uint32_t s_hist[ROOTS][4];
static uint32_t s_unmatched[ROOTS];
static uint32_t s_hist_frames;

static int s_swapped;           /* the guest's car structs hold the JP words */
static int s_ran;               /* a root ran since the last frame */
static unsigned s_idle;         /* frames since a root last ran */
static uint32_t s_car_xbox[JP_CAR_WORDS];   /* the words the swap replaced */
static char s_elf_note[200] = "bundled; your ELF not checked: the mod is off";

static void cars_xbox(void);
static void check_elf(void);
static int s_check_tried;       /* one try per run: a bad file stays bad */
static int s_check_want;        /* the mod is on: check the ELF once the paths are up */
static int s_race_jp;           /* this race runs the JP routines */
/* SET_XBOX_CARS as the race started: the free-rev step is set once there,
 * so the hooks follow the same pick until the next race. */
static int s_xbox_cars = XC_XBOX;
static int s_xbox_cars_told;    /* logged once, so every log names it */
static int s_link_told;         /* the system link refusal was logged */
static int s_tel;               /* RECOMP_TRACE=jp_tel */
static uint32_t s_frame;
static unsigned s_skipped;      /* calls left to the Xbox routine (an index out of range) */

/* Each stage's surfaces. On JP's courses, JP's rows (jp_stage_surfaces):
 * where the Xbox stage has more floor types than JP's count (11 and 12
 * have four in JP and five on the Xbox), a type past JP's count reads the
 * rows after it, as the JP code does. The Xbox's rows are not used there:
 * the U.S. retune put the stage grip in them (1.3-1.34 where JP has 1.0)
 * and flattened tire_stage_adjust_tbl to 1, so JP's adjust over them would
 * count that grip twice. On the four courses JP never raced (0, 2, 5, 6),
 * the Xbox's rows and U.S. adjust together, under JP's grip spec (the
 * user's choice, design D7). */
static struct jp_surfaces s_surf[JP_STAGES];
static int s_surf_ready;

/* The car_info slots whose U.S. stock parts the mod zeroed (task 3.4), by
 * slot: the car id then and the four bytes it replaced, for the switch
 * off to put back. */
struct stock_parts {
    int set;
    uint16_t car;
    uint8_t us[4];
};
static struct stock_parts s_parts[PLAYERS];

/* R6: the surfaces' shake (+0x0C of each row) on the four U.S.-only
 * courses, the Xbox's rows there as for the grip (design D7). On JP's
 * courses, JP's (s_tab), which equal the Xbox's on every row both have. */
static float s_shake_us[JP_STAGES][JP_MAT_MAX];
/* JP's self-aligning torque by player_work slot (jp_sat_control): JP keeps
 * it at 0x238, which the Xbox struct does not have and no routine reads,
 * so it stays here for the telemetry. */
static float s_sat[PLAYERS];
/* The PS2 stick tilt JP mode's decode took (-1: none) and its source
 * ('r' the raw axis, 'x' the pad's x), for jp_tel's stick=. */
static int s_tilt[PLAYERS] = { -1, -1, -1, -1 };
/* The stick's response (task 4.5), from the settings at init and at each
 * change (on_setting); the hooks and the callback both run on the guest's
 * thread. */
static struct jp_stick s_stick = { JP_STICK_PS2, JP_PS2_STICK_DEAD,
                                   JP_PS2_STICK_DEAD + JP_PS2_STICK_SPAN, 1.0f };
static char s_tilt_src[PLAYERS];

static uint8_t *g(uint32_t va)
{
    return (uint8_t *)(s_api->mem + va);
}

static uint32_t g32(uint32_t va)
{
    uint32_t v;
    memcpy(&v, g(va), sizeof v);
    return v;
}

static float gf(uint32_t va)
{
    float v;
    memcpy(&v, g(va), sizeof v);
    return v;
}

static uint32_t player_of(const struct xbox_mod_call *c, const struct root *r)
{
    switch (r->arg) {
    case ARG_EAX: return c->in_eax;
    case ARG_ECX: return c->ecx;
    case ARG_ESI: return c->in_esi;
    case ARG_EDI: return c->in_edi;
    default:      return g32(c->esp + 4u);
    }
}

static void count_call(struct xbox_mod_call *c, void *user)
{
    const struct root *r = user;
    uint32_t pl = player_of(c, r);
    int i;

    for (i = 0; i < PLAYERS; i++)
        if (pl && g32(VA_PLAYER_WORK + 4u * i) == pl)
            break;
    if (s_calls[r - k_roots][i] < UINT16_MAX)
        s_calls[r - k_roots][i]++;
}

static void tally_calls(void)
{
    int r, p;

    for (p = 0; p < PLAYERS; p++) {
        int any = 0;
        for (r = 0; r < ROOTS && !any; r++)
            any = s_calls[r][p] != 0;
        if (!any)
            continue;
        for (r = 0; r < ROOTS; r++)
            s_hist[r][s_calls[r][p] < 3 ? s_calls[r][p] : 3]++;
    }
    for (r = 0; r < ROOTS; r++)
        s_unmatched[r] += s_calls[r][PLAYERS];
    memset(s_calls, 0, sizeof s_calls);
    if (++s_hist_frames < CALLS_EVERY)
        return;
    for (r = 0; r < ROOTS; r++) {
        if (!s_hist[r][1] && !s_hist[r][2] && !s_hist[r][3] && !s_unmatched[r])
            continue;
        fprintf(stderr, "[JP_TEL] calls frame=%u root=%s per car and frame: 0=%u 1=%u 2=%u 3+=%u"
                " unmatched=%u\n", s_frame, k_roots[r].name, s_hist[r][0], s_hist[r][1],
                s_hist[r][2], s_hist[r][3], s_unmatched[r]);
    }
    memset(s_hist, 0, sizeof s_hist);
    memset(s_unmatched, 0, sizeof s_unmatched);
    s_hist_frames = 0;
}

/* The reference car's state, the columns scripts/am_pine_tel.py writes for
 * PCSX2: the fields are at the same offsets in the JP and U.S. structs
 * (jp_player_map.h: JPX(0x60) ... JPX(0x288) are themselves). eng= is the
 * engine's state, which PCSX2's rows do not carry: the fuel cut (0x122), the
 * throttle (0x123), the shift (0x130), the clutch (0x133), the limiter
 * (0x140) and the free-rev step (0x154). steer= is the wheels' angle and
 * this frame's lock (degrees), sat= JP's self-aligning torque (R6, 0 in a
 * U.S. race), stick= the PS2 tilt JP mode's stick read took and its
 * source (r the raw axis, x the pad's; - on the d-pad, a wheel or in a
 * U.S. race). */
static void write_tel(void)
{
    uint32_t pl = g32(VA_PLAYER_WORK);
    uint16_t car;
    char stick[8] = "-";

    if (!pl)
        return;
    memcpy(&car, g(pl + JPX(0x6F6)), sizeof car);
    if (s_tilt[0] >= 0)
        snprintf(stick, sizeof stick, "%d%c", s_tilt[0], s_tilt_src[0]);
    fprintf(stderr, "[JP_TEL] f=%u mode=%s car=%u gear=%u spd=%.4f rpm=%.2f yaw=%.7f slip=%.7f"
            " pos=%.4f,%.4f,%.4f vel=%.5f,%.5f,%.5f grip=%.2f/%.2f"
            " eng=%02x/%02x/%02x/%02x/%02x/%.1f steer=%.3f/%.3f sat=%.2f stick=%s\n", s_frame,
            s_race_jp ? "jp" : "us", car, *g(pl + JPX(0x120)), gf(pl + JPX(0x17C)),
            gf(pl + JPX(0x150)), gf(pl + JPX(0x23C)), gf(pl + JPX(0x254)), gf(pl + JPX(0x60)),
            gf(pl + JPX(0x64)), gf(pl + JPX(0x68)), gf(pl + JPX(0x280)), gf(pl + JPX(0x284)),
            gf(pl + JPX(0x288)), gf(pl + JPX(0x1AC)), gf(pl + JPX(0x1B0)), *g(pl + JPX(0x122)),
            *g(pl + JPX(0x123)), *g(pl + JPX(0x130)), *g(pl + JPX(0x133)), *g(pl + JPX(0x140)),
            gf(pl + JPX(0x154)), gf(pl + JPX(0x5FC)), gf(pl + XB_STEER_LOCK), s_sat[0], stick);
}

/* The computer's cars (task 5.4, design D9.2): each player_work slot's
 * speed, slip and position every second, with the largest slip and the
 * frames spent past a spin's slip (1 rad) since the last line, so a JP
 * race against them shows whether their driver keeps them on the road. */
#define CPU_TEL_EVERY 60u
#define SPIN_SLIP     1.0f
static void write_cpu_tel(void)
{
    static float max_slip[PLAYERS];
    static uint16_t spin[PLAYERS];
    int i;

    for (i = 0; i < PLAYERS; i++) {
        uint32_t pl = g32(VA_PLAYER_WORK + 4u * (uint32_t)i);
        float sl;
        if (!pl)
            continue;
        sl = gf(pl + JPX(0x254));
        sl = sl < 0.0f ? -sl : sl;
        if (sl > max_slip[i])
            max_slip[i] = sl;
        if (sl > SPIN_SLIP && spin[i] < UINT16_MAX)
            spin[i]++;
    }
    if (s_frame % CPU_TEL_EVERY)
        return;
    for (i = 0; i < PLAYERS; i++) {
        uint32_t pl = g32(VA_PLAYER_WORK + 4u * (uint32_t)i);
        uint16_t car;
        if (!pl)
            continue;
        memcpy(&car, g(pl + JPX(0x6F6)), sizeof car);
        fprintf(stderr, "[JP_TEL] cpu f=%u mode=%s slot=%d car=%u cpu=%u/%u spd=%.2f"
                " slip=%.4f maxslip=%.4f spin=%u pos=%.2f,%.2f,%.2f\n", s_frame,
                s_race_jp ? "jp" : "us", i, car, *g(pl + JPX(0x6E1)), *g(pl + JPX(0x70A)),
                gf(pl + JPX(0x17C)), gf(pl + JPX(0x254)), max_slip[i], spin[i],
                gf(pl + JPX(0x60)), gf(pl + JPX(0x64)), gf(pl + JPX(0x68)));
        max_slip[i] = 0.0f;
        spin[i] = 0;
    }
}

/* One write for the whole line: other threads log to stderr between the
 * calls of a byte-at-a-time print and cut the hex in two. */
static void hex_line(const char *tag, uint32_t pl, uint32_t va, uint32_t n)
{
    static const char k_hex[] = "0123456789abcdef";
    char line[128 + 2 * PLAYER_DUMP];
    const uint8_t *p = g(va);
    uint32_t i;
    int k;

    if (n > PLAYER_DUMP)
        n = PLAYER_DUMP;
    k = snprintf(line, 128, "[JP_TEL] %s f=%u pl=0x%08X va=0x%08X n=%u hex=", tag, s_frame, pl,
                 va, n);
    if (k < 0 || k >= 128)
        return;
    for (i = 0; i < n; i++) {
        line[k++] = k_hex[p[i] >> 4];
        line[k++] = k_hex[p[i] & 15];
    }
    line[k++] = '\n';
    fwrite(line, 1, (size_t)k, stderr);
}

/* The tuning the player's car races with (design D10, dc5-tuned): its
 * car_info slot and the unlock bits, once each time they change, and the
 * player struct once at the first frame the car moves after that, which is
 * the race's start (the menus' preview never moves). PCSX2's side reads the
 * same bytes over PINE, so the three sides compare byte for byte. */
static void write_tuning(void)
{
    static uint8_t last[CAR_INFO_SIZE + UNLOCKS_SIZE];
    static uint32_t last_pl;
    static int seen, moved;
    uint8_t now[sizeof last];
    uint32_t pl = g32(VA_PLAYER_WORK), info;
    int slot;

    if (!pl)
        return;
    slot = (int8_t)*g(pl + 0x6F0u);
    if (slot < 0 || slot >= PLAYERS)
        return;
    info = VA_CAR_INFO + CAR_INFO_SIZE * (uint32_t)slot;
    memcpy(now, g(info), CAR_INFO_SIZE);
    memcpy(now + CAR_INFO_SIZE, g(VA_UNLOCKS), UNLOCKS_SIZE);
    if (!seen || pl != last_pl || memcmp(now, last, sizeof now)) {
        seen = 1;
        moved = 0;
        last_pl = pl;
        memcpy(last, now, sizeof now);
        hex_line("info", pl, info, CAR_INFO_SIZE);
        hex_line("unlocks", pl, VA_UNLOCKS, UNLOCKS_SIZE);
    }
    if (!moved && gf(pl + JPX(0x17C)) > 0.5f) {
        moved = 1;
        hex_line("player", pl, pl, PLAYER_DUMP);
    }
}

static void count_frame(void *user)
{
    (void)user;
    /* No root ran: the cars stand (the race is over or paused), so the
     * Xbox's words go back. The hooks are off while the mod is, and
     * on_enable has put them back then. */
    s_idle = s_ran ? 0 : s_idle + 1;
    s_ran = 0;
    if (s_swapped && s_idle >= IDLE_FRAMES)
        cars_xbox();
    s_frame++;
    brand_frame();
    if (s_check_want && !s_check_tried)
        check_elf();
    if (!s_tel)
        return;
    tally_calls();
    write_tel();
    write_cpu_tel();
    write_tuning();
}

static void surfaces_ready(void)
{
    char past[96] = "";
    int s, k = 0;

    for (s = 0; s < JP_STAGES; s++) {
        uint32_t n = g32(VA_STAGE_MATERIAL + 16u * s);
        if (jp_stage_us_only(s)) {
            float g18[JP_MAT_MAX], g20[JP_MAT_MAX], adj[JP_GRADES];
            uint32_t rows = g32(VA_STAGE_MATERIAL + 16u * s + 8u), i;
            if (n > JP_MAT_MAX)
                n = JP_MAT_MAX;
            for (i = 0; i < n; i++) {
                g18[i] = gf(rows + GROUND_ROW * i + 0x18u);
                g20[i] = gf(rows + GROUND_ROW * i + 0x20u);
                s_shake_us[s][i] = gf(rows + GROUND_ROW * i + 0x0Cu);
            }
            for (i = 0; i < JP_GRADES; i++)
                adj[i] = gf(g32(VA_TIRE_STAGE_ADJUST + 4u * i) + 4u * (uint32_t)s);
            jp_stage_surfaces_us(n, g18, g20, adj, &s_surf[s]);
            continue;
        }
        jp_stage_surfaces(&jp_bundled, s, n, &s_surf[s]);
        if (n > jp_bundled.stage[s].n && k < (int)sizeof past - 16)
            k += snprintf(past + k, sizeof past - (size_t)k, " %d (%u of %u)", s,
                          s_surf[s].n, n);
    }
    s_surf_ready = 1;
    s_api->log(&s_mod, "surfaces: the Xbox's rows and U.S. adjust on 0, 2, 5, 6; JP's"
               " elsewhere, past JP's count on%s", k ? past : " none");
}

/* The guest address of car_status_tbl[car]'s word off, or 0. */
static uint32_t car_word_va(unsigned car, unsigned off)
{
    uint32_t st = g32(VA_CAR_STATUS_TBL + 4u * car);
    return st ? st + off : 0;
}

static void cars_jp(void)
{
    int i, n = jp_car_fields();

    if (s_swapped)
        return;
    for (i = 0; i < n; i++) {
        unsigned car, off;
        uint32_t va;
        jp_car_field(i, &car, &off);
        va = car_word_va(car, off);
        if (!va)
            continue;
        memcpy(&s_car_xbox[i], g(va), 4);
        memcpy(g(va), &jp_bundled.car_word[i], 4);
    }
    s_swapped = 1;
    if (s_tel)
        fprintf(stderr, "[JP_TEL] cars frame=%u: the JP words in (%d)\n", s_frame, n);
}

static void cars_xbox(void)
{
    int i, n = jp_car_fields();

    if (!s_swapped)
        return;
    for (i = 0; i < n; i++) {
        unsigned car, off;
        uint32_t va;
        jp_car_field(i, &car, &off);
        va = car_word_va(car, off);
        if (va)
            memcpy(g(va), &s_car_xbox[i], 4);
    }
    s_swapped = 0;
    if (s_tel)
        fprintf(stderr, "[JP_TEL] cars frame=%u: the Xbox words back\n", s_frame);
}

/* The Mods page's line under the switch: where the mod looked and what it
 * found (design D8). */
static const char *elf_note_get(const struct enhance_item *it, char *buf, size_t n)
{
    (void)it;
    snprintf(buf, n, "%s", s_elf_note);
    return buf;
}

static const struct enhance_item k_elf_item = {
    .key = "mods.jp_handling.elf_status",
    .label = "JP tables",
    .kind = ENHANCE_ITEM_INFO,
    .get = elf_note_get,
    .live = ENHANCE_LIVE,
    .flags = ENHANCE_ITEM_NOSAVE,
    .help = "The JP tables are bundled; nothing is needed from your JP disc. If you"
            " have SLPM_651.24 from it (scripts/am_jp_import.py copies it to the"
            " game's data folder, or set mods.\"jp_handling.elf\" to its path), the"
            " mod checks the bundle against it and logs any difference.",
};

static int file_exists(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f)
        return 0;
    fclose(f);
    return 1;
}

/* Where the file is looked for (design D7): mods."jp_handling.elf"; else
 * jp/SLPM_651.24 in the game's data folder (the emulated hard disk, beside
 * the saves, which an update leaves alone), then in the game files (a
 * developer's tree). Missing from both, the data folder's path is the one
 * named. *set: the player named it. Returns 0 when the data folder is not
 * known yet: mods init in xbox_enhance_init, before host_main's
 * xbox_path_init, so a mod on from the config asks before the paths are
 * up. */
static int elf_path(char *out, size_t n, int *set)
{
    char hdd[1024], dev[1024];
    const char *p = s_api->cfg_string("mods.jp_handling.elf", "");
    const char *gf = recomp_env(RENV_GAME_FILES);

    *set = p && *p;
    if (*set) {
        snprintf(out, n, "%s", p);
        return 1;
    }
    snprintf(dev, sizeof dev, "%s/jp/SLPM_651.24", gf && *gf ? gf : "game_files");
    if (!xbox_path_hdd_root(hdd, sizeof hdd))
        return 0;
    if ((size_t)snprintf(out, n, "%s/jp/SLPM_651.24", hdd) >= n) {
        snprintf(out, n, "%s", dev);
        return 1;
    }
    if (!file_exists(out) && file_exists(dev))
        snprintf(out, n, "%s", dev);
    return 1;
}

/* The optional cross-check (design D7): the player's own SLPM_651.24, when
 * there, against the bundled tables, once per run; any difference is one
 * line in the log. The mod runs on the bundle either way. Before the paths
 * are up it only waits: count_frame and the race start ask again. */
static void check_elf(void)
{
    static struct jp_tables elf;
    char path[1024], why[512], first[96];
    int rc, set, n;

    if (s_check_tried)
        return;
    if (!elf_path(path, sizeof path, &set)) {
        snprintf(s_elf_note, sizeof s_elf_note, "bundled; your ELF not checked yet");
        return;
    }
    s_check_tried = 1;
    rc = jp_tables_load(path, &elf, why, sizeof why);
    if (rc == JP_LOAD_MISSING && !set) {
        snprintf(s_elf_note, sizeof s_elf_note, "bundled (no JP ELF to check them against)");
        return;
    }
    if (rc != JP_LOAD_OK) {
        snprintf(s_elf_note, sizeof s_elf_note, "bundled; your ELF %s: %s",
                 rc == JP_LOAD_MISSING ? "is missing" :
                 rc == JP_LOAD_WRONG ? "is not SLPM-65124's" : "is unreadable", path);
        s_api->log(&s_mod, "the JP ELF, not checked: %s; the bundled tables are used", why);
        return;
    }
    n = jp_tables_diff(&jp_bundled, &elf, first, sizeof first);
    if (n) {
        snprintf(s_elf_note, sizeof s_elf_note, "bundled; your ELF differs (see the log): %s",
                 path);
        s_api->log(&s_mod, "the JP ELF %s differs from the bundled tables in %d words, first"
                   " %s; the bundled tables are used", path, n, first);
        return;
    }
    snprintf(s_elf_note, sizeof s_elf_note, "bundled; your ELF matches: %s", path);
    s_api->log(&s_mod, "the JP ELF %s matches the bundled tables", path);
}

/* The offsets in a car_info slot of the four bytes the U.S. stock row and
 * JP's stock reset write differently: the tyre grade, the brake kit grade
 * and the front and rear pad settings. */
static const uint8_t k_parts_off[4] = { 0x0E, 0x10, 0x11, 0x12 };

/* parts_data_sub's post: the car select has just written the U.S. stock
 * parts into the player's slot. With the mod on, the JP disc's stock goes
 * there instead, as its sel_parts_set writes it: tyre grade 0, brake
 * kit grade 0 and get_brake_ratio(0, ...) = 0 for both pads (the other
 * bytes of row 1 are row 0's). Only the U.S. stock row is changed: the
 * garage's paths through sel_parts_set do not call parts_data_sub, and the
 * auto tuning writes the slot before the car select's reset, which
 * overwrites it on every disc (design D10), so no part the player chose
 * reaches this write or is lost by it. */
static void post_parts_stock(struct xbox_mod_call *c, void *user)
{
    const uint8_t *row = g(VA_PARTS_DATA_TBL + PARTS_ROW * PARTS_KIND_US);
    unsigned slot = (uint8_t)g32(c->esp + 4u);
    uint32_t info = VA_CAR_INFO + CAR_INFO_SIZE * slot;
    uint8_t *p;
    int i;

    (void)user;
    if ((int8_t)c->in_eax != PARTS_KIND_US || slot >= PLAYERS)
        return;
    s_parts[slot].set = 0;
    p = g(info);
    /* The row's own bytes, as parts_data_sub just wrote them: anything
     * else is not the stock write this replaces. */
    if (p[0x0E] != row[0] || p[0x10] != row[1])
        return;
    memcpy(&s_parts[slot].car, p, sizeof s_parts[slot].car);
    for (i = 0; i < 4; i++) {
        s_parts[slot].us[i] = p[k_parts_off[i]];
        p[k_parts_off[i]] = 0;
    }
    s_parts[slot].set = 1;
    s_api->log(&s_mod, "car select: slot %u (car %u) takes the JP stock parts (U.S. %02x %02x"
               " %02x %02x)", slot, s_parts[slot].car, s_parts[slot].us[0],
               s_parts[slot].us[1], s_parts[slot].us[2], s_parts[slot].us[3]);
}

/* The switch off: each slot the mod zeroed gets the U.S. stock back, if it
 * still holds that car with the JP stock (a slot written since then is
 * left as it is). The parts follow the mode at the car select: on again,
 * the slot keeps the U.S. parts until the next one. */
static void parts_us(void)
{
    unsigned slot;
    int i;

    for (slot = 0; slot < PLAYERS; slot++) {
        uint8_t *p = g(VA_CAR_INFO + CAR_INFO_SIZE * slot);
        uint16_t car;
        int zero = 1;

        if (!s_parts[slot].set)
            continue;
        s_parts[slot].set = 0;
        memcpy(&car, p, sizeof car);
        for (i = 0; i < 4; i++)
            zero &= p[k_parts_off[i]] == 0;
        if (car != s_parts[slot].car || !zero)
            continue;
        for (i = 0; i < 4; i++)
            p[k_parts_off[i]] = s_parts[slot].us[i];
        s_api->log(&s_mod, "off: slot %u (car %u) has the U.S. stock parts back", slot, car);
    }
}

/* The JP records (task 5.2, design D9.3): a JP race's times go in their
 * own file, jp_records beside the hard disk's root (<hdd>/jp/jp_records),
 * never in the game's save, so the U.S. and JP tables never mix. While the
 * mod is on, RankingWork holds the JP set: the game reads and writes it
 * as ever, and the U.S. set waits in s_rec_us. The game's save always gets
 * the U.S. set (the JP set is written to its file at that moment), and the
 * switch off puts the U.S. set back. */
#define REC_MAGIC "AMJPREC1"
static uint8_t s_rec_us[RANKING_SIZE];
static uint8_t s_rec_jp[RANKING_SIZE];
static int s_rec_held;          /* RankingWork holds the JP set */
static int s_rec_saving;        /* game_save_set runs with the U.S. set in */

static int records_path(char *out, size_t n)
{
    char hdd[1024];

    if (!xbox_path_hdd_root(hdd, sizeof hdd))
        return 0;
    return (size_t)snprintf(out, n, "%s/jp/jp_records", hdd) < n;
}

/* <hdd>/jp for the records' write: with the tables bundled (design D7) a
 * player who never imported an ELF has no such folder, and fopen does not
 * make one. An existing folder fails here harmlessly; the fopen after it
 * reports a real failure. */
static void records_dir(void)
{
    char hdd[1024], dir[1100];

    if (!xbox_path_hdd_root(hdd, sizeof hdd) ||
        (size_t)snprintf(dir, sizeof dir, "%s/jp", hdd) >= sizeof dir)
        return;
#ifdef _WIN32
    (void)_mkdir(dir);
#else
    (void)mkdir(dir, 0777);
#endif
}

/* The default rankings, as ranking_default writes them. */
static void records_default(uint8_t *out)
{
    uint32_t i;

    for (i = 0; i < RANKING_COURSES; i++)
        memcpy(out + i * RANKING_COURSE_SIZE, g(g32(VA_RANKING_DEFAULTS + 4u * i)),
               RANKING_COURSE_SIZE);
}

static void records_read(uint8_t *out)
{
    char path[1100];
    int st = JP_REC_MISSING, from_tmp = 0;

    if (records_path(path, sizeof path)) {
        st = jp_records_file_read(path, REC_MAGIC, sizeof REC_MAGIC - 1, out, RANKING_SIZE,
                                  &from_tmp);
        if (st == JP_REC_BAD)
            s_api->log(&s_mod, "records: %s is not a JP records file; the defaults are used", path);
        else if (from_tmp)
            s_api->log(&s_mod, "records: %s was missing; its .tmp (a write cut off) is used", path);
    }
    if (st != JP_REC_OK)
        records_default(out);
    s_api->log(&s_mod, "records: the JP set in, %s",
               st == JP_REC_OK ? "from jp_records" : "the defaults");
}

static void records_write(const uint8_t *in)
{
    char path[1100];
    int ok;

    if (!records_path(path, sizeof path))
        return;
    records_dir();
    ok = jp_records_file_write(path, REC_MAGIC, sizeof REC_MAGIC - 1, in, RANKING_SIZE);
    s_api->log(&s_mod, ok ? "records: the JP set written to %s" : "records: cannot write %s",
               path);
}

/* jp_tel: each course's best time in a set (its first row: the name, the
 * car, the time in ms, by which the rows are sorted, and the word after
 * it), so a run shows which set a time went to: the U.S. one the save
 * loaded, or the JP one. */
static void records_tel(const char *what, const uint8_t *set)
{
    char line[RANKING_COURSES * 64], *p = line;
    uint32_t i;

    if (!s_tel)
        return;
    for (i = 0; i < RANKING_COURSES; i++) {
        const uint8_t *row = set + i * RANKING_COURSE_SIZE;
        char name[RANKING_NAME + 1];
        uint32_t car, ms, word;

        memcpy(name, row, RANKING_NAME);
        name[RANKING_NAME] = 0;
        memcpy(&car, row + RANKING_NAME, 4);
        memcpy(&ms, row + RANKING_NAME + 4, 4);
        memcpy(&word, row + RANKING_NAME + 8, 4);
        p += snprintf(p, sizeof line - (size_t)(p - line), " c%u=%s/%u/%u/%u", i, name, car,
                      ms, word);
    }
    fprintf(stderr, "[JP_TEL] records %s:%s\n", what, line);
}

static void records_jp(void)
{
    if (s_rec_held)
        return;
    memcpy(s_rec_us, g(VA_RANKING_WORK), RANKING_SIZE);
    records_read(s_rec_jp);
    memcpy(g(VA_RANKING_WORK), s_rec_jp, RANKING_SIZE);
    s_rec_held = 1;
    records_tel("us", s_rec_us);
    records_tel("jp", s_rec_jp);
}

static void records_us(void)
{
    if (!s_rec_held)
        return;
    memcpy(s_rec_jp, g(VA_RANKING_WORK), RANKING_SIZE);
    records_tel("jp-out", s_rec_jp);
    records_write(s_rec_jp);
    memcpy(g(VA_RANKING_WORK), s_rec_us, RANKING_SIZE);
    s_rec_held = 0;
}

/* ranking_default and game_load_set: RankingWork now holds the U.S. set
 * (the defaults, or the save's), so the JP set goes in over it. */
static void post_records_in(struct xbox_mod_call *c, void *user)
{
    (void)c;
    (void)user;
    s_rec_held = 0;
    records_jp();
}

/* game_save_set: the save gets the U.S. set, the JP set its own file. */
static void pre_records_save(struct xbox_mod_call *c, void *user)
{
    (void)c;
    (void)user;
    s_rec_saving = s_rec_held;
    records_us();
}

/* After the save the JP set goes back in from memory, not from its file:
 * if the write failed, the file is the older set (or none), and the
 * player's new JP times would be lost. The set is written again at the
 * next save or the switch off. */
static void post_records_save(struct xbox_mod_call *c, void *user)
{
    (void)c;
    (void)user;
    if (s_rec_saving && !s_rec_held) {
        memcpy(s_rec_us, g(VA_RANKING_WORK), RANKING_SIZE);
        memcpy(g(VA_RANKING_WORK), s_rec_jp, RANKING_SIZE);
        s_rec_held = 1;
    }
    s_rec_saving = 0;
}

/* Whether the race starting is a system link race. */
static int link_race(void)
{
    uint32_t st = g32(VA_RACE_STATE_PTR);

    return st && *g(st + 0x3Au) == RACE_KIND_LINK;
}

static int xbox_step(const uint8_t *pl);

/* set_car_base_data: once per car as a race starts. */
static void pre_race_start(struct xbox_mod_call *c, void *user)
{
    if (s_tel)
        count_call(c, user);
    check_elf();
    if (!s_surf_ready)
        surfaces_ready();
    s_ran = 1;
    /* Only a JP race's steering sets the SAT: a link race, or a race
     * after the switch off, shows 0, not the last JP race's. */
    memset(s_sat, 0, sizeof s_sat);
    memset(s_tilt, 0xFF, sizeof s_tilt);
    /* System link (design D9.4): the two consoles would simulate different
     * physics, and the game has no handshake to agree on one, so a link
     * race is never a JP race; it runs the stock handling, as the other
     * console does whatever its setting. */
    if (link_race()) {
        /* The car select gave the JP stock parts; the other console's car
         * has the U.S. ones. */
        parts_us();
        if (s_race_jp) {
            s_race_jp = 0;
            cars_xbox();
            s_api->active(&s_mod, 0);
        }
        if (!s_link_told) {
            s_link_told = 1;
            s_api->log(&s_mod, "race start: system link, U.S. Tuned (JP handling is off in link"
                       " races)");
            s_api->toast(&s_mod, "JP handling is off in system link races");
        }
        return;
    }
    s_link_told = 0;
    if (!s_race_jp) {
        s_race_jp = 1;
        s_api->active(&s_mod, 1);
        s_api->log(&s_mod, "race start: JP handling");
    }
    if (s_race_jp) {
        uint32_t pl = player_of(c, user);
        int xc = (int)s_api->setting(&k_desc, SET_XBOX_CARS);

        if (xc < 0 || xc >= XC_N)
            xc = XC_XBOX;
        if (xc != s_xbox_cars || !s_xbox_cars_told)
            s_api->log(&s_mod, "race start: Xbox-only cars: %s", k_xbox_cars[xc]);
        s_xbox_cars = xc;
        s_xbox_cars_told = 1;
        cars_jp();
        /* player_status_init, which calls this, set the rpm the engine
         * gains a frame on the throttle while the clutch slips (0x154,
         * rpm_control's step) to 100 on the U.S. disc and the Xbox, 2 on
         * the JP disc: with 100 the engine runs ahead of the wheels and
         * shifts early, with 2 it stays on rpm_control_for_speed's rpm
         * (design D3, R8). The only value that routine sets differently.
         * The nine Xbox-only cars may keep the Xbox's 100 (xbox_step). */
        if (pl && !xbox_step(g(pl)))
            jp_wf(g(pl), JPX(0x154), 2.0f);
    }
}

/* Every other root: a car is driven this frame, so a JP race's car words
 * are in (back in after a pause). */
static void pre_root(struct xbox_mod_call *c, void *user)
{
    if (s_tel)
        count_call(c, user);
    s_ran = 1;
    if (s_race_jp && !s_swapped)
        cars_jp();
}

/* The host address of the root's player struct in a JP race, or NULL
 * (not a JP race, no player). The pre of every milestone 2 root. */
static uint8_t *jp_player(struct xbox_mod_call *c, void *user, uint32_t *va)
{
    const struct root *r = user;
    uint32_t pl;

    pre_root(c, user);
    if (!s_race_jp)
        return NULL;
    pl = player_of(c, r);
    if (va)
        *va = pl;
    return pl ? g(pl) : NULL;
}

/* An index out of range: the Xbox routine runs, one line a run per root. */
static void out_of_range(const struct root *r, uint32_t pl_va)
{
    static uint32_t logged;
    unsigned bit = (unsigned)(r - k_roots);

    if (logged & (1u << bit))
        return;
    logged |= 1u << bit;
    s_api->log(&s_mod, "%s: an index out of range (car 0x%08X): the Xbox routine kept", r->name,
               pl_va);
}

/* The car's car_info slot (its parts and settings, 0x74 bytes), or 0. */
static uint32_t car_info_of(const uint8_t *pl)
{
    int slot = (int8_t)pl[JPX(0x6E0)];

    return slot >= 0 && slot < PLAYERS ? VA_CAR_INFO + CAR_INFO_SIZE * (uint32_t)slot : 0;
}

/* One of the nine cars the JP disc lacks (design D9.1). Their
 * power and gearing were tuned for the Xbox drivetrain. JP's traction
 * control caps an axle's drive force at its grip x drive_friction_tbl (0.6
 * on the JP stock tyres) and keeps a tenth of the rest: the JP release's
 * cars stop at 280 PS, but these make 355 to 507 PS and hit the cap from
 * about 150 km/h. And JP's rpm on their gearing shifts them early into a
 * gear they cannot pull. So by default (XC_XBOX) they keep the Xbox's
 * driving_force_control (its traction control and engine brake, R4),
 * rpm_control_for_speed and rev_control (R8) and the free-rev step (0x154,
 * 100); SET_XBOX_CARS offers the other three drivetrains measured (D10,
 * "ITEM"). Their ids lie past the JP disc's table, unless the race's
 * +0x117 override puts every car on entry 30, a JP car. */
static int xbox_only_car(const uint8_t *pl)
{
    uint32_t info = car_info_of(pl), st_va = g32(VA_RACE_STATE_PTR);
    int16_t id;

    if (!info || (st_va && *g(st_va + 0x117u)))
        return 0;
    memcpy(&id, g(info + 0x1Au), sizeof id);
    return id >= 0 && (uint32_t)id >= CAR_IDS;
}

/* R4 stays the Xbox's: xbox and xbox_traction. */
static int xbox_traction(const uint8_t *pl)
{
    return (s_xbox_cars == XC_XBOX || s_xbox_cars == XC_TRACTION) && xbox_only_car(pl);
}

/* R8 stays the Xbox's: all but jp_engine. */
static int xbox_rpm(const uint8_t *pl)
{
    return s_xbox_cars != XC_JP_ENGINE && xbox_only_car(pl);
}

/* The free-rev step stays the Xbox's 100: xbox and xbox_engine. With
 * xbox_traction the Xbox's rpm runs under JP's 2, the drivetrain these
 * cars had before the tracker item with the Xbox's traction control. */
static int xbox_step(const uint8_t *pl)
{
    return (s_xbox_cars == XC_XBOX || s_xbox_cars == XC_ENGINE) && xbox_only_car(pl);
}

/* The car's *_status struct as rpm_control_for_speed takes it, or 0: the
 * Xbox's table, all 510 entries, so jp_engine runs JP's R8 on the nine's
 * own Xbox words. */
static uint32_t car_status_of(uint32_t info)
{
    uint32_t st_va = g32(VA_RACE_STATE_PTR);
    int16_t id;

    memcpy(&id, g(info + 0x1Au), sizeof id);
    if (st_va && *g(st_va + 0x117u))
        id = STATUS_OVERRIDE;
    if (id < 0 || (uint32_t)id >= XBOX_CAR_IDS)
        return 0;
    return g32(VA_CAR_STATUS_TBL + 4u * (uint32_t)id);
}

/* R5: JP's integrator. The Xbox keeps the yaw rate and the velocity per
 * second (euler_method), JP per frame; R5 turns them into JP's units,
 * runs, and turns them and its accelerations (per frame per frame, so
 * x 3600) back for the Xbox code that reads them (car_slip_effect,
 * cpu_expect, the hit checks; design D6). Then the Xbox's set_car_matrix,
 * which turns the car by the yaw rate / 60 and moves it by the velocity /
 * 60: JP's per-frame values, as JP's set_car_matrix does. Its wall hits
 * are the Xbox's, which scrub 0.5 of the impact where JP scrubs 0.2. */
static void pre_car_moment(struct xbox_mod_call *c, void *user)
{
    static const uint32_t k_vel[4] = { JPX(0x23C), JPX(0x280), JPX(0x284), JPX(0x288) };
    static const uint32_t k_acc[5] = { JPX(0x240), JPX(0x244), JPX(0x28C), JPX(0x290),
                                       JPX(0x294) };
    struct xbox_guest_args a;
    uint32_t va;
    uint8_t *pl = jp_player(c, user, &va);
    int i;

    if (!pl)
        return;
    if (!jp_moment_ok(pl)) {
        out_of_range(user, va);
        return;
    }
    for (i = 0; i < 4; i++)
        jp_wf(pl, k_vel[i], jp_rf(pl, k_vel[i]) / 60.0f);
    jp_car_moment(pl, &jp_bundled);
    for (i = 0; i < 4; i++)
        jp_wf(pl, k_vel[i], jp_rf(pl, k_vel[i]) * 60.0f);
    for (i = 0; i < 5; i++)
        jp_wf(pl, k_acc[i], jp_rf(pl, k_acc[i]) * 3600.0f);
    pl = NULL;  /* no host pointer across a guest call */
    memset(&a, 0, sizeof a);
    a.eax = va;
    if (!s_api->guest_call(VA_SET_CAR_MATRIX, &a, NULL))
        return; /* logged by the call; the car stays where it was this frame */
    c->skip = 1;
}

/* R4: the engine brake JP's get_driving_force_from_rpm had, then JP's
 * traction_control for both axles; the Xbox's for the nine (xbox_traction). */
static void pre_driving_force(struct xbox_mod_call *c, void *user)
{
    uint32_t va;
    uint8_t *pl = jp_player(c, user, &va);

    if (!pl || xbox_traction(pl))
        return;
    jp_engine_brake(pl);
    if (!jp_traction_ok(pl)) {
        out_of_range(user, va);
        return;
    }
    jp_driving_force(pl, &jp_bundled);
    c->skip = 1;
}

/* R2: JP's pad factors by the car's pad grades, then the brake force. */
static void pre_add_brake_friction(struct xbox_mod_call *c, void *user)
{
    uint32_t va, info;
    uint8_t *pl = jp_player(c, user, &va);

    if (!pl)
        return;
    info = car_info_of(pl);
    if (!info || !jp_brake_pads(pl, &jp_bundled, *g(info + 0x11u), *g(info + 0x12u))) {
        out_of_range(user, va);
        return;
    }
    jp_add_brake_friction(pl);
    c->skip = 1;
}

/* R7: the Xbox's brake_func ran; JP's brake force over its result. */
static void post_brake_func(struct xbox_mod_call *c, void *user)
{
    const struct root *r = user;
    uint32_t va;

    if (!s_race_jp || !(va = player_of(c, r)))
        return;
    jp_brake_after(g(va));
}

/* R1: the Xbox's resistance_control ran; JP's gradient scale, and JP's
 * surfaces' rolling resistance on JP's courses (the four U.S.-only ones
 * keep the Xbox's, as for the grip: design D7). */
static void post_resistance(struct xbox_mod_call *c, void *user)
{
    const struct root *r = user;
    uint32_t va, st_va;
    uint8_t *pl;
    int stage, ax;

    if (!s_race_jp || !(va = player_of(c, r)))
        return;
    pl = g(va);
    jp_gradient_after(pl);
    st_va = g32(VA_RACE_STATE_PTR);
    if (!st_va || !s_surf_ready)
        return;
    stage = (int8_t)*g(st_va + 0xC2u);
    if (stage < 0 || stage >= JP_STAGES || s_surf[stage].us)
        return;
    for (ax = 0; ax < 2; ax++)
        if (!jp_rolling_friction(pl, ax, jp_bundled.stage[stage].roll, s_surf[stage].n))
            out_of_range(r, va);
}

/* R8: turbo_control2 and muff_control, which JP's engine_parts_eff_func
 * does not run for the computer's cars. */
static void pre_engine_tail(struct xbox_mod_call *c, void *user)
{
    uint8_t *pl = jp_player(c, user, NULL);

    if (pl && !jp_engine_tail_runs(pl))
        c->skip = 1;
}

/* R8: engine_eff_control, JP's (and not for the computer's cars). */
static void pre_engine_eff(struct xbox_mod_call *c, void *user)
{
    uint32_t va, info;
    uint8_t *pl = jp_player(c, user, &va);

    if (!pl)
        return;
    if (!jp_engine_tail_runs(pl)) {
        c->skip = 1;
        return;
    }
    info = car_info_of(pl);
    if (!info || !jp_engine_eff(pl, &jp_bundled, *g(info + 0x19u), *g(info + 0x18u))) {
        out_of_range(user, va);
        return;
    }
    c->skip = 1;
}

/* R8: rpm_control_for_speed and its rev_control, JP's; the Xbox's for the
 * nine (xbox_rpm). */
static void pre_rpm_for_speed(struct xbox_mod_call *c, void *user)
{
    struct jp_rpm_car car;
    uint32_t va, info, st;
    unsigned gear, fe;
    uint8_t *pl = jp_player(c, user, &va);

    if (!pl || xbox_rpm(pl))
        return;
    info = car_info_of(pl);
    st = info ? car_status_of(info) : 0;
    gear = pl[JPX(0x120)];
    fe = info ? *g(info + 0x1Cu) : FINAL_GEAR_EFFS;
    if (!st || gear >= JP_GEARS || fe >= FINAL_GEAR_EFFS) {
        out_of_range(user, va);
        return;
    }
    car.ratio = gf(st + 0x18Cu + 4u * gear);
    car.final = gf(st + 0x1ACu);
    car.limit = gf(st + 0x184u);
    car.release = gf(st + 0x188u);
    car.eff = gf(VA_FINAL_GEAR_EFF + 4u * fe);
    jp_rpm_for_speed(pl, &car);
    c->skip = 1;
}

/* R10: JP's get_weight_move (the transfer clamped at 0.1 of the weight,
 * the U.S. 0.2, and the computer's cars' weight moved too), then the
 * Xbox's get_car_pitch and get_car_roll as the Xbox routine calls them.
 * get_car_pitch takes the player in esi, which a guest call leaves as the
 * hook found it: the callers' esi, the player (checked). */
static void pre_weight_move(struct xbox_mod_call *c, void *user)
{
    struct xbox_guest_args a;
    uint32_t va, info, arg, pitch = 0;
    float acc;
    unsigned damper;
    uint8_t *pl = jp_player(c, user, &va);

    if (!pl)
        return;
    info = car_info_of(pl);
    damper = info ? *g(info + 0x13u) : JP_DAMPERS;
    if (c->in_esi != va || damper >= JP_DAMPERS) {
        out_of_range(user, va);
        return;
    }
    acc = gf(c->esp + 8u);
    jp_weight_move(pl, &jp_bundled, acc, damper);
    memcpy(&arg, pl + JPX(0x20C), sizeof arg);
    pl = NULL;  /* no host pointer across a guest call */
    memset(&a, 0, sizeof a);
    a.stack = &arg;
    a.n_stack = 1;
    if (s_api->guest_call(VA_GET_CAR_PITCH, &a, &pitch))
        memcpy(g(va + JPX(0x6C)), &pitch, sizeof pitch);
    a.stack = &va;
    s_api->guest_call(VA_GET_CAR_ROLL, &a, NULL);
    /* The loads are JP's either way; a failed call (logged) leaves this
     * frame's pitch or roll as they were. */
    c->skip = 1;
}

/* The Xbox's controller for JP's steering_func (jp_steer_decode): the
 * player's pad, its port's raw stick, and whether its slot holds a wheel.
 * The stick takes the player's response, the PS2's by default (JP mode
 * only runs this). */
static void steer_input(uint32_t pl_va, struct jp_steer_in *in, int *wheel)
{
    int slot = (int8_t)*g(pl_va + JPX(0x6E0));
    uint32_t pad = g32(pl_va + JPX(0x6C4));
    struct jp_xbox_pad p;
    uint16_t dev = 0;

    memset(in, 0, sizeof in[0]);
    if (slot >= 0 && slot < PLAYERS)
        memcpy(&dev, g(VA_PADS + PAD_SIZE * (uint32_t)slot + 2u), sizeof dev);
    *wheel = dev == JP_XBOX_WHEEL;
    if (!pad)
        return;
    memcpy(&p.dev, g(pad + 2u), sizeof p.dev);
    p.buttons = g32(pad + 8u);
    memcpy(&p.wheel, g(pad + 0x30u), sizeof p.wheel);
    memcpy(&p.y, g(pad + 0x32u), sizeof p.y);
    memcpy(&p.mag, g(pad + 0x34u), sizeof p.mag);
    p.angle = gf(pad + 0x38u);
    p.raw_x = 0;
    p.raw_y = 0;
    p.has_raw = 0;
    if (slot >= 0 && slot < PLAYERS) {
        uint8_t port = *g(VA_SLOT_PORT + (uint32_t)slot);
        if (port < PORTS) {
            memcpy(&p.raw_x, g(VA_XINPUT_COPY + XINPUT_COPY_SIZE * port + XINPUT_THUMB_LX),
                   sizeof p.raw_x);
            memcpy(&p.raw_y, g(VA_XINPUT_COPY + XINPUT_COPY_SIZE * port + XINPUT_THUMB_LY),
                   sizeof p.raw_y);
            p.has_raw = 1;
        }
    }
    jp_steer_decode(&p, *wheel, gf(VA_STICK_FULL), &s_stick, in);
}

/* R6: JP's steering_func for the player's car. The computer's cars keep
 * the Xbox's, which turns only their drawn wheels (0x4BC); JP's returns at
 * once for them, as their drivers set the angle. JP draws the front wheels
 * at the angle while the car moves and at 0x4BC at rest; the Xbox draws
 * 0x4BC always, which JP sets to the last frame's angle while moving, so
 * they turn a frame late. */
static void pre_steering(struct xbox_mod_call *c, void *user)
{
    struct xbox_guest_args a;
    struct jp_steer_in in;
    const uint32_t one = 1;
    const float *shake;
    uint32_t va, st_va, rnd = 0;
    uint8_t *pl = jp_player(c, user, &va);
    float vz, max, sat = 0.0f;
    int stage, wheel, i;

    if (!pl || jp_steer_cpu(pl))
        return;
    st_va = g32(VA_RACE_STATE_PTR);
    stage = st_va ? (int8_t)*g(st_va + 0xC2u) : -1;
    if (stage < 0 || stage >= JP_STAGES || !s_surf_ready ||
        !jp_steer_ok(pl, s_surf[stage].n)) {
        out_of_range(user, va);
        return;
    }
    shake = s_surf[stage].us ? s_shake_us[stage] : jp_bundled.stage[stage].shake;
    steer_input(va, &in, &wheel);
    /* steering_effect_func's draw, where the Xbox's would make it: one a
     * frame per player car, so the game's random sequence is the stock
     * one. No host pointer across the call. */
    pl = NULL;
    memset(&a, 0, sizeof a);
    a.stack = &one;
    a.n_stack = 1;
    if (!s_api->guest_call(VA_RAN_SUU, &a, &rnd))
        return; /* logged by the call; the Xbox's routine runs */
    pl = g(va);
    vz = jp_rf(pl, JPX(0x288)) / 60.0f; /* per second on the Xbox (design D6) */
    max = jp_steering(pl, &jp_bundled, vz, &in, wheel, (uint16_t)rnd, shake, &sat);
    jp_wf(pl, XB_STEER_LOCK, max);
    for (i = 0; i < PLAYERS; i++)
        if (g32(VA_PLAYER_WORK + 4u * i) == va) {
            s_sat[i] = sat;
            s_tilt[i] = in.tilt;
            s_tilt_src[i] = in.from_raw ? 'r' : 'x';
        }
    c->skip = 1;
}

static void post_friction_circle(struct xbox_mod_call *c, void *user)
{
    uint32_t pl_va, st_va;
    uint8_t *pl;
    int stage;
    float us0 = 0, us1 = 0;

    (void)user;
    if (!s_race_jp)
        return;
    pl_va = g32(c->esp + 4u);
    st_va = g32(VA_RACE_STATE_PTR);
    if (!pl_va || !st_va)
        return;
    pl = g(pl_va);
    stage = (int8_t)*g(st_va + 0xC2u);
    if (stage < 0 || stage >= JP_STAGES ||
        !jp_friction_ok(pl, stage, &s_surf[stage])) {
        if (s_skipped++ == 0)
            s_api->log(&s_mod, "an index out of range (course %d, car 0x%08X): the Xbox grip kept",
                       stage, pl_va);
        return;
    }
    if (s_tel) {
        memcpy(&us0, pl + 0x1ACu, sizeof us0);
        memcpy(&us1, pl + 0x1B0u, sizeof us1);
    }
    jp_friction_circle(pl, stage, &jp_bundled, &s_surf[stage]);
    if (s_tel && s_frame % 30u == 0u) {
        float jp0, jp1, lf, lr;
        memcpy(&jp0, pl + 0x1ACu, sizeof jp0);
        memcpy(&jp1, pl + 0x1B0u, sizeof jp1);
        memcpy(&lf, pl + 0x16Cu, sizeof lf);
        memcpy(&lr, pl + 0x170u, sizeof lr);
        uint32_t m[4];
        memcpy(&m[0], pl + JPX(0x604), 4);
        memcpy(&m[1], pl + JPX(0x61C), 4);
        memcpy(&m[2], pl + JPX(0x634), 4);
        memcpy(&m[3], pl + JPX(0x64C), 4);
        fprintf(stderr, "[JP_TEL] frame=%u car=0x%08X course=%d grade=%u load=%.1f/%.1f"
                " floor=%u,%u,%u,%u rows=%s us=%.2f/%.2f jp=%.2f/%.2f\n", s_frame, pl_va,
                stage, pl[0x5F1u], lf, lr, m[0], m[1], m[2], m[3],
                s_surf[stage].us ? "xbox" : "jp", us0, us1, jp0, jp1);
    }
}

/* The stick's settings into s_stick, with one line when what the decode
 * reads changes (the settings' own [MOD] lines give the values). */
static void stick_settings(void)
{
    struct jp_stick st;
    int i = (int)s_api->setting(&k_desc, SET_STICK);

    if (i < 0 || i > 2)
        i = 0;
    jp_stick_set(&st, k_stick_curve[i], s_api->setting(&k_desc, SET_STICK_DEAD),
                 s_api->setting(&k_desc, SET_STICK_CURVE),
                 s_api->setting(&k_desc, SET_STICK_LOCK));
    if (memcmp(&st, &s_stick, sizeof st))
        s_api->log(&s_mod, "stick: %s, steers past a tilt of %d, full lock from %d, curve %.1f",
                   k_stick[i], st.dead, st.lock, (double)st.expo);
    s_stick = st;
}

static void on_setting(uint32_t idx, double value, void *user)
{
    (void)value;
    (void)user;
    if (idx != SET_ENABLE)
        stick_settings();
}

/* ---- "Auto Modellista: International" (design D13, task 7) ----
 *
 * While the mod is on: the title logo's tiles drawn by jp_brand_tile, the
 * title call cut by jp_brand_adx_read, and the window's (and the menu
 * header's) name. The toolkit gates the first two on the mod's state; the
 * name follows s_brand from the guest's frame, as main.c names the window
 * after the inits. */
#define BRAND_NAME "Auto Modellista: International"
#define STOCK_NAME "Auto Modellista"
static int s_brand;                     /* the mod on: the name wanted */
static int s_brand_named = -1;          /* the name last set */
static int s_brand_api;                 /* the toolkit has mod API v13 */

#if XBOX_MOD_API_VERSION >= 13u
static uint32_t s_brand_px[(256u * JP_BRAND_MAX_SCALE) * (256u * JP_BRAND_MAX_SCALE)];
static struct jp_brand_adx s_adx;
static int s_adx_said;                  /* the header's verdict, logged once */

/* The render thread, one texture at a time. */
static int brand_image(const struct xbox_mod_texture *src, unsigned scale,
                       struct xbox_mod_image *out, void *user)
{
    int t = jp_brand_tile_of(src->hash);
    (void)user;
    if (!__atomic_load_n(&s_brand_api, __ATOMIC_ACQUIRE))
        return 0;
    if (scale > JP_BRAND_MAX_SCALE)
        scale = JP_BRAND_MAX_SCALE;
    if (scale < 1)
        scale = 1;
    if (t < 0 || !jp_brand_tile(t, src->texels, src->width, src->height, scale, s_brand_px))
        return 0;
    out->width = src->width * scale;
    out->height = src->height * scale;
    out->texels = s_brand_px;
    return 1;
}

/* afs00.afs's reads, on the thread that reads it (the game streams from
 * one). */
static void brand_read(uint64_t off, uint8_t *buf, uint32_t len, void *user)
{
    (void)user;
    jp_brand_adx_read(&s_adx, off, buf, len);
}

/* The branding is never worth the handling: whatever the toolkit says,
 * the mod runs. A toolkit before v13, or one that refuses an entry (its
 * slots full), keeps the U.S. logo and call with one line, as the stock
 * title is, and the handling, records and stick settings work on. */
static void brand_init(const struct xbox_mod_api *api)
{
    if (api->version < 13u || api->size < offsetof(struct xbox_mod_api, file_read)
                                          + sizeof api->file_read) {
        api->log(&s_mod, "the toolkit has mod API %u: the International title needs 13,"
                 " so the logo and the title call stay U.S. Tuned", api->version);
        return;
    }
    /* brand_image answers nothing until both are in, so a refused
     * file_read leaves no half-branded title behind the image already
     * registered (an entry cannot be taken back). */
    if (!api->host_image(&s_mod, jp_brand_tile_hash, JP_BRAND_TILES, brand_image, NULL) ||
        !api->file_read(&s_mod, "afs00.afs", brand_read, NULL)) {
        api->log(&s_mod, "the toolkit refused the title's image or file read (its slots"
                 " full?): the logo and the title call stay U.S. Tuned");
        return;
    }
    __atomic_store_n(&s_brand_api, 1, __ATOMIC_RELEASE);
}
#else
static void brand_init(const struct xbox_mod_api *api)
{
    api->log(&s_mod, "built with mod API %u: the International title needs 13, so the"
             " logo and the title call stay U.S. Tuned", (unsigned)XBOX_MOD_API_VERSION);
}
#endif

static void brand_frame(void)
{
    if (s_brand != s_brand_named) {
        s_brand_named = s_brand;
        xbox_HostWindowSetTitle(s_brand ? BRAND_NAME : STOCK_NAME);
    }
#if XBOX_MOD_API_VERSION >= 13u
    if (s_brand_api && !s_adx_said && __atomic_load_n(&s_adx.said, __ATOMIC_ACQUIRE)) {
        s_adx_said = 1;
        if (s_adx.mismatch)
            s_api->log(&s_mod, "the title call at afs00.afs 0x%08X is not the clip the cut"
                       " was made for: it is left whole", JP_BRAND_ADX_AT);
        else
            s_api->log(&s_mod, "the title call: \"U.S. tuned\" cut");
    }
#endif
}

/* The Mods page's switch. Off: the hooks stop now, so the stock routines
 * run; the mode is dropped, and on again waits for the next race start. */
static void on_enable(int on, void *user)
{
    (void)user;
    s_check_want = on;
    s_brand = on;
    if (on) {
        check_elf();
        /* Before the game has its rankings (the mod on from the start),
         * ranking_default or the load puts the JP set in. */
        if (g32(VA_RANKING_DEFAULTS) && *g(VA_RANKING_WORK))
            records_jp();
        return;
    }
    cars_xbox();
    parts_us();
    records_us();
    memset(s_sat, 0, sizeof s_sat);
    memset(s_tilt, 0xFF, sizeof s_tilt);
    if (s_race_jp) {
        s_race_jp = 0;
        s_api->active(&s_mod, 0);
    }
}

static int init(const struct xbox_mod_api *api)
{
    int i;

    if (api->version < 12u || api->size < offsetof(struct xbox_mod_api, status) + sizeof api->status)
        return 1;
    s_api = api;
    s_tel = recomp_env_on(RENV_AM_JP_TEL);
    if (!api->cfg_bind_env("mods.jp_handling.elf", RENV_AM_JP_ELF))
        return 1;
    if (!api->on_frame(count_frame, NULL))
        return 1;
    for (i = 0; i < ROOTS; i++) {
        const struct root *r = &k_roots[i];
        xbox_mod_hook_fn pre = pre_root;
        xbox_mod_hook_fn post = NULL;
        uint32_t flags = XBOX_MOD_HOOK_MAY_SKIP;
        switch (r->va) {
        case VA_SET_CAR_BASE_DATA:   pre = pre_race_start; flags = 0; break;
        case VA_GET_FRICTION_CIRCLE: post = post_friction_circle; flags = 0; break;
        case VA_RESISTANCE_CONTROL:  post = post_resistance; flags = 0; break;
        case VA_BRAKE_FUNC:          post = post_brake_func; flags = 0; break;
        case VA_CAR_MOMENT_FUNC:     pre = pre_car_moment; break;
        case VA_DRIVING_FORCE:       pre = pre_driving_force; break;
        case VA_ADD_BRAKE_FRICTION:  pre = pre_add_brake_friction; break;
        case VA_RPM_FOR_SPEED:       pre = pre_rpm_for_speed; break;
        case VA_TURBO_CONTROL2:
        case VA_MUFF_CONTROL:        pre = pre_engine_tail; break;
        case VA_ENGINE_EFF_CONTROL:  pre = pre_engine_eff; break;
        case VA_STEERING_FUNC:       pre = pre_steering; break;
        case VA_GET_WEIGHT_MOVE:     pre = pre_weight_move; break;
        default:                     flags = 0; break;
        }
        if (!api->hook(r->va, pre, post, flags, (void *)(uintptr_t)r))
            return 1;
    }
    /* Not a root: the car select's stock parts (task 3.4). */
    if (!api->hook(VA_PARTS_DATA_SUB, NULL, post_parts_stock, 0, NULL))
        return 1;
    /* Nor these: the JP records (task 5.2). */
    if (!api->hook(VA_RANKING_DEFAULT, NULL, post_records_in, 0, NULL) ||
        !api->hook(VA_GAME_LOAD_SET, NULL, post_records_in, 0, NULL) ||
        !api->hook(VA_GAME_SAVE_SET, pre_records_save, post_records_save, 0, NULL))
        return 1;
    api->on_enable(on_enable, NULL);
    stick_settings();
    if (!api->on_setting(&k_desc, on_setting, NULL))
        return 1;
    if (!api->menu_add(&k_elf_item))
        return 1;
    /* Design D7: check the player's ELF, if any, as soon as the paths are
     * up when the mod is on (here, or at the first frame), so a difference
     * is in the log from the start. */
    s_check_want = api->setting(&k_desc, SET_ENABLE) != 0.0;
    s_brand = s_check_want;
    brand_init(api);
    if (s_check_want)
        check_elf();
    api->active(&s_mod, 0);
    return 0;
}

/* needs: the roots' hooks. */
static const struct xbox_mod s_mod = {
    "jp_handling", init, NULL, &k_desc, XBOX_MOD_NEED_HOOK, NULL
};

const void *jp_mod(void)
{
    return &s_mod;
}

int jp_mod_race_jp(void)
{
    return s_race_jp;
}
#else /* no mod API v12: stock */
const void *jp_mod(void)
{
    return NULL;
}

int jp_mod_race_jp(void)
{
    return 0;
}
#endif
