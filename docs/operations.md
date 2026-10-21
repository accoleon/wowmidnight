# Operations — build, run, verify, GM console

The on-demand home for detail the compact contract ([`AGENTS.md`](../AGENTS.md)) links to.

---

## Build / run / verify

```bash
cd /home/accoleon/wowmidnight

# --- status / drift -------------------------------------------------------
tools/status/status  # the whole status set in one call (compose ps, work.sh status/check, the
                     # live --version, stack.sh list/live, dev-loop --status) — the human's /wstatus
# framework/bots.bundle is the distribution export (thin, origin/master..bots; a build never reads it):
# `framework/work.sh publish` regenerates it from the branch, `framework/work.sh status` reports its drift

# --- build / deploy -------------------------------------------------------
./build-trinitycore.sh              # rebuild the local image (PCH change => effectively full build)
# Re-standing live on a new image is the promotion's job (the merge queue, below); a hand
# `docker compose up -d --force-recreate worldserver bnetserver` is a human-only live operation.
./dev-loop.sh --status              # builder container + artifact state
./dev-loop.sh                       # C++ cycle: incremental build, artifact deploy, restart
./dev-loop.sh --watch               # ... and again on every source change
./dev-loop.sh --reset               # drop the builder container + its volumes (docs/build-tooling.md)

# --- logs (bounded reads only; streaming a log is refused by the noise hook) ---
tools/observe/observe live logs --grep 'RE'                    # the server's own story (Server.log)
tools/observe/observe live logs --log Bots.log --since-boot --grep 'RE'
                                                               # bot detail: Logger.bots' own rotating file,
                                                               # this boot's lines across its rotated copies
tools/observe/observe live logs --log Bots.log --since-boot --match count --grep 'rest ended:'
tools/observe/observe live logs --log DBErrors.log --since-boot --match count --grep 'RE'
                                                               # world-data warnings (never cat the file)
tools/observe/observe live wait --grep 'RE' --from now         # block until a line appears
tools/observe/observe live logs --what bnetserver --grep 'RE'  # a container's last --window lines
# A start or `.reload config` renames each file log to `<name>.log.<stamp>` and opens a new one, and a
# file appender also rotates at its size cap (10 MB for Bots/DBErrors); `--since-boot` spans the copies.
# `framework/work.sh promote` prunes duplicates as its last step (content-based dedupe + the 20 newest
# per log); by hand:
tools/log-retention/prune-logs.sh --dry-run                     # what would go
tools/log-retention/prune-logs.sh                               # dedupe + keep the 20 newest per log
# `tools/log-retention/log-retention run|install|status`: gzips rotated copies older than 1 day, deletes
# those older than 5 days, then the oldest until the rotated total is <= 10 GiB; an active `<name>.log`
# is never touched. An hourly systemd user timer runs it (`install` once; `status` = timer + last summary).
# Opcode trace, opt-in and per slice: the framework's ServerScript logs every client-session
# packet (bot sessions send none) as `<UTC ts.ms> C->S|S->C [NAME 0xHEX (dec)] size=N account=A char=C|-`
# to the logger `network.opcode.trace`. The shipped conf has no Logger line for it (falls to root =
# Error, so it costs one ShouldLog check); the switch adds an appender to the slice's own conf copy and
# applies it with `reload config` (no restart):
./stack.sh opcode-trace slice-foo on                           # off / status; slices only, live refused
tools/observe/observe slice-foo opcodes --char Name --opcode 'CHAT_ADDON|QUEST' --since-boot
                                                               # --account N --dir c2s|s2c --match count --cursor F
# Live is traced only by hand (configs/*.conf is live-surface: the user's approval): add
#   Appender.Opcode=2,1,0,/logs/Opcode.log,a,10485760
#   Logger.network.opcode.trace=1,Opcode
# to configs/worldserver.conf, `reload config`, and remove both when done. The stock upstream
# `network.opcode` TRACE lines (no size, IP before auth) stay off. Full packet captures are a separate
# opt-in: `PacketLogFile = ""` (configs/worldserver.conf) names a binary .pkt under LogsDir when set
# (read with WowPacketParser; read at startup, so a restart is needed - never leave it on).

# --- worldserver console (the channel: *GM / console* below) ---------------
tools/observe/observe live console ".server info"
tools/observe/observe <slice> console ".bots list"
./stack.sh console <slice>                                     # interactive attach (no line)

# --- DB (read-only; --database defaults to characters) ---------------------
tools/observe/observe live db --database auth 'SELECT id, username, bnet_account_id FROM account'
tools/observe/observe live db 'SELECT guid, account, name, race, class, level, online, createMode FROM characters'

# --- bot state ------------------------------------------------------------
tools/observe/observe live db 'SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid ORDER BY r.guid'
tools/observe/observe live db 'SELECT c.name, r.guide_key, r.step, r.goal FROM characters c JOIN character_bot_route r ON r.guid = c.guid'
tools/observe/observe live db 'SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1'
tools/observe/observe live console "chromietime list"
# Parking a bot is a LIVE WRITE (the user's approval first; in a slice it is free):
#   UPDATE character_bot_roster SET enabled = 0 WHERE guid = <guid>;   -- logged out; = 1 brings it back

# --- data -----------------------------------------------------------------
python3 tools/rotation-dsl/compile_dsl.py --check   # the DSL tree vs the rendered rows
tools/sql-migration/wow-sql-migration check         # migration ids/names/drift vs the live ledger (next|ledger too)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage

# --- quest-defect ledger (work list of quests the server cannot run for a bot) ---
tools/observe/observe live db 'SELECT reason, COUNT(*) defects, SUM(occurrences) hits FROM bot_problematic_quests
     WHERE fixed = 0 GROUP BY reason'
tools/observe/observe live db 'SELECT quest_id, reason, race, class, occurrences, last_seen, fixed
     FROM bot_problematic_quests ORDER BY fixed, occurrences DESC, last_seen DESC'
tools/observe/observe live logs --grep 'Quest defect|Known quest defect'
```

