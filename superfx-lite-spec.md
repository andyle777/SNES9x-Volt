# SuperFX Lite Layer — FX-0 frozen specification

Status: FROZEN at FX-0, 14 Dec 2026. Implementation stages FX-1..FX-5
build to this document. Design source: Leia's engineering handover
(`leia-superfx-lite-design-2026-12-14.md`); section numbers below cite
it. Andy authorized the build and lifted the perception freeze for
this subsystem only, 14 Dec 2026. VERSION remains 0.5.

## 0. Scope and non-scope

IN SCOPE: `fx.py` (the tracking layer and its detection feed) and one
additive counter in `driver.py` (the world-epoch source, §3).
FX-6 / SFL-7 (the per-frame WRAM micro-observer) is NOT authorized
and is not built, prototyped, or stubbed.

FROZEN, UNTOUCHED: ChangeGate (threshold 1.0, stuck_after 30, in
vision.py), framepair.py, the GSU/core, the ROM, Andy's checkpoints
(load-only), the Intent Motor Library (hands.py / replay.py —
unmodified; they neither consume nor are consumed by this layer).

## 1. Identity semantics (design §4) — FROZEN

- The player identity is the reserved string `player:samus`. It is
  minted ONLY from a player-WRAM detection (`kind: "player"`). No
  enemy, anonymous detection, or positional association may acquire
  it, including at identical coordinates.
- An enemy identity is the string
  `enemy:{world_epoch}:{room_epoch}:{slot}:{generation}`.
  `slot` and the native `enemy_id` come from the WRAM enemy table
  (vision.enemies()); they are preserved end-to-end, never discarded
  and never re-derived geometrically.
- Authoritative detections (player + enemy) bypass geometric
  association entirely. There is no spatial gate, no displacement
  rejection, and no distance-based reassignment for them.
- Geometric (nearest-neighbour) tracking survives ONLY as the
  separate anonymous pool, for detections with `kind: "anonymous"`.
  The player track never enters that pool. Anonymous tracks keep the
  legacy v1 output shape and per-observation semantics.
- Lifecycle qualification (design §4.3): a slot is a storage
  location, not an instance. Same slot + same ID → history
  continues. ID change in an active slot → old occupant retired, new
  generation, velocity NOT inherited. Slot inactive in a COMPLETE
  snapshot → occupant retired. Inactive → active → generation
  increments (first observed activation is generation 1). Room
  change → room-local histories invalidated. Checkpoint load (world
  epoch bump) → ALL temporal histories invalidated.
- Honest limit (design §4.3): a same-ID replacement that occurs
  entirely between two observations may be undetectable. The layer
  does not claim perfect enemy lifetime continuity from endpoint
  observations. Player/enemy separation IS guaranteed by
  construction.

## 2. Temporal units (design §5, §6) — FROZEN

- Time is the absolute emulated frame index (driver
  `core.frame_count`). Never wall-clock time, response latency, or
  update-call counts. Paused ⇒ zero frames elapse.
- Velocity unit: pixels per emulated frame, always.
- Measured velocity = endpoint displacement / elapsed frames,
  labelled `measured_average`. It is never labelled instantaneous.
- Filtered velocity: time-aware EMA,
  `alpha_eff = 1 - (1 - alpha_frame) ** dt`, with
  `alpha_frame = 0.5` as the compatibility baseline (the v1
  coefficient). A track's first measured velocity is taken raw as
  its first filtered value (v1 behaviour).
- Age and coast are frame counts: `age_frames`,
  `frames_since_seen`. Observation count is kept separately
  (`observations`).

## 3. Epoch ownership — FROZEN

- `world_epoch` is owned by the DRIVER: `LibretroCore.world_epoch`
  starts at 1 and increments on every successful `load_state()`.
  A checkpoint load changes game state without rewinding the frame
  counter; the epoch bump is the layer's signal to invalidate all
  temporal histories. Every in-tree load path (hands sessions,
  replay.py, framepair.py, tests) goes through `core.load_state`,
  so the bump covers all of them.
