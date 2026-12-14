#!/usr/bin/env python3
"""test_t5_replay.py -- tests for the T5 deterministic replay /
regression facility (Leia Intent Motor Library stage 5;
replay.py). All live, on the real core: replay is a property of
the emulator + intent stack, so there is no stub layer.

Coverage:
  - record -> replay round-trip equality, on two sessions that
    between them exercise T2 (walk_to_x, stop), T3 (jump_arc,
    spin_jump) and T4 (cross_door both directions with
    expect_room asserted);
  - double-replay determinism, the second replay on a FRESH
    core instance (cross-instance determinism);
  - record -> record determinism (two recordings of the same
    stream are identical);
  - save/load round-trip: the recordings banked under
    recordings/ replay from disk;
  - divergence detection: a tampered op argument and a tampered
    recorded outcome are both caught and localised to their
    op index;
  - a mismatched starting state is rejected before a single
    frame runs (no false pass), and an unknown intent in a
    recording is flagged, not executed.

Andy's checkpoints are loaded read-only throughout, never
written. ENERGY stays 99/99 in every recorded session.

Run: python3 test_t5_replay.py   (exit 0 = all pass)
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from driver import LibretroCore  # noqa: E402
from vision import Vision  # noqa: E402
import replay as rp  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(BASE, "bin", "snes9x_libretro.so")
ROM = os.path.join(BASE, "roms",
                   "Super Metroid (Japan, USA) (En,Ja).sfc")
PLATFORM = os.path.join(BASE, "states",
                        "volt_9f11_onplatform_clean.state")
PAST_9E9F = os.path.join(BASE, "states", "volt_past_9e9f.state")
MISSILES = os.path.join(BASE, "states", "volt_missiles_clean.state")
REC_DIR = os.path.join(BASE, "recordings")

PLATFORM_OPS = [
    {"kind": "intent", "name": "walk_to_x", "args": {"target_x": 110}},
    {"kind": "intent", "name": "walk_to_x", "args": {"target_x": 147}},
    {"kind": "intent", "name": "jump_arc", "args": {}},
    {"kind": "intent", "name": "spin_jump",
     "args": {"direction": "LEFT"}},
    {"kind": "intent", "name": "stop", "args": {}},
]

DOOR_OPS = [
    {"kind": "intent", "name": "cross_door",
     "args": {"direction": "LEFT", "expect_room": 0x9E9F}},
    {"kind": "intent", "name": "stop", "args": {}},
    {"kind": "intent", "name": "cross_door",
     "args": {"direction": "RIGHT", "expect_room": 0x9F11}},
    {"kind": "intent", "name": "stop", "args": {}},
]

results = []


def check(name, ok, detail):
    results.append(ok)
    print("CHECK %-42s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


def open_core():
    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    core.load_game(ROM)
    return core, Vision(core)


def main():
    core, vis = open_core()

    # -- platform session: record, re-record, replay twice -----------
    rec_a = rp.record(core, vis, PLATFORM, PLATFORM_OPS)
    statuses = [e["outcome"]["status"] for e in rec_a["ops"]]
    check("record: platform session outcomes",
          statuses == ["ok", "ok", "failed_blocked", "ok", "ok"]
          and rec_a["final"]["energy"] == 99
          and rec_a["final"]["frame_offset"] == 180,
          "statuses=%s final=%s" % (statuses, rec_a["final"]))

    rec_a2 = rp.record(core, vis, PLATFORM, PLATFORM_OPS)
    check("record: re-record is identical",
          rec_a2 == rec_a,
          "two recordings of the same stream, deep-equal")

    v1 = rp.replay(core, vis, rec_a)
    check("replay: platform round-trip passes",
          v1["status"] == "pass" and v1["ops_checked"] == 5
          and not v1["divergences"] and v1["final"] == rec_a["final"],
          "status=%s checked=%d divs=%d"
          % (v1["status"], v1["ops_checked"], len(v1["divergences"])))

    core.close()
    core, vis = open_core()  # fresh instance: cross-instance proof
    v2 = rp.replay(core, vis, rec_a)
    check("replay: second replay, fresh core, passes",
          v2["status"] == "pass" and v2["final"] == rec_a["final"],
          "status=%s final=%s" % (v2["status"], v2["final"]))

    # -- door session ---------------------------------------------------
    rec_b = rp.record(core, vis, PAST_9E9F, DOOR_OPS)
    door_frames = [rec_b["ops"][0]["outcome"]["frames_advanced"],
                   rec_b["ops"][2]["outcome"]["frames_advanced"]]
    check("record: door session outcomes",
          [e["outcome"]["status"] for e in rec_b["ops"]] == ["ok"] * 4
          and door_frames == [242, 236]
          and rec_b["final"]["room"] == 0x9F11
          and rec_b["final"]["energy"] == 99,
          "door frames=%s (Addenda 17/18 values) final=%s"
          % (door_frames, rec_b["final"]))

    v3 = rp.replay(core, vis, rec_b)
    check("replay: door round-trip passes",
          v3["status"] == "pass" and v3["ops_checked"] == 4
          and not v3["divergences"],
          "status=%s checked=%d divs=%d"
          % (v3["status"], v3["ops_checked"], len(v3["divergences"])))

    # -- save / load round-trip (the banked regression artifacts) -------
    os.makedirs(REC_DIR, exist_ok=True)
    path_a = os.path.join(REC_DIR, "t5_platform.session.json")
    path_b = os.path.join(REC_DIR, "t5_doors.session.json")
    rp.save_recording(rec_a, path_a)
    rp.save_recording(rec_b, path_b)
    loaded = rp.load_recording(path_b)
    v4 = rp.replay(core, vis, loaded)
    check("replay: banked recording replays from disk",
          loaded == rec_b and v4["status"] == "pass",
          "loaded==recorded: %s, verdict=%s"
          % (loaded == rec_b, v4["status"]))

    # -- divergence detection -------------------------------------------
    tampered = copy.deepcopy(rec_a)
    tampered["ops"][0]["args"]["target_x"] = 140
    v5 = rp.replay(core, vis, tampered)
    check("divergence: tampered op argument caught",
          v5["status"] == "diverged" and v5["divergences"]
          and v5["divergences"][0]["index"] == 0,
          "status=%s first=%s"
          % (v5["status"],
             v5["divergences"][0] if v5["divergences"] else None))

    tampered2 = copy.deepcopy(rec_a)
    tampered2["ops"][1]["outcome"]["status"] = "failed_budget"
    v6 = rp.replay(core, vis, tampered2)
    check("divergence: tampered outcome caught",
          v6["status"] == "diverged"
          and any(d["index"] == 1 and d["field"] == "status"
                  for d in v6["divergences"]),
          "status=%s divs=%s" % (v6["status"], v6["divergences"][:2]))

    bad_op = copy.deepcopy(rec_b)
    # T6 note (14 Dec 2026): this fixture originally used "morph"
    # as the unbuilt intent; T6 BUILT morph, so the fixture now
    # uses a name that is still unbuilt. The check's semantics
    # are unchanged: an unknown intent is flagged, not run.
    bad_op["ops"][1]["name"] = "moonwalk"  # unbuilt
    v7 = rp.replay(core, vis, bad_op)
    check("divergence: unknown intent flagged, not run",
          v7["status"] == "diverged"
          and any(d["index"] == 1 and d["field"] == "__execute__"
                  for d in v7["divergences"]),
          "status=%s divs=%s" % (v7["status"], v7["divergences"][:1]))

    # -- mismatched starting state: rejected, zero frames ---------------
    before = core.frame_count
    v8 = rp.replay(core, vis, rec_a, state_path=MISSILES)
    check("mismatch: wrong state rejected, nothing ran",
          v8["status"] == "rejected_state_mismatch"
          and v8["ops_checked"] == 0
          and core.frame_count == before,
          "status=%s frames %d -> %d"
          % (v8["status"], before, core.frame_count))

    v9 = rp.replay(core, vis, {"format": "volt-replay", "version": 999})
    check("mismatch: unknown recording version rejected",
          v9["status"] == "rejected_invalid_recording",
          "status=%s" % v9["status"])

    core.close()
    passed = sum(results)
    print("T5 REPLAY: %d/%d checks passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
