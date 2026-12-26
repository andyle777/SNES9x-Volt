#!/usr/bin/env python3
"""movement.py -- Movement Harness MH-1: the read-only physics profiler.

Built to the FROZEN MH-0 specification (movement-harness-spec.md),
tranche MH-1 only, authorized by Andy under the 27 Dec 2026 upgrade
programme. VERSION remains 0.5.

What this module is (spec section 1, the lightweight setup):

  (a) Telemetry channel -- the FIXED section 2 register set ONLY,
      sampled per emulated frame ONLY while an attempt is open.
      There is no standing observer: sampling outside an open
      attempt raises. Reads are read-only WRAM reads through the
      existing Vision surface (vision.Vision.u16/u8, plus the pose
      byte from report()["pose_raw"] for facing, exactly as the
      spec's section 2 resolution note prescribes). No new memory
      surface is invented and no register outside the section 2 set
      is read. (Facing $0A1C is not a new channel: it is byte 0 of
      vision.report()'s standing pose block.)
  (b) Physics profile loader for `volt.movement.profile/1`
      (spec section 3).
  (c) Discrete predictor (spec section 3.3): frame-by-frame
      simulation using the native step behaviour. Closed-form
      equations are used for screening only; the discrete
      simulation is authoritative.
  (d) Attempt-record writer appending section 5-schema JSON
      objects to a JSONL log.

What this module is NOT (spec sections 0 and 7):
  - No coaching gates (that is MH-3's successor tranche MH-4 in the
    spec ladder; not built here, not built at all without a tap).
  - No bounded assist -- excluded permanently (spec section 7).
  - movement.py issues NO inputs. It observes, predicts, records.
    Callers drive the emulator (driver.LibretroCore) themselves and
    call AttemptSession.sample() after each emulated frame.

Stdlib only. Cross-platform paths via os.path/pathlib.
"""

import json
import os

# ---------------------------------------------------------------------------
# Section 2 register set -- FROZEN. No register may be added here
# without a new authorization (spec section 2).
# ---------------------------------------------------------------------------

A_X = 0x0AF6          # X position
A_X_SUB = 0x0AF8      # X subposition
A_Y = 0x0AFA          # Y position
A_Y_SUB = 0x0AFC      # Y subposition
A_VY_FRAC = 0x0B2C    # native vertical speed, fraction word
A_VY_INT = 0x0B2E     # native vertical speed, integer word
A_VY_DIR = 0x0B36     # vertical direction byte (1 up, 2 down): the
                      # SIGN CONTEXT for the $0B2C/$0B2E pair only,
                      # exactly as the P01-P06 battery documents the
                      # pair's decode ("sign from $0B36 direction")
                      # and as hands._vy_up() already reads it. It
                      # carries no telemetry of its own and is not a
                      # section 2 register; section 2's row for the
                      # pair reads "sign from context -- decoded
                      # exactly as documented in the battery".
A_HMAG_INT = 0x0DBC   # combined horizontal magnitude, INTEGER word
A_HMAG_FRAC = 0x0DBE  # combined horizontal magnitude, fraction word
A_Y_RADIUS = 0x0B00   # vertical (Y) collision radius
A_MOVE_TYPE = 0x0A1F  # movement type
A_VCOLL = 0x0DC6      # vertical collision result
# Facing comes from pose byte $0A1C via vision.report()["pose_raw"]
# byte 0 -- vision.py's standing surface, not a new channel (spec 2).

SUBPIXEL_DENOMINATOR = 65536

# Pose bytes whose facing was observed in the Addendum 29 probe
# (horizontal-semantics-probe.md). Poses not in either set carry no
# facing claim: the decoder keeps its previous sign for them.
FACING_RIGHT_POSES = frozenset((0x01, 0x09, 0x19, 0x25, 0x26))
FACING_LEFT_POSES = frozenset((0x02, 0x0A, 0x1A, 0x8A, 0xA7))


# ---------------------------------------------------------------------------
# (a1) Pure decoders -- the section 2 decodings, unit-testable without
# an emulator.
# ---------------------------------------------------------------------------

def decode_position(int_word, sub_word):
    """Position + subposition -> float pixels (denominator 65536)."""
    return int_word + sub_word / float(SUBPIXEL_DENOMINATOR)


