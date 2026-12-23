-- Quest 55660 "Time Trials": stop the weekly ACCOUNT auto-push.
-- Every character this server creates receives quest 55660 in
-- `characters.character_queststatus` at login, COMPLETE (`status = 1`) and
-- unrewarded (`endTime = 0`), and it can never be turned in: no
-- `creature_questender` / `gameobject_questender` row exists for it in this
-- world DB or in TDB 1210.26091, so the row sits on the character forever and
-- is indistinguishable from "a COMPLETE quest the bot never turned in"
--.
-- It is not the guide's data, and it is not an unmined ender: 55660 is
-- Tournament Realm / MDI content, not obtainable on a normal realm, and the
-- flag that hands it out is a *client* flag TrinityCore honours on every realm.
-- Evidence, one line per claim (this DB unless marked otherwise):
-- The fix clears AUTO_PUSH only; the rest of the client row (ACCOUNT,
-- REMOVE_ON_WEEKLY_RESET, Flags, objectives, rewards, text) is left exactly as
-- shipped, so a tournament realm that ever wants this quest still has it.
-- Idempotent: the UPDATE is a no-op once the bit is clear (its WHERE clause
-- matches 0 rows). Verified on the slice stack - applied, then applied again:
-- 0 rows changed the second time, FlagsEx 33554560 both times.

UPDATE `quest_template` SET `FlagsEx`=33554560 WHERE `ID`=55660;
