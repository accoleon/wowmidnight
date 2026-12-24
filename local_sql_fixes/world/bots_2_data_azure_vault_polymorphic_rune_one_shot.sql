-- THE DEFECT
-- WHAT THIS FILE IMPLEMENTS
-- 2) ONE-SHOT, PER SPAWN: THE PROP IS REMOVED BY THE POLYMORPH IT CAST.
-- The same window's cast is the trigger:
-- * event 83 `SMART_EVENT_ON_SPELL_CAST` (SpellID 386368) fires from
-- `Spell::_cast`, after the spell's effects are applied and
-- SPELL_GO is sent (`Spell.cpp:3923` `caster->AI()->OnSpellCast(...)`,
-- under `if (m_originalCaster)`). It only fires for a cast the rune
-- really made: `SmartScript::ProcessAction` builds no `Spell` at all
-- when its target list is empty, so a window in which nobody was
-- still inside the circle leaves the rune armed for the next entrant.

DELETE FROM `smart_scripts` WHERE (`entryorguid`, `source_type`) IN ((195638, 0), (19563801, 9));
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `event_param1`, `event_param2`, `event_param5`, `action_type`, `action_param1`, `action_param2`, `target_type`, `target_param1`, `comment`) VALUES
(195638, 0, 0, 0, 11, 0, 0, 0, 8, 0, 0, 1, 0, 'Polymorphic Rune - On Spawn/Respawn - Set React State Passive (the trap must never start a fight)'),
(195638, 0, 1, 0, 10, 0, 4, 1, 80, 19563801, 0, 1, 0, 'Polymorphic Rune - Out of combat, a player enters the 4 yd circle (OOC_LOS, hosts only, playerOnly) - start the 1.5 s grace window (a window already running is not restarted)'),
(195638, 0, 2, 0, 83, 386368, 0, 0, 41, 0, 7200, 1, 0, 'Polymorphic Rune - On cast of the polymorph (386368) - remove this spawn for its 7200 s respawn time, so the rune cannot trigger again'),
(19563801, 9, 0, 0, 0, 1500, 1500, 0, 11, 386368, 34, 18, 4, 'Polymorphic Rune - grace window - after the 1.5 s grace, polymorph (386368) every player still within 4 yd');