def decode_vertical_speed(frac_word, int_word, direction):
    """Native vertical speed -> signed px/frame (down positive).

    The pair genuinely is fraction/integer as documented (spec
    section 2), but it is a MAGNITUDE: the sign comes from context,
    namely the $0B36 direction byte (1 = up, 2 = down), exactly as
    the P01-P06 battery documents the decode and as hands._vy_up()
    implements it. Verified live (MH-1 probe, 9E9F hall standing
    jump): the press frame reads integer 0x0004 + fraction 0xE000
    = 4.875 with direction 1 (up) -> vy -4.875 px/frame; the series
    decays by exactly 7168 subpixels (0.109375) per frame.

    Wrap: on the one frame where the speed crosses zero at a
    natural apex, the pair wraps (integer word 0xFFFF, a small
    negative upward speed in signed 16.16 terms) while the
    direction byte still reads "up" (measured live: +0.0625 one
    frame, the wrapped pair the next, direction flips a frame
    later). Like hands._vy_up(), the wrap is decoded as the small
    signed value it is, not as a 65535 px/frame magnitude.
    """
    mag = int_word + frac_word / float(SUBPIXEL_DENOMINATOR)
    signed = mag if mag < 32768.0 else mag - 65536.0  # upward-positive
    if direction == 1:
        upward = signed
    elif direction == 2:
        upward = -signed if signed >= 0 else signed
    else:
        upward = 0.0 if mag == 0 else signed
    return -upward


def decode_horizontal_magnitude(int_word, frac_word):
    """Combined horizontal speed MAGNITUDE -> unsigned px/frame.

    Addendum 29 decoding: $0DBC is the INTEGER word and $0DBE the
    FRACTION word (denominator 65536) -- the reverse of the external
    table's order, and the reverse of the vertical pair's layout.
    The pair is unsigned; direction comes from facing (see
    HorizontalSignTracker)."""
    return int_word + frac_word / float(SUBPIXEL_DENOMINATOR)


def pose_facing(pose):
    """+1 (right), -1 (left), or None (pose carries no facing claim
    in the Addendum 29 observed set)."""
    if pose in FACING_RIGHT_POSES:
        return 1
    if pose in FACING_LEFT_POSES:
        return -1
    return None


class HorizontalSignTracker:
    """Stateful sign for the unsigned horizontal magnitude.

    Reversal rule (Addendum 29): after a reversal input the pose
    flips to the new facing immediately, but the sign keeps the old
    direction until the magnitude decays through zero; the sign
    adopts the new facing on the first frame after the magnitude
    reads 0. Spin-reversal trace is frame-exact under this rule.
    """

    def __init__(self):
        self.sign = 0            # -1, 0 (no motion yet), +1
        self._pending = None     # facing waiting for a zero crossing

    def update(self, magnitude, pose):
        facing = pose_facing(pose)
        if magnitude == 0:
            # Zero crossing: any pending reversal takes effect.
            if self._pending is not None:
                self.sign = self._pending
                self._pending = None
            elif self.sign == 0 and facing is not None:
                self.sign = facing
            signed = 0.0
        else:
            if self.sign == 0:
                self.sign = facing if facing is not None else 1
            elif facing is not None and facing != self.sign:
                # Reversal in progress: hold the old sign until the
                # magnitude decays through zero.
                self._pending = facing
            elif facing is not None:
                self._pending = None
            signed = self.sign * magnitude
        return signed


def expected_delta(magnitude, sign, transition_zero=False,
                   release_decel=False):
    """Ground-truth per-frame displacement predicted from the
    decoded magnitude, with the Addendum 29 named corrections:

      E1 -- on a movement-state transition frame where the
            magnitude reads 0, the position integrator carries an
            extra 1.0 px step in the direction of travel.
      E2 -- on every ground-deceleration frame after the direction
            input is released, delta = magnitude + 1.0 px in the
            direction of travel.
      E3 -- contact frames are NOT corrected here: position is
            clamped by geometry and the register is the truthful
            channel, so no delta prediction is made for them.

    `sign` is the travel direction (+1/-1) from
    HorizontalSignTracker. Returns float px.
    """
    if transition_zero and magnitude == 0:
        return sign * 1.0
    if release_decel:
        return sign * (magnitude + 1.0)
    return sign * magnitude


# ---------------------------------------------------------------------------
# (b) Physics profile loader -- volt.movement.profile/1 (spec section 3)
# ---------------------------------------------------------------------------

PROFILE_SCHEMA = "volt.movement.profile/1"
EVIDENCE_LEVELS = frozenset(
    ("local_measured", "external_reference", "fitted", "unmeasured"))

DEFAULT_PROFILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "movement-profile.json")


class ProfileError(ValueError):
    """The profile file does not validate against the schema."""


