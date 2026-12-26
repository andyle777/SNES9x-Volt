#!/usr/bin/env python3
"""hands.py -- the batch-command contract over driver.py.

Salvaged concept (SALVAGE.md take #1, from AriPlay's play loop --
concept only, our own code): a play command is a pair -- a button set
plus a bounded duration -- after which the emulator auto-pauses.
Every accepted command returns a frame receipt, and sequence numbers
reject stale commands: a command issued against an old screenshot is
refused, not executed.

Contract:
  command  = {"seq": int, "buttons": [names], "frames": int}
             frames is capped at MAX_FRAMES (120). The cap is a
             safety property, not a limitation: a bad intent cannot
             run away past its batch.
             Optional fields (T1 hardening, Leia review 12 Dec 2026):
             "expected_start_frame" binds the command to the
             observation it was planned from -- if it does not equal
             the core's frame counter at execute time, the command
             is refused as "rejected_stale_observation" and ZERO
             frames advance (a seq number alone proves ordering,
             not observation freshness). "session_id", when present,
             must match the Hands session's id.
  receipt  = {"seq", "session_id", "status", "frames_advanced",
             "start_frame", "end_frame", "report"}
             status is "ok", "rejected_stale" (seq not newer than
             the last executed seq; nothing ran),
             "rejected_stale_observation" (expected_start_frame
             mismatch; nothing ran) or "rejected_invalid" (malformed
             command; nothing ran). "report" is the terminal
             vision.report() when a Vision is attached, else a
             minimal {"frame_count": n}. Every Hands session carries
             a session_id (caller-supplied or generated) echoed in
             every receipt.

This is where FORK.md's intent-level primitives live as they are
built: each intent compiles down to bounded batches via execute(),
and the receipts double as the session-report record, replacing
hand-counted frame claims in play logs.

T2 (Leia Intent Motor Library, stage 2): walk_to_x / brake / stop.
Each intent is a closed loop over free WRAM position reads
(vision.report(): samus_x / samus_y) driving micro-batches through
execute(), so every frame an intent runs is under the batch contract
(seq + expected_start_frame freshness binding). An intent returns an
intent receipt: {"kind": "intent", "intent", "session_id", "status",
"frames_advanced", "start_frame", "end_frame", "start_pos",
"end_pos", ...} appended to the same session receipt log. Statuses:
"ok" (success conditions measured, not assumed), "failed_blocked"
(position stopped changing while driven, before the goal),
"failed_fell" (walk_to_x only: Samus left the ground and dropped
more than 8 px below the last level she stood on -- she went off
an edge, so the x match is not a walk success; the level ratchets
while she is grounded, so slopes are walks, not falls -- 0.5 audit),
"failed_budget" (frame budget exhausted) and
"rejected_invalid" (bad arguments, or no Vision attached -- intents
measure position, so without a Vision there is nothing to close the
loop with). Budgets are hard-capped at INTENT_MAX_FRAMES.

T3 (stage 3): jump_arc / spin_jump / wall_jump / land_at -- the
vertical half of the library, built for the 9F11 Floor B crossing.
Same closed-loop pattern, plus one more WRAM read: the pose byte
(vision.report()["pose_raw"], byte 0 = $0A1C). The pose values the
T3 intents rely on were measured live in this harness, not taken
from a RAM map on faith: 0x19 = spin jump facing right, 0x1A = spin
jump facing left (probes, 14 Dec 2026; Addendum 11 recorded 0x19
for the 9F11 col-6 face slide), 0x84 = wall jump off a right-hand
wall (measured 14 Dec 2026: the launch pose on every kick, full
76 px rise off the 9F11 shaft wall). CORRECTION to Addendum 11:
0x51 is NOT a wall-jump stance -- frame-by-frame traces (14 Dec
2026) show it belongs to the normal-jump family (seen rising and
falling in normal jumps; a from-standstill jump rises as 0x30
first), and it overlays wall contact for as long as A stays
held. The Addendum's single "stance" observation was a normal
jump beside a wall, and its "weak launches" were ordinary jump
drift. Leia's spin-first mechanics were right; the stance
reading was not. In this ROM's
control config A is jump and B is dash (logs/verification.md
passim). "failed_fell" generalises at T3: an intent that ends with
Samus grounded more than 8 px below her starting level, or driven
off an edge mid-intent, reports it -- where she landed is in the
receipt.

T4 (stage 4): cross_door -- door traversal, horizontal doors
only. Closed loop over the same WRAM reads plus two more that
already existed in vision: the room id and game state
(report()["room"] / ["game_state"]), and the missile count
(vision.u16($09C6), the address the Zebes trek scripts verified
against the HUD). The crossing pattern was measured live on all
four doors reachable from Andy's checkpoints (14 Dec 2026,
build/t4_probe2.py): drive into the door face until x stalls,
fire ONE beam shot from the stall point (she is already facing
the door -- she drove into it), and she advances ~17 px into
the doorway and stalls once more at its inner edge; a second
cycle carries her through and the transition fires. During
the transition the game state reads 11 for ~115-125 frames
while the room scrolls; the intent issues no inputs until the
room id has changed AND the game state is back to 8, then
proves a standstill before claiming ok. Which weapon a door
answers to is determined behaviourally, never assumed: if
beam shots open it, it is a beam door; if two beam cycles
produce no advance, the intent escalates to missiles -- a
missile door in this game costs MISSILE_DOOR_COST (5) hits,
the whole current rack, so the escalation is a ladder of up
to 5 missile cycles, stopping the moment one advances her
(SELECT selects missiles in this save's control config --
verified live 14 Dec 2026: a SELECT-then-fire probe dropped
the count 5 -> 4 while an unselected fire left it at 5).
If the rack holds less than the cost at that decision point,
the receipt is the hard refusal "rejected_insufficient_ammo"
-- no missile is spent discovering the rack is short. If
nothing advances her, the door is "undetermined" and the
receipt is a failure, not a guess. Every receipt carries a
"stage" (approach / open / transition / arrival-verify)
naming the phase it ended in, and an optional expect_room
has the arrival verified against the caller's destination,
not just any room change. Vertical doors are rejected_invalid:
no vertical door is reachable from Andy's checkpoints (9E9F's
entrance hatch is one-way, T3 revalidation), so an untested
vertical path is not shipped.

T6 (Morph Ball and Contact Physics; Leia's proposal in
leia-review-2026-12-14.md, Andy's authorization 14 Dec 2026):
morph / unmorph / roll_to_x, plus a contact-physics experiment.
The transformation state is read from the game's own WRAM, never
assumed from the input: the movement-type byte $0A1F (pose block
byte 3 -- standing 0, running 1, normal jump 2, spin 3, morph
ball on ground 4, crouching 5, morph ball airborne 8, morph
shift 15; values measured live 14 Dec 2026) and the Y radius
$0B00 (standing 21, crouch 16, spin 12, ball 7 -- the collision
half-height, measured live standing/crouched/morphed on the
same floor: centre y 139 / 144 / 153, feet constant). A morph
receipt is "ok" only when both reads say ball. Leia's fourth
fall discriminator (P.JBoy: $0DC6/$0DC7/$0DBA collision bytes,
$0B36 direction, $0B2C/$0B2E native Y speed) was tested at
intent-terminal sampling and did NOT separate slope descent
from free fall -- the collision bytes read 0 in 100% of samples
at 2-frame and 1-frame cadence, and the native speed grows on
the identical gravity curve in both cases (slope descent in
this engine is a caught fall). Report-only: the audit's ratchet
rule stands in walk_to_x and roll_to_x alike (Addendum 21).

Stdlib only, same as driver.py. driver.py's primitives (hold,
run_frames) are reused as-is, never rewritten.
"""

import uuid

from driver import BUTTONS

MAX_FRAMES = 120

# Hard ceiling for one intent's frame budget (30 s of emulated time):
# an intent is a bigger unit than a batch, but it is still bounded --
# a bad intent cannot run away any more than a bad batch can.
INTENT_MAX_FRAMES = 1800


