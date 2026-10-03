# RoleplayCore-12.1-ulatek — reference findings (the Urlatek content pack)

**Requested:** 2026-10-01 — *"analyze `third-party-cores/RoleplayCore-12.1-ulatek` thoroughly, find what it
has that our project doesn't, and what it would take to port or migrate it. It seems to be a content
patch."*
**Clone:** `third-party-cores/RoleplayCore-12.1-ulatek/` (gitignored, read-only reference —
`.gitignore:68`; branch `port/urlatek-12.1`, HEAD `77d44b53`).
**Status:** analysed. Nothing ported, nothing of ours edited except this file.
**Sibling:** `docs/third-party-cores/roleplaycore-findings.md` audits `third-party-cores/RoleplayCore/`
(KamiliaBlow/RoleplayCore). **This tree is a superset of that one** — read that report first, it is not
repeated here (§5 only records the deltas).

**Verdict labels** (same vocabulary as `roleplaycore-findings.md`): **portable data** · **needs
validation** · **needs their C++** · **not applicable** · **conflicts with our series**.
**Evidence convention:** every path, count and quoted line was measured with `git`/`grep` against the two
trees; judgement is marked `[INFERENCE]`. Our side is `trinitycore/` at `origin/master` `edabc454`
(2026-09-28) and the `bots` branch `c2a5cb9ff9` (2026-10-01); theirs at `4444bb04` (baseline) and
`77d44b53` (HEAD).

---

## 0. The short answer

Not a content patch. It is **a full server fork (RoleplayCore, already analysed) plus a ~305 000-line
content-and-engine port on top of it**, done by a Korean private server ("Urlatek") on Windows/MSVC.

```
$ git -C third-party-cores/RoleplayCore-12.1-ulatek diff --shortstat 4444bb04 77d44b53
 1366 files changed, 305700 insertions(+), 829 deletions(-)
 $ ... --name-status 4444bb04 77d44b53 | awk '{print $1}' | sort | uniq -c
 1294 A    72 M
 $ git -C ... diff --shortstat 4444bb04 77d44b53 -- src
 753 files changed, 235587 insertions(+), 829 deletions(-)
 $ ... --numstat --diff-filter=M 4444bb04 77d44b53
  3838 insertions  829 deletions                              # the 72 modified files only
 $ git -C ... diff --numstat --diff-filter=A 4444bb04 77d44b53 -- sql/custom | awk '{a+=$1} END{print a}'
  68090
```

| | files | lines |
|---|---|---|
| `src/server/scripts/Custom/**` at HEAD | 593 (.cpp/.h) | **216 034** |
| — of which `Custom/EncounterBatch/` | 607 (309 `.cpp` + 251 `.h` + 47 `.md`) | ~183 080 (`find -exec cat \| wc -l`) |
| `sql/custom/**` | 546 on disk / 544 tracked | 79 525 (`find -exec cat \| wc -l`; port-added 68 090) |
| `doc/encounter-integration/**` | 79 | 1 676 |
| port-modified core/stock files | 72 | +3 838 / −829 |

What it buys that we do not have, in one line each:

1. **Restored raid/dungeon encounters across Cataclysm → Midnight** (`EncounterBatch`: 309 `.cpp`, 251
   headers, 47 markdown notes; **307 `boss_urlatek_*` AI classes**, 803 distinct
   `RegisterCreatureAI` targets, 196 `AddSC_*` entry points of which 117 are zone-level), written as a
   header-only `BossAI` framework + per-boss data tables.
2. **Approach scenes / entrance staging** — 120 headers (`ApproachScene*`/`*Entrance*`) + a `PlayerScript`, out of combat, state held in
   a new `InstanceScript` introduction API.
3. **Timed boss combat dialogue** — a new `BossCombatDialogue` subsystem wired into `CreatureTextMgr`.
4. **A sparse overflow index for DB2 storage** (`DB2IndexTable.h`) so hotfix rows outside a DB2 file's
   dense id range can be loaded at all.
5. **BossRush** (custom instance, 41/43 rounds), **Mythic+** (1 276 lines), **battle companions**
   (139 NPC companions with tank/heal/dps roles), a **`.customnpc`/`.display`/`.effect` roleplay layer**,
   and `Instance.FreshOnStartup`.
6. The whole **RoleplayCore base** we already decided about (Eluna, Role Play, Club Finder, Perks,
   CoreExtended) — §5.

