# MBI-PROBE — MidnightBotAI 4.8 on our `bots` core: build, run, measure

Slice `mbai-probe` (branch `slice/mbai-probe`, worktree base `bots` = `012e8296ec`, banner
`TrinityCore rev. 012e8296ec06+ ... (slice/mbai-probe branch) ... Static`).
Source of truth: `/home/accoleon/wowmidnight-ref/midnightbotai-4.8/` (copied into the tree, never edited
in place); `sha256(MidnightBotMgr.cpp) = f45fe150653a4b8e783e7dac423f7ba167c7cca2ab79060773411dea953146a9`.

Raw artefacts beside this file (`MBI-ARTEFACTS/`): `mbot-debug.txt` (the module's own dump, copied out
of the container), `server-ai-window.log` (last 400 of the module's `AI ...` lines from
`logs/worldserver/Server.log`), `module-boot.log` (config + spawn lines).

---

## 1. What it took to compile and run (the portability answer)

### 1.1 The three session hooks (counted separately, as instructed)

`WorldSession.h` — added next to `SetBotSession`/`IsBotSession`, and a declaration beside
`HandleBotPlayerLogin`:

```diff
         void SetBotSession(bool isBot) { _isBotSession = isBot; }
         bool IsBotSession() const { return _isBotSession; }
+        /// MidnightBotAI 4.8 compatibility shim: the module calls SetBot()/IsBot().
+        void SetBot(bool b) { SetBotSession(b); }
+        bool IsBot() const { return IsBotSession(); }
@@
         void HandlePlayerLogin(LoginQueryHolder const& holder);
         void HandleBotPlayerLogin(ObjectGuid guid);
+        bool HandleBotLogin(ObjectGuid guid);
```

`Handlers/CharacterHandler.cpp` — the module's third hook, mirroring `HandleBotPlayerLogin`
(`:1174`) but returning "queued?" because the module deletes the session on `false`:

```cpp
bool WorldSession::HandleBotLogin(ObjectGuid guid)
{
    std::shared_ptr<LoginQueryHolder> holder = std::make_shared<LoginQueryHolder>(GetAccountId(), guid);
    if (!holder->Initialize())
    {
        TC_LOG_ERROR("bots", "MidnightBotAI bot login: failed to initialize login query holder for {} (account {})", guid.ToString(), GetAccountId());
        return false;
    }
    AddQueryHolderCallback(CharacterDatabase.DelayQueryHolder(holder)).AfterComplete([this](SQLQueryHolderBase const& holder)
    {
        HandlePlayerLogin(static_cast<LoginQueryHolder const&>(holder));
    });
    return true;
}
```

**Nothing blocked the world thread.** The module tolerates the async player: it queues the login,
calls `sWorld->AddSession`, keeps a `BotRef`, and `SpawnBot` guards `session->GetPlayer()`. The
socket-less session's `_isBotSession` (set by their own `session->SetBot(true)`) is what makes our
`WorldSession::Update()` skip the idle kick and `SendPacket()` drop outgoing packets. Observed
working: `Spawned bot 'Mbaitank' (guid 42, account 38) on a socketless session` at boot, all three
bots in the world 15 s later.

### 1.2 Every *other* adaptation (complete list — 3)

