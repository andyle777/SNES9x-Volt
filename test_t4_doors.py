#!/usr/bin/env python3
"""test_t4_doors.py -- tests for the T4 intent primitive
(Leia Intent Motor Library stage 4; Andy-approved work order,
14 Dec 2026): cross_door.

Two layers:
  (a) contract logic, on a stub door world (no ROM): a flat
      room with one right-hand door. The door opens to its
      weapon (beam door / missile door), lets Samus advance
      partway into the doorway, finishes opening, and crossing
      the threshold runs a hands-off transition (game state 11,
      inputs ignored) into the next room. Flags remove the door
      (a plain wall) or the missiles.
      - no Vision / no room read / vertical direction /
        malformed args -> "rejected_invalid", zero frames.
      - beam door -> "ok", opener "beam", room id changed,
        settled at the far entry.
      - missile door -> beam cycles make no advance, the
        escalation spends exactly one missile -> "ok",
        opener "missile", missiles 5 -> 4 in the receipt.
      - missile door with an empty rack -> "failed_blocked",
        door "undetermined" (never a guessed type, never a
        hang).
      - a plain wall (no door) -> "failed_blocked",
        "undetermined", after the full opener ladder.
      - a tiny budget -> "failed_budget".
  (b) live, on the real core (Andy's checkpoints loaded
      read-only, never written):
      - volt_past_9e9f: cross_door LEFT 9F11 -> 9E9F "ok"
        (beam), then cross_door RIGHT back to 9F11 "ok".
      - volt_missiles_clean: cross_door RIGHT A107 -> 9F11
        "ok" (beam; missiles untouched at 5), then cross_door
        LEFT back to A107 "ok".
      - volt_missiles_clean fresh: cross_door LEFT (A107's
        west wall / the Chozo statue -- no door) ->
        "failed_blocked", door "undetermined", the missile
        escalation ladder accounted (5 -> 0, in-session only:
        the ladder spends the full MISSILE_DOOR_COST before
        the facing is called undetermined).
      - volt_past_9e9f: cross_door LEFT with a 10-frame
        budget -> "failed_budget".
      ENERGY stays 99/99 across every live check.

Run: python3 test_t4_doors.py   (exit 0 = all pass)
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
# (a) stub door world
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
    """A small cartoon of the measured door behaviour: walk
    accel to 3 px/frame; a closed cap clamps Samus at door_x;
    the correct weapon's shot opens the cap -- she may advance
    to door_x + 12 (the doorway's inner edge) at once, and the
    doorway finishes opening 40 frames later; crossing
    door_x + 24 then runs a 20-frame transition (game state
    11, inputs ignored) that flips the room id and places her
    at the far entry (x=40), door closed behind her. SELECT
    toggles missile selection (only missiles owned); firing
    with missiles selected spends one and the projectile is a
    missile, which opens either door kind; a beam opens only
    a beam door. has_door=False leaves a plain wall."""

    def __init__(self, x=100, door_x=220, door_kind="beam",
                 missiles=5, has_door=True):
        self.x = float(x)
        self.y = 200
        self.vx = 0.0
        self.facing = "RIGHT"
        self.door_x = door_x
        self.door_kind = door_kind
        self.has_door = has_door
        self.missiles = missiles
        self.selected = "none"
        self.room = 0x9F11
        self.game_state = 8
        self.frame = 0
        self.opened_at = None     # frame the cap was shot open
        self.transition = 0
        self.shots = []           # [x, dir, kind]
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
        # projectiles
        live = []
        for sx, sd, kind in self.shots:
            sx += 8 * sd
            if self.has_door and self.opened_at is None and \
                    (sx - self.door_x) * sd >= -4:
                if kind == "missile" or \
                        self.door_kind == "beam":
                    self.opened_at = self.frame
                continue  # the shot dies on the cap either way
            if abs(sx) < 2000:
                live.append([sx, sd, kind])
        self.shots = live
        # movement + clamps
        nx = self.x + self.vx
        if nx < 20:
            nx = 20.0
        limit = 236.0                       # the east wall
        if self.has_door:
            if self.opened_at is None:
                limit = float(self.door_x)  # closed cap
            elif self.frame - self.opened_at < 40:
                limit = float(self.door_x + 12)   # inner edge
            else:
                limit = 2000.0              # doorway open
        if nx > limit:
            nx = limit
        self.x = nx
        # crossing?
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

    # vertical directions and malformed args -> rejected_invalid
    h, core, _ = sim_hands()
    rs = [h.cross_door("UP"), h.cross_door("DOWN"),
          h.cross_door("RIGHT", max_frames=0),
          h.cross_door("SIDEWAYS")]
    check("stub: bad args rejected",
          all(r["status"] == "rejected_invalid"
              and r["frames_advanced"] == 0 for r in rs),
          "statuses=%s" % [r["status"] for r in rs])

    # beam door -> ok, beam opener, room changed
    h, core, w = sim_hands()
    r = h.cross_door("RIGHT")
    check("stub: beam door ok",
          r["status"] == "ok" and r["opener"] == "beam"
          and r["door"] == "beam"
          and r["start_room"] == 0x9F11 and r["end_room"] == 0x9E9F
          and r["shots_fired"] >= 1
          and r["missiles_before"] == 5
          and r["missiles_after"] == 5,
          "status=%s opener=%s rooms=%04X->%04X shots=%s M=%s->%s"
          % (r["status"], r["opener"], r["start_room"],
             r["end_room"], r["shots_fired"], r["missiles_before"],
             r["missiles_after"]))

    # missile door -> beam fails, one missile spent, ok
    h, core, w = sim_hands(door_kind="missile")
    r = h.cross_door("RIGHT")
    check("stub: missile door ok via escalation",
          r["status"] == "ok" and r["opener"] == "missile"
          and r["door"] == "missile"
          and r["missiles_before"] == 5
          and r["missiles_after"] == 4
          and r["end_room"] == 0x9E9F,
          "status=%s opener=%s M=%s->%s end_room=%04X"
          % (r["status"], r["opener"], r["missiles_before"],
             r["missiles_after"], r["end_room"]))

    # missile door, empty rack -> the hard refusal
    # (Addendum 18: a rack below MISSILE_DOOR_COST at the
    # escalation point is rejected_insufficient_ammo)
    h, core, w = sim_hands(door_kind="missile", missiles=0)
    r = h.cross_door("RIGHT")
    check("stub: missile door no missiles refused",
          r["status"] == "rejected_insufficient_ammo"
          and r["door"] == "undetermined" and r["opener"] is None
          and r["end_room"] == 0x9F11
          and r["missiles_after"] == 0,
          "status=%s door=%s frames=%d"
          % (r["status"], r["door"], r["frames_advanced"]))

    # allow_missile=False on a missile door -> failed_blocked
    h, core, w = sim_hands(door_kind="missile")
    r = h.cross_door("RIGHT", allow_missile=False)
    check("stub: missile door escalation off blocked",
          r["status"] == "failed_blocked"
          and r["missiles_after"] == 5,
          "status=%s M_after=%s" % (r["status"], r["missiles_after"]))

    # plain wall (no door) -> failed_blocked, undetermined,
    # the escalation ladder spent in full (5 -> 0)
    h, core, w = sim_hands(has_door=False)
    r = h.cross_door("LEFT")
    check("stub: no door blocked",
          r["status"] == "failed_blocked"
          and r["door"] == "undetermined"
          and r["missiles_before"] == 5
          and r["missiles_after"] == 0
          and r["end_room"] == 0x9F11,
          "status=%s door=%s M=%s->%s frames=%d"
          % (r["status"], r["door"], r["missiles_before"],
             r["missiles_after"], r["frames_advanced"]))

    # tiny budget -> failed_budget
    h, core, w = sim_hands()
    r = h.cross_door("RIGHT", max_frames=10)
    check("stub: tiny budget",
          r["status"] == "failed_budget",
          "status=%s frames=%d" % (r["status"], r["frames_advanced"]))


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
        return Hands(core, vision=vis, session_id="test-t4")

    h = load(PAST_9E9F)
    r1 = h.cross_door("LEFT")
    check("live: 9F11 west door -> 9E9F",
          r1["status"] == "ok" and r1["opener"] == "beam"
          and r1["start_room"] == 0x9F11
          and r1["end_room"] == 0x9E9F
          and vis.report()["energy"] == 99,
          "status=%s opener=%s rooms=%04X->%04X frames=%d end=%s"
          % (r1["status"], r1["opener"], r1["start_room"],
             r1["end_room"], r1["frames_advanced"], r1["end_pos"]))
    r2 = h.cross_door("RIGHT")
    check("live: 9E9F east door -> 9F11",
          r2["status"] == "ok" and r2["opener"] == "beam"
          and r2["start_room"] == 0x9E9F
          and r2["end_room"] == 0x9F11
          and vis.report()["energy"] == 99,
          "status=%s opener=%s rooms=%04X->%04X frames=%d end=%s"
          % (r2["status"], r2["opener"], r2["start_room"],
             r2["end_room"], r2["frames_advanced"], r2["end_pos"]))

    h = load(MISSILES)
    r3 = h.cross_door("RIGHT")
    check("live: A107 east door -> 9F11 alcove",
          r3["status"] == "ok" and r3["opener"] == "beam"
          and r3["start_room"] == 0xA107
          and r3["end_room"] == 0x9F11
          and r3["missiles_before"] == 5
          and r3["missiles_after"] == 5
          and vis.report()["energy"] == 99,
          "status=%s opener=%s rooms=%04X->%04X frames=%d end=%s M=%s"
          % (r3["status"], r3["opener"], r3["start_room"],
             r3["end_room"], r3["frames_advanced"], r3["end_pos"],
             r3["missiles_after"]))
    r4 = h.cross_door("LEFT")
    check("live: 9F11 alcove -> A107",
          r4["status"] == "ok" and r4["opener"] == "beam"
          and r4["start_room"] == 0x9F11
          and r4["end_room"] == 0xA107
          and vis.report()["energy"] == 99,
          "status=%s opener=%s rooms=%04X->%04X frames=%d end=%s"
          % (r4["status"], r4["opener"], r4["start_room"],
             r4["end_room"], r4["frames_advanced"], r4["end_pos"]))

    h = load(MISSILES)
    r5 = h.cross_door("LEFT")
    check("live: A107 west (no door) blocked",
          r5["status"] == "failed_blocked"
          and r5["door"] == "undetermined"
          and r5["end_room"] == 0xA107
          and r5["missiles_before"] == 5
          and r5["missiles_after"] == 0
          and vis.report()["energy"] == 99,
          "status=%s door=%s M=%s->%s frames=%d"
          % (r5["status"], r5["door"], r5["missiles_before"],
             r5["missiles_after"], r5["frames_advanced"]))

    h = load(PAST_9E9F)
    r6 = h.cross_door("LEFT", max_frames=10)
    check("live: tiny budget fails as budget",
          r6["status"] == "failed_budget"
          and vis.report()["energy"] == 99,
          "status=%s frames=%d" % (r6["status"],
                                   r6["frames_advanced"]))

    core.close()


def main():
    stub_tests()
    live_tests()
    passed = sum(results)
    print("T4 DOORS: %d/%d checks passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
