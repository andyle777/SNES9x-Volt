# run4_lib.py -- bank dash-spin campaign helpers (27 Dec 2026).
# Exec'd into the run4 server namespace. Expects run2_lib/run3_lib
# already loaded (creep_to, statue_hop, east_statue_hop, pos, trace...).
import json as _json

ATTEMPT_LOG = "/home/hatch/workspace/emulation/build/run4_attempts.jsonl"
_attempt_n = [0]


def _rec(frames_btns, total, tag):
    """Run `total` frames; frames_btns(i, x, y, pose, mv) -> btn set.
    Records per-frame telemetry; returns summary dict."""
    rows = []
    prev_x = None
    for i in range(total):
        x, y = pos()
        pose = v.u8(0x0A1C)
        mv = v.u8(0x0A1F)
        b = frames_btns(i, x, y, pose, mv)
        core.run_frames(1, {0: set(b)})
        x2, y2 = pos()
        dx = x2 - x if prev_x is None else x2 - prev_x
        rows.append({"i": i, "x": x2, "y": y2,
                     "pose": hex(v.u8(0x0A1C)), "mv": hex(v.u8(0x0A1F)),
                     "yrad": v.u16(0x0B00), "dx": dx})
        prev_x = x2
    return rows


def _summarize(tag, rows, press_i, start):
    air = [r for r in rows if r["yrad"] in (12, 19, 10)]
    apex = min(rows, key=lambda r: r["y"]) if rows else None
    spin_frames = [r for r in rows if r["pose"] in ("0x19", "0x1a")]
    pin = next((r for r in rows if r["x"] <= 1046 and r["y"] < 690), None)
    crossed = any(r["x"] < 1024 and r["y"] <= 566 for r in rows)
    landed_mass = any(r["x"] < 1024 and r["y"] == 555 for r in rows)
    s = {"tag": tag, "start": start,
         "press_i": press_i,
         "entry_dx": rows[press_i - 1]["dx"] if press_i and press_i >= 1 else None,
         "apex_y": apex["y"] if apex else None,
         "apex_x": apex["x"] if apex else None,
         "apex_i": apex["i"] if apex else None,
         "first_spin_pose": spin_frames[0]["pose"] if spin_frames else None,
         "spin_yrad_min": min((r["yrad"] for r in spin_frames), default=None),
         "pin": ({"i": pin["i"], "x": pin["x"], "y": pin["y"]} if pin else None),
         "crossed_plane_low": crossed, "landed_mass": landed_mass,
         "min_x": min((r["x"] for r in rows), default=None),
         "end": rows[-1] if rows else None}
    _attempt_n[0] += 1
    s["n"] = _attempt_n[0]
    with open(ATTEMPT_LOG, "a") as f:
        f.write(_json.dumps({"summary": s, "rows": rows}) + "\n")
    print("ATTEMPT", _json.dumps(s))
    return s


def to_east_head():
    """From statue-base block (~1144,683): east_statue_hop to the east
    statue head (1168,667). Returns pos."""
    p = east_statue_hop()
    return p


def to_west_head():
    """From east head (667): statue-to-statue hop west. Returns pos."""
    return statue_hop(cut_frame=10, start_y=667, top_y=667)


def restage_west_head(max_tries=6):
    """From wherever in the pocket area: get to the west statue head
    (centre y 667, x 1064..1080). Strategy depends on current pos."""
    for t in range(max_tries):
        x, y = pos()
        if y == 667 and 1060 <= x <= 1084:
            print("RESTAGE ok", (x, y))
            return (x, y)
        if y == 667 and x > 1084:  # east head
            to_west_head()
        elif y == 683 and x >= 1130:  # block
            to_east_head()
        elif y == 683 and x < 1130:  # step: hop east onto block first
            intent("jump_arc", direction="RIGHT", target_x=1144)
        elif y == 699:  # pocket floor: jump onto block
            intent("jump_arc", direction="RIGHT", target_x=1144)
        elif y == 651:  # post: drop east to floor
            hold({RIGHT}, 12)
            idle(30)
        else:
            idle(20)
    print("RESTAGE end", pos())
    return pos()


def att_dash_head(dash_frames=7, total=170):
    """Variant A: cross_dash with full telemetry, from west head."""
    idle(3)
    start = pos()
    for i in range(dash_frames):
        core.run_frames(1, {0: {LEFT, B}})
    press_i = dash_frames
    rows = _rec(lambda i, x, y, p, m: {LEFT, A}, total, "dash_head")
    # prepend dash-phase rows are not recorded; entry_dx from frame 0 dx
    return _summarize("dash_head_df%d" % dash_frames, rows, 1, start)


