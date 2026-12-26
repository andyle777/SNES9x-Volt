# SuperFX Lite — prediction-envelope calibration report (27 Dec 2026)

Workstream 6, SNES9x VOLT. The prediction-envelope parameters shipped
14 Dec 2026 as UNCALIBRATED engineering placeholders (design §8.2:
p0 = 0.5 px, v_err = 0.25 px/frame, a_max = 0.2 px/frame²,
`r(h) = p0 + v_err·h + 0.5·a_max·h²`, horizon 120 frames). This run
fits them against measured motion. The measured-velocity code path
(displacement / elapsed emulated frames) was NOT touched, and no
FX-0..FX-5 behaviour other than the envelope default values changed.

**DECISION: defaults UPDATED in `fx.py`** — the fit is good under the
decision rule (held-out coverage materially better at half the mean
radius, no degenerate parameters, regression green apart from one
wall-clock timing check contaminated by machine load; see
Verification).

## Parameters: shipped defaults vs fitted

| Parameter | Shipped default (14 Dec, uncalibrated) | Calibrated (27 Dec) | Note |
|---|---|---|---|
| `pos_uncertainty` (p0) | 0.5 px | **0.5 px** (unchanged) | Held at the WRAM integer-position quantization floor; the free fit drove it to the 0 boundary, which was rejected as unphysical (see Method) |
| `vel_uncertainty` (v_err) | 0.25 px/frame | **1.63 px/frame** | Fitted (unrounded 1.6302) |
| `accel_bound` (a_max) | 0.2 px/frame² | **0.0592 px/frame²** | Fitted (unrounded 0.05924) |
| `prediction_horizon` | 120 frames | **120 frames** (unchanged) | Policy bound, not a fit target; residuals were fitted over h = 1..120 |

Envelope radius r(h) before → after: h=1: 0.85 → 2.16 px;
h=3: 2.15 → 5.66; h=10: 13.00 → 19.76; h=30: 98.00 → 76.04;
h=60: 375.50 → 204.86; h=120: 1470.50 → 622.34. The shipped envelope
was simultaneously too tight at short/mid horizons (where the
design-§6.3 discontinuity gate consumes it) and far too wide at long
horizons.

## Data provenance

- The existing `recordings/*.session.json` files are volt-replay
  session summaries (intent ops with start/end endpoints only) — no
  per-frame trajectories, so they are **insufficient** for envelope
  fitting. Fresh LOAD-ONLY measurement runs were taken instead.
- 11 traces, 8,600 emulated frames total, per-frame sampling
  (dt = 1): Samus's WRAM position plus the full enemy table
  (slot + native ID + position) recorded every frame via
  `vision.report()` / `vision.enemies()`. One core instance per
  process; checkpoints load-only; **no states saved**.
  Inputs were raw core scripts with numeric joypad IDs
  (A=8, LEFT=6, RIGHT=7, DOWN=5), after a 30-frame unrecorded settle.
- Calibration set (6 runs, 4,740 frames): 9E9F hall checkpoint
  idle 900 / walk RIGHT-LEFT 900 / jump arcs 540; 9F11 on-platform
  800; missiles room 800; 9F64 entry 800.
- Held-out set (5 runs, 3,860 frames, never fitted): 9E9F mix 800 /
  9E9F walk variant 800 / 9F11 variant 760 / missiles variant 700 /
  9F64 variant 800. The split is by run and input script. Caveat:
  enemy patrols are deterministic, so held-out runs share room
  dynamics with calibration runs; the split tests generalisation
  across trajectories and input scripts, not across rooms.
- Checkpoints used (sha256 verified identical before and after all
  runs): `volt_past_9e9f.state` c77d2576…, `volt_missiles_clean.state`
  832df8dd…, `volt_9f11_onplatform_clean.state` 29eb8c3d…,
  `volt_9f64_entry.state` 77c53224….

## Method

1. Each trace was replayed offline through a fresh `SuperFXLite`.
   At every observation, `predict(track_id, frame + h)` was issued
   for h ∈ {1, 2, 3, 5, 8, 12, 20, 30, 45, 60, 90, 120}; the residual
   is the Euclidean distance between the predicted position and the
   same track's measured position at frame + h. Pooled sample:
   655,835 predictions (calibration), 512,293 (held-out).
