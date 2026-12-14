# SNES9x VOLT 0.5 — Full Audit Report

**Date:** 14 Dec 2026 · **Ordered by:** Andy ("test all tranches of 0.5 with your remaining concerns" / "patch what needs fixing") · **Status:** complete, local only — **nothing pushed** (push is Andy's separate call) · **VERSION stays 0.5**

Pre-audit verification: the local tree matched GitHub head `4428fac5` (T5) by blob SHA on every checkable file (hands.py `f83f1350…`, replay.py `eaf9b1d0…`, both T4 suites and reports, test_t5_replay.py, both banked recordings, t5-replay-report.md, logs/verification.md `7ce72210…`). **No local/remote divergence found.**

Baselines at audit start: verify_fork 6/6, T1 14/14, T2 11/11, T3 15/15, T4_doors 14/14, T4_door 18/18, T5 12/12, framepair 4/4, sight ALL SCENE ASSERTIONS PASSED.

Probes: `build/audit_c1.py` … `build/audit_c5.py` (plus lettered variants). Log entry: `logs/verification.md` Addendum 20.

---

## Per-concern verdicts

### 1. walk_to_x failed_fell trips on the 9F11 slope — REPRODUCED → PATCHED

**Reproduction:** from `volt_9f11_onplatform_clean.state` (149, 235), `walk_to_x(50)` returned `failed_fell` at **(78, 244) after 38 frames** — mid-slope, on plain ground. A flat control walk `walk_to_x(120)` returned ok.

**Ground truth measured:** the 9F11 platform is a hilltop. West slope: y235→267 (32 px) over x≈102→58, continuous ground, grounded dy ≤ +4/frame (one +4 step at the lip, steady ≤ +3); the y267 ledge runs west to a **wall at x=37** — there is no walk-off edge on that walk at all. East slope descends 80+ px continuously. A genuine fall (9E9F plateau scratch state): **115 px, dy accelerating +1→+6, no dy=0 frame while airborne.**

**Discriminators measured and rejected** (this is where most of the audit's care went):
- *Pose byte* — 0x2A shown while walking down the slope; 0x29 through both slope and fall; the full $0A1C block's byte 3 reads `06` in both states. The game itself uses one pose family for steep descent and falling.
- *Release probe* — released mid-slope at (69, 252), she **slides**: y +2/+3 per frame for 18 frames down to y299 at fixed x. A release cannot read "grounded" on steep slopes.
- *Reverse-drive probe* — driving back up-slope for 6 frames: net dy **+13** (west slope) / **+20** (east slope), vs **+16** in a genuine fall. No separation.
- *Rate alone* — a fall's dy passes through the slope's whole dy range while accelerating; the east slope sustains +3..+4/frame, overlapping the fall's mid-range.

**Patch (hands.py, walk_to_x only):** the reference level now **ratchets to any level she stands vertically still on for 3 consecutive reads** (slopes and staircases are walks), and a descent past the 8 px band convicts `failed_fell` only at **free-fall speed (|dy| ≥ 5 px/frame, rate-normalised over the read interval)** — terrain meters a driven descent to ≤ +4/frame in every trace taken; a real fall passes +5 at ~64 px of drop and terminates at +5..+6.

**Stated blind spot (measured, not hidden):** a fall short enough to land before reaching +5 px/frame — roughly **< 60 px** — is read as terrain and ratcheted. Position/pose traces cannot separate a short fall from a steep staircase in this game (all three probes above are the evidence). Mitigation: the receipt's `end_pos` always reports the true level she ended on, and in the rooms reachable from the checkpoints the walk-off drops are either within the 8 px band or ≥ 100 px (caught). The 32 px ledge→floor drop would sit in the blind spot but is unreachable by walking (wall at x37; walk_to_x never jumps).

**Test changes (test_t2_motor.py):** the live "edge walk" check asserted `failed_fell` for `walk_to_x(40)` — it encoded the defect (she never falls on that walk; the old rule fired mid-slope). Corrected per the Addendum 18 precedent to "live: slope descent west is ok", expecting ok at (40±4, 267±4) — actual end **(38, 267)**. Two stub checks added: slope descent ok; mid-walk fall is `failed_fell` — with the stub's fall rate corrected 2→6 px/frame to match the measured terminal rate (at 2/frame the stub was modelling a slope, not a fall).

**T2: 11/11 → 13/13.** Full regression after the patch: all other suites at baseline.

### 2. jump_arc rise-0 off a clean standing stance — REPRODUCED → PATCHED

**Mechanism, proven by isolation** (probe `audit_c2d.py`, open chamber floor): hold A through a jump and landing so A is **still held** when `jump_arc` is called → `failed_blocked`, **apex_rise 0**. Release A for just **2 frames** first → **ok, apex_rise 111**. The jump press is edge-triggered; a caller that left A held (any batch ending mid-press) consumes the edge before the intent starts, and the intent's continued hold can never jump. Both revalidation occurrences followed session A-batches (hop batches `['LEFT','A']`, spin/wall work), matching the mechanism.

**Not reproduced at the named site:** the channel door tiles — `jump_arc` from (1400, 683) returned ok, rise 104, twice. The defect is the stale press, not the tiles.

**Patch (hands.py):** `execute()` now records the last executed button set (`self._held`) at the single choke point all button output passes through. New `_fresh_press("A")`: if A is stale-held at intent entry, release everything for 2 frames so the jump press is a real edge; **zero frame cost when A is already up**. Called at `jump_arc` entry and `spin_jump` entry (spin_jump's run-up normally guarantees the edge; `runup_frames=0` did not). `wall_jump` needed no guard — its engage/turn phases hold A up for ≥ 3 frames before any press, by construction. `land_at` inherits the fix through the jump intents.

**Regression check added (test_t3_motor.py):** "live: jump_arc with A pre-held still jumps" — pre-hold A for 200 frames on the platform, then `jump_arc` must bonk the slab (rise 8), not report rise 0. **T3: 15/15 → 16/16.** T5's banked replays are unaffected (the guard never fires in those streams): T5 still 12/12.

### 3. First wall_jump engage from mid-channel exits the shaft and falls — REPRODUCED → NOT PATCHED (envelope property) + receipt-evidence patch

**Reproduction** (probe `audit_c3.py`, traced): from `sub58_9e9f.state` (1408, 680), `spin_jump LEFT` lands at (1367, 683); `wall_jump LEFT` then runs west, jumps at (1350, 683), rises only 15 px pressing west, slides down the structure's west face and lands on the chamber floor — **`failed_fell`, 0 kicks, end (1300, 699)**, exactly as the revalidation observed. From the same state, `wall_jump RIGHT` directly: **ok, 2 kicks, end (1410, 580)** — subsequent/correct-side calls chain cleanly, also as observed.

**Verdict:** not a kick defect and not patched behaviourally. From (1367, 683) the named "wall" is a drop face, not a wall; the engage cannot see walls (contact is detected kinematically), and `failed_fell` with 0 kicks is the intent's designed, honest verdict for "wall never engaged, grounded below the start level". The revalidation's own assessment ("engage-envelope/usage property") is confirmed. The engage envelope is now documented in `wall_jump`'s docstring: start on the wall's own level with run-up room toward it.

**Small patch that did land:** variant B (direct `wall_jump LEFT`) returned `failed_blocked` with **kicks=1 but kick_y/apex_y absent** — the receipt counted a kick and dropped its evidence on exactly the failure paths where a caller needs it. `wall_jump` now records `kick_y` at fire time and `apex_y` on the blown/weak-kick paths. Variant B now reports **kick_y=589, apex_y=589** — a zero-rise kick, visible as such. No behaviour change; T3 still 16/16.

### 4. fx velocity assumes 1 update per emulated frame (Leia finding #4) — CONFIRMED, REPORT ONLY (frozen layer)

Nothing patched; ChangeGate untouched; no tuning experiments run (Andy's freeze).

**Test** (probe `audit_c4.py`): the same deterministic run (plateau state, hold RIGHT — run, 115 px fall, land) fed to `fx.VectorTracker` at three sampling rates:

| Sampling | Samus track id | Peak reported vy |
|---|---|---|
| every frame (design assumption) | stable (8) | **5.4 px/update** (true terminal rate) |
| every 6 frames | stable (8) | **24.4 px/update** (~4.5× true) |
| every 12 frames | stable (8) | **39.1 px/update** (~7× true) |

Velocity is the per-update delta reported as if per-frame, EMA-smoothed — under batch sampling it inflates roughly with the sampling interval. Association (`max_disp` 64) held at these rates on this run, but the margin is arithmetic: at the measured terminal 5.4–6 px/frame, a sampling interval of ~11–12 frames puts per-sample displacement past the 64 px gate, after which the track dies and respawns (new id, velocity and confidence reset). Track `age` and the `max_coast` budget likewise count **updates, not frames**, so both run slow by the sampling factor. Leia's finding is confirmed in full.

**ChangeGate status note (no experiments):** still at its frozen untuned defaults — threshold 1.0 mean-abs-diff, stuck_after 30. Andy's saved tuning direction (threshold at 2–3× per-room idle floor, free-RAM position as primary trigger) remains unapplied by his ruling.

### 5. T5 determinism proven only for 674 frames / 9 ops — EXTENDED, HOLDS

Two longer streams recorded with `replay.py` and put through the suite's own method (record twice → deep-equal; replay twice, the second on a fresh core):

| Stream | Ops | Frames | Result |
|---|---|---|---|
| platform-extended (banked 5 + middle-floor walks, jump_arc, brake, raw batches, spin_jump RIGHT, stop, walk) | 14 | 475 | deep-equal; 0 divergences ×2 |
| doors-extended (3 full 9F11↔9E9F round trips: 6 cross_door + 6 stop, all ok) | 12 | 1,494 | deep-equal; 0 divergences ×2 |
| **Total extended** | **26** | **1,969** | vs baseline 9 ops / 674 frames — **2.9× on both axes** |

Determinism holds at the extended length, including failure receipts (the platform stream contains three `failed_blocked` outcomes, replayed identically). Banked as `recordings/audit_c5_platform.session.json` and `recordings/audit_c5_doors.session.json`.

*Honesty note:* an earlier doors-extension run started from the wrong checkpoint (`volt_missiles_clean.state`, A107) instead of `volt_past_9e9f.state`; it was also fully deterministic (its first op reproduced T4's known "A107 west, no door" blocked behaviour) but was not comparable to the banked session, so it was replaced by the corrected recording above.

### 6. Pink (missile) door live-unproven — STATE OF PLAY RE-CONFIRMED, unchanged

- **Live refusal (proven):** from `volt_past_9e9f.state` with an empty rack, `cross_door` toward the pink door returns `rejected_insufficient_ammo` at stage=open, **M 0→0 (nothing spent)**, end (59, 139) — the approach is barred by beam-proof blocks at (59, 139) and the intent refuses rather than spending. (test_t4_door.py: "live: refusal, empty rack" — PASS in this audit.)
- **5-hit opening (stub-proven only):** the ladder opens a stub missile door — opener=missile, **M 5→0**, status ok. Stub refusals: rack of 4 → refused, 0 spent; rack of 0 → refused; a wall with 3 missiles → refused.
- **No live proof exists or is reachable from the checkpoints:** the pink door (9F11→9F64) sits beyond Floor B, which remains uncrossed on foot. Nothing was forced. The state of play is exactly as T4 left it.

### 7. Anything else surfaced

- **(a) wall_jump receipt-evidence gap** — patched under concern 3.
- **(b) Observation, not a defect:** the jump intents assume a **grounded start**. `jump_arc` called while she is already airborne (during the audit, a probe's own pre-held A had launched her before the call) produces receipts measured from the airborne start point — in that instance rise 40 with a `failed_fell` on landing back at the true floor. Internally consistent; callers should call from a grounded read.
- **(c) Recorded so it isn't re-probed:** the $0A1C pose block cannot separate slope descent from falling (byte-level evidence under concern 1).

---

## Every diff, described

**hands.py**
1. `walk_to_x`: fixed-level fell rule replaced by the ratchet + free-fall-speed watch (concern 1); docstring rewritten to carry the measurements, the rule, and the stated blind spot.
2. `execute()`: records `self._held` (buttons of the last executed command); `Hands.__init__` initialises it.
3. New `_fresh_press(button)` helper; called at `jump_arc` and `spin_jump` entry (concern 2).
4. `wall_jump`: `kick_y` recorded at kick fire; `apex_y` recorded on the blown-kick and weak-kick paths; docstring gains the engage-envelope note (concern 3).

**test_t2_motor.py**
5. Live "edge walk" check corrected to "live: slope descent west is ok" (it encoded the concern-1 defect).
6. Stub harness: `FallingStubCore` fall rate 2→6 px/frame (measured terminal rate); two checks added (stub slope descent ok; stub mid-walk fall is failed_fell).

**test_t3_motor.py**
7. One check added: "live: jump_arc with A pre-held still jumps".

**New files**
8. `recordings/audit_c5_platform.session.json`, `recordings/audit_c5_doors.session.json` — concern-5 fixtures.
9. `build/audit_c1*.py`, `audit_c2*.py`, `audit_c3.py`, `audit_c4.py`, `audit_c5.py` — audit probes.
10. `logs/verification.md` — Addendum 20. This report.

No changes to driver.py, vision.py, fx.py, framepair.py, replay.py (the frozen perception layer is untouched, including for concern 4).

## Final full regression (after all patches)

| Suite | Baseline | Final |
|---|---|---|
| verify_fork | 6/6 | **6/6** |
| T1 hardening | 14/14 | **14/14** |
| T2 motor | 11/11 | **13/13** (corrected expectation + 2 checks) |
| T3 motor | 15/15 | **16/16** (+1 regression check) |
| T4 doors | 14/14 | **14/14** |
| T4 door | 18/18 | **18/18** |
| T5 replay | 12/12 | **12/12** |
| framepair | 4/4 | **4/4** |
| sight | ALL PASSED | **ALL SCENE ASSERTIONS PASSED** |

No baseline moved except the two intended suite growths. Each patch was followed by its affected suite plus the full regression before the next patch was started.

**Checkpoint integrity:** all three checkpoints byte-identical before/after — `volt_past_9e9f.state` sha256 `c77d2576…`, `volt_missiles_clean.state` `832df8dd…`, `volt_9f11_onplatform_clean.state` `29eb8c3d…` (file mtimes still 11 Dec 2026; load-only held; no new states saved — revalidation scratch states were loaded read-only). ENERGY 99/99 throughout.

## What remains open

1. **The patches are local only.** hands.py, test_t2_motor.py, test_t3_motor.py, the two audit recordings and this report differ from GitHub head `4428fac5`. Push is Andy's separate call.
2. **walk_to_x blind spot:** falls of roughly < 60 px that land before reaching +5 px/frame read as terrain (measured limitation, documented in the intent's docstring). Closing it would need a signal the position/pose traces don't contain.
3. **fx velocity under batch sampling** (concern 4): confirmed, unpatched — frozen layer. Any fix (e.g. frame-count-aware deltas) needs Andy to lift the perception freeze.
4. **ChangeGate tuning:** still untuned defaults, frozen by Andy's ruling.
5. **Pink door live proof:** still impossible from the checkpoints; waits on a Floor B crossing (Andy's order) or a checkpoint beyond it.
6. **morph intent:** still the only unbuilt primitive from Leia's list — unchanged by this audit.
7. **Jump intents assume a grounded start** (concern 7b) — documented behaviour, no guard added; a caller-side discipline note, not a defect.
