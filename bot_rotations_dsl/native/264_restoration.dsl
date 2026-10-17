strategy native
spec 264
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 12 step(s), 4 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 57994 Wind Shear
when knows(57994) and self_level >= 12 and ready(57994) and victim and in_combat and interruptible_caster -> cast 57994 victim
# step 1: 108271 Astral Shift
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_hp_pct <= 35 -> cast 108271 self
# step 2: 61295 Riptide
when knows(61295) and self_level >= 10 and ready(61295) and not target_aura(61295) and target_hp_pct <= 85 -> cast 61295 party_member
# step 2b (item 207): Chain Heal - the AoE heal, 2+ party members at <= 75%.
when knows(1064) and self_level >= 10 and ready(1064) and count(party_members, hp_pct <= 75) >= 2 and target_hp_pct <= 75 -> cast 1064 party_member
# step 3: 8004 Healing Surge
when knows(8004) and self_level >= 4 and ready(8004) and target_hp_pct <= 60 -> cast 8004 party_member
# step 4: 462854 Skyfury
when knows(462854) and self_level >= 16 and ready(462854) and in_combat and not own_aura_up(462854) and not weapon_imbued(462854) and not poison_class_up(462854) and not heal_not_needed(462854) and not dot_still_running(462854) -> cast 462854
# step 5: 52127 Water Shield
when knows(52127) and self_level >= 12 and ready(52127) and in_combat and not own_aura_up(52127) and not weapon_imbued(52127) and not poison_class_up(52127) and not heal_not_needed(52127) and not dot_still_running(52127) -> cast 52127
# step 6: 382021 Earthliving Weapon
when knows(382021) and self_level >= 10 and ready(382021) and in_combat and not own_aura_up(382021) and not weapon_imbued(382021) and not poison_class_up(382021) and not heal_not_needed(382021) and not dot_still_running(382021) -> cast 382021
# step 7: 457481 Tidecaller's Guard
when knows(457481) and self_level >= 10 and ready(457481) and in_combat and not own_aura_up(457481) and not weapon_imbued(457481) and not poison_class_up(457481) and not heal_not_needed(457481) and not dot_still_running(457481) -> cast 457481
# step 8: 188443 Chain Lightning
when knows(188443) and self_level >= 24 and ready(188443) and in_combat and not own_aura_up(188443) and not weapon_imbued(188443) and not poison_class_up(188443) and not heal_not_needed(188443) and not dot_still_running(188443) -> cast 188443
# step 9: 470411 Flame Shock
when knows(470411) and self_level >= 10 and ready(470411) and in_combat and not own_aura_up(470411) and not weapon_imbued(470411) and not poison_class_up(470411) and not heal_not_needed(470411) and not dot_still_running(470411) -> cast 470411
# step 10: 51505 Lava Burst
when knows(51505) and self_level >= 11 and ready(51505) and in_combat and not own_aura_up(51505) and not weapon_imbued(51505) and not poison_class_up(51505) and not heal_not_needed(51505) and not dot_still_running(51505) -> cast 51505
# step 11: 188196 Lightning Bolt
when knows(188196) and self_level >= 1 and ready(188196) and in_combat and not own_aura_up(188196) and not weapon_imbued(188196) and not poison_class_up(188196) and not heal_not_needed(188196) and not dot_still_running(188196) -> cast 188196
