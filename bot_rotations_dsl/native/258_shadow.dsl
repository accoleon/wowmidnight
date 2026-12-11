strategy native
spec 258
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
# step 1: 19236 Desperate Prayer
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_deadly and not has_aura(19236) -> cast 19236 self
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_hp_pct <= 35 -> cast 19236 self
# step 2: 32379 Shadow Word: Death
when knows(32379) and self_level >= 14 and ready(32379) and victim and in_combat and target_hp_pct <= 20 -> cast 32379 victim
# step 3: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(21562)) and not weapon_imbued(21562) and not poison_class_up(21562) and not heal_not_needed(21562) and not dot_still_running(21562) -> cast 21562
# step 4: 232698 Shadowform
when knows(232698) and self_level >= 10 and ready(232698) and in_combat and not own_aura_up(232698) and not weapon_imbued(232698) and not poison_class_up(232698) and not heal_not_needed(232698) and not dot_still_running(232698) -> cast 232698
# step 5: 1227280 Tentacle Slam
when knows(1227280) and self_level >= 10 and ready(1227280) and in_combat and not own_aura_up(1227280) and not weapon_imbued(1227280) and not poison_class_up(1227280) and not heal_not_needed(1227280) and not dot_still_running(1227280) -> cast 1227280
# step 6: 34914 Vampiric Touch
when knows(34914) and self_level >= 10 and ready(34914) and in_combat and not own_aura_up(34914) and not weapon_imbued(34914) and not poison_class_up(34914) and not heal_not_needed(34914) and not dot_still_running(34914) -> cast 34914
# step 7: 589 Shadow Word: Pain
when knows(589) and self_level >= 10 and ready(589) and in_combat and not own_aura_up(589) and not weapon_imbued(589) and not poison_class_up(589) and not heal_not_needed(589) and not dot_still_running(589) -> cast 589
# step 8: 228260 Voidform
when knows(228260) and self_level >= 10 and ready(228260) and in_combat and not own_aura_up(228260) and not weapon_imbued(228260) and not poison_class_up(228260) and not heal_not_needed(228260) and not dot_still_running(228260) -> cast 228260
# step 9: 10060 Power Infusion
when knows(10060) and self_level >= 58 and ready(10060) and in_combat and not own_aura_up(10060) and not weapon_imbued(10060) and not poison_class_up(10060) and not heal_not_needed(10060) and not dot_still_running(10060) -> cast 10060
# step 10: 335467 Shadow Word: Madness
when knows(335467) and self_level >= 10 and ready(335467) and in_combat and not own_aura_up(335467) and not weapon_imbued(335467) and not poison_class_up(335467) and not heal_not_needed(335467) and not dot_still_running(335467) -> cast 335467
# step 11: 120644 Halo
when knows(120644) and self_level >= 10 and ready(120644) and in_combat and not own_aura_up(120644) and not weapon_imbued(120644) and not poison_class_up(120644) and not heal_not_needed(120644) and not dot_still_running(120644) -> cast 120644
# step 12: 8092 Mind Blast
when knows(8092) and self_level >= 10 and ready(8092) and in_combat and not own_aura_up(8092) and not weapon_imbued(8092) and not poison_class_up(8092) and not heal_not_needed(8092) and not dot_still_running(8092) -> cast 8092
# step 13: 263165 Void Torrent
when knows(263165) and self_level >= 10 and ready(263165) and in_combat and not own_aura_up(263165) and not weapon_imbued(263165) and not poison_class_up(263165) and not heal_not_needed(263165) and not dot_still_running(263165) -> cast 263165
# step 14: 15407 Mind Flay
when knows(15407) and self_level >= 10 and ready(15407) and in_combat and not own_aura_up(15407) and not weapon_imbued(15407) and not poison_class_up(15407) and not heal_not_needed(15407) and not dot_still_running(15407) -> cast 15407
