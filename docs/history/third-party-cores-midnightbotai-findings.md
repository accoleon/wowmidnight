# MidnightBotAI (LrdPsychoChains-WOW-HUB, `projects/midnightbotai`) — third-party findings

Reference clone for a **server-side player-bot module** on the same core line as ours (TrinityCore
12.x), read 2026-10-01 as a two-arm investigation (see
[`../history/third-party-cores-bench-2026-10-01.md`](../history/third-party-cores-bench-2026-10-01.md)
for the run itself). The checkout is
`third-party-cores/LrdPsychoChains-WOW-HUB/projects/midnightbotai/` — clone tip `50ab21e`
(2026-09-27, `--depth 1`) of `https://github.com/psychochaingang/LrdPsychoChains-WOW-HUB`. Paths below
are relative to that directory unless they start with `trinitycore/` or `docs/`. Nothing was copied;
no file of ours was edited.

**Evidence convention.** Every pointer was read from the tree; every anchor cited as load-bearing here
was re-read by the main session, not taken from a model's summary. Judgement is marked `[INFERENCE]`.
Two model-reported claims that did **not** survive verification are recorded in §6.

The module is ~6.9k lines: `source/MidnightBotAI.cpp` (1006), `source/MidnightBotMgr.cpp` (5431),
`source/MidnightBotMgr.h` (261), `source/midnight_bot_ai_loader.cpp` (26), plus
`source/conf/MidnightBotAI.conf.dist`.

---

## 1. What it is, and how it is wired in

A **script module**, not an in-tree subsystem. The loader is the standard shape
(`midnight_bot_ai_loader.cpp:19,23,25`), and `AddSC_midnight_bot_ai()` (`MidnightBotAI.cpp:1001`)
registers exactly three scripts:

* a `WorldScript` — `OnStartup` loads config/roster/bootstrap; `OnUpdate(diff)` forwards to the
  manager, and that call **is** the entire AI tick;
* a `UnitScript::OnDamage` hook, which feeds the damage meter;
* a `CommandScript`, the `.mb`/`.mbot` table.

State lives in one function-local static singleton (`MidnightBotMgr.cpp:1712-1716`) reached through
`#define sMidnightBotMgr` (`MidnightBotMgr.h:261`), guarded by a single `rosterMutex`.

Config keys and defaults are in `conf/MidnightBotAI.conf.dist`: the notable defaults are
`Spawning 0` (the module is loaded and **inert** out of the box), `AutoSpawn 0`, `MaxBots 8`,
`AccountPrefix "mbot"`, `LevelSync 1`, `AutoTalents 1`, `LootMethod "group"`, `LootRoll "pass"`
(its own comment says `"need"` is reserved and behaves like pass), and a
`Bootstrap "Name:Race:Class[:Role];…"` seed list.

## 2. The bot model

* **Real, persisted `Player`s.** `CreateBot` validates the name, creates or reuses an account
  `<prefix>_<NAME>`, builds a `Player`, learns the role's spells *before* `SaveToDB`, and commits with
  a **10 s synchronous wait** inside the command handler. `[INFERENCE]` that wait is on the world
  tick.
* **Socket-less login.** `SpawnBot` builds a `WorldSession` on an empty `WorldSocket` and calls
  `session->SetBot(true)` (`MidnightBotMgr.cpp:138` in the create path, `:2447`) then
  `session->HandleBotLogin(playerGuid)` (`:2450`). **Neither symbol exists in our tree** — ours are
  `WorldSession::SetBotSession` (`trinitycore/src/server/game/Bots/BotMgr.cpp:830`) and
  `WorldSession::HandleBotPlayerLogin`
  (`trinitycore/src/server/game/Handlers/CharacterHandler.cpp:1174`). `[INFERENCE]` the fork carries
  the core patch, not the module.
