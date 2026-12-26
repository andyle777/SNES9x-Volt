#!/usr/bin/env python3
"""test_t3_motor.py -- tests for the T3 intent motor primitives
(Leia Intent Motor Library stage 3; Andy-approved work order,
14 Dec 2026): jump_arc, spin_jump, wall_jump, land_at.

Two layers:
  (a) contract logic, on stub cores/visions (no ROM):
      - a flat stub (position never changes, pose always standing)
        and a small physics sim whose Samus runs, jumps (~30 px),
        spins (pose 0x19/0x1A while airborne with horizontal
        speed), slides on a wall, and wall-kicks when the measured
        away-turn + fresh A pattern is played. Flags disable the
        spin or the kick to force the failure branches.
      - no Vision attached -> "rejected_invalid", zero frames, for
        all four intents; malformed arguments likewise.
      - a jump that never spins -> spin_jump "failed_blocked"
        (success requires the spin pose OBSERVED in pose_raw);
        a wall whose kick never fires -> wall_jump
        "failed_blocked" after max_kicks; a tiny budget ->
        "failed_budget".
      - the sim's full cycles -> "ok" for all four intents, with
        spin_verified True on spin_jump and kicks >= 1 with a
        >= 16 px kick rise on wall_jump.
  (b) live, on the real core (checkpoints loaded read-only, never
      written):
      - jump_arc on the 9F11 row-16 platform bonks the row-12
        slab: "failed_blocked" with apex_rise <= 12 px (8 px
        measured live, 14 Dec 2026).
      - spin_jump LEFT off the platform: "ok", spin_verified,
        lands on the shaft floor tile at (69, 299).
      - wall_jump RIGHT from the west ledge checkpoint: "ok",
        kicks >= 1, kick rise >= 16 px (kick at y~266, apex
        y~195 measured live).
      - land_at(110) after a running spin jump east from the
        ledge: "ok", settled on the platform within tolerance.
      - jump_arc A-hold (Addendum 27): in the 9E9F main hall
        (verified open air, reached via the top chamber's west
        door), jump_arc's rise must match a raw full-hold jump
        from the same state within 3 px (111 px measured), with
        rise_cut "natural" and a_hold_frames >= 31 -- the check
        that would have caught the profile-cut defect P03 priced
        (a ~frame-20 release leaves a 71 px rise).
      - spin_jump A-hold (Addendum 27 follow-up): the same
        guarantee extended to spin_jump -- in the same hall its
        rise must match a raw full-hold spin jump (14-frame
        run-up, direction + A held) from the same state within
        3 px (111 px measured), spin_verified, with rise_cut
        "natural" and a_hold_frames >= 31.

Run: python3 test_t3_motor.py   (exit 0 = all pass)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from driver import LibretroCore  # noqa: E402
from hands import Hands  # noqa: E402
from vision import Vision  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(BASE, "bin", "snes9x_libretro.so")
ROM = os.path.join(BASE, "roms",
                   "Super Metroid (Japan, USA) (En,Ja).sfc")
PLATFORM = os.path.join(BASE, "states",
                        "volt_9f11_onplatform_clean.state")
PAST = os.path.join(BASE, "states", "volt_past_9e9f.state")
LEDGE = os.path.join(BASE, "states",
                     "volt_9f11_ledge_clean.state")
results = []


def check(name, ok, detail):
    results.append(ok)
    print("CHECK %-38s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


# ---------------------------------------------------------------------------
# (a) stub contract tests
# ---------------------------------------------------------------------------


class FlatCore:
    """Advances frames; the paired FlatVision never moves."""

    def __init__(self):
        self.frame_count = 0

    def hold(self, buttons, frames):
        self.frame_count += frames


class FlatVision:
    def report(self):
        return {"samus_x": 100, "samus_y": 200,
                "pose_raw": "0200040002000400020004000200ffff"}


class SimCore:
    def __init__(self, world):
        self.frame_count = 0
        self.world = world

    def hold(self, buttons, frames):
        for _ in range(frames):
            self.world.step(buttons)
            self.frame_count += 1


class SimVision:
    def __init__(self, world):
        self.world = world

    def report(self):
        w = self.world
        pose = bytes([w.pose()]) + bytes(15)
        return {"samus_x": int(w.x), "samus_y": int(w.y),
                "pose_raw": pose.hex()}


class SimWorld:
    """A deliberately small physics cartoon of the harness's
    measured behaviour: ground accel to 3 px/frame, a ~30 px
    jump (A held; an early release cuts it), spin pose while
    airborne with horizontal speed, a wall that pins x and caps
    the slide, and a wall kick that fires only on a fresh A
    press after >= 3 away frames of spin contact, launching up
    and away with A held. Flags remove the spin or the kick."""

    def __init__(self, x=100, y=200, floor_y=200, wall_right=None,
                 spin_enabled=True, kick_enabled=True):
        self.x, self.y = float(x), float(y)
        self.floor_y = floor_y
        self.wall_right = wall_right
        self.spin_enabled = spin_enabled
        self.kick_enabled = kick_enabled
        self.vx = 0.0
        self.vy = 0.0
        self.grounded = y >= floor_y
        self.spinning = False
        self.facing = "RIGHT"
        self.kick_timer = 0
        self.away_frames = 0
        self.contact = False
        self.prev_a = False

    def pose(self):
        if self.kick_timer > 0:
            return 0x84
        if not self.grounded:
            if self.spinning:
                return 0x19 if self.facing == "RIGHT" else 0x1A
            return 0x30 if self.vy < 0 else 0x51
        return 0x02

    def step(self, buttons):
        a = "A" in buttons
        direction = None
        if "RIGHT" in buttons:
            direction = "RIGHT"
        elif "LEFT" in buttons:
            direction = "LEFT"
        target_vx = 3.0 if direction == "RIGHT" else \
            -3.0 if direction == "LEFT" else 0.0
        rate = 0.6 if self.grounded else 0.15
        if self.vx < target_vx:
            self.vx = min(self.vx + rate, target_vx)
        elif self.vx > target_vx:
            self.vx = max(self.vx - rate, target_vx)
        if direction:
            self.facing = direction
        # wall contact bookkeeping (right-hand wall only)
        self.contact = (not self.grounded and self.spinning
                        and self.wall_right is not None
                        and self.x >= self.wall_right - 1)
        if self.contact:
            if direction == "LEFT":
                self.away_frames += 1
            else:
                self.away_frames = 0
            if (self.kick_enabled and a and not self.prev_a
                    and self.away_frames >= 3):
                self.vy = -6.8
                self.vx = -3.0
                self.kick_timer = 3
                self.away_frames = 0
                self.contact = False
        # jump
        if self.grounded and a:
            self.vy = -5.2
            self.grounded = False
            self.spinning = self.spin_enabled and \
                (direction is not None or self.vx != 0)
        # jump cut on A release
        if not a and self.prev_a and not self.grounded \
                and self.vy < -2.0:
            self.vy = -2.0
        if not self.grounded:
            self.vy = min(self.vy + 0.45, 6.0)
        self.x += self.vx
        self.y += self.vy
        if self.wall_right is not None and self.x > self.wall_right:
            self.x = float(self.wall_right)
            if self.vx > 0:
                self.vx = 0.0
            if not self.grounded and self.spinning:
                self.vy = min(self.vy, 2.5)  # the slide
        if self.y >= self.floor_y:
            self.y = float(self.floor_y)
            self.vy = 0.0
            self.grounded = True
            self.spinning = False
            self.contact = False
        if self.kick_timer > 0:
            self.kick_timer -= 1
        self.prev_a = a


def sim_hands(**kw):
    world = SimWorld(**kw)
    core = SimCore(world)
    return Hands(core, vision=SimVision(world)), core, world


def stub_tests():
    # no vision -> rejected_invalid, zero frames, all four intents
    core = FlatCore()
    h = Hands(core, vision=None)
    rs = [h.jump_arc(), h.spin_jump("LEFT"), h.wall_jump("RIGHT"),
          h.land_at(50)]
    check("stub: no vision rejected x4",
          all(r["status"] == "rejected_invalid"
              and r["frames_advanced"] == 0 for r in rs)
          and core.frame_count == 0,
          "statuses=%s frames=%d" % ([r["status"] for r in rs],
                                     core.frame_count))

    # malformed arguments -> rejected_invalid
    h, core, _ = sim_hands()
    rs = [h.jump_arc(direction="UP"), h.spin_jump("UP"),
          h.wall_jump("DOWN"), h.wall_jump("RIGHT", max_kicks=0),
          h.jump_arc(max_frames=0)]
    check("stub: bad args rejected",
          all(r["status"] == "rejected_invalid"
              and r["frames_advanced"] == 0 for r in rs),
          "statuses=%s" % [r["status"] for r in rs])

    # flat world: jump_arc never leaves the ground -> failed_blocked
    core = FlatCore()
    h = Hands(core, vision=FlatVision())
    r = h.jump_arc()
    check("stub: flat jump_arc blocked",
          r["status"] == "failed_blocked",
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # tiny budget mid-arc -> failed_budget
    h, core, _ = sim_hands()
    r = h.jump_arc(max_frames=8)
    check("stub: jump_arc budget",
          r["status"] == "failed_budget",
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # sim jump_arc -> ok with a real rise; the receipt states
    # the A-hold used (Addendum 27 fields, stub fallback path)
    h, core, _ = sim_hands()
    r = h.jump_arc()
    check("stub: jump_arc ok",
          r["status"] == "ok" and r["apex_rise"] >= 20
          and r.get("rise_cut") == "natural"
          and isinstance(r.get("a_hold_frames"), int),
          "status=%s apex_rise=%s rise_cut=%s a_hold=%s"
          % (r["status"], r.get("apex_rise"), r.get("rise_cut"),
             r.get("a_hold_frames")))

    # sim spin_jump -> ok, spin verified from the pose byte
    h, core, _ = sim_hands()
    r = h.spin_jump("RIGHT")
    check("stub: spin_jump ok + verified",
          r["status"] == "ok" and r["spin_verified"] is True,
          "status=%s spin_verified=%s"
          % (r["status"], r.get("spin_verified")))

    # no-spin world: spin_jump must NOT claim success
    h, core, _ = sim_hands(spin_enabled=False)
    r = h.spin_jump("RIGHT")
    check("stub: spin_jump no-spin blocked",
          r["status"] == "failed_blocked"
          and r["spin_verified"] is False,
          "status=%s spin_verified=%s"
          % (r["status"], r.get("spin_verified")))

    # sim wall_jump: full engage/press/turn/kick/rise cycle -> ok
    # (start close enough to the wall that contact happens
    # mid-arc, with slide room above the floor)
    h, core, _ = sim_hands(x=130, wall_right=170)
    r = h.wall_jump("RIGHT")
    check("stub: wall_jump ok",
          r["status"] == "ok" and r["kicks"] >= 1
          and r["kick_y"] - r["apex_y"] >= 16,
          "status=%s kicks=%s kick_y=%s apex_y=%s"
          % (r["status"], r.get("kicks"), r.get("kick_y"),
             r.get("apex_y")))

    # kick disabled: the kick press is spent with no launch;
    # she slides to the floor and the press resolves grounded
    # -> failed_blocked (a second kick is never reached: there
    # is nothing left to kick from)
    h, core, _ = sim_hands(x=130, wall_right=170, kick_enabled=False)
    r = h.wall_jump("RIGHT", max_kicks=2)
    check("stub: wall_jump no-kick blocked",
          r["status"] == "failed_blocked" and r["kicks"] >= 1,
          "status=%s kicks=%s" % (r["status"], r.get("kicks")))

    # no wall at all: engage jumps, press finds no contact,
    # she lands back at her level -> failed_blocked
    h, core, _ = sim_hands()
    r = h.wall_jump("RIGHT")
    check("stub: wall_jump no wall blocked",
          r["status"] == "failed_blocked",
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # land_at: start airborne east of the target, fall, creep in
    h, core, w = sim_hands(x=150)
    w.grounded = False
    w.y = 150.0
    w.vy = 0.0
    r = h.land_at(110)
    check("stub: land_at ok",
          r["status"] == "ok" and abs(r["end_pos"][0] - 110) <= 5
          and r["end_pos"][1] == 200,
          "status=%s end=%s" % (r["status"], r["end_pos"]))


# ---------------------------------------------------------------------------
# (b) live tests
# ---------------------------------------------------------------------------


def live_tests():
    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    core.load_game(ROM)
    vis = Vision(core)

    def load(state):
        core.load_state(state)
        core.run_frames(30)
        return Hands(core, vision=vis, session_id="test-t3")

    h = load(PLATFORM)
    r = h.jump_arc()
    check("live: jump_arc bonks the slab",
          r["status"] == "failed_blocked" and r["apex_rise"] <= 12
          and r.get("rise_cut") == "bonk",
          "status=%s apex_y=%s apex_rise=%s rise_cut=%s a_hold=%s"
          % (r["status"], r.get("apex_y"), r.get("apex_rise"),
             r.get("rise_cut"), r.get("a_hold_frames")))

    h = load(PLATFORM)
    h.batch(["A"], 200)  # jump, bonk, land -- A still held at the end
    r = h.jump_arc()
    check("live: jump_arc with A pre-held still jumps",
          r["status"] == "failed_blocked" and r["apex_rise"] >= 4,
          "status=%s apex_rise=%s (rise 0 = the stale-press defect, "
          "0.5 audit concern 2)" % (r["status"], r.get("apex_rise")))

    h = load(PLATFORM)
    r = h.spin_jump("LEFT")
    check("live: spin_jump off platform ok",
          r["status"] == "ok" and r["spin_verified"] is True
          and r["end_pos"] == (69, 299),
          "status=%s spin=%s end=%s"
          % (r["status"], r.get("spin_verified"), r["end_pos"]))

    h = load(LEDGE)
    r = h.wall_jump("RIGHT")
    check("live: wall_jump off the shaft tile",
          r["status"] == "ok" and r["kicks"] >= 1
          and r["kick_y"] - r["apex_y"] >= 16,
          "status=%s kicks=%s kick_y=%s apex_y=%s end=%s"
          % (r["status"], r.get("kicks"), r.get("kick_y"),
             r.get("apex_y"), r["end_pos"]))

    h = load(LEDGE)
    h.batch(["RIGHT", "B"], 19)
    h.batch(["RIGHT", "B", "A"], 12)
    r = h.land_at(110)
    check("live: land_at on the platform",
          r["status"] == "ok" and abs(r["end_pos"][0] - 110) <= 5
          and r["end_pos"][1] == 235,
          "status=%s end=%s" % (r["status"], r["end_pos"]))

    # jump_arc A-hold regression (Addendum 27): in the 9E9F main
    # hall -- verified open air (the P01-P06 battery's lab, tile-
    # scanned columns with the full 111 px rise unobstructed) --
    # jump_arc's rise must equal a raw full-hold jump's rise from
    # the same state. A profile cut (the defect P03 priced: the
    # jump cut is total, a ~frame-20 release leaves 71 px) fails
    # this by ~10 px even in a bonk-capped room and by ~40 here.
    def goto_hall(h):
        r = h.cross_door("LEFT")
        if r["status"] != "ok":
            return False
        for _ in range(60):
            if h._pos()[1] >= 695:
                break
            h.batch(["LEFT"], 10)
        core.hold([], 10)
        r = h.walk_to_x(1896)
        x, y = h._pos()
        return y == 699 and abs(x - 1896) <= 8

    h = load(PAST)
    nav_ok = goto_hall(h)
    raw_rise = None
    if nav_ok:
        core.hold([], 4)
        y0 = h._pos()[1]
        min_y = y0
        for _ in range(130):
            core.hold(["A"], 1)
            min_y = min(min_y, h._pos()[1])
        core.hold([], 10)
        raw_rise = y0 - min_y
    h = load(PAST)
    nav_ok = nav_ok and goto_hall(h)
    r = h.jump_arc() if nav_ok else {"status": "nav_failed"}
    check("live: jump_arc rise == raw full-hold (open air)",
          nav_ok and raw_rise is not None
          and r["status"] == "ok"
          and abs(r["apex_rise"] - raw_rise) <= 3
          and r.get("rise_cut") == "natural"
          and r.get("a_hold_frames", 0) >= 31,
          "raw_rise=%s status=%s apex_rise=%s rise_cut=%s "
          "a_hold=%s" % (raw_rise, r["status"], r.get("apex_rise"),
                         r.get("rise_cut"), r.get("a_hold_frames")))

    # spin_jump A-hold regression (Addendum 27 follow-up): the
    # vy-gated guarantee, extended from jump_arc to spin_jump.
    # Same hall, same lab procedure: a raw full-hold spin jump
    # (14-frame run-up west, then LEFT + A held) measured from
    # the hall state, then spin_jump LEFT from a fresh load of
    # the same state must deliver the same rise within 3 px,
    # spin-verified, with the rise completing naturally after
    # at least the 31-frame minimum hold. Before the patch the
    # intent delivered 111 px here by sampling luck with no
    # hold fields in the receipt at all; a profile cut would
    # now fail this by ~40 px, as it would jump_arc's check.
    h = load(PAST)
    nav_ok = goto_hall(h)
    raw_spin_rise = None
    if nav_ok:
        core.hold([], 4)
        y0 = h._pos()[1]
        for _ in range(14):
            core.hold(["LEFT"], 1)
        min_y = h._pos()[1]
        for _ in range(130):
            core.hold(["LEFT", "A"], 1)
            min_y = min(min_y, h._pos()[1])
        core.hold([], 10)
        raw_spin_rise = y0 - min_y
    h = load(PAST)
    nav_ok = nav_ok and goto_hall(h)
    r = h.spin_jump("LEFT") if nav_ok else {"status": "nav_failed"}
    check("live: spin_jump rise == raw full-hold spin (open air)",
          nav_ok and raw_spin_rise is not None
          and r["status"] == "ok"
          and r.get("spin_verified") is True
          and abs(r["apex_rise"] - raw_spin_rise) <= 3
          and r.get("rise_cut") == "natural"
          and r.get("a_hold_frames", 0) >= 31,
          "raw_spin_rise=%s status=%s apex_rise=%s spin=%s "
          "rise_cut=%s a_hold=%s"
          % (raw_spin_rise, r["status"], r.get("apex_rise"),
             r.get("spin_verified"), r.get("rise_cut"),
             r.get("a_hold_frames")))

    core.close()


def main():
    stub_tests()
    live_tests()
    passed = sum(results)
    print("T3 MOTOR: %d/%d checks passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
