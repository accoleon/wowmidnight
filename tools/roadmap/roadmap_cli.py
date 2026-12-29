"""roadmap - the ONE implementation of this repo's roadmap item rules.

``$RUNTIME_ROOT/roadmap/items.sqlite`` (outside git, item 721) is the roadmap's master: ``items`` keyed by the item number (``num INTEGER
PRIMARY KEY``) with a ``priority`` attribute (1 = highest .. 5), and ``item_deps`` - the many-to-many
"waits on" relation between items. The region (open/deferred/done) is a function of the lifecycle and
is never stored, so a lifecycle change can never collide with the order. The CLI prints views of the
master; the mutations are ``add``, ``done``, ``record`` and ``verify`` (delivered -> verified, a batch), each a
single-row write except ``verify``. ``dump`` prints the
canonical JSONL and ``import`` reads it back; ``tools/roadmap/sqlite-textconv`` (the ``diff.sqlite.textconv``
driver ``setup-git`` installs) renders the master's old git blobs until the item-721 history rewrite.

Vocabulary (closed sets - see docs/roadmap-format.md):

  lifecycle  open | in-progress | integrating | integrated | promoting | parked | deferred | delivered |
             verifying | waiting | auto-verify-failed | verified | closed | gap
             (the work stages are set by the tools - `work on N`, framework integrate/promote --item;
             delivered = deployed to live; verified = the delivered item confirmed working, the end state)
  priority   1 | 2 | 3 | 4 | 5               (1 = highest; ties ordered by num)
  region     open | deferred | done          (derived from lifecycle, not stored)

The status cell is the lifecycle word alone; the `waits` column names each dependency that is not yet
delivered/verified/closed/gap.

Commands:

  list      the open items by priority (default: the open region less parked); within a priority the
            ready items precede the waiting ones, then by num; every cell is capped at --width
            characters (default 120) so the table stays an index - `show` carries the text
  search    every record whose id/aliases/qualifier/what/delivered/artifact matches a regex, across
            ALL regions
  show      one record, all fields, its newest notes and active decisions, oldest first (--full: every note; or --fields a,b; no cell cap unless --width is given)
  ids       one line per record: num, lifecycle, priority - the cheapest complete index
  add       mint a new item (the one create verb): --num (default next-id), --qualifier, --lifecycle
            (default open), --priority (default 3), --depends-on, --note, --what,
            --evidence, --artifact, --date (default today), --pointer (default —); refuses a record
            that would introduce new findings
  done      mark a record delivered in the master
  verify    delivered -> verified for N.. (all or nothing; --force, -m note; no usage segment)
  record    update ONE existing record by num/alias without hand-editing the master (--lifecycle,
            --priority, --depends-on/--no-depends-on, --note [--note-by human|session|queue] (appends to the
            item's note history) / --supersede-note ID[,ID] / --clear-note (retire, never delete),
            --evidence/--append-evidence/--clear-evidence, --qualifier, --what, --artifact,
            --pointer, --date); every record rewrites the item's usage segment (--no-usage: not)
  import    replace the master from a canonical JSONL stream (migration / recovery)
  dump      the master as canonical JSONL (the pre-migration format; also the git textconv)
  setup-git install the `diff.sqlite.textconv` git driver so the master's OLD git blobs diff as JSONL
            (until the item-721 history rewrite: the master is no longer tracked)
  log       `log N [--limit K]`: item N's item_events (one row per changed field), newest write first
  backup    an online sqlite backup to $RUNTIME_ROOT/roadmap/backups/ (keeps 48 hourly + 14 daily);
            --install|--uninstall|--status: the hourly systemd --user timer wow-roadmap-backup.timer
  restore   `restore <stamp> [--dry-run]`: back up the current master, then restore that backup
  relocate  the item-721 cutover: the main checkout's tracked master + bots.bundle -> the runtime dir
  check     validate the master (exit 1 on findings)
  next-id   the next free item number
  stats     counts per region/lifecycle
  vocab     the closed vocabulary (lifecycle enum, record fields, table columns) as data -
            the cheap read that lets docs/roadmap-format.md carry only the rationale
  vplan     `vplan show|set|check|log <num>` (item_verify_plans/_runs, schema 11): the live-verification plan
            (steps, commands, expected, verdict auto|human); an auto item enters `verifying` instead of delivered;
            `verify N --auto|--fail -m` records the attempt; `vplan set|check` EXPLAIN the plan's `observe <t> db` SELECTs on live
            and warn (never refuse) on a mysql error (`--no-dry-run` skips)
  prompt-context  the UserPromptSubmit hook line (stdin JSON): `[roadmap] item N: …` when the prompt names one open
            item; `work on N` claims it (open -> in-progress) and sets the session title `Item N: <what>` (JSON output)
  run       `run add <num> --route R …` / `run list [<num>]` / `run acceptance <num> pass|fail|not-run` /
            `run status <num>`: per-run cost + wall-clock facts (item_runs) and the runs' acceptance (item_acceptance);
            status = run count + the newest acceptance row
  cost      `cost [<num>] [--by-route|--by-agent]`: item_cost / route_cost / agent_cost (usd_api, time, $/h)
  migrate   upgrade an older master to the current schema in place (any write does it too)

Display. `--fields a,b` projects columns - id, status, lifecycle, region, num, priority, depends_on,
aliases, note (the newest active note), notes, qualifier, what, delivered, artifact, L, date (aliases: `#` = id, `pointer` =
L); `--fields all` is every column. `--brief` = `--fields id,status,what,L`. `--width N` caps each cell
at N characters (0 = no cap), `--full` = `--width 0`. `--json` in `list`/`search` defaults to a compact
projection (num, lifecycle, priority, depends_on, region) with `--fields all` for every
record field; `show --json`
keeps every field. So the cheap reads are `list --brief`, `list --fields id,status,L`, `ids`, and
`search <re> --brief`, while `show <key> --fields what` is the one-record view.

Pointers. `L<n>` is line n of the frozen open-index archive and `D<n>` line n of the frozen delivered-index
archive (`vocab` prints the archive paths). `check` resolves each one where its archive is present: the line must exist and must name the item (its own row,
or a backticked mention - a decision-prose line names several items). `show` prints the archive beside the
token. A tree without the archives checks the pointer's shape only, so the slices and the fixtures are not
gated on them.

The master (item 721). It is NOT in git: one file, $RUNTIME_ROOT/roadmap/items.sqlite (RUNTIME_ROOT as in
tools/stack/runtime-trees.sh; `--where` prints it), shared by the main checkout and every linked worktree.
Resolution: --db > $ROADMAP_DB > <root>/roadmap/items.sqlite when --root/$ROADMAP_ROOT was given (fixtures) >
the runtime file. Every write logs one `item_events` row per changed field (`log N`); `backup` (hourly timer,
`backup --install`) keeps 48 hourly + 14 daily copies and `restore <stamp>` rolls back. From a linked
worktree only `run add` and `run acceptance` may write the shared master.

Exit codes: 0 ok, 1 check found findings, 2 usage / master unreadable.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import signal
import sqlite3
import subprocess
import sys
from datetime import date as _date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import vplan_steps  # noqa: E402   the plan step parser the queue drainer runs with

PROG = "roadmap"

MASTER_REL = "roadmap/items.sqlite"

# The lifecycle carries the work stage, so sessions coordinating through the roadmap see what is in flight:
# open -> in-progress -> integrating -> integrated -> promoting -> delivered -> verified; a stage that does not apply
# is skipped. The session that claims an item (`work on N`) scopes, runs, reviews and lands it.
# Schema 11 (item 611): `verifying` sits between delivered and verified - an item whose latest verification
# plan (item_verify_plans) says `auto` enters it instead of delivered, and the main session runs the plan.
WORK_LIFECYCLES = ("open", "in-progress", "integrating", "integrated", "promoting")
# Schema 17: the dispatch stages are gone; a stored row in one of them maps onto the lifecycle it now is.
LEGACY_LIFECYCLES = {"ready-for-dispatch": "open", "running": "in-progress", "ready-for-review": "in-progress",
                     "reviewing": "in-progress"}
# Schema 14 (item 729): `waiting` is a verifying item with an unsettled dependency - its plan cannot run yet. The
# ITEMS_TRIGGERS move it verifying <-> waiting as its dependencies change; no command sets it.
# Schema 15 (item 739): `auto-verify-failed` is a delivered item whose auto plan failed (`verify --auto --fail`): it
# stays shipped until a person settles it - `verify N` -> verified, `verify N --fail` -> open.
LIFECYCLES = WORK_LIFECYCLES + ("parked", "deferred", "delivered", "verifying", "waiting", "auto-verify-failed",
                                "verified", "closed", "gap")
# delivered stays on the open list until the user verifies it or settles it on purpose (closed/gap): a
# dependency is met only by a SETTLED item, so an item gated on live QA waits for it (user 2026-10-16).
OPEN_LIFECYCLES = WORK_LIFECYCLES + ("parked", "delivered", "verifying", "waiting", "auto-verify-failed")
TERMINAL_LIFECYCLES = ("delivered", "verifying", "waiting", "auto-verify-failed", "verified", "closed", "gap")   # shipped or settled: no more work runs on it
SETTLED_LIFECYCLES = ("verified", "closed", "gap")
TRANSIT_LIFECYCLES = ("integrating", "promoting")   # held by a live process (item_transit); reverted when it dies
LIFECYCLE_FLOW = ("open -> in-progress (`work on N`) -> integrating -> integrated "
                  "(framework integrate --item N) -> promoting -> delivered (framework promote --item N; verifying when the "
                  "item's plan is auto; waiting while it has an unsettled dependency) -> verified (verify N); a failed auto plan -> "
                  "auto-verify-failed -> verified (verify N) | open (verify N --fail)")
VERDICTS = ("auto", "human")   # who can run an item's live verification plan: an agent alone, or the user in a client
VRUN_RESULTS = ("pass", "fail")


def _sql_in(values):
    return "(" + ",".join(f"'{v}'" for v in values) + ")"

# region -> [(column header, record field)] - the fixed five-column shape of each region's row
REGION_COLUMNS = {
    "open": [
        ("#", "id"),
        ("status", "_status"),
        ("what is left", "what"),
        ("delivered so far", "delivered"),
        ("L", "pointer"),
    ],
    "deferred": [
        ("#", "id"),
        ("status", "_status"),
        ("why it is not work", "what"),
        ("delivered so far", "delivered"),
        ("L", "pointer"),
    ],
    "done": [
        ("#", "id"),
        ("status", "_status"),
        ("delivered (verbatim excerpt)", "delivered"),
        ("artifact", "artifact"),
        ("L", "pointer"),
    ],
}

REGION_ORDER = {"open": 0, "deferred": 1, "done": 2}
PRIORITIES = (1, 2, 3, 4, 5)
DEFAULT_PRIORITY = 3

# The record fields `dump` writes and `import` reads, in order. `id` (the display label, str(num)) and
# `region` are derived, so neither is stored nor dumped.
FIELDS = ("num", "qualifier", "aliases", "lifecycle", "priority", "depends_on",
          "what", "delivered", "artifact", "pointer", "date")
TEXT_FIELDS = ("qualifier", "aliases", "what", "delivered", "artifact", "pointer")

# The master's schema (user 2026-10-09: the item number is the key; priority is an attribute, not an
# identity; dependencies are a self-referencing relation). One row per item, so every mutation is a
# single-row write; `region` is a CASE in the view, never a stored column a lifecycle change must
# keep in step; `item_deps` is many-to-many, so an item may wait on several others.
SCHEMA_VERSION = 20   # 20: `item_queue.conf_branch`/`conf_sha` (a slice head's companion conf branch); 19: the append-only item_notes table (`items.note` stays as an unused blank column); 18 (item 1013): the cost views drop the quota percent and the amortized $; 17: the dispatch lifecycles mapped away + item_acceptance; 16 (item 983): `item_dispatch.effort`; 15 (item 739): `auto-verify-failed`; 14 (item 729): `waiting` + the item triggers; 13 (item 720): the item_queue merge queue; 12 (item 721): the append-only item_events log
RUN_PHASES = ("run", "orchestration")
RUN_ROUTES = ("deepseek", "sonnet", "haiku", "opus", "main", "other")   # deepseek: history rows only, no longer writable
NEW_RUN_ROUTES = tuple(r for r in RUN_ROUTES if r != "deepseek")   # `run add --route`
# item_runs columns after num, in dump order (id is a surrogate, renumbered on import)
BRIEF_FIELDS = ("num", "rev", "created_at", "source", "body")
RUN_FIELDS = ("num", "phase", "route", "model", "model_id", "agent", "started_at", "ended_at", "duration_s",
              "tool_calls", "tokens", "cache_read", "cache_create", "usd_api", "pro_5h_pct", "pro_wk_pct", "denials",
              "source", "note")
# item_run_models columns after run_id: one row per model a run used (a run's dump line carries them as `models`)
RUN_MODEL_FIELDS = ("model_id", "input_tokens", "output_tokens", "cache_read", "cache_create", "usd_api")
RUN_FIELDS_7 = ("model_id", "cache_read", "cache_create", "denials")   # the columns schema 7 added
RATE_DEFAULTS = (
    ("pro_usd_per_month", 20.0, "Claude Pro subscription price (USD/month); the amortization base"),
    ("weeks_per_month", 4.345, "365.25/7/12 weeks: a month of Pro spread over the weekly quota window"),
)
COST_AGG = (
    "COALESCE(SUM(duration_s),0) AS total_s, SUM(usd_api) AS usd_api,"
    " CASE WHEN COALESCE(SUM(duration_s),0) > 0 THEN SUM(usd_api) / (SUM(duration_s) / 3600.0) END"
    " AS usd_api_per_hour")
# Schema 3 (item 423): one run fact per row - cost AND time side by side - plus the rates that turn quota
# percent into dollars. Nothing about runs lives on `items`. Schema 2 -> 4 is these statements alone.
# Schema 4 (user 2026-10-09): `agent` names WHO ran it (wow_tooling, wow_slice, main, Explore, ...) beside
# the route (the billing class) and the model id; 3 -> 4 is RUNS_UPGRADE_3 and then these statements.
RUNS_UPGRADE_3 = ("ALTER TABLE item_runs ADD COLUMN agent TEXT NOT NULL DEFAULT ''",)
RUNS_BACKFILL_4 = ("UPDATE item_runs SET agent='main' WHERE route='main' AND agent=''",)
# Schema 18 (item 1013): the cost views carry time and API-equivalent $ only; the pro_*_pct columns and the
# cost_rates table stay as history. Recreated by every upgrade.
COST_VIEWS = (
    "DROP VIEW IF EXISTS item_cost",
    "DROP VIEW IF EXISTS route_cost",
    "DROP VIEW IF EXISTS agent_cost",
    "CREATE VIEW item_cost AS SELECT num, COUNT(*) AS runs,"
    " COALESCE(SUM(CASE WHEN phase='run' THEN duration_s END),0) AS run_s,"
    " COALESCE(SUM(CASE WHEN phase='orchestration' THEN duration_s END),0) AS orch_s,"
    f" {COST_AGG} FROM item_runs GROUP BY num",
    f"CREATE VIEW route_cost AS SELECT route, phase, COUNT(*) AS runs, {COST_AGG}"
    " FROM item_runs GROUP BY route, phase",
    f"CREATE VIEW agent_cost AS SELECT agent, model, phase, COUNT(*) AS runs, {COST_AGG}"
    " FROM item_runs GROUP BY agent, model, phase",
)
RUNS_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_runs ("
    " id INTEGER PRIMARY KEY,"
    " num INTEGER NOT NULL REFERENCES items(num) ON DELETE CASCADE,"
    " phase TEXT NOT NULL CHECK (phase IN ('run','orchestration')),"
    " route TEXT NOT NULL CHECK (route IN ('deepseek','sonnet','haiku','opus','main','other')),"
    " model TEXT NOT NULL DEFAULT '',"
    " model_id TEXT NOT NULL DEFAULT '',"
    " agent TEXT NOT NULL DEFAULT '',"
    " started_at TEXT NOT NULL,"
    " ended_at TEXT,"
    " duration_s INTEGER CHECK (duration_s IS NULL OR duration_s >= 0),"
    " tool_calls INTEGER, tokens INTEGER, cache_read INTEGER, cache_create INTEGER,"
    " usd_api REAL, pro_5h_pct REAL, pro_wk_pct REAL, denials INTEGER,"
    " source TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS item_runs_num ON item_runs(num)",
    "CREATE UNIQUE INDEX IF NOT EXISTS item_runs_source ON item_runs(num, phase, source)"
    " WHERE source <> '' AND source <> 'manual'",
    "CREATE TABLE IF NOT EXISTS cost_rates ("
    " key TEXT PRIMARY KEY, value REAL NOT NULL, note TEXT NOT NULL DEFAULT '')",
    *(f"INSERT OR IGNORE INTO cost_rates (key, value, note) VALUES ('{k}', {v}, '{n}')"
      for k, v, n in RATE_DEFAULTS),
    *COST_VIEWS,
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
# Schema 6 (item 572): the versioned brief a delegated run read; rev is max+1 per item. Unwritten since schema 17
# (nothing is stored as a brief); kept, dumped and imported as history.
BRIEFS_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_briefs ("
    " num INTEGER NOT NULL REFERENCES items(num),"
    " rev INTEGER NOT NULL,"
    " body TEXT NOT NULL,"
    " created_at TEXT NOT NULL,"
    " source TEXT NOT NULL DEFAULT '',"
    " PRIMARY KEY (num, rev))",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
# Schema 7 (item 572): the exact model of a run and its per-model split. `model` stays what was asked for
# (an alias or the agent's default), `model_id` is the id that did the most output; `tokens` stays
# input+output, the cache tokens are their own columns; `denials` counts the tool calls a run was refused.
# Schema 8 (item 574): one dispatch row per item, the state of a background run. Unwritten since schema 17 (nothing
# is dispatched); the table stays so `dump` still prints its history, and `import` reads it back.
DISPATCH_STATES = ("ready", "running", "review", "failed")
DISPATCH_FIELDS = ("num", "state", "brief_rev", "agent", "model", "pid", "pid_start", "log", "worktree",
                   "ready_at", "started_at", "ended_at", "exit_code", "error", "usage_reading", "effort")
DISPATCH_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_dispatch ("
    " num INTEGER PRIMARY KEY REFERENCES items(num),"
    " state TEXT NOT NULL CHECK (state IN ('ready','running','review','failed')),"
    " brief_rev INTEGER NOT NULL, agent TEXT NOT NULL, model TEXT NOT NULL,"
    " pid INTEGER, pid_start INTEGER, log TEXT, worktree TEXT,"
    " ready_at TEXT, started_at TEXT, ended_at TEXT, exit_code INTEGER, error TEXT, usage_reading TEXT, effort TEXT)",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
# Schema 9 (item 602): an item in integrating/promoting is held by the process doing it; the row keeps the
# lifecycle to restore when that process fails or dies (`transit end --fail`, or a read finding the pid gone).
TRANSIT_FIELDS = ("num", "lifecycle", "prev", "pid", "pid_start", "started_at")
TRANSIT_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_transit ("
    " num INTEGER PRIMARY KEY REFERENCES items(num),"
    f" lifecycle TEXT NOT NULL CHECK (lifecycle IN {_sql_in(TRANSIT_LIFECYCLES)}),"
    " prev TEXT NOT NULL, pid INTEGER NOT NULL, pid_start INTEGER, started_at TEXT NOT NULL)",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
ITEMS_TABLE_SQL = (
    "CREATE TABLE {name} ("
    " num INTEGER PRIMARY KEY CHECK (num > 0),"
    " qualifier TEXT NOT NULL DEFAULT '',"
    " aliases TEXT NOT NULL DEFAULT '',"
    f" lifecycle TEXT NOT NULL CHECK (lifecycle IN {_sql_in(LIFECYCLES)}),"
    " priority INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),"
    " note TEXT NOT NULL DEFAULT '',"
    " what TEXT NOT NULL DEFAULT '',"
    " delivered TEXT NOT NULL DEFAULT '',"
    " artifact TEXT NOT NULL DEFAULT '',"
    " pointer TEXT NOT NULL DEFAULT '',"
    " date TEXT)"
)
# Schema 11 (item 611): the live-verification plan per item, versioned (rev = max+1), with the verdict as a column
# so the delivery move reads it without parsing; and one row per verification attempt (pass | fail, who ran it,
# which plan rev, the evidence).
VPLAN_FIELDS = ("num", "rev", "verdict", "created_at", "source", "body")
VRUN_FIELDS = ("num", "at", "result", "runner", "plan_rev", "evidence")
VERIFY_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_verify_plans ("
    " num INTEGER NOT NULL REFERENCES items(num),"
    " rev INTEGER NOT NULL,"
    f" verdict TEXT NOT NULL CHECK (verdict IN {_sql_in(VERDICTS)}),"
    " body TEXT NOT NULL,"
    " created_at TEXT NOT NULL,"
    " source TEXT NOT NULL DEFAULT '',"
    " PRIMARY KEY (num, rev))",
    "CREATE TABLE IF NOT EXISTS item_verify_runs ("
    " id INTEGER PRIMARY KEY,"
    " num INTEGER NOT NULL REFERENCES items(num),"
    " at TEXT NOT NULL,"
    f" result TEXT NOT NULL CHECK (result IN {_sql_in(VRUN_RESULTS)}),"
    " runner TEXT NOT NULL DEFAULT '',"
    " plan_rev INTEGER,"
    " evidence TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS item_verify_runs_num ON item_verify_runs(num)",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
# Schema 17: one row per run's acceptance result (`run acceptance N pass|fail|not-run`, appended by the session or the
# hook that ends a run); `run status` reports the newest, and the queue's approval guard reads it.
ACCEPTANCES = ("pass", "fail", "not-run")
ACCEPTANCE_FIELDS = ("num", "at", "acceptance", "source")
ACCEPTANCE_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_acceptance ("
    " id INTEGER PRIMARY KEY,"
    " num INTEGER NOT NULL REFERENCES items(num),"
    " at TEXT NOT NULL,"
    f" acceptance TEXT NOT NULL CHECK (acceptance IN {_sql_in(ACCEPTANCES)}),"
    " source TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS item_acceptance_num ON item_acceptance(num, id)",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
# Schema 19: an item's notes are an append-only history. `record N --note` appends a row; a row is retired by setting
# `superseded_by` (the id of the entry that replaces it, or 0 for none), never deleted. `items.note` stays as an
# unused blank column so the `records` view and the table-rebuild upgrades keep their shape.
NOTE_AUTHORS = ("human", "session", "queue")
NOTE_FIELDS = ("id", "num", "at", "session", "author", "text", "superseded_by")
NOTES_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_notes ("
    " id INTEGER PRIMARY KEY,"
    " num INTEGER NOT NULL REFERENCES items(num),"
    " at TEXT NOT NULL,"
    " session TEXT NOT NULL DEFAULT '',"
    f" author TEXT NOT NULL CHECK (author IN {_sql_in(NOTE_AUTHORS)}),"
    " text TEXT NOT NULL,"
    " superseded_by INTEGER)",
    "CREATE INDEX IF NOT EXISTS item_notes_num ON item_notes(num, id)",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
RECORDS_VIEW_SQL = (
    "CREATE VIEW records AS"
    " SELECT i.*, CASE"
    " WHEN i.lifecycle = 'deferred' THEN 'deferred'"
    f" WHEN i.lifecycle IN {_sql_in(OPEN_LIFECYCLES)} THEN 'open'"
    " ELSE 'done' END AS region"
    " FROM items i"
)
# 8 -> 9: the new lifecycle CHECK; partial/blocked fold into open (item_deps carries "blocked"), and a dispatch
# row's state becomes the item's lifecycle as schema 17 maps it (ready -> open, running|review|failed -> in-progress).
ITEMS_UPGRADE_9 = (
    "PRAGMA legacy_alter_table = ON",   # the rename must not re-validate the cost views (a partial old master)
    "DROP VIEW IF EXISTS records",
    ITEMS_TABLE_SQL.format(name="items_new"),
    "INSERT INTO items_new (num,qualifier,aliases,lifecycle,priority,note,what,delivered,artifact,pointer,date)"
    " SELECT i.num,i.qualifier,i.aliases,CASE"
    " WHEN i.lifecycle IN ('partial','blocked','open') THEN COALESCE((SELECT CASE d.state"
    " WHEN 'ready' THEN 'open' ELSE 'in-progress' END"
    " FROM item_dispatch d WHERE d.num = i.num), 'open')"
    " ELSE i.lifecycle END,"
    "i.priority,i.note,i.what,i.delivered,i.artifact,i.pointer,i.date FROM items i",
    "DROP TABLE items",
    "ALTER TABLE items_new RENAME TO items",
    "PRAGMA legacy_alter_table = OFF",
    RECORDS_VIEW_SQL,
)
# 10 -> 11, 13 -> 14 and 14 -> 15: the lifecycle CHECK gains `verifying` / `waiting` / `auto-verify-failed`; 16 -> 17:
# it loses the dispatch stages, and a row in one of them maps by LEGACY_LIFECYCLES (ensure_schema maps an item_transit
# `prev` the same way). The other rows copy across unchanged; the triggers on `items` go with the old table and
# ITEMS_TRIGGERS re-creates them.


def _legacy_case(col):
    return ("CASE " + " ".join(f"WHEN {col} = '{old}' THEN '{new}'" for old, new in LEGACY_LIFECYCLES.items())
            + f" ELSE {col} END")


ITEMS_UPGRADE_11 = (
    "PRAGMA legacy_alter_table = ON",
    "DROP VIEW IF EXISTS records",
    ITEMS_TABLE_SQL.format(name="items_new"),
    "INSERT INTO items_new (num,qualifier,aliases,lifecycle,priority,note,what,delivered,artifact,pointer,date)"
    f" SELECT num,qualifier,aliases,{_legacy_case('lifecycle')},priority,note,what,delivered,artifact,pointer,date"
    " FROM items",
    "DROP TABLE items",
    "ALTER TABLE items_new RENAME TO items",
    "PRAGMA legacy_alter_table = OFF",
    RECORDS_VIEW_SQL,
)
RUNS_UPGRADE_7 = tuple(f"ALTER TABLE item_runs ADD COLUMN {c}" for c in (
    "model_id TEXT NOT NULL DEFAULT ''", "cache_read INTEGER", "cache_create INTEGER", "denials INTEGER"))
RUN_MODELS_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_run_models ("
    " run_id INTEGER NOT NULL REFERENCES item_runs(id) ON DELETE CASCADE,"
    " model_id TEXT NOT NULL CHECK (model_id <> ''),"
    " input_tokens INTEGER, output_tokens INTEGER, cache_read INTEGER, cache_create INTEGER, usd_api REAL,"
    " PRIMARY KEY (run_id, model_id))",
    "DROP VIEW IF EXISTS model_cost",
    "CREATE VIEW model_cost AS SELECT m.model_id, r.agent, r.phase, COUNT(*) AS runs,"
    " SUM(m.input_tokens) AS input_tokens, SUM(m.output_tokens) AS output_tokens,"
    " SUM(m.cache_read) AS cache_read, SUM(m.cache_create) AS cache_create, SUM(m.usd_api) AS usd_api"
    " FROM item_run_models m JOIN item_runs r ON r.id = m.run_id GROUP BY m.model_id, r.agent, r.phase",
)
# Schema 14 (item 729): the dependency graph is a DAG and `waiting` is kept true by the database itself. An edge that
# would close a cycle is refused; any change to an item's lifecycle or its dependencies re-derives verifying <->
# waiting for it and for the items that wait on it.
_UNSETTLED_DEP = ("EXISTS (SELECT 1 FROM item_deps d JOIN items x ON x.num = d.depends_on"
                  f" WHERE d.num = items.num AND x.lifecycle NOT IN {_sql_in(SETTLED_LIFECYCLES)})")


def _rederive_waiting(where):
    want = f"CASE WHEN {_UNSETTLED_DEP} THEN 'waiting' ELSE 'verifying' END"
    return (f"UPDATE items SET lifecycle = {want}"
            f" WHERE lifecycle IN ('verifying', 'waiting') AND lifecycle <> {want} AND ({where})")


ITEMS_TRIGGERS = (
    "DROP TRIGGER IF EXISTS item_deps_acyclic",
    "CREATE TRIGGER item_deps_acyclic BEFORE INSERT ON item_deps WHEN EXISTS ("
    " WITH RECURSIVE down(n) AS (SELECT NEW.depends_on UNION SELECT d.depends_on FROM item_deps d"
    " JOIN down ON d.num = down.n) SELECT 1 FROM down WHERE n = NEW.num)"
    " BEGIN SELECT RAISE(ABORT, 'dependency cycle'); END",
    "DROP TRIGGER IF EXISTS items_waiting_insert",
    f"CREATE TRIGGER items_waiting_insert AFTER INSERT ON items BEGIN {_rederive_waiting('num = NEW.num')}; END",
    "DROP TRIGGER IF EXISTS items_waiting_update",
    "CREATE TRIGGER items_waiting_update AFTER UPDATE OF lifecycle ON items BEGIN "
    + _rederive_waiting("num = NEW.num OR num IN (SELECT num FROM item_deps WHERE depends_on = NEW.num)") + "; END",
    "DROP TRIGGER IF EXISTS item_deps_waiting_insert",
    f"CREATE TRIGGER item_deps_waiting_insert AFTER INSERT ON item_deps BEGIN {_rederive_waiting('num = NEW.num')}; END",
    "DROP TRIGGER IF EXISTS item_deps_waiting_delete",
    f"CREATE TRIGGER item_deps_waiting_delete AFTER DELETE ON item_deps BEGIN {_rederive_waiting('num = OLD.num')}; END",
    _rederive_waiting("1"),
)
# `list` order (item 729), one query over the `records` view: region; then, outside `done`, `waiting` rows last
# (not work: read reversed they sit above the work); chain priority = the best priority of the item and of every
# item that waits on it, directly or not; depth = the longest waits-on path below it; num. Only an edge inside one
# region orders anything (a settled dependency is in `done`, a deferred one in `deferred`). Chain priority never
# rises and depth always grows along an edge, so every row lists after what it waits on - except a waiter of a
# `waiting` item, which lists before it.
LIST_ORDER_SQL = (
    "WITH RECURSIVE"
    " edge(num, dep) AS (SELECT d.num, d.depends_on FROM item_deps d JOIN records a ON a.num = d.num"
    "  JOIN records b ON b.num = d.depends_on WHERE a.region = b.region AND a.region <> 'done'),"
    " walk(top, node, len) AS (SELECT num, num, 0 FROM records"
    "  UNION SELECT w.top, e.dep, w.len + 1 FROM walk w JOIN edge e ON e.num = w.node)"
    " SELECT r.num FROM records r ORDER BY"
    " CASE r.region WHEN 'open' THEN 0 WHEN 'deferred' THEN 1 ELSE 2 END,"
    " r.region <> 'done' AND r.lifecycle = 'waiting',"
    " CASE WHEN r.region = 'done' THEN 0 ELSE (SELECT MIN(t.priority) FROM walk w JOIN records t ON t.num = w.top"
    "  WHERE w.node = r.num) END,"
    " CASE WHEN r.region = 'done' THEN 0 ELSE (SELECT MAX(w.len) FROM walk w WHERE w.top = r.num) END,"
    " r.num"
)
SCHEMA_STATEMENTS = (
    "DROP TABLE IF EXISTS item_notes",
    "DROP TABLE IF EXISTS item_acceptance",
    "DROP TABLE IF EXISTS item_verify_runs",
    "DROP TABLE IF EXISTS item_verify_plans",
    "DROP TABLE IF EXISTS item_dispatch",
    "DROP VIEW IF EXISTS model_cost",
    "DROP TABLE IF EXISTS item_run_models",
    "DROP TABLE IF EXISTS item_briefs",
    "DROP VIEW IF EXISTS agent_cost",
    "DROP VIEW IF EXISTS item_cost",
    "DROP VIEW IF EXISTS route_cost",
    "DROP TABLE IF EXISTS item_runs",
    "DROP TABLE IF EXISTS cost_rates",
    "DROP VIEW IF EXISTS records",
    "DROP TABLE IF EXISTS item_deps",
    "DROP TABLE IF EXISTS ordering",
    "DROP TABLE IF EXISTS numbers",
    "DROP TABLE IF EXISTS items",
    ITEMS_TABLE_SQL.format(name="items"),
    "CREATE TABLE item_deps ("
    " num INTEGER NOT NULL REFERENCES items(num) ON DELETE CASCADE,"
    " depends_on INTEGER NOT NULL REFERENCES items(num) ON DELETE RESTRICT,"
    " PRIMARY KEY (num, depends_on),"
    " CHECK (num <> depends_on))",
    "CREATE INDEX item_deps_depends_on ON item_deps(depends_on)",
    RECORDS_VIEW_SQL,
) + RUNS_STATEMENTS + RUN_MODELS_STATEMENTS + BRIEFS_STATEMENTS + DISPATCH_STATEMENTS + TRANSIT_STATEMENTS \
    + VERIFY_STATEMENTS + ACCEPTANCE_STATEMENTS + NOTES_STATEMENTS + ITEMS_TRIGGERS

EXIT_OK, EXIT_FINDINGS, EXIT_USAGE = 0, 1, 2
NOTE_BY_HELP = ("the note's author: human | session | queue (default: session when the environment names a session "
                "id, else human)")

_json = False
_root = "."


def _script_repo_root():
    """The repo root from this script's own path - never cwd.

    ``<root>/tools/roadmap/roadmap`` -> ``<root>``. Resolving from ``__file__`` is what lets the CLI
    run from a nested directory or a slice worktree; the old cwd default failed with
    ``master not found: roadmap/items.sqlite`` anywhere but the root.
    """
    return os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", ".."))
_master_file = None   # `--db`: read this database instead of the resolved master
_explicit_root = False   # `--root`/$ROADMAP_ROOT given: the master is <root>/roadmap/items.sqlite (fixtures)


def main_checkout(start=None):
    """The main checkout: dirname(git-common-dir) of `start` (default: this script's tree), so every linked
    worktree names the same one; the tree itself when it is not a git checkout."""
    start = start or _script_repo_root()
    try:
        out = subprocess.run(["git", "-C", start, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return os.path.dirname(os.path.realpath(out.stdout.strip()))
    except (OSError, subprocess.SubprocessError):
        pass
    return start


def runtime_root():
    """`tools/stack/runtime-trees.sh` `runtime_root`: $RUNTIME_ROOT, else dirname(<main checkout>)/wowmidnight-runtime."""
    return os.environ.get("RUNTIME_ROOT") or os.path.join(os.path.dirname(main_checkout()), "wowmidnight-runtime")


def default_master():
    """The one shared master (item 721): $RUNTIME_ROOT/roadmap/items.sqlite - outside git, the same file from
    the main checkout and from every linked worktree."""
    return os.path.join(runtime_root(), MASTER_REL)


def backup_dir():
    return os.path.join(runtime_root(), "roadmap", "backups")


class UsageError(Exception):
    """Bad invocation -> exit 2."""


def say(text=""):
    print(text, file=sys.stderr if _json else sys.stdout)


def die_usage(msg):
    print(f"{PROG}: {msg}", file=sys.stderr)
    raise SystemExit(EXIT_USAGE)


# ---------------------------------------------------------------- master I/O

def region_of(rec):
    lc = rec["lifecycle"]
    if lc == "deferred":
        return "deferred"
    if lc in OPEN_LIFECYCLES:
        return "open"
    return "done"


def status_cell(rec):
    """The lifecycle word alone (item 602): the note is in `show`, the open dependencies in the `waits` column."""
    return rec["lifecycle"]


def num_runs(nums):
    """[555, 556, 557, 558, 600] -> `#555–558, #600`: consecutive items as one range, so a long waits
    list keeps the `list` table narrow enough to draw as a table (item 584)."""
    runs = []
    for n in sorted(set(nums)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"#{a}" if a == b else f"#{a}–{b}" for a, b in runs)


def waits_cell(rec):
    return num_runs(rec.get("_waits") or []) if region_of(rec) != "done" else ""


def alias_list(rec):
    """`aliases` -> its labels: the legacy keys/ids an item was addressed by before `num` became the
    key (comma-separated, so a label like `2 / 40` survives)."""
    return [a.strip() for a in str(rec.get("aliases") or "").split(",") if a.strip()]


def parse_nums(spec, flag):
    """`12,40` / `#12 #40` -> [12, 40]; anything else is a usage error naming `flag`."""
    out = []
    for tok in re.split(r"[,\s]+", str(spec or "").strip()):
        tok = tok.lstrip("#")
        if not tok:
            continue
        if not tok.isdigit() or int(tok) <= 0:
            raise UsageError(f"{flag}: {tok!r} is not an item number")
        if int(tok) not in out:
            out.append(int(tok))
    return out


def annotate(records):
    """Fill the derived fields every view reads: `id` (str(num)), `_waits` (the dependencies not yet
    settled - verified, closed or gap) and `_blocks` (the items that wait on this one)."""
    by_num = {r["num"]: r for r in records}
    for r in records:
        r["id"] = str(r["num"])
        r["_waits"] = [d for d in r.get("depends_on") or []
                       if d not in by_num or by_num[d]["lifecycle"] not in SETTLED_LIFECYCLES]
        r["_blocks"] = []
    for r in records:
        for d in r.get("depends_on") or []:
            if d in by_num:
                by_num[d]["_blocks"].append(r["num"])
    return records


def slugify(text):
    s = text.strip().lower()
    s = s.replace(" / ", "-").replace("/", "-")
    s = re.sub(r"\(([^)]*)\)", r"-\1", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "item"


# ---------------------------------------------------------------- display
#
# One column map serves the table, `--fields` and `--json`, so a projection cannot drift from the
# table it projects. Cells are capped by `--width` (default 120) in `list`/`search` only: those are
# indexes, and the full text lives in `show` (uncapped) and in the `L<n>` archive. There is no
# separate table artifact: the master is the only artifact.
COLUMNS = {
    "id":        ("#", lambda r: r["id"]),
    "status":    ("status", lambda r: status_cell(r)),
    "lifecycle": ("lifecycle", lambda r: r["lifecycle"]),
    "region":    ("region", lambda r: region_of(r)),
    "num":       ("num", lambda r: r["num"]),
    "priority":  ("P", lambda r: r["priority"]),
    "depends_on": ("waits on", lambda r: list(r.get("depends_on") or [])),
    "aliases":   ("aliases", lambda r: r.get("aliases") or ""),
    "note":      ("note", lambda r: r["note"]),
    "notes":     ("notes", lambda r: note_entries(r)),
    "qualifier": ("qualifier", lambda r: r["qualifier"]),
    "what":      ("what is left", lambda r: r["what"]),
    "delivered": ("delivered so far", lambda r: r["delivered"]),
    "artifact":  ("artifact", lambda r: r["artifact"]),
    "L":         ("L", lambda r: r["pointer"]),
    "date":      ("date", lambda r: r["date"]),
    "waits":     ("waits on", waits_cell),
}
COLUMN_ALIASES = {"#": "id", "pointer": "L", "ptr": "L", "P": "priority", "deps": "depends_on"}
DEFAULT_COLUMNS = ("id", "priority", "status", "waits", "what", "delivered", "L")
BRIEF_COLUMNS = ("id", "priority", "status", "waits", "what", "L")
ACTIVE_LIFECYCLES = WORK_LIFECYCLES + ("delivered", "verifying", "waiting", "auto-verify-failed")   # `list`'s default: the open region without `parked`
DEFAULT_WIDTH = 120
JSON_DEFAULT_COLUMNS = ("num", "lifecycle", "priority", "depends_on", "region")
SEARCH_FIELDS = ("id", "aliases", "qualifier", "what", "delivered", "artifact")
# What a `pointer` addresses: `L<n>` = line n of the open index's archive, `D<n>` = line n of the
# delivered index's archive. Both are the pre-master markdown, frozen at the seed.
ARCHIVE_REL = {
    "L": "docs/history/roadmap-verbatim-2026-09-30.md",
    "D": "docs/history/roadmap-done-verbatim-2026-09-30.md",
}


def column_list():
    names = list(COLUMNS)
    return ", ".join(names) + " (aliases: " + ", ".join(COLUMN_ALIASES) + ")"


def parse_columns(spec, default):
    """`--fields` -> column names. Empty/absent -> `default`; `all` -> `default` too (the full set)."""
    if not spec or not spec.strip():
        return list(default)
    names = []
    for raw in spec.split(","):
        name = COLUMN_ALIASES.get(raw.strip(), raw.strip())
        if not name:
            continue
        if name == "all":
            return list(default)
        if name not in COLUMNS:
            raise UsageError(f"unknown field {raw.strip()!r}; choose from {column_list()}")
        if name not in names:
            names.append(name)
    return names or list(default)


def cell_text(rec, name, width):
    val = COLUMNS[name][1](rec)
    if name == "notes":
        val = " | ".join(note_line({**n, "num": rec["num"]}) for n in val)
    elif isinstance(val, list):
        val = ", ".join(f"#{v}" for v in val)
    if val is None or (isinstance(val, str) and not val.strip()):
        return "—"
    text = str(val)
    if width and len(text) > width:
        text = text[:width].rstrip() + "…"
    return text


def table_lines(recs, cols, width):
    out = ["| " + " | ".join(COLUMNS[c][0] for c in cols) + " |",
           "|" + "|".join("---" for _ in cols) + "|"]
    for r in recs:
        out.append("| " + " | ".join(escape_cell(cell_text(r, c, width)) for c in cols) + " |")
    return out


def resolve_width(args, default=DEFAULT_WIDTH):
    if getattr(args, "full", False):
        return 0
    w = getattr(args, "width", None)
    if w is None:
        return default
    if w < 0:
        raise UsageError("--width must be >= 0 (0 = no cap)")
    return w


def record_columns(args, default=DEFAULT_COLUMNS):
    if getattr(args, "brief", False) and not getattr(args, "fields", None):
        return list(BRIEF_COLUMNS)
    return parse_columns(getattr(args, "fields", None), default)


def emit_table(recs, args, label, default=DEFAULT_COLUMNS):
    cols = record_columns(args, default)   # resolve before the label: a bad --fields must not half-print
    width = resolve_width(args)
    say(label)
    for line in table_lines(recs, cols, width):
        say(line)


def note_entries(rec):
    """The record's notes as the JSON list: {id, at, session, author, text, superseded_by}."""
    return [{k: n.get(k) for k in NOTE_FIELDS if k != "num"} for n in rec.get("notes") or []]


def note_line(n):
    """One note as `show` prints it: `#id YYYY-MM-DD HH:MM author[ session-short]: text`, marked when retired."""
    at = str(n.get("at") or "")[:16].replace("T", " ")
    who = n["author"] + (f" {n['session'][:8]}" if n.get("session") else "")
    sup = n.get("superseded_by")
    mark = "" if sup is None else (f"  (superseded by #{sup})" if sup else "  (retired)")
    return f"#{n['id']} {at} {who}: {n['text']}{mark}"


def json_all(rec):
    """Every stored field plus the derived ones (`id`, `region`, `waits_on`, `blocks`) - not a
    projection."""
    out = {"id": rec["id"]}
    out.update({k: rec.get(k) for k in FIELDS})
    out["note"] = rec.get("note") or ""
    out["notes"] = note_entries(rec)
    out["region"] = region_of(rec)
    out["waits_on"] = list(rec.get("_waits") or [])
    out["blocks"] = list(rec.get("_blocks") or [])
    return out


def emit_json(recs, args, default_columns, legacy):
    """`--fields a,b` projects; `--fields all` and (when default_columns is None) no `--fields` use
    `legacy`, the every-field record shape."""
    spec = (getattr(args, "fields", None) or "").strip()
    if spec == "all" or (not spec and default_columns is None):
        print(json.dumps([legacy(r) for r in recs], ensure_ascii=False, indent=2))
        return
    cols = parse_columns(spec, default_columns)
    print(json.dumps([{c: COLUMNS[c][1](r) for c in cols} for r in recs],
                     ensure_ascii=False, indent=2))


def master_path(root):
    """The master this invocation reads and writes (item 721, the ONE resolution): `--db` > $ROADMAP_DB >
    <root>/roadmap/items.sqlite when --root/$ROADMAP_ROOT was given (fixtures) > $RUNTIME_ROOT/roadmap/items.sqlite."""
    if _master_file:
        return _master_file
    if os.environ.get("ROADMAP_DB"):
        return os.path.abspath(os.environ["ROADMAP_DB"])
    if _explicit_root:
        return os.path.join(root, MASTER_REL)
    return default_master()


def db_path(root):
    return master_path(root)


def connect_db(path, factory=sqlite3.Connection):
    if not os.path.exists(path):
        die_usage(f"master not found: {path} "
                  f"(rebuild it with `roadmap import <file>`, or `roadmap restore <stamp>` from {backup_dir()})")
    con = sqlite3.connect(path, timeout=10, factory=factory)   # busy_timeout 10 s: concurrent writers wait
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = DELETE")   # concurrent writers rely on sqlite's file locking
    return con


# ---------------------------------------------------------------- the event log (schema 12, item 721)
#
# `item_events` is append-only: one row per changed field of every write, taken at the one write chokepoint -
# a connection from `open_rw` snapshots the tracked state when its `with con:` transaction begins (BEGIN
# IMMEDIATE, so no other writer interleaves) and diffs it before the commit. Never updated or deleted from;
# `import` and `restore` keep it.
EVENTS_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_events ("
    " id INTEGER PRIMARY KEY, at TEXT, session TEXT, verb TEXT, item INTEGER,"
    " field TEXT, before TEXT, after TEXT)",
    "CREATE INDEX IF NOT EXISTS item_events_item ON item_events(item, id)",
)
EVENT_FIELDS = ("id", "at", "session", "verb", "item", "field", "before", "after")

# ---------------------------------------------------------------- the merge queue (schema 13, item 720)
# `item_queue`: approved heads waiting to land. Operational state like item_events: no foreign key, never dropped
# by `import`, not in `dump`. States: queued -> landing (a drain took it) -> landed | failed; dropped = withdrawn.
QUEUE_STATES = ("queued", "landing", "landed", "failed", "dropped")
QUEUE_KINDS = ("slice", "repo")   # repo: a branch of this repository (a work/ worktree); slice: the framework clone
QUEUE_KIND_ALIASES = {"tooling": "repo"}   # the kind's name before work/ worktrees; accepted on input, migrated in rows
REPO_BRANCH_PREFIXES = ("work/", "tooling/")   # a repo head's default branch: work/i<N>, else the older tooling/i<N>
QUEUE_FIELDS = ("id", "num", "kind", "branch", "sha", "approved_by", "approved_at", "state", "batch_id", "prev_sha",
                "log", "updated_at", "note", "conf_branch", "conf_sha")
QUEUE_CONF_COLUMNS = ("conf_branch", "conf_sha")   # added at schema 20; '' = the head carries no companion conf branch
QUEUE_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS item_queue ("
    " id INTEGER PRIMARY KEY, num INTEGER NOT NULL,"
    f" kind TEXT NOT NULL CHECK (kind IN {_sql_in(QUEUE_KINDS)}),"
    " branch TEXT NOT NULL, sha TEXT NOT NULL, approved_by TEXT NOT NULL DEFAULT '', approved_at TEXT NOT NULL,"
    f" state TEXT NOT NULL CHECK (state IN {_sql_in(QUEUE_STATES)}),"
    " batch_id TEXT, prev_sha TEXT, log TEXT, updated_at TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',"
    " conf_branch TEXT NOT NULL DEFAULT '', conf_sha TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS item_queue_num ON item_queue(num, id)",
    f"PRAGMA user_version = {SCHEMA_VERSION}",
)
_verb = ""   # the invoking verb (`record`, `run add`, ...), set by main


def env_session():
    """The harness session id the environment carries, else ''."""
    for name in ("ROADMAP_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "PI_SESSION_ID"):
        if os.environ.get(name):
            return os.environ[name]
    return ""


def event_session():
    """The harness session id when the environment carries one, else `pid:<ppid>`."""
    return env_session() or f"pid:{os.getppid()}"


def _upgrade_queue_kinds(con):
    """Rebuild item_queue when its kind CHECK predates `repo` (rows of kind tooling become repo); idempotent."""
    sql = (con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='item_queue'").fetchone() or [""])[0]
    if "'repo'" in (sql or ""):
        return
    con.execute("ALTER TABLE item_queue RENAME TO item_queue_old")
    con.execute("DROP INDEX IF EXISTS item_queue_num")
    for stmt in QUEUE_STATEMENTS:
        con.execute(stmt)
    old = {r[1] for r in con.execute("PRAGMA table_info(item_queue_old)")}
    fields = [f for f in QUEUE_FIELDS if f in old]
    cols = ",".join(fields)
    sel = ",".join("CASE kind WHEN 'tooling' THEN 'repo' ELSE kind END" if f == "kind" else f for f in fields)
    con.execute(f"INSERT INTO item_queue ({cols}) SELECT {sel} FROM item_queue_old")
    con.execute("DROP TABLE item_queue_old")


def _upgrade_queue_conf(con):
    """Add the companion conf columns to an item_queue that predates schema 20; idempotent."""
    have = {r[1] for r in con.execute("PRAGMA table_info(item_queue)")}
    for col in QUEUE_CONF_COLUMNS:
        if col not in have:
            con.execute(f"ALTER TABLE item_queue ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")


def _has_table(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def event_snapshot(con):
    """The tracked state: items (+ depends_on), dispatch rows, the newest brief/plan rev, the run and acceptance ids."""
    snap = {"items": {}, "dispatch": {}, "brief": {}, "vplan": {}, "runs": set(), "acceptance": set(), "notes": {}}
    if _has_table(con, "items"):
        cols = [r[1] for r in con.execute("PRAGMA table_info(items)")]
        for row in con.execute("SELECT * FROM items"):
            snap["items"][row[0]] = {c: row[i] for i, c in enumerate(cols) if c != "num"}
        if _has_table(con, "item_deps"):
            deps = {}
            for num, dep in con.execute("SELECT num, depends_on FROM item_deps ORDER BY num, depends_on"):
                deps.setdefault(num, []).append(str(dep))
            for num, rec in snap["items"].items():
                rec["depends_on"] = ",".join(deps.get(num, []))
    if _has_table(con, "item_dispatch"):
        for row in con.execute("SELECT " + _dispatch_columns(con) + " FROM item_dispatch"):
            snap["dispatch"][row[0]] = dict(zip(DISPATCH_FIELDS[1:], tuple(row)[1:]))
    for key, table in (("brief", "item_briefs"), ("vplan", "item_verify_plans")):
        if _has_table(con, table):
            for num, rev, source in con.execute(
                    f"SELECT num, rev, source FROM {table} t WHERE rev = (SELECT MAX(rev) FROM {table} WHERE num = t.num)"):
                snap[key][num] = (rev, source)
    if _has_table(con, "item_runs"):
        snap["runs"] = {(r[0], r[1], r[2]) for r in con.execute("SELECT id, num, route FROM item_runs")}
    if _has_table(con, "item_notes"):
        snap["notes"] = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
            "SELECT id, num, superseded_by, text FROM item_notes")}
    if _has_table(con, "item_acceptance"):
        snap["acceptance"] = {tuple(r) for r in con.execute("SELECT id, num, acceptance, source FROM item_acceptance")}
    return snap


def _ev(value):
    return None if value is None else str(value)


def event_diff(before, after):
    """(item, field, before, after) for every tracked change between two snapshots."""
    out = []
    for num in sorted(set(before["items"]) | set(after["items"])):
        b, a = before["items"].get(num), after["items"].get(num)
        for field in sorted(set(b or {}) | set(a or {})):
            bv, av = _ev((b or {}).get(field)), _ev((a or {}).get(field))
            if bv != av and not (b is None and av in (None, "")):
                out.append((num, field, bv, av))
    for num in sorted(set(before["dispatch"]) | set(after["dispatch"])):
        b, a = before["dispatch"].get(num), after["dispatch"].get(num)
        if a is None:
            out.append((num, "dispatch.state", _ev(b["state"]), None))
            continue
        for field in DISPATCH_FIELDS[1:]:
            bv, av = _ev((b or {}).get(field)), _ev(a.get(field))
            if bv != av:
                out.append((num, f"dispatch.{field}", bv, av))
    for key in ("brief", "vplan"):
        for num in sorted(set(after[key])):
            b, a = before[key].get(num), after[key][num]
            if b != a:
                out.append((num, key, f"rev {b[0]} ({b[1]})" if b else None, f"rev {a[0]} ({a[1]})"))
    for rid, num, route in sorted(after["runs"] - before["runs"]):
        out.append((num, "run", None, f"run {rid} ({route})"))
    for _aid, num, acceptance, source in sorted(after.get("acceptance", set()) - before.get("acceptance", set())):
        out.append((num, "acceptance", None, f"{acceptance} ({source or '-'})"))
    old_notes = before.get("notes", {})
    for nid, (num, sup, text) in sorted(after.get("notes", {}).items()):
        prev = old_notes.get(nid)
        if prev is None:
            out.append((num, "note", None, text))
        elif prev[1] != sup:
            out.append((num, "note.retired", text, f"superseded by #{sup}" if sup else "retired"))
    return out


def write_events(con, changes):
    at, session = now_ts(), event_session()
    con.executemany("INSERT INTO item_events (at, session, verb, item, field, before, after) VALUES (?,?,?,?,?,?,?)",
                    [(at, session, _verb, num, field, b, a) for num, field, b, a in changes])


class EventConnection(sqlite3.Connection):
    """A write connection whose `with con:` is one IMMEDIATE transaction that logs its own changes."""
    track = False
    _snap = None

    def __enter__(self):
        if self.track and not self.in_transaction:
            self.execute("BEGIN IMMEDIATE")
            self._snap = event_snapshot(self)
        return super().__enter__()

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None and self._snap is not None:
            try:
                write_events(self, event_diff(self._snap, event_snapshot(self)))
            finally:
                self._snap = None
        else:
            self._snap = None
        return super().__exit__(exc_type, exc, tb)


def canonical_records(records):
    """The one normalization both the database writer and `dump` use: every stored field present,
    rows sorted by num - the key, so a dump's line order never moves when a priority or lifecycle
    changes and the git diff of a mutation is that one line."""
    for rec in records:
        for f in FIELDS:
            if f not in rec or rec[f] is None:
                rec[f] = (DEFAULT_PRIORITY if f == "priority" else [] if f == "depends_on"
                          else None if f in ("num", "date") else "")
    return sorted(records, key=lambda r: r["num"] if isinstance(r["num"], int) else 0)


def run_sort_key(r):
    return (r["num"], r.get("started_at") or "", r.get("phase") or "", r.get("source") or "")


def jsonl_text(records, runs=(), rates=(), briefs=(), dispatch=(), vplans=(), vruns=(), accepts=(), notes=()):
    """The canonical JSONL: one record per line in `FIELDS` order, sorted by num - `dump`'s output and
    the git textconv. Schema 3 appends the run facts and the cost rates as extra kinds AFTER the items
    (`{"kind":"run",...}` sorted by num/started_at/phase/source, then `{"kind":"rate",...}` by key), so an
    item line never changes shape and a run's diff is its own line. The item notes are `{"kind":"note",...}` lines
    sorted by id, right after the items."""
    lines = [json.dumps({k: rec.get(k) for k in FIELDS}, ensure_ascii=False, sort_keys=False)
             for rec in canonical_records(records)]
    lines += [json.dumps({"kind": "note", **{k: n.get(k) for k in NOTE_FIELDS}}, ensure_ascii=False)
              for n in sorted(notes, key=lambda n: n["id"])]
    lines += [json.dumps({"kind": "run", **{k: r.get(k) for k in RUN_FIELDS},
                          **({"models": r["models"]} if r.get("models") else {})}, ensure_ascii=False)
              for r in sorted(runs, key=run_sort_key)]
    lines += [json.dumps({"kind": "rate", "key": r["key"], "value": r["value"], "note": r.get("note") or ""},
                         ensure_ascii=False) for r in sorted(rates, key=lambda r: r["key"])]
    lines += [json.dumps({"kind": "brief", **{k: b.get(k) for k in BRIEF_FIELDS}}, ensure_ascii=False)
              for b in sorted(briefs, key=lambda b: (b["num"], b["rev"]))]
    lines += [json.dumps({"kind": "dispatch", **{k: d.get(k) for k in DISPATCH_FIELDS}}, ensure_ascii=False)
              for d in sorted(dispatch, key=lambda d: d["num"])]
    lines += [json.dumps({"kind": "vplan", **{k: v.get(k) for k in VPLAN_FIELDS}}, ensure_ascii=False)
              for v in sorted(vplans, key=lambda v: (v["num"], v["rev"]))]
    lines += [json.dumps({"kind": "vrun", **{k: v.get(k) for k in VRUN_FIELDS}}, ensure_ascii=False)
              for v in sorted(vruns, key=vrun_sort_key)]
    lines += [json.dumps({"kind": "acceptance", **{k: a.get(k) for k in ACCEPTANCE_FIELDS}}, ensure_ascii=False)
              for a in accepts]   # already in append order (read_acceptance)
    return ("\n".join(lines) + "\n") if lines else ""


def vrun_sort_key(v):
    return (v["num"], v.get("at") or "", v.get("result") or "", v.get("evidence") or "")


def parse_jsonl(text, where=MASTER_REL):
    """JSONL -> item records only (see `parse_stream` for the runs and rates of a schema-3 stream)."""
    return parse_stream(text, where)[0]


def parse_stream(text, where=MASTER_REL):
    """JSONL -> (records, runs, rates, briefs, dispatch, vplans, vruns, accepts, notes), the reader `import` uses: one record per non-empty line, every
    field defaulted. A field outside `FIELDS` (the schema-1 `key`/`id`/`rank`) is a usage error, so a
    stale stream is refused instead of silently losing its ordering. Lines with a `kind` of `run` or
    `rate` are the schema-3 cost facts."""
    records, runs, rates, briefs, dispatch, vplans, vruns, accepts, notes = [], [], [], [], [], [], [], [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            raise UsageError(f"{where}:{n}: not JSON ({exc})")
        if not isinstance(rec, dict):
            raise UsageError(f"{where}:{n}: not a JSON object")
        kind = rec.pop("kind", None)
        if kind == "run":
            extra = sorted(set(rec) - set(RUN_FIELDS) - {"models"})
            if extra:
                raise UsageError(f"{where}:{n}: unknown run field(s) {', '.join(extra)}")
            runs.append({**{k: rec.get(k) for k in RUN_FIELDS}, "models": rec.get("models") or []})
            continue
        if kind == "rate":
            if set(rec) - {"key", "value", "note"} or "key" not in rec or "value" not in rec:
                raise UsageError(f"{where}:{n}: a rate line is {{key, value, note}}")
            rates.append({"key": rec["key"], "value": rec["value"], "note": rec.get("note") or ""})
            continue
        if kind == "brief":
            if set(rec) != set(BRIEF_FIELDS):
                raise UsageError(f"{where}:{n}: a brief line is {{{', '.join(BRIEF_FIELDS)}}}")
            briefs.append({k: rec[k] for k in BRIEF_FIELDS})
            continue
        if kind == "dispatch":
            rec.setdefault("effort", None)   # a dump from before schema 16 has no effort
            if set(rec) != set(DISPATCH_FIELDS):
                raise UsageError(f"{where}:{n}: a dispatch line is {{{', '.join(DISPATCH_FIELDS)}}}")
            if rec["state"] not in DISPATCH_STATES:
                raise UsageError(f"{where}:{n}: dispatch state {rec['state']!r} not in {', '.join(DISPATCH_STATES)}")
            dispatch.append({k: rec[k] for k in DISPATCH_FIELDS})
            continue
        if kind in ("vplan", "vrun"):
            fields, enum, key = ((VPLAN_FIELDS, VERDICTS, "verdict") if kind == "vplan"
                                 else (VRUN_FIELDS, VRUN_RESULTS, "result"))
            if set(rec) != set(fields):
                raise UsageError(f"{where}:{n}: a {kind} line is {{{', '.join(fields)}}}")
            if rec[key] not in enum:
                raise UsageError(f"{where}:{n}: {kind} {key} {rec[key]!r} not in {', '.join(enum)}")
            (vplans if kind == "vplan" else vruns).append({k: rec[k] for k in fields})
            continue
        if kind == "acceptance":
            if set(rec) != set(ACCEPTANCE_FIELDS):
                raise UsageError(f"{where}:{n}: an acceptance line is {{{', '.join(ACCEPTANCE_FIELDS)}}}")
            if rec["acceptance"] not in ACCEPTANCES:
                raise UsageError(f"{where}:{n}: acceptance {rec['acceptance']!r} not in {', '.join(ACCEPTANCES)}")
            accepts.append({k: rec[k] for k in ACCEPTANCE_FIELDS})
            continue
        if kind == "note":
            if set(rec) != set(NOTE_FIELDS):
                raise UsageError(f"{where}:{n}: a note line is {{{', '.join(NOTE_FIELDS)}}}")
            if rec["author"] not in NOTE_AUTHORS:
                raise UsageError(f"{where}:{n}: note author {rec['author']!r} not in {', '.join(NOTE_AUTHORS)}")
            notes.append({k: rec[k] for k in NOTE_FIELDS})
            continue
        if kind is not None:
            raise UsageError(f"{where}:{n}: unknown record kind {kind!r}")
        if "verified" in rec:   # a pre-schema-5 dump: delivered+yes is now the lifecycle `verified`
            if rec.pop("verified") == "yes" and rec.get("lifecycle") == "delivered":
                rec["lifecycle"] = "verified"
        legacy_note = str(rec.pop("note", None) or "").strip()   # a dump from before schema 19: one entry per item
        if legacy_note and isinstance(rec.get("num"), int):
            notes.append({"id": None, "num": rec["num"], "at": None, "session": "", "author": "human",
                          "text": legacy_note, "superseded_by": None})
        extra = sorted(set(rec) - set(FIELDS))
        if extra:
            raise UsageError(f"{where}:{n}: unknown field(s) {', '.join(extra)} "
                             f"(schema {SCHEMA_VERSION} fields: {', '.join(FIELDS)})")
        records.append(rec)
    return canonical_records(records), runs, rates, briefs, dispatch, vplans, vruns, accepts, notes


def write_item(con, rec):
    """Upsert ONE item row (never its notes: `item_notes` is append-only) and replace its `item_deps` rows. An upsert, never REPLACE: REPLACE deletes
    the row first, which would cascade away this item's dependencies and trip the RESTRICT on the items
    that wait on it."""
    con.execute(
        "INSERT INTO items (num,qualifier,aliases,lifecycle,priority,what,delivered,"
        "artifact,pointer,date) VALUES (?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(num) DO UPDATE SET qualifier=excluded.qualifier, aliases=excluded.aliases,"
        " lifecycle=excluded.lifecycle, priority=excluded.priority,"
        " what=excluded.what, delivered=excluded.delivered,"
        " artifact=excluded.artifact, pointer=excluded.pointer, date=excluded.date",
        (rec["num"], rec.get("qualifier") or "", rec.get("aliases") or "", rec["lifecycle"],
         rec.get("priority") or DEFAULT_PRIORITY,
         rec.get("what") or "", rec.get("delivered") or "", rec.get("artifact") or "",
         rec.get("pointer") or "", rec.get("date")))
    con.execute("DELETE FROM item_deps WHERE num = ?", (rec["num"],))
    con.executemany("INSERT INTO item_deps (num, depends_on) VALUES (?, ?)",
                    [(rec["num"], d) for d in rec.get("depends_on") or []])


def load_master(root):
    """The master's records as the flat dict every view prints, with the derived fields filled
    (`annotate`)."""
    con = connect_db(db_path(root))
    try:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version not in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, SCHEMA_VERSION):   # an older master reads fine; any write upgrades it
            die_usage(f"{MASTER_REL}: schema version {version}, expected {SCHEMA_VERSION} "
                      f"(rebuild it with `roadmap import <file>`)")
        rows = con.execute("SELECT * FROM items").fetchall()
        deps = con.execute("SELECT num, depends_on FROM item_deps ORDER BY num, depends_on").fetchall()
        notes = _read_notes(con)
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()
    records = [dict(row) for row in rows]
    by_num = {r["num"]: r for r in records}
    for r in records:
        r["depends_on"] = []
        r["notes"] = []
    for num, dep in deps:
        by_num[num]["depends_on"].append(dep)
    for n in notes:
        if n["num"] in by_num:
            by_num[n["num"]]["notes"].append(n)
    for r in records:
        r["note"] = active_note(r["notes"])
    return annotate(canonical_records(records))


def active_note(notes):
    """The text of the newest entry that is not retired, else ''."""
    live = [n for n in notes if n.get("superseded_by") is None]
    return live[-1]["text"] if live else ""


def _read_notes(con):
    """Every item note in id order. A master from before schema 19 has no table: each non-empty `items.note` reads
    as one entry (id 0, which is never a stored id)."""
    if _has_table(con, "item_notes"):
        return [dict(r) for r in con.execute("SELECT " + ",".join(NOTE_FIELDS) + " FROM item_notes ORDER BY id")]
    if "note" not in [r[1] for r in con.execute("PRAGMA table_info(items)")]:
        return []
    return [{"id": 0, "num": r[0], "at": "", "session": "", "author": "human", "text": r[1], "superseded_by": None}
            for r in con.execute("SELECT num, note FROM items WHERE note <> '' ORDER BY num")]


def read_notes(root):
    """The item_notes rows (or a pre-schema-19 master's notes as entries) for `dump`."""
    con = connect_db(db_path(root))
    try:
        return _read_notes(con)
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()


def plan_notes(notes, text, author, supersede, clear):
    """(append, retire): whether `text` becomes a new entry, and the ids of the active entries that are retired.
    An append equal to the newest active entry by the same author is a no-op unless the call also retires entries."""
    active = [n for n in notes if n.get("superseded_by") is None]
    if clear:
        retire = [n["id"] for n in active]
    else:
        retire = [n["id"] for n in active if n["id"] in supersede]
    append = text is not None
    if append and not clear and not supersede:
        mine = [n for n in active if n["author"] == author]
        append = not (mine and mine[-1]["text"] == text)
    return append, retire


def apply_notes(con, num, text, author, session, supersede, clear):
    """Append and/or retire item `num`'s notes inside the caller's transaction; returns the new entry's id or None."""
    rows = [dict(r) for r in con.execute(
        "SELECT " + ",".join(NOTE_FIELDS) + " FROM item_notes WHERE num = ? ORDER BY id", (num,))]
    append, retire = plan_notes(rows, text, author, supersede, clear)
    new_id = None
    if append:
        new_id = con.execute("INSERT INTO item_notes (num, at, session, author, text) VALUES (?,?,?,?,?)",
                             (num, now_ts(), session, author, text)).lastrowid
    for nid in retire:
        con.execute("UPDATE item_notes SET superseded_by = ? WHERE id = ? AND superseded_by IS NULL",
                    (new_id or 0, nid))
    return new_id


def note_args(args):
    """(text, author, session, supersede, clear) from a command's --note/--note-by/--supersede-note/--clear-note.
    `--note ''` clears like `--clear-note`. The author defaults to `session` when the environment names a session,
    else `human`."""
    text = args.note.strip() if getattr(args, "note", None) is not None else None
    clear = bool(getattr(args, "clear_note", False))
    if text == "":
        text, clear = None, True
    by = getattr(args, "note_by", None)
    if by is not None and text is None:
        die_usage("--note-by needs --note")
    if text is not None and "\n" in text:
        die_usage("--note must be a single line")
    session = env_session()
    author = by or ("session" if session else "human")
    supersede = parse_nums(getattr(args, "supersede_note", None), "--supersede-note")
    if clear and text is not None:
        die_usage("--note and --clear-note are mutually exclusive")
    return text, author, session, supersede, clear


def refresh_notes(rec):
    """Re-read `rec`'s notes from the master (after a write)."""
    fresh = next((r for r in load_master(_root) if r["num"] == rec["num"]), None)
    if fresh:
        rec["notes"], rec["note"] = fresh["notes"], fresh["note"]


def save_master(root, recs, note_fn=None):
    """Write the given records - only the ones a mutation touched - in one transaction (`note_fn(con)`, when given,
    runs inside it: the item notes are written with the record). A constraint violation (a dependency on a missing
    item, a priority out of range) surfaces as a usage error and rolls the whole write back."""
    con = open_rw(root)
    try:
        with con:
            for rec in recs:
                write_item(con, rec)
            if note_fn is not None:
                note_fn(con)
    except sqlite3.IntegrityError as exc:
        raise UsageError(f"refusing an inconsistent master: {exc}")
    finally:
        con.close()
    return master_path(root)


ITEMS_UPGRADE_5 = (
    "DROP VIEW IF EXISTS records",
    "CREATE TABLE items_new ("
    " num INTEGER PRIMARY KEY CHECK (num > 0),"
    " qualifier TEXT NOT NULL DEFAULT '',"
    " aliases TEXT NOT NULL DEFAULT '',"
    " lifecycle TEXT NOT NULL CHECK (lifecycle IN"
    " ('open','partial','blocked','parked','deferred','delivered','verified','closed','gap')),"
    " priority INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),"
    " note TEXT NOT NULL DEFAULT '',"
    " what TEXT NOT NULL DEFAULT '',"
    " delivered TEXT NOT NULL DEFAULT '',"
    " artifact TEXT NOT NULL DEFAULT '',"
    " pointer TEXT NOT NULL DEFAULT '',"
    " date TEXT)",
    "INSERT INTO items_new (num,qualifier,aliases,lifecycle,priority,note,what,delivered,artifact,pointer,date)"
    " SELECT num,qualifier,aliases,"
    "CASE WHEN lifecycle='delivered' AND verified='yes' THEN 'verified' ELSE lifecycle END,"
    "priority,note,what,delivered,artifact,pointer,date FROM items",
    "DROP TABLE items",
    "ALTER TABLE items_new RENAME TO items",
    "CREATE VIEW records AS"
    " SELECT i.*, CASE"
    " WHEN i.lifecycle = 'deferred' THEN 'deferred'"
    " WHEN i.lifecycle IN ('open','partial','blocked','parked') THEN 'open'"
    " ELSE 'done' END AS region"
    " FROM items i",
)


def ensure_schema(con):
    """Upgrade a schema-2..5 master in place to the current schema (2: the runs tables, the rates and the cost
    views; 3: the `agent` column; 4: `items` rebuilt; 5: the `item_briefs` table; 6: the model_id/cache/denials
    columns and `item_run_models`; 7: `item_dispatch`; 8: the work-stage lifecycles + `item_transit`; 9: the `records` view puts delivered in the open region;
    10: the `verifying` lifecycle + `item_verify_plans`/`item_verify_runs`; 11: `item_events`; 12: `item_queue`; 13: the
    `waiting` lifecycle + ITEMS_TRIGGERS; 14: the `auto-verify-failed` lifecycle; 15: `item_dispatch.effort`; 16: the
    dispatch lifecycles mapped by LEGACY_LIFECYCLES + `item_acceptance`; 18: `item_notes`); refuse any other version. The whole upgrade is
    one transaction, so a failure leaves the master as it was. Returns the version it upgraded from, or None."""
    version = con.execute("PRAGMA user_version").fetchone()[0]
    if version == SCHEMA_VERSION:
        return None
    if version not in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19):
        die_usage(f"{MASTER_REL}: schema version {version}, expected {SCHEMA_VERSION} "
                  f"(rebuild it with `roadmap import <file>`)")
    # 4 -> 5 rebuilds `items` (verified column dropped, delivered+yes -> lifecycle verified); foreign keys
    # must be off while the parent table is swapped (the pragma is a no-op inside a transaction).
    con.commit()
    con.execute("PRAGMA foreign_keys = OFF")
    try:
        # sqlite3 opens no implicit transaction before DDL, so without this BEGIN each CREATE/DROP/PRAGMA would commit
        # on its own and a failure would leave a half-upgraded master; with it the `with` rolls the whole upgrade back.
        con.execute("BEGIN IMMEDIATE")
        with con:
            if version < 4:
                for stmt in (RUNS_UPGRADE_3 if version == 3 else ()) + RUNS_STATEMENTS + RUNS_BACKFILL_4:
                    con.execute(stmt)
            if any(r[1] == "verified" for r in con.execute("PRAGMA table_info(items)")):
                for stmt in ITEMS_UPGRADE_5:
                    con.execute(stmt)
            cols = [r[1] for r in con.execute("PRAGMA table_info(item_runs)")]
            if cols and "model_id" not in cols:
                for stmt in RUNS_UPGRADE_7:   # 6 -> 7: the exact model, cache tokens and denials
                    con.execute(stmt)
            for stmt in RUN_MODELS_STATEMENTS:
                con.execute(stmt)
            if any(r[1] == "agent" for r in con.execute("PRAGMA table_info(item_runs)")):
                for stmt in COST_VIEWS:   # 17 -> 18: the views without the quota percent and amortized $
                    con.execute(stmt)
            for stmt in BRIEFS_STATEMENTS:   # 5 -> 6: item_briefs (also sets user_version)
                con.execute(stmt)
            for stmt in DISPATCH_STATEMENTS:   # 7 -> 8: item_dispatch (also sets user_version)
                con.execute(stmt)
            if "effort" not in [r[1] for r in con.execute("PRAGMA table_info(item_dispatch)")]:
                con.execute("ALTER TABLE item_dispatch ADD COLUMN effort TEXT")   # 15 -> 16: the run's effort level
            if version < 9:
                for stmt in ITEMS_UPGRADE_9 + TRANSIT_STATEMENTS:   # 8 -> 9: the work-stage lifecycles
                    con.execute(stmt)
            for stmt in ("DROP VIEW IF EXISTS records", RECORDS_VIEW_SQL):   # 9 -> 10: delivered is open
                con.execute(stmt)
            if 9 <= version < 17:   # (< 9 was rebuilt above with the current CHECK already)
                for stmt in ITEMS_UPGRADE_11:   # 10 -> 11: verifying; 13 -> 14: waiting; 14 -> 15: auto-verify-failed;
                    con.execute(stmt)           # 16 -> 17: the dispatch lifecycles mapped away
                con.execute(f"UPDATE item_transit SET prev = {_legacy_case('prev')}")   # what `transit end --fail` restores
            for stmt in VERIFY_STATEMENTS:   # 10 -> 11: the plans and the attempts (also sets user_version)
                con.execute(stmt)
            for stmt in ACCEPTANCE_STATEMENTS:   # 16 -> 17: the runs' acceptance rows (also sets user_version)
                con.execute(stmt)
            for stmt in EVENTS_STATEMENTS:   # 11 -> 12: the append-only event log (item 721)
                con.execute(stmt)
            for stmt in QUEUE_STATEMENTS:   # 12 -> 13: the merge queue (item 720; also sets user_version)
                con.execute(stmt)
            _upgrade_queue_kinds(con)   # 16 -> 17: kind tooling -> repo
            _upgrade_queue_conf(con)    # 19 -> 20: the companion conf branch columns
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            if not _has_table(con, "item_notes"):   # 18 -> 19: each non-empty `items.note` becomes the item's first entry
                for stmt in NOTES_STATEMENTS:
                    con.execute(stmt)
                stamped = dict(con.execute("SELECT item, MAX(at) FROM item_events WHERE field = 'note'"
                                           " AND item IS NOT NULL GROUP BY item").fetchall())
                migrated = now_ts()
                con.executemany(
                    "INSERT INTO item_notes (num, at, session, author, text) VALUES (?,?,'','human',?)",
                    [(num, stamped.get(num) or migrated, note) for num, note in con.execute(
                        "SELECT num, note FROM items WHERE note <> '' ORDER BY num").fetchall()])
                con.execute("UPDATE items SET note = ''")
            for stmt in ITEMS_TRIGGERS:   # 13 -> 14: the DAG guard + `waiting` (after the rebuild, which drops them)
                con.execute(stmt)
    finally:
        con.execute("PRAGMA foreign_keys = ON")
    return version


def open_rw(root):
    """The master opened for a write: upgraded to the current schema first (automatic on open-for-write); its
    `with con:` blocks log every change to `item_events` (EventConnection)."""
    con = connect_db(db_path(root), factory=EventConnection)
    try:
        ensure_schema(con)
    except sqlite3.DatabaseError as exc:
        con.close()
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    con.track = True
    return con


def read_cost_tables(root):
    """(runs, rates) of the master; ([], []) for a schema-2 master (no runs table yet)."""
    con = connect_db(db_path(root))
    try:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version < 3:
            return [], []
        old = {"agent"} if version == 3 else set()   # read-only: no upgrade, a missing column reads as empty
        old |= set(RUN_FIELDS_7) if version < 7 else set()
        cols = [("'' AS " + k if k in ("agent", "model_id") else "NULL AS " + k) if k in old else k for k in RUN_FIELDS]
        runs = [dict(r) for r in con.execute(
            "SELECT id, " + ",".join(cols) + " FROM item_runs ORDER BY num, started_at, phase, source, id")]
        models = {}
        if version >= 7:
            for m in con.execute("SELECT run_id, " + ",".join(RUN_MODEL_FIELDS) + " FROM item_run_models"
                                 " ORDER BY run_id, COALESCE(output_tokens,0) DESC, model_id"):
                m = dict(m)
                models.setdefault(m.pop("run_id"), []).append(m)
        for r in runs:
            r["models"] = models.get(r.pop("id"), [])
        rates = [dict(r) for r in con.execute("SELECT key, value, note FROM cost_rates ORDER BY key")]
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()
    return runs, rates


def read_briefs(root):
    """The brief rows of the master, by (num, rev); [] for a pre-schema-6 master."""
    con = connect_db(db_path(root))
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < 6:
            return []
        return [dict(r) for r in con.execute(
            "SELECT " + ",".join(BRIEF_FIELDS) + " FROM item_briefs ORDER BY num, rev")]
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()


def read_acceptance(root, num=None):
    """The item_acceptance rows (all, or one item's) in append order; [] for a master from before schema 17."""
    con = connect_db(db_path(root))
    try:
        if not _has_table(con, "item_acceptance"):
            return []
        sql = "SELECT " + ",".join(ACCEPTANCE_FIELDS) + " FROM item_acceptance"
        return [dict(r) for r in (con.execute(sql + " ORDER BY id") if num is None
                                  else con.execute(sql + " WHERE num = ? ORDER BY id", (num,)))]
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()


def _dispatch_columns(con):
    """DISPATCH_FIELDS as a select list; a column an older master lacks (effort before schema 16) reads as NULL,
    because a read never upgrades the master."""
    have = {r[1] for r in con.execute("PRAGMA table_info(item_dispatch)")}
    return ",".join(f if f in have else f"NULL AS {f}" for f in DISPATCH_FIELDS)


def read_dispatch(root):
    """The item_dispatch history rows by num (`dump`); [] for a pre-schema-8 master."""
    con = connect_db(db_path(root))
    try:
        if not _has_table(con, "item_dispatch"):
            return []
        return [dict(r) for r in con.execute(
            "SELECT " + _dispatch_columns(con) + " FROM item_dispatch ORDER BY num")]
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()


def read_verify(root):
    """(plans, attempts) of the master; ([], []) for a pre-schema-11 master."""
    con = connect_db(db_path(root))
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < 11:
            return [], []
        plans = [dict(r) for r in con.execute(
            "SELECT " + ",".join(VPLAN_FIELDS) + " FROM item_verify_plans ORDER BY num, rev")]
        runs = [dict(r) for r in con.execute(
            "SELECT " + ",".join(VRUN_FIELDS) + " FROM item_verify_runs ORDER BY num, at, id")]
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()
    return plans, runs


def create_master(root, records, runs=(), rates=(), briefs=(), dispatch=(), vplans=(), vruns=(), accepts=(), notes=()):
    """`import`: rebuild the database from scratch (the schema drops and recreates every table but the
    append-only `item_events`, which gets the import's diff). Items
    go in before any dependency row, so the foreign keys never see a forward reference."""
    recs = canonical_records(records)
    path = master_path(root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.execute("PRAGMA journal_mode = DELETE")
    con.execute("PRAGMA foreign_keys = ON")
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            try:
                before = event_snapshot(con)
            except sqlite3.DatabaseError:
                before = event_snapshot(sqlite3.connect(":memory:"))
            for stmt in SCHEMA_STATEMENTS + EVENTS_STATEMENTS + QUEUE_STATEMENTS:   # item_events/item_queue are never dropped: import keeps them
                con.execute(stmt)
            for rec in recs:
                write_item(con, dict(rec, depends_on=[]))
            con.executemany("INSERT INTO item_deps (num, depends_on) VALUES (?, ?)",
                            [(r["num"], d) for r in recs for d in r.get("depends_on") or []])
            stored = [dict(n) for n in notes]
            stored += [{"id": None, "num": r["num"], "at": None, "session": "", "author": "human",
                        "text": str(r["note"]).strip(), "superseded_by": None}
                       for r in recs if str(r.get("note") or "").strip()]   # a record carrying a plain `note`
            top = max([n["id"] for n in stored if n.get("id")] or [0])
            for n in sorted((n for n in stored if n.get("id")), key=lambda n: n["id"]):
                con.execute("INSERT INTO item_notes (" + ",".join(NOTE_FIELDS) + ") VALUES (?,?,?,?,?,?,?)",
                            [n[k] for k in NOTE_FIELDS])
            for n in (n for n in stored if not n.get("id")):
                top += 1
                con.execute("INSERT INTO item_notes (" + ",".join(NOTE_FIELDS) + ") VALUES (?,?,?,?,?,?,?)",
                            [top, n["num"], n.get("at") or now_ts(), n.get("session") or "", n["author"],
                             n["text"], n.get("superseded_by")])
            for run in sorted(runs, key=run_sort_key):
                insert_run(con, run)
            for b in sorted(briefs, key=lambda b: (b["num"], b["rev"])):
                con.execute("INSERT INTO item_briefs (" + ",".join(BRIEF_FIELDS) + ") VALUES (?,?,?,?,?)",
                            [b[k] for k in BRIEF_FIELDS])
            for d in sorted(dispatch, key=lambda d: d["num"]):
                con.execute("INSERT INTO item_dispatch (" + ",".join(DISPATCH_FIELDS) + ") VALUES ("
                            + ",".join("?" * len(DISPATCH_FIELDS)) + ")", [d[k] for k in DISPATCH_FIELDS])
            for v in sorted(vplans, key=lambda v: (v["num"], v["rev"])):
                con.execute("INSERT INTO item_verify_plans (" + ",".join(VPLAN_FIELDS) + ") VALUES ("
                            + ",".join("?" * len(VPLAN_FIELDS)) + ")", [v[k] for k in VPLAN_FIELDS])
            for v in sorted(vruns, key=vrun_sort_key):
                con.execute("INSERT INTO item_verify_runs (" + ",".join(VRUN_FIELDS) + ") VALUES ("
                            + ",".join("?" * len(VRUN_FIELDS)) + ")", [v[k] for k in VRUN_FIELDS])
            for a in accepts:   # in stream order: the append order `run status` reads the newest from
                con.execute("INSERT INTO item_acceptance (" + ",".join(ACCEPTANCE_FIELDS) + ") VALUES ("
                            + ",".join("?" * len(ACCEPTANCE_FIELDS)) + ")", [a[k] for k in ACCEPTANCE_FIELDS])
            for rate in rates:
                con.execute("INSERT OR REPLACE INTO cost_rates (key, value, note) VALUES (?, ?, ?)",
                            (rate["key"], rate["value"], rate.get("note") or ""))
            write_events(con, event_diff(before, event_snapshot(con)))
        con.execute("VACUUM")
    except sqlite3.DatabaseError as exc:
        raise UsageError(f"cannot write {MASTER_REL}: {exc}")
    finally:
        con.close()
    return path


def dump_legacy(path):
    """The schema-1 master (items/numbers/ordering, before 2026-10-09) as its own JSONL, so the git
    textconv still renders a historical blob. None when `path` is not a schema-1 database."""
    con = connect_db(path)
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] != 1:
            return None
        rows = con.execute(
            "SELECT i.key, n.num, i.id, i.qualifier, i.lifecycle, i.note, o.rank,"
            " i.what, i.delivered, i.artifact, i.pointer, i.date"
            " FROM items i JOIN numbers n ON n.key = i.key JOIN ordering o ON o.key = i.key"
            " ORDER BY CASE o.region WHEN 'open' THEN 0 WHEN 'deferred' THEN 1 ELSE 2 END,"
            " o.rank, n.num").fetchall()
    except sqlite3.DatabaseError:
        return None
    finally:
        con.close()
    return "".join(json.dumps(dict(r), ensure_ascii=False) + "\n" for r in rows)


# ---------------------------------------------------------------- cells

def escape_cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


# ---------------------------------------------------------------- helpers

def _git(root, *args):
    return subprocess.run(("git", "-C", root, *args), capture_output=True, text=True)


def one_line(text, limit=60):
    """A single summary line from arbitrary record text."""
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[:limit].rstrip() + "…"


# ---------------------------------------------------------------- check

def pointer_numbers(rec):
    """The numbers that address a record: `num` plus the leading number run of `id` - never a date inside
    a parenthetical annotation, which would match far too much archive prose."""
    numbers = set()
    if isinstance(rec.get("num"), int):
        numbers.add(rec["num"])
    # A renumbered item's archive line names its legacy number: the aliases carry it (`2 / 40`, `49-2`;
    # a digit run after a hyphen is a slug suffix, not a number).
    for alias in alias_list(rec):
        numbers |= {int(n) for n in re.findall(r"(?<![-\d])\d+", alias.split("(")[0])}
    return numbers


def pointer_names(line, numbers):
    """True when the archive `line` addresses the item: it is the item's own table row, or it names one of
    its numbers in backticks (the legacy pointers point at both)."""
    m = re.match(r"\|\s*(\d+)(?:\s*/\s*(\d+))?\s*\|", line.strip())
    if m:
        row = {int(m.group(1))} | ({int(m.group(2))} if m.group(2) else set())
        if row & numbers:
            return True
    return any(re.search(rf"`{n}`", line) for n in numbers)


def pointer_target(pointer):
    """`L190` -> the archive path it addresses, else None."""
    m = re.fullmatch(r"([LD])\d+", str(pointer or ""))
    return ARCHIVE_REL[m.group(1)] if m else None


def load_archives(root):
    """The files a pointer can address, keyed by prefix: {prefix: (rel, lines)}. Only those present - a
    tree without them (a slice worktree, the fixtures) validates the pointer's shape alone."""
    archives = {}
    for prefix, rel in ARCHIVE_REL.items():
        try:
            with open(os.path.join(root, rel), encoding="utf-8") as fh:
                archives[prefix] = (rel, fh.read().split("\n"))
        except OSError:
            pass
    return archives


def check_records(records, archives=None):
    """Return (findings, warnings); findings fail `check`, warnings do not."""
    findings, warnings = [], []
    archives = archives or {}
    nums = [r.get("num") for r in records]
    known = {n for n in nums if isinstance(n, int)}
    seen_num = set()
    seen_alias = {}
    for rec in records:
        num = rec.get("num")
        label = str(num)
        if isinstance(num, bool) or not isinstance(num, int) or num <= 0:
            findings.append(f"record with num {num!r}: num must be a positive integer")
            continue
        if num in seen_num:
            findings.append(f"duplicate num {num}")
        seen_num.add(num)
        lc = rec.get("lifecycle")
        if lc not in LIFECYCLES:
            findings.append(f"item {label}: lifecycle {lc!r} not in {LIFECYCLES}")
            continue
        if rec.get("priority") not in PRIORITIES or isinstance(rec.get("priority"), bool):
            findings.append(f"item {label}: priority {rec.get('priority')!r} not in 1..5")
        for alias in alias_list(rec):
            if alias.isdigit() and int(alias) in known:
                findings.append(f"item {label}: alias {alias!r} is another item's number")
            elif alias in seen_alias and seen_alias[alias] != num:
                findings.append(f"item {label}: alias {alias!r} is also an alias of {seen_alias[alias]}")
            seen_alias.setdefault(alias, num)
        deps = rec.get("depends_on") or []
        if not isinstance(deps, list) or not all(isinstance(d, int) and not isinstance(d, bool) for d in deps):
            findings.append(f"item {label}: depends_on must be a list of item numbers")
            deps = []
        for d in deps:
            if d == num:
                findings.append(f"item {label}: depends on itself")
            elif d not in known:
                findings.append(f"item {label}: depends on #{d}, which does not exist")
        ptr = str(rec.get("pointer") or "—")
        if ptr not in ("—", "-", ""):
            pm = re.fullmatch(r"([LD])(\d+)", ptr)
            if not pm:
                findings.append(f"item {label}: pointer {ptr!r} must be L<digits>, D<digits> or —")
            elif pm.group(1) in archives:
                rel, lines = archives[pm.group(1)]
                n = int(pm.group(2))
                if not 1 <= n <= len(lines):
                    findings.append(f"item {label}: pointer {ptr} is past the end of {rel} ({len(lines)} lines)")
                elif not pointer_names(lines[n - 1], pointer_numbers(rec)):
                    findings.append(f"item {label}: pointer {ptr} ({rel}) does not name the item")
        for f in FIELDS:
            if isinstance(rec.get(f), str) and "\n" in rec[f]:
                findings.append(f"item {label}: field {f} contains a newline")
        if lc in TERMINAL_LIFECYCLES:
            if not str(rec.get("delivered", "")).strip():
                findings.append(f"item {label}: lifecycle {lc} requires a delivered excerpt")
            if not rec.get("date"):
                warnings.append(f"item {label}: {lc} with no date (legacy import; new deliveries always carry one)")
            elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(rec["date"])):
                findings.append(f"item {label}: date {rec['date']!r} is not YYYY-MM-DD")
        else:
            if not str(rec.get("what", "")).strip():
                findings.append(f"item {label}: lifecycle {lc} requires `what` (what is left)")
    findings += [f"dependency cycle: {' -> '.join(f'#{n}' for n in cyc)}"
                 for cyc in dependency_cycles(records)]
    return findings, warnings