What it costs: §7. The honest headline is that **the *content* is portable and cleanly licensed, the
*data binding* is not** — the 68 090 SQL lines drive the C++ by `UPDATE creature SET ScriptName` against
their own world-DB rows, and three tables the runtime reads have no DDL anywhere in the repo.

---

## 1. Provenance and licence

| Field | Value |
|---|---|
| Origin | the private server `C:\Urlatek` (Korean; `docs`/handoff files are Korean, `_KO.md`) |
| Git identity | `Urlatek <rollerbay@naver.com>` (6 commits) and `Codex <codex@local.invalid>` (4) — **synthetic history**: `4444bb04` is a *root* commit (23 707 files, 25.6 M insertions), no parents; all 10 objects were written on 2026-10-01 (`git reflog`), author dates preserved from the source repo (2026-09-07 / 09-22 / 10-01) |
| Relationship to `RoleplayCore/` | the baseline's `sql/custom` tree hash is **identical** to `RoleplayCore master` (`31d6aee351e41c5a6355c82a40491c0f7cf88127`); `src` path-set differs by 9 files (Archaeology ×6, `GuildRenameMgr.{h,cpp}`, `worldboss_julak_doom.cpp`, `serpent_shrine.cpp`, `spell_archaeology.cpp` — all RoleplayCore-only), 164 of 2 475 common paths differ in blob. `[INFERENCE]` the baseline is RoleplayCore checked out around 2026-09-05 with Urlatek's own edits, not a RoleplayCore commit |
| Upstream base | newest `sql/updates/world/master/2026_09_05_00_world.sql`, `hotfixes 2026_09_01`, `auth 2026_09_02` → **~2026-09-05**, ~3.5 weeks behind our `edabc454` (2026-09-28/10-01) |
| Licence | the new content files carry an explicit `/* GPL-2.0-or-later. … */` header (e.g. `EncounterBatch/legion_antorus.cpp:1`); the tree is otherwise GPLv2 like ours. **Exception:** vendored **Eluna is GPLv3** (`LuaEngine/**`, 26 351 lines) — the same blocker item 53 already ruled on |
| Toolchain | Windows / Visual Studio 2026 / `RelWithDebInfo` `worldserver.exe`; plain CMake, so nothing structural stops a Linux build |
| Windows artifacts | `sql/DoomCore/world/evoker_spell_fixes.sql` has a **trailing U+200E (LRM)** in its filename (`ls \| cat -A` → `…sqlM-bM-^@M-^N`) — breaks naive tooling and shell globs |
| Bots | **none.** No `src/server/game/Bots`; consistent with `playerbots-findings.md:135` ("RoleplayCore: no bot system at all") |

---

## 2. Shape of the delta

`4444bb04` is *"Baseline: Urlatek 12.1 source before custom feature port"* — i.e. RoleplayCore at ~2026-09-05.
`HEAD` is that baseline plus the 9 port commits. Everything in §3/§4 is the port; everything in §5 is the
RoleplayCore inheritance.

Areas touched by the **port** (all measured):

| Area | A | M | what |
|---|---|---|---|
| `src/server/scripts/Custom/EncounterBatch/` | 607 | 2 | the encounter framework + per-boss TUs + generated tables |
| other `src/server/scripts/**` | ~24 | 32 | new files in stock zone dirs (`Kalimdor/Firelands`, `Zandalar/Uldir`, …) and edits to **stock encounter scripts + loaders** |
| `src/server/game/**`, `src/common/**`, `src/server/shared/**` | 4 new | 36 | the core APIs + fixes of §4 |
| `sql/custom/**` (+ `sql/custom/hotfixes`) | 522 | 0 | encounter/entrance/visual data |
| `doc/encounter-integration/patch80-sql/` | 79 | 0 | per-boss Korean handoffs + opt-in binding SQL drafts |

`sql/old/**` (4.1 GB, 20 224 files) is stock TrinityCore's per-expansion archive — **the same directory our
`bots` branch deleted**; it is noise here and every pointer in it is already gone from our tree.

---

## 3. The content pack

### 3.1 `Custom/EncounterBatch/` — 607 files, ~183 000 lines

A hand-authored port, not a dump: **54 files are generator output** (`*.generated.h`, header
`// Generated from EncounterBatchNN/profile.json; do not edit by hand.`) holding only `inline constexpr`
tables; the other ~506 code files are authored.

