strategy native
spec 264
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

# The raid haste spell at a raid boss (at least 80 M maximum health; raid finder trash and adds stay under 50 M), while the
# bot carries no exhaustion aura: Sated 57724, Exhaustion 57723, Temporal Displacement 80354, Exhaustion 390435,
# Fatigued 264689, Insanity 95809. Only the group's raid haste caster casts it (`lust_caster`: the first of mage, shaman, evoker
# on the map, none while a member is exhausted), so one cast serves the raid.
when knows(2825) and ready(2825) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 2825
when knows(32182) and ready(32182) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 32182

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_shaman.dsl

# step 0: 57994 Wind Shear
when knows(57994) and self_level >= 12 and ready(57994) and victim and in_combat and interruptible_caster -> cast 57994 victim
# step 1: 108271 Astral Shift
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_deadly and not has_aura(108271) -> cast 108271 self
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_hp_pct <= 35 -> cast 108271 self
# Item 1033: Spirit Link Totem when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(98008) and ready(98008) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 98008
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(108280) and ready(108280) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 108280
when knows(98008) and ready(98008) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 98008
# The throughput cooldowns, unclaimed: Healing Tide Totem and Ascendance 114052 on four or more members at 85 percent
# or less in a raid of ten or more; Nature's Swiftness 378081 (the next Healing Surge instant) on a member at 70
# percent or less.
when knows(108280) and ready(108280) and in_combat and group_members >= 10 and count(party_members, hp_pct <= 85) >= 4 -> cast 108280
when knows(114052) and ready(114052) and in_combat and group_members >= 10 and not has_aura(114052) and count(party_members, hp_pct <= 85) >= 4 -> cast 114052 self
when knows(378081) and ready(378081) and in_combat and not has_aura(378081) and count(party_members, hp_pct <= 70) >= 1 -> cast 378081 self
# The healer's dispel (Purify Spirit) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
when knows(77130) and ready(77130) and in_combat and dispel_magic_curse -> cast 77130 dispel_magic_curse
# Item 1033: pre-Riptide: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(61295) and ready(61295) -> cast 61295 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(61295))
# Item 1033: top off with Healing Surge the member projected below 60 percent (item 1125: was 50).
when knows(8004) and ready(8004) and target_projected_hp_pct <= 59 -> cast 8004 party_member
# step 2: 61295 Riptide
when knows(61295) and self_level >= 10 and ready(61295) and not target_aura(61295) and target_hp_pct <= 85 -> cast 61295 party_member
# Healing Rain on the most hurt member with 3+ at 90 percent or less, Healing Stream Totem and Surging Totem on cooldown
# once two members are hurt, Chain Heal from 3 members at 90 percent.
when knows(73920) and ready(73920) and in_combat and self_mana_pct >= 20 and not is_moving and count(party_members, hp_pct <= 90) >= 3 -> cast_at 73920 at lowest_friend
when knows(5394) and ready(5394) and in_combat and self_mana_pct >= 15 and count(party_members, hp_pct <= 95) >= 2 -> cast 5394 self
when knows(444995) and ready(444995) and in_combat and self_mana_pct >= 15 and count(party_members, hp_pct <= 95) >= 2 -> cast 444995 self
when knows(1064) and self_level >= 10 and ready(1064) and count(party_members, hp_pct <= 90) >= 3 and target_hp_pct <= 90 -> cast 1064 party_member
# step 3: 8004 Healing Surge (Healing Wave 77472 for Restoration) - item 1125: the tank under a pack is healed from 80 percent, not 60.
when knows(8004) and self_level >= 4 and ready(8004) and target_hp_pct <= 80 -> cast 8004 party_member
# step 4: 462854 Skyfury
when knows(462854) and self_level >= 16 and ready(462854) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(462854)) and not weapon_imbued(462854) and not poison_class_up(462854) and not heal_not_needed(462854) and not dot_still_running(462854) -> cast 462854
# step 5: 52127 Water Shield
when knows(52127) and self_level >= 12 and ready(52127) and in_combat and not own_aura_up(52127) and not weapon_imbued(52127) and not poison_class_up(52127) and not heal_not_needed(52127) and not dot_still_running(52127) -> cast 52127
# step 6: 382021 Earthliving Weapon
when knows(382021) and self_level >= 10 and ready(382021) and in_combat and not own_aura_up(382021) and not weapon_imbued(382021) and not poison_class_up(382021) and not heal_not_needed(382021) and not dot_still_running(382021) -> cast 382021
# step 7: 457481 Tidecaller's Guard
when knows(457481) and self_level >= 10 and ready(457481) and in_combat and not own_aura_up(457481) and not weapon_imbued(457481) and not poison_class_up(457481) and not heal_not_needed(457481) and not dot_still_running(457481) -> cast 457481
# Item 1125: no damage spell (steps 8-11) while a party member is below 70 percent.
# step 8: 188443 Chain Lightning
when knows(188443) and self_level >= 24 and ready(188443) and in_combat and not own_aura_up(188443) and not weapon_imbued(188443) and not poison_class_up(188443) and not heal_not_needed(188443) and not dot_still_running(188443) and count(party_members, hp_pct < 70) == 0 -> cast 188443
# step 9: 470411 Flame Shock
when knows(470411) and self_level >= 10 and ready(470411) and in_combat and not own_aura_up(470411) and not weapon_imbued(470411) and not poison_class_up(470411) and not heal_not_needed(470411) and not dot_still_running(470411) and count(party_members, hp_pct < 70) == 0 -> cast 470411
# step 10: 51505 Lava Burst
when knows(51505) and self_level >= 11 and ready(51505) and in_combat and not own_aura_up(51505) and not weapon_imbued(51505) and not poison_class_up(51505) and not heal_not_needed(51505) and not dot_still_running(51505) and count(party_members, hp_pct < 70) == 0 -> cast 51505
# step 11: 188196 Lightning Bolt
when knows(188196) and self_level >= 1 and ready(188196) and in_combat and not own_aura_up(188196) and not weapon_imbued(188196) and not poison_class_up(188196) and not heal_not_needed(188196) and not dot_still_running(188196) and count(party_members, hp_pct < 70) == 0 -> cast 188196
