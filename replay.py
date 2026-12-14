#!/usr/bin/env python3
"""replay.py -- T5: deterministic replay / regression for SNES9x VOLT.

Leia Intent Motor Library, stage T5 (Leia review 12 Dec 2026:
"T5 deterministic replay/regression" -- the last stage of the
T1-T5 sequence). T1-T4 made every intent a closed loop that
returns a measured receipt; T5 makes a whole SESSION replayable:
a recording captures the starting state (by path + sha256), the
settle that follows the load, and the ordered op stream (intent
calls with their arguments, and raw batches) together with the
outcome each op measurably produced. Replaying a recording
re-issues the same stream from the same state and compares every
op's outcome against the record -- status, frames advanced, end
position, and a world snapshot (room, position, energy, missiles,
game state). Any divergence is reported with the op index and the
field that moved, expected vs actual; nothing is silently
absorbed. That is the point: when a future change to hands.py
alters an intent's behaviour, the replay verdict changes, and the
regression is caught by a diff instead of by hand-counted frames
in a play log.

Why op level and not batch level: intents compile down to
execute() batches, so a batch-level replay would reproduce the
old intent's batches even if the intent's code changed. Recording
the intent calls themselves means the replay re-runs the CURRENT
intent code -- a behaviour change shows up as an outcome diff.

Determinism basis: the core is deterministic for a fixed state +
input stream (framepair's determinism check, Addendum 12; the T4
suites re-ran crossings across processes with identical frame
counts, Addenda 17-18). A recording therefore either replays
exactly or the harness changed -- both are facts worth having.

State identity is enforced, not assumed: a recording names its
starting state by sha256, and replay refuses (verdict
"rejected_state_mismatch", zero frames run) when the state file
it is handed hashes differently. A replay against the wrong
state can never produce a false pass.

This module is new code beside hands.py/driver.py; neither is
modified, and vision.py is only read through its existing
report()/u16() surface (perception freeze intact).

Recording format (JSON):
  {"format": "volt-replay", "version": 1,
   "state": {"path": "states/<name>.state", "sha256": hex},
   "settle_frames": 30, "session_id": "volt-t5",
   "start": snapshot,
   "ops": [{"index", "kind": "intent"|"batch", "name"/"buttons",
            "args"/"frames", "at_frame", "outcome": {...}}, ...],
   "final": snapshot}
  snapshot = {"frame_offset", "room", "x", "y", "energy",
              "missiles", "game_state"}
  intent outcome = {"status", "frames_advanced", "start_pos",
                    "end_pos", "end": snapshot, + measured extras
                    when the receipt carries them: stage, door,
                    missiles_before/after, end_room, apex_y,
                    apex_rise, kick_y, kicks, spin_verified}
  batch outcome = {"status", "frames_advanced", "end": snapshot}

Stdlib only, same as driver.py.
"""

import copy
import hashlib
import json
import os

from hands import Hands

FORMAT = "volt-replay"
VERSION = 1
SETTLE_FRAMES = 30
DEFAULT_SESSION_ID = "volt-t5"
BASE = os.path.dirname(os.path.abspath(__file__))

INTENT_NAMES = frozenset([
    "walk_to_x", "brake", "stop",
    "jump_arc", "spin_jump", "wall_jump", "land_at",
    "cross_door",
    "morph", "unmorph", "roll_to_x",
])

# Receipt fields that describe what an intent measurably did, when
# the intent's receipt carries them. session_id and the absolute
# start/end frame counters are deliberately excluded: the session
# id is a label, and absolute frames depend on the core's boot
# path -- frames_advanced and at_frame (relative to the session
# start) carry the same information deterministically.
EXTRA_KEYS = ("stage", "door", "missiles_before", "missiles_after",
              "end_room", "apex_y", "apex_rise", "kick_y", "kicks",
              "spin_verified",
              # T6 evidence fields: the transformation state the
              # morph-family receipts verify (movement type, Y
              # radius, form label, airborne flag).
              "move_type", "y_radius", "form", "airborne")

