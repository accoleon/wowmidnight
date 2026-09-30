--
-- RETIRED 2026-09-30 (roadmap item 267): the two rows this file writes belong to `bot_strategy` /
-- `bot_rotation` / `bot_rotation_condition`, all dropped by
-- `sql/updates/characters/master/2026_09_30_24` (the policy rows survive inside
-- `bot_rotation_strategies`, compiled from `bot_rotations_dsl/`). Inert: already applied.
--
-- Player bots (local): the combat **strategies** (roadmap item 221).
--
-- One interface over the rotation ladder *and* the combat-policy rules: a
-- strategy is a row in `bot_strategy` (the policy: threat reference/ceiling, the
-- peel chain's engine half, the out-of-melee rule) plus the `bot_rotation` /
-- `bot_rotation_condition` rows tagged with its name (the ladder: what to cast,
-- in what order, behind which gates). `BotRotationMgr::Load` caches both at
-- startup; a bot is resolved to one strategy by the `Bot.Rotation.Strategy`
-- config default, overridden per bot by `.bots strategy` (the `strategy` column of
-- `character_bot_rotation`). That is what lets two strategies be A/B'd in one run
-- - one bot on `voidspark`, the rest on `native`.
--
-- The schema (the `strategy` keys, `min_range`, `pile_targets`,
-- `self_hp_max_pile`, `bot_strategy`) is in
-- 2026_09_25_00_characters_bot_rotation.sql, with the idempotent
-- information_schema ALTERs. This file is the data:
--
--   native    the compiled Single Button Assistant ladder + today's rules. It
--             owns no `bot_rotation` rows here: tools/rotation-compiler writes
--             them (it replaces only this strategy's rows, see `emit_sql`). Its
--             policy row leaves every optional column NULL, so the `Bot.Assist.*`
--             keys stay the numbers the conf documents.
--   voidspark the port of Voidspark's hand-written tank ladder (read privately at
--             third-party-cores/Voidspark, never copied): a panic block with
--             pile-on triggers, pre-emptive cooldowns, a
--             Taunt / Challenging Shout / Intervene / Intercept peel chain keyed
--             on `untaunted_enemy()` (our `PeelEnemy` target kind), active
--             mitigation, self-heals, then damage - 24 rules over warrior
--             Protection (spec 73). Its policy runs the ladder *out of melee*
--             (the ranged engage and the gap closers are the rows that answer the
--             finding the item is built on: today's tank's whole rotation is
--             skipped while it is not in reach), mutes the engine's own taunt
--             (the ladder's `Taunt`/`Challenging Shout` rows are the peel), and
--             drops the `wait for attack` grace (Voidspark has no such rule).
--
--
-- SCOPE (2026-09-30): the strategy key is per (class, spec) by design - `native` carries 52
-- specs under it - and Voidspark ships ~53 per-spec APLs plus per-class baselines. This file
-- carries ONE of them (warrior Protection), because items 220(b)/221 were scoped to the tank
-- rules. Filling `voidspark` out per spec is roadmap item 264; do not read this file as the
-- extent of the mine's rotations.
--
-- DEVIATIONS FROM THE SOURCE - the auditable list (roadmap item 264's family port must
-- keep this shape per spec, so a reviewer can check each row against the source line
-- rather than trusting the summary). Full line references: docs/third-party-cores/
-- voidspark-apl-family-findings.md section 5.
--   DROPS (documented, deliberate - the visible list): Berserker Rage, Storm Bolt,
--     Spell Block, Shockwave, Rallying Cry, Champion's Spear.
--   RE-EXPRESSIONS (same intent, not literal - listed because they are not literal):
--     1. the self-heal pair's attribution, corrected above (effective order matches the
--        source; its live-target gate is not carried).
--     2. `min_targets` here means "hostiles within 10 yd of the step's target", which
--        substitutes for three different Voidspark count families (`attackers_count`,
--        `fightable_attackers_count`, raw `nearby_enemies` at 40 yd / `enemies_within(R)`);
--        it affects Challenging Shout, Demoralizing Shout, Intimidating Shout and Avatar
--        even where the numbers agree.
--     3. Heroic Throw is re-authored at `min_range = 6` where the source gates it on
--        `enemies_within(5.0f) == 0` (e.g. patch 201917).
--     4. Shield Wall's "hold a beat while Last Stand is up under a pile" branch is DROPPED
--        WITHOUT A NOTE - verdict owed in item 266's compiler work: restore it, or state why
--        it does not carry (the mirror-image guard on Last Stand *was* carried).
--   IMPROVEMENT (keep, labelled): Shield Block gates on the real aura 132404 rather than the
--     source's cast id 2565 - deliberately better than the source; do not "fix" it back.
-- Net: this port is faithful in *content*; until this block existed it was not faithful in
-- its own *documentation*.
--
-- Carried from Voidspark's Protection file (Apl_Warrior_Protection.cpp): the
-- tier order (anti-CC -> panic -> interrupt -> magic absorb -> threat/peel ->
-- active mitigation -> self heals -> CC -> group utility -> major CDs ->
-- rotation -> auto-attack), the pile-on trigger (`kPileOnAttackers = 4`, and its
-- "release the cooldown while HP is still high" / "never withhold it into a
-- death" pair), the rage floors (Shield Block >= 20, Ignore Pain >= 40), the
-- self-heal windows (Impending Victory <= 70 %, Victory Rush <= 80 %), the
-- execute range (<= 20 %) and the out-of-melee gates (Heroic Throw from range,
-- Shield Charge / Intercept as gap closers).
--
-- Deliberately **not** carried, with the reason, so the next reader does not
-- re-derive it:
--   * Berserker Rage's anti-CC rule (18499). Voidspark gates it on the bot
--     carrying a fear/disorient/horror/sapped *mechanic*; our condition layer has
--     no mechanic predicate (only auras, HP, power, target counts, ranges), and a
--     row without that gate would burn the cooldown every time it was off
--     cooldown. Needs a `self_mechanic` column first.
--   * Spell Block (392966), Champion's Spear (376079), Shockwave (46968), Storm
--     Bolt (107570): talent-gated. `BotRotationMgr::EnsureSpellsKnown` would grant
--     them, i.e. press a button the bot never chose (the framework's existing
--     "talent gating is not modelled" compromise is fine for the compiled SBA
--     list, which is the spec's own, but not for a hand-authored ladder).
--   * Rallying Cry (97462), a group cooldown Voidspark fires when the lowest
--     member is <= 35 %: our `LowAlly` target kind *retargets* the cast, and
--     Rallying Cry is self-centred. It needs a "the party's lowest member" *gate*
--     that does not move the cast target (the same residual roadmap item 96's
--     healer work carries).
--   * Spell Reflection's true trigger is "any enemy is casting at the tank"
--     (`interruptible_caster()`); our `target_casting` gate reads the step's own
--     target, so the row below reflects while the *victim* casts. The narrower
--     gate is stated here rather than faked: the wider one needs a predicate on
--     the bot's attackers.
--   * Ignore Pain's rage-starved pile-on relief (>= 20 rage under a 4+ pile): the
--     row's `min_power` is an AND gate, so the relief branch would also open it
--     at 20 rage on a trivial pull.
--
-- The pile-on and target-count gates count hostile units within 10 yd of the
-- step's *target* - the tank's victim for a `Self`-targeted row (`Shield Wall`,
-- `Challenging Shout`), which is where the tank stands during a pull.
--
-- Idempotent: DELETE + INSERT, scoped to the strategies and spec this file owns
-- (a re-apply, or the worldserver updater picking up a changed hash, cannot
-- disturb the compiled `native` ladder, which tools/rotation-compiler writes).
--

-- --- the strategies and their combat policy ------------------------------
--
--   threat_ceiling / threat_ceiling_aoe   NULL = Bot.Assist.ThreatCeiling / ...Aoe
--   wait_for_attack_ms                    NULL = Bot.Assist.WaitForAttack
--   hold_tank_swing                       whether the ceiling holds the tank too
--   peel_taunt                            the engine's class-taunt peel
--   out_of_melee_ladder                   run the ladder out of melee reach
DELETE FROM `bot_strategy` WHERE `name` IN ('native', 'voidspark');
INSERT INTO `bot_strategy`
  (`name`, `comment`, `threat_ceiling`, `threat_ceiling_aoe`, `hold_tank_swing`,
   `wait_for_attack_ms`, `peel_taunt`, `out_of_melee_ladder`) VALUES
  -- The compiled Single Button Assistant ladder and today's rules: every optional
  -- policy column is NULL, i.e. the `Bot.Assist.*` config keys are the values.
  -- The tank is never held, and `BotAI::TryTankTaunt` is the peel.
  ('native', 'compiled SBA ladder + the config''s own combat rules', NULL, NULL, 0, NULL, 1, 0),
  -- The Voidspark port (spec 73 below): its ladder carries the peel chain, so the
  -- engine taunt is off; there is no wait-for-attack grace; and the ladder keeps
  -- running out of melee reach (the ranged engage and the gap closers).
  ('voidspark', 'Voidspark tank ladder (warrior Protection): panic block, peel chain, mitigation, out-of-melee engages', NULL, NULL, 0, 0, 0, 1);

-- --- the Voidspark ladder: warrior Protection (spec 73) -------------------
--
-- Tier order is Voidspark's own rule order (see the file header); the step index
-- is the priority the engine walks. Spell ids verified against this build
-- (SpellName.db2: 871 Shield Wall, 12975 Last Stand, 6552 Pummel, 23920 Spell
-- Reflection, 355 Taunt, 1161 Challenging Shout, 3411 Intervene, 198304
-- Intercept, 2565 Shield Block, 190456 Ignore Pain, 1160 Demoralizing Shout,
-- 202168 Impending Victory, 34428 Victory Rush, 5246 Intimidating Shout, 6673
-- Battle Shout, 107574 Avatar, 228920 Ravager, 385952 Shield Charge, 163201
-- Execute, 23922 Shield Slam, 6343 Thunder Clap, 6572 Revenge, 57755 Heroic
-- Throw, 20243 Devastate).
--
-- `min_level` is the compiler's own convention: the real
-- SkillLineAbility/SpellLevels unlock level for an auto-learned class ability,
-- and the specialization unlock level (10) for everything else.
DELETE FROM `bot_rotation` WHERE `strategy` = 'voidspark' AND `spec_id` = 73;
INSERT INTO `bot_rotation` (`strategy`, `spec_id`, `step_index`, `spell_id`, `min_level`) VALUES
  -- 2) panic cooldowns (pre-emptive pile-on + the reactive death floor)
  ('voidspark', 73,  0,    871, 10),  -- Shield Wall   (<= 35 %, or a 4+ pile while <= 80 %)
  ('voidspark', 73,  1,  12975, 10),  -- Last Stand    (<= 40 %, or a 4+ pile while <= 75 %)
  -- 3) interrupts
  ('voidspark', 73,  2,   6552,  7),  -- Pummel        (victim casting, interruptible)
  -- 4) magic absorb (narrower than Voidspark's "any caster at the tank": see header)
  ('voidspark', 73,  3,  23920, 10),  -- Spell Reflection
  -- 5) threat / peel chain (Voidspark's `untaunted_enemy()` and its low-ally peel)
  ('voidspark', 73,  4,    355,  8),  -- Taunt                 (an enemy on a member the tank holds nothing on)
  ('voidspark', 73,  5,   1161, 16),  -- Challenging Shout     (4+ hostiles)
  ('voidspark', 73,  6,   3411, 10),  -- Intervene             (on the member below 30 %)
  ('voidspark', 73,  7, 198304, 16),  -- Intercept             (gap close: out of melee)
  -- 6) active mitigation
  ('voidspark', 73,  8,   2565,  6),  -- Shield Block          (>= 20 rage, aura 132404 not up)
  ('voidspark', 73,  9, 190456, 10),  -- Ignore Pain           (>= 40 rage, below 90 %)
  ('voidspark', 73, 10,   1160, 10),  -- Demoralizing Shout    (something to debuff)
  -- 7) self heals
  ('voidspark', 73, 11, 202168, 10),  -- Impending Victory     (<= 70 %)
  ('voidspark', 73, 12,  34428,  5),  -- Victory Rush          (<= 80 %)
  -- 8) panic CC
  ('voidspark', 73, 13,   5246, 10),  -- Intimidating Shout    (2+ hostiles, <= 50 %)
  -- 9) group utility
  ('voidspark', 73, 14,   6673, 10),  -- Battle Shout          (keep up, any time)
  -- 10) major offensive cooldowns
  ('voidspark', 73, 15, 107574, 10),  -- Avatar                (3+ hostiles)
  ('voidspark', 73, 16, 228920, 10),  -- Ravager               (2+ hostiles)
  ('voidspark', 73, 17, 385952, 10),  -- Shield Charge         (gap close: out of melee)
  -- 11) rotation (execute window -> signature -> AoE/rage -> proc -> ranged -> filler)
  ('voidspark', 73, 18, 163201, 10),  -- Execute               (<= 20 %)
  ('voidspark', 73, 19,  23922,  3),  -- Shield Slam
  ('voidspark', 73, 20,   6343, 10),  -- Thunder Clap
  ('voidspark', 73, 21,   6572, 10),  -- Revenge
  ('voidspark', 73, 22,  57755, 10),  -- Heroic Throw          (from range)
  ('voidspark', 73, 23,  20243, 10);  -- Devastate             (filler)

