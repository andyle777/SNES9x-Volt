# IrohRedux + NVIDIA Dev AI Toolkit scan of SNES9x VOLT — 27 Dec 2026

Andy's orders, 27 Dec 2026 03:33 AEDT: "Push to Github" / "Fix then
push" / "Using IrohRedux and NVIDIA Dev Engine." The second engine
was renamed by Andy the same night: **NVIDIA Dev AI Toolkit**
(formerly the NVIDIA Dev Engine). This pass scans the 27 Dec
1M-token programme's output (Addenda 35–40) with both engines,
fixes genuine defects only, re-runs the full regression, and pushes.

Method, engine 1: IrohRedux 1.1.0 via the wrapper
(`node ~/workspace/samus/samus-iroh.mjs <file> --scan --analyze`)
over every file the programme created or changed, plus a control
pass over the unchanged driver.py / replay.py / framepair.py.
Raw wrapper output is saved beside this report, one
`<name>.scan.txt` per file; test_superfx_lite.py also has the raw
CLI capture (`test_superfx_lite.raw-cli.txt`).

Method, engine 2: the NVIDIA Dev AI Toolkit's trace→eval engine
(`trace_eval.py` + sealed `heldout_gate.py`, cert-board tree,
unchanged). Per its own docs, trace_eval.py censuses recorded
*traces* — failure modes keyed by class, counted per trace, and
only modes recurring in ≥2 distinct traces author action;
instrument events are censused and reported, never authored. The
pass therefore ran in three parts: the engine's own health checks,
a control run over its native input (the board's recorded runs),
and its census applied to the 14 IrohRedux traces of the VOLT file
set (census script output reproduced below).

## Headline

**No genuine defects were found by either engine. No fixes were
developed and no source or test file was changed in this pass.**
Every finding is a trace artifact or a test-structure signal, each
with its evidence below — the same triage discipline as the 25 Dec
pass (Addendum 34). The full regression re-confirmed the
programme's 174/174 (see the end of this report).

One reach limitation, stated plainly (unchanged from 25 Dec): the
IrohRedux Python tracer records events only for the file it is
pointed at, so a library module's traced execution is its import
(coverage 0.033–0.1333). The internals' evidence is the regression
suite, which is also where the scan's only substantive findings
appeared.

## Engine 1 — IrohRedux findings table

| # | File | Finding (as reported) | Verdict | Action |
|---|------|-----------------------|---------|--------|
| 1 | driver.py (control) | ERROR `name '_RetroSystemInfo__iroh_assign' is not defined`, 0 events | Artifact — documented engine limit | None |
| 2 | hands.py | ERROR `name '_Hands__iroh_assign' is not defined`, 0 events | Artifact — same engine limit | None |
| 3 | framepair.py (control, FROZEN) | ERROR `invalid literal for int() with base 10: 'framepair.py'`, 0 events | Artifact — CLI main under trace | None |
| 4 | test_t3_motor.py | ERROR `name '_SimVision__iroh_assign' is not defined` | Artifact — same engine limit | None |
| 5 | test_mh1_profiler.py | ERROR `name '_StubCore__iroh_assign' is not defined` | Artifact — same engine limit | None |
| 6 | movement-profile.json | ERROR `Unexpected token (1:23)` | Artifact — engine input limit (data file, not code) | None |
| 7 | build/run4_server.py | ZERO_ITERATION_LOOP [info] "Loop tested 1 time(s) but its body never ran", neuron normal −0.075, coverage 0.1333 | Artifact — stdin loop under trace | None |
| 8 | test_vision_capture_paths.py | REPEATED_SEQUENCE [info] "Call sequence [is_png, check] repeated 4 times", neuron normal −0.0077 | Artifact — test-harness structure | None |
| 9 | test_vision_capture_paths.py | ONE_SIDED_BRANCH [info] "If evaluated 4 time(s), always false" | Artifact — the test's failure arm, never fired because the code under test worked | None |
| 10 | test_superfx_lite.py | Under trace: 33/34 checks — `LIVE-BENCH cpu/memory/payload FAIL 44671.6 us/scene` vs the <1000 µs budget | Artifact — tracer overhead + machine contention vs a wall-clock budget | None |

Clean (0 findings, verdict "ran clean"): movement.py (neuron
normal −0.0796, coverage 0.1), vision.py (−0.0901, 0.1), fx.py
(−0.0864, 0.1), replay.py (control; −0.1, 0.0333),
build/run4_lib.py (−0.1, 0.0333).

Counts: 14 scan outcomes — 5 clean files, 2 files ran clean with
findings (3 findings, all artifacts), 6 tracer-error outcomes (all
artifacts), 1 under-trace suite completion at 33/34 (artifact),
0 genuine defects.

## Evidence per verdict

**Findings 1, 2, 4, 5 — the name-mangling artifact.** Identical
mechanism to Addendum 34: the engine's Python instrumenter rewrites
assignments/loops into `__iroh_assign` / `__iroh_for_iter` calls,
which Python name-mangles inside class bodies. driver.py and
hands.py error exactly as they did on 25 Dec; test_t3_motor.py
repeats its 25 Dec error verbatim; test_mh1_profiler.py is a new
file exhibiting the same class (its `_StubCore` carries class-level
assignments). All files compile (`python3 -m py_compile`, all 13
code files OK) and run correctly untraced (regression below).
This is an IrohRedux 1.1.0 Python-leg limitation, not a VOLT
defect.

**Finding 3 — framepair.py's CLI entry.** Same as 25 Dec: the
tracer executes the target as `__main__` with the tracer's own
argv. framepair.py is FROZEN and was scanned only, never opened
for editing; test_framepair.py passes 4/4 untraced and SFL-T28
re-verified the freeze in the regression.

**Finding 6 — movement-profile.json.** The wrapper inferred a
"json" language leg and the engine tried to parse the profile as
code. The engine accepts programs, not data files. The profile
itself validates independently: `json.load` parses it (top-level
keys: schema, calibration_revision, core, rom_file, rom_sha256,
equipment_state, controller_bindings, parameters) and
test_mh1_profiler.py consumes it at 19/19.

**Finding 7 — run4_server.py's stdin loop.** The only loop whose
body never ran under trace is the command loop
(`for line in sys.stdin:`, line 170): the tracer supplies no
stdin, so the loop is tested once and never entered. That loop is
the server's entire purpose — it serviced the whole run-4 bank
session interactively (Addendum 38; telemetry in
build/run4_attempts.jsonl). An empty-input pass is the harness's
environment, not the file's logic.

**Findings 8, 9 — test_vision_capture_paths.py.** Finding 8 is the
suite's own `check()` assertion helper called after each `is_png`
verification — the literal structure of a test file, the same
class as Addendum 34's findings 7/9. Finding 9 is the `if` inside
`is_png` (`not os.path.isfile(path) or os.path.getsize(path) == 0`
→ return False): evaluated once per check (4 times), always false
because all four captures succeeded and wrote non-empty PNGs. The
true arm is the test's failure detector; it never fires when the
code under test works. The finding is the suite passing.

**Finding 10 — LIVE-BENCH under trace.** Third independent
confirmation of the documented artifact: 25 Dec measured
3144.9 µs/scene under trace; Addendum 40 recorded the same check
failing at load averages 43–65 and passing at 727.9 µs/scene on a
quiet machine. This pass: 44671.6 µs/scene under trace at load
averages ~19–28 (other crews' jobs running concurrently), and the
raw CLI capture shows it is the ONLY failing check (33 PASS lines,
1 FAIL). Untraced in this pass's regression it passes at
678.9 µs/scene (see below).

## Engine 2 — NVIDIA Dev AI Toolkit (trace→eval) pass

**Health checks (engine's own gates, all green):**
`test_heldout_gate.py` — 5 tests OK. `heldout_gate.py verify` —
`SEAL OK`: seal intact, manifest OK, 27 held-out tasks, no broken
tasks. `test_trace_eval.py` — 3 tests OK.

**Control pass (the engine over its native input):**
`trace_eval.py runs/variant-a runs/variant-b runs/rep2 runs/rep3
--min-traces 2` censused the board's four recorded traces —
census instances: missed 84, wrong-class 90, false-positive 11,
evidence-excluded 105 — and authored 35 candidate eval tasks.
Those candidates are proposals under the Toolkit's own principle 8
(nothing self-applies); they concern the Skill Optimizer board,
not VOLT, and are kept local in this scan directory
(`devai-trace-candidates/`), outside the VOLT push set.

**Census over the VOLT traces (trace_eval's method, ≥2-trace
recurrence rule):**

| Failure mode | Kind | Traces | Recurs (≥2)? |
|---|---|---|---|
| tracer-name-mangling | instrument | 4 (driver, hands, test_t3_motor, test_mh1_profiler) | YES |
| tracer-main-argv | instrument | 1 (framepair) | no |
| engine-input-not-accepted | instrument | 1 (movement-profile.json) | no |
| REPEATED_SEQUENCE | finding | 1 (test_vision_capture_paths) | no |
| ONE_SIDED_BRANCH | finding | 1 (test_vision_capture_paths) | no |
| ZERO_ITERATION_LOOP | finding | 1 (run4_server) | no |
| LIVE-BENCH under trace | finding | 1 (test_superfx_lite) | no |
| clean completion | outcome | 7 traces | — |

The single recurring mode is an **instrument event** — the
tracer's own name-mangling limit. Per trace_eval.py's discipline,
instrument events are censused and reported, never authored as
fixes; the remedy belongs to IrohRedux, not to VOLT code. Every
finding class appears in exactly one trace: one-off, authors
nothing. The two engines agree: zero genuine defects.

**Held-out gate mapping, stated honestly:** heldout_gate.py gates
changes to the Skill Optimizer board against a sealed subset; it
does not ingest VOLT files. Its role in this pass — a pre-declared
no-regression gate that a change must clear — is played for VOLT
by the full regression suite against the programme's 174/174
baseline (below). The seal verification above confirms the gate
itself is intact and untampered.

## Code-read pass (secondary to the scans)

- movement.py: no input-issuing calls anywhere — it observes,
  predicts, records (the frozen MH-0 advisory fence holds); the
  Addendum 29 horizontal decoding is implemented as specced
  ($0DBC integer word / $0DBE fraction word, lines 63–64).
- hands.py: spin_jump mirrors jump_arc's construction
  (JUMP_MIN_HOLD_FRAMES = 31, `_vy_up()` gating, `a_hold_frames`
  / `rise_cut` receipts) — as built in Addendum 36.
- vision.py: `_ensure_parent_dir` guard present at exactly the
  three capture sites (lines 216, 256, 286); ChangeGate defaults
  untouched (`threshold=1.0, stuck_after=30`, line 384 — also
  asserted by SFL-T28 in the regression).
- fx.py: calibrated envelope defaults in place
  (vel_uncertainty=1.63, accel_bound=0.0592, pos_uncertainty=0.5,
  horizon 120); the measured-velocity path is untouched, per
  Addendum 40.
- Pattern greps across the set: no bare `except:`, no
  `os.system` / `subprocess`. build/run4_server.py's `eval`/`exec`
  are its documented design — an interactive stdin command server
  for the play session, a local operator tool in the same shape as
  its run2/run3 predecessors — not a defect.
- All 13 code files pass `python3 -m py_compile`;
  movement-profile.json parses as valid JSON.

## Fixes

None. Zero genuine defects across both engines, zero patches, no
source or test file changed in this pass. Patching code to answer
trace artifacts would be manufacturing work.

## Regression (untraced, after the scans)

verify_fork 6/6 · T1 14/14 · T2 13/13 · T3 18/18 · T4 doors 14/14
· T4 door 18/18 · T5 12/12 · T6 18/18 · SuperFX Lite 34/34 ·
framepair 4/4 · MH-1 19/19 · vision capture paths 4/4 —
**174/174 checks passing**, every suite at the programme's counts.

One sequencing note, for the record: the first regression pass ran
while the machine was still loaded (load averages ~19–28 from
concurrent jobs) and SuperFX Lite read 33/34 — the single failure
was again LIVE-BENCH, at 1397.7 µs/scene against the <1000 µs
budget, with every functional check passing. Re-run in a quieter
window, the suite passes 34/34 with LIVE-BENCH at 678.9 µs/scene.
Same artifact, same resolution as Addendum 40; no code was touched
in between.

## Frozen code, checkpoints, platform

framepair.py untouched (scan-only); ChangeGate at its frozen
1.0/30 (grep + SFL-T28). movement.py remains advisory/read-only
per the frozen MH-0 spec. All four checkpoints sha256-identical
before and after the whole pass: volt_past_9e9f c77d2576…,
volt_missiles_clean 832df8dd…, volt_9f11_onplatform_clean
29eb8c3d…, volt_9f64_entry 77c53224… (full hashes in
logs/verification.md Addendum 41). No play sessions run; no states
saved. No code changed in this pass, so no new cross-device audit
was owed; the programme's own platform audits (Addenda 35–40)
stand. Scan and regression ran on this Linux VM only; no Windows
run is claimed. VERSION remains 0.5.

## Held files — NOT pushed in this pass

Per Andy's explicit 18 Dec 2026 tap ("Leave them local for now"),
these remain local and are excluded from the push set:
movement-harness-spec.md, horizontal-semantics-probe.md,
p07-radii-measurements.md, research/mk2-ai-video/findings.md.
Also never pushed, as always: the ROM, save states, recordings,
and binary screenshots (shots/run4_bank_final.png — the snapshot
route carries UTF-8 text only).
