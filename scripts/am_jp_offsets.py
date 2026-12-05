#!/usr/bin/env python3
"""Make src/jp_handling/jp_player_map.h: the JP player struct's offsets as
the Xbox build's (openspec change am-jp-handling, design D6).

The Xbox player struct is the U.S. Tuned one, and the JP build's differs:
fields were added and moved between the two releases. Both PS2 ELFs keep
their symbol tables, so each physics routine of the JP build can be lined
up with the same routine of the U.S. build. Where the instructions agree
but for their immediates, a load or store in JP pairs its offset with the
U.S. one at the same place. Each JP offset takes the U.S. offset most of
its pairs name. A few offsets no unchanged routine touches are set by hand
in OVERRIDES, each with the routine that shows it.

The header holds offsets only, no game data. Only a developer runs this,
with the JP ELF (SLPM_651.24) and the U.S. one (SLUS_206.42) from their
own discs:

  uv run python scripts/am_jp_offsets.py JP_ELF US_ELF [--out PATH]

Standard library only.
"""

import argparse
import collections
import difflib
import hashlib
import os
import struct
import sys

JP_SHA256 = "2b28c6119ef39f0f7affa7288a22d4b44a6b7729195fd719af37de6a2cfef011"
US_SHA256 = "62d6380687050d425b0e3d5e58a2c54ec23909ef9ed8be816428edc7d1036c80"

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "..", "src", "jp_handling", "jp_player_map.h")

# The routines that take the player struct (car, tyre, engine, effects),
# by their symbol names in both ELFs.
# fmt: off
ROUTINES = (
    "player", "player_init", "set_player_pos", "player_status_init", "set_parts_effect",
    "set_def_weight", "set_player_tire_ofst", "set_car_base_data", "player_wait", "player_move",
    "player_replay", "player_ghost", "player_gallery", "player_meeting",
    "set_player_replay_status", "set_switch", "get_player_ground_type", "get_wheal_base",
    "get_brake_ratio", "get_brake_id_lev", "get_dumper_ratio", "get_dumper_id_lev",
    "get_gear_ratio", "get_gear_id_lev", "get_engine_eff_param2", "get_tune_torque",
    "get_tune_ps", "get_torque_from_rpm_data", "get_tune_after_torque", "get_tune_car_weight",
    "get_tune_haiki", "get_player_status", "conv_custom_to_info", "get_pl_degree",
    "get_ground_eff_type", "all_player_process_before_draw", "set_player_prio",
    "judge_player_lod", "car_trans", "go_to_trans_car_model", "near_car_trans_pre",
    "near_car_trans_first", "near_car_trans", "sticker_base_trans", "base_trans_reset",
    "brake_fade_trans", "mid_car_trans", "far_car_trans", "get_tire_mat", "get_tire_data",
    "tire_trans", "high_tire_trans", "mid_tire_trans", "low_tire_trans", "winker_trans",
    "brake_trans", "disp_roll_bar", "disp_back_lamp", "car_foot_work", "car_muff_move",
    "car_foot_work_move", "car_replay_foot_work", "disp_shadow", "set_shadow_matrix",
    "disp_wall_light", "disp_wall_light2", "disp_wall_light5", "calc_light_matrix3",
    "draw_window_filter", "draw_car_light", "car_fade_control", "net_trans_func",
    "car_camera_hit_ck", "own_invert", "init_player_matrix", "set_player_matrix", "car_move",
    "gear_change_func", "gear_change_up", "gear_change_down", "gear_auto_change",
    "gear_rpm_change", "steering_func", "steering_effect_func", "get_max_steer_deg",
    "get_weight_move", "get_car_pitch", "get_car_roll", "get_koubai_weight",
    "get_friction_circle", "friction_circle_control", "get_all_tire_ground_type",
    "get_tire_ground_type", "side_brake_control", "accel_function", "rpm_control", "rpm_control2",
    "clutch_control", "accel", "resistance_control", "get_driving_force_from_rpm",
    "get_torque_from_rpm", "engine_parts_eff_func", "turbo_control", "turbo_control2",
    "muff_control", "engine_eff_control", "get_engine_eff_param",
    "driving_force_from_rpm_for_replay", "driving_force_control", "traction_control",
    "get_tire_slip", "gradient_resistance", "get_rolling_friction", "get_air_friction",
    "srip_stream_ck", "srip_stream_ck2", "get_acc_friction", "rpm_control_for_speed",
    "brake_func", "net_brake_func", "add_brake_friction", "get_player_speed", "tire_roll",
    "global_tire_roll", "suspension_control", "get_suspension_friction", "test_ground_check",
    "ground_hit_adjust", "ground_hit_adjust_for_camera", "set_ground_efect_y", "get_tire_hit_pos",
    "get_turn_deg", "wall_hit_adjust2", "car_wall_reflec", "car_refrect_func", "wall_reflection",
    "vs_car_hit_reflection", "play_car_se", "tire_squeal_control", "tire_squeal_se_func",
    "wheel_spin_se_func", "tire_eff_se_func", "car_hit_sound", "ground_sound_control",
    "horne_control", "winker_control", "back_lamp_control", "player_effect_control",
    "power_band_request", "back_fire_request_shift_down", "back_fire_request_rpm",
    "ground_effect_request", "ground_effect_request2", "car_slip_effect", "wheel_spin_effect",
    "brake_effect_control", "brake_fade_control", "player_vibration_control",
    "wall_hit_vibration", "ground_hit_vibration", "rpm_vibration", "car_hit_vibration",
    "gt_force_control", "rev_control", "replay_get_ground_type", "kind_gear_change",
    "car_moment_func", "get_car_slip_rad", "race_atan2", "get_slip_deg_func",
    "get_side_force_func", "get_side_force_func_for_replay", "get_cornering_force_func",
    "motion_dynamics_func", "euler_method", "get_alpha_vec", "set_car_matrix",
    "up_inertia_moment", "set_player_net_status0", "car_move_net1", "net_expect2",
    "tire_hokan_func", "cpu_gear_chg_up", "cpu_gear_chg_down", "player_hit_init",
    "player_hit_check2", "sat_control", "set_angle_alpha_to_angle_speed",
    "set_x_alpha_to_speed_x", "em_stearing_func", "em_acc_limit",
)
# fmt: on