Layered as: `EncounterGameplay.h` (pure helpers) → `EncounterRuntime.h`
(`struct Battle{Map,Entry,Index,Encounter,Spawn,Script}`, `struct Rotation{Event,Spell,First,Repeat}`,
`struct Boss : BossAI` with the lifecycle, `EventMap` scheduling, threat-filtered `Targets()`,
`Apply/Hit/Pause/Resume/Clear`) → 52 per-zone `*Runtime.h` (add `Clock`/`Energy`/`Owned`/`Patches`/`Lanes`
and the hook set `Rotation/OnStart/OnTick/OnCast/OnDamage/OnAddTick/OnAddDied/OnAddSpell/OnLaneHit/OnHeal/
OnClear`) → ~150 per-boss `.cpp`, each ending in `AddSC_<boss>() { RegisterCreatureAI(...); }` →
`EncounterDepth.h`/`KitVoice.h`/`SceneLooks.h` (voice + energy-bar presentation) and
`PortedCastRuntime.h` (cast-completion continuations parked in stock `Spell::m_customArg`).

Registration is the ordinary TrinityCore chain and needs **no CMake change**: `GetScriptModuleList`
enumerates `src/server/scripts/*` as modules, `CollectAndAddSourceFiles` globs them, and the generated
`ScriptLoader` calls `AddCustomScripts()` — which in our tree is the empty stub
(`trinitycore/src/server/scripts/Custom/custom_script_loader.cpp:22`). 117 zone-level `AddSC_urlatek_*`
calls in that loader dispatch to the 196 `AddSC_*` definitions inside `EncounterBatch/` (442 definitions
across the whole `Custom/` module).

Coverage (file counts by filename prefix): Cata 15, MoP 16, WoD 11, Legion 10, BfA 16, SL 12,
DF 12, TWW 7, Midnight 12, plus `NerubarPalace`, `VenomousAbyss`, `Sporefall`, `AltarOfFangs`,
`MidnightDungeons`, `MidnightRaids`, `BfaCompletion`, `ApproachLines`. Script names `boss_urlatek_*`,
custom spawn/entry ids in `9121xxxxx`/`9122xxxxx`/`9123xxxxx` (281 distinct in the port SQL) and
`3000xxxxxxxx`. Measured: **307 `struct boss_urlatek_*` AI classes** and **803 distinct
`RegisterCreatureAI` targets** (multi-body encounters register several per encounter) across the 117
zone aggregators.

The files carry unusually good provenance headers, e.g. `legion_antorus.cpp:1-16` states which of the
eleven encounters had no real AI ("`unreg`", "`legacy_safe_boss`", "`safe_uwow_*`") and which sources the
timers were taken from (`uwow`, `SL91`, `TCM`), with spells re-verified against 12.1 DB2. 47 `NOTES_*.md`
sit beside the code.

### 3.2 Approach scenes / entrances — 120 headers + `approach_lines.cpp`

`ApproachScene*.h` (50) plus `*Entrance*.h`/`*EntranceData.h` (`ls ApproachScene*.h *Entrance*.h
*EntranceData.h` = 120 total), driven by
`approach_lines.cpp` (1 120 lines, a `PlayerScript`) and `ApproachLines.generated.h` (288 lines of dense
`Row`/`Step` staging data). Out-of-combat dialogue/pose staging for raid and dungeon entrances.
`[INFERENCE]` this is the same problem as our item 240 (the vanished 47-map `lfg_dungeon_template`
entrance rows) and item 205 (dungeon entrance teleports) solved a completely different way — by scripting
a scene per entrance instead of by data rows; worth reading as an alternative design, not as a patch.

### 3.3 BossRush — `Custom/BossRush/`, 6 files, 1 633 lines

Standalone instance, map `2594`, 41 normal / 43 hard rounds, escalating health, gossip controller +
6 mercenary archetypes + hard-mode-only bosses. Reads a world table `boss_rush_wave` and **degrades to a
3-round fallback if it is missing**. Zero overlap with `EncounterBatch`.

### 3.4 Battle companions — `battle_companion_bots.cpp` (1 627) + `battle_companion_kits.h` (591)

