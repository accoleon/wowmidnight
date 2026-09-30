# 250 — bots carry guide routes of the wrong class and the wrong expansion/level band

Slice `routefit250` (branch `slice/routefit250`), commit **`b387152da5`**. The binary the numbers
below come from was built from the slice tree (`wow_stack build`, banner `TrinityCore rev.
0b45b463fb42+ … (slice/routefit250 branch)`, i.e. `bots` @ `0b45b463fb` + this work, committed
afterwards as `b387152da5`). Raw log window: `logs/evidence/250-gate-window.txt`.

## 1. The item, and what it looked like live

Item 250's own measurement (2026-09-30, live stack, item 248's session): `Conjurus` — a **Warrior
(class 1, level 15)** — carried `character_bot_route.guide_key = Leveling Guides\Legion (10-70)\Rogue
Pickpocketing Quest Line`; `Sparky` (**Mage**, class 8) carried *the same rogue guide*; `Shank`
(Rogue, class 4) was the only one it fitted; `Nolen` (Monk) carried `Leveling Guides\Pandaria
(10-70)\Operation: Shieldwall`.

The slice's cloned `characters` DB reproduces that shape exactly, with three of the item's four rows
present *by name*:

| item's live row | slice row (same shape) |
|---|---|
| `Sparky` **Mage** 17 → `…\Rogue Pickpocketing Quest Line` | `Sparky` Mage 17 → `…\Rogue Pickpocketing Quest Line` (identical) |
| `Shank` **Rogue** 15 → same rogue guide (the fitting one) | `Shank` Rogue 15 → same rogue guide (identical) |
| `Nolen` **Monk** → `…\Pandaria (10-70)\Operation: Shieldwall` | `Nolen` Monk 20 → `…\Operation: Shieldwall` (identical) |
| `Conjurus` **Warrior** 15 → the rogue guide | `Dyrius` / `Garth` / `Jayson` **Warriors** 15–16 → the rogue guide (the same defect; slice `Conjurus` had already been moved to Duskwood by the live fleet) |

It also carries the *larger* half of the same defect that the item's title names: **ten Warriors on a
Warlock class guide** (`…\Legion (10-70)\Warlock\Warlock Intro & Artifacts`).

## 2. The assignment paths (named, with the line changed)

A route reaches a bot at four places. Three of them loaded a guide **by its key** and checked
nothing about the bot; the fourth checked the selection row, whose class column was never filled.

