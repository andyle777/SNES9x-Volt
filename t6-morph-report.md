# T6 — Morph Ball and Contact Physics: report

Built 14 Dec 2026 under Andy's authorization (14 Dec 2026, 13:12 AEDT),
following Leia's proposal in `leia-review-2026-12-14.md`. Local only —
**nothing pushed to GitHub**; VERSION stays 0.5. New suite:
`test_t6_morph.py`, **18/18 checks passed** (12 stub + 6 live).
Probes: `build/t6_probe1.py` … `t6_probe8.py`, `build/t6_dev1.py` …
`t6_dev3.py`. Log: `logs/verification.md` Addendum 21.

Baselines at T6 start (all re-confirmed before any code): verify_fork
6/6, T1 14/14, T2 13/13, T3 16/16, T4_doors 14/14, T4_door 18/18,
T5 12/12, framepair 4/4, sight ALL SCENE ASSERTIONS PASSED.

---

## Part 1 — Morph primitives (hands.py): LANDED

Three new intents in the library's style and receipt vocabulary:
`morph()`, `unmorph()`, `roll_to_x()`. Every transformation is
**verified from the game's own state, never assumed from the input**.

### Verification bytes (measured, probes t6_probe1–3)

| WRAM | Meaning | Values |
|---|---|---|
| `$0A1F` | movement type (pose block `$0A1C` byte 3) | standing 0, running 1, normal jump 2, spin 3 (at wall contact), crouch 5, **ball on ground 4, ball airborne 8, ball shift 15** |
| `$0B00` | Y collision radius | standing 21 (19 mid-jump), crouch 16, spin 12 (at contact), **ball 7** |

On the same floor (9F11 top, feet y160) the centre reads: standing
139, crouch 144, ball 153 — the radius change is visible in the
position read itself. (`$0AFE` reads a constant 5 in every form —
measured and not used.) An intent counts as "in ball form" only when
**both** reads agree: movement type in {4, 8, 15} **and** radius 7.
Receipts carry `move_type`, `y_radius`, `form` (and `airborne` for
morph) as evidence fields.

### morph()

DOWN taps, closed-loop, until both reads verify ball form. Tap counts
are entry-dependent and were measured, not fixed: 2 from standing
(via crouch), 1 from a crouch-exit, 2 in plain or spin air, 1 during
a wall-kick rise. Grounded entries poll through the ball-shift hop
(movement 15, a brief airborne flicker) and return only on the
grounded ball read (movement 4, `airborne=False`); airborne entries
return at the first verified ball read with `airborne=True`. Calling
morph already in ball form returns ok on a proof read (6 frames
live). Failure vocabulary: `failed_blocked` (form never changed —
wedged), `failed_budget`, `rejected_invalid`.

### unmorph()

UP tap → crouch; the crouch **persists indefinitely** (measured: no
auto-stand), so a second UP tap stands her. The no-headroom case is
a distinct, truthful status: **`failed_no_headroom`** — the game
refuses the ball→crouch transition under a low ceiling (ball state
verified unchanged through 3 UP taps; no hang, no false ok). Proven
live mid-tunnel (below): 90 frames, still a ball at (1251, 713).

### roll_to_x()

The closed-loop counterpart of walk_to_x for ball form. Verified-ball
precondition: called while standing it returns `rejected_invalid`
with **0 frames advanced**. Ball physics measured, not copied from
standing: top roll ≈3.3 px/frame after ~10 frames of acceleration;
**a released ball stops dead — 0 px of coast over 60 frames** — so
arrival brakes by release alone (a counter-hold, walk_to_x's brake,
would roll her backward through the target). The ball rolls down
slopes (movement reads 8 on a slope — airborne by the byte, grounded
by the terrain), so groundedness is judged from the y trace exactly
as in walk_to_x: the audit's ratchet rule and the ≥5 px/frame
free-fall conviction are carried over unchanged. Live: flat rolls
both ways on the 9F11 top floor ((43,153)→(180,153)→(59,153)); the
west-slope roll from the platform checkpoint to the ledge returns ok
at (50, 281) — terrain, not a fall.

