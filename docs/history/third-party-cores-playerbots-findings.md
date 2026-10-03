# mod-playerbots (under azerothcore-wotlk) — reference findings

Reference clone for **bot resurrection policy**, mined 2026-09-30 for roadmap **item 247** (bots
never raise a dead groupmate). The checkout is
`third-party-cores/azerothcore-wotlk/modules/mod-playerbots/` — the AzerothCore playerbots module.
Paths below are relative to that directory. Nothing was copied; no file of ours was edited.

**Evidence convention.** Every pointer and quoted fragment is read from the clone; anything that is
judgement rather than a read fact is marked `[INFERENCE]`. Line numbers are as of this checkout.

This module is the closest sibling to our framework that we have: it is a *player* bot module on a
client-less design, so its answers about "the client never sends the packet" transfer directly.

---

## 1. The accept — the module fabricates the client packet

`src/Ai/Base/Actions/AcceptResurrectAction.cpp:11-27`, verbatim:

```cpp
bool AcceptResurrectAction::Execute(Event event)
{
    if (bot->IsAlive())
        return false;
    ...
    ObjectGuid guid;
    p >> guid;

    WorldPacket packet(CMSG_RESURRECT_RESPONSE, 8 + 1);
    packet << guid;
    packet << uint8(1);                                        // accept
    bot->GetSession()->HandleResurrectResponseOpcode(packet);  // queue the packet to get around race condition
    return true;
}
```

So the module's answer to "a bot never receives `SMSG_RESURRECT_REQUEST`" is to **synthesize the
response** and call the core's own handler. The `guid` comes from the event that triggered the
action, i.e. the request was learned from the AI side, not from the wire.

* `[INFERENCE]` This is the same trick as our `BotMgr::AcknowledgeTeleport` (drive the core's own
  handler instead of reimplementing its work), and it is the variant that keeps
  `HandleResurrectResponse`'s guards (alive check, `IsResurrectRequestedBy(packet.Resurrecter)`)
  without mirroring them by hand.
* Voidspark does the other variant — a direct `Player::ResurrectUsingRequestData()` with the guards
  mirrored (`voidspark-findings.md` §10). Both complete the request; ours must complete *its own*,
  since the resurrect request is addressed to a specific player.

## 2. Corpse targeting — the predicates and the priority

`src/Ai/Base/Value/PartyMemberToResurrect.cpp`:

```cpp
    return player && !player->isResurrectRequested() && player->getDeathState() == DeathState::Corpse &&
           !IsTargetOfResurrectSpell(...);            // ~:35
```

* `!isResurrectRequested()` — one pending request at a time (the core refuses a second; see
  `SpellEffects.cpp`'s `if (target->IsResurrectRequested()) return;`).
* `DeathState::Corpse` — a *corpse*, not merely "not alive" (a ghost that has already released is a
  different problem, and that distinction is what our own `Bot.CorpseRecovery` wait is about).
* `IsTargetOfResurrectSpell` (`~:10-20`) walks the candidate caster's spell and matches
  `SPELL_EFFECT_RESURRECT`, `SPELL_EFFECT_RESURRECT_NEW` (and `_SELF_RESURRECT` in the same
  predicate family) — i.e. **the effect ids, not a hand list**. That is the discovery method item 247
  uses for "which spells are resurrection spells".
* `src/Ai/Base/Value/PartyMemberValue.cpp` adds the distance/map/line-of-sight filter and the
  selection **order: master → healers → tanks → others**, plus `IsTargetOfSpellCast` to suppress a
  *second* caster aiming at the same corpse (it matches the corpse-target guid, not only the unit).

## 3. The out-of-combat / battle-res split is by **state**, not by a spell attribute

`src/Ai/Base/Trigger/HealthTriggers.h:155-167`:

```cpp
class PartyMemberDeadTrigger : public Trigger
    PartyMemberDeadTrigger(PlayerbotAI* botAI) : Trigger(botAI, "resurrect", 1 * 1000) {}

class CombatPartyMemberDeadTrigger : public Trigger
    CombatPartyMemberDeadTrigger(PlayerbotAI* ai) : Trigger(ai, "combat party member to resurrect", 1) {}
```

Two triggers, one for each state, feeding two actions
(`src/Ai/Base/Actions/GenericSpellActions.h`: `ResurrectPartyMemberAction`, target
`"party member to resurrect"`, prerequisite `"reach party member to resurrect"`). The only in-combat
wiring in the module is the druid's (`src/Ai/Class/Druid/Strategy/GenericDruidStrategy.cpp`:
`"combat party member dead"` → `NextAction("rebirth", 29.0f)`, with `CastRebirthAction` in
`DruidActions.cpp` adding a spell-distance check) — so of the three battle-res families, only rebirth
is wired, and only for the druid.

