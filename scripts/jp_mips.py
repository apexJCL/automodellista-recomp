#!/usr/bin/env python3
"""A small R5900 (PS2 EE) interpreter for the jp_handling ports' unit
vectors (openspec change am-jp-handling, design D5): it runs a JP routine
from the player's own SLPM_651.24 on a synthetic state, so a C port can be
checked against the MIPS bit for bit (scripts/test_jp_friction.py).

Only the instructions the ported routines use are known; any other one
raises, so a port's test never passes on a guess. Floats are single
precision step by step (each result rounded to a float32), as the ports
compute; the EE's own rounding (toward zero, no denormals) is not modelled
(design D5), and the ports are checked on states where it does not show.

Memory is the ELF's loaded sections, read-only, under a byte overlay the
test writes its state into. No game bytes are kept: the ELF is the
developer's own, named by AM_JP_ELF.

Standard library only.
"""

import math
import struct

RA_END = 0xDEAD0000


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def u2f(u):
    return struct.unpack("<f", struct.pack("<I", u & 0xFFFFFFFF))[0]


def f2u(f):
    return struct.unpack("<I", struct.pack("<f", f))[0]


class Elf:
    """The loaded sections and the symbol table of a 32-bit little-endian
    ELF: symbols {name: (value, size)}."""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.d = d = f.read()
        if d[:4] != b"\x7fELF" or d[4] != 1 or d[5] != 1:
            raise ValueError("%s: not a 32-bit little-endian ELF" % path)
        shoff = struct.unpack_from("<I", d, 0x20)[0]
        shnum = struct.unpack_from("<H", d, 0x30)[0]
        sh = [struct.unpack_from("<10I", d, shoff + 40 * i) for i in range(shnum)]
        # (va, file offset, size) of each loaded section with bytes.
        self.load = [(s[3], s[4], s[5]) for s in sh if s[1] == 1 and s[2] & 2 and s[3]]
        self.sym = {}
        for s in sh:
            if s[1] != 2:
                continue
            st = sh[s[6]]
            for i in range(s[5] // 16):
                name, value, size, _info, _other, _shndx = struct.unpack_from(
                    "<IIIBBH", d, s[4] + 16 * i
                )
                o = st[4] + name
                n = d[o : d.index(b"\0", o)].decode("latin-1")
                if n and value:
                    self.sym.setdefault(n, (value, size))

    def byte(self, a):
        for va, off, size in self.load:
            if va <= a < va + size:
                return self.d[off + a - va]
        return 0


class Mem:
    """The ELF's bytes under a write overlay."""

    def __init__(self, elf):
        self.elf = elf
        self.over = {}

    def rb(self, a):
        v = self.over.get(a)
        return self.elf.byte(a) if v is None else v

    def wb(self, a, v):
        self.over[a] = v & 0xFF

    def r(self, a, n):
        return int.from_bytes(bytes(self.rb(a + i) for i in range(n)), "little")

    def w(self, a, v, n):
        for i in range(n):
            self.wb(a + i, (v >> (8 * i)) & 0xFF)

    def wf(self, a, f):
        self.w(a, f2u(f), 4)

    def rf(self, a):
        return u2f(self.r(a, 4))


def _sx16(v):
    return v - 0x10000 if v & 0x8000 else v


def _s32(v):
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


def _vec(mem, a):
    return [mem.rf(a + 4 * i) for i in range(3)]


def _vec_len(v):
    s = f32(v[0] * v[0])
    s = f32(s + f32(v[1] * v[1]))
    s = f32(s + f32(v[2] * v[2]))
    return f32(math.sqrt(s))


def _normalize(mem, a):
    v = _vec(mem, a)
    n = _vec_len(v)
    if n != 0.0:
        for i in range(3):
            mem.wf(a + 4 * i, f32(v[i] / n))


# The PS2 maths library as the ports compute it (src/jp_handling/jp_fl.h):
# each result rounded once to a float from the double the C library gives.
# name: fn(R, F, mem), setting F[0] (the float result) where there is one.
FL_STUBS = {
    "flAbs": lambda R, F, m: F.__setitem__(0, abs(F[12])),
    "flSin": lambda R, F, m: F.__setitem__(0, f32(math.sin(F[12]))),
    "flCos": lambda R, F, m: F.__setitem__(0, f32(math.cos(F[12]))),
    "flExp": lambda R, F, m: F.__setitem__(0, f32(math.exp(F[12]))),
    "flSqrt": lambda R, F, m: F.__setitem__(0, f32(math.sqrt(F[12]))),
    "flFloor": lambda R, F, m: F.__setitem__(0, f32(math.floor(F[12]))),
    "flArcTan2": lambda R, F, m: F.__setitem__(0, f32(math.atan2(F[12], F[13]))),
    "flvecCalcLength": lambda R, F, m: F.__setitem__(0, _vec_len(_vec(m, R[4] & 0xFFFFFFFF))),
    "flvecNormalize": lambda R, F, m: _normalize(m, R[4] & 0xFFFFFFFF),
}


def stubs(elf, names=FL_STUBS, extra=None):
    """{address: fn} for run(): the fl* calls by their symbols, and extra
    {name: fn} (a callee a test leaves out, e.g. lambda *a: None)."""
    out = {}
    for n, fn in list(names.items()) + list((extra or {}).items()):
        out[elf.sym[n][0]] = fn
    return out


def run(mem, pc, args=(), gp=0, sp=0x01F00000, max_steps=200000, calls=None, fargs=()):
    """Call the routine at pc with args in a0-a3 and fargs in f12-f15 until
    it returns. calls:
    {address: fn(R, F, mem)} run in place of the routine at that address
    (stubs())."""
    R = [0] * 32
    F = [0.0] * 32
    acc = 0.0
    hi = lo = 0
    cc = False
    for i, a in enumerate(args):
        R[4 + i] = a & 0xFFFFFFFF
    for i, a in enumerate(fargs):
        F[12 + i] = f32(a)
    R[28], R[29], R[31] = gp, sp, RA_END
    delay = None

    def g(i):  # a register's low word: lq and ld leave 64 or 128 bits
        return R[i] & 0xFFFFFFFF

    for _ in range(max_steps):
        if pc == RA_END:
            return R, F
        if calls and pc in calls and delay is None:
            calls[pc](R, F, mem)
            pc = R[31] & 0xFFFFFFFF
            continue
        w = mem.r(pc, 4)
        op, rs, rt = w >> 26, (w >> 21) & 31, (w >> 16) & 31
        rd, sa, fn = (w >> 11) & 31, (w >> 6) & 31, w & 63
        imm = w & 0xFFFF
        si = _sx16(imm)
        npc, target = pc + 4, None
        if op == 0:
            if w == 0:
                pass
            elif fn == 0:
                R[rd] = (g(rt) << sa) & 0xFFFFFFFF
            elif fn == 2:
                R[rd] = g(rt) >> sa
            elif fn == 3:  # sra
                R[rd] = (_s32(g(rt)) >> sa) & 0xFFFFFFFF
            elif fn == 0x18:  # mult: hi, lo
                prod = _s32(g(rs)) * _s32(g(rt))
                lo, hi = prod & 0xFFFFFFFF, (prod >> 32) & 0xFFFFFFFF
            elif fn == 0x1B:  # divu: lo the quotient, hi the remainder
                if g(rt):
                    lo, hi = g(rs) // g(rt), g(rs) % g(rt)
            elif fn == 0x10:  # mfhi
                R[rd] = hi
            elif fn == 0x12:  # mflo
                R[rd] = lo
            elif fn == 0x24:
                R[rd] = g(rs) & g(rt)
            elif fn == 0x2A:  # slt
                R[rd] = int(_s32(g(rs)) < _s32(g(rt)))
            elif fn == 8:
                target = g(rs)
            elif fn in (0x21, 0x2D):  # addu, daddu (32-bit values here)
                R[rd] = (g(rs) + g(rt)) & 0xFFFFFFFF
            elif fn == 0x23:
                R[rd] = (g(rs) - g(rt)) & 0xFFFFFFFF
            elif fn == 0x25:
                R[rd] = g(rs) | g(rt)
            else:
                raise NotImplementedError("special 0x%x at 0x%x" % (fn, pc))
        elif op == 9:
            R[rt] = (g(rs) + si) & 0xFFFFFFFF
        elif op == 0xA:  # slti
            R[rt] = int(_s32(g(rs)) < si)
        elif op == 1 and rt in (0, 1):  # bltz, bgez
            if (_s32(g(rs)) < 0) == (rt == 0):
                target = npc + (si << 2)
        elif op == 0xC:
            R[rt] = g(rs) & imm
        elif op == 0xD:
            R[rt] = g(rs) | imm
        elif op == 0xF:
            R[rt] = (imm << 16) & 0xFFFFFFFF
        elif op == 4:
            if g(rs) == g(rt):
                target = npc + (si << 2)
        elif op == 5:
            if g(rs) != g(rt):
                target = npc + (si << 2)
        elif op == 3:
            R[31] = pc + 8
            target = (pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
        elif op == 0x24:
            R[rt] = mem.r((g(rs) + si) & 0xFFFFFFFF, 1)
        elif op == 0x20:
            v = mem.r((g(rs) + si) & 0xFFFFFFFF, 1)
            R[rt] = (v - 0x100 if v & 0x80 else v) & 0xFFFFFFFF
        elif op == 0x23:
            R[rt] = mem.r((g(rs) + si) & 0xFFFFFFFF, 4)
        elif op == 0x21:  # lh
            v = mem.r((g(rs) + si) & 0xFFFFFFFF, 2)
            R[rt] = (v - 0x10000 if v & 0x8000 else v) & 0xFFFFFFFF
        elif op == 0x25:  # lhu
            R[rt] = mem.r((g(rs) + si) & 0xFFFFFFFF, 2)
        elif op == 0x28:  # sb
            mem.w((g(rs) + si) & 0xFFFFFFFF, g(rt), 1)
        elif op == 0x2B:  # sw
            mem.w((g(rs) + si) & 0xFFFFFFFF, g(rt), 4)
        elif op == 0x31:
            F[rt] = u2f(mem.r((g(rs) + si) & 0xFFFFFFFF, 4))
        elif op == 0x39:
            mem.w((g(rs) + si) & 0xFFFFFFFF, f2u(F[rt]), 4)
        elif op in (0x1E, 0x37):  # lq, ld: register saves; the low word is what is used
            R[rt] = mem.r((g(rs) + si) & 0xFFFFFFFF, 16 if op == 0x1E else 8)
        elif op in (0x1F, 0x3F):  # sq, sd
            mem.w((g(rs) + si) & 0xFFFFFFFF, R[rt], 16 if op == 0x1F else 8)
        elif op == 0x11:
            fmt, fs, fd = rs, rd, sa
            if fmt == 4:  # mtc1
                F[fs] = u2f(g(rt))
            elif fmt == 0:  # mfc1
                R[rt] = f2u(F[fs])
            elif fmt == 8:  # bc1f, bc1t
                if bool(rt & 1) == cc:
                    target = npc + (si << 2)
            elif fmt == 0x10:
                if fn == 0:
                    F[fd] = f32(F[fs] + F[rt])
                elif fn == 1:
                    F[fd] = f32(F[fs] - F[rt])
                elif fn == 2:
                    F[fd] = f32(F[fs] * F[rt])
                elif fn == 3:
                    F[fd] = f32(F[fs] / F[rt])
                elif fn == 0x1A:  # mula.s
                    acc = f32(F[fs] * F[rt])
                elif fn == 0x1C:  # madd.s: the product rounded, then the sum
                    F[fd] = f32(acc + f32(F[fs] * F[rt]))
                elif fn == 0x1D:  # msub.s: the product rounded, then the difference
                    F[fd] = f32(acc - f32(F[fs] * F[rt]))
                elif fn == 5:  # abs.s
                    F[fd] = abs(F[fs])
                elif fn == 6:  # mov.s
                    F[fd] = F[fs]
                elif fn == 7:  # neg.s
                    F[fd] = -F[fs]
                elif fn == 0x24:  # cvt.w.s, toward zero on the EE
                    F[fd] = u2f(int(F[fs]) & 0xFFFFFFFF)
                elif fn == 0x32:  # c.eq.s
                    cc = F[fs] == F[rt]
                elif fn == 0x34:
                    cc = F[fs] < F[rt]
                elif fn == 0x36:
                    cc = F[fs] <= F[rt]
                else:
                    raise NotImplementedError("cop1.s 0x%x at 0x%x" % (fn, pc))
            elif fmt == 0x14 and fn == 0x20:  # cvt.s.w
                F[fd] = f32(float(struct.unpack("<i", struct.pack("<f", F[fs]))[0]))
            else:
                raise NotImplementedError("cop1 fmt 0x%x at 0x%x" % (fmt, pc))
        else:
            raise NotImplementedError("op 0x%x at 0x%x" % (op, pc))
        R[0] = 0
        if delay is not None:
            if target is not None:
                raise ValueError("a branch in a delay slot at 0x%x" % pc)
            pc, delay = delay, None
            continue
        delay = target
        pc = npc
    raise RuntimeError("no return in %d steps" % max_steps)