def dependency_cycles(records):
    """Each cycle in the waits-on graph once, as [a, b, …, a] - an item that (transitively) waits on
    itself can never become ready."""
    graph = {r["num"]: [d for d in r.get("depends_on") or [] if isinstance(d, int)]
             for r in records if isinstance(r.get("num"), int)}
    state, cycles = {}, []   # state: 1 = on the current path, 2 = finished

    def visit(n, path):
        state[n] = 1
        path.append(n)
        for d in graph.get(n, ()):
            if state.get(d) == 1:
                cycles.append(path[path.index(d):] + [d])
            elif d in graph and d not in state:
                visit(d, path)
        path.pop()
        state[n] = 2

    for n in sorted(graph):
        if n not in state:
            visit(n, [])
    return cycles


# ---------------------------------------------------------------- commands

def match_records(records, want):
    """Address a record by its number (`401`, `#401`) - the key - or by one of its legacy aliases
    (`234-first-half`, `2 / 40`), which `check` keeps unique."""
    want = want.strip()
    bare = want.lstrip("#")
    if bare.isdigit():
        by_num = [r for r in records if r["num"] == int(bare)]
        if by_num:
            return by_num
    return [r for r in records
            if any(a == want or slugify(a) == slugify(want) for a in alias_list(r))]


