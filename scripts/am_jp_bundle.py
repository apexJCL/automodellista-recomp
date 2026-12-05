#!/usr/bin/env python3
"""Make src/jp_handling/jp_bundle.c: the JP release's handling tables the
jp_handling mod runs on, bundled so a player needs only the Xbox game
(openspec change am-jp-handling, design D7, task 5.5).

What it bundles is struct jp_tables (src/jp_handling/jp_tables.h), whole:
the global tables the ports read (the tyre grip and stage adjust, the
surfaces' rows, the side force, the traction and brake tables, the engine
grades, the steering lock, the SAT, the weight transfer's scale) and the
per-car words jp_car_fields.h lists (task 2.3), read from SLPM_651.24 by
symbol, as src/jp_handling/jp_tables.c reads them. Nothing else of the JP
disc: no code, models, textures or audio. This is the user's exception to
the never-publish-game-data rule for this mod's tuning data only
(2026-12-03).

The output is a C source with one const struct, its header naming the
file it came from and its sha256; the same ELF gives the same bytes.

  uv run python scripts/am_jp_bundle.py SLPM_651.24          # write it
  uv run python scripts/am_jp_bundle.py SLPM_651.24 --check  # compare

--check makes the source again and compares it with the committed one
(exit 1 on any difference, naming the first table that differs).
Standard library only.
"""

import argparse
import hashlib
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src", "jp_handling")
DEFAULT_OUT = os.path.join(SRC, "jp_bundle.c")
CAR_FIELDS = os.path.join(SRC, "jp_car_fields.h")

JP_SIZE = 4733188
JP_SHA256 = "2b28c6119ef39f0f7affa7288a22d4b44a6b7729195fd719af37de6a2cfef011"

# jp_tables.h's sizes.
GRADES, STAGES, MAT_MAX, AXLE_ROWS, CAR_IDS = 4, 20, 16, 5, 330
GEARS, PADS, ENGINES, CPU_SPECS, STEER_ROWS, DAMPERS = 8, 34, 6, 4, 32, 4
CAR_WORDS = 512
STATUS_SIZE = 912
# The two compiler-named constants (jp_tables.c): at their addresses.
AXLE_SCALE_VA, ALPHA_GEAR_VA = 0x0039E7B0, 0x004097F0
STEER_TABLES = (
    "ff_steer_max_deg_tbl",
    "fr_steer_max_deg_tbl",
    "drive_4_steer_max_deg_tbl",
    "gtforce_ff_max_deg_tbl",
    "gtforce_fr_max_deg_tbl",
    "gtforce_4d_max_deg_tbl",
)


class BundleError(ValueError):
    pass


