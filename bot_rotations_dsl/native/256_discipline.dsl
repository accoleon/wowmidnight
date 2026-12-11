strategy native
spec 256
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_priest.dsl

# step 0: 15487 Silence
when knows(15487) and self_level >= 26 and ready(15487) and victim and in_combat and interruptible_caster -> cast 15487 victim
# Power Infusion 10060 (off the global cooldown) on the group's top recent damage dealer that carries no Power Infusion
# from any priest: retail Discipline casts it on cooldown in a raid fight.
when knows(10060) and ready(10060) and in_combat and group_members >= 2 and top_damage_ally(10060) -> cast 10060 top_damage_ally(10060)
# step 1: 19236 Desperate Prayer
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_deadly and not has_aura(19236) -> cast 19236 self
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_hp_pct <= 35 -> cast 19236 self
# Item 1033: Pain Suppression on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(33206) and ready(33206) -> cast 33206 first(party_members, deadly and deadly_by_ability)
# Item 1033: Power Word: Barrier when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(62618) and ready(62618) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 62618
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(62618) and ready(62618) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 62618
# The healer's dispel (Purify) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
# Evangelism 472433: two Power Word: Radiance at 150 percent (spell_pri_evangelism), held for the ramp before planned
# raid damage: an encounter's raid damage window only.
when knows(472433) and ready(472433) and in_combat and group_members >= 5 and raid_cooldown_window -> cast 472433 lowest_ally
when knows(527) and ready(527) and in_combat and dispel_candidate(1) -> cast 527 dispel_candidate(1)
# step 1b: 33206 Pain Suppression
# Item 766: the emergency external on a falling projection - the member whose health 2.5 s ahead is at or below 30 percent.
when knows(33206) and ready(33206) and in_combat and target_projected_hp_pct <= 30 -> cast 33206 party_member
# step 1c: 17 Power Word: Shield before a predicted hit
# Item 1033: no `in_combat` guard - a healer whose tank alone is engaged is not itself in combat. Item 995: the first party member, shield not up, with enemy casts landing within Bot.Heal.LeadMs.Absorb worth 15 percent of its health - the tank about to take a Shadow Bolt, not only the lowest member.
# In a raid (more than five members) only as Void Shield (Master the Darkness 1253591 up): a raid member always has a
# hit landing, and retail raid Discipline casts the plain Power Word: Shield 0.4-2.4 times a minute.
when knows(17) and self_level >= 10 and ready(17) and (group_members <= 5 or has_aura(1253591)) -> cast 17 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(17))
# step 1d: 194509 Power Word: Radiance before a predicted AoE
# Item 995: 3+ party members each with 10 percent of their health landing within Bot.Heal.LeadMs.Heal.
when knows(194509) and self_level >= 10 and ready(194509) and in_combat and group_members <= 5 and count(party_members, incoming_pct(lead_heal) >= 10) >= 3 -> cast 194509 first(party_members, incoming_pct(lead_heal) >= 10)
# Item 1128: Penance on the member projected below 60 percent - the ally Penance (47750) is the strongest and cheapest direct heal Discipline has while leveling, and applies Atonement.
# In a raid (more than five members) the ally Penance is the emergency heal only, at projected 35 percent: retail Discipline
# spends Penance on the enemy (Atonement heals through it) and heals with it a few times a fight.
when knows(47540) and ready(47540) and target_projected_hp_pct <= 59 and (group_members <= 5 or target_projected_hp_pct <= 35) -> cast 47540 party_member
# Item 1033: top off with Flash Heal the member projected below 60 percent (item 1128: was 50; below 40 percent mana only at projected 45).
# In a raid (more than five members) at projected 35 percent, as the ally Penance above: retail raid Discipline casts the
# Flash Heal button (Shadow Mend) a few times a fight and heals through Atonement from its damage spells.
when knows(2061) and ready(2061) and target_projected_hp_pct <= 59 and (self_mana_pct >= 40 or target_projected_hp_pct <= 45) and (group_members <= 5 or target_projected_hp_pct <= 35) -> cast 2061 party_member
# Item 1128: Power Word: Shield keeps Atonement (194384) on the tank once it takes damage, so the damage spells below heal it.
# In a raid (more than five members) the plain shield goes on a tank at 85 percent or less (retail raid Discipline shields
# a tank every 30-50 s); Void Shield takes the tank row whenever Master the Darkness is up.
when knows(17) and ready(17) and has_aura(81749) and (group_members <= 5 or has_aura(1253591)) -> cast 17 first(party_members, role == tank and not has_aura(17) and not has_aura(194384) and (hp_pct <= 95 or incoming_pct(lead_absorb) >= 1))
when knows(17) and ready(17) and in_combat and group_members >= 6 -> cast 17 first(party_members, role == tank and not has_aura(17) and not has_aura(194384) and hp_pct <= 85)
# Atonement first - Power Word: Radiance on the first member without it, then Power Word: Shield on members with
# neither Atonement nor Weakened Soul (6788) - until a few members carry it; the damage rules below then heal through it.
# Power Word: Radiance spreads Atonement on its charges in a party and in a raid (retail raid Discipline casts it outside
# Evangelism every 14-25 s, 3.0-4.5 a minute); Evangelism adds its two casts in the raid damage window. Power Word: Shield
# spreads Atonement only in a party.
when knows(194509) and ready(194509) and in_combat and has_aura(81749) and self_mana_pct >= 30 and count(party_members, has_aura(194384)) < 6 -> cast 194509 first(party_members, not has_aura(194384))
# In a raid Void Shield (Power Word: Shield while Master the Darkness 1253591 is up) spreads Atonement: it shields three
# allies and applies Atonement to each, so it goes out as soon as Master the Darkness is up, on a member without Atonement.
when knows(17) and ready(17) and in_combat and has_aura(81749) and has_aura(1253591) and group_members >= 6 -> cast 17 first(party_members, not has_aura(194384))
when knows(17) and ready(17) and in_combat and has_aura(81749) and self_mana_pct >= 25 and group_members <= 5 and count(party_members, has_aura(194384)) < 10 -> cast 17 first(party_members, not has_aura(194384) and not has_aura(6788))
# step 2: 17 Power Word: Shield
# Item 1128: below 40 percent mana only on a member at 60 percent (the tank's Atonement shield above stays); in a raid
# (more than five members) from 60 percent and only as Void Shield (Master the Darkness 1253591 up): a raid member is
# always at 60 percent, and retail raid Discipline casts the plain Power Word: Shield 0.4-2.4 times a minute.
when knows(17) and self_level >= 10 and ready(17) and not target_aura(17) and target_hp_pct <= 85 and (self_mana_pct >= 40 or target_hp_pct <= 60) and (group_members <= 5 or (target_hp_pct <= 60 and has_aura(1253591))) -> cast 17 party_member
# step 3b (item 207): Power Word: Radiance - the AoE heal, 3+ party members at <= 80%.
# (`knows(194509)` reads the bot's own spellbook: the framework grants no spells, so the rule
# fires only once the bot has learned Power Word: Radiance the way a player does.)
when knows(194509) and self_level >= 10 and ready(194509) and group_members <= 5 and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 194509 party_member
# step 4: 2061 Flash Heal - item 1128: from 70 percent (was 60), the band below which the damage spells stop; below 40 percent mana from 50 percent.
# Not in a raid (more than five members): a member is always at 70 percent there; the projected row above is the raid's.
when knows(2061) and self_level >= 10 and ready(2061) and target_hp_pct <= 70 and (self_mana_pct >= 40 or target_hp_pct <= 50) and group_members <= 5 -> cast 2061 party_member
# step 5: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(21562)) and not weapon_imbued(21562) and not poison_class_up(21562) and not heal_not_needed(21562) and not dot_still_running(21562) -> cast 21562
# In a raid (more than five members) the damage rows ignore the count of members below 40 percent: the raid's heal rows
# answer those at projected 35 percent, and the rest heal through Atonement from these rows.
# Item 1128: no damage spell while a member is below 70 percent; with a hurt member, damage only while Atonement (194384) is on someone (or the bot has no Atonement talent 81749, or is ungrouped). Penance on the enemy before Mind Blast and Smite. Below 40 percent mana no Shadow Word: Pain or Mind Blast: Smite and Penance cost the least.
# In a raid Shadow Word: Pain and Mind Blast keep going down to 10 percent mana: they cost 1.8 and 1.5 percent, retail raid
# Discipline keeps Shadow Word: Pain up the whole fight, and their damage is the Atonement healing.
# step 6: 589 Shadow Word: Pain
when knows(589) and self_level >= 10 and ready(589) and in_combat and not own_aura_up(589) and not weapon_imbued(589) and not poison_class_up(589) and not heal_not_needed(589) and not dot_still_running(589) and (self_mana_pct >= 40 or (group_members >= 6 and self_mana_pct >= 10)) and (group_members >= 6 or count(party_members, hp_pct < 40) <= 2) and (group_members <= 1 or not has_aura(81749) or count(party_members, has_aura(194384)) >= 1 or count(party_members, hp_pct <= 90) == 0) -> cast 589
# step 7: 47540 Penance
when knows(47540) and self_level >= 11 and ready(47540) and victim and in_combat and (group_members >= 6 or count(party_members, hp_pct < 40) <= 2) and (group_members <= 1 or not has_aura(81749) or count(party_members, has_aura(194384)) >= 1 or count(party_members, hp_pct <= 90) == 0) -> cast 47540 victim
# step 8: 8092 Mind Blast
when knows(8092) and self_level >= 10 and ready(8092) and in_combat and not own_aura_up(8092) and not weapon_imbued(8092) and not poison_class_up(8092) and not heal_not_needed(8092) and not dot_still_running(8092) and (self_mana_pct >= 40 or (group_members >= 6 and self_mana_pct >= 10)) and (group_members >= 6 or count(party_members, hp_pct < 40) <= 2) and (group_members <= 1 or not has_aura(81749) or count(party_members, has_aura(194384)) >= 1 or count(party_members, hp_pct <= 90) == 0) -> cast 8092
# step 9: 585 Smite
when knows(585) and self_level >= 1 and ready(585) and in_combat and not own_aura_up(585) and not weapon_imbued(585) and not poison_class_up(585) and not heal_not_needed(585) and not dot_still_running(585) and (group_members >= 6 or count(party_members, hp_pct < 40) <= 2) and (group_members <= 1 or not has_aura(81749) or count(party_members, has_aura(194384)) >= 1 or count(party_members, hp_pct <= 90) == 0) -> cast 585
# step 10: 32379 Shadow Word: Death
when knows(32379) and self_level >= 14 and ready(32379) and in_combat and not own_aura_up(32379) and not weapon_imbued(32379) and not poison_class_up(32379) and not heal_not_needed(32379) and not dot_still_running(32379) and (group_members >= 6 or count(party_members, hp_pct < 40) <= 2) and (group_members <= 1 or not has_aura(81749) or count(party_members, has_aura(194384)) >= 1 or count(party_members, hp_pct <= 90) == 0) -> cast 32379
# step 11: 132157 Holy Nova
when knows(132157) and self_level >= 31 and ready(132157) and in_combat and not own_aura_up(132157) and not weapon_imbued(132157) and not poison_class_up(132157) and not heal_not_needed(132157) and not dot_still_running(132157) and (group_members >= 6 or count(party_members, hp_pct < 40) <= 2) and (group_members <= 1 or not has_aura(81749) or count(party_members, has_aura(194384)) >= 1 or count(party_members, hp_pct <= 90) == 0) -> cast 132157
