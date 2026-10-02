# Framework log (archive)

Moved out of `AGENTS.md` / `ROADMAP.md` on 2026-09-26 (user-approved housekeeping) so the
files an agent loads on every task stay current and short. **Nothing was edited**: the text is
verbatim, in its original order, and is the record of *how* each decision was reached rather
than the current behaviour. For the delivered items - one line and the artifact each - use
[`../../ROADMAP-done.md`](../../ROADMAP-done.md); for open work,
[`../../ROADMAP.md`](../../ROADMAP.md); for the current state,
[`../../AGENTS.md`](../../AGENTS.md).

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

**Correction 2026-10-02 (roadmap item 237) — the resolved tuning in the table above is the BUG's
output, not the declared one.** `DB2Manager::GetRedirectedContentTuningId` tests
`flag & redirectFlag[block]` with `flag = RedirectEnum % 32` — the *bit index* used as a *mask* — so
an index-0 row can never fire (`0 & x == 0`) while an odd index fires whenever any of its bits is set.
The index-0 rows are exactly the ones that target a Chromie-Time expansion tuning: all **129** rows
whose target is `UIChromieTimeExpansionInfo`'s content tuning (1700-1705 TBC→Legion, 2570 Shadowlands)
carry `RedirectEnum == 0`. **Bit 0 is the timeline flag** — the bit `SetChromieTimeConditionalFlags`
writes — and today it selects nothing; entry 701's `df timeline` row above resolved `3011` only because
its index-13 child is odd. After the one-line fix (RoleplayCore's `redirectFlag[block] & (1u << flag)`)
that viewer resolves `1796`, band **10..81** at `Expansion = 11` instead of 10..90, so the per-target
multipliers and the base kill XP recorded above **move**; the mechanism (`GetViewerScalingLevels`,
the per-viewer projection) is unaffected. The rows the server sets are also **one word**
(`ConditionalFlags`, index 0, is this function's only writer), so the 834 `ConditionalContentTuning`
rows at `RedirectEnum >= 32` are unreachable in either branch — the reachable divergence is 638 vs 835
rows, not the 875 vs 657 the whole-table counts give. Full A/B in item 237.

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


---

## Moved out of AGENTS.md (2026-09-28)

Verbatim, in the order it appeared in [`../../AGENTS.md`](../../AGENTS.md). That file is loaded into
every task's context and these per-patch / per-slice investigations had grown to 88% of it, so they
were moved out on 2026-09-28 (user-approved housekeeping). **Nothing was edited**: the union of this
block with the current `AGENTS.md` is byte-identical to the `AGENTS.md` of 2026-09-28. Moved out, in
order:

1. `Initial goal (this milestone)`
2. `Files`
3. `Class-default rotations (2026-09-25, local SQL)`
4. `ClassCodex condition drafts (2026-09-25, roadmap item 2)`
5. `ClassCodex → the compiled rotation (2026-09-25, roadmap item 2's second half)`
6. `Bot autogearing — Zygor gear advisor compiled (2026-09-25)`
7. `Quest reward selection: Zygor's rule, its reason, and what the ledger's stalled quests really hit (patch 0082, 2026-09-26, roadmap item 59)`
8. `Two stall fixes (2026-09-25, patches 0044/0045)`
9. `GAMEOBJECT and TALKTO objectives (2026-09-25, patches 0047/0048)`
10. `Guide chaining + quest-step tuning (2026-09-25, patches 0017-0021)`
11. `Quest-step diagnostics, item and exploration objectives (2026-09-24, patches 0027-0031)`
12. Dungeon bots via the Dungeon Finder — the queue slice (`BotLfgMgr`, patch 0080, 2026-09-26, roadmap item 49)
13. `Restored dungeon runs and bots stranded in instances (patch 0176, items 175/177)`
14. `Dungeon tank threat priority and melee posture (2026-09-27, item 179)`
15. `The specialization a queued role needs (2026-09-27, roadmap item 94)`
16. `Reference implementations read for this (all three on this machine)`
17. `Combat talents from the compiled builds (patches 0178/0179, 2026-09-27, roadmap item 178)`
18. The Cape vision chain: one object the guide names, four points the route stands on (patches 0181/0182, world SQL `2026_09_28_02`, item 84)
19. `The homeless NPCs' paid gossip clue — quest 26209 (patch 0081, 2026-09-26, roadmap item 46)`
20. `SQL Fixe.sql` — the mount fixes: the foreign file was not applied (item 63 shipped its own, 2026-09-26)
21. The Dragon Isles dungeon entrances — where an LFG teleport lands (`slice/slice-dungeondata`, 2026-09-26, roadmap items 49 + 52)
22. `prereq_missing` triaged per chain head (2026-09-26, slice `slice-prereq`)
23. The give-up set survives a relog (2026-09-27, slice `PrereqCascade`, roadmap item 98)
24. The chain heads behind `prereq_missing`, classified and closed (2026-09-27, slice `prereqheads`, roadmap item 112)
25. `The ready popup's *pre-accept* role line is the client's, and cannot be driven from the server (2026-09-27)`
26. `reward_rejected` triaged: five stale-source rows (pre-0079) and one storage row (this patch)
27. The dungeon filler: a waiting real player's queue gets bots (`slice/slice-groupfill`, 2026-09-26, roadmap item 49)
28. `A Chromie Time selection is two spell casts, and only one animates (patch 0090, 2026-09-26)`
29. `The bots fill a waiting real player's LFG queue (patch 0091, 2026-09-26)`
30. `The way back out of Chromie Time, and the breadcrumbs of the eras you left (patches 0093/0095, 2026-09-26)`
31. `A prerequisite may not narrow a quest's own declared availability (patches 0092/0094, 2026-09-26)`
32. `Aura timer gates (2026-09-26, roadmap item 2's remaining half)`
33. `The rogue poison gate (patches 0177/0180, 2026-09-27, roadmap item 176)`
34. A spawn-less MONSTER objective credited by an object: quest 26736 (`slice/nocredit26736`, 2026-09-27, roadmap item 99)
35. The `objective_no_credit` bucket worked by shape, and the two gaps behind it (2026-09-28, slice `objcredit2`)
36. A step whose item has no loot source anywhere is not walked (2026-09-28, patch 0184, slice `nosource`)
37. `A bot that never chose a specialization takes a damage spec, by class diversity (patch 0187, 2026-09-28, item 178)`
38. `Bots run the instance: the dungeon goal (patches 0186/0188, 2026-09-28, item 49)`
39. the **patch catalog** (248 lines) out of *Packaging: dev branch + out-of-tree C++ patch series*

---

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
| `src/server/game/Bots/BotQuestMgr.{h,cpp}` | The `PROBLEM_*` reason keys (incl. item 112's `objective_step_unactionable`: a step the controller can never run, recorded instead of an objective failure), `ClassifyTakeQuestFailure` (class/race/level variants are correct skips, prerequisites and every other gate are defects), the helper details (`DescribeMissingStarter`/`DescribeMissingEnder` separate "no starter at all" from "only a gameobject one"; `DescribeMissingDropSource` does the same for `gameobject_loot_template`; `DescribeUnhandledObjectives` names the objective types the controller cannot credit), `RecordProblem` (throttled to one record per step + reason) and its call sites at the `DoAccept`/`DoTurnIn`/`DoHint`/`DoUse` exits plus the `UpdateBot` step watchdog. |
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
dead data; the unlearned proc providers stay open on item 2 (the **timer half** followed as patch 0100 -
`self_aura_remaining_max_ms`/`target_aura_remaining_max_ms` plus the spec-263 Voltaic Blaze/Flame Shock
row; see *Aura timer gates*).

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

### Quest reward selection: Zygor's rule, its reason, and what the ledger's stalled quests really hit (patch 0082, 2026-09-26, roadmap item 59)

**What the addon actually does.** The reward auto-select is *not* in `Item-Upgrades.lua`: it is
`QuestItem:GetQuestRewardIndex` in **`Item-Quest.lua:79-121`**, driven from `QuestAutoAccept.lua:239-262`
(`QuestAuto:Complete`). Per choice it reads `sellPrice` from `GetItemInfo` and the stack count from
`GetQuestItemInfo("choice", i)`, then:

* **bails out entirely on a context token** — `if classID==5 and subclassID==2 then return nil,"Context token" end`
  (class 5 = `ITEM_CLASS_REAGENT`, subclass 2 = `ITEM_SUBCLASS_CONTEXT_TOKEN`, `ItemTemplate.h:582-587`): the
  addon refuses to guess a token's value, so for such a quest it highlights and selects *nothing*;
* keeps the **upgrade with the biggest score change** — `ItemScore.Upgrades:IsUpgrade(link,{keeptype=true,rawvalues=true})`
  (`Item-Upgrades.lua:323-417`); `rawvalues` is the raw delta against the worn item, not the absolute score,
  and the `future` option is deliberately *not* passed on this path, so a level-locked choice is not "an upgrade";
* else the biggest **`sellPrice * itemStackCount`**;
* returns `(index, "upgrade"|"money")`, or `nil` + `"Error"` when neither exists — **there is no "take index 0"
  fallback**, and with `autoselectitem` on a failed pick *aborts* the turn-in rather than guessing
  (`QuestAutoAccept.lua:265-268`).

The pick is shown as a glow (arrow icon for `upgrade`, coin for `money`, `ShowQuestRewardGlow`) and clicked
for the human only when `autoselectitem` is enabled: `questitemselector` ("Highlight recommended quest
rewards") defaults **true**, `autoselectitem` ("Auto-select quest rewards") defaults **false** and its tooltip
says *"You'll still have to click 'Complete Quest'"* (`Options.lua:1275-1276`). So the *rule* runs for every
choice quest; the *click* is opt-in.

**What we ship.** `BotGearMgr::PickBestQuestReward` (patch 0054's `PickBestQuestRewardIndex` renamed) returns
`BotRewardPick{Index, Reason}` and applies that comparison with the bot's own advisor: the
`BotGearVerdict::Upgrade` choice with the biggest score change, else a `BotGearVerdict::FutureUpgrade`
(patch 0062's rule - the sell path keeps those, so a choice the bot will be able to wear beats money; a
deliberate divergence from the addon, which has no future upgrade on the reward screen), else the choice with
the biggest `Item::GetSellPrice(bot, true) * RewardChoiceItemCount` (the number `BotLootMgr::SellSurplus`
credits), else the first item choice. `SendQuestReward` logs the reason:

```
Bot 'X' picks reward N of M for quest Q: item I (upgrade | future upgrade | sells for N copper | nothing scorable)
```

A currency choice is skipped (no item to score or sell - the addon has nothing to compare for it either). The
addon's context-token bail has **no instance in this data**: of the 636 quests with reward choices in this
world DB, none names a `class 5 / subclass 2` item. A bot still has to hand the quest in, so unlike the addon
we keep comparing what we can and fall back to the first item choice ("nothing scorable").
`DescribeRewardRejection` and the `reward_rejected` gate list (patch 0074) needed no change and still name the
refusing gate.

**Verified in slice stack `slice/slice-reward59`** (branch `slice/slice-reward59`, binary `ae91169c5dc9+`,
`RestartCount = 0`). Quest 26571's reward-choice row was injected per run and **restored** afterwards
(`RewardChoiceItemID1..3 = 0`); the bot's cursor was parked on the guide's turn-in step and the bot placed at
the ender with `.bots teleport <bot> creature 43221` (the log-in position trick), because 26571's own turn-in
step carries no coordinate (see below).

*All non-upgrade choices - the highest **money** wins, and it is the count that decides:*
```
Bot 'Trailbot' picks reward 2 of 3 for quest 26571: item 4306 (sells for 750 copper)
Bot 'Trailbot' turned in quest 26571 (quest level 21, bot level 21, 2900 xp)
Bot 'Trailbot' picks reward 2 of 3 for quest 26571: item 4338 (sells for 250 copper)
```

The first run's choices were Linen Cloth `2589` x20, Mageweave Cloth `4338` x2, Silk Cloth `4306` x5 -> the
pick was Silk (`150 x 5 = 750`) even though Mageweave's *unit* price is higher (`250`): the comparison is the
addon's `sellPrice * stackCount`. The second run used one of each (Linen x1, Silk x1, Mageweave x1) and the
pick moved to Mageweave with the highest unit price. The logged prices are the runtime
`Item::GetSellPrice(bot, true)` and match the client's own `ItemSparse.SellPrice` (`dev-tools/wowdb2 item`:
2589 = 13, 4306 = 150, 4338 = 250).

*An upgrade present - it wins even when a money choice is worth far more:*

```
Bot 'Trailbot' picks reward 0 of 3 for quest 26571: item 12549 (upgrade)
Bot 'Trailbot' turned in quest 26571 (quest level 22, bot level 22, 3050 xp)
Bot 'Furybot'  picks reward 1 of 2 for quest 26571: item 12549 (future upgrade)
Bot 'Furybot'  turned in quest 26571 (quest level 20, bot level 20, 2750 xp)
```

`12549` is a mail head (`RequiredLevel 22`) and the money choice in both runs was Linen Cloth x2000
(`26000 copper`); Trailbot (level 22) can wear it and the head slot was empty, so it is the upgrade;
Furybot (level 20) is one level short, so it is the `FutureUpgrade` branch. The reward is real, not just
logged: `character_inventory` slot 0 of Trailbot holds item `12549` after the turn-in (the autogear pass then
equipped it, so the pick and the equip path agree).

*Nothing scorable, and the refusal still names its gate:*

```
Bot 'Levelbot' picks reward 0 of 2 for quest 26571: item 6948 (nothing scorable)
Bot 'Levelbot' step 117 (turnin) quest 26571: reward refused (the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit))
Quest defect (quest 26571, reason reward_rejected, kind quest, race 1, class 1, guide '...Redridge Mountains (7-70)' step 117): the reward cannot be handed ...
```

Both injected choices (Hearthstone `6948`, `5460`) have a zero vendor price, so the fallback picked the first
item choice and said why; the core then refused it (the bot already carries the unique Hearthstone) and
`DescribeRewardRejection` named that gate and wrote the ledger row - the legibility half of item 59 in one run.

**The seven `COMPLETE` quests in the item's evidence are not a choice problem at all.** `26571`, `26728`,
`194`, `26378`, `186`, `191` and `26645` have `RewardChoiceItemID1..6 = 0` *and* `RewardItem1 = 0` in
`world.quest_template` - they reward money only, so the picker never runs for them. Their stall is the
**turn-in step's missing coordinate** (the leveling guide's own step is `turnin Weapons of War##26571` with no
`|goto`, while the Mounts guide's copy has one - so it is guide data, not the compiler):

```
Bot 'Everard' resumed guide route 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Redridge Mountains (7-70)' at step 117/251
Bot 'Everard' step 117/251 (turnin) quest 26571 npc 0: no coordinate
Bot 'Everard' step 117 (turnin) quest 26571: ender 43221 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Everard' step 117 (turnin) quest 26571: no usable coordinate to travel to; skipping
Bot 'Everard' step 118 (accept) quest 26573: cannot take the quest: prerequisite quest 26571 not rewarded (it is complete); dependent previous quests 26571 (complete): the core wants at least one of them rewarded
```

With the bot at the ender (`ender 43221` = creature spawn `334814` at `-9212.2, -2215.4, 66.2` map 0), the same
step completes and the quest leaves the class: `Bot 'Everard' turned in quest 26571 (quest level 25, bot level
25, 3450 xp)` with `character_queststatus_rewarded (10, 26571)` afterwards. **Walking to the ender's own spawn
when the turn-in step has no coordinate** was deliberately not folded into this slice (it is adjacent to
roadmap item 60, which owns *which* source the reward is offered to, patch 0079, not a reward-selection
question) - it shipped separately as **patch 0086** (`MoveToResolved` falls back to the giver/ender's nearest
spawn; verified live in `slice-prereq`: `Bot 'Levelbot' turned in quest 195`, `Bot 'Everard' turned in quest 186`).

Hunks: `BotGearMgr.{h,cpp}` (the pick and its `BotRewardPick`), and `BotQuestMgr.cpp` **only** inside
`SendQuestReward` (its doc comment and the pick/log block, lines ~1281-1316) - disjoint from patch 0079's
`DoTurnIn` hunk.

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

### Dungeon bots via the Dungeon Finder — the queue slice (`BotLfgMgr`, patch 0080, 2026-09-26, roadmap item 49)

A bot has no client, so it never sends `CMSG_DF_JOIN` and never answers `SMSG_LFG_PROPOSAL` /
`SMSG_LFG_ROLE_CHECK_UPDATE`. `BotLfgMgr` (`src/server/game/Bots/BotLfgMgr.{h,cpp}`, a singleton like the
other `Bot*Mgr`s, ticked from `BotAI::UpdateAI` before the goal dispatch) drives the same state machine
**server-side**, through `LFGMgr`'s own entry points, and **never builds or sends a packet**:

```
Bot tick ─▶ QueueParty()          JoinLfg(bot, role | PLAYER_ROLE_LEADER, {dungeonId}) per bot, then re-read the state
          ─▶ AnswerProposal()     GetActiveProposalIdForPlayer ▶ (deferred, staggered) ▶ UpdateProposal(id, bot, true)
          ─▶ AnswerRoleCheck()    IsRoleCheckPending ▶ UpdateRoleCheck(group, bot, role)
```

**Roles come from the *class*, not the active spec - that decides the whole design.** `LFGMgr::JoinLfg`
sanitizes what a joiner declares through `FilterClassRoles` (`LFGMgr.cpp:1943`), which builds the allowed
mask from the class's specializations in `ChrSpecialization.db2` (`1 << (spec role + 1)` over
`GetChrSpecializationByIndex`), **never from `Player::GetActiveTalentGroup`/the active spec**. So a
warrior may declare tank while specced Fury, a shaman may declare healer while specced Elemental - and a
pure-damage class (rogue, mage, hunter, warlock) cannot declare anything but damage, because the mask has
no tank/healer bit for it and `JoinLfg` then returns silently ("At least 1 role must be selected").
**No respec (`ActivateTalentGroup`) is needed**, and the party simply has to contain classes that carry
the roles: `BotLfgMgr` mirrors `FilterClassRoles` (`AllowedLfgRoles`) and fills 1 tank + 1 healer + the
rest damage, which is exactly what `LFGQueue::CheckGroupRoles` accepts for a 5-member dungeon group.

What the manager does per attempt (`Bot.Dungeon.*` enabled + `QueueWithoutPlayer`):

* **Pre-gate** every online bot: alive, not in a battleground/arena or its queue, no deserter aura
  (`71041`) / random-dungeon cooldown (`71328`), and not in a refused-join backoff. The gates are the
  ones `JoinLfg` would reject on, applied early so the refusal is logged as a *reason*.
* **Queue each bot individually** for `Bot.Dungeon.DungeonId` with its role plus `PLAYER_ROLE_LEADER`
  (`0x03` tank, `0x05` healer, `0x09` damage) - the finder merges those solo queue entries into one group
  itself, which is why the manager never forms a party. A **specific** dungeon id is always used, never a
  random category: a category expands through `CachedDungeonMapStore`, which is empty for the Dragon Isles
  maps (no `areatrigger_teleport` row here), so a category join is refused with `LFG_JOIN_NO_SLOTS`.
* **Re-read the state after every `JoinLfg`** and log the silent reject: `JoinLfg` returns without a
  result whenever a gate matches, and the state is its only diagnostic. A refused bot frees its slot and
  is not retried for 60 s, so the party seats a replacement instead of stalling on a locked member.
* **Answer the proposal deferred and staggered.** The manager does not hook `LFGMgr::AddProposal` or
  `Update` at all: the bot's own tick polls `GetActiveProposalIdForPlayer`, waits `guid % 800` ms
  (deterministic per bot, so a party does not answer in one tick), re-checks the proposal is still active
  and only then calls `UpdateProposal` - never from inside the queue/proposal iteration, and never on a
  proposal that has already gone (where `UpdateProposal` would silently no-op).
* **Answer a role check it owns** (`IsRoleCheckPending` → `UpdateRoleCheck` with the role it queued that
  bot with). This slice's flow joins solo, so no role check arises (the logs show `state queued` →
  `proposal` directly); the path exists for a group join, e.g. the leader-only re-queue of the next slice.
* **Keep the party queued**: a member in an LFG state (queued / role check / proposal / in the dungeon)
  is left alone, a member back at `LFG_STATE_NONE` is re-queued on the next attempt (5 s apart).

Two small **read-only `LFGMgr` accessors** came with it (`GetActiveProposalIdForPlayer`,
`IsRoleCheckPending`), plus a real fix: `GetState` / `GetOldState` / `IsVoteKickActive` used
`Store[guid]`, and `operator[]` **default-constructs and inserts** - so polling one bot's state every tick
leaked a junk `LfgPlayerData`/`LfgGroupData` entry for every bot that is not in LFG, bloating the stores
and every later `LFGMgr::Update` pass (the Voidspark reference found the same bug). They use `find()` now
and answer `LFG_STATE_NONE` for an absent guid, which is what the join path already assumed (`SetState` is
what creates entries). `GetRoles`/`GetSelectedDungeons` still default-construct, so the new `.bots dungeon`
command only reads them for a bot whose state is not `NONE`.

| Option | Default | Meaning |
|---|---|---|
| `Bot.Dungeon.Enabled` | `0` | Drive the Dungeon Finder for bots (queue + proposal/role-check handshakes). `0` disables the layer. |
| `Bot.Dungeon.QueueWithoutPlayer` | `0` | Queue bots even when **no real player** is queued (the flag that lets an all-bot party exercise the path unattended). With `0` the manager only answers handshakes for a queue somebody else filled. |
| `Bot.Dungeon.DungeonId` | `0` | The specific `LFGDungeons.db2` id to queue for. `0` logs an error and does nothing. |
| `Bot.Dungeon.PartySize` | `5` | Members to keep queued (1 tank, 1 healer, rest damage). Only `5` can resolve for a dungeon - the finder's own constants are 1/1/3 - so any other value queues a party that cannot form a group (logged as a warning). |

`.bots dungeon [status]` (new RBAC permission `RBAC_PERM_COMMAND_BOTS_DUNGEON = 1015`, the next free id in
the reserved 1000+ range, linked to role **192** by `sql/updates/auth/master/2026_09_26_02_auth.sql`) is the
observability the slice needed: the effective config, then per logged-in bot its LFG state, the roles the
finder holds for it, the dungeon it queued for, the proposal it still owes an answer and the role this
manager queued it with. Read-only - it never queues, leaves or answers anything.

**Verified in a slice stack (`./stack.sh new slice-lfgq --bots 6`, `Bot.Dungeon.DungeonId = 2356` =
Neltharus, map 2519), no client session anywhere in the loop** (`grep` on
`stacks/slice-lfgq/logs/worldserver/Server.log`):

```
Player-1-00000006 joined (player), Members: Trailbot. Dungeons (1): 2356          # ×5: 6, 7, 9, 10, 11
Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued).
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
SMSG_LFG_PROPOSAL_UPDATE [Player: Trailbot Player-1-00000006, Account: 4] state: 0
Player-1-00000006, Proposal 2, Selection: true
Bot 'Trailbot' accepted LFG proposal 2 (Proposal).                               # ×4, then the last:
Bot 'Hadrian' accepted LFG proposal 2 (In dungeon).
SMSG_LFG_PROPOSAL_UPDATE [Player: ...] state: 2                                  # success, ×5
Bot 'Trailbot' is already in LFG state dungeon (5); not joining again.            # ×5: the party is in
```

and the group then **entered Neltharus**: the bots' questing travel estimates read `map 2519`, the core
logs `Could not load MMAP name:Neltharus, id:2519, …` for that map, and `.bots position` reads four of the
five party members on `map 2519` (the fifth, `Levelbot`, stayed on `map 0` - its own LFG teleport was
refused, see below). The teleport target is the dungeon map's origin - the log line is
`Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0` - because this world DB
has no `areatrigger_teleport`/`lfg_dungeon_template` row for the Dragon Isles dungeons (item 52's recorded
gap; the coordinates do exist in `game_tele`). Three findings came out of the run, all outside this slice's
code:

* **The LFG teleport races the bot's own travel teleport**: two of the five (`Levelbot`, `Hadrian`) were
  logged `SMSG_LFG_TELEPORT_DENIED reason: 6` / `Result: 6` (`Player::TeleportTo` returned false,
  `LFGMgr.cpp:1468`), and `Levelbot` was still on `map 0` afterwards. The core does not name which early
  return it was; `GetTeleportState() != NotTeleporting` (a bot already mid-teleport from the questing
  travel layer) is the per-bot one. Item 49's dungeon step owns this.
* **Stopping the worldserver with bots online trips an assertion at shutdown** -
  `Object.h:411 in GetMap ASSERTION FAILED: m_currMap` - and it is **pre-existing**: it happened at
  18:53:58 with a bot on Eastern Kingdoms, *before* this slice's binary was deployed, and again at
  18:55:03 with the party in Neltharus. It only affects the shutdown path (the process was stopping
  anyway).
* **A slice stack's log directory is not writable by the worldserver** (`stack.sh new` leaves
  `stacks/<name>/logs/{worldserver,bnetserver}` at `755` owned by the host user while the container runs as
  uid 1001), so `Appender.Server` silently produces **no `Server.log`** and every `Logger.*` debug line is
  lost - `./stack.sh logs <stack>` then prints an empty file. `chmod -R 777 stacks/<name>/logs` fixes it
  for a running stack; `stack.sh` should do that itself (the live stack's dir is `777` for the same reason).

**Re-proved by `LfgVerify` on the integrated tree (2026-09-26).** The whole acceptance was re-run against
the shipped 0080 slice, with the logs kept at `stacks/slice-lfgverify-logs-20260926-122636/` (7 claims,
every one *"proved"*): five bots queue dungeon 2356 with **no human anywhere** (1 tank + 1 healer +
3 damage, `PLAYER_ROLE_LEADER` on each), the proposal is answered from the bot's own tick with **no
packet built**, the core forms the group and all five reach LFG state `dungeon`, 4 of 5 land on **map
2519**, and the **role-check handshake** - the previous slice's one untested path - is exercised: the only
thing that creates a role check is `LFGMgr::JoinLfg`'s **group** branch (`RoleChecksStore[gguid]` is built
under `if (grp)`), which is why the manager reaches it by re-queueing an existing group and never by a solo
join. The same run found item 64 (a refused teleport strands a member "in the dungeon" forever).

Explicitly **not** in this slice (roadmap item 49's later steps): filling a *real player's* group
(`QueueWithoutPlayer = 0` is accepted but nothing queues bots for a human yet), `BotGoal::Dungeoning` /
running the instance, the stuck watchdog and `dungeon` ledger rows, and completion semantics.

### Restored dungeon runs and bots stranded in instances (patch 0176, items 175/177)

`GroupMgr::LoadGroups` and `LFGMgr::_LoadFromDB` restore `groups` / `group_member` /
`lfg_data` on boot, including an old `DUNGEON` claim. A group whose run was **restored**
but has no real player present is watched for `Bot.Dungeon.StuckSeconds`; when its bots
are parked on that run's own map without progress, `BotLfgMgr::CheckResurrectedLfgRuns`
uses `Group::Disband`, which removes the persisted rows and member LFG claims through
the core. The `LFGMgr::IsRestoredFromDB` mark distinguishes this from a bot-only run
formed in the current process; a live-formed group is not torn down for having no
human. Bots orphaned in an instance with no run are separately sent out so they can
return to the fill pool. Do not delete the SQL rows while the process still owns
the group: its in-memory state can write them back.

The `stalerun` slice observed four bots parked on Azure Vault map 2515 with group 1 /
dungeon 2332 and no human. After the 60 s grace the restored group disbanded:
`groups`, `group_member`, `lfg_data` counts all became zero, four bots left the run
without deserter and `.bots dungeon status` reported zero in-dungeon bots. A
new five-bot Neltharus run formed in the same process kept its group and claim
after 150 s; the final `IsRestoredFromDB` check further narrows teardown.

**The same thing, verified live (2026-09-27, and it found the exit's own trap).** The live
stack still held group `Party-0-000000000001` (`lfg_data` dungeon 1, state 5) with four bots
standing on map 43 (Wailing Caverns). At boot:
`The dungeon 1 run of group Party-0-000000000001 was restored from its persisted lfg_data row
(the human member 'Amelia' is not in it …): its 4 bot member(s) are standing on the run's own
map 43 and have not moved - watching it for 60 s …`, then the teardown through the core
(`LFGScripts::OnRemoveMember … Reason: its run is a persisted LFG group that no real player is
in` ×4, `LFGScripts::OnDisband`), and `groups`/`group_member`/`lfg_data` were 0/0/0 afterwards -
so the queue can no longer match a waiting player into that run (item 177).

Getting the bots *out* needed one more fix (patch 0182). The core's own way out is the run's
entry point (`TeleportToBGEntryPoint`), and a bot whose remembered entry point is the instance
map itself teleports to where it already stands - the live log had exactly that
(`Player Quiver is being teleported out. Current Map 43 - Expected Map 43`) - after which the
petition was considered satisfied and forgotten. `SendBotOutOfInstanceIfStuck` now accepts the
entry point only when it is on **another** map and otherwise uses the homebind. Verified on the
same stack: the parked sweep logged
`Bot 'Furybot' has been parked on instance map 43 in no group and in no LFG state for 60 s at
(-158.4, 131.6, -74.3); nothing drives it there … Sending it to its homebind`, and all four were
back on the mainland walking their routes (`bots position`: Furybot map 0, Levelbot/Morlune/
Quiver map 1) within a minute.

**Do not hand-delete the rows while the process still owns the group** - the in-memory group
re-writes `lfg_data` on its next run; the teardown has to go through `Group::Disband` as above.

### Dungeon tank threat priority and melee posture (2026-09-27, item 179)

`BotAI::ResolvePartyAssistTarget` selects an attacker of the party healer before one attacking
another member; the tank can replace its current assist only when the new target threatens a
higher-priority member. `TryTankTaunt` uses the class's own taunt (warrior 355, paladin 62124,
death knight 56222, druid 6795, monk 115546, demon hunter 185245) when its current victim is
another party member. A socket-less bot learns that missing utility spell on demand, checks
readiness and the GCD, and does not retry more than once per second. The dungeon tank's rotation
runs after target selection and taunt, and holds ranged/AoE damage until it is within melee reach;
a stopped or stale-target chase is reissued. `AssistHoldsForThreat` does not suppress the
**tank's** attacks when it has more threat than the healer; non-tank assists retain their
threat cap and sticky targets.

In `tankaggro` (five-bot Azure Vault group), Trailbot selected the Lasher attacking healer
Hadrian at 29.7 yd, taunted with spell 355, reached 0.0 yd and used Protection attacks.
After the threat-cap correction the same run logged a healer rescue/taunt, reached 0.5 yd
and cast Devastate 20243 with 130862 threat; it also taunted a mob attacking Furybot.
Before that correction the tank logged a hold at 3910% of Hadrian's threat; after it,
the inspected slice log contained no tank hold. These are actual instance-bot observations,
not proof of a human client's UI or every class taunt.

### The specialization a queued role needs (2026-09-27, roadmap item 94)

Reported by the user while testing the finder: *"Garth, the warrior tank, seems to be still in a DPS spec
and not switched specializations to `Protection` despite queuing as tank."* A bot never picked a
specialization, so it kept `ChrSpecialization`'s pre-spec **`Initial`** entry (`OrderIndex = 4`: warrior
1446, mage 1449, ...) and ran the **class default** rotation from `bot_rotation_spec` (Fury for a warrior).
A warrior queued as *tank* therefore fought with a Fury priority list, no shield and the wrong gear weights,
and the specialization is not cosmetic: it is what *creates* the kit. `bot_rotation`'s Protection list
(spec 73) is a list the Fury-specced bot cannot use - `SpecializationSpells` for 73 carries 20243 Devastate,
5301 Revenge, **71 Defensive Stance** and the mastery, none of which the bot has.

**The role -> spec map is derived, not tabulated.** `BotRotationMgr::GetRoleSpec(charClass, lfgRole)` walks
the *selectable* specializations (`GetChrSpecializationByIndex(cls, i)`, `i < INITIAL_SPECIALIZATION_INDEX`
- a bound of `MAX_SPECIALIZATIONS` (5) would make the `Initial` pseudo-spec a damage candidate) and matches
the role with literally the same expression `BotLfgMgr::AllowedLfgRoles` builds the class's capability mask
from: `lfgRole & (1 << (uint8(spec->GetRole()) + 1))`. A tie (priest Discipline/Holy, warrior Arms/Fury)
resolves to the class's `bot_rotation_spec` default when it is a candidate - the existing "which dps spec
does this class use" decision - else the lowest `OrderIndex`, and a candidate with no compiled rotation is
skipped (taking a spec with no list would trade a working rotation for auto-attack). A class that cannot
fill a role has no spec of that role, so the map cannot disagree with the finder's own filter: the negative
control is structural, not a second table that can drift. The derivation is logged once at startup
(`Bot role -> spec map (class: role->spec): 1:Tank->protection|Dps->fury, 2:Tank->protection|Healer->holy|...`).

**Applying it server-side.** There is no `Player::SetSpecialization` on this branch; the spec-change entry
point is `Player::ActivateTalentGroup(ChrSpecializationEntry const*)` (`Player.cpp`, also reached by
`SPELL_EFFECT_TALENT_ACTIVATE_SPEC` -> `Spell::EffectActivateSpec`). `BotRotationMgr::ApplyRoleSpec` calls
it, which sets the primary specialization *and* learns the spec kit (`LearnSpecializationSpells()` -> the
spec's abilities/passives/stances + the mastery spells; `RemoveSpecializationSpells()` drops the old spec's),
then teaches the new spec's compiled rotation spells (`LearnRotationSpells` -> `EnsureSpellsKnown`, the same
path the per-tick upkeep uses) so the rotation selected right after is one the bot can cast. Ordering is
therefore explicit: **spec + kit first, rotation selection second.** It is idempotent (a bot already in the
role's spec only re-teaches spells, so a later role change and a level-up both converge), skips a bot below
`BASELINE_MAX_LEVEL` (10) - the pre-spec class baseline is untouched, and `Player::InitTalentForLevel` would
reset a sub-10 bot anyway - and defers while in combat (the gate `Player::LearnTalent` applies), retrying on
the next tick.

**Where it is called.** `BotLfgMgr::UpdateBot` calls the new `BotLfgMgr::ApplyQueuedRoleSpec(bot)` after the
role-check/proposal handshakes: the role comes from this manager's `_assignment` (one exact bit) or, for a
bot it did not queue (a member of a human's premade party), from the finder once its state is settled -
`LFGMgr::UpdateRoleCheck` stores the role `CheckGroupRoles` narrowed the hybrid declarations to, with the
same tank > healer > damage preference `PrimaryLfgRole` reads. **No role, no spec**: a bot the finder holds
no role for is never respecced, so the open-world questing path is untouched (a questing bot keeps the
`Initial` spec and its class-default rotation).

**The per-bot override stays authoritative.** `.bots rotation <bot> <spec>` (`character_bot_rotation`) is
read *before* the primary specialization by `GetRotationSpec`, and `ApplyRoleSpec` deliberately does not
move the specialization of a pinned bot: specializing it would pair a spec with a rotation the operator did
not ask for (a Fury list on a Protection-specced warrior). One INFO line names the skip.

**What patch 0123 deliberately left out.** It set the specialization and learned the
specialization's baseline kit, but did not select a retail `TraitConfig`: dungeon bots
therefore had no purchased talents (item 178, addressed separately). Gear *re-scoring*
needed no code: `BotGearMgr::GetGearSpec` returns
`sBotRotationMgr->GetRotationSpec(bot)`, so the spec change moves a warrior tank to the
Protection ruleset (spec 73: `PLATE`/`SHIELD` weight 1, other armour types -27) on the
next autogear pass. The tank's separate threat-priority, taunt and melee-posture path
is item 179 above; defensive cooldowns are not gated on incoming damage by that path.
The Single Button Assistant data `bot_rotation` also shipped no heal button at the time;
item 96's `HEALER_STEPS` injected heal steps into the compiled rotations for specs
257/256/65/264/105. The spec change supplies the heal kit; the data supplies its steps.

#### Reference implementations read for this (all three on this machine)

* **`Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`** - the closest (12.x).
  * `Bot/ClassTables.cpp`: `IsTankSpec`/`IsHealerSpec`/`TankSpecForClass`/`HealerSpecForClass` - a
    **hardcoded** role->spec table (tanks 73/66/250/104/268/581, healers 65/257/105/264/270/1468). It agrees
    with this branch's derived map except the priest healer tie (Voidspark canonicalises to Holy 257, this
    slice takes the lowest `OrderIndex`, Discipline 256). Taking it from `ChrSpecialization.db2` keeps it
    from drifting from `AllowedLfgRoles`, which is the same table.
  * `Fleet/BotQueueFiller.cpp`: `p->ActivateTalentGroup(spec_entry)` *before* the bot joins the queue, with
    the comment that a "Tank Warrior" queued as Arms fails the finder's role validation - the same entry
    point and the same queue-time placement this slice uses.
  * `PlayerbotAPI.cpp`: `EnsureRealSpec` - "promote the bot to a REAL specialization if it still sits on the
    class's Initial placeholder", `if (GetLevel() < 10) return false`, same `ActivateTalentGroup`. Confirms
    the level gate and that promoting off the `Initial` pseudo-spec is the intended 12.x behaviour.
  * Talents: `playerbot_v2_talent_build(class_id, spec_id, context, entries_json)` +
    `TraitMgr::InitializeStarterBuildTraitConfig`/`ValidateConfig`/`Player::UpdateTraitConfig` - the full
    tree, out of scope here.
* **`WoWWrath/azerothcore-wotlk/modules/mod-playerbots`** - WotLK-era, so it has no specialization system at
  all and the dependency runs the *other* way: the (weighted-random) talent **tab** decides the role
  (`AiFactory::GetPlayerSpecTab` -> `BOT_ROLE_TANK/HEALER/DPS`, `LfgActions.cpp::GetRoles()`), and talents are
  fully auto-spent with `LearnTalent` loops (`PlayerbotFactory::InitTalentsTree`). Useful only as the
  auto-spend reference, which this slice does not take.
* **`stefalwow/`** - no bot framework whatsoever (its only bot-ish system is the creature-based
  `scripts/Custom/FollowshipBots` hireling script); **no spec/talent handling to port**.

**Verified in a slice stack** (`./stack.sh new rolespec`, `Bot.Dungeon.{Enabled,QueueWithoutPlayer} = 1`,
`DungeonId = 2356`, `PartySize = 5`; logs kept at `stacks/rolespec/evidence/`). One hostile spawn was added
on `map 2519` for the run (`stacks/rolespec/experiment-instance-mob.sql`) because this world DB has **zero**
creature spawns on Neltharus - without it the party stands in the instance with nothing to fight and no cast
can be observed. Before/after on the same stack:

* **A (unpatched image):** `Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued)`,
  `bots rotation Trailbot` -> `fury`, DB row `primarySpecialization = 1446`; the tank fought with the Fury
  list (`rotation cast spell 23881` Bloodthirst, `1464` Slam).
* **B (this change):** the same seat takes the spec -
  `Bot 'Trailbot' (level 21, class 1) took specialization 'protection' for its LFG role; primary
  specialization initial -> protection`; `bots rotation Trailbot` -> `protection`; after `.bots save`,
  `primarySpecialization = 73, activeTalentGroup = 2`. Paired the same way for the other seats:
  `as Dps` -> `fury` (Levelbot 72, Botwarrior 72), `as Healer` -> `mistweaver` (Nolen 270),
  `as Dps` (priest) -> `shadow` (Morlune 258), DH tank -> `vengeance` (Havoctest).
* **The kit, not just the id.** In the instance the tank cast its own list, all `SPELL_CAST_OK`: `23922`
  Shield Slam, `20243` Devastate, `6572` Revenge, `228920` Ravager, `435222` Thunder Blast, `436358`
  Demolish, `107574` Avatar. The only `failed with result` lines for it are resource/target refusals
  (`6572`/`163201` = 108 `NO_POWER`, `385952` = 13 `BAD_TARGETS`) - never 87 `NOT_KNOWN` or 34
  `EQUIPPED_ITEM_CLASS`. The persisted set moved with it (Fury's `5308`/`190411` removed,
  `6572`/`228920`/`385952`/`435222`/`436358` added), and the boot log names the six rotation steps the spec
  kit did not already cover (`Bot 'Trailbot' learned rotation spell 228920`, ...).
* **Idempotent across restart + relogin:** restarted mid-run, the bots came back and the manager reported
  `protection`/`mistweaver`/`fury`/`shadow` with no LFG role at all (the spec is persisted); the next
  round's newly seated bots took their specs with no re-apply for those already in them.
* **The override wins:** `Bot 'Alden' queued for dungeon 2356 as Tank (roles 0x03, state queued)` then
  `Bot 'Alden' keeps its pinned rotation 'fury' (spec stays 'initial'); the LFG role 'protection' does not
  respec it.` - spec stayed `1446`, `bots rotation Alden` -> `fury`, persisted set stayed Fury's.
* **Nothing fires without a role:** bots the finder never seated kept `Initial` + their class-default
  rotation (`Furybot` 1446, `Everard` 1449, `Hadrian` 1451 across every run); a level-7 warrior is on the
  `baseline` path and untouched (`Varien`: `baseline`, spec 1446) and cannot be seated at all.
* **Negative control:** the derived map has no `Tank`/`Healer` entry for hunter/rogue/mage/warlock
  (`8:Dps->frost` is the mage's whole line) and `ChrSpecialization.db2` has no `Role = 0` row for them at all
  (`OrderIndex < 4` -> `[2]` only), so `GetRoleSpec(mage, TANK)` has nothing to return - unreachable in the
  spec map exactly as `AllowedLfgRoles`/`FilterClassRoles` refuse it.

**What the spec is load-bearing for** (checked, not assumed): there is **no cast-time spec gate** on this
branch. `Spell::CheckCast`'s only spec verdict is `SPELL_FAILED_NO_SPEC` for the
`SPELL_EFFECT_TALENT_SPEC_SELECT` effect itself (`Spell.cpp:6631`) plus the glyph checks
(`Spell.cpp:6202-6227`). The gate is **knowledge**, and the spec decides it:
`Player::LearnSpecializationSpells()` (`Player.cpp:30736`) learns only the **active** spec's
`SpecializationSpells` rows and `RemoveSpecializationSpells()` (`Player.cpp:30754`) strips every other
spec's. Measured in this client build: the warrior `Initial` spec **1446 has 1** such row, Protection **73
has 16** (`71` Defensive Stance, mastery `76857`, `20243` Devastate, `5301` Revenge, `231847`), Fury 72 has
14 - and no such passive is in a Single Button Assistant list, so the rotation alone can never supply them.
A *skill-line* ability still needs no spec: a level-7 warrior has Shield Slam (`23922`, baseline at
`min_level 3`) and casts it with no specialization at all
(`Bot 'Varien' rotation cast spell 23922 on 'Vile Spray'`). Equip requirements are loose too:
`Player::HasItemFitToSpellRequirements` (`Player.cpp:26259`) waives an `ITEM_CLASS_ARMOR` shield requirement
for a non-passive spell carrying *any* aura effect (`Player.cpp:26292-26296`), so Shield Slam/Devastate/
Revenge land with no shield equipped (observed with an empty off-hand slot).

### Combat talents from the compiled builds (patches 0178/0179, 2026-09-27, roadmap item 178)

Patch 0123 gave a role-specced bot its specialization and that spec's **baseline kit** - and nothing
else. A retail character also *selects* a `TraitConfig`, and most of a modern kit lives in the nodes
bought there. Measured on the live stack before this work: **every** bot had 3 core-created trait
configs and **zero** ranked entries, so a Protection warrior had Defensive Stance and no talents at all.

**The data.** The ZygorGuidesViewer addon ships, per class → spec → hero side, an ordered leveling build
(`Guides-Retail/TalentAdvisor-Builds.lua`: `classtalents`, `spectalents`, `herolefttalents`,
`herorighttalents`) plus the coordinate table that positions every talent
(`Code-Retail/TalentAdvisor-Data.lua`: `[class][spec][hero][Name] = "x,y,choice"`).
`tools/talent-compiler/compile_talents.py` resolves each entry against the client's own
`TraitNode` / `TraitNodeEntry` / `TraitDefinition` / `SpellName` data - by **name and coordinate
together**, because several specs share one class tree and their roots overlap - and emits

```sql
INSERT INTO `bot_talent_build` (`spec_id`, `step_order`, `trait_node_id`, `trait_node_entry_id`) VALUES …
```

One row is **one rank**, `step_order` is the purchase order, and the hero subtree's own
`SubTreeSelection` entry is emitted before its nodes (this core activates a hero subtree only when the
config carries that selection entry, `TraitMgr::ValidateConfig`). A build the compiler cannot resolve
unambiguously is **refused whole and named** - a half-resolved tree is a different tree, not an
incomplete one. Coverage today: **37 of 38** suggested specializations, 3 035 ranks; Augmentation
Evoker is refused because its class-tree pick `Time Spiral` (`3900,6900,2`) matches no node entry in
this client's data. The rows are compiled addon content and are **never committed** - only the schema
(`local_sql_fixes/characters/2026_09_28_00_characters_bot_talent_build.sql`) and the tool are;
`tools/talent-compiler/import-talents.sh` applies the schema, compiles and imports.

**The runtime** (`BotTalentMgr`, `bot_talent_build` loaded once at world startup). `BotAI` calls
`UpdateBot` for every bot tick, and it acts only for a bot session, at level ≥ 10, whose
`primarySpecialization` has a compiled build. It replays the ordered steps and commits a rank **only
when the core's own `TraitMgr::ValidateConfig` accepts the resulting prefix**, so node gates, parents,
choice nodes, rank limits and the three separate level-unlocked currencies (class / spec / hero) are the
core's rules, not a second implementation. An unaffordable step is **skipped, not fatal** (patch 0179):
a build interleaves three trees whose currencies unlock at different levels, so one blocked hero step
must not hide valid purchases in the class tree; it is retried on the next level-up (the manager
re-checks when the level, spec or active config changes, and never per tick).

* the bot's spec has no config yet → `CreateTraitConfig` + `SetActiveCombatTraitConfigID` +
  `ApplyTraitConfig` (creating alone does not apply spells);
* a config exists → the same `UpdateTraitConfig` path a client's edit uses, which the core finalizes
  through `ApplyTraitEntryChanges` → `ApplyTraitEntry` → `LearnSpell`;
* **ownership**: the manager writes its own mark (`LocalIdentifier = -0x424F54`) and refuses to touch a
  config that is non-empty and unmarked - a human's build, or one an operator pinned - and it never
  creates a config for a spec that is not the bot's active one.
* spells granted this way are learned as *trait* spells (`LearnSpell(..., temporary = true, ...)`), so
  they are **not** rows in `character_spell`: the trait config is the source of truth and the core
  re-applies it at every login (`Player::ActivateTalentGroup` → the `ActiveForSpec` config →
  `ApplyTraitConfig`). A `character_spell` query is therefore the wrong oracle for "does the bot have
  its talents" - `character_trait_entry` (and the `ActiveForSpec` flag on the config) is the right one.

**Verified live (2026-09-27, image `411442dad81b`, after `import-talents.sh`):**
`Loaded 37 bot talent builds (3035 purchase steps, 0 rejected)` at boot, then
`Applied compiled talent selection to bot 'Trailbot' (spec 73, level 27)` and 18 more; the
`character_trait_config` rows the manager wrote carry `chrSpecializationId` = the bot's spec,
`combatConfigFlags = 1` (`ActiveForSpec`) and `localIdentifier = -4345684` (18 bots), and the ranked
`character_trait_entry` counts scale with level as a retail character's talent budget does
(`Havoctest` 45 at level 60, `Levelbot` 25 at 34, `Trailbot` 18 at 27, `Shank` 0 because its rogue
rotation has no build for the *Initial* pseudo-spec it still carries).

**What was not covered, and the policy for it (decided 2026-09-28).** A bot whose specialization is
still the `Initial` placeholder (`OrderIndex 4`: warrior 1446, paladin 1451, …) has no build, because
there is no real tree to fill - and those are precisely the open-world questing bots that never took
a role spec. **They now get a real specialization: a damage spec, and when the class has more than
one, the least-represented damage spec among the bots of that class** (diversity). It is applied only
to a bot on the `Initial` placeholder, never to one with a real spec and never against a pinned
`.bots rotation`, and the managers follow on their own: the rotation resolves from the new spec,
`BotTalentMgr` applies its compiled build, autogear re-scores on the next pass. The decision itself is
what matters here; the mechanism is the `BotSpecMgr` of slice `specpolicy` (the next patch of the
series once integrated) and its `.bots spec <bot> [<spec>]` command.

### The Cape vision chain: one object the guide names, four points the route stands on (patches 0181/0182, world SQL `2026_09_28_02`, item 84)

The Cape of Stranglethorn chain `26809 → 26810 Eliminate the Outcast → 26811 Through the Troll Hole →
26812 High Priestess Jeklik → 26813 Plunging Into Zul'Gurub → 26814 High Priest Venoxis` is a **vision of
Zul'Gurub**: the guide's own steps for 26811 and 26813 are `click …##204386` ("Zanzil's Portal"), and the five
objectives behind them are credit placeholders or actors this world database never spawns
(43245 / 43253 / 43257 / 43321 / 43323: zero `creature` rows each, no `KillCredit` mapping, no summoning
spell cast anywhere). `gameobject` had no `204386` row either, so the two `click` steps found nothing.

`local_sql_fixes/world/2026_09_28_02_world_cape_zulgurub_vision_chain.sql` spawns the object the guide
itself names - **one per point the route's steps stand on** (guids 397150…397153; two of those points are
16-20 yd apart on *different levels* of the same building, and a bot standing on one cannot walk to the
other, which showed up as `objective_unreachable` until the fourth spawn existed) - and gives it the
`OnGossipHello` → `CALL_KILLEDMONSTER` script (the quest-26736 shape) crediting all five placeholder
objectives to the player who uses it. `creature_queststarter (44084, 26814)` adds the one starter the chain
was missing (26814's declared starter 43323 has no spawn; Maywiki hands the whole chain over and is already
its ender). 26810-26813 carry `QUEST_FLAGS_AUTO_COMPLETE`, so they are turned in **from the player** - which
needed patch 0181 (`DoTurnIn` uses the bot's own guid as the reward source for such a quest, exactly what
`WorldSession::HandleQuestgiverChooseRewardOpcode` does with `object = _player`); no ender relation was
invented for them.

**Verified in the `cape84verify` slice** (level-30 human warrior, cursor on `accept 26810`, no manual
teleport): 26810, 26811, 26812, 26813 and 26814 each accept, credit, turn in and land in
`character_queststatus_rewarded`; 26813's own lines are
`guide point (-12230, -1450) is 17 yd away` → `walk 3 s` → `used gameobject 'Zanzil's Portal' (entry 204386)
for quest 26813` → `credited the spawn-less objective … objective total 0 -> 1` → `turned in quest 26813`,
and `objective_unreachable` no longer appears anywhere.

**The travel budget was raised for it (patch 0183, 2026-09-28).** 26812's step walks **1 868 yd** to the
vision area - 279 899 ms measured - while `Bot.Questing.TravelTimeout` was 240 s, so under the old default
the bot gave up 218 yd short (`objective_unreachable`) and 26813/26814 cascaded behind it. The default (and
the live config) is now **900 s**, which covers the longest legitimate guide walk measured with ~3x margin;
the price is that a genuinely stuck walk burns 900 s before the step is abandoned. The *real* fix for that
leg is the compiler carrying the guide's own `|invehicle` scene/vehicle step (the same gap item 112 recorded
for quest 26773) - the budget is the stopgap that makes the chain completable on the live settings today.

