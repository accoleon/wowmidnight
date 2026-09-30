# Voidspark — the APL rotation family (roadmap items 2, 207, 221)

This file answers one question asked of the mine, verbatim: *"Are you sure its only rotation are for
protection warrior? Is it not generic? There might have been an issue in the porting process."*

**Short answer: yes, it is generic, and the port is the narrow part.** Voidspark ships a hand-written
APL for **every specialization of every playable class** — 39 per-spec files plus 13 per-class
baselines, **1 245 rules** across 52 rule tables — selected per bot by `(class, spec)` through a
registry with a class-default fallback. Our port carried **one** of those 52 tables (warrior
Protection, 31 source rules → our 24 rows). The demo's tank is a **Monk** (given context from item
221, not measured here), and we have no Brewmaster ladder at all.

**Read this before drawing the obvious inference: the mine is generic; the narrow part is our port.**
Voidspark's rotation layer is not a Protection-Warrior feature — it covers all 39 specs. The one
`Apl_Warrior_Protection.cpp` file is the single table the port happened to take, chosen because item
221 was scoped to the *tank* rules (the peel chain, out-of-melee, the panic block), not because the
mine only has that one.

**What that means for the port (design intent, per the user).** `NativeStrategy` and
`VoidsparkStrategy` were always meant to be **per class and spec**: the `strategy` key on
`bot_rotation` / `bot_rotation_condition` (plus the generic `bot_strategy` policy row) *is* the
intended shape for a family like this, and `native` already carries **52 spec ids / 575 steps** under
exactly that design (recorded in
`local_sql_fixes/cpp/patches/0249-docs-evidence-item-221-A-B-native-vs-voidspark-Storm.patch:290-291`).
So this is **not** a schema gap and not a naming problem. The finding is that `voidspark`'s *content*
is one spec of the ~53 the mine ships, and the work is **populating the `voidspark` strategy per class
and spec** as designed. Two properties make that incremental by construction: `ResolveLadder` falls
back to the config-default strategy's ladder for a spec the strategy does not cover —
*"a strategy that covers only some specs … never empties a bot's rotation"*
(`BotRotationMgr.h:277-279`; the branch is `BotRotationMgr.cpp:1039-1043`) — and adding a spec means
writing rows for it under `strategy='voidspark'`, no shape change.

**Evidence convention.** Every claim below is read from the extracted patch
`third-party-cores/Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`
(290 779 lines / 572 files / 11.7 MB). Where a citation names one of *our* patch files
(`local_sql_fixes/cpp/patches/…`), that is the numbering retired on 2026-09-30 — the framework now ships
as `local_sql_fixes/cpp/bots.bundle` and `local_sql_fixes/cpp/patch-map.tsv` maps each number to its
subject and its current commit. Line numbers in `patch N` form are **patch file** lines, which
I read by range only: `grep` over this file stops at ~4 MB and the `Combat/Apl` hunks all sit past
line 200 000, so a grep-only sweep reads nothing. I built a file→line index first
(`grep -a -n '^diff --git'`, 572 entries) and read every range with Python/`sed`. Where a file is new
in the patch, its diff hunk is `@@ -0,0 +1,N @@`, so file line = patch line − (hunk header line).
Rule counts are counted from the `kRules[]` arrays of the **added** (`+`) lines only. Judgements
about our side are marked `[INFERENCE]`. Section §7 lists everything I did not measure.

---

## 1. Inventory — the family, class by class

`src/modules/PlayerbotV2/Combat/Apl/` holds **57 files** (this matches the count in
`voidspark-findings.md` §2): 52 rule tables, 1 aggregator, 1 macro header and 3 shared helper
headers.

* **`Apl_Baseline.cpp`** (patch 200662–200701, 34 lines) is *not* a rule table. Its own header:
  *"Per-class rule sets live in the sibling Apl_Baseline_&lt;Class&gt;.cpp files; this file is now just
  the aggregator that wires the 13 per-class registration calls into a single entry point"*
  (patch 200668–200674). `RegisterApl_Baseline()` calls the 13 `RegisterApl_Baseline_<Class>()`
  functions (patch 200684–200699).
* **`Apl_Baseline_Common.h`** (patch 200702–200914, 207 lines) holds the shared helpers
  (`HasLiveTarget`, `AlwaysInCombat`, `DoAutoAttack`) and the **8 rule macros** the per-class
  baselines use — `BASELINE_SPELL_RULE`, `_INTERRUPT_RULE`, `_SELF_RULE`, `_DEFENSIVE_RULE`,
  `_DEBUFF_RULE`, `_SELFBUFF_RULE`, `_AOE_RULE`, `_EXECUTE_RULE` (patch 200770–200896). Each macro
  expands a `Should##NAME` / `Do##NAME` pair (example, patch 200780–200790):

  ```cpp
  #define BASELINE_SPELL_RULE(NAME, SPELL)                                  \
      bool Should##NAME(ApPredicateContext const& ctx)                      \
      {                                                                     \
          if (!::Playerbot::Combat::baseline_common::HasLiveTarget(ctx))    \
              return false;                                                 \
          return ctx.bot.is_ready(SPELL);                                   \
      }                                                                     \
      void Do##NAME(ApPredicateContext const& ctx, BotIntentEmitter& e)     \
      {                                                                     \
          e.cast(SPELL, ctx.bot.victim());                                  \
      }
  ```