def resolve_one(records, want):
    hits = match_records(records, want)
    if not hits:
        die_usage(f"no item matches {want!r}")
    if len(hits) > 1:
        die_usage(f"{want!r} matches {len(hits)} items ({', '.join(h['id'] for h in hits)}); "
                  f"use the number")
    return hits[0]


def cmd_list(args):
    transit_rows(_root)   # a dead integrate/promote puts its items back before they are shown
    records = load_master(_root)
    recs = select_records(records, args)
    # --reverse flips the ranked rows (after --limit) so the top of the ranking prints last, next to a
    # terminal prompt - the human's /roadmap view (item 584)
    if args.reverse:
        recs = recs[::-1]
    if args.json:
        emit_json(recs, args, JSON_DEFAULT_COLUMNS, json_all)
        return EXIT_OK
    if not recs:
        say("(no items)")
        return EXIT_OK
    order = ("reversed: highest-ranked last" if args.reverse
             else "dependencies first (then priority)")
    emit_table(recs, args,
               f"{len(recs)} open item(s), {order} "
               f"(lifecycle: open .. promoting unless overridden)")
    say("")
    say("detail: `roadmap show <#>`   ·   vocabulary: docs/roadmap-format.md")
    return EXIT_OK


def dependency_order(recs):
    """`recs` in the `list` order, LIST_ORDER_SQL ranked over the whole master (a filtered list keeps the relative
    order, so it is still a dependency order). A master too old for the query lists by region, then num."""
    try:
        con = connect_db(db_path(_root))
        try:
            rank = {row[0]: i for i, row in enumerate(con.execute(LIST_ORDER_SQL))}
        finally:
            con.close()
    except sqlite3.DatabaseError:
        rank = {}
    return sorted(recs, key=lambda r: (rank.get(r["num"], len(rank)), REGION_ORDER[region_of(r)], r["num"]))