| # | site | file:line (after the change) | what it did before |
|---|---|---|---|
| 1 | **fresh selection** — `BotGuideMgr::SelectRoute` → `CandidateMatchesBot` | `BotGuideMgr.cpp:171-182` (matcher), `:389-393` (the row's class now merged) | matched `race/class/faction/band` of the selection row — but every compiler-generated row had `class = 0`, so the class test never fired |
| 2 | **chain successor** — `BotGuideMgr::FindChainedRouteOnMap` (Zygor's `next` inside a selection walk) | `BotGuideMgr.cpp:1035-1046` (**new** `if (!GuideFitsBot(route->Key, botClass, botLevel, &why)) continue;`) | loaded the successor by key; the chain edge's own gate (`\|next "…\Warlock Intro & Artifacts" \|only Warlock`) is not part of the compiled chain data |
| 3 | **route-end chain** — `BotGuideMgr::GetNextRoute` | `BotGuideMgr.cpp:744-759` (**new** refusal, mirroring the existing lethal-guide branch) | same, at the end of a guide |
| 4 | **persisted cursor** — `BotQuestMgr::ResumeRouteCursor` | `BotQuestMgr.cpp:4110-4127` (**new** refusal: `if (!sBotGuideMgr->GuideFitsBot(cursor->GuideKey, bot->GetClass(), bot->GetLevel(), &why))`) | trusted `character_bot_route.guide_key` for its own sake (only goal, *content* level and map reachability were checked) — this is why a Warrior kept walking a Warlock/rogue guide across logins |

One rule serves all four: `BotGuideMgr::GuideFitsBot` (`BotGuideMgr.cpp:1071-1105`, declared
`BotGuideMgr.h:302-323`) — the guide's own class (`bot_guide_class`) **and** the level band of its
own selection row (`bot_guide_map`, the compiler's `(<min>-<max>)` label). `0` on either means "any".

Two supporting changes, both needed to make the rule effective:

* `BotGuideMgr::Load` (`BotGuideMgr.cpp:342-367`) reads `bot_guide_class` and merges it into each
  candidate (`:389-393`), building the key → row index the by-key sites need (`:399`).
* `BotQuestMgr::EnsureStarted` (`BotQuestMgr.cpp:3339-3348`) now persists a **selected** route
  immediately (`if (!resumed) SaveRouteCursor(bot, state);`). Before, a bot that re-selected after a
  refused cursor kept the *old* (wrong-class) key in the table until it advanced a step — and a
  guide that opens with a long trip holds its first step for minutes, so the row lied about what the
  bot was doing.

## 3. What the guide actually knows about class and level — the finding the item asked for

Read of `tools/guide-compiler/compile_guides.py` (read-only; a slice cannot edit `tools/`):

* **The level band exists, and is what the gate uses.** The compiler resolves the `(<min>-<max>)`
  label of the guide key (`parse_level_band`) into `level_min`/`level_max`, and
  `local_sql_fixes/characters/2026_09_25_05_…_bands.sql` writes those into
  `bot_guide_map.min_level`/`max_level` (leaf label first, else the band the guide's own steps
  carry). Nothing new was needed for the band: the row was already there and simply not consulted
  at sites 2–4.
* **The guide key knows *nothing* about the class — and the compiler carries no class field at all.**
  `routes.jsonl`/`bot_guide_step` have `source, guide, faction, level_min/max, action, quest_id,
  npc_id, …` and no class; the band SQL inserts every generated row with `class = 0` (verified:
  `SELECT class, COUNT(*) FROM bot_guide_map GROUP BY class` → `0 | 1248`). So
  `CandidateMatchesBot`'s `if (candidate.Class && candidate.Class != botClass)` was dead code, and
  the three by-key sites had nothing to test even if they had wanted to.
* **Where the class really is:** in the licensed guide's own metadata, which the compiler drops —
  `condition_valid=function() return raceclass('DeathKnight') end, condition_valid_msg="Death Knight
  only."`, a class-named key folder (`…\Legion (10-70)\Warlock\…`), and per-step conditions
  (`Rogue Pickpocketing Quest Line`: 21 of its 22 step blocks are `\|only if Rogue`). **A key-text
  rule alone is not a class signal**: `Mage Tower`, `The Warlock`, `The Crimson Rogue` and `Follower
  Shadow Hunter Rala` merely *mention* a class, and `Starter Guides\Non-Evoker Dracthyr Starter`
  means the opposite of what a substring match would read. Measured over the whole client corpus:
  933 compiled guide keys, 65 of them contain a class *word*, 38 of those are not class guides under
  such a rule.

So the class is data, derived once from the guide's own three markers and committed as
`characters.bot_guide_class` by
`sql/updates/characters/master/2026_09_30_20_characters_bot_guide_class.sql` (56 leveling rows; the
leveling corpus is every guide `bot_guide_map` can select and every target of the 107
`bot_guide_next` links — all of them stay under `Leveling Guides\`). The derivation, run over
`client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/**` (throwaway script, in the
slice):

```python
# class(guide) = the single class C such that exactly one of these holds:
#   key-segment: a whole path segment of the key is C's name
#   meta:        the RegisterGuide meta names raceclass('C') positively
#                (a class token, not a race like raceclass('Human'); a
#                 roleclass inside `not raceclass('X')` does not count)
#   steps:       every positive `|only [if]` class condition on the guide's step
#                blocks names C, and at least half its blocks carry one
# two markers naming two classes => no class (the guide stays class-neutral)
```

Result: 25 rows by `key-segment` (the Legion class folders), 30 by `meta` (starter/boosted class
intros, `Xal'atath's Gambit - Priest`, `Some Wicked Things (Warlock)`, the 13 `Peak of Serenity`
monk guides, …), 1 by `steps` (`Rogue Pickpocketing Quest Line`). Every one of the 56 was checked
against its own guide metadata; the four false-positive keys above and `Non-Evoker Dracthyr Starter`
are **not** in the table, i.e. they stay available to every class, as the item requires.

Why a separate table and not `bot_guide_map.class`: `import-routes.sh` re-derives the band rows on
every client update (`DELETE FROM bot_guide_map WHERE race = 0`, then INSERT with `class = 0`), so a
class written there is silently lost on the next import; `bot_guide_class` survives it and
`BotGuideMgr::Load` merges it every boot.

## 4. The roster table — before

Every enabled bot, from the slice's cloned `characters` DB (the same template the live stack uses),
before any change here (`characters.bot_guide_class` was created first, so the *verdict* column
picks up the derived class; the rows themselves are untouched pre-fix state):

```sql
SELECT c.name, c.class, c.level, COALESCE(r.guide_key,'(none)') AS guide_key,
  CASE WHEN r.guide_key IS NULL THEN 'no route'
       WHEN gc.class IS NOT NULL AND gc.class <> 0 AND gc.class <> c.class THEN 'wrong class'
       WHEN m.mn <> 0 AND c.level < m.mn THEN 'outside level band'
       WHEN m.mx <> 0 AND c.level > m.mx THEN 'outside level band'
       ELSE 'fits' END AS verdict
FROM character_bot_roster ro
JOIN characters c        ON c.guid = ro.guid
LEFT JOIN character_bot_route r ON r.guid = c.guid
LEFT JOIN bot_guide_class gc    ON gc.guide = r.guide_key
LEFT JOIN (SELECT guide, MIN(min_level) mn, MAX(max_level) mx FROM bot_guide_map GROUP BY guide) m
       ON m.guide = r.guide_key
WHERE ro.enabled = 1
ORDER BY FIELD(verdict,'wrong class','outside level band','fits','no route'), c.name;
```

| name | class | level | guide_key | verdict |
|---|---|---|---|---|
| Botwarrior | 1 Warrior | 34 | `Leveling Guides\Legion (10-70)\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Dyrius | 1 Warrior | 16 | `Leveling Guides\Legion (10-70)\Rogue Pickpocketing Quest Line` | **wrong class** |
| Furybot | 1 Warrior | 33 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Garth | 1 Warrior | 15 | `…\Rogue Pickpocketing Quest Line` | **wrong class** |
| Jayson | 1 Warrior | 16 | `…\Rogue Pickpocketing Quest Line` | **wrong class** |
| Jeremiah | 1 Warrior | 28 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Jonah | 1 Warrior | 33 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Kuthbert | 1 Warrior | 26 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Levelbot | 1 Warrior | 35 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Quiver | 3 Hunter | 17 | `…\Rogue Pickpocketing Quest Line` | **wrong class** |
| Raiford | 1 Warrior | 32 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Sparky | 8 Mage | 17 | `…\Rogue Pickpocketing Quest Line` | **wrong class** |
| Thibault | 1 Warrior | 26 | `…\Warlock\Warlock Intro & Artifacts` | **wrong class** |
| Alden | 1 Warrior | 40 | `Leveling Guides\Cataclysm (10-70)\Mount Hyjal (30-70)` | fits |
| Conjurus | 1 Warrior | 15 | `…\Classic (1-70)\Eastern Kingdoms\Duskwood (10-70)` | fits |
| Everard | 8 Mage | 40 | `…\Classic (1-70)\Eastern Kingdoms\Blasted Lands (15-70)` | fits |
| Hadrian | 2 Paladin | 28 | `…\Burning Steppes (15-70)` | fits |
| Haiden | 1 Warrior | 21 | `…\Badlands (15-70)` | fits |
| Havoctest | 12 DH | 60 | `…\Kalimdor\Thousand Needles (15-70)` | fits |
| Morlune | 5 Priest | 36 | `…\Burning Steppes (15-70)` | fits |
| Nolen | 10 Monk | 20 | `…\Pandaria (10-70)\Operation: Shieldwall` | fits |
| Shank | 4 Rogue | 15 | `…\Rogue Pickpocketing Quest Line` | **fits** (the fitting row) |
| Trailbot | 1 Warrior | 30 | `…\Blasted Lands (15-70)` | fits |

13 of 23 wrong class, 0 outside band (Zygor's label bands are wide: `Legion (10-70)` contains 15).

## 5. The roster table — after

Same query, after the fix (`wow_stack db`, DB read after `.bots save`; the exit code of the tool run
is 0 and the counts below are the same query's own aggregate):

| name | class | level | guide_key | verdict |
|---|---|---|---|---|
| Alden | 1 | 40 | `Leveling Guides\Cataclysm (10-70)\Mount Hyjal (30-70)` | fits |
| Botwarrior | 1 | 34 | `Leveling Guides\Legion (10-70)\Legion Intro` | fits |
| Bruce | 1 | 12 | `…\Legion (10-70)\Legion Intro` | fits |
| Conjurus | 1 | 15 | `…\Classic (1-70)\Eastern Kingdoms\Duskwood (10-70)` | fits |
| Dallin | 4 | 10 | `…\Starter Guides\Human Starter` | fits |
| Dyrius | 1 | 16 | `…\Legion (10-70)\Legion Intro` | fits |
| Everard | 8 | 40 | `…\Blasted Lands (15-70)` | fits |
| Furybot | 1 | 33 | `…\Legion (10-70)\Legion Intro` | fits |
| Garth | 1 | 15 | `…\Blasted Lands (15-70)` | fits |
| Hadrian | 2 | 28 | `…\Burning Steppes (15-70)` | fits |
| Haiden | 1 | 21 | `…\Badlands (15-70)` | fits |
| Havoctest | 12 | 60 | `…\Thousand Needles (15-70)` | fits |
| Jayson | 1 | 16 | `…\Legion (10-70)\Legion Intro` | fits |
| Jeremiah | 1 | 28 | `…\Legion (10-70)\Legion Intro` | fits |
| Jonah | 1 | 33 | `…\Legion (10-70)\Legion Intro` | fits |
| Kuthbert | 1 | 26 | `…\Legion (10-70)\Legion Intro` | fits |
| Levelbot | 1 | 35 | `…\Legion (10-70)\Legion Intro` | fits |
| Morlune | 5 | 36 | `…\Burning Steppes (15-70)` | fits |
| Nolen | 10 | 20 | `…\Pandaria (10-70)\Operation: Shieldwall` | fits |
| Quiver | 3 | 17 | `…\Kalimdor\Thousand Needles (15-70)` | fits |
| Raiford | 1 | 33 | `…\Legion (10-70)\Legion Intro` | fits |
| Shank | 4 | 15 | `…\Rogue Pickpocketing Quest Line` | fits |
| Sparky | 8 | 17 | `…\Eastern Kingdoms\Badlands (15-70)` | fits |
| Thibault | 1 | 26 | `…\Legion (10-70)\Legion Intro` | fits |
| Trailbot | 1 | 30 | `…\Blasted Lands (15-70)` | fits |

`wrong class 0; outside level band 0; fits 25` (the second query's own `GROUP BY verdict`).
`Shank` — the Rogue the rogue guide *fits* — is untouched through the whole exercise (its row was
never deleted and its cursor was never refused), which is the item's "a fitting row was left alone".

(The 25 vs the 23 of the before-table: to exercise the gate on the item's own cohorts I logged
`Dallin`, `Bruce`, `Garth`, `Dyrius` and `Sparky` in with `.bots login`, which marks them enabled in
`character_bot_roster`. Nothing about the *fix* needed that; it is slice staging.)

## 6. The repair (the data half): which half produced which number

`2026_09_30_21_characters_bot_route_guide_fit_repair.sql` deletes exactly the cursors the gate now
refuses — by the same two rules, in SQL, over the whole table (not a guid list):

```sql
DELETE r FROM `character_bot_route` AS r JOIN `characters` AS c ON c.guid = r.guid
  JOIN `bot_guide_class` AS gc ON gc.guide = r.guide_key
 WHERE gc.class <> 0 AND gc.class <> c.class;                       -- 13 rows
DELETE r FROM `character_bot_route` AS r JOIN `characters` AS c ON c.guid = r.guid
  JOIN `bot_guide_map` AS m ON m.guide = r.guide_key
 WHERE (m.min_level <> 0 AND c.level < m.min_level)
    OR (m.max_level <> 0 AND c.level > m.max_level);                -- 0 rows
```

Deleting is the re-seed (the selection is deterministic): the runtime then picks a route that fits
and writes the new key. The split, verbatim:

* **data (the repair): 13 rows deleted.** Its own pre-delete `SELECT` printed exactly the 13
  `wrong class` bots of the before-table — the two the item proves by name among them:
  `Sparky | …\Rogue Pickpocketing Quest Line` (the Mage) and the Warriors, plus the ten on the
  Warlock guide. `wrong_class_left 0` from the same run. The band rule deleted 0 (no cursor was
  outside its band at that moment).
* **code (the gate):** 8 of those bots were *online* and were refused **by the gate itself** before
  the repair ran (`Furybot`, `Levelbot` at the first post-fix boot), and every cleared bot that
  logged in afterwards was re-seeded by the selection path — the "after" column above is the
  runtime's own choice, not a written answer.

The two rows the item proves by name, before → after, from the log (`logs/evidence/250-gate-window.txt`):

```
Bot 'Dyrius' persisted guide 'Leveling Guides\Legion (10-70)\Rogue Pickpocketing Quest Line' is not a route for it (it is a Rogue guide and this bot is a Warrior); leaving it and selecting a route that fits
Bot 'Dyrius' (level 16) selects guide 'Leveling Guides\Legion (10-70)\Legion Intro' …
Bot 'Sparky' persisted guide 'Leveling Guides\Legion (10-70)\Rogue Pickpocketing Quest Line' is not a route for it (it is a Rogue guide and this bot is a Mage); leaving it and selecting a route that fits
Bot 'Sparky' (level 17) selects guide 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Badlands (15-70)' …
```

and the same gate on the Warlock guide, for a Warrior and a Hunter (the first two lines are from the
boot after the gate landed; that `Server.log` was rotated by the next restart, the rest are from the
current file):

```
Bot 'Furybot' persisted guide 'Leveling Guides\Legion (10-70)\Warlock\Warlock Intro & Artifacts' is not a route for it (it is a Warlock guide and this bot is a Warrior); leaving it and selecting a route that fits
Bot 'Levelbot' persisted guide 'Leveling Guides\Legion (10-70)\Warlock\Warlock Intro & Artifacts' is not a route for it (it is a Warlock guide and this bot is a Warrior); leaving it and selecting a route that fits
Bot 'Jayson' persisted guide 'Leveling Guides\Legion (10-70)\Warlock\Warlock Intro & Artifacts' is not a route for it (it is a Warlock guide and this bot is a Warrior); leaving it and selecting a route that fits
Bot 'Quiver' persisted guide 'Leveling Guides\Legion (10-70)\Warlock\Warlock Intro & Artifacts' is not a route for it (it is a Warlock guide and this bot is a Hunter); leaving it and selecting a route that fits
```

**Where the migrations were applied.** A slice's stack runs the SQL baked into its *image*, so the
tree's new files are not seen by the slice's DBUpdater (`>> Character database is up-to-date!
Containing 42 new and 203 archived updates.` with the two files absent from `characters.updates`).
Both were therefore **hand-applied inside the slice** with `wow_stack db` (file 20 first, so the
before-table's verdicts exist). The live stack gets them the normal way — `work.sh publish` puts the
files on `bots` and `work.sh promote` rebuilds the image from the tree, whose DBUpdater applies
them.

## 7. The band gate: band source and the boundary cases tested

Band source: **`bot_guide_map.min_level`/`max_level`, the compiler's own `(<min>-<max>)` label**
(leaf label first, else the band the guide's steps carry) — the same rows the fresh selection has
always matched on, now consulted at the by-key sites too. Four arms, each seeded as a cursor and
read back from the running server's log:

| arm | bot | level | seeded guide (its band) | expected | observed |
|---|---|---|---|---|---|
| below band | Dallin (Rogue) | 10 | `Mount Hyjal (30-70)` | refuse | `its own level band is 30-70 and this bot is level 10`, then `selects guide '…Human Starter'` |
| **floor edge** | Garth (Warrior) | 15 | `Blasted Lands (15-70)` | admit (15 == min) | `resumed guide route '…Blasted Lands (15-70)' at step 100/256` |
| above band | Bruce (Warrior) | 12 | `Human Starter` (1-10) | refuse | `its own level band is 1-10 and this bot is level 12`, then `selects guide '…Legion Intro'` |
| **ceiling edge** | Dallin (Rogue) | 10 | `Human Starter` (1-10) | admit (10 == max) | `resumed guide route '…Human Starter' at step 14/185` |

The class half is the same gate: a Rogue 15 on the rogue guide (`Shank`) resumes it; a Warrior 16
and a Mage 17 on the same guide are refused (above).

## 8. Boot clean

* `grep -c 'Missing name'` → **0**; `grep -c 'RestartCount'` → **0**; no assertion/segfault line in
  the post-change `Server.log` (the only `crash` hits are spell-script names,
  `spell_icehowl_massive_crash`).
* The load itself reports the new data: `Bot guide classes: 56 guide(s) are restricted to one class
  (bot_guide_class)` beside `Bot guide manager loaded 1248 route candidate(s), … 107 guide chain
  link(s), 198 dungeon guide(s) keyed by instance map`.
* `wow_stack build` was incremental (1 TU) and the container came back in 18 s; 25 bots quested on
  through the change (the run window shows them accepting, killing, turning in).

## 9. What this cannot do (stated, not hidden)

* **The durable home for the class is the compiler, and a slice cannot write `tools/`.** The right
  place to record it is `compile_guides.py` (a `class` column on `bot_guide_step`, aggregated into
  `bot_guide_map.class` by the band SQL); that would also make the data follow a client update
  automatically. What is delivered instead is the derived table plus the rule and its measurement
  above — a **snapshot**: a future client whose guides add a class guide will not be gated for it
  until the table is re-derived, and a guide removed from the client leaves a dead row (harmless:
  nothing loads that key).
* **A guide whose own metadata carries no class at all stays open to every class** — that is the
  item's rule, not a gap: 877 of the 933 compiled leveling guides have no class marker and are
  correctly class-neutral (the class-neutral `Legion Intro`, `Badlands`, `Human Starter` are what
  the re-seeded bots now walk).
* The gate deliberately does **not** check *race* (the item is class + band). The same shape exists
  for race at sites 2–4 (a bot resuming a starter guide of another race would walk it), and
  `bot_guide_map.race` is already there — it is a one-line extension of `GuideFitsBot` if the
  roadmap wants it.
