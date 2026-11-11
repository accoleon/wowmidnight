strategy voidspark
spec 258
comment Voidspark Apl_Priest_Shadow (spec 258, class 5): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Priest_Shadow.cpp (spec 258, class 5) by
# `tools/voidspark-compiler --dsl --publish` (30 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_priest.dsl

# Dispersion (<=30%)
when ((in_combat and knows(47585)) and ready(47585)) and self_hp_pct <= 30 -> cast 47585
# Fade (threat dump)
when ((in_combat and knows(586)) and ready(586)) and attackers >= 2 -> cast 586
# Psychic Scream (panic)
when (knows(8122) and ready(8122)) and (enemies_within(8) >= 2 and self_hp_pct <= 50) -> cast 8122
# Shadow Mend (<=45%)
when (knows(186263) and ready(186263)) and self_hp_pct <= 45 -> cast 186263 self
# Power Word: Shield
when (((knows(17) and ready(17)) and not has_aura(6788)) and not has_aura(17)) and (self_hp_pct <= 75 or (in_combat and self_hp_pct <= 90)) -> cast 17
# Shadowform stance
when knows(232698) and not has_aura(232698) -> cast 232698
# Vampiric Embrace (group heal)
when (((in_combat and knows(15286)) and ready(15286)) and (lowest_hp_on_map(map_id, unknown, 45) and ((lowest_hp_on_map_online and lowest_hp_on_map_max_hp > 0) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 70))) or ((((in_combat and knows(15286)) and ready(15286)) and not lowest_hp_on_map(map_id, unknown, 45)) and self_hp_pct <= 70) -> cast 15286
# Mass Dispel
when ((knows(32375) and ready(32375)) and target_dispellable(1)) and victim_info -> cast_at 32375 at victim
# Mass Dispel
when (knows(32375) and ready(32375)) and target_dispellable(1) -> cast 32375 victim
# Silence (interrupt)
when (knows(15487) and ready(15487)) and kick_target(in_battleground or in_arena, 30) -> cast 15487 kick_target(in_battleground or in_arena, 30)
# Power Infusion (boss)
when ((victim and knows(10060)) and ready(10060)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 10060
# Void Eruption (228361)
when (((victim and knows(228361)) and ready(228361)) and not has_aura(194249)) and power(13) >= 60 -> cast 228361 victim
# Dark Ascension (talent burst)
when ((victim and knows(391109)) and ready(391109)) and not has_aura(194249) -> cast 391109 victim
# Mindbender
when (victim and knows(200174)) and ready(200174) -> cast 200174 victim
# Shadowfiend
when (victim and knows(34433)) and ready(34433) -> cast 34433 victim
# Shadow Word: Death (execute)
when ((victim and knows(32379)) and ready(32379)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 32379 victim
# Devouring Plague (50 ins)
when (((victim and knows(369128)) and ready(369128)) and power(13) >= 50) and (not target_aura(369128) or target_aura_remaining(369128) <= 3000) -> cast 369128 victim
# Void Bolt (in Voidform)
when ((victim and knows(205448)) and ready(205448)) and has_aura(194249) -> cast 205448 victim
# Vampiric Touch (primary)
when (victim and knows(34914)) and (not target_aura(34914) or target_aura_remaining(34914) <= 3000) -> cast 34914 victim
# SW: Pain (primary refresh)
when (victim and knows(589)) and (not target_aura(589) or target_aura_remaining(589) <= 3000) -> cast 589 victim
# Vampiric Touch (expand)
when (in_combat and knows(34914)) and enemy_without_my_aura(34914, 40) -> cast 34914 enemy_without_my_aura(34914, 40)
# SW: Pain (expand off-target)
when (in_combat and knows(589)) and enemy_without_my_aura(589, 40) -> cast 589 enemy_without_my_aura(589, 40)
# Mind Blast
when (victim and knows(8092)) and ready(8092) -> cast 8092 victim
# Halo
when (victim and knows(120517)) and ready(120517) -> cast 120517
# Divine Star
when ((victim and knows(122121)) and ready(122121)) and victim_info -> cast_at 122121 at victim
# Divine Star
when (victim and knows(122121)) and ready(122121) -> cast 122121
# Mindgames
when (victim and knows(375901)) and ready(375901) -> cast 375901 victim
# Mind Spike (instant filler)
when ((((victim and knows(171852)) and ready(171852)) and is_moving) or ((((victim and knows(171852)) and ready(171852)) and not is_moving) and aoe_preference)) or (((((victim and knows(171852)) and ready(171852)) and not is_moving) and not aoe_preference) and enemies_within(15) >= 3) -> cast 171852 victim
# Mind Flay (channel filler)
when victim and knows(15407) -> cast 15407 victim
# Idle
when is_alive -> noop
