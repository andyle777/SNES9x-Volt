#!/usr/bin/env python3
"""run2_server.py -- interactive single-process driver for the VOLT
fourth run (bank dash-spin, 27 Dec 2026, Andy's order).

One LibretroCore lives in this process for the whole run: the run's
only allowed state writes are states/volt_bombs.state and
states/volt_9f64_top.state, so progress cannot be bridged across
processes with intermediate saves. Commands arrive on stdin, one
line each, evaluated in this namespace; every command ends with a
===DONE=== marker line on stdout.

Button ids: B=0 Y=1 SELECT=2 START=3 UP=4 DOWN=5 LEFT=6 RIGHT=7
A=8 X=9 L=10 R=11.
"""
import hashlib
import os
import sys
import traceback

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from driver import LibretroCore          # noqa: E402
from vision import Vision                # noqa: E402
from hands import Hands                  # noqa: E402

CORE = os.path.join(BASE, "bin", "snes9x_libretro.so")
ROM = os.path.join(BASE, "roms", "Super Metroid (Japan, USA) (En,Ja).sfc")
ENTRY = os.path.join(BASE, "states", "volt_9f11_onplatform_clean.state")
BOMBS_STATE = os.path.join(BASE, "states", "volt_bombs.state")
TOP_STATE = os.path.join(BASE, "states", "volt_9f64_top.state")
HIJUMP_STATE = os.path.join(BASE, "states", "volt_hijump.state")

B, Y, SEL, START, UP, DOWN, LEFT, RIGHT, A, X, L, R = \
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
NAMES = {"B": B, "Y": Y, "SELECT": SEL, "START": START, "UP": UP,
         "DOWN": DOWN, "LEFT": LEFT, "RIGHT": RIGHT, "A": A, "X": X,
         "L": L, "R": R}

core = LibretroCore(CORE, system_dir=BASE, save_dir=BASE)
core.load_game(ROM)
v = Vision(core)
h = Hands(core, v, session_id="run4-bankdash-27dec")
core.load_state(ENTRY)
core.run_frames(45)


def st():
    """Compact state line; also returns the dict."""
    d = {"room": hex(v.u16(0x079B)), "gs": v.u16(0x0998),
         "x": v.u16(0x0AF6), "y": v.u16(0x0AFA),
         "pose": hex(v.u8(0x0A1C)), "move": hex(v.u8(0x0A1F)),
         "yrad": v.u16(0x0B00), "E": v.u16(0x09C2),
         "Emax": v.u16(0x09C4), "M": v.u16(0x09C6),
         "Mmax": v.u16(0x09C8), "items": hex(v.u16(0x09A4)),
         "items2": hex(v.u16(0x09A6)), "frame": core.frame_count}
    print("ST", d)
    return d


def hold(btns, n):
    s = set(btns)
    for _ in range(n):
        core.run_frames(1, {0: s})


def idle(n):
    core.run_frames(n)


def en():
    out = v.enemies()
    for e in out:
        print("EN", e)
    if not out:
        print("EN none")
    return out


def tile(tx, ty, stride):
    return v.tile_type(tx, ty, stride)


def word(tx, ty, stride):
    idx = ty * stride + tx
    return v.u16(0x10002 + idx * 2)


def grid(stride, r0, r1, c0, c1):
    chars = "0123456789ABCDEF"
    print("    " + "".join(str(c % 10) for c in range(c0, c1)))
    for ty in range(r0, r1):
        row = ""
        for tx in range(c0, c1):
            row += chars[tile(tx, ty, stride)]
        print("%3d %s" % (ty, row))


def doorscan(stride, rows, cols):
    """Cluster door-class tiles (types 9,B,C,D) in the level data."""
    hits = []
    for ty in range(rows):
        for tx in range(cols):
            t = tile(tx, ty, stride)
            if t in (0x9, 0xB, 0xC, 0xD):
                hits.append((tx, ty, hex(t), hex(word(tx, ty, stride))))
    for hh in hits:
        print("DOOR?", hh)
    print("door-class tiles:", len(hits))
    return hits


def shot(name):
    p = os.path.join(BASE, "shots", "run4_%s.png" % name)
    core.save_screenshot(p)
    print("SHOT", p)
    return p


def cross(direction, expect=None, missile=True, max_frames=1800):
    r = h.cross_door(direction, max_frames=max_frames,
                     allow_missile=missile, expect_room=expect)
    keep = {k: r.get(k) for k in
            ("status", "stage", "opener", "door", "shots_fired",
             "start_room", "end_room", "missiles_before",
             "missiles_after", "frames_advanced")}
    print("CROSS", keep)
    st()
    return r


def intent(name, *args, **kw):
    fn = getattr(h, name)
    r = fn(*args, **kw)
    keep = {k: r.get(k) for k in
            ("status", "stage", "frames_advanced", "start_pos",
             "end_pos", "apex_y", "kick_y", "kicks") if k in r}
    print("INTENT", name, keep)
    st()
    return r


def _guarded_save(path):
    if os.path.exists(path):
        print("SAVE REFUSED (exists):", path)
        return None
    core.save_state(path)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    print("SAVED", path, digest)
    return digest


def save_bombs():
    return _guarded_save(BOMBS_STATE)


def items_snap():
    return {hex(a): hex(v.u16(a)) for a in range(0x09A0, 0x09B2, 2)}


for _f in ("run2_lib.py", "run3_lib.py"):
    exec(open(os.path.join(BASE, "build", _f)).read())
print("LIBS LOADED")
print("SERVER READY")
st()
print("===DONE===")
sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    if line == "QUIT":
        break
    try:
        try:
            result = eval(line)
            if result is not None:
                print("=>", repr(result)[:2000])
        except SyntaxError:
            exec(line)
    except Exception:
        traceback.print_exc()
    print("===DONE===")
    sys.stdout.flush()

core.close()
print("SERVER CLOSED")