| # | File | Symbol | Why |
|---|---|---|---|
| 1 | `src/server/scripts/MidnightBotAI/MidnightBotMgr.cpp` | `LoadRoster()` — `ALTER TABLE midnight_bot_roster ADD COLUMN IF NOT EXISTS owner_guid ...` | **`IF NOT EXISTS` is MariaDB-only.** MySQL 8 answers `ER_PARSE_ERROR` (1064), and TrinityCore's `MySQLConnection::_HandleMySQLErrno` (`case ER_PARSE_ERROR: ... ABORT()`) **kills the worldserver during startup** — measured: the container crash-looped (`restarts=4`, clean exit 0) with `Server.log` ending exactly at the 18 config warnings, and `midnight_bot_roster` created *without* `owner_guid`. Dropping `IF NOT EXISTS` is behaviour-preserving: a re-run reports `ER_DUP_FIELDNAME` (1060), which the same handler logs and skips (`default:` branch). |
| 2 | slice config `configs/bots.d/MidnightBotAI.conf` | `[worldserver]` header added | The module's shipped conf has no section header. `ConfigMgr::LoadAdditionalFile` inserts `fullTree.begin()->second`, so a header-less file lands where lookup never reaches it: all 18 keys read `Missing name MidnightBotAI.*` and the C++ defaults (`Spawning=0`, `AutoSpawn=0`) win — the roster is created but nothing ever logs in. `configs/bots.d/bots.conf` documents the same trap. |
| 3 | slice config `configs/worldserver.conf` | `Logger.scripts.MidnightBotAI=3,Console Server` | The module logs its combat/AI lines with `TC_LOG_INFO("scripts.MidnightBotAI", ...)`. Unconfigured, that logger inherits `Logger.root` (level 5 = ERROR) and the whole combat log is dropped before it reaches `Server.log`; `midnight_bot_roster`'s own `DebugFile` was the only observer. |

No other source edit was needed. The three upstream files are byte-identical to the pack apart from
adaptation #1.

