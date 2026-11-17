strategy native
spec 65
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_paladin.dsl

# step 0: 96231 Rebuke
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(96231) and self_level >= 27 and ready(96231) and victim and in_combat and interruptible_caster -> cast 96231 victim
# step 1: 498 Divine Protection
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_deadly and not has_aura(498) -> cast 498 self
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_hp_pct <= 35 -> cast 498 self
# Item 1033: Blessing of Sacrifice on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(6940) and ready(6940) -> cast 6940 first(party_members, deadly and deadly_by_ability and not is_self)
# Item 1033: Aura Mastery when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(31821) and ready(31821) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 31821
# step 1b: 6940 Blessing of Sacrifice
# Item 766: on the tank (the blessing cannot be cast on the paladin itself), when the tank's health
# 2.5 s ahead is at or below 30 percent and the paladin is above 80 percent.
when knows(6940) and ready(6940) and in_combat and self_hp_pct > 80 and group_tank and target_projected_hp_pct <= 30 -> cast 6940 group_tank
# step 2: 633 Lay on Hands
when knows(633) and self_level >= 14 and ready(633) and in_combat and target_hp_pct <= 25 -> cast 633 party_member
# step 3: 200652 Tyr's Deliverance
when knows(200652) and self_level >= 10 and ready(200652) and in_combat and not has_aura(200652) -> cast 200652 self
# step 4: 375576 Divine Toll
when knows(375576) and self_level >= 10 and ready(375576) and victim and in_combat -> cast 375576 victim
# step 5: 216331 Avenging Crusader
when knows(216331) and self_level >= 10 and ready(216331) and in_combat and not has_aura(216331) -> cast 216331 self
# Item 1033: pre-Holy Shock: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(20473) and ready(20473) -> cast 20473 first(party_members, incoming_pct(lead_heal) >= 15)
# Item 1033: top off with Flash of Light the member projected below 50 percent.
when knows(19750) and ready(19750) and target_projected_hp_pct <= 49 -> cast 19750 party_member
# step 6: 20473 Holy Shock
when knows(20473) and self_level >= 10 and ready(20473) and target_hp_pct <= 85 -> cast 20473 party_member
# step 6b (item 207): Light of Dawn - the AoE heal, 2+ party members at <= 75% (Voidspark's gate).
when knows(85222) and self_level >= 10 and ready(85222) and self_power >= 3 and count(party_members, hp_pct <= 75) >= 2 -> cast 85222
# step 7: 85673 Word of Glory
when knows(85673) and self_level >= 7 and ready(85673) and self_power >= 3 and target_hp_pct <= 60 -> cast 85673 party_member
# step 8: 19750 Flash of Light
when knows(19750) and self_level >= 10 and ready(19750) and target_hp_pct <= 70 -> cast 19750 party_member
# step 9: 82326 Holy Light
when knows(82326) and self_level >= 11 and ready(82326) and target_hp_pct <= 50 -> cast 82326 party_member
# step 10: 53563 Beacon of Light
when knows(53563) and self_level >= 16 and ready(53563) and not target_aura(53563) -> cast 53563 party_member
# step 11: 26573 Consecration
when knows(26573) and self_level >= 10 and ready(26573) and in_combat and not own_aura_up(26573) and not weapon_imbued(26573) and not poison_class_up(26573) and not heal_not_needed(26573) and not dot_still_running(26573) -> cast 26573
# step 12: 275773 Judgment
when knows(275773) and self_level >= 10 and ready(275773) and in_combat and not own_aura_up(275773) and not weapon_imbued(275773) and not poison_class_up(275773) and not heal_not_needed(275773) and not dot_still_running(275773) -> cast 275773
# step 13: 24275 Hammer of Wrath
when knows(24275) and self_level >= 10 and ready(24275) and in_combat and not own_aura_up(24275) and not weapon_imbued(24275) and not poison_class_up(24275) and not heal_not_needed(24275) and not dot_still_running(24275) -> cast 24275