class Elf:
    """The ELF as jp_tables.c reads it: sections in order, the symbol
    table in order."""

    def __init__(self, d):
        if len(d) < 0x34 or d[:4] != b"\x7fELF" or d[4] != 1 or d[5] != 1:
            raise BundleError("not a 32-bit little-endian ELF")
        self.d = d
        shoff = struct.unpack_from("<I", d, 0x20)[0]
        shnum = struct.unpack_from("<H", d, 0x30)[0]
        if shoff + 40 * shnum > len(d):
            raise BundleError("section table outside the file")
        self.sh = [struct.unpack_from("<10I", d, shoff + 40 * i) for i in range(shnum)]
        self.syms = []
        for s in self.sh:
            if s[1] != 2:  # SHT_SYMTAB
                continue
            st = self.sh[s[6]]
            for i in range(s[5] // 16):
                nm, value, size, info = struct.unpack_from("<IIIB", d, s[4] + 16 * i)
                o = st[4] + nm
                name = d[o : d.index(b"\0", o)].decode("latin-1")
                self.syms.append((name, value, size, info & 0xF))
            break
        else:
            raise BundleError("no symbol table")

    def at(self, va, n):
        """n bytes at guest address va inside one loaded section, or None."""
        for s in self.sh:
            typ, addr, off, size = s[1], s[3], s[4], s[5]
            if typ == 8 or not addr:  # SHT_NOBITS, or not loaded
                continue
            if addr <= va and va + n <= addr + size and off + (va - addr) + n <= len(self.d):
                return self.d[off + va - addr : off + va - addr + n]
        return None

    def sym(self, name):
        """The first object symbol name: (va, size), or None."""
        for n, va, size, typ in self.syms:
            if typ == 1 and n == name:
                return va, size
        return None

    def sym_at(self, name, va, size):
        return any(n == name and v == va and z == size for n, v, z, _t in self.syms)

    def status_at(self, va):
        return any(
            t == 1 and v == va and z == STATUS_SIZE and n.endswith("_status")
            for n, v, z, t in self.syms
        )

    def table(self, name, want):
        s = self.sym(name)
        if s is None:
            raise BundleError("no symbol %s" % name)
        if s[1] != want:
            raise BundleError("%s is %d bytes, not %d" % (name, s[1], want))
        b = self.at(s[0], want)
        if b is None:
            raise BundleError("%s at 0x%X is outside the file" % (name, s[0]))
        return b


def words(b):
    return list(struct.unpack("<%dI" % (len(b) // 4), b))


def car_fields(path=CAR_FIELDS):
    """jp_car_fields.h's {car, offset} list, in its order."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    n = int(re.search(r"#define JP_CAR_FIELDS (\d+)", text).group(1))
    rows = [(int(c), int(o, 16)) for c, o in re.findall(r"\{ (\d+), 0x([0-9A-F]+) \}", text)]
    if len(rows) != n or n > CAR_WORDS:
        raise BundleError("jp_car_fields.h: %d rows, JP_CAR_FIELDS %d" % (len(rows), n))
    return rows


def extract(d, fields=None):
    """{field: [word, ...]} in struct jp_tables' order, every field whole
    (zeros where the struct has room the file does not fill)."""
    e = Elf(d)
    t = {}

    t["grip_spec"] = words(e.table("tire_grip_spec", 4 * GRADES))

    p = e.table("tire_stage_adjust_tbl", 4 * GRADES)
    t["stage_adjust"] = []
    for g, ptr in enumerate(words(p)):
        q = e.at(ptr, 4 * STAGES)
        if q is None:
            raise BundleError("tire_stage_adjust_tbl[%d] points outside the file" % g)
        t["stage_adjust"] += words(q)

    if not e.sym_at("@610", AXLE_SCALE_VA, 8 * AXLE_ROWS):
        raise BundleError("no @610 at 0x%X: not SLPM_651.24's layout" % AXLE_SCALE_VA)
    t["axle_scale"] = words(e.at(AXLE_SCALE_VA, 8 * AXLE_ROWS))

    p = e.table("stgae_material_data", 16 * STAGES)
    t["stage"] = []
    for s in range(STAGES):
        ns, _x, rows, _y = struct.unpack_from("<4I", p, 16 * s)
        if ns > MAT_MAX:
            raise BundleError("stage %d has %d surfaces" % (s, ns))
        if e.at(rows, 40 * ns) is None:
            raise BundleError("stage %d's surfaces are outside the file" % s)
        nr = ns
        while nr < MAT_MAX and e.at(rows, 40 * (nr + 1)) is not None:
            nr += 1
        q = e.at(rows, 40 * nr) or b""
        grip, roll, shake = [0] * MAT_MAX, [0] * MAT_MAX, [0] * MAT_MAX
        for k in range(nr):
            grip[k], roll[k] = struct.unpack_from("<2I", q, 40 * k + 0x18)
            shake[k] = struct.unpack_from("<I", q, 40 * k + 0x0C)[0]
        t["stage"] += [ns, nr] + grip + roll + shake

    t["side_force"] = words(e.table("tire_side_force_param", 8 * GRADES))

    if not e.sym_at("@3059", ALPHA_GEAR_VA, 4 * GEARS):
        raise BundleError("no @3059 at 0x%X: not SLPM_651.24's layout" % ALPHA_GEAR_VA)
    t["alpha_gear"] = words(e.at(ALPHA_GEAR_VA, 4 * GEARS))

    for key, name in (
        ("drive_friction", "drive_friction_tbl"),
        ("drive_limit", "drive_adjust_limit_param"),
    ):
        t[key] = []
        for g, ptr in enumerate(words(e.table(name, 4 * GRADES))):
            q = e.at(ptr, 8 * AXLE_ROWS)
            if q is None:
                raise BundleError("%s[%d] points outside the file" % (name, g))
            t[key] += words(q)

    t["brake_pad"] = words(e.table("brake_pad_spec_tbl", 4 * PADS))
    t["engine_spec"] = words(e.table("engine_spec_tbl", 4 * ENGINES))
    t["cpu_spec"] = words(e.table("cpu_spec_tbl", 4 * CPU_SPECS))
    t["steer_max"] = []
    for name in STEER_TABLES:
        t["steer_max"] += words(e.table(name, 8 * STEER_ROWS))
    t["sat_spec"] = words(e.table("tire_sat_spec", 4 * GRADES))
    t["sus_eff"] = words(e.table("sus_eff_center_grav_tbl", 4 * DAMPERS))

    tbl = words(e.table("car_status_tbl", 4 * CAR_IDS))
    cw = []
    for car, off in car_fields() if fields is None else fields:
        st = tbl[car] if car < CAR_IDS else 0
        q = e.at(st + off, 4) if st and e.status_at(st) and off + 4 <= STATUS_SIZE else None
        if q is None:
            raise BundleError("car_status_tbl[%d] is not a car's status" % car)
        cw.append(struct.unpack("<I", q)[0])
    t["car_word"] = cw + [0] * (CAR_WORDS - len(cw))
    return t


def c_float(w):
    """A float's bits as a C hex-float literal: exact, the same text for
    the same bits on any host."""
    (f,) = struct.unpack("<f", struct.pack("<I", w))
    if f != f or f in (float("inf"), float("-inf")):
        raise BundleError("a table holds 0x%08X, not a finite float" % w)
    m, e = float.hex(f).split("p")
    m = m.rstrip("0").rstrip(".")
    return "%sp%sf" % (m, e)


def block(vals, indent, per=4):
    pad = " " * indent
    return "\n".join(pad + ", ".join(vals[i : i + per]) + "," for i in range(0, len(vals), per))


def render(t, sha, source="SLPM_651.24"):
    fl = lambda ws: [c_float(w) for w in ws]  # noqa: E731
    out = [
        "/*",
        " * jp_bundle.c - the JP release's handling tables, bundled for the",
        " * jp_handling mod (openspec change am-jp-handling, design D7, task 5.5):",
        " * struct jp_tables, whole, and nothing else of the JP disc.",
        " *",
        " * Generated by scripts/am_jp_bundle.py from %s," % source,
        " * sha256 %s." % sha,
        " * Do not edit: run the script on that file again.",
        " */",
        '#include "jp_tables.h"',
        "",
        'const char jp_bundled_sha256[] = "%s";' % sha,
        "",
        "const struct jp_tables jp_bundled = {",
    ]

    def arr(name, ws, per=4):
        out.append("    .%s = {" % name)
        out.append(block(fl(ws), 8, per))
        out.append("    },")

    def rows(name, ws, n, per=4):
        out.append("    .%s = {" % name)
        for i in range(0, len(ws), n):
            out.append("        {")
            out.append(block(fl(ws[i : i + n]), 12, per))
            out.append("        },")
        out.append("    },")

    arr("grip_spec", t["grip_spec"])
    rows("stage_adjust", t["stage_adjust"], STAGES)
    rows("axle_scale", t["axle_scale"], 2, 2)
    out.append("    .stage = {")
    rec = 2 + 3 * MAT_MAX
    for s in range(STAGES):
        r = t["stage"][rec * s : rec * (s + 1)]
        out.append("        { /* stage %d */" % s)
        out.append("            .n = %d, .rows = %d," % (r[0], r[1]))
        for k, nm in enumerate(("grip", "roll", "shake")):
            out.append("            .%s = {" % nm)
            out.append(block(fl(r[2 + MAT_MAX * k : 2 + MAT_MAX * (k + 1)]), 16))
            out.append("            },")
        out.append("        },")
    out.append("    },")
    rows("side_force", t["side_force"], 2, 2)
    arr("alpha_gear", t["alpha_gear"])
    for name in ("drive_friction", "drive_limit"):
        out.append("    .%s = {" % name)
        ws = t[name]
        for g in range(GRADES):
            out.append("        {")
            for k in range(AXLE_ROWS):
                i = (g * AXLE_ROWS + k) * 2
                out.append("            { %s, %s }," % tuple(fl(ws[i : i + 2])))
            out.append("        },")
        out.append("    },")
    arr("brake_pad", t["brake_pad"])
    arr("engine_spec", t["engine_spec"])
    arr("cpu_spec", t["cpu_spec"])
    rows("steer_max", t["steer_max"], 2 * STEER_ROWS)
    arr("sat_spec", t["sat_spec"])
    arr("sus_eff", t["sus_eff"])
    out.append("    .car_word = {")
    out.append(block(["0x%08Xu" % w for w in t["car_word"]], 8, 6))
    out.append("    },")
    out += ["};", ""]
    return "\n".join(out)


def make(elf_path, any_elf=False):
    with open(elf_path, "rb") as f:
        d = f.read()
    sha = hashlib.sha256(d).hexdigest()
    if not any_elf and (len(d) != JP_SIZE or sha != JP_SHA256):
        raise BundleError(
            "%s: %d bytes, sha256 %s: not SLPM_651.24 (%s)" % (elf_path, len(d), sha, JP_SHA256)
        )
    return render(extract(d), sha)


def first_diff(a, b):
    """The first table (or line) in which two renders differ."""
    table = "the header"
    for la, lb in zip(a.split("\n"), b.split("\n")):
        m = re.match(r"\s+\.(\w+) = ", la) or re.match(r"\s+\{ /\* (stage \d+) \*/", la)
        if m:
            table = m.group(1)
        if la != lb:
            return table
    return table if len(a) != len(b) else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("elf", help="your own SLPM_651.24")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--check", action="store_true", help="compare with --out, write nothing")
    ap.add_argument("--any-elf", action="store_true", help="skip the sha256 check (the tests)")
    a = ap.parse_args(argv)
    try:
        text = make(a.elf, a.any_elf)
    except (OSError, BundleError) as e:
        print("am_jp_bundle: %s" % e, file=sys.stderr)
        return 2
    if a.check:
        try:
            with open(a.out, encoding="utf-8", newline="") as f:
                have = f.read()
        except OSError as e:
            print("am_jp_bundle: %s" % e, file=sys.stderr)
            return 2
        if have == text:
            print("%s: the bundle is %s's" % (a.out, os.path.basename(a.elf)))
            return 0
        print("%s: differs from %s, first in %s" % (a.out, a.elf, first_diff(have, text)))
        return 1
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("%s: written from %s" % (a.out, a.elf))
    return 0


if __name__ == "__main__":
    sys.exit(main())
