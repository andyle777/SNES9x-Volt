# jump_arc A-hold patch — report (14 Dec 2026, Andy's order)

## What the defect was, as measured

P03 (Addendum 26) proved the jump cut is total: releasing A zeroes
upward velocity on the release frame. Rise by A-release frame:
f20 → 71.02 px, f30 → 95.16 px, full hold → 111.09 px (native
launch vy −4.875 px/f, constant at every ground speed — P01).

Pre-patch `jump_arc` decided when to release A from the integer-Y
trace alone: hold until y increased on 2 consecutive frames after
a real rise (the old rise loop), capped at 90 frames. Instrumented
probes run before the patch (hold-call logging + per-frame Y,
this session) showed that heuristic releasing A a few frames
AFTER the apex sample in benign conditions — top chamber:
A held 33 frames, rise 81 = raw 81; 9E9F hall: A held 54 frames,
rise 111 = raw — i.e. the full rise was delivered by luck of the
sampling phase, not by any guarantee in the code: nothing in the
loop enforced a minimum hold, nothing read the native speed, and
the receipt said nothing about the hold. A two-frame up-tick
while vy was still negative (a pose/radius re-anchor mid-rise is
the standing suspect) would have cut the rise at P03 prices, and
the historical record attributes exactly such under-delivered
rises to this intent (the "72 px" figure ≈ a frame-20 release).
The patch converts the accident into a contract.

## What changed (hands.py only)

- **New native-speed reader** `_vy_up()` (line 571) and address
  constants `A_VY_FRAC`/`A_VY_INT`/`A_VY_DIR` (0x0B2C/0x0B2E/
  0x0B36), following the codebase's tolerant-reader pattern
  (getattr + callable, as in `_missiles`/`_move_type`): returns
  signed upward speed in px/frame, or None on a stub Vision.
  One decode subtlety, found by probe during this patch: on the
  single frame where the speed crosses zero at a natural apex,
  the register pair wraps (integer word 0xFFFF — a small negative
  upward speed in signed 16.16 terms) while the direction byte
  still reads "up"; `_vy_up` decodes the wrap as the small signed
  value it is. Without that, the apex frame masquerades as a
  bonk (verified: the first patched hall run misreported
  rise_cut "bonk" at rise 111; after the decode fix it reports
  "natural").
- **New constant** `JUMP_MIN_HOLD_FRAMES = 31` (line 569) —
  P03's floor: a release at frame 30 still leaves the rise at
  95.16 of 111.09 px.
- **jump_arc rise loop rewritten** (jump_arc at line 604). A is
  released only when one of three measured conditions holds:
  - "natural": native vy ≥ 0 (rise complete) AND A held at
    least 31 frames after liftoff;
  - "bonk": the speed zeroes from a large upward value
    (> 0.5 px/frame) in one frame — gravity removes only
    0.109375 px/frame, so a one-frame zeroing is a ceiling, and
    it ends the rise with A still held;
  - "budget": the 90-frame cap or the intent budget forces it.
  Steering, the fall loop, the creep, and every status/failure
  path are unchanged. On a stub Vision (no speed registers) the
  completion test falls back to the old integer-Y apex rule;
  the minimum hold is a live-physics rule and the stub's cartoon
  jump (apex ~12 frames, cut caps speed instead of zeroing it)
  has no register to enforce it against.
- **Receipt fields** on every jump_arc receipt that attempted a
  rise: `a_hold_frames` (frames A was held after liftoff) and
  `rise_cut` ∈ {"natural", "bonk", "budget", "blocked"} —
  "blocked" when she never left the ground. The signature is
  unchanged (direction / target_x / max_frames / tolerance /
  min_rise / settle_frames); no parameter requests a lowered
  arc, so a caller-requested cut cannot occur — the docstring
  records that if one is ever added it must report as "caller".
- No other intent changed. driver.py, vision.py, fx.py,
  replay.py untouched.