* **A `Apl_Baseline_<Class>.cpp` per class** — what a baseline is *for*, in the file's own words
  (patch 203372, `Apl_Baseline_Warrior.cpp`): *"baseline rotation for class CLASS_WARRIOR (spec=0)"*,
  and in `Apl_Baseline.cpp` (patch 200668–200670): *"(spec=0) for L1-9 pre-spec characters and bots
  with corrupt / missing ChrSpecialization"*. Each registers with **spec 0** —
  `RegisterRotation(CLASS_WARRIOR, 0, ApRotation{baseline_warrior_kRules});` (patch 203532), and the
  same `, 0,` in all 13 (e.g. patch 201018 DH, 201224 DK, 202335 Mage, 202508 Monk, 203178 Shaman).
  The warrior baseline's table (patch 203500–203526) is the class's *real* low-level kit at its real
  unlock levels: Charge, Shield Block (L6 comment), Taunt (L8), Whirlwind (L9), Battle Shout,
  Hamstring, Execute ≤20 %, Victory Rush.
* **A `Apl_<Class>_<Spec>.cpp` per specialization** — 39 files, enumerated below with the spec id
  each one registers (read from its `RegisterRotation(CLASS_…, SPEC_…, …)` call).

### 1.1 The 39 per-spec APLs (measured rule counts)

| Class | Spec (id) | Rules | Class | Spec (id) | Rules |
|---|---|---|---|---|---|
| DeathKnight | Blood 250 | 25 | Monk | Brewmaster **268** | 29 |
| DeathKnight | Frost 251 | 27 | Monk | Windwalker 269 | 20 |
| DeathKnight | Unholy 252 | 28 | Monk | Mistweaver 270 | 34 |
| DemonHunter | Havoc 577 | 24 | Paladin | Holy 65 | 33 |
| DemonHunter | Vengeance 581 | 24 | Paladin | Protection 66 | 27 |
| Druid | Balance 102 | 30 | Paladin | Retribution 70 | 26 |
| Druid | Feral 103 | 33 | Priest | Discipline 256 | 35 |
| Druid | Guardian 104 | 24 | Priest | Holy 257 | 37 |
| Druid | Restoration 105 | 27 | Priest | Shadow 258 | 29 |
| Evoker | Devastation 1467 | 28 | Rogue | Assassination 259 | 30 |
| Evoker | Preservation 1468 | 30 | Rogue | Outlaw 260 | 27 |
| Evoker | Augmentation 1473 | 26 | Rogue | Subtlety 261 | 32 |
| Hunter | BeastMastery 253 | 24 | Shaman | Elemental 262 | 31 |
| Hunter | Marksmanship 254 | 29 | Shaman | Enhancement 263 | 30 |
| Hunter | Survival 255 | 33 | Shaman | Restoration 264 | 32 |
| Mage | Arcane 62 | 23 | Warlock | Affliction 265 | 24 |
| Mage | Fire 63 | 20 | Warlock | Demonology 266 | 24 |
| Mage | Frost 64 | 23 | Warlock | Destruction 267 | 22 |
| Warrior | Arms 71 | 28 | Warrior | Fury 72 | 27 |
| Warrior | Protection 73 | 31 | | | |

**Totals measured:** 39 per-spec files = **1 086 rules**; 13 baselines = **159 rules**;
**52 rule tables = 1 245 rules**. Per-spec minimum 20 (Monk Windwalker, Mage Fire), maximum 37
(Priest Holy), median 28. The whole family is 24 768 diff lines / ~1 050 KB of text.
`Apl_Baseline.cpp` / `Apl_Baseline_Common.h` / `ApCrowdControl.h` / `ApDispelHelpers.h` /
`ApHealHelpers.h` carry no `kRules` table.

**Why it matters for us.** Our `bot_rotation` table is keyed `(strategy, spec_id, step_index)` and
`bot_strategy` is per strategy, so a Voidspark APL ported to our schema lands **inside the existing
`voidspark` strategy, spec by spec**, without touching the compiled `native` ladder — which is the
design the tables were built for (the design-intent note at the top of this file). Nothing in our
schema blocks a family-scale port; the blocker is authoring volume and predicate vocabulary (§4.1, §6).

---

## 2. The rule shape — a `Should`/`Do` pair in a static array

Every APL is the same object. `ApRotation.h` (patch 200366–200397):

