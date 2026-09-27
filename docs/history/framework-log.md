# Framework log (archive)

Moved out of `AGENTS.md` / `ROADMAP.md` on 2026-09-26 (user-approved housekeeping) so the
files an agent loads on every task stay current and short. **Nothing was edited**: the text is
verbatim, in its original order, and is the record of *how* each decision was reached rather
than the current behaviour. For the shipped-item record with designs, evidence and patch
numbers, use [`../../ROADMAP-done.md`](../../ROADMAP-done.md); for the current state,
[`../../AGENTS.md`](../../AGENTS.md); for open work, [`../../ROADMAP.md`](../../ROADMAP.md).

---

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
|`step_kills_bot`|`UpdateBot` (the counter is incremented by `OnBotResurrected`)|a step whose content killed the bot three times (`DEATH_GIVEUP_COUNT`) with no objective progress in between. `BotAI::HandleCorpseRecovery` revives a dead or ghost bot at full health after ~4 s, and the resurrection used to hand the interrupted step a fresh watchdog budget every time - so a step the bot cannot survive refreshed the very timeout that was supposed to end it: die, revive, walk back, die, forever, with no advance and no row (four level-15/16 bots on Duskwood step 186, 2026-09-27). The `detail` carries the death count; the resurrection still refreshes the budget for the first three deaths, past that the step's own timeout governs again|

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

### A queued role now takes its specialization (2026-09-27, roadmap item 94)

The user's report ("Garth, the warrior tank, seems to be still in a DPS spec") was a *missing mechanism*, not
a rotation bug: a bot never picked a specialization, so it kept `ChrSpecialization`'s pre-spec `Initial`
entry (warrior 1446) and ran the class default rotation from `bot_rotation_spec` (Fury). The role -> spec
map is now derived in `BotRotationMgr::GetRoleSpec` from the same `ChrSpecialization.db2` rows
`BotLfgMgr::AllowedLfgRoles` builds the class-capability mask from (the role bit is literally
`1 << (spec->GetRole() + 1)`), preferring the class default for a tie and skipping a spec with no compiled
rotation - so a class that cannot fill a role has no entry by construction and no second table can drift from
the capability table. `BotRotationMgr::ApplyRoleSpec` applies it through the core's own spec-change path
(`Player::ActivateTalentGroup`; there is no `Player::SetSpecialization` on this branch), which learns the
spec kit, then teaches the new spec's compiled rotation spells - **spec + kit first, rotation selection
second**. `BotLfgMgr::UpdateBot` calls it once per tick for the role the finder holds (or the exact role the
manager queued), which is why no role means no respec, and a bot below level 10 keeps the class baseline.

Three things were **checked rather than assumed**, and all three changed the design:

* **The core has no cast-time spec gate.** The only spec verdict in `Spell::CheckCast` is
  `SPELL_FAILED_NO_SPEC` for the `SPELL_EFFECT_TALENT_SPEC_SELECT` effect itself (`Spell.cpp:6631`). The gate
  is *knowledge* - `LearnSpecializationSpells` (`Player.cpp:30736`) learns only the active spec's
  `SpecializationSpells` and `RemoveSpecializationSpells` (`Player.cpp:30754`) strips every other spec's - so
  teaching the rotation's spells is what makes the role's kit exist. In this client build the warrior
  `Initial` spec has **1** such row, Protection **16** (Defensive Stance 71, mastery 76857, Devastate 20243,
  ...), none of which is in any SBA list. Two corollaries measured live: a level-7 warrior (no spec at all)
  casts Shield Slam `23922` from the class baseline, and Shield Slam/Devastate/Revenge cast with **no shield
  equipped** because `Player::HasItemFitToSpellRequirements` waives an armor/shield requirement for any
  non-passive spell that carries an aura effect (`Player.cpp:26292-26296`).
