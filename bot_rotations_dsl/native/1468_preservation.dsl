strategy native
spec 1468
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 7 step(s), 3 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 351338 Quell
when knows(351338) and self_level >= 10 and ready(351338) and victim and in_combat and interruptible_caster -> cast 351338 victim
# step 1: 363916 Obsidian Scales
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_hp_pct <= 35 -> cast 363916 self
# Item 492: the heal rungs, ported from voidspark/1468_preservation.dsl (same rules, same order).
# Before: Reversion had no target (cast on the bot itself) and Living Flame only hit the victim, so the
# ladder had no steady single-target heal for a party member.
# Time Dilation: the tank at <= 45 percent.
when (((knows(357170) and ready(357170)) and not (not group_tank or group_tank_hp <= 0)) and group_tank_max_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) <= 45 -> cast 357170 group_tank
# Rewind: 3+ members at <= 30 percent.
when (knows(363534) and ready(363534)) and count(party_members, hp_pct <= 30) >= 3 -> cast 363534
# Spiritbloom (empowered): 2+ members at <= 65 percent.
when (knows(367226) and ready(367226)) and count(party_members, hp_pct <= 65) >= 2 -> cast 367226 lowest_friend
# Dream Breath (empowered): 3+ members at <= 80 percent (native's own step 2b, unchanged).
when knows(355936) and self_level >= 10 and ready(355936) and count(party_members, hp_pct <= 80) >= 3 -> cast 355936
# Echo: the lowest member at <= 75 percent, with its 2 Essence in hand (item 515: refused NO_POWER otherwise).
when ((knows(364343) and ready(364343)) and power(19) >= 2) and lowest_friend_hp_pct <= 75 -> cast 364343 lowest_friend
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