### The homeless NPCs' paid gossip clue — quest 26209 (patch 0081, 2026-09-26, roadmap item 46)

Quest 26209 "Murder Was The Case That They Gave Me" (Westfall) was not missing content: it is an
**interaction**, and the ledger's `objective_no_credit` row for it was a *controller* gap, not a data
gap. Its four objectives are `QUEST_OBJECTIVE_MONSTER` rows whose `ObjectID`s (42414-42417, "Furlbrow
Murder Info 001-004") have **no spawn anywhere**, so `Player::KilledMonsterCredit` is the only thing
that can credit them (credit is by *entry*: `UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_MONSTER, entry,
1, guid)`), and what delivers it in retail is the homeless NPCs around the Jansen Stead. They were
already in this data, spawned, with the gossip menu - but unreachable:

* `creature_template.npcflag = 0` on 42383 (Transient), 42384/42386 (Homeless Stormwind Citizen) and
  42391 (West Plains Drifter), so `Player::GetNPCIfCanInteractWith(..., UNIT_NPC_FLAG_GOSSIP, ...)`
  refused the window (both `HandleGossipHelloOpcode` and `HandleGossipSelectOptionOpcode` go through
  it, `NPCHandler.cpp:158/207`); `ainame` was empty, so no script could run either;
* `gossip_menu` 11635 and its two options already existed and were already bound to those four entries
  through `creature_template_gossip`: `GossipOptionID 38009` (free, "Did you see who killed the
  Furlbrows?") and **`38008`** ("Maybe a couple copper will loosen your tongue...", `BoxMoney = 2` -
  copper, taken by the core itself: `Player::OnGossipSelect` ends with `ModifyMoney(-cost)`);
* the guide the bots compile names exactly that option - `ZygorGuidesViewer/Guides-Retail/Leveling/
  ZygorLevelingAllianceCATA.lua:1174-1175`: `'|clicknpc West Plains Drifter##42391, Transient##42383,
  Homeless Stormwind Citizen##42384, Homeless Stormwind Citizen##42386` then `Select _"Maybe a couple
  copper will loosen your tongue. Now tell me, did you see who killed the Furlbrows?"_ |gossip 38008`,
  and `Obtain Clue #N |q 26209/N |goto Westfall/0 59.0,18.2` for N = 1..4.

**Data** - `local_sql_fixes/world/2026_09_26_02_world_quest_26209.sql` (idempotent, evidence comments in
the file): `npcflag |= 1` and `ainame = 'SmartAI'` on the four entries, plus SmartAI on the priced option
(event 62, menu 11635 / OrderIndex 1):

* one line rolls a random event phase 1..5 (`SMART_ACTION_RANDOM_PHASE_RANGE`);
* four lines, gated by `event_phase_mask` 1/2/4/8, credit clue 42414..42417 with
  `SMART_ACTION_CALL_KILLEDMONSTER` (target type 7 = the player who selected the option,
  `SmartScript.cpp:2851`). `Player::KilledMonsterCredit` accepts the entry with no spawn (only a quest
  flagged `QUEST_FLAGS_EX_NO_CREDIT_FOR_PROXY` would refuse an empty guid, and 26209 has `FlagsEx = 0`);
* phase 5 matches no line, so **1 bribe in 5 buys nothing** and the player bribes again - the "chance per
  attempt, a character may need to try an NPC more than once" the quest is about. One successful bribe
  grants *one* clue, never several;
* no spawn is added for 42414-42417 on purpose: the objective is credited by id, and a spawn would only
  create four killable, meaningless NPCs (the option is what grants the clue).

**Controller** (patch **0081**'s `BotQuestMgr::CreditGossipObjective`): an objective step whose quest has an
incomplete MONSTER objective whose creature entry has **no spawn in `world.creature`** is a credit
placeholder - there is nothing to hunt - so the bot walks to the step's own guide point and sends the two
packets a client sends: `CMSG_TALK_TO_GOSSIP` (this client's gossip-open opcode; the handler reads the
`NPC::Hello` form) and then `CMSG_GOSSIP_SELECT_OPTION` **for the menu's priced option**, read from the
menu the bot was actually offered. The core takes the money, the NPC's SmartAI credits. A bribe that
credits nothing is *retried* (throttled to one attempt a second, `BOT_PAID_GOSSIP_MAX_ATTEMPTS = 12` per
step) - that is expected behaviour here, not a refused credit; the priced NPC is only accepted within
`BOT_PAID_GOSSIP_RANGE = 60` yd of the guide point, which is what keeps a priced option in a town from
being mistaken for the quest's (this dataset has 22 priced gossip options in total, and the four hobos
stand 5 yd from the guide point `(-9824, 951)`).

**Verified** in the `slice-clue46` stack (`logs/worldserver/Server.log`; the bot's cursor was pointed at
the guide's Westfall block through `character_bot_route`):

```
Bot 'Levelbot' step 10 (objective) quest 26209: walking to 'Homeless Stormwind Citizen' (entry 42384) to pay for quest 26209
Bot 'Levelbot' paid 'Homeless Stormwind Citizen' (entry 42384, 2 copper) for quest 26209: objective total 0 -> 1
Bot 'Levelbot' paid 'West Plains Drifter' (entry 42391, 2 copper) for quest 26209: objective total 1 -> 2
Bot 'Levelbot' paid 'West Plains Drifter' (entry 42391, 2 copper) for quest 26209: objective total 2 -> 3
Bot 'Levelbot' paid 'Homeless Stormwind Citizen' (entry 42386, 2 copper) for quest 26209: objective total 3 -> 4
Bot 'Levelbot' turned in quest 26209 (quest level 26, bot level 26, 3600 xp)
```

`characters.character_queststatus_rewarded` holds `(9, 26209)` afterwards, and the ledger's
`objective_no_credit` row for 26209 (**occurrences = 66, last_seen = 2026-09-26 10:23:59**) did **not**
grow across the run - the bot's route no longer stalls on the quest. A second run (`Trailbot`, parked at
a hobo) caught the quest's *chance* in the act - a bribe that bought nothing, immediately followed by the
retry that bought the clue:

```
Bot 'Trailbot' step 10 (objective) quest 26209: paid 'West Plains Drifter' (entry 42391, 2 copper) and quest 26209 credited nothing (attempt 3/12)
Bot 'Trailbot' paid 'Homeless Stormwind Citizen' (entry 42386, 2 copper) for quest 26209: objective total 2 -> 3
```

The option's price is **2 copper**, not the 1 copper the request mentioned: `gossip_menu_option.BoxMoney`
and Wowpedia's own box text ("Are you sure you want to give this hobo money? 2 copper") agree on 2, so the
existing retail row was left alone - the bot's log line reports the menu's own `BoxMoney`, and the
deduction is the core's (`Player::OnGossipSelect` -> `ModifyMoney(-cost)`; not measured on a bot's money
separately). The free option 38009 credits nothing (retail's free branch is the one that mostly turns the
hobo hostile); the priced one is what the guide instructs and what the quest is completable through.

### `SQL Fixe.sql` — the mount fixes: the foreign file was not applied (item 63 shipped its own, 2026-09-26)

`SQL Fixe.sql` (repo root, 590 lines, tracked) is foreign data from an older build: its own first line says
*"The lines have not been updated on the new server"*, its `VerifiedBuild`s are 56110/64502 and ours are 69497.
Its mount sections (lines 353-441) cover the Traveler's Tundra Mammoth (H `61447` / A `61425`), the Trader's
Gilded Brutosaur (`465235`) and the Grand Expedition Yak (`84101`). **Verdict: not cleanly applicable - nothing
from it was applied**, because every column it needs exists here (so it would apply *silently*) while our data is
already newer:

* **The mammoths are fully wired in our TDB**: `creature_template` 32640/32633 with `VehicleId` 313/312, the
  passengers 32641 `Drix Blackwrench` / 32642 `Mojodishu` / 32638 `Hakmud of Argus` / 32639 `Gnimo` with their
  npcflags, the `vehicle_template_accessory` pairings, and the SmartAI at the very same `entryorguid`s the file
  writes (`source_type 0` triggers 32638/32639/32641/32642 and `source_type 9` bodies 3263800/3263900/3264100/
  3264200). Its `REPLACE INTO` rows would replace current rows with older ones.
