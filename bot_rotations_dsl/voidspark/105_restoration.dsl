strategy voidspark
spec 105
comment Voidspark Apl_Druid_Restoration (spec 105, class 11): imported ladder
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_ladder 1

# Imported from Voidspark's Apl_Druid_Restoration.cpp (spec 105, class 11) by
# `tools/voidspark-compiler --dsl --publish` (31 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Rebirth (battle rez)
when (knows(20484) and ready(20484)) and dead_member_priority(map_id) -> cast 20484 dead_member_priority
# Mark of the Wild
when (knows(1126) and not in_combat) and not has_aura(1126) -> cast 1126 self
# Barkskin (<=50% self)
when ((in_combat and knows(22812)) and ready(22812)) and self_hp_pct <= 50 -> cast 22812
# Renewal (<=35% emergency)
when (((in_combat and knows(108238)) and ready(108238)) and self_hp_pct <= 35) and not ((knows(22812) and ready(22812)) and self_hp_pct > 20) -> cast 108238
# Ironbark (tank <=50%)
when ((knows(102342) and ready(102342)) and not ((not group_tank or group_tank_max_hp <= 0) or group_tank_hp <= 0)) and ((group_tank_hp * 100) / group_tank_max_hp) <= 50 -> cast 102342 group_tank
# Nature's Cure (dispel)
when ((knows(88423) and ready(88423)) and (dispel_target or ((self_dispellable(1) or self_dispellable(2)) or self_dispellable(4)))) and dispel_target -> cast 88423 dispel_target
# Nature's Cure (dispel)
when ((knows(88423) and ready(88423)) and (dispel_target or ((self_dispellable(1) or self_dispellable(2)) or self_dispellable(4)))) and (not dispel_target and ((self_dispellable(1) or self_dispellable(2)) or self_dispellable(4))) -> cast 88423 self
# Remove Corruption (fb)
when (((knows(440015) and ready(440015)) and not (knows(88423) and ready(88423))) and (dispel_curse_poison or (self_dispellable(2) or self_dispellable(4)))) and dispel_curse_poison -> cast 440015 dispel_curse_poison
# Remove Corruption (fb)
when (((knows(440015) and ready(440015)) and not (knows(88423) and ready(88423))) and (dispel_curse_poison or (self_dispellable(2) or self_dispellable(4)))) and (not dispel_curse_poison and (self_dispellable(2) or self_dispellable(4))) -> cast 440015 self
# Soothe (enrage)
when (((in_combat and knows(2908)) and ready(2908)) and victim) and target_dispellable(9) -> cast 2908 victim
# Innervate
when ((((knows(29166) and ready(29166)) and lowest_mana_caster) and (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30)) or ((((knows(29166) and ready(29166)) and lowest_mana_caster) and not (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30)) and (max_power(0) > 0 and power_pct(0) <= 30))) and (lowest_mana_caster and (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30)) -> cast 29166 lowest_mana_ally
# Innervate
when ((((knows(29166) and ready(29166)) and lowest_mana_caster) and (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30)) or ((((knows(29166) and ready(29166)) and lowest_mana_caster) and not (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30)) and (max_power(0) > 0 and power_pct(0) <= 30))) and not lowest_mana_caster -> cast 29166 self
# Tranquility (3+ at <=50%)
when (knows(740) and ready(740)) and count(party_members, hp_pct <= 50) >= 3 -> cast 740
# Flourish (extend HoTs)
when (knows(197721) and ready(197721)) and count(party_members, hp_pct <= 70) >= 3 -> cast 197721
# Convoke the Spirits
when (knows(391528) and ready(391528)) and count(party_members, hp_pct <= 70) >= 2 -> cast 391528 lowest_friend
# Incarnation: Tree of Life
when (knows(33891) and ready(33891)) and count(party_members, hp_pct <= 75) >= 3 -> cast 33891
# Grove Guardians (off-GCD)
when ((in_combat and knows(102693)) and ready(102693)) and (lowest_friend_hp_pct <= 75 or count(party_members, hp_pct <= 80) >= 2) -> cast 102693 lowest_friend
# Cenarion Ward (tank)
when ((knows(102351) and ready(102351)) and not (not group_tank or group_tank_hp <= 0)) and not target_aura(102351) -> cast 102351 group_tank
# Wild Growth (3+ at <=80%)
when (knows(48438) and ready(48438)) and count(party_members, hp_pct <= 80) >= 3 -> cast 48438 lowest_friend
# Efflorescence (maintain)
when (knows(145205) and ready(145205)) and not has_aura(145205) -> cast_at 145205 at self
# Swiftmend (<=50%)
when (knows(18562) and ready(18562)) and lowest_friend_hp_pct <= 50 -> cast 18562 lowest_friend
# Regrowth (<=65%)
when knows(8936) and lowest_friend_hp_pct <= 65 -> cast 8936 lowest_friend
# Adaptive Swarm (<=80%)
when (knows(391888) and ready(391888)) and lowest_friend_hp_pct <= 80 -> cast 391888 lowest_friend
# Lifebloom on tank
when (knows(33763) and (not target_aura(33763) or target_aura_remaining(33763) <= 4500)) and group_tank -> cast 33763 group_tank
# Lifebloom on tank
when (knows(33763) and (not target_aura(33763) or target_aura_remaining(33763) <= 4500)) and not group_tank -> cast 33763 self
# Rejuvenation (refresh)
when (knows(774) and lowest_friend_hp_pct < 95) and (not target_aura(774) or target_aura_remaining(774) <= 3000) -> cast 774 lowest_friend
# Sunfire (filler, group full)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(93402)) and victim) and (not target_aura(93402) or target_aura_remaining(93402) <= 4000) -> cast 93402 victim
# Moonfire (filler)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(8921)) and victim) and (not target_aura(8921) or target_aura_remaining(8921) <= 4000) -> cast 8921 victim
# Wrath (filler)
when ((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(5176)) and victim -> cast 5176 victim
# Idle
when is_alive -> noop