```cpp
using ApPredicate = bool (*)(ApPredicateContext const&);
using ApAction    = void (*)(ApPredicateContext const&, BotIntentEmitter&);

struct ApRule
{
    ApPredicate predicate;
    ApAction    action;
    char const* name;
};
```
and the table itself is a file-static array, `ApRule const kRules[] = { { ShouldX, DoX, "name" }, … }`
(table at `Apl_Mage_Frost.cpp` patch 213335–213371; `Apl_Monk_Brewmaster.cpp` patch 213912–213942;
`Apl_Shaman_Restoration.cpp` patch 222255–222288; `Apl_Warrior_Protection.cpp` patch 225374–225419).

The context handed to a predicate (patch 200350–200364) is
`{ BotSnapshotView const& bot; GroupSnapshotView const& group; bool aoe_preference; ApPvpContext pvp; }`
— plus, in `ApRotation.h`'s own comment (patch 200320–200343), a PvP block with
`in_battleground`, `in_arena`, `bg_role`, `friendly_flag_carrier`, `enemy_flag_carrier`,
`under_player_attack`. The action writes into a `BotIntentEmitter`, and its **emitter verbs** across
the family are exactly four: `cast` (1 125 uses), `cast_at` (64), `start_attack` (25),
`pet_cast` (11).

### 2.1 The snapshot API the predicates read (measured frequency across the 54 `Apl_*` files)

| `ctx.bot.…` | uses | | `ctx.bot.…` | uses |
|---|---|---|---|---|
| `knows_spell` | 1182 | | `attackers_count` | 53 |
| `is_ready` | 1002 | | `is_moving` | 36 |
| `victim` | 532 | | `has_pet` | 33 |
| `in_combat` | 320 | | `self_dispellable` | 33 |
| `hp_pct` | 264 | | `untaunted_enemy` | 26 |
| `raw` (snapshot struct) | 238 | | `current_target` | 25 |
| `has_aura` | 222 | | `attackers` | 25 |
| `enemies_within` | 183 | | `nearby_enemies` | 25 |
| `victim_info` | 122 | | `can_cast_while_moving` | 20 |
| `find_aura` | 97 | | `enemy_without_my_aura` | 19 |
| `kick_target` | 91 | | `position` | 18 |
| `map_id` | 73 | | `has_mechanic` | 16 |
| `interruptible_caster` | 64 | | `is_alive` | 15 |
| `power` | 63 | | `power_pct` | 14 |

