#!/usr/bin/env python3
"""test_mh1_profiler.py -- acceptance test for movement.py (MH-1).

Offline checks: profile schema/evidence discipline, the Addendum 29
horizontal decoding (plateaus + E1/E2 corrections), the vertical
decode, the discrete predictor against the P01-P06 battery headline
numbers, the section 5 attempt writer, and channel discipline
(no samples outside an open attempt).

Live checks: load-only from states/volt_past_9e9f.state, navigate to
the 9E9F main hall (the P01-P06 lab) with raw core inputs only (no
hands.py intents), and run a standing full-hold jump and a full-run
jump under an open attempt; the profiler's measured launch vy and
rise must match the battery (-4.875 px/f, 111.094 px) within the
spec section 10 tolerances (rise 2 px, liftoff timing 1 frame).

Checkpoints are sha256-verified identical before/after; no states
are saved. One emulator core instance for the whole live part.

Run: python3 test_mh1_profiler.py
"""
import hashlib
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import movement

BASE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(BASE, "bin", "snes9x_libretro.so")
ROM = os.path.join(BASE, "roms",
                   "Super Metroid (Japan, USA) (En,Ja).sfc")
PAST = os.path.join(BASE, "states", "volt_past_9e9f.state")
CHECKPOINTS = [
    "states/volt_past_9e9f.state",
    "states/volt_missiles_clean.state",
    "states/volt_9f11_onplatform_clean.state",
    "states/volt_9f64_entry.state",
]

