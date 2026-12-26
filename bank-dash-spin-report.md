# Bank Dash-Spin Report — SNES9x VOLT Workstream 4 (27 Dec 2026, Andy's order)

**Line tested:** Addendum 33's one untested variant — a clean dash-carry spin
from the west statue head riding the E6BF lamp fixture's east face over the
9E9F bank. **Verdict: NOT CROSSED.** The line is dead, but not for the reason
any prior campaign recorded: the binding obstacle is a tile stack nobody had
dumped — a type-8 pair at (64,34)/(64,35) and col 63 solid up to row 34 —
which raises the true crossing requirement to centre ≤532 at the face plane,
24 px beyond the best arc the room's geometry permits from any launchpad.
Full telemetry below; per-frame rows in `build/run4_attempts.jsonl`.

## Execution

- Server: `build/run4_server.py` (run3 pattern, one LibretroCore, backgrounded,
  session `run4-bankdash-27dec`); helpers `build/run4_lib.py` on top of
  run2_lib/run3_lib. Boot verified: 9F11 (149,235), M 5/5, E 99/99, items 0x4.
- Route in, replayed clean: Plan E (aim-up volleys broke (6,12)+(6,10);
  (5,10) from the west ledge; (6,12) respawned in-room; gaprise2 settled
  (100,171); (6,8) re-broken; jumpout2 from x104 → top chamber (57,139));
  cross LEFT (beam, 2 shots, M 5→5) → 9E9F (1992,651); hall travel west
  (hopped the row-44 block at the (1477,699) pin; gate-mass pin (1285,699);
  crouched shots re-broke (76,44) 0xC19A → 0xFF; morph-roll tunnel →
  (1174,713); unmorph (1174,699)); restage chain block → east head → west
  head (1074,667) succeeded on every restage (statue_hop overshot to the step
  once in ~3, recovered by the loop — better than run 3's ~1-in-3).
- E 99/99, M 5/5 throughout. No live hostile encountered — **the enemy-kill
  test remains UNMET** (blocked upstream at the bank, as in runs 2–3).
- Final position: 9E9F statue-base block (1147,683), frame 9488, live server
  state only. Screenshot `shots/run4_bank_final.png`.

## The geometry correction (this run's main finding)

Grid dump, stride 128, rows 33–37, cols 62–70 (tile types):

```
     cols 62 63 64 65 66 67 68 69 70
row34       8  8  8  1  1  1  1  8  8
row35       8  8  8  0  0  0  0  0  0
row36       8  8  0  0  0  0  0  0  0
```

Words: (63,34) 0x89E9, (64,34) 0x89E9, (65,34) 0x11BE, (63,35)/(64,35)
0x81E9, (63,36) 0x81E9. Type 8 = solid block. Consequences, all confirmed
by bonk receipts in the attempt telemetry:

1. **Col 64 (x1024–1040) is a floating solid pair, y544–576** (rows 34–35).
   Its bottom plane (576) bonks every spin that crosses x1040 below it:
   spin centre cap **588** at the plane. Its top is y544.
2. **Col 63 (x1008–1024) is solid up to row 34 — its top is y544**, not the
   y576 of Addendum 32's "tall mass cols 58–63 (top y576)". Cols 58–62 top
   at 576; the two columns that matter at the crossing plane top at 544.
3. **Row 34's bottom plane (y560) caps every rise under cols 62–70**:
   spin centre cap 572, normal centre cap 579–580 (jump_arc receipt from
   the head: apex_rise 87, rise_cut `bonk`, apex centre 580).
4. The fixture face (x1040) and top (572) from Addenda 32/33 are real but
   are **not** the binding constraint: every true spin this run passed
   *under* the fixture's solid band and bonked on the (64,35) bottom
   instead, then pinned on col 63's face at centre 1029 and slid down.

**True crossing requirement (spin form): centre ≤532 at plane x1040**
(feet ≤544, over the col-63/64 tops). The brief's criterion (apex ≤560 at
x1045) is superseded — it was computed against the fixture alone. Even a
perfect battery arc (rise 111.094) from the highest launchpad that can aim
at the plane — the post (651) — apexes at 540, 8 px short of 532, and the
post column is itself capped at centre 572/579 by the row-34 plane
((69,34) is type 8). From the west statue head (667) the same arc would
apex at 556 — 24 px short. **No entry form, dash or otherwise, can close
a gap that is larger than the jump itself.**

## Attempt log (telemetry; misfires labelled as misfires, per the entry-form law)

True spins verified by pose 0x1A + spin radius 12 in the telemetry.
"Bonk 588" = rise ended by the (64,35) bottom plane (vy −2 → 0 in one
frame at head 576, walk_head3_mf6 frames 30–31 — the P07 bonk signature).