A wrong Chromie Time id is rejected at load (`has non existing UiChromieTimeExpansionInfo id in
value1`) — count it in `DBErrors.log` when a world-data row does nothing.

---

## GM / console

The command list is upstream (`TrinityCore/tc-wiki`); who may call one is the `Console::Yes|No`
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
  `else if (feof(stdin)) World::StopNow(...)`, so `docker attach`'s stdin (which IS the server's) can
  never be closed and a piped `script` that ends is fatal - `script` turns the closed pipe into a ^D
  (0x04) on the pty. One-shot lines therefore do NOT use attach:
  `tools/observe/observe <target> console "<line>"` runs `tools/observe/ra-client.sh` through
  `docker exec -i <container> bash -s` (a separate process) and speaks the worldserver's Remote
  Access listener (`Ra.Enable = 1`, `Ra.IP = "127.0.0.1"` - reachable only inside the container,
  `Ra.Port = 3443`, `Ra.MinLevel = 3`). The account is the GM account `1#1`; its password is never in
  the repo: `tools/observe/ra-credentials set --user '1#1'` writes the git-ignored file (prompts, no
  echo), or export `WOW_RA_USER`/`WOW_RA_PASS`. Only the interactive `./stack.sh console <name>` (no
  line) attaches - keep `^D` and a closed pipe away from it.

