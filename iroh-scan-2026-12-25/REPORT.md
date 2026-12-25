# IrohRedux scan of SNES9x VOLT — 25 Dec 2026

Andy's order, 25 Dec 2026: "Start up Snes9x Volt IrohRedux scan and
then develop hot fixes and push patches and then push to github."

Method: IrohRedux 1.1.0 via the wrapper
(`node ~/workspace/samus/samus-iroh.mjs <file> --scan --analyze`,
exit 0 = clean run) over every top-level VOLT source file, then every
test file. Raw wrapper output is saved beside this report, one
`<name>.scan.txt` per file. Verdicts below are from the actual
output, quoted, never the intended result.

## Headline

**No genuine defects were found. No hot fixes were developed and no
source or test file was changed.** Every finding the scan produced
is a trace artifact, each with its evidence below. Patching code to
answer artifacts would be manufacturing work; the honest patch set
for this scan is empty. The functional evidence for the code the
scan could not reach dynamically is the full regression suite
(Step 3 of the order), run after this report and quoted in
logs/verification.md Addendum 34.

One reach limitation, stated plainly: the engine's Python tracer
records events only for the file it is pointed at, and a library
module's traced execution is its import — so the source scans'
coverage is import-level (0.033–0.1) and their traces exercise
top-level definitions, not the motor/track internals. The internals
are exercised by the test files' own runs (the regression suite),
which is also where the scan's only substantive findings appeared.

## Findings table

| # | File | Finding (as reported) | Verdict | Action |
|---|------|-----------------------|---------|--------|
| 1 | driver.py | ERROR `name '_RetroSystemInfo__iroh_assign' is not defined`, 0 events | Artifact — engine instrumentation limit | None |
| 2 | hands.py | ERROR `name '_Hands__iroh_assign' is not defined`, 0 events | Artifact — same engine limit | None |
| 3 | framepair.py | ERROR `invalid literal for int() with base 10: 'framepair.py'`, 0 events | Artifact — CLI main under trace | None |
| 4 | vision.py | none; neuron normal −0.0901; coverage 0.1; verdict ran clean | Clean | None |
| 5 | fx.py | none; neuron normal −0.0864; coverage 0.1; verdict ran clean | Clean | None |
| 6 | replay.py | none; neuron normal −0.1; coverage 0.0333; verdict ran clean | Clean | None |
| 7 | test_t1_hardening.py | REPEATED_SEQUENCE [info] "Call sequence [check, check] repeated 11 times", neuron hot 0.0042 | Artifact — test-harness structure | None |
| 8 | test_t1_hardening.py | THROWING_PATH [warning] "Exceptions were caught 3 time(s) during the trace" | Artifact — deliberate negative tests | None |
| 9 | test_t5_replay.py | REPEATED_SEQUENCE [info] "Call sequence [check, check] repeated 8 times", neuron normal −0.01 | Artifact — test-harness structure | None |
| 10 | test_framepair.py | none; neuron normal −0.027; coverage 0.1667; verdict ran clean | Clean | None |
| 11 | test_t2_motor.py | ERROR `name '_DrivingStubCore__iroh_for_iter' is not defined` | Artifact — same engine limit | None |
| 12 | test_t3_motor.py | ERROR `name '_SimVision__iroh_assign' is not defined` | Artifact — same engine limit | None |
| 13 | test_t4_doors.py | ERROR `name '_DoorVision__iroh_assign' is not defined` | Artifact — same engine limit | None |
| 14 | test_t4_door.py | ERROR `name '_DoorWorld__iroh_assign' is not defined` | Artifact — same engine limit | None |
| 15 | test_t6_morph.py | ERROR `name '_MorphWorld__iroh_assign' is not defined` | Artifact — same engine limit | None |
| 16 | test_superfx_lite.py | Under trace: 31/32 checks, exit 1 — `LIVE-BENCH cpu/memory/payload FAIL 3144.9 us/scene` | Artifact — tracer overhead vs a wall-clock budget | None |

Counts: 16 scan outcomes — 4 clean files (vision, fx, replay,
test_framepair), 3 findings on test files all judged artifacts,
9 tracer-error outcomes all judged artifacts, 0 genuine defects.

## Evidence per verdict

