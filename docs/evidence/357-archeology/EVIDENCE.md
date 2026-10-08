# Item 357 — stefalwow Archeology port: phase-3 client acceptance

Slice `arch-p3`, worktree `slice/arch-p3` @ `031c75e422` (no commits: the acceptance needed no code
change). Binary actually driven: `TrinityCore rev. 031c75e42259 2026-10-07 07:59:04 -0700
(slice/arch-p3 branch) (Linux, x86_64, Release, Static)` — after `wow_stack op=build slice=arch-p3`.
The slice's FIRST run drove the seeded pre-port binary `be69c5135cc6` and proved nothing (see Trap).

## Proven, on screen and server-side

| # | fact | evidence |
|---|---|---|
| 1 | the ported code ran | boot log, right after `Loading Quest POI`: `Loading Archaeology research data...` / `>> Loaded 453 archaeology research sites across 9 maps in 0 ms` / `>> Loaded 441 archaeology dig-site branch mappings in 1 ms` / `>> Loaded 20 archaeology research-branch policies in 0 ms` / `>> Loaded 441 archaeology dig-site polygons (5292 points) in 1 ms` |
| 2 | the profession + seeding | `character_research_site` for guid 1 went from 1 hand-inserted row to **36 rows** on the first save after login (`InitializeResearchSites()`, 4 per surveyable continent × 9) |
| 3 | the character stood on the hidden find | row `497 0 -8747.5 280.041` while parked at `-8747.5 / 280.04 / 329.22`, i.e. dist 0 < the 8.0 reveal radius |
| 4 | **survey cast → reveal, progress advances** | after `saveall`: `497  1  -8775.55  271.781` (0 → 1, with the next hidden find generated at the new random point); later cycles drove it to `5`, and to `497  1  -8677.6  187.2` after the action-bar-click cast |
| 5 | the client draws the archaeology surface | `20261007-082632-p3-survey-live.png` — the **Digsite Progress** bar under the action bar (1/6 filled) plus the archaeology reward-quest tracker; `20261007-085519-p3-f-castclick.png` — the client's **"Digsite Complete / Tol'vir"** banner |
| 6 | the revealed find is a real object, rendered and named by the client | `20261007-083036-p3-find-revealed.png` (the chest on the ground beside the character, before/after frames otherwise identical) and `20261007-085545-p3-g-hover-chest.png` — the client's own tooltip **"Tol'vir Archaeology Find"**, i.e. the server-spawned, private GO is a first-class client object |
| 7 | the find's identity | `SELECT entry,type,displayId,name,size FROM gameobject_template WHERE entry=207190` → `207190 | 3 | 10492 | Tol'vir Archaeology Find | 0.5`; `data1 = 36056` and `world.gameobject_loot_template` 36056 = `64397 7% 'Tol'vir Hieroglyphic'` + `401 100% 'Tol'vir Archaeology Fragments'` |

Two triggers work in the world: the client's **archaeology pane** (the Survey skill button there — the
route the human used live, 2026-10-07: *"I use the Survey skill on my archeology pane"*), and the
client's **own chat line**: `wow_client op=type
args=['/cast Survey']` (spell 80451's `SpellName.db2` row is `Survey`). Item 362's slice verified it
(`character_research_site 497 5 -8747.5 280.041` → `497 6 …` on the cast) and it needs no coordinates.
P3 used an **action-bar click** instead — `./client.sh arch-p3 move 398 697` plus the fifo sequence
`move_abs 398 697 / frame / sync / button 272 1 / frame / sync / button 272 0`, which did cast in that
run — but the follow-up measured that the same coordinate produces **no `CMSG_CAST_SPELL`** in its client
(398,697 lands on the blue Digsite Progress bar; the action button renders at ≈344,657 there), so that
recipe is **UI-dependent and not portable**: prefer `/cast Survey`. `key 1` never cast in five tries
(`key Return` does enter the world), and after the harness addon was installed the click stopped casting
too ("taint") — the addon was removed again.

## CORRECTION 2026-10-07 (item 364 measured it)

Two claims in this file are wrong, both reported by item 364's measurement
(`docs/evidence/364-wobj-click/EVIDENCE.md`, slice `wobjclick364`):

* **Row 6's tooltip is not the find.** `20261007-085545-p3-g-hover-chest.png` reads **"Schnottz Supply
  Chopper"** — a static Uldum scenery object — so the pixel this file records, `(548,344)`, is not the
  find. The find's own tooltip sample is `"Tol'vir Archaeology Find | Archaeology"` at **(640,380)**,
  taken with the mailbox locator used as a generic tooltip sampler (`/wth mail scan on` + a sweep +
  `/wth mail where` + `client.sh addon dump`).
* **"the headless slice client's right-click was not [correct]" is wrong.** A right click (evdev 273)
  at (640,380) *loots* the find and the server accepts it: `CMSG_GAME_OBJ_REPORT_USE` ×8 and the loot
  window traffic (`CMSG_LOOT_ITEM`, `SMSG_SET_CURRENCY`, `SMSG_LOOT_REMOVED`), then
  `character_currency (1,401)` 0 → 16, `character_skills (1,794)` 1 → 3 and a project row. What failed
  here was the **aim**: the recorded attempts sent `button 272` = **LEFT**, and this file's 5×5 grid at
  a 30 px step left its nearest point 18-23 px from a `size 0.5` model. The interaction never shows as
  `CMSG_GAME_OBJ_USE` (0x3E0089) because the find is a **locked** chest
  (`gameobject_template.chest.open = 1859`) and the client therefore *casts* the open-lock spell
  (`Spell::EffectOpenLock` → `gameObjTarget->Use(player, true)`, `SpellEffects.cpp:1709`) — so this
  file's "0 GAMEOBJ_USE" reading was blind, not evidence. See `docs/traps.md` → *Client slice input and
  rendering*.

## Not delivered (honest gaps, with the measurements)

* **The find's loot — RESOLVED 2026-10-07: the port is correct; the headless slice client's right-click
  was not.** From the *container's* client ~30 aimed right-clicks never granted anything:
  `autoLootDefault = "1"`, `character_inventory` for guid 1 stayed at 21 rows / the identical item set,
  `character_currency` had no row, and no loot window opened — three hover probes `(545,333) (570,373)
  (592,393)`, a 5×5 grid 500..620 × 300..420 (the find hover-named by the client at `(548,344)` one
  cycle earlier) and two repeats, each attempt sending both pointer paths (`client.sh move` warps sway's
  seat cursor; the fifo `move_abs` + `button` drives client-inputd's own virtual pointer).
  **The same action from the human's own client on the live realm looted it first try** (2026-10-07:
  *"right clicking it loots me Tol'vir Archeology Fragment x6"* → `character_currency (4,401) = 6`,
  skill 794 `1 → 2`, and a project rolled into `character_research_project (4,345)` = *Sketch of a Desert
  Palace*, `ResearchBranchID 7`, `RequiredWeight 45`, `NumSockets 2`). So the GO's loot path, the private
  object, and the client's own interaction data are all correct; what failed was the **container's
  synthetic right-click**, which is the tooling question item **364** now owns. The one control made
  here stays worthless — do not reuse it as a cause: the client's `GameObjects.db2` (31736 rows) has no
  row for 207190, but only **9** of 40 random ids from that same table appear in the world DB's 83006
  `gameobject_template` rows, so that DB2 is not the world's template source and its absence proves
  nothing.
* **The solved project — not driven; the driving UI was not located.** Measured with the harness addon:
  `/wth ui find "Arch"` → 1 widget, `ArchaeologyDigsiteProgressBar [Frame] … shown=false screen=0,0
  187,28`; `find "rchaeo"` → 0 with geometry; `find "olve"` → **0**; `find "roject"` → 0;
  `find "rofess"` → 2 (a professions frame with no archaeology tab).
  **What that does and does not establish** (corrected 2026-10-07 after review): `/wth ui find` walks
  the *current* widget tree, and WoW builds frames lazily — Blizzard's archaeology journal would not
  exist before it is opened — so **0 widgets named "olve" is not proof of absence**, and the earlier
  wording here ("this build ships no research/solve frame") overclaimed. What *is* grounded:
  `spell_archaeology_solve::CheckCast` refuses unless `m_spell->m_customArg` holds a
  `std::vector<SpellWeight>`, and `Player` only sets that when `_pendingSpellCastRequest->CastRequest.Weight`
  is non-empty — the **crafting** payload (`SpellPackets.h:256`, beside `CraftingReagents` /
  `RemovedReagents` / `ExtraCurrencyCosts`), which in the retail UI comes from the profession journal's
  Craft/Combine action (the keystone is modelled as a socket reagent in `BuildSolvePlan`). So a bare
  action-bar cast of the project's spell can never pass (it returns `SPELL_FAILED_DONT_REPORT`), and the
  **untested route is opening the archaeology profession/recipe pane and using its Craft action** — not
  an action-button bind. The fixture for the attempt was in place: `character_currency (1, 401) = 45`,
  project 339.
  **The UI exists (2026-10-07, live).** The live test drove the Survey from the **archaeology pane's own
  button** — *"I use the Survey skill on my archeology pane, and i see a piece of dig in the digsite,
  1/6"* — so the 0-widget probe was the lazy-widget-tree artifact it looked like, and the pane is where
  the solve's Craft/Combine action should be. 45 fragments (`character_currency (4,401) = 45`) and an
  active project (`character_research_project (4,345)`) are staged on that live character for exactly
  that test; the server-side fallback is being built in parallel (slice `ArchSolve361`).

The solve's numbers (read from the client DB2 with the repo's reader, which item 357 taught these tables
— commit `206ab1e`): branch 7 Tol'vir currency **401** (SpellWeight 1), keystone item **64397**
(SpellWeight 12), project **339 "Tiny Oasis Mosaic"** → solve spell **91782**, RequiredWeight 45,
NumSockets 2; `spell_script_names` binds 91782 to `spell_archaeology_solve` (verified). A valid plan is
45 fragments, or 33 + 1 keystone, or 21 + 2 keystones.

## Two real defects found in the ported code (fork-inherited, not introduced here)

1. **The last find of a completed dig site is orphaned.** `Player::HandleArchaeologySurvey`'s tail calls
   `ReplaceResearchSite(siteIndex, mapId)` the moment a reveal brings `progress` to `info->FindCount`
   (`Player.cpp:28149-28154`), swapping the slot for a random same-map site while neither consuming nor
   clearing `_pendingArchaeologyFind` (`ReplaceResearchSite`, `Player.cpp:28270-28295`). Measured: the
   fresh find at `(-8770,277)` was on screen and tooltip-proven at 08:55:48 and **gone by 08:56:28**
   with no loot in between; the site had been swapped 497 → 489, whose find is 1300 yd away.
2. **An expired find fires the loot hook.** `go_archaeology_find::OnLootStateChanged` calls
   `Player::OnArchaeologyFindLooted` on `GO_JUST_DEACTIVATED`, and `GameObject.cpp` sets that state on
   despawn/removal too (`:1437-1442`, `:1461-1462`, `:3044-3045`), not only when a chest is looted empty.
   So the 2-minute `ARCHAEOLOGY_FIND_DURATION` expiry grants the project (+ the skill-up) as if looted —
   which is why `character_research_project` read 339 for guid 1 with nothing ever looted. **The project
   row is therefore not an oracle for a loot**; only the fragments are.

## Trap this acceptance walked into

`wow_stack op=new --with-client` seeds the slice's build/deploy dir from the **host** build, which was
the pre-port `bots` tip (`be69c5135cc6`). The worktree was already at the right revision, so nothing
looked wrong: the worldserver booted, the mounted SQL applied, the characters worked — but `World.cpp`'s
archaeology block and `Player::HandleArchaeologySurvey` were not in the running binary, so the Survey
silently did nothing and seeding seeded nothing. **Always `wow_stack op=build` and check
`/usr/local/bin/worldserver --version` before driving a fresh slice** — a 19-minute run produced a wrong
root cause (it blamed the empty hotfix tables) because of this.

## Two host-level findings (both also hit the LIVE client stack)

1. **A stale CDI spec blocks every client container.** `/var/run/cdi/nvidia.yaml` (generated 2026-10-04)
   still mounts `/usr/lib/libnvidia-egl-wayland.so.1.1.23`; the 2026-10-06 driver update replaced it with
   `.1.1.24`, so any `nvidia.com/gpu=all` client container dies at create with `failed to fulfil mount
   request: open /usr/lib/libnvidia-egl-wayland.so.1.1.23: no such file or directory`. Root fix (needs
   root): `sudo nvidia-ctk cdi generate --output=/var/run/cdi/nvidia.yaml` — **that path is the one**:
   the stale file lives at `/var/run/cdi/nvidia.yaml` and `/etc/cdi/` holds no spec at all, so
   generating a second one into `/etc/cdi` would leave the broken spec in place beside it. Done by the
   user 2026-10-07 09:38; verified here: the spec now names `libnvidia-egl-wayland.so.1.1.24` (the
   library the host ships), it is still the only spec, and
   `docker run --rm --device nvidia.com/gpu=all trinitycore/wowclient:local true` **starts** instead of
   dying at `failed to fulfil mount request`. Workaround used while it was stale (slice-local,
   `stacks/active/arch-p3/compose.client-gpu.yml`): `devices: !reset []` + the legacy `runtime: nvidia`.
   The workaround file is reaped with this slice, so its whole content is three lines - a
   `services: client:` block with `devices: !reset []` and `runtime: nvidia` - and it has to be passed
   explicitly (`docker compose -f docker-compose.yml -f stacks/compose.slice.yml -f <that file> up -d
   client`): a slice's `.env` lists no `COMPOSE_FILE`, so **a plain `stack.sh up` recreates the client
   with the base files and the CDI failure comes straight back** (measured 2026-10-07, after P3 had
   closed: the `up` that verified the new revision guard also recreated the client and lost it).
2. **`stack.sh new` aborted before `slice_realmlist`.** With the client container failing to start,
   `stack.sh` never reached line ~758, so the clone kept the template's `realmlist.address =
   192.168.1.120` — the **live** portal — and the slice client's world socket went to the human's
   worldserver and was dropped (`WOW51900319`). `slice_realmlist` should run even when the client block
   fails; otherwise a slice client silently joins the live realm.

## Reproduce

```bash
wow_stack op=new slice=<name> withClient=true        # + the GPU workaround above
wow_stack op=build slice=<name>                      # MANDATORY: the seeded binary may be stale
docker exec wow-<name>-worldserver /usr/local/bin/worldserver --version   # must be the slice tree's rev
# character OFFLINE, on the slice's characters DB:
#   character_skills (guid,794,1,1,0); character_spell (guid,80451,1,0);
#   character_action button 0 -> 80451 in EVERY spec row;
#   UPDATE characters SET map=1,position_x=-8747.5,position_y=280.041,position_z=329.341,orientation=0 WHERE guid=1;
#   INSERT INTO character_research_site (guid,researchSiteId,progress,findX,findY) VALUES (1,497,0,-8747.5,280.041);
# then launch -> login -> Return (enter world) -> cast the Survey (action-bar click at 398,697 + the fifo
# move_abs/button pair, NOT `key 1`) -> wow_stack op=console command="saveall" -> read the row back.
```

Site 497's polygon (12 vertices in `world.archaeology_dig_site_point`) covers x −8926..−8527 /
y 97..456; the nearby Uldum creatures (`Temple of Uldum Sensor`, `Obsidian Colossus`, `Leopard
Scorpion`, `Sidewinder`, all map 1, z ≈ 329) give the map and the ground Z. Branch 7 = Tol'vir → find
object 207190. The rest of the raw evidence (47 screenshots, `launcher.log`, the harness
SavedVariables dump, and the full NOTES.md) was written to `/tmp/357-evidence/` before the stack was
reaped; the five load-bearing frames are committed beside this file.

**Client-side staging: the archaeology *frame* needs the trainer.** The seeded `character_skills
(…,794,1,1,0)` row plus the Survey spell is enough for the *pane* (the Survey button), but the
archaeology frame — `Current Artifacts` / `Completed Artifacts` and its **Solve** button — appears only
once the profession is *trained* at a trainer. On the live realm that was Harrison Jones (Apprentice
Archaeology): before training the pane showed only Survey; after it, `Current Artifacts → Tol'vir`
showed 45/45 and `Sketch of a Desert Palace` offered Solve. A client-side acceptance of this item must
include the trainer step.