A_MISSILES = 0x09C6  # the address cross_door reads (hands.py T4)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _lists(value):
    """Recursively convert tuples to lists (JSON shape)."""
    if isinstance(value, tuple):
        return [_lists(v) for v in value]
    if isinstance(value, list):
        return [_lists(v) for v in value]
    if isinstance(value, dict):
        return {k: _lists(v) for k, v in value.items()}
    return value


def snapshot(core, vision, t0):
    """World snapshot relative to session frame t0."""
    r = vision.report()
    return {"frame_offset": core.frame_count - t0,
            "room": r["room"],
            "x": r["samus_x"],
            "y": r["samus_y"],
            "energy": r["energy"],
            "missiles": vision.u16(A_MISSILES),
            "game_state": r["game_state"]}


def _intent_outcome(receipt, core, vision, t0):
    out = {"status": receipt["status"],
           "frames_advanced": receipt["frames_advanced"],
           "start_pos": _lists(receipt.get("start_pos")),
           "end_pos": _lists(receipt.get("end_pos")),
           "end": snapshot(core, vision, t0)}
    for key in EXTRA_KEYS:
        if key in receipt:
            out[key] = _lists(receipt[key])
    return out


def _batch_outcome(receipt, core, vision, t0):
    return {"status": receipt["status"],
            "frames_advanced": receipt["frames_advanced"],
            "end": snapshot(core, vision, t0)}


def _run_op(hands, op):
    """Execute one recorded op against `hands`; return its receipt.
    Raises ValueError for an op the harness cannot issue."""
    kind = op.get("kind")
    if kind == "intent":
        name = op.get("name")
        if name not in INTENT_NAMES:
            raise ValueError("unknown intent %r" % (name,))
        return getattr(hands, name)(**op.get("args", {}))
    if kind == "batch":
        return hands.batch(list(op.get("buttons", [])),
                           int(op.get("frames", 0)))
    raise ValueError("unknown op kind %r" % (kind,))


def _outcome_of(op, receipt, core, vision, t0):
    if op.get("kind") == "intent":
        return _intent_outcome(receipt, core, vision, t0)
    return _batch_outcome(receipt, core, vision, t0)


def _resolve_state(recording, state_path):
    """The state file a replay will load: the explicit override if
    given, else the recording's own path resolved against BASE."""
    if state_path is not None:
        return state_path
    return os.path.join(BASE, recording["state"]["path"])


# ---------------------------------------------------------------------------
# record
# ---------------------------------------------------------------------------


def record(core, vision, state_path, ops, session_id=DEFAULT_SESSION_ID,
           settle_frames=SETTLE_FRAMES):
    """Run `ops` from the state at `state_path` and return the
    recording dict. The state file is loaded, never written.
    `ops` is a list of {"kind": "intent", "name": ..., "args": {...}}
    or {"kind": "batch", "buttons": [...], "frames": n}."""
    digest = sha256_file(state_path)
    core.load_state(state_path)
    core.run_frames(settle_frames)
    t0 = core.frame_count
    hands = Hands(core, vision=vision, session_id=session_id)
    rel = os.path.relpath(state_path, BASE)
    recording = {"format": FORMAT,
                 "version": VERSION,
                 "state": {"path": rel, "sha256": digest},
                 "settle_frames": settle_frames,
                 "session_id": session_id,
                 "start": snapshot(core, vision, t0),
                 "ops": [],
                 "final": None}
    for index, op in enumerate(ops):
        entry = {"index": index,
                 "kind": op.get("kind"),
                 "at_frame": core.frame_count - t0}
        if op.get("kind") == "intent":
            entry["name"] = op.get("name")
            entry["args"] = _lists(copy.deepcopy(op.get("args", {})))
        elif op.get("kind") == "batch":
            entry["buttons"] = list(op.get("buttons", []))
            entry["frames"] = int(op.get("frames", 0))
        receipt = _run_op(hands, op)
        entry["outcome"] = _outcome_of(op, receipt, core, vision, t0)
        recording["ops"].append(entry)
    recording["final"] = snapshot(core, vision, t0)
    return recording