2. **Pooled fit — attempted and REJECTED as degenerate.** Over 95% of
   pooled residuals are exactly 0.0 at every horizon (dormant 9E9F
   spawns and stationary tracks dominate; pooled q95 = 0.00 for all
   h). A q95 fit on the pooled sample collapses to
   (p0, v, a) ≈ (0, 0, 0) with 98.96% held-out "coverage" at ~0
   radius — a meaningless envelope that would make the discontinuity
   gate fire on any motion at all. Reported here so the dead end is
   on the record.
3. **Moving-track fit — the calibration used.** Residuals were
   restricted to predictions whose origin track was actually moving
   (|filtered velocity| ≥ 0.5 px/frame at prediction time; this is
   mostly Samus — the moving-enemy sample is thin, see Limits).
   The envelope was fitted to the per-horizon q95 of the moving
   residuals by non-negative least squares with relative-error
   weighting (absolute weighting lets the h=90/120 targets, in the
   hundreds of px, swamp the short horizons the gate depends on).
   Because the envelope feeds the discontinuity rule — and therefore
   changes the filtered velocities that generate the residuals — the
   fit was iterated (fit → re-run the layer with the fitted values →
   re-fit) until stable: 3 iterations, converged.
   The free 3-parameter fit put p0 on the 0 boundary
   (0, 1.837, 0.0538; held-out coverage 0.9198 at mean radius
   122.2 px — statistically equivalent). p0 = 0 is unphysical for
   integer-quantized WRAM positions, so the shipped fit holds
   p0 = 0.5 (its quantization-grounded default) and fits (v, a)
   only: **(0.5, 1.6302, 0.05924)**, shipped rounded as
   **(0.5, 1.63, 0.0592)**.

## Residuals: before vs after

### Pooled, held-out, shipped-default run (all tracks)

| h | n | mean | q95 | max |
|---|---|---|---|---|
| 1 | 44,512 | 0.01 | 0.00 | 13.00 |
| 5 | 44,284 | 0.04 | 0.00 | 27.00 |
| 12 | 43,885 | 0.14 | 0.00 | 56.00 |
| 30 | 42,859 | 0.62 | 0.00 | 136.33 |
| 60 | 41,151 | 1.66 | 0.00 | 331.00 |
| 120 | 37,752 | 3.80 | 0.00 | 631.00 |

Pooled coverage of the shipped envelope: 0.9982 (held-out). The
pooled numbers look calm only because stationary tracks dominate;
the player-only rows show the real motion: held-out player mean
residual 0.08 px at h=1 growing to 46.20 px at h=120 (q95 264.00,
max 631.00).

### Moving tracks only (|filtered v| ≥ 0.5 px/frame) — the fit target

Held-out, each envelope scored on the residuals produced by a layer
running with that same envelope (the honest end-to-end comparison):

| | coverage | mean radius |
|---|---|---|
| Shipped defaults (0.5 / 0.25 / 0.2) | 0.8449 (own run) | 244.3 px |
| Calibrated (0.5 / 1.63 / 0.0592) | **0.9145** (own run) | **122.5 px** |

Cross-scores agree: on the default-run residuals the calibrated
envelope covers 0.9077 vs the defaults' 0.8449; on the fitted-run
residuals the defaults cover 0.8797 vs the calibrated 0.9145.
Calibration set (fitted-run): coverage 0.8596 → 0.9244, mean radius
234.7 → 118.3 px. The calibrated envelope is at its nominal q95
behaviour (≈0.91–0.92 held-out vs the 0.95 fitting target) while
being roughly half as wide on average — the shipped defaults
under-covered moving tracks at short/mid horizons despite a
1,470 px radius at h=120.

Per-horizon, held-out, fitted run (n = 589 per horizon to h=45):

| h | mean | q95 | max | coverage (calibrated r) | r (calibrated) |
|---|---|---|---|---|---|
| 1 | 0.65 | 1.34 | 5.00 | 0.975 | 2.16 |
| 3 | 1.62 | 4.80 | 13.30 | 0.959 | 5.66 |
| 5 | 3.02 | 9.85 | 22.20 | 0.944 | 9.39 |
| 8 | 5.77 | 18.47 | 36.10 | 0.924 | 15.44 |
| 12 | 10.69 | 32.25 | 54.70 | 0.896 | 24.33 |
| 20 | 23.13 | 62.53 | 91.80 | 0.864 | 44.95 |
| 30 | 41.74 | 109.24 | 140.80 | 0.834 | 76.06 |
| 45 | 72.47 | 196.46 | 237.70 | 0.830 | 133.84 |
| 60 | 102.38 | 261.01 | 322.00 | 0.855 | 204.94 |
| 90 | 160.00 | 403.44 | 472.00 | 0.937 | 387.14 |
| 120 | 221.38 | 526.25 | 622.00 | 1.000 | 622.65 |

