# Operations — build, run, verify, GM console

The on-demand home for detail the compact contract ([`AGENTS.md`](../AGENTS.md)) links to.

---

## Build / run / verify

```bash
cd "$(git rev-parse --show-toplevel)"

# --- status / drift -------------------------------------------------------
tools/status/status  # the whole status set in one call (compose ps, work.sh status/check, the
                     # live --version, stack.sh list/live, compiler status) — the human's /wstatus
# framework/bots.bundle is the distribution export (thin, origin/master..bots; a build never reads it):
# `framework/work.sh publish` regenerates it from the branch, `framework/work.sh status` reports its drift

# --- build / deploy -------------------------------------------------------
./build-trinitycore.sh              # rebuild the local image (PCH change => effectively full build)
# Re-standing live on a new image is the promotion's job (the merge queue, below): it recreates the
# worldserver, waits for its ready marker, then recreates bnetserver (`--no-deps`), which reads
# auth.build_info only at startup. A hand `docker compose up -d --force-recreate` is a human-only live operation.
./dev-loop.sh --stack <slice>       # a slice's C++ cycle: build, deploy, restart (live changes through the queue)
./dev-loop.sh --stack <slice> --watch   # ... and again on every source change
tools/build/compiler status         # the host's one compile service: its jobs, each tree's last build. It starts
                                    # and ends by itself (docs/build-tooling.md)
tools/build/compiler log <slice>    # the whole output of the tree's last build

# --- logs (bounded reads only; streaming a log is refused by the noise hook) ---
tools/observe/observe live logs --grep 'RE'                    # the server's own story (Server.log)
tools/observe/observe live logs --log Bots.log --since-boot --grep 'RE'
                                                               # bot detail: Logger.bots' own rotating file,
                                                               # this boot's lines across its rotated copies
tools/observe/observe live logs --log Bots.log --since-boot --match count --grep 'RE'
tools/observe/observe live logs --log DBErrors.log --since-boot --match count --grep 'RE'
                                                               # world-data warnings (never cat the file)
tools/observe/observe live wait --grep 'RE' --from now         # block until a line appears
tools/observe/observe live logs --what bnetserver --grep 'RE'  # a container's last --window lines
# A start or `.reload config` renames each file log to `<name>.log.<stamp>` and opens a new one, and a
# file appender also rotates at its size cap (10 MB for Bots/DBErrors); `--since-boot` spans the copies.
# A promote prunes duplicates as its last step (content-based dedupe + the 20 newest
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
tools/observe/observe live pool    # why N bots are online: the slots
     # (min(Bot.AutoLogin.Max, enabled auto roster rows), by guid), the
     # slots stopped bots hold (bot_stopped by kind + reason: offline until
     # `.bots resume`; the next boot of a different build clears them),
     # the bots outside the slots (beyond Max, staged) and one line per
     # stopped bot. `observe snapshot` and `./stack.sh live`
     # (tools/status/status) print the same lines under the bot count.
tools/observe/observe live db 'SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid ORDER BY r.guid'
tools/observe/observe live db 'SELECT c.name, r.guide_key, r.step, r.goal FROM characters c JOIN character_bot_route r ON r.guid = c.guid'
tools/observe/observe live db 'SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1'
tools/observe/observe live console "chromietime list"
# Parking a bot is a LIVE WRITE (the user's approval first; in a slice it is free):
#   UPDATE character_bot_roster SET enabled = 0 WHERE guid = <guid>;   -- logged out; = 1 brings it back

# --- data -----------------------------------------------------------------
python3 tools/tests/rotation-dsl-tree.py            # the framework tree's DSL: engine vocabulary + migrations vs the source
tools/sql-migration/wow-sql-migration check         # the fork's SQL files vs the live ledger (subject|owner|restamp|ledger too)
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
`<checkout of the AzerothCore stack>`): **1119** bnetserver auth, **8181** LoginREST, **8185**
worldserver, **8086** worldserver aux/metric, **3307** MySQL (3306 inside the compose network).
AzerothCore keeps 3724/8085/3306/7878/8081/8082. Test account `test@test` / `test`, game acct `1#1`,
GM level 3. Live config: `configs/bots.d/bots.conf` (the framework's `Bot.*` keys;
`configs/worldserver.conf` for upstream's) — `tools/bot-config/wow-bot-config show <Key>`.

**Root steps** (a systemd unit, an `/etc` edit): a model session cannot run them - `! sudo` in Claude Code
cannot prompt for the password and `sudo -n` fails. Prepare and check the files as the user,
hand over one copy-pasteable `sudo` line for the user to run in a separate terminal, then verify the result
yourself (`systemctl is-enabled|is-active`, `journalctl -u`).

## Headless Claude billing

Claude runs bill one of two refilling budgets: the plan's weekly limit and the Anthropic API key's monthly credit
(`tools/usage/usage pace`; 1.0 is even use over the cycle). `billing_choice` picks the budget further behind its
pace, never the API above `api_pace_ceiling` or with $5 or less left, and spends down whichever budget is under pace
close to its reset (`tools/usage/README.md`); the config's `billing` map pins one tool to `api` or `plan`.
`WOW_CLAUDE_BILLING=auto` is the default of research, the bot-watch diagnosis and the queue drainer's judge, and takes
`billing_choice`; `api` or `plan` pins it. API-billed runs go through the `claude-api` wrapper with a `--max-budget-usd` cap: 1 per judge
call, 2 per diagnosis, 3 per research run; each one's `total_cost_usd` is appended to
`$RUNTIME_ROOT/usage/api-ledger.jsonl` (`usage ledger show --cycle`). The credit, its refill day, a first cycle that
does not follow it, and the slice bands are in `$RUNTIME_ROOT/usage/api-credit.json`. A plan-billed judge is deferred
while the plan's weekly pace is above 1.3. bot-watch also keeps its local-day API cap (`--daily-api-usd`,
`spend.json`); its fix session bills the plan unless `--fix-billing api`. The queue daemon inherits the environment of
the session that starts it. Interactive sessions and their Agent-tool subagents bill what the session started on:
`tools/usage/usage session [ARGS]` starts `claude-api` or a plan `claude` from the `sessions` billing, and a
`claude-api` session's status line appends its cost to the ledger.