def save_recording(recording, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(recording, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return path


def load_recording(path):
    with open(path, "r", encoding="utf-8") as fh:
        recording = json.load(fh)
    if recording.get("format") != FORMAT:
        raise ValueError("not a %s recording: %s" % (FORMAT, path))
    return recording


# ---------------------------------------------------------------------------
# replay / verify
# ---------------------------------------------------------------------------


def _diff_outcome(index, op, expected, actual):
    """Field-by-field diff of one op's outcome; a list of
    divergence dicts (empty when the outcomes are identical)."""
    divs = []
    keys = list(expected.keys()) + [k for k in actual.keys()
                                    if k not in expected]
    for key in keys:
        if expected.get(key) != actual.get(key):
            divs.append({"index": index,
                         "op": op.get("name") or op.get("kind"),
                         "field": key,
                         "expected": expected.get(key),
                         "actual": actual.get(key)})
    return divs


def replay(core, vision, recording, state_path=None):
    """Re-issue a recording's op stream from its starting state
    and verify every outcome. Returns a verdict dict:

      {"status": "pass" | "diverged" | "rejected_state_mismatch"
                 | "rejected_invalid_recording",
       "ops_checked": n, "divergences": [...], "final": snapshot}

    A state whose sha256 differs from the recording's is refused
    before a single frame runs -- a replay against the wrong
    state is a rejection, never a false pass. An op that cannot
    be executed (unknown intent, bad arguments) ends the replay
    as "diverged" with the error localised at its index."""
    verdict = {"status": None, "ops_checked": 0, "divergences": [],
               "final": None}
    if recording.get("format") != FORMAT or \
            recording.get("version") != VERSION:
        verdict["status"] = "rejected_invalid_recording"
        return verdict
    path = _resolve_state(recording, state_path)
    digest = sha256_file(path)
    if digest != recording["state"]["sha256"]:
        verdict["status"] = "rejected_state_mismatch"
        verdict["state_expected_sha256"] = recording["state"]["sha256"]
        verdict["state_actual_sha256"] = digest
        return verdict
    core.load_state(path)
    core.run_frames(recording.get("settle_frames", SETTLE_FRAMES))
    t0 = core.frame_count
    start = snapshot(core, vision, t0)
    if start != recording["start"]:
        verdict["divergences"].append(
            {"index": -1, "op": "__start__", "field": "snapshot",
             "expected": recording["start"], "actual": start})
    hands = Hands(core, vision=vision,
                  session_id=recording.get("session_id",
                                           DEFAULT_SESSION_ID))
    for entry in recording["ops"]:
        op = {"kind": entry.get("kind"), "name": entry.get("name"),
              "args": entry.get("args", {}),
              "buttons": entry.get("buttons", []),
              "frames": entry.get("frames", 0)}
        at = core.frame_count - t0
        if at != entry.get("at_frame"):
            verdict["divergences"].append(
                {"index": entry["index"], "op": op.get("name"),
                 "field": "at_frame", "expected": entry.get("at_frame"),
                 "actual": at})
        try:
            receipt = _run_op(hands, op)
        except Exception as exc:
            verdict["divergences"].append(
                {"index": entry["index"], "op": op.get("name"),
                 "field": "__execute__", "expected": "receipt",
                 "actual": "%s: %s" % (type(exc).__name__, exc)})
            verdict["status"] = "diverged"
            verdict["final"] = snapshot(core, vision, t0)
            return verdict
        actual = _outcome_of(op, receipt, core, vision, t0)
        verdict["divergences"].extend(
            _diff_outcome(entry["index"], op, entry["outcome"], actual))
        verdict["ops_checked"] += 1
    final = snapshot(core, vision, t0)
    verdict["final"] = final
    if final != recording["final"]:
        verdict["divergences"].append(
            {"index": len(recording["ops"]), "op": "__final__",
             "field": "snapshot", "expected": recording["final"],
             "actual": final})
    verdict["status"] = "pass" if not verdict["divergences"] \
        else "diverged"
    return verdict
