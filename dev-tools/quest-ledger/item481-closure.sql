-- ---------------------------------------------------------------------------
-- Roadmap item 481 (main session, 2026-10-16): the item-480 turn-in loop on
-- quest 28385 'Oil and Irony' (Felwood). APPLIED to live by the main session
-- (user 2026-10-16: "Closure SQL, I apply it (Recommended)").
--
-- Verdict: bot_gap (not a data defect). The ender is gameobject 207104 'Master
-- Control Pump' (wowhead quest=28385 agrees), spawn 225946 at
-- (6333.04, -1869.49, 433.13) map 1, phase 0 - inside Irontree Cavern, which the
-- quest text places "just below us". The guide's turn-in point (6335, -1866.86) is
-- 3 yd away in 2D but resolves to the surface camp (z ~558: Irontree Chopper /
-- Talonbranch Defender spawns at z 559.4 within 45 yd), so the bot stands 137-138 yd
-- above the pump and never paths into the cave. Follow-up: roadmap item 607.
--
-- `fixed` stays 0 on purpose: `fixed = 1` is the controller's retry switch, and
-- nothing has fixed the navigation yet. Matched by content (quest + reason), guarded
-- on an empty proof, so re-applying is a no-op; no row is deleted.
-- ---------------------------------------------------------------------------

UPDATE bot_problematic_quests
   SET Decision = 'bot_gap',
       proof = 'item 481: ender GO 207104 is in Irontree Cavern at z 433, under the surface camp (z ~558) that the guide point resolves to; the bot finds it 137-138 yd away (vertical) and cannot path in. Not a data defect. Follow-up: roadmap item 607 (cave navigation).'
 WHERE quest_id = 28385
   AND reason = 'turnin_ender_away'
   AND fixed = 0
   AND COALESCE(proof, '') = '';