* **Owner binding is the module's distinctive axis.** `owner_guid` is a column on the module's own
  table, created at startup (`MidnightBotMgr.cpp:1744-1745`), written when a bot is bound and restored
  on an unowned auto-login. Our roster entry carries Guid/GameAccountId/Enabled only
  (`trinitycore/src/server/game/Bots/BotPoolMgr.h:25-40`); our bots are a shared team placed by LFG
  and questing, not pets of one player.
* **One tick, no `PlayerAI`.** `MidnightBotMgr::Update` (`:4603`) copies the roster under the lock into
  job structs and then does all world work unlocked at a 500 ms cadence — a different architecture
  from our per-bot `PlayerAI` attached from `BotMgr::Initialize`.

## 3. Behaviour systems

* **Target validation** is one ordered validator with **named rejection reasons**, and one arm of it is
  unusual: a target only the *owner* can see is still attackable (`"owner-visible"`).
* **Roles** are a 3-value enum defaulted from class; the tick's `switch (role)` is the whole brain.
* **Rotations are hard-coded classic-era C++** — one nuke per class, hard-coded heal chains, a
  four-entry taunt list, two mini-rotations — gated only by `HasSpell`. There is no table, no DSL, no
  data file. Our equivalent is authored `bot_rotations_dsl/*.dsl` compiled to
  `bot_rotation_strategies` and replayed by `BotRotationMgr`.
* **Casting is forced** through two masks (`MidnightBotMgr.cpp:933-947`): an instant mask for heals and
  an "animated" mask that ignores GCD/cooldown/power while keeping the cast time so the core still
  sends start/go packets. A `FreezeBotForCast` helper clears FOLLOW/CHASE generators first, because a
  running generator cancels the cast.
* **Movement**: follow with a per-role distance, chase to a band, golden-angle per-guid spacing
  (`SpacingAngleForGuid:1064`), a 2 s un-stack sweep where the higher-guid parked bot steps aside —
  the sweep's own comment (`:5389-5392`) states the rule — caster retreat when meleed, LOS re-chase,
  and a module-side completion of client-less teleports (`CompleteBotTeleport:1578`).
* **Loot**: group-loot *rule* handling only (`ApplyDefaultLootRules:2968`, plus show/set readers and
  writers). There is **no `SendLoot`, `StoreLootItem` or `SendLootRelease` anywhere in the module**
  (zero matches) — bots never loot a corpse themselves.
* **Level sync / boost**: a 10 s sweep holds a bound bot at its owner's level through `BoostBot`
  (`:4129`, clamped to a `STRONG_MAX_LEVEL` at `:4170`), which re-learns spells, re-equips and spends
  talents.
* **Talents**: `LearnAutoTalents` (`:4048`) spends on the first matching entry per tier via the core's
  `LearnTalent`. Our `BotTalentMgr` is the 12.x **trait** model (`BotTalentMgr.cpp:15-16` pulls
  `TraitMgr.h`/`TraitPackets.h`, and the config is `UF::TraitConfig` entries ordered by the
  `bot_talent_build` table) — i.e. ours is the current-era system and this module's is not.
* **Gear**: a flat `ItemSparse`/`Item` walk by class mask, quality cap and ilvl cap
  (`PickItemForSlot:420`), equipping strictly-better pieces. Ours is the ruleset-scored `BotGearMgr`.
* **Stats / chat**: an in-memory damage/heal ring, per-second `[MC]` combat chat
  (`SendCombatChat:2708`) and a 10 s block to the owner (`SendStatsToOwners:2847`), plus `.mb stats`.
  Our `BotCombatMetrics` is server-log-only, run-scoped, and gated on `Bot.Debug.CombatMetrics`
  (default off) — nothing reaches the player, and healing is not counted.
* **Debug**: a deduplicated per-bot ring, an auto-dumped debug file, and a per-check
  visibility/LOS/phase report.

## 4. Its own limits

* Requires the fork's core patch (the two `WorldSession` calls above); would not compile here.
* Classic-era ability ids gated only by `HasSpell` — on 12.x data many would resolve to nothing and the
  rotation would silently no-op. `[INFERENCE]`
