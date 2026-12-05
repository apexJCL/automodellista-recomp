# Design: analog throttle and brake (am-analog-pedals)

Addresses: Xbox US default.xbe (analysis/disasm/asm/text.asm). PS2 names:
the US ELF's symbols, matched in runs/am-jp-handling/match.txt.

## D1. Steer the pad path; do not replace the functions

Both functions take the player in eax (`mov edi, eax`). A human pad
player's path is short and depends only on the logical bit and the previous
byte:

- accel_function `sub_000D3800`, with bit 0x10 set: `+0x12A += 12`
  (stored as a byte), `+0x123 = 1`, clamped to 127 when above 127
  (0xD38E9-0xD3905). With the bit clear and +0x6F1 == +0x71A == 0:
  `+0x123 = 1`, then `|+0x12A| < 12.0` sets +0x12A and +0x123 to 0,
  otherwise `+0x12A -= 12`.
- brake_func `sub_000D13A0`, with bit 0x100 set: `+0x12B += 8`,
  `+0x145 = 1`, clamped to 127 on a sign overflow (0xD14B8-0xD14D6). With
  the bit clear: `+0x12B = 0`.

The rest of each function does not depend on how the byte was reached:

- accel_function: the +0x138 == 10 and `sub_000CCBD0` overrides, then the
  tail jump to rpm_control `sub_000D0FB0`.
- brake_func: the brake-force factor (0xD1501-0xD1540), the +0x145 lamp
  state, +0x1C4 and the +0x146 counter.

So the mod sets things up for one stock step to land on the target value t
(0..127), and lets the original run:

- accel pre: with t > 0, set bit 0x10 in the input word (player+0x6D4 → +8)
  and write `+0x12A = (t - 12) mod 256`. The stock `+= 12` gives t: the
  byte wraps for t < 12, and t is at most 127, so the clamp is not hit.
  With t == 0, clear the bit and write `+0x12A = 0`. The release path then
  zeroes +0x12A and +0x123, because |0| < 12.
- brake pre: with t > 0, set bit 0x100 and write `+0x12B = (t - 8)` as a
  signed byte. The stock `+= 8` gives t with no sign overflow. With t == 0,
  clear the bit; the stock code stores 0.
- the rate (review S1): t moves no faster than the stock steps. It rises
  by at most 12 (throttle) or 8 (brake) a frame from the byte's previous
  value, and the throttle falls by at most 12 (to 0 below 12, as the
  release path's |x| < 12). Stock drops the brake to 0 at once, and so
  does the mod. A digital source (a key, a touch pedal, a modern pad's A)
  then drives exactly as stock.
- post (both): put the input word's bit back as the game set it. Code
  outside the call never sees the change.

So every override, the tail and the brake-force factor run as the game's
own code, bit for bit. The brief asked for a skip hook that reimplements
the two functions. This design keeps the same behaviour with no copy of
the x87 code. It also needs no XBOX_MOD_HOOK_MAY_SKIP, so the JP handling
mod keeps its post hook on brake_func (D5). Inside the call,
rpm_control and `sub_000CCBD0` see the bit set whenever t > 0; that is the
meaning of the bit (accelerating).

## D2. Who gets it

All of these must hold. Otherwise the pre returns and nothing changes.

- The mod is on (the toolkit does not call the hooks of a mod that is off).
- +0x6F1 == 0 and +0x71A == 0. The stock code tests the same two bytes
  before the release path: the car is driven by the player, not by
  autopilot.
- Not a wheel. ps2LgCheck `sub_000ACCE0` is `word[0x8D2962 + slot*0x8C] == 4`,
  where slot is the signed byte at +0x6F0.
- The input pointer +0x6D4 points into the input table at
  0x911F20 + slot*0x8C. That is the human players' table; the computer's
  cars never call these functions.
- The bound button is analog (D3).

## D3. The value: the full 8 bits from the XInput block

The game keeps only a 7-bit pressure (v >> 1), gated by a per-port depth
(0x7798D8). The mod reads the XInput byte instead, by the game's own
chain:

1. port = `byte[0x4191D8 + slot]` (0xFF means no pad).
2. The bound button b = `int8[0x918CC0 + slot*0x24 + byte[0x393A68 + a]]`,
   with a = 0 for accelerate and a = 2 for brake. Check: the tables 0x393A74
   and 0x393AB4 give these actions mask 0x10 → input+0x24 and mask
   0x100 → input+0x28.
3. The PS2 bit: mask = `dword[0x393A10 + b*4]`, j = log2(mask).
4. The analog source: `dword[0x30FC44 + j*8]`. 0 is a digital button, which
   falls back to stock. Otherwise idx = source - 1, into XInput's eight
   analog bytes (A B X Y Black White LT RT).
5. v = `byte[0x779A02 + port*0xDC + idx]`. sub_001231D0 reads the same block
   (0x779A00 + port*0xDC, wButtons then bAnalogButtons).

Two gates first, as sub_000E6910's caller has them (review S2). The
key config runs only when `[0x918DA0]+0x43` is 1 or 5 (sub_000ACD00);
otherwise the input word is the raw PS2 word (0xAD0B1). And bit 0x1000 of
the slot's copy of the raw pad's +0x34 word (0x8D2994 + slot*0x8C, copied
at 0xACE11) switches the key config to the 0x918CCC / 0x393B04 mapping,
which has no pressure. Either one leaves the stock path.

Each step is range-checked. A bad value (b outside 0..8, port > 3, a
mask that is not one bit) leaves the stock path. The debug log prints the
chain once per change of slot, port, b and idx.

## D4. Curve

x = clamp((v/255 - dz) / (1 - dz), 0, 1), then t = round(127 · x^γ).
dz = dead_zone/100. γ = curve: 1 is linear, above 1 gives finer control
at the start of travel. With v below the dead zone, t = 0. The function
is pure (`src/pedals_curve.h`), so it is tested on its own
(`scripts/test_pedals_curve.py` builds and runs it).

## D5. Replays, ghosts, system link, other mods

- Replays: make_replay_data `sub_000DB7F0` stores the pose
  (`sub_000DAA90`: foot work, quaternion, position +0xE0) and the flags
  (`sub_000DAAE0`: +0x120&7, +0x145, +0x13F, +0x138, +0x123, +0x12E,
  +0x122, steering +0x60C). It stores neither +0x12A/+0x12B nor the
  inputs. Playback (player_replay `sub_000C3400` → `sub_000DBEC0`) splines
  the pose and derives rpm from speed. Ghosts work the same way. The mod
  keeps +0x123 and +0x145 as the stock steps set them (D1), so the
  recorded flags have their meaning.
- `sub_000EC0D0` is not system link. It copies the replay buffer's header
  (`[0x8C3C6C]`) into a save slot. Its +0x12A/+0x12B are race settings that
  replay_init copied from 0x918DA0+0xC2/+0xCF. No network code reads player
  +0x12A.
- JP handling (branch am-jp-handling): it post-hooks brake_func
  without a skip. Neither mod skips, so both run. Its `jp_brake_after` sees
  the brake byte this mod set. Both branches add 0x000D13A0 to
  `[mods] hook_functions` and `no_st0`; the second merge keeps one entry.

## D6. Hook slots

game.toml `[mods] hook_functions` gets 0x000D3800 and 0x000D13A0. Both go
in `no_st0` too. brake_func returns nothing. accel_function's tail is
rpm_control, which ends in a call to `sub_000CF7C0` and returns nothing
that its caller `sub_000D5380` reads.