def att_walk_head(walk_frames=8, total=170):
    """Variant B: walk-entry spin from the head's east edge."""
    idle(3)
    start = pos()
    creep_to(1079)
    start = pos()
    for i in range(walk_frames):
        core.run_frames(1, {0: {LEFT}})
    rows = _rec(lambda i, x, y, p, m: {LEFT, A}, total, "walk_head")
    return _summarize("walk_head_wf%d" % walk_frames, rows, 1, start)


def att_floor_dash_head(total=300):
    """Variant C: dash build on the pocket floor / east floor, spin
    jump over the step, LAND on the west head still holding LEFT+B,
    and press A on the first grounded head frame -> face spin.
    Start: pocket floor east (creep to ~1096 first by caller) or
    further east. State machine per frame."""
    idle(3)
    start = pos()
    phase = ["dash"]
    press2 = [None]
    rows = []

    def btns(i, x, y, pose, mv):
        if phase[0] == "dash":
            if x <= 1108:  # just east of the step: jump
                phase[0] = "air1"
                return {LEFT, B, A}
            return {LEFT, B}
        if phase[0] == "air1":
            if y == 667 and mv == 0:  # grounded on a head
                phase[0] = "press2"
                press2[0] = i
                return {LEFT, A}
            if y == 699 and mv == 0:  # missed head, landed floor
                phase[0] = "dead"
                return set()
            return {LEFT, B, A}
        if phase[0] == "press2":
            return {LEFT, A}
        return set()

    rows = _rec(btns, total, "floor_dash_head")
    s = _summarize("floor_dash_head", rows, press2[0], start)
    print("  phase_end", phase[0], "press2_i", press2[0])
    return s


def att_easthead_dash(dash_frames=38, total=260):
    """Variant D: from the gate-mass top (619) build a west dash,
    drop/hop the statue chain at speed, press A on first grounded
    head frame (either head), ride to the fixture.
    Caller stages Samus on the mass top first."""
    idle(3)
    start = pos()
    phase = ["dash"]
    press = [None]

    def btns(i, x, y, pose, mv):
        if phase[0] == "dash":
            if x <= 1185:  # near mass west edge: keep dashing off
                phase[0] = "fall"
            return {LEFT, B}
        if phase[0] == "fall":
            if y == 667 and mv == 0:
                phase[0] = "press"
                press[0] = i
                return {LEFT, A}
            if y >= 699 and mv == 0:
                phase[0] = "dead"
                return set()
            return {LEFT, B}
        if phase[0] == "press":
            return {LEFT, A}
        return set()

    rows = _rec(btns, total, "easthead_dash")
    s = _summarize("mass_dash_drop", rows, press[0], start)
    print("  phase_end", phase[0], "press_i", press[0])
    return s


def att_control(dash_frames=7, total=120):
    """Open-air control: dash west then full-hold spin, traced."""
    idle(3)
    start = pos()
    for i in range(dash_frames):
        core.run_frames(1, {0: {LEFT, B}})
    rows = _rec(lambda i, x, y, p, m: {LEFT, A}, total, "control")
    return _summarize("control_df%d" % dash_frames, rows, 1, start)


def att_walkspin_control(walk_frames=8, total=120):
    idle(3)
    start = pos()
    for i in range(walk_frames):
        core.run_frames(1, {0: {LEFT}})
    rows = _rec(lambda i, x, y, p, m: {LEFT, A}, total, "controlw")
    return _summarize("control_walk_wf%d" % walk_frames, rows, 1, start)


def att_dash_head_b(dash_frames=7, total=170):
    """Variant A2: dash entry, B KEPT HELD through the rise."""
    idle(3)
    start = pos()
    for i in range(dash_frames):
        core.run_frames(1, {0: {LEFT, B}})
    rows = _rec(lambda i, x, y, p, m: {LEFT, B, A}, total, "dash_head_b")
    return _summarize("dash_head_b_df%d" % dash_frames, rows, 1, start)


def att_hop_head_spin(total=260):
    """Variant C2: from the STEP (1089,683): normal hop west (A+LEFT
    from standstill = normal form), A cut at 10f, keep LEFT; on the
    first grounded frame on a head (y==667) press A fresh (she is
    moving at landing speed -> true spin) and hold LEFT+A."""
    idle(3)
    start = pos()
    phase = ["hop"]
    press2 = [None]
    hop_press = [0]

    def btns(i, x, y, pose, mv):
        if phase[0] == "hop":
            if i < 10:
                return {LEFT, A}
            phase[0] = "drift"
            return {LEFT}
        if phase[0] == "drift":
            if y == 667 and mv == 0:
                phase[0] = "spin"
                press2[0] = i
                return {LEFT, A}
            if y == 699 and mv == 0:
                phase[0] = "dead"
                return set()
            return {LEFT}
        if phase[0] == "spin":
            return {LEFT, A}
        return set()

    rows = _rec(btns, total, "hop_head_spin")
    s = _summarize("hop_head_spin", rows, press2[0], start)
    print("  phase_end", phase[0], "press2_i", press2[0])
    return s