- `room_epoch` is owned by the LAYER: it starts at 1 and increments
  on every observed room-id transition (including returning to a
  previously visited room — each entry is a new room epoch).
- `generation` (per slot, per room epoch) is owned by the LAYER.
- A scene carrying a world_epoch LOWER than the layer's current
  epoch is stale and rejected. A HIGHER world_epoch resets all
  histories and is adopted before the scene is processed.

## 4. Observation completeness (design §7) — FROZEN

- A scene declares `complete_enemy_snapshot` (bool). The shipped
  feed (vision.enemies()) reads the full 24-slot table, so scenes
  built by `scene_from_vision()` are complete by construction.
- Complete snapshot: a slot absent from the detections is INACTIVE;
  its observed occupant is retired.
- Incomplete snapshot: an absent slot means UNOBSERVED, not
  inactive. Its track is marked unobserved, `frames_since_seen`
  accrues in frames, and the track is NOT retired and NOT expired
  for sparseness. A later complete snapshot decides retirement.
- Anchored tracks have no time-based expiry: retirement is a
  lifecycle event (despawn, ID change, room change, epoch change),
  never a frame count.

## 5. Validation before mutation (design §5) — FROZEN

`observe(scene)` validates the whole scene before mutating any
state. Outcomes:

- First observation of a track: initialise; velocity unknown.
- Identical frame + identical content: idempotent — the current
  report is returned, nothing mutates (no artificial ageing, no
  observation-count increment).
- Identical frame + conflicting content: REJECTED
  (`conflicting_duplicate`), no mutation.
- Frame older than the last accepted frame (same epoch): REJECTED
  (`stale_frame`), no mutation.
- Malformed scene or detection (missing/non-numeric coordinates,
  unknown kind, slot out of range, non-integer frame/epochs):
  REJECTED (`malformed`), no mutation.
- Duplicate authoritative anchor inside one scene (two player
  detections, or two detections for one enemy slot): REJECTED
  (`duplicate_anchor`), no mutation.
- Rejections are reported in the result envelope
  (`accepted: False`, `rejections: [{reason, detail}]`); they are
  never silent and never partial.

## 6. Motion discontinuities and evidence separation (design §6.3/§6.4)

- A step whose observed position deviates from the track's
  constant-velocity prediction by more than the §7 uncertainty
  radius at that horizon is flagged `discontinuous`: identity and
  observed position are retained, the measured average is reported,
  the filtered velocity is WITHHELD (reset to unknown) and
  prediction is invalidated until a filtered velocity is
  re-established. Room transitions, teleports, enemy replacement
  and checkpoint restoration therefore never fabricate continuous
  velocity (the epoch/lifecycle rules reset those tracks first;
  the discontinuity path covers in-room teleports).
- Fields are never conflated: `x`/`y` are always the OBSERVED
  position; `vx`/`vy` the measured average; `filtered_vx`/
  `filtered_vy` the EMA; `predicted_x`/`predicted_y` the
  prediction. Predictions never overwrite observations.
- Quality dimensions are reported separately (design §7):
  `identity_status`, `position_status`, `velocity_status`,
  `prediction_status`, freshness (`frames_since_seen`). There is
  no scalar "confidence" in the tracks schema: the v1 confidence
  number was uncalibrated and is not carried into SuperFX Lite
  (it survives only in the legacy anonymous output, unchanged).

## 7. Prediction (design §8) — parameters UNCALIBRATED

- Constant-velocity prediction from the filtered velocity:
  `predicted = observed + filtered_v * h`,
  `h = target_frame - last_observed_frame`.
- Uncertainty radius (conditional envelope, NOT a guaranteed
  bound): `r = p0 + v_err * h + 0.5 * a_max * h**2` with defaults
  p0 = 0.5 px, v_err = 0.25 px/frame, a_max = 0.2 px/frame².
  These defaults are engineering placeholders pending empirical
  calibration; the report must say so wherever they are used.
