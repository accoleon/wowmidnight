strategy native
spec 105
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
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
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(740) and ready(740) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 740
# Convoke the Spirits 391528 (2 min, 16 druid spells over 4 s: Wild Growth, Swiftmend, Regrowth and Rejuvenation on the injured,
# Moonfire and Wrath on the enemy): the throughput cooldown on the raid's damage, once four members are at or below 85 percent in a
# raid of ten or more, or two at or below 70 percent in a smaller group.
when knows(391528) and ready(391528) and in_combat and ((group_members >= 10 and count(party_members, hp_pct <= 85) >= 4) or (group_members < 10 and count(party_members, hp_pct <= 70) >= 2)) -> cast 391528
# Nature's Swiftness 132158 (1 min): the next Regrowth is instant and heals more. Pressed when a member is at or below 60 percent and
# spent by the Regrowth row after it on the most injured member.
when knows(132158) and ready(132158) and in_combat and not has_aura(132158) and any(party_members, hp_pct <= 60) -> cast 132158 self
when knows(8936) and ready(8936) and has_aura(132158) and target_hp_pct <= 85 -> cast 8936 party_member
# The healer's dispel (Nature's Cure) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
when knows(88423) and ready(88423) and in_combat and dispel_target -> cast 88423 dispel_target
# Item 1130: Swiftmend first on a member projected at or below 45 percent (instant, the largest single heal at level 22).
when knows(18562) and ready(18562) and target_projected_hp_pct <= 45 -> cast 18562 party_member
# With Lifetreading 1217941 (it replaces the Efflorescence button) Efflorescence grows beneath the Lifebloom target, so
# Lifebloom stays on the tank through the fight.
when knows(33763) and knows(1217941) and ready(33763) and in_combat and group_tank and target_aura_remaining(33763) <= 4500 -> cast 33763 group_tank
# Lifebloom is refreshed on the tank only while it is hurt (a full-health refresh was 86 percent overheal).
when knows(33763) and ready(33763) and group_tank and target_hp_pct <= 90 and target_aura_remaining(33763) <= 4500 -> cast 33763 group_tank
# Rejuvenation on the tank only while it is hurt and mana lasts.
when knows(774) and ready(774) and group_tank and target_hp_pct <= 90 and self_mana_pct >= 30 and target_aura_remaining(774) <= 3600 -> cast 774 group_tank
# Wild Growth above every blanket Rejuvenation: 3+ members at 90 percent or less.
when knows(48438) and ready(48438) and in_combat and self_mana_pct >= 20 and count(party_members, hp_pct <= 90) >= 3 and target_hp_pct <= 90 -> cast 48438 party_member
# Efflorescence 145205: a 30 s ground heal under the tank, recast only once the bot's own area is gone
# (no cooldown and no caster aura, so `areatrigger_active` is the only thing that stops a recast every GCD).
when knows(145205) and ready(145205) and in_combat and group_tank and not areatrigger_active(145205) -> cast_at 145205 at group_tank
# Tranquility when 8+ members are at 60 percent or less.
when knows(740) and ready(740) and in_combat and count(party_members, hp_pct <= 60) >= 8 -> cast 740
# Item 1033: pre-Rejuvenation: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(774) and ready(774) and self_mana_pct >= 40 -> cast 774 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(774))
# Item 1130: Regrowth on a member projected at or below 49 percent, below the HoT upkeep rows.
when knows(8936) and ready(8936) and target_projected_hp_pct <= 49 -> cast 8936 party_member
# Item 1130: Swiftmend on cooldown on a member at or below 75 percent.
when knows(18562) and ready(18562) and target_hp_pct <= 75 -> cast 18562 party_member
# Rejuvenation spread to hurt members, only while mana holds above 40 percent.
when knows(774) and ready(774) and in_combat and self_mana_pct >= 40 -> cast 774 first(party_members, hp_pct <= 85 and not has_aura(774))
# Item 1130: Regrowth is the filler on a member projected at or below 85 percent. In a raid (more than five members) a
# member is always that low, so there it is cast on Clearcasting 16870 only: retail raid Restoration spends Regrowth on
# Clearcasting and on the low member, Rejuvenation and Wild Growth do the rest.
when knows(8936) and ready(8936) and target_hp_pct <= 85 and (group_members <= 5 or has_aura(16870)) -> cast 8936 party_member
# step 6: 1126 Mark of the Wild
when knows(1126) and self_level >= 9 and ready(1126) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(1126)) and not weapon_imbued(1126) and not poison_class_up(1126) and not heal_not_needed(1126) and not dot_still_running(1126) -> cast 1126
# step 7: 1079 Rip
when knows(1079) and self_level >= 21 and ready(1079) and in_combat and not own_aura_up(1079) and not weapon_imbued(1079) and not poison_class_up(1079) and not heal_not_needed(1079) and not dot_still_running(1079) and not any(party_members, hp_pct <= 90) -> cast 1079
# step 8: 22568 Ferocious Bite
when knows(22568) and self_level >= 7 and ready(22568) and in_combat and not own_aura_up(22568) and not weapon_imbued(22568) and not poison_class_up(22568) and not heal_not_needed(22568) and not dot_still_running(22568) and not any(party_members, hp_pct <= 90) -> cast 22568
# step 9: 106830 Thrash
when knows(106830) and self_level >= 10 and ready(106830) and in_combat and not own_aura_up(106830) and not weapon_imbued(106830) and not poison_class_up(106830) and not heal_not_needed(106830) and not dot_still_running(106830) and not any(party_members, hp_pct <= 90) -> cast 106830
# step 10: 106785 Swipe
when knows(106785) and self_level >= 10 and ready(106785) and in_combat and not own_aura_up(106785) and not weapon_imbued(106785) and not poison_class_up(106785) and not heal_not_needed(106785) and not dot_still_running(106785) and not any(party_members, hp_pct <= 90) -> cast 106785
# step 11: 1822 Rake
when knows(1822) and self_level >= 10 and ready(1822) and in_combat and not own_aura_up(1822) and not weapon_imbued(1822) and not poison_class_up(1822) and not heal_not_needed(1822) and not dot_still_running(1822) and not any(party_members, hp_pct <= 90) -> cast 1822
# step 12: 5221 Shred
when knows(5221) and self_level >= 5 and ready(5221) and in_combat and not own_aura_up(5221) and not weapon_imbued(5221) and not poison_class_up(5221) and not heal_not_needed(5221) and not dot_still_running(5221) and not any(party_members, hp_pct <= 90) -> cast 5221
# step 13: 93402 Sunfire
when knows(93402) and self_level >= 23 and ready(93402) and in_combat and not own_aura_up(93402) and not weapon_imbued(93402) and not poison_class_up(93402) and not heal_not_needed(93402) and not dot_still_running(93402) and not any(party_members, hp_pct <= 90) -> cast 93402
# step 14: 8921 Moonfire
when knows(8921) and self_level >= 10 and ready(8921) and in_combat and not own_aura_up(8921) and not weapon_imbued(8921) and not poison_class_up(8921) and not heal_not_needed(8921) and not dot_still_running(8921) and not any(party_members, hp_pct <= 90) -> cast 8921
# step 15: 197626 Starsurge
when knows(197626) and self_level >= 10 and ready(197626) and in_combat and not own_aura_up(197626) and not weapon_imbued(197626) and not poison_class_up(197626) and not heal_not_needed(197626) and not dot_still_running(197626) and not any(party_members, hp_pct <= 90) -> cast 197626
# step 16: 197628 Starfire
when knows(197628) and self_level >= 10 and ready(197628) and in_combat and not own_aura_up(197628) and not weapon_imbued(197628) and not poison_class_up(197628) and not heal_not_needed(197628) and not dot_still_running(197628) and not any(party_members, hp_pct <= 90) -> cast 197628
# step 17: 5176 Wrath (item 1130: damage rows only while no member is at or below 90 percent; Wrath in free time restores mana through Master Shapeshifter 289237)
when knows(5176) and self_level >= 10 and ready(5176) and in_combat and not own_aura_up(5176) and not weapon_imbued(5176) and not poison_class_up(5176) and not heal_not_needed(5176) and not dot_still_running(5176) and not any(party_members, hp_pct <= 90) -> cast 5176