B, UP, DOWN, LEFT, RIGHT, A, X = 0, 4, 5, 6, 7, 8, 9

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print("CHECK %-34s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
    return ok


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


# ---------------------------------------------------------------------------
# offline checks
# ---------------------------------------------------------------------------

def offline_checks():
    profile = movement.load_profile()
    check("profile loads + schema", profile["schema"] == "volt.movement.profile/1",
          "schema volt.movement.profile/1, revision %s"
          % profile["calibration_revision"])

    params = profile["parameters"]
    levels_ok = all(e["evidence"] in movement.EVIDENCE_LEVELS
                    for e in params.values())
    seeded_ok = all(params[n]["evidence"] == "local_measured" for n in (
        "gravity_px_per_frame2", "jump_launch_vy_px_per_frame",
        "jump_rise_full_hold_px", "walk_cap_px_per_frame",
        "combined_max_speed_px_per_frame",
        "spin_air_base_px_per_frame", "x_radius_px"))
    check("evidence levels validate", levels_ok and seeded_ok,
          "%d parameters, seeded values local_measured" % len(params))

    unmeasured = [n for n, e in params.items()
                  if e["evidence"] == "unmeasured"]
    check("unmeasured params are null",
          len(unmeasured) >= 1 and
          all(params[n]["value"] is None for n in unmeasured),
          "null: %s" % ", ".join(sorted(unmeasured)))

    check("ROM hash matches profile",
          sha256(ROM) == profile["rom_sha256"],
          "sha256 %s..." % profile["rom_sha256"][:16])
    eq = profile["equipment_state"]
    check("equipment state recorded",
          eq["items"] == ["Morph Ball", "Missiles"]
          and not eq["hi_jump_boots"] and not eq["speed_booster"],
          "Morph Ball + Missiles only")

    d = movement.decode_horizontal_magnitude
    check("horizontal plateaus decode",
          d(2, 0xC000) == 2.75 and d(4, 0xC000) == 4.75
          and d(3, 0x6000) == 3.375 and d(0, 0) == 0.0,
          "walk 2.750, dash 4.750, spin air 3.375")

    t = movement.HorizontalSignTracker()
    seq = [t.update(2.75, 0x09),          # walking right
           t.update(3.375, 0x19),         # spin right, dash carry
           t.update(2.875, 0x1A),         # reversal input: sign holds
           t.update(0.5, 0x1A),           # still old direction
           t.update(0.0, 0x1A),           # zero crossing
           t.update(0.75, 0x1A),          # new facing adopted
           t.update(1.375, 0x1A)]         # spin recap
    check("reversal zero-crossing rule",
          seq == [2.75, 3.375, 2.875, 0.5, 0.0, -0.75, -1.375],
          "series %s" % (seq,))

    check("E1/E2 corrections",
          movement.expected_delta(0.0, 1, transition_zero=True) == 1.0
          and movement.expected_delta(2.0, -1, release_decel=True) == -3.0
          and movement.expected_delta(2.75, 1) == 2.75
          and movement.expected_delta(0.0, -1, transition_zero=True) == -1.0,
          "E1 +1.0 transition step; E2 delta = magnitude + 1.0 on release decel")

    dv = movement.decode_vertical_speed
    check("vertical decode",
          dv(0xE000, 0x0004, 1) == -4.875 and dv(0, 0, 0) == 0.0
          and dv(0x8000, 4, 2) == 4.5 and dv(7168, 0, 2) == 0.109375
          and abs(dv(0xF400, 0xFFFF, 1) - 0.046875) < 1e-9,
          "launch -4.875 (int 0x0004 + frac 0xE000, dir up); apex wrap "
          "+0.047; gravity step 0.109375")

    p_stand = movement.predict_jump(profile, moving=False)
    check("predictor standing jump",
          p_stand["launch_vy"] == -4.875
          and abs(p_stand["rise_px"] - 111.094) <= 2.0
          and abs(p_stand["rise_px"] - 111.094) < 0.01
          and p_stand["apex_frame"] == 46
          and p_stand["liftoff_frame"] == 2,
          "rise %.3f px, apex press+%d, liftoff press+%d"
          % (p_stand["rise_px"], p_stand["apex_frame"],
             p_stand["liftoff_frame"]))

    p_move = movement.predict_jump(profile, moving=True)
    check("predictor moving jump (sec.10 tol)",
          p_move["launch_vy"] == -4.875
          and abs(p_move["rise_px"] - 111.094) <= 2.0
          and abs(p_move["apex_frame"] - 45) <= 1
          and p_move["liftoff_frame"] == 1,
          "rise %.3f px, apex press+%d (battery 45, tol 1f)"
          % (p_move["rise_px"], p_move["apex_frame"]))

    p_cut30 = movement.predict_jump(profile, moving=False, release_frame=30)
    p_cut5 = movement.predict_jump(profile, moving=False, release_frame=5)
    check("predictor jump cut (P03)",
          abs(p_cut30["rise_px"] - 95.16) < 0.01 and p_cut30["rise_cut"]
          and abs(p_cut5["rise_px"] - 14.30) < 0.01,
          "release f30 -> %.2f px (battery 95.16); f5 -> %.2f (14.30)"
          % (p_cut30["rise_px"], p_cut5["rise_px"]))

    conv_run = movement.predict_liftoff(profile, 4.75, spin=True)
    conv_walk = movement.predict_liftoff(profile, 2.75, spin=True)
    conv_stand = movement.predict_liftoff(profile, 0.0, spin=True)
    check("liftoff conversion (P04/P06)",
          conv_run["air_speed"] == 3.375
          and conv_run["press_to_liftoff_displacement"] == 8.125
          and conv_walk["air_speed"] == 1.375
          and conv_walk["press_to_liftoff_displacement"] == 4.125
          and conv_stand["press_to_liftoff_displacement"] == 0.0,
          "4.75->3.375 (disp 8.125); 2.75->1.375 (disp 4.125)")

    # attempt writer: append-only JSONL, section 5 schema
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    os.close(fd)
    os.unlink(path)
    try:
        rec = {"attempt_id": "movement-0001", "technique": "standing_jump",
               "profile_revision": profile["calibration_revision"],
               "predicted": {"rise_px": 111.09}, "actual": {"rise_px": 111.09},
               "residual": {"rise_px": 0.0}, "classification": "NONE",
               "suspected_causes": [], "correction_candidate": {},
               "learning_status": "observed",
               "trace_reference": "attempt-0001.trace.json"}
        movement.append_attempt(path, rec)
        movement.append_attempt(path, dict(rec, attempt_id="movement-0002"))
        back = movement.read_attempts(path)
        with open(path, "r", encoding="utf-8") as fh:
            lines = [ln for ln in fh if ln.strip()]
        bad_rejected = False
        try:
            movement.append_attempt(path, {"attempt_id": "x"})
        except movement.AttemptRecordError:
            bad_rejected = True
        check("attempt writer JSONL",
              len(back) == 2 and len(lines) == 2 and bad_rejected
              and back[1]["attempt_id"] == "movement-0002",
              "2 schema-valid lines appended; incomplete record rejected")
    finally:
        if os.path.exists(path):
            os.unlink(path)

    # channel discipline with a stub vision
    class StubCore:
        frame_count = 0

    class StubVision:
        def __init__(self):
            self.core = StubCore()
            self._ram = {movement.A_X: 1600, movement.A_Y: 700}

        def u16(self, off):
            return self._ram.get(off, 0)

        def u8(self, off):
            return 0

        def report(self):
            return {"pose_raw": bytes([0x01] + [0] * 15).hex()}

    session = movement.AttemptSession(
        movement.TelemetryChannel(StubVision()), technique="stub")
    raised_before = raised_after = False
    try:
        session.sample()
    except RuntimeError:
        raised_before = True
    with session.open():
        row = session.sample()
    try:
        session.sample()
    except RuntimeError:
        raised_after = True
    check("channel discipline",
          raised_before and raised_after and row["x"] == 1600.0
          and not session.is_open,
          "sample outside an open attempt raises; inside it reads")


# ---------------------------------------------------------------------------
# live validation (9E9F hall lab, raw core inputs only)
# ---------------------------------------------------------------------------

def navigate_hall(core, v):
    """volt_past_9e9f -> 9F11 top-chamber west door -> 9E9F hall.
    Copied from the P01-P06 / Addendum 29 probes: hold LEFT, shoot
    the door cap open on stall without turning around."""
    core.load_state(PAST)
    core.run_frames(30)
    start_room = v.u16(0x079B)
    last_x, still = v.u16(0x0AF6), 0
    for _ in range(3000):
        core.run_frames(1, {0: {LEFT}})
        if v.u16(0x079B) != start_room:
            break
        x = v.u16(0x0AF6)
        still = still + 1 if x == last_x else 0
        last_x = x
        if still >= 10:
            for _ in range(4):
                core.run_frames(3, {i: {X} for i in range(3)})
                core.run_frames(8)
            still = 0
    else:
        raise RuntimeError("never left room %04X" % start_room)
    for _ in range(600):
        core.run_frames(10)
        if v.u16(0x079B) == 0x9E9F and v.u16(0x0998) == 8:
            break
    core.run_frames(40)


def goto_x(core, v, target):
    for _ in range(900):
        x = v.u16(0x0AF6)
        if x <= target:
            break
        core.run_frames(1, {0: {LEFT}})
    core.run_frames(45)


def step_sampled(core, session, buttons, n):
    for _ in range(n):
        core.run_frames(1, {0: set(buttons)})
        session.sample()


def live_checks(hashes_before):
    from driver import LibretroCore
    from vision import Vision
    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    try:
        core.load_game(ROM)
        v = Vision(core)
        channel = movement.TelemetryChannel(v)

        # standing full-hold jump at col 100 (P01 verified open)
        navigate_hall(core, v)
        goto_x(core, v, 1600)
        start = (v.u16(0x0AF6), v.u16(0x0AFA))
        session = movement.AttemptSession(channel, technique="standing_jump")
        with session.open():
            step_sampled(core, session, set(), 5)
            step_sampled(core, session, {A}, 115)
            step_sampled(core, session, set(), 15)
        s = movement.summarize_trace(session.trace)
        check("live standing jump",
              s["launch_vy"] == -4.875
              and abs(s["rise_px"] - 111.094) <= 2.0,
              "start %s; launch vy %.3f (battery -4.875); rise %.3f px "
              "(battery 111.094, tol 2)" % (start, s["launch_vy"], s["rise_px"]))
        # liftoff timing: press frame is trace index 5 (after 5 idle
        # samples); battery standing liftoff is press+2, tol 1 frame.
        liftoff_offset = None if s["liftoff_frame"] is None \
            else s["liftoff_frame"] - 5
        check("live standing liftoff timing",
              liftoff_offset is not None and abs(liftoff_offset - 2) <= 1,
              "liftoff at press+%s (battery press+2, tol 1f)"
              % (liftoff_offset,))

        # full-run jump: reload, navigate, position east, dash west
        navigate_hall(core, v)
        goto_x(core, v, 1850)
        start = (v.u16(0x0AF6), v.u16(0x0AFA))
        session = movement.AttemptSession(channel, technique="full_run_jump")
        with session.open():
            step_sampled(core, session, {LEFT, B}, 50)
            step_sampled(core, session, {LEFT, B, A}, 115)
            step_sampled(core, session, set(), 15)
        s = movement.summarize_trace(session.trace)
        check("live full-run jump",
              s["launch_vy"] == -4.875
              and abs(s["rise_px"] - 111.094) <= 2.0,
              "start %s; launch vy %.3f (battery -4.875); rise %.3f px "
              "(battery 111.094, tol 2)" % (start, s["launch_vy"], s["rise_px"]))
    finally:
        core.close()
    hashes_after = {p: sha256(os.path.join(BASE, p)) for p in CHECKPOINTS}
    check("checkpoints unchanged (load-only)",
          hashes_after == hashes_before,
          "; ".join("%s %s..." % (os.path.basename(p), h[:8])
                    for p, h in sorted(hashes_after.items())))


def main():
    hashes_before = {p: sha256(os.path.join(BASE, p)) for p in CHECKPOINTS}
    offline_checks()
    live_checks(hashes_before)
    passed = sum(1 for _, ok in results if ok)
    print("MH-1 profiler: %d/%d checks passed" % (passed, len(results)))
    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
