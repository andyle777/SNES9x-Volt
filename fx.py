#!/usr/bin/env python3
"""fx.py -- the SuperFX Lite Layer (VOLT's spatial-awareness
coprocessor), plus the legacy Tier 2 vector tracker it grew from.

Two engines live here, deliberately separate:

  VectorTracker (v1, RETAINED UNCHANGED)
    The original generalised FX layer: greedy nearest-neighbour
    association, per-UPDATE delta velocities, update-counted age
    and coast. Its semantics are its documented contract -- the
    audit probe build/audit_c4.py reads its vy as px/update and
    must keep reproducing 5.4 / 24.4 / 39.1. In SuperFX Lite it
    survives only as the ANONYMOUS pool (design section 4.4):
    geometric tracking for detections that carry no authoritative
    identity. Nothing about it changed in the FX-0..FX-5 build.

  SuperFXLite (IATT -- Identity-Anchored Temporal Tracking)
    Leia's design (leia-superfx-lite-design-2026-12-14.md), spec
    frozen in superfx-lite-spec.md, authorized by Andy 14 Dec 2026
    (perception freeze lifted for this subsystem only). Identity
    comes from authoritative game memory (player WRAM; the enemy
    table's slot + native ID), never from positional guessing.
    Time is the absolute emulated frame index; velocity is
    displacement / elapsed frames, labelled measured_average.
    Prediction is a separate field and never overwrites an
    observation. See the class docstring.

The shipped feed is vision_detections(): vision.enemies() plus
Samus's position from vision.report(), all in room coordinates,
now carrying the identity fields SuperFX Lite anchors on (additive
keys only -- v1 consumers read x/y and are unaffected).
scene_from_vision() wraps that feed in the scene envelope
(volt.superfx-lite.scene/1) stamped with the driver's frame
counter and world epoch.

Stdlib only, same as driver.py / vision.py.
"""

import math

CONF_START = 0.5
CONF_MATCH = 0.1
CONF_COAST = -0.2

SCENE_SCHEMA = "volt.superfx-lite.scene/1"
TRACKS_SCHEMA = "volt.superfx-lite.tracks/1"
PLAYER_ANCHOR = "player:samus"
ENEMY_SLOTS = 24   # vision.ENEMY_SLOTS: the WRAM enemy table size


def vision_detections(vision):
    """The shipped feed: enemies + Samus, in room coordinates.

    Enemy detections preserve the WRAM slot and native enemy ID
    (SuperFX Lite anchors identity on them; v1 discarded both).
    The player detection carries the reserved anchor. Keys are
    additive: the legacy VectorTracker reads only x/y."""
    dets = [{"kind": "enemy", "slot": e["slot"], "enemy_id": e["id"],
             "x": e["x"], "y": e["y"]} for e in vision.enemies()]
    r = vision.report()
    dets.append({"kind": "player", "anchor": PLAYER_ANCHOR,
                 "x": r["samus_x"], "y": r["samus_y"]})
    return dets


def scene_from_vision(vision, core):
    """Build a volt.superfx-lite.scene/1 envelope from live reads.

    The frame stamp is the driver's absolute emulated frame counter
    and the world epoch is the driver's load_state counter, so a
    checkpoint load reaches the layer as an epoch bump (spec
    section 3). vision.enemies() reads the full enemy table, so
    the snapshot is complete by construction."""
    r = vision.report()
    return {
        "schema": SCENE_SCHEMA,
        "world_epoch": getattr(core, "world_epoch", 1),
        "frame": core.frame_count,
        "room": r["room"],
        "complete_enemy_snapshot": True,
        "detections": vision_detections(vision),
    }


# ---------------------------------------------------------------------------
# Legacy v1 tracker -- retained unchanged (see module docstring).
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# SuperFX Lite -- IATT (design sections 4-9; spec: superfx-lite-spec.md)
# ---------------------------------------------------------------------------


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


