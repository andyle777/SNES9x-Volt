#!/usr/bin/env python3
"""driver.py -- headless libretro frontend (Python stdlib only).

Loads a libretro core (default: Snes9x) via ctypes, feeds it a ROM,
runs a configurable number of frames with a scriptable joypad state,
captures the framebuffer to a PNG, and supports save states through
retro_serialize / retro_unserialize.

Usage:
    python3 driver.py ROM.sfc [--core CORE.so] [--frames N]
                    [--screenshot OUT.png] [--script JSON | @file.json]
                    [--save-state STATE] [--load-state STATE]

Input script format (JSON): maps a frame number or an inclusive frame
range to a list of joypad button names held during those frames:

    {"0-29": ["RIGHT"], "30": ["RIGHT", "B"], "45-50": ["START"]}

Button names: B Y SELECT START UP DOWN LEFT RIGHT A X L R L2 R2 L3 R3
"""

import argparse
import ctypes
import json
import os
import struct
import sys
import tempfile
import zlib
from ctypes import (CFUNCTYPE, POINTER, Structure, c_bool, c_char_p, c_double,
                    c_float, c_int, c_int16, c_size_t, c_uint, c_uint16,
                    c_uint64, c_void_p)

# ---------------------------------------------------------------------------
# libretro constants
# ---------------------------------------------------------------------------

RETRO_DEVICE_JOYPAD = 1
RETRO_DEVICE_ANALOG = 5
RETRO_DEVICE_ID_JOYPAD_MASK = 256

BUTTONS = {
    "B": 0, "Y": 1, "SELECT": 2, "START": 3, "UP": 4, "DOWN": 5,
    "LEFT": 6, "RIGHT": 7, "A": 8, "X": 9, "L": 10, "R": 11,
    "L2": 12, "R2": 13, "L3": 14, "R3": 15,
}

# enum retro_pixel_format
PIXEL_FORMAT_NAMES = {0: "0RGB1555", 1: "XRGB8888", 2: "RGB565"}
PIXEL_FORMAT_BPP = {0: 2, 1: 4, 2: 2}

# retro_environment_t command numbers (only the ones we act on; anything
# else is answered with False, which is the spec-correct "unsupported").
ENV_SET_ROTATION = 1
ENV_GET_OVERSCAN = 2
ENV_GET_CAN_DUPE = 3
ENV_SET_PERFORMANCE_LEVEL = 8
ENV_GET_SYSTEM_DIRECTORY = 9
ENV_SET_PIXEL_FORMAT = 10
ENV_SET_INPUT_DESCRIPTORS = 11
ENV_SET_KEYBOARD_CALLBACK = 12
ENV_SET_DISK_CONTROL_INTERFACE = 13
ENV_SET_HW_RENDER = 14
ENV_GET_VARIABLE = 15
ENV_SET_VARIABLES = 16
ENV_GET_VARIABLE_UPDATE = 17
ENV_SET_SUPPORT_NO_GAME = 18
ENV_GET_LOG_INTERFACE = 27
ENV_GET_SAVE_DIRECTORY = 31
ENV_SET_SYSTEM_AV_INFO = 32
ENV_SET_SUBSYSTEM_INFO = 34
ENV_SET_CONTROLLER_INFO = 35
ENV_SET_MEMORY_DESCRIPTORS = 36
ENV_SET_GEOMETRY = 37
ENV_GET_AUDIO_VIDEO_ENABLE = 47
ENV_GET_CORE_OPTIONS_VERSION = 52

RETRO_HW_FRAME_BUFFER_VALID = 0xFFFFFFFFFFFFFFFF

# ---------------------------------------------------------------------------
# libretro structures
# ---------------------------------------------------------------------------


class RetroSystemInfo(Structure):
    _fields_ = [("library_name", c_char_p),
                ("library_version", c_char_p),
                ("valid_extensions", c_char_p),
                ("need_fullpath", c_bool),
                ("block_extract", c_bool)]


