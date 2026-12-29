#!/usr/bin/env bun
/**
 * guards.mjs - the ONE implementation of this repository's framework workflow safeguards.
 *
 * Every consumer of the publishing workflow goes through this module, so a check cannot exist in one
 * entry point and be missing from another:
 *
 *   * `framework/work.sh` (the direct CLI) - `check`, and the gates in front of `integrate`/`publish`/
 *     `promote`;
 *   * the `.omp` agent tool `wow_framework` (its `integration`/`promotion` ops) - thin adapters that run this module
 *     and render its verdict;
 *   * a human/agent on the command line: `bun framework/lib/guards.mjs <op>`.
 *
 * It imports nothing from omp and nothing outside the Node standard library, so it runs anywhere the
 * host `bun` does (2026-10-01: the runtime was node; bun implements the same `node:` builtins this
 * module uses - child_process/fs/url - and is now the only runtime required. Plus python3: the
 * migration classes are delegated to
 * `tools/sql-migration/wow-sql-migration`, which it spawns). It NEVER mutates repository or stack
 * state: it reads, decides, and reports. The
 * mutating commands stay in `framework/work.sh`, which re-runs the gates immediately before it writes
 * (the mutable-condition rule: a tree, a slice or a live surface can change between a report and an act).
 *
 * The ops - each mirrors a question the workflow has already paid for the hard way:
 *
 *   check        [--ref REF] [--of bundle|branch] [--rebase] [--json] [--diagnostics]
 *     Is the shipped `framework/bots.bundle` usable AND based on REF (default origin/master)?
 *     Two cheap questions: integrity (`git bundle verify` + `list-heads`) and ancestry
 *     (`git merge-base --is-ancestor REF <bundle tip>`). Ancestry passing means a rebase of the bundle's
 *     branch onto REF is a no-op - the branch already contains REF - so no throwaway worktree is built
 *     for the common case. When ancestry fails the branch is behind or diverged, which is a refusal (the
 *     image would otherwise be built from an old base with upstream's new commits missing - a thin bundle
 *     carries the base it was exported against, so a rebase-only check reports OK while that happens).
 *     `--rebase` adds the distinct, expensive check: replay the bundle's branch onto REF in a throwaway
 *     worktree to report whether the rebase would be clean. That is the "upstream genuinely moved" answer,
 *     and it is only worth its cost when ancestry has already failed.
 *
 *   integration  [--check] [--targets] [--branches a,b] [--json] [--diagnostics]
 *     Which `slice/*` branches may be replayed onto `bots`, and is it safe to do it now?
 *     Refuses (all of them are failures this repo has had):
 *       * a slice still working - its branch is checked out in a worktree under `stacks/active/<slice>/tree`,
 *         and a dirty worktree means a commit that is not final;
 *       * an active slice - its stack is running (`./stack.sh list`) even when the worktree is clean;
 *       * an already-integrated branch - `git cherry -v bots <branch>` shows nothing ahead, so replaying
 *         it would re-apply commits already in `bots`, stop on the first empty pick and leave
 *         `trinitycore/` mid-cherry-pick (CHERRY_PICK_HEAD);
 *       * a STALE base - `git cherry -v bots <branch>` marks some commits `+` (the slice's own work) and
 *         others `-` (already in `bots` by patch-id), which means the branch was cut before a rebase of
 *         `bots` and its base is no longer an ancestor. `work.sh integrate` replays
 *         `git rev-list bots..<branch>`, so it would re-apply that whole old lineage (measured 2026-10-02:
 *         322 commits for a 1-commit slice, dying on the framework's own first commit). Rebase it onto
 *         `bots` first - `stale` is a blocker when the branch is named, and a warning otherwise (every
 *         slice branch goes stale on an upstream rebase, and a routinely-true refusal gets worked around);
 *       * a leaked live-surface write in the *outer* repo - `configs/*.conf` is bind-mounted into the
 *         live worldserver (2026-09-29: a slice agent wrote `Bot.Dungeon.Wipe*` into the live conf and a
 *         `git add -A` records commit swept it in), `docker-compose.yml` defines that stack, and
 *         `local_sql_fixes/{world,characters}/` is mounted as `sql/custom/<db>` which the DBUpdater reads;
 *       * a dirty `trinitycore/` tree (what the merge and the build read);
 *       * a cherry-pick stopped on the tree (a conflict, or an empty pick) - `git status` can be clean
 *         while `CHERRY_PICK_HEAD` is set, so the replay would stack on the stopped one;
 *     Everything else (a new tool file, a doc edit, a scratch file, the bundle `publish` just rewrote) is
 *     WARNED, never refused: a working session always has those, and a refusal on a routinely-true
 *     condition is a refusal that gets worked around.
 *     `--targets` prints the branches it would replay, one per line: the READY ones by default (never
 *     "every slice/*" - that is the trap `work.sh integrate` used to walk into), or the `--branches` it
 *     is given after checking each. `--check` exits non-zero when blocked.
 *
 *   promotion    [--check] [--json] [--diagnostics]
  health --target live|<slice> [--since ISO] [--json]   one-shot verdict line: restarts, crashes (this container's cores), ready, un-allowlisted WARN/ERROR, rev vs tip (exit 1 = unhealthy)
  promotion-watch [--watch-sec 10] [--ready-timeout 240] [--json]   readiness, then restart/crash watch of the live worldserver; un-allowlisted log lines are listed (read-only)
 *     Is it safe to rebuild the image from the branch tree and re-stand the LIVE stack? How far `bots` is behind
 *     upstream is reported and never refused, here and in `integration`: taking upstream in is `selfupdate`'s work.
 *     Refuses (each is a failure that already happened):
 *       * a dirty `trinitycore/` tree (the image would be built from something that is not a commit);
 *       * a cherry-pick stopped on the tree - the same state, and `git status` can be clean while it is;
 *       * the migration classes, delegated to `tools/sql-migration/wow-sql-migration check --json` (the
 *         ONE implementation of these rules, also what an agent or a slice runs standalone): a file that
 *         would run after a later-named applied file and overwrite its rows (the updater applies any name
 *         it has not seen, whatever its date, and re-applies a changed file alone); a filename
 *         that exists in two scanned streams aborts the whole update (`Duplicate filename`, 2026-09-29's
 *         patch 0219); an edited applied file is re-applied at boot; orphaned rows and rename collisions
 *         are reported. The tool scans `sql/updates/<db>/**`, `local_sql_fixes/<db>/**` (mounted as
 *         `sql/custom/<db>`) and the archived dirs under `sql/old/`;
 *       * a missing-live-conf-key - `configs/worldserver.conf` is bind-mounted into the live worldserver
 *         and `ConfigMgr::GetValueDefault` WARNs on *every* read of an unset key (`Death.DungeonReviveAtEntrance`
 *         came from the framework but is a `Death.*` key, so a `Bot.*` sweep could not see it). The
 *         vocabulary is the branch's own `worldserver.conf.dist` plus our `configs/bots.d/bots.conf`; the
 *         scan prints the lines to add and never edits the conf;
 *       * the `./trinitycore/sql` mount missing from `docker-compose.yml` - the updater would read the
 *         image's stale copy and skip the branch's migrations;
 *       * a live-surface stray write in the outer repo (same classes as `integration`);
 *     and reports the drift triple (branch tip / image banner / live banner), the live ports, the bots
 *     online, the RestartCount of both live containers (a climbing count is a crash-loop, and a promotion
 *     must not add to it) and the running slice stacks (which keep their own binaries and are not touched).
 *     Reports are CONCISE by default (one block per class); `--diagnostics` prints the full scan -
 *     every stray line, every missing key with its default and read site, every migration finding
 *     (order conflicts, duplicate names, changed applied files, orphaned rows, archived-changed counts),
 *     and the commands that produced them.
 *
 *   prune        [--idle-hours N] [--json]
 *     Which `slice/*` branches are delivered and may be deleted, which are in flight, and which
 *     registered stacks are down. A branch is PRUNABLE when it is not checked out in a worktree, no
 *     stack the registry calls running owns it, and every commit `git cherry -v bots <branch>` marks
 *     `+` has its subject in `bots`' own log (the integration rewrites shas, so subject containment,
 *     not patch-id equality, is the signal - exactly what `wow_prune_slices` documents). A branch the
 *     merge queue still has to land is kept; one whose tip it landed is deleted; an idle un-landed one gets
 *     the verdict `hold`; a `slice/*` ref written less than an hour ago is kept unless its tip was
 *     squashed or landed. READ-ONLY:
 *     the delete stays in that tool, which re-runs this snapshot from `guards prune --json`
 *     immediately before it deletes. `./stack.sh list` whose STATE column is not where it was is
 *     treated as an unreadable registry and EVERY branch is kept (failing closed instead of deleting a
 *     branch whose stack is still up).
 *
 * Exit codes: 0 = ok, 1 = blocked (only the strict forms - `--check`/`--targets`; a plain report always
 * exits 0 and states its verdict), 2 = usage error, 3 = environment error (no checkout).
 *
 * EVERY run - every op, `--quiet` included - also announces itself on stderr:
 * `guards: <op> verdict=<ok|blocked> blockers=<n>`. That line is not diagnostics: `framework/work.sh`
 * asserts it before it trusts any verdict, so a module that loaded but never executed fails a gate closed
 * instead of producing the empty, exit-0 output of an honest "nothing to do".
 *
 * Usage:
 *   bun framework/lib/guards.mjs check [--ref origin/master] [--rebase]
 *   bun framework/lib/guards.mjs integration --targets
 *   bun framework/lib/guards.mjs integration --check
 *   bun framework/lib/guards.mjs promotion --check
 *   bun framework/lib/guards.mjs promotion --json --diagnostics
 */

import { spawn, spawnSync } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, resolve } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath, pathToFileURL } from "node:url";
import { COMMENT_RULE, addedCommentHits } from "./code-comment-markers.mjs";
import { DEFAULT_WATCH_SEC, healthCheck, INSPECT_FORMAT, parseInspect, READY_MARKER, renderRestartBlock, renderWatch, restartCause, watchLive } from "./live-health.mjs";

const DEFAULTS = {
  upstream: "origin/master",
  branch: "bots",
  tree: "trinitycore",
  localSqlFixes: "local_sql_fixes",
  bundle: "framework/bots.bundle",
  workSh: "framework/work.sh",
  stackSh: "./stack.sh",
  plansh: "./build-trinitycore.sh",
  composeFile: "docker-compose.yml",
  liveConf: "configs/worldserver.conf",
  botsConf: "configs/bots.d/bots.conf",
  logAllowlist: "framework/promote-log-allowlist.txt",
  distConf: "trinitycore/src/server/worldserver/worldserver.conf.dist",
  sqlMigration: "tools/sql-migration/wow-sql-migration",
  roadmap: "tools/roadmap/roadmap",
  roadmapMaster: "roadmap/items.sqlite",
  python: "python3",
  wowdb2Gen: "dev-tools/wowdb2/gen_tables.py",
  wowdb2Headers: "src/server/game/DataStores",
  wowdb2Data: "data/dbc/enUS",
  bossEventCheck: "tools/boss-event-compiler/check_ref.py",
  live: { world: "wowmidnight-worldserver", bnet: "wowmidnight-bnetserver", db: "wowmidnight-db" },
  dbUser: ["-uroot", "-ptrinitycore"],
  image: "trinitycore/trinitycore:local",
  expectedPorts: ["1119", "8181", "8185", "8086"],
  slicePrefix: "slice/",
  // A branch whose work an item deliberately left OUT of `bots` - item 236's closed LFG patch on
  // 2026-10-08 sat in `ready` for a day, so an unqualified `integrate` would have re-landed it - is
  // renamed from `slice/*` into `hold/*`. The classifier still LISTS it (a hidden branch is how thirteen
  // un-replayable ones accumulated), but keeps it out of the ready set, out of `resolveTargets`' default
  // and out of `prune`'s reach; only an explicit `--branches hold/<name>` replays it.
  holdPrefix: "hold/",
  // The tree's top level IS upstream's plus this. `docs/` is the fork's own: `docs/evidence/` is where
  // the TREE keeps its evidence sets, so `docs` is in `bots`' top level and absent from `origin/master`'s.
  // Every stray item 373 found was a landing that added a top-level entry the tree does not own (a
  // doubled `trinitycore/` prefix, `MBI-SHOTS/`, `MBI-ARTEFACTS/`, `evidence/`, `evidence-keyparens/`,
  // `evidence-xfreeinput/`, `verify-evidence/`, a dozen `*.txt`/`*.md` at the root) - `annotateTreeAdds`
  // refuses the next one and `topLevelStrays` reports the committed ones.
  treeExtraTop: ["docs"],
  // An un-landed `slice/*` branch nobody owns whose tip is older than this is moved to `hold/*`.
  idleHours: 24,
  maxSubjects: 12,
  maxPruneListed: 12,
  maxMissingKeys: 40,
};

/// One stray-write class is the live stack's own inputs; the other is everything a working session has.
const LIVE_SURFACE = (path) =>
  /^configs\/.*\.conf$/.test(path) ||
  path === DEFAULTS.composeFile ||
  path.startsWith("trinitycore/") ||
  // Only the two DB directories docker-compose bind-mounts as `sql/custom/<db>` are live surface - NOT
  // the whole prefix: `framework/` holds the bundle every `publish` rewrites, and both tools deliberately
  // keep that a warned-but-not-blocking class.
  /^local_sql_fixes\/(world|characters)\//.test(path);

/// `./stack.sh list`'s STATE column (its header row and its trailing `template:` line are not rows).
export const STACK_STATES = new Set([
  "running",
  "exited",
  "created",
  "paused",
  "restarting",
  "removing",
  "dead",
  "stopped",
]);

function quote(arg) {
  return /^[A-Za-z0-9_@%+=:,./-]+$/.test(arg) ? arg : `'${arg.replace(/'/g, `'\\''`)}'`;
}

/** A command runner rooted at `root`; every command it runs is recorded once, for `--diagnostics`. */
/** Append a command that took a second or more to `$WOW_GUARDS_SLOW_LOG`, when set (the merge queue records it). */
function noteSlow(command, ms) {
  const log = process.env.WOW_GUARDS_SLOW_LOG;
  if (!log || ms < 1000) return;
  try { appendFileSync(log, `${(ms / 1000).toFixed(1)}\t${command.slice(0, 160)}\n`); } catch { /* a measurement only */ }
}

export function makeRunner(root, cfg = DEFAULTS) {
  const commands = [];
  const seen = new Set();
  function run(file, args, opts = {}) {
    const printable = [file, ...args].map(quote).join(" ");
    if (!seen.has(printable)) {
      seen.add(printable);
      commands.push(printable);
    }
    const began = performance.now();
    const r = spawnSync(file, args, {
      cwd: opts.cwd ?? root,
      encoding: "utf8",
      maxBuffer: 256 * 1024 * 1024,
      input: opts.input,
      env: opts.env ? { ...process.env, ...opts.env } : undefined,
    });
    noteSlow(printable, performance.now() - began);
    return {
      code: r.status ?? 127,
      out: (r.stdout ?? "").replace(/\n+$/, ""),
      err: (r.stderr ?? "").trim(),
    };
  }
  const git = (args, opts) => run("git", args, opts);
  const gitc = (args, opts) => run("git", ["-C", cfg.tree, ...args], opts);
  // The async twin of `run`, with the same recording and the same `{code, out, err}` shape - the cherry
  // fan-out needs the calls to OVERLAP, and `spawnSync` cannot. stdout is buffered with a hard cap
  // instead of `maxBuffer`: an over-large output must come back as a readable error, not as the
  // `status: null` that `run` converts to a 127 the caller cannot tell from a real failure.
  function runAsync(file, args, opts = {}) {
    const printable = [file, ...args].map(quote).join(" ");
    if (!seen.has(printable)) {
      seen.add(printable);
      commands.push(printable);
    }
    const limit = opts.maxBuffer ?? 256 * 1024 * 1024;
    return new Promise((resolve) => {
      const child = spawn(file, args, { cwd: opts.cwd ?? root });
      let out = "";
      let err = "";
      let over = false;
      child.stdout.setEncoding("utf8");
      child.stderr.setEncoding("utf8");
      child.stdout.on("data", (d) => {
        out += d;
        if (out.length > limit) {
          over = true;
          child.kill();
        }
      });
      child.stderr.on("data", (d) => {
        err += d;
      });
      child.on("error", (e) => resolve({ code: 127, out: "", err: String(e?.message ?? e) }));
      child.on("close", (code) =>
        resolve(
          over
            ? { code: 127, out: "", err: `output exceeded ${limit} bytes` }
            : { code: code ?? 127, out: out.replace(/\n+$/, ""), err: err.trim() },
        ),
      );
    });
  }
  const gitAsync = (args, opts) => runAsync("git", args, opts);
  const gitcAsync = (args, opts) => runAsync("git", ["-C", cfg.tree, ...args], opts);
  return { root, cfg, run, runAsync, git, gitAsync, gitc, gitcAsync, commands };
}

/** The content of each file, or its absence, for a memo key. */
const fileKeys = (paths) =>
  paths.map((p) => {
    try { return createHash("sha256").update(readFileSync(p)).digest("hex"); } catch { return "absent"; }
  });

/**
 * A check whose verdict is a function of committed content runs once per content: `compute()` is skipped when a run
 * with the same `key` passed before. `key` lists the git object ids and file hashes the check reads; this file's own
 * hash is part of it. Only a result `keep` accepts is stored (a refusal is always computed again), in
 * `<git-common-dir>/wow-guard-memo/<name>.json`, the last MEMO_KEEP keys. An empty part (an id git could not name)
 * means no memo. `WOW_GUARDS_MEMO=0` computes always.
 */
const MEMO_KEEP = 8;
export function memoized(runner, name, key, keep, compute) {
  const dir = runner.gitc(["rev-parse", "--path-format=absolute", "--git-common-dir"]);
  if (process.env.WOW_GUARDS_MEMO === "0" || dir.code !== 0 || !dir.out || key.some((k) => !k)) return compute();
  const id = createHash("sha256").update([...fileKeys([fileURLToPath(import.meta.url)]), ...key].join("\n")).digest("hex");
  const file = `${dir.out.trim()}/wow-guard-memo/${name}.json`;
  let rows = [];
  try { rows = JSON.parse(readFileSync(file, "utf8")); } catch { /* none yet, or unreadable: computed again */ }
  if (!Array.isArray(rows)) rows = [];
  const hit = rows.find((row) => row?.id === id);
  if (hit) return hit.value;
  const value = compute();
  if (keep(value)) {
    try {
      mkdirSync(dirname(file), { recursive: true });
      const tmp = `${file}.${process.pid}`;
      writeFileSync(tmp, JSON.stringify([{ id, value }, ...rows].slice(0, MEMO_KEEP)));
      renameSync(tmp, file);
    } catch { /* the memo is optional */ }
  }
  return value;
}

/**
 * The wowdb2 `tables.py` drift check (item 507): `dev-tools/wowdb2/gen_tables.py --check` against the
 * DataStores headers of the framework BRANCH (not the working tree), so a bots commit that adds a DB2
 * store is noticed in the root repo. Returns `{status: "ok"|"drift"|"skipped", detail}`; "skipped" (no
 * tree, no headers on the branch, no DB2 data dir, no tool) is never a failure.
 */
export function wowdb2DriftCheck(runner) {
  const cfg = runner.cfg;
  const files = ["DB2Metadata.h", "DB2LoadInfo.h", "DB2Stores.cpp"];
  if (!existsSync(`${runner.root}/${cfg.wowdb2Gen}`))
    return { status: "skipped", detail: `${cfg.wowdb2Gen} is not in this tree` };
  const dataDir = process.env.WOWDB2_DATA_DIR || `${runner.root}/${cfg.wowdb2Data}`;
  if (!existsSync(dataDir)) return { status: "skipped", detail: `the DB2 data dir ${dataDir} does not exist` };
  const tmp = mkdtempSync(`${tmpdir()}/wowdb2-gate-`);
  try {
    for (const f of files) {
      const show = runner.gitc(["show", `${cfg.branch}:${cfg.wowdb2Headers}/${f}`]);
      if (show.code !== 0)
        return { status: "skipped", detail: `cannot read ${cfg.branch}:${cfg.wowdb2Headers}/${f} (${show.err.split("\n")[0] || show.code})` };
      writeFileSync(`${tmp}/${f}`, show.out + "\n");
    }
    const r = runner.run(cfg.python, [cfg.wowdb2Gen, "--check"], {
      env: { WOWDB2_DATASTORES_DIR: tmp, WOWDB2_DATA_DIR: dataDir },
    });
    const detail = (r.out || r.err).split("\n").filter(Boolean).pop() || `exit ${r.code}`;
    return { status: r.code === 0 ? "ok" : "drift", detail };
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}

/** The shared remedy text for a drifted tables.py. */
function wowdb2Fix(cfg) {
  return `regenerate with \`python3 ${cfg.wowdb2Gen}\` (from the root repo), then commit dev-tools/wowdb2/wowdb2/tables.py`;
}

