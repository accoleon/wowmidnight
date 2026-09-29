-- The kill steps whose `##<entry>` names a same-named *decoy* spawned on the
-- row's own instance map (the compiler fix in `resolve_dungeon_kill_ids`, from
-- the decision that a kill step whose name matches several same-named spawns on
-- its own map must prefer the scripted / encounter-bound entry).
--
-- Evidence. 2515 step 2 kills `199614 Telash Greywing`. It *is* spawned on 2515,
-- so the phantom rule of 2026_09_29_80 kept it - but it is scenery:
-- `creature_template` gives it no `ScriptName`, `unit_flags` 832
-- (`IMMUNE_TO_PC|IMMUNE_TO_NPC`), the boss's own display model, ~50 yd above the
-- arena (`trinitycore/src/server/scripts/.../azure_vault.h:45-54`). The
-- encounter is 186737: `ScriptName = boss_telash_greywing` and `LootID` 186737.
-- Both are spawned on 2515, so only the templates tell them apart, and
-- `BotDungeonMgr::GuideStepDone` could never see the boss die.
--
-- The rule is a preference order over the candidates - the same-named entries
-- spawned on the row's own map, plus the row's own entry when it spawns there:
-- `ScriptName` first, then `creature_template_difficulty.LootID`, then the spawn
-- nearest the row's own point. A repoint is claimed only when that order names a
-- single entry; two marked candidates, or none, leave the row where it was and
-- are named in `coverage.txt`. Seven rows across three instance maps carry the
-- shape (the row's own entry unscripted and lootless next to one same-named,
-- scripted twin on the same map):
--
--   1651  116494 Mana Devourer   -> 114252 boss_mana_devourer   (2 guides)
--   1862  135357 Lady Waycrest   -> 131545 boss_lady_waycrest
--   1862  135358 Sister Malady   -> 131823 boss_sister_malady
--   1862  135359 Sister Solena   -> 131824 boss_sister_solena
--   1862  135360 Sister Briar    -> 131825 boss_sister_briar
--   2515  199614 Telash Greywing -> 186737 boss_telash_greywing (LootID too)
--
-- The source fix is the compiler: `resolve_dungeon_kill_ids()` in
-- `tools/guide-compiler/compile_guides.py` repoints these rows as it compiles
-- (flagging them `npc_id_decoy`), so the next `import-routes.sh --compile`
-- imports the ids above by itself and every statement here becomes a no-op. This
-- file is the live table's stopgap in the meantime; it is *not* applied by the
-- tooling (the boot updater runs it once, its name being newer than
-- 2026_09_29_80), and each statement is guarded on the row's own identity, so
-- applying it twice affects 0 rows.
--
-- Deliberately not changed:
--   * 2515's other three kill rows (186644 Leymor is itself scripted; 186739
--     Azureblade and 186738 Umbrelskul have no same-named spawn on the map).
--   * the 25 rows whose name has several spawns on the row's own map and no
--     unique marker to prefer one (1862 Gorak Tul, 1007 Lilian Voss, 48 Aku'mai,
--     ...): kept on the entry they had and named in `coverage.txt`, because
--     guessing between two unmarked twins is worse than the id they have.
--   * the rows whose entry spawns on *another* map: a real creature, so they
--     belong to the guide-keying question (roadmap item 219), not this one.

-- Generated from the live table; each guard is the row's own identity.

-- instance map 1651
-- Mana Devourer | step 8 (Return to Karazhan - Upper): 116494 -> 114252
UPDATE `bot_guide_step` SET `npc_id` = 114252
 WHERE `id` = 154003 AND `action` = 'kill' AND `npc_id` = 116494
   AND `instance_map` = 1651 AND `step_order` = 8
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Karazhan\\Return to Karazhan - Upper' AND `npc_name` = 'Mana Devourer';
-- Mana Devourer | step 43 (Return to Karazhan): 116494 -> 114252
UPDATE `bot_guide_step` SET `npc_id` = 114252
 WHERE `id` = 153870 AND `action` = 'kill' AND `npc_id` = 116494
   AND `instance_map` = 1651 AND `step_order` = 43
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Karazhan\\Return to Karazhan' AND `npc_name` = 'Mana Devourer';

-- instance map 1862
-- Sister Briar | step 1: 135360 -> 131825
UPDATE `bot_guide_step` SET `npc_id` = 131825
 WHERE `id` = 152700 AND `action` = 'kill' AND `npc_id` = 135360
   AND `instance_map` = 1862 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Waycrest Manor' AND `npc_name` = 'Sister Briar';
-- Sister Malady | step 1: 135358 -> 131823
UPDATE `bot_guide_step` SET `npc_id` = 131823
 WHERE `id` = 152701 AND `action` = 'kill' AND `npc_id` = 135358
   AND `instance_map` = 1862 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Waycrest Manor' AND `npc_name` = 'Sister Malady';
-- Sister Solena | step 1: 135359 -> 131824
UPDATE `bot_guide_step` SET `npc_id` = 131824
 WHERE `id` = 152702 AND `action` = 'kill' AND `npc_id` = 135359
   AND `instance_map` = 1862 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Waycrest Manor' AND `npc_name` = 'Sister Solena';
-- Lady Waycrest | step 4: 135357 -> 131545
UPDATE `bot_guide_step` SET `npc_id` = 131545
 WHERE `id` = 152727 AND `action` = 'kill' AND `npc_id` = 135357
   AND `instance_map` = 1862 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Waycrest Manor' AND `npc_name` = 'Lady Waycrest';

-- instance map 2515
-- Telash Greywing | step 2: 199614 -> 186737
UPDATE `bot_guide_step` SET `npc_id` = 186737
 WHERE `id` = 167457 AND `action` = 'kill' AND `npc_id` = 199614
   AND `instance_map` = 2515 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Dragonflight Dungeons\\The Azure Vault' AND `npc_name` = 'Telash Greywing';