def validate_profile(data):
    """Validate a parsed profile dict; return it unchanged or raise
    ProfileError. Rules (spec section 3): schema string exact; every
    parameter carries an evidence level from the frozen set; an
    `unmeasured` parameter is JSON null, NEVER silently zero (and a
    measured parameter may not be null)."""
    if not isinstance(data, dict):
        raise ProfileError("profile is not a JSON object")
    if data.get("schema") != PROFILE_SCHEMA:
        raise ProfileError("schema is %r, expected %r"
                           % (data.get("schema"), PROFILE_SCHEMA))
    for key in ("rom_sha256", "core", "equipment_state",
                "calibration_revision"):
        if key not in data:
            raise ProfileError("profile is missing %r" % key)
    params = data.get("parameters")
    if not isinstance(params, dict) or not params:
        raise ProfileError("profile has no parameters object")
    for name, entry in params.items():
        if not isinstance(entry, dict) or "value" not in entry \
                or "evidence" not in entry:
            raise ProfileError(
                "parameter %r lacks value/evidence" % name)
        if entry["evidence"] not in EVIDENCE_LEVELS:
            raise ProfileError(
                "parameter %r has unknown evidence level %r"
                % (name, entry["evidence"]))
        if entry["evidence"] == "unmeasured" \
                and entry["value"] is not None:
            raise ProfileError(
                "parameter %r is unmeasured but has value %r "
                "(unmeasured must be null, never a number)"
                % (name, entry["value"]))
        if entry["evidence"] != "unmeasured" \
                and entry["value"] is None:
            raise ProfileError(
                "parameter %r is %s but its value is null"
                % (name, entry["evidence"]))
    return data


def load_profile(path=None):
    """Load and validate the physics profile (default:
    movement-profile.json beside this module)."""
    with open(path or DEFAULT_PROFILE_PATH, "r", encoding="utf-8") as fh:
        return validate_profile(json.load(fh))


def profile_value(profile, name):
    """A parameter's value (None when unmeasured). KeyError when the
    parameter is not in the profile at all -- an absent name is a
    caller bug, an unmeasured one is data."""
    return profile["parameters"][name]["value"]


# ---------------------------------------------------------------------------
# (a2) Telemetry channel + attempt session (spec sections 1.2 and 2)
# ---------------------------------------------------------------------------

class TelemetryChannel:
    """Read-only sampler over the section 2 register set, through a
    vision.Vision. Holds no state of its own and samples only when
    asked; the attempts-only discipline is enforced by
    AttemptSession, the only intended caller."""

    def __init__(self, vision):
        self.vision = vision

    def sample(self, frame_index):
        v = self.vision
        raw_pose = v.report()["pose_raw"]
        pose = bytes.fromhex(raw_pose)[0] if raw_pose else None
        x_int, x_sub = v.u16(A_X), v.u16(A_X_SUB)
        y_int, y_sub = v.u16(A_Y), v.u16(A_Y_SUB)
        vy_frac, vy_int = v.u16(A_VY_FRAC), v.u16(A_VY_INT)
        vy_dir = v.u8(A_VY_DIR)
        hm_int, hm_frac = v.u16(A_HMAG_INT), v.u16(A_HMAG_FRAC)
        return {
            "frame": frame_index,
            "raw": {
                "x": x_int, "x_sub": x_sub, "y": y_int, "y_sub": y_sub,
                "vy_frac": vy_frac, "vy_int": vy_int, "vy_dir": vy_dir,
                "hmag_int": hm_int, "hmag_frac": hm_frac,
                "pose": pose,
            },
            "x": decode_position(x_int, x_sub),
            "y": decode_position(y_int, y_sub),
            "vy": decode_vertical_speed(vy_frac, vy_int, vy_dir),
            "hmag": decode_horizontal_magnitude(hm_int, hm_frac),
            "y_radius": v.u16(A_Y_RADIUS),
            "movement_type": v.u8(A_MOVE_TYPE),
            "vcoll": v.u16(A_VCOLL),
            "pose": pose,
        }