* No questing, no LFG, no dungeon driving, no travel, no bag provisioning: it follows, fights and
  level-syncs. It is a client-less follower party, not a levelling bot.
* A 10 s synchronous character-creation wait inside a command handler.
* One global mutex and one `WorldScript` tick carry every bot's scheduling.
* Much of its per-bot state exists to *explain* non-actions (visibility reports, pending-cast ground
  truth, named target rejections) — a diagnostics-first project that grew a bot.

## 5. What it offers us (verified, capability by capability)

Nothing here is worth wholesale adoption, and adopting the **module shape** would be a second
lifecycle beside our in-tree `BotMgr`/`PlayerAI`: `REJECT`. Everything that is not in the table below
is a `DUPLICATE` — socket-less login, roster persistence, auto-login pool, party bind, roles, rotation
data, target selection, threat/taunt/peel, healing, follow/chase/kite/LOS, talents, gear, resurrect,
debug ring, command surface and metrics all have a counterpart here that is deeper or more current.

| # | What it has | Their anchor | Ours | Verdict | Size if taken |
|---|---|---|---|---|---|
| 1 | **Owner phase inheritance** — copy the owner's phase set onto a party bot, then force visibility | `InheritOwnerPhase` `:166` (called `:1659`) | **none** — no `InheritPhaseShift` under `trinitycore/src/server/game/Bots/` (grep: zero matches) | **PORT** | small: `PhasingHandler::InheritPhaseShift(bot, owner)` + `UpdateObjectVisibility` on the AI tick |
| 2 | **Owner-facing damage/heal feedback** — rate-limited `[MC]` lines + a 10 s session block + a command | `SendCombatChat:2708`, `SendStatsToOwners:2847` | `BotCombatMetrics` is log-only, run-scoped, default off (`BotCombatMetrics.h:50-62`); no `.bots stats` command | **PORT** | small: a formatter over the existing counters + one `.bots` subcommand |
| 3 | **Group-loot-rule reader/writer** for a bot party | `ApplyDefaultLootRules:2968`, show/set handlers | none; we only skip blocked items; `Group::SetLootMethod`/`SetLootThreshold` exist at `trinitycore/src/server/game/Groups/Group.h:266,270` | **PORT** | small: a `.bots loot` handler over those two calls |
| 4 | **General level-sync / boost** for an owner's party | `BoostBot:4129`, `.mb boost`/`boostall`, 10 s sweep | only the LFG fill path sets a human's level | **PORT** | small/medium: `GiveLevel` + `BotGearMgr` + `BotTalentMgr` already exist |
| 5 | **Deterministic de-stack sweep** — golden-angle per-guid slot + a 2 s overlap step-aside | `SpacingAngleForGuid:1064`, sweep `:5389-5425` | follow-slot arc; no explicit overlap pass found | candidate `REUSE` — `[INFERENCE]`, our spacing behaviour was not audited for an equivalent | small |
| 6 | **Data-free gear fallback** — best item per slot straight from the client DB2 when no ruleset exists | `PickItemForSlot:420` | `BotGearMgr` needs the compiled `bot_gear*` tables | candidate — only if a ruleset-less path is ever wanted | medium |

> **2026-10-01 decision (see §8):** #5 (the deterministic de-stack) is approved to port, together with
> two ideas only the live head-to-head below made visible — post-cast verification and core file:line
> citations in the gate log. All three are item 323.

**Explicit rejections** (both arms agree, and the reasoning is ours):

* **Forced `TRIGGERED_IGNORE_*` casts** (`:933-947`) and the **synthetic `Unit::DealDamage`** fallback
  for owner-visible-only targets (`:3037`, `:3157`) — they bypass GCD/power/visibility/death gates, and
  they exist only because the module's target model admits targets the bot itself cannot see.
* **The 1:1 owner bind itself** — a product decision against our shared-team/LFG design, not a code
  gap; taking it would add a second lifetime model and a second roster schema.
* Per-second owner combat chat as a *default*: it makes bots loudly non-human; if #2 is taken it should
  be opt-in and off by default.

