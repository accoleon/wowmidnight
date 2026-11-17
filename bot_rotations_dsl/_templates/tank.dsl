# The tank rotation template: the shape every tank spec file follows.
#
# A tank's rotation is a damage rotation whose abilities also build threat (each tank spec carries a
# +threat aura: Brewmaster 1258153, Vengeance 189926, and the stances and forms of the others), with
# active mitigation kept up, AoE threat on packs, taunts for the mobs that turn to another member and
# defensive cooldowns on danger. Aggro is kept by the rotation itself: a mob changes victim only when
# another member's threat passes 110% of the tank's in melee, 130% at range (ThreatManager::ReselectVictim),
# and a taunt sets the tank's threat to the top of the list (Spell::EffectTaunt), so a tank that keeps
# pressing its builders stays ahead once the taunt aura runs out.
#
# The compiler walks no `_`-prefixed directory: this file is a reference, not a row. A spec file copies
# the sections in this order, fills each slot with the spec's own spells and drops a section the spec has
# no spell for. `<...>` marks a slot; every other token is the DSL's own.
#
# Header of a tank spec file:
#
#   strategy native
#   spec <spec id>
#   hold_tank_swing 0
#   out_of_melee_rotation 1        # the ranged opener, the ranged taunt and the gap closer run out of melee;
#                                  # melee rules carry `target_distance <= 5` where a cast at range fails
#
# Rules for writing the conditions:
#
# * Rage and Runic Power are stored x10: `power(1) >= 300` is 30 Rage, `power(6) >= 450` is 45 Runic
#   Power. Holy Power, Chi, Soul Fragments and runes are not scaled. `power_pct(N)` is scale-free.
# * A buff's aura id is often not its cast id: name the aura (Shield Block cast 2565, buff 132404;
#   Shield of the Righteous 53600 / 132403; Consecration 26573 / 188370; Moonfire 8921 / 164812).
# * A talent is gated by `knows(id)` alone. Bots buy talents from the leveling build (class points at even
#   levels from 10, spec points at odd levels from 11), so a `self_level` gate copied from SpellLevels
#   is wrong for a talent.
# * `ready(id)` reads only cooldown and global cooldown: a rule that spends a resource gates it.
# * A ground-targeted spell is `cast_at <id> at victim`.
# * An interrupt casts on `kick_target(...)`, never on `victim` (the victim may not be casting).
#
# ---------------------------------------------------------------------------------------------------
# 1. Before the pull: form, stance, self-buff (out of combat too, so it never spends a combat GCD).
when not has_aura(<FORM_OR_STANCE>) and ready(<FORM_OR_STANCE>) -> cast <FORM_OR_STANCE>
when not in_combat and not has_aura(<SELF_BUFF_AURA>) and ready(<SELF_BUFF>) -> cast <SELF_BUFF>
#
# 2. Taunts (off the GCD in most kits; they come before everything that spends the GCD).
#    Own target: the tank's victim is hitting another party member and carries no taunt of the tank's.
when in_combat and role == tank and target_loose and ready(taunt) -> cast taunt victim
#    Off target: a mob hitting another member, taunted without changing the tank's own target.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
#    A second, ranged pick-up where the kit has one (Death Grip 49576), when the class taunt is down.
when in_combat and role == tank and untaunted_enemy(30) and not ready(taunt) and ready(<RANGED_GRIP>) -> cast <RANGED_GRIP> untaunted
#    Several loose mobs: the AoE taunt or AoE grab (Challenging Shout 1161, Sigil of Chains 202138,
#    Gorefiend's Grasp 108199).
when in_combat and role == tank and loose_enemies(10) >= 3 and ready(<AOE_TAUNT>) -> cast <AOE_TAUNT>
#
# 3. Interrupt.
when in_combat and ready(<INTERRUPT>) and kick_target(in_battleground or in_arena, <INTERRUPT_RANGE>) -> cast <INTERRUPT> kick_target(in_battleground or in_arena, <INTERRUPT_RANGE>)
#
# 4. Emergency defensives, by severity; never two big walls at once.
#    The wall on the bot's own deadly projection (any source), skipped when a claimed external lifts it above the floor.
when in_combat and self_deadly and not has_aura(<WALL_AURA>) and ready(<BIG_WALL>) -> cast <BIG_WALL>
when in_combat and self_hp_pct <= 20 and ready(<LAST_RESORT>) -> cast <LAST_RESORT> self
when in_combat and self_hp_pct <= 35 and not has_aura(<WALL_AURA>) and ready(<BIG_WALL>) -> cast <BIG_WALL>
when in_combat and self_hp_pct <= 50 and not has_aura(<WALL_AURA>) and ready(<SHORT_WALL>) -> cast <SHORT_WALL>
when in_combat and self_hp_pct <= 60 and power(<RES>) >= <HEAL_COST> and ready(<SELF_HEAL>) -> cast <SELF_HEAL> self
#
# 5. Active mitigation: keep the buff up, never cap its charges or the resource that feeds it.
when in_combat and attackers >= 1 and power(<RES>) >= <AM_COST> and (self_aura_remaining(<AM_AURA>) <= 1500 or charges(<AM>) >= <AM_MAX_CHARGES>) and ready(<AM>) -> cast <AM>
#    The overflow spender (Ignore Pain, Shield of the Righteous at 5 Holy Power, Ironfur at the Rage cap).
when in_combat and attackers >= 1 and power_pct(<RES>) >= 80 and ready(<OVERFLOW>) -> cast <OVERFLOW>
#
# 6. Short cooldowns on cooldown while in a fight (Demoralizing Shout, Avenging Wrath, Vampiric Blood,
#    Dancing Rune Weapon, Fiery Brand, Barkskin on a pack).
when in_combat and enemies_within(10) >= 1 and ready(<SHORT_CD>) -> cast <SHORT_CD>
#
# 7. Ranged opener and gap closer (the pull, and a mob that is out of melee).
when in_combat and victim and target_distance > 8 and ready(<RANGED_OPENER>) -> cast <RANGED_OPENER> victim
when in_combat and victim and target_distance > 8 and ready(<GAP_CLOSER>) -> cast <GAP_CLOSER> victim
#
# 8. AoE threat on a pack: the area builders move above the single-target ones at 3+ enemies.
when in_combat and enemies_within(8) >= 3 and ready(<AOE_BUILDER>) -> cast <AOE_BUILDER>
#
# 9. Maintenance: the debuff or upkeep buff the rotation keeps (Thrash bleed 192090, Blood Plague 55078,
#    Bone Shield 195181, Consecration 188370), refreshed before it runs out.
when victim and (not target_aura(<DEBUFF>) or target_aura_remaining(<DEBUFF>) <= 3000) and ready(<DEBUFF_SPELL>) -> cast <DEBUFF_SPELL> victim
#
# 10. Procs: the free or reset casts first (Revenge! 5302, Shining Light 327510, Gore 93622,
#     Crimson Scourge 81141).
when victim and has_aura(<PROC_AURA>) and ready(<PROC_SPELL>) -> cast <PROC_SPELL> victim
#
# 11. Core builders on cooldown: the hardest-hitting threat button first (Shield Slam, Judgment,
#     Avenger's Shield, Mangle, Keg Smash, Heart Strike, Fracture).
when victim and ready(<CORE_BUILDER>) -> cast <CORE_BUILDER> victim
#
# 12. Spenders above their threshold, keeping enough for the active mitigation in section 5.
when victim and power(<RES>) >= <SPEND_FLOOR> and ready(<SPENDER>) -> cast <SPENDER> victim
#     Execute range where the kit has one.
when victim and target_hp_pct <= 20 and ready(<EXECUTE>) -> cast <EXECUTE> victim
#
# 13. AoE builders as single-target filler (Thunder Clap, Thrash, Blood Boil, Consecration): they still
#     build threat on everything near the tank.
when in_combat and enemies_within(8) >= 1 and ready(<AOE_BUILDER>) -> cast <AOE_BUILDER>
#
# 14. Filler.
when victim and ready(<FILLER>) -> cast <FILLER> victim
#
# 15. Swing: the tank is never idle on its victim.
when in_combat -> start_attack victim else current_target