class Hands:
    def __init__(self, core, vision=None, session_id=None):
        self.core = core
        self.vision = vision
        # One id per Hands session; the caller may supply it (e.g. an
        # Andy-authorized session name) or have one generated.
        self.session_id = session_id if session_id is not None \
            else uuid.uuid4().hex
        self.last_seq = 0        # seq of the last EXECUTED command
        self.receipts = []       # every receipt, in order (session log)
        self._held = []          # buttons of the last executed command
                                 # (what the pad is still holding now)

    # -- internals ---------------------------------------------------------

    def _report(self):
        if self.vision is not None:
            return self.vision.report()
        return {"frame_count": self.core.frame_count}

    def _receipt(self, seq, status, advanced, start_frame):
        r = {
            "seq": seq,
            "session_id": self.session_id,
            "status": status,
            "frames_advanced": advanced,
            "start_frame": start_frame,
            "end_frame": self.core.frame_count,
            "report": self._report() if status == "ok" else None,
        }
        self.receipts.append(r)
        return r

    # -- the contract --------------------------------------------------------

    def execute(self, command):
        """Run one batch command under the contract; return its
        receipt. Stale or invalid commands run nothing."""
        start = self.core.frame_count
        if not isinstance(command, dict):
            return self._receipt(None, "rejected_invalid", 0, start)
        seq = command.get("seq")
        buttons = command.get("buttons", [])
        frames = command.get("frames", 0)
        expected = command.get("expected_start_frame")
        cmd_session = command.get("session_id")
        if not isinstance(seq, int) or isinstance(seq, bool) or \
                not isinstance(frames, int) or isinstance(frames, bool) or \
                frames < 1 or \
                not isinstance(buttons, (list, tuple)) or \
                any(not isinstance(b, str) or
                    b.strip().upper() not in BUTTONS for b in buttons) or \
                (expected is not None and
                 (not isinstance(expected, int) or
                  isinstance(expected, bool))) or \
                (cmd_session is not None and cmd_session != self.session_id):
            return self._receipt(seq, "rejected_invalid", 0, start)
        if seq <= self.last_seq:
            return self._receipt(seq, "rejected_stale", 0, start)
        if expected is not None and expected != start:
            # Planned against an older (or not-yet-reached) observation:
            # refuse and advance ZERO frames. The seq is NOT consumed,
            # so the caller can re-plan and retry with the same seq.
            return self._receipt(seq, "rejected_stale_observation",
                                 0, start)
        frames = min(frames, MAX_FRAMES)
        self.core.hold(list(buttons), frames)
        self.last_seq = seq
        self._held = list(buttons)
        return self._receipt(seq, "ok", frames, start)

    def batch(self, buttons, frames, expected_start_frame=None):
        """Convenience: execute with the next sequence number.
        Pass expected_start_frame to bind the batch to the frame the
        caller's observation was taken at."""
        command = {"seq": self.last_seq + 1,
                   "buttons": list(buttons),
                   "frames": frames}
        if expected_start_frame is not None:
            command["expected_start_frame"] = expected_start_frame
        return self.execute(command)

    # -- T2 intent primitives ----------------------------------------------
    # Closed loops over vision.report() position reads. Every frame an
    # intent runs goes through execute() as a micro-batch bound to the
    # frame it was planned from, so the T1 contract covers intent work
    # exactly like hand-issued batches.

    def _pos(self):
        """(samus_x, samus_y) from WRAM, or None without a Vision."""
        if self.vision is None:
            return None
        r = self.vision.report()
        return (r["samus_x"], r["samus_y"])

    def _intent_receipt(self, intent, status, start_frame, start_pos,
                        extra=None):
        r = {"kind": "intent",
             "intent": intent,
             "session_id": self.session_id,
             "status": status,
             "frames_advanced": self.core.frame_count - start_frame,
             "start_frame": start_frame,
             "end_frame": self.core.frame_count,
             "start_pos": start_pos,
             "end_pos": self._pos()}
        if extra:
            r.update(extra)
        self.receipts.append(r)
        return r

    def _step(self, buttons, frames):
        """One micro-batch under the contract, freshness-bound to the
        frame current at issue time."""
        return self.batch(buttons, frames,
                          expected_start_frame=self.core.frame_count)

    def _fresh_press(self, button):
        """If `button` is still held from before the call, release
        everything for 2 frames so its next press is a real edge.
        Jump is edge-triggered: a caller that left A held (a batch
        ending mid-press) otherwise makes a jump intent hold a
        button whose press was already consumed -- reproduced in
        the 0.5 audit (concern 2) as a rise-0 failed_blocked, with
        the full 111 px rise restored by a 2-frame release. Costs
        nothing when the button is already up."""
        if button in self._held:
            self._step([], 2)

    def _settled(self, settle_frames, tol=1):
        """Release all buttons for `settle_frames` frames; return
        (settled, x) where settled means x moved at most `tol` px
        across the whole window -- velocity measurably ~0."""
        x0 = self._pos()[0]
        self._step([], settle_frames)
        x1 = self._pos()[0]
        return abs(x1 - x0) <= tol, x1

    def walk_to_x(self, target_x, max_frames=600, tolerance=2, step=2,
                  stall_after=30, settle_frames=6):
        """Walk (never run) to target_x on the current ground level.

        Success ("ok"): |x - target_x| <= tolerance AND settled
        (released, x stable within 1 px over settle_frames) AND on
        the ground level she is walking (within 8 px of it).
        "failed_fell": she free-fell -- dropped off an edge at
        free-fall speed; an x match down a drop is not a walk.
        The reference level RATCHETS to any level she stands
        still on (3 consecutive reads with no vertical movement),
        so slopes and staircases are walks, not falls: terrain
        meters a driven descent to <= 4 px/frame in every trace
        taken (measured live, 0.5 audit: the 9F11 platform is a
        hilltop -- 32 px of slope west to the ledge, 80+ px east;
        the pre-audit fixed-level rule fired failed_fell
        mid-slope at (78, 244) on a plain walk west). A descent
        past the 8 px band is watched, not judged: it convicts
        only when the descent rate reaches free-fall speed
        (>= 5 px/frame -- a real fall accelerates through +5 at
        ~64 px of drop to a +5..+6 terminal; terrain never
        exceeds +4). Stated blind spot, measured not hidden: a
        fall short enough to land before reaching +5 px/frame
        (roughly < 60 px) is read as terrain and ratcheted --
        position and pose traces cannot separate a short fall
        from a steep staircase in this game (the falling pose
        0x29/0x2A covers both, and she slides on steep slopes
        when released, so no release or reverse probe can tell
        them apart either; all three probes were measured in
        the audit). The receipt's end_pos always reports the
        true level she ended on.
        "failed_blocked": x unchanged for stall_after
        frames while driven. "failed_budget": max_frames spent."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"target_x": target_x, "tolerance": tolerance}
        if start_pos is None or \
                not isinstance(target_x, int) or \
                isinstance(target_x, bool) or \
                not 0 <= target_x <= 0xFFFF or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(tolerance, int) or tolerance < 0 or \
                not isinstance(step, int) or step < 1 or \
                not isinstance(stall_after, int) or stall_after < 1 or \
                not isinstance(settle_frames, int) or settle_frames < 1:
            return self._intent_receipt("walk_to_x", "rejected_invalid",
                                        start_frame, start_pos, extra)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        start_y = start_pos[1]
        level_y = start_y
        stall = 0
        arrival = False
        last_x, last_frame = start_pos[0], start_frame
        prev_y = start_y
        still = 0
        while self.core.frame_count - start_frame < budget:
            x, y = self._pos()
            now = self.core.frame_count
            dt = now - last_frame
            v = (x - last_x) / dt if dt > 0 else 0.0
            last_x, last_frame = x, now
            dy = y - prev_y
            prev_y = y
            if abs(y - level_y) > 8 and dt > 0 and \
                    abs(dy) >= 5 * dt:
                # Past the band AND moving at free-fall speed:
                # terrain meters a driven descent to <= 4
                # px/frame in every trace the audit took; >= 5
                # px/frame is gravity, not ground (docstring).
                return self._intent_receipt("walk_to_x", "failed_fell",
                                            start_frame, start_pos, extra)
            if dy == 0:
                # Vertically still: the level she is standing on
                # is the level. The ratchet that makes slopes
                # walks -- 3 consecutive still reads, so one
                # quantised frame mid-descent cannot ratchet her
                # onto air.
                still += 1
                if still >= 3:
                    level_y = y
            else:
                still = 0
            dx = x - target_x
            if not arrival and abs(dx) <= max(tolerance + 2, abs(v) * 6):
                arrival = True
            if arrival:
                # Arrival mode: never drive hard again. Momentum is
                # killed by counter-holding (releasing is NOT braking
                # -- measured live, a released Samus at full walk
                # speed coasts ~14 px in 6 frames, clean off the 9F11
                # platform's east edge, test_t2_motor.py 12 Dec 2026);
                # below the momentum regime, creep one frame at a
                # time and prove the standstill before claiming ok.
                if abs(v) >= 1.5:
                    self._step(["LEFT" if v > 0 else "RIGHT"], 1)
                    continue
                if abs(dx) <= tolerance:
                    settled, x2 = self._settled(settle_frames)
                    dx2 = x2 - target_x
                    if settled and abs(dx2) <= tolerance + 2 and \
                            abs(self._pos()[1] - level_y) <= 8:
                        return self._intent_receipt(
                            "walk_to_x", "ok", start_frame, start_pos,
                            extra)
                    if settled:
                        self._step(["RIGHT" if dx2 < 0 else "LEFT"], 1)
                        stall = 0
                        p2 = self._pos()
                        last_x, last_frame = p2[0], \
                            self.core.frame_count
                        prev_y = p2[1]
                    continue
                self._step(["RIGHT" if dx < 0 else "LEFT"], 1)
                if self._pos()[0] == x:
                    stall += 1
                    if stall >= stall_after:
                        return self._intent_receipt(
                            "walk_to_x", "failed_blocked", start_frame,
                            start_pos, extra)
                else:
                    stall = 0
                continue
            if v != 0.0 and abs(v) > 0.6 and dx != 0 and \
                    (v > 0) == (dx > 0):
                # Carrying momentum AWAY from the target (e.g. a
                # slide left over from the caller's last batch):
                # brake it off before driving.
                self._step(["LEFT" if v > 0 else "RIGHT"], 2)
                continue
            direction = "RIGHT" if dx < 0 else "LEFT"
            n = step if abs(dx) > 16 else 1
            self._step([direction], n)
            if self._pos()[0] == x:
                stall += n
                if stall >= stall_after:
                    return self._intent_receipt(
                        "walk_to_x", "failed_blocked", start_frame,
                        start_pos, extra)
            else:
                stall = 0
        return self._intent_receipt("walk_to_x", "failed_budget",
                                    start_frame, start_pos, extra)

    def brake(self, max_frames=120, settle_frames=6):
        """Kill horizontal momentum: measure the slide direction from
        free WRAM reads, hold the opposite direction until released
        position is settled. "ok" includes the already-stopped case
        (measured, frames_advanced counts the measurement window)."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        if start_pos is None or \
                not isinstance(max_frames, int) or max_frames < 8 or \
                not isinstance(settle_frames, int) or settle_frames < 1:
            return self._intent_receipt("brake", "rejected_invalid",
                                        start_frame, start_pos)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        x0 = start_pos[0]
        self._step([], 4)  # measurement window: is she actually sliding?
        dx = self._pos()[0] - x0
        if dx == 0:
            return self._intent_receipt("brake", "ok", start_frame,
                                        start_pos)
        counter = "LEFT" if dx > 0 else "RIGHT"
        while self.core.frame_count - start_frame < budget:
            self._step([counter], 4)
            settled, _ = self._settled(settle_frames)
            if settled:
                return self._intent_receipt("brake", "ok", start_frame,
                                            start_pos)
        return self._intent_receipt("brake", "failed_budget",
                                    start_frame, start_pos)

    def stop(self, max_frames=180, settle_frames=8):
        """Release everything and wait for a measured standstill:
        "ok" when x moves at most 1 px over a settle_frames window.
        Unlike brake() this never counter-steers -- it is the plain
        halt, and on a slope or slide it may honestly fail_budget."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        if start_pos is None or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(settle_frames, int) or settle_frames < 1:
            return self._intent_receipt("stop", "rejected_invalid",
                                        start_frame, start_pos)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        while self.core.frame_count - start_frame < budget:
            settled, _ = self._settled(settle_frames)
            if settled:
                return self._intent_receipt("stop", "ok", start_frame,
                                            start_pos)
        return self._intent_receipt("stop", "failed_budget",
                                    start_frame, start_pos)

    # -- T3 intent primitives ----------------------------------------------
    # The jump family: closed loops over position reads plus the
    # pose byte. Pose values measured live (see module docstring):
    # spin jump 0x19 (facing right) / 0x1A (facing left), wall jump
    # 0x84 (right-hand wall). Vertical velocity is derived from
    # per-frame y deltas, the same way T2 derives horizontal
    # velocity from x.

    SPIN_POSE = {"RIGHT": 0x19, "LEFT": 0x1A}
    WALL_JUMP_POSE = 0x84   # observed on kicks off a right-hand wall

    def _pose(self):
        """Samus's pose byte ($0A1C, byte 0 of vision's raw pose
        block), or None without a Vision."""
        if self.vision is None:
            return None
        raw = self.vision.report()["pose_raw"]
        if not raw:
            return None
        return bytes.fromhex(raw)[0]

    def _creep_to_x(self, target_x, tolerance, ground_y, start_frame,
                    budget, settle_frames):
        """Ground arrival creep -- walk_to_x's arrival mode, factored
        for the T3 landing intents: counter-hold momentum at
        |v| >= 1.5 px/frame (releasing is not braking, T2 lesson 2),
        creep 1 frame at a time below that, claim success only on a
        measured standstill within tolerance+2 of the target on
        ground_y. Returns "ok" / "failed_blocked" / "failed_fell",
        or None when the budget runs out first."""
        stall = 0
        last_x, last_frame = self._pos()[0], self.core.frame_count
        while self.core.frame_count - start_frame < budget:
            x, y = self._pos()
            if abs(y - ground_y) > 8:
                return "failed_fell"
            now = self.core.frame_count
            dt = now - last_frame
            v = (x - last_x) / dt if dt > 0 else 0.0
            last_x, last_frame = x, now
            dx = x - target_x
            if abs(v) >= 1.5:
                self._step(["LEFT" if v > 0 else "RIGHT"], 1)
                continue
            if abs(dx) <= tolerance:
                settled, x2 = self._settled(settle_frames)
                if settled and abs(x2 - target_x) <= tolerance + 2 and \
                        abs(self._pos()[1] - ground_y) <= 8:
                    return "ok"
                if settled:
                    self._step(["RIGHT" if x2 < target_x else "LEFT"], 1)
                    stall = 0
                    last_x, last_frame = self._pos()[0], \
                        self.core.frame_count
                continue
            self._step(["RIGHT" if dx < 0 else "LEFT"], 1)
            if self._pos()[0] == x:
                stall += 1
                if stall >= 30:
                    return "failed_blocked"
            else:
                stall = 0
        return None

    # Native Y speed (Leia's telemetry table; the vertical pair
    # decodes exactly as documented in this build -- P01-P06
    # battery, Addendum 26: fraction /65536, gravity step 7168
    # subpixels = 0.109375 px/frame). Direction byte measured
    # live (Addendum 27 probes): 1 while rising, 2 while falling.
    A_VY_FRAC = 0x0B2C     # vertical speed, fraction word
    A_VY_INT = 0x0B2E      # vertical speed, integer word
    A_VY_DIR = 0x0B36      # vertical direction: 1 up, 2 down

    # P03 (Addendum 26): the jump cut is total -- releasing A
    # zeroes upward velocity on the release frame -- and even a
    # release at frame 30 after the press leaves the rise at
    # 95.16 px of the full 111.09. A jump intent therefore holds
    # A at least this many frames after liftoff, and in general
    # until the native speed says the rise is complete.
    JUMP_MIN_HOLD_FRAMES = 31

    def _vy_up(self):
        """Signed upward speed in px/frame from the native
        Y-speed registers (positive while rising, negative while
        falling, 0 at the apex), or None when it cannot be read:
        the live Vision exposes u16()/u8(); a stub Vision carries
        neither, and callers fall back to the position trace."""
        if self.vision is None:
            return None
        u16 = getattr(self.vision, "u16", None)
        u8 = getattr(self.vision, "u8", None)
        if not callable(u16) or not callable(u8):
            return None
        try:
            mag = u16(self.A_VY_INT) + \
                u16(self.A_VY_FRAC) / 65536.0
            direction = u8(self.A_VY_DIR)
        except Exception:
            return None
        # The pair is a magnitude with the direction byte as its
        # sign -- except on the one frame where the speed crosses
        # zero at a natural apex: there the pair wraps (integer
        # word 0xFFFF, a small negative upward speed in signed
        # 16.16 terms) while the direction byte still reads "up"
        # (measured live, Addendum 27: +0.0625 one frame, the
        # wrapped pair the next, direction flips a frame later).
        # Decode the wrap as the small signed value it is.
        signed = mag if mag < 32768.0 else mag - 65536.0
        if direction == 1:
            return signed
        if direction == 2:
            return -signed if signed >= 0 else None
        return 0.0 if mag == 0 else None

    def jump_arc(self, direction=None, target_x=None, max_frames=360,
                 tolerance=6, min_rise=20, settle_frames=6):
        """One controlled jump: A (jump) held through the whole
        rise, then released; optionally steered toward target_x
        in the air and corrected by a ground creep after
        touchdown.

        A-hold contract (P03, Addendum 26; patch Addendum 27):
        the jump cut is total -- releasing A zeroes upward
        velocity on the release frame -- so A is NEVER released
        on an arc profile. It stays held for at least
        JUMP_MIN_HOLD_FRAMES frames after liftoff and until the
        native Y speed says the rise is complete (vy >= 0). The
        receipt states the hold actually used: "a_hold_frames"
        (frames A was held after liftoff) and "rise_cut" --
        "natural" (rise completed with A held), "bonk" (a ceiling
        zeroed the speed mid-rise, A still held), "budget" (the
        frame cap forced the release), "blocked" (she never left
        the ground). No parameter requests a lowered arc, so a
        caller-requested cut cannot occur; if one is ever added
        it must report here as "caller".

        "ok": she left the ground, rose at least min_rise px, and
        landed back within 8 px of her starting level (and, with a
        target, settled within tolerance of it). "failed_blocked":
        she never left the ground, or the rise stayed under min_rise
        -- a bonked ceiling, e.g. the 9F11 row-12 slab measured from
        the platform below it (rise 8-15 px, Addendum 11).
        "failed_fell": she landed more than 8 px below her start.
        "failed_budget": the budget ran out mid-arc."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"direction": direction, "target_x": target_x,
                 "tolerance": tolerance}
        if start_pos is None or \
                direction not in (None, "LEFT", "RIGHT") or \
                (target_x is not None and
                 (not isinstance(target_x, int) or
                  isinstance(target_x, bool) or
                  not 0 <= target_x <= 0xFFFF)) or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(tolerance, int) or tolerance < 0 or \
                not isinstance(min_rise, int) or min_rise < 0 or \
                not isinstance(settle_frames, int) or settle_frames < 1:
            return self._intent_receipt("jump_arc", "rejected_invalid",
                                        start_frame, start_pos, extra)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        start_y = start_pos[1]
        self._fresh_press("A")

        def spent():
            return self.core.frame_count - start_frame >= budget

        def steer(with_jump):
            btns = []
            if target_x is not None:
                dx = self._pos()[0] - target_x
                if abs(dx) > tolerance:
                    btns.append("RIGHT" if dx < 0 else "LEFT")
            elif direction is not None:
                btns.append(direction)
            if with_jump:
                btns.append("A")
            return btns

        # rise: hold jump + steering until the rise is COMPLETE,
        # judged from the native Y speed, never from a profile
        # release. The cut is total (P03), so the loop exits only
        # when (a) the speed says the rise is over (vy >= 0) and
        # A has been held at least JUMP_MIN_HOLD_FRAMES frames
        # after liftoff -- "natural"; (b) the speed zeroes from a
        # large upward value in one frame, which gravity
        # (0.109375 px/frame) cannot do -- a ceiling ended the
        # rise with A still held: "bonk"; or (c) the 90-frame cap
        # or the budget forces the release: "budget". On a stub
        # Vision (no native speed read) the completion test falls
        # back to the integer-Y apex (two consecutive frames of y
        # increasing after a real rise); the minimum hold is a
        # live-physics rule and the stub's cartoon jump (apex
        # ~12 frames, cut caps speed instead of zeroing it) has
        # no register to enforce it against.
        min_y = start_y
        prev_y = start_y
        rise_stall = 0
        liftoff_at = None      # frame count at the first rise
        hold_after = 0         # frames A held since liftoff
        prev_vy_up = None
        rise_cut = "budget"
        while not spent():
            self._step(steer(True), 1)
            y = self._pos()[1]
            min_y = min(min_y, y)
            if liftoff_at is None and y < start_y:
                liftoff_at = self.core.frame_count
            if liftoff_at is not None:
                hold_after = self.core.frame_count - liftoff_at + 1
            vy_up = self._vy_up()
            if vy_up is not None:
                if prev_vy_up is not None and prev_vy_up > 0.5 \
                        and vy_up <= 0:
                    rise_cut = "bonk"
                    break
                if hold_after >= self.JUMP_MIN_HOLD_FRAMES \
                        and vy_up <= 0:
                    rise_cut = "natural"
                    break
                prev_vy_up = vy_up
            else:
                if y > prev_y and min_y < start_y - 2:
                    rise_stall += 1
                    if rise_stall >= 2:
                        rise_cut = "natural"
                        break
                else:
                    rise_stall = 0
            prev_y = y
            if self.core.frame_count - start_frame >= 90:
                break
        extra["apex_y"] = min_y
        extra["apex_rise"] = start_y - min_y
        extra["a_hold_frames"] = hold_after
        extra["rise_cut"] = rise_cut if min_y < start_y - 2 \
            else "blocked"
        if min_y >= start_y - 2:
            self._step([], settle_frames)
            return self._intent_receipt("jump_arc", "failed_blocked",
                                        start_frame, start_pos, extra)
        # fall: steer without jump until y is stable = landed (only
        # counted once she is measurably falling, so the apex plateau
        # cannot fake a landing).
        still = 0
        prev_y = self._pos()[1]
        landed_y = None
        falling = False
        while not spent():
            self._step(steer(False), 1)
            y = self._pos()[1]
            if y > min_y + 4:
                falling = True
            if falling and y == prev_y:
                still += 1
                if still >= 4:
                    landed_y = y
                    break
            else:
                still = 0
            prev_y = y
        if landed_y is None:
            return self._intent_receipt("jump_arc", "failed_budget",
                                        start_frame, start_pos, extra)
        if extra["apex_rise"] < min_rise:
            self._step([], settle_frames)
            return self._intent_receipt("jump_arc", "failed_blocked",
                                        start_frame, start_pos, extra)
        if landed_y > start_y + 8:
            return self._intent_receipt("jump_arc", "failed_fell",
                                        start_frame, start_pos, extra)
        if target_x is not None and \
                abs(self._pos()[0] - target_x) > tolerance:
            res = self._creep_to_x(target_x, tolerance, landed_y,
                                   start_frame, budget, settle_frames)
            if res is not None:
                return self._intent_receipt("jump_arc", res,
                                            start_frame, start_pos,
                                            extra)
            return self._intent_receipt("jump_arc", "failed_budget",
                                        start_frame, start_pos, extra)
        self._step([], settle_frames)
        return self._intent_receipt("jump_arc", "ok", start_frame,
                                    start_pos, extra)

    def spin_jump(self, direction, max_frames=360, runup_frames=14,
                  settle_frames=6):
        """A running jump in `direction`, with the spin state
        VERIFIED from WRAM: "ok" only when the direction's spin pose
        (0x19 right / 0x1A left) was actually observed while she was
        airborne. A jump that leaves the ground without ever showing
        the spin pose (run-up too short, ran into a wall first) is
        "failed_blocked" with spin_verified False in the receipt --
        the input pattern alone never counts. Running off an edge
        during the run-up is "failed_fell". The arc runs to a landing
        so the receipt's end_pos is where she actually came down,
        which may be a lower floor: the jump is the intent, the
        landing place is reported, not hidden.

        A-hold contract (P03, Addendum 26; jump_arc patch
        Addendum 27, extended to spin_jump as its flagged
        follow-up): the jump cut is total -- releasing A zeroes
        upward velocity on the release frame -- so A is NEVER
        released on an arc profile. It stays held for at least
        JUMP_MIN_HOLD_FRAMES frames after liftoff and until the
        native Y speed says the rise is complete (vy >= 0). The
        receipt states the hold actually used: "a_hold_frames"
        (frames A was held after liftoff) and "rise_cut" --
        "natural" (rise completed with A held), "bonk" (a ceiling
        zeroed the speed mid-rise, A still held), "budget" (the
        frame cap forced the release), "blocked" (she never left
        the ground). No parameter requests a lowered arc, so a
        caller-requested cut cannot occur; if one is ever added
        it must report here as "caller"."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"direction": direction, "spin_verified": False}
        if start_pos is None or \
                direction not in ("LEFT", "RIGHT") or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(runup_frames, int) or runup_frames < 0 or \
                not isinstance(settle_frames, int) or settle_frames < 1:
            return self._intent_receipt("spin_jump", "rejected_invalid",
                                        start_frame, start_pos, extra)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        start_y = start_pos[1]
        spin_pose = self.SPIN_POSE[direction]
        # with runup_frames > 0 the run-up itself guarantees the
        # edge; at 0 only this guard does (0.5 audit, concern 2)
        self._fresh_press("A")

        def spent():
            return self.core.frame_count - start_frame >= budget

        for _ in range(runup_frames):
            if spent():
                return self._intent_receipt("spin_jump",
                                            "failed_budget",
                                            start_frame, start_pos,
                                            extra)
            self._step([direction], 1)
            if self._pos()[1] > start_y + 8:
                return self._intent_receipt("spin_jump", "failed_fell",
                                            start_frame, start_pos,
                                            extra)
        # jump: A added while the direction stays held. The rise
        # loop is jump_arc's, verbatim in structure (Addendum 27
        # follow-up): A is released only when the native Y speed
        # says the rise is COMPLETE -- (a) vy >= 0 with A held at
        # least JUMP_MIN_HOLD_FRAMES frames after liftoff:
        # "natural"; (b) the speed zeroes from a large upward
        # value in one frame, which gravity (0.109375 px/frame)
        # cannot do -- a ceiling ended the rise with A still
        # held: "bonk"; or (c) the 90-frame cap or the budget
        # forces the release: "budget". On a stub Vision (no
        # native speed read) the completion test falls back to
        # the integer-Y apex (two consecutive frames of y
        # increasing after a real rise); the minimum hold is a
        # live-physics rule and the stub's cartoon jump (apex
        # ~12 frames, cut caps speed instead of zeroing it) has
        # no register to enforce it against.
        spin_seen = False
        airborne = False
        min_y = self._pos()[1]
        prev_y = min_y
        rise_stall = 0
        liftoff_at = None      # frame count at the first rise
        hold_after = 0         # frames A held since liftoff
        prev_vy_up = None
        rise_cut = "budget"
        jump_start = self.core.frame_count
        while not spent():
            self._step([direction, "A"], 1)
            y = self._pos()[1]
            if self._pose() == spin_pose:
                spin_seen = True
            if y < start_y - 2:
                airborne = True
            min_y = min(min_y, y)
            if liftoff_at is None and y < start_y:
                liftoff_at = self.core.frame_count
            if liftoff_at is not None:
                hold_after = self.core.frame_count - liftoff_at + 1
            vy_up = self._vy_up()
            if vy_up is not None:
                if prev_vy_up is not None and prev_vy_up > 0.5 \
                        and vy_up <= 0:
                    rise_cut = "bonk"
                    break
                if hold_after >= self.JUMP_MIN_HOLD_FRAMES \
                        and vy_up <= 0:
                    rise_cut = "natural"
                    break
                prev_vy_up = vy_up
            else:
                if y > prev_y and min_y < start_y - 2:
                    rise_stall += 1
                    if rise_stall >= 2:
                        rise_cut = "natural"
                        break
                else:
                    rise_stall = 0
            prev_y = y
            if self.core.frame_count - jump_start >= 90:
                break
        extra["apex_y"] = min_y
        extra["apex_rise"] = start_y - min_y
        extra["a_hold_frames"] = hold_after
        extra["rise_cut"] = rise_cut if min_y < start_y - 2 \
            else "blocked"
        if not airborne:
            self._step([], settle_frames)
            extra["spin_verified"] = spin_seen
            return self._intent_receipt("spin_jump", "failed_blocked",
                                        start_frame, start_pos, extra)
        # fall: direction held for spin drift until she lands
        still = 0
        prev_y = self._pos()[1]
        falling = False
        landed = False
        while not spent():
            self._step([direction], 1)
            y = self._pos()[1]
            if self._pose() == spin_pose:
                spin_seen = True
            if y > min_y + 4:
                falling = True
            if falling and y == prev_y:
                still += 1
                if still >= 4:
                    landed = True
                    break
            else:
                still = 0
            prev_y = y
        extra["spin_verified"] = spin_seen
        if not landed:
            return self._intent_receipt("spin_jump", "failed_budget",
                                        start_frame, start_pos, extra)
        self._step([], settle_frames)
        if spin_seen:
            return self._intent_receipt("spin_jump", "ok", start_frame,
                                        start_pos, extra)
        return self._intent_receipt("spin_jump", "failed_blocked",
                                    start_frame, start_pos, extra)

    def wall_jump(self, wall_side, max_frames=600, max_kicks=3):
        """Wall jump off the wall on Samus's `wall_side`.

        Mechanics measured live in this harness (14 Dec 2026,
        probes on the 9F11 west gap and shaft; Leia's spin-first
        note in leia-review-0.5-2026-12-12.md pointed the way):
        spin jump into the wall and keep pressing toward it --
        contact is x pinned while airborne. Then hold AWAY: she
        turns in place against the wall (pose flips to the away
        spin) but stays in contact for the first few frames. Only
        after at least 3 away frames does a jump press fire the
        kick -- pressing A during the turn is eaten by the turn
        (away+0/1/2 frames all measured dead). The kick shows pose
        0x84 (right-hand wall) and launches her up and away: a full
        76 px rise off the 9F11 shaft wall. There is no separate
        stance pose: Addendum 11's 0x51 "stance" is a normal jump's
        falling pose (see the module docstring correction).

        Engage envelope: the caller starts her on the wall's own
        level with run-up room toward it. Started past the wall's
        base on a raised structure (the 9E9F channel, 0.5 audit
        concern 3), the engage runs off the structure and the
        honest verdict is failed_fell with 0 kicks -- the wall
        was never engaged; that is a start-geometry property,
        not a kick defect.

        Phases: engage (run-up to full walk speed, |dx| >= 3
        px/frame, jump from a grounded read, A held to the apex),
        press (hold toward until spin contact), turn (hold away
        >= 3 frames, still in contact), kick (A with away held,
        A kept held -- a released A cuts the launch like any
        jump), rise (away + A held to the kick's apex; steering
        back toward the wall mid-rise re-pins her and kills the
        rise, measured 18 px vs 76 px).
        "ok" when a kick produces a measured rise of at least 16 px
        from the kick point. "failed_blocked": no spin / no contact
        / kicks spent without a launch / grounded back at her
        starting level. "failed_fell": grounded below it."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"wall_side": wall_side, "kicks": 0}
        if start_pos is None or \
                wall_side not in ("LEFT", "RIGHT") or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(max_kicks, int) or max_kicks < 1:
            return self._intent_receipt("wall_jump", "rejected_invalid",
                                        start_frame, start_pos, extra)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        start_y = start_pos[1]
        toward = wall_side
        away = "LEFT" if wall_side == "RIGHT" else "RIGHT"
        spin_pose = self.SPIN_POSE[toward]

        def spent():
            return self.core.frame_count - start_frame >= budget

        def grounded_fail(y):
            return "failed_fell" if y > start_y + 8 else "failed_blocked"

        if self._pose() in self.SPIN_POSE.values():
            # already spinning (chained from a spin jump or a
            # previous kick): go straight to pressing into the
            # wall. The press phase only counts contact in the
            # spin pose FOR THIS WALL, so an opposite-facing spin
            # at entry is fine -- pressing toward the wall flips
            # it within a few frames.
            phase = "press"
        else:
            phase = "engage"
        phase_frames = 0
        kicks = 0
        contact_still = 0
        ground_still = 0
        engage_min_y = start_y
        engage_stall = 0
        jump_fired = False
        wall_x = None
        kick_x = kick_y = min_y = None
        prev_x, prev_y = start_pos
        rise_stall = 0
        while not spent():
            x, y = self._pos()
            pose = self._pose()
            # grounded resolution: y stable across 5 consecutive
            # top-of-loop reads (exactly one step apart) in the
            # press phase, or a landing below the start level in
            # engage, means she is back on a floor and the wall was
            # never engaged. (Not applied while engage is jumping:
            # a jump start legitimately sits at ground y briefly,
            # and the run-up is ground by definition.)
            if y == prev_y:
                ground_still += 1
            else:
                ground_still = 0
            if ground_still >= 5 and phase in ("engage", "press",
                                               "turn") and \
                    (phase != "engage" or y > start_y + 8):
                return self._intent_receipt(
                    "wall_jump", grounded_fail(y), start_frame,
                    start_pos, extra)
            if phase == "engage":
                # run toward the wall until she is measurably moving
                # (a facing turn eats the first frames; a fixed
                # run-up under-runs it), then add the jump -- and
                # KEEP it held to the apex. Releasing A early cuts
                # the jump at the knees (measured from the 9F11
                # ledge: A released as the spin pose appeared ->
                # ~0 px of rise, spin gone again on the lip floor
                # 15 frames later, no wall ever engaged).
                trigger = phase_frames >= 24 or \
                    (phase_frames >= 5 and abs(x - prev_x) >= 3)
                # |dx| >= 3 px/frame: full walk speed (the accel
                # curve passes 2 early; 3 is the top). The jump's
                # arc -- and therefore the height at which she
                # meets the wall -- is set by this speed: a slower
                # trigger meets the 9F11 shaft tile ~10 px lower,
                # and a kick pressed after its bottom edge (centre
                # y ~275) is dead (all measured).
                if jump_fired:
                    # A stays held to the apex (see the header
                    # comment: an early release cuts the jump).
                    self._step([toward, "A"], 1)
                    engage_min_y = min(engage_min_y, y)
                    # apex detection is pure physics (y fell after
                    # a real rise): the pose byte cannot be trusted
                    # here -- with A held, a spin slide against the
                    # wall reads 0x51, not the spin pose (measured).
                    if engage_min_y < start_y - 4 and \
                            y > engage_min_y:
                        engage_stall += 1
                    else:
                        engage_stall = 0
                    jumped = engage_stall >= 2
                elif trigger and y != prev_y and y > start_y + 6:
                    # she left the start floor before a grounded
                    # jump could trigger (ran off a lip): A now
                    # would be wasted in the air, and a held A on
                    # landing produces a NORMAL jump -- no spin,
                    # no wall jump (measured from the 9F11 ledge).
                    # Abort honestly; let the caller reposition.
                    return self._intent_receipt(
                        "wall_jump", "failed_blocked", start_frame,
                        start_pos, extra)
                elif trigger and y == prev_y:
                    # grounded (a flat read): jump now. On a slope
                    # step (y != prev_y by 1) the trigger waits for
                    # the next flat read instead of jumping mid-
                    # step or mid-fall.
                    jump_fired = True
                    self._step([toward, "A"], 1)
                    jumped = False
                else:
                    self._step([toward], 1)
                    jumped = False
                phase_frames += 1
                if jumped:
                    phase, phase_frames = "press", 0
                    contact_still = 0
                    ground_still = 0  # run-up reads are ground
                    # reads; press counts its own stillness
                elif phase_frames > 110:
                    return self._intent_receipt(
                        "wall_jump", "failed_blocked", start_frame,
                        start_pos, extra)
            elif phase == "press":
                self._step([toward], 1)
                phase_frames += 1
                if pose == spin_pose and x == prev_x and y != prev_y:
                    # pinned against the wall while airborne AND
                    # spinning: the slide. Contact in a non-spin fall
                    # does not count -- there is no wall jump out of
                    # it (measured: the kick press is simply eaten
                    # and she falls). y == prev_y is ground, handled
                    # above.
                    contact_still += 1
                    if contact_still >= 2:
                        # 2 frames, not more: a short wall (the
                        # 9F11 row-16 tile is 16 px tall, ~6 frames
                        # of slide at full fall speed) is already
                        # half gone by the time a 4-frame count
                        # finishes, and the kick then fires into
                        # open air below it (measured).
                        wall_x = x
                        phase, phase_frames = "turn", 0
                else:
                    contact_still = 0
                if phase_frames > 180:
                    return self._intent_receipt(
                        "wall_jump", "failed_blocked", start_frame,
                        start_pos, extra)
            elif phase == "turn":
                if phase_frames >= 3:
                    # 3 away frames done (the measured minimum: the
                    # turn eats the first ~3, and a jump press during
                    # them is wasted). Kick now, while she is still
                    # in contact -- unless she already drifted off.
                    # A real wall holds x to ~1 px; a 3+ px drift
                    # means the "contact" was open air (falling
                    # straight at the wall's x below its bottom).
                    if wall_x is not None and abs(x - wall_x) > 2:
                        phase, phase_frames = "press", 0
                        contact_still = 0
                    else:
                        phase, phase_frames = "kick", 0
                    prev_x, prev_y = x, y
                    continue
                self._step([away], 1)
                phase_frames += 1
                if phase_frames > 10:
                    phase, phase_frames = "press", 0
                    contact_still = 0
            elif phase == "kick":
                if phase_frames == 0:
                    kicks += 1
                    extra["kicks"] = kicks
                    kick_x, kick_y = x, y
                    # recorded at fire time, not only on the ok
                    # path: a receipt that counts a kick owes the
                    # caller where it happened even when the kick
                    # fails (0.5 audit, concern 3 variant B)
                    extra["kick_y"] = kick_y
                    min_y = y
                    rise_stall = 0
                    kick_blown = False
                # A stays HELD through the kick, exactly like a
                # jump: the kick pose (0x84) fires on a 1-frame
                # press too, but the launch velocity is cut to
                # ~nothing when A is released immediately
                # (measured: 0x84 at the wall, 0 px of rise, three
                # kicks in a row; the same kick with A held rose
                # 76 px).
                self._step([away, "A"], 1)
                phase_frames += 1
                ny = self._pos()[1]
                min_y = min(min_y, ny)
                if ny > kick_y + 4:
                    # she fell well below the kick point: the kick
                    # did not take. Anything rising after this is
                    # a landing re-jump on the held A, not a wall
                    # kick -- do not let the launch check below
                    # mistake it for one.
                    kick_blown = True
                launched = not kick_blown and \
                    (self._pose() == self.WALL_JUMP_POSE or
                     (ny < kick_y - 3 and
                      abs(self._pos()[0] - kick_x) >= 2))
                if launched:
                    phase, phase_frames = "rise", 0
                    rise_apex = False
                elif phase_frames > 12:
                    extra["apex_y"] = min_y
                    if kicks >= max_kicks:
                        return self._intent_receipt(
                            "wall_jump", "failed_blocked", start_frame,
                            start_pos, extra)
                    phase, phase_frames = "press", 0
                    contact_still = 0
            elif phase == "rise":
                # AWAY + A held to the kick's apex: the launch
                # carries her up and away from the wall, and
                # steering back toward it mid-rise re-pins her
                # against it and kills the rise (measured: 18 px
                # with toward-steering vs 76 px holding away).
                # After the apex she may drift back toward the
                # wall for a chain, but the success check below
                # normally returns before that matters.
                if rise_apex:
                    self._step([toward], 1)
                else:
                    self._step([away, "A"], 1)
                phase_frames += 1
                ny = self._pos()[1]
                if ny < min_y:
                    min_y = ny
                    rise_stall = 0
                elif ny > min_y:
                    # descending after the apex
                    rise_stall += 1
                    rise_apex = True
                if rise_stall >= 2:
                    # The kick's full arc is spent (A was held to
                    # this apex -- returning mid-rise at the 16 px
                    # threshold would strand the caller with the
                    # rise's remaining velocity cut by the A
                    # release, measured: 55 px of rise still in
                    # hand, 3 px realised). Only now judge it.
                    if kick_y - min_y >= 16:
                        extra["kick_y"] = kick_y
                        extra["apex_y"] = min_y
                        return self._intent_receipt(
                            "wall_jump", "ok", start_frame,
                            start_pos, extra)
                    # a weak kick. Re-engage if kicks remain.
                    extra["apex_y"] = min_y
                    if kicks >= max_kicks:
                        return self._intent_receipt(
                            "wall_jump", "failed_blocked",
                            start_frame, start_pos, extra)
                    phase, phase_frames = "press", 0
                    contact_still = 0
            prev_x, prev_y = x, y
        return self._intent_receipt("wall_jump", "failed_budget",
                                    start_frame, start_pos, extra)

    def land_at(self, target_x, max_frames=600, tolerance=3,
                settle_frames=6):
        """Land on target_x: steer toward it while airborne, then
        run the ground arrival creep on touchdown (counter-hold
        against momentum -- a released Samus coasts ~14 px in 6
        frames, T2 lesson 2, and a landing is exactly where that
        coast throws her off a ledge). "ok" on a measured standstill
        within tolerance of the target on the touchdown level.
        Called while standing, it is just the arrival creep on the
        current floor. "failed_fell": she slips off the touchdown
        level twice, or the creep drops her. "failed_blocked": the
        creep is pinned (a wall at the target's floor).
        "failed_budget": still airborne, or still creeping, when the
        budget runs out."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"target_x": target_x, "tolerance": tolerance}
        if start_pos is None or \
                not isinstance(target_x, int) or \
                isinstance(target_x, bool) or \
                not 0 <= target_x <= 0xFFFF or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(tolerance, int) or tolerance < 0 or \
                not isinstance(settle_frames, int) or settle_frames < 1:
            return self._intent_receipt("land_at", "rejected_invalid",
                                        start_frame, start_pos, extra)
        budget = min(max_frames, INTENT_MAX_FRAMES)

        def spent():
            return self.core.frame_count - start_frame >= budget

        slips = 0
        still = 0
        prev_y = start_pos[1]
        while not spent():
            x, y = self._pos()
            if y == prev_y:
                still += 1
            else:
                still = 0
            prev_y = y
            if still >= 4:
                # touchdown (or she was standing all along)
                res = self._creep_to_x(target_x, tolerance, y,
                                       start_frame, budget,
                                       settle_frames)
                if res == "ok":
                    return self._intent_receipt(
                        "land_at", "ok", start_frame, start_pos, extra)
                if res == "failed_fell":
                    slips += 1
                    if slips >= 2:
                        return self._intent_receipt(
                            "land_at", "failed_fell", start_frame,
                            start_pos, extra)
                    still = 0
                    prev_y = self._pos()[1]
                    continue
                if res is not None:
                    return self._intent_receipt(
                        "land_at", res, start_frame, start_pos, extra)
                return self._intent_receipt(
                    "land_at", "failed_budget", start_frame, start_pos,
                    extra)
            dx = x - target_x
            btns = [] if abs(dx) <= tolerance else \
                ["RIGHT" if dx < 0 else "LEFT"]
            self._step(btns, 1)
        return self._intent_receipt("land_at", "failed_budget",
                                    start_frame, start_pos, extra)

    # -- T4 intent primitive -----------------------------------------------
    # Door traversal. Composes the drive discipline of the T2/T3
    # loops (micro-batches under the T1 contract, stall detection
    # from position reads) with two reads vision already had: the
    # room id and the game state. No locomotion is re-implemented:
    # the approach IS the drive loop below, and the settle proof is
    # _settled(), the same measurement stop() makes.

    A_MISSILES = 0x09C6   # current missile count (trek-verified)

    # A pink/red door in this game takes 5 missile hits to
    # open -- exactly the whole current rack (5 max, Addendum
    # 11). The escalation ladder and the insufficiency refusal
    # are both priced against this constant.
    MISSILE_DOOR_COST = 5

    def _room_state(self):
        """(room_id, game_state) from WRAM, or (None, None)
        without a Vision (or when the report carries neither)."""
        if self.vision is None:
            return (None, None)
        r = self.vision.report()
        return (r.get("room"), r.get("game_state"))

    def _missiles(self):
        """Current missile count, or None when it cannot be read:
        the live Vision exposes u16(); a stub Vision may carry a
        "missiles" report field instead."""
        if self.vision is None:
            return None
        u16 = getattr(self.vision, "u16", None)
        if callable(u16):
            try:
                return u16(self.A_MISSILES)
            except Exception:
                pass
        m = self.vision.report().get("missiles")
        return m if isinstance(m, int) and not isinstance(m, bool) \
            else None

    def cross_door(self, direction, max_frames=900, settle_frames=6,
                   stall_after=10, allow_missile=True,
                   expect_room=None):
        """Cross the door in `direction` ("LEFT" / "RIGHT") and
        settle in the next room.

        Phases (all measured live 14 Dec 2026 on the four doors
        reachable from Andy's checkpoints -- 9F11 west door,
        9E9F east door, A107 east door, 9F11 bottom-alcove west
        door):
          drive   -- walk in `direction` until x stalls against
                     the closed door cap (or the room changes
                     under her because the door stood open).
          opener  -- one shot from the stall point, facing the
                     door (she drove into it, so she is facing
                     it; a 1-frame direction tap re-faces her
                     first in case a prior slide turned her).
                     A beam shot that opens the cap lets her
                     advance ~17 px into the doorway, where she
                     stalls once more at its inner edge; the next
                     cycle carries her through. Point-blank fire
                     at a door cap works -- Addendum 10's dud
                     lesson was about shot BLOCKS, a different
                     tile, and the door measurements here (4 of 4
                     doors, shots fired at the face) override it
                     for doors.
          ride    -- once the room id changes, the game state
                     reads 11 for ~115-125 frames of scroll.
                     NO inputs are issued: the loop steps empty
                     batches until the room id differs from the
                     start AND the game state is 8 again.
          settle  -- _settled() must prove a standstill in the
                     new room.
        "ok" requires BOTH the changed room id AND the measured
        standstill -- and, when expect_room is given, that the
        changed id IS expect_room (a crossing into any other
        room is "failed_blocked" at stage "transition": she
        went somewhere, just not where the caller sent her).
        The weapon is determined behaviourally: beam cycles
        that advance her make it a beam door ("opener" / "door"
        = "beam"); two consecutive beam cycles with no advance
        escalate to a missile ladder of up to MISSILE_DOOR_COST
        cycles (SELECT selects missiles in this save's config,
        trek-verified live; SELECT again afterwards deselects,
        so later beam cycles stay beam) when allow_missile is
        true -- the ladder stops at the first cycle that
        advances her, and a missile that opens the door makes
        "opener" / "door" = "missile", with missiles_before /
        missiles_after in the receipt accounting every spent
        missile. If the rack holds less than MISSILE_DOOR_COST
        at the escalation point, the receipt is
        "rejected_insufficient_ammo": beam has demonstrably
        failed, a missile door costs more than the rack holds,
        and no missile is spent finding that out. If no cycle
        ever advances her, the receipt is "failed_blocked" with
        "door" = "undetermined" -- the intent never guesses a
        door type it could not observe. Every receipt carries
        "stage" -- "approach" (driving, no opener cycle yet),
        "open" (opener cycles), "transition" (riding the
        scroll), "arrival-verify" (the settle proof) -- naming
        the phase the intent ended in. "failed_budget": the
        budget ran out in any phase. "rejected_invalid": no
        Vision / no room read, a direction other than LEFT or
        RIGHT (vertical doors are out of scope -- see the
        module docstring), an expect_room that is malformed or
        equals the current room, or malformed arguments."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        start_room, _ = self._room_state()
        extra = {"direction": direction, "start_room": start_room,
                 "end_room": start_room, "opener": None,
                 "door": "undetermined", "shots_fired": 0,
                 "stage": "approach", "expect_room": expect_room,
                 "missiles_required": self.MISSILE_DOOR_COST,
                 "missiles_before": self._missiles(),
                 "missiles_after": None}
        if start_pos is None or start_room is None or \
                direction not in ("LEFT", "RIGHT") or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(settle_frames, int) or \
                settle_frames < 1 or \
                not isinstance(stall_after, int) or stall_after < 1 or \
                (expect_room is not None and
                 (not isinstance(expect_room, int) or
                  isinstance(expect_room, bool) or
                  not 0 <= expect_room <= 0xFFFF or
                  expect_room == start_room)):
            return self._intent_receipt("cross_door",
                                        "rejected_invalid",
                                        start_frame, start_pos, extra)
        budget = min(max_frames, INTENT_MAX_FRAMES)
        sign = 1 if direction == "RIGHT" else -1

        def spent():
            return self.core.frame_count - start_frame >= budget

        def finish(status):
            extra["end_room"] = self._room_state()[0]
            extra["missiles_after"] = self._missiles()
            return self._intent_receipt("cross_door", status,
                                        start_frame, start_pos,
                                        extra)

        def fire_cycle(weapon):
            """One opener shot + an advance test. Returns
            "changed" (the room flipped), "advanced" (she moved
            past the stall point -- the cap opened), "stuck"
            (no advance: the shot did not open what she faces),
            or "budget"."""
            extra["stage"] = "open"
            stall_x = self._pos()[0]
            if weapon == "missile":
                self._step(["SELECT"], 2)   # select missiles
                self._step([], 4)
            self._step([direction], 1)      # face the door
            self._step(["X"], 2)            # fire
            extra["shots_fired"] += 1
            self._step([], 6)
            if weapon == "missile":
                # deselect again (only missiles are owned, so
                # SELECT cycles missiles -> none): later beam
                # cycles must stay beam, or the accounting lies.
                self._step(["SELECT"], 2)
                self._step([], 4)
            for _ in range(20):
                if spent():
                    return "budget"
                self._step([direction], 2)
                if self._room_state()[0] != start_room:
                    return "changed"
            nx = self._pos()[0]
            return "advanced" if (nx - stall_x) * sign > 2 \
                else "stuck"

        # -- drive + opener --------------------------------------
        beam_cycles = 0
        stuck_streak = 0
        missile_tried = False
        last_x = start_pos[0]
        still = 0
        changed = False
        while not spent():
            self._step([direction], 2)
            if self._room_state()[0] != start_room:
                changed = True
                break
            x = self._pos()[0]
            if x == last_x:
                still += 2
            else:
                still = 0
            last_x = x
            if still < stall_after:
                continue
            still = 0
            # stalled against something. Decide the weapon from
            # what has been OBSERVED, not from a door table.
            if not missile_tried and allow_missile and \
                    stuck_streak >= 2:
                missiles = self._missiles()
                if missiles is not None and \
                        missiles < self.MISSILE_DOOR_COST:
                    # Beam has demonstrably failed (two cycles,
                    # no advance): what she faces answers to
                    # missiles or to nothing she carries, and a
                    # missile door costs MISSILE_DOOR_COST --
                    # more than the rack holds. Hard refusal,
                    # receipt-level: no missile is spent finding
                    # out the rack is short.
                    return finish("rejected_insufficient_ammo")
                if missiles is not None:
                    # The ladder: missile cycles until one
                    # advances her, the crossing fires, or the
                    # full door cost is spent. A pink door takes
                    # every one of the MISSILE_DOOR_COST hits;
                    # a door that opens mid-ladder stops the
                    # spending there.
                    missile_tried = True
                    ladder = "stuck"
                    for _ in range(self.MISSILE_DOOR_COST):
                        res = fire_cycle("missile")
                        if res == "budget":
                            return finish("failed_budget")
                        if res in ("changed", "advanced"):
                            ladder = res
                            break
                    if ladder == "changed":
                        extra["opener"] = "missile"
                        extra["door"] = "missile"
                        changed = True
                        break
                    if ladder == "advanced":
                        extra["opener"] = "missile"
                        extra["door"] = "missile"
                        stuck_streak = 0
                        last_x = self._pos()[0]
                        continue
                    # Full cost spent, still stuck: not a door
                    # these weapons open. Fall through to beam
                    # cycles until they are exhausted too.
                    stuck_streak = 0
                    continue
                # Missile count unreadable: the escalation
                # cannot be priced, so it is not attempted;
                # beam cycles run to their own verdict below.
            if beam_cycles >= 6:
                # six shot cycles (three times the measured two)
                # with no crossing: a wall, not a door.
                return finish("failed_blocked")
            res = fire_cycle("beam")
            beam_cycles += 1
            if res == "changed":
                # a crossing during a beam cycle's advance test
                # is the beam's work -- unless a missile already
                # opened this door and the advance is just the
                # doorway finishing (the missile stays the
                # opener of record; accounting must not rewrite
                # it).
                if extra["opener"] is None:
                    extra["opener"] = "beam"
                    extra["door"] = "beam"
                changed = True
                break
            if res == "budget":
                return finish("failed_budget")
            if res == "advanced":
                if extra["opener"] is None:
                    extra["opener"] = "beam"
                    extra["door"] = "beam"
                stuck_streak = 0
            else:
                stuck_streak += 1
            last_x = self._pos()[0]
        if not changed:
            return finish("failed_budget")

        # -- ride the transition out, hands off ------------------
        extra["stage"] = "transition"
        while not spent():
            self._step([], 5)
            room, game_state = self._room_state()
            if room != start_room and game_state == 8:
                break
        else:
            return finish("failed_budget")
        if self._room_state()[0] == start_room:
            # defensive: the ride only ends on a changed room;
            # a revert would mean the transition never happened.
            return finish("failed_blocked")
        if expect_room is not None and \
                self._room_state()[0] != expect_room:
            # She crossed -- into the wrong room. The crossing
            # is real (end_room says where she is); the caller's
            # destination check is what failed.
            return finish("failed_blocked")

        # -- settle proof in the new room -------------------------
        extra["stage"] = "arrival-verify"
        for _ in range(12):
            if spent():
                break
            settled, _ = self._settled(settle_frames)
            if settled:
                return finish("ok")
        return finish("failed_budget")

    # -- T6 intent primitives ----------------------------------------------
    # Morph Ball and Contact Physics (Leia's proposal, Andy's
    # authorization, 14 Dec 2026). Three independent primitives in
    # the library's style: morph() / unmorph() / roll_to_x(). The
    # transformation is VERIFIED from the game's own state -- the
    # movement-type byte ($0A1F) and the Y radius ($0B00) -- never
    # assumed from the input pattern: a DOWN tap that the game
    # ignored (or ate as a crouch) is not a morph, and the receipt
    # says so. Measured state table (live, 14 Dec 2026, probes
    # build/t6_probe1.py / t6_probe2.py):
    #   standing   move 0,  y_radius 21 (airborne 19), centre +0
    #   crouching  move 5,  y_radius 16, centre +5
    #   spin       move 3,  y_radius 12 (at wall contact)
    #   ball       move 4 (ground) / 8 (air) / 15 (shift),
    #              y_radius 7, centre +14 on the same floor
    # Ball physics, measured: top roll speed ~3.3 px/frame after a
    # ~10-frame accel; a released ball stops dead (0 px of coast
    # over 60 frames from full speed -- unlike standing Samus,
    # whose ~14 px coast shaped walk_to_x's arrival mode); the
    # ball rolls down slopes freely (move reads 8 on steep ones,
    # so groundedness in ball form is judged from the y trace,
    # exactly as walk_to_x judges it standing).

    A_MOVE_TYPE = 0x0A1F   # movement type (pose block byte 3)
    A_Y_RADIUS = 0x0B00    # collision half-height in px
    BALL_Y_RADIUS = 7
    BALL_MOVES = (4, 8, 15)        # ground / airborne / shifting
    MOVE_BALL_GROUND = 4

    def _move_type(self):
        """Samus's movement type ($0A1F), or None when it cannot
        be read: the live Vision exposes u8(); a stub Vision may
        carry the pose block in report() instead (byte 3)."""
        if self.vision is None:
            return None
        u8 = getattr(self.vision, "u8", None)
        if callable(u8):
            try:
                return u8(self.A_MOVE_TYPE)
            except Exception:
                pass
        raw = self.vision.report().get("pose_raw")
        if raw:
            try:
                return bytes.fromhex(raw)[3]
            except Exception:
                return None
        return None

    def _y_radius(self):
        """Samus's collision half-height ($0B00), or None when it
        cannot be read (no u8() on the Vision)."""
        if self.vision is None:
            return None
        u8 = getattr(self.vision, "u8", None)
        if callable(u8):
            try:
                return u8(self.A_Y_RADIUS)
            except Exception:
                return None
        return None

    def _in_ball(self, move, yrad):
        """Verified ball form: BOTH the movement type and the
        radius must say ball -- either alone can transiently
        agree mid-shift (probe 2: the first airborne DOWN tap
        read move 2 with radius 10, neither ball value)."""
        return move in self.BALL_MOVES and yrad == self.BALL_Y_RADIUS

    def _form_extra(self, extra):
        move, yrad = self._move_type(), self._y_radius()
        extra["move_type"] = move
        extra["y_radius"] = yrad
        extra["form"] = "ball" if self._in_ball(move, yrad) else \
            {0: "standing", 1: "running", 5: "crouched"}.get(
                move, "unmorphed")
        return extra

    def morph(self, max_frames=240, settle_frames=6):
        """Morph into the ball. DOWN taps (3 frames pressed, 3
        released) are issued one at a time, and after each tap
        the state is polled for up to 10 frames: "ok" only when
        the movement type AND the Y radius both read ball
        (move 4/8/15, radius 7) -- the tap count varies with the
        entry state (measured: 2 taps from standing via crouch,
        1 tap from the crouch-exit transition, 2 in plain or
        spin air, 1 during a wall kick's rise), so the loop is
        driven by the verification, not by a fixed pattern.
        Called while airborne, it morphs in the air: the receipt
        is "ok" with "airborne" True and the ball state verified
        mid-flight (she lands as a ball). Called already in ball
        form, it proves the state over a short release and
        returns "ok". "failed_blocked": the taps were spent and
        the state never read ball. "rejected_invalid": no Vision,
        or the verification reads are unavailable -- an intent
        that cannot verify the transformation does not claim it.
        """
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"airborne": False}
        if start_pos is None or self._move_type() is None or \
                self._y_radius() is None or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(settle_frames, int) or \
                settle_frames < 1:
            return self._intent_receipt("morph", "rejected_invalid",
                                        start_frame, start_pos,
                                        self._form_extra(extra))
        budget = min(max_frames, INTENT_MAX_FRAMES)
        entry_move = self._move_type()
        grounded_entry = entry_move in (0, 1, 5)

        def spent():
            return self.core.frame_count - start_frame >= budget

        def ball():
            return self._in_ball(self._move_type(), self._y_radius())

        def verified():
            """Ball state verified; on a grounded entry, first
            poll through the morph shift (the shift hop reads
            move 15/8 for a few frames) until she is rolling on
            the ground (move 4) -- the caller's morph happened
            on the ground and the receipt should land there.
            On an airborne entry the first verified ball read
            IS the result (airborne True)."""
            if grounded_entry and \
                    self._move_type() != self.MOVE_BALL_GROUND:
                for _ in range(45):
                    if spent() or \
                            self._move_type() == self.MOVE_BALL_GROUND:
                        break
                    self._step([], 1)
            extra["airborne"] = \
                self._move_type() != self.MOVE_BALL_GROUND
            return self._intent_receipt(
                "morph", "ok", start_frame, start_pos,
                self._form_extra(extra))

        if ball():
            self._step([], settle_frames)
            if ball():
                return verified()
        for _ in range(6):
            if spent():
                break
            self._step(["DOWN"], 3)
            self._step([], 3)
            for _ in range(10):
                if spent():
                    break
                if ball():
                    return verified()
                self._step([], 1)
        if spent():
            return self._intent_receipt(
                "morph", "failed_budget", start_frame, start_pos,
                self._form_extra(extra))
        return self._intent_receipt(
            "morph", "failed_blocked", start_frame, start_pos,
            self._form_extra(extra))

    def unmorph(self, max_frames=300, settle_frames=6):
        """Unmorph back to full height. UP taps are issued and
        the state is polled after each: success is the movement
        type leaving the ball family AND the Y radius restored
        (>= 16). The game's unmorph lands her CROUCHED (radius
        16, measured); a second UP tap stands her up (radius
        21), and the intent takes it when it works -- the
        receipt's "form" says which state she ended in.
        "failed_no_headroom": she is grounded in ball form
        (move 4), genuine UP taps were issued, and the state
        never changed -- the game refuses to stand her where
        the ceiling is too low (a 1-tile tunnel), and that
        refusal is the receipt, not a hang and not a false ok.
        Called airborne in ball form, the intent first waits
        for the landing (UP does nothing in the air), then
        applies the same test on the ground. Called when she
        is not in ball form at all, the goal state already
        holds and is verified: "ok", zero transformation
        needed. "rejected_invalid": no Vision / unreadable
        state / bad arguments."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {}
        if start_pos is None or self._move_type() is None or \
                self._y_radius() is None or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(settle_frames, int) or \
                settle_frames < 1:
            return self._intent_receipt("unmorph", "rejected_invalid",
                                        start_frame, start_pos,
                                        self._form_extra(extra))
        budget = min(max_frames, INTENT_MAX_FRAMES)

        def spent():
            return self.core.frame_count - start_frame >= budget

        def ball():
            return self._in_ball(self._move_type(), self._y_radius())

        if not ball():
            self._step([], 2)
            if not ball():
                return self._intent_receipt(
                    "unmorph", "ok", start_frame, start_pos,
                    self._form_extra(extra))
        # airborne ball: wait for the ground (move 4) -- an UP
        # tap in the air is not an unmorph attempt and is never
        # counted as one.
        while not spent() and self._move_type() != self.MOVE_BALL_GROUND:
            if not ball():
                break
            self._step([], 2)
        if not ball():
            return self._intent_receipt(
                "unmorph", "ok", start_frame, start_pos,
                self._form_extra(extra))
        if spent():
            return self._intent_receipt(
                "unmorph", "failed_budget", start_frame, start_pos,
                self._form_extra(extra))
        # grounded ball: genuine UP taps, state polled after each
        for _ in range(3):
            if spent():
                break
            self._step(["UP"], 3)
            self._step([], 3)
            for _ in range(24):
                if spent():
                    break
                if not ball() and (self._y_radius() or 0) >= 16:
                    break
                self._step([], 1)
            if not ball() and (self._y_radius() or 0) >= 16:
                break
        if ball():
            if spent():
                return self._intent_receipt(
                    "unmorph", "failed_budget", start_frame,
                    start_pos, self._form_extra(extra))
            return self._intent_receipt(
                "unmorph", "failed_no_headroom", start_frame,
                start_pos, self._form_extra(extra))
        # she is out of the ball, crouched (move 5, radius 16)
        # by the game's own unmorph: one more UP tap stands her
        # (measured). The unmorph animation passes through
        # transient movement values before the crouch settles,
        # so poll for the crouch (tapping UP once it shows)
        # rather than checking once. If she never stands, the
        # crouch is still a truthful unmorphed end state and
        # the receipt's "form" says so.
        tapped = False
        for _ in range(60):
            if spent() or self._move_type() == 0:
                break
            if self._move_type() == 5 and not tapped:
                tapped = True
                self._step(["UP"], 3)
                self._step([], 3)
                continue
            self._step([], 1)
        self._step([], settle_frames)
        return self._intent_receipt(
            "unmorph", "ok", start_frame, start_pos,
            self._form_extra(extra))

    def roll_to_x(self, target_x, max_frames=600, tolerance=2,
                  step=2, stall_after=30, settle_frames=6):
        """Roll (in ball form) to target_x on the current ground
        level: walk_to_x's closed loop, in the form the tunnel
        takes. Precondition, verified before a single frame
        runs: she is in ball form (movement type + radius) --
        anything else is "rejected_invalid" with zero frames;
        call morph() first. Called while the ball is airborne
        (move 8), the intent waits for the landing before
        driving. Arrival differs from walk_to_x's on measured
        ball physics: a released ball stops dead (0 px coast
        over 60 frames from full speed, probe 1), so arrival
        releases to brake instead of counter-holding -- the
        counter-hold walk_to_x needs would roll her backwards.
        The fell watch is walk_to_x's audit rule, unchanged:
        the level ratchets to any level she is vertically still
        on for 3 reads (slopes are rolls, not falls), and a
        descent past the 8 px band convicts "failed_fell" only
        at free-fall speed (>= 5 px/frame; the same < ~60 px
        blind spot applies, and Leia's native-speed candidate
        does not close it -- Addendum 21). The settle proof
        additionally requires the ball form intact (radius 7)
        and y stable, not just x. "failed_blocked": x unchanged
        for stall_after frames while driven (a wall, or a step
        the ball cannot climb -- the ball has no jump).
        "failed_budget": the budget ran out."""
        start_frame = self.core.frame_count
        start_pos = self._pos()
        extra = {"target_x": target_x, "tolerance": tolerance}
        move, yrad = self._move_type(), self._y_radius()
        if start_pos is None or move is None or yrad is None or \
                not isinstance(target_x, int) or \
                isinstance(target_x, bool) or \
                not 0 <= target_x <= 0xFFFF or \
                not isinstance(max_frames, int) or max_frames < 1 or \
                not isinstance(tolerance, int) or tolerance < 0 or \
                not isinstance(step, int) or step < 1 or \
                not isinstance(stall_after, int) or stall_after < 1 or \
                not isinstance(settle_frames, int) or \
                settle_frames < 1 or \
                not self._in_ball(move, yrad):
            return self._intent_receipt("roll_to_x",
                                        "rejected_invalid",
                                        start_frame, start_pos,
                                        self._form_extra(extra))
        budget = min(max_frames, INTENT_MAX_FRAMES)

        def spent():
            return self.core.frame_count - start_frame >= budget

        def done(status):
            return self._intent_receipt("roll_to_x", status,
                                        start_frame, start_pos,
                                        self._form_extra(extra))

        # airborne ball: wait for the grounded roll (move 4
        # with y still) before driving anywhere.
        if move != self.MOVE_BALL_GROUND:
            still = 0
            prev_y = start_pos[1]
            while not spent():
                self._step([], 1)
                x, y = self._pos()
                if self._move_type() == self.MOVE_BALL_GROUND and \
                        y == prev_y:
                    still += 1
                    if still >= 3:
                        break
                else:
                    still = 0
                prev_y = y
            else:
                return done("failed_budget")
            if not self._in_ball(self._move_type(), self._y_radius()):
                return done("failed_blocked")
            start_pos = self._pos()

        level_y = start_pos[1]
        stall = 0
        arrival = False
        last_x, last_frame = start_pos[0], self.core.frame_count
        prev_y = start_pos[1]
        still = 0
        while not spent():
            x, y = self._pos()
            now = self.core.frame_count
            dt = now - last_frame
            v = (x - last_x) / dt if dt > 0 else 0.0
            last_x, last_frame = x, now
            dy = y - prev_y
            prev_y = y
            if abs(y - level_y) > 8 and dt > 0 and \
                    abs(dy) >= 5 * dt:
                return done("failed_fell")
            if dy == 0:
                still += 1
                if still >= 3:
                    level_y = y
            else:
                still = 0
            dx = x - target_x
            if not arrival and abs(dx) <= max(tolerance + 2,
                                             abs(v) * 6):
                arrival = True
            if arrival:
                if abs(v) >= 1.5:
                    # release brakes the ball (measured: no
                    # coast) -- counter-holding would roll her
                    # back past the target.
                    self._step([], 1)
                    continue
                if abs(dx) <= tolerance:
                    x0, y0 = self._pos()
                    self._step([], settle_frames)
                    x1, y1 = self._pos()
                    if abs(x1 - x0) <= 1 and abs(y1 - y0) <= 1 and \
                            abs(x1 - target_x) <= tolerance + 2 and \
                            abs(y1 - level_y) <= 8 and \
                            self._in_ball(self._move_type(),
                                          self._y_radius()):
                        return done("ok")
                    if abs(x1 - x0) <= 1 and abs(y1 - y0) <= 1:
                        self._step(
                            ["RIGHT" if x1 < target_x else "LEFT"], 1)
                        stall = 0
                        p2 = self._pos()
                        last_x, last_frame = p2[0], \
                            self.core.frame_count
                        prev_y = p2[1]
                    continue
                self._step(["RIGHT" if dx < 0 else "LEFT"], 1)
                if self._pos()[0] == x:
                    stall += 1
                    if stall >= stall_after:
                        return done("failed_blocked")
                else:
                    stall = 0
                continue
            if v != 0.0 and abs(v) > 0.6 and dx != 0 and \
                    (v > 0) == (dx > 0):
                # momentum away from the target: release kills
                # it (ball braking), no counter-steer needed.
                self._step([], 2)
                continue
            direction = "RIGHT" if dx < 0 else "LEFT"
            n = step if abs(dx) > 16 else 1
            self._step([direction], n)
            if self._pos()[0] == x:
                stall += n
                if stall >= stall_after:
                    return done("failed_blocked")
            else:
                stall = 0
        return done("failed_budget")