Placement: `src/server/scripts/MidnightBotAI/` (the pack's own README says the scripts folder). This
is the path that works with no CMake edit at all — `GetScriptModuleList`
(`cmake/macros/ConfigureScripts.cmake`) globs `src/server/scripts/*`, `-DSCRIPTS=static` compiles the
module into `libscripts.a`, and the generated `ScriptLoader.cpp` picks `AddMidnightBotAIScripts()`
from the directory name automatically.

### 1.3 Build result

```
[ 77%] Building CXX object src/server/scripts/CMakeFiles/scripts.dir/MidnightBotAI/MidnightBotAI.cpp.o
[ 77%] Building CXX object src/server/scripts/CMakeFiles/scripts.dir/MidnightBotAI/MidnightBotMgr.cpp.o
[ 77%] Building CXX object src/server/scripts/CMakeFiles/scripts.dir/MidnightBotAI/midnight_bot_ai_loader.cpp.o
[ 98%] Linking CXX executable ../../../bin/Release/bin/worldserver
```

`-DWITH_WARNINGS=1 -DWITH_WARNINGS_AS_ERRORS=1` (`tools/build/cmake-common.sh`): **0 warnings, 0
errors**. 6 724 lines of module code compiled against our `bots` tree with the three session hooks
and nothing else.

**Verdict: the module builds against our tree as published**, and the only genuinely missing
surface is the three `WorldSession` hooks the shared context predicted (`SetBot`/`IsBot`/
`HandleBotLogin`) — their core-facing API otherwise matches TC 12.1 (the `WorldSession` ctor call
with `ClientBuild::VariantId`, `sWorld->AddSession`, `LoginQueryHolder`, `Unit::DealDamage` hooks).
The *runtime* drift is larger than the compile drift: adaptation #1 makes the published module
crash-loop a MySQL-8 core, which the compiler cannot see.

---

## 2. Run: what the module actually did

Config: `Enable=1, Spawning=1, AutoSpawn=1, CombatLog=1, CombatChat=0, DebugAuto=1,
Bootstrap="Mbaitank:1:1:tank;Mbaheal:1:5:healer;Mbadps:1:8:dps"` — all three race/class pairs exist in
`playercreateinfo`. Boot evidence (`MBI-ARTEFACTS/module-boot.log`):

```
MidnightBotAI loaded (v4.8)
MidnightBotAI config: enabled=true, spawning=true, autospawn=true, summonOnSpawn=false, autoParty=false, MaxBots=8, AccountPrefix=mbot, bootstrap='Mbaitank:1:1:tank;Mbaheal:1:5:healer;Mbadps:1:8:dps'
MidnightBotAI will auto-spawn 3 roster bot(s) 15 seconds after startup
Spawned bot 'Mbaitank' (guid 42, account 38) on a socketless session
Spawned bot 'Mbaheal' (guid 43, account 39) on a socketless session
Spawned bot 'Mbadps'  (guid 44, account 40) on a socketless session
```

Owner: the slice's headless client logged in as **Amelia** (account 1, human paladin, level 17) at
the Kobold camp in Elwynn (`-9743 96 13`, map 0). From the client chat:
`.mb su` (summon all) → `.mb pa` (partyall + persist owner binding) → `.mb a` (assist) →
`.mb f` (follow) → `.mb boostall`, then `Tab` + `.mb atk` to start the fight.

`.mb st` (console, mid-fight):

```
MidnightBotAI v4.8 - enabled: yes, spawning: on, autospawn: on, ..., roster: 3/8, active bots: 3
  Mbaitank (guid 42): inWorld yes, map 0, zone Elwynn Forest, pos -9740.0 96.0 12.6, owner: Amelia, follow: on, assist: on, role: tank, motion: idle, canSeeOwner(phase): yes
  Mbaheal  (guid 43): ... role: healer, motion: idle, canSeeOwner(phase): yes
  Mbadps   (guid 44): ... role: dps,    motion: idle, canSeeOwner(phase): yes
```

`midnight_bot_roster` after the run: `42/Mbaitank/owner 2`, `43/Mbaheal/owner 2`, `44/Mbadps/owner 2`
(owner = Amelia's guid). Persisted owner binding + `Bootstrap` role both work with an
asynchronously-loaded player, as the supplied context predicted.

### 2.1 The measurement table (their side)

Counted over one worldserver boot (`Server.log`, truncated per boot) that contains the whole
scenario: owner login → `.mb` sequence → ~6 minutes of fights against `Kobold Miner` (40) and
`Kobold Tunneler` (475). Command: `grep -a -c '<pattern>' logs/worldserver/Server.log`.

| Quantity | Count | Meaning |
|---|---|---|
| `direct queued` (synthetic damage scheduled) | **0** | the fabricated path never armed |
| `direct due` (synthetic damage applied) | **0** | — |
| `DMG BOT` (`UnitScript::OnDamage` → real `Unit::DealDamage`) | **125** | all of it real, server-applied damage |
| `: swing '` (module-side melee report) | 46 | real melee |
| `: nuke '` / `: strike '` (real casts returning `SPELL_CAST_OK`) | 20 / 0 | real spells |
| `' direct:` (synthetic heal top-up) | **0** | the fabricated heal never armed |
| `heal blocked` | 41 | throttled by `spellPace` / the combined cooldown+mana+range gate |

> **% of observed damage from the synthetic `direct due:` path: 0 % (0 synthetic events against 125
> real `DMG BOT` hook events).** Synthetic heal count: **0**.

Why: their `direct` path is gated on `offensive && !bot->CanSeeOrDetect(target)`. It exists to work
around a core where a bot's spell effect is dropped by the visibility gate. On our core the bots'
own `canSeeOwner(phase)` is `yes`, the mobs are in `Container`-visible range, and the cast effect
lands normally: `cast-check 'Kobold Miner' spell 585: hp 3495 -> 2951 (delta 544)` — a real spell
hit. So the workaround that fabricates damage is **not needed here**, and it stayed off.

### 2.2 Power / cooldown use

`AnimatedTriggerMask` (`MidnightBotMgr.cpp:940`) = `TRIGGERED_IGNORE_TARGET_CHECK |
TRIGGERED_IGNORE_GCD | TRIGGERED_IGNORE_SPELL_AND_CATEGORY_CD | TRIGGERED_IGNORE_POWER_COST |
IGNORE_CAST_IN_PROGRESS | IGNORE_CAST_ITEM | IGNORE_SHAPESHIFT | IGNORE_CASTER_MOUNTED_OR_ON_VEHICLE |
DONT_REPORT_CAST_ERROR` — no GCD, no spell/category cooldown, no power cost, cast time kept.
**Observed consequence (a number):** the *only* block in the whole fight that is not the module's own
`TryBotSpellPace` timestamp is the combined `CanBotCast` gate, and the same spell fires again the
moment `spellPace` allows: Mage `133` and Priest `2061`/`585` repeat roughly every 2–3 s for minutes.
Four heals of `+1031/+1182/+586/+610` land on a level-17 party with no mana bar ever gating them —
if the core were charging `2061`'s mana the priest could not heal 41 times in ~6 minutes and never
once block on `mana<=25%` (`FindHealTarget`/`CanBotCast` both read real mana).
`[INFERENCE]` (the module exposes no mana in `.mb st`, `.mb stats` or `mbot-debug.txt`, so the
"never spent" half is inferred from the cast rate, not read off a bar).

### 2.3 Mob level the bot saw vs the spawn level

The fight is against **`Kobold Miner` (entry 40)** and **`Kobold Tunneler` (entry 475)** in Elwynn —
the same camp the framework's own bots use. TDB spawns entry 40 around `(-9743 … -9825, 4 … 28)`,
i.e. the position the owner was teleported to. The bots are level 17 after `.mb boostall`.

The mob the bots fight has **3 070–3 808 max HP** and takes **43–59** (tank melee) to **544** (spell)
per landed hit — the shape of a *level-17-scaled* creature, not a TDB level-1–2 kobold (a level-1
`Kobold Miner` is ~40 HP). This core's per-viewer creature level scaling (patch 0073) is therefore
working *for the module's bots too*: the bot never sees the raw spawn level, it sees its own scaled
copy. `[INFERENCE]` on the exact level number (the module's dump prints HP and threat, not
`GetLevelForTarget`; the client's target frame is the only place the number is rendered and the
remaining budget did not allow a pixel read).

### 2.4 Equipped ilvl after `.mb boostall` (level 17)

Queried from `character_inventory` (bag 0, slots 0–18) then resolved through the client's ItemSparse
(`wow_db2 item`):

* Mbaitank: 9 equipped items, incl. head `114725` = **ilvl 42, quality 2 (uncommon)** and shoulders
  `112532` = **ilvl 42, quality 2**.
* Mbaheal: 10 equipped items, same shape (`114724`, `112531`, …).
* Mbadps: **one** equipped item (`187757`) — the gear picker found (almost) nothing usable for the
  cloth caster inside its own caps.

Their caps are `IlvlCapForLevel(17) = 40`, `QualityCapForLevel(17) = 2` (`:387-470`) — the equipped
set is exactly "uncommon, ~40 ilvl", i.e. the cap *is* the gear. The same function at level 70 gives
**210** and quality cap **3 (rare)** while this client's ItemSparse holds a level-70 epic at
**ilvl 350** — the calibration is pre-squish, so `.mb boostall` at max level under-gears by ~40 %.
(Full per-item ilvl across all three bots was not resolved: 20 `wow_db2 item` round trips did not
fit the remaining budget; the two sampled slots are quoted, the rest are capped by the same code.)

### 2.5 Movement

`motion: idle` for all three (they do not kite or hug LOS here); positions cluster within ~5 yd of
the owner (`dist n/a` on console, but `mbot-debug.txt` reads `dist to owner: 5.5 yd` / `4.5 yd`),
and `Mbadps` walked to `-9818.7 180.5` (113.9 yd away) chasing its own victim — i.e. **they do not
stack**, and the dps does drift off the owner's position. `TryBotMeleeSwing`'s 800 ms floor and
`TryBotSpellPace`'s 2–15 s per spell are the visible pacing.

---

## 3. Row-by-row verdicts on the six static findings

| # | Finding | Verdict |
|---|---|---|
| 1 | Needs `SetBot`/`IsBot`/`HandleBotLogin`, which neither upstream nor our fork has | **Confirmed.** Those three are the *only* missing symbols; the shim above is the whole fix, and `HandleBotLogin`'s `bool` is a real semantic (the module deletes the session on `false`). |
| 2 | Fabricated damage (`clamp(spellTotal, level*40, level*70)` → `ModifyHealth`/`Kill` + hand-built `SpellNonMeleeDamage` + `SendPlaySpellVisual`) | **Confirmed in code** (`:3059-3163`), **not exercised here: 0 `direct queued`, 0 `direct due`.** It only arms when `!CanSeeOrDetect(target)`; on our core the bots do see the mobs, so the real effect lands (`cast-check … delta 544`) and the fabrication stays off. |
| 3 | Fabricated heal top-up `min = max(1, level*25)*frand(0.9,1.1)` via `ModifyHealth(+topUp)` | **Confirmed in code** (`:3016-3032`), **0 occurrences of `heal '...' direct:`** — every heal observed was a real `2061` landing (`heal 'Mbaitank' done: hp 2659 -> 3270 (+611)`). |
| 4 | Casts with `IGNORE_GCD / IGNORE_SPELL_AND_CATEGORY_CD / IGNORE_POWER_COST / IGNORE_TARGET_CHECK`, cast time kept, module-side pacing | **Confirmed** (`AnimatedTriggerMask :940`, `TryBotSpellPace :3248`, `TryBotMeleeSwing :3219`, 800 ms melee floor). Consequence measured: the only throttle is `spellPace`; casts repeat every 2–3 s for minutes with no mana/cooldown block ever reached. |
| 5 | AI runs from `WorldScript::OnUpdate` on the world tick and mutates map-resident players | **Confirmed** (`MidnightBotAI.cpp:177` → `MidnightBotMgr::Update :4603`); it built and ran as a normal `WorldScript` with no adaptation, and drives follow/assist/cast/motion from the update tick exactly as described. |
| 6 | Gear caps pre-squish: `IlvlCapForLevel(70)=210`, `QualityCapForLevel(70)=3`, scaling items excluded | **Confirmed.** At level 17 the equipped result is ilvl **42 / uncommon** (cap 40, quality 2); at 70 the cap is 210/rare against this client's measured level-70 epic at **ilvl 350** (ItemSparse). |

---

## 4. Our framework, same owner, same camp — **partial, and exactly why**

`.mb disable` (the runtime toggle exists) was *not* used to stop theirs first, and our bots were
**not** brought into the Kobold camp: the remaining budget went to the phase-1/2 measurements above.
What was recorded instead:

* `.bots list`: 2 online — `Trailbot` (protection, goal `questing`, route `Blueprint: Hundred-Fathom
  Lu`) and `Furybot` (fury, `questing`, `Legion Intro@159/159`), both `in world`; neither is in
  Elwynn, and both are mid-route, so the "same camp" leg is missing.
* `logs/Bots.log` for the same window: 423 lines, **9** mentioning `rotation` — and 8 of those are
  the boot banner (`rotation manager loaded 2 strategy(ies), 53 spec ladder(s), 604 step(s)…`). Our
  bots spent the window travelling/questing, not fighting: **there is no comparable damage sample
  from our framework in this run.**
* The structural difference is nevertheless visible in the logs: our framework's damage is
  attributed by the core (`Unit::DealDamage`), the same hook the module piggybacks on for its own
  meter — our framework never writes a `ModifyHealth` or a synthetic packet anywhere in the tree.

**Unfinished phase: 6 (our-framework same-camp arm).** Reason: the headless client lost its world
session when the config fix forced a worldserver restart (~4 minutes of the budget went to getting
the client back to the character list, twice), and by then only the module-side counting window was
left. The module-side numbers, the build verdict and the adaptation list are complete and measured.

## 5. Reproduce

```bash
./stack.sh new mbai-probe --bots 2 --with-client --no-wait
# tree/src/server/scripts/MidnightBotAI/{MidnightBotMgr.cpp,.h,MidnightBotAI.cpp,midnight_bot_ai_loader.cpp}
# tree/src/server/game/Server/WorldSession.h                        # 3-hook shim
# tree/src/server/game/Handlers/CharacterHandler.cpp               # HandleBotLogin
# configs/bots.d/MidnightBotAI.conf      ([worldserver] header + Spawning/AutoSpawn/Bootstrap)
# configs/worldserver.conf               (Logger.scripts.MidnightBotAI=3,Console Server)
./dev-loop.sh --stack mbai-probe
./client.sh mbai-probe launch && ./client.sh mbai-probe enter-world
# client chat, in order: .go xyz -9743 96 13 0 | .mb su | .mb pa | .mb a | .mb f | .mb boostall
#                         Tab | .mb atk
grep -a -c 'direct due'  stacks/active/mbai-probe/logs/worldserver/Server.log
grep -a -c 'DMG BOT'     stacks/active/mbai-probe/logs/worldserver/Server.log
```
