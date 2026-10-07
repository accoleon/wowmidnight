# Item 352 — the interrupt timing/pacing band (2026-10-06)

The round that made a bot wait for a cast to progress before kicking it. Item 344's digest (answer 7)
had split the family's *pacing* out of its *argument read* and minted it as 352; this round delivered the
part our engine can actually carry, and filed the rest.

## The decisions, verbatim

Two questions were put to the user as a decision digest (chip headers `352 · …`), after the code was
read; answers recorded immediately. One round, three questions:

| # | question (chip) | answer |
|---|---|---|
| 1 | `352 · rank schedule` | **Band + jitter now; rank schedule as its own item** |
| 2 | `352 · band placement` | **The shared `IsCastingInterruptible` (all consumers)** |
| 3 | `352 · knob surface` | **Constants, family values** |

1. **rank** — the family applies its rank windows (`rank 1 → 800 ms`, `rank >= 2 → 550 ms`,
   `off-rotation 0xFF → 450 ms`, `rank 0 → the jitter cap`) only when `s_->pve_order.active && !bg`.
   Our engine has **no** rank source: `grep pve_order|interrupt_rank` over `trinitycore/src` is empty,
   and no party coordinator or `BotDungeonMgr` field assigns one. Shipping the rank branch now would be
   dead code, so it is minted as **item 355** with its evidence.
2. **placement** — the band goes in the shared `IsCastingInterruptible`, so `interruptible`/`kick`
   action targets, the `kick_target` pvp healer scan, and `cc_target` (`FindCcTarget`) all pace. (The
   alternative — kick paths only — was declined for the item's own wording, "a band in
   `IsCastingInterruptible`".)
3. **knob** — the numbers are `constexpr` in `BotRotationMgr.cpp`, matching the family which hardcodes
   them and the item which names no knob; no `Bot.Interrupt.*` keys.

## The family's own band (the source)

`third-party-cores/Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch:149251-149341`,
`BotSnapshotView::interruptible_caster()`:

```cpp
constexpr int64_t kMinRemainingMs = 350;                                   // skip a cast about to finish
const uint32 cap_jitter = 1200u + (uint32(s_->guid.GetCounter()) * 2654435761u) % 800u;  // human pacing
...
u.cast_remaining.count() >= kMinRemainingMs && u.cast_remaining.count() <= kMaxRemainingMs
```

The family's *second* jitter (`enemy_healer_to_interrupt`, `1300 + ((guid ^ 0xA5A5) * 2246822519) % 900`)
was deliberately **not** ported: the answer chose one jitter for every consumer.

## The change

`slice/i352pace` @ `9e87c122f6` (base `bots` `66fe0b98f0`), one source file `+23`, plus
`docs/evidence/352-interrupt-pacing/EVIDENCE.md` in the branch:

* `src/server/game/Bots/BotRotationMgr.cpp` — the anonymous-namespace constants
  `BOT_INTERRUPT_MIN_REMAINING_MS = 350`, `BOT_INTERRUPT_MAX_REMAINING_MS = 1200`,
  `BOT_INTERRUPT_JITTER_SPAN_MS = 800`; and in `IsCastingInterruptible`, once per call,
  `maxRemainingMs = 1200 + (guid_counter * 2654435761) % 800`, with the existing
  `CHANNELING/PREPARING + CanBeInterrupted` match now followed by
  `if (remaining < 350 || remaining > maxRemainingMs) continue;`.

Engine-only: no DSL/gate row, no SQL migration, no config key, no `dslcheck --check-engine` vocabulary
change.

## The proof — a base-vs-patched A/B, client-free

Same slice, one rebuild (file-diff arm shape). Encounter both arms: three `voidspark` warriors
(Trailbot guid 6, Furybot guid 7, Levelbot guid 9) at the Dustbelcher camp
(`-7140.7, -2414.9, 240.6`, map 0) against a `Dustbelcher Shaman` (entry 2718) whose `Lightning Bolt`
(9532) is 3000 ms. `Bot.Rotation.Debug = 1` names the pick; `Logger.bots`/`Logger.spells` at Debug
(TrinityCore level 2) log every cast start (`Spell::prepare: spell id 9532 source 2718 caster 2718 …`)
and every rotation pick.

`remaining` at the decision (≡ latency = 3000 − remaining):

| arm | remaining values (ms) |
|---|---|
| B (base) | 3000, 3000, 2990, 2970, 2960, 2790, 2598, 2549, 2180, 1681, 1543, 1470, 1362, 1269, 759 |
| P (band) | Trailbot 1360…436 (cap **1366**); Levelbot 1391…938 (cap **1449**) |

Base kicks as early as **0–40 ms** into the cast; the banded engine **never** decides before
**1609 ms**. Trailbot's max remaining (1362) sits under its cap (1366); Levelbot's decision at
remaining **1391** is *above* Trailbot's cap, so one shared cap cannot produce both — the per-guid
jitter is measured, not asserted. Boot (both arms):
`91 DSL ladder(s) of 1769 rule(s) and 0 refused`; 0 `Missing name`; 0 `ladder refused`.

## Landing

One tooling-free framework commit (`9e87c122f6`) → `integration.integrate slice/i352pace` replayed it
onto `bots` (`66fe0b98f0 → 1a2caa701c`, bundle re-exported `ad27e15`) → `promotion.promote` rebuilt the
image and re-stood the live stack; live `worldserver --version` = `1a2caa701cb1`, live boot
`91 DSL ladder(s) of 1769 rule(s) and 0 refused`.

## Residuals (recorded, not defects)

* **Item 355** — the PvE interrupt-rank schedule (needs a rank source our engine does not have).
* The band's **floor was not behaviourally exercised** (the lowest remaining observed was 436 ms > 350),
  and `cc_target` was **not staged** (no warrior ladder carries it in the window) — both stated in the
  slice's evidence; the predicate is shared and load-clean for all consumers.
* The A/B used a temporary `interrupt-band probe` log line in **both** arms (a 1-second-coarse log
  timestamp cannot resolve 30 ms from 1650 ms); it is absent from the committed source (the commit's
  `cpp` diff is exactly the constants + cap + band check + comment).
