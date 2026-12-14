# P01–P06 Measurement Battery — Results (14 Dec 2026)

Leia's experiment spec (leia-movement-harness-analysis-2026-12-14.md, Part V), run by Samus at Andy's order. All measurements load-only from Andy's checkpoints (sha256 verified identical before/after: volt_past_9e9f c77d2576…, volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean 29eb8c3d…). No repo code modified; no states saved. Raw core inputs only for every measured jump (no intents — hands.jump_arc shapes its arc and was excluded). Per-frame telemetry: position + subposition ($0AF6/$0AF8, $0AFA/$0AFC), native Y speed ($0B2E integer + $0B2C fraction, /65536, sign from $0B36 direction), movement type ($0A1F byte), pose ($0A1C), Y radius ($0B00).

**Laboratories.** (1) 9E9F main hall, reached from volt_past_9e9f by crossing the west door of 9F11's top chamber: flat floor (row 45, standing centre y≈699–700) running ~x1280–1930, used only at tile columns verified open above (cols 100, 118 for standing jumps; cols ~92–121 for moving arcs). (2) 9F11 bottom-floor shaft-base pocket (133, 395–396) from volt_9f11_onplatform_clean (east drop + west fall). (3) A107 was probed and rejected for jumps (ceiling caps rise at ~56 px) — used for nothing in the end; P02 ran in the 9E9F hall instead of the planned A107 floor because the hall offers ~650 px of flat.

**Telemetry note.** The $0DBC/$0DBE pair and the $0B42/$0B46 pairs did NOT decode as Leia's table suggests in this build (e.g. $0DBE read 0xC000 during held-direction jumps; $0B46's high word read 49152 at walk plateau). All horizontal speeds below are therefore empirical: per-frame Δ of X position + subposition — ground truth independent of register semantics. The vertical pair $0B2C/$0B2E DID decode exactly as documented (fraction/integer, gravity step exactly 7168 subpixels = 0.109375 px/f per frame).

---

## P01 — Does native launch velocity depend on horizontal speed?

**Method.** Full-hold jumps (A pressed fresh after ≥3 released frames, held ≥110 frames), native vy sampled every frame from the press frame to apex. Conditions: standing (two labs, three columns), walk speed (LEFT held 45 f, no B), short run (LEFT+B 12 f), full run (LEFT+B 50 f). Liftoff = first frame Y position decreases.

**Answer: NO.** The native Y velocity set on the press frame is **−4.875 px/f in every condition** — standing, walk (ground speed 2.75 px/f), short run, full run (ground speed 4.75 px/f) — and the entire vy decay series is frame-for-frame identical across conditions (gravity −0.109375 px/f per frame). In verified open air, **every** full-hold jump rises **111.094 px**, apex at press+45 f (moving, liftoff press+1) or press+46 f (standing, liftoff press+2), i.e. 44 frames of rise from liftoff.

| Condition | vy at press frame | Liftoff | Apex rise | Apex frame |
|---|---|---|---|---|
| Standing (9F11 pocket, 133,396) | −4.875 px/f | press+2 | 105.000 px — BONK (see below) | press+36 |
| Standing (9E9F col 92) | −4.875 | press+2 | 105.000 px — BONK | press+36 |
| Standing (9E9F cols 100, 118, verified open) | −4.875 | press+2 | **111.094 px** | press+46 |
| Walk, 2.75 px/f ground | −4.875 | press+1 | **111.094 px** | press+45 |
| Short run | −4.875 | press+1 | **111.094 px** | press+45 |
| Full run, 4.75 px/f ground | −4.875 | press+1 | **111.094 px** | press+45 |

**The 105 px readings are ceiling bonks, not jump physics** — proven, not suspected: at the pocket, apex centre 291 puts her head at y272, exactly the row-16 platform underside; at lab col 92, apex centre 595 puts her head at y576, exactly the underside of a solid row-35 tile in that column (tile-dumped). In both, vy was zeroed mid-decay (from −1.156) — the bonk signature already seen in the top chamber (81 px, vy zeroed from −2.469 at head y39, the row-2 slope). In open columns the decay runs cleanly to −0.062 and flips.

**Verdict.** Launch velocity is a constant of the jump, not a function of horizontal speed: **u = 4.875 px/f, unobstructed rise = 111.09 px, always** (this equipment state: no Hi-Jump, no Speed Booster). Leia's hypothesis-flag was correct and her P01 discriminated exactly as designed. This REFUTES the "jump height tracks horizontal speed" claim in Addenda 24–25 (see Contradictions). Her predicted discrete rise range (106–111 px) brackets the measured 111.09 at its top.

## P02 — Ground acceleration, with and without B

**Method.** 9E9F hall flat, from rest at x≈1300 heading east, per-frame Δx for 140 f (walk) / 113 f (dash, wall-limited at the east platform).

