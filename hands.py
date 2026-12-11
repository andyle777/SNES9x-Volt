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
  receipt  = {"seq", "status", "frames_advanced", "start_frame",
             "end_frame", "report"}
             status is "ok", "rejected_stale" (seq not newer than
             the last executed seq; nothing ran) or "rejected_invalid"
             (malformed command; nothing ran). "report" is the
             terminal vision.report() when a Vision is attached, else
             a minimal {"frame_count": n}.

This is where FORK.md's intent-level primitives live as they are
built: each intent compiles down to bounded batches via execute(),
and the receipts double as the session-report record, replacing
hand-counted frame claims in play logs.

Stdlib only, same as driver.py. driver.py's primitives (hold,
run_frames) are reused as-is, never rewritten.
"""

from driver import BUTTONS

MAX_FRAMES = 120


class Hands:
    def __init__(self, core, vision=None):
        self.core = core
        self.vision = vision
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
        if not isinstance(seq, int) or isinstance(seq, bool) or \
                not isinstance(frames, int) or isinstance(frames, bool) or \
                frames < 1 or \
                not isinstance(buttons, (list, tuple)) or \
                any(not isinstance(b, str) or
                    b.strip().upper() not in BUTTONS for b in buttons):
            return self._receipt(seq, "rejected_invalid", 0, start)
        if seq <= self.last_seq:
            return self._receipt(seq, "rejected_stale", 0, start)
        frames = min(frames, MAX_FRAMES)
        self.core.hold(list(buttons), frames)
        self.last_seq = seq
        return self._receipt(seq, "ok", frames, start)

    def batch(self, buttons, frames):
        """Convenience: execute with the next sequence number."""
        return self.execute({"seq": self.last_seq + 1,
                             "buttons": list(buttons),
                             "frames": frames})
