-- =====================================================================
-- Roadmap item 171 - The Azure Vault (map 2515): `Polymorphic Rune`
-- (195638) becomes a ONE-SHOT, PER-SPAWN trap with a ~1.5 s per-player
-- grace, instead of the free-running ~3 s pulse item 153 shipped.
--
-- SUPERSEDES `2026_09_27_13_world_azure_vault_polymorphic_rune_trap.sql`
-- for the creature 195638 half only (`Errant Pages` 196205 keeps that
-- file's `NullCreatureAI`; `Cosmetic Barrier Stalker` 196211 stays
-- untouched). Both files DELETE+INSERT the same `smart_scripts` rows, so
-- the later file name (`2026_09_29_00` > `2026_09_27_13`) wins on a fresh
-- DB, and on an updated DB this file's own DELETE removes the item-153
-- rows first. This file owns: source_type 0 / entryorguid 195638 and the
-- action list source_type 9 / entryorguid 19563801.
--
-- THE DEFECT (roadmap item 171)
-- -----------------------------
-- Item 153 armed the trap with a `SMART_EVENT_UPDATE_OOC` (1) event every
-- 1000 ms whose action started the timed action list 19563801
-- (allowOverride 0, so a running list is not restarted). The list waited
-- 3000 ms and cast 386368 on every player within 4 yd. The list finishing
-- consumed nothing, so the next OOC tick armed it again, for ever.
-- MEASURED on slice `runetrap` with the pre-change DB (one bot standing on
-- the rune at (-5279.4, 1043.9, 508.1) map 2515, `Logger.spells` and
-- `Logger.scripts.ai` = 2, Server.log, 2026-09-28, position polls show the
-- bot stayed within 2 yd of the prop the whole time):
--   06:58:58 SMART_ACTION_CAST:: Creature-0-1-2515-0-195638-0000000002 casts spell 386368 on target Player-1-0000000A with castflags 34
--   06:59:05 ... 06:59:12 ... 06:59:19 ... 06:59:25 ... 06:59:28 ...
--   06:59:31 ... 06:59:35 ... 06:59:41  = 9 casts in 43 s from one spawn
-- and the aura was re-applied by that spawn (`Aura: 386368 Effect: 0 put to
-- unit visible auras slot: N`) at :58, :05, :12, :19, :35, :41, expiring
-- (`Aura 386368 now is remove mode 5`) 6 s later each time. The polymorph is
-- 6 s at difficulty 1 (`SpellMisc` DurationIndex 32) and the instance this
-- slice creates is difficulty 1 (measured: cast 07:04:47.313 ->
-- `Aura 386368 now is remove mode 5` 07:04:53.319), so a character inside
-- the circle is re-polymorphed for ever - the user's report.
--
-- WHAT THIS FILE IMPLEMENTS
-- -------------------------
-- 1) A ~1.5 s GRACE ANCHORED TO THE PLAYER'S OWN ENTRY, not to a clock.
--      * event 10 `SMART_EVENT_OOC_LOS` (hostilityMode 0 = hostile,
--        maxDist 4, cooldowns 0/0, playerOnly 1) fires when a player comes
--        within 4 yd of the rune and is in line of sight
--        (`SmartScript.cpp:3412` case `SMART_EVENT_OOC_LOS`:
--        `me->IsWithinDistInMap(unit, range) && me->IsWithinLOSInMap(unit)`
--        plus the hostility and playerOnly tests).
--      * its action 80 `SMART_ACTION_CALL_TIMED_ACTIONLIST` (19563801,
--        timerType 0, allowOverride 0) starts the list, which waits
--        1500 ms and then casts 386368 on `SMART_TARGET_PLAYER_DISTANCE`
--        (18, 4 yd). The delay is `InitTimer`'s `minMaxRepeat.min/max` =
--        event_param1/2 (`SmartScript.cpp:InitTimer`), and the target list
--        is re-resolved AT the cast, so only players still inside the
--        circle when the grace expires are polymorphed and a player who
--        walks out during the 1.5 s is not. allowOverride 0
--        (`SmartScript.cpp:4307`) means extra LOS notifications during the
--        window are ignored, so a player moving inside the circle cannot
--        push the cast out for ever. A second player entering while a
--        window is open shares it and gets 0-1.5 s rather than their own
--        full 1.5 s - SmartAI keeps one action list per creature and has no
--        per-unit timer, so that is the honest limit of the data; a lone
--        character always gets the full ~1.5 s (the old fixed 3 s cycle
--        gave 0-3 s depending on when they stepped in).
--      * the AI sees these LOS notifications even with `REACT_PASSIVE`:
--        `SmartAI::MoveInLineOfSight` (`SmartAI.cpp:435`) runs the script's
--        LOS events before delegating to `CreatureAI::MoveInLineOfSight`,
--        and the passive state only stops the engage there
--        (`CreatureAI.cpp:122-130` tests `REACT_AGGRESSIVE`). Item 153's
--        "never start a fight" row is kept unchanged, and row 0 of this
--        file is that row. MEASURED after the change: zero
--        `AttackerStateUpdate: Creature-0-1-2515-0-195638-... attacked`
--        lines while a bot stood on runes.
--
-- 2) ONE-SHOT, PER SPAWN: THE PROP IS REMOVED BY THE POLYMORPH IT CAST.
--    The same window's cast is the trigger:
--      * event 83 `SMART_EVENT_ON_SPELL_CAST` (SpellID 386368) fires from
--        `Spell::_cast`, after the spell's effects are applied and
--        SPELL_GO is sent (`Spell.cpp:3923` `caster->AI()->OnSpellCast(...)`,
--        under `if (m_originalCaster)`). It only fires for a cast the rune
--        really made: `SmartScript::ProcessAction` builds no `Spell` at all
--        when its target list is empty, so a window in which nobody was
--        still inside the circle leaves the rune armed for the next entrant.
--      * its action 41 `SMART_ACTION_FORCE_DESPAWN` (delay 0 -> 1 ms,
--        forceRespawnTimer 7200) removes the rune from the instance once
--        it has polymorphed someone. 7200 s is not an invented number: all
--        64 `Polymorphic Rune` spawns carry `creature.spawntimesecs` 7200,
--        and passing it explicitly (`e.action.forceDespawn.forceRespawnTimer`,
--        `SmartScript.cpp:1068-1084` -> `Creature::ForcedDespawn`) writes the
--        map's respawn time for that spawn (`Creature::ForcedDespawn` ->
--        `SaveRespawnTime`), which `Creature::LoadFromDB` reads back
--        (`Creature.cpp:1910 m_respawnTime = GetMap()->GetCreatureRespawnTime(m_spawnId)`),
--        so a reloaded grid does not bring the spent rune back. On an
--        instanceable map those respawn times are in-memory only
--        (`Map::SaveRespawnInfoDB` returns early for `Instanceable()`,
--        `Map.cpp:3677`), i.e. a NEW instance/reset has fresh, armed runes -
--        the same "fresh dungeon, fresh traps" a reset gives every prop.
--      * rejected alternative, MEASURED: merely disabling the rune with
--        `SMART_ACTION_SET_EVENT_PHASE` (22) - an arming row setting phase 1
--        on spawn/respawn and the cast event setting phase 2. That variant
--        satisfies the acceptance (one cast, one aura, 1.508-1.770 s grace,
--        no re-trigger over 65 s of standing on the spent rune), but its
--        state lives in the creature instance and the server recreates the
--        spawn: this spawn logged its template aura (`Spell: 386362 added to
--        creature Creature-0-1-2515-0-195638-0000000002`) at 06:58:31,
--        06:58:54, 07:00:31, 07:14:51 and again at 07:15:16 - the last one
--        25 s after its first load, with the player standing on it - and
--        every recreation runs the spawn arming row again. A phase cannot be
--        made durable from data; a despawn's respawn time can
--        (`Creature::ForcedDespawn` -> `SaveRespawnTime`, and
--        `Creature::LoadFromDB` -> `GetMap()->GetCreatureRespawnTime`), and
--        none of the spawns removed by this file was created again.
--
-- 3) 386368 keeps `action_param2` = 34 = SMARTCAST_TRIGGERED (0x02) |
--    SMARTCAST_AURA_NOT_PRESENT (0x20) and the 4 yd radius item 153 chose
--    and documented (the tightest 3D spacing between two rune spawns on
--    the z 343 floor is 8.29 yd, so radius < 4.15 yd keeps circles from
--    overlapping). A rune whose cast is skipped by AURA_NOT_PRESENT - e.g.
--    the player is already polymorphed by another rune - produces no
--    successful cast, so nothing is removed and the trap stays armed.
--
-- NOT HERE: no C++/core change (every event and action above ships in the
-- current binary), no `spell_area`/`spell_script_names` row, no gameobject,
-- creature_template flag/faction or `creature` row change. 195638 keeps its
-- identity, model, cosmetic aura and `REACT_PASSIVE`; only "when does it
-- fire" and "is it still there afterwards" change, and both are now data.
--
-- Idempotent: the two DELETEs remove exactly the rows this file owns
-- (source_type 0 / 195638, source_type 9 / 19563801) before the INSERTs add
-- them back; the AIName UPDATE is an absolute assignment.
-- =====================================================================

