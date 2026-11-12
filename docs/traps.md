# Traps

## Contents
- [Runtime trees, symlinks and relocation](#runtime-trees-symlinks-and-relocation) · [Bot rotations and the dungeon finder](#bot-rotations-and-the-dungeon-finder) · [Measuring the bot's rotation from a live run](#measuring-the-bots-rotation-from-a-live-run) · [Editing workflow tools](#editing-workflow-tools)
- [Container, stack and agent lifecycle](#container-stack-and-agent-lifecycle) · [Slice SQL mounts and the updater](#slice-sql-mounts-and-the-updater) · [Reading server state, logs and character rows](#reading-server-state-logs-and-character-rows)
- [SQL migration ids, streams and re-apply rules](#sql-migration-ids-streams-and-re-apply-rules) · [Slice ownership, replays and worktree git](#slice-ownership-replays-and-worktree-git) · [Packaging and retired path vocabulary](#packaging-and-retired-path-vocabulary)
- [Framework config and RBAC](#framework-config-and-rbac) · [Evidence archive and reap predicates](#evidence-archive-and-reap-predicates) · [Image builds, recreate and rebuild cost](#image-builds-recreate-and-rebuild-cost)
- [Client slice input and rendering](#client-slice-input-and-rendering) · [Bot sessions and packet noise](#bot-sessions-and-packet-noise) · [Extraction masks and tile ids](#extraction-masks-and-tile-ids) · [Bots as saved characters](#bots-as-saved-characters)
- [Log-reading guardrails and work.sh integration](#log-reading-guardrails-and-worksh-integration) · [Slice test diagnostics](#slice-test-diagnostics)
- [Tool authoring in .pi and stub hosts](#tool-authoring-in-pi-and-stub-hosts) · [Bot travel router and TC map lookups](#bot-travel-router-and-tc-map-lookups)
- [SmartAI data](#smartai-data)

Each trap is a rule, the symptom that betrays it, and the oracle that tells. Read the ones for the
subsystem you are about to touch, and add one when you find a new class.

> Enforcement status is generated into [`traps-index.md`](traps-index.md) from
> `tools/traps/registry.jsonl`: each trap is `enforced` (a guard *and* a test), `guard` (a code path
> removes the hazard, no test yet), `advisory` (no in-repo signal — prose only) or `obsolete`. A trap
> whose guard refuses the mistake keeps only its registry record: the refusal carries the message.
> **Query it instead of reading this whole file:** `tools/traps/traps list|search <re>|show <id>|vocab`
> (`/traps` for the human); `show <id>` returns one record plus its section below.

---

## Runtime trees, symlinks and relocation

- **Copy a runtime tree with `cp -RH --preserve=all --reflink=always`, never `cp -a`.** `cp -a` copies
  the symlink (and still prints `Successfully cloned (reflink)`), so a slice's `mysql/` becomes the live
  datadir and two mysqld share `ibdata1` (`log sequence number … is in the future!`). Oracle: `stat -c %i`
  a *nested* file on both sides before booting a clone (the parent directory's inode cannot see it).
- **A container `mv` between two bind mounts is copy+delete (`EXDEV`), not a rename.** Move where both
  ends share the parent mount (`tools/stack/runtime-relocate.sh` does) and assert the moved tree's own inode.
- **`git clean -xdf` deletes the runtime symlinks** (they are ignored paths). The data stays under
  `$RUNTIME_ROOT`; `./tools/stack/runtime-relocate.sh --restore` relinks the names (`--check` only reports).
- **A root script's argument `case` refuses an unknown flag** — without a catch-all it runs its real
  work (`tools/tests/arg-guard.sh`).

## Bot rotations and the dungeon finder

- **`Result: 6` on an LFG teleport does not mean the party failed to enter.** `LFGMgr::TeleportPlayer` takes
  its `else` branch (`LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` = 6, `SMSG_LFG_TELEPORT_DENIED reason: 6`) when
  the member is already on the dungeon's map; a first teleport from another map logs `Result: 0`.
- **A self-queued bot run only forms if the pool's Chromie Time era covers the dungeon's.** Symptom:
  `Only 0/5 bots could be seated for the dungeon <id> queue: … 5 outside its era`. A Classic dungeon
  needs `cata` (record 5, mask `0x9`); `.bots chromietime <bot> classic` is refused. The era/mask
  detail is in the `wow-bot-commands` skill, *Dungeon Finder and the character's Chromie Time era*.
- **A bot-framework manager's container is shared by every map-update thread.** `BotAI::UpdateAI` runs on
  all `MapUpdate.Threads`, so an unlocked `std::map`/`set` write on the tick path of a singleton
  (`sBotRotationMgr`, `sBotQuestMgr`, …) corrupts the tree (`segfault at 20` in `_Rb_tree::…`); optimistic
  locking does not apply. Per-bot state lives on `BotAI`; a read-mostly cache is built at `Load()` or
  behind a `std::shared_mutex`; only cross-bot state takes a narrow mutex. A landing whose diff
  changes shared state (a `Bot*Mgr.h` member, a non-const `static`, a lock/atomic/thread, core threading
  code: `tools/tsan/tsan needs`) runs the ThreadSanitizer gate once per batch: the tip built with clang
  `-DTSAN=1` on a throwaway stack and booted with the pool bots (`tools/tsan/tsan gate`); a report whose
  access is in `src/server/game/Bots/` fails it. A race the diff cannot show (an existing member newly
  written from a map-update thread) is caught by the nightly full run (`tools/tsan/tsan nightly`,
  `wow-tsan-nightly.timer`), which opens a roadmap item. An accepted report is a reasoned line in
  `tools/tsan/suppressions.txt`.

## Measuring the bot's rotation from a live run

- **The post-cast check exists only for a spell whose effect it can observe.**
  `BotRotationMgr::QueueCastVerification` returns early unless `SpellEffectIsObservable` admits an
  aura or a `SCHOOL_DAMAGE`/`HEAL`/`HEAL_MAX_HEALTH`/`HEALTH_LEECH`/`INSTAKILL` effect, so `30455` Ice
  Lance, `75` Auto Shot, `44614` Flurry and `199786` Glacial Spike never log `verified` or
  `verification FAILED`. Oracle: `dev-tools/wowdb2/bin/wowdb2 find SpellEffect --where SpellID=<id> --where DifficultyID=0`.
- **The missile-travel half needs an INSTANT `Speed > 0` cast whose travel beats the 300 ms slack**
  (`dist > 0.3 * Speed` yd). A melee-range Frostbolt reads `verified` on both binaries, and cast-time
  spells are refused `SPELL_FAILED_MOVING` because the bot always moves; `44425` Arcane Barrage at
  14-35 yd works.
- **A rotation's `cast <id> victim` skips silently when the bot has no victim**, and `.bots teleport`
  empties it (`Player::TeleportTo` stops combat; only `FindNearbyAttacker` re-takes one). A silent phase
  is not evidence; give the rotation a `start_attack nearby_enemy` rule.
- **A scratch rotation is a row in `characters.bot_rotation_strategies`**, loaded once at bot-boot: an
  `UPDATE` in the slice's own DB plus a restart, never a `bot_rotations_dsl/**` edit from a slice. The
  accepted-cast line needs `Bot.Rotation.Debug=1`; the `verified` line is `TC_LOG_DEBUG`.

## Editing workflow tools

- **After editing a `.pi/extensions/*.ts` extension, load it.** A tool that does not parse vanishes from the
  harness's tool list while its siblings stay, and callers fail with what reads like their own mistake.
  `tools/tests/tool-load-smoke.sh` bun-imports every module (`node --check` passes the same broken file).
- **A harness tool is a snapshot from session start:** an edit made mid-session is invisible to that
  session's tool, so verify the edit by loading the module, or say plainly that it is unverified.

## Container, stack and agent lifecycle

- **The advertised world port must equal the published host port.** `SMSG_CONNECT_TO` sends
  `auth.realmlist.address` + `WorldServerPort`; a remapped compose port the realmlist does not advertise
  leaves the client stuck after character select.
- **After a dockerd kill or restart, bnetserver can hold a dead auth pool.** Both trinitycore services
  carry `restart: always`, but the daemon restarts containers in any order, so bnetserver can reach
  MySQL before it is ready: `[2013] Lost connection to MySQL server` with no `DatabasePool 'auth' opened`
  after it. Restart it the way AGENTS.md restarts live (the pre-restart check, then the ready+90s watch);
  a good boot prints `Added realm "Trinity"`.
- **A compose re-stand can race its own container removal** (`container name … is already in use`, held
  by the live container itself). A promote's check can read `bots online: 0` in that window; re-check
  the banner, the bot count and `StartedAt` after a minute.
- **The DB template's `#innodb_redo` is load-bearing.** `stack.sh template` snapshots a running db, so
  deleting the redo directory aborts the clone (`MY-013862`) and deleting its files aborts
  `MY-011971 … is in the future!`; only a `--with-db-stop` capture survives a file prune.
- **A missing subagent is not necessarily dead.** A harness registry loss leaves the process running;
  check its transcript and the slice's `git log`/mtimes for growth before re-spawning onto its slice.
- **`stack.sh up` refuses a stack whose running `worldserver --version` rev is not its tree's HEAD**
  (`new` seeds from the host build). A matching stamp is not "this binary is this tree byte for byte":
  when which binary runs is the question, `grep -ac "<a string only the change adds>" /usr/local/bin/worldserver`.
- **`trinitycore/` must be on `bots` before a promote.** Live bind-mounts `./trinitycore/sql`, so on
  `master` the boot WARNs every fork migration `applied … but is missing in your update directory`;
  `git -C trinitycore checkout bots` (or `framework/work.sh start`) first.

## Slice SQL mounts and the updater

- **A slice's updater reads the slice's own `tree/sql`** (`${STACK_DIR}/tree/sql` at
  `/home/circleci/project/sql:ro`), so `--sql`/`sqlOnly=true` is a restart that applies what the slice
  authored; `dev-loop.sh`'s `migration_preflight` refuses a stack whose mount source is another tree.
  Rows applied by hand do not verify the migration path — say which path produced the numbers.
- **The updater alone, without a boot:** with the slice's worldserver stopped (two updaters must not
  race), `docker run --rm --network container:wow-<slice>-db --entrypoint worldserver -v <slice configs>:/configs:ro
  -v <slice tree/sql>:/home/circleci/project/sql:ro -v <local_sql_fixes/{world,characters}>:/home/circleci/project/sql/custom/<db>:ro
  trinitycore/trinitycore:local --update-databases-only -c /configs/worldserver.conf --config-dir /configs/bots.d`;
  bind an empty directory over one subdirectory to hide it from the scan, and capture stdout and
  stderr separately (`Cleanup is disabled!` goes to stderr).

## Reading server state, logs and character rows

- **A bot-behaviour test observes what the bots do.** GM staging (teleport, `.go`, goal, spawn) puts a bot
  into a state its own goal leads to; stage what the mechanic reacts to (consumables, money),
  pick bots whose routes already pass the place, and wait on the mechanic's line at any target. Rule text: the `<engine>` block of
  `.claude/agents/wow_slice.md`.
- **A start or `.reload config` renames each file log to `<name>.log.<stamp>` and opens a new one**
  (the appenders' `APPENDER_FLAGS_MAKE_FILE_BACKUP` flag, `configs/worldserver.conf`): a saved byte
  offset or `--cursor` is void after it, and a reload leaves `observe` at `readiness: unknown` until the
  next start. Read a staged check (enable → run → read → revert) before any later reload, and use
  `tools/observe/observe <target> logs --since-boot` across the rotated copies. Read the file, not the
  console: `Appender.Console` stops at Info.
- **`DBErrors.log` holds the current boot**, and a `sql.sql` line goes there, not to `Server.log`
  (`Logger.sql.sql=2,DBErrors SqlDetail`): a `Server.log` count of 0 for such a pattern proves nothing.
- **A `characters` row is a snapshot, not live state.** It is written by the periodic save
  (`PlayerSaveInterval`), logout and `.saveall`; `Player::TeleportTo` lands in the row only at the next
  save. Flush first (`.bots save [<bot>]`, or `tools/observe/observe live console saveall`), or read the
  bot logger lines.
- **Never stage a character by writing `characters` or by GM shortcuts of the mechanic under test.** An
  online character's rows are overwritten by its next save, and `.learn`/`.aura`/`.cast` bypass the
  paths the test exercises. Spec and talents are chosen in the client, stacks and procs come from the
  rotation at a dummy, GM is for setup only; a world-DB row (`spell_script_names`, `spell_proc`) binds
  at startup. Rule text: the `<engine>` block of `.claude/agents/wow_slice.md`.
- **A console line never reaches the worldserver's stdin** — `feof(stdin)` halts the server.
  `tools/observe/observe <target> console "<line>"` goes through the Remote Access listener; the
  channel and its credentials are in [`operations.md`](operations.md), *GM / console*.
- **`stack.sh db` without `--batch` answers in mysql's human form** (the first line is the column
  header) and selects no schema (`ERROR 1046 … No database selected`). Parse `stack.sh db --batch`
  (mysql `-N -B`) or `tools/observe/observe <target> db`, and qualify the schema (`USE world;`).
- **A server-side `z` is not a floor, and a landing is not a pin's `z`.** `GetStaticHeight(MAX_HEIGHT)`
  (what `.bots teleport <bot> <x> <y>` prints) returns the topmost collidable surface — roofs in the
  Silvermoon hub — and a dropped character drifts while falling. Read the settled position from the
  *next* command's line in `GM.log`, then prove the row by standing there **and** using the object or NPC.

## SQL migration ids, streams and re-apply rules

`tools/sql-migration/wow-sql-migration check` refuses the first three before a commit; `next` allocates an id.

- **A migration id must be free and newer than the newest applied row** in that database: a non-newer
  id is skipped silently and the worldserver crash-loops on the missing column (`Could not prepare
  statements …`). A file inherited from upstream is exempt (`upstreamStale`), and upstream's ids win a
  collision.
- **A migration name lives in exactly one mounted stream** — the tree's `sql/updates/<db>/master/` or
  `local_sql_fixes/<db>/`: a duplicate aborts the whole update before the worldserver logs a line. A
  slice's SQL belongs in its own tree; `local_sql_fixes/` is only for a fix no branch carries.
- **An edit to an applied migration re-runs it** at the next restart (the updater compares the recorded
  content hash), so every file the project owns stays idempotent; upstream TrinityCore's SQL is never
  edited.
- **Retiring a table only local SQL defined** may go in the local stream (applies at an ordinary boot,
  no rebuild); SQL the code depends on belongs in the tree's `sql/updates/`.
- **A rollback across a schema migration crash-loops live.** Re-tagging `:prev` leaves the batch's
  migrations applied, so the old binary cannot prepare its statements, and its updater deletes the
  migration's `updates` row as orphaned (`Updates.CleanDeadRefMaxCount`) — a re-promote re-runs
  non-idempotent DDL. The queue drainer therefore never rolls back a batch that added
  `CREATE|ALTER|DROP|RENAME TABLE`: it holds (live and `bots` stay on the new tip, heads fail,
  `$RUNTIME_ROOT/queue/HOLD` refuses slice heads) until a person fixes forward or reverts the schema by
  hand and runs `tools/queue/drain release`. A data-only migration still rolls back and re-runs on the
  re-promote, so it stays idempotent (DELETE then INSERT). A hand rollback follows the same rule.

## Slice ownership, replays and worktree git

- **`tools/`, `dev-tools/`, `.claude/` and `.pi/` are not slice-owned.** A slice owns `stacks/active/<slice>/`; it
  reads and runs the root tools, and a change there is the main session's or a handed-back diff.
- **A slice branched before a rename re-adds the old file name at integration** (replay is creation
  order). Drop the stale file on the older branch or rebase it onto the renamer; the integration guards
  refuse it.
- **Every git query about a slice branch runs with `-C stacks/active/<slice>/tree`** — the branch lives
  in the `trinitycore` repo (`git -C stacks/active/<slice>/tree cherry -v bots slice/<name>`: `+` =
  not in `bots` by patch-id).

## Packaging and retired path vocabulary

- **`patch NNNN` is retired vocabulary.** A number resolves through `framework/patch-map.tsv` (its
  `subject` and `old_sha` columns); new work is cited by commit subject or sha.
- **C++ comments that name `tools/voidspark-compiler/{dslcheck.py,aplmap.py}`** (`BotRotationDsl.h`,
  `BotRotationMgr.cpp`) mean `tools/rotation-dsl/dslcheck.py` and `tools/rotation-dsl/dsl_vocab.py`
  (`GATES`); nothing resolves them, and the old headers of applied migrations stay as they are.

## Framework config and RBAC

The framework's keys live in `configs/bots.d/bots.conf`, loaded through `--config-dir /configs/bots.d`:

- **`--config-dir`, never `-cd`** (sticky short options make `-cd` = `-c d`, and the config falls back
  to its compile-time default).
- **The config-dir scan is recursive**, so the flag names a directory that holds only our file.
- **A config file needs one INI section** (`[worldserver]`): without it the file contributes nothing
  while still printing `Loaded additional config file …`.
- **"Has the client got the permission?" is a link question.** The framework's RBAC ids (1000-1017,
  `src/server/game/Bots/BotRbac.h`) reach GM level 3 through `rbac_linked_permissions` (192 → 1000-1017),
  so a `rbac_default_permissions` query finds nothing; a `rbac_account_permissions` row overrides the link
  either way. RBAC loads per world *socket* (a fresh socket or `.reload rbac` re-reads it), and only a
  client answers it (the console bypasses RBAC).

## Evidence archive and reap predicates

- **An evidence archive survives `stack.sh rm --all` by its shape** ([`dev-stacks.md`](dev-stacks.md), *Layout*).
- **A tree landing never adds a raw window or a top-level entry**: the tree's rule is
  `trinitycore/docs/evidence/README.md`; the root repo's exception is [`evidence/README.md`](evidence/README.md).

## Image builds, recreate and rebuild cost

- **A recreate restores the image's binaries**, reverting a dev-loop-deployed build. Recreate first,
  then `./dev-loop.sh --force`; the `--version` banner's `+` suffix marks a dev-loop binary
  (`./stack.sh live` and `tools/framework/framework promotion check` print the drift).
- **PCH blast radius:** `WorldSession.h` is in `gamePCH.h`, so touching it forces a near-full rebuild.

## Client slice input and rendering

- **Client input is compositor-scoped and its seat capability has to be held.** `client-inputd` holds
  one virtual keyboard and one virtual pointer; `keyinject` sends true evdev keycodes; the pointer is an
  absolute sway seat-cursor warp plus a press/release over `/state/input.fifo`. A client whose seat
  lost its capabilities is restarted, not fed more input; nothing uses `/dev/uinput` or host
  `/dev/input` (uinput is kernel-global), and `wtype` renumbers keys. Mechanism:
  [`client-input-isolation.md`](client-input-isolation.md).
- **A chord is written with a plus:** `client.sh <slice> key shift+i` (`k:42+k:23`); `key a b` is two
  taps, and `SHIFT-I` types a bare `i`.
- **A bank/auction/mail frame needs an `INTERACTTARGET` keybind first** (`bind <KEY> INTERACTTARGET` +
  `/reload`, or the slice's `bindings-cache.wtf`), then one single key press.
- **`launch` returns before the login screens are drawn**: it waits for the world socket, so a click
  issued then is lost on a blank panel and the flow still succeeds as the last-played character. Bind
  the wait, repeat the click, and take the verdict from the server (`assert-db … characters.online`).
- **A client at the licence picker or the offline-realm dialog never opens its world socket**, so
  `launch` can only time out: `launch --no-wait`, then `wait-screen login-glue <timeout>`. The picker
  draws when the battlenet account carries more than one licence; the realm dialog only while the
  realm is offline.
- **Loot a world GameObject at the pixel where the client's own tooltip names it, with the right
  button** (`client.sh click <x> <y> right`; the mailbox locator samples tooltips). Prove the loot by
  the server's rows (`character_currency`, `character_skills`, `character_research_project`); a locked
  chest's interact is an open-lock cast, so grep `GAME_OBJ` plus `CAST_SPELL`/`LOOT`, never one opcode.
  An opcode trace is `./stack.sh opcode-trace <slice> on` + `tools/observe/observe <slice> opcodes`
  ([`operations.md`](operations.md)). Repeat the click until the server's rows show the loot.
- **A GM teleport out of a starting-zone leash silently reverts.** Run `.gps` after every `.go` and
  read the `Map` back (`GM.log`), or use a character no leash holds.
- **A dead character cannot `type` a GM command**: the client never sends SAY while dead, but the
  server parses commands before the SAY `IsAlive` check — type it on a joined channel
  (`type '/1 .revive'`, or `/g`/`/p`). A character that fell through unloaded terrain is snapped first
  (`/1 .go xyz X Y`), then revived.
- Guarded by `client.sh` (records only): `Contrast` forced to 50 (`client-contrast-50`), the prefix's
  Windows build re-stamped (`client-prefix-win-build`), `/etc/machine-id` seeded (`client-container-machine-id`),
  a dead compositor refused (`client-compositor-liveness`), a used client world restarted
  (`client-second-launch-dies`).

## Bot sessions and packet noise

- **A clientless human session needs a socket.** To test a human-side path without a client, build a
  `WorldSession` on the public `shared_ptr<WorldSocket>` ctor over a connected loopback socket pair, register
  it with `sWorld->AddSession`, and drive `WorldSession::HandleBotPlayerLogin(guid)`. A socket-less session
  not flagged `IsBotSession()` is deleted by `World::UpdateSessions` on its first pass; never
  `SetBotSession(true)` for it. It is not in `BotMgr::_botSessions`, so no `BotAI` ticks it.
- **Bot sessions never receive packets**, so code depending on a client ack (the
  `SMSG_CONNECT_TO`/`CMSG_RESUME_COMMS` handshake) is bypassed — the login path is the post-handshake
  `HandlePlayerLogin`.

## Extraction masks and tile ids

- **Extract with `mapextractor … -e 15`** (dbc + maps + cameras + gt); `-e 13` leaves `data/dbc`
  empty. Oracle: `find data/dbc -type f | wc -l` before restarting.
- **An mmap/vmap tile's name is the server's index, not `32 - x/533`**: `gx = 63 - coord(x)` with
  `coord = trunc((v - SIZE_OF_GRIDS/2) / SIZE_OF_GRIDS + 32 + 0.5)` (`GridDefines.h`, `TerrainMgr.cpp`).
  `mmaps_generator` discovers tiles from the vmaps, and a WMO-only map's zero-grid `.tilelist` is normal.

## Bots as saved characters

- **Bots are ordinary saved characters** with their own game account (`<bnetId>#N` under
  `Bot.Test.Email`), so they survive restarts; only the in-memory sessions are recreated.
- **A bot's route cursor is cached in memory**: `ResumeRouteCursor` reads `BotMgr::_botRoutes`, so a
  `DELETE` of the `character_bot_route` row alone resumes the old route; clear it with
  `sBotMgr->SaveBotRoute(guid, "", 0, "")`.

## Log-reading guardrails and work.sh integration

- The noise hook refuses recursive greps from the root, streaming logs and a raw `DBErrors.log` read;
  its refusal names the bounded form (`tools/observe/observe`). Integrating a named branch already in
  `bots` is refused by the integration guards.

## Slice test diagnostics

- **The client image bakes the entrypoint**: after a `docker/client-entry.sh` or `Dockerfile.wowclient`
  change every slice runs the old code until `docker build -f docker/Dockerfile.wowclient -t
  trinitycore/wowclient:local docker` (`stack.sh` builds it only when missing).
- **`TC_LOG_TRACE` never emits in this release build**, while the same logger's other lines do. Prove a
  logger's delivery with a `TC_LOG_DEBUG`/`TC_LOG_INFO` line (`Logger.scripts=2,Console Server`).
- **A staged item in bag 0 slots 0-18 is equipped**, so an unequippable one is refused
  (`EQUIP_ERR_NOT_EQUIPPABLE`) and mailed back. Stage into a backpack slot (from
  `INVENTORY_SLOT_ITEM_START`, 35) and read the bag/slot back.

## Tool authoring in .pi and stub hosts

- **A stub host needs `maxBuffer`:** `node:child_process.spawnSync` under Bun caps output at 1 MiB and
  reports `exitCode`, not `status`; pass `{ maxBuffer: 64 * 1024 * 1024 }` (or use `Bun.spawn`).
- **An implementation module belongs in `.pi/extensions/lib/`**: every `.ts` directly in
  `.pi/extensions/` becomes its own extension.
- **A tool reads a CLI's ops from the CLI** (`./client.sh --ops`), never from a hand-copied list;
  `tools/client-testing/tests/selftest.sh` checks the table against the dispatch arms.

## Bot travel router and TC map lookups

- **`DB2Manager::GetUiMapPosition` with a real `areaId` returns the continent, not the zone**: an
  `AreaID`-0 assignment outranks the matching one, and the lookup does not fail, so a fallback never
  runs. Pass `areaId 0`, as `TaxiPathGraph` does.

## SmartAI data

- **A SmartAI timer that must run out of combat is `event_type` 60 (`SMART_EVENT_UPDATE`) or 1
  (`SMART_EVENT_UPDATE_OOC`) with a non-zero repeat.** `event_type` 0 is `SMART_EVENT_UPDATE_IC` and never
  fires on an unengaged creature (`SmartScript.cpp` `UpdateTimer`); a 0/0 repeat is forced
  `NOT_REPEATABLE` and fires once at spawn, with `Missing Repeat flag` in `DBErrors.log`
  (`SmartScriptMgr.cpp` `LoadSmartAIFromDB`). Any SmartAI timer runs only while a player or active object
  is within grid activation range of the creature (`Map::Update`).