## Part 2 — Replay integration (replay.py): LANDED

`morph`, `unmorph`, `roll_to_x` added to the replay allowlist;
`move_type`, `y_radius`, `form`, `airborne` added to the compared
evidence keys. Proven: the session [morph, roll_to_x(180),
roll_to_x(60), unmorph] recorded from `volt_past_9e9f.state` replays
to a **pass** verdict twice, the second time on a fresh core
instance, with the recorded morph outcome carrying its verification
bytes (move 4, radius 7).

One fixture adjustment in `test_t5_replay.py`, reported plainly:
T5's "unknown intent flagged, not run" check used the name `morph`
as its unbuilt-intent example — true at T5 time, false now that T6
built it. The fixture now uses `moonwalk` (still unbuilt). The
check's semantics are unchanged (unknown intents are flagged, never
executed) and T5 is back to **12/12**.

## Part 3 — The discriminator experiment: REPORT-ONLY, ratchet stands

Leia's fourth candidate set, sampled the way hands actually samples
(intent-terminal points / batch boundaries — 2-frame cadence; a
1-frame cadence probe was also run as a control):

| Byte | Slope descents (W 32 px, E 80+ px) | Genuine fall (115 px) | Flat walking |
|---|---|---|---|
| `$0DC6` vertical collision result | 0 in 100% of samples | 0 in 100% | 0 |
| `$0DC7` downward collision class. | 0 in 100% of samples | 0 in 100% | 0 |
| `$0DBA` slope adjustment flag | 0 in 100% of samples | 0 in 100% | 0 |
| `$0B36` vertical movement dir. | 2 (descending) | 2 (descending) | 0 |
| `$0B2C/$0B2E` native Y speed | grows on the gravity curve | grows on the **same** curve | 0 |

Sample counts: 140 samples at 2-frame boundaries plus 190 frames at
1-frame cadence across the three conditions — the three collision
bytes never read non-zero in any of them (they are per-frame
transients, dead by the time any intent looks). `$0B36` separates
"descending" from "level" but reads identically (2) down a slope and
in free fall. The native Y speed (a 16.16 fixed-point value at
`$0B2C`) grows at +0.109375 px/frame² under gravity in **both**
conditions: west slope ≈2.41 px/frame at 30 px of drop vs fall
≈2.63 at 34 px; east slope 3.61 at 62 px vs fall 3.94 at 73 px;
suite re-measurement: slope and fall both exactly 2.40625 px/frame
at 28 px of drop, fall 4.8125 at 100 px. In this engine a slope
descent *is* a caught fall, frame by frame — there is no byte-level
separation at our sampling.

**Verdict: no discriminator landed. The audit's ratchet rule stands
as the fall rule; the T2 suite is unchanged.** The suite carries the
experiment's durable assertions as a live check so the verdict stays
tested, not just written.

## Part 4 — Airborne morph and Floor B: composition YES, crossing NO