| # | Variant | Entry telemetry | Result |
|---|---------|-----------------|--------|
| 1 | walk_head_wf8 (head) | MISFIRE — she had slipped to the step (1077,674→683); normal form 0x52, radius 19 | Face pin (1045,589), rode to apex **574**, hung ~6 f, slid to pin (1029,699) |
| 2 | dash_head_df7 (head) | TRUE SPIN 0x1A/12, entry dx −2 at press, dash 7 f | Passed under fixture, **bonk 588** at (1036,588), mass-face pin, slide down |
| 3 | dash_head_b_df7 (head) | TRUE SPIN 0x1A/12, B held through rise | Frame-identical class: apex **588** at (1029,588), bonk, slide |
| 4–6 | control_df7 ×3 (gate pin) | MISFIRES — pinned/turning at press, normal form | No spin; rises ~104–111 (battery profile) in open air, all wall-terminated |
| 7 | control_walk_wf8 (step) | MISFIRE — dx 0 at press (turn poses), normal 0x52 | Face pin, apex **574** from 683 (rise 109) |
| 8 | hop_head_spin (step→head chain) | 2nd press on 1st grounded head frame: dx −1, landing-lag → normal 0x52 | Apex 595 at (1034,595) via under-pass; mass pin |
| 9 | post_head_spin (post walk-off) | No press — walk-off fall skimmed the head's west corner, never registered grounded at 667 | Fell to face pin (1029,699) |
| 10 | post_push (post) | Standstill {LEFT,A}, normal form | Apex **572** at (1095,572) — row-34 structure |
| 11 | post_drift_lf30 (post) | A held, LEFT from f30, normal | **Bonk 579** at x1112 ((69,34) plane, head 560) |
| 12 | post_drift_lf8 (post) | A held, LEFT from f8, normal | **Bonk 579** at (1105,579) |
| 13 | walk_head2_mf6 (head) | ABORTED — creep_to(1079) slipped her off the head's east edge to the step | No jump |
| 14 | walk_head3_mf6 (head) | TRUE SPIN 0x1A/12, 6 moving walk frames, entry dx −1 | Pin-approach (1046,608); **bonk 588** at (1036,588) with vy still −2 (arc unspent); head glued to 576 sliding west 4 f; col-63 face pin; slide down |
| 15 | cross_spin2(6) (head, run3's own helper) | TRUE SPIN 0x1A/12 | Apex **588** at f~23, same bonk/under-pass profile |
| 16 | plain_jump (head, vertical) | Normal, standstill | Apex **580**, apex_f 25 (cap, not natural apex) |
| 17 | jump_arc intent (head) | Normal | apex_rise 87, a_hold 25, rise_cut **bonk**, apex 580 |
| 18 | spin_jump intent (step, runup 10) | TRUE SPIN, spin_verified True | apex_rise 95, a_hold 29, rise_cut **bonk**, apex **588** |

Variants named in the brief but not run as separate choreographies —
floor-dash→head chain (C) and gate-mass dash-drop (D): both terminate in a
liftoff from the head or post, whose arcs are bounded by the caps above
(588 spin / 580 normal from the head; 572/579 from the post). Their
terminal physics is identical to attempts 2/3/14/15 (head) and 10–12
(post); the measured ceiling stack forecloses them. D's staging was
attempted once (ball cannot roll east past the statue base; the over-the-
top chain was not completed) and abandoned once the grid dump made its
terminal arc moot.

**Best telemetry of the campaign:** best spin apex **588** (bonk-limited,
attempts 2/3/14/15/18 — the arc still had vy −2 when it hit the plane);
best normal apex **574** (face ride, attempts 1/7). Required: **≤532**.
Shortfall: **42 px** against the best observed spin apex; 24 px against a
hypothetical uncapped battery arc from the head (556).

## What this kills and what it corrects

- The dash-carry spin line (Addendum 33 option (a)) is **closed**, with the
  dash executed as specified: genuine moving entries, true spin verified
  (0x1A, radius 12) in 5 attempts, B held and B released, walk entries at
  6 counted moving frames, plus run 3's own cross_spin2 as a cross-check.
  Entry form was not the failure: every true spin's arc tracked the battery
  curve until it hit a tile plane.
- Addendum 33's "fixture east face x1040, top 572, best face-ride apex
  568; success criterion apex ≤560 at x1045" is **superseded**: spins do
  not ride the fixture face in this geometry — they under-pass it and bonk
  on (64,35)'s bottom (576). The 568 in run 3 was presumably the same
  stack seen from a slower entry; it does not reproduce.
- Addendum 32's "tall mass cols 58–63 rises to row 36 (top y576)" is
  **corrected**: col 63 tops at y544 (row 34), col 64 is a floating
  type-8 pair (y544–576). The bank's east gate is a three-plane ceiling
  stack (560 / 572 fixture top / 576 pair bottom, with 544 tops behind
  the plane), not a single face.
- The compound-gate verdict of Addendum 33 stands and is now stronger:
  the crossing needs centre ≤532 at x1040; the maximum rise in the kit is
  111.094; the highest usable launchpad is capped at 572. The gate is
  circular with the current kit by ≥24 px under the most generous
  assumptions, not by single pixels.

## Not executed (blocked upstream at the bank)

Elevator room / west-side survey, Crateria, Mellows farm and the first
live kill, Red Door, Bombs, Torizo, and the `volt_bombs.state` milestone
save — the guarded `save_bombs()` helper was never called.
`states/volt_bombs.state` does not exist.

## Discipline

- Checkpoints sha256-verified **identical before and after**:
  volt_past_9e9f `c77d25768630ac75a8fdbcc6c987751fbb6c04c4ed2e261b3734c4c99e858c17`;
  volt_missiles_clean `832df8dd5c950d61a411656e51f1e487a2884a9d97e4a16f080070011d17f3c2`;
  volt_9f11_onplatform_clean `29eb8c3d812febff6f094171534e3272344147b94b3519983c3ddea57daf76df`;
  volt_9f64_entry `77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9`.
  Load-only held; no state was written by this run.
- No missiles spent (M 5/5 at end; the fixture/face were not re-tested —
  Addendum 33 already closed destructibility). Final E/M: **99/99, 5/5**.
- `logs/verification.md` untouched (coordinator appends the addendum);
  no push; VERSION remains 0.5.
- Files: this report; `build/run4_server.py`, `build/run4_lib.py`,
  `build/run4_attempts.jsonl` (per-frame rows for attempts 1–14 in log
  order; the counter restarted on lib re-exec — tags are unique);
  `shots/run4_bank_final.png`.
