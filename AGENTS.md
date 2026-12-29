# WoW: Midnight — TrinityCore Docker stack + player-bot framework

TrinityCore **master** (12.x / Midnight) on Docker Compose, plus a server-side **player-bot framework**
developed on the clone's committed `bots` branch (distributed as `framework/bots.bundle`; the
`wow-packaging` skill). This file holds the rules no session may break and the map to everything else.

## Where to read what (on demand)

| need | read |
|---|---|
| open and delivered work, the roadmap vocabulary | `tools/roadmap/roadmap list` / `search <re>` / `show <id>`; [`docs/roadmap-format.md`](docs/roadmap-format.md) (master: `$RUNTIME_ROOT/roadmap/items.sqlite`, tool-only) |
| why a rule or change exists | its commit message (`git log -S`), the item's roadmap record |
| build/run/verify, GM console | [`docs/operations.md`](docs/operations.md) |
| evidence sets and the raw-window rule | [`docs/evidence/README.md`](docs/evidence/README.md) |
| the decision-digest format | [`docs/decision-digest.md`](docs/decision-digest.md) |
| traps, by subsystem | `tools/traps/traps show <id>` / `search`; [`docs/traps.md`](docs/traps.md); guards in `./check.sh` |
| per-slice stacks + the `wow_slice` contract | [`docs/dev-stacks.md`](docs/dev-stacks.md) |
| a slice's bots (race, class, spec, level, talents, gear, quests, group) from one file | the `wow-bot-staging` skill; [`docs/bot-stage-files.md`](docs/bot-stage-files.md) |
| build tooling / Docker image | [`docs/build-tooling.md`](docs/build-tooling.md) |
| Python CLI house style | [`docs/python-tooling.md`](docs/python-tooling.md) |
| a retail Mythic+ run with its video and Warcraft Logs fight (rotations, routes, dungeon fidelity) | the `wow-mplus-ref` skill; `tools/mplus-ref/mplus-ref --help` |
| our Mythic+ parties against that reference (damage, the tank, the healer, gathers, kicks, casts; the largest gaps ranked) | the `wow-mplus-compare` skill; `tools/mplus-compare/mplus-compare --help` |
| a set of full Mythic+ keys on a slice, its report beside older sets, whether a change showed | the `wow-mplus-run` skill; `tools/mplus-run/mplus-run --help` |
| what a bot did (structured events per bot, SQLite) | `tools/telemetry/telemetry --help`; [`docs/bot-events.md`](docs/bot-events.md) |
| leveling rate per day / cause | `tools/leveling/leveling --help` |
| which guide source or bot levels faster (total character XP per active questing hour, by class and level) | `tools/bot-race/bot-race --help`; [`tools/bot-race/README.md`](tools/bot-race/README.md) |
| a live bot that keeps stalling: watch it and fix each stall | `tools/bot-watch/bot-watch --help`; [`tools/bot-watch/README.md`](tools/bot-watch/README.md) (`check`/`--dry-run` for debugging; `--billing api` bills the API key, [`docs/operations.md`](docs/operations.md); the user launches `run` in a terminal) |
| quest prerequisite heads | `tools/quest-prereqs/quest-prereqs --help` |
| unspawned quest NPCs/objects | [`tools/spawn-scout/README.md`](tools/spawn-scout/README.md) |
| updating `third-party-cores/` (incl. nested `azerothcore-wotlk/modules/mod-playerbots`) | `tools/framework/framework cores pull`, never a hand-rolled git loop |

## Safety contract (never broken)

1. **Source identity.** The release authority is the clone's **committed, clean `refs/heads/bots`**; a
   release build never uses a dirty tree. Image == live (`docker exec wowmidnight-worldserver
   /usr/local/bin/worldserver --version`) == branch tip, or the drift is fixed before anything is measured.
2. **SQL files.** The fork's SQL is one undated file per subject,
   `sql/updates/<db>/bots/bots_2_data_<subject>.sql` on the `bots` branch (`bots_1_schema_<table>.sql` for a
   table definition; `local_sql_fixes/<db>/` for SQL no branch carries), edited in place. Find the file that
   owns a row with `tools/sql-migration/wow-sql-migration owner <table> <column>=<value>`, get a new file's
   path with `subject <subject>`, and run `check` before committing. Each row is written by one file, every
   file is safe to run again, and an edit keeps a DELETE for a row it stops writing. Upstream TrinityCore's
   SQL is never edited; after a core pull `restamp` makes the fork's files run again over it.
3. **No live writes from tooling work.** Docs/tools/refactor work never runs `docker compose` against the
   live compose file, writes a live DB, or runs `work.sh integrate|promote` as a side effect.
   `configs/*.conf`, `docker-compose.yml`, `local_sql_fixes/` and a dirty `trinitycore/` are
   **live-surface**: a change reaches live as a committed part of a reviewed head the merge queue lands (the
   queue restarts live and rolls the change back with a failed watch), or as a main-session edit with the user's
   approval; a subagent's Edit/Write to the live checkout's copy is refused.

## Writing guidance

Everything an agent writes - Agent prompts, run reports, reviews, roadmap records, answers to the user, guidance - uses
the project's own terms: the names its code, data and docs use (SmartAI, rotation, quest and creature names with
their ids), in plain words. No abbreviation or coined term the project does not define.

CLAUDE.md, AGENTS.md, `.claude/agents/`, the skills and `docs/*.md` state the **current** rule or
mechanism, in the present tense: no dates, item/patch/run numbers, user quotes or incident stories (those
go in the commit message). A user's question or complaint gets an answer or a fix, not a new rule; add a
rule only when the user asks for one and confirms the wording, and change an existing rule rather than
stacking a second beside it. `tools/tests/guidance-prose.ts` and the PreToolUse hook (on Edit/Write) refuse dates, item/patch/run numbers
and user quotes in these files.

**Code comments state what the code does or a reason it cannot show, in the present tense.** No item, run or
patch numbers, dates, evidence counts or the story of a fix: those go in the commit message and the item's
roadmap record. An upstream-bound `pr/*` commit adds no comments.

## Current status (run these; never trust a snapshot)

Run `tools/status/status` before acting on live state; never act on an earlier turn's reading. Logs:
`logs/worldserver/Server.log` is the current server run only; `Bots.log` and `DBErrors.log` roll at 10 MiB.

## Work routing

- **A broad item runs as a supervisor loop** (`/wow-supervise N`, the `wow-supervise` skill): one session asks
  the item's acceptance once, then dispatches, reviews and lands slice runs until the goal is met.
- **A task that needs a real server run is a slice job** (the `wow_slice` agent).
- **A landing is not done until the roadmap says so**: a slice or tooling run lands via `roadmap queue add N`
  after the session's review (the `wow-roadmap` skill). Main-session tooling work the user asked for lands
  in one step without asking again: `tools/framework/framework land <name> --item N --evidence "…"`
  (merge into main, `isolate remove <name>`, `roadmap done N`; `--lifecycle L` records that lifecycle instead, and an `umbrella` item lands with `--lifecycle open`).
- **Park a branch an item deliberately leaves un-integrated as `hold/<name>`**.
- **Restart live to apply a landed fix** that needs one (pre-restart check + the ready+10s watch), not a
  non-persistent GM workaround.
- **Choices that need the user's call go in a decision digest**: a batched AskUserQuestion (4 per round,
  tradeoffs, recommended marked), never a question in prose - a report, an answer or a background job's
  `needs input:` line asks nothing the AskUserQuestion call does not also ask; routine steps of an approved
  task are not asked again.
