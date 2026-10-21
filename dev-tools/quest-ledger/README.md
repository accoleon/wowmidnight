# dev-tools/quest-ledger

The closure record of the quest-defect triage ledger (`characters.bot_problematic_quests`,
written by the player-bot quest controller; read with `.bots problems`). One file per triage
pass, named for the roadmap item that ran it (`item84-closure.sql`, `item121-closure.sql`,
`acceptrefused-closure.sql`, ...), plus the seeds/facts/evidence the pass measured against.

## Closure convention

* A defect is closed with `fixed = 1` + a `Decision` (see
  `BotMgr::IsKnownProblemDecision`: `not_a_defect`, `bot_gap`, `data_gap`, `route_artifact`,
  `needs_recheck`, `wont_fix`); `fixed = 1` is the *retry switch* the controller reads, so
  closing a row means "try this quest again".
* The verdict goes in the **`proof` column**, never appended to `detail`.
  `detail` is live context and `CHAR_UPS_BOT_PROBLEM` refreshes it on every re-arm; `proof` is
  never written by the writer, and once it is set the writer stops refreshing `detail` too
  (`detail = IF(COALESCE(proof,'') = '', VALUES(detail), detail)` in
  `trinitycore/src/server/database/Database/Implementation/CharacterDatabase.cpp`).
  `occurrences` and `last_seen` keep counting, so a closed row that comes back is visible as a
  regression. Older closed rows keep their proof in `detail`.
* **Never delete rows.** Statements match `fixed = 0` (or guard on `proof`) so re-applying a
  closure file is a no-op.
* A closure file may be written without being applied (the parent applies it after review);
  say which it is in the header.

## Documented negative controls

Some rows are **kept on purpose as controls for the detector itself**: a case the
`reason` key must *not* keep firing on, whose row staying untouched is the evidence.

### quest 26674 `Mistmantle's Revenge` - objective 253786 (`objective_no_credit`)

* Objective 253786 is **MONSTER, creature 315 `Stalvan Mistmantle`**, and 315 has **no spawn
  anywhere** (nor does any `creature_template` name it in `KillCredit1`/`KillCredit2`), so the
  objective is **credited through the controller's own-item path**: 26674's `StartItem` 59363
  `Mistmantle Family Ring` is used on the bot itself for that objective, and the ring's
  on-use 82029 is `SEND_EVENT` → `event_scripts` 25759 = `SCRIPT_COMMAND_KILL_CREDIT` 315
  (added by `local_sql_fixes/world/2026_09_26_11_world_quest_item_objective_credit.sql`).
* Its `objective_no_credit` row is closed (`fixed = 1`, `Decision = 'bot_gap'`, proof in `proof`, `detail`
  untouched; see `item62-closure.sql`): the detector does not fire against a creditable objective.
* **It must never be re-opened as a defect.** What is left is optional fidelity (a real spawn
  for 315 instead of the own-item workaround), not this row.