**The Solve button was clicked on the live realm (2026-10-07, image == live == bots `1fe5300f06c1`) and
the server refused it silently** — the craft sound plays, there is no animation and no error, and nothing
changes (`character_currency (4,401)` stays 45, `character_research_project (4,345)` stays active,
`character_research_history` stays empty). `CheckCast`'s only refusal is `SPELL_FAILED_DONT_REPORT`, and
its third gate is measured clean (skill 794, branch 7 enabled, project 345, 45 of currency 401 ==
`RequiredWeight` 45; the skill *tier* is not a gate — `HasSkill` only). The lead is that the plan never
reaches the code: `Player.cpp:33060-33061` feeds `m_customArg` from `CastRequest.Weight` **only**, while
`SpellPackets.cpp:249-257` decodes `ExtraCurrencyCosts` (≤5 currency costs) and `CraftingReagents` (≤6
slot reagents) that **nothing in the tree consumes** — and the fragments are a *currency* while
`BuildSolvePlan` already models the keystone as a socket reagent, so the plan most likely arrives as
`ExtraCurrencyCosts[{401,45}]`. Item 361 reads the client's real payload and keeps a server-chosen
fallback for bots and plain casts; the re-test is one Solve click after the next promote.

## The solve works: the gate was the known-spell check (2026-10-07)

