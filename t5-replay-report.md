# T5 — Deterministic Replay / Regression (SNES9x VOLT)

Built 14 Dec 2026 at Andy's order. Leia Intent Motor Library stage T5 —
the final stage of the T1–T5 sequence (Leia review, 12 Dec 2026). Leia's
T5 text is one line ("T5 deterministic replay/regression"), so the shape
below follows the stage's intent: a recorded session replays
deterministically and the replay's outcome is verified identical, so
harness behaviour changes get caught by replay regression instead of by
hand. NOT pushed to GitHub — the push is Andy's separate call, as with
every prior stage. VERSION stays 0.5.

## What was built, and where

One new file: **replay.py** (beside hands.py/driver.py; neither
modified). vision.py is only read through its existing report()/u16()
surface — the perception freeze held, no exception needed.

- **record(core, vision, state_path, ops)** — loads the state
  (load-only), runs the standard 30-frame settle the live suites use,
  then issues the op stream through a fresh Hands session. An op is an
  intent call (`{"kind": "intent", "name", "args"}` — any of the eight
  built intents) or a raw batch (`{"kind": "batch", "buttons",
  "frames"}`). The recording captures: the starting state's path +
  sha256, the settle length, a start snapshot, and per op the issue
  frame (relative to session start) and the measured outcome —
  status, frames advanced, start/end position, a world snapshot
  (room, x, y, energy, missiles, game state), and the intent's
  measured extras when present (stage, door, missiles before/after,
  end room, apex, kicks, spin_verified). Absolute frame counters and
  the session id are excluded from outcomes: frames_advanced and the
  relative issue frame carry the same information deterministically.
- **replay(core, vision, recording)** — refuses before running a
  single frame when the state file's sha256 differs from the
  recording's (`rejected_state_mismatch`) or the recording format is
  unknown (`rejected_invalid_recording`). Otherwise it re-issues the
  stream with the CURRENT intent code and diffs every op's outcome
  field-by-field. Verdicts: `pass`, `diverged` (each divergence names
  the op index, the field, expected vs actual), or the rejections
  above. An op that cannot be executed (unknown intent, bad args)
  ends the replay as `diverged` with the error localised at its
  index — flagged, never silently absorbed.
- **Why op level, not batch level:** intents compile down to
  execute() batches, so a batch-level replay would faithfully
  reproduce an old intent's batches even after the intent's code
  changed. Recording the intent calls means replay re-runs the
  current code — a behaviour change surfaces as an outcome diff.
  That is the regression property T5 exists for.
- **Banked recordings:** recordings/t5_platform.session.json and
  recordings/t5_doors.session.json — the two sessions below, saved
  by the test suite as standing regression artifacts.

## Determinism evidence (actual numbers)

Platform session, from volt_9f11_onplatform_clean.state (start
(149,235), room 9F11, missiles 5): walk_to_x(110) ok 56f →
walk_to_x(147) ok 36f → jump_arc **failed_blocked** 29f (the Floor B
slab bonk — a failure receipt replays identically too) → spin_jump
LEFT ok 51f, end (94,235) → stop ok 8f. **180 frames total.**
Recorded twice: the two recordings are deep-equal. Replayed twice —
the second replay on a freshly constructed core instance — both
`pass`, 5 ops checked, 0 divergences, final snapshot identical
(room 9F11, (94,235), ENERGY 99/99).

Door session, from volt_past_9e9f.state (start (43,139), room 9F11):
cross_door LEFT (expect_room 9E9F) ok **242f** → stop ok →
cross_door RIGHT (expect_room 9F11) ok **236f** → stop ok.
**494 frames total**, ends back in 9F11 at (55,139), ENERGY 99/99.
The 242/236 frame counts are the same values the T4 suites measured
in separate processes (Addenda 17–18) — cross-process determinism
confirmed again. Replay: `pass`, 4 ops checked, 0 divergences; the
banked file loaded from disk replays `pass` as well.

## Divergence detection (proof, from the suite)

- Tampered op argument (walk target 110 → 140): verdict `diverged`,
  first divergence at **index 0**, field frames_advanced
  (expected 56, actual 15) — localised to the changed op.
- Tampered recorded outcome (op 1's status rewritten to
  failed_budget): verdict `diverged`, divergence at **index 1**,
  field status (expected failed_budget, actual ok).
- Unknown intent (op renamed to `morph`, a Leia primitive that is
  not built): verdict `diverged` at index 1, field `__execute__` —
  flagged, not run.
- Mismatched starting state (platform recording replayed against
  volt_missiles_clean.state): `rejected_state_mismatch`,
  ops_checked 0, and the core's frame counter provably unchanged
  (2442 → 2442) — the rejection happens before any frame runs, so
  a wrong-state replay can never produce a false pass.

## Tests

test_t5_replay.py: **12/12 PASS** (all live; replay is a property of
the emulator + intent stack, so there is no stub layer).

Full regression, baseline-identical: build/verify_fork.py 6/6,
test_t1_hardening.py 14/14, test_t2_motor.py 11/11,
test_t3_motor.py 15/15, test_t4_doors.py 14/14, test_t4_door.py
18/18, test_framepair.py 4/4, build/test_sight.py ALL SCENE
ASSERTIONS PASSED.

## Constraints held

- Andy's three checkpoints load-only and byte-identical after all
  work — sha256 before and after: volt_past_9e9f c77d2576…,
  volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean
  29eb8c3d… (identical pairs). No scratch states were saved at all:
  record/replay never write states.
- vision.py, driver.py, hands.py unmodified. The ROM never left the
  machine. Nothing pushed. VERSION 0.5.

## Deviations from spec / left unproven, stated plainly

- Leia's T5 definition is a single line, so there was little to
  deviate from; the op-level (not batch-level) recording choice is
  the one design judgement, justified above.
- Replay verifies intent/batch op streams issued through Hands.
  Raw core-level input scripts (driver.run_frames with a script
  dict, used by older trek scripts) are outside the recording
  format — those predate the intent contract and are not covered.
- Determinism is proven for the two banked sessions (9 ops total,
  674 frames) across repeated runs and a fresh core instance. It is
  not a proof about arbitrary-length sessions; a longer recording
  is exactly what the facility now makes cheap to add.
- The morph primitive remains unbuilt (it was never a T5 item);
  T5's unknown-intent check uses it as the example of a flagged,
  unexecutable op.
