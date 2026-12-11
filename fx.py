#!/usr/bin/env python3
"""fx.py -- Tier 2 vector tracker: the generalised FX layer, v1.

Andy's design (FORK.md, 11 Dec 2026): adapt the Super FX coprocessor
pattern -- a small side layer beside the main path, keeping a vector
map of the scene -- to ordinary games. This v1 is deliberately
trivial: greedy nearest-neighbour association, per-frame delta
velocities, no Kalman filter, no ML.

Input per frame is a detection list: dicts with at least {"x", "y"}
in a consistent coordinate space (room pixels as shipped). The
shipped feed is vision_detections(): vision.enemies() plus Samus's
position from vision.report(), all in room coordinates.

Tracking rules:
  * Association: every (track, detection) pair within max_disp is a
    candidate; candidates are taken greedily, nearest first, each
    track and each detection used at most once.
  * Velocity: the per-frame position delta, EMA-smoothed
    (v = alpha*delta + (1-alpha)*v). A track's first delta is taken
    raw (it has no history to smooth against).
  * Coasting: a track with no detection keeps its last position and
    velocity for up to max_coast frames, then dies.
  * Confidence: starts at 0.5 on creation, +0.1 per matched frame
    (cap 1.0), -0.2 per coasted frame (floor 0.0).
  * Age: frames since the track was created (1 on its first frame).

Output per frame: a list of {"id", "x", "y", "vx", "vy", "age",
"confidence"} -- a vector observation to sit alongside the pixels.

Stdlib only, same as driver.py / vision.py.
"""

import math

CONF_START = 0.5
CONF_MATCH = 0.1
CONF_COAST = -0.2


def vision_detections(vision):
    """The shipped feed: enemies + Samus, in room coordinates."""
    dets = [{"x": e["x"], "y": e["y"]} for e in vision.enemies()]
    r = vision.report()
    dets.append({"x": r["samus_x"], "y": r["samus_y"]})
    return dets


class VectorTracker:
    def __init__(self, max_disp=64.0, max_coast=5, ema_alpha=0.5):
        self.max_disp = float(max_disp)
        self.max_coast = int(max_coast)
        self.ema_alpha = float(ema_alpha)
        self._tracks = {}   # id -> track dict (superset of the output)
        self._next_id = 1

    def update(self, detections):
        """Advance one frame on `detections`; return the track list."""
        dets = [(float(d["x"]), float(d["y"])) for d in detections]

        # greedy nearest-neighbour association, gated by max_disp
        cands = []
        for tid, tr in self._tracks.items():
            for di, (dx, dy) in enumerate(dets):
                dist = math.hypot(dx - tr["x"], dy - tr["y"])
                if dist <= self.max_disp:
                    cands.append((dist, tid, di))
        cands.sort()
        matched_t, matched_d = set(), set()
        pairs = []
        for dist, tid, di in cands:
            if tid in matched_t or di in matched_d:
                continue
            matched_t.add(tid)
            matched_d.add(di)
            pairs.append((tid, di))

        # matched tracks: move, smooth velocity, gain confidence
        for tid, di in pairs:
            tr = self._tracks[tid]
            dx, dy = dets[di]
            ddx, ddy = dx - tr["x"], dy - tr["y"]
            if tr["seen"] == 1:
                tr["vx"], tr["vy"] = ddx, ddy
            else:
                a = self.ema_alpha
                tr["vx"] = a * ddx + (1.0 - a) * tr["vx"]
                tr["vy"] = a * ddy + (1.0 - a) * tr["vy"]
            tr["x"], tr["y"] = dx, dy
            tr["seen"] += 1
            tr["missed"] = 0
            tr["age"] += 1
            tr["confidence"] = min(1.0, tr["confidence"] + CONF_MATCH)

        # unmatched tracks: coast, then die
        for tid in list(self._tracks):
            if tid in matched_t:
                continue
            tr = self._tracks[tid]
            tr["missed"] += 1
            tr["age"] += 1
            tr["confidence"] = max(0.0, tr["confidence"] + CONF_COAST)
            if tr["missed"] > self.max_coast:
                del self._tracks[tid]

        # unmatched detections: new tracks
        for di, (dx, dy) in enumerate(dets):
            if di in matched_d:
                continue
            tid = self._next_id
            self._next_id += 1
            self._tracks[tid] = {
                "id": tid, "x": dx, "y": dy, "vx": 0.0, "vy": 0.0,
                "age": 1, "seen": 1, "missed": 0,
                "confidence": CONF_START,
            }

        return [self._public(tr) for tr in
                sorted(self._tracks.values(), key=lambda t: t["id"])]

    @staticmethod
    def _public(tr):
        return {
            "id": tr["id"],
            "x": tr["x"],
            "y": tr["y"],
            "vx": tr["vx"],
            "vy": tr["vy"],
            "age": tr["age"],
            "confidence": tr["confidence"],
        }
