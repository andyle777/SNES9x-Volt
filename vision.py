#!/usr/bin/env python3
"""vision.py -- perception layer for the headless snes9x frontend.

Wraps a driver.LibretroCore and gives the player structured sight:

  report()            avatar + world state read from WRAM (room, position,
                      energy, game state, raw pose block).
  enemies()           active enemy slots read from the WRAM enemy
                      structs (slot, ID, room + screen position,
                      on-screen flag). Addresses verified empirically
                      against sprites -- see the method's docstring.
  screen_pos()        Samus's on-screen pixel position, from the layer-1
                      scroll registers in WRAM.
  annotated_capture() the current frame upscaled 3x nearest-neighbour with
                      a marker box drawn on Samus.
  annotated_capture_enemies()
                      same, plus a yellow marker box on every on-screen
                      enemy from enemies().
  render_room()       a colour-coded PNG of the whole current room,
                      rendered from the decompressed tile data in WRAM
                      (tile type = high nibble of each tile's 2nd byte).
  watched_run()       run frames like core.run_frames, but auto-capture an
                      annotated frame whenever the room or game state
                      changes, plus one every `every` frames.
  capture_png_bytes() the model-bound capture (module function): frame
                      upscaled last, encoded in memory as PNG at
                      compress_level=1; nothing touches disk.
  ChangeGate          mean-abs-diff change gate over successive
                      terminal frames; unchanged streaks double as
                      stuck detection.

Stdlib only, same as driver.py. Tile/door semantics were calibrated
empirically against known rooms during the Zebes trek (see
logs/verification.md): 0 air, 1 slope, 5 shot-block, 8 solid,
9/C/D door tiles, B/F special.
"""

import os
import struct
import zlib

from driver import write_png

# WRAM addresses (verified against the HUD / known rooms)
A_ROOM = 0x079B
A_GAME_STATE = 0x0998
A_ENERGY = 0x09C2
A_ENERGY_MAX = 0x09C4
A_SAMUS_X = 0x0AF6
A_SAMUS_Y = 0x0AFA
A_SCROLL_X = 0x0911   # layer 1 X scroll (verified in test_vision.py)
A_SCROLL_Y = 0x0915   # layer 1 Y scroll
A_POSE = 0x0A1C       # pose/movement block, reported raw (16 bytes)
LEVEL_DATA = 0x10002  # decompressed room tiles, whole-room row-major

# Enemy structs (verified empirically -- see enemies() docstring):
# 24 slots x 0x40 bytes from $0F78; +0x00 ID, +0x02 X, +0x04 X subpixel,
# +0x06 Y, +0x08 Y subpixel. Positions are signed 16-bit room pixels.
A_ENEMY_BASE = 0x0F78
ENEMY_SLOTS = 24
ENEMY_STRIDE = 0x40
ENEMY_PARK_Y = -192   # $FF40: a despawned enemy keeps its ID with Y
                      # parked here (Ceres Ridley after he leaves)

TILE_RGB = {
    0x0: (12, 12, 20),     # air
    0x1: (0, 150, 150),    # slope
    0x5: (255, 140, 0),    # shot-block / floor-door
    0x8: (128, 118, 104),  # solid
    0x9: (70, 130, 255),   # door cap
    0xB: (0, 200, 200),    # special (door-related)
    0xC: (70, 130, 255),   # door cap
    0xD: (120, 180, 255),  # door centre
    0xF: (190, 60, 255),   # special
}
TILE_RGB_DEFAULT = (150, 40, 40)

SAMUS_RGB = (255, 0, 255)  # magenta marker
ENEMY_RGB = (255, 255, 0)  # yellow marker


def _ensure_parent_dir(path):
    """Create path's parent directory if it has one. A bare filename
    has dirname '' and needs no makedirs -- calling os.makedirs('')
    raises FileNotFoundError."""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)


