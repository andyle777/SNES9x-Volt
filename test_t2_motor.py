#!/usr/bin/env python3
"""test_t2_motor.py -- tests for the T2 intent motor primitives
(Leia Intent Motor Library stage 2; Andy-approved work order,
12 Dec 2026).

Two layers:
  (a) contract logic, on a stub core/vision (no ROM): a wall that
      never moves Samus must yield "failed_blocked" after stall_after
      driven frames; a target too far for the budget must yield
      "failed_budget"; no Vision attached must yield
      "rejected_invalid" advancing zero frames; a reachable target
      must yield "ok" with the measured end position on target.
  (b) live, on the real core: Samus on the 9F11 row-16 platform
      (Andy's checkpoint states/volt_9f11_onplatform_clean.state,
      loaded read-only -- the file is never written). walk_to_x in
      both directions must land on target and settled at the same y;
      walking west down the 32 px slope to the ledge must report
      "ok" (0.5 audit correction -- it asserted "failed_fell" while
      the fixed-level rule was defective; a genuine fall is covered
      at the contract layer by the stub fall check); brake() after
      a driven run-up must end in a measured standstill; stop()
      likewise.

Run: python3 test_t2_motor.py   (exit 0 = all pass)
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
results = []


def check(name, ok, detail):
    results.append(ok)
    print("CHECK %-38s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


# ---------------------------------------------------------------------------
# (a) stub contract tests
# ---------------------------------------------------------------------------


class StubCore:
    def __init__(self):
        self.frame_count = 0

    def hold(self, buttons, frames):
        self.frame_count += frames


class StubVision:
    """move_per_frame: px Samus gains per frame toward held direction
    (0 = walled). Set via the stub core's last hold call.
    slope_per_frame: px y gains per DRIVEN frame -- a grounded slope:
    y moves only while she walks, and holds when she is released."""

    def __init__(self, core, x=100, move_per_frame=0, y=200,
                 slope_per_frame=0):
        self.core = core
        self.x = x
        self.y = y
        self.move_per_frame = move_per_frame
        self.slope_per_frame = slope_per_frame

    def report(self):
        return {"samus_x": self.x, "samus_y": self.y}


class DrivingStubCore(StubCore):
    """Moves the vision's x while a direction is held."""

    def __init__(self, vision):
        super().__init__()
        self.vision = vision

    def hold(self, buttons, frames):
        for _ in range(frames):
            if "RIGHT" in buttons:
                self.vision.x += self.vision.move_per_frame
                self.vision.y += self.vision.slope_per_frame
            elif "LEFT" in buttons:
                self.vision.x -= self.vision.move_per_frame
                self.vision.y += self.vision.slope_per_frame
            self.frame_count += 1


class FallingStubCore(DrivingStubCore):
    """The floor drops away mid-walk: y gains fall_per_frame on
    EVERY frame, driven or released, at a real fall's terminal
    rate (6 px/frame -- measured live, 0.5 audit: a genuine
    fall accelerates through +5 px/frame to a +5..+6 terminal,
    while terrain meters a driven descent to <= 4 px/frame;
    that rate difference is what walk_to_x's fell watch reads)."""

    def __init__(self, vision, fall_per_frame=6):
        super().__init__(vision)
        self.fall_per_frame = fall_per_frame

    def hold(self, buttons, frames):
        super().hold(buttons, frames)
        self.vision.y += self.fall_per_frame * frames


