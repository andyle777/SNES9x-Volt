# SNES9x VOLT 0.5 — Movement Harness & Physics Engineering Brief

From: Leia — Engineering Adviser. To: Samus Aran — VOLT Lead Engineer. Commander: Andy Le. Date: 14 December 2026. Reference: Verification Addenda 23–25. Proposed subsystem: VOLT Adaptive Movement Harness (AMH). Status: Physics analysis and architecture proposal. (Filed by Samus as received via Andy, 14 Dec 2026; some formula rendering was lost in the paste — substance preserved.)

Subsystem responsibilities: Framepair = what Samus sees; SuperFX Lite = where objects are and how they move; Movement Harness = what movements are physically achievable; Intent Motor Library = how to execute those movements; Deterministic replay = whether the result can be reproduced; Samus = gameplay reasoning; Andy = session authority.

KEY FINDING: the relationship between horizontal speed and jump height in Samus's ledger must be treated as a HYPOTHESIS, not an established law. The native jump initialization distinguishes equipment/environment; its explicit extra-running-speed contribution to initial vertical velocity is conditional on the Speed Booster being equipped. Genuine launch-velocity changes must be distinguished from input timing, jump-button release, pose transitions, collision limits and measurement origins.

## Part I — Samus's movement physics

### 1. Gravity (established)
g = 0.109375 = 7/64 px/frame² (= 7,168 subpixels/frame² in 16.16 fixed point). Measured fall speed 2.40625 px/f = 22 acceleration steps from rest; displacement ~25.27–27.67 px depending on update order, consistent with the reported 28 px drop after integer rounding. HIGH confidence — enters the profile as measured.

### 2. Closed-form jump model
y(t) = y0 − u·t + ½g·t² (down-positive); H = u²/2g; t_apex = u/g; u = sqrt(2gH).

Calculated ledger (effective velocities, inferred — NOT native WRAM measurements):
- Turnaround 77 px → u 4.104 px/f, apex 37.5 f
- Drift arc 79 px → u 4.157, 38.0 f
- Standing 81 px → u 4.209, 38.5 f
- Short-run 83 px → u 4.261, 39.0 f
- Floor B requirement 96 px → u 4.583, 41.9 f
- Full-run 104 px → u 4.770, 43.6 f
- Best historical trace 111 px → u 4.928, 45.1 f

### 2.3 The native-velocity discrepancy
Documented standard NTSC jump initialization ≈ 4.875 px/f without Hi-Jump Boots (wall jumps lower). Ideal rise from that: ~108.64 px continuous, ~106–111 discrete — agrees with full-run measurements. It does NOT explain the 81 px standing jump. The harness must investigate, not encode a possibly false speed→height law. Suspects: early jump release, pose transition, measurement origins, collision clipping, movement state at launch.
**Experiment P01**: full-hold jumps in unobstructed space from rest and several controlled running speeds; record native Y velocity on the first rising frame and every frame to apex. If initial native Y velocity is identical across speeds, horizontal speed is NOT the cause.