/** One gate line for the wowdb2 check: `[blocker|warning, text]` or null when ok. */
function wowdb2Finding(w, cfg, asBlocker) {
  if (!w || w.status === "ok") return null;
  if (w.status === "skipped") return ["warning", `wowdb2 tables.py: check skipped - ${w.detail}`];
  return [
    asBlocker ? "blocker" : "warning",
    `wowdb2 tables.py is stale against ${cfg.branch}'s DataStores headers (${w.detail}) - ${wowdb2Fix(cfg)}`,
  ];
}

function wowdb2Section(w, cfg) {
  return [
    "",
    `=== wowdb2 tables.py (gen_tables --check vs ${cfg.branch}) ===`,
    `  ${w ? `${w.status}: ${w.detail}` : "(not run)"}`,
  ];
}

/**
 * The bot_boss_event_cast drift check (item 1047): `tools/boss-event-compiler/check_ref.py` extracts the boss
 * scripts and the generated characters SQL of the framework BRANCH (an archive of the ref, not the working
 * tree) and runs the compiler's `--check`, so an upstream rebase that changes a boss script is noticed in the
 * root repo. Returns `{status: "ok"|"drift"|"skipped", detail}`; "skipped" (no tool, no clone, no uv, branch
 * unreadable) is never a failure.
 */
export function bossEventDriftCheck(runner) {
  const cfg = runner.cfg;
  if (!existsSync(`${runner.root}/${cfg.bossEventCheck}`))
    return { status: "skipped", detail: `${cfg.bossEventCheck} is not in this tree` };
  if (!existsSync(`${runner.root}/${cfg.tree}`)) return { status: "skipped", detail: `no ${cfg.tree} clone in this tree` };
  if (runner.run("uv", ["--version"]).code !== 0) return { status: "skipped", detail: "uv is not installed" };
  // The queue passes the compiler a companion root branch carries (main has not merged it yet).
  const compiler = process.env.WOW_GUARDS_EXTRA_COMPILER;
  const check = `${runner.root}/${cfg.bossEventCheck}`;
  const used = compiler || `${dirname(check)}/compile_boss_events.py`;
  const key = [
    ...["src/server/scripts", "sql/updates/characters"].map((p) => runner.gitc(["rev-parse", "--verify", "-q", `${cfg.branch}:${p}`]).out),
    ...fileKeys([check, used, `${dirname(used)}/event_hits.tsv`]),
  ];
  return memoized(runner, "boss-event", key, (v) => v.status === "ok", () => {
    const r = runner.run(check, ["--repo", cfg.tree, "--ref", cfg.branch, ...(compiler ? ["--compiler", compiler] : [])]);
    const last = (t) => t.split("\n").filter(Boolean).pop() || `exit ${r.code}`;
    if (r.code === 0) return { status: "ok", detail: last(r.out) };
    if (r.code === 2) return { status: "skipped", detail: last(r.err) };
    return { status: "drift", detail: r.err.split("\n").find((l) => /is stale|file\(s\)/.test(l)) || last(r.err) };
  });
}

/** The shared remedy text for a stale bot_boss_event_cast SQL. */
function bossEventFix(cfg) {
  return `regenerate with \`cd ${cfg.tree} && ../tools/boss-event-compiler/compile_boss_events.py --scripts src/server/scripts --sql sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql\`, then commit it on ${cfg.branch} (\`tools/boss-event-compiler/check_ref.py\` prints the exact command)`;
}

/** One gate line for the boss-event check: `[blocker|warning, text]` or null when ok. */
function bossEventFinding(w, cfg, asBlocker) {
  if (!w || w.status === "ok") return null;
  if (w.status === "skipped") return ["warning", `bot_boss_event_cast: check skipped - ${w.detail}`];
  return [
    asBlocker ? "blocker" : "warning",
    `bot_boss_event_cast SQL is stale against ${cfg.branch}'s boss scripts (${w.detail}) - ${bossEventFix(cfg)}`,
  ];
}

function bossEventSection(w, cfg) {
  return [
    "",
    `=== bot_boss_event_cast SQL (compile_boss_events --check vs ${cfg.branch}) ===`,
    `  ${w ? `${w.status}: ${w.detail}` : "(not run)"}`,
  ];
}

/**
 * The rotation-migration check: extracts the rotation sources (`contrib/bots/rotations`), the compiler
 * (`contrib/bots/rotation-dsl`) and the characters migrations of the framework BRANCH (an archive of the ref,
 * not the working tree) and runs `compile_dsl.py --verify-migrations`, so a `.dsl` edit shipped without its
 * regenerated migration is noticed in the root repo. Returns `{status: "ok"|"stale"|"skipped", detail, stale}`;
 * `stale` holds the `stale:` lines. "skipped" (no clone, branch unreadable, branch without the compiler) is
 * never a failure.
 */