**Airborne morph composes.** `morph()` called at the exact return
point of `wall_jump("RIGHT")` from the 9F11 ledge returns ok with
`airborne=True` (ball verified mid-air: movement 15→8, radius 7).
Two measured interactions: (a) morphing *during* a kick's rise
truncates the kick — the morph taps release A, and A is the jump
throttle (T3's lesson); a mid-rise morph capped the rise at centre
241 instead of the kick's 195; (b) holding RIGHT+A+DOWN together
never morphs at all — the transformation needs clean DOWN presses.

**Floor B verdict: NOT crossed — and not a hitbox problem.** The
barrier is 9F11's row 10 (y160–175), measured **solid across all 16
columns** (tile types 8 / C / 8); its underside at y176 is the cap.
Centre cap = 176 + radius: standing 195 (T3's measured apex ✓),
spin 188 (✓), ball a theoretical 183. The ball's cap is unreachable
in practice: the only way up is a standing/spin wall kick whose apex
*is* 195, and morphing anywhere in the rise spends the rise (point
(a) above) — the ball form is only ever verified well below the
cap, and she lands as a ball at (69, 313) with the room unchanged.
A smaller collision shape cannot pass a fully solid tile row; there
is no gap for it to fit through.

**Tunnel traversal: PROVEN live, end to end**, from
`volt_past_9e9f.state` (9E9F, the row-44 tunnel under the cage):
cross_door LEFT → (1992, 651); walk stalls at the 16 px floor bump
(1477, 699); jump_arc over it → (1339, 692); jump_arc to the plateau
step (1275, 619) and top (1222, 571); terraced descent west to the
notch floor; walk_to_x(1211); **crouched shots east clear the tile
at (76, 44)**; morph → ball at (1211, 713); roll_to_x(1250) ok →
(1251, 713); unmorph mid-tunnel → **failed_no_headroom** (still a
ball); roll_to_x(1339) ok → (1338, 713); unmorph → ok, standing at
(1338, 699). ENERGY 99/99 throughout.

One route fact the original run's record got subtly wrong, corrected
here on tile evidence: the tile that bars the tunnel is at
**(76, 44)** (word `C19A` on a fresh room load), not (77, 44) as
Addendum 10 recorded — (77, 44) reads air (`00FF`) in both the fresh
load and the run's saved state. The run's `volt_tunnel_open.state`
carries (76, 44) already cleared (`00FF`): broken-block state is
per-room-visit, so any fresh entry must re-clear it with crouched
shots from the notch, exactly as the run itself did. Before
clearing, a morphed ball stalls at the tile's face (x1211) —
measured in dev before the shots were added.

## Deviations from Leia's spec

None of substance. Two notes: (1) the verification addresses were
determined by measurement as the spec directed — movement type is
`$0A1F` (the pose block's byte 3) and the radius is `$0B00`; `$0AFE`,
the other candidate in the pose area, is a constant 5 and was
rejected on evidence. (2) The Part 3 gate in the task ("ratchet
stays unless the separation is clean") resolved to report-only, as
recorded above. The T5 fixture rename (Part 2) is a test-fixture
consequence of building morph, not a spec deviation.

## What remains unproven, stated plainly

- The pink door (9F11→9F64) still has **no live proof** — unchanged
  from T4/the audit; it sits beyond Floor B, which remains
  uncrossed on foot.
- Ball-form behaviour with items not in the current loadout
  (Spring Ball bounce, bombs) is unmeasured — the loadout is Morph
  Ball + Missiles 5/5 only.
- Whether `$0DC6/$0DC7/$0DBA` carry signal *inside* a single frame
  of collision resolution is untested and, per the task's sampling
  rule, out of scope: hands never samples there.
- Airborne morph was composed after a wall kick and in plain/spin
  air probes; it was not exhaustively tested at other geometries.

## Regression and integrity

Full regression after T6: **verify_fork 6/6, T1 14/14, T2 13/13,
T3 16/16, T4_doors 14/14, T4_door 18/18, T5 12/12, T6 18/18 (new),
framepair 4/4, sight ALL SCENE ASSERTIONS PASSED.** No baseline
moved; the only suite edit outside the new file is the T5 fixture
rename documented in Part 2. Andy's three checkpoints are
byte-identical before/after (sha256: volt_past_9e9f `c77d2576…`,
volt_missiles_clean `832df8dd…`, volt_9f11_onplatform_clean
`29eb8c3d…`) — load-only held; no new save states were created.
vision.py and the perception layer untouched. ENERGY 99/99 in every
live check. Files changed locally: `hands.py`, `replay.py`,
`test_t5_replay.py` (fixture), `test_t6_morph.py` (new),
`build/t6_*.py` (probes, new), this report, `logs/verification.md`
(Addendum 21). **NOT pushed to GitHub — the push is Andy's separate
call, as with every stage.**
