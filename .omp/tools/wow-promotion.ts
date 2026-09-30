/**
 * wow-promotion - rebuild the local image from the branch tree and re-stand the live stack
 * (`local_sql_fixes/cpp/work.sh promote`), with the preflight that makes it trustworthy.
 *
 * `promote` is the only sanctioned way to put the published framework in front of a game client:
 * `update-trinitycore.sh` fast-forwards upstream, `dev-loop.sh` deploys into a *slice*, and
 * `docker compose up -d --force-recreate worldserver` alone silently restores the *image's*
 * binaries (that half state - image older than the tree, live binary a dev-loop artifact - is
 * exactly what `--version` banners disagree about). This tool reports before it changes anything,
 * and refuses to run the rebuild/re-stand while a check fails. Each check is a failure this
 * repository has already paid for:
 *
 *   * **the drift triple** (branch tip / image binary / live binary) - so "is the live stack
 *     running what `bots` says?" is one screen, not three commands;
 *   * **the missing-live-conf-key scan** - `configs/worldserver.conf` is bind-mounted into the live
 *     worldserver, and a key the code reads but the conf does not set floods `Missing name …` WARNs
 *     *per read* (`ConfigMgr::GetValueDefault`, unthrottled). `Bot.Dungeon.EndingSeconds` was read
 *     every ending-phase tick and absent on 2026-09-29; `Death.DungeonReviveAtEntrance` (patch 0214,
 *     read in `Player::RepopAtGraveyard`) came from the framework and is a `Death.*` key, so a `Bot.*`
 *     sweep could not see it. The vocabulary is the branch's *own* `worldserver.conf.dist` - a dotted
 *     literal is a config key when the dist documents it or it is in our `Bot.*` namespace - so a
 *     logger name, a DB2 file or a DLL is not policed, while a documented key the conf lacks is a
 *     real WARN and refuses. Every key the framework branch adds is scanned too, any prefix, from the
 *     diffs' *added* lines only (a `-`/context line still carries the literal, and a key a later
 *     patch dropped must not be tracked as read). Defaults resolve against that same dist, and a key
 *     whose default is a C++ symbol is reported as unresolved rather than as a value to paste
 *     (pasting the symbol `atoi`s to 0). This scan never edits the conf; it prints the lines;
 *   * **the `sql/updates` id scan** - a migration id that is not newer than the newest applied row
 *     in that database is **skipped silently**, and if the new binary prepares a statement using
 *     its column the worldserver crash-loops (`Could not prepare statements of the Character
 *     database` / `Unknown column …`). Both the live stack and a slice must mount the branch
 *     tree's `sql/` (`./trinitycore/sql:/home/circleci/project/sql:ro`), or the updater reads the
 *     image's stale copy - so the mount is checked too. The scan covers `sql/updates/<db>/master`
 *     *and* the custom mounts (`local_sql_fixes/<db>` → `sql/custom/<db>`), because item 122's
 *     clashing `2026_09_27_01` id lived in the latter;
 *   * **a stray write on the live surface** - the outer repo's `git status --porcelain` is split by
 *     class: `configs/*.conf` (bind-mounted into the live worldserver), `docker-compose.yml`,
 *     `local_sql_fixes/{world,characters}/` (bind-mounted as `sql/custom/<db>`, which the
 *     DBUpdater reads; *not* `local_sql_fixes/cpp/`, the framework bundle lives) and
 *     `trinitycore/` (what the build reads) are **live-surface** and block, because a slice agent
 *     wrote its `Bot.Dungeon.Wipe*` keys into the live conf on 2026-09-29 and a `git add -A` records
 *     commit swept them in. A new tool file, a doc edit, a scratch file or the bundle `publish` just
 *     rewrote is **warned** loudly instead - a working session always has those, and refusing on a
 *     routinely-true condition is a refusal that gets worked around;
 *   * **a framework bundle that does not replay onto origin/master**, and the live stack's own ports/bots/
 *     `RestartCount` - a crash-looping container is visible as a climbing count, and a promotion
 *     must not add to it.
 *
 *   op=report (default)   every check, nothing written
 *   op=check              the same checks, with a verdict line
 *   op=promote           run the checks, refuse if any failed, then `work.sh promote` and verify
 *
 * Building the image is minutes and re-standing the live stack logs every live bot out, so this
 * tool is report-by-default: the rebuild happens only for `op=promote`, and only after the checks
 * pass. A running slice stack is reported (promote does not touch it - slices run their own
 * binaries), and the ports are compared before/after so "the live stack is the only one publishing
 * ports" is verifiable from the transcript.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const SERIES_DIR = "local_sql_fixes/cpp";
const UPSTREAM = "origin/master";
const TREE = "trinitycore";
const LIVE_WORLDSERVER = "wowmidnight-worldserver";
const LIVE_BNETSERVER = "wowmidnight-bnetserver";
const LIVE_DB = "wowmidnight-db";
const DB_USER = ["-uroot", "-ptrinitycore"];
const IMAGE = "trinitycore/trinitycore:local";
/// The ports the live stack is documented to publish (AGENTS.md; the AzerothCore stack keeps the
/// upstream ones), so a promotion that silently drops them is visible.
const EXPECTED_PORTS = ["1119", "8181", "8185", "8086"];

/// `./stack.sh list`'s STATE column (its header row and its trailing `template:` line are not rows).
const STACK_STATES: Record<string, true> = {
  running: true,
  exited: true,
  created: true,
  paused: true,
  restarting: true,
  removing: true,
  dead: true,
  stopped: true,
};

type Run = { code: number; out: string; err: string };
type Tree = { branch: string; sha: string; dirty: string[] };
type Framework = {
  tip: string;
  upstream: string;
  ahead: number;
  behind: number;
  /** the published bundle's `bots` sha (12 chars), or "-" when the file is absent */
  bundle: string;
  /** the bundle names the same commit as the local branch */
  bundleInSync: boolean;
  applies: boolean;
  appliesLine: string;
};
type Binaries = { image: string; live: string };
type Failure = { name: string; count: string };
type StackRow = { slice: string; branch: string; state: string };
type Stray = { code: string; path: string; line: string; series: boolean; live: boolean };
type KeyMiss = { key: string; def: string; defSource: "dist" | "literal" | "symbol"; sites: string[] };
type ConfScan = {
  readKeys: number;
  seriesKeys: number;
  undocumented: string[];
  confKeys: number;
  missing: KeyMiss[];
  error: string | null;
};
type SqlScan = {
  db: string;
  source: string; // `sql/updates/<db>/master` or `local_sql_fixes/<db> (sql/custom/<db>)`
  files: number;
  newest: string;
  pendingNewer: number;
  stale: string[]; // pending ids that are NOT newer than the newest applied row - the trap
  error: string | null;
};

