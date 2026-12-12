# T2 Report — Intent Motor: walk / stop / brake (12 Dec 2026)

Work order: Andy's tap, 12 Dec 2026, SNES9x VOLT chat. Stage T2 of
Leia's Intent Motor Library (leia-review-0.5-2026-12-12.md).
Built locally only — NOT pushed. VERSION stays 0.5 (Andy's call).

## What was built

`hands.py` — three intent primitives on the Hands class, all closed
loops over free WRAM position reads (vision.report(): samus_x /
samus_y), driving micro-batches through the T1 contract (seq +
expected_start_frame binding on every micro-batch):

- `walk_to_x(target_x, max_frames=600, tolerance=2, step=2,
  stall_after=30, settle_frames=6)` — approach mode drives toward
  the target; arrival mode (entered within max(tolerance+2, |v|*6)
  px) counter-holds against momentum at |v| >= 1.5 px/frame, creeps
  1 frame at a time below that, and claims "ok" only on a measured
  standstill within tolerance+2 of the target on the starting
  ground level.
- `brake(max_frames=120)` — measures slide direction over a 4-frame
  window, counter-holds until a released settle check passes.
  Already-stopped is an honest "ok" (frames_advanced = 4, the
  measurement window).
- `stop(max_frames=180)` — release everything, "ok" on a measured
  standstill (x moves <= 1 px over the settle window). Never
  counter-steers; on a slide it can honestly fail_budget.

Intent receipts join the session receipt log:
{"kind": "intent", "intent", "session_id", "status",
"frames_advanced", "start_frame", "end_frame", "start_pos",
"end_pos", ...}. Statuses: ok / failed_blocked / failed_fell
(walk_to_x only: y left the starting level by > 8 px — an x match
down a drop is not a walk) / failed_budget / rejected_invalid
(includes no-Vision: intents measure position, so without a Vision
there is nothing to close the loop with). Budgets hard-capped at
INTENT_MAX_FRAMES = 1800.

## Incidental fix — vision.py WRAM restype guard

test_t2_motor.py caught a latent bug: Vision.__init__ only set the
retro_get_memory_data restype when it was None, but an unbound CDLL
function defaults restype to c_int — the guard never fired, and
Vision only worked because callers (framepair.py, session scripts)
set the pointer restype first. Guard now treats c_int as unset.
Plumbing fix, no perception behaviour change; flagged for Leia's
"WRAM pointer cached without size/lifetime check" finding, which
remains otherwise open.

## Controller lessons (measured, live)

1. Bang-bang control oscillates: at walk speed a 2-frame step jumps
   the tolerance window; first live walk burned a 600-frame budget
   circling the target.
2. Releasing is not braking: a released Samus at full walk speed
   coasts ~14 px in 6 frames — the first arrival phase slid her
   clean off the 9F11 platform's east edge (151 -> 165, then
   falling). Arrival must counter-hold, which is brake()'s move.
3. One test-sequence bug was the test's, not the intent's: a
   24-frame run-up drove Samus off the platform before brake() was
   called, and the "edge walk" check then started on the wrong
   floor. Run-ups shortened to 10 frames; the intent re-verified
   innocent from a clean platform start (failed_fell at (78, 244),
   38 frames).

## Verification (pre-finalize, actual output)

- `python3 test_t2_motor.py` — **11/11 checks passed** (6 stub
  contract tests: rejected_invalid / failed_blocked at 30 frames /
  failed_budget / reachable-ok / brake-at-rest / stop-at-rest;
  5 live tests on states/volt_9f11_onplatform_clean.state, loaded
  read-only: walk left ok (126, 235) in 32 frames, walk right ok
  (147, 235) in 45 frames, brake ok standstill x 153 -> 153 over
  12 idle frames, stop ok x 133 -> 133, edge walk failed_fell).
- Regression, all baseline-identical: test_t1_hardening.py 14/14,
  test_framepair.py 4/4, build/verify_fork.py 6/6.

## Files changed (local only)

- hands.py (T2 primitives + docstring + INTENT_MAX_FRAMES)
- vision.py (restype guard fix, comment records the find)
- test_t2_motor.py (new)
- t2-motor-report.md (this file)

Push awaits Andy's order, same as T1's did. Next stage on Leia's
plan: T3 jump-arc + wall-jump — the Floor B stage.