# Pairs below this similarity of the whole routine are not used: a
# rewritten routine lines up by chance.
MIN_RATIO = 0.8

# The MIPS loads and stores whose immediate is a field offset: lb lh lw lbu
# lhu lwu sb sh sw lwc1 swc1 ld sd lq sq.
MEMOPS = {0x20, 0x21, 0x23, 0x24, 0x25, 0x27, 0x28, 0x29, 0x2B, 0x31, 0x39, 0x37, 0x3F, 0x1E, 0x1F}
# A JP offset whose majority holds less than this share of its pairs is
# marked ambiguous: a port may not use it without an override.
MIN_SHARE = 0.75
# Stack and global pointer bases name no struct field.
SKIP_BASES = {28, 29}

# JP offset: (Xbox offset, why). Fields no unchanged routine reads.
OVERRIDES = {
    # friction_circle_control: the factor both builds apply when byte
    # 0x6E1 (Xbox 0x6F1) or 0x70A (0x71A) is set, loaded from 0x7EC in JP
    # and 0x89C in the U.S. routine at the same place (+0xB0, the range
    # rule of 0x7F0 and up).
    0x7EC: (0x89C, "friction_circle_control, the same load"),
    # friction_circle_control: the x1.3 test, the same byte in both builds
    # (player_ghost's 0xF4 vote is another struct's).
    0x144: (0x144, "friction_circle_control, the same test"),
    # Milestone 2's fields that no unchanged routine reads, each paired by
    # the U.S. routine that does the same with it (task 3.2, 3.3):
    # set_parts_effect stores the brake pads' factors at the same offsets
    # in both builds, from the same car_info bytes, and the U.S.
    # add_brake_friction reads them there.
    0x160: (0x160, "set_parts_effect, the same store"),
    0x4A4: (0x4A4, "set_parts_effect, the same store"),
    # engine_parts_eff_func: the CPU cars' engine factor, 0x7F0 in JP and
    # 0x8A0 in the U.S. routine at the same place (the +0xB0 range rule).
    0x7F0: (0x8A0, "engine_parts_eff_func, the same load"),
    # get_rolling_friction stores and get_cornering_force_func reads the
    # rolling resistance at the same offsets in both builds.
    0x19C: (0x19C, "get_rolling_friction, the same store"),
    0x1A0: (0x1A0, "get_rolling_friction, the same store"),
    # get_cornering_force_func: the front's longitudinal part, beside the
    # rear's 0x1C8 (cpu_expect and euler_method read both in the U.S.).
    0x1CC: (0x1CC, "get_cornering_force_func, the same store"),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_elf(path):
    """The function symbols' instruction words: {name: [word, ...]}."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"\x7fELF" or d[4] != 1 or d[5] != 1:
        raise ValueError("%s: not a 32-bit little-endian ELF" % path)
    shoff = struct.unpack_from("<I", d, 0x20)[0]
    shnum, shstrndx = struct.unpack_from("<HH", d, 0x30)
    sh = [struct.unpack_from("<10I", d, shoff + 40 * i) for i in range(shnum)]
    symtab = next((s for s in sh if s[1] == 2), None)
    if symtab is None:
        raise ValueError("%s: no symbol table" % path)
    strtab = sh[symtab[6]]

    def cstr(off):
        return d[off : d.index(b"\0", off)].decode("latin-1")

    out = {}
    for i in range(symtab[5] // 16):
        name, value, size, info, _other, shndx = struct.unpack_from(
            "<IIIBBH", d, symtab[4] + 16 * i
        )
        if info & 0xF != 2 or not size or shndx >= shnum:
            continue
        sec = sh[shndx]
        if not (sec[3] <= value and value + size <= sec[3] + sec[5]):
            continue
        o = sec[4] + value - sec[3]
        out[cstr(strtab[4] + name)] = list(struct.unpack_from("<%dI" % (size // 4), d, o))
    return out


def shape(w):
    """The word with a load or store's immediate masked (the alignment
    key); other words are kept whole."""
    return w & 0xFFFF0000 if (w >> 26) in MEMOPS else w


def field(w):
    """(offset, base register) of a load or store off a struct base, or None."""
    if (w >> 26) not in MEMOPS or (w >> 21) & 31 in SKIP_BASES:
        return None
    off = w & 0xFFFF
    return (off - 0x10000 if off & 0x8000 else off), (w >> 21) & 31


def pair_offsets(jp, us, routines=ROUTINES):
    pairs = collections.defaultdict(collections.Counter)
    for name in routines:
        if name not in jp or name not in us:
            continue
        a = [shape(w) for w in jp[name]]
        b = [shape(w) for w in us[name]]
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        if sm.ratio() < MIN_RATIO:
            continue
        for tag, i1, i2, j1, _j2 in sm.get_opcodes():
            if tag != "equal":
                continue
            for k in range(i2 - i1):
                fj = field(jp[name][i1 + k])
                fu = field(us[name][j1 + k])
                if fj and fu and fj[0] >= 0 and fu[0] >= 0:
                    pairs[fj[0]][fu[0]] += 1
    return pairs


def make_map(pairs):
    """{jp: (xbox, votes, total, why)}: each JP offset's majority U.S.
    offset; the Xbox struct is the U.S. one (design D1)."""
    m = {}
    for jo, c in pairs.items():
        xo, n = c.most_common(1)[0]
        m[jo] = (xo, n, sum(c.values()), "")
    for jo, (xo, why) in OVERRIDES.items():
        m[jo] = (xo, 0, 0, why)
    return m


def render(m):
    lines = [
        "/*",
        " * jp_player_map.h - the JP player struct's offsets as the Xbox build's",
        " * (openspec change am-jp-handling, design D6). Generated by",
        " * scripts/am_jp_offsets.py from the two PS2 ELFs; do not edit.",
        " *",
        " * JPX(0x5E1) is the Xbox offset of the field JP reads at 0x5E1. A port",
        " * names every field by its JP offset through JPX, so a field the map",
        " * lacks does not compile. Votes: how many aligned loads and stores",
        " * paired the two offsets, of all that named the JP one.",
        " */",
        "#ifndef JP_PLAYER_MAP_H",
        "#define JP_PLAYER_MAP_H",
        "",
        "#define JPX(jp_off) JPX_##jp_off",
        "",
    ]
    for jo in sorted(m):
        xo, n, t, why = m[jo]
        note = why if why else "%d/%d" % (n, t)
        if not why and n < MIN_SHARE * t:
            note += " ambiguous"
        lines.append("#define JPX_0x%X 0x%Xu /* %s */" % (jo, xo, note))
    lines += ["", "#endif", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("jp_elf")
    ap.add_argument("us_elf")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--any-elf", action="store_true", help="skip the sha256 checks (the tests)")
    a = ap.parse_args(argv)
    if not a.any_elf:
        for path, want in ((a.jp_elf, JP_SHA256), (a.us_elf, US_SHA256)):
            got = sha256(path)
            if got != want:
                print("%s: sha256 %s, not %s" % (path, got, want), file=sys.stderr)
                return 1
    m = make_map(pair_offsets(read_elf(a.jp_elf), read_elf(a.us_elf)))
    with open(a.out, "w", newline="\n") as f:
        f.write(render(m))
    print("%s: %d offsets" % (a.out, len(m)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