-- The gates. Every row below is one of Voidspark's own predicates:
--   target_type 1 = the victim, 2 = self, 4 = the peel enemy (an enemy on a party
--                   member this bot holds nothing on), 5 = the lowest-health member
--   min_targets    hostile units within 10 yd of the step's target
--   min_range      the step fires only while the bot is at least this far from its target
--   pile_targets / self_hp_max_pile
--                  the pile-on OR clause: `self_hp_max` *or* (this many hostiles
--                  around the target and at or below `self_hp_max_pile` %)
DELETE FROM `bot_rotation_condition` WHERE `strategy` = 'voidspark' AND `spec_id` = 73;
INSERT INTO `bot_rotation_condition`
  (`strategy`, `spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`,
   `self_aura`, `self_aura_missing`, `target_aura`, `target_aura_missing`,
   `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `target_casting`, `in_combat`, `min_range`,
   `pile_targets`, `self_hp_max_pile`) VALUES
  -- Shield Wall (871): "Unconditional death-floor: never withhold Shield Wall
  -- into a death" (<= 35 %) / "fire it pre-emptively when a HEAVY pile engages
  -- while HP is still high" (>= 4 attackers and <= 80 %).
  ('voidspark', 73,    871, 2, 0, 255, 0,     0, 0, 0, 100, 0,  35, 0,  0, 0, 0, 1, 0, 4, 80),
  -- Last Stand (12975): the same shape, staggered ahead of Shield Wall ("don't
  -- fire if Shield Wall is already up"): <= 40 %, or a 4+ pile while <= 75 %.
  ('voidspark', 73,  12975, 2, 0, 255, 0,   871, 0, 0, 100, 0,  40, 0,  0, 0, 0, 1, 0, 4, 75),
  -- Pummel (6552) / Spell Reflection (23920): the victim must be casting
  -- something an interrupt can stop (Spell Reflection's own trigger is wider -
  -- see the header).
  ('voidspark', 73,   6552, 1, 0, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 1, 1, 0, 0,  0),
  ('voidspark', 73,  23920, 1, 0, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 1, 1, 0, 0,  0),
  -- Taunt (355): Voidspark's `ShouldTaunt` - an enemy attacking a party member
  -- that this bot holds nothing on (`untaunted_enemy()`), which is our
  -- `PeelEnemy` target kind; the spell's own cooldown paces it.
  ('voidspark', 73,    355, 4, 0, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Challenging Shout (1161): self-centred AoE taunt, "4+ enemies".
  ('voidspark', 73,   1161, 2, 4, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Intervene (3411): the peel onto "the lowest member at or below 30 %".
  ('voidspark', 73,   3411, 5, 0, 255, 0,     0, 0, 0,  30, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Intercept (198304): the gap closer (Voidspark: "out of melee with our
  -- current victim").
  ('voidspark', 73, 198304, 1, 0, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 8, 0,  0),
  -- Shield Block (2565): "always a valuable cooldown, a slightly earlier fire is
  -- strictly better" - >= 20 rage ("the rage gate lowered 30 -> 20 on a fresh big
  -- pull"), and its aura (132404: the castable 2565 is a core-scripted DUMMY,
  -- `spell_warr_shield_block`, so the aura id is the observable) must not be up.
  ('voidspark', 73,   2565, 2, 0, 255, 0, 132404, 0, 0, 100, 0, 100, 0, 20, 0, 0, 1, 0, 0,  0),
  -- Ignore Pain (190456): >= 40 rage and below 90 % health.
  ('voidspark', 73, 190456, 2, 0, 255, 0, 190456, 0, 0, 100, 0,  90, 0, 40, 0, 0, 1, 0, 0,  0),
  -- Demoralizing Shout (1160): "anything attacking us" - a self-centred AoE
  -- damage debuff.
  ('voidspark', 73,   1160, 2, 1, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Impending Victory (202168) / Victory Rush (34428): the self-heal ladder. The
  -- *order* here is ours in wording and the source's in effect, and the reason this
  -- comment used to give was wrong (PROVENANCE CORRECTED 2026-09-30): the source's
  -- rule table lists Victory Rush at index 15 and Impending Victory at 16 (patch
  -- 225392-225393), and `ShouldVictoryRush` refuses itself on *knowledge*, not on a
  -- cooldown - `if (ctx.bot.knows_spell(IMPENDING_VICTORY)) return false;` (patch
  -- 225140) - so the source's effective preference is Impending Victory when it is
  -- known and Victory Rush otherwise, which is what these two rows encode. The
  -- remaining divergence is narrow and deliberate: our Victory Rush row (hp <= 80, no
  -- known-spell gate) fires whenever Impending Victory *cannot* (i.e. on its cooldown),
  -- whereas a source-faithful ladder never falls back to Victory Rush once Impending
  -- Victory is known. Both windows match the source (Impending <= 70, Victory <= 80);
  -- the source's `ShouldVictoryRush` additionally requires a live target
  -- (`HasLiveTarget`), which these rows leave ungated.
  ('voidspark', 73, 202168, 1, 0, 255, 0,     0, 0, 0, 100, 0,  70, 0,  0, 0, 0, 1, 0, 0,  0),
  ('voidspark', 73,  34428, 1, 0, 255, 0,     0, 0, 0, 100, 0,  80, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Intimidating Shout (5246): "2+ enemies within 8 yd and <= 50 %" - the panic
  -- fear.
  ('voidspark', 73,   5246, 2, 2, 255, 0,     0, 0, 0, 100, 0,  50, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Battle Shout (6673): kept up at any time; `self_aura_missing` is the upkeep
  -- rule ("`!has_aura(BATTLE_SHOUT)`").
  ('voidspark', 73,   6673, 2, 0, 255, 0,  6673, 0, 0, 100, 0, 100, 0,  0, 0, 0, 0, 0, 0,  0),
  -- Avatar (107574): boss-like or "3+ attackers" (the boss-like half needs the
  -- bot's target HP, which the ladder does not compile - the count is carried).
  ('voidspark', 73, 107574, 2, 3, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Ravager (228920) / Shield Charge (385952): "2+ enemies" / the gap closer.
  ('voidspark', 73, 228920, 1, 2, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  ('voidspark', 73, 385952, 1, 0, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 8, 0,  0),
  -- Execute (163201): "TargetExecuteRange" - the victim at or below 20 %.
  ('voidspark', 73, 163201, 1, 0, 255, 0,     0, 0, 0,  20, 0, 100, 0,  0, 0, 0, 1, 0, 0,  0),
  -- Heroic Throw (57755): "fires only when we're out of melee range - otherwise
  -- Shield Slam / Devastate is strictly higher DPS".
  ('voidspark', 73,  57755, 1, 0, 255, 0,     0, 0, 0, 100, 0, 100, 0,  0, 0, 0, 1, 6, 0,  0);
-- Shield Slam (23922), Thunder Clap (6343), Revenge (6572) and Devastate (20243)
-- carry no row: their default gates (negative -> the current victim, in combat)
-- are exactly what Voidspark's rules do - the engine walks past a step whose
-- cooldown is not ready.