def select_records(records, args, default=ACTIVE_LIFECYCLES):
    """The shared row filter: --status, else --all, else `default`; then --part, then --limit."""
    if getattr(args, "status", None):
        want = [s.strip() for s in args.status.split(",") if s.strip()]
        for s in want:
            if s not in LIFECYCLES:
                raise UsageError(f"unknown lifecycle {s!r}; choose from {', '.join(LIFECYCLES)}")
        recs = [r for r in records if r["lifecycle"] in want]
    elif getattr(args, "all", False):
        recs = [r for r in records if region_of(r) != "done"]
    else:
        recs = [r for r in records if r["lifecycle"] in default]
    part = getattr(args, "part", None)
    if part and part != "all":
        recs = [r for r in recs if region_of(r) == part]
    recs = dependency_order(recs)
    limit = getattr(args, "limit", None)
    if limit is not None:
        if limit < 0:
            raise UsageError("--limit must be >= 0")
        recs = recs[:limit]
    return recs


def cmd_search(args):
    """Every record whose id/aliases/qualifier/what/delivered/artifact matches - ALL regions, so a delivered item is
    findable too. The alternative this replaces was dumping the table, or grepping items.jsonl (whose
    every hit is a whole record, mean 419 B, up to 3.7 KB)."""
    records = load_master(_root)
    try:
        rx = re.compile(args.pattern, re.IGNORECASE)
    except re.error as exc:
        raise UsageError(f"bad regex {args.pattern!r}: {exc}")
    recs = select_records(records, args, default=tuple(LIFECYCLES))
    hits = [r for r in recs if any(rx.search(str(r.get(f) or "")) for f in SEARCH_FIELDS)]
    if args.json:
        emit_json(hits, args, JSON_DEFAULT_COLUMNS, json_all)
        return EXIT_OK
    label = f"{len(hits)} match(es) for /{args.pattern}/"
    if not hits:
        say(label)
        say("(no items)")
        return EXIT_OK
    emit_table(hits, args, label)
    return EXIT_OK


def cmd_ids(args):
    """num, lifecycle, priority - one line per record (the cheapest complete index)."""
    records = load_master(_root)
    recs = select_records(records, args, default=tuple(LIFECYCLES))
    if args.json:
        print(json.dumps([{"num": r["num"], "lifecycle": r["lifecycle"],
                           "priority": r["priority"]} for r in recs], ensure_ascii=False, indent=2))
        return EXIT_OK
    for r in recs:
        say(f"{r['num']}\t{r['lifecycle']}\tP{r['priority']}")
    return EXIT_OK


# `show` prints the newest notes and every active `decided:` note; `--full` prints every note.
SHOW_NOTES = 8


HANDOFF_NOTES = 5
STAGE_FILE_RE = re.compile(r"[\w./-]+\.stage\b")


def _git_out(repo, *argv):
    """stdout of `git -C repo argv`, or None when the call fails (no repo, unknown ref, no such path)."""
    try:
        out = subprocess.run(["git", "-C", repo, *argv], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def _slice_bases(name):
    """`i1847d` -> [`i1847d`, `i1847`]: the slice, then each shorter name its evidence directory may carry."""
    names = [name]
    while True:
        shorter = re.sub(r"[-_]?[A-Za-z0-9]$", "", names[-1])
        if shorter == names[-1] or not re.search(r"\d", shorter):
            return names
        names.append(shorter)


def _next_section(readme):
    """The last `## Next...` section of an evidence README (heading included), or ''."""
    found = ""
    for m in re.finditer(r"^##\s+Next\b.*?(?=^##\s|\Z)", readme, re.M | re.S):
        found = m.group(0).rstrip()
    return found


def handoff_text(rec, name, root, note_count=HANDOFF_NOTES):
    """The prompt `handoff` prints: Done-when, newest notes, branch + commits, evidence path + Next, stage files."""
    tree = os.path.join(root, "trinitycore")
    branch = f"slice/{name}"
    tip = (_git_out(tree, "rev-parse", branch) or "").strip()
    if not tip:
        die_usage(f"no branch {branch} in {tree}")
    commits = (_git_out(tree, "log", "--oneline", "--cherry-pick", "--right-only", "--no-merges", f"bots...{branch}") or "").strip().splitlines()
    evidence, readme = None, ""
    for base in _slice_bases(name):
        rel = f"docs/evidence/{base}/README.md"
        text = _git_out(tree, "show", f"{branch}:{rel}")
        if text is not None:
            evidence, readme = rel, text
            break
    notes = [n for n in rec.get("notes") or [] if n.get("superseded_by") is None]
    first = next((i for i, n in enumerate(notes) if re.search(rf"\b{re.escape(name)}\b", n["text"])), None)
    # the last note_count notes, reaching back to the first note naming the slice, at most twice note_count
    start = len(notes) - note_count if first is None else min(first, len(notes) - note_count)
    shown = notes[max(start, 0):][-2 * note_count:]
    files = []
    for text in [readme] + [n["text"] for n in shown]:
        for f in STAGE_FILE_RE.findall(text):
            if f not in files:
                files.append(f)
    tracked = (_git_out(tree, "ls-tree", "-r", "--name-only", branch) or "").splitlines()
    lines = [f"# Fresh round for item {rec['num']}, slice {name}", "",
             "Continue the work of an earlier wow_slice run on this item; its transcript is not available, so this "
             "prompt carries what it left.", "", "## Done-when", "", rec["what"], "", "## Latest notes (newest last)", ""]
    lines += [note_line(n) for n in shown] or ["(none)"]
    lines += ["", "## Branch", "", f"- branch `{branch}` in trinitycore, tip {tip}"]
    lines += [f"- on {branch}, not on bots ({len(commits)}):"] + [f"  - {c}" for c in commits]
    lines += ["", "## Evidence", ""]
    if evidence:
        lines += [f"- `{evidence}` (on {branch}; `git -C trinitycore show {branch}:{evidence}`)"]
        nxt = _next_section(readme)
        lines += ["", nxt] if nxt else ["- no `## Next` section in it"]
    else:
        lines += [f"- no docs/evidence/<slice>/README.md on {branch}"]
    lines += ["", "## Stage files", ""]
    for f in files:
        match = [t for t in tracked if t == f or t.endswith("/" + os.path.basename(f))]
        lines.append(f"- `{f}`" + (f" (on {branch}: {match[0]})" if match else ""))
    if not files:
        lines.append("- none named in the README or the notes shown")
    lines += ["", "## Task", "", "(fill in: the review's findings and what this round changes)", ""]
    return "\n".join(lines)


def cmd_handoff(args):
    records = load_master(_root)
    hits = match_records(records, str(args.num))
    if not hits:
        die_usage(f"no item matches {args.num!r}")
    say(handoff_text(hits[0], args.slice, _root, args.notes))
    return EXIT_OK


def cmd_show(args):
    records = load_master(_root)
    want = args.key.strip()
    hits = match_records(records, want)
    if not hits:
        die_usage(f"no item matches {want!r}")
    if args.json:
        emit_json(hits, args, None, json_all)
        return EXIT_OK
    spec = (getattr(args, "fields", None) or "").strip()
    projected = parse_columns(spec, ()) if spec and spec != "all" else None
    width = resolve_width(args, default=0)  # `show` is the detail view: no cap unless asked
    for r in hits:
        say(f"# {r['id']}  [{r['lifecycle']}]"
            f"  region={region_of(r)}  priority={r['priority']}")
        if projected:
            for c in projected:
                say(f"  {COLUMNS[c][0]:<9} : {cell_text(r, c, width)}")
        else:
            if r.get("qualifier"):
                say(f"  qualifier : {r['qualifier']}")
            if r.get("aliases"):
                say(f"  aliases   : {r['aliases']}")
            if r.get("date"):
                say(f"  date      : {r['date']}")
            if r.get("depends_on"):
                by_num = {x["num"]: x for x in records}
                say("  waits on  : " + ", ".join(
                    f"#{d} ({by_num[d]['lifecycle'] if d in by_num else 'missing'})"
                    for d in r["depends_on"]))
            if r.get("_blocks"):
                say("  blocks    : " + ", ".join(f"#{n}" for n in r["_blocks"]))
            if r.get("notes"):
                notes = r["notes"]
                newest = {n["id"] for n in notes[-SHOW_NOTES:]}
                shown = notes if getattr(args, "full", False) else [
                    n for n in notes
                    if n["id"] in newest or (n.get("superseded_by") is None and "decided:" in n["text"])]
                say("  notes     :")
                if len(shown) < len(notes):
                    say(f"    ({len(notes) - len(shown)} older notes hidden: `roadmap show {r['num']} --full`)")
                for n in shown:
                    say("    " + note_line(n))
            say(f"  what      : {r['what']}")
            say(f"  delivered : {r['delivered']}")
            say(f"  artifact  : {r['artifact']}")
            target = pointer_target(r.get("pointer"))
            say(f"  L         : {r['pointer']}" + (f"  ({target})" if target else ""))
            cost = cost_summary(_root, r["num"])
            if cost:
                say(f"  cost      : {cost}   (`roadmap cost {r['num']}`)")
            say(f"  verify    : {vplan_summary(r['num'])}")
        say("")
    return EXIT_OK


def cmd_done(args):
    if not args.evidence or not args.evidence.strip():
        die_usage("done requires --evidence (the verbatim excerpt of what shipped)")
    records = load_master(_root)
    rec = resolve_one(records, args.key)
    if rec["lifecycle"] in TERMINAL_LIFECYCLES:
        die_usage(f"{rec['id']} is already {rec['lifecycle']}; nothing to do")
    when = args.date or _date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
        die_usage("--date must be YYYY-MM-DD")
    rec["lifecycle"] = delivery_lifecycle(rec["num"])
    rec["delivered"] = args.evidence.strip()
    rec["artifact"] = (args.artifact or rec.get("artifact") or "—").strip()
    if args.pointer:
        rec["pointer"] = args.pointer
    rec["date"] = when
    note_text, note_author, note_session, _supersede, _clear = note_args(args)
    save_master(_root, [rec], note_fn=(lambda con: apply_notes(
        con, rec["num"], note_text, note_author, note_session, [], False)) if note_text else None)
    if note_text:
        refresh_notes(rec)
    annotate(records)
    say(f"done: {rec['id']} -> {rec['lifecycle']} ({when}); master written to {MASTER_REL}")
    if rec["lifecycle"] == "verifying":
        say_verifying(rec["num"])
    say_unblocked(rec, records)
    findings, _warnings = check_records(records)
    if args.json:
        print(json.dumps({"ok": not findings, "item": json_all(rec), "num": rec["num"],
                          "region": region_of(rec), "date": rec["date"],
                          "findings": findings}, ensure_ascii=False, indent=2))
    if findings:
        for f in findings:
            say(f"  finding: {f}")
        return EXIT_FINDINGS
    return EXIT_OK


VERIFIABLE_LIFECYCLES = ("delivered", "verifying", "auto-verify-failed")


def cmd_verify(args):
    """The live confirmation (item 606), all or nothing: delivered|verifying|auto-verify-failed -> verified, a dated
    `(user)` stamp - or `(auto)` with --auto, the agent that ran the item's plan (item 611). --fail records a failed
    attempt: --auto --fail parks the item in auto-verify-failed (shipped; a person settles it, item 739), a person's
    --fail reopens it. Every key gets an item_verify_runs row; one transaction, no usage segment: a pass drops an
    open mark unpriced, a fail keeps it for the rework."""
    records = load_master(_root)
    recs = []
    for key in args.keys:
        rec = resolve_one(records, key)
        if rec not in recs:
            recs.append(rec)
    bad = [r for r in recs if r["lifecycle"] not in VERIFIABLE_LIFECYCLES]
    if bad and not args.force:
        die_usage("verify takes delivered/verifying/auto-verify-failed items only (--force for any): "
                  + ", ".join(f"{r['id']} is {r['lifecycle']}" for r in bad) + "; nothing written")
    note = (args.message or "").strip()
    if (args.auto or args.fail) and not note:
        die_usage("--auto/--fail need -m (the evidence lines, or what failed)")
    when = _date.today().isoformat()
    runner = "auto" if args.auto else "user"
    stamp = (f"verify failed {when} ({runner})" if args.fail else f"verified {when} ({runner})") \
        + (f": {note}" if note else "")
    con = open_rw(_root)
    try:
        with con:
            for rec in recs:
                plan = latest_vplan(con, rec["num"])
                rec["lifecycle"] = ("auto-verify-failed" if args.auto else "open") if args.fail else "verified"
                rec["delivered"] = "; ".join(p for p in (str(rec.get("delivered") or "").strip(), stamp) if p)
                write_item(con, rec)
                con.execute("INSERT INTO item_verify_runs (num, at, result, runner, plan_rev, evidence)"
                            " VALUES (?,?,?,?,?,?)", (rec["num"], now_ts(), "fail" if args.fail else "pass",
                                                      runner, plan["rev"] if plan else None, note))
    except sqlite3.IntegrityError as exc:
        raise UsageError(f"refusing an inconsistent master: {exc}")
    finally:
        con.close()
    annotate(records)
    for rec in recs:
        if not args.fail:
            record_runs_from_usage(rec["num"])
            usage_consume(rec["id"])
        say(f"verify: {rec['id']} -> {rec['lifecycle']} ({when}, {runner}{', failed' if args.fail else ''})")
        say_unblocked(rec, records)
    findings, _warnings = check_records(records)
    refresh_statusline(_root)
    if args.json:
        print(json.dumps({"ok": not findings, "nums": [r["num"] for r in recs],
                          "findings": findings}, ensure_ascii=False, indent=2))
    if findings:
        for f in findings:
            say(f"  finding: {f}")
        return EXIT_FINDINGS
    return EXIT_OK


USAGE_FINAL_LIFECYCLES = ("delivered", "verifying", "waiting", "auto-verify-failed", "verified", "closed")   # a usage mark is consumed when the item reaches one


def _usage_tool(*args, input=None, timeout=30):
    tool = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "usage", "usage")
    try:
        return subprocess.run((sys.executable, tool, *args), capture_output=True, text=True, timeout=timeout,
                              input=input)
    except (OSError, subprocess.SubprocessError):
        return None


