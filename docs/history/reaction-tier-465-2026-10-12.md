# Item 465: do our urgent reactions stall while the bot is busy? (mod-playerbots #2800 study)

Read-only code study, 2026-10-12. Paths under `trinitycore/src/server/game/Bots/` are shortened to `Bots/`.
Upstream = `third-party-cores/azerothcore-wotlk/modules/mod-playerbots` commit `7fa0623c`.
Nothing here was run; every claim is from code.

## 1. Upstream mechanism (what #2800 fixes)

- The AI sleeps because an action sets `nextAICheckDelay` via `botAI->SetNextCheckDelay(delay)`;
  `DrinkAction`/`EatAction` (`NonCombatActions.cpp`) did this for the whole drink time. While it is
  non-zero, `PlayerbotAI::UpdateAI` skips every trigger, including chat commands, potions, avoid-AoE.
- The commit adds `ReactionEngine` (`Bot/Engine/ReactionEngine.cpp`), a second `Engine` in
  `engines[BOT_STATE_REACTION]`, run from `PlayerbotAI::UpdateAI` BEFORE the sleep check
  (`UpdateAIReaction`). It has its own trigger pass, its own `aiReactionUpdateDelay` (`reactDelay`,
  x10 when `minimal`), and its own ongoing/incoming reaction with a duration.
- Actions now call `SetDuration()` instead of `SetNextCheckDelay`; `SetActionDuration` routes a reaction's
  duration to the reaction engine, a normal action's to `nextAICheckDelay`.
- A reaction may set `ShouldInterruptCast()` -> `bot->InterruptNonMeleeSpells(true)` and
  `ShouldInterruptMovement()` -> `bot->StopMoving()` (`PlayerbotAI::UpdateAIReaction`).
- Reactions actually shipped in this commit: `ChatCommandHandlerStrategy` (command handling, via
  `botAI->HandleCommands()` inside `FindReaction`) and `ReactionStrategy` with one trigger,
  `combat start` -> `wake on combat start` (edge-triggered on "attackers", clears the main AI delay).
  Potions and avoid-AoE are only addable through the `reactStrategies` config; they are not built in.
- Also: `UpdateAI` resets the delay on a combat-state change unless casting, and `DrinkAction`'s
  threshold dropped 100 -> 85 mana.

## 2. Our tick model

- Per-tick, no global sleep. `Unit::AIUpdateTick` (`Entities/Unit/Unit.cpp:10345`) calls
  `BotAI::UpdateAI(diff)` (`Bots/BotAI.cpp:313`) every `Player::Update` on the map thread. There is no
  `nextAICheckDelay` equivalent: grep of `Bots/` for drink/potion/healthstone/food/bandage finds none.
  `BotMgr::Update` (`BotMgr.cpp:215`) runs on the world thread and only drives pool/LFG/dungeon
  bookkeeping (`BotAI.cpp:401-403`, `BotMgr.cpp:302-320`); it adds no reaction latency.
- Early returns in `UpdateAI`: not in world (315); dead -> `HandleCorpseRecovery` returns (348-352);
  `Archaeology` goal (463-467); `Questing`/instance branch (469-497); not alive (500); `goal != Leveling` (506).
  None of these is a timer. The only timers are per-feature throttles: repair 15 s (359), rotation 200 ms.
- Rotation: `BotRotationMgr::UpdateBot` is called at `BotAI.cpp:439` (outside instance, before goals) and
  `:497` (in-instance, after party/dungeon layers). Inside it: `Bot.Rotation.Enabled` gate, then
  `TryHealSwap` (the single cast-time exception), then **`if (bot->HasUnitState(UNIT_STATE_CASTING)) return;`
  at `BotRotationMgr.cpp:5803`**, then the 200 ms throttle (`ROTATION_INTERVAL_MS`, :69, applied ~:5836).
  Note `TryResurrectPartyMember` (:5788 area) has its own casting guard (:4754).
- Avoid-AoE (instance combat): `UpdateInstanceParty` (`BotAI.cpp:755`) calls `UpdateCombatHazardAvoidance()`
  FIRST (:777); it is defined at :1961 with gates only on config, alive and in-world. It has no casting or
  channeling check, issues `MovePoint` at :2085 (only if the destination changed, :2075-2082), and returns
  true to consume the tick. It does not call `InterruptNonMeleeSpells`; the cast is cancelled only by
  the core's movement-interrupts-cast rule (core behaviour, not verified in this study).
- Avoid-AoE (quest route): `BotQuestMgr::AvoidHazards` (`BotQuestMgr.cpp:9835`) is reached at :4069 AFTER
  `if (bot->HasUnitState(UNIT_STATE_CASTING)) return;` at :4065. Deliberate (comment :4057-4064: the
  hearthstone / quest-item channels must not be broken by walking).
