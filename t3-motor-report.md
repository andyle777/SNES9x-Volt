# T3 Report — Intent Motor: jump-arc + wall-jump (14 Dec 2026)

Work order: Andy's order, 14 Dec 2026 ~07:24 AEDT (voice, Mission
Control chat): "Yeah, go. Push it to GitHub." — covering both the
T3 build and the push. Stage T3 of Leia's Intent Motor Library
(leia-review-0.5-2026-12-12.md). VERSION stays 0.5 (Andy's call).

## What was built

`hands.py` — four intent primitives on the Hands class, following
T2's patterns exactly: closed loops over free WRAM position reads
(vision.report(): samus_x / samus_y), micro-batches under the T1
contract (seq + expected_start_frame binding), intent receipts in
the session log, statuses ok / failed_blocked / failed_fell /
failed_budget / rejected_invalid, budgets hard-capped at
INTENT_MAX_FRAMES = 1800.

- `jump_arc(direction=None, target_x=None, max_frames=360,
  tolerance=6, min_rise=20, settle_frames=6)` — A held to the
  apex (tracked from WRAM Y), released for the fall; success =
  measured rise >= min_rise and a landing within 8 px of the
  start level, plus an optional ground creep to target_x
  (T2's arrival mode, factored out as `_creep_to_x` and shared).
  A bonked ceiling is `failed_blocked` with the measured
  apex_rise in the receipt.
- `spin_jump(direction, max_frames=360, runup_frames=14,
  settle_frames=6)` — run-up, jump with the direction held, and
  success REQUIRES an observed spin: the receipt carries
  `spin_verified`, read from the pose byte (below). A jump that
  never shows the spin pose is `failed_blocked`, never ok.
- `wall_jump(wall_side, max_frames=600, max_kicks=3)` — phase
  machine: engage (run-up to full walk speed, jump from a
  grounded read, A held to the apex) → press (hold toward the
  wall until spin contact: x pinned while airborne, in the spin
  pose for that wall) → turn (hold away >= 3 frames, still in
  contact) → kick (fresh A with away held, A KEPT held) → rise
  (away + A held to the kick's apex). "ok" only when a kick
  produces a measured rise >= 16 px, judged at the apex, with
  kick_y / apex_y in the receipt. Entered mid-spin (chained
  from spin_jump or a previous kick) it starts at press.
- `land_at(target_x, max_frames=600, tolerance=3,
  settle_frames=6)` — for calls made while airborne: steer
  toward the target in the air, and on touchdown run the
  counter-hold creep (T2's coast lesson) until a measured
  standstill within tolerance on the touchdown level. Slipping
  off the touchdown level twice is `failed_fell`.

## Spin state — from existing instrumentation, nothing invented

The spin read already existed: byte 0 of vision.report()'s
`pose_raw` (WRAM $0A1C, Samus's current pose). Values verified
live this session (frame-by-frame traces on the real core):

- 0x19 = spin jump facing right, 0x1A = spin jump facing left.
- 0x84 = the wall-jump kick off a right-hand wall.
- CORRECTION to Addendum 11: 0x51 is NOT a wall-jump stance. It
  belongs to the normal-jump family (seen rising and falling in
  normal jumps; a from-standstill jump rises as 0x30 first),
  and it overlays wall contact for as long as A stays held. The
  Addendum's single "stance" observation was a normal jump
  beside a wall, and its "weak launches" were ordinary jump
  drift. Leia's spin-first mechanics were right; the stance
  reading was not. No stance phase exists in wall_jump.

## Controller lessons (all measured live this session)

- The kick eats early presses: A pressed during the first ~3
  away frames of the turn is consumed by the turn (away+0/1/2
  all dead); the kick must come after >= 3 away frames, while
  she is still in contact.
- A is the jump's throttle everywhere: releasing A as the spin
  pose appears cuts the engage jump to ~0 px of rise; a 1-frame
  A tap on the kick shows pose 0x84 but ~0 px of launch (three
  kicks in a row); the same kick with A held rose 76 px.
- Rise steering: steering back TOWARD the wall during a kick's
  rise re-pins her and kills the rise (18 px); holding AWAY to
  the apex gives the full rise (76 px).
- Short walls need a short count: the 9F11 shaft tile is 16 px
  tall (~6 frames of slide at full fall speed); a 4-frame
  contact count finishes below it and the kick fires into open
  air. Contact threshold is 2 frames.
- Contact must be in the spin pose for that wall: a non-spin
  fall pinned at the wall's x does not count (no wall jump out
  of it; the kick press is eaten and she falls).
- The kick is judged at its apex, not at the 16 px threshold:
  returning mid-rise strands the caller with the remaining
  velocity cut by the A release (55 px of rise in hand, 3 px
  realised, measured).
- False-launch guard: if she falls > 4 px below the kick point
  during the kick phase, the kick is blown — anything rising
  after that is a landing re-jump on the held A (which the game
  does produce), not a wall kick, and is not claimed.
- Engage needs a grounded trigger: A added while she runs off
  a lip is wasted in the air, and a held A on landing produces
  a NORMAL jump (no spin, no wall jump). The engage aborts
  `failed_blocked` if she leaves the start floor before a
  grounded jump can trigger.
- Baseline jump height (no items): ~24 px standing, ~31 px
  with a run-up. The wall kick is the only high-rise move in
  the current loadout (~70-85 px).
- 9F11 geometry, tile-verified through vision.tile_type (the
  earlier decompressed-map row alignment was off; these are
  the harness's own reads): the top floor's surface is y160
  (standing centre ~139); a solid layer at tile row 11
  (y176-191) caps every rise in the west shaft — her head
  stops at y176, kick apexes at centre 195; the row-12 slab
  above the platform (underside y~208) leaves 8 px of jump
  headroom from the platform (centre 235).

## Tests

test_t3_motor.py — 15/15 PASS. Stub layer (flat stub + a small
physics sim with the spin/kick flags removable): no-vision and
bad-arg rejection for all four intents; flat jump_arc blocked;
budget exhaustion; sim ok for all four intents (spin_verified
True; wall kick rise 48 px in the sim); no-spin spin_jump
blocked; kick-disabled wall_jump blocked. Live layer
(checkpoints loaded read-only):

- jump_arc on the platform: failed_blocked, apex_y 227,
  apex_rise 8 (the slab bonk).
- spin_jump LEFT off the platform: ok, spin_verified True,
  end (69, 299).
- wall_jump RIGHT from the ledge: ok, kicks 1, kick_y 266,
  apex_y 195, end (69, 196).
- land_at(110) after a running spin jump east: ok, end
  (109, 235).

Regression, all baseline-identical: test_t2_motor.py 11/11,
test_t1_hardening.py 14/14, test_framepair.py 4/4,
build/verify_fork.py 6/6, build/test_sight.py ALL SCENE
ASSERTIONS PASSED. vision.py NOT modified (perception freeze
held; no guard fix was required).

## Floor B proof attempt — attempted, NOT crossed

From states/volt_9f11_onplatform_clean.state (149, 235),
ENERGY 99/99, using only the new T3 primitives plus plain
batches for the west walk (walk_to_x's fell rule trips on the
32 px slope down to the ledge — noted, not fixed here):

- wall_jump RIGHT from the west ledge: ok — kicks 1,
  kick_y 263, apex_y 195, end (69, 196), 77 frames. She ends
  the kick at its apex, already in contact with the west
  segment's east face.
- wall_jump LEFT chained immediately: ok — kicks 2 (the first
  kick was weak and re-pressed), kick_y 225, apex_y 195,
  end (88, 196), 48 frames.
- land_at(40) to settle: ok, end (43, 267) — back on the west
  ledge. Room still 9F11, ENERGY 99/99, no damage.

Verdict: both wall jumps work as designed, chained, with
verified rises — but every rise in the shaft caps at centre
195 (her head at the y176 ceiling layer), and the top floor
needs a standing centre of ~139 (surface y160). The shortfall
is ~56 px of centre height, and the kick launches her away
from whichever face she must end above, so no chain of the
current primitives closes it. Alternative routes probed during
development met the same ceiling: a dash jump from the
platform (apex centre 220, slab bonk), spin jumps toward the
gap (24-31 px of rise in this loadout), kicks off the shaft
tile at every measured height (apex 195 in all cases). The
crossing is NOT claimed. No new checkpoint was earned;
Andy's three clean checkpoints are untouched.

## Files changed

- hands.py (T3 primitives + module docstring, incl. the 0x51
  correction)
- test_t3_motor.py (new)
- t3-motor-report.md (new, this file)
- logs/verification.md (Addendum 15)

Pushed to GitHub under Andy's order above; the push record is
Addendum 16 in logs/verification.md (appended after the push,
rides the next one, per the T2 pattern).
