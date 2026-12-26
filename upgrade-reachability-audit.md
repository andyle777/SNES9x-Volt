# SNES9x VOLT — Upgrade Reachability Audit (Crateria / Brinstar / early Norfair)

**Workstream 5 — research only. No play, no emulator sessions were run for this document.**

**Date / basis:** Prepared from the standing record as of Addendum 33 (18 Dec 2026).
**Sources:**
- Rick Durrett, *SUPER METROID WALKTHROUGH* — `research/super-metroid-walkthrough.txt` (cited as "Durrett §N"; § numbers are Durrett's Part III walkthrough sections, which match his Part I outline).
- bover_87, *Super Metroid — Guide and Walkthrough* (GameFAQs v1.1, 2015), excerpts as quoted in `research/bombs-route-plan.md` (cited as "bover_87").
- Our telemetry: `logs/verification.md` Addenda 31–33 (measured map, bank verdicts). **Telemetry governs wherever it and a walkthrough disagree** (see §5).
- Equipment state: `movement-harness-spec.md` §3 — physics profile seeded conditional on **Morph Ball + Missiles only** (no Hi-Jump Boots, no Speed Booster); jump constants (rise 111.094 px, full hold) are invalid in any other equipment state until re-measured.

**Verdict classes (exactly three, used throughout):**
- **REACHABLE NOW** — from an existing checkpoint with current kit; checkpoint and route named.
- **REACHABLE AFTER THE BANK** — the 9E9F bank crossing is the *only* blocker.
- **GATED** — behind a named item/boss that is itself downstream; the chain is named.

---

## 0. Current position — kit, checkpoints, measured frontier

### 0.1 Current kit

| Item | State |
|---|---|
| Power Suit / beam | Plain beam, 20 damage per shot (bover_87 reference: a Missile is 100, "1/5 the power" inverse). No Charge, no Spazer, no Ice/Wave/Plasma. |
| Morph Ball | **Held.** |
| Missiles | **Capacity only: 5** (one Missile Tank, A107). Rack varies by checkpoint (see below). Red Doors cost **5 missiles** — one full rack, exactly (bover_87 World Objects; our T4 record: `MISSILE_DOOR_COST = 5`; Addendum 31 spent M 5 → 0 on the 9F11 pink door). |
| Bombs / Power Bombs | Not held. |
| Super Missiles | Not held (no capacity). Green Doors (Super Missile only, bover_87) are therefore sealed. |
| Suits / boots / misc | No Varia, no Hi-Jump Boots, no Speed Booster, no Grapple, no X-Ray. |
| Energy | **99/99 — no Energy Tank held.** Every hit is at no-suit damage values until Varia. |
| Reserve Tanks | None held. |

### 0.2 Checkpoints (the only start points this audit may claim)

| Checkpoint | Position | Rack |
|---|---|---|
| `volt_past_9e9f` | 9F11 top chamber side of the 9E9F crossing (per tasking; the state is the 9E9F-hall lab / past-9E9F position in the log) | M 0 |
| `volt_missiles_clean` | A107 (Missile Tank room) | M 5/5 |
| `volt_9f11_onplatform_clean` | 9F11, row-16 platform | M 5/5 |
| `volt_9f64_entry` | 9F64, entry position (55,651) | M 0/5 |

All four sha256-verified unchanged through Addenda 32–33. No other start point (in particular no Bombs, Hi-Jump, or 9F64-top save) exists — Addenda 32 and 33 both record that the guarded milestone saves were **never written**.

### 0.3 Measured frontier (facts this audit builds on — Addenda 31–33)

1. **A107 is a dead end** (Addendum 32, grid-proven, stride 16): its only door is the east door (cols 14–15, rows 6–9); west side is the empty missile pedestal. No route onward from `volt_missiles_clean` except back east into 9F11.
2. **The only elevator access is via 9E9F's west door, behind the bank** (Addendum 32): the Bombs plan's leg 2 ("descend 9F11, elevator up") cannot route through A107 or the 9F11 bottom. The 9E9F bank crossing is unavoidable on *every* route off the 9F11/9F64/A107 pocket.
3. **The bank is a compound circular gate at current kit** (Addendum 33, verdict): 9E9F bank cols 51–63; tall mass top y576 (crossing needs Samus centre ≤564 at the face plane); the col-64 shaft rise is capped at spin centre **572** by the row-34 platform underside (y560, type-1 tiles, cols 65–68, plus solid (64,34)) — **8 px short**; the lamp fixture (E6BF pair) is **indestructible scenery** with east face **x1040**, top y572, best face-ride apex **568** (also 8 px short, compounded by a 99 px short-entry rise vs the battery's 111.094); wall-kick envelope is dead at contact centres 583–608 (best campaign apex 567); the bank east face (col 63, rows 40–43: 0xC19D / 0xC1E9) is **inert under beam fire** (9 shots, words unchanged); no roll-under (row 44 solid cols 45–63+); the 16 px slot between platform underside (560) and mass top (576) fits the Morph Ball exactly (Ø14) but the ball cannot gain height without Bombs. Three campaigns (December trek, run 2, run 3) have failed this crossing. The one line left untested — a clean dash-carry true-spin fixture ride (criterion: apex ≤560 at x1045) — is recorded in Addendum 33 as *untested, not as viable*.
4. **9F64's onward routes need Bombs** (Addendum 31): the 1-wide shaft (col 39, rows 12–33) above the 2-wide pocket (cols 39–40) is capped by a **type-F (bomb-class) tile at (39,10)**, word F1E9. The top chamber (rows 4–9) and its west door (col 34) are reachable only via that shaft. The shot-block bank (rows 42–43, cols 35–42, words C1EC/C1EB) **never broke** under beam fire and is inert scenery-grade C class (Flag D, §5). The row-41 pocket→east-slot morph passage is **exit-only**. 9F64 holds **no item** and **no farmable enemy** (all 7 "enemies" are static scenery; nothing drops missiles).
5. **9F64's west exit door is blue from inside** (Addendum 32, Flag A resolved): beam opens it, M 0 → 0, into the 9F11 top chamber. Samus is not trapped in 9F64.
6. **The Mellows farm refills missiles en route to the Bombs** (bover_87, quoted in `bombs-route-plan.md` §2–§3): in the hallway past the Mellows, farm to **5/5** *before* opening the Red Door; the door then takes the rack 5 → 0, exactly as the 9F11 pink door behaved.
7. **9F11 internal movement is solved both ways** (Addenda 31–32): Floor B is crossed by **Plan E, the respawn column** ((6,12) respawns in-room in ~≤320 frames); the descent 9F11 top → platform → A107 level and the return climb were both replayed clean in run 2. Movement *inside* the pocket is not a blocker for anything in this audit; the bank and the (39,10) cap are.

**Consequence of 1–4, stated once here and applied per-item below:** with the bank uncrossed and the (39,10) cap unbombed, the reachable world from all four checkpoints is exactly {9E9F east pocket, 9F11, A107, 9F64 hall}. That world contains **no uncollected upgrade**. Every verdict below follows from that frontier plus the book's own gating for each item.

---

## 1. Audit table — summary

| # | Item | Book location (Durrett §) | Verdict |
|---|---|---|---|
| 1 | Morph Ball | Brinstar, left of elevator (§1) | **REACHABLE NOW — HELD** |
| 2 | Missile Tank 01 | Brinstar, right of Morph Ball room (§1) | **REACHABLE NOW — HELD** (A107, capacity 5) |
| 3 | Bombs | Crateria, Chozo room off Mellows hallway, behind Red Door (§2) | **REACHABLE AFTER THE BANK** |
| 4 | Missile Tank — Crateria main shaft, 2nd door left | Crateria main shaft (§2, post-Bombs leg) | **REACHABLE AFTER THE BANK** (no hard gate stated in book; see entry) |
| 5 | Missile Tank — Brinstar top-fall room | Brinstar hallway, first door right (§2, post-Bombs leg) | **REACHABLE AFTER THE BANK** (expansion only; see entry) |
| 6 | Missile Tank — exit-shaft floor detour [D] | Crateria exit shaft, bomb through floor (§2 [D]) | **GATED** — Bombs |
| 7 | Missile Tank — Brinstar under-bricks / bomb-bounce | Brinstar, past elevator (§2 [D]) | **GATED** — Bombs |
| 8 | Energy Tank 01 | Crateria, bomb through wall left of main shaft (§2) | **GATED** — Bombs |
| 9 | Charge Beam | Brinstar, bottom of big pink room (§3) | **GATED** — Bombs |
| 10 | Missile Tank — big pink room, bottom left | Brinstar, big pink room (§3) | **GATED** — Bombs |
| 11 | Super Missile Tank 01 | Brinstar, above Spore Spawn (§4) | **GATED** — Bombs → Spore Spawn |
| 12 | Hi-Jump Boots | Norfair entrance shaft, lower-left door (§5) | **GATED** — Bombs → Spore Spawn → Super Missiles |
| 13 | Energy Tank — Hi-Jump room | Norfair, same room as Hi-Jump (§5) | **GATED** — same chain as #12 |
| 14 | Missile Tank — Hi-Jump room | Norfair, same room as Hi-Jump (§5) | **GATED** — same chain as #12 |
| 15 | Spazer Beam | Brinstar, ceiling of crab room (§6; room passed in §4) | **GATED** — Bombs → Super Missiles |
| 16 | Varia Suit | Brinstar, far right, behind Kraid (§7 — headline, outside §§1–6) | **GATED** — Super Missiles → Kraid |
| 17 | Speed Booster | Norfair, upper right (§8 — headline, outside §§1–6) | **GATED** — Varia Suit / Kraid chain (+ Bombs) |
| 18 | Power Bombs (first tank) | Upper red Brinstar (§10 — headline, outside §§1–6) | **GATED** — Ice Beam chain (itself behind Speed Booster) |
| 19 | Reserve Tank (any) | **None in §§1–6.** First in book: Norfair loop (§13) | **GATED** — Grapple Beam chain; no early Reserve exists in the book |

No other upgrade or expansion is placed by Durrett §§1–6 in Crateria, Brinstar, or early Norfair. (§2's Map room, save rooms, and missile/energy recharge rooms are facilities, not upgrades, and are not audited as items.)

---

## 2. Item-by-item gating chains

Door/block vocabulary (bover_87 World Objects, via `bombs-route-plan.md` §7): Blue Door — any weapon except Power Bombs. Red Door — 5 Missiles or 1 Super Missile. Green Door — Super Missile only. Yellow Door — Power Bomb only. Metal Door — only when flashing (any weapon); flashing is usually earned by clearing the room or beating the area boss. Bombable Block — Bombs, Power Bombs, Speed Booster, or Screw Attack. Shootable Block — shooting/Bombing/Power Bombing *per the book* — **but see Flag D: our inert C-class tiles do not obey this.**

Every chain below starts at the frontier of §0.3 unless the verdict is HELD. "Bank" as a chain step means the full Addendum 33 compound gate: fixture (east face x1040, top y572, indestructible) + row-34 platform cap (shaft rise capped at centre 572 vs ≤564 needed) + inert C1E9 face + dead kick envelope (583–608) + no roll-under — at rise 111.094, Morph + Missiles only.

### 1. Morph Ball — HELD
- **Location (book):** Crateria → elevator down to Brinstar, go left (Durrett §1: "Go the left and get the MORPHING BALL"). bover_87 Items: ball form is required for morph passages and to lay Bombs/Power Bombs.
- **Chain:** Already traversed in our run; the item is in the inventory record (items 0x4, Morph Ball only — Addendum 32 boot verification).
- **VERDICT: REACHABLE NOW — HELD.** No action. It is the precondition for every morph passage below.

### 2. Missile Tank 01 (first Missiles) — HELD
- **Location (book):** Brinstar, right of the Morph Ball room — "shoot through the floor to find another door on the left and get the first MISSLES" (Durrett §1). In our room IDs this is **A107**.
- **Chain:** Already traversed; A107's tank took capacity 0 → 5/5 (our record, `bombs-route-plan.md` §7). A107 is now an empty dead end (Addendum 32) — there is nothing left to collect there, and `volt_missiles_clean` (A107, M 5/5) is useful only as a full-rack start point that must exit east.
- **VERDICT: REACHABLE NOW — HELD** (capacity held; the tank itself is collected and does not respawn as an upgrade).

### 3. Bombs — REACHABLE AFTER THE BANK
- **Location (book):** Crateria, near the top of the map, west of the landing site — Chozo Statue in a small room off the Mellows hallway, behind a Red Door. Durrett §2: "Go back up the main shaft all the way to the top. Go to right morph into a ball and go down to a blue door. Go inside and cross the room to get to a pink door. Go inside and get the BOMBS from the statue." bover_87 Items: "from the room left of the Starship take the morph passage down, then follow the hallway past the Mellows… Requirements: Missile Tank 01."
- **Full gating chain from current position:**
  1. **Bank (9E9F)** — the only hard blocker. From `volt_9f11_onplatform_clean` (M 5/5): Plan E up to the 9F11 top chamber, blue door west into 9E9F, hall west to the bank. (From `volt_9f64_entry` the same chain is preceded by the verified blue exit door west, Flag A resolved, Addendum 32.)
  2. **9E9F west door → elevator room → elevator up to Crateria.** Never yet traversed from either side (Addenda 32–33, option (c) still open) — but no gate is recorded or stated for it beyond being behind the bank; bover_87 treats the elevator as ungated and the awakened elevator-room exit as a *flashing* Metal Door ("can be opened by any weapon").
  3. **Crateria shaft system west/up to the landing-site room.** Blue doors; hazards at no-suit values: Gray Space Pirates 16 per laser/contact hit but "fall to a single shot from your beam weapon" (bover_87); Reo 15 (text) / 16 (table) per hit, 3 beam shots. The Red Door at the shaft-top room leads to the Map room — optional, **skip** (not on the Bombs path).
  4. **Landing-site room morph gap down** — Morph Ball only (held). Drop past the Ripper (contact hazard; no damage figure in the fetched source — roll past, don't engage).
  5. **Mellows hallway — mandatory farm to M 5/5.** Mellows: 8 damage on contact, weak, respawning (bover_87). This is the refill the book itself stages: "Open the Red Door, but don't go in yet. Instead, shoot some of the Mellows to replenish your Missiles."
  6. **Red Door — 5 missiles (rack 5 → 0).** Durrett's "pink door" is the same shell; price agrees with our T4 measurement exactly.
  7. **Shoot the Chozo orb, take the Bombs.** No further gate to the *item*.
  - **Escape gate (post-acquisition, recorded so it is not mistaken for an acquisition gate):** taking the Bombs locks the room (Metal Door closes) and triggers **Torizo — 800 HP** = 8 Missiles or **40 plain beam shots** (20 dmg each); Samus arrives with **0 missiles** (the door took the rack), so the baseline fight is beam-only, shortened by shooting Torizo's thrown bombs mid-flight for Missile/Energy drops (bover_87). Torizo attacks at no-suit values: Arm Swing 10, Energy Cutter 10, Bombs 8, body contact 8 — attrition at E 99/99, not burst. Escape is by bombing out (climb the right side, bomb the blocks — bover_87), which the just-acquired Bombs satisfy by construction.
- **Why not GATED:** nothing in the chain requires an item or boss downstream of the bank. The only named requirements are Missile Tank 01 (held, bover_87) and Morph Ball (held). Torizo is *triggered by* taking the item, not a prerequisite for it.
- **VERDICT: REACHABLE AFTER THE BANK** — the 9E9F bank crossing is the only blocker.

### 4. Missile Tank — Crateria main shaft, second door on the left
- **Location (book):** Durrett §2, first post-Bombs leg: "Go to left, back down into the main shaft to the second door on the left to get MISSLES. Across the hall is the MAP and above is a SAVE place."
- **Chain:** Bank → elevator → Crateria main shaft → second door left. **The book states no bomb, beam, suit, or door-colour gate for this specific tank** — it appears in §2's narrative *after* the Bombs only because Durrett's route collects the Bombs first, not because a bomb gate is described. This audit classifies on hard gates stated in the book or measured by telemetry, not on narrative order (the same discipline as Flag B: the book's ordering is geography, not a gate list).
- **Caveat:** room-correspondence for Crateria legs is asserted by geography, not proven by room ID (Flag B, §5). If a future survey finds an unlisted gate on this leg, this verdict downgrades to GATED on that gate — it cannot downgrade below the bank, which it already includes.
- **VERDICT: REACHABLE AFTER THE BANK.**

### 5. Missile Tank — Brinstar hallway, first door on the right (top-fall room)
- **Location (book):** Durrett §2: "…go through the blue door and down the elevator to Brinstar. Go in first door on right to get MISSLES by running across the top and falling down through. You can't get far in this room until you have the Speed Booster."
- **Chain:** Bank → Crateria (incl. the Tourian-approach shaft and its blue-door elevator down to Brinstar — all blue-door terrain in the book) → Brinstar hallway → first door right → run across the top, fall through → tank. The book's Speed Booster note gates **how far into the room** Samus can go, not the tank, which is collected by the fall itself. No bomb gate is stated for this tank or for reaching its room.
- **Caveat:** as #4 — correspondence by geography (Flag B). The *rest* of that room (beyond the fall) is Speed-Booster-gated and is **not** claimed here; only the tank is.
- **VERDICT: REACHABLE AFTER THE BANK** (the tank only).

### 6. Missile Tank — Crateria exit-shaft floor detour [D]
- **Location (book):** Durrett §2 [D]: "go back down to the bottom of the exit shaft, go through the door and bomb through the floor on the platform near the entrance to get MISSLES."
- **Chain:** Bank → elevator → Crateria exit shaft → door → **bomb through the floor** (Bombable Block class: Bombs / Power Bombs / Speed Booster / Screw Attack — of these, only Bombs is on any early path).
- **VERDICT: GATED — behind Bombs** (which are themselves REACHABLE AFTER THE BANK, #3). Chain: bank → Bombs → this tank.

### 7. Missile Tank — Brinstar, under-bricks / bomb-bounce
- **Location (book):** Durrett §2 [D], continuing: "take the elevator back to Brinstar, go through two doors, morph into a ball roll under the bricks and use the bombs to bounce up and get the MISSLES."
- **Chain:** Bank → elevator(s) → Brinstar → morph roll under bricks (Morph — held) → **bomb-bounce up** (requires Bombs; bomb-jump propulsion is a Bombs function, bover_87 Items).
- **VERDICT: GATED — behind Bombs** (#3).

### 8. Energy Tank 01 — Crateria
- **Location (book):** Durrett §2: "Go back up out of the main shaft, bomb through the wall and go to left to get first ENERGY TANK." (Effect, bover_87: +100 max Energy and a full refill — would take us 99 → 199 cap.)
- **Chain:** Bank → elevator → main shaft top → **bomb through the wall** (Bombable Block) → west → tank. Hazards on the following stairs leg (Space Pirates, missile kills per Durrett) are past the tank and not part of its chain.
- **VERDICT: GATED — behind Bombs** (#3). This is the second upgrade on the shortest post-Bombs path (see §6).

### 9. Charge Beam — Brinstar, big pink room
- **Location (book):** "bottom of big pink room in Brinstar" (Durrett outline §3). Durrett §3: "Go through the door at the bottom right. Bomb through a wall and go through a door to enter the BIG PINK ROOM in BRINSTAR. Go down to bottom left to get a MISSLE and bomb through the floor where you see two little squares to find the CHARGE BEAM."
- **Chain:** Bank → Bombs (#3) → return through Crateria / Tourian shaft → elevator to Brinstar → bottom-right door → **bomb through a wall** (entry to the big pink room itself is bomb-gated) → descend the big pink room → bottom-left floor, **bomb through the floor at the two little squares** → Charge Beam. (Function, bover_87: charged shot triples beam power — charged plain beam = 60; "required to damage most bosses… with your beam weapon (Missiles and Super Missiles will always work on bosses)" — which is why the next boss is nevertheless missile-killable, #11.)
- **VERDICT: GATED — behind Bombs** (#3). Two separate bomb gates (wall in, floor down), so Charge cannot be re-ordered ahead of Bombs on any reading of the book.

### 10. Missile Tank — big pink room, bottom left
- **Location (book):** Durrett §3: "Go down to bottom left to get a MISSLE" (same descent as #9, collected before the floor bomb to Charge).
- **Chain:** Bank → Bombs → **bomb through the wall** into the big pink room → bottom left → tank. The tank itself needs no second bomb, but the room entry does.
- **VERDICT: GATED — behind Bombs** (#3).

### 11. Super Missile Tank 01 — Brinstar, above Spore Spawn
- **Location (book):** "top of big pink room in Brinstar" (Durrett outline §4). Durrett §4: from the big pink room "Go up to top left, bomb through the wall and SAVE… Go to the right through one door, and up through another one. Defeat SPORE SPAWN, go up, through a door, and fall through the floor at the right end of the room to get first SUPER MISSLE."
- **Chain:** Bank → Bombs → big pink room (bomb wall, #9) → top left, **bomb through the wall** → save/farm pipe room → east, up → **Spore Spawn (mini-boss)** → up, door, fall through floor → tank.
  - **Spore Spawn kill math (book):** "7 (or 8) missles will kill him" (Durrett Part II); method: morph and roll until he stops, stand on the left ledge, shoot his mouth with missiles; "If you run out of missles, shoot the spores to get more." Our capacity is **5** — the fight *cannot* be finished from one rack; the spore-refill loop the book describes is mandatory, not optional. Charge Beam (#9) is on the approach path and is collected first in book order, but per bover_87 missiles always work on bosses, so the hard gate is Bombs + missile capacity + the refill loop, not Charge.
  - **What Super Missiles then gate:** Green Doors (Super Missile only), the crab room's first crab (§4: "can be shot with a supermissle"), the Kraid-approach Super Missile block (§7), and Kraid himself at book efficiency (3 Super Missiles, vs 8 regular).
- **VERDICT: GATED — behind Bombs, then Spore Spawn.** Chain: bank → Bombs → Charge Beam room access → Spore Spawn (7–8 missiles, refill loop at cap 5) → Super Missile Tank 01.

### 12. Hi-Jump Boots — Norfair entrance shaft
- **Location (book):** "near entrance to Norfair" (Durrett outline §5). Durrett §5: "The part of Norfair you enter we will call the NORFAIR ENTRANCE SHAFT. Go to door on lower left get ENERGY TANK, HIGH JUMP BOOTS, MISSLE. Across the hall you can SAVE." (bover_87: Hi-Jump "enable Samus to jump higher… not required to complete the game" — wall jumping / bomb climbing / shinespark substitute. Addendum 33 notes a Hi-Jump rise of ~150+ would trivialize the bank — which is precisely the circularity: it sits behind the bank.)
- **Full chain (book §§2–5, as assembled in Addendum 33 STEP 1):** Bank → Bombs (#3) → Torizo → Starship refill → Brinstar → Charge Beam (#9) → Spore Spawn → **Super Missiles** (#11) → return to big pink room, bottom left, up over barrier → green-step Brinstar → down steps → speed-run (hold B — ordinary dash, *not* Speed Booster) across the top platform → **red vertical shaft: bomb through the floor** near the yellow (Grapple) door → bottom → east through the crab room (**first crab: Super Missile**, or it blocks; second crab jumped) → three Maridia rooms → **elevator down to Norfair** → entrance shaft → **lower-left door** → Hi-Jump Boots.
  - Hazards note: this is still pre-Varia — Norfair entrance-shaft rooms on this leg are the non-heated entrance area in the book's route (the Varia-gated heat is deeper Norfair / the Kraid approach heat); the book does not gate the entrance shaft itself on Varia. The gates are the items above, not the suit.
- **VERDICT: GATED — behind Bombs → Spore Spawn → Super Missiles.** Hi-Jump is the item that *would* break the bank circularity, and it is the deepest item in the §§1–6 scope. There is no bank-free route to it in the book, and telemetry (Addendum 33) confirms every leg sits behind the bank.

### 13. Energy Tank — Hi-Jump room, Norfair
- **Location (book):** Same room as #12 (Durrett §5: one lower-left door holds "ENERGY TANK, HIGH JUMP BOOTS, MISSLE").
- **Chain:** Identical to #12, in full. The tank shares the room, so it shares every gate.
- **VERDICT: GATED — behind Bombs → Spore Spawn → Super Missiles** (same chain as #12).

### 14. Missile Tank — Hi-Jump room, Norfair
- **Location (book):** Same room as #12/#13 (Durrett §5).
- **Chain:** Identical to #12, in full.
- **VERDICT: GATED — behind Bombs → Spore Spawn → Super Missiles** (same chain as #12).

### 15. Spazer Beam — Brinstar, crab-room ceiling
- **Location (book):** "in ceiling in Brinstar, near Maridia" (Durrett outline §6). Durrett §4 (room description) + §6 (collection): the crab room is on the §4 road to Norfair — "The first [crab] can be shot with a supermissle, the second easily jumped over. Remember this room since the SPAZER is in the ceiling, accessible through a hole above the left door." §6: "Go back to the the first room with the crabs, get SPAZER in ceiling." (Function, bover_87: doubles beam power, splits into 3.)
- **Chain:** Bank → Bombs → Spore Spawn → **Super Missiles** (needed on the book's own text to clear the first crab and thus to pass/return through this room) → red vertical shaft (bomb floor) → crab room → hole above the left door → ceiling → Spazer. In book order it is collected on the *return* from Norfair (§6 follows §5), but its hard gates are satisfied as soon as Super Missiles are held; Hi-Jump is narrative order here, not a stated gate for the ceiling hole.
- **VERDICT: GATED — behind Bombs → Super Missiles.** (Not gated on Hi-Jump on the book's text; if a future survey shows the ceiling hole needs Hi-Jump height, this upgrades to the full #12 chain — flagged here rather than assumed.)

### 16. Varia Suit — headline (Durrett §7, outside §§1–6)
- **Location (book):** "far right in Brinstar" (outline §7). Durrett §7: from the Norfair-elevator room, "bomb the right wall to reveal a place to shoot a supermissle to get through. Jump up into the mouth…" → mini-Kraid hall → eye door → **Kraid** → "Defeat Kraid, get Varia Suit." (Function, bover_87: halves all damage; permits hot Norfair rooms; does *not* protect from lava/acid.)
- **Chain:** Everything in #15's chain, plus: **Super Missile block** on the Kraid approach (bomb right wall, then Super Missile), bomb floor/wall legs, mini-Kraid, **eye (Boss) Door** (3 Missiles or 1 Super Missile to the eye, bover_87), **Kraid** — book kill math (Part II): **3 Super Missiles or 8 regular Missiles** to the open mouth, "or a dozen hits from a powered up spazer" (i.e. charged Spazer — which itself presupposes Charge + Spazer). At our cap-5 rack, the regular-missile line also needs mid-fight refills; the Super Missile line is the book's intended one.
- **VERDICT: GATED — behind Bombs → Spore Spawn → Super Missiles → Kraid.**

### 17. Speed Booster — headline (Durrett §8, outside §§1–6)
- **Location (book):** "upper right corner of Norfair" (outline §8).
- **Chain (book §8):** Norfair entrance shaft → top-right door → bubble room → **bomb through floors** (right side for Missiles, middle for the pipe maze) → Norfair loop → long rooms → bomb under the head → shoot ceiling, run past heads → platform ride under spikes (morph) → top-left door, door above, shoot ceiling → collapsing-bridge speed run → Speed Booster room. Every step presupposes the §5 arrival in Norfair (→ #12 chain: Bombs → Super Missiles), Bombs again inside Norfair, and — for the heated Norfair interior on the way — the Varia Suit's heat protection in practice (bover_87: Varia "allows you to move through hot rooms in Norfair without taking damage"; at E 99 with no Varia and no Energy Tank, the loop is not a survivable walk). The book's order (§7 Kraid/Varia *before* §8) reflects that.
- **VERDICT: GATED — behind the full #12 chain plus Kraid / Varia Suit.** It gates nothing in §§1–6 (its only early mention is Durrett's aside that the #5 room can't be fully explored without it).

### 18. Power Bombs, first tank — headline (Durrett §10, outside §§1–6)
- **Location (book):** "upper part of red Brinstar" (outline §10).
- **Chain (book §10):** Return to red vertical Brinstar → **freeze creatures and jump on them to climb** (Ice Beam — §9, itself reached via the Norfair entrance shaft's top-left door, speed-run under closing doors, and a bomb-through-floor leg; Ice Beam presupposes the #12 Norfair arrival and the §8 Speed Booster run for its approach rooms) → shoot floor by the yellow door → Hi-Jump ledges + frozen-creature climbs → plant room (freeze creatures in gaps) → **bomb through the floor** → Power Bombs. Yellow Doors throughout this region (X-Ray §14, Grapple door in §4's shaft) are Power-Bomb-only and stay sealed until this tank.
- **Do Power Bombs gate anything early?** Nothing in §§1–6. The first things they gate in the book are §14 (X-Ray Scope, behind a Yellow Door), §20–§21 detours, and the Maridia glass-tube entry (§17). Every one of those is downstream of Power Bombs themselves.
- **VERDICT: GATED — behind Ice Beam (→ Speed Booster → Varia/Kraid → Super Missiles → Bombs).** The longest chain in this audit.

### 19. Reserve Tank — headline (no early instance exists)
- **Location (book):** **Durrett §§1–6 place no Reserve Tank anywhere** — not in Crateria, Brinstar, or the Norfair entrance. The book's first Reserve is §13 (Wave Beam leg): big green bubble room, top-left door, "shoot a hole in the wall, then set off a power bomb to make an elevator appear… to get a RESERVE TANK and some MISSLES." Later Reserves: §16 (Wrecked Ship, Power-Bomb the statue) and §20 (upper Brinstar statue room).
- **Chain for the first (§13) instance:** Norfair loop → Wave Beam room approach → **Grapple across** (Grappling Beam — §12, itself behind Crocomire §11, itself behind Power Bombs §10) + **Power Bomb** for the elevator. I.e. the first Reserve sits behind essentially the entire mid-game.
- **VERDICT: GATED — behind the Grapple Beam / Power Bomb chain.** Any plan that assumes an early Reserve Tank is assuming an item the book does not place early.

---

## 3. Boss / mini-boss kill math at current kit (reference for the chains above)

| Enemy | HP / book kill line | Our means at current kit | Where it gates |
|---|---|---|---|
| Torizo (Bombs room) | 800 HP = 8 Missiles or 40 beam shots (bover_87) | Arrive at **0 missiles** (Red Door took the rack): 40 plain beam shots baseline; shoot thrown bombs for Missile/Energy drops. Attacks 8–10 dmg vs E 99. | Escape from the Bombs room only — **not** acquisition of Bombs (#3). |
| Spore Spawn | 7–8 Missiles to the mouth (Durrett Part II) | Cap **5** — cannot finish from one rack; book's spore-refill loop is mandatory. Beam alone does not substitute (mouth shots are the missile line in the book). | Super Missiles (#11), and everything behind them (#12–#16). |
| Kraid | 3 Super Missiles or 8 Missiles or ~12 charged Spazer hits to the open mouth (Durrett Part II) | Not fightable until the #11 chain is complete; the 8-missile line also exceeds one cap-5 rack. | Varia Suit (#16). |
| Mini-Kraid, eye doors, crab blockers | Eye Door: 3 Missiles / 1 Super Missile (bover_87). First crab: 1 Super Missile (Durrett §4). | All presuppose racks/capacities acquired along the chains above. | #15, #16 approaches. |

No boss or mini-boss is reachable at all from the current frontier — every one of them is behind the bank. There is no "fight our way out" option inside the pocket: Addenda 31–32 record **no live hostile in 9F64 or 9E9F** (all scenery), and the enemy-kill test remains **UNMET** in our record.

---

## 4. Door / block cost sheet (as applied)

| Gate | Cost / requirement | Source |
|---|---|---|
| Blue Door | Any weapon except Power Bombs (beam suffices, 0 missiles) | bover_87; verified live (9F64 exit, Addendum 32) |
| Red ("pink") Door | **5 Missiles** or 1 Super Missile; shell respawns, price is per opening | bover_87; T4 measured cost 5; Addendum 31 (M 5 → 0) |
| Green Door | Super Missile only | bover_87 |
| Yellow Door | Power Bomb only | bover_87 |
| Metal Door | Sealed unless flashing; flashing = any weapon; usually earned by clearing room / beating boss | bover_87 |
| Boss (eye) Door | 3 Missiles or 1 Super Missile to the eye, then becomes Blue | bover_87 |
| Bombable Block (type-F class) | Bombs / Power Bombs / Speed Booster / Screw Attack | bover_87; our (39,10) F1E9 tile is this class (Addendum 31) |
| Shootable Block | Book: beam suffices. **Telemetry: class-dependent** — C19A breaks (gate tunnel, 9F11), C1E9/C1EB/C1EC do **not** (bank face, 9F64 bank) | bover_87 vs Addenda 31–33 — **telemetry governs (Flag D)** |
| Pit Block | Breaks underfoot, usually reforms at once | bover_87 (no early item in this audit turns on one) |

---

## 5. Disagreements — book vs telemetry (telemetry governs)

**Flag B — the book's implied free passage through 9E9F (the central disagreement).**
Both walkthroughs narrate the Crateria↔Brinstar elevator traffic as ordinary walking: Durrett §1–§2 moves Samus up and down the main shaft and elevators without mentioning any obstacle in the shaft system, and the Bombs plan built on that narration (legs 2–5 of `bombs-route-plan.md`) treated the elevator as a walk. **Telemetry:** A107 is a dead end (Addendum 32, grid-proven), the 9F11 bottom connects to nothing else, and the *only* elevator access is through 9E9F's west door — behind a bank that three campaigns have failed to cross (Addenda 32–33). Addendum 33's verdict stands as the governing statement: *"the walkthrough's route is correct about WHERE things are and silent about this room being a one-way gate from the east at this equipment level."* Every REACHABLE AFTER THE BANK verdict in §2 is this flag applied per-item.

**Flag D — "shootable" blocks that do not break (genuine disagreement, now extended).**
bover_87 (World Objects): "Shootable blocks can be destroyed by shooting, Bombing, or Power Bombing them." **Telemetry:** the class label does not guarantee a break. 9F64's bank (rows 42–43, C1EC/C1EB) survived 16-shot sequences, crouch shots, and per-frame flicker reads with type constant throughout (Addendum 31); the 9E9F bank east face (col 63: C19D / **C1E9**) survived 9 verified beam shots unchanged (Addendum 33 — *Flag D extends to 9E9F*); the 9E9F lamp fixture (E6BF) survived 12 aim-up beam shots + 1 missile byte-identical (Addendum 33). By contrast the **C19A** class *does* break — the (76,44) gate-tunnel tile and 9F11's C blocks (Addenda 31–32). **Governing rule for future runs: C19A = breakable, C1E9/C1EB/C1EC = inert scenery, whatever the book's generic class text says.** Corollary (from `bombs-route-plan.md` §5, upheld): the 9F64 bank will **not** become passable just because Bombs are brought to it — its inertness is a property of the tiles, not of our arsenal. The shaft, not the bank, is the way up in 9F64; and no shoot-through line exists at the 9E9F bank face.

**Flag A — 9F64 exit door shell (book silent; telemetry has now resolved it).**
The sources do not describe the 9F64↔9F11 door pair at all. Our record had traversed it only eastbound (as the pink/red shell on the 9F11 side). **Resolved in Addendum 32:** from inside 9F64 the shell is **blue/beam** (crossed with beam only, M 0 → 0). The catastrophic branch (red from inside = permanently trapped at M 0 with no farmable enemy) does not obtain. No disagreement remains, but the book contributed nothing to resolving it.

**Flag C — 9F64 pocket entry (book silent; telemetry unresolved).**
Neither source describes 9F64's pocket/shaft/bank arrangement in terms matchable to our grid. Addendum 31 records the row-41 passage as pocket→east-slot **exit-only** ("no headroom above the bank at cols 41–42, rows 39–40 solid"), a failed unmorph *under* the pocket, and **no clean hall→pocket entry line**. This flag is still open and is independent of the (39,10) cap: even *with* Bombs in hand, the second run must re-survey the pocket entry from the hall (cols ≤38 side, rows 34–41) before the shaft climb can be committed to. The book cannot resolve this for us.

**Flag E — destructible-block respawn timing (book vaguer than telemetry).**
bover_87: "some, but not all, destructible blocks will respawn after a while." **Telemetry is sharper and governs for planning:** 9F11's (6,12) respawned *in-room* within **~≤320 frames** of breaking (Addendum 31, refining the 300–420 frame bracket) — fast enough to stand on mid-manoeuvre, which is exactly what Plan E's Floor B crossing exploits. Not a contradiction, but no plan should be timed off the book's "after a while."

**Book-order vs hard-gate (method disagreement, applied at #4 and #5).**
Durrett's narrative collects several Crateria/Brinstar tanks *after* the Bombs without stating any bomb gate for them. Reading narrative order as a gate would over-gate #4 and #5; reading it as proof of *no* gate would over-claim. This audit's rule — classify on stated/measured hard gates, flag the correspondence as unproven (Flag B) — is recorded here so a future survey can overturn #4/#5 individually without disturbing the rest of the table.

**Circularity the book does not state (Addendum 33 verdict, adopted).**
The book presents §§2–5 as a linear shopping list: Bombs → Charge → Spore Spawn → Super Missiles → Hi-Jump. Telemetry shows the list is **circular at current kit**: Hi-Jump would trivialize the bank (rise ~150+ vs 111.094) but sits behind Bombs + Super Missiles + Spore Spawn; Bombs sit behind the bank; the only elevator is through the bank's west door. The book is not *wrong* about any location — it simply never models a player who cannot already walk through 9E9F.

**Minor, recorded so nobody quotes either figure as exact:** bover_87's walkthrough text prices a Reo hit at 15, his own enemy table at 16 (no suit) (`bombs-route-plan.md` §5). Immaterial to every verdict above.

**Agreements (for the record — where the book and telemetry coincide):**
- Red Door price: book 5 Missiles = T4 measured cost 5 = Addendum 31's M 5 → 0 spend. ✔
- Bomb-class cap: book's Bombable Block definition matches our type-F classification of (39,10) (word F1E9); the book supports Bombs opening it. ✔
- Bombs requirement chain: bover_87 lists the Bombs' requirement as "Missile Tank 01" — capacity is the gate, which is exactly our situation (capacity held, rack refillable at the Mellows). ✔
- Spore Spawn economy: Durrett's "shoot the spores to get more" is the book itself conceding the fight exceeds one early rack — consistent with our cap-5 arithmetic at #11. ✔

---

## 6. Targeting summary

### 6.1 Reachable now — the honest list

**No new upgrade or expansion is reachable now.** From all four checkpoints, with Morph Ball + Missile capacity (E 99/99, plain beam), the traversable world is {9E9F east pocket, 9F11, A107, 9F64 hall} and it contains nothing uncollected:

- **Held (not "reachable", already ours):** Morph Ball; Missile Tank 01 (capacity 5, ex-A107).
- Everything else in §1 is behind the bank, behind Bombs, or behind both.

Any future plan that lists a "quick pickup" from the existing checkpoints without crossing the bank or bombing the (39,10) cap is contradicting Addenda 31–33.

### 6.2 What the bank unlocks

Crossing the 9E9F bank (west door → elevator → Crateria) is the single unlock for, in collection order:

1. **Bombs** (#3) — via the Mellows farm (→ 5/5) and the Red Door (5 → 0), then the Torizo escape fight (800 HP, beam baseline 40 shots + thrown-bomb drops).
2. **Missile Tank, Crateria main shaft** (#4) and **Missile Tank, Brinstar top-fall room** (#5) — no further hard gate stated in the book.

…and, *through the Bombs* (so: bank + one more step, not bank alone): Energy Tank 01 (#8), the two [D] Missile Tanks (#6, #7), Charge Beam + the big-pink-room Missile (#9, #10), and the whole Spore Spawn → Super Missiles → Hi-Jump / Spazer line (#11–#15). The bank is therefore the highest-leverage single objective in the game right now: it is the only blocker for the next upgrade and an ancestor of every other verdict in this audit.

### 6.3 Shortest path from the current frontier to the next two upgrades

**Upgrade 1 — Bombs; Upgrade 2 — Energy Tank 01** (with the #4 shaft Missile as an en-route pickup on the same legs):

1. **Start:** `volt_9f11_onplatform_clean` (M 5/5 — the full rack funds en-route door/fixture contingencies, and the start skips the 9F64 exit and 9F11 descent replays; Addendum 33's start-choice reasoning).
2. **Plan E up 9F11** (rehearsed, Addenda 31–33): break (6,12)+(6,10), break (5,10) from the west ledge, ride the ~≤320-frame respawn of (6,12), settle in the slab, re-break (6,8), jump out to the top chamber.
3. **THE BANK — the whole problem.** Cross 9E9F west. The only line with any measured physics headroom left is Addendum 33's untested one: *clean dash-carry true-spin fixture ride* — restage on the west statue head, dash entry (respecting the entry-form law: a true spin, pose 0x1A / radius 12, requires Samus already moving at the A press — direction+A from standstill yields a normal jump, pose 0x52 / radius 19 / rise 71), pin low on the fixture's east face (x1040), ride a full 111.094 rise to **apex ≤560 at x1045** (feet 568 < fixture top 572), drift west onto the mass top (y576). Success criterion and failure margins are already measured; everything else (post line — capped 572 vs 564; statue-head line — apex 568; kicks — envelope dead 583–608; shooting — C1E9 inert; fixture destruction — indestructible) is **closed** and should not be re-run.
4. **Elevator up to Crateria;** shaft system west/up to the landing-site room (blue doors; Pirates 16/hit, 1 beam shot; Reo 15–16/hit, 3 shots; skip the Map-room Red Door).
5. **Morph gap down** past the Ripper into the **Mellows hallway; farm Mellows to M 5/5** (Mellows 8 dmg/contact, respawning).
6. **Red Door (5 → 0); shoot the Chozo orb; take the BOMBS.** ← **Upgrade 1.**
7. **Torizo (800 HP):** beam-only baseline 40 shots at 0 missiles; shoot thrown bombs for drops; attacks 8–10 dmg vs E 99. Bomb out of the room (right side, bomb the blocks).
8. **Starship stop** (right of the escape, per bover_87): full Energy + Missile refill (→ 5/5) and an in-game save opportunity. Recommended session save at this milestone: `states/volt_bombs.state` (per `bombs-route-plan.md` §6 — does not yet exist).
9. **Upgrade 2, on the return:** back up out of the main shaft, **bomb through the wall, go left → ENERGY TANK 01** (#8; E cap 99 → 199, full refill on pickup). The **main-shaft Missile Tank (#4)** is collected on the shaft legs of steps 4/9 at no extra gate. ← **Upgrade 2.**
10. **Continuation (not part of the two-upgrade path, recorded for targeting):** with Bombs banked, the *other* sealed frontier opens on the return leg — Starship-refilled rack (5/5) → 9F11 top chamber → pink door (5 → 0) → 9F64 → re-survey the pocket entry (Flag C) → col-39 shaft climb → bomb the **(39,10)** cap → 9F64 top chamber and its west door (destination unknown in our record). Recommended session save: `states/volt_9f64_top.state`.

**Bottom line:** the frontier is one room wide. Nothing new is reachable now; the Bombs are one bank-crossing away; and the bank's last untested line is measured in single pixels (apex ≤560 needed, best closed-line apex 568, shaft cap 572 vs 564). Targeting effort belongs on that crossing — or on Andy re-scoping the run — not on any item hunt inside the pocket.

---

*End of audit. Companion documents: `research/bombs-route-plan.md` (Bombs route + second-run staging, Flags A–E as originally raised), `logs/verification.md` Addenda 31–33 (telemetry of record). This file does not modify the verification log; the coordinator appends any addendum.*
