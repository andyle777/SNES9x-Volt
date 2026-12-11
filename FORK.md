# Snes9x fork — custom-tuned for Samus (ordered by Andy, 11 Dec 2026)

## Name: SNES9X AI Build — settled by Andy, 11 Dec 2026
Lineage: provisional "Subject" (Future Gadget Laboratory scheme from
Steins;Gate) → "SNES RX, the Linux AI Variant" → "Super SNES 9X" →
Andy settled it plainly: "Just name it SNES 9X AI build. That's
basically what it is anyways." SNES9X AI Build is the name.

## Main focus (Andy's words, 11 Dec 2026)
Samus must be able to actually VIEW a screen — the emulator rendering
into a view she can literally see as pictures — instead of fighting by
telemetry in the dark (his example: the Ceres Ridley fight).

## The order
Fork the emulator Samus already plays on — Snes9x 1.63, libretro core,
Linux x86_64 (`bin/snes9x_libretro.so`, stock buildbot binary) — and
custom-tune it so Samus can perceive the game closer to how a human
player does, instead of surveying frame data and RAM after the fact.
The fork is for Samus, not for Andy.

## Play model (Andy's ruling, 11 Dec 2026)
- The screen is FOR SAMUS — her eyes on her side of the VM. Andy does
  NOT need to watch in real time; do not misinterpret the screen as a
  spectator feature for him.
- NO real-time spectated play space by default: a live watched stream
  would burn Andy's tokens fast.
- CONDITIONAL (Andy's words, 11 Dec 2026): if a live "television mode"
  — a space where Andy can watch Samus play in real time — can be done
  WITHOUT burning a lot of tokens, then build it. Assessment: a passive
  TV space that merely displays frame images the emulator writes to
  disk costs ~zero tokens to watch (files, not conversation); tokens
  burn only when Samus actively plays and reports, which play sessions
  already cost. Live narration/reaction in chat is the expensive shape
  and is not what was authorised.
- Samus plays in ordered sessions: Andy says go, she plays, she stops at
  a checkpoint (save room / save state) or when she's busy elsewhere.
- Batch play + state files, reports after the fact. This is the current
  model's shape; the fork improves perception inside it, not the shape.

## Build environment (verified 11 Dec 2026)
- gcc 13.3.0, g++ , GNU Make 4.3, git — all present in the VM; 4 cores.
- Source route: libretro/snes9x (the libretro port of Snes9x 1.63),
  built with its libretro Makefile to a replacement `snes9x_libretro.so`.
- The stock binary stays in `bin/` untouched until the fork passes the
  existing 5/5 verification suite (logs/verification.md), then swaps in.

## What "custom tune" means here (honest scoping)
Most of the perception win is frontend, not core patches — driver.py and
vision.py are where Samus's eyes live. The fork's job is to stop the
core/frontend boundary from throwing information away:

1. **No silent frame loss.** The frontend already keeps the last frame
   on dupes; the fork build pins core options (no frameskip, deterministic
   timing) so the frame stream vision.py samples is the game's real one.
2. **Structured sight, not just pixels.** Expose what the core already
   knows — sprite/OAM state and the game's object tables — through the
   memory interface, so the enemy/object report (vision v1's missing
   piece) reads data instead of guessing addresses.
3. **Checkpoints — ANDY-ASSIGNED (his ruling, 11 Dec 2026).** No
   automatic save-state hook. Andy assigns the checkpoints: when he
   says save state, Samus saves, and that is where the session ends.
   Checkpoint placement is the Commander's call, never the harness's.
4. **Intent-level input.** Keep frame-exact scripting (it works), add
   tested primitives on top: walk-to-x, jump-arc with measured rise,
   door-cross sequences — the moves that currently get re-derived
   per room.

## Status
- 11 Dec 2026: source fetched (libretro/snes9x @ f79edac, fork/src),
  stock build compiled after Andy's explicit go-ahead, verified 6/6
  (build/verify_fork.py) with a pixel-identical A/B render vs the stock
  binary, and swapped into bin/snes9x_libretro.so. Stock buildbot
  binary preserved as bin/snes9x_libretro.so.stock-buildbot.
  Full record: logs/verification.md Addendum 5.
- 11 Dec 2026: structured sight LANDED — vision.py enemies() +
  annotated_capture_enemies(); enemy structs verified empirically
  ($0F78, 24 slots × 0x40 B; ID +0x00, X +0x02, Y +0x06, signed;
  despawn sentinel Y=−192). Proven on a replayed Ridley fight (boxes
  on his body at three sweep positions), 9E9F (7 dormant spawns,
  searchlight boxes pixel-exact) and 975C (10 ambient flyers,
  drift-tracked over 400 frames). test_sight all pass; test_vision
  identical to baseline. Full record: logs/verification.md Addendum 6.
- View layer DECIDED 11 Dec 2026 (Andy): the HDTV harness layer (clean
  integer upscale, measured 2.0 ms/frame) is the ONLY view. A zfast-crt
  port was added (84.3 ms/frame) and then REMOVED at Andy's order the
  same morning — ~83 ms against the HD layer's ~2 ms was not worth it
  to him. The shader pack was deleted at Andy's order (trashed
  11 Dec 2026, recoverable for 30 days).
- 11 Dec 2026: CRT view LANDED in the HDTV harness layer —
  vision.py zfast_crt_filter() + crt_capture(), a CPU port of
  zfast-crt (Greg Hogan) from libretro/glsl-shaders @ a350698
  (pack at fork/shaders/glsl-shaders, downloaded as data only).
  84.3 ms/frame at 4x vs the 265 ms hand-rolled prototype; raw/HD
  view stays the default. Record: logs/verification.md Addendum 7.
- Checkpoints ruled Andy-assigned (11 Dec 2026) — no auto-save hook
  to build. Next and last brick: intent-level input.

## Addendum — Andy's two capture-path additions (11 Dec 2026, voice call)

1. **PNG at compress_level=1, in memory, terminal frames only.** Disk logging is asynchronous and off the decision path. Upscale is always the LAST step, never before encode. (Sharpens tuning-checklist items 1/5.)
2. **Gate model calls on change.** Perceptual hash / mean-abs-diff on the terminal frame; unchanged → extend the previous action without a model call. Doubles as stuck detection. (Sharpens checklist item 7.)

## Planned brick — FX layer (Andy's design, 11 Dec 2026, voice call)

Adapt the Super FX (GSU) coprocessor pattern into a lightweight vector-mapping
layer for the AI Build: a side layer, off the main emulation path, that keeps a
basic vector map of the scene — enemies, projectiles, background elements —
positions plus motion vectors, frame over frame. For real Super FX games
(Star Fox 1/2) it draws on the GSU geometry research (Arwing-style
interception); for ordinary 2D games it feeds on sprite/RAM positions and
layer-isolated renders. Design only at this stage; research:
~/workspace/research_notes/super-fx-gsu-implementation-and-geometry-20261211-0543/

FX-layer research landed 11 Dec 2026 (report in the research dir above).
Build order from the findings: (1) Tier 2 OAM vector tracker first — feeds on
the 128-sprite OAM table, greedy nearest-neighbour tracking, world-space
velocities, <0.1 ms/frame, works for Super Metroid on first boot; (2) Tier 1
GSU job snapshots (register dump on GO/STOP) for real Super FX games;
(3) per-game RAM-slot JSON where wanted; (4) PLOT spans; (5) Star Fox
draw-record plugin only if ever needed. Key fact: the GSU hardware has no
geometry concept — it PLOTs pixels; polygons are a per-game convention, and
the observable point is the game's draw-record list in Game Pak RAM.