export function rotationMigrationCheck(runner) {
  const cfg = runner.cfg;
  const compiler = "contrib/bots/rotation-dsl/compile_dsl.py";
  if (!existsSync(`${runner.root}/${cfg.tree}`)) return { status: "skipped", detail: `no ${cfg.tree} clone in this tree` };
  const has = runner.gitc(["cat-file", "-e", `${cfg.branch}:${compiler}`]);
  if (has.code !== 0) return { status: "skipped", detail: `${cfg.branch} has no ${compiler}` };
  const tmp = mkdtempSync(`${tmpdir()}/rotation-gate-`);
  try {
    const ex = runner.run("sh", [
      "-c",
      'git -C "$1" archive "$2" contrib/bots/rotations contrib/bots/rotation-dsl sql/updates/characters | tar -x -C "$3"',
      "sh", resolve(runner.root, cfg.tree), cfg.branch, tmp,
    ]);
    if (ex.code !== 0) return { status: "skipped", detail: `cannot extract ${cfg.branch} (${ex.err.split("\n")[0] || ex.code})` };
    const r = runner.run(cfg.python, [`${tmp}/${compiler}`, "--verify-migrations"], { cwd: tmp });
    const all = `${r.out}\n${r.err}`.split("\n").filter(Boolean);
    const last = all[all.length - 1] || `exit ${r.code}`;
    if (r.code === 0) return { status: "ok", detail: last, stale: [] };
    // Exit 1 is a stale row or a refusal (a rule the grammar rejects, a migration the reader cannot read):
    // either way the batch would ship rows that do not carry the source.
    const stale = all.filter((l) => l.startsWith("stale:"));
    if (r.code === 1) return { status: "stale", detail: last, stale: stale.length ? stale : all.slice(0, -1).slice(0, 20) };
    return { status: "skipped", detail: `compile_dsl.py --verify-migrations failed (exit ${r.code}): ${last}` };
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}

/** One gate line for the rotation-migration check: `[blocker|warning, text]` or null when ok. */
function rotationMigrationFinding(w, cfg, asBlocker) {
  if (!w || w.status === "ok") return null;
  if (w.status === "skipped") return ["warning", `rotation migrations: check skipped - ${w.detail}`];
  return [
    asBlocker ? "blocker" : "warning",
    `rotation migrations are stale against ${cfg.branch}'s rotation sources: ${w.stale.join("; ")} - ${w.detail}`,
  ];
}

function rotationMigrationSection(w, cfg) {
  return [
    "",
    `=== rotation migrations (compile_dsl --verify-migrations vs ${cfg.branch}) ===`,
    `  ${w ? `${w.status}: ${w.detail}` : "(not run)"}`,
    ...(w?.stale ?? []).map((l) => `  ${l}`),
  ];
}

const lines = (s) => (Array.isArray(s) ? s.filter(Boolean) : s ? s.split("\n").filter(Boolean) : []);

/** The `bots` sha the published bundle carries, "" when the file is absent or carries no heads. */
export function bundleTip(runner) {
  const cfg = runner.cfg;
  if (!existsSync(`${runner.root}/${cfg.bundle}`)) return "";
  const heads = runner.gitc(["bundle", "list-heads", `${runner.root}/${cfg.bundle}`]);
  return /^([0-9a-f]{40})\s/m.exec(heads.out)?.[1] ?? "";
}

// ---------------------------------------------------------------------------------------------
// pure decisions (no I/O - the fixture tests drive these directly)
// ---------------------------------------------------------------------------------------------

/** Outer-repo `git status --porcelain` lines -> the two stray classes, `stacks/` scratch excluded. */
export function classifyStrays(porcelainLines, cfg = DEFAULTS) {
  return lines(porcelainLines)
    .map((line) => {
      const code = line.slice(0, 2);
      let p = line.slice(3).trim();
      if (p.startsWith('"') && p.endsWith('"')) p = p.slice(1, -1);
      const arrow = p.indexOf(" -> ");
      if (arrow >= 0) p = p.slice(arrow + 4);
      return { code, path: p, line, series: p === cfg.bundle, live: LIVE_SURFACE(p) };
    })
    .filter((s) => !(s.path.startsWith("stacks/") && s.code.trim() === "??"));
}

/// A raw window is a heavy artifact, not evidence prose. `trinitycore/docs/evidence/README.md` states the
/// rule this predicate enforces: a landing keeps the `EVIDENCE.md`, the recipe and the curated key-line
/// excerpts (each roughly 10 KB or smaller) and archives the `*.log`/`*.png` outside git, citing the copy
/// by path + md5. The cost of leaving it unenforced was measured twice - the retired 0255/0256 pair
/// committed **72 747 lines** of `*.log` into `docs/evidence/` and deleted them again,
/// and the corpus that predates the rule still carried
/// 226 windows / 183 MB on 2026-10-08, in a tree every clone and every build context pays for.
/// Scope, by decision (item 372, 2026-10-08): the rule is the TREE's, because the tree is a fork with an
/// upstream and every clone/build context pays for its bytes. The OUTER repo has no upstream and nothing
/// clones it for its bytes, so its `docs/evidence/` may commit raw windows on purpose and this predicate
/// must never grow to cover it - `docs/evidence/README.md` (outer) states the same thing for a reader.
const RAW_WINDOW = /\.(png|jpe?g|gif|log|log\.full|zip|gz|mp4|webm|pdf)$/i;

/**
 * Any `docs/evidence/` path COMPONENT, at any depth: a set's own `docs/evidence/<set>/` and a doubly
 * prefixed `trinitycore/docs/evidence/<set>/` alike.
 */
const EVIDENCE_PATH = /(^|\/)docs\/evidence\//;

/**
 * Is `path` (relative to the TREE's own root) a raw window an evidence landing must archive instead?
 *
 * The predicate is tree-relative by CONSTRUCTION at its one call site - `annotateTreeAdds` feeds it only
 * `git -C <tree> diff` of a replay target's own range - and THAT, not a prefix, is what keeps the outer
 * repo's `docs/evidence/` out of it (item 372: the root repo has no upstream and nothing clones it for
 * its bytes, so its sets MAY commit windows). The anchored `docs/evidence/` prefix this used to require
 * is exactly what the doubled prefix walked past: 2026-10-03 (bd123000b4) item 334's `BATCH5.md` and
 * three PNGs landed at `<tree>/trinitycore/docs/evidence/334-gossip-content/` - 3.7 MB of raw windows
 * the guard never saw - found and moved out 2026-10-08 (item 373). Any depth is therefore a window path.
 */
export function isRawWindow(path) {
  return EVIDENCE_PATH.test(path) && RAW_WINDOW.test(path);
}

/**
 * The top-level entries `treeTop` carries that neither upstream nor the fork's own additions explain.
 * The tree's top level IS upstream's plus `cfg.treeExtraTop` (`docs`, the tree's evidence home), so any
 * other entry is the evidence-stray class of item 373 - a landing (or a direct commit) that put a set,
 * a dump or a note somewhere the tree does not own. `integrationSnapshot` computes it for the report;
 * `integrationGuards` refuses a landing that would ADD one. Pure, so the fixture drives it directly.
 */
export function topLevelStrays(treeTop, upstreamTop, cfg = DEFAULTS) {
  const known = new Set([...upstreamTop, ...cfg.treeExtraTop]);
  return treeTop.filter((entry) => !known.has(entry));
}

/** `./stack.sh list` output -> the slice rows it printed. */
export function stackRowsFrom(out) {
  const rows = [];
  for (const line of lines(out)) {
    const cols = line.trim().split(/\s+/);
    // The last column is HOLD (`held` = `./stack.sh hold`: the slice handed back and awaits review).
    if (cols.length >= 3 && STACK_STATES.has(cols[2]))
      rows.push({ slice: cols[0], branch: cols[1], state: cols[2], held: cols.length >= 7 && cols[cols.length - 1] === "held" });
  }
  return rows;
}

/** `git worktree list --porcelain` -> branch name -> path. */
export function worktreesFrom(porcelain) {
  const map = new Map();
  let current = null;
  for (const line of lines(porcelain)) {
    if (line.startsWith("worktree ")) current = line.slice("worktree ".length).trim();
    else if (line.startsWith("branch refs/heads/")) map.set(line.slice("branch refs/heads/".length).trim(), current ?? "");
  }
  return map;
}

/**
 * `git cherry -v` output -> { rows, pending, subjects }. The rows are `git rev-list <other>..<branch>`
 * annotated: `+` means the patch is NOT in the other branch (the slice's own work), `-` means it already
 * IS. `pending` is the `+` count, so `rows - pending` is exactly how many commits a replay of
 * `git rev-list <other>..<branch>` would re-apply.
 */
export function cherriesFrom(out) {
  const rows = lines(out).filter((l) => l.startsWith("+") || l.startsWith("-"));
  const pending = rows.filter((l) => l.startsWith("+"));
  return {
    rows: rows.length,
    pending: pending.length,
    subjects: pending.map((l) => l.split(/\s+/).slice(2).join(" ").trim()),
  };
}

/**
 * Is `./stack.sh list`'s table the shape `stackRowsFrom` reads - SLICE BRANCH STATE …? `stackRowsFrom`
 * only trusts a row whose THIRD column is a known state, so a table whose STATE column moved parses to
 * zero rows - indistinguishable from "no stack is running" - and a prune driven by it would delete a
 * branch whose stack is still up (the fail-open `wow_prune_slices`' own `cols[2] === "running"` had, and
 * this module inherits). `cmd_list` always prints its header first, so a non-empty output whose header is
 * not that table, or that carries STATE anywhere but third, is treated as UNKNOWN and the prune side
 * keeps every branch. An empty output is NOT suspect (a failed `list` is reported through its exit code).
 */
export function stackTableSuspect(out) {
  const header = lines(out)[0];
  if (!header) return false;
  const cols = header.trim().split(/\s+/).map((c) => c.toUpperCase());
  if (!cols.includes("SLICE") || !cols.includes("STATE")) return true;
  return cols.indexOf("STATE") !== 2;
}

/** Which keys the code reads are unset in the live conf (the `Missing name …` WARN trap). */
export function confScanVerdict(readKeys, confKeys) {
  const set = new Set(confKeys);
  const missing = [...readKeys.values()].filter((k) => !set.has(k.key));
  return { confKeys: set.size, missing };
}

// ---------------------------------------------------------------------------------------------
// framework check: cheap integrity + ancestry, with the distinct rebase check behind --rebase
// ---------------------------------------------------------------------------------------------

export function frameworkCheck(runner, opts = {}) {
  const cfg = runner.cfg;
  const ref = opts.ref ?? cfg.upstream;
  const of = opts.of === "branch" ? "branch" : "bundle";
  const out = {
    ref,
    bundle: cfg.bundle,
    bundlePresent: existsSync(`${runner.root}/${cfg.bundle}`),
    integrity: false,
    integrityLine: "",
    tip: "",
    tipShort: "-",
    tipPresent: false,
    refSha: "",
    refKnown: false,
    current: false,
    behind: 0,
    ahead: 0,
    rebase: null, // null = not run, true/false = the distinct check's verdict
    of,
    reason: "",
  };
  const subject = of === "branch" ? `the ${cfg.branch} branch` : "the bundle's branch";

  if (of === "branch") {
    // The same ancestry question asked of the local branch instead of the published bundle: this is the
    // pre-write gate for `publish`, whose export range is "$ref..$branch" - a bundle exported from a
    // branch that no longer contains the ref would be based on something upstream has moved past.
    const rev = runner.gitc(["rev-parse", `${cfg.branch}^{commit}`]);
    if (rev.code !== 0) {
      out.reason = `no '${cfg.branch}' branch in ${cfg.tree}`;
      return out;
    }
    out.integrity = true;
    out.integrityLine = "n/a (asked of the local branch, not the bundle)";
    out.tip = rev.out.trim();
    out.tipShort = out.tip.slice(0, 12);
    out.tipPresent = true;
  } else if (!out.bundlePresent) {
    out.reason = `no bundle at ${cfg.bundle}`;
    return out;
  } else {
    // The bundle's prerequisite is the upstream commit it was exported against, and that commit lives in
    // the nested clone, not in this repo - so verify it with `git -C <tree>` and an absolute path.
    const abs = `${runner.root}/${cfg.bundle}`;
    const verify = runner.gitc(["bundle", "verify", abs]);
    out.integrity = verify.code === 0;
    out.integrityLine = verify.code === 0
      ? "bundle verifies"
      : (lines(verify.err).pop() ?? lines(verify.out).pop() ?? `git bundle verify exited ${verify.code}`);
    if (!out.integrity) {
      // The usual cause: the bundle is thin and its prerequisite (the base it was exported against) is
      // not in this clone.
      out.reason = `bundle unusable: ${out.integrityLine}`;
      return out;
    }
    const heads = runner.gitc(["bundle", "list-heads", abs]);
    const m = /^([0-9a-f]{40})\s/m.exec(heads.out);
    out.tip = m ? m[1] : "";
    out.tipShort = out.tip ? out.tip.slice(0, 12) : "-";
    if (!out.tip) {
      out.reason = `bundle ${cfg.bundle} carries no refs/heads/* ref`;
      return out;
    }
    out.tipPresent = runner.gitc(["cat-file", "-e", `${out.tip}^{commit}`]).code === 0;
    if (!out.tipPresent) {
      // The clone does not have the branch yet (a fresh clone): fetch it out of the bundle. This writes
      // objects into the clone (no branch, no ref is moved) - the same recovery `work.sh start` uses.
      runner.gitc(["fetch", "-q", abs, cfg.branch]);
      out.tipPresent = runner.gitc(["cat-file", "-e", `${out.tip}^{commit}`]).code === 0;
    }
    if (!out.tipPresent) {
      out.reason = `bundle tip ${out.tipShort} is not in ${cfg.tree} (fetch the bundle: ${cfg.workSh} start)`;
      return out;
    }
  }
  const refRev = runner.gitc(["rev-parse", `${ref}^{commit}`]);
  out.refKnown = refRev.code === 0 && !!refRev.out;
  if (!out.refKnown) {
    out.reason = `unknown ref '${ref}' in ${cfg.tree}`;
    return out;
  }
  out.refSha = refRev.out.trim();
  // Cheap ancestry: the ref is already contained in the bundle's branch => a rebase onto it is a no-op.
  out.current = runner.gitc(["merge-base", "--is-ancestor", out.refSha, out.tip]).code === 0;
  out.behind = Number(runner.gitc(["rev-list", "--count", `${out.tip}..${out.refSha}`]).out || "0");
  out.ahead = Number(runner.gitc(["rev-list", "--count", `${out.refSha}..${out.tip}`]).out || "0");
  if (!out.current) {
    out.reason =
      out.behind > 0
        ? `${subject} is ${out.behind} commit(s) behind ${ref} - run: ${cfg.workSh} rebase${of === "branch" ? "" : ` && ${cfg.workSh} publish`}`
        : `${subject} does not contain ${ref} (${out.ahead} ahead, ${out.behind} behind) - rebase it`;
  }
  if (opts.rebase) out.rebase = rebaseCheck(runner, out, ref);
  return out;
}

/**
 * The expensive, distinct check: replay the bundle's branch onto `ref` in a THROWAWAY worktree, detached
 * - no branch is moved, no ref is written, the checkout is left exactly as it was. Only meaningful when
 * the base actually moved (`frameworkCheck`'s cheap ancestry has already failed); it answers "will the
 * rebase be clean?" rather than "is the bundle based on the current upstream?".
 */
export function rebaseCheck(runner, check, ref) {
  const wt = runner.run("mktemp", ["-d"]).out.trim();
  if (!wt) return null;
  runner.run("rmdir", [wt]);
  if (runner.gitc(["worktree", "add", "-q", "--detach", wt, check.tip]).code !== 0) return null;
  const rc = runner.run("git", ["-C", wt, "rebase", check.refSha]);
  if (rc.code !== 0) runner.run("git", ["-C", wt, "rebase", "--abort"]);
  runner.gitc(["worktree", "remove", "--force", wt]);
  runner.gitc(["worktree", "prune"]);
  return rc.code === 0;
}

export function renderFrameworkCheck(check, cfg = DEFAULTS) {
  const subject = check.of === "branch" ? `the ${cfg.branch} branch` : `${cfg.bundle}`;
  if (!check.integrity || !check.tipPresent || !check.refKnown) {
    return [
      `framework: ${subject} ${check.of === "branch" || check.bundlePresent ? "present" : "MISSING"}`,
      `integrity: ${check.integrity ? "ok" : check.integrityLine}`,
      `verdict  : FAILED - ${check.reason}`,
    ];
  }
  const out = [
    `framework: ${subject} @ ${check.tipShort} (${check.integrityLine})`,
    `ancestry : ${check.ref} ${check.refSha.slice(0, 12)} ${check.current ? `is contained in ${check.of === "branch" ? "the branch" : "the bundle's branch"} (a rebase is a no-op)` : `NOT contained`}`,
    `commits  : ${check.ahead} ahead, ${check.behind} behind ${check.ref}`,
  ];
  if (check.rebase === true) out.push(`rebase   : clean (checked in a throwaway worktree against ${check.ref})`);
  if (check.rebase === false) out.push(`rebase   : CONFLICTS (checked in a throwaway worktree against ${check.ref})`);
  out.push(
    `verdict  : ${check.current ? `current - ${check.of === "branch" ? `the ${cfg.branch} branch` : "the bundle's branch"} contains ${check.ref}` : `FAILED - ${check.reason}`}`,
  );
  return out;
}

// ---------------------------------------------------------------------------------------------
// integration snapshot + guards
// ---------------------------------------------------------------------------------------------

/** A commit touching more files than this is never patch-id'd by content (see `patchIdsFor`). */
export const BIG_COMMIT_FILES = 5000;

/**
 * sha -> patch-id for `shas` (non-merge commits), with a persistent cache. This is the engine of
 * `git cherry`: a branch commit is "already in bots" iff its patch-id is in the bots-side set.
 * A patch-id is immutable per commit, so the cache (`<git-common-dir>/wow-patch-id-cache`, tsv
 * `sha<TAB>id`) is never invalidated; a commit with no diff is cached as `-`.
 *
 * Exclusion rule: a commit that touches more than BIG_COMMIT_FILES files (the 24M-line `sql/old`
 * deletion = 13.5 s of `git patch-id` each time) is NOT content-hashed; its id is `raw:` + sha1 of its
 * `diff-tree -r` raw lines (paths, modes, old/new blob ids). Two commits with the same raw diff have the
 * same patch, so a rebased copy of the deletion still matches by id exactly as under `git cherry`, and
 * no 5000-file commit can falsely match a different one. That costs a tree walk, not blob reads.
 */
export function patchIdsFor(runner, shas) {
  const ids = new Map();
  const gc = runner.gitc(["rev-parse", "--path-format=absolute", "--git-common-dir"]);
  const cacheFile = gc.code === 0 && gc.out ? `${gc.out.trim()}/wow-patch-id-cache` : null;
  if (cacheFile && existsSync(cacheFile)) {
    for (const l of readFileSync(cacheFile, "utf8").split("\n")) {
      const t = l.indexOf("\t");
      if (t > 0) ids.set(l.slice(0, t), l.slice(t + 1));
    }
  }
  const missing = [...new Set(shas)].filter((s) => !ids.has(s));
  if (!missing.length) return ids;
  const fresh = new Map();
  // Raw pass: file count per commit; big ones get their raw-diff hash.
  const raw = runner.gitc(["diff-tree", "--stdin", "-r", "--no-renames", "--raw", "--no-abbrev"], { input: missing.join("\n") + "\n" });
  const per = new Map();
  let cur = null;
  for (const l of raw.out.split("\n")) {
    if (/^[0-9a-f]{40}$/.test(l)) { cur = []; per.set(l, cur); }
    else if (l && cur) cur.push(l);
  }
  const small = [];
  for (const sha of missing) {
    const rows = per.get(sha) ?? [];
    if (rows.length > BIG_COMMIT_FILES) fresh.set(sha, "raw:" + createHash("sha1").update(rows.join("\n")).digest("hex"));
    else if (rows.length === 0) fresh.set(sha, "-");
    else small.push(sha);
  }
  if (small.length) {
    const r = runner.run("sh", ["-c", 'git -C "$1" diff-tree --stdin -p -r --no-renames | git patch-id --stable', "sh", resolve(runner.root, runner.cfg.tree)], { input: small.join("\n") + "\n" });
    for (const l of r.out.split("\n")) {
      const [id, sha] = l.split(" ");
      if (id && sha) fresh.set(sha, id);
    }
    for (const sha of small) if (!fresh.has(sha)) fresh.set(sha, "-");
  }
  if (cacheFile) {
    try { appendFileSync(cacheFile, [...fresh].map(([k, v]) => `${k}\t${v}`).join("\n") + "\n"); } catch { /* cache is optional */ }
  }
  for (const [k, v] of fresh) ids.set(k, v);
  return ids;
}

/** `git cherry -v <upstream> <branch>` rebuilt on `patchIdsFor` (same `+ sha subject` / `- sha subject` rows). */
export function cherryRows(runner, upstream, names) {
  const per = names.map((name) => {
    const mine = lines(runner.gitc(["log", "--no-merges", "--reverse", "--format=%H\t%s", name, `^${upstream}`]).out).map((l) => l.split("\t"));
    const theirs = lines(runner.gitc(["rev-list", "--no-merges", upstream, `^${name}`]).out);
    return { mine, theirs };
  });
  const ids = patchIdsFor(runner, per.flatMap((p) => [...p.mine.map((m) => m[0]), ...p.theirs]));
  return per.map(({ mine, theirs }) => {
    const set = new Set(theirs.map((s) => ids.get(s)).filter((v) => v && v !== "-"));
    return mine.map(([sha, ...subj]) => {
      const id = ids.get(sha);
      return `${id && id !== "-" && set.has(id) ? "-" : "+"} ${sha} ${subj.join("\t")}`;
    }).join("\n");
  });
}

/** `only`: the branches a run names; the `hold/` branches it does not name are then left out of the snapshot. */
export async function integrationSnapshot(runner, { only = [] } = {}) {
  const cfg = runner.cfg;
  const head = runner.gitc(["rev-parse", "--abbrev-ref", "HEAD"]);
  if (head.code !== 0)
    return { error: `cannot read the ${cfg.tree}/ checkout (${head.err || head.code})`, snapshot: null };

  // The tree's own top level vs upstream's, once: the fork adds exactly `cfg.treeExtraTop` there, so an
  // entry neither carries is a committed stray (item 373). Two `ls-tree`s; null (not `[]`) when either
  // cannot be read, so "I could not read it" never renders as "nothing to see".
  const treeTop = runner.gitc(["ls-tree", "--name-only", cfg.branch]);
  const upstreamTop = runner.gitc(["ls-tree", "--name-only", cfg.upstream]);
  const topStrays =
    treeTop.code === 0 && upstreamTop.code === 0
      ? topLevelStrays(lines(treeTop.out), lines(upstreamTop.out), cfg)
      : null;

  const tree = {
    branch: head.out,
    sha: runner.gitc(["rev-parse", "--short=12", "HEAD"]).out,
    dirty: lines(runner.gitc(["status", "--porcelain"]).out),
    // A cherry-pick the workflow stopped on (a conflict, or an empty pick) leaves the tree on a commit
    // that is not `HEAD`, while `git status` can still be CLEAN - so `work.sh integrate`'s own
    // `require_clean` cannot see it (measured 2026-09-30: a stopped pick let integrate start a second
    // replay and clobber CHERRY_PICK_HEAD). The tree must BE a commit before anything is replayed onto it.
    cherryPick: runner.gitc(["rev-parse", "--verify", "-q", "CHERRY_PICK_HEAD"]).out.trim(),
    topStrays,
  };

  const list = runner.run(cfg.stackSh, ["list"]);
  const stackRows = stackRowsFrom(list.out);
  const stackError = list.code === 0 ? null : list.err || `${cfg.stackSh} list exited ${list.code}`;

  const worktrees = worktreesFrom(runner.gitc(["worktree", "list", "--porcelain"]).out);

  const slices = [];
  // `--sort=creatordate` is the workflow's own integration order (oldest branch first). `hold/*` is
  // listed too, so a deliberately-held branch stays VISIBLE in the report even though it is never a
  // target (2026-10-08: `slice/lfgpending236` was indistinguishable from real ready work).
  const names = lines(
    runner.gitc(["branch", "--list", "--sort=creatordate", `${cfg.slicePrefix}*`, `${cfg.holdPrefix}*`]).out,
  ).map((raw) => raw.replace(/^[*+]\s*/, "").trim())
    .filter((name) => !only.length || !name.startsWith(cfg.holdPrefix) || only.includes(name));
  // `bots`' own subjects, once. `prune`'s test (is every `+` commit's subject already in `bots`?) is also
  // the test for "does this branch still hold work that is nowhere else" - the number a session about to
  // end has to see, because for such a branch the branch IS the only copy.
  const botsSubjects = new Set(lines(runner.gitc(["log", "--format=%s", cfg.branch]).out));
  // The SAME `git cherry -v` per branch as before, only run CONCURRENTLY. Each call patch-ids its
  // branch's whole divergence, and for every branch cut before the item-304 `bots` history rewrite that
  // divergence is ~330 commits including the 20k-file `sql/old` deletion - 25.4 s and 4.8 GB of buffered
  // diff each. Sequentially that is 483 s of one core per snapshot (the 2026-10-02 8-minute stall, paid
  // by `report`, `check` and every `integration --targets` the integrator runs); the fan-out makes it one
  // wave. `cherriesFrom` and its verdicts are untouched.
  // Item 536 F1: `git cherry` x18 re-hashed the 24M-line `sql/old` deletion each time (28 s per branch).
  // `cherryRows` computes the same verdict from cached per-commit patch-ids, once per snapshot.
  const cherries = cherryRows(runner, cfg.branch, names).map(cherriesFrom);
  const roadmap = roadmapLifecycles(runner);
  const queue = queuedBranches(runner);
  for (const [i, name] of names.entries()) {
    const short = name.startsWith(cfg.slicePrefix) ? name.slice(cfg.slicePrefix.length) : name;
    const cherry = cherries[i];
    const pending = cherry.subjects.length;
    // `+` and `-` together mean the branch was cut before a rebase of `bots`: its base is not an ancestor
    // any more, so `git rev-list bots..<branch>` (what `work.sh integrate` replays) is the whole old
    // lineage, not the slice's work. 2026-10-02: 11 such branches, 322 commits each, and the replay died
    // on `Bots: server-side player bot framework (initial login milestone)`; only 1-2 commits were real.
    const alreadyPresent = cherry.rows - pending;
    const worktree = worktrees.get(name) ?? null;
    const worktreeDirty = worktree
      ? lines(runner.run("git", ["-C", worktree, "status", "--porcelain"]).out).length > 0
      : false;
    const row =
      stackRows.find((r) => r.branch === name) ?? stackRows.find((r) => r.slice === short) ?? null;
    const stack = row ? row.slice : null;
    const running = row?.state === "running";
    // A held, stopped stack with a clean worktree is a FINISHED slice awaiting review (`stack.sh hold`): its
    // branch is final, so a run that names it may replay it without a reap first (item 664: the queue's
    // drain failed on exactly this, and 40 session transcripts show the same retry). It stays out of the
    // unqualified ready set - held means not yet approved.
    const heldStack = Boolean(worktree && row?.held && !running && !worktreeDirty);

    let state = "ready";
    let why = `${pending} commit(s) ahead of ${cfg.branch}`;
    if (worktree && running)
      why = `worktree ${worktree}${worktreeDirty ? " (dirty: a slice still committing)" : ""} + stack ${stack} running`;
    else if (heldStack) why = `checked out in ${worktree}, stack ${stack} held + stopped (finished; replays when named)`;
    else if (worktree)
      why = `checked out in ${worktree}${worktreeDirty ? " (dirty: a slice still committing)" : " (a slice in flight)"}`;
    else if (running) why = `stack ${stack} is running`;

    if (worktree || running) state = "in-flight";
    else if (pending === 0) {
      state = "integrated";
      why = cherry.rows
        ? `no commit ahead of ${cfg.branch} (${cherry.rows} already contained by patch-id)`
        : `no commit ahead of ${cfg.branch} (the branch is an ancestor of ${cfg.branch})`;
    }
    else if (name.startsWith(cfg.holdPrefix)) {
      // Held BEFORE stale: both may be true, and "do not replay this" is the useful answer. The prefix,
      // not a roadmap read, is the signal - the branch name is the one thing every tool sees.
      state = "held";
      why = `a ${cfg.holdPrefix} branch - deliberately not in ${cfg.branch}, so an unqualified integrate never replays it; ${pending} commit(s) would replay only if named explicitly`;
    }
    else if (alreadyPresent > 0) {
      state = "stale";
      why = `${pending} commit(s) ahead, but ${alreadyPresent} of its ${cherry.rows} commits are already in ${cfg.branch} by patch-id - it was cut before a rebase of ${cfg.branch}, so a replay of git rev-list ${cfg.branch}..${name} would re-apply that whole lineage`;
    }
    // Did any commit this branch carries never reach `bots` under any sha? That is the difference between
    // "prune it" (content is in, the ref is a leftover) and "the branch is the only copy".
    const unlanded = cherry.subjects.filter((s) => !botsSubjects.has(s)).length;
    const owner = branchOwner(name, roadmap, cfg);
    const itemState = owner.finished ? "finished" : owner.why ? "unknown" : "open";
    slices.push({ name, short, pending, alreadyPresent, unlanded, item: owner.item, itemState, queued: queue.names.has(name), held: name.startsWith(cfg.holdPrefix), subjects: cherry.subjects, worktree, worktreeDirty, stack, heldStack, state, why });
  }

  const framework = {
    tip: runner.gitc(["rev-parse", "--short=12", cfg.branch]).out,
    upstream: runner.gitc(["rev-parse", "--short=12", cfg.upstream]).out,
    ahead: Number(runner.gitc(["rev-list", "--count", `${cfg.upstream}..${cfg.branch}`]).out || "0"),
    behind: Number(runner.gitc(["rev-list", "--count", `${cfg.branch}..${cfg.upstream}`]).out || "0"),
  };
  const bundleSha = bundleTip(runner);
  const branchSha = runner.gitc(["rev-parse", cfg.branch]).out.trim();
  framework.bundlePresent = existsSync(`${runner.root}/${cfg.bundle}`);
  framework.bundle = bundleSha ? bundleSha.slice(0, 12) : "-";
  framework.bundleInSync = bundleSha !== "" && bundleSha === branchSha;
  const check = frameworkCheck(runner, { ref: cfg.upstream, of: "branch" });
  framework.applies = check.integrity && check.tipPresent && check.refKnown && check.current;
  framework.appliesLine = framework.applies
    ? `${cfg.branch} contains ${cfg.upstream} (${check.ahead} ahead, ${check.behind} behind)`
    : check.reason;
  framework.check = check;

  const strays = classifyStrays(runner.git(["status", "--porcelain"]).out, cfg);
  const wowdb2 = wowdb2DriftCheck(runner);
  const bossEvent = bossEventDriftCheck(runner);
  const rotationMigrations = rotationMigrationCheck(runner);

  return {
    error: null,
    snapshot: { slices, framework, strays, tree, stackRows, stackError, wowdb2, bossEvent, rotationMigrations },
  };
}

/**
 * The tree is NOT a commit while a cherry-pick is stopped on it (a conflict, or an empty pick), and
 * `git status` can be clean in either case. Integration and promotion both act on the tree as if it were
 * `HEAD`, so both refuse. Returns null when nothing is pending.
 */
function cherryPickBlocker(tree, cfg, why) {
  if (!tree.cherryPick) return null;
  return `${cfg.tree}/ has a cherry-pick in progress (CHERRY_PICK_HEAD ${tree.cherryPick.slice(0, 12)}) - the tree is not a commit (${why}): finish it with \`git -C ${cfg.tree} cherry-pick --continue\` or throw it away with \`git -C ${cfg.tree} cherry-pick --abort\`, then retry`;
}

/**
 * Attach what each replay TARGET would ADD to the tree, for `integrationGuards` to refuse: the raw
 * windows (any `docs/evidence/` path + a heavy extension, item 302) and the top-level entries the tree
 * does not own (item 373 - the tree's top level is upstream's plus `cfg.treeExtraTop`). Only the targets:
 * `git diff` across a branch cut before a rebase of `bots` walks that whole old lineage, and the guard can
 * only ever apply to what is about to be replayed. Everything after this is pure, so the fixture drives
 * `integrationGuards` with hand-built `rawWindows`/`topAdds` lists instead.
 *
 * `git diff <merge-base>..<branch>` is bounded by the branch's OWN work, which is what makes this one
 * whole-tree `--name-only` diff affordable (the 25 s case is a diff against `bots` itself, never the
 * merge-base). An `ls-tree` that fails leaves `topAdds` empty: "the tree's top level is unreadable" is not
 * evidence that every added path is a stray - the request/HEAD guards already refuse that case.
 */
export function annotateTreeAdds(runner, targets, cfg = runner.cfg) {
  const ls = runner.gitc(["ls-tree", "--name-only", cfg.branch]);
  const treeTop = ls.code === 0 ? new Set(lines(ls.out)) : null;
  for (const t of targets) {
    const base = runner.gitc(["merge-base", cfg.branch, t.name]).out.trim();
    const added = base
      ? lines(runner.gitc(["diff", "--name-only", "--diff-filter=A", `${base}..${t.name}`]).out)
      : [];
    t.rawWindows = added.filter(isRawWindow);
    t.topAdds = treeTop ? added.filter((p) => !treeTop.has(p.split("/")[0])) : [];
    // The comment lines the branch ADDS (never the history already in applied sql/updates files, which is
    // not edited): a failed diff leaves the list empty, like `topAdds` above.
    const diff = base
      ? runner.gitc(["diff", "-U0", "--no-color", "--no-ext-diff", `${base}..${t.name}`, "--", "*.cpp", "*.h", "*.hpp", "*.inl", ":(glob)sql/updates/**/*.sql"])
      : { code: 1, out: "" };
    t.commentMarkers = diff.code === 0 ? addedCommentHits(diff.out) : [];
  }
  return targets;
}

/** Every reason integrating now would be wrong, loudest first. `targets` = the branches to replay. */
export function integrationGuards(d, targets, cfg = DEFAULTS) {
  const blockers = [];
  const warnings = [];

  const liveStrays = d.strays.filter((s) => s.live);
  if (liveStrays.length)
    blockers.push(
      `${liveStrays.length} live-surface stray write(s) in the outer repo (${liveStrays
        .slice(0, 5)
        .map((s) => s.path)
        .join(", ")}${liveStrays.length > 5 ? ", …" : ""}): configs/*.conf is bind-mounted into the live worldserver (the 2026-09-29 \`Bot.Dungeon.Wipe*\` leak), docker-compose.yml defines it, and local_sql_fixes/{world,characters}/ is mounted as sql/custom/<db>, which the DBUpdater reads - commit or revert, then retry`,
    );

  if (d.tree.dirty.length)
    blockers.push(
      `${cfg.tree}/ has ${d.tree.dirty.length} uncommitted change(s) on ${d.tree.branch} (live-surface: the tree is what the build and the merge read, and ${cfg.workSh} integrate refuses with require_clean) - ${d.tree.dirty
        .slice(0, 3)
        .join(" / ")}${d.tree.dirty.length > 3 ? " / …" : ""}; commit them, then retry`,
    );

  const pick = cherryPickBlocker(d.tree, cfg, "a replay onto it would stack on the stopped pick");
  if (pick) blockers.push(pick);

  for (const s of targets ?? []) {
    if (s.worktreeDirty)
      blockers.push(
        `${s.name}'s worktree ${s.worktree} has uncommitted changes - a slice is still working there (let it commit and \`./stack.sh rm ${s.short}\`)`,
      );
    else if (s.state === "in-flight" && !(s.heldStack && s.pending > 0 && !s.alreadyPresent))
      blockers.push(`${s.name} is in flight: ${s.why}`);
    else if (s.state === "integrated")
      // `work.sh integrate`'s own per-branch guard is `git rev-list bots..<branch>`, which stays non-empty
      // after a cherry-pick - it would re-apply commits already in `bots`, stop on the first empty pick and
      // leave `trinitycore/` mid-cherry-pick (CHERRY_PICK_HEAD). Verified 2026-09-29 in a scratch repo.
      blockers.push(
        `${s.name} has nothing to replay (${s.why}) - replaying it would re-apply commits already in ${cfg.branch} and leave the tree mid-\`cherry-pick\`; if the slice has new work, commit it and push the branch past ${cfg.branch}, then retry`,
      );
    else if (s.state === "stale")
      // The guard and the replay disagreed here (2026-10-02): the guard counted 1 patch-unique commit
      // while `work.sh integrate`'s `git rev-list bots..<branch>` held 322, and the replay died on
      // `Bots: server-side player bot framework (initial login milestone)`. The base must be the branch's
      // OWN `~<un-landed count>`, never `$(merge-base bots <branch>)`: `git rebase` only drops a commit
      // whose PATCH is already in the new base, so the merge-base form replays every lineage commit whose
      // patch moved with an upstream rebase of `bots` (verified in a canary, 2026-10-08: it replayed
      // `0d43278de3`, the old framework lineage). The count form isolates by what the report already
      // measures, and the printed `log` line is the check that the count really was the top N.
      blockers.push(
        s.unlanded
          ? `${s.name} has a stale base: ${s.why} - a replay as-is would re-apply the old lineage and die mid-\`cherry-pick\`. Isolate the branch's own work in a THROWAWAY worktree (a rebase checks out, so it must never be the live ${cfg.tree}/) and retry:\n      git -C ${cfg.tree} worktree add --detach /tmp/wow-rb ${s.name}\n      git -C /tmp/wow-rb rebase --onto ${cfg.branch} ${s.name}~${s.unlanded} ${s.name}\n      git -C /tmp/wow-rb log --oneline ${cfg.branch}..${s.name}   # MUST list only the slice's own ${s.unlanded} commit(s)\n      git -C ${cfg.tree} worktree remove /tmp/wow-rb\n    The base is the branch's own ~${s.unlanded}, the parent of its oldest un-landed commit. If that log still shows the old lineage, the un-landed commits are not the top ${s.unlanded}: cherry-pick the ${s.unlanded} commit(s) whose subject is not in ${cfg.branch} onto a fresh branch off ${cfg.branch} instead.`
          : `${s.name} has a stale base but nothing un-landed (${s.why}) - every commit it carries is in ${cfg.branch} by subject, so \`prune\` clears it (nothing is lost); rebase it onto ${cfg.branch} and retry only if you actually want the branch replayed`,
      );
    else if (s.state === "held")
      // A warning, not a refusal: naming a `hold/*` branch explicitly IS the override (item 236's patch
      // may be wanted later), but the record has to say the item chose to leave it out.
      warnings.push(
        `${s.name} is a hold/* branch (${s.why}) - an explicit name replays it anyway, so make the commit say why the item that owns it is getting the patch after all`,
      );

    // Independent of the state above: an in-flight or stale branch can also carry a window, and the
    // window is the part that cannot be taken back once it is in `bots`' history.
    if (s.rawWindows?.length)
      blockers.push(
        `${s.name} would commit ${s.rawWindows.length} raw window(s) into ${cfg.tree}/docs/evidence/ (${s.rawWindows
          .slice(0, 3)
          .join(", ")}${s.rawWindows.length > 3 ? ", …" : ""}) - the tree keeps the conclusion, the recipe and the curated excerpts, never the window: move each one to \`$RUNTIME_ROOT/evidence/<set>/\`, leave the set a RAW-WINDOWS.md citing path + md5, and land the conclusion (\`${cfg.tree}/docs/evidence/README.md\`)`,
      );

    if (s.commentMarkers?.length) {
      const first = s.commentMarkers
        .slice(0, 3)
        .map((h) => `${h.file}:${h.line} "${h.marker}"`)
        .join(", ");
      blockers.push(
        `${s.name} adds ${s.commentMarkers.length} comment line(s) with a history marker (${first}${s.commentMarkers.length > 3 ? ", …" : ""}) - ${COMMENT_RULE}: reword each comment to the mechanism or the reason, then retry`,
      );
    }

    // The same "cannot be taken back" class, one level up: the tree's top level is upstream's plus
    // `cfg.treeExtraTop` (its evidence home), so a landing may never ADD an entry there. 2026-10-03
    // (bd123000b4) a slice landed a doubly-prefixed `trinitycore/docs/evidence/334-gossip-content/`
    // *inside* the tree - 3.7 MB of windows the raw-window guard above could not see, because its
    // predicate was anchored at `docs/evidence/` - and the older top-level sets got in the same way
    // (item 373, 2026-10-08).
    if (s.topAdds?.length)
      blockers.push(
        `${s.name} would add ${s.topAdds.length} top-level entr(ies) to ${cfg.tree}/ that the tree does not own (${s.topAdds
          .slice(0, 3)
          .join(", ")}${s.topAdds.length > 3 ? ", …" : ""}) - ${cfg.tree}/'s top level is ${cfg.upstream}'s plus ${cfg.treeExtraTop.join(", ")} (the tree's evidence home): land prose at \`${cfg.tree}/docs/evidence/<set>/\` (TREE-relative - never a second \`trinitycore/\` directory inside the tree, your worktree root already IS the tree), put a raw window in \`$RUNTIME_ROOT/evidence/<set>/\` with a RAW-WINDOWS.md row, and read \`${cfg.tree}/docs/evidence/README.md\``,
      );
  }

  // What is already committed: a stray that reached `bots` without passing this gate (a direct commit, or
  // a landing from before the guard). A warning, not a refusal - it is the tree's history, not this
  // replay's doing - but a session that is about to build and measure from the tree has to see it.
  if (d.tree.topStrays?.length)
    warnings.push(
      `${cfg.tree}/'s own top level carries ${d.tree.topStrays.length} entr(ies) ${cfg.upstream} does not (${d.tree.topStrays
        .slice(0, 6)
        .join(", ")}${d.tree.topStrays.length > 6 ? ", …" : ""}) - only ${cfg.treeExtraTop.join(", ")} belongs there (the tree's evidence home): each is an evidence stray from a landing or a direct commit, so land it at its real path or archive it under \`$RUNTIME_ROOT/evidence/<set>/\`, never delete it`,
    );

  const wf = wowdb2Finding(d.wowdb2, cfg, false);
  if (wf) (wf[0] === "blocker" ? blockers : warnings).push(wf[1]);
  const bf = bossEventFinding(d.bossEvent, cfg, false);
  if (bf) (bf[0] === "blocker" ? blockers : warnings).push(bf[1]);
  const rf = rotationMigrationFinding(d.rotationMigrations, cfg, false);
  if (rf) (rf[0] === "blocker" ? blockers : warnings).push(rf[1]);

  const other = d.strays.filter((s) => !s.live);
  if (other.length)
    warnings.push(
      `${other.length} other stray write(s) in the outer repo (${other
        .slice(0, 5)
        .map((s) => s.path)
        .join(", ")}${other.length > 5 ? ", …" : ""})${
        other.some((s) => s.series) ? " - including the bundle `publish` rewrites" : ""
      }: not blocking, but a \`git add -A\` records commit will sweep them in if unintended`,
    );

  return { blockers, warnings };
}

/** ` (A for open items, B for finished items - the next prune releases them, C owner unknown)`. */
function splitByItem(branches) {
  const n = (state) => branches.filter((b) => b.itemState === state).length;
  const parts = [`${n("open")} for open items`, `${n("finished")} for finished items`];
  if (n("unknown")) parts.push(`${n("unknown")} owner unknown`);
  return ` (${parts.join(", ")})`;
}

export function renderIntegration(d, guards, { diagnostics = false, targets = null } = {}) {
  const cfg = DEFAULTS;
  const ready = d.slices.filter((s) => s.state === "ready");
  const stale = d.slices.filter((s) => s.state === "stale");
  const inFlight = d.slices.filter((s) => s.state === "in-flight");
  const integrated = d.slices.filter((s) => s.state === "integrated");
  const held = d.slices.filter((s) => s.state === "held");
  const liveStrays = d.strays.filter((s) => s.live);
  const out = [];

  const staleUnlanded = stale.filter((s) => s.unlanded > 0);
  out.push(
    `slices   : ${d.slices.length} (${ready.length} ready, ${stale.length} stale, ${inFlight.length} in flight, ${integrated.length} integrated${held.length ? `, ${held.length} held${splitByItem(held)}` : ""})`,
  );
  // The line a session that is about to end must not miss. A ready branch is work nobody replayed; a
  // stale branch with un-landed commits is work whose ONLY copy is that branch (`integrate` refuses it,
  // and `prune` only moves it to `hold/*` once idle). 2026-10-08: thirteen such branches had accumulated, and no status
  // output said so - this is the surfacing half of that fix, the `hold/*` prefix is the other half.
  // Only what a person has to decide: the queue lands a queued branch, and `prune` removes a branch of a
  // finished item and one with nothing un-landed.
  const undecided = (s) => !s.queued && s.itemState !== "finished" && s.unlanded > 0;
  const toLand = ready.filter(undecided);
  const onlyCopy = staleUnlanded.filter(undecided);
  if (toLand.length || onlyCopy.length)
    out.push(
      `attention: ${toLand.length} ready branch(es) not integrated${onlyCopy.length ? `; ${onlyCopy.length} stale branch(es) hold un-landed commits - the branch is the only copy (${onlyCopy.map((s) => s.name).join(", ")})` : ""} - decide each: land it (review it, then \`roadmap queue add\`; a stale base needs its rebase first) or decline it (\`framework hold <slice> --item N\` moves it to ${cfg.holdPrefix}*). The tools do the rest themselves: the queue lands a queued branch and reaps its stopped stack; \`prune\` deletes a landed, squashed or merged branch and those of a verified or closed item, and moves a ${cfg.idleHours} h idle un-landed one to ${cfg.holdPrefix}*`,
    );
  // The other stale class, which `prune` DOES clear: its verdict is `missing.length ? keep : prune` and
  // `missing` filters `git cherry`'s `+` subjects - for a stale branch those are its own commits only,
  // the lineage rows are `-`. Saying nothing about it left the refs to linger (28 of them had, by
  // 2026-10-08); saying "prune keeps them" about it would be false.
  const stalePrunable = stale.filter((s) => s.unlanded === 0);
  const staleReleased = stale.filter((s) => s.unlanded > 0 && s.itemState === "finished");
  if (staleReleased.length)
    out.push(
      `           ${staleReleased.length} stale branch(es) belong to a finished item (${staleReleased.map((s) => `${s.name}: item ${s.item}`).join(", ")}) - the next \`prune\` releases them`,
    );
  if (stalePrunable.length)
    out.push(
      `           ${stalePrunable.length} stale branch(es) carry nothing un-landed (${stalePrunable.map((s) => s.name).join(", ")}) - \`prune\` clears those, so nothing is lost by it; they are ref leftovers, not a deadlock`,
    );
  if (held.length) out.push(`           held: ${held.map((s) => `${s.name} (${s.why})`).join("; ")}`);
  if (stale.length)
    out.push(`           stale: ${stale.map((s) => `${s.name} (${s.why})`).join("; ")}`);
  if (inFlight.length)
    out.push(`           in flight: ${inFlight.map((s) => `${s.name} (${s.why})`).join("; ")}`);
  if (targets)
    out.push(
      `targets  : ${targets.length ? targets.map((t) => `${t.name} (${t.pending} commit(s))`).join(", ") : "(none)"}`,
    );
  out.push(
    `framework: ${cfg.branch} @ ${d.framework.tip} (${d.framework.ahead} ahead, ${d.framework.behind} behind ${cfg.upstream}); bundle ${d.framework.bundle}${d.framework.bundleInSync ? " in sync" : " (an older export)"}; ${d.framework.applies ? "base current" : "upstream has moved on"}`,
    `tree     : ${cfg.tree} @ ${d.tree.branch} ${d.tree.sha}${d.tree.cherryPick ? " - CHERRY-PICK IN PROGRESS" : d.tree.dirty.length ? ` - DIRTY (${d.tree.dirty.length} file(s))` : " (clean)"}`,
    `outer    : ${d.strays.length ? `${d.strays.length} stray write(s), ${liveStrays.length} live-surface${d.strays.some((s) => s.series) ? ", including the bundle publish rewrote" : ""}` : "clean"}`,
    `stacks   : ${d.stackError ? `${cfg.stackSh} list failed: ${d.stackError}` : d.stackRows.filter((r) => r.state === "running").length ? `${d.stackRows.filter((r) => r.state === "running").map((r) => r.slice).join(", ")} running` : "none running"}`,
  );

  if (diagnostics) {
    out.push("", "=== slice branches ===");
    if (!d.slices.length) out.push("  (none - no slice/* branch exists)");
    for (const s of [...ready, ...stale, ...inFlight, ...held, ...integrated]) {
      const tag =
        s.state === "ready"
          ? "ready     "
          : s.state === "stale"
            ? "stale     "
            : s.state === "in-flight"
              ? "in-flight "
              : s.state === "held"
                ? "held      "
                : "integrated";
      out.push(`  ${tag} ${s.name.padEnd(28)} ${s.state === "ready" ? `${s.pending} commit(s) to replay` : s.why}`);
    }
    for (const s of [...ready, ...stale, ...inFlight, ...held]) {
      if (s.pending === 0) continue;
      out.push(`      ${s.name}: ${s.pending} commit(s) to replay`);
      for (const subject of s.subjects.slice(0, cfg.maxSubjects)) out.push(`        + ${subject}`);
      if (s.subjects.length > cfg.maxSubjects)
        out.push(`        … and ${s.subjects.length - cfg.maxSubjects} more`);
    }
    out.push("", "=== what an integrate would replay ===");
    if (!ready.length)
      out.push(
        "  (nothing) - every slice/* branch is in flight, stale or already in bots; a blind `work.sh integrate` would",
        `  still replay *every* branch (and would try the ${inFlight.length} in-flight + ${stale.length} stale branch(es)) - that is the trap.`,
      );
    else
      for (const s of ready)
        out.push(`  ${s.name} (${s.pending} commit(s))${s.subjects[0] ? `: ${s.subjects[0]}` : ""}`);
    if (stale.length)
      out.push(
        `  NOT replayable - a stale base (rebase onto ${cfg.branch} first): ${stale.map((s) => s.name).join(", ")}`,
      );

    out.push("", "=== outer repo (a slice must not touch the live surface) ===");
    if (!d.strays.length) out.push("  clean - `git status --porcelain` is empty");
    else {
      out.push(
        `  live-surface - the live stack's own inputs (configs/*.conf, docker-compose.yml, trinitycore/, local_sql_fixes/{world,characters}/):`,
      );
      if (!liveStrays.length) out.push("    (none)");
      for (const s of liveStrays) out.push(`    ${s.line}`);
      out.push("  other - warned, not blocking (a `git add -A` records commit sweeps these in):");
      const other = d.strays.filter((s) => !s.live);
      if (!other.length) out.push("    (none)");
      for (const s of other) out.push(`    ${s.line}${s.series ? "   (the bundle `publish` rewrites - commit it)" : ""}`);
    }
    out.push(
      "",
      `=== framework (${cfg.bundle.replace("/bots.bundle", "")}) ===`,
      `  branch      : ${cfg.branch} @ ${d.framework.tip} (${cfg.upstream} ${d.framework.upstream}; ${d.framework.ahead} ahead, ${d.framework.behind} behind)`,
      `  bundle      : bots.bundle @ ${d.framework.bundle}${d.framework.bundle === "-" ? " (none exported)" : d.framework.bundleInSync ? " (in sync with the branch)" : ` (an older export; ${cfg.workSh} publish writes a new one)`}`,
      `  preflight   : ${d.framework.appliesLine} (integrity + ancestry: no worktree unless the base moved)`,
      `  stacks      : ${d.stackError ? `${cfg.stackSh} list failed: ${d.stackError}` : d.stackRows.filter((r) => r.state === "running").length ? d.stackRows.filter((r) => r.state === "running").map((r) => `${r.slice} (${r.branch})`).join(", ") : "none running"}`,
    );
  }

  out.push(...wowdb2Section(d.wowdb2, cfg));
  out.push(...bossEventSection(d.bossEvent, cfg));
  out.push(...rotationMigrationSection(d.rotationMigrations, cfg));

  out.push(
    "",
    guards.blockers.length
      ? `verdict  : BLOCKED - ${guards.blockers.length} check(s) failed\n${guards.blockers.map((b) => `  - ${b}`).join("\n")}`
      : `verdict  : ok - ${ready.length} ready branch(es); ${cfg.branch} ${d.framework.behind} commit(s) behind ${cfg.upstream}; ${liveStrays.length ? `${liveStrays.length} live-surface stray write(s)` : "no live-surface strays"}`,
  );
  for (const w of guards.warnings) out.push(`warning  : ${w}`);
  return out;
}

// ---------------------------------------------------------------------------------------------
// branch -> owning item -> lifecycle (the release rule shared by `prune` and the hygiene line)
// ---------------------------------------------------------------------------------------------

/// Lifecycles that end an item's claim on a `hold/*` or `slice/*` branch: the next `prune` deletes it.
export const FINISHED_LIFECYCLES = new Set(["verified", "closed"]);

/**
 * The item number a `slice/*` or `hold/*` branch name encodes, or null: `i1712ab`, `slice-i1078`,
 * `slice-749`, `telogrus529-run9-wip`. The digits are 3-5 long and are preceded by nothing, a lone `i`, or
 * a word of 4+ letters, so `h264-take` and `wcl2-x` yield no number; a hyphen may not precede them, so
 * `rollback-<sha>` never yields a number.
 */
export function itemOfBranch(name, cfg = DEFAULTS) {
  const short = name.startsWith(cfg.holdPrefix)
    ? name.slice(cfg.holdPrefix.length)
    : name.startsWith(cfg.slicePrefix)
      ? name.slice(cfg.slicePrefix.length)
      : name;
  const m = /^(?:slice-)?(?:i|[a-z]{4,})?(\d{3,5})(?!\d)/.exec(short);
  if (!m || /^rollback/.test(short)) return null;
  return Number(m[1]);
}

/**
 * Every item's lifecycle from one `roadmap ids` call (`<num>\t<lifecycle>\tP<n>` per line). Returns
 * `{ map: Map<num, lifecycle[]>, error }`; an unreadable roadmap is an error, never an empty map, so a
 * caller fails closed. `WOW_ROADMAP_CMD` names another executable (a test double).
 */
export function roadmapLifecycles(runner) {
  const cfg = runner.cfg;
  const override = process.env.WOW_ROADMAP_CMD;
  const r = override ? runner.run(override, ["ids"]) : runner.run(`${runner.root}/${cfg.roadmap}`, ["ids"]);
  if (r.code !== 0) return { map: new Map(), error: `roadmap ids failed (${r.err || r.code})` };
  const map = new Map();
  for (const l of lines(r.out)) {
    const [num, lifecycle] = l.split(/\s+/);
    if (!/^\d+$/.test(num ?? "") || !lifecycle) continue;
    map.set(Number(num), [...(map.get(Number(num)) ?? []), lifecycle]);
  }
  if (!map.size) return { map, error: "roadmap ids listed no items" };
  return { map, error: null };
}

/**
 * The merge queue's claims on branches, from `roadmap queue status --json` (the whole history): `names` are the
 * branches it still has to land (`queued`/`landing` rows), `landed` maps a branch to the tip shas it landed.
 * An unreadable queue is an error, so a caller fails closed.
 */
export function queuedBranches(runner) {
  const cfg = runner.cfg;
  const override = process.env.WOW_ROADMAP_CMD;
  const args = ["queue", "status", "--json"];
  const r = override ? runner.run(override, args) : runner.run(`${runner.root}/${cfg.roadmap}`, args);
  const none = (error) => ({ names: new Set(), landed: new Map(), error });
  if (r.code !== 0) return none(`roadmap queue status failed (${r.err || r.code})`);
  try {
    const rows = JSON.parse(r.out);
    const names = new Set(rows.filter((row) => row.state === "queued" || row.state === "landing").map((row) => row.branch));
    const landed = new Map();
    for (const row of rows)
      if (row.state === "landed" && row.sha) landed.set(row.branch, (landed.get(row.branch) ?? new Set()).add(row.sha));
    return { names, landed, error: null };
  } catch {
    return none("roadmap queue status printed no JSON");
  }
}

/** Unix time of the last write of a branch's ref, from its reflog; null when there is no entry to read. */
function refWrittenAt(runner, name) {
  const r = runner.gitc(["log", "-g", "-1", "--date=unix", "--format=%gd", `refs/heads/${name}`, "--"]);
  const at = /@\{(\d+)\}/.exec(r.out);
  return r.code === 0 && at ? Number(at[1]) : null;
}

/// The commit trailer `framework squash` writes: `Squashed-Slice: slice/<name> <sha of its tip>`.
export const SQUASH_TRAILER = "Squashed-Slice";

/** `Map<branch, Set<tip sha>>` of every squash recorded on `bots` or a `slice/*` or `hold/*` branch. */
export function squashedTips(runner) {
  const cfg = runner.cfg;
  const r = runner.gitc(["log", `--grep=^${SQUASH_TRAILER}: `, `--format=%(trailers:key=${SQUASH_TRAILER},valueonly)`,
    cfg.branch, `--branches=${cfg.slicePrefix}*`, `--branches=${cfg.holdPrefix}*`, "--not", cfg.upstream]);
  const tips = new Map();
  for (const l of lines(r.out)) {
    const [name, sha] = l.trim().split(/\s+/);
    if (sha) tips.set(name, (tips.get(name) ?? new Set()).add(sha));
  }
  return tips;
}

/** `{ item, lifecycle, finished, why }` for one branch: `why` is set when the owner cannot be read. */
export function branchOwner(name, roadmap, cfg = DEFAULTS) {
  const item = itemOfBranch(name, cfg);
  if (item === null) return { item: null, lifecycle: null, finished: false, why: "no item number in the branch name" };
  if (roadmap.error) return { item, lifecycle: null, finished: false, why: `item ${item} unreadable (${roadmap.error})` };
  const lifecycles = roadmap.map.get(item);
  if (!lifecycles) return { item, lifecycle: null, finished: false, why: `item ${item} is not in the roadmap` };
  return {
    item,
    lifecycle: lifecycles.join("/"),
    finished: lifecycles.every((l) => FINISHED_LIFECYCLES.has(l)),
    why: "",
  };
}

// ---------------------------------------------------------------------------------------------
// prune snapshot: which `slice/*` branches are delivered, and which stacks nobody owns
// ---------------------------------------------------------------------------------------------

/**
 * Classify every `slice/*` branch with the workflow's own prunability test (the one `wow_prune_slices`
 * documents): a branch is PRUNABLE when it is not checked out in a worktree, no stack the registry calls
 * running owns it, and every commit `git cherry -v bots <branch>` marks `+` has its subject in `bots`'s
 * own log. A branch the merge queue still has to land is kept. A `slice/*` branch with no worktree and no stack
 * is also prunable when its tip is the sha of a `landed` queue row, or, un-landed, when its tip was squashed (a
 * `Squashed-Slice` trailer) or is an ancestor of another slice branch: a squash has a new subject, so neither
 * patch-id nor subject proves such a branch landed. An un-landed one idle for `idleHours` gets the verdict `hold`,
 * or is kept when its item cannot be read. A `slice/*` ref written less than an hour ago (or with no reflog to
 * tell) is kept unless its tip was squashed or landed. Read-only - the tool that acts re-runs this immediately
 * before and deletes by the `sha` reported here.
 */
export async function pruneSnapshot(runner, { idleHours = runner.cfg.idleHours } = {}) {
  const cfg = runner.cfg;
  // The subjects `bots` carries: the integration rewrites a slice commit's sha (and can amend it), so
  // the subject is the stable thing to test a kept branch against.
  const botsLog = runner.gitc(["log", "--format=%s", cfg.branch]);
  if (botsLog.code !== 0)
    return { error: `cannot read \`${cfg.branch}\` (${botsLog.err || botsLog.code})`, snapshot: null };
  const botsSubjects = new Set(lines(botsLog.out));

  const worktrees = worktreesFrom(runner.gitc(["worktree", "list", "--porcelain"]).out);

  const list = runner.run(cfg.stackSh, ["list"]);
  const stackRows = stackRowsFrom(list.out);
  const stackError = list.code === 0 ? null : list.err || `${cfg.stackSh} list exited ${list.code}`;
  // Fail closed: a `list` that failed, or whose table moved, is a registry that cannot be read - and an
  // unreadable registry parses to zero rows, indistinguishable from "no stack is running". Keep every
  // branch rather than delete one whose stack may still be up.
  const stackSuspect = stackTableSuspect(list.out);
  const registryUnknown = stackError
    ? `${cfg.stackSh} list failed (${stackError})`
    : stackSuspect
      ? `${cfg.stackSh} list's STATE column is not where this module reads it`
      : null;

  // `slice/*` and `hold/*`: a `hold/*` branch is deleted only when the item that owns it is finished
  // (`verified`/`closed`); an un-landed `slice/*` of a finished item is released the same way.
  const names = lines(
    runner.gitc(["branch", "--list", `${cfg.slicePrefix}*`, `${cfg.holdPrefix}*`]).out,
  )
    .map((raw) => raw.replace(/^[*+]\s*/, "").trim())
    .filter(Boolean);
  // The same verdict as `git cherry -v bots <branch>`, from the cached per-commit patch-ids
  // `cherryRows` keeps (as `integrationSnapshot` does): a raw `git cherry` re-patch-ids a stale branch's
  // whole divergence on every call. A `hold/*` branch is not tested against `bots`: its release rests on
  // its item alone.
  const sliceNames = names.filter((n) => n.startsWith(cfg.slicePrefix));
  const sliceCherries = new Map(
    cherryRows(runner, cfg.branch, sliceNames).map(cherriesFrom).map((c, i) => [sliceNames[i], c]),
  );
  const roadmap = roadmapLifecycles(runner);
  const queue = queuedBranches(runner);
  const tips = new Map(
    lines(runner.gitc(["for-each-ref", "--format=%(refname:short) %(committerdate:unix) %(objectname)", "refs/heads/slice/"]).out)
      .map((l) => l.split(" "))
      .map(([ref, unix, sha]) => [ref, { unix: Number(unix), sha }]),
  );
  const squashed = squashedTips(runner);
  // Merged into another slice branch: its tip is a strict ancestor of that branch's tip.
  const mergedInto = (name, sha) =>
    lines(runner.gitc(["for-each-ref", "--format=%(refname:short) %(objectname)", `--contains=${sha}`, "refs/heads/slice/"]).out)
      .map((l) => l.split(" "))
      .find(([other, otherSha]) => other !== name && otherSha !== sha)?.[0];
  const idleBefore = Date.now() / 1000 - idleHours * 3600;
  const freshAfter = Date.now() / 1000 - 3600;

  const branches = [];
  for (const name of names) {
    const isHold = name.startsWith(cfg.holdPrefix);
    const short = name.slice((isHold ? cfg.holdPrefix : cfg.slicePrefix).length);
    const worktree = worktrees.get(name) ?? null;
    const row =
      stackRows.find((r) => r.branch === name) ?? stackRows.find((r) => r.slice === short) ?? null;
    const running = row?.state === "running";
    const cherry = sliceCherries.get(name) ?? { pending: 0, subjects: [] };
    const missing = cherry.subjects.filter((subject) => !botsSubjects.has(subject));
    const owner = branchOwner(name, roadmap, cfg);

    const tip = tips.get(name);
    const sha = tip?.sha;
    let why = "";
    let release = false;
    let verdict = "keep";
    if (worktree) why = "checked out in a worktree (a slice in flight)";
    else if (running) why = `stack ${row.slice} is running`;
    else if (registryUnknown) why = `${registryUnknown} - failing closed`;
    else if (queue.names.has(name)) why = "the merge queue still has to land it";
    else if (!isHold && queue.landed.get(name)?.has(sha)) {
      if (row) why = `landed by the merge queue; stack ${row.slice} is still registered`;
      else {
        verdict = "prune";
        why = "landed by the merge queue";
      }
    } else if (owner.finished && (isHold || missing.length)) release = true;
    else if (isHold) why = owner.why ? `held, owner unknown: ${owner.why}` : `held for item ${owner.item} (${owner.lifecycle})`;
    else if (missing.length) {
      why = `pending work: ${missing.slice(0, 2).join(" | ")}`;
      if (tip && !row && !queue.error) {
        const into = mergedInto(name, sha);
        if (squashed.get(name)?.has(sha)) [verdict, why] = ["prune", "squashed into another branch"];
        else if (into) [verdict, why] = ["prune", `merged into ${into}`];
        else if (tip.unix <= idleBefore) {
          if (owner.why) why = `un-landed, idle ${idleHours} h, owner unknown: ${owner.why}`;
          else [verdict, why] = ["hold", `un-landed, idle ${idleHours} h`];
        }
      }
    }

    if (!why) verdict = "prune";
    if (!isHold && verdict !== "keep" && !squashed.get(name)?.has(sha) && !queue.landed.get(name)?.has(sha)) {
      const written = refWrittenAt(runner, name);
      if (written === null || written > freshAfter) {
        verdict = "keep";
        release = false;
        why = written === null ? "no reflog to date its ref" : "its ref was written less than an hour ago";
      }
    }

    branches.push({
      name,
      short,
      sha,
      worktree,
      stack: row ? row.slice : null,
      pending: cherry.pending,
      subjects: cherry.subjects,
      missing: missing.length,
      item: owner.item,
      lifecycle: owner.lifecycle,
      release,
      verdict,
      why,
    });
  }

  const prunable = branches.filter((b) => b.verdict === "prune");
  const holdable = branches.filter((b) => b.verdict === "hold");
  const kept = branches.filter((b) => b.verdict === "keep");
  // Stacks nobody owns: reported, never removed here (an exited container still holds its datadir).
  const stale = stackRows.filter((r) => r.state !== "running").map((r) => `${r.slice} (${r.state})`);

  return {
    error: null,
    snapshot: { branches, prunable, holdable, idleHours, queueError: queue.error, kept, stale, stackRows, stackError, stackSuspect, registryUnknown },
  };
}

export function renderPrune(d, cfg = DEFAULTS) {
  const released = d.prunable.filter((b) => b.release);
  const out = [
    `${d.branches.length} slice/hold branch(es): ${d.prunable.length} prunable (${released.length} released with a finished item), ${d.holdable.length} to hold, ${d.kept.length} kept`,
  ];
  for (const b of d.prunable.slice(0, cfg.maxPruneListed))
    out.push(
      b.release
        ? `  release ${b.name} (item ${b.item} ${b.lifecycle})`
        : b.why
          ? `  prune  ${b.name}: ${b.why}`
          : `  prune  ${b.name}${b.pending ? ` (${b.pending} commit(s), all subjects in ${cfg.branch})` : ` (patch-id-identical to ${cfg.branch})`}`,
    );
  if (d.prunable.length > cfg.maxPruneListed)
    out.push(`  ... and ${d.prunable.length - cfg.maxPruneListed} more`);
  for (const b of d.holdable) out.push(`  hold   ${b.name}: ${b.why}`);
  if (d.queueError) out.push(`  no landed, squashed, merged or idle branch is touched: ${d.queueError}`);
  for (const b of d.kept) out.push(`  keep   ${b.name}: ${b.why}`);
  out.push(
    "",
    d.stackError
      ? `stacks: ${cfg.stackSh} list failed (${d.stackError}) - every slice branch is kept`
      : d.stackSuspect
        ? `stacks: ${cfg.stackSh} list's STATE column is not where it was - every slice branch is kept`
        : d.stale.length
          ? `stacks not running (${cfg.stackSh} rm <name> reaps one): ${d.stale.join(", ")}`
          : "no registered stack is down",
  );
  return out;
}

// ---------------------------------------------------------------------------------------------
// promotion snapshot + guards (the conf scan, the sql scan, the drift triple, the live stack)
// ---------------------------------------------------------------------------------------------

/// The live worldserver's log directory. `logs/` is a runtime symlink that exists only in the main
/// checkout, so a worktree resolves it through the git common dir (the main checkout's .git).
/// `<root>/<rel>` when it exists, else the same path under the main checkout (a worktree has no runtime symlinks).
function mainPath(root, rel) {
  if (existsSync(`${root}/${rel}`)) return `${root}/${rel}`;
  const common = spawnSync("git", ["-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"], { encoding: "utf8" });
  const top = (common.stdout ?? "").trim();
  return top ? `${dirname(top)}/${rel}` : `${root}/${rel}`;
}

/// `health --target live|<slice>`: the one-shot verdict (item 542); exit 1 = unhealthy, 2 = usage.
function runHealth(opts, runner, root, emit) {
  const t = opts.target;
  if (!t || !/^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(t)) {
    process.stderr.write("guards: health needs --target live|<slice>\n");
    return 2;
  }
  if (opts.since && Number.isNaN(Date.parse(opts.since))) {
    process.stderr.write(`guards: --since '${opts.since}' is not a timestamp\n`);
    return 2;
  }
  const live = t === "live";
  const git = (dir, ref) => () => {
    const r = runner.run("git", ["-C", dir, "rev-parse", ref]);
    return r.code === 0 ? r.out.trim() : "";
  };
  const r = healthCheck({
    run: runner.run,
    label: t,
    container: live ? DEFAULTS.live.world : `wow-${t}-worldserver`,
    logsDir: live ? liveLogsDir(root) : mainPath(root, `stacks/active/${t}/logs/worldserver`),
    allowlistFile: `${root}/${DEFAULTS.logAllowlist}`,
    since: opts.since,
    tipName: live ? "bots tip" : "tree HEAD",
    tip: live ? git(mainPath(root, DEFAULTS.tree), `refs/heads/${DEFAULTS.branch}`) : git(mainPath(root, `stacks/active/${t}/tree`), "HEAD"),
  });
  return emit({ op: "health", target: t, verdict: r.ok ? "ok" : "unhealthy", blockers: r.reasons, offenders: r.offenders, notes: r.notes, fields: r.fields, line: r.line }, [r.line], r.ok ? 0 : 1);
}

export function liveLogsDir(root) {
  const here = `${root}/logs/worldserver`;
  if (existsSync(here)) return here;
  const common = spawnSync("git", ["-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"], { encoding: "utf8" });
  const top = (common.stdout ?? "").trim();
  return top ? `${dirname(top)}/logs/worldserver` : here;
}

export async function promotionSnapshot(runner, cfg = runner.cfg) {
  const { run, git, gitc } = runner;
  const head = gitc(["rev-parse", "--abbrev-ref", "HEAD"]);
  if (head.code !== 0)
    return { error: `cannot read the ${cfg.tree}/ checkout (${head.err || head.code})`, snapshot: null };
  const tree = {
    branch: head.out,
    sha: gitc(["rev-parse", "--short=12", "HEAD"]).out,
    dirty: lines(gitc(["status", "--porcelain"]).out),
    // Same stopped-cherry-pick state as `integrationSnapshot`: the image would be built from files that
    // are not `HEAD`, and a clean `git status` does not reveal it.
    cherryPick: gitc(["rev-parse", "--verify", "-q", "CHERRY_PICK_HEAD"]).out.trim(),
  };

  const tip = gitc(["rev-parse", "--short=12", cfg.branch]).out;
  const upstream = gitc(["rev-parse", "--short=12", cfg.upstream]).out;
  const bundleSha = bundleTip(runner);
  const branchSha = gitc(["rev-parse", cfg.branch]).out.trim();
  const check = frameworkCheck(runner, { ref: cfg.upstream, of: "branch" });
  const framework = {
    tip,
    upstream,
    ahead: Number(gitc(["rev-list", "--count", `${cfg.upstream}..${cfg.branch}`]).out || "0"),
    behind: Number(gitc(["rev-list", "--count", `${cfg.branch}..${cfg.upstream}`]).out || "0"),
    bundle: bundleSha ? bundleSha.slice(0, 12) : "-",
    bundleInSync: bundleSha !== "" && bundleSha === branchSha,
    applies: check.integrity && check.tipPresent && check.refKnown && check.current,
    appliesLine: check.integrity && check.tipPresent && check.refKnown && check.current
      ? `${cfg.branch} contains ${cfg.upstream} (${check.ahead} ahead, ${check.behind} behind)`
      : check.reason,
    check,
  };

  // What the image would be built from. `./build-trinitycore.sh --print-plan --json` (the host script;
  // `tools/build/select-source.sh` is the builder-side selection it drives) is the stable contract: one
  // object on stdout, exit 0, no side effects. It carries the authoritative revision,
  // the export's provenance (`bundle`, `bundle_sha256`, `bundle_sync` - informational, never a build
  // gate), the checkout/cache identity and the build arguments. Text parsing went away with it.
  // `dirty`/`bundle_sync` are the resolver's view of things this module also judges itself (and must
  // judge itself: a guard may not depend on the thing it gates).
  const planRun = run(cfg.plansh, ["--print-plan", "--json"]);
  const PLAN_FIELDS = [
    ["mode", "mode"],
    ["source_rev", "source"],
    ["bots_rev", "bots"],
    ["upstream_rev", "upstream"],
    ["bundle", "bundle"],
    ["bundle_sha256", "bundle sha256"],
    ["bundle_sync", "bundle sync"],
    ["dirty", "dirty"],
    ["checkout", "checkout"],
    ["image", "image"],
    ["build_cache", "build cache"],
    ["preflight", "preflight"],
    ["build_type", "build type"],
    ["apply_local_framework", "apply framework"],
  ];
  let planJson = null;
  let plan = [];
  let planError = null;
  try {
    planJson = JSON.parse(planRun.out);
    plan = PLAN_FIELDS.filter(([k]) => planJson[k] !== undefined && planJson[k] !== "").map(
      ([k, label]) => `${label}: ${planJson[k]}`,
    );
  } catch (e) {
    planError = planRun.err || `cannot read ${cfg.plansh} --print-plan --json (exit ${planRun.code})`;
  }

  // The drift triple: the branch tip against the image's banner and the live stack's.
  const img = run("docker", ["run", "--rm", "--entrypoint", "worldserver", cfg.image, "--version"]);
  const live = run("docker", ["exec", cfg.live.world, "/usr/local/bin/worldserver", "--version"]);
  const binaries = {
    image: lines(`${img.out}\n${img.err}`)[0] || `(no banner; docker run exited ${img.code})`,
    live: lines(`${live.out}\n${live.err}`)[0] || `(no banner; docker exec exited ${live.code})`,
  };

  const inspect = run("docker", ["inspect", "-f", INSPECT_FORMAT, cfg.live.world, cfg.live.bnet]);
  const restarts = parseInspect(inspect.out);
  if (!restarts.length) restarts.push({ name: "(docker inspect failed)", count: inspect.err || `exit ${inspect.code}`, created: "", startedAt: "", restartedSinceCreate: false });
  // Restarted since the last promotion? Evidence for a WARNING (item 490) - never a blocker.
  const worldRestart = restarts.find((r) => r.name === cfg.live.world);
  const restartEvidence =
    worldRestart && worldRestart.restartedSinceCreate
      ? restartCause(run, worldRestart, { logFile: resolve(liveLogsDir(runner.root), "Server.log"), container: cfg.live.world })
      : null;

  const ports = [...lines(run("docker", ["port", cfg.live.world]).out), ...lines(run("docker", ["port", cfg.live.bnet]).out)];
  const botsRun = run("docker", ["exec", cfg.live.db, "mysql", ...cfg.dbUser, "-N", "-B", "characters", "-e", "SELECT COUNT(*) FROM characters WHERE online=1"]);
  const bots = botsRun.code === 0 ? botsRun.out : `unreachable (${botsRun.err || `exit ${botsRun.code}`})`;

  const stackList = run(cfg.stackSh, ["list"]);
  const stackRows = stackRowsFrom(stackList.out);
  const stackError = stackList.code === 0 ? null : stackList.err || `${cfg.stackSh} list exited ${stackList.code}`;

  const strays = classifyStrays(git(["status", "--porcelain"]).out, cfg);

  // ---- the missing-live-conf-key scan (the `Missing name …` WARN trap) ----
  const scanned = confKeys(runner);
  const confRun = run("grep", ["-hoE", "^[[:space:]]*[A-Za-z][A-Za-z0-9_.]*[[:space:]]*=", cfg.liveConf, cfg.botsConf, ...extraConfFiles()]);
  const confSet = lines(confRun.out).map((l) => l.trim().replace(/\s*=$/, "")).filter(Boolean);
  const verdict = confScanVerdict(scanned.read, confSet);
  const conf = {
    readKeys: scanned.read.size,
    seriesKeys: scanned.series,
    undocumented: scanned.undocumented,
    confKeys: verdict.confKeys,
    missing: verdict.missing,
    error: scanned.error ?? (confRun.code > 1 ? confRun.err || `grep exited ${confRun.code}` : null),
  };

  // ---- the migration classes (the ONE implementation is tools/sql-migration) ----
  // Order conflicts, duplicate filenames, changed applied files, the subject-file rules, orphaned rows
  // and rename collisions are all decided by `tools/sql-migration/wow-sql-migration check --json` - the
  // same tool an agent or a slice runs standalone. Guards forwards its verdict; the rules are not
  // re-implemented here.
  const mountRun = run("grep", ["-nE", "/home/circleci/project/sql", cfg.composeFile]);
  const sqlMounts = lines(mountRun.out).map((l) => l.trim());

  const sql = { error: null, verdict: "blocked", blockers: [], warnings: [], dbs: [] };
  const sqlRun = run(cfg.python, [
    cfg.sqlMigration, "check", "--json",
    "--tree", cfg.tree, "--local", cfg.localSqlFixes, "--db-container", cfg.live.db,
  ]);
  // Parse FIRST, gate on the document, not on the exit code: on exit 2 (a per-db ledger read failed)
  // the tool still prints its full document, and that document's blockers already carry the per-db
  // failures plus any duplicate findings found alongside. Only an unparseable stdout fails closed.
  try {
    const parsed = JSON.parse(sqlRun.out);
    sql.verdict = parsed.verdict ?? "blocked";
    sql.blockers = parsed.blockers ?? [];
    sql.warnings = parsed.warnings ?? [];
    sql.dbs = (parsed.dbs ?? []).map((s) => ({
      ...s,
      pending: s.pending ?? [],
      orderConflicts: s.orderConflicts ?? [],
      duplicates: s.duplicates ?? [],
      drift: s.drift ?? [],
      archivedDrift: s.archivedDrift ?? [],
      orphans: s.orphans ?? [],
      renameCollisions: s.renameCollisions ?? [],
    }));
  } catch (err) {
    const detail = (sqlRun.err || "").split("\n").filter(Boolean).pop();
    sql.error = detail
      ? `the tool produced no parseable document (${detail})`
      : `unparsable --json output (${err.message})`;
  }

  // ---- the roadmap master (the ONE implementation is tools/roadmap) ----
  // The master is the single roadmap artifact (tool-only; `dump` is its text projection). Since item 721 it
  // lives outside git ($RUNTIME_ROOT/roadmap/items.sqlite; the main checkout's `roadmap/items.sqlite` is a
  // symlink to it): the class runs `tools/roadmap/roadmap check
  // --json`, whose findings mean the master itself is inconsistent (a rank used twice, a dangling
  // depends-on, an unknown vocab term). The class is APPLICABLE only where the tool exists AND resolves a
  // master - `<root>/roadmap/items.sqlite` (checked with --root), else the file `roadmap where` names (a
  // linked worktree reads the shared one) - so a guard fixture, a slice worktree or any tree without the
  // roadmap is not gated on it - and
  // where it is applicable a document that cannot be parsed is a blocker, exactly like the migration
  // class (a gate that did not run must not look like one that passed).
  const roadmap = { applicable: false, verdict: "ok", records: null, findings: [], warnings: [], error: null };
  let rmArgs = null;
  if (existsSync(`${runner.root}/${cfg.roadmap}`)) {
    if (existsSync(`${runner.root}/${cfg.roadmapMaster}`)) rmArgs = ["check", "--json", "--root", runner.root];
    else {
      const where = run(`${runner.root}/${cfg.roadmap}`, ["where"]).out.trim();
      if (where && where.startsWith("/") && existsSync(where)) rmArgs = ["check", "--json"];
    }
  }
  if (rmArgs) {
    roadmap.applicable = true;
    const rmRun = run(`${runner.root}/${cfg.roadmap}`, rmArgs);
    // Parse first, gate on the document, not on the exit code: `check` exits 1 on findings *with* its
    // full document on stdout, and the findings it printed are the whole verdict.
    try {
      const parsed = JSON.parse(rmRun.out);
      roadmap.verdict = parsed.ok === true ? "ok" : "blocked";
      roadmap.records = parsed.records ?? null;
      roadmap.findings = parsed.findings ?? [];
      roadmap.warnings = parsed.warnings ?? [];
    } catch (err) {
      roadmap.verdict = "blocked";
      const detail = (rmRun.err || "").split("\n").filter(Boolean).pop();
      roadmap.error = detail
        ? `the tool produced no parseable document (${detail})`
        : `unparsable --json output (${err.message})`;
    }
  }

  return {
    error: null,
    snapshot: {
      tree,
      framework,
      binaries,
      restarts,
      restartEvidence,
      ports,
      bots,
      stackRows,
      stackError,
      strays,
      conf,
      sql,
      sqlMounts,
      roadmap,
      wowdb2: wowdb2DriftCheck(runner),
      bossEvent: bossEventDriftCheck(runner),
      rotationMigrations: rotationMigrationCheck(runner),
      plan,
      planJson,
      planError,
    },
  };
}

/** The default expression a getter call passes, walked to its matching `)` so a nested default is whole. */
function defaultExpr(content, after) {
  let depth = 1;
  for (let i = after; i < content.length; i++) {
    const ch = content[i];
    if (ch === "(") depth++;
    else if (ch === ")" && --depth === 0) return content.slice(after, i).trim().slice(0, 80);
  }
  return content.slice(after).trim().slice(0, 80);
}

/**
 * The bots conf files a scan reads besides `cfg.botsConf`: the files `WOW_GUARDS_EXTRA_CONF` names (a
 * `:`-separated list; the merge queue passes each companion conf branch's copy so the keys the branch adds
 * count as set before the branch is merged).
 */
function extraConfFiles() {
  return (process.env.WOW_GUARDS_EXTRA_CONF ?? "").split(":").filter(Boolean);
}

/**
 * The tree's own conf template *plus* our own conf file - what an unresolved C++ symbol's value actually
 * is, from the code's own list. The framework's keys left `worldserver.conf.dist` on 2026-09-30
 * (roadmap item 303) and live in `configs/bots.d/bots.conf`, which ConfigMgr reads through the config
 * *directory* (`-cd /configs` -> `LoadAdditionalDir`, `src/server/Main.cpp:212`), so the vocabulary has
 * to read both or every `Bot.*` key loses its documented default. First file wins.
 */
export function confKeys(runner) {
  const cfg = runner.cfg;
  const { gitc } = runner;
  // The scan reads the checkout's src/: it is HEAD's tree only while nothing there is modified or untracked.
  const clean = gitc(["status", "--porcelain", "--", "src"]);
  const id = (rev) => gitc(["rev-parse", "--verify", "-q", rev]).out;
  const key = [
    clean.code === 0 && !clean.out ? "clean" : "",
    id("HEAD:src"), id(`${cfg.branch}:src`), gitc(["merge-base", cfg.upstream, cfg.branch]).out,
    ...fileKeys([cfg.distConf, cfg.botsConf].map((f) => resolve(runner.root, f))), ...fileKeys(extraConfFiles()),
  ];
  const stored = memoized(runner, "conf-keys", key, (v) => v.error === null, () => {
    const found = scanConfKeys(runner);
    return { ...found, read: [...found.read] };
  });
  return { ...stored, read: new Map(stored.read) };
}

function scanConfKeys(runner) {
  const cfg = runner.cfg;
  const { run, gitc } = runner;
  const dist = new Map();
  for (const file of [cfg.distConf, cfg.botsConf, ...extraConfFiles()]) {
    const r = run("grep", ["-hE", "^[A-Za-z][A-Za-z0-9_.]*[[:space:]]*=", file]);
    for (const line of lines(r.out)) {
      const hit = /^\s*([A-Za-z][A-Za-z0-9_.]*)\s*=\s*(.*?)\s*$/.exec(line);
      if (hit && !dist.has(hit[1])) dist.set(hit[1], hit[2]);
    }
  }
  const read = new Map();
  const series = new Set();
  const add = (key, def, site) => {
    const distValue = dist.get(key);
    const defSource = distValue ? "dist" : /^[A-Z][A-Z0-9_]*$/.test(def) ? "symbol" : "literal";
    const entry = read.get(key);
    if (!entry) read.set(key, { key, def: distValue ?? def, defSource, sites: [site] });
    else if (entry.sites.length < 3) entry.sites.push(site);
  };
  // The vocabulary is the branch's own `worldserver.conf.dist`: a dotted literal is a config key when the
  // dist documents it, or when it is in our `Bot.*` namespace. That rule keeps the scan honest both ways -
  // a logger name (`lfg.teleport`), a DB2 file or a DLL is not documented and is not policed, while a
  // documented key this conf lacks is a real per-read WARN. The vocabulary goes *into the pattern* rather
  // than being filtered afterwards: the unfiltered tree sweep is 765 KB of logger and DB2 lines, and what
  // this scan misses it misses silently. `(sv)?` carries the string-view literals; POSIX ERE, so it is a
  // capturing group - `(?:…)` makes GNU grep warn and drop the pattern.
  const callPattern = (key) => `[A-Za-z_][A-Za-z0-9_:<>]*\\(\\s*"${key.replace(/\./g, "\\.")}"\\s*(sv)?\\s*,`;
  const vocabArgs = [...dist.keys()].map((k) => ["-e", callPattern(k)]).flat();
  const ourArgs = ["-e", '[A-Za-z_][A-Za-z0-9_:<>]*\\(\\s*"Bot\\.[A-Za-z0-9_.]+"\\s*(sv)?\\s*,'];
  const callRe = /[A-Za-z_][A-Za-z0-9_:<>]*\(\s*"([A-Za-z][A-Za-z0-9_.]*\.[A-Za-z0-9_.]+)"\s*(sv)?\s*,/g;
  const diffCallRe = /[A-Za-z_][A-Za-z0-9_:<>]*\(\s*"([A-Za-z][A-Za-z0-9_.]*)"\s*(sv)?\s*,/g;

  // Pass one: every dotted literal the current tree passes to a call. No call-name filter: our own helpers
  // wrap the getter (`ConfigSecondsToMs("Bot.Questing.KillTimeout", …)`).
  const r = run("grep", ["-rnE", "--include=*.cpp", "--include=*.h", ...vocabArgs, ...ourArgs, `${cfg.tree}/src`]);
  if (r.code !== 0 && r.code !== 1)
    return { read: new Map(), series: 0, undocumented: [], error: r.err || `grep exited ${r.code}` };
  for (const line of lines(r.out)) {
    const m = /^([^:]+):(\d+):(.+)$/.exec(line);
    if (!m) continue;
    const content = m[3];
    for (const hit of content.matchAll(callRe))
      if (dist.has(hit[1]) || hit[1].startsWith("Bot."))
        add(hit[1], defaultExpr(content, (hit.index ?? 0) + hit[0].length), `${m[1]}:${m[2]}`);
  }

  // Pass two: what the framework branch adds - provenance, plus the one thing the vocabulary cannot see
  // (a commit reading a *new* core key without documenting it in the dist; warned, never refused).
  // Added lines only, and `--unified=0` so each `+` line's own number comes from its hunk header.
  // Scoped to the code tree pass one greps (`${cfg.tree}/src`; the pathspec is relative to the
  // `${cfg.tree}/` repo the run enters with -C). The UNFILTERED range also carries the 20k-file `sql/`
  // churn - 4.4 GB of it, against the 2.3 MB the code half is - which overflowed the runner's 256 MiB
  // buffer: spawnSync returned `status: null`, `code` fell back to 127, and the whole pass was skipped
  // SILENTLY, so `seriesKeys` read 0 and no undocumented key could ever be reported (measured
  // 2026-10-02). And a failure here is now an error, not a silent skip, exactly as in pass one.
  const undocumented = new Set();
  const diff = gitc(["diff", "--unified=0", `${cfg.upstream}...${cfg.branch}`, "--", "src"]);
  if (diff.code === 0) {
    let file = "";
    let lineNo = 0;
    for (const line of lines(diff.out)) {
      if (line.startsWith("+++ b/")) {
        file = line.slice(6);
        continue;
      }
      if (line.startsWith("@@")) {
        const h = /^@@ -\d+(?:,\d+)? \+(\d+)/.exec(line);
        lineNo = h ? Number(h[1]) : 0;
        continue;
      }
      if (!line.startsWith("+")) continue;
      for (const hit of line.matchAll(diffCallRe)) {
        const key = hit[1];
        if (dist.has(key) || key.startsWith("Bot.")) {
          if (!read.has(key)) continue; // no read in the tree = not ours to police any more
        } else {
          if (/^[A-Z][A-Za-z0-9_]*\./.test(key) && !/\.(db2|dll|txt|cmake|com|sql|csv|log)$/i.test(key))
            undocumented.add(key);
          continue;
        }
        series.add(key);
        add(key, defaultExpr(line, (hit.index ?? 0) + hit[0].length), `${file}:${lineNo}`);
      }
      lineNo++;
    }
  }
  return {
    read,
    series: series.size,
    undocumented: [...undocumented].sort(),
    error:
      diff.code === 0
        ? null
        : diff.err || `git diff ${cfg.upstream}...${cfg.branch} -- src exited ${diff.code}`,
  };
}

/** Every reason promoting now would be wrong. */
export function promotionGuards(d, cfg = DEFAULTS) {
  const blockers = [];
  const warnings = [];

  if (d.tree.dirty.length)
    blockers.push(
      `${cfg.tree}/ has ${d.tree.dirty.length} uncommitted change(s) on ${d.tree.branch} (live-surface: the image would be built from a tree that is not a commit) - ${d.tree.dirty
        .slice(0, 3)
        .join(" / ")}${d.tree.dirty.length > 3 ? " / …" : ""}; commit them, then retry`,
    );
  const pick = cherryPickBlocker(d.tree, cfg, "the image would be built from files that are not HEAD");
  if (pick) blockers.push(pick);
  // The migration classes come from `tools/sql-migration` (the one implementation): its blocker strings
  // name the db, the rule and the remedy; its warnings are the re-run risks (a changed applied file, an
  // orphaned row, a rename collision).
  if (d.sql.error)
    blockers.push(
      `the migration check could not run (${cfg.sqlMigration} check --json: ${d.sql.error}) - the id, duplicate-name and edited-applied traps cannot be verified; fix the tool or its input, then retry`,
    );
  for (const b of d.sql.blockers) blockers.push(`migrations: ${b}`);
  for (const w of d.sql.warnings) warnings.push(`migrations: ${w}`);
  // The roadmap class: the master (item 721: the shared runtime file) via `tools/roadmap/roadmap check --json`.
  // Its findings are blockers (a release that cites an inconsistent index is a record defect); its
  // warnings are the legacy import's undated deliveries - one line, not 210.
  if (d.roadmap.applicable) {
    if (d.roadmap.error)
      blockers.push(
        `the roadmap check could not run (${cfg.roadmap} check --json: ${d.roadmap.error}) - the master's consistency cannot be verified; fix the tool or its input, then retry`,
      );
    for (const f of d.roadmap.findings) blockers.push(`roadmap: ${f}`);
    if (d.roadmap.warnings.length)
      warnings.push(
        `roadmap: ${d.roadmap.warnings.length} warning(s), first: ${d.roadmap.warnings[0]}`,
      );
  }
  const liveStrays = d.strays.filter((s) => s.live);
  if (liveStrays.length)
    blockers.push(
      `${liveStrays.length} live-surface stray write(s) in the outer repo (${liveStrays
        .slice(0, 5)
        .map((s) => s.path)
        .join(", ")}${liveStrays.length > 5 ? ", …" : ""}): configs/*.conf, docker-compose.yml and local_sql_fixes/{world,characters}/ (mounted as sql/custom/<db>, which the DBUpdater reads) are the live stack's inputs - commit or revert, then retry`,
    );
  if (d.conf.missing.length)
    blockers.push(
      `${d.conf.missing.length} conf key(s) the code reads are unset in ${cfg.liveConf} (${d.conf.missing
        .slice(0, 3)
        .map((k) => k.key)
        .join(", ")}${d.conf.missing.length > 3 ? ", …" : ""}) - the live worldserver WARNs on every read; add the lines the report prints`,
    );
  if (d.conf.error) blockers.push(`the conf key scan failed (${d.conf.error}) - cannot verify the Missing-name trap`);
  if (!d.sqlMounts.some((l) => l.includes(`./${cfg.tree}/sql:/home/circleci/project/sql`)))
    blockers.push(
      `${cfg.composeFile} does not mount ./${cfg.tree}/sql at /home/circleci/project/sql - the live updater would read the image's stale copy`,
    );

  const wf = wowdb2Finding(d.wowdb2, cfg, true);
  if (wf) (wf[0] === "blocker" ? blockers : warnings).push(wf[1]);
  const bf = bossEventFinding(d.bossEvent, cfg, true);
  if (bf) (bf[0] === "blocker" ? blockers : warnings).push(bf[1]);
  const rf = rotationMigrationFinding(d.rotationMigrations, cfg, true);
  if (rf) (rf[0] === "blocker" ? blockers : warnings).push(rf[1]);

  const other = d.strays.filter((s) => !s.live);
  if (other.length)
    warnings.push(
      `${other.length} other stray write(s) in the outer repo (${other
        .slice(0, 5)
        .map((s) => s.path)
        .join(", ")}${other.length > 5 ? ", …" : ""})${
        other.some((s) => s.series) ? " - including the bundle `publish` rewrites" : ""
      }: not blocking, but a \`git add -A\` records commit will sweep them in if unintended`,
    );
  if (d.conf.undocumented.length)
    warnings.push(
      `${d.conf.undocumented.length} key(s) a patch reads that worldserver.conf.dist does not document (${d.conf.undocumented.slice(0, 6).join(", ")}${d.conf.undocumented.length > 6 ? ", …" : ""}) - the dist is the vocabulary; a convention slip, not a refusal`,
    );
  return { blockers, warnings };
}

export function bannerRev(banner) {
  return /rev\.\s*([0-9a-f]{7,40})/.exec(banner)?.[1] ?? null;
}

export function renderPromotion(d, guards, { diagnostics = false } = {}) {
  const cfg = DEFAULTS;
  const imgRev = bannerRev(d.binaries.image);
  const liveRev = bannerRev(d.binaries.live);
  const same = d.binaries.image === d.binaries.live;
  const liveStrays = d.strays.filter((s) => s.live);
  const sqlDbs = d.sql.dbs ?? [];
  const sqlOrder = sqlDbs.reduce((n, s) => n + s.orderConflicts.length, 0);
  const sqlDup = sqlDbs.reduce((n, s) => n + s.duplicates.length, 0);
  const sqlDrift = sqlDbs.reduce((n, s) => n + s.drift.length, 0);
  const out = [];

  const drift = same
    ? imgRev && imgRev === d.framework.tip
      ? "image == live == branch tip (the live stack runs the committed framework)"
      : "image == live, but neither matches the branch tip - promote would rebuild from the tree"
    : imgRev === d.framework.tip
      ? "DRIFT: the image is the branch tip but the live stack runs something else (a dev-loop artifact)"
      : liveRev === d.framework.tip
        ? "DRIFT: the live stack is the branch tip but the image is not"
        : "DRIFT: image != live, and neither is the branch tip - promote rebuilds both from the tree";

  out.push(
    `framework: ${cfg.branch} @ ${d.framework.tip} (${d.framework.ahead} ahead, ${d.framework.behind} behind ${cfg.upstream}); bundle ${d.framework.bundle}${d.framework.bundleInSync ? " in sync" : " (an older export)"}; ${d.framework.applies ? "base current" : "upstream has moved on"}`,
    `tree     : ${cfg.tree} @ ${d.tree.branch} ${d.tree.sha}${d.tree.cherryPick ? " - CHERRY-PICK IN PROGRESS" : d.tree.dirty.length ? ` - DIRTY (${d.tree.dirty.length} file(s))` : " (clean)"}`,
    `drift    : image ${imgRev ?? "?"} / live ${liveRev ?? "?"} - ${drift}`,
    `hazards  : conf ${d.conf.missing.length} missing key(s)${d.conf.error ? " (scan failed)" : ""}, migrations ${d.sql.error ? `scan FAILED (${d.sql.error})` : `${sqlOrder} order conflict(s), ${sqlDup} duplicate name(s), ${sqlDrift} changed applied file(s)`}, sql mount ${d.sqlMounts.some((l) => l.includes(`./${cfg.tree}/sql:/home/circleci/project/sql`)) ? "ok" : "MISSING"}, ${liveStrays.length} live-surface stray(s)`,
    `roadmap  : ${d.roadmap.applicable ? (d.roadmap.error ? `scan FAILED (${d.roadmap.error})` : `${d.roadmap.records ?? "?"} record(s), ${d.roadmap.findings.length} finding(s), ${d.roadmap.warnings.length} warning(s)`) : "not present in this tree (not gated)"}`,
    `live     : ${d.ports.length ? d.ports.join(" | ") : "NONE published"}; ${d.bots} bot(s) online; RestartCount ${d.restarts.map((r) => `${r.name} ${r.count}`).join(", ")}`,
    `stacks   : ${d.stackError ? `${cfg.stackSh} list failed: ${d.stackError}` : d.stackRows.filter((r) => r.state === "running").length ? `${d.stackRows.filter((r) => r.state === "running").map((r) => r.slice).join(", ")} running (promote does not touch them)` : "none running"}`,
  );
  for (const p of d.plan) out.push(`           ${p}`);
  if (d.planError) out.push(`           plan unavailable: ${d.planError}`);
  out.push(...renderRestartBlock(d.restarts.find((r) => r.name === cfg.live.world), d.restartEvidence).map((l) => l.replace(/^  restarts     :/, "restarts :").replace(/^ {2}(?=\S)/, "")));

  if (diagnostics) {
    out.push(
      "",
      "=== the sql/ mount (the updater reads the branch tree's migrations, not the image's) ===",
    );
    const treeSqlMount = d.sqlMounts.find((l) => l.includes(`./${cfg.tree}/sql:/home/circleci/project/sql`));
    if (treeSqlMount) out.push(`  ok           : ${treeSqlMount.replace(/^\d+:/, "").trim()}`);
    else
      out.push(
        `  MISSING      : ${cfg.composeFile} does not mount ./${cfg.tree}/sql at /home/circleci/project/sql -`,
        "                 the updater would read the image's stale copy and skip branch migrations",
      );
    for (const l of d.sqlMounts.filter((x) => x.includes("/sql/custom/")))
      out.push(`  custom       : ${l.replace(/^\d+:/, "").trim()}`);

    out.push("", "=== outer repo (a slice must not touch the live surface) ===");
    if (!d.strays.length) out.push("  clean - `git status --porcelain` is empty");
    else {
      out.push(
        `  live-surface - the live stack's own inputs (configs/*.conf, docker-compose.yml, trinitycore/, local_sql_fixes/{world,characters}/):`,
      );
      if (!liveStrays.length) out.push("    (none)");
      for (const s of liveStrays) out.push(`    ${s.line}`);
      out.push("  other - warned, not blocking (a `git add -A` records commit sweeps these in):");
      const other = d.strays.filter((s) => !s.live);
      if (!other.length) out.push("    (none)");
      for (const s of other) out.push(`    ${s.line}${s.series ? "   (the bundle `publish` rewrites - commit it)" : ""}`);
    }

    out.push(
      "",
      "=== missing live conf keys (the `Missing name …` WARN trap: the conf is bind-mounted, and",
      "    `ConfigMgr::GetValueDefault` WARNs on *every* read of an unset key) ===",
      `  read by the code : ${d.conf.readKeys} config key(s) - the Bot.* namespace and every key the branch's worldserver.conf.dist documents (${d.conf.seriesKeys} of them came from the framework branch)`,
      `  set in the conf  : ${d.conf.confKeys}`,
    );
    if (d.conf.undocumented.length)
      out.push(
        `  undocumented     : ${d.conf.undocumented.length} key(s) a patch reads that worldserver.conf.dist does not document - warned, not refused: ${d.conf.undocumented.slice(0, 6).join(", ")}${d.conf.undocumented.length > 6 ? ", …" : ""}`,
      );
    if (d.conf.error) out.push(`  scan error       : ${d.conf.error}`);
    if (!d.conf.missing.length) out.push("  missing          : none - every key the code reads is set");
    else {
      out.push(`  missing          : ${d.conf.missing.length} (never written automatically; the lines to add:)`);
      for (const k of d.conf.missing.slice(0, cfg.maxMissingKeys)) {
        out.push(
          `  ${k.key}`,
          `      default  : ${
            k.defSource === "symbol"
              ? `unresolved C++ symbol ${k.def} - take the value from src/server/worldserver/worldserver.conf.dist`
              : `${k.def || "(not read from a literal; check the read site)"}${k.defSource === "dist" ? "   (the dist's own value)" : ""}`
          }`,
          `      read at  : ${k.sites.join(", ")}`,
          `      fix      : add to ${cfg.liveConf}`,
        );
      }
      if (d.conf.missing.length > cfg.maxMissingKeys)
        out.push(`  … and ${d.conf.missing.length - cfg.maxMissingKeys} more`);
      out.push("  lines to add (never written automatically):");
      for (const k of d.conf.missing)
        out.push(
          k.defSource === "symbol"
            ? `  # ${k.key}: the code's default is the C++ symbol ${k.def}, so there is no literal to paste - take the value from ${cfg.distConf} and add "${k.key} = <value>".`
            : `  ${k.key} = ${k.def}`,
        );
    }

    out.push(
      "",
      "=== migrations (the ONE implementation: tools/sql-migration/wow-sql-migration check --json) ===",
    );
    if (d.sql.error) out.push(`  the check could not run: ${d.sql.error}`);
    else if (!sqlDbs.length) out.push("  (no scanned stream directory found)");
    for (const s of sqlDbs) {
      if (s.error) {
        out.push(`  ${s.db.padEnd(11)} ledger unavailable: ${s.error}`);
        continue;
      }
      out.push(
        `  ${s.db.padEnd(11)} ${s.files} file(s), newest applied ${s.newestApplied || "(none)"}`,
        `  ${"".padEnd(11)} pending ${s.pending.length} (applied at boot), order conflicts ${s.orderConflicts.length}${s.orderConflicts.length ? "  <- FLAG" : ""}, duplicate names ${s.duplicates.length}, changed applied ${s.drift.length}, orphans ${s.orphans.length}, archived-changed ${s.archivedDrift.length}`,
      );
      for (const e of s.orderConflicts.slice(0, 10))
        out.push(
          `  ${"".padEnd(11)} FLAG ${e.name} would run after ${e.later} and overwrite its rows in ${e.table} (wow-sql-migration restamp)`,
        );
      for (const dup of s.duplicates.slice(0, 10))
        out.push(`  ${"".padEnd(11)} DUP  ${dup.name} (${dup.paths.join(", ")})`);
      for (const e of s.drift.slice(0, 10))
        out.push(
          `  ${"".padEnd(11)} CHANGED ${e.name} (recorded ${e.recorded.slice(0, 7)}…, file ${e.actual.slice(0, 7)}…) - re-applied at boot`,
        );
    }

    out.push(
      "",
      "=== roadmap (the ONE implementation: tools/roadmap/roadmap check --json) ===",
    );
    if (!d.roadmap.applicable)
      out.push(
        `  not gated: this tree has no ${cfg.roadmap} resolving a master (a guard fixture, a slice worktree)`,
      );
    else if (d.roadmap.error) out.push(`  the check could not run: ${d.roadmap.error}`);
    else if (!d.roadmap.findings.length)
      out.push(
        `  the master holds ${d.roadmap.records ?? "?"} record(s) (${d.roadmap.warnings.length} warning(s), all the legacy import's undated deliveries)`,
      );
    else {
      out.push(
        `  ${d.roadmap.findings.length} finding(s) in ${d.roadmap.records ?? "?"} record(s) - run \`tools/roadmap/roadmap check\`:`,
      );
      for (const f of d.roadmap.findings.slice(0, 10)) out.push(`    ${f}`);
      out.push("    fix: the master is tool-only - `tools/roadmap/roadmap record <key> …` (the check names the field)");
    }

    out.push("", "=== live stack ===");
    const missingPorts = cfg.expectedPorts.filter(
      (p) => !d.ports.some((m) => m.split("->").slice(1).join("->").includes(`:${p}`)),
    );
    out.push(
      `  ports        : ${d.ports.length ? d.ports.join(" | ") : "NONE published (the live stack is the only one that publishes them)"}`,
      `  bots online  : ${d.bots}`,
      `  RestartCount : ${d.restarts.map((r) => `${r.name} ${r.count}`).join(", ")}`,
    );
    if (d.ports.length && missingPorts.length)
      out.push(`  … expected port(s) not published: ${missingPorts.join(", ")} (documented live ports: ${cfg.expectedPorts.join(", ")})`);
    if (d.restarts.some((r) => Number(r.count) > 0))
      out.push("  … a non-zero RestartCount is a container that has already crash-looped - check its log before promoting");
  }

  out.push(...wowdb2Section(d.wowdb2, cfg));
  out.push(...bossEventSection(d.bossEvent, cfg));
  out.push(...rotationMigrationSection(d.rotationMigrations, cfg));

  out.push(
    "",
    guards.blockers.length
      ? `verdict  : BLOCKED - ${guards.blockers.length} check(s) failed\n${guards.blockers.map((b) => `  - ${b}`).join("\n")}`
      : `verdict  : ok - ${cfg.branch} ${d.framework.tip}, ${d.framework.ahead} commit(s) ahead of and ${d.framework.behind} behind ${cfg.upstream}; image ${imgRev ?? "?"} vs live ${liveRev ?? "?"}; no missing conf keys; no migration id/name findings; roadmap ${d.roadmap.applicable ? (d.roadmap.findings.length ? `${d.roadmap.findings.length} finding(s)` : "in sync") : "not present"}; ${liveStrays.length ? `${liveStrays.length} live-surface stray write(s)` : "no live-surface strays"}`,
  );
  for (const w of guards.warnings) out.push(`warning  : ${w}`);
  return out;
}

// ---------------------------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------------------------

const USAGE = `usage: bun framework/lib/guards.mjs <check|integration|prune|promotion> [flags]

  check        [--ref REF] [--of bundle|branch] [--rebase] [--json] [--diagnostics]
  integration  [--check|--targets] [--branches a,b] [--json] [--diagnostics]
  prune        [--idle-hours N] [--json]
  promotion    [--check] [--json] [--diagnostics]

  --root DIR   run against DIR instead of the cwd (fixture tests, worktrees)
  --quiet      print nothing on success (the exit code is the verdict)

Exit codes: 0 ok, 1 blocked, 2 usage, 3 environment.`;

function parseArgs(argv) {
  const opts = { watchSec: DEFAULT_WATCH_SEC, readyTimeoutSec: 240, op: null, target: null, since: "", json: false, diagnostics: false, check: false, targets: false, quiet: false, rebase: false, ref: null, of: null, root: null, branches: [], idleHours: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "check" || a === "integration" || a === "prune" || a === "promotion" || a === "promotion-watch" || a === "health") opts.op = a;
    else if (a === "--json") opts.json = true;
    else if (a === "--diagnostics") opts.diagnostics = true;
    else if (a === "--check") opts.check = true;
    else if (a === "--targets") opts.targets = true;
    else if (a === "--quiet") opts.quiet = true;
    else if (a === "--rebase") opts.rebase = true;
    else if (a === "--ref") opts.ref = argv[++i] ?? null;
    else if (a === "--of") opts.of = argv[++i] ?? null;
    else if (a === "--watch-sec") opts.watchSec = Number(argv[++i]);
    else if (a === "--ready-timeout") opts.readyTimeoutSec = Number(argv[++i]);
    else if (a === "--target") opts.target = argv[++i] ?? null;
    else if (a === "--since") opts.since = argv[++i] ?? "";
    else if (a === "--idle-hours") {
      opts.idleHours = Number(argv[++i]);
      if (!(opts.idleHours >= 0)) return { error: "--idle-hours needs a number of hours" };
    }
    else if (a === "--root") opts.root = argv[++i] ?? null;
    else if (a === "--branches") opts.branches = (argv[++i] ?? "").split(",").map((s) => s.trim()).filter(Boolean);
    else if (a === "--help" || a === "-h") return { help: true };
    else return { error: `unknown argument: ${a}` };
  }
  if (!opts.op) return { error: "no op given" };
  return { opts };
}

/** Resolve `--branches` (or the ready set) to the branches this run would replay. */
export function resolveTargets(d, names, cfg = DEFAULTS) {
  const targets = [];
  const unknown = [];
  if (names.length) {
    for (const raw of names) {
      // `hold/<name>` is accepted as written - naming it IS the override that replays a held branch.
      const full =
        raw.startsWith(cfg.slicePrefix) || raw.startsWith(cfg.holdPrefix) ? raw : `${cfg.slicePrefix}${raw}`;
      const found = d.slices.find((s) => s.name === raw || s.name === full);
      if (found) targets.push(found);
      else unknown.push(raw);
    }
  } else for (const s of d.slices) if (s.state === "ready") targets.push(s);
  return { targets, unknown };
}

async function main(argv) {
  const parsed = parseArgs(argv);
  if (parsed.help) {
    process.stdout.write(`${USAGE}\n`);
    return 0;
  }
  if (parsed.error) {
    process.stderr.write(`guards: ${parsed.error}\n${USAGE}\n`);
    return 2;
  }
  const opts = parsed.opts;
  const root = opts.root ? opts.root : process.cwd();
  if (!existsSync(root) || !statSync(root).isDirectory()) {
    process.stderr.write(`guards: --root ${root} is not a directory\n`);
    return 2;
  }
  const runner = makeRunner(root, DEFAULTS);
  // Liveness, ALWAYS, on stderr (even under `--quiet`) and in EVERY mode, `--targets` included: a caller
  // can then prove the module actually ran, so "nothing to do" (empty stdout, exit 0) cannot be confused
  // with "the gate never fired" (also empty stdout, exit 0 - which is what a CLI entry check that did not
  // fire, or an import-time crash, produces). That fail-open is the one `invokedAsProgram` hardens
  // against, and `guards_ran` in framework/work.sh is the consumer of this line.
  const liveness = (payload, code) => {
    const n = payload.blockers ? payload.blockers.length : code === 0 ? 0 : 1;
    const targets = Array.isArray(payload.targets) ? ` targets=${payload.targets.length}` : "";
    process.stderr.write(
      `guards: ${payload.op} verdict=${code === 0 ? "ok" : "blocked"} blockers=${n}${targets}\n`,
    );
    if (code !== 0)
      process.stderr.write(
        `guards: ${payload.verdict === "blocked" || payload.refused ? "blocked" : "failed"} - ${(payload.blockers ?? [payload.reason]).join("; ")}\n`,
      );
  };
  const emit = (payload, text, code) => {
    // `--json` carries the rendered report too, so an adapter gets the text and the structure from ONE
    // scan (the agent tools render `report` and keep the rest as their tool details).
    const body = { ...payload, report: text };
    if (opts.json) process.stdout.write(`${JSON.stringify(body, null, 2)}\n`);
    else if (!(opts.quiet && code === 0)) process.stdout.write(`${text.join("\n")}\n`);
    liveness(payload, code);
    return code;
  };

  if (opts.op === "check") {
    const check = frameworkCheck(runner, {
      ref: opts.ref ?? DEFAULTS.upstream,
      of: opts.of ?? "bundle",
      rebase: opts.rebase,
    });
    const ok = check.integrity && check.tipPresent && check.refKnown && check.current;
    const text = renderFrameworkCheck(check);
    return emit(
      {
        op: "check",
        verdict: ok ? "ok" : "blocked",
        ref: check.ref,
        bundle: check.bundle,
        tip: check.tip,
        tipShort: check.tipShort,
        current: check.current,
        ahead: check.ahead,
        behind: check.behind,
        rebase: check.rebase,
        reason: check.reason,
        commands: runner.commands,
      },
      text,
      ok ? 0 : 1,
    );
  }

  if (opts.op === "integration") {
    const gathered = await integrationSnapshot(runner, { only: opts.targets ? opts.branches : [] });
    if (gathered.error) {
      process.stderr.write(`guards: ${gathered.error}\n`);
      return 3;
    }
    const d = gathered.snapshot;
    const { targets, unknown } = resolveTargets(d, opts.branches);
    // What the replay would ADD, read from the targets' own range - the last piece `integrationGuards`
    // needs and the only one that costs a git call, so it is asked only about what would be replayed.
    annotateTreeAdds(runner, targets);
    // The per-branch refusals (dirty worktree, in-flight, already integrated) apply to the RESOLVED
    // TARGETS in every mode, including `--targets` - that is the gate `work.sh integrate` runs before it
    // cherry-picks, so passing an empty list here would leave the documented CHERRY_PICK_HEAD trap open
    // on exactly the path that mutates. (A no-argument run resolves to the ready branches, for which
    // those refusals are vacuous; a named run is where they bite.)
    const guards = integrationGuards(d, targets);
    for (const u of unknown) guards.blockers.push(`no such branch: ${u} (run \`integration --check\` for the list)`);

    if (opts.targets) {
      // Machine-readable target list for `framework/work.sh integrate`: one name per line, and NOTHING on
      // stdout when the run must not proceed - so a consumer that reads the list cannot act on a refusal
      // even if it ignores the exit code. The reasons go to stderr (with the report).
      const code = guards.blockers.length ? 1 : 0;
      if (!opts.quiet && code === 0) for (const t of targets) process.stdout.write(`${t.name}\n`);
      if (code !== 0) {
        process.stderr.write(
          `guards: refusing to integrate\n${guards.blockers.map((b) => `  - ${b}`).join("\n")}\n`,
        );
        if (!opts.quiet) process.stderr.write(`${[...renderIntegration(d, guards, { targets })].join("\n")}\n`);
      } else {
        // The success path writes nothing but the liveness line, so `work.sh integrate` would print its
        // "Nothing to integrate" over a tree full of stale branches - the silent skip this workflow exists
        // to prevent. A warning, not a refusal: every slice branch goes stale on an upstream rebase of
        // `bots`, and a routinely-true refusal gets worked around (the guards module's own rule).
        const staleNow = d.slices.filter((s) => s.state === "stale");
        if (staleNow.length)
          process.stderr.write(
            `guards: warning: ${staleNow.length} slice branch(es) have a stale base (cut before a rebase of ${DEFAULTS.branch}) and cannot be replayed until rebased onto it: ${staleNow
              .map((s) => s.name)
              .join(", ")}\n`,
          );
      }
      // This mode returns without `emit`, so it has to announce itself: `work.sh integrate` refuses to
      // read the (possibly empty) list unless this line proves the gate ran. Without it a module that
      // loaded but never executed - and an honest "nothing to integrate" - are the same empty, exit-0
      // output, and the integrator fails closed on every run (2026-09-30: it did).
      liveness({ op: "integration", verdict: code === 0 ? "ok" : "blocked", blockers: guards.blockers, targets: targets.map((t) => t.name) }, code);
      return code;
    }

    // A plain report always exits 0 and states its verdict in the body; only the check/targets forms are
    // strict - those are what a mutating path gates on.
    const text = renderIntegration(d, guards, { diagnostics: opts.diagnostics, targets });
    return emit(
      {
        op: "integration",
        verdict: guards.blockers.length ? "blocked" : "ok",
        blockers: guards.blockers,
        warnings: guards.warnings,
        targets: targets.map((t) => t.name),
        unknown,
        ready: d.slices.filter((s) => s.state === "ready").map((s) => s.name),
        stale: d.slices.filter((s) => s.state === "stale").map((s) => `${s.name}: ${s.why}`),
        inFlight: d.slices.filter((s) => s.state === "in-flight").map((s) => `${s.name}: ${s.why}`),
        held: d.slices.filter((s) => s.state === "held").map((s) => s.name),
        integrated: d.slices.filter((s) => s.state === "integrated").map((s) => s.name),
        slices: d.slices,
        framework: d.framework,
        tree: d.tree,
        strays: d.strays.map((s) => s.line),
        liveStrays: d.strays.filter((s) => s.live).map((s) => s.path),
        stackRows: d.stackRows,
        commands: runner.commands,
      },
      text,
      guards.blockers.length && opts.check ? 1 : 0,
    );
  }

  if (opts.op === "prune") {
    const gathered = await pruneSnapshot(runner, opts.idleHours === null ? {} : { idleHours: opts.idleHours });
    if (gathered.error) {
      process.stderr.write(`guards: ${gathered.error}\n`);
      return 3;
    }
    const d = gathered.snapshot;
    const warnings = d.registryUnknown
      ? [`${d.registryUnknown} - refusing to call any slice branch prunable (fail closed)`]
      : [];
    // Read-only: a plain report, so it always exits 0 (the only strict forms are `--check`/`--targets`).
    const text = renderPrune(d);
    return emit(
      {
        op: "prune",
        verdict: "ok",
        blockers: [],
        warnings,
        branches: d.branches,
        prunable: d.prunable.map((b) => b.name),
        holdable: d.holdable.map((b) => b.name),
        released: d.prunable.filter((b) => b.release).map((b) => `${b.name}: item ${b.item} ${b.lifecycle}`),
        kept: d.kept.map((b) => `${b.name}: ${b.why}`),
        stale: d.stale,
        stackRows: d.stackRows,
        stackError: d.stackError,
        stackSuspect: d.stackSuspect,
        registryUnknown: d.registryUnknown,
        commands: runner.commands,
      },
      text,
      0,
    );
  }

  if (opts.op === "promotion") {
    const gathered = await promotionSnapshot(runner);
    if (gathered.error) {
      process.stderr.write(`guards: ${gathered.error}\n`);
      return 3;
    }
    const d = gathered.snapshot;
    const guards = promotionGuards(d);
    const text = renderPromotion(d, guards, { diagnostics: opts.diagnostics });
    return emit(
      {
        op: "promotion",
        verdict: guards.blockers.length ? "blocked" : "ok",
        blockers: guards.blockers,
        warnings: guards.warnings,
        drift: {
          tip: d.framework.tip,
          image: bannerRev(d.binaries.image),
          live: bannerRev(d.binaries.live),
          inSync: d.binaries.image === d.binaries.live,
        },
        framework: d.framework,
        tree: d.tree,
        binaries: d.binaries,
        ports: d.ports,
        restarts: d.restarts,
        restartEvidence: d.restartEvidence,
        bots: d.bots,
        missingConfKeys: d.conf.missing,
        conf: d.conf,
        sql: d.sql,
        sqlMounts: d.sqlMounts,
        roadmap: d.roadmap,
        plan: d.plan,
        planJson: d.planJson,
        planError: d.planError,
        strays: d.strays.map((s) => s.line),
        liveStrays: d.strays.filter((s) => s.live).map((s) => s.path),
        stackRows: d.stackRows,
        commands: runner.commands,
      },
      text,
      guards.blockers.length && opts.check ? 1 : 0,
    );
  }

  if (opts.op === "promotion-watch") {
    // The post-promotion watch (item 490): the SAME implementation `wow_promotion` runs after the re-stand.
    const allowlistFile = `${root}/${DEFAULTS.logAllowlist}`;
    const r = await watchLive({
      run: runner.run,
      container: DEFAULTS.live.world,
      logsDir: liveLogsDir(root),
      allowlistFile,
      watchSec: opts.watchSec,
      readyTimeoutSec: opts.readyTimeoutSec,
      readiness: (sec) =>
        runner.run("bash", ["-c", 'source tools/stack/readiness.sh && wait_for_marker "$1" "$2" "$3"', "_", DEFAULTS.live.world, READY_MARKER, String(sec)]).code === 0,
    });
    let healthLine = "";
    try {
      healthLine = healthCheck({
        run: runner.run, label: "live", container: DEFAULTS.live.world, logsDir: liveLogsDir(root), allowlistFile,
        tipName: "bots tip",
        tip: () => { const g = runner.run("git", ["-C", mainPath(root, DEFAULTS.tree), "rev-parse", `refs/heads/${DEFAULTS.branch}`]); return g.code === 0 ? g.out.trim() : ""; },
      }).line;
    } catch (e) {
      healthLine = `health live: skipped (${e.message})`;
    }
    return emit(
      { op: "promotion-watch", verdict: r.ok ? "ok" : "blocked", blockers: r.reasons, offenders: r.offenders, notes: r.notes, stats: r.stats, health: healthLine },
      [...renderWatch(r), healthLine],
      r.ok ? 0 : 1,
    );
  }

  if (opts.op === "health") return runHealth(opts, runner, root, emit);

  process.stderr.write(`guards: unknown op '${opts.op}'\n${USAGE}\n`);
  return 2;
}

/**
 * Was this module started as a program (rather than imported)? The comparison must be URL- and
 * realpath-safe: a plain `file://${process.argv[1]}` template never matches when the path contains a
 * space, `%` or `#` (percent-encoded in `import.meta.url`), when the module is reached through a
 * symlink, or on a non-ASCII path - and in that case `main()` never runs, nothing is printed and the
 * process exits 0, i.e. **every gate fails open**. Both sides therefore go through realpath + URL
 * encoding. Importing the module still executes nothing (the CLI is behind this check).
 */
function invokedAsProgram() {
  const argv1 = process.argv[1];
  if (!argv1) return false;
  try {
    const self = pathToFileURL(realpathSync(fileURLToPath(import.meta.url))).href;
    return pathToFileURL(realpathSync(argv1)).href === self;
  } catch {
    return false;
  }
}

if (invokedAsProgram()) {
  process.exitCode = await main(process.argv.slice(2));
}

export default { main, DEFAULTS, frameworkCheck, integrationSnapshot, pruneSnapshot, promotionSnapshot, integrationGuards, promotionGuards, renderIntegration, renderPrune, renderPromotion, renderFrameworkCheck, isRawWindow, topLevelStrays, annotateTreeAdds };