* **The gear advisor needed no change**: `BotGearMgr::GetGearSpec` already returns
  `sBotRotationMgr->GetRotationSpec(bot)`, so the spec change moves a bot to `bot_gear_ruleset` spec 73
  (`PROTECTION-TANK`, `bot_gear_itemtype_weight` spec 73: `PLATE`/`SHIELD` 1, `MAIL`/`LEATHER`/`CLOTH` -27)
  by itself.
* **A pinned bot must not be moved.** `.bots rotation <bot> <spec>` (`character_bot_rotation`) is read before
  the primary specialization by `GetRotationSpec`, so `ApplyRoleSpec` leaves a pinned bot's specialization
  alone (one INFO line) rather than pair a spec with a rotation the operator did not ask for.

Verified on a slice stack (`slice/rolespec`, dungeon 2356): `as Tank` -> Protection 73 and
`as Healer` -> Mistweaver 270 / `as Dps` -> Fury 72 / Shadow 258, the tank casting `23922`/`20243`/`6572`
inside Neltharus; a restart + relogin keeps the specs with no role; the pin beats a tank seat; the unseated
bots and a level-7 warrior are untouched; the mage's line in the derived map is `8:Dps->frost` only. The
world DB has **no** spawn on map 2519, so one throwaway spawn was added to observe the in-instance cast
(`stacks/rolespec/experiment-instance-mob.sql`). Full section: *AGENTS.md* -> "The specialization a queued
role needs"; patch **0111**.


### A spawn-less MONSTER objective credited by an object (2026-09-27, roadmap item 99)

The second `objective_no_credit` mechanism implemented, after 26209's priced gossip: **quest 26736 "Spared from
Madness"** credits three `QUEST_OBJECTIVE_MONSTER` rows (266964/266965/266966 -> the caged prisoners
43921/43920/43919, none of which has a spawn anywhere) through a **gameobject click**, and both halves of that
were missing.

The *route* half explains why the shape is common: Zygor's own step is `click Kurzen Cage##4154` followed by the
three `Rescue ... |q 26736/N |goto ...` lines, and `tools/guide-compiler/compile_guides.py` has no
gameobject-click verb - the `##<id>` is captured nowhere, the line becomes an `objective` record with no
quest/target/map and the drop rule (`:364`) throws it away, so the compiled step keeps only the coordinate.
Across the 26 Zygor levelling guides that is **3 702** dropped lines naming 1 364 quests, 703 of them with a
MONSTER objective and 660 with one whose entry has no spawn and no KillCredit mapping; only 14 of the 537
objects that still exist are already scripted (the whole DB holds 73 scripted gameobjects), so the class is
mostly missing *world data*, not missing code. The limitation and its numbers are in the compiler's README.

