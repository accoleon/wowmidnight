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

# step 0: 351338 Quell
when knows(351338) and self_level >= 10 and ready(351338) and victim and in_combat and interruptible_caster -> cast 351338 victim
# step 1: 363916 Obsidian Scales
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_hp_pct <= 35 -> cast 363916 self
# step 2: 366155 Reversion
when knows(366155) and self_level >= 10 and ready(366155) and in_combat and not own_aura_up(366155) and not weapon_imbued(366155) and not poison_class_up(366155) and not heal_not_needed(366155) and not dot_still_running(366155) -> cast 366155
# step 2b (item 207): Dream Breath - the AoE cone heal, 3+ party members at <= 80%.
when knows(355936) and self_level >= 10 and ready(355936) and count(party_members, hp_pct <= 80) >= 3 -> cast 355936
# step 2c (item 207): Emerald Blossom - the AoE HoT, 2+ party members at <= 80%.
when knows(355913) and self_level >= 10 and ready(355913) and count(party_members, hp_pct <= 80) >= 2 and target_hp_pct <= 80 -> cast 355913 party_member
# step 3: 360995 Verdant Embrace
when knows(360995) and self_level >= 10 and ready(360995) and target_hp_pct <= 60 -> cast 360995 party_member
# step 4: 364342 Blessing of the Bronze
when knows(364342) and self_level >= 30 and ready(364342) and in_combat and not own_aura_up(364342) and not weapon_imbued(364342) and not poison_class_up(364342) and not heal_not_needed(364342) and not dot_still_running(364342) -> cast 364342
# step 5: 357208 Fire Breath
when knows(357208) and self_level >= 1 and ready(357208) and in_combat and not own_aura_up(357208) and not weapon_imbued(357208) and not poison_class_up(357208) and not heal_not_needed(357208) and not dot_still_running(357208) -> cast 357208
# step 6: 361469 Living Flame
when knows(361469) and self_level >= 1 and ready(361469) and in_combat and not own_aura_up(361469) and not weapon_imbued(361469) and not poison_class_up(361469) and not heal_not_needed(361469) and not dot_still_running(361469) -> cast 361469
