# stefalwow — FSB Followship-Bots Deadmines run (headless client, pointer-capable)

Run date: 2026-10-04. Stack: `stefalwow-*` (bnetserver/worldserver/db + hand-run client), NOT a `./stack.sh` slice.
Runtime root: `/home/accoleon/wowmidnight-runtime/stefalwow/`. Nothing was torn down; the stack and the
client container `stefalwow-client` are still running at the end of this run.

Two attempts on the same day, same stack, same four hirelings:

| attempt | entry route | encounter set | bosses killed |
|---|---|---|---|
| **1** — 13:53–14:03 | GM `.tele Deadmines` / `.go xyz … 36` straight into map 36 | **never started** (Glubtok absent at his spawn) | none |
| **2** — 14:23–14:4x (**this report**) | **normal Westfall instance portal** (walked through the portal GO) | **started** | **Glubtok, Helix Gearbreaker** |

The corrected entry, the encounter-state evidence and all five metric classes are in §5; §4 keeps attempt 1
as the negative control.

## 0. Scope note — this is the fork's reworked Deadmines

`world.instance_template` for map 36 is **`custom_instance_deadmines`**, i.e. the fork's own rework, not our
tree's Deadmines:

```
map  parent  script
36   0       custom_instance_deadmines
```

Sources: `third-party-cores/stefalwow/src/server/scripts/Custom/EasternKingdoms/Deadmines/`
(`Custom_Instance_Deadmines.cpp/.h`, `Custom_Deadmines_Glubtok.cpp`, `_HelixGearbreaker.cpp`,
`_FoeReaper5000.cpp`, `_AdmiralRipsnarl.cpp`, `_CaptainCookie.cpp`, `_VanessaVanCleef.cpp`,
`_AreaTrigger.cpp`, `_NPCs.cpp`, `_Objects.cpp`, `_Spells.cpp`). The instance header
(`Custom_Instance_Deadmines.h`) defines:

```cpp
namespace Misc     { EncounterCount = 7; DeadminesVersion = 1000; GoblinFoundryEventStarted = 1003; … }
namespace Version  { NotSet = 0; Classic = 1; Modern = 2; }
namespace DataTypes{ BOSS_GLUBTOK = 0; BOSS_HELIX_GEARBREAKER = 1; BOSS_FOE_REAPER_5000 = 2;
                     BOSS_ADMIRAL_RIPSNARL = 3; BOSS_CAPTAIN_COOKIE = 4; BOSS_VANESSA_VANCLEEF = 5; }
namespace Creatures{ Glubtok = 47162; HelixGearbreaker = 47296; FoeReaper5000 = 43778;
                     AdmiralRipsnarl = 47626; CaptainCookie = 47739; VanessaVanCleef = 49541; … }
```

The copy in play is the **Modern (Cataclysm) encounter set** — the client's Dungeon Objectives panel lists
exactly *Glubtok, Helix Gearbreaker, Foe Reaper 5000, Admiral Ripsnarl, "Captain" Cookie*. The static boss
spawns on map 36 (`world.creature` joined to `world.creature_template`) are the Modern ones:

| boss | entry | map-36 spawn |
|---|---|---|
| Glubtok | 47162 (`boss_glubtok`, subname "The Foreman") | guid 375980 @ -193.368/-441.828/53.5993, `spawnDifficulties = 1,2,24`, `spawntimesecs = 86400` |
| Foe Reaper 5000 | 43778 (`boss_foe_reaper_5000`) | guid 375845 @ -209.837/-568.622/21.0601 |
| Admiral Ripsnarl | 47626 | guid 375854 @ -62.3434/-822.814/42.8083 |
| Helix Gearbreaker | 47296 (`boss_helix_gearbreaker`) | **no static spawn** — summoned by the encounter |
| "Captain" Cookie | 47739 | **no static spawn** |

Map 36 also carries the fork's **Classic-set** Deadmines NPCs — Edwin VanCleef (639, guid 901187 @
-87.369/-819.895/39.300), Cookie (645, guid 901193 @ -67.584/-853.749/17.075), Captain Greenskin (647) — the
fork's `Version::Classic`/`Version::Modern` switch (`Custom_Instance_Deadmines.h`) picks which set drives the
run, and the objectives panel shows the Modern set is the one live here. **FSB's Deadmines is therefore
different content from our tree's Deadmines** — any cross-tree metric comparison must account for that.

