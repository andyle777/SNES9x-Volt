# vision.py bare-filename capture fix — report

Workstream 3, SNES9x VOLT (VERSION stays 0.5). 27 Dec 2026.
Finding source: `iroh-scan-2026-12-25/REPORT.md` "Code-read pass" and
`logs/verification.md` Addendum 34: `annotated_capture`,
`annotated_capture_enemies` and `render_room` called
`os.makedirs(os.path.dirname(path), exist_ok=True)` unguarded; a caller
passing a bare filename (dirname `''`) raises `FileNotFoundError`.
Confirmed directly: the old line raises
`FileNotFoundError: [Errno 2] No such file or directory: ''`.

## The fix

One tiny module-level helper in `vision.py`, used at all three capture
call sites. Nothing else in `vision.py` changed.

```diff
--- a/vision.py
+++ b/vision.py
@@ -79,6 +79,15 @@
 ENEMY_RGB = (255, 255, 0)  # yellow marker
 
 
+def _ensure_parent_dir(path):
+    """Create path's parent directory if it has one. A bare filename
+    has dirname '' and needs no makedirs -- calling os.makedirs('')
+    raises FileNotFoundError."""
+    d = os.path.dirname(path)
+    if d:
+        os.makedirs(d, exist_ok=True)
+
+
 class Vision:
     def __init__(self, core):
         self.core = core
@@ -204,7 +213,7 @@
                         y - y0 < thick or y1 - 1 - y < thick:
                     o = (y * out_w + x) * 3
                     out[o:o + 3] = bytes(SAMUS_RGB)
-        os.makedirs(os.path.dirname(path), exist_ok=True)
+        _ensure_parent_dir(path)
         return write_png(path, out_w, out_h, bytes(out))
 
     def annotated_capture_enemies(self, path, scale=3):
@@ -244,7 +253,7 @@
         for e in self.enemies():
             if e["on_screen"]:
                 box(e["screen_x"], e["screen_y"], 14, 14, ENEMY_RGB)
-        os.makedirs(os.path.dirname(path), exist_ok=True)
+        _ensure_parent_dir(path)
         return write_png(path, out_w, out_h, bytes(out))
 
     def tile_type(self, tx, ty, room_width_tiles):
@@ -274,7 +283,7 @@
                         px // 4 <= dy < px - px // 4
                     out[o:o + 3] = bytes((255, 255, 255) if core_px
                                          else SAMUS_RGB)
-        os.makedirs(os.path.dirname(path), exist_ok=True)
+        _ensure_parent_dir(path)
         return write_png(path, wt * px, ht * px, bytes(out))
 
     # -- event-triggered capture during movement ------------------------------
```

Diff completeness proof: the pre-edit `vision.py` was reconstructed by
reversing exactly these edits, and its sha256 came out
`9d1cf65950086c36833a5ab98a5a84679313325a9e2bbe19bf1f6db173f25e68`,
identical to the sha256 measured before editing — so the diff above is
the whole change, byte for byte. Post-edit `vision.py` sha256:
`ae0b0082ca8cad9268420971f04d86fb80b6c3fa858d446fa7db5b7401122ebe`.
Grep after edit: zero remaining `os.makedirs(os.path.dirname(path)`
occurrences; `_ensure_parent_dir(path)` at the three capture sites
(lines 216, 256, 286).

## Frozen-code verification

