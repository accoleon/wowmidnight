--
-- Bots (local): ordered combat talent purchases per specialization (roadmap item 178).
--
-- A bot that takes a dungeon role now receives the role's specialization (patch 0123),
-- which teaches the spec's baseline kit - but a retail character also selects a
-- `TraitConfig`, and the nodes bought there are what carry most of a modern kit. The
-- bots had none, so a Protection warrior fought with a tank's stances and none of the
-- talents.
--
-- Compiling one of those trees needs a *priority* list: talent nodes have prerequisites
-- and node groups have point thresholds, so "which node" is only half the answer. Zygor's
-- leveling guides ship exactly that list per specialization (the addon's
-- `TalentAdvisor-Builds.lua`, resolved positionally against its own coordinate data), and
-- `tools/talent-compiler/compile_talents.py` turns it into this table.
--
--   spec_id             the client's `ChrSpecialization` id (73 = warrior Protection,
--                       72 = Fury, ...). Same id space as `bot_rotation` /
--                       `bot_gear_ruleset`, so a spec change needs no translation.
--   step_order          the purchase order, 1..N. One row is *one rank*, so a
--                       three-rank node appears three times, and a hero-talents
--                       `SubTreeSelection` row appears once before the hero nodes it
--                       opens (the core only activates a hero subtree when the config
--                       carries that selection entry).
--   trait_node_id       `TraitNode` row id
--   trait_node_entry_id `TraitNodeEntry` row id
--
-- The runtime (`BotTalentMgr`) replays the list in order, but it never trusts it
-- blindly: every rank is committed only after the core's own
-- `TraitMgr::ValidateConfig` accepts the prefix, so a step whose currency has not
-- unlocked yet (class, spec and hero trees unlock separately while leveling) is skipped
-- this tick and retried when the bot levels. A build the compiler could not map
-- *unambiguously* is not written at all - a partially-resolved tree would be a wrong
-- tree, not an incomplete one.
--
-- The populated rows are derived from licensed addon content and are therefore **not
-- committed**; only this schema is. Fill it with
-- `tools/talent-compiler/import-talents.sh`.
--
CREATE TABLE IF NOT EXISTS `bot_talent_build`
(
  `spec_id`             int unsigned      NOT NULL,
  `step_order`          smallint unsigned NOT NULL,
  `trait_node_id`       int unsigned      NOT NULL,
  `trait_node_entry_id` int unsigned      NOT NULL,
  PRIMARY KEY (`spec_id`, `step_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