class SuperFXLite:
    """Identity-Anchored Temporal Tracking.

    observe(scene) consumes one volt.superfx-lite.scene/1 envelope
    and returns a volt.superfx-lite.tracks/1 report. Validation
    happens before any mutation: a rejected scene changes nothing
    and says why. Deterministic: the same scene sequence always
    produces the same reports (no wall clock, no randomness).

    Lifecycle ownership (spec section 3): world_epoch arrives in
    the scene (the driver bumps it on load_state); room_epoch and
    per-slot generations are owned here.
    """

    def __init__(self, ema_alpha=0.5, prediction_horizon=120,
                 pos_uncertainty=0.5, vel_uncertainty=1.63,
                 accel_bound=0.0592):
        self.ema_alpha = float(ema_alpha)
        self.prediction_horizon = int(prediction_horizon)
        # Prediction-envelope parameters: empirically calibrated
        # 27 Dec 2026 against measured motion (moving-track q95 fit,
        # held-out coverage 0.88 -> 0.91 at half the mean radius of
        # the original 0.25 / 0.2 placeholders). Evidence:
        # superfx-envelope-calibration-report.md. pos_uncertainty
        # stayed at 0.5: it is the WRAM integer-position
        # quantization floor, and the fit held it there.
        self.pos_uncertainty = float(pos_uncertainty)
        self.vel_uncertainty = float(vel_uncertainty)
        self.accel_bound = float(accel_bound)
        self.world_epoch = 1
        self.room_epoch = 1
        self._room = None
        self._last_frame = None
        self._last_fingerprint = None
        self._tracks = {}   # anchor id -> track dict
        self._slots = {}    # slot -> {"enemy_id", "generation", "active"}
        self._anon = VectorTracker(ema_alpha=self.ema_alpha)
        self._anon_tracks = []

    # -- public API ---------------------------------------------------------

    def observe(self, scene):
        """Validate and apply one scene; return the tracks report."""
        problem = self._validate(scene)
        if problem is not None:
            reason, detail = problem
            return self._report(False, [{"reason": reason,
                                         "detail": detail}])

        world = scene.get("world_epoch", self.world_epoch)
        frame = scene["frame"]
        room = scene["room"]

        if world < self.world_epoch:
            return self._report(False, [{
                "reason": "stale_frame",
                "detail": "world_epoch %d is behind current epoch %d"
                          % (world, self.world_epoch)}])
        if world > self.world_epoch:
            self._reset_world(world)
        elif self._last_frame is not None:
            if frame == self._last_frame:
                if self._fingerprint(scene, world) \
                        == self._last_fingerprint:
                    return self._report(True, [], duplicate=True)
                return self._report(False, [{
                    "reason": "conflicting_duplicate",
                    "detail": "frame %d already accepted with "
                              "different content" % frame}])
            if frame < self._last_frame:
                return self._report(False, [{
                    "reason": "stale_frame",
                    "detail": "frame %d is behind last accepted "
                              "frame %d" % (frame, self._last_frame)}])

        if self._room is not None and room != self._room:
            self.room_epoch += 1
            self._tracks.clear()
            self._slots.clear()
        self._room = room

        self._apply(scene)
        self._last_frame = frame
        self._last_fingerprint = self._fingerprint(scene, world)
        return self._report(True, [])

    def predict(self, track_id, target_frame):
        """Prediction for one track at an absolute frame (design
        section 8.3). Never modifies observed history."""
        tr = self._tracks.get(track_id)
        if tr is None:
            raise KeyError("unknown track %r" % (track_id,))
        status, px, py, radius = self._prediction(tr, target_frame)
        return {"id": track_id, "target_frame": target_frame,
                "prediction_status": status, "predicted_x": px,
                "predicted_y": py, "prediction_radius": radius}

    # -- validation (before ANY mutation) ------------------------------------

    def _validate(self, scene):
        """Return (reason, detail) for the first problem, else None."""
        if not isinstance(scene, dict):
            return ("malformed", "scene is not a dict")
        if not _is_int(scene.get("frame")):
            return ("malformed", "frame missing or not an integer")
        world = scene.get("world_epoch", self.world_epoch)
        if not _is_int(world) or world < 1:
            return ("malformed", "world_epoch missing/invalid")
        if "room" not in scene:
            return ("malformed", "room missing")
        dets = scene.get("detections")
        if not isinstance(dets, list):
            return ("malformed", "detections missing or not a list")
        seen_player = False
        seen_slots = set()
        for d in dets:
            if not isinstance(d, dict):
                return ("malformed", "detection is not a dict")
            kind = d.get("kind")
            if kind not in ("player", "enemy", "anonymous"):
                return ("malformed", "unknown detection kind %r"
                        % (kind,))
            if not _is_num(d.get("x")) or not _is_num(d.get("y")):
                return ("malformed", "non-numeric or missing "
                        "coordinates in %s detection" % kind)
            if kind == "player":
                if seen_player:
                    return ("duplicate_anchor",
                            "two player detections in one scene")
                seen_player = True
                anchor = d.get("anchor", PLAYER_ANCHOR)
                if anchor != PLAYER_ANCHOR:
                    return ("malformed", "player anchor %r is not "
                            "the reserved %r" % (anchor, PLAYER_ANCHOR))
            elif kind == "enemy":
                slot = d.get("slot")
                if not _is_int(slot) or not 0 <= slot < ENEMY_SLOTS:
                    return ("malformed", "enemy slot missing or out "
                            "of range: %r" % (slot,))
                if not _is_int(d.get("enemy_id")):
                    return ("malformed", "enemy_id missing or not "
                            "an integer")
                if slot in seen_slots:
                    return ("duplicate_anchor",
                            "two detections for enemy slot %d" % slot)
                seen_slots.add(slot)
        return None

    @staticmethod
    def _fingerprint(scene, world):
        parts = []
        for d in scene["detections"]:
            if d["kind"] == "enemy":
                parts.append(("enemy", d["slot"], d["enemy_id"],
                              d["x"], d["y"]))
            elif d["kind"] == "player":
                parts.append(("player", d["x"], d["y"]))
            else:
                parts.append(("anonymous", d["x"], d["y"]))
        return (world, scene["frame"], scene["room"],
                bool(scene.get("complete_enemy_snapshot")),
                tuple(sorted(parts)))

    # -- state transitions -----------------------------------------------------

    def _reset_world(self, world):
        """A checkpoint load (epoch bump) invalidates ALL temporal
        histories, the anonymous pool included (spec sections 1/3)."""
        self.world_epoch = world
        self.room_epoch = 1
        self._room = None
        self._last_frame = None
        self._last_fingerprint = None
        self._tracks.clear()
        self._slots.clear()
        self._anon = VectorTracker(ema_alpha=self.ema_alpha)
        self._anon_tracks = []

    def _apply(self, scene):
        frame = scene["frame"]
        complete = bool(scene.get("complete_enemy_snapshot"))
        seen_slots = set()
        anon_dets = []
        for d in scene["detections"]:
            if d["kind"] == "player":
                tr = self._tracks.get(PLAYER_ANCHOR)
                if tr is None:
                    tr = self._new_track(PLAYER_ANCHOR, "player",
                                         None, None, None)
                self._step(tr, frame, d["x"], d["y"])
            elif d["kind"] == "enemy":
                seen_slots.add(d["slot"])
                tr = self._enemy_track(d["slot"], d["enemy_id"])
                self._step(tr, frame, d["x"], d["y"])
            else:
                anon_dets.append({"x": d["x"], "y": d["y"]})
        # slots not seen in this scene
        for slot, st in self._slots.items():
            if not st["active"] or slot in seen_slots:
                continue
            tr = self._tracks.get(self._enemy_id_str(slot,
                                                     st["generation"]))
            if complete:
                # confirmed inactive: retire the observed occupant
                if tr is not None:
                    del self._tracks[tr["id"]]
                st["active"] = False
            elif tr is not None:
                tr["position_status"] = "unobserved"
        # a scene with no player detection leaves the player track
        # unobserved (the shipped feed always includes her)
        p = self._tracks.get(PLAYER_ANCHOR)
        if p is not None and not any(d["kind"] == "player"
                                     for d in scene["detections"]):
            p["position_status"] = "unobserved"
        if anon_dets or self._anon_tracks:
            self._anon_tracks = self._anon.update(anon_dets)

    def _enemy_id_str(self, slot, generation):
        return "enemy:%d:%d:%d:%d" % (self.world_epoch, self.room_epoch,
                                      slot, generation)

    def _enemy_track(self, slot, enemy_id):
        """Resolve a slot's current track, applying the lifecycle
        table (design 4.3): reactivation and ID change both retire
        the old occupant and start a new generation."""
        st = self._slots.get(slot)
        if st is not None and st["active"] and st["enemy_id"] == enemy_id:
            return self._tracks[self._enemy_id_str(slot,
                                                   st["generation"])]
        generation = 1 if st is None else st["generation"] + 1
        if st is not None and st["active"]:
            # retired: the ID changed under an active slot
            self._tracks.pop(self._enemy_id_str(slot,
                                                st["generation"]), None)
        tid = self._enemy_id_str(slot, generation)
        tr = self._new_track(tid, "enemy", slot, generation, enemy_id)
        self._slots[slot] = {"enemy_id": enemy_id,
                             "generation": generation, "active": True}
        return tr

    def _new_track(self, tid, kind, slot, generation, enemy_id):
        tr = {"id": tid, "kind": kind, "slot": slot,
              "generation": generation, "enemy_id": enemy_id,
              "x": None, "y": None, "created_frame": None,
              "last_frame": None, "observations": 0,
              "vx": None, "vy": None, "fvx": None, "fvy": None,
              "velocity_status": "unknown", "last_dt": None,
              "discontinuous": False, "pred_invalid": False,
              "position_status": "observed"}
        self._tracks[tid] = tr
        return tr

    def _step(self, tr, frame, x, y):
        """Fold one observation into a track (design sections 5/6)."""
        x, y = float(x), float(y)
        if tr["observations"] == 0:
            tr["x"], tr["y"] = x, y
            tr["created_frame"] = frame
            tr["last_frame"] = frame
            tr["observations"] = 1
            tr["position_status"] = "observed"
            return
        dt = frame - tr["last_frame"]
        if dt <= 0:
            return   # unreachable post-validation; never fabricate
        mvx = (x - tr["x"]) / dt
        mvy = (y - tr["y"]) / dt
        tr["vx"], tr["vy"] = mvx, mvy
        tr["last_dt"] = dt
        if tr["fvx"] is None:
            # first measured velocity (or re-establishment after a
            # discontinuity withheld the filtered value): taken raw
            tr["fvx"], tr["fvy"] = mvx, mvy
            tr["velocity_status"] = "measured_average"
            tr["discontinuous"] = False
            tr["pred_invalid"] = False
        else:
            px = tr["x"] + tr["fvx"] * dt
            py = tr["y"] + tr["fvy"] * dt
            deviation = math.hypot(x - px, y - py)
            if deviation > self._envelope(dt):
                # motion discontinuity (design 6.3): identity and
                # the measured average stand; the filtered velocity
                # is withheld and prediction invalidated
                tr["fvx"] = tr["fvy"] = None
                tr["velocity_status"] = "discontinuous"
                tr["discontinuous"] = True
                tr["pred_invalid"] = True
            else:
                a = 1.0 - (1.0 - self.ema_alpha) ** dt
                tr["fvx"] = (1.0 - a) * tr["fvx"] + a * mvx
                tr["fvy"] = (1.0 - a) * tr["fvy"] + a * mvy
                tr["velocity_status"] = "measured_average"
                tr["discontinuous"] = False
        tr["x"], tr["y"] = x, y
        tr["last_frame"] = frame
        tr["observations"] += 1
        tr["position_status"] = "observed"

    # -- prediction (design section 8) -----------------------------------------

    def _envelope(self, h):
        return (self.pos_uncertainty + self.vel_uncertainty * h
                + 0.5 * self.accel_bound * h * h)

    def _prediction(self, tr, target_frame):
        """(status, predicted_x, predicted_y, radius) -- a pure
        read of the track; never mutates observed history."""
        h = target_frame - tr["last_frame"]
        if tr["pred_invalid"]:
            return ("invalidated", None, None, None)
        if tr["fvx"] is None:
            return ("motion_unknown", tr["x"], tr["y"], None)
        if h > self.prediction_horizon:
            return ("horizon_exceeded", None, None, None)
        return ("ok", tr["x"] + tr["fvx"] * h,
                tr["y"] + tr["fvy"] * h, self._envelope(h))

    # -- report (design sections 9/11) ------------------------------------------

    def _report(self, accepted, rejections, duplicate=False):
        frame = self._last_frame if self._last_frame is not None else 0
        tracks = [self._public_track(tr, frame)
                  for tr in self._ordered_tracks()]
        out = {"schema": TRACKS_SCHEMA, "frame": frame,
               "world_epoch": self.world_epoch,
               "room_epoch": self.room_epoch,
               "room": self._room_str(),
               "coordinate_space": "room_pixels",
               "velocity_units": "px_per_emulated_frame",
               "accepted": accepted, "rejections": rejections,
               "tracks": tracks,
               "relative": self._relative(tracks),
               "anonymous_tracks": list(self._anon_tracks)}
        if duplicate:
            out["duplicate"] = True
        return out

    def _ordered_tracks(self):
        p = self._tracks.get(PLAYER_ANCHOR)
        enemies = [tr for tid, tr in self._tracks.items()
                   if tid != PLAYER_ANCHOR]
        enemies.sort(key=lambda tr: (tr["slot"], tr["generation"]))
        return ([p] if p is not None else []) + enemies

    def _public_track(self, tr, frame):
        status, px, py, radius = self._prediction(tr, frame)
        return {
            "id": tr["id"], "kind": tr["kind"], "slot": tr["slot"],
            "generation": tr["generation"], "enemy_id": tr["enemy_id"],
            "identity_source": ("player_wram" if tr["kind"] == "player"
                                else "enemy_wram_slot"),
            "identity_status": ("authoritative" if tr["kind"] == "player"
                                else "slot_anchored"),
            "position_status": tr["position_status"],
            "x": tr["x"], "y": tr["y"],
            "vx": tr["vx"], "vy": tr["vy"],
            "filtered_vx": tr["fvx"], "filtered_vy": tr["fvy"],
            "velocity_status": tr["velocity_status"],
            "sample_interval_frames": tr["last_dt"],
            "age_frames": frame - tr["created_frame"],
            "frames_since_seen": frame - tr["last_frame"],
            "observations": tr["observations"],
            "discontinuous": tr["discontinuous"],
            "predicted_x": px, "predicted_y": py,
            "prediction_radius": radius,
            "prediction_status": status,
        }

    def _relative(self, tracks):
        """SFL-6 relative awareness, advisory only (design 9)."""
        p = next((t for t in tracks if t["kind"] == "player"), None)
        if p is None:
            return []
        out = []
        for t in tracks:
            if t["kind"] != "enemy":
                continue
            rx, ry = t["x"] - p["x"], t["y"] - p["y"]
            dist = math.hypot(rx, ry)
            evx = t["filtered_vx"] if t["filtered_vx"] is not None \
                else t["vx"]
            pvx = p["filtered_vx"] if p["filtered_vx"] is not None \
                else p["vx"]
            evy = t["filtered_vy"] if t["filtered_vy"] is not None \
                else t["vy"]
            pvy = p["filtered_vy"] if p["filtered_vy"] is not None \
                else p["vy"]
            rvx = rvy = closing = t_close = closest = None
            if None not in (evx, pvx, evy, pvy):
                rvx, rvy = evx - pvx, evy - pvy
                if dist > 0:
                    closing = -(rx * rvx + ry * rvy) / dist
                speed2 = rvx * rvx + rvy * rvy
                if speed2 > 0:
                    t_close = -(rx * rvx + ry * rvy) / speed2
                    t_close = max(0.0, min(float(
                        self.prediction_horizon), t_close))
                else:
                    t_close = 0.0
                closest = math.hypot(rx + rvx * t_close,
                                     ry + rvy * t_close)
            out.append({"enemy": t["id"], "rx": rx, "ry": ry,
                        "rvx": rvx, "rvy": rvy, "distance": dist,
                        "closing_speed": closing,
                        "t_closest_frames": t_close,
                        "closest_distance": closest})
        return out

    def _room_str(self):
        if isinstance(self._room, int):
            return "0x%04X" % self._room
        return self._room
