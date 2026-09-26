--
-- World data: the mammoth's and the yak's passengers ride their seats (roadmap item 65).
--
-- Reported live (user, 2026-09-26): on the Traveler's Tundra Mammoth and the Grand Expedition Yak the accessory
-- NPCs spawn but end up on the ground instead of riding, while they *do* despawn on a dismount. Measured the same
-- day:
--
--   32638/32639/32641/32642 (the mammoth NPCs)  run `SmartAI`, one `source_type 0, id 0` row each, event
--                                               **90 = SMART_EVENT_ON_AURA_REMOVED** - that row *is* their
--                                               dismount script (it runs the `source_type 9` bodies
--                                               3263800/3263900/3264100/3264200: set orientation, say, despawn),
--                                               which is why the despawn has always been correct;
--   62821/62822 (the yak NPCs)                  `ainame` empty and **zero** `smart_scripts` rows - no AI at all
--                                               (their despawn comes from `minion = 1`, like the Brutosaur's).
--
-- None of the six had a *boarding* action, so the seat placement came only from the automatic accessory install
-- (`Vehicle::InstallAccessory` -> `Unit::HandleSpellClick`): it seats them server-side - hence the correct despawn -
-- but places them on the ground, which is the reported half.
--
-- The fix is taken from the Brutosaur (roadmap item 63, verified live by the user the same day): a passenger that
-- drives its own seat with `SMART_ACTION_ENTER_VEHICLE (155, seat id)` on `SMART_EVENT_UPDATE (60, 1s)`, targeting
-- `SMART_TARGET_OWNER_OR_SUMMONER (23)` ("every second, enter my summoner's vehicle at seat N"), boards - and is
-- placed - correctly. `Unit::EnterVehicle` is a direct seat, not the `VehicleJoinEvent` path that needs a
-- `SPELL_AURA_CONTROL_VEHICLE`, which is why the Brutosaur worked without one.
--
-- The seats below are each NPC's own `vehicle_template_accessory` seat (32638 -> 1, 32639 -> 2 on vehicle 32633;
-- 32642 -> 1, 32641 -> 2 on 32640; 62821 -> 0, 62822 -> 1 on 62809). `id = 10` is free for all six (their existing
-- rows use id 0). If a mount still shows its passengers misplaced, the fallback is the
-- `SMART_ACTION_EXIT_VEHICLE (157)` -> `ENTER_VEHICLE (155)` pair, which forces a full re-seat.
--
-- `ainame = 'SmartAI'` is only needed for the two yak NPCs; the four mammoth ones already run SmartAI.
--

DELETE FROM `smart_scripts`
 WHERE `source_type` = 0 AND `id` = 10
   AND `entryorguid` IN (32638, 32639, 32641, 32642, 62821, 62822);

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`, `event_chance`,
 `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`, `event_param_string`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`,
 `action_param7`, `action_param_string`, `target_type`, `target_param1`, `target_param2`, `target_param3`,
 `target_param4`, `target_param_string`, `target_x`, `target_y`, `target_z`, `target_o`, `comment`) VALUES
(32638, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Hakmud of Argus - on update - enter the summoner''s vehicle, seat 1 (Traveler''s Tundra Mammoth)'),
(32639, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 2, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Gnimo - on update - enter the summoner''s vehicle, seat 2 (Traveler''s Tundra Mammoth)'),
(32641, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 2, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Drix Blackwrench - on update - enter the summoner''s vehicle, seat 2 (Traveler''s Tundra Mammoth)'),
(32642, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Mojodishu - on update - enter the summoner''s vehicle, seat 1 (Traveler''s Tundra Mammoth)'),
(62821, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 0, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Mystic Birdhat - on update - enter the summoner''s vehicle, seat 0 (Grand Expedition Yak)'),
(62822, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Cousin Slowhands - on update - enter the summoner''s vehicle, seat 1 (Grand Expedition Yak)');

UPDATE `creature_template` SET `ainame` = 'SmartAI' WHERE `entry` IN (62821, 62822);