def stub_tests():
    # no vision -> rejected_invalid, zero frames
    core = StubCore()
    h = Hands(core, vision=None)
    r = h.walk_to_x(50)
    check("stub: no vision rejected",
          r["status"] == "rejected_invalid" and r["frames_advanced"] == 0
          and core.frame_count == 0,
          "status=%s frames=%d" % (r["status"], core.frame_count))

    # walled: position never changes while driven -> failed_blocked
    core = StubCore()
    vis = StubVision(core, x=100, move_per_frame=0)
    h = Hands(core, vision=vis)
    r = h.walk_to_x(200, stall_after=30)
    check("stub: wall is failed_blocked",
          r["status"] == "failed_blocked" and r["frames_advanced"] >= 30,
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # reachable but too slow for the budget -> failed_budget
    vis2 = StubVision(None, x=100, move_per_frame=1)
    core2 = DrivingStubCore(vis2)
    vis2.core = core2
    h2 = Hands(core2, vision=vis2)
    r = h2.walk_to_x(400, max_frames=60)
    check("stub: slow walk is failed_budget",
          r["status"] == "failed_budget" and r["frames_advanced"] >= 60,
          "status=%s frames=%d x=%d" % (r["status"], r["frames_advanced"],
                                        vis2.x))

    # reachable -> ok, ends on target
    vis3 = StubVision(None, x=100, move_per_frame=1)
    core3 = DrivingStubCore(vis3)
    vis3.core = core3
    h3 = Hands(core3, vision=vis3)
    r = h3.walk_to_x(140)
    check("stub: reachable target is ok",
          r["status"] == "ok" and abs(vis3.x - 140) <= 3,
          "status=%s x=%d" % (r["status"], vis3.x))

    # brake with no motion -> ok from the measurement window alone
    vis4 = StubVision(None, x=100, move_per_frame=0)
    core4 = DrivingStubCore(vis4)
    vis4.core = core4
    h4 = Hands(core4, vision=vis4)
    r = h4.brake()
    check("stub: brake at rest is ok",
          r["status"] == "ok" and r["frames_advanced"] == 4,
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # stop at rest -> ok
    r = h4.stop()
    check("stub: stop at rest is ok", r["status"] == "ok",
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # grounded slope descent: the level ratchets with her -- a long
    # slope is a walk, not a fall (0.5 audit; the live counterpart
    # is the 9F11 west slope check in the live layer below)
    vis5 = StubVision(None, x=100, move_per_frame=1, slope_per_frame=1)
    core5 = DrivingStubCore(vis5)
    vis5.core = core5
    h5 = Hands(core5, vision=vis5)
    r = h5.walk_to_x(140)
    check("stub: slope descent is ok",
          r["status"] == "ok" and r["end_pos"][1] >= 232,
          "status=%s end=%s" % (r["status"], r["end_pos"]))

    # a real fall mid-walk: y accelerates to free-fall speed ->
    # the fell watch convicts -> failed_fell
    vis6 = StubVision(None, x=100, move_per_frame=1)
    core6 = FallingStubCore(vis6, fall_per_frame=6)
    vis6.core = core6
    h6 = Hands(core6, vision=vis6)
    r = h6.walk_to_x(140)
    check("stub: mid-walk fall is failed_fell",
          r["status"] == "failed_fell",
          "status=%s end=%s" % (r["status"], r["end_pos"]))


# ---------------------------------------------------------------------------
# (b) live tests on the 9F11 platform checkpoint
# ---------------------------------------------------------------------------


def live_tests():
    if not os.path.isfile(PLATFORM):
        check("live: platform checkpoint present", False,
              "missing %s" % PLATFORM)
        return
    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    try:
        core.load_game(ROM)
        core.load_state(PLATFORM)
        core.run_frames(30)  # settle any door-entry slide; render fresh
        vis = Vision(core)
        hands = Hands(core, vision=vis, session_id="t2-test")
        x0, y0 = vis.report()["samus_x"], vis.report()["samus_y"]
        print("live start: (%d, %d)" % (x0, y0))

        r = hands.walk_to_x(x0 - 25)
        check("live: walk left lands on target",
              r["status"] == "ok"
              and abs(r["end_pos"][0] - (x0 - 25)) <= 3
              and abs(r["end_pos"][1] - y0) <= 4,
              "status=%s end=%s frames=%d" % (r["status"], r["end_pos"],
                                              r["frames_advanced"]))

        r = hands.walk_to_x(x0)
        check("live: walk right lands on target",
              r["status"] == "ok"
              and abs(r["end_pos"][0] - x0) <= 3
              and abs(r["end_pos"][1] - y0) <= 4,
              "status=%s end=%s frames=%d" % (r["status"], r["end_pos"],
                                              r["frames_advanced"]))

        # build speed, then brake to a measured standstill
        # (10-frame run-up: a 24-frame one carries her off the
        # platform's east edge and the test leaves the platform --
        # sequence bug found 12 Dec 2026, the intent was innocent)
        hands.batch(["RIGHT"], 10)
        r = hands.brake()
        xa = vis.report()["samus_x"]
        core.run_frames(12)
        xb = vis.report()["samus_x"]
        check("live: brake ends in standstill",
              r["status"] == "ok" and abs(xb - xa) <= 1,
              "status=%s x %d -> %d over 12 idle frames"
              % (r["status"], xa, xb))

        # build speed the other way, then plain stop
        hands.batch(["LEFT"], 10)
        r = hands.stop()
        xa = vis.report()["samus_x"]
        core.run_frames(12)
        xb = vis.report()["samus_x"]
        check("live: stop ends in standstill",
              r["status"] == "ok" and abs(xb - xa) <= 1,
              "status=%s x %d -> %d over 12 idle frames"
              % (r["status"], xa, xb))

        # The platform's west "edge" is a 32 px slope down to the
        # west ledge (y 235 -> 267, continuous ground, traced frame
        # by frame in the 0.5 audit): walking it is a walk, not a
        # fall. This check asserted failed_fell until the audit --
        # that expectation encoded walk_to_x's fixed-level defect
        # (the rule fired mid-slope at (78, 244)) and is corrected
        # here on the Addendum 18 precedent (expectations follow
        # the corrected model, with the reason recorded). No
        # genuine walk-off edge exists within walking reach of
        # this checkpoint (west ends at the shaft wall, east is a
        # longer slope), so the live layer cannot produce a real
        # fall; failed_fell is covered at the contract layer by
        # the stub fall check above.
        r = hands.walk_to_x(40)
        check("live: slope descent west is ok",
              r["status"] == "ok"
              and abs(r["end_pos"][0] - 40) <= 4
              and abs(r["end_pos"][1] - 267) <= 4,
              "status=%s end=%s" % (r["status"], r["end_pos"]))
    finally:
        core.close()


def main():
    stub_tests()
    live_tests()
    print("T2: %d/%d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
