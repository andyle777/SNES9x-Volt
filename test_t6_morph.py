#!/usr/bin/env python3
"""test_t6_morph.py -- tests for the T6 intent primitives
(Leia Intent Motor Library, post-T5 stage proposed by Leia in
leia-review-2026-12-14.md and authorized by Andy, 14 Dec 2026):
morph / unmorph / roll_to_x, the replay integration, and the
contact-physics discriminator experiment's durable assertions.

Two layers:
  (a) contract logic, on a stub morph world (no ROM) whose
      transformation rules are the measured ones: DOWN press
      edge standing -> crouch -> ball; UP press edge ball ->
      crouch -> standing; a low ceiling makes the UP edge in
      ball form a no-op (the game's headroom refusal); the
      ball rolls at 3 px/frame while driven.
  (b) live, on the real core (Andy's checkpoints loaded
      read-only, never written): morph/unmorph verification on
      the 9F11 top floor; a flat roll both ways; a slope roll
      that must NOT read as a fall; the airborne composition
      (wall_jump, then morph() at its apex); a replay
      round-trip of a morph session; the contact-physics
      sampling assertions (Leia's collision bytes are 0 at
      every intent-terminal sample; the native Y speed grows
      on the same curve down a slope and in free fall); the
      Floor B airborne-morph attempt (composition proven, the
      crossing NOT claimed -- she lands as a ball below the
      cap, room unchanged); and the full 9E9F row-44 tunnel
      traversal from volt_past_9e9f.state: navigate, clear the
      (76,44) tile with crouched shots (the original run's own
      step), morph, mid-tunnel unmorph refused
      (failed_no_headroom), roll east, unmorph standing at the
      east end. ENERGY stays 99/99.

Run: python3 test_t6_morph.py   (exit 0 = all pass)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from driver import LibretroCore  # noqa: E402
from hands import Hands  # noqa: E402
from vision import Vision  # noqa: E402
import replay as rp  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(BASE, "bin", "snes9x_libretro.so")
ROM = os.path.join(BASE, "roms",
                   "Super Metroid (Japan, USA) (En,Ja).sfc")
PAST = os.path.join(BASE, "states", "volt_past_9e9f.state")
PLATFORM = os.path.join(BASE, "states",
                        "volt_9f11_onplatform_clean.state")
PLATEAU = os.path.join(BASE, "states",
                       "volt_t3reval_e_plateau.state")
results = []


def check(name, ok, detail):
    results.append(ok)
    print("CHECK %-42s %s  %s" % (name, "PASS" if ok else "FAIL",
                                  detail))


# ---------------------------------------------------------------------------
# (a) stub morph world
# ---------------------------------------------------------------------------


class MorphWorld:
    """The measured transformation rules (see module docstring).
    y is the centre: standing 200, crouch 205 (+5), ball 214
    (+14) on the same floor. slope: y gains slope px per DRIVEN
    frame in ball form (grounded terrain). fall_after: once x
    passes it, y gains 6 px on EVERY frame (a genuine fall at
    the measured terminal rate)."""

    Y = {"standing": 200, "crouch": 205, "ball": 214}
    MOVE = {"standing": 0, "crouch": 5, "ball": 4}
    YRAD = {"standing": 21, "crouch": 16, "ball": 7}

    def __init__(self, x=100, form="standing", ceiling_low=False,
                 wall_x=None, slope=0, fall_after=None):
        self.x = float(x)
        self.form = form
        self.ceiling_low = ceiling_low
        self.wall_x = wall_x
        self.slope = slope        # px per terrain step (see step())
        self.fall_after = fall_after
        self.y_off = 0
        self.driven = 0
        self.falling = False
        self.prev = set()

    @property
    def move(self):
        return self.MOVE[self.form]

    @property
    def yrad(self):
        return self.YRAD[self.form]

    @property
    def y(self):
        return self.Y[self.form] + self.y_off

    def step(self, buttons):
        b = set(buttons)
        if "DOWN" in b and "DOWN" not in self.prev:
            if self.form == "standing":
                self.form = "crouch"
            elif self.form == "crouch":
                self.form = "ball"
        if "UP" in b and "UP" not in self.prev:
            if self.form == "ball" and not self.ceiling_low:
                self.form = "crouch"
            elif self.form == "crouch":
                self.form = "standing"
        if self.form == "ball":
            if "RIGHT" in b:
                self.x += 3
            elif "LEFT" in b:
                self.x -= 3
            if self.wall_x is not None:
                self.x = min(self.x, self.wall_x)
            if self.slope and ("RIGHT" in b or "LEFT" in b):
                # terrain descends in steps, as the game's
                # slopes quantise: level reads between steps,
                # a small drop at each step (4 px per 8 driven
                # frames at slope=4 -- under the 5 px/frame
                # free-fall rate at every read interval)
                self.driven += 1
                if self.driven % 8 == 0:
                    self.y_off += self.slope
        if self.fall_after is not None and self.x > self.fall_after:
            self.falling = True
        if self.falling:
            self.y_off += 6
        self.prev = b


class MorphCore:
    def __init__(self, world):
        self.frame_count = 0
        self.world = world

    def hold(self, buttons, frames):
        for _ in range(frames):
            self.world.step(buttons)
            self.frame_count += 1


class MorphVision:
    def __init__(self, world):
        self.world = world

    def report(self):
        w = self.world
        pose = bytes([0x01, 0x00, 0x08, w.move] + [0x00] * 12)
        return {"samus_x": int(w.x), "samus_y": int(w.y),
                "pose_raw": pose.hex()}

    def u8(self, off):
        if off == 0x0A1F:
            return self.world.move
        if off == 0x0B00:
            return self.world.yrad
        return 0

    def u16(self, off):
        return 0


def stub_hands(**kw):
    world = MorphWorld(**kw)
    core = MorphCore(world)
    return Hands(core, vision=MorphVision(world)), core, world


def stub_tests():
    # no vision -> rejected_invalid, zero frames (all three)
    core = MorphCore(MorphWorld())
    h = Hands(core, vision=None)
    rs = [h.morph(), h.unmorph(), h.roll_to_x(150)]
    check("stub: no vision rejected",
          all(r["status"] == "rejected_invalid"
              and r["frames_advanced"] == 0 for r in rs)
          and core.frame_count == 0,
          "statuses=%s" % [r["status"] for r in rs])

    # bad args -> rejected_invalid
    h, core, _ = stub_hands()
    rs = [h.morph(max_frames=0), h.unmorph(max_frames=0),
          h.roll_to_x(-1), h.roll_to_x(150, tolerance=-1)]
    check("stub: bad args rejected",
          all(r["status"] == "rejected_invalid"
              and r["frames_advanced"] == 0 for r in rs)
          and core.frame_count == 0,
          "statuses=%s" % [r["status"] for r in rs])

    # morph from standing: verified ball (move 4, radius 7)
    h, _, _ = stub_hands()
    r = h.morph()
    check("stub: morph ok + verified",
          r["status"] == "ok" and r["move_type"] == 4
          and r["y_radius"] == 7 and r["form"] == "ball"
          and r["airborne"] is False
          and r["end_pos"] == (100, 214),
          "status=%s move=%s yrad=%s end=%s"
          % (r["status"], r.get("move_type"), r.get("y_radius"),
             r["end_pos"]))

    # morph already in ball form -> ok, state re-verified
    h, _, _ = stub_hands(form="ball")
    r = h.morph()
    check("stub: morph already ball ok",
          r["status"] == "ok" and r["form"] == "ball",
          "status=%s form=%s" % (r["status"], r.get("form")))

    # unmorph from ball: ends standing (crouch then stood)
    h, _, _ = stub_hands(form="ball")
    r = h.unmorph()
    check("stub: unmorph ok -> standing",
          r["status"] == "ok" and r["move_type"] == 0
          and r["y_radius"] == 21 and r["form"] == "standing"
          and r["end_pos"] == (100, 200),
          "status=%s move=%s yrad=%s end=%s"
          % (r["status"], r.get("move_type"), r.get("y_radius"),
             r["end_pos"]))

    # unmorph under a low ceiling: the distinct refusal, and
    # she is still verifiably a ball afterwards
    h, _, w = stub_hands(form="ball", ceiling_low=True)
    r = h.unmorph()
    check("stub: unmorph no-headroom refusal",
          r["status"] == "failed_no_headroom"
          and r["form"] == "ball" and w.form == "ball",
          "status=%s form=%s" % (r["status"], r.get("form")))

    # unmorph when never morphed: goal state already holds
    h, _, _ = stub_hands()
    r = h.unmorph()
    check("stub: unmorph already standing ok",
          r["status"] == "ok" and r["form"] == "standing",
          "status=%s form=%s" % (r["status"], r.get("form")))

    # roll_to_x while standing: precondition refused, 0 frames
    h, core, _ = stub_hands()
    r = h.roll_to_x(150)
    check("stub: roll while standing rejected",
          r["status"] == "rejected_invalid"
          and r["frames_advanced"] == 0 and core.frame_count == 0,
          "status=%s frames=%d" % (r["status"], core.frame_count))

    # roll_to_x in ball form: arrives on target, still a ball
    h, _, _ = stub_hands(form="ball")
    r = h.roll_to_x(160)
    check("stub: roll_to_x ok",
          r["status"] == "ok" and abs(r["end_pos"][0] - 160) <= 2
          and r["end_pos"][1] == 214 and r["form"] == "ball",
          "status=%s end=%s" % (r["status"], r["end_pos"]))

    # roll into a wall: pinned while driven -> failed_blocked
    h, _, _ = stub_hands(form="ball", wall_x=130)
    r = h.roll_to_x(200)
    check("stub: roll into wall blocked",
          r["status"] == "failed_blocked"
          and r["end_pos"][0] == 130,
          "status=%s end=%s" % (r["status"], r["end_pos"]))

    # roll down a grounded slope: terrain, not a fall
    h, _, _ = stub_hands(form="ball", slope=4)
    r = h.roll_to_x(160)
    check("stub: roll slope descent ok",
          r["status"] == "ok" and r["end_pos"][1] > 214,
          "status=%s end=%s" % (r["status"], r["end_pos"]))

    # roll off an edge into a real fall -> failed_fell
    h, _, _ = stub_hands(form="ball", fall_after=130)
    r = h.roll_to_x(200)
    check("stub: roll off edge is failed_fell",
          r["status"] == "failed_fell",
          "status=%s end=%s" % (r["status"], r["end_pos"]))


# ---------------------------------------------------------------------------
# (b) live tests
# ---------------------------------------------------------------------------


def open_core():
    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    core.load_game(ROM)
    return core, Vision(core)


def load(core, state, session):
    core.load_state(state)
    core.run_frames(30)
    return Hands(core, vision=core_vision, session_id=session)


core_vision = None


def descend_west(h):
    """Plateau top -> notch floor (699): walk west off each
    terrace step, riding each fall (the terraces west of the
    plateau, measured in build/t6_dev3.py)."""
    for _ in range(6):
        x, y = h._pos()
        if y >= 699:
            return (x, y)
        for _ in range(10):
            x0, y0 = h._pos()
            h.batch(["LEFT"], 4)
            x1, y1 = h._pos()
            if y1 > y0:
                break
        prev = h._pos()[1]
        still = 0
        for _ in range(60):
            h.batch([], 2)
            y = h._pos()[1]
            if y == prev:
                still += 1
                if still >= 3:
                    break
            else:
                still = 0
            prev = y
    return h._pos()


def live_tests():
    global core_vision
    core, vis = open_core()
    core_vision = vis

    # top floor: roll precondition, morph, flat rolls, unmorph
    h = load(core, PAST, "test-t6-flat")
    r0 = h.roll_to_x(150)
    r1 = h.morph()
    r2 = h.roll_to_x(180)
    r3 = h.roll_to_x(60)
    r4 = h.unmorph()
    check("live: top floor morph/roll/unmorph",
          r0["status"] == "rejected_invalid"
          and r0["frames_advanced"] == 0
          and r1["status"] == "ok" and r1["move_type"] == 4
          and r1["y_radius"] == 7 and r1["end_pos"] == (43, 153)
          and r1["airborne"] is False
          and r2["status"] == "ok" and r2["end_pos"] == (180, 153)
          and r3["status"] == "ok" and r3["end_pos"][1] == 153
          and abs(r3["end_pos"][0] - 60) <= 2
          and r4["status"] == "ok" and r4["form"] == "standing"
          and r4["end_pos"] == (43 + 16, 139)
          and vis.report()["energy"] == 99,
          "morph=%s roll=%s/%s unmorph=%s end=%s"
          % (r1["status"], r2["status"], r3["status"],
             r4["status"], r4["end_pos"]))

    # platform: morph, roll west down the 32 px slope to the
    # ledge -- terrain, not a fall
    h = load(core, PLATFORM, "test-t6-slope")
    r1 = h.morph()
    r2 = h.roll_to_x(50)
    check("live: slope roll is ok (not a fall)",
          r1["status"] == "ok" and r2["status"] == "ok"
          and r2["end_pos"] == (50, 281)
          and vis.report()["energy"] == 99,
          "roll=%s end=%s" % (r2["status"], r2["end_pos"]))

    # Floor B: wall kick, then morph() at the apex it returns
    # on -- the composition is proven; the crossing is NOT
    # (she lands as a ball below the cap, room unchanged)
    h = load(core, PLATFORM, "test-t6-floorb")
    h.spin_jump("LEFT")
    h.jump_arc(target_x=45)
    h.walk_to_x(40)
    rw = h.wall_jump("RIGHT", max_kicks=1)
    rm = h.morph()
    for _ in range(30):
        h.batch([], 3)
    end = h._pos()
    check("live: airborne morph after wall kick (Floor B)",
          rw["status"] == "ok" and rw["apex_y"] == 195
          and rm["status"] == "ok" and rm["airborne"] is True
          and rm["y_radius"] == 7
          and h._move_type() == 4 and end[1] > 195
          and vis.report()["room"] == 0x9F11
          and vis.report()["energy"] == 99,
          "kick apex=%s morph=%s air=%s ball end=%s"
          % (rw.get("apex_y"), rm["status"], rm.get("airborne"),
             end))

    # contact physics: Leia's bytes at intent-terminal sampling
    def sample_run(state, buttons, steps=40):
        core.load_state(state)
        core.run_frames(30)
        y0 = vis.report()["samus_y"]
        rows = []
        for _ in range(steps):
            core.hold(buttons, 2)
            r = vis.report()
            spd = vis.u16(0x0B2E) + vis.u16(0x0B2C) / 65536.0
            rows.append((r["samus_y"] - y0, spd,
                         vis.u8(0x0DC6), vis.u8(0x0DC7),
                         vis.u8(0x0DBA)))
        return rows

    slope = sample_run(PLATFORM, ["LEFT"])
    fall = sample_run(PLATEAU, ["RIGHT"])
    zeros = all(dc6 == 0 and dc7 == 0 and dba == 0
                for _, _, dc6, dc7, dba in slope + fall)

    def speed_at(rows, drop):
        for d, s, *_ in rows:
            if d >= drop:
                return s
        return None

    s_slope = speed_at(slope, 28)
    s_fall = speed_at(fall, 28)
    s_deep = speed_at(fall, 100)
    check("live: contact bytes dead; native speed shared curve",
          zeros and s_slope is not None and s_fall is not None
          and abs(s_slope - s_fall) < 1.5
          and s_deep is not None and s_deep > 4.5,
          "zeros=%s slope_spd@28=%s fall_spd@28=%s fall_spd@100=%s"
          % (zeros, s_slope, s_fall, s_deep))

    # replay round-trip of a morph session (T6 allowlist)
    ops = [{"kind": "intent", "name": "morph", "args": {}},
           {"kind": "intent", "name": "roll_to_x",
            "args": {"target_x": 180}},
           {"kind": "intent", "name": "roll_to_x",
            "args": {"target_x": 60}},
           {"kind": "intent", "name": "unmorph", "args": {}}]
    rec = rp.record(core, vis, PAST, ops, session_id="test-t6")
    v1 = rp.replay(core, vis, rec)
    core.close()
    core, vis = open_core()     # fresh instance (T5's pattern:
    core_vision = vis           # close before reopening)
    v2 = rp.replay(core, vis, rec)
    ev = rec["ops"][0]["outcome"]
    check("live: morph session replays to pass (x2)",
          v1["status"] == "pass" and v2["status"] == "pass"
          and ev.get("move_type") == 4 and ev.get("y_radius") == 7
          and rec["final"]["energy"] == 99,
          "v1=%s v2=%s morph_evidence move=%s yrad=%s"
          % (v1["status"], v2["status"], ev.get("move_type"),
             ev.get("y_radius")))

    # the tunnel traversal, end to end from volt_past_9e9f
    h = load(core, PAST, "test-t6-tunnel")
    rd = h.cross_door("LEFT", expect_room=0x9E9F)
    h.walk_to_x(1408)                    # stalls at the bump
    h.jump_arc(target_x=1330)           # over it, to the floor
    rs = h.jump_arc(target_x=1269)       # the plateau's east step
    rt = h.jump_arc(target_x=1218)       # the plateau top
    descend_west(h)
    h.stop()
    rn = h.walk_to_x(1211)
    # clear the (76,44) tile the run's way: crouched shots east
    # (holding DOWN across volleys morphs her -- the run's own
    # sequence; morph() below re-verifies the state either way)
    h.batch(["RIGHT"], 1)
    for _ in range(5):
        h.batch(["DOWN"], 6)
        h.batch(["DOWN", "X"], 2)
        h.batch(["DOWN"], 4)
        h.batch([], 6)
    rm = h.morph()
    rr = h.roll_to_x(1250)
    ru = h.unmorph()
    rr2 = h.roll_to_x(1339)
    ru2 = h.unmorph()
    check("live: 9E9F row-44 tunnel traversal",
          rd["status"] == "ok" and rs["status"] == "ok"
          and rt["status"] == "ok" and rn["status"] == "ok"
          and rm["status"] == "ok" and rm["end_pos"] == (1211, 713)
          and rr["status"] == "ok" and rr["end_pos"] == (1251, 713)
          and ru["status"] == "failed_no_headroom"
          and ru["end_pos"] == (1251, 713)
          and rr2["status"] == "ok" and rr2["end_pos"] == (1338, 713)
          and ru2["status"] == "ok" and ru2["form"] == "standing"
          and ru2["end_pos"] == (1338, 699)
          and vis.report()["energy"] == 99,
          "morph=%s roll=%s refusal=%s roll2=%s unmorph=%s end=%s"
          % (rm["status"], rr["status"], ru["status"],
             rr2["status"], ru2["status"], ru2["end_pos"]))

    core.close()


def main():
    stub_tests()
    live_tests()
    passed = sum(results)
    print("T6 MORPH: %d/%d checks passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
