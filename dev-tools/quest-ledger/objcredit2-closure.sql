-- ---------------------------------------------------------------------------
-- objcredit2-closure.sql -- the `objective_no_credit` rows this slice proves are NOT
-- fixable inside this world data, with the proof that says so. DO NOT APPLY LIVE: the
-- parent applies it after review/integration (the fixes of the same slice are in
-- local_sql_fixes/world/2026_09_29_20_world_objective_credit_paths.sql + BotQuestMgr.cpp).
--
-- What each closed row is, and what was proved (all queries run on the slice's clone of
-- the live world DB, 2026-09-28):
--
--   * no quest_objectives row at all, and quest_template.Flags carries
--     QUEST_FLAGS_COMPLETION_EVENT (0x2): the client completes the quest on an event, so
--     there is no objective the controller can move and nothing in this data scripts the
--     event. 26170 Flags 10, 26616 Flags 4194314 (item 119 proved the same row),
--     27200 Flags 1048587.
--   * a spawn-less MONSTER objective whose guide step names nothing runnable (no NPC, no
--     gameobject, no item, and for 27714/27715 partly no coordinate either), with no
--     gameobject within 60 yd of the step's own point that could carry a credit script:
--     25164 (40163 "Intro Cave Defense Controller Bunny" + 40161 "Fathom-Lord Zin'jatar",
--     the Vashj'ir vehicle-cave scene), 27373 (458626/45400 "Fiona's Caravan" - the
--     vehicle the world does spawn as 45423, i.e. the credit is the ride),
--     27516 (263038/45767 "Thordun Hammerblow Quest Credit" - the gryphon flight),
--     27770 (265432/46658 "Nyxondra" - Rhea's scene at the only spot), 27714/27715
--     (255437-255439 / 255419-255422 - the Deathwing vision scenes).
--
-- Left OPEN on purpose (the negative controls / the mechanisms this data *does* name):
--   * every row whose objective has a spawn or a KillCredit carrier - the bot's failure
--     is hunt duration or watchdog, not missing data (see the verdict column of
--     dev-tools/quest-ledger/objcredit2-verdicts.tsv).
--   * 27776 / 26953: the client itself carries the credit spell (88809 -> 46696,
--     83879 -> 44777); the missing piece is a *caster* (a script), not the data.
--   * 27845: the quest item 62517 is in the bot's bags and is used on itself, but spell
--     87293 is a plain APPLY_AURA with no script and no KILL_CREDIT effect - again a
--     script, not a row.
--   * the item-120 families B/C rows (item objectives with no loot row and no
--     creature_questitem carrier): item 120 decided explicitly not to assign
--     ctd.LootID / spell effects for those.
--
-- Trade-off (item 112 documented the same one): a closed *head* row is no longer in the
-- give-up memory (`BotMgr::HasOpenQuestProblem`), so the bot re-attempts the quest on its
-- next route pass and re-records the row once per session. The `detail` below keeps the
-- proof so a later pass can re-open it with the evidence in hand.
-- ---------------------------------------------------------------------------
USE characters;

UPDATE `bot_problematic_quests`
SET `fixed` = 1, `Decision` = 'data_gap'
WHERE `reason` = 'objective_no_credit' AND `fixed` = 0 AND `quest_id` IN (25164, 26170, 26616, 27200, 27373, 27516, 27714, 27715, 27770);

-- One proof line per closed row, appended so a later pass can re-open it with the evidence.
UPDATE `bot_problematic_quests` SET `detail` = CONCAT(IFNULL(`detail`, ''),
  ' | CLASSIFIED (objcredit2, 2026-09-28): ', CASE `quest_id`

  WHEN 25164 THEN 'needs a mechanic this data lacks: objectives 263068/263069 (40163 ''Intro Cave Defense Controller Bunny'', 40161 ''Fathom-Lord Zin''jatar'') have no spawn; the quest is a Vashj''ir vehicle-cave scene -- obj 263068 creature 40163: no spawn, no KillCredit, no summon; obj 263069 creature 40161: no spawn, no KillCredit, no summon | guide step 247 action=turnin npc=0 go=0 item=0 point=Shimmering Expanse 56.02,13.69'

  WHEN 26170 THEN 'needs a mechanic this data lacks: the quest has NO quest_objectives row and Flags carries QUEST_FLAGS_COMPLETION_EVENT (0x2) -- it completes on an event/scene the world does not script --  | guide step 202 action=turnin npc=0 go=0 item=0 point=Blasted Lands 62.3,26.1'

  WHEN 26616 THEN 'needs a mechanic this data lacks: no quest_objectives row and Flags 4194314 carries QUEST_FLAGS_COMPLETION_EVENT -- the quest completes on an event the world does not script (item 119 proved the same row) --  | guide step 163 action=accept npc=0 go=0 item=0 point=Redridge Mountains 26.3,40.1'

  WHEN 27200 THEN 'needs a mechanic this data lacks: no quest_objectives row and Flags 1048587 carries QUEST_FLAGS_COMPLETION_EVENT -- the quest completes on an event the world does not script --  | guide step 40 action=turnin npc=0 go=0 item=0 point=Twilight Highlands 75.96,79.95'

  WHEN 27373 THEN 'needs a mechanic this data lacks: objective 258626 creature 45400 ''Fiona''s Caravan'' has no spawn; the world spawns 45423 ''Fiona''s Caravan'' 22 yd away (the vehicle), so the credit is the vehicle ride (a scene/vehicle script this data does not carry) -- obj 258626 creature 45400: no spawn, no KillCredit, no summon | guide step 40 action=turnin npc=0 go=0 item=0 point=Eastern Plaguelands 34.86,69.15'

  WHEN 27516 THEN 'needs a mechanic this data lacks: objective 263038 creature 45767 ''Thordun Hammerblow Quest Credit'' has no spawn and no KillCredit; the step is the flight the quest scripts (a vehicle/scene) -- obj 263038 creature 45767: no spawn, no KillCredit, no summon | guide step 87 action=turnin npc=0 go=0 item=0 point=Twilight Highlands 79.08,78.29'

  WHEN 27714 THEN 'needs a mechanic this data lacks: spawn-less MONSTER objective, no object named at the step''s own point, no script/summon/spell in the data that delivers it -- obj 255437 creature 47080: no spawn, no KillCredit, no summon; obj 255438 creature 47097: no spawn, no KillCredit, no summon; obj 255439 creature 47103: no spawn, no KillCredit, no summon | guide step 156 action=turnin npc=0 go=0 item=0 point=Badlands 26.28,62.55'

  WHEN 27715 THEN 'needs a mechanic this data lacks: spawn-less MONSTER objective, no object named at the step''s own point, no script/summon/spell in the data that delivers it -- obj 255419 creature 47123: no spawn, 3 KillCredit carrier(s); obj 255420 creature 47178: no spawn, no KillCredit, no summon; obj 255421 creature 47179: no spawn, no KillCredit, no summon; obj 255422 creature 46471: no spawn, no KillCredit, no summon | guide step 164 action=turnin npc=0 go=0 item=0 point=Badlands 26.19,62.45'

  WHEN 27770 THEN 'needs a mechanic this data lacks: objective 265432 creature 46658 ''Nyxondra'' has no spawn; the step is Rhea''s scripted scene at (-6989,-3941) (only a Campfire stands there, no interaction object) -- obj 265432 creature 46658: no spawn, no KillCredit, no summon | guide step 47 action=turnin npc=0 go=0 item=0 point=Badlands 66.4,55.5'

  ELSE 'unclassified' END)
WHERE `reason` = 'objective_no_credit' AND `quest_id` IN (25164, 26170, 26616, 27200, 27373, 27516, 27714, 27715, 27770);

-- Proof of what this closed.
SELECT `quest_id`, `race`, `class`, `fixed`, `Decision`, LEFT(`detail`, 200)
  FROM `bot_problematic_quests`
 WHERE `quest_id` IN (25164, 26170, 26616, 27200, 27373, 27516, 27714, 27715, 27770) AND `reason` = 'objective_no_credit';
