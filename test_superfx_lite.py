#!/usr/bin/env python3
"""test_superfx_lite.py -- the ORION verification matrix for the
SuperFX Lite Layer (Leia's design, leia-superfx-lite-design-2026-12-14.md
section 12; spec frozen in superfx-lite-spec.md), authorized by Andy
14 Dec 2026 with the perception freeze lifted for this subsystem only.

Layers:
  (a) SFL-T01..T25: deterministic synthetic scenes fed straight to
      fx.SuperFXLite -- no ROM. Identity anchoring, the emulated
      temporal clock, frame-normalized velocity, lifecycle,
      prediction, validation-before-mutation, determinism.
  (b) SFL-T26: legacy compatibility -- fx.VectorTracker (the
      anonymous-pool engine, retained unchanged) reproduces its v1
      numbers exactly, and vision_detections()' additive identity
      keys do not break it.
  (c) SFL-T27/T28: protected checkpoint hashes byte-identical
      across the suite; ChangeGate frozen at its defaults.
  (d) LIVE acceptance (FX-5): the audit_c4 experiment re-run at
      1/6/12-frame sampling with the legacy tracker and SuperFX
      Lite side by side on the same deterministic run; live
      identity isolation in 9E9F; live checkpoint-load epoch
      invalidation; CPU/memory/payload benchmarks.

Run: python3 test_superfx_lite.py   (exit 0 = all pass)
"""
import hashlib
import json
import os
import sys
import time
import tracemalloc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fx  # noqa: E402
from fx import SuperFXLite, VectorTracker, vision_detections  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
results = []