- `prediction_horizon` defaults to 120 frames.
- Policy: velocity unknown → predicted position = last observed,
  `prediction_status: "motion_unknown"`. h > horizon →
  predicted coordinates are null, `prediction_status:
  "horizon_exceeded"`. Discontinuity → `"invalidated"`. Otherwise
  `"ok"`. Prediction never modifies observed history.
- The tracks report carries the prediction evaluated at the
  report frame (h = frames_since_seen); `predict(track_id,
  target_frame)` evaluates arbitrary horizons.

## 8. Relative awareness (design §9)

Per enemy track, relative to the player track: `rx`, `ry`,
`rvx`, `rvy` (filtered velocities; measured if filtered is
withheld; null if either side's velocity is unknown), `distance`,
`closing_speed` (null at zero distance), `t_closest_frames`
(clamped to [0, prediction_horizon]), `closest_distance`.
Advisory only: reference-point separation is not hitbox collision,
and the layer executes no gameplay commands.

## 9. Schemas — FROZEN

Input, `volt.superfx-lite.scene/1`:
`{schema, world_epoch, frame, room, complete_enemy_snapshot,
detections}` where a detection is one of
`{kind: "player", anchor: "player:samus", x, y}`,
`{kind: "enemy", slot, enemy_id, x, y}`,
`{kind: "anonymous", x, y}`.
(`room_epoch` in an input scene is accepted but advisory: the
layer owns room epochs, §3.)

Output, `volt.superfx-lite.tracks/1`:
`{schema, frame, world_epoch, room_epoch, room,
coordinate_space: "room_pixels",
velocity_units: "px_per_emulated_frame", accepted, rejections,
tracks, relative, anonymous_tracks}`.
Each anchored track: `{id, kind, slot, generation, enemy_id,
identity_source, identity_status, position_status, x, y, vx, vy,
filtered_vx, filtered_vy, velocity_status, sample_interval_frames,
age_frames, frames_since_seen, observations, discontinuous,
predicted_x, predicted_y, prediction_radius, prediction_status}`.
(player track: slot/generation/enemy_id are null.)

## 10. Existing consumers and compatibility — FX-0 inventory

Grep-verified across the tree at baseline 48a85401:

| Consumer | What it uses | Compatibility handling |
|---|---|---|
| `build/audit_c4.py` (audit probe) | `VectorTracker.update()` + `vision_detections()`; reads track `vy` as px/update | `VectorTracker` is retained UNCHANGED as the anonymous-pool engine — its per-observation semantics are its documented v1 contract, so the probe's 5.4 / 24.4 / 39.1 px/update readings remain reproducible (FX-5 re-runs it as the "before" column). `vision_detections()` gains ADDITIVE identity keys only; `x`/`y` are unchanged. |
| Ad-hoc session/play scripts (the model's play loop) | Track dicts `{id, x, y, vx, vy, age, confidence}` from `VectorTracker` | Legacy class and output shape untouched. SuperFX Lite output is a NEW schema (`volt.superfx-lite.tracks/1`) with explicit `velocity_units`; nothing reinterprets v1 numbers as px/frame. |
| `hands.py`, `replay.py`, `framepair.py` | Do not consume fx.py (verified) | No changes. They benefit only via the driver epoch counter (additive attribute, no behavioural change). |
| `vision.py` | Feed source, not a consumer | Unmodified. `vision_detections()` / `scene_from_vision()` in fx.py read its existing `enemies()` / `report()` surface. |

Rule (design §11): no existing consumer silently reinterprets
changed velocity semantics. The new semantics live only behind the
new schema string and the new class name.

## 11. Restrictions carried into the build (design §14)

VERSION 0.5. No GSU/core changes; no force-enabling; no ROM work;
ChangeGate and framepair frozen; checkpoints load-only; no
automatic save-state creation; no unauthorized gameplay
progression (live acceptance replays the audit's own load-only
probe run); stdlib only; nothing pushed to GitHub.