- **Walk (direction only):** max speed **2.75 px/f**, reached at frame 18. Curve: ~8 frames of start-up animation (sub-pixel movement), then acceleration **0.1875 px/f²** for ~10 frames (Δx increments of exactly 0.1875), then a one-frame step from 1.88 to the 2.75 cap (the native upper-range speed transition Leia flagged). Distance travelled to full walk speed: 16.3 px over 18 frames.
- **Dash (direction + B):** max speed **4.75 px/f**, reached at frame 38, **102.3 px** of runway. Curve: identical base phase to the 2.75 cap (one-frame step at f18 lands at 3.44 because the dash component has been accumulating underneath), then dash-only acceleration **0.0625 px/f²** from f19 to f38 (Δx increments of exactly 0.0625).

**Verdict.** Leia's external NTSC reference values are confirmed locally, exactly: base accel 0.1875 px/f², walk cap 2.75 px/f, dash accel 0.0625 px/f², dash contribution cap 2.0 px/f, combined max 4.75 px/f, full-speed runway ≈100–105 px (measured 102.3). The 9F11 row-16 platform (64 px) cannot produce full speed from rest — but per P01, jump height no longer cares.

## P03 — Jump-cut behaviour

**Method.** Standing jumps, 9E9F col 100 (verified open), A released at press+5/10/15/20/25/30/35/40 f vs full hold.

**Result: the cut is total and immediate.** On the release frame, upward velocity is zeroed (vy reads +0.109 — one gravity step — on the release sample; apex is the frame before release). Apex rise by release frame:

| A released at | Apex rise |
|---|---|
| f5 | 14.30 px |
| f10 | 35.94 px |
| f15 | 54.84 px |
| f20 | 71.02 px |
| f25 | 84.45 px |
| f30 | 95.16 px |
| f35 | 103.13 px |
| f40 | 108.36 px |
| full hold | 111.09 px (apex f46) |

**Verdict.** There is no partial cut or velocity cap — holding A is binary life support for the rise. This retro-explains jump_arc's historical "72 px" (a release at ~f20 = 71.02 px) and sets a hard Floor B constraint: **A must stay held ≥31 frames** (f30 gives 95.16 px < the 96 px requirement; f35 gives 103.13).

## P04 — Air control

**Method.** Full-run jumps west (spin jumps, movement type 3, pose 0x1A) from x1850; at the apex-approach frame (first vy > −0.6, f40) the input branches: (a) forward held, (b) neutral, (c) reverse held. Plus (d) a normal (non-spin) standing jump steered from rest at its apex. Horizontal speed = per-frame Δx throughout.

- **Liftoff conversion:** ground speed 4.75 px/f becomes **3.375 px/f** airborne, instantly, at liftoff. Decomposition matches Leia's model exactly: air speed = spin air base **1.375** + carried dash component **2.0** (the base ground component, 2.75, is replaced by the air base). A no-dash walk jump converts 2.75 → **1.375** (air base only).
- **Spin, forward or neutral (a, b):** airborne dx is LOCKED at the converted value — measured air acceleration **0.0000 px/f²** in both branches. No drag, no build.
- **Spin reversal (c):** dx decays at exactly **0.50 px/f²** through zero (7 frames from −3.375), the spin breaks and re-forms facing the other way (pose 0x1A → 0x19), and dx caps at **+1.375 px/f** (spin air base, dash carry gone).
- **Normal jump steering (d):** from dx = 0 at apex, holding a direction accelerates at ≈**0.1875 px/f²** (quantised steps) up to the normal air cap **1.25 px/f**.

**Verdict.** Air control is state-dependent exactly as Leia's model requires — a single air-friction constant would be wrong in both directions (spin: infinite lock; normal: ground-like accel to a lower cap). Profile parameters: spin air base 1.375 px/f, normal air base 1.25 px/f, spin reversal decel 0.50 px/f², normal air accel ~0.1875 px/f², liftoff conversion = air base + dash component only.

## P05 — Turnaround momentum

**Method.** Run east at full speed (4.75 px/f) on the 9E9F flat; press LEFT (B kept held); press A at offsets 0/4/8/12/16/24 f after the reversal press. Control: reversal with no jump, Δx sampled 45 f.

- **Control (ground skid):** dx bleeds at exactly **0.50 px/f²** (+4.75 → +1.75 over 6 f), crosses zero at f7 after **22.8 px** of eastward skid, then re-accelerates west on the dash curve (combined 0.25 px/f² transition phase, the f18-style step at −3.44, dash ramp 0.0625 px/f²) reaching −4.75 at f38 after reversal — a mirror of P02's dash curve.
- **Jumps:** vy at press = **−4.875 px/f at every offset**; **apex rise = 111.094 px at every offset.** Only the horizontal carry differs: liftoff dx +3.375 (offset 0 — she jumps still travelling east, then air-steers), +2.250 (f4), −1.000 (f8, just past the flip), −1.688 (f12), −1.938 (f16), −2.438 (f24), tracking the ground skid/accel curve at each press point; airborne dx then locks (spin) at the converted value.

