-- ---------------------------------------------------------------------------
-- Remove stale "The Ring of Valor" (map 618 / BattlemasterList id 11) data.
--
-- The 12.x (Midnight) client no longer contains arena map 618 nor the
-- BattlemasterList.dbc entry 11. TDB still ships both, which produced these
-- worldserver startup errors on every boot:
--
--   Battleground ID 11 could not be found in BattlemasterList.dbc.
--       The battleground was not created.
--   BattlegroundMgr::LoadBattlegroundScriptTemplate: bad mapid 618!
--       Map doesn't exist or is not a battleground/arena!
--
-- `disables` is not an option here: DisableMgr validates battleground disables
-- against BattlemasterList.dbc and would itself log
--   "Battleground entry 11 from `disables` doesn't exist in dbc, skipped."
-- so the rows have to go.
--
-- NOTE: the *C++* arena_ring_of_valor map-script registration
-- (RegisterBattlegroundMapScript(..., 618)) is compiled into the core and still
-- logs "Invalid BattlegroundMapScript for 618; no such map ID." This SQL cannot
-- silence that one; it is an upstream TrinityCore issue.
--
-- Idempotent (plain DELETE).
-- ---------------------------------------------------------------------------

DELETE FROM `battleground_template` WHERE `ID` = 11;
DELETE FROM `battleground_scripts`  WHERE `MapId` = 618;
