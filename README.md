# SNES emulation route

Headless SNES for Samus's solo play: the Snes9x libretro core driven
by a small Python frontend (`driver.py`, ctypes, stdlib only — no
display, no audio output, frame-stepped and scriptable).

## Layout

- `bin/snes9x_libretro.so` — the core (Snes9x 1.63, buildbot nightly).
- `driver.py` — the frontend: libretro callbacks, ROM loading, frame
  running, scripted joypad input, PNG screenshots, save states.
- `roms/` — **ROMs go here.** Andy supplies his own copies (e.g.
  Super Metroid `.sfc`/`.smc`). Nothing is downloaded.
- `states/` — save states written by the driver.
- `shots/` — screenshots (PNG).
- `build/make_test_rom.py` — generates the self-built test ROM
  (`roms/test.sfc`, pure-red backdrop) used for verification.
- `build/verify.py` — end-to-end verification (see
  `logs/verification.md`; last run: 5/5 PASS).

## Usage

```
cd ~/workspace/emulation

# basic run: 60 frames, nothing saved
python3 driver.py roms/<game>.sfc

# run 600 frames, screenshot the final frame, save a state
python3 driver.py roms/<game>.sfc --frames 600 \
    --screenshot shots/run1.png --save-state states/run1.state

# resume from a state
python3 driver.py roms/<game>.sfc --load-state states/run1.state \
    --frames 300 --screenshot shots/run2.png

# scripted joypad input (JSON: frame or inclusive range -> buttons)
python3 driver.py roms/<game>.sfc --frames 120 \
    --script '{"10-40":["RIGHT"],"50":["B"],"70-75":["START"]}'
# or from a file:  --script @inputs.json
```

Buttons: `B Y SELECT START UP DOWN LEFT RIGHT A X L R L2 R2 L3 R3`.
Frame numbers in the script count from the first frame of the run
(or, with `--load-state`, from the moment the state is loaded).

Options: `--core PATH` (override the core .so), `--verbose` (core log
messages to stderr).

## As a library

`driver.py` is importable: `LibretroCore` exposes `load_game()`,
`run_frames(n, script)`, `frame_rgb()`, `pixel_at(x, y)`,
`save_screenshot(path)`, `save_state(path)`, `load_state(path)` —
that's how `build/verify.py` drives it, and how a solo-play session
runner can drive it later (screenshot = eyes, script = hands, save
state = notebook).

## Notes

- Pixel format is negotiated through `SET_PIXEL_FORMAT`; Snes9x picks
  RGB565. The driver also handles XRGB8888 and 0RGB1555.
- Save states are ~823 KB for this core and round-trip exactly.
- Verification status and measured numbers: `logs/verification.md`.
