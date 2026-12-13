#!/usr/bin/env python3
"""test_t4_door.py -- spec tests for the T4 intent primitive
(Leia Intent Motor Library stage 4; Andy-approved work order,
14 Dec 2026): cross_door -- the parts of the contract the
stage report (t4-door-report.md) is accountable for:

  - every receipt carries "stage" (approach / open /
    transition / arrival-verify) naming the phase it ended in;
  - expect_room: arrival is verified against the caller's
    destination, not just any room change;
  - the missile cost model: a missile door costs
    MISSILE_DOOR_COST (5) hits -- the whole current rack.
    The escalation is a ladder of up to 5 missile cycles,
    and a rack below the cost at the escalation point is a
    hard receipt-level refusal, "rejected_insufficient_ammo",
    with zero missiles spent.

Two layers:
  (a) contract logic, on a stub door world (no ROM) whose
      door carries hit points: a beam door takes 1 beam hit,
      a missile door takes 5 missile hits, cross-kind hits
      do nothing, and a plain wall takes everything and
      never opens.
  (b) live, on the real core (Andy's checkpoints loaded
      read-only, never written): the four reachable crossings
      with expect_room asserted; the insufficiency refusal
      against a real beam-proof barrier on an empty rack
      (9F11's top floor east, from volt_past_9e9f -- the pink
      door itself is NOT reachable on foot from the
      checkpoints, see t4-door-report.md); the full ladder
      spent at A107's west wall; a tiny budget.
      ENERGY stays 99/99 across every live check.

Run: python3 test_t4_door.py   (exit 0 = all pass)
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
PAST_9E9F = os.path.join(BASE, "states", "volt_past_9e9f.state")
MISSILES = os.path.join(BASE, "states", "volt_missiles_clean.state")
results = []


def check(name, ok, detail):
    results.append(ok)
    print("CHECK %-38s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


# ---------------------------------------------------------------------------
# (a) stub door world (hit-point door model)
# ---------------------------------------------------------------------------


class DoorCore:
    def __init__(self, world):
        self.frame_count = 0
        self.world = world

    def hold(self, buttons, frames):
        for _ in range(frames):
            self.world.step(buttons)
            self.frame_count += 1


class DoorVision:
    def __init__(self, world):
        self.world = world

    def report(self):
        w = self.world
        return {"room": w.room, "game_state": w.game_state,
                "samus_x": int(w.x), "samus_y": int(w.y),
                "pose_raw": "0200040002000400020004000200ffff"}

    def u16(self, off):
        if off == 0x09C6:
            return self.world.missiles
        return 0


class DoorWorld:
    """The measured door behaviour with hit points: walk
    accel to 3 px/frame; a closed cap clamps Samus at door_x;
    each hit of the door's own weapon lowers hp (beam door
    hp 1, missile door hp 5; the other weapon does nothing);
    at hp 0 the cap opens -- she may advance to door_x + 12
    at once, the doorway finishes 40 frames later, and
    crossing door_x + 24 runs a 20-frame transition (game
    state 11, inputs ignored) into the next room, door
    closed behind her. SELECT toggles missile selection
    (only missiles owned); firing selected spends one.
    has_door=False leaves a plain wall that never opens."""

    HP = {"beam": 1, "missile": 5}

    def __init__(self, x=100, door_x=220, door_kind="beam",
                 missiles=5, has_door=True):
        self.x = float(x)
        self.y = 200
        self.vx = 0.0
        self.facing = "RIGHT"
        self.door_x = door_x
        self.door_kind = door_kind
        self.has_door = has_door
        self.hp = self.HP.get(door_kind, 0) if has_door else 0
        self.missiles = missiles
        self.selected = "none"
        self.room = 0x9F11
        self.game_state = 8
        self.frame = 0
        self.opened_at = None
        self.transition = 0
        self.shots = []
        self.prev = set()

    def step(self, buttons):
        b = set(buttons)
        self.frame += 1
        if self.transition > 0:
            self.transition -= 1
            if self.transition == 0:
                self.room = 0x9E9F if self.room == 0x9F11 \
                    else 0x9F11
                self.x = 40.0
                self.vx = 0.0
                self.game_state = 8
                self.opened_at = None
            self.prev = b
            return
        if "SELECT" in b and "SELECT" not in self.prev:
            self.selected = "missiles" \
                if self.selected == "none" and self.missiles > 0 \
                else "none"
        direction = None
        if "RIGHT" in b:
            direction = "RIGHT"
        elif "LEFT" in b:
            direction = "LEFT"
        if direction:
            self.facing = direction
        target = 3.0 if direction == "RIGHT" else \
            -3.0 if direction == "LEFT" else 0.0
        if self.vx < target:
            self.vx = min(self.vx + 0.6, target)
        elif self.vx > target:
            self.vx = max(self.vx - 0.6, target)
        if "X" in b and "X" not in self.prev:
            kind = "missile" if self.selected == "missiles" \
                else "beam"
            if kind == "missile":
                if self.missiles > 0:
                    self.missiles -= 1
                    self.shots.append([self.x, 1 if
                                       self.facing == "RIGHT"
                                       else -1, kind])
            else:
                self.shots.append([self.x, 1 if
                                   self.facing == "RIGHT"
                                   else -1, kind])
        live = []
        for sx, sd, kind in self.shots:
            sx += 8 * sd
            if self.has_door and self.hp > 0 and \
                    (sx - self.door_x) * sd >= -4:
                if kind == self.door_kind:
                    self.hp -= 1
                    if self.hp == 0:
                        self.opened_at = self.frame
                continue  # the shot dies on the cap either way
            if abs(sx) < 2000:
                live.append([sx, sd, kind])
        self.shots = live
        nx = self.x + self.vx
        if nx < 20:
            nx = 20.0
        limit = 236.0                       # the east wall
        if self.has_door:
            if self.hp > 0:
                limit = float(self.door_x)  # closed cap
            elif self.opened_at is not None and \
                    self.frame - self.opened_at < 40:
                limit = float(self.door_x + 12)   # inner edge
            else:
                limit = 2000.0              # doorway open
        if nx > limit:
            nx = limit
        self.x = nx
        if self.has_door and self.opened_at is not None and \
                self.frame - self.opened_at >= 40 and \
                self.x > self.door_x + 24:
            self.transition = 20
            self.game_state = 11
        self.prev = b


def sim_hands(**kw):
    world = DoorWorld(**kw)
    core = DoorCore(world)
    return Hands(core, vision=DoorVision(world)), core, world


def stub_tests():
    # no vision -> rejected_invalid, zero frames
    core = DoorCore(DoorWorld())
    h = Hands(core, vision=None)
    r = h.cross_door("RIGHT")
    check("stub: no vision rejected",
          r["status"] == "rejected_invalid"
          and r["frames_advanced"] == 0 and core.frame_count == 0,
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))

    # bad args incl. expect_room abuse -> rejected_invalid
    h, core, _ = sim_hands()
    rs = [h.cross_door("UP"), h.cross_door("DOWN"),
          h.cross_door("RIGHT", max_frames=0),
          h.cross_door("RIGHT", expect_room="9E9F"),
          h.cross_door("RIGHT", expect_room=0x10000),
          h.cross_door("RIGHT", expect_room=0x9F11)]
    check("stub: bad args rejected",
          all(r["status"] == "rejected_invalid"
              and r["frames_advanced"] == 0 for r in rs),
          "statuses=%s" % [r["status"] for r in rs])

    # beam door -> ok, stage arrival-verify, expect_room met
    h, core, w = sim_hands()
    r = h.cross_door("RIGHT", expect_room=0x9E9F)
    check("stub: beam door ok + stage",
          r["status"] == "ok" and r["stage"] == "arrival-verify"
          and r["opener"] == "beam" and r["door"] == "beam"
          and r["start_room"] == 0x9F11 and r["end_room"] == 0x9E9F
          and r["missiles_before"] == 5
          and r["missiles_after"] == 5,
          "status=%s stage=%s rooms=%04X->%04X M=%s->%s"
          % (r["status"], r["stage"], r["start_room"],
             r["end_room"], r["missiles_before"],
             r["missiles_after"]))

    # wrong expect_room -> failed_blocked at transition,
    # end_room tells where she actually arrived
    h, core, w = sim_hands()
    r = h.cross_door("RIGHT", expect_room=0xA107)
    check("stub: wrong expect_room blocked",
          r["status"] == "failed_blocked"
          and r["stage"] == "transition"
          and r["end_room"] == 0x9E9F,
          "status=%s stage=%s end_room=%04X"
          % (r["status"], r["stage"], r["end_room"]))

    # missile door, full rack -> ok via the ladder, 5 spent
    h, core, w = sim_hands(door_kind="missile")
    r = h.cross_door("RIGHT", expect_room=0x9E9F)
    check("stub: missile door ladder ok",
          r["status"] == "ok" and r["opener"] == "missile"
          and r["door"] == "missile"
          and r["missiles_before"] == 5
          and r["missiles_after"] == 0
          and r["shots_fired"] >= 7
          and r["end_room"] == 0x9E9F,
          "status=%s opener=%s M=%s->%s shots=%s"
          % (r["status"], r["opener"], r["missiles_before"],
             r["missiles_after"], r["shots_fired"]))

    # missile door, rack below cost -> hard refusal, 0 spent
    h, core, w = sim_hands(door_kind="missile", missiles=4)
    r = h.cross_door("RIGHT")
    check("stub: missile door 4 refused",
          r["status"] == "rejected_insufficient_ammo"
          and r["stage"] == "open"
          and r["missiles_before"] == 4
          and r["missiles_after"] == 4
          and r["end_room"] == 0x9F11,
          "status=%s stage=%s M=%s->%s frames=%d"
          % (r["status"], r["stage"], r["missiles_before"],
             r["missiles_after"], r["frames_advanced"]))

    # missile door, empty rack -> hard refusal
    h, core, w = sim_hands(door_kind="missile", missiles=0)
    r = h.cross_door("RIGHT")
    check("stub: missile door 0 refused",
          r["status"] == "rejected_insufficient_ammo"
          and r["missiles_after"] == 0,
          "status=%s frames=%d" % (r["status"],
                                   r["frames_advanced"]))

    # plain wall, rack below cost -> refusal (beam-proof is
    # beam-proof; the intent cannot tell a wall from a pink
    # door, and the refusal is the honest stop)
    h, core, w = sim_hands(has_door=False, missiles=3)
    r = h.cross_door("RIGHT")
    check("stub: wall 3 missiles refused",
          r["status"] == "rejected_insufficient_ammo"
          and r["missiles_before"] == 3
          and r["missiles_after"] == 3,
          "status=%s M=%s->%s" % (r["status"],
                                  r["missiles_before"],
                                  r["missiles_after"]))

    # plain wall, full rack -> ladder spent, failed_blocked
    h, core, w = sim_hands(has_door=False)
    r = h.cross_door("RIGHT")
    check("stub: wall full rack blocked",
          r["status"] == "failed_blocked"
          and r["door"] == "undetermined"
          and r["stage"] == "open"
          and r["missiles_before"] == 5
          and r["missiles_after"] == 0
          and r["end_room"] == 0x9F11,
          "status=%s door=%s M=%s->%s frames=%d"
          % (r["status"], r["door"], r["missiles_before"],
             r["missiles_after"], r["frames_advanced"]))

    # escalation forbidden by the caller -> no refusal, no
    # missiles spent, plain failed_blocked
    h, core, w = sim_hands(door_kind="missile")
    r = h.cross_door("RIGHT", allow_missile=False)
    check("stub: missile door escalation off",
          r["status"] == "failed_blocked"
          and r["missiles_after"] == 5,
          "status=%s M_after=%s" % (r["status"],
                                    r["missiles_after"]))

    # tiny budget -> failed_budget in the approach stage
    h, core, w = sim_hands()
    r = h.cross_door("RIGHT", max_frames=10)
    check("stub: tiny budget",
          r["status"] == "failed_budget"
          and r["stage"] == "approach",
          "status=%s stage=%s frames=%d"
          % (r["status"], r["stage"], r["frames_advanced"]))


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
        return Hands(core, vision=vis, session_id="test-t4-spec")

    h = load(PAST_9E9F)
    r1 = h.cross_door("LEFT", expect_room=0x9E9F)
    check("live: 9F11 west door -> 9E9F",
          r1["status"] == "ok" and r1["stage"] == "arrival-verify"
          and r1["start_room"] == 0x9F11
          and r1["end_room"] == 0x9E9F
          and vis.report()["energy"] == 99,
          "status=%s stage=%s rooms=%04X->%04X frames=%d end=%s"
          % (r1["status"], r1["stage"], r1["start_room"],
             r1["end_room"], r1["frames_advanced"], r1["end_pos"]))
    r2 = h.cross_door("RIGHT", expect_room=0x9F11)
    check("live: 9E9F east door -> 9F11",
          r2["status"] == "ok" and r2["stage"] == "arrival-verify"
          and r2["start_room"] == 0x9E9F
          and r2["end_room"] == 0x9F11
          and vis.report()["energy"] == 99,
          "status=%s stage=%s rooms=%04X->%04X frames=%d end=%s"
          % (r2["status"], r2["stage"], r2["start_room"],
             r2["end_room"], r2["frames_advanced"], r2["end_pos"]))

    h = load(MISSILES)
    r3 = h.cross_door("RIGHT", expect_room=0x9F11)
    check("live: A107 east door -> 9F11 alcove",
          r3["status"] == "ok" and r3["stage"] == "arrival-verify"
          and r3["start_room"] == 0xA107
          and r3["end_room"] == 0x9F11
          and r3["missiles_before"] == 5
          and r3["missiles_after"] == 5
          and vis.report()["energy"] == 99,
          "status=%s stage=%s rooms=%04X->%04X frames=%d end=%s"
          % (r3["status"], r3["stage"], r3["start_room"],
             r3["end_room"], r3["frames_advanced"], r3["end_pos"]))
    r4 = h.cross_door("LEFT", expect_room=0xA107)
    check("live: 9F11 alcove -> A107",
          r4["status"] == "ok" and r4["stage"] == "arrival-verify"
          and r4["start_room"] == 0x9F11
          and r4["end_room"] == 0xA107
          and vis.report()["energy"] == 99,
          "status=%s stage=%s rooms=%04X->%04X frames=%d end=%s"
          % (r4["status"], r4["stage"], r4["start_room"],
             r4["end_room"], r4["frames_advanced"], r4["end_pos"]))

    # The refusal, live: from volt_past_9e9f the top floor
    # east is barred at x=59 by a block formation cross_door
    # cannot pass (the pink door beyond it is not reachable
    # on foot -- build/t4_dev3.py). Beam cycles fail there,
    # the rack is empty (0 < MISSILE_DOOR_COST), and the
    # intent must refuse, spending nothing.
    h = load(PAST_9E9F)
    r5 = h.cross_door("RIGHT", expect_room=0x9F64)
    check("live: refusal, empty rack",
          r5["status"] == "rejected_insufficient_ammo"
          and r5["stage"] == "open"
          and r5["end_room"] == 0x9F11
          and r5["missiles_before"] == 0
          and r5["missiles_after"] == 0
          and vis.report()["energy"] == 99,
          "status=%s stage=%s M=%s->%s frames=%d end=%s"
          % (r5["status"], r5["stage"], r5["missiles_before"],
             r5["missiles_after"], r5["frames_advanced"],
             r5["end_pos"]))

    # The ladder at a real non-door: A107 west (statue/wall).
    h = load(MISSILES)
    r6 = h.cross_door("LEFT")
    check("live: A107 west ladder spent",
          r6["status"] == "failed_blocked"
          and r6["door"] == "undetermined"
          and r6["stage"] == "open"
          and r6["missiles_before"] == 5
          and r6["missiles_after"] == 0
          and r6["end_room"] == 0xA107
          and vis.report()["energy"] == 99,
          "status=%s door=%s M=%s->%s frames=%d"
          % (r6["status"], r6["door"], r6["missiles_before"],
             r6["missiles_after"], r6["frames_advanced"]))

    h = load(PAST_9E9F)
    r7 = h.cross_door("LEFT", max_frames=10)
    check("live: tiny budget",
          r7["status"] == "failed_budget"
          and r7["stage"] == "approach"
          and vis.report()["energy"] == 99,
          "status=%s stage=%s frames=%d"
          % (r7["status"], r7["stage"], r7["frames_advanced"]))

    core.close()


def main():
    stub_tests()
    live_tests()
    passed = sum(results)
    print("T4 DOOR: %d/%d checks passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