def _usage_mark_path(item_id):
    return os.path.join(os.environ.get("WOW_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "wowmidnight"),
                        "usage-marks", f"{item_id}.json")


def usage_delta_segment(item_id):
    """(`pro 5h a→b% wk c→d% … [mark YYYY-MM-DDTHH:MM]`, tag) when `usage mark <id> start` left a mark;
    (None, None) otherwise. The tag names the mark, so a later record rewrites this run's segment in
    place instead of appending another. Never raises."""
    try:
        with open(_usage_mark_path(item_id)) as f:
            ts = int(json.load(f)["ts"])
    except (OSError, ValueError, KeyError, TypeError):
        return None, None
    proc = _usage_tool("delta", str(item_id))
    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return None, None
    tag = "[mark " + datetime.fromtimestamp(ts).strftime("%Y-%m-%dT%H:%M") + "]"
    return f"{proc.stdout.strip().splitlines()[0]} {tag}", tag


def with_usage_segment(delivered, segment, tag):
    """`delivered` with the segment carrying `tag` replaced by `segment`, or `segment` appended."""
    parts = [p for p in str(delivered or "").strip().split("; ") if p] if str(delivered or "").strip() else []
    for i, part in enumerate(parts):
        if part.endswith(tag):
            parts[i] = segment
            return "; ".join(parts)
    return "; ".join(parts + [segment])


def usage_consume(item_id):
    try:
        os.remove(_usage_mark_path(item_id))
    except OSError:
        pass


def say_unblocked(rec, records):
    """Name the items `rec` was the last unsettled dependency of (run after `annotate`)."""
    if rec["lifecycle"] not in SETTLED_LIFECYCLES:
        return
    ready = [n for n in rec["_blocks"] if not next(r for r in records if r["num"] == n)["_waits"]]
    if ready:
        say("now ready (no open dependency left): " + ", ".join(f"#{n}" for n in ready))


WAITING_IS_DERIVED = ("`waiting` is set by the master itself (a verifying item with an unsettled dependency); "
                      "record the item verifying - or delivered, which an auto plan makes verifying")


def cmd_record(args):
    """Update ONE existing record by key/id without hand-editing the master.

    Only the fields named on the command line change. A mutation that would introduce *new* `check`
    findings is refused before anything is written (so `--lifecycle delivered` on a record with no
    delivered excerpt fails loudly instead of corrupting the master). `--evidence` replaces `delivered`
    (the same field `done --evidence` writes); `--append-evidence` extends it, joined with "; "; an
    empty string clears a text field. Every record also rewrites the item's usage segment (`--no-usage` opts out).
    """
    records = load_master(_root)
    rec = resolve_one(records, args.key)
    note_text, note_author, note_session, note_supersede, note_clear = note_args(args)
    unknown = [i for i in note_supersede if i not in {n["id"] for n in rec["notes"]}]
    if unknown:
        die_usage(f"item {rec['id']} has no note {', '.join(f'#{i}' for i in unknown)} (`roadmap show {rec['id']}`)")
    note_append, note_retire = plan_notes(rec["notes"], note_text, note_author, note_supersede, note_clear)
    note_effect = note_append or bool(note_retire)
    note_flags = args.note is not None or args.clear_note or bool(args.supersede_note)
    given_evidence = [x for x in (args.evidence, args.append_evidence) if x is not None]
    if len(given_evidence) > 1:
        die_usage("--evidence and --append-evidence are mutually exclusive")
    if given_evidence and args.clear_evidence:
        die_usage("--evidence/--append-evidence and --clear-evidence are mutually exclusive")
    if args.date is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        die_usage("--date must be YYYY-MM-DD")

    if args.lifecycle == "waiting":
        die_usage(WAITING_IS_DERIVED)
    edits = {}
    if args.lifecycle is not None:
        edits["lifecycle"] = delivery_lifecycle(rec["num"]) if args.lifecycle == "delivered" else args.lifecycle
    if args.clear_evidence:
        edits["delivered"] = ""
    elif args.evidence is not None:
        edits["delivered"] = args.evidence.strip()
    elif args.append_evidence is not None:
        extra = args.append_evidence.strip()
        old = str(rec.get("delivered") or "").strip()
        edits["delivered"] = f"{old}; {extra}" if (old and extra) else (old or extra)
    for field in ("qualifier", "aliases", "what", "artifact", "pointer", "date", "priority"):
        val = getattr(args, field)
        if val is None:
            continue
        edits[field] = val.strip() if isinstance(val, str) else val
    if args.depends_on is not None or args.no_depends_on is not None:
        add = parse_nums(args.depends_on, "--depends-on")
        drop = parse_nums(args.no_depends_on, "--no-depends-on")
        deps = [d for d in rec.get("depends_on") or [] if d not in drop]
        edits["depends_on"] = deps + [d for d in add if d not in deps and d not in drop]
    if not edits and not note_flags:
        die_usage("record needs at least one field flag "
                  "(--lifecycle, --priority, --depends-on, --note, --evidence, …); see --help")
    for field, val in edits.items():
        if isinstance(val, str) and "\n" in val:
            die_usage(f"--{field} must be a single line")

    changes = {f: v for f, v in edits.items() if rec.get(f) != v}
    if not changes and not note_effect:
        say(f"record: {rec['id']} unchanged (nothing to write)")
        if args.json:
            print(json.dumps({"ok": True, "record": json_all(rec), "changed": {},
                              "written": False}, ensure_ascii=False, indent=2))
        return EXIT_OK
    archives = load_archives(_root)
    baseline = set(check_records(records, archives)[0])
    for f, v in changes.items():
        rec[f] = v
    new_findings = [f for f in check_records(records, archives)[0] if f not in baseline]
    if new_findings:
        die_usage("refusing a master with new findings:\n  - " + "\n  - ".join(new_findings))

    # The Pro delta since `usage mark <id> start`, kept current: every record rewrites the mark's own
    # segment, and the mark is consumed only when the item lands, so integrate/promote/close count too.
    usage_line = None
    if not args.no_usage:
        if not os.path.exists(_usage_mark_path(rec["id"])):
            # main work nobody marked (user 2026-10-09): open the mark at the first prompt of this session's
            # transcript naming the item, priced from the quota history (fail-soft: no prompt, no mark)
            _usage_tool("mark", str(rec["id"]), "start", "--from-transcript")
        usage_line, tag = usage_delta_segment(rec["id"])   # fail-soft: None unless a start mark exists
        if usage_line:
            rec["delivered"] = with_usage_segment(rec.get("delivered"), usage_line, tag)
    save_master(_root, [rec], note_fn=(lambda con: apply_notes(
        con, rec["num"], note_text, note_author, note_session, note_supersede, note_clear)) if note_flags else None)
    if note_effect:
        refresh_notes(rec)
    annotate(records)
    if usage_line:
        record_runs_from_usage(rec["num"])   # the same mark as item_runs rows (fail-soft)
    if usage_line and rec.get("lifecycle") in USAGE_FINAL_LIFECYCLES:
        usage_consume(rec["id"])
    summary = ", ".join([f"{f}={one_line(v, 40) if isinstance(v, str) else v}" for f, v in changes.items()]
                        + ([f"note={one_line(note_text, 40)}"] if note_append else [])
                        + ([f"retired {', '.join(f'#{i}' for i in note_retire)}"] if note_retire else []))
    say(f"record: {rec['id']} <- {summary}")
    say(f"master written to {master_path(_root)}")
    if "lifecycle" in changes:
        say_unblocked(rec, records)
        if rec["lifecycle"] == "verifying":
            say_verifying(rec["num"])
    if args.json:
        print(json.dumps({"ok": True, "record": json_all(rec),
                          "changed": {**{f: rec.get(f) for f in changes}, **({"note": rec["note"]} if note_effect else {})},
                          "written": True}, ensure_ascii=False, indent=2))
    return EXIT_OK


def cmd_check(args):
    records = load_master(_root)
    findings, warnings = check_records(records, load_archives(_root))
    findings += check_runs(read_cost_tables(_root)[0], {r["num"] for r in records})
    findings += check_briefs_rows(read_briefs(_root), {r["num"] for r in records})
    findings += check_notes_rows(read_notes(_root), {r["num"] for r in records})
    live = {t["num"] for t in transit_rows(_root, reconcile=False) if _pid_alive(t)}
    findings += [f"item {r['num']}: {r['lifecycle']} with no live process holding it "
                 f"(`roadmap transit status` puts it back)"
                 for r in records if r["lifecycle"] in TRANSIT_LIFECYCLES and r["num"] not in live]
    if args.json:
        print(json.dumps({"ok": not findings, "records": len(records), "path": master_path(_root),
                          "findings": findings, "warnings": warnings},
                         ensure_ascii=False, indent=2))
        return EXIT_OK if not findings else EXIT_FINDINGS
    if findings:
        say(f"{len(findings)} finding(s):")
        for f in findings:
            say(f"  - {f}")
        return EXIT_FINDINGS
    if not getattr(args, "quiet", False):
        for w in warnings[:5]:
            say(f"warning: {w}")
        if len(warnings) > 5:
            say(f"warning: … and {len(warnings) - 5} more (--json for the full list)")
    say(f"ok: {len(records)} record(s)"
        + (f", {len(warnings)} warning(s)" if warnings else ""))
    return EXIT_OK


def cmd_next_id(args):
    records = load_master(_root)
    nums = [r["num"] for r in records if isinstance(r.get("num"), int)]
    nxt = (max(nums) + 1) if nums else 1
    if args.json:
        print(json.dumps({"next_id": nxt, "highest": max(nums) if nums else None}))
    else:
        say(str(nxt))
    return EXIT_OK


def cmd_stats(args):
    records = load_master(_root)
    by_region, by_life = {}, {}
    for r in records:
        by_region[region_of(r)] = by_region.get(region_of(r), 0) + 1
        by_life[r["lifecycle"]] = by_life.get(r["lifecycle"], 0) + 1
    data = {"records": len(records), "by_region": by_region, "by_lifecycle": by_life}
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        say(f"records: {len(records)}")
        say("by region   : " + ", ".join(f"{k}={v}" for k, v in sorted(by_region.items())))
        say("by lifecycle: " + ", ".join(f"{k}={v}" for k, v in sorted(by_life.items())))
    return EXIT_OK


def cmd_vocab(args):
    """The closed vocabulary as data - the prompt-cheap read a consumer answers from instead of the
    12 KB ``docs/roadmap-format.md`` (which keeps the design rationale). Needs no master, so it also
    answers in a slice worktree or a fixture tree."""
    columns = {name: [h for h, _ in cols] for name, cols in REGION_COLUMNS.items()}
    data = {
        "lifecycle": list(LIFECYCLES),
        "priority": {"values": list(PRIORITIES), "highest": 1, "default": DEFAULT_PRIORITY,
                     "order": "region, dependencies first, priority, num"},
        "region_map": {
            "open": list(OPEN_LIFECYCLES),
            "deferred": ["deferred"],
            "done": list(SETTLED_LIFECYCLES),
        },
        "fields": list(FIELDS),
        "default_projection": list(DEFAULT_COLUMNS),
        "brief_projection": list(BRIEF_COLUMNS),
        "search_fields": list(SEARCH_FIELDS),
        "columns": columns,
        "pointer_archives": dict(ARCHIVE_REL),
        "runs": {"phases": list(RUN_PHASES), "routes": list(RUN_ROUTES), "fields": list(RUN_FIELDS),
                 "sources": "mark:<start>#<i>|agent:<agentId>|manual",
                 "units": "usd_api = API-equivalent $ (a main segment's status-line cost delta; NULL on an "
                          "agent row, whose $ is in its session's main segment)",
                 "views": ["item_cost", "route_cost"]},
        "notes": {"table": "item_notes", "fields": list(NOTE_FIELDS), "authors": list(NOTE_AUTHORS),
                  "write": "record N --note TEXT [--note-by human|session|queue] appends; --supersede-note ID[,ID] and "
                           "--clear-note retire entries (no delete)",
                  "read": "show N prints every entry; --json carries `notes` and `note` (the newest active text)"},
        "acceptance": {"table": "item_acceptance", "fields": list(ACCEPTANCE_FIELDS), "values": list(ACCEPTANCES),
                       "write": "run acceptance N pass|fail|not-run [--source S] (append-only)",
                       "read": "run status N: runs + last_acceptance (the newest row)"},
        "history_tables": {"item_briefs": list(BRIEF_FIELDS), "item_dispatch": list(DISPATCH_FIELDS),
                           "note": "no longer written; `dump` prints their rows and `import` reads them back"},
        "transit": {"table": "item_transit", "fields": list(TRANSIT_FIELDS), "lifecycles": list(TRANSIT_LIFECYCLES),
                    "transitions": LIFECYCLE_FLOW},
        "status_cell": "the lifecycle word alone; open dependencies are the `waits` column",
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return EXIT_OK
    say("roadmap vocabulary - the closed sets (docs/roadmap-format.md is the rationale)")
    say()
    say("lifecycle (closed): " + " | ".join(LIFECYCLES))
    say("work flow         : " + LIFECYCLE_FLOW)
    say("region (derived)  : " + "|".join(OPEN_LIFECYCLES) + " -> open; deferred -> deferred; "
        + "|".join(SETTLED_LIFECYCLES) + " -> done")
    say(f"priority          : 1..5, 1 = highest, default {DEFAULT_PRIORITY}; list order = region, "
        "dependencies first, priority, num")
    say("depends_on        : item numbers this one waits on (item_deps); `#N` in the `waits` column "
        "until #N is verified/closed/gap (delivered still waits on the user's QA)")
    say()
    say("records: " + ", ".join(FIELDS) + "   (+ notes, item_notes: " + ", ".join(NOTE_FIELDS) + ")")
    say("default projection: " + ", ".join(DEFAULT_COLUMNS))
    say("brief projection  : " + ", ".join(BRIEF_COLUMNS))
    say("search fields     : " + ", ".join(SEARCH_FIELDS))
    say()
    say("columns (fixed five-cell rows):")
    for name in REGION_ORDER:
        say(f"  {name:<8} | " + " | ".join(columns[name]) + " |")
    say()
    say("runs (item_runs): " + ", ".join(RUN_FIELDS))
    say("  phase " + " | ".join(RUN_PHASES) + "   route " + " | ".join(RUN_ROUTES))
    say("  usd_api = API-equivalent $ (a main segment's status-line cost delta); views item_cost, route_cost, agent_cost")
    say()
    say("acceptance (item_acceptance): " + ", ".join(ACCEPTANCE_FIELDS) + "   acceptance " + " | ".join(ACCEPTANCES)
        + "   (run acceptance N …; run status N reads the newest)")
    say()
    say("history (no longer written; `dump` prints them): item_briefs, item_dispatch")
    say()
    say("pointer: " + "   ".join(f"{k}<n> = {v}" for k, v in ARCHIVE_REL.items())
        + "   — = no archived line")
    return EXIT_OK


def cmd_add(args):
    """`add` - the one create verb. Allocates the num from `next-id` (or `--num`), defaults `priority`
    to 3, `pointer` to — and `date` to today, and refuses - before the master is written - a record
    that would introduce new `check` findings (a taken num, a dependency on a missing item, a cycle)."""
    records = load_master(_root)
    lifecycle = args.lifecycle or "open"
    if lifecycle == "waiting":
        die_usage(WAITING_IS_DERIVED)
    nums = [r["num"] for r in records]
    num = args.num if args.num is not None else ((max(nums) + 1) if nums else 1)
    if num in nums:
        die_usage(f"item {num} already exists; choose a free --num")
    if args.date is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        die_usage("--date must be YYYY-MM-DD")
    rec = {
        "num": num, "qualifier": (args.qualifier or "").strip(), "aliases": "",
        "lifecycle": lifecycle,
        "priority": args.priority or DEFAULT_PRIORITY,
        "depends_on": parse_nums(args.depends_on, "--depends-on"),
        "note": "", "notes": [], "what": (args.what or "").strip(),
        "delivered": (args.evidence or "").strip(), "artifact": (args.artifact or "").strip(),
        "pointer": (args.pointer or "—").strip(), "date": args.date or _date.today().isoformat(),
    }
    for f, v in rec.items():
        if isinstance(v, str) and "\n" in v:
            die_usage(f"--{f} must be a single line")
    note_text, note_author, note_session, _supersede, _clear = note_args(args)
    archives = load_archives(_root)
    baseline = set(check_records(records, archives)[0])
    records.append(rec)
    annotate(records)
    new_findings = [f for f in check_records(records, archives)[0] if f not in baseline]
    if new_findings:
        die_usage("refusing a master with new findings:\n  - " + "\n  - ".join(new_findings))
    save_master(_root, [rec], note_fn=(lambda con: apply_notes(
        con, num, note_text, note_author, note_session, [], False)) if note_text else None)
    if note_text:
        refresh_notes(rec)
    say(f"add: {rec['id']} [{lifecycle}] priority={rec['priority']}"
        + (f" waits on {', '.join(f'#{d}' for d in rec['depends_on'])}" if rec["depends_on"] else "")
        + f" -> {MASTER_REL}")
    if args.json:
        print(json.dumps({"ok": True, "item": json_all(rec), "num": num, "region": region_of(rec)},
                         ensure_ascii=False, indent=2))
    return EXIT_OK


def cmd_import(args):
    """`import` - replace the master from a canonical JSONL stream (the migration path, and how the
    fixture and a recovery rebuild the database). Findings are refused: the schema, not `check`, is
    what guarantees them once imported."""
    src = args.source
    if src in (None, "-"):
        text, where = sys.stdin.read(), "<stdin>"
    else:
        try:
            with open(src, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            die_usage(f"cannot read {src}: {exc}")
        where = src
    records, runs, rates, briefs, dispatch, vplans, vruns, accepts, notes = parse_stream(text, where)
    if not records:
        die_usage(f"{where}: no records")
    findings, _warnings = check_records(records, load_archives(_root))
    findings += check_runs(runs, {r["num"] for r in records})
    findings += check_briefs_rows(briefs, {r["num"] for r in records})
    findings += check_notes_rows(notes, {r["num"] for r in records})
    findings += [f"dispatch row for missing item #{d['num']}" for d in dispatch if d["num"] not in {r["num"] for r in records}]
    findings += [f"{kind} row for missing item #{v['num']}"
                 for kind, rows in (("vplan", vplans), ("vrun", vruns), ("acceptance", accepts))
                 for v in rows if v["num"] not in {r["num"] for r in records}]
    if findings:
        die_usage("refusing to import a master with findings:\n  - " + "\n  - ".join(findings))
    create_master(_root, records, runs, rates, briefs, dispatch, vplans, vruns, accepts, notes)
    say(f"import: {len(records)} record(s), {len(notes)} note(s), {len(runs)} run(s), {len(rates)} rate(s), {len(briefs)} brief(s), "
        f"{len(dispatch)} dispatch row(s), {len(vplans)} plan(s), {len(vruns)} attempt(s), "
        f"{len(accepts)} acceptance row(s) from {where} -> {MASTER_REL}")
    if args.json:
        print(json.dumps({"ok": True, "records": len(records), "master": MASTER_REL}, indent=2))
    return EXIT_OK


def cmd_dump(args):
    """`dump` - the master as canonical JSONL. `--db` lets the git textconv read a blob directly; a
    schema-1 blob (history before 2026-10-09) prints in its own legacy JSONL."""
    legacy = dump_legacy(db_path(_root))
    if legacy is not None:
        sys.stdout.write(legacy)
    else:
        runs, rates = read_cost_tables(_root)
        # a default rate is implied (import seeds it), so only an edited one is a dump line
        rates = [r for r in rates if (r["key"], r["value"], r["note"]) not in RATE_DEFAULTS]
        sys.stdout.write(jsonl_text(load_master(_root), runs, rates, read_briefs(_root), read_dispatch(_root),
                                    *read_verify(_root), read_acceptance(_root), read_notes(_root)))
    return EXIT_OK


def cmd_setup_git(args):
    """`setup-git` - install the diff driver that renders `roadmap/items.sqlite` as the JSONL `dump`
    prints, so `git diff` / `git log -p` stay reviewable after the binary master."""
    textconv = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sqlite-textconv")
    proc = _git(_root, "config", "diff.sqlite.textconv", textconv)
    if proc.returncode != 0:
        die_usage(f"git config failed: {proc.stderr.strip() or proc.stdout.strip()}")
    say(f"git diff driver set: diff.sqlite.textconv -> {textconv}")
    say("`git diff` / `git log -p` on the master now print the canonical JSONL")
    return EXIT_OK


# ---------------------------------------------------------------- runs, rates, cost (schema 3, item 423)
#
# One `item_runs` row is one fact about a stretch of work on an item: WHO did it (route/agent/model), WHEN
# (wall clock) and what it COST (API-equivalent $, calls, tokens). Units: `usd_api` is the API-equivalent $ of
# a main segment (the status line's cost.total_cost_usd delta, which includes the session's subagents); an
# agent row carries tokens and times and no $. `pro_*_pct` are history columns, no longer written by `record`.

def parse_ts(text):
    """ISO-8601 -> aware UTC datetime (a naive stamp is read as UTC); ValueError when unparseable."""
    d = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    return (d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d).astimezone(timezone.utc)


def fmt_ts(d):
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_ts():
    return fmt_ts(datetime.now(timezone.utc))


def _num_or_none(value, name, cast):
    if value is None or value == "":
        return None
    try:
        return cast(value)
    except (TypeError, ValueError):
        raise UsageError(f"{name}: {value!r} is not a number")


def normalize_run(row):
    """A run row with every field present and typed: timestamps normalized to `YYYY-MM-DDTHH:MM:SSZ`, the
    duration derived from started/ended (or ended from started+duration) when only one side is given.
    Raises UsageError on a value the table would refuse."""
    run = {k: row.get(k) for k in RUN_FIELDS}
    if isinstance(run["num"], bool) or not isinstance(run["num"], int) or run["num"] <= 0:
        raise UsageError(f"run: num {run['num']!r} is not an item number")
    if run["phase"] not in RUN_PHASES:
        raise UsageError(f"run: phase {run['phase']!r} not in {RUN_PHASES}")
    if run["route"] not in RUN_ROUTES:
        raise UsageError(f"run: route {run['route']!r} not in {RUN_ROUTES}")
    try:
        started = parse_ts(run["started_at"])
        ended = parse_ts(run["ended_at"]) if run["ended_at"] else None
    except (TypeError, ValueError) as exc:
        raise UsageError(f"run: bad timestamp ({exc}); use ISO-8601, e.g. 2026-10-09T13:20:00Z")
    if ended is not None and ended < started:
        raise UsageError("run: ended_at is before started_at")
    run["duration_s"] = _num_or_none(run["duration_s"], "duration", int)
    if ended is not None and run["duration_s"] is None:
        run["duration_s"] = max(0, int((ended - started).total_seconds()))
    elif ended is None and run["duration_s"] is not None:
        ended = started + timedelta(seconds=run["duration_s"])
    run["started_at"] = fmt_ts(started)
    run["ended_at"] = fmt_ts(ended) if ended else None
    for f in ("tool_calls", "tokens", "cache_read", "cache_create", "denials"):
        run[f] = _num_or_none(run[f], f, int)
    for f in ("usd_api", "pro_5h_pct", "pro_wk_pct"):
        run[f] = _num_or_none(run[f], f, float)
    run["models"] = normalize_run_models(row.get("models"))
    if run["models"]:   # the split fills what the row left out: the primary id and the cache totals
        run["model_id"] = run["model_id"] or run["models"][0]["model_id"]
        for f in ("cache_read", "cache_create"):
            if run[f] is None:
                run[f] = sum(m[f] or 0 for m in run["models"])
    run["model"] = run["model"] or ""
    run["model_id"] = run["model_id"] or ""
    run["agent"] = run["agent"] or ""
    run["source"] = run["source"] or ""
    run["note"] = run["note"] or ""
    return run


def normalize_run_models(models):
    """A run's per-model split: None (leave the stored split alone) or a list of typed rows, the most output
    first (the first is the primary model). Accepts a list of rows or a {model_id: row} dict."""
    if models is None:
        return None
    if isinstance(models, dict):
        models = [{**v, "model_id": k} for k, v in models.items()]
    if not isinstance(models, list):
        raise UsageError("run: models must be a list of {model_id, input_tokens, ...}")
    out = []
    for m in models:
        if not isinstance(m, dict) or not isinstance(m.get("model_id"), str) or not m["model_id"]:
            raise UsageError(f"run: a models row needs a model_id ({m!r})")
        row = {"model_id": m["model_id"]}
        for f in RUN_MODEL_FIELDS[1:-1]:
            row[f] = _num_or_none(m.get(f), f, int)
        row["usd_api"] = _num_or_none(m.get("usd_api"), "usd_api", float)
        out.append(row)
    return sorted(out, key=lambda m: (-(m["output_tokens"] or 0), m["model_id"]))


def write_run_models(con, run_id, models):
    if models is None:
        return
    con.execute("DELETE FROM item_run_models WHERE run_id = ?", (run_id,))
    con.executemany("INSERT INTO item_run_models (run_id, " + ",".join(RUN_MODEL_FIELDS) + ") VALUES (?"
                    + ",?" * len(RUN_MODEL_FIELDS) + ")", [[run_id] + [m[k] for k in RUN_MODEL_FIELDS] for m in models])


def insert_run(con, run):
    run = normalize_run(run)
    cur = con.execute("INSERT INTO item_runs (" + ",".join(RUN_FIELDS) + ") VALUES ("
                      + ",".join("?" for _ in RUN_FIELDS) + ")", [run[k] for k in RUN_FIELDS])
    write_run_models(con, cur.lastrowid, run["models"])


def upsert_run(con, run):
    """Insert, or rewrite in place the row with the same (num, phase, source) - the key that makes a
    repeated `record`, a re-run record idempotent. A row with no
    source (or `manual`) is always a new fact. Returns "inserted" | "updated"."""
    run = normalize_run(run)
    if run["source"] and run["source"] != "manual":
        hit = con.execute("SELECT id FROM item_runs WHERE num=? AND phase=? AND source=?",
                          (run["num"], run["phase"], run["source"])).fetchone()
        if hit:
            con.execute("UPDATE item_runs SET " + ",".join(f"{k}=?" for k in RUN_FIELDS)
                        + " WHERE id=?", [run[k] for k in RUN_FIELDS] + [hit[0]])
            write_run_models(con, hit[0], run["models"])
            return "updated"
    insert_run(con, run)
    return "inserted"


def check_notes_rows(notes, known):
    """Findings for notes whose item or retiring entry does not exist."""
    ids = {n["id"] for n in notes if n.get("id")}
    by_id = {n["id"]: n for n in notes if n.get("id")}
    out = []
    for n in notes:
        label = f"note #{n['id']}" if n.get("id") else f"a note of item #{n['num']}"
        if n["num"] not in known:
            out.append(f"{label}: no such item #{n['num']}")
        sup = n.get("superseded_by")
        if sup:
            if sup not in ids:
                out.append(f"{label}: superseded_by #{sup} points nowhere")
            elif by_id[sup]["num"] != n["num"]:
                out.append(f"{label}: superseded_by #{sup} belongs to item #{by_id[sup]['num']}")
    return out


def check_briefs_rows(briefs, known):
    """Findings for brief rows: each names an existing item, revs are 1..n contiguous per item."""
    findings, revs = [], {}
    for b in briefs:
        if b["num"] not in known:
            findings.append(f"brief #{b['num']} rev {b['rev']}: no such item")
        if not isinstance(b["rev"], int) or isinstance(b["rev"], bool) or b["rev"] < 1:
            findings.append(f"brief #{b['num']}: rev {b['rev']!r} is not a positive integer")
            continue
        revs.setdefault(b["num"], []).append(b["rev"])
    for num, rs in sorted(revs.items()):
        if sorted(rs) != list(range(1, len(rs) + 1)):
            findings.append(f"brief #{num}: revs {sorted(rs)} are not 1..{len(rs)} contiguous")
    return findings


def check_runs(runs, known):
    """Findings for run rows: the item exists, the closed sets, ended >= started, and a duration that
    agrees (within a second) with the two timestamps when all three are set."""
    findings = []
    for i, r in enumerate(runs, 1):
        label = f"run {i} (item {r.get('num')}, {r.get('phase')}, {r.get('source') or 'no source'})"
        if r.get("num") not in known:
            findings.append(f"{label}: item {r.get('num')} does not exist")
        if r.get("phase") not in RUN_PHASES:
            findings.append(f"{label}: phase {r.get('phase')!r} not in {RUN_PHASES}")
        if r.get("route") not in RUN_ROUTES:
            findings.append(f"{label}: route {r.get('route')!r} not in {RUN_ROUTES}")
        try:
            started = parse_ts(r.get("started_at"))
            ended = parse_ts(r["ended_at"]) if r.get("ended_at") else None
        except (TypeError, ValueError):
            findings.append(f"{label}: started_at/ended_at is not ISO-8601")
            continue
        if ended is not None and ended < started:
            findings.append(f"{label}: ended_at is before started_at")
        elif ended is not None and r.get("duration_s") is not None \
                and abs((ended - started).total_seconds() - r["duration_s"]) > 1:
            findings.append(f"{label}: duration_s {r['duration_s']} disagrees with "
                            f"started_at..ended_at ({int((ended - started).total_seconds())} s)")
    return findings


def fmt_cell(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{round(v, 4):g}"
    return str(v)


def print_rows(rows, cols):
    print("| " + " | ".join(cols) + " |")
    print("|" + "|".join("---" for _ in cols) + "|")
    for r in rows:
        print("| " + " | ".join(escape_cell(fmt_cell(r[c])) for c in cols) + " |")


def dur_text(seconds):
    s = int(seconds or 0)
    h, rem = divmod(s, 3600)
    return f"{h}h{rem // 60:02d}m" if h else f"{rem // 60}m{rem % 60:02d}s"


def cost_summary(root, num):
    """The one-line cost of an item for `show`, or None when it has no runs (or the master is schema 2)."""
    try:
        con = connect_db(db_path(root))
        try:
            if con.execute("PRAGMA user_version").fetchone()[0] < 3:
                return None
            row = con.execute("SELECT * FROM item_cost WHERE num = ?", (num,)).fetchone()
        finally:
            con.close()
    except (sqlite3.DatabaseError, SystemExit):
        return None
    if not row:
        return None
    bits = [f"{row['runs']} run(s)", dur_text(row["total_s"])]
    if row["usd_api"] is not None:
        bits.append(f"${row['usd_api']:.2f} api-equiv")
    return ", ".join(bits)


def require_item(root, num):
    if num not in {r["num"] for r in load_master(root)}:
        die_usage(f"no item {num}")


def cmd_run_add(args):
    require_item(_root, args.num)
    try:
        models = json.loads(args.models) if args.models else None
    except ValueError as exc:
        raise UsageError(f"run: --models is not JSON ({exc})")
    row = {"num": args.num, "phase": args.phase, "route": args.route, "model": args.model, "agent": args.agent,
           "model_id": args.model_id, "started_at": args.started or now_ts(), "ended_at": args.ended,
           "duration_s": args.duration, "tool_calls": args.calls, "tokens": args.tokens,
           "cache_read": args.cache_read, "cache_create": args.cache_create, "usd_api": args.usd,
           "pro_5h_pct": args.pro_5h, "pro_wk_pct": args.pro_wk, "denials": args.denials,
           "source": args.source or "manual", "note": args.note, "models": models}
    run = normalize_run(row)
    con = open_rw(_root)
    try:
        with con:
            how = upsert_run(con, run)
    except sqlite3.IntegrityError as exc:
        raise UsageError(f"refusing an inconsistent run: {exc}")
    finally:
        con.close()
    say(f"run: item {run['num']} {run['phase']} {run['route']} {run['agent'] or '-'} "
        f"{run['model_id'] or run['model'] or '-'} {how} "
        f"({run['started_at']}, {fmt_cell(run['duration_s'])} s, usd {fmt_cell(run['usd_api'])})")
    if args.json:
        print(json.dumps({"ok": True, "run": run, "result": how}, ensure_ascii=False, indent=2))
    return EXIT_OK


def cmd_run_list(args):
    runs, _rates = read_cost_tables(_root)
    if args.num is not None:
        runs = [r for r in runs if r["num"] == args.num]
    if args.json:
        print(json.dumps(runs, ensure_ascii=False, indent=2))
        return EXIT_OK
    if not runs:
        say("(no runs)")
        return EXIT_OK
    for r in runs:
        r["duration"] = dur_text(r["duration_s"]) if r["duration_s"] is not None else None
    print_rows(runs, ["num", "phase", "route", "agent", "model_id", "started_at", "duration", "tool_calls",
                      "cache_read", "usd_api", "pro_5h_pct", "pro_wk_pct", "denials", "source", "note"])
    return EXIT_OK


# ---- run acceptance: one row per run's acceptance result; `run status` = the run count + the newest row

def last_acceptance(num):
    """The item's newest item_acceptance row, or None."""
    rows = read_acceptance(_root, num)
    return rows[-1] if rows else None


def run_status(num):
    """-> dict(runs, last_acceptance): `runs` counts the item's item_runs rows of phase `run`; `last_acceptance` is
    its newest item_acceptance row ({num, at, acceptance, source}) or None."""
    runs = sum(1 for r in read_cost_tables(_root)[0] if r["num"] == num and r["phase"] == "run")
    return {"runs": runs, "last_acceptance": last_acceptance(num)}


def cmd_run_status(args):
    require_item(_root, args.num)
    st = run_status(args.num)
    if args.json:
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return EXIT_OK
    say(f"runs: {st['runs']}")
    a = st["last_acceptance"]
    say("last_acceptance: " + (f"{a['acceptance']} ({a['at']}, {a['source'] or '-'})" if a else "none"))
    return EXIT_OK


def cmd_run_acceptance(args):
    """`run acceptance N pass|fail|not-run [--source S]` - append one item_acceptance row (a linked worktree may)."""
    require_item(_root, args.num)
    row = {"num": args.num, "at": now_ts(), "acceptance": args.acceptance, "source": args.source or "manual"}
    con = open_rw(_root)
    try:
        with con:
            con.execute("INSERT INTO item_acceptance (" + ",".join(ACCEPTANCE_FIELDS) + ") VALUES (?,?,?,?)",
                        [row[k] for k in ACCEPTANCE_FIELDS])
    except sqlite3.IntegrityError as exc:
        raise UsageError(f"refusing an inconsistent acceptance row: {exc}")
    finally:
        con.close()
    say(f"acceptance: item {row['num']} {row['acceptance']} ({row['source']}, {row['at']})")
    if args.json:
        print(json.dumps({"ok": True, "row": row}, ensure_ascii=False, indent=2))
    return EXIT_OK


def cmd_cost(args):
    con = connect_db(db_path(_root))
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < 3:
            say("(no runs: schema 2 master; any write or `roadmap migrate` upgrades it)")
            return EXIT_OK
        if args.by_agent and con.execute("PRAGMA user_version").fetchone()[0] < 4:
            say("(no agent_cost: schema 3 master; any write or `roadmap migrate` upgrades it)")
            return EXIT_OK
        if args.by_model and con.execute("PRAGMA user_version").fetchone()[0] < 7:
            say("(no model_cost: pre-schema-7 master; any write or `roadmap migrate` upgrades it)")
            return EXIT_OK
        if args.by_model:
            cols = ["model_id", "agent", "phase", "runs", "input_tokens", "output_tokens", "cache_read",
                    "cache_create", "usd_api"]
            rows = (con.execute("SELECT m.model_id, r.agent, r.phase, COUNT(*) AS runs,"
                                " SUM(m.input_tokens) AS input_tokens, SUM(m.output_tokens) AS output_tokens,"
                                " SUM(m.cache_read) AS cache_read, SUM(m.cache_create) AS cache_create,"
                                " SUM(m.usd_api) AS usd_api FROM item_run_models m JOIN item_runs r"
                                " ON r.id = m.run_id WHERE r.num = ? GROUP BY m.model_id, r.agent, r.phase"
                                " ORDER BY m.model_id, r.agent, r.phase", (args.num,))
                    if args.num is not None
                    else con.execute("SELECT * FROM model_cost ORDER BY model_id, agent, phase")).fetchall()
        elif args.by_agent:
            cols = ["agent", "model", "phase", "runs", "total_s", "usd_api", "usd_api_per_hour"]
            rows = (con.execute(f"SELECT agent, model, phase, COUNT(*) AS runs, {COST_AGG} FROM item_runs"
                                " WHERE num = ? GROUP BY agent, model, phase ORDER BY agent, model, phase",
                                (args.num,))
                    if args.num is not None
                    else con.execute("SELECT * FROM agent_cost ORDER BY agent, model, phase")).fetchall()
        elif args.by_route:
            cols = ["route", "phase", "runs", "total_s", "usd_api", "usd_api_per_hour"]
            rows = (con.execute(f"SELECT route, phase, COUNT(*) AS runs, {COST_AGG} FROM item_runs"
                                " WHERE num = ? GROUP BY route, phase ORDER BY route, phase", (args.num,))
                    if args.num is not None
                    else con.execute("SELECT * FROM route_cost ORDER BY route, phase")).fetchall()
        else:
            cols = ["num", "runs", "run_s", "orch_s", "total_s", "usd_api", "usd_api_per_hour"]
            rows = (con.execute("SELECT * FROM item_cost WHERE num = ?", (args.num,))
                    if args.num is not None
                    else con.execute("SELECT * FROM item_cost ORDER BY num")).fetchall()
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()
    rows = [dict(r) for r in rows]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return EXIT_OK
    if not rows:
        say("(no runs)")
        return EXIT_OK
    print_rows(rows, cols)
    return EXIT_OK





def _body_arg(path):
    """The text of --file PATH (`-` = stdin)."""
    if path == "-":
        return sys.stdin.read()
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError as exc:
        die_usage(f"cannot read {path}: {exc}")


# ---------------------------------------------------------------- verification plans (item 611, schema 11)
# The live-verification plan an item carries from its grilling: the steps run on live after delivery, their expected
# output, and the verdict - `auto` (an agent runs it alone: startcheck, observe db/console/logs, .wth client-rpc) or
# `human` (the user in a client). EVERY move to delivered sends an item whose latest plan is `auto` to `verifying`
# instead; the main session (or the queue drainer) runs it and records `verify N --auto | --fail`.

def _has_command(text):
    return "```" in text or bool(re.search(r"`[^`\n]+`", text))


def vplan_check(body, verdict):
    """THE plan format rule: an "expected" statement always; an `auto` plan also needs numbered steps
    (`1. `), each with its own command (a fenced block or a backticked span) and its own expected text - checked
    with the drainer's own parser (tools/lib/vplan_steps.py), which runs each step's first command and judges its
    output against that step's expected text (items 739, 759). A `human` plan may be client steps alone."""
    errors = []
    if not body.strip():
        errors.append("the plan is empty")
    if "expected" not in body.lower():
        errors.append("the plan has no \"expected\" output statement")
    if verdict == "auto":
        if not _has_command(body):
            errors.append("an auto plan has no command (a fenced block or a `backticked` line)")
        else:
            errors.extend(vplan_steps.step_errors(body))
    return errors


def _plan_warnings(body, args):
    """The dry-run warnings (item 715): the plan's `observe db` SELECTs explained on live; never refuses."""
    if getattr(args, "no_dry_run", False):
        return []
    return vplan_steps.dry_run_warnings(body, runner=_explain_runner)


def _explain_runner(database, sql):
    return vplan_steps.observe_explain(database, sql)


def _vplan_rows(num):
    return [v for v in read_verify(_root)[0] if v["num"] == num]


def latest_vplan(con, num):
    """The item's latest plan row on an open connection; None without one (or on a pre-schema-11 master)."""
    try:
        row = con.execute("SELECT " + ",".join(VPLAN_FIELDS) + " FROM item_verify_plans WHERE num = ?"
                          " ORDER BY rev DESC LIMIT 1", (num,)).fetchone()
    except sqlite3.OperationalError:
        return None
    return dict(row) if row else None


def delivery_lifecycle(num, con=None):
    """What `delivered` means for this item: `verifying` when its latest plan is auto, `delivered` (awaiting the
    user) when it is human, `verified` when there is no plan - nothing to check on live."""
    own = con is None
    con = con or connect_db(db_path(_root))
    try:
        plan = latest_vplan(con, num)
    finally:
        if own:
            con.close()
    if plan is None:
        return "verified"
    return "verifying" if plan["verdict"] == "auto" else "delivered"


def say_verifying(num):
    say(f"verify: #{num} has an auto plan -> verifying. Run it (`roadmap vplan show {num}`; after the live watch "
        f"when it was promoted), then `roadmap verify {num} --auto -m \"<evidence>\"` on a pass or "
        f"`roadmap verify {num} --auto --fail -m \"<what failed>\"` (-> auto-verify-failed, for a person to settle)")


def vplan_summary(num):
    plans, runs = read_verify(_root)
    plan = next((v for v in reversed(plans) if v["num"] == num), None)
    if plan is None:
        return "no plan (`roadmap vplan set N --verdict auto|human --file F`)"
    tries = [v for v in runs if v["num"] == num]
    last = f"; last attempt {tries[-1]['result']} {tries[-1]['at']} ({tries[-1]['runner']})" if tries else ""
    return f"{plan['verdict']} (plan rev {plan['rev']}, `roadmap vplan show {num}`){last}"


def cmd_vplan(args):
    op, num = args.vplan_cmd, args.num
    require_item(_root, num)
    rows = _vplan_rows(num)
    if op == "show":
        if not rows:
            die_usage(f"item {num} has no verification plan")
        row = rows[-1] if args.rev is None else next((v for v in rows if v["rev"] == args.rev), None)
        if row is None:
            die_usage(f"item {num} has no plan rev {args.rev}")
        if args.json:
            print(json.dumps({k: row[k] for k in VPLAN_FIELDS}, ensure_ascii=False, indent=2))
            return EXIT_OK
        say(f"# item {num} live verification - plan rev {row['rev']}, verdict {row['verdict']}"
            f" ({row['created_at']}, {row['source'] or '-'})")
        sys.stdout.write(row["body"] if row["body"].endswith("\n") else row["body"] + "\n")
        return EXIT_OK
    if op == "set":
        body = _body_arg(args.file)
        errors = vplan_check(body, args.verdict)
        if errors:
            die_usage(f"refusing the plan: " + "; ".join(errors))
        rec = next(r for r in load_master(_root) if r["num"] == num)
        con = open_rw(_root)
        try:
            with con:
                rev = (con.execute("SELECT MAX(rev) FROM item_verify_plans WHERE num = ?", (num,)).fetchone()[0] or 0) + 1
                con.execute("INSERT INTO item_verify_plans (" + ",".join(VPLAN_FIELDS) + ") VALUES (?,?,?,?,?,?)",
                            (num, rev, args.verdict, now_ts(), args.source, body))
                # a plan set after delivery (the backfill) moves the item at once: delivered <-> verifying
                to = delivery_lifecycle(num, con)
                moved = rec["lifecycle"] != to and set_lifecycle(con, num, to, ("delivered", "verifying"))
        except sqlite3.IntegrityError as exc:
            raise UsageError(f"refusing an inconsistent plan: {exc}")
        finally:
            con.close()
        for w in _plan_warnings(body, args):
            print(w, file=sys.stderr)
        say(f"vplan: item {num} rev {rev} ({args.verdict}, {args.source})")
        if moved:
            say(f"vplan: #{num} {rec['lifecycle']} -> {to}")
            if to == "verifying":
                say_verifying(num)
        refresh_statusline(_root)
        return EXIT_OK
    if op == "check":
        if args.file:
            body, verdict = _body_arg(args.file), args.verdict
            if verdict is None:
                die_usage("check --file needs --verdict auto|human")
        elif rows:
            body, verdict = rows[-1]["body"], rows[-1]["verdict"]
        else:
            die_usage(f"item {num} has no verification plan")
        errors = vplan_check(body, verdict)
        warnings = [] if errors else _plan_warnings(body, args)
        if args.json:
            print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings}, indent=2))
        elif errors:
            say(f"plan #{num}: {len(errors)} finding(s):")
            for e in errors:
                say(f"  - {e}")
        else:
            say(f"ok: plan #{num} ({verdict})")
        if warnings and not args.json:
            for w in warnings:
                say(w)
        return EXIT_FINDINGS if errors else EXIT_OK
    if op == "log":
        tries = [v for v in read_verify(_root)[1] if v["num"] == num]
        if args.json:
            print(json.dumps({"plans": [{k: v[k] for k in VPLAN_FIELDS if k != "body"} for v in rows],
                              "attempts": tries}, ensure_ascii=False, indent=2))
            return EXIT_OK
        for v in rows:
            first = next((ln.strip() for ln in v["body"].splitlines() if ln.strip()), "")
            say(f"rev {v['rev']}  {v['created_at']}  {v['verdict']}  {v['source'] or '-'}  {first[:60]}")
        for t in tries:
            say(f"attempt {t['at']}  {t['result']}  {t['runner']}  plan rev {t['plan_rev'] or '-'}  {one_line(t['evidence'], 60)}")
        if not rows and not tries:
            say(f"item {num}: no plan, no attempt")
        return EXIT_OK
    return EXIT_USAGE


# ---------------------------------------------------------------- processes, lifecycle moves, the prompt hook

def _proc_start(pid):
    """Field 22 of /proc/<pid>/stat (start time in ticks); None when the process is gone or a zombie."""
    try:
        with open(f"/proc/{int(pid)}/stat") as fh:
            stat = fh.read()
        rest = stat[stat.rindex(")") + 2:].split()
        return None if rest[0] in ("Z", "X") else int(rest[19])
    except (OSError, ValueError, IndexError, TypeError):
        return None


def _pid_alive(row):
    if not row.get("pid"):
        return False
    start = _proc_start(row["pid"])
    return start is not None and (row.get("pid_start") is None or start == row["pid_start"])


def refresh_statusline(root):
    """Re-cache the status-line facts now, detached, so a lifecycle change shows without waiting for the status
    line's 60 s TTL. A missing script or a failure is ignored."""
    try:
        cmd = shlex.split(os.environ.get("WOW_REFRESH_CMD") or os.path.join(root, "tools/hooks/statusline-refresh.sh"))
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except (OSError, ValueError):
        pass


def set_lifecycle(con, num, to, only_from=None):
    """The tool-driven lifecycle move (item 602), inside the caller's transaction; `only_from` limits it to an
    item still in one of those lifecycles. Returns whether the row changed."""
    sql, params = "UPDATE items SET lifecycle=? WHERE num=?", [to, num]
    if only_from:
        sql += " AND lifecycle IN (" + ",".join("?" * len(only_from)) + ")"
        params += list(only_from)
    return con.execute(sql, params).rowcount > 0


def _linked_worktree(root):
    """Whether `root` is a linked git worktree (git-dir != git-common-dir); its CLI reads the shared master and
    writes it only through the worktree-allowed verbs (item 721). A non-git root or a git failure is not one."""
    try:
        out = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-dir",
                              "--git-common-dir"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    dirs = out.stdout.split()
    return out.returncode == 0 and len(dirs) == 2 and os.path.realpath(dirs[0]) != os.path.realpath(dirs[1])


def _prompt_item(text, open_items):
    """The one open item the prompt names (`item N`, `#N`, `work on N`); a bare number never counts."""
    phrase_re = re.compile(r"\b(?:item|roadmap|work(?:ing)? on)\s+#?(\d{2,4})\b|(?:^|[\s(])#(\d{2,4})\b", re.I)
    hits = {int(a or b) for a, b in phrase_re.findall(text or "")} & set(open_items)
    return next(iter(hits)) if len(hits) == 1 else None


CLAIMS = {"open": "in-progress"}   # `work on N` (item 602)
CLAIMED_LIFECYCLES = ("in-progress",) + TRANSIT_LIFECYCLES


def _claim(root, num, lifecycle):
    """`work on N` takes an open item (-> in-progress); -> the new lifecycle or None."""
    to = CLAIMS.get(lifecycle)
    if to is None:
        return None
    con = open_rw(root)
    try:
        with con:
            moved = set_lifecycle(con, num, to, (lifecycle,))
    finally:
        con.close()
    return to if moved else None


def _session_title(num, what, limit=60):
    """`Item N: <what>`, whitespace collapsed, cut at a word boundary to at most `limit` characters (`…` when cut)."""
    head = f"Item {num}: "
    words = " ".join(str(what or "").split())
    if len(head) + len(words) <= limit:
        return head + words
    room = limit - len(head) - 1
    cut = words[:room]
    if words[room] != " " and " " in cut:    # mid-word: back up to the last whole word
        cut = cut.rsplit(" ", 1)[0]
    return head + cut.rstrip() + "…"


def _prompt_context(root):
    """(line, title): the `[roadmap] item N: …` context line for a prompt that names exactly one open item, and the
    session title for a `work on N` prompt on an item it claims or that is in-progress; "" for each when absent."""
    try:
        data = json.loads(sys.stdin.read())
        text = data.get("prompt") or ""
        current = data.get("session_title")
    except (ValueError, AttributeError):
        return "", ""
    recs = load_master(root)
    num = _prompt_item(text, {r["num"] for r in recs if r["lifecycle"] not in TERMINAL_LIFECYCLES})
    if num is None:
        return "", ""
    rec = next(r for r in recs if r["num"] == num)
    lifecycle = rec["lifecycle"]
    work_on = bool(re.search(rf"\bwork(?:ing)? on\s+#?{num}\b", text, re.I))
    claimed = _claim(root, num, lifecycle) if work_on else None
    title = ""
    if work_on and (claimed or lifecycle == "in-progress"):
        title = _session_title(num, rec.get("what"))
        if title == current:
            title = ""
    if claimed:
        line = f"[roadmap] item {num}: lifecycle {lifecycle} -> {claimed} (claimed for this session)"
    elif lifecycle in CLAIMED_LIFECYCLES:
        line = (f"[roadmap] item {num}: lifecycle {lifecycle} (held - unless this session took it, another "
                f"session holds it: ask the user before touching it)")
    else:
        line = f"[roadmap] item {num}: lifecycle {lifecycle}"
    lifecycle = claimed or lifecycle
    if lifecycle in TRANSIT_LIFECYCLES:
        line += "; a framework integrate/promote is running on it -> wait; do not integrate or promote it"
    elif lifecycle == "integrated":
        line += f"; on the bots branch, not live -> tools/framework/framework promotion promote --item {num}"
    elif lifecycle == "open":
        line += f"; a prompt saying `work on {num}` claims it (open -> in-progress)"
    return line, title


def cmd_prompt_context(args):
    """The UserPromptSubmit hook: never fails, silent on any error."""
    try:
        line, title = _prompt_context(_root)
    except (Exception, SystemExit):
        line, title = "", ""
    if line and title:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": line, "sessionTitle": title}}))
    elif line:
        print(line)
    return EXIT_OK


UMBRELLA_QUALIFIER = "umbrella"   # a landing records its evidence but leaves such an item's lifecycle alone
TRANSIT_DONE = {"integrating": "integrated", "promoting": "delivered"}


def transit_rows(root, reconcile=True):
    """The item_transit rows; a row whose process is gone is reverted (its item back to `prev`) and dropped,
    with a stderr line naming it. [] for a pre-schema-9 master."""
    con = connect_db(db_path(root))
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < 9:
            return []
        rows = [dict(r) for r in con.execute("SELECT " + ",".join(TRANSIT_FIELDS) + " FROM item_transit ORDER BY num")]
    finally:
        con.close()
    dead = [r for r in rows if not _pid_alive(r)]
    if not (reconcile and dead):
        return rows
    con = open_rw(root)
    try:
        with con:
            for r in dead:
                set_lifecycle(con, r["num"], r["prev"], (r["lifecycle"],))
                con.execute("DELETE FROM item_transit WHERE num=?", (r["num"],))
    finally:
        con.close()
    for r in dead:
        print(f"roadmap: item {r['num']} {r['lifecycle']} process gone (pid {r['pid']}); back to {r['prev']}",
              file=sys.stderr)
    return [r for r in rows if r not in dead]


def cmd_transit(args):
    """integrating/promoting held by a live process (item 602): `begin` takes the items, `end --ok` moves them on
    (integrated / delivered), `end --fail` puts them back where they were. The framework CLI calls these."""
    if args.transit_cmd == "status":
        rows = transit_rows(_root)
        if getattr(args, "json", False):
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        for r in [] if getattr(args, "json", False) else rows:
            say(f"item {r['num']}: {r['lifecycle']} (pid {r['pid']}, since {r['started_at']}, back to {r['prev']} on failure)")
        if not rows and not getattr(args, "json", False):
            say("(no item in transit)")
        return EXIT_OK
    nums = parse_nums(args.nums, "N")
    if not nums:
        die_usage("transit needs at least one item number")
    held = {r["num"]: r for r in transit_rows(_root)}
    by_num = {r["num"]: r for r in load_master(_root)}
    if args.transit_cmd == "begin":
        for n in nums:
            if n not in by_num:
                die_usage(f"no item {n}")
            if n in held:
                h = held[n]
                die_usage(f"item {n} is already {h['lifecycle']} (pid {h['pid']}, since {h['started_at']}); "
                          f"another session is on it - wait, or ask the user")
            if by_num[n]["lifecycle"] in TERMINAL_LIFECYCLES + ("deferred",):
                die_usage(f"item {n} is {by_num[n]['lifecycle']}; only an open item can be {args.to}")
        pid = args.pid or os.getppid()
        con = open_rw(_root)
        try:
            with con:
                for n in nums:
                    con.execute("INSERT INTO item_transit (num,lifecycle,prev,pid,pid_start,started_at) VALUES (?,?,?,?,?,?)",
                                (n, args.to, by_num[n]["lifecycle"], pid, _proc_start(pid), now_ts()))
                    set_lifecycle(con, n, args.to)
        finally:
            con.close()
        say(f"transit: {', '.join(f'#{n}' for n in nums)} {args.to} (pid {pid})")
        refresh_statusline(_root)
        return EXIT_OK
    # end
    missing = [n for n in nums if n not in held]
    if missing:
        die_usage(f"no transit row for {', '.join(f'#{n}' for n in missing)} (begin was never run, or the process died "
                  f"and the item was already put back)")
    stamp = now_ts()
    delivered = []
    con = open_rw(_root)
    try:
        with con:
            for n in nums:
                h = held[n]
                if args.ok:
                    rec = by_num[n]
                    to = TRANSIT_DONE[h["lifecycle"]]
                    if rec.get("qualifier") == UMBRELLA_QUALIFIER:   # the umbrella's goal is not met by one landing
                        label, to = to, h["prev"]
                    else:
                        if to == "delivered":
                            to = delivery_lifecycle(n, con)
                        label = to
                    line = f"{label} {stamp}" + (f" ({args.evidence})" if args.evidence else "")
                    old = str(rec.get("delivered") or "").strip()
                    con.execute("UPDATE items SET lifecycle=?, delivered=?, date=COALESCE(?, date) WHERE num=?",
                                (to, f"{old}; {line}" if old else line,
                                 _date.today().isoformat() if to in TERMINAL_LIFECYCLES else None, n))
                else:
                    to = h["prev"]
                    set_lifecycle(con, n, to, (h["lifecycle"],))
                con.execute("DELETE FROM item_transit WHERE num=?", (n,))
                say(f"transit: #{n} {h['lifecycle']} -> {to}")
                if to == "verifying":
                    say_verifying(n)
                if args.ok and to in USAGE_FINAL_LIFECYCLES:
                    delivered.append(n)
    finally:
        con.close()
    for n in delivered:   # the item left the work: mirror its runs now, no later `record` may come
        record_runs_from_usage(n)
    refresh_statusline(_root)
    return EXIT_OK


def cmd_migrate(args):
    con = connect_db(db_path(_root))
    try:
        upgraded = ensure_schema(con)
    finally:
        con.close()
    say(f"migrate: schema {SCHEMA_VERSION} " + (f"(upgraded from {upgraded})" if upgraded else "(already current)"))
    return EXIT_OK


# ---------------------------------------------------------------- the merge queue (item_queue, schema 13, item 720)
# Approval is a mechanical gate (no LLM review; the user's review decides, the PreToolUse hook checks their approval
# and the newest `run acceptance` row): the branch exists and its tip is the SHA being approved, a slice head passes
# the integration guards, and (--auto) the latest vplan verdict is `auto`. Item 736: `queue add` is a client of the one queue daemon (`tools/queue/drain
# serve`, started on demand, exits when the queue stays empty), which runs that gate (`queue add --direct`), inserts
# the row and lands every queued head until none is left.

def queue_runtime():
    """$RUNTIME_ROOT, derived from the master's own location so a fixture master's daemon log stays inside its temp tree."""
    return os.path.dirname(os.path.dirname(master_path(_root)))


QUEUE_SOCKET_DEFAULT = "wowmidnight-merge-queue"
QUEUE_DAEMON_PATH = ["/.bun/bin", "/.local/bin", "/.cargo/bin"]   # item 664: a bare PATH lost bun mid-watch


def queue_socket():
    """The daemon's Linux abstract socket address (item 736): bind() is the singleton, the kernel frees it on exit."""
    return "\0" + (os.environ.get("WOW_QUEUE_SOCKET") or QUEUE_SOCKET_DEFAULT)


def _queue_call(req, timeout=600):
    """One JSON request line -> one JSON reply, or None when no daemon is listening (or one closed before it read this)."""
    import socket
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        try:
            s.connect(queue_socket())
        except (ConnectionRefusedError, FileNotFoundError):
            return None
        buf = b""
        try:
            s.sendall((json.dumps(req) + "\n").encode())
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        except (ConnectionResetError, BrokenPipeError):
            return None   # an exiting daemon closed its socket on a connection it had not accepted
        return json.loads(buf) if buf.strip() else {"ok": False, "error": "the queue daemon closed the connection"}
    finally:
        s.close()


def _queue_spawn():
    """Start `drain serve` detached: its own session, CLAUDE_* dropped, a PATH that has bun, output to queue/daemon.log."""
    argv = (shlex.split(os.environ["WOW_QUEUE_DAEMON_CMD"]) if os.environ.get("WOW_QUEUE_DAEMON_CMD")
            else [os.path.join(main_checkout(), "tools", "queue", "drain"), "serve"])
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    home = os.path.expanduser("~")
    env["PATH"] = os.pathsep.join([home + d for d in QUEUE_DAEMON_PATH] + [env.get("PATH") or "/usr/local/bin:/usr/bin:/bin"])
    logf = os.path.join(queue_runtime(), "queue", "daemon.log")
    os.makedirs(os.path.dirname(logf), exist_ok=True)
    with open(logf, "a") as log:
        subprocess.Popen(argv, cwd=main_checkout(), env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         start_new_session=True, close_fds=True)


def queue_rpc(req):
    """Call the queue daemon, starting it first when none is listening (item 736) -> the reply dict."""
    import time
    reply = _queue_call(req)
    if reply is not None:
        return reply
    _queue_spawn()
    for delay in (0.1, 0.2, 0.4, 0.8, 1.5, 2.0, 2.0, 3.0):
        time.sleep(delay)
        reply = _queue_call(req)
        if reply is not None:
            return reply
    return {"ok": False, "error": f"the queue daemon did not come up (see {os.path.join(queue_runtime(), 'queue', 'daemon.log')})"}


def _queue_rows(root=None, nums=None):
    con = connect_db(db_path(root or _root))
    try:
        if not _has_table(con, "item_queue"):
            return []
        rows = [dict(r) for r in con.execute("SELECT " + ",".join(QUEUE_FIELDS) + " FROM item_queue ORDER BY id")]
    finally:
        con.close()
    return [r for r in rows if nums is None or r["num"] in nums]


def _queue_repo(kind):
    """The git repo a head's branch lives in: this repository (main checkout) or the framework clone ($SRC)."""
    if kind == "slice":
        return os.environ.get("SRC") or os.path.join(main_checkout(), "trinitycore")
    return os.environ.get("WOW_QUEUE_REPO") or main_checkout()


def _queue_kind(num, branch=None):
    """The head's kind when --kind is not given: a `slice/` branch is a slice head; with no --branch, whichever of
    a repo head (work/i<N> or tooling/i<N>, the main checkout) and slice/i<N> (the framework clone) exists - repo
    when neither does, None when both do."""
    if branch:
        return "slice" if branch.startswith("slice/") else "repo"
    have = {"slice"} if _branch_exists("slice", f"slice/i{num}") else set()
    if _repo_branch(num):
        have.add("repo")
    if len(have) == 2:
        return None
    return "slice" if have == {"slice"} else "repo"


def _branch_exists(kind, branch):
    return _git(_queue_repo(kind), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0


def _repo_branch(num):
    """The item's default repo-head branch that exists (work/i<N> first), or None."""
    return next((f"{p}i{num}" for p in REPO_BRANCH_PREFIXES if _branch_exists("repo", f"{p}i{num}")), None)


def _integration_guard(branch):
    """framework/lib/guards.mjs `integration --targets --branches B` (what `work integrate` runs) -> the refusal text or None."""
    argv = (shlex.split(os.environ["WOW_QUEUE_GUARD_CMD"]) if os.environ.get("WOW_QUEUE_GUARD_CMD")
            else ["bun", os.path.join(main_checkout(), "framework", "lib", "guards.mjs")]) \
        + ["integration", "--targets", "--branches", branch]
    try:
        p = subprocess.run(argv, cwd=main_checkout(), capture_output=True, text=True, errors="replace", timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"the guards did not run: {exc}"
    if p.returncode == 0 and branch in p.stdout.split():
        return None
    lines = (p.stderr or p.stdout).strip().splitlines()
    return "\n".join([ln for ln in lines if ln.startswith("guards: blocked")] or lines[-5:]
                     or [f"exit {p.returncode}, {branch} not among the targets"])


QUEUE_COMPANION_PATHS = ("configs/", "tools/boss-event-compiler/")


def _queue_conf_gate(num, kind, conf_branch, conf_sha):
    """A slice head's companion conf branch -> (tip, None) or (None, refusal). The branch lives in this repository,
    exists, is at the approved sha, and its diff against main touches only configs/ and tools/boss-event-compiler/
    (a compiler change lands with the regenerated SQL the slice carries)."""
    if kind != "slice":
        return None, f"item {num}: --conf-branch rides a slice head; a repo head carries its configs/ change itself"
    repo = _queue_repo("repo")
    proc = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{conf_branch}")
    tip = proc.stdout.strip()
    if proc.returncode != 0 or not tip:
        return None, f"item {num}: conf branch {conf_branch} does not exist in {repo}"
    if conf_sha and not tip.startswith(conf_sha):
        return None, f"item {num}: conf branch {conf_branch} tip is {tip[:12]}, not the approved {conf_sha[:12]}"
    diff = _git(repo, "diff", "--name-only", f"main...{conf_branch}")
    if diff.returncode != 0:
        return None, f"item {num}: cannot diff {conf_branch} against main: {diff.stderr.strip()}"
    files = diff.stdout.split()
    if not files:
        return None, f"item {num}: conf branch {conf_branch} changes nothing against main"
    outside = [f for f in files if not f.startswith(QUEUE_COMPANION_PATHS)]
    if outside:
        return None, (f"item {num}: conf branch {conf_branch} touches files outside configs/ and tools/boss-event-compiler/ ({', '.join(outside[:5])}); "
                      f"a full repo head is a separate `queue add --kind repo` row")
    return tip, None


def queue_add(num, sha=None, kind=None, branch=None, auto=False, by="main", conf_branch=None, conf_sha=None):
    """Approve and enqueue one head -> (row dict, None) or (None, one-line refusal). `conf_branch` names a companion
    root-repo branch (configs/ only) that lands with a slice head as one landing."""
    require_item(_root, num)
    kind = QUEUE_KIND_ALIASES.get(kind, kind) or _queue_kind(num, branch)
    if kind is None:
        return None, (f"item {num}: both a repo head (work/i{num}) and slice/i{num} exist; name the head with --kind repo|slice")
    branch = branch or (f"slice/i{num}" if kind == "slice" else (_repo_branch(num) or f"work/i{num}"))
    plan = (_vplan_rows(num) or [None])[-1]
    if auto and not (plan and plan["verdict"] == "auto"):
        return None, f"item {num}: --auto needs the latest vplan verdict to be auto (it is {plan['verdict'] if plan else 'none'})"
    # item 704: a plan set before item 759's format rule reached the drainer, which ran a prose word as its command
    perrors = plan and vplan_check(plan["body"], plan["verdict"])
    if perrors:
        return None, f"item {num}: plan rev {plan['rev']} fails `vplan check`: " + "; ".join(perrors)
    proc = _git(_queue_repo(kind), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    tip = proc.stdout.strip()
    if proc.returncode != 0 or not tip:
        return None, f"item {num}: branch {branch} does not exist in {_queue_repo(kind)}"
    if sha and not tip.startswith(sha):
        return None, f"item {num}: branch {branch} tip is {tip[:12]}, not the approved {sha[:12]}"
    if kind == "slice":   # item 736: the integrator's own gate, now at enqueue (638 failed it a minute after `add`)
        why = _integration_guard(branch)
        if why:
            return None, f"item {num}: the integration guards refuse {branch}:\n{why}"
    conf_tip = ""
    if conf_branch:
        conf_tip, why = _queue_conf_gate(num, kind, conf_branch, conf_sha)
        if why:
            return None, why
    if any(r["num"] == num and r["state"] in ("queued", "landing") for r in _queue_rows(nums={num})):
        return None, f"item {num}: already in the queue"
    stamp = now_ts()
    con = open_rw(_root)
    try:
        with con:
            cur = con.execute("INSERT INTO item_queue (num,kind,branch,sha,approved_by,approved_at,state,updated_at,"
                              "conf_branch,conf_sha) VALUES (?,?,?,?,?,?, 'queued', ?,?,?)",
                              (num, kind, branch, tip, "auto" if auto else by, stamp, stamp, conf_branch or "", conf_tip))
            rid = cur.lastrowid
    finally:
        con.close()
    return next(r for r in _queue_rows() if r["id"] == rid), None


QUEUE_LOG_MARKS = re.compile(r"^(fail|health|watch|verdict)\b|FAILED|offending|^\s+(Server|Bots)\.log:|error", re.I)


def queue_wait(num, timeout, poll):
    """Item 757: block until the item's latest queue row is landed/failed/dropped, for a session that ran
    `queue add` (run in the background, its exit wakes the session). 0 landed; 1 failed, dropped, timed out,
    or the daemon gone with the row still open (twice in a row, so a respawn between batches is not one)."""
    import time
    rows = _queue_rows(nums={num})
    if not rows:
        die_usage(f"item {num} has no queue row")
    row_id, deadline, gone = rows[-1]["id"], time.monotonic() + timeout, 0
    while True:
        r = next(x for x in _queue_rows(nums={num}) if x["id"] == row_id)
        if r["state"] not in ("queued", "landing"):
            break
        gone = 0 if _queue_call({"op": "status"}, timeout=10) else gone + 1
        if gone >= 2:
            say(f"queue #{row_id} item {num} {r['state']} - the queue daemon is not running (see "
                f"{os.path.join(queue_runtime(), 'queue', 'daemon.log')})")
            return EXIT_FINDINGS
        if time.monotonic() >= deadline:
            say(f"queue #{row_id} item {num} still {r['state']} after {timeout}s - timed out (`roadmap queue status`)")
            return EXIT_FINDINGS
        time.sleep(poll)
    say(f"queue #{row_id} item {num} {r['state']}" + (f" - {r['note']}" if r["note"] else ""))
    if r["state"] != "landed" and r["log"] and os.path.isfile(r["log"]):
        with open(r["log"], errors="replace") as fh:
            for line in (ln.rstrip("\n") for ln in fh):
                if QUEUE_LOG_MARKS.search(line):
                    say(line[:300])
    return EXIT_OK if r["state"] == "landed" else EXIT_FINDINGS


def cmd_queue(args):
    op = args.queue_cmd
    if op == "add":
        conf_branch = (args.conf_branch or f"work/i{args.num}") if args.conf_branch is not None else None
        if args.conf_sha and conf_branch is None:
            die_usage("--conf-sha needs --conf-branch")
        if args.direct or os.environ.get("WOW_QUEUE_DIRECT"):   # the daemon's own call (and the unit tests')
            row, why = queue_add(args.num, args.sha, args.kind, args.branch, args.auto, by=args.by,
                                 conf_branch=conf_branch, conf_sha=args.conf_sha)
        else:   # item 736: the daemon runs the gate and inserts; the reply is synchronous
            reply = queue_rpc({"op": "enqueue", "num": args.num, "sha": args.sha, "kind": args.kind,
                               "branch": args.branch, "auto": args.auto, "conf_branch": conf_branch,
                               "conf_sha": args.conf_sha})
            row, why = reply.get("row"), (None if reply.get("ok") else reply.get("error") or "the queue daemon refused")
        if why:
            die_usage(why)
        say(f"queue: item {args.num} enqueued ({row['kind']} {row['branch']} @ {row['sha'][:12]}, "
            f"{row['approved_by']})" + (f" + conf {row['conf_branch']} @ {row['conf_sha'][:12]}" if row["conf_branch"] else ""))
        return EXIT_OK
    if op == "status":
        rows = _queue_rows()
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            return EXIT_OK
        live = [r for r in rows if r["state"] in ("queued", "landing")]
        for r in (live if not args.all else rows):
            say(f"#{r['id']} item {r['num']} {r['kind']} {r['branch']}@{r['sha'][:12]} {r['state']}"
                + (f" batch {r['batch_id']}" if r["batch_id"] else ""))
        if not live:
            say("(queue empty)")
        d = _queue_call({"op": "status"}, timeout=10)   # never starts one
        say("daemon: " + (f"pid {d['pid']}, {d['phase']}" + (f" batch {d['batch']}" if d.get("batch") else "")
                          if d and d.get("ok") else "not running"))
        return EXIT_OK
    if op == "log":
        rows = _queue_rows(nums={args.num})
        if not rows:
            die_usage(f"item {args.num} has no queue row")
        r = rows[-1]
        say(f"queue #{r['id']} item {r['num']} {r['state']}" + (f" - {r['note']}" if r["note"] else ""))
        if r["log"] and os.path.isfile(r["log"]):
            with open(r["log"], errors="replace") as fh:
                sys.stdout.write(fh.read())
        else:
            say("(no log)")
        return EXIT_OK
    if op == "wait":
        return queue_wait(args.num, args.timeout, args.poll)
    if op == "drop":
        con = open_rw(_root)
        try:
            with con:
                n = con.execute("UPDATE item_queue SET state='dropped', updated_at=? WHERE num=? AND state='queued'",
                                (now_ts(), args.num)).rowcount
        finally:
            con.close()
        if not n:
            die_usage(f"item {args.num} has no queued head (landing or finished heads are not dropped)")
        say(f"queue: item {args.num} dropped")
        return EXIT_OK
    if op == "set":   # the drainer's write verb
        sets, vals = ["updated_at=?"], [now_ts()]
        for col in ("state", "batch_id", "prev_sha", "log", "note"):
            v = getattr(args, col, None)
            if v is not None:
                sets.append(f"{col}=?")
                vals.append(v)
        con = open_rw(_root)
        try:
            with con:
                row = con.execute("SELECT id FROM item_queue WHERE num=? ORDER BY id DESC LIMIT 1", (args.num,)).fetchone()
                if row is None:
                    die_usage(f"item {args.num} has no queue row")
                con.execute(f"UPDATE item_queue SET {', '.join(sets)} WHERE id=?", vals + [row["id"]])
        finally:
            con.close()
        return EXIT_OK
    return EXIT_USAGE


# ---- capture: `roadmap record` mirrors the `pro …` segment into item_runs

def models_note(models):
    """The note bit of a transcript-derived split whose output counts are partly stream-start lower bounds."""
    part = sum(m.get("partial_calls") or 0 for m in models or ())
    calls = sum(m.get("calls") or 0 for m in models or ())
    return [f"output_tokens lower bound ({part}/{calls} msgs counted at stream start)"] if part else []


def cmd_run_backfill_models(args):
    """Fill model_id + the per-model split of Claude run rows that have none, from the transcripts still on
    disk (`usage models`). Idempotent: a row with a split is skipped; a row nothing matched stays empty."""
    con = open_rw(_root)
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT r.* FROM item_runs r WHERE r.route IN ('sonnet','haiku','opus','main')"
            " AND r.source NOT LIKE 'delegate:%' AND r.source NOT LIKE 'agent:%' AND NOT EXISTS (SELECT 1 FROM item_run_models m WHERE m.run_id = r.id)"
            + (" AND r.num = ?" if args.num is not None else "") + " ORDER BY r.id",
            (args.num,) if args.num is not None else ())]
    finally:
        con.close()
    reqs = [{"key": r["id"], "item": r["num"], "since": r["started_at"], "until": r["ended_at"],
             "kind": "main" if r["agent"] == "main" or r["route"] == "main" else "sub"} for r in rows]
    proc = _usage_tool("models", "--rows", "-", input=json.dumps(reqs), timeout=600)
    if proc is None or proc.returncode != 0:
        raise UsageError(f"backfill-models: usage models failed ({(proc.stderr if proc else '').strip()})")
    found = json.loads(proc.stdout)
    filled = 0
    con = open_rw(_root)
    try:
        with con:
            for r in rows:
                models = found.get(str(r["id"])) or []
                if not models:
                    continue
                filled += 1
                if args.dry_run:
                    continue
                split = normalize_run_models([{k: m.get(k) for k in RUN_MODEL_FIELDS} for m in models])
                note = "; ".join(x for x in [r["note"], "models backfilled from transcripts"] + models_note(models) if x)
                con.execute("UPDATE item_runs SET model_id = ?, cache_read = COALESCE(cache_read, ?),"
                            " cache_create = COALESCE(cache_create, ?), note = ? WHERE id = ?",
                            (r["model_id"] or split[0]["model_id"], sum(m["cache_read"] or 0 for m in split),
                             sum(m["cache_create"] or 0 for m in split), note, r["id"]))
                write_run_models(con, r["id"], split)
    finally:
        con.close()
    say(f"backfill-models: {filled}/{len(rows)} Claude run rows matched a transcript"
        + (" (dry run, nothing written)" if args.dry_run else ""))
    return EXIT_OK


def record_runs_from_usage(num):
    """Upsert the item_runs rows of item `num` from `usage delta --json` (one `run` row per main segment, keyed
    `mark:<first start>#<i>`) and `usage agents --json` (one `run` row per subagent transcript naming the item,
    keyed `agent:<agentId>`), so a repeated record rewrites them in place. Fail-soft like the segment: no mark,
    no reading or any error is just no rows (a note on stderr for an error). Returns the number of rows written."""
    proc = _usage_tool("delta", str(num), "--json")
    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return 0
    try:
        d = json.loads(proc.stdout)
        source = "mark:" + d["started_at"]
        rows = []
        for i, sg in enumerate(d["segments"]):   # segments only append, so the index keys a row
            models = sg.get("models")
            bits = [x for x in (sg.get("note"), "" if sg["ended_at"] else "segment open at record") if x]
            bits += models_note(models)
            rows.append({"num": num, "phase": "run", "route": "main", "agent": "main",
                         "model": sg.get("model") or d.get("now_model") or "",
                         "models": [{k: m.get(k) for k in RUN_MODEL_FIELDS} for m in models] if models is not None else None,
                         "started_at": sg["started_at"], "ended_at": sg["ended_at"] or d["now"],
                         "duration_s": sg.get("duration_s"), "usd_api": sg.get("usd"),
                         "source": f"{source}#{i}", "note": "; ".join(bits)})
        rows += agent_rows_from_usage(num)
        con = open_rw(_root)
        try:
            with con:
                for r in rows:
                    upsert_run(con, r)
        finally:
            con.close()
        return len(rows)
    except (UsageError, SystemExit, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        print(f"{PROG}: run rows skipped ({exc})", file=sys.stderr)
        return 0


AGENT_NOTE_IN_MAIN = "$ in the session's main segment"
AGENT_NOTE_UNATTRIBUTED = "$ not attributed: no main segment of this item in its session"


def agent_rows_from_usage(num):
    """The run rows of the Agent-tool subagents that name item `num` (`usage agents --json`): tokens, times
    and tool calls, no $ (a subagent's spend is part of its session's main segment, when there is one)."""
    proc = _usage_tool("agents", str(num), "--json")
    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return []
    rows = []
    for a in json.loads(proc.stdout)["agents"]:
        models = a.get("models") or []
        tokens = sum((m.get("input_tokens") or 0) + (m.get("output_tokens") or 0) for m in models)
        note = AGENT_NOTE_IN_MAIN if a.get("in_main_segment") else AGENT_NOTE_UNATTRIBUTED
        rows.append({"num": num, "phase": "run", "route": a.get("route") or "other", "agent": a.get("agent") or "",
                     "model": a.get("model") or "",
                     "models": [{k: m.get(k) for k in RUN_MODEL_FIELDS} for m in models],
                     "started_at": a["started_at"], "ended_at": a["ended_at"], "duration_s": a.get("duration_s"),
                     "tool_calls": a.get("tool_calls"), "tokens": tokens or None, "usd_api": None,
                     "source": "agent:" + a["agent_id"],
                     "note": "; ".join([note] + models_note(models))})
    return rows


# ---------------------------------------------------------------- log, backup, restore, relocate (item 721)

def cmd_log(args):
    """`log N` - item N's item_events, newest write first; --limit K keeps the K newest writes (a write = one
    invocation: the same at/session/verb)."""
    con = connect_db(db_path(_root))
    try:
        if not _has_table(con, "item_events"):
            rows = []
        else:
            rows = [dict(r) for r in con.execute(
                "SELECT " + ",".join(EVENT_FIELDS) + " FROM item_events WHERE item = ? ORDER BY id DESC", (args.num,))]
    except sqlite3.DatabaseError as exc:
        die_usage(f"{MASTER_REL}: not a readable roadmap database ({exc})")
    finally:
        con.close()
    if args.limit is not None:
        kept, writes = [], []
        for r in rows:
            key = (r["at"], r["session"], r["verb"])
            if key not in writes:
                if len(writes) >= args.limit:
                    break
                writes.append(key)
            kept.append(r)
        rows = kept
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return EXIT_OK
    if not rows:
        say(f"log: no events for item {args.num}")
    for r in rows:
        def v(x):
            return "∅" if x is None else repr(one_line(x, 60))
        say(f"{r['at']}  {r['verb'] or '-'}  {r['session']}  {r['field']}: {v(r['before'])} -> {v(r['after'])}")
    return EXIT_OK


BACKUP_RE = re.compile(r"^items-(\d{8}T\d{6}Z)\.sqlite$")
BACKUP_HOURLY, BACKUP_DAILY = 48, 14
BACKUP_UNITS = ("wow-roadmap-backup.service", "wow-roadmap-backup.timer")
BACKUP_TIMER = "wow-roadmap-backup.timer"


def backup_stamps():
    try:
        names = os.listdir(backup_dir())
    except OSError:
        return []
    return sorted((m.group(1) for m in map(BACKUP_RE.match, names) if m), reverse=True)


def backup_file(stamp):
    return os.path.join(backup_dir(), f"items-{stamp}.sqlite")


def prune_keep(stamps):
    """The stamps a prune keeps: the newest BACKUP_HOURLY, plus the newest of each of the newest BACKUP_DAILY
    UTC days (the two sets overlap; a stamp is kept once)."""
    stamps = sorted(stamps, reverse=True)
    keep = set(stamps[:BACKUP_HOURLY])
    days = {}
    for s in stamps:
        days.setdefault(s[:8], s)   # newest first: the first stamp seen of a day is its newest
    for day in sorted(days, reverse=True)[:BACKUP_DAILY]:
        keep.add(days[day])
    return keep


def prune_backups():
    stamps = backup_stamps()
    keep = prune_keep(stamps)
    gone = [s for s in stamps if s not in keep]
    for s in gone:
        try:
            os.remove(backup_file(s))
        except OSError:
            pass
    return sorted(keep, reverse=True), gone


def sqlite_backup(src_path, dst_path):
    """The sqlite3 online backup API (consistent under concurrent writers; never a file copy)."""
    src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True, timeout=10)
    try:
        dst = sqlite3.connect(dst_path, timeout=10)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def take_backup(src=None):
    """One backup of the master (or `src`) -> its stamp; the stamp is the UTC second, so a second backup in the
    same second waits for the next one."""
    import time
    src = src or db_path(_root)
    if not os.path.exists(src):
        die_usage(f"master not found: {src}")
    os.makedirs(backup_dir(), exist_ok=True)
    for _ in range(5):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = backup_file(stamp)
        if not os.path.exists(path):
            break
        time.sleep(1.05 - (time.time() % 1))
    else:
        die_usage(f"cannot pick a free backup stamp in {backup_dir()}")
    tmp = path + ".part"
    sqlite_backup(src, tmp)
    os.replace(tmp, path)
    return stamp


def _systemctl(*args):
    import shlex
    cmd = shlex.split(os.environ.get("ROADMAP_SYSTEMCTL") or "systemctl")
    try:
        return subprocess.run(cmd + ["--user", *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return subprocess.CompletedProcess(cmd, 1, "", str(exc))


def _unit_dir():
    return os.environ.get("ROADMAP_SYSTEMD_USER_DIR") or os.path.join(
        os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "systemd", "user")


def backup_install():
    """Copy the units (tools/roadmap/systemd/) into the user unit dir with ExecStart on the MAIN checkout's CLI -
    a copy, not a link: a worktree's link would dangle once the worktree is removed - and enable the timer."""
    src_dir = os.path.join(os.path.dirname(os.path.realpath(__file__)), "systemd")
    main = main_checkout()
    os.makedirs(_unit_dir(), exist_ok=True)
    for u in BACKUP_UNITS:
        with open(os.path.join(src_dir, u), encoding="utf-8") as fh:
            text = fh.read().replace("%h/wowmidnight", main)
        dst = os.path.join(_unit_dir(), u)
        if os.path.islink(dst):
            os.remove(dst)
        with open(dst, "w", encoding="utf-8") as fh:
            fh.write(text)
    for step in (("daemon-reload",), ("enable", "--now", BACKUP_TIMER)):
        proc = _systemctl(*step)
        if proc.returncode != 0:
            die_usage(f"systemctl --user {' '.join(step)} failed: {(proc.stderr or proc.stdout).strip()}")
    say(f"backup: timer installed ({BACKUP_TIMER}, hourly, Persistent=true; units in {_unit_dir()})")


def backup_uninstall():
    _systemctl("disable", "--now", BACKUP_TIMER)
    for u in BACKUP_UNITS:
        try:
            os.remove(os.path.join(_unit_dir(), u))
        except OSError:
            pass
    _systemctl("daemon-reload")
    say("backup: timer uninstalled")


def backup_status():
    active = _systemctl("is-active", BACKUP_TIMER).stdout.strip() or "unknown"
    nxt = _systemctl("show", BACKUP_TIMER, "-p", "NextElapseUSecRealtime", "--value").stdout.strip()
    stamps = backup_stamps()
    info = {"timer": active, "next": nxt, "dir": backup_dir(), "backups": len(stamps),
            "newest": stamps[0] if stamps else None, "oldest": stamps[-1] if stamps else None}
    if _json:
        print(json.dumps(info, indent=2))
    else:
        for k, v in info.items():
            say(f"{k}: {v if v not in (None, '') else '-'}")
    return EXIT_OK


def cmd_backup(args):
    if args.install:
        backup_install()
        return EXIT_OK
    if args.uninstall:
        backup_uninstall()
        return EXIT_OK
    if args.status:
        return backup_status()
    stamp = None if args.prune_only else take_backup()
    keep, gone = prune_backups()
    if args.json:
        print(json.dumps({"ok": True, "stamp": stamp, "kept": keep, "pruned": gone, "dir": backup_dir()}, indent=2))
    else:
        if stamp:
            say(f"backup: {backup_file(stamp)}")
        say(f"backup: {len(keep)} kept, {len(gone)} pruned ({BACKUP_HOURLY} hourly + {BACKUP_DAILY} daily)")
    return EXIT_OK


def _resolve_stamp(text):
    m = BACKUP_RE.match(os.path.basename(text))
    stamp = m.group(1) if m else text
    if not os.path.exists(backup_file(stamp)):
        die_usage(f"no backup {stamp} in {backup_dir()} (`roadmap backup --status`; newest: "
                  + ", ".join(backup_stamps()[:3]) + ")")
    return stamp


def cmd_restore(args):
    """`restore <stamp>` - back up the current master, then restore the backup over it (the online backup API).
    The event log stays append-only: the events written after the restored backup are carried over, plus one
    `restore` event."""
    stamp = _resolve_stamp(args.stamp)
    path = db_path(_root)
    if args.dry_run:
        say(f"restore (dry run): would save {path} as a new backup, then restore {backup_file(stamp)}")
        return EXIT_OK
    pre = take_backup()
    sqlite_backup(backup_file(stamp), path)
    con = sqlite3.connect(path, timeout=10)
    try:
        with con:
            for stmt in EVENTS_STATEMENTS:
                con.execute(stmt)
        old = sqlite3.connect(f"file:{backup_file(pre)}?mode=ro", uri=True)
        try:
            carried = old.execute("SELECT " + ",".join(EVENT_FIELDS) + " FROM item_events ORDER BY id").fetchall() \
                if _has_table(old, "item_events") else []
        finally:
            old.close()
        with con:
            top = con.execute("SELECT COALESCE(MAX(id), 0) FROM item_events").fetchone()[0]
            con.executemany("INSERT INTO item_events (" + ",".join(EVENT_FIELDS) + ") VALUES (?,?,?,?,?,?,?,?)",
                            [r for r in carried if r[0] > top])
            con.execute("INSERT INTO item_events (at, session, verb, item, field, before, after) VALUES (?,?,?,?,?,?,?)",
                        (now_ts(), event_session(), "restore", None, "master", pre, stamp))
    finally:
        con.close()
    say(f"restore: saved the current master as {pre}; restored {stamp}")
    if args.json:
        print(json.dumps({"ok": True, "saved": pre, "restored": stamp}, indent=2))
    return EXIT_OK


def _item_count(path):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    try:
        return con.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    finally:
        con.close()


def cmd_relocate(args):
    """The item-721 cutover, idempotent, in order: (a) refuse without a master to move;
    (b) sqlite-backup <main>/roadmap/items.sqlite to $RUNTIME_ROOT/roadmap/items.sqlite (refused if it exists)
    + integrity_check + item count; (c) <main>/roadmap/items.sqlite -> an absolute symlink to it; (d) move
    <main>/framework/bots.bundle to $RUNTIME_ROOT/framework/bots.bundle and leave an absolute symlink; (e) the
    first backup, then `backup --install`."""
    import filecmp
    import shutil
    main = os.path.realpath(args.main) if args.main else main_checkout()
    rt = runtime_root()
    src, dst = os.path.join(main, MASTER_REL), os.path.join(rt, MASTER_REL)
    bsrc, bdst = os.path.join(main, "framework", "bots.bundle"), os.path.join(rt, "framework", "bots.bundle")
    dry = args.dry_run
    pre = "relocate (dry run)" if dry else "relocate"
    master_done = os.path.islink(src) and os.path.realpath(src) == os.path.realpath(dst)
    bundle_done = os.path.islink(bsrc) and os.path.realpath(bsrc) == os.path.realpath(bdst)
    # (a)
    probe = dst if master_done else src
    if not os.path.exists(probe):
        die_usage(f"relocate: no master at {probe}")
    say(f"{pre}: (a) master at {probe}")
    # (b) + (c)
    if master_done:
        say(f"{pre}: (b,c) {src} is already a link to {dst}")
    else:
        if os.path.lexists(dst):
            die_usage(f"relocate refused: {dst} exists and {src} is not a link to it")
        if dry:
            say(f"{pre}: (b) would sqlite-backup {src} -> {dst}; (c) would link {src} -> {dst}")
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            for attempt in range(3):
                st = os.stat(src)
                tmp = dst + ".part"
                sqlite_backup(src, tmp)
                chk = sqlite3.connect(tmp)
                try:
                    integrity = chk.execute("PRAGMA integrity_check").fetchone()[0]
                finally:
                    chk.close()
                n_src, n_dst = _item_count(src), _item_count(tmp)
                if integrity != "ok" or n_src != n_dst:
                    os.remove(tmp)
                    die_usage(f"relocate: the copy failed its check (integrity {integrity}, items {n_src} vs {n_dst})")
                after = os.stat(src)
                if (after.st_mtime_ns, after.st_size) == (st.st_mtime_ns, st.st_size):
                    break
                os.remove(tmp)   # a writer landed during the copy: take it again
            else:
                die_usage(f"relocate: {src} kept changing during the copy; retry")
            os.replace(tmp, dst)
            say(f"{pre}: (b) {src} -> {dst} (integrity ok, {n_dst} items)")
            link = src + ".721-link"
            os.symlink(dst, link)
            os.replace(link, src)
            say(f"{pre}: (c) {src} -> symlink {dst}")
    # (d)
    if bundle_done:
        say(f"{pre}: (d) {bsrc} is already a link to {bdst}")
    elif not os.path.exists(bsrc):
        say(f"{pre}: (d) no {bsrc}; skipped")
    else:
        if os.path.lexists(bdst):
            die_usage(f"relocate refused: {bdst} exists and {bsrc} is not a link to it")
        if dry:
            say(f"{pre}: (d) would move {bsrc} -> {bdst} and leave a symlink")
        else:
            os.makedirs(os.path.dirname(bdst), exist_ok=True)
            how = None
            if os.stat(os.path.dirname(bsrc)).st_dev == os.stat(os.path.dirname(bdst)).st_dev:
                try:
                    os.rename(bsrc, bdst)
                    how = "mv"
                except OSError:   # EXDEV (e.g. btrfs subvolumes): copy instead
                    pass
            if how is None:
                shutil.copy2(bsrc, bdst + ".part")
                if not filecmp.cmp(bsrc, bdst + ".part", shallow=False):
                    os.remove(bdst + ".part")
                    die_usage(f"relocate: the bundle copy differs from {bsrc}; nothing moved")
                os.replace(bdst + ".part", bdst)
                os.remove(bsrc)
                how = "cp+cmp+rm"
            os.symlink(bdst, bsrc)
            say(f"{pre}: (d) {bsrc} -> {bdst} ({how}), symlink left")
    # (e)
    if dry:
        say(f"{pre}: (e) would take the first backup into {backup_dir()} and install {BACKUP_TIMER}")
        return EXIT_OK
    stamp = take_backup(dst)
    say(f"{pre}: (e) backup {backup_file(stamp)}")
    if args.no_install:
        say(f"{pre}: (e) --no-install: timer not installed")
    else:
        backup_install()
    return EXIT_OK


def cmd_where(args):
    print(master_path(_root))
    return EXIT_OK


# Writes allowed from a linked worktree (item 721): a run's own facts - its cost row and its acceptance.
WORKTREE_GATE_MSG = ("linked worktree: roadmap writes go through the main checkout "
                     "(allowed here: run add, run acceptance)")


def is_write(args):
    """Whether this invocation writes the master (the linked-worktree gate's verb list)."""
    cmd = args.cmd
    if cmd in ("add", "done", "verify", "record", "import", "migrate", "restore"):
        return True
    sub = {"run": "run_cmd", "transit": "transit_cmd", "vplan": "vplan_cmd",
           "queue": "queue_cmd"}.get(cmd)
    op = getattr(args, sub, None) if sub else None
    return (cmd, op) in {("run", "add"), ("run", "acceptance"), ("transit", "begin"),
                         ("transit", "end"), ("vplan", "set"), ("queue", "add"), ("queue", "drop"), ("queue", "set")} \
        or ((cmd, op) == ("run", "backfill-models") and not args.dry_run)


def worktree_allowed(args):
    return args.cmd == "run" and getattr(args, "run_cmd", None) in ("add", "acceptance")


def shared_master(path):
    """Whether `path` is the shared master (the runtime file, or the main checkout's link to it)."""
    real = os.path.realpath(path)
    return real in {os.path.realpath(default_master()), os.path.realpath(os.path.join(main_checkout(), MASTER_REL))}


def worktree_gate(args):
    if not is_write(args) or worktree_allowed(args):
        return
    if not _linked_worktree(_script_repo_root()) or not shared_master(master_path(_root)):
        return   # the main checkout, or an explicit fixture master (--root/--db/ROADMAP_DB elsewhere)
    raise UsageError(WORKTREE_GATE_MSG)


# ---------------------------------------------------------------- main

class _GoneRank(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        parser.error("--rank is gone (schema 2): order is --priority 1..5 (1 = highest), "
                     "ties by number; a lifecycle change never needs it")


def build_parser():
    p = argparse.ArgumentParser(prog=PROG, description=__doc__.splitlines()[0])
    # The subparsers carry the same flags with default=SUPPRESS: a subparser must not reset an option
    # the caller already gave before the subcommand (argparse would otherwise clobber it to the default).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--db", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    # Which rows: shared by list / search / ids.
    select = argparse.ArgumentParser(add_help=False)
    select.add_argument("--status", help="comma-separated lifecycles to include")
    select.add_argument("--all", action="store_true", help="every non-delivered item (adds parked/deferred)")
    select.add_argument("--part", choices=["open", "deferred", "done", "all"], default="all")
    select.add_argument("--limit", type=int, help="keep the first N rows after ranking")
    # How a row is printed: shared by list / search / show.
    display = argparse.ArgumentParser(add_help=False)
    display.add_argument("--fields", help="comma-separated columns; `all` = the default set ("
                         + column_list() + ")")
    display.add_argument("--width", type=int,
                         help=f"cap each cell at N characters (default {DEFAULT_WIDTH}; 0 = no cap)")
    display.add_argument("--full", action="store_true", help="no cell cap (same as --width 0)")
    brief = argparse.ArgumentParser(add_help=False)
    brief.add_argument("--brief", action="store_true", help="short columns: " + ",".join(BRIEF_COLUMNS))
    p.add_argument("--root", default=None,
                   help="repo root (default: $ROADMAP_ROOT or the repo root resolved from this script); "
                        "an explicit root reads <root>/roadmap/items.sqlite")
    p.add_argument("--db", default=None,
                   help="read this database instead of the resolved master (for `dump`/textconv)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("list", parents=[common, select, display, brief],
                       help="the ranked open items (default: open .. promoting)")
    s.add_argument("--reverse", action="store_true",
                   help="print the ranking bottom-up: highest priority / ready / oldest last")
    s.set_defaults(fn=cmd_list)

    s = sub.add_parser("search", parents=[common, select, display, brief],
                       help="records matching a regex, across ALL regions")
    s.add_argument("pattern", help="case-insensitive regex over " + "/".join(SEARCH_FIELDS))
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("ids", parents=[common, select],
                       help="one line per record: num, lifecycle, priority")
    s.set_defaults(fn=cmd_ids)

    s = sub.add_parser("show", parents=[common, display], help="one record, all fields")
    s.add_argument("key", help="item number (or a legacy alias such as 234-first-half)")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("handoff", parents=[common],
                       help="print a fresh wow_slice prompt for sending a reviewed slice back (reads only)")
    s.add_argument("num", type=int, help="the item number")
    s.add_argument("--slice", required=True, help="the slice name (branch slice/<name> in trinitycore)")
    s.add_argument("--notes", type=int, default=HANDOFF_NOTES, help="most notes to print (default %(default)s)")
    s.set_defaults(fn=cmd_handoff)

    # `rank` was replaced by `priority` (schema 2); an old habit gets the new flag named, not argparse's
    # bare "unrecognized arguments".
    gone_rank = argparse.ArgumentParser(add_help=False)
    gone_rank.add_argument("--rank", action=_GoneRank, help=argparse.SUPPRESS)

    s = sub.add_parser("add", parents=[common, gone_rank], help="mint a new item (the one create verb)")
    s.add_argument("--num", type=int, help="the item number (default: next-id)")
    s.add_argument("--qualifier", help="the parenthetical part of the id ('' for none)")
    s.add_argument("--lifecycle", choices=list(LIFECYCLES), help="the lifecycle (default: open)")
    s.add_argument("--note", help="the item's first note (appended to its note history)")
    s.add_argument("--note-by", dest="note_by", choices=list(NOTE_AUTHORS), help=NOTE_BY_HELP)
    s.add_argument("--what", help="what is left to do (required for a non-terminal lifecycle)")
    s.add_argument("--evidence", help="verbatim excerpt of what shipped (sets `delivered`)")
    s.add_argument("--artifact", help="what carries it")
    s.add_argument("--pointer", help="L<n> / D<n> / — (default: —)")
    s.add_argument("--priority", type=int, choices=PRIORITIES,
                   help=f"1 (highest) .. 5 (default: {DEFAULT_PRIORITY})")
    s.add_argument("--depends-on", help="item numbers this one waits on, e.g. 12,40")
    s.add_argument("--date", help="YYYY-MM-DD (default: today)")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("done", parents=[common], help="mark an item delivered in the master")
    s.add_argument("key")
    s.add_argument("--evidence", help="verbatim excerpt of what shipped (required)")
    s.add_argument("--date", help="YYYY-MM-DD (default: today)")
    s.add_argument("--artifact", help="patch/branch/SQL file that carries it")
    s.add_argument("--pointer", help="L<n> into the verbatim archive (default: unchanged)")
    s.add_argument("--note", help="append a note to the item's note history")
    s.add_argument("--note-by", dest="note_by", choices=list(NOTE_AUTHORS), help=NOTE_BY_HELP)
    s.set_defaults(fn=cmd_done)

    s = sub.add_parser("verify", parents=[common],
                       help="delivered|verifying|auto-verify-failed -> verified (live confirmation; --fail reopens, "
                            "--auto --fail -> auto-verify-failed), all or nothing")
    s.add_argument("keys", nargs="+", metavar="key", help="item numbers (or legacy aliases)")
    s.add_argument("--force", action="store_true", help="accept any lifecycle, not only delivered/verifying/auto-verify-failed")
    s.add_argument("--auto", action="store_true",
                   help="an agent ran the item's plan: stamp `(auto)` instead of `(user)` (needs -m evidence)")
    s.add_argument("--fail", action="store_true",
                   help="the verification failed: back to open, stamp `verify failed DATE (...)` (needs -m)")
    s.add_argument("-m", "--message", help="appended to the stamp: `verified DATE (user): MESSAGE`")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("record", parents=[common, gone_rank],
                       help="update one record's fields by number")
    s.add_argument("key", help="item number (or a legacy alias such as 234-first-half)")
    s.add_argument("--lifecycle", choices=list(LIFECYCLES), help="set the lifecycle")
    s.add_argument("--note", help="APPEND a note to the item's history (never replaces one; a repeat of the newest "
                                  "active note by the same author is a no-op; '' = --clear-note)")
    s.add_argument("--note-by", dest="note_by", choices=list(NOTE_AUTHORS), help=NOTE_BY_HELP)
    s.add_argument("--supersede-note", dest="supersede_note", metavar="ID[,ID]",
                   help="retire these notes (kept and shown as superseded; by the new note when --note is given)")
    s.add_argument("--clear-note", action="store_true", help="retire every active note of the item (none is deleted)")
    s.add_argument("--evidence", help="replace `delivered` with this excerpt")
    s.add_argument("--append-evidence", help="append to `delivered`, joined with '; '")
    s.add_argument("--clear-evidence", action="store_true", help="empty `delivered`")
    s.add_argument("--qualifier", help="set the parenthetical part of the id")
    s.add_argument("--what", help="set what is left to do")
    s.add_argument("--artifact", help="set the carrying artifact")
    s.add_argument("--pointer", help="set L<n> / D<n> / — (the frozen-archive line)")
    s.add_argument("--priority", type=int, choices=PRIORITIES, help="set 1 (highest) .. 5")
    s.add_argument("--depends-on", help="add dependencies: item numbers this one waits on, e.g. 12,40")
    s.add_argument("--no-depends-on", help="remove dependencies, e.g. 12")
    s.add_argument("--aliases", help="set the legacy labels (comma-separated)")
    s.add_argument("--date", help="set YYYY-MM-DD")
    s.add_argument("--no-usage", action="store_true",
                   help="leave the `usage delta` segment from a start mark untouched (and capture no runs)")
    s.set_defaults(fn=cmd_record)

    s = sub.add_parser("import", parents=[common],
                       help="replace the master from a canonical JSONL stream (migration/recovery)")
    s.add_argument("source", nargs="?", default="-", help="JSONL file, or - for stdin (default)")
    s.set_defaults(fn=cmd_import)

    s = sub.add_parser("dump", parents=[common],
                       help="the master as canonical JSONL (the pre-migration format; the git textconv)")
    s.set_defaults(fn=cmd_dump)

    s = sub.add_parser("setup-git", parents=[common],
                       help="install the diff.sqlite.textconv git driver (old master blobs; until the item-721 history rewrite)")
    s.set_defaults(fn=cmd_setup_git)

    s = sub.add_parser("check", parents=[common], help="validate the master")
    s.add_argument("--quiet", action="store_true", help="suppress the warning block (findings still print)")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("next-id", parents=[common], help="the next free item number")
    s.set_defaults(fn=cmd_next_id)

    s = sub.add_parser("stats", parents=[common], help="counts per region/lifecycle")
    s.set_defaults(fn=cmd_stats)

    s = sub.add_parser("run", parents=[common], help="per-run cost + time facts (item_runs)")
    rsub = s.add_subparsers(dest="run_cmd", required=True)
    r = rsub.add_parser("add", parents=[common], help="record one run (or rewrite it, same source)")
    r.add_argument("num", type=int, help="the item number")
    r.add_argument("--phase", choices=RUN_PHASES, default="run", help="run (the work) | orchestration (after)")
    r.add_argument("--route", choices=NEW_RUN_ROUTES, required=True)
    r.add_argument("--model", help="the model asked for (alias or id)")
    r.add_argument("--model-id", help="the exact model id that ran (default: the --models row with the most output)")
    r.add_argument("--cache-read", type=int, help="cache-read input tokens (default: the --models sum)")
    r.add_argument("--cache-create", type=int, help="cache-creation input tokens (default: the --models sum)")
    r.add_argument("--denials", type=int, help="tool calls the run was refused (permission/hook denials)")
    r.add_argument("--models", help="per-model split, JSON: [{model_id, input_tokens, output_tokens, cache_read, "
                                    "cache_create, usd_api}] (replaces the stored split)")
    r.add_argument("--agent", help="who ran it: wow_tooling | wow_slice | main | Explore | ... (free text)")
    r.add_argument("--started", help="ISO-8601 UTC (default: now)")
    r.add_argument("--ended", help="ISO-8601 UTC (omit = open, unless --duration)")
    r.add_argument("--duration", type=int, help="seconds (derived from --started/--ended when omitted)")
    r.add_argument("--calls", type=int, help="tool/model calls")
    r.add_argument("--tokens", type=int)
    r.add_argument("--usd", type=float, help="usd_api: API-equivalent $")
    r.add_argument("--pro-5h", type=float, help="5h quota points used")
    r.add_argument("--pro-wk", type=float, help="weekly quota points used")
    r.add_argument("--source", help="mark:<t> | agent:<id> | manual (default manual); "
                   "a repeated non-manual source rewrites its row")
    r.add_argument("--note")
    r.set_defaults(fn=cmd_run_add)
    r = rsub.add_parser("backfill-models", parents=[common],
                        help="fill model_id + per-model split of Claude rows from transcripts still on disk")
    r.add_argument("num", nargs="?", type=int, help="one item (default: all)")
    r.add_argument("--dry-run", action="store_true")
    r.set_defaults(fn=cmd_run_backfill_models)
    r = rsub.add_parser("list", parents=[common], help="the run rows (all, or one item's)")
    r.add_argument("num", nargs="?", type=int)
    r.set_defaults(fn=cmd_run_list)
    r = rsub.add_parser("acceptance", parents=[common],
                        help="append the run's acceptance result (item_acceptance; a linked worktree may)")
    r.add_argument("num", type=int)
    r.add_argument("acceptance", choices=ACCEPTANCES)
    r.add_argument("--source", help="who reported it, e.g. the hook and the run's id (default manual)")
    r.set_defaults(fn=cmd_run_acceptance)
    r = rsub.add_parser("status", parents=[common],
                        help="the item's run count and its newest acceptance row (read-only)")
    r.add_argument("num", type=int)
    r.set_defaults(fn=cmd_run_status)

    s = sub.add_parser("cost", parents=[common], help="item_cost / route_cost: $ and time per item or route")
    s.add_argument("num", nargs="?", type=int, help="one item (default: all)")
    s.add_argument("--by-route", action="store_true", help="group by route and phase (route_cost)")
    s.add_argument("--by-agent", action="store_true", help="group by agent, model and phase (agent_cost)")
    s.add_argument("--by-model", action="store_true", help="tokens per exact model id, agent and phase (model_cost)")
    s.set_defaults(fn=cmd_cost)

    s = sub.add_parser("transit", parents=[common],
                       help="integrating/promoting held by a live process: begin|end|status (item_transit)")
    tsub = s.add_subparsers(dest="transit_cmd", required=True)
    r = tsub.add_parser("begin", parents=[common], help="set the items integrating|promoting, held by --pid")
    r.add_argument("nums", help="item numbers, e.g. 12,40")
    r.add_argument("--to", required=True, choices=list(TRANSIT_LIFECYCLES))
    r.add_argument("--pid", type=int, help="the process holding them (default: the caller's parent)")
    r.set_defaults(fn=cmd_transit)
    r = tsub.add_parser("end", parents=[common],
                        help="--ok: integrating -> integrated, promoting -> delivered; --fail: back to the prior lifecycle")
    r.add_argument("nums")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--ok", action="store_true")
    g.add_argument("--fail", action="store_true")
    r.add_argument("--evidence", help="appended to `delivered` with the stamp on --ok (e.g. the bots rev)")
    r.set_defaults(fn=cmd_transit)
    r = tsub.add_parser("status", parents=[common], help="the items in transit (a dead holder is reverted first)")
    r.set_defaults(fn=cmd_transit)

    s = sub.add_parser("queue", parents=[common],
                       help="the local merge queue of approved heads: add|status|log|wait|drop (item_queue)")
    qsub = s.add_subparsers(dest="queue_cmd", required=True)
    r = qsub.add_parser("add", parents=[common], help="approve + enqueue a head (mechanical gate; exit 2 = refused)")
    r.add_argument("num", type=int)
    r.add_argument("--sha", help="the tip being approved (default: the branch's current tip)")
    r.add_argument("--kind", choices=QUEUE_KINDS + tuple(QUEUE_KIND_ALIASES),
                   help="slice (a branch of the framework clone) | repo (a work/ worktree branch; `tooling` is the old name)")
    r.add_argument("--branch", help="default slice/i<N> | work/i<N> (or an existing tooling/i<N>)")
    r.add_argument("--conf-branch", "--tool-branch", nargs="?", const="", metavar="BRANCH",
                   help="a slice head's companion root-repo branch (default work/i<N>) whose diff against main touches "
                        "only configs/ and tools/boss-event-compiler/; it merges into main before the batch's promote and reverts with a failed watch")
    r.add_argument("--conf-sha", help="the companion branch's tip being approved (default: its current tip)")
    r.add_argument("--auto", action="store_true", help="the auto-vplan path: also needs the latest vplan verdict auto")
    r.add_argument("--direct", action="store_true", help=argparse.SUPPRESS)   # the queue daemon's in-process gate + insert
    r.add_argument("--by", default="main", help=argparse.SUPPRESS)
    r.set_defaults(fn=cmd_queue)
    r = qsub.add_parser("status", parents=[common], help="queued/landing heads (--all: every row)")
    r.add_argument("--all", action="store_true")
    r.set_defaults(fn=cmd_queue)
    r = qsub.add_parser("log", parents=[common], help="the latest queue row's saved log of an item")
    r.add_argument("num", type=int)
    r.set_defaults(fn=cmd_queue)
    r = qsub.add_parser("wait", parents=[common],
                        help="block until the item's latest queue row lands or fails (exit 0 landed, 1 otherwise)")
    r.add_argument("num", type=int)
    r.add_argument("--timeout", type=int, default=2700, help="seconds before giving up (default 2700 = 45 min)")
    r.add_argument("--poll", type=float, default=30.0, help="seconds between reads (default 30)")
    r.set_defaults(fn=cmd_queue)
    r = qsub.add_parser("drop", parents=[common], help="withdraw a queued head")
    r.add_argument("num", type=int)
    r.set_defaults(fn=cmd_queue)
    r = qsub.add_parser("set", parents=[common], help="(the drainer's) update the item's latest queue row")
    r.add_argument("num", type=int)
    r.add_argument("--state", choices=QUEUE_STATES)
    r.add_argument("--batch-id", dest="batch_id")
    r.add_argument("--prev-sha", dest="prev_sha")
    r.add_argument("--log")
    r.add_argument("--note")
    r.set_defaults(fn=cmd_queue)

    s = sub.add_parser("vplan", parents=[common],
                       help="the versioned live-verification plan + attempts (item_verify_plans/_runs)")
    vsub = s.add_subparsers(dest="vplan_cmd", required=True)
    r = vsub.add_parser("show", parents=[common], help="print the latest (or --rev R) plan with its verdict")
    r.add_argument("num", type=int)
    r.add_argument("--rev", type=int)
    r.set_defaults(fn=cmd_vplan)
    r = vsub.add_parser("set", parents=[common],
                        help="save a new rev from --file (- = stdin); a delivered/verifying item follows the verdict; warns (stderr, never refuses) for an `observe db` SELECT that live cannot EXPLAIN")
    r.add_argument("num", type=int)
    r.add_argument("--verdict", required=True, choices=VERDICTS,
                   help="auto: an agent verifies alone (startcheck, observe, .wth); human: the user in a client")
    r.add_argument("--file", required=True)
    r.add_argument("--source", default="main", help="who wrote it: main (default) | backfill | …")
    r.add_argument("--no-dry-run", action="store_true", dest="no_dry_run",
                   help="skip the dry-run (EXPLAIN on live) of the plan's `observe db` SELECTs")
    r.set_defaults(fn=cmd_vplan)
    r = vsub.add_parser("check", parents=[common],
                        help="the format gate: exit 1 without an \"expected\" (auto: and a command); also prints dry-run warnings for `observe db` SELECTs")
    r.add_argument("num", type=int)
    r.add_argument("--file", help="check this file (- = stdin) instead of the latest rev")
    r.add_argument("--verdict", choices=VERDICTS, help="with --file: the verdict to check it as")
    r.add_argument("--no-dry-run", action="store_true", dest="no_dry_run",
                   help="skip the dry-run (EXPLAIN on live) of the plan's `observe db` SELECTs")
    r.set_defaults(fn=cmd_vplan)
    r = vsub.add_parser("log", parents=[common], help="one line per plan rev, then one per attempt")
    r.add_argument("num", type=int)
    r.set_defaults(fn=cmd_vplan)

    s = sub.add_parser("prompt-context", parents=[common],
                       help="UserPromptSubmit hook: one `[roadmap] item N: …` line (stdin JSON {prompt}); `work on N` claims")
    s.set_defaults(fn=cmd_prompt_context)

    s = sub.add_parser("migrate", parents=[common], help="upgrade an older master to the current schema in place")
    s.set_defaults(fn=cmd_migrate)

    s = sub.add_parser("vocab", parents=[common],
                       help="the closed lifecycle enum, record fields and table columns")
    s.set_defaults(fn=cmd_vocab)

    s = sub.add_parser("where", parents=[common], help="print the master this invocation resolves (also --where)")
    s.set_defaults(fn=cmd_where)

    s = sub.add_parser("log", parents=[common], help="an item's item_events (one row per changed field), newest first")
    s.add_argument("num", type=int)
    s.add_argument("--limit", type=int, help="the K newest writes (one write = one invocation)")
    s.set_defaults(fn=cmd_log)

    s = sub.add_parser("backup", parents=[common],
                       help="online backup to $RUNTIME_ROOT/roadmap/backups (48 hourly + 14 daily kept); timer control")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--install", action="store_true", help=f"install + enable {BACKUP_TIMER} (systemd --user, hourly)")
    g.add_argument("--uninstall", action="store_true", help="disable the timer and remove its units")
    g.add_argument("--status", action="store_true", help="the timer state and the backup count")
    g.add_argument("--prune-only", action="store_true", help=argparse.SUPPRESS)
    s.set_defaults(fn=cmd_backup)

    s = sub.add_parser("restore", parents=[common],
                       help="back up the current master, then restore a backup")
    s.add_argument("stamp", help="YYYYmmddTHHMMSSZ (or the backup's file name)")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_restore)

    s = sub.add_parser("relocate", parents=[common],
                       help="item-721 cutover: the main checkout's master + bots.bundle -> $RUNTIME_ROOT, symlinks left")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--main", help=argparse.SUPPRESS)   # tests: the checkout to act on (default: the main checkout)
    s.add_argument("--no-install", action="store_true", help=argparse.SUPPRESS)   # tests: skip the timer install
    s.set_defaults(fn=cmd_relocate)

    return p


def main(argv=None):
    global _json, _root, _master_file, _explicit_root, _verb
    try:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    except (AttributeError, ValueError):  # no SIGPIPE on some platforms
        pass
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--where" in argv:
        argv[argv.index("--where")] = "where"
    args = build_parser().parse_args(argv)
    _json = bool(getattr(args, "json", False))
    explicit = getattr(args, "root", None) or os.environ.get("ROADMAP_ROOT")
    _explicit_root = bool(explicit)
    _root = os.path.abspath(explicit or _script_repo_root())
    db = getattr(args, "db", None)
    _master_file = os.path.abspath(db) if db else None
    op = next((getattr(args, k) for k in ("run_cmd", "transit_cmd", "vplan_cmd", "queue_cmd")
               if getattr(args, k, None)), None)
    _verb = args.cmd + (f" {op}" if op else "")
    try:
        worktree_gate(args)
        return args.fn(args)
    except UsageError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return EXIT_USAGE