## 6. Where the investigating models were wrong (so this file does not repeat them)

* **Near-teleport completion is not a gap.** One arm filed it as `REUSE`, claiming our
  `BotMgr::AcknowledgeTeleport` covers only the far/suspend-token states. It covers the near half too —
  `WaitingForTeleportAck` is answered with `session->HandleMoveTeleportAck(ack)`
  (`BotMgr.cpp:286-292`), and the cross-map half at `:300`. Correct verdict: `DUPLICATE`.
* **Line numbers from a summary are not evidence.** The local arm's anchors drifted (`2720` for
  `SendCombatChat` at `2708`, `885-917` for the mask block at `933-947`, `1614` for
  `CompleteBotTeleport` at `1578`), and it missed the phase-inheritance gap altogether while its
  conclusions were otherwise sound. Every anchor above was re-read; treat any other figure from that
  run as unverified.
* **The "the core resets its attack timer" claim is self-inflicted, not a core bug.** The second
  local run filed `REUSE` for the module's manual swing timer on the strength of the module's own
  comment (`MidnightBotMgr.cpp:3217-3219`): `Player::Update`'s `DoMeleeAttackIfReady` "fails its
  target check for owner-visible victims and resets `BASE_ATTACK` to 100 ms every frame, so
  `isAttackReady()` can never be trusted", hence the module paces swings itself off
  `GetBaseAttackTime` (`TryBotMeleeSwing:3219-3246`). Re-read at the source, that reset is a
  consequence of the module's own phantom-target model — a bot made to swing at a target only its
  *owner* can see fails the core's target check and has its timer reset — not a fault any bot
  sharing the target's visibility hits. Our bots never enter that state: every engagement is gated
  on `me->IsValidAttackTarget(target)` (`BotAI.cpp:719,1595`) and then handed to the core with
  `me->Attack(target, true)` (`BotAI.cpp:1401`), and nothing under
  `trinitycore/src/server/game/Bots/` implements a swing timer (grep: no `isAttackReady`,
  `m_attackTimer` or `resetAttackTimer`). Verdict: `REJECT` — there is no core quirk to probe.

---

## 7. The head-to-head, measured live (2026-10-01, both arms)

Their arm: slice `mbai-probe` — the 4.8 source plus the two core-hook shims it needs to compile here,
its own three bots. Our arm: slice `mbai-probe-ours` — our `bots` tree at base `012e8296ec`, our own
roster bots, **zero source edits**. Same design both times: a real human owner at the Fargodeep Mine
kobold camp (map 0, entries **Kobold Miner 40** / **Kobold Tunneler 475**), owner and bots in one
group, driven only by `wow_client`.

Frames from both arms are committed at [`docs/evidence/mbai-h2h/`](../evidence/mbai-h2h/) —
`their-*` (the module's own three bots fighting beside the owner) and `ours-*` (our bots at the same
camp) — with the branches carrying the originals named in that directory's `EVIDENCE.md`.