## 4. The dead bot's own ordering, and the release policy

* `src/Ai/Base/Strategy/DeadStrategy.cpp` orders the dead state: auto-release / find corpse / revive
  from corpse (relevance − 1) / **accept resurrect (relevance)** / repop / can-self-resurrect
  (relevance + 2).
* `src/Ai/Base/Actions/ReleaseSpiritAction.cpp`: the release itself is another fabricated packet
  (`CMSG_REPOP_REQUEST` → `HandleRepopRequestOpcode`), and `AutoReleaseSpiritAction::ShouldAutoRelease`
  **refuses to release when the (real-player) master or leader is in the same dungeon/raid map** —
  i.e. a grouped dungeon bot deliberately does not run to the spirit healer; it waits to be rezzed.
  This is the instance-specific policy the user's feature is about, and it is the one thing our
  `Bot.CorpseRecovery.GroupRezWaitMs` approximates with a *healer-in-range* rule instead of a
  *real-player-master* rule.
* `src/Ai/Base/Actions/ReviveFromCorpseAction.cpp`: the corpse-run/reclaim path
  (`CMSG_RECLAIM_CORPSE`), which refuses to resurrect at the body while a dead non-bot leader's corpse
  is near, and falls back to the spirit healer with `ResurrectPlayer(0.5f)`.

## 5. What is **not** there (checked, and it corrects a natural assumption)

There is **no** per-encounter or per-fight battle-res allowance anywhere in the module. The only
encounter-level suppression is one boss-specific multiplier —
`src/Ai/Raid/SSC/SSCMultipliers.cpp` zeroes `ResurrectPartyMemberAction` while Leotheras'
mind-control is up, matched by `dynamic_cast` on the action class. So the "one battle res per
encounter" limit that retail enforces through the spell's own charges/cooldown is **the game's**, not
a bot-framework rule.

`[INFERENCE]` Therefore item 247 should not build a bespoke cap: cast when a corpse needs it and the
spell is ready, and let the spell's cooldown/charges limit it. A hand-rolled per-fight counter would
be a second, divergent source of truth — and the module that has thought hardest about this did not
build one.

## 6. The sibling system: stefalwow's FollowshipBots (contrast)

`third-party-cores/stefalwow`'s bot system is **creature-based**, not player-based, and it never
touches the resurrect-request protocol: it reacts to the resurrection spell *landing* on the corpse
and calls `setDeathState(ALIVE)` / `ResurrectPlayer()` directly. It does not need an accept, because
its "bots" are creatures that never received a request in the first place.

* Worth taking: a **per-healer FIFO resurrect queue** (so two healers do not both cast at one corpse
  and a corpse is not lost) — pairs with the `IsTargetOfSpellCast` suppression above.
* **Not** worth taking: the direct `setDeathState`/`ResurrectPlayer` bypass. For a *player* bot that
  is exactly the kind of shortcut that leaves the core's own bookkeeping (ghost flag, request state,
  corpse bones) inconsistent; it is why our design goes request → accept.

## 7. The two cores with nothing

* `RoleplayCore`: no bot system at all.
* `azerothcore-wotlk` core tree (outside the module): only stock TrinityCore/AzerothCore handlers —
  no bot-side resurrection logic, as expected.

---

## What item 247 takes from this

1. The accept exists in two equivalent shapes (synthesized packet into the core handler, or a direct
   `ResurrectUsingRequestData()` with the guards mirrored); a bot completing **its own** request is
   four lines either way.
2. The corpse selector: pending request, `DeathState::Corpse`, not already the target of a res cast,
   distance/map filter, and the master → healers → tanks → others priority.
3. Out-of-combat vs in-combat is a *state* split (two triggers), not a spell flag.
4. **No bespoke battle-res cap** — the spell's own cooldown/charges is the limiter.
5. The instance-specific release policy (`ShouldAutoRelease` yielding to a real-player master) is the
   reference for what our corpse-recovery wait is trying to be.
