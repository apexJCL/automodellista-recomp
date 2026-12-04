# Design: Auto Modellista Hor+ HUD fixes

Evidence lives in `runs/am-hud-fix/` (never committed). PC D3D11 frames:
`pc/{w169,s43,off169}`. Metal spikes: `mac/spike{4..8}`. The spike code is
`notes/am-hud-fix/spike.patch`.

## D1. How the gauge cluster is drawn
- The race task sub_000230C0 draws the 2D HUD: sub_000220C0 sets up the
  speed digits, sub_00022DB0 draws the left and top-right items, and
  sub_000224C0 draws the speed digits (2D blits at ret 0x00022518, bbox
  [428,365,452,378] at 4:3).
- The tachometer, the gear box and the LCD box are **not** 2D. They are a
  model drawn through the mesh renderer (sub_00121EC0, DrawIndexedVertices
  0x205870). The renderer builds its vertex shader constants (registers
  0x2a, 0x26, 0x2e via sub_00203890) from the XDK transforms. The projection
  reaches it from sub_001040B0(0x17) → sub_00102EB0 → SetTransform.
- **Design D6 of am-widescreen was wrong.** sub_0001C050 is a camera setup,
  not the gauge's drawer. The branch at ret 0x00023141 never runs in a race.
- The race main loop sub_0003C120 sets the world cameras through
  sub_0001C050 (projection from sub_001075D0(0x20, …) at ret 0x0001C225). It
  then calls **sub_0001C3B0** at 0x0003C251 or 0x0003C258. That function is
  the screen camera: view identity, viewport [0,0,640,448], and a 90° FOV
  projection (sub_001075D0(0x20, 10.0, 1.0, π/2, 4/3), whose D3DX call
  returns to 0x0001C458). The gauge model is drawn under it.
- Spike evidence:
  - Spike 4 shifted the projection of four candidate camera callers. Nothing
    moved: the race cameras rewrite the projection before any draw.
  - Spike 6 logged the order of the projections in a frame. Its callers
    were 0x0001C225 (world, ×N), 0x0001C3A7, 0x0001C458, 0x0001C959 and
    0x00124762.
  - Spike 8 shifted only the projection produced for ret 0x0001C458. The
    tachometer, the gear box and the LCD box moved together by +107 guest px
    to the right edge. The world, the car and the 2D HUD did not move.
    The menu frames were byte-identical to a run without the shift
    (2700, 3000). Bottom of `runs/am-hud-fix/gauge-stock-vs-screencam-shift.png`.

## D2. Why the offset goes into the guest matrix, not the backend
Hor+ boxes centred 3D batches to the full target with the
`nv2a_vp_consts` x mapping 2/(w+2pad), -w/(w+2pad). A per-draw clip x
offset in the D3D11 and Metal paths would have to know which draws belong
to the gauge. The NV2A walker runs asynchronously to the guest thread,
so the HUD layer's per-call state (the caller chain at hook time) is gone
by the time the walker decodes the draw. Marking the draw in-band would
need a new pushbuffer side channel on both backends and on the CPU
rasteriser.

The guest's own projection matrix is in-band already: the game uploads it
as vertex shader constants in the pushbuffer. Changing it on the guest thread,
inside the call that produced it, reaches every backend the same way: D3D11,
Metal and CPU agree with no backend change. A shift of d in clip x is
x' = x + d·w. For a D3D row-vector matrix (clip = v·M) that is
`M[i][0] += d · M[i][3]` for i = 0..3. With the group's offset dx in guest
px and the viewport's width vw in guest px, d = 2·dx / vw. For the screen
camera at 16:9 with the default margin, dx = +107, vw = 640, so d = 0.334.
Spike 8 used exactly this.

## D3. The HUD table row: `[[projection]]` (new keys in the version 1 table)
```toml
[[projection]]                # a matrix a screen-space model is drawn with
fn = 0x00183875               # the function that writes it (hooked by the layer)
name = "screen_camera"
out = "stack:0"               # where the matrix pointer is: "ecx", "edx", "eax"
                              # (the return value) or "stack:N" at entry
order = "row"                 # "row" (D3D, clip = v·M) or "column"
caller = 0x0001C458           # optional: [esp] at entry must match
chain = [0x0003C251, 0x0003C258]  # optional: any of these on the wrapper chain
group = "right"               # its offset is this group's dx
viewport_w = 640              # guest px the clip range spans (default canvas view w)
note = "sub_0001C3B0 from the race main sub_0003C120"
```
- The layer hooks `fn` with a post hook (`hud_hook_fn`, as it does for
  `[[wrapper]]`). It reads the pointer at entry (pre) and moves the matrix in
  the post when every condition matches, the layer is active and the group's
  dx ≠ 0. It writes back through guest memory.
