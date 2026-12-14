# SuperFX Lite Layer — FX-0..FX-5 build report (14 Dec 2026)

Build of Leia's IATT design (`leia-superfx-lite-design-2026-12-14.md`)
under Andy's authorization of 14 Dec 2026, which lifted the
perception freeze for this subsystem only. Baseline: GitHub head
48a85401 (T6); local tree matched it. FX-6 / SFL-7 (the per-frame
WRAM micro-observer) was NOT authorized and was not built or
prototyped. VERSION remains 0.5. Nothing pushed to GitHub.

Files: `superfx-lite-spec.md` (new, FX-0), `fx.py` (SuperFXLite +
`scene_from_vision()` + additive identity keys in
`vision_detections()`; `VectorTracker` retained byte-identical),
`driver.py` (one additive counter: `world_epoch`, bumped in
`load_state`), `test_superfx_lite.py` (new), this report,
`logs/verification.md` Addendum 22. `vision.py`, `hands.py`,
`replay.py`, `framepair.py` unmodified; ChangeGate untouched at
its frozen defaults (1.0 / 30).

## Per-stage verdicts

- **FX-0 — Specification and acceptance criteria: PASS.**
  `superfx-lite-spec.md` freezes identity semantics, temporal
  units (px per emulated frame), epoch ownership (world_epoch:
  driver; room_epoch + generations: the layer), observation
  completeness, validation-before-mutation, both schemas, and the
  consumer inventory (grep-verified: `build/audit_c4.py` and the
  ad-hoc play loop consume the legacy class; hands/replay/
  framepair do not consume fx.py). Compatibility rule: the legacy
  `VectorTracker` keeps its v1 per-observation contract verbatim;
  the new semantics live only behind the new class and the
  `volt.superfx-lite.tracks/1` schema string.
- **FX-1 — Authoritative identity anchoring: PASS.**
  `player:samus` is minted only from a player-WRAM detection and
  never enters the anonymous pool; enemy identities are
  `enemy:{world}:{room}:{slot}:{generation}` with slot and native
  ID preserved end-to-end (the `vision_detections()` discard is
  fixed). Authoritative detections bypass geometric association
  entirely — there is no gate to fail. Evidence: SFL-T01/T02/T03
  (crossing, overlap, identical-type crossing), T20, T23, and
  LIVE-ID (15 dormant-spawn tracks in 9E9F, all slot-anchored,
  count equal to `vision.enemies()`).
- **FX-2 — Temporal normalization: PASS.** Absolute emulated
  frame indices from the driver; per-track dt; measured velocity
  = displacement / elapsed frames, labelled `measured_average`;
  time-aware EMA (`alpha_eff = 1-(1-0.5)**dt`); frame-based age
  and coast; validation before mutation (idempotent duplicates,
  conflicting/stale/malformed rejections). Evidence: SFL-T06..T14,
  T21, LIVE-VEL below.
- **FX-3 — Lifecycle and prediction: PASS.** Slot generations and
  ID-change retirement (T04/T05), complete-vs-incomplete snapshot
  semantics (T15/T16), room epochs incl. re-entry (T17/T18),
  checkpoint invalidation via the driver's `world_epoch` bump on
  `load_state` (T19 synthetic, LIVE-EPOCH live: epoch 2 → 3 on
  reload, histories reset), discontinuity flagging with filtered
  velocity withheld (T21), bounded prediction with horizon policy
  (T24). SFL-6 relative awareness (distance, closing speed,
  closest approach) is emitted in every tracks report.
- **FX-4 — Deterministic verification: PASS.** The full ORION
  matrix SFL-T01..T28 was written RED-first (the suite failed at
  import before the implementation existed) and now passes
  28/28; the recorded-trace check (T25) produces byte-identical
  reports across fresh instances. Suite total incl. live checks:
  32/32.
- **FX-5 — Live acceptance: PASS.** See the sampling table and
  benchmarks below; checkpoint integrity byte-identical
  (SFL-T27 + closing sha256 re-check).

## Design §15 completion criteria

| Criterion | Verdict | Evidence |
|---|---|---|
| PLAYER_IDENTITY_ISOLATION | PASS | T01, T02, T20, LIVE-ID |
| ENEMY_SLOT_ANCHORING | PASS | T03, T04, T05, LIVE-ID |
| OBSERVED_LIFECYCLE_HANDLING | PASS | T04, T15–T19, LIVE-EPOCH |
| FRAME_NORMALIZED_VELOCITY | PASS | T06–T10, T21, LIVE-VEL |
| IRREGULAR_SAMPLING | PASS | T10; LIVE-VEL at 6/12-frame sampling |
| AUTHORITATIVE_GATE_REMOVAL | PASS | T08 (64.8 px step), T11 (200 px step) |
| DETERMINISTIC_TRACKING | PASS | T25 |
| PREDICTION_EVIDENCE_SEPARATION | PASS | T24; schema keeps observed/measured/filtered/predicted in separate fields, predictions never overwrite `x`/`y` |
| REGRESSION_VERIFICATION | PASS | Full regression below, all baselines identical |
| CHECKPOINT_INTEGRITY | PASS | T27; sha256 c77d2576… / 832df8dd… / 29eb8c3d… before and after |
| ANDY_AUTHORIZATION | CONFIRMED | Andy, 14 Dec 2026 (freeze lifted for this subsystem) |