def att_walk_head2(move_frames=6, total=170):
    """Variant B2: from head east edge, walk west; count only frames
    with dx<0 as moving frames; press A after `move_frames` of them."""
    idle(3)
    creep_to(1079)
    start = pos()
    moved = 0
    prev_x = start[0]
    press = [None]
    state = ["walk"]

    def btns(i, x, y, pose, mv):
        return {LEFT} if state[0] == "walk" else {LEFT, A}

    rows = []
    i = 0
    while i < total:
        x, y = pos()
        if state[0] == "walk":
            core.run_frames(1, {0: {LEFT}})
            x2, y2 = pos()
            if x2 < x:
                moved += 1
            rows.append({"i": i, "x": x2, "y": y2,
                         "pose": hex(v.u8(0x0A1C)), "mv": hex(v.u8(0x0A1F)),
                         "yrad": v.u16(0x0B00), "dx": x2 - x})
            if moved >= move_frames:
                state[0] = "spin"
                press[0] = i + 1
            if y > 690:  # fell off the head
                break
        else:
            core.run_frames(1, {0: {LEFT, A}})
            x2, y2 = pos()
            rows.append({"i": i, "x": x2, "y": y2,
                         "pose": hex(v.u8(0x0A1C)), "mv": hex(v.u8(0x0A1F)),
                         "yrad": v.u16(0x0B00), "dx": x2 - (rows[-1]["x"] if rows else x)})
        i += 1
    idle(20)
    return _summarize("walk_head2_mf%d" % move_frames, rows, press[0], start)


def att_post_head_spin(total=240):
    """Variant C3: from the POST (1112,651): walk west off the post,
    fall 16px onto the west head WITHOUT jumping (walk-off preserves
    ground speed), keep LEFT held, and press A on the 2nd grounded
    head frame -> walk-speed spin entry from the head."""
    idle(3)
    start = pos()
    phase = ["run"]
    press = [None]
    grounded_frames = [0]

    def btns(i, x, y, pose, mv):
        if phase[0] == "run":
            if y == 667 and mv == 0:
                grounded_frames[0] += 1
                if grounded_frames[0] >= 2:
                    phase[0] = "spin"
                    press[0] = i
                    return {LEFT, A}
                return {LEFT}
            if y == 699 and mv == 0:
                phase[0] = "dead"
                return set()
            return {LEFT}
        if phase[0] == "spin":
            return {LEFT, A}
        return set()

    rows = _rec(btns, total, "post_head_spin")
    s = _summarize("post_head_spin", rows, press[0], start)
    print("  phase_end", phase[0], "press_i", press[0])
    return s


def att_post_push(total=200):
    """Variant E: from the POST, standstill {LEFT,A} pressed together
    (normal form per entry law), both held the whole arc. Drift west,
    face-pin ride or overflight, land where she lands."""
    idle(3)
    start = pos()
    rows = _rec(lambda i, x, y, p, m: {LEFT, A}, total, "post_push")
    s = _summarize("post_push", rows, 1, start)
    return s


def att_post_drift(left_from=8, total=200):
    """Variant E2: from the POST, A held from standstill, LEFT phased
    in at left_from, both held through the arc."""
    idle(3)
    start = pos()

    def btns(i, x, y, p, m):
        return {A} if i < left_from else {LEFT, A}

    rows = _rec(btns, total, "post_drift")
    return _summarize("post_drift_lf%d" % left_from, rows, 1, start)


def att_walk_head3(move_frames=6, total=170):
    """Variant B3: walk west from CURRENT head position (no creep);
    press A after `move_frames` frames with dx<0."""
    idle(3)
    start = pos()
    moved = 0
    press = [None]
    rows = []
    state = ["walk"]
    i = 0
    while i < total:
        x, y = pos()
        if state[0] == "walk":
            core.run_frames(1, {0: {LEFT}})
            x2, y2 = pos()
            if x2 < x:
                moved += 1
            rows.append({"i": i, "x": x2, "y": y2,
                         "pose": hex(v.u8(0x0A1C)), "mv": hex(v.u8(0x0A1F)),
                         "yrad": v.u16(0x0B00), "dx": x2 - x})
            if moved >= move_frames:
                state[0] = "spin"
                press[0] = i + 1
            elif y2 > 675:
                state[0] = "fell"
        elif state[0] == "spin":
            core.run_frames(1, {0: {LEFT, A}})
            x2, y2 = pos()
            rows.append({"i": i, "x": x2, "y": y2,
                         "pose": hex(v.u8(0x0A1C)), "mv": hex(v.u8(0x0A1F)),
                         "yrad": v.u16(0x0B00),
                         "dx": x2 - rows[-1]["x"]})
        else:
            break
        i += 1
    idle(20)
    s = _summarize("walk_head3_mf%d" % move_frames, rows, press[0], start)
    print("  state_end", state[0], "press_i", press[0], "moved", moved)
    return s