- `group` reuses the group rules: `left`/`right` give the anchor offset,
  hud_margin applies, and `centre` or dx = 0 is a no-op. Proportional and
  world kinds are refused for a projection, as the parser's error.
- The hook needs a slot in the game's `[mods] hook_functions` (with `no_st0`
  when the function returns no float). The CLI's table check reports a
  `[[projection]]` fn without a slot. This is the same contract as
  `[[wrapper]]` and needs **no mod API bump**: the table already reaches the
  layer, and the layer already hooks.
- Trace: `[hud.projection] <name> dx <d>` once per change, under
  `RECOMP_TRACE=hud`.

## D4. The speed digits as part of the right group
- The digits (ret 0x00022518) and the `AT` and `Km/h` labels are 2D sites.
  Listed in group `right`, they get the same dx as the projection row, so
  the 2D and 3D parts of the cluster move as one: digits, labels, LCD box,
  tachometer. The `AT`/`Km/h` sites still have to be named from a level-1
  capture (task 3.2). They are likely in sub_000224C0 or sub_000220C0.
- The race's 2D HUD is XYZRHW, so the projection shift never moves it
  twice. Spike 8 confirms this: the digits did not move.
- Risk: anything else drawn under the screen camera in a race (the countdown,
  "final lap", the goal banner, other players' markers via sub_000F2CD0 at
  0x000F2E35) would move with it. Task 3.3 checks a whole race, the start
  through the results. When a centred item does use this camera, it gets its
  own row scoped by `chain`, or the row is scoped to the gauge's draw
  window.

## D5. The menu frame: the TV widens, nine-slice
The defect (proposal 1) is the surround ending 44 px into the pads. The
spec stage listed three looks: (a) stretch the surround to the screen
edges, (b) fill the pads with the surround's blue, (c) pillarbox the menus.

**Decision (the user, 2026-12-02): (a), in its nine-slice form.** The user
calls the blue TV-frame surround "purple". At an aspect wider than 4:3, with
the mod on, the whole TV widens to the screen edges:
- The blue surround reaches both screen edges: no 44 px gap, and no
  stretched or striped backdrop band in the pads.
- The TV's rounded screen and its dark bezel keep their corners' true
  shape and size. Only the straight top and bottom edges stretch, so the
  TV is wider, not scaled.
- The menu content (the dial, the items, the captions) stays centred
  inside the wider TV.
- At 4:3, and with the mod off, the menus stay stock.

