# T4 Report — Intent Motor: door traversal (cross_door) (14 Dec 2026)

Work order: Andy's order, 14 Dec 2026 (Mission Control voice call):
build T4 of Leia's Intent Motor Library
(leia-review-0.5-2026-12-12.md) — `cross_door`, the door stage
after T1 (c855afdc), T2 (76cfdab4) and T3 (1c888d38). Built and
verified locally. **NOT pushed** — the push is Andy's separate
order, as with T1–T3. VERSION stays 0.5.

## What was built

`hands.py` — one new intent, `cross_door(direction,
max_frames=900, settle_frames=6, stall_after=10,
allow_missile=True)`, in the established T2/T3 pattern: closed
loop over WRAM reads, micro-batches under the T1 contract (seq +
expected_start_frame), intent receipts in the session log,
budgets hard-capped at INTENT_MAX_FRAMES = 1800, statuses ok /
failed_blocked / failed_budget / rejected_invalid. vision.py
was NOT modified (perception freeze held); the reads cross_door
uses — room id, game state, missile count — already existed in
vision (`report()["room"]`, `report()["game_state"]`,
`u16($09C6)`, the missile address the Zebes trek scripts
verified against the HUD). No locomotion was re-implemented:
the approach is the drive loop (walk in `direction`, x-stall
detection from position reads), the settle proof is `_settled()`,
the same measurement `stop()` makes.

Phases:

- **drive** — walk in `direction` until x stalls against the
  closed door cap (or the room changes under her because the
  door stood open).
- **opener** — one shot from the stall point. She is already
  facing the door (she drove into it); a 1-frame direction tap
  re-faces her first, insurance against a prior slide. Then an
  advance test: up to 40 frames of driving, watching the room
  id every 2 frames.
- **ride** — once the room id changes, NO inputs are issued.
  The loop steps empty batches until the room id differs from
  the start AND the game state is 8 again (the transition reads
  game state 11 for ~115–125 frames, measured).
- **settle** — `_settled()` must prove a standstill in the new
  room. An `ok` receipt requires BOTH the changed room id AND
  the measured standstill; anything else is an explicit failure
  receipt, never a false ok.

The weapon is determined **behaviourally, never from a door
table**: beam cycles that advance her make it a beam door; two
consecutive beam cycles with no advance escalate to ONE missile
cycle (SELECT selects missiles in this save's control config —
verified live, below; SELECT again afterwards deselects, since
only missiles are owned, so later beam cycles stay beam). A
missile that opens the door is the opener of record, and the
receipt carries missiles_before / missiles_after. If no cycle
ever advances her (six beam cycles = three times the measured
two, plus the missile attempt), the receipt is `failed_blocked`
with `door` = **"undetermined"** — the intent reports what it
could not determine rather than guessing a door type. Receipts
carry start_room / end_room, start/end position, frames used,
opener, door, shots_fired and the missile counts.

**Scope limit, stated plainly:** horizontal doors only.
`cross_door("UP")` / `("DOWN")` return `rejected_invalid`. No
vertical door is reachable from Andy's checkpoints (9E9F's
entrance hatch is a one-way drop, proven in the T3
revalidation), so no untested vertical path was shipped.

## The crossing pattern — measured before it was coded

Probe build/t4_probe2.py, hand-driven on the real core:

| Leg | Stall x | After shot 1 | Transition | Arrival (settled) |
|---|---|---|---|---|
| 9F11 west door → 9E9F | 37 | advance to x=20, stall again | fires in 2nd cycle's advance | 9E9F (2004, 651) |
| 9E9F east door → 9F11 | 2011 | advance to x=2028, stall again | fires in 2nd cycle's advance | 9F11 (49, 139) |
| A107 east door → 9F11 | 219 | advance to x=236, stall again | fires in 2nd cycle's advance | 9F11 alcove (49, 395) |
| 9F11 alcove → A107 | 37 | advance to x=20, stall again | fires in 2nd cycle's advance | A107 (209, 139) |

All four doors: exactly two shot cycles. The first shot opens
the cap and she advances ~17 px into the doorway and stalls at
its inner edge; the second cycle carries her through. (The
mechanism behind the second stall — cap animation vs a second
cap layer — was not pinned down; the intent loop is built
around the measured pattern, not a theory of it.) Ride-out:
game state 11 for 23–25 samples at 5-frame spacing
(~115–125 frames), then 8 in the new room.

Two probe lessons worth keeping:

- **Facing is the whole shot.** The first probe
  (build/t4_probe.py) backed off by holding AWAY from the door
  before firing — which turns Samus around, so 222 shots went
  the wrong way and no door ever opened. The intent fires from
  the stall point, facing the door, no back-off.
- **Point-blank door fire works.** Addendum 10's dud lesson
  (shots spawning inside a tile and freezing) was about type-C
  shot BLOCKS. Door caps open from shots fired at the face —
  4 of 4 doors here. The report records the distinction so the
  old lesson is not over-applied.