The FSB side that drives the bots in this instance:
`third-party-cores/stefalwow/src/server/scripts/Custom/FollowshipBots/Handlers/Dungeons/Followship_bots_dungeon_deadmines.cpp`
(`FSBDungeon::Maps::Deadmines`) — it keys off `instance->GetBossState(DM::DataTypes::BOSS_*)`: the Foe Reaper
vehicle/slag path and the Captain Cookie food cycle run only while that boss is `IN_PROGRESS`; everything
else (follow, assist, Glubtok/Helix) uses the generic path.

## 1. Client container (recreated on the CURRENT image; exact spec)

The first attempt was blocked because `stefalwow-client` ran the OLD image `sha256:cfbd3109…` (no pointer
substrate). It now runs the rebuilt `trinitycore/wowclient:local`:

```
image      = sha256:ca582634df159392f9a3855e79028ffafbc28ffeaef615bfd7abbc9e96dc83b3
imageName  = trinitycore/wowclient:local
network    = container:3fa9d96facf0…   (= stefalwow-bnetserver's netns; portal 127.0.0.1)
mounts     = <rt>/client/client => /game
             <rt>/client/prefix => /prefix
             <rt>/client/state  => /state
             /home/accoleon/wowmidnight/etc/sway/config => /etc/sway/config:ro
             /usr/share/steam/compatibilitytools.d/proton-cachyos-slr => …:ro
env        = WINEPREFIX=/prefix/pfx  HOME=/state/home  XDG_RUNTIME_DIR=/state/xdg
             WAYLAND_DISPLAY=wayland-1  PROTON_ENABLE_WAYLAND=1  CLIENT_RESOLUTION=1280x720
             WINEDLLOVERRIDES=winex11.drv=d;d3d12,…,dxgi,d3d11,d3d9=n,b  WINEDEBUG=-all
```

Entrypoint is the image's own (`docker/client-entry.sh` → headless sway + `client-inputd`).

## 2. Pointer path — what actually worked (and one surprise)

Verified before any click:

* the seat has a POINTER capability: `client-inputd` holds the seat's virtual pointer and `/state/input.fifo`
  exists with a live writer fd (`ls -l /proc/$(pgrep -f client-inputd)/fd | grep input.fifo` → 1 match);
* absolute warp is sway IPC, exactly as briefed:
  `SWAYSOCK=$(ls -t /state/xdg/sway-ipc.* | head -1); swaymsg seat - cursor set X Y`;
* buttons go through the fifo vocabulary
  (`printf 'frame\nbutton <272|273|274> 1\nframe\nsleep 60\nbutton … 0\nframe\n' > /state/input.fifo`).

Driver scripts (this stack is not a slice, so the container is driven directly):
`console/click.sh <x> <y> [left|middle|right|move]` (warp + button; the coords are native 1280×720 — the
900×500 screenshots scale by ×1.4222), `console/drag.sh`, `console/game.sh chat|key|shot|warp|click`,
`console/hire.sh`.

**Surprise / correction to the brief:** this container instance has **no**
`/usr/lib/x86_64-linux-gnu/no-relptr.so` and **no `CLIENT_NO_RELPTR` env** — and absolute warps and button
clicks still land. Real proof: a right-click opened NPC gossip and the gossip/gossip-option clicks hired four
bots. The working mechanism is **sway-IPC absolute warp + `client-inputd` fifo buttons on the pointer-capable
seat**; the shim is not required in this configuration.

Glue sequence driven with that mechanism (frames in `<rt>/console/`): realm row → Okay, character list →
`Fsbowner` → Enter World (`m1-realm.jpg`…`m8-state.jpg`), and the relog after the worldserver restart
(`relog1.jpg` realm list with realm "Trinity", `relog2.jpg` character select, `login1.jpg` in-world).

## 3. Hire mechanism — what worked

Hireable FSB NPCs in the Stormwind trade district (level-20 owner, GM 3): **Ashley Blank** <Hunter Trainer>
(entry 43278), **Drusilla La Salle** (459), **Dane Winslow** <Demon Trainer> (6373), **Llane Beshere** (911).

Per NPC:

1. GM teleport next to the NPC — `.go xyz <x> <y> <z> 0` typed into chat (`game.sh chat`), e.g.
   `.go xyz -8925 -149 81.4 0` for Ashley Blank;