139 named NPC companions (entries `9401000`–`9401138`, roles Tank/Melee/Ranged/Caster/Healer), a
`.companion`-style command surface, catch-up movement bands, and a `Urlatek.Companion.MaxActive` cap
(default 25, hard cap 40). `[INFERENCE]` this is the fork's **substitute for a player-bot system**: the
encounter scripts are written to be completed by NPC companions (the Kil'jaeden handoff explicitly counts
"NPC 동료" as circle-soakers and rune/hand responders). Our `bots` branch is a strictly stronger answer to
the same need, but the *encounter* side of their design — assuming the group may be NPCs — is worth
reading when we take bots into these raids.

### 3.5 The rest of the port's `Custom/`

`legacy_safe_boss.cpp` (1 856), `safe_mini_bfa_sl_bosses_refined.cpp` (10 373),
`safe_mini_uwow_mop_to_legion_bosses_refined.cpp` (15 611), `MythicPlus/custom_mythic_plus.cpp` (1 276),
`urlatek_gm_commands.cpp`, `urlatek_instance_scaling.cpp`, `existing_instance_mapping.cpp`,
`instance_wayfinder.cpp` (a `.wayfinder` teleport command reading a table that does not exist in the
repo), `custom_raid_boss_summon.cpp`, `urlatek_121_instances.cpp`. Plus 7 compat headers at
`src/server/scripts/` root — of which `uwow_spp_compat.h` is a **787-line macro shim**
(`#define getVictim GetVictim` …) that exists only to let UWOW/SPP-derived code paste in unchanged, and
`PostLegionSafeBossAI.h` is a 3 881-line ability dispatcher used by `legacy_safe_boss.cpp` alone.

---

## 4. What it needs from the core (the 72 modified files)

### 4.1 The four APIs the content actually calls

Verified absent from our tree (`grep -rl … trinitycore/src` → 0 files each) and present in theirs:

| API | ulatek file | use count | size |
|---|---|---|---|
| `InstanceScript::IsIntroductionDone/MarkIntroductionDone/GetIntroductionState/SetIntroductionState` + `struct InstanceIntroductionState` | `game/Instances/InstanceScript.h` | **48 files** | +25 |
| `CreatureTextMgr::SendSceneChat(Creature*, uint8, …)` | `game/Texts/CreatureTextMgr.{h,cpp}` | 8 files | +57/−2 |
| `CreatureTextMgr::SendChat(…, bool combatDialogue)` — a 12th parameter (ours has 11) | same | — | (above) |
| `Creature::GetCombatDialogue()` → `BossCombatDialogue::ExternalSpeech` | `game/Texts/BossCombatDialogue.{h,cpp}` **new**, `Texts/CombatDialogueTimeline.h` **new**, `Entities/Creature/Creature.{h,cpp}` | 7 files | 296 new + 59 |

Two more that the *scripts* need but are one-liners:

* `EventMap.h` **+4**: `ScheduleEvent/RescheduleEvent(…, uint32 …)` overloads. Ours takes
  `Milliseconds`; the ported scripts pass integer literals.
* `AggressorAI::CanAIAttack` override (`CombatAI.{h,cpp}` +16) — the scenery fix the commit message
  names ("stop scenery creatures from engaging"). It reads `me->HasInvisibleModel()`, **another API the
  same port adds** (`Creature.{h,cpp}`, absent from our tree) — so the two move together or not at all.
  **It also carries a crash:** `AggressorAI::UpdateAI`'s new guard calls `CanAIAttack(nullptr)`, which is
  *virtual*, and two in-tree AIs derive from `AggressorAI` and dereference that argument without a null
  check — `npc_pet_dk_bloodworm` (28017) and `npc_pet_dk_risen_ghoul` (26125), both
  `if (owner && !target->IsInCombatWith(owner))` at `Pet/pet_dk.cpp:43`/`:123`. For a real summoned pet
  `owner` is non-null, so `Unit::IsInCombatWith` (`Unit.h:1071`) runs a member read on a null `this` once
  per pet tick. `[VERIFIED 2026-10-01, found by the item-320 review]` — the fix is the qualified
  non-virtual call `AggressorAI::CanAIAttack(nullptr)`.
  The `ScriptedCreature.h +2` in the same commit is a different, unrelated one-liner
  (`ScriptedAI::DoMeleeAttackIfReady()` forwards to `me->DoMeleeAttackIfReady()`).
