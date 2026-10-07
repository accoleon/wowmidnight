# Item 218 — the wipe trigger (decision w1), 2026-10-06

Item 218's cascade (patches 0210-0214) is delivered; its row named exactly one residual, **decision
w1 — "the trigger's core definition"**. This records the decision and the change it implies.

## Why the trigger was open

`BotDungeonMgr::UpdateWipe` (`trinitycore/src/server/game/Bots/BotDungeonMgr.cpp:1761-1810`) opened the
latch on the **live count of members dead on the map at one tick** crossing
`Bot.Dungeon.WipeDeaths` (3, scaled to `max(3, members/2)` above five members; `members >= 3`). That is
the reference's rule ("3 dead at once").

In the shipped config the dead do not stay down — `Bot.CorpseRecovery.Enabled = 1` and `.InDungeons = 1`
(`configs/bots.d/bots.conf:1089,1106`), a 4 s recovery (`BotAI.cpp:96 BOT_CORPSE_RECOVERY_DELAY_MS =
4000`), plus dungeon revive-at-entrance (`Death.DungeonReviveAtEntrance`, patch 0214). The A/B that
validated the cascade only ever produced a wipe with the in-dungeon revive **off**
(`docs/history/framework-log.md:7889`: *"With the in-dungeon revive off a real wipe forms and the
cascade fires end to end (latch 3/5 dead …)"*). So the simultaneous count is dispersed as fast as it
forms, the latch stays shut in the shipped configuration, and the item's motivating symptom — 26-30
deaths in a single run, deaths 2-7 at the same two coordinates — is not caught.

## The decision (user, 2026-10-06, verbatim)

> trigger: Windowed death rate
> recovery: Raise to 600 (as the comment argues)

## What it means

**Trigger.** The latch opens when `Bot.Dungeon.WipeDeaths` members have **died within a rolling
`Bot.Dungeon.WipeWindowSeconds` window** (new key, default 30 s), corpses still down or not. The
existing simultaneous `DeadOnMap` count is kept and OR'd with it, so a genuine pile-up still fires at
once; the threshold scaling (`max(3, members/2)` above five) and the `members >= 3` guard stay.
`WipeWindowSeconds = 0` measures no window and leaves the count alone (the pre-w1 behaviour).

**Recovery bound.** `Bot.Dungeon.WipeRecoverySeconds` 90 → 600, matching its own comment: a measured
Stockade wipe took 135 s to re-form, so at 90 every real wipe *ended* the run instead of regrouping
(`configs/bots.d/bots.conf:1704-1724`). `Bot.Dungeon.WipeMaxRecoveries = 2` still ends a run after its
third wipe, and R8's out-of-time bound still ends a party that can never re-form.

## Split of the change

- **Root repo (this session):** `configs/bots.d/bots.conf` — the new key + doc block, `WipeRecoverySeconds`
  90 → 600, the `WipeDeaths` latch sentence amended.
- **Slice:** `BotDungeonMgr.{h,cpp}` — record each death's timestamp on the run's book, prune to the
  window, OR the windowed count into the trigger; `BOT_DUNGEON_WIPE_RECOVERY_SECONDS` 90 → 600 and the
  new `BOT_DUNGEON_WIPE_WINDOW_SECONDS = 30`. Acceptance is a live run **with the shipped revive-on
  config** that produces `wipe detection` and a completed regroup (the pre-change binary produced no
  wipe in that config).
