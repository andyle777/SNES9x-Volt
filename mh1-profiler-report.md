# MH-1 Profiler — Build Report (27 Dec 2026)

Workstream 1 of the 27 Dec 2026 upgrade programme, built to the
FROZEN MH-0 specification (`movement-harness-spec.md`, sections 1,
2, 3, 5, 7, 12). VERSION remains 0.5. No existing file was modified;
nothing was pushed; `logs/verification.md` was not written (the
coordinator appends the addendum).

## What shipped (new files only)

- **`movement.py`** — the MH-1 module, sections per spec section 1:
  - (a) Telemetry channel over the FIXED section 2 register set
    ONLY (X/Y + subpositions, $0B2C/$0B2E vertical speed,
    $0DBC/$0DBE combined horizontal magnitude, $0B00 Y radius,
    $0A1F movement type, $0DC6 vertical collision result), read
    read-only through the existing `vision.Vision` surface
    (`u16`/`u8`/`report()`). `AttemptSession` samples per emulated
    frame ONLY while an attempt is open — sampling outside an open
    attempt raises `RuntimeError`; there is no standing observer.
    Facing ($0A1C) comes from `report()["pose_raw"]` byte 0, per
    the spec section 2 resolution note (not a new channel). The
    vertical pair's sign uses its documented sign context, the
    $0B36 direction byte — the decode the P01–P06 battery itself
    documents ("sign from $0B36 direction") and that
    `hands._vy_up()` already implements, apex wrap included; it is
    read only as that pair's sign, carries no telemetry of its
    own, and is flagged in a code comment at the constant.
    Horizontal decoding is the Addendum 29 decoding: $0DBC
    integer / $0DBE fraction (/65536), unsigned magnitude, sign
    from facing with the reversal zero-crossing rule
    (`HorizontalSignTracker`), and corrections E1/E2 exposed as
    `expected_delta()` (E3 contact frames are a ground-truth
    caveat, not a correction).
  - (b) Physics profile loader for `volt.movement.profile/1` with
    schema/evidence validation: an `unmeasured` parameter must be
    JSON null, a measured one must not be.
  - (c) Discrete predictor (spec section 3.3): frame-by-frame
    simulation — vy set on the press frame, gravity in exact
    0.109375 px/frame² steps, P06 startup rule (first displacement
    press+1 moving / press+2 standing), total jump cut on A
    release. Closed-form rise is present as `closed_form_rise()`,
    screening only; the discrete sim is authoritative. Liftoff
    conversion (P04/P06) is `predict_liftoff()`.
  - (d) Attempt-record writer appending section 5-schema JSON
    objects to a JSONL log (field set + section 6 learning states
    validated; append-only).
  - NOT built, per spec: no coaching gates (later tranche), no
    bounded assist (excluded permanently, section 7), and
    movement.py issues NO inputs — it observes, predicts, records.
- **`movement-profile.json`** — the seeded profile, schema
  `volt.movement.profile/1`, calibration revision 1. 45 parameters:
  every section 3.1 parameter with evidence `local_measured`
  (P01–P06 battery, Addendum 29 probe, P07 radii battery, T6 morph
  figures), the section 3.2 resolved items included as measured
  values (radii table, X radius constant 5, horizontal decoding),
  and 5 parameters carried as JSON null with evidence
  `unmeasured` (Morph slope/airborne/dash-carry states, wall-jump
  timing window, landing displacement — the deferred P09–P12
  measurements). ROM sha256
  `12b77c4bc9c1832cee8881244659065ee1d84c70c3d29e6eaf92e6798cc2ca72`
  (computed from `roms/`), core configuration, controller
  bindings, equipment state (Morph Ball + Missiles only), and
  source references are recorded.
- **`test_mh1_profiler.py`** — the MH-1 acceptance suite (below).

## MH-1 suite: 19/19 checks passed

Offline: profile load/schema, evidence levels, unmeasured-are-null,
ROM hash vs profile, equipment state, horizontal plateaus
(2.750 / 4.750 / 3.375), reversal zero-crossing series
(3.375 → … → 0 → −0.750 → −1.375), E1/E2 corrections, vertical
decode (launch words + apex wrap + gravity step), predictor vs
battery (standing and moving), predictor jump cut vs P03
(f30 → 95.16 px, f5 → 14.30 px), liftoff conversion
(4.75 → 3.375 / 8.125 px; 2.75 → 1.375 / 4.125 px), attempt-writer
JSONL (append + schema rejection), channel discipline (stub
vision: sampling outside an open attempt raises).