class RetroGameInfo(Structure):
    _fields_ = [("path", c_char_p),
                ("data", c_void_p),
                ("size", c_size_t),
                ("meta", c_char_p)]


class RetroGameGeometry(Structure):
    _fields_ = [("base_width", c_uint),
                ("base_height", c_uint),
                ("max_width", c_uint),
                ("max_height", c_uint),
                ("aspect_ratio", c_float)]


class RetroSystemTiming(Structure):
    _fields_ = [("fps", c_double),
                ("sample_rate", c_double)]


class RetroSystemAvInfo(Structure):
    _fields_ = [("geometry", RetroGameGeometry),
                ("timing", RetroSystemTiming)]


class RetroVariable(Structure):
    _fields_ = [("key", c_char_p),
                ("value", c_char_p)]


# ---------------------------------------------------------------------------
# callback signatures
# ---------------------------------------------------------------------------

ENV_CB = CFUNCTYPE(c_bool, c_uint, c_void_p)
VIDEO_CB = CFUNCTYPE(None, c_void_p, c_uint, c_uint, c_size_t)
AUDIO_CB = CFUNCTYPE(None, c_int16, c_int16)
AUDIO_BATCH_CB = CFUNCTYPE(c_size_t, POINTER(c_int16), c_size_t)
INPUT_POLL_CB = CFUNCTYPE(None)
INPUT_STATE_CB = CFUNCTYPE(c_int16, c_uint, c_uint, c_uint, c_uint)
LOG_CB = CFUNCTYPE(None, c_int, c_char_p)


# ---------------------------------------------------------------------------
# errors
# ---------------------------------------------------------------------------


class StaleFrameError(RuntimeError):
    """The captured framebuffer predates the most recent load_state().

    After a state load, the bytes in frame_raw still belong to the
    pre-load game state while RAM already describes the restored one,
    so frame_rgb() (and everything built on it: pixel_at,
    save_screenshot) raises this instead of returning visual evidence
    that contradicts the restored state. Run at least one frame
    (run_frames / hold / tap) to render a fresh frame; the driver
    never advances frames on its own to clear the flag.
    """


# ---------------------------------------------------------------------------
# PNG writer (stdlib only)
# ---------------------------------------------------------------------------


def write_png(path, width, height, rgb):
    """Write an 8-bit RGB PNG. `rgb` is width*height*3 bytes, row-major."""
    def chunk(typ, data):
        return (struct.pack(">I", len(data)) + typ + data +
                struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))

    stride = width * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride]
                   for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------------------
# input script
# ---------------------------------------------------------------------------


def parse_script(spec):
    """Return {frame_number: set(button_ids)} from a JSON script string."""
    mapping = {}
    if not spec:
        return mapping
    if spec.startswith("@"):
        with open(spec[1:], "r", encoding="utf-8") as fh:
            spec = fh.read()
    data = json.loads(spec)
    for key, names in data.items():
        ids = {BUTTONS[n.strip().upper()] for n in names}
        if "-" in key:
            lo, hi = key.split("-", 1)
            frames = range(int(lo), int(hi) + 1)
        else:
            frames = [int(key)]
        for frame in frames:
            mapping.setdefault(frame, set()).update(ids)
    return mapping


# ---------------------------------------------------------------------------
# the frontend
# ---------------------------------------------------------------------------