- Other `UNIT_STATE_CASTING` gates in `BotAI.cpp`: :637 and :653 (`UpdateSpacing` de-stack: a casting
  bot, or a casting neighbour, is not shoved); :1743 (open-world quest assist will not retarget a bot
  mid-cast). Neither gates a reaction.

## 3. Reaction x busy-state table ("stalls?" = the reaction is delayed until the busy state ends)

| reaction | casting | channeling | drinking | moving / travel goal | dead |
|---|---|---|---|---|---|
| avoid-AoE, instance combat (`BotAI.cpp:777`, :1961) | no: ungated, runs first in the instance tick; the move cancels cast-time spells via the core | no, same (a channel that survives movement is not interrupted by us) | n/a, no drinking | no: runs first, consumes the tick | no tick of its own: `UpdateAI` returns at :348 (corpse recovery owns it) |
| avoid-AoE, questing route (`BotQuestMgr.cpp:4065`, :4069) | YES, by design: waits out the cast (hearthstone <= 10 s, quest-item channels) | YES, same | n/a | no: step runs `AvoidHazards` before moving | no (:348) |
| interrupt / kick (`BotRotationMgr.cpp:5803`, :5622-5640) | YES: the whole rotation returns while `UNIT_STATE_CASTING`, so no kick fires from a casting bot (a kick while casting is also a core cast-in-progress refusal for most bots; not verified here) | YES, same (channels set the same state) | n/a | no: 200 ms throttle only (:69); in-instance it runs :497 after the party layer, so a hazard escape tick can delay the kick one tick | no |
| potion / healthstone / defensive item | does not exist (no code, no gate) | does not exist | does not exist | does not exist | does not exist |
| defensive spell (rotation ladder row) | YES as the kick: same :5803 return | YES | n/a | no | no |
| chat command | not applicable: no bot chat-command channel. `.bot` commands (`Bots/BotCommands.cpp`) are GM command-script handlers executed on the command thread, not via the AI tick | same | same | same | same |
| heal swap (item 232) | the one exception: `TryHealSwap` (:4262) runs ahead of the casting return and cancels the cast (`Bot.Heal.SwapEnabled`, default off) | same | n/a | n/a | n/a |

The class of defect #2800 fixes (a long self-imposed AI sleep that blocks everything) does not exist in
our model: nothing sets a multi-second AI delay, there is no drink/eat action, and `UpdateAI` runs every
tick. The only "busy" states that gate behaviour are real unit casts/channels, each deliberately.

## 4. Verdict

**A reaction tier is unnecessary.** Reasons: (a) no global sleep timer, so there is nothing for a
second engine to bypass; (b) the instance avoid-AoE path already runs ahead of everything in the
tick and ignores casting; (c) there are no drink/food/potion actions to put a bot to sleep (framework
bots are deliberately consumable-free, `BotQuestMgr.cpp:438`, :8084); (d) the casting gates that remain
(rotation :5803, quest route :4065) are intentional and a second engine would have to override them
with a cast-interrupt policy, which is a rule decision, not a tier. A tier would add a per-bot trigger
pass per tick for no stall it removes, against the "cheap by default" bar upstream itself sets.

Smaller gaps, candidate follow-up items (each independent, none needs a tier):

1. Quest-route hazard avoidance waits for a cast/channel to finish (`BotQuestMgr.cpp:4065` before :4069):
   a bot channelling a 5-10 s quest item next to a ground hazard stands in it. Candidate: let a
   lethal-class hazard (`BotHazard::Worst`) pre-empt the cast with `InterruptNonMeleeSpells(false)`,
   behind a config key; needs a retry policy so the hearthstone is not cancelled by an unrelated fire.
2. A bot mid-cast cannot kick (`BotRotationMgr.cpp:5803` precedes the interrupt scheduler,
   :5622-5640, `InterruptWindowMs` :361): a caster-class bot with a kick that is also hard-casting
   misses the window. Measure first (are kicks missed because of casting?) before designing; the
   `TryHealSwap` block (:4262) is the template for a "ahead of the casting return" exception.
3. Instance avoid-AoE does not cancel a cast explicitly (`BotAI.cpp:2085` only `MovePoint`): relying on
   core movement-interrupt means a channel/spell that tolerates movement keeps casting inside the
   hazard. Check the interrupt flags on the actual encounter spells before acting.
4. Instance rotation call is after the party layer (`BotAI.cpp:497` vs :777): a hazard-escape tick
   still reaches the rotation (separate call), but note the ordering if a defensive row is ever added.
5. Separate idea, not a tier: the absence of potions/healthstones/drink means no emergency self-heal
   or mana recovery between pulls outside the class ladder (`BotQuestMgr.cpp:438` states it is by
   design). Whether to add consumable behaviour is a product decision for the user.