Item 361 closed on slice `archgui` with the human's own client (display mode `wayland`). The Solve
click did send the plan - `ARCHGUI-DIAG CMSG_CAST_SPELL spell=91792 ... weights=[type=1 id=401 qty=45]
currencyCosts=[] reagents=[] orderId=-` - and the cast was then refused one gate *earlier* than
`CheckCast`: `Player::ExecutePendingSpellCastRequest`'s known-spell allow-block drops a cast whose
spell the player does not know, and 91792 is a client-side project spell that nothing in this fork or
the port ever grants. The fix, commit `1aab8a3cdf` (integrated into `bots` as `aecbbbcfa057`, image ==
live == bots tip), exempts `HasSkill(SKILL_ARCHAEOLOGY)` x `ArchaeologyMgr::IsArchaeologyClientSpell`
- the survey constant plus every project spell via `GetProjectBySpellId`, no id list - so the
profession is the licence and a staged `character_spell` row is not needed. The server-side plan
fallback stays behind the client path for bots and for plain casts.

Measured after the click (slice, `.saveall` first - a `characters` row is a snapshot): the trace ran
`PENDING queued` -> `PENDING execute` -> `PENDING allow ... reason=archaeology-client-spell` ->
`Spell::prepare: spell id 91792` -> `PENDING executed` with **0** cancels and **0** refusals, and the
DB followed: `character_currency (4,401)` 45 -> **0**, `character_research_history` **(4, 345,
1791398393, 1)**, `character_research_project (4)` 345 -> **339**, `character_skills (4,794)` 2 ->
**7** of 75, and a new item **64658** in bag 0 slot 38. The client showed the cast bar, the skill-up
and "You create: [Sketch of a Desert Palace]". The live realm now carries the same revision; the
acceptance is the same click there, which is exactly what the `1fe5300f06c1` run above was refused on.

**Live acceptance passed (2026-10-07, image == live == bots `aecbbbcfa057`).** The human clicked Solve
in the archaeology pane on the live realm as Andra, with nothing staged: cast bar, sounds and
animation, the skill-up and "You create: [Sketch of a Desert Palace]". After `.saveall` the DB agreed -
`character_currency (4,401)` 45 -> **0**, `character_research_history` **(4, 345, 1791401073, 1)**,
`character_research_project (4)` 345 -> **331**, `character_skills (4,794)` 2 -> **7** of 700 (the live
max, not the slice's 75), and a full `character_inventory` re-read: the 17 pre-existing rows are
unchanged and exactly one was added, **item 64658 in bag 0 slot 37** - so nothing was silently lost and
no keystone was spent (this character never held one, and the client's plan
`weights=[type=1 id=401 qty=45]` names fragments only and equals `RequiredWeight`). The item-loss
question raised in review came from my earlier *post-click slice* query, which filtered
6948/2070/64397 out by design - the keystone was never missing. The second arm, `/cast 91792` after the
fragments were spent, was silent and changed nothing (the unaffordable refusal); the live server's
logger levels do not carry the fork's refusal line, so that arm's evidence is the unchanged state plus
the silence.