class Vision:
    def __init__(self, core):
        self.core = core
        lib = core.lib
        import ctypes
        fn = lib.retro_get_memory_data
        # An unbound CDLL function defaults restype to c_int, NOT
        # None -- the old `restype is None` guard never fired, so
        # Vision only worked when the caller (framepair.py, session
        # scripts) had set the pointer restype first. Treat the c_int
        # default as unset and bind the WRAM pointer type here.
        # (Found by test_t2_motor.py, 12 Dec 2026.)
        if getattr(fn, "restype", None) in (None, ctypes.c_int):
            fn.restype = ctypes.POINTER(ctypes.c_ubyte * 0x20000)
        self._ram = fn(2).contents

    # -- raw reads ---------------------------------------------------------

    def u8(self, off):
        return self._ram[off]

    def u16(self, off):
        return self._ram[off] | (self._ram[off + 1] << 8)

    def s16(self, off):
        v = self.u16(off)
        return v - 0x10000 if v >= 0x8000 else v

    # -- avatar / world state ----------------------------------------------

    def report(self):
        return {
            "room": self.u16(A_ROOM),
            "game_state": self.u8(A_GAME_STATE),
            "samus_x": self.u16(A_SAMUS_X),
            "samus_y": self.u16(A_SAMUS_Y),
            "energy": self.u16(A_ENERGY),
            "energy_max": self.u16(A_ENERGY_MAX),
            "scroll_x": self.u16(A_SCROLL_X),
            "scroll_y": self.u16(A_SCROLL_Y),
            "pose_raw": bytes(self._ram[A_POSE:A_POSE + 16]).hex(),
        }

    def screen_pos(self):
        """Samus's position in screen pixels (framebuffer coordinates)."""
        r = self.report()
        return (r["samus_x"] - r["scroll_x"], r["samus_y"] - r["scroll_y"])

    # -- enemies ------------------------------------------------------------

    def enemies(self):
        """Active enemy slots: [{slot, id, x, y, screen_x, screen_y,
        on_screen}]. (x, y) is the enemy's reference point in room
        pixels; screen_* subtracts the layer-1 scroll, the same
        conversion screen_pos() uses for Samus.

        Layout verified empirically (logs/verification.md Addendum 6),
        not taken from a RAM map on faith: 24 structs of 0x40 bytes at
        $0F78, ID at +0x00, X at +0x02, Y at +0x06 (subpixel fractions
        at +0x04/+0x08). During a replayed Ceres Ridley fight the
        slot-0 fields swept X 41..224 / Y -18..176 in step with his
        sprite, and boxes drawn at the converted positions landed on
        his body at (87,124), (174,19) and (41,160). In Brinstar entry
        9E9F the same offsets gave seven dormant spawns at coherent
        positions, two of them pixel-exact on the searchlight sprite.

        Positions are signed: Ridley flies to Y=-18, and an enemy that
        flies out of a room can linger frozen just past the edge with
        its ID still set -- it reports as off-screen, which is the
        truth as far as the structs tell it. A slot counts as active
        when ID != 0 and Y != ENEMY_PARK_Y: a despawned enemy keeps
        its ID with Y parked at -192 (Ridley after he leaves Ceres).
        """
        r = self.report()
        out = []
        for slot in range(ENEMY_SLOTS):
            base = A_ENEMY_BASE + slot * ENEMY_STRIDE
            eid = self.u16(base)
            if eid == 0:
                continue
            x = self.s16(base + 2)
            y = self.s16(base + 6)
            if y == ENEMY_PARK_Y:
                continue
            sx, sy = x - r["scroll_x"], y - r["scroll_y"]
            out.append({
                "slot": slot,
                "id": eid,
                "x": x,
                "y": y,
                "screen_x": sx,
                "screen_y": sy,
                "on_screen": 0 <= sx < 256 and 0 <= sy < 224,
            })
        return out

    # -- annotated frame capture --------------------------------------------

    def annotated_capture(self, path, scale=3):
        w, h, rgb = self.core.frame_rgb()
        out_w, out_h = w * scale, h * scale
        out = bytearray(out_w * out_h * 3)
        for y in range(h):
            for x in range(w):
                src = (y * w + x) * 3
                px = rgb[src:src + 3]
                for dy in range(scale):
                    base = ((y * scale + dy) * out_w + x * scale) * 3
                    for dx in range(scale):
                        o = base + dx * 3
                        out[o:o + 3] = px
        # marker box on Samus: her reference point sits ~21 px above her
        # feet and her standing sprite spans ~37 px above the feet, so
        # the box runs from ref-20 (head) to ref+22 (feet). Verified
        # against shots/vision/nav40_annotated.png.
        sx, sy = self.screen_pos()
        x0, y0 = (sx - 10) * scale, (sy - 20) * scale
        x1, y1 = (sx + 10) * scale, (sy + 22) * scale
        thick = max(2, scale)
        for y in range(max(0, y0), min(out_h, y1)):
            for x in range(max(0, x0), min(out_w, x1)):
                if x - x0 < thick or x1 - 1 - x < thick or \
                        y - y0 < thick or y1 - 1 - y < thick:
                    o = (y * out_w + x) * 3
                    out[o:o + 3] = bytes(SAMUS_RGB)
        _ensure_parent_dir(path)
        return write_png(path, out_w, out_h, bytes(out))

    def annotated_capture_enemies(self, path, scale=3):
        """annotated_capture() plus a yellow box on each on-screen
        enemy from enemies(). The enemy box is +/-14 px around the
        enemy's reference point: sprite extents vary by type (a 4-px
        ambient bug vs Ridley, whose anchor sits inside his torso),
        so the box marks the anchor, not the sprite's bounding box.
        Verified against the Ceres Ridley fight and 9E9F / 975C
        (logs/verification.md Addendum 6)."""
        w, h, rgb = self.core.frame_rgb()
        out_w, out_h = w * scale, h * scale
        out = bytearray(out_w * out_h * 3)
        for y in range(h):
            for x in range(w):
                src = (y * w + x) * 3
                px = rgb[src:src + 3]
                for dy in range(scale):
                    base = ((y * scale + dy) * out_w + x * scale) * 3
                    for dx in range(scale):
                        o = base + dx * 3
                        out[o:o + 3] = px

        def box(cx, cy, hx, hy, colour):
            x0, y0 = (cx - hx) * scale, (cy - hy) * scale
            x1, y1 = (cx + hx) * scale, (cy + hy) * scale
            thick = max(2, scale)
            for yy in range(max(0, y0), min(out_h, y1)):
                for xx in range(max(0, x0), min(out_w, x1)):
                    if xx - x0 < thick or x1 - 1 - xx < thick or \
                            yy - y0 < thick or y1 - 1 - yy < thick:
                        o = (yy * out_w + xx) * 3
                        out[o:o + 3] = bytes(colour)

        sx, sy = self.screen_pos()
        box(sx, sy + 1, 10, 21, SAMUS_RGB)  # ref-20 .. ref+22, as above
        for e in self.enemies():
            if e["on_screen"]:
                box(e["screen_x"], e["screen_y"], 14, 14, ENEMY_RGB)
        _ensure_parent_dir(path)
        return write_png(path, out_w, out_h, bytes(out))

    def tile_type(self, tx, ty, room_width_tiles):
        idx = ty * room_width_tiles + tx
        return (self._ram[LEVEL_DATA + idx * 2 + 1] >> 4) & 0xF

    def render_room(self, path, width_screens, height_screens, px=4):
        wt, ht = width_screens * 16, height_screens * 16
        out = bytearray(wt * px * ht * px * 3)
        for ty in range(ht):
            for tx in range(wt):
                col = TILE_RGB.get(self.tile_type(tx, ty, wt),
                                   TILE_RGB_DEFAULT)
                for dy in range(px):
                    base = ((ty * px + dy) * wt * px + tx * px) * 3
                    for dx in range(px):
                        o = base + dx * 3
                        out[o:o + 3] = bytes(col)
        # Samus marker: fill her tile magenta with a white core.
        r = self.report()
        stx, sty = r["samus_x"] // 16, r["samus_y"] // 16
        if 0 <= stx < wt and 0 <= sty < ht:
            for dy in range(px):
                for dx in range(px):
                    o = ((sty * px + dy) * wt * px + stx * px + dx) * 3
                    core_px = px // 4 <= dx < px - px // 4 and \
                        px // 4 <= dy < px - px // 4
                    out[o:o + 3] = bytes((255, 255, 255) if core_px
                                         else SAMUS_RGB)
        _ensure_parent_dir(path)
        return write_png(path, wt * px, ht * px, bytes(out))

    # -- event-triggered capture during movement ------------------------------

    def watched_run(self, frames, script=None, tag="watch", every=120,
                    outdir="shots/vision"):
        script = script or {}
        events = []
        last_room, last_state = self.u16(A_ROOM), self.u8(A_GAME_STATE)
        for i in range(frames):
            self.core.current_buttons = set(script.get(i, ()))
            self.core.lib.retro_run()
            self.core.frame_count += 1
            room, state = self.u16(A_ROOM), self.u8(A_GAME_STATE)
            if room != last_room or state != last_state or \
                    (every and i % every == 0):
                path = os.path.join(outdir, "%s_%04d.png" % (tag, i))
                self.annotated_capture(path)
                events.append({"frame": i, "room": room,
                               "game_state": state, "path": path})
                last_room, last_state = room, state
        self.core.current_buttons = set()
        return events