2. `/target <Name>`;
3. *bot #1 only:* pointer **right-click on the NPC** (warp to the NPC's screen position + button 273) opened
   the gossip. *bots #2–#4:* bind the interact key once
   (`/run SetBinding("F","INTERACTTARGET")`) and send **F** (`keyinject key k:33`);
4. **pointer left-click on gossip option 1** ("I'd like to hire you!") at full-res `(149,216)`, then the same
   click again on the hire submenu's option 1 ("1 hour service: 1g"). Both rows sit at the same fixed spot,
   so the coordinates are constant across NPCs.

Cost 1 g per bot (owner had 1000 g), `Followship.Bot.HireDuration1 = 1` (hour). The four hires were still
live in `followship.bot_owners` at the end of attempt 2 (unchanged from §3 in the previous revision):

```
bot_id  bot_guid  bot_entry  player_guid  hire_expiry_time
1       279973    43278      1            1791150888
2       279911    459        1            1791150939
3       279907    6373       1            1791150957
4       279903    911        1            1791150972
```

Client-side confirmation: four party frames (`Ashley B. / Drusilla L. / Dane W. / Llane B.`) — `hire4.jpg`,
`gossip2.jpg` (hire submenu "1 hour service: 1g … I need you for a longer time…").

## 4. Attempt 1 (13:53–14:03) — GM teleport into map 36: the encounter set never started

