# Operations — build, run, verify, GM console

Extracted verbatim from the pre-compaction [`AGENTS.md`](../AGENTS.md) on 2026-09-30 (lines 227-292 of [`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md)), as the on-demand
home for detail the compact contract links to. The edits are the publishing path, which moved the same
day (`local_sql_fixes/cpp/` -> `framework/`), and (2026-10-03) the status/drift block, which now points
at `tools/status/status`; everything else — every date, measurement and trap — is the original text.
Exact pre-move bytes:
[`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md).

---

## Build / run / verify

```bash
cd /home/accoleon/wowmidnight

# --- status / drift -------------------------------------------------------
tools/status/status  # the whole status set in one call (compose ps, work.sh status/check, the
                        # live --version, stack.sh list/live, dev-loop --status) — the human's /wstatus
# the shipped artifact is framework/bots.bundle (thin, origin/master..bots, ~5.1 MB);
# `framework/work.sh publish` regenerates it from the branch, and `framework/work.sh status` reports the bundle drift

# --- build / deploy -------------------------------------------------------
./build-trinitycore.sh              # rebuild the local image (PCH change => effectively full build)
docker compose up -d --force-recreate worldserver bnetserver   # pick up image + Bot.Enabled=1
./dev-loop.sh --status              # builder container + artifact state
./dev-loop.sh                       # 24 s C++ cycle: incremental build, artifact deploy, restart
./dev-loop.sh --watch               # ... and again on every source change
./dev-loop.sh --reset               # drop the builder container + its volumes (docs/build-tooling.md)

# --- logs -----------------------------------------------------------------
docker logs -f wowmidnight-worldserver 2>&1 | grep -i bot     # bounded windows only (see noise-guard)
tail -f logs/worldserver/Server.log                            # the server's own story
tail -f logs/worldserver/Bots.log | grep -i bot                # bot detail (Logger.bots' own rotating file;
                                                               # it wrote into Server.log until 2026-10-01)
tools/observe/observe live logs --log Bots.log --since-boot --match count --grep 'rest ended:'
                                                               # this boot's count across Bots.log's rotated
                                                               # copies (item 665; also check/wait --log)
tail -f logs/worldserver/DBErrors.log                          # world-data warnings (10 MB per file; never cat it)
# The "capped 10 MB" in older notes means PER FILE, not in total: that appender rotates at
# 10 MB, so `logs/worldserver/` had 603 rotations / 6.0 GB on 2026-10-01
# (~500 MB/day), of which only 5 were distinct. `framework/work.sh promote` prunes as its last
# step since 2026-10-01 (content-based dedupe + the 20 newest per log); this is for a dry run, a
# slice's own logs, or a hand-run:
tools/log-retention/prune-logs.sh --dry-run                     # what would go
tools/log-retention/prune-logs.sh                               # dedupe + keep the 20 newest per log
# Rotated worldserver logs (`<name>.log.<stamp>`, item 596): `tools/log-retention/log-retention run` gzips
# copies older than 1 day, deletes those older than 5 days, then deletes the oldest until the rotated
# total is <= 10 GiB; an active `<name>.log` is never touched. The session sweep and an hourly systemd
# user timer run it (`log-retention install` once; `log-retention status` = timer state + last summary).
# Opcode trace (item 562), opt-in and per slice: the framework's ServerScript logs every client-session
# packet (bot sessions send none) as `<UTC ts.ms> C->S|S->C [NAME 0xHEX (dec)] size=N account=A char=C|-`
# to the logger `network.opcode.trace`. The shipped conf has no Logger line for it (falls to root =
# Error, so it costs one ShouldLog check); the switch adds an appender to the slice's own conf copy and
# applies it with `reload config` (no restart):
./stack.sh opcode-trace slice-foo on                           # off / status; slices only, live refused
tools/observe/observe slice-foo opcodes --char Name --opcode 'CHAT_ADDON|QUEST' --since-boot
                                                               # --account N --dir c2s|s2c --match count --cursor F
# Live is traced only by hand (configs/*.conf is live-surface for tooling): add
#   Appender.Opcode=2,1,0,/logs/Opcode.log,a,10485760
#   Logger.network.opcode.trace=1,Opcode
# to configs/worldserver.conf, `reload config`, and remove both when done. The stock upstream
# `network.opcode` TRACE lines (no size, IP before auth) stay off. Full packet captures are a separate
# opt-in: `PacketLogFile = ""` (configs/worldserver.conf) names a binary .pkt under LogsDir when set
# (read with WowPacketParser; read at startup, so a restart is needed - never leave it on).
tail -f logs/bnetserver/Bnet.log
tail -f logs/extraction.log                                # the extractor's own log
# worldserver console. One-shot lines go through the Remote Access listener (item 431):
# `observe` runs tools/observe/ra-client.sh with `docker exec -i` - a separate process whose own
# stdin is the client script - so the worldserver's console stdin is never touched. `configs/
# worldserver.conf` ships Ra.Enable = 1 on Ra.IP = "127.0.0.1" (reachable only inside the container).
# One-time credentials: the password of the GM account 1#1 (level 3, the account docs name) is never
# in the repo; put it in the git-ignored file with `tools/observe/ra-credentials set --user '1#1'`
# (prompts, no echo) or export WOW_RA_USER/WOW_RA_PASS.
tools/observe/observe live console ".server info"
tools/observe/observe <slice> console ".bots list"
# The interactive attach (no line) is the ONLY remaining user of docker attach; its stdin IS the
# server's, so never close it / never pipe a `script` that ends (a closed pipe sends ^D (0x04) ->
# feof(stdin) -> the server stops; CliRunnable.cpp:174-176).
./stack.sh console <slice>

# --- DB -------------------------------------------------------------------
docker exec wowmidnight-db mysql -uroot -ptrinitycore -e "SELECT id, username, bnet_account_id FROM auth.account;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT guid, account, name, race, class, level, online, createMode FROM characters;"
docker exec -it wowmidnight-db mysql -uroot -ptrinitycore auth     # DB shell

# --- bot state ------------------------------------------------------------
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid ORDER BY r.guid;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 0 WHERE guid = 14;"   # park: logged out; = 1 brings it back
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT c.name, r.guide_key, r.step, r.goal FROM characters c JOIN character_bot_route r ON r.guid = c.guid;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1;"   # Chromie Time
tools/observe/observe live console "chromietime list"

# --- data -----------------------------------------------------------------
python3 tools/rotation-dsl/compile_dsl.py --check   # the DSL tree vs the rendered rows (item 267)
tools/sql-migration/wow-sql-migration check                       # migration ids/names/drift vs the live ledger (next|ledger too)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage

# --- quest-defect ledger (work list of quests the server cannot run for a bot) ---
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits FROM bot_problematic_quests
     WHERE fixed = 0 GROUP BY reason;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, reason, race, class, occurrences, last_seen, fixed
     FROM bot_problematic_quests ORDER BY fixed, occurrences DESC, last_seen DESC;"
grep -E "Quest defect|Known quest defect" logs/worldserver/Server.log   # Appender.Server is the debug one
```

A wrong Chromie Time id is rejected at load (`has non existing UiChromieTimeExpansionInfo id in
value1`) — check `logs/worldserver/DBErrors.log` when a world-data row does nothing.


---

Extracted verbatim from the pre-compaction [`AGENTS.md`](../AGENTS.md) on 2026-09-30 (lines 712-731 of [`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md)), as the on-demand
home for detail the compact contract links to. The only edit is the publishing path, which
moved the same day (`local_sql_fixes/cpp/` -> `framework/`); everything else — every date,
measurement and trap — is the original text. Exact pre-move bytes:
[`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md).

---

## GM / console

The command list is upstream (local copy [`docs/history/gm-commands-vendored-upstream.md`](history/gm-commands-vendored-upstream.md),
fetched 2026-09-24 from `TrinityCore/tc-wiki` @ `9bc42dab`); who may call one is the `Console::Yes|No`
flag in `src/server/scripts/Commands/*.cpp` plus the caller's RBAC permission. Verification here runs
without a game client, so every console-capable check is cheaper than logging the Burralis client in.
`.bots login|logout|create|list|goal|rotation` are console-capable, `.bots invite` is not (it needs an
invoking player in a group); a GM command can never act *as* a bot — use the synthetic-packet path
(`BotMgr`/`BotQuestMgr`), since bots never receive packets. Commands needing a selected target, a
live client session or self (`.gm on`, `.tele` on self, target-based `.character` subcommands) cannot
be driven from the console; the `.character <name> …` forms that name their target can. Two syntax
traps:

- **`.lookup item <text>` looks up by *name*, not id** (a partial, even multi-word, name matches:
  `.lookup item Chasm Ooze` → `58204 - Chasm Ooze`). Handed an id it answers `No items found`, which
  reads exactly like "the item does not exist"; the id form is **`.lookup item id <id>`**. This is the
  cheap oracle for "does the server know this item".
- **Never let a console line reach the worldserver's stdin**: `CliRunnable` stops the server on
  `else if (feof(stdin)) World::StopNow(...)` (`CliRunnable.cpp:174-176`), so `docker attach`'s stdin
  (which IS the server's) can never be closed and a piped `script` that ends is fatal - `script`
  turns the closed pipe into a ^D (0x04) on the pty. One-shot lines therefore do NOT use attach:
  `tools/observe/observe <target> console "<line>"` runs tools/observe/ra-client.sh through
  `docker exec -i <container> bash -s` (a separate process) and speaks the worldserver's Remote
  Access listener (`Ra.Enable = 1`, `Ra.IP = "127.0.0.1"`, `Ra.Port = 3443`, item 431); credentials
  come from `WOW_RA_USER`/`WOW_RA_PASS` or the git-ignored file `tools/observe/ra-credentials`
  writes. Only the interactive `./stack.sh console <name>` (no line) still attaches - keep `^D` and
  a closed pipe away from it.

**One-line health verdict** (item 542): `tools/observe/observe <live|slice> health [--since ISO] [--json]`
prints e.g. `health live: ok | restarts 0 | crashes 0 | ready | warn/error 0 un-allowlisted | rev 1a2b3c4 == bots tip`;
the exit status is the verdict (0 healthy, 1 unhealthy, 2 cannot run). A **crash** is a systemd-coredump
entry whose cgroup is *this* container's `docker-<id>.scope` (signal, time, and the kernel fault address
of the same TID - segfault or general-protection), so a slice's crash or the host's sway never counts
against live (item 658). Restarts are classified: a core = crash, `RestartCount > 0` without one =
unplanned exit (both fail); a moved `StartedAt` with neither is an operator restart (`docker restart`),
printed as `restarted <time> (operator ...)` and still healthy. Crashes are counted since the container's
Created (the id survives restarts, a promote recreates it) or `--since`; readiness and un-allowlisted
WARN/ERROR (`framework/promote-log-allowlist.txt`) cover the current boot; the running revision is checked
against `refs/heads/bots` (slice: the tree's HEAD). It is the same code as the post-promote watch (`framework/lib/live-health.mjs`), and
`framework promotion watch` / `promote` print the same line at the end.

## Ports and accounts (static)

Ports (remapped 2026-09-21 to coexist with the AzerothCore stack at
`/home/accoleon/WoWWrath/azerothcore-wotlk`): **1119** bnetserver auth, **8181** LoginREST, **8185**
worldserver, **8086** worldserver aux/metric, **3307** MySQL (3306 inside the compose network).
AzerothCore keeps 3724/8085/3306/7878/8081/8082. Test account `test@test` / `test`, game acct `1#1`,
GM level 3. Live config: `configs/bots.d/bots.conf` (the framework's `Bot.*` keys;
`configs/worldserver.conf` for upstream's) — key lists in the `wow-bot-config` skill, and the dated
snapshot of everything above in [`docs/history/agents-state-2026-09-30.md`](history/agents-state-2026-09-30.md).

**Root steps** (a systemd unit, an `/etc` edit): a model session cannot run them - `! sudo` in Claude Code
cannot prompt for the password and `sudo -n` fails (user 2026-10-16). Prepare and check the files as the user,
hand over one copy-pasteable `sudo` line for the user to run in a separate terminal, then verify the result
yourself (`systemctl is-enabled|is-active`, `journalctl -u`).


## Landing through the queue (item 720)

Every landing - `framework/work integrate|promote`, `tools/isolate/isolate remove`, the drainer - takes one flock,
`$RUNTIME_ROOT/locks/landing.lock` (helper `tools/lib/landing_lock.py`; the holder's pid/what/since sit in
`landing.lock.holder`). A manual landing blocks, printing `waiting for the landing lock (held by pid P: <what>)`;
`--no-wait` exits 3. Approved heads go through `roadmap queue add N`, run by the session that reviewed the item once the user answered
`Approve…` (item 664: the PreToolUse hook refuses it otherwise; a held, stopped, clean slice stack is replayed as is - no reap first) (nothing is
enqueued automatically; an item still at `ready-for-review` is refused); `queue add` is a client of the one queue daemon
(`tools/queue/drain serve`, item 736: an abstract unix socket; `add` starts it detached when none listens, it runs the
gate - review, acceptance, tip, a slice head's integration guards - synchronously, lands batches until nothing is
queued and exits 120 s later; its output is `$RUNTIME_ROOT/queue/daemon.log`, `drain status` says whether it is up).
One batch: integrate every queued head in order (a conflict fails only that head), ONE build + promote for the
batch (a build failure bisects the batch), `:local` tagged `:prev` first and retagged + `bots` reset to the recorded
SHA when the live watch fails (the log names the migrations that stay applied), then the plan of each auto-vplan head
is run and `roadmap verify N --auto|--fail` recorded (mechanical match first, else one quota-gated headless judge).
Tooling heads are merged into main and removed with `isolate remove`, no promote. `tools/queue/drain
install|status|run [--dry-run]|selftest`; `roadmap queue status|log N|wait N|drop N` to look, wait for the outcome, or withdraw.

## Source identity and image builds

**The release authority is the clone's committed `refs/heads/bots`.** The image is built from that
committed revision — never from the working tree — and in framework mode a dirty worktree (modified
tracked files) is refused on the host **and** in the builder, so `docker compose build` behaves exactly
like `./build-trinitycore.sh`. A linked worktree is refused too (slice work goes through
`./dev-loop.sh`), and `--rev <sha>` must name a commit that is on the branch, so a slice branch can never
be packaged.

**`framework/bots.bundle` is a distribution/recovery export only.** A bare build never reads it, no
`publish` is required to build an already-committed revision, and a lagging bundle is *reported*
(`bundle_sync: behind`) rather than refused; `framework/work.sh check` remains the export preflight for
`publish` / `integrate` / `promote`. Vanilla mode (`--no-framework`, or the upstream revision through
`--rev`) takes `origin/master` whatever the checkout is on.

`framework/work.sh status|check` reports the branch/bundle/upstream state, and the live stack must report
the same commit (`docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version`) —
image == live == branch tip, or the drift is fixed before anything is measured.

### The build surface (2026-09-30)

`./build-trinitycore.sh` keeps its flags and gains `-r`/`--rev <sha>` (must be on `refs/heads/bots`),
`--json` and `--force-run` (re-execute the builder step against the existing cache mounts).
`--print-plan` resolves and prints the identity and the build arguments and **writes nothing**;
`--no-framework` is the vanilla upstream revision. `./update-trinitycore.sh` keeps its flags and is **no
longer gated on the bundle** (it reports `bots` drift; `--rebase-bots` rebases it). `./dev-loop.sh` keeps
its flags; `--stack <name>` resolves `stacks/active/<name>/`, and `--status` prints
`mode : development worktree build` plus `config : <configure-argv sha>`. Image tags stay `:local` +
`:<source-short-sha>`; compose service names and the worldserver `--config-dir` command are unchanged.

**The build is persistent and incremental**, not a fresh tree per build: staged sources, objects and the
CMake cache survive between builds, and packaging stays per build.

**Oracles.** The runtime image carries `/etc/wowmidnight-build-identity`, which names what it was built
from, and `worldserver --version` prints `<sha> … (bots branch)` with **no `+`** (the tree is clean by
construction).

**One home for the build detail.** The JSON identity keys, the cache ids and the invalidation rules, the
flag-by-flag surface, and the non-live smoke / negative-case / isolated-build recipes (BuildRelease's
runs) live in [`docs/build-tooling.md`](build-tooling.md) — read it there rather than here, so the
implementation detail cannot drift between documents.

**Helpers** (root tooling, no per-slice runtime): `tools/build/release-source.sh` (host resolver — the
authority and the refusals), `tools/build/select-source.sh` (builder-side selection + dirty policy),
`tools/build/stage-source.sh` (timestamp-preserving staging), `tools/build/release-build.sh` (persistent
build guard + install + identity), `tools/build/cmake-common.sh` (the shared configure),
`tools/build/tests/selftest.sh` (59 assertions, git only) and `tools/stack/readiness.sh` (the one
"wait until a container logs its startup marker" gate, used by `stack.sh`, `dev-loop.sh` and
`framework/work.sh`, with its own `tools/stack/tests/selftest.sh` — 5 assertions against a fake
`docker`, including the `grep -q` + SIGPIPE trap that made a healthy container read as "not ready").
`tools/stack/tests/rm-guard.sh` (6 assertions, also against a fake `docker`) holds the other stack
guard: `stack.sh rm` refuses a worktree with uncommitted work, `--force` discards it, and the
`--stale` sweep keeps such a stack rather than destroying it (docs/traps.md, *a slice must commit
before it reaps*).
All of them are run by one entry point, `./check.sh` (`--fast` is the tier with no docker and no
runtime trees, ~6.5 s in parallel, that the installed pre-commit hook runs; `tools/tests/README.md` lists the suites). `docs/traps-index.md` is the
generated trap -> guard -> test map.

**Prerequisites:** `trinitycore/` **with its git objects** — the committed branch is the source and
`cmake/genrev.cmake` stamps the revision from `.git`; `.dockerignore` is an allowlist of **two** trees,
`trinitycore/**` (sources *and* `.git`, ~1.2 GB — the context is ~5.4 GB in total, because
`trinitycore/sql` contributes ~4.2 GB and the compiler reads none of it) and `tools/build/**`. `bun`
(2026-10-01 — it was `node`) is required only
by the **gated** `framework/work.sh` commands (`check` / `publish` / `integrate` / `promote`) — a bare
build does not need it.

**Outcomes worth stating without the recipe:** a `--rev` naming a commit that is **not** on the branch is
refused (a slice branch can never be packaged); a first image build reports `build-action=first-build`, and
re-running the builder step with `--force-run` reports `incremental` (a plain rerun is a layer-cache hit,
not a warm rebuild - see [`docs/build-tooling.md`](build-tooling.md)); and `docker compose build` reaches the
same revision as `./build-trinitycore.sh`. The commands themselves — non-live smoke, the negative case,
the isolated build, the two oracles — are in [`docs/build-tooling.md`](build-tooling.md).
