# spin_jump A-hold guarantee patch — report (27 Dec 2026, Andy's order)

## What the gap was

Addendum 27 patched `jump_arc` with a native-vy-gated A-hold
guarantee and flagged `spin_jump` as the follow-up: it audited
clean on instrumented evidence (no early cut by default), but it
shared the pre-patch construction — an integer-Y apex heuristic
(hold until y increased on 2 consecutive frames after a real
rise, capped at 90 frames), no native-speed guarantee, and no
hold fields in its receipts. A two-frame up-tick while vy was
still negative would have cut a spin rise at P03 prices
(release at ~frame 20 → 71.02 px of 111.09) with nothing in the
receipt to show it happened. This patch converts spin_jump's
accidental full rise into the same contract jump_arc carries.

## What changed (hands.py, spin_jump only)

- **Rise loop rewritten** to mirror jump_arc's exactly in
  structure. A is released only when one of three measured
  conditions holds:
  - "natural": native vy ≥ 0 (rise complete, via the existing
    `_vy_up()` reader — $0B2C/$0B2E/$0B36, apex zero-crossing
    wrap decoded as signed) AND A held at least
    `JUMP_MIN_HOLD_FRAMES = 31` frames after liftoff;
  - "bonk": the speed zeroes from a large upward value
    (> 0.5 px/frame) in one frame — gravity removes only
    0.109375 px/frame, so a one-frame zeroing is a ceiling, and
    it ends the rise with A still held;
  - "budget": the 90-frame jump-phase cap (unchanged, still
    counted from jump start, after the run-up) or the intent
    budget forces it.
- **Receipt fields**: every spin_jump receipt that attempted a
  rise now states `a_hold_frames` (frames A was held after
  liftoff) and `rise_cut` ∈ {"natural", "bonk", "budget",
  "blocked"} — "blocked" when she never left the ground.
- **Stub-vision fallback mirrors jump_arc's documented
  fallback**: on a stub Vision (no speed registers, `_vy_up()`
  returns None) the completion test falls back to the old
  integer-Y apex rule (two consecutive frames of y increasing
  after a real rise); the minimum hold is a live-physics rule
  and the stub's cartoon jump (apex ~12 frames, cut caps speed
  instead of zeroing it) has no register to enforce it against.
- Signature unchanged (`direction / max_frames / runup_frames /
  settle_frames`); no caller changes; spin-pose verification,
  the run-up, the fall loop, and every status/failure path are
  unchanged. No other intent's behaviour touched; driver.py,
  vision.py, fx.py, replay.py untouched by this workstream.

## Before / after — instrumented live behaviour (9E9F main hall, open air)