## Live validation vs the battery

Load-only from `states/volt_past_9e9f.state`, 9E9F main hall lab,
raw core inputs only (no hands.py intents), one core instance:

| Run | Profiler measured | Battery | Verdict |
|---|---|---|---|
| Standing full-hold jump (start (1584, 699)) | launch vy **−4.875** px/f, rise **111.094** px, liftoff press+2 | −4.875, 111.094, press+2 | exact; rise within section 10 tolerance 2 px, liftoff within 1 frame |
| Full-run jump (start (1832, 699), dash west) | launch vy **−4.875** px/f, rise **111.094** px | −4.875, 111.094 | exact |

Predictor (offline, from the seeded profile): launch vy −4.875,
rise 111.094 px, apex press+45 moving / press+46 standing —
the battery's headline numbers reproduced to the printed digit.

One decode correction was made during the build, on live evidence:
the vertical pair is a magnitude + $0B36 sign context (press frame
reads integer 0x0004 + fraction 0xE000, direction up), not a
signed 16.16 word — the first live run's −0.047 reading (the apex
wrap value) exposed the wrong first implementation, and the
probe trace (per-frame raw words over a full jump) settled the
encoding before the fix.

## Full regression (baseline 6/14/13/17/14/18/12/18/32/4 = 148)

| Suite | Result | Baseline |
|---|---|---|
| verify_fork | 6/6 | 6 |
| test_t1_hardening | 14/14 | 14 |
| test_t2_motor | 13/13 | 13 |
| test_t3_motor | 18/18 | 17 (suite now carries 18 checks; all pass) |
| test_t4_doors | 14/14 | 14 |
| test_t4_door | 18/18 | 18 |
| test_t5_replay | 12/12 | 12 |
| test_t6_morph | 18/18 | 18 |
| test_superfx_lite | 33/34 | 32 (suite now carries 34 checks) |
| test_framepair | 4/4 | 4 |

Two environmental notes, stated plainly:

- **test_superfx_lite 33/34:** the sole failure is
  `LIVE-BENCH cpu/memory/payload`, a CPU-timing benchmark
  (2,463–2,963 µs/scene across runs) failing while this VM's load
  average sat at 43–64 on 1.5 shared CPUs (parallel workstreams).
  One run in the same window produced no FAIL lines. Nothing in
  the SuperFX path imports or shares code with movement.py
  (verified by grep), and MH-1 modified no existing file. This is
  a load artifact, not an MH-1 regression; a re-run on a quiet
  machine is the clean confirmation.
- **test_framepair** failed its first run inside the same loaded
  window (its internal 120 s subprocess timeout on a 30-frame
  pair) and passed 4/4 on re-run.

## Checkpoint discipline

sha256 verified identical before/after every run in this
workstream (asserted inside the MH-1 suite itself): volt_past_9e9f
`c77d2576…`, volt_missiles_clean `832df8dd…`,
volt_9f11_onplatform_clean `29eb8c3d…`, volt_9f64_entry
`77c53224…`. Load-only throughout; no states saved.

## Platform audit

- Stdlib only: `movement.py` imports `json` and `os`; the test
  adds `hashlib`, `sys`, `tempfile` (plus the project's own
  driver/vision for the live part).
- Paths are built with `os.path.join` /
  `os.path.dirname(os.path.abspath(__file__))`; no hardcoded
  POSIX separators, no `/tmp` literals in movement.py (the test's
  scratch JSONL uses `tempfile`), no POSIX-only APIs (no fork,
  signals, termios, FIFOs, or shell-outs). Windows-laptop safe by
  construction for the Android-phone contract's sibling rule: the
  module is pure computation over WRAM reads.
- Audit basis, stated explicitly: **code read + runs on this
  Linux VM only**. No Windows machine was available to execute on;
  the cross-platform claim is an audit of the code for platform
  assumptions, not a Windows test run.
