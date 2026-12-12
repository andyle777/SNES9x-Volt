#!/usr/bin/env python3
"""test_t1_hardening.py -- focused tests for the T1 motor-contract
hardening (Leia review, 12 Dec 2026; Andy-approved work order).

Covers:
  (a) stale framebuffer: frame_rgb()/pixel_at()/save_screenshot()
      raise StaleFrameError after load_state(), and succeed again
      after exactly one rendered frame. No auto-advance: the frame
      counter must not move between load_state() and the raise.
  (b) atomic save_state: the target file lands complete and
      loadable, byte-size equals the core's serialize size, and no
      temp files are left in the directory.
  (c) hands freshness binding: a mismatched expected_start_frame is
      rejected as "rejected_stale_observation" advancing ZERO frames
      (and does not consume the seq); a matching one executes.
      Back-compat: no expected_start_frame still executes, replayed
      seq still "rejected_stale", 120-frame cap still applies,
      session_id is carried in every receipt.
  (d) close() is idempotent: a second close() is a no-op.

Run: python3 test_t1_hardening.py   (exit 0 = all pass)
States are created inside a temp dir; nothing under states/ or
roms/ is written.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from driver import LibretroCore, StaleFrameError  # noqa: E402
from hands import Hands  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(BASE, "bin", "snes9x_libretro.so")
ROM = os.path.join(BASE, "roms", "test.sfc")
results = []


def check(name, ok, detail):
    results.append(ok)
    print("CHECK %-34s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


def main():
    tmp = tempfile.mkdtemp(prefix="volt-t1-")
    state = os.path.join(tmp, "t1.state")

    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    core.load_game(ROM)
    core.run_frames(120)

    # -- (b) atomic save -------------------------------------------------
    size = core.save_state(state)
    leftovers = sorted(os.listdir(tmp))
    check("atomic save lands complete",
          os.path.isfile(state) and os.path.getsize(state) == size
          and size == core.state_size(),
          "%s (%d bytes, serialize size %d)" % (state, size,
                                                core.state_size()))
    check("no temp files left behind", leftovers == ["t1.state"],
          "dir contents: %s" % leftovers)

    # -- (a) stale framebuffer -------------------------------------------
    core.run_frames(30)
    before = core.frame_count
    core.load_state(state)
    raised = {}
    for name, fn in (("frame_rgb", core.frame_rgb),
                     ("pixel_at", lambda: core.pixel_at(0, 0)),
                     ("save_screenshot",
                      lambda: core.save_screenshot(
                          os.path.join(tmp, "x.png")))):
        try:
            fn()
            raised[name] = None
        except StaleFrameError as exc:
            raised[name] = str(exc)
    check("frame accessors raise when stale",
          all(raised.values()),
          "; ".join("%s -> %s" % (k, "StaleFrameError" if v else "NO RAISE")
                    for k, v in raised.items()))
    check("no auto-advance on stale read",
          core.frame_count == before,
          "frame_count %d before and after the rejected reads" % before)
    core.run_frames(1)
    try:
        w, h, _ = core.frame_rgb()
        fresh = (w, h) == (256, 224)
        fresh_detail = "one rendered frame -> frame_rgb OK (%dx%d)" % (w, h)
    except StaleFrameError:
        fresh, fresh_detail = False, "still stale after 1 rendered frame"
    check("fresh after one rendered frame", fresh, fresh_detail)
    centre = core.pixel_at(128, 112)
    check("loaded state is the saved one", centre == (255, 0, 0),
          "centre pixel %s after load + rerun" % (centre,))

    # -- (c) hands freshness binding --------------------------------------
    core.run_frames(9)  # any count; the checks below read frame_count live
    hands = Hands(core)
    fc = core.frame_count
    r = hands.execute({"seq": 1, "buttons": [], "frames": 5,
                       "expected_start_frame": fc + 999})
    check("mismatch rejected, zero frames",
          r["status"] == "rejected_stale_observation"
          and r["frames_advanced"] == 0 and core.frame_count == fc
          and hands.last_seq == 0,
          "status=%s advanced=%s frame_count %d->%d last_seq=%d"
          % (r["status"], r["frames_advanced"], fc, core.frame_count,
             hands.last_seq))
    r = hands.execute({"seq": 1, "buttons": [], "frames": 5,
                       "expected_start_frame": fc})
    check("match executes",
          r["status"] == "ok" and r["frames_advanced"] == 5
          and core.frame_count == fc + 5
          and r["start_frame"] == fc and r["end_frame"] == fc + 5,
          "status=%s advanced=%s frames %d->%d"
          % (r["status"], r["frames_advanced"], r["start_frame"],
             r["end_frame"]))
    r = hands.execute({"seq": 2, "buttons": [], "frames": 3})
    check("no expected_start_frame still ok",
          r["status"] == "ok" and r["frames_advanced"] == 3,
          "status=%s advanced=%s" % (r["status"], r["frames_advanced"]))
    r = hands.execute({"seq": 2, "buttons": [], "frames": 3})
    check("replayed seq still rejected_stale",
          r["status"] == "rejected_stale" and r["frames_advanced"] == 0,
          "status=%s" % r["status"])
    r = hands.batch([], 500)
    check("120-frame cap intact",
          r["status"] == "ok" and r["frames_advanced"] == 120,
          "requested 500, advanced %s" % r["frames_advanced"])
    check("session_id in every receipt",
          all(rec.get("session_id") == hands.session_id
              for rec in hands.receipts) and bool(hands.session_id),
          "session_id=%s across %d receipts"
          % (hands.session_id, len(hands.receipts)))
    r = hands.execute({"seq": 99, "buttons": [], "frames": 1,
                       "session_id": "someone-else"})
    check("foreign session_id rejected",
          r["status"] == "rejected_invalid" and r["frames_advanced"] == 0,
          "status=%s" % r["status"])

    # -- (d) close idempotent ---------------------------------------------
    core.close()
    try:
        core.close()
        closed_ok, detail = True, "second close() returned cleanly"
    except Exception as exc:  # noqa: BLE001
        closed_ok, detail = False, "second close() raised %r" % exc
    check("close() idempotent", closed_ok, detail)

    print("RESULT: %s (%d/%d checks passed)"
          % ("PASS" if all(results) else "FAIL",
             sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