Method: load volt_past_9e9f, cross_door LEFT, fall to the main
floor (y 699), walk to the start column; raw control = 14-frame
run-up then direction + A held 130 frames, min-y tracked.
LEFT from x1894, RIGHT from x1598 (both in the verified open
segment east of the hall's floor block). Probe run identically
before and after the patch.

| Case | Before patch | After patch |
|---|---|---|
| Raw full-hold spin LEFT | rise 111 px | rise 111 px |
| spin_jump LEFT | rise 111, ok, spin verified, end (1738, 699), 118 f, **no hold fields in receipt** | rise 111, ok, spin verified, end (1738, 699), 118 f, a_hold_frames 45, rise_cut "natural" |
| Raw full-hold spin RIGHT | rise 111 px | rise 111 px |
| spin_jump RIGHT | rise 111, ok, spin verified, end (1754, 699), 118 f, **no hold fields in receipt** | rise 111, ok, spin verified, end (1754, 699), 118 f, a_hold_frames 45, rise_cut "natural" |

The benign-case rises, trajectories, end positions and frame
counts are identical — the patch buys the guarantee (a
≥31-frame post-liftoff hold and a vy-proven completion on
every call) and the receipt evidence, not a different number
where the old heuristic happened to behave. (Addendum 27's
pre-patch instrumentation likewise recorded ~51 frames of hold
after liftoff by sampling luck; the patched loop's measured
hold is 45 frames — liftoff counted at the first rising frame,
release on the vy ≥ 0 frame with the floor met.)

## Tests

test_t3_motor.py: ONE new live check added — "spin_jump rise
== raw full-hold spin (open air)": navigate from
volt_past_9e9f to the 9E9F hall, measure a raw full-hold spin
jump LEFT (111 px), reload, navigate again, and require
spin_jump LEFT within 3 px of raw, spin_verified, rise_cut
"natural" and a_hold_frames ≥ 31. No existing check weakened
or removed (the file's header doc gains one bullet describing
the new check).

Full regression, exact result lines (27 Dec 2026, post-patch):

- build/verify_fork.py — RESULT: PASS (6/6 checks passed)
- test_t1_hardening.py — RESULT: PASS (14/14 checks passed)
- test_t2_motor.py — T2: 13/13 checks passed
- test_t3_motor.py — T3 MOTOR: 18/18 checks passed (was 17/17;
  +1 new check, no expectation weakened)
- test_t4_doors.py — T4 DOORS: 14/14 checks passed
- test_t4_door.py — T4 DOOR: 18/18 checks passed
- test_t5_replay.py — T5 REPLAY: 12/12 checks passed
- test_t6_morph.py — T6 MORPH: 18/18 checks passed
- test_superfx_lite.py — see caveat below
- test_framepair.py — framepair acceptance: 4/4 checks passed

Every suite at its 14 Dec baseline except T3 (+1, intended)
and SuperFX Lite (below). Total across the nine baseline-stable
suites: 117/117.

**SuperFX Lite caveat (concurrent-edit, not this patch):**
first run this session: 31/32, the sole failure the
LIVE-BENCH cpu/memory/payload timing check. Per standing
discipline it was re-run once — but by then a concurrent
workstream had edited fx.py and test_superfx_lite.py
mid-regression (mtimes 26 Dec 14:41 UTC, after this patch's
hands.py edit at 14:17 UTC; the suite's check count itself
moved 32 → 34 between the two runs). The re-run scored 33/34
with the same sole failure: LIVE-BENCH at 1662.4 µs/scene
against the <1000.0 µs budget, on a 1.5-shared-CPU VM running
two workstreams' regressions at once. Addendum 34 records
this same check failing under tracer overhead (3144.9 µs)
while passing 32/32 untraced and unloaded; the check is a
wall-clock bench, and this patch touches no fx code path
(spin_jump is not exercised by the suite's bench). Reported
as observed, not smoothed over: SuperFX Lite is NOT at
baseline in this session's runs, on a timing check, under
documented concurrent load and concurrent edits to that
suite's own files.

## Platform audit

Pure Python stdlib, same as the rest of hands.py: the patch
adds no imports, no file or OS access, no platform-specific
APIs, path separators, line-ending or POSIX assumptions. The
only new reads are the existing `_vy_up()` WRAM reader and the
existing `JUMP_MIN_HOLD_FRAMES` constant, both already in the
file for jump_arc. Behaviour is emulator-state-driven, so the
Android (Galaxy S20 Ultra) and Windows contracts are unaffected
in kind; no cross-device run was performed from this VM and
none is claimed — the audit above is the verification, per the
cross-device patch rule's audit-instead clause.

## Checkpoint integrity

Load-only throughout; no states saved. sha256 identical before
and after the whole patch session:
volt_past_9e9f c77d25768630ac75a8fdbcc6c987751fbb6c04c4ed2e261b3734c4c99e858c17,
volt_missiles_clean 832df8dd5c950d61a411656e51f1e487a2884a9d97e4a16f080070011d17f3c2,
volt_9f11_onplatform_clean 29eb8c3d812febff6f094171534e3272344147b94b3519983c3ddea57daf76df,
volt_9f64_entry 77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9.
VERSION remains 0.5. No GitHub push (separate order).
logs/verification.md untouched — the coordinator appends the
addendum.