**Missile selection, verified live** (probe P5, scratch session
from volt_missiles_clean, nothing saved): fire with no
selection → beam, missiles stay 5/5. SELECT, then fire →
missiles 5 → 4. So SELECT selects missiles and X fires them in
this save's control config, and the count read at $09C6 tracks
it. The escalation path is therefore grounded live even though
no live missile DOOR was exercised (below).

## Test results

test_t4_doors.py — **14/14 PASS** (8 stub contract checks on a
door-world sim + 6 live):

Stub: no-vision and bad-args rejection (0 frames); beam door ok
(opener beam, 2 shots, missiles untouched); missile door ok via
escalation (exactly one missile, 5 → 4); missile door with an
empty rack → failed_blocked / undetermined; escalation disabled
→ failed_blocked, no missile spent; plain wall → failed_blocked
/ undetermined with the one escalation missile accounted;
10-frame budget → failed_budget.

Live (checkpoints load-only):

| Check | Result | Frames | End position |
|---|---|---|---|
| 9F11 west door → 9E9F | ok, beam, 9F11→9E9F | 242 | (1992, 651) |
| 9E9F east door → 9F11 | ok, beam, 9E9F→9F11 | 236 | (55, 139) |
| A107 east door → 9F11 alcove | ok, beam, A107→9F11, missiles 5→5 | 276 | (55, 395) |
| 9F11 alcove → A107 | ok, beam, 9F11→A107 | 238 | (200, 139) |
| A107 west (no door) | failed_blocked, undetermined, missiles 5→4 accounted | 435 | — |
| 10-frame budget | failed_budget | 10 | — |

ENERGY 99/99 at every live check. No deaths. No checkpoint
earned or claimed — Floor B remains uncrossed; T4 does not
change that, and the pink door beyond it was not touched.

Regression, baseline-identical: test_t1_hardening.py 14/14,
test_t2_motor.py 11/11, test_t3_motor.py 15/15,
test_framepair.py 4/4, build/verify_fork.py 6/6,
build/test_sight.py ALL SCENE ASSERTIONS PASSED.

Checkpoints verified byte-identical after all work (sha256):
volt_past_9e9f.state c77d2576…, volt_missiles_clean.state
832df8dd…, volt_9f11_onplatform_clean.state 29eb8c3d… — the
same values as before the build. No scratch states were saved
by the T4 work; the probes and tests ran load-only.

## The missile door — stated plainly

**No missile door was exercised live, because none is
reachable from Andy's three checkpoints.** The only missile
door in the reachable rooms is 9F11's pink east door (→ 9F64),
and it sits beyond Floor B, which T3 did not cross. It was not
manufactured, detoured to, or claimed. What IS live-verified:
the escalation's mechanics (SELECT selects, X fires, $09C6
counts down 5 → 4) and its accounting (the A107 no-door failure
spent exactly one missile in-session and the receipt shows
5 → 4). What is stub-verified only: a missile door opening to
the escalation. The first live missile-door crossing waits on
Floor B.

Also unreachable by walking, for the record: the 9F11 → A107
direction from inside 9F11's upper room needs the row-25 morph
tunnel (morph is a separate, unbuilt Leia primitive). T4
crossed that door pair from the A107 side and straight back
from the alcove — both directions of the DOOR were exercised;
the morph-gated approach to it was not, and is not claimed.

## Andy's question — rapid fire and charge shots

Asked 14 Dec 2026 (voice): can the hands rapid-press for
blasting, and can it charge shots?

- **Rapid fire: yes, at the batch layer.** The contract runs
  arbitrary button patterns at 1-frame granularity — a batch is
  (buttons, frames) with frames ≥ 1, so a rapid-fire sequence is
  just repeated press/release batches (e.g. X for 2 frames, off
  for 2, …), each one seq-bound and freshness-checked like any
  other command. There is no dedicated rapid-fire intent (none
  was in Leia's list); it composes from batches. The practical
  ceiling is the game's, not the harness's: the Power Beam fires
  once per press — holding X does NOT auto-repeat — so each shot
  needs a release and a fresh press, which is exactly the
  pattern batches express.
- **Charge shots: untestable in this run — the loadout has no
  Charge Beam.** Items read $09A4 = 0x0004 (Morph Ball only) in
  every probe today; the run's acquisitions are Morph Ball +
  Missiles 5/5, nothing else. Without the Charge Beam item,
  holding X fires a single Power Beam shot and nothing charges,
  no matter how long the hold. No charge mechanics were built
  (per the work order); when the Charge Beam is acquired in a
  future run, charge behaviour becomes testable and a hold-based
  batch already expresses the input it needs.

## Honest limits

- The second-stall mechanism at the doorway's inner edge is
  described, not explained (see above).
- The missile-door branch of cross_door has never fired on a
  real door — stub-proven, mechanics-proven, door-unproven.
- cross_door does no vertical alignment: the caller must place
  Samus on the door's floor (every checkpoint door used here
  starts aligned). A door on another level of the same room is
  the caller's navigation problem (T2/T3), not T4's.
- During the drive phase cross_door does not fail on a fall —
  a door below a drop is legitimately reachable by falling —
  so an intent aimed across open geometry will keep driving on
  the lower floor until it stalls or the budget ends. The
  failure receipts stay honest either way.
