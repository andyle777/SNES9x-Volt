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
"failed_fell" (walk_to_x only: Samus left her starting ground level
by more than 8 px -- she went off an edge, so the x match is not a
walk success), "failed_budget" (frame budget exhausted) and
"rejected_invalid" (bad arguments, or no Vision attached -- intents
measure position, so without a Vision there is nothing to close the
loop with). Budgets are hard-capped at INTENT_MAX_FRAMES.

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
        (released, x stable within 1 px over settle_frames) AND still
        on the starting ground level (|y - start_y| <= 8).
        "failed_fell": y left the starting level by > 8 px before
        arrival -- she went off an edge; an x match down a drop is
        not a walk. "failed_blocked": x unchanged for stall_after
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
        stall = 0
        arrival = False
        last_x, last_frame = start_pos[0], start_frame
        while self.core.frame_count - start_frame < budget:
            x, y = self._pos()
            now = self.core.frame_count
            dt = now - last_frame
            v = (x - last_x) / dt if dt > 0 else 0.0
            last_x, last_frame = x, now
            if abs(y - start_y) > 8:
                return self._intent_receipt("walk_to_x", "failed_fell",
                                            start_frame, start_pos, extra)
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
                            abs(self._pos()[1] - start_y) <= 8:
                        return self._intent_receipt(
                            "walk_to_x", "ok", start_frame, start_pos,
                            extra)
                    if settled:
                        self._step(["RIGHT" if dx2 < 0 else "LEFT"], 1)
                        stall = 0
                        last_x, last_frame = self._pos()[0], \
                            self.core.frame_count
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