# ---------------------------------------------------------------------------
# capture slimming (Andy's two additions, FORK.md 11 Dec 2026 addendum)
#
# 1. Model-bound captures are encoded as PNG at compress_level=1, in
#    memory. Upscale is always the LAST step before encode, never
#    before; nothing on this path touches disk (logging stays
#    asynchronous and off the decision path).
# 2. A change gate: mean-abs-diff between successive terminal frames.
#    Unchanged -> the caller extends the previous action without a
#    model call; a long unchanged streak doubles as stuck detection.
# ---------------------------------------------------------------------------


def encode_png_bytes(width, height, rgb, level=1):
    """Encode an 8-bit RGB frame to PNG bytes in memory (stdlib zlib
    at the given compress level; 1 = fastest, per the addendum)."""
    def chunk(typ, data):
        return (struct.pack(">I", len(data)) + typ + data +
                struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))

    stride = width * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride]
                   for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, level)) +
            chunk(b"IEND", b""))


def upscale_rgb(width, height, rgb, scale):
    """Integer nearest-neighbour upscale of an RGB frame. On the
    model-bound path this is the last step before encode."""
    if scale == 1:
        return width, height, rgb
    out_w, out_h = width * scale, height * scale
    out = bytearray(out_w * out_h * 3)
    for y in range(height):
        for x in range(width):
            src = (y * width + x) * 3
            px = rgb[src:src + 3]
            for dy in range(scale):
                base = ((y * scale + dy) * out_w + x * scale) * 3
                for dx in range(scale):
                    o = base + dx * 3
                    out[o:o + 3] = px
    return out_w, out_h, bytes(out)