### Side effect on the discontinuity gate (design §6.3)

Across all 11 traces at per-frame sampling there are no teleports
or room changes, so flagged discontinuities are false positives
from ordinary acceleration. Shipped defaults flagged
548 / 102,170 steps (0.54%); the calibrated envelope flags
58 / 102,170 (0.06%) — a ~9× reduction in false discontinuity
flags, while the genuine reversal in SFL-T21 still flags
(r(10) = 19.76 sits inside the required band: the 10 px
acceleration step passes, the 25 px reversal exceeds it).

## Verification

- `test_superfx_lite.py` extended with two calibration checks
  (SFL-CAL1: shipped defaults are the calibrated values;
  SFL-CAL2: the calibrated envelope band), no existing check
  weakened. Both new checks PASS, as does every other check
  except the timing-sensitive LIVE-BENCH (next bullet).
- Full regression after the `fx.py` change, baseline
  6/14/13/17/14/18/12/18/32/4 = 148:
  verify_fork 6/6, test_t1_hardening 14/14, test_t2_motor 13/13,
  test_t3_motor 18/18 (baseline 17 + the concurrent workstream's
  new check, as expected), test_t4_doors 14/14, test_t4_door 18/18,
  test_t5_replay 12/12, test_t6_morph 18/18,
  test_superfx_lite 33/34, test_framepair 4/4 (on re-run; its
  first attempt died on an internal 120 s subprocess timeout
  under the same machine load).
- LIVE-BENCH note — the one non-pass, stated plainly: in both
  full-suite runs the suite scored 33/34, the sole failure being
  LIVE-BENCH's wall-clock threshold (1000 µs/scene): it read
  2163.5 µs/scene, then 1179.0 µs/scene on re-run, while the
  machine's load average sat at ≈ 58–65 from concurrent
  workstreams. The identical bench loop run standalone under
  the same load measured 240.9 µs/scene (build-time baseline:
  61.1 µs/scene). The failure tracks machine contention, not
  the envelope change (three float constants; identical
  arithmetic per scene), but a 34/34 full-suite run was NOT
  obtained in this session and is not claimed.
- Checkpoint sha256 identical before/after (listed above).
  VERSION remains 0.5. Nothing pushed. `logs/verification.md`
  untouched.
- Platform audit: pure stdlib Python (`math` only, as before);
  no path, separator, line-ending, or OS assumptions introduced.
  The change is three numeric literals plus a comment in `fx.py`
  and two additive checks in `test_superfx_lite.py` — nothing
  platform-specific to verify on Android/Windows beyond that.

## Limits — stated plainly

- The moving-track sample is mostly Samus. Moving-enemy origins
  are comparatively few (the 9E9F spawns are largely dormant;
  pooled enemy q95 is 0 at every horizon, enemy max residual
  grows ~3.16 px/frame·h from a small number of movers). The
  calibrated envelope is therefore a player-motion calibration
  that also covers the observed enemy movers, not an
  enemy-specific one.
- Sampling was per-frame (dt = 1). The envelope is a function of
  horizon h, and the fit spans h = 1..120, which covers the
  sparse-sampling intervals used at intent terminals — but no
  trace was recorded *at* sparse sampling, so the fit is
  validated at the horizons, not at the sampling pattern.
- Coverage at mid horizons (h = 20–60) runs 0.83–0.86, below the
  0.95 fitting target: the quadratic family cannot follow the
  measured q95 curve's mid-range hump (jump arcs + landings)
  without giving back the long-horizon gains. The envelope
  remains what design §8.2 says it is — a conditional model,
  not a guaranteed bound — now an empirically fitted one.
- `superfx-lite-spec.md` §7 still prints the original placeholder
  values in its frozen text; this report is the calibration
  record that supersedes them for the shipped defaults.