## spin_jump audit verdict: NO PATCH (per the audit's condition)

spin_jump's rise loop (line 775; apex break at line 836) uses
the same integer-Y heuristic construction as pre-patch jump_arc.
The audit question was whether it cuts A early BY DEFAULT. It
does not, on instrumented live evidence (9E9F main hall,
verified open air, this session, pre-patch code): spin_jump
RIGHT and LEFT each held A for 53 frames in the jump phase
(~51 frames after liftoff, ≥ the 31-frame floor), released
~7 frames after the apex sample, and delivered apex_rise
111 px — the full raw rise — in both directions. Every recorded
spin_jump rise in the log is likewise full (T3 live landing
(69, 299); the 0.5 audit's 111 px fresh-press run). With no
measured early cut, spin_jump's behaviour is left untouched.
Stated plainly, the residual exposure: it shares the heuristic
construction — no native-vy guarantee and no hold fields in its
receipt. Extending the guarantee to it is a follow-up decision
for Andy, not assumed by this patch.

## Before / after — jump_arc rise from the same states (raw numbers)

Raw full-hold controls (this session): top chamber 81 px
(bonk-capped; vy zeroed from −2.469 at the row-2 slope);
9E9F hall 111 px integer sampling (111.094 subpixel, P01).

| Site | Before patch | After patch |
|---|---|---|
| Top chamber (volt_past_9e9f) | rise 81, A held 33 f, no receipt fields | rise 81, a_hold_frames 23, rise_cut "bonk" |
| 9E9F hall, col ~118 (open air) | rise 111, A held 54 f, released ~7 f after apex sample | rise 111, a_hold_frames 45, rise_cut "natural" |
| 9F11 platform (slab bonk) | rise 8 (failed_blocked) | rise 8 (failed_blocked), a_hold_frames 2, rise_cut "bonk" |

The benign-case rises are unchanged — the patch buys the
guarantee (a ≥31-frame post-liftoff hold and a vy-proven
completion on every call) and the receipt evidence, not a
different number where the old heuristic happened to behave.

## Tests

test_t3_motor.py: the platform bonk check now also asserts
rise_cut == "bonk"; the stub jump_arc check asserts the new
receipt fields; one NEW live check added — "jump_arc rise ==
raw full-hold (open air)": navigate from volt_past_9e9f
(cross_door LEFT, fall to the 9E9F main floor, walk to x1896),
measure a raw full-hold jump (111 px), reload, navigate again,
and require jump_arc within 3 px of raw with rise_cut
"natural" and a_hold_frames ≥ 31. A profile cut fails it by
~10 px even in a bonk-capped room (71 vs 81) and ~40 px here.

Full regression, exact output lines (14 Dec 2026, post-patch):

- build/verify_fork.py — RESULT: PASS (6/6 checks passed)
- test_t1_hardening.py — RESULT: PASS (14/14 checks passed)
- test_t2_motor.py — T2: 13/13 checks passed
- test_t3_motor.py — T3 MOTOR: 17/17 checks passed (was 16/16;
  +1 new check, no expectation weakened — the bonk check gained
  an assertion)
- test_t4_doors.py — T4 DOORS: 14/14 checks passed
- test_t4_door.py — T4 DOOR: 18/18 checks passed
- test_t5_replay.py — T5 REPLAY: 12/12 checks passed
- test_t6_morph.py — T6 MORPH: 18/18 checks passed
- test_superfx_lite.py — test_superfx_lite: 32/32 checks passed
- test_framepair.py — framepair acceptance: 4/4 checks passed

No suite failed, so no baseline-comparison rerun was needed.

## Checkpoint integrity

Load-only throughout; no states saved. sha256 identical before
and after the whole patch session:
volt_past_9e9f c77d25768630ac75…, volt_missiles_clean
832df8dd5c950d61…, volt_9f11_onplatform_clean 29eb8c3d812f….
VERSION remains 0.5. No GitHub push (separate order).
