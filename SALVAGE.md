# SALVAGE.md — parts list for the SNES9X AI Build restoration

Mined 11 Dec 2026 from `~/workspace/research_notes/snes9x-linux-ai-human-like-play-20261211-0503/report.md`.
Rule for this list (Andy's order): **needs only, no wishlist.** Our build
already works — this is restoring a premium dream car, not building a new
one. An idea earns a TAKE only if it fills a gap the build demonstrably
lacks today. Everything else is LEAVE, however clever.

Standing rule, unchanged: reverse-engineer concepts, write our own code.
Nothing below is a licence to copy code or text from any repo.

## What the car already has (do not re-buy these)

- Headless ctypes libretro frontend, stdlib only (`driver.py`):
  frame capture → PNG, save/load states, stepped input via
  `run_frames` scripts, `hold(buttons, frames)`, `tap()`, and
  `parse_script()` for button-string specs.
- Perception (`vision.py`): annotated captures with a marker box on
  Samus, WRAM enemy structs → on-screen enemy boxes, whole-room tile
  renderer, `watched_run()` change-triggered capture.
- The fork core: Snes9x 1.63 libretro built from source, verified 6/6
  against stock, swapped into `bin/`. Clean HD view layer only
  (~2 ms/frame); CRT removed at Andy's order.
- Play model: stepped batch-and-pause, Andy-assigned checkpoints,
  session reports after the fact.

## The known gaps (the only places a TAKE can come from)

1. **Hands** — intent-level input primitives (walk-to-x, measured
   jump-arc, door-cross) are FORK.md's last unbuilt brick. `hold`/`tap`
   are frame-level; nothing yet speaks in intents, and a play batch
   returns no formal receipt of what ran.
2. **Layer-isolated renders** — sprites-only / BG-only frames for
   game-agnostic sprite localisation. Not built.
3. **Capture-path performance** — per-pixel Python conversion and
   upscaled PNG encodes on the decision path.

Gaps 2 and 3 are already fully specified by the vision-tuning report's
checklist (`libretro-snes-vision-harness-tuning-20261211-0514/report.md`,
items 10/13 and 1/3/5/7 respectively). No prototype below supplies them
better, so they appear in the take list as *already-specified needs*,
not as salvage — details are not repeated here.

---

## Per-project entries

### AriPlay (GameProdigal) — private prototype, Snes9x 1.63 libretro, Debian — **TAKE**
The only project whose loop semantics match our play model exactly:
an LLM persona playing Super Metroid through a small custom frontend,
screen-only perception by design. No public code; nothing to copy and
no licence exposure — concepts only.
- **SALVAGE (the batch-command contract):** a play command is a pair —
  a button set plus a bounded duration (theirs: 1–120 frames) — after
  which the emulator auto-pauses. Every accepted command returns a
  **frame receipt**: sequence number + exact frame count advanced
  (their run is cited as "frame 12 → frame 1,147, 14 commands").
  Sequence numbers exist to **reject stale commands** — a command
  issued against an old screenshot is refused, not executed.
- **FIT:** a new thin module beside `driver.py` (call it `hands.py`)
  that wraps `hold()`/`run_frames()` in this contract and is where
  FORK.md's intent primitives live when built: each intent compiles
  down to bounded batches, each batch returns
  `{seq, frames_run, start_frame, end_frame, terminal_capture}`.
  The receipt doubles as the session-report record, replacing
  hand-counted frame claims in play logs.
- **COST/RISK:** small, frontend-only, no core patch. The frame cap is
  a safety property, not a limitation: a bad intent cannot run away
  past its batch.

### pythoninthegrass/mcp-retroarch — unfinished (14 commits, 1 star), RetroArch bridge — LEAVE
- Screenshots + Network RetroPad input into a running RetroArch.
  **Leave:** we are in-process ctypes against our own core; adopting
  this means adopting RetroArch + UDP config as a middleman for
  capabilities `driver.py` already has natively. Its
  press/release/tap split is the same shape as our `hold()`/`tap()`.

### dmang-dev/mcp-retroarch — the original bridge — LEAVE
- By its own capability table it has **no gamepad input at all**
  (screenshots/memory/states only). Nothing we lack. Leave.

### avoliva/snes-lab — unfinished ROM-hacking workbench, true Snes9x libretro — LEAVE
- Tempting pieces, all already owned or off-model: input strings like
  `RIGHT+Y+B` (our `parse_script()` does this), one worker process per
  session (our sessions are sequential and Andy-ordered; no
  concurrency to isolate), run-until-a-memory-condition and the
  beam-search `route_search` bot (RAM-goal search tooling — TAS-side,
  not vision-first play). Leave the whole workbench.

### pdretro — immature PyPI library (v0.1.2), headless Snes9x wrapper — LEAVE
- Its one real edge is a zero-copy framebuffer → NumPy path. **Leave:**
  capture performance is already specified by tuning checklist items
  1/3/5 (terminal-frame-only, RGB565 end-to-end, low-compression
  in-memory PNG), and NumPy would break driver.py's stdlib-only rule
  to buy speed the checklist gets without it.

### Farama stable-retro (ex-OpenAI gym-retro) — mature, but RL-shaped — LEAVE
- Action-repeat per step = our `hold()`. Per-game integration files
  (RAM maps, reward/done definitions) are training infrastructure for
  a 1,000-game RL gym; we play one game at a time with empirically
  verified addresses in `vision.py`. ROM hash-matched import is
  friction we don't have. Leave.

### mcp-snes — hobby MCP server, wrong core (SnesJs, not Snes9x) — LEAVE
- Its tool vocabulary (`get_screen`, `press_*`, `wait_frames`,
  state slots) is the cleanest in the report — and it decomposes to
  exactly the primitives `driver.py` already exposes (`frame_rgb`,
  `hold`, `run_frames`, `save_state`/`load_state`). The vocabulary is
  worth nothing without the core, and the core fails the brief. Leave.

### Claude Plays Pokémon harness (Anthropic) — Game Boy, not SNES — LEAVE
- Screenshot + small RAM-state blurb is already tuning checklist
  item 4. The knowledge-base/notes tool for long games: our agent
  memory plus `logs/verification.md` already serve as the persistent
  record across sessions — a second notes store inside the harness
  would duplicate it. The Navigator pattern (model picks targets,
  local code executes) is checklist item 14, an architecture question
  for Andy, not a part to bolt on now. Leave.

### mcp-bizhawk (dmang-dev) / emulator-mcp (KanonZombie) — BizHawk, Windows-first — LEAVE
- Lua-bridge-per-frame and atomic-file exchange are workarounds for an
  emulator with no in-process API. Our ctypes frontend *is* the
  in-process API. Nothing to take.

### mesen-for-ai (paulomanrique) — Mesen debugger MCP — LEAVE
- RAM/debugger-led analysis tooling on the wrong emulator. Our
  debugging path is WRAM reads through the core we already drive.

### SerpentAI (Serpent.AI) — archived framework, OS-level capture/injection — LEAVE
- Dead code (archived, EOL 2018) solving a problem we don't have:
  watching a desktop window. Our framebuffer comes straight from the
  core's video callback, which is strictly better.

### SuperAstra (Scott Stevenson) — BizHawk LLM game-*modding* companion — LEAVE
- It inspects and edits a running game's memory while a human plays;
  it does not play. Off-model entirely.

### RLE (Bhonker et al., Technion) — deprecated RL environment, libretro Snes9x — LEAVE
- Screen-as-array observation and score-difference reward for DQN
  training. Repo deprecated, succeeded by gym-retro. RL-shaped;
  nothing our LLM play loop lacks.

### SES / Stable Entertainment System (LDELZ) — RL on Windows snes9x-rr — LEAVE
- Screenshot + Lua-read RAM over LuaSocket TCP, inputs held 5 frames.
  The 5-frame hold is `hold(buttons, 5)`. The LuaSocket bridge exists
  because snes9x-rr has no other door; ours does. Windows fork, RL
  training. Leave.

### MarI/O (SethBling) — NEAT neuroevolution, BizHawk Lua — LEAVE
- Perception is a RAM tile/sprite grid — the canonical *non*-vision
  approach, the opposite of this build's founding brief (Samus sees
  pictures). Our WRAM enemy boxes already extract more, empirically
  verified, without giving up the picture.

