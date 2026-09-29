--
-- Player bots (local): the party healer's spell list (roadmap item 96, the
-- report's rank-1 recommendation).
--
-- Roadmap item 96: "a healer that heals the party, tank-first, its list authored
-- in SQL". The behaviour engine is `BotRotationMgr`, and this file is the *list*:
-- one `bot_rotation_condition` row per heal, carrying
--
--   * `target_type = 3` - the new friend-side target kind: the party member that
--     most needs this spell, tank first (`BotRotationMgr::ResolvePartyHealTarget`;
--     0 = none, 1 = current victim, 2 = self, 3 = party member);
--   * `target_hp_max` - the *band*: the spell is only considered while a member
--     is below it. This is the anti-overheal half that says "the target is high
--     enough" (the reference's `health < mediumHealth`);
--   * `target_aura_missing` - the other half: skip a member who already carries
--     this heal's own aura (Renew's 139, Riptide's 61295, ...), i.e. "a heal is
--     already in flight on them" (the reference's `IsTargetOfSpellCast`). The
--     whole-row `DELETE`+`INSERT` shape is the one the other condition files use.
--
-- The *steps* themselves are injected into the compiled priority list by
-- `tools/rotation-compiler/compile_rotations.py` (HEALER_STEPS), because
-- `bot_rotation` is regenerated from Blizzard's Single Button Assistant data on
-- every import - that data is a *damage* priority list and ships no heal button
-- at all, which is why a healer spec bot could not heal anything before this
-- slice. Each step is hand-verified against the client's own data
-- (`dev-tools/wowdb2`: the spell's name, a SPELL_EFFECT_HEAL/SPELL_AURA_PERIODIC_HEAL
-- effect) and every row below names the id it gates.
--
-- Bands: the ladder is instant/cheap first, expensive/slow behind it, and the
-- band is what makes the order mean something - Renew is offered up to 90 %, the
-- bigger button only below 60 %, and a member already carrying the HoT is skipped
-- for it, so a second GCD is never spent on the same unit for the same heal.
--
-- Holy paladin (65) is the spec's own kit (Icy Veins, *Holy Paladin Healing Easy
-- Mode*, 12.1): Lay on Hands is the emergency (its 10-minute cooldown is spent on
-- death's door only, and in combat), Holy Shock is the instant spot heal offered
-- on the widest band, Word of Glory the Holy Power spender behind it, Flash of
-- Light the fast cast-time filler and Holy Light the slow/efficient one. Holy
-- Shock is a step the compiled SBA list already carries (it is a *damage* list
-- button there): without a row below it falls to the positive-spell default and
-- is cast on the bot itself - the live `rotation cast spell 20473 on 'Hadrian'`
-- symptom - so this row is what turns it into the party heal.
-- `in_combat = 0` (any): a dungeon party is topped up between pulls as well as
-- during them.
--
-- Which bot heals at all is the *role gate* in `BotRotationMgr::IsPartyHealer`
-- (the finder's `PLAYER_ROLE_HEALER`, or a healer specialization), not this file:
-- a row here is dead data for a bot that is not the party's healer.
--
-- Scoped to the spells this file owns, idempotent, re-applied by the worldserver
-- updater and by tools/rotation-compiler/import-rotations.sh.
--
-- Ids verified against this build (`dev-tools/wowdb2`): 139 Renew, 2061 Flash
-- Heal, 33076 Prayer of Mending, 17 Power Word: Shield, 633 Lay on Hands,
-- 20473 Holy Shock, 19750 Flash of Light, 85673 Word of Glory, 82326 Holy Light,
-- 61295 Riptide, 8004 Healing Surge,
-- 1064 Chain Heal, 774 Rejuvenation, 33763 Lifebloom, 8936 Regrowth, 18562
-- Swiftmend, 116670 Vivify, 124682 Enveloping Mist, 366155 Reversion.
--
DELETE FROM `bot_rotation_condition`
  WHERE `target_type` = 3
    AND `spec_id` IN (257, 256, 65, 264, 105, 270, 1468)
    AND `spell_id` IN (139, 2061, 33076, 17,
                       633, 20473, 19750, 85673, 82326,
                       61295, 8004, 1064,
                       774, 33763, 8936, 18562,
                       116670, 124682,
                       366155);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`,
   `self_aura`, `self_aura_missing`, `target_aura`, `target_aura_missing`,
   `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `target_casting`, `in_combat`) VALUES
  -- ---- Priest: Holy (257) --------------------------------------------------
  -- Renew: the instant HoT, and the band the whole ladder starts at. The aura
  -- gate is the spell's own aura (139), so a member who is already covered is
  -- skipped and the next-wounded member (or the next row) is considered instead.
  (257,   139, 3, 0, 255, 0, 0, 0,  139,  90, 0, 100, 0, 0, 0, 0, 0),
  -- Prayer of Mending: instant, jumps to the next member who is hit, and carries
  -- its own cooldown - no aura gate is possible (the button is a dummy whose heal
  -- is scripted; there is no aura of id 33076 to test), and none is needed: the
  -- spell's cooldown is the gate that stops it being re-cast every GCD.
  (257, 33076, 3, 0, 255, 0, 0, 0,    0,  80, 0, 100, 0, 0, 0, 0, 0),
  -- Flash Heal: the big cast-time heal, only for a member in real danger.
  (257,  2061, 3, 0, 255, 0, 0, 0,    0,  60, 0, 100, 0, 0, 0, 0, 0),
  -- ---- Priest: Discipline (256) --------------------------------------------
  -- Power Word: Shield first (instant, absorb, no cast time): a shield *before*
  -- the damage lands is what discipline is. Its own aura (17) is the gate, so a
  -- shielded member is skipped until the shield is gone.
  (256,    17, 3, 0, 255, 0, 0, 0,   17,  85, 0, 100, 0, 0, 0, 0, 0),
  (256,   139, 3, 0, 255, 0, 0, 0,  139,  90, 0, 100, 0, 0, 0, 0, 0),
  (256,  2061, 3, 0, 255, 0, 0, 0,    0,  60, 0, 100, 0, 0, 0, 0, 0),
  -- ---- Paladin: Holy (65) --------------------------------------------------
  -- Lay on Hands: the emergency, on the tightest band and *in combat* (it is a
  -- 10-minute cooldown and must not be spent on a member the fillers can save).
  ( 65,   633, 3, 0, 255, 0, 0, 0,    0,  25, 0, 100, 0, 0, 0, 1, 1),
  -- Holy Shock: the signature instant spot heal, the widest band of the ladder -
  -- it fires on the next member below 85 % every time its own cooldown allows.
  ( 65, 20473, 3, 0, 255, 0, 0, 0,    0,  85, 0, 100, 0, 0, 0, 0, 0),
  -- Word of Glory: the instant Holy Power spender. There is no Holy Power column
  -- to gate it, so it is offered on a low band and its failing cast (no Holy
  -- Power) is logged once while the walk moves on to the filler behind it.
  ( 65, 85673, 3, 0, 255, 0, 0, 0,    0,  60, 0, 100, 0, 0, 0, 0, 0),
  -- Flash of Light: the fast cast-time filler.
  ( 65, 19750, 3, 0, 255, 0, 0, 0,    0,  70, 0, 100, 0, 0, 0, 0, 0),
  -- Holy Light: the slow, efficient filler, for the deep damage the fast heals
  -- could not answer (behind Flash, so it never preempts it).
  ( 65, 82326, 3, 0, 255, 0, 0, 0,    0,  50, 0, 100, 0, 0, 0, 0, 0),
  -- ---- Shaman: Restoration (264) ------------------------------------------
  (264, 61295, 3, 0, 255, 0, 0, 0, 61295, 85, 0, 100, 0, 0, 0, 0, 0),
  (264,  8004, 3, 0, 255, 0, 0, 0,    0,  60, 0, 100, 0, 0, 0, 0, 0),
  -- ---- Druid: Restoration (105) -------------------------------------------
  -- Both HoTs are offered up to nearly full (they are the cheap upkeep), the two
  -- direct heals only when the HoTs cannot keep up.
  (105,   774, 3, 0, 255, 0, 0, 0,  774,  88, 0, 100, 0, 0, 0, 0, 0),
  (105, 33763, 3, 0, 255, 0, 0, 0, 33763, 85, 0, 100, 0, 0, 0, 0, 0),
  (105,  8936, 3, 0, 255, 0, 0, 0,  8936,  70, 0, 100, 0, 0, 0, 0, 0),
  (105, 18562, 3, 0, 255, 0, 0, 0,    0,  50, 0, 100, 0, 0, 0, 0, 0);
