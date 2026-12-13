# T4 Report — Intent Motor: cross_door, spec-compliance pass (14 Dec 2026)

Work order: Andy's order, 14 Dec 2026 ("we should work on
T4 now"), scope approved in the same conversation: one
intent, `cross_door`, tested from the existing checkpoints
on the 9E9F east door and the 9F11 bottom door, both
directions where reachable. Built and verified locally.
**NOT pushed** — the push is Andy's separate order, as with
T1–T3. VERSION stays 0.5.

## Read this first: the base build pre-existed

The dispatch brief stated that nothing existed yet and that
this agent was the real start. That was not true when the
work began. On inspection, a complete T4 implementation
had already landed minutes earlier (hands.py mtime
13 Dec 23:32 UTC; probes at 23:30 UTC): `cross_door` in
`hands.py`, `test_t4_doors.py`, `t4-doors-report.md`, and
Addendum 17 in `logs/verification.md`, documenting the
build as complete and not pushed. This pass did NOT write
that implementation. It re-ran its suite (14/14 as landed),
audited it against the work order, found three spec gaps,
and closed them. What follows separates the two layers
honestly: the landed build's mechanics stand (its crossings
are real and re-verified here); the corrections below are
this pass's work.

## The three gaps and their fixes (all inside cross_door)

1. **No `stage` in receipts.** The work order requires the
   receipt to report the precise failure stage: approach /
   open / transition / arrival-verify. The landed receipts
   carried none. **Fix:** every receipt now carries
   `stage`, set as the intent moves between phases and
   never overwritten by `finish()`. A tiny budget ends at
   "approach"; the refusal and the undetermined verdict end
   at "open"; a wrong-destination crossing ends at
   "transition"; every `ok` ends at "arrival-verify".
2. **No refusal for an insufficient rack.** The landed
   design returned `failed_blocked`/`undetermined` when a
   missile door met an empty rack. The work order requires
   a hard receipt-level refusal. **Fix:** at the escalation
   point (two consecutive beam cycles with no advance), a
   rack below the door cost returns
   `rejected_insufficient_ammo` with zero missiles spent.
3. **No destination verification, and a wrong cost model.**
   The landed code accepted ANY room change as success,
   and its escalation fired ONE missile cycle. Super
   Metroid pink/red doors cost **5 missile hits** — the
   whole current rack. Under the landed code a real pink
   door could never have opened: one hit, no advance, read
   as "not missile-openable". **Fixes:**
   `MISSILE_DOOR_COST = 5`; the escalation is a ladder of
   up to 5 missile cycles that stops at the first cycle
   which advances her (a door that opens on one hit still
   spends one — the landed stub check at 5→4 still passes);
   and a new `expect_room` parameter (last, default None)
   verifies arrival in the caller's destination — a
   crossing into any other room is `failed_blocked` at
   stage "transition", with `end_room` reporting where she
   actually arrived. A malformed `expect_room`, or one
   equal to the start room, is `rejected_invalid`, zero
   frames.

   Trade-off, stated plainly: at a plain wall with a full
   rack the ladder now spends all 5 missiles in-session
   before `failed_blocked` (the landed design spent 1).
   That is the honest price of distinguishing a pink door
   from a wall behaviourally — they look identical until
   the fifth hit lands or doesn't. Checkpoints are
   load-only, so the run's missiles are never at risk.

## What the landed build established (re-verified here)

- Control config in this save: **X = fire**, A = jump,
  B = dash. Door caps open to a beam shot fired FROM the
  stall point, facing the door (the first probe failed all
  crossings by backing off first — holding AWAY turns
  Samus around; 222 shots fired the wrong way).
- Every reachable blue door takes two shot cycles: shot 1
  opens the cap, she advances ~17 px into the doorway and
  stalls at its inner edge; cycle 2 carries her through.
- The transition (game state 8 → 9 → 11, room id flipping
  during state 11) is ridden hands-off; the intent issues
  no inputs until the new room reports state 8, then
  proves a standstill (`_settled()`) before claiming ok.
- SELECT selects missiles in this save's config (verified
  live: SELECT + fire drops the count 5 → 4; unselected
  fire leaves it at 5); the intent deselects after a
  missile cycle so later beam cycles stay beam.
- Vertical doors are `rejected_invalid`: 9E9F's entrance
  hatch is a one-way drop and no vertical door is
  reachable from the checkpoints. 9F11 → A107 from the
  upper room is morph-gated (row-25 tunnel; morph is a
  separate unbuilt primitive) — the pair was crossed both
  ways from the A107 side.

## Test results (actual counts, all run 14 Dec 2026)

- **test_t4_door.py (new spec suite): 18/18 PASS** —
  11 stub checks on an hp-model door world (beam door =
  1 beam hit, missile door = 5 missile hits, cross-kind
  hits useless, plain wall never opens) + 7 live checks.
- **test_t4_doors.py (landed suite): 14/14 PASS** —
  after three expectation corrections required by the
  corrected cost model (below).