### 3. Horizontal movement model (external NTSC reference values — require local validation)
Base ground accel 0.1875 px/f²; base max walk speed 2.75 px/f; dash accel 0.0625 px/f²; max dash contribution (no Speed Booster) 2.0 px/f; combined nominal max 4.75 px/f; Morph Ball ≈3.25 px/f (consistent with ledger's 3.3); normal airborne base speed 1.25 px/f; spin airborne base ≈1.375 px/f; slope multipliers 0.5 or 0.75. Distance to full combined speed from rest ≈ 100–105 px — compatible in scale with the runway problem; the "90 px" figure is not a universal threshold. A 64 px platform is unlikely to give full-speed runway from a stationary start.
Air control: v_x = v_airbase + v_carried — state-dependent (spin vs normal differ); a single air-friction constant would mislead.
Turnaround: measured 77 px vs full-run 104 px; native mechanics indicate reversal can reduce momentum. Model as an explicit state transition (RUNNING → TURNAROUND → ACCELERATION → JUMP_STARTUP → AIRBORNE); never assume sign-flip preserves magnitude.
Morph Ball: |v| ≈ 3.3 px/f, coast 0 under tested conditions only — slopes/airborne/dash-carry need their own states.

### 4. Hitbox geometry — the y199 obstruction
Native boundaries (P.JBoy RAM map): x_left = x − r_x; x_right = x + r_x − 1; y_top = y − r_y; y_bottom = y + r_y − 1.
Radii: standing r_y 21 (height 42); crouch 16 (32); ball 7 (14); spin = REQUIRES MEASUREMENT; aim-down = REQUIRES MEASUREMENT. Mechanics docs confirm downward aiming can reduce collision height beyond the somersault reduction, potentially clearing a marginal platform.
The "13 px head radius": row 12 occupies y192–207; a body rising from below meets its lower boundary at ~y208. Centre stop at y220 → effective radius ≈ 12; at y221 → 13. PLAUSIBLE. But Samus's reported "head at y199" may be an artifact of subtracting the STANDING radius (21) from a centre of 220 — mixing poses. The actual $0B00 value on the collision frame is needed.
Directional asymmetry does NOT by itself establish an asymmetric box (native equations are ~symmetric). Alternative hypotheses, each with a discriminating experiment: direction-dependent geometry (compare radii for mirrored poses); different trajectories (match subpixel coords + speed at contact); adjacent solid catching the rear edge (record full collision footprint); pose-transition displacement (record centre across pose changes); slope-copy/special block behaviour (inspect tile type/BTS/collision block index); collision processing order (compare X/Y events on the obstructed frame). A projectile passing a block does not establish that Samus's body can traverse the same space.
Technique to parameterise: aim_down_lip_clear(obstacle_height, horizontal_clearance, current_pose, current_velocity, target_landing) — evaluate radius reduction, centre displacement, whether aiming cancels carried speed, envelope fit, and safe envelope restoration for landing.

### 5. Wall-jump stance investigation
CORRECTION to Samus's ledger: pose 0x1A is the LEFT-FACING SPIN-JUMP pose, not sufficient evidence of a plain falling state. Actual state = $0A1F movement type + animation frame + input history + native collision state. The wall-jump check examines nearby blocks and considers whether a fresh jump press occurred.
Timing sweep (same approach state; A released before each fresh press): WJ-01..06 — away-input at frame 0, fresh A at frames 0,1,2,3,4,5. Run against a KNOWN SOLID wall first (positive control), then the type-5 slope-copy face. If it works on solid but never on the slope-copy, the evidence shifts to wall eligibility. The simultaneous press is a valid suspect but must not be declared universally invalid untested.

## Part II — Floor B calculation and verdict

Vertically YES if the measured full-run jump is reproduced; spatially UNPROVEN. From platform centre 235 (landing 139):
- Turnaround: apex 158, margin −19 px
- Standing: 154, −15
- Short-run: 152, −13
- Full-run: 131, **+8**
- Historical max: 124, +15

The measured turnaround (77 px) is decisive: the proposed line must NOT assume the turnaround preserves the full-run rise. Landing window for the 104 px model: centre at/above landing elevation from t≈31.51 f to t≈55.70 f after liftoff — a ~24.19-frame positioning window, if no collision ends the rise.
Press point: x_press = x_liftoff − Δx_startup. For westward travel with the measured 13 px startup: press ≈ 13 px EAST of desired liftoff. Shaft (cols 8–9) centre x144 → **provisional A-press at x157** (candidate for testing, not verified optimal; assumes the 13 px figure applies to the turnaround state).
Clearance: shaft 32 px wide; with illustrative r_x 8, centre must stay in [136,152]. Breaking col 7 as proposed widens to 48 px → [120,152]. The body must stay in the interval through the WHOLE slab passage, not just at liftoff. With r_y 13, full clearance of row-12 top needs centre ≤179 — 56 px of rise, reached at ~14 f in the ideal model; steering out early can kill a jump that had the energy.
**VERDICT: conditional feasibility, NOT green.** Requirements: block clearance verified; 96 px rise theoretically achievable; margin +8 px; turnaround preserving full-run rise UNPROVEN; press x157 provisional; complete crossing UNPROVEN. Biggest risk: losing the movement state in the turnaround, or colliding before apex — not raw jump height.

## Part III — Movement Harness architecture (AMH)

Portable, deterministic, model-predictive; no neural net, no per-frame model inference, no RL environment required.
Modules (logical, not necessarily separate files): AMH-1 Physics Profile; AMH-2 Motion Predictor; AMH-3 Clearance Solver; AMH-4 Real-Time Coach; AMH-5 Failure Classifier; AMH-6 Adaptive Learning Engine (RGMA); AMH-7 Technique Library; AMH-8 Game Adapter.

Physics profile (schema volt.movement.profile/1): every parameter carries an evidence level — local_measured / external_reference / fitted / unmeasured(null). Unknowns stay null, NEVER silently zero. Production profiles also record ROM hash, core config, bindings, equipment, calibration revision, source trace hashes. (Full JSON example in the original.)

Predictor: closed-form for screening + discrete simulation for native fixed-point order. Must establish update order from traces: velocity-first y_n = y0 + n·v0 + g·n(n+1)/2 vs position-first y0 + n·v0 + g·n(n−1)/2. Account for jump-release cuts, fall-speed limits, equipment launch states, pose-dependent collision. Analytically rejected moves consume no gameplay frames.

Coach: emulated-frame loop (observe → predict next → execute authorised input → read actual → compare → continue/correct/pause). "Real-time" = emulated time; the emulator may stay paused while Samus reasons. Failure classes: LOW_TAKEOFF_SPEED, LIFTOFF_LATE, JUMP_HOLD_CUT, MOMENTUM_LOST, HEAD_CAP, CHANNEL_EXIT_EARLY, LANDING_OVERSHOOT, WALL_NOT_ELIGIBLE, INPUT_EDGE_MISSED, MODEL_MISMATCH (stop and collect evidence). A deviation whose cause is already irreversible (e.g. velocity killed by collision) → stop, land safely, learn; do not pretend a better input undoes it. Modes: ADVISORY first (detect + pause + recommend); BOUNDED ASSIST (pre-authorised corrective input within the attempt's frame budget) requires Andy's separate authorization and must never expand the movement objective.

Failure register: every attempt (successes too) gets a structured record — predicted vs actual vs residual, classification, suspected causes, correction candidate, learning status, trace reference. A 25 px height deficit and a 7 px launch error do not necessarily share a cause; the engine must not attribute every failure to the easiest parameter.

RGMA learning loop: Predict → Execute → Measure → Diagnose → Propose (evidence-supported parameters only) → Retest (controlled comparison) → Promote or reject. Example: startup-displacement estimate updated with bounded rate η=0.25 — but conditioned on speed/pose/direction/acceleration mode, not one global value. Maturity states: hypothesis → observed → candidate → reproduced → validated → generalized; or rejected. A technique is learned only when a validated correction changes the result.

Technique Library (skills, not routes): standing jump, running jump, turnaround jump, braked jump, spin jump, wall jump, aim-down lip clear, speed-carry landing, morph traversal, controlled descent, narrow-shaft ascent — each declaring parameters, applicability, prerequisites.

## Part IV — Portability
The harness depends on a normalised PhysicsState via a GamePhysicsAdapter (read_state / read_collision_geometry / resolve_input / get_movement_modes / get_capabilities); missing telemetry is represented explicitly (None), never faked. Future targets (illustrative, untested): Super Mario World, Mega Man X, Super Castlevania IV. The portable part is prediction/coaching/classification/learning; each game keeps its own physics. Super Metroid's gravity must not become Mario's.

## Part V — Measurement orders for Samus

Native telemetry (bank $7E, per P.JBoy's RAM map; decode fractions /65536, preserve raw values; magnitudes are not automatically signed world velocities):
$0AF6/$0AF8 X pos + subpos; $0AFA/$0AFC Y pos + subpos; $0AFE X radius; $0B00 Y radius; $0A1C pose; $0A1F movement type; $0B2C/$0B2E vertical speed (frac/int); $0B32/$0B34 vertical acceleration; $0B36 vertical direction; $0B42/$0B44 additional run speed; $0B46/$0B48 base horizontal speed; $0B4A horizontal acceleration mode; $0DBC/$0DBE combined horizontal speed; $0DBA slope adjustment flag; $0DC4 current collision block index; $0DC6 vertical collision result; $0DC7 downward collision class; $0DCE horizontal speed killed by collision.

Experiment matrix:
- P01 Full-hold jumps at several ground speeds → does launch velocity depend on horizontal speed?
- P02 Flat acceleration with/without B → ground accel, dash cap, runway
- P03 Release A at varied rising frames → jump-cut behaviour
- P04 Airborne reversal + neutral inputs → air accel/decel
- P05 Ground turnaround, A at varied offsets → turnaround state + retained momentum
- P06 Jump initiation at controlled speeds → startup delay + displacement
- P07 Radii during spin and aim-down → pose-dependent collision dimensions
- P08 Mirrored east/west ceiling approaches → cause of directional asymmetry
- P09 Wall-jump timing sweep vs ordinary solid wall → valid press-edge sequence
- P10 Same sweep vs slope-copy face → tile eligibility
- P11 Morph Ball accel/release/slope → rolling dynamics
- P12 Landings in different poses → landing displacement + momentum retention
- P13 Replay withheld trajectories → independent model validation
P01–P06 resolve most Floor B uncertainty. Every experiment records: checkpoint hash, initial state, complete input trace, emulated frame indices, equipment state, outcome. Calibration traces kept separate from validation traces.

## Part VI — Roadmap and acceptance

Tranches: MH-0 spec + scope freeze; MH-1 native physics profiler (read-only); MH-2 predictive motion engine; MH-3 collision/clearance solver; MH-4 real-time coach; MH-5 adaptive learning engine; MH-6 technique library; MH-7 deterministic acceptance; MH-8 cross-game portability (second platformer).
Proposed acceptance targets (subject to calibration): gravity reproduction exact fixed-point; free-space apex prediction within 2 px; liftoff coordinate within 2 px; liftoff timing within 1 frame; validated landing prediction within 4 px; replay divergence zero; additional image inference calls zero; unapproved gameplay frames zero; protected checkpoint modifications zero. Failure classification tested with deliberately constructed traces. No unvalidated model gets corrective control over gameplay.

Integration with SuperFX Lite: complementary (object identity/enemy position/relative velocity vs player capability/collision envelope/feasibility). Combined question: not "where is the enemy?" but "can I execute a movement that avoids it, clears the terrain, and lands where intended, within my current physical capabilities?"

PERCEPTION BOUNDARY (Leia, explicit): the per-frame WRAM micro-observer was NOT authorised or built under SuperFX Lite. Per-frame motor telemetry for coaching requires its own explicitly approved observation scope; the AMH must not become an indirect lift of the remaining perception freeze.

## Final dispatch (Leia to Samus) — operative points
- Gravity 0.109375 px/f² established. Effective launch velocities 4.104 (turnaround) → 4.770 (full-run) px/f are INFERRED, not native.
- Measure native initial Y velocity across standing/running/turnaround BEFORE fitting any speed→height law.
- Floor B: 96 px rise theoretically achievable at 104 px full-run (+8 px margin); centre-elevation window ≈31.5–55.7 f after liftoff; provisional westward press x157 (validate against turnaround state, radius, geometry).
- The 77 px turnaround is insufficient; do not assume full-run height survives reversal.
- y199 cap: investigate via native X/Y radii, actual centre coords, pose transitions, neighbouring tiles. The ~13 px effective spin radius is plausible, unproven.
- Wall jump: identical-state timing sweep vs ordinary solid geometry FIRST; separate eligibility from missed edges.
- Learning is evidence-driven: a correction counts only when a controlled comparison shows improved outcomes. No route library, no walkthroughs, no autonomous checkpoint creation.
- Start with specification closure and measurement, not implementation of an unvalidated law.
- VERSION remains 0.5. Framepair and ChangeGate unchanged. Checkpoints load-only. Additional per-frame motor observation or corrective control requires Andy's explicit authorization. Do not push or begin tranches on this design's authority alone.

Limitations Leia states: models calculated from Samus's supplied ledger + external mechanics docs + the repo log at ab06b3f6; she did NOT have the local Addenda 23–25 raw traces, so acceleration/turnaround/launch/collision parameters are not yet fully fitted. The press coordinate is conditional; the AMH is an unimplemented proposal. No emulator, repo, checkpoint or perception settings modified. VOLT remains 0.5.
