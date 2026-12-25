# SNES emulation route — verification log

Date: 2026-12-10. Core: Snes9x 1.63 (libretro, buildbot nightly,
`bin/snes9x_libretro.so`). Frontend: `driver.py` (ctypes, stdlib only).
Test ROM: self-built 32 KB LoROM (`build/make_test_rom.py` →
`roms/test.sfc`), reset code sets a pure-red backdrop (BGR555 0x001F)
in CGRAM colour 0 and loops. No commercial ROM involved.

## Test ROM generation — actual output

```
wrote /home/hatch/workspace/emulation/build/../roms/test.sfc (32768 bytes)
checksum  = 0x13FA
complement= 0xEC05 (sum 0xFFFF)
reset code: 27 bytes at $00:8000
```

## End-to-end verification (`build/verify.py`) — actual output

```
core: Snes9x 1.63 f79edac
av: base 256x224 fps 60.099
CHECK boot+120 frames              PASS  frame 256x224 pixel_format RGB565 frames_run 120
CHECK centre pixel is red          PASS  found (255, 0, 0) expected (255, 0, 0) at (128,112)
CHECK screenshot written           PASS  /home/hatch/workspace/emulation/shots/test_frame120.png (755 bytes)
CHECK save state                   PASS  /home/hatch/workspace/emulation/states/test.state (823407 bytes)
after +60 frames: centre (255, 0, 0) frames_run 180
CHECK state load + rerun           PASS  loaded 823407 bytes; centre (255, 0, 0) expected (255, 0, 0) frames_run 182
post-load screenshot: /home/hatch/workspace/emulation/shots/test_after_state_load.png (755 bytes)
RESULT: PASS (5/5 checks passed)
exit=0
```

(The trailing `Map_LoROMMap` line in the raw output is the core's own
stdout diagnostic confirming it mapped the ROM as LoROM.)

Measured values:

- Frame size: **256×224**, pixel format negotiated via
  `SET_PIXEL_FORMAT`: **RGB565**.
- Centre pixel at (128, 112): **(255, 0, 0)** — exactly the expected
  conversion of BGR555 0x001F.
- Save-state size: **823,407 bytes**; save → +60 frames → load →
  +2 frames round-trip completed with the pixel still exact.
- Screenshot PNGs: 755 bytes each (solid red frame).

## CLI route (`driver.py`) — actual output

Command:

```
python3 driver.py roms/test.sfc --frames 90 \
    --script '{"10-20":["RIGHT"],"30":["A","START"]}' \
    --screenshot shots/cli_test.png --save-state states/cli.state
```

Output:

```
core: Snes9x 1.63 f79edac (api 1)
av: base 256x224 max 1024x478 fps 60.099 sample_rate 32040.0
ran 90 frames; video 256x224 pixel_format RGB565
screenshot: shots/cli_test.png (755 bytes)
saved state: states/cli.state (823407 bytes)
exit=0
```

## Result

**PASS — 5/5 checks.** The route is complete: core loads via ctypes,
the crafted ROM boots and executes (PPU backdrop colour proves CPU +
PPU + video callback + RGB565→RGB conversion all work), screenshots
write as valid PNGs, scripted joypad input is accepted, and save
states round-trip. Ready for a real ROM in `roms/` (Andy's own copy
of Super Metroid).

## Addendum — 10 Dec 2026, first real-game boot (Super Metroid, Andy's ROM)

- First boot attempts exposed a driver bug the test-ROM verification
  could not catch (the test ROM ignores input): parse_script numbers
  frames relative to a run, but run_frames looked scripts up by the
  instance's absolute frame counter, so any script issued after
  frame 0 silently pressed nothing. All early "gameplay" screenshots
  were the game's attract-mode demos.
- Fix: run_frames now treats script frames as relative to the start
  of each call (matching parse_script, the CLI and the README).
  Original suite re-run after the fix: 5/5 PASS.
- Verified boot chain, each step screenshotted and eyeballed:
  title (f2760) -> START -> SAMUS DATA file select -> OPTION MODE ->
  START GAME -> full narration -> Ceres arrival cutscene -> gameplay,
  Samus on the Ceres elevator platform, ENERGY 99.
  Canonical start state: states/sm_ceres_start.state.

## Addendum 2 — 10 Dec 2026, input proof on the real game (Andy's order: refix)

- Root cause of the silent scripts was fixed in driver.py (script
  frames are relative to each run_frames call) and play-level
  helpers hold()/tap() were added. Original suite re-run: 5/5 PASS.
- Button-by-button proof from states/sm_ceres_start.state, every
  claim backed by a screenshot or a measurement:
  START -> file select (shot). A -> menu confirm; in game, JUMP
  (airborne frame, probe_A.png). DOWN -> crouch (probe_DOWN.png);
  the Ceres start platform does not descend on DOWN — that is the
  room's design (descent is on foot via the shaft ledges, done).
  LEFT/RIGHT -> movement and turning throughout. B -> dash modifier.
- The fire button was settled from the game's own CONTROLLER
  SETTING screen (read in-game, in Japanese): Shot = X, Jump = A,
  Dash = B, Item Select = SELECT, Item Cancel = Y, Angle Up = R,
  Angle Down = L. (All earlier Y presses were Item Cancel — no-ops.)
- Beam proof by frame differencing: after holding X, a 42-pixel
  cluster at y=150 travels left at ~11 px/frame (centroid x 157 ->
  148 -> 137 -> 126 -> 115), visible on alternating frames — the
  game's projectile flicker, and the reason naive screenshots and
  colour scans missed it.
- Door proof: beam on the hatch, walk through — room transition
  captured (bolt_door.png); state saved as
  states/sm_ceres_corridor.state.
- Determinism: the same script from the same state in two separate
  processes produced byte-identical frames (sha256 match).
- Incident and repair: menu probing toggled the cart's text
  language to Japanese (A on a language row toggles it — measured).
  Restored to English and verified off a fresh boot from the disk
  SRAM: option screen hash 734bd639, identical to the original
  English baseline.

## Addendum 3 — First escape COMPLETE (10 Dec 2026, Andy's order "Finish the first escape")

Route (all legs verified by RAM room ID + settled position reads):
capsule E0B5 (stack jump, shoot west door) -> corridor/science room E021 (dash west)
-> stairs room DFD7 floor (37,347) -> stair hop + platform (219,219) -> ledge jump
(148,139) -> DF8D (478,139) -> west through DF8D (dip jump) -> DF45 air door,
step (222,651) -> align to floor shelf (187,667) -> shaft climb:
(45,571) -> (131,475) -> (45,379) -> (202,363) -> (104,267) centre platform
-> (211,171) -> pad (115,75) -> elevator -> departure cutscene -> Zebes.

Key lessons:
- Script-based inputs (button IDs in run_frames dicts) are the reliable jump
  instrument; multi-call hold() chains clip the A-hold and shorten jumps.
- Save-state positions must be read AFTER settle frames; several "ledges"
  (DFD7 cap/steps) were transient slope reads.
- The escape timeline (screen shake/debris) perturbs jump arcs; a 30-frame
  delay at the shaft entry shifted the pattern enough for a clean climb.
- Final run: build/escape_final8.py with DELAY=30. Shaft entry (246,651);
  climb iterations all first-try except one floor-hop retry.
Receipts: states/d30_top.state (departure cutscene, game state 34),
states/zebes_landing.state — Samus at Crateria Landing Site (room 91F8),
(1153,1088), game state 8, ENERGY 99. Screenshots: shots/d30_top.png
(Ceres in space), shots/verify_4.png (ship approaching Zebes),
shots/zebes_rain.png (Samus on the gunship in the rain).

## Addendum 4 — vision.py perception layer (11 Dec 2026, Andy's order)

Built `vision.py` (wraps driver.LibretroCore): report() (WRAM avatar/world
state), screen_pos() (layer-1 scroll $0911/$0915 — verified: nav40 gives
scroll (256,0), screen pos (123,107)), annotated_capture() (3x upscale,
magenta box on Samus; box offsets corrected after first capture cut her
head off — final box ref-20..ref+22 frames the full sprite, verified by
reading shots/vision/nav40_annotated.png), render_room() (colour PNG from
WRAM tiles at $7F:0002; room_96BA.png matches the surveyed shaft: channel
cols 18-29, mid-east chamber ~row 118, bottom chamber doors both ends),
watched_run() (event-triggered capture on room/state change + every 120
frames; smoke test fired at frames 0 and 120 only). Test:
build/test_vision.py, all outputs as expected. NOT in v1: enemy/object
report — enemy WRAM slots unverified, not shipping guessed addresses.

## Addendum 5 — trek to first save room BLOCKED in 9E9F (11 Dec 2026, Andy's order "go automatically")

Route this session: 91F8 → 92FD → 96BA shaft (adaptive descent) → 975C → 97B5 (DOWN hatch by pressing DOWN, not shooting) → 9E9F shaft → table gap → plateau (1211,571) → B pillar top (1119,651). Blocked at the C-block gate west of the floor (tx 51–63): top bar ~605 (feet), 112 px above the floor (feet 721). Max measured jump rise 102 px (straight up), 96 px dash-jump, 93 px standing jump; pillar-top jump apex feet 601 clears the bar by 4 px but the 80 px horizontal gap above 605 is not coverable (best ~40 px). ~50 scripts (build/sub79.py–sub104_tune3.py) incl. wall jumps and shooting the gate face — no route through. ENERGY 99/99 throughout, no deaths. First save room A184 NOT reached; no save made. Checkpoints: states/sub72.state (gate face (1029,699)), states/sub77_pillar.state (pillar top (1119,651)), states/sub69_top.state (plateau (1211,571)). Awaiting Andy's ruling.

Driver bug found (matters for future work): `run_frames(count, {0: buttons})` holds the buttons ONLY on frame 0 — the script dict is per-frame. Correct form is a per-frame script dict or `core.hold()`. Early "dash doesn't work" readings were this bug; dash works when held correctly, but cannot help at the C-block (no run-up).

## Addendum 5 — Subject: stock Snes9x built from source, verified, swapped in (11 Dec 2026)

Andy's explicit go-ahead given in chat 11 Dec 2026 ("Go ahead — build from
the cloned Snes9x source") after the security hold. Source: libretro/snes9x
clone at fork/src, commit f79edac (reports itself "Snes9x 1.63 f79edac" —
same commit the stock buildbot binary reports). Build: `make -j4` in
fork/src/libretro, exit 0, snes9x_libretro.so 3,293,208 B.
Verification (build/verify_fork.py): 6/6 PASS — the original 5 checks plus
cross-compat: the stock core's zebes_landing.state loads in the fork build
(room 0x91F8, (1153,1088), gs 8, E 99); save states 823,407 B both ways.
A/B proof: fork vs stock rendering of the same state after 120 frames —
shots/fork_landing.png and shots/stock_landing.png are sha256-IDENTICAL
(2d656370…), pixel-for-pixel the same picture.
Swap-in per FORK.md: fork build now at bin/snes9x_libretro.so; stock
buildbot binary preserved at bin/snes9x_libretro.so.stock-buildbot.
Post-swap: build/verify.py 5/5 PASS; build/test_vision.py telemetry and
annotated capture identical to the stock run (27,644 B).

## Addendum 6 — enemy/object report VERIFIED (11 Dec 2026, "sight work" brick 1)

vision.py gains enemies() and annotated_capture_enemies() (additive;
no existing behaviour changed — build/test_vision.py output identical
to the Addendum 5 baseline, annotated capture still 27,644 B).

Verified layout (empirical, not from a RAM map): enemy structs at
$0F78, 24 slots x 0x40 bytes. +0x00 ID, +0x02 X, +0x04 X subpixel,
+0x06 Y, +0x08 Y subpixel. Positions are signed 16-bit room pixels;
screen position = position - layer-1 scroll ($0911/$0915). Active =
ID != 0 and Y != -192 ($FF40 park: a despawned enemy keeps its ID
with Y parked there — Ceres Ridley after he leaves, seen in two
independent fights).

Evidence:
- False start, owned: esc_fight.state is POST-fight (escape text);
  its "moving clusters" were the EMERGENCY text typing out, and its
  slot-0 struct is the parked leftover (Y=$FF40). play_progress.state
  is mid-escape (timer running), also post-fight.
- The fight was replayed fresh (build/sight_replay3.py + sight_replay4.py:
  sm_ceres_corridor -> DFD7 floor-east door -> E021 -> E06B -> E0B5;
  new states sight_replay_e021/e06b/e0b5.state). Slot 0 (ID E13F)
  sat at perch (186,169), then swept X 41..224, Y -18..176 in step
  with the sprite; Samus's energy fell 99 -> 28 and he parked at
  Y=-192. Raw recording: build/sight_fight_snaps.pkl (2,400 samples).
- Boxes drawn at the converted positions landed on Ridley's body at
  (87,124), (174,19) and (41,160) (shots/vision/sight_box_step*.png,
  read and confirmed), and mid-fight at (187,157) in the end-to-end
  test capture (shots/vision/sight_e0b5_enemies.png).
- 9E9F (sub72.state, read-only): 7 dormant spawns at coherent
  positions; the two E6BF slots report screen (155,72) / (163,72) --
  pixel-exact on the searchlight sprite at the cone's apex; EA7F
  slot 6's box lands on its sprite at (195,184)
  (shots/vision/sight_9e9f_enemies.png).
- 975C (nav45.state): 10 slots of ID D87F, a tiny ambient flyer;
  boxes land on the glowing specks (shots/vision/sight_975c_enemies.png).
  Drift tracking (build/sight_drift.py): slot 3 flew (102,179) ->
  (85,189) -> (49,207) -> (14,226) -> (-4,237) over 400 frames and
  froze past the room edge -- position fields track a regular enemy
  across many positions, and X is signed too. A flyer that exits
  lingers frozen off-screen with its ID set; enemies() reports it
  as off-screen and the docstring says so.
- End-to-end: build/test_sight.py -- all scene assertions passed
  (E0B5 fight triggered, Ridley on screen; 9E9F = 7 enemies;
  975C = 10 enemies).


## Addendum 7 -- CRT view: zfast_crt CPU port (11 Dec 2026)

Andy's call: the base view stays the HDTV layer (clean integer
upscale, ~2 ms/frame); a proven CRT filter gets added on top.
Research (web, 11 Dec 2026) converged on zfast-crt by Greg Hogan:
Libretro Docs call it "an excellent lightweight CRT shader... first
stop for weak/mobile devices"; it runs 60 fps on a Raspberry Pi 3 at
1920x1080 per its own header; crt-easymode costs ~8x more.

- Pack downloaded (data only, nothing executed): libretro/glsl-shaders
  shallow clone at fork/shaders/glsl-shaders, commit
  a35069864b4bf30f8c8e740d57206543fb7e745e. Preset crt/zfast-crt.glslp
  = single pass of crt/shaders/zfast_crt.glsl, filter_linear0 = true.
- vision.py gained zfast_crt_filter() + Vision.crt_capture() --
  additive; a faithful CPU port of the shader's math (Quilez i+4f^3
  sharpened scaling, BLURSCALEX x-mix, brightness-dependent scanline
  weights, FINEMASK alternate-column mask, #pragma parameter
  defaults). numpy imported lazily; the rest of vision.py stays
  stdlib-only. Bilinear sampling evaluated separably -- verified
  byte-identical output to the four-corner form.