| row | MidnightBotAI 4.8 (measured) | ours (measured) | verdict |
|---|---|---|---|
| damage it deals | their own probe over the run: **125 `AttackerStateUpdate` events, 0** through the synthetic `Unit::DealDamage` path and **0** through the paced-melee path — its debug ring prints both fabrication paths as gated on `session->IsBot()` and neither fired | 0 fabrication paths exist to fire: zero `ModifyHealth` / direct-damage / direct-heal constructs under `trinitycore/src/server/game/Bots/`; every hit is the core's melee or a real `CastSpell` | both real; their extra machinery is dead weight, ours has none to be dead |
| power / cooldowns gate a cast | never: `TRIGGERED_IGNORE_POWER_COST` on the instant heals, `TRIGGERED_IGNORE_SPELL_AND_CATEGORY_CD` on the instant mask, `TRIGGERED_IGNORE_GCD` on the wind-up mask (`:933-947`) | yes: `BotRotationMgr`'s `G_Power` / `G_PowerPct` / `G_Ready` gates refuse the cast instead of forcing it (`BotRotationMgr.cpp:457-473`) | ours |
| is a bot ever out-levelled by its target | the module must assume so — hence the "owner-visible" phantom-target arm and the fabrication it needs | measured, same camp, `.bots scaling`: one spawn (level 30, tuning band `[10..90]`) is **level 30** to the level-30 bot, **level 33** to the level-34 bot, **level 17** to the level-18 owner, with hp/dmg/armor multipliers per viewer — a bot is never out-levelled, so nothing needs inventing | ours |
| gear at level | `IlvlCapForLevel(70) = 210`, quality cap rare; measured: a level-17 bot in ilvl-42 uncommon; this client's level-70 **epic is ilvl 350** | equipped at level 30: ilvl 27–31 armour and an **ilvl-10** weapon, classic-era ids, `ContentTuningID 0` — the un-boosted ladder it earned | theirs is ahead *per level* (cap-for-level vs earned); ours is honest and, on this sample, stale |
| movement / spacing | follow band, golden-angle per-guid slots (`SpacingAngleForGuid:1064`), a 2 s un-stack pass (`:5389-5425`), caster retreat when meleed | follow-slot arc only; no overlap pass found — `[INFERENCE]`, our spacing was not audited for an equivalent | theirs |
| open-world party assist | by design: the owner's victim is the party's target | **absent** — `BotAI::UpdatePartyAssist` has exactly one call site, inside `BotAI::UpdateInstanceParty`, under `HoldsRouteInInstance(me)` (`BotAI.cpp:414-423`); outdoors a leveling bot only runs `FollowPartyAnchor()` | theirs (a real gap) |
| instance behaviour | none — the module cannot enter a dungeon | a bot teleported alone into Stockade answers *"inside instance map 34 with nobody to follow (its group has no real player on this map); holding position, its guide route stays frozen"* | ours |

**Read-out.** Nothing in the head-to-head overturns §5's verdict: adopting the module shape would still
be a second lifecycle beside our in-tree `BotMgr`/`PlayerAI`, and its signature tricks (forced
GCD/power-ignoring casts, a synthetic-damage fallback, a paced manual swing timer) exist to pay for a
target model whose only reason for existing is that the bot cannot see what its owner can. On our core
the camp is scaled per viewer, so that model has nothing to buy. Three things in it are genuinely
better and are now approved ports (§8, item 323); the outdoor assist gap is item 324.

**Corrections to the ours arm's own report** (`MBI-H2H-OURS.md` — raised out of the release tree's top
level into the `docs/evidence/mbai-h2h/` set on 2026-10-08, item 373; its branch `slice/mbai-probe-ours`
is pruned), which the main session re-read before recording:

* Its §2.3 concludes our bots did no combat in the camp on the strength of a whole-file `Server.log`
  grep returning zero. The combat is real and lives in **`Bots.log`** — the `Logger.bots` appender item
  316 split out. Read directly at 19:32: `Bot 'Trailbot' [native] closed on 'Kobold Tunneler' (entry
  475)` plus four `out of melee … in combat` summaries (10.0 s / 10.3 s / 11.3 s / 11.6 s fights,
  out-of-melee share 0.2–0.8 s) on entries 40/475, i.e. the questing phase **before** `.bots goal none`
  was set. Trap to keep: bot lines are in `Bots.log`, not `Server.log`.
* Its §2.1/§2.2 numbers (per-viewer level, gear ilvl, the `.bots scaling` blocks, the item-guid →
  `item_instance.itemEntry` join) were re-read and stand.

## 8. Decisions taken (2026-10-01, verbatim)

* **port** — *"All three, one item"*: item 323 = post-cast verification + the de-stack/caster-kite pass +
  core file:line citations in the rotation gate log.
* **assist** — *"Open a roadmap item"*: item 324 = config-gated, off-by-default open-world party assist.
* **record** — *"Third-party findings doc + item row"*: this file plus the two ROADMAP rows.
