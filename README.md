# SNES9x VOLT

A custom-tuned Snes9x 1.63 libretro fork built as a perception and motor
harness for an AI player: Samus sees the game as pictures, moves through
intent-level commands with honest receipts, and trains by playing —
currently a Super Metroid run, played in ordered batch-and-pause
sessions from checkpoints assigned by the session commander.

Version 0.5. No ROM is included or ever will be; supply your own.

**28 Dec maintenance:** `framepair.py` and `test_framepair.py` now derive paths from `__file__` / temporary directories instead of fixed Linux paths (`0609d91e`, `abf0557e`). The 27 Dec scan recorded 174/174 regression tests before this portability follow-up; it is not a fresh Windows run.

## Architecture

| Layer | File | Responsibility |
| --- | --- | --- |
| Frontend | `driver.py` | Headless ctypes libretro frontend (stdlib only): frame-stepping, scripted joypad input, save states, screenshots. Carries the T1 hardening — stale-frame guard after state loads, atomic state writes. |
| Perception | `vision.py` | Clean HD frame view, WRAM reads (position, energy, room, enemies), tile-level room data. |
| Frame pairs | `framepair.py` | Before/after frame pairs stitched into a single image — the perception unit a decision is made from. Frozen by design. |
| Hands | `hands.py` | The Intent Motor Library (T1–T6): `walk_to_x`, `brake`, `stop`, `jump_arc`, `spin_jump`, `wall_jump`, `land_at`, `cross_door`, `morph`, `unmorph`, `roll_to_x`. Every command runs under a session/sequence contract and returns a receipt — what ran, how many frames, where she started and ended, and how it failed if it failed. |
| Tracking | `fx.py` | SuperFX Lite: identity-anchored temporal tracking of Samus and enemies — frame-normalised measured velocity, lifecycle and epoch handling across state loads. A perception layer, not a GSU emulator. |
| Replay | `replay.py` | Deterministic op-level record/replay (T5) — a session can be re-run and proven identical. |

## How play works

- Batch-and-pause only. There is no real-time spectated play and no
  auto-save hook: checkpoints are assigned by the commander, and
  harness work is load-only against them.
- Movement physics are measured, not assumed. The current Super Metroid
  profile comes from a native-telemetry battery (verification log
  Addenda 23–27): gravity 0.109375 px/frame², native jump velocity
  −4.875 px/frame at every ground speed, full-hold jump rise 111 px,
  and a total jump cut on button release — which is why `jump_arc`
  now gates its release on native vertical velocity with a 31-frame
  minimum hold.
- Receipts stay honest: a predicted success is not a success, and a
  failed intent says why (`failed_blocked`, `failed_fell`,
  `failed_no_headroom`, …).

## Verification

Every tranche landed with its suite green and the full regression
baseline-identical: verify_fork 6/6, T1 14/14, T2 13/13, T3 17/17,
T4 doors 14/14 + 18/18, T5 replay 12/12, T6 morph 18/18,
SuperFX Lite 32/32, framepair 4/4. The full record — measurements,
failures and corrections included — is `logs/verification.md`.

## Layout

- `bin/snes9x_libretro.so` — the core (Snes9x 1.63, built from source,
  verified pixel-identical against stock renders).
- `roms/` — your own ROMs. Nothing is downloaded.
- `states/` — save states (~823 KB, round-trip exactly).
- `shots/`, `recordings/` — screenshots and replay sessions.
- `build/` — the self-built test ROM generator and fork verification.
- Design and review documents live alongside the code (`FORK.md`,
  `SALVAGE.md`, the tranche reports, and Leia's design reviews).

## Usage

```
# basic run: 60 frames, nothing saved
python3 driver.py roms/<game>.sfc

# run 600 frames, screenshot the final frame, save a state
python3 driver.py roms/<game>.sfc --frames 600 \
    --screenshot shots/run1.png --save-state states/run1.state

# scripted joypad input (JSON: frame or inclusive range -> buttons)
python3 driver.py roms/<game>.sfc --frames 120 \
    --script '{"10-40":["RIGHT"],"50":["B"],"70-75":["START"]}'
```

As a library, `driver.py` is importable (`LibretroCore`), and
`hands.py`'s `Hands` class is the intent-level interface a play
session drives.

## Credits

SNES9x VOLT is built on other people's work, taken as concepts and
reverse-engineered — never copied code. Named, because debts get
said out loud:

- **The Snes9x team** — the emulator itself. VOLT is a tuned Snes9x
  1.63 libretro core; everything here stands on it.
- **The libretro project** — the core/frontend API that `driver.py`
  speaks; the contract that makes a headless, frame-stepped,
  scriptable frontend possible.
- **GameProdigal (AriPlay)** — the batch-command contract: a play
  command as a bounded button batch that auto-pauses and returns a
  frame receipt with sequence numbers and stale-command rejection.
  The one part another builder proved that our hands were missing;
  `hands.py` is built on that contract.
- **P.JBoy (Patrick Johnston)** — the Super Metroid RAM map
  (patrickjohnston.org) behind the WRAM addresses VOLT reads:
  position, radii, native speeds, collision state.
- **The TASVideos community** — the Super Metroid mechanics
  documentation (jump behaviour, wall-jump conditions, hitbox
  manipulation) that the movement-physics calibration was checked
  against.

Design review and the SuperFX Lite and Movement Harness designs are
Leia's, filed in this repo under her name. Direction, checkpoints and
the version call belong to the commander, Andy Le.

## Licence

No licence file: all rights reserved for the VOLT harness code.
The Snes9x core and libretro API remain under their own licences.