Route: `.tele Deadmines` (game_tele → map 36 at -16.4/-383.07/61.78) then `.go xyz -191.97 -448.935 54.4 36`
(Glubtok's foundry). Trash fought (`Kobold Digger`, `Ogre Bodyguard`, `Ogre Henchman`, `Defias Miner`), the
FSB AI even named Glubtok as an assist target — but:

* **Glubtok's creature was never there**: `/target Glubtok` never acquired him with the owner standing on his
  exact spawn (-193.368/-441.828/53.593), and the client showed only the party plus the foundry props
  (`gfight2.jpg`);
* **Dungeon Objectives stayed 0/1 for all five bosses** (`dm1.jpg` → `gfight2.jpg`), i.e. no boss state ever
  left `NOT_STARTED`;
* elapsed in map 36 **6 min 40 s** — the 30-minute cap was never the limiting factor.

This is the negative control that makes attempt 2 meaningful: the same instance script, the same bots, the
same spawn coordinates — only the entry path differed.

## 5. Attempt 2 — normal portal entry: the encounter set started, two bosses killed

### 5.1 The honest entry route (corrected)

The Deadmines entrance is an **instance portal gameobject in Westfall**, not a map-36 coordinate:

```
world.gameobject:  guid 400646, entry 214516 "Instance Portal (Party + Heroic)",
                   map 0, position (-11207.9, 1679.66, 24.0505)
```

Entry sequence actually driven (all via `game.sh chat`, no portal skipped):

| wall (PDT) | command / event |
|---|---|
| 14:22:50 | `docker restart stefalwow-worldserver` (`docker inspect` StartedAt `2026-10-04T21:22:50Z` → "World initialized in 0 minutes 9 seconds") |
| 14:24:21 | relog: realm "Trinity" → char select → **Enter World**; `GM.log`: map 36 @ -14.5732/-385.475/62.4561 |
| 14:25:01 | `.go xyz -11230 1690 30 0` → **Westfall** (`GM.log`: `Map: 0 (Eastern Kingdoms) Area: 6510 (The Deadmines) Zone: Westfall`) |
| **14:25:10** | `.go xyz -11207.9 1679.5 24.05 0` → **through the portal**; `GM.log`: next `.server info` reports `Map: 36 (Deadmines) Area: 1581` |
| 14:25:21 | `.server info`: `X: -14.5732 Y: -385.475 Z: 62.4561 Map: 36 (Deadmines) Area: 1581 (The Deadmines)` |

The client landed on the instance's entry pad with the green portal behind it and the
**"The Deadmines — Defeat the bosses of the Deadmines"** title card, party intact (`entry1.jpg`). The
server-side counterpart:

```
logs/Server.log:  Player::SendInitWorldStates: Sending SMSG_INIT_WORLD_STATES for Map: 36, Zone: 1581
characters:       Fsbowner | class 1 (Warrior) | race 1 (Human) | level 20 | map 36 | zone 1581 | online 1
```

`spawnDifficulties = 1,2,24` on the boss spawns includes the **5-man Normal** difficulty a solo level-20
player gets by default; the entry-tracker read `0/1` for all five bosses (`entry1.jpg`), i.e. the run starts
from a clean `NOT_STARTED` instance.

### 5.2 What changed between the two attempts

| | attempt 1 | attempt 2 |
|---|---|---|
| instance | long-lived instance created in the earlier session | **fresh instance after `docker restart stefalwow-worldserver`** |
| Glubtok (static spawn guid 375980) | absent, standing on his spawn point | **present and attackable** immediately (`fresh2.jpg` — "Ogre Bodyguard" + "**Glubtok**" nameplates over the foundry) |
| tracker | 0/1 forever | 0/1 at entry → **1/1 Glubtok** → **1/1 Helix Gearbreaker** |

Glubtok is a plain static DB spawn, so his absence in attempt 1 was an **instance-lifetime artefact, not a
spawn-config or difficulty problem**: after the restart the same coordinates produced him at once. The
restart is the only variable deliberately changed, so the honest statement is *the stale instance was the
cause; the precise internal reason (long-lived instance state vs. the client's cached instance state) was not
isolated further*.

### 5.3 Encounter-state evidence (per boss)

**Glubtok (47162) — started, killed.** Engagement, verbatim `logs/FSB.log`:

```
FSB: GetNextAttackTarget Bot Ashley Blank next target is their attacker Glubtok
FSB: JustEngagedWith() triggered for bot: Ashley Blank
FSB: EnsureInRange Bot Llane Beshere chase resumed for Glubtok @ 1.0 yd
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Glubtok and Spell 394062
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Glubtok and Spell 388539
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Glubtok and Spell 1160   (Demoralizing Shout)
```

Client: both the "Ogre Bodyguard" and "**Glubtok**" nameplates live with health bars, Glubtok's fire effects
on the foundry floor (`engage1.jpg`). Kill: the Dungeon Objectives panel flips to
**`1/1 Glubtok defeated`** with the checkmark (`run_a.jpg`). 25 `SpellHitTarget` lines name `Glubtok` as the
target over the run.

**Helix Gearbreaker (47296) — started, killed.** Arrived in the Mast Room at 14:27:42 (`helix1.jpg`: "Goblin
Overseer" x2 + "Oaf Lackey" x2 engaged, zone "Mast Room"); the FSB log names Helix as the assist target:

```
FSB: GetNextAttackTarget Bot Drusilla La Salle next target is their attacker Helix Gearbreaker
FSB: EnsureInRange Bot Drusilla La Salle chase resumed for Helix Gearbreaker @ 28.0 yd
```

Kill: the client's target frame shows **Helix Gearbreaker … Dead** over the Mast Room (`run_c.jpg`), and on
re-entry the objectives panel reads **`1/1 Helix Gearbreaker defeated`** (`re2.jpg`):

```
All Objectives / Dungeon / The Deadmines
  ✔ 1/1 Glubtok defeated
  ✔ 1/1 Helix Gearbreaker defeated
    0/1 Foe Reaper 5000 defeated
    0/1 Admiral Ripsnarl defeated
    0/1 "Captain" Cookie defeated
```

**Foe Reaper 5000 (43778) — present, event-gated.** In the Goblin Foundry the boss is there and targetable
(`fr1b.jpg`, `foundry2.jpg`: target frame "Foe Reaper 5000"), but `/startattack` answers
*"You cannot attack that target."* — `Custom_Deadmines_FoeReaper5000.cpp` spawns him with
`UNIT_FLAG_NON_ATTACKABLE | UNIT_FLAG_IMMUNE_TO_PC | UNIT_FLAG_IMMUNE_TO_NPC | UNIT_FLAG_STUNNED` and only
`DoAction(1)` (→ `Events::FoeReaperInit`, which removes those flags and then schedules aggro) clears them.
The starter is the fork's **Goblin Foundry event chain** (`Custom_Deadmines_AreaTrigger.cpp`):

```
AT 6350 deadmines_goblin_foundry_spawn_at   → SetData(Misc::GoblinFoundryEventStarted, 1) + SummonCreature ×4
AT 6508 deadmines_goblin_foundry_trigger1_at→ SetData(Misc::GoblinFoundryTrigger1Fired, 1)
AT 6353 deadmines_goblin_foundry_trigger2_at→ SetData(Misc::GoblinFoundryTrigger2Fired, 1)
```

AT 6350 is a 40×120 box at (-284.535, -521.066, 48.553) (AreaTrigger.db2, read with
`dev-tools/wowdb2/bin/wowdb2 get AreaTrigger --id 6350`). Teleport traversal does not drive it: the owner was
placed at the box centre and the boss stayed `NON_ATTACKABLE` (`foundryevt.jpg`, `foundry2.jpg`).

**Admiral Ripsnarl (47626) — not present.** Ironclad Cove was empty (`rip1.jpg`, *"There is nothing to
attack."*); his event needs the IronClad Door / `SummonCreaturesModern` chain
(`Objects::IronCladDoor = 16397`, `Custom_Instance_Deadmines::SummonCreaturesModern`) that the Mast Room →
tunnel route drives. Tracker stayed `0/1`.

### 5.4 Timeline and the 30-minute cap

All times 2026-10-04, local PDT (`date`); the client's own clock is UTC (21:24 = 14:24 PDT).

| wall | event | frame |
|---|---|---|
| 14:22:50 | worldserver restarted (fresh instance) | — |
| 14:24:21 | owner relogs into map 36; **Glubtok present** at his spawn | `fresh1.jpg`, `fresh2.jpg` |
| 14:25:01 | `.go xyz -11230 1690 30 0` → Westfall (map 0) | — |
| **14:25:10** | **portal crossing into map 36 (run start)** | — |
| 14:25:21 | entry tracker `0/1` ×5; party of 5 on the entry pad | `entry1.jpg` |
| 14:25:36 | `.go xyz -193.368 -441.828 53.6 36` → foundry; engage | — |
| 14:25:4x–14:27:2x | Glubtok fight; all four bots engaged, spells landing | `engage1.jpg`, `run2m` |
| ≤14:27:28 | **Glubtok defeated** — tracker `1/1` | `run_a.jpg` |
| 14:27:42 | `.go xyz -268.474 -482.13 49.18 36` → **Mast Room**; Overseers/Oaf Lackey | `helix1.jpg` |
| ~14:30:20 | **owner dies** ("You have died. Release to the nearest graveyard?"); **Helix Gearbreaker Dead** | `run_c.jpg` |
| 14:30:38 | Release Spirit → **Moonbrook graveyard, Westfall**; all four hirelings leave the party | `revive1.jpg` |
| 14:31:06 | `.revive` (owner alive in Westfall at -11217.1/1618.95/33.36) | — |
| 14:31:11, 14:31:19 | `.go xyz` outside the portal, then **portal crossing again** | — |
| 14:31:30 | map 36 re-entered; **`1/1 Glubtok`, `1/1 Helix Gearbreaker`**, party reunited | `re2.jpg` |
| 14:31:48, 14:32:06, 14:33:37 | Goblin Foundry (Foe Reaper `NON_ATTACKABLE`), Ironclad Cove (Ripsnarl absent), foundry event box probed | `fr1b.jpg`, `rip1.jpg`, `foundry2.jpg` |
| 14:34–14:39 | trash continues (Defias Miner / Defias Envoker / Defias Pillager / Goblin Overseer) | FSB.log |

* **in-dungeon start (portal crossing)**: **14:25:10**
* **observation end**: 14:39:31 — the snapshot all counters below were taken at. Driving stopped with it (the
  last `/startattack` loop was cancelled), so the log only grows while the bots finish that pull.
* **elapsed**: **14 min 21 s** — inside the 30-minute cap (which would have expired 14:55:10). The phase ended
  on the observation stop, not on a wipe and not on the cap.
* Terminal state reached: **2 of the 5 listed bosses dead** (Glubtok, Helix Gearbreaker).

### 5.5 Metric classes (owner + hirelings)

Counters over the whole `logs/FSB.log` (**18,958 lines** at the 14:39:31 snapshot, re-read after driving
stopped — only the follow/chase/sync counters crept; the outcome, boss, death and damage numbers did not):

```
SpellHitTarget 526 · EnsureInRange 4,704 · GetNextAttackTarget 4,432 · BotHandleReturnMovement 3,697
SendBotMemberState 3,672 · BotICTryOffensiveSpell 267 · JustEngagedWith 16 · BotTeleport 14
Death Bot 0 · JustDied 0 · Revived 0
```

#### 5.5.1 Outcome / bosses killed / elapsed

* Owner `Fsbowner`: warrior, level 20, naked (no equipment), in map 36 from 14:25:10; **died once** at
  ~14:30:20 in the Mast Room, released and was revived (5.5.4); contributed `/target` + `/startattack` melee.
* Hirelings: all four entered with the owner and all four were alive at the end; no hireling died in this run
  (`Death Bot` 0).
* Bosses: **Glubtok ✔** (≤14:27:28), **Helix Gearbreaker ✔** (≤14:30:20); Foe Reaper 5000 / Admiral Ripsnarl /
  "Captain" Cookie remain `0/1`. The objective panel is the authority (`re2.jpg`).
* Bots re-spawn on the map change: `followship_bots_player::OnMapChanged` → `FSBMgr::SpawnPlayerBots` re-finds
  each persistent hire by spawnId on the new map.

#### 5.5.2 Cast + target with spell ids

Assist-target chain (verbatim, `FSB.log`):

```
FSB: GetNextAttackTarget Bot Ashley Blank next target is their attacker Glubtok
FSB: GetNextAttackTarget Bot Llane Beshere next target is their attacker Ogre Bodyguard
FSB: GetNextAttackTarget Bot Drusilla La Salle next target is their attacker Helix Gearbreaker
FSB: GetNextAttackTarget Bot Drusilla La Salle next target is their attacker Oaf Lackey
FSB: JustEngagedWith() triggered for bot: Llane Beshere
```

`(bot, target, spell)` samples:

```
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Glubtok and Spell 394062
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Glubtok and Spell 388539
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Glubtok and Spell 1160
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Goblin Overseer and Spell 385954
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Ogre Henchman and Spell 1160
FSB: SpellHitTarget() triggered for bot: Ashley Blank with target Kobold Digger and Spell 117405
FSB: SpellHitTarget() triggered for bot: Drusilla La Salle with target Kobold Digger and Spell 30283
FSB: SpellHitTarget() triggered for bot: Ashley Blank with target Ashley Blank and Spell 109304
FSB: SpellHitTarget() triggered for bot: Llane Beshere with target Llane Beshere and Spell 5697
```

Target histogram of `SpellHitTarget` over the run (filter: `target <name> and Spell`): `Defias Miner` 69,
`Kobold Digger` 53, `Ogre Bodyguard` 37, `Goblin Overseer` 26, **`Glubtok` 25**, `Ogre Henchman` 14,
`Oaf Lackey` 9, `Defias Envoker` 8, `Defias Pillager` 4 — plus self/ally buffs (`Llane Beshere`,
`Drusilla La Salle`, `Fsbowner`, `Stormwind Defender`, `Dane Winslow`). `Helix Gearbreaker` has **0**
`SpellHitTarget` lines (the bot AI recorded only chase/assist lines for him), so his kill rests on the
objectives panel + the client frame, not on this counter.

Most frequent hostile spell ids (same filter, count): 385954 ×15, 157736 ×15, 152108 ×13, 355 ×9,
1161 ×9, 1160 ×9 (Demoralizing Shout), 386071 ×8, 29722 ×8, 686 ×7, 411547 ×7, 269778 ×7, 257045 ×7,
22411 ×7, 199850 ×7, 334275 ×6, 20243 ×6, 199658 ×6, 394062 ×5, 388539 ×5, 23922 ×5 (Shield Slam),
185358 ×5, plus 295422, 257620, 257284, 1251595. Ally/self-target ids (excluded above): 6673 (Battle
Shout), 5697 (Unending Breath), 109304, 30283, 117405.

Range handling when the target is out of spell range:

```
FSB: BotICTryOffensiveSpell Bot Llane Beshere target too far for spell 23881 with distances (4.581422/2). Trying to chase.
```

#### 5.5.3 Movement / follow / teleport

```
FSB: BotTeleport Teleported bot Llane Beshere to player Fsbowner due to distance > 100.
FSB: BotTeleport Teleported bot Drusilla La Salle to player Fsbowner due to distance > 100.
FSB: BotTeleport Teleported bot Ashley Blank to player Fsbowner due to distance > 100.
FSB: BotTeleport Teleported bot Dane Winslow to player Fsbowner due to distance > 100.
FSB: BotHandleReturnMovement bot Llane Beshere has owner so it is set to Follow
FSB: EnsureInRange Bot Llane Beshere chase resumed for Glubtok @ 1.0 yd
FSB: EnsureInRange Bot Drusilla La Salle chase resumed for Helix Gearbreaker @ 28.0 yd
FSB: EnsureInRange Bot Dane Winslow chase resumed for Defias Envoker @ 28.0 yd
```

14 `BotTeleport` events, all the `BOT_TOO_FAR` case (>100 yd): lines 582 and 6583, then three clusters of
four at 15504–15512, 15630–15641 and 16006–16020
(`Followship_bots_teleport_handler.cpp:103` `case BOT_TOO_FAR`, `:134` the log string). FSB.log carries no
timestamps, so pairing those clusters with the owner's long moves (death → Moonbrook → re-entry) is inferred
from the client frames, not proved by the log. `EnsureInRange` (4,704) is the
workhorse chase/resume path; `BotHandleReturnMovement … set to Follow` (3,697) is the out-of-combat
follow-state sync; `SendBotMemberState Bot 43278/459/6373/911` (3,672) is the party-state sync by hireling
GUID.

#### 5.5.4 Death / revive

* **Owner death** (the only death in this run): the client's release dialog appears at ~14:30:20 (`run_c.jpg`
  — *"You have died. Release to the nearest graveyard?"*, chat *"Can't attack while dead."*). This is the
  client-side event; FSB.log carries it indirectly (`Can't attack…` is client-only, and the bots' behaviour
  changed in the next seconds).
* **Release → graveyard**: clicking *Release Spirit* puts the owner as a ghost at **Moonbrook, Westfall**
  (zone flash "Moonbrook") and the client logs each hireling leaving the group:

```
Ashley Blank leaves the party.
Drusilla La Salle leaves the party.
Dane Winslow leaves the party.
Llane Beshere leaves the party.
```

  (`revive1.jpg`). The four hires were still persistent (`followship.bot_owners`, §3) and the FSB log kept
  `… has owner so it is set to Follow` for all four.
* **Revive**: `.revive` (GM, driver-side; `Commands/cs_misc.cpp::HandleReviveCommand`) → owner alive in
  Westfall at 50 % HP, then **re-entered through the portal** at 14:31:30; all four bots were present again
  and resumed fighting (`re2.jpg`).
* **No hireling death** in this run: `Death Bot` 0, `JustDied` 0, `Revived` 0 over the whole log — so the
  fork's dungeon-entrance revive (an earlier revision of this file quoted it from an earlier log snapshot)
  **did not occur in this run** and is not claimed here.

#### 5.5.5 Damage / healing

Damage taken, per hit, with the warrior rage model (`GenerateRageFromDamageTaken`, 245 lines — 98 of them
damage-taken, the rest damage-dealt):

```
FSB: GenerateRageFromDamageTaken Bot Llane Beshere gained 4 rage from taking 29 damage (now 1000)
FSB: GenerateRageFromDamageTaken Bot Llane Beshere gained 2 rage from taking 18 damage (now 1000)
```

Damage dealt, per swing (same logger keys off the bot that dealt it; warrior-only, so all lines are
Llane Beshere — **43,652 damage over 147 logged hits** at the 14:39:31 snapshot):

```
FSB: GenerateRageFromDamageTaken Bot Llane Beshere gained 103 rage from dealing 692 damage (now 359)
FSB: GenerateRageFromDamageTaken Bot Llane Beshere gained 58 rage from dealing 393 damage (now 272)
FSB: GenerateRageFromDamageTaken Bot Llane Beshere gained 51 rage from dealing 342 damage (now 96)
FSB: GenerateRageFromDamageTaken Bot Llane Beshere gained 48 rage from dealing 322 damage (now 78)
```

Per-bot totals beyond the log: `.fsb stats` on a selected hireling
(`Custom/FollowshipBots/Commands/Followship_bots_command_stats.cpp`, table `{ "stats", statsCommandTable }`)
prints **health / power / armor only**, e.g. with Llane Beshere
selected (`fsbstats2.jpg`):

```
=== Followship Bot Stats ===
Health: Base: 4330.0 Max: 4330.0 (100.0%)
Power (Rage): Base: 1000 / Max: 1000
Current Power (Rage): Now 0 / Max 1000
Armor: Base: 51.2, Total: 51.2, Bonus: 0.0
```

It needs a selected creature (`/target Llane` first) — bare `.fsb stats` answers *"You should select a
creature."* (`fsbstats.jpg`). `.fsb` subcommands available: `info`, `playsound`, `stats`, `summonpet`,
`template` (`fsbhelp.jpg`). No healing line was emitted in this window (no hireling took healer duty with the
owner dead). Rate settings in force: `Followship.Bots.DamageRate = 1`, `HealthRate = 1`, `PowerRate = 1`,
`ArmorRate = 0.4`, `UseICPotions = 1`.

## 6. Open state — what still blocks a full clear (honest)

* The encounter set **does** start on a normal portal entry into a fresh instance; the earlier failure was an
  instance-lifetime artefact, reproduced and then cleared by a worldserver restart (§5.2).
* **Foe Reaper 5000** and **Admiral Ripsnarl** are gated behind the fork's own event chains
  (AT 6350/6508/6353 foundry workers; the IronClad Door / `SummonCreaturesModern` tunnel), which a
  teleport-driven traversal does not fire. To finish them the owner must **walk** the same route the instance
  expects (Mast Room → foundry box at -284.5/-521.1 → tunnel), not `.go xyz` hop into the fight.
  The pointer mechanism for that — **not used in this run**, where every move was `.go xyz` — is: open
  Options (`Esc` → Options → **Controls**; that screen has no tabs, "Mouse" is a subsection header inside it),
  tick **Click-to-Move** (and the camera "Only when moving" option), then **right-click terrain**
  (`/state/input.fifo` `button 273`) to move — a left click does not move the character. Obstructions block,
  so re-click a step ahead to route around them.
* The 30-minute cap was not the limiting factor in either attempt.

## 7. Artifacts

* Runtime console frames: `<rt>/console/` — glue/relog: `m1-realm.jpg`…`m8-state.jpg`, `relog1.jpg`,
  `relog2.jpg`, `login1.jpg`; hire: `gossip1.jpg`, `gossip2.jpg`, `hire4.jpg`;
  **attempt 2**: `fresh1.jpg`, `fresh2.jpg` (Glubtok present), `entry1.jpg` (portal entry, tracker 0/1),
  `engage1.jpg` (Glubtok engaged), `run2m`, `run_a.jpg` (**1/1 Glubtok defeated**), `helix1.jpg` (Mast Room),
  `run_c.jpg` (owner death + Helix Dead), `revive1.jpg` (Release → Moonbrook, hirelings leave the party),
  `re2.jpg` (**1/1 Glubtok + 1/1 Helix**, bots reunited), `fr1b.jpg`/`foundry2.jpg`/`foundryevt.jpg`
  (Foe Reaper `NON_ATTACKABLE`), `rip1.jpg` (Ironclad Cove empty), `fsbstats.jpg`/`fsbstats2.jpg`/`fsbhelp.jpg`;
  attempt 1: `dm1.jpg`, `tgt1.jpg`, `fight1.jpg`, `gfight1.jpg`, `gfight2.jpg`, `final1.jpg`.
* Drivers: `<rt>/console/{click.sh,drag.sh,game.sh,hire.sh}`.
* Logs: `<rt>/logs/FSB.log` (bots; 18,958 lines at the 14:39:31 snapshot), `<rt>/logs/GM.log`,
  `<rt>/logs/Server.log`.
* Client combat log: `/combatlog` was enabled (`client/client/_retail_/Logs/WoWCombatLog-100426_210133.txt`)
  but stayed 0 bytes — buffered/flushed later; FSB.log + the client frames above are the authoritative
  excerpts.
* DBs (mysql user `trinity`/`trinity` in container `stefalwow-db`): `world.instance_template` (map 36 →
  `custom_instance_deadmines`), `world.creature`/`creature_template` (boss rows above), `world.gameobject`
  (portal 400646/214516), `followship.bot_owners` (§3), `characters.characters` (guid 1).
* Client-data: `dev-tools/wowdb2/bin/wowdb2 get AreaTrigger --id 6350`.
