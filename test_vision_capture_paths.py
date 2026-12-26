#!/usr/bin/env python3
"""test_vision_capture_paths.py -- bare-filename capture paths.

Regression test for the vision.py makedirs guard (iroh-scan-2026-12-25
REPORT.md "Code-read pass" / logs/verification.md Addendum 34):
annotated_capture, annotated_capture_enemies and render_room used to
call os.makedirs(os.path.dirname(path), exist_ok=True) unguarded, so a
caller passing a bare filename (dirname '') raised FileNotFoundError.

Checks (all file writes happen inside a temp cwd; the repo dir and the
checkpoint are never written to -- the state is loaded, never saved):
  1. annotated_capture with a bare filename succeeds and writes it.
  2. annotated_capture_enemies with a bare filename succeeds.
  3. render_room with a bare filename succeeds.
  4. A directory-bearing path still works, including creating a
     not-yet-existing subdirectory (no regression).

Run: python3 test_vision_capture_paths.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from driver import LibretroCore  # noqa: E402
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


def is_png(path):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return False
    with open(path, "rb") as f:
        return f.read(8) == b"\x89PNG\r\n\x1a\n"


def main():
    if not os.path.isfile(PLATFORM):
        check("platform checkpoint present", False,
              "missing %s" % PLATFORM)
        print("RESULT %d/%d" % (sum(results), len(results)))
        return 1

    core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
    tmp = tempfile.mkdtemp(prefix="volt_capture_paths_")
    try:
        core.load_game(ROM)
        core.load_state(PLATFORM)  # load-only; no state is saved
        core.run_frames(30)        # settle; render a fresh frame
        vis = Vision(core)

        old_cwd = os.getcwd()
        os.chdir(tmp)
        try:
            # 1. bare filename: annotated_capture
            try:
                vis.annotated_capture("bare_capture.png")
                check("annotated_capture bare filename",
                      is_png("bare_capture.png"),
                      "wrote bare_capture.png in temp cwd")
            except Exception as e:
                check("annotated_capture bare filename", False, repr(e))

            # 2. bare filename: annotated_capture_enemies
            try:
                vis.annotated_capture_enemies("bare_enemies.png")
                check("annotated_capture_enemies bare filename",
                      is_png("bare_enemies.png"),
                      "wrote bare_enemies.png in temp cwd")
            except Exception as e:
                check("annotated_capture_enemies bare filename",
                      False, repr(e))

            # 3. bare filename: render_room (1x1 screens is enough to
            # exercise the capture path; tile data comes from WRAM)
            try:
                vis.render_room("bare_room.png", 1, 1)
                check("render_room bare filename",
                      is_png("bare_room.png"),
                      "wrote bare_room.png in temp cwd")
            except Exception as e:
                check("render_room bare filename", False, repr(e))

            # 4. directory-bearing path still works, incl. creating a
            # new subdirectory (previous behaviour, no regression)
            try:
                vis.annotated_capture(os.path.join("sub", "dir_cap.png"))
                check("annotated_capture directory path",
                      is_png(os.path.join("sub", "dir_cap.png")),
                      "created sub/ and wrote dir_cap.png")
            except Exception as e:
                check("annotated_capture directory path", False, repr(e))
        finally:
            os.chdir(old_cwd)
    finally:
        core.close()
        for root, _dirs, files in os.walk(tmp, topdown=False):
            for name in files:
                os.remove(os.path.join(root, name))
            os.rmdir(root)

    print("RESULT %d/%d" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