The *controller* half is `BotQuestMgr::CreditGameObjectDeliveredObjective`, called from `DoHint` right after the
gossip path (which keeps its precedence; no scripted gameobject stands within 60 yd of 26209's four homeless
NPCs, checked on the live DB): a step whose quest has a spawn-less MONSTER objective, once the bot stands on the
step's own guide point, uses the nearest scripted gameobject (`AIName == "SmartGameObjectAI"` or a `ScriptId`)
within 60 yd of that point - `GameObject::Use`, the call `HandleGameObjectUseOpcode` makes for a client's click -
and lets the object's own script credit. The in-range test is the core's own
`GameObject::IsWithinDistInMap` (the display box expanded by the type's interaction distance), not a sphere
around the object's origin: a fixed 4 yd radius had the bot oscillate 5-7 yd short of the cage and never click.
Nothing is credited directly: a use that moves no objective sets `State::ObjectiveCreditStalled` and the step
ends, so a quest whose object has no credit script still records the same honest `objective_no_credit` row, with
the reason now named in the log (`no scripted gameobject within 60 yd of the objective point ... missing from this
data`).

The *data* half is `local_sql_fixes/world/2026_09_27_01_world_quest_26736_kurzen_cage.sql`: the cage
(`gameobject_template` 204828 "Kurzen Cage", one spawn at the compound, exactly the guide's coordinate) had an
empty `AIName`, so `SmartAIMgr` refused every row for it, and nothing credited the objectives. The file sets
`AIName = 'SmartGameObjectAI'` and adds three `smart_scripts` rows - `SMART_EVENT_GOSSIP_HELLO` (64) filter 1 (the
`GameObject::Use` path, not the spell-click `OnReportUse`), `SMART_ACTION_CALL_KILLEDMONSTER` (33) for
43921/43920/43919 and `SMART_TARGET_ACTION_INVOKER` (7) - so the one click credits all three, which is what the
quest's own notes describe. The prisoners keep their missing spawns on purpose: they are the *credit* targets and
the controller gates this path on "no spawn anywhere", so spawning them would switch the bot to the kill path
against a friendly NPC.

Verified in the `nocredit26736` stack (bot `Levelbot`, guid 9, human warrior 25; route Northern Stranglethorn
index 61 seeded by SQL, position at the cage, quest 26736 INCOMPLETE at 0 objectives): **before** - the ledger row
with the three rewinds (`occurrences` 3 -> 4, `2026-09-27 07:01:36`, `objective total 0 at the give-up after 3
rewind(s); objective 266964 (creature 43921) has no spawn anywhere ...`), the bot 0 yd from the guide point;
**code only, no data** - the new path fires, logs `no scripted gameobject within 60 yd of the objective point for
quest 26736 (its MONSTER objective has no spawn, so the interaction the guide names is missing from this data)`,
and still gives up (row -> 7, quest INCOMPLETE - no credit was faked); **code + data** (`AIName` + three
`smart_scripts` rows, applied by the worldserver's auto-updater - `world.updates` row
`2026_09_27_01_world_quest_26736_kurzen_cage.sql`):

```
Bot 'Levelbot' step 61 (objective) quest 26736: no gossip NPC with a priced option within 60 yd of the objective point for quest 26736
Bot 'Levelbot' used gameobject 'Kurzen Cage' (entry 204828) for quest 26736 (its MONSTER objective has no spawn)
Bot 'Levelbot' credited the spawn-less objective of quest 26736 with gameobject 'Kurzen Cage' (entry 204828): objective total 0 -> 3
Bot 'Levelbot' step 76/310 (turnin) quest 26736 npc 0: guide point (-11298, -207) is 456 yd away
```

and after the bot's save, `characters.character_queststatus_rewarded` holds `(9, 26736)` - the quest was turned
in, so the successor 26737's cascade no longer happens.

### The Zygor `click <gameobject>##<id>` step (2026-09-27, roadmap item 103, compiler half)

Item 99 fixed **one** object-delivered objective by hand (26736's Kurzen Cage: world data plus the controller's
proximity path). This half makes Zygor's `click <gameobject>##<id>` line survive compilation, so the class behind
that one quest - 703 quests with a MONSTER objective, 660 of them spawn-less - can be credited without a per-quest
workaround.

The *compiler half* (`tools/guide-compiler/compile_guides.py`): `click` is its own verb now, emitting the new
`bot_guide_step.gameobject_id` column (mirroring patch 0040's `item_id`; the `use` action names an *item*, so
overloading `ItemId` with a gameobject entry would make the controller guess which it holds). Two details make the
step usable:

* **the block context** - a Zygor block is one objective (`click Kurzen Cage##4154` / `|tip Upstairs ...` /
  `Rescue Berrin Burnquill |q 26736/1 |goto Northern Stranglethorn/0 56.5,20.3`), and the click line carries
  neither the quest nor the point, so the step takes the block's first `|q <quest>/<n>` and its first `|goto`;
* **resolving Zygor's own id** - 333 of the ids the levelling guides name exist in no `gameobject_template` row,
  and `click Kurzen Cage##4154` means gameobject 204828 (4154 is a *creature* template here), so the id is used
  when the world has it and otherwise the line's own *name* when exactly one gameobject carries it (98 of the
  4 547 steps came in that way). A stale id with no unique name keeps the meaning it had before - an `objective`
  step walking to its own point - and the 672 of those are the compiler's own stale-id count. `click` lines with
  no `##<id>` at all (`click Soulwell`, 6 324 of them) are deliberately unchanged: that is a wider change than
  this one, which is about the `##<id>` lines.

```
$ tools/guide-compiler/compile_guides.py --client client/_retail_ --out /tmp/gr-new --coverage --sql
gameobject index: 83006 entries
parsed 841 guides / 152325 steps -> /tmp/gr-new/routes.jsonl
top actions: talk=40913, objective=30366, accept=24437, turnin=23970, kill=15177, collect=8077, use=4638, click=4547, cast=200
click lines: 4547 steps (by id 4449, by name 98, unchecked 0), 672 stale id(s) and 7548 line(s) without one (kept as objective steps, or dropped when they carried nothing else)
```

against the same run of the previous compiler: **147 862 steps** with `objective=30450` and no `click` action at
all, i.e. +4 463 steps, of which 84 are click lines that used to compile as `objective` and 4 379 were dropped
outright. The 4 547 steps carry 2 439 distinct gameobjects: 1 101 spawned somewhere in `world.gameobject`, 1 338
template-only, 81 with an `AIName`/`ScriptName`. 647 quests behind them have a spawn-less MONSTER objective; 111
distinct spawned objects serve those (18 scripted - item 99's shape - and 93 not).

The *runtime half*: `BotGuideStep::GameObjectId` + `BotGuideAction::Click` (`BotGuideMgr`, the same
`CHAR_SEL_BOT_GUIDE_STEPS` with one more column), and `BotQuestMgr::DoClick`: the bot walks to the object - the
step's own point first, else the object's own spawn from `world.gameobject` (a new `FindGameObjectSpawn`, the
twin of `FindCreatureSpawn`) - and uses it, through the two paths a spawn-less-objective step already takes,
aimed at the entry the guide names: `CreditGameObjectObjective(questId, goEntryHint)` (the object's `Use`, then
`Player::KillCreditGO` scoped to that entry) and `CreditGameObjectDeliveredObjective` (the exact object, no
proximity guess, no "must be scripted" filter, and - when the object's use credits nothing - the core's own
`Player::KilledMonsterCredit(entry, go guid)` per incomplete spawn-less MONSTER objective, which is where a
`SMART_ACTION_CALL_KILLEDMONSTER` row ends and what the 93 unscripted objects need). A step whose entry is in no
`gameobject_template` row is skipped with a reason (`the gameobject a `click` step names (entry N) does not exist
in this world's data; skipping the click`), and an object the world never spawns logs
`no gameobject N within 120 yd of the guide point ... ('click' step's object is not spawned here)` and falls back
to the step's own hint handling: neither stalls a step. `Click` joins `objectiveLeg`, the objective step budget,
the timeout give-up (`objective_no_credit`) and the three rewind scanners, so a click step that cannot credit is
recorded exactly like the objective step it replaces.

Verified in the `clicksteps` stack (worktree `slice/clicksteps`, bot `Levelbot` guid 9, human warrior 25; route
"The Cape of Stranglethorn (10-70)" seeded by SQL, position on the Bloodsail deck, quest 26633 "Swabbing Duty"
INCOMPLETE at 0 objectives; its objective 43511 "Deck Stain" has no spawn anywhere and its Mop 204422 is
unscripted - a Kurzen-Cage-shaped quest where the *data* half already exists):

```
BEFORE = the old route (no click step): the step is index 252, an `objective`
Bot 'Levelbot' step 252/364 (objective) quest 26633 npc 0: guide point (-14948, 354) is 38 yd away
Bot 'Levelbot' step 252 (objective) quest 26633: no gossip NPC with a priced option within 60 yd of the objective point for quest 26633
Bot 'Levelbot' step 252 (objective) quest 26633: no scripted gameobject within 60 yd of the objective point for quest 26633 (its MONSTER objective has no spawn, so the interaction the guide names is missing from this data)
Bot 'Levelbot' step 252 (objective) quest 26633: objective hint reached, nothing left to credit
Bot 'Levelbot' step 258 (turnin) quest 26633: objectives still pending (objective total 0)
Bot 'Levelbot' retrying quest 26633 objectives (step 252, objective, attempt 3)
Bot 'Levelbot' giving up on quest 26633 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
```
with `characters.bot_problematic_quests` -> `(26633, objective_no_credit, step 258, occurrences 1, 2026-09-27 07:42:03)`.

```
AFTER = the re-imported route (click step index 260, carrying quest 26633 / objective 1 / 204422 / 44.46,92.43)
Bot 'Levelbot' step 260/382 (click) quest 26633 npc 0: guide point (-14948, 354) is 31 yd away
Bot 'Levelbot' step 260 (click) quest 26633: walking to gameobject 'Swabbie's Mop' (entry 204422) to click for quest 26633 (18 yd away)
Bot 'Levelbot' used gameobject 'Swabbie's Mop' (entry 204422) for quest 26633 (its MONSTER objective has no spawn)
Bot 'Levelbot' credited spawn-less objective 43511 of quest 26633 by using gameobject 'Swabbie's Mop' (entry 204422)
Bot 'Levelbot' credited the spawn-less objective of quest 26633 with gameobject 'Swabbie's Mop' (entry 204422): objective total 0 -> 1
Bot 'Levelbot' skipped 1 already-satisfied step(s), now at 261/382
Bot 'Levelbot' step 268/382 (turnin) quest 26633 npc 0: guide point (-14926, 354) is 0 yd away
Bot 'Levelbot' turned in quest 26633 (quest level 26, bot level 26, 3600 xp)
```
and `characters.character_queststatus` -> `(9, 26633, 1)` (COMPLETE) -> `character_queststatus_rewarded` -> `(9,
26633)`, i.e. the objective credited and the quest was completed *and turned in* (the step the click replaced,
index 262, was skipped as satisfied - 1 step, exactly the one the click just did). The next step of the same deck
group is profitable evidence too: `step 269/382 (click) quest 26635` walked to `Bloodsail Cannonball` (204433)
and logged `clicked gameobject 'Bloodsail Cannonball' (entry 204433) (no objective of quest 26635 credited by
it)` - 26635's objective is an ITEM one, so nothing was credited and the step advanced - and the sibling `collect`
step then looted the cannonball for item 59151 as it always did.

**Negative controls.** The plain `objective` step the click step does *not* replace (the same quest/quest line at
index 262) still walks to its coordinate and stalls byte for byte as before - the click step is additive, not a
replacement of the objective handling:

```
Bot 'Levelbot' resumed guide route '...The Cape of Stranglethorn (10-70)' at step 262/382
Bot 'Levelbot' step 262/382 (objective) quest 26633 npc 0: guide point (-14948, 354) is 156 yd away
Bot 'Levelbot' step 262 (objective) quest 26633: no scripted gameobject within 60 yd of the objective point for quest 26633 (its MONSTER objective has no spawn, so the interaction the guide names is missing from this data)
Bot 'Levelbot' step 262 (objective) quest 26633: objective hint reached, nothing left to credit
Bot 'Levelbot' step 268 (turnin) quest 26633: objectives still pending (objective total 0)
Bot 'Levelbot' retrying quest 26633 objectives (step 262, objective, attempt 1)
```

and an object the world cannot produce is *skipped with a reason*, never held: two `click` rows planted on the
same deck (one naming an entry no `gameobject_template` has, one naming 204587 "Narkk's Handbombs", a template
with zero spawns - the shape 2 653 of the 4 547 compiled click steps have):

```
Bot 'Levelbot' step 263/384 (click) quest 26633 npc 0: guide point (-14948, 354) is 156 yd away
Bot 'Levelbot' step 263: the gameobject a `click` step names (entry 99999999) does not exist in this world's data; skipping the click
Bot 'Levelbot' step 264/384 (click) quest 26633 npc 0: guide point (-14948, 354) is 0 yd away
Bot 'Levelbot' step 264 (click) quest 26633: no gameobject 204587 within 120 yd of the guide point for quest 26633 (`click` step's object is not spawned here)
Bot 'Levelbot' step 264 (click) quest 26633: objective hint reached, nothing left to credit
Bot 'Levelbot' retrying quest 26633 objectives (step 264, click, attempt 3)
Bot 'Levelbot' giving up on quest 26633 after 3 rewind(s) with no objective progress ... the ledger row is 'objective_no_credit'
```

(the rewind target there is the *click* step itself - `Click` is in `RewindToQuestObjectives`' set - and the
quest's give-up row names the objective it could not deliver: `objective total 0 at the give-up after 3
rewind(s); objective 254477 (creature 43511) has no spawn anywhere and no creature_template names 43511 in
KillCredit1/KillCredit2, so nothing can credit it`). The slice's ledger held 45 `objective_no_credit` rows before
these runs and 46 after: the one new row is 26633's, written only by the run that deliberately took the click
step out of the path - with the click step in place the quest credits and is turned in, and no row is written.


### A step whose targets the core resolves above the bot (roadmap item 101, `StepLevelGuard`) - the premise did not survive measurement

`Bot.Questing.MaxTargetLevelDelta` (default `3`) makes `BotQuestMgr::UpdateBot` refuse a kill/collect/objective
step whose *target creatures* the core resolves more than that many levels above the bot, before the walk-in and
the first attack (`step_kills_bot` stays the last resort). Two decisions the item left open, and why:

* **the level compared is the level the core fights at for this bot**, not the spawn's own level. `Creature::SelectLevel`
  sets a scalable creature's level to its band's *max* (`ScalingLevelMax`), so **every** creature of a 10..30 zone is
  created at level 30 - a guard on that number would refuse the whole zone to every bot below level 30. The guard
  instead resolves `Creature::GetLevelForTarget`'s number: the target's `ContentTuning` band, redirected by the bot's
  own `CtrOptions` flags, clamped into the bot's level (`BotGuideMgr::ResolveTargetLevelFor`, the item-97 data; a live
  spawn at hand answers with the core's own `GetLevelForTarget`).
* **skip, not defer**: route deferral exists at *guide* granularity (item 97's content check, `ResumeRouteCursor`),
  and a per-step deferral would have to leave the cursor on a step the bot cannot execute and re-select a route that
  selection would hand back (the guide's own band contains the bot) - a loop, with no scheduler to come back at
  level N. A refusal gives the quest up for the route pass (new ledger reason **`step_target_too_high`**, its steps
  skipped as a unit exactly like the death path) and skips any non-objective step.

**The item's premise is refuted, with the core's own numbers.** `.bots scaling <bot> <other> 937` (a live Kurzen
Jungle Fighter, the mob from the item's log line):

```
Creature 'Kurzen Jungle Fighter' (entry 937, ...): spawn level 30, content tuning 18 of the spawn, and per viewer:
  'Furybot' level 20, Chromie Time df (record 16, mask 0x200), flags[0] 1, sees the spawn: yes, attacking it: yes
    spawn tuning 18 -> viewer tuning 3011, band [10..90] -> level 20, hp x0.549, dmg x0.533, armor x0.871, base kill XP 115
  block for 'Furybot' (25 bytes): ... decoded: Level 20, EffectiveLevel 20, ScalingLevelMin 10, ScalingLevelMax 90, ScalingLevelDelta 0
```

and every one of the **2,651** `attacking` lines in the live log shows `for this bot <N>` with `N == bot level`
(±1), *including* the killer mobs (`Mor'Ladim` forbot 17/bot 17, `Zanzil Hunter` 17/17, `Bone Chewer` 16/16). The
absolute level 30 is the *unredirected* band's max; for a Chromie Time viewer the conditionally redirected record
(`tuning 18 -> 3011, band [10..90]`) contains the viewer, so the clamp yields the viewer's own level - and, per the
payload dump, that is the level the client is told about too. Item 45's per-viewer scaling (patch 0073) is working;
what remains of the "empty flags" is the *spawn's own* field pair, which is only the fallback for a viewer whose
redirected tuning has no DB2 record.

Consequences, measured:
* **the guard is inert for a Chromie-Time bot** (the era redirect makes every open-world tuning contain it) - and
  `Bot.ChromieTime.Expansion`'s policy (patch 0066) puts every level-10+ bot into an era, so for this pool the guard
  is a safety net, not a fix: `.bots chromietime <bot> off` is immediately undone by the policy (`Bot 'Kuthbert'
  entered Chromie Time 5 (cata) at level 10`).
* **the live `step_kills_bot` rows are not a level gap at all**: the four Duskwood/NST/Cape guides are uniformly
  band 10..30 (`ContentMin == 10` from `quest_template`/`creature_template_difficulty`; the region's creature steps
  top out at band max 30, and no EK guide has a step above that), so nothing in them is above a level-15 bot. Their
  real shape is a solo bot losing to *elite/rare or packed* content at its own level - `Mor'Ladim` (entry 522,
  Classification 1 = elite, `DamageModifier 2.4`, `HealthModifier 3`) and `Sin'Dall` (729, `HealthModifier 3`) are
  the two the ledger names - which no level threshold can catch and which the item-90 death counter already ends.
  A guard that *would* fire on them has to key on `Classification`/`DamageModifier`/`HealthModifier` (or on the
  pack the bot pulls), not on level: that is the trade to put to the user, together with item 45.

## Session 11 - the finder/role/party campaign (2026-09-27, patches 0086-0111)

One human test session became the largest sprint in this project: ~26 items, all landed, deployed and hash-verified on the
live stack (23 bots). The per-item record with evidence is in `ROADMAP.md` (items 86-111); this is the narrative.

**The finder works end to end with a human and four bots.** The group join's role check is answered for a human's party
(`FitRoleCheckRole` seats the party the way `QueueParty` seats its own and validates the result against the finder's own
`CheckGroupRoles` before answering), the bots accept the proposal, the **entry gate is now checked before the group forms**
(`097bb42301`), and the party teleports in. Two role encodings must not be confused:
`SMSG_LFG_UPDATE_STATUS.RequestedRoles` is a requested-roles **mask**;
`SMSG_LFG_PROPOSAL_UPDATE.Players[].Roles` is a **0-based id** (`LFG_ID_TO_ROLES = {DAMAGER,TANK,HEALER}`). Sending the id
where the mask belongs renders a healer's buttons as *tank* (`37a3816337`).

**In-instance party behaviour**: followers follow the party's **real player** whatever their goal (`06bff90ec6`), each in
its own slot of the rear arc (`d9573c9d61`; the chase *tolerance* was the culprit, not the angle), assisting exactly three
things and nothing else (`a034a408d1`, so it cannot pull), holding under `Bot.Assist.ThreatCeiling`/`ThreatCeilingAoe` when
the anchor is a real player, and healing the party tank-first (`BotRotationTarget::PartyMember`, `Bot.Heal.*`) - which
required *authoring* the heal list, because the compiled SBA data ships **no heal button at all** (`HEALER_STEPS` +
`local_sql_fixes/characters/2026_09_27_00_characters_bot_rotation_healer.sql`).

**Roles drive specs and gear**: `BotRotationMgr::GetRoleSpec` derives the spec from `ChrSpecialization.db2` (matching with
literally the expression `AllowedLfgRoles` builds its mask from), applies it with **`Player::ActivateTalentGroup`** - there
is no `Player::SetSpecialization` on this branch - and teaches the spec's spells *before* selecting its rotation
(`b9b9cd2623`). Gear follows: the sell rule keeps an item that is an upgrade for the current spec **or any spec the class
can be seated in**, and `ProvisionRoleSet` gives a seated bot its set (`8da9334e53`).

**Questing quality**: route selection honours the content's real level via `ContentTuning` (`a88aac8edb`; Zygor's labels
lie - `Stormsong (10-70)` is 30-60); an over-levelled step target is refused before engaging
(`Bot.Questing.MaxTargetLevelDelta`, `step_target_too_high`); a bot prefers an **isolated** spawn and holds off a packed
fight (`Bot.Questing.MaxEngageTargets`/`EngageDensityRadius`); it retreats from a losing fight (`Bot.Retreat.*`); 3 deaths
at a step give the quest up (`step_kills_bot`); and a step walks on a **travel** budget while interacting on its own
(`Bot.Questing.TravelTimeout`, `objective_unreachable`, `8a72067468`). The given-up set is **route state** persisted with
the cursor (`character_bot_route.giveups`) - a per-session set re-pays on every relog, which the pool's reconcile loop
does constantly (`d83a5146d1`).

**Data the controller now understands**: a gameobject quest giver/ender; a Zygor `click <gameobject>##<id>` step
(`bot_guide_step.gameobject_id`, 4 547 live); a spawn-less MONSTER objective credited by the object the guide clicks
(`3d129f798e`); a quest item created by a spell whose summoned caster had no AI (`92c643a2b6` + world SQL); and the
subtlety that a **quest-bound item** is credited by `StoreNewItem` (which then returns `nullptr`), so the objective
completes with **zero `item_instance` rows**.

**Operational traps that cost real time (now rules)**: a **duplicate key in `configs/worldserver.conf` is a FATAL startup
error** (check before appending; run the whole-file duplicate check; slices declare keys in the `.dist` only); a
**long-running read on the live DB blocks DDL** (a stale 8-hour `SELECT` held a metadata lock on `bot_guide_step` and
stalled a startup 9 minutes - read `information_schema.processlist` for `Waiting for table metadata lock`);
**`dev-loop.sh` deploys binaries, not `sql/`** (a new `sql/updates/` file needs `--sql`, else
`Could not prepare statements of the <db> database` crash-loops the server; `local_sql_fixes/*` are bind-mounted and
exempt); **`docker compose up -d --force-recreate` discards dev-loop's deploys** (verify identity by md5); and a console
helper piped into `docker attach` must not let `timeout`'s SIGTERM reach the server (shutdown asserts read like crashes).

## Session 12 progress snapshot (2026-09-27) - what the pool actually did

Measured on the live stack while 23 bots quested the Zygor routes in the `cata` timeline:

- **23 bots online, average level 23.3, 1 864 quests rewarded** in total. The leaders: `Levelbot` 31/122,
  `Everard` 30/128, `Morlune` 30/103, `Furybot` 29/116, `Botwarrior` 29/106, `Alden` 28/108, `Jonah` 25/114,
  `Trailbot` 25/116. (`Havoctest` level 60 is the hand-levelled test demon hunter left in the pool.)
- The ledger's **live** write rate over 20 minutes: `step_kills_bot` 18, `prereq_missing` 6,
  `objective_no_credit` 4, `no_drop_source` 3, `quest_declined` 1 - i.e. the deaths are the remaining live pressure,
  which is what item 118 targets.
- Ledger totals at the same moment: 351 open rows, down from 612 at the previous hand-off (`prereq_missing` 414 -> 207,
  `objective_no_credit` 92 -> 34 after items 112/113 classified and closed them).