/// Everything the three ops render: the tree, the framework, the live stack, the two scans.
type Snapshot = {
  tree: Tree;
  framework: Framework;
  binaries: Binaries;
  restarts: Failure[];
  ports: string[];
  bots: string;
  stackRows: StackRow[];
  stackError: string | null;
  strays: Stray[];
  conf: ConfScan;
  sql: SqlScan[];
  sqlMounts: string[];
  plan: string[];
  scriptCheck: string;
};

type SnapshotResult = { snapshot: Snapshot; error: null } | { snapshot: null; error: string };

const factory: CustomToolFactory = (pi) => {
  // Every command the tool runs is printed, once, so a step can be reproduced by hand.
  const commands: string[] = [];
  const seen = new Set<string>();

  async function exec(file: string, args: string[], signal?: AbortSignal, cwd?: string): Promise<Run> {
    const cmd = [file, ...args]
      .map((a) => (/^[A-Za-z0-9_@%+=:,./-]+$/.test(a) ? a : `'${a.replace(/'/g, `'\\''`)}'`))
      .join(" ");
    if (!seen.has(cmd)) {
      seen.add(cmd);
      commands.push(cmd);
    }
    const r = await pi.exec(file, args, { cwd: cwd ?? pi.cwd, signal });
    return { code: r.code, out: (r.stdout ?? "").trimEnd(), err: (r.stderr ?? "").trim() };
  }

  const gitc = (args: string[], signal?: AbortSignal) => exec("git", ["-C", TREE, ...args], signal);

  /** `mysql -N -B` inside the live db container; a warning on stderr is not an error. */
  const mysqlOut = async (db: string, sql: string, signal?: AbortSignal) =>
    exec("docker", ["exec", LIVE_DB, "mysql", ...DB_USER, "-N", "-B", db, "-e", sql], signal);

  /** The default expression a getter call passes, walked to its matching `)` so a nested
      `Clamp(int32(X), 0, 300)` default is taken whole, not cut at the first paren. */
  function defaultExpr(content: string, after: number): string {
    let depth = 1;
    for (let i = after; i < content.length; i++) {
      const ch = content[i];
      if (ch === "(") depth++;
      else if (ch === ")" && --depth === 0) return content.slice(after, i).trim().slice(0, 80);
    }
    return content.slice(after).trim().slice(0, 80);
  }

  /** The tree's own conf template *plus* our own conf file - what an unresolved C++ symbol's value
      actually is, from the code's own list. The framework's keys left `worldserver.conf.dist` on
      2026-09-30 (roadmap item 303) and live in `configs/bots.conf`, which ConfigMgr reads through the
      config *directory* (`-cd /configs` -> `LoadAdditionalDir`, `src/server/Main.cpp:212`), so the
      vocabulary has to read both or every `Bot.*` key loses its documented default. First file wins. */
  async function distDefaults(signal?: AbortSignal): Promise<Map<string, string>> {
    const map = new Map<string, string>();
    for (const file of [`${TREE}/src/server/worldserver/worldserver.conf.dist`, "configs/bots.d/bots.conf"]) {
      const r = await exec("grep", ["-hE", "^[A-Za-z][A-Za-z0-9_.]*[[:space:]]*=", file], signal);
      for (const line of r.out.split("\n")) {
        const hit = /^\s*([A-Za-z][A-Za-z0-9_.]*)\s*=\s*(.*?)\s*$/.exec(line);
        if (hit && !map.has(hit[1]!)) map.set(hit[1]!, hit[2]!);
      }
    }
    return map;
  }

  /**
   * Every config key the code reads, with its default and read site: the `Bot.*` sweep over the tree
   * *plus* every key the framework branch reads, whatever its prefix.
   *
   * The framework half exists because a key we add is ours to set no matter what it is called.
   * `Death.DungeonReviveAtEntrance` (patch 0214, read in `Player::RepopAtGraveyard` and by a bot's
   * own recovery) is a core `Death.*` key, so the `Bot.*` sweep could not see it and the live conf
   * shipped without it - exactly the `Missing name …` flood this scan exists to prevent.
   *
   * The default is the *dist's* value when the key is documented there. Our own keys' call-site
   * defaults are C++ symbols (`BOT_DUNGEON_WIPE_DEATHS`), and printing one as the value to paste is
   * how a `Bot.Dungeon.WipeDeaths = 0` gets written by hand (`ConfigMgr` `atoi`s it to 0).
   */
  async function confKeys(
    signal?: AbortSignal,
  ): Promise<{ read: Map<string, KeyMiss>; series: number; undocumented: string[]; error: string | null }> {
    const dist = await distDefaults(signal);
    const read = new Map<string, KeyMiss>();
    const series = new Set<string>();
    const add = (key: string, def: string, site: string) => {
      const distValue = dist.get(key);
      const defSource: KeyMiss["defSource"] = distValue ? "dist" : /^[A-Z][A-Z0-9_]*$/.test(def) ? "symbol" : "literal";
      const entry = read.get(key);
      if (!entry) read.set(key, { key, def: distValue ?? def, defSource, sites: [site] });
      else if (entry.sites.length < 3) entry.sites.push(site);
    };
    // The vocabulary is the branch's own `worldserver.conf.dist`: a dotted literal is a config key
    // when the dist documents it, or when it is in our `Bot.*` namespace. That single rule keeps the
    // scan honest both ways - a logger name (`lfg.teleport`), a DB2 file or a DLL is not documented
    // and is not policed, while a documented key this conf lacks is a real per-read WARN.
    //
    // The vocabulary goes *into the pattern* rather than being filtered afterwards: the unfiltered
    // tree sweep is 765 KB of logger and DB2 lines, and what this scan misses it misses silently.
    // The `(sv)?` group carries the literals that are string views (`GetIntDefault("DBC.Locale"sv, 0)`)
    // - POSIX ERE, so it is a *capturing* group: `(?:…)` makes GNU grep warn and drop the pattern.
    const callPattern = (key: string) =>
      `[A-Za-z_][A-Za-z0-9_:<>]*\\(\\s*"${key.replace(/\./g, "\\.")}"\\s*(sv)?\\s*,`;
    const vocabArgs = [...dist.keys()].map((k) => ["-e", callPattern(k)]).flat();
    // A `Bot.*` literal is ours whether or not the dist documents it yet, so this one is a *raw*
    // pattern: run through `callPattern` its own `\.` would be escaped again and match nothing.
    const ourArgs = ["-e", '[A-Za-z_][A-Za-z0-9_:<>]*\\(\\s*"Bot\\.[A-Za-z0-9_.]+"\\s*(sv)?\\s*,'];
    const callRe = /[A-Za-z_][A-Za-z0-9_:<>]*\(\s*"([A-Za-z][A-Za-z0-9_.]*\.[A-Za-z0-9_.]+)"\s*(sv)?\s*,/g;
    // Pass two walks a diff rather than grep's file:line, so it needs the undotted shape too: a
    // documented core key (`MaxPingTime`) is dotted-or-not, and the guards below decide what counts.
    const diffCallRe = /[A-Za-z_][A-Za-z0-9_:<>]*\(\s*"([A-Za-z][A-Za-z0-9_.]*)"\s*(sv)?\s*,/g;

    // Pass one: every dotted literal the current tree passes to a call. No call-name filter: our own
    // helpers wrap the getter (`ConfigSecondsToMs("Bot.Questing.KillTimeout", …)`), and a
    // getter-name-restricted pattern silently drops those six keys.
    const r = await exec(
      "grep",
      ["-rnE", "--include=*.cpp", "--include=*.h", ...vocabArgs, ...ourArgs, `${TREE}/src`],
      signal,
    );
    if (r.code !== 0 && r.code !== 1)
      return { read: new Map(), series: 0, undocumented: [], error: r.err || `grep exited ${r.code}` };
    for (const line of r.out.split("\n")) {
      const m = /^([^:]+):(\d+):(.+)$/.exec(line);
      if (!m) continue;
      const content = m[3]!;
      for (const hit of content.matchAll(callRe))
        if (dist.has(hit[1]!) || hit[1]!.startsWith("Bot."))
          add(hit[1]!, defaultExpr(content, (hit.index ?? 0) + hit[0].length), `${m[1]!}:${m[2]!}`);
    }

    // Pass two: what the framework branch adds. This is *provenance*, not coverage - the tree is
    // checked out as the branch (or built with the bundle fetched), so a key a branch commit reads
    // is a key the tree reads, and pass one already has it (with its site and default). What this
    // adds is which of our keys came from the framework, and the one thing the vocabulary cannot
    // see: a commit reading a *new* core key without documenting it in the dist. That is warned
    // about, never refused (the dist entry is the project's own convention), because the vocabulary
    // is what keeps logger names and DB2 files out.
    //
    // Added lines only: a `-`/context line carries the literal too, and the *refusal* rule - the tree
    // still reads it - is what makes a key one commit added and a later one removed invisible either
    // way. `--unified=0` is what makes each `+` line's own number derivable from its hunk header, so
    // the site label can be `path:line` exactly as the tree sweep's is.
    const undocumented = new Set<string>();
    const diff = await gitc(["diff", "--unified=0", `${UPSTREAM}..bots`], signal);
    if (diff.code === 0) {
      let file = "";
      let lineNo = 0;
      for (const line of diff.out.split("\n")) {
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
          const key = hit[1]!;
          if (dist.has(key) || key.startsWith("Bot.")) {
            if (!read.has(key)) continue; // no read in the tree = not ours to police any more
          } else {
            // Undocumented: a core-key name shape (`Death.…`, `World.…`) is a convention slip worth
            // a warning; a lowercase one is a logger (`lfg.teleport`) and a file name is not a key.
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
    return { read, series: series.size, undocumented: [...undocumented].sort(), error: null };
  }

  async function gather(signal?: AbortSignal): Promise<SnapshotResult> {
    const head = await gitc(["rev-parse", "--abbrev-ref", "HEAD"], signal);
    if (head.code !== 0)
      return { snapshot: null, error: `cannot read the ${TREE}/ checkout (${head.err || head.code})` };
    const tree: Tree = {
      branch: head.out,
      sha: (await gitc(["rev-parse", "--short=12", "HEAD"], signal)).out,
      dirty: (await gitc(["status", "--porcelain"], signal)).out.split("\n").filter(Boolean),
    };

    // The framework, exactly as `work.sh promote --check` reads it: the branch, the published
    // bundle, and whether that bundle still replays onto upstream.
    const tip = (await gitc(["rev-parse", "--short=12", "bots"], signal)).out;
    const upstream = (await gitc(["rev-parse", "--short=12", UPSTREAM], signal)).out;
    // `git bundle list-heads` reads the file, not a repository: run it from the repo root, never
    // through `gitc` (whose `-C trinitycore` would resolve SERIES_DIR under trinitycore/).
    const bundleHeads = await exec("git", ["bundle", "list-heads", `${SERIES_DIR}/bots.bundle`], signal);
    const bundleSha = /^([0-9a-f]{40})\s/m.exec(bundleHeads.out)?.[1] ?? "";
    const branchSha = (await gitc(["rev-parse", "bots"], signal)).out.trim();
    const check = await exec(`${SERIES_DIR}/work.sh`, ["check"], signal);
    const checkLines = `${check.out}\n${check.err}`.split("\n").filter(Boolean);
    const framework: Framework = {
      tip,
      upstream,
      ahead: Number((await gitc(["rev-list", "--count", `${UPSTREAM}..bots`], signal)).out || "0"),
      behind: Number((await gitc(["rev-list", "--count", `bots..${UPSTREAM}`], signal)).out || "0"),
      bundle: bundleSha ? bundleSha.slice(0, 12) : "-",
      bundleInSync: bundleSha !== "" && bundleSha === branchSha,
      applies: check.code === 0,
      appliesLine: checkLines.length ? checkLines[checkLines.length - 1]! : `exit ${check.code}`,
    };

    // What the image would be built from (build-trinitycore.sh decides the APPLY_LOCAL_FRAMEWORK mode).
    const planRun = await exec("./build-trinitycore.sh", ["--print-plan"], signal);
    const plan = `${planRun.out}${planRun.err ? `\n${planRun.err}` : ""}`
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => /^(plan|action)\s*:/.test(l))
      .map((l) => l.replace(/\s*:\s*/, ": "));

    // The drift triple: the branch tip against the image's banner and the live stack's.
    const img = await exec("docker", ["run", "--rm", "--entrypoint", "worldserver", IMAGE, "--version"], signal);
    const live = await exec("docker", ["exec", LIVE_WORLDSERVER, "/usr/local/bin/worldserver", "--version"], signal);
    const binaries: Binaries = {
      image: (img.out || img.err).split("\n")[0]?.trim() || `(no banner; docker run exited ${img.code})`,
      live: (live.out || live.err).split("\n")[0]?.trim() || `(no banner; docker exec exited ${live.code})`,
    };

    const inspect = await exec(
      "docker",
      ["inspect", "-f", "{{.Name}} {{.RestartCount}}", LIVE_WORLDSERVER, LIVE_BNETSERVER],
      signal,
    );
    const restarts: Failure[] = inspect.out
      .split("\n")
      .filter(Boolean)
      .map((line) => {
        const [name = "", count = "?"] = line.trim().split(/\s+/);
        return { name: name.replace(/^\//, ""), count };
      });
    if (!restarts.length) restarts.push({ name: "(docker inspect failed)", count: inspect.err || `exit ${inspect.code}` });

    const ports = (
      await exec("docker", ["port", LIVE_WORLDSERVER], signal)
    ).out
      .split("\n")
      .filter(Boolean)
      .concat((await exec("docker", ["port", LIVE_BNETSERVER], signal)).out.split("\n").filter(Boolean));

    const bots = await mysqlOut("characters", "SELECT COUNT(*) FROM characters WHERE online=1", signal);

    // Slice stacks: reported, never touched (a slice keeps its own binary).
    const stackRows: StackRow[] = [];
    const stackList = await exec("./stack.sh", ["list"], signal);
    let stackError: string | null = null;
    if (stackList.code !== 0) stackError = stackList.err || `./stack.sh list exited ${stackList.code}`;
    else
      for (const line of stackList.out.split("\n")) {
        const cols = line.trim().split(/\s+/);
        if (cols.length >= 3 && STACK_STATES[cols[2]!])
          stackRows.push({ slice: cols[0]!, branch: cols[1]!, state: cols[2]! });
      }

    // The outer repo: a stray write here is a subagent outside its worktree. Two classes, because
    // only one of them can change what the live stack runs (the leaked-conf trap):
    //   * live-surface - `configs/*.conf` is bind-mounted into the live worldserver (2026-09-29: a
    //     slice agent wrote `Bot.Dungeon.Wipe*` into the live conf and a `git add -A` records commit
    //     swept it in), `docker-compose.yml` defines that stack, and `trinitycore/` is the tree this
    //     promotion builds and re-stands from. These refuse.
    //   * other - a new tool, a doc edit, a scratch file, the bundle `publish` rewrote: a working
    //     session always has these, so they are warned about, never a refusal.
    const strays: Stray[] = (await exec("git", ["status", "--porcelain"], signal)).out
      .split("\n")
      .filter(Boolean)
      .map((line) => {
        const code = line.slice(0, 2);
        let path = line.slice(3).trim();
        if (path.startsWith('"') && path.endsWith('"')) path = path.slice(1, -1);
        const arrow = path.indexOf(" -> ");
        if (arrow >= 0) path = path.slice(arrow + 4);
        return {
          code,
          path,
          line,
          series: path === `${SERIES_DIR}/bots.bundle`,
          live:
            /^configs\/.*\.conf$/.test(path) || path === "docker-compose.yml" || path.startsWith("trinitycore/") ||
            // ONLY the two directories docker-compose actually mounts as `sql/custom/<db>` are live surface.
            // `local_sql_fixes/{auth,hotfixes}/` never reaches the live worldserver (item 221's auth row travels
            // through the tree's `sql/updates/auth/master/`, covered by the mounted `./trinitycore/sql`), and
            // `local_sql_fixes/cpp/` is the framework bundle every publish rewrites - both stay warn-only, so an
            // inert change cannot refuse a promote. 2026-09-29: a slice wrote a `characters` file with an id older
            // than the applied stream (skipped silently) and the classification only warned.
            /^local_sql_fixes\/(world|characters)\//.test(path),
        };
      })
      .filter((s) => !(s.path.startsWith("stacks/") && s.code.trim() === "??"));

    // ---- the missing-live-conf-key scan (the `Missing name …` WARN trap) ----------------------
    const scanned = await confKeys(signal);
    // Every key the live conf *sets*, whatever its prefix - a `Death.*` key the framework adds counts.
    // The framework's keys are in `configs/bots.conf` (they left the dist with item 303) and the
    // worldserver loads both files through the config directory, so "is it set?" is asked of the pair.
    const confRun = await exec("grep", ["-hoE", "^[[:space:]]*[A-Za-z][A-Za-z0-9_.]*[[:space:]]*=", "configs/worldserver.conf", "configs/bots.d/bots.conf"], signal);
    const confSet = new Set(
      confRun.out
        .split("\n")
        .map((l) => l.trim().replace(/\s*=$/, ""))
        .filter(Boolean),
    );
    const conf: ConfScan = {
      readKeys: scanned.read.size,
      seriesKeys: scanned.series,
      undocumented: scanned.undocumented,
      confKeys: confSet.size,
      missing: [...scanned.read.values()].filter((k) => !confSet.has(k.key)),
      error: scanned.error ?? (confRun.code > 1 ? confRun.err || `grep exited ${confRun.code}` : null),
    };

    // ---- the sql/updates id scan (a not-newer id is skipped silently) -------------------------
    // Sources: the tree's sql/updates/<db>/master, plus each `local_sql_fixes/<db>` mounted as
    // sql/custom/<db> (item 122's clashing id lived in the latter).
    const treeDbs = (await exec("ls", ["-1", `${TREE}/sql/updates`], signal)).out.split("\n").filter(Boolean);
    const mountRun = await exec("grep", ["-nE", "/home/circleci/project/sql", "docker-compose.yml"], signal);
    const sqlMounts = mountRun.out.split("\n").filter(Boolean).map((l) => l.trim());
    const customDbs = sqlMounts
      .map((l) => /- (\.\/[^:]+):\/home\/circleci\/project\/sql\/custom\/([A-Za-z0-9_]+)/.exec(l))
      .filter((m): m is RegExpExecArray => !!m)
      .map((m) => ({ host: m[1]!, db: m[2]! }));

    const sql: SqlScan[] = [];
    for (const db of treeDbs) {
      const source = `${TREE}/sql/updates/${db}/master`;
      const files = (await exec("ls", ["-1", source], signal)).out.split("\n").filter((f) => f.endsWith(".sql"));
      const applied = await mysqlOut(db, "SELECT name FROM updates", signal);
      const appliedSet = new Set(applied.out.split("\n").filter(Boolean));
      const newest = [...appliedSet].sort().pop() ?? "";
      const pending = files.filter((f) => !appliedSet.has(f));
      sql.push({
        db,
        source: `sql/updates/${db}/master`,
        files: files.length,
        newest,
        pendingNewer: pending.filter((f) => f > newest).length,
        stale: pending.filter((f) => f <= newest),
        error: applied.code !== 0 ? applied.err || `mysql exited ${applied.code}` : null,
      });
    }
    for (const { host, db } of customDbs) {
      const files = (await exec("ls", ["-1", host.replace(/^\.\//, "")], signal)).out
        .split("\n")
        .filter((f) => f.endsWith(".sql"));
      const applied = await mysqlOut(db, "SELECT name FROM updates", signal);
      const appliedSet = new Set(applied.out.split("\n").filter(Boolean));
      const newest = [...appliedSet].sort().pop() ?? "";
      const pending = files.filter((f) => !appliedSet.has(f));
      sql.push({
        db,
        source: `${host.replace(/^\.\//, "")} (sql/custom/${db})`,
        files: files.length,
        newest,
        pendingNewer: pending.filter((f) => f > newest).length,
        stale: pending.filter((f) => f <= newest),
        error: applied.code !== 0 ? applied.err || `mysql exited ${applied.code}` : null,
      });
    }

    // `work.sh promote --check` is the script's own preflight: run it so the two views can be
    // compared in one screen (and so a change in the script shows up here).
    const scriptRun = await exec(`./${SERIES_DIR}/work.sh`, ["promote", "--check"], signal);

    return {
      snapshot: {
        tree,
        framework,
        binaries,
        restarts,
        ports,
        bots: bots.code === 0 ? bots.out : `unreachable (${bots.err || `exit ${bots.code}`})`,
        stackRows,
        stackError,
        strays,
        conf,
        sql,
        sqlMounts,
        plan,
        scriptCheck: `${scriptRun.out}${scriptRun.err ? `\n${scriptRun.err}` : ""}`.trim(),
      },
      error: null,
    };
  }

  /** The revision the image and the live binary report, from a `worldserver --version` banner. */
  function bannerRev(banner: string): string | null {
    return /rev\.\s*([0-9a-f]{7,40})/.exec(banner)?.[1] ?? null;
  }

  function reportLines(d: Snapshot): string[] {
    const lines: string[] = [];
    const imgRev = bannerRev(d.binaries.image);
    const liveRev = bannerRev(d.binaries.live);
    const same = d.binaries.image === d.binaries.live;

    lines.push("=== drift (the promotion's whole question: is the live stack what `bots` says?) ===");
    lines.push(`  branch tip   : bots @ ${d.framework.tip} (tree ${d.tree.branch} @ ${d.tree.sha}${d.tree.dirty.length ? `, DIRTY: ${d.tree.dirty.length} file(s)` : ", clean"})`);
    lines.push(`  image binary : ${d.binaries.image}`);
    lines.push(`  live binary  : ${d.binaries.live}`);
    lines.push(
      `  verdict      : ${
        same
          ? imgRev && imgRev === d.framework.tip
            ? "image == live == branch tip - the live stack runs the committed framework"
            : "image == live, but neither matches the branch tip - promote would rebuild from the tree"
          : imgRev === d.framework.tip
            ? "DRIFT: the image is the branch tip but the live stack runs something else (a dev-loop artifact) - promote replaces it"
            : liveRev === d.framework.tip
              ? "DRIFT: the live stack is the branch tip but the image is not - promote would replace a newer binary with the image's"
              : "DRIFT: image != live, and neither is the branch tip - promote rebuilds both from the tree"
      }`,
    );

    lines.push("", "=== framework (local_sql_fixes/cpp) ===");
    lines.push(`  branch       : bots @ ${d.framework.tip} (${d.framework.ahead} commit(s) ahead of ${UPSTREAM}, ${d.framework.behind} behind)`);
    lines.push(
      `  bundle       : bots.bundle @ ${d.framework.bundle}${d.framework.bundle === "-" ? " (missing - run ./work.sh publish)" : d.framework.bundleInSync ? " (in sync with the branch)" : " (DRIFT - run ./work.sh publish)"}`,
    );
    lines.push(`  preflight    : ${d.framework.appliesLine}`);
    for (const p of d.plan) lines.push(`  ${p}`);

    lines.push("", "=== live stack ===");
    lines.push(`  ports        : ${d.ports.length ? d.ports.join(" | ") : "NONE published (the live stack is the only one that publishes them)"}`);
    const missingPorts = EXPECTED_PORTS.filter((p) => !d.ports.some((m) => m.split("->").slice(1).join("->").includes(`:${p}`)));
    if (d.ports.length && missingPorts.length)
      lines.push(`  … expected port(s) not published: ${missingPorts.join(", ")} (documented live ports: ${EXPECTED_PORTS.join(", ")})`);
    lines.push(`  bots online  : ${d.bots}`);
    lines.push(`  RestartCount : ${d.restarts.map((r) => `${r.name} ${r.count}`).join(", ")}`);
    if (d.restarts.some((r) => Number(r.count) > 0))
      lines.push("  … a non-zero RestartCount is a container that has already crash-looped - check its log before promoting");
    const running = d.stackRows.filter((r) => r.state === "running");
    lines.push(
      `  slice stacks : ${d.stackError ? `./stack.sh list failed: ${d.stackError}` : running.length ? `${running.map((r) => r.slice).join(", ")} running (promote restarts only the live stack; slices keep their own binaries)` : "none running"}`,
    );

    lines.push("", "=== the sql/ mount (the updater reads the branch tree's migrations, not the image's) ===");
    const treeSqlMount = d.sqlMounts.find((l) => l.includes(`./${TREE}/sql:/home/circleci/project/sql`));
    if (treeSqlMount) lines.push(`  ok           : ${treeSqlMount.replace(/^\d+:/, "").trim()}`);
    else
      lines.push(
        `  MISSING      : docker-compose.yml does not mount ./${TREE}/sql at /home/circleci/project/sql -`,
        "                 the updater would read the image's stale copy and skip branch migrations",
      );
    for (const l of d.sqlMounts.filter((x) => x.includes("/sql/custom/")))
      lines.push(`  custom       : ${l.replace(/^\d+:/, "").trim()}`);

    lines.push("", "=== outer repo (a slice must not touch the live surface) ===");
    const liveStrays = d.strays.filter((s) => s.live);
    const otherStrays = d.strays.filter((s) => !s.live);
    if (!d.strays.length) lines.push("  clean - `git status --porcelain` is empty");
    else {
      lines.push(
        `  ${d.strays.length} stray write(s): ${liveStrays.length} live-surface (refuses - this is how the 2026-09-29 live-conf leak would reach the stack), ${otherStrays.length} other (warned)`,
        "  live-surface - the live stack's own inputs (configs/*.conf, docker-compose.yml, trinitycore/, local_sql_fixes/{world,characters}/):",
      );
      if (!liveStrays.length) lines.push("    (none)");
      for (const s of liveStrays) lines.push(`    ${s.line}`);
      lines.push("  other - warned, not blocking (a `git add -A` records commit sweeps these in):");
      if (!otherStrays.length) lines.push("    (none)");
      for (const s of otherStrays)
        lines.push(`    ${s.line}${s.series ? "   (the bundle `publish` rewrites - commit it)" : ""}`);
    }

    lines.push(
      "",
      "=== missing live conf keys (the `Missing name …` WARN trap: the conf is bind-mounted, and",
      "    `ConfigMgr::GetValueDefault` WARNs on *every* read of an unset key) ===",
    );
    lines.push(
      `  read by the code : ${d.conf.readKeys} config key(s) - the Bot.* namespace and every key the branch's worldserver.conf.dist documents (${d.conf.seriesKeys} of them came from the framework branch)`,
      `  set in the conf  : ${d.conf.confKeys}`,
    );
    if (d.conf.undocumented.length)
      lines.push(
        `  undocumented     : ${d.conf.undocumented.length} key(s) a patch reads that worldserver.conf.dist does not document - the dist is the vocabulary, so this is a convention slip (warned, not refused): ${d.conf.undocumented.slice(0, 6).join(", ")}${d.conf.undocumented.length > 6 ? ", …" : ""}`,
      );
    if (d.conf.error) lines.push(`  scan error   : ${d.conf.error}`);
    if (!d.conf.missing.length) lines.push("  missing          : none - every key the code reads is set");
    else {
      lines.push(`  missing          : ${d.conf.missing.length}`);
      for (const k of d.conf.missing)
        lines.push(
          `  ${k.key}`,
          `      default  : ${
            k.defSource === "symbol"
              ? `unresolved C++ symbol ${k.def} - take the value from src/server/worldserver/worldserver.conf.dist`
              : `${k.def || "(not read from a literal; check the read site)"}${k.defSource === "dist" ? "   (the dist's own value)" : ""}`
          }`,
          `      read at  : ${k.sites.join(", ")}`,
          `      fix      : add to configs/worldserver.conf (the worldserver's own advice: add "${k.key} = ${
            k.defSource === "symbol" ? "<value from worldserver.conf.dist>" : k.def
          }" to this file)`,
        );
      lines.push("  lines to add (never written automatically):");
      for (const k of d.conf.missing)
        lines.push(
          k.defSource === "symbol"
            ? `  # ${k.key}: the code's default is the C++ symbol ${k.def}, so there is no literal to paste - take the value from trinitycore/src/server/worldserver/worldserver.conf.dist and add "${k.key} = <value>".`
            : `  ${k.key} = ${k.def}`,
        );
    }

    lines.push(
      "",
      "=== sql/updates id scan (an id not newer than the newest applied row is skipped *silently*;",
      "    if the new binary reads its column the worldserver crash-loops) ===",
    );
    for (const s of d.sql) {
      if (s.error) {
        lines.push(`  ${s.db.padEnd(11)} ${s.source}: cannot read the live updates table (${s.error})`);
        continue;
      }
      lines.push(
        `  ${s.db.padEnd(11)} ${s.source}: ${s.files} file(s), newest applied ${s.newest || "(none)"}`,
        `  ${"".padEnd(11)} pending: ${s.pendingNewer} newer (the updater applies these at boot), ${s.stale.length} NOT newer${s.stale.length ? "  <- FLAG" : ""}`,
      );
      for (const f of s.stale.slice(0, 10))
        lines.push(
          `  ${"".padEnd(11)} FLAG ${f} <= ${s.newest} - silently skipped; if the new binary reads a column it adds, the worldserver crash-loops (renumber it above ${s.newest})`,
        );
    }

    return lines;
  }

  /** Every reason promoting now would be wrong. The list is what `op=promote` refuses on. */
  function blockers(d: Snapshot): string[] {
    const out: string[] = [];
    if (!d.framework.applies)
      out.push(`the framework bundle does not replay onto ${UPSTREAM} (\`${d.framework.appliesLine}\`)`);
    if (d.tree.dirty.length)
      out.push(
        `${TREE}/ has ${d.tree.dirty.length} uncommitted change(s) on ${d.tree.branch} (live-surface: the image would be built from a tree that is not a commit) - ${d.tree.dirty
          .slice(0, 3)
          .join(" / ")}${d.tree.dirty.length > 3 ? " / …" : ""}; commit them, then retry`,
      );
    const stale = d.sql.filter((s) => s.stale.length);
    for (const s of stale)
      out.push(
        `${s.db}: ${s.stale.length} migration id(s) not newer than the newest applied row (${s.stale.slice(0, 3).join(", ")}) - skipped silently, and a column the new binary reads crash-loops the worldserver; renumber above ${s.newest}`,
      );
    const unreadable = d.sql.filter((s) => s.error);
    for (const s of unreadable)
      out.push(`${s.db}: the live sql/updates scan could not run (${s.error}) - start the db (docker compose up -d db) so the id trap can be checked`);
    const liveStrays = d.strays.filter((s) => s.live);
    if (liveStrays.length)
      out.push(
        `${liveStrays.length} live-surface stray write(s) in the outer repo (${liveStrays
          .slice(0, 5)
          .map((s) => s.path)
          .join(", ")}${liveStrays.length > 5 ? ", …" : ""}): configs/*.conf, docker-compose.yml and local_sql_fixes/{world,characters}/ (mounted as sql/custom/<db>, which the DBUpdater reads) are the live stack's inputs - commit or revert, then retry`,
      );
    if (d.conf.missing.length)
      out.push(
        `${d.conf.missing.length} conf key(s) the code reads are unset in configs/worldserver.conf (${d.conf.missing
          .slice(0, 3)
          .map((k) => k.key)
          .join(", ")}${d.conf.missing.length > 3 ? ", …" : ""}) - the live worldserver WARNs on every read; add the lines the report prints`,
      );
    if (d.conf.error) out.push(`the conf key scan failed (${d.conf.error}) - cannot verify the Missing-name trap`);
    if (!d.sqlMounts.some((l) => l.includes(`./${TREE}/sql:/home/circleci/project/sql`)))
      out.push(`docker-compose.yml does not mount ./${TREE}/sql at /home/circleci/project/sql - the live updater would read the image's stale copy`);
    return out;
  }

  /**
   * Loud, never blocking: the class of stray a working session always has (a new tool file, a doc
   * edit, a scratch file, the bundle `publish` just rewrote). Only the live surface can change what
   * the promoted stack runs, so these are a warning - but a `git add -A` records commit would still
   * sweep them in.
   */
  function warnings(d: Snapshot): string[] {
    const other = d.strays.filter((s) => !s.live);
    if (!other.length) return [];
    return [
      `${other.length} other stray write(s) in the outer repo (${other
        .slice(0, 5)
        .map((s) => s.path)
        .join(", ")}${other.length > 5 ? ", …" : ""})${
        other.some((s) => s.series) ? " - including the bundle `publish` rewrites" : ""
      }: not blocking, but a \`git add -A\` records commit will sweep them in if unintended`,
    ];
  }

  return {
    name: "wow-promotion",
    label: "Promote the framework",
    description:
      "Rebuild the local image from the branch tree and re-stand the live stack " +
      "(`local_sql_fixes/cpp/work.sh promote`), with the preflight that makes it trustworthy. " +
      "`report` (the default) and `check` print: the drift triple (branch tip, the image's " +
      "`worldserver --version` banner, the live stack's), the branch/bundle state and whether the " +
      "bundle replays onto origin/master, the live ports/bots/RestartCount, the running slice stacks, the outer " +
      "repo's strays split into live-surface (`configs/*.conf`, `docker-compose.yml`, " +
      "`trinitycore/` - these block) and other (warned), the `sql/` mount, the " +
      "`Missing name …` scan (every `Bot.*` key the tree reads that configs/worldserver.conf does " +
      "not set, with its default, its read site and the lines to add - never edited silently) and " +
      "the `sql/updates` id scan (a migration id not newer than the newest applied row is skipped " +
      "silently and can crash-loop the worldserver). `promote` refuses when any check fails, then " +
      "runs `work.sh promote` and verifies the image/live banner, the bots online, the " +
      "RestartCount (no crash-loop) and the ports, before/after on one screen.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(["report", "check", "promote"])
        .optional()
        .describe("report (default): print every check, write nothing · check: the same with a verdict · promote: refuse if a check fails, then rebuild + re-stand the live stack"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "report";
      onUpdate?.({ content: [{ type: "text", text: `wow-promotion ${op}` }], details: { phase: "scan" } });

      const gathered = await gather(signal);
      if (gathered.error) {
        return {
          content: [{ type: "text", text: `wow-promotion: ${gathered.error}` }],
          details: { op, error: gathered.error, commands },
          isError: true,
        };
      }
      const d = gathered.snapshot;
      const reasons = blockers(d);
      const lines = [`wow-promotion ${op}`, "", ...reportLines(d)];

      lines.push("", `=== ./${SERIES_DIR}/work.sh promote --check (the script's own preflight) ===`, "", d.scriptCheck || "(no output)");

      const warns = warnings(d);
      const liveStrays = d.strays.filter((s) => s.live);

      if (op === "check")
        lines.push(
          "",
          reasons.length
            ? `VERDICT: blocked - ${reasons.join("; ")}`
            : `VERDICT: ok - the bundle (${d.framework.bundle}) replays onto ${UPSTREAM}; ${d.framework.ahead} commit(s); image ${bannerRev(d.binaries.image) ?? "?"} vs live ${bannerRev(d.binaries.live) ?? "?"}; no missing conf keys; no stale migration ids; ${
                liveStrays.length ? `${liveStrays.length} live-surface stray write(s)` : "no live-surface strays"
              }`,
          ...warns.map((w) => `WARNING: ${w}`),
        );

      if (op !== "promote") {
        lines.push("", ...commands.map((c) => `$ ${c}`));
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: {
            op,
            verdict: reasons.length ? "blocked" : "ok",
            reasons,
            warnings: warns,
            drift: { tip: d.framework.tip, image: bannerRev(d.binaries.image), live: bannerRev(d.binaries.live), inSync: d.binaries.image === d.binaries.live },
            framework: d.framework,
            ports: d.ports,
            restarts: d.restarts,
            bots: d.bots,
            missingConfKeys: d.conf.missing,
            sql: d.sql,
            strays: d.strays.map((s) => s.line),
            liveStrays: liveStrays.map((s) => s.path),
            commands,
          },
          isError: op === "check" && reasons.length > 0,
        };
      }

      // ---- promote ---------------------------------------------------------------------------
      lines.push("", "=== promote plan ===", ...warns.map((w) => `  WARNING: ${w}`));
      if (reasons.length) {
        lines.push(
          `REFUSED - nothing was rebuilt or re-started (${reasons.length} check(s) failed):`,
          ...reasons.map((r) => `  - ${r}`),
          "",
          "fix the named file/row/key, then run this op again.",
          "",
          ...commands.map((c) => `$ ${c}`),
        );
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: {
            op,
            verdict: "blocked",
            reasons,
            warnings: warns,
            refused: true,
            checks: {
              framework: d.framework.applies,
              stale: d.sql.flatMap((s) => s.stale),
              liveStrays: liveStrays.map((s) => s.path),
              missingConfKeys: d.conf.missing.length,
            },
            commands,
          },
          isError: true,
        };
      }

      const running = d.stackRows.filter((r) => r.state === "running");
      lines.push(
        `  will run : ./${SERIES_DIR}/work.sh promote   (rebuild ${IMAGE} from ${TREE} @ ${d.tree.sha}, then docker compose up -d --force-recreate ${LIVE_WORLDSERVER} ${LIVE_BNETSERVER})`,
        `  side effects: the live worldserver re-boots and every live bot logs out (${d.bots} online now); a raw \`docker compose up -d --force-recreate\` alone would restore the *image's* binaries - promote is the sanctioned path`,
        running.length
          ? `  slice stacks: ${running.map((r) => r.slice).join(", ")} keep running their own binaries and are not touched`
          : "  slice stacks: none running",
      );

      onUpdate?.({ content: [{ type: "text", text: `./${SERIES_DIR}/work.sh promote` }], details: { phase: "promote" } });
      const run = await exec(`./${SERIES_DIR}/work.sh`, ["promote"], signal);
      const verbatim = `${run.out}${run.err ? `\n${run.err}` : ""}`.trim();
      lines.push("", `=== ./${SERIES_DIR}/work.sh promote (exit ${run.code}) ===`, "", verbatim || "(no output)");

      const afterGathered = await gather(signal);
      if (afterGathered.error) {
        lines.push("", `postflight failed: ${afterGathered.error}`);
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: { op, exitCode: run.code, output: verbatim, error: afterGathered.error, commands },
          isError: true,
        };
      }
      const a = afterGathered.snapshot;
      const restartsBefore = d.restarts.map((r) => `${r.name} ${r.count}`).join(", ");
      const restartsAfter = a.restarts.map((r) => `${r.name} ${r.count}`).join(", ");
      const portsChanged = d.ports.join("|") !== a.ports.join("|");

      lines.push(
        "",
        "=== before -> after ===",
        `  branch tip   : ${d.framework.tip} -> ${a.framework.tip}`,
        `  image binary : ${bannerRev(d.binaries.image) ?? d.binaries.image}`,
        `               -> ${bannerRev(a.binaries.image) ?? a.binaries.image}`,
        `  live binary  : ${bannerRev(d.binaries.live) ?? d.binaries.live}`,
        `               -> ${bannerRev(a.binaries.live) ?? a.binaries.live}`,
        `  bots online  : ${d.bots} -> ${a.bots}`,
        `  RestartCount : ${restartsBefore} -> ${restartsAfter}`,
        `  ports        : ${portsChanged ? `CHANGED - ${d.ports.join(" | ") || "(none)"} -> ${a.ports.join(" | ") || "(none)"}` : `${a.ports.join(" | ") || "(none)"}`}`,
        `  bundle       : ${a.framework.bundle}${a.framework.bundleInSync ? " (in sync)" : " (DRIFT - publish)"}; ${a.framework.appliesLine}`,
      );

      const crashed = a.restarts.some((r) => {
        const before = Number(d.restarts.find((x) => x.name === r.name)?.count ?? "-1");
        return Number(r.count) > Math.max(before, 0);
      });
      const landed = a.binaries.image === a.binaries.live;
      if (crashed)
        lines.push(
          "  WARNING      : RestartCount climbed - a container is crash-looping (docker logs --tail 100 " + LIVE_WORLDSERVER + ")",
        );
      if (!landed) lines.push("  WARNING      : the live binary still differs from the image's after the re-stand");
      if (!crashed && landed) lines.push("  ok           : image == live, RestartCount unchanged, ports as before");
      const afterWarns = warnings(a);
      lines.push(
        `  outer repo   : ${
          a.strays.length
            ? `${a.strays.length} stray write(s), ${a.strays.filter((s) => s.live).length} live-surface`
            : "clean"
        }`,
        ...afterWarns.map((w) => `  WARNING      : ${w}`),
      );

      lines.push(
        "",
        "next: if the live stack is as expected, commit the records in the outer repo",
        "      (`wow-prune-slices` reaps the slice branches whose work is now in).",
        "",
        ...commands.map((c) => `$ ${c}`),
      );

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: {
          op,
          verdict: run.code === 0 && landed && !crashed ? "ok" : "blocked",
          exitCode: run.code,
          before: { tip: d.framework.tip, image: bannerRev(d.binaries.image), live: bannerRev(d.binaries.live), bots: d.bots, restarts: restartsBefore, ports: d.ports },
          after: { tip: a.framework.tip, image: bannerRev(a.binaries.image), live: bannerRev(a.binaries.live), bots: a.bots, restarts: restartsAfter, ports: a.ports },
          crashed,
          landed,
          warnings: afterWarns,
          output: verbatim,
          commands,
        },
        isError: run.code !== 0 || !landed || crashed,
      };
    },
  };
};

export default factory;