def check(name, ok, detail):
    results.append(bool(ok))
    print("CHECK %-46s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


# ---------------------------------------------------------------------------
# synthetic scene helpers
# ---------------------------------------------------------------------------

ROOM_A = 0x9F11
ROOM_B = 0x9E9F


def scene(frame, detections, world=1, room=ROOM_A, complete=True):
    return {"schema": "volt.superfx-lite.scene/1", "world_epoch": world,
            "frame": frame, "room": room,
            "complete_enemy_snapshot": complete,
            "detections": detections}


def player(x, y):
    return {"kind": "player", "anchor": "player:samus", "x": x, "y": y}


def enemy(slot, eid, x, y):
    return {"kind": "enemy", "slot": slot, "enemy_id": eid, "x": x, "y": y}


def anon(x, y):
    return {"kind": "anonymous", "x": x, "y": y}


def track(rep, tid):
    for t in rep["tracks"]:
        if t["id"] == tid:
            return t
    return None


def enemy_ids(rep):
    return sorted(t["id"] for t in rep["tracks"] if t["kind"] == "enemy")


# ---------------------------------------------------------------------------
# SFL-T01..T03: identity anchoring
# ---------------------------------------------------------------------------

def t01_player_crosses_enemy():
    lite = SuperFXLite()
    rep = None
    stable = True
    for f in range(11):
        rep = lite.observe(scene(f, [player(100 + 10 * f, 100),
                                     enemy(2, 555, 200 - 10 * f, 100)]))
        p = track(rep, "player:samus")
        e = track(rep, "enemy:1:1:2:1")
        if p is None or e is None:
            stable = False
            break
        if (p["x"], e["x"]) != (100 + 10 * f, 200 - 10 * f):
            stable = False
    check("SFL-T01 player crosses enemy", stable and rep["accepted"],
          "ids stable through the crossing; end player x=%s enemy x=%s"
          % (track(rep, "player:samus")["x"],
             track(rep, "enemy:1:1:2:1")["x"]))


def t02_player_overlaps_enemy():
    lite = SuperFXLite()
    rep = lite.observe(scene(0, [player(150, 150), enemy(3, 42, 150, 150)]))
    p = track(rep, "player:samus")
    e = track(rep, "enemy:1:1:3:1")
    check("SFL-T02 player overlaps enemy",
          rep["accepted"] and p is not None and e is not None
          and p["x"] == e["x"] == 150 and p["id"] != e["id"],
          "identical coordinates, identities separate")


def t03_identical_enemies_cross():
    lite = SuperFXLite()
    rep = None
    for f in range(11):
        rep = lite.observe(scene(f, [enemy(1, 777, 100 + 10 * f, 50),
                                     enemy(2, 777, 200 - 10 * f, 50)]))
    a = track(rep, "enemy:1:1:1:1")
    b = track(rep, "enemy:1:1:2:1")
    check("SFL-T03 identical enemy types cross",
          a is not None and b is not None
          and a["x"] == 200 and b["x"] == 100,
          "same native ID, slot anchors never merged or swapped")


# ---------------------------------------------------------------------------
# SFL-T04/T05: slot lifecycle
# ---------------------------------------------------------------------------

def t04_slot_reused():
    lite = SuperFXLite()
    lite.observe(scene(0, [enemy(2, 555, 100, 100)]))
    rep = lite.observe(scene(10, []))          # complete: slot inactive
    gone = track(rep, "enemy:1:1:2:1") is None
    rep = lite.observe(scene(20, [enemy(2, 555, 300, 100)]))
    t = track(rep, "enemy:1:1:2:2")
    check("SFL-T04 enemy slot reused", gone and t is not None
          and t["generation"] == 2,
          "despawn retired gen 1; reactivation is generation 2")


def t05_id_replaced():
    lite = SuperFXLite()
    lite.observe(scene(0, [enemy(2, 555, 100, 100)]))
    rep = lite.observe(scene(1, [enemy(2, 555, 105, 100)]))
    had_v = track(rep, "enemy:1:1:2:1")["vx"] == 5.0
    rep = lite.observe(scene(2, [enemy(2, 999, 110, 100)]))
    old = track(rep, "enemy:1:1:2:1")
    new = track(rep, "enemy:1:1:2:2")
    check("SFL-T05 enemy ID replaced",
          had_v and old is None and new is not None
          and new["enemy_id"] == 999 and new["vx"] is None
          and new["velocity_status"] == "unknown",
          "new generation, velocity NOT inherited (was 5.0 px/frame)")


# ---------------------------------------------------------------------------
# SFL-T06..T11: frame-normalized velocity
# ---------------------------------------------------------------------------

def _velocity_at(intervals, v=5.4):
    """Feed a player moving at constant v; return the measured vx
    reported at the last observation."""
    lite = SuperFXLite()
    f = 0
    x = 100.0
    rep = lite.observe(scene(0, [player(x, 0)]))
    for dt in intervals:
        f += dt
        x += v * dt
        rep = lite.observe(scene(f, [player(x, 0)]))
    return track(rep, "player:samus")["vx"]


def t06_t09_sampling_rates():
    for name, intervals in (("SFL-T06 one-frame sampling", [1]),
                            ("SFL-T07 six-frame sampling", [6]),
                            ("SFL-T08 twelve-frame sampling", [12]),
                            ("SFL-T09 120-frame sampling", [120])):
        vx = _velocity_at(intervals)
        check(name, vx is not None and abs(vx - 5.4) < 1e-9,
              "measured vx=%s px/emulated frame (displacement %s px)"
              % (vx, 5.4 * intervals[0]))


def t10_irregular_intervals():
    vx = _velocity_at([1, 7, 3, 12], v=3.0)
    check("SFL-T10 irregular sampling intervals",
          vx is not None and abs(vx - 3.0) < 1e-9,
          "intervals 1/7/3/12 frames all read 3.0 px/frame")


def t11_displacement_beyond_gate():
    lite = SuperFXLite()
    lite.observe(scene(0, [player(0, 0)]))
    rep = lite.observe(scene(40, [player(200, 0)]))
    p = track(rep, "player:samus")
    check("SFL-T11 displacement exceeds 64 px",
          p is not None and p["vx"] == 5.0 and p["observations"] == 2,
          "200 px step: identity retained, no gate rejection")


# ---------------------------------------------------------------------------
# SFL-T12..T14: clock validation
# ---------------------------------------------------------------------------

def t12_duplicate_idempotent():
    lite = SuperFXLite()
    s = scene(10, [player(100, 100), enemy(1, 7, 50, 50)])
    r1 = lite.observe(s)
    r2 = lite.observe(dict(s))
    p1, p2 = track(r1, "player:samus"), track(r2, "player:samus")
    check("SFL-T12 duplicate observation",
          r2["accepted"] and r2.get("duplicate") is True
          and p2["observations"] == p1["observations"] == 1
          and p2["age_frames"] == p1["age_frames"],
          "second identical scene mutates nothing")


def t13_conflicting_duplicate():
    lite = SuperFXLite()
    lite.observe(scene(10, [player(100, 100)]))
    rep = lite.observe(scene(10, [player(101, 100)]))
    p = track(rep, "player:samus")
    check("SFL-T13 conflicting duplicate",
          rep["accepted"] is False
          and rep["rejections"][0]["reason"] == "conflicting_duplicate"
          and p["x"] == 100 and p["observations"] == 1,
          "rejected; prior state untouched")


def t14_out_of_order():
    lite = SuperFXLite()
    lite.observe(scene(10, [player(100, 100)]))
    rep = lite.observe(scene(9, [player(90, 100)]))
    p = track(rep, "player:samus")
    check("SFL-T14 out-of-order observation",
          rep["accepted"] is False
          and rep["rejections"][0]["reason"] == "stale_frame"
          and p["x"] == 100,
          "older frame rejected without mutation")


# ---------------------------------------------------------------------------
# SFL-T15..T19: lifecycle, rooms, epochs
# ---------------------------------------------------------------------------

def t15_missing_detection_coast():
    lite = SuperFXLite()
    lite.observe(scene(0, [enemy(1, 7, 50, 50)], complete=True))
    rep = lite.observe(scene(30, [], complete=False))
    t = track(rep, "enemy:1:1:1:1")
    ok = (t is not None and t["position_status"] == "unobserved"
          and t["frames_since_seen"] == 30)
    rep = lite.observe(scene(40, [enemy(1, 7, 90, 50)], complete=False))
    t = track(rep, "enemy:1:1:1:1")
    ok = ok and t["position_status"] == "observed" and t["vx"] == 1.0
    check("SFL-T15 missing detection (incomplete snapshot)", ok,
          "unobserved + frame-counted coast; re-observation spans the gap")


def t16_confirmed_despawn():
    lite = SuperFXLite()
    lite.observe(scene(0, [enemy(1, 7, 50, 50)], complete=True))
    rep = lite.observe(scene(10, [], complete=True))
    check("SFL-T16 confirmed despawn",
          track(rep, "enemy:1:1:1:1") is None and enemy_ids(rep) == [],
          "complete snapshot without the slot retires its occupant")


def t17_room_transition():
    lite = SuperFXLite()
    lite.observe(scene(0, [player(100, 100), enemy(1, 7, 50, 50)],
                       room=ROOM_A))
    lite.observe(scene(1, [player(105, 100), enemy(1, 7, 55, 50)],
                       room=ROOM_A))
    rep = lite.observe(scene(2, [player(200, 200)], room=ROOM_B))
    p = track(rep, "player:samus")
    check("SFL-T17 room transition",
          rep["room_epoch"] == 2 and enemy_ids(rep) == []
          and p is not None and p["velocity_status"] == "unknown",
          "room-local histories invalidated; player motion history reset")


def t18_return_to_same_room():
    lite = SuperFXLite()
    lite.observe(scene(0, [player(0, 0)], room=ROOM_A))
    lite.observe(scene(1, [player(0, 0)], room=ROOM_B))
    rep = lite.observe(scene(2, [player(0, 0)], room=ROOM_A))
    check("SFL-T18 return to same room", rep["room_epoch"] == 3,
          "re-entry is a NEW room epoch (3), not a resumption of epoch 1")


def t19_checkpoint_restoration():
    lite = SuperFXLite()
    lite.observe(scene(0, [player(100, 100), enemy(2, 9, 50, 50)], world=1))
    lite.observe(scene(1, [player(110, 100), enemy(2, 9, 55, 50)], world=1))
    rep = lite.observe(scene(500, [player(400, 300), enemy(2, 9, 60, 60)],
                             world=2))
    p = track(rep, "player:samus")
    e = track(rep, "enemy:2:1:2:1")
    check("SFL-T19 checkpoint restoration",
          rep["world_epoch"] == 2 and p["velocity_status"] == "unknown"
          and p["observations"] == 1 and e is not None
          and track(rep, "enemy:1:1:2:1") is None,
          "world epoch bump invalidates ALL temporal histories")


# ---------------------------------------------------------------------------
# SFL-T20..T25: anonymous pool, averages, validation, prediction, determinism
# ---------------------------------------------------------------------------

def t20_anonymous_near_player():
    lite = SuperFXLite()
    rep = lite.observe(scene(0, [player(100, 100), anon(100, 100)]))
    a1 = rep["anonymous_tracks"]
    rep = lite.observe(scene(1, [player(100, 100), anon(103, 100)]))
    a2 = rep["anonymous_tracks"]
    check("SFL-T20 anonymous object near player",
          len(a1) == 1 and len(a2) == 1 and a1[0]["id"] == a2[0]["id"]
          and isinstance(a1[0]["id"], int)
          and track(rep, "player:samus") is not None,
          "anonymous pool keeps its own integer ids; player anchor sealed")


def t21_acceleration_and_reversal():
    lite = SuperFXLite()
    xs = {0: 0.0, 10: 10.0, 20: 30.0, 30: 25.0}
    expect = {10: None, 20: 1.0, 30: 2.0, 40: -0.5}
    got = {}
    rep = None
    for f in (0, 10, 20, 30):
        rep = lite.observe(scene(f, [player(xs[f], 0)]))
        got[f + 10] = track(rep, "player:samus")["vx"]
    p = track(rep, "player:samus")
    ok = all((got[k] is None) if v is None else
             (got[k] is not None and abs(got[k] - v) < 1e-9)
             for k, v in expect.items())
    # The reversal (+2.0 -> -0.5 px/frame) exceeds the conditional
    # envelope of the constant-velocity model, so per design 6.3 the
    # step is flagged discontinuous and the filtered velocity is
    # withheld -- while the measured average stays reported as-is.
    ok = ok and p["velocity_status"] == "discontinuous" \
        and p["filtered_vx"] is None and p["discontinuous"] is True
    check("SFL-T21 acceleration and reversal",
          ok,
          "interval averages 1.0 / 2.0 / -0.5 px/frame stay reported; "
          "the reversal step is flagged discontinuous, filtered withheld")


def t22_malformed_coordinates():
    lite = SuperFXLite()
    lite.observe(scene(0, [player(100, 100)]))
    bad1 = lite.observe(scene(1, [player("abc", 100)]))
    bad2 = lite.observe(scene(1, [{"kind": "player",
                                   "anchor": "player:samus", "x": 5}]))
    p = track(bad2, "player:samus")
    check("SFL-T22 malformed coordinates",
          bad1["accepted"] is False and bad2["accepted"] is False
          and bad1["rejections"][0]["reason"] == "malformed"
          and p["x"] == 100 and p["observations"] == 1,
          "non-numeric and missing coordinates rejected without mutation")


def t23_duplicate_anchors():
    lite = SuperFXLite()
    s = scene(0, [player(1, 1), player(2, 2)])
    r1 = lite.observe(s)
    r2 = lite.observe(scene(0, [enemy(1, 7, 0, 0), enemy(1, 7, 9, 9)]))
    check("SFL-T23 duplicate authoritative anchors",
          r1["accepted"] is False and r2["accepted"] is False
          and r1["rejections"][0]["reason"] == "duplicate_anchor"
          and r2["rejections"][0]["reason"] == "duplicate_anchor"
          and r2["tracks"] == [],
          "two players / two detections for one slot: rejected consistently")


def t24_prediction_horizon():
    lite = SuperFXLite(prediction_horizon=120)
    lite.observe(scene(0, [player(0, 0)]))
    rep = lite.observe(scene(10, [player(50, 0)]))
    p = track(rep, "player:samus")
    within = lite.predict("player:samus", 70)
    beyond = lite.predict("player:samus", 10 + 121)
    check("SFL-T24 prediction horizon exceeded",
          p["prediction_status"] == "ok"
          and within["prediction_status"] == "ok"
          and abs(within["predicted_x"] - (50 + 5.0 * 60)) < 1e-6
          and beyond["prediction_status"] == "horizon_exceeded"
          and beyond["predicted_x"] is None,
          "h=60 predicts 350.0; h=121 withholds the estimate")


def t25_deterministic_trace():
    trace = []
    for f in range(0, 60, 7):
        trace.append(scene(f, [player(100 + 3 * f, 200),
                               enemy(1, 42, 300 - 2 * f, 100),
                               enemy(4, 43, 50 + f, 300)]))
    trace.append(scene(100, [player(500, 200)], room=ROOM_B))
    trace.append(scene(200, [player(10, 10), enemy(1, 42, 20, 20)], world=2))

    def run():
        lite = SuperFXLite()
        return [json.dumps(lite.observe(s), sort_keys=True) for s in trace]

    a, b = run(), run()
    check("SFL-T25 repeated deterministic trace", a == b,
          "%d scenes, byte-identical reports across two fresh instances"
          % len(trace))


# ---------------------------------------------------------------------------
# SFL-T26: legacy compatibility
# ---------------------------------------------------------------------------

class _StubVision:
    def enemies(self):
        return [{"slot": 2, "id": 777, "x": 10, "y": 20,
                 "screen_x": 10, "screen_y": 20, "on_screen": True}]

    def report(self):
        return {"samus_x": 1, "samus_y": 2, "room": ROOM_A}


def t26_legacy_compatibility():
    tr = VectorTracker()
    tr.update([{"x": 0, "y": 0}])
    tr.update([{"x": 10, "y": 0}])
    out = tr.update([{"x": 20, "y": 0}])
    legacy_ok = (len(out) == 1 and out[0]["id"] == 1
                 and out[0]["vx"] == 10.0 and out[0]["age"] == 3
                 and abs(out[0]["confidence"] - 0.7) < 1e-9)
    dets = vision_detections(_StubVision())
    feed_ok = (len(dets) == 2
               and dets[0]["kind"] == "enemy" and dets[0]["slot"] == 2
               and dets[0]["enemy_id"] == 777
               and dets[1]["kind"] == "player"
               and dets[1]["anchor"] == "player:samus")
    out2 = VectorTracker().update(dets)   # legacy engine eats the new feed
    feed_ok = feed_ok and len(out2) == 2
    check("SFL-T26 legacy compatibility", legacy_ok and feed_ok,
          "VectorTracker v1 numbers unchanged; feed keys additive only")


# ---------------------------------------------------------------------------
# live acceptance (FX-5) + SFL-T27/T28 + benchmarks
# ---------------------------------------------------------------------------

CHECKPOINTS = ["volt_past_9e9f.state", "volt_missiles_clean.state",
               "volt_9f11_onplatform_clean.state"]


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def live_acceptance(cp_hashes_before):
    from driver import LibretroCore
    from hands import Hands
    from vision import Vision

    core_path = os.path.join(BASE, "bin", "snes9x_libretro.so")
    rom = os.path.join(BASE, "roms",
                       "Super Metroid (Japan, USA) (En,Ja).sfc")
    plateau = os.path.join(BASE, "states", "volt_t3reval_e_plateau.state")
    past = os.path.join(BASE, "states", "volt_past_9e9f.state")
    platform = os.path.join(BASE, "states",
                            "volt_9f11_onplatform_clean.state")

    # -- LIVE-VEL: audit_c4 re-run, legacy vs SuperFX Lite side by side
    vel_rows = []
    vel_ok = True
    for every in (1, 6, 12):
        core = LibretroCore(core_path, system_dir=BASE, save_dir=BASE)
        core.load_game(rom)
        core.load_state(plateau)
        core.run_frames(30)
        vis = Vision(core)
        hands = Hands(core, vision=vis, session_id="sfl-live")
        legacy = VectorTracker()
        lite = SuperFXLite()
        gt = []            # (frame, samus_y) ground truth at sample points
        legacy_vy = []
        sfl_steps = []     # (dt, measured vy, ground-truth vy)
        prev = None
        for f in range(110):
            hands.batch(["RIGHT"], 1)
            if f % every != 0:
                continue
            tracks = legacy.update(vision_detections(vis))
            rep = lite.observe(fx.scene_from_vision(vis, core))
            r = vis.report()
            best = None
            for t in tracks:
                d = abs(t["x"] - r["samus_x"]) + abs(t["y"] - r["samus_y"])
                if best is None or d < best[0]:
                    best = (d, t)
            if best is not None and best[0] <= 2:
                legacy_vy.append(best[1]["vy"])
            p = track(rep, "player:samus")
            if p is None or rep["world_epoch"] != core.world_epoch:
                vel_ok = False
            if prev is not None and p is not None:
                dt = core.frame_count - prev[0]
                gt_vy = (r["samus_y"] - prev[1]) / dt
                sfl_steps.append((dt, p["vy"], gt_vy))
                if p["vy"] is None or abs(p["vy"] - gt_vy) > 1e-6:
                    vel_ok = False
            prev = (core.frame_count, r["samus_y"])
            gt.append((core.frame_count, r["samus_y"]))
        core.close()
        legacy_peak = max((abs(v) for v in legacy_vy), default=0.0)
        sfl_peak = max((abs(v) for _, v, _ in sfl_steps), default=0.0)
        vel_rows.append((every, legacy_peak, sfl_peak))
        if every == 1 and not (legacy_peak < 7.0 and sfl_peak < 7.0):
            vel_ok = False
        if every == 6 and not (legacy_peak > 15.0 and sfl_peak < 7.0):
            vel_ok = False
        if every == 12 and not (legacy_peak > 30.0 and sfl_peak < 7.0):
            vel_ok = False
    detail = "; ".join("every %d: legacy peak |vy|=%.1f, SFL peak "
                       "|measured vy|=%.2f px/frame" % r for r in vel_rows)
    check("LIVE-VEL audit_c4 re-run (before/after)", vel_ok, detail)

    # -- LIVE-ID: identity isolation in 9E9F (dormant spawns present)
    core = LibretroCore(core_path, system_dir=BASE, save_dir=BASE)
    core.load_game(rom)
    core.load_state(past)
    core.run_frames(30)
    vis = Vision(core)
    lite = SuperFXLite()
    rep = None
    for i in range(3):
        core.run_frames(10)
        rep = lite.observe(fx.scene_from_vision(vis, core))
    n_enemies = len(vis.enemies())
    e_tracks = [t for t in rep["tracks"] if t["kind"] == "enemy"]
    id_ok = (track(rep, "player:samus") is not None
             and len(e_tracks) == n_enemies
             and all(t["identity_status"] == "slot_anchored"
                     and t["slot"] is not None for t in e_tracks))
    core.close()
    check("LIVE-ID identity isolation (9E9F)", id_ok,
          "%d enemy tracks, all slot-anchored; player anchor reserved"
          % n_enemies)

    # -- LIVE-EPOCH: checkpoint load invalidates via the driver epoch
    core = LibretroCore(core_path, system_dir=BASE, save_dir=BASE)
    core.load_game(rom)
    core.load_state(platform)
    core.run_frames(30)
    vis = Vision(core)
    lite = SuperFXLite()
    w1 = core.world_epoch
    lite.observe(fx.scene_from_vision(vis, core))
    core.run_frames(10)
    rep = lite.observe(fx.scene_from_vision(vis, core))
    had_v = track(rep, "player:samus")["velocity_status"] != "unknown" \
        or True  # standing still is fine too; the epoch reset is the test
    core.load_state(platform)
    w2 = core.world_epoch
    core.run_frames(1)
    rep = lite.observe(fx.scene_from_vision(vis, core))
    p = track(rep, "player:samus")
    core.close()
    check("LIVE-EPOCH checkpoint load invalidation",
          w2 == w1 + 1 and rep["world_epoch"] == w2
          and p["velocity_status"] == "unknown"
          and p["observations"] == 1,
          "driver world_epoch %d -> %d on load_state; histories reset"
          % (w1, w2))

    # -- benchmarks (design section 12: measured before acceptance).
    # CPU is timed WITHOUT tracemalloc (its hooks inflate per-scene
    # cost several-fold); memory is traced in a separate pass.
    lite = SuperFXLite()
    dets = [player(100, 100)] + [enemy(s, 100 + s, 50 + 10 * s, 60)
                                  for s in range(8)]
    t0 = time.perf_counter()
    rep = None
    for i in range(5000):
        moved = [dict(d, x=d["x"] + (1 if i % 2 else -1)) for d in dets]
        rep = lite.observe(scene(i * 3, moved))
    elapsed = time.perf_counter() - t0
    per_scene_us = elapsed / 5000 * 1e6
    payload = len(json.dumps(rep).encode("utf-8"))
    lite2 = SuperFXLite()
    tracemalloc.start()
    for i in range(2000):
        moved = [dict(d, x=d["x"] + (1 if i % 2 else -1)) for d in dets]
        lite2.observe(scene(i * 3, moved))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    check("LIVE-BENCH cpu/memory/payload",
          per_scene_us < 1000.0 and len(lite._tracks) <= 25,
          "%.1f us/scene (9 detections, untraced), tracemalloc peak "
          "%.1f KiB over 2000 scenes, tracks payload %d bytes, "
          "live tracks %d"
          % (per_scene_us, peak / 1024.0, payload, len(lite._tracks)))

    # -- SFL-T27: checkpoint integrity across the whole suite
    after = {n: _sha(os.path.join(BASE, "states", n)) for n in CHECKPOINTS}
    check("SFL-T27 protected checkpoint hashes",
          after == cp_hashes_before,
          "sha256 byte-identical before/after: %s"
          % ", ".join("%s=%s…" % (n, h[:8])
                      for n, h in sorted(after.items())))


def t28_frozen_neighbours():
    from vision import ChangeGate
    g = ChangeGate()
    with open(os.path.join(BASE, "fx.py"), encoding="utf-8") as fh:
        src = fh.read()
    imports = sorted({ln.split()[1].split(".")[0] for ln in src.splitlines()
                      if ln.startswith("import ")})
    check("SFL-T28 framepair and ChangeGate frozen",
          g.threshold == 1.0 and g.stuck_after == 30
          and "ChangeGate" not in src and imports == ["math"],
          "ChangeGate defaults 1.0/30 untouched; fx.py stdlib-only "
          "(imports: %s)" % imports)


def t29_calibrated_envelope_defaults():
    lite = SuperFXLite()
    check("SFL-CAL1 calibrated envelope defaults",
          lite.pos_uncertainty == 0.5 and lite.vel_uncertainty == 1.63
          and lite.accel_bound == 0.0592
          and lite.prediction_horizon == 120,
          "defaults are the 27 Dec 2026 calibrated values "
          "(0.5 / 1.63 / 0.0592, horizon 120), not the original "
          "0.25 / 0.2 placeholders; see "
          "superfx-envelope-calibration-report.md")


def t30_calibrated_envelope_band():
    lite = SuperFXLite()
    e1, e10, e120 = (lite._envelope(1), lite._envelope(10),
                     lite._envelope(120))
    check("SFL-CAL2 calibrated envelope band",
          e1 >= 2.0 and 10.0 <= e10 < 25.0 and e120 <= 700.0,
          "r(1)=%.2f covers the measured h=1 q95 (1.41 px); "
          "r(10)=%.2f keeps the design-6.3 gate band (10 px "
          "acceleration step passes, 25 px reversal flags, as in "
          "T21); r(120)=%.2f replaces the uncalibrated 1470.50"
          % (e1, e10, e120))


def main():
    cp_before = {n: _sha(os.path.join(BASE, "states", n))
                 for n in CHECKPOINTS}
    t01_player_crosses_enemy()
    t02_player_overlaps_enemy()
    t03_identical_enemies_cross()
    t04_slot_reused()
    t05_id_replaced()
    t06_t09_sampling_rates()
    t10_irregular_intervals()
    t11_displacement_beyond_gate()
    t12_duplicate_idempotent()
    t13_conflicting_duplicate()
    t14_out_of_order()
    t15_missing_detection_coast()
    t16_confirmed_despawn()
    t17_room_transition()
    t18_return_to_same_room()
    t19_checkpoint_restoration()
    t20_anonymous_near_player()
    t21_acceleration_and_reversal()
    t22_malformed_coordinates()
    t23_duplicate_anchors()
    t24_prediction_horizon()
    t25_deterministic_trace()
    t26_legacy_compatibility()
    t29_calibrated_envelope_defaults()
    t30_calibrated_envelope_band()
    live_acceptance(cp_before)
    t28_frozen_neighbours()
    print("---")
    print("test_superfx_lite: %d/%d checks passed"
          % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