def mean_abs_diff(rgb_a, rgb_b):
    """Mean absolute per-byte difference between two equal-length RGB
    frames (0.0 = identical). Raises ValueError on a size mismatch --
    a changed frame size is a scene change, not a diff."""
    if len(rgb_a) != len(rgb_b):
        raise ValueError("frame size mismatch: %d vs %d bytes"
                         % (len(rgb_a), len(rgb_b)))
    if not rgb_a:
        return 0.0
    return sum(abs(a - b) for a, b in zip(rgb_a, rgb_b)) / len(rgb_a)


class ChangeGate:
    """Change gate over successive terminal frames.

    check(rgb) -> {"changed": bool, "diff": float | None,
                   "stuck": bool, "unchanged_streak": int}
    The first frame seen counts as changed (diff None). A frame is
    unchanged when its mean-abs-diff against the previous frame is
    <= threshold. `stuck` fires once unchanged_streak exceeds
    stuck_after -- the same signal that saves a model call doubles
    as stuck detection.
    """

    def __init__(self, threshold=1.0, stuck_after=30):
        self.threshold = float(threshold)
        self.stuck_after = int(stuck_after)
        self._prev = None
        self.unchanged_streak = 0

    def check(self, rgb):
        if self._prev is None:
            self._prev = bytes(rgb)
            self.unchanged_streak = 0
            return {"changed": True, "diff": None, "stuck": False,
                    "unchanged_streak": 0}
        diff = mean_abs_diff(self._prev, rgb)
        self._prev = bytes(rgb)
        changed = diff > self.threshold
        if changed:
            self.unchanged_streak = 0
        else:
            self.unchanged_streak += 1
        return {"changed": changed, "diff": diff,
                "stuck": self.unchanged_streak > self.stuck_after,
                "unchanged_streak": self.unchanged_streak}


def capture_png_bytes(vision, scale=3):
    """The model-bound capture: the core's current frame, upscaled
    LAST, encoded in memory at compress_level=1. Returns PNG bytes;
    nothing is written to disk."""
    w, h, rgb = vision.core.frame_rgb()
    w, h, rgb = upscale_rgb(w, h, rgb, scale)
    return encode_png_bytes(w, h, rgb, level=1)
