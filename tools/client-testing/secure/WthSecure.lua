-- WowTestHarness secure block (item 560): appended by tools/client-testing/secure/wth-carrier to a
-- loose copy of a Blizzard interface file, so it runs untainted under `launch --mods Interface`.
-- Placeholder until the item 560 follow-up slice lands the dispatcher (.wth do / .wth seval).
WTH_SECURE = { loaded = true, secureAtLoad = issecure() }
