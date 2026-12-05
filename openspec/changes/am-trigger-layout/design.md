# Design: the modern trigger layout (am-trigger-layout)

## D1. The controls record and the presets

Each player has 0x24 bytes at 0x918CC0 + p*0x24: three 12-byte records,
the pad's, the wheel's (+0xC, used when the device type is 4) and a third
(+0x18). The pad record's bytes (the key config sub_000E6910 and the
options menu sub_00092050):

| byte | meaning |
|---|---|
| 0, 1 | vibration and a second option (not the layout) |
| 2 | the layout type: 0 A, 1 B, 2 C, 3 custom |
| 3..10 | the button of each action, an index into the mask table 0x393A10: 0 A, 1 B, 2 X, 3 Y, 4 LT, 5 RT, 6 White, 7 Black, 8 Back. Byte 3 is accelerate (logical bit 0x10, pressure slot input+0x24), byte 4 brake (0x100, input+0x28) |

The presets are one table at 0x393968, a dword a row: 11 rows, one per
record byte, and each row's four bytes are types A, B, C and custom, so
row r, type t is the byte at 0x393968 + r*4 + t (sub_000E7360 steps 4
bytes from 0x393968 for type A).
Type C's column: accelerate RT, brake LT, X and Y and Black and White on
four actions, B and A on the last two.

## D2. Where a new player's layout comes from

sub_000E7360 (called once at boot by sub_000E74D0, from sub_00077EB0)
copies column 0 (type A) of the pad table into both players' pad records,
and the wheel and third tables likewise. Loading a save (sub_000E8980)
copies the save's 0x30 bytes over 0x918CC0, and writing one
(sub_000E8880) stores the same 0x30 bytes: all of player 1's block (0x24,
pad, wheel and third records) plus player 2's pad record (12 bytes). So a
loaded layout always replaces the defaults, and a save made after boot
stores what the records hold then: type C for a new player with the mod
on, which that save then keeps. The options menu
fills the record from column t of the same table when the player picks
type t (0x92244-0x92272), so a record holding column 2 is what picking
type C gives, byte for byte.

## D3. The mod

A post hook on sub_000E7360 writes column 2 of the game's own table into
both players' pad records (11 bytes each). It reads the table from guest
memory, so no layout byte is a constant in the mod. Two guards first,
each with no write: the table must be this release's (type A's rows 0-3
hold 0, 8, 0, 0; type C holds RT and LT on rows 3 and 4; rows 0 and 1,
vibration and the other option, are the same in A and C, so the write
changes the layout alone), else one line; and each record must hold type
A (byte 2 is 0), what the function just wrote.

No hook on the race path: the key config, accel_function and brake_func
stay as they are (hooks those). The setting is read at start
(ENHANCE_LIVE_RESTART): the defaults are written once at boot, so a
switch mid-run changes nothing until the next start; the Mods page says
so.

## D4. Default on, and the opt-in rule

The workspace rule is that opt-in features default off and never change
stock behaviour. This one is on by default because the user asked for it
to be the default for new players (approved 2026-12-03). What it
changes from stock is narrow: only a player with no save, or before the
save loads, starts on type C instead of type A; every save keeps its
choice and type A is one menu pick away.

How stock runs stay stock: the setting's descriptor default (`def` in
src/triggers_mod.c) is 0, off, and only `packaging/config.default.toml`
turns it on (`"triggers.enable" = "on"`). Players' bundles read that file,
so they get type C. A run with `RECOMP_CONFIG=none` (the goldens, the
bench and A/B harnesses) reads no config file and falls back to `def`:
the mod stays off and the boot is stock with no extra key.
`RECOMP_TRIGGERS=off` also forces it off anywhere. Flipping the players'
default back is the one line in config.default.toml.

Pad scripts that start from no save and press A to accelerate now need
RT (or the key off); the existing route scripts load a save, which keeps
its layout.

## D5. Checks

- A Mac Metal run from an empty save dir, the default: the log's mod line
  and `RECOMP_PEEK` of the records show type C; holding RT in a race sets
  the accelerate bit and the car moves.
- The same with `RECOMP_TRIGGERS=off`: type A, the records as stock, RT
  does not accelerate and A does.
- A save made with type A, loaded with the mod on: the records after the
  load are type A again.
