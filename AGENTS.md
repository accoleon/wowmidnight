# WoW: Midnight — TrinityCore Docker stack + player-bot framework (project context)

> **Where things are recorded.** This file = current state, architecture, configuration and
> commands. [`ROADMAP.md`](ROADMAP.md) = open work and the decisions waiting on the user.
> [`ROADMAP-done.md`](ROADMAP-done.md) = every shipped item with its design, evidence and patch
> number (the **same item numbering**, so "item 5" resolves there). `docs/` = tool guides
> ([`build-tooling.md`](docs/build-tooling.md), [`dev-stacks.md`](docs/dev-stacks.md),
> [`bot-questing-strategy.md`](docs/bot-questing-strategy.md),
> [`bot-autogearing.md`](docs/bot-autogearing.md)). `*-findings.md` at the root = reference mines
> (proprietary repacks and third-party forks). `dev-tools/wowdb2` = client-data queries.
> **Reading order for a new task:** the *TL;DR* table below, then the section for the subsystem you
> touch, then the matching `ROADMAP-done.md` item — the rest of this file is an append-only log
> ordered by patch date, and older sections are the *record of how a decision was reached*, not
> necessarily the current behaviour.

Project to stand up a TrinityCore **master** (12.x / Midnight, live client build **12.1.0.69933** —
`auth.realmlist.gamebuild` = 69933 and `build_info` carries it) server on this machine using Docker
Compose, per <https://trinitycore.info/install/Core-Installation/Docker>.

Last updated: **2026-09-26** (patch 0076: **a rejected spline was a motionless unit** — `ShortenPathUntilDist`
could leave its shortened endpoint 0.05 yd from its predecessor, and the smooth-path walker could emit
near-coincident points, either of which made `MoveSplineInitArgs::_checkPathLengths()` reject the **whole**
spline (`MoveSplineInit::Launch()` then `return 0` without sending anything, so the unit stood still while
its generator re-pathed at it — the reason patches 0032/0072 exist): the collapsed endpoint is now dropped
and `RemoveNearCoincidentPathPoints()` dedupes sub-0.1 yd points at the end of `BuildPointPath`. Measured:
755 such rejections from 80 units in the first 6 minutes after a restart → **0** in the same window, with
the boundary case itself unchanged; see *A rejected spline is a motionless unit*; patch 0067: **the controller stops grinding on quests the server cannot
run** — a monitoring pass on the 20-bot pool found three bots looping on quest 26209 for hours (its
objectives are MONSTER rows whose entries have no spawn in this world DB, and the item the quest is
named after has no item-effect row) and the ledger's biggest buckets were quests that could never
progress. A quest whose objective total does not move across three rewinds is now given up on for the
route and its steps are skipped as a unit (`State::GivenUpQuests` + `AdvancePastQuest`), a *declined*
quest gets its own ledger reason (`quest_declined`) and is skipped rather than re-attempted (that was
852 of the `not_takeable` hits) with its successors cascading behind it, a quest item must be *this
quest's* item (all vanilla quest items look alike, so an unrelated one used to send the controller down
the item path and make it wait forever), and a `PROGRESS_BAR` objective is no longer read as if it were
trackable (roadmap item 6's last slice). Live: `giving up on quest 26209 after 3 rewind(s) with no
objective progress`, `declining quest 26215 (no inspected gate failed ...)`, and the log's dominant
activity became `hunting 'Kobold Miner' for quest 47` — the fleet quests again; see *Not grinding on
quests the server cannot run*; patch 0065: **Chromie Time (Timewalking Campaigns)** — the port from
the StefalWoW fork, and the last structural prerequisite for scaled levelling: the guide routes are
*bands* of an expansion's content, so without a timeline a bot that out-levels its band sees grey
quests while the guide keeps pointing at them. Upstream already had the two update fields
(`ActivePlayerData::UiChromieTimeExpansionID`, `CTROptions::ChromieTimeExpansionMask` +
`ConditionalFlags`), the DB2 metadata, the gossip option id 40 with its interaction type, both
opcodes, `SPELL_EFFECT_SET_CHROMIE_TIME` and the ModifierTree cases that read the state; everything
between them is new: the `UIChromieTimeExpansionInfo` **DB2 store** (+ the two hotfix tables, the
records coming from the client file), `Player::SetChromieTime` with the **level band** (entry 10..69,
hard exit at 81 returning the character to its capital) and the era helpers,
`characters.chromieTimeExpansionId` with its save/load and login re-apply, **`CONDITION_CHROMIE_TIME`
(61)**, the **LFG timeline mask**, effect 277, the CMSG select handler + the gossip-40 shell +
`npc_chromie_timewalking`, `.chromietime [list|off|<era|id>]` (RBAC 1012) and — because bots never
receive packets — **`.bots chromietime <botname> [<era|record id>|off]`** (RBAC 1013). Verified live:
`field=5 mask=0x9 flags0=1` after `.bots chromietime Levelbot cata`, the shipped terrain-swap rows
flip with it (swap 1190 `applies: yes` → `no`), the state survives a relog through the character row,
and `.character level <bot> 81` clears it. Two gaps are recorded rather than papered over: this
dataset has **no loadable random LFG dungeon at all** (67 `LFG_TYPE_RANDOM` records, 0 with a map
difficulty), so the mask filter is wired but unobservable, and no check here can see the client draw
its timeline list (the option → client-UI ids do come from this client's own `GossipNPCOption.db2`);
see *Chromie Time (Timewalking Campaigns)*; patch 0064: **every compiled
guide is a selectable route** — a
coverage check found the compiled data nearly complete (645 guides / 147 862 steps, 17 950 of
17 951 referenced quests present, 569 map-resolved) but only **57 of 645** guides reachable, because
`bot_guide_map` held just the 13 hand-authored race starter guides and everything else hung off
Zygor's sparse `next=` chain (107 links). The band data was already compiled, so the selection rows
are now derived from it (faction from the steps, band from Zygor's label or the steps',
`priority = min_level * 1000 + steps`) and `BotGuideMgr` keeps those candidates light and loads only
the winner — **292/313/308/47** guides selectable at level 12/20 Alliance, 45 Horde and 75, and the
pool's cursors are unaffected; see *Guide selection: every compiled guide is a candidate*; patch
0063: **the cross-map taxi, and a portal that lands a bot** —
roadmap item 5's residual. The taxi mode refused any off-map destination and the route travel acted
only on portal/transit, so a bot's only way across a continent was a boat; now the estimate prices
an off-map hop (source node on the bot's map, destination node on the destination's map, a
map-changing leg priced with LibRover's cross-continent figure), `BotQuestMgr::UpdateRouteTravel`
acts on a picked taxi, and `BotMgr::ContinueTaxiAtMapBoundary` performs the map-boundary step that
only the client's `CMSG_MOVE_SPLINE_DONE` would trigger — `Varien` then flew Stormwind → Auberdine
(11 hops, 965 s of air, fare 80182 copper) and came out on map 1 (`taxi flight reached the map
boundary; continuing onto map 1 at node 7 of path 2301` → `arrived on map 1 for guide '...Darkshore
(5-70)'`). The portal mode's *landing* is verified as well (`took the portal (entry 620458) and
landed on map 2444`), which closes the first gap the item named; see *Travel executor: the portal
lands a bot, and the cross-map taxi*; patch 0062: **the bots sell what the gear advisor does not
wear** — roadmap item 43: the bags silted up with duplicate and never-worn gear until a quest item
no longer
fitted (a quest item needs a slot), which stalled the whole ITEM-objective path — `Everard` and
`Furybot` at 16/16 backpack slots with both bags full, and the ledger's `objective_no_credit` hits
sitting on exactly those two bots. `BotLootMgr::SellSurplus` replaces the quality ceiling with the
advisor's verdict (`BotGearMgr::Evaluate`): only what it would wear, or will be able to wear at a
higher level (new `BotGearVerdict::FutureUpgrade`), is kept, and the rest is vendored by a
`Bot.AutoSell.Interval` sweep — the pool's first sweep sold 64 items across five bots, carried
items fell from 12–16 to 1–4, and quest items, containers, worn gear and zero-price items were
untouched; see *Selling what the advisor does not wear*; patch 0061: **a mounted bot attacks
nothing** — `Unit::Attack`
returns false for a mounted player ("player cannot attack in mount state") and the mount executor
keeps a questing bot mounted, so patch 0059's three cast-site dismounts were not enough: a mounted
bot logged `attacking '<mob>'` on every action tick, never grew a victim, never entered combat and
never landed a killing blow (live: `Everard` 2 196 attempts on one `Chasm Slime`, `objective total
0`, `rotation idle: out of combat`). `Unit::Dismount()` now precedes `Attack` in the quest
controller and in the rotation's self-defence path; the same step's **second** blocker — bags 100 %
full of items the sell policy keeps, so the quest item could not be stored (`no free inventory
slot`) — is roadmap item 43, and the loot line now names its `InventoryResult`; see *A mounted bot
cannot attack*; patch 0060: **the portal and transit travel modes, and travel to a
cross-map guide** — `BotTravelMgr` builds a portal index (world-DB gameobjects whose spell really
teleports) and a transit index (the ships/zeppelins/trams the core already knows, with the scheduled
dock times out of its own transport paths), prices both, and the controller drives them as plans;
a guide whose content is on another continent is now travelled to instead of refused. Verified live:
`Varien` boarded "The Lady Mehley" at Menethil, crossed to map 1 and stepped off at Theramore, then
took a taxi; `Havoctest` priced a portal 149 s against a boat 753 s for a Blasted Lands cursor and
took the portal. The slice also exposed a latent **map-0 sentinel bug** (map 0 is the Eastern
Kingdoms, so `MapId == 0` must not mean "unresolved") and took the resolved-guide-map count from 533
to 569 — see *Travel executor: the portal, the transit and cross-map route travel*; patch 0059: **a mounted bot casts nothing** — `Spell::CheckCast`
refuses every non-mount spell with `SPELL_FAILED_NOT_MOUNTED` while `IsMounted()`, and the mount
executor mounts a bot when riding beats walking and never dismounted, so the rotation (and the
quest-item use and the hearthstone) was dead for a mounted bot: 13 786 `rotation spell N failed
with result 88` lines live, five pool bots killing by auto-attack only; the three cast sites now
step off the mount first — the pool went from ~0 to 31 rotation casts in the first minute — and
`UpdateBot` says *why* it is idle (no spec / no steps / casting / out of combat). The same pass
adds the **ClassCodex-derived cleave gates**: the compiled SBA list is not situation-aware, so
six AoE steps that the client's own per-situation lists mark AoE-only (frost mage Blizzard,
frost death knight Frostscythe, feral Swipe / Primal Wrath, devastation Pyre, assassination
Crimson Tempest) were being cast on a single target and now carry `min_targets`
(`local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`), plus the
reviewed havoc demon hunter Metamorphosis-form steps; patch 0056: **the bot steps into a target's phase** — the
grid searches filter on phase, so a target whose every spawn is phased (1 130 of the 6 583
guide-referenced creature entries) was invisible; `BotQuestMgr::PhaseBotInto` now applies the
target's phases for the step (and `Advance` removes them), wired into the kill step, the item
hunt, TALKTO, the GAMEOBJECT objective and the accept/turn-in giver and ender searches.
Verified live on the phase-169 Dun Morogh `Helm's Bed Surger` that patch 0050 could only report
as unreachable — the bot phased in and fought it; patch 0055: the **CRITERIA_TREE / PROGRESS_BAR objectives are
core-credited** — the roadmap's "no handler" was wrong and the ledger now says what the core is
actually waiting for (`CRITERIA_TREE ... is unmet: the core credits it from the tree, so a
criterion of that tree did not complete` / `PROGRESS_BAR ... the core computes it from the
objectives flagged PART_OF_PROGRESS_BAR`), verified live with both injected into a bot's quest,
so no bot-side credit path was written (it would fake progress); patch 0054: **autogear weapon slots, off-hand abilities and
quest-reward picks** — the slot rules are `Player::FindEquipSlot`'s now (a modern ranged weapon
goes to the *main* hand, the off hand follows dual wield / Titan's Grip, the addon's rogue and
enhancement off-hand weapons are implemented), `EnsureOffHandAbility` grants the two core flags a
bot never learns (without them the off hand was refused outright and the slot went unused), and
a quest turn-in picks the reward its spec scores best instead of always the first — verified
live with `equipped TH_SWORD (item 2204) in slot 16` (Titan's Grip) and
`picks reward 1 of 2 for quest 46: item 4476`; patch 0053: the **bot transport helper** — `.bots teleport
<botname> <x> <y> [z] [map] | <game_tele> | quest <id> | creature <entry>`, `.bots position`
and `.bots save` put a bot wherever a test needs it (or tell the truth about where it *is*)
in one console line, replacing the roster-park + SQL + relog dance; the same patch fixes a
real core/bot bug it exposed: a socket-less session never sends
`CMSG_MOVE_TELEPORT_ACK`, so a near teleport neither moved the bot nor cleared
`WaitingForTeleportAck`, and *every later teleport was refused*; patch 0052: the **gameobject
quest source** — the controller now
accepts from and turns a quest in to a `gameobject_queststarter` / `gameobject_questender`
source (a wanted poster, a corpse, a bounty board), not only a creature: `GameObject::Use`
first, then the same synthetic accept / choose-reward packet with the gameobject's guid, which
the core resolves through `TYPEMASK_GAMEOBJECT`. 840 quests in this world DB have no creature
starter at all and 980 no creature ender, so this closes the largest ledger bucket — Elwynn's
`37 → 45 → 71` chain now completes live and `no_starter` / `no_ender` stopped being written;
patch 0051: the **travel executor** — the cheapest priced
travel mode is now *used*: when the hearthstone's trip beats the walk by more than 60 s and every
estimate gate passes, the bot casts it and continues from its homebind (`Bot.Travel.Enabled`;
the readiness gate is the core's own charge-aware `SpellHistory::IsReady`, and the controller
holds its movement while the cast is in flight, so the teleport lands); patch 0050: a
**phase-blocked target names itself** — the
triage ledger's new `target_phased` key records a kill/loot/talk target whose spawns are all
in a non-default phase (`creature.PhaseId`), which the phase-filtered searches can never see
(1 130 of 6 583 guide-referenced creature entries; roadmap item 10); patch 0049: **map-aware
route selection** — a guide's
content map is derived from its zone coordinates and a bot is kept on the map it is standing
on (select, resume *and* the Zygor `next` chain), so a bot whose persisted cursor pointed at
another continent re-routes onto its own instead of wandering after coordinates it can never
reach; patch 0048: the **quest-objective credit paths** — the
**gameobject loot sources** for item objectives (patch 0046: a chest / node / clickable object
is clicked with the core's own `GameObject::Use`, and the drop-source hunt is creature-first,
gameobject second, so the `no_drop_source` loops of quests 5545/26508 are gone), the
**GAMEOBJECT + TALKTO objective credit** (patch 0047: `KillCreditGO` after a goober's own
`Use`, `TalkedToCreature` for a talk objective), and the **refused-credit guard** (patch 0048:
`State::ObjectiveCreditStalled`, so an objective the core refuses is not re-attempted four
times a second); patches 0044/0045: two stall fixes — the **rotation skip log** is throttled
to one line per bot + spell (9 405 of 9 913 log lines before) and a bot with **no chosen goal
now quests** instead of idling forever; patch 0043: the **bot travel time estimates** —
`BotTravelMgr`
prices a guide travel target in seconds for **walk / mount / hearthstone** and logs the
estimate next to the step, estimation only, so the modes can be compared with reality before
any executor exists; patch 0041: the **bot autogear runtime** — `BotGearMgr` scores a
carried item against the compiled Zygor weights for the bot's rotation spec, validates it
(mapped type, armour-type level limits, core `CanUseItem`, uniqueness, quest-item and heirloom
protection) and equips the best candidate per slot with the core's own swap sequence
(`CanEquipItem` → `RemoveItem` → `EquipItem` → `StoreItem`), hooked on loot, a 5 s catch-all
(login and level-up included) and logout, with `.bots gear` to inspect the verdicts; patch
0042: the rotation **learns passive steps as proc providers** and logs why a step was skipped,
which is what had kept Victory Rush out of every bot's spellbook — see *Bot autogearing* and
*Victory Rush*; patch 0039: `.bots problems` reads and closes the quest-defect
ledger from the console instead of SQL — open/fixed listing, per-reason summary, and
`fix <questId> <reason>`, which also drops the row from the in-memory known set so a
recurrence is reported as a first sighting again; and `tools/rotation-compiler/
compile_classcodex.py` turns the client addon's human-readable priority prose into a
**reviewable draft** of rotation condition rows (guarded: instructions only, self-vs-target
kept apart, hero-talent steps skipped, self-defeating gates dropped, talent-independent
selection with `--safe-only`) — see *ClassCodex condition drafts*. Patch 0038: the rotation
condition layer gained
`target_casting` ("the victim is casting something interruptible") and the rotation compiler
now ships a **utility layer** — one interrupt + one defensive per class, placed at the top of
every specialization's priority list (`tools/rotation-compiler/CLASS_UTILITY` → generated
`rotations_utility.sql`); verified live, `Pummel` fired on a casting `Defias Pillager` and
`Enraged Regeneration` on the 35 % health gate — see *Utility layer: interrupts +
defensives*. Patch 0037: the rotation's default gate now has its
**target side** — a damage-over-time spell without a hand-authored condition row is no
longer re-applied on every tick while its debuff is already on the victim; measured live
48 × `34914` on one dummy before, one cast per aura lifetime after — see *Class-default
rotations*; patch 0036: the questing controller keeps a **quest-defect
triage ledger** — `characters.bot_problematic_quests`, one row per distinct structural quest
defect a bot hits, written from the exits that used to be silent, so the table doubles as the
work list for questing fixes; the rows the live bots collected point at the **gameobject
quest giver/ender gap** as the root cause of the Elwynn/Exile's Reach chains — see
*Quest-defect triage ledger*. Patch 0035: the bot framework has a persisted roster
(`characters.character_bot_roster`) and an auto-login pool (`Bot.AutoLogin.Min`/`Max`) that
brings the bots up at startup and logs a lost one back in; the planning material moved out
of this file into [`ROADMAP.md`](ROADMAP.md) (open work) and, later, the shipped items into
[`ROADMAP-done.md`](ROADMAP-done.md); new `./dev-loop.sh` gives a ~24 s C++ edit
cycle instead of a ~50-120 s image rebuild — see *1c. Fast C++ iteration* and
[`docs/build-tooling.md`](docs/build-tooling.md); **hybrid C++ workflow** — develop on a
local `bots` branch, publish to the patch series, see *Packaging* and
`local_sql_fixes/cpp/README.md`; the GM/console command list is vendored at
[`docs/reference/gm-commands.md`](docs/reference/gm-commands.md))

> **Build host:** this machine is an **AMD Ryzen 9 9950X3D with 192 GB DDR5**. Builds
> are fast (the bot patch series rebuilds in a couple of minutes, not tens of minutes);
> don't avoid `./build-trinitycore.sh` out of build-time concerns. The persistent
> BuildKit `ccache` mount means only changed translation units compile.

> **Dual-stack note:** This stack now runs **simultaneously** with a separate AzerothCore
> (WotLK 3.3.5a, ChromieCraft HD client) stack at `/home/accoleon/WoWWrath/azerothcore-wotlk`
> (`ac-*` containers + `ollama`). To avoid port clashes the Midnight ports were remapped —
> see *Issue #5* below and the updated port list.

---

## TL;DR / Current status

| Component | Status |
|---|---|
| TrinityCore source (`trinitycore/`) | ✅ `origin/master` = `a352b1fa90` (2026-09-25); the framework lives on the **`bots`** branch = `ae91169c5d` — a **77-patch series** that applies cleanly to `origin/master` |
| Docker image | ✅ `trinitycore/trinitycore:local` = `ae91169c5dc9` (series tip; `./build-trinitycore.sh`, re-stood on the live stack by `./work.sh promote`) |
| Bot framework (patches 0073–0077) | ✅ live: per-viewer creature scaling, honest triage ledger, LFG random pool, path-spline fix, item quest sources |
| Per-slice stacks (parallel agents) | ✅ `./stack.sh` + `./dev-loop.sh --stack` + `./work.sh integrate\|promote` ([docs/dev-stacks.md](docs/dev-stacks.md)) — portless stacks on btrfs-reflinked DB clones |
| Client-data queries | ✅ `dev-tools/wowdb2` (and the `wow_db2` oh-my-pi tool): 374 DB2 layouts, drift-checked |
| MySQL 8.0 (`wowmidnight-db`) | ✅ running, healthy |
| worldserver (`wowmidnight-worldserver`) | ✅ running, `worldserver-daemon` **ready** |
| bnetserver (`wowmidnight-bnetserver`) | ✅ running, realm "Trinity" registered |
| Databases (auth/characters/world/hotfixes) | ✅ auto-updated; auth accepts build **69933** (and the older 69875/69814) |
| Client (CoW copy at `client/`) | ✅ btrfs reflink copy of the live client, **12.1.0.69933** (`./update-client.sh --check` prints live vs copy) |
| Client data — geometry | ✅ `maps` / `vmaps` / `mmaps` extracted **2026-09-23** from the **69933** client (`data/maps`, `data/vmaps`, `data/mmaps`, `data/Buildings`) |
| Client data — `dbc` / cameras / gt | ⚠️ extracted **2026-09-17 from client 69814** (`logs/extraction.log`) — **two builds behind**, and the worldserver loads its DB2 (spells, items, content tuning, gossip options) from here: a real skew. A `dbc`-only re-extract is fast (`mapextractor`, no mmaps), but it can move the ids the bot data depends on, so it wants its own validation pass (see *Notes / risks*) |
| mmaps | ✅ regenerated — 17 GB, 27,856 tiles in 46m43s |
| Pathfinding | ✅ enabled (`mmap.enablePathFinding = 1`) |
| Live login / play test | ✅ Midnight client (Burralis) logs in **and enters world**; AzerothCore 3.3.5a (ChromieCraft HD) also OK |
| Coexists with AzerothCore stack | ✅ both stacks up at once via remapped Midnight ports (Issue #5) |
| Test account | ✅ `test@test` / `test`, game acct `1#1`, GM level 3 |

**The server is fully operational.**

The server image is **no longer pulled from Docker Hub**. It is compiled from the
`trinitycore/` source tree by `docker/Dockerfile.trinitycore` (a local reproduction of
the upstream CircleCI `pch` job + `contrib/Docker/Dockerfile` packaging), driven by
`./build-trinitycore.sh`. `docker-compose.yml` points at `trinitycore/trinitycore:local`
and carries a matching `build:` stanza, so `docker compose build`/`up --build` also works.

Servers are listening on the host (Midnight stack; ports **remapped 2026-09-21** to coexist
with the AzerothCore stack — see *Issue #5*):

- `1119` — bnetserver auth (unchanged)
- `8181` — bnetserver LoginREST (`LoginREST.Port = 8181`)
- `8185` — worldserver (`WorldServerPort = 8185`)
- `8086` — worldserver (aux/metric)
- `3307` — MySQL (`3306` inside the compose network)

The neighbouring AzerothCore stack keeps the original `3724`/`8085`/`3306`/`7878`/`8081`/`8082`.

---

## Project: bots — player bot framework (NEW)

A second, independent workstream in this repository: a **server-side player bot framework**
for TrinityCore master, shipped as an **out-of-tree C++ patch series** in
`local_sql_fixes/cpp/patches/` (rebased on `master` `6155a12ae8f4`). It runs on top of the
existing Midnight stack; the base server instructions above are unaffected unless
`Bot.Enabled` is on.

> **Packaging (current: the 2026-09-24 hybrid workflow).** The framework is developed on a local
> **`bots`** branch in `trinitycore/` (HEAD `ae91169c5d`, 77 commits) and **published** as the
> out-of-tree series `local_sql_fixes/cpp/patches/` by `local_sql_fixes/cpp/work.sh publish`
> (`integrate` replays `slice/*` branches onto `bots` first; `promote` rebuilds the image and
> re-stands the live stack). `docker/Dockerfile.trinitycore` applies `patches/` at build time and
> **skips** that step when the copied tree already carries the framework, so `trinitycore/` can
> stay on `master` and `./update-trinitycore.sh` keeps fast-forwarding. See *C++ / script fixes*,
> `local_sql_fixes/cpp/README.md` and [`docs/dev-stacks.md`](docs/dev-stacks.md).

> **Open work lives in [`ROADMAP.md`](ROADMAP.md)** (the flat, priority-ordered list of what is
> still open, with full designs) and **the shipped items in
> [`ROADMAP-done.md`](ROADMAP-done.md)** (same item numbers, with their design, evidence and
> patch). This file keeps the current
> status, the architecture/feature sections, the configuration and the build/verify
> commands. Handoff summary as of 2026-09-26: the
> series is 65 patches, five human bots level and quest the Zygor routes on the local
> image, each bot's route frontier is persisted in `characters.character_bot_route`, and
> Chromie Time (patch 0065) is settable per bot with `.bots chromietime`.

> **Verified live in the P0 run (2026-09-24):** `skipped 21 already-satisfied step(s),
> now at 29/155` (the pre-filter jumps to the frontier in one tick);
> `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47` and
> `looted 'Kobold Miner' (entry 40)` (the item hunt, five bots at once);
> `completed objectives for quest 47`; `turned in quest 47`, `turned in quest 60`,
> `turned in quest 62`; `credited the exploration at the guide point instead of its
> bound trigger(s) (id 88 (map 0, -9843, 127, 5, radius 10, ...))`; quests 47/60/62 all
> reach `status = 1`. The previously stuck prerequisite chain then cascades exactly as
> the old handoff hypothesised: `turned in quest 26150` (its `PrevQuestID` is 60) and
> then `accepted quest 106`, `accepted quest 85`, `accepted quest 88`,
> `accepted quest 76` — quests no bot could ever take before, because their chain head
> never completed. Rewarded quests per bot: 18/18/19/19/15.
>
> **Resume commands:**
> ```bash
> local_sql_fixes/cpp/work.sh status                  # branch / series / upstream state FIRST
> local_sql_fixes/cpp/work.sh publish                 # if you worked on the bots branch
> local_sql_fixes/cpp/apply-patches.sh --check        # series still applies
> ./build-trinitycore.sh --print-plan                 # which build mode (series vs tree)
> ./build-trinitycore.sh                             # rebuild local image (ccache is fast)
> docker compose up -d --force-recreate worldserver bnetserver
> tools/rotation-compiler/import-rotations.sh        # if bot_rotation data changed
> tools/gear-compiler/import-gear.sh                 # compile + import bot_gear* data
> tools/gear-compiler/import-gear.sh --check         # row counts only
> docker logs wowmidnight-worldserver 2>&1 | grep -i bot
> tail -f logs/worldserver/Server.log | grep -iE 'rotation|resurrected|repaired|hazard'
> ```

### Status

| Component | Status |
|---|---|
| Out-of-tree patch series (`local_sql_fixes/cpp/patches/`) | ✅ extracted from the old `bots` commit; `bots` branch retired |
| Patch applied by the Docker build (host tree stays clean) | ✅ `docker/Dockerfile.trinitycore` + `APPLY_LOCAL_PATCHES` build arg |
| `update-trinitycore.sh` patch-aware fast-forward | ✅ preflights the series against `origin/master`, aborts before building on conflict |
| Reference study of `mod-playerbots` (AzerothCore) | ✅ done — integration points mapped |
| `src/server/game/Bots/` subsystem (`BotMgr`) | ✅ written (patch 0001) |
| Socket-less `WorldSession` support in core | ✅ written (patch 0001) |
| `Bot.*` config | ✅ written (dist in patch 0001 + live config) |
| Local image rebuilt from patched `master` | ✅ built (`trinitycore/trinitycore:local`, `worldserver --version` = `6155a12ae8f4+ ... (master branch)`) |
| **Initial goal** (account `bot@bot`/`bot` → human warrior → Elwynn start → login) | ✅ **achieved and verified** |
| GM commands `.bots login/logout` (RBAC, GM level 3) | ✅ implemented + verified (patch 0002, permissions 1000/1001 → role 192) |
| Bot session cleanup on logout | ✅ fixed (patch 0003 — no more dangling `World::m_sessions` pointer) |
| Party/raid invites (`.bots invite`, `/invite`, `Bot.AcceptInvites`) | ✅ implemented + verified (patch 0004, permission 1002 → role 192) |
| Per-bot game accounts (several bots online at once) | ✅ implemented + verified (patch 0005) |
| Commands `.bots create` / `.bots list` | ✅ implemented + verified (patch 0005, permissions 1003/1004 → role 192) |
| **Per-bot AI loop** (`BotAI` — grouped bots follow the group leader) | ✅ **implemented + verified (patch 0006)** |
| **Bot goals** (`BotGoal` — one overarching goal per bot; `leveling` active below max level) | ✅ **implemented + verified (patch 0007)** |
| `state goal` party/raid chat reply | ✅ **implemented + verified (patch 0007)** |
| **Goal persistence** (`character_bot_goal` DB table + `.bots goal` command) | ✅ **implemented + verified (patch 0008)** |
| **Questing controller** (`BotGoal::Questing` + `BotQuestMgr`, M1 route) | ✅ **implemented + verified (patch 0009)** |
| **Bot object visibility fix** (`PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` for bot sessions) | ✅ **fixed + verified (patch 0009)** |
| **Guide compiler output imported** (`characters.bot_guide_step`, Zygor-only: 147,862 rows / 645 guides — the first import produced 841 *keys* for the same steps, which a later re-import collapsed) | ✅ **run + imported + verified (2026-09-24)** |
| **M2: DB-driven guide routes** (`BotGuideMgr` + `bot_guide_map`, patch 0010) | ✅ **implemented + verified live (2026-09-24)** |
| **Looting + simulated auto-sell** (`BotLootMgr`, patch 0011) | ✅ **implemented + verified live (2026-09-24)** |
| **Ground-effect avoidance** (`BotQuestMgr::AvoidHazards`, patch 0012) | ✅ **implemented + verified live (2026-09-24)** |
| **Class ability rotation (M4)** (`BotRotationMgr` + `bot_rotation*`, SBA data, Fury first) | ✅ **implemented + verified live (2026-09-25, patch 0013)** |
| `.bots rotation` command + `state rotation` chat reply (RBAC 1006) | ✅ **implemented (2026-09-25, patch 0013)** |
| Level-gated rotation (`bot_rotation.min_level`) | ✅ **implemented + verified live (2026-09-25)** |
|**Pre-spec baseline rotation** (`bot_rotation` spec ids `100000 + class`, patch 0014)|✅ **implemented + verified live (2026-09-25)**|
|**Class-default rotation for every class** (`bot_rotation_spec`; bots stay on the pre-spec "initial" specialization, so without a row per class every non-warrior bot went auto-attack-only at level 10)|✅ **implemented + verified live (2026-09-25)**|
|**Default gates** for rotation steps without a `bot_rotation_condition` row (`DefaultGatesPass`: no recast while the spell's aura is up, heals only below 90 % HP; patch 0022)|✅ **implemented + verified live (2026-09-25)**|
|**Target-side default gate** (`DefaultGatesPass`: a periodic damage/leech aura is only re-applied within 3 s of expiry, so a DoT is not recast every tick; patch 0037)|✅ **implemented + verified live (2026-09-25)** — 48 → 1 cast per aura lifetime|
|**Utility layer** (interrupt + defensive per class; `bot_rotation_condition.target_casting` + `CLASS_UTILITY` in the rotation compiler; patch 0038)|✅ **implemented + verified live (2026-09-25)** — `6552` on a casting caster, `184364` at the 35 % health gate|
|**`.bots problems` command** (list open/fixed quest defects + per-reason summary, `fix <questId> <reason>`; RBAC 1007, patch 0039)|✅ **implemented + verified live (2026-09-25)**|
|**Item id in the compiled route** (`bot_guide_step.item_id` from the guide's `use …##<id>`, preferred over the inventory scan; patch 0040)|✅ **implemented + verified live (2026-09-25)**|
|**ClassCodex condition drafts** (`tools/rotation-compiler/compile_classcodex.py` → reviewable `rotations_utility`-style SQL draft + report; roadmap item 2)|✅ **tool shipped + first reviewed row live (2026-09-25)** — shadow `SW:D` execute gate at <20 %; per-spec proc/aura rows stay review-only|
|**Gear advisor data** (Zygor stat weights → `bot_gear*`, `tools/gear-compiler/`)|✅ **compiled + imported + verified (2026-09-25)**|
|**Bot autogear runtime** (`BotGearMgr` + `Bot.AutoGear.*`, patch 0041; roadmap item 4)|✅ **implemented + verified live (2026-09-25)** — scores/validates/equips from the bags, the swap keeps the replaced item in the bags, `.bots gear` reports the verdicts|
|**Rotation learns passive proc providers** (patch 0042; roadmap item 9)|✅ **implemented + verified live (2026-09-25)** — the guard that hid Victory Rush was the level floor, not missing data (`does not know rotation spell 34428 yet (level 1 < 5)`)|
|**Travel time estimates** (`BotTravelMgr` + `Bot.Travel.Estimates`, patch 0043; roadmap item 5, slice 1)|✅ **implemented + verified live (2026-09-25)** — walk/mount priced from the mmaps path (great-circle fallback marked), hearth gated on the hearthstone item, its cooldown and the homebind gain; `walk 16 s, mount 12 s (x1.6, +2 s mount-up), hearth n/a (not closer to the homebind (bot 109 yd, bind 1282 yd))`. The executor and the taxi/portal/transit modes stay open|
|**Rotation skip log throttled** (one line per bot + spell, reset on level change/logout; patch 0044)|✅ **implemented + verified live (2026-09-25)** — 9 405 of 9 913 log lines → 7 skip lines in the first minute|
|**A bot with no chosen goal quests** (the derived default is `Questing`, not the leader-following `Leveling`; patch 0045)|✅ **implemented + verified live (2026-09-25)** — every auto-login pool bot used to stand still forever|
|**Gameobject item loot** (`BotLootMgr::LootGameObject` + `StoreLootView`; the drop-source hunt is creature-first, gameobject second; patch 0046)|✅ **implemented + verified live (2026-09-25)** — `looted gameobject 'Bundle of Wood' (entry 176793) for item 13872 of quest 5545` ×10 then `turned in quest 5545`; `no_drop_source` stops climbing|
|**GAMEOBJECT + TALKTO objectives** (`CreditGameObjectObjective` / `CreditTalkToObjective`, patch 0047)|✅ **implemented + verified live (2026-09-25)** — a goober credited quest 877's objective inside `GameObject::Use` (quest left COMPLETE), `talked to 'Sanitron 500'` → `turned in quest 27635`|
|**Objective credit is not re-attempted once refused** (`State::ObjectiveCreditStalled`, patch 0048)|✅ **implemented + verified live (2026-09-25)** — one `used gameobject` + one `gave up on ... for this step` line against a 4/s loop|
|**Map-aware route selection** (`BotGuideRoute::MapId` + `_guideMaps` + the chain-aware `SelectRoute`/resume/chain guards, patch 0049)|✅ **implemented + verified live (2026-09-25)** — two bots whose cursor pointed at the Dragonflight guide while standing on map 0 re-routed onto their own continent (`Elwynn Forest (1-70)` / `Human Starter`)|
|**Phase-blocked targets are named** (`target_phased` ledger key from the spawn phases of a creature/gameobject, patches 0050)|✅ **implemented + verified live (2026-09-25)** — 1 130 of 6 583 guide-referenced creature entries have no default-phase spawn at all; the live check recorded `entry 41762 only spawns in phase(s) 169`|
|**Travel executor — the hearthstone** (`BotTravelMgr::TryStartTravel` + `Bot.Travel.Enabled`, patch 0051)|✅ **implemented + verified live (2026-09-25)** — `hearth 225 s beats walk 743 s` → the bot teleported to its homebind and spent one of the two 12.x hearthstone charges, which then reported `recharging`|
|**GameObject quest givers/enders** (`BotGuideMgr::GetQuestStarterGameObject`/`GetQuestEnderGameObject` + `BotQuestMgr::UseGameObjectQuestSource`, patch 0052)|✅ **implemented + verified live (2026-09-25)** — `853 gameobject starter(s)`; Elwynn's `37 → 45 → 71` chain ran through gameobjects 55 and 56 (`turned in quest 37 at gameobject 'A half-eaten body'`, `accepted quest 45 from gameobject 'A half-eaten body'`, `turned in quest 45 at gameobject 'Rolf's corpse'`, `accepted quest 71 from gameobject 'Rolf's corpse'`), all three rewarded, cursor 109 → 134, and no new `no_starter`/`no_ender` rows|
|**Transport helper** (`.bots teleport` / `position` / `save` + `BotMgr::AcknowledgeTeleport`, patch 0053)|✅ **implemented + verified live (2026-09-25)** — a bot is parked where a test needs it in one console line (coordinates / `game_tele` / quest POI / creature spawn, online or parked); found and fixed the reason a bot teleport did nothing: a socket-less session never sends `CMSG_MOVE_TELEPORT_ACK`, so `WaitingForTeleportAck` stuck and every later teleport was refused|
|**Autogear weapon slots + off-hand + reward picks** (`GetCandidateSlots`/`GetTargetSlot`/`EnsureOffHandAbility`/`PickBestQuestRewardIndex`, patch 0054)|✅ **implemented + verified live (2026-09-25)** — the core's `FindEquipSlot` owns the slots (ranged → main hand), the off hand needed the flags a bot never learns (`equipped TH_SWORD (item 2204) in slot 16` = Titan's Grip), and a turn-in logs `picks reward 1 of 2 for quest 46: item 4476` (spec-aware, not positional)|
|**CRITERIA_TREE / PROGRESS_BAR are core-credited** (ledger wording, patch 0055)|✅ **explained + verified live (2026-09-25)** — item 6's "no handler" was wrong: `QuestObjectiveCriteriaMgr` credits a criteria tree when its criteria complete and the core aggregates a progress bar itself, so the ledger now names what did not complete instead of implying a missing handler (both wordings observed in one injected test); no bot-side credit path, by design|
|**Rotation priority overrides** (place a tightly-gated step early; roadmap item 2's placement half)|✅ **implemented + verified live (2026-09-25)** — `compile_rotations.py`'s `PRIORITY_OVERRIDES` moved the shadow execute (`32379`, gated at `target_hp_max = 20`) from index 13 to behind only the interrupt and the defensive, and the shadow priest then cast it in a fight (`rotation cast spell 32379 on 'Riverpaw Mongrel'`); a *correct* gate placed too late used to look exactly like a row that never fires|
|**A mounted bot casts nothing** (`Unit::Dismount()` at the three cast sites; patch 0059)|✅ **implemented + verified live (2026-09-25)** — `Spell::CheckCast` refuses every non-mount spell with `SPELL_FAILED_NOT_MOUNTED` while `IsMounted()`, and the mount executor never dismounted, so the whole rotation (plus quest items and the hearthstone) was dead for a mounted bot: 13 786 `failed with result 88` lines and five bots auto-attacking; after the fix 31 casts in the first minute; see *A mounted bot cannot cast*|
|**A mounted bot attacks nothing** (`Unit::Dismount()` before `Attack`, quest controller + rotation self-defence; patch 0061)|✅ **implemented + verified live (2026-09-25)** — `Unit::Attack` returns false while `IsMounted()`, so a mounted bot never entered combat: `Everard` logged `attacking 'Chasm Slime'` 2 196× for quest 26347 with `objective total 0`; after the fix the mage fought, killed, looted and finished quest 26347; see *A mounted bot cannot attack*|
|**Sell what the gear advisor does not wear** (`BotLootMgr::SellSurplus` + the `Bot.AutoSell.Interval` sweep, patch 0062; roadmap item 43)|✅ **implemented + verified live (2026-09-25)** — the quality ceiling could not clear the silt (the sink is *uncommon* duplicate gear), so the advisor's verdict decides: an item is sold when it is not an upgrade and not a future upgrade (`BotGearVerdict::FutureUpgrade` — a type-level or required-level gate). First sweep: Trailbot 11 / Furybot 20 / Levelbot 15 / Hadrian 16 / Everard 2 items sold, carried items 12–16 → 1–4; quest items, containers, worn gear, heirlooms and zero-price items untouched; see *Selling what the advisor does not wear*|
|**Travel executor — the cross-map taxi, and a portal that lands** (`BotMgr::ContinueTaxiAtMapBoundary` + the cross-map price + the route-travel taxi branch, patch 0063; roadmap item 5's residual)|✅ **implemented + verified live (2026-09-25)** — the taxi now prices an off-map destination (`taxi 1049 s (node 582 -> 26, 11 hop(s), 965 s in the air, fare 80182 copper)`; it refused any before) and the route travel acts on it; the *map change* a client triggers with `CMSG_MOVE_SPLINE_DONE` is done by `BotMgr` (`taxi flight reached the map boundary; continuing onto map 1 at node 7 of path 2301` → `arrived on map 1 for guide '...Darkshore (5-70)'`). The portal mode's landing is verified too (`took the portal (entry 620458) and landed on map 2444`); see *Travel executor: the portal lands a bot, and the cross-map taxi*|
|**Guide selection: every compiled guide is a candidate** (`bot_guide_map` derived from the guides' own band/faction data + the light candidate index, patch 0064)|✅ **implemented + verified live (2026-09-25)** — the table held only the 13 starter guides, so 57 of the 645 compiled guides were reachable; it is now derived (faction from the steps, band from Zygor's label/the step band, `priority = min_level * 1000 + steps`) and `SelectRoute` loads only the winner: **292–313 guides selectable per level band** (57 before), `loaded 624 route candidate(s)` at startup, `Human Starter` still wins at level 1 and the pool's cursors are untouched; see *Guide selection: every compiled guide is a candidate*|
|**Chromie Time (Timewalking Campaigns)** (`UIChromieTimeExpansionInfo` store + `Player::SetChromieTime` + `characters.chromieTimeExpansionId` + `CONDITION_CHROMIE_TIME` (61) + the LFG mask + effect 277 + the CMSG select shell + `.chromietime`/`.bots chromietime`; patch 0065)|✅ **implemented + verified live (2026-09-26)** — `.chromietime list` prints the 9 records the store holds (5 cata / 6 tbc / 7 wotlk / 8 mop / 9 wod / 10 legion / 14 sl / 15 bfa / 16 df); `.bots chromietime Levelbot cata` sets `field=5 mask=0x9 flags0=1` and flips the shipped terrain-swap conditions (swap 1190 `applies: yes` → `no`); the state round-trips through the character row across a logout/login; `.character level <bot> 81` clears it and returns the bot to Stormwind; since patch 0066 the pool enters the timeline for every bot that reaches level 10 (`Bot 'X' entered Chromie Time 16 (df) at level 10`). Not observable here: the LFG mask (the dataset has no loadable random dungeon) and the client drawing its own timeline list; the gossip option → client-UI ids are taken from this client's `GossipNPCOption.db2` (32282/31216); see *Chromie Time (Timewalking Campaigns)*|
|**Not grinding on quests the server cannot run** (`State::GivenUpQuests` + `AdvancePastQuest` + `REWINDS_BEFORE_GIVING_UP` + `IsQuestItemForQuest` + `quest_declined` + the PROGRESS_BAR read fix; patch 0067)|✅ **implemented + verified live (2026-09-26)** — a quest whose objective progress does not move across 3 rewinds is given up on for the route and its steps are skipped as a unit (26209, 26569, 176 live), a structural decline is recorded once as `quest_declined` and skipped (26215) with its successors (26228+), the quest-item path only accepts *this quest's* item, and a PROGRESS_BAR objective is no longer read as trackable. The pool's log turned from one quest's rewind loop into real questing (`hunting 'Kobold Miner' for quest 47`); see *Not grinding on quests the server cannot run*|
|**Rotation condition stack gates** (`self_aura_stacks` / `target_aura_stacks` + the frost mage Ice Lance row + the ClassCodex stack rule; patch 0069)|✅ **implemented + verified live (2026-09-26)** — the first reviewed ClassCodex stack gate ships (spec 64, spell 30455, **2 stacks of aura 44544**), placed at index 2 by `PRIORITY_OVERRIDES` so a proc consumer is actually reached; the manager loads 101 conditions and the row is live in the schema; a withholding gate logs why (`rotation spell 30455 waits for 2 stack(s) of its own aura 44544 (has N)`). The remaining codex steps need a timer column or a proc provider this tree's spell scripts do not produce (no Icicles/Freezing); see *ClassCodex → the compiled rotation*|
|**Travel executor — the teleport spell** (`BotTravelMgr::LoadTeleports`/`PriceTeleport` + `BotQuestMgr::UpdateTeleportPlan` + `Bot.Travel.Teleport`; patch 0070; roadmap item 5's last crossing mode)|✅ **implemented + verified live (2026-09-26)** — 709 teleport spells indexed (portals that create an object for others excluded, instance-bound landings skipped); a bot's own teleports are its known spells plus the on-use spells of the items it carries, priced as cast + 10 s + the walk from the landing, and only when the landing is on the destination's map and ≥100 yd nearer to it than the bot is. Live: a parked mage 2 200 yd from Stormwind priced `teleport 19 s` against `walk 322 s`, cast 42710 and `landed on map 0 at (-8388, 263)`; a spell whose cast does not move the bot is retired for the session|
|**Measured hop times** (`characters.bot_travel_hop` + `LoadTravelHops`/`MeasuredHop`/`RecordTravelHop` + the taxi/protransit plan hooks; patch 0072; roadmap item 5's last slice)|✅ **implemented + verified live (2026-09-26)** — every flight/ride a bot really takes is timed and averaged into `bot_travel_hop` (keyed by the hop); the estimator then prefers it for that exact hop and says so (`taxi 90 s (node 583 -> 584, 2 hop(s), 53 s in the air (measured)`); the loader reports `4 measured travel hop(s) loaded` after a few minutes of the pool taking taxis|
|**ClassCodex-derived cleave gates** (`min_targets` for the steps the client's per-situation lists mark AoE-only; roadmap item 2, `2026_09_25_04_characters_bot_rotation_codex.sql`)|✅ **implemented + verified live (2026-09-25)** — the SBA list is not situation-aware, so six AoE steps were cast on a single target (frost mage Blizzard, frost DK Frostscythe, feral Swipe/Primal Wrath, devastation Pyre, assassination Crimson Tempest); A/B on a parked frost mage: no `190356` against one mob, `190356` ×4 in a 5-mob murloc camp; plus the reviewed havoc Metamorphosis-form steps (`210152` landed in demon form, gated off outside it); see *ClassCodex → the compiled rotation*|
|**Travel executor — the taxi** (`BotTravelMgr::BoardTaxi` + `BotQuestMgr::UpdateTravelPlan` + `Bot.Travel.Taxi`, patches 0057/0058)|✅ **implemented + verified live (2026-09-25)** — `travelling by taxi: 34 s vs walk 137 s (node 2 -> 582, 1 hop(s), 32 s in the air, fare 0 copper, walk 5 yd to the master + 0 yd from the landing)` → `boarded the taxi` → `landed from the taxi (node 582)`, and the cursor moved on from Goldshire; a destination lying between its own node and another loses the price and is walked, and a hop with no node near it records `no_travel_mode`|
|**Travel executor — the mount** (`BotTravelMgr::EnsureMountAbility`/`TryStartMount`, patch 0057)|✅ **implemented + verified live (2026-09-25)** — the client's own data already gives a level-10 bot the riding skill and its mount spells (a fresh level-12 bot had `SKILL_RIDING` 150 and knew spell 458 before any bot code ran), so the bot-side path fills gaps (level-tier riding, a mount the core says it can summon) and casts the summon when riding beats walking; the estimate prints the real speed (`already mounted, 14.0 yd/s`) and prices an already-mounted bot at the speed it has|
|**Far (cross-map) bot teleport** (`BotMgr::AcknowledgeTeleport`, patch 0057)|✅ **implemented + verified live (2026-09-25)** — a socket-less session never sends the suspend-token/world-port responses, so a far teleport parked the bot between maps forever; `WorldSession::HandleMoveWorldportAck()` (the core's public server-side entry point) completes it — `teleported from (-9285.0, 855.9) map 0 to (1600.0, -4400.0, 5.0) map 1`, and `.bots position` then reported it in world on map 1|
|**Phase-blocked targets are now reachable** (`BotQuestMgr::PhaseBotInto`, patch 0056)|✅ **implemented + verified live (2026-09-25)** — the step applies the target's phases (`PhasingHandler::AddPhase`) and `Advance` removes them, at the kill step, the item hunt, TALKTO, the GAMEOBJECT objective and the giver/ender searches; verified on quest 25979's phase-169 `Helm's Bed Surger`, which patch 0050 could only record as unreachable (`phased into phase(s) of creature entry 41762` → the bot fought it)|
| General corpse recovery (`BotAI`, `Bot.CorpseRecovery.Enabled`) | ✅ **implemented + verified live (2026-09-25)** |
| Simulated free auto-repair (`BotLootMgr::RepairEquipment`, `Bot.AutoRepair.Enabled`) | ✅ **implemented + verified live (2026-09-25)** |
| Ground-effect avoidance stall fix (`HazardAvoidCount`) | ✅ **implemented + verified live (2026-09-25)** |
| **Quest-item use on objectives** (`BotQuestMgr::TryUseQuestItemOnObjective` / `DoUse`, patch 0015) | ✅ **implemented + verified live (2026-09-25)** |
| **Turn-in retry** (`RewindToQuestObjectives` / `RewindToUnfinishedQuest`, patch 0015) | ✅ **implemented + verified live (2026-09-25)** |
| **Random bot names** (`.bots create random` via `sDB2Manager.GetNameGenEntry`, patch 0016) | ✅ **implemented + verified live (2026-09-25)** |
| **Five bots leveling at once** (human warrior/mage/paladin/monk/priest) | ✅ **verified live (2026-09-25)** |
| **Kill-step quest resolution** (patch 0017; kill gated by its own quest, not the last `objective`) | ✅ **implemented + verified live (2026-09-25)** |
| Multi-target objective step no longer abandoned halfway (`HasIncompleteQuestItemObjective`, patch 0020) | ✅ **implemented + verified live (2026-09-25)** |
| Quest step timeouts configurable (`Bot.Questing.*`, patch 0019) | ✅ **implemented (2026-09-25)** |
|**Zygor next-guide chaining** (`bot_guide_next` + `BotGuideMgr::GetNextRoute`, patch 0021)|✅ **implemented + verified live (2026-09-25)**|
|**Auto-login every bot at server start** (`Bot.AutoLogin.Min`/`Max`) | ✅ **implemented + verified live (2026-09-25, patch 0035)** — 5 bots up at startup, `Max` enforced, see *Bot roster + auto-login pool*. Roadmap item 22 |
|**Bot travel optimizer** (walk / mount / taxi / hearthstone / portal / transit, Zygor `LibRover` model) | ✅ **slices 1–5 shipped** (`BotTravelMgr`: walk/mount/hearthstone/taxi/portal/transit prices, patch 0043; the hearthstone executor 0051; the taxi + mount 0057; the **portal and transit modes + travel to a cross-map guide** 0060, verified live 2026-09-25 — `Varien` boarded "The Lady Mehley" at Menethil and stepped off on map 1); what is left is the cross-map taxi's own boundary handshake, measured (rather than estimated) hop times, Zygor's per-step `nohearth` and scripted rides. Roadmap item 5 |
|**Rotation priority lists authored from ClassCodex** (client addon's per class/spec priority prose → `bot_rotation_condition` SQL drafts) | ❌ **not implemented** — reference located and format examined 2026-09-25. Roadmap item 2 |
|**Step diagnostics** (`Bot.Questing.Debug`: step cursor + why a step cannot proceed; patches 0023/0025/0026) | ✅ **implemented + verified live (2026-09-25)** |
|**Distant accept travels to its giver** (accept gets the travel watchdog, NPC search 400 yd; patch 0024) | ✅ **implemented + verified live (2026-09-25)** — quest 37112 accepted + turned in |
|**Every skipped quest step explains itself** (accept gate breakdown incl. `CanTakeQuest`'s checks, turn-in/objective/kill/use guards, unresolved `goto`, `talk`, unknown actions; patch 0027) | ✅ **implemented + verified live (2026-09-24)** — the "silent skips" it exposed are correct class/race-variant and already-rewarded skips |
|**Item objectives are hunted** (`collect` steps resolve their drop source via `creature_loot_template` → `creature_template_difficulty.LootID` and kill+loot it; shared `LootKilledTarget`; patch 0027) | ✅ **implemented + verified live (2026-09-24)** — `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47` |
|**Distant objective creatures are walked to, not chased** (point move beyond 30 yd; `MoveChase` silently stalls on a rejected long spline; patch 0029) | ✅ **implemented + verified live (2026-09-24)** — root cause of the 150 yd stand-still found in the log (25 rejected player splines) |
|**Hunt keeps its target** (no per-tick 250 yd grid re-scan; patch 0030) | ✅ **implemented (2026-09-24)** |
|**AREATRIGGER ("explore") objectives are credited** (guide's own exploration point via the core's own credit calls, incl. `AreaExploredOrEventHappens` for `QUEST_FLAGS_COMPLETION_AREA_TRIGGER`; faithful trigger announce kept when a bound trigger is at that point; patch 0031) | ✅ **implemented + verified live (2026-09-24)** — quest 62 credited for all five bots and turned in (`turned in quest 62`); the bound rows are stale (server-side: trigger 88 at `-9843, 127, z 5`, 197 at `-9796, 157, z 25`, i.e. deep underground vs. the kobold camp at z 62-71) |
|**Rejected approach splines are retried** (a dropped spline leaves the point generator installed but motionless; retry when the target does not get closer; patch 0032) | ✅ **implemented (2026-09-24)** — 32 `_checkPathLengths` rejections seen live |
|**Route pre-filter** (`SkipSatisfiedSteps`: the cursor seeks past steps the bot has already satisfied instead of re-walking them after every restart; patch 0033) | ✅ **implemented + verified live (2026-09-24)** — `skipped 21 already-satisfied step(s), now at 29/155` in one tick (was a ~12-minute walk); motivated by 340/160/96/60 already-done steps logged in one run |
|**Persisted route cursor** (`character_bot_route`: guide key + step + goal, written as the cursor moves and on logout, resumed on login when the goal is unchanged; patch 0034) | ✅ **implemented + verified live (2026-09-24)** — see *Persisted guide cursor* |
|**Fast C++ iteration** (`dev-loop.sh`: long-lived builder container + incremental make + artifact-only deploy; 2026-09-25) | ✅ **verified live (2026-09-25)** — 3 s build + 21 s worldserver restart for a one-file change vs ~50 s image build + recreate; see *1c. Fast C++ iteration* and [`docs/build-tooling.md`](docs/build-tooling.md) |
|**Item objectives complete and turn in** (the hunt's end-to-end result) | ✅ **verified live (2026-09-24)** — quests 47 (10× Gold Dust) and 60 (8× Large Candle) reach `status = 1` and log `turned in quest 47` / `turned in quest 60` for several bots |
|**Persisted bot roster** (`characters.character_bot_roster`: guid ↔ game account ↔ enabled, `last_login`/`last_logout`; the existing bots are adopted at startup; patch 0035) | ✅ **implemented + verified live (2026-09-25)** — roadmap item 21, see *Bot roster + auto-login pool* and the `bot pool:` entry under *Verified results* |
|**Auto-login pool + relogin on disconnect** (`BotPoolMgr`: create up to `Bot.AutoLogin.Min`, keep up to `Max` online, relog a lost bot, park a disabled one, retry a failed login with a backoff; patch 0035) | ✅ **implemented + verified live (2026-09-25)** — roadmap items 21/22; park/unpark/relogin/hard-cap all exercised live against the running server |
|**Quest-defect triage ledger** (`characters.bot_problematic_quests`: one row per distinct structural quest defect, first sighting logged at error level, repeats only counted at debug level, `Bot.Questing.LogProblems`; patch 0036) | ✅ **implemented + verified live (2026-09-25)** — roadmap item 7 → 25; the live rows expose the gameobject starter/ender gap as the root cause of the Elwynn/Exile's Reach chains, see *Quest-defect triage ledger* and the `bot problems:` entry under *Verified results* |

### Verified result (2026-09-23)

`Bot.Enabled = 1` is set in `configs/worldserver.conf`; after
`./build-trinitycore.sh` + `docker compose up -d --force-recreate worldserver`:

```
Initialize Bot framework...
Bot framework enabled, spawning test bot...
Character 'Botwarrior' already exists (Player-1-00000005)
Bot login holder queued for Player-1-00000005 (account 2)
Logging in bot 'Player-1-00000005' on account 2 (2#1)
Bot login holder ready for account 2 ([Player: Account: 2])
```

```
+----+----------+--------+-------------------+-----------------+
| id | username | online | battlenet_account | battlenet_index |
|  2 | 2#1      |      1 |                 2 |               1 |
+----+----------+--------+-------------------+-----------------+

+------+---------+------------+------+-------+-------+--------+------------+-----+-------------+-------------+
| guid | account | name       | race | class | level | online | createMode | map | position_x  | position_y  |
|    5 |       2 | Botwarrior |    1 |     1 |     1 |      1 |          0 |   0 | -8914.57    | -133.909    |
+------+---------+------------+------+-------+-------+--------+------------+-----+-------------+-------------+
```

The position is **Northshire/Elwynn Forest** (map 0, human racial start) and
`createMode = 0` = `PlayerCreateMode::Normal` → the Elwynn experience, not Exile's Reach.
A full *create-then-login* run (fresh account + fresh character + login in one startup)
was also verified end-to-end.

### Verified result: `.bots` commands (2026-09-23)

Patch 0002/0003 built into `trinitycore/trinitycore:local` and applied with
`docker compose up -d --force-recreate worldserver bnetserver`. The auth auto-updater
applied `2026_09_23_01_auth.sql`:

```
>> Applying update "2026_09_23_01_auth.sql" '3E951C3'...
```

```
id    name
1000  Command: bots login
1001  Command: bots logout

id   linkedId
192  1000
192  1001
```

Running the commands on the worldserver console (`Console::Yes`; in-game the same commands
use the `.` prefix):

```
TC> bots login Botwarrior
Logging in bot 'Player-1-00000005' on account 2 (2#1)
TC> Bot 'Botwarrior' is logging in.
TC> Bot login holder ready for account 2 ([Player: Account: 2])

TC> bots logout Botwarrior
TC> Bot 'Botwarrior' has been logged out.

TC> bots login Botwarrior
TC> Bot 'Botwarrior' is already logged in.
TC> bots logout Botwarrior
TC> Bot 'Botwarrior' is not currently logged in.
TC> bots login Nobodyy
TC> No character named 'Nobodyy' exists.
```

After the logout→login cycle the character is back online (`online = 1`, map 0,
Elwynn start position) and the worldserver keeps running — before patch 0003 this cycle
crashed the server (dangling `World::m_sessions` pointer) and Docker restarted it.

### Verified result: party/raid invites (2026-09-23)

Patch 0004 was verified on the live stack by logging in a second bot (`Chana`, account 1)
and driving the invite path. `Bot.AcceptInvites = 1`:

```
TC> bots testrawinvite Chana Botwarrior
TEST: raw invite sent
Bot 'Botwarrior' accepting group invite
```

```
mysql> SELECT * FROM group_member;
guid  memberGuid  memberFlags  subgroup  roles
1     1           0            0         0
1     5           0            0         0
```

`Bot.AcceptInvites = 0` (worldserver restarted so the config is re-read):

```
TC> bots testrawinvite Chana Botwarrior
TEST: raw invite sent
Bot 'Botwarrior' ignoring group invite (Bot.AcceptInvites = 0)
    -> group_member stays empty (bot not grouped)

TC> bots testinvite Chana Botwarrior
Bot invites are disabled (Bot.AcceptInvites = 0).
```

The two `test*invite` commands were temporary console helpers used only for this test
(so the flow could be driven without a live client); they are **not** part of patch 0004.
The shipped command is in-game-only `.bots invite <botname>`.

### Verified result: per-bot accounts + `.bots create`/`list` (2026-09-23)

Patch 0005 was verified on the live stack (worldserver console; the same commands use the
`.` prefix in-game):

```
TC> bots list
Logged-in bots (1):
| Botwarrior     | Player-1-00000005        | 2#1          | in world |

TC> bots create Trailbot
Created bot 'Trailbot' (guid Player-1-00000006) on game account 2#2.

TC> bots create Trailbot
Bot 'Trailbot' already exists (guid Player-1-00000006) on game account 2#2.

TC> bots login Trailbot
Bot 'Trailbot' is logging in.

TC> bots list
Logged-in bots (2):
| Botwarrior     | Player-1-00000005        | 2#1          | in world |
| Trailbot       | Player-1-00000006        | 2#2          | in world |
```

```
mysql> SELECT id, username, battlenet_account, battlenet_index FROM auth.account;
id  username  battlenet_account  battlenet_index
1   1#1       1                  1
2   2#1       2                  1
4   2#2       2                  2

mysql> SELECT guid, account, name, online FROM characters WHERE name IN ('Botwarrior','Trailbot');
guid  account  name        online
5     2        Botwarrior  1
6     4        Trailbot    1
```

Both bots are online at the same time on separate game accounts (`2#1` and `2#2`) under the
same Battle.net account `2`, with `restarts=0` — the old single-account limitation is gone.
`Trailbot` was logged out afterwards to restore the documented baseline (`Botwarrior`
only); its character and `2#2` account remain for further testing.

### Verified result: per-bot AI loop / follow-the-leader (2026-09-23)

Patch 0006 adds the per-bot AI loop. `BotMgr::Update()` attaches a `BotAI`
(`PlayerAI` subclass) to every bot that has entered the world; the AI is then
ticked by the normal `Player::Update()` → `Unit::AIUpdateTick()` path. A bot that
is a member of a group follows the group leader (normally the human player); a
bot with no group, that is dead/off-world, or that is the leader itself stays
idle. The target is re-evaluated every tick, so group/leader changes, leader
logout and map changes are handled.

Because the worldserver console cannot run the in-game-only `.bots invite`
command, the flow was driven with a temporary console helper (`bots testgroup`)
that calls the same `BotMgr::InviteBotToGroup` path. Two bots were logged in
(`Botwarrior` `2#1`, `Trailbot` `2#2`), then grouped and the leader moved:

```
TC> bots testgroup Botwarrior Trailbot
Bot 'Trailbot' accepting group invite
Formed group: 'Botwarrior' leads, 'Trailbot' follows.

TC> bots testpos Botwarrior
'Botwarrior' pos (-8884.57, -133.91, 80.80) map 0 leader Player-1-00000005
TC> bots testpos Trailbot
'Trailbot' pos (-8889.46, -134.93, 80.81) map 0 leader Player-1-00000005
```

`Botwarrior` had been moved to `-8884.57, -133.91` (its original position was
`-8914.57, -133.91`); `Trailbot` followed and stopped ~5 yards behind it
(2-yard follow distance plus combat reach/pathing lag). Logging the leader out
left `Trailbot` with an offline leader guid, so its `BotAI` stopped following.
`restarts=0` throughout. The temporary `testgroup`/`testpos`/`testmove` helpers
were **not** shipped; they are not part of patch 0006.

### Verified result: bot goals / `state goal` (2026-09-24)

Patch 0007 was built into `trinitycore/trinitycore:local` (clean checkout; the Dockerfile
reported `Applied 7 local patch(es)`) and verified on the live stack:

- `.bots list` prints the derived goal for every bot:

  ```
  TC> bots list
  Logged-in bots (1):
  | Botwarrior     | Player-1-00000005        | 2#1          | leveling   | in world |
  ```

- The full party-chat path was driven with a temporary console helper that calls the same
  `WorldSession::HandleChatMessage(CHAT_MSG_PARTY, LANG_COMMON, "state goal")` a human
  client uses. Two bots (`Botwarrior` `2#1`, `Trailbot` `2#2`) were online and in a group;
  every bot in the group answered in party chat and the worldserver logged:

  ```
  TC> bots testgoalstate Botwarrior
  Bot 'Trailbot' answered 'state goal' in group chat with 'leveling'
  Bot 'Botwarrior' answered 'state goal' in group chat with 'leveling'
  ```

  (The sender is itself a bot in this test, so it also answered; a human sender is not a
  bot session and would not. The bot's `Server.log` records the same lines.)

- The temporary `testgroup`/`testgoalstate` helpers were **not** shipped: they were removed,
  the host tree reset to vanilla `master`, and the final image was rebuilt from the patch
  series. The console then lists only the real subcommands and the goal still reports as
  `leveling`.

### Verified result: goal persistence (2026-09-24)

Patch 0008 was built into `trinitycore/trinitycore:local` (clean checkout; the Dockerfile
reported `Applied 8 local patch(es)`) and verified on the live stack. The worldserver
auto-updater created the table and the RBAC row:

```
>> Applying update "2026_09_24_00_auth.sql" '38ACBB0'...
>> Applying update "2026_09_24_00_characters.sql" 'FA567A3'...
```

```
CREATE TABLE `character_bot_goal` (
  `guid` bigint unsigned NOT NULL,
  `goal` tinyint unsigned NOT NULL DEFAULT '0',
  PRIMARY KEY (`guid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

mysql> SELECT c.guid, c.name, c.level, g.goal FROM characters c
         LEFT JOIN character_bot_goal g ON g.guid = c.guid;
+------+------------+-------+------+
| guid | name       | level | goal |
+------+------------+-------+------+
|    5 | Botwarrior |     1 |    1 |
|    6 | Trailbot   |     1 | NULL |   -- offline: row created on next login
+------+------------+-------+------+
```

- When `Bot.Enabled` logged the test bot in, `LoadBotGoal` inserted the derived default
  (`goal = 1` = leveling).
- `.bots goal Botwarrior raiding` set and persisted a non-default goal:

  ```
  TC> bots goal Botwarrior raiding
  Bot 'Botwarrior' goal set to 'raiding'.
  TC> bots list
  | Botwarrior     | Player-1-00000005        | 2#1          | raiding    | in world |
  ```

  and `characters.character_bot_goal` then held `goal = 2`.
- `docker compose restart worldserver` reloaded the bot with the stored goal: after the
  restart `.bots list` still showed `raiding`, proving the value was read from the DB
  rather than re-derived from the level.
- The goal was set back to `leveling` to restore the documented baseline, and the final
  image was rebuilt clean from the patch series (`Applied 8 local patch(es)`);
  `restarts=0`.

### Verified result: questing controller / M1 (2026-09-24)

Patch 0009 adds `BotGoal::Questing` and `BotQuestMgr` and was built into
`trinitycore/trinitycore:local` (clean build, Dockerfile reported
`Applied 9 local patch(es)`). The bot was given the questing goal
(`character_bot_goal.goal = 5`, equivalent to `.bots goal Botwarrior questing`) and
restarted. On the live stack it ran the hard-coded human-warrior Northshire route
end-to-end:

```
Attached BotAI to bot 'Botwarrior'
Bot 'Botwarrior' starting quest route 'human-warrior-northshire'
Bot 'Botwarrior' attacking 'Blackrock Worg' (entry 49871)
Bot 'Botwarrior' completed objectives for quest 28766
Bot 'Botwarrior' turned in quest 28766
Bot 'Botwarrior' attacking 'Blackrock Spy' (entry 49874)
Bot 'Botwarrior' completed objectives for quest 28774
Bot 'Botwarrior' turned in quest 28774
Bot 'Botwarrior' finished quest route 'human-warrior-northshire'
```

- `characters` went from level 1 to **level 3**; MySQL `characters.character_queststatus`
  no longer held 28766/28774 (both rewarded).
- No crash: `docker inspect` `RestartCount = 0` across the whole run.
- The route is **idempotent**: after a later restart the controller re-selected the same
  guide, saw both quests were already rewarded, and finished immediately (no re-grind).

**Blocking core bug found and fixed (patch 0009).** The bot could path to and follow a
Blackrock Worg but never actually attack it (`validTarget=false`, `canSee=false`). The
cause was not phasing, invisibility, stealth or conditions — all of those passed. It was
`Player::CanNeverSee`:

```cpp
// WorldSession::HandlePlayerLogin only set the flag when the client's time-sync
// queue was non-empty; a socket-less bot never fills it.
return !HasPlayerLocalFlag(PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME)
    || WorldObject::CanNeverSee(obj, ignorePhaseShift);
```

With the flag unset this returns `true` for every object, so `IsValidAttackTarget` ->
`CanSeeOrDetect` failed and `DoMeleeAttackIfReady` never swung. `HandlePlayerLogin` now
sets `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` for `IsBotSession()`. Every
future bot target/interaction feature depends on this fix.

### Gotchas discovered while getting the first login working

1. **Bot character names must be alphabetic.** The name was passed straight to
   `Player::Create`, which does *not* run `ObjectMgr::CheckPlayerName`. The row was
   created, but `Player::LoadFromDB` rejects an invalid name (it sets `AT_LOGIN_RENAME`
   and returns false), so the login silently bounced. `EnsureCharacter` now calls
   `ObjectMgr::CheckPlayerName(..., true)` first and logs a clear error. Names with
   digits (e.g. `Botwarrior2`) are invalid.
2. **Character insert must be committed before login.** `Player::SaveToDB(true)` commits
   asynchronously; logging in immediately could race the insert (`LoadFromDB: not found`).
   `EnsureCharacter` now uses `CharacterDatabase.AsyncCommitTransaction(...)` and waits on
   the returned `TransactionCallback::m_future` before returning.
3. **`DatabaseWorkerPool::DirectCommitTransaction` is not safe here.** It is unused
   elsewhere in TrinityCore and asserts (`ASSERTION FAILED: m_mStmt`) because the free
   connection it grabs has not prepared the character-insert statements. Use
   `AsyncCommitTransaction` + a future wait instead (the same path the core character
   create handler uses).
4. **The creation session and the login session are different objects.** The creation
   session is temporary and deleted after `SaveToDB`; `LoginBot` creates a fresh
   socket-less session that is registered with the world.

### Initial goal (this milestone)

Use account user **`bot@bot`** / password **`bot`** to create a **new human warrior**,
choose the **Elwynn Forest** starting experience (i.e. the racial start, **not** Exile's
Reach), and **log in** (enter the world). Success criteria:

1. `auth.battlenet_accounts` gets a `BOT@BOT` row; `auth.account` gets its game account
   (`<bnetId>#1`, password `bot`).
2. `characters.characters` contains a level-1 human (`race=1`) warrior (`class=1`)
   with `createMode = Normal` (not NPE) at the Northshire/Elwynn position.
3. The character is online (`characters.online = 1`), present in the world, and
   `worldserver` logs the normal login banner for it.

### Reference: how mod-playerbots does it (and how TC differs)

The upstream reference is <https://github.com/mod-playerbots/mod-playerbots> (an
**AzerothCore** module; 1400+ files). The relevant skeleton is small:

- `src/Bot/Factory/RandomPlayerbotFactory.cpp` creates accounts
  (`sAccountMgr->CreateAccount`) and characters (`new Player(session)` +
  `player->Create(guid, characterInfo)` + `SaveToDB`), then
  `AddCharacterCacheEntry`.
- `src/Bot/PlayerbotMgr.cpp` logs a bot in with a socket-less `WorldSession` and calls
  `session->HandlePlayerLoginFromDB(holder)` — an **AzerothCore-only** core entry point
  that loads the character from a `LoginQueryHolder` without the network handshake.

**TrinityCore master is not an AzerothCore fork**, so neither the module system nor
`HandlePlayerLoginFromDB` exists:

- TrinityCore has **no AzerothCore-style `modules/` system**. The game library is
  populated by CMake globbing (`CollectAndAddSourceFiles`/`CollectIncludeDirectories` in
  `cmake/macros/AutoCollect.cmake`), so a new directory under `src/server/game/` is
  compiled and its headers are on the include path with **no CMake changes**.
  The natural home is therefore **`src/server/game/Bots/`**, alongside the existing
  TrinityCore-native `AuctionHouseBot/` subsystem (same singleton + `World` wiring
  pattern).
- TrinityCore's real login entry point is `WorldSession::HandlePlayerLogin(LoginQueryHolder const&)`
  (`src/server/game/Handlers/CharacterHandler.cpp`). It is public, but `LoginQueryHolder`
  is file-local to that translation unit, so bots cannot build one from outside. We added
  a tiny public wrapper **`WorldSession::HandleBotPlayerLogin(ObjectGuid)`** in the same
  `.cpp` that constructs the holder and registers it via `AddQueryHolderCallback`.
- Bots are **socket-less**. `World::UpdateSessions()` deletes any session whose
  `WorldSession::Update()` returns false, and `Update()` returns false whenever
  `m_Socket[CONNECTION_TYPE_REALM]` is null — which would immediately destroy a bot. A new
  per-session **`_isBotSession`** flag makes `Update()` skip the idle-kick and keep
  socket-less bot sessions alive, and makes `SendPacket()` silently drop all outgoing
  packets (there is no client).

### Files

All of the `src/` changes below live in the out-of-tree patch series under
`local_sql_fixes/cpp/patches/`, **not** in `trinitycore/` itself. The Dockerfile applies
the series (in lexical order) during the build; see *Packaging: out-of-tree C++ patches*
below.

Added (by patch 0001):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotMgr.h` | `BotMgr` singleton (`sBotMgr`): framework lifecycle + account/character/login APIs. |
| `src/server/game/Bots/BotMgr.cpp` | Implementation. Account creation, character creation/save, login, logout, `Bot.Test.*` spawn. |

Modified (minimal core hooks, by patch 0001):

| File | Change |
|---|---|
| `src/server/game/Server/WorldSession.h` | `_isBotSession` flag + `SetBotSession`/`IsBotSession`; declares `HandleBotPlayerLogin(ObjectGuid)`. |
| `src/server/game/Server/WorldSession.cpp` | Init the flag; skip idle-kick for bots; keep bots in the session map; drop bot packets in `SendPacket`. |
| `src/server/game/Handlers/CharacterHandler.cpp` | `WorldSession::HandleBotPlayerLogin` — builds `LoginQueryHolder`, calls `HandlePlayerLogin`. |
| `src/server/game/World/World.cpp` | `sBotMgr->Initialize()` in `SetInitialWorldSettings()`; `sBotMgr->Update(diff)` in `World::Update()`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents the `Bot.*` options. |
| `configs/worldserver.conf` | Live stack config with the `Bot.*` options (test bot enabled) — **not** part of the patch (bind-mounted). |

Added (by patch 0002 — GM commands):

| File | Purpose |
|---|---|
| `src/server/scripts/Commands/cs_bots.cpp` | `bots_commandscript` with `.bots login <name>` / `.bots logout <name>`. |
| `sql/updates/auth/master/2026_09_23_01_auth.sql` | RBAC permissions `1000`/`1001`, linked to role `192` (administrator, security level 3). |

Modified (by patch 0002):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `LoginBotByName` / `LogoutBotByName` (character-cache lookup, case-insensitive, resolves the Battle.net account). |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_LOGIN = 1000`, `RBAC_PERM_COMMAND_BOTS_LOGOUT = 1001` (custom 1000+ range). |
| `src/server/scripts/Commands/cs_script_loader.cpp` | Registers `AddSC_bots_commandscript()`. |

Modified (by patch 0003 — logout session cleanup):

| File | Change |
|---|---|
| `src/server/game/Server/WorldSession.h` | `_botLogoutRequested` flag + `RequestBotLogout`/`IsBotLogoutRequested`. |
| `src/server/game/Server/WorldSession.cpp` | Bot sessions stay alive until logout is requested, then return `false` so `World::UpdateSessions()` erases and deletes them (saving a freshly loaded player first). |
| `src/server/game/Bots/BotMgr.cpp` | `LogoutBot` marks the session for removal instead of deleting it while World still owns it. |

Added (by patch 0004 — party/raid invites):

| File | Purpose |
|---|---|
| `sql/updates/auth/master/2026_09_23_02_auth.sql` | RBAC permission `1002` (`.bots invite`), linked to role `192`. |

Modified (by patch 0004):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `HandleBotGroupInvite` (accept or ignore, driven by `Bot.AcceptInvites`) and `InviteBotToGroup` (feeds the normal invite path). |
| `src/server/game/Handlers/GroupHandler.cpp` | `HandlePartyInviteOpcode` calls `sBotMgr->HandleBotGroupInvite(...)` after sending `SMSG_PARTY_INVITE`. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots invite <name>` (`Console::No`, needs a player). |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_INVITE = 1002`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.AcceptInvites`. |

Added (by patch 0005 — per-bot accounts + create/list):

| File | Purpose |
|---|---|
| `sql/updates/auth/master/2026_09_23_03_auth.sql` | RBAC permissions `1003`/`1004` (`.bots create` / `.bots list`), linked to role `192`. |

Modified (by patch 0005):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | New `BotInfo`/`BotCreationResult`; `EnsureBattlenetAccount`, `EnsureBotGameAccount` (per-bot game accounts), `CreateBot`, `GetBotInfos`; `LoginBot`/`EnsureCharacter` resolve the real game account name. `EnsureAccount` removed. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots create <name> [race] [class] [gender]` and `.bots list`. |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_CREATE = 1003`, `RBAC_PERM_COMMAND_BOTS_LIST = 1004`. |
| `src/server/worldserver/worldserver.conf.dist` | Clarifies `Bot.Test.Email`/`Password` as the shared account and `Bot.Test.*` as `.bots create` defaults. |

Added (by patch 0006 — per-bot AI loop):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotAI.h` | `BotAI` (`PlayerAI` subclass): per-bot AI loop. |
| `src/server/game/Bots/BotAI.cpp` | Follow-the-group-leader logic (`Bot.Follow.Enabled`/`Bot.Follow.Distance`). |

Modified (by patch 0006):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `Update()` attaches a `BotAI` to every in-world bot player (idempotent, guarded by `GetAI()`). |
| `src/server/game/Entities/Player/Player.h` | Public `SetPlayerAI(UnitAI*)` wrapper around the protected `Unit::SetAI()`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Follow.Enabled` / `Bot.Follow.Distance`. |

Modified (by patch 0007 — bot goals; no new files):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.h` | `enum class BotGoal { None, Leveling, Raiding, Dungeoning, PvPing }`, `GetBotGoalName`, `BotMgr::GetBotGoal(Player*)`, `BotMgr::HandleGroupChat`, `BotInfo::Goal`. |
| `src/server/game/Bots/BotMgr.cpp` | Derives `Leveling` below max level; answers the `state goal` party/raid chat command as each bot; `GetBotInfos` reports the goal. |
| `src/server/game/Bots/BotAI.cpp` | Consults the goal before acting (leveling → follow; no goal → idle). |
| `src/server/game/Handlers/ChatHandler.cpp` | `CHAT_MSG_PARTY`/`CHAT_MSG_RAID` broadcast calls `sBotMgr->HandleGroupChat(...)`. |
| `src/server/scripts/Commands/cs_bots.cpp` | `.bots list` prints the current goal. |

Added (by patch 0008 — goal persistence):

| File | Purpose |
|---|---|
| `sql/updates/characters/master/2026_09_24_00_characters.sql` | Creates `character_bot_goal` (`guid`, `goal`) — the persisted per-character goal. |
| `sql/updates/auth/master/2026_09_24_00_auth.sql` | RBAC permission `1005` (`.bots goal`), linked to role `192`. |

Modified (by patch 0008):

| File | Change |
|---|---|
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_CHARACTER_BOT_GOAL` / `CHAR_REP_CHARACTER_BOT_GOAL` prepared statements. |
| `src/server/game/Bots/BotMgr.{h,cpp}` | `_botGoals` cache; `LoadBotGoal` (load or derive+persist on login), `SaveBotGoal`, `SetBotGoalByName`, `ParseBotGoal`; `GetBotGoal` returns the persisted goal. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots goal <name> <goal>`. |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_GOAL = 1005`. |

Added (by patch 0011 — looting + simulated auto-sell):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotLootMgr.h` | `BotLootMgr` singleton (`sBotLootMgr`): `LootCreature` (money + items + quest credit) and the simulated vendor sale (`SellJunk` as shipped; **`SellSurplus` since patch 0062** — what the gear advisor does not wear). |
| `src/server/game/Bots/BotLootMgr.cpp` | Drives `Player::SendLoot` / `HandleLootMoneyOpcode` / `StoreLootItem` / `DoLootRelease`; sells carried surplus, crediting the vendor sell price. |

Modified (by patch 0011):

| File | Change |
|---|---|
| `src/server/game/Bots/BotQuestMgr.cpp` | `DoKill` loots the corpse of the creature it just killed before selecting a new target. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Loot.Enabled`, `Bot.Loot.Money`, `Bot.AutoSell.Enabled`, `Bot.AutoSell.Interval`, `Bot.AutoSell.MaxQuality`. |

Modified (by patch 0012 — ground-effect avoidance; no new files):

| File | Change |
|---|---|
| `src/server/game/Bots/BotQuestMgr.h` | `State::HazardAvoidActive`/`HazardSource`; `AvoidHazards` declaration. |
| `src/server/game/Bots/BotQuestMgr.cpp` | `IsHarmfulGroundSpell`, `GetCreatureHazardRadius` and `AvoidHazards`; called before each guide step. Scans dynamic objects and creatures with harmful periodic-trigger auras, moves out of the effect. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Avoid.Hazards`. |

Added (by patch 0013 — class ability rotations, M4):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotRotationMgr.h` | `BotRotationMgr` singleton (`sBotRotationMgr`): target/combat/condition structs, spec resolution, `.bots rotation`/`state rotation` helpers. |
| `src/server/game/Bots/BotRotationMgr.cpp` | Loads `bot_rotation`/`bot_rotation_condition`/`bot_rotation_spec`, teaches the bot its spec kit, evaluates the condition layer and casts the first usable spell. |
| `sql/updates/auth/master/2026_09_25_00_auth.sql` | RBAC permission `1006` (`.bots rotation`), linked to role `192`. |

Modified (by patch 0013):

| File | Change |
|---|---|
| `src/server/game/Bots/BotAI.cpp` | Calls `sBotRotationMgr->UpdateBot(me, diff)` for every bot (general combat layer, all goals). |
| `src/server/game/Bots/BotMgr.{h,cpp}` | Loads the rotation override on login, stops the manager on logout, adds the rotation column to `.bots list`, handles the `state rotation` chat reply and delegates `GetBotRotationSpec`/`SetBotRotationByName`. |
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_BOT_ROTATION`, `CHAR_SEL_BOT_ROTATION_CONDITIONS`, `CHAR_SEL_BOT_ROTATION_SPEC`, `CHAR_SEL_CHARACTER_BOT_ROTATION`, `CHAR_REP_CHARACTER_BOT_ROTATION`. |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_ROTATION = 1006`. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots rotation <botname> [spec]` and the rotation column in `.bots list`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Rotation.Enabled` / `Bot.Rotation.LearnSpells` / `Bot.Rotation.Debug`. |

Added (by patch 0035 — persisted bot roster + auto-login pool):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotPoolMgr.h` | `BotPoolMgr` singleton (`sBotPoolMgr`): the persisted roster (`guid` ↔ game account ↔ `enabled`), the startup pool (`AdoptExistingBots`, `EnsureMinimumRoster` for `Bot.AutoLogin.Min`, `StartPool` for `Max`) and the reconcile (`Reconcile`: desired online set, park a disabled/online bot, relogin a lost one, log out a surplus, retry with backoff). |
| `src/server/game/Bots/BotPoolMgr.cpp` | Roster load + boot adoption from the shared Battle.net account, the reconcile loop and its per-bot retry/backoff bookkeeping. |
| `sql/updates/characters/master/2026_09_25_02_characters.sql` | `character_bot_roster` (`guid`, `account_id`, `enabled`, `last_login`, `last_logout`). |

Modified (by patch 0035):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `Initialize` starts the pool (and skips `SpawnTestBot` while it is active), `Update` ticks it, `Shutdown` stops it; `CreateBot` registers the bot in the roster; `LoginBot`/`LogoutBot` record `last_login`/`last_logout`; `LoginBotByName`/`LogoutBotByName` enable/park the roster entry. |
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_BOT_ROSTER`, `CHAR_UPS_BOT_ROSTER`, `CHAR_UPD_BOT_ROSTER_LOGIN`, `CHAR_UPD_BOT_ROSTER_LOGOUT`. |
| `src/server/scripts/Commands/cs_bots.cpp` | `.bots list` prints the pool state; `.bots login`/`logout` report roster membership/parking. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.AutoLogin.Min` / `Bot.AutoLogin.Max`. |

Added (by patch 0036 — quest-defect triage ledger):

| File | Purpose |
|---|---|
| `sql/updates/characters/master/2026_09_25_03_characters.sql` | `bot_problematic_quests`: one row per distinct structural quest defect (`quest_id`, `reason`, `race`, `class` = PK, plus `detail`, `guide_key`, `step_index`, `occurrences`, `first_seen`, `last_seen`, `fixed`). |

Modified (by patch 0036):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `LoadBotProblems` (called from `Initialize`) fills the in-memory known-defect set from the table; `RecordQuestProblem` is the single write path — first sighting inserts + `TC_LOG_ERROR`, a known defect only counts `occurrences`/`last_seen` up (one `INSERT … ON DUPLICATE KEY UPDATE`) and logs at debug level; `Bot.Questing.LogProblems = 0` keeps the error lines and skips the persistence. |
| `src/server/game/Bots/BotQuestMgr.{h,cpp}` | The ten `PROBLEM_*` reason keys, `ClassifyTakeQuestFailure` (class/race/level variants are correct skips, prerequisites and every other gate are defects), the helper details (`DescribeMissingStarter`/`DescribeMissingEnder` separate "no starter at all" from "only a gameobject one"; `DescribeMissingDropSource` does the same for `gameobject_loot_template`; `DescribeUnhandledObjectives` names the objective types the controller cannot credit), `RecordProblem` (throttled to one record per step + reason) and its call sites at the `DoAccept`/`DoTurnIn`/`DoHint`/`DoUse` exits plus the `UpdateBot` step watchdog. |
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_BOT_PROBLEMS` (load the known defects), `CHAR_UPS_BOT_PROBLEM` (insert-or-count-up). |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Questing.LogProblems`. |

Packaging files (outside `trinitycore/`, tracked normally):

| File | Purpose |
|---|---|
| `local_sql_fixes/cpp/patches/000{1,2,3,4,5,6,7,8}-*.patch` | The framework + `.bots` commands + logout fix + invite support + per-bot accounts + follow AI + bot goals + goal persistence as a `git format-patch` series (source of truth), applied in lexical order. Patch 0010 adds the DB-driven Zygor routes, patch 0011 adds looting + the simulated vendor sale, patch 0012 adds harmful ground-effect avoidance, patch 0013 adds the class ability rotation engine (M4, Fury first), patch 0014 adds the pre-spec class baseline rotation and patch 0036 adds the quest-defect triage ledger (the full list is in *Packaging: dev branch + out-of-tree C++ patch series*). |
| `local_sql_fixes/cpp/apply-patches.sh` | `--check` / `--apply` / `--revert` / `--list` helper for the series. |
| `local_sql_fixes/cpp/README.md` | Packaging strategy + rebase/authoring workflow. |
| `docker/Dockerfile.trinitycore` | Copies `patches/` and `git apply`s it in the builder (`APPLY_LOCAL_PATCHES` build arg, default `1`). |
| `dev-tools/wowdb2/` | **The project's client-data (DB2/WDC5) reader** (roadmap item 51, owner: this repository). `wowdb2/wdc5.py` is the format (both physical layouts, all five compressions, strings, id/record-copy/parent-lookup tables), `wowdb2/tables.py` is **generated** from `DB2Metadata.h` + `DB2LoadInfo.h` by `gen_tables.py`, and every file is validated against its layout on open (the drift check `wowdb2 check` runs) so the C++ metadata stays the single source of truth. CLI: `dev-tools/wowdb2/bin/wowdb2 {tables,fields,get,find,item,quest,check}`; oh-my-pi tool: `.omp/tools/wow_db2.ts`. Extend *this* package instead of adding another DB2 reader. |
| `tools/rotation-compiler/compile_rotations.py` | Reads the `AssistedCombat*` DB2 files (through `dev-tools/wowdb2`) and emits the per-spec spell priority list into `characters.bot_rotation` (local data, not committed); also builds the per-class pre-spec baseline rotation under spec ids `100000 + class`. |
| `tools/rotation-compiler/import-rotations.sh` | Applies the rotation schema and imports the compiled data into the live `characters` DB. |
| `local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql` | Rotation schema + hand-authored Fury conditions + class default spec map. |
|`local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`|Hand-authored conditions for the pre-spec class baseline rotation (patch 0014).|
|`local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql`|Schema + Zygor-key→core-data maps for autogearing (`bot_gear_ruleset`, `bot_gear_stat_weight`, `bot_gear_itemtype_weight`, `bot_gear_stat_map`, `bot_gear_itemtype_map`). The stat weights themselves are compiled locally and never committed.|
|`tools/gear-compiler/compile_gear.py`|Parses Zygor's `Item-Statweights.lua` into `bot_gear*` rows (reads `ChrSpecialization`/`Item` through `dev-tools/wowdb2`); `--check` / `--coverage` report ruleset counts and how many client items each mapped item type matches.|
|`tools/gear-compiler/import-gear.sh`|Applies the gear schema, compiles the stat weights and imports them (idempotent).|
|`docs/bot-autogearing.md`|Autogearing design: the addon's scoring/validity/equip rules, what the server replaces, the `BotGearMgr` runtime plan and the verification plan.|
|`build-trinitycore.sh`|Adds `--no-patches` and `--print-plan`; preflights the series before compiling and detects a working tree that already carries the framework (no double `git apply`); warns when local `master` is not `origin/master`.|
| `update-trinitycore.sh` | Fast-forward guard + `origin/master` patch preflight; `--no-patches` passthrough; reports/rebase (`--rebase-bots`) the local `bots` dev branch. |
|`local_sql_fixes/cpp/work.sh`|Hybrid workflow: `start` (branch seeded one commit per patch), `status`, `rebase` (fetch + rebase onto `origin/master`), `publish` (re-export `patches/` with stable names/numbers, verify against `master`), `finish` (back to `master`), `log`.|

### Flow (what the framework does)

1. `World::SetInitialWorldSettings()` calls `sBotMgr->Initialize()`, which loads the guide
   routes and rotations, then `sBotPoolMgr->Initialize()`: the persisted roster is loaded,
   the bot characters of the shared Battle.net account are adopted into it, and — when
   `Bot.AutoLogin.Min`/`Max` configure a pool — the missing bots are created and up to
   `Max` of them are logged in. With the pool inactive but `Bot.Enabled=1`, `SpawnTestBot()`
   logs in the single `Bot.Test.CharacterName` bot instead.
2. `CreateBot()` → `EnsureBattlenetAccount()` (creates `Bot.Test.Email` + its first game
   account if needed), `EnsureBotGameAccount()` (reuses the character's account or an empty
   one, else creates a new `<bnetId>#N` game account), then `EnsureCharacter()`. Every bot
   this creates — like every bot `.bots create` creates — is registered in the persisted
   roster (`character_bot_roster`).
3. `EnsureCharacter(...)` → `new Player(session)` + `Player::Create(guid, &createInfo)` +
   `ObjectMgr::CheckPlayerName` + transactional `SaveToDB` (waited to completion) +
   `sCharacterCache->AddCharacterCacheEntry(...)`. `UseNPE=false` selects
   the Normal (racial) create mode → human starts in **Northshire/Elwynn Forest**.
4. `LoginBot(...)` restores the bot's persisted goal (`LoadBotGoal`, deriving and storing
   the default if the bot has no row yet), creates a socket-less `WorldSession` flagged as
   a bot, registers it with `sWorld->AddSession()`, then calls
   `session->HandleBotPlayerLogin(guid)`.
5. On the next `World::UpdateSessions()` tick the login query holder resolves and
   `WorldSession::HandlePlayerLogin()` loads the character and adds it to its map — the bot
   is in the world. The framework owns the session in `_botSessions` and can log it out.
6. `BotMgr::Update()` (called from `World::Update()`, before `sMapMgr->Update()`) first ticks
   `sBotPoolMgr->Update()` — the roster reconcile: relog an enabled bot whose session is
   gone, log out a bot the roster disabled, tear down and retry a login that never produced
   a player (parking the bot after repeated failures) — and then attaches a
   `BotAI` to every bot player that has entered the world and does not already have an AI.
   `BotAI::UpdateAI()` then runs from the normal `Player::Update()` → `Unit::AIUpdateTick()`
   path: the bot's goal dictates the behaviour. Under the leveling goal a grouped bot
   follows its group leader (see *Per-bot AI loop* / *Bot goals* below); a bot with no goal
   (e.g. max level) idles.
7. Every `BotAI::UpdateAI()` tick also calls `sBotRotationMgr->UpdateBot()` (patch 0013),
   the general combat layer: it keeps self buffs up out of combat and, in combat, casts
   the first usable spell from the selected spec's `bot_rotation` list whose
   `bot_rotation_condition` gates pass.

### Configuration (`Bot.*`)

| Option | Default | Meaning |
|---|---|---|
| `Bot.Enabled` | `0` | Start the bot framework on world startup. Starts the auto-login pool (see `Bot.AutoLogin.*`), or the single `Bot.Test.CharacterName` bot when the pool is inactive. The live `configs/worldserver.conf` sets `1`. |
| `Bot.AutoLogin.Min` | `0` | Size of the auto-login pool (patch 0035): at startup the framework creates bots (random `NameGen.db2` names, `Bot.Test.Race/Class/Gender/UseNPE`) until the persisted roster holds `Min` enabled bots, then logs in up to `Max`. Live config: `20`. |
| `Bot.AutoLogin.Max` | `0` | Most bots the pool keeps online. `0` = no cap (every enabled roster bot comes up). Both `0` leaves the pool inactive and keeps the single-bot `Bot.Test.CharacterName` path. Live config: `40` (the 20 enabled bots come up; the cap allows growth). |
| `Bot.Test.Email` | `bot@bot` | Shared Battle.net account owning all bots (each bot gets its own game account under it). Its characters are adopted into the roster at startup. |
| `Bot.Test.Password` | `bot` | Password of the shared Battle.net account and the per-bot game accounts. |
| `Bot.Test.CharacterName` | `Botwarrior` | Auto-spawned test bot character. |
| `Bot.Test.Race` | `1` | Default race for the test bot and `.bots create`. |
| `Bot.Test.Class` | `1` | Default class for the test bot and `.bots create`. |
| `Bot.Test.Gender` | `0` | Default gender for the test bot and `.bots create`. |
| `Bot.Test.UseNPE` | `0` | `0` = racial start (Elwynn), `1` = Exile's Reach (test bot and `.bots create`). |
| `Bot.AcceptInvites` | `1` | How the bot answers party/raid invites (in-game `/invite` and `.bots invite`): `1` = accept, `0` = ignore. |
| `Bot.Follow.Enabled` | `1` | Enable the per-bot follow AI (grouped bots follow the group leader). `0` disables it. |
| `Bot.Follow.Distance` | `2.0` | Distance in yards the bot tries to keep behind the leader while following. |
| `Bot.Loot.Enabled` | `1` | Loot corpses the questing bot kills (money, items and quest credit). `0` disables looting. |
| `Bot.Loot.Money` | `1` | Also take the money on a corpse, not just the items. |
| `Bot.AutoSell.Enabled` | `1` | Simulate a vendor sale for a bot with no vendor to visit (patch 0062): everything the bot carries that the gear advisor would not wear — not an upgrade for its slot, and not an upgrade it will be able to wear at a higher level — is destroyed and its vendor sell price credited. Quest/key/protected items, heirlooms and containers are never sold and worn equipment is never touched. `0` leaves loot the bot cannot carry on the corpse. |
| `Bot.AutoSell.Interval` | `60` | Seconds between "sell what the advisor does not wear" sweeps (`BotAI`, patch 0062), run after the gear pass so anything the advisor wants is already worn. This is what keeps the money accumulating instead of waiting for a full bag. `0` keeps only the sale made when a loot needs the room. |
| `Bot.AutoSell.MaxQuality` | `1` | **Fallback only**: the ceiling used when the gear advisor cannot judge the bot (`bot_gear*` not loaded, or no ruleset for its class/spec). With advisor data loaded the quality of an item plays no part — it is sold because the advisor would never wear it. `0` = Poor, `1` = Common, `2` = Uncommon, ... |
| `Bot.Avoid.Hazards` | `1` | Walk the questing bot out of harmful ground effects (persistent area auras and creatures with damaging periodic-trigger auras). Positive ground effects are ignored. |
| `Bot.Travel.Enabled` | `1` | Execute the picked travel mode when starting it needs an action (patch 0051). The only such mode is the **hearthstone**: when the destination is at least 100 yd closer to the homebind than the bot, item **6948** is carried, the spell history is ready (`SpellHistory::IsReady`, i.e. a charge is available) and the priced trip beats the walk by more than 60 s, the bot casts it and walks on from its homebind. At most one attempt per guide step. `0` leaves bots walking everywhere and only prices the modes. |
| `Bot.Travel.Taxi` | `1` | Execute a flight (taxi) when it beats walking (patch 0057). The bot walks to the nearest flight-master node of its faction, learns the route's nodes on its taximask (what the flight master's gossip window would have taught it) and starts the core's own flight (`Player::ActivateTaxiPathTo` with no flight master - no known-node, level or distance check, only a route and the fare). Chosen when it beats the walk by more than 30 s; a guide step marked `|noway` must not be walked at all, so there any ready mode is taken and a hop with no mode left is recorded in the ledger as `no_travel_mode`. `0` prices the taxi but never flies it. |
| `Bot.Travel.Portal` | `1` | Use a portal gameobject when it beats walking (patch 0060). The index is built from the world DB: every spawned gameobject of type `SPELLCASTER` whose spell actually teleports (a `TELEPORT_UNITS` effect with a `spell_target_position` row) and whose destination is a world map. The bot walks to the portal that lands on the destination's map, runs the `GameObject::Use` a client's click ends in and continues from the landing — including across maps. Chosen when it beats the walk by more than 20 s, or when walking is impossible. `0` prices the portal but never uses it. |
| `Bot.Travel.Transit` | `1` | Ride a boat/zeppelin/tram when it beats walking (patch 0061). Routes come from the core's own transports (the `transports` table + the transport path the core builds); the docks are the path's STOP nodes with the scheduled arrival/departure the core computes per segment, so the wait is priced from the transport's own cycle timer. The bot walks to the pier, waits, boards (becoming a passenger the transport repositions every tick — a cross-continent route teleports it along) and steps off at the landing pier. Chosen when it beats the walk by more than 30 s, or when walking is impossible. `0` prices the transit but never boards. |
| `Bot.Travel.Estimates` | `1` | Price the candidate travel modes (walk / mount / hearthstone / taxi / portal / transit) in seconds for every guide travel target and log the estimate next to the step (debug level `bots`, `BotTravelMgr`, patch 0043). **Estimation only** — no mode is executed by this switch, so the prices can be compared with what the bot does. Walk/mount = the mmaps path over the bot's own run speed (mount = ×1.6 plus a 2 s mount-up), hearth = the spell's cast time plus Zygor's 55 s price plus the walk from the homebind, taxi = the walk to the flight master + the flight over the core's taxi graph + the walk from the landing, portal = the walk to the gameobject + a 10 s portal price + the walk from the landing, transit = the walk to the pier + the wait from the transport's own cycle + the ride over the core's scheduled dock times + the walk from the landing pier. A destination on another map reports `DifferentMap` for the modes that cannot cross. `0` disables the estimate and its line. |
| `Bot.Questing.Debug` | `0` | Explain why a guide step cannot proceed — which accept check failed (`ExplainAcceptFailure`), a kill target that is not a quest objective, the quest's objective total while killing, turn-in/objective fallbacks — once per step and reason. Diagnostic only. **(patch 0023)** |
| `Bot.Questing.LogProblems` | `1` | Record the structural quest defects a bot hits in `characters.bot_problematic_quests` (one row per distinct defect, `occurrences` counted up; the first sighting also logs an error, repeats only at debug level). Correct skips (class/race variants, already-rewarded content) are never recorded. `0` keeps the error lines but turns the persistence off. **(patch 0036)** |
| `Bot.Rotation.Enabled` | `1` | Execute the bot's class ability rotation (patch 0013). The ordered spell list is compiled from Blizzard's Single Button Assistant data into `characters.bot_rotation`. `0` leaves bots on auto-attack only. |
| `Bot.Rotation.LearnSpells` | `1` | Teach a bot the spells of its selected rotation. Bots never use the talent/spec UI, so without this they know no abilities at all. |
| `Bot.Rotation.Debug` | `0` | Log every successful rotation cast, the first failed attempt per `(bot, spell)` (both at debug level) and why the rotation is idle for a bot — `no rotation spec`, `spec has no steps`, `casting/channeling`, `out of combat (every step requires it)` — once per bot + reason per level. Used when tuning `bot_rotation_condition` and when a bot "just stands there". |
| `Bot.CorpseRecovery.Enabled` | `1` | Bring a dead/ghost bot back to life at full health after a short delay, clearing its corpse/ghost flag. Runs for every bot, whatever its goal. |
| `Bot.AutoRepair.Enabled` | `1` | Simulated free repair of a bot's equipment. Bots have no vendor to visit, so damaged items are restored to full durability; without it a weapon breaks and the bot silently loses its weapon abilities. |
| `Bot.AutoGear.Enabled` | `1` | Run the autogear advisor: score the items a bot carries against its rotation spec's compiled Zygor weights and equip the best candidate per slot (patch 0041). `0` leaves the equipment untouched. |
| `Bot.AutoGear.MinQuality` | `1` | Lowest item quality the advisor may equip (`0` = Poor, `1` = Common, `2` = Uncommon, ...). |
| `Bot.AutoGear.SellReplaced` | `1` | Auto-sell the item a swap replaced (through the simulated vendor sale) instead of keeping it in the bags. |
| `Bot.ChromieTime.Expansion` | `cata` (dist; live: `df`) | The Chromie Time (Timewalking Campaigns) timeline every bot without one is put into once it is old enough for one (patch 0066) — an era (`classic`, `tbc`, `wotlk`, `cata`, `mop`, `wod`, `legion`, `bfa`, `sl`, `df`), a `UIChromieTimeExpansionInfo` record id (`.chromietime list` prints this client's), or `0`/`off` to leave bots out. A bot that already carries a timeline (an explicit `.bots chromietime`, a restored row) is not touched, so the command stays authoritative for one bot while the policy covers the pool. Re-read every 30 s, so `.reload config` reaches it. The live config uses `df`: at level 60 the same Elwynn quests report quest level 60 / 8150 XP in it and level 30 / 410 XP without. |

The bot's account is **not** a GM account and has no password special-casing: it is a
normal Battle.net/game account created exactly like `.bnetaccount create` would.

### GM commands (`.bots`)

Patch 0002 adds `src/server/scripts/Commands/cs_bots.cpp`, a regular TrinityCore
`CommandScript` (the same mechanism as `.ahbot` / `.server`), so bots can be driven at
runtime without editing `Bot.Enabled`:

```
.bots create <name|random> [race] [class] [gender]  # create a bot (own game account) offline
.bots login  <botname>                        # enable the bot in the roster + log it in
.bots logout <botname>                        # log the bot out and park it (roster: disabled)
.bots invite <botname>                        # invite the bot to your group (in-game only)
.bots goal   <botname> <goal>                 # set + persist the bot's goal (none|leveling|raiding|dungeoning|pvping)
.bots rotation <botname> [spec]               # show / set + persist the bot's rotation (auto|fury|arms|protection|...)
.bots gear   <botname> [<limit>]              # what the autogear advisor thinks of the items it carries
.bots problems [open|fixed] [<limit>]         # the quest-defect ledger (work list)
.bots problems fix <questId> <reason>         # mark a defect fixed
.bots teleport <botname> <x> <y> [z] [map]    # put a bot at a position (online: teleport; parked: write the row)
.bots teleport <botname> <game_tele name>     # ... or at a `game_tele` target (`.tele` names)
.bots teleport <botname> quest <id>           # ... or at a quest's point of interest
.bots teleport <botname> creature <entry>     # ... or at the nearest spawn of a creature entry
.bots position <botname>                      # where the bot is NOW (live for an online bot)
.bots save   [<botname>]                      # flush the character row, so a DB read is trustworthy
.bots chromietime <botname> [<era|id>|off]    # the bot's Chromie Time timeline (online: applied live; parked: written)
.bots list                                    # pool state + active bot sessions (account, goal, rotation, frontier)
```

The name is resolved through the character cache and is **case-insensitive**
(`normalizePlayerName`); the character's game account, Battle.net account and email are
derived automatically. `create` allocates a **dedicated game account** for the bot under the
shared `Bot.Test.Email` Battle.net account (see below) and reports it; `login` enables the
bot in the persisted roster and reuses the same `BotMgr::LoginBot` path as the startup pool;
`logout` **parks** the bot (`character_bot_roster.enabled = 0`) and marks the session for
removal by `World::UpdateSessions()` (patch 0003), so the auto-login pool leaves it offline
until `.bots login`; `invite` runs the normal party-invite path (patch 0004); `problems`
reads and closes the quest-defect ledger (patch 0039, see *Quest-defect triage ledger*). `list` starts
with the pool state (`active, 5 enabled of 9 rostered, 5 online`) and then prints each
session's name, guid, game account, goal, rotation and route frontier
(`Human Starter@29/155`, patch 0034) plus its world state. `goal` persists the goal to
`character_bot_goal` (patch 0008; see *Bot goals*).

Access is gated by eight new RBAC permissions in the reserved **custom 1000+ range**:

| Permission | Id | Command |
|---|---|---|
| `RBAC_PERM_COMMAND_BOTS_LOGIN` | 1000 | `.bots login` |
| `RBAC_PERM_COMMAND_BOTS_LOGOUT` | 1001 | `.bots logout` |
| `RBAC_PERM_COMMAND_BOTS_INVITE` | 1002 | `.bots invite` |
| `RBAC_PERM_COMMAND_BOTS_CREATE` | 1003 | `.bots create` |
| `RBAC_PERM_COMMAND_BOTS_LIST` | 1004 | `.bots list` |
| `RBAC_PERM_COMMAND_BOTS_GOAL` | 1005 | `.bots goal` |
| `RBAC_PERM_COMMAND_BOTS_ROTATION` | 1006 | `.bots rotation` |
| `RBAC_PERM_COMMAND_BOTS_PROBLEMS` | 1007 | `.bots problems` |
| `RBAC_PERM_COMMAND_BOTS_GEAR` | 1008 | `.bots gear` |
| `RBAC_PERM_COMMAND_BOTS_TELEPORT` | 1009 | `.bots teleport` |
| `RBAC_PERM_COMMAND_BOTS_POSITION` | 1010 | `.bots position` |
| `RBAC_PERM_COMMAND_BOTS_SAVE` | 1011 | `.bots save` |
| `RBAC_PERM_COMMAND_CHROMIE_TIME` | 1012 | `.chromietime` |
| `RBAC_PERM_COMMAND_BOTS_CHROMIE_TIME` | 1013 | `.bots chromietime` |

All fourteen are linked to role **192** (`administrator`), which
`rbac_default_permissions` maps to security level **3** (`SEC_ADMINISTRATOR`) only. The
rows are installed by `sql/updates/auth/master/2026_09_23_01_auth.sql` (login/logout),
`.../2026_09_23_02_auth.sql` (invite), `.../2026_09_23_03_auth.sql` (create/list),
`.../2026_09_24_00_auth.sql` (goal), `.../2026_09_25_00_auth.sql` (rotation),
`.../2026_09_25_01_auth.sql` (problems), `.../2026_09_25_02_auth.sql` (gear) and
`.../2026_09_25_03_auth.sql` (teleport/position/save), applied
by the worldserver auto-updater, so a GM level 3 account gets the commands while lower
GM levels do not.

### Per-bot game accounts (patch 0005)

Originally every bot under `Bot.Test.Email` shared game account `<bnetId>#1`, so only one
could be online at a time. `BotMgr::EnsureBotGameAccount` now gives each bot its own game
account under that Battle.net account:

1. if the character already exists, its game account is authoritative (reused);
2. otherwise an existing **empty** game account of the Battle.net account is reused (e.g.
   left behind by an earlier failed create);
3. otherwise a new `<bnetId>#N` game account is created via `AccountMgr::CreateAccount(
   ..., bnetAccountId, bnetIndex)`.

`LoginBot` and `EnsureCharacter` now resolve the real account name via `AccountMgr::GetName`
instead of assuming `#1`. Verified with two bots online at once on `2#1` and `2#2`.

> **Shipped (2026-09-25).** The autogearing runtime (`BotGearMgr`) is **patch 0041** and
> `Bot.AutoGear.Enabled = 1` in the live config; `Bot.AutoGear.Enabled = 0` in the dist file if
> the advisor should be off. The re-equip loop its first live run found is fixed (the equip
> sequence now mirrors `HandleAutoEquipItemOpcode`) and the whole path is verified live — see
> `ROADMAP-done.md` item 4. Item 5's slices 1–4 (estimates, the hearthstone, the taxi, the
> mount) have since shipped too (`ROADMAP.md` item 5 holds what is left: portal/transit and the
> cross-map taxi), and item 6 is down to `PROGRESS_BAR`.

> **Test bots left in the roster.** Parking bots for a verification can trip the pool's
> `Bot.AutoLogin.Min` rule, which *creates* bots while fewer than `Min` are enabled. The
> item-8 verification did exactly that, so the roster now also holds `Varien` (guid 15,
> created by hand for the route test) and `Halian` (guid 16, created by the pool) — both
> parked (`enabled = 0`), so the documented five-bot pool is unchanged. The autogear
> verification (patch 0054) added `Dallin` (guid 17, a level-10 rogue created to observe the
> off hand; the pool's hard cap logged it out again and it is parked too). The travel-executor
> verification (patch 0057) added `Bruce` (guid 18, level 12 — the cross-map `.bots teleport`) and
> `Harold` (guid 19, level 12 — the riding/mount check); both are parked, and the verification's
> test state (the Elwynn hop's route cursor and a quest status on `Varien`) was restored.
> The ClassCodex cleave-gate / demon-form verification (2026-09-25) added `Havoctest`
> (guid 20, a blood-elf havoc demon hunter created at level 8, levelled to 20 by hand to reach
> Metamorphosis) — parked (`enabled = 0`) and its level left at 20, so the documented five-bot
> pool is unchanged. `Bot.AutoLogin.Max` was raised to 8 for that test (a bot beyond the desired
> set is never logged in) and is back to `5`.
> The **portal/transit verification (patch 0060)** drove two parked bots by hand with
> `Bot.AutoLogin.Max = 20` (so the pool would not log them out again): `Varien` (guid 15, level 7)
> carried a Kalimdor cursor to ride the Menethil boat, and `Havoctest` (guid 20, level 20) carried a
> Blasted Lands (map 0) cursor on map 1 for the cross-map portal trip. Both are parked again
> (`enabled = 0`), `Max` is back to `5`, and the two `no_travel_mode` rows their trips produced were
> triaged: `Varien`'s (race 1/class 1, 9 hits - the mole-machine walk stall the slice fixed) is
> marked **fixed**, and `Havoctest`'s (race 10/class 12, 4 hits - the Hellfire portal refusing the
> cast) stays **open** as the work list entry for "a portal that lands a bot".

### Bot roster + auto-login pool (`BotPoolMgr`, patch 0035)

Roadmap items 21 (persist the bots' account/character metadata, support a pool of bots,
relogin on disconnect) and 22 (auto-login every bot at startup). The framework used to
know a bot only as "a character on a game account of `Bot.Test.Email`": nothing was
persisted, so every other bot needed a manual `.bots login` after each worldserver start,
and a bot whose session was lost stayed offline.

**`characters.character_bot_roster`** is the persisted list of bots — one row per bot
character:

| Column | Meaning |
|---|---|
| `guid` | the bot character (same key style as `character_bot_goal`/`character_bot_route`) |
| `account_id` | the game account the bot logs in on (its own account under the shared Battle.net account) |
| `enabled` | the pool's **desired state**: `1` = keep online, `0` = parked |
| `last_login` / `last_logout` | when the framework last logged the bot in/out (observability for retries) |

Rows are written by `BotPoolMgr` (`RegisterBot` for every bot the framework creates, plus
`SetBotEnabled`, `MarkBotLogin`/`MarkBotLogout`). A bot character the framework has never
seen — anything created before this patch, or outside the framework — is **adopted** at
startup: `BotPoolMgr::AdoptExistingBots` walks the game accounts of the shared Battle.net
account and registers the characters the character cache knows and does not mark deleted.
So the existing bots appear in the roster without manual SQL, and adoption is idempotent.

**Pool sizing** is `Bot.AutoLogin.Min`/`Max` (both default `0`):

* at startup `EnsureMinimumRoster` creates bots — random `NameGen.db2` names, the
  `Bot.Test.Race/Class/Gender/UseNPE` defaults — while the roster holds fewer *enabled*
  bots than `Min`, then `StartPool` logs in up to `Max` of the enabled ones (in roster =
  guid order, so the choice is stable);
* `Max = 0` means "no cap" (every enabled bot comes up) and `Min = Max = 0` keeps the pool
  inactive, i.e. the single-bot `Bot.Test.CharacterName` path is unchanged;
* `Max` and the active flag are re-read together with the roster (every 30 s), so
  `.reload config` resizes the pool **without a restart** — lowering `Max` logs the surplus
  out, raising it brings more bots up — while `Min`'s creation step only runs at startup
  (that is where creating characters is safe; a reload that raises `Min` logs how many bots
  it is short of instead of ignoring it).

**The reconcile loop** (`BotPoolMgr::Update`, every 5 s, plus a roster re-read every 30 s so
a row changed in SQL is honoured without a restart) keeps the roster and the live bot
sessions in agreement. It works from a **desired online set** — the first
`min(Max, enabled)` bots in roster (guid) order — rather than from a count, so it is
deterministic and cannot oscillate:

1. **relogin on disconnect** — a bot of the desired set with no live session is logged in
   again. That covers a session the world dropped, a bot whose login holder failed, and a
   bot enabled in the DB while the server runs. (A bot whose session exists but has no
   player yet — the login is still loading — is already *in* the set, which is why the set
   is used instead of "online count < Max": counting only loaded players overshot `Max` by
   one bot per pass while logins were in flight, observed live as 8 bots online with
   `Max = 5`);
2. **park** — a bot the roster disabled while it was online is logged out, and never logged
   in again. This is what makes an explicit `.bots logout` stick: the command parks the bot
   (`enabled = 0`), and `.bots login` enables it again;
3. **hard cap** — an *enabled* bot that is online beyond the desired set (lower `Max`, or a
   bot logged in by hand) is logged out, so `Max` bounds the population even after the
   config or the roster changes;
4. **retry with backoff, then park** — a login that does not produce a player within 30 s is
   torn down (`BotMgr::LogoutBot`) and retried after `15 s × failures` (capped at 2 min);
   after 6 failures the bot is parked with an error log, so a character that cannot enter
   the world (e.g. its row disappeared) does not spin forever.

`BotMgr::Shutdown` stops the reconcile first, so the teardown logout of every bot is not
immediately undone.

`.bots list` starts with the pool state, e.g.
`Bot pool: active, 8 enabled of 8 rostered, 5 online, 0 loading (Bot.AutoLogin.Min = 5, Max = 5).`

### Party/raid invites (`Bot.AcceptInvites`)

Patch 0004 makes bots answer group invites themselves, so ordinary in-game
`/invite <botname>` works without a client on the bot side:

- `WorldSession::HandlePartyInviteOpcode` calls `sBotMgr->HandleBotGroupInvite(...)` after
  sending `SMSG_PARTY_INVITE` to the invited player.
- For a socket-less bot session, `HandleBotGroupInvite` reads `Bot.AcceptInvites`:
  - `1` (default): feeds a synthetic `CMSG_PARTY_INVITE_RESPONSE` (`Accept = true`)
    through the bot session's normal `HandlePartyInviteResponseOpcode`, joining the group.
  - `0`: calls `Player::UninviteFromGroup()` so the invite is silently dropped (the
    inviter can invite again later).
- Only bot sessions are affected (`IsBotSession()`); real players are untouched.

The `.bots invite <botname>` command (patch 0004) reuses the same path: it builds a
`PartyInviteClient` for the invoking player and runs `HandlePartyInviteOpcode`, so all the
usual checks (group leader, group full, level) apply and the bot then accepts. It is
in-game only (`Console::No`) because it needs the invoking player's group.

### Per-bot AI loop (`BotAI`, patch 0006)

Patch 0006 gives each bot a real AI controller. `BotAI` derives from
`PlayerAI`, so it runs from the standard `Player::Update()` →
`Unit::AIUpdateTick()` path with no extra per-tick wiring; `BotMgr::Update()`
just installs it once per bot via the new public `Player::SetPlayerAI(UnitAI*)`
wrapper (a thin layer over the protected `Unit::SetAI()`):

- On every tick `BotAI::UpdateAI()` resolves the desired follow target: the
  current group's leader, unless the bot itself is the leader.
- If the leader exists, is connected/in-world and on the same map, the bot
  issues `MoveFollow(leader, Bot.Follow.Distance, ChaseAngle(M_PI))` (behind the
  leader). The follow target is only re-issued when the leader changes or the
  active motion generator is no longer a follow.
- If there is no group, the bot is dead/off-world, or the leader is disconnected
  or on another map, the bot stops following. `Bot.Follow.Enabled=0` disables the
  whole behaviour.

Because bots never receive packets, the follow movement is generated server-side
by the ordinary `FollowMovementGenerator`; the resulting movement updates are
broadcast to nearby players (and silently dropped for the bot's own session).

### Bot goals (`BotGoal`, patches 0007/0008)

Every bot pursues exactly one **overarching goal** at a time, which is what its
AI uses to decide what to do. The goal is represented by `enum class BotGoal`
(in `src/server/game/Bots/BotMgr.h`):

| Goal | Meaning | Current behaviour |
|---|---|---|
| `None` | No goal (e.g. max level, until another goal is selected) | idle |
| `Leveling` | Gain experience towards max level | follow the group leader (the only implemented activity) |
| `Raiding` | Raid content | placeholder (roadmap) |
| `Dungeoning` | Dungeon content | placeholder (roadmap) |
| `PvPing` | Battlegrounds/arena/world PvP | placeholder (roadmap) |

`BotMgr::GetBotGoal(Player*)` returns the bot's **persisted** goal. The goal is
stored per character in `characters.character_bot_goal` (`guid`, `goal`) — created
by `sql/updates/characters/master/2026_09_24_00_characters.sql` and applied by the
worldserver auto-updater. `BotMgr` keeps an in-memory cache (`_botGoals`), loads it
on login (`LoadBotGoal`) and writes it back via `SetBotGoalByName`/`SaveBotGoal`.
If a bot has no stored goal it falls back to the level-derived default (`Leveling`
below `sWorld->getIntConfig(CONFIG_MAX_PLAYER_LEVEL)`, else `None`); a `Leveling`
goal is also reported as `None` once the bot reaches max level. A bot without a row
is given (and persisted) the derived default on its next login, so the stored value
and `state goal` stay consistent across restarts.

`.bots goal <botname> <goal>` sets and persists the goal (works for offline bots
too; accepts `none`, `leveling`/`level`, `raiding`/`raid`, `dungeoning`/`dungeon`,
`pvping`/`pvp`). Setting the goal of a logged-in bot also updates the cache, so it
answers `state goal` with the new value immediately without a relog. RBAC permission
1005 (`RBAC_PERM_COMMAND_BOTS_GOAL`, installed by
`sql/updates/auth/master/2026_09_24_00_auth.sql` → role 192 = GM level 3).
`BotAI::UpdateAI()` consults the goal each tick, so the goal is what actually
dictates the bot's behaviour.

**`state goal` chat command.** Socket-less bots never receive packets, so they
cannot process client chat themselves. Instead, `WorldSession::HandleChatMessage`
(party and raid branches in `src/server/game/Handlers/ChatHandler.cpp`) calls
`sBotMgr->HandleGroupChat(sender, group, msg)` right after broadcasting the
message to the group. `HandleGroupChat`:

1. ignores every message except exactly `state goal` (whitespace-trimmed,
   case-insensitive);
2. walks the group's members and picks those that are live bot sessions
   (`WorldSession::IsBotSession()` + `BotMgr::IsBotLoggedIn`);
3. for each, broadcasts a chat line **as that bot** in the channel the command
   arrived on (`CHAT_MSG_PARTY` in a party, `CHAT_MSG_RAID` in a raid) reading
   `My current goal is <goal>.`

Only bots that are grouped/partied/raiding with the speaker answer — a bot with
no group never sees the command. `.bots list` also prints each bot's current goal.

### Questing strategy (M1 + M2, 2026-09-24)

The `leveling`/`questing` goal now **actually quests**: patch 0009 adds
`BotGoal::Questing` and a `BotQuestMgr` controller that walks a hard-coded
server-side route (M1). The full proposal and roadmap are in
[`docs/bot-questing-strategy.md`](docs/bot-questing-strategy.md); the short version:

- The game client ships two optimized leveling-route addons — **RestedXP
  (`RXPGuides`)** and **Zygor (`ZygorGuidesViewer`)**. Both are step lists of
  `(go here) → (accept quest) → (kill/collect) → (turn in)`, i.e. exactly the
  "what to do next" layer the bots lack.
- A feasibility analysis found the routes are directly usable: **99.3 %** of the
  guide quest ids (18 654 / 18 791) and **100 %** of the guide kill-NPC ids exist
  in this server's `world` DB (`quest_template`, `creature_template`), with
  `quest_objectives`/`creature_queststarter`/`creature_questender` present for most.
- The guides are **licensed content**, so only our tooling is committed. A working
  prototype compiler is in [`tools/guide-compiler/`](tools/guide-compiler/)
  (`compile_guides.py`); it parses both formats, resolves faction/level bands,
  emits normalized `routes.jsonl`/`routes.sql`, and reports DB coverage. Its output
  (`build/guide-routes/`) is git-ignored and never redistributed.
- Recommended architecture: **guides give the route, the server DB gives the
  mechanics.** Offline compiler → `bot_guide*` tables → new `BotQuestMgr` +
  `BotGoal::Questing` implemented by a `BotQuestMgr` state machine
  (`SELECT → MOVE → INTERACT → FIGHT → LOOT → TURNIN`, with skip-if-done and a
  grinding fallback). Accept/turn-in go through the real quest-giver handlers via
  synthetic packets (same trick as the party-invite code); coordinates are resolved
  server-side from `UiMapAssignment.db2` (`sUiMapAssignmentStore`) and
  `DB2Manager::Zone2MapCoordinates`.
- Milestones: **M0** compiler/schema → **M1** hand-authored Northshire route proving the
  loop → **M2** compiler-driven racial-start route → **M3** generic objective engine +
  fallback → **M4** travel/class combat → **M5** group/multibox → **M6** endgame and
  the raiding/dungeoning/pvping goals.
- **M1 done (patch 0009).** `BotQuestMgr` drives the real quest-giver handlers with
  synthetic packets (`CMSG_QUEST_GIVER_ACCEPT_QUEST` / `CMSG_QUEST_GIVER_CHOOSE_REWARD`,
  same trick as the invite path), walks to the NPCs with `MotionMaster`, faces the target
  (`SetInFront`) so auto-attack lands, and kills the objective creatures. The hard-coded
  route is the human-warrior Northshire chain (28766 "Beating Them Back!" → kill 6
  Blackrock Worg, then 28774 "Lions for Lambs" → kill 8 Blackrock Spy). `Bot.Questing.Enabled`
  gates it; `.bots goal <name> questing` selects it (alias `quest`).
- **M2 done (2026-09-24, patch 0010):** the compiler output is imported (Zygor-only:
  841 guides / 147,862 steps at the time; the same steps now come out as **645 guides** after a
  later re-import collapsed the variant keys, and since patch 0064 *every* one of them is a
  selectable route - see *Guide selection: every compiled guide is a candidate*) into
  `characters.bot_guide_step`;
  `local_sql_fixes/characters/2026_09_24_01_..._bot_guide_step.sql` +
  `...02_..._bot_guide_map.sql` define the tables and the race/class/level → guide mapping.
  `BotGuideMgr` loads them and `BotQuestMgr` executes the route (accept/kill/turnin/talk/
  objective) using the real quest-giver handlers, skipping class/race variants it cannot
  take and timing out unsupported steps. **Verified live:** Botwarrior ran the Zygor
  `Human Starter` route from the DB through 28766/28774/28789/28797/28813/28823
  (level 3→4), including an interaction objective and the unsupported item-use step being
  skipped by the watchdog. RestedXP is no longer used.
- **Critical core discovery (patch 0009):** a socket-less bot session never sends
  `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so the client time-sync queue stays empty and
  `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` was never set. `Player::CanNeverSee`
  returns `true` for **every** object while that flag is unset, so a bot could path to a
  creature but never select or attack it. `WorldSession::HandlePlayerLogin` now sets the
  flag for `IsBotSession()`. Every future bot target/interaction feature depends on this.

### Looting + simulated auto-sell (`BotLootMgr`, patch 0011, 2026-09-24)

A bot has no client, so it could not open a corpse and click the loot slots; before patch
0011 it never looted, which meant item-collection objectives (e.g. *Blackrock Invasion*:
8x `Blackrock Orc Weapon`) could never complete. Patch 0011 adds a `BotLootMgr` that drives
the ordinary loot path **server-side**:

- `Player::SendLoot` opens the loot view and registers it in the bot's `AELootView`; the
  outgoing `SMSG_LOOT_RESPONSE` is silently dropped by the socket-less session.
- Money is taken through `WorldSession::HandleLootMoneyOpcode`, so group money sharing and
  criteria stay in core code.
- Items are stored through `Player::StoreLootItem` (the same call
  `HandleAutostoreLootItemOpcode` makes for a real client), so quest credit
  (`ItemAddedQuestCheck`), criteria and the *new item* toast path all run normally.
- The loot view is released afterwards via `DoLootRelease`.
`BotQuestMgr::DoKill` calls `LootCreature` for the corpse of the creature it just killed
(before it picks a new target), so looting happens automatically during a quest run. The
loot range and the allowed-looter checks mirror the client's `CMSG_LOOT` handler
(`Player::isAllowedToLoot`, `Loot::HasAllowedLooter`); items under a group roll / master loot
are skipped, and anything that still does not fit is left on the corpse for a real player.

**Simulated vendor sale.** A bot cannot run back to a vendor. When a loot item does not fit
(`CanStoreNewItem` fails), `BotLootMgr::SellSurplus` is invoked: it walks the bot's
**inventory** (`Player::ForEachItem(ItemSearchLocation::Inventory)`), keeps every item the
gear advisor would wear — an upgrade for its slot, or one it will be able to wear once the
bot has the level for it (`BotGearVerdict::Upgrade` / `FutureUpgrade`) — and destroys the
rest, crediting `Item::GetSellPrice(bot, true) * count` to the bot's money (plus the
`MoneyEarnedFromSales` / `SellItemsToVendors` criteria). Quest items, key items, protected
items (`ITEM_FLAG_NO_USER_DESTROY`), heirlooms/tokens and containers are never sold, worn
equipment is not scanned at all, and `Bot.AutoSell.Interval` sweeps the bags the same way
once a minute so the money accumulates instead of waiting for a full bag. The quality
ceiling `Bot.AutoSell.MaxQuality` is only the fallback for a bot the advisor cannot judge.
The loot item is then retried; if the bags are still full it is left for a real player.
**The advisor's verdict replaced the quality ceiling in patch 0062** — see *Selling what the
advisor does not wear* below.

### Ground-effect avoidance (`BotQuestMgr::AvoidHazards`, patch 0012, 2026-09-24)

A questing bot used to stand in the Northshire Vineyard fires and die. `BotQuestMgr`
now runs `AvoidHazards` at the top of every action tick (before the current guide step).
It builds a list of harmful ground effects the bot is inside or too close to:

- **Dynamic objects** (persistent area auras created by `SPELL_EFFECT_PERSISTENT_AREA_AURA`:
  Flamestrike, Blizzard, Consecration, ...). A dynamic object is a hazard when its spell
  is not positive, or when it has a direct/periodic damage effect (`IsHarmfulGroundSpell`).
- **Creatures carrying a periodic-trigger aura** that fires a harmful spell. The Vineyard
  fire is exactly this: the trigger creature (`42940`) carries aura `80175`
  (`SPELL_AURA_PERIODIC_TRIGGER_SPELL`) which every 3 s casts `80187` (direct fire damage,
  radius 3) at nearby enemies. `GetCreatureHazardRadius` resolves the triggered spell,
  treats the creature as a hazard when that spell is harmful, and uses the aura effect's
  radius. The bot's current victim is never treated as a hazard.
- **A dynamic-object periodic damage aura already applied to the bot**, as a fallback.

The bot picks the effect it is most deeply inside of (smallest `distance - radius`), stops
attacking/`MoveChase`ing and runs directly away from the centre to a point past
`radius + margin + buffer` (`MoveTo`, so it paths around obstacles), then resumes the
interrupted step with a fresh watchdog budget. Positive ground effects are ignored.
Gated by `Bot.Avoid.Hazards` (default `1`). Grid scans are throttled to the controller's
normal 250 ms action interval.

### Class ability rotations (`BotRotationMgr`, patch 0013, 2026-09-25)

The `leveling`/`questing` bot used to be auto-attack-only. Patch 0013 adds a real
server-side ability rotation (M4), built on Blizzard's **Single Button Assistant** data.

**Data path.** The client ships the SBA as three DB2 files (`AssistedCombat`,
`AssistedCombatRule`, `AssistedCombatStep`) describing an ordered, condition-gated spell
priority list per specialization. TrinityCore has no server-side SBA. The
`tools/rotation-compiler/compile_rotations.py` tool reads `AssistedCombat` (spec ->
root) and `AssistedCombatStep` (root -> spell + order), de-duplicates the list and emits
`characters.bot_rotation` (`spec_id`, `step_index`, `spell_id`); the output is local data
and is not committed. The client's rule engine is deliberately not ported: a small
hand-authored `bot_rotation_condition` layer expresses the gates with core APIs (target
type, min/max nearby targets, self/target aura present-or-missing, HP percent windows,
primary-power threshold, in/out of combat). `bot_rotation_spec` maps a class to its
default rotation (all 13 classes; warrior → Fury 72), needed because bots keep the
client's pre-spec "initial" specialization (1446 for a warrior), which ships no SBA
list — see *Class-default rotations* below. `character_bot_rotation` stores a per-bot
override.

**Engine.** `BotRotationMgr` (ticked from `BotAI::UpdateAI`, so it is a general combat
layer for every goal) picks the spec list, keeps self buffs up out of combat, and in
combat walks the list in order and casts the first spell whose conditions pass and whose
`SpellHistory` says it is ready (no GCD). The list *is* the priority queue: SQL rows per
spec → an in-memory ordered vector (`_stepsBySpec`) → "fire off the first action whose
gates pass". For authoring the gates the client also ships **ClassCodex**
(`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`: per class → spec → hero-talent
variant → level band, an ordered list of priority steps written for humans, e.g. *"Cast
{43265} if you have a {81136} proc"*) — see roadmap item 2. Because bots have no
talent/spec UI and therefore no abilities, `Bot.Rotation.LearnSpells` (default 1) teaches
the selected spec's spells. Shell: `.bots rotation <bot> [spec]` (RBAC 1006) and the `state rotation`
party/raid chat reply.

**Verified live.** `Furybot` (a fresh level-1 human warrior with the class default Fury
rotation) ran the Human Starter guide route and fought Blackrock Worgs entirely with
abilities:

```
Bot 'Furybot' rotation cast spell 6673 on 'Furybot'         (Battle Shout, out of combat)
Bot 'Furybot' starting guide route '...Human Starter' (185 steps)
Bot 'Furybot' accepted quest 28766
Bot 'Furybot' attacking 'Blackrock Worg' (entry 49871)
Bot 'Furybot' rotation cast spell 6343 on 'Blackrock Worg'   (Thunder Clap, 2+ targets)
Bot 'Furybot' rotation cast spell 1719 on 'Furybot'          (Recklessness)
Bot 'Furybot' rotation cast spell 107574 on 'Furybot'        (Avatar)
Bot 'Furybot' rotation cast spell 190411 on 'Blackrock Worg' (Whirlwind)
Bot 'Furybot' rotation cast spell 385059 on 'Blackrock Worg'
Bot 'Furybot' rotation cast spell 23881 on 'Blackrock Worg'  (Bloodthirst)
Bot 'Furybot' rotation cast spell 1464 on 'Blackrock Worg'   (Slam)
Bot 'Furybot' rotation cast spell 5308 on 'Blackrock Worg'   (Execute, <35%)
Bot 'Furybot' completed objectives for quest 28766
```

`RestartCount = 0` for worldserver/bnetserver/db, and the rotation manager loaded
`40 spec(s), 436 step(s), 8 condition(s), 1 class default(s)`. `.bots rotation`
get/set/auto was exercised against the live server. `Bot.Rotation.Debug` was set to 1
for the test and restored to 0 afterwards; the test character `Furybot` was logged out
(its character/account remain, like `Trailbot`).

**Known rough edge (pre-existing):** the goal/rotation `REPLACE` writes are async, so
setting a value and immediately logging the bot in can race and lose the change
(observed once with `.bots goal`). Set the value and log in with separate console
commands.

### Bot stability & level-appropriate abilities (2026-09-25, patch 0013 follow-ups)

Live testing of the rotation exposed three reasons a low-level bot would "silently do
nothing" or look auto-attack-only. All are fixed in patch 0013:

1. **Bots never recovered from death.** The original corpse recovery lived in
   `BotQuestMgr` and only ran for the `Questing` goal, so a bot that died on `Leveling`
   (or any other goal) stayed a ghost forever (`playerFlags` GHOST, health 1). Recovery
   now runs as a general `BotAI` layer, before any goal logic: after ~4 s a dead/ghost
   bot is resurrected at full health, its corpse/ghost flag cleared, combat dropped and
   movement reset; `BotQuestMgr::OnBotResurrected` gives the interrupted guide step a
   fresh watchdog budget. `Bot.CorpseRecovery.Enabled` gates it.
2. **Bots never repaired.** Repeated combat broke the starter weapon; `Spell::CheckCast`
   then returns `SPELL_FAILED_EQUIPPED_ITEM_CLASS` for every weapon ability, so the bot
   fell back to (reduced) auto-attack with no visible reason. `BotLootMgr::RepairEquipment`
   now simulates a free vendor repair (`Player::DurabilityRepairAll(false, ...)`) on a
   15 s throttle and on resurrection, gated by `Bot.AutoRepair.Enabled`.
3. **The ground-effect avoidance could stall forever.** `AvoidHazards` reset the current
   step's watchdog every time the bot got clear, so a step whose destination sits inside
   the Northshire Vineyards fire (`objective` step 173) made the bot oscillate
   avoid -> clear -> walk back in indefinitely. The step watchdog is now checked *before*
   avoidance and is no longer reset on clear, and a per-step `HazardAvoidCount` skips a
   step after 5 avoidance interruptions. `Botwarrior` went from stuck as a level-4 ghost
   to level 5 and progressing.

**Level-appropriate abilities.** The rotation's first version taught the whole Fury kit
at level 1. `bot_rotation` now has a `min_level` (compiled from `SkillLineAbility` +
`SpellLevels`, with a level-10 floor for spec/talent abilities) and `BotRotationMgr` only
teaches/casts steps at or below the bot's level. A level-1 warrior therefore gets no
Fury spec abilities and, below level 10, runs the class baseline rotation instead (see
below); the full Fury kit appears at 10 — verified live (`Levelbot`: empty
`character_spell` at 1, the Fury spells at 10). See
`tools/rotation-compiler/README.md` (*Level gating*).

Verified live after the fixes: Botwarrior (level 5) recovers from death, repairs broken
gear (`Bot 'Botwarrior' repaired broken equipment`), fights and logs
`Bot 'Botwarrior' rotation cast spell 1464 on 'Blackrock Invader'`; remaining failures
are only `SPELL_FAILED_NO_POWER` (rage not yet available), and `BotRotationMgr` now faces
the victim before each cast to avoid `SPELL_FAILED_UNIT_NOT_INFRONT`. `RestartCount = 0`.

### Pre-specialization baseline rotation (2026-09-25, patch 0014)

A specialization cannot be chosen before level 10, and the SBA lists only describe a
*spec*: the warrior Fury list is all level 10+ except Slam. The class abilities a real
character learns **automatically** before level 10 (Charge 2, Shield Slam 3, Hamstring
4, Victory Rush 5, ...) are in no SBA list, so a low-level bot used to cast only Slam.

Patch 0014 makes `BotRotationMgr` run a **class baseline rotation** while the bot is
below level 10 (`BASELINE_MAX_LEVEL`):

* The baseline lists live in `characters.bot_rotation` under synthetic spec ids
  `100000 + class` (`BotRotationMgr::BASELINE_SPEC_BASE`, e.g. `100001` = warrior;
  real `ChrSpecialization` ids are in the low thousands, so the range cannot collide).
* `tools/rotation-compiler/compile_rotations.py` builds them from a curated per-class
  list (`BASELINE_ROTATIONS`, the abilities the SBA data lacks, e.g. warrior Charge)
  merged with every sub-level-10 spell the class's specializations ship (e.g. warrior
  Shield Slam, Slam), each with its real `SkillLineAbility`/`SpellLevels` unlock level.
* `GetRotationSpec` returns the baseline id below level 10, before the persisted
  override / real spec / class-default (`bot_rotation_spec`) lookup; `GetSpecName`
  reports it as `baseline`, so `.bots list`, `.bots rotation <bot>` and the
  `state rotation` chat reply all show `baseline` for a low-level bot.
* `EnsureSpellsKnown` learns the baseline spells (gated by `min_level`), so the bot
  actually has Charge/Shield Slam/Slam as soon as a real character would.
* Utility (taunts, interrupts, defensives, heals) and pet summons are deliberately left
  out of the baseline priority list; the hand-authored conditions in
  `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql` gate
  the baseline self-buffs (apply once, out of combat) and force Charge's enemy target.

Verified live (`Botwarrior`, level 5), `RestartCount = 0`:

```
Bot rotation manager loaded 52 spec(s), 469 step(s), 13 condition(s), 1 class default(s)
Bot 'Botwarrior' rotation cast spell 100 on 'Blackrock Invader'    (Charge)
Bot 'Botwarrior' rotation cast spell 23922 on 'Blackrock Invader'  (Shield Slam)
Bot 'Botwarrior' rotation cast spell 1464 on 'Blackrock Invader'   (Slam)
TC> bots list
| Botwarrior | Player-1-00000005 | 2#1 | questing | baseline | in world |
TC> bots rotation Botwarrior
Bot 'Botwarrior' rotation: baseline.
```

`apply-patches.sh --check` reports the 14-patch series applies cleanly, and the image
was rebuilt through the normal Docker patch path (`worldserver --version` =
`09cb31a5e330+ ... (master branch)`).

### Class-default rotations (2026-09-25, local SQL)

**Every playable class needs a `bot_rotation_spec` row.** Bots never open the
specialization UI, so `characters.primarySpecialization` stays at the class's
pre-spec *initial* specialization (client `ChrSpecialization.OrderIndex = 4`:
warrior 1446, mage 1449, paladin 1451, monk 1450, priest 1452, DK 1455, rogue
1453, hunter 1448, shaman 1444, warlock 1454, druid 1447, DH 1456, evoker 1465).
Those ids ship **no Single Button Assistant list**, so `GetRotationSpec` fell
through to the class default — and only warrior had a row. Result: from level 10
(`BASELINE_MAX_LEVEL`) upwards every non-warrior bot returned spec `0`,
`BotRotationMgr::UpdateBot` bailed out immediately, `EnsureSpellsKnown` taught
nothing and the bot silently reverted to auto-attack (`.bots list` showed `none`).

Observed before the fix (live, 2026-09-25): `Levelbot` (warrior, 11) worked
because of the warrior row; `Kath` (evoker, 10, primary spec 1465) reported
`none`. The five-bot levelling group sat at level 6, i.e. one level below the
cliff.

`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql` now seeds
all 13 classes with a levelling-friendly DPS spec (Fury, Retribution, Beast
Mastery, Assassination, Shadow, Frost DK, Elemental, Frost mage, Affliction,
Windwalker, Feral, Havoc, Devastation) — the table can never be "one row short"
again.

Verified live after `docker compose restart worldserver` (the auto-updater
re-applied the file: `Reapplying update "2026_09_25_00_characters_bot_rotation.sql"
'C495CF5' -> '2F0BCDF'`, `rotation manager loaded 52 spec(s), 469 step(s), 13
condition(s), 13 class default(s)`):

```
TC> bots rotation Kath          -> Bot 'Kath' rotation: devastation.      (was: none)
TC> bots rotation Everard       -> Bot 'Everard' rotation: frost.         (mage, level 10)
TC> bots rotation Morlune       -> Bot 'Morlune' rotation: shadow.        (priest, level 10)
TC> bots rotation Hadrian       -> Bot 'Hadrian' rotation: baseline.      (paladin, level 6)
TC> bots list
| Everard  | Player-1-0000000A | 2#5 | questing | frost    | in world |
| Morlune  | Player-1-0000000D | 2#8 | questing | shadow   | in world |
| Botwarrior | Player-1-0000000E | 2#1 | questing | baseline | in world |
```

**Condition-layer gap found here, fixed in patch 0022.** With the class defaults
in place, an unguarded *positive self* spell fell back to "cast on self, in
combat", so `Everard` recast its first step (1459, Arcane Intellect) every
rotation tick — fourteen consecutive casts in seconds. Patch 0022 adds
`DefaultGatesPass` in `BotRotationMgr.cpp` (file-local, no header change): a
positive spell is skipped while its own aura is up, and a positive heal is only
cast below `DEFAULT_HEAL_HP_PCT` (90). Measured live after the rebuild:
`cast spell 1459` **1×** instead of 14× in a row, `21562` (Power Word:
Fortitude) once per login, and the bot still casts its offensive spells
(`205021`, `84714`) — steps with an explicit condition row are untouched.

**Target-side gap (found here, fixed in patch 0037).** The same defect class on
the *target* side: a *negative* spell with no row was re-cast on a victim that
already carried its debuff (live: `Morlune` re-applied Vampiric Touch `34914`
eleven times in a row, then Shadow Word: Pain `589`). Patch 0037 gives
`DefaultGatesPass` the symmetric gate: a spell that keeps a **periodic damage /
leech aura** on its target is only re-applied when that aura is within
`DOT_REFRESH_WINDOW_MS` (3 s, capped at a quarter of the aura's own duration) of
falling off. Measured live on the shipped image (Morlune, shadow priest 11,
fighting Elwynn murlocs): one `34914` per aura lifetime and no per-tick re-cast,
against 48 casts of `34914` on one training dummy before the fix.

Two wrong turns are worth recording, because the obvious test does not work:

* *"the spell has no direct damage effect"* is **wrong on this branch** — the
  first cut of the gate used it, and it exempted exactly the spells that needed
  it. A temporary `DefaultGatesPass` diagnostic (spell effect signature per
  attempted step, since removed) showed the real data:
  `34914` = `[APPLY_AURA, APPLY_AURA, 30, SCHOOL_DAMAGE]`,
  `589` = `[SCHOOL_DAMAGE, APPLY_AURA, 30, APPLY_AURA]`,
  `335467` = `[HEALTH_LEECH, APPLY_AURA, APPLY_AURA]` — modern retail DoTs carry
  an initial hit as well, so "has a direct hit" does **not** mean "cast for the
  hit".
* classifying by the *periodic* aura keeps real damage abilities out of the gate:
  Thunder Clap's/Whirlwind's slow is not periodic, so they keep firing (verified
  live: monk `Nolen` still spams Tiger Palm `100780` / Blackout Kick `100784` on
  the same murloc, and the shadow priest still cycles `8092`/`15407`/`263165`).
  A step with a hand-authored `bot_rotation_condition` row is not gated at all.

The `bot_rotation_condition.target_aura_missing` column remains the surgical
alternative for a spell whose cadence needs something other than "refresh near
expiry" — the default gate is the class-wide floor, not a replacement.

**Race note (re-confirmed):** `.character level <bot> <n>` is an **async** DB
write, so issuing it in the same console batch as `.bots login <bot>` loses the
level (Morlune came up at level 6 and had to be re-levelled with the bot offline
and the UPDATE committed first). Same class of bug as the documented
goal/rotation `REPLACE` race.

### Utility layer: interrupts + defensives (2026-09-25, patch 0038)

The Single Button Assistant is a *damage* priority list, so a bot could not
interrupt or defend itself. Patch 0038 adds the one gate that was genuinely
missing and the tooling adds the steps that use it.

**The gate.** `bot_rotation_condition` gains `target_casting` (idempotent
`ALTER` shipped in `local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`,
plus the column in the `CREATE TABLE` for a fresh DB) and
`BotRotationCondition::TargetCasting` reads it. When set, the step is skipped
unless the victim is *in the middle of something an interrupt can stop*:
`BotRotationMgr::IsCastingInterruptible` walks the victim's non-melee spells and
applies the exact test `Spell::EffectInterruptCast` uses (state `CHANNELING`, or
`PREPARING` with a cast time, and `SpellInfo::CanBeInterrupted`). No other new
column was needed: a defensive is an `self_hp_max` window (already in the layer),
and a stance/aura swap is `self_aura_missing` + `in_combat`.

**The steps.** `tools/rotation-compiler/compile_rotations.py` carries
`CLASS_UTILITY` — one interrupt and one defensive per class (Pummel / Enraged
Regeneration, Rebuke / Divine Protection, Counter Shot / Exhilaration, Kick /
Evasion, Silence / Desperate Prayer, Mind Freeze / Icebound Fortitude, Wind Shear
/ Astral Shift, Counterspell / Ice Block, (pet) / Unending Resolve, Spear Hand
Strike / Fortifying Brew, Skull Bash / Barkskin, Disrupt / Blur, Quell / Obsidian
Scales). They are injected into **every specialization of the class**, never into
the pre-spec baseline (its spells are clamped to level 9, so a level-9 bot would
otherwise be handed an ability that unlocks much later), and their condition rows
are generated into `build/rotation/rotations_utility.sql` and imported by
`import-rotations.sh` in the same transaction.

> **Ownership rule for the hand-authored files.** A `DELETE FROM
> `bot_rotation_condition` WHERE `spec_id` = <spec>` wipes that spec's *generated* utility
> rows too, and the worldserver updater never re-creates them (only `import-rotations.sh`
> does). Found live: adding the shadow-priest block made the manager load **87 conditions
> instead of 91** — Pummel, Silence, Desperate Prayer and Enraged Regeneration had silently
> lost their gates. Every hand-authored DELETE is now scoped to the spell ids it owns
> (`WHERE spec_id = X AND spell_id IN (...)`).

**Placement is the whole trick.** `BotRotationMgr::UpdateBot` casts the *first*
step whose gates pass, so the interrupt goes at index 0 (a `target_casting` gate
is closed almost all of the time, so it costs nothing when the victim is not
casting) and the defensive at index 1 (`self_hp_max` makes it a no-op above the
threshold). A defensive parked at the *bottom* of the list — as the roadmap first
suggested — would be reached only when every filler above it was uncastable, so
it would effectively never fire.

**Evidence.**
* Ids verified against this build from the server console: `lookup spell id
  <id>` for all 24 (names match, e.g. `6552 - Pummel, rank 1`, `106839 - Skull
  Bash, rank 1`), with unlock levels from `SpellLevels.db2`
  (`tools/rotation-compiler`). Warlock has no bot interrupt — Spell Lock
  (19647) / Axe Toss (89766) belong to the pet. Talent-granted abilities have no
  `SkillLineAbility` row, so class membership could not be cross-checked there;
  that is the same "talent gating is not modelled" caveat as the SBA data.
* Import: `Bot rotation manager loaded 52 spec(s), 546 step(s), 90 condition(s)`
  (was 469 / 13).
* Live (warrior `Levelbot`, parked in a temporary Westfall camp): `6552` (Pummel)
  as the **first** cast of three separate fights, on a `Defias Pillager` only
  while it was casting (never spammed between its 15 s cooldowns), with the DPS
  steps resuming on the same mob afterwards (`6343`, `190411`, `23881`);
  `184364` (Enraged Regeneration) cast on itself exactly when its health crossed
  the 35 % gate, having been blocked at 54.3 %, 43.1 % and 41.2 % with a
  temporary `GATE-HP` diagnostic (removed again).
* The test needed controlled attackers: Westfall's Defias spawns turned out to be
  in **phase 226** (`creature.PhaseId`), i.e. invisible to a bot that is not in
  that phase, and the Riverpaw Brute has no mana (`unit_class 1`) so an injected
  Fireball could not fire. Three phase-0 `Defias Pillager` spawns were inserted
  next to the bot plus one SmartAI `cast 20793` row per entry, the attackers'
  `HealthModifier`/`DamageModifier` were scaled so the fight lasted long enough
  to reach the health gate, and **all of it was removed again** afterwards
  (spawn rows, the two `smart_scripts` rows, the difficulty modifiers, the moved
  brute spawn and the bot's level). Being in another phase is a plausible
  independent reason a bot cannot reach a guide's kill target.

### ClassCodex condition drafts (2026-09-25, roadmap item 2)

The Single Button Assistant data the rotation compiler consumes is a *damage* priority list
with no gates and no utility, so the condition layer is filled by hand. The client also ships
**ClassCodex** (`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`), which holds, per class →
spec → hero-talent variant → situation (`single-target`, `aoe`, `pvp`, openers), an ordered
list of priority steps written for humans:

```
"Cast {184367} with more than 100 Rage or if {184361} is not active"
"Keep {34914} and {589} active at all times."
"Cast {32379} if any pet is active or the target is below 20% health."
```

`tools/rotation-compiler/compile_classcodex.py` (new tool, `lua`-based extraction) turns that
prose into a **reviewable SQL draft** — `build/rotation/classcodex_conditions_draft.sql`, with
every row carrying its source text, plus `classcodex_report.txt` (per spec: steps seen, rows
drafted, and every step it refused to map with the reason). Nothing is auto-applied.

The guards are what make the draft trustworthy; each one exists because the naive mapping
produced a *silently broken* row:

* only **instructions** are mapped (`Cast`/`Use`/`Keep`/... at the start) — the corpus also
  holds notes like *"12+ targets: threshold for manually DoTing targets"*, which must not
  become a cast condition;
* a rule only fires when the prose says **whose** aura/health/power it is (self vs current
  victim); the bare `{X} is not active` form is mapped to the self side and reported;
* **hero-talent steps are skipped** (97 of 115 steps in the warrior Fury list carry
  `heroRequired`; bots have no hero talents);
* a gate on the spell's **own** aura is dropped as self-defeating (*"Rip requires Rip active on
  the target"* would gate spell `1079` on aura `1079`, i.e. never fire);
* a row is only emitted for a spell that is in that spec's compiled `bot_rotation` list;
* **"Keep {X} active" is never drafted**: that is DoT upkeep, which the engine's default gate
  already handles (patch 0037 refreshes a running DoT near expiry), and a
  `target_aura_missing` row would be *worse* — it would wait for the aura to fall off
  completely;
* `--safe-only` keeps only the gates that hold for a **talent-less** bot (resource threshold,
  execute range, cleave count).

That last point is the hazard worth knowing about this data: the prose describes a *talented*
character, so a proc/aura gate ("Cast X with a Y proc") can **silence** an ability for a bot
that never gets the proc. Those rows stay review-only; the first reviewed result committed to
the hand-authored layer is Shadow Word: Death's execute gate for the shadow priest
(`target_hp_max = 20`, which both the single-target and AoE lists agree on), in
`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`.

Run it with `tools/rotation-compiler/compile_classcodex.py [--safe-only] [--situation aoe]
[--spec 258] [--show-steps]`; the tool is documented in
[`tools/rotation-compiler/README.md`](tools/rotation-compiler/README.md).

### ClassCodex → the compiled rotation (2026-09-25, roadmap item 2's second half)

The draft is the review input; this is what the review *did*. Two things were wrong with the
reader (both fixed in `compile_classcodex.py`, see the tool README's *What the reader gets wrong*
table): a step that is nothing but a spell id (`{47568}`, `{49020}`, …) was not read as an
instruction — the whole Frost DK / Devastation / Beast Mastery / Assassination / Windwalker
lists were invisible — and *every* `{id}` in a step was treated as a spell the step names, so
`"Cast {391528}. Always line up with {106951} and {5217}"` drafted three rows, two of them for
spells the step merely requires. With those fixed the draft is 16 rows / 0 false positives
(was 21 rows including the bogus ones), and a passive id in a `Cast` line (`{228264}` Voidform)
is classified instead of drafted.

**The one automatic, safe improvement: the SBA list is not situation-aware.** Blizzard's list
is one order for every situation, so several specs list an AoE spell ahead of their
single-target fillers, and the engine's "cast the first step whose gates pass" walk then used
it on one mob. ClassCodex ships a **separate list per situation**, so "the AoE list names it,
the single-target list does not" is a derivable cleave gate:

| spec | step | gate |
|---|---|---|
| 64 frost mage | `190356` Blizzard | `min_targets 2` |
| 251 frost death knight | `207230` Frostscythe | `min_targets 2` |
| 103 feral druid | `285381` Primal Wrath, `213764` Swipe | `min_targets 2` |
| 262 assassination rogue | `1247227` Crimson Tempest | `min_targets 2` |
| 1467 devastation evoker | `357211` Pyre | `min_targets 3` ("on everything 3 targets or above, switch to `356995` at 2") |

They live in `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`
(scoped `DELETE`s, idempotent, re-applied by the worldserver updater and by
`import-rotations.sh`). Verified live with a controlled A/B on the frost mage: parked on a
single `Bandit`, `205021 Ray of Frost` and the self buffs only, **no** `190356`; teleported into
a murloc camp with five spawns inside 12 yd, `190356` **×4** on the pack (plus `116` Frostbolt
×8, `84714` Frozen Orb, `45438` Ice Block).

**Two codex steps were carried as steps, not gates.** `CLASSDEX_EXTRA_STEPS` in
`compile_rotations.py` inserts a spell immediately *before* the button it upgrades;
`local_sql_fixes/characters/2026_09_25_04_...` gates it. The only entry is havoc's
`210152` Death Sweep and `201427` Annihilation — the codex's *"Cast {210152} / {188499}"* and
*"Cast {201427} / {344862}"*, i.e. the same buttons the client swaps to in demon form. Three
live rounds were needed and each one corrected a wrong assumption:

* gating on the cast spell's own id (`191427`) never fired: the demon form is the **transform
  aura 162264** (`spell_dh.cpp`: `SPELL_DH_METAMORPHOSIS_TRANSFORM`, applied by the 191427
  dummy). With `162264` both steps are reached, and `rotation cast spell 210152 on 'Murloc'`
  landed in a Meta window;
* the steps were also **power-gated** (`min_power` 35/40) after both were attempted and refused
  with `SPELL_FAILED_NO_POWER` (108): a demon form holding less Fury than the button costs can
  only fail the cast, while a clean skip lets the engine fall through to the base form in the
  same tick;
* the test also exposed a **data** gap for the spec: a level-20 havoc DH's only Fury builders
  are Immolation Aura and Felblade, because *neither* the SBA list nor the codex entry names
  **Demon's Bite** — a havoc bot is Fury-starved by the data, not by the engine.

**Deliberately not carried** (reviewed, with the reason recorded in `compile_rotations.py` so
the next pass does not redo it): the codex's remaining steps all need a gate the layer cannot
express yet — an **aura stack count** (`199786` Glacial Spike needs 5 Icicles, `30455` Ice Lance
2 Fingers of Frost), a **timer** (`470057` Voltaic Blaze when Flame Shock has ≤6 s), or a
**proc provider** the bot may not have learned (`433082` Slicing Winds, `198590` Drain Soul,
`431044` Frostfire Bolt). Appended behind an always-ready filler they are dead data; put in
front they *replace* a working filler with a talent the bot does not have. `232670` "Shadow
Bolt" is the same spell the list already ships as `686` (a duplicate, not a gap), and the
retribution/windwalker hero-talent steps (`383327` Final Verdict, `406647` Templar Slash) are
unusable by a bot with no hero talents. The next concrete step for item 2 was therefore a
`self_aura_stacks` column (plus learning a spec's proc passives, the patch-0042 trick), not more
drafts.

**The stack half shipped (2026-09-26, patch 0069).** `bot_rotation_condition` has
`self_aura_stacks` / `target_aura_stacks` (0 = the old presence-only behaviour, so every existing
row is unchanged), the two aura gates compare `Aura::GetStackAmount()` against them, and a gate
that *withholds* a cast says so once per bot + spell per level
(`rotation spell 30455 waits for 2 stack(s) of its own aura 44544 (has 1)`) — a stack gate is
otherwise indistinguishable from an ability that never fires. The first reviewed row is frost mage
**Ice Lance** (`local_sql_fixes/characters/2026_09_26_00_characters_bot_rotation_stacks.sql`):
spec 64, spell 30455, **2 stacks of aura 44544** (Fingers of Frost — the aura, not the `112965`
passive the prose names, and a *stack* count and not a charge count because 44544's
`SpellAuraOptions` is `CumulativeAura 2 / ProcCharges 0`). The placement half applies with it:
`PRIORITY_OVERRIDES` moves 30455 from index 6 to index 2, i.e. behind only the interrupt and the
defensive, because a proc consumer that sits behind the fillers is never reached — exactly the
shadow `SW:D` lesson. `compile_classcodex.py` now drafts stack gates from the prose ("you have N
stacks of {id}", self side only; a target-side count is reported instead of guessed).

Nothing else from the codex became expressible: this tree has **no Icicles/Freezing code at all**
(the sibling `stefalwow` tree does), so a Glacial Spike (5 Icicles) or Freezing-stack row would be
dead data; the timers and the unlearned proc providers stay open on item 2.

### Travel executor: the teleport spell (2026-09-26, patch 0070)

Roadmap item 5's last crossing mode: a *spell*, which is what the guides' `use the Dalaran
Hearthstone##223988` / `use Curious Bronze Timepiece##104113` steps and a mage's own teleports are.

* **The index** (`BotTravelMgr::LoadTeleports`) is built from `spell_target_position` ∩ the spell
  data: the spell must carry a real `TELEPORT_UNITS` effect, land on a world map and **not create
  anything** - a `Portal: <city>` has the same effect but teleports whoever walks into the object it
  creates, and 903 of the 1 537 candidate rows are that. 709 spells survive on this data.
* **The price is per bot** (`PriceTeleport`), because a spellbook and bags are personal: the spells
  the bot knows (from its spell map) and the on-use spells of the items it carries, intersected with
  the index. A candidate counts only when its landing is on the destination's map and at least 100 yd
  *nearer* to the destination than the bot is - otherwise the bot would spend a cooldown to arrive
  where it stands. Price = the spell's cast time + LibRover's 10 s portal price + the walk from the
  landing, gated on `SpellHistory::IsReady`.
* **The plan** (`BotQuestMgr::UpdateTeleportPlan`) dismounts, stands still, casts, waits while
  `IsBeingTeleported()` (a far teleport is completed by the framework's own acknowledgement, patch
  0057) and then accepts the landing - which is the *spell's own* coordinate, so a cast that finished
  without moving the bot is not mistaken for a landing. That case clears the plan, names the
  coordinates and **retires the spell for the session**: the effect data cannot tell a travel
  teleport from a portal, so the mode learns from what actually happened instead of assuming.
* `Bot.Travel.Teleport` (default 1) gates the executor; the margin over the walk is 20 s
  (`TELEPORT_EXECUTE_SAVING_SECONDS`).

Two diagnostics paid for themselves while building it and stayed: the load line names 12 indexed
spells (a spell id the client has *retired* looks exactly like a non-teleporter everywhere else -
`Teleport: Stormwind` **3561** does not exist in this build, the live one is `Dustwallow to Stormwind
Teleport` **42710**), and a price that found no candidate says which of the bot's known spells has a
`spell_target_position` row and why it was filtered (`e.g. its spell 42710: its effects do not
teleport` - exactly how a too-strict first filter was found and dropped).

Verified live (a test mage parked 2 200 yd from Stormwind with its route pointing at a Stormwind
step):

```
Bot 'Derek' step 112 travel estimate to (-8382, 325) map 0: walk 322 s (approx: great-circle distance, no mmaps path), mount 204 s (...), teleport 19 s (teleport 'Dustwallow to Stormwind Teleport' (spell 42710), 62 yd from the landing)
Bot 'Derek' step 112 travelling by teleport: 19 s vs walk 322 s (...)
Bot 'Derek' step 112 casting the teleport spell 42710 from map 0 at (-10500, 1100)
Bot 'Derek' step 112 took the teleport spell 42710 and landed on map 0 at (-8388, 263)
```

Not done, deliberately: a **cross-map** teleport (the mode prices a landing on the destination's map
only; the portal and transit modes already cross and the route travel drives those), and Zygor's
per-step `nohearth` switch - **no compiled guide uses it** (`nohearth` appears in the parser and in
zero guide files), so wiring it would be untestable.

### Measured hop times (2026-09-26, patch 0072)

Roadmap item 5's last slice, and the end of the travel work: the estimator's own formula was good
but a real hop is real. `characters.bot_travel_hop` (`kind`, `source`, `destination`, `stop_a`,
`stop_b` -> `seconds`, `samples`) holds the wall-clock seconds of every flight and ride the bots
have actually taken, averaged over the trips that produced them (a hop that took no time at all is
not a measurement and is dropped). The taxi plan stamps `state.TaxiBoardedMs` when it boards and
records on landing; the transit plan stamps on boarding and records when it steps off;
`BotTravelMgr::MeasuredHop` then replaces the formula for that exact hop - the same node pair for a
flight, the same (transport, boarding dock, landing dock) for a ride - and both notes say
`measured`, so an estimate's provenance is readable.

```
BotTravelMgr: measured hop kind 1 (596 -> 5, stops 0/0) took 43 s; its average is now 43 s
BotTravelMgr: 4 measured travel hop(s) loaded (the estimator prefers them over its own formula)
Bot 'X' step N travel estimate to (...): ..., taxi 90 s (node 583 -> 584, 2 hop(s), 53 s in the air (measured), fare 10 copper, ...)
```

### A rejected spline is a motionless unit: the collapsed path end (2026-09-26, patch 0076, roadmap item 57)

**What was wrong.** `MoveSplineInitArgs::_checkPathLengths()` refuses the **whole** spline when any
segment inside it is shorter than 0.1 yd (`(path[i + 1] - path[i]).squaredLength() < 0.01f`, checked for
`i` in `1 .. n-2` — so the *final* segment counts and the first one does not — `MoveSpline.cpp:287`) and
`MoveSplineInit::Launch()` answers that refusal with `return 0` **before it sends anything**
(`MoveSplineInit.cpp:158`): no packet, no motion, and no error the movement generator can see. The unit
stays where it was while its generator keeps re-pathing at it, which is why the log carried a torrent of

```
MoveSplineInitArgs::Validate: expression '_checkPathLengths()' failed for Creature-0-1-0-0-688-0000000144
```

— **755 in the first 6 minutes** after a restart, from **80 distinct units** (734 creature + 19 bot +
2 from this patch's own replay), the burst profile per minute `17:10 37 · 17:11 49 · 17:12 261 ·
17:13 322 · 17:14 221 · 17:15 45`. Patches 0032 (retry the approach) and 0072 (`BOT_APPROACH_RANGE`)
exist to work around exactly this.

**The two producers, both in `PathGenerator`.**

* `ShortenPathUntilDist()` (called by every chase — `ChaseMovementGenerator.cpp:208` with `maxTarget` —
  every charge — `Spell.cpp:6319` with the target's combat reach — and by point moves with a
  `closeEnoughDistance`) walks the path end back to `dist` from the target along the line between the
  last too-close and the first too-far point. When the too-far vertex sits **at** the boundary the move
  amount is almost the whole final segment, so the endpoint lands on its predecessor: 714 collapses
  were detected in that 6 minute window, e.g. `Creature-0-1-0-0-45614-0000000019` chasing something
  3.65 yd away with a final segment of **0.0811 yd**, which the same build then rejected as
  `size=4 offender=2 kind=tail seg2=0.006570`.
* The smooth-path walker can append two points within rounding distance of each other (the off-mesh
  link's entry point right after the step that reached it, `PathGenerator.cpp:929` then `:943`, or two
  points `NormalizePath()` snaps to one height): **40** of the rejections in that window were that
  shape (`size=8 offender=1 kind=interior seg2=0.001856` at `(-11515.2, -121.3, 36.3)`), and a sub-0.1 yd
  interior segment is just as fatal to the whole spline.

**Not a DB waypoint defect.** All eight entries that dominate the flood (588, 595, 687, 937, 942, 1150,
43923, 45614) have `movementType = 0` (`IDLE_MOTION_TYPE`) for **every one of their 163 spawns**, so
those splines cannot come from `WaypointMovementGenerator` node lists — they are the combat generators,
i.e. `PathGenerator`.

**The fix.** The collapsed endpoint is dropped and its predecessor becomes the path end
(`if (i >= 2 && (_pathPoints[i] - _pathPoints[i-1]).squaredLength() < 0.01f) --i;`; a 2-point path is
never inspected by `_checkPathLengths`, and a collapsed chase then stops at most 0.1 yd short of `dist`),
and `RemoveNearCoincidentPathPoints()` compacts sub-0.1 yd consecutive points **in place** (no
allocation — every pathfind in the pool takes this code path; first and last point always preserved),
called at the end of `BuildPointPath()`. That is the only site that builds a path with more than two
points, so the complete path and the `PATHFIND_INCOMPLETE` partial corridor are deduped alike (in this
tree `BuildPolyPath` sets the INCOMPLETE flag *before* calling `BuildPointPath`, so there is no separate
branch to patch), and it sits after the `_forceDestination` override so that cannot reintroduce a
collapsed tail either. Measured after, same 6 minute window of a fresh restart: **0 rejections** (from
755), while the boundary case itself still occurs (COLLAPSE detections 714 → 358) — it is now dropped
instead of shipped.

**How to check it again.** `docker logs --since <restart>Z --until <restart+6m>Z wowmidnight-worldserver
2>&1 | grep -c _checkPathLengths` — use `docker logs`, **not** `logs/worldserver/Server.log`:
`Appender.Server` is configured with mode `w` (`configs/worldserver.conf:4125`), so the file is rewritten
whenever it is reopened and its window is not the container's; `docker logs --since` needs the `Z` (a
naive timestamp is read as local time). The line is **bursty** (it follows the pool's aggro phase), so
only matched windows are comparable — the same position in the lifecycle (first 6 minutes after the
restart that loaded the build) is what the numbers above compare.

**Gotchas for the next change here.**

* Do **not** raise `MAX_PATH_LENGTH`/`MAX_POINT_PATH_LENGTH` to make a long path work (item 57: the
  Voidspark patch raised the pair to 256, routing improved, and the world thread froze past the 60 s
  `FreezeDetector` because the travel-graph snapshot build's per-node Detour probe got ~3.5x more
  expensive). The cap comment now says so.
* A near-coincident pair in **`waypoint_path_node`** is a second, independent source of the same log
  line: this world DB has **1445** consecutive node pairs closer than 0.1 yd (of 163 583 nodes; 681 of
  9271 paths), and the **16** flagged `ExactSplinePath` (0x02) spline the raw nodes with pathfinding
  disabled, so nothing between the DB and the spline dedupes them. `RemoveNearCoincidentPathPoints()`
  never sees those (they do not come from `PathGenerator`); none of the spawns on those paths belongs to
  the entries flooding here.
* `_checkPathLengths()` also sets `flags.UncompressedPath` in the same loop, so a path that gets shorter
  can switch the packet to uncompressed; that is intended and unaffected by the dedupe.
* The deterministic repro (same input before/after: `spline=REJECTED` → `spline=ACCEPTED`) was a
  temporary diagnostic, deleted before publishing; its command and both lines are in `ROADMAP-done.md`
  item 57.

### A mounted bot cannot cast (patch 0059, 2026-09-25)

Found while verifying the cleave gates, and it was the reason the rotation looked dead for
half the pool. `Spell::CheckCast` (`Spell.cpp:6068-6074`) refuses **every** non-passive,
non-`ALLOW_WHILE_MOUNTED` spell of a mounted player with `SPELL_FAILED_NOT_MOUNTED` (88), and
patch 0057's mount executor mounts a bot when riding beats walking *and never dismounted* — its
own estimate line says so (`already mounted, 14.0 yd/s` for every pool bot). So every rotation
step, every quest-item use and the hearthstone cast were refused while the bot rode:

```
6 950 'Hadrian' failed 88      (paladin)
5 583 'Levelbot' failed 88     (warrior)
1 253 'Trailbot' failed 88     (warrior)
```

13 786 lines, while the same bots killed mobs by auto-attack. The fix is one
`Unit::Dismount()` at each of the three cast sites (the rotation step, the quest-item use, the
hearthstone) — `Dismount()` clears the mount display and removes `SPELL_AURA_MOUNTED`
synchronously, so the same tick casts, and the mount executor only mounts out of combat, so
travelling re-mounts on its own. Verified live: **31 rotation casts in the first minute** after
the deploy (was ~0), `88` gone from the log, and the remaining failures are the real ones
(`SPELL_FAILED_OUT_OF_RANGE`, `NO_POWER`).

Two diagnostics came out of the same investigation and stayed, because the two hardest cases
look identical from the outside ("the bot just stands there"):

* the failed-cast line now uses the same per-`(bot, spell)` level-reset throttle as the skip log
  (13 786 retries of one spell buried the log);
* `BotRotationMgr::UpdateBot` says *why* it is idle — `no rotation spec`, `spec has no steps`,
  `casting/channeling`, `out of combat (every step requires it)` — once per bot + reason per
  level. It is how the mage's silence was settled as "walking 2 247 yd to its quest mob", not a
  rotation defect.

### A mounted bot cannot attack (patch 0061, 2026-09-25)

Patch 0059's twin. `Unit::Attack` (`Unit.cpp:5876-5880`) returns `false` for a mounted player
("player cannot attack in mount state") before it ever looks at the victim, and patch 0057's mount
executor keeps a questing bot mounted for travelling. 0059 dismounted only at the three *cast*
sites, so a mounted bot could not start a fight either: it logged
`attacking '<mob>' (entry N) for item I of quest Q` on every action tick, `bot->GetVictim()` never
became the target, the bot never entered combat, the rotation reported
`idle: out of combat (every step requires it)` and no killing blow ever landed.

Found live on the pool while chasing "why is `Everard` attacking a `Chasm Slime` without
progress" (quest 26347, 5x `Chasm Ooze`): **2 196** `attacking 'Chasm Slime'` lines, `objective
total 0`, and not one `looted` line in the whole log — while the pool's *unmounted* paladin fought
and cast normally in the same window. `Everard`'s own travel estimate said why: `mount 9 s (already
mounted, 14.0 yd/s)`. Two things worth knowing: the mounted state survives a relog (it is a
persisted aura — `character_aura` holds spell 458), so logging the bot out and in is *not* a way to
clear it, and `BotTravelMgr::TryStartMount` only mounts out of combat, so dismounting for a fight
costs nothing.

The fix is `if (bot->IsMounted()) bot->Dismount();` immediately before `bot->Attack(...)` at both
attack sites — `BotQuestMgr::EngageObjectiveCreature` (the `kill` step *and* the item hunt) and the
rotation's self-defence attack in `BotRotationMgr`. Verified live on the same bot and the same
step: it dismounted, entered combat, cast its rotation (`116`, `205021`, `84714`, `45438`), killed
the slime and **finished quest 26347** (`objective total 1 → 3 → 4`, then `objective step's quest
is not active (complete)` → step 220 turn-in).

The same investigation found a **second, independent blocker on that step**: the quest item could
not be *stored* once the slime died —
`Bot 'Everard' left loot item 58204 (1x) in the container: no free inventory slot`. The bot's bags
were 100 % full of items the auto-sell policy deliberately keeps (with two of its four bag slots
unused, and `Everard`/`Furybot` — the two bots holding the ledger's `objective_no_credit` hits — at
16/16 backpack slots plus both bags full), so nothing could be looted until
`Bot.AutoSell.MaxQuality` was raised: `3` freed 26 items for 3 622 copper and the very next kill
looted. Making the sell decision the *gear advisor's* rather than a quality ceiling is **roadmap
item 43**. The old log line said "has no room" for *every* `InventoryResult`, which is what hid an
item the server does not know or a carried count limit behind a "full bags" story; it now names the
reason (`no free inventory slot`, `the item is not in the item store`, `the bot already carries as
many as it may`). That it really was space and not a missing template is settled by the server
itself: `.lookup item id 58204` → `58204 - Chasm Ooze`.

> Live config note: the `Bot.AutoSell.MaxQuality = 3` stopgap this investigation used was reverted
> to the default `1` when patch 0062 replaced the quality ceiling with the advisor's verdict
> (roadmap item 43, *Selling what the advisor does not wear*).

### Bot autogearing — Zygor gear advisor compiled (2026-09-25)

Full design: [`docs/bot-autogearing.md`](docs/bot-autogearing.md). A levelling bot
loots and auto-sells but never *wears* anything, so it fights to 60 in starter
rags. The Zygor addon already solves "is this drop an upgrade for my class/spec"
with two data files that ship inside the client we extract:

| File | What it holds |
|---|---|
| `Data-Retail/Item-Statweights.lua` | 53 rulesets (40 specs + one "before choosing spec" per class): `stats` weights, `itemtypes` usability **and armour-type level limits**, `primary` stat |
| `Item-ItemScore.lua` | scoring (`Σ stat×weight`, armour/DPS at `whiteScoreWeight`, armour-level multipliers), `IsValidItem` |
| `Item-Upgrades.lua` | the equip decision (slots, 2H/dual-wield, uniqueness, quest-item protection) |
| `Code-Retail/Item-ItemScore.lua` | `InventoryType`→slot map, `CanPlayerDualWield`/Titan's Grip |

`tools/gear-compiler/compile_gear.py` parses the statweights file (reusing the
rotation compiler's WDC5 reader) and emits three tables; the Zygor
key→TrinityCore mapping lives in committed SQL, so no addon key is hardcoded in
C++:

| Table | Content |
|---|---|
| `bot_gear_ruleset` | `spec_id` (same ids as `bot_rotation`, `100000 + class` = pre-spec), class, Zygor index, name, primary stat, `white_score_weight` |
| `bot_gear_stat_weight` | `spec_id`, `stat_key`, `weight` |
| `bot_gear_itemtype_weight` | `spec_id`, `item_key`, `weight` (>0 = min level, <0 = "acceptable until level -weight") |
| `bot_gear_stat_map` | `stat_key` → `ITEM_MOD_*` / armour / DPS / socket source |
| `bot_gear_itemtype_map` | `item_key` → `ItemClass`/`ItemSubClass`/`InventoryType` |

Verified (2026-09-25): `classes: 13, rulesets: 53, stat rows: 565, item-type rows:
411`, imported by `tools/gear-compiler/import-gear.sh`; spot checks
`72 Fury → primary STRENGTH, STRENGTH 2.28, DPS 8.79, CLOTH/LEATHER/MAIL -27`,
`64 Frost → primary INTELLECT`, `1480 Devourer` present; and every one of the 21
item keys matches real client items (`PLATE 2098 … WARGLAIVE 63`, from
`Item.db2` — item data is DB2-only on this branch, the world DB has no
`item_template`).

**The runtime shipped (patch 0041, roadmap item 4): `BotGearMgr`.** It loads the rulesets and
the two Zygor-key maps (`53 ruleset(s), 565 stat weight(s), 21 item type(s), 16 stat key(s)`),
scores a carried item for the bot's rotation spec (stats read from the item instance,
armour/DPS at the ruleset's `ARMOR`/`DAMAGE_PER_SECOND` weight else `white_score_weight`,
sockets, and the armour-type level grace), validates usability (mapped type, the positive
min-level limit, the negative tolerance limit, core `CanUseItem`, uniqueness, heirloom and
quest-item protection) and equips the best candidate per slot, best score first, at most one
item per slot per pass.

The move sequence is the core's own, from `HandleAutoEquipItemOpcode`: `CanEquipItem` (with
`swap`, so a full bag refuses the change up front) → `RemoveItem` the candidate out of its bag
→ `EquipItem` → `StoreItem` the replaced item into that bag slot. `EquipItem` alone only applies
the mods and visuals and *leaves the item in the bag*, which is why the first live run equipped
the same cloak on every pass (`score 0.0 > 0.0`, five times) - the manager now logs two decimals
because the Zygor armour/stamina weights are intentionally tiny (`ARMOR 0.01`, `STAMINA 0.01`).

Hooks: `BotLootMgr::LootCreature` (immediately after a loot), `BotAI::UpdateAI` (a 5 s
catch-all, which also covers login and level-up), `BotMgr::Initialize` (`Load`) and
`BotMgr::LogoutBot`. `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced` gate it and
`.bots gear <botname> [<limit>]` (RBAC 1008, `sql/updates/auth/master/2026_09_25_02_auth.sql`)
prints the verdict for every carried item.

Verified live (2026-09-25): `Bot 'Levelbot' equipped MACE (item 781) in slot 15: score 5.1 >
3.4`, with `character_inventory` holding the mace in slot 15 and the replaced item back in a bag
slot; a granted cloak (`11475`) filled the empty back slot *once* and stayed there;
`.bots gear` refused real loot by type (a frost mage: `MAIL is not usable by this class/spec`,
`TH_AXE ...`; a holy paladin: `MISCARM ...`) and refused non-equipment (`not equippable`:
Hearthstone, a sack, water, a gem). `RestartCount = 0`.

**Weapon slots, the off hand and quest rewards (patch 0054, 2026-09-25).** Item 4's residual.

*Weapon slots are the core's now.* `GetCandidateSlots` mirrors the addon's `get_slots_by_type`
+ `GetValidSlots` — the candidate slots are a property of the *item* — and `GetTargetSlot` asks
`Player::FindEquipSlot` which of them this *bot* may use, so dual wield, Titan's Grip, "another
two-hander is in use", a shield/holdable off hand and the class/level rules are the core's
rather than a second implementation. Fixed by that: a modern ranged/relic weapon goes to the
**main** hand (the old mapping named the ranged slot this client no longer has, which
`CanEquipItem` always refuses, so a bow could never be equipped) and a thrown weapon to the off
hand; the addon's weapon exceptions are implemented (rogue subtlety's non-dagger one-handers and
rogue-outlaw / enhancement-shaman daggers are off-hand weapons, the latter also main-hand below
10/20); and `CanDualWield` now mirrors `CanPlayerDualWield` exactly — the level-10 gate plus
Fury's Titan's Grip from 14. A one-hander is no longer offered the off hand while a two-hander
occupies the main hand (`EQUIP_ERR_CANT_EQUIP_WITH_TWOHANDED`; `FindEquipSlot`'s explicit-slot
path does not model it).

*`EnsureOffHandAbility` is what made the off hand work at all.* The core gates it on
`CanDualWield` / `CanTitanGrip`, which the Dual Wield passive and the Titan's Grip talent set
(`SpellEffects::EffectDualWield` / `EffectTitanGrip`) — and a bot never learns either (no talent
UI, and neither is a rotation step), so `Player::FindEquipSlot` refused the off hand outright and
the whole slot went unused. The advisor's own class/spec/level table now grants the two flags
(idempotently, from the 5 s gear tick and every equip pass). Titan's Grip is granted *without*
the talent's damage penalty — a bot has no talent to pay it with, the same "the bot has the
talent" model as the free repairs and the virtual vendor.

*Quest rewards are picked, not taken.* `BotGearMgr::PickBestQuestRewardIndex` scores every item
choice of the quest with the same scorer the equip path uses — a temporary item created in
`ItemContext::Quest_Reward`, the context `Player::RewardQuest` hands the reward out in — and
`SendQuestReward` takes that index instead of always index 0: a socket-less bot never sees the
reward list, so it used to take a cloth glove over its own armour type. The first item choice
stays the fallback (advisor not loaded, nothing scorable) and the pick is logged:
`Bot 'X' picks reward N of M for quest Q: item I`.

Verified live:
```
Bot 'Levelbot' equipped TH_SWORD (item 2204) in slot 15: score 33.10 > 6.96   (main hand)
Bot 'Levelbot' equipped TH_SWORD (item 2204) in slot 16: score 33.10 > 0.00   (off hand - Titan's Grip, twice)
Bot 'Everard' picks reward 1 of 2 for quest 46: item 4476                     (order injected reversed)
```
A level-14 Fury warrior took a two-hander in **both** hands — the off hand was refused outright
before the fix — and a frost mage, with the injected choice order reversed (2H sword first, its
cloth robe second), took the *second* choice: the old code always took the first. The same quest
with the robe first picked index 0, so the pick is score-driven, not positional. `.bots gear`
also refused a `SHIELD` for Fury and accepted a `CLOTH` item at the ruleset's grace
(`score 2.47`, slot 6 = legs).

The ranged/relic mapping is code-verified only: it is `Player::FindEquipSlot`'s own answer and
the pool has no hunter to observe a bow with. The verification's injected items (two loot
tables, one quest's reward choices) were removed again and reloaded; the pool is back at 5/5 and
the rogue created for the test is parked (`Dallin`, guid 17).

### Selling what the advisor does not wear (patch 0062, 2026-09-25)

Roadmap item 43. The bags used to silt up until a quest item no longer fitted — and a quest item
needs a slot (`Player::CanStoreNewItem` has no quest-item exception), so the whole ITEM-objective
path stalled: `Everard` and `Furybot` sat at **16/16 backpack slots with both bags full** of
duplicate and never-worn gear, and the ledger's `objective_no_credit` hits sat exactly on those
two bots (quest 26347: mage 37 / warrior 27; 26209: warrior 30; see *A mounted bot cannot attack*).
The old rule — vendor everything of quality `<= Bot.AutoSell.MaxQuality` — could not clear it: the
sink is *uncommon* gear (`Furybot` alone carried 9× Ghoulfang and 7× Brashclaw's Skewer, uncommons
its advisor scores `not an upgrade`), and two more items (`2575`, `12054`) are
`item class 4 subclass 0` — a type the Zygor map has no key for, so the advisor neither wears them
nor flags them, and they were kept forever.

**The rule is now the advisor's verdict** (`BotLootMgr::SellSurplus`, renamed from `SellJunk`): an
item is kept when `BotGearMgr::Evaluate` says it is an upgrade for its slot, or when the only thing
missing is the bot's level — the new `BotGearVerdict::FutureUpgrade`, set by the ruleset's
type-level gate *and* by `CanUseItem`'s `EQUIP_ERR_CANT_EQUIP_LEVEL_I` (an item whose own required
level is above the bot's is a future upgrade, not surplus — without that second case a looted
upgrade would be vendored before the bot could grow into it). Everything else the bot carries is
destroyed and its `Item::GetSellPrice(bot, true)` credited (the `MoneyEarnedFromSales` /
`SellItemsToVendors` criteria as before). Never sold: quest and key items, `ITEM_FLAG_NO_USER_DESTROY`
items, heirlooms and tokens, containers (their contents would go with them), and anything with no
vendor price; worn equipment is not scanned at all. `Bot.AutoSell.MaxQuality` survives as the
**fallback** for a bot the advisor cannot judge (no `bot_gear*` data, or no ruleset for its
class/spec), because a bot must not vendor something it might be able to wear just because the
weights are missing.

The sale has two triggers: the loot path still sells the moment an item does not fit, and `BotAI`
sweeps on `Bot.AutoSell.Interval` (default 60 s) *after* the gear pass — so whatever the advisor
wants is already worn when the sweep looks, and the money accumulates instead of being discovered
when a slot is needed (the old behaviour's whole failure mode).

Verified live on the five-bot pool, first sweep:

```
Bot 'Trailbot' sold 11 surplus item(s) for 1776 copper
Bot 'Furybot'  sold 20 surplus item(s) for 1315 copper
Bot 'Levelbot' sold 15 surplus item(s) for 1699 copper
Bot 'Hadrian'  sold 16 surplus item(s) for 585 copper
Bot 'Everard'  sold  2 surplus item(s) for 74 copper      (its two scrolls)
```

Carried items fell from 12–16 per bot to 1–4; `Furybot`'s duplicate swords and both unmapped-type
pieces are gone; and nothing protected was touched — worn equipment identical for both bots,
`Everard` kept both `Quest`-class maps and both equipped bags, and the Hearthstone and its 8×
Refreshing Spring Water stayed because their vendor price is 0 (the `955`/`1180` scrolls, which do
have a price, went). The bots still stuck on their quest-objective step still carry the quest item
they need (`58362`), i.e. no quest item was sold.

Next quest-side defect this exposed (the ledger's item 7 triage): a bot on quest 26209 logs
`waiting to use the quest item on the remaining objective (objective total 0)` *with* the item in
its bags, so that objective's credit path is the next thing to look at.

### Travel time estimates (`BotTravelMgr`, 2026-09-25, patch 0043)

Roadmap item 5's first slice. A Zygor step only says *where* to go (`LibRover` decides *how*
on the client side), so the framework now prices *how* to get there — in seconds, without
executing anything. `BotTravelMgr` (`sBotTravelMgr`, loaded from `BotMgr::Initialize`, which
logs the three modes and their parameters) answers
`EstimateTravelTime(bot, dest)` with one `BotTravelModeEstimate` per candidate mode: a state
(`Ready` / `LevelTooLow` / `OnCooldown` / `MissingItem` / `DifferentMap` / `DestinationFar`),
a price in seconds and a short reason for the log line.

| mode | price | basis |
|---|---|---|
| walk | path length ÷ `Player::GetSpeed(MOVE_RUN)` | the core's own `PathGenerator` — the same path the movement generators walk — or the great-circle distance when no navmesh path can be built (marked, see below) |
| mount | the same distance at ×1.6 run speed, plus 2 s | +60 % ground mount (Apprentice Riding, gated on level 10, `MOUNT_MIN_LEVEL`); LibRover prices the same pair (run 7 yd/s, ground mount 11.2 yd/s) and the same `COST_MOUNTUP = 2` |
| hearth | cast time + 55 s + the walk from the homebind | Zygor's deliberate `hearthlink.cost = 55` (tuned so a hearth does not beat a short taxi); the cast time is read from `SpellInfo::CalcCastTime` (10 s; the constant is the fallback when the spell data is missing), and the mode needs hearthstone **item 6948** with an off-cooldown spell **8690** *and* a destination at least 100 yd closer to the homebind than to the bot (`HEARTH_MIN_GAIN_YD`) |

A mounted bot has its run speed divided back by 1.6 first, so the walk mode stays on foot and
the mounted multiplier is applied exactly once. The modern mmaps manager loads tiles per 8×8
tile grid, so a distant destination (a cross-zone guide point) has no loaded navmesh and is
priced by great-circle — and *said* to be (`approx: great-circle distance, no mmaps path`,
`PATHFIND_NOT_USING_PATH`); that is what the movement generator does with the same
destination too, so the estimate stays comparable. `DestinationFar` / `OnCooldown` / etc. are
modes that exist but are not worth (or able to) being used, which is exactly the choice the
executor will have to make.

The hook is **one** call at step entry — `BotQuestMgr::LogTravelEstimate`, next to
`DiagEnterStep`, i.e. the same place that logs `step N/M (goto) ...` and
`guide point (...) is N yd away` — so every travel target (`goto`, `talk`, `kill`,
`objective`, `collect`, `turnin`) is priced. The compiled Zygor routes carry **no** bare
`goto` action rows at all (the coordinate rides on the content step), so in practice the
guide point of `MoveToResolved` is what fires. Throttling follows patch 0025: a step is
recomputed at most once per `TRAVEL_ESTIMATE_INTERVAL_MS = 5000` (an estimate resolves the
coordinate and runs one or two path queries, and the controller retries a step every 250 ms),
and the log key is the step + destination + per-mode **availability**, never the prices — the
prices shrink as the bot walks, which is not news, while a mode becoming (un)available
re-logs. Nothing is executed: no `ActivateTaxiPathTo`, no `CastSpell(8690)`, no mount, no
movement of any kind.

Verified live (2026-09-25, `Bot.Travel.Estimates = 1`, five bots questing the Human Starter
route; `Bot.Questing.Debug = 1` was on, but the estimate does *not* depend on it — the call
sits next to `DiagEnterStep`, not inside it). Three bots, both path kinds and every gate,
verbatim from `logs/worldserver/Server.log`:

```
Bot 'Everard' step 123 travel estimate to (-9469, -1289) map 0: walk 16 s, mount 12 s (x1.6, +2 s mount-up), hearth n/a (not closer to the homebind (bot 109 yd, bind 1282 yd))
Bot 'Nolen' step 120 travel estimate to (-9363, -1272) map 0: walk 9 s, mount n/a (needs level 10, Apprentice Riding), hearth n/a (not closer to the homebind (bot 65 yd, bind 1223 yd))
Bot 'Hadrian' step 51 travel estimate to (-9319, -2487) map 0: walk 28 s (approx: great-circle distance, no mmaps path), mount 19 s (x1.6, +2 s mount-up, approx path), hearth n/a (on cooldown 1700 s)
```

* **Real mmaps path**: Everard's 108 yd guide point priced at `walk 16 s` — no approximation
  marker, so `PathGenerator` returned a polygon path (16 s × 7 yd/s ≈ 112 yd of path for a
  109 yd straight line).
* **Marked approximation**: Hadrian's destinations are ~100 yd away but in a neighbouring
  grid, so the navmesh tile is not loaded; the walk price is the great-circle distance and the
  note says so.
* **`LevelTooLow`**: Nolen is level 9 (`mount n/a (needs level 10, Apprentice Riding)`) while
  Everard (12) and Hadrian (10) are priced `mount 12 s (x1.6, +2 s mount-up)` — 16 / 1.6 + 2 =
  12, i.e. the multiplier and the mount-up are applied as documented.
* **`OnCooldown`**: the hearthstone branch was exercised by seeding a real
  `character_spell_cooldown` row for spell 8690 on Hadrian and relogging it (the bots never
  cast a hearthstone in this slice, so the cooldown cannot occur naturally yet): the same
  steps then logged `hearth n/a (on cooldown 1700 s)`, and after the row was deleted and the
  bot relogged the *same* steps re-logged as
  `hearth n/a (not closer to the homebind (bot 100 yd, bind 2118 yd))` — the throttle key
  re-logging on an availability change, as designed. `DestinationFar` is the natural verdict
  for the human starter route, where the homebind (Northshire) is behind the bot most of the
  time.

Not covered by *that* slice: the mount path for a bot that really owns a mount, and the
taxi / portal / transit modes — see roadmap item 5's remaining work.

**Slice 2 shipped (patch 0051, 2026-09-25): the executor.** `BotTravelMgr::TryStartTravel`
(plus `TravelEnabled` / `Bot.Travel.Enabled`) makes the cheapest *actionable* mode happen. The
hearthstone is the only one: the walk is what the movement generators do anyway and the mount is
not executable yet (bots own no mount), so the estimate's mount figure is deliberately **not**
the baseline the hearth has to beat — a mode the bot cannot start must not talk it out of one it
can.

Conditions to spend the hearthstone: the estimate's four gates (item **6948**, the homebind on
the bot's map, the destination ≥ 100 yd closer to the homebind than the bot, the spell history
ready) **plus** the priced trip beating the walk by more than `HEARTH_EXECUTE_SAVING_SECONDS`
(60 s) — a marginal saving must not spend a 25-minute charge. At most one attempt per guide
step.

Three things were needed to make the cast actually land, each found live:

* **the readiness gate was asking the wrong question.** `GetRemainingCooldown(8690)` reported
  nothing while `Spell::CheckCast` refused with `SPELL_FAILED_NOT_READY` (91) on every step
  entry. This client's hearthstone is **charge** based — spell 8690 carries `ChargeCategoryId
  2309`, `MaxCharges 2`, a 25-minute recharge each, persisted in `character_spell_charges` — and
  a spell/category cooldown lookup does not see that. The estimate now calls the core's own
  `SpellHistory::IsReady(spellInfo, itemId)`, the exact test the cast performs, and reports
  `recharging` when the charges are spent.
* **the walk cancelled the cast.** A spell with the Movement interrupt flag dies the moment the
  caster moves, and the charge is spent when the cast *starts*: the first attempts burned a
  charge and teleported nobody. `TryStartTravel` requires a standstill (it stops the walk and
  lets a later tick cast), and `BotQuestMgr` now holds all of its own movement while a cast is
  in flight — before the hazard avoidance and again immediately after the travel hook, because
  the step's action (a walk, an attack) would otherwise cancel it in the *same* tick. That hold
  protects the guide's quest-item channel (patch 0015) the same way.
* **an item-based cast was tried and reverted.** `Player::CastItemUseSpell` (what a client's
  `CMSG_USE_ITEM` ends in) did not fire with a bot's empty `SpellCastTargets`, while
  `Player::CastSpell(bot, 8690)` is both proven live (two teleports) and the path that consumes
  the charge category the gate reads.

Verified live: a bot parked in the Wetlands with an Elwynn destination ran
`hearth 225 s beats walk 743 s` (estimate: `walk 743 s ... hearth 225 s (cast 10 s + 55 s price,
1117 yd from the bind)`), the logout write then showed it standing on its homebind
(`-8915, -134`) with a `character_spell_charges` row for category 2309, and the following
estimates reported `hearth n/a (recharging)` — so the teleport landed, a charge was spent, and
the mode stopped being offered (no repeat). Bots whose destination is near their homebind logged
`hearth n/a (not closer to the homebind (bot N yd, bind M yd))` and cast nothing.

### Travel executor: the taxi, the mount and the `|noway` hop (2026-09-25, patch 0057)

Roadmap item 5's remaining executable modes. Patch 0043 priced the modes and patch 0051 spent
the hearthstone; this slice makes the **taxi** and the **mount** happen and gives the guide's own
travel markers a meaning.

**The guide marker.** Zygor marks a hop it does not want walked with `|noway` (`Fly to Goldshire,
Elwynn |goto Stormwind City/0 70.94,72.47 > 30 |noway |c |q 26396`, `Enter the Deadmines |goto
The Deadmines |noway`, `Begin Riding to Menethil Harbor ... |noway`). The compiler carries the flag
into a new `bot_guide_step.no_walk` column (**683 imported steps**), `BotGuideStep::NoWalk` reads
it, and a `|noway` step means two things:

* its travel target is the coordinate of the **next** step that has one - the hop's own guide
  point is what it starts *from* (the Goldshire line points at the Stormwind flight master) - and
  a hop whose own coordinate *is* the arrival (`Fly to the Ironforge Airfield |goto Dun Morogh
  76.01,16.80 < 20`) resolves to the same place through the next step, so one rule covers both
  shapes without parsing the condition;
* the walk is not a mode the controller may choose (`EstimateTravelTime(bot, dest, walkAllowed =
  false)` still *prices* it as the baseline and says `the guide marks this hop as not walkable`).

**Picking a mode** is `BotTravelMgr::PickTravelMode`: the cheapest ready actionable mode that beats
the walk by its own margin (taxi 30 s, hearth 60 s) - or any ready mode for a `|noway` hop, where
there is no baseline to beat - else the walk, else `None`, which the controller records as the new
`no_travel_mode` ledger key. The mount is a *modifier*, not a substitute: it is only picked when the
destination is walkable and riding is faster.

**The taxi.** Everything is server-side, so nothing is compiled from the addon:

* price = the walk to the nearest flight-master node of the bot's faction (within 400 yd) + the
  flight over **the core's own taxi graph** (`TaxiPathGraph::GetCompleteNodeRoute`, the same
  Dijkstra the flight master's menu is built from) at `PLAYER_FLIGHT_SPEED` (32 yd/s) plus the
  per-node `Delay` and 3 s of boarding + the walk from the landing node to the destination. The
  node nearest the destination *is* the landing node, so the last leg is priced too; when the
  source and destination node are the same there is nothing to fly and the note says so;
* the fare is summed from `TaxiPath.Cost` and the mode is dropped when the bot cannot pay
  (`MissingMoney`), exactly as it is when there is no route or no flight master nearby;
* the executor is a **plan the controller drives** (`BotQuestMgr::UpdateTravelPlan`): walk to the
  master (the plan owns the movement, so the step's own action cannot walk the other way) →
  `BotTravelMgr::BoardTaxi`, which learns the route's nodes on the bot's taximask and starts the
  core's flight with `Player::ActivateTaxiPathTo(nodes, npc = nullptr, 0)` → hold the step (whose
  watchdog the plan keeps fresh) while `bot->m_taxi` is not empty → `Advance`. The following
  step's own action walks whatever remains from the landing node;
* a refused flight replies to the client (`SendActivateTaxiReply`), which a bot never sees, so
  `BoardTaxi` reports the state the core's own preconditions read (taxi mount display, money,
  combat, root/stun, pending path) in its log line. One refusal was observed live and is *not* a
  defect: the bot had been logged out mid-flight, `Player::LoadFromDB` restored
  `characters.taxi_path`, the flight resumed at login - so the core was right to refuse a second
  one. The plan therefore **waits out a flight already in progress** (a restored path, or one
  started for an earlier step) and re-prices after the landing, and a pending path with no flight
  motion behind it is cleared with the core's own `CleanupAfterTaxiFlight()`;
* `Bot.Travel.Taxi` gates the executor; the pricing stays in the estimate either way. A plan
  belongs to the step that chose it: `Advance`, both quest rewinds and the guide transition clear
  it through one helper (`BotQuestMgr::ClearTravelPlan`, patch 0058), so a rewind cannot leave the
  bot walking or flying to a node the new step no longer wants.

**The far teleport.** `Player::TeleportTo` does not apply a *far* (cross-map) teleport itself: it
hands the client the suspend token and waits, and nothing on the server completes it on its own -
the player has already been removed from the old map, so a socket-less bot sat in
`WaitingForSuspendTokenResponse` forever (the only automatic completion is
`WorldSession::LogoutPlayer`). `BotMgr::AcknowledgeTeleport` - which patch 0053 gave the *near*
ack - now also calls `WorldSession::HandleMoveWorldportAck()`, the public entry point the core
declares for server-side callers, whenever the state is one of the two far ones.

**The mount.** A level-10 character's client already supplies everything: verified live, a *fresh*
level-12 bot had `SKILL_RIDING` 150 and knew the ground mount spell **458** before any bot-side
code ran (the riding skill's rewarded spells include the mounts). `BotTravelMgr::EnsureMountAbility`
therefore only fills gaps, idempotently, on the bot AI tick (10 s throttle): the riding tier the
client teaches at the bot's level (Apprentice 75 from 10, Journeyman 150 from 20 - the *skill
value* is what `Unit::GetMountCapability` compares a capability's `ReqRidingSkill` against), and,
when the bot knows no mount it can summon, a mount **resolved by asking the core**
(`bot->GetMountCapability(mount->MountTypeID)`, the exact lookup the summoning aura performs, so a
mount the character or the area refuses is never the one learned). `TryStartMount` casts the summon
spell once per step and takes `IsMounted()` as the verdict (a capability that resolved to nothing
drops the aura again). The estimate's note prints the **real** speed (`already mounted, 14.0 yd/s`)
and an already-mounted bot is priced at the speed it has - this dataset's own grants are +100 %, not
the Apprentice +60 % the not-yet-mounted price assumes.

Verified live (2026-09-25) - the hop below on the dev-loop binary of this series (the same
translation units the image is built from); the shipped image (`a352b1fa9017+ ... (master
branch)`, 58 patches) was then verified by its load line (`4 travel modes ... taxi 3289
node(s)`), live taxi pricing and the mount price (`already mounted, 14.0 yd/s`) with 5 bots
online and `RestartCount = 0` for worldserver/bnetserver/db:

```
Bot 'Varien' resumed guide route 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)' at step 25/155
Bot 'Varien' step 25/155 (objective) quest 0 npc 0: guide point (-8835, 490) is 9 yd away          (the Stormwind flight master)
Bot 'Varien' step 25 travel estimate to (-9434, 84) map 0: walk 4 s (the guide marks this hop as not walkable), mount n/a (needs level 10, Apprentice Riding), hearth n/a (not closer to the homebind (bot 592 yd, bind 564 yd)), taxi 33 s (node 2 -> 582, 1 hop(s), 32 s in the air, fare 0 copper, walk 5 yd to the master + 0 yd from the landing)
Bot 'Varien' step 25 travelling by taxi: 33 s vs walk 4 s (node 2 -> 582, 1 hop(s), 32 s in the air, fare 0 copper, walk 5 yd to the master + 0 yd from the landing)
Bot 'Varien' step 25 boarded the taxi (1 hop(s), node 2 -> 582)
Bot 'Varien' step 25 landed from the taxi (node 582)
Bot 'Varien' step 28 travel estimate to (-9456, 87) map 0: walk 6 s, mount n/a (...), taxi n/a (the bot is already at the node nearest the destination (node 582))
Bot 'Varien' step 25 (objective) quest 0: no usable travel mode for a hop that must not be walked (travel estimate to (-9434, 84) map 0: walk 90 s (... the guide marks this hop as not walkable ...), taxi n/a (no flight master node within 400 yd))
```

* the hop is the Elwynn guide's `Fly to Goldshire, Elwynn` (`|noway`), run on a bot parked at the
  Stormwind flight master with the quest the step serves on its log. Its travel target is the next
  step's coordinate, `(-9434, 84)` = Goldshire, and the flight is node **2** (Stormwind, Elwynn) →
  node **582** (Goldshire, Elwynn), one hop: `boarded`, `landed from the taxi (node 582)`. The
  route continued from Goldshire (`step 28`, `-9456, 87` beside the landing node), and a later step
  priced `taxi n/a (the bot is already at the node nearest the destination (node 582))`;
* *negative* controls on the same build: a destination lying between the bot's own node and another
  prices `taxi 77 s (node 615 -> 5, ... walk 178 yd to the master + 280 yd from the landing)`
  against `walk 30 s`, so the taxi loses and the bot walks; a bot 626 yd from any node prices
  `taxi n/a (no flight master node within 400 yd)` and the `no_travel_mode` ledger key records the
  hop (what the missing portal/boat modes will be triaged from);
* the far teleport: `Bot 'Bruce' teleported from (-9285.0, 855.9) map 0 to (1600.0, -4400.0, 5.0)
  map 1`, then `.bots position Bruce` → `Bot 'Bruce' is online at (1422.8, -4317.8, 5.4) map 1`;
* the mount: every pool bot's estimate reports `already mounted, 14.0 yd/s` (+100 %), the grant
  path logged nothing for them (the data had already equipped them), and no `granted riding` line
  was written.

Not covered: **portals, boats/zeppelins/tram transit and scripted rides** (`Enter the Deadmines`,
`Fly to the Ironforge Airfield` by Mathel's Flying Machine, or a `fpath` hop whose node is far from
the destination) - such a hop has no actionable mode, so it lands in the ledger as `no_travel_mode`
and the work list fills itself; a **cross-map taxi** would additionally need the flight's own
map-boundary handshake (`CMSG_MOVE_SPLINE_DONE`), which the far-ack fix does not cover; and Zygor's
per-step `nohearth` switch is not read yet.

### Travel executor: the portal, the transit and cross-map route travel (2026-09-25, patch 0060)

Roadmap item 5's last executable modes and the thing they exist for: **a bot whose Zygor chain
crosses a continent now travels there instead of being pinned to the map it stands on.**

**The data is the server's own.** Both indexes are built in `BotTravelMgr::Load` from data the
core has already loaded, so *nothing* is compiled from the client addon (the addon's
`data_transit.lua` covers the same ground, but the server's copy is authoritative):

* **Portals** - `world.goobject` × `gameobject_template` (type `SPELLCASTER`, 22) ×
  `spell_target_position`, kept only when the spell really teleports (the effect at that index
  is `SPELL_EFFECT_TELEPORT_UNITS`), the spawn is in the default phase, and neither map is
  instanceable. Live: `44 portal edge(s) from 45 spawn(s) (15 phased, 6 instance, 5 not a
  teleporter skipped)` - a `Portal to Valdrakken`, a `Portal to Blasted Lands`, `Pip's Mole
  Machine`, ... One edge per (entry, map): the same portal entry exists on several maps.
* **Transit** - `world.transports` (guid ↔ entry ↔ name) plus the `TransportTemplate` for that
  entry, i.e. the path the core already generated from `TaxiPathNode` data. The **docks are the
  path nodes the core marks with `TAXI_PATH_NODE_FLAG_STOP`**, and each dock's scheduled arrival
  and departure are read out of the same `TransportPathLeg::Segments` the core computed - the
  loader replays `TransportMgr::GeneratePath`'s leg grouping (a new leg at a map change or right
  after a teleport node) to pair stop *k* of a leg with segment *k*, and **drops the times again
  if they do not come out monotonic** (a mismatch would only make a wait wrong, never a ride).
  Live: `23 transport route(s) / 60 dock(s)`, ships like *The Lady Mehley* (Menethil ↔ Theramore),
  zeppelins and trams.

**Pricing.** `PricePortal` / `PriceTransit` follow the estimator's existing shape (a
`BotTravelModeEstimate` with a state, seconds and a note). Portal = the walk to the gameobject +
LibRover's 10 s portal price + the walk from the landing; transit = the walk to the pier + the
**wait** + the ride + the walk from the landing pier. Two details matter:

* the **wait** is priced from the live transport's own cycle timer against the scheduled arrival
  of that dock (`GetTimer() % period` vs `ArrivalMs`; `0` when the transport is standing at the
  pier), and falls back to half the cycle with the reason in the note when the transport is on its
  other map (the object exists on every map of its path, but is only in the world on the one it
  is on - `BotTravelMgr::GetLiveTransport` checks exactly that);
* the **ride** is the difference between the two docks' scheduled arrivals, wrapped around the
  cycle; the first cut summed path distances at the transport's speed instead and priced
  Menethil → Theramore at **21 s** (the live ride is longer) - a measurement-vs-schedule bug that
  only the scheduled data fixes.

A **destination on another map** is what these modes are for, so the pier bounds (`700 yd` to the
board dock, `900 yd` to the landing dock) are dropped there and every pier is a candidate whose
price decides - the first live attempt showed why: a 900 yd bound made the Menethil boat
*unreachable-to-Darkshore* ("no travel mode crosses") even though the boat was 199 yd away, and
the bot was then re-routed onto a continent it did not need. On the bot's own map the bounds stay,
so a 3 000 yd pier detour never enters the comparison.

**The plans.** `BotQuestMgr::UpdateTravelPlan` dispatches on `State::TravelPlan`:
`UpdateTaxiPlan` (unchanged), `UpdatePortalPlan` (walk to the **live** spawn - the world row can
sit beside the object the map holds, so the plan prefers the grid search once it is close enough -
then `GameObject::Use`, then wait for the teleport the framework's own acknowledgement completes
and `FinishTravelPlan`), `UpdateTransitPlan` (walk to the pier, **wait there** until the core's own
boarding conditions hold, board, ride, step off at the landing dock). `FinishTravelPlan` is the one
exit: it clears the plan and advances the cursor - unless the plan was a trip to the *route's*
map, which ends a trip, not a step.

Two core behaviours the plan leans on: a transport repositions its passengers every one of its
ticks (`Transport::UpdatePassengerPositions` → `Map::PlayerRelocation`), and a cross-map route
teleports them through `Player::TeleportTo(..., TransportGuid, TELE_TO_NOT_LEAVE_TRANSPORT)`,
which the framework's far-ack (patch 0057) completes. The plan therefore **never moves the bot
while it rides** - it only watches the landing pier, and says where the ride stands once a minute
(a stall has to explain itself).

**Cross-map route travel** is the consumer. `BotGuideMgr::GetNextRouteRaw` returns the guide the
chain actually names, `BotTravelMgr::CanTravelTo` answers whether any edge connects the two maps,
and when both hold the transition (or a resumed cursor) adopts the off-map guide with
`State::RouteTravelActive`: `UpdateRouteTravel` prices a trip to the route's **first coordinate**
(while the step logic stays out of the way) and holds the route until the bot stands on its map.
`ResumeRouteCursor` keeps a persisted off-map guide when it can be reached (instead of dropping it
for one on the bot's own map, patch 0049's rule). When nothing crosses - or two trips in a row fail
(`MAX_ROUTE_TRAVEL_ATTEMPTS`) - the guide is abandoned for one on the bot's map and the reason goes
to the ledger as `no_travel_mode`, so the modes that are still missing (a scripted ride, a vehicle,
a teleport item) keep filling the work list.

**Verified live (2026-09-25, dev-loop binary of the series, `Bot.AutoLogin.Max` raised to 20 so a
parked bot could be driven by hand).** The bot `Varien` was parked at the Menethil pier with a
Kalimdor guide cursor and a full trip followed - walk, wait, board, cross maps, step off, continue:

```
Bot 'Varien' resumed guide '...Kalimdor\Darkshore (5-70)' on map 1; travelling there first
Bot 'Varien' travelling to map 1 for guide '...Darkshore (5-70)' by transit: 1780 s
  (boat 'Menethil Harbor, Wetlands and Theramore Isle, Dustwallow Marsh ("The Lady Mehley")'
   (guid 4, entry 176231): walk 199 yd to the pier + 0 s wait + 21 s ride (dock 5 -> 14) + 12094 yd from the landing, approx path)
Bot 'Varien' step 0 aboard 'Menethil Harbor, ... ("The Lady Mehley")' (dock 5)
Bot 'Varien' step 0 the transport left the pier
Bot 'Varien' step 0 stepped off 'Ship (The Lady Mehley)' at (-4050, -4751) map 1
Bot 'Varien' arrived on map 1 for guide '...Kalimdor\Darkshore (5-70)'; continuing the route there
Bot 'Varien' step 6 travelling by taxi: 519 s vs walk 1760 s (node 32 -> 26, 1 hop(s), 470 s in the air, fare 36 copper, ...)
```

- the `0 s wait` is the live-transport path (the boat was docked at the pier when it was priced),
  and the ride's `21 s` is the distance-based first cut - the scheduled-difference fix above came
  out of exactly this run;
- the **map change** was the transport's own cross-map teleport (map 0 → map 1) plus the far-ack,
  and it landed the bot at the Theramore pier;
- the following step then priced a **taxi** (519 s vs walk 1760 s) and boarded it - the modes
  compose: the boat got the bot to the continent, the flight master crosses it;
- the portal mode priced the same way: a bot in the Stormwind portal room with a Thaldraszus
  (map 2444) cursor logged
  `travelling to map 2444 ... by portal: 224 s (portal 'Portal to Valdrakken' (entry 620458, spell
  393590), walk 0 yd to it + 936 yd from the landing, approx path)`.

Two defects this slice found in itself, both from live evidence rather than review: an unpriced
mode read as `transit 0 s` (the estimate struct's `State` defaults to `Ready`, so every helper now
marks a mode unusable *before* it prices anything), and the client's click gate
(`Player::GetGameObjectIfCanInteractWith`) refusing a portal the bot stood 3 yd from - it ends in
`IsAtInteractDistance`, a **display-box containment test** aimed at a click ray, so `UsePortal`
checks the world, map and phase instead and takes a pending cast or teleport as the verdict.
Its walk gate is *horizontal* for the same kind of reason: a gameobject's world row can sit above
the ground the bot walks on (a bot stuck "4 yd away" from a mole machine whose row is 4 yd higher
than the terrain), and a 3 yd vertical gap must not make a walk unfinishable.

**A latent bug the slice exposed: map 0 is the Eastern Kingdoms, so it must not double as
"unresolved".** `BotGuideRoute::MapId = 0` meant both from patch 0049 on, so *every* EK guide was
treated as having no map: a Kalimdor bot with an EK route walked it as if it were local, the
on-map preference in `SelectRoute` never matched an EK route, and the chain walk could not find an
EK successor for a map-0 bot. `BotGuideRoute::MAP_UNKNOWN` (`UINT32_MAX`) is the sentinel now, and
`BotGuideMgr::FindZoneMapId` resolves a zone through the same oracle the coordinate path uses
(`DB2Manager::Zone2MapCoordinates`, whose `assignment.MapID != areaEntry->ContinentID` skip *is*
the map rule), consulting the parent only when the zone's own row selects no assignment. Effect
measured live: the resolved-guide-map count went **533 → 569** (`Bot guide maps: 569 guide(s)
resolved from 426 zone(s)`), and a map-1 bot with a map-0 cursor then took the trip it should.

**Verified live (2026-09-25, dev-loop binary of the series, `Bot.AutoLogin.Max` raised to 20 so a
parked bot could be driven by hand).**

*Transit, end to end* - `Varien` parked at the Menethil pier with a Kalimdor guide cursor: the walk,
the wait, the boarding, the map change, the landing and the route's continuation all fired:

```
Bot 'Varien' resumed guide '...Kalimdor\Darkshore (5-70)' on map 1; travelling there first
Bot 'Varien' travelling to map 1 for guide '...Darkshore (5-70)' by transit: 1780 s
  (boat 'Menethil Harbor, Wetlands and Theramore Isle, Dustwallow Marsh ("The Lady Mehley")'
   (guid 4, entry 176231): walk 199 yd to the pier + 0 s wait + 21 s ride (dock 5 -> 14) + 12094 yd from the landing, approx path)
Bot 'Varien' step 0 aboard 'Menethil Harbor, ... ("The Lady Mehley")' (dock 5)
Bot 'Varien' step 0 the transport left the pier
Bot 'Varien' step 0 stepped off 'Ship (The Lady Mehley)' at (-4050, -4751) map 1
Bot 'Varien' arrived on map 1 for guide '...Kalimdor\Darkshore (5-70)'; continuing the route there
Bot 'Varien' step 6 travelling by taxi: 519 s vs walk 1760 s (node 32 -> 26, 1 hop(s), 470 s in the air, fare 36 copper, ...)
```

  The `0 s wait` is the live-transport path (the boat was docked when it was priced) and the `21 s`
  ride is the distance-based first cut - the scheduled-arrival fix above came out of this run. The
  map change was the transport's own cross-map teleport plus the far-ack, and the following step
  then priced a **taxi** and boarded it: the modes compose.
*Cross-map route travel* - `Havoctest` (level 20, on map 1) with a **Blasted Lands (15-70)** cursor
  (map 0), i.e. the case patch 0049 used to refuse:

```
Bot 'Havoctest' guide '...Blasted Lands (15-70)' is on map 0 (bot on map 1); a travel mode crosses: yes
Bot 'Havoctest' route travel estimate for guide '...Blasted Lands (15-70)': travel estimate to (-10761, -2957) map 0:
  walk n/a (destination on map 0, bot on map 1), mount n/a, hearth n/a, taxi n/a,
  portal 149 s (portal 'Portal to Hellfire Peninsula' (entry 195142, spell 65729), walk 0 yd to it + 970 yd from the landing, approx path),
  transit 753 s (boat 'Orgrimmar, Durotar and Grom'gol Base Camp, Stranglethorn Vale ("The Iron Eagle")' (guid 5, entry 175080):
    walk 14 yd to the pier + 111 s wait (half its 222 s cycle, the transport is off this map) + 121 s ride (dock 10 -> 3) + 3616 yd from the landing, approx path) -> portal
Bot 'Havoctest' travelling to map 0 for guide '...Blasted Lands (15-70)' by portal: 149 s (...)
Bot 'Havoctest' step 0 could not use the portal: the portal (entry 195142, spell 65729) did not start a teleport (cast result 172)
Bot 'Havoctest' cannot travel to map 0 for guide '...Blasted Lands (15-70)'; selecting a route on its own map (the trip to map 0 failed 2 time(s); no travel mode completes it)
```

  Every branch of the design is visible there: the decision, both modes priced, the cheapest chosen,
  the failed attempts counted, the abandonment, and the ledger row (`no_travel_mode`, quest 0).
*Portal: the index, the pricing and the plan are verified; the **landing is not**. Three separate
  causes were diagnosed on real portals and none of them is a bot bug - the 620xxx Stormwind
  portal-room objects (`Portal to Valdrakken`, `Portal to the Exodar`, ...) *accept* the cast
  (`cast result 0`, after `GameObject::Use` and a direct cast of the gameobject's own spell) and
  never move the bot; the Hellfire Peninsula portal's cast is refused with
  `SPELL_FAILED_PREVENTED_BY_MECHANIC` (172) although the bot carries none of the mechanics that
  produce it (the refusal is logged with the caster's silence/pacify/fear/confuse/stun/root state,
  all false); and the phased portals (`Portal to Hyjal` in Stormwind, 207692) are correctly
  rejected at load. A bot in the Stormwind portal room did price the trip -
  `travelling to map 2444 ... by portal: 224 s (portal 'Portal to Valdrakken' (entry 620458, spell
  393590), walk 0 yd to it + 343 yd from the landing, approx path)` - walk to it and use it. The
  remaining work on the portal mode is therefore to find a dataset-side portal that lands a bot (or
  the core-side reason these do not) and re-verify with it; the executor's own logic is exercised by
  the transit path, which shares the plan and the arrival verification.

Not covered, and still waiting for a mode: **scripted rides and vehicles** (`Enter the Deadmines`,
`Fly to the Ironforge Airfield` by Mathel's Flying Machine), a cross-map **taxi**
(`CMSG_MOVE_SPLINE_DONE`), **mage teleports / teleport items** (`useitem`), and Zygor's per-step
`nohearth` switch. Such a hop lands in the ledger as `no_travel_mode`.

### Travel executor: the portal lands a bot, and the cross-map taxi (patch 0063, 2026-09-25)

Item 5's residual, both halves.

**The portal mode lands.** Patch 0060 shipped the index, the price and the plan, but the *landing*
was never observed, and the three portals that were tried looked like the mode was broken (the
620xxx Stormwind portal-room objects "accepted the cast and never moved the bot", the Hellfire
portal refused with `SPELL_FAILED_PREVENTED_BY_MECHANIC`). Driven by the plan instead of a manual
cast probe it lands, and the earlier "nothing happened" was the probe: the portal's spell has a cast
time and ends in a *far* teleport, which the plan's phase 2 waits out (casting → teleport pending →
the framework's own acknowledgement) before it verifies the landing. Live, a bot parked in the
Stormwind portal room with a Thaldraszus cursor:

```
Bot 'Bruce' travelling to map 2444 ... by portal: 1001 s (portal 'Portal to Valdrakken' (entry 620458, spell 393590), walk 0 yd to it + 8670 yd from the landing)
Bot 'Bruce' step 0 stepped into portal 'Portal to Valdrakken' (entry 620458, spell 393590), the teleport is in flight
Bot 'Bruce' step 0 took the portal (entry 620458) and landed on map 2444 at (248, -1065)
Bot 'Bruce' arrived on map 2444 for guide '...Intro & The Waking Shores (Full Zone)'; continuing the route there
```

**The cross-map taxi.** The mode was not broken but *disabled*: the estimate refused any destination
on another map (`taxi n/a (destination on map 1)`), and the route-travel path acted only on the two
map-changing modes it knew (portal, transit), so a picked taxi fell through to "no travel mode
crosses". Three pieces:

* **the price**: a cross-map hop is priced like an on-map one — the source node has to be on the
  bot's map (it walks to that flight master), the destination node on the destination's map, and the
  core's own graph (`TaxiPathGraph::GetCompleteNodeRoute`) decides whether a route exists. The walk
  from the landing node is the great-circle distance and the note says `approx path` (there is no
  navmesh on the far map), and a route leg whose nodes change maps is priced with LibRover's own
  cross-continent figure (`TAXI_MAP_CHANGE_SECONDS = 20`) instead of the meaningless distance
  between two coordinate spaces (a leg that is *only* a map change used to fail as "no path data");
* **the route travel**: `BotQuestMgr::UpdateRouteTravel` now acts on a picked taxi, starting the same
  plan the step-level travel uses (`UpdateTaxiPlan`: walk to the master → board → wait for
  `m_taxi` → land);
* **the map change itself** (`BotMgr::ContinueTaxiAtMapBoundary`): a flight's spline ends at the map
  end and the only thing that continues it is the client's `CMSG_MOVE_SPLINE_DONE` —
  `HandleMoveSplineDoneOpcode` reads the boundary off the flight generator and teleports the player
  onto the next map. A socket-less bot never sends that packet, so a cross-map flight stands at the
  boundary forever. The helper makes the same decision (the flight's destination is on another map,
  or the current node carries `TAXI_PATH_NODE_FLAG_TELEPORT`) and does the same work
  (`SetCurrentNodeAfterTeleport` → `SkipCurrentNode` → `TeleportTo`); the far teleport it starts is
  completed by the existing `AcknowledgeTeleport`, and the worldport handler's own "flight fast
  teleport case" re-initializes the flight on the new map;
* **the plan's watchdog**: a plan that is demonstrably *under way* is no longer dropped for age. The
  15-minute budget was killing long flights (the Stormwind → Auberdine route is 11 hops and 965 s of
  *air time*), and the budget exists to bound a plan that is *stuck* (a flight in the air, a cast in
  flight and a ride are all progress).

Live (Varien, human, Goldshire, Darkshore cursor):

```
Bot 'Varien' travelling to map 1 for guide '...Kalimdor\Darkshore (5-70)' by taxi: 1049 s (node 582 -> 26, 11 hop(s), 965 s in the air, fare 80182 copper, walk 22 yd to the master + 344 yd from the landing, approx path)
```

The fare is the core's own (`TaxiPath.Cost` per hop) and truthfully steep — a level-7 bot needs
**80 182 copper** for that trip, so the cross-map taxi is a rich bot's mode: a poor bot's price for
the same crossing is the boat, which is what the estimate then picks.

**A trap this exposed**: a bot that logs out *mid-flight* comes back flying — `Player::LoadFromDB`
restores `characters.taxi_path` and `ContinueTaxiFlight` rebuilds the remaining route — and the taxi
plan *waits* for that flight to land instead of boarding a new one (correct: the core refuses a
second flight). A verification must clear `characters.taxi_path` first, or it will spend half an
hour watching someone else's flight (which is exactly what happened here).

### Two stall fixes (2026-09-25, patches 0044/0045)

Two defects found while watching the five-bot pool, both now shipped.

**The rotation skip log flooded the file (patch 0044).** Patch 0042's skip diagnostics logged
one line *per rotation tick* for every gated step: 9 405 of the last 9 913 lines in
`Server.log`, ~150 lines/second across five bots, which buried every other diagnostic. The
throttle is now one line per `(bot, spell)`, and it resets when the bot's level changes (a
level-up ungates steps) or it logs out. Measured after the change: 7 skip lines in the first
minute, 1 275 log lines total against 9 405/9 913 before.

**A bot with no chosen goal idled forever (patch 0045).** The derived goal default was
`Leveling`, documented as follow-the-group-leader — so every bot the auto-login pool creates
(no leader, no group) stood still forever: `Trailbot`, `Halian` and every future pool bot sat
at level 1 with zero quest events while `.bots list` showed them `in world`. Below max level the
default now derives `Questing`, so a bot without a stored goal runs the guide routes;
`Leveling` stays available via `.bots goal` for grouped play. Verified live: the idle pool bots
started questing (the Elwynn chain cascades from there).

### GameObject loot sources for item objectives (2026-09-25, patch 0046)

An ITEM objective whose item comes out of a chest, a gathering node or a clickable quest object
was a dead end: the hunt of patch 0027 only resolved *creatures*
(`creature_loot_template` → `creature_template_difficulty.LootID`), so the step recorded
`no_drop_source` and bounced between the objective and its turn-in forever — quest 5545's item
13872 (51 + 27 + 10 `no_drop_source` rows) and quest 26508's item 10958 (16 rows) in the triage
ledger.

* **`BotLootMgr::LootGameObject`** sits next to `LootCreature`: it drives the client's own
  click (`GameObject::Use`, the body of `CMSG_GAMEOBJ_USE`, which is what generates the loot of
  a chest / fishing hole / gathering node from `chestLoot` / `chestPersonalLoot` /
  `chestPushLoot`, runs the gameobject's script and credits whatever the core credits on use)
  and then empties the loot view `Use` opened. The money+item storing loop both paths share is
  now one `StoreLootView(bot, loot)`; the creature path keeps owning its own
  `SendLoot`/`DoLootRelease`, the gameobject path those of `Use`.
* **The drop-source hunt is creature-first, gameobject second.** Gameobject entries are
  resolved from `gameobject_loot_template` (item → loot id, cached) and the loot id →
  gameobject entries indexed once from the loaded templates through `GameObjectTemplate`'s own
  loot-id accessors (so a chest's personal/push loot id counts too); the bot walks to the
  nearest spawned, phase-compatible one whose loot it has not emptied yet.
  `Player::StoreLootItem` credits the ITEM objective exactly like the creature hunt's corpse
  loot.
* `no_drop_source` is now recorded only when *neither* source exists, and its detail separates
  the remaining data gaps (an item only listed in `gameobject_questitem` with no loot table of
  its own, an orphaned `gameobject_loot_template` row).

Verified live on the shipped bots: `Bot 'Everard' looted gameobject 'Bundle of Wood' (entry
176793) for item 13872 of quest 5545` (ten times, then `turned in quest 5545`) and
`Bot 'Hadrian' looted gameobject 'Glinting Mud' (entry 154357) for item 10958 of quest 26508`.
The ledger's `last_seen` for both defects stops at 16:18:32 while `no_starter` /
`prereq_missing` / `not_takeable` / `no_ender` were still being written at 16:50:52 — i.e. the
ledger stayed live and the drop-source rows stopped climbing. The four rows were then closed
with `.bots problems fix 5545 no_drop_source` / `fix 26508 no_drop_source`.

### GAMEOBJECT and TALKTO objectives (2026-09-25, patches 0047/0048)

Two objective types with core credit helpers were still unhandled, so the step walked to its
hint coordinate and burned its budget: GAMEOBJECT (3 078 guide steps / 816 quests) and TALKTO
(630 / 185).

* **`BotQuestMgr::CreditGameObjectObjective`** finds the incomplete GAMEOBJECT objective's
  entry (its `ObjectID`), sits the nearest spawn of that entry — the grid search filters on
  phase, so only gameobjects the bot can see are picked — walks into interaction range, and
  then takes the faithful path first (patch 0031's precedent): a goober credits its own
  objective inside `GameObject::Use`, which is what a client's click triggers, and a scripted
  gameobject gets to credit it too. Only when the objective is still pending afterwards is it
  credited directly with `Player::KillCreditGO`, the helper the goober path itself calls.
* **`BotQuestMgr::CreditTalkToObjective`** finds the incomplete TALKTO objective's creature
  entry, walks into interaction range and credits `Player::TalkedToCreature` — what a quest
  script's TALK event calls. It is called from a `talk`/`target` step (the leg that carries the
  interaction, when it has an npc id) and from the objective steps, so either step credits it.
* `DescribeUnhandledObjectives` no longer classifies GAMEOBJECT as unhandled (it is handled now,
  with or without a quest item); TALKTO was already outside the list and is now genuinely
  credited instead of falling through to `objective_no_credit`.
* `State::GameObjectTarget` remembers the gameobject a step is working on, as `AttackTarget`
  does for a creature, so neither path re-runs a grid search every action tick.

**One refused credit used to repeat forever (patch 0048).** Both paths re-ran the interaction on
every action tick whether or not the core credited anything. Quest 69899's `Explorer's Crate`
sits behind six monster kills and is flagged `SEQUENCED`, so
`Player::IsQuestObjectiveCompletable` refuses it while they are incomplete: live, one crate was
used plus a credit attempt **four times a second** for the whole step budget, with none of the
step's own diagnostics visible. `State::ObjectiveCreditStalled` is now set when an attempt moves
no objective total, checked at the top of both credit helpers and cleared by `Advance`; the
helper logs one `gave up on <gameobject|talk> objective ... for this step` line with the reason,
and the step finishes (a quest the objective still blocks is rewound from its turn-in as
before).

Verified live end to end, on a bot parked at each objective's own gameobject/creature:

| objective | evidence |
|---|---|
| GAMEOBJECT | `Bot 'Varien' used gameobject 'Bubbling Fissure' (entry 3737) for quest 877`, no fallback line — the goober credited it inside `Use` — then the step advanced; `character_queststatus` left quest 877 **`status = 1` (COMPLETE)** with objective data `1` |
| TALKTO | `Bot 'Varien' talked to 'Sanitron 500' (entry 46185) for quest 27635`, the step advanced, and the bot walked to the giver and ran `turned in quest 27635` |
| refused credit (patch 0048) | `used gameobject 'Explorer's Crate'` **1×**, `credited gameobject objective ... (the gameobject's use did not credit it)` **1×**, `gave up on gameobject objective of quest 69899 ... for this step` **1×** — against a minute of repeating pairs before |

The test state (the injected quest rows, position and route cursor) was removed again and the
parked test bot `Varien` restored to its Elwynn frontier; `RestartCount = 0` for
worldserver/bnetserver/db throughout, and the live config's `Bot.AutoLogin.Min = Max = 5` was
restored after the pool had been parked for the controlled logins.

### GameObject quest givers and enders (2026-09-25, patch 0052)

The controller only ever talked to creatures: `DoAccept` resolved `creature_queststarter`,
`DoTurnIn` `creature_questender`. A quest whose only relation is a
`gameobject_queststarter` / `gameobject_questender` row — Elwynn's wanted posters and bounty
board, Rolf's corpse, the Westfall deed — was therefore unstartable or unending, and every
quest behind it recorded `prereq_missing`. That was the largest bucket on the triage board
(50 `no_starter` rows / 83 hits, 3 `no_ender` / 23, and the 102 / 266 `prereq_missing`
cascade behind them), and **840 quests in this world DB have no creature starter at all**
(980 none for the turn-in). The Elwynn chain the pool bots were stuck on is exactly it:
quest 37 accepts from a creature but turns in at gameobject **55** (*A half-eaten body*),
quest 45 accepts at 55 and turns in at **56** (*Rolf's corpse*), quest 71 accepts at 56.

The core already treats a gameobject guid as a first-class quest source —
`WorldSession::HandleQuestgiverAcceptQuestOpcode`, `...ChooseRewardOpcode`, `...QueryQuest`
and `...RequestReward` all resolve their source through
`ObjectAccessor::GetObjectByTypeMask(..., TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT | TYPEMASK_ITEM)`
and validate `object->hasQuest` / `hasInvolvedQuest`, and `GameObject::hasQuest` /
`hasInvolvedQuest` read exactly those relation tables. Only the bot's *resolution* of it was
missing:

|layer|change|
|---|---|
|`BotGuideMgr`|`GetQuestStarterGameObject` builds the reverse (quest → gameobject entry) from `ObjectMgr`'s `_goQuestRelations`, which is entry → quest only (the ender table has `GetGOQuestInvolvedRelationReverseBounds`, the starter one has no reverse accessor); `GetQuestEnderGameObject` uses that bounds accessor. Load logs `853 gameobject starter(s)`, the distinct-quest count of the table|
|`BotQuestMgr::UseGameObjectQuestSource`|finds the nearest spawned, phase-compatible gameobject of the entry with the same search the GAMEOBJECT-objective path uses (cached in `State::GameObjectTarget`), walks into `BOT_GAMEOBJECT_RANGE`, then runs `GameObject::Use` — what a client's right-click runs, and what a scripted goober expects — and finally the same synthetic accept / choose-reward packet a creature giver uses, with the gameobject's guid. An unreachable source walks on to the guide point (a phased-only spawn records `target_phased`)|
|`DoAccept` / `DoTurnIn`|try the creature **first** and fall through to the gameobject when the creature has no relation for the quest, so a guide naming an approximate npc does not lose the step; the reward packet moved into one file-local `SendQuestReward`, shared by both turn-in paths|
|ledger detail|`no_starter` / `no_ender` now mean *no relation of any kind*. A source the core refuses still reaches the ledger — a player may only interact with a `QUESTGIVER` gameobject (`Player::CanInteractWithQuestGiver`), so a `GOOBER`/`CHEST`/`GENERIC` source is named with its entry and type instead of "the controller turns in to creatures only" (77 of the GO-only starters are goobers, 127 ender relations are not type 2)|

Verified live on the bot parked on exactly this defect (`Everard`, guid 10, cursor 109 = the
quest-37 turn-in, `no_ender` ×18), from `docker logs wowmidnight-worldserver`:

```
Bot guide manager loaded 15 route(s), 12072 quest starter(s), 853 gameobject starter(s), 107 guide chain link(s)
Bot 'Everard' turned in quest 37 at gameobject 'A half-eaten body' (entry 55)
Bot 'Everard' accepted quest 45 from gameobject 'A half-eaten body' (entry 55)
Bot 'Everard' step 113 (turnin) quest 45: walking to gameobject 'Rolf's corpse' (entry 56) to turn in quest 45 (119 yd away)
Bot 'Everard' turned in quest 45 at gameobject 'Rolf's corpse' (entry 56)
Bot 'Everard' accepted quest 71 from gameobject 'Rolf's corpse' (entry 56)
```

Both branches (walk 119 yd, then interact) and both directions (turn in, accept) fired. After
a `saveall`, quests **37, 45 and 71 are rewarded** in `character_queststatus_rewarded` — before
the patch 37 could never be turned in and 45 could never be accepted — the cursor moved
109 → 134, and the ledger's `no_starter` / `no_ender` rows stopped at 18:14–18:16 while
`prereq_missing` was still being written at 18:24, i.e. the defects are gone and the ledger is
still live. `RestartCount = 0`; the bot still on the same step (`Trailbot`, `Furybot`, level 9)
logged the walk branch (`no gameobject 55 within 120 yd ... walking to the guide point`) rather
than a defect.

### Quest-item objectives + turn-in retry (2026-09-25, patch 0015)

A questing bot could not finish interaction objectives that require using a quest item:
Zygor's `use the Milly's Fire Extinguisher##58362` step compiled to a bare `use` action
(patch 0015 inferred the item from the bags; patch 0040 now carries the id in
`bot_guide_step.item_id`, see *The item id in the route* below), and the
following `objective 26391` step only walked to the guide coordinate. Worse, the guide
coordinate sits inside the vineyard fire, so `AvoidHazards` kept walking the bot back out
and the step was skipped; the trailing `turnin 26391` then timed out with the objectives
still pending and the route moved on, never retrying it.

Patch 0015 fixes both:

* **Quest-item use.** `BotQuestMgr::DoUse` handles the `use`/`cast` actions and
  `DoHint` (objective/collect/complete) calls the same helper first.
  `FindUsableQuestItem` scans the bot's bags for a `ITEM_CLASS_QUEST` item with an
  `ITEM_SPELLTRIGGER_ON_USE` effect; for quest 26391 that is item **58362**
  (Milly's Fire Extinguisher), whose on-use spell is **80199** (`Spray Water`, a 1 s
  self aura that triggers **80208**, the `TARGET_UNIT_CONE_ENTRY` "spray water" hit the
  fire trigger's SmartAI reacts to). `GetQuestItemCastSpell` unwraps that wrapper so the
  triggered spell is aimed at the objective target directly.
* **Stand next to the hazard.** The item's effect is a short-range spray, so the bot
  closes to `BOT_QUEST_ITEM_RANGE` (4 yd, just outside the fire's own 3 yd damage
  radius), stops, faces the target and casts. `AvoidHazards` now ignores a creature that
  is the target of an incomplete objective while the bot carries a usable quest item, so
  it is not chased back out of the fire it is supposed to extinguish.
* **Turn-in retry.** `TURNIN_STEP_TIMEOUT_MS` (180 s) gives the bot time to walk back to
  the giver. On timeout, `RewindToQuestObjectives` rewinds an `INCOMPLETE` quest to its
  objective step (bounded by `MAX_QUEST_RETRIES`), and a `COMPLETE` quest simply retries
  the turn-in instead of being skipped. If the route ends with quests still open,
  `RewindToUnfinishedQuest` requeues the earliest unresolved quest step
  (`MAX_ROUTE_REWINDS`). `BotRotationMgr::UpdateBot` also now bails while the bot is
  casting/channeling, so the rotation cannot interrupt the extinguisher channel.

**Verified live (2026-09-25).** `Botwarrior` re-ran the Human Starter route, used the
quest item on the vineyard fires, `completed objectives for quest 26391`, walked back and
`turned in quest 26391`, then `finished guide route`. The player character `Andra`
watched it extinguish the fires and return to the giver. `RestartCount = 0`. The series
is now 15 patches; `apply-patches.sh --check` is OK and the image was rebuilt through the
normal Docker patch path (`worldserver --version` = `09cb31a5e330+ ... (master branch)`).

The item the guide names used to be *inferred* from the inventory (class + on-use spell),
so a bot carrying several usable quest items could pick the wrong one. That is fixed by
patch 0040 — see *The item id in the route* below.

### The item id in the route (2026-09-25, patch 0040)

Roadmap item 8. Zygor's `use <item>##<id>` steps name the item they want
(`use the Milly's Fire Extinguisher##58362`), but the compiled route threw that id away, so
`BotQuestMgr::DoUse` picked *any* usable quest item out of the bags. The chain is now
explicit end to end:

|layer|change|
|---|---|
|schema|`bot_guide_step.item_id` (`INT UNSIGNED NULL`, plus the idempotent `ALTER`), set only for `use` steps — a `cast` step's `##` is a *spell* id and stays unmapped|
|compiler|`tools/guide-compiler/compile_guides.py` maps the `use` verb's `##<id>` to `item_id` and emits the column (RestedXP's `use` syntax already set it)|
|loader|`CHAR_SEL_BOT_GUIDE_STEPS` selects it, `BotGuideStep::ItemId` carries it|
|runtime|`FindUsableQuestItem(bot, preferredItemId)` tries the guide's entry first and falls back to the inventory scan; the existing `used quest item ...` log line gains a `[guide]` marker when the item came from the step|

Re-import: `bot_guide_step` now has **3 747 of 4 638** `use` steps carrying an id (the rest
name no item), e.g. `Leveling Guides\Starter Guides\Human Starter` step 13 → item `58362`.

### Random bot names + five-bot leveling test (2026-09-25, patch 0016)

`.bots create` required a hand-picked name, which made standing up a bot group tedious.
Patch 0016 lets the name be the literal `random` (also `-` / `?`): the command calls
`BotMgr::GenerateBotName`, which draws from the client's **`NameGen.db2`** via
`sDB2Manager.GetNameGenEntry(race, gender)` — the same data behind the character-creation
screen's randomize button. It retries until the name passes `ObjectMgr::CheckPlayerName`
and is absent from `sCharacterCache`, so a run of `.bots create random 1 <class> 0` in a
row yields distinct valid names. (Names are a single token; the client's randomize button
can combine first/last, but a single token is valid and simpler.)

**Five-bot leveling verification (2026-09-25).** Four new human bots were created with
random names and `Botwarrior` was erased and recreated at level 1:

| Bot | Class | Game account |
|---|---|---|
| `Everard` | Mage (8) | 2#5 |
| `Hadrian` | Paladin (2) | 2#6 |
| `Nolen` | Monk (10) | 2#7 |
| `Morlune` | Priest (5) | 2#8 |
| `Botwarrior` | Warrior (1) | 2#1 |

All five were set to the `questing` goal (`.bots goal <name> questing`), then logged in
one by one. `.bots list` shows all five `in world` with `questing` / `baseline`:

```
TC> bots list
Logged-in bots (5):
| Everard        | Player-1-0000000A | 2#5 | questing | baseline | in world |
| Hadrian        | Player-1-0000000B | 2#6 | questing | baseline | in world |
| Nolen          | Player-1-0000000C | 2#7 | questing | baseline | in world |
| Morlune        | Player-1-0000000D | 2#8 | questing | baseline | in world |
| Botwarrior     | Player-1-0000000E | 2#1 | questing | baseline | in world |
```

Within ~5 minutes of logging in they had all independently run the `Human Starter` guide,
fought Blackrock Worgs with their class rotations and looted them:

```
Bot 'Everard' rotation cast spell 116 on 'Blackrock Worg'      (Frostbolt)
Bot 'Hadrian' rotation cast spell 35395 on 'Blackrock Worg'    (Crusader Strike)
Bot 'Nolen' rotation cast spell 100780 on 'Blackrock Worg'     (Tiger Palm)
Bot 'Morlune' rotation cast spell 585 on 'Blackrock Worg'      (Smite)
```

Levels after the test: `Botwarrior` 4, `Hadrian` 4, `Morlune` 4, `Everard` 4,
`Nolen` 4, each with several quests rewarded. `RestartCount = 0` for worldserver,
bnetserver and db. This confirms `BotMgr::Update()` can attach and tick five independent
`BotAI`/`BotQuestMgr` controllers in the same map.

**Known rough edge:** the movement code intermittently logs
`MoveSplineInitArgs::Validate: expression '_checkPathLengths()' failed for Player-1-0000000E`
when a guide `goto`/objective point is far or awkward; the point move is dropped for that
tick and retried, and the bots still progress, but it is worth tightening
(`BotQuestMgr::MoveTo` distance clamping / path checks) later.

### Guide chaining + quest-step tuning (2026-09-25, patches 0017-0021)

Standing up five bots exposed several questing-controller bugs, and finishing the
starter guide exposed the missing **next-guide transition**.

* **Kill steps inherited the wrong quest (patch 0017).** Zygor puts ``kill <creature>``
  (no quest id) immediately before the ``collect ... |q <quest>/<objective>`` it feeds.
  `DoKill` used the last `state.CurrentQuest`, which the preceding fire objective set to
  26391, so the Blackrock Invader kills were gated by the fire quest and never ended.
  `BotQuestMgr::ResolveStepQuest` now prefers a quest-bearing step in the same `Order`
  group (e.g. 26389 Blackrock Invasion). The objective watchdog for `objective`/`complete`
  steps was also raised (`OBJECTIVE_STEP_TIMEOUT_MS`).
* **Fast retry for pending turn-ins (patches 0018/0019).** A turn-in whose objectives are
  still pending had nothing to do but waited the full 180 s travel timeout before
  rewinding. It now rewinds after `Bot.Questing.TurnInRetry` (10 s). All step budgets are
  runtime-configurable (`Bot.Questing.StepTimeout`/`KillTimeout`/`ObjectiveTimeout`/
  `TurnInTimeout`/`TurnInRetry`, all in **seconds**), so tuning does not need a rebuild;
  edit `configs/worldserver.conf` and `.reload config`.
* **Multi-target objectives finish in one pass (patch 0020).** The fire objective used to
  advance as soon as the bot reached the hint coordinate, flipping to the turn-in after
  one fire. `HasIncompleteQuestItemObjective` keeps the bot on the step while an
  incomplete monster/gameobject objective still has a usable quest item; the quest-item
  search radius was widened to 250 yd so every fire is reachable from the one guide
  coordinate; and `BotQuestMgr` resets the step watchdog + quest retry budget whenever the
  stored objective total grows. `MAX_QUEST_RETRIES` was raised to 30.
* **Next-guide chaining (patch 0021).** The compiler hardcoded `"next": None`; it now
  reads Zygor's `next="..."` from the `RegisterGuide` metadata block and emits a new
  `bot_guide_next` table (`source`, `guide`, `next_guide`; `tools/guide-compiler/`).
  `BotGuideMgr::Load` loads the 107 links and `GetNextRoute` lazily loads the successor's
  steps on demand; `_routes` is a `std::deque` so the returned pointers survive later
  insertions. When a route ends, `BotQuestMgr` advances to the next guide (bounded by
  `MAX_ROUTE_TRANSITIONS`) instead of setting `Finished`. The new schema is
  `local_sql_fixes/characters/2026_09_25_02_characters_bot_guide_next.sql`; the guide data
  is (re)imported by `tools/guide-compiler/import-routes.sh --compile`.

**Verified live (2026-09-25):** the five human bots ran the `Human Starter` route to the
end and all advanced to `Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest
(1-70)` (155 steps), then kept leveling. Sample:

```
Bot 'Botwarrior' advancing to next guide 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)' (155 steps)
Bot guide manager loaded 15 route(s), 12072 quest starter(s), 107 guide chain link(s)
```

`RestartCount = 0`. The chain is real data: `Human Starter`'s `next` is
`Elwynn Forest (1-70)`, exactly what the client suggests.

### Quest-step diagnostics, item and exploration objectives (2026-09-24, patches 0027-0031)

The prioritised roadmap's P0 ("unblock questing") is patches 0027-0031. Everything
below was found by the instrumentation itself; the section exists because three
*different* root causes were hiding behind one symptom ("bots sit at Elwynn step ~30
and nothing happens").

**Patch 0027 — every skipped quest step names itself.** The four `DoAccept` exits that
were still silent now report, and the fourth (`!CanTakeQuest`) prints a full gate
breakdown built from `Player::CanTakeQuest`'s checks — level (against
`GetQuestMinLevel`, i.e. the client's `ContentTuning`), race mask, class mask, skill,
min/max reputation, prerequisite quest (with the state of that quest), breadcrumb
target, `CONDITION_SOURCE_TYPE_QUEST_AVAILABLE` conditions, the `disables` table and
the expansion gate — plus the same treatment for `DoTurnIn`, `DoHint`, `DoKill`, a
`goto` with no resolvable coordinate, a `talk` step that only records its NPC, and any
action with no handler. A rejected accept also runs the core's own failure path
(`CanTakeQuest(quest, true)`), so `Logger.misc` can name the exact core reason.

Live result: the "silent skips" the previous handoff suspected are **not** a blocker.
The overwhelming majority are correct skips of the compiler-flattened **class/race
variants** of a guide step group (`class mask 128 excludes this class` — the human
mage's variant of a warrior step) and of already-rewarded content
(`quest is already in the log, nothing to accept (rewarded)`). The real blocker was a
different thing entirely: an unfinished quest chain the route kept re-entering.

**Patch 0027 — item objectives are hunted, not skipped.** A `collect` step carries no
creature id (8,077/8,077 of them in the imported guides), so an *item* objective
("8x Large Candle", "10x Gold Dust") could never be progressed: the step advanced and
its turn-in looped forever. `BotQuestMgr` now resolves the drop source from the world
DB — `creature_loot_template` → `creature_template_difficulty.LootID` (that is where a
creature's loot id lives on this branch; `creature_template` has no `lootid`), with one
level of `reference_loot_template` — and kills + loots it exactly like a `kill` step.
Corpse looting moved out of `DoKill` into a shared `LootKilledTarget` that runs once
per action tick for *every* step, because a `collect` step can land the killing blow
too. Coverage: **8,401 of the imported guide steps (3,953 quests)** have an ITEM
objective. Verified live: `Bot 'Botwarrior' attacking 'Kobold Miner' (entry 40) for
item 773 of quest 47`.

**Patch 0029 — a distant objective creature is walked to, not chased.** The first item
hunt stalled: five bots stood still 150 yd from the nearest Kobold Miner, losing
health, with every rotation cast failing (`failed with result 118`/`13`) on an
out-of-range target. The log held the cause — **25 rejected player moves**:

```
MoveSplineInitArgs::Validate: expression '_checkPathLengths()' failed for Player-1-0000000C
```

`MoveChase` calculates a path whose length does not match the straight line, the spline
is dropped, `ChaseMovementGenerator` never retries, and `EngageObjectiveCreature`'s
"already chasing" guard then keeps the bot there forever. Beyond 30 yd the bot now uses
a **point move** — the mechanism every guide step already travels hundreds of yards
with — and only attacks and faces the target inside that range. The hunt also looks for
its drop source *before* walking to the guide's hint coordinate: once the approach is
under way the bot is moving away from that point, so insisting on it made the two
movements fight each other every tick.

**Patch 0031 — AREATRIGGER ("explore") objectives are credited at the guide's point.**
Quest 62 *The Fargodeep Mine* is "Scout through the Fargodeep Mine (1)" (wowhead), it
carries `QUEST_FLAGS_COMPLETION_AREA_TRIGGER` (`Flags = 12`), it has no `ScriptName`,
and its objective is `QUEST_OBJECTIVE_AREATRIGGER` (type 10, `ObjectID = -1`). In
TrinityCore that objective is credited **only** when the client announces entering the
trigger the quest is bound to (`WorldSession::HandleAreaTriggerOpcode`); there is no
server-side auto-credit and the objective has no usable id of its own. A socket-less
bot never sends that packet, so the objective stayed at 0 and the turn-in looped —
which is what wedged the whole Goldshire chain (47/60/62) behind it.

Patch 0028 first tried the faithful route (walk to the bound trigger and send the
packet), and the live run rejected it: three bots walked 600 yd to trigger 88, ended at
`(-9830.3, 123.3, 4.6)` — under the world, inside the mine — and died. The
`areatrigger_involvedrelation` rows for quest 62 (triggers 88 and 197) sit at
`(x, 0, 0)`; the mine's tunnel (38 `Kobold Tunneler` spawns, z 3-54) runs from
(-9907…-9733, y 82…238), so the sphere is in solid rock. **The relation data is stale,
this is not missing core functionality** — so the bot now walks the guide's *own*
exploration point (on the surface, where Zygor says to scout) and credits the objective
with the core's own sequence, the same one the handler performs after a client
announcement: `Player::SetQuestObjectiveData(objective, 1)` +
`SendQuestUpdateAddCreditSimple(objective)`, then `AreaExploredOrEventHappens` for a
`QUEST_FLAGS_COMPLETION_AREA_TRIGGER` quest, then `CompleteQuest` when
`CanCompleteQuest` allows — exactly the sequence `HandleAreaTriggerOpcode` performs
after the client announces its presence. The explored flag is the part that matters:
`CanCompleteQuest` refuses such a quest while `QuestStatusData::Explored` is false, so
crediting the objective alone left quest 62 INCOMPLETE with its turn-in looping. The
handling is driven by "is this an incomplete exploration quest" (AREATRIGGER objective
or the completion-area-trigger flag), not by "is the objective uncredited", so a bot
whose objective an earlier run already credited still gets its quest finished; every
call on that path is idempotent.

The faithful path stays **first** and is picked up automatically if the data is ever
fixed: a trigger the bot already stands inside is announced, and one within 40 yd of the
guide's point is walked to and announced; only the "600 yd away, under the world" rows
are refused.

**Patch 0030 — the hunt keeps its target** instead of re-scanning the grids within
250 yd four times a second (a kill step already cached its target in
`State::AttackTarget`; the hunt does now too).

**Patch 0032 — a rejected approach spline is retried.** When a rejected spline
(`_checkPathLengths()`) leaves the point generator installed but motionless, `MoveTo`'s
own de-duplication would skip every retry and the bot would stand still for the rest of
the step. `EngageObjectiveCreature` now re-issues the move when the distance to its
target has not shrunk, throttled to one retry every two seconds. 32 rejections were
logged in ten minutes of live play.

**Patch 0033 — the route cursor seeks past what the bot has already done.** Every
restart re-selects a bot's guide from step 0, so it walked hundreds of yards to accepts,
turn-ins, objectives and travel hints whose quests it had already finished, and only
learned that on arrival — that is what made every verification round look like a stall.
`SkipSatisfiedSteps` now advances the cursor past steps that can never do anything again
(quest rewarded or not on the log, objective already complete, `accept` already taken),
up to 64 steps per tick, logging one summary line per run. Quest-less steps — the
expensive travel hints and `talk` legs — follow the quest their guide step group names,
else the last quest the guide mentioned, else (for a step that opens the route) the first
quest-bearing step ahead, which is how the controller resolves them at runtime anyway.
Deliberately conservative: an `accept` the step may still take, a
`collect`/`kill` whose objective is unfinished, and an INCOMPLETE turn-in (which is what
rewinds to its objective) are *not* satisfied, so the cursor stops at the live frontier.

Measured before/after (one ten-minute window, five bots): 340
`quest is not in the log, nothing to turn in`, 160 `kill step's quest is not in the log`,
96 `quest is already in the log, nothing to accept (rewarded)`, 60
`objective step's quest is not active` — i.e. the majority of the route was a re-walk
that the pre-filter now skips.

Objective-type coverage of the imported guides, for the follow-up work: MONSTER 17,431
steps / 6,457 quests, ITEM 8,401 / 3,953, GAMEOBJECT 3,078 / 816, CRITERIA_TREE 1,059 /
428, AREA_TRIGGER_ENTER 684 / 213, PROGRESS_BAR 668 / 242, TALKTO 630 / 185, AREATRIGGER
65 / 47. AREA_TRIGGER_ENTER/EXIT (19/20) are credited by *area trigger entities*
(`AreaTrigger.cpp` → `UpdateQuestObjectiveProgress`), which are server-side, so those
need no client packet — untested here.

### Persisted guide cursor (2026-09-24, patch 0034)

`BotQuestMgr`'s route cursor used to live in memory only, so every worldserver
start re-selected a guide from step 0 and relied on the patch-0033 pre-filter to
walk the route back to the frontier. Patch 0034 persists the frontier itself.

**Storage.** `characters.character_bot_route` (`guid` PK, `guide_key`, `step`,
`goal`) — schema shipped by the patch
(`sql/updates/characters/master/2026_09_25_01_characters.sql`, applied by the
worldserver auto-updater like `character_bot_goal`). `BotMgr` owns the access
(`LoadBotRoute` on login, `SaveBotRoute`, `BotRouteCursor` cache) exactly as it
owns the goal; `BotQuestMgr` decides when to write.

**Writing.** `BotQuestMgr::Advance` marks the cursor dirty and
`MaybeSaveRouteCursor` (run once per controller tick) flushes it at most once
per `ROUTE_CURSOR_SAVE_MS` (2 s). A guide transition is written **immediately**
(`SaveRouteCursor` in the `next`-guide branch): the stored key and step must
never be persisted apart, or a resume would execute a step of the wrong guide.
Logout flushes unconditionally — `BotMgr::LogoutBot` calls
`BotQuestMgr::FlushRouteCursor` *before* it drops the cursor cache, so whatever
the bot was doing when it stopped is what the next login resumes. The two rewind
paths (`RewindToQuestObjectives`, `RewindToUnfinishedQuest`) mark the cursor
dirty too, since they move it backwards.

**Resuming.** `BotQuestMgr::ResumeRouteCursor` runs once, in the `!state.Started`
branch, before the normal `BotGuideMgr::SelectRoute` fallback:

* no row, or the recorded `goal` is not the bot's current goal → the normal
  selection (a goal change reselects the route from scratch);
* a guide key that is not loaded / not importable (`BotGuideMgr::GetRouteByKey`
  returning null) → the normal selection, never a guessed guide;
* `step > Steps.size()` (stale after a re-import) → step 0 of the stored guide;
* otherwise → that guide + step. `step == Steps.size()` is the legitimate
  "route finished" cursor: the route-end handling (unfinished-quest rewind,
  Zygor `next` chaining) runs right away instead of a full re-walk.

The pre-filter stays as the correctness net, so a stale-but-valid cursor
self-corrects on the first pass. `.bots list` shows the live frontier as a
column (`Human Starter@29/155`; `BotQuestMgr::GetFrontier`, which replaced the
never-called `GetRouteName`), and the resume logs
`Bot 'X' resumed guide route '...' at step N/M`. The same information is visible
directly in the DB:

```sql
SELECT c.name, r.guide_key, r.step, r.goal
  FROM characters c JOIN character_bot_route r ON r.guid = c.guid;
```

### Map-aware route selection (2026-09-25, patch 0049)

A bot can only walk to content on **its own map**: the travel executor that would take it
to another continent is roadmap item 5, so a guide from another map is unusable, and a bot
holding one burns every step against coordinates it can never reach. That is what happened
live to two pool bots: their persisted cursor pointed at the Dragonflight intro guide
(`Intro & The Waking Shores`, map 2444) while the character stood on map 0, so
`MoveSplineInit` dropped every move (`_checkPathLengths()`) and the bot wandered — one was
found next to Undercity, having walked the length of Lordaeron after a "guide point" 6 210 yd
away.

* **`BotGuideRoute::MapId`** — the map a guide's content is on: the majority map of its zone
  coordinates (`AreaTable.ContinentID`, the field `DB2Manager::Zone2MapCoordinates` matches
  an area's `UiMapAssignment` rows against, with the parent-area fallback for subzones like
  `Northshire`). Derived while a guide's steps load and logged with the route
  (`Bot guide route '...' (zygor): 155 step(s), map 0`).
* **`_guideMaps` + `CHAR_SEL_BOT_GUIDE_MAPS`** — the map of *every* imported guide in one
  aggregated `bot_guide_step` query (`Bot guide maps: 533 guide(s) resolved from 426 zone(s)`
  at startup). Needed because the guides that follow a `bot_guide_map` seed are reachable
  only through Zygor's `next` chain and are not loaded at selection time.
* **`SelectRoute`** prefers a loaded route on the bot's map (a route whose map could not be
  resolved is still accepted); when nothing loaded matches, it walks each race/class
  compatible candidate's chain (`MAX_CHAIN_WALK = 32` hops, using `_guideMaps` — no step
  loads) and takes the first guide on the bot's map. That is what a bot which outgrew its
  starter band needs: `bot_guide_map` seeds **one starter guide per race** (level 1-10), so a
  level-13 human has no in-band candidate at all — its chain (`Human Starter` → `Elwynn
  Forest (1-70)`) is where the on-map guide is. The pre-existing fallback (first matching
  guide) still covers a map no guide touches (an instance, a scenario map), so nothing
  regresses.
* **`ResumeRouteCursor`** drops a persisted guide from another map **when the bot's own map
  has one**, clearing the route pointer so the caller really re-selects;
  **`GetNextRoute`** refuses a `next` link that crosses maps and follows an on-map route
  instead.

Verified live: both stranded bots re-routed onto map 0 —
`persisted guide '...Intro & The Waking Shores (Full Zone)' is on map 2444 but the bot is on
map 0; selecting a route there instead`, then `starting guide route '...Elwynn Forest (1-70)'
(155 steps)` for the level-13 `Levelbot` (via the chain) and `'...Human Starter'` for the
level-8 `Furybot` (in band). Their travel targets are Elwynn coordinates again
(`travel estimate to (-8827, -158) map 0: walk 486 s`), and the three unstranded bots resumed
their Elwynn/Redridge guides unchanged; the next restart logged no rejection for any of the
five.

Known limitation: the chain walk takes the **first** on-map guide, and the imported bands are
wide (`Elwynn Forest (1-70)`, `Redridge Mountains (7-70)`), so a high-level bot stranded with
an off-map cursor resumes the earliest on-map guide of its race's chain rather than the one
matching its level. Item 5's travel executor is the real fix; this only stops the wander.
Note also that the map is the *zone's* map: the Dragonflight intro runs on its own scenario
map (2785) while the guide's zone resolves to 2444, which is exactly why the preference is a
preference — a bot on a map with no guide keeps the route it has.

### Guide selection: every compiled guide is a candidate (patch 0064, 2026-09-25)

A coverage check of the compiled route data came out lopsided. The *data* was nearly complete —
645 guides / 147 862 steps, **17 950 of the 17 951** referenced quests present in `quest_template`,
569 guides resolved to a world map, all eight step actions handled — but **only 57 of the 645 guides
were reachable as bot routes**: `bot_guide_map`, the selection table, held just the 13 hand-authored
race starter guides, so every other guide had to be found through Zygor's sparse `next=` metadata
(107 links). A level-16 bot that outgrew its starter band therefore fell back to a starter-zone
guide or wandered.

The band data was already compiled and unused: `bot_guide_step` carries `level_min`/`level_max`
(94 % of steps, from the addon's `RegisterGuide` metadata) and `faction` (100 %), and 86 guides also
carry Zygor's own `(<min>-<max>)` label on their last key segment.
`local_sql_fixes/characters/2026_09_25_05_characters_bot_guide_map_bands.sql` now derives one
selection row per compiled guide from them (the levelling family only; the starter guides stay
hand-authored and race-specific) and is applied *after* a guide import by
`tools/guide-compiler/import-routes.sh`:

| column | source |
|---|---|
| `faction` | the guide's own steps, *ignoring* shared `Both` steps when deciding: a guide whose only real faction is Horde is Horde. (15 guides are `Both` + `Horde`; reading them as "any" handed a Horde zone guide to an Alliance bot, which then skipped every step as a faction variant.) |
| `min_level` / `max_level` | the label on the guide's last key segment when it has one, else the band its steps carry |
| `priority` | `min_level * 1000 + steps` — which is what makes the loader's existing `ORDER BY priority DESC, id ASC` do the work: the guide whose content *starts* closest below the bot's level first, and within that band the **fullest** route. A zone guide has hundreds of steps, a side guide (a warfront extra, a follower, a questline) tens, so a side guide cannot win a band by accident. The starter rows moved to their own tier (`100000`, hand-authored file) so they still win levels 1-10. |

`BotGuideMgr::SelectRoute` was rewritten around that: it walks the **candidates** (the loaded routes
now start empty) in two passes — in band and on the bot's map first, then in band with *no* resolved
map (a map-less guide cannot be placed, so it is a guess and must not outrank a guide known to be
here) — then the chain walk from a band-matching candidate (its `next=` successor may be on this
map), then the first band match anywhere. `Load` no longer loads every selection row's steps: it
keeps the candidates light (key + band + faction) and `LoadRoute` loads only the winner, so 622
candidates do not pull 147 862 steps into memory at startup. The loader line is now
`Bot guide manager loaded 624 route candidate(s), ...` and the pool's bots load their routes on
demand (the persisted cursor path already did: `GetRouteByKey` → `LoadRoute`).

Measured after the change — **guides selectable per level band** (band + faction, before the on-map
filter; 57 were reachable before):

| bot | selectable guides |
|---|---|
| Alliance level 12 | 292 |
| Alliance level 20 | 313 |
| Horde level 45 | 308 |
| level 75 (any faction) | 47 |

Verified live: a level-1 human with no cursor still starts `Human Starter`, a level-12 human on map 0
is handed an EK zone guide of its band, a Horde elf on Kalimdor is handed a Horde/Kalimdor one, and
all five pool bots resumed their persisted cursors unchanged (the cursor wins over selection, as
before).

**Known limitation.** Zygor's labels are *wide* — `Westfall (5-70)` and `The Cape of Stranglethorn
(10-70)` differ by their entry level, not by their content — so within one band the fullest route
wins and a cursorless bot can be handed a zone above its own level. The sharper signal (a zone's real
level) is not in this database: quest and creature levels are client `ContentTuning` DB2 data,
`quest_template` has no level column and `RewardXPDifficulty` is a *player-level* tier (0-7 across
every zone, i.e. it separates nothing), and `creature_template`/`creature_template_difficulty` carry
no level either. A bot with a cursor — every pool bot — follows Zygor's `next=` chain as before and
is unaffected.

### Chromie Time (Timewalking Campaigns) (2026-09-26, patch 0065)

Chromie Time — retail's "Timewalking Campaigns" — is the player state that puts a levelling
character into *one expansion's* timeline: the world and its content scale to the band, and the
timeline's era mask scopes what the client offers (the random dungeon pool here). For the bots it is
the structural prerequisite for scaled levelling: the Zygor/RXP routes are written *as* bands of an
expansion's content, so without a timeline a bot that out-levels its band sees grey quests while its
guide keeps pointing at them.

Ported from the StefalWoW fork (`stefalwow/`, HEAD `b5d94105`, a readable 12.x fork), which carries
every layer; the design table, per-layer references and the port plan were recorded in `ROADMAP.md`
item 12 (now in `ROADMAP-done.md`).

**What upstream already had** (so the port is smaller than it looks): the update fields
`ActivePlayerData::UiChromieTimeExpansionID` and `CTROptions::{ChromieTimeExpansionMask,
ConditionalFlags, FactionGroup}`, the DB2 metadata `UIChromieTimeExpansionInfoMeta`, the gossip
option id `GossipOptionNpc::ChromieTimeNpc` (= 40) and its `PlayerInteractionType`, both opcodes
(`CMSG_CHROMIE_TIME_SELECT_EXPANSION` / `SMSG_CHROMIE_TIME_SELECT_EXPANSION_SUCCESS`),
`SPELL_EFFECT_SET_CHROMIE_TIME` (277 — dispatched to `EffectNULL`) and the ModifierTree cases
`PlayerIsInChromieTime` (300) / `PlayerIsInAnyChromieTime` (301) /
`PlayerInChromieTimeForScaling` (304) in `AchievementMgr::ModifierTreeSatisfied`, which read exactly
the two fields this patch writes. That last point matters: **PlayerConditions already gated on a
timeline start working** the moment the state is set, with no further core work.

**What ships:**

|Layer|Where|
|---|---|
|DB2 store|`UIChromieTimeExpansionInfoEntry` + `UIChromieTimeExpansionInfoLoadInfo` + `sUIChromieTimeExpansionInfoStore` (`LOAD_DB2`), the three hotfix statements and the two hotfix tables (`sql/updates/hotfixes/master/2026_09_26_00_hotfixes.sql`). The records are the **client's** (`Data/dbc/.../UIChromieTimeExpansionInfo.db2`); nothing is compiled from the addon|
|Player state|`Player::SetChromieTime(int32)` — writes `UiChromieTimeExpansionID`, the record's `ExpansionMask` into `CTROptions::ChromieTimeExpansionMask`, the low `ConditionalFlags[0]` bit via `SetChromieTimeConditionalFlags`, refreshes `FactionGroup`, sends the `[previous, current]` CTR block and calls `PhasingHandler::OnConditionChange` (the flags feed content tuning and the phasing conditions)|
|Level band|`Player::ChromieTimeMinLevel = 10`, `ChromieTimeMaxEntryLevel = 70`, `ChromieTimeDeactivationLevel = 81`; `GiveLevel` force-clears at 81 and teleports the character to its faction capital|
|Era helpers|`Player::GetChromieTimeEraName(mask)` (the mask's **highest** bit is the timeline's own era — the Cataclysm record carries the Classic bit too) and `ResolveChromieTimeExpansion(text)` (era keyword or record id), so a command can say `cata` instead of `5`|
|Persistence|`characters.chromieTimeExpansionId` (`smallint unsigned`, `sql/updates/characters/master/2026_09_26_00_characters.sql`), in the character SELECT/INSERT/UPDATE, re-applied on login **unless** the character is at or above the deactivation level (a stale row cannot resurrect a timeline). The login burst also sends the CTR block once (with an empty previous block) to every player, as retail does|
|Condition|`CONDITION_CHROMIE_TIME = 61`: `Condition::Meets` (0 = any timeline, else the exact record id), the searcher-type mask (`GRID_MAP_TYPE_MASK_PLAYER`), `isConditionTypeValid` (the id must exist in the store) and the `StaticConditionTypeData` name entry|
|LFG|`LFGMgr::GetRandomAndSeasonalDungeons(..., uint32 chromieTimeExpansionMask = 0)` filters the random/seasonal pool to the mask's eras (the bits are `Expansions` values), the lock-status path returns `LFG_LOCKSTATUS_HAS_RESTRICTION` outside it, and `SendLfgPlayerLockInfo` passes the player's mask|
|Spell|`Spell::EffectSetChromieTime` for effect 277 (`MiscValue` = the record id, `0` clears, validated against the store)|
|Client shell|`WorldSession::HandleChromieTimeSelectExpansion` (gossip vendor + the open `ChromieTime` interaction + band + record validated), the success packet, the opcode registration, `GossipOptionNpc::ChromieTimeNpc` now starting its interaction instead of being `NYI`, the `npc_chromie_timewalking` script (the "return to the present" gossip option → `SetChromieTime(0)`) and `.chromietime [list \| off \| <era\|record id>]` (RBAC 1012)|
|Bot path|`.bots chromietime <botname> [<era\|record id>\|off]` (RBAC 1013, console-capable) through `BotMgr::Get/SetBotChromieTime`: applied **live** to an online bot, **written to the row** of a parked one — the same online/parked split as `.bots teleport`. Bots never receive packets, so this is the path that matters for the framework|
|World data|`local_sql_fixes/world/2026_09_26_00_world_chromie_time.sql`: 19 `CONDITION_CHROMIE_TIME` terrain-swap rows ("this era's terrain is not shown in that timeline": Blasted Lands WoD 1190, Silithus Wound 1817, both MoP gunships 1066/1074, Dragonmaw Port 736, Mount Hyjal 719), Chromie's gossip menu **25426** options (the menu `creature_template_gossip` already binds her to, which had **no** options, so the timeline UI was unreachable) with their state conditions, and the deselect script binding|

**Verified live** (dev-loop binary, 5-bot pool, `worldserver/bnetserver/db` `RestartCount = 0`):

```
TC> chromietime list
|cffffd0005|r - cata (expansion mask 0x9, content tuning 1702)
|cffffd0006|r - tbc (expansion mask 0x2, content tuning 1700)
|cffffd0007|r - wotlk (expansion mask 0x4, content tuning 1701)
|cffffd0008|r - mop (expansion mask 0x10, content tuning 1703)
|cffffd0009|r - wod (expansion mask 0x20, content tuning 1704)
|cffffd00010|r - legion (expansion mask 0x40, content tuning 1705)
|cffffd00014|r - sl (expansion mask 0x100, content tuning 2570)
|cffffd00015|r - bfa (expansion mask 0x80, content tuning 776)
|cffffd00016|r - df (expansion mask 0x200, content tuning 2907)
TC> bots chromietime Levelbot
Bot 'Levelbot' is not in Chromie Time.
TC> bots chromietime Levelbot cata
Bot 'Levelbot' is now in Chromie Time 5 (cata).
TC> bots chromietime Levelbot
Bot 'Levelbot' is in Chromie Time 5 - cata (expansion mask 0x9, content tuning 1702).
```

* **the fields and the flags** (`bots testchromie`, a temporary helper removed before publishing):
  `field=0 mask=0x0 flags0=0` → `field=5 mask=0x9 flags0=1`, and the shipped **terrain-swap
  condition** for Blasted Lands (`1190`) went from `applies: yes` to `applies: no`, evaluated through
  the core's own `IsObjectMeetingNotGroupedConditions(CONDITION_SOURCE_TYPE_TERRAIN_SWAP, ...)` — i.e.
  the new condition type really gates data;
* **persistence**: `.bots save` + `.bots logout` leave `chromieTimeExpansionId = 5` in the character
  row, and the next `.bots login` restores `field=5 mask=0x9 flags0=1` (the login re-apply);
* **the deactivation level**: `.character level Levelbot 81` cleared it (`.bots chromietime Levelbot`
  → *is not in Chromie Time*), the saved row went to `0`, and the bot stood in Stormwind
  (`(-9175.2, 848.1, 92.4) map 0`);
* **the ids are the store's, not the .db2 reader's**: the first cut of the world data used ids taken
  from `UIChromieTimeExpansionInfo.db2` with an ad-hoc WDC5 reader (the file carries no ID column, so
  the reader invented 254/508/772/…) and all **19** rows were rejected at load —
  `has non existing UiChromieTimeExpansionInfo id in value1 (508), skipped` in
  `logs/worldserver/DBErrors.log`; the corrected file (ids 5..16) loads with zero rejections. Always
  take these ids from the store (`.chromietime list`).

**The pool puts every bot into a timeline (patch 0066).** A bot has no client to pick one from
Chromie's gossip menu, and a bot that out-levels its band sees grey quests while its guide keeps
pointing at them, so `BotMgr::EnsureChromieTime` (from the per-bot AI tick, 10 s throttle) enters
`Bot.ChromieTime.Expansion` (default `df` — the Dragon Isles campaign) as soon as a bot is old
enough and has none; a bot that already carries one is left alone, and the setting is re-read
every 30 s so `.reload config` works. The accept/turn-in/attack lines carry the scaling context,
which is how the effect is visible at all:

```
Bot 'Trailbot' accepted quest 47 (quest level 11, bot level 11)
Bot 'Havoctest' turned in quest 47 (quest level 60, bot level 60, 8150 xp)
Bot 'Everard' attacking 'Chasm Slime' (entry 42463, level 5, bot level 16)
```

Measured on one bot and the same quests, with the timeline and without it (the Classic quests'
non-timeline tuning caps at 30):

|bot level|Chromie Time|quest 47 level|quest 47 XP|
|---|---|---|---|
|60|16 (`df`)|**60**|**8150**|
|60|none|30|410|
|11|16 (`df`)|11|1550|
|11|none|11|1550|

Two things to read out of it: the timeline multiplies old-zone quest XP ~20× at a level above the
band's cap, and **below the cap it changes nothing** — which is why a low-level bot's log looks
identical either way.

**Known gaps (recorded, not papered over):**

* **Creature levels do not scale with a timeline** — **fixed in patch 0073** (roadmap item 45, and
  before that the gap was: `Creature::ApplyLevelScaling` built a spawn's level from the creature
  difficulty plus the map/area content tuning and passed **empty** flags to `GetContentTuningData`,
  so a level-60 bot in the Dragon Isles timeline met the same spawn-level mobs as without it — the
  log line showed it, `level 5, bot level 16`, while the bot's own quests were level 16). See
  *Per-viewer creature scaling* below.

* **The LFG mask filter is wired but unobservable in this dataset.** 67 `LFG_TYPE_RANDOM` records
  exist in `LFGDungeons.db2` and **0** of them have a map difficulty, so
  `LFGMgr::LoadLFGDungeons` drops every one of them at load and `GetRandomAndSeasonalDungeons`
  returns an empty pool for *any* mask and *any* level (measured at 10/20/30/40/50/60/70/80 with and
  without a timeline). Re-verifying the filter needs a dataset whose random entries survive that gate.
* **Only a real client can confirm the *rendering*.** The option → client-UI link is settled from
  this client's own data (`GossipNPCOption.db2`: record 32282 = GossipNpcOption 40 + GossipOptionID
  51901, record 31216 = the same option with 51902 — the ids the shipped world rows carry), and the
  server half (the `ChromieTime` interaction the option opens, the CMSG handler, the deselect
  script) is verified as far as a socket-less session allows. What no check here can cover is the
  client actually drawing its timeline list and accepting the CTR block packet — that needs a game
  client (the Burralis one), which this workflow does not have.
* **Nothing enters a timeline automatically.** A bot keeps what the roster/row/command set; a policy
  ("a questing bot picks the timeline of its guide's band") is a separate decision.
* Left out on purpose: the fork's `timerunningSeasonId` column, their Dragonflight capital phases
  16439/16440 (**absent** from this client's `Phase.db2`, so dead data) and their Orgrimmar Chromie
  spawn (this TDB spawns her in Stormwind, guid 8000063, and binds menu 25426).

### Per-viewer creature scaling (2026-09-26, patch 0073, roadmap item 45)

**What was wrong.** A creature's content tuning band was resolved **once, at spawn**, with an empty
redirect list (`Creature::ApplyLevelScaling` → `sDB2Manager.GetContentTuningData(contentTuningId, {})`)
and stored in `UF::UnitData::ScalingLevelMin/Max`. `Creature::GetLevelForTarget` already implemented
retail's clamp (`clamp(targetLevel + ScalingPlayerLevelDelta, min, max) + ScalingLevelDelta`) and the
whole combat/XP/reputation/aggro chain already consumed it — but with the *timeline-less* band, so a
bot inside a Timewalking campaign fought mobs scaled as if it had no campaign: item 45's live symptom
was `Bot 'X' attacking '<mob>' (entry E, level 5, bot level 16)`, i.e. a level-16 bot in a level-16
quest zone fighting level-5 kobolds. The timeline scaled quests (`Player::GetQuestLevel` passes
`CtrOptions->ConditionalFlags`) but not the world.

**The fix.** `Creature::GetViewerScalingLevels(Player const*)` resolves the spawn's tuning with the
**viewer's** flags (`sDB2Manager.GetRedirectedContentTuningId(contentTuningId,
viewer->m_playerData->CtrOptions->ConditionalFlags)`) and caches `min/max` per *redirected* tuning id
(one entry per distinct viewer timeline; `ApplyLevelScaling` clears the cache whenever the spawn is
re-tuned). `Creature::GetLevelForTarget` clamps into that band. `GetScalingLevelMinFor/MaxFor` expose
it. A viewer whose flags do not redirect the tuning resolves exactly the band the old code used, so
nothing changes outside a campaign (measured: `hp x1.000, dmg x1.000, armor x1.000` for a level-40
viewer without a timeline).

The fields a client draws a scalable creature's level from are per viewer through the core's own
mechanism: `UF::UnitData::Level`, `EffectiveLevel`, `ScalingLevelMin` and `ScalingLevelMax` are
`ViewerDependentValue` tags with specializations in `ViewerDependentValues.h`, wired into the
(checked-in, generated) `UpdateFields.cpp` create and update paths. `ScalingLevelDelta` stays the
spawn's own random value and `MaxHealth` stays the one shared pool.

**Measured** (entry 701 *Bloodscalp Mystic*, guid `Creature-0-1-0-0-701-00000002D4`, spawn level 30,
content tuning 18; `.bots scaling <botA> <botB> 701`):

| viewer | flags[0] | resolved tuning | band | level | hp/dmg/armor × | base kill XP |
|---|---|---|---|---|---|---|
| level 12, df timeline | 1 | 3011 | 10..90 | 11 | 0.110 / 0.129 / 0.613 | 61 |
| level 60, df timeline | 1 | 3011 | 10..90 | 59 | 2.433 / 2.448 / 1.690 | 292 |
| level 5, no timeline | 0 | 18 | 10..30 | 10 | 0.086 / 0.105 / 0.581 | 48 |
| level 40, no timeline | 0 | 18 | 10..30 | 30 | 1.000 / 1.000 / 1.000 | 0 |

and per viewer the update payload that client receives for those five fields (same creature guid,
built with `Creature::WriteUnitDataUpdateForViewer`, the production serializer):

```
Dallin (12, df):  02 00 00 3b 01 0c 00 00 00 0c 00 00 00 0a 00 00 00 5a 00 00 00 00 00 00 00
                  Level 12, EffectiveLevel 12, ScalingLevelMin 10, ScalingLevelMax 90, Delta 0
Bruce  (60, df):  02 00 00 3b 01 3b 00 00 00 3b 00 00 00 0a 00 00 00 5a 00 00 00 00 00 00 00
                  Level 59, EffectiveLevel 59, ScalingLevelMin 10, ScalingLevelMax 90, Delta 0
Bruce  (40, off): 02 00 00 3b 01 1e 00 00 00 1e 00 00 00 0a 00 00 00 1e 00 00 00 00 00 00 00
                  Level 30, EffectiveLevel 30, ScalingLevelMin 10, ScalingLevelMax 30, Delta 0
```

`02 00 00 3b 01` is the update-field mask: 1 byte blocks mask (block 1), then block 1's 32 bits,
whose bit 0 is the "block present" marker and bits 8/9/11/12/13 are the five fields — the mask is the
same for every viewer, the values are not.

**How to check it again.** `.bots scaling <botA> <botB> <creature entry>` (RBAC 1014, console-capable)
prints, for the nearest spawn of that entry to `botA`: the spawn's entry/guid/spawn level/tuning, and
per viewer the timeline (`chromieTimeExpansionId`, era, expansion mask), `flags[0]`, whether it sees
the spawn and is attacking it, the resolved tuning, the band, the projected level, the per-target
health/damage/armor multipliers, the base kill XP (`Trinity::XP::BaseGain`) and the payload above.
The questing controller also prints the projection in its own flow:
`Bot 'Haiden' attacking 'Bloodscalp Mystic' (entry 701, guid Creature-0-1-0-0-701-00000002FC, level 30 (for this bot 11), bot level 12)`
— the same guid attacked by `Furybot` (level 20) logs `(for this bot 20)`.

**Gotchas for the next change here.**

* `changesMask[0]`, `[32]`, `[64]`, … are **block-present markers**, not fields: a hand-built
  `UF::UnitData::Mask` must set the marker of the block it sets fields in, or `WriteUpdate` writes
  the mask bits and then nothing (the fields are gated on `if (changesMask[32]) { if (changesMask[40]) … }`).
* `Trinity::XP::Gain(player, victim)` returns 0 outside the killing blow, because it multiplies by
  `1 - 2 * victim->m_PlayerDamageReq / victim->GetMaxHealth()` and an undamaged creature carries
  `m_PlayerDamageReq = GetHealth() / 2`. Use `Trinity::XP::BaseGain(playerLevel,
  victim->GetLevelForTarget(player))` for the level-derived part.
* `ScalingPlayerLevelDelta` (`Player::SetXP`) is −1 while a player below max level has under 50% XP,
  so "projected level == viewer level ± 1" is normal, not a sign of a stale band.
* The `UnitData::Level`/`EffectiveLevel`/`ScalingLevelMin`/`ScalingLevelMax` tags live in
  generated files (`UpdateFields.h`/`.cpp`, marked "automatically generated"); the generator is out
  of tree and has no viewer-dependent attribute for them, so the wiring is hand-written. A future
  regeneration breaks the build (the specializations in the hand-written `ViewerDependentValues.h`
  would name a missing tag) rather than silently dropping the behaviour.
* The `ConditionalFlags` this keys on are **one bit** (`Player::SetChromieTimeConditionalFlags` sets
  bit 0 for any timeline), so two *different* campaigns resolve the same band; only
  "in a campaign vs not" (and the viewer's own level) is observable. Per-campaign bands would need
  the timeline encoded in those flags — that is patch 0065's wiring, not this code.
* A creature has **one health pool**: the per-viewer level is a projection, `MaxHealth`/`Health`
  stay shared, and only the per-target multipliers make combat correct. Do not "fix" the health bar
  by sending a per-viewer `MaxHealth`.

### Quest-defect triage ledger (`bot_problematic_quests`, patch 0036)

A bot that hits a *content* defect - a quest the guide names but the server cannot run -
used to either spin until a step watchdog fired or skip the step silently, with only a
`Bot.Questing.Debug` line (which scrolls away) as a trace. `characters.bot_problematic_quests`
records those defects, **one row per distinct defect rather than per occurrence**, so the
table doubles as the work list for questing fixes.

|Column|Meaning|
|---|---|
|`quest_id`, `reason`|the defect; `reason` is a stable machine key (below)|
|`race`, `class`|the observing bot (0 = any). The compiler flattens the guide's class/race conditionals into one step group, so many defects only occur for one variant - and *correct* variant skips are never recorded, which is what keeps the list useful|
|`detail`|the human-readable context the step diagnostics already build (the failing `CanTakeQuest` gates, the objective types, the stale trigger rows, …)|
|`guide_key`, `step_index`|where it was hit (latest sighting)|
|`occurrences`|how many times a bot hit it - once per step entry, not per tick|
|`first_seen`, `last_seen`|sighting window|
|`fixed`|triage bookkeeping; the writer never changes it, so a defect that comes back after being fixed shows up by its `last_seen`|

**Write path.** `BotQuestMgr::RecordProblem` (called next to the existing `DiagStep` exits)
throttles to one record per (step, reason) - a step is retried every
`ACTION_INTERVAL_MS`, so a per-tick defect would otherwise count four times a second - and
hands the defect to `BotMgr::RecordQuestProblem`. That keeps the known defects in an
in-memory `std::set` loaded once from the table (`BotMgr::LoadBotProblems`, called from
`Initialize`), so "have I seen this?" never round-trips to the database: a **first**
sighting inserts the row and logs at **error** level, a **known** one only counts
`occurrences`/`last_seen` up (one `INSERT … ON DUPLICATE KEY UPDATE` for both) and logs at
debug level. `Bot.Questing.LogProblems = 0` keeps the first-sighting error lines but turns
the persistence off, for a noisy investigation.

**Reason keys** (`PROBLEM_*` in `BotQuestMgr.cpp`), i.e. the structural failures only -
every correct skip (a class/race variant of a flattened step group, already-rewarded
content, a step that is merely travelling) is deliberately absent:

|Key|Detected at|Meaning|
|---|---|---|
|`quest_missing`|`DoAccept`|the guide names a quest with no `quest_template` row|
|`no_starter`|`DoAccept`|no starter of any kind: neither a `creature_queststarter` nor a `gameobject_queststarter` row. A gameobject source is used (patch 0052); when it exists but the core refuses the interaction (the gameobject is not a `QUESTGIVER`), the row records that with the entry and type|
|`no_ender`|`DoTurnIn`|the turn-in side of the same (`creature_questender` / `gameobject_questender`)|
|`prereq_missing`|`DoAccept`|a `PrevQuestID` / breadcrumb target the bot cannot take - the head of a chain that otherwise cascades into silent skips for every quest behind it|
|`not_takeable`|`DoAccept`|any other `CanTakeQuest` gate (reputation, skill, conditions, disables, expansion); the row's `detail` is the full gate breakdown. Class/race/level variants are classified as *correct* skips by `ClassifyTakeQuestFailure` and never recorded|
|`quest_declined`|`DoAccept` (patch 0067)|not a defect at all: every gate the controller can name passes and the core still refuses the quest (a mutually exclusive group whose other branch is already rewarded, a daily/weekly cooldown, a dependent quest). Recorded once so the triage sees it, and the quest's steps are skipped as a unit - it used to be re-attempted step by step (852 `not_takeable` hits in one session were mostly this) and it cascades: a successor whose prerequisite was declined this route is skipped as well|
|`no_drop_source`|`DoHint`|an ITEM objective whose item no creature loots; the detail says when it comes from a `gameobject_loot_template` instead (the hunt only kills creatures)|
|`objective_unhandled`|`DoHint` (the step has nothing left to try and advances) and the `UpdateBot` watchdog|an objective step whose quest still has an incomplete objective the controller cannot credit: GAMEOBJECT without a usable quest item, `PROGRESS_BAR`. A `CRITERIA_TREE` objective is **not** a bot-side gap and is worded as such (patch 0055): the core evaluates the tree's criteria itself and credits the objective through `QuestObjectiveCriteriaMgr::CompletedObjective` → `Player::KillCreditCriteriaTreeObjective` (`QuestObjectiveCriteriaMgr.cpp:212`, `Player.cpp:16702`), so the row says "the core credits it from the tree, so a criterion of that tree did not complete" - a premature bot-side credit would fake progress and is deliberately absent|
|`objective_no_credit`|`UpdateBot` watchdog|a *handleable* objective that earned no credit within its step budget|
|`quest_item_missing`|`DoUse`|a `use`/`cast` step whose quest has an incomplete interaction objective but no resolvable quest item|
|`areatrigger_stale`|`DoHint`|an exploration quest whose bound `areatrigger_involvedrelation` rows are unusable (the objective is credited at the guide point instead, patch 0031)|
|`target_phased`|the failed target search of a kill / loot / talk step (`DoKill`, the item hunt, `CreditTalkToObjective`, `CreditGameObjectObjective`), the accept/turn-in giver and ender search, and the objective watchdog|every spawn of the target entry is in a non-default phase (`creature.PhaseId` / `gameobject.PhaseId`), which the phase-filtered grid searches can never see (patch 0050). Since patch 0056 the step first *steps into* those phases (`BotQuestMgr::PhaseBotInto`, removed again by `Advance`), so the key is recorded only when that did not help (more phases than a guide step can mean) — the searched target then still has to be reached by distance|
|`no_travel_mode`|`LogTravelEstimate` (the mode picker), once per step|a guide step marked `|noway` - a hop the guide expects a flight, portal or boat to cover - for which no mode is ready: no flight master within reach, a hearthstone that is missing/recharging/not worth it and no mount. The detail is the full estimate line, and the row is the work list for the travel modes still missing (portals, boats/zeppelins/tram transit, scripted rides). Recording is diagnostic only: the step then falls through to its own action, which advances (patch 0056's rule for a hop the controller cannot cover)|

**`.bots problems` (patch 0039)** is the ledger without a MySQL client:

```
.bots problems [open|fixed] [<limit>]      # hottest-first rows + a per-reason summary
.bots problems fix <questId> <reason>      # mark a defect fixed
```

`fix` updates every observed variant of that `(quest_id, reason)` at once (the race/class
column is the observing bot, not a different defect) and also drops the row from
`BotMgr::_botProblems`, so a defect that comes back after being fixed is logged as a **first
sighting** again — the table stays a work list rather than a graveyard. The write is a
blocking `DirectExecute` (the command reports the result, so the next read has to see it).
RBAC permission 1007 → role 192 (GM level 3); the console bypasses RBAC entirely
(`CliHandler::HasPermission` returns true). Verified live: 66 open rows with a per-reason
summary, 4 rows moved to `fixed` by one `fix` command, the fixed listing showing their
detail + timestamps, and the open count dropping by exactly those 4 in the same batch.

Recording is **diagnostic only**: each call sits next to the exit that already decided
what to do, and never changes the controller's behaviour.

### Not grinding on quests the server cannot run (2026-09-26, patch 0067)

A monitoring pass on the 20-bot pool (its levels, the log, the triage ledger) found the fleet stalled
the way the ledger suggested: three bots had been looping on quest **26209** for hours, and the
biggest buckets were quests that could never progress. Four fixes, one theme - *a bot cannot fix a
data gap, and it must not pay hours for that fact*.

|Defect|Fix|
|---|---|
|A quest nothing can credit (26209: its objectives are MONSTER rows whose entries have **no spawn** in this DB, and the item the quest is named after has no item-effect row - roadmap item 46). The controller's own loop: the objective watchdog fired, the turn-in rewound to the objective, the step timer reset, repeat - 144 ledger hits, hours of walking|A **rewind** that finds the objective total unchanged across `REWINDS_BEFORE_GIVING_UP` (3) round trips gives the quest up for the route: one log line, the quest is added to `State::GivenUpQuests`, and `AdvancePastQuest` moves the cursor past every step of the quest. The objective watchdog and the step dispatcher do the same, both rewinds refuse a quest in the set, and the set is cleared when the route changes (a fixed dataset is tried again). The ledger keeps the row, so the defect is not lost|
|A quest item that is not *this quest's* item. All vanilla quest items look alike (`ITEM_CLASS_QUEST` + an on-use spell), so a bot carrying an unrelated one entered the "use the item on the objective" path for a quest that needs no item - and, with no target creature in the world, reported itself busy forever|`IsQuestItemForQuest`: the item path only accepts the guide's own `item_id` (patch 0040), an item that *starts* the quest, or one whose on-use spell credits/summons one of the quest's objectives. The working case this path exists for (Milly's Fire Extinguisher, 26391 - the guide names 58362) still wins|
|`not_takeable` (28 defects / 852 hits) was mostly a quest the core refuses while every inspected gate passes - an exclusive group, a cooldown, a dependent quest|`ClassifyTakeQuestFailure` returns the new `TakeQuestFailure::Structural` for that case: one `quest_declined` row (the detail says why) and the quest's steps are skipped as a unit. Successors whose prerequisite was declined this route are skipped too (roadmap item 50)|
|`PROGRESS_BAR` objectives were read as if trackable (`StorageIndex = -1`), so `GetQuestObjectiveData` returned 0 *and logged a core error*, and the ledger reported a full bar as unmet|The objective total and the unhandled-objective wording skip the bar and report an incomplete one through the core's derived answer (`CanCompleteQuest`); no credit call was added, because the bar is the core's own aggregate (roadmap item 6)|
|A quest the controller declines leaves its *successors* re-attempting their accept step (one declined quest 26215 sat behind seven successors, ~52 ledger hits each)|Patches `0068`/`0071`: a successor whose blocking prerequisite was given up on for the route - or which **cannot be obtained at all** (no `creature_queststarter`, no `gameobject_queststarter`, bot not on it) - is recorded once and its steps are skipped as a unit (`Bot 'X' skipping quest 26257 as well: its prerequisite 26252 cannot be obtained (no starter of any kind)`)|

Two robustness fixes came out of reading the crash the first version caused: `SpellInfo::GetEffect`
**asserts** when indexed past the effect slots a spell actually has, and both a new predicate and the
portal index's `spell_target_position.EffectIndex` (which comes from the world DB) indexed by
`MAX_SPELL_EFFECTS` - a world-DB row pointing past a spell's slots could take the server down at load.
Both now walk the spell's own effect list or bound-check it.

Verified live (20-bot pool, `RestartCount = 0`):

```
Bot 'Levelbot' giving up on quest 26209 after 3 rewind(s) with no objective progress (objective total 0): the ledger has the defect; moving past its steps
Bot 'Trailbot' giving up on quest 26209 after 3 rewind(s) with no objective progress (objective total 0): ...
Bot 'Nolen' giving up on quest 176 after 3 rewind(s) with no objective progress (objective total 0): ...
Bot 'Everard' declining quest 26215 (no inspected gate failed (exclusive group, cooldown or dependent quest)); skipping its steps
Bot 'Furybot' giving up on quest 26569 after 3 rewind(s) with no objective progress (objective total 0): ...
Bot 'X' skipping quest 26228 as well: its prerequisite 26215 was given up on for this route
```

and the log's dominant activity turned into real questing - `step 30 (collect) quest 47: hunting
'Kobold Miner'` / `walking to 'Kobold Miner' (entry 40) to loot item 773` (89 + 77 lines in the
sample window) - where before it was one quest's rewind loop.

### The bot transport helper + the teleport ack (2026-09-25, patch 0053)

Every verification that needs a bot somewhere specific used to cost the same dance: park it
in the roster, `UPDATE characters.position_*`, point `character_bot_route` at a step, flip
`Bot.AutoLogin.Min`/`Max` so the auto-login pool would not fight the manual login, relog, then
restore all of it. The route-strand, hearthstone and phase tests each paid it, and the
hearthstone one needed the bot tens of minutes away. Patch 0053 replaces it with console
lines:

|command|what it does|
|---|---|
|`.bots teleport <botname> <x> <y> [z] [map]`|`Player::TeleportTo` for an online bot; for a parked one it writes the position its next login loads. `z` defaults to the terrain/water height and the map to the bot's own, like `.go xyz`|
|`.bots teleport <botname> <game_tele name>`|the `.tele` mechanism (`ObjectMgr::GetGameTeleExactName`; 2 286 rows live)|
|`.bots teleport <botname> quest <id>`|the quest's point of interest, what `.go quest` uses|
|`.bots teleport <botname> creature <entry>`|the nearest spawn of an entry, preferring the map the bot is on (the world-first spawn may be on another continent)|
|`.bots position <botname>`|where the bot is **now** - the live world object for an online bot, the saved row for a parked one, labelled as such|
|`.bots save [<botname>]`|flush the character row, so a DB read is trustworthy without logging the bot out|

`BotMgr::GetBotLocation` / `TeleportBotTo` / `SaveBots` own the logic and the two new
prepared statements (`CHAR_SEL_CHARACTER_POSITION`, `CHAR_UPD_BOT_CHARACTER_POSITION` - the
core's `CHAR_UPD_CHARACTER_POSITION` is async and drags the transport and cinematic columns
along, and a parked bot must be moved with one blocking write). RBAC 1009/1010/1011 → role
192, `sql/updates/auth/master/2026_09_25_03_auth.sql`.

**The helper found a real core/bot bug, fixed in the same patch.** `Player::TeleportTo` does
not apply a *near* (same-map) teleport itself: it records the destination and waits for the
client's `CMSG_MOVE_TELEPORT_ACK`, which is what moves the player and clears
`TeleportState::WaitingForTeleportAck` (`MovementHandler.cpp:426`). A socket-less bot never
sends that packet, so it stayed at the old spot **and** in a state that refuses every later
teleport - live, `Bot 'Everard' teleported to (-9448.5, 68.2, 56.3)` was logged while
`.bots position` still reported the old coordinates, and the next command answered
`The core refused to teleport 'Everard' to (-8833.07, 622.778) on map 0`. `BotMgr` now drives
the core's own `HandleMoveTeleportAck` with a synthetic packet - the trick the quest-accept
and party-invite paths use - for every bot with a pending ack on each world tick
(`BotMgr::Update` → `AcknowledgeTeleport`), and again immediately before a new teleport so a
second one in the same tick is not refused. The same defect class as the login visibility
flag (patch 0009) and the hearthstone's charge gate (patch 0051): *the client never says X*.

**Not covered: far teleports.** A cross-map teleport runs through
`WaitingForSuspendTokenResponse` → `WaitingForWorldPortAck` (`Player.cpp:1455`,
`MovementHandler.cpp:181/407`), i.e. two more client responses a bot cannot send. Nothing
needs one yet (the taxi/portal/transit modes of roadmap item 5 are the first consumer);
`.bots teleport` across maps would need those two synthetic responses as well.

Verified live (all four destination forms, the parked path and the save):

```
Bot 'Trailbot' teleported to (-9448.5, 68.2, 56.3) map 0     (game_tele 'Goldshire')
Bot 'Trailbot' teleported to (100.0, -200.0, 5.0) map 0      (the given coordinates)
Bot 'Trailbot' teleported to (-9610.0, -1032.0, 41.0) map 0  (the point of interest of quest 46)
Bot 'Trailbot' teleported to (-9352.0, -686.2, 67.1) map 0   (creature entry 40 (spawn 281514))
Bot 'Trailbot' is online at (81.0, -197.8, 5.0) map 0, orientation 3.03
Bot 'Varien' is parked; moved to (-9448.5, 68.2, 56.3) map 0 from game_tele 'Goldshire', which its next login will load
Bot 'Varien' is parked at (-9448.5, 68.2, 56.3) map 0, orientation 3.74
1 bot character row(s) saved; a DB read now shows the live state
```

Each `.bots position` reports the bot at (or walking from) the destination - the small drift
is the bot's own route resuming - the parked row is written and read back, the saved row holds
exactly the teleport destination, and the auth updater installed 1009/1010/1011 → role 192.
`RestartCount = 0`; the test bot's position was restored and the 5-bot pool is intact.

### Verification practice: the `characters` row is a *snapshot* (2026-09-25)

A DB read right after an in-game action can be **stale**: TrinityCore writes the character row at
specific points only, so the table shows the last save, not the live state. Reading it during a
test looks like "the change did nothing" and costs a debugging round (it did exactly that during
the travel-executor work: after a successful hearthstone teleport the row still held the old
position, and only the logout write showed the homebind).

| what writes the character row | where |
|---|---|
| **periodic save** — every `PlayerSaveInterval` (`worldserver.conf.dist:393`, 90000 ms = 90 s; the *first* interval is randomized to `[45 s, 135 s]` at login, `Player.cpp:18558`) | `Player::Update` → `SaveToDB()` (`Player.cpp:1035`) |
| **logout** — `WorldSession::LogoutPlayer(save)` → `_player->SaveToDB()` (`WorldSession.cpp:660`); a bot logout goes through it | the bot's `.bots logout` / a roster park |
| **`.saveall`** (`cs_misc.cpp:865`, `Console::Yes`, so usable from the worldserver console) → `ObjectAccessor::SaveAllPlayers()` → every online player's `SaveToDB()` | a cheap flush before reading the DB |
| **teleport — *not* immediate**: `Player::TeleportTo` only stores `m_teleport_dest` ("this will be used instead of the current location in `SaveToDB`", `Player.cpp:1321/1453`), so the *next* save writes the destination | a DB read right after a teleport shows the **old** position |
| quest/objective/item progress | queued into the character transaction and written by the next save, unless the code path saves its own table at action time (e.g. the quest-defect ledger's `INSERT … ON DUPLICATE KEY UPDATE`, which is immediate) |

So, when verifying a change: prefer **live evidence** over the DB — the `bots`-logger lines
(`travelling by hearthstone`, `used quest item`, `credited gameobject objective`, the `DiagStep`
distances), which are produced by the running process — and when the *persistent* state is what
matters, force a save first (`printf 'saveall\n' | timeout 5 script -qec "docker attach
wowmidnight-worldserver" /dev/null`, or log the bot out) and read the row after that.

Since patch 0053 both halves are one console line: `.bots save [<botname>]` flushes the row and
`.bots position <botname>` reads the live coordinates (falling back to the saved row, labelled,
for a parked bot) - see *The bot transport helper* above.

### Build / run / verify

```bash
cd /home/accoleon/wowmidnight

# verify the out-of-tree patch series still applies to the current checkout
local_sql_fixes/cpp/apply-patches.sh --check

# which branch the checkout is on, and branch/series/upstream drift
local_sql_fixes/cpp/work.sh status

# rebuild the local image with the framework (PCH change => effectively a full game build)
./build-trinitycore.sh

# recreate the servers so they pick up the new image + Bot.Enabled=1
docker compose up -d --force-recreate worldserver bnetserver

# quick C++ iteration (no image, no container recreate): incremental build in a
# long-lived builder container, then only the artifacts are copied into the
# running worldserver and it is restarted. See docs/build-tooling.md.
./dev-loop.sh --status            # builder container + artifact state
./dev-loop.sh                     # build the working tree, deploy, restart
./dev-loop.sh --watch             # ... and repeat on every source change
./dev-loop.sh --reset             # drop the builder container + its volumes

# watch the framework
docker logs -f wowmidnight-worldserver 2>&1 | grep -i bot
tail -f logs/worldserver/Server.log | grep -i bot

# DB checks
docker exec wowmidnight-db mysql -uroot -ptrinitycore -e \
  "SELECT id, username, bnet_account_id FROM auth.account;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT guid, account, name, race, class, level, online, createMode FROM characters;"

# rotation data (M4)
tools/rotation-compiler/import-rotations.sh --check

# persisted guide frontier of every bot (patch 0034)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT c.name, r.guide_key, r.step, r.goal FROM characters c
     JOIN character_bot_route r ON r.guid = c.guid;"

# Chromie Time (patch 0065) - the records the client ships, a bot's timeline, its row
printf 'chromietime list\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
printf 'bots chromietime <botname>\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1;"
# a wrong timeline id is rejected at load with "has non existing UiChromieTimeExpansionInfo
# id in value1" - the log to check when a world-data row does nothing
grep -i 'UiChromieTimeExpansionInfo' logs/worldserver/DBErrors.log

# bot roster + auto-login pool (patch 0035)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid
     ORDER BY r.guid;"
docker logs wowmidnight-worldserver 2>&1 | grep -E 'Bot pool|roster'

# park a bot / bring it back (the roster is the pool's desired state)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 0 WHERE guid = 14;"   # -> logged out
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 1 WHERE guid = 14;"   # -> logged in again

# autogearing data (Zygor gear advisor -> bot_gear*)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage

# quest-defect triage ledger (patch 0036) - the work list of quests the server
# cannot run for a bot; most recent/hottest defects first
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, reason, race, class, occurrences, last_seen, fixed
     FROM bot_problematic_quests ORDER BY fixed, occurrences DESC, last_seen DESC;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits
     FROM bot_problematic_quests WHERE fixed = 0 GROUP BY reason;"
# the error line of a first sighting is in Server.log (Appender.Server is the
# debug-level appender; Appender.Console stops at info)
grep -E "Quest defect|Known quest defect" logs/worldserver/Server.log
```

### Packaging: dev branch + out-of-tree C++ patch series (2026-09-24)

The framework is carried by a **patch series** that is *developed on a local
`bots` branch* and *published* into `patches/`. The shipped artifact is still the
series, because `trinitycore/` is a nested clone this repo ignores
(`.gitignore: /trinitycore/`) whose only remote is upstream — a branch there
cannot be pushed or backed up, while the series lives in *this* repo's history
and is what the Dockerfile applies.

- `trinitycore/` stays on `master` and clean; the framework is carried by the series
  `0001-Bots-server-side-player-bot-framework-initial-login-.patch` (the old `bots`
  branch commit `ef310a144b` exported with `git format-patch`), plus
  `0002-Scripts-Commands-Add-bots-login-logout-commands.patch` (the `.bots` GM commands)
  and `0003-Bots-remove-bot-sessions-through-the-world-update-lo.patch` (logout session
  cleanup), and `0004-Bots-accept-party-raid-invites-Bot.AcceptInvites.patch` (party/raid
  invites + `.bots invite`), and `0005-Bots-per-bot-game-accounts-bots-create-and-list.patch`
  (per-bot game accounts + `.bots create`/`list`), and
  `0006-Bots-per-bot-AI-loop-follow-group-leader.patch` (the `BotAI` follow-the-leader
  loop + `Bot.Follow.*`), and `0007-Bots-goal-framework-leveling-state-goal-party-raid-c.patch`
  (the `BotGoal` goal framework + `state goal` party/raid chat reply), and
  `0008-Bots-persist-bot-goals-in-the-characters-database.patch` (the
  `character_bot_goal` table, `BotMgr::LoadBotGoal`/`SetBotGoalByName`, `ParseBotGoal` and
  `.bots goal` + RBAC 1005), and
  `0010-Bots-DB-driven-Zygor-quest-routes-M2.patch` (the `BotGuideMgr` route loader +
  rewritten `BotQuestMgr` + `CHAR_SEL_BOT_GUIDE_MAP`/`CHAR_SEL_BOT_GUIDE_STEPS`), and
  `0013-Bots-class-ability-rotations-M4-Fury-first.patch` (the `BotRotationMgr` engine +
  `bot_rotation`/`bot_rotation_condition`/`bot_rotation_spec`/`character_bot_rotation`
  tables, the SBA compiler hooks, `.bots rotation` + RBAC 1006 and the `state rotation`
  chat reply), and
  `0014-Bots-pre-specialization-class-baseline-ability-rotat.patch` (the
  `BotRotationMgr::BASELINE_SPEC_BASE` baseline-spec selection below level 10 and the
  `baseline` display name), and
  `0015-Bots-use-quest-items-on-objectives-and-retry-unfinished-que.patch` (the
  `BotQuestMgr::DoUse`/`TryUseQuestItemOnObjective` quest-item use, the quest-item
  hazard-avoidance exemption, the `TURNIN_STEP_TIMEOUT_MS` rewrite and the
  `RewindToQuestObjectives`/`RewindToUnfinishedQuest` retry paths, plus the
  `BotRotationMgr` cast/channel guard and `BOT_QUEST_ITEM_RANGE`), and
  `0016-Bots-random-NameGen.db2-names-for-.bots-create.patch` (the
  `BotMgr::GenerateBotName` NameGen draw + the `.bots create random` option), and
  `0017-Bots-resolve-kill-step-quest-and-longer-objective-tim.patch` (kill/collect steps
  resolve their quest from the same `Order` group, plus a longer multi-target objective
  watchdog), and
  `0018-Bots-retry-incomplete-turn-in-after-10s.patch` (a pending turn-in rewinds after
  10 s instead of the full travel timeout), and
  `0019-Bots-make-quest-step-timeouts-configurable.patch` (`Bot.Questing.StepTimeout`,
  `KillTimeout`, `ObjectiveTimeout`, `TurnInTimeout`, `TurnInRetry`), and
  `0020-Bots-finish-multi-target-quest-item-objectives.patch`
  (`HasIncompleteQuestItemObjective`, a 250 yd quest-item search range and progress-based
  watchdog/retry resets, so 8 fires finish in one pass), and
  `0021-Bots-follow-Zygor-next-guide-chain.patch` (the `bot_guide_next` chain +
  `BotGuideMgr::GetNextRoute` + the `BotQuestMgr` route transition), and
  `0022-Bots-default-gates-for-rotation-steps-without-a-cond.patch` (the
  `BotRotationMgr::DefaultGatesPass` gates for steps that have no
  `bot_rotation_condition` row: no re-cast while the spell's own aura is up, and
  heals only below `DEFAULT_HEAL_HP_PCT`), and
  `0023-Bots-explain-why-a-quest-step-cannot-proceed-Bot.Que.patch`
  (`BotQuestMgr::DiagStep` + `Bot.Questing.Debug`: names the failing accept
  check, a kill target that is not a quest objective, the quest's objective
  total while killing, and turn-in/objective fallbacks), and
  `0024-Bots-let-a-distant-accept-travel-to-its-quest-giver.patch` (an `accept`
  gets the travel watchdog instead of `StepTimeout`, quest-NPC search range
  200 → 400 yd, and `MoveToResolved`/giver diagnostics that say what there is to
  walk to), and
  `0025-Bots-keep-the-step-diagnostic-throttle-key-stable.patch` (the diagnostic
  throttle key is now the stable reason; the changing travel distance is only a
  detail, so a travelling step logs once), and
  `0026-Bots-log-the-guide-step-cursor-Bot.Questing.Debug.patch` (logs every step
  entry — index/total, action, quest, npc, travel target — because a step that
  neither fails nor times out left no trace), and
  `0027-Bots-explain-skipped-quest-steps-and-hunt-item-objective.patch` (every
  remaining silent `DoAccept`/`DoTurnIn`/`DoHint`/`DoKill`/`DoUse` exit names itself,
  including a full `Player::CanTakeQuest` gate breakdown; a `collect` step with an
  uncollected ITEM objective resolves its drop source from
  `creature_loot_template` → `creature_template_difficulty.LootID` and hunts it, with
  corpse looting shared as `LootKilledTarget`), and
  `0028-Bots-credit-exploration-objectives-by-announcing-area-triggers.patch`
  (first cut of the AREATRIGGER handling: walk to the bound trigger and send the
  packet the client sends), and
  `0029-Bots-walk-to-a-distant-objective-creature-instead-of-chasing.patch` (beyond
  30 yd a target is approached with a point move, because `MoveChase`'s spline is
  dropped for long paths and the chase generator then never retries), and
  `0030-Bots-keep-the-hunted-drop-source-between-ticks.patch` (the hunt caches
  `State::AttackTarget` instead of re-scanning 250 yd of grids every tick), and
  `0031-Bots-credit-exploration-objectives-at-the-guide-point.patch` (replaces 0028's
  trigger walk — the bound rows are stale — with the core's own objective-credit
  sequence at the guide's exploration point, including
  `AreaExploredOrEventHappens` for a `QUEST_FLAGS_COMPLETION_AREA_TRIGGER` quest,
  keeping the announce path for a trigger at that point), and
  `0032-Bots-retry-an-approach-whose-spline-was-rejected.patch` (a rejected spline
  leaves the point generator installed but motionless, so the approach is re-issued
  when the target does not get closer), and
  `0033-Bots-seek-the-route-cursor-past-steps-the-bot-has-already-done.patch`
  (`SkipSatisfiedSteps` seeks the cursor past steps that can never do anything again,
  so a restart does not re-walk a finished route), and
  `0034-Bots-persist-the-guide-route-cursor-and-resume-it-on.patch` (the
  `character_bot_route` cursor — guide key + step + the goal it was recorded
  under — written by `BotMgr::SaveBotRoute` as the route advances (throttled, and
  immediately on a guide transition) and on logout via
  `BotQuestMgr::FlushRouteCursor`; `BotQuestMgr::ResumeRouteCursor` resumes it on
  login when the goal still matches, `BotGuideMgr::GetRouteByKey` resolves the
  stored key, and `.bots list` shows the frontier), and
  `0035-Bots-persist-the-bot-roster-and-auto-login-pool.patch` (the
  `character_bot_roster` roster + `BotPoolMgr`: adoption of the existing bots at
  startup, `Bot.AutoLogin.Min`/`Max` sizing and logins at startup, and the
  reconcile that relogs a lost bot, parks a disabled/online one and retries a
  login that never produced a player with a backoff; `.bots login`/`logout`
  enable/park the roster entry and `.bots list` prints the pool state), and
  `0036-Bots-record-quest-defects-in-a-triage-ledger.patch` (the
  `bot_problematic_quests` ledger: `BotMgr::LoadBotProblems`/`RecordQuestProblem`
  with the in-memory known set, the `PROBLEM_*` reason keys and the
  `ClassifyTakeQuestFailure` variant filter in `BotQuestMgr`, the
  `CHAR_SEL_BOT_PROBLEMS`/`CHAR_UPS_BOT_PROBLEM` statements and
  `Bot.Questing.LogProblems`), and
  `0037-Bots-don-t-re-apply-a-running-damage-over-time-aura-.patch` (the target-side
  half of `BotRotationMgr::DefaultGatesPass`: a step without a condition row whose
  spell keeps a periodic damage/leech aura is only re-applied within
  `DOT_REFRESH_WINDOW_MS` of that aura's expiry, so a DoT is not recast on every
  tick; `IsPeriodicDamageSpell` + `ShouldRefreshDot`), and
  `0038-Bots-let-a-rotation-step-require-the-victim-to-be-ca.patch`
  (`bot_rotation_condition.target_casting` + `BotRotationCondition::TargetCasting`,
  the `BotRotationMgr::IsCastingInterruptible` test that mirrors
  `Spell::EffectInterruptCast`, and the widened condition `SELECT`), and
  `0039-Scripts-Commands-read-and-close-the-quest-defect-led.patch`
  (`.bots problems [open|fixed] [<limit>]` / `fix <questId> <reason>`:
  `BotMgr::GetQuestProblems`/`MarkQuestProblemFixed`, the three ledger prepared
  statements, RBAC 1007 and its auth update).
  `0041-Bots-Zygor-driven-autogearing-runtime-BotGearMgr.patch` (the `BotGearMgr` runtime:
  `bot_gear*` loading, scoring and validation, the core's equip/swap sequence, the loot / 5 s /
  logout hooks, `.bots gear` + RBAC 1008), and
  `0042-Bots-learn-passive-rotation-steps-and-log-why-a-step.patch` (the rotation learns passive
  steps as proc providers and logs why a step was skipped - a follow-up to patch 0022), and
  `0043-Bots-bot-travel-time-estimates-walk-mount-hearth.patch` (roadmap item 5's first slice:
  `BotTravelMgr` / `sBotTravelMgr` with `EstimateTravelTime` pricing walk (mmaps path over
  `Player::GetSpeed(MOVE_RUN)`, great-circle fallback marked), mount (x1.6 at level 10, +2 s
  mount-up) and hearth (cast time + Zygor's 55 s + the walk from the homebind, gated on item
  6948, the 8690 cooldown, the maps and a 100 yd gain), the per-mode state/price/reason
  structs, `Bot.Travel.Estimates` and the single throttled step-entry hook
  `BotQuestMgr::LogTravelEstimate`), and
  `0044-Bots-log-a-rotation-skip-once-per-spell-instead-of-e.patch` (the rotation's
  skip diagnostics log one line per `(bot, spell)` instead of one per tick, reset on a
  level change and on logout), and
  `0045-Bots-a-bot-with-no-chosen-goal-quests-instead-of-idl.patch` (the derived goal
  default below max level is `Questing`, so a pool bot with no leader quests instead of
  standing still), and
  `0046-Bots-hunt-gameobject-loot-sources-for-item-objective.patch` (the gameobject
  half of the ITEM-objective hunt: `BotLootMgr::LootGameObject` clicking the core's own
  `GameObject::Use`, the shared `StoreLootView`, the `gameobject_loot_template` /
  `GameObjectTemplate` loot-id resolution and the creature-first ordering), and
  `0047-Bots-credit-GAMEOBJECT-and-TALKTO-objectives.patch`
  (`BotQuestMgr::CreditGameObjectObjective` — walk to the objective's gameobject, the
  goober/script path first, `Player::KillCreditGO` as the fallback — and
  `CreditTalkToObjective` with `Player::TalkedToCreature`, called from the
  `talk`/`target` step and from the objective steps; GAMEOBJECT leaves
  `DescribeUnhandledObjectives`), and
  `0048-Bots-stop-re-using-a-gameobject-the-core-refused-to-.patch`
  (`State::ObjectiveCreditStalled`, so a refused GAMEOBJECT/TALKTO credit is attempted
  once per step and logged once, instead of every action tick), and
  `0049-Bots-keep-a-route-on-the-map-the-bot-is-standing-on.patch` (the map a guide's
  content is on - `BotGuideRoute::MapId` from `AreaTable.ContinentID`, plus `_guideMaps`
  and `CHAR_SEL_BOT_GUIDE_MAPS` for every imported guide - and the map-aware
  `SelectRoute` chain walk, `ResumeRouteCursor` rejection and `GetNextRoute` cross-map
  guard), and
  `0050-Bots-name-a-target-whose-spawns-are-all-in-another-.patch` (the `target_phased`
  ledger key: `DescribePhasedSpawns` asks the world DB for a target's spawn phases and
  the kill / item-hunt / talk / gameobject exits record the ones no default-phase search
  can ever reach, roadmap item 10's investigation), and
  `0051-Bots-travel-executor-spend-the-hearthstone-when-it-.patch` (the executor:
  `BotTravelMgr::TryStartTravel` + `TravelEnabled`/`Bot.Travel.Enabled`, the charge-aware
  `IsReady` gate and the `recharging` note, the standstill requirement before the cast and the
  quest controller's casting hold around it), and
  `0052-Bots-accept-from-and-turn-in-to-a-gameobject-quest-s.patch` (the gameobject quest
  source: `BotGuideMgr::GetQuestStarterGameObject`/`GetQuestEnderGameObject` from
  `_goQuestRelations` and `GetGOQuestInvolvedRelationReverseBounds`,
  `BotQuestMgr::UseGameObjectQuestSource` walking to the source and driving
  `GameObject::Use` + the synthetic accept/choose-reward with the gameobject's guid, the
  creature-first fall-through in `DoAccept`/`DoTurnIn`, the shared file-local
  `SendQuestReward` and the `no_starter`/`no_ender` details that name a non-QUESTGIVER type),
  and
  `0053-Bots-a-transport-helper-.bots-teleport-position-save.patch` (the transport helper:
  `.bots teleport` in four destination forms + `.bots position` + `.bots save`,
  `BotMgr::GetBotLocation`/`TeleportBotTo`/`SaveBots`, `CHAR_SEL_CHARACTER_POSITION` /
  `CHAR_UPD_BOT_CHARACTER_POSITION`, RBAC 1009-1011, and
  `BotMgr::AcknowledgeTeleport` - the synthetic `CMSG_MOVE_TELEPORT_ACK` a socket-less bot
  never sends, without which a near teleport neither moves the bot nor clears
  `WaitingForTeleportAck`), and
  `0054-Bots-weapon-slot-rules-off-hand-abilities-and-quest-r.patch` (item 4's residual:
  `GetCandidateSlots`/`GetTargetSlot` delegating the slot rules to
  `Player::FindEquipSlot` (ranged/relic in the main hand, the addon's rogue/enhancement
  off-hand weapons, no one-hander beside a two-hander), `CanDualWield` mirroring
  `CanPlayerDualWield` with `CanTitanGrip` from 14, `EnsureOffHandAbility` granting the
  `CanDualWield`/`CanTitanGrip` flags a bot never learns, and
  `PickBestQuestRewardIndex` + the turn-in log line that pick the reward by score), and
  `0055-Bots-the-ledger-explains-a-CRITERIA_TREE-PROGRESS_BAR.patch` (the corrected
  `DescribeUnhandledObjectives` wording: a `CRITERIA_TREE` objective is credited by the core
  from its tree (`QuestObjectiveCriteriaMgr`) and a `PROGRESS_BAR` is the core's own aggregate,
  so the ledger names what did not complete rather than "no handler" — no bot-side credit path
  by design), and
  `0056-Bots-step-into-a-target-s-phase-instead-of-only-report.patch` (roadmap item 10's
  phasing follow-up: `BotQuestMgr::PhaseBotInto` + `State::AddedPhases` + the shared
  `GetPhasedSpawnInfo`, wired into the kill step, the item hunt, TALKTO, the GAMEOBJECT
  objective and the giver/ender searches, with the already-phased case treated as "not a phase
  defect" so the walk continues and no misleading `target_phased` row is written), and
  `0057-Bots-execute-a-flight-and-a-mount-when-they-beat-wal.patch` (the travel executor's
  remaining actionable modes: the compiled `|noway` marker (`bot_guide_step.no_walk` +
  `BotGuideStep::NoWalk`, the hop's destination being the next step's coordinate), the taxi
  (`BotTravelMgr` pricing over `TaxiPathGraph`/`PLAYER_FLIGHT_SPEED`/`TaxiPath.Cost`,
  `BotTravelMgr::BoardTaxi` learning the route's nodes and flying
  `Player::ActivateTaxiPathTo(nodes, nullptr, 0)`, and the controller's plan
  `BotQuestMgr::UpdateTravelPlan`), `BotTravelMgr::PickTravelMode` + the `no_travel_mode`
  ledger key, the mount (`EnsureMountAbility`'s level-tier riding and core-verified mount
  pick, `TryStartMount`), and the far-teleport completion in `BotMgr::AcknowledgeTeleport`
  via `WorldSession::HandleMoveWorldportAck`), and
  `0058-Bots-clear-a-travel-plan-wherever-the-cursor-moves.patch` (a travel plan belongs to the
  step that chose it, and three paths move the cursor without going through the step's own action
  - `Advance`, the two quest rewinds and the guide transition - so the reset became one helper
  `BotQuestMgr::ClearTravelPlan` called from all four; before this, a rewind could leave the bot
  walking or flying towards a node the new step no longer wanted), and
  `0060-Bots-a-portal-and-transit-travel-mode-and-travel-to-.patch` (roadmap item 5's last
  executable modes and their consumer: the portal index (world-DB `SPELLCASTER` gameobjects whose
  spell really teleports, `BotTravelMgr::LoadPortals`) and the transit index (`transports` + the
  core's own `TransportTemplate` paths, whose `TAXI_PATH_NODE_FLAG_STOP` nodes are the docks and
  whose `TransportPathLeg::Segments` carry the scheduled arrival/departure, `LoadTransit`), their
  prices (`PricePortal`/`PriceTransit`, the wait from the live transport's cycle timer, the ride
  from the scheduled arrivals) and their plans (`UpdatePortalPlan`/`UpdateTransitPlan` +
  `FinishTravelPlan`), the cross-map route travel (`BotGuideMgr::GetNextRouteRaw`,
  `BotTravelMgr::CanTravelTo`, `BotQuestMgr::UpdateRouteTravel`, `State::RouteTravelActive`, the
  `MAX_ROUTE_TRAVEL_ATTEMPTS` give-up and its `no_travel_mode` ledger row), and the sentinel fix
  that let map 0 (the Eastern Kingdoms) stop reading as "unresolved"
  (`BotGuideRoute::MAP_UNKNOWN`, `BotGuideMgr::FindZoneMapId` resolving through
  `DB2Manager::Zone2MapCoordinates`, 533 → 569 guides with a map)), and
  `0061-Bots-dismount-before-an-attack-a-mounted-player-cann.patch` (a mounted bot cannot attack:
  `Unit::Dismount()` before `Attack` at both attack sites - `BotQuestMgr::EngageObjectiveCreature`
  for a `kill` step and the item hunt, and the rotation's self-defence attack - because
  `Unit::Attack` returns false while `IsMounted()` and the mount executor keeps a questing bot
  mounted, plus the loot-store failure line naming its `InventoryResult` instead of claiming
  "no room" for every result), and
  `0062-Bots-sell-what-the-gear-advisor-does-not-wear-roadma.patch` (roadmap item 43: the sell
  decision is the gear advisor's verdict instead of a quality ceiling - `BotLootMgr::SellSurplus`
  keeps an item only when `BotGearMgr::Evaluate` calls it an upgrade or a `FutureUpgrade` (a
  type-level or `EQUIP_ERR_CANT_EQUIP_LEVEL_I` gate), never sells quest/key/protected/heirloom
  items, containers or zero-price items, does not scan worn equipment, and runs both under bag
  pressure and on a `Bot.AutoSell.Interval` sweep from `BotAI`; `Bot.AutoSell.MaxQuality` becomes
  the fallback for a bot the advisor cannot judge), and
  `0063-Bots-the-cross-map-taxi-the-map-change-a-client-trig.patch` (item 5's residual, the taxi
  half: the estimate prices an off-map hop (source node on the bot's map, destination node on the
  destination's map, a map-changing leg at `TAXI_MAP_CHANGE_SECONDS`, the landing walk marked
  `approx`), `BotQuestMgr::UpdateRouteTravel` acts on a picked taxi,
  `BotMgr::ContinueTaxiAtMapBoundary` performs the map-boundary step that only the client's
  `CMSG_MOVE_SPLINE_DONE` would trigger, the plan watchdog leaves a plan that is demonstrably under
  way alone, and the route travel waits for the landing before it resumes), and
  `0064-Bots-every-compiled-guide-is-a-selectable-route-band.patch` (the coverage check's follow-up:
  `bot_guide_map` is derived from the guides' own data - one candidate per levelling guide, faction
  from the steps, band from Zygor's label or the steps', `priority = min_level * 1000 + steps`, the
  starter rows in their own tier - and `BotGuideMgr` keeps those candidates light (key/band/faction
  only) and loads just the winner, so 622 candidates replace the 57 guides Zygor's `next=` chain used
  to reach; `SelectRoute` walks candidates in two map passes, then the chain, then anywhere).
  Patches are applied in lexical order.
- **Development happens on a local `bots` branch** in `trinitycore/`, managed by
  `local_sql_fixes/cpp/work.sh` (`start` seeds the branch from the series with one commit
  per patch, `status`, `rebase` for upstream, `publish` to re-export `patches/`, `finish`
  to return to `master`). `publish` preserves each number's file name and ignores the
  cosmetic `From <sha>` mail line, so a publish is a no-op unless code changed and the
  `patch 00NN` numbering used throughout these notes stays valid. The branch is disposable:
  everything published is reproducible from the series alone. Full workflow in
  `local_sql_fixes/cpp/README.md`.
- `docker/Dockerfile.trinitycore` copies the patch directory into the builder stage and
  `git apply`s each `*.patch` before cmake runs, so the host tree is never modified and a
  killed build cannot dirty it. `APPLY_LOCAL_PATCHES=0` (or `--no-patches`) builds vanilla
  upstream for comparison, and the Dockerfile's own application step is skipped
  automatically when the copied tree already carries the framework (the applied working
  tree, or the `bots` branch): `./build-trinitycore.sh --print-plan` reports which mode a
  build takes. The resulting `worldserver --version` is `<upstream-sha>+ ... (master
  branch)` from the series (the `+` marks the dirty tree) or `<branch-sha> ... (bots
  branch)` from the branch.
- `./build-trinitycore.sh` preflights the series (`apply-patches.sh --check`) before the
  long compile; `update-trinitycore.sh` does the same against `origin/master` **before**
  fast-forwarding, so an upstream conflict aborts with a rebase hint and leaves the current
  build intact. `update-trinitycore.sh` also reports how far the local `bots` branch is
  behind (`--rebase-bots` rebases it).
- For hands-on work: `apply-patches.sh --apply` puts the series in `trinitycore/` for
  editing, `--revert` removes it, `--check` verifies in a throwaway `git worktree`.
  `--apply` refuses when the framework sources are already present (committed branch or
  applied series) and `--revert` refuses to reverse-apply a committed branch, so the two
  workflows cannot silently double up. Adding a patch, rebasing a conflict and
  regenerating the series are documented in
  `local_sql_fixes/cpp/README.md`.

### Roadmap / next steps

Open work is tracked in [`ROADMAP.md`](ROADMAP.md) — a flat, priority-ordered list of the
**open** items with their full design. Every shipped item (its design, evidence and patch) is
in [`ROADMAP-done.md`](ROADMAP-done.md) under the **same item numbers**, so a reference such as
`roadmap item 5` resolves by number in one of the two files. The
*Status* table above and the feature sections in this file describe what is implemented.

### Notes / risks

- **PCH blast radius:** `WorldSession.h` is in the game PCH (`gamePCH.h`), so changing it
  forces a near-full rebuild of `game` + scripts. That is expected for this milestone but
  makes each core-header tweak expensive.
- **Packet noise is suppressed, not absent:** bot sessions never receive packets. Code that
  depends on a client acknowledgement (e.g. the `SMSG_CONNECT_TO`/`CMSG_RESUME_COMMS`
  handshake) is bypassed entirely; the login path used is the post-handshake
  `HandlePlayerLogin`.
- **Account name assumption:** ~~bots created with `withGameAccount=true` use game-account
  index 1 named `<bnetId>#1`~~ **Resolved (2026-09-23, patch 0005):** every bot now gets
  its own game account (`<bnetId>#1`, `#2`, …) under the shared `Bot.Test.Email`
  Battle.net account, so multiple bots can be online at once. `EnsureBotGameAccount`
  reuses the character's existing account (or an empty one) and creates a new account only
  when needed; `LoginBot`/`EnsureCharacter` resolve the real account name instead of
  assuming `#1`.
- **Bot persistence:** bot characters are ordinary saved characters, so they survive
  restarts; only the in-memory sessions are recreated on each `Bot.Enabled` startup.

---

## Repository layout

```
wowmidnight/
├── docker-compose.yml           # db + worldserver + bnetserver (image: trinitycore/trinitycore:local)
├── docker/
│   └── Dockerfile.trinitycore   # builds the server image from ./trinitycore (CircleCI-equivalent)
├── .dockerignore               # keeps the build context to ./trinitycore
├── build-trinitycore.sh         # compile ./trinitycore into the local Docker image
├── dev-loop.sh                  # fast C++ loop: incremental build + artifact deploy (docs/build-tooling.md)
├── stack.sh                     # per-slice stacks: worktree + reflinked DB + portless compose (docs/dev-stacks.md)
├── stacks/                      # per-slice state (gitignored except compose.slice.yml): trees, DB clones, logs
├── AGENTS.md                    # this file: auto-loaded project context (current state, architecture, config, commands)
├── ROADMAP.md                   # flat prioritised roadmap: open work + the current handoff
├── ROADMAP-done.md              # the shipped items (same numbers) with design + evidence
├── configs/                     # bnetserver.conf, worldserver.conf
├── data/                        # extracted dbc, maps, vmaps, cameras, gt, mmaps
├── initdb/01-create-databases.sh# mysql first-boot init (DBs + trinity user)
├── mysql/                       # MySQL data directory (persistent)
├── tdb/                         # TDB_full_{world,hotfixes}_1210.26091_*.sql
├── local_sql_fixes/             # local DB fixes (world/characters) + cpp/ (patch series + work.sh branch workflow)
├── tools/                       # guide-compiler + rotation-compiler + gear-compiler (local data import)
├── dev-tools/wowdb2/            # one maintained DB2/WDC5 reader + CLI (client-data queries; roadmap item 51)
├── .omp/tools/wow_db2.ts        # the same reader exposed to oh-my-pi as a custom tool
├── docs/                        # designs + guides (bot-questing-strategy, bot-autogearing, build-tooling, dev-stacks)
│   └── reference/               # vendored upstream reference material (gm-commands.md)
├── nokrebcore-findings.md       # reference mine: the NokrebCore Windows repack (portability verdicts)
├── voidspark-findings.md        # reference mine: Voidspark / Playerbot V2 (LFG + dungeon design, GPLv2)
├── stefalwow/                   # gitignored reference fork (source of the Chromie Time port)
├── Voidspark/                   # gitignored reference tree (a Playerbot V2 port)
├── client/                      # btrfs reflink (CoW) copy of the 12.x client
├── logs/                        # extraction logs + worldserver/, bnetserver/ appender logs
├── extract-client-data.sh       # 4-stage extraction pipeline
├── update-client.sh             # reflink ./client to the live (patched) game client
├── update-trinitycore.sh        # pull master source + rebuild local Docker image (self-update)
├── update-tdb.sh                # fetch latest TDB release + repoint compose
└── trinitycore/                 # TrinityCore master git clone
```

---

## What was done

### 1. Source + image
- `git clone --branch master --single-branch https://github.com/TrinityCore/TrinityCore.git trinitycore`
  - Original HEAD: `9fe7fe44df9943d3ea72f1e3f0cd877b16a10dae` (client 69814)
  - **2026-09-20** fast-forwarded to `1f70838eff72` (8 commits, incl. *"Core: Updated
    allowed build to 12.1.0.69875"*); image `trinitycore/trinitycore:master` rebuilt to
    the same commit, so binaries/SQL are in sync.
- **Note:** the wiki Docker page documents the **3.3.5** image (`authserver`, mysql:5.7).
  Master differs: `bnetserver` + 4 DBs (`auth`, `characters`, `world`, `hotfixes`),
  MySQL 8.0, and TDB base populated by the worldserver auto-updater.

### 1b. Local image build (no Docker Hub) — 2026-09-23
The stack previously ran the published `trinitycore/trinitycore:master` image. It now
builds the server image locally from `trinitycore/`:

- `docker/Dockerfile.trinitycore` is a two-stage build that reproduces what CircleCI's
  `pch` job does (`.circleci/config.yml`) and the packaging done by
  `contrib/Docker/Dockerfile`:
  - **builder stage:** `trinitycore/circle-ci:debian-13-builder`, then the exact cmake
    configuration from CI (`Release`, clean `-DWITH_WARNINGS*`, `-DUSE_COREPCH=1`,
    `-DUSE_SCRIPTPCH=1`, `-DTOOLS=1`, `-DSCRIPTS=static`, `-DSERVERS=1`, `-DNOJEM=0`,
    `-DCMAKE_INSTALL_PREFIX=bin/check_install`, `-DCMAKE_INSTALL_RPATH=$ORIGIN/../lib`),
    followed by `make -k -j$(nproc)` and `make install`. A persistent BuildKit
    `ccache` cache mount makes rebuilds fast.
  - **runtime stage:** `trinitycore/circle-ci:debian-13-runner`, copying
    `bin/check_install/{bin,lib}`, the `sql/` tree and `contrib/Docker/README.md` into
    the same locations as the upstream image (`/usr/local/bin`, `/usr/local/lib`,
    `/home/circleci/project/sql`).
- `./build-trinitycore.sh` drives it: verifies the source, builds with BuildKit, tags
  `trinitycore/trinitycore:local` **and** `trinitycore/trinitycore:<short-commit>`, then
  prints the baked-in `worldserver --version` revision.
- `docker-compose.yml` uses `image: trinitycore/trinitycore:local` for both servers and
  adds a matching `build:` stanza, so `docker compose build` / `up --build` builds from
  source if the image is absent.
- `.dockerignore` keeps the build context to `./trinitycore` (the client, DB, extracted
  data and logs are excluded). `.git` is *kept* so `cmake/genrev.cmake` stamps the real
  commit hash (the Dockerfile runs `git update-index --refresh` first so a fresh COPY is
  not misreported as a dirty tree).
- `extract-client-data.sh` and `update-trinitycore.sh` were repointed at the local image;
  `extract-client-data.sh` aborts with a hint to run `./build-trinitycore.sh` if it is
  missing.
- Result: image `trinitycore/trinitycore:local`, ~6.1 GB, `worldserver --version` =
  `TrinityCore rev. 6155a12ae8f4 ... (master branch) (Release, Static)`. Because the
  local source is ahead of the last Docker Hub build, the auto-updater applied
  `2026_09_23_00_auth.sql` and `2026_09_23_00_world.sql` on first start.

### 1c. Fast C++ iteration — `./dev-loop.sh` (2026-09-25)

The image build above is the release path: it copies the whole tree into the builder, so
`make` re-invokes the compiler for **every** translation unit (measured: 1589 CXX + 76 C
per build), which costs ~36 s even with a warm ccache, plus BuildKit export and a container
recreate. For iterating on C++ that is the wrong tool (see [`docs/build-tooling.md`](docs/build-tooling.md)
for the measurements), so `dev-loop.sh` keeps a long-lived builder container with a
persistent cmake build directory and ccache, builds only the changed translation units,
and deploys only the artifacts:

```bash
./dev-loop.sh --status      # builder container, cmake state, artifact
./dev-loop.sh               # build ./trinitycore, deploy, restart what changed
./dev-loop.sh --watch       # repeat on every source change
./dev-loop.sh --sql         # sql/updates only: copy into the container + restart
./dev-loop.sh --configure   # re-run cmake (implies --force)
./dev-loop.sh --reset       # remove the builder container + build/ccache volumes
```

Measured cycle for a one-file C++ change: **3 s build + ~1 s deploy (47 MB
`worldserver`) + 21 s worldserver restart ≈ 24 s**, against ~50 s (plus recreate) for an
image build of the same change. The source tree is mounted read-only and never modified.

Two rules the loop follows, because both failures happened once while building it:

* **RUNPATH** — a build-tree binary needs `$ORIGIN/../lib` or the container cannot find
  `libopenssl_ed25519.so` and the server exits 127 in a restart loop. The configure passes
  `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib`, every deploy is `ldd`-checked inside the container
  before the restart, and a bad deploy is rolled back from `build/deploy/<bin>.prev`.
* **Revision stamp** — cmake's `genrev.cmake` runs `git` in the source tree; from a root
  container over a host-owned bind mount git refuses (`detected dubious ownership`), the
  stamp silently becomes `unknown (Archived)` and `worldserver --version` stops
  identifying the build. The loop adds `/src` to git's `safe.directory` first.

The container may hold a dev binary after a cycle: `docker compose up -d --force-recreate
worldserver bnetserver` puts the image's binaries back.

### 1d. Per-slice stacks — `./stack.sh` (2026-09-26)

`./dev-loop.sh` is a **single-writer** tool: one builder container, one worldserver, one `characters`
DB. When two or more **independent** slices are in flight (three were on 2026-09-26), give each its own
stack instead of queueing on the shared ones. Full guide:
[`docs/dev-stacks.md`](docs/dev-stacks.md) — the commands below are the short version.

```bash
./stack.sh template                       # one-time (and on refresh): reflink-snapshot the live DB datadir
./stack.sh new slice-<task> --bots 2      # worktree + branch slice/<task> + reflinked DB + portless stack
./dev-loop.sh --stack slice-<task>        # build/deploy/restart THAT stack (~24 s per changed TU)
./stack.sh logs slice-<task>              # stacks/<task>/logs/worldserver/Server.log
printf 'bots list\n' | timeout 20 script -qec "docker attach wow-slice-<task>-worldserver" /dev/null
./stack.sh db slice-<task> "SELECT ..."   # the slice's own DB (a copy-on-write clone of the template)
./stack.sh bots slice-<task>              # online bots + route cursors
./stack.sh rm slice-<task>                # containers, datadir, worktree (branch kept until integrated)
./stack.sh live                           # the LIVE stack: ports, binary, drift vs the image
./work.sh integrate && ./work.sh promote   # serial integration, then re-stand the live stack
```

**Topology rule: the live stack (compose project `wowmidnight`) is the only one that publishes
ports.** It is what the game client connects to, and `./work.sh promote` rebuilds the image from the
series tip and re-stands it on a commit to the outer repo's `main`. A slice stack publishes
**nothing** — agents drive it through `docker exec` and the pty console — clones the live DB datadir
with `cp -a --reflink=always` (measured: **1 %** of 5.4 GiB actually written), shares `data/`,
`local_sql_fixes/` and `tdb/` **read-only**, and runs a small pool (`--bots 2`).

Integration is serial **by construction**: `work.sh integrate` replays every `slice/*` branch onto
`bots` in order (cherry-pick) and publishes the series once — parallel implementation, serial
integration. `work.sh promote --check` prints the drift between the image's binary and what the live
stack is actually running (a dev-loop artifact shows as `a50ae6262d95+`), which is the state that
item 45's residual risk recorded.

### 2. Databases (TDB 1210.26091)

- DB server: **MySQL 8.0** (`mysql:8.0`) rather than MariaDB, to match the client library
  in the TrinityCore image (`libmysqlclient24`).
- `initdb/01-create-databases.sh` creates the 4 schemas + `trinity@'%'` user and grants.
- Base schemas and content are **not** imported by hand. The worldserver's auto-updater
  (`Updates.EnableDatabases = 15`, `Updates.AutoSetup = 1`) populated everything:
  - `auth` ← `sql/base/auth_database.sql` (+ updates)
  - `characters` ← `sql/base/characters_database.sql` (+ updates)
  - `world` ← `TDB_full_world_1210.26091_2026_09_09.sql` (+ 11 updates)
  - `hotfixes` ← `TDB_full_hotfixes_1210.26091_2026_09_09.sql` (+ updates)
- TDB downloaded from GitHub release `TDB1210.26091` and extracted into `tdb/`.
- `SourceDirectory` in `worldserver.conf` set to `/home/circleci/project` so the updater
  finds the image's bundled `sql/` (the default build-time path no longer exists).

### 3. Client data extraction
The retail client lives in a Steam Proton prefix:
`.../compatdata/3138993175/pfx/drive_c/Program Files (x86)/World of Warcraft`
(client **12.1.0.69875** as of 2026-09-20, previously 69814; `Data/` ≈ 125 GB).
The extraction client is a writable btrfs reflink copy at `./client`, refreshed with
`./update-client.sh` (see *Client patch updates* below).

`extract-client-data.sh` runs the image's tools:
1. `mapextractor -i /wowclient -o /trinity/data -e 15` → `dbc/`, `maps/`, `cameras/`, `gt/`
2. `vmap4extractor -d /wowclient -p wow` → `Buildings/`
3. `vmap4assembler /trinity/data/Buildings /trinity/data/vmaps`
4. `mmaps_generator --input /trinity/data --output /trinity/data --threads $(nproc)`

### 4. Stack
`docker compose up -d` starts `db` → `worldserver` → `bnetserver`. Configs are bind-mounted
at `/configs`, extracted data at `/trinity/data`. `worldserver.conf`:
- `DataDir = "/trinity/data"`
- DB host = `db` (compose network)
- `mmap.enablePathFinding = 1` (pathfinding active)
- `Console.Enable = 1` with `stdin_open`/`tty` for the in-game command console

Test account: `bnetaccount create test@test test` then `account set gmlevel 1#1 3 -1`.

### 5. Logging & performance tuning (2026-09-18)
- **Log noise:** `Logger.sql.sql` no longer duplicates TDB content-validation errors to
  stdout (`Logger.sql.sql=5,DBErrors`). `docker logs` dropped from ~356k lines / 37 MB to
  ~0.9k lines. Appenders write to `/logs` (`logs/worldserver`, `logs/bnetserver` on the
  host) with `DBErrors.log` capped at 10 MB (auto-rotates). All services have
  `json-file` log caps (`max-size: 10m`, `max-file: 3`).
- **Performance:** `MapUpdate.Threads = 4`, DB worker threads 2/4/4/2, and MySQL tuned
  (`innodb-buffer-pool-size=4G`, `innodb-flush-log-at-trx-commit=2`,
  `innodb-log-file-size=1G`, `max-connections=300`, `skip-name-resolve`,
  `performance-schema=OFF`).
- **Playability:** `MinPetitionSigns = 0` (instant guild creation).

### 6. Client build 69875 + CoW refresh (2026-09-20)
The Steam/Proton client under `compatdata/3138993175` was patched `12.1.0.69814` →
`12.1.0.69875`. `./update-client.sh` was added to re-point the extraction client without
duplicating the 125 GB store:
- Reflinks `Data/` wholesale (`cp -a --reflink=always`), replaces `.build.info`, reflinks
  `_retail_/Wow.exe` (75,754,192 bytes), its required `_retail_/wow_loader.dll` and the
  root launcher/db files.
- Verified: `btrfs filesystem du -s client/Data` → **Exclusive 0.00 B / Set shared
  123.93 GiB**, and `filefrag` reports the data extents `shared`. Refresh takes < 1 s.
- Smoke-tested with `mapextractor -e 4` against the new copy: *"Detected client build:
  69875"*, 27 cameras extracted.
- Server side: `./update-trinitycore.sh` advanced source+image to `1f70838eff72`, then
  `docker compose up -d` auto-applied `2026_09_19_00_auth.sql` (adds build `69875` to
  `build_info`/`build_auth_key`, sets `realmlist.gamebuild = 69875`) plus the five
  `2026_09_20_*` world updates. Confirmed in DB: `realmlist.gamebuild = 69875`.
- `./extract-client-data.sh` was restarted against the 69875 copy to regenerate
  `dbc/maps/vmaps` and the mmaps (worldserver stopped during regeneration to avoid
  reading mmaps mid-write). The script now `rm -rf`s `data/Buildings`, `data/vmaps` and
  `data/mmaps` before the corresponding stage, so re-extraction over an existing `data/`
  no longer trips the extractors' *"output directory seems to be polluted"* guard.

---

## Issues encountered & resolutions

### 1. CASC storage failed to open on a read-only bind mount (major)
**Symptom:** `mapextractor` printed
`Error opening casc storage '/wowclient/Data': FILE_NOT_FOUND` / `No locales detected`,
even though the client was complete and readable.

**Diagnosis:** ran the extractor under `strace` inside a throwaway container. The real
failure was:
```
openat(AT_FDCWD, "/wowclient/.build.info", O_RDWR) = -1 EROFS (Read-only file system)
```
CascLib opens `.build.info` with `O_RDWR` while probing for the build file. On a
`:ro` bind mount even opening an existing file for read-write returns `EROFS`, so CascLib
never finds the build file and reports `FILE_NOT_FOUND`.

**Fix:** use a **writable btrfs reflink (CoW) copy** of the client instead of a read-only
mount. `cp -a --reflink=auto <client>/.build.info <client>/Data client/` finished in
~0.24 s for 125 GB because the blocks are shared; `df` confirms no real space consumed.
The original Proton client is left untouched.

### 2. Official Docker wiki is only for 3.3.5
The published compose example uses `authserver`, `mysql:5.7` and mounts configs to
`/home/circleci/project/bin/check_install/etc`, none of which apply to master. Adapted to
`bnetserver`, MySQL 8.0, config at `/configs` passed via `-c`, data at `/trinity/data`.

### 3. Auto-updater prompt
`DBUpdater::Create` asks on stdin before creating a database. Because the init script
pre-creates the four schemas, the prompt is never reached; population runs non-interactively.

### 4. Client 12.1.0.69875 hung at startup via Burralis launcher (stale `wow_loader.dll`) (2026-09-20)
**Symptom:** the Burralis launcher (`Burralis Game Launcher.exe`, a non-Steam shortcut run
through Proton, prefix `compatdata/3631701727`) printed `Starting WoW client...` /
`Refreshing client data...` and then hung at `Waiting for game process...` (and, from the
UI, `Waiting for client initialization...`). `Wow.exe` was running but wrote no
`Logs/*.log`, opened no `Data/` files and made no network connections.

**Root cause:** `Wow.exe` statically imports `Wow_loader.dll` — the two are a matched
pair from the same client build. The 2026-09-20 `update-client.sh` refresh reflinked the
new `Wow.exe` (build 69875) but not `wow_loader.dll`, leaving the Sep 12 (69814-era)
loader in `./client/_retail_/`. The mismatched pair makes the client hang before it even
initialises logging, so the launcher's loader/injection handshake never completes.

**Fix:** reflink the live prefix's matching `wow_loader.dll`
(`compatdata/3138993175/.../World of Warcraft/_retail_/wow_loader.dll`, 41,009,360 bytes)
into `./client/_retail_/`, and teach `update-client.sh` to always reflink it alongside
`Wow.exe`. After the fix the launcher reached `[Version URL 1] Patching...` …
`Done :) You can login now.` and the client wrote fresh `Logs/` and loaded.

### 5. Remapped Midnight ports + Enter-World hang on `SMSG_CONNECT_TO` (2026-09-21)
**Context:** The Midnight stack had to run at the same time as a separate AzerothCore
WotLK stack (`/home/accoleon/WoWWrath/azerothcore-wotlk`) that already owned host ports
`3306`, `8081` and `8085`. Midnight's ports were remapped on the **host side** of
`docker-compose.yml` to `3307`/`8181`/`8185`, and `auth.realmlist.port` was set to `8185`.

**Symptom:** login and character-select worked, but clicking **Enter World** hung at ~70%
loading and the character never entered the world. `account.online` stayed `1` with no
`characters.online` row and no player in `account onlinelist`; the worldserver stayed idle
(~0.4% CPU) and logged nothing after the character-list opcodes.

**Root cause:** On Enter World, `WorldSession::SendConnectToInstance`
(`src/server/game/Handlers/CharacterHandler.cpp`) sends the client a `SMSG_CONNECT_TO`
telling it to reconnect to **`auth.realmlist.address` + `WorldServerPort`**. The client
obeyed and connected to `192.168.1.120:8085` — which after the remap was the *AzerothCore*
worldserver, not TrinityCore — so it hung waiting for a world session that never came. The
character-list connection had already used the realmlist port (8185), which is why only the
post-char-select step failed. The earlier `LoginREST` remap was the same class of bug: the
port the server **advertises/redirects to** must equal the port **published on the host**.

**Fix:** make each advertised port equal its published host port:
- `configs/worldserver.conf`: `WorldServerPort = 8185` (was `8085`) + compose `8185:8185`
- `configs/bnetserver.conf`: `LoginREST.Port = 8181` (was `8081`) + compose `8181:8181`
- `auth.realmlist.port = 8185` (was `8085`); container-internal `3306` stays via compose DNS `db:3306`

Verified: Midnight client enters world; AzerothCore client unaffected.

---

## Remaining work / next steps

All primary goals are complete, including the 2026-09-20 client 12.1.0.69875 refresh and
data re-extraction. Remaining items are polish/hardening:

1. ~~Known minor gap — dev-flagged maps have no mmaps.~~ **Resolved / misdiagnosed
   (2026-09-18).** Every `.mmap` in this build is a 40-byte `MmapNavMeshHeader`
   (`sizeof == 40`); that is the *normal* header size and is **not** an indicator of a
   tile-less map — the actual tiles are the separate `MMMM_XX_YY.mmtile` files.
   Re-verified against the live data:
   - Map **2175** has `2175.mmap` (`maxTiles=1202`) + **329** valid `.mmtile` files.
   - Map **609** has `0609.mmap` (`maxTiles=53`) + **42** valid `.mmtile` files.
   - All **27,856** `.mmtile` files pass a header (magic `PAMM`, v16, dt v7) and
     declared-size-vs-file-size check — zero corrupt tiles.
   - Cross-checking every creature/gameobject spawn position against the mmap tile
     index shows **100% coverage** of occupied tiles on 2175 and 609 (and on every
     map that has its own extracted terrain).
   - The maps that *do* lack mmaps (e.g. 749, 747, 623, 2524, 594, 622, 2261, 584,
     2671, 1353, 1354, 1371 …) have **empty `.tilelist` files** (or no `maps/*.map`
     at all): the extractor produced no terrain, so there is nothing for
     `mmaps_generator` to build. `--skipJunkMaps 0` would not change this, and these
     are phased/child/battleground maps handled via the parent-terrain path.
   - Regenerating the named maps (`mmaps_generator 2175 …`, `… 609 …`) added no new
     tiles, confirming the originals were already complete. Their `.mmap` headers were
     rewritten with identical, valid params.

   Net result: **the mmaps were already complete; the previous note was incorrect.**
   The `Could not load MMAP` debug lines that may appear for individual empty ocean
   tiles are expected TrinityCore behaviour and are not actionable.
2. **Client setup:** done via the Burralis launcher. bnetserver advertises
   `192.168.1.120`; the realmlist row is also `192.168.1.120`. Change both to the
   public/LAN IP if the client runs on another machine.
3. Optional hardening: replace the default `trinity`/`trinity` DB password and the
   bnetserver self-signed cert (`/usr/local/bin/bnetserver.{cert,key}.pem` in the image).

---

## Useful commands

```bash
cd /home/accoleon/wowmidnight

# status / logs
docker compose ps
docker logs -f wowmidnight-worldserver            # console/startup (SQL validation noise removed)
tail -f logs/worldserver/Server.log              # info log
tail -f logs/worldserver/DBErrors.log            # DB content warnings (capped 10 MB)
tail -f logs/bnetserver/Bnet.log
tail -f logs/extraction.log

# restart a service
docker compose restart worldserver

# fast C++ / SQL iteration (incremental build + artifact deploy; docs/build-tooling.md)
./dev-loop.sh --status
./dev-loop.sh --watch

# worldserver console (container has tty enabled; pipe needs a pty)
printf 'help\n' | timeout 10 script -qec "docker attach wowmidnight-worldserver" /dev/null

# DB shell
docker exec -it wowmidnight-db mysql -uroot -ptrinitycore auth

# full down / up
docker compose down
docker compose up -d
```

---

### GM / console command reference

- Upstream list: <https://trinitycore.info/how-to/gm-commands> ·
  source: <https://github.com/TrinityCore/tc-wiki/blob/main/how-to/gm-commands.md>
- **Local copy:** [`docs/reference/gm-commands.md`](docs/reference/gm-commands.md)
  (fetched 2026-09-24 from `TrinityCore/tc-wiki` @ `9bc42dab`; the file carries the
  provenance header and an unmodified table below it).

Why it matters here: verification on this stack is done **without a game client**, so
every check that a console-capable command can perform is cheaper than logging the
Burralis client in. The wiki list does not say who may call a command — the
`Console::Yes`/`Console::No` flag in `trinitycore/src/server/scripts/Commands/*.cpp`
(plus the caller's RBAC permission) does. Console-capable commands run from this host
with:

```bash
printf 'server info\n' | timeout 5 script -qec "docker attach wowmidnight-worldserver" /dev/null
```

`script -qec` supplies the pty the TrinityCore console needs; without it the attach
consumes stdin and the command is never read (and the per-command `timeout` matters:
the attach does not detach on EOF, it just blocks). Commands that need a *selected*
target/player or a live client session (`.gm on`, `.tele` on self, target-based
`.character` subcommands) cannot be driven this way; `.character <name> ...` forms that
name their target can. This stack's `.bots login|logout|create|list|goal|rotation` are
console-capable, `.bots invite` is not (needs an invoking player in a group). For
anything the console cannot express on a **bot**, use the bot's synthetic-packet path
(`BotMgr`/`BotQuestMgr` already drive quest accept/turn-in and loot that way) — bots
never receive packets, so a GM command cannot act *as* a bot.

Two syntax traps the vendored table hides, both of which cost a round here:

* **`.lookup item <text>` looks up by *name*, not by id** (`$itemname`, and a partial — even
  multi-word — name matches: `.lookup item Chasm Ooze` → `58204 - Chasm Ooze`). Handed an id it
  simply answers `No items found`, which reads exactly like "the item does not exist"; the id
  form is **`.lookup item id <id>`** (`58204 - Chasm Ooze`). The wiki table lists the name form
  and `.lookup spell id` but not the item one, although the code has it. Used correctly it is the
  cheap oracle for "does the *server* know this item" — it is what settled quest 26347's blocked
  loot as a full bag rather than a missing item template.
* the per-command `timeout` is load-bearing and the attach does not detach on EOF, so several
  commands in one pipe are fine but a command that waits for input will eat the rest.

## Self-updating

Helper scripts cover the independent update streams. All are idempotent and safe to
re-run; none of them touch `data/`. `./build-trinitycore.sh` compiles the server image,
`./update-trinitycore.sh` orchestrates source-update + rebuild, `./update-tdb.sh` handles
TDB content releases, and `./update-client.sh` covers the game client itself.

### 1. TrinityCore code + image — `./update-trinitycore.sh`

```bash
./update-trinitycore.sh              # git pull source + rebuild local image, report only
./update-trinitycore.sh --restart    # ...then `docker compose up -d`
./update-trinitycore.sh --skip-build # only fetch source, don't rebuild
```

It delegates compilation to `./build-trinitycore.sh`, which uses
`docker/Dockerfile.trinitycore` (the CircleCI-equivalent two-stage build). See
*What was done → 1b* for the build details.

What `update-trinitycore.sh` does:
1. `git fetch` + fast-forward `trinitycore/` to `origin/master` (aborts on local changes).
2. Runs `./build-trinitycore.sh --tag trinitycore/trinitycore:local` to compile the
   updated tree into a fresh image (BuildKit + ccache make rebuilds fast).
3. Prints the source HEAD and the image's baked-in commit (`worldserver --version`);
   with a local build these match by construction (no more Docker Hub lag).
4. Reads the TDB filenames expected by the image out of the worldserver binary and
   checks they exist under `tdb/`.
5. With `--restart`, recreates the two server containers
   (`docker compose up -d --force-recreate worldserver bnetserver`) so they pick up the
   new image and the worldserver auto-updater applies the new `sql/updates/*` queries
   (auth/characters/world/hotfixes). The force-recreate matters because Compose only
   tracks the image *tag*, not its digest, so a plain `up` would leave the old container
   running after a rebuild.

### 1b. Compile the server image — `./build-trinitycore.sh`

```bash
./build-trinitycore.sh                       # Release, all cores, ccache on
./build-trinitycore.sh -j 16                # limit parallel jobs
./build-trinitycore.sh --build-type Debug   # debug build
./build-trinitycore.sh --no-cache            # ignore Docker layer cache
./build-trinitycore.sh --tag my/tc:test     # custom tag
```

Builds `docker/Dockerfile.trinitycore` against the current `trinitycore/` working tree
and tags both `trinitycore/trinitycore:local` and `trinitycore/trinitycore:<short-commit>`.
Because `docker-compose.yml` also declares a `build:` stanza, `docker compose build` and
`docker compose up --build` are equivalent ways to (re)build the image.

### 2. TDB content release — `./update-tdb.sh`

```bash
./update-tdb.sh              # download latest matching TDB, extract, update compose
./update-tdb.sh --reset-db   # ...then wipe ./mysql and auto-populate (DESTRUCTIVE)
```

What it does:
1. Reads the expected `TDB_full_world_*.sql` / `TDB_full_hotfixes_*.sql` names from the
   image binary and derives the branch prefix (currently `1210` = 12.1.x Midnight).
2. Queries the GitHub releases API for the newest `TDB<prefix>.*` tag and downloads its
   `.7z` into `tdb/` (skipped if already present).
3. Extracts with `7z` and edits the two bind mounts in `docker-compose.yml` to the new
   filenames (backup written to `docker-compose.yml.bak`).
4. `--reset-db` prompts for confirmation, stops the stack, moves `mysql/` to
   `mysql.bak.<timestamp>`, and starts it again so the empty DBs are auto-populated
   from the new baseline.

**Important:** the full TDB is only imported when a database is *empty*. A running
server receives new content through the image's incremental `sql/updates` (step 1), so you
normally only use `update-tdb.sh` when standing up a fresh world or deliberately resetting.

### Client patch updates

A retail client patch changes `dbc/maps/vmaps`; regenerate them (and the mmaps) afterwards.
The client lives in a Steam Proton prefix (app id `3138993175`,
`"World of Warcraft: Battle.net"`); the extractors read `./client`, a **writable** btrfs
reflink copy of it (required because CascLib opens `.build.info` `O_RDWR` and the tools
must not touch the live game install).

```bash
./update-client.sh --check          # show live vs ./client build, change nothing
./update-client.sh --test           # reflink Data/ + Wow.exe, then smoke-test CASC
./extract-client-data.sh            # re-extract dbc/maps/vmaps + regenerate mmaps
```

`update-client.sh` reflinks (`cp -a --reflink=always`) the whole `Data/` store from the
prefix into `./client/Data`, plus `.build.info`, `_retail_/Wow.exe`, its required
`_retail_/wow_loader.dll` (they must match; see *Issues* #4) and the root launcher/db
files. Because it is copy-on-write, all unchanged 125 GB stays physically
shared with the live client — only metadata and changed blocks are new. Local launcher
customisations under `_retail_/` (e.g. `Burralis Game Launcher.exe`, `login.txt`) are
left untouched. The script prints `btrfs filesystem du` and a `filefrag` sample so the
shared-extent behaviour is visible.

---

## Local SQL fixes (`local_sql_fixes/`)

Content gaps in TDB that are not covered by TrinityCore's `sql/updates` (e.g. missing
quest-giver relations) are patched with local SQL files. These are applied
automatically by the worldserver's built-in DB updater — no manual import.

### Mechanism

The updater reads `updates_include` from each database, which already contains:

```
$/sql/custom/world        RELEASED
$/sql/custom/characters   RELEASED
```

`$` expands to `SourceDirectory` (`/home/circleci/project`), so the updater scans
`/home/circleci/project/sql/custom/{world,characters}`. `docker-compose.yml` bind-mounts
the repo's matching subdirectories onto those paths:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
```

On every worldserver start the updater scans each directory recursively, compares each
file name + content hash against the matching `updates` table, and applies new/changed
files. Because the hash is checked, **editing a file re-applies it** on the next restart.
All local fixes are written to be idempotent.

### Adding a fix

1. Drop `YYYY_MM_DD_NN_world.sql` (or `..._characters.sql`) in the matching
   `local_sql_fixes/<db>/` directory (idempotent SQL: `DELETE`+`INSERT`,
   `ON DUPLICATE KEY UPDATE`, or `INSERT ... WHERE NOT EXISTS`).
2. Apply it:

   ```bash
   docker compose up -d          # recreates worldserver if a mount changed
   docker logs wowmidnight-worldserver 2>&1 | grep -i "Applying update"
   ```

3. To force re-application, edit the file, or delete its row from
   `world.updates`/`characters.updates` and restart.

Full details in `local_sql_fixes/README.md`.

### Current fixes

| File | Purpose |
|---|---|
| `2026_09_18_00_world_a_paladins_service.sql` | Restores Exile's Reach quest **A Paladin's Service** (58923), which TDB shipped without any NPC wiring: Private Cole (156801) quest-giver relation, Yorah (162998) turn-in relation, `UNIT_NPC_FLAG_QUESTGIVER` on both, paladin class restriction, and a spawn for Yorah (she had none). Verified working in game. |
| `2026_09_18_01_world_who_lurks_in_the_pit.sql` | Restores Exile's Reach quest **Who Lurks in the Pit** (55639): Alaria (156803) quest-giver relation, Lady Jaina Proudmoore (156807)/Captain Garrick (245394) turn-in relations + quest-giver flags, prerequisite Westward Bound (55965) via `quest_template_addon`, and marks the unimplemented scripted "Ride Ralia" objective (393740) optional so the quest can complete. Alaria now offers the quest in game (verified). |
| `2026_09_18_02_world_pit_ambience_scene.sql` | Disables the broken Exile's Reach pit area aura (spell `312605`, "Ambience (DNT)", effect *Apply Aura: Play Scene (2380)*). TrinityCore replays the scene on every login and has no script to finish it, leaving characters stuck in a non-interactive scene. Removes the `spell_area` row for area 10527. Verified: Amelia can move normally on login. |
| `2026_09_18_00_characters_pit_ambience_scene.sql` | Companion fix: removes the already-applied `312605` play-scene aura from `character_aura` so offline characters are not stuck on their next login. Verified working in game. |
| `2026_09_21_00_world_ring_of_valor_removed.sql` | Removes stale **The Ring of Valor** data from TDB that the 12.x client no longer ships: `battleground_template` ID 11 and `battleground_scripts` map 618 (`arena_ring_of_valor`). Silences the startup errors *"Battleground ID 11 could not be found in BattlemasterList.dbc"* and *"LoadBattlegroundScriptTemplate: bad mapid 618"*. (The C++ `RegisterBattlegroundMapScript(..., 618)` still logs *"Invalid BattlegroundMapScript for 618"* — that one is upstream and not DB-fixable.) |
| `2026_09_18_04_world_pit_scene_trigger_revert.sql` | Reverts the temporary `SmartQuest` trigger for 55639 after investigation. **Scene 2380 is the client scene package "NPE 9 - Hrun's Tomb Escape - (STM)"**, an escape sequence whose client script blocks on `WaitForTrigger("...")` / calls `scene:TriggerServerEvent("Teleport")`. TrinityCore only implements `SMSG_PLAY_SCENE`/`SMSG_CANCEL_SCENE` (no server→client scene trigger), so that scene can never finish — it is what produced the original stuck cinematic. Clears `quest_template_addon.ScriptName` and the `smart_scripts` row. |
| `2026_09_25_00_characters_bot_rotation.sql` | Schema + hand-authored data for the M4 class ability rotation: `bot_rotation` (compiled SBA spell priority list), `bot_rotation_condition` (hand-authored gates, Fury first), `bot_rotation_spec` (class default per class: warrior → Fury 72, mage → Frost 64, ...) and `character_bot_rotation` (per-bot override). The spell list itself is imported locally by `tools/rotation-compiler/import-rotations.sh` and is not committed. |
| `2026_09_25_01_characters_bot_rotation_baseline.sql` | Hand-authored condition layer for the pre-specialization class baseline rotation (patch 0014): gates the baseline self-buffs so they are applied once, out of combat (`Power Word: Fortitude`, `Lightning Shield`, `Arcane Intellect`, `Mark of the Wild`), and forces `Charge`'s enemy target. Baseline spell lists live in `bot_rotation` under spec ids `100000 + class`. |
|`2026_09_25_02_characters_bot_guide_next.sql`|Schema for the Zygor guide chain (patch 0021): `bot_guide_next (source, guide, next_guide)`. The 107 links are compiled locally from the `RegisterGuide` `next=` metadata and imported by `tools/guide-compiler/import-routes.sh --compile`; this schema is the only committed part.|
|`2026_09_25_03_characters_bot_gear.sql`|Autogearing schema + the two hand-authored mapping tables: `bot_gear_ruleset` / `bot_gear_stat_weight` / `bot_gear_itemtype_weight` (compiled locally by `tools/gear-compiler/import-gear.sh`), `bot_gear_stat_map` (Zygor stat key → `ITEM_MOD_*` / armour / DPS / socket) and `bot_gear_itemtype_map` (Zygor item key → `ItemClass`/`ItemSubClass`/`InventoryType`).|
|`2026_09_26_00_world_chromie_time.sql`|Chromie Time world data (patch 0065) reviewed per row: 19 `CONDITION_CHROMIE_TIME` (61) terrain-swap conditions (an era's terrain is hidden in the timelines that must not show it), Chromie's gossip menu 25426 options with their state conditions, and the `npc_chromie_timewalking` script binding on creature 167032.|

**Note on the pit scene:** the `2026_09_18_02/00` fixes delete the `spell_area` row for spell `312605` (area 10527). That area aura was the root cause of the login-stuck scene, because `SPELL_AURA_PLAY_SCENE` re-fires on every aura apply. Investigation (2026-09-18) showed the aura was playing scene `2380`, the **Hrun's Tomb Escape** scene, which is client-scripted with `WaitForTrigger` and cannot complete under TrinityCore. Do **not** re-add the aura or a `SMART_ACTION_SCENE_PLAY(2380)` trigger. If the escape visual is wanted later it needs a dedicated TC `SceneScript` plus a new server→client scene-trigger packet, or a non-scene DB implementation (teleport + objective credit).

### C++ / script fixes (only if SQL cannot express it)

DB fixes (including SmartAI rows) are still preferred: they are applied automatically by
the worldserver updater with no rebuild. Since 2026-09-23 the server image is compiled
locally (`./build-trinitycore.sh`), so custom C++ no longer requires a rebuilt upstream
image. Local C++ is shipped as an **out-of-tree patch series**:

```
local_sql_fixes/cpp/
├── patches/
│   └── 0001-*.patch     # git format-patch output, applied in lexical order
├── apply-patches.sh     # --check / --apply / --revert / --list
└── README.md            # authoring + rebase workflow
```

`docker/Dockerfile.trinitycore` copies `patches/` into the builder and `git apply`s it
before cmake, so `trinitycore/` is never modified on the host and stays fast-forwardable.
`build-trinitycore.sh` and `update-trinitycore.sh` preflight the series
(`apply-patches.sh --check`) before a long compile; the update script checks it against
`origin/master` **before** fast-forwarding and aborts with a rebase hint if upstream
changed the same lines. Pass `--no-patches` to build vanilla upstream. Keep patches small
and isolated to minimise rebases, and regenerate the series after a conflict (see
`local_sql_fixes/cpp/README.md`).
**For the pit escape scene this would also require a new server→client scene-trigger
packet, which TrinityCore currently lacks, so it is not a small change.**

---

## Verified results

```
worldserver: World initialized ... worldserver-daemon ready...
             >> Auth database is up-to-date!   >> Character database is up-to-date!
             >> Applied 11 queries (world)      >> Hotfixes database is up-to-date!
bnetserver:  Added realm "Trinity" at 192.168.1.120 (port 8185).
             GET http://127.0.0.1:8181/bnetserver/login/ -> HTTP 200
auth:        build_info=410, build_auth_key=1117, realmlist=1
accounts:    battlenet_accounts: TEST@TEST (id 1) -> account 1#1 -> account_access level 3
mmaps:       Finished. MMAPS were built in 49 Minutes 31 Seconds. (17 GB, 27,856 .mmtile)
mmaps check: 2026-09-18: 27,856/27,856 .mmtile valid (PAMM v16/dt v7, size field == file size);
             0 buildable maps missing .mmap; all creature/GO spawn tiles covered on
             2175 & 609. Re-ran generator for 2175, 609, 2671, 1353, 1354, 1371 -> no new tiles.
live:        New low-level characters created and played via Burralis launcher.
quests:      2026-09-18: "A Paladin's Service" (58923) now offered by Private Cole and
             "Who Lurks in the Pit" (55639) now offered by Alaria - both verified in game
             via local_sql_fixes (auto-applied by the worldserver DB updater).
scene:       2026-09-18: login-stuck pit scene fixed by removing the `spell_area` aura for
             spell 312605 (`SPELL_AURA_PLAY_SCENE(2380)`); Amelia can move normally on login
             (verified). Scene 2380 identified as "NPE 9 - Hrun's Tomb Escape", a client
             `WaitForTrigger` scene that TC cannot complete; the SmartQuest trigger was
             reverted (see local_sql_fixes/world/2026_09_18_04_...).
stack:       2026-09-18 16:0x: `docker compose up -d` -> db healthy, worldserver ready,
             bnetserver up; 1119/8081/8085/8086/3306 listening.
source:      2026-09-20: `trinitycore/` + image fast-forwarded 9fe7fe44df99 -> 1f70838eff72
             (incl. "Core: Updated allowed build to 12.1.0.69875").
auth 69875:  2026-09-20: auto-applied 2026_09_19_00_auth.sql; auth.build_info now contains
             69875, build_auth_key has 69875 Win/x64, realmlist.gamebuild = 69875.
client:      2026-09-20: ./update-client.sh reflinked ./client to 12.1.0.69875;
             `btrfs filesystem du` Exclusive 0.00 B / shared 123.93 GiB; Wow.exe 75,754,192 B;
             mapextractor smoke test detected build 69875.
re-extract:  2026-09-20: ./extract-client-data.sh ran against 69875 to completion
             (mmaps 46m43s); resulting DB: dbc 1125, maps 45,097, vmaps 187,354,
             mmaps 27,856 tiles; worldserver restarted and reported daemon ready;
             all ports 1119/8081/8085/8086/3306 listening.
source 2026: 2026-09-21: `trinitycore/` + image fast-forwarded 1f70838eff72 -> c7a513fcc5a8;
             auto-applied world updates 2026_09_21_00_world.sql / 2026_09_21_01_world.sql.
source 2026b:2026-09-21 17:35: `./update-trinitycore.sh` -> source + image at 18b50b492db6
             (2 further C++ spell commits: Expurgation, Shard Instability; no new SQL).
             Running containers already on that image (`sha256:5a416c5809fd`); world DB
             latest applied = 2026_09_21_03_world.sql, auth = 2026_09_19_00_auth.sql;
             `./update-client.sh --check` -> live + extraction client both 12.1.0.69875;
             TDB1210.26091 is the newest matching release. No updates required.
dual-stack:  2026-09-21: Midnight remapped to 3307/8181/8185 and run alongside the
             AzerothCore stack (unchanged 3306/8081/8085/3724/7878/8082); no port clashes.
             Fixed the Enter-World hang (`WorldServerPort`/`LoginREST` advertisement, Issue #5).
             Verified live: Midnight client (Burralis) logs in and enters world; AzerothCore
             3.3.5a (ChromieCraft HD client) logs in and enters world.
local build: 2026-09-23: built `trinitycore/trinitycore:local` from source HEAD 6155a12ae8f4
             via `./build-trinitycore.sh` (`docker/Dockerfile.trinitycore`; CircleCI `pch`
             equivalent + `contrib/Docker` packaging). Image ~6.1 GB; `worldserver --version`
             =
             "6155a12ae8f4 2026-09-24 00:19:11 +0200 (master branch) (Linux, x86_64, Release, Static)".
             `docker compose up -d` recreated worldserver/bnetserver on the local image; the
             auto-updater applied 2026_09_23_00_auth.sql + 2026_09_23_00_world.sql; both
             servers ready and ports 1119/8181/8185/8086/3307 listening. No Docker Hub image
             is used any more.
packaging:  2026-09-23: framework moved off the `bots` branch into the out-of-tree series
             `local_sql_fixes/cpp/patches/0001-Bots-...patch` (git format-patch of ef310a144b).
             `apply-patches.sh --check` passed; applying it to master reproduced the commit
             exactly (`git diff --cached bots` empty) and `--revert` restored a clean tree;
             the `bots` branch was then deleted. `./build-trinitycore.sh` rebuilt
             `trinitycore/trinitycore:local` with the Dockerfile applying the patch
             (`worldserver --version` = `6155a12ae8f4+ ... (master branch)`), and
             `docker compose up -d --force-recreate worldserver bnetserver` brought the bot
             online (`Botwarrior`, account 2, online=1, createMode=0). `trinitycore/` is left
             clean on `master` at 6155a12ae8f4.
bot cmds:   2026-09-23: added patch 0002 (`cs_bots.cpp` + BotMgr::LoginBotByName/LogoutBotByName)
             with RBAC permissions 1000/1001 linked to role 192 (SEC_ADMINISTRATOR, GM level
             3), installed by `sql/updates/auth/master/2026_09_23_01_auth.sql`. Verified on
             the worldserver console: login -> online=1, logout -> online=0, re-login ->
             online=1; duplicate login/logout and unknown-name paths return clear errors.
bot fix:    2026-09-23: patch 0003 fixes `BotMgr::LogoutBot` deleting a WorldSession that
             `World::m_sessions` still referenced. A new `WorldSession::_botLogoutRequested`
             flag makes `Update()` return false on request so `World::UpdateSessions()` owns
             the erase/delete. Before the fix `.bots logout` followed by `.bots login`
             crashed the server (Docker restarted it); after the fix `restarts=0` across the
             full cycle, with the character saved and back online.
bot invite: 2026-09-23: patch 0004 adds `Bot.AcceptInvites` (1 = accept, 0 = ignore) and
             hooks `HandlePartyInviteOpcode` -> `BotMgr::HandleBotGroupInvite`, so in-game
             `/invite <botname>` works with no client on the bot side; also adds the
             in-game `.bots invite <botname>` command (RBAC 1002 -> role 192, GM 3,
             `sql/updates/auth/master/2026_09_23_02_auth.sql`). Verified live with a second
             bot: config=1 -> both characters in the same `group_member` group and the log
             shows "accepting group invite"; config=0 -> "ignoring group invite
             (Bot.AcceptInvites = 0)" and the bot stays ungrouped, while `.bots invite`
             reports "Bot invites are disabled".
bot accts:  2026-09-23: patch 0005 removes the single-game-account limit. `CreateBot` now
             allocates a dedicated game account per bot under the shared `Bot.Test.Email`
             Battle.net account (`EnsureBotGameAccount`: reuse character's account / an
             empty account, else create `<bnetId>#N`), and `LoginBot`/`EnsureCharacter`
             resolve the real account name. Adds `.bots create <name> [race] [class]
             [gender]` and `.bots list` (RBAC 1003/1004 -> role 192, GM 3,
             `2026_09_23_03_auth.sql`). Verified live: `bots create Trailbot` -> account
             `2#2`, `bots login Trailbot` -> both `Botwarrior` (`2#1`) and `Trailbot`
             (`2#2`) online simultaneously, `bots list` shows both, `restarts=0`.
bot ai:     2026-09-23: patch 0006 adds the per-bot AI loop. `BotAI` (`PlayerAI` subclass)
             is installed by `BotMgr::Update()` on every in-world bot (via the new public
             `Player::SetPlayerAI(UnitAI*)`) and ticked from `Player::Update()`.
             `Bot.Follow.Enabled`/`Bot.Follow.Distance` control follow-the-leader: a grouped
             bot follows its group leader, an ungrouped/leaderless bot idles. Verified live
             with two bots: `Botwarrior` led, `Trailbot` followed to ~5 yards behind after
             the leader was moved from `-8914.57, -133.91` to `-8884.57, -133.91`; logging
             the leader out made the follower stop (offline leader). Temporary
             `testgroup`/`testpos`/`testmove` console helpers were used for the test only
             and are not shipped. `restarts=0`; final image built through the normal Docker
             patch path ("Applied 6 local patch(es)").
bot goals:  2026-09-24: patch 0007 adds `enum class BotGoal` and `BotMgr::GetBotGoal`
             (below `MaxPlayerLevel` -> `Leveling`, else `None`); `BotAI` consults the goal
             (leveling -> follow, no goal -> idle) and `.bots list` prints it. Party/raid
             chat is wired to `BotMgr::HandleGroupChat`: when a group member says
             `state goal`, every bot in the group broadcasts
             `My current goal is leveling.` in the same channel. Verified on the live
             stack with two grouped bots (temporary console helper calling the same
             `HandleChatMessage(CHAT_MSG_PARTY, LANG_COMMON, "state goal")` a client uses):
             `Bot 'Trailbot' answered 'state goal' in group chat with 'leveling'` and
             `Bot 'Botwarrior' answered 'state goal' ...`. Temp helpers removed; final image
             rebuilt clean ("Applied 7 local patch(es)").
bot goals db: 2026-09-24: patch 0008 persists the goal per character in
             `characters.character_bot_goal` (created by
             `sql/updates/characters/master/2026_09_24_00_characters.sql`). `LoginBot` calls
             `LoadBotGoal` (reads the row, or derives + stores the level-based default);
             `GetBotGoal` returns the stored value (reporting `Leveling` as `None` at max
             level). New `.bots goal <botname> <goal>` command (aliases level/raid/dungeon/
             pvp/none; RBAC 1005 -> role 192, `2026_09_24_00_auth.sql`) writes the DB and
             updates the cache. Verified live: `.bots goal Botwarrior raiding` -> `.bots
             list` = `raiding`, DB `goal=2`, and a worldserver restart still showed `raiding`
             (loaded from the DB). Goal reset to `leveling`; final image rebuilt clean
             ("Applied 8 local patch(es)"); `restarts=0`.
bot quest:  2026-09-24: patch 0009 adds `BotGoal::Questing` + `BotQuestMgr` (M1).
             `BotMgr::GetBotGoal`/`ParseBotGoal`/`GetBotGoalName` accept questing/quest;
             `.bots goal <name> questing` selects it; `Bot.Questing.Enabled` gates it.
             BotQuestMgr drives the real quest-giver handlers with synthetic
             CMSG_QUEST_GIVER_ACCEPT_QUEST / CMSG_QUEST_GIVER_CHOOSE_REWARD packets, moves
             with MotionMaster (point/chase), faces the target with SetInFront, and uses
             Player::Attack. Verified live on the human-warrior Northshire route: accepted
             28766 "Beating Them Back!", killed 6 Blackrock Worg, turned in (level 2),
             accepted 28774 "Lions for Lambs", killed 8 Blackrock Spy, turned in (level 3),
             then "finished quest route". `RestartCount = 0`; idempotent on restart.
bot vis:    2026-09-24: patch 0009 fixes a core bot visibility bug. Socket-less sessions
             never send CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE, so the time-sync queue stayed
             empty and WorldSession::HandlePlayerLogin never set
             PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME. `Player::CanNeverSee` returns
             true for every object while that flag is unset, so the bot could path to a
             creature but never see/attack it (validTarget=false, canSee=false; phase,
             invisibility, stealth, conditions and private-object checks all passed).
             HandlePlayerLogin now sets the flag for IsBotSession(). After the fix
             validTarget=true, canSee=true and target HP dropped as auto-attack landed.
             Final image rebuilt clean ("Applied 9 local patch(es)"); `restarts=0`.
bot loot:   2026-09-24: patch 0011 adds `BotLootMgr` (loot a corpse + simulated vendor
             sale) and hooks it into `BotQuestMgr::DoKill`. Verified live with temporary
             console helpers (removed before the final build, as in earlier milestones):
             `testloot` summoned a creature, registered the bot as its tapper, killed it and
             called `LootCreature` — money went through `HandleLootMoneyOpcode` (entry 6
             gold 4 -> money 365075->365079; entry 285 gold 8 -> +8) and the item landed in
             `character_inventory` (slot 37, entry 2590). `testfill` filled the bags with
             Linen Cloth and `testsell` sold 14 junk stacks for 182000 copper
             (money 183075->365075). The integrated path was verified by filling the bags
             and then looting creature 708, which logged
             "Bot 'Botwarrior' auto-sold 14 junk item(s) for 182000 copper (inventory full)"
             and still stored the loot item (`looted=1`, money +182000). Final image built
             clean through the normal Docker patch path ("Applied 11 local patch(es)"),
             `worldserver --version` = `09cb31a5e330+ ... (master branch)`; `restarts=0`.
bot hazard: 2026-09-24: patch 0012 adds `BotQuestMgr::AvoidHazards` and `Bot.Avoid.Hazards`.
             Investigated the actual Northshire Vineyard fire: creature `42940` (fire trigger)
             spawns with aura `80175` (`SPELL_AURA_PERIODIC_TRIGGER_SPELL`, radius 3) which
             triggers `80187` (direct fire damage; `positive=0`, `onlyDamage=1`) every 3 s.
             It is neither a dynamic object nor an aura on the bot, so the detector also
             classifies creatures whose periodic-trigger aura fires a harmful spell. Verified
             live with temporary console helpers (removed before the final build): with the
             bot 2-7 y from a fire trigger it logged
             "Bot 'Botwarrior' avoiding ground hazard 'Northshire Vineyards Fire Trigger'
             (radius 3.0)" and "Bot 'Botwarrior' is clear of ground hazards", moving out of
             the 3 y effect. Final image built through the normal Docker patch path
             ("Applied 12 local patch(es)"), `worldserver --version` = `09cb31a5e330+ ...
             (master branch)`; the shipped image re-confirmed the avoidance log; `restarts=0`.
bot rotate: 2026-09-25: patch 0013 adds server-side class ability rotations (M4, Fury
             first) built on Blizzard's Single Button Assistant data. `BotRotationMgr`
             loads the compiled per-spec spell list (`bot_rotation`, produced locally by
             `tools/rotation-compiler/` from `AssistedCombat`/`AssistedCombatStep`) plus a
             hand-authored condition layer (`bot_rotation_condition`) and casts the first
             usable spell in priority order with `Unit::CastSpell`. It is a general
             `BotAI` combat layer, so any bot fights with abilities; `Bot.Rotation.LearnSpells`
             grants the spec kit because bots never use the talent UI. `.bots rotation` +
             RBAC 1006 and the `state rotation` chat reply were added. Verified live on a
             fresh level-1 warrior (`Furybot`, class default Fury 72): it ran the Human
             Starter route and logged 6673/6343/1719/107574/190411/385059/23881/1464/5308
             casts on Blackrock Worgs and completed quest 28766, `RestartCount = 0`;
             rotation manager loaded 40 spec(s), 436 step(s), 8 condition(s). Image built
             through the normal Docker patch path ("Applied 13 local patch(es)"),
             `worldserver --version` = `09cb31a5e330+ ... (master branch)`. `Bot.Rotation.Debug`
             restored to 0 and `Furybot` logged out afterwards.
bot stability: 2026-09-25: patch 0013 follow-ups fix three reasons low-level bots looked
             auto-attack-only. (1) Corpse recovery moved out of `BotQuestMgr` (which only
             ran for the Questing goal) into a general `BotAI` layer, so a dead/ghost bot
             on any goal is resurrected at full health after ~4 s
             (`Bot.CorpseRecovery.Enabled`). (2) `BotLootMgr::RepairEquipment` simulates a
             free vendor repair on a 15 s throttle and on resurrection
             (`Bot.AutoRepair.Enabled`), because broken weapons make `Spell::CheckCast`
             return `SPELL_FAILED_EQUIPPED_ITEM_CLASS` and silently disable weapon
             abilities. (3) The ground-effect watchdog is now checked before avoidance and
             no longer reset on clear, and a per-step `HazardAvoidCount` skips a step
             after 5 avoidance interruptions, ending the Northshire Vineyards fire
             oscillation. `bot_rotation.min_level` (compiled from `SkillLineAbility` /
             `SpellLevels`, floor 10 for spec/talent abilities) makes the rotation
             level-appropriate: a level-1 warrior has only Slam (empty `character_spell`)
             and gets the Fury kit at 10. Verified live: Botwarrior went from a stuck
             level-4 ghost to level 5, repaired its gear and logged
             `rotation cast spell 1464 on 'Blackrock Invader'`; `RestartCount = 0`.
             `Logger.bots=2` and `Bot.Rotation.Debug=1` are intentionally left on in the
             live dev config.
bot baseline:2026-09-25: patch 0014 adds the pre-specialization class baseline rotation.
             Below level 10 `BotRotationMgr::GetRotationSpec` now returns the class
             baseline spec (`BotRotationMgr::BASELINE_SPEC_BASE + class` = 100000 + class)
             instead of the class-default spec rotation, whose steps are all level-gated.
             The baseline list is compiled by
             `tools/rotation-compiler/compile_rotations.py` into `characters.bot_rotation`
             from a curated per-class list (auto-learned abilities missing from SBA, e.g.
             warrior Charge) merged with every sub-level-10 spell the class's
             specializations ship (warrior Shield Slam, Slam), each with its real unlock
             level. `GetSpecName` reports it as `baseline`; the hand-authored conditions
             in `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`
             gate the baseline self-buffs (once, out of combat) and force Charge's enemy
             target. Utility (Taunt/Pummel/Shield Block/Hamstring) is intentionally
             excluded from the priority list. Verified live on `Botwarrior` (level 5):
             `rotation cast spell 100` (Charge), `23922` (Shield Slam) and `1464` (Slam);
             `.bots list` / `.bots rotation Botwarrior` report `baseline`;
             `RestartCount = 0`. Series is now 14 patches; `apply-patches.sh --check` OK;
             image rebuilt via the Docker patch path (`worldserver --version` =
             `09cb31a5e330+ ... (master branch)`).
bot questitem: 2026-09-25: patch 0015 makes a questing bot use quest items on
             interaction objectives and retries skipped turn-ins. `DoUse` handles the
             guide's `use`/`cast` steps and `DoHint` (objective/collect/complete) tries
             the same: `FindUsableQuestItem` finds a `ITEM_CLASS_QUEST` item with an
             `ITEM_SPELLTRIGGER_ON_USE` effect (Milly's Fire Extinguisher, 58362) and
             `GetQuestItemCastSpell` unwraps its self periodic-trigger aura
             (80199 -> 80208) so the triggered hit is aimed at the objective. The bot
             closes to `BOT_QUEST_ITEM_RANGE` (4 yd, just outside the fire's 3 yd damage
             radius), stops, faces the target and casts; `AvoidHazards` no longer flees a
             creature that is the target of an incomplete objective while the bot carries
             the item. `TURNIN_STEP_TIMEOUT_MS` (180 s) covers the walk back; on timeout an
             `INCOMPLETE` quest rewinds to its objective step via
             `RewindToQuestObjectives`, a `COMPLETE` quest retries the turn-in, and
             `RewindToUnfinishedQuest` requeues unresolved quests when the route ends
             (`BotRotationMgr` also bails while casting/channeling). Verified live:
             `Botwarrior` used 58362 on the Northshire Vineyard fires and logged
             `completed objectives for quest 26391` then `turned in quest 26391`, then
             `finished guide route`; the player `Andra` watched it in game;
             `RestartCount = 0`. Series is now 15 patches; `apply-patches.sh --check` OK;
             image rebuilt via the Docker patch path (`worldserver --version` =
             `09cb31a5e330+ ... (master branch)`).
bot names:  2026-09-25: patch 0016 adds random bot names. `.bots create random` (also
             `-`/`?`) calls `BotMgr::GenerateBotName`, which draws from the client's
             `NameGen.db2` via `sDB2Manager.GetNameGenEntry(race, gender)` (the same
             data as the character-creation randomize button) and retries until the
             name passes `ObjectMgr::CheckPlayerName` and is not in `sCharacterCache`.
             Verified live: `.bots create random 1 8 0` -> `Created bot 'Everard'` and
             consecutive creates produced `Hadrian`, `Nolen`, `Morlune` (Mage, Paladin,
             Monk, Priest). Series is now 16 patches; `apply-patches.sh --check` OK;
             image rebuilt via the Docker patch path (`worldserver --version` =
             `09cb31a5e330+ ... (master branch)`).
bot 5xlevel:2026-09-25: five human bots leveling at once. `Everard` (mage), `Hadrian`
             (paladin), `Nolen` (monk) and `Morlune` (priest) were created with random
             names, `Botwarrior` (warrior) was erased and recreated level 1, and all five
             were set to the `questing` goal and logged in. `.bots list` showed all five
             `in world` / `questing` / `baseline`; within ~5 minutes each had
             independently run the `Human Starter` guide, fought and looted Blackrock
             Worgs with its class rotation (`116` Frostbolt, `35395` Crusader Strike,
             `100780` Tiger Palm, `585` Smite) and reached level 4. `RestartCount = 0`
             for worldserver/bnetserver/db. Known rough edge: intermittent
             `MoveSplineInitArgs::Validate: _checkPathLengths() failed` for a recreated
             bot's point moves (dropped for the tick, retried; progress continues).
bot fix17:  2026-09-25: patches 0017-0020 fix the questing controller for multi-bot
             runs. (0017) `ResolveStepQuest` gates a bare `kill` by a quest-bearing
             step in the same `Order` group, so Blackrock Invader kills end with
             `Blackrock Invasion` instead of being tied to the fire quest (bots no
             longer stand still killing invaders forever); the objective watchdog was
             raised for multi-target objectives. (0018/0019) a pending turn-in retries
             after `Bot.Questing.TurnInRetry` (10 s) instead of the 180 s travel
             timeout, and all quest step budgets are now runtime config
             (`Bot.Questing.StepTimeout/KillTimeout/ObjectiveTimeout/TurnInTimeout/
             TurnInRetry`, seconds; edit `configs/worldserver.conf` + `.reload config`).
             (0020) `HasIncompleteQuestItemObjective` keeps the bot on a quest-item
             objective, the quest-item search reaches 250 yd, and the watchdog/retry
             budget resets on objective progress, so all 8 vineyard fires finish in one
             pass. Verified live with the five bots; `RestartCount = 0`.
bot chain:  2026-09-25: patch 0021 follows Zygor's `next` guide chain. The compiler now
             parses `next="..."` from the `RegisterGuide` metadata and emits
             `bot_guide_next` (107 links); `BotGuideMgr::Load` loads them and
             `GetNextRoute` lazily loads the successor's steps on demand (`_routes` is a
             `std::deque` so pointers stay valid). When a route ends, `BotQuestMgr`
             advances to the next guide instead of idling. Verified live: all five human
             bots finished `Human Starter` and advanced to
             `Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)` (155
             steps), then kept leveling. New schema
             `local_sql_fixes/characters/2026_09_25_02_characters_bot_guide_next.sql`;
             data re-imported with `tools/guide-compiler/import-routes.sh --compile`.
             `RestartCount = 0`. Series is now 21 patches; `apply-patches.sh --check` OK.
bot default:2026-09-25: every class now has a `bot_rotation_spec` default. Bots keep the
             client's pre-spec "initial" specialization (1446/1449/1451/1450/1452/...), which
             has no SBA list, so `GetRotationSpec` used to return 0 at level 10+ for every
             class except warrior (its default existed): `UpdateBot` bailed out and the bot
             was silently auto-attack-only with no spells learned (`.bots list` = `none`;
             live case `Kath`, evoker, level 10). The committed rotation schema now seeds
             all 13 classes (Fury/Retribution/Beast Mastery/Assassination/Shadow/Frost DK/
             Elemental/Frost/Affliction/Windwalker/Feral/Havoc/Devastation). After
             `docker compose restart worldserver` the updater re-applied the file
             (`Reapplying update "2026_09_25_00_characters_bot_rotation.sql"
             'C495CF5' -> '2F0BCDF'`) and the manager logged `52 spec(s), 469 step(s),
             13 condition(s), 13 class default(s)` (was 1). Verified live: `bots rotation
             Kath` -> `devastation` (was `none`), `Everard` (mage 10) -> `frost`, `Morlune`
             (priest 10) -> `shadow`, `Hadrian`/`Botwarrior` (6) stay `baseline`;
             `Everard` cast `319836`/`1449` before the change and Frost spells after.
             New evidence for the condition layer: an unguarded positive self-spell falls
             back to "cast on self, in combat", so `Everard` recast 1459 (Arcane Intellect)
             fourteen times in a row — see roadmap item 17 (generic self-aura gate). Also
             re-confirmed the async race: `.character level <bot> 10` in the same console
             batch as `.bots login` loses the level (same as the goal/rotation `REPLACE`).
bot gear:   2026-09-25: the ZygorGuidesViewer gear advisor is compiled into
             `characters.bot_gear*` by the new `tools/gear-compiler/` (reusing the rotation
             compiler's WDC5 reader): `Data-Retail/Item-Statweights.lua` -> 13 classes /
             53 rulesets (40 specs + one pre-spec ruleset per class) / 565 stat weights /
             411 item-type weights, keyed by the same spec ids as `bot_rotation`
             (`100000 + class` = pre-spec, so below level 10 the bot is scored by the
             class's "before choosing spec" ruleset). Verified: `import-gear.sh` imported
             53 rulesets; spot checks `72 Fury -> primary STRENGTH, STRENGTH 2.28,
             DPS 8.79, CLOTH/LEATHER/MAIL -27`, `64 Frost -> primary INTELLECT`, `1480
             Devourer` present; all 21 mapped item keys match real client items in
             `Item.db2` (`PLATE 2098 ... WARGLAIVE 63`) — item data is DB2-only on this
             branch, there is no `world.item_template`. The scoring/validity/equip rules
             (armour-type level limits with a 10-level grace, 2H/1H mismatch, dual-wield /
             Titan's Grip, unique-equipped, quest-item and heirloom protection) and the
             `BotGearMgr` runtime plan are documented in `docs/bot-autogearing.md`; the
             runtime shipped as patch 0041 (see *bot gear run* below).
bot gear run:2026-09-25: patch 0041 ships `BotGearMgr` (roadmap item 4 done). Verified live:
             `Bot 'Levelbot' equipped MACE (item 781) in slot 15: score 5.1 > 3.4` with
             `character_inventory` showing slot 15 = 781 and the replaced item back in a bag
             slot; a granted cloak (11475) filled the empty back slot once and stayed (the
             first live run re-equipped it five times because `EquipItem` alone leaves the item
             in the bag - the fix mirrors `HandleAutoEquipItemOpcode`: `CanEquipItem` ->
             `RemoveItem` -> `EquipItem` -> `StoreItem`); `.bots gear` verdicts refuse real loot
             by type (`MAIL`/`TH_AXE` for a frost mage, `MISCARM` for a holy paladin) and
             non-equipment (Hearthstone, sack, water, gem); `Bot.AutoGear.Enabled = 1` in the
             live config; `RestartCount = 0` for worldserver/bnetserver/db.
bot learn:  2026-09-25: patch 0042 closes the Victory Rush question (roadmap item 9). The guard
             that kept `34428` out of every bot was the *level floor*, not missing data - the
             added diagnostic logs `Bot 'Trailbot' does not know rotation spell 34428 yet (level
             1 < 5)` - and `EnsureSpellsKnown` now also learns *passive* steps: a passive is a
             proc provider (warrior `Victorious State` 32215 procs aura 32216 that makes
             `Victory Rush` 34428 castable), it can never be cast itself, and skipping it was
             why the chain had no way to fire. Skip reasons (level, unknown spell) are logged
             at debug level.
bot victory:2026-09-25: roadmap item 9's last open question ("the killing-blow-that-yields-XP
             gate cannot be expressed, so the step cannot fire until the proc exists") is
             answered by observation - **the chain is live and needs no gate of its own**: the
             pool warriors have cast `34428` **47 times** (`Bot 'Trailbot' rotation cast spell
             34428 on 'Gruff Swiftbite'`, `... on 'Riverpaw Outrunner'`, `... on 'Murloc
             Streamrunner'`). The window the data file describes *is* the engine's own check:
             `Spell::CheckCast` refuses a spell whose `CasterAuraState` is set while the caster
             lacks that aura state (`Spell.cpp:5875`), `34428`'s `CasterAuraState` resolves to
             `AURA_STATE_VICTORIOUS` (`SpellInfo.cpp:2751`: spell/aura **32216** "Victorious" is
             the only source), and only the proc of the learned passive 32215 applies 32216 on
             a kill. A cast is therefore proof the whole chain ran (aura up -> engine allows ->
             cast consumes it, `spell_warr_victory_rush::HandleHeal` removes 32216), and a
             failed attempt costs nothing (the rotation walks on). Adding a
             `recent_kill_with_yield` column would duplicate that check rather than express
             anything new, so the item closes as verified with no code change; the "yields
             experience" nuance is the core's own proc data, not something the bot models.
bot gates:  2026-09-25: patch 0022 adds `BotRotationMgr::DefaultGatesPass` (file-local
             helper, no header change) for rotation steps that have no
             `bot_rotation_condition` row: a positive spell is skipped while its own
             aura is up, and a positive heal (`SPELL_EFFECT_HEAL`/`HEAL_PCT`/
             `HEAL_MECHANICAL`/`HEAL_MAX_HEALTH`) is only cast below
             `DEFAULT_HEAL_HP_PCT` (90). Motivated by live evidence: with the new
             class defaults in place, `Everard` (Frost mage, 10) recast `1459` (Arcane
             Intellect) 14 times in a row because an unguarded positive spell falls back
             to "cast on self, in combat". Series is now 22 patches
             (`apply-patches.sh --check` OK, `0022-Bots-default-gates-for-rotation-steps-without-a-cond.patch`);
             image rebuilt through the normal Docker patch path (`worldserver --version`
             = `09cb31a5e330+`), `docker compose up -d --force-recreate worldserver
             bnetserver`. Verified live after the rebuild: `cast spell 1459` **1×**
             (was 14 consecutive), `21562` once per login, `Everard` still casts its
             offensive Frost spells (`205021`, `84714`), `.bots list` = `Everard
             questing/frost`, `Morlune questing/shadow`, `Botwarrior questing/baseline`
             online; `RestartCount = 0` for worldserver/bnetserver/db. New observation in
             the same defect class (not fixed here): a negative spell without a row is
             re-cast on a target that already has its debuff (`Morlune` re-applied
             `34914` eleven times).
bot diag:   2026-09-25: patches 0023-0026 make a stuck quest step explain itself
             (`Bot.Questing.Debug`, once per step + reason; step cursor logged on
             entry). Findings from the live run:
             * the guide point for `accept 37112` resolves **exactly onto the giver's
               spawn** (`-9073, -40` = Falkhaan Isenstrider), but the bots sat 271-439 yd
               away while `DoAccept` searches 200 yd and gave the step the 30 s
               `StepTimeout`: the step was skipped mid-run, the quest was never taken and
               every later step of that quest silently did nothing. Patch 0024 gives an
               `accept` the 180 s travel budget (`Bot.Questing.TurnInTimeout`) and a
               400 yd NPC search; verified live: `Bot 'Botwarrior' accepted quest 37112`
               then `turned in quest 37112`, `Bot 'Morlune' accepted quest 37112` — the
               first quest events of the session.
             * the distance in the diagnostic key defeated the once-per-step throttle
               (patch 0025 splits the stable key from the appended detail): 4 lines
               instead of hundreds.
             * the step cursor (patch 0026) shows the real remaining problem: the Elwynn
               (1-70) guide has **38** distinct accept quests, Everard has only **3**
               rewarded, **35** are untracked — yet the cursor races through them
               (step 17→24, 182→184→0→2) with **zero** quest events and **zero** logged
               reasons. So the remaining silent exits in `DoAccept`/`DoTurnIn`/`DoHint`
               (`!CanTakeQuest`, `!quest`, status guards) are the instrumentation gap: the
               first real blocker is a step that exits without a diagnostic, most likely
               the head of a prerequisite chain (a quest whose `PrevQuestID` was never
               taken cascades into silent skips for every successor). **Next:** instrument
               those guards (patch 0027) and then fix the step that actually fails.
               `RestartCount = 0` for worldserver/bnetserver/db; series is 26 patches,
               `apply-patches.sh --check` OK.
bot route:  2026-09-24: patch 0034 persists the questing frontier. New
             `characters.character_bot_route` (guid, guide_key, step, goal;
             `sql/updates/characters/master/2026_09_25_01_characters.sql`, applied by the
             auto-updater: `Applying update "2026_09_25_01_characters.sql" 'BF08D07'`),
             written by `BotMgr::SaveBotRoute` as the cursor moves (throttled to
             `ROUTE_CURSOR_SAVE_MS` = 2 s, immediately on a guide transition) and flushed
             on logout from `BotMgr::LogoutBot`; resumed on login by
             `BotQuestMgr::ResumeRouteCursor`, with `BotGuideMgr::GetRouteByKey`
             resolving the stored guide. `.bots list` shows the frontier
             (`Elwynn Forest (1-70)@81/155`). Verified live (image
             `09cb31a5e330+`, `RestartCount = 0`):
             * writes: a bot running the Elwynn (1-70) guide wrote step 60, then 81, then
               82 as it quested (matching `character_bot_route` at each check), and the
               row survived a container recreate;
             * **resume across a worldserver restart**: `docker compose up -d
               --force-recreate worldserver` -> `Bot 'Botwarrior' resumed guide route
               'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)' at
               step 81/155` (no `starting guide route` line), i.e. the bot continued at
               the frontier instead of step 0;
             * exact step honoured: row edited to step 30 while the bot was offline ->
               `resumed guide route '...' at step 30/155`, then the pre-filter skipped
               30 -> 34 -> 40 -> 79 as it re-derived the frontier;
             * step past the end: row set to 99999 -> `persisted step 99999 is past the
               end of guide '...' (155 steps), restarting it` + `resumed ... at step
               0/155`;
             * goal mismatch: row's goal set to `raiding` -> `ignoring persisted guide
               '...' step 79 (recorded for goal 'raiding', now 'questing')` + a fresh
               `starting guide route`;
             * unknown guide: row's key set to `Nonexistent\Guide` -> `persisted guide
               'Nonexistent\Guide' is not loaded, selecting a route from scratch` +
               `starting guide route 'Human Starter' (185 steps)`.
             (Method note: the injected values must be written while the bot is *offline*
             - a logged-in bot re-writes the row under its own live cursor, goal
             included, so an update made in the same batch as the login is overwritten
             before the resume reads it.) Series is now 34 patches;
             `apply-patches.sh --check` OK.
workflow:   2026-09-24: hybrid packaging — develop on a local `bots` branch in
             `trinitycore/`, publish to the shipped patch series. New
             `local_sql_fixes/cpp/work.sh` (`start` seeds the branch from the series with
             one `git am` commit per patch, `status`, `rebase` = fetch + rebase onto
             `origin/master`, `publish` = re-export `patches/` + verify, `finish` = back to
             `master`, `log`); `apply-patches.sh`, `build-trinitycore.sh` (mode detection +
             `--print-plan` + local-master warning) and `update-trinitycore.sh` (bots-branch
             behind/ahead report, `--rebase-bots`) were extended; README rewritten around
             the loop. Verified:
             * `work.sh start` -> local `bots` branch, **34 commits**, order preserved
               (`git log origin/master..bots`);
             * `publish` twice in a row = "Series already up to date (34 patch(es))" with
               identical checksums; a test commit published as `0035-Bots-...`, and after
               resetting the branch the next publish reported
               `Only in current: 0035-...` and removed it (`--check` OK afterwards);
             * **fidelity**: after the branch had been re-seeded from the series, 24 of the
               26 previously committed patches came back byte-identical (the other two
               differ only by their legacy `-- / 2.55.0` signature trailer), and the
               decisive check — commit the published series onto `origin/master`, then
               `git diff` that tree against the `bots` tip — is **empty** (identical trees),
               i.e. series ≡ branch;
             * **real upstream move**: the fetch inside `work.sh rebase` pulled 2 new
               upstream commits (`a352b1fa90` Disruptive Rounds, `b5422527b8` Dracthyr
               starting level) and `git rebase origin/master` replayed all 34 framework
               commits cleanly in one command (the case the old `git am`-over-34-patches
               flow handled worst); the re-exported series applies to the new base and the
               trees still match;
             * build detection (`--print-plan`): clean `master` -> `APPLY_LOCAL_PATCHES=1`;
               on `bots` -> `0`; series applied to the tree -> `0`; a real build from the
               `bots` branch produced a working image whose
               `worldserver --version` reads `... (bots branch)` (no `+`), i.e. the
               Dockerfile no longer re-applies the series onto a tree that has it (the old
               README recipe would have failed at `git apply` here);
             * `apply-patches.sh --apply` refuses on the branch / on an applied tree and
               `--revert` refuses a committed branch, so the two workflows cannot double up.
             Incident found and fixed during verification: `git reset --hard` while a
             previous `publish` had left the checkout on `master` moved **master** onto a
             framework commit; restored with `git -C trinitycore branch -f master
             origin/master`. `publish` now leaves the checkout where it found it, `status`
             reports ahead/behind/diverged for local `master`, and `build-trinitycore.sh`
             warns about it.
             Follow-up the same day: `./update-trinitycore.sh --restart` fast-forwarded
             `master` to the new upstream head `a352b1fa90`, preflighted the series, rebuilt
             `trinitycore/trinitycore:local` (`worldserver --version` = `a352b1fa9017+ ...
             (master branch)`, "image includes the local C++ patch series") and recreated the
             servers; the auto-updater applied upstream's `2026_09_24_00_world.sql`,
             `RestartCount = 0`, and the bot resumed on the new image:
             `Bot 'Botwarrior' resumed guide route '...Elwynn Forest (1-70)' at step
             102/155` (minutes later: `.bots list` = `Elwynn Forest (1-70)@104/155`,
             DB row step 104 / goal 5) - i.e. the series still applies to a moved upstream
             base with no rework. The re-export after that rebase differs from the
             pre-rebase series only in hunk-header offsets (upstream moved line numbers in
             `World.cpp` etc.) plus the `From`/`index` provenance lines: `git diff` on the
             patch files shows **no changed content line**, and the decisive check above
             (series applied to `origin/master` vs the `bots` tip) is still empty.
bot pool:   2026-09-25: patch 0035 adds the persisted bot roster + auto-login pool.
             `characters.character_bot_roster` (`guid`, `account_id`, `enabled`, `last_login`,
             `last_logout`) is created by
             `sql/updates/characters/master/2026_09_25_02_characters.sql` (auto-updater:
             `Applying update "2026_09_25_02_characters.sql" '4BB5C04'`). On the first start
             the pool logged `Bot pool adopted 8 existing bot character(s) from 'bot@bot'
             into the roster` - the pre-existing bots under the shared Battle.net account, in
             guid order - and every row carries its account id (`Trailbot 4`, `Furybot 5`,
             `... Botwarrior 2`) plus `last_login`, so the framework no longer re-derives the
             bot set from the account. Adoption is idempotent: the next restart logged
             `Bot pool enabled (Bot.AutoLogin.Min = 5, Max = 5); roster holds 8 bot(s)` with
             no adoption line, and the roster survived the recreate.
             With `Bot.AutoLogin.Min = 5` / `Max = 5` in `configs/worldserver.conf`, startup
             logs `Bot pool brought 5 of 5 bot(s) online at startup` in ~10 s and exactly 5 of
             the 8 rostered bots are online (`Trailbot`, `Furybot`, `Levelbot`, `Everard`,
             `Hadrian`); `.bots list` reports `Bot pool: active, 8 enabled of 8 rostered,
             5 online, 0 loading (...)`.
             The reconcile was verified live in both directions by flipping
             `character_bot_roster.enabled` in SQL (no commands, ~40 s for the 30 s roster
             re-read plus the 5 s reconcile):
             * park: `SET enabled = 0` on the online `Hadrian` (guid 11) ->
               `Bot 'Hadrian' is disabled in the roster but online; logging it out`, and it
               stayed offline (so an explicit `.bots logout` sticks);
             * relogin: `SET enabled = 1` -> Hadrian was online again with no command, i.e.
               the "a wanted bot with no session is logged in again" path;
             * hard cap: while Hadrian was parked, `Nolen` entered the desired set and was
               logged in; after the unpark it left the set and the log shows
               `Bot 'Nolen' is online beyond Bot.AutoLogin.Max = 5; logging it out`.
             A first live run also caught a real bug: counting only player-loaded sessions as
             online let the pool overshoot `Max` by one bot per reconcile pass while the
             startup logins were still loading (8 bots online with `Max = 5`, from
             `Bot pool brought 5 of 5 ...` plus three extra). The reconcile now works from the
             deterministic desired set - the first `min(Max, enabled)` bots in roster order -
             which cannot overshoot or oscillate, and `GetStatus().Pending` (`.bots list`
             "loading") is cleared as soon as a login produces a player.
             `RestartCount = 0` for worldserver/bnetserver/db across every recreate in the run;
             the series is 35 patches and `apply-patches.sh --check` is OK.
dev loop:   2026-09-25: new `./dev-loop.sh` (see docs/build-tooling.md). Measured: a
             one-file C++ change builds in **3 s** (the persistent cmake build dir means make
             re-invokes only that translation unit), deploys the 47 MB `worldserver` binary
             with `docker cp` (`ldd`-checked in the container first, per-binary md5 so an
             unchanged binary is neither copied nor restarted) and restarts the container
             (**21 s** to the pool being back up; bnetserver 0 s when its binary did not
             change) - ~24 s total, against 47.6 s for the Docker path's build + export plus
             a container recreate, and 122 s for a first build. The image path was measured to
             re-invoke **every** translation unit per build (1589 CXX + 76 C objects) because
             the builder stage copies a fresh tree; ccache's counters are cumulative (9 % of
             calls cacheable, 91 % uncacheable) and its PCH compiles only became cacheable
             once the Dockerfile set `CCACHE_SLOPPINESS=pch_defines,time_macros`. Two hazards
             were hit and are now guarded: a build-tree binary without `$ORIGIN/../lib` in its
             RUNPATH made the container exit **127** in a restart loop
             (`error while loading shared libraries: libopenssl_ed25519.so`; fixed with
             `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib` plus an `ldd` check and rollback from
             `build/deploy/<bin>.prev` before every restart), and git refusing the host-owned
             source mount (`fatal: detected dubious ownership in repository at '/src'`)
             silently replaced the revision stamp with `unknown 1970-01-01 (Archived)` (fixed
             by marking `/src` a `safe.directory`; the deployed binary then reports
             `TrinityCore rev. 9481f13676e2 ... (bots branch)`). No container restart-looped
             afterwards, `RestartCount = 0` for worldserver/bnetserver/db.
bot problems: 2026-09-25: patch 0036 adds the quest-defect triage ledger. New
             `characters.bot_problematic_quests` (schema shipped as
             `sql/updates/characters/master/2026_09_25_03_characters.sql`, one row per
             distinct `(quest_id, reason, race, class)`), `BotMgr::LoadBotProblems` +
             `RecordQuestProblem` (in-memory known set loaded once at startup; first
             sighting inserts + logs at error level, a repeat only counts `occurrences`
             up through one `INSERT ... ON DUPLICATE KEY UPDATE` and logs at debug
             level), the ten `PROBLEM_*` reason keys and their call sites in
             `BotQuestMgr` (`DoAccept`/`DoTurnIn`/`DoHint`/`DoUse` + the `UpdateBot`
             step watchdog), `ClassifyTakeQuestFailure` and `Bot.Questing.LogProblems`.
             Verified live against the running bots (`Logger.bots=2`, `Bot.Questing.Debug=1`):
             * `Bot problem ledger loaded N known quest defect(s)` at startup; a defect
               already in the table is counted up on the next sighting (occurrences 1 -> 2,
               `last_seen`/`detail` refreshed) with **no** second error line, and its
               repeat shows up as `Known quest defect hit again (quest 26152, reason
               no_starter, race 1, class 1): ...` in `logs/worldserver/Server.log`
               (`Appender.Server` is the debug-level appender; `Appender.Console` stops
               at info).
             * Real defects found by the bots - 32 distinct rows across five reason keys when
               this was written - e.g. `no_starter` for quests 46, 123 and 26152 (the
               *wanted-poster* quests, whose only starter is a `gameobject_queststarter`
               row, so the detail says so) and for quest 72709 (no starter relation of any
               kind), `no_ender` for quest 37 (gameobject turn-in), `no_drop_source` for
               quest 5545's item 13872 (looted from a gameobject), and the `prereq_missing`
               cascade (45, 71, 147, 55173, 55174, 55879, 55965, 56034, 59254 ...) that those
               blockers cause - i.e. one controller gap (gameobject quest givers) is the root
               of most of the list. `not_takeable` caught the Exile's Reach condition-gated
               quests (54952, 55173, 55184, 55186, 55193).
             * The class/race filter: the run logged three variant skips (`class mask 4/512/2
               excludes this class`, e.g. quest 59342 for a warrior) and the table holds
               **0** rows whose `detail` names a variant gate - correct skips never reach
               the ledger.
             * `Bot.Questing.LogProblems` exercised in both directions (a freshly parked bot
               with its route cursor `<guide>, step 94` verified *before* the login, so no
               logout/replace race): with `0` the first sighting of `(quest 46, no_starter,
               race 1, class 8)` logged its error line but wrote **no** row, and with `1`
               the next unseen defect (`quest 26152, class 8`) logged the error line *and*
               wrote the row.
             * `objective_unhandled` verified with a controlled objective. The bots' own
               level-band guides expose only MONSTER/ITEM/AREATRIGGER objectives (the Elwynn
               (1-70) guide has no GAMEOBJECT/CRITERIA_TREE/PROGRESS_BAR objective at all;
               Exile's Reach and the Dragonflight intro do, but their quests have no
               `creature_queststarter` row in this TDB, which the ledger itself recorded as
               `no_starter`), so the key was exercised by inserting **one** `CRITERIA_TREE`
               objective for quest 5545 - which Everard had INCOMPLETE - restarting the
               worldserver and pointing its route cursor at that quest's `collect` step. The
               row came out as `CRITERIA_TREE objective 9900001 (OBJECTID 139844) has no
               handler` with the matching first-sighting error line (and a debug line when
               the turn-in rewind re-entered the step: `occurrences = 2`). The injected
               objective and that synthetic ledger row were then deleted and the worldserver
               restarted, so neither the world DB nor the ledger carries test data.
               `objective_no_credit`, `quest_item_missing` and `areatrigger_stale` were not
               observed live in this run (they need a *stalled* objective step, a `use` step
               with no resolvable quest item, and an exploration quest with unusable
               `areatrigger_involvedrelation` rows respectively).
             * Throttle: a step is retried every tick, but a defect counts once per step
               entry (quest 5545's mage row reached `occurrences = 4` over the session,
               spread over minutes - not hundreds).
             * Shipped state: `apply-patches.sh --check` reports the 36-patch series applies
               cleanly; the image was rebuilt from vanilla `master` + the series
               (`worldserver --version` = `a352b1fa9017+ ... (master branch)`) and the
               recreate let the auto-updater apply the schema itself
               (`>> Applying update "2026_09_25_03_characters.sql" '5FA8B0A'...`), after
               which the ledger loaded its 28 known defects; `RestartCount = 0` for
               worldserver/bnetserver/db.
bot dotgate:2026-09-25: patch 0037 adds the target-side half of `DefaultGatesPass`. A
             damage-over-time step without a `bot_rotation_condition` row was re-applied
             on every rotation tick. A/B against the same setup (a bot parked on a
             passive, high-HP training dummy so the victim is stable; the one-off
             `bots testfight` console helper used for it was removed again before the
             shipped rebuild, as in earlier milestones):
             * before (pre-0037 binary, 34914 = Vampiric Touch): **48** `34914` casts and
               a failed-cast line between each pair - one cast per 200 ms tick;
             * after: **2-3** `34914` and 3-4 `589` casts over a comparable window
               (one per aura lifetime), with `8092`/`15407`/`263165` still cycling and
               the self buffs cast once.
             The first cut of the rule ("skip the spell if it has no direct damage
             effect") did **not** work, and a temporary `DefaultGatesPass` diagnostic
             (printing each attempted step's effect signature) showed why: modern retail
             DoTs carry an initial hit - `34914` = `[APPLY_AURA, APPLY_AURA, 30,
             SCHOOL_DAMAGE]`, `589` = `[SCHOOL_DAMAGE, APPLY_AURA, 30, APPLY_AURA]`,
             `335467` = `[HEALTH_LEECH, APPLY_AURA, APPLY_AURA]` - so that test exempted
             exactly the spells that needed the gate. The shipped rule classifies by the
             **periodic damage/leech aura** instead, and only re-applies it within
             `DOT_REFRESH_WINDOW_MS` (3 s, capped at a quarter of the aura's own
             duration) of expiry. Non-periodic debuff abilities are untouched: monk
             `Nolen` still spams Tiger Palm `100780`/Blackout Kick `100784` on one
             murloc, and warrior `6343`/`1464` and the shadow `8092` keep firing.
             Diagnostics removed, `Bot.AutoLogin.Max` restored to 5 and the
             `bots testfight` helper deleted before the release build.
             * Shipped image re-confirmation (`a352b1fa9017+ ... (master branch)`, the
               37-patch series): shadow priest `Morlune` (level 11, goal `none`, parked on
               the Elwynn murloc spawn `-9454.9, -370.4, 57.4`) fought the murlocs that
               aggroed it for ~100 s - 8 × `34914`, 4 × `589`, 4 × `8092`, 1 × `335467`
               plus its two self buffs - i.e. about one `34914` per mob killed, not a
               per-tick loop; no two casts of the same spell on the same victim back to
               back. It also died to the murlocs once and the general corpse recovery +
               auto-repair brought it back mid-run (`recovering in 4000 ms`,
               `resurrected at full health`, `repaired damaged equipment`).
               `RestartCount = 0` for worldserver/bnetserver/db.
bot utility:2026-09-25: patch 0038 + the rotation compiler's utility layer. The
             condition layer gained `bot_rotation_condition.target_casting`
             (idempotent ALTER + the column in `CREATE TABLE`), read into
             `BotRotationCondition::TargetCasting` and enforced by
             `BotRotationMgr::IsCastingInterruptible` (the same test
             `Spell::EffectInterruptCast` performs). The compiler's new
             `CLASS_UTILITY` injects one interrupt + one defensive into every
             specialization of each of the 13 classes and generates their
             condition rows into `build/rotation/rotations_utility.sql`; the
             import script applies both files in one transaction.
             * Data: 24 ids verified by *name* from the server console
               (`6552 - Pummel, rank 1`, `96231 - Rebuke, rank 1`, ...), unlock
               levels from `SpellLevels.db2` (Pummel 7, Counter Shot 18, Rebuke
               27, ...), and after the import
               `bot_rotation_condition utility rows: 77` with the manager logging
               `52 spec(s), 546 step(s), 90 condition(s), 13 class default(s)`
               (was 469 / 13).
             * Interrupt, live: warrior `Levelbot` in a temporary Westfall camp
               cast `6552` on a `Defias Pillager` as the **first** cast of three
               separate fights, only while the victim was casting (Pummel's 15 s
               cooldown is never burned otherwise), and the DPS list resumed on
               the same mob right after (`6343`, `190411`, `23881`).
             * Defensive, live: a temporary `GATE-HP` diagnostic showed the gate
               blocking at 54.3 %, 43.1 % and 41.2 % health and then
               `rotation cast spell 184364 on 'Levelbot'` the moment health
               crossed `self_hp_max = 35`; the diagnostic was removed before the
               shipped rebuild.
             * Shipped image re-confirmation (`a352b1fa9017+ ... (master branch)`,
               the 38-patch series): the same scenario produced `6552` in three
               fights (plus one more after a resurrection) and one `184364` at the
               health gate, with the manager loading the same 546 steps / 90
               conditions.
             * The test needed controlled attackers, and both attempts taught
               something: Westfall's `Defias Pillager` spawns carry
               `creature.PhaseId = 226`, so a bot in the default phase cannot see
               them at all (no aggro, no fight), and the nearby `Riverpaw Brute`
               has `unit_class = 1` (no mana), so an injected `Fireball` silently
               never fired. The verification therefore inserted three phase-0
               pillager spawns next to the bot plus one `smart_scripts` cast row
               per entry and scaled `creature_template_difficulty`
               (`HealthModifier` / `DamageModifier`) so the fight lasted long
               enough to reach the health gate.
             * Cleanup: all of it removed again - the 6 inserted spawns, both
               `smart_scripts` rows, the difficulty modifiers (back to 1/1), the
               moved `Riverpaw Brute` spawn and the bot's level (back to 13, goal
               `questing`, `Levelbot` online in the normal 5-bot pool).
               `RestartCount = 0` for worldserver/bnetserver/db.
bot problems:2026-09-25: patch 0039 adds `.bots problems` (read and close the triage ledger
             without SQL). `BotMgr::GetQuestProblems` reads the rows (open or fixed, hottest
             first; `DATE_FORMAT` on the TIMESTAMP columns because `Field::GetString`
             asserts on a raw TIMESTAMP — the first version crashed the worldserver, which
             Docker restarted), and `MarkQuestProblemFixed` marks every observed variant of a
             `(quest_id, reason)` at once with a *blocking* `DirectExecute` (with the async
             `Execute` the command's own follow-up read still saw the row as open) while
             dropping the key from the in-memory known set. RBAC 1007 -> role 192, installed
             by `sql/updates/auth/master/2026_09_25_01_auth.sql` — the recreate applied it
             (`>> Applying update "2026_09_25_01_auth.sql" '0F74E0C'`) and
             `rbac_permissions`/`rbac_linked_permissions` then hold `1007` -> `192`.
             Verified live on the *shipped* image: the open listing (68 rows, e.g.
             `5545 | no_drop_source | 35 | item 13872 is only obtainable from a gameobject`)
             with its per-reason summary, `fix 26152 no_starter` moving all four variants to
             `fixed`, the fixed listing showing them with detail and timestamps, and the open
             count dropping by exactly those four in the same batch. A recurrence is logged
             as a *first* sighting again (the key left the known set) while the row keeps
             `fixed = 1` and refreshes `last_seen` — the documented patch-0036 bookkeeping,
             not a new row.
             Also caught here (and fixed): the hand-authored
             `DELETE ... WHERE spec_id = 258` wiped that spec's generated utility rows, so
             the live DB had 87 conditions instead of 91; both hand-authored DELETE
             statements are now spell-scoped — see the ownership rule under *Utility layer:
             interrupts + defensives*.
bot classcodex:2026-09-25: roadmap item 2's draft compiler —
             `tools/rotation-compiler/compile_classcodex.py`, plus a `DB2.string()` helper
             (the record's string-table offset, mirroring `DB2FileLoaderRegularImpl::
             RecordGetString`) and Lua-based extraction of `db_icyveins.lua`. It emits
             `build/rotation/classcodex_conditions_draft.sql` (each row carrying its source
             prose) and `classcodex_report.txt`. Current data (situation `single-target`, the
             13 class-default specs): 21 draft rows, 97 hero-talent steps skipped, 9 DoT
             upkeep steps left to the default gate (patch 0037), 2 self-defeating gates
             dropped (*"Rip requires Rip active on the target"*), 101 steps unmapped, 0 rows
             for a spell outside its compiled list; `--safe-only` (talent-independent gates)
             reduces it to 2 rows: Fury `184367` `min_power` and shadow `32379` execute at
             `<20 %`. Two findings, both in ROADMAP item 2: proc/aura gates can *silence* an
             ability for a talent-less bot (review-only), and **placement matters as much as
             the gate** — the engine casts the *first* passing step and the shadow execute
             sits at step 13 behind thirteen ready steps, so a correct gate there is nearly
             unreachable (verified: `32379` never fired in a live murloc fight until it was
             temporarily moved to index 0). The first committed row is the
             talent-independent one (shadow `32379`, `target_hp_max = 20`); its live
             verification is still open.
bot itemid: 2026-09-25: patch 0040 (roadmap item 8) carries the guide's item id end to end.
             Schema: `bot_guide_step.item_id` + idempotent `ALTER`; compiler: the Zygor
             `use` verb's `##<id>` (`use the Milly's Fire Extinguisher##58362`) becomes
             `item_id` and is emitted (a `cast` step's `##` is a spell id and stays
             unmapped); loader: `CHAR_SEL_BOT_GUIDE_STEPS`/`BotGuideStep::ItemId`; runtime:
             `FindUsableQuestItem(bot, preferredItemId)` prefers it and the inventory scan
             stays as the fallback.
             Re-import: 3 747 of 4 638 `use` steps carry an id, e.g. `Human Starter` step
             order 13 -> `58362`.
             Verified live end to end with a **freshly created** human bot (`Varien`,
             `.bots create random 1 1 0`, goal `questing`), which ran the whole starter chain
             on the new code: step 171 `accepted quest 26391`, step 172 `(use)`, and then
             68 `used quest item 58362 (spell 80199 -> 80208) on 'Northshire Vineyards Fire
             Trigger' (entry 42940) for quest 26391 [guide]` lines — i.e. the *named* item is
             what the bot uses, on the right target, with the guide marker showing the
             preference fired rather than the inventory fallback. (The first version logged
             a second, redundant line per use; the marker was folded into patch 0015's
             existing line instead. That merge is compile-checked and its condition is the
             one exercised 68 times above, but the *merged* wording was not re-observed —
             the Human Starter guide has exactly one `use` step, and that bot had already
             consumed it.)
             This also re-proved the patch-0015 machinery on a clean bot: quest 26391 was
             accepted, the fires were sprayed, and the route advanced to its objective step.
bot objgoal:2026-09-25: patches 0046/0047/0048 (roadmap item 6's GAMEOBJECT + TALKTO half).
             The ITEM-objective hunt now also clicks gameobjects (patch 0046), GAMEOBJECT
             objectives are credited by reaching their gameobject (goober
             `GameObject::Use` first, `Player::KillCreditGO` as the fallback) and TALKTO
             objectives by `Player::TalkedToCreature` (patch 0047), and a refused credit is
             attempted once per step instead of every tick (patch 0048, `State::
             ObjectiveCreditStalled`).
             Verified live on the shipped-example bots and on a parked test bot:
             * gameobject *loot* (006): `Bot 'Everard' looted gameobject 'Bundle of Wood'
               (entry 176793) for item 13872 of quest 5545` x10 and then `turned in quest
               5545`; `Bot 'Hadrian' looted gameobject 'Glinting Mud' (entry 154357) for item
               10958 of quest 26508`. The ledger's `no_drop_source` rows stopped at
               16:18:32 while `no_starter`/`prereq_missing`/`not_takeable`/`no_ender` were
               still being written at 16:50:52 (ledger live, defect gone); all four rows were
               then closed with `.bots problems fix 5545|26508 no_drop_source`.
             * GAMEOBJECT objective (007): with quest 877 (single objective, gameobject
               `Bubbling Fissure` 3737, Northern Barrens guide step 177) injected on the
               parked `Varien`, one `used gameobject 'Bubbling Fissure' (entry 3737) for
               quest 877` — and **no** "the gameobject's use did not credit it" fallback
               line, i.e. the goober credited it inside `Use` — after which the step
               advanced and `character_queststatus` held quest 877 `status = 1` (COMPLETE)
               with `character_queststatus_objectives` data `1`.
             * TALKTO objective (007): quest 27635 (`Sanitron 500`, Gnome Starter step 18)
               gave `talked to 'Sanitron 500' (entry 46185) for quest 27635`, the step
               advanced past its objective steps, and the bot walked to the giver and ran
               `turned in quest 27635`.
             * refused credit (008): quest 69899's `Explorer's Crate` (SEQUENCED behind six
               incomplete monster objectives, so `IsQuestObjectiveCompletable` refuses it)
               produced exactly one `used gameobject 'Explorer's Crate'`, one `credited
               gameobject objective ... (the gameobject's use did not credit it)` and one
               `gave up on gameobject objective of quest 69899 (entry 378891) for this step`
               — against a minute of repeating pairs before the change.
             Test state removed again (injected quest rows, position and route cursor) and
             `Varien` restored to the Elwynn frontier with `Bot.AutoLogin.Min = Max = 5`;
             `RestartCount = 0` for worldserver/bnetserver/db.
bot travelex:2026-09-25: patch 0051, the travel executor (roadmap item 5's second slice).
             `BotTravelMgr::TryStartTravel` casts the hearthstone when its priced trip beats the
             walk by >60 s; `Bot.Travel.Enabled` gates it. Four live iterations were needed
             because the cast kept not landing, each one a real defect:
             (1) the readiness gate read `GetRemainingCooldown(8690)` - zero while
             `Spell::CheckCast` refused the cast with `SPELL_FAILED_NOT_READY` (91) on every step
             entry, because this dataset's hearthstone is *charge* based (`ChargeCategoryId
             2309`, 2 charges recharging every 25 min, persisted in
             `character_spell_charges`); the estimate now asks the core's own
             `SpellHistory::IsReady(spellInfo, itemId)` - the exact test the cast performs - and
             names the reason (`recharging` / `on cooldown N s`);
             (2) a cast begun mid-walk burns the charge and teleports nobody (the spell carries
             the Movement interrupt flag), so the executor stops the walk and casts on a later
             tick, and `BotQuestMgr` holds its own movement while a cast is in flight (before
             the hazard avoidance and again right after the travel hook - the step's action
             would otherwise cancel it in the same tick; the hold also protects the quest-item
             channel of patch 0015);
             (3) an item-based cast (`Player::CastItemUseSpell`, the client's `CMSG_USE_ITEM`)
             was tried and reverted: with the empty `SpellCastTargets` a bot has it did not
             fire, while the direct cast is proven and consumes the charge category the gate
             reads.
             Live evidence: `Bot 'Varien' step 145 travel estimate ... hearth 225 s (cast 10 s +
             55 s price, 1117 yd from the bind)`, then `travelling by hearthstone: hearth 225 s
             beats walk 743 s`, then `hearth n/a (recharging)`; the row written on logout (the
             DB is a snapshot - see *Verification practice*) put the bot on its homebind
             (`-8915, -134`, Northshire) and `character_spell_charges` held a category-2309 row
             - the teleport landed and one charge is spent, after which the mode stops being
             offered. Negative control: bots whose destination is near their homebind logged
             `hearth n/a (not closer to the homebind (bot N yd, bind M yd))` and cast nothing.
             The parked test bot's route/position were restored, `Bot.AutoLogin.Min = Max = 5`
             re-enabled the pool (`Bot pool: active, 8 enabled of 10 rostered, 5 online`), and
             `RestartCount = 0` for worldserver/bnetserver/db.
bot phased: 2026-09-25: patch 0050, roadmap item 10's investigation. Answer: guide targets
             whose spawns are *all* in a non-default phase are common, not a corner case -
             1 130 of the 6 583 creature entries a `bot_guide_step` names have no
             default-phase spawn at all (517 kill/collect/objective steps), and 27 of the
             257 GAMEOBJECT-objective entries are the same; the bot's grid searches filter
             on phase, so such a target is invisible and its step walked to the hint
             coordinate and timed out silently. `DescribePhasedSpawns` (cached per entry,
             world DB) now explains the pathological case only - an entry with a
             default-phase spawn is never reported, so a target that merely has not been
             reached is not recorded - and the failed searches raise `target_phased` with
             the phase ids (kill step, item hunt for both creature and gameobject droppers,
             TALKTO, GAMEOBJECT objective). Verified live on the pool bot `Trailbot`: with
             quest 25979 injected and its cursor on the Dun Morogh `kill` step for entry
             41762 (all spawns phase 169) the log showed `step 129 (kill) quest 25979: no
             creature 41762 within 120 yd for quest 25979; walking to the guide point` and
             the ledger row `25979 | target_phased | entry 41762 only spawns in phase(s)
             169 (creature.PhaseId); the bot is not phased there and cannot see it`. The
             injected quest, the synthetic ledger row and the cursor were removed again
             (the bot resumed Elwynn step 120) and the five-bot pool is intact. Negative
             control, observed on the same shipped image minutes later: `Furybot` hunting
             `Young Forest Bear` (entry 822, which *does* have default-phase spawns) logged
             `no creature 822 within 120 yd for quest 52; walking to the guide point` and
             produced **no** `target_phased` row - the helper reports only the entries a
             phase-filtered search can never reach, not a target that simply is not nearby
             yet. Phasing the bot into the target's phase stays open - this is the roadmap's
             "record the defect" alternative.
bot strandfix:2026-09-25: patch 0049, map-aware route selection. Two pool bots had a
             persisted cursor on the Dragonflight intro guide (`Intro & The Waking Shores`,
             map 2444) while standing on map 0, so every travel target was unreachable
             (`_checkPathLengths()` dropped the moves) and one walked the length of
             Lordaeron to end up beside Undercity. `BotGuideRoute::MapId` (majority
             `AreaTable.ContinentID` of a guide's zone coordinates) plus `_guideMaps`
             (`CHAR_SEL_BOT_GUIDE_MAPS`: 533 guides / 426 zones, logged as `Bot guide maps: 533
             guide(s) resolved from 426 zone(s)`) let `SelectRoute` prefer the bot's map -
             walking each race/class-compatible candidate's `next` chain, because
             `bot_guide_map` seeds only one starter guide per race and a level-13 human has no
             in-band candidate - while `ResumeRouteCursor` drops an off-map cursor when an
             on-map route exists and `GetNextRoute` refuses a cross-map chain link.
             Verified live: `Bot 'Levelbot' persisted guide '...Intro & The Waking Shores (Full
             Zone)' is on map 2444 but the bot is on map 0; selecting a route there instead`
             then `starting guide route '...Elwynn Forest (1-70)' (155 steps)`, `Furybot`
             (level 8, in band) onto `Human Starter`, with Elwynn travel targets again
             (`travel estimate to (-8827, -158) map 0: walk 486 s`) instead of cross-map
             phantoms; Trailbot/Everard/Hadrian resumed their Elwynn/Redridge guides unchanged
             and the next restart logged no rejection for any of the five. The first live run
             exposed two bugs in the change itself, both fixed before publishing: `COUNT(*)`
             read with `Field::GetUInt32()` left `_guideMaps` empty (BIGINT), and the resume
             rejection returned `false` while leaving the route pointer on the stored off-map
             guide, so the caller used it anyway.
bot stallfix:2026-09-25: patches 0044/0045 (the two stalls found watching the five-bot pool).
             0044: the rotation skip diagnostics logged per tick — 9 405 of the last
             9 913 `Server.log` lines — and now log once per `(bot, spell)`, reset on a level
             change and on logout; measured 7 skip lines in the first minute after the fix.
             0045: the derived goal default was the leader-following `Leveling`, so every bot
             the auto-login pool creates (no leader, no group) stood still forever at level 1
             with zero quest events; below max level it now derives `Questing` and the pool
             bots run the guide routes. Series is 45 patches at that point;
             `apply-patches.sh --check` OK.
bot mount:  2026-09-25: patch 0059 — **a mounted bot casts nothing**, and every pool bot was
             mounted. `Spell::CheckCast` refuses every non-passive, non-`ALLOW_WHILE_MOUNTED`
             spell of a mounted player with `SPELL_FAILED_NOT_MOUNTED` (88)
             (`Spell.cpp:6068-6074`), while the mount executor of patch 0057 mounts a bot when
             riding beats walking and never dismounted — `BotTravelMgr`'s own estimate line
             reported `already mounted, 14.0 yd/s` for each of the five. Live: 13 786
             `rotation spell N failed with result 88` lines (Hadrian 6 950, Levelbot 5 583,
             Trailbot 1 253) and the bots killing mobs by auto-attack, with the quest-item use
             and the hearthstone refusing for the same reason. Fix: `Unit::Dismount()` at the
             three cast sites (rotation step, quest-item use, hearthstone); the mount executor
             only mounts out of combat, so travelling re-mounts by itself. Verified live after
             the deploy: **31 rotation casts in the first minute** (was ~0), zero `result 88`,
             the remaining failures real (`OUT_OF_RANGE`, `NO_POWER`), and the mage's silence
             settled by the new idle diagnostic as *walking 2 247 yd to its quest mob*
             (`rotation idle: out of combat (every step requires it)`), not a rotation defect.
             The failed-cast line now shares the skip log's per-`(bot, spell)` throttle.
             `RestartCount = 0` for worldserver/bnetserver/db.
bot codex:  2026-09-25: roadmap item 2's second half — the ClassCodex data now *changes* the
             rotation instead of only being drafted, and the review found three reader bugs
             before it found any gates (all fixed in `compile_classcodex.py`):
             a **bare-spell step** (`{47568}`, `{49020}`) was not an instruction, so the Frost
             DK / Devastation / Beast Mastery / Assassination / Windwalker lists were read as
             empty; **every** `{id}` in a step counted as a spell the step names, so
             `"Cast {391528}. Always line up with {106951} and {5217}"` drafted three rows
             (two of them for spells the step only requires); and a **passive** id in a `Cast`
             line (`{228264}` Voidform) was drafted instead of classified. Result: 16 draft
             rows / 0 false positives.
             What the review carried: the **cleave gates** the codex's per-situation lists
             prove (`min_targets 2` for frost mage `190356` Blizzard, frost DK `207230`
             Frostscythe, feral `285381` Primal Wrath + `213764` Swipe, assassination `1247227`
             Crimson Tempest; `min_targets 3` for devastation `357211` Pyre) in
             `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`, and
             havoc's demon-form steps `210152`/`201427` (`CLASSDEX_EXTRA_STEPS` in
             `compile_rotations.py`, gated on the transform aura **162264** — the first
             version gated on the cast spell's own 191427 and never fired — plus `min_power`
             35/40 after both were refused with `SPELL_FAILED_NO_POWER`).
             Verified live: the frost mage parked on a lone `Bandit` casts `205021`/self buffs
             with **no** `190356`, and in a five-mob murloc camp casts `190356` ×4 (plus
             Frostbolt ×8, Frozen Orb, Ice Block); the havoc test bot (`Havoctest`, level 20)
             logged `rotation cast spell 210152 on 'Murloc'` in a Meta window and is refused
             nothing outside it. Not carried (with the reason in the compiler): every remaining
             codex step needs a gate the layer cannot express — an aura **stack count**
             (Glacial Spike 5 Icicles, Ice Lance 2 Fingers of Frost), a **timer** (Voltaic
             Blaze) or a **proc provider** the bot has not learned — and `232670` "Shadow Bolt"
             is the list's own `686` under a second id.
             Also found: a warlock's/havoc's *builder* is missing from both sources — neither
             the SBA list nor the codex Havoc entry names **Demon's Bite**, so a havoc bot is
             Fury-starved by data (`SPELL_FAILED_NO_POWER` on Blade Dance/Chaos Strike).
             `tools/rotation-compiler/import-rotations.sh --check` →
             `bot_rotation rows: 549`, `bot_rotation_condition rows: 100`.
             `RestartCount = 0` for worldserver/bnetserver/db; the test DH is parked.
bot attack:2026-09-25: patch 0061 — **a mounted bot attacks nothing** (patch 0059's twin).
             `Unit::Attack` refuses a mounted player before it looks at the victim ("player
             cannot attack in mount state") and patch 0057's mount executor keeps a questing bot
             mounted, so 0059's three cast-site dismounts left the *attack* dead: the bot logged
             `attacking '<mob>'` on every action tick, `GetVictim()` never became the target, it
             never entered combat and no killing blow ever landed.
             Found live chasing `Everard`'s `Chasm Slime` stall (quest 26347, 5x `Chasm Ooze`):
             **2 196** `attacking 'Chasm Slime'` lines, `objective total 0`, not one `looted`
             line in the whole log, `rotation idle: out of combat (every step requires it)` -
             while the pool's *unmounted* paladin fought and cast normally in the same window,
             and `Everard`'s own estimate said `mount 9 s (already mounted, 14.0 yd/s)`. The
             mounted state survives a relog (it is a persisted aura: `character_aura` holds spell
             458), so a logout/login is not a way to clear it; `TryStartMount` only mounts out of
             combat, so dismounting to fight costs nothing. Fix: `Unit::Dismount()` immediately
             before `Attack` in both attack sites (`BotQuestMgr::EngageObjectiveCreature` - the
             `kill` step and the item hunt - and the rotation's self-defence attack). Verified
             live on the same bot and step: it dismounted, entered combat, cast
             `116`/`205021`/`84714`/`45438`, killed the slime and **finished quest 26347**
             (`objective total 1 → 3 → 4`, then `objective step's quest is not active (complete)`
             → step 220 turn-in).
             The same step had a **second, independent blocker** the fix exposed: the quest item
             could not be *stored* - `Bot 'Everard' left loot item 58204 (1x) in the container:
             no free inventory slot`. `Everard` and `Furybot` were 100 % full (16/16 backpack
             slots *plus* both equipped bags) of items the auto-sell policy deliberately keeps
             (`Bot.AutoSell.MaxQuality = 1` vendors only poor/common, and only under bag
             pressure), and they are exactly the two bots holding the ledger's
             `objective_no_credit` hits (26347: mage 37 / warrior 27; 26209: warrior 30). The
             slot layout on this branch is `INVENTORY_SLOT_BAG_START = 30` /
             `INVENTORY_SLOT_ITEM_START = 35` with `NumBackpackSlots = 16`, so the "10 free
             slots" a SQL count suggested were bank rows. Raising `Bot.AutoSell.MaxQuality` to
             `3` freed 26 items (`auto-sold 26 junk item(s) for 3622 copper (inventory full)`)
             and the very next kill looted → `objective total 1`; that was the stopgap until
             patch 0062 replaced the quality ceiling with the advisor's verdict (roadmap item 43,
             see `bot sell:` below). The
             failure line now names its `InventoryResult` (`no free inventory slot` / `the item
             is not in the item store` / `the bot already carries as many as it may`) instead of
             claiming "no room" for every result. Series is 61 patches; `apply-patches.sh
             --check` OK; `dev-loop.sh` deployed the fix (3 s build) and the local image was
             rebuilt from the series.
bot sell:   2026-09-25: patch 0062 — **the bots sell what the gear advisor does not wear**
             (roadmap item 43, the far end of the Chasm Slime investigation). The bags had silted
             up to 16/16 backpack slots plus both bags on `Everard`/`Furybot` with gear the old
             quality ceiling deliberately keeps: `Furybot` alone carried **9× Ghoulfang (1387)
             and 7× Brashclaw's Skewer (2204)** - uncommon two-handed swords its advisor scores
             17.70/24.16 against the 24.16 it already wears - plus `2575` (Red Linen Shirt) and
             `12054` (Demon Band), which are `item class 4 subclass 0`, a type the Zygor map has
             no key for, so the advisor neither wore them nor flagged them and they were kept
             forever. `BotLootMgr::SellSurplus` (renamed from `SellJunk`) now keeps an item only
             when `BotGearMgr::Evaluate` calls it an upgrade or a **`FutureUpgrade`** (the new
             verdict flag, set by the ruleset's type-level gate *and* by `CanUseItem`'s
             `EQUIP_ERR_CANT_EQUIP_LEVEL_I`, so a looted item the bot has not the level for yet
             is not vendored), and sells the rest for its vendor price; quest/key items,
             `ITEM_FLAG_NO_USER_DESTROY` items, heirlooms/tokens, containers and zero-price items
             are never sold, worn equipment is not scanned, and `Bot.AutoSell.MaxQuality` is only
             the fallback for a bot the advisor cannot judge. `BotAI` sweeps on the new
             `Bot.AutoSell.Interval` (60 s) right after the gear pass; the loot path still sells
             under bag pressure. Verified live, first sweep: `Trailbot 11 (1776 copper)`,
             `Furybot 20 (1315)`, `Levelbot 15 (1699)`, `Hadrian 16 (585)`, `Everard 2 (74)` -
             carried items 12-16 → 1-4, `Furybot`'s duplicates and both unmapped-type pieces
             gone, worn equipment identical, both `Quest`-class maps and both bags kept by
             `Everard`, and the Hearthstone plus 8× Refreshing Spring Water kept because their
             vendor price is 0 (the `955`/`1180` scrolls, which have one, went). The bots stuck
             on quest 26209 still carry the quest item they need (`58362`), i.e. nothing protected
             was sold. Series is 62 patches; `apply-patches.sh --check` OK; the live config's
             stopgap `Bot.AutoSell.MaxQuality = 3` was reverted to `1` (the advisor decides now).
bot taxi:   2026-09-25: patch 0063 — **the cross-map taxi**, and the portal mode's *landing*
             (roadmap item 5's residual, both halves). The taxi was *disabled* across maps rather
             than broken: the estimate refused any off-map destination
             (`taxi n/a (destination on map 1)`) and `BotQuestMgr::UpdateRouteTravel` acted only on
             portal/transit, so a picked taxi (`-> taxi` in the estimate line) fell through to
             "no travel mode crosses" and a `no_travel_mode` ledger row. Five pieces:
             (a) the estimate prices an off-map hop - source node on the bot's map, destination node
             on the destination's map, the landing walk the great-circle distance marked `approx`
             (there is no navmesh on the far map), and a map-changing leg priced with LibRover's own
             cross-continent figure (`TAXI_MAP_CHANGE_SECONDS = 20`) instead of the meaningless
             distance between two coordinate spaces (a leg that is *only* a map change used to fail
             as "the taxi route has no path data"); (b) `UpdateRouteTravel` starts the same taxi plan
             the step-level travel uses; (c) `BotMgr::ContinueTaxiAtMapBoundary` performs the *map
             change*, because a flight's spline ends at the map end and only the client's
             `CMSG_MOVE_SPLINE_DONE` continues it (`HandleMoveSplineDoneOpcode` reads the boundary
             off the flight generator and does `SetCurrentNodeAfterTeleport` -> `SkipCurrentNode` ->
             `TeleportTo`); the far teleport it starts is completed by `AcknowledgeTeleport` and the
             worldport handler's "flight fast teleport case" re-initializes the flight on the new
             map; (d) the plan watchdog no longer drops a plan that is demonstrably under way (a
             flight in the air, a cast in flight, a ride) - the 15-minute budget was killing a 965 s
             flight; (e) the route travel holds the route while the bot is still a passenger, so a
             step cannot issue a point move that would replace the flight generator (it owns the
             *active* movement slot).
             Verified live (Varien, human level 7, parked at Goldshire, Darkshore cursor):
             `Bot 'Varien' travelling to map 1 for guide '...Kalimdor\Darkshore (5-70)' by taxi: 1049 s (node 582 -> 26, 11 hop(s), 965 s in the air, fare 80182 copper, walk 22 yd to the master + 344 yd from the landing, approx path)`
             -> `step 0 boarded the taxi (11 hop(s), node 582 -> 26)` -> `taxi flight reached the map
             boundary; continuing onto map 1 at node 7 of path 2301 (the spline-done a client would
             send)` -> `arrived on map 1 for guide '...Darkshore (5-70)'; continuing the route
             there`. The fare is the core's own per-hop `TaxiPath.Cost` and truthfully steep
             (80 182 copper), so a poor bot's price for the same crossing is the boat.
             The *portal* landing is verified in the same session: a bot parked in the Stormwind
             portal room with a Thaldraszus cursor took `Portal to Valdrakken` (entry 620458, spell
             393590) and `landed on map 2444 at (248, -1065)` - the earlier "accepts the cast and
             never moves the bot" was the *manual probe*, not the portal (the spell has a cast time
             and ends in a far teleport, which the plan's phase 2 waits out before verifying the
             landing). Trap recorded for the next travel verification: a bot logged out *mid-flight*
             comes back flying (`characters.taxi_path` is restored by `Player::LoadFromDB` and
             ContinueTaxiFlight rebuilds the rest of the route) and the plan *waits* for that
             flight instead of boarding a new one, so clear `characters.taxi_path` first or you will
             watch someone else's flight for half an hour, as happened here.
bot guide:  2026-09-25: patch 0064 — **every compiled guide is a selectable route** (the coverage
             check's follow-up). The compiled data was nearly complete - 645 guides / 147 862 steps,
             **17 950 of 17 951** referenced quests present in `quest_template` (only 39989 missing),
             569 guides resolved to a world map from 426 zones, all eight step actions handled - but
             only **57 of the 645** guides were reachable as bot routes: `bot_guide_map` held just
             the 13 hand-authored race starter guides, and everything else had to come from Zygor's
             sparse `next=` chain (107 links). The band data was already compiled
             (`bot_guide_step.level_min`/`level_max` on 94 % of steps, `faction` on all of them, and
             Zygor's own `(<min>-<max>)` label on 86 guides' last key segment), so
             `local_sql_fixes/characters/2026_09_25_05_characters_bot_guide_map_bands.sql` derives one
             selection row per levelling guide (starters stay hand-authored) with
             `faction` from the steps - *ignoring* shared `Both` steps when deciding, because 15
             `Both`+`Horde` guides read as "any" and an Alliance bot handed a Horde zone guide skips
             every step of it as a faction variant - and `priority = min_level * 1000 + steps`, so
             the loader's existing `ORDER BY priority DESC` yields the band closest below the bot's
             level and then the *fullest* route (a side guide - a warfront extra, a follower, a
             questline - has tens of steps and cannot win a band by accident); the starter rows moved
             to their own tier `100000` so they still win levels 1-10. `BotGuideMgr::SelectRoute`
             walks the *candidates* now (two passes: in band on the bot's map, then in band with no
             resolved map - a map-less guide is a guess and must not outrank one known to be here -
             then the chain walk, then the first band match anywhere), and `Load` keeps them light
             (key + band + faction) with `LoadRoute` loading only the winner, so 622 candidates do
             not pull 147 862 steps into memory at startup (`Bot guide manager loaded 624 route
             candidate(s), ...`). Measured selectable guides per level band (band + faction, before
             the on-map filter): **292** (Alliance 12), **313** (Alliance 20), **308** (Horde 45),
             **47** (level 75) against the 57 that were reachable before. Verified live: `Halian`
             (level 1, human, no cursor) → `Human Starter` (185 steps); `Bruce` (level 12, map 0) →
             `The Cape of Stranglethorn (10-70)` (697 steps); `Havoctest` (level 20, blood elf,
             Kalimdor) → `Thousand Needles (15-70)` (823 steps); and all five pool bots resumed their
             persisted cursors unchanged (the cursor still wins over selection). Limitation recorded:
             Zygor's labels are wide (`Westfall (5-70)` vs `The Cape of Stranglethorn (10-70)` differ
             by *entry* level, not content), so within a band the fullest route wins and a cursorless
             bot can be handed a zone above its level; the sharper signal is not in this database -
             quest and creature levels are client `ContentTuning` DB2 data, `quest_template` has no
             level column, `RewardXPDifficulty` is a player-level tier spanning 0-7 in *every* zone,
             and `creature_template`/`creature_template_difficulty` carry no level either.
```

### The ledger names the gate, the row and the kind (2026-09-26, patch 0074)

`characters.bot_problematic_quests` is the quest-defect work list, and four things about it were
not honest. All four are fixed in patch 0074; the measurements and the verbatim log/SQL lines are
in `ROADMAP.md` item 56 (and `ROADMAP-done.md`).

* **`reward_rejected`** (new key) - a reward the core refused. `BotQuestMgr::SendQuestReward` now
  reports the reward choice it put in the packet, and `DescribeRewardRejection` replays
  `HandleQuestgiverChooseRewardOpcode`'s gates in its order with the core's own predicates
  (`Object::hasInvolvedQuest`, `Player::CanInteractWithQuestGiver`, `Player::CanSeeStartQuest`,
  `Player::CanRewardQuest`, plus the choice's validity), so the row's `detail` names the gate. The
  handler stays untouched: its refusals are silent `return`s, which is why the gate had to be
  reconstructed beside it. The gate real failures hit is a **stale ender**: the turn-in step carries
  no `npc_id`, so the controller falls back to the last NPC it talked to, and the requeue path jumps
  to the turn-in past the `talk <real ender>` step (fixing that controller choice is a follow-up).
* **Give-up rows** - `RecordObjectiveDefect` is the single writer for "this quest's objectives
  credited nothing" (`objective_unhandled` / `objective_no_credit`), shared by the step watchdog and
  both give-up paths. The rewind give-up had no watchdog behind it (it is only reached from a
  turn-in step), so it now writes the row itself; both give-up lines report the row they wrote
  ("the ledger row is '...'") instead of claiming the ledger has it. `BotQuestMgr::RecordProblem`,
  `BotMgr::RecordQuestProblem` (returns bool) and `BotMgr::HasQuestProblem` carry that answer,
  including the throttled-repeat case and the two refusal reasons below.
* **`DescribeTakeQuestGates`** now asks the core for the gates it used to hand-copy
  (`SatisfyQuestExclusiveGroup`, `SatisfyQuestDependentPreviousQuests` with its each-from-all
  branch, `SatisfyQuestDependentBreadcrumbQuests`, `SatisfyQuestTimed`, `SatisfyQuestDay/Week/
  Month/Seasonal`), so quest 26215's refusal names 26213/26214 and group -26213. A failed gate no
  data fix can satisfy still counts as a correct skip (`TakeQuestFailure::Structural`), so the
  ledger stays a work list rather than filling with cooldowns.
* **Auto-push guard** - `BotMgr::RecordQuestProblem` never records a quest with
  `Quest::IsAutoPush()` (the exact predicate of `ObjectMgr::_questTemplatesAutoPush`, roadmap item
  47), logging the refusal once per quest: those quests are handed out and completed by the core at
  login, with no guide step and no ender to be turned in at. Quest 55660 "Time Trials" is the case.
* **`problem_type`** - the new `bot_problematic_quests.problem_type` column (default `'quest'`) is
  written by that same writer (`RecordQuestProblem(..., problemType)`), so roadmap item 49 can
  record a dungeon defect through this table. The primary key, the table name and the readers are
  deliberately unchanged for now; extending the key and renaming (the table is no longer
  quest-only) is one later mechanical step together with `BotMgr::MakeProblemKey`
  (`sql/updates/characters/master/2026_09_26_01_characters.sql`).

### The finder offers the random pool again, and `GetLockedDungeons` stops asserting (2026-09-26, patch 0075)

`LFGMgr::LoadLFGDungeons` dropped all **67** `LFG_TYPE_RANDOM` records, so the dungeon finder had no
random category for any viewer (and Chromie Time's LFG timeline mask had nothing to filter). Patch
0075 ports the sibling fork's two-line policy difference; the measurements and the verbatim lines are
in `ROADMAP.md` item 52 and `ROADMAP-done.md` item 52.

* **The gate** (`LFGMgr.cpp:203`) - `if (dungeon->TypeID != LFG_TYPE_RANDOM && !sDB2Manager.GetMapDifficultyData(...)) continue;`.
  Every random row carries `MapID = -1` (the DB2 field is `int16`, so `LFGDungeonData::map` is
  `4294967295`) and `MapDifficulty.db2` has no row for it, which is why the whole category was
  dropped. Live: the loaded set went `store all 331 store random 0` → `store all 398 store random 67`
  (`db2 rows 1899 randomRows 67 randomRowsWithMapDifficulty 0`).
* **The guard is mandatory, not cosmetic** (`LFGMgr.cpp:1756-1764`) - `LoadLFGDungeons` inserts every
  loaded record into `CachedDungeonMapStore[0]`, and `GetLockedDungeons` walks
  `GetDungeonsByRandom(0)` calling `sInstanceLockMgr.FindActiveInstanceLock(guid, {dungeon->map,
  Difficulty(dungeon->difficulty)})`; that brace-init builds `MapDb2Entries`, whose
  `Map(sMapStore.AssertEntry(mapId))` (`InstanceLockMgr.cpp:74-76`) asserts in `DB2Store.h:82` and
  `ASSERT` is live here (no `PERFORMANCE_PROFILING`). So hunk 1 alone would abort the worldserver on
  any `CMSG_DF_GET_SYSTEM_INFO`/join from a session with `RBAC_PERM_JOIN_DUNGEON_FINDER`. The two
  `DisableMgr` lookups are wrapped with it (their `DISABLE_TYPE_MAP` branch dereferences
  `sMapStore.LookupEntry(entry)` without a null check, so `-1` stays out of them too) - the same
  single site the fork guards.
* **Where a random record *cannot* reach a map dereference** (audited, left alone): the
  areatrigger/coordinate block already exempts random (`:256`); `GetCompatibleDungeons`' own
  `MapDb2Entries` (`:844`) only sees the set `JoinLfg` passes, which expands a random category through
  `GetDungeonsByRandom` first, and no random row has `GroupID = 0`, so that lookup never returns the
  whole `[0]` set; `TeleportPlayer`/`GetDungeonMapId`/`FinishDungeon`/`inLfgDungeonMap` only see the
  concrete dungeon a finished proposal stored; `GetAccessRequirement(map, difficulty)` is a plain
  `_accessRequirementStore` lookup.
* **Verified live** on the 20-bot pool via a temporary read-only `.lfg probe|sysinfo|join|proposal|
  restore` command set (deleted before publishing, so patch 0075 is `LFGMgr.cpp` only): the
  `SendLfgPlayerLockInfo` path that used to abort returns (`… begin` / `… returned`) with
  `RestartCount = 0` and 20 bots online afterwards; a level-20 Dragonflight-timeline viewer is offered
  `{2350}` (plus `3143`, seasonal and `NOT_IN_SEASON`) and `2350` is **unlocked**; the lock map grew
  331 → 397 with **all 66 additions `type 6`** and **0 status changes / 0 disappearances for the 331
  ids present before**; a five-bot queue on `{2356}` yields `proposal id 4 dungeonId 2356 state 0
  players 5`.
* **The next blocker is data** (recorded, not fixed): `GetDungeonsByRandom(2350)` is empty because all
  11 group-172 records are dropped by the *areatrigger* step, not by this gate - `DBErrors.log` holds
  `Failed to load dungeon Neltharus (Id: 2356), cant find areatrigger for map 2519` and ten more,
  because this world DB has no `areatrigger_teleport` row for maps
  2451/2515/2516/2519/2520/2521/2522/2526/2527/2549/2569. `JoinLfg(bot, roles, {2350})` is therefore
  refused with `Result: 34` (`LFG_JOIN_NO_SLOTS`), while a category whose group *has* cache members
  queues normally (`{258}` → `stateAfter Queued`, `cache 31`). Roadmap item 49's next step needs those
  11 rows.
* **Re-verifying** needs a finder client (or a re-added probe) for the pool itself; the DB2 half is
  pinned by `dev-tools/wowdb2` (`find LFGDungeons --where TypeID=6` → 67 rows, all `MapID=-1`) and its
  tests, and the queue half by the note above.

### An item that starts a quest (2026-09-26, patch 0077)

The controller resolved two kinds of quest source: a creature (`creature_queststarter`) and, since patch
0052, a gameobject (`gameobject_queststarter`). It never resolved the third kind the core supports - an
**item**, whose `Item::hasQuest` is `GetTemplate()->GetStartQuest() == questId`
(`ItemTemplate::GetStartQuest()` = `ItemSparse.StartQuestID`) and which the accept handler resolves
through `TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT | TYPEMASK_ITEM` exactly like the other two. Quest 26353
("Captain Sanders' Hidden Treasure") has no creature and no gameobject starter at all - item 1357 is the
only thing that starts it - so the controller recorded `no_starter` for it (four race/class rows, 37
hits) and the whole Captain Sanders chain behind it recorded `prereq_missing`. 20 of the 35 accept steps
in the Eastern Kingdoms guides that have no creature and no gameobject starter are of that shape, and
**1754 quests of this client build are item-started**.

* **`BotGuideMgr::GetQuestStarterItem`** - the reverse map (`_questItemStarters`, quest -> item entry),
  built in one pass over the loaded item templates' `StartQuestID` (this branch has no
  `world.item_template`; the data is the client's `ItemSparse.db2`) and reported by the loader
  (`... 1754 item starter(s)`). Lowest entry id wins when a quest has several starter items.
* **`BotQuestMgr::UseItemQuestSource`** - bags first: `Player::GetItemByEntry` finds the carried item and
  the same synthetic `QuestGiverAcceptQuest` packet the creature/gameobject sources drive is sent with the
  **item's guid**, so every core check stays in play. Does not carry it? Then the item is a *hunt*, not a
  defect: the `collect` step's own drop-source machinery (`creature_loot_template` -> creature entries ->
  kill and loot; else a gameobject's loot table), restricted to the rows the core can roll for a player
  who is **not** on the quest (`QuestRequired = 0`) - `LootItem::AllowedForPlayer` skips a
  `QuestRequired = 1` row for such a player, and an accept step is by definition in that position.
* **The item is consumed on accept** - `Player::AddQuestAndCheckCompletion`'s `TYPEID_ITEM` branch
  destroys the item that started the quest unless it is one of the quest's ITEM objectives or equals
  `SrcItemId`. Both are false for 26353, so a bot that accepts from a carried map loses it, exactly as a
  client's right-click would. Observed live, not worked around.
* **`DoAccept` falls through to it** - `itemEntry` is resolved next to `goEntry`, and a *guessed* giver
  (the guide's approximate `npc_id`, or `state.LastInteractNpcId` left over from the last `talk` leg,
  when the quest has no `creature_queststarter` relation) no longer ends the step: the gameobject/item
  branch takes over instead of walking to a point where no creature of that entry exists. A quest with a
  real creature relation keeps the old behaviour.
* **The ledger says which source and why** - `DescribeMissingStarter` now reads "no
  creature_queststarter row, no gameobject_queststarter row and no item whose StartQuestID is this
  quest", and `DescribeItemQuestSource` names the item plus the reason it could not be used (carried but
  the core refused / every loot row needs the quest / no drop source at all). The successor-skip test
  that calls a prerequisite "unobtainable" now also asks `GetQuestStarterItem`.

Verified live (2026-09-26, quest 26353, `bot_guide_step` route index 205): `Everard` carried item 1357 and
`Bot 'Everard' accepted quest 26353 from item 'Captain Sanders' Treasure Map' (entry 1357, quest level
25, bot level 25)`, turned it in at gameobject **35** (`Captain's Footlocker`), accepted **26354** there
and carried on to 26355/26356; `Trailbot` did **not** carry it and first hunted the map (`hunting 'Murloc
Tidehunter' (entry 127) for item 1357 of quest 26353`, then `looted 'Murloc Tidehunter' (entry 127)`,
then the same accepted-from-item line). The ledger's four `no_starter` rows for 26353 (18/11/7/1 hits)
did not grow while three bots ran that step. The negative control - quest **13661**, no source of any
kind - still records `no_starter`, now with the three-table wording. The one case deliberately *not*
hunted: item **58117** (quest 26296) has exactly one loot row and it is `QuestRequired = 1` (the item can
only drop for a player already on the quest it starts), so its row now says that instead. Full evidence:
*ROADMAP-done.md* -> "Shipped: item 54"; patch **0077**.

### Client-side confirmation of patch 0075 (2026-09-26)

The random-category pool is now visible in a real client: on a level-90 character with no Chromie Time
timeline the Dungeon Finder lists `Random Dungeon (Midnight)`, the three `Random Heroic (Midnight...)`
entries and the three Timerunning (Legion) entries **enabled**, with `Random Dungeon (Dragonflight)` /
`Random Heroic (Dragonflight)` greyed as *"Your level is too high"* (their band is 10..70) and other
out-of-band expansions greyed too. Before patch 0075 the window showed no random entry at all, because
`SendLfgPlayerLockInfo` builds `LfgPlayerInfo.Dungeon` only from `GetRandomAndSeasonalDungeons`, which was
empty for every level and timeline. The same session shows no assert (the `dungeon->map != uint32(-1)`
guard) and `RestartCount = 0`. Two modern LFG opcodes remain unanswered -
`CMSG_LFG_LIST_GET_STATUS`, `CMSG_REQUEST_LFG_LIST_BLACKLIST` (the newer LFG list UI, Follower Dungeons
included) - and `SMSG_SET_CTR_OPTIONS` is a disabled opcode in this client build, so the CTR block is not
delivered. The two opcodes are item 49 scope.