* `PlayerScript::OnUpdate` is **not upstream at all** — it is a **RoleplayCore** addition
  (`RoleplayCore/src/server/game/Scripting/ScriptMgr.h:1336`, verified `grep` → 0 hits in our tree, and
  `Scripting/**` is *not* in the port's 72 modified files, i.e. it is already in their baseline). The
  `Player.cpp` hunk that calls `sScriptMgr->OnPlayerUpdate(...)` (5 lines) only works with that
  declaration; the other ~98 inserted `Player.cpp` lines are the item-schema shift of §4.2.
* `#include "../../KulTiras/BfaEncounterRepair.h"` at `EncounterRuntime.h:4` — the file does not exist in
  our tree and its contents are never referenced; dropping the include works.

### 4.2 Independent engine work the port also carries

| what | files | size | class |
|---|---|---|---|
| DB2 sparse overflow index | `shared/DataStores/DB2IndexTable.h` **new (143)**, `DB2Store.{h,cpp}`, `DB2DatabaseLoader.{h,cpp}`, `common/DataStores/DB2FileLoader.cpp` | ~+180/−120 | **core-engine** — without it a DB2 file cannot hold rows outside its dense id range, which is exactly what custom hotfix rows (their `hotfix_data` ids `2026091905`, UniqueIds `912195xx`) need |
| `Instance.FreshOnStartup` | `worldserver.conf.dist` +9, `Instances/InstanceLockMgr.cpp` +10, `Maps/MapManager.cpp` +24 | +43 | feature; default `0`, startup-only |
| **`item_instance_modifiers` extension** | `CharacterDatabase.cpp` (+1 column in `SelectItemInstanceContent`, `CHAR_INS_ITEM_INSTANCE_MODIFIERS`), `Entities/Item/Item.{h,cpp}`, `ItemBonusMgr.cpp` — and, as its *consequence*, the index bumps in `Guilds/Guild.cpp` (54→57 / 53→56), `GuildMgr.cpp` (52→55) and `Player.cpp` | +339 + the index hunks | **a schema feature, not a fix** — the port adds `craftingModifiedStat1`, `craftingModifiedStat2`, `forcedItemLevel` to `item_instance_modifiers`; our `characters_database.sql:3276` has only `itemGuid, fixedScalingLevel, artifactKnowledgeLevel`, so **every index hunk is DB-coupled and must not be ported by itself** |
| `AsyncAcceptor` accept/close race | `common/network/AsyncAcceptor.h` | +54/−10 | **stability fix** — `shared_ptr<AcceptState>` replaces `atomic<bool> _closed`; "a pending accept must own a socket on the listener context" |
| `TraitHandler` retry | `game/Handlers/TraitHandler.cpp` | +10 | bug fix (re-validate after `UnspentTalentPoints`) |
| Lua stacking/iterator hardening | `LuaEngine/{BindingMap,LuaEngine,ElunaMgr}.cpp` | +22/−6 | only matters if Eluna is ever taken (§5) |

**Correction (2026-10-01, second pass).** An earlier draft of this section described the
`Guild.cpp`/`GuildMgr.cpp`/`CharacterDatabase.cpp` hunks as "Guild/ClubFinder response fixes
('echoing `GetGUID()` makes the client drop the response')". That is wrong: the full
`git diff -U2 4444bb04 77d44b53` for those three files is **only** the `item_instance_modifiers`
extension of the row above — `Guild.cpp` 2+2 lines (field indices 56→57, 55→56), `GuildMgr.cpp` 3+4
(a comment and one index), `CharacterDatabase.cpp` 2+2 (the `SelectItemInstanceContent` macro and the
`INSERT`). No response/echo fix exists in the port. The errant claim came from the commit message of
`845b6369`, not from the diff.

### 4.3 How cleanly it applies — the controlled measurement

`git rev-parse 4444bb04:<path>` vs our tree, for each of the 72 modified files:

```
vs origin/master edabc454 :  40 IDENTICAL-BASE · 28 DRIFTED-BASE · 4 ABSENT
vs bots c2a5cb9ff9        :  40 IDENTICAL-BASE · 28 DRIFTED-BASE · 4 ABSENT
```

The 4 absent are the Eluna trio (`game/LuaEngine/{BindingMap.h,LuaEngine.cpp,ElunaMgr.cpp}`) and
`scripts/Custom/spell_dragonriding.cpp` — RoleplayCore-only paths, so they are *additions* to us, §5.
So **40 of 72 files have a byte-identical base** — their port hunks apply directly. The 28 that drifted
are upstream movement in our 3.5-week lead, and **10 of those 28 are files our `bots` branch also edits**,
i.e. the real conflict surface:

```
CharacterDatabase.cpp · Creature.{h,cpp} · Item.{h,cpp} · Player.cpp · Unit.cpp · World.cpp
cs_misc.cpp · worldserver.conf.dist
```

That is a far smaller conflict set than `roleplaycore-findings.md` §3 measured for the RoleplayCore base
(21 files / 53 hunks), because the port's hot-file footprint is only those 10.

All 1 294 added files are conflict-free by construction (our `Custom/` holds one empty-loader file and our
tree has none of their new paths).

---

## 5. The RoleplayCore inheritance (delta versus the existing report)

`roleplaycore-findings.md` covers Eluna, the extra `roleplay` DB, housing, club finder, archaeology, the
PerksProgram/Craft/Clubs dirs, `CoreExtended`, `cs_customnpc`, `Hoff/`, the Wandering Isle/Westfall packs
and the RBAC-id collision. Only what differs here:

* `sql/RoleplayCore/**` **is** present in this tree (7 files: `3. roleplay db.sql` creates the separate
  `roleplay` schema + `creature_extra`/`creature_template_extra`/`custom_npcs`/`server_settings`;
  `4.1 world db (misc column).sql` adds `gameobject.size/visibility`, `creature.size`,
  `npc_vendor.OverrideGoldCost`, `item_template_addon.ScrappingLootId`). Same content as the sibling
  clone — do not re-read it.
* **RBAC collision confirmed, and it now bites this tree:** `sql/RoleplayCore/1. auth db.sql` inserts
  `rbac_permissions` `1002 .barber`, `1003 .castgroup`, `1004 .castscene`, and `.display` takes
  **1008–1021**; our `BotRbac.h:43-60` takes **1000–1017**. Any port of either side must renumber one of
  them. [INFERENCE] the cheap move is to renumber the fork's, since `BotRbac.h` is C++ + our `bots` SQL.
* `spell_dragonriding.cpp` here is 342 lines of **spell scripts only** (no `Skyriding.Enable` gate).
  `[INFERENCE]` consistent with roadmap item 233's survey: most of the union delta is already ours; the
  fork-only pieces named there (`Unit::GetMaxVigor`, `Player::AddMoveImpulse`, the CANNOT_BE_SAVED block,
  mount/dismount gating) are what a port would take — and those are `Unit.cpp`/`Player.cpp`, i.e. two of
  the 10 conflict files.

---

## 6. SQL

* `sql/custom/**` — 546 files / 79 525 lines, **data-only DML** (no `ALTER`, no `DROP`, no
  `CREATE DATABASE` anywhere under it). Exactly **one** new table is created there:
  `postlegion_boss_dialogue` (`sql/custom/world/PostLegion/2026_09_08_00_sludgefist_dialogue.sql:5`).
* **Distribution trap — `git` does not carry all of it.** That repo ships
  `sql/custom/{auth,characters,hotfixes}/.gitignore` each containing `*.sql`, so every file in those
  three trees is ignored and untracked (`git check-ignore -v` confirms). On this clone the gap is small
  (`sql/custom/auth` and `characters` hold 0 `.sql` on disk; the 2 files in `hotfixes/Urlatek121/` are
  the whole delta, 100 lines) but a `git archive`/clone-based port of this content would silently drop
  whatever the Windows box had there. Copy from the working tree, never from the commit.
* It is **not self-contained**: **203 files** bind `boss_urlatek_*` / `npc_urlatek_*` script names onto
  their world-DB rows, and three tables the C++ reads have **no DDL in the repo**:
  `urlatek_instance_wayfinder` (`instance_wayfinder.cpp:98`, ~31 SQL files write it),
  `boss_combat_dialogue` (`Texts/BossCombatDialogue.cpp:40`), `legacy_safe_boss_talk`
  (`legacy_safe_boss.cpp:504`), plus `boss_rush_wave` (§3.3 — benign, its reader falls back to 3 rounds).
  The first two are on the `EncounterBatch` path.
* The dominant idiom is `CREATE TEMPORARY TABLE tmp_ab SELECT * FROM creature_template` → `UPDATE` →
  `INSERT … SELECT` (a per-file `REPLACE`-on-a-stock-table workaround), plus
  `UPDATE creature SET ScriptName=… WHERE guid=…`, `DELETE+INSERT INTO spell_script_names`,
  `areatrigger_create_properties`/`areatrigger_template` inserts, and guarded `INSERT … WHERE NOT EXISTS`
  in `2026_09_08_00_mapping_baseline.sql` and `ExistingMapping/`.
* Columns the DML touches on stock tables (`areatrigger_template.IsCustom`, `…CreateProperties
  .IsAreatriggerCustom/SpellForVisuals`) **do exist in our base dumps** — no struct change needed there.
* Migration rules: nothing collides by name with our `sql/updates/<db>/master/` or `local_sql_fixes/<db>/`
  streams, but the naming does not follow our `<date>_<NN>_<db>[_slug].sql` convention
  (`2026_09_29_B367_coiled_altar_stage2.sql` — letter sequence; the updater orders lexicographically and
  does not validate). `2026_09_19_05_encounter_introductions.sql` exists in **both**
  `custom/world/Urlatek121/` and `custom/hotfixes/Urlatek121/` — safe only because world and hotfixes are
  separate streams; putting both in one include list is a fatal duplicate (traps.md:181).
* `sql/updates/**`, `sql/base/**`, `sql/create/**` are stock upstream at ~2026-09-05 and add nothing.

---

## 7. What a port or migration actually takes

Three shapes, in increasing cost.

### A. Mine — read-only (days)
Take §4.2's independent work, in two tiers (each file's base is byte-identical to ours unless noted, so
the hunks apply directly):