* **The Brutosaur block is not applicable as written**: it repurposes entry **305 `White Stallion`** as the mount's
  vehicle (`creature_template` REPLACE + `vehicle_template_accessory` -> 231085/231086 + `npc_spellclick_spells
  (305, 465235, 1, 0)` + seat exits 24814/24815). Its *entry choice* turned out to be faithful - the mount aura's
  `EffectMiscValue1` **is** 305 (see the shipped file below) - but the block rewrites 305 from an older build and
  adds a spellclick row the mount does not need, which would make the one *spawned* 305 (map 1, `-8336 770`)
  clickable to mount. Its author hacked around the same missing-template gap roadmap item 63 records.
* **The Yak is wired too** (`62809` -> `62821 Mystic Birdhat` seat 0, `62822 Cousin Slowhands` seat 1). What we lack
  is only flavour: `creature_text` for 62821/62822 is empty, and so is `vehicle_seat_addon` for seats
  11333/11334 (yak; the brutosaur's own 24814/24815 exits shipped with item 63). That addition is safe (pure
  addition, no overwrite) and is *not applied* either - it fixes nothing that is broken.
* **Its "dungeon finder entrances" block (lines 40-334, 291 `lfg_dungeon_template` rows) does not cover the
  Dragon Isles dungeons**: it carries legacy ids (204 ... 2290, 61609-era) and no `2356`/Neltharus/map 2519, so it
  does **not** close the gap that leaves the LFG teleport target at `(0,0,0)` (roadmap items 49/52). Our DB has
  37 `lfg_dungeon_template` rows and none for those dungeons.
* Unassessed (per-row only, same "overwrite with an older build" pattern): Haranir races, NPC Morae 17434, a
  `class_expansion_requirement` row, two self-labelled *temporary* spell fixes (Glacial Advance 194913, Frozen
  Dominion 377226) and quest 78531 Urgent Recovery.

**Item 63 shipped from this assessment (world SQL `2026_09_26_03_world_brutosaur_vehicle.sql`, live 2026-09-26
19:33:29).** The client's own data decided the ids: `SpellEffect` for `465235` has `EffectMiscValue1 = 305`, i.e.
**305 *is* the creature the mount aura creates** - compare the working passenger mounts (`61447` -> `32640`, whose
`VehicleId 313` is what makes the mammoth work) - so the shipped file gives 305 `VehicleId = 8702` (the kit with
seats 24814/24815), the two `vehicle_template_accessory` rows in our working mounts' `summontype 6, summontimer
30000` shape (Melanie `231086` seat 0, Killia `231085` seat 1), the auctioneer/mail npcflags and the seat exits,
and takes nothing else from the foreign file - no `REPLACE INTO creature_template`, no `npc_spellclick_spells`
row. The seated passengers are server-side observable; the auction and mail **frames** need a real client, so the
summon-and-look check is the reporting user's. File inventory: *Current fixes* above.


### The Dragon Isles dungeon entrances — where an LFG teleport lands (`slice/slice-dungeondata`, 2026-09-26, roadmap items 49 + 52)

`BotLfgMgr` (patch 0080) can fill a queue and take a five-bot party to LFG state `dungeon` with no client
anywhere, but the **teleport target** was missing: with no `lfg_dungeon_template` row (and no usable
`areatrigger_teleport`) for a Dragon Isles dungeon, the party landed at the map's origin — the kept
`LfgVerify` logs show `Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0`.
The data gap is closed; the derivation and the recipe are below.

**The code path (all of it is world data, no C++)**

* `LFGMgr::LoadLFGDungeons` (`LFGMgr.cpp:218-269`) reads `lfg_dungeon_template` and copies the row's
  `position_x/y/z/orientation` into `LFGDungeonData::x/y/z/o` — that table is the *only* source of the LFG
  teleport target (`.name` is informational; the map comes from `LFGDungeons.db2`).
* `LFGMgr::TeleportPlayer` (`LFGMgr.cpp:1437-1461`) teleports to exactly those values:
  `player->TeleportTo({ .Location = WorldLocation(mapid, x, y, z, orientation), .LfGDungeonsId = dungeon->id })`
  (`fromOpcode` = the bot's own server-side call, so no group member's position is borrowed).
* A dungeon whose row is *absent* (or all-zero) falls back to `sObjectMgr->GetMapEntranceTrigger(dungeon.map)`
  (`ObjectMgr.cpp:7295`), which scans `areatrigger_teleport`. This world DB has **zero** `areatrigger_teleport`
  rows whose `PortLocID` is a `world_safe_locs` row on a Dragon Isles instance map, so the fallback logs
  `Failed to load dungeon <name> (Id: <id>), cant find areatrigger for map <map>` and `continue`s — and that
  `continue` **also skips the `CachedDungeonMapStore[...]` insert two lines below** (`LFGMgr.cpp:276-277`),
  which is why a random *category* join (`JoinLfg(bot, roles, {2350})` → `GetDungeonsByRandom(2350)` →
  `CachedDungeonMapStore[172]`) was refused with `Result: 34` / `LFG_JOIN_NO_SLOTS` and why the fixed rows fix
  the category path too.

**Deriving the rows from the client's own data** (49 rows, one per LFG id; the file is
`local_sql_fixes/world-staging/2026_09_26_06_world_lfg_dragon_isles_entrances.sql`, evidence in its header)

1. `LFGDungeons.db2` gives each id's `TypeID`/`MapID`/`DifficultyID`/`GroupID`/`RandomID` — the eight five-man
   maps are 2451 Uldaman, 2515 Azure Vault, 2516 Nokhud Offensive, 2519 Neltharus, 2520 Brackenhide Hollow,
   2521 Ruby Life Pools, 2526 Algeth'ar Academy, 2527 Halls of Infusion. `Map.db2` names them and confirms
   `InstanceType = 1` / `ExpansionID = 9`; `MapDifficulty.db2` supplies the gate the core itself applies
   (`if (TypeID != LFG_TYPE_RANDOM && !GetMapDifficultyData(MapID, DifficultyID)) continue;`), so only ids the
   core actually loads are written.
2. Each of those maps has **exactly one** `world_safe_locs` row *on that map* — the instance-entrance safe loc
   the client's own entrance areatrigger resolves to (`Player::GetInstanceEntrance` reads the same table):
   `100028` Neltharus (70.6448, -779.064, 72.6027), `100030` Ruby Life Pools, `100024` Brackenhide Hollow,
   `100020` Halls of Infusion, `100026` Nokhud, `100018` Algeth'ar, `100022` Azure Vault, `100032` Uldaman.
   `world_safe_locs` is this server's copy of the client's WorldSafeLocs data (TDB import; ids 1/2/100 are the
   classic DBC ids), and it is corroborated twice: `game_tele` ships a `<X>Dungeon` row per dungeon at the
   **same** coordinates (delta 0.0 on all 24 floats) whose `orientation` is `Facing * pi/180` to <5e-6 rad, and
   the map-2444 open-world half of each pair sits adjacent in id order.
3. Not derivable, so **not** written: `areatrigger_teleport` (the open-world AreaTrigger id → safe loc pair).
   `AreaTrigger.db2` has no row on map 2444 within 80 yd of any of the eight portal positions, and the client's
   modern entrance teleports live in `AreaTriggerCreateProperties` / `TieredEntrance` / `JournalInstanceQueueLoc`,
   none of which this core loads (wowdb2 has no layout for them). It is also not needed: with a
   coordinate-bearing row the fallback is never reached. Not covered either: the three raid maps (2522 Vault of
   the Incarnates, 2549 Amirdrassil, 2569 Aberrus) and 2579 Dawn of the Infinite — no `world_safe_locs` entrance
   row exists on 2522/2549/2579 at all, and 2569's single row is a raid entrance (outside item 49's ask).

**A reader quirk found on the way (wowdb2, for the owner to fix).** `LFGDungeons.db2`'s `Name` column decodes
**one `record_size` (36 bytes) past** the real string start, so names come out as suffixes (`e Hollow` for
2356, `alls of Infusion` for 2360) — while every *numeric* field is correct. Cross-check: the core's own load
errors print the right names and the right maps for exactly those ids (`Failed to load dungeon Neltharus
(Id: 2357), cant find areatrigger for map 2519`, `Ruby Life Pools (Id: 2360) … 2521`, `Algeth'ar Academy (Id:
3119) … 2526`), and the 49 ids the core lists there are **exactly** the 49 ids the file writes. `Map.db2`
strings decode correctly, so names were taken from there. Any future LFG/client-data question should read
`Name` from `Map.db2` or the core log, not from `wowdb2 … LFGDungeons`.

**Verified end to end in `slice/slice-dungeondata`** (its own reflinked DB, patch-0080 binary
`dd69faa7a798`, config `Bot.Dungeon.{Enabled,QueueWithoutPlayer}=1`, `DungeonId=2356`, `PartySize=5`,
`Bot.AutoLogin.Min=Max=6`, `Logger.lfg=2,Console Server`; SQL applied by hand, worldserver restarted):
`>> Loaded 84 lfg dungeon templates in 1 ms` (86 rows in the table: the 49 new ones all resolve, the 2
pre-existing bad ids are the same 2 the live stack drops), **zero** `contains coordinates for wrong dungeon`
lines, five bots with no human take LFG dungeon 2356, and all five teleports now read
`Player <bot> is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0`.
`.bots position` then reads the party **on map 2519 inside the instance** and they walk (`Trailbot`
`(-470.1, -724.5, 71.3)` → `(-832.4, -687.9, 70.4)`; `Levelbot` `(-1030.9, -721.7, 67.5)` →
`(-1394.6, -702.8, 65.8)`; the landing spot is `(70.6, -779.1)`). The `Could not load MMAP
name:Neltharus, id:2519, x:31, y:32 … result: 2` lines are the tiles *outside* the extracted navmesh
(`mmaps/2519_*.mmtile` exists for 31_33, 31_34, 32_32-34 and 33_33 only; the tiles the party walks in
load), not a blocker. What still blocks past the landing: **fighting**.
Map 2519 has **no creature spawns in this world DB** (`world.creature` count 0; 2516/2519/2520/2527 are all
empty — only 2451, 2515, 2521 and 2526 ship creatures), and no bot code runs an instance yet
(`BotGoal::Dungeoning` is still a placeholder, item 49's later step), so the party simply walks toward its
quest-guide point. The entrance data is done; the instance population and the dungeon goal are not.

**Two log-reading gotchas, and item 52's category blocker closes with the same rows.**

* A `Result: 6` LFG teleport line does **not** mean the party failed to enter. `LFGMgr::TeleportPlayer`
  takes the `else` branch — `error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` (6) plus a
  `SMSG_LFG_TELEPORT_DENIED reason: 6` — whenever the member is *already* on `dungeon->map`, and still logs
  `Result: 6` for the teleport it correctly skipped. A re-run whose party was already inside Neltharus logged
  exactly that for all five while they stood in the instance (kept as `Server-2356-already-inside.log`); only a
  teleport from another map reads `Result: 0`.
* With a coordinate-bearing row present, the `continue` that used to skip the
  `CachedDungeonMapStore[group]` insert (`LFGMgr.cpp:276-277`) never fires, so the *random category* path is
  restored too: `Bot.Dungeon.DungeonId = 2350` (Random Dungeon (Dragonflight)) now queues
  (`SMSG_LFG_JOIN_RESULT … checkResult: 0`), forms the group and teleports the party to the concrete dungeon
  the finder picked — `map 2527 (x: -0.370431, y: 228.269, z: 20.8162) Result: 0`, i.e. 2364 Halls of Infusion
  (kept as `Server-category-2350-run.log`) — where item 52 recorded `LFG_JOIN_NO_SLOTS` for the same call.

### `prereq_missing` triaged per chain head (2026-09-26, slice `slice-prereq`)

The ledger's biggest bucket (`prereq_missing`, 364 open rows / 4 516 `occurrences`) is **not** one defect: it is
the successor side of whatever blocks a chain head. Triage therefore walks each row's `detail` back to the head
it hangs off and asks what the *head* actually is. Re-read the live table with recency, never with hits:

```bash
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits,
          SUM(last_seen > NOW() - INTERVAL 3 HOUR) live FROM bot_problematic_quests
     WHERE fixed=0 GROUP BY reason ORDER BY hits DESC;"
# the rows the *running process* saw (its start time is in the banner: 2026-09-26 13:40:17 -0700):
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, LEFT(detail,90) detail, occurrences, decision, last_seen
     FROM bot_problematic_quests WHERE reason='prereq_missing' AND fixed=0
      AND last_seen > '2026-09-26 20:40:00' ORDER BY last_seen DESC;"
```

**Measured 2026-09-26 21:09 UTC**: 670 rows total, 485 open / 185 fixed; `prereq_missing` 364 open / 4 516 hits,
of which **43 rows / 848 hits are inside the current process run** (the rest is a stale tail whose `last_seen`
predates it, mostly Westfall). Every one of the 43 hangs off **nine** heads:

| head | what blocks it | class | live rows / hits |
|---|---|---|---|
| 26729 `Water Elementals` (+26730) | giver **43885 has no `creature` spawn** | data | 6 / 120 |
| 26742 `Bloodscalp Insight` | giver **43886 has no spawn** | data | 3 / 60 |
| 26745 `Favored Skull` (+26746) | giver **42736 has no spawn** | data | 6 / 109 |
| 26749 `Priestess Thaalia` (+26772-26776) | giver **43884 has no spawn** | data | 13 / 242 |
| 26723 `The Fate of Morbent Fel` (+26722/26724/26725/26753/26754) | giver **43861 has no spawn** | data | 5 / 90 |
| 26340 `The Hunt` (→ 583) | the prerequisite is Horde-masked, the Alliance route accepts 583 straight from Barnil Stonepot | ours → route artifact | 3 / 64 |
| 195/196 `Raptor Prowess` (→ 197) | **the `turnin` step carries no coordinate**, so a COMPLETE quest is never handed in | ours → bot_gap | 1 / 39 |
| 26720 `A Curse We Cannot Lift` (→ 26760) | item 62's own `quest_item_missing` (the head sits INCOMPLETE) | other bucket | 1 / 31 |
| 26793 `The Weathered Grave` (→ 26794-26797) | head reported COMPLETE, `turnin` coordinate *and* ender fine, cursor left the step with no turn-in line | unverified → needs_recheck | 4 / 65 |

The two `ours` findings are controller gaps, both fixed by that patch:

* **A guide step with no coordinate had no walk target at all.** Zygor puts the coordinate on a sibling
  `talk`/`kill` row, and the compiled routes keep that shape: **1 455 `accept` and 1 449 `turnin` rows** in
  `characters.bot_guide_step` carry `coord_frame IS NULL` (2 of the 24 437/23 970 of those actions; the
  Northern Stranglethorn "Tiger/Raptor" chain 186-197 is entirely made of them). `MoveToResolved` then logged
  `no usable coordinate to travel to; skipping` and advanced, so the giver was never reached (the quest stays
  NONE behind its `accept`) or the ender never reached (a COMPLETE quest stays COMPLETE and every successor
  records `prereq_missing`). `MoveToResolved(bot, state, step, npcId)` now falls back to the nearest spawn of
  the giver/ender the caller already resolved (`FindCreatureSpawn`, cached per entry, bot's map only). The
  quest's own POI confirms the target: 187's `quest_poi -1` blob is `(-11636,-81,16)` and 717's spawn is
  `(-11636.2,-80.8,16.3)`.
* **The successor cascade did not cover a prerequisite this bot can never take.** 0068/0071 skip a successor
  whose blocking quest was given up on or has no starter of any kind; 583 "Welcome to the Jungle" instead sits
  behind 26340 "The Hunt", whose race mask (12261800583900083122) excludes every Alliance race while the
  Alliance family of the same compiled guide accepts 583 from Barnil Stonepot (716). `DoAccept`'s cascade now
  also skips when `BlockingPrerequisiteIsVariantForBot` (race/class mask; deliberately not level, which a bot
  can outgrow) holds.

**The residual is not the controller's to fix, and the numbers say so.** The Westfall super-chain
(26209 → 26214 → 26215 → … → 26761, 96 open rows / 1 693 hits, `last_seen` ≤ 17:59) is downstream of quest
26209's uncreditable objectives (item 46's fix, world SQL `2026_09_26_02` + patch 0081); every one of its rows
is `route_artifact`. And a successor whose bot cursor is already *past* an unaccepted head (Trailbot at step
236, `accept 26730`, with 26729 never taken) cannot be helped by any walk: the rewind only targets quests *on the
log*, so the row is re-recorded **once per route pass** — measured: 26730 (race 1, class 1) went from 12 to 13
`occurrences` in one pass (~6 min), not per tick, because `GivenUpQuests` skips the successor as a unit for the
rest of the route (0068/0071). Changing that count-up (`occurrences`) would delete the only signal that says the
route is still stuck there, so it was deliberately left alone.

**Data fix staged**: `local_sql_fixes/world-staging/2026_09_26_01_world_northern_stranglethorn_quest_givers.sql`
— five `creature` spawns (guids 397130-397134, a verified-free block) for 43885/43886/43884/42736 at their quest
POIs (and 43861 at Sven Yorgen's) with the per-row evidence in the header. Applied by hand to the slice
(clone DB) and verified there, not applied to the world DB.

**Decisions written** (`.bots problems decide <quest> prereq_missing <decision>`, 32 rows, all confirmed with
"is now '<decision>' (fixed is unchanged)"); the same effect as SQL for the live ledger:

```sql
UPDATE bot_problematic_quests SET decision='data_gap' WHERE reason='prereq_missing'
  AND quest_id IN (26722,26724,26725,26730,26731,26743,26746,26747,26753,26754,26772,26773,26774,26775,26776);
UPDATE bot_problematic_quests SET decision='bot_gap' WHERE reason='prereq_missing'
  AND quest_id IN (187,188,192,195,196,197);
UPDATE bot_problematic_quests SET decision='route_artifact' WHERE reason='prereq_missing'
  AND quest_id IN (193,26737,26760,583);
UPDATE bot_problematic_quests SET decision='needs_recheck' WHERE reason='prereq_missing'
  AND quest_id IN (26733,26739,26765,26794,26795,26796,26797);
```

**Verified in `slice/slice-prereq`** (own reflinked DB, the `slice-prereq` binary, `Bot.AutoLogin.Min=Max=4`, the
staging SQL applied by hand, worldserver restarted; two bots parked with `.bots logout`, their
`character_bot_route` cursor and `characters` position written by hand — nothing injected into a quest state
that the bot did not earn). Both `prereq_missing` mechanisms, verbatim:

```
# accept half: the giver is not spawned before the fix and is 660 yd away after it (bot at (-11850,183))
Bot 'Furybot' step 224/617 (accept) quest 26745 npc 0: no coordinate
Bot 'Furybot' step 224 (accept) quest 26745: giver 42736 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Furybot' accepted quest 26745 (quest level 20, bot level 20)

# turn-in half: 195 COMPLETE on the log, cursor on its coordinate-less turn-in step, 1249 yd from the ender
Bot 'Levelbot' step 283/617 (turnin) quest 195 npc 0: no coordinate
Bot 'Levelbot' step 283 (turnin) quest 195: ender 715 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Levelbot' turned in quest 195 (quest level 26, bot level 26, 3600 xp)
Bot 'Levelbot' skipped 5 already-satisfied step(s), now at 289/617     # …and 196's kill step ran: 197's chain is live again
```

`grep -c "no usable coordinate to travel to; skipping"` over that whole run: **0** (the live stack, on the
pre-patch binary, printed it for every one of those steps: `Bot 'Jonah' step 224 (accept) quest 26745: giver
42736 not in range …` / `… no usable coordinate to travel to; skipping`). One regression found *by* that run and
fixed in the same patch: MoveToResolved's own `DiagStep` line alternated with the caller's, and `DiagStep`'s
throttle is keyed by `(step, reason)`, so the pair logged both lines every tick of a long walk — the fallback is
now deliberately silent.

### The give-up set survives a relog (2026-09-27, slice `PrereqCascade`, roadmap item 98)

`prereq_missing` **26775** (99 occurrences) / **26776** (92) were the hottest open rows and still live although
0067/0068/0071 record a successor whose prerequisite was abandoned **once** and skip it as a unit. The skip was
working: within one pass the successor's accept is entered once, the cascade's `emplace(...).second` branch fires
and `AdvancePastQuest` skips the rest of its steps. What the pair shows is the **lifetime of the guard those
branches rest on** — `State::GivenUpQuests` is cleared by `EnsureStarted` on every login
(`BotQuestMgr.cpp:2620`) and the whole state is erased by `StopBot` at logout (`:3156`) — so a bot resuming the
*same guide* started the pass over: it re-ran the head's rewinds, re-attempted every successor accept and
re-recorded every row. Measured live with no data change: 26775 99 -> **105** and 26776 92 -> **98** between
06:35 and 07:22 UTC, each re-hit within seconds of a relog (the live log's `06:31:12 give up on 26773` ->
`06:31:15 skipping 26776` sequence repeats once per session, and the route's own `requeueing unfinished quest
26736 at step 61` leaves the cursor *before* the chain again, so the next pass walks straight back into it).

`character_bot_route` — already the bot's per-guide memory that survives a restart (`guide_key`, `step`, `goal`)
— now carries the give-ups too, in the new `giveups` column (`quest=head:reason` entries): written by
`SaveRouteCursor` (throttled with the cursor, and on logout through `FlushRouteCursor`) and restored into
`State::GivenUpQuests` when the cursor is resumed. An entry is restored only while the ledger still holds its
head + reason **open** (`BotMgr::HasOpenQuestProblem`, the new reader of the `fixed` flag), so `.bots problems
fix` remains the retry channel: closing the row makes the quest attemptable again at the next login, and a route
selected from scratch still starts with nothing abandoned.

Measured on `slice/prereqcascade` (Human Warrior 25, race 1 class 1, seeded onto the live chain: 26773
INCOMPLETE, cursor at step 227 of the 310-step Northern Stranglethorn route, the zone content between the chain's
accepts rewarded as the live bots have it), three relogs per arm:

| arm | 26773 `objective_no_credit` | 26774 | 26775 | 26776 |
|---|---|---|---|---|
| before | 1 -> 2 -> 3 | 9 -> 10 -> 11 | 14 -> 15 -> 16 | 9 -> 10 -> 11 |
| after | 4 (once) | 12 (once) | 17 (once) | 12 (once) |

Every *before* relog re-ran `giving up on quest 26773 after 3 rewind(s)` and re-recorded all three successors;
after, the first session (empty cursor blob) records each row once and every later relog logs `resumed 4
quest(s) … had already given up on for it` and records nothing (the rows stay at 26775 oc 17 / 26776 oc 12 while
the bot walks on). The class this closes is every row a bot's own route abandoned: 589 open guide-scoped rows
carry 6 274 hits of which **5 685 are repeats** - the give-up reasons alone are 530 rows / 5 882 hits / 5 352
repeats (`prereq_missing` 397 / 4 990, `objective_no_credit` 85 / 704, `quest_declined` 27 / 122,
`step_kills_bot` 21 / 66; 07:21 UTC). The chains already carrying a head note are 26773 ->
26774/26775/26776, 26730 -> 26731, 26746 -> 26747, 26795 -> 26796/26797, 26742 -> 26743, 26729 -> 26730,
26736 -> 26737, 26809 -> 26810-26814, 26599 -> 26600/26602, 26732 -> 26733, 26684 -> 26685.

**Trade-off, deliberately taken:** a row's `occurrences` no longer counts up once per relog. The "this route is
stuck here" signal is the open row itself (still written once, with `last_seen`, `detail` naming the head) plus
the per-login resume line — the previous note in this file ("changing that count-up would delete the only
signal") is what item 98 was filed against, and the roadmap asked for the once-only recording.

### The chain heads behind `prereq_missing`, classified and closed (2026-09-27, slice `prereqheads`, roadmap item 112)

`prereq_missing` (414 open rows / 5 117 hits at 2026-09-27 09:00 UTC) is the *successor* side of whatever blocks a
chain head. The head of a row is the quest its own `detail` names (`prerequisite quest N not rewarded (it is
none|incomplete|complete)`); a head may itself be a blocked successor, so the *root* is found by following both
the `prerequisite quest N` names and the `dependent previous quests ...` lists the structural refusals carry (the
Westfall super-chain only reaches its root through the latter: 26215 is refused for 26214+26213, which are refused
for 26209). The table is regenerated by `dev-tools/quest-ledger/item112-heads.tsv`'s own script (187 heads
post-closure, one row each: own rows/hits + reasons, blocked rows/hits, root, dead objective, provided item,
verdict), and the closure applied to the live ledger is
`dev-tools/quest-ledger/item112-closure.sql` (215 rows / 3 605 hits closed, 22 re-opened).

**Proving queries.** The three that decided every row:

```sql
-- 1. a head that can never be completed: its own MONSTER objective has no deliverer anywhere
SELECT qo.ID, qo.ObjectID,
       (SELECT COUNT(*) FROM world.creature c WHERE c.id=qo.ObjectID)                                   AS spawns,
       (SELECT COUNT(*) FROM world.creature_template ct WHERE ct.KillCredit1=qo.ObjectID
              OR ct.KillCredit2=qo.ObjectID)                                                            AS killcredit,
       (SELECT COUNT(*) FROM world.smart_scripts ss WHERE ss.action_type IN (12,33)
              AND ss.action_param1=qo.ObjectID)                                                         AS scripted,
       (SELECT COUNT(*) FROM world.event_scripts es WHERE es.command IN (8,10)
              AND es.datalong=qo.ObjectID)                                                              AS event_script,
       (SELECT COUNT(*) FROM world.creature_summon_groups csg WHERE csg.entry=qo.ObjectID)              AS summon_group
FROM world.quest_objectives qo WHERE qo.QuestID = <head> AND qo.Type = 0;
-- all-zero => the objective can only be delivered by a scripted interaction, which for this data does not exist

-- 2. a head whose giver never spawned (the slice-prereq class), fixed live on 2026-09-26
SELECT cqs.id, (SELECT COUNT(*) FROM world.creature c WHERE c.id = cqs.id)
FROM world.creature_queststarter cqs WHERE cqs.quest = <head>;
-- 43884/43885/43886/42736/43861 (quests 26749/26729/26742/26745/26723) were 0 until
-- local_sql_fixes/world/2026_09_26_07_world_northern_stranglethorn_quest_givers.sql, applied 2026-09-26 21:31:32

-- 3. the retry channel's own clock: `world.updates.timestamp` vs the rows' `last_seen`
SELECT name, timestamp FROM world.updates WHERE name IN ('2026_09_26_02_world_quest_26209.sql');
SELECT MAX(last_seen) FROM characters.bot_problematic_quests
 WHERE fixed=0 AND reason='prereq_missing' AND quest_id BETWEEN 26200 AND 26800;   -- 2026-09-26 17:59:54
```

**The two big closures.** (a) The **Westfall super-chain** (161 rows / 2 882 hits, root 26209) is *fixed*: the
quest's four spawn-less objectives (42414-42417, the "Clue #N obtained" placeholders) are credited by the
gossip-select SmartAI rows `2026_09_26_02_world_quest_26209.sql` installed at 19:33:29, and the chain's newest row
predates it by an hour and a half. (b) The **proven-dead heads** — 26773 (creature 42840 "Captured Lashtail
Hatchling"), 26775 (42881-42884), 26297 (42680), 26713 (486/334), 26646 (43574), 26760 (43969), 26727 (43862),
26739 (42742), 26809-26813, 26364, 26633, 26085, 26208, 28504, 65436, 66577, 66589 — where query 1 returns all
zeros: their *cascade* rows are closed with the proof in `detail` and `decision='data_gap'` while the head's own
give-up row stays open, because that row is both the work item and what `RestoreGivenUpQuests` checks
(`HasOpenQuestProblem(head, reason)`) — closing a *successor* changes no behaviour, closing a *head* does.

**The negative control, and why 22 rows were re-opened.** Item 108's own-item path
(`BotQuestMgr::TryUseQuestItemOnObjective`) is the remaining route for any head the quest hands its own tool to,
so a head whose `quest_template.StartItem` is set was **not** written off: 26646 (60384), 26085 (56809), 26364
(58253), 26809-26813 (58963/60374) kept their rows (22 rows / 111 hits re-opened with
`CLASSIFIED (item 112): NOT written off - head N provides its own quest item I`). 26674 (59363) is the canonical
case and was never closed. The five `26773`/`26774`/`26775`/`26776` and `26814` rows that *were* closed are heads
with `StartItem = 0`.

**The `|invehicle` half is ours: a new ledger key, `objective_step_unactionable` (patch `slice/prereqheads`).**
26773's Zygor block is `accept See Raptor##26773` / **`Begin the Mind Vision |invehicle`** / `Complete the Mind
Vision |q 26773/1` / `turnin See Raptor##26773`, and the compiler maps `Begin the Mind Vision` to an `objective`
step of its own **with no `|q`** (`tools/guide-compiler/compile_guides.py:402-408`), so the step the bot lands on
carries quest 26773's objective index and *nothing it can do*: no coordinate, no NPC, no gameobject, no item.
`DoHint`'s tail advanced past it, the turn-in found the objectives pending, and `RewindToQuestObjectives` burned
`REWINDS_BEFORE_GIVING_UP` (3) turn-in budgets — nine minutes at the default `Bot.Questing.TurnInTimeout = 180` —
before recording an **objective** failure for a step that was never attempted. `BotQuestMgr::QuestHasActionableStep`
now asks whether the quest's own steps offer anything executable at all (a kill/mob/collect/use/cast/click step, a
hint step with a coordinate / NPC / gameobject / item, or a gameobject `click` inside the quest's own block that
the compiler could not bind to it); when they do not *and* the remaining objective is undeliverable
(`DescribeUndeliverableObjectives`), `DoHint` records `objective_step_unactionable` and gives the quest up at the
step, and `RewindToQuestObjectives` refuses to rewind into such a quest at all. No existing key changed meaning:
`objective_no_credit` still means "the objective credited nothing", `objective_unreachable` "the walk never
arrived", and the new one says the step was never executable. The honest durable fix for the *cause* is for the
compiler to carry the `|invehicle` marker onto the quest's own objective step (a new `bot_guide_step` column), which
needs a route re-import; this patch makes the ledger tell the truth without that migration.