**Verdict.** The turnaround costs NO vertical momentum at any offset — the measured 77 px "turnaround jump" of Addendum 24 was a clipped artifact, and Leia's caution ("do not assume full-run height survives reversal") resolves in the opposite direction from the worry: there is nothing to preserve, because height never depended on horizontal state. What the offset buys is purely horizontal: press at f8–f12 for a westward liftoff at −1.0 to −1.7 px/f with the full 111 px rise in hand.

## P06 — Jump startup: delay and displacement

**Method.** Position sampled immediately before the press frame and every frame after, at four controlled states (eastward, 9E9F flat; full-run westward as mirror check). Liftoff = first frame Y decreases.

| Condition | Ground speed at press | Liftoff frame | Press→liftoff displacement |
|---|---|---|---|
| Standing | 0 | press+2 | 0 px |
| Walk (steady) | 2.75 px/f | press+1 | +4.125 px |
| Short run (12 f dash from rest) | 1.25 px/f at press | press+1 | +2.938 px |
| Full run east | 4.75 px/f | press+1 | +8.125 px |
| Full run west | −4.75 px/f | press+1 | −8.125 px |

**Mechanism, visible in the frames:** vy is set on the press frame; a moving Samus travels the press frame at her ground speed and the liftoff frame at her converted air speed, and Y first moves on the liftoff frame's sample. Displacement = ground speed + air speed (walk: 2.75 + 1.375 = 4.125 ✓; full run: 4.75 + 3.375 = 8.125 ✓). Standing: velocity set on the press frame, one further grounded frame, first displacement at press+2.

**Verdict.** Startup delay is 1 frame (moving) / 2 frames (standing) to first displacement, and the press→liftoff displacement at full speed is **8.125 px — not the ~13 px** carried since Addendum 23 (that figure is not reproduced under the press→first-displacement definition; it likely measured to a later visual reference). Leia's press-point formula survives with the corrected constant: for a westward liftoff at shaft centre x144, **press A at x ≈ 152** (144 + 8.125), replacing her provisional x157.

---

## What this settles, and what it does to Floor B

Settled: launch velocity is constant (4.875 px/f); unobstructed rise is constant (111.09 px); Leia's horizontal reference constants are exact locally; the jump cut is total on release; spin air speed locks at air-base + dash-carry; turnaround and startup are fully characterised above.

**Floor B arithmetic, corrected:** rise available 111.09 px vs 96 px required = **+15 px margin** (not +8, and not ≤1 short). The crossing was never short on power, speed retention, or turnaround losses. The remaining constraints are purely geometric and temporal: (1) the body channel is cols 8–9 only (32 px) — the y199 body-block at cols 10–11 stands as measured in Addendum 24 (its mechanism is P07/P08 territory: radii and mirrored approaches, not run here); (2) A must stay held ≥31 frames; (3) the press point for a westward liftoff at shaft centre x144 is x≈152 at full speed, with liftoff dx −3.375 (P05 offset-0 profile) or a later, slower entry per the P05 offset table. Still unproven: the crossing itself, and the y199 mechanism.

## Contradictions with Addenda 23–25 (explicit)

1. **"SM jump height tracks horizontal speed through the rise" (Addenda 24, 25): REFUTED.** vy0 and the full decay series are identical at 0, 2.75 and 4.75 px/f ground speed; rise is 111.09 px in open air in all cases.
2. **Every historical rise figure below 111 was an artifact:** 81 px (Add. 24 standing) = top-chamber ceiling bonk; 105 px (pocket and lab col 92, this battery's first reads) = platform-underside / row-35-tile bonks; **104 px (Add. 25's "cleanly traced" full-run rise) = platform-underside bonk** (apex centre 291 at x≈117 is under the platform, head at y272 = its underside); 83 px short-run and 79 px drift arc (Add. 23–24) = collision-clipped (the drift arc's cap is the y199 body-block, not "speed bleeding"); 77 px turnaround (Add. 24) = clipped — a true turnaround jump rises 111.09 px (P05).
3. **Startup displacement ~13 px (Add. 23, 25): NOT REPRODUCED.** Press→liftoff is 8.125 px at full speed under the native definition (P06).
4. **Leia's provisional Floor B press point x157** assumed the 13 px figure; corrected to **x≈152**. Her +8 px margin used the bonked 104 px rise; corrected margin is **+15 px**. Her core caution — that the speed→height law was unproven — was right, and P01 resolves it against the law.
5. Addendum 24's y199 finding itself (00FF tiles block Samus's body, not projectiles) is NOT contradicted — P01's bonks are ordinary solid tiles, a separate mechanism. The y199 body-block still needs P07/P08.

## Still open (not in this battery's scope)
P07 (spin/aim-down radii — the $0B00 read on the y199 collision frame), P08 (mirrored ceiling approaches), P09/P10 (wall-jump timing sweep, solid control first), P11–P13. The $0DBC/$0B42/$0B46 register semantics in this build remain undecoded — empirical Δx was used throughout; a register-semantics probe is a precondition for any MH-1 profiler that wants native horizontal telemetry.