- **Regression, baseline-identical:** verify_fork 6/6,
  test_t1_hardening.py 14/14, test_t2_motor.py 11/11,
  test_t3_motor.py 15/15, test_framepair.py 4/4,
  build/test_sight.py ALL SCENE ASSERTIONS PASSED.
- **ENERGY 99/99** asserted in every live check of both
  T4 suites. No deaths.

## Live crossings (expect_room asserted in the spec suite)

| Crossing | Result | Frames | End position | Missiles |
|---|---|---|---|---|
| 9F11 west door → 9E9F | ok, stage arrival-verify | 242 | (1992, 651) | — (no rack) |
| 9E9F east door → 9F11 | ok, stage arrival-verify | 236 | (55, 139) | — |
| A107 east door → 9F11 alcove | ok, stage arrival-verify | 276 | (55, 395) | 5 → 5 |
| 9F11 alcove → A107 | ok, stage arrival-verify | 238 | (200, 139) | 5 → 5 |

All four are beam doors (`opener`/`door` = "beam"); no
missile was spent on any real crossing.

## The refusal, proven live; the pink door, stated plainly

- **Live refusal:** from `volt_past_9e9f.state`,
  `cross_door("RIGHT", expect_room=0x9F64)` drives east on
  9F11's top floor and stalls at **(59, 139)** against a
  block formation (tile row 8: solid tiles at cols 4–5,
  C shot blocks at cols 6–9 — probe `build/t4_dev3.py`).
  Two beam cycles produce no advance; the rack is empty
  (0 < 5); the receipt is `rejected_insufficient_ammo`,
  stage "open", M 0 → 0, 142 frames, still in 9F11,
  ENERGY 99. Labelled honestly: the refusal fired at a
  beam-proof barrier, not at the pink door itself —
  `cross_door` does not jump, and the door is not
  reachable on foot from any checkpoint.
- **The pink door (9F11 east → 9F64)** sits beyond that
  barrier and beyond Floor B, which T3 left uncrossed.
  No live proof was attempted and no checkpoint missiles
  were spent forcing it — per the work order, it is out
  of scope for live proof. The missile-door code path is
  proven in the stub layer instead: the ladder opens a
  5-hit door spending exactly 5 (M 5 → 0, opener
  "missile"); racks of 4 and 0 are refused at the
  escalation point spending nothing; `allow_missile=False`
  suppresses both the ladder and the refusal
  (`failed_blocked`, M 5 → 5).
- **Full ladder at a real non-door:** from
  `volt_missiles_clean.state`, `cross_door("LEFT")` at
  A107's west wall/statue → `failed_blocked`, door
  "undetermined", stage "open", M 5 → 0 (in-session only),
  679 frames, ENERGY 99.
- **Wrong destination (stub):** door to 9E9F crossed with
  `expect_room=0xA107` → `failed_blocked`, stage
  "transition", `end_room` 0x9E9F — the crossing is real;
  the destination check is what failed.
- **Tiny budget (both layers):** `failed_budget`, stage
  "approach", 10 frames.

## Files touched

- `hands.py` — `cross_door` only: `MISSILE_DOOR_COST = 5`
  constant, `stage` / `expect_room` / `missiles_required`
  receipt fields, the refusal + ladder escalation,
  `expect_room` validation and arrival check, docstrings.
  No other intent changed.
- `test_t4_door.py` — NEW (the spec suite named in the
  work order).
- `test_t4_doors.py` — three expectation corrections where
  the corrected cost model changes the landed file's own
  checks: stub wall and live A107-west now expect
  missiles 5 → 0 (was 5 → 4); stub empty-rack missile
  door now expects `rejected_insufficient_ammo` (was
  `failed_blocked`). The landed stub missile-door check
  still passes unchanged at 5 → 4 (that world opens on
  the first missile; the ladder stops there).
- `logs/verification.md` — Addendum 18 appended.
  Addendum 17 was NOT edited; it stands as the landed
  build's record.
- `build/t4_dev1.py`, `build/t4_dev2.py`, `build/t4_dev3.py`
  — this pass's dev probes (manual crossings; pink-door
  reachability).
- **vision.py: untouched** (perception freeze held).
  **driver.py: untouched** — no T1-contract change was
  needed. No states were saved by any of this work; all
  sessions were load-only.

## Checkpoint integrity

Andy's three checkpoints, md5 after all work — identical
to the values recorded at the T3 revalidation, before any
T4 work:

- `states/volt_past_9e9f.state` —
  `d7268afbc28513b8000e2cb075db317e` ✓
- `states/volt_missiles_clean.state` —
  `490e5cc4890a0c49745df92cf532b3e2` ✓
- `states/volt_9f11_onplatform_clean.state` —
  `fca899eeafcb537ab537da12dce0c41f` ✓

**Verdict: T4 is built to spec and verified.** The four
reachable crossings pass with destination verification;
the refusal and the 5-hit missile path are proven (stub
for the door itself, live for the refusal); the pink
door's live proof remains blocked by Floor B and the
x=59 barrier, exactly as scoped. Not pushed — that order
is Andy's.