- ChangeGate untouched. Grep output (post-edit):
  `384:    def __init__(self, threshold=1.0, stuck_after=30):`
  Defaults still read threshold 1.0 / stuck_after 30. (Also independently
  asserted by test_superfx_lite's SFL-T28 check, which passed.)
- `framepair.py` never opened for editing. sha256 before and after,
  identical:
  `01aa2176c54ae71d8c734d1681b6de2798a2716591f3370db63b7067d8f80de3`

## New test: test_vision_capture_paths.py — 4/4

Run inside a temp cwd (all writes there; temp dir removed afterwards;
repo dir verified clean of stray files). Checkpoint loaded, never saved.

```
CHECK annotated_capture bare filename        PASS  wrote bare_capture.png in temp cwd
CHECK annotated_capture_enemies bare filename PASS  wrote bare_enemies.png in temp cwd
CHECK render_room bare filename              PASS  wrote bare_room.png in temp cwd
CHECK annotated_capture directory path       PASS  created sub/ and wrote dir_cap.png
RESULT 4/4
```

`render_room` was callable directly in the harness the same way
(`render_room("bare_room.png", 1, 1)`), so all three guarded sites are
covered by a live bare-filename call, plus the directory-bearing
no-regression check (including creation of a new subdirectory).

## Full regression vs baseline

| Suite | Baseline | This run |
|---|---|---|
| verify_fork | 6 | 6/6 PASS |
| test_t1_hardening | 14 | 14/14 PASS |
| test_t2_motor | 13 | 13/13 PASS |
| test_t3_motor | 17 | **18/18 PASS** (concurrent workstream's spin_jump check — expected, noted in the brief) |
| test_t4_doors | 14 | 14/14 PASS |
| test_t4_door | 18 | 18/18 PASS |
| test_t5_replay | 12 | 12/12 PASS |
| test_t6_morph | 18 | 18/18 PASS |
| test_superfx_lite | 32 | **31/32** — see below |
| test_framepair | 4 | 4/4 PASS |
| test_vision_capture_paths (new) | — | 4/4 PASS |

### test_superfx_lite 31/32 — the one miss, stated plainly

The only failing check is `LIVE-BENCH cpu/memory/payload`, a wall-clock
performance gate: it requires `fx.SuperFXLite.observe()` over 2000
synthetic scenes to average **< 1000.0 µs/scene**; it measured
2696.4 µs/scene on the first run and 2718.8 µs/scene on a re-run.
Evidence it is machine contention, not this change:

- The bench exercises `fx.py` only (synthetic detection dicts); it never
  calls any vision.py capture path, and this fix touches nothing but the
  three makedirs call sites in vision.py.
- `uptime` during the re-run: **load average 44.98 / 27.33 / 20.51** on a
  1.5-shared-CPU cell, with the other programme workstreams running
  concurrently.
- All 31 functional checks pass, including SFL-T27 (protected checkpoint
  hashes) and SFL-T28 (ChangeGate frozen at 1.0/30).
- The memory/payload halves of the same check were in bounds
  (tracemalloc peak 18.9 KiB, payload 6839 bytes, 9 live tracks ≤ 25);
  only the CPU-time bound failed.

Recommend a single re-run of test_superfx_lite on a quiet machine to
confirm 32/32; nothing in this workstream's diff can move that number.

## Checkpoints (load-only; no states saved)

sha256 before == after for all four, matching the brief's prefixes:

- `volt_past_9e9f.state` — `c77d25768630ac75a8fdbcc6c987751fbb6c04c4ed2e261b3734c4c99e858c17`
- `volt_missiles_clean.state` — `832df8dd5c950d61a411656e51f1e487a2884a9d97e4a16f080070011d17f3c2`
- `volt_9f11_onplatform_clean.state` — `29eb8c3d812febff6f094171534e3272344147b94b3519983c3ddea57daf76df`
- `volt_9f64_entry.state` — `77c532249e2aaa6a86c489f794d2705c1b1ea653236f50a713500561527a82d9`

## Platform audit (Windows laptop / Android phone contracts)

- `os.path.dirname` semantics are identical on Windows: a bare filename
  yields `''` on both POSIX and Windows (`ntpath.dirname('bare.png') == ''`),
  and a non-empty result is passed to `os.makedirs(..., exist_ok=True)`
  exactly as before. No behaviour change for any directory-bearing path
  on either platform.
- No POSIX-only assumptions introduced: no path-separator literals, no
  shelling out, stdlib `os.path` only — same as the surrounding code.
- The phone contract is untouched: nothing in the driver/hands stdout or
  state paths changed; the fix is confined to vision.py's PNG capture
  helpers, which are not part of the Android serve contract.
- Not run on actual Windows/Android hardware from this VM (Linux only);
  the audit above is by code inspection, per the cross-device patch rule.

## Discipline

No states saved. `logs/verification.md` not written. Nothing pushed.
VERSION remains 0.5.