**A/B on `slice/prereqheads`** (own reflinked DB, one bot seeded onto the chain: cursor at the block's objective
step, quest 26773 INCOMPLETE, `giveups` cleared; `Bot.Questing.TurnInTimeout = 20` so the before-arm's three
rewinds fit the observation window; same DB, same fixture, only the binary differs — md5 of the two artifacts in
`stacks/prereqheads/deploy/`):

```
# before (image binary 880d1ba7317f, bots branch) - the row is written at the TURN-IN (step 230)
Bot 'Trailbot' retrying quest 26773 objectives (step 228, objective, attempt 2)
Bot 'Trailbot' step 228/310 (objective) quest 26773 npc 0: no coordinate
Bot 'Trailbot' step 228 (objective) quest 26773: objective step without a coordinate, no usable quest item and no matching NPC
Bot 'Trailbot' step 230 (turnin) quest 26773: objectives still pending (objective total 0)
Bot 'Trailbot' giving up on quest 26773 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
#   ledger: 26773 objective_no_credit race 1 class 1, step_index 230, first_seen 2026-09-27 11:01:06

# after (slice/prereqheads 64de2730e0f2+) - the row is written at the STEP (228), no rewind
Bot 'Trailbot' step 228/310 (objective) quest 26773 npc 0: no coordinate
Bot 'Trailbot' step 228 (objective) quest 26773: objective step without a coordinate, no usable quest item and no matching NPC
Quest defect (quest 26773, reason objective_step_unactionable, kind quest, race 1, class 1, guide '...Northern Stranglethorn (10-70)' step 228): the step this quest's objective lands on is an objective with no coordinate, no NPC, no gameobject and no item, so the controller never runs it (the guide's own line for it is an interaction the compiled route does not carry - Zygor's `|invehicle` vehicle/scene step is the shape); objective 265426 (creature 42840) has no spawn anywhere and no creature_template names 42840 in KillCredit1/KillCredit2, so nothing can credit it
Bot 'Trailbot' giving up on quest 26773 without rewinding: every step of it the controller could run is spent (objective total 0): the ledger row is 'objective_step_unactionable'; moving past its steps
#   ledger: 26773 objective_step_unactionable race 1 class 1, step_index 228, first_seen 2026-09-27 10:54:59
```

**Ledger before/after** (`SELECT reason, COUNT(*), SUM(occurrences) ... WHERE fixed=0`): open rows 617 -> 402;
`prereq_missing` 414 / 5 117 -> **207 / 1 645**; `quest_declined` 27 / 135 -> 22 / 72; closed rows 230 -> 445.
Nothing was deleted: every one of the 215 closed rows keeps its history and gained a
`CLASSIFIED (item 112): ...` tail naming the head and the proving query's result, plus a decision
(`data_gap`). **Left open on purpose:** 77 of the 187 heads still carry their own unresolved defect — 21
unclassified (no own row and no dead objective: they are blocked by a *successor* that has one),
`step_kills_bot` 12+, `not_takeable` 5, `no_starter` 4, and every head whose `StartItem` is set. The blunt gap
list is the `verdict` column of the head table.

### The ready popup's *pre-accept* role line is the client's, and cannot be driven from the server (2026-09-27)

The Dungeon Finder's **"Dungeon is ready"** popup draws its `Your Role` line from the client's own proposal data, and
before the group exists that data holds **no role at all** — `GetLFGProposal()`'s role comes back `"NONE"` (measured live
via `/run`), the member list is a stub (names `nil`), and the client's Lua turns `"NONE"` into `"DAMAGER"`
(`LFGDungeonReadyPopup_Update`). Once the proposal is accepted and the group exists the same client is **correct**:
`UnitGroupRolesAssigned("player")` reads `HEALER`/`TANK`/`DAMAGER` for the whole party.

**Do not chase it.** Every field that could plausibly drive that line was varied live on a *fresh* popup (the popup is
drawn once per proposal and never redraws — walking a value while it is open proves nothing, which cost this session
several rounds) and **none** changed it:

| field (all varied, fresh popup each) | result |
|---|---|
| the proposal's per-member role byte — the raw mask, then every id from the four candidate spaces (a 0..9 walk), and a `uint32`+bits / `uint8`+bytes / `uint32`+bytes record layout | still "Damage" |
| the proposal's **promised-shortage-role** byte (`4`) | still "Damage" |
| the three tail flags written *before* that byte (the one-byte-shift hypothesis) | still "Damage" |
| `SMSG_LFG_UPDATE_STATUS.RequestedRoles` as a *single* role bit (`4`) | still "Damage" |
| `SMSG_LFG_ROLE_CHOSEN` and `SMSG_LFG_ROLE_CHECK_UPDATE` (the packets a *party* join gets and a solo queue does not) | the client decodes them (it prints *"Amelia has chosen: Healer"*) but the popup stays "Damage" |
| the proposal's `Slot` — the concrete dungeon instead of the queued random category | the popup names the concrete instance correctly, role still "Damage" |

Our `LFGPackets.h` is **byte-identical to upstream TrinityCore master**, so the packet is not something this project
broke. The line is cosmetic (`Enter World`/the dungeon itself are unaffected), and the honest record is: this client's
pre-accept popup role needs something TC does not send. **Do not re-open the four id spaces** — `LFG_ID_TO_ROLES`
(`{DAMAGER, TANK, HEALER}`, a 1-based Lua array), the 1-based damage-first ids, `LFGRole`
(`{Tank = 0, Healer = 1, Damage = 2}`, the modern `Enum.LFGRole` behind `LFG_STRING_FROM_ENUM`) and the client's LFD
role *button* ids were all sent live and all read back "Damage"; so did `promised` and `requested`.

**The two defects the same session did find** (both live-verified, neither in the packet):

* **a forgotten fill bot wedges the queue.** `ReleaseResolvedFills` erases a bot from its fill the moment it is in a
  group or a dungeon ("the group is the point"), and when that group later dissolves while the finder hands the bot its
  queue entry back (a failed/declined proposal re-adds every member), nothing tracks it any more. Four such bots sat
  queued for **dungeon 1** while the waiting player queued a Dragonflight dungeon: their entries could match nothing,
  the fill counted them as covering the wait's roles (`still missing: 0` / `would queue now: none`), and the wait could
  never form. The queue store is in memory, so **`docker compose restart worldserver` clears it**; a proper fix (leave a
  bot whose queue entry intersects no live wait) is fixed in patch 0172: `BotLfgMgr::ReleaseUnheldQueueEntries` leaves a
  queued bot whose entry intersects no live wait (exempt: a fill's own stand-in, and the configured
  `Bot.Dungeon.DungeonId` party), restoring a timeline a fill moved first.