plus `ctx.group.…`: `tank` 44, `lowest_hp_on_map` 25, `dead_member` 22, `members` 19,
`dispel_candidate` 17, `dead_member_priority` 16, `lowest_mana_caster` 16, `heal_assignment` 7,
`group_has_mechanic` 3. `aura_stacks(spell_id, on = ObjectGuid::Empty)` is the count predicate
(`BotSnapshotView.h`, patch 149850 — the old doc's `BotSnapshotView.h:186` reference checks out).

### 2.2 A tank, a healer and a dps, read in full

**`Apl_Monk_Brewmaster.cpp`** (patch 213382–213952, 565 lines, **29 rules**). Stagger-based tank:
`InHeavyOrModStagger` = `has_aura(124273) || has_aura(124274)` (patch 213518–213521); `ShouldPurifyingBrew`
clears on Heavy stagger always, Moderate only below 75 % HP (patch 213671–213681); the survival ladder
is Fortifying Brew → Celestial Brew → Purifying → Black Ox Brew → Zen Meditation → Diffuse Magic →
Dampen Harm → Vivify → Expel Harm (table patch 213913–213921); threat/interrupt/CC (`Provoke`,
`Spear Hand Strike`, `Paralysis`, `Ring of Peace`, `Leg Sweep`); then offensive CDs, then
Keg Smash → Breath of Fire → AoE → Blackout Kick → Rising Sun Kick → Tiger Palm filler.
It registers `SPEC_MONK_BREWMASTER = 268` (patch 213948).

**`Apl_Shaman_Restoration.cpp`** (patch 221689–222298, 604 lines, **32 rules**). The healer shape is a
**band ladder over group membership**, not a per-spell smart heal: `WoundedFriendCount(ctx, pct)` counts
members below a threshold and `GroupTopped` is `WoundedFriendCount(ctx, 92) == 0` (patch 221804–221826);
`LowestFriendOrSelf` picks self or the group's `heal_assignment` (patch 221792–221802). Then the gates
are pure counts: Healing Surge at ≤50 %, Riptide <95 % (aura-refresh ≤3 s), Healing Wave filler,
Healing Rain 3+ at 85 %, Chain Heal 2+ at 75 %, Ascendance/Healing Tide 3+ at 60 %, Spirit Link 2+ at
30 %, plus dispel (`DispelTargetWithPriority`), Earth Shield on the tank, totems, and
DPS fillers gated on `GroupTopped` (table patch 222255–222288). Registers `SPEC_SHAMAN_RESTORATION = 264`.

**`Apl_Mage_Frost.cpp`** (patch 212871–213381, 505 lines, **23 rules**). Caster dps with proc spenders:
Flurry only on Brain Freeze (`has_aura(190446)`, patch 213175–213183), Glacial Spike on
`aura_stacks(205473) >= 5` (patch 213186–213193), Ice Lance on Fingers of Frost / Winter's Chill on the
victim / a moving fallback (patch 213197–213216), Frostbolt filler that refuses to hard-cast while
moving (patch 213258–213265). Registers `SPEC_MAGE_FROST = 64`.

**Why it matters for us.** Three archetypes, one encoding. The *content* is same-generation spell ids
and the *gates* are a small, enumerable vocabulary — which is what makes a converter plausible (§6) —
but the predicate bodies are ordinary C++ with multi-branch `if` ladders (e.g. `ShouldShieldWall`
patch 224957–224991 has four distinct exit conditions), so mappability is per-rule, not per-file.

---

## 3. Keying — `ApRegistry`

`ApRegistry.h` (patch 200233–200236) states the contract: *"Returns the rotation for the given
class+spec, or nullptr if none registered. `spec` is the ChrSpecialization DB2 id (uint32) — matches
BotSnapshot::spec."*

`ApRegistry.cpp` encodes the key as one 32-bit int (patch 200058–200060):

```cpp
// Encode (class, spec) into a single key. Class fits in 8 bits, spec in
// the remaining 24 — covers all current and projected ChrSpecialization ids.
constexpr uint32 SpecKey(uint8 cls, uint32 spec) { return (uint32(cls) << 24) | (spec & 0xFFFFFFu); }
```
into a static `std::unordered_map<uint32, ApRotation> g_rotations` (patch 200063). Lookup is exact,
then a **class-default fallback** (patch 200097–200108):

```cpp
ApRotation const* GetRotation(uint8 cls, uint32 spec)
{
    auto it = g_rotations.find(SpecKey(cls, spec));
    if (it != g_rotations.end()) return &it->second;
    // Fall back to the class's default spec for unspecced bots.
    if (uint32 def = DefaultSpecForClass(cls); def != 0 && def != spec)
    { … }
    return nullptr;
}
```
`DefaultSpecForClass` (patch 200076–200095) is a per-class leveling-DPS table — Warrior 71 Arms,
Paladin 70 Ret, Hunter 253 BM, Rogue 259 Assassination, Priest 258 Shadow, DK 252 Unholy, Shaman 263
Enhancement, Mage 64 Frost, Warlock 265 Affliction, Monk 269 Windwalker, Druid 102 Balance,
DH 577 Havoc, Evoker 1467 Devastation — with the reason in its comment (patch 200072–200075): *"low-level
(<10) or freshly created characters often have spec=0 (PrimarySpecialization unset). Without a
fallback those bots would fall through GetRotation() and skip their entire APL — no spell casts, just
auto-attacks."*

So the resolution order is: **(class, spec) exact → the class's default spec → nothing**. Baselines
are registered under `(class, 0)` (patch 203532 and the other twelve), which is why they serve exactly
the bots whose spec reads 0. `RegisterAllRotations()` (patch 200167–200213) calls `RegisterApl_Baseline()`
first, then all 39 per-spec registrations; `ListRotations()` (patch 200110–200121) exposes
`{cls, spec, rule_count}` for diagnostics.

**Why it matters for us.** This is our `bot_rotation_spec` + synthetic-baseline design with a
different key layout: we resolve a spec through `bot_rotation_spec` (class → default spec) and compile
the levels 1–9 baseline under `100000 + class` (`tools/rotation-compiler/README.md`), whereas
Voidspark registers the baseline at `(class, 0)`. Same failure mode, same fix; our engine already logs
it (`BotRotationMgr::UpdateBot` diagnostics 2/3 — *"no rotation spec"* / *"spec has no steps"*).

---

## 4. The engine — one generic evaluator, and how it compares to ours

`ApRotation::tick` (patch 200266–200292) is the whole runtime:

```cpp
for (auto const& rule : rules_)
{
    if (rule.predicate(ctx))
    {
        const uint32 before = emit.emitted_count();
        rule.action(ctx, emit);
        if (emit.emitted_count() == before)
            continue;
        if (out_rule_name) *out_rule_name = rule.name;
        return true;
    }
}
```
with the reasoning in its own comment (patch 200273–200281): *"a passing predicate is not the same as a
successful action. Many actions' emits are silently dropped (cast emit-lockout, move dedup) — the old
code returned true regardless, so ONE un-emittable high-priority rule consumed the whole rotation tick
and every lower-priority rule … starved"*. A rule therefore needs **at runtime**: a `Should` predicate
over the snapshot views, and a `Do` that emits at least one intent. `rule_count()` (patch 200393)
is the only introspection.

**Our engine is the same shape, reached independently.** `BotRotationMgr::UpdateBot` walks the ladder in
`step_index` order and, per step, checks `HasSpell` / `MinLevel` / the condition columns, resolves the
target, then at the cast site (BotRotationMgr.cpp ~2440):

```cpp
SpellCastResult const result = bot->CastSpell(static_cast<WorldObject*>(target), step.SpellId);
if (result == SPELL_CAST_OK) { …; return; }
// … falls through to the next step
```
i.e. a step that *passes its gates but fails to cast* does **not** consume the tick — the same
"emission feedback" property Voidspark added after its audit B02. Our condition columns are read from
the DB; every gate is a column of `bot_rotation_condition` (`trinitycore/src/server/game/Bots/BotRotationMgr.h`
`struct BotRotationCondition`) evaluated against the step's resolved `gateTarget` — `TargetAura*` is read
off the resolved target (BotRotationMgr.cpp ~2320–2352), the AoE counts use
`AOE_COUNT_RANGE = 10.0f` around the victim-or-target (BotRotationMgr.cpp:56, ~2276–2299).

### 4.1 Already sufficient, versus genuinely missing

The cost driver for a family port is the predicate vocabulary, not the ladder plumbing. Split by
measurement:

**Already sufficient — no schema work, rules only.** Aura presence and absence (`self_aura`,
`target_aura` + `_missing`), **aura stack counts** (`self_aura_stacks`, `target_aura_stacks` — so
Mage Frost's `aura_stacks(205473) >= 5` at patch 213193 and the old doc's Icicles/Maelstrom/Demonic
Core examples are expressible *today*), **aura timer windows** (`self/target_aura_remaining_max_ms`,
e.g. Breath of Fire's `remaining <= 3000` at patch 213822, Earth Shield's `<= 30000` at 222058),
self/target HP windows, `min_power`/`max_power`, `target_casting` on the step's target,
`min/max_targets` (10 yd), `min_range` (out-of-melee), `pile_targets` + `self_hp_max_pile` (the
pre-emptive panic shape), combat state, and the retargeting kinds `PartyMember`/`LowAlly`/`PeelEnemy`
— i.e. most of the healer band ladder and the whole tank peel chain.

**Genuinely missing predicate vocabulary** (each is a rule Voidspark expresses in C++ that our columns
cannot state; the table below names a concrete instance for each):

| APL predicate | example (patch lines) | our layer |
|---|---|---|
| `has_mechanic(fear/sleep/charm/disorient/horror/sapped)` | `ShouldBerserkerRage` 224933–224941; `ShouldTremorTotem` 221903–221920 | **impossible** — no mechanic column (our port's own header says so) |
| `is_moving()` / `can_cast_while_moving(spell)` | Frostbolt 213258–213265; Healing Wave 221177–221183; Ice Floes 213291–213302 | **impossible** — the engine only dismounts |
| `knows_spell(X) == false` as a *requirement* | Victory Rush yields when Impending Victory is known, 225139–225145; Cleanse Spirit only when Purify Spirit is unknown, 221972–221977 | **impossible** — `self_aura_missing` is an aura, not a spell-known test |
| "any enemy casting at me" ≠ the step's target | `interruptible_caster()` 225011–225031; `kick_target(pvp, yds)` 225152–225164 | **narrowed** — `target_casting` reads the step's own target only |
| `BossLikeTargetEngaged` (target/attacker max-HP ≥ 5 000 000) | 224920–224928 (identical helper in Mage/Sha/… files) | **impossible** — no max-HP column |
| four *different* target-count families | `attackers_count()` (225122), `fightable_attackers_count()` (225106), `enemies_within(8/10/20/40)` (225185, 225246, 213103), raw `nearby_enemies` (225053) | **one** 10-yard-of-target count (`MinTargets`/`MaxTargets`), so several gates are re-expressed, not translated |
| group aggregate as a *gate* | `WoundedFriendCount(ctx, pct) >= N` 221804–221820; `group.dead_member` 221880–221885; `group.lowest_mana_caster` 222040–222048; `group.group_has_mechanic` 221916–221919 | **partial** — `target_type = 3/5` *retargets*; a gate on another member that must not move the cast target (Rallying Cry) is inexpressible |
| PvP context changing a threshold | Ice Block ≤40 % under `under_player_attack`, else ≤20 % (212989–212990) | **impossible** — one threshold per row, no PvP flag |
| owner AoE pin | `aoe_preference` 213239, 213855 | **absent** from our gate set |
| pet actions | `e.pet_cast` (11 uses in the family) | the rotation compiler's README states bots do not manage pets; not verified further here |

### 4.2 …and what our rows can express that an APL rule cannot

* **`min_level` per step** — a Voidspark rule fires whenever `knows_spell` holds; there is no per-step
  level column, so a baseline and a spec table share the same fresh-character hazard our compiler
  solves from `SkillLevels`/`SkillLineAbility` (rotation-compiler README, *Level gating*).
* **The policy row** (`bot_strategy`: `threat_ceiling`, `threat_ceiling_aoe`, `wait_for_attack_ms`,
  `hold_tank_swing`, `peel_taunt`, `out_of_melee_ladder`) — Voidspark's equivalent behaviours live in
  its core AI, not in the APL, so an APL port cannot carry them; we carry them as data beside the ladder.
* **Per-bot A/B in one run** — `character_bot_rotation.strategy` overrides the config default per bot,
  which is how item 221's same-binary A/B works. Voidspark has one rotation per (class, spec), no
  per-bot strategy.
* **A DB2-derived ladder** (`native`, compiled from `AssistedCombat*.db2`) — every Voidspark APL is
  hand-written; it has no generator, and its baseline coverage audit is a script
  (`tools/baseline_coverage_audit.py`, named at patch 200677–200678) rather than a compiler.
* **Aura *timer* windows and target-side stacks** as columns (`target_aura_stacks`,
  `self/target_aura_remaining_max_ms`); a Voidspark predicate writes those comparisons in C++
  (e.g. `a->remaining.count() <= 3000`, 213822; `<= 30000`, 222058).
* **`max_targets`** (an upper bound on the same count) — the APL only ever has lower bounds.

---

## 5. Fidelity check — `Apl_Warrior_Protection.cpp` versus our 24 `voidspark` rows

Source: patch 224795–225429 (629 lines, **31 rules**, `SPEC_WARRIOR_PROTECTION = 73` at patch 225425).
Our side: `local_sql_fixes/characters/2026_09_29_90_characters_bot_rotation_strategy.sql` — 24
`bot_rotation` rows (step_index 0–23) and 20 `bot_rotation_condition` rows for `strategy='voidspark'`,
`spec_id=73`.

**Row-by-row:** every one of our 24 rows has a source rule; the source's 24 spell rules map 1:1 except
where noted. Tiers match the source's own header order (patch 224812–224827): anti-CC → panic →
interrupt → magic absorb → threat/peel → mitigation → self-heals → CC → group utility → major CDs →
rotation → auto-attack. Specifically (source rule → our step):

| Source rule (patch) | our step | note |
|---|---|---|
| Berserker Rage 224933 | — | **dropped** (mechanic gate), documented in the SQL header |
| Shield Wall 224957–224991 | 0 @ hp≤35, pile 4/80 | source's ≤20 % floor is subsumed; the "hold a beat if Last Stand is up under a pile" branch (224985–224987) is **not carried** and **not mentioned** in the header |
| Last Stand 224994–225007 | 1 @ hp≤40, pile 4/75 | `has_aura(SHIELD_WALL)` guard carried as `self_aura_missing=871` ✔ |
| Pummel 225152 | 2 | `target_casting` on the victim (narrowing documented) |
| Storm Bolt 225166 | — | **dropped** (talent) |
| Spell Reflection 225011 | 3 | narrower than `interruptible_caster()` (documented) |
| Spell Block 225023 | — | **dropped** (talent) |
| Taunt 225034 | 4 (`target_type=4` PeelEnemy) | faithful to `untaunted_enemy()` |
| Challenging Shout 225047 | 5 @ `min_targets=4` | source counts raw `nearby_enemies`; ours counts hostiles within 10 yd of the target |
| Intervene 225216–225224 | 6 (`target_type=5`, ≤30 %) | faithful |
| Intercept 225065 | 7 @ `min_range=8` | source is `enemies_within(8) == 0` — same intent, opposite measurement |
| Shield Block 225078 | 8 @ rage≥20, `self_aura_missing=132404` | **improved**: source tests `has_aura(2565)`, the cast id; ours tests the real aura 132404 |
| Ignore Pain 225092 | 9 @ rage≥40, <90 %, aura-missing | rage-starved relief branch dropped (documented) |
| Demoralizing Shout 225117 | 10 @ `min_targets=1` | source gates on `attackers_count() >= 1` (units fighting *the bot*), ours on hostiles near the target |
| Impending Victory 225127 (hp≤70) | 11 | see the contradiction below |
| Victory Rush 225139 (hp≤80, **only if IV unknown**) | 12 | see the contradiction below |
| Shockwave 225180 | — | **dropped** (talent) |
| Intimidating Shout 225189 | 13 @ 2 targets, ≤50 % | radius differs (ours 10 yd) |
| Battle Shout 225198 | 14 | `self_aura_missing=6673`, any time — faithful |
| Rallying Cry 225205 | — | **dropped** (needs a group-lowest gate that does not retarget) |
| Avatar 225232 | 15 @ `min_targets=3` | source is `BossLikeTargetEngaged || attackers_count()>=3`; the boss half is stated as uncompiled in the SQL |
| Ravager 225241 | 16 @ `min_targets=2` | boss half likewise |
| Champion's Spear 225256 | — | **dropped** (talent) |
| Shield Charge 225271 | 17 @ `min_range=8` | source `enemies_within(8)==0` |
| Execute 225320 | 18 @ target hp≤20 | faithful |
| Shield Slam 225301 / Thunder Clap 225312 / Revenge 225332 / Devastate 225343 | 19–21, 23 | no condition rows; source gates are `is_ready` only ✔ |
| Heroic Throw 225289 | 22 @ `min_range=6` | source is `enemies_within(5.0f) == 0` — **5 → 6 yards**, unstated |
| Auto-attack 225353 | — | our engine's own attack path |

**Verdict: a faithful subset, with six named and documented drops and four silent re-expressions.**
The drops (Berserker Rage, Storm Bolt, Spell Block, Shockwave, Rallying Cry, Champion's Spear) and the
Pummel/Spell Reflection narrowing, the Ignore Pain relief branch and the talent policy are all stated
in the SQL header, with reasons, and the arithmetic closes exactly: 31 source rules − 6 drops − the
auto-attack row = **24**. The re-expressions the header does **not** name:

1. **The self-heal order is inverted relative to the source, and the header's justification for it is
   wrong.** The header says *"Voidspark's own order: the stronger, shorter window first; the second is
   the fallback while the first is on cooldown"*. The source's table has **Victory Rush at index 15
   and Impending Victory at 16** (patch 225396–225397), and `ShouldVictoryRush` gives way not on
   cooldown but on **knowledge**: `if (ctx.bot.knows_spell(IMPENDING_VICTORY)) return false;`
   (patch 225142). Our rows put Impending Victory first (step 11, hp≤70) and Victory Rush second
   (step 12, hp≤80). Since both heal and our ladder walks in order, the observable outcome is close —
   but the *rule* is a re-expression, and the reason recorded for it is not what the source says.
2. **Target counting.** `min_targets` is *hostiles within 10 yd of the step's target*
   (`AOE_COUNT_RANGE`, BotRotationMgr.cpp:56). Voidspark has three different families
   (`attackers_count`, `fightable_attackers_count`, `nearby_enemies` at 40 yd, `enemies_within(R)`),
   so Challenging Shout / Demoralizing Shout / Intimidating Shout / Avatar are approximate even where
   the numbers agree. The SQL header discloses the radius but not the family substitution.
3. **Heroic Throw: 5 → 6 yards** (`min_range=6` vs `enemies_within(5.0f) == 0`).
4. **Shield Wall's stagger branch dropped** (patch 224985–224987) without a note, while the mirror-image
   guard on Last Stand *was* carried.

---

## 6. Port sizing — filling `voidspark` out per spec, by hand or by converter?

The design is settled — the top-of-file note records that `voidspark` is **meant** to be per class and
spec, exactly as `native` already is with 52 specs / 575 steps. What follows is therefore about the *content* only — how the
rows for the remaining specs get written, and in what order.

**One policy wrinkle to decide early.** `bot_strategy` is keyed by **name only** (no spec column —
`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`, `CREATE TABLE bot_strategy …
PRIMARY KEY (name)`), so one `voidspark` row means **one policy for every spec under the strategy**.
The row we shipped is tank-shaped: `peel_taunt = 0`, `out_of_melee_ladder = 1`, every threshold NULL.
Filling the family in raises the question the schema cannot answer per-spec today: does the engine's
class-taunt peel stay off for a Restoration Shaman (whose ladder has no peel), and is running the
ladder out of melee reach right for a caster? `[INFERENCE]` Either several strategies
(`voidspark_tank`, `voidspark_heal`, …) or a spec dimension on the policy row is needed once the
strategy covers more than one archetype — worth deciding before the first healer rows, not after.

**Measured cost of the hand path.** One spec (Protection, 31 rules) is one roadmap item: 24 rotation
rows + 20 condition rows + a spell-id verification + the drop list. Scaling that shape to the family
is 39 specs / 1 086 per-spec rules, i.e. ~39 such items, plus the baselines. Not viable as a blanket
programme, and it degrades quadratically: each file needs its own "what we cannot express" audit,
because the unexpressible set differs per class (mechanics, movement, pet verbs, group gates, PvP).

**Measured cost of the converter path.** The vocabulary is small and enumerable (§2.1: `knows_spell`,
`is_ready`, `has_aura`, `aura_stacks`, `enemies_within`, `attackers_count`, `hp_pct`, `power`,
`find_aura(...remaining)`, `in_combat`, `is_ready` thresholds), and the 13 baselines are *already*
mechanical — they are macro invocations, and the 8 macros fully determine their conditions
(159 rules, 13 files, zero hand analysis). The per-spec files are ordinary C++ with multi-branch
predicates, so a converter is a shape-matcher with a **refusal report**, exactly the architecture the
repo already uses for the addon corpus: `tools/rotation-compiler/compile_classcodex.py` emits
`classcodex_conditions_draft.sql` **plus** `classcodex_report.txt` (*per spec: steps seen, draft rows,
and everything it refused to map with the reason*) and offers `--safe-only` to keep talent-independent
gates. Nothing in that tool is applied automatically. **The fraction of the 1 086 per-spec rules that
such a converter could map is unmeasured here** (§7) — I classified only the three files read in full,
where the patterns were: plain `knows+is_ready+flag`, `hp_pct` windows, aura presence/absence/stacks,
count thresholds, and range/out-of-melee.

**Argument: converter first, hand-author only the refusals — for the specs we field.** The converter's
inputs are a file→line index over the patch (already built) and a rule catalogue; the outputs are draft
rows with `file:line` attribution and a machine-readable refusal list, which is reviewable exactly like
the ClassCodex draft. It also makes the *drops* first-class: every refusal becomes a candidate for a new
gate column, which is more valuable to us than a hand port of the subset that happens to fit today.
Cost: one tool in the ClassCodex mould (a few hundred lines: index, macro expansion, the idiom
catalogue, SQL emitter, report) plus per-spec review of its refusals. The 13 baselines should be done
by the converter unconditionally — they are free.

**Which specs first — tanks, then healers, then dps** (rule counts measured in §1.1; Protection
Warrior is the only one written so far, and the sizes below are per spec so the width of the first
tranche can be chosen):

1. **Monk Brewmaster (268, 29 rules).** The demo's tank is a Monk and we have **no Brewmaster ladder**,
   so item 221's tank work currently generalises zero. Its gates are the friendliest in the family for
   our columns: stagger bands are `has_aura(124273/124274/124275)`, the survival ladder is
   `hp_pct` windows, and only `ShouldTouchOfDeath`'s HP-cap branch and `PowerEnergy` need care.
2. **The rest of the tank family** — Blood DK (250, 25), Guardian Druid (104, 24), Protection Paladin
   (66, 27), Vengeance DH (581, 24), with Protection Warrior (73, 31) already done: **160 rules over
   6 specs**, all the same archetype (panic ladder, taunt/peel, active mitigation) our 221 rows just
   proved expressible. This is the cheapest place to validate the converter.
3. **The healers — item 207's open residual.** Restoration Shaman (264, 32), Holy Paladin (65, 33),
   Holy Priest (257, 37), Discipline (256, 35), Mistweaver (270, 34), Restoration Druid (105, 27),
   Preservation Evoker (1468, 30): **228 rules over 7 specs**, and the largest single block in the
   family by rule count. These are the files whose gates are *counts over group membership*
   (`WoundedFriendCount`, `GroupTopped`), which is precisely the runtime we already have
   (`target_type = 3` + `target_hp_max` + `ResolvePartyHealTarget`) — so the conversion rate there
   should be high, and the refusals (Earth Shield upkeep on the tank, `dead_member` rez,
   `lowest_mana_caster`) define the next columns.

Dps specs (Mage/Hunter/Rogue/Warlock/…) come last: they need pet verbs and movement gates we do not
have, and they are not what our open items are about.

---

## 7. What we did not measure

* **Where the APL is called from.** `ApRotation::tick`'s callers (the intent executor / combat loop)
  are outside the 57-file `Combat/Apl` set and I did not trace them; I read only that the engine is
  "one generic evaluator" from `ApRotation.{h,cpp}` and the registration path in `ApRegistry.cpp`.
* **The per-spec *semantic* fidelity of any file except `Apl_Warrior_Protection.cpp`.** §5 maps that
  one file rule by rule against our rows; the other 38 were counted, not audited.
* **The converter's mappable fraction.** §6 estimates the shape of the refusal list from three files;
  I did not classify all 1 086 per-spec predicates.
* **Whether Voidspark's rotations were ever measured working.** No run logs, no test harness and no
  per-rule telemetry are in the patch for the APL layer; the files carry audit comments
  (e.g. "audit B02" patch 200273, "audit B14" patch 200777, "Audit 2026-05-22" patch 213334) but no
  evidence of a passing run.
* **Talent/hero-talent gating.** Voidspark's APLs assume talents (Spell Block, Champion's Spear,
  Shockwave, Storm Bolt, Cloudburst, Ascendance …) with no tree simulation; I did not measure how a
  talent-less bot would behave under them.
* **Pet casting in *our* tree.** The family's emitter has `pet_cast`; I did not check whether our bot
  code has any equivalent path outside `BotRotationMgr::UpdateBot`.
* **The 4 MB grep cap's exact cause** — observed behaviour of the tooling in this session, reported
  because it burned time; not diagnosed further.

## 8. Cross-references

* The inventory count (`Combat/Apl`: 57 files; "one APL per (class, spec)"), the `Should/Do` +
  `ApRule` encoding, the `aura_stacks` gates (`BotSnapshotView.h:186`,
  `Apl_Mage_Frost.cpp:317` Icecicles-at-5, Arcane-at-4, Maelstrom-at-5, Demonic Core-at-2) and the
  `BASELINE_SPELL_RULE` / `is_ready` starvation note ("31 baseline rules across 11 class files") in
  `voidspark-findings.md` §2–§3 all **check out** against this measurement.
* One item in `voidspark-findings.md` is now **stale rather than wrong**: its item-2 row reads the
  missing layer as *"a `self_aura_stacks` column plus learning a spec's proc passives"*. The column
  layer has since landed (schema 2026-09-25 + the 2026-09-26 stack/timer migration; the compiler README
  records `self_aura_stacks` in use since 2026-09-26). What is still missing is the **rules** that use
  it — the Voidspark APLs' `aura_stacks` gates (e.g. 5 Icicles, patch 213193) are expressible today.
  A pointer note has been added at the top of `voidspark-findings.md`.