## FX-5 live acceptance — the audit_c4 experiment, before/after

The audit's deterministic run (plateau state, hold RIGHT: run,
115 px fall, land) re-run at three sampling rates, the legacy
tracker and SuperFX Lite fed side by side on identical frames.
The legacy column reproduces the audit's defect numbers exactly,
confirming the "before" is the same experiment.

| Sampling | Legacy v1 peak \|vy\| (px/update) | SuperFX Lite peak \|measured vy\| (px/emulated frame) |
|---|---|---|
| every 1 frame | 5.4 | 6.00 |
| every 6 frames | 24.4 | 4.67 |
| every 12 frames | 39.1 | 4.42 |

Acceptance condition (design §12): corrected measured velocity
equals actual endpoint displacement / elapsed frames. Verified
per step against `vision.report()` ground truth to within 1e-6
at every sampling rate. The SFL peaks differ slightly by rate
because a sparser interval averages more of the fall's
acceleration phase — the design explicitly does not require
identical instantaneous peaks across rates during accelerated
motion; the 1-frame figure (6.00) is the closest to the true
instantaneous terminal rate. The defect's 4.5×/7× inflation is
gone at every rate, and Samus's track is `player:samus` at every
sample (no identity search, no nearest-track guessing — the
audit probe had to hunt for her track by proximity; the layer
cannot lose her).

## Benchmarks (design §12, measured before acceptance)

- CPU: 61.1 µs per `observe()` (in-suite, untraced; 61.6 µs over
  a standalone 10,000-scene run), 9 detections per scene. The
  layer is called at intent terminals, not per frame; even
  per-frame calling would cost ~0.4% of a 16.7 ms frame budget.
- Memory: tracemalloc peak 18.9 KiB of traced allocations over a
  2,000-scene run; live track count is bounded by construction
  at 25 (24 enemy slots + the player).
- Payload: 6,839 bytes of JSON for a full report with 9 tracks
  and 8 relative-awareness rows.

## Full regression (after the build, all run 14 Dec 2026)

verify_fork 6/6, T1 14/14, T2 13/13, T3 16/16, T4_doors 14/14,
T4_door 18/18, T5 12/12, T6 18/18, framepair 4/4, sight ALL
SCENE ASSERTIONS PASSED, SuperFX Lite suite 32/32 (matrix 28/28
+ 4 live checks). No baseline moved; no consumer needed a
compatibility change (the driver epoch counter is additive and
no existing suite reads it).

## Deviations from Leia's design (with reasons)

1. **Room-epoch ownership.** The §5 scene envelope shows
   `room_epoch` arriving in the scene. The frozen spec (§3)
   assigns room_epoch to the layer, derived from room-id
   transitions; a scene-carried value is accepted as advisory.
   Reason: nothing else in the harness counts room entries, and
   a single owner cannot diverge from itself.
2. **No scalar confidence in the tracks schema.** §7 forbids
   presenting an uncalibrated score as a probability; the five
   quality dimensions are separate fields instead. The v1
   `confidence` survives only in the legacy anonymous output,
   unchanged.
3. **Discontinuity trigger concretized.** §6.3 says "large
   displacement"; the landed rule is deviation from the
   constant-velocity prediction beyond the §8.2 envelope radius
   at that horizon — the design's own envelope, made measurable.
4. **Anonymous pool engine.** The geometric path (§4.4/§8.4) is
   the retained v1 `VectorTracker` verbatim, with its legacy
   per-observation semantics documented as its contract in the
   spec; Kalman/Hungarian remain deferred per the design. The
   frame-normalized engine governs authoritative tracks.
5. **Epoch wiring point.** The world-epoch bump lives in
   `driver.LibretroCore.load_state` (one additive counter), not
   in fx.py, because every in-tree load path funnels through it.

## What remains unproven — stated plainly

- **Prediction-envelope parameters are uncalibrated defaults**
  (0.5 px, 0.25 px/frame, 0.2 px/frame²). Design §8.2 requires
  empirical calibration; none has been performed. The envelope
  is a conditional model, not a validated bound, and the
  discontinuity rule that consumes it inherits that status.
- **Same-ID enemy replacement between observations** may be
  undetectable (the design's own stated limit, §4.3). Enemy
  lifetime continuity is therefore observed-lifecycle continuity,
  not a guarantee. Player/enemy separation IS guaranteed by
  construction and is proven.
- **Crowded-room live tracking is unexercised.** Live evidence
  covers the plateau fall and 9E9F's dormant spawns. Projectiles
  are not in the WRAM enemy-table feed; they would arrive as
  anonymous detections, and no anonymous feed exists yet — the
  anonymous pool is proven synthetically (T20) only.
- **SFL-6 numbers are formula-verified, not live-measured.** The
  relative-awareness block is produced in every report and is
  determinism-covered (T25), but no live enemy-approach trace
  has asserted a closing-speed value.
- **FX-6 / SFL-7** (micro-observer, game-specific adapters):
  not built, not authorized.