* **a levelling human cannot be filled by a high-level pool** at the fill's own gate: with `Bot.Dungeon.MaxLevelDelta = 3`
  a level-17 character is refused by every bot ("it is level 26 and the waiting player is level 17, more than the 3 levels
  above them the fill allows"), and `.bots dungeon plan <name>` prints exactly that per candidate. The live stack now
  runs `60` so the whole pool is eligible.

### `reward_rejected` triaged: five stale-source rows (pre-0079) and one storage row (this patch)

`slice-precheck` re-read the six live `characters.bot_problematic_quests` rows for
`reason='reward_rejected'` and reproduced each mechanism end to end. Times below are **UTC** (what the
ledger's `NOW()` writes); PDT is UTC-7.

| row (`quest`, race, class) | hits / `last_seen` | `detail` mechanism | call site and gate | verdict |
|---|---|---|---|---|
| 26728 (1,1) | 5 / 19:10:31 | *the reward source 'Watcher Ladimore' … does not have quest 26728 involved* | `DoTurnIn`'s creature arm → `DescribeRewardRejection` gate 2 (`Object::hasInvolvedQuest`) | **ours** (a source that can never succeed was picked); the class patch **0079** fixed it - no row postdates the first live binary that could contain 0079 |
| 26780 (1,8) 1 / 18:14:15, (1,1) 3 / 18:02:02, (1,5) 1 / 16:39:09 | 3 rows | same, source *'Ghaliri'* | same | same |
| 35 (1,1) | 2 / 16:41:20 | same, source *'Deputy Rainer'* | same | same |
| 26356 (1,1) | 1 / 17:58:46 | *the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit)* | the `Locked Chest` (gameobject 33) turn-in → `SendQuestReward` → gate 4b `CanRewardQuest(quest, LootItemType::Item, choice)`, i.e. the **storage** gate - the source and the interaction were fine | **ours**, state-dependent: the backpack was genuinely full and the reward path had no way to make room (this patch) |

**No data gap, so nothing staged in `world-staging/`.** All three reward items exist in the item store
(`2842` Silver Bar, `3342` Captain Sanders' Shirt, `3343` Captain Sanders' Booty Bag - the last with
`MaxCount` 1), every ender the rows name exists in `creature_questender`/`gameobject_questender`, and
`quest_template` needs no change. Neither `264`'s absence nor a wrong relation is involved: the *source
the controller picked* was the problem, not the world data.

**Why they were still appearing after 0079 shipped.** 0079's commit is 12:05:25 PDT, but a *binary* with it
reached the live stack only with the image built 12:32:40 PDT (`trinitycore/trinitycore:acfe74d71261`;
`git merge-base --is-ancestor 6dc635a311 acfe74d712` = yes, and *no* for the previous image
`4dacbc59c8a3`, built 12:02:48). `dev-loop.sh` deploys artifacts without building an image, and the last
artifact deploy is `build/deploy/worldserver`, built 10:44:23 PDT. Every live row is at or before
12:10:31 PDT = **19:10:31 UTC**, twenty-two minutes before that image existed, and no `reward_rejected`
row has been written since. The rows do not clear themselves: they need `fixed`/`Decision` (see the
handover note below).

**How a stale source reaches a turn-in step** (what 0074's note guessed as "the requeue jumps past the
`talk <real ender>` step"): the compiled route ends a zone with that zone's last side quests, and
`BotQuestMgr::RewindToUnfinishedQuest` runs when `state.Step >= Steps.size()`. It scans the route from index
0 and moves the cursor to the first quest still open - for a COMPLETE quest, its `TurnIn` step - **skipping
every leg in between, including the `talk` leg that names the quest's real ender**. `state.LastInteractNpcId`
therefore still holds whatever NPC the route last talked to; for these three quests that is exactly the
source the live rows name, and the ledger's own "guide point … is *N* yd away" is the distance from that
NPC to the turn-in point:

* 26728 (Duskwood; turn-in at index 4, Commander Althea Ebonlocke `264`): `talk Watcher Ladimore` (`576`)
  at index 223, the route's last talk - 20 yd from Althea;
* 35 (Elwynn; index 91, Guard Thomas `261`): `talk Deputy Rainer` (`963`) at indices 143/153 - 1723 yd
  (Deputy Rainer's spawn is at (-9662, 694), Guard Thomas's at (-9610, -1033));
* 26780 (Northern Stranglethorn; index 614, Kinnel `44043`): `talk Ghaliri` (`44021`) at indices
  610/1231/1461 - 8 yd.

All three are non-enders (`creature_questender`: 26728→264, 35→261, 26780→44043), so pre-0079 the packet
went to a source the core must refuse (`Object::hasInvolvedQuest`) and the quest stayed COMPLETE on every
character whose route reached that state.

**Verified in `slice-precheck`** (own worktree/DB/containers; a bot parked by hand and its cursor written by
hand, no quest state a bot did not earn):

*A - the stale source (`26728`, a human warrior with the quest COMPLETE, cursor parked on the Duskwood
route's last talk).* Throwaway build with `DoTurnIn`'s resolution reverted to its pre-0079 form:

```
Bot 'Dyrius' step 223 (talk) quest 0: recorded interaction NPC 576 for the next objective step
Bot 'Dyrius' requeueing unfinished quest 26728 at step 4 (turnin), rewind 1
Bot 'Dyrius' step 4/227 (turnin) quest 26728 npc 0: guide point (-10560, -1151) is 16 yd away
Bot 'Dyrius' step 4 (turnin) quest 26728: reward refused (the reward source 'Watcher Ladimore' (Creature-0-1-0-0-576-0000001451) does not have quest 26728 involved (no creature_questender / gameobject_questender row for it))
```

and the ledger row that write produced, against the live row:

```
slice: the reward source 'Watcher Ladimore' (Creature-0-1-0-0-576-0000001451) does not have quest 26728 involved (no creature_questender / gameobject_questender row for it); guide point (-10560, -1151) is 16 yd away
live : the reward source 'Watcher Ladimore' (Creature-0-1-0-0-576-000000002A) does not have quest 26728 involved (no creature_questender / gameobject_questender row for it); guide point (-10560, -1151) is 20 yd away
```

Same bot, same park, HEAD build (0079 + this patch):

```
Bot 'Dyrius' step 4/227 (turnin) quest 26728 npc 0: guide point (-10560, -1151) is 16 yd away
Bot 'Dyrius' turned in quest 26728 (quest level 14, bot level 14, 250 xp)
```

The ender the controller then uses is the quest's own (`ender 264 not in range …` → walks there → turns it
in); the stale `576` is ignored, and no new row is written.

*B - the storage gate (`26356`, backpack 16/16).* HEAD build without this patch:

```
Bot 'Trailbot' step 214 (turnin) quest 26356 npc 0: guide point (-9794, 2106) is 0 yd away
Bot 'Trailbot' step 214 (turnin) quest 26356: reward refused (the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit))
```

which is the live row's text again. With this patch, and three of the backpack's unsellable quest pages
swapped for three vendor-trash vests:

```
Bot 'Trailbot' sold 3 surplus item(s) for 6 copper
Bot 'Trailbot' sold 3 surplus item(s) to make room for quest 26356's reward and asks again
Bot 'Trailbot' turned in quest 26356 at gameobject 'Locked Chest' (entry 33, quest level 22, bot level 22, 3050 xp)
```

and when the backpack is full of things `SellSurplus` may not sell (13 class-QUEST pages; the sweep skips
`ITEM_CLASS_QUEST`, and so does the reward path), the same build names the gate instead of the four-way
guess:

```
the reward cannot be handed out: no free inventory slot for reward item 2842 x1 (the core's CanStoreNewItem returned 51); guide point (-9794, 2106) is 0 yd away
```

`51` is `EQUIP_ERR_INV_FULL`. In this build `Player::GetInventorySlotCount()` is 16, so the bot's effective
backpack is slots 35..50 - injecting items past 50 gets them mailed back (`Player::_LoadInventory: … can't be
loaded into inventory … reason 9`), which is what "the bag is full" means here.

A third instance fell out of the same test once the first reward had been taken: Trailbot then legitimately
holds `3343` (`MaxCount` 1), so the *same* step refuses for a different reason - and the new detail says
which one, with **no** selling attempted (this is the class a vendor sale cannot fix):

```
Bot 'Trailbot' step 214 (turnin) quest 26356: reward refused (the reward cannot be handed out: the bot already carries as many as it may for reward item 3343 x1 (the core's CanStoreNewItem returned 17))
```

`17` is `EQUIP_ERR_ITEM_MAX_COUNT`. That also rules the unique copy out as the *live* row's cause: no live
character carries any of the quest's reward items (`character_inventory` has only its start item `1362`, on
two characters) and `character_queststatus_rewarded` has no 26356 row for anyone, so the live refusal was the
full backpack. The same final-artifact run re-verified *A* as well (`Bot 'Dyrius' turned in quest 26728 …`
again, from the ender, after the patch's rebuild).

**The patch (this slice's, `BotQuestMgr.cpp` only).** Two additions on the reward path:
`FindRewardStorageFailure`/`DescribeRewardStorageFailure` replay `CanRewardQuest`'s own item list (the chosen
choice item, then the quest's fixed reward items) with the core's `CanStoreNewItem` and put the item id and
the core's own result in the ledger detail; and `SendQuestReward`, when the reward was refused and the
storage gate is what refused it *for want of room* (`EQUIP_ERR_INV_FULL` or a limit category), calls
`BotLootMgr::SellSurplus` once and asks again. Selling is deliberately not attempted for the two refusals a
vendor sale cannot fix (a unique copy the bot already carries, an item the item store does not have) - those
stay in the ledger, now named. This is the same rule the loot path already had (`BotLootMgr`'s reason names)
and the same shape as patch 0082's "the refusal says why".

**Not fixed here, handed over.**

* `gameobject_questender` gives quest 26356 **two** enders: 33 ("Locked Chest", spawned at (-9794.49,
  2107.64)) and **307340** (same name, no `gameobject` row anywhere in this world DB).
  `BotGuideMgr::GetQuestEnderGameObject` returns whichever row the loader put first - 33 in both the live run
  and the slice (the bot's own diagnostic names it) - but a spawn-less ender being *eligible at all* is the
  same defect class 0079 closed on the creature side ("a source that cannot succeed must not be picked").
  It produces no `reward_rejected` row (the bot walks to the guide point forever), so it is out of this
  row-by-row triage; the fix is a spawn-aware preference or a per-ender retry in the turn-in path.
* The accept-path dishonesty around the same quest: the live `(26356, no_starter, race 1, class 8)` row's
  detail says *"only a gameobject_queststarter row (gameobject entry 34, type 2); guide point (-9797, 1594)
  is 3 yd away"* - but GO 34 "Old Jug" is spawned there and *is* a valid QUESTGIVER source. `DoAccept`'s
  gameobject branch records `no_starter` without naming which core gate refused the accept, while the
  creature branch has `ExplainAcceptFailure` for exactly that. Reported to the accept-path owner
  (roadmap item 56's family); not taken here.

**Live-ledger handover** (the batch owner owns the live DB; no file is staged, the ledger is in
`characters`):

```sql
-- 0079 removed the wrong-source mechanism (verified in slice-precheck: the same park turns in at the
-- quest's own ender); the six rows do not clear themselves.
UPDATE bot_problematic_quests SET fixed = 1
 WHERE reason = 'reward_rejected' AND quest_id <> 26356;
-- this patch: the storage refusal now makes room and asks again, and names the item + result when it cannot.
UPDATE bot_problematic_quests SET fixed = 1, `Decision` = 'bot_gap'
 WHERE reason = 'reward_rejected' AND quest_id = 26356;
```

The characters still parked on those quests (live, 2026-09-26 21:0x UTC: 26728 COMPLETE on 11, rewarded on 7;
35 COMPLETE on 4, rewarded on 11; 26356 COMPLETE on 2, rewarded on 0) resolve themselves as their route
reaches its end and `RewindToUnfinishedQuest` requeues them onto the turn-in step - which is exactly the
path the slice used to verify the fix. Nothing is needed in the world DB or in the roster.

### The dungeon filler: a waiting real player's queue gets bots (`slice/slice-groupfill`, 2026-09-26, roadmap item 49)

Patch 0080 shipped the *bot* half of the Dungeon Finder layer: `BotLfgMgr` queues an all-bot party with nobody
waiting and answers its own proposal. Nothing looked at a **real player's** queue, which is the half item 49's
direction actually asks for ("bots queue for dungeons when a real player queues through LFG: the
party-filler model"). This slice is that half - `BotLfgMgr` plus two read-only `LFGMgr` accessors and a
`.bots dungeon` extension - and it is the last thing between the framework and `BotGoal::Dungeoning`.

**A random category resolves at join time, and the resolved id is now observable.** `LFGMgr::JoinLfg` expands
a random entry *at join* (`dungeons = GetDungeonsByRandom(rDungeonId)`, `LFGMgr.cpp:522`), filters the result
against the joiner's own lock map (`GetCompatibleDungeons`) and hands the **concrete** ids to the queue
(`queue.AddQueueData(guid, time, dungeons, rolesMap)`), while the player's own *selected* set keeps the
**category** (`SetSelectedDungeons(guid, {rDungeonId})` - which is why the join log prints `Dungeons (1): 258`
for `Random Classic Dungeon`). Until this slice that resolved set lived only inside the queue's private
`QueueDataStore`:

* `LFGQueue::FindQueueData(guid)` - the queue entry a player waits in, `nullptr` when there is none (a group
  join stores it under the group's guid and lists the members in the entry's role map, so the lookup falls
  back to a scan over those maps). Read-only: plain `find()`, never `operator[]`.
* `LFGMgr::GetQueuedDungeons(guid)` / `GetQueuedRoles(guid)` - that entry's dungeon set and roles map, each
  with a function-local static empty returned for a guid that is not queued.

The *final* dungeon is only picked when a group matches (`LFGQueue::CheckCompatibility`:
`proposal.dungeonId = SelectRandomContainerElement(proposalDungeons)`, where `proposalDungeons` is the
**intersection** of the members' sets), so an entry holding one dungeon forces that dungeon - which is the
route the fill takes.

**The era mask is read for a specific-id join too - the resolved-dungeon route does not sidestep it.** The
slice started from the theory that queueing the bots for the resolved *specific* dungeon avoids Chromie Time
(the mask also feeds `GetRandomAndSeasonalDungeons`, which only ever builds the client's *offers*). It does
not: `LFGMgr::GetLockedDungeons` (`LFGMgr.cpp:1866`) reads it for **every** join, the dungeon is then removed
from the join set by `GetCompatibleDungeons` and the join is refused with `LFG_JOIN_NO_SLOTS` (`0x22`, which
the `lfg.join` DEBUG line prints as the decimal `Result: 34`). Measured in this slice's stack, whose pool
carries the default `df` timeline (`Bot.ChromieTime.Expansion`, timeline 16 = mask `0x200`):

```
Player-1-00000018 joining with 1 members. Result: 34, Dungeons:            # dungeon 14 (Gnomeregan, classic)
Bot 'Kuthbert' was rejected by the dungeon finder for dungeon 14 (roles 0x03, state none -> none): one of the join gates refused it. Its party slot is freed and it is not retried for 60 s.
Player-1-0000000C joining with 1 members. Result: 34, Dungeons:            # dungeon 258 = Random Classic Dungeon
SMSG_LFG_JOIN_RESULT [Player: Nolen Player-1-0000000C, Account: 9] checkResult: 34 checkValue: 0
Bot 'Nolen' queued for dungeon 2356 as Tank (roles 0x03, state queued).    # 2356 = Neltharus, inside df: joins
```

The fill therefore **selects** era-compatible bots - `LFGMgr::GetLockedDungeons` is its gate, the finder's own
answer, which covers era, level band, gear and instance locks at once - and reports the lock status as its
reason when nobody qualifies. It deliberately does **not** rewrite a bot's timeline: a Classic wait needs the
pool era-matched to the human, which is item 68's answer in `ROADMAP.md`, and that item also records the two
traps found here (`Bot.ChromieTime.Expansion = off` alone does not clear a bot's saved timeline, and
`.bots chromietime <bot> off` is re-applied by the next policy sweep).

**The fill itself.** Once per 2 s (`BOT_LFG_HUMAN_SWEEP_INTERVAL_MS`) from the bots' own tick but *not* per
bot, `BotLfgMgr::UpdateHumanQueues` releases the fills whose wait is over and then walks
`sWorld->GetAllSessions()` taking every session that is **not** `IsBotSession()` whose player is in
`LFG_STATE_QUEUED` (the only state that needs a filler - a role check, a proposal or a dungeon has already been
grouped by the finder). Each wait is throttled to one attempt per 5 s (`BOT_LFG_HUMAN_RETRY_MS`), and
`BotLfgMgr::PlanFill` computes:

* **the target dungeon** - `Bot.Dungeon.DungeonId` when set (`0` means "follow the wait", and a configured id
  has to be one the wait resolved to or the two queue entries could never be matched), otherwise the resolved
  dungeon the most candidates can queue for (ties to the lowest id), sticky while a fill is running so a
  re-queue does not shuffle the seated bots;
* **the deficit** - `1 tank + 1 healer + 3 damage` (`LFG_TANKS_NEEDED`/`LFG_HEALERS_NEEDED`/`LFG_DPS_NEEDED`)
  minus what the wait already covers: the roles of everyone in its queue entry (a premade party joins as one
  entry, so its members count) plus the bots a previous sweep queued for that same dungeon. A member covers
  one slot, most specific role first, mirroring `LFGMgr::CheckGroupRoles`;
* **the bots** - online, alive, out of a battleground, no deserter/random-dungeon cooldown, **not in a group**
  (their join would queue the whole group), **not already in any LFG state** (nothing is ever re-queued), not
  in the refused backoff, and lock-clear for the target - with the slots assigned most-constrained-first (a
  mage takes a damage slot, a warrior the tank slot, a paladin the healer slot rather than the other way
  round). Every candidate skipped becomes a `passed:` line and a short fill names the missing roles, which is
  the only diagnostic there is: `LFGMgr::JoinLfg` refuses silently.

`FillPlayer`/`ApplyFill` then joins each chosen bot **individually** with `role | PLAYER_ROLE_LEADER` - one
solo queue entry per bot, the way an LFG fill works - and re-reads the LFG state after each join, the
silent-refusal check patch 0080 established. Each fill is remembered per waiting human (`_fills`), and
`ReleaseResolvedFills` keeps the queue clean: when the wait is no longer `LFG_STATE_QUEUED` (the group formed,
the human left, timed out or disconnected), every bot of that fill that is *still waiting on its own* is
`LeaveLfg`ed, while one that made it into the group is in the dungeon and is left alone. A wait that re-queues
for another dungeon releases the bots of the old target too. The proposal and role-check paths are untouched:
the fill's bots sit in the same `_assignment` map, so patch 0080's deferred, staggered answering already
covers them.

**Two `LFGMgr` getters were fixed the way patch 0080 fixed `GetState`.** `GetRoles` and `GetSelectedDungeons`
still used `PlayersStore[guid]`, so a fleet-wide poll (every bot, most of them not queued - exactly what
`.bots dungeon status` and the fill's own bookkeeping do) inserted a junk `LfgPlayerData` per guid. Both are
`find()`-safe now (`PLAYER_ROLE_NONE` and a static empty set); the caller analysis is what makes that safe -
no caller depends on the insert, and `0`/empty are what the default-constructed entry answered anyway.

**`.bots dungeon [status | plan <name> | fill <name>]`** is the observability. `status` keeps the bot table and
adds the human side: per waiting real player its state, roles and selected entry, the resolved dungeon set,
the fill target and the rule that chose it, what is still missing, the bots already queued for it, the bots it
would queue now, one `why:` line and one `passed:` line per candidate skipped. `plan <name>` prints that
computation for one named player and changes nothing; `fill <name>` does it and queues. Both accept a **bot**
name on purpose: a port-less stack holds no client session, so a bot queued through the self-queue half is the
only stand-in a synthetic case can use (the command says "a synthetic stand-in for a waiting real player" when
it is one).

**Verified in this slice's own stack** (`./stack.sh new slice-groupfill --bots 6`, its own reflinked DB, no
client anywhere; `Bot.AutoLogin.Min = 0` plus six explicit `.bots login`s pin the pool, `Logger.lfg = 2`,
`Logger.bots = 2` -> `Appender.Server` = `logs/worldserver/Server.log`):

* **The self-queue half still works, on the very dungeon `LfgVerify` used** (run A: `Enabled = 1`,
  `QueueWithoutPlayer = 1`, `DungeonId = 2356`, `PartySize = 5`, pool in its default `df` timeline, no waiting
  human): five bots queued individually - one tank, one healer, three damage - the finder matched them, all
  five accepted the proposal and all five teleported in.

```
Player-1-00000006 joined (player), Members: Trailbot. Dungeons (1): 2356
Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued).
Bot 'Hadrian' queued for dungeon 2356 as Healer (roles 0x05, state queued).
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
Player-1-00000006, Proposal 2, Selection: true
Bot 'Trailbot' accepted LFG proposal 2 (Proposal).
Bot 'Hadrian' accepted LFG proposal 2 (In dungeon).
Player Trailbot is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
Bot 'Trailbot' is already in LFG state dungeon (5); not joining again.
```

* **The fill's plan and join path, end to end** (run C: `DungeonId = 2356`, `PartySize = 1`, so exactly one bot
  - Trailbot, a warrior - waits in the queue as the stand-in for a real player; `.bots dungeon plan` then
  `.bots dungeon fill` on it):

```
Dungeon fill for 'Trailbot' - a bot, so this is a synthetic stand-in for a waiting real player (after applying the fill):
| Trailbot       | Player-1-00000006        | queued         | Tank, Lead | selected 2356 |
    the wait resolved to 1 dungeon(s): 2356
    fill target: dungeon 2356 (Bot.Dungeon.DungeonId)
    still missing: 0 tank, 1 healer, 3 damage (a 5-man needs 1/1/3 minus the wait and the bots already queued for it)
    would queue now: Hadrian as Healer, Everard as Dps, Furybot as Dps, Levelbot as Dps
Bot 'Hadrian' queued for dungeon 2356 as Healer (roles 0x05, state queued) to fill the wait of 'Trailbot'.
Bot 'Everard' queued for dungeon 2356 as Dps (roles 0x09, state queued) to fill the wait of 'Trailbot'.
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
Player Hadrian is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
The dungeon 2356 wait of 'Trailbot' is over (dungeon -> dungeon); its fill is released.
```

  The `still missing` line is the composition math this item asked for (a wait that already covers the tank
  slot needs `1 healer + 3 damage`; a healer wait needs `1 tank + 3 damage`), the `MATCH`/proposal/teleport
  lines are the join path, and the last line is the cleanup - the four bots that went into the group are left
  alone, and only a fill bot still waiting on its own reads the inner `left the dungeon N queue` line. (The
  final source spells that line `(now {state}, was {old state})`; the LFG's own old state after a second
  `SetState(DUNGEON)` is `dungeon`, which is why the run above reads `dungeon -> dungeon`.)

* **The era gate, same pool, same binary** (run B: `DungeonId = 14`, classic): the block quoted above - 22
  refusals, `Result: 34`, not one bot queued, while run A queued 2356 without complaint.
* **Not exercised here:** the *detection* half. A slice stack publishes no ports, so it cannot hold a non-bot
  session at all - the session filter (`IsBotSession`), the per-human retry gate and the sweep's own apply
  step are covered by reading, with `.bots dungeon plan/fill <name>` (the same `PlanFill`/`FillPlayer` the
  sweep calls) standing in for them; and the LFG *match with a real human* was not run either (the queued
  player was a bot). An era-matched **Classic** fill was planned as a further run and not executed; the era
  *gate* that motivates it is measured above.
* **The user's live test is what settles the rest:** `Amelia` re-queues as a healer and four bots appear as a
  tank and three damage. Two prerequisites come out of the era finding: the live config needs
  `Bot.Dungeon.Enabled = 1` with `Bot.Dungeon.DungeonId = 0` (it is `0`/off today), and the wait must be in an
  era the pool can join - a `df`-pool bot cannot queue a Classic dungeon, so either the pool is era-matched
  (`Bot.ChromieTime.Expansion = off` *and* the bots' saved `chromieTimeExpansionId` cleared) or the character
  queues the `df`-band `Random Dungeon (Dragonflight)`, which an untimelined low-level character can also
  queue.

**Two operational notes this slice produced** (each cost a re-run):

* **`Server.log` is truncated on every worldserver start *and* on every `.reload config`**
  (`Appender.Server=2,2,0,/logs/Server.log,w`): copy or quote the log before either, or the evidence is gone
  (the console appender keeps nothing above info and `DBErrors.log` is the only appender that rotates).
* **A leftover LFG group survives a bot logout and a worldserver restart**: logout calls
  `LeaveLfg(guid, disconnected = true)`, which deliberately leaves a `dungeon` state alone, and the group is
  restored from `characters.groups`/`lfg_data` on login. To reset a slice: with the bots offline delete the
  `group_member`/`groups`/`lfg_data` rows, restart, log them back in. (`.group disband` is `Console::No` and
  `.lfg clean` only clears the queue store.)

### A Chromie Time selection is two spell casts, and only one animates (patch 0090, 2026-09-26)

Entering a campaign looked like it worked (the gossip window closed, the timeline changed) but played
nothing. The client data splits one selection into two spells and only the second has a visual:

| role | Dragonflight | Cataclysm | `SpellXSpellVisual` |
|---|---|---|---|
| server state (`SPELL_EFFECT_SET_CHROMIE_TIME`, misc = the record id) | 1153218 | 832117 | **none** |
| client visual (the `UIChromieTimeExpansionInfo` record's own `SpellID`) | 452212 | 325537 | **one** |

`Player::CastChromieTimeSpell` casts both (patch 0090; the state half alone was 0087 - which is exactly
why the window closed silently). The nine era pairs and the nine misc-0 "leave" spells are indexed once
from `sSpellEffectStore` (18 rows in 12.1.0.69875 -> 10 distinct misc values, so the live log says
`10 timeline selection spell(s) indexed from the client data`). Reading this data needed
`dev-tools/wowdb2` (`SpellEffect Effect=277`, `SpellXSpellVisual`); its localized-string decode is off
for `SpellName` too (see ROADMAP item 70), while the numeric columns it answered with are correct.

The era's **intro quest** is handed over on the same path (patch 0089,
`Player::OfferChromieTimeIntroQuest`): per record id, the Alliance/Horde pair (5: 60891/60887 cata,
6: 60959/60961 tbc, 7: 60962/60963 wotlk, 8: 60125/60126 mop, 9: 60969/60968 wod, 10: 60971/60970 legion,
14: 60545/61874 sl, 15: 53370/53372 bfa, 16: 65436/65435 df - **every id verified in this world DB
against its faction mask**), plus `KilledMonsterCredit(167032)` for quest 85026 "Where Legends are Made".
The quest is handed over rather than offered by a starter relation (retail's Chromie tells you where to
go); the world data (`local_sql_fixes/world/2026_09_26_08_world_chromie_intro_quests.sql`) adds the 18
`creature_queststarter` rows and gives 58195 the questgiver flag, so both Chromies are the ordinary
givers too. Verified live: `Chromie Time: offering the era's intro quest 60891 'Cataclysm: Onward to
Adventure in the Eastern Kingdoms' (player Nolen)` -> `Nolen | 17 | quest 60891 | status 3`.

### The bots fill a waiting real player's LFG queue (patch 0091, 2026-09-26)

`BotDungeonMgr` sweeps every 2 s for an online **non-bot** session in `LFG_STATE_QUEUED`, resolves the
dungeon it waits on, composes 1 tank + 1 healer + 3 damage minus what the waiting group already covers,
queues level/era-compatible bots individually with `PLAYER_ROLE_LEADER`, lets the untouched patch-0080
handshake accept the proposal, and releases the fill when the wait resolves. `.bots dungeon status`
reports the human side (state, roles, selected dungeon, still-missing roles, the bots it chose, or why it
chose none). The slice's own run C proved the join path end to end on a synthetic stand-in -
`still missing: 0 tank, 1 healer, 3 damage` -> `would queue now: Hadrian as Healer, Everard as Dps,
Furybot as Dps, Levelbot as Dps` -> group formed -> `being teleported in to map 2519 (x: 70.6448,
y: -779.064, z: 72.6027)`, i.e. the entrance landing the Dragon Isles data provides. Its human detection
(`session->IsBotSession()`) is code-verified only - a port-less slice stack holds no real client session,
so the first real exercise is a live client test.

### The way back out of Chromie Time, and the breadcrumbs of the eras you left (patches 0093/0095, 2026-09-26)

Two client-test findings, both fixed at the top of `Player::CastChromieTimeSpell`, i.e. for *every* explicit
timeline change (the CMSG handler, `.chromietime`, `.bots chromietime`, the "return to the present" gossip).

**The deselect animates too.** No `UIChromieTimeExpansionInfo` record exists for the present and every misc-0
selection spell has **no** `SpellXSpellVisual` row (verified in the client data), so the way back needed its own
animation: spell **335595 "Selected the Present"**, which does carry one. It is a pure visual - the state is
cleared by the misc-0 selection spell - so it is cast only so the client has something to play. The user's own
session confirms it (`casting the 'return to the present' visual spell 335595 (player Amelia)`).

**Only the chosen era's breadcrumb survives.** `RemoveStaleChromieIntroQuests` takes the others out of the log:
an era's *incomplete* intro quest goes when another era is entered (and all of them go on the way back, which is
what "return to the present" means), and a *retired* one (`Player::AddQuest` fails a breadcrumb whose target the
character's level cannot reach - the row stays in the log and still blocks `SatisfyQuestDependentBreadcrumbQuests`
for its own target) goes whichever era is chosen. A rewarded or completed one stays. This is also what makes the
re-offer work: `Player::OfferChromieTimeIntroQuest` only hands a quest over while `GetQuestStatus` is `NONE`.
Observed on the user's session: `off` produced `removing the incomplete 16 intro quest 65436 from the log`, and
re-selecting Dragonflight produced `offering the era's intro quest 65436 'The Dragon Isles Await'` again.

Battle for Azeroth is a level gate, not a gap: the offer is silently refused for a level-16 character
(`CanTakeQuest` against a Battle-for-Azeroth intro), and per the wowhead guide that intro is picked up from the
Hero's Call board anyway. Zero `53370`/`53372` offers appear in the log for that character.

### A prerequisite may not narrow a quest's own declared availability (patches 0092/0094, 2026-09-26)

Retail's 583 "Welcome to the Jungle" is gated on 26340 "The Hunt", which is Horde-only, and **both** factions
take it: the other faction has no breadcrumb into it, and the *quest's own* `AllowableRaces` - what the client
shows - decides. This core had no such rule, so a positive `PrevQuestID` demanded a rewarded quest the character
could never be offered and everything behind such a prerequisite was unreachable. It took **two** gates, and the
bot's own accept diagnostic named both in one line: `prerequisite quest 26340 not rewarded (it is none); dependent
previous quests 26340 (none): the core wants at least one of them rewarded`. `Player::SatisfyQuestPreviousQuest`
and `Player::SatisfyQuestDependentPreviousQuests` now treat such a prerequisite as satisfied (race and class only
- a level band can be outgrown, a race cannot), and `BotQuestMgr::GetBlockingPrerequisite` mirrors the rule so the
controller is never stricter than the core. `BlockingPrerequisiteIsVariantForBot`, which *skipped* such a
successor - exactly the quests this fixes - is deleted with it.

Blast radius on this world DB, measured: 137 quests are Alliance-blocked by a Horde-only prerequisite and 134 the
other way, and every one of them declares itself open to both factions, so this gate was the only thing refusing
what the client already offers. A narrower discriminator does not exist in the data: 26340 has no
`quest_template_addon` row at all, so there is no breadcrumb-for flag to key on.

Verified live, same bot and quest, no injected quest state: `Bot 'Furybot' accepted quest 583 (quest level 22,
bot level 22)` then `turned in quest 583` - against 4 ledger rows / 73 occurrences of `prereq_missing` for 583
before it (A-side). When repeating it, note that a hand-written route cursor cannot aim at one step: the compiled
guide interleaves both factions' families and `SkipSatisfiedSteps` keeps an `accept` that may still be taken, so
setting the cursor early and letting the pre-filter walk is what reaches the step (it skipped to index 17 alone).

### Aura timer gates (2026-09-26, roadmap item 2's remaining half)

`bot_rotation_condition` now carries the aura **timer** window: `self_aura_remaining_max_ms` /
`target_aura_remaining_max_ms` (0 = no constraint, so every pre-existing row is unchanged). The column
refines the matching presence column (`self_aura` / `target_aura`) exactly like the stack columns do, so it
can only hold a step *closed*, never open one. The remaining time is the aura's own countdown
(`Aura::GetDuration()`, what the default DoT refresh gate reads too) - the manager keeps no clock. A
withholding gate logs why once per bot + spell per level, with the milliseconds
(`rotation spell 470057 withholds: aura 188389 on 'Bloodscalp Mystic' has 17609 ms left (wants <= 6000)`),
and the absent-aura case says that too, because a timer gate that never opens is otherwise
indistinguishable from an ability that never fires. The load line reports how many rows carry a window:
`... 549 step(s), 103 condition(s), 1 timer gate(s), 13 class default(s)`.

The first reviewed row is the ClassCodex pair *"Cast {470057} Voltaic Blaze when {188389} Flame Shock has 6
seconds or less remaining"*, shipped for **spec 263 (enhancement)** - the only spec whose compiled SBA list
contains 470057 - with `PRIORITY_OVERRIDES[263] = [470057, 470411]` and one companion row (470411, the Flame
Shock button, cast while 188389 is missing), because in this build casting Voltaic Blaze does not apply Flame
Shock and nothing else puts the DoT on a bot. Live A/B, one mob: the row withholds the instant the DoT lands
(`has 17609 ms left (wants <= 6000)`) and casts 13 s later in the last 6 s, while the pre-change binary on the
identical DB cast it **one second** after the DoT landed.

Three data facts the review found, all from this build rather than the prose:

* `470057`'s Flame Shock application is **dead**: the server prints `Spell `470057` Effect `Index: EFFECT_0,
  Effect: SPELL_EFFECT_2` of script `spell_sha_voltaic_blaze` did not match dbc effect data - handler bound to
  hook `OnEffectHitTarget` of SpellScript won't be executed`, because `spell_shaman.cpp`'s `spell_sha_voltaic_blaze` (the class at line 3233) registers `ApplyFlameShock` (line 3261) on EFFECT_0 + school damage while the client's effect 0 is a DUMMY. Its damage (1259101) hangs off
  the hero/talent-gated override aura 470058, so a talent-less bot's only gain from it is Maelstrom Weapon.
* Blizzard's **elemental** SBA list does not ship `470057` at all, although the codex's elemental single-target
  list is where the timer prose lives; carrying it there needs a `CLASSDEX_EXTRA_STEPS` entry (text in the
  slice's report, `ROADMAP.md` item 2).
* The Flame Shock button is **starved by the imbues**: 33757 Windfury Weapon and 318038 Flametongue Weapon
  apply no unit aura carrying their own id, so the default "skip while its own aura is up" gate never holds and
  the bot re-casts the imbue every GCD (measured: 78 casts of 318038 in a 235 s elemental window and 64 of 33757 in 209 s, i.e. ~20 and ~18 a minute - whenever the GCD allows). That is a *spec-wide* gap - it starves
  every step behind the imbues - and it is roadmap item 78.

### The rogue poison gate (patches 0177/0180, 2026-09-27, roadmap item 176)

A rogue's poisons are **self-auras whose id is the poison's own spell** in this client - nothing applies a
temporary weapon enchant (measured through a whole rogue rotation: `TEMP_ENCHANTMENT_SLOT` reads 0 on both
hands), so the weapon-imbue gate (patch 0106) can never hold a poison, and the poisons *replace each other
inside their class*: casting Instant `315584` drops Amplifying `381664`. With only "skip while the spell's own
aura is up", every later poison step found its own aura missing and rewrote the one before it - live, `Dallin`
alternated 36 × `381664` and 36 × `315584` in five minutes while the rest of the rotation cast once.

`BotRotationMgr::DefaultGatesPass` therefore recognises a poison from the client's own `SpellLabel`
(**869** lethal - 2818/2823/8679/8680/315584/323659/381664/383414/394328 - and **870** non-lethal -
3408/3409/5760/5761/381637/392388; the split `spell_rogue.cpp`'s `IsLethalPoison` hand-copies) and withholds a
poison step while an aura of **its own label** is up (`GetRoguePoisonLabel` / `GetCarriedRoguePoison`). The
first usable step of each class applies once and is kept; a poison that is gone (expired, dispelled) lets that
class apply again. The withhold logs once per (bot, spell, level):
`rotation spell 315584 withholds: poison 381664 is already up on it`.

**This build has no per-weapon poison state** - one aura, not one per hand - so the rule yields one lethal
and one non-lethal aura for the whole weapon set rather than retail's per-weapon pair; the label split is used
to *recognise* a poison, and it is what keeps the two classes from silencing each other.

**Verified in a slice (`poisonpac`, one level-10 assassination rogue in combat with Blackrock Worgs).** With
its poison auras deleted while parked and the bot logged back in, a 390 s combat window produced **exactly two**
poison casts - `rotation cast spell 381664 on 'Dallin'` (lethal, label 869) and
`rotation cast spell 381637 on 'Dallin'` (non-lethal, 870) - and no more; the two *same-class* steps were
withheld with the carried poison named (`rotation spell 315584 withholds: poison 381664 is already up on it`,
`rotation spell 3408 withholds: poison 381637 is already up on it`), while 18 non-poison rotation casts ran in
the same window. `character_aura` afterwards holds exactly one 869 aura and one 870 aura. The control - both
auras already carried at login - produced **zero** poison casts in 150 s of the same fight. That the
non-lethal cast happened at all is the discriminator against the patch-0177 "any poison" rule, which would
have withheld it because the lethal aura was already up.

On the live stack the same end state is visible directly: the rogue `Shank` (guid 33, assassination 259)
carries exactly `3408` (non-lethal, 870) and `381664` (lethal, 869) in `character_aura` and nothing else
poisonous.

### A spawn-less MONSTER objective credited by an object: quest 26736 (`slice/nocredit26736`, 2026-09-27, roadmap item 99)

The ledger's biggest `objective_no_credit` shape is a MONSTER objective the world cannot deliver by killing. Quest
**26736 "Spared from Madness"** (Northern Stranglethorn, Alliance) is the second case of it whose *mechanism* is now
implemented, after 26209's priced gossip.

**What the objective is.** `world.quest_objectives` holds three `QUEST_OBJECTIVE_MONSTER` (type 0) rows - 266964 ->
43921 Berrin Burnquill, 266965 -> 43920 Emerine Junis, 266966 -> 43919 Osborn Obnoticus - and `world.creature` has
**no spawn for any of the three entries** (`SELECT COUNT(*) FROM creature WHERE id IN (43919,43920,43921)` = 0), no
`creature_template` names them in `KillCredit1`/`KillCredit2`, no `smart_scripts` row summons them (the one row whose
`action_param1` is 43919 is `CAST_SPELL` of the *spell* 43919) and their templates carry `npcflag = 0` (they are not
clickable). No `gameobject_template` row mentions the three in any `Data0..Data34`, no `spell` row carries them in
`EffectMiscValue1..3`, and no spell is named "Kurzen"/"Rescue"/"Free Prisoner". So `Player::KilledMonsterCredit` -
credit by *entry*, the only thing a MONSTER objective reacts to - has nothing at all to deliver it.

**The interaction the guide names.** Zygor's own step for those three objectives is a *gameobject click*
(`ZygorGuidesViewer/Guides-Retail/Leveling/ZygorLevelingAllianceCATA.lua:3332`: `click Kurzen Cage##4154`, then the
three `Rescue ... |q 26736/N |goto Northern Stranglethorn/0 56.5,20.3` lines), and the wiki's notes say the same
("All three are found at [56.4, 20.2], upstairs in the house at Kurzen's Compound. Interact with the Kurzen Cage to
free them"). The object is in this data: `gameobject_template` **204828 "Kurzen Cage"** (type 0 = door), one spawn
(guid 200314) at `(-11571.2, -568.727, 33.6836)` map 0 - the compound's upstairs house, i.e. the guide's coordinate
(resolved to `(-11571, -572)` by the bot). Zygor's own id 4154 is stale (it is the creature template "Salt Flats
Scavenger" here); the object is found by its *place*, not by that id.

**Two gaps, both ours.**

* *Route:* the compiler drops the line. `tools/guide-compiler/compile_guides.py` maps `talk|speak|clicknpc` to the
  `talk` action and everything else to `objective` (`:301`), then drops an `objective` row that carries no
  quest/target/map (`:364`) - so `click Kurzen Cage##4154` (no `|q`, no `|goto` on its own line) disappears entirely
  and the three `Rescue ...` lines survive as `objective` steps with a coordinate and nothing else. Measured over the
  26 Zygor levelling guides: **3 702** `click <gameobject>##<id>` lines are dropped, naming 1 364 quests, **703** of
  which have a MONSTER objective and **660** of which have one whose creature entry has no spawn and no KillCredit
  mapping - the same shape as 26736 (of the 2 073 distinct object ids those lines name, 333 no longer exist in
  `gameobject_template` at all, which is why the *coordinate* and not the id is what the fix keys on). Of those 660,
  537 name an object that does exist in the DB and only **14** name one that is *already scripted* - the whole world
  DB holds 73 scripted gameobjects - so the controller path is the enabler, while the bulk of the class needs the same
  per-quest world data this file adds for 26736. The limitation is documented in `tools/guide-compiler/README.md`.
* *Controller:* `DoHint`'s only spawn-less MONSTER path was the priced gossip (`CreditGossipObjective`, patch 0081),
  so at the cage the bot logged `no gossip NPC with a priced option within 60 yd of the objective point`, then
  `objective hint reached, nothing left to credit`, the turn-in rewound three times and the quest was given up -
  the ledger row, reproduced verbatim in the slice stack on 2026-09-27 07:01:36 (`occurrences` 3 -> 4):

  ```
  Bot 'Levelbot' retrying quest 26736 objectives (step 63, objective, attempt 3)
  Bot 'Levelbot' step 63/310 (objective) quest 26736 npc 0: guide point (-11571, -572) is 0 yd away
  Bot 'Levelbot' step 63 (objective) quest 26736: no gossip NPC with a priced option within 60 yd of the objective point for quest 26736
  Bot 'Levelbot' step 63 (objective) quest 26736: objective hint reached, nothing left to credit
  Bot 'Levelbot' step 76 (turnin) quest 26736: objectives still pending (objective total 0)
  Bot 'Levelbot' giving up on quest 26736 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
  ```

  The fix is `BotQuestMgr::CreditGameObjectDeliveredObjective`, called from `DoHint` after the gossip path: for a
  step whose quest has a spawn-less MONSTER objective, the bot waits until it stands on the step's own guide point
  (`BOT_ARRIVE_RANGE`), finds the nearest **scripted** gameobject within `BOT_OBJECTIVE_OBJECT_RANGE` (60 yd) of that
  point - `AIName == "SmartGameObjectAI"` or a `ScriptId` - and drives the *faithful* interaction, `GameObject::Use`,
  which is what `WorldSession::HandleGameObjectUseOpcode` calls for a client's click. Nothing is credited directly:
  the object's own script has to grant it, and if it credits nothing the step stalls (`State::ObjectiveCreditStalled`)
  and the quest is given up exactly as before. The gossip path keeps its precedence, so 26209's shape is untouched
  (and no scripted gameobject stands within 60 yd of its four homeless NPCs, checked on the live DB).

**The data.** `local_sql_fixes/world/2026_09_27_01_world_quest_26736_kurzen_cage.sql` gives the cage the script the
click runs - `AIName = 'SmartGameObjectAI'` (empty before, so `SmartAIMgr` refused every row for the entry) plus three
`smart_scripts` rows: `SMART_EVENT_GOSSIP_HELLO` (64) with filter 1 (`OnGossipHello` only - `GameObject::Use`, not
the spell-click `OnReportUse`), `SMART_ACTION_CALL_KILLEDMONSTER` (33) for 43921/43920/43919 and
`SMART_TARGET_ACTION_INVOKER` (7), which is the player using the object (`SmartScript.cpp:320` stores the event's
unit as the invoker, and `Player::KilledMonsterCredit` then credits each objective by entry). All three credit on the
one use - the quest's own notes describe one interaction freeing the three. The prisoners are deliberately **not**
spawned: they are the credit targets, and `GetSpawnlessMonsterObjectives` gates this path on "the entry has no spawn
anywhere", so a spawn would switch the bot to the kill path, where a friendly prisoner can never be killed.

**The class.** Of the 85 open `objective_no_credit` rows (682 hits) 13 quests / 21 rows / 390 hits carry at least one
MONSTER objective with no spawn and no KillCredit mapping - the shape this path exists for:

```sql
SELECT p.quest_id, COUNT(*) AS rows_open, SUM(p.occurrences) AS hits
FROM characters.bot_problematic_quests p
WHERE p.reason = 'objective_no_credit' AND p.fixed = 0
  AND EXISTS (SELECT 1 FROM world.quest_objectives qo
              LEFT JOIN world.creature c ON c.id = qo.ObjectID
              LEFT JOIN world.creature_template ct ON ct.entry = qo.ObjectID
              WHERE qo.QuestID = p.quest_id AND qo.Type = 0
                AND (ct.KillCredit1 IS NULL OR ct.KillCredit1 = 0)
                AND (ct.KillCredit2 IS NULL OR ct.KillCredit2 = 0)
                AND c.id IS NULL);
```

They are 26736 (93 hits, this file), 26209 (70, fixed already - only its row was never closed), 26779 (64), 26720 (56),
26773 (24), 26777 (23), 26674 (20), 26739 (16), 26727 (15), 26778 (4), 26760 (2), 26809 (2), 25235 (1). The
controller path is what makes each of them *fixable*: an interaction at the objective's own point is now attempted
and its outcome named in the log, so the remaining ones need the same kind of per-quest world data (the object and
its credit script), not more C++.

- **Testing a *human* path in a port-less stack (item 129's harness, 2026-09-27).** A slice can exercise code that needs a
  real (non-bot) session without a client: a synthetic `WorldSession` over a **loopback socket pair**, plus a `WorldScript`
  that answers the human's LFG proposal and finishes their worldport, driven by `.bots sim <login|join|leave|status> <name>`.
  **`WorldSession::ResetTimeOutTime(false)` is mandatory** - a session that never received a packet reads as idle on its first
  `WorldSession::Update`, has its realm socket closed, and is deleted 60 s later. The harness lives in `cs_bots.cpp` for the
  slice and is reverted before the commit (a copy at `/tmp/item129-harness-cs_bots.cpp`).

### The `objective_no_credit` bucket worked by shape, and the two gaps behind it (2026-09-28, slice `objcredit2`)

The bucket held **111 open rows / 264 hits** (18 rows seen in the previous 3 h), the biggest live bucket
after `prereq_missing`. `dev-tools/quest-ledger/objcredit2-verdicts.tsv` ranks every open row by recency
and carries a verdict per row plus the facts that decide it (per-objective spawn / KillCredit / summon /
scripted / item-source counts, and the guide step the row was recorded on). The shapes:

* **48 rows - an ITEM objective with no loot row anywhere** (`creature_loot_template`,
  `gameobject_loot_template`, `reference_loot_template`, `spell_loot_template` all 0 and no
  `creature_questitem` carrier). That is item 120's families B/C, which that item deliberately did not
  fix (assigning `ctd.LootID` to 26 808 creatures, or spell effects, is a separate decision).
* **46 rows - an item objective whose source exists**: no data defect; the row is a hunt/watchdog
  artifact (kept open as the negative control, the same call items 113/119 made).
* **23 rows - a spawn-less MONSTER objective with no mechanism in this data** (see the closure file).
* **9 + 11 rows - a placed creature the bot credited nothing for / credited only in part**: again the
  hunt, not the data.
* **7 rows - fixed by this slice** (27693, 28202, 27795, 27843, 27849).

**The world half** is `local_sql_fixes/world/2026_09_29_20_world_objective_credit_paths.sql`, all of it
the item-99 shape or the same "the client names the row and it is lost" shape as item 120:

* 27693 - the **Stone Slab** (gameobject 206335, at the guide's own accept/objective point) gets
  `SmartGameObjectAI` + `SMART_EVENT_GOSSIP_HELLO`(64)/filter 1 -> `SMART_ACTION_CALL_KILLEDMONSTER`(33)
  `46339`/`SMART_TARGET_ACTION_INVOKER`(7), plus the `gameobject_questender` relation the client's own
  turn-in POI (`quest_poi_points`, ObjectiveIndex 32 at (-6965,-3445) - the slab's spot, as for 27796/27883)
  names and the DB lacks.
* 28202 - the same script on the **Tailor's Table** (206947, 4.4 yd from the objective point) for 47910,
  plus the spawn of its ender **48109 John J. Keeshan**, which the world places nowhere while
  `creature_questender` names it for 28202-28205 (his position is the client's own giver POI for 28239,
  the quest *he* gives: (-8072,-1893), 0.3 yd from the camp's questgiver hub 48085).
* 27795 / 27843 / 27849 - **the Stonard kill objectives**: creatures 46765 "Stonard Ogre", 46770
  "Stonard Warlock" and 46870 "Stonard Defender" have no `creature` row anywhere, no KillCredit mapping
  and no summon, while the rest of the garrison is spawned and all three carry a complete combat
  SmartAI. The 19 spawns are placed on the client's own `quest_poi_points` for those objectives (the Z is
  sampled from the nearest existing *land* spawn, since the POI carries none and three of the markers
  touch the lake).

**The controller half** (`stacks/objcredit2/tree/src/server/game/Bots/BotQuestMgr.cpp`, upstreamed as
this section's patch) is two gaps the data fix otherwise cannot cross:

1. *Accept* - a quest whose `creature_queststarter` entry has **no spawn anywhere** and which has a
   gameobject (or item) source fell into "giver N not in range" and walked at a creature that cannot
   exist for its whole budget (`giver 46339 not in range (guide point (-6964, -3445) is 39 yd away)`,
   quest 27693). A giver with no spawn is now treated like a guild guess: with another source to try it
   says `giver 46339 not in range and has no spawn anywhere for this quest; using its gameobject source
   instead` and takes the gameobject path; with no other source it walks exactly as before.
2. *Kill hunt* - `DoKill`'s search measures from the **bot** (`BOT_CREATURE_SEARCH_RANGE` = 120 yd) while
   its failure path walked to the guide point: a bot already standing there (so the walk is a no-op)
   with the entry's spawns spread wider than 120 yd burned the whole watchdog (`no creature 46770 within
   120 yd for quest 27843; walking to the guide point` - 27795's ogre markers sit 47..144 yd from
   Zygor's kill coordinate). From the point, the step now walks to the **nearest spawn of the entry**
   (`FindCreatureSpawn`), the same destination `MoveToResolved` resolves for a coordinate-less step;
   with no spawn at all it falls back to the old walk.

**Verified in the slice** (`stacks/objcredit2/evidence.log`, verbatim): 28202 credits and turns in -
`credited the spawn-less objective of quest 28202 with gameobject 'Tailor's Table' (entry 206947):
objective total 0 -> 1` and `turned in quest 28202 (quest level 31, bot level 31, 5300 xp)` - after the
pre-fix run recorded the row (occurrences 1 -> 2 at 07:03:49); 27843's spawned Warlock is engaged and
credited (`objective progress 1 for quest 27843 (killing entry 46770)`). **Not verified:** 27693's credit
(the bot paces 30..34 yd from the slab because the bot's own ground at that point is z = 228.05 while the
slab's spawn is z = 200.632 - an object-height/terrain-sample question left open rather than guessed),
and the 27795/27849 turn-ins (the same file and controller as 27843; the level 27 protection warrior
retreats from the Warlock + Imp pair, so the full three-kill sequence did not fit the window).

`dev-tools/quest-ledger/objcredit2-closure.sql` closes the 15 rows over 9 quests this pass proves are
*not* fixable inside this world data - the quests with no `quest_objectives` row and
`QUEST_FLAGS_COMPLETION_EVENT` (26170, 26616, 27200) and the scene/vehicle objectives no object at the
step's own point can carry (25164, 27373, 27516, 27714, 27715, 27770) - with the proof in `detail` and
`Decision = 'data_gap'`; left open on purpose: every row whose objective has a spawn or KillCredit
carrier, and 27776 / 26953 / 27845, where the client or the quest item names the mechanism (spell 88809,
83879, 87293) and only the *caster/aura script* is missing.

### A step whose item has no loot source anywhere is not walked (2026-09-28, patch 0184, slice `nosource`)

`BotQuestMgr::DoHint` has detected the `no_drop_source` shape for a while: an incomplete ITEM objective
whose item neither `creature_loot_template` nor `gameobject_loot_template` names (nor one level of
`reference_loot_template` under either), so the hunt has nothing to resolve. It **recorded the row and
then fell through to the hint handling**, which walked the step's coordinate for the whole travel budget
(`Bot.Questing.TravelTimeout`, 900 s since patch 0183) and recorded `objective_no_credit` /
`objective_unreachable` on top - the walk blamed for a defect of the data.

Now the step gives the quest up where it stands, the same shape `objective_step_unactionable` uses, and
the give-up is **recoverable**: `character_bot_route.giveups` restores it only while this row is open
(patch 0130), so a data fix - or a mechanism the runtime does not model (a reward handed out by another
turn-in, a spell) - retries on the next route pass, and `.bots problems fix` is the retry switch.

Measured in slice `nosource`, quest 28632 "Fresh From The Hills" (item 64662 Pure Glacier Ice: zero rows
in `creature_loot_template`, `gameobject_loot_template`, `reference_loot_template`, `gameobject_questitem`
- the item exists in the client data, `dev-tools/wowdb2 item 64662`):

```
# before (unpatched binary)
Bot 'Trailbot' step 128/312 (collect) quest 28632 npc 0: guide point (6696, -5341) is 723 yd away
Known quest defect hit again (quest 28632, reason no_drop_source, ...): item 64662 has no drop source ...
Known quest defect hit again (quest 28632, reason objective_no_credit, ...): objective total 0 after 30000 ms
Bot 'Trailbot' giving up on quest 28632 for this route (objective total 0): the ledger row is 'objective_no_credit'

# after
Quest defect (quest 28632, reason no_drop_source, ...): item 64662 has no drop source ...
Bot 'Trailbot' giving up on quest 28632: nothing in this world loots item 64662 (the ledger row is
'no_drop_source'), so walking to its objective cannot credit it; moving past its steps
```

- no walk, no budget line, and only the `no_drop_source` row in the ledger. Items whose source *does*
  resolve (quest 25853's 56082, quest 28828's 65890 - both have `gameobject_loot_template` rows) are
  untouched by this change: their live rows are a different defect (the hunt's walk), not this one.

**A quest giver that is `creature_queststarter` but lacks `UNIT_NPC_FLAG_QUESTGIVER`** is the same kind of
"the data says one thing, the flag says another" defect, and it is fixed **per entry, never in bulk**:
joining `creature_queststarter` to a template without the flag matches **217** entries in this world, but
the bulk of those are ordinary mobs whose starter row means "drops the item that starts the quest"
(`682 Stranglethorn Tiger` 18 spawns, `684 Shadowmaw Panther` 13, `687 Jungle Stalker` 52, `9999 Ringo`) -
giving them flag 2 would grow a quest-giver "!" and an empty gossip menu on a plain mob. The one a live
ledger row blames is creature **41402 "Abandoned Bloodwash Crate"** (quest 25707 "The Future of the
Rockpool", 23 live `accept_refused` rows): it had `npcflag = 1` (gossip) and the crate is the quest's only
source (no item starts it), so world SQL `2026_09_29_40_world_quest_starter_npcflags.sql` sets
`npcflag |= 2`. Verified in slice `nosource`: with the giver 5 yd away,
`cannot interact with giver (distance, npc flag or state)` before, `accepted quest 25707 (quest level 27,
bot level 27)` after.

### A bot that never chose a specialization takes a damage spec, by class diversity (patch 0187, 2026-09-28, item 178)

The talent work (patch 0178) gave every bot that *has* a real specialization its compiled build - and left
out exactly the solo questing bots, which still carry the class's `Initial` pseudo-spec (`OrderIndex 4`:
warrior 1446, paladin 1451, …) and therefore have no tree to fill. Patch 0187's `BotSpecMgr` closes that:
a logged-in bot on the `Initial` entry takes a real **damage** specialization
(`Role == Dps`, `OrderIndex < 4`, and one that `bot_rotation` actually compiles), picking the class's
**least-represented damage spec** among the bots of that class - the point being a fleet that is not all
Fury warriors. A tie resolves to the `bot_rotation_spec` class default when it is a candidate, else the
lowest `OrderIndex`. `.bots spec <bot> [<spec>]` shows/sets it (RBAC 1016,
`sql/updates/auth/master/2026_09_27_00_auth.sql`), and `Bot.Spec.AutoAssign` (default 1) gates the policy.

It is applied only to a bot on the `Initial` placeholder, at most once per character (5 s cadence), never to
one that already has a real spec and **never against an operator's pin**: a bot with a `character_bot_rotation`
override keeps its `Initial` spec and the command says so. The mechanics are the ones the LFG role path
already used - `BotRotationMgr::TakeSpecialization` (`Player::ActivateTalentGroup` + `LearnRotationSpells`),
which `ApplyRoleSpec` now delegates to, so no spell is granted by hand and the managers follow on their own:
the rotation resolves from the new spec, `BotTalentMgr` applies that spec's compiled build, `BotGearMgr`
re-scores on the next pass.

Verified in slice `specpolicy` (all four criteria): a level-28 warrior on `Initial` took `fury` and the DB
shows `primarySpecialization 72` after `.bots save`; with 6 arms / 7 fury the next warrior took **arms**
(`Bot 'Thibault' took damage specialization 'arms' (class 1: 6 arms, 7 fury)`) and a mage with 1 fire / 1
frost / 0 arcane took **arcane**; a relog, a level-up and a level-up that *reached* level 10 produced no
second assignment, and the pinned bot `Harold` was refused both automatically and by `.bots spec Harold
fury`; and the talents followed (`Applied 1 compiled talent ranks to bot 'Halian' (spec 72, level 11)` plus
`character_trait_config` rows with the bot-owned `-0x424F54` identifier for the new specs).

**Live (2026-09-28, image `221c8fc89157`):** the pool went from `1446 ×8 / no Arms` to **`71 Arms ×4` and
`1446 ×4`**, i.e. four warriors took Arms because Fury was already represented six times, and a paladin
`Initial` (1451) became **Retribution (70)**.

### Bots run the instance: the dungeon goal (patches 0186/0188, 2026-09-28, item 49)

A bot whose LFG state is `dungeon` **and** which stands on its group's dungeon map (the watchdog's own
`LFGMgr::inLfgDungeonMap` test) now runs the instance instead of holding its guide route: that is
`BotDungeonMgr`, one run per LFG group, gated by `Bot.Dungeon.Goal.Enabled` (default 1-; `FINISHED_DUNGEON`
deliberately stands it down). What it does per tick:

* **The party's tank is the march anchor** (`BotLfgMgr::IsPartyTank`), replacing the leader-bot fallback
  inside a run: everyone else follows the puller, and the puller follows nobody - it is moved by the run.
  That is what fixes the live "an all-bot party stands inert at the entrance" symptom.
* **The puller picks the nearest eligible *reachable* pack**: alive/attackable creatures (no critters,
  totems or non-combat pets) within `Bot.Dungeon.PullRange`, clustered to at most `Bot.Dungeon.MaxPackSize`
  inside `Bot.Dungeon.PackRadius`, **path-probed** with the core's own `PathGenerator` for its
  `Bot.Dungeon.PackProbes` nearest candidates (a pack it cannot walk to is passed over - the Shadowfang Keep
  case where the flat-distance pick was a mob on the floor above, `z=100.2` against the entrance's `z=76.9`),
  and never over the engagement gate's density rule (`Bot.Questing.MaxEngageCamp`), so a run cannot open a
  fight the open world would refuse. A pack it never closes on is abandoned after
  `Bot.Dungeon.PullTimeoutSeconds`.
* **It waits for the party** (`Bot.Dungeon.PartyGatherRadius`) and then attacks - dismounting first - while
  the fight itself stays the existing assist/taunt/leash posture.
* **After the pack**: kill lines per creature, `cleared the pack, moving to the next`, a
  `Bot.Dungeon.LootSeconds` loot window in which every member loots corpses in range through the normal loot
  path, then the next pack. `.bots dungeon status` prints every live run (group, dungeon, map, puller,
  members, pack, pulls/kills/deaths), and `BotDungeonMgr::Update` (a 2 s sweep from `BotMgr::Update`) closes
  runs whose party is gone - including a member the core took out of the world and never put back.

**Verified in slice `dungoal`** (Shadowfang Keep, LFG id 8, map 33 - chosen because Wailing Caverns' mmaps
are incomplete: only 4 tiles for map 43, which is why the first attempt's tank could not chase):
`pulling 'Corpse Eater' (entry 47134) with 4 in the pack … pull 2 of the run`, the gather line
(`5 of 5 member(s) within 30 yd`) and its strung-out transition, `killed 'Frantic Geist' (entry 47131) in
the dungeon run - kill 1 of the run` through kill 9, `cleared the pack, moving to the next: 8 creature(s)
killed in the run so far (3 pull(s), 13 death(s))`, 13 deaths each recovered in place
(`resurrected at full health`), and `instance run: 4 pull(s), 13 death(s) … 9 creature(s) killed`. The path
probe prints its own rejections (`passes over 'Sorcerous Skeleton' (entry 47140): the pathfinder finds no
walk …`), and so does the density gate (`passes over 'Stone Sleeper' (entry 3870): its pack is 8
creature(s), over Bot.Dungeon.MaxPackSize = 6`).

Two honesty notes. The acceptance run used the **slice's own tuning** (`MaxPackSize` 6 and no gather limit,
so the puller commits with a straggler on another level); the shipped defaults are stricter and were shown
in the first pass to *wait* for the party, which is the intended behaviour. And the first pass's kill
counter was wrong - Shadowfang Keep's `Corpse Eater` is reaped and respawns under the party, so every reap
counted as a kill (831 for 3 pulls); patch 0188 counts each pack guid once, which the second pass shows as a
monotonic kill 1..9. What is **not** there yet: bosses, a completion handshake, loot rules, instance
routes/waypoints (a run stops where its search radius stops), dungeon scripting awareness and a wipe policy.

### The 12.1.0 LFG proposal packet: the header bits belong after the members, and the role field is a mask (patch 0189, 2026-09-28, item 88)

Item 88 had been open with a wrong premise. Four id spaces had been sent live in
`SMSG_LFG_PROPOSAL_UPDATE.Players[].Roles` (`LFG_ID_TO_ROLES` read as a table, the 1-based
damage-first ids, the modern `LFGRole` behind `LFG_STRING_FROM_ENUM`, and the raw mask) and the
popup's "Your Role" line stayed "Damage" in every one. That line is drawn by
`LFGDungeonReadyPopup_Update` from `GetLFGProposal()`'s 7th return
(`Blizzard_GroupFinder/Shared/LFGFrame.lua`: `local ..., role, ... = GetLFGProposal()`; `if role ==
"NONE" then role = "DAMAGER" end`; `LFGDungeonReadyDialogRoleLabel:SetText(_G[role])`), and that
return read `NONE` no matter what was sent - so this pass stopped varying role bytes and measured
where the client's member array actually began.

**The measurement that settled it** (slice `wlprobe`, the slice's headless client, the test addon's
new on-screen readout `/wth overlay` - the *drawn* text cannot tell `NONE` from `DAMAGER` because
the client rewrites the former into the latter, and that ambiguity is what made every earlier round
inconclusive). The proposal's per-member `Roles` byte was overridden server-side (a throwaway file
the handler read, one *distinct* value per seat). With all five seats set to 0, or all to 2,
`GetLFGProposalMember(i)` returned the **same** five strings (`NONE, NONE, DAMAGER, DAMAGER,
DAMAGER`) - i.e. the byte did not matter at all, and the strings tracked the seats'
`Responded`/`Accepted` bits instead. The client was reading the member array **one byte early**:
every `Players[].Roles` it saw was really the *flag* byte of the previous seat (0x18 -> DAMAGER),
`Me` landed on the wrong seat, and the popup's role was always `NONE`.

The one byte that caused it is the three-field **bit block written between the member count and the
records**. The shape the 12.1.0 fixes used elsewhere is *bits last*: `e6dd6d8b96` (Core/PacketIO:
Updated to 12.1.0) moved `LfgPlayerDungeonInfo`'s two bits after its reward array and
`LFGRoleCheckUpdate`'s members before its bits, and `f182d82d34` re-ordered `LFGUpdateStatus`'s
bits - while the proposal writer stayed a 2017 RE (`0d06fcee17`) that neither pass touched.

**Two changes** (patch 0189):

1. `LFGProposalUpdate::Write()` - `ValidCompletedMask`/`ProposalSilent`/`FailedByMyParty` moved
   after the member records.
2. `lfg::ClientRoleId` deleted; `SendLfgUpdateProposal` sends the finder's own role unchanged.

**How to read the byte, measured live with the bits moved** (one distinct value per seat, read back
with `GetLFGProposalMember(i)` and the header's own role):

| byte | 1 | 2 | 3 | 4 | 5 | 8 | 24 |
|---|---|---|---|---|---|---|---|
| client shows | NONE | TANK | TANK | HEALER | HEALER | DAMAGER | DAMAGER |

i.e. the field is the client's own `PLAYER_ROLE_*` **mask** - leader 0x01 carries no role, 3 and 5
are `leader|tank` and `leader|healer`, 24 is `Responded|Accepted` (0x18) whose 0x08 bit is DAMAGE -
and `PLAYER_ROLE_DAMAGE` (0x08) is exactly the bit an ordinary accepted member's *flag* byte
carried, which is why the old layout made three seats read "DAMAGER" and the local one "NONE".
`ClientRoleId`'s ids turned a healer's 0x04 into `Leader|Tank` and a dps's 0x08 into a bare
`Leader`, so the field goes out as the mask.

**Verified live** (slice `wlprobe`, screenshots + the raw tuple, all three seats): queue Tank ->
`role=TANK`, drawn "Your Role: Tank"; Healer -> `role=HEALER`, drawn "Healer"; Damage ->
`role=DAMAGER`, drawn "Damage" (correct for a dps, and distinguishable from the bug only through
the tuple, which reads `DAMAGER` rather than `NONE`); the member rows read the roles of the bots'
own masks (the three dps bots `DAMAGER`, the seated healer `HEALER`).

Two traps the same loop left behind, both about the *client*, not the packet: a `--bots 2` slice
needs `Bot.AutoLogin.Max` high enough to hold a healer-capable bot or a tank-queued human waits
forever (item 193; 8 online including a paladin, a monk and a priest resolved the same wait in ~2 s),
and after a failed proposal the client can hold a stale dungeon *selection*, which the server
refuses with `LFG_JOIN_NO_SLOTS` (`lfg.join ... Result: 34` = 0x22, `Dungeons:` empty) - re-picking
the type in the frame fixes it, no server involvement.

### A headless compositor inside the client container, pixels and input (2026-09-28, roadmap item 192)

Item 192's gap is agent pixels under Wayland, and the proposal on the table was a *container-local*
compositor instead of Xvfb: `sway` headless, `grim` for screenshots, `wtype`/`wlrctl` for input,
`wayvnc` for a human viewer, `wf-recorder` for clips. All of those exist in trixie (`ydotool` does
not and was built from source). Probed end to end in slice `wlprobe`, it works - and it took four
distinct blockers, each of which looks exactly like "the client ignores input" from the outside.

**1. The renderer has to be GPU-backed, and the GBM backend lives at the wrong path.** sway headless
starts on pixman happily, `winewayland.drv` connects, and the game cannot present:
`vkd3d-proton: dxgi_vk_swap_chain_create_surface: Surface is not supported for presentation` **493x**
in the launcher log, against **0** for the same build under Xvfb. With `WLR_RENDERER=vulkan|gles2` and
`GBM_BACKEND=nvidia-drm` the next error is a *path* one: `MESA-LOADER: failed to open nvidia-drm:
/usr/lib/x86_64-linux-gnu/gbm/nvidia-drm_gbm.so: cannot open shared object file` - the NVIDIA container
runtime injects the GBM backend at the **host's** path (`/usr/lib/gbm/nvidia-drm_gbm.so` ->
`libnvidia-allocator.so.*`) while Mesa's `libgbm` searches Debian's multiarch directory, and that
directory is a CDI mount point (read-only, so a symlink inside the container cannot be added). One
bind mount fixes it, together with `GBM_BACKEND=nvidia-drm WLR_DRM_NO_MODIFIERS=1 WLR_RENDERER=vulkan
WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128`: the swapchain is then created once and never fails, and
`grim` captures the real client (character select and in-world frames at 1280x720).

**2. wlroots needs a *session* before it creates its libinput backend.** `WLR_BACKENDS=headless`
excludes libinput by design (wlroots builds exactly the backends listed), which is why an empty seat
looked like a wine bug for several rounds. With `WLR_BACKENDS=headless,libinput` libseat tries
logind (**absent** in a container: `Could not get primary session for user: No data available`), then
seatd - which needs a **VT**: `Could not open tty0 to update VT: No such file or directory` (a
container has no `/dev/tty*`), so the session never becomes active (`Timeout waiting session to become
active`), wlroots logs `failed to add backend 'libinput'` and sway exits. **`seatd` with
`SEATD_VTBOUND=0`** is what makes a container work: seatd then says `Added client 0 to seat0` /
`Opened client 0 on seat0`, sway's `get_inputs` lists the device and `get_seats` shows
`capabilities: 3`. Two footnotes: libseat looks for the socket at `$XDG_RUNTIME_DIR/seatd.sock` first
while Debian's seatd serves `/run/seatd.sock`, so `SEATD_SOCK` has to be set; and Debian's seatd has
no `-s` option (its help is `-u/-g/-l/-n/-v`).

**3. The device cgroup has to allow the *created* nodes.** `--device /dev/uinput` lets `ydotoold`
create its device (visible on the host as `ydotoold virtual device`, `Bus=0006`), but the container
cannot read the resulting `/dev/input/eventN`: `dd: Operation not permitted`, even as root - the
cgroup allowlist has the uinput char device (10:223) but not input (13:*). `--device-cgroup-rule
'c 13:* rwm'` plus `-v /dev/input:/dev/input -v /run/udev:/run/udev:ro` (libinput's udev data) and
`--group-add $(getent group input | cut -d: -f3)` (994 here; Debian trixie's own `/etc/group` happens
to name that gid `kvm`, which is harmless) makes the device usable inside.

**4. A device must be on the seat *before* the client starts.** With a device-less seat every
injection path looked broken: `wtype`/`wlrctl` do reach the compositor (a `bindsym F13 exec
/usr/bin/grim …` fires on an injected key, `swaymsg -t tree` shows the game's window `focused: true`,
and the seat gains `capabilities: 2` while a virtual keyboard is held open *across* the client's
startup), yet the wine client acted on nothing. `ydotoold`'s *persistent* uinput keyboard+pointer -
started before the client - is what makes wine bind the seat: with it, all three of the following were
observed against the running client: `ydotool key 103:1 103:0` moved the character selection two rows;
`wlrctl pointer move …` produced the game's own hover tooltip on a character row; and
`wlrctl pointer click left` on "Enter World" put the character in world
(`characters.online = 1` - the evidence is the DB row, plus screenshots in
`stacks/wlprobe/client-state/` (`o0.png`, `o1-uinput.png`, `o2-protocol.png`, `p2-hover.png`)).
`wtype -k` also reaches the client but with **shifted keysyms** (Up read as Escape), so keystrokes
belong to `ydotool`'s raw keycodes until that keymap nuance is understood.

**One honest caveat, and why the mode is not adopted yet.** `ydotool` writes to a *kernel* input
device, so its events are global: the host's own desktop sees the same keys and clicks - unlike the
X11 modes, where XTEST is scoped to Xvfb. `wlrctl`/`wtype`/`wayvnc` are scoped to the slice's
compositor, so an adopted mode would inject through `wlrctl` and keep `ydotoold` only for the
*existence* of a device on the seat. Measured CPU at the character select: **110 % of a core** under
Xvfb + X11 against **13 %** here (550 jiffies/5 s vs 134 jiffies/10 s) - item 192's direction, same
magnitude. The recipe, the config (`etc/sway/config.headless`) and the exact commands are in
`docs/dev-stacks.md` -> *Client slice*; what is left is plumbing (`sway grim wtype wlrctl wayvnc
wf-recorder udev seatd` + from-source `ydotool` in the image, a compose override with the devices and
mounts above, `ydotoold` -> `seatd` -> `sway` in the entrypoint, and `grim`/`wf-recorder`/`wlrctl`
behind the existing `shot|record|key|type|click` ops).

**Third round: it is now a display mode (`--client-display sway`), and the research closed the
open questions.** The four requirements above were wired into the slice tooling - `sway grim
wf-recorder wtype wlrctl wayvnc udev seatd` plus a from-source `dotool` in
`docker/Dockerfile.wowclient`, `stacks/compose.client-sway.yml` for the devices/cgroup/mounts,
`dotoold` -> `seatd` -> `sway` in `docker/client-entry.sh`, and mode-aware `shot|record|key|type|click`
in `client.sh`, with the compositor config at `etc/sway/config.headless` - and verified end to end in
slice `wlprobe`: `launch` (25 s warm), `shot`, `enter-world` ("in world: Kath is online"), `key Down`
(the character selection moved), `type '/run print(...)'` (the line appeared in the game's chat) and
`record` (h264 1280x720, 74 frames).  Two of the round's early workarounds were *replaced* by
better ones that the research found:

* **The GBM backend needs no mount at all.**  Mesa's `libgbm` consults **only** the
  `GBM_BACKENDS_PATH` env var (`src/gbm/main/backend.c`), and that value *replaces* the compiled-in
  `$libdir/gbm`; the NVIDIA container runtime creates `gbm/nvidia-drm_gbm.so` next to the directory
  it mounted `libnvidia-allocator.so.<ver>` from (`internal/discover/graphics.go`), which on an Arch
  host is `/usr/lib/gbm` - while Debian's libgbm looks in `/usr/lib/x86_64-linux-gnu/gbm`.
  `GBM_BACKENDS_PATH=/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm` in the entrypoint is
  the whole fix (and it is what Apptainer does for the same reason); `nvidia-ctk cdi generate` has no
  option for the GBM directory, and no loader variable can redirect it.  The bind mount is gone.
* **The "shifted keysyms" are not shifted - the compositor's virtual keyboard is unusable for wine.**
  `winewayland.drv` ignores keysyms for key events and derives the Windows scancode from the raw
  keycode (`key2scan()` in `dlls/winewayland.drv/wayland_keyboard.c`: `UINT scan = key2scan(key)`,
  with a `key2scan(keyc - 8)` path that matches wlroots' `wlr_keyboard_notify_key` doing
  `keycode = event->keycode + 8`), while **wtype's synthetic keymap renumbers keys positionally**
  (`<K1> = 9, <K2> = 10, …`) and then sends those small numbers: `wtype -k Up` sends key **1**, which
  `key2scan()` reads as scancode 0x01 = **Escape**.  No `xkb`/layout setting can change that (wine uses
  the keymap only for its `KBDTABLES`), `wtype` has no numeric-keycode option, and the same symptom is
  reported for `xfreerdp`.  So keys go in through uinput, now with **`dotool`** (`dotoold` runs
  `dotool` reading a FIFO, `dotoolc` writes actions in; actions name real keycodes: `key k:103`) -
  chosen over `ydotool`, which the probe used and which is the same mechanism but with a daemon socket
  and no raw-keycode syntax.
* **The uinput leak is inherent** (Linux has no input namespace: `namespaces(7)`, the OCI spec's
  devices array), and no compositor `EVIOCGRAB`s its devices (libinput's maintainer removed
  grab-by-default; `libinput-debug-events --grab` is opt-in and libevdev calls grabbing "generally a
  bad idea"), so `dotoold`'s events reach the host's KWin too - and an external grab would starve the
  container's compositor as well.  What *scopes* injection is the compositor's virtual-input protocols
  (the pointer path, `wlrctl`) or `libei`; hiding the device from the host's consumers
  (`LIBINPUT_IGNORE_DEVICE`, or `ID_SEAT` + a stripped `uaccess` ACL, or disabling it in KWin over
  D-Bus) works but also hides it from the slice's own libinput when `/run/udev` is shared, so the
  honest record is: **the pointer is scoped, the keyboard is not**, and that is a property of uinput.

One probe trap worth keeping: never `pkill -f <pattern>` in a script that also *contains* that
pattern's text (launching `Burralis Game Launcher.exe` next to a `pkill -f` for it kills the script's
own shell, rc 143) - `wineserver -k` instead.

### The patch series catalog (verbatim, as listed in AGENTS.md until 2026-09-28)

The `00NN-*.patch` enumeration moved out of *Packaging: dev branch + out-of-tree C++ patch series*:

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

## Moved out of AGENTS.md (2026-09-28, lean pass)

The always-on file was cut to roughly half its bytes; the paragraphs below are its removed sections,
verbatim, because the facts in them are not restated anywhere else.

### Client-data skew: resolved 2026-09-26

`data/dbc` + `cameras` + `gt` had been extracted from client **69814** while the live client was
**69933**; they were re-extracted from 69933 (the extractor announced `Detected client build 69933`)
and validated before the worldserver restarted: `wowdb2 check` = 374/374 layouts ok, item 1357 →
`StartQuestID 26353`, spells 30455/44544/190356 present, the Chromie gossip link intact (records
32282/31216 → `GossipOptionID` 51901/51902), the gear item-type coverage unchanged (13 classes / 53
rulesets / 565 stat rows / 411 item-type rows), the `DBErrors` log did not grow. Rollback copies:
`data/{dbc,cameras,gt}.69814`.

### The image is built here, not pulled

The server image is **no longer pulled from Docker Hub**. It is compiled from the `trinitycore/`
source tree by `docker/Dockerfile.trinitycore` (a local reproduction of the upstream CircleCI `pch`
job + `contrib/Docker/Dockerfile` packaging), driven by `./build-trinitycore.sh`. `docker-compose.yml`
points at `trinitycore/trinitycore:local` and carries a matching `build:` stanza, so `docker compose
build` / `up --build` also works.

### The client slice (items 190/192), as AGENTS.md stated it on 2026-09-28

`./stack.sh new <name> --with-client` stands up a **headless game client** inside the slice: Xvfb
1280x720 on the 3090 (CDI), the stack's own Wine/Proton prefix and a reflinked copy of the 126 GB
client tree (0 new bytes each), driven by `./client.sh <slice>` (`launch` - auto-login from
`login.txt` - then `enter-world`, `shot`, `record`, `key|type|click`, `logs`, `addon install|dump`,
`evidence`). It logs into the slice's **own** bnetserver/worldserver (`portal 127.0.0.1` inside
bnetserver's network namespace - the portal must be an IP literal), so a bug only a client can show -
the LFG ready popup's role line, item 88 - is observable instead of arguable. Verified end to end:
character select and world entry in-container at 30 fps, screenshots an agent can read. **Display
modes** (`--client-display <mode>`, or `./client.sh <slice> display <mode>`): `headless` (Xvfb, the
default), `visible` (Xvfb + x11vnc for a watching human), `host` (a window on your own X display),
`wayland` (a native surface on your compositor - the human's, no agent pixels) and `sway`: a
**headless sway compositor inside the container**, no X server at all, the client rendering through
`winewayland.drv` with `grim`/`wf-recorder` for pixels and `wlrctl`/`dotool` for input - ~8x less CPU
than Xvfb (13 % of a core against 110 % at the character select) and the same `client.sh` verbs. Item
192; the four things it needs (`GBM_BACKENDS_PATH`, `seatd` + `SEATD_VTBOUND=0`, the device cgroup, a
uinput device on the seat before the client starts) and the one caveat (uinput keys also reach your
desktop) are in `docs/dev-stacks.md` -> *Client slice* and `skill://wow-client-slice`.

## Moved out of docs/dev-stacks.md (2026-09-28)

`docs/dev-stacks.md`'s *Client slice* section was cut to the architecture and the traps the skill
does not own; the operational card is `skill://wow-client-slice` (the display-mode table, the
`client.sh` verb list, the `sway` op→tool table, the general trap list and the `/wth overlay` method
write-up all moved there, and the `/tmp/.X99-lock`, `pipefail` and client-image-rebuild traps stayed
in `docs/dev-stacks.md`). The mode-verification paragraph moved here verbatim:

Verified 2026-09-28: in `visible` mode x11vnc runs inside the container on the same `:99` the agent
captures, the port is published on `127.0.0.1` only, and a VNC handshake completes (`RFB 003.008`,
security type None). In `host` mode the container sees the host's `:0` and enumerates its windows. In
`wayland` mode the client holds established sockets to `/run/user/1000/wayland-0`, `vkcube --wsi
wayland` renders on the 3090 inside the container, and the game logs in and creates a vkd3d-proton
swapchain (2560x1440, 3 buffers) with no X server present at all. The VNC port is published by the
**worldserver** because a container that joins another's namespace cannot publish ports of its own.

## Moved out of docs/bot-autogearing.md (2026-09-28)

The addon's scoring/usability/equip rules, as that file stated them until 2026-09-28 (the compiler
and `BotGearMgr` mirror them; the doc now keeps a one-paragraph digest and points here):

### Scoring (`ItemScore:GetItemScore`)

```
score = Σ  item_stat_value × weight[stat]            (unweighted stats → 0)
      + armor × (weight.ARMOR      or whiteScoreWeight)
      + dps   × (weight.DAMAGE_PER_SECOND or whiteScoreWeight)
      + sockets (prismatic sockets add a gem score)
whiteScoreWeight = min(positive weight) × 0.1
```

* `whiteScoreWeight` is how the addon keeps armor/DPS relevant for casters: a ruleset that has no
  explicit ARMOR/DPS weight still values them slightly.
* Armor types carry a **level limit** instead of a weight: `itemtypes[type] < 0` means "acceptable
  until level `-limit`"; the score is then × 0.9 from level `-limit` and × 0.5 from `-limit + 10`
  (the "grace period"). E.g. `CLOTH=-27` on a druid: cloth is tolerated until 27, undervalued after,
  halved after 37.
* `itemtypes[type] > 0` is a minimum level for that type (`TH_AXE=20` for an elemental shaman: no
  two-handed axes before 20). A type with **no row is not usable at all**, which is how the addon
  keeps a warrior out of cloth.
* `primary` marks the class/spec primary stat (str/agi/int).

### Usability (`ItemScore:IsValidItem`)

Cloaks are level-1 for everyone. Otherwise the type must be in `itemtypes`; a negative limit
invalidates the item at `-limit`; a positive value is a minimum level. Then class restriction, spec
restriction and item minimum level are checked. Quest items are "protected": `Upgrades:IsUpgrade`
always equips them.

### Equip decision (`Upgrades:IsUpgrade` + `get_upgrade`)

* Candidate must be scorable, valid, and not user-blacklisted.
* Slots come from `InventoryType` (`get_slots_by_type`): 1H weapons → main hand + off hand, 2H
  weapons → main hand, rings/trinkets → two slots, thrown → off hand.
* A 2-hand/1-hand mismatch against the item currently in that slot cancels the swap.
* No item equipped → always an upgrade. Equipped item of quality ≤ 1 with score 0 → any positive
  score wins. Otherwise the candidate must score **strictly higher** than the equipped item.
* Uniqueness (`CanUseUniqueItem`) is checked before equipping.
* Dual-wield / Titan's Grip (`CanPlayerDualWield`): Frost DK, rogue, demon hunter, Windwalker monk,
  Enhancement shaman, Feral/Guardian druid at level 10+; Fury warrior at 14+ with Titan's Grip
  (2-handers in both hands). Rogue subtlety treats non-dagger 1-handers as off-hand only.

## Moved out of tools/rotation-compiler/README.md (2026-09-28, lean pass)

Passive spell ids seen in a codex `Cast` line and classified `KNOWN_PASSIVE` (otherwise drafted as
dead data): `228264` Voidform, `1240401` Void Volley, `1247777` Comet Storm, `1250566`, `1260264`,
`1272694`, `325201`, `384376`, `406646`.

Hero-talent-only specs: the Assassination rogue and Beast Mastery hunter codex entries mark **every**
step `heroRequired`, so a bot (which has no hero talents) gets nothing from them — the two specs with
the least data are the two whose codex entry is entirely hero-gated. The reader reports
`0 draft row(s)` for them, which is correct, not a bug.

The not-carried row's prose gates: `431044` Frostfire Bolt (frost mage) on an **aura stack count**
("12 or more stacks"), `199786` Glacial Spike on "5 Icicles", `470057` Voltaic Blaze on a **timer**
("Flame Shock has 6 s left"), `198590` Drain Soul / `433082` Slicing Winds on a proc the bot may not
have; `383327` Final Verdict / `406647` Templar Slash are hero-talent steps.

## Moved out of tools/client-testing/addons/WowTestHarness/README.md (2026-09-28)

The `client.sh addon dump` extractor note as the README carried it (factually stale since
`client.sh:628` began allowing the trailing comma; kept here as the record of why the comma matters):

> Note for `client.sh addon dump`: its extractor regex is
> `\["json"\]\s*=\s*"(.*?)"\s*\n\}` (and the same without the bracket prefix). The client's
> serializer always emits a trailing comma before the closing brace
> (`["json"] = "...",` newline `}`), so that pattern never matches a SavedVariables table and
> the step exits with `the SavedVariables file has no json string`. Fix: allow the comma, i.e.
> `'\["json"\]\s*=\s*"(.*)",?\r?\n\}'`. (Verified against the real saved-file layout:
> single-entry tables such as `idTipConfig = { ["mountEnabled"] = true, }` always carry the
> comma.)

The second way to get the JSON out (a client exists per slice, so both paths are documented):

```
# 2) python, tolerating the serializer's trailing comma
python3 - <<'PY'
import json, re
text = open(".../WowTestHarness.lua", encoding="utf-8", errors="replace").read()
raw = re.search(r'\["json"\]\s*=\s*"(.*)",?\r?\n\}', text, re.S).group(1)
raw = (raw.replace('\\n','\n').replace('\\r','\r').replace('\\t','\t')
          .replace('\\"','"').replace('\\\\','\\'))
json.dump(json.loads(raw), open("dump.json","w"), indent=2)
PY
```

Two ways to get the JSON out: the first needs no unescaping at all and is preferred; it uses the
host's Lua 5.1, which parses the client's saved Lua exactly. (The `lua5.1` command itself stays in
the README.)

## Moved out of docs/build-tooling.md (2026-09-28, lean pass)

### Where the time goes in an image build

`docker/Dockerfile.trinitycore` copies the whole source tree into the builder stage
(`COPY trinitycore/ ./`), so **every** build gets a *fresh* tree and `make` re-invokes
the compiler for every translation unit. Measured on the last two builds:

| | first build (cold ccache, `sql` layer exported) | one file changed (warm ccache) |
|---|---|---|
| cmake configure + `cmake --build` + `cmake --install` (one RUN) | 75.8 s | **36.4 s** |
| packaging (`cp -a contrib/Docker/.`, `cp -a sql`) | 0.6 s | 0.6 s |
| runtime-stage COPYs | 0.8 s | ~0 s |
| BuildKit export + unpack (6.47 GB image) | 34.6 s | ~0.8 s |
| **wall clock** | **122 s** | **47.6 s** |

`Building CXX object` + `Building C object` lines per build: **1589 + 76 = 1665**
invocations, i.e. the entire tree, for a one-line change. The 4.2 GB `sql` tree that
ships inside the image is what makes the export/unpack step expensive — but only when
that layer changes; a C++-only change re-exports just the `bin/`/`lib/` layers (0.6 s).

### ccache: what it does and does not do

The builder has a persistent BuildKit cache mount for ccache, and `ccache --show-stats`
prints cumulative numbers for the cache's whole lifetime, so a single build's ratio
cannot be read off it. What the numbers do say:

* `Cacheable calls: 16241 / 179876 (9.03 %)`, `Uncacheable calls: 163635 (90.97 %)`.
* Almost all compiles go through the game/scripts PCH (`-DUSE_COREPCH=1`,
  `-DUSE_SCRIPTPCH=1`), and ccache only caches a PCH-using compile when
  `CCACHE_SLOPPINESS` contains `pch_defines,time_macros`. The Dockerfile now sets it
  (`ENV CCACHE_SLOPPINESS=pch_defines,time_macros`) — before that, PCH compiles were
  reported as uncacheable.
* Even with ccache working, the 36.4 s build RUN for ~1665 invocations (~22 ms each,
  consistent with cache hits rather than real compiles) is a *fixed* cost: make still
  invokes every TU, cmake re-runs, the PCH is rebuilt and the binaries are relinked and
  installed. ccache removes the compile work, not the per-build shell/IO work.

**Conclusion:** ccache makes image builds tolerable but cannot make them incremental —
a fresh tree always re-invokes every TU. Iteration wants a persistent build directory,
which is what the dev loop provides.

### Related fixes made while measuring

* `local_sql_fixes/cpp/apply-patches.sh --check` defaulted to `--ref HEAD`. On the
  `bots` branch HEAD already contains the framework, so every patch reported
  "does not apply" — a broken-looking series from a perfectly good tree. The default is
  now `origin/master` (falling back to HEAD), and a ref that already carries
  `src/server/game/Bots/BotMgr.cpp` is rejected with an explanation instead of 35 git
  errors. `-q` is now genuinely quiet (progress to `/dev/null`, `git apply`'s own
  diagnostics still visible).
* `worldserver --version` is the standard way to identify a running stack (see
  *Build / run / verify* in `AGENTS.md`); the dev loop keeps it meaningful.

## Moved out of docs/reference/follower-dungeons.md (2026-09-28, lean pass)

### The `ExtraActionButton`

**Absent as a server concept in all three trees** - no opcode, no spell, no DB2 field, no handler. The only generic
primitive that exists is the action-bar override aura, `SPELL_AURA_OVERRIDE_ACTIONBAR_SPELLS = 332` /
`_TRIGGERED = 333` (`SpellAuraDefines.h:419-420`; 608 spells use 332 - druid forms, vehicles), which follower dungeons do
not use. The only trace of the feature in the whole dataset is the client keybind `BINDING_NAME_EXTRAACTIONBUTTON1`.
`[INFERENCE]` the retail client's button probably sends a CMSG the core has not named; unverifiable without the Blizzard
Interface source, which is not on this disk.

### The data is all there; the server ignores it (PlayerCondition bullet)

- `PlayerCondition.db2` strings: *"This dungeon is not currently available on Follower difficulty."*, *"Follower Temple of the Jade Serpent is not yet available."*

## Moved out of tools/talent-compiler/README.md (2026-09-28 lean pass)

### Under *What it reads*

Both Lua files are loaded by `extract.lua` in a sandboxed `lua` process, which prints one
JSON object per build. No addon code executes.

### Under *Purchase order*

Zygor supplies order *within* each array but no cross-array level stamps, so the compiler
interleaves: class pick *i*, spec pick *i*, and — from index 30 on — hero pick *i-30*.
This is a *request* order, not a guarantee: the runtime commits a rank only when the core's
`TraitMgr::ValidateConfig` accepts the resulting prefix, so a rank whose class, spec or
hero currency has not unlocked at the bot's level is skipped on that tick and retried when
the bot levels. A step that never becomes legal costs nothing.

### Under *Coverage (2026-09-27, client 69933, 38 suggested builds)*

Every suggestion the compiler cannot map is printed with the exact reason; a new addon
revision or a client-data change shows up as a coverage change in that report, not as
silently wrong rows.

## Moved out of dev-tools/wowdb2/README.md (2026-09-28 lean pass)

### Under *Consumers*

`compile_rotations.py` and `compile_gear.py` used to carry their own minimal WDC5
reader; both now import this package, and their output was verified byte-identical
across the change (roadmap item 51's evidence).

### Under *What it knows*

Roadmap item 51 (2026-09-26) is the reason it exists: "which item starts quest 26353" could
not be answered from client data, and had to come from a comment in
`local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql`.

That mapping is the only place where a file name is tied to its metadata, and the two do
not always share a spelling — `LFGDungeons.db2` is `LfgDungeonsLoadInfo` /
`LfgDungeonsMeta`, `Achievement_Category.db2` is `AchievementCategoryMeta` — so inferring
the metadata name from the file name silently dropped every such table (this is how
`LFGDungeons` was missed until item 49 needed it).

### Under *Tests*

(`pytest dev-tools/wowdb2/tests` works as well.)

* `test_answer_item_quest_starter.py` — the question that started the tool: item
  1357 → quest 26353 through `ItemSparse.StartQuestID`, plus the
  `ItemEffect` → `SpellID` → `SpellEffect(Effect=150)` chain on real rows, plus a
  pin that item 1357 has no item effect in this build.
* `test_answer_lfg_random_pool.py` — roadmap item 49's fact through the CLI:
  `find LFGDungeons --where TypeID=6` is 67 rows, every one `MapID=-1` (and the
  TypeID histogram), so the LFG work can measure itself.

`test_layouts_drift.py` also pins the store discovery itself: every
`DB2Stores.cpp` declaration whose file exists must have a layout.

## Moved out of local_sql_fixes/cpp/README.md (2026-09-28 lean pass)

### Under *Historical note*

The framework originally lived on a long-lived `bots` branch (commit
`ef310a144b`, "Bots: server-side player bot framework (initial login
milestone)") that diverged from `master` and had to be merged upstream on every
update; that is why the *shipped* form moved to the patch series. The branch is
back as a *development* form only — `master` in `trinitycore/` remains a clean
fast-forward of `origin/master`, and the series remains the artifact a build
consumes.

### The dungeon run speaks the compiled guide, and stops walking its buttons (patches 0196/0197, 2026-09-29, items 202/203)

Two changes to the guided dungeon run, both measured in The Stockade (The Stockade: LFG dungeon 12, instance map 34, 54-step guide, 6 kill steps, 28 tactic lines) and in Blackrock Depths: Detention Block for the second half.

**The run had no voice.** The compiled guide reached each bot's own log (`AnnounceGuideTips`) and nothing else, so a real player grouped with the bots - every LFG fill - had a party that fought well and said nothing about the instance they were in. `Bot.Dungeon.GuideChat` (dist default 1, chat only) changes that: the puller (the tank, the march anchor) says the step's own line, and every tactic line is said by the *first* member holding the role it is addressed to - `TANK`/`HEALER`/`DAMAGE`, or the tank for a general or `EVERYONE` line. One speaker per role on purpose: three damage bots reading the same tactic is noise, not guidance. The send is the same `WorldPackets::Chat::Chat` + `Group::BroadcastPacket` the bots' `state goal` answer uses (`BotMgr::HandleGroupChat`), so a socket-less bot's own copy is dropped and a real session's is not; every line is also logged, because the headless slices have no chat frame to read it from.

The text is data: `bot_guide_step.guide_text` (characters SQL `2026_09_29_02`, idempotent; compiler change in `tools/guide-compiler`), the guide's own words with its directives stripped (`|q`, `|goto`, `|only if`, `|scenariogoal`, `|grouprole`, colour codes), a `kill 1 <name>##<entry>` line's leading count and `##` suffix removed, and a tactic line's `|tip` payload. 20 311 dungeon rows carry it. The count strip is limited to the acquisition verbs on purpose: `Phase 2 will start` and `WAVE 3` are prose the line means to say, and 144 rows measure exactly that.

**Two traps from the first live verification (slice `stockadechat`, 54 chat lines across two runs).** First, the announce sat *after* the done check, so an order the run arrived at already satisfied - the Stockade guide's duplicated `kill Lord Overheat` order 7 - was finished with no line while every other order was announced; the call now happens on entering the order (patch 0197), with the per-order guard keeping it to one line. Second, every line went through the tank, which is correct but means the healer/damage speaker path cannot be exercised by the Stockade - its 54-row guide carries only general tips (24) and `TANK,DAMAGE` ones (2); Gnomeregan's guide (healer/damage lines) is the one to use for that.

**A `click` row with no object is not a step.** 417 of the 780 compiled dungeon `click` rows are Zygor's informational buttons - `Click here to skip Bael'Gar |confirm` - because the compiler hands the rest of the sentence after `Click` to `resolve_click_object` as an object name and finds nothing (the 137 that resolve are real `click <name>##<id>` lines). The run selected them by their coordinate and spent the 25 s arrival-hold on a button it could not press. They are now un-completable (`IsUncompletableGuideStep` covers `click` with no `gameobject_id`; `IsActionableGuideStep` is that predicate plus "a coordinate or a `kill`"), so they are logged once - `Bot 'Hadrian' skips guide step 1 ('click'): it names no object this world has, so the run cannot click it` - and the cursor moves on. Verified live in BRD: Detention Block (The Stockade's guide has no click rows at all): 3 skips, and `grep -c "walks the party to guide step [0-9]* ('click"` = 0 over 111 824 console lines.

**A config key read on the hot path is a log bomb.** `Bot.Dungeon.GuideWalkTimeoutSeconds` was in the dist but not in `configs/worldserver.conf`, so one 643 s run wrote 26 854 `Missing name …` lines (~1000/min: `ConfigMgr` prints it on *every* `GetIntDefault`). Recorded for the next config audit (items 169/170): a `Bot.*` key the runtime reads per tick belongs in the live conf, not only in the dist.

### The Stockade runs: the first all-bot boss kills, the completion that never exits, and the healer that never heals (2026-09-29, items 205/206/207)

Three live runs, all all-bot (no human session), all in The Stockade, after item 204 gave every boss kill row its entry.

**Run A (slice `stockade`, 643 s).** 8 pulls, 8 credited kills, 46 deaths, and the party's first credited boss kill: `Bot 'Levelbot' killed 'Lord Overheat' (entry 46264) in the dungeon run - kill 6 of the run` (the guide-kill counter on the walk lines goes non-zero for the first time). Hogger (46254) then died too - the LFG run reached `FINISHED_DUNGEON`, which only `OnDungeonEncounterDone` can set - but the killing blow was never credited and the party never left: the core's exit teleport was `Player Trailbot is being teleported out. Current Map 34 - Expected Map 34` (a same-map no-op), the janitor tore the claim down 60 s later, and the five bots stayed on map 34 while the self-queue afterwards saw `Only 1 of the 1 online bot(s)`. Randolph Moloch (46383) never died: the room is a 5-6 pack and `Bot.Dungeon.MaxPackSize = 3` refused it 21 984 times.

**Run B (slice `stockadechat`, the chat build).** 4 finished steps, 5 kills, 37 deaths, every boss order given up after 60-78 s with `the party cannot get any closer to its point`; the chat worked exactly as designed. The wedge is the same cap, plus a party that corpse-recovers where it fell and walks back into the same fight.

**What the two runs pin down.** (1) The dungeon is *finishable* - an all-bot party killed the final encounter - but the completion has no handshake: credit, loot, leave the group, leave the instance (item 205). (2) The boss-room pull cap is the binding constraint on which bosses can even be attempted (item 206). (3) The healer question is answerable now: the party's seated healer was a holy paladin and it emitted **zero** `heals '…' with rotation spell …` lines in 643 s and again in the second run, casting only on itself (`rotation cast spell 20473 on 'Hadrian'`), while disc/mistweaver/preservation heals do land (item 194) - so holy paladin's heal ladder or its selection is the gap (item 207).

**Chromie Time, recorded so it is not re-litigated:** queuing a *Classic* dungeon on this client is gated by the Cataclysm timewalking campaign (record 5, mask 0x9) - the client ships no record whose own era is classic, so `Bot.ChromieTime.Expansion = "df"` refuses the dungeon (`6 outside its era`) and record 5 is the correct setting. The five bots had their timeline cleared so the framework re-entered it (`Bot 'Trailbot' entered Chromie Time 5 (cata) at level 30`).

### Cap 6 does not open the boss rooms, and the run's own restart crashes (2026-09-29, items 206/208)

**The pack cap was the wrong knob, and now there is data.** The third Stockade run raised `Bot.Dungeon.MaxPackSize` from 3 to 6 (slice `stockadecap`, 951 s, 4 pulls, 7 kills, 68 deaths) and did *worse* than the first: no boss was pulled at all, let alone killed. The reason is the *cluster* rule, not the cap: `Bot.Dungeon.PackRadius = 12` makes a boss's whole room one pack, so the best case was still one over the cap - `passes over 'Randolph Moloch' (entry 46383): its pack is 7 creature(s), over Bot.Dungeon.MaxPackSize = 6` (289 occurrences), with packs of 8/9/10/11/12/13/14 seen 399/470/938/819/5/190/1233 times, **95 693** pass-overs in the run (vs 21 984 at cap 3), Hogger never even reached. Item 206 is therefore "how does a run open on a boss in a crowded room" (a sub-cluster, the boss as the anchor with its room as adds, or a cluster measured from the puller), not "what is the cap".

**A restart with a run in flight segfaults (item 208, the promotion blocker).** Restarting the slice's worldserver while the run was live made every boot die ~19 s in: `docker inspect` `RestartCount=10`, `docker events` `die exit=139` about every 19 s, no assert, no exception and no shutdown line, `OOMKilled=false`, 140 GB free. The last log line before each death is the run rebuilt for the persisted claim (`is in a dungeon run driven by the compiled dungeon guide '…The Stormwind Stockade'`), and the host's systemd-coredump caught the cores: `SIGSEGV /usr/local/bin/worldserver`, `#0 0x000055dfccc306a4 (/usr/local/bin/worldserver + 0xdf06a4)` with a single valid frame (#1 is `0x00007f0000000001`, i.e. the recorder saw no usable caller). Deleting `characters.lfg_data` (dungeon 12, state 5) bought exactly one boot; clearing `characters.groups`/`group_member` as well let a new run form, and the crash returned with it. So the trigger is a *live* run being rebuilt at boot, not a stale claim by itself. Diagnosis in flight (slice `crashloop`, bisecting `dd644a641a^` / `dd644a641a` / `738b00f4fc` - the offset belongs to the last).

**Three operational traps this run also proved.** A slice's reflinked `characters` DB can predate the guide import (`bot_guide_step` 152 325 rows with `guide_text` NULL and `bot_dungeon_guide` **empty**), so a slice that is about to run a guide must verify `bot_dungeon_guide` and `guide_text` before blaming the code. `wow_stack new bots=6` sets `Bot.AutoLogin.Min=6` but leaves `Max=4`, so the pool can never seat a 5-man party until `Max` is raised. And every rostered bot carried `chromieTimeExpansionId=16` (Dragonflight) persisting across the restart, which the finder refuses for a Classic dungeon (`not a dungeon-queue candidate for dungeon 12: a Chromie Time timeline outside its era`) because the era policy only *fills* a bot that has no timeline - `.bots chromietime <bot> 5` per online bot (record 5 = cata = the Classic gate) is what made them eligible.

### The all-bot run's segfault: the healer's gates read the enemy (patch 0198, 2026-09-29, item 208)

The fourth Stockade run's observation ended with a crash loop, and the crash turned out to be the most important finding of the round - a latent null-deref that every all-bot dungeon run hit 1-2 minutes in, and that would have hit the live stack the same way.

**The evidence.** `docker inspect` `RestartCount` climbed, `docker events` showed `die exit=139` about every 19 s, no assert/exception/shutdown line, `OOMKilled=false`; the host's systemd-coredump recorded seven cores, all `SIGSEGV /usr/local/bin/worldserver`, all at `+0xdf06a4`. `coredumpctl info` gave `#0` and `si_addr = 0x9f0`; with the slice's own binary (whose LOAD segments match the cores' `NT_FILE` page offsets) gdb resolved it to `BotRotationMgr::UpdateBot(Player*, unsigned int)+4084` and the faulting instruction `mov 0x9f0(%r13),%rcx` - a null-checked pointer pair at `0x9f0`/`0x9e8` (`Unit::GetHealthPct`'s first load) - with **`r13 = 0`**, `r15 = 3`, and the step bytes at the frame reading `SpellId 20473` (Holy Shock), `Target 3` (`BotRotationTarget::PartyMember`), `TargetHpMax 85`. The call immediately above it passed `%r13` as `IsCastingInterruptible(Unit*, Unit*)`'s first parameter, i.e. `victim`.

**The bug.** `BotRotationMgr::UpdateBot` computes `Unit* gateTarget = targetType == PartyMember ? healTarget : victim;` and then, inside `if (gateTarget)`, reads every target-side condition from **`victim`** - `GetAura`, `HasAura`, `IsCastingInterruptible(victim, bot)`, `GetHealthPct`, `GetName` - which is `bot->GetVictim()`, **null whenever the bot is out of combat**. The block's own comment already states the correct semantics ("the victim for a hostile step, the member the healer picked for a `PartyMember` one"), and `ResolvePartyHealTarget` had already filtered the member by band, aura and heal-in-flight, so those re-checks "pass by construction" - for a heal row they must read the member. The rungs of item 194's ladders all carry `target_hp_max` bands, so `cond.TargetHpMax < 100` was true on the first rotation tick after the party stopped fighting, and the null `victim` was dereferenced. Two consequences: the crash, and - where it did not crash (a victim present) - the band re-check silently read the *enemy's* health, which is why a healer could heal at full health.

**Why it appeared now.** `git show dd644a641a^:…BotRotationMgr.cpp` carries the line verbatim: the block came in with `074c97f6e1` ("an in-instance party healer heals the party, tank first", item 96, 2026-09-27), two days before the guide-chat commit - the chat/announce work is innocent, and the sibling slice that ran the *live* binary `376db10bb468` crashed identically. What changed is exposure: before the heal ladders a holy paladin had **no** `PartyMember` step to evaluate (the template's `bot_rotation` had 549 rows with no paladin heal step), so the block was never reached on a healer; item 194's ladders and the new paladin rungs supplied the rows, and a party that is hurt while its healer has no victim - every post-fight moment in a dungeon - became the trigger. A restart was not even required: the crash lands naturally ~2 min into a run.

**The fix.** Every target-side read in the block now uses `gateTarget` (identical for a hostile step, since `gateTarget == victim` there). Instruction-level confirmation in the rebuilt binary: the `IsCastingInterruptible` call takes the `gateTarget` slot and the band gate loads through a null-checked base (`mov 0x60(%rsp),%rcx; mov 0x9f0(%rcx),%rcx`) instead of `r13`. Verified after the fix: a boot with a resurrected run heals and does not crash, and the restart-with-a-run-in-flight repro no longer reproduces.

**The traps this leaves behind.** (1) The `if (gateTarget)` shape is a standing invitation to read the wrong pointer: the predicates take a `Unit*`, and `victim`/`gateTarget` are both in scope. (2) The `si_addr`-plus-disassembly route is what made this diagnosable without debug info: `coredumpctl info` names the offset, `nm -nC` brackets the function, `objdump -d` around the PC shows the null-checked load, and the step bytes in the frame identify which *data row* reached the line. (3) `coredumpctl` needs no root to print that much, but reading a core file does - and a `Release` build with a symbol table is enough for a function-level backtrace.

### The reference mines move under `third-party-cores/` (2026-09-29, housekeeping)

The four read-only third-party checkouts that sat at the repo root - `NokrebCore/` (the Windows repack,
prebuilt binaries) and the three forks `RoleplayCore/`, `Voidspark/` and `stefalwow/` - now live under
`third-party-cores/`, and their write-ups moved off the root into `docs/third-party-cores/`
(`nokrebcore-findings.md`, `roleplaycore-findings.md`, `voidspark-findings.md`). All four are gitignored
at their new paths - `NokrebCore/` was tracked before the move and was untracked with it (`git rm -r
--cached`; the binaries are still on disk, they are just not ours to version) - and `AGENTS.md`, the
packaging skill's repository layout, `ROADMAP-done.md`'s artifact cells, `docs/reference/*` and the
`local_sql_fixes/world` comments that cite `stefalwow` all point at the new locations. Nothing else
changed: the trees were moved with `mv` on one filesystem, so their contents, HEADs and remotes
are untouched, and this archive's own references to the old root-relative names are left verbatim - they
are what was true when they were written, and the trees they name are found under `third-party-cores/`.

**Follow-up, same day: the NokrebCore repack was deleted.** `third-party-cores/NokrebCore/` (126 files of
Windows binaries: `worldserver.exe`, `bnetserver.exe`, the VC++/OpenSSL/MySQL DLLs, its configs and
`install_patch.py`) and its write-up `docs/third-party-cores/nokrebcore-findings.md` are both gone - the
audit's own first finding was that the repack ships **no C++ sources** (0 `.cpp`/`.h`), so it is the one
reference mine of the four with nothing to read that the kept fork does not already carry: the repack is
a `StefalWoW` personal fork, and that fork's own source is retained at `third-party-cores/stefalwow/`.
The item-30 verdict's summary stays in `docs/history/roadmap-done-narrative.md`, `ROADMAP-done.md`'s
item 30 says what became of it, and the remaining three mines are unchanged.

**... and the three remaining mines were then refreshed, by tool.** The first run of
`wow-update-third-party-cores` (`.omp/tools/wow-update-third-party-cores.ts`; `op=status` is the
read-only report, a bare run is the update) fast-forwarded two of the four: `RoleplayCore`
`20696ad8c3` -> `5178ce90b1` (5 commits, all upstream TrinityCore merges and script removals - that
fork tracks our own upstream, and `edabc454d0` is in the list) and `stefalwow` `b5d94105` ->
`def0367395` (the depth-1 mirror, fast-forwarded); `Voidspark` (`cb13b0d`) and `mod-playerbots`
(`7bae1b5`) were already at their tips. A refresh moves HEADs while the findings quote the HEAD they
were read at, so `docs/third-party-cores/roleplaycore-findings.md` now records both for
`RoleplayCore`, and this archive's `stefalwow` pointers name `b5d94105` as the read point.

**Then the mod-playerbots module got the tree it belongs to.** `mod-playerbots/` sat at the repo
root as a bare clone of the module; it now lives inside `third-party-cores/azerothcore-wotlk/` - a
depth-1 clone of the *fork* (`github.com/mod-playerbots/azerothcore-wotlk`, branch `Playerbot`, the
AzerothCore 3.3.5a superproject the module is loaded by) - at `modules/mod-playerbots/`, which is
where that tree's own loader looks for it. The whole fork is one mine and one ignore rule
(`/third-party-cores/azerothcore-wotlk/`), the root `mod-playerbots/` path is gone, and
`wow-update-third-party-cores` now carries five entries: it fetches the fork and the module inside
it as two independent checkouts, each against its own expected URL and branch.

### The dungeon-death round: the departure teleport, the threat ceiling, and the loop that is left (patches 0200-0207, 2026-09-29)

**The live end-to-end.** The operator asked for a bot-only Stockade run on the *live* stack and a
bounce with it in flight. Arming it needed three things the self-queue does not do for you: a timeline
(`.bots chromietime <bot> cata` - every bot carried era 16 and `QueueParty` never moves timelines, only
the human-fill half does), `Bot.Dungeon.QueueWithoutPlayer = 1` + `DungeonId = 12`, and a party the
manager could seat 1/1/3 (Trailbot prot warrior, Hadrian holy paladin, three dps). The run started,
three kills and one death in two minutes, and `docker restart wowmidnight-worldserver` with the run
live came back clean - 32 heals of the holy ladder (`20473` band 85, `19750` band 70, `85673` band 60)
down to members at 23 %, no core, `RestartCount 0`. What the run *did* expose is what the next twelve
hours were about: `Bot 'Hadrian' DIED: killer 'Rowdy Troublemaker'`, the tank 47.7 yd away on another
mob with `threat 0.0`, the dps held at `251%` of the *healer's* threat, and the healer logging
`fights 'Vicious Thug' from range (24.0-30.0 yd): 0.5 yd`.

**The batch.** 0200 the pack cap default 5 (asked for; item 206's cluster is the deeper knob); 0201 the
departure teleport (`LFGMgr::TeleportPlayer(player, true)` starts a far transfer,
`BotMgr::AcknowledgeTeleport` finishes it on the bot's own tick, `SendBotOutOfInstanceIfStuck` reads
"not done" while one is in flight); 0202 the invariant that made it safe after the first version
aborted a server (`Map.cpp:943 ASSERTION FAILED: remove` - a cleared state plus a second teleport
re-entering `Map::RemovePlayerFromMap`); 0203 the ranged stand-off re-issued when a mob walks inside
it; 0204 the pull hold for a member recovering from corpse recovery (8 s, twice `BotAI`'s delay);
0205-0207 the tank's threat discipline.

**The ceiling, three times.** `AssistHoldsForThreat`'s reference was "the engaged tank, else the top
threat", and each slice round took a layer off it. 0205: never a *healer* (live: `its threat 1199.0 is
14988% of 'Furybot's 8.0`) - mod-playerbots' `ThreatValue` reads the highest *tank's* threat and
answers "no constraint" when none holds the mob. 0206: the ceiling only protects a mob the reference
*holds* (`GetVictim() == reference`) - the slice's T4 window had both dps held at `7596%`/`5986%` of
the tank's 28 threat while the mob killed the healer. 0207: a **taunt** satisfies `GetVictim()` for its
whole duration while the tank's threat stays at 8, so the reference is the enemy's **top threat**
instead (`slice-stockade3`: the taunt, then seven lines later the same holds at `1659%`/`931%` of
`8.0`/`10.5`). Each rule is one the mines already had: Voidspark keys its tank side on
`untaunted_enemy()`, mod-playerbots on a percentage of the highest tank's threat. **0206 and 0207 are
committed and live but not verified by a run** - the operator stopped here.

**What the slices measured, and what is left.** `slice-stockade2`, four teardowns: the departure and
the abort are fixed (all five members on map 0 every time, 0 assertions, 0 segfaults, `RestartCount
0`), the pull hold fires and releases at 8 s. The deaths, though, are a loop: **26 deaths in 452 s**
(T4: 5 pulls, 9 kills) and **30 deaths in 494 s** (the 0207-era binary: 1 pull, 4 kills, killers
spread over seven creatures), with deaths 2-7 inside one engagement at the same two coordinates to
0.1 yd. Corpse recovery revives in place, the party never breaks contact, and the runner-up lever is a
real wipe policy (roadmap item 218) - Voidspark's `State_Idle` disengage + regroup-at-entrance and
`State_Dead`'s reclaim-away-from-camp, or stefalwow's `HandleDeathInDungeon` (revive at
`GetEntranceLocation()`) plus a healer resurrect queue.

**The mines.** All five third-party trees were mapped for bots/dungeons/rotations (their write-ups are
in `docs/third-party-cores/`, the port list in roadmap rows 218-220): RoleplayCore has **no bots at
all**; stefalwow's is `FollowshipBots`, ~131 files of *creature*-based hirelings with a Deadmines-only
hardcoded dungeon, RNG spell rows and no threat logic; mod-playerbots is a
Strategy/Trigger/Action AI with 21 dungeon strategies and real threat/aggro logic (its healer
survivability is broken by construction - `has aggro` is true whenever any tank is a mob's victim);
Voidspark is the richest - 156 per-dungeon scripts + a 17-field `DungeonAdvice`, a group-duty
coordinator, a ~25-sub-rule dungeon cascade with wipe/regroup/rez/strand recovery, and 57 hand-written
APLs with six-layer tank ladders. A targeted pass answered whether our LFG proposal-role fix exists
there: **nobody fixed the write order** (RoleplayCore, stefalwow and Voidspark all ship the 7.x
bits-before-records `SMSG_LFG_PROPOSAL_UPDATE`, and Voidspark drives that popup from a *human's* queue,
unfixed), the mask half needed no fix there (a `ClientRoleId` conversion never existed in their trees -
it was ours, patches 0150 -> 0189), and AzerothCore 3.3.5a cannot have the bug at all (a plain byte
stream that no bot code builds).

**Tooling this round.** The five mines moved under `third-party-cores/` (the NokrebCore repack deleted -
prebuilt Windows binaries with no source) with their write-ups under `docs/third-party-cores/`;
`wow-update-third-party-cores` fetches and updates all five (its first run moved RoleplayCore
`20696ad8c3` -> `5178ce90b1` and stefalwow `b5d94105` -> `def0367395`); the mod-playerbots module was
moved into the AzerothCore fork's own `modules/` where that tree loads it; `wow-prune-slices` turned
the branch-pruning rule into a tool (89 of 90 delivered branches pruned); four abandoned slice stacks
from earlier sessions and an orphaned worktree were reaped (303 GB -> 147 GB); and a fresh slice's
cloned DB was found to have an empty `bot_dungeon_guide` (the template is stale - import the four
`bot_guide*` tables, or the run silently uses the proximity pack finder).


## Session 2026-09-29 (evening) - the wipe cascade closes, the loot batch boots, the compile loop

**The wipe cascade, completed (item 218, patches 0210-0214, decision w3).** The delivered half went in
first: `0210` R4's revive-away-from-camp, `0211` the R1/R2/R3/R5/R6/R7/R8 cascade (the live dead-count
latch on `Bot.Dungeon.WipeDeaths`, the disengage/regroup shapes, the run's own first-seen entrance, the
pull hold, strand relocation, the bound through `LeaveDungeonRun`), `0212` the live-found fix that a
disengage opens on its own count rather than on the entrance, and `0213` the dungeon-scoped
`Bot.CorpseRecovery.InDungeons` gate. `wow-integration` replayed `slice/slice-wipe218b`: `bots`
`32ae53e3fed0` -> `e548ad15230b`, series 209 -> 213, applies cleanly.

**The revive-off A/B, and what it proved.** With the in-dungeon revive off a real wipe forms and the
cascade fires end to end (latch 3/5 dead -> 6 `wipe disengage` lines over 0-75 s -> `stood down on its
wipe policy` at 90 s -> `instance run: 2 pull(s), 9 death(s) ... (the group is gone)`). Two findings, both
defects: **zero** dead members came back by any path, and the run controller is ticked only from a living
member (`BotAI::UpdateAI` returns at the corpse-recovery gate before `BotDungeonMgr::UpdateBot`), so with
the last survivor down neither recovery nor R8's bound could fire - a wedge that froze a run permanently.
`0214` closes both: the wipe policy now runs on a downed bot's own tick (`BotAI::HandleDungeonDeath` ->
`BotDungeonMgr::UpdateWipeDowned`, so the book advances when every member is down and all five deaths are
recorded), and a dungeon death is handled server-wide - `Player::RepopAtGraveyard` for a human,
`BotAI::HandleDungeonDeath`/`ReviveAtDungeonEntrance` for a bot, the entrance resolved per map from the
map's own areatrigger (`ObjectMgr::GetMapEntranceTrigger` -> `world_safe_locs`; The Stockade's 3599,
"Stormwind Jail Entrance Target"), behind the new `Death.DungeonReviveAtEntrance` (default 1). The mine's
corpse run (release/spirit-heal/corpse-walk) is **deliberately not ported** - the user rejected it as too
error-prone. Integrated from `slice/slice-wipe218c`: `bots` `e548ad15230b` -> `1f79c5d8ffbe`, series
213 -> 214, applies cleanly. Verified live after promotion: a 131 s Stockade run reached its summary with
members dead, all 5 deaths recorded, and a non-recoverable wipe ended the run instead of spinning.

**The loot batch boots (item 154, 225; decisions l1/l2/l3).** The boot updater applied `2026_09_29_50`
(the Stalker), `60` (225's `LootID` assignment: 917 entries / 980 difficulty rows, plus its report half -
16 creatures with no table anywhere and 35 422 pairs / 25 871 creatures wanting authored loot, both
reported, never invented), `70`-`78` (154's quest-item loot, 25 rows / 6 items), `80`-`88` (the gear pass:
148 `creature_loot_template` rows authored from wowhead's per-NPC normal-encounter-journal rates as
`Chance = count/outof*100`, calibrated against the tree's Azure Vault file `193633` = 1108/5249 = 21.11,
all 148 ids resolved against the client's `ItemSparse` by name, `GroupId 0` kept deliberately so a kill
can yield nothing) and `90`-`95` (the spawn pass: 7 `creature` rows for bosses that existed as templates
and were spawned nowhere, guids 11800156-11800162, z/facing from the nearest same-area spawn, map 2662's
map-wide gap recorded rather than authored). The l5 carrier check settled a suspected data defect the other
way: 2515's guide step 2 kills `199614`, a second `Telash Greywing` that is scenery
(`UNIT_FLAG_IMMUNE_TO_PC|IMMUNE_TO_NPC`, no `ScriptName`, our own `azure_vault.h:45-54`), **not** a loot
carrier - no loot was authored for it; the real defect is the guide killing it instead of the scripted
`186737` (question D1).

**The guide compiler's kill-id pass (decision l4).** `resolve_dungeon_kill_ids()` repoints only a
*phantom* kill-step entry to the same-named entry spawned on the row's own instance map (nearest the
step's point when several) and flags what it cannot decide (`npc_id_unspawned`, in `coverage.txt`). Full
compile: 1201 guides / 172510 steps, 167 repointed pre-dedup -> 65 emitted rows changed; the seven audited
rows come out as the audit's values. The compiler's only output is a full-table rewrite, so the live table
took the stopgap **characters SQL `2026_09_29_80`** (80 guarded UPDATEs: the 7 audited + 73 more of the
same defect across 26 further maps); the next `import-routes.sh --compile` makes it a no-op. Deliberately
untouched there: 2515's four kill rows (a duplicate-id shape - D1), 2662's three (a map-wide gap), and the
143 rows whose entry spawns on *another* map (item 219's keying question).

**The build loop (decision w4), measured.** clang bakes each input's mtime/inode into the PCH and `git
worktree add` stamps every header with its checkout time, so md5-identical inputs produced 117 389 888- vs
117 389 912-byte PCHs and ccache - which keys on the PCH - left 1 229 of 1 617 objects unshareable
(lifetime hits 6.96 %). Fixed with `-fno-pch-timestamp` at both configure sites, `CCACHE_MAXSIZE=30G` on
the shared volume (it sat at its 5 GiB default with 784 evictions) and a per-builder `JOBS = 28/N`. Trap
found in the first pass: the bare `-fno-pch-timestamp` is a `-cc1` option and clang 19's driver rejects it
(`did you mean '-Xclang -fno-pch-timestamp'?`); `47c4fad` fixed `dev-loop.sh` and
`docker/Dockerfile.trinitycore` (the ungated copy `wow-promotion` exercises).

**Promotion, and the two things the tooling could not catch (`47c4fad`).** `wow-promotion`'s preflight
refused on the six `Bot.*` keys patches 0211/0213 read that the live conf lacked (its designed trap);
added at `4907e82`. It could *not* see `Death.DungeonReviveAtEntrance` (patch 0214's core key, read in
`Player::RepopAtGraveyard` and by a bot's recovery) because the scan filtered `Bot.*` - also added, with
the four `Bot.CorpseRecovery.*` timing keys the patch's dist documents. The scan was then widened to one
rule (a dotted literal is a config key when the branch's own `worldserver.conf.dist` documents it, or it is
in our `Bot.*` namespace, with the series as provenance): 135 keys read / 729 set, `missing: none`,
`VERDICT: ok`. The promote applied the pending migrations; the live banner is `1f79c5d8ffbe`.

**State tonight.** 214 patches at `bots` `1f79c5d8ffbe`; the live image and `worldserver` report
`TrinityCore rev. 1f79c5d8ffbe` (bots branch); **23** bots online (`bots list`: 23 enabled of 35
rostered); the live conf carries `Death.DungeonReviveAtEntrance = 1`, the six `Bot.CorpseRecovery.*` and
the five `Bot.Dungeon.Wipe*` keys. `wow-integration`/`wow-promotion`/`wow-prune-slices` are the workflow
tools; AGENTS.md holds their contract. Left open with evidence gathered and nothing implemented: D1 (the
guide kill-id tie-break), D2 (the boss-loot pool shape) and the seven authored spawns' placement check.

## 2026-09-29 night — patches 0227-0236 (the round-E batch)

| patch | what it does |
|---|---|
| 0227 / 0228 | the `Cosmetic Barrier Stalker` (196211) made truly cosmetic — one world-SQL row, **renumbered to `2026_09_30_05`** inside the slice branch so the applied stream (already at `_03`) does not skip it silently (item 230) |
| 0229 / 0230 | the 75 Dungeon Finder entrance ids over the 20 maps the finder leaves locked out (the modern ≥2579 5-mans and the delve maps), renumbered to `2026_09_30_06` (item 234's first half) |
| 0231 | the heal guard (`BotRotationMgr::Load()` warns for a healer-seatable spec with no heal rung) + the holy-paladin ladder rows + `Bot.Heal.Enabled` actually read (items 228/231) |
| 0232-0235 | the 12.1 Icicles / Freezing / Shatter family: the scripts and their bindings (world SQL `2026_09_30_04`), the tick while the transform holds the five, the core's own mastery mods as the mastery's numbers, and the counters the chain logs (item 2, stages C+D) |
| 0236 | the frost spec-64 ladder rows with the Icicles spender (characters SQL `2026_09_29_96`; icicles' own `_94`, healguard's `_95`) |

**State tonight.** **236** patches at `bots` `16489982b9`, applying cleanly to `origin/master`
`edabc454d0`; `slice/*` empty (all 22 branches pruned after integration); the live stack promoted from the
series; the live conf carries every key the code reads (139 read / 732 set, `missing: none`) and
`Bot.Heal.Enabled` now means something. The host's `pacman -Syu` killed dockerd mid-pass — the stack is back
with `restart: always` on both trinitycore services, and the diagnosis is a trap in `AGENTS.md`.

## 2026-09-30 — packaging: the patch series becomes a branch bundle, and its churn is gone (items 300/301/304)

**Why the series went.** It made every patch number an identity ("numbers are never renumbered and never
merged", 798 `patch NNNN` citations enforcing it), which forbade exactly the `git rebase -i` squash that
removes churn — so every refactor that undid an earlier change left add-then-remove weight in the shipped
artifact for ever, and a "trivial" cleanup became a numbering crisis. Measured on `ac52b2cd79ee` with a
per-line provenance walk (tag each line with the commit that introduced it, record which commit killed it,
rename-aware): **217 203 lines inserted over the 312 patches, 137 863 alive at HEAD, 79 328 (36.5%) added
and later removed**. One pair dominates it — 0255 commits 72 747 lines of evidence `.log`s into
`docs/evidence/` and 0256 deletes them — and the item-267 DSL cutover dismantles 1 144 lines from
0215/0213/0288 while emptying 0069/0100/0198 and 0191 entirely.

**The trim (item 304), net-zero by construction.** Every commit's tree was rebuilt as "its old tree minus
the line instances a later commit kills and no later commit re-adds", re-committed with the original
author/committer/date/message, and the four commits left with an empty diff dropped (**0069** "rotation
condition gates can require aura stacks", **0100** "aura timer gates", **0191** "drop the unused parameters
of the guide helpers", **0198** "the healer's target gates read the picked member"). Result: **312 → 308
commits**, insertions 205 850 → 126 530, and `git diff <old-tip> <new-tip>` **empty** — the final tree is
byte-identical, so the trim changed nothing about the running system. Re-measured on the new branch: 23
dead instances of 137 199 (0.017%). The pre-trim history was held by a `bots-backup` branch and dropped
the same day (see below); the dropped commits are tombstones in `patch-map.tsv`, and the retired series
itself is recoverable from this repo's own history (the parent of the packaging landing).

**The packaging (item 300).** `local_sql_fixes/cpp/bots.bundle` — a thin git bundle of
`origin/master..bots`, 5.1 MB, regenerated by `work.sh publish` — is now the shipped artifact, and
`patches/`, `patch-index.tsv`, `patch-index.sh` and `apply-patches.sh` are deleted. A bundle needs no
numbering rule: the branch inside it is a real branch, so squash/rebase/drop/rename are ordinary git
operations. `apply-patches.sh --check` became **`work.sh check [--ref REF]`**, which replays the bundle in
a throwaway worktree (no ref moved, checkout untouched) and is what `build-trinitycore.sh`,
`update-trinitycore.sh`, `work.sh promote` and both `.omp` workflow tools now call. The Dockerfile
`COPY`s the bundle and runs `git fetch --no-tags --update-head-ok … "+refs/heads/bots:refs/heads/bots"` +
`git checkout -f -B bots refs/heads/bots`; the build arg became `APPLY_LOCAL_FRAMEWORK` and the flag
`--no-framework`. Two `git bundle create` runs over the same commits are **not** byte-identical (packing
order), so `publish` compares the bundle's ref sha with the branch tip, not the bytes. The `.dockerignore`
ships only the bundle out of `local_sql_fixes/cpp/`. Consequence worth knowing: a build from a *clean
master* checkout now reports the **branch** sha + `(bots branch)` (the builder checks out the bundle's
branch) where it used to report `<master-sha>+ (master branch)`, and `update-trinitycore.sh`'s image
verification was taught that case.

**The citations (item 301).** `patch NNNN` is now frozen history, resolved through
`local_sql_fixes/cpp/patch-map.tsv` (312 rows: number, retired file name, subject, old sha, new sha; the
four dropped numbers carry `refactored away`). Nothing was rewritten mechanically: 798 citations stay
readable, and new work is cited by commit subject or sha.

**Slice-branch hygiene the rewrite forced.** Two stale branches (`slice/swapgate232`, `slice/taunt269`)
were cut from the pre-trim history, so after the rewrite their whole old framework history showed up as
"pending work" for `wow-integration` — replaying either would have re-added the trimmed churn. Both were
archived to a gitignored bundle and their refs deleted (their only genuinely-new commit was
`swapgate232`'s parked `NextLadderHeal` code, which item 232's port, patch 0308, already superseded) —
and the archive plus a `bots-backup` branch holding the 312-commit pre-trim history were **then dropped
too** (user decision, same day). The recovery path is this repo's own history rather than a bundle:
`git show <packaging-commit>^:local_sql_fixes/cpp/patches/<NNNN>-…patch` returns the retired file byte for
byte (0255, 73 483 lines), and `patch-map.tsv`'s `old_sha` column names every retired commit.

**Verified, with the paths named.** (a) The trim: `git rev-parse <old>^{tree}` == `git rev-parse
<new>^{tree}`, and `git diff` between the two tips empty. (b) Fresh host: a `--no-local --single-branch`
clone of `trinitycore` at `master` (576 658 objects, no framework) fetched the bundle and produced the
identical tree `3b00f9418b80` with 308 commits. (c) The Dockerfile's apply path end to end: `docker build
--build-arg APPLY_LOCAL_FRAMEWORK=1` printed `Framework bundle checked out: 5fe36f9f6ae8 (bots)` and the
resulting image's `worldserver --version` reads `TrinityCore rev. 5fe36f9f6ae8 … (bots branch)`. (d) The
promote: image == live == branch tip `5fe36f9f6ae8`, `RestartCount 0` on both trinitycore services, 23
bots online, ports unchanged. The two workflow tools were exercised by importing their modules and driving
`execute` with a stub harness (`node /tmp/drive-tool.mjs …`) — **not** through this session's `xd://`
device, which is a snapshot from session start and still holds the pre-edit module; the device is
unverified for them until the next session.

**Deliberately left alone, and why.** Four **already-applied** migrations still name the retired path in
their headers (`sql/updates/characters/master/2026_09_24_00`, `2026_09_25_01`, `…_02`, `…_03`). The
updater re-applies a file whose content hash changed, so annotating one re-runs its
`CREATE TABLE IF NOT EXISTS` + INSERTs — the mechanism that resurrected `bot_rotation` after
`2026_09_30_23` — so a stale comment in an applied migration is a live edit, and the truth lives in
`AGENTS.md` instead. The framework's own in-tree `patch NNNN` citations (12 files) stay as intended frozen
history.

**State tonight.** `bots` (`trinitycore/`) = **308 commits** at `5fe36f9f6ae8`, tree byte-identical to the
312-patch tip `ac52b2cd79ee`; the shipped artifact is `local_sql_fixes/cpp/bots.bundle` (5.1 MB, in sync);
the live image and worldserver both report `5fe36f9f6ae8 (bots branch)`; 23 bots online, `RestartCount 0`.
Still open from the same digest: **item 302** (raw evidence windows out of the tree — `docs/evidence/`
still carries 12.1 MB / 104 files, 26 of them raw `.log`, and the 0255/0256 pair is only impossible *after*
this) and **item 303** (hook isolation: move `scripts/Commands/cs_bots.cpp` into the Bots directory and
shrink the remaining 60-file, 6 863-line upstream hook surface to call sites).

**Item 302, the same evening — the tree keeps conclusions, the raw windows leave.** 29 raw windows (26
`.log` + 3 `.png`, 11.19 MB) left `trinitycore/docs/evidence/`, which fell **12.1 MB → 0.92 MB** (branch
commit `d96d122bbc`: 10 additions, 29 deletions, **0 modifications**, so no prose moved). Six of the 29
turned out to be **byte-identical duplicates already in a slice archive** (`healswap232`'s three client
screenshots, `swapverify232`/`swapgate232`'s `GM.log`, `anchor265`'s `Server.log`) and are cited there
instead of copied; the other 23 were copied to `stacks/evidence-archive-20260930/docs/evidence/…`
(8 506 626 bytes, each md5-verified against the tree file before deletion). The resolution is one hop by
construction: one generated `RAW-WINDOWS.md` per directory that lost a window (9 of them: tree name,
archive path, md5, lines, bytes) plus `docs/evidence/README.md` carrying the convention. Verified after
the move: all 29 citation rows resolve to a real file with a matching md5, and the tree holds 0
`.log`/`.png`. This is the pair that existed in the retired series (0255 committed 72 747 lines of raw
logs, 0256 deleted them) made structurally impossible: a raw window has no home in the tree any more.

**The three follow-up calls, recorded (user, 2026-09-30).** (1) *Pre-trim safety nets: dropped.* The
`bots-backup` branch and the archived slice-branch bundle are gone; recovery is this repo's own history
(`git show <packaging-commit>^:local_sql_fixes/cpp/patches/0255-…patch` returns 73 483 lines) plus
`patch-map.tsv`'s `old_sha` column — a bundle is a convenience, not the record. (2) *Stale applied
migration headers: a new no-op annotation migration, not an edit.*
`trinitycore/sql/updates/characters/master/2026_09_30_27_characters_retired_patch_path_note.sql` (branch
commit `a506e94ad7`) carries the note at the place a reader of the stream reaches, and it is
comment-only **on purpose**: the updater records a file whether or not it contains statements
(`UpdateEntry` follows `Apply` unconditionally), so it applies once and never re-runs. Measured live:
`>> Applying update "2026_09_30_27_…" '603FA9A'` / `Applied 1 query` on the first boot, `up-to-date` with
**0** re-apply lines on the second, `RestartCount 0`. (3) *Docker: reaped.* `docker image prune -a`
(224.1 GB) and `docker builder prune -af` took images 288.3 GB → **12.07 GB**, build cache 3 TB → **0**,
and disk 2.3 TB → **1.6 TB used** (2.1 TB free); the live image survived and the live tip was re-tagged.
**Correction on the record:** the digest that asked for this said the 30 GB `ccache` was a separate volume
and would stay — wrong. It is a BuildKit **cache mount** (~5.3 GB warm, inside the build cache, shared
with the AzerothCore stack's builds), so the prune wiped it and the next build is cold; AGENTS.md's
build-host note now says so.

**Item 303's first half, and the census that reshaped it.** A read-only census of the framework's
6 863 lines over 60 upstream files split them three ways: **hooks** (a call site into `game/Bots/` — a
handful of lines in ~10 *hot* files, e.g. `World.cpp:2013/2258/2636`'s
`sBotMgr->Initialize/Update/Shutdown`, inherently upstream), **relocatable new content** (exactly the two
files the decision named), and **upstream-contract** edits (enum/switch/packet-field additions). Both
named files turned out to be the *cheapest* in conflict terms, not the dearest:
`docs/third-party-cores/roleplaycore-findings.md` §3's 21-file/53-hunk conflict set counts
`worldserver.conf.dist` as **a single hunk** and `cs_bots.cpp` as a file the fork **does not have**. So
the item delivered the one move that is real and unambiguous — `src/server/scripts/Commands/cs_bots.cpp`
(1 780 lines, the framework's only file inside an upstream module's directory) → `src/server/game/Bots/
BotCommands.cpp` (branch commit `805a647d4b`, a pure rename). It needed no loader or CMake change for a
reason worth recording: `bots_commandscript` self-registers through
`ScriptRegistry<CommandScript>::AddScript` (`ScriptMgr.cpp:2736-2739`), so a 2-line residue in
`cs_script_loader.cpp` (`:27` declaration, `:76` call) is the whole upstream cost, and the `game` target
compiles by recursive glob (`src/server/game/CMakeLists.txt:34-38` → `cmake/macros/AutoCollect.cmake:
22-53`). Verified by the image build and live: image == live == `805a647d4b20`, and `.bots list` answered
from the console. The other two candidates became *decisions* rather than code, each with its mechanism
measured: the conf block (`worldserver.conf.dist` 4441-6187, 1 779 of the recorded +1 976) **is**
relocatable — `ConfigMgr::LoadAdditionalDir` (`Main.cpp:212` → `Config.cpp:172-193`) recursively loads
every `*.conf` beside the main one — but a single-hunk block buys no rebase slack, while moving it risks a
per-read `Missing name …` flood and would blind `wow-promotion`'s dist-derived vocabulary to non-`Bot.*`
keys (`Death.DungeonReviveAtEntrance` is the case that matters); and `RBAC.h`'s 18-constant block at
1000+ (`:757-775`) is the one *genuine* collision but its verification needs a client session, since the
console path bypasses RBAC.

## 2026-09-30 (later) — items 303's other two halves and 311: the conf move, the RBAC move, the ccache probe

**The user overrode the census on the conf block** ("Move it to `configs/bots.conf`"), and the move cost
three defects before it worked — each recorded as a trap in AGENTS.md, each paid for once:
`boost::program_options` parses `-cd /configs` as `-c d`, so `--config` appeared twice and the config
file fell back to its compile-time default (**crash loop, `RestartCount 13`**); `LoadAdditionalDir` is
*recursive*, so pointing it at `/configs` merged `bnetserver.conf` **over** the worldserver's own settings
(`LogsDir = ""`, `Updates.EnableDatabases = 0`) and re-loaded `worldserver.conf` itself; and a config file
needs its single INI section, because `LoadInitial` keeps `fullTree.begin()->second` — without
`[worldserver]` the file merged **nothing** while still printing `Loaded additional config file`
(the `Missing name Bot.Enabled` flood, with `Bot.Enabled` silently at its C++ default of 0). Final form:
`configs/bots.d/bots.conf` (1 782 lines, the docs + the live values) and
`command: ["-c", "/configs/worldserver.conf", "--config-dir", "/configs/bots.d"]`, verified live —
exactly one `Loaded additional config file /configs/bots.d/bots.conf`, **0** `Missing name Bot.*`, 23 bots,
`RestartCount 0`, and `logs/worldserver/Server.log` still written. `worldserver.conf.dist` lost **1 777
lines**. Two consumers had to move with it and one of them broke every slice for a while (`stack.sh`'s
`Bot.AutoLogin` sed, plus `wow-promotion`'s vocabulary and set-keys scans — the tool's own guard caught
the stale path by refusing a promote with `missing: 120`). Also dropped while in there:
`Bot.CorpseRecovery.GroupRezRangeYards`, a rename leftover the code reads **nowhere** (the reader is
`RezReachYards`), which had been about to be enshrined in the new file.

**The RBAC move, and the client verification that corrected its premise.** The 18 ids (1000-1017) left
upstream's enum for `src/server/game/Bots/BotRbac.h` as `constexpr rbac::RBACPermissions` values — the
type matters, because `ChatCommand.h` builds with `rbac::RBACPermissions` and not `uint32`, so this form
leaves every call site compiled unchanged. The first version also left a 4-line pointer comment at the
append point; the second removed it, and `RBAC.h` is now **byte-identical to upstream**
(`git diff origin/master -- …/RBAC.h` empty) — the collision is gone, not shrunk. Verified from a **client
session** (slice `rbac303`, branch `ea8ad80571`), because the console bypasses RBAC: with
`(1,1004,granted=1)` `.bots list` answered with the bot table, with `(1,1017,granted=0)` `.bots strategy`
disappeared from the client's *visible* subcommand list (`FilteredCommandListIterator` skips a node whose
`IsInvokerVisible` is false), and flipping 1004 to `granted=0` removed `.bots list` again — the same-id
flip that proves the account row is what the client's check reads. **The premise I gave the slice was
wrong**, and it said so: a GM-3 client is *not* denied every `.bots` command — sec level 3's
`rbac_default_permissions` row is `192 = Role: Sec Level Administrator`, and `rbac_linked_permissions`
links 192 → 1000-1017, so the role already grants all 18 (my own queries only looked for direct
`permissionId BETWEEN 1000 AND 1017` rows and read the empty result as "denied"). The slice also found
something unexplained and left it as ROADMAP item 313: the session's *effective* set was only 10 of the
18 the role links, and which 10 shifted between logins.

**Two false-OK paths in the new preflight, both fixed.** `preflight_bundle` rebased inside the throwaway
worktree, where `HEAD` is the worktree's own detached HEAD — so its one real caller
(`build-trinitycore.sh --ref HEAD`) rebased the bundle tip onto *itself* and passed unconditionally; the
ref is now resolved to a sha in `$SRC` first. And a thin bundle's base is frozen at export time: once
`update-trinitycore.sh` fast-forwards master, a `bots` that is *behind* it still rebases cleanly, so the
check said OK while the image was silently built from the old base — the series' "must apply to the new
master" gate, lost in the move. `check` now refuses with `the bundle's branch is N commit(s) behind
<ref>` and names the fix, verified against a scratch ref that simulates upstream moving (it fails), with
`--ref HEAD` on the branch still passing.

**Item 311's answer was "not available here".** The ccache cannot become a named volume on this builder:
`RUN --mount=type=volume` fails with `unsupported mount type "volume"` even with a pinned
`docker/dockerfile:1.11` frontend (the docker driver's embedded BuildKit does not implement it, and a
named volume would anyway land uid-1000 host ownership against the uid-1001 build user). The durable
equivalent is recorded and measured instead: the ccache is an `exec.cachemount` record, so
`docker buildx prune -f --filter type=regular` drops the layer cache and leaves it, while `-af` wipes it
(one cold build, 2m57s). Cache health: cold build stored 1 675 objects, the next served 1 674 hits, the
promote after a tree change 2 113 of 5 025. The reap's real saving was measured with `df` — `/` 2.3 TB →
1.5 TB used (~0.8 TB), not the 2.6 TB `docker system df` prints (it sums shared layers per record) — and
it also removed `circle-ci:debian-13-runner` and `wowclient:local`, which a client slice needs; a slice
agent re-tagged the *builder* as the runner to unblock itself and that had to be undone by `docker pull`,
because `Dockerfile.trinitycore`'s runtime stage `FROM`s that tag.