A plain x scale of the surround (the spec stage's `kind = "stretch"`) is
not enough: it would widen the rounded corners too. The layer has to move
each side of the TV out by the pad and fill the middle by stretching only
the straight edges. How depends on how the TV is drawn, which the level-0
capture on the main menu names (task 4.2, D7 once known).

The spec stage took the striped gradient in the pads for a separate
full-width backdrop draw. Round 1 (D7) shows it is not: skipping the
surround mesh 0x81000440 removes the blue and the stripes together, so the
stripes are the surround itself, drawn into the padded 640x448 offscreen
target past guest x 0..640. The split (D9) widens that mesh to the screen
edges, which covers them; there is no other backdrop draw to name.

The capture runs of the spec stage reached the attract movie instead
(`runs/am-hud-fix/pc/capmenu2`), because the capture naps change the menu
timing. The round-1 capture drives the input past it.

## D7. How the menu TV is drawn (round 1, Metal 16:9, mod on)
Evidence in `runs/am-hud-fix/r1/` (never committed) and the raw runs in
`runs/am-hud-fix/mac/{capmenu,spike9,spike10}`. Spike code:
`notes/am-hud-fix/spike-menu-meshes.patch`. The main menu was reached by
`notes/am-hud-fix/menu-stay.txt` (race.txt's presses up to f2320 only),
past the attract movie; it stays from about f2390.

- **No 2D at all on the main menu.** A level-0 capture (Begin,
  DrawVertices, DrawIndexedVertices; `mac/capmenu`, f2390..2393) has, per
  frame, 41 DrawIndexedVertices from the mesh renderer (sub_00121EC0, ret
  0x00121FC9, called from sub_00122770 at 0x00122C5F) and one DrawVertices
  from sub_00104A30 (ret 0x00104D4B), and no level-1 call: the 2D library
  is not used on this screen.
- **Every menu piece is a mesh drawn into an offscreen target.**
  sub_00104A30 runs at the end of the frame: it sets the back buffer as the
  target, draws one XYZRHW quad (TRIANGLEFAN, 4 vertices, stride 24) at
  x 0..640, y 16..464, u 0.5..640.5, v 0.5..448.5 (texels of a 640x448
  linear texture, [0x440508]), then sets the offscreen target back
  ([0x4588cc]). So the menus are drawn as 3D meshes into a 640x448 target,
  composited 1:1 onto the frame. Under Hor+ that target is padded and the
  meshes are 3D batches, centred and boxed: what lies past guest x 0..640
  in the target shows in the pads.
- **The TV is three meshes** (`mac/spike10`, `r1/menu-meshes.txt`), each one
  triangle strip, stride 36, flat (z = 0), symmetric about object x = 0:
  - mesh 0x81000440 (177 indices, object x -33.4..33.4, y -24.2..24.2):
    the blue surround. Skipping it removes the blue and the stripes in the
    pads together (`r1/menu-frame-mesh-skip.png`).
  - mesh 0x81000400 (x -32.4..32.4): the dark bezel line.
  - mesh 0x810003C0 (x -31.9..31.9): the inner layer of the screen.
  The surround's object width 66.7 spans guest -44..684 of the target, so
  10.9 guest px per object unit at the main menu's zoom. Its top and bottom
  edges are gently curved polylines with a vertex at x = 0
  (`(0, -21.55)`, `(±6.04, -21.45)`, `(±12.0, -21.2)` ...), its sides at
  x ±28.9..±33.4. The mesh pointers are heap addresses (0x81xxxxxx): a
  table cannot name them.
- **AT, Km/h and the gear** (`mac/caprace`, a level-1 capture at f6000..6001
  of a race): the only unlisted 2D call in the race HUD is ret 0x00022518,
  five quads a frame (the three speed digits and two more). No other 2D
  site draws near the gauge, so `AT` and `Km/h` are either among those five
  or part of the gauge model's texture (moved by the `[[projection]]` row).
  Either way, 0x00022518 in group `right` plus the projection row moves the
  whole cluster (crop `r1/race-gauge-169on.png`).

**What the nine-slice needs (D5).** The split is per vertex: every vertex
of the three TV meshes left of the TV's centre moves left by the pad, every
one right of it moves right, and the triangles that cross the centre (the
top and bottom edges) stretch. One matrix cannot do that, so the
`[[projection]]` row (a clip-space offset) does not cover it, and neither
does a plain x scale (it widens the corners). The composite quad needs no
change: it shows the padded target 1:1, so a surround that reaches past
the target's pads reaches the screen edges.

Ways to do the split, for the next round (none built yet):
1. **Rewrite the meshes' vertex x in guest memory** while the layer is
   active, about object x = 0, by pad / (px per unit), restored byte-exact
   when it goes inactive. The meshes are static vertex buffers the walker
   reads asynchronously, so the rewrite must persist across frames (not a
   pre/post pair), and the restore must check the bytes are still the
   layer's (the menu frees and reuses them). The layer needs, from the
   table: the draw function to hook (sub_00121EC0, mesh at stack:0), where
   the vertex data and stride are (mesh+0x1c -> resource +4, mesh+0x2c),
   and a signature that picks the TV meshes (vertex count and object
   bbox), plus the px per unit or the camera to derive it from.
2. **A per-draw split in the backends' vertex stage**, keyed by the draw's
   vertex array address (which the walker sees), from a set the layer fills
   on the guest thread. Same identification, but D3D11 and Metal shader
   changes and a CPU-rasteriser gap.
Option 1 keeps the backends as they are, like D2. Either way the menu's
other screens (course and car select, BGM) need their own TV meshes
named.

## D8. The projection row, checked end to end (round 1, Metal 16:9)
The toolkit's `[[projection]]` (hud-model-offset 19d992f2) with an
uncommitted game table moved the whole cluster to the right edge: the
tachometer, the needle, the gear box, `AT`, the LCD box, the digits and
`Km/h` (`runs/am-hud-fix/r1/gauge-before-after-169.png`, top stock Hor+,
bottom the row; `[hud.projection] screen_camera dx 107`). The patch is
`notes/am-hud-fix/e2e-projection-row.patch`.

D3's scope was wrong in one detail: D3DXMatrixPerspectiveFovRH
(sub_00183875) is called only from sub_001075D0 (at 0x001075F5), the
helper every camera uses, so its `[esp]` is 0x001075FA for all of them;
0x0001C458 is sub_001075D0's own return (spike 8 read it 0x1C past esp).
The game's rows are therefore:
```toml
[[wrapper]]
va = 0x001075D0               # the cameras' projection helper
name = "set_projection"

[[projection]]
fn = 0x00183875
name = "screen_camera"
out = "stack:0"
order = "row"
caller = 0x001075FA
chain = [0x0001C458]          # sub_001075D0 called from sub_0001C3B0
group = "right"
viewport_w = 640
```
with hook slots for both 0x00183875 and 0x001075D0 (`no_st0` for both).
The helper writes the matrix into its table at 0x4453F0 + 64·index and
uploads it after the D3DX call returns (sub_00107380), so the post's shift
is what the device gets. The speed digits' site 0x00022518 in group
`right` carries the rest of the 2D.

## D9. The TV split, built (round 1): option 1 of D7
The toolkit's `[[split]]` row (hud-model-offset 5662783e) rewrites the
mesh's vertex x in guest memory while the layer is active (D7 option 1),
so the backends stay as they are, as in D2. A spike in the mod first
showed the look (`runs/am-hud-fix/r1/menu-split-spike.png`), then the
toolkit rows did the same with an uncommitted game table
(`notes/am-hud-fix/e2e-rows.patch`):
```toml
[[split]]
fn = 0x00121EC0               # the mesh renderer, mesh record at stack:0
name = "tv_surround"          # also tv_bezel [-32.36, -23.35, 32.36, 23.35]
mesh = "stack:0"              # and tv_screen [-31.86, -22.87, 31.86, 22.87]
vertices = [0x1C, 0x04]       # record +0x1C: the vertex buffer; +4: its data
physical = true
stride = 36
count = 120
bbox = [-33.35, -24.19, 33.35, 24.19]
px_per_unit = 10.92           # 728 guest px over 66.7 units at the main menu
```
It needs a hook slot for 0x00121EC0 (cdecl, `no_st0`). Results on Metal
(`runs/am-hud-fix/r1/menu-169-off-vs-on-split.png`, top 16:9 mod off,
bottom 16:9 mod on): the blue surround reaches both screen edges, the
rounded screen and the bezel keep their corners, and only the top and
bottom edges stretch; the menu content stays centred. Course select
shares these meshes and widens too. 16:9 with the mod off and 4:3 with it
on log no split or projection line. The ctest covers the restore.

Open after round 1:
- The car, colour and rule screens draw TVs of their own (not split yet;
  `runs/am-hud-fix/r1/e3-race169-montage.png`, frames 3000..3600): name
  their meshes (task 4.5) and add rows.
- Inside the widened screen, near each side, the backdrop behind the screen
  shows a paler band. It is the game's own backdrop, now visible. The
  user judges whether it needs work.
- `px_per_unit` holds for the main menu's zoom. A screen that draws the TV
  at another scale moves it by a different number of px; the rows overshoot
  the edge, which the look allows.
- The pad a split moves by is the presented frame's ratio pad
  (`nv2a_host_pad_ratio`, toolkit 9095542b: no square frame's w/8
  overscan), whatever target the mesh is drawn into. Here the frame is
  640x480 (107 px at 16:9) and the menus' offscreen target 640x448 (whose
  own pad would be 78), so `px_per_unit` is tuned against the frame's pad
  and the surround, bezel and screen corners land a little past where the
  offscreen target's pad alone would put them. The toolkit docs say so.

## D10. The game rows, checked (game round 1, 2026-12-02)
The rows of D8 and D9 are committed (`config/hud.toml`, game.toml's hook
slots, analyze then recomp; game f246ac8 on toolkit 9095542b, CLI
hud-table-v6 e81b025). `hud-map emit --check` passes with the CLI
worktree; the pinned CLI still refuses the new keys. Runs of 130 s with
`runs/am-release/race.txt`, `d3d11_dump` every 60th present, natively on
the PC (D3D11; exe sha256 c86c5dda, built there). Frames in
`runs/am-hud-fix/r5/` (never committed); the recipes are
`notes/am-hud-fix/pc-r5.sh` and `pc-main.sh`.

- **16:9, the mod on** (`r5/pc-menus-169-stock-vs-branch.png`, left the
  stock Hor+ of the spec stage, right this branch): the main menu, course
  select and BGM select show the TV widened to both screen edges, its
  corners whole, the menu centred, as on Metal in round 1. The race HUD
  (`r5/pc-gauge-169-stock-vs-branch.png`): the tachometer, its needle,
  the gear box, `AT`, the LCD box, the digits and `Km/h` move together to
  the right edge; the left column and the top right as before. The log
  has `[hud.projection] screen_camera dx 107` and the six splits.
- **The countdown moves too (D4's risk, confirmed).** The start
  countdown's sign (the checkered disc with `3`, `2`, `1`, `go`) is a
  model drawn under the same screen camera, so it sits 107 guest px right
  of the middle (`r5/pc-countdown-169-stock-vs-branch.png`, top stock,
  bottom the branch). The row cannot be scoped away from it: the camera
  (sub_0001C3B0) writes the projection once, then the race loop draws the
  task lists 7 and 8 (sub_0003B980, each task's draw callback at +0x1C)
  under it, the gauge and the countdown both. `chain` and `caller` only
  see the D3DX call inside sub_0001C3B0. sub_0001C3B0 also has other
  callers (sub_0003B9B0, sub_0003BDA0, sub_0007C5D0, sub_0007CB20,
  sub_0007D500, sub_000F2CD0), which this row moves as well. The
  projection reaches the device through sub_00107380(0x20) →
  sub_001040B0(0x17, 0x00445BF0), which copies the matrix. So a fix needs
  the shift for the gauge's draw only: for example a toolkit row that
  hooks the gauge task's draw callback and moves the device projection in
  its pre and puts it back in its post, or a row keyed on the task. That
  is toolkit work (shared layer first) and not built in this round. The
  rest of a race (lap banners, the goal, the results) was not reached:
  race.txt leaves the car on the grid.
- **The car, colour, tuning and rule screens** keep their 4:3-wide TV
  (task 4.5). A spike (`notes/am-hud-fix/spike-menu-tvs.patch`, PC run
  `sp169`) logged every flat 36-byte mesh of sub_00121EC0 once. The main
  menu's three meshes come back as split (±43.15 = 33.35 + 107/10.92).
  From car select on (f2933) the screens draw another TV: two pairs of
  symmetric meshes, x ±68.15 y ±29.32 (0x81002A40, 0x81002A00) and
  x ±63.38 y ±27.70 (0x810029C0, 0x81002980), with two left-only pieces
  (x -58.6..0) and later screens add no other wide mesh. These screens
  pan and zoom over the scene (the TV is partly off-screen at 4:3), so a
  row per mesh pair needs its own `px_per_unit`, and a split about the
  mesh's centre while the view is panned may not read as the main menu's
  look. Not added this round.
- **Stock** (`r5/pc-43-branch-vs-main.png`, `r5/pc-169off-branch-vs-main.png`):
  main's build (game 0464884 + toolkit posix-host/portability 8b82950d,
  built on the PC in its own tree, sha256 692269cf) against this branch, at
  4:3 with the mod on (68 of 130 frames differ) and at 16:9 with
  `RECOMP_HUD=off` (66 of 130). The boot frames are identical byte for
  byte; the rest differ by timing only (the backdrop's phase, the
  flyover's camera, the lap clock). The spec stage's 4:3 run of main's
  game code against main's build differs in 64 of 130 the same way, so
  that is the runs' own noise. The HUD, the gauge, the countdown and the
  menus sit where main has them.
- **Metal** (the Mac, this branch's build, 170 s headless runs with the
  same script, a frame every 300 flips; `r5/mac/`,
  `r5/metal-169on-menu-race.png`, `r5/metal-43on.png`,
  `r5/metal-169off.png`): at 16:9 with the mod on the main menu's TV
  widens and the gauge cluster sits at the right edge, as on D3D11; the
  countdown's `go` shows right of the middle as on D3D11. At 4:3 with the
  mod on and at 16:9 with it off, the menus and the race HUD render as
  stock and the log has no split or projection line. The Mac has no build
  of main, so this is a look, not a byte match; the byte match is
  D3D11's (above).

## D11. The countdown stays centred: the row scoped to the race loop's call (game round 2)
D10's reading was wrong in one point: the countdown does not draw under
the race loop's camera. Its task's draw callback (sub_0007D500) calls
the screen camera (sub_0001C3B0, at 0x0007D538) itself before it draws
the sign. A spike (`notes/am-hud-fix/spike-countdown.patch`, Metal 16:9,
`runs/am-hud-fix/r6/mac/spike{1,2}`) logged, for every mesh draw of
sub_00121EC0, the task callback above it (the frame of sub_0003B980's
indirect call, ret 0x0003B9A2) and the projection at 0x445BF0 then:
under the shifted screen camera (m00 0.75, m20 -0.334) the countdown's
draws (cb 0x0007D500, flips 4542..4780) and about 8 draws a frame from
the race loop (the gauge; no task frame above them).

So no toolkit change is needed. A `[[wrapper]]` on sub_0001C3B0
(`screen_camera`) puts its call site on the chain, and the `[[projection]]`
row (renamed `gauge_camera`) names only the race main loop's two calls,
`chain = [0x0003C256, 0x0003C25D]`. Its other callers (the countdown,
sub_0003B9B0, sub_0003BDA0, sub_0007C5D0, sub_0007CB20, sub_000F2CD0)
now set the stock camera. The second spike run showed the countdown's
draws under m20 0 and the gauge's under -0.334 in the same frames, the
gauge's before and after the countdown's. Game am-hud-fix 593945c (hook
slot and no_st0 for 0x0001C3B0, analyze then recomp).

Not reached: the lap banners, `final lap`, the goal and the results.
race.txt holds the throttle from flip 9100 and never finishes a lap.
Whatever of those is a model drawn by its own task calls the screen camera
the way the countdown does, or it uses the race loop's, as the gauge does.
Only the second kind would move, and in the race window the spike saw no
draw under the race loop's camera other than the gauge's 8 a frame.

## D12. The car-family TV (game round 2)
A second spike (`notes/am-hud-fix/spike-car-tvs.patch`, `r6/mac/car2`)
logged every wide 36-byte mesh with its record. The record's +0x28 is the
vertex count (120 for the main menu's three TV meshes). From car select
on, the TV is two nested pairs about x = 0:

| mesh (car select) | vertices | bounds |
|---|---|---|
| 0x81002A00, 0x81002A40 | 102, 186 | x +-68.15, y +-29.32 |
| 0x81002980, 0x810029C0 | 102, 186 | x +-63.38, y +-27.70 |

The 186-vertex strip's first 102 vertices have the 102-vertex strip's
bounds. With rows picked by bounds alone, the 102 rows took both meshes
and split only the long one's head (`r6/mac/car3`). The other order
would make a 186 row read 186 vertices from the short mesh, past its end
into the next page, which is the long mesh's data, and split there.
So the toolkit's `[[split]]` gets an optional `count_at` (hud-model-offset
b1a81cc1, ctest case, config.md): the record's u32 vertex count, and the
row picks only a mesh of exactly `count` vertices. The CLI accepts it
(hud-table-v6 a23f718). All seven game rows name `count_at = 0x28`
(game 56bf3d1).

`px_per_unit`: the style, colour, transmission, tuning and rule screens
share one camera. At 10.92, the main menu's value, the TV's left edge
lands where 4:3 has it. On Metal (`r6/mac/car4` split, `car2` unsplit,
`car5-43` 4:3) and on D3D11 (`r6/pc/w169`, `s43`), the left edge on
scanline y 120 is at x 8 at 4:3 and at 115 unsplit at 16:9 (8 + 107).
With the split it is at 8. On y 380 the values are 14, 121 and 13.
The right edge sits under the screens' item lists. Car select itself
shows the TV's inside out to both edges at 16:9 with or without the
split. The pans between screens use other zooms, so for those few frames
the TV's sides move by more or less than 107 px. Crops:
`r6/metal-car-family-43-169stock-169split.png` (rule and colour screens;
4:3, 16:9 stock Hor+, 16:9 split) and
`r6/pc-car-family-169-round1-vs-round2.png`.

Look to judge (the user): as on the main menu (D9), the widened TV shows
its white face between the screen's sides and the centred content. On the
colour screen that is a wide white band left of the logo panel
(`r6/metal-car-family-43-169stock-169split.png`, bottom right).
**Approved (the user, 2026-12-03), "for now":** the widened menu TV look,
the white face band on the car family's rule and colour screens at 16:9
included (`r6/car-family-43-vs-169widened.png`). It may be revisited
later.

## D13. Game round 2 results (2026-12-02)
Game 56bf3d1 on toolkit b1a81cc1 and CLI a23f718. `hud-map emit --check`
passes with the CLI worktree.
- **PC D3D11, 16:9, mod on** (built natively on the PC, `r6/pc/w169`,
  130 s of race.txt, a frame every 60th present): the main menu, course
  and BGM select and the car family show the TV widened (edges as D12).
  The countdown's 3, 2, 1, go sits in the middle, and the gauge cluster
  is at the right edge before, during and after it
  (`r6/pc-countdown-169-round1-vs-round2.png`: left round 1, right this
  round). The rest of the race HUD is as in D10 (`r6/pc-menu-race-169.png`).
  The log has the projection line and the ten splits (the main menu's
  six, two buffers each; the car family's four).
- **Metal, 16:9, mod on** (`r6/mac/w169`, a frame every 30 flips): the
  same, with the countdown centred (`r6/metal-countdown-169on.png`).
- **Stock against main's build** (round 1's `r5/pc-main`: game 0464884 +
  toolkit 8b82950d): at 4:3 with the mod on, 68 of 130 frames differ, and
  at 16:9 with `RECOMP_HUD=off`, 70 of 130. Every frame of the car family
  (44..65) and the boot frames are identical byte for byte. The rest are
  the attract movie's, the main menu's backdrop and the race's, which
  differ by timing only, as in D10. With the mod off the log has no split
  or projection line.
- **Speed (task 5.4)**, race window (flips 4700 on) and car family (2900..
  3700), 130 s runs, 16:9: Metal 59.50 flips/s with the mod on and 57.90
  off in the race, 59.41 and 59.09 in the menus. D3D11 on the PC: 60.00
  and 60.00, 59.85 and 59.85; frame p95 19.08 against 19.11 ms. All are
  vsync-paced, so this shows no drop, not the headroom left.

## D14. Task 3.3, the rest of the race (game round 3, 2026-12-02)
Not reached in a run yet. The PC (D3D11, 16:9, mod on, game 74ee397 on
toolkit b1a81cc1) ran six pad-script races (`runs/am-hud-fix/r7/`, the
scripts `race-*.txt`, the recipe `notes/am-hud-fix/pc-r7.sh`). The
route now sets the rule screen's lap to 1 and picks the US speedway, a
2440 m oval. Open-loop steering does not get the car round its first
turn. With a light left steer (lx -6000 from the start, or -12000 at the
turn) the car meets the outer wall. With -20000 or full lock it spins.
After that it sits against the wall and never crosses the line. Each
try showed the gauge cluster at the right edge, on a second course, with
`lap 1/1` and the rest of the HUD where D10 has it
(`r7/pc-speedway-169-attempts.png`). An open-loop script cannot respond
to where the car is. A closed-loop driver can: am-jp-handling's
`scripts/am_drive.py` steers from the game's own telemetry
(`RECOMP_TRACE=jp_tel`) through `RECOMP_PAD_LIVE`. Once that branch
merges, its `long` test or a heading hold round the speedway can run the
lap that 3.3 needs.

What the code says meanwhile (`analysis/disasm`, a call-graph walk). In
the race loop sub_0003C120, the screen camera at 0x0003C251/0x0003C258
(the row's chain) comes before two task lists, 7 and 8 (sub_0003B980 at
0x0003C26D and 0x0003C274). Then sub_0001C050 sets the world camera
again. So the shift reaches only what lists 7 and 8 draw. The fourteen
tasks put on those lists through sub_000F49D0 with a constant callback
fall into two kinds:
- Three draw a model through the mesh renderer (sub_00121EC0), and each
  calls the screen camera itself first. These are the race messages:
  0x0007C5D0 (made by sub_0007DEA0 with a count of 0..3, likely
  the lap banner), 0x0007CB20 and 0x0007D500 (the countdown, D11). Their own
  call is off the row's chain, so they get the stock camera, which is
  what D11 showed for the countdown.
- The other eleven never reach the mesh renderer: 0x00041D50, 0x0007C0F0,
  0x0007C200, 0x0007C430, 0x0007C980, 0x0007D1F0, 0x0007D290, 0x0007D7B0,
  0x0007DA00, 0x000F2AA0 and 0x000F2CD0. Their 2D is XYZRHW, which the
  projection never moves (D4). Their 2D sites are not rows of the table
  (the `draw_time` rows name sub_00022DB0's return addresses only), so
  they stay as they were.
The walk misses callbacks stored from a register and model draws behind
an indirect call, so it narrows the risk but does not close it. The race
loop's `[edi+0x11] >= 5` branch (0x0003C258, also on the chain) runs
the same two lists. Whether the results screen draws from this loop
or from another one is not known yet.

## D15. Task 3.3 closed: two whole races on the PC (game round 4, 2026-12-03)
A closed-loop driver got round the US speedway on its own, so the lap
change, the goal, the results and the replay are now seen at 16:9 with
the mod on (PC, native Windows, D3D11, game 1e1130c on toolkit b1a81cc1;
`runs/am-hud-fix/r8/`). It needs nothing from am-jp-handling. The race's
eight player structs are a static array (player_work 0x911C60 points at
0x8B6340 + i*0xBA0 in every race, probe1), so the toolkit's own
`RECOMP_PEEK` reads each car's position (+0x60/+0x68) at every report
(`RECOMP_PB_REPORT_MS=100`). `notes/am-hud-fix/oval_drive.py` (untracked,
a test tool) follows the run's log on the PC, keeps the trail of CPU car
1 as its line, and steers the player's car along it by pure pursuit
through `RECOMP_PAD_LIVE`, slowing for the bends the trail shows. The
menu route is `r8/race-drive.txt` (1 lap) and `r8/race-drive2.txt` (2
laps); the recipe is `notes/am-hud-fix/pc-r8.sh` (`LIVE=1`, `XENV`).

Runs drive3 (1 lap, 3'20"083) and drive5 (2 laps, 6'38"349) went from
the countdown to the replay. What they show, one frame a second:
- The gauge cluster, needle, gear, AT, speed digits and Km/h stay at the
  right edge through both laps; the position, times, lap count and map
  stay where D10 has them.
- The lap change (lap 2/2) draws only 2D: the gap to the car ahead and
  the SEIKO lap time. No model banner showed at the lap change or the
  final lap at one frame a second. Their sites were not table rows and
  the projection never moves XYZRHW (D4, D14), so this round left them
  where stock draws them. **Corrected in D16:** the gap line is centred,
  but the SEIKO block is not in the middle; stock puts it over the
  tachometer, so leaving it there split it from the moved gauge.
- The goal: the `finish!` model with the place, and `total time` above
  it, in the screen's middle. It sets its own camera (D14), so the
  moved gauge camera does not reach it.
- The results screen is a TV screen: the split widens its surround to
  both edges with the corners kept and the list centred (D9).
- The replay: no gauge; its 2D (the `replay` panel, the course name,
  the map, the button help) stays in the centred 4:3 area. None of it is
  a table row, so it is as stock places it. Moving it to the edges would
  be new rows, not a fix to this change (a follow-up if wanted).
Crops: `r8/pc-169-race-r8.png` (lap change, goal, results, replay),
`r8/pc-169-finish.png`, `r8/pc-169-results.png`,
`r8/pc-169-race-end-gauge.png`, `r8/pc-169-countdown.png`.

## D16. The lap change's SEIKO time moves with the gauge (review fix, 2026-12-03)
The review of round 4 read `r8/pc-169-lap2-start.png` again: the gap
line `7th (+02'12"074)` is centred (x 307-527 of 854), but the SEIKO
logo and lap time span x 580-708, 217 px right of the middle. A stock
lap change (16:9, mod off, the same `race-drive2.txt` route and driver;
`r9/pc/off1`, frame 237) puts the SEIKO block at the same pixels, over
the tachometer, which stock draws right below it
(`r9/pc-169off-lap2-start.png`, and the top panel of
`r9/pc-169-lap2-off-vs-on-fixed.png`). With the mod on, the gauge moved 107 px
right and left the block between the middle and the gauge: a layout
change on every lap, not stock.

A level-1 capture over the lap change (`r9` cap1: 16:9, mod on, guest
frames 13900-14599, `hud_capture` on the PC) names both draws; neither
was a table row. Both show for the same 119 frames, about two seconds:
- sub_0007C0F0, the gap line: one draw_time call (ret 0x0007C126) and
  five blits (0x0007C12F, 0x0007C15F, 0x0007C168, 0x0007C171,
  0x0007C17A: the place and its glyphs from the table at 0x37BFC0).
- sub_0007D1F0, the SEIKO block: the logo's pieces from the table at
  0x37BED8 (0x0007D23D, a loop of five, three drawn) and two draw_time
  calls (0x0007D261, 0x0007D280: the lap time).
The capture's `bbox` was null (the level-1 call hands no vertices it
reads), so only a run tells the two apart. A first try listed
sub_0007C0F0 and moved the gap line instead (`r9/pc/on1`, frame 244);
the frames named the swap. The three sub_0007D1F0 sites now join group
`right`, so the SEIKO block keeps its stock place over the tachometer at
any aspect, and the gap line stays unlisted and centred
(`r9/pc-169-lap2-off-vs-on-fixed.png`: stock, round 4, this fix).
sub_0007D290 draws the same block from the same tables, 204 px lower. The
byte at `[[0x918DA0]+0x40]` picks it over sub_0007D1F0 (the test at
0x0007E014-0x0007E024); it was clear in every race run here, so
sub_0007D290 never ran in the capture, and it stays unlisted until a run
of the mode that sets the byte shows it (it may be the split-screen
variant; task 5.6).

Not covered on Metal: the lap change, the goal, the results screen's
split and the replay were seen only on D3D11 (PC). The split and
projection code and the 2D sites are backend-independent and Metal
already agrees on the menus' TVs and the gauge (D10, D13), so the risk is
low; one Metal race to the results is a follow-up (task 5.5).