**Findings 1, 2, 11–15 — the name-mangling artifact.** The engine's
Python instrumenter rewrites assignments and loop headers into calls
to injected helpers (`__iroh_assign`, `__iroh_for_iter`). Written
inside a class body, Python name-mangles those identifiers to
`_ClassName__iroh_assign`, which does not exist in the tracer's
globals, so the traced run dies with NameError at the first
class-level statement. The correlation is exact: an AST check shows
driver.py (RetroSystemInfo at line 86, five more ctypes structs) and
hands.py (Hands at lines 498–569) are the only source files with
class-level assignments, and they are the only source files that
error; vision.py, fx.py and replay.py have none and scanned clean.
The five erroring test files each define stub classes with
class-level assignments or class-body loops; the three that don't
(test_framepair, test_t1_hardening, test_t5_replay) traced fine.
This is an IrohRedux 1.1.0 Python-leg limitation, not a VOLT
defect: all files compile (`python3 -m py_compile`, OK) and run
correctly untraced (regression suite, Addendum 34).

**Finding 3 — framepair.py's CLI entry.** The tracer executes the
target as `__main__` with the tracer process's own argv, so
framepair's `main()` reads the tracer's arguments and its
`int(sys.argv[3])` meets the string 'framepair.py'. framepair.py is
FROZEN code in any case (Andy's ruling); nothing about the failure
is in the file's logic — run directly with real arguments it is the
determinism-proven capture tool of Addendum 12, and
test_framepair.py scanned clean above.

**Findings 7, 9 — REPEATED_SEQUENCE.** Both are the suites' own
`check()` assertion helper being called in sequence — the literal
structure of a test file, flagged at [info] severity. Not a code
smell in the sources under test.

**Finding 8 — THROWING_PATH.** The 3 caught exceptions are
test_t1_hardening.py's deliberate negative-path tests, verified in
the file: the StaleFrameError raises caught at lines 74–91 (frame
accessors must raise after load_state) and the close()-idempotence
probe at lines 145–149. The suite exists to prove those paths
throw; the finding is the suite working as designed.

**Finding 16 — LIVE-BENCH under trace.** The check budgets
`per_scene_us < 1000.0` (test_superfx_lite.py line 604–605); under
the tracer the same workload measured 3144.9 µs/scene. Run untraced
in this session, the file passes 32/32. The failure is the
instrumentation's own overhead billed to the code — the definition
of a trace artifact. (Raw CLI stdout/stderr for this run:
test_superfx_lite.raw-cli.txt and the wrapper output beside it.)

## Code-read pass (secondary to the scan)

The six sources were also read directly. driver.py, vision.py,
fx.py, replay.py and framepair.py show no defect: the T1 hardening
(atomic state writes, stale-frame guard, idempotent close), the
SuperFX Lite validation-before-mutation discipline, and replay's
sha256 state-identity refusal are all as documented, and hands.py's
contract layer (execute/batch, freshness binding, bool-rejecting
type checks) matches its docstring. Pattern greps across all six
sources: no bare `except:`, no `os.system` / `subprocess` / `eval` /
`exec`.

One observation, NOT a scan finding and NOT patched:
vision.py's `annotated_capture`, `annotated_capture_enemies` and
`render_room` call `os.makedirs(os.path.dirname(path), exist_ok=True)`;
a caller passing a bare filename (dirname `''`) would get a
FileNotFoundError. Every current call site passes a
directory-bearing path, no test exercises the bare-name case, and
vision.py sits next to the frozen ChangeGate — recorded here for
Andy's awareness rather than patched on a code-read hunch.

## Frozen code

No finding touched framepair.py's logic or vision.py's ChangeGate;
both remain exactly as frozen (ChangeGate threshold 1.0 /
stuck_after 30 — re-verified by test_superfx_lite's SFL-T28 check
in the regression run). Nothing in this scan asks Andy to lift
either freeze.

## Fixes

None. Zero genuine defects, zero patches. Changed files in the
accompanying push: logs/verification.md (Addendum 34) and this
report only. VERSION stays 0.5.

## Platform audit

No code changed, so there is nothing to audit for the cross-device
rule; stated for the record: the scan and regression ran on this
Linux VM only. No Windows run was performed or is claimed.