class AttemptSession:
    """One attempt: the telemetry channel is open only between
    open() and close(). Sampling with no attempt open raises
    RuntimeError -- there is no standing observer (spec 1.2).

    Usage (the caller drives the emulator; movement.py never does):

        session = AttemptSession(channel, technique="standing_jump")
        with session.open():
            for each emulated frame the caller runs:
                session.sample()

    or explicit open()/close(). close() returns the attempt summary
    computed from the trace (see summarize_trace)."""

    def __init__(self, channel, technique="unspecified"):
        self.channel = channel
        self.technique = technique
        self.trace = []
        self._open = False
        self._signs = HorizontalSignTracker()
        self._frame0 = None

    # -- lifecycle -----------------------------------------------------

    def open(self):
        if self._open:
            raise RuntimeError("attempt already open")
        self._open = True
        self.trace = []
        self._signs = HorizontalSignTracker()
        self._frame0 = None
        return self

    def close(self):
        if not self._open:
            raise RuntimeError("no attempt is open")
        self._open = False
        return summarize_trace(self.trace)

    def __enter__(self):
        # Supports both `with session:` and `with session.open():`.
        return self if self._open else self.open()

    def __exit__(self, *exc):
        if self._open:
            self.close()
        return False

    @property
    def is_open(self):
        return self._open

    # -- sampling --------------------------------------------------------

    def sample(self):
        """Sample one emulated frame into the trace. Raises
        RuntimeError when no attempt is open (channel discipline)."""
        if not self._open:
            raise RuntimeError(
                "telemetry channel is closed: samples are taken only "
                "while an attempt is open (spec section 1.2)")
        core_frame = self.channel.vision.core.frame_count
        if self._frame0 is None:
            self._frame0 = core_frame
        row = self.channel.sample(core_frame - self._frame0)
        row["vx"] = self._signs.update(row["hmag"], row["pose"])
        self.trace.append(row)
        return row


def summarize_trace(trace):
    """Attempt summary from a sampled trace: launch vy (the most
    negative vy in the trace -- for a jump the launch frame carries
    it exactly, and gravity only decays it upward from there), rise
    from the first sample's Y to the minimum Y (subpixel floats),
    liftoff and apex frame indices relative to the trace start."""
    if not trace:
        return {"frames": 0, "launch_vy": None, "rise_px": None,
                "liftoff_frame": None, "apex_frame": None,
                "start_x": None, "start_y": None}
    start_y = trace[0]["y"]
    min_y = min(r["y"] for r in trace)
    apex_frame = next(r["frame"] for r in trace if r["y"] == min_y)
    liftoff_frame = None
    for r in trace:
        if r["y"] < start_y - 1e-9:
            liftoff_frame = r["frame"]
            break
    return {
        "frames": len(trace),
        "launch_vy": min(r["vy"] for r in trace),
        "rise_px": start_y - min_y,
        "liftoff_frame": liftoff_frame,
        "apex_frame": apex_frame,
        "start_x": trace[0]["x"],
        "start_y": start_y,
    }


# ---------------------------------------------------------------------------
# (c) Discrete predictor (spec section 3.3)
#
# Native step behaviour, as the battery observed it:
#   - vy is SET on the press frame to jump_launch_vy.
#   - First Y displacement at press+1 (moving) or press+2 (standing)
#     -- the P06 startup rule.
#   - On each displacement frame: y += vy, then vy += gravity
#     (exact 0.109375 px/frame^2 steps).
#   - Total jump cut: on the A-release frame upward velocity is
#     zeroed; no displacement happens on or after the release frame.
# This reproduces the battery exactly: 45 displacement frames of
# -4.875, -4.765625, ... sum to a 111.09375 px rise; apex at
# press+45 (moving) / press+46 (standing); the P03 standing release
# table (release at press+N leaves N-2 displacement frames).
# ---------------------------------------------------------------------------

def predict_jump(profile, moving=False, release_frame=None):
    """Discrete frame-by-frame jump simulation from the profile.

    moving: whether Samus is moving at the press (P06 startup rule).
    release_frame: frames after the press at which A is released
    (None = full hold). Returns a dict with the launch vy, rise,
    liftoff/apex frame offsets from the press frame, the per-frame
    (frame_offset, y_offset, vy) trace, and whether the rise ended
    naturally or by the cut.
    """
    gravity = profile_value(profile, "gravity_px_per_frame2")
    launch_vy = profile_value(profile, "jump_launch_vy_px_per_frame")
    if moving:
        startup = profile_value(
            profile, "jump_startup_liftoff_delay_moving_frames")
    else:
        startup = profile_value(
            profile, "jump_startup_liftoff_delay_standing_frames")
    vy = launch_vy
    y = 0.0
    trace = [(0, 0.0, vy)]
    frame = 0
    cut = False
    while True:
        frame += 1
        if release_frame is not None and frame >= release_frame:
            # Total cut: upward velocity zeroed on the release
            # frame; the apex is the frame before it.
            cut = vy < 0
            vy = 0.0
            trace.append((frame, y, vy))
            break
        if frame >= startup:
            y += vy
            vy += gravity
            trace.append((frame, y, vy))
            if vy >= 0:
                break
        else:
            trace.append((frame, y, vy))
        if frame > 10000:  # pragma: no cover - profile sanity guard
            raise ProfileError("predictor did not terminate")
    apex_frame, apex_y = min(trace, key=lambda row: row[1])[0], \
        min(row[1] for row in trace)
    return {
        "launch_vy": launch_vy,
        "rise_px": -apex_y,
        "liftoff_frame": startup,
        "apex_frame": apex_frame,
        "rise_cut": cut,
        "trace": trace,
    }