- Cost on a 256x224 frame at 4x output (1024x896), median of 20:
  84.3 ms/frame. Hand-rolled prototype was 265 ms/frame; the HD
  integer upscale measures 0.37 ms (PIL NEAREST 3x) on this machine
  (~2 ms in the earlier PIL measurement). Fine for stills-on-demand.
- Output read and confirmed: shots/vision/landing_crt.png (from
  states/zebes_landing.state via the live core) -- fine scanlines,
  subtle grille, sky dithering blended smooth, Samus/ship/HUD fully
  legible. Also shots/vision/raw2_run_crt.png via the PNG route.
- build/test_vision.py re-run after the change: output identical to
  the pre-change baseline (screen_pos (123,107), annotated capture
  27,644 B, watched events at frames 0/120 only). No regressions.

## Addendum 8 — SNES9X AI Build 0.5 assembled (11 Dec 2026, Andy's order "compile it together, version 0.5")

Version stamp: `VERSION` in the emulation root ("SNES9X AI Build 0.5"
+ one line per component: core, driver, vision, hands, fx). No changes
to the compiled core (`bin/snes9x_libretro.so` untouched). All new code
stdlib-only.

Components built:
- **hands.py** (new) — the batch-command contract (SALVAGE.md take #1,
  AriPlay's loop semantics, concept only): command
  {seq, button set, frames capped at 120} -> receipt {seq, status,
  frames_advanced, start_frame, end_frame, terminal report}. A seq not
  newer than the last executed seq is rejected as stale and runs
  nothing; malformed commands rejected as invalid. Wraps driver.py's
  hold() unchanged.
- **vision.py capture slimming** (Andy's two additions, FORK.md
  addendum) — `encode_png_bytes()` (PNG in memory, zlib
  compress_level=1), `capture_png_bytes()` (frame -> upscale LAST ->
  encode; nothing touches disk), `upscale_rgb()`, `mean_abs_diff()`,
  and `ChangeGate` (mean-abs-diff between successive terminal frames;
  returns changed/unchanged + a stuck flag once the unchanged streak
  exceeds the threshold).
- **fx.py** (new) — Tier 2 vector tracker, generalised FX layer v1:
  fed by `vision_detections()` (vision.enemies() + Samus from
  vision.report()). Greedy nearest-neighbour association gated by
  max_disp (64 px), velocity = per-frame delta EMA-smoothed
  (alpha 0.5), coast <= 5 missed frames then die, confidence
  0.5 start / +0.1 per match / -0.2 per coast. Output per frame:
  {id, x, y, vx, vy, age, confidence}. No Kalman, no ML, by design.

Verification (actual output, pre-finalize rule):
- `build/verify_fork.py`: **RESULT: PASS (6/6 checks passed)** —
  boot+120 frames, centre pixel red, screenshot, save state,
  state load + rerun, SM stock state loads (room=0x91F8
  pos=(1153,1088) gs=8 E=99).
- `build/test_vision.py`: output identical to the pre-change baseline
  (screen_pos (123,107), annotated capture 27,644 B, watched events at
  frames 0/120 only, DONE).
- `build/test_sight.py`: **ALL SCENE ASSERTIONS PASSED** (E0B5, 9E9F,
  975C scenes).
- Smoke test (script run from /tmp, gate14.state loaded READ-ONLY;
  no state was saved at any point — gate14.state and escape_start.state
  mtimes unchanged):
  - start report matched the parked record: room 0x9E9F (40607),
    Samus (1173,699), ENERGY 99.
  - hands receipt seq=1 {status ok, frames_advanced 30,
    start_frame 10, end_frame 40}; terminal report Samus (1211,699)
    — walked east to the cage, as the room geometry predicts.
  - stale replay of seq=1: {status rejected_stale, frames_advanced 0}.
  - cap probe seq=2, 200 frames requested: frames_advanced 120.
  - fx pass, 6 updates x 5 frames: 8 stable tracks every pass — the 7
    dormant 9E9F enemy structs plus Samus as track id 8 at (1211,699);
    velocities all 0.0 (static scene, correct); confidence ramped
    0.5 -> 1.0 over the 6 passes.
  - capture_png_bytes(scale=3): 102,458 bytes, PNG magic verified.
  - ChangeGate: first frame changed (diff None); after 5 idle frames
    diff 0.00286 -> unchanged, streak 1; same frame fed x4 ->
    stuck True at streak 5 (stuck_after=3 in the probe).
  - SMOKE OK.

IrohRedux scan (Andy's order; `node cli/iroh.js <file> --scan` from
~/workspace/iroh-ci-repro). Scope note, same as the earlier pass: a
--scan traces the module import (definitions), not a live play
session. Findings counts:
- hands.py: 0 findings, 0 warnings, 5 events, neuron normal (-0.0844).
- fx.py: 0 findings, 0 warnings, 7 events, neuron normal (-0.0882).
- vision.py: 0 findings, 0 warnings, 26 events, neuron normal
  (-0.0901). (Was 22 events pre-0.5; the +4 are the new module-level
  definitions executing at import.)
- driver.py: NOT re-scanned — known IrohRedux Python-tracer failure
  (NameError: _RetroSystemInfo__iroh_assign on the ctypes Structure
  definitions), recorded earlier today; the fault is in the tracer,
  not driver.py, which runs the harness every session.

## Addendum 9 — IrohRedux Python-tracer ctypes bug FIXED (11 Dec 2026, Andy's order "fix that bug in IrohRedux first, then test extensively")

Root cause (one line): the Python tracer's AST instrumenter
(~/workspace/iroh-ci-repro/python/iroh/trace.py) injected its hooks as
bare `__iroh_*` names into the target program; CPython name-mangles
any `__`-prefixed identifier textually inside a class definition to
`_ClassName__iroh_*`, which is not in the injected globals — so every
instrumented assignment / if-test / loop / except inside ANY class
body or method died with NameError. driver.py's ctypes.Structure
subclasses (class-body `_fields_` assignments) were just the first
real file to hit it. Reproduced before the fix on driver.py
(`name '_RetroSystemInfo__iroh_assign' is not defined`) and on three
minimal cases (class-body assign -> _Foo__iroh_assign, method assign
-> _Bar__iroh_assign, class-body if -> _Baz__iroh_if_test).

Fix (working tree of ~/workspace/iroh-ci-repro, UNCOMMITTED — landing
needs Andy's tap): renamed the five hooks in python/iroh/trace.py
from `__iroh_*` to `_iroh_*` (single leading underscore is never
name-mangled): _iroh_loop_test, _iroh_for_iter, _iroh_if_test,
_iroh_catch, _iroh_assign — definitions, the AST Name ids in
_Instrument, and the injected-globals keys in trace_code, plus a
comment at the hook section recording why the single underscore is
load-bearing. General fix: correct for any class body / method /
ctypes.Structure, no special case for driver.py or any class name.
No src/ JS touched (buble constraint not engaged).

Regression test: python/tests/test_trace.py::
TestTracer.test_ctypes_structure_class_body — traces a program
defining `class Point(ctypes.Structure)` with `_fields_`, asserts
the trace completes with no error and exactly one ASSIGN event for
`_fields_` fired from inside the class body. PASS.

Full suite (`npm test` in ~/workspace/iroh-ci-repro, run 11 Dec 2026,
actual output): 922 ran, 1 failed — node 635 ran / 1 failed,
python 26 ran / 0 failed (25 baseline + the new regression test),
irohscript 252 / 0, cpp 9 / 0. The single node failure is
tests/memory-catalog.test.js "offline memory catalog matches current
documents and JSON artifacts" (ValueError: catalog documents are
stale) — PRE-EXISTING and unrelated: it fails identically with the
tracer fix stashed, and it is driven by the already-dirty
memory/iroh-memory.sqlite3 in the working tree (left untouched, per
orders). Against the 10 Dec baseline (921 total, 0 failed) the delta
is +1 test (the regression test, passing) and this catalog failure,
which predates the fix.

Extensive re-scan (Andy's order; `node cli/iroh.js <file> --scan`
from ~/workspace/iroh-ci-repro, same scope note as Addendum 8: a
--scan traces the module import, not a live play session):
- hands.py: 0 findings, 0 warnings, 5 events, neuron normal
  (-0.0844) — identical to the pre-fix baseline.
- fx.py: 0 findings, 0 warnings, 7 events, neuron normal (-0.0882)
  — identical to baseline.
- vision.py: 0 findings, 0 warnings, 26 events, neuron normal
  (-0.0901) — identical to baseline.
- driver.py: the NameError is GONE. The traced run now executes the
  whole module — 77 events collected in-process (44 ASSIGN incl. the
  ctypes `_fields_` class-body assignments, 8 FUNCTION_CALL/ENTER
  and 8 CALL_END/LEAVE pairs, 1 IF_TEST) — and terminates at
  driver.py's own `if __name__ == "__main__": sys.exit(main())`
  entry with SystemExit exit code 2, because main() is an argparse
  CLI whose required positional `rom` is not supplied. A direct
  untraced `python3 driver.py` with no arguments exits 2 the same
  way, so the tracer is now faithful to the real run; the CLI
  surfaces that SystemExit line instead of a scan document. This is
  a separate, pre-existing tracer semantic (it execs the target as
  __main__), NOT the ctypes bug, and no scan-document numbers are
  claimed for driver.py. Stated plainly: of the four files, three
  scan clean end-to-end and driver.py's tracer crash is fixed, with
  its scan terminating at the program's own CLI entry exactly as an
  untraced run does.

## Addendum 10 — 9E9F CLEARED, east exit to 9F11 (11 Dec 2026, Andy's order "lets see if you can get past 9e9f", SNES9x VOLT chat)

The block was never the west C-mass. Key facts established live:
- PLM $EF23 at tile (69,41) is the MORPH BALL itself (item PLM list), already collected (items $09A4 = 0x4).
- The west C-mass (cols 51-63, rows 40-43, type C shot blocks, BTS 09) does not break from the east face: point-blank shots spawn the projectile INSIDE the block (spawn (1009,694) in tile (63,42)) where it freezes as a dud, and shots from further east in earlier sessions were fired facing EAST (sub72 save faces east) or with name-keyed script dicts (run_frames scripts take button IDs, not names — name sets are silently no-ops).
- The real route is EAST under the cage: lone type-C shot block at tile (77,44) plugs the row-44 morph tunnel under the cage (cols 74-84). Standing gun (Y 694, row 43) hits the cage wall; a CROUCHED shot (Samus at (1211,699)->704) at row 44 broke it on the 3rd shot. Continued DOWN pressure morphed her, she rolled the tunnel east to x1339, stood, walked/hopped east past the elevator shaft to the east door at x~2029, shot it, room transition fired.
- Verified settled result (states/volt_past_9e9f.state, reloaded and run 120 frames): room 0x9F11 (Construction Zone), Samus (43,139), game state 8, ENERGY 99/99, items 0x4 (Morph Ball). No damage, no deaths.
- Intermediate checkpoints: states/volt_tunnel_open.state (tunnel shot open, morphed at (1211,713)), states/volt_tunnel_east.state (tunnel east end, (1339,713)), states/volt_east_door.state (east door face, (1981,651)).
- Driver lesson (again, sharper): run_frames() script dicts take numeric button IDs only; hold() takes names. Two of this session's failed shot tests were name-keyed scripts — no-ops, not game refusals.

## Addendum 11 — 9F11 descended, MISSILES acquired, return climb parked at Floor B (11 Dec 2026, Andy's "continue on", SNES9x VOLT chat)

- 9F11 (Construction Zone) descent: down-shots (jump + DOWN+X in air) broke the row-10 bridge (tile (6,10)) and row-12 plug (tile (7,12)); dropped the west shaft, morph-rolled the row-25 tunnel under the pillar, exited the bottom west door to A107.
- A107 (Chozo missile room): jump shot broke the orb (tile (4,7): C -> B), missile tank collected. MISSILES 5/5, ENERGY 99/99.
- ITEM MESSAGE LESSON (load-bearing): the "MISSILE" acquisition message dismisses with START, in-session only. A state saved while the message is up (states/volt_missiles.state) reloads with the message PERMANENTLY stuck — no button dismisses it, frames byte-identical, jumps dead. All "stunted jump" states this session (row21/onplatform descendants of volt_missiles) trace to that corrupted save. Clean chain rebuilt: states/volt_missiles_clean.state (A107, 5/5, message dismissed via START before saving; jump verified 139->84).
- Return climb (clean chain, all verified live): A107 east door -> 9F11 bottom alcove -> morph roll under pillar -> shaft-base jump through the row-21 gap (drift west) -> row-21 floor -> running jump east over the shaft -> west jump onto the row-16 platform (from east segment, start x~212). Checkpoints: volt_9f11_bottom_clean / volt_9f11_row21_clean / volt_9f11_eastseg / volt_9f11_onplatform_clean / volt_9f11_ledge_clean.
- OPEN PROBLEM — Floor B (row-12 slab) crossing, platform -> top chamber: the slab is 48 px above the row-16 platform; Samus's standing box nearly fills it, so any jump from the platform bonks the slab underside (measured rise 8-15 px at every platform x). Row-12 gaps at cols 4-5 (west) and 10-11 (east); east gap is capped by row-11 copy tiles (jump from platform east rises only to y220). West gap IS passable: from the west ledge (feet 288) a spin jump east rises through it (apex centre y188) but she slides down the col-6 face (pose 0x19 spin, x pinned 91, ~27 frames) and drops east onto the platform. Wall-jump stance pose 0x51 was observed once in the bottom shaft (contact at (155,344) while rising, A held) but launches were weak (~24 px) and the stance never engaged on the gap face. Next attempts should target: wall jump off the col-6 face during the slide, or a braked gap jump landing the row-12 west segment (cols 0-3, top y192).
- Pink door (9F11 top east, needs missiles) still ahead once Floor B is crossed; beyond it 9F64.

## Addendum 12 — framepair brick + Andy's freeze ruling (11 Dec 2026, ~19:40 AEDT, voice)
- Benchmarks (measured live): core steps 908 fps (600 frames in 0.66 s vs the game's 60 fps); frame_rgb 28.1 ms; save_screenshot PNG 32 ms; vision.report (RAM) ~0 ms. The emulator is not the bottleneck — Samus's image looks are.
- framepair.py built at Andy's order ("start basic, two frames together"): captures frame A, runs an input batch, captures frame B, stitches side by side (yellow divider) into ONE PNG — one look reads the whole move.
- Acceptance test (test_framepair.py): 4/4 PASS — geometry (516x224 pair from 256x224 frames); idle pair mean abs diff 0.260 (< 2.0); move pair (RIGHT x14) 1.025 (> 1.0); determinism — identical sha256 across runs.
- ANDY'S RULING: frame pair is enough for now. NO random experimentation on the perception layer until he has a clearer abstract in his head — unknown territory, and he does not want the build messed up before it goes to GitHub. Further perception work waits for his design.

## Addendum 13 — T2 intent motor built and verified locally (12 Dec 2026, Andy's tap, SNES9x VOLT chat)

- Leia Intent Motor Library stage T2 implemented in hands.py: walk_to_x / brake / stop as closed loops over WRAM position reads, micro-batches under the T1 contract, intent receipts in the session log, statuses ok / failed_blocked / failed_fell / failed_budget / rejected_invalid, budgets capped at INTENT_MAX_FRAMES=1800. NOT pushed; VERSION stays 0.5.
- test_t2_motor.py: 11/11 PASS (6 stub contract tests + 5 live on volt_9f11_onplatform_clean.state read-only: walk left ok (126,235) 32f; walk right ok (147,235) 45f; brake and stop end in measured standstills; edge walk failed_fell).
- Controller lessons measured live: bang-bang stepping oscillates around the target (600-frame budget burned); a released Samus at full walk speed coasts ~14 px in 6 frames (slid off the platform east edge 151->165) — arrival must counter-hold, not release.
- Incidental fix in vision.py: the retro_get_memory_data restype guard checked for None, but an unbound CDLL function defaults restype to c_int, so the guard never fired and Vision only worked when callers set it first (framepair.py pattern). Guard now treats c_int as unset. Leia's wider WRAM-pointer finding stays open.
- Regression baseline-identical: verify_fork 6/6, test_t1_hardening 14/14, test_framepair 4/4. Report: ~/workspace/emulation/t2-motor-report.md.

## Addendum 14 — T2 pushed to GitHub (12 Dec 2026, Andy's order, SNES9x VOLT chat)

- Snapshot push to andyle777/SNES9X-Volt main: commit 76cfdab4 on top of c855afdc (remote head checked first — no divergence; vision.py and logs/verification.md blob SHAs identical at fce81379 and c855afdc; both new files confirmed absent remotely). Exactly 5 files: hands.py, vision.py, test_t2_motor.py, t2-motor-report.md, logs/verification.md. Verified 5/5 by blob SHA fetched back vs local copies. Sync record appended (3 entries). VERSION still 0.5.

## Addendum 15 — T3 intent motor built and verified locally; Floor B attempted, not crossed (14 Dec 2026, Andy's order, Mission Control chat)

- Leia Intent Motor Library stage T3 implemented in hands.py: jump_arc / spin_jump / wall_jump / land_at as closed loops over WRAM reads, T1 micro-batch contract, intent receipts, budgets capped at INTENT_MAX_FRAMES=1800. Spin state read from existing instrumentation only: byte 0 of vision pose_raw ($0A1C) — 0x19 spin right, 0x1A spin left, 0x84 wall kick (right-hand wall), all verified live. vision.py NOT modified (perception freeze held).
- CORRECTION to Addendum 11: pose 0x51 is NOT a wall-jump stance. Frame-by-frame traces (14 Dec 2026) show it belongs to the normal-jump family (rising and falling in normal jumps; a from-standstill jump rises as 0x30 first) and overlays wall contact while A is held. The Addendum's "stance" observation was a normal jump beside a wall; its "weak launches" were ordinary jump drift. Leia's spin-first mechanics were right; the stance reading was not.
- test_t3_motor.py: 15/15 PASS (11 stub contract checks incl. no-spin and no-kick failure branches, + 4 live on the clean checkpoints read-only: jump_arc slab bonk failed_blocked apex_rise 8; spin_jump LEFT ok spin_verified end (69,299); wall_jump RIGHT from ledge ok kicks 1 kick_y 266 apex_y 195; land_at(110) ok end (109,235)).
- Regression baseline-identical: test_t2_motor.py 11/11, test_t1_hardening.py 14/14, test_framepair.py 4/4, build/verify_fork.py 6/6, build/test_sight.py ALL SCENE ASSERTIONS PASSED.
- Controller lessons measured live: kick A-press eaten during the first ~3 away frames of the turn; A is the jump throttle everywhere (early release cuts engage jump to ~0 px; a 1-frame kick tap shows 0x84 with ~0 px launch vs 76 px held); steering toward the wall mid-rise kills the rise (18 px vs 76 px holding away); 16 px-tall walls need a 2-frame contact count; contact counts only in the spin pose for that wall; kick judged at its apex, not the 16 px threshold; a fall > 4 px below the kick point blows the kick (a later rise is a landing re-jump, not claimed); the engage aborts if she leaves the start floor before a grounded jump triggers. Baseline jump ~24 px standing / ~31 px run-up (no items).
- FLOOR B PROOF ATTEMPT (from volt_9f11_onplatform_clean.state, T3 primitives): wall_jump RIGHT from the ledge ok (kicks 1, kick_y 263, apex_y 195, end (69,196)); wall_jump LEFT chained ok (kicks 2, kick_y 225, apex_y 195, end (88,196)); land_at(40) settled back on the ledge (43,267), ENERGY 99/99. NOT CROSSED: tile-verified geometry (vision.tile_type; the earlier decompressed-map row alignment was off) puts the top floor surface at y160 (standing centre ~139) with a solid layer at tile row 11 (y176-191) capping every shaft rise at centre 195 — a ~56 px shortfall no chain of the current primitives closes. Alternative routes probed (dash jump off the platform, gap spin jumps, kicks at every measured height) hit the same ceiling. No new checkpoint earned; the three clean checkpoints untouched. Report: ~/workspace/emulation/t3-motor-report.md.

## Addendum 16 — T3 pushed to GitHub (14 Dec 2026, Andy's order, Mission Control chat)

- Snapshot push to andyle777/SNES9X-Volt main: commit 1c888d38 on top of 76cfdab4 (remote head checked first — no divergence; both new files confirmed absent remotely). Exactly 4 files: hands.py, test_t3_motor.py, t3-motor-report.md, logs/verification.md. vision.py NOT in the push (unmodified; perception freeze held). Verified 4/4 by blob SHA fetched back vs local copies. Sync record appended (4 entries). VERSION still 0.5. This addendum was appended after the push and rides the next one, per the Addendum 14 pattern.


## Addendum 17 — T4 intent motor (cross_door) built and verified locally; NOT pushed (14 Dec 2026, Andy's order, Mission Control voice call)

- Leia Intent Motor Library stage T4 implemented in hands.py: cross_door(direction, max_frames=900, settle_frames=6, stall_after=10, allow_missile=True) — horizontal doors only (UP/DOWN rejected_invalid: no vertical door is reachable from Andy's checkpoints; 9E9F's entrance hatch is one-way). Closed loop over WRAM reads (position + report() room id / game state + u16($09C6) missile count, all pre-existing vision reads); vision.py NOT modified, perception freeze held. Phases: drive to an x-stall at the door face → opener shot cycles with advance tests → ride the transition hands-off (game state 11 for ~115-125 frames, measured) until room id changed AND game state 8 → _settled() standstill proof. ok requires BOTH the changed room id AND the measured standstill.
- Crossing pattern measured live BEFORE coding (build/t4_probe2.py): all four reachable doors take exactly two shot cycles — shot 1 opens the cap, she advances ~17 px into the doorway and stalls at its inner edge; cycle 2 carries her through. Mechanism of the second stall not pinned down (cap animation vs second cap layer); the loop is built on the pattern, not a theory.
- Probe lesson (build/t4_probe.py, the failed first probe): backing off by holding AWAY from the door turns Samus around — 222 shots fired the wrong way, no door opened. The intent fires from the stall point, facing the door. Addendum 10's point-blank dud lesson applies to type-C shot BLOCKS, not door caps: caps open from face shots, 4 of 4 doors.
- Weapon determined behaviourally, never from a door table: beam cycles that advance = beam door; two consecutive no-advance beam cycles escalate to ONE missile cycle; a missile that opens it is the opener of record with missiles_before/after in the receipt; nothing advancing after six beam cycles + the missile attempt = failed_blocked with door "undetermined" (never guessed). SELECT selects missiles in this save's config — verified live (scratch session: unselected fire = beam, count stays 5; SELECT + fire = count 5 -> 4). After a missile cycle the intent SELECTs again to deselect (only missiles owned), so later beam cycles stay beam.
- test_t4_doors.py: 14/14 PASS (8 stub door-world checks: rejection paths, beam door ok, missile door ok via escalation at exactly one missile 5->4, empty-rack and escalation-off failed_blocked/undetermined, plain-wall failed_blocked with the escalation missile accounted 5->4, tiny-budget failed_budget; 6 live: 9F11 west door -> 9E9F ok beam 242f end (1992,651); 9E9F east door -> 9F11 ok beam 236f end (55,139); A107 east door -> 9F11 alcove ok beam 276f end (55,395) missiles 5->5; alcove -> A107 ok beam 238f end (200,139); A107 west no-door failed_blocked undetermined 435f missiles 5->4 in-session; 10-frame budget failed_budget). ENERGY 99/99 at every live check, no deaths.
- NO missile door exercised live: the only one in the reachable rooms (9F11 pink east door -> 9F64) sits beyond Floor B, uncrossed by T3 — stated plainly, not manufactured. The 9F11 -> A107 direction from the upper room is morph-gated (row-25 tunnel; morph is a separate unbuilt primitive); the door pair itself was crossed both ways from the A107 side.
- Rapid fire / charge (Andy's question): rapid fire is composable at the batch layer (1-frame-granularity press/release batches; the Power Beam fires once per press, no auto-repeat on hold — the game's ceiling, not the harness's). Charge is UNTESTABLE in this run: items $09A4 = 0x0004 (Morph Ball only) + Missiles 5/5 — no Charge Beam item, so holding X cannot charge. No charge mechanics built.
- Regression baseline-identical: test_t1_hardening.py 14/14, test_t2_motor.py 11/11, test_t3_motor.py 15/15, test_framepair.py 4/4, build/verify_fork.py 6/6, build/test_sight.py ALL SCENE ASSERTIONS PASSED. Checkpoints byte-identical after all work (sha256: volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…). No scratch states saved; probes/tests load-only. NOT pushed to GitHub — the push is Andy's separate order. VERSION still 0.5. Report: ~/workspace/emulation/t4-doors-report.md.

## Addendum 18 — T4 spec-compliance pass (14 Dec 2026, second dispatch; the original work order's requirements take precedence over Addendum 17's landed behaviour where they differ)

- Addendum 17 recorded the T4 build as complete; it was not pushed. A spec pass against the original work order found three gaps and closed them, all inside cross_door in hands.py (driver.py and vision.py untouched; the perception freeze held):
- STAGE FIELD. Every cross_door receipt now carries "stage" — "approach" (driving, no opener cycle yet), "open" (opener cycles), "transition" (riding the scroll), "arrival-verify" (the settle proof) — naming the phase the intent ended in. A tiny budget fails at "approach" (10 frames, both test layers); the insufficiency refusal and the undetermined verdict end at "open"; a wrong expect_room ends at "transition"; every "ok" ends at "arrival-verify".
- EXPECT_ROOM. cross_door gains expect_room=None (last parameter). A crossing into any room other than expect_room is "failed_blocked" at stage "transition", with end_room reporting where she actually arrived (stub-verified: door to 9E9F with expect_room A107 -> failed_blocked, end_room 9E9F). expect_room equal to the start room, out of range, or non-integer is rejected_invalid, zero frames. All four live crossings were re-run with expect_room set and passed with the same rooms/frames as Addendum 17.
- MISSILE COST MODEL. A pink/red door costs 5 missile hits (MISSILE_DOOR_COST = 5) — the whole current rack. Addendum 17's escalation fired ONE missile cycle, which could never have opened a real pink door (1 hit, no advance, read as "not missile-openable"). The escalation is now a ladder of up to 5 missile cycles that stops at the first cycle which advances her — a door that opens on one hit still spends one. At the escalation point (two consecutive no-advance beam cycles), a rack below the cost returns the hard refusal "rejected_insufficient_ammo" with ZERO missiles spent. Trade-off, stated plainly: at a plain wall with a full rack the ladder now spends all 5 in-session before failed_blocked (Addendum 17 spent 1). That is the honest price of telling a pink door from a wall behaviourally; checkpoints are load-only, so the run's missiles are untouched.
- CORRECTIONS TO THE LANDED TEST FILE: test_t4_doors.py's expectations were updated where the corrected model changes them (the file's checks, not Addendum 17's record, which stands as written): stub wall and live A107-west checks now expect missiles 5 -> 0 (was 5 -> 4); stub "missile door, empty rack" now expects rejected_insufficient_ammo (was failed_blocked). The landed stub missile-door check still passes at 5 -> 4: that stub world opens on the first missile, and the ladder stops there.
- NEW SPEC SUITE: test_t4_door.py (18 checks) — an hp-model stub world (beam door = 1 beam hit, missile door = 5 missile hits, cross-kind hits useless, plain wall never opens) plus live checks: the four crossings with expect_room asserted; the refusal live against the beam-proof block formation on 9F11's top floor from volt_past_9e9f (stalls at (59,139); rejected_insufficient_ammo, stage "open", M 0 -> 0, 142 frames); the full ladder at A107's west wall (failed_blocked, door "undetermined", M 5 -> 0, 679 frames); a tiny budget (failed_budget, stage "approach").
- THE PINK DOOR ITSELF: still no live proof, and none was possible — dev probe build/t4_dev3.py confirmed the top floor east is barred at x=59 by a block formation (solid tiles at row 8 cols 4-5, C shot blocks behind them) that a no-jump intent cannot pass, and Floor B (Addendum 11) remains uncrossed. The missile-door path is proven in the stub layer (the ladder opens a 5-hit door; racks of 4 and 0 are refused at the escalation point, spending nothing), and the refusal is proven live. No checkpoint missiles were spent forcing the pink door.
- RESULTS (all run 14 Dec 2026, after the pass): test_t4_door.py 18/18 PASS (11 stub + 7 live); test_t4_doors.py 14/14 PASS (8 stub + 6 live); regression baseline-identical — verify_fork 6/6, test_t1_hardening 14/14, test_t2_motor 11/11, test_t3_motor 15/15, test_framepair 4/4, test_sight ALL SCENE ASSERTIONS PASSED. ENERGY 99/99 asserted in every live check of both T4 suites. Andy's three checkpoints verified byte-identical (md5) after all work: past_9e9f d7268afbc28513b8000e2cb075db317e, missiles_clean 490e5cc4890a0c49745df92cf532b3e2, onplatform_clean fca899eeafcb537ab537da12dce0c41f. NOT pushed — the push is Andy's separate order, as with Addendum 17. Report: ~/workspace/emulation/t4-door-report.md.

## Addendum 19 — T5 deterministic replay / regression built and verified locally; NOT pushed (14 Dec 2026, Andy's order, Mission Control chat)

- Leia Intent Motor Library stage T5 implemented as ONE new file, replay.py — hands.py, driver.py and vision.py all unmodified (vision read only through its existing report()/u16() surface; perception freeze held, no exception needed). record() loads a state (load-only), runs the standard 30-frame settle, and issues an op stream (intent calls with args, or raw batches) through a fresh Hands session, capturing the starting state's path + sha256 and, per op, the relative issue frame and the measured outcome (status, frames advanced, start/end pos, world snapshot: room/x/y/energy/missiles/game state, plus intent extras when present — stage, door, missiles before/after, end_room, apex, kicks, spin_verified). replay() re-issues the stream with the CURRENT intent code and diffs every outcome field-by-field; verdicts pass / diverged (index + field + expected vs actual) / rejected_state_mismatch / rejected_invalid_recording. Recording is at OP level, not batch level, on purpose: intents compile down to batches, so a batch replay would reproduce an old intent's batches even after its code changed — op-level replay is what makes a behaviour change surface as a diff.
- DETERMINISM EVIDENCE: platform session from volt_9f11_onplatform_clean (start (149,235), 9F11, M5): walk_to_x(110) ok 56f, walk_to_x(147) ok 36f, jump_arc failed_blocked 29f (slab bonk — failure receipts replay identically), spin_jump LEFT ok 51f end (94,235), stop ok 8f — 180 frames; recorded twice, recordings deep-equal; replayed twice (second on a fresh core instance), both pass, 0 divergences. Door session from volt_past_9e9f (start (43,139), 9F11): cross_door LEFT expect 9E9F ok 242f, stop ok, cross_door RIGHT expect 9F11 ok 236f, stop ok — 494 frames, ENERGY 99/99; the 242/236 counts match Addenda 17/18's separate-process measurements. Banked artifacts: recordings/t5_platform.session.json, recordings/t5_doors.session.json (the doors file replayed from disk: pass).
- DIVERGENCE PROOF (test_t5_replay.py): tampered op arg (walk target 110 -> 140) caught at index 0 (frames_advanced 56 vs 15); tampered recorded outcome (op 1 status rewritten) caught at index 1, field status; unknown intent (op renamed to morph — unbuilt) flagged at index 1 as __execute__, not run; platform recording replayed against volt_missiles_clean.state -> rejected_state_mismatch with ops_checked 0 and the core frame counter provably unchanged (2442 -> 2442) — a wrong-state replay can never false-pass.
- test_t5_replay.py: 12/12 PASS (all live, no stub layer). Regression baseline-identical: build/verify_fork.py 6/6, test_t1_hardening.py 14/14, test_t2_motor.py 11/11, test_t3_motor.py 15/15, test_t4_doors.py 14/14, test_t4_door.py 18/18, test_framepair.py 4/4, build/test_sight.py ALL SCENE ASSERTIONS PASSED.
- Checkpoints byte-identical before/after (sha256: volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…). No scratch states saved — record/replay never write states. NOT pushed to GitHub — the push is Andy's separate order. VERSION still 0.5. Report: ~/workspace/emulation/t5-replay-report.md. This completes Leia's T1–T5 Intent Motor Library sequence; the only listed primitive never built is morph (never assigned a stage of its own).

## Addendum 20 — VOLT 0.5 full audit: T1–T5 tested against the standing concerns; three patches landed locally, NOT pushed (14 Dec 2026, Andy's order, Mission Control chat)

- SCOPE AND BASELINES. All seven standing concerns tested. Pre-audit local tree verified identical to GitHub head 4428fac5 by blob SHA on every checkable file (hands.py f83f1350…, replay.py eaf9b1d0…, tests, reports, recordings, this log) — no local/remote divergence. Baselines before any patch: verify_fork 6/6, T1 14/14, T2 11/11, T3 15/15, T4_doors 14/14, T4_door 18/18, T5 12/12, framepair 4/4, sight ALL SCENE ASSERTIONS PASSED. Probes: build/audit_c1*.py … audit_c5.py. Report: ~/workspace/emulation/audit-0.5-report.md.
- CONCERN 1 (walk_to_x failed_fell trips on slopes) — REPRODUCED AND PATCHED. From the onplatform checkpoint, walk_to_x(50) returned failed_fell at (78, 244) after 38 frames, mid-slope. Ground truth measured: the 9F11 platform is a hilltop — west slope y235→267 (32 px) over x≈102→58 with continuous ground (grounded dy ≤ +4/frame), ledge y267 west to a wall at x37 (no walk-off edge); east slope descends 80+ px continuously. A genuine fall (9E9F plateau, scratch state) drops 115 px with dy accelerating +1→+6 and no dy=0 frame while airborne. Three candidate discriminators were measured and REJECTED with evidence: pose byte (0x29/0x2A covers both slope descent and falling; the full $0A1C block's byte 3 reads 06 in both), release probe (she SLIDES on steep slopes when released: +2/+3 per frame for 18 frames down to y299 from (69,252)), reverse-drive probe (driving back up-slope does not arrest descent: net dy +13/+20 over 6 frames, vs +16 in a genuine fall). Landed rule, in walk_to_x only: the reference level ratchets to any level she stands vertically still on for 3 consecutive reads; a descent past the 8 px band convicts failed_fell only at free-fall speed (|dy| ≥ 5 px/frame, rate-normalised over the read interval — terrain never exceeds +4 in any trace; a real fall passes +5 at ~64 px of drop, terminal +5..+6). Stated blind spot, measured not hidden: a fall short enough to land before reaching +5 px/frame (roughly < 60 px) reads as terrain; the receipt's end_pos always reports the true level. T2's live "edge walk" check encoded the defect (she never falls on that walk) and was corrected per the Addendum 18 precedent to expect ok at the ledge; two stub checks added (slope descent ok; mid-walk fall at a real terminal rate 6 px/frame is failed_fell — the stub's fall rate was corrected 2→6 to match measurement). T2: 11/11 → 13/13.
- CONCERN 2 (jump_arc rise-0 off a clean stance) — REPRODUCED AND PATCHED. Mechanism proven by isolation: A held through a jump and landing, still held when jump_arc is called → failed_blocked, apex_rise 0 (the jump press is edge-triggered; the caller's stale hold consumed the edge before the call). A 2-frame release before the call restored the full rise (111 px). The door-tile site itself did NOT reproduce (jump_arc ok, rise 104, twice from (1400, 683)); both revalidation occurrences followed session A-batches, matching the proven mechanism. Patch: Hands tracks the last executed button set at the execute() choke point (_held); new _fresh_press("A") releases 2 frames only when A is actually stale-held — zero frame cost otherwise — called at jump_arc entry and at spin_jump entry (spin_jump's run-up normally guarantees the edge; runup_frames=0 did not). wall_jump needed no guard (its engage/turn phases hold A up ≥ 3 frames before any press, by construction). Regression check added to T3 ("live: jump_arc with A pre-held still jumps": bonk rise 8, not 0). T3: 15/15 → 16/16. T5 banked replays unaffected (the guard never fires in those streams — verified, T5 still 12/12).
- CONCERN 3 (first wall_jump engage from mid-channel exits and falls) — REPRODUCED, NOT PATCHED (engage-envelope property, as the revalidation itself assessed). From sub58_9e9f via spin_jump LEFT (lands (1367, 683)), wall_jump LEFT ran west, jumped at (1350, 683), pressed into a 15 px rise, slid off the structure's west face and landed on the chamber floor: failed_fell, 0 kicks, end (1300, 699) — the intent's designed verdict for "wall never engaged, grounded below start"; the receipt was honest throughout. Direct wall_jump RIGHT from the same state: ok, 2 kicks, end (1410, 580). No behavioural patch: the intent cannot see walls (contact is kinematic), and the failure is start geometry, not a kick defect. Two small changes only: (a) wall_jump failure receipts now record kick_y at fire time and apex_y on the blown/weak-kick paths (variant B had shown kicks=1 with kick_y/apex_y absent — a receipt that counts a kick owes its evidence; variant B now reports kick_y=589, apex_y=589, i.e. a zero-rise kick); (b) the engage envelope is documented in wall_jump's docstring.
- CONCERN 4 (fx velocity assumes 1 update/emulated frame) — CONFIRMED, REPORT ONLY (perception freeze; nothing patched, ChangeGate untouched). Same deterministic run (plateau state, hold RIGHT: run, 115 px fall, land) fed to fx.VectorTracker at three sampling rates: every frame — Samus's track id stable, peak vy 5.4 px/update (the true terminal rate); every 6 frames — peak vy 24.4 px/update (~4.5× true); every 12 frames — peak vy 39.1 px/update (~7× true). Association (max_disp 64) held at these rates on this run, but the margin is arithmetic: at the measured terminal 5.4–6 px/frame, a sampling interval of ~11–12 frames puts per-sample displacement past the 64 px gate, after which the track dies and respawns (new id, velocity and confidence reset). Age and coast budgets likewise count updates, not frames. ChangeGate status: still at its frozen untuned defaults (threshold 1.0, stuck_after 30); Andy's saved tuning direction remains unapplied by his ruling; no experiments run.
- CONCERN 5 (T5 determinism proven only for 674 frames / 9 ops) — EXTENDED, HOLDS. Two longer streams recorded with replay.py and put through the suite's own method (record twice deep-equal; replay twice, second on a fresh core): platform-extended (banked 5 ops + 9 more: middle-floor walks, jump_arc, brake, raw batches, spin_jump RIGHT, stop, walk) = 14 ops / 475 frames; doors-extended (3 full 9F11↔9E9F round trips = 6 cross_door + 6 stop) = 12 ops / 1,494 frames, all ok. Combined 26 ops / 1,969 frames (2.9× the baseline on both axes): re-record deep-equal True for both, 0 divergences in all four replays. Banked as recordings/audit_c5_platform.session.json and recordings/audit_c5_doors.session.json. (An earlier doors run from the wrong start state — volt_missiles_clean in A107 instead of volt_past_9e9f — was also deterministic but not comparable; it was replaced by the corrected recording and is noted in the report for honesty.)
- CONCERN 6 (pink/missile door live-unproven) — STATE OF PLAY RE-CONFIRMED, unchanged. Live refusal: from volt_past_9e9f with an empty rack, cross_door toward the pink door returns rejected_insufficient_ammo at stage=open, M 0→0, end (59, 139) — the approach is barred by beam-proof blocks at (59, 139) and the intent refuses rather than spending. Stub-proven: the 5-hit ladder opens a missile door (opener=missile, M 5→0); racks of 4 and 0 are refused with 0 spent. No live 5-hit opening exists or is reachable from the checkpoints (the door is beyond Floor B, still uncrossed on foot). Nothing forced.
- CONCERN 7 (anything else surfaced) — three items. (a) The wall_jump receipt-evidence gap, patched under concern 3. (b) Observation, not a defect: jump intents assume a grounded start; jump_arc called while she is already airborne (caller's own pre-held A had launched her before the call — probe artifact during the audit) produces receipts measured from the airborne start (rise 40, failed_fell on landing at the true floor). Callers should call from a grounded read. (c) The pose block ($0A1C) cannot separate slope descent from falling (byte-level evidence under concern 1) — recorded so no future stage wastes probes on it.
- FINAL REGRESSION (after all patches): verify_fork 6/6, T1 14/14, T2 13/13, T3 16/16, T4_doors 14/14, T4_door 18/18, T5 12/12, framepair 4/4, sight ALL SCENE ASSERTIONS PASSED. No baseline moved except the two intended suite growths (T2 11→13, T3 15→16). Checkpoints byte-identical before/after (sha256: volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…; mtimes still 11 Dec — load-only held). Scratch state used read-only from the T3 revalidation (volt_t3reval_e_plateau.state, volt_t3reval_c_floor.state, sub58_9e9f.state, volt_t3reval_h_channel.state not needed); no new states saved. ENERGY 99/99 throughout. Files changed locally: hands.py (walk_to_x fell rule, _held/_fresh_press, wall_jump receipt fields + docstring), test_t2_motor.py (corrected live expectation + 2 stub checks + stub fall rate), test_t3_motor.py (1 regression check), recordings/audit_c5_*.session.json (new), build/audit_*.py (probes, new), this log. NOT pushed to GitHub — the push is Andy's separate order. VERSION still 0.5.

## Addendum 21 — T6: Morph Ball and Contact Physics landed locally, NOT pushed (14 Dec 2026, Andy's authorization 13:12 AEDT, Leia's proposal in leia-review-2026-12-14.md)

- PART 1 (morph primitives) — LANDED. hands.py gains morph(), unmorph(), roll_to_x() in the library's style; every transformation verified from game state, never from the input: movement type $0A1F (pose block byte 3: standing 0, running 1, jump 2, spin-at-contact 3, crouch 5, ball-ground 4, ball-air 8, ball-shift 15) AND Y radius $0B00 (standing 21, crouch 16, ball 7) must both say ball. Centres on one floor (feet y160): standing 139, crouch 144, ball 153. $0AFE is a constant 5 — measured, rejected. morph(): DOWN taps closed-loop (counts measured per entry: 2 from standing, 1 from crouch-exit, 2 in air, 1 mid-kick-rise); grounded entries poll through the shift hop to movement 4 (airborne=False), airborne entries return at first verified ball (airborne=True). unmorph(): UP -> crouch (persists indefinitely, no auto-stand), second UP -> standing; the no-headroom refusal is a distinct status failed_no_headroom (ball verified unchanged through 3 UP taps; live mid-tunnel refusal: 90 frames, still ball at (1251,713)). roll_to_x(): verified-ball precondition (standing -> rejected_invalid, 0 frames); ball physics measured — top roll ~3.3 px/frame, a released ball stops dead (0 px coast over 60 frames) so arrival brakes by RELEASE alone; slopes read movement 8 in ball form, so groundedness uses the y trace with walk_to_x's ratchet + >=5 px/frame conviction carried over unchanged. Live: flat rolls (43,153)->(180,153)->(59,153); west-slope roll ok at (50,281).
- PART 2 (replay integration) — LANDED. replay.py allowlist += morph, unmorph, roll_to_x; evidence keys += move_type, y_radius, form, airborne. Recorded morph session [morph, roll_to_x(180), roll_to_x(60), unmorph] from volt_past_9e9f replays to pass twice (second on a fresh core). Fixture note: T5's unknown-intent check used the name "morph" (unbuilt at T5 time); T6 built it, so the fixture now uses "moonwalk" — semantics unchanged (unknown intents flagged, not run), T5 back to 12/12.
- PART 3 (discriminator experiment) — REPORT-ONLY, RATCHET STANDS. Leia's bytes sampled at intent-terminal cadence (2-frame boundaries; 1-frame control probe too) across the 9F11 slope descents (west 32 px, east 80+ px), the genuine 115 px fall, and flat walking: $0DC6/$0DC7/$0DBA read 0 in 100% of samples (140 at 2-frame cadence + 190 frames at 1-frame cadence) — per-frame transients, dead at our sampling. $0B36 reads 2 descending in BOTH slope and fall (0 level). Native Y speed ($0B2C/$0B2E, 16.16 fixed point) grows on the identical gravity curve (+0.109375 px/frame^2) in both: slope 2.41 px/frame at ~30 px drop vs fall 2.63 at ~34 px; suite re-measurement: both exactly 2.40625 at 28 px drop, fall 4.8125 at 100 px. A slope descent is a caught fall in this engine; no separation exists at hands' sampling. No discriminator landed; T2 suite unchanged; the experiment's assertions live on as a T6 live check.
- PART 4 (airborne morph + Floor B + tunnel) — COMPOSITION PROVEN, FLOOR B NOT CROSSED. morph() at wall_jump's apex return: ok, airborne=True (movement 15->8, radius 7). Measured interactions: morphing mid-kick-rise truncates the kick (the taps release A, the jump throttle — min centre 241 vs the kick's 195); holding RIGHT+A+DOWN never morphs. Floor B: 9F11 row 10 (y160-175) is solid across all 16 columns (types 8/C/8); underside y176 caps the centre at 176+radius — standing 195 (T3), spin 188, ball a theoretical 183 that is unreachable because the kick apex is a standing-form 195 and morphing spends the rise; she lands as a ball at (69,313), room unchanged. The barrier is a fully solid tile row, not a hitbox problem. TUNNEL TRAVERSAL PROVEN end to end from volt_past_9e9f: cross_door LEFT (1992,651), bump stall (1477,699), jump_arc (1339,692), step (1275,619), top (1222,571), terraced descent, walk_to_x(1211), crouched shots east clear tile (76,44), morph (1211,713), roll_to_x(1250) ok (1251,713), unmorph failed_no_headroom, roll_to_x(1339) ok (1338,713), unmorph ok standing (1338,699), ENERGY 99/99. Route correction on tile evidence: the barring tile is (76,44) word C19A on a fresh load — NOT (77,44) as Addendum 10 recorded ((77,44) is air in both states); broken-block state is per-room-visit, so a fresh entry re-clears it with crouched shots, as the original run did; before clearing, a ball stalls at its face (x1211).
- REGRESSION AND INTEGRITY. New suite test_t6_morph.py: 18/18 (12 stub + 6 live). Full regression: verify_fork 6/6, T1 14/14, T2 13/13, T3 16/16, T4_doors 14/14, T4_door 18/18, T5 12/12, framepair 4/4, sight ALL SCENE ASSERTIONS PASSED — no baseline moved; the only cross-suite edit is the T5 fixture rename above. Checkpoints byte-identical before/after (sha256: volt_past_9e9f c77d2576..., volt_missiles_clean 832df8dd..., volt_9f11_onplatform_clean 29eb8c3d...) — load-only held; no new save states created. vision.py / perception layer untouched. ENERGY 99/99 in every live check. Files changed locally: hands.py, replay.py, test_t5_replay.py (fixture), test_t6_morph.py (new), build/t6_probe*.py + build/t6_dev*.py (new), t6-morph-report.md (new), this log. NOT pushed to GitHub — the push is Andy's separate call. VERSION still 0.5.

## Addendum 22 — SuperFX Lite Layer FX-0..FX-5 built and verified locally; NOT pushed (14 Dec 2026, Andy's authorization — perception freeze lifted for this subsystem only)

- SCOPE. Leia's IATT design (leia-superfx-lite-design-2026-12-14.md) implemented FX-0 through FX-5. FX-6 / SFL-7 (per-frame WRAM micro-observer) NOT built — not authorized. Files: superfx-lite-spec.md (new, the FX-0 freeze), fx.py (SuperFXLite class + scene_from_vision(); vision_detections() gains ADDITIVE identity keys; VectorTracker retained byte-identical as the anonymous-pool engine), driver.py (one additive counter: world_epoch starts 1, bumped in load_state — every in-tree load path funnels through it), test_superfx_lite.py (new). vision.py / hands.py / replay.py / framepair.py unmodified; ChangeGate still at frozen defaults 1.0 / 30 (asserted by SFL-T28).
- IDENTITY (FX-1). player:samus is minted only from a player-WRAM detection and never enters the anonymous pool; enemy identities are enemy:{world}:{room}:{slot}:{generation} with slot + native ID preserved end-to-end; authoritative detections bypass geometric association entirely (no gate). Lifecycle per the design table: ID change or reactivation retires the occupant and starts a new generation with velocity NOT inherited; complete snapshot retires absent slots; incomplete snapshot marks unobserved with frame-counted coast and never retires. Room transitions bump room_epoch (re-entry is a new epoch) and invalidate room-local histories; a load_state world-epoch bump invalidates ALL histories (proven live: epoch 2 -> 3 on reload, player velocity unknown, observations reset).
- TEMPORAL (FX-2). Absolute emulated frame indices (core.frame_count); measured velocity = displacement / elapsed frames, labelled measured_average, never instantaneous; time-aware EMA alpha_eff = 1-(1-0.5)**dt; frame-based age/coast. Validation before mutation: identical scene idempotent (no artificial ageing), conflicting duplicate / stale frame / malformed / duplicate anchor all rejected without mutation. Discontinuities (deviation from constant-velocity prediction beyond the section-8.2 envelope radius) retain identity and the measured average, withhold the filtered velocity, and invalidate prediction; observed/measured/filtered/predicted are separate fields and predictions never overwrite observations.
- VERIFICATION (FX-4). The ORION matrix was written RED-first (suite failed at import pre-implementation): SFL-T01..T28 = 28/28 PASS; suite total 32/32 with the four live checks. Determinism: an 11-scene trace (crossings, room change, epoch bump) produces byte-identical JSON reports across fresh instances (T25). Legacy compatibility (T26): VectorTracker reproduces its v1 numbers exactly on a fixed trace and consumes the enriched feed unchanged.
- LIVE ACCEPTANCE (FX-5). The audit_c4 experiment re-run with both engines side by side on identical frames (plateau state, hold RIGHT, 115 px fall): legacy peak |vy| 5.4 / 24.4 / 39.1 px/update at 1/6/12-frame sampling (the audit's defect, reproduced exactly); SuperFX Lite peak |measured vy| 6.00 / 4.67 / 4.42 px/emulated frame, with every step's measured velocity equal to vision ground-truth endpoint displacement / elapsed frames within 1e-6 — the design's acceptance condition. Samus's track is player:samus at every sample. Identity isolation live in 9E9F: 15 enemy tracks, all slot-anchored, count equal to vision.enemies(). Benchmarks: 61.1 us per observe() (9 detections, untraced), tracemalloc peak 18.9 KiB over 2,000 scenes, full tracks payload 6,839 bytes JSON (9 tracks + 8 relative rows), live tracks bounded at 25 by construction.
- UNPROVEN, STATED PLAINLY. The prediction-envelope parameters (0.5 px / 0.25 px-per-frame / 0.2 px/frame^2) are uncalibrated defaults — design 8.2 requires empirical calibration, none performed; the discontinuity rule inherits that status. A same-ID enemy replacement entirely between observations may be undetectable (the design's own limit); player/enemy separation is guaranteed by construction and proven. Crowded-room live tracking unexercised (projectiles have no feed yet; the anonymous pool is proven synthetically only). SFL-6 relative-awareness values are formula-verified and determinism-covered, not asserted against a live approach trace.
- REGRESSION AND INTEGRITY. Full regression baseline-identical: verify_fork 6/6, T1 14/14, T2 13/13, T3 16/16, T4_doors 14/14, T4_door 18/18, T5 12/12, T6 18/18, framepair 4/4, sight ALL SCENE ASSERTIONS PASSED. Andy's three checkpoints byte-identical before/after (sha256: volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…) — load-only held; no states saved. ENERGY 99/99 in the live checks. NOT pushed to GitHub — the push is Andy's separate call. VERSION still 0.5. Report: ~/workspace/emulation/superfx-lite-report.md.

## Addendum 23 — Play session with the T6 build: Floor B assault, up-shot discovery, west wall-jump closed (14 Dec 2026, Andy's order, SNES9x VOLT chat)

All work load-only from states/volt_9f11_onplatform_clean.state (M 5/5, E 99/99 throughout, no deaths, no states saved). Session id "play-14dec".

- UP-SHOT DISCOVERY (corrects an 11 Dec misread): C shot blocks BREAK from below. A standing aim-up shot's projectile freezes inside the tile at (147,204) for ~10 frames — recorded on 11 Dec as a "dud"; it is the break registering. One shot breaks the row-12 block, a second shot through the hole breaks row-10. Two shots per column, verified by tile_type (c -> 0) at cols 8 and 9 from the platform, and at cols 10 and 11 from the east floor (projectiles pass the row-11 slope-copies). A four-column channel (row 10, cols 8-11) was opened in a single session.
- DRIFT ARC (best Floor B attempt): full-speed run east, take off at x132, LEFT+A from the first airborne frame — apex centre 156 at x133, feet 177: 17 px short of the 139 centre needed to land on row 10. Killing her horizontal speed early costs more rise than the drift saves; holding RIGHT+A instead caps the rise at centre ~220 (see below).
- WEST WALL-JUMP CLOSED (definitive): the ledge -> spin-east -> col-6 face route was run in four input variants (LEFT+A simultaneous mid-slide; LEFT alone mid-slide; press-in 3f then LEFT; LEFT+A at the stationary hang, (91,188)). Pose telemetry in every variant: 0x19 (spin) flips to 0x1A (plain fall) the frame she presses away; the wall-jump stance (0x51) NEVER appears. The face's upper tile (row 11, col 6) is a type-5 slope-copy, not type-8 solid — the working hypothesis is that the stance check needs solid at her upper sensor. The T3 wall_jump intent from the ledge also failed honestly (2 kicks, kick_y=apex_y=222, zero rise). This route is mechanics-closed, not input-closed.
- EAST RUNNING-ARC CEILING (unexplained, reproduced 3x, deterministic): running arcs east through the opened channel cap at centre ~220 (head y199) from about x153 eastward, then slide east and fall at x~187. NOT enemies: the D87F flyers were off-screen/staged in the instrumented run (slot 0 parked at (-7,205); east group static at x261-263, beyond the wall). NOT the dumped tiles: row 12 cols 10-11 read 00FF/BTS 00 (air) and row 10 was broken open. Suspect: the row-11 slope-copies' collision against an eastward-moving jumper, or the 00FF tiles' physical property in the CRE table — UNPROVEN, recorded as an open question for Leia.
- ENEMY-KILL TEST: NOT achieved — no reachable live enemy from the checkpoints. West flyer despawned off-screen at (-7,205) and never returned; east flyers are staged beyond the east wall (x261-263, static, beam shots from the platform connect with nothing); the deep-hall flyers (y490-506) sit behind a route not found this session (ball roll east from the bottom alcove blocks at x155 — the row-25 tunnel runs west from the shaft base, not east from the alcove; morph/unmorph/roll themselves worked first try under T6).
- Floor B remains uncrossed; the pink door and 9F64 remain unreached; no new upgrade this session. ENERGY 99/99 at every check.

## Addendum 24 — Jump calibration battery (14 Dec 2026, Andy's order on the voice call)

Load-only, traced per frame. Purpose: find what went wrong with jumping in Addendum 23's Floor B attempts.

- STANDING JUMP RISE IS 81 PX, NOT 72. Clean raw measurement, top chamber (volt_past_9e9f, open air): 139 -> apex 58. The long-standing "72" figure was jump_arc's SHAPED arc (the intent releases A on its profile) — the intent under-delivers ~9 px against a raw full-hold jump. Turnaround jump: 77. Short-run jump: 83.
- FULL-RUN JUMP RISE >= 95 PX (bonk-limited): east floor, running west, apex centre 220 from 315 before plateauing under the slab. The audit-era open-space figures (104-111) remain plausible; no reachable room offers an unobstructed full-run apex measurement (top chamber ceiling caps at ~86).
- THE HEAD-199 CEILING IS THE 00FF TILES. Rising Samus stops with her head at y199 under row-12 cols 10-11 (tiles 00FF, "air" by type nibble) in both directions of travel; she rises freely through the BROKEN C tiles at cols 8-9, and projectiles pass the 00FF tiles freely (row-10 cols 10-11 were broken by up-shots through them). So for Samus's body the Floor B channel is only cols 8-9 (32 px) wide, whatever the tile dump says. Mechanism (CRE table property vs one-way collision) unproven; the behaviour is reproduced and deterministic.
- CORRECTED FLOOR B ARITHMETIC: platform centre 235, landing centre 139, rise needed 96. Standing 81 (short 15). Full-run >=95 bonk-limited (short <=1 at that bound; clear by 8-15 if the 104-111 open-space figures hold at full speed in the shaft). Addendum 23's drift arc reached rise 79 because killing horizontal speed early bled jump height — SM jump height tracks horizontal speed through the rise. The remaining problem is speed retention while threading a 32 px shaft, not raw jump power.
- Two of the session's scares were measurement error, not build defects: the "jumps don't fire" result (sess21) sampled after landing; the "rise 8" on the platform at x120 is a correct slab bonk (row-12 underside, unbroken col 7).

## Addendum 25 — Floor B session 2: the 104 px rise is real; crossing is a choreography problem (14 Dec 2026, Andy's order, voice call)

Load-only from volt_9f11_onplatform_clean.state throughout (M 5/5, E 99/99, no deaths, no states saved).

- WESTWARD RUNS OFF THE PLATFORM (triggers 146/148/150, traced): identical arcs — she pins at x133 against the col-7 face and rises vertically, apex centre 156 (rise 79). Takeoff speed is the bind: the platform gives ~20 px of westward runway, she reaches only ~1.5 px/frame.
- EASTWARD RUNS (takeoff press at x128 and x140): liftoff lands at x141-155 regardless (jump startup carries her ~13 px), her head reaches the y199 cap at x~148 — the cap is NOT confined to the 00FF columns 10-11; an eastward spin jump caps at centre 220 from about x148. Westward/turnaround rises through the same columns pass y199 freely. Mechanism unproven (spin hitbox asymmetry is the live suspect; TASVideos notes the somersault hitbox extends farther behind her facing).
- THE 104 PX RISE (the session's find): during a botched reset (walk_to_x(215) dropped her to the bottom floor at (155,395)), the follow-on running jump west rose to apex centre 291 at x~117 — a 104 px rise, cleanly traced, in 9F11 itself. Full-speed jump power >= the 96 px Floor B needs EXISTS in this room. The audit-era 104-111 figures are vindicated; the platform's problem is runway and choreography, not power.
- A deliberate turnaround-jump reproduction on the platform was invalidated by its own prep (the up-shot walks for cols 5-6 stand on the west slope, relocating her to the y315 floor before the attempt). NOT a verdict on the technique.
- STATUS: Floor B still uncrossed. Proven line, not yet executed: open row 10 cols 5-9 + row 12 cols 7-9 (all breakable by up-shots, verified again today), keep col 4 row 10 as the landing pad, enter the platform at full speed carried from the east/bottom floor, turnaround-jump west at the shaft. Next upgrades (pink door, 9F64) still wait beyond it.

## Addendum 26 — P01–P06 measurement battery (14 Dec 2026, Leia's spec, Andy's order)

Load-only throughout (checkpoint sha256 identical before/after: past_9e9f c77d2576…, missiles_clean 832df8dd…, onplatform_clean 29eb8c3d…). Raw core inputs only — no intents. Labs: 9E9F main hall (flat ~650 px, centre y699) via the 9F11 top-chamber west door, and the 9F11 bottom-floor pocket (133,396). Full report: p01-p06-measurements.md. The $0B2C/$0B2E vertical pair decodes exactly as Leia documented; the $0DBC/$0B42/$0B46 horizontal pairs do NOT in this build — horizontal speeds are empirical per-frame Δ(x+subpixel).

- P01 (the headline): native launch velocity DOES NOT depend on horizontal speed. vy set on the press frame is −4.875 px/f at ground speeds 0, 2.75 and 4.75 px/f alike, with a frame-identical gravity decay series (−0.109375 px/f per frame). Unobstructed full-hold rise is 111.094 px in every condition (apex press+45 moving / +46 standing; 44 frames of rise from liftoff). Leia's hypothesis-flag on the speed→height "law" was correct; the law is refuted.
- Every sub-111 rise on record is an artifact: 81 = top-chamber ceiling bonk (vy zeroed from −2.469, head y39); 105 (twice this battery) = bonks at head y272 (platform underside) and head y576 (row-35 tile, col 92 — tile-verified); 104 (Addendum 25's "cleanly traced" full-run) = platform-underside bonk at x≈117, head y272; 77 turnaround and 79 drift arc = clipped (the arc's cap is the y199 body-block, not speed bleed).
- P02: Leia's NTSC constants confirmed exactly — base accel 0.1875 px/f², walk cap 2.75 px/f (reached f18, 16.3 px travelled), dash accel 0.0625 px/f², combined max 4.75 px/f at f38 after 102.3 px of runway; a one-frame step to the base cap at f18 in both modes (native upper-range transition).
- P03: jump cut is total — releasing A zeroes upward velocity on the release frame. Rise by release frame: f5 14.30, f10 35.94, f15 54.84, f20 71.02, f25 84.45, f30 95.16, f35 103.13, f40 108.36, full hold 111.09 px. (jump_arc's old "72 px" = a ~f20 release.) Floor B corollary: A must stay held ≥31 frames.
- P04: liftoff converts ground speed to air speed instantly — air = spin base 1.375 + dash carry only (4.75 → 3.375; walk 2.75 → 1.375). Spin air speed is LOCKED (accel 0.0000 px/f², forward or neutral). Spin reversal: decel exactly 0.50 px/f² through zero, spin re-forms the other way, cap 1.375. Normal-jump air steering: accel ≈0.1875 px/f² to cap 1.25 px/f. Leia's air model (v_air = airbase + carried dash) confirmed in structure and numbers.
- P05: turnaround costs NO jump height — vy0 −4.875 and rise 111.094 px at reversal offsets 0/4/8/12/16/24 alike. Ground skid: decel exactly 0.50 px/f², zero-crossing at f7 after 22.8 px of skid, westward re-accel mirrors the P02 dash curve (−4.75 by f38). Liftoff dx by offset: +3.375 / +2.250 / −1.000 / −1.688 / −1.938 / −2.438.
- P06: startup — vy is set on the press frame; first Y displacement at press+1 (moving) or press+2 (standing). Press→liftoff displacement = ground speed + air speed: walk 4.125 px, full run ±8.125 px. The long-carried ~13 px figure is NOT reproduced; Leia's provisional Floor B press point corrects from x157 to x≈152 (westward liftoff at shaft centre x144).
- FLOOR B, corrected verdict: margin is +15 px (111.09 available vs 96 required), not +8 and not ≤1 short. The crossing is a geometry-and-hold problem only: 32 px body channel (cols 8–9), the y199 body-block at cols 10–11 (mechanism still open — P07/P08), A held ≥31 frames. The crossing itself remains unproven and unattempted in this battery.

## Addendum 27 — jump_arc A-hold patch (14 Dec 2026, Andy's order)

hands.py only; report: jump-arc-ahold-patch-report.md. P03 priced the defect: the jump cut is total (release zeroes upward velocity that frame; f20 release → 71.02 px, full hold → 111.09). Pre-patch jump_arc released A on an integer-Y apex heuristic — instrumented probes showed it delivering full rises in benign conditions (top chamber 81 = raw, hall 111 = raw, A held 33/54 frames) by sampling luck, with no minimum-hold guarantee and no receipt evidence. The patch makes the hold a contract: new _vy_up() native-speed reader ($0B2C/$0B2E/$0B36; the apex zero-crossing frame wraps the pair to 0xFFFF — decoded as the small signed value it is, else the apex masquerades as a bonk), JUMP_MIN_HOLD_FRAMES = 31, and the rise loop now exits only on vy ≥ 0 with the floor met ("natural"), a one-frame speed zeroing from > 0.5 px/f ("bonk" — gravity removes only 0.109375/frame), or the cap ("budget"). Receipts state a_hold_frames + rise_cut on every attempted rise. After: top chamber rise 81, hold 23, "bonk"; platform rise 8 failed_blocked, "bonk"; hall rise 111, hold 45, "natural" — benign rises unchanged, the guarantee and the evidence are what landed. spin_jump audited, NOT patched: instrumented both directions in open air, it holds A 53 frames (~51 after liftoff), releases after the apex, rise 111 — no early cut by default; it shares the heuristic construction (no vy guarantee, no hold fields), flagged as a follow-up decision for Andy. test_t3_motor.py 16/16 → 17/17 (new live check: jump_arc rise == raw full-hold within 3 px in the 9E9F hall, rise_cut "natural", hold ≥ 31; bonk check gained the rise_cut assertion; no expectation weakened). Full regression: verify_fork 6/6, T1 14/14, T2 13/13, T3 17/17, T4 doors 14/14, T4 door 18/18, T5 12/12, T6 18/18, SuperFX Lite 32/32, framepair 4/4. Checkpoints sha256 identical before/after (c77d2576…, 832df8dd…, 29eb8c3d…), load-only, no states saved, VERSION 0.5, no push.

## Addendum 28 — MH-0 frozen on the lightweight setup (18 Dec 2026, Andy's order)

Movement Harness tranche MH-0 (specification and scope freeze) is FROZEN as `movement-harness-spec.md`, on the lightweight setup Andy approved in the SNES9x VOLT chat on 18 Dec 2026 — scoped down from Leia's full AMH design (`leia-movement-harness-analysis-2026-12-14.md`) by Samus at Andy's direction. Scope decisions: ONE module beside hands.py (working name `movement.py`, named in the spec only — not created); a FIXED telemetry set (X/Y position + subposition, native vertical speed, combined horizontal speed, Y radius, movement type, vertical collision result) read per emulated frame ONLY while an attempt executes — the channel opens at attempt start and closes at attempt end, no standing observer; prediction by in-process discrete simulation while the emulator is paused (no model inference calls); coaching ADVISORY ONLY at three gates (liftoff, apex approach, landing window), with bounded assist excluded entirely rather than gated; storage is two files — one JSON physics profile (`volt.movement.profile/1`, seeded with the P01–P06 local measurements under evidence levels, unknowns null never zero) and one append-only JSONL attempt log; learning counts only at `validated` (controlled comparison, house ledger discipline). Cut from Leia's design: the eight-module split (one file, sections), bounded assist (out), the cross-game adapter (schema-level portability only; MH-8 is outside the frozen scope), and experiments P08–P13 (deferred, unscheduled — only P07, spin/aim-down radii, is queued, as MH-1's first measurement, because the y199 body-block mechanism waits on it; P08 follows only if P07 leaves it open). Recorded in the spec as an unresolved evidence caveat: the approved telemetry set includes $0DBC/$0DBE, which the P01–P06 battery found does NOT decode per the external table in this build — profile horizontal speeds are empirical Δ(x + subposition), raw register values are recorded, and a semantics probe is queued as an MH-1-era task. No code was built, no emulator session was run, no checkpoint was touched, nothing was pushed; MH-0 authorizes no tranche beyond itself — MH-1 through MH-7 each require Andy's separate tap. VERSION remains 0.5.

## Addendum 29 — Horizontal register-semantics probe: $0DBC/$0DBE DECODED; MH-0 spec §2/§3 fixed (18 Dec 2026, Andy's order)

Load-only from volt_past_9e9f (9E9F main hall lab, via the top-chamber west door — the door cap must be shot while still facing it; a backoff turn puts the shots the wrong way, found by this probe's first two runs). Per-frame raw $0DBA–$0DC2 and $0B40–$0B48 recorded against Δ(x + subposition) ground truth across eight controlled traces, 855 frames: stand, walk L/R at cap, dash L/R at cap, spin jump with dash carry, spin reversal, ground skid. VERDICT: the pair decodes — the external table has the words backwards in this build. $0DBC is the INTEGER word, $0DBE the FRACTION word (/65536), and the pair carries an UNSIGNED MAGNITUDE: walk cap 2.750, dash cap 4.750, spin air 3.375, all exact against ground truth in both directions. Direction comes from facing (pose $0A1C, already on vision.py's report() surface) with the reversal rule — sign keeps the old direction until the magnitude decays through zero (0.50 px/f²), then adopts the new facing; the spin-reversal trace is frame-exact through the manoeuvre. The vertical pair $0B2C/$0B2E genuinely is fraction/integer as documented — the two pairs use opposite layouts, which is why the horizontal pair read as garbage (integer 0xC000 = 49152) under the documented order. Components (same reversed layout, probe findings only, NOT added to the §2 set): base $0B46/$0B48 + dash $0B42/$0B44 = combined, exactly (2.750 + 2.000 = 4.750; spin air 1.375 + 2.000 = 3.375, the P04 decomposition now visible natively). $0DBA/$0DC0/$0DC2 read 0 in all 855 frames (flat lab; no slope role claimed). RESIDUALS: raw sign×magnitude exact on 794/855 frames (92.9%); two deterministic corrections — E1, a 1.0 px step in the direction of travel on movement-state transition frames where the magnitude reads 0 (12 frames), and E2, Δ = magnitude + 1.0 on every ground release-deceleration frame (40 frames, verified from walk cap, dash cap and post-skid release in two independent runs; no sampled register carries the +1.0 separately) — bring it to 846/855 (98.9%); the remaining 9 frames are contact frames (7 fully blocked, 2 partial-step: the dash-left step hit at x1477, the spin jump's east-wall contact at x1947) where position is clamped by geometry and the register is the truthful channel. SPEC FIX: movement-harness-spec.md §2 (table row + caveat replaced by the verified decoding), §3.1 (decoding seeded as local_measured), §3.2 (item removed from the unmeasured list), §9/§11 (probe marked done ahead of MH-1; MH-1 keeps P07 only). The attempts-only channel rule is unchanged; movement.py was NOT built (MH-1 remains unauthorized — this probe plus the spec fix is the whole order). Report: horizontal-semantics-probe.md; probe script build/hsem_probe.py. Checkpoints sha256 identical before/after (volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…) — load-only held, no states saved, no code modified, VERSION 0.5, no push.

## Addendum 30 — P07 radii battery: spin radius 12, aim-down 10, X radius constant 5; the y199 mechanism CLOSED (18 Dec 2026, Andy's order)

Load-only throughout (9E9F hall lab via volt_past_9e9f; 9F11 runs from volt_9f11_onplatform_clean). Per-frame sampling of $0B00/$0AFE/$0A1C/$0A1F + position + native vy + $0DC4–$0DCE across 1,987 frames. Probe: build/p07_probe.py; full report: p07-radii-measurements.md. RADII (all local_measured, constant within each pose across rise and fall; off-table frames are single pose-transition frames only): standing 21, crouch 16 (locally re-verified — was external_reference), walk/run 21, normal jump airborne 19, spin jump airborne 12 (poses 0x19/0x1A, both facings), aim-down airborne 10 (pose 0x18, smallest non-ball radius), aim-diagonal airborne 19, standing aims 21, Morph Ball 7 (re-confirmed). X radius $0AFE = 5 in EVERY sampled frame of every pose, ball included — a constant, no per-pose table exists. Cross-check in the same battery: the hall's ceiling structure bonked a full-hold normal jump at centre 595 = head plane 576 + radius 19. Y199 VERDICT — CLOSED, mechanism mundane: row-12 underside plane is y208; a spin rise caps at centre 208 + 12 = 220, observed exactly (P2a, both directions, nothing broken), and on the cap frame $0B00 reads 12, vy zeroes in one frame (+4.547 → 0.000, the bonk signature), $0DC6 reads 0x0000 (it never fired in any sampled frame). "Head at y199" was 220 − 21 — the STANDING radius subtracted from a spinning centre; Leia's 14 Dec correction is confirmed at exactly 12. THE 00FF TILES DO NOT BLOCK THE BODY: P2c (channel broken in-session) crossed the row-12 plane with her head inside the (10,12) cell's band — no collision; P2d (nothing broken anywhere) crossed at centre x≈175, both head corners inside cols 10–11, and rose freely to the row-10 bonk at centre 188 (= 176 + 12). Addendum 24's "00FF blocks the body / channel is cols 8–9 only" is SUPERSEDED: its caps engaged under the cols 6–9 shot blocks (P2a cap corners x134/144), and the true row-12 body channel is the cols 10–11 tile gap (32 px, head corners at centre ± 5) plus any shot-block columns broken in-session. P08 is NOT required — the mechanism P08 existed to discriminate is settled. SPEC: movement-harness-spec.md §3.1 (full radii seeded), §3.2 (four nulls resolved and removed; channel correction recorded), §8/§9/§11 (P07 done ahead of MH-1; P08 not required). Method notes banked in the report: run_frames script dicts are frame-indexed (multi-frame holds must step per frame — two early aim tests failed silently on this); the $0B64/$0B78 projectile registers do not track the beam in this build (frozen values), so the aim-up combo (plain UP, pose 0x03/0x04) was verified functionally by tile break; a walk release coasts ~16 px (precision positioning uses creep_to pulses). Checkpoints sha256 identical before/after (volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…) — load-only held, no states saved, no code modified, movement.py NOT built, VERSION 0.5, no push.

## Addendum 31 — Floor B CROSSED; pink door opened; 9F64 explored to exhaustion (18 Dec 2026, Andy's play order)

Play session under Andy's order ("fire it up and play until you exhaust your options for the testing, find your upgrades and get to the next area"). Start: volt_9f11_onplatform_clean (149,235), M 5/5, E 99/99. Scripts: build/floorb_lib.py + build/floorb_*.py, build/f9f64_*.py. **FLOOR B IS CROSSED** — not by the cols 10–11 channel (every line through it dies on the row-8 bar, the true lid: spin cap centre 156 under the bar, kick-form cap 163, slab bonk 188 at row-10 underside) and not by T3's primitives (verdict stands for those), but by **Plan E, the respawn column**:

- FAILED LINES (telemetry in session scripts): dash+morph at x170 (morph taps release A → jump cut kills the rise, apex centre 167); A-held morph probe (DOWN taps with RIGHT+B+A held never morph — yrad never read 7 — and any A release cuts the rise, so mid-rise morph is impossible); kickA wall-kick chain off the col-12 face (kick fired, pose 0x84 verified live at this wall, but rose only 12 px: kick_y 175 → apex 163 = bar underside 144 + kick radius 19 — the bar caps every form); Plan E step 4 first grid (cut 180/176/184 from x44–40, runup 6–8) bonked at apex 236 = row-13 underside plane 224 + spin radius 12, head corners still under col 3 (row 13 col 3 is solid 81EC; cols 4–11 of row 13 are air — full-word grid dumped this session, build/floorb_probe_grid.py).
- PLAN E, winning run: (1) from the platform (x104) break (6,12) and (6,10), 1 aim-up volley each; (2) travel west (platform → step centre 299 → west segment centre 315; row 20 cols 5+ are 00FF air — the earlier type-dump row was wrong, full words govern), break (5,10) from (85,315), 2 volleys; (3) (6,12) RESPAWNED by the time of the check (~≤320 frames after breaking — refines the session probe's 300–420 bracket); ledge (267) via segment spin jump + step hop; (4) **gap rise E4: creep to x56 on the ledge, 2-frame RIGHT runup, spin rise through the cols 4–5 gap ((5,10) open above it), A cut at centre 176, drift east, LANDED on the respawned (6,12) top inside the slab — (107,171), move 0x15** (runup-0 variants apexed 243 against the row-13/col-3 corner; the 2-frame runup's extra drift is what clears it); (5) aim up inside the column: (6,8) broken, 1 volley; (6) full-hold jump up the open column, apex centre 60, drift east on the fall, landed (219,139) — top chamber east floor; (7) cross_door RIGHT: **opener missile, M 5 → 0, shots_fired 8, room 9F64, entry (55,651)**. E 99/99 throughout; no missile spent anywhere else.
- SAVE: states/volt_9f64_entry.state (sha256 77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9) on first 9F64 entry, per the play order. Screenshot shots/volt_floorb_s31_9f64entry.png.
- 9F64 EXPLORED (stride 48, 45 rows used; full ASCII map from build/f9f64_grid.py): a hall (rows 35–44) with the entry door west (rows 38–41, col 0), a shot-block bank (rows 42–43, cols 35–42, words C1EC/C1EB) forming the floor of a 2-wide pocket (cols 39–40) under a 1-wide shaft (col 39, rows 12–33) capped by a type-F tile at (39,10) (word F1E9 — bomb class), a top chamber (rows 4–9, cols 34–46) with a west door at col 34 (rows 6–9), an east slot (cols 43–45) under the bank reached by rolling the row-44 corridor, and a row-41 morph passage from the pocket to the east slot (exit-only: no headroom above the bank at cols 41–42, rows 39–40 solid). ONWARD ROUTES ALL SEALED with current equipment: the bank never broke under beam fire (standing shots fly at row 43 and strike (35,43); crouch shots, 16-shot sequences, per-frame reads for a break/respawn flicker — type constant 12 throughout; contrast (28,34) below, which reacted visibly — the bank tiles are inert scenery-grade C tiles, no PLM break); unmorph under the pocket returns failed_no_headroom; the shaft cap needs bombs; the top door is reachable only via the shaft/chamber. The two type-B tiles ((40,41) B1EB, (46,41) B04C) are animated decorations (B04C↔B04D cycle observed); (46,41) unresponsive to jump-shots. (28,34) (word C9E9, BTS 9) IS beam-reactive: one proper aim-up volley → word trace C9E9 → 8053/8054/8055 (4f steps) → B04A↔B04B animated permanently; a full-grid diff before/after shows it changes nothing else — a shoot-reactive light, a red herring. "Enemies" are 7 static scenery objects (0xE6BF ×2 = the hall's red lamp + light cone at (552,616)/(560,616); 0xEA9F ×5 motionless at (56,552), (56,680), (744,696), (616,136), (648,136) — no motion in 120+ frames, no damage either way under 6 point-blank aim-up volleys at (56,552), E constant 99): **the enemy-kill test remains UNMET — 9F64 holds no live hostile.** No item or upgrade found in 9F64. Method notes: pose 0x02 = facing LEFT (walk_to_x can end facing away from travel after a wall correction — verify pose before firing; explore2's 14 east shots went west on this); standing beam flies at centre −10 (row 43 from floor centre 699); aim sequencing matters (UP 6f before UP+X, per aim_up_break — simultaneous UP+X fires forward).
- STOPPING POINT: Samus stands in 9F64 at the saved entry state (55,651), E 99/99, M 0/5. Every route in both rooms is either traversed (9F11 top chamber, pink door) or proven sealed for beam+morph+missiles (9F64 shaft/bank/top door). Progress waits on new equipment — bombs above all (the F cap at (39,10), and possibly the bank). Checkpoints sha256 identical before/after the whole session (volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…) — load-only held; the only state saved is the new volt_9f64_entry.state. No push. VERSION remains 0.5.

## Addendum 32 — Second run (Bombs hunt), 18 Dec 2026: stopped at the 9E9F bank; Bombs NOT reached

- EXECUTION: interactive single-process server (build/run2_server.py, one LibretroCore for the whole run; helpers in build/run2_lib.py). The FIRST server process died by SIGTERM after ~28 min CPU with all un-saved progress lost; the run was restarted from states/volt_9f64_entry.state in a fresh server and every leg below was re-executed there. Start state verified on boot: 9F64 (55,651), E 99/99, M 0/5, items 0x4 (Morph Ball only).
- PHASE 0 (Flag A RESOLVED): the 9F64 west door shell from inside is BLUE/beam. cross LEFT with beam only: opener beam, door beam, 2 shots, M 0→0, arrived 9F11 top chamber (200,139). The run was NOT hard-blocked at the exit. Screenshot shots/run2_phase0_start.png.
- 9F11 TOP CHAMBER → 9E9F: hop west over both EA7F statues (hop LEFT runup 6, air 55; min_y 51) to (81,107); cross LEFT (beam) → 9E9F (1992,651). 9E9F hall objects all static scenery (E6BF lamps (1024,584)/(1032,584); EA7F face-blocks (1352,576)/(1464,576)/(1160,696)/(1064,696); D73F (1408,706)); E constant 99. NO LIVE HOSTILE encountered anywhere in this run — the enemy-kill test remains UNMET.
- 9F11 DESCENT — SOLVED (the December "jump + DOWN+X" line works ONLY as a sustained {DOWN,X} hold; single X taps in aim-down pose fire nothing; a second DOWN press mid-air morphs her, pose 0x37 — one DOWN press per jump, held): from the head plateau (105,107), downshot sequence broke (6,8) (0xC19A→0xFF) → fell onto (6,10) (105,139); broke (6,10) → plug top (105,171); broke (6,12) → row-16 platform (107,235). Then walk west off platform → west ledge (76,299) → row-21 floor (86,315) → morph-roll the row-25 tunnel west under the pillar → unmorph (37,395) → cross LEFT (beam) → A107 (200,139).
- A107 IS A DEAD END (grid-proven, stride 16): only door is the east door (cols 14–15, rows 6–9); floor row 10 (centre 139); west side is the empty missile pedestal steps (cols 2–4, rows 7–9). FLAG B CONSEQUENCE: the plan's leg 2 ("descend 9F11, elevator up") cannot route through A107 or the 9F11 bottom. The elevator is reachable ONLY via 9E9F's west door — the 9E9F bank crossing (below) is unavoidable on the Bombs route.
- RETURN CLIMB 9F11 bottom → top chamber — REPLAYED CLEAN: A107 cross RIGHT → (55,395) → morph roll east under pillar → unmorph (155,395) → jump through the row-21 gap (cols 8–9) drifting west → (85,315) → dash-jump east over the shaft gap → east segment (219,315) → spin_jump LEFT → row-16 platform (145,235) (apex 204, rise 111, spin verified). PLAN E UPWARD, replayed: aim-up volley from (104,235) broke (6,12); aim-up shots fly up ONLY with UP held during the X presses (pattern hold{UP}6 + [hold{UP,X}3 + hold{UP}9]×3) broke (6,10); drop west → ledge (71,299); same pattern broke (5,10); hop to row-18 ledge (37,267); (6,12) RESPAWN CONFIRMED in-room (word back to C-class); creep to x58 (a first attempt from x45 bonked at y~237 on the row-13/col-3 corner — the x56+ takeoff requirement is real); gaprise2: (62,267) → (73,236) → (87,199) → (94,179) → SETTLED (100,171) on the respawned (6,12) inside the slab. Aim-up inside the pocket re-broke (6,8) (it respawns; check before jumping out). JUMP-OUT: from x100 the jump bonks at centre 163 (head's west sliver clips (5,8) 0x81EB by ~1px) — take off from x105–107: jumpout2 from (107,171) rose through the holes (apex 67), drifted west, landed on the plateau west end (60,107). Cross LEFT (beam) → 9E9F (1992,651).
- GATE TUNNEL (run 1, before the server death): the gate blob's barring tile (76,44) word 0xC19A BROKE under crouched beam shots from the west side (1211,699) → 0x00FF; ball rolled through at centre 713. So C19A-class tiles ARE beam-breakable, unlike the inert C1E9/C1EB/C1EC bank class of 9F64 (Flag D contrast). Shot blocks are restored on room re-entry, so the break must be redone each visit.
- DECEMBER CROSS-CHECK (throwaway probe process over the trek states): sub103_end = (1077,683) — December's own phase-2 dash-jump toward the bank ALSO stalled at the (1064,696) statue; sub104 was tuning a pillar-top landing from the east. The east→west bank crossing was never achieved in December either.
- THE BANK — GEOMETRY (9E9F, stride 128): bank cols 51–63, C tiles rows 40–43; row-39 cap cols 51–62 (top y624); taller solid mass cols 58–63 rises to row 36 (top y576); row 44 beneath is solid cols 45–63+ (no roll-under); east face plane x1024 (Samus pins at centre 1029). Launchpads east: step cols 66–67 (top y704, centre 683); post col 69 rows 42–44 (top y672, centre 651 — December landed (1115,651); run 2 could not re-land it: hops overshoot, jump_arc LEFT target 1112 failed_blocked/bonk); statue head (1064,696): top y688, standing centre 667 (reached repeatedly from the post's east face and from the pocket). Row 34 cols 65–68: a type-1 platform y544–560, x1040–1104, floats above the bank's east side; type-8 tile at (70,35) (x1120–1136, y560–576).
- THE LAMP FIXTURE IS SOLID: the E6BF pair (1024,584)/(1032,584) (lamp + light cone, screenshot shots/run2_bank_corner.png) has a solid box ≈ x1016–1048 × y572–596, east face ≈ x1045. A traced spin jump from the step bonked on it (rise cut 111→95, apex centre 588, head 576 = fixture bottom) and slid down its west face. Fixture destructibility unproven (vertical shots from the pocket left both E6BF slots unchanged).
- WALL-KICK CAMPAIGN against the bank east face (kick mechanics per hands.py docstring: kick rise ~76px not 111; A must stay HELD through the rise — releasing A 1 frame after the press cuts the launch; steering back toward the wall mid-rise re-pins and kills the rise, measured 18px vs 76px; kick pose 0x84; the intent's engage phase needs a grounded run-up at full walk speed on the wall's own level — starting from the statue head is the docstring's named failed_fell geometry, confirmed live: wall_jump intent from (1061,667) = failed_blocked, 24f, 0 kicks). Custom chains (kick4–kick8 in build/run2_lib.py) measured: kicks off the tile face from contact centre 649–681 WORK (gains 71, 76, 77, 78, 80, 88); kicks from contact 583–608 are DEAD (gains −5, −5, 1, 13 — grab envelope closed that high); kicks from 623–628 fire weakly (gains 56, 60). BEST APEX over the whole campaign: centre 567 (kick from 623) — crossing the face plane onto the tall-mass top (y576) needs centre ≤564 at the plane with westward drift. The envelope is closed by ~3px: full-power kicks (≥76 gain) only exist from ≥649, apexing ≥573, and the return drift drops her onto the statue head or the pocket before she can cross. The row-34 platform sits exactly in the apex band (x1040–1104) and offers no usable intermediate: post jump apex 540 vs its (70,35) neighbour needing 539 — 1px short; no dash runup exists on the 1-wide gate step for the long jump the platform route needs. CONCLUSION: the east→west bank crossing is not achievable with the current move set (no Hi-Jump Boots, no Grapple, no freeze) by any line found in two sessions (~15 distinct technique attempts). Telemetry governs over the walkthrough's implied free passage (Flag B).
- NOT EXECUTED (blocked upstream at the bank): elevator room, Crateria, Mellows farm, first live kill, Red Door, Bombs acquisition, Torizo, both authorized saves (states/volt_bombs.state and states/volt_9f64_top.state were NEVER written — the guarded save helpers were never called), Starship refill, 9F64 pocket re-survey (Flag C still open), col-39 shaft climb and (39,10) cap.
- FINAL POSITION: 9E9F, standing on the (1064,696) statue head at (1070,667), E 99/99, M 0/5, frame 9581 (live server state only — nothing saved). Screenshot shots/run2_run2_final_bank.png. All four existing checkpoints sha256-verified UNCHANGED after the run (volt_past_9e9f c77d25768630ac75a8fdbcc6c987751fbb6c04c4ed2e261b3734c4c99e858c17; volt_missiles_clean 832df8dd5c950d61a411656e51f1e487a2884a9d97e4a16f080070011d17f3c2; volt_9f11_onplatform_clean 29eb8c3d812febff6f094171534e3272344147b94b3519983c3ddea57daf76df; volt_9f64_entry 77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9) — load-only held; the only writes this run are screenshots and this log. No push. VERSION remains 0.5.
- NEXT-STEP NOTE for whoever resumes: the Bombs route needs a bank crossing. Options not yet tried: (a) destroy the E6BF lamp fixture if destructible (unproven — test with sustained point-blank fire from the statue head, not the pocket); (b) a shinespark is impossible (no Speed Booster); (c) check whether the bank's west side / elevator room offers any other door into 9E9F's west half (unexplored — the west door was never reached from either side this run); (d) Hi-Jump Boots would trivialize it (rise ~150+) if a route to them exists that does not pass the bank.

## Addendum 33 — Third run (Hi-Jump first, by the book), 18 Dec 2026: stopped at the 9E9F bank; the gate is circular with the current kit

- STEP 1 — ROUTE FROM THE BOOK (sources: research/super-metroid-walkthrough.txt, Durrett; research/bombs-route-plan.md with bover_87 excerpts): Hi-Jump Boots are in NORFAIR (Durrett §5) — the lower-left door of the Norfair entrance shaft, in a room that also holds an Energy Tank and a Missile; save room across the hall. The book's road there (§§2–5) is fully gated behind gear we lack in sequence: Bombs (Crateria, §2) → Brinstar → Charge Beam (§3, entered by bombing a wall) → Spore Spawn (§4, 7–8 missiles) → Super Missiles → the red vertical shaft (bomb through the floor) → crab room → Maridia rooms → Norfair elevator. EVERY leg, Bombs included, sits behind the 9E9F bank: Addendum 32 proved A107 is a dead end and the only elevator is through 9E9F's west door, and 9F64's top door is behind the (39,10) bomb cap. So the sequence that could close was: bank crossing on current kit → elevator → Mellows farm → Red Door → Bombs → Torizo → Starship refill → Brinstar trek → Hi-Jump → save_hijump → return → 9F11 pink door → 9F64 pocket/shaft → bomb cap → top chamber → save_top. START CHECKPOINT: volt_9f11_onplatform_clean (M 5/5) — materially better than volt_9f64_entry (M 0/5): skips the 9F64 exit and the 9F11 descent replay, starts at Plan E step 1, and the full rack funds a fixture missile test with the Mellows farm as the refill before the Red Door.
- EXECUTION: interactive single-process server (build/run3_server.py, session run3-hijump-18dec, backgrounded so it survives; helpers build/run3_lib.py; run2_lib.py loaded alongside). Boot verified: 9F11 (149,235), M 5/5, E 99/99, items 0x4. PLAN E REPLAYED CLEAN: aim-up volleys broke (6,12)+(6,10) together (shots pass through the first hole), (5,10) from the west ledge; (6,12) respawned in-room again; gaprise2 settled on it at (100,171); (6,8) re-broken from inside the pocket; jumpout2 from x104 landed the top chamber (57,139). Cross LEFT (beam, 2 shots, M 5→5) into 9E9F (1992,651). HALL TRAVEL: dash-walk west pinned at (1477,699) on a 1-high block at row 44 cols 90–91 (under a hanging pillar pair, cols 84–85/90–91); hopped it; pinned again at (1285,699) on the gate mass (cols 75–79 rows 40–43); crouched shots re-broke the gate tile (76,44) 0xC19A → 0xFF; morph-rolled the row-44 tunnel west to (1173,713); unmorph; hopped the statue-base block (cols 71–72 row 44) onto the step (1089,683), then over the (1064,696) statue into the pocket to the face pin (1029,699). E 99/99 throughout; no live hostile anywhere — ENEMY-KILL TEST STILL UNMET.
- FIXTURE DESTRUCTIBILITY — TESTED, DEAD (closes Addendum 32's open option (a)): from the face pin, 12 aim-up beam shots at point blank (shots rise at x1029, inside the fixture's x-band, striking its underside) plus ONE missile (SELECT-cycled, M 5→4): E6BF slots 0/1 (1024,584)/(1032,584) byte-identical before and after. The lamp fixture is indestructible scenery, same class as its 9F64 twins. Screenshot shots/run3_fixture_testA.png.
- BANK FACE SHOOTING — TESTED, DEAD (new this run; neither prior campaign fired at the face): the bank's east-face tiles at col 63, rows 40–43 read 0xC19D (row 40) and 0xC1E9 (rows 41–43). Nine beam shots from a verified standing stance (1036,699), facing left, screenshot shots/run3_face_fire.png: all four words unchanged. The 9E9F bank face is the INERT C-class (C1E9), not the breakable C19A class of the gate tunnel and 9F11 — FLAG D EXTENDS to 9E9F. No shoot-through tunnel exists.
- POST LANDING — ACHIEVED (new): from the face pin at the post's east side (1125,699), a full-hold spin rise pinned to the post face, drift west once her feet cleared the top, then a RIGHT reversal to kill the spin's locked drift (spin air speed does not decay on neutral input — the reversal rule of Addendum 29 applied as a brake): settled on the post at (1112,651) — December's landing spot, reached by a named method this time (post_climb in run3_lib.py; replayed frame-identically). The post is a usable launchpad; the crossing from it is not (next).
- ENTRY-FORM LAW (new, measured): pressing direction+A simultaneously from standstill produces a NORMAL jump (pose 0x52, Y radius 19, rise 71 px from the post) — not a spin. A true spin (0x1A, radius 12) requires Samus already moving at the A press (walk/dash frames first, or a running-pin state). This silently poisoned several run-2-style attempts across all three campaigns whenever a helper pressed both from rest.
- CROSSING ATTEMPTS FROM THE POST — DEAD, GEOMETRIC: the traced true spin from the post's west edge (cross_spin2, walk entry) bonked the row-34 platform's underside: apex centre 572 at x1081, head exactly 560 = the platform's bottom plane (type-1 tiles at row 34, cols 65–68, y544–560, are solid from below for the head — she did NOT pass through; contrast her feet, which the platform ignores from above only). Together with the solid (64,34) tile (y544–560), EVERY rise into the col-64 shaft is capped at spin centre 572; crossing the face plane onto the mass top (y576) needs centre ≤564. The post line is 8 px short against a hard ceiling — Addendum 32's "3 px short" framing is SUPERSEDED: the binding constraint is this cap plus the fixture (next), not a single margin.
- CROSSING ATTEMPTS FROM THE STATUE HEAD — 8 PX SHORT: restaged onto the (1064,696) statue head at (1076,667) (step → east statue (1158,667) → statue-to-statue hop, all landing-detected). Traced walk-entry spin west: she PINNED ON THE LAMP FIXTURE'S EAST FACE AT x1045 (centre), i.e. THE FIXTURE'S EAST FACE IS x1040 — correcting Addendum 32's ≈x1045/box estimate — rode the face to apex centre 568 and hung there (f24–f52), feet 580 vs the fixture top y572. Two shortfalls compound: the face stops her 16 px east of the mass face, and the rise from a 3-frame-walk entry measured only 99 px (apex 568 from 667), not the battery's 111.094 (runup entries) — short entries lose rise in this build, a second entry-law data point. She slipped off the fixture's bottom (596) at f56 and slid down the mass face to the pin.
- DASH ENTRY — ONE VARIANT LEFT UNTESTED: the single dash attempt fired from the step (1077,683) after a statue-hop restage misfired (landing detector variance), and entered NORMAL form (0x52) because the dash never built speed against the step pin: it still rode the fixture face to apex 574 from 683 (rise 109 — dash-adjacent entries recover near-full rise even in normal form). The clean version — true spin entry with dash carry from the west statue head, pinning low on the fixture face and riding a full 111 rise to apex ≈556 (feet 568 < 572) — remains physically open on paper but needs a restage chain that succeeded only ~1 time in 3 this run plus an entry form that has failed from every cramped platform; it was NOT landed. Recorded as untested, not as viable.
- SLIDE-KICK — DEAD: a dedicated driver (rise pinned, release A at apex, kick on the descent through centre 648–652) showed the descent after an A release is pose 0x52 NORMAL form in this build — releasing A ends spin form, so no kick grab ever engages (run 2's kicks kept A held through contact and manufactured the fresh A inside the away phase). Combined with run 2's validated kick campaign (best apex 567; the 583–608 contact band is dead, so a chain cannot compound), the kick line is closed from every entry we have.
- REMAINING LINES — DEAD ON GEOMETRY: landing on the row-34 platform top needs centre ≤532 from below; the best launchpad apex anywhere in the room is 540 (post). The 16 px slot between the platform underside (560) and the mass top (576) fits the Morph Ball exactly (Ø14, 2 px spare) but the ball cannot gain height — dead without Bombs. No roll-under (row 44 solid cols 45–63+, re-confirmed), no second tunnel (the (76,44) gate tunnel is east of the bank and leads only to the pocket).
- VERDICT: the 9E9F bank is a COMPOUND GATE, and with the current kit (Morph Ball + Missiles capacity, rise 111.094) it is circular: Hi-Jump trivializes it but sits behind Bombs + Super Missiles + Spore Spawn, Bombs sit behind the bank, and the only elevator is through the bank's west door. Three campaigns — December's trek, run 2, run 3 — have now failed this crossing; run 3 additionally killed the two lines run 2 left open (fixture destruction, and any shoot-through) and replaced the 3 px story with the measured constraints: shaft rise cap 572 vs 564 needed; fixture east face x1040, top 572, best face-ride apex 568; kick envelope dead at 583–608. Telemetry governs over the book (Flag B): the walkthrough's route is correct about WHERE things are and silent about this room being a one-way gate from the east at this equipment level.
- NOT EXECUTED (blocked upstream at the bank): elevator room and its west-side survey (Addendum 32 option (c) — still never reached from either side), Crateria shaft, Mellows farm and the first live kill, Red Door, Bombs, Torizo, Starship refill, Brinstar trek, Hi-Jump, the 9F11 pink door re-entry, the 9F64 pocket re-survey (Flag C still open), the col-39 shaft climb and the (39,10) cap. NO MILESTONE SAVES WERE MADE: states/volt_hijump.state, states/volt_bombs.state and states/volt_9f64_top.state do not exist (guarded helpers never called).
- FINAL POSITION: 9E9F pocket, standing at (1036,699) facing the bank face, E 99/99, M 4/5 (one missile spent on the fixture test), frame ~9200 — live server state only, nothing saved; the resume point remains volt_9f11_onplatform_clean. All four checkpoints sha256-verified UNCHANGED after the run (volt_past_9e9f c77d25768630ac75a8fdbcc6c987751fbb6c04c4ed2e261b3734c4c99e858c17; volt_missiles_clean 832df8dd5c950d61a411656e51f1e487a2884a9d97e4a16f080070011d17f3c2; volt_9f11_onplatform_clean 29eb8c3d812febff6f094171534e3272344147b94b3519983c3ddea57daf76df; volt_9f64_entry 77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9) — load-only held. Screenshots: shots/run3_*.png. No push. VERSION remains 0.5.
- NEXT-STEP NOTE for whoever resumes: the bank needs either (a) the untested clean dash-spin fixture ride (restage west statue head → dash entry → face ride; success criterion apex ≤560 at x1045), executed with the entry-form law in mind, or (b) new equipment from a route nobody has found yet, or (c) Andy re-scoping the run (e.g. accept the bank as the current frontier and spend sessions on engine tests reachable from the existing checkpoints). The December/run-2/run-3 combined evidence says (a) is the only line left with any physics headroom at all, and it is measured in single pixels.

## Addendum 34 — IrohRedux scan + hot-fix pass, 25 Dec 2026 (Andy's order): zero genuine defects, zero patches

- ORDER: "Start up Snes9x Volt IrohRedux scan and then develop hot fixes and push patches and then push to github" (Andy, 25 Dec 2026). Method: IrohRedux 1.1.0 via `node ~/workspace/samus/samus-iroh.mjs <file> --scan --analyze` over all six top-level sources (driver.py, vision.py, hands.py, fx.py, framepair.py, replay.py), then all nine test files. Raw output saved per file in iroh-scan-2026-12-25/; full triage in iroh-scan-2026-12-25/REPORT.md.
- SCAN RESULTS (16 outcomes): vision.py CLEAN (0 findings, neuron normal −0.0901, coverage 0.1); fx.py CLEAN (0 findings, neuron normal −0.0864, coverage 0.1); replay.py CLEAN (0 findings, neuron normal −0.1, coverage 0.0333); test_framepair.py CLEAN (0 findings, neuron normal −0.027). Findings, all on test files: test_t1_hardening REPEATED_SEQUENCE [info] ([check, check] ×11, neuron hot 0.0042) + THROWING_PATH [warning] (3 caught exceptions); test_t5_replay REPEATED_SEQUENCE [info] ([check, check] ×8, neuron normal −0.01).
- TRACER ERRORS, ALL ONE ARTIFACT: driver.py (`_RetroSystemInfo__iroh_assign` not defined), hands.py (`_Hands__iroh_assign`), test_t2_motor (`_DrivingStubCore__iroh_for_iter`), test_t3_motor (`_SimVision__iroh_assign`), test_t4_doors (`_DoorVision__iroh_assign`), test_t4_door (`_DoorWorld__iroh_assign`), test_t6_morph (`_MorphWorld__iroh_assign`). CAUSE: the engine's Python instrumenter rewrites assignments/loop headers into `__iroh_assign` / `__iroh_for_iter` calls; inside a class body Python name-mangles those to `_ClassName__iroh_*`, which the tracer's globals do not define. Correlation is exact (AST check): driver.py and hands.py are the only sources with class-level assignments (RetroSystemInfo line 86 + 5 more structs; Hands lines 498–569) and the only sources that error; vision/fx/replay have none and scanned clean; the five erroring test files define stub classes with class-level assigns, the three that don't traced fine. An IrohRedux 1.1.0 Python-leg limitation, NOT a VOLT defect — all files compile (py_compile OK) and run untraced (regression below).
- framepair.py scan ERROR (`invalid literal for int() with base 10: 'framepair.py'`): the tracer execs the target as __main__ with the tracer's own argv, so the CLI main reads tracer arguments. Artifact of the frozen file's CLI entry under trace; framepair run directly is the Addendum 12 determinism-proven tool and test_framepair scanned clean.
- THROWING_PATH VERDICT: the 3 caught exceptions are test_t1_hardening.py's deliberate negative tests, verified in the file (StaleFrameError catches at lines 74–91; close()-idempotence probe lines 145–149). The suite proving the paths throw IS the finding — artifact. REPEATED_SEQUENCE ×2: the suites' own check() helper called in sequence — test structure, [info] — artifact.
- test_superfx_lite UNDER TRACE: 31/32, exit 1 — the single failure is LIVE-BENCH cpu/memory/payload (3144.9 µs/scene vs the <1000.0 µs budget at test_superfx_lite.py:604–605): the tracer's own overhead billed to the code. UNTRACED in this session: 32/32. Artifact (raw CLI output: iroh-scan-2026-12-25/test_superfx_lite.raw-cli.txt).
- REACH LIMIT, stated plainly: the Python tracer records events only for the file it is pointed at, so a library module's scan traces its import (coverage 0.033–0.1) — top-level definitions, not the motor/track internals. The internals' evidence is the regression suite below.
- CODE-READ PASS: all six sources read directly; no defect found (T1 hardening, SuperFX Lite validate-before-mutate, replay sha256 state-identity refusal, hands contract freshness binding all as documented). Pattern greps: no bare `except:`, no os.system/subprocess/eval/exec in any source. ONE observation, not a scan finding, NOT patched: vision.py's annotated_capture / annotated_capture_enemies / render_room call os.makedirs(os.path.dirname(path)) — a bare-filename caller (dirname '') would raise FileNotFoundError; every current call site passes a directory-bearing path and no test exercises the bare-name case. Recorded in REPORT.md for Andy's awareness.
- HOT FIXES: NONE. Zero genuine defects → zero patches; no source or test file changed. Patching code to answer trace artifacts would be manufactured work. FROZEN CODE UNTOUCHED: framepair.py and vision.py's ChangeGate exactly as frozen (ChangeGate 1.0/30 re-verified by SFL-T28 in the regression run); no finding asks Andy to lift either freeze.
- REGRESSION (untraced, after the scan; no fixes to regress against, so this is the standing baseline re-confirmed): verify_fork 6/6, test_t1_hardening 14/14, test_t2_motor 13/13, test_t3_motor 17/17, test_t4_doors 14/14, test_t4_door 18/18, test_t5_replay 12/12, test_t6_morph 18/18, test_superfx_lite 32/32, test_framepair 4/4 — every count exactly at the 14 Dec baseline, 148/148 checks total.
- CHECKPOINTS sha256-identical before and after the whole pass: volt_past_9e9f c77d25768630ac75a8fdbcc6c987751fbb6c04c4ed2e261b3734c4c99e858c17; volt_missiles_clean 832df8dd5c950d61a411656e51f1e487a2884a9d97e4a16f080070011d17f3c2; volt_9f11_onplatform_clean 29eb8c3d812febff6f094171534e3272344147b94b3519983c3ddea57daf76df; volt_9f64_entry 77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9. No play sessions run; no states saved. PLATFORM: scan + regression ran on this Linux VM only; no Windows run performed or claimed (no code changed, so no cross-device audit was owed). VERSION remains 0.5.