### MarioLLM (iskhare) — VLM fine-tuned with PPO, NES not SNES — LEAVE
- Screenshot + JSON state text hybrid; the state-text half is the
  RAM snippet of tuning checklist item 4. The PPO fine-tuning half is
  a research training run, not a part.

### shanytc/SuperSnes9x fork — Lua scripting on standalone Snes9x — LEAVE
- The only standalone-GUI Snes9x on Linux with a scriptable input
  hook. Noted as a fallback door if the libretro route ever closes;
  it is not closed. Leave unless that day comes.

---

## Prioritised take list — the restoration parts, in fit order

1. **AriPlay's batch-command contract** (buttons + capped frames →
   auto-pause → frame receipt with sequence number and stale-command
   rejection), implemented as a new `hands.py` over `driver.py`.
   *Salvage — the one part another builder proved that our hands
   brick was missing.* Small, frontend-only.
2. **Layer-isolated renders** (sprites-only / BG-only at decision
   points). *Needed, not salvage:* no prototype had it; the source is
   the Snes9x core's own layer options, fully specified in tuning
   checklist item 10 (core patch for OAM only if item 13's test ever
   proves it necessary).
3. **Capture-path slimming** (terminal-frame-only encode, RGB565
   end-to-end, low-compression in-memory PNG, change-gated decisions).
   *Needed, not salvage:* fully specified in tuning checklist items
   1/3/5/7; pdretro's zero-copy route was considered and rejected on
   the stdlib-only rule.

That's the whole list. Everything else in the research already works
in our build, belongs to a different play model, or is a wishlist
item wearing a part's clothing.

## Leave-behind recap (one line each)

- RetroArch + UDP bridges (both mcp-retroarch variants) — middleman
  for capabilities `driver.py` already has in-process.
- snes-lab's workbench (input strings, worker processes,
  run-until-condition, beam search) — already covered, or RAM-search
  tooling off the vision-first model.
- pdretro's NumPy zero-copy framebuffer — breaks stdlib-only; the
  checklist gets the speed without it.
- stable-retro's per-game integrations and ROM import — RL-gym
  infrastructure for games we aren't training on.
- mcp-snes's tool vocabulary — clean names for primitives we already
  expose, welded to the wrong core.
- Claude Plays Pokémon's notes tool — duplicates agent memory +
  verification log, which already persist across sessions.
- BizHawk/Mesen bridges and debugger MCPs — workarounds for
  emulators without an in-process API, on the wrong cores.
- SerpentAI's OS-level capture — archived, and our framebuffer never
  goes through a desktop window.
- SuperAstra — mods games; doesn't play them.
- RLE / SES / MarI/O / MarioLLM — RL and neuroevolution shapes:
  training loops, RAM perception, Windows forks; none match
  batch-and-pause LLM play.
- SuperSnes9x's Lua hook — a fallback door for a route that hasn't
  closed.
