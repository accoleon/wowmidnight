strategy native
spec 105
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_druid.dsl

# step 0: 106839 Skull Bash
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(106839) and self_level >= 26 and ready(106839) and victim and in_combat and interruptible_caster -> cast 106839 victim
# step 1: 22812 Barkskin
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_deadly and not has_aura(22812) -> cast 22812 self
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_hp_pct <= 35 -> cast 22812 self
# Item 1033: Ironbark on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(102342) and ready(102342) -> cast 102342 first(party_members, deadly and deadly_by_ability)
# step 1b: 102342 Ironbark
# Item 766: the emergency external on a falling projection - the member whose health 2.5 s ahead is at or below 50 percent.
when knows(102342) and ready(102342) and in_combat and target_projected_hp_pct <= 50 -> cast 102342 party_member
# Item 1033: Tranquility when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(740) and ready(740) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 740
# Item 1033: pre-Rejuvenation: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(774) and ready(774) -> cast 774 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(774))
# Item 1033: top off with Regrowth the member projected below 50 percent.
when knows(8936) and ready(8936) and target_projected_hp_pct <= 49 -> cast 8936 party_member
# step 2: 774 Rejuvenation
when knows(774) and self_level >= 10 and ready(774) and not target_aura(774) and target_hp_pct <= 88 -> cast 774 party_member
# step 3: 33763 Lifebloom
when knows(33763) and self_level >= 21 and ready(33763) and not target_aura(33763) and target_hp_pct <= 85 -> cast 33763 party_member
# step 3b (item 207): Wild Growth - the AoE HoT, 3+ party members at <= 80%.
when knows(48438) and self_level >= 10 and ready(48438) and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 48438 party_member
# step 4: 8936 Regrowth
when knows(8936) and self_level >= 10 and ready(8936) and not target_aura(8936) and target_hp_pct <= 70 -> cast 8936 party_member
# step 5: 18562 Swiftmend
when knows(18562) and self_level >= 11 and ready(18562) and target_hp_pct <= 50 -> cast 18562 party_member
# step 6: 1126 Mark of the Wild
when knows(1126) and self_level >= 9 and ready(1126) and in_combat and not own_aura_up(1126) and not weapon_imbued(1126) and not poison_class_up(1126) and not heal_not_needed(1126) and not dot_still_running(1126) -> cast 1126
# step 7: 1079 Rip
when knows(1079) and self_level >= 21 and ready(1079) and in_combat and not own_aura_up(1079) and not weapon_imbued(1079) and not poison_class_up(1079) and not heal_not_needed(1079) and not dot_still_running(1079) -> cast 1079
# step 8: 22568 Ferocious Bite
when knows(22568) and self_level >= 7 and ready(22568) and in_combat and not own_aura_up(22568) and not weapon_imbued(22568) and not poison_class_up(22568) and not heal_not_needed(22568) and not dot_still_running(22568) -> cast 22568
# step 9: 106830 Thrash
when knows(106830) and self_level >= 10 and ready(106830) and in_combat and not own_aura_up(106830) and not weapon_imbued(106830) and not poison_class_up(106830) and not heal_not_needed(106830) and not dot_still_running(106830) -> cast 106830
# step 10: 106785 Swipe
when knows(106785) and self_level >= 10 and ready(106785) and in_combat and not own_aura_up(106785) and not weapon_imbued(106785) and not poison_class_up(106785) and not heal_not_needed(106785) and not dot_still_running(106785) -> cast 106785
# step 11: 1822 Rake
when knows(1822) and self_level >= 10 and ready(1822) and in_combat and not own_aura_up(1822) and not weapon_imbued(1822) and not poison_class_up(1822) and not heal_not_needed(1822) and not dot_still_running(1822) -> cast 1822
# step 12: 5221 Shred
when knows(5221) and self_level >= 5 and ready(5221) and in_combat and not own_aura_up(5221) and not weapon_imbued(5221) and not poison_class_up(5221) and not heal_not_needed(5221) and not dot_still_running(5221) -> cast 5221
# step 13: 93402 Sunfire
when knows(93402) and self_level >= 23 and ready(93402) and in_combat and not own_aura_up(93402) and not weapon_imbued(93402) and not poison_class_up(93402) and not heal_not_needed(93402) and not dot_still_running(93402) -> cast 93402
# step 14: 8921 Moonfire
when knows(8921) and self_level >= 10 and ready(8921) and in_combat and not own_aura_up(8921) and not weapon_imbued(8921) and not poison_class_up(8921) and not heal_not_needed(8921) and not dot_still_running(8921) -> cast 8921
# step 15: 197626 Starsurge
when knows(197626) and self_level >= 10 and ready(197626) and in_combat and not own_aura_up(197626) and not weapon_imbued(197626) and not poison_class_up(197626) and not heal_not_needed(197626) and not dot_still_running(197626) -> cast 197626
# step 16: 197628 Starfire
when knows(197628) and self_level >= 10 and ready(197628) and in_combat and not own_aura_up(197628) and not weapon_imbued(197628) and not poison_class_up(197628) and not heal_not_needed(197628) and not dot_still_running(197628) -> cast 197628
# step 17: 5176 Wrath
when knows(5176) and self_level >= 10 and ready(5176) and in_combat and not own_aura_up(5176) and not weapon_imbued(5176) and not poison_class_up(5176) and not heal_not_needed(5176) and not dot_still_running(5176) -> cast 5176
