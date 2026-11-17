strategy native
spec 1468
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_evoker.dsl

# step 0: 351338 Quell
when knows(351338) and self_level >= 10 and ready(351338) and victim and in_combat and interruptible_caster -> cast 351338 victim
# step 1: 363916 Obsidian Scales
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_deadly and not has_aura(363916) -> cast 363916 self
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_hp_pct <= 35 -> cast 363916 self
# Item 1033: Time Dilation on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(357170) and ready(357170) -> cast 357170 first(party_members, deadly and deadly_by_ability)
# Item 492: the heal rules, ported from voidspark/1468_preservation.dsl (same rules, same order).
# Before: Reversion had no target (cast on the bot itself) and Living Flame only hit the victim, so the
# rotation had no steady single-target heal for a party member.
# Time Dilation: the tank at <= 45 percent (projected).
# Item 766: the tank's projected health 2.5 s ahead, not its health now.
when knows(357170) and ready(357170) and group_tank and group_tank_hp > 0 and target_projected_hp_pct <= 45 -> cast 357170 group_tank
# Item 1033: Rewind when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(363534) and ready(363534) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 363534
# Item 1033: Zephyr when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(374227) and ready(374227) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 374227
# Rewind: 3+ members at <= 30 percent.
when (knows(363534) and ready(363534)) and count(party_members, hp_pct <= 30) >= 3 -> cast 363534
# Spiritbloom (empowered): 2+ members at <= 65 percent.
when (knows(367226) and ready(367226)) and count(party_members, hp_pct <= 65) >= 2 -> cast 367226 lowest_friend
# Dream Breath (empowered): 3+ members at <= 80 percent (native's own step 2b, unchanged).
when knows(355936) and self_level >= 10 and ready(355936) and count(party_members, hp_pct <= 80) >= 3 -> cast 355936
# Echo: the lowest member at <= 75 percent, with its 2 Essence in hand (item 515: refused NO_POWER otherwise).
when ((knows(364343) and ready(364343)) and power(19) >= 2) and lowest_friend_hp_pct <= 75 -> cast 364343 lowest_friend
# Item 1033: pre-Reversion: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(366155) and ready(366155) -> cast 366155 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(366155))
# Item 1033: top off with Verdant Embrace the member projected below 50 percent.
when knows(360995) and ready(360995) and target_projected_hp_pct <= 49 -> cast 360995 party_member
# Reversion: the HoT on the lowest member below 95 percent, refreshed in its last 3 s.
when (knows(366155) and lowest_friend_hp_pct < 95) and (not target_aura(366155) or target_aura_remaining(366155) <= 3000) -> cast 366155 lowest_friend
# Verdant Embrace: the lowest member at <= 60 percent.
when (knows(360995) and ready(360995)) and lowest_friend_hp_pct <= 60 -> cast 360995 lowest_friend
# Temporal Anomaly: 2+ members at <= 80 percent.
when (knows(373270) and ready(373270)) and count(party_members, hp_pct <= 80) >= 2 -> cast 373270 lowest_friend
# Emerald Blossom: 2+ members at <= 80 percent, with its 3 Essence in hand (item 515).
when ((knows(355913) and ready(355913)) and power(19) >= 3) and count(party_members, hp_pct <= 80) >= 2 -> cast 355913 lowest_friend
# Living Flame as a heal: the lowest member at <= 90 percent.
when knows(361469) and lowest_friend_hp_pct <= 90 -> cast 361469 lowest_friend
# step 4: 364342 Blessing of the Bronze
when knows(364342) and self_level >= 30 and ready(364342) and in_combat and not own_aura_up(364342) and not weapon_imbued(364342) and not poison_class_up(364342) and not heal_not_needed(364342) and not dot_still_running(364342) -> cast 364342
# step 5: 357208 Fire Breath (item 492: damage only while no member is below 92 percent)
when knows(357208) and self_level >= 1 and ready(357208) and in_combat and not own_aura_up(357208) and not weapon_imbued(357208) and not poison_class_up(357208) and not heal_not_needed(357208) and not dot_still_running(357208) and count(party_members, hp_pct <= 92) == 0 -> cast 357208
# step 6: 361469 Living Flame
when knows(361469) and self_level >= 1 and ready(361469) and in_combat and not own_aura_up(361469) and not weapon_imbued(361469) and not poison_class_up(361469) and not heal_not_needed(361469) and not dot_still_running(361469) and count(party_members, hp_pct <= 92) == 0 -> cast 361469