* **wanted on their own** — `AsyncAcceptor.h` (+64/−10, a live shutdown race), `TraitHandler.cpp` (+10),
  plus two inert one-liners that only cost a line each: the `EventMap.h` `uint32` overloads (+4) and
  `ScriptedAI::DoMeleeAttackIfReady()` (+2).
* **take them together or not at all** — `AggressorAI::CanAIAttack` *and* `Creature::HasInvisibleModel()`
  (the port adds both; the first does not compile without the second), and the
  `RoleplayCore`-inherited `ScriptMgr::OnPlayerUpdate` + `PlayerScript::OnUpdate` declaration that the
  `Player.cpp` hook needs (`Scripting/**` is untouched by the port, so it must come from the RoleplayCore
  half, §5).

**Not portable, do not try:** the `Guild.cpp`/`GuildMgr.cpp`/`Player.cpp`/`CharacterDatabase.cpp` index
hunks — they are the `item_instance_modifiers` schema extension (§4.2's correction), and applying them
against our 3-column table reads the wrong columns.
Plus read §3.2/§3.4 as design input for items 205/240 and for bots-in-raids.
**Risk: low. Value: low-to-moderate.**

### B. Port the encounter content onto our tree (weeks)
The real option. Ordered by dependency:

1. **Core APIs** — port, in order: `InstanceScript` introduction state (+25), `CreatureTextMgr`
   `SendSceneChat` + the `combatDialogue` parameter (+57), `BossCombatDialogue.{h,cpp}` +
   `CombatDialogueTimeline.h` + `Creature::GetCombatDialogue` (296 new + 59), `EventMap` overloads (+4),
   `CombatAI`/`ScriptedCreature` hooks (+16/+2), the `PlayerScript::OnUpdate` call in `Player.cpp`.
   ≈ **450 net lines over 8 files, 4 of them new**, 40/72 of the touched files apply cleanly.
2. **Scripts** — drop `Custom/EncounterBatch` + `Custom/BossRush` + the root compat headers + the
   replacement `custom_script_loader.cpp` into `trinitycore/src/server/scripts/Custom/`. No CMake change.
   Then the 32 modified stock script files (measured split: 7 `*_script_loader.cpp`, `Commands/cs_misc.cpp`,
   and 24 stock encounter/instance TUs + 3 encounter headers) need the same 3-way merge as any
   upstream-tracking branch.
3. **SQL** — 522 port files, renamed to our convention and applied with `wow-sql-migration next`; add the
   three missing table DDLs; decide whether to register `$/sql/custom/<db>` in `updates_include`.
4. **Data reconciliation — the part nobody can shortcut.** Their `UPDATE creature SET ScriptName=… WHERE
   guid=…` statements target **their** world DB. `[INFERENCE]` from the `mapping_baseline.sql` +
   `ExistingMapping/` + 281 custom ids, their world DB is a TDB derivative with their own spawns grafted
   on; on our DB the same statements either no-op (boss has no AI) or land on the wrong row. This is a
   per-encounter verification job: ~200 encounters × (spawn exists? `creature_template` matches? entry
   collision in `912xxxxxx`? areatrigger free?).
5. **Conflicts** — the 10 files our `bots` branch shares (§4.3), plus **RBAC renumbering** if the
   RolePlay layer comes along.

**Effort `[INFERENCE]`, from the measured shape:** step 1 is a normal patch landing; step 2 is mechanical
except the 29 stock-script merges; step 4 dominates. Best run as per-expansion slices
(`cata_`, `mop_`, `wod_`, …, one slice each) so each lands with its own acceptance run — the repo's
one-slice-per-item rule — rather than as one 305 k-line commit.

### C. Migrate onto their tree (do not)
Their tree is our upstream minus 3.5 weeks, plus RoleplayCore, plus this content — and it has **no bot
system at all**. Migrating means deleting our project's reason to exist and then re-porting the bots onto
a base 3.5 weeks older. Not a candidate.

### Verdicts

| item | verdict |
|---|---|
| `EncounterBatch` (183 k lines) | **portable code** — stock `BossAI`/`EventMap`/`TaskScheduler`/threat/areatrigger APIs; needs the 4 core APIs of §4.1 |
| `BossRush`, `MythicPlus` | **portable code**, self-contained, +1 table (`boss_rush_wave`) with a built-in fallback |
| `ApproachScene`/`*Entrance*` + `approach_lines.cpp` | **portable code**, needs the introduction-state API; the data is `ApproachLines.generated.h` |
| `battle_companion_bots` + kits | **not applicable as a feature** (our bots supersede it); read for encounter-assumes-NPC-group design |
| `sql/custom/**` §6 | **needs validation** — data-only, but bound to their spawns; the 3 missing DDLs must be written |
| `sql/RoleplayCore/**`, Eluna, RolePlay, Clubs, Perks, `cs_customnpc` | **already assessed** in `roleplaycore-findings.md` — Eluna is the GPLv3 item-53 no-go |
| DB2 sparse overflow index | **needs their C++** (+143 header + ~180/−120) — only worth it if we want custom DB2/hotfix rows |
| `Instance.FreshOnStartup` | **portable code**, +43 lines; a real server-policy feature |
| `AsyncAcceptor`, `TraitHandler`, Guild/ClubFinder fixes | **portable fixes**, ~70 lines, `[INFERENCE]` worth mining independently |
| `uwow_spp_compat.h`, `PostLegionSafeBossAI.h`, `legacy_safe_boss.cpp`, `safe_mini_*` | **not applicable** — 31 k lines of Windows-era shims/dispatchers that exist only because their port was done by pasting other cores' code |

---

## 8. Numbers, one block (everything measured on 2026-10-01)

```
tree            third-party-cores/RoleplayCore-12.1-ulatek   (branch port/urlatek-12.1, HEAD 77d44b53)
baseline        4444bb04, root commit, 23 707 files, 25 603 067 insertions
HEAD            25 001 files
port delta      1294 A / 72 M
  full diff     1366 files changed, +305 700 / −829
  src           -- src: 753 files, +235 587 / −829
  modified 72   +3 838 / −829   (38 core/conf files, 32 stock script files, 2 Custom files)
  sql/custom    +68 090 (port) of 79 525 total in 546 files (544 tracked; 2 in ignored hotfixes/)
  doc           +1 676 in 79 files
Custom/        593 .cpp/.h, 216 034 lines (EncounterBatch ~183 080 of it)
EncounterBatch 607 files (309 .cpp / 251 .h / 47 .md), 196 AddSC_ entry points (117 zone-level),
               307 boss_urlatek_* AI classes, 803 RegisterCreatureAI targets, 54 generated headers,
               47 NOTES_*.md
apply check    40/72 modified files byte-identical to edabc454 and to bots; 28 drifted; 4 absent
               (Eluna trio + spell_dragonriding.cpp); 10 of the 28 also edited by our bots branch
missing APIs   SendSceneChat · IsIntroductionDone/MarkIntroductionDone/GetIntroductionState/
               SetIntroductionState · SendChat(…,bool combatDialogue) · Creature::GetCombatDialogue
missing files  DB2IndexTable.h · BossCombatDialogue.{h,cpp} · CombatDialogueTimeline.h ·
               BfaEncounterRepair.h (unused include)
missing DDL    urlatek_instance_wayfinder · boss_combat_dialogue · legacy_safe_boss_talk
```
