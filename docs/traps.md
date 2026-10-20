# Traps

## Contents
- [Runtime trees, symlinks and relocation](#runtime-trees-symlinks-and-relocation) · [Bot rotation ladders and the dungeon finder](#bot-rotation-ladders-and-the-dungeon-finder) · [Measuring the bot's rotation from a live run](#measuring-the-bots-rotation-from-a-live-run) · [Editing workflow tools](#editing-workflow-tools)
- [Container, stack and agent lifecycle](#container-stack-and-agent-lifecycle) · [Slice SQL mounts and the updater](#slice-sql-mounts-and-the-updater) · [Reading server state, logs and character rows](#reading-server-state-logs-and-character-rows)
- [SQL migration ids, streams and re-apply rules](#sql-migration-ids-streams-and-re-apply-rules) · [Slice ownership, replays and worktree git](#slice-ownership-replays-and-worktree-git) · [Packaging and retired path vocabulary](#packaging-and-retired-path-vocabulary)
- [Obsolete SourceDirectory mirror](#obsolete-sourcedirectory-mirror) · [Framework config and RBAC](#framework-config-and-rbac) · [Evidence archive and reap predicates](#evidence-archive-and-reap-predicates)
- [Image builds, recreate and rebuild cost](#image-builds-recreate-and-rebuild-cost) · [Client slice input and rendering](#client-slice-input-and-rendering) · [Bot sessions and packet noise](#bot-sessions-and-packet-noise)
- [Extraction masks and tile ids](#extraction-masks-and-tile-ids) · [Bots as saved characters](#bots-as-saved-characters) · [Log-reading guardrails and work.sh integration](#log-reading-guardrails-and-worksh-integration)
- [Tool authoring in .omp and stub hosts](#tool-authoring-in-omp-and-stub-hosts) · [Bot travel router and TC map lookups](#bot-travel-router-and-tc-map-lookups)

Every trap here was paid for — with a crash-loop, a wrong theory or a lost session. Read the ones for
the subsystem you are about to touch, and add one when you find a new class.

> Enforcement status is generated into [`traps-index.md`](traps-index.md) from
> `tools/traps/registry.jsonl`: each trap is `enforced` (a guard *and* a test), `guard` (a code path
> removes the hazard, no test yet), `advisory` (no in-repo signal — prose only) or `obsolete`. The
> guard tests are the suite `./check.sh` runs (`tools/tests/`), so a rule whose guard is deleted
> shows up as a red suite rather than as prose only a careful reader remembers.
> **Query it instead of reading this whole file:** `tools/traps/traps list|search <re>|show <id>|vocab`
> (`/traps` for the human). `show <id>` returns one record plus the narrative section below that its
> `anchor` names, so a subsystem task reads one trap (~1 KB), not 58 KB.

Extracted verbatim from the pre-compaction [`AGENTS.md`](../AGENTS.md) on 2026-09-30 (lines 447-711 of [`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md)), as the on-demand
home for detail the compact contract links to. Four edits, all on 2026-09-30: the publishing path
(`local_sql_fixes/cpp/` -> `framework/`); the recreate trap's build-source sentence (a release build
takes the clone's **committed** `bots` branch, not the bundle — the build-source design was corrected
the same day); the slice-worktree git recipe's path (`stacks/<slice>/tree` ->
`stacks/active/<slice>/tree`, the layout the same day's stack change introduced; the archive paths
`stacks/<slice>-logs-<stamp>/` are *not* translated); and one **added** bullet (in the packaging
section) recording the C++ comments that still name the pre-move grammar paths, which no C++ edit was
authorized to change. A **fifth** edit (2026-10-01) corrects the one trap that promised a surviving log
archive — the *commit before you reap* bullet — because no archive is created any more and the 232
accumulated ones were deleted (see [`docs/dev-stacks.md`](dev-stacks.md)). A **sixth** edit
(2026-10-01, the second slice-speed pass) rewrites the *slice cannot apply its own tree's SQL* bullet
and marks its `SourceDirectory`-mirror companion obsolete: a slice now reads its **own** tree's `sql/`,
so the updater applies what the slice authors (the measurements, the `db binlog` change and the db
health gate are in [`docs/history/slice-dev-speed-2026-10-01.md`](history/slice-dev-speed-2026-10-01.md)).
A **seventh** edit (2026-10-01, the X-free client slice) rewrote the *client-slice input* trap, and an
**eighth** (item 325's acceptance run) appended the fifo and `keyinject` keysym notes to it; the fifo
and pointer-oracle halves were **removed on 2026-10-02** with the pointer path itself (item 326), so the
trap read as keyboard-only until item 328 (the eleventh edit below).
A **ninth** edit (2026-10-03) adds the archive pointer to the *slice ownership* trap's
`compile_classcodex.py` mention, which retired to `docs/history/retired-rotation-compiler-2026-10-03/`
the same day.
A **tenth** edit (2026-10-03) adds the query-tool pointer to the enforcement note above: the registry is
now readable through `tools/traps/traps`, so this narrative is read by section
on demand rather than whole (no trap text changed).
An **eleventh** edit (2026-10-04, item 328) restores the pointer to the *client-slice input* trap: the
pointer capability and `/state/input.fifo` are back and the `click`/`move`/`button` ops work, because
item 326's "an absolute click can never land" was a property of the *deleted* fifo `motion_absolute`
path, not of the compositor (the absolute sway warp is adopted even in wine's relative mode).
A **twelfth** edit (2026-10-06, item 347's live verification) **adds two bullets** and no rewriting: the
*client slice* section gets `launch`-returns-before-the-login-screens (a click then is lost on a blank
panel and the flow exits **0** with the wrong character — server verdict required), and *reading server
state* gets `stack.sh db`'s missing default schema and its column header (the two ways its output lies
to a parser, both measured that day; `stack.sh db --batch` is the machine form).  Amended the same day,
same subject: the client bullet's verdict query is the guid-qualified one the tests actually run.
Everything else — every date, measurement and trap — is the original text. Exact pre-move bytes:
[`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md).

A **thirteenth** edit (2026-10-08, item 327) **adds** a section (four bullets, a new anchor) and no
rewriting: *measuring the bot's rotation from a live run* records what four live attempts on item 323's
post-cast verification cost — the check exists only for a spell whose effect it can observe, the
missile-travel half needs an instant `Speed > 0` cast beyond the 300 ms slack, and a `cast <id> victim`
step with no victim is silent. Its registry record is `bot-postcast-check`.

A **fourteenth** edit (2026-10-10, item 431) **rewrites** the *reading server state* item on the console
channel: it no longer says `docker attach` is the only path or that `Ra.Enable = 0`. The config now
ships `Ra.Enable = 1` on `Ra.IP = "127.0.0.1"`, and one-shot console lines go through the Remote
Access listener via `docker exec` (a separate process, so the server's stdin is never touched); the
old `^D`/detach-keys workaround is recorded as the shape that still halted a slice. The interactive
`./stack.sh console <name>` (no line) keeps `docker attach`.

> Two references in this section deliberately keep the **retired** path *as an address*: the
> `local_sql_fixes/cpp/patches/` name inside the quoted header of an *already-applied* migration
> (editing it re-runs that migration — see the migration trap), and the
> `git show …^:local_sql_fixes/cpp/patches/0255-…patch` recovery command, which reads a path that
> exists only in this repo's git history. (The C++ comments quoted further down are a third,
> *comment-only* case: they name the pre-move grammar files (`tools/voidspark-compiler/dslcheck.py`,
> `aplmap.py`'s `GATES`) and are left alone because no C++ edit was authorized — nothing resolves
> them.)

---

## Runtime trees, symlinks and relocation

- **A directory that is now a symlink must be copied with `-H`, never `cp -a` (2026-10-01, item 318).**
  `cp -a` copies *the link*, and with `--reflink=always` it still prints `Successfully cloned
  (reflink)`, so a slice's `mysql/`, `logs/` and `client/` end up being the live ones'. This fired for
  real while the runtime trees were being moved: the slice's mysqld and the live one shared `ibdata1`,
  InnoDB wrote `Page … log sequence number … is in the future!`, the live mysqld died, the worldserver
  lost its DB (`Lost connection to MySQL server`) and every bot froze; the mysqld that started next then
  wrote on the **unlinked** live datadir under a new name while the checkout path held a fresh empty
  directory (the datadir was uid 999 then and the copy+delete ran through a root helper container; since item
  538 every service runs as the host user and the datadirs are plain user-owned trees). Recovery is `FLUSH TABLES` before any
  shutdown, then a restart: the data was intact (`mysqlcheck` OK, `creature_template` 227633).
  Rule: **`cp -RH --preserve=all --reflink=always`** - reflink (cheap), `-H` dereferences the *source*
  link (`-L` would instead flatten the *inner* links), `--preserve=all` keeps ownership, which is why a
  helper-side copy comes out `accoleon`-owned even though the helper is root. Before booting a clone,
  assert it is not the source: `stat -c %i` a **nested** file on both sides - an assertion on the
  *parent* directory's inode cannot see a copy of the child, which is how the first apply "passed"
  while copying.
- **A container `mv` between two bind mounts is a copy, not a rename (2026-10-01).** `docker run -v
  /host/repo -v /host/repo-runtime … mv /host/repo/x /host/repo-runtime/x` is `EXDEV`, so GNU `mv` falls
  back to copy+delete: the inode changes and the "move" costs a full copy of a 285 GB tree. Do the move
  where both ends share the parent mount (`runtime-relocate.sh` does), or drop the inode-preserved
  assumption - and if a script asserts it, assert it on the **moved tree's own** inode.
- **`git clean -xdf` deletes the runtime links** (they are ignored paths, so `-x` matches them; the dry
  run lists `client`, `data`, `logs`, `mysql`, `tdb`, `stacks/active`, `stacks/db-template`,
  `stacks/client-template`, plus `.omp/worktrees/` and `build/`). The *data* is safe in
  `/home/accoleon/wowmidnight-runtime/`; restore the names with `./tools/stack/runtime-relocate.sh
  --restore` (idempotent; `--check` only reports, it changes nothing). The relocation did buy the speed: that dry run went from walking 285 GB to
  **0.027 s**.

## Bot rotation ladders and the dungeon finder

- **The rotation ladder has no row importer any more (item 267, 2026-09-30).** `bot_rotation`/`bot_rotation_condition` are dropped; the ladders live in `characters.bot_rotation_strategies`, generated from the committed `bot_rotations_dsl/**` tree by `tools/rotation-dsl/compile_dsl.py` and reaching a slice through its **own tree's** mounted migrations (`2026_09_30_22` + `_23` - the slice's worktree is a branch off `bots`, so it carries them and its boot applies them; until 2026-10-01 the mount named the *live* tree instead, which happened to hold the same files). The old importer (`tools/rotation-compiler/import-rotations.sh`) is **deleted** and `stack.sh`'s slice-data import now imports the guide tables only, so a session that still reaches for the importer will not find it — **tuning a rotation is a `bot_rotations_dsl/` edit + a DSL compile** (`skill://wow-rotation-dsl`).
- **A self-queued bot run only forms if the pool's Chromie Time era covers the dungeon's.** The finder's own lock
  map applies to the self-queue candidate filter (item 198), so a pool in era `df` asking for a Classic dungeon
  (The Stockade, LFG id 12) answers `Only 0/5 bots could be seated for the dungeon 12 queue: … 5 outside its era`.
  `.bots chromietime <bot> classic` is **refused** — no Chromie record's own era is classic; `cata` (record 5,
  mask `0x9`) is the timeline that covers it (2026-09-29).
- **A bot-framework manager's container is shared by every map-update thread (items 435, 436, 2026-10-10).**
  `sBotRotationMgr`/`sBotQuestMgr`/`sBotGuideMgr`/… are singletons, `BotAI::UpdateAI` runs on all
  `MapUpdate.Threads`, and two bots on *different* maps tick at the same instant - so an unlocked
  `std::map`/`set` write on the tick path (a lazy cache fill, a log-once set, `operator[]`) corrupts the tree:
  `segfault at 20` in `_Rb_tree::_M_get_insert_hint_unique_pos`. Dormant for weeks while bots shared few maps; item
  355's per-tick interrupt claim tables made it a ~3-minute live crash loop. **Optimistic locking does not apply** -
  a reader walking a node container during a rebalance faults before any version check. The rule: per-bot state
  lives on the bot's own `BotAI` (one thread, no lock); a read-mostly cache is built at `Load()` or behind a
  `std::shared_mutex`; only truly cross-bot state (interrupt claims) takes a narrow mutex. Item 435's global
  `recursive_mutex` in `BotRotationMgr` is the stopgap, not the pattern. Guarded since item 437: `tools/bot-race-guard/bot-race-guard` (in `./check.sh`) fails on a singleton container written
  outside `Load*`/`Initialize*`/the constructor with no lock in scope; known debt is listed, reasoned, in `tools/bot-race-guard/allowlist.txt`.

## Measuring the bot's rotation from a live run

- **The post-cast check exists only for a spell whose effect it can observe (2026-10-08, item 327).**
  `BotRotationMgr::QueueCastVerification` returns *before* queueing anything when the spell fails
  `SpellEffectIsObservable` (`BotRotationMgr.cpp:195`), which admits only an effect with
  `ApplyAuraName != SPELL_AURA_NONE` or a `SPELL_EFFECT_SCHOOL_DAMAGE` / `HEAL` / `HEAL_MAX_HEALTH` /
  `HEALTH_LEECH` / `INSTAKILL` effect. So a spell can be cast, land and move health and still produce
  **no** `rotation cast verified` and **no** `verification FAILED` line on either binary: `30455 Ice
  Lance` (the frost ladder's instant filler) carries only `SPELL_EFFECT_SCRIPT_EFFECT` (77), and
  `75 Auto Shot` (effect 31), `44614 Flurry` and `199786 Glacial Spike` (effect 3, `DUMMY`) are in the
  same class. Read the client data before choosing the spell —
  `dev-tools/wowdb2/bin/wowdb2 find SpellEffect --where SpellID=<id> --where DifficultyID=0` — because
  a run that names an unobservable spell is measuring the absence of a line, not the defect.
- **The missile-travel half needs an INSTANT `Speed > 0` cast beyond the 300 ms slack (2026-10-08, item
  327).** The check's pre-fix delay is `castTime + 300` (`QueueCastVerification`), so the *travel* has to
  exceed 300 ms: `max(dist, 5) / Speed > 0.3`, i.e. **`dist > 0.3 * Speed` yards** — and at the core's
  5-yd floor a melee cast travels `5/35 = 143 ms` for Frostbolt 116, under the slack, so a melee cast
  reads `verified` on *both* binaries and proves nothing. `116` (1750 ms cast) and `133 Fireball` are
  refused `SPELL_FAILED_MOVING (75)` whenever the caster moves, and the bot always moves (victim
  acquisition issues `MoveChase(victim)` with no range, so it runs to melee; the retreat's band chase
  re-moves it; the quest route walks it). A landed observation therefore needs an **instant** projectile:
  `44425 Arcane Barrage` (instant, Speed 24, `SPELL_EFFECT_SCHOOL_DAMAGE`) at 14-35 yd gives 583-1450 ms
  of travel. Three spells and four sessions went into that one line; the delivered pair is
  `MBI-327-LAND3-EVIDENCE.txt`, raised out of the `bots` tree to the root repo's
  `docs/reports/mbai-h2h/` on 2026-10-08 (item 373).
- **A ladder's `cast <id> victim` skips *silently* when the bot has no victim, and `.bots teleport` is
  what empties it (2026-10-08, item 327).** The action's target is resolved **before** its guard
  (`BotRotationMgr.cpp:5096-5105`) and an empty `bot->GetVictim()` takes a plain `continue` — no refusal
  line, no cast line, no idle line. A phase that logs nothing for that bot is therefore *not* evidence
  that the ladder did nothing. `Player::TeleportTo` stops combat, and the victim is re-taken only by
  `FindNearbyAttacker` over `bot->getAttackers()` (`:4575-4596`), so a `.bots teleport` campaign needs the
  ladder to carry a `start_attack nearby_enemy` rule (or the mob to re-engage) for its casts to reappear.
- **A rotation scaffold is a DB row, and its lines have two loggers (2026-10-08, item 327).** The engine's
  only rotation representation is `characters.bot_rotation_strategies`, loaded **once at bot-boot**, so a
  scratch ladder is an `UPDATE` in the slice's own `characters` DB plus a restart — never an edit to the
  root repo's `bot_rotations_dsl/**` (a slice cannot write it). `EnsureSpellsKnown` learns the ladder's own
  spells, so the row also supplies `HasSpell`. The accepted-cast line is `TC_LOG_INFO` behind
  `Bot.Rotation.Debug=1`; the `verified` line is `TC_LOG_DEBUG`, so a missing one means the bots logger's
  level, not the defect. `Appender.Bots` runs with mode `w`: a `.reload config` mid-phase **truncates** the
  file, which silently cuts the lines a parser is about to read.

## Editing workflow tools

- **After editing a workflow tool, load it.** An unparseable `.omp/tools/*.ts` file does not error at the call
  site — it simply **disappears from the `xd://` device list** while its siblings stay, and every `integrate`/
  `check` invocation then fails with something that reads like a mistake in the caller. 2026-09-29: a backtick
  left unescaped inside a template literal in `lib/framework/wow_integration.ts`'s refusal message made that tool vanish this
  way; the fix is one character, the diagnosis was an hour. **And the device is a snapshot from session start:**
  `xd://<tool>` keeps the module it loaded when the session began, so an edit made *during* a session is
  invisible to its own device (a `check` run through it silently exercises the old code), while a direct
  `import` of a tool only works while the kernel still has the harness package — after a kernel loss it fails
  with `Cannot find package '@oh-my-pi/pi-coding-agent'`. So verify a tool edit in the session that made it, and
  when that is no longer possible say plainly that the change is unverified rather than pointing at a stale run.

## Container, stack and agent lifecycle

- **A host upgrade can SIGKILL dockerd and neither `restart: unless-stopped` nor compose brings the
  worldserver back.** 2026-09-29 17:39-17:43: `pacman -Syu` (glibc, firefox, …) started a system upgrade
  and logind a suspend; systemd ran `Stopping Docker Application Container Engine...`, its stop-sigterm
  **timed out after 10 s**, dockerd was `SIGKILL`ed (`Failed with result 'timeout'`) and every container
  died with it — `wowmidnight-worldserver` exited **128** with `Halting process...` (its own SIGTERM
  handler), `wowmidnight-builder` exited **255**. On the way back up (17:40:49) the daemon restarted the
  containers whose exit it had *not* recorded as a stop, so `wowmidnight-bnetserver` came up **5×**
  against a MySQL that was still initialising (`Can't connect to MySQL server on 'db:3306' (111)`) and
  the worldserver was **not** restarted at all. Diagnosis: `journalctl --since … | grep -E 'Stopping
  Docker|stop-sigterm|SIGKILL'`, `docker inspect wowmidnight-worldserver -f '{{.State.ExitCode}}
  {{.RestartCount}}'`, and the live log's last line (`Halting process...` = the daemon's stop, *not* a
  crash). Recovery, in this order: **`docker compose up -d worldserver`** (it boots, and the updater
  applies whatever migrations the tree gained) and then, because bnetserver can hold a dead auth pool
  (`[2013] Lost connection to MySQL server`, no `DatabasePool 'auth' opened` line after it),
  **`docker compose restart bnetserver`** — a good boot prints `DatabasePool 'auth' opened successfully`
  and `Added realm "Trinity" at … (port 8185)`. Both trinitycore services now carry
  **`restart: always`** so a daemon kill revives them by itself; the failure is *not* a code fault and
  `RestartCount` stays 0 through it. Note what the `depends_on: db: condition: service_healthy` gate
  does and does not do: it orders a `docker compose up` (both trinitycore services already have it),
  but it is **not** a restart-time guarantee — a daemon restart re-starts containers by policy, in any
  order, which is why bnetserver can still reach MySQL before it is ready (the recovery above is the
  answer, not the gate).
- **A compose re-stand can race its own container removal.** `up -d --force-recreate` can fail with
  `container name … is already in use` while the old container is still being removed — and the name-holder is
  the live container itself, not a slice (check `com.docker.compose.project`/`working_dir` before removing
  anything). The promote's own verification can read `bots online: 0` from that window; re-check the banner,
  the bot count and `StartedAt` after a minute before concluding an outage.
- **The DB template's redo log is load-bearing - do not prune it the way the binlogs were.** `stacks/db-template/mysql` carries the live server's 2 GiB `#innodb_redo` (32 × 64 MiB files), and the clone's start is validated against the LSN that redo carries, not the datadir header's: `stack.sh template` stops only the **worldserver** by default and leaves the live **db running** (`--with-db-stop` is opt-in), so the snapshot is **unclean** and its header LSN lags some data pages. (The clone does not *replay* the redo - it starts with no recovery work logged - so the 2026-10-01 "stopping the db is unnecessary" still holds; *presence* is what matters.) Measured 2026-10-03 on reflink clones of the real template. Deleting the `#innodb_redo` **directory** aborts `MY-013862 Neither found #innodb_redo subdirectory, nor ib_logfile* files` (even after a clean shutdown). Keeping the directory but deleting the **files** aborts `MY-011971` `Tablespace … log sequence number … is in the future!` on the *current* template - yet **starts fine** after a clean shutdown (227 633 `creature_template` rows intact). So `prune_template_binlogs`'s pattern does **not** extend to redo: if it is ever to go, capture with `--with-db-stop` first and delete only the files. Apparent `du` would fall 4.1 GB → 2.1 GB while `df` moves ≈0 (those extents are reflinked from the live datadir). Detail: `docs/history/db-memory-2026-10-03.md`.
- **A slice must commit before it reaps — and since 2026-10-01 an uncommitted slice leaves *nothing*.** `stack.sh rm` removes the containers, the datadir *and the worktree* and keeps only the branch; it used to also keep a log archive (`stacks/<slice>-logs-<stamp>/`), which is where an uncommitted slice's work was once recovered from (2026-09-29: the eight dungeons' 51-row entrance migration was reaped uncommitted at 16:47 and had to be recovered verbatim from `…-logs-20260929-164716/worldserver/apply-entrances.sql`, md5 `0e5816481893017594095dfe5a4a30f7`, into `local_sql_fixes/world/2026_09_29_98_…`). **That safety net is gone** (user decision 2026-10-01: no archive is created and the 232 accumulated ones were deleted), so the copy above no longer resolves and a reap of an uncommitted slice is now unrecoverable. Commit in the slice *before* the reap; when recovering from a surviving copy, verify it by md5, row count and the applied-id rule before shipping it.
- **`Not found` on `agent://<id>` does not mean dead — check `history://<id>` for growth before re-spawning a resume agent.** Found the hard way twice on 2026-09-29: a host restart dropped two agents' *registry* entries while their processes kept working, so `DungeonEnd` and `EntranceRows` were re-spawned as "...Resume" agents onto slices their originals still owned — two writers per worktree, two clients driven on one slice, and a rebuild by one that killed the other's in-flight run. `history://<id>` still grows for a live agent, its tool calls are visible there, and its `git log`/file mtimes show up in the slice; the deliverable is also recoverable from the files even when the result message can never be delivered (an unregistered agent's report never arrives - read its transcript instead). The enforceable split when it happens: the *reachable* agent stands down to read-only, because the unreachable one cannot be told anything.

- **A slice `new` seeds its build/deploy dir from the HOST build, so a slice whose tree is AHEAD runs
  other code than its tree holds — and nothing looks wrong.** 2026-10-07, item 357's phase 3: the fresh
  slice `arch-p3` (worktree at `031c75e42259`) booted the host's pre-port `be69c5135cc6`. The
  worldserver came up, the mounted SQL applied, the characters and their data worked, and the
  archaeology block (`World.cpp`'s load calls, `Player::HandleArchaeologySurvey`) was simply absent —
  and that run then blamed the empty hotfix tables for it, for 19 minutes. The seed is deliberate (a
  full build is ~40 minutes and `dev-loop.sh --stack` rebuilds anyway), so the fix is a check, not a
  removal: **`stack.sh up` now REFUSES a stack whose running `worldserver --version` rev is not its
  tree's HEAD** — printing both revs and `./dev-loop.sh --stack <name>` — `stack.sh rev <name>` gives
  the same verdict standalone, and `new` prints the mismatch as a warning (it cannot build for the
  caller). The corollary for any freshly created slice: `--version` is the only thing that tells a
  seeded build from the tree's own, so read it before driving the slice.

  **What the check does *not* say.** The oracle is the binary's `--version` **stamp** (the
  `revision_data.h` CMake writes at configure time), and item 150's record already has a case where that
  stamp went stale: a rebuild in place can keep the revision it was configured with, so a matching
  stamp means "this is not a seeded *other* revision", not "this binary is this tree byte for byte".
  That is enough for this trap - the seed's stamp is accurate, which is exactly how P3 could read
  `be69c5135cc6` - but a `rev ok` is not a licence to skip a rebuild after an edit. When which binary is
  running *is* the question, the repo's stronger oracle is a string only the change introduces:
  `grep -ac "<that string>" /usr/local/bin/worldserver` (item 150).

- **A resumed stack was swept by its `new` stamp.** Item 702 run 3 (2026-10-18) ran `./stack.sh release`
  on an 11h-old held stack and then `up`; while the worldserver booted with 0 bots online, another
  session's `new` pre-sweep (3h) reaped it - worktree and datadir gone, only the branch survived. `up`
  needs no release (a held stack is never swept, and `up` does not check the hold); the sweep now also
  keeps a stack whose worldserver started less than the stale window ago (`stack-sweep-resumed-stack`).

- **A slice run with no analysis is a script runner, and a review of its counts is no review** (item 687 audit,
  2026-10-18). Runs 2-7 of the LibRover client oracle: 218 minutes of wall time, 1-5 minutes of model activity per
  run. Each ran the 10-case override-vs-staged gate (about a minute of game time), saw it fail (1-4/10 vs 9/10),
  then started a 429-case batch (116 minutes in all) and re-routed the unchanged offline side of `harness diff`
  (61 minutes); every batch was discarded at the next finding. No run read a failing trace against the LibRover
  source (run 7's brief said "do not explain"), and the main session approved each rerun from the file counts.
  The main session then briefed a 45-minute run on a zone-text hypothesis the offline harness refuted in two
  minutes. Gate first; after a failed gate, analyse (traces + source + the cheapest test); route an unchanged
  offline side once; the reviewer tests a hypothesis offline before a slice run is spent on it.

## Slice SQL mounts and the updater

- **Fixed 2026-10-01 - a slice's updater now reads the slice's own tree, so a slice *does* exercise the migration path.** `stacks/compose.slice.yml` mounts `${STACK_DIR}/tree/sql` at `/home/circleci/project/sql` (`:ro`), and `--sql`/`sqlOnly=true` means "restart so the updater applies it": nothing is copied (the daemon refuses to write into any `:ro` bind - `mounted volume is marked read-only`), and `migration_preflight` compares the mount's **source** with the loop's own tree, so a stack created before the fix is refused rather than deployed into. Until that date the same line named `./trinitycore/sql` - the *live* tree - so `sqlOnly=true` always died on the `docker cp` and a migration authored in `stacks/active/<slice>/tree/sql/updates/world/master/` had to be hand-applied inside the slice to be observed; the measurement and the narrative are in `docs/history/slice-dev-speed-2026-10-01.md`. "The rows are live in the slice" therefore does not mean "the migration path is verified"; both entrance/auth and 205/210 hit this on 2026-09-29, and each report should say which path produced its numbers. Two other routes read a **chosen** tree (still useful when the point is the updater's own scan, or to hide one directory), and both were used on 2026-09-30 by the `sqlold` slice: point the slice conf's own `SourceDirectory` at the `/logs` mirror (next bullet), or run the image **directly** — `docker run --rm --network container:wow-<slice>-db --entrypoint worldserver -v $PWD/stacks/active/<slice>/configs:/configs:ro -v $PWD/stacks/active/<slice>/tree/sql:/home/circleci/project/sql:ro -v $PWD/local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro -v $PWD/local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro trinitycore/trinitycore:local --update-databases-only -c /configs/worldserver.conf --config-dir /configs/bots.d` — with the slice's own worldserver stopped first, because two updaters must not race on the clone's database. The one-off form is also the only way to hide **one** directory from the scan: bind an *empty* directory over `…/sql/old`, which is what made the `sql/old` cleanup's "files absent, rows present" arm observable at all (28 include-directory warnings + 11,208 orphan warnings + 4 `Cleanup is disabled!`; `Cleanup is disabled!` goes to **stderr**, everything else to stdout, so capture the streams separately — merging them with `2>&1` interleaves mid-line and miscounted 11,208 as 11,207 in the first arm). `--update-databases-only` (`src/server/worldserver/Main.cpp:298`) runs `StartDB()` — the whole updater — and returns before any map or session work, so an arm costs seconds of stdout instead of a boot. Which tree a slice's container reads is visible without starting anything: `docker compose -f docker-compose.yml -f stacks/compose.slice.yml config` resolves that bind's source to `<root>/stacks/active/<stack>/tree/sql` with `read_only: true` (since the 2026-10-01 fix; before it, to `<root>/trinitycore/sql`), and `./dev-loop.sh`'s preflight reads the same source out of `docker inspect`.

## Reading server state, logs and character rows

- **A bot-behaviour test never moves the bot off its route** (item 571 P2 run 1, 2026-10-18). The run ranked
  vendors by what they sell, teleported a level-38 questing bot (Thousand Needles guide) to Otonambusi on
  Azuremyst Isle (map 530, a level 1-10 zone), and waited for `Bot 'Hadrian' vendor 18810`. The bot did
  what the design says: it went back toward its route (Portal to Stormwind, then its hearthstone) and
  restocked on the way - `vendor 1285 'Thurman Mullby': bought 20 drink, 20 food ... 1 bag`, `vendor 12781
  'Master Sergeant Biggins': bought ... 5 heal potion, 5 mana potion` - but nothing matched the one-vendor
  wait, so the run teleported it back twice more; eleven timed-out waits were 27 of its 50 minutes. Stage the
  state the mechanic reacts to (delete the consumables, set the money), pick bots by a query of where their
  routes already pass, leave position and goal alone, and wait on the mechanic's line for any target.

- **`.reload config` truncates `Server.log` and `Bots.log` on a running server.** The reload re-runs `sLog->LoadFromConfig()` (`src/server/game/World/World.cpp:581`), which `Close()`s every appender and reopens it (`src/common/Logging/Log.cpp:390`); `Appender.Server` and `Appender.Bots` are mode `w` (`configs/worldserver.conf:4151,4160`), so both files restart empty - with no restart, no rotated copy, and the boot marker gone (`observe live` reports `readiness: unknown` until the next start). A byte offset or `--cursor` taken before a reload points past the new end, so a `tail -c +OFF | grep -c` reads nothing and scores a vacuous 0 (item 515's first live verification run, 2026-10-16). Order a staged check **enable → run → copy/grep → revert**: read the log before any later `.reload config`, and treat a file smaller than the saved offset as a void run.

- **`logs/worldserver/DBErrors.log` holds exactly one boot.** `Appender.DBErrors` is mode `w` with no backup flag (`configs/worldserver.conf:4131`), so `AppenderFile::OpenFile` calls `fopen(..., "w")` at every worldserver start and truncates it (`src/common/Logging/AppenderFile.cpp:61,115`) - a count taken from it is a count **for that boot**, not a cumulative one. A 10 MiB mid-run rotation renames the part written so far to `DBErrors.log.<stamp>` and reopens fresh (`AppenderFile.cpp:89-90`), so only a whole long run spans the rotations. And a `sql.sql` line is written to **this** file, not `Server.log` (`Logger.sql.sql=2,DBErrors SqlDetail`, `configs/worldserver.conf:4166`; the appender's level 5 keeps just its errors), so a `tools/observe/observe <slice> logs --match count` of 0 for a `sql.sql` pattern is expected and proves only that `Server.log` does not carry it - when the question is "which dungeons are still locked out", the loader's own line in the newest boot is the authority.

- **A `characters` row is a snapshot, not live state.** TrinityCore writes it at specific points: the
  periodic save (`Player::Update` → `SaveToDB()`, `Player.cpp:1035`; interval `PlayerSaveInterval`,
  `worldserver.conf.dist:393`, 90000 ms, the first randomised to `[45 s, 135 s]`, `Player.cpp:18558`),
  logout (`WorldSession::LogoutPlayer(save)` →
  `SaveToDB()`, `WorldSession.cpp:660`), and `.saveall` (`cs_misc.cpp:865`, `Console::Yes`) →
  `ObjectAccessor::SaveAllPlayers()`. **Teleport is not immediate**: `Player::TeleportTo` only stores
  `m_teleport_dest` for the *next* save (`Player.cpp:1321/1453`), so a DB read after a teleport shows
  the old position. Quest/objective/item progress is queued into the character transaction (the
  ledger's own `INSERT … ON DUPLICATE KEY UPDATE` is immediate). Prefer live evidence — the bot
  logger lines (`travelling by hearthstone`, `used quest item`, `credited gameobject objective`,
  `DiagStep` distances). For persistent state, flush first (`.bots save [<botname>]` also *reads* the
  live coordinates; otherwise `tools/observe/observe live console saveall`) and read the row after
  that.

- **Never stage a character by writing the `characters` database or by GM shortcuts (items 549, 636, 662, 664).**
  An online character lives in the worldserver's memory; an `UPDATE`/`INSERT` to `characters`,
  `character_spell`, `character_aura` or `primarySpecialization` is overwritten by the next save (above),
  and written offline it bypasses what the core does to reach that state - item 664's `INSERT
  character_spell (4,204019)` for the talent spell Blessed Hammer was gone by the next read, so 80
  client casts of it did nothing and the run timed out. `.learn`/`.aura`/`.cast` of the mechanic under
  test bypass the same paths (item 662: 60x `.aura` to stage stacks, two timed-out runs). Spec and
  talents are chosen **in the client**; stacks/procs come from the normal rotation at a dummy; GM is
  only for setup outside the mechanic (teleport, spawn, revive, god mode). A world-DB row
  (`spell_script_names`, `spell_proc`) binds at startup: restart (or `.reload`) after changing it.
  Rule text: the `<engine>` block of `.claude/agents/wow_slice.md` (same in `.omp/`, `.pi/`).

- **Never let a console line reach the worldserver's stdin: `feof(stdin)` halts the whole server
  (item 431).** `CliRunnable` stops the world on `else if (feof(stdin))
  World::StopNow(SHUTDOWN_EXIT_CODE)` (`trinitycore/src/server/worldserver/CommandLine/CliRunnable.cpp:174-176`).
  Every shape that gives the attach a *cli stdin* can hit it: `printf 'saveall\n' | script -qec "docker
  attach wowmidnight-worldserver" /dev/null` turned the closed pipe into a `^D` (0x04) on the pty, and
  the older detach-keys workaround (`docker attach --detach-keys=ctrl-]` then `0x1d`) still let a
  `0x1d` reach the server as readline's character-search on a burst — halting the slice (item 355's
  `RestartCount 2 -> 3`, 2026-10-10). The working channel is the worldserver's Remote Access listener:
  `configs/worldserver.conf` now ships `Ra.Enable = 1` bound to `Ra.IP = "127.0.0.1"` (only reachable
  from inside the container) and `tools/observe/observe <target> console "<line>"` runs
  `tools/observe/ra-client.sh` through `docker exec -i <container> bash -s` — a **separate** process
  whose stdin is the piped client script, so the server's stdin is never in the path. The account is
  the existing GM account (`1#1`, level 3, `Ra.MinLevel = 3`); its password is never in the repo
  (env `WOW_RA_USER`/`WOW_RA_PASS` or the git-ignored file `tools/observe/ra-credentials` writes). The
  interactive `./stack.sh console <name>` (no line) still uses `docker attach` — keep `^D`/a closed
  pipe away from it. A fake docker + fake RA server assert `exec` (never `attach`) and the
  login/line/quit on the wire in `tools/tests/observe-console-eof.sh` (trap
  `observe-console-eof-stops-worldserver`).

- **`stack.sh db` selects no database and answers in mysql's *human* form.**  `<name> "<sql>"` runs
  mysql with no default schema and without `-N -B`, so an unqualified table name dies with `ERROR 1046
  (3D000) No database selected` — how `run-test mail-send`'s first live run never reached the server
  (`347-verify`, 2026-10-06) — and the first line of the answer is the column **header**: a caller
  parsing "the first cell" reads the column *name* back as the value (measured against the live db
  container: `name\nRayna` against `Rayna`).  `stack.sh db --batch` is the machine form (mysql
  `-N -B`), and the client-action DSL's `db`/`assert-db` both select `characters` first and use it; a
  query that wants another schema says `USE world;` itself, and the last `USE` wins.

- **A server-side `z` is not a floor, and a landing is not the pin's `z` — either one makes a row no
  player can reach (item 332, 2026-10-08).**  `GetStaticHeight(MAX_HEIGHT)` — what `.bots teleport
  <bot> <x> <y>` prints (`src/server/game/Bots/BotCommands.cpp`) — is the **topmost collidable**
  surface, so in the Silvermoon hub it hands back **roofs**: measured 94.8 at `8564.36 -4817.12` and
  124.4 at `8553.13 -4811.50`, where the walkable terrace reads `45.650917` / `45.546204`.  A client
  landing is no better by itself: a character dropped from above **drifts while falling** (0.9-2.3 yd
  at those pins), so a landing's z pasted into a pin's x,y leaves the row hovering *off an edge*.  That
  is exactly how `261304` Archmage Celindra shipped — standing at z `71.7624` over a hole, where a
  player teleported in fell 26 yd, `INTERACTTARGET` did nothing while her nameplate still drew, and
  `UnitIsVisible` read nil — and it cost a migration to repair
  (`2026_10_08_11_world_silvermoon_celindra_ground.sql`, retail x,y kept, z -> `45.650917`).  The
  workable recipe: drop a *client* character from above at the **exact** x,y and read the settled
  position from the **next** command's line in the server's own `GM.log` (the command's own line prints
  the *previous* teleport's result), then prove the row from somewhere a player can stand — the
  character standing **and** the object or NPC usable (an Inbox that opens, a gossip frame that draws).
  **Standing is not proof**: a roof holds a character as well as a plaza does, so a stand-only pass
  cannot see the roof case, and one of 35 probed rows silently lost its `.go` keystroke — count
  verdicts per row, never by batch.  Evidence: `docs/evidence/332-celindra-placement/README.md` and
  `docs/evidence/332-hub-reachability/README.md` (both in `bots`).

## SQL migration ids, streams and re-apply rules

- **`sql/updates` migration ids must be free *and* newer than the newest applied row** in that
  database (`SELECT name FROM updates ORDER BY name DESC LIMIT 1`). A non-newer id is **skipped
  silently**; if the new binary prepares a statement using its column, the worldserver
  **crash-loops** with `Could not prepare statements of the Character database` / `Unknown column …
  in 'field list'`. **This binds the ids *this fork* authors**: a file inherited from upstream (present
  at the same tree-relative path in the tree's `origin/master`) is applied by basename and is exempt
  (`check` reports it as `upstreamStale`), and **upstream's ids take priority** - when a fork migration
  collides with an upstream id, the fork's file is the one re-homed (`tools/sql-migration next`;
  2026-10-02, item 314). Found 2026-09-27: item 122's proof migration first used `2026_09_27_01`, already
  held by `2026_09_27_01_characters_no_starter_triage.sql`. Both the live stack and a slice must mount
  the tree's `sql/` it builds from (the live stack: `./trinitycore/sql:/home/circleci/project/sql:ro`;
  a slice since 2026-10-01: `${STACK_DIR}/tree/sql` - see the bullet on a slice reading its own tree,
  which is what `dev-loop.sh`'s preflight now asserts by mount *source*), or the
  updater reads the image's stale copy and skips branch migrations. **A migration name must live in exactly ONE
  mounted stream** - the tree's `sql/updates/<db>/master/` or the custom `local_sql_fixes/<db>/`, never both:
  the updater scans both, orders them by filename and **aborts the whole update on a duplicate**, which exits
  the worldserver before it can log a line (`Could not update the World database`, then a crash-loop - 2026-09-29:
  patch 0219's entrance migration written into both streams cost `RestartCount 13`). `tools/framework/framework`'s
  `promotion` op now cross-checks the two streams per database and refuses; write a slice's SQL in its own tree only. **An *edit* to
  an already-applied migration DOES re-run, and it is not a comment** (measured 2026-09-30, correcting this
  bullet's earlier claim): the updater compares the recorded hash and re-applies a file whose **content
  changed**, so adding a note to `local_sql_fixes/characters/2026_09_25_00…`/`_89`/`_90` re-ran all three at the
  next boot (`updates.timestamp` moved to that boot) and their `CREATE TABLE IF NOT EXISTS` + INSERTs brought
  `bot_rotation` (24 rows) and `bot_rotation_condition` (29 rows) back after `2026_09_30_23`'s tail had dropped
  them - the 575 *imported* rows stayed gone, which is how the revival shows. Consequences: a drop is only
  durable while nobody edits the older file that creates the table (the retirement of that pair therefore
  needed a second, new-named migration, `2026_09_30_25`), and annotating an applied migration is a **live
  edit** - put the note in the newer file, in `AGENTS.md`, or nowhere.

  **Consequence, and the rule it forces (2026-09-30).** The three annotations this session put in
  `local_sql_fixes/characters/2026_09_25_00…`/`_89`/`_90` are now the bytes the DB has recorded, so they
  will not run again - and they were **left in place deliberately**: reverting them would re-apply them,
  `CREATE TABLE IF NOT EXISTS bot_rotation`/`bot_rotation_condition` would silently resurrect both tables,
  and no recorded migration would drop them again (a drop only helps against a re-apply that comes *after*
  it; `_24`/`_25` are recorded with unchanged content and will not re-run). So: **any future edit to an
  applied migration has to ship with a NEW drop id in the same landing** - by construction, not as a
  preference. One sentence in `2026_09_29_90`'s header is consequently stale (`bot_rotation` and
  `bot_rotation_condition` were dropped by `2026_09_30_25`, not `_24`); the truth is here and in `_25`'s own
  header, and it is not worth a third migration plus a promote to correct a comment in a file nobody should
  trust for this question.

  **Where a retirement goes, now that both homes were tried.** Feature SQL the *code* depends on belongs in
  the tree's `sql/updates/` - it travels with the branch (and so with the published bundle), so a fresh
  checkout builds and runs it. Retiring a table that **only local SQL ever defined** (`bot_strategy`, `bot_rotation`,
  `bot_rotation_condition`: created by `local_sql_fixes/characters/2026_09_25_00…` + `_89`/`_90`, nothing in
  `trinitycore/sql` knows them) may live in either stream - filenames sort globally across both, and the
  updater scans both - and the tie-breaker is cost: the local stream (`sql/custom/characters`, mounted) applies
  at an ordinary boot with **no rebuild**, while a tree migration costs a branch commit (a republish)
  plus a rebuild+promote.
  This session put its two drops in the tree (`2026_09_30_24`/`_25`) *before* weighing that, and left them
  there: the rebuild was already paid, and re-homing them would have meant two more tree commits and
  another promote for a `DROP TABLE`. For the next such table, prefer the local stream.
  2026-09-29: item 221's strategy schema sat inside `2026_09_25_00_characters_bot_rotation.sql` (which
  declares itself safe to re-apply, and is) until the promotion preflight read it, and the worldserver would
  have crash-looped on `Unknown column 'strategy'`; it now lives in `2026_09_29_89_…`, which sorts after the
  applied stream and before the data file that needs it. The same night two slices wrote *new* files with ids
  older than the applied stream - `local_sql_fixes/{world,characters}/` is live surface for that
  reason (the two directories compose mounts as `sql/custom/<db>`; `auth`/`hotfixes` reach the updater only
  through the tree's `sql/updates/`), both workflow tools now refuse on an uncommitted change there, and a
  slice's SQL belongs in its own tree's `sql/updates/<db>/master/` so it travels with the branch. Run `tools/sql-migration/wow-sql-migration check` before committing: it flags duplicate names, non-newer ids, edited applied files, orphaned rows and rename collisions; `next` allocates a free, newer id (exit 3 past NN 99).
  - **A migration's *file name* must be unique across both mounted directories** - the updater throws, regardless of DB state, and the worldserver crash-loops. `UpdateFetcher::FillFileListRecursively` (`UpdateFetcher.cpp:83`) answers a name seen twice with `Duplicate filename "…" occurred. Because updates are ordered by their filenames, every name needs to be unique!` + `Could not update the World database`, and the container restarts forever. Both the tree's `sql/` (bind-mounted at `/home/circleci/project/sql` - for the live stack `./trinitycore/sql`, for a slice `${STACK_DIR}/tree/sql` since 2026-10-01) and `local_sql_fixes/` (`sql/custom/<db>`) feed the same scan, so **one migration must exist in exactly one of them**. 2026-09-29: the eight Khaz Algar entrances were committed by one writer as `trinitycore/sql/updates/world/master/2026_09_29_98_world_khaz_algar_lfg_entrances.sql` while another recovered the same bytes (md5 `0e5816481893017594095dfe5a4a30f7`) to `local_sql_fixes/world/2026_09_29_98_world_khaz_algar_lfg_entrances.sql`; the pair took the *live* stack down to a crash loop (13 restarts in the exercising slice). The tree copy is the one that applies and travels with the branch - `local_sql_fixes/{world,characters}/` is only for a fix no branch carries. A slice reads its own tree's `sql/` (since 2026-10-01) so it now sees a duplicate inside its tree - but not one in `local_sql_fixes/`, which is a shared read-only mount: check the name exists in neither directory before adding a file.

## Slice ownership, replays and worktree git

- **`tools/` and `dev-tools/` are not slice-owned, so a tooling change is never a slice job.** A slice owns `stacks/active/<slice>/`, and that tree is a worktree of the **`trinitycore/`** repo - which does not contain this repo's `tools/`. A slice writing `tools/rotation-compiler/*.py`, `dev-tools/**` or `.omp/**` is a live-surface write of the same class as writing the live `configs/`: one shared file in the root working copy, so two concurrent slices clobber each other's hunks and the emitted data ends up reflecting a compiler nobody verified. 2026-09-29: a slice brief (mine) told an agent to add rotation-ladder rows and it edited `tools/rotation-compiler/{compile_rotations,compile_classcodex}.py` in the root to do it (the latter has since retired to `docs/history/retired-rotation-compiler-2026-10-03/`), while another live agent held a hunk in the same file. The rule: a slice **reads** `tools/` (and may run the compilers), and a task that genuinely needs a change there is either done by the main session or handed back as a unified diff - and the owner of a dirty shared file is named before any record commit.
- **A slice branched before a rename re-adds the old file name at integration.** An integration replays branches in **creation order** (`--sort=creatordate`, which is `framework/work.sh integrate`'s own default - oldest branch first, not name order), so if `slice-a` renames a migration and `slice-b` was created before that rename, replaying `a` then `b` puts the *old* name back in `bots`. That matters most when the old name has a three-digit suffix: it is not only refused by `dev-loop.sh`'s preflight, it sorts *below* the applied stream, so the updater skips it **silently** and the worldserver crash-loops on whatever column the skipped file would have added. 2026-09-29: `slice-icicles` renamed `2026_09_29_110_world_frost_spell_script_bindings.sql` to `2026_09_30_00_…`, and `slice-icicles-ladder` - branched earlier - still carried the `_110_` name and would have re-added it. Fix it at the source (drop the stale file on the older branch, or make the older branch the base the renamer is rebased onto); the promote's id scan catches it, but only once it is in `bots`.
- **A slice worktree is a worktree of the `trinitycore` repo, so every git query about a slice branch runs with `-C stacks/active/<slice>/tree`.** `git cherry -v bots slice/<name>`, `git log --oneline bots..HEAD` and `git status --porcelain` all fail from the repo root (`fatal: unknown commit slice/<name>` - the branch lives in the tree's repo, not this one); the correct form is `git -C stacks/active/<slice>/tree cherry -v bots slice/<name>`. A `+` line means a commit *not* in `bots` by patch-id (unintegrated); `-` means integrated. The workflow tools already do it this way - this is the manual form, and getting it wrong reads as "nothing to integrate" or as a fatal error that looks like a typo.

## Packaging and retired path vocabulary

- **Two packaging consequences a future session must know (2026-09-30).** (a) `patch NNNN` is now a
  **frozen historical vocabulary**: the 312-patch series is retired, and every such number in this repo
  (and in the framework's own in-tree comments) resolves through `framework/patch-map.tsv`
  (columns `number`/`old_file`/`subject`/`old_sha`/`new_sha`/`note`; **0069, 0100, 0191, 0198 are
  tombstoned** `refactored away` — their commits were dropped in the net-zero trim 312 → 308, which also
  removed the 79 320 add-then-remove lines from the history). Do not renumber, rewrite or extend it:
  **new work is cited by commit subject or sha**, never a new patch number. Exactly **four** live
  references to the retired path remain in the branch tree, all in the headers of **already-applied**
  migrations (`trinitycore/sql/updates/characters/master/2026_09_24_00_characters.sql:9`,
  `2026_09_25_01_characters.sql:18`, `…_02:22`, `…_03:78`, each saying its file is "carried by the local
  C++ patch series (`local_sql_fixes/cpp/patches/`)"); they are left stale **on purpose**, because the
  updater compares an applied migration's recorded **content hash** and re-applies a file whose bytes
  changed — annotating one re-runs its `CREATE TABLE IF NOT EXISTS` + INSERTs, exactly how
  `bot_rotation` (24 rows) and `bot_rotation_condition` (29 rows) came back after `2026_09_30_23`'s tail
  had dropped them (see the migration-id trap above). **A stale comment in an applied migration is a
  live edit**; the truth for it belongs here. (b) `slice/swapgate232` and
  `slice/taunt269` were branched from the pre-trim history; they were archived and their refs deleted,
  because `tools/framework/framework integration` would otherwise have offered to replay the whole pre-trim framework onto
  `bots`. Both the archive and a **`bots-backup`** branch holding the 312-commit pre-trim history were
  then dropped (user, 2026-09-30): the recovery path is *this repo's own history*, where the retired
  series is the parent commit of the packaging landing
  (`git show <packaging-commit>^:local_sql_fixes/cpp/patches/0255-…patch`), and
  `framework/patch-map.tsv`'s `old_sha` column still names every retired commit — so the
  bundles are a convenience, not the record.
- **The C++ comments that name the pre-move grammar paths are stale *on purpose* (2026-09-30).** The
  refactor moved the grammar checker to `tools/rotation-dsl/dslcheck.py` and the declared gate table to
  `tools/rotation-dsl/dsl_vocab.py` (`GATES`), but **no C++ edit was authorized**, so the in-tree
  comments still say exactly this — `BotRotationDsl.h:36,38,47`:

  ```
  /// The grammar is `tools/voidspark-compiler/dslcheck.py` (the reference parser,
  /// which also checks every rule the compiler publishes) and the gate vocabulary
  /// is `tools/voidspark-compiler/aplmap.py` (`GATES`); this module is the one
  /// ...
  ///     all-or-nothing discipline the voidspark compiler's `refusals.md` follows,
  ```

  and `BotRotationMgr.cpp:434-435` plus `:595`:

  ```
  // `tools/voidspark-compiler/dslcheck.py`, the reference parser; gate vocabulary:
  // `tools/voidspark-compiler/aplmap.py`'s `GATES`).
  ...
  // ResolveDerivedSpellId`). The reference grammar (`tools/voidspark-compiler/dslcheck.py`) reads
  ```

  Two of those names are **retired as paths**: `dslcheck.py` moved to
  `tools/rotation-dsl/dslcheck.py`, and `aplmap.py`'s `GATES` moved to `tools/rotation-dsl/dsl_vocab.py`.
  The third is not a path at all: `refusals.md` is the report `compile_voidspark.py --dsl` writes into
  its `--out` directory (default `build/voidspark`, never the source tree), i.e. the compiler's own
  refusal list, so that sentence still describes a real artifact. Nothing reads these strings — they are
  prose comments, and the engine/grammar agreement is checked *from* the checker
  (`dslcheck.py --check-engine` reads `BotRotationMgr.cpp`), never by resolving a path at build or run
  time — so they stay until a C++ change is authorized for some other reason. The truth for them is
  here.

## Obsolete SourceDirectory mirror

- **OBSOLETE since 2026-10-01, kept for the record: the `SourceDirectory`-mirror workaround.** A slice reads its **own** tree's `sql/` now (`${STACK_DIR}/tree/sql`) and `--sql` applies it with no copy, so a slice that must exercise the *real* `UpdateFetcher` (an applied migration, an `updates` row, the loader's own reading of it) needs no mirror at all. While the mount still named the live tree the workaround was: `docker cp` into `./trinitycore/sql` failed (`mounted volume is marked read-only`) and a slice could not write `local_sql_fixes/`, so the slice set its conf's own `SourceDirectory` to a mirror it built in its writable `/logs`: `sql/updates/<db>/master` as a real directory of **symlinks** to the live tree's files (the fetcher follows directory symlinks; file symlinks into a read-only mount are fine). Verified 2026-09-29 in `slice-entrance-data`, where both cycles ran the real updater that way and recorded `updates` rows - a slice cannot otherwise prove a migration applies, only that it parses. (The one-off-container route in the *slice cannot apply its own tree's SQL* bullet above is the cheaper alternative when the point is the updater's own scan rather than a full boot: it needs no `SourceDirectory` edit, and it can hide a single directory by binding an empty one over it.)

## Framework config and RBAC

- **The framework's config keys live in `configs/bots.d/bots.conf`, and three traps guard that move
  (2026-09-30, roadmap item 303).** The keys left `worldserver.conf.dist` for a file of our own that
  `ConfigMgr` loads through its config-*directory* pass, so `docker-compose.yml` runs the worldserver
  with `--config-dir /configs/bots.d`. Each of these was paid for once:
  * **`--config-dir`, never `-cd`.** `boost::program_options` parses sticky short options, so
    `-cd /configs` becomes `-c d`; `--config` then appears twice ("option '--config' cannot be
    specified more than once") and the config file falls back to its compile-time default
    (`${CONF_DIR}/worldserver.conf`, which is not in the runtime image) - exit 1, `RestartCount 13`.
  * **The scan is recursive over the whole directory**, so the flag must name a directory that holds
    *only* our file: pointed at `/configs` it merged `bnetserver.conf` **over** the worldserver's own
    settings (`LogsDir = ""`, `Updates.EnableDatabases = 0`, `Appender.Bnet=…,/logs/Bnet.log`) and
    re-loaded `worldserver.conf` itself, in an unspecified order.
  * **A config file needs one INI section.** `LoadInitial` keeps `fullTree.begin()->second`
    (`src/common/Configuration/Config.cpp:150`) and `LoadAdditionalFile` copies that node's children, so
    a file whose first child is a *key* (no `[worldserver]` header) contributes **nothing** while still
    printing `Loaded additional config file …` - which is exactly how the first version failed, with a
    `Missing name Bot.Enabled` flood and `Bot.Enabled` silently at its C++ default of 0 (no pool).
  Consequences to keep: `stack.sh new` copies `configs/.` wholesale (so a slice gets `bots.d/`) and
  tunes the pool size in `bots.conf`; `tools/framework/framework promotion`'s vocabulary and set-keys scan read both
  `worldserver.conf` and `bots.d/bots.conf` (point it at the wrong path and every framework key reads as
  unset - it refused a promote with `missing: 120` when this note's path was still `configs/bots.conf`).
- **The framework's RBAC ids live in `src/server/game/Bots/BotRbac.h`, and "has the client got the
  permission?" is a *link* question (2026-09-30, item 303).** The 18 command ids (1000-1017) used to be
  enumerators at the tail of upstream's `rbac::RBACPermissions` - the append point any fork edits, and the
  one genuine merge collision the fork-conflict measurement found. They are now `constexpr` **values of
  that enum's own type** in the framework's header (`static_cast<RBACPermissions>(1000)`), which keeps
  every call site compiled unchanged (`ChatCommand.h` builds with `rbac::RBACPermissions`, not `uint32`)
  and makes `RBAC.h` **byte-identical to upstream** (`git diff origin/master -- …/RBAC.h` empty). Two
  facts that make the permission question answerable:
  * the grant is usually **linked**, not per-id: sec level 3's `rbac_default_permissions` row is
    `192 = Role: Sec Level Administrator` and `rbac_linked_permissions` links 192 → 1000-1017, so a GM-3
    client already holds all 18. A query for `permissionId BETWEEN 1000 AND 1017` in
    `rbac_default_permissions` returns **nothing** and reads as "denied" when it is not - expand the
    link table instead;
  * an **account-level** row in `rbac_account_permissions` overrides the link either way
    (`granted = 1` grants, `granted = 0` denies): `RBACData::CalculateNewPermissions` expands granted,
    expands denied, subtracts. That is the lever a slice uses to arm and disarm a client check.
  Verified from a client session (the console bypasses RBAC, so only a client answers it): with
  `(1,1004,granted=1)` `.bots list` answered with the bot table, with `(1,1017,granted=0)` `.bots strategy`
  vanished from the client's visible subcommand list, and flipping 1004 to `granted=0` removed `.bots
  list` again - the same-id flip that proves the account row is what the client's check reads.
  * **The "10 of 18, and it shifted" that session reported was an observation artifact, not a shortfall**
    (2026-10-02, item 313; slice `rbac313`, commit `185969adb3`, evidence
    `trinitycore/docs/evidence/rbac313/EVIDENCE.md`). With `Logger.rbac=2` on, all four account-1 logins -
    two clean world sockets, the `(1,1004,granted=1)` + `(1,1017,granted=0)` arm, and one after
    `.reload rbac` - expanded to the **same 699-id granted set containing all 18** ids 1000-1017 (and an
    empty denied expansion; the arm's revoked expansion is exactly `{1017}`), byte-identical across the
    runs. The rbac303 slice had `Logger.rbac` **off** (undefined → falls back to
    `Log::GetLoggerByType` → `Logger.root=5`, so every `RBACData::ExpandPermissions: Expanded: …` DEBUG
    line was dropped), and its client's chat frame showed only ~13 of the subcommand list's 19 lines - so
    the "10" and the per-login "shift" were two partial windows over one complete, alphabetical list.
    `SendCommandHelp` prints `ChatCommandNode::_subCommands` in `std::map` order, so a scrolled frame
    hides a **prefix** (that session's missing `create/chromietime/dungeon/gear/goal/invite`).
  * **RBAC loads per world *socket*, not per character login** (same run): `WorldSession` caches
    `_RBACData` (`WorldSession.cpp:1500`; created at `WorldSocket.cpp:852`), a character logout/login
    reuses it, and `RBACData::LoadFromDB` re-reads `rbac_account_permissions` only on a fresh socket or
    after `.reload rbac` (`World::ReloadRBAC` → `InvalidateRBACData`). A DB row edited mid-session is
    therefore not visible to that session - the "shifts between sessions" half of item 313 was this
    cache plus the changed rows between the rbac303 screenshots. Watch the cost when turning the logger
    on: `WorldSession::HasPermission` logs neither the permission id nor its **result**
    (`WorldSession.cpp:1504`), so `Logger.rbac=2` answers "what is the set" but not "which check
    decided", and it flooded ~6 000 lines in ~15 min.

## Evidence archive and reap predicates

- **The evidence archive survives `stack.sh rm --all` by a predicate, not by its name** (2026-09-30).
  `stacks/evidence-archive-20260930/` is skipped by both `orphan_stack_dirs` and the `rm --all` walk
  because it has **no top-level `.env`, `configs/` or `mysql/`** — those two predicates are the whole
  test, and the explicit skip patterns (`db-template`, `client-template`, `*-logs-[0-9]*`) do not match
  it. That matters because it is the **sole copy** of the 23 raw windows item 302 moved out of the tree
  (the 6 duplicates live in real slice archives). So keep the shape: an archive that grows a top-level
  `configs/` or a `.env` becomes reapable, and a rename to match `*-logs-[0-9]*` would make it explicit
  (it costs a tree commit + promote, so the predicate is the thing to preserve).
- **A landing may never add a TOP-LEVEL entry to the tree, and every evidence stray had**
  (2026-10-08, item 373). The tree's top level is upstream's plus exactly one fork addition, `docs/` —
  where the tree keeps its own evidence sets — and nothing else. What the item found was all of that one
  shape: a **doubly-prefixed `trinitycore/` directory inside the tree** (2026-10-03, `bd123000b4`: item
  334 batch 5's `BATCH5.md` and three PNGs, 3.7 MB of raw windows, at
  `trinitycore/trinitycore/docs/evidence/334-gossip-content/` from the repo root — a slice read this
  repo's `trinitycore/docs/evidence/...` idiom while its worktree root *was* the tree), and the older
  top-level sets `MBI-SHOTS/`, `MBI-ARTEFACTS/`, `evidence/`, `evidence-keyparens/`,
  `evidence-xfreeinput/`, `verify-evidence/` plus `.md`/`.txt` notes at the root (~500 KB, two of them
  `*.log`). `annotateTreeAdds` now refuses a replay target that ADDS an entry the tree does not own, and
  the report's `topStrays` warning (two `ls-tree`s) names the ones already committed — a stray that
  reached `bots` without the gate is history to fix, not a reason to refuse the next replay.
- **The raw-window predicate is a path COMPONENT, not a prefix** (2026-10-08, item 373). `isRawWindow`
  required the path to *start* with `docs/evidence/`, which is exactly the shape item 334's landing walked
  past while it put 3.7 MB of PNGs into the tree: the one guard written for that class did not fire. Any
  `docs/evidence/` component at any depth is a window path now; what keeps the outer repo's sets out of the
  predicate is the CALL SITE (it is fed only `git -C trinitycore diff` of a replay target's range), never a
  prefix (item 372).

## Image builds, recreate and rebuild cost

- **`docker compose up -d --force-recreate worldserver` restores the image's binaries**, silently
  reverting a dev-loop-deployed build. The image is built from the clone's **committed** `bots` branch
  (the working tree is never the source), so what recreate restores is the committed branch as of the
  last `./build-trinitycore.sh` — never a worktree's uncommitted or slice-only commits. Order that works: recreate
  (if a mount/config changed) **then** `./dev-loop.sh --force`, and confirm with the `--version` banner
  afterwards: an image build now reports the **branch** tip with no `+` (`TrinityCore rev. 5fe36f9f6ae8
  … (bots branch)`), and the `…+` suffix is what marks a dev-loop binary as live (`./stack.sh live` and
  `framework/work.sh promote --check` print the drift).
- **PCH blast radius:** `WorldSession.h` is in `gamePCH.h`, so touching it forces a near-full rebuild
  of `game` + scripts. Expected here, but makes core-header tweaks expensive.

## Client slice input and rendering

- **Client-slice input is compositor-scoped, keyboard and pointer, and the seat's capability has to be
  *held*.**  Keys go in with **`keyinject`** (built into `trinitycore/wowclient:local`:
  `zwp_virtual_keyboard_v1` with a real `evdev`/`pc105` keymap, sending **true evdev keycodes** — the
  number wine's `key2scan()` wants), and **`client-inputd`** holds the seat's keyboard capability for
  the session with one persistent `zwp_virtual_keyboard_v1`, and (item 328) the seat's **pointer**
  capability with one persistent `zwlr_virtual_pointer_v1`.  Pointer motion is an **absolute
  seat-cursor warp** through sway's own IPC (`swaymsg seat - cursor set X Y`) and the press/release
  goes into the daemon's `/state/input.fifo` (`click <x> <y> [left|middle|right]`, `move <x> <y>`,
  `button <left|middle|right> <press|release>`); wine adopts the warp to the pixel even while it holds
  a `zwp_relative_pointer_v1` — item 326's delta reading was a property of the deleted fifo
  `motion_absolute` path, not of the compositor (see the pointer trap below).  The residency is not a
  preference:
  `winewayland.drv` binds `wl_keyboard` from the seat's capability **bit** alone and destroys it for
  good when the bit clears (`wl_seat_handle_capabilities`), so a *transient* injector cannot bring
  input back — by the time its device exists, wine has already dropped the object.  `wlrctl`'s
  create-and-destroy-per-request churn is exactly that shape, and a client whose seat reads no
  capabilities while the game runs cannot be fixed by sending more input: restart it.  It must not use
  `/dev/uinput` either: uinput is **kernel-global** (Linux has no input namespace), so the `dotoold`
  device was also read by the host's KWin and its keystrokes followed the host's focus into the user's
  own terminal (2026-09-29).  The image no longer builds `dotool`, the compose override passes no
  `/dev/uinput` and no `c 10:223` rule, and `keyinject` creates no device at all — and the host's
  `/dev/input` is **gone too** (no mount, no `c 13:* rwm`, no `input` group, no `seatd`): the seat's
  device is the container's own.  `wtype` is not a substitute — its synthetic keymap renumbers keys
  positionally, so `wtype -k Up` reaches wine as scancode 0x01 (Escape).  Mechanism, option tree and
  validation recipes: `docs/client-input-isolation.md`.
  **The fifo's host-side hazards still apply to the restored path:** a root-owned `0600` node the host
  could not open and a write with no reader blocking forever are why `client.sh` opens the fifo `<>`
  (O_RDWR) and gates on the daemon, and a persistent `/state` whose stale `ready` line outlives its
  container is why `client.sh` refuses `key`/`type`/`addon dump` unless the daemon's `ready` line is
  present **and** `pgrep -x client-inputd` shows it alive — the log alone is not enough on a persistent
  `/state`, where a stale `ready` with the daemon gone looks healthy while every key silently vanishes.
  **A character is resolved to the first keycode ascending, not to the lowest level:** the evdev/`pc105`
  keymap carries the keypad's paren keys (`<KPRN>`/`<KPPR>`, evdev 179/180 — a key no real keyboard
  has) at level 0 with the same `parenleft`/`parenright` keysyms the main row holds at level 1 of
  `9`/`0`, and wine has no scancode for them, so `type 'aaa(bbb)ccc'` arrived as `aaabbbccc` with no
  error — a whole `type '/run SetLFGRoles(2)'` line lost its parentheses and became a Lua error.  A
  keysym spec also taps at the level it needs now (`tap_hit`: hold that level's modifiers, tap,
  release).
* **The pointer works again — an absolute `click` lands (item 328, 2026-10-04).**  `client-inputd` holds
  a persistent `zwlr_virtual_pointer_v1`, `docker/wlr-virtual-pointer-unstable-v1.xml` is restored, and
  the seat reports a POINTER capability.  `click <x> <y> [left|middle|right]` is an **absolute
  seat-cursor warp** (`swaymsg seat - cursor set X Y`) followed by a press/release into
  `/state/input.fifo`; `move` and `button` are the other two ops.  Wine adopts the warp to the pixel
  even while it holds a `zwp_relative_pointer_v1` (relative mode): 7/7 warps exact on slice
  `mouse-verify`, and clicking Enter World and the Dungeon Finder's Find Group both take effect
  (`CMSG_DF_JOIN`).  **The item-326 correction:** its "an absolute click could never land" was a
  property of the *deleted* fifo `motion_absolute` path — `zwlr_virtual_pointer_v1_motion_absolute`
  events reached wine as deltas — **not** of the compositor; the original investigation and its
  falsified early headline are `docs/history/xfree-click-delivery-2026-10-02.md`, whose RESOLUTION
  section is the correction.  The old `queue-shot` driver stays deleted; queueing is a plain click
  flow now that the pointer works: `key i` opens the Group Finder, then `./client.sh <slice> click
  <x> <y>` on a dungeon row and on the Find Group button (locate them first with the harness's
  `/wth queue` locator, which prints their screen rects/centres).  `client.sh key k:42 k:10` is
  **two taps**, not a chord: the
  chord form is `key shift+9` (one `keyinject` spec, `k:42+k:10`).
- **The client must render *neutrally*: WoW's `Contrast` is 50, and 60 breaks every pixel oracle
  (measured 2026-10-02, item 330; slice `bargamma`).**  The base client tree and
  `stacks/client-template/client` both carry `SET Contrast "60"`, which is a contrast expansion about
  mid-grey: a 17-point grey ramp (0,15,…,240) is `out = 1.0345*in - 4.20` at 60, so 1 → 0 and 24 → 20,
  while `Contrast 50` is the **identity at all 17 points**.  It applies to the whole composited frame,
  UI included.  It is **not** a capture fault, and the two instruments that prove so are worth reusing:
  WoW's own `Screenshot()` (its backbuffer, written before wine/wlroots ever see it) and `grim` agree on
  every bar cell byte for byte, and a `swaymsg 'output HEADLESS-1 bg #010800 solid_color'` background
  round-trips (1,8,0) pixel-exact through grim — so wine's presentation, wlroots' client-buffer import
  and grim are each exonerated in turn.  What it breaks is item 243's encoded state bar, whose version
  byte 1 arrives as 0 (`unknown bar version 0 …`, an error the decoder now annotates with this cause),
  plus any colour reasoning over a capture.  `client.sh launch` forces `wtf_set Contrast 50` on every
  launch, exactly as it forces `GxMaximize 1`, so a slice whose tree predates this is repaired by its
  next launch.  When a capture shows an *unexplained* dark-value shift, measure a known ramp before
  suspecting the capture path — the bar's saturated magic cells survive a transform and will mislead
  you.  Where the 60 comes from: an addon, not a preference —
  `client/_retail_/Interface/AddOns/EllesmereUI/EllesmereUI_PartyMode.lua` does
  `SetCVar("contrast", savedContrast + 14)` while its dim-lights mode is on and restores the saved value on
  exit, and the account's own saved variables carry `["Contrast"] = "60"` — one consistent origin.  Treat a
  raised `Contrast` as drift a *running* client can re-acquire (a slice is immune: its launch parks
  third-party addons), never as a setting to preserve.  Evidence: `docs/history/state-bar-contrast-2026-10-02.md`.

- **The client container has no `/etc/machine-id`** — the Burralis launcher reads it as its machine
  identity and exits before drawing anything, and the client image ships none (there is no systemd
  inside it; the container is recreated per slice, so it is missing every time).  One stable file
  (`stacks/client-template/machine-id`, taken from the host's own `/etc/machine-id` when it has one,
  else the kernel uuid) is seeded by `tools/stack/lib.sh:ensure_machine_id` and mounted at
  `/etc/machine-id` by every client service — shared by every stack on purpose, since a machine
  identity belongs to the host rather than to a slice (trap `client-container-machine-id`).  The
  seeder runs before **every** container create: `stack.sh new --with-client` (the first `up` of a
  fresh host, where nothing has seeded it yet) and `stack.sh up` for a client stack, plus `client.sh`'s
  `up`/`restart`/launch auto-up.  It has to, because docker turns a bind mount of a **missing** file
  into a directory and `/etc/machine-id` as a directory fails the launcher exactly like no file at all
  — so an empty directory found at that path is repaired into the file, a directory *with* content is
  refused by name, and an empty (truncated) id file is re-seeded rather than accepted.  Before this,
  three slices in item 346 paid the manual `docker exec … touch` step separately;
  `framework/tests/guards-fixes.sh` §C holds the guard.

- **A bank/auction/mail frame needs an `INTERACTTARGET` keybind first** — the slice's client account
  carries no such binding, so the step is `bind <KEY> INTERACTTARGET` plus `/reload` (best written into
  the slice's own `bindings-cache.wtf` before the launch), then a **single** key press: a modified key
  only works written as a chord (trap `client-input-chord-syntax`), which cost item 346 a whole
  deposit round before it was noticed.

- **A fresh slice's Wine prefix makes the client launcher refuse (Windows build 22000) — `launch` now
  repairs it itself.**  The reflinked prefix starts at the client template's build (19045), but the
  first `wine` start stamps wine's own default (`win11` → build 22000) into the prefix's `system.reg`,
  and the Burralis launcher then exits with `Unsupported (End of Service) Windows version: Microsoft
  Windows 11, 22000` and "Closing in 10 seconds…" — no window, no character screen, and nothing in the
  server logs, so it reads like a broken build.  `client.sh launch` now polls for exactly that line,
  kills the prefix's wineserver (a live one writes its own registry back over the file), rewrites
  `CurrentBuild` and `CurrentBuildNumber` = `26100`, `ProductName` = `Microsoft Windows 11`,
  `DisplayVersion` = `24H2` on **both** `HKLM\Software\Microsoft\Windows NT\CurrentVersion` and
  `HKLM\Software\Wow6432Node\Microsoft\Windows NT\CurrentVersion` (the `Wine Mono` and Installer-UserData
  stanzas carry `ProductName`/`DisplayVersion` too, so the rewrite is scoped to those two headers), and
  starts the launcher once more (`stamp_win_build`).  Four details are load-bearing, and **each one was
  shipped wrong before a slice caught it**: `wineserver` is **not on the container's PATH** (a bare
  `wineserver -k` runs nothing, exits 1, and reads as a successful kill under `|| true` — the proton
  tool's absolute path is the only way; slice `slice346-d3` found it), the kill must run as the
  prefix's **owner** (`docker exec` is root, and wineserver answers `wineserver: <prefix> is not owned
  by you` and exits 1 for anyone else — again indistinguishable from a healthy "no server running"
  under `|| true`; both the kill and its wait now go through the same `setpriv --reuid=<uid>` wrapper
  the launcher uses, and the output is no longer discarded, so the next failure prints its own reason;
  slice `slice346-deposit2` found it), the kill has to be **waited** for (`wineserver -w` under a
  `timeout` — a live server writes its in-memory registry back over the stamp as it exits), and the
  order is forced: this proton tool ships no `wineboot`, so a stamp applied *before* that first start
  would be overwritten by wine's own prefix update.  By hand the recipe is the same four keys with no
  wineserver running (as its owner), then relaunch — item 346's session 3 paid ~3 minutes for it with a
  script it lost with the reaped stack, and the verbatim launcher message is
  `docs/evidence/346-bank/EVIDENCE.md` §7.6.

- **`launch` returns before the login screens are drawn, and a click then is lost *silently*.**  Its
  readiness is the client's **world socket** (`client.sh`'s `wait_login` polls `:8185` on a one-second
  cadence), and the Warband list is fetched and drawn after that: a click issued the instant `launch`
  returns lands on a blank panel, the client keeps its **last-played** character, and the flow still
  *succeeds* — `run-test enters-world` exited 0 as `in world: Chana is online` (guid 1) instead of the
  Rayna row (guid 8) it had just clicked (slice `347-verify`, 2026-10-06; only a `shot` showed the blank
  list, and the same click from an idle list does select Rayna).  So bind the wait and repeat the click
  (`actions/character-pick-rayna.txt`: `sleep 3`, click, `sleep 1`, click — the second is idempotent)
  and take the verdict from the **server**, never from the screen: `assert-db "SELECT name FROM
  characters WHERE guid=8 AND online=1" == Rayna` — a highlight is invisible to everything but an eye.  Every
  login-screen step has this shape (`first-login`'s licence picker included); `enters-world` therefore
  claims only "be in the world", and `character-pick` is the character claim.

- **A client sitting at the licence picker never opens its world socket, so `launch` can only time
  out.**  The picker is drawn *before* the realm connection, so `client.sh launch`'s readiness wait (an
  ESTABLISHED socket to :8185) cannot succeed while it is up — measured 2026-10-06 on slice `glue-cap`,
  `launch --wait 45` ended `NOT logged in` with the picker on screen — and a client stopped at the realm
  dialog is the same shape while the realm is OFFLINE (`realmlist.flag = 2`).  The wait that works is on
  the **frame**: `launch --no-wait`, then `wait-screen login-glue <timeout>` — `screen-state.py` names the
  account-login screen the picker is drawn over, and `tests/first-login.test` + `actions/first-login.txt`
  are the recorded shape.  Two facts decide whether those screens are there at all: the picker draws
  when the client's battlenet **account carries more than one licence** (the template's `TEST@TEST` has
  one, so every slice cloned from it logs straight past — one `auth.account` row (`1#2`) made it draw,
  with no `Config.wtf` edit and no bnetserver restart, which falsified "the cached licence suppresses
  it"), and the **realm dialog draws only while the realm is OFFLINE** — with the worldserver up the
  client goes `login` → `charselect` and never shows it.  That is the **converse of the bullet above** (`client-launch-precedes-ui`,
  where the socket opens and the screens are drawn only afterwards): there the wait is right and the
  click is early; here the wait can never be satisfied, and the frame is the only clock.

- **A dead compositor is not a slow login, and its socket file outlives it.**  sway's `wayland-1` and
  `sway-ipc.<uid>.<pid>` live in the bind-mounted runtime dir (`/state/xdg`), so a segfaulted sway
  leaves both behind, the container stays **Up**, and every probe that asked "does the socket file
  exist" answered yes.  Measured 2026-10-06 (item 348's acceptance, slice `slice-screencap`):
  `./client.sh <slice> status` printed `compositor: 0 globals, ipc ok` for a client that could draw
  nothing, and the `launch` that followed burnt its whole 150 s wait to report only `NOT logged in`.
  The oracle is a round-trip only a *running* compositor answers — `swaymsg -t get_version` over its
  own socket (a stale socket gives `Unable to connect to …` and exit 1) plus the registry
  `wayland-info` advertises (48 globals alive, 0 dead).  `status` now prints `compositor: alive - <n>
  globals, ipc ok` or `compositor: DEAD …` with the cure, `launch` refuses a dead one in seconds
  instead of starting a launcher into a display that cannot draw (and ends the wait if the compositor
  dies mid-wait), and `up`/`restart` wait for the round-trip, so the cure — `./client.sh <slice>
  restart`, which re-runs the entrypoint with a new sway and `client-inputd` — verifies itself
  (item 349; guard `client.sh:compositor_alive`, test
  `tools/client-testing/tests/compositor-liveness.sh`).

- **Looting a world GameObject needs three aims, and only the first was ever measured (item 364).**
  Item 357's phase-3 measurement missed all three, which is why a *working* path looked broken:
  (a) **the pixel — this is the operative defect.**  It must be where the client's *own tooltip* names
  that object, which is what the mailbox locator gives you for any world object (`/wth mail scan on` +
  a sweep + `/wth mail where` + `client.sh addon dump` → `mailSamples[].tip/pixel`, capped at 64
  samples); prefer its exact sample to a grid step.  Item 357's recorded `(548,344)` is a *different*
  object (its own hover frame reads `Schnottz Supply Chopper`) and **32 right-button presses there sent
  nothing**, while the find's real pixel `(640,380)` — the sampler's
  `tip="Tol'vir Archaeology Find | Archaeology"` — looted it.  Its 5×5 grid at a 30 px step also left
  every point 18-23 px from a `size 0.5` model; (b) **the button** — use the **right** one
  (`client.sh click <x> <y> right`, evdev **273**; **272 is LEFT**, `docker/client-inputd.c:38`,
  `client.sh:507-512`).  Every recorded attempt sent `272`, so a left click at the *correct* pixel is
  **untested, not disproven** — the right button is the rule to follow because it is the one that
  looted, and because item 347 independently opened a mailbox gobject with `click 680 380 right`;
  (c) **the oracle — do not trust one opcode name.**  The session that looted counted
  **`CMSG_GAME_OBJ_REPORT_USE`** (0x3E008A) ×8 and `CMSG_GAME_OBJ_USE` (0x3E0089) ×0, but REPORT_USE is
  a *correlation*, not the loot's carrier: `HandleGameobjectReportUse` never calls `obj->Use`, and an
  archaeology find is a **locked chest** (`gameobject_template.chest.open = 1859`, the value
  `ArchaeologyMgr::LoadResearchBranchData` itself requires), so the client's interact is an open-lock
  **cast** (`Spell::EffectOpenLock` → `gameObjTarget->Use(player, true)`, `SpellEffects.cpp:1709`) and
  the loot window follows.  So grep `GAME_OBJ` (both names) plus `CAST_SPELL`/`LOOT`, never
  `CMSG_GAME_OBJ_USE` alone — item 357 counted 0 there and concluded the interaction never left the
  client — and prove a loot by the server's own state, never a pixel or an opcode name:
  `character_currency`, `character_skills`, `character_research_project`.  The trace itself needs
  **both** `Appender.Opcode=2,1,0,/logs/Opcode.log,w` **and** `Logger.network.opcode=1,Opcode` in the
  slice's own `configs/worldserver.conf` (logger *and* appender gate by level — either alone logs
  nothing), proven by any chat line (`C->S … CMSG_MESSAGECHAT`).  One click in 3-5 is silently
  swallowed, so retry ≥5 times, re-hovering before each press.  Evidence:
  `docs/evidence/364-wobj-click/EVIDENCE.md`.

- **A client container's world can only present ONCE (item 366).**  Once a client has *rendered* in a
  client container, the next Wow.exe there creates its D3D12 device and then exits ~13 s in, before its
  first present — vkd3d-proton logs `dxgi_vk_swap_chain_init: Creating swapchain` and never the
  `Got 3 swapchain images` every healthy launch logs — so `launch` reports only `NOT logged in` and the
  failure reads like a login, pixel or tooltip problem.  Nothing points at it: no crash dump, no `err:`
  line, no wine process left, an **empty** `/dev/shm`, nothing in the compositor's log, `oom_kill` 0 and
  no cgroup limit; deleting the one file that does move (`wine-<hash>-fsync`, which `wineserver -k`
  already removes, or `/tmp/.wine-1000`) does **not** cure it.  It does not heal either — the next
  launch in the same container, with no reap at all, dies the same way minutes later — and only a
  container restart clears it (all measured 2026-10-07 on slice `launch366`; the by-product of item 364,
  which lost launches to it).  So `client.sh` records a used world in the state dir
  (`client-state/client-world-used`, written by `start_launcher`, the one place a client starts) and
  `launch` restarts the container when that marker is set or when it just reaped a client; `close`
  leaves the marker set, so the next launch acts on it.  A launch that fails anyway names the swapchain
  signature and the cure instead of reading as a login problem.

- **A GM teleport out of a starting-zone leash silently reverts, and the capture you then take is the
  OLD map (item 358, 2026-10-08).**  `.go xyz 593.956 -3581.68 0.984246 1594` issued by a level-9 Human
  Death Knight still inside Acherus **did not leave map 609**: `GM.log` records it as
  `Command: go xyz 593.956 -3581.68 0.984246 1594 [Player: Chana … Map: 609 (Ebon Hold) Area: 4342
  (Acherus: The Ebon Hold) …]` and the `.gps` that followed read the same `Map: 609`, while the client
  printed *"Until you've escaped The Lich King's grasp, you cannot leave this place!"*.  Nothing about
  the result looks wrong: the command is accepted, the client renders an interior, and Acherus's own
  area text reads **`Hall of Command`** — so item 358's phase-B screenshots were filed as "the map-1594
  instance interior" and stayed misattributed for a day; what exposed it was the room text, that
  character's Death-Knight quest log (`Report To Scourge Commander Thalanor`, `The Emblazoned
  Runeblade`, `Into the Realm of Shadows`) and a second, unattached character's `.go`/`.gps` on the same
  coordinate (`Rayna` → `X: 593.956 Y: -3581.68 Z: 0.9607629 Map: 1594 (The MOTHERLOLE!!) Area: 9729
  (Platinum Sands) Zone: The MOTHERLOLE!!`).  **The oracle is the command's own `Map`, read back** — run
  `.gps` immediately after every `.go` and never take "the command was accepted" for arrival, or use a
  character that no leash holds.  A sibling hazard: `slice-stale-seeded-build` (observing another tree's
  binary).  Evidence: `docs/evidence/358-motherlode-observation/EVIDENCE.md` and the CORRECTION section
  of `docs/evidence/358-motherlode/EVIDENCE.md`.
- **A dead character cannot `type` a GM command: the client refuses `/say` while dead (item 687,
  2026-10-19).**  `./client.sh <slice> type '.revive'` opens the chat box in its default SAY mode, and a
  dead or ghost player's client never sends a SAY line, so nothing reaches the server and nothing says
  so.  The server is not the obstacle: `WorldSession::HandleChatMessage` runs `ParseCommands` before the
  per-type `IsAlive` check (`ChatHandler.cpp` :235 vs :251), so the same text on any other chat type is
  executed.  Type it on a channel the character is in: `type '/1 .revive'` (General; read the list with
  `.wth eval <name> return GetChannelList()`), or `/g`/`/p` when it has a guild/group (user, 2026-10-19).
  Item 687's probe points killed Rayna by falling through terrain the client had not loaded yet (GM.log:
  `.go xyz -3472.22 2979.37 181.623 2444` -> `Z: -2555`, then `-4191`): a revive there succeeds and she
  dies again at once, which is why the console `.revive Rayna` "worked once, then not".  Recover in this
  order: `type '/1 .go xyz X Y'` (ground snap, while still dead), then `type '/1 .revive'`.

## Bot sessions and packet noise

- **Packet noise is suppressed, not absent:** bot sessions never receive packets, so code depending on
  a client ack (the `SMSG_CONNECT_TO`/`CMSG_RESUME_COMMS` handshake) is bypassed — the login path is
  the post-handshake `HandlePlayerLogin`.

## Extraction masks and tile ids

- **Extraction mask:** use `mapextractor … -e 15` (dbc + maps + cameras + gt). `-e 13` extracts
  **cameras and gt only** and leaves `data/dbc` empty — after any manual extraction check
  `find data/dbc -type f | wc -l` (expect 1125) before restarting the server.
- **An mmap/vmap tile's name is the *server's* index, not `32 - x/533`.** Compute it the way the code does
  before concluding anything about missing tiles or extraction coverage: `coord = trunc((v - SIZE_OF_GRIDS/2)
  / SIZE_OF_GRIDS + 32 + 0.5)` (`GridDefines.h:160-177`, `CENTER_GRID_OFFSET = SIZE_OF_GRIDS/2 = 266.67`),
  then `gx = 63 - coord(x)`, `gy = 63 - coord(y)` (`TerrainMgr.cpp:857-861`). The naive form is off in every
  tile and reads as "the data is offset by a tile": on 2026-09-29 that slip produced a whole wrong theory
  ("map 34's vmaps are misplaced") before the correct formula put the instance's own spawns (x≈103-180,
  y≈40-124) and the run's failing point `(56.7, 0.6)` in `0034_31_31`, its real 82 988-byte tile. Two more
  facts that follow: `mmaps_generator <mapId>` is **byte-identical** over unchanged vmaps and prints
  `Discovering tiles... found N` **from the vmaps**, so re-running it can never add a tile; and an instance
  map whose `.tilelist` is a **zero grid** (WMO-only — 351 of 1 079 maps) is normal, not a broken extraction.
  A re-run of stages 2+3 against the current client reproduced all 28 460 vmtile names exactly.
  The two forms in circulation are the *same* map, which is worth stating so it is not re-litigated:
  `63 - int((x - 266.66667)/533.33333 + 32.5)` ≡ `floor((17066.66667 - x)/533.33333)` for `x ≥ -17066`
  (both give 31 for the Stockade's x≈103). Verified landings: map 34's spawns and the failing point
  `(56.7, 0.6)` → `0034_31_31` (82 988 B, real) · Gnomeregan → `0090_33_32` (17 332 B) · Azure Vault →
  `2515_42_30` (293 576 B) · The Rookery → `2648_26_35` (2 029 976 B).

## Bots as saved characters

- **Bots are ordinary saved characters** with their own game account (`<bnetId>#1`, `#2`, … under the
  shared `Bot.Test.Email` bnet account; `EnsureBotGameAccount` reuses an existing/empty one), so they
  survive restarts; only the in-memory sessions are recreated when `Bot.Enabled` starts.
- **A bot's route cursor is cached in memory**: `ResumeRouteCursor` reads `BotMgr::_botRoutes`, not
  `character_bot_route`, so a `DELETE` of the row alone does not reset a route - the bot resumes the old
  route and can ping-pong (item 522: hearthed back to the start map). Clear it with
  `sBotMgr->SaveBotRoute(guid, "", 0, "")`; `TryStartFastForward` (item 519) still only deletes the row.

## Log-reading guardrails and work.sh integration

- **Recursive greps, `tail -f` and `cat DBErrors.log` are blocked by `.omp/hooks/pre/noise-guard.ts`**
  (they walk `client/` 126 GB, `data/` 30 GB, ~134 archived slice log dirs). Use an explicit
  directory, `--since`/`--tail`, `./stack.sh logs`, or `tools/observe/observe`.
- **Integrating a *named* branch that is already in `bots` corrupts the tree.** `framework/work.sh integrate
  <branch>` guards a branch with `git rev-list bots..<branch>`, and a cherry-picked branch's shas are
  never ancestors of `bots` — so the guard passes, the already-applied commits are picked again, the
  first empty pick stops the sequencer and `trinitycore/` is left with `CHERRY_PICK_HEAD` (verified in
  a scratch repo, 2026-09-29; `git cherry-pick --skip` recovers). Integrate only *ready* branches:
  `tools/framework/framework integration report` classifies them, its default replays only those, and a named
  already-integrated branch is now refused by name.

## Diagnosing a slice test with a human at the keyboard

- **The client image bakes the entrypoint, and nothing detects a stale one.** `trinitycore/wowclient:local`
  ships `/usr/local/bin/client-entry.sh` (plus sway, grim, wf-recorder), so after any
  `docker/client-entry.sh` or `Dockerfile.wowclient` change every slice keeps running the *old* code
  until the image is rebuilt with `docker build -f docker/Dockerfile.wowclient -t
  trinitycore/wowclient:local docker` (the command `stack.sh` itself uses). The failure is silent and
  misleading: measured 2026-10-07, the restored `wayland` display mode restart-looped on the sway path -
  the wayland override removes the `/etc/sway/config` mount, and the baked entrypoint had no
  `CLIENT_WAYLAND` branch to skip sway - which reads as "the mode is not implemented", not "the image is
  old". `docker/client-entry.sh` is the file to watch; a guard could hash it into an image label.

- **`TC_LOG_TRACE` never emits in this release build.** `Logger.network.opcode=1` with an appender whose
  minimum severity is Trace produced **zero** `C->S:`/`S->C:` lines across a real socket handshake
  (2026-10-07), while other lines under that same logger did appear - `Player::SendInitWorldStates:
  Sending SMSG_INIT_WORLD_STATES`, the `Tried to override client handler of …` warnings - so the logger
  looks alive and TRACE's silence reads as "no traffic". Packet-level diagnosis therefore needs a
  `TC_LOG_DEBUG`/`TC_LOG_INFO` line on a logger whose delivery is *proven* in that deployment: the
  `scripts` logger with `Logger.scripts=2,Console Server` delivered the archaeology refusal line in one
  slice and the `ARCHGUI-DIAG` opcode/payload lines in another.

- **`Server.log` is truncated at every worldserver start.** `Appender.Server=2,2,0,/logs/Server.log,w`
  opens it in write mode with no size argument, so lines from a previous boot are gone (measured
  2026-10-07: a `Player: Andra` login that had been in the file vanished after the next restart, which
  read as "the human never logged in"). Read the log *before* restarting, and never restart between the
  event and the read. Also read the **file**, not the console: `Appender.Console`'s minimum severity is
  Info, so Debug-level diagnostics never reach the container's stdout.

- **A staged item can land in an equipment slot.** `character_inventory` bag 0 slots 0-18 are equipment
  slots, so a staging insert at bag 0 slot 3 puts the item in the **shirt** slot; the server refuses it
  with `EQUIP_ERR_NOT_EQUIPPABLE` (20) and mails it back, so the item a test depends on quietly never
  arrived (measured 2026-10-07: the archaeology keystone 64397). Use a backpack slot (bag 0 slot 37
  worked; `INVENTORY_SLOT_ITEM_START` is 35 in this fork, `Player.h:778`) and read the item's bag/slot
  back after staging.

## Tool authoring in .omp and stub hosts

- **A `.omp/tools/*.ts` syntax error is silent except for the missing mount.** The harness drops a
  tool that does not parse, so its `xd://` device simply is not in the list (2026-09-29: an unescaped
  `` `Bot.Dungeon.Wipe*` `` inside a template literal at `lib/framework/wow_integration.ts:371` — the stray-classification
  commit's own idiom — removed the `xd://wow_framework` `integration` device, and the only runner left is a `pi`-stub script
  that imports the module, which fails on the same parse). Smoke a tool change by *loading* it:
  `bun --input-type=module -e 'import("./.omp/tools/<tool>.ts").then(()=>console.log("loads"),e=>{console.error(e.message);process.exit(1)})'`
  (proven to fail on the broken file with `Expected ',', got 'Bot'` and to print `loads` on the fixed
  one). `node --check` is **not** that smoke: it exits 0 on the same broken file, because it parses it
  as CommonJS JS rather than TypeScript. **2026-10-01: `bun` is now on `PATH`** (it was not when this trap
  was written, "the only Bun is the harness's own eval kernel") and is the runtime for
  `framework/work.sh`'s guards. The recipe transfers — re-measured on a template literal broken the same
  way: node 24 reports `Expected a semicolon`, bun reports `2 errors building "<file>"`, both fail, and
  both print `loads` on the valid file. Only the parser's message differs, so do not pattern-match the old
  one.
- **Driving a custom tool from a stub host: raise `maxBuffer`.** A `pi`-stub built on
  `node:child_process.spawnSync` inherits Bun's **1 MiB** output cap, and the *tool* then reports a
  misleading failure: `git log --format=%s bots` is **1,048,621 B** on this repo, so
  `wow_prune_slices op=report` printed `cannot read bots (1)` in the stub while the real harness read
  the same log without complaint (verified 2026-10-01 by calling `xd://wow_prune_slices op=report`).
  The real `pi.exec` has no 1 MiB cap, so a harness-only failure is not a tool bug — pass
  `{ maxBuffer: 64 * 1024 * 1024 }` (or use `Bun.spawn`). Also: under Bun,
  `node:child_process.spawnSync` reports **`exitCode`**, not `status` (`r.status` is `null`), so a stub
  that maps `r.status` marks every successful command as failed.
- **A tool module belongs in `.omp/tools/lib/`, never directly in `.omp/tools/`.** Each `.ts` under a
  *discovery location* becomes a tool with its own catalogue entry, so splitting a tool into modules
  must happen one level down: when the four framework tools were merged into `wow_framework`
  (2026-10-01) their implementations moved to `.omp/tools/lib/framework/`, which is scanned for
  imports but not for tools (`omp://custom-tools.md`, *Discovery locations*). A module left in
  `tools/` would keep its own `xd://` device and defeat the merge — and, like any tool, would be
  auto-enabled into every unrestricted subagent session.
- **A tool device that re-lists a CLI's ops rots; read the CLI's own surface.** `wow_client` opened
  its description with a hand-written "Ops: status | up | down | …" and a free-string `op`, so the
  copy could rot with nothing failing: at `bf9aab8` it named **15** ops while `client.sh` dispatched
  **18** — item 328's `click`/`move`/`button` were in no place the model reads — and the
  client-action DSL's ops reached the script without ever reaching the description. `client.sh` now
  holds its list once (`CLIENT_OPS`, `op|args|summary`) and publishes it as JSON
  (`./client.sh --ops`, with the DSL's vocabulary/actions/tests/spots attached); the device reads
  *that* at load — walking up to four ancestors for the script, because a factory runs with its own
  session's cwd and a slice agent's is `stacks/active/<name>/tree` (four levels down, no
  `client.sh` in it) — and degrades to a plain-string `op` instead of inventing a list when the
  script cannot answer. Enforced by `tools/client-testing/tests/selftest.sh` (every row is
  `op|args|summary`, and the table and the dispatch arms are the same set in both directions) and
  `.omp/tools/tests/wow_client_surface.ts` (the device is built from the real `--ops` output).

## Bot travel router and TC map lookups

- **`DB2Manager::GetUiMapPosition` with a real `areaId` returns the continent, not the zone.** An
  assignment whose `AreaID` is 0 keeps `AreaPriority = -1` and outranks one whose `AreaID` matches
  (`DB2Stores.cpp` comparator :3183, status :3276-3291). UiMapAssignment has Dragon Isles 1978 at
  AreaID 0 and Thaldraszus 2025 at AreaID 13647, so `bot->GetAreaId()` resolved every Thaldraszus bot
  to 1978. The lookup does not fail, so a "nearest node if it fails" fallback never runs. BotRouter's start node
  then failed CanLink's UiMap/region checks: every shadow plan was `found=false` in 15-23 us, against
  744's p50 of 8071 us (item 746 run 1). Pass `areaId 0`, as `TaxiPathGraph.cpp:68` does.