def closed_form_rise(launch_vy, gravity):
    """H = u^2 / 2g -- SCREENING ONLY (spec section 3.3). The
    discrete simulation in predict_jump is authoritative; this
    exists so a caller can cheaply screen a candidate before
    simulating it."""
    return (launch_vy * launch_vy) / (2.0 * gravity)


def predict_liftoff(profile, ground_speed, spin=True):
    """Liftoff conversion (P04/P06): press->liftoff displacement is
    ground speed + converted air speed, where the air speed is the
    air base plus dash carry only (the base ground component is
    replaced). Dash carry is the part of the ground speed above the
    walk cap, capped at the dash contribution cap -- for the
    measured plateaus this is exact (walk 2.75 -> carry 0; full run
    4.75 -> carry 2.0)."""
    walk_cap = profile_value(profile, "walk_cap_px_per_frame")
    dash_cap = profile_value(
        profile, "dash_contribution_cap_px_per_frame")
    if spin:
        air_base = profile_value(profile, "spin_air_base_px_per_frame")
    else:
        air_base = profile_value(
            profile, "normal_air_base_px_per_frame")
    carry = min(max(abs(ground_speed) - walk_cap, 0.0), dash_cap)
    air_speed = air_base + carry
    if ground_speed < 0:
        air_speed = -air_speed
    elif ground_speed == 0:
        # Standing: no direction of travel, so no air speed and no
        # press->liftoff displacement (P06: standing = 0 px).
        air_speed = 0.0
        carry = 0.0
    return {
        "ground_speed": ground_speed,
        "air_speed": air_speed,
        "dash_carry": carry if ground_speed >= 0 else -carry,
        "press_to_liftoff_displacement": ground_speed + air_speed,
    }


# ---------------------------------------------------------------------------
# (d) Attempt-record writer (spec section 5)
# ---------------------------------------------------------------------------

ATTEMPT_FIELDS = ("attempt_id", "technique", "profile_revision",
                  "predicted", "actual", "residual", "classification",
                  "suspected_causes", "correction_candidate",
                  "learning_status", "trace_reference")

LEARNING_STATES = frozenset(("hypothesis", "observed", "candidate",
                             "reproduced", "validated", "generalized",
                             "rejected"))


class AttemptRecordError(ValueError):
    """An attempt record does not match the frozen section 5 schema."""


def validate_attempt_record(record):
    """Check a record against the frozen section 5 field set; return
    it unchanged or raise AttemptRecordError. A height residual and
    a launch residual do not necessarily share a cause -- the schema
    keeps predicted / actual / residual as separate objects so
    classification can isolate the failing mechanism (spec 5)."""
    if not isinstance(record, dict):
        raise AttemptRecordError("attempt record is not an object")
    missing = [f for f in ATTEMPT_FIELDS if f not in record]
    if missing:
        raise AttemptRecordError(
            "attempt record is missing fields: %s" % ", ".join(missing))
    if record["learning_status"] not in LEARNING_STATES:
        raise AttemptRecordError(
            "learning_status %r is not a section 6 maturity state"
            % (record["learning_status"],))
    for key in ("predicted", "actual", "residual"):
        if not isinstance(record[key], dict):
            raise AttemptRecordError("%s must be an object" % key)
    if not isinstance(record["suspected_causes"], list):
        raise AttemptRecordError("suspected_causes must be a list")
    return record


def append_attempt(path, record):
    """Validate `record` and append it as one JSON line to the
    append-only attempt log at `path` (created if absent). Returns
    the record. Append-only: this function never rewrites the log."""
    validate_attempt_record(record)
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def read_attempts(path):
    """Read back a JSONL attempt log (one section 5 object per
    line), validating each line."""
    out = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(validate_attempt_record(json.loads(line)))
    return out