The wrapper is per-user setup outside the repo: `~/.local/bin/claude-api` reads the key from
`~/.config/anthropic/api-key` (mode 600; `CLAUDE_API_KEY_FILE` names another file), refuses to run without one, and
runs `claude` with `ANTHROPIC_API_KEY` set and its own config dir `~/.claude-api`, which trusts the workspace
separately (`projects["<repo>"].hasTrustDialogAccepted` in its `.claude.json`). `claude-api auth status` shows
`"authMethod": "api_key"`.

## Landing through the queue

Every landing - `tools/framework/framework integration|promotion` (the named surface; `--item N` moves the
items through the roadmap's transit) and its guard backend `framework/work.sh integrate|promote`,
`tools/isolate/isolate remove`, `tools/framework/framework land`, the drainer - takes one flock,
`$RUNTIME_ROOT/locks/landing.lock` (helper `tools/lib/landing_lock.py`; the holder's pid/what/since sit in
`landing.lock.holder`). A manual landing blocks, printing `waiting for the landing lock (held by pid P: <what>)`;
`--no-wait` exits 3. Approved heads go through `roadmap queue add N`, run by the session that reviewed the item once the user answered
`Approve…` (the PreToolUse hook refuses it otherwise; a held, stopped, clean slice stack is replayed as is - no reap first) (nothing is
enqueued automatically); `queue add` is a client of the one queue daemon
(`tools/queue/drain serve`: an abstract unix socket; `add` starts it detached when none listens, it runs the
gate - branch, tip, a slice head's integration guards - synchronously, lands batches until nothing is
queued and exits 120 s later; its output is `$RUNTIME_ROOT/queue/daemon.log`, `drain status` says whether it is up).
One batch: integrate every queued head in order (a conflict fails only that head), ONE build + promote for the
batch (a build failure bisects the batch), `:local` tagged `:prev` first and retagged + `bots` reset to the recorded
SHA when the live watch fails (the log names the migrations that stay applied); a batch that added a schema
migration is held instead (no retag, `$RUNTIME_ROOT/queue/HOLD` refuses slice heads until `drain release`), then the plan of each auto-vplan head
is run and `roadmap verify N --auto|--fail` recorded (mechanical match first, else one headless judge: quota-gated on the plan, capped on the API key - *Headless Claude billing* above).
The live watch fails on a crash, a restart or a server that does not get ready, and lasts 10 s once it is ready; a log
line that matches no allowlist pattern is a note on the landed items. A slice head refused because the
`bot_boss_event_cast` SQL is stale has it regenerated and committed on `bots`. A head with a companion conf branch fails
before the build while main has uncommitted changes.
The promotion guards run beside the image build; a refusal puts `bots` and `:local` back and never touches live.
`tools/queue/drain phases` prints the seconds per phase of the newest landings (`$RUNTIME_ROOT/queue/phases.jsonl`).
After a landing the queue starts `tools/tidy/tidy after` detached on the landed diff: one run at a time, output in
`$RUNTIME_ROOT/queue/tidy.log`. A new clang-tidy finding opens a priority 2 roadmap item and the landing stays.
Tooling heads are merged into main and removed with `isolate remove`, no promote. `tools/queue/drain
install|status|release|run [--dry-run]|selftest`; `roadmap queue status|log N|wait N|drop N` to look, wait for the outcome, or withdraw.

## Static analysis (clang-tidy)

`tools/tidy/tidy gate --base A --tip B` analyzes the translation units a diff touches at B: every changed `.cpp`, and one
including `.cpp` for a changed header no changed `.cpp` includes (capped with the cap reported). A TU's findings at A come
from the nearest cached revision at or before A; only a TU with a finding that result lacks is analyzed at A.
`WOW_TIDY_POOL` gives a run its own lock, worktrees and build directories (the queue's is `queue`). The checks are
`tools/tidy/clang-tidy.yaml` (the analyzer's null-dereference, C++ and malloc checkers and the crash-relevant `bugprone`
ones). A finding at B that A lacks fails; findings are matched by file, check, enclosing function and normalized
message, so a moved line is not new. Upstream TrinityCore code counts like `src/server/game/Bots/` code. clang-tidy-19
runs in `trinitycore/circle-ci:debian-13-builder-tidy` (`docker/Dockerfile.tidy`: the builder image plus clang-tidy-19,
built on first use) against a worktree and a build directory per revision under `$RUNTIME_ROOT/tidy/`, configured with
`tools/build/cmake-common.sh`'s argv, `compile_commands.json` on and the precompiled headers parsed as text (the `-include-pch` flag dropped, the `-include` of the PCH header kept); results are cached per
revision. A TU past `--tu-timeout` is reported as `timeout`, one that does not compile as `error`; neither is a finding.
`tidy needs --base A --tip B` says whether a diff has C++ under `src/`; `tidy baseline [--rev R]` analyzes the whole
tree into `$RUNTIME_ROOT/tidy/baseline-<sha>.{json,txt}`. An accepted finding is a reasoned line in
`tools/tidy/suppressions.txt` (its `fp:` fingerprint or a substring of `file|check|function|message`). The queue runs
`tidy after` through `WOW_QUEUE_TIDY_CMD`; `tools/tests/tidy.sh` is its offline test.

## Source identity and image builds

The release authority is the clone's committed `refs/heads/bots`: an image is built from that revision,
never the working tree, and image == live == branch tip (`worldserver --version`, no `+`). The resolver,
its refusals, the bundle's role, the cache model and the smoke/negative recipes are in
[`docs/build-tooling.md`](build-tooling.md). `./check.sh` runs every guard's tests (`--fast` is the
pre-commit tier; `tools/tests/README.md` lists the suites).