-- 195638 needs SmartAI (idempotent, also set by 2026_09_27_13).
UPDATE `creature_template` SET `AIName` = 'SmartAI' WHERE `entry` = 195638;

DELETE FROM `smart_scripts` WHERE `source_type` = 0 AND `entryorguid` = 195638;
DELETE FROM `smart_scripts` WHERE `source_type` = 9 AND `entryorguid` = 19563801;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`, `action_param7`,
 `target_type`, `target_param1`, `target_param2`, `target_param3`, `target_param4`, `comment`) VALUES
-- Never aggro, so never melee - unchanged from item 153.
(195638, 0, 0, 0, '', 11, 0, 100, 0, 0, 0, 0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Polymorphic Rune - On Spawn/Respawn - Set React State Passive (the trap must never start a fight)'),
-- The trigger: the player's own entry into the circle starts the window.
-- Nothing periodic is armed, so an empty circle casts nothing at all.
(195638, 0, 1, 0, '', 10, 0, 100, 0, 0, 4, 0, 0, 1, 80, 19563801, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Polymorphic Rune - Out of combat, a player enters the 4 yd circle (OOC_LOS, hosts only, playerOnly) - start the 1.5 s grace window (a window already running is not restarted)'),
-- The one-shot: only a polymorph this rune really cast removes it, and the
-- removal outlives a grid reload (see the header).
(195638, 0, 2, 0, '', 83, 0, 100, 0, 386368, 0, 0, 0, 0, 41, 0, 7200, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Polymorphic Rune - On cast of the polymorph (386368) - remove this spawn for its 7200 s respawn time, so the rune cannot trigger again'),
-- The window: 1500 ms is the requested per-player grace, then one cast on
-- every player still inside the 4 yd circle (PLAYER_DISTANCE - the target
-- list is re-resolved at the cast, so leaving the circle during the grace
-- saves the player; see the header for why not PLAYER_RANGE).
(19563801, 9, 0, 0, '', 0, 0, 100, 0, 1500, 1500, 0, 0, 0, 11, 386368, 34, 0, 0, 0, 0, 0, 18, 4, 0, 0, 0,
 'Polymorphic Rune - grace window - after the 1.5 s grace, polymorph (386368) every player still within 4 yd');