class LibretroCore:
    def __init__(self, core_path, system_dir=".", save_dir=".",
                 verbose=False):
        self.verbose = verbose
        self.lib = ctypes.CDLL(core_path)
        self._bind()
        self.pixel_format = 0  # RETRO_PIXEL_FORMAT_0RGB1555 (spec default)
        self.frame_raw = bytearray()
        self.frame_width = 0
        self.frame_height = 0
        self.frame_count = 0
        # World epoch for the SuperFX Lite Layer (spec section 3):
        # starts at 1 and increments on every successful load_state.
        # A state load changes the game without rewinding
        # frame_count; the epoch bump is how temporal consumers
        # (fx.SuperFXLite) learn their histories are invalid.
        self.world_epoch = 1
        self._frame_stale = False  # True from load_state() to next render
        self._closed = False
        self.current_buttons = set()
        self.av_info = None
        self.system_info = None
        self._rom_bytes = None
        self._game_loaded = False

        # keep-alive buffers handed to the core through the env callback
        self._sysdir_buf = ctypes.create_string_buffer(
            system_dir.encode("utf-8"))
        self._savedir_buf = ctypes.create_string_buffer(
            save_dir.encode("utf-8"))

        # build callbacks (stored on self so they are never GC'd)
        self._env_cb = ENV_CB(self._environment)
        self._video_cb = VIDEO_CB(self._video_refresh)
        self._audio_cb = AUDIO_CB(self._audio_sample)
        self._audio_batch_cb = AUDIO_BATCH_CB(self._audio_batch)
        self._poll_cb = INPUT_POLL_CB(self._input_poll)
        self._state_cb = INPUT_STATE_CB(self._input_state)
        self._log_cb = LOG_CB(self._core_log)

        lib = self.lib
        lib.retro_set_environment(self._env_cb)
        lib.retro_set_video_refresh(self._video_cb)
        lib.retro_set_audio_sample(self._audio_cb)
        lib.retro_set_audio_sample_batch(self._audio_batch_cb)
        lib.retro_set_input_poll(self._poll_cb)
        lib.retro_set_input_state(self._state_cb)
        lib.retro_init()

    # -- symbol binding ----------------------------------------------------

    def _bind(self):
        lib = self.lib
        lib.retro_set_environment.argtypes = [ENV_CB]
        lib.retro_set_video_refresh.argtypes = [VIDEO_CB]
        lib.retro_set_audio_sample.argtypes = [AUDIO_CB]
        lib.retro_set_audio_sample_batch.argtypes = [AUDIO_BATCH_CB]
        lib.retro_set_input_poll.argtypes = [INPUT_POLL_CB]
        lib.retro_set_input_state.argtypes = [INPUT_STATE_CB]
        lib.retro_init.argtypes = []
        lib.retro_init.restype = None
        lib.retro_deinit.argtypes = []
        lib.retro_deinit.restype = None
        lib.retro_api_version.argtypes = []
        lib.retro_api_version.restype = c_uint
        lib.retro_get_system_info.argtypes = [POINTER(RetroSystemInfo)]
        lib.retro_get_system_info.restype = None
        lib.retro_get_system_av_info.argtypes = [POINTER(RetroSystemAvInfo)]
        lib.retro_get_system_av_info.restype = None
        lib.retro_load_game.argtypes = [POINTER(RetroGameInfo)]
        lib.retro_load_game.restype = c_bool
        lib.retro_unload_game.argtypes = []
        lib.retro_unload_game.restype = None
        lib.retro_run.argtypes = []
        lib.retro_run.restype = None
        lib.retro_reset.argtypes = []
        lib.retro_reset.restype = None
        lib.retro_serialize_size.argtypes = []
        lib.retro_serialize_size.restype = c_size_t
        lib.retro_serialize.argtypes = [c_void_p, c_size_t]
        lib.retro_serialize.restype = c_bool
        lib.retro_unserialize.argtypes = [c_void_p, c_size_t]
        lib.retro_unserialize.restype = c_bool

    # -- core callbacks ----------------------------------------------------

    def _core_log(self, level, fmt):
        if self.verbose and fmt:
            try:
                sys.stderr.write("[core log %d] %s" %
                                 (level, fmt.decode("utf-8", "replace")))
            except Exception:
                pass

    def _environment(self, cmd, data):
        try:
            return self._environment_inner(cmd & 0xFFFF, data)
        except Exception as exc:  # never let an exception cross into C
            if self.verbose:
                sys.stderr.write("env callback error (cmd=%d): %r\n"
                                 % (cmd, exc))
            return False

    def _environment_inner(self, cmd, data):
        if cmd == ENV_SET_PIXEL_FORMAT:
            fmt = ctypes.cast(data, POINTER(c_int))[0]
            if fmt in PIXEL_FORMAT_NAMES:
                self.pixel_format = fmt
                return True
            return False
        if cmd == ENV_GET_SYSTEM_DIRECTORY:
            ptr = ctypes.cast(data, POINTER(c_void_p))
            ptr[0] = ctypes.addressof(self._sysdir_buf)
            return True
        if cmd == ENV_GET_SAVE_DIRECTORY:
            ptr = ctypes.cast(data, POINTER(c_void_p))
            ptr[0] = ctypes.addressof(self._savedir_buf)
            return True
        if cmd == ENV_GET_LOG_INTERFACE:
            ptr = ctypes.cast(data, POINTER(c_void_p))
            ptr[0] = ctypes.cast(self._log_cb, c_void_p).value
            return True
        if cmd == ENV_GET_VARIABLE:
            # No overrides: report "not set" so the core uses its default.
            var = ctypes.cast(data, POINTER(RetroVariable)).contents
            var.value = None
            return False
        if cmd == ENV_GET_VARIABLE_UPDATE:
            ctypes.cast(data, POINTER(c_bool))[0] = False
            return True
        if cmd == ENV_GET_CAN_DUPE:
            ctypes.cast(data, POINTER(c_bool))[0] = True
            return True
        if cmd == ENV_GET_OVERSCAN:
            ctypes.cast(data, POINTER(c_bool))[0] = False
            return True
        if cmd == ENV_GET_AUDIO_VIDEO_ENABLE:
            # bit 0 = video enabled, bit 1 = audio enabled
            ctypes.cast(data, POINTER(c_int))[0] = 3
            return True
        if cmd == ENV_GET_CORE_OPTIONS_VERSION:
            # Returning False makes the core use the legacy
            # SET_VARIABLES / GET_VARIABLE path, which we fully support.
            return False
        if cmd in (ENV_SET_ROTATION, ENV_SET_PERFORMANCE_LEVEL,
                   ENV_SET_VARIABLES, ENV_SET_INPUT_DESCRIPTORS,
                   ENV_SET_KEYBOARD_CALLBACK, ENV_SET_DISK_CONTROL_INTERFACE,
                   ENV_SET_SUPPORT_NO_GAME, ENV_SET_SYSTEM_AV_INFO,
                   ENV_SET_SUBSYSTEM_INFO, ENV_SET_CONTROLLER_INFO,
                   ENV_SET_MEMORY_DESCRIPTORS, ENV_SET_GEOMETRY):
            return True  # pure notifications for our purposes
        return False

    def _video_refresh(self, data, width, height, pitch):
        if not data or data == RETRO_HW_FRAME_BUFFER_VALID:
            return  # frame dupe / hardware frame: keep the previous frame
        bpp = PIXEL_FORMAT_BPP[self.pixel_format]
        row_bytes = width * bpp
        buf = bytearray(row_bytes * height)
        for y in range(height):
            row = ctypes.string_at(data + y * pitch, row_bytes)
            buf[y * row_bytes:(y + 1) * row_bytes] = row
        self.frame_raw = buf
        self.frame_width = width
        self.frame_height = height
        self._frame_stale = False  # a real render: frame matches the core

    def _audio_sample(self, left, right):
        pass

    def _audio_batch(self, data, frames):
        return frames  # consume everything, output nothing

    def _input_poll(self):
        pass

    def _input_state(self, port, device, index, id_):
        if port != 0:
            return 0
        if device == RETRO_DEVICE_JOYPAD:
            if id_ == RETRO_DEVICE_ID_JOYPAD_MASK:
                mask = 0
                for btn in self.current_buttons:
                    mask |= 1 << btn
                return mask
            return 1 if id_ in self.current_buttons else 0
        return 0

    # -- public API ----------------------------------------------------------

    def load_game(self, rom_path):
        info = RetroSystemInfo()
        self.lib.retro_get_system_info(ctypes.byref(info))
        self.system_info = info
        with open(rom_path, "rb") as fh:
            self._rom_bytes = fh.read()
        rom_buf = ctypes.create_string_buffer(self._rom_bytes,
                                              len(self._rom_bytes))
        self._rom_buf = rom_buf  # keep alive while the core may read it
        game = RetroGameInfo()
        game.path = rom_path.encode("utf-8")
        if info.need_fullpath:
            game.data = None
            game.size = 0
        else:
            game.data = ctypes.cast(rom_buf, c_void_p).value
            game.size = len(self._rom_bytes)
        game.meta = None
        if not self.lib.retro_load_game(ctypes.byref(game)):
            raise RuntimeError("retro_load_game failed for %s" % rom_path)
        self._game_loaded = True
        av = RetroSystemAvInfo()
        self.lib.retro_get_system_av_info(ctypes.byref(av))
        self.av_info = av
        return info

    def run_frames(self, count, script=None):
        """Run `count` frames. `script` maps frame numbers relative
        to the start of this call (0 = the first frame run here) to a
        set of button ids to hold during that frame — the same
        numbering parse_script produces and the CLI documents."""
        script = script or {}
        for i in range(count):
            self.current_buttons = set(script.get(i, ()))
            self.lib.retro_run()
            self.frame_count += 1
        self.current_buttons = set()

    def hold(self, buttons, frames):
        """Hold the named buttons (e.g. ['RIGHT', 'B']) for `frames`
        frames, then release. The play-level primitive: scripts are
        for frame-exact work, hold/tap are for playing."""
        ids = {BUTTONS[b.strip().upper()] for b in buttons}
        for _ in range(frames):
            self.current_buttons = set(ids)
            self.lib.retro_run()
            self.frame_count += 1
        self.current_buttons = set()

    def tap(self, button, press_frames=8, wait_frames=0):
        """Press one button briefly, then optionally idle."""
        self.hold([button], press_frames)
        if wait_frames:
            self.run_frames(wait_frames)

    def frame_rgb(self):
        """Return (width, height, rgb_bytes) for the latest frame.

        Raises StaleFrameError if a state was loaded since the last
        rendered frame: the captured framebuffer still shows the
        pre-load state (see load_state)."""
        if self._frame_stale:
            raise StaleFrameError(
                "framebuffer is stale: a state was loaded after the "
                "last rendered frame; run at least one frame before "
                "reading the framebuffer")
        w, h = self.frame_width, self.frame_height
        if w == 0 or h == 0:
            raise RuntimeError("no frame captured yet")
        raw = self.frame_raw
        out = bytearray(w * h * 3)
        fmt = self.pixel_format
        if fmt == 1:  # XRGB8888: memory order B, G, R, X
            for i in range(w * h):
                out[i * 3] = raw[i * 4 + 2]
                out[i * 3 + 1] = raw[i * 4 + 1]
                out[i * 3 + 2] = raw[i * 4]
        elif fmt == 2:  # RGB565
            for i in range(w * h):
                v = raw[i * 2] | (raw[i * 2 + 1] << 8)
                out[i * 3] = (((v >> 11) & 0x1F) * 255) // 31
                out[i * 3 + 1] = (((v >> 5) & 0x3F) * 255) // 63
                out[i * 3 + 2] = ((v & 0x1F) * 255) // 31
        else:  # 0RGB1555
            for i in range(w * h):
                v = raw[i * 2] | (raw[i * 2 + 1] << 8)
                out[i * 3] = (((v >> 10) & 0x1F) * 255) // 31
                out[i * 3 + 1] = (((v >> 5) & 0x1F) * 255) // 31
                out[i * 3 + 2] = ((v & 0x1F) * 255) // 31
        return w, h, bytes(out)

    def pixel_at(self, x, y):
        w, h, rgb = self.frame_rgb()
        off = (y * w + x) * 3
        return rgb[off], rgb[off + 1], rgb[off + 2]

    def save_screenshot(self, path):
        w, h, rgb = self.frame_rgb()
        return write_png(path, w, h, rgb)

    def save_state(self, path):
        """Serialize the current state to `path`, atomically: the
        bytes go to a temp file in the same directory, are fsynced,
        and are then os.replace()d onto the target, so a crash or a
        partial write can never leave a truncated state at `path`.
        Same bytes and format as a direct write; only HOW the file
        lands changes, never WHEN a save happens."""
        size = self.lib.retro_serialize_size()
        if size == 0:
            raise RuntimeError("core reported serialize size 0")
        buf = ctypes.create_string_buffer(size)
        if not self.lib.retro_serialize(buf, size):
            raise RuntimeError("retro_serialize failed")
        directory = os.path.dirname(os.path.abspath(path))
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".volt-state-",
                                   suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(buf.raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return size

    def load_state(self, path):
        with open(path, "rb") as fh:
            data = fh.read()
        buf = ctypes.create_string_buffer(data, len(data))
        if not self.lib.retro_unserialize(buf, len(data)):
            raise RuntimeError("retro_unserialize failed")
        self.world_epoch += 1   # see __init__: a new world begins
        # The captured framebuffer still shows the pre-load game; it
        # must not be read as evidence about the restored state until
        # a new frame renders (frame_rgb raises StaleFrameError).
        self._frame_stale = True
        return len(data)

    def state_size(self):
        return self.lib.retro_serialize_size()

    def close(self):
        """Idempotent: a second close() is a no-op (retro_deinit runs
        exactly once)."""
        if self._closed:
            return
        self._closed = True
        if self._game_loaded:
            self.lib.retro_unload_game()
            self._game_loaded = False
        self.lib.retro_deinit()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(description="Headless libretro frontend")
    ap.add_argument("rom", help="path to the ROM file")
    ap.add_argument("--core", default=None,
                    help="path to the libretro core .so "
                         "(default: ../bin/snes9x_libretro.so relative to "
                         "this script)")
    ap.add_argument("--frames", type=int, default=60,
                    help="number of frames to run (default 60)")
    ap.add_argument("--screenshot", default=None,
                    help="write a PNG of the final frame here")
    ap.add_argument("--script", default=None,
                    help="joypad input script: JSON string or @file.json")
    ap.add_argument("--save-state", default=None,
                    help="save a save state here after running")
    ap.add_argument("--load-state", default=None,
                    help="load this save state before running")
    ap.add_argument("--verbose", action="store_true",
                    help="print core log messages to stderr")
    args = ap.parse_args(argv)

    if args.core:
        core_path = args.core
    else:
        import os
        core_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "bin", "snes9x_libretro.so")

    script = parse_script(args.script)
    with LibretroCore(core_path, verbose=args.verbose) as core:
        info = core.load_game(args.rom)
        print("core: %s %s (api %d)" % (
            info.library_name.decode("utf-8", "replace"),
            info.library_version.decode("utf-8", "replace"),
            core.lib.retro_api_version()))
        av = core.av_info
        print("av: base %dx%d max %dx%d fps %.3f sample_rate %.1f" % (
            av.geometry.base_width, av.geometry.base_height,
            av.geometry.max_width, av.geometry.max_height,
            av.timing.fps, av.timing.sample_rate))
        if args.load_state:
            n = core.load_state(args.load_state)
            print("loaded state: %d bytes from %s" % (n, args.load_state))
        core.run_frames(args.frames, script)
        print("ran %d frames; video %dx%d pixel_format %s" % (
            args.frames, core.frame_width, core.frame_height,
            PIXEL_FORMAT_NAMES[core.pixel_format]))
        if args.screenshot:
            size = core.save_screenshot(args.screenshot)
            print("screenshot: %s (%d bytes)" % (args.screenshot, size))
        if args.save_state:
            size = core.save_state(args.save_state)
            print("saved state: %s (%d bytes)" % (args.save_state, size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