**One-line health verdict**: `tools/observe/observe <live|slice> health [--since ISO] [--json]`
prints e.g. `health live: ok | restarts 0 | crashes 0 | ready | warn/error 0 un-allowlisted | rev 1a2b3c4 == bots tip`;
the exit status is the verdict (0 healthy, 1 unhealthy, 2 cannot run). A **crash** is a systemd-coredump
entry whose cgroup is *this* container's `docker-<id>.scope` (signal, time, and the kernel fault address
of the same TID - segfault or general-protection), so a slice's crash or the host's sway never counts
against live. Restarts are classified: a core = crash, `RestartCount > 0` without one =
unplanned exit (both fail); a moved `StartedAt` with neither is an operator restart (`docker restart`),
printed as `restarted <time> (operator ...)` and still healthy. Crashes are counted since the container's
Created (the id survives restarts, a promote recreates it) or `--since`; readiness and un-allowlisted
WARN/ERROR (`framework/promote-log-allowlist.txt`) cover the current boot; the running revision is checked
against `refs/heads/bots` (slice: the tree's HEAD). It is the same code as the post-promote watch (`framework/lib/live-health.mjs`), and
`framework promotion watch` / `promote` print the same line at the end.

## Ports and accounts (static)

Ports (chosen to coexist with the AzerothCore stack at
`/home/accoleon/WoWWrath/azerothcore-wotlk`): **1119** bnetserver auth, **8181** LoginREST, **8185**
worldserver, **8086** worldserver aux/metric, **3307** MySQL (3306 inside the compose network).
AzerothCore keeps 3724/8085/3306/7878/8081/8082. Test account `test@test` / `test`, game acct `1#1`,
GM level 3. Live config: `configs/bots.d/bots.conf` (the framework's `Bot.*` keys;
`configs/worldserver.conf` for upstream's) — `tools/bot-config/wow-bot-config show <Key>`.

**Root steps** (a systemd unit, an `/etc` edit): a model session cannot run them - `! sudo` in Claude Code
cannot prompt for the password and `sudo -n` fails. Prepare and check the files as the user,
hand over one copy-pasteable `sudo` line for the user to run in a separate terminal, then verify the result
yourself (`systemctl is-enabled|is-active`, `journalctl -u`).


## Landing through the queue

Every landing - `framework/work integrate|promote`, `tools/isolate/isolate remove`, the drainer - takes one flock,
`$RUNTIME_ROOT/locks/landing.lock` (helper `tools/lib/landing_lock.py`; the holder's pid/what/since sit in
`landing.lock.holder`). A manual landing blocks, printing `waiting for the landing lock (held by pid P: <what>)`;
`--no-wait` exits 3. Approved heads go through `roadmap queue add N`, run by the session that reviewed the item once the user answered
`Approve…` (the PreToolUse hook refuses it otherwise; a held, stopped, clean slice stack is replayed as is - no reap first) (nothing is
enqueued automatically; an item still at `ready-for-review` is refused); `queue add` is a client of the one queue daemon
(`tools/queue/drain serve`: an abstract unix socket; `add` starts it detached when none listens, it runs the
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

### The build surface

`./build-trinitycore.sh` takes `-r`/`--rev <sha>` (must be on `refs/heads/bots`),
`--json` and `--force-run` (re-execute the builder step against the existing cache mounts).
`--print-plan` resolves and prints the identity and the build arguments and **writes nothing**;
`--no-framework` is the vanilla upstream revision. `./update-trinitycore.sh` is not gated on the
bundle (it reports `bots` drift; `--rebase-bots` rebases it). `./dev-loop.sh --stack <name>` resolves
`stacks/active/<name>/`, and `--status` prints `mode : development worktree build` plus
`config : <configure-argv sha>`. Image tags are `:local` + `:<source-short-sha>`.

**The build is persistent and incremental**, not a fresh tree per build: staged sources, objects and the
CMake cache survive between builds, and packaging stays per build.

**Oracles.** The runtime image carries `/etc/wowmidnight-build-identity`, which names what it was built
from, and `worldserver --version` prints `<sha> … (bots branch)` with **no `+`** (the tree is clean by
construction).

**One home for the build detail.** The JSON identity keys, the cache ids and the invalidation rules, the
flag-by-flag surface, and the non-live smoke / negative-case / isolated-build recipes live in
[`docs/build-tooling.md`](build-tooling.md) — read it there rather than here, so the implementation
detail cannot drift between documents.

**Helpers** (root tooling, no per-slice runtime): `tools/build/release-source.sh` (host resolver — the
authority and the refusals), `tools/build/select-source.sh` (builder-side selection + dirty policy),
`tools/build/stage-source.sh` (timestamp-preserving staging), `tools/build/release-build.sh` (persistent
build guard + install + identity), `tools/build/cmake-common.sh` (the shared configure),
`tools/build/tests/selftest.sh` (git only) and `tools/stack/readiness.sh` (the one
"wait until a container logs its startup marker" gate, used by `stack.sh`, `dev-loop.sh` and
`framework/work.sh`, with its own `tools/stack/tests/selftest.sh` against a fake `docker`, including
the `grep -q` + SIGPIPE trap that made a healthy container read as "not ready").
`tools/stack/tests/rm-guard.sh` (also against a fake `docker`) holds the other stack
guard: `stack.sh rm` refuses a worktree with uncommitted work, `--force` discards it, and the
`--stale` sweep keeps such a stack rather than destroying it (trap `commit-before-reap`).
All of them are run by one entry point, `./check.sh` (`--fast` is the tier with no docker and no
runtime trees that the installed pre-commit hook runs; `tools/tests/README.md` lists the suites).
`docs/traps-index.md` is the generated trap -> guard -> test map.

**Prerequisites:** `trinitycore/` **with its git objects** — the committed branch is the source and
`cmake/genrev.cmake` stamps the revision from `.git`; `.dockerignore` is an allowlist of **two** trees,
`trinitycore/**` (sources *and* `.git`) and `tools/build/**`. `bun` is required only by the **gated**
`framework/work.sh` commands (`check` / `publish` / `integrate` / `promote`) — a bare build does not
need it.

**Outcomes worth stating without the recipe:** a `--rev` naming a commit that is **not** on the branch is
refused (a slice branch can never be packaged); a first image build reports `build-action=first-build`, and
re-running the builder step with `--force-run` reports `incremental` (a plain rerun is a layer-cache hit,
not a warm rebuild - see [`docs/build-tooling.md`](build-tooling.md)); and `docker compose build` reaches the
same revision as `./build-trinitycore.sh`. The commands themselves — non-live smoke, the negative case,
the isolated build, the two oracles — are in [`docs/build-tooling.md`](build-tooling.md).
