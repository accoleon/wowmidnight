import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/**
 * wow_stack - the per-slice stack tool for this repository (docs/dev-stacks.md).
 *
 * Owned by this repository. It is the sanctioned way for an agent to reach the stack scripts,
 * because it hard-codes what their own help pages say and what a raw `bash` call gets wrong:
 *
 *   * `stack.sh logs` / `stack.sh console` are `tail -f` / `docker attach` (unbounded, never
 *     return) - the tool returns a bounded tail, and drives the console through the pty idiom the
 *     repo uses for it;
 *   * `stack.sh exec` is `docker exec -it`, which fails with "cannot attach stdin to a
 *     TTY-enabled container" for any non-tty caller - the tool uses `docker exec -i`;
 *   * `./dev-loop.sh` only builds a slice with `--stack <name>`; without it it deploys into the
 *     *live* stack, which a slice worker must never do.
 */

import { clean, consoleCommand, grepLog, stripMysqlNoise } from "./lib/observe.ts";

const factory: CustomToolFactory = (pi) => ({
  name: "wow_stack",
  label: "WoW slice stack",
  description:
    "Own and drive a per-slice stack (docs/dev-stacks.md): `list` every slice, `new` one " +
    "(`bots=`, `withClient=`; `noWait=` skips the ~12 s first-boot gate the next build discards, " +
    "`launch=` starts the client in the same call), `build` it (dev-loop --stack: incremental C++ build, artifact " +
    "deploy, container restart), observe it (`logs` - whole-file grep with `match=tail|head|count`, " +
    "`bots`, `db` SQL (default database characters), `console` one console command, which returns " +
    "when the output goes quiet), `exec` in its " +
    "container, `up | down`, `rm` (keeps branch only - the stack's logs and client evidence are " +
    "reaped with it, so commit what must survive). `live` shows the live " +
    "stack (read-only; never build/deploy there), `template` re-snapshots the slice DB template " +
    "and quiesces the live stack ~20 s (only when asked). Slices are portless and isolated; the " +
    "client side is the `wow_client` tool.",
  // discoverable, but inlined into the main session's prompt via `tools.xdevInlineDevices` (with
  // wow_live) - the two main-session workhorses; other agents reach it through the `xd://` catalog,
  // and the slice agent names it in its own tool list.
  loadMode: "discoverable",
  parameters: pi.zod.object({
    op: pi.zod
      .enum(["list", "live", "template", "new", "status", "build", "logs", "console", "db", "bots", "exec", "up", "down", "rm"])
      .describe("what to do; `list`/`live`/`template` need no slice"),
    slice: pi.zod.string().optional().describe("slice name, as in `./stack.sh list` (required except list/live/template)"),
    // new
    bots: pi.zod
      .number()
      .optional()
      .describe("new: how many bots the slice runs (default 2) - sets Bot.AutoLogin.Min and .Max"),
    max: pi.zod
      .number()
      .optional()
      .describe("new: overrides the pool cap (Bot.AutoLogin.Max) alone - the online count is min(max, enabled roster entries)"),
    branch: pi.zod.string().optional().describe("new: NAME of the branch the new worktree is created on (default: slice/<name>); it must not already exist - to continue an existing branch's work, base on it with `from` instead"),
    from: pi.zod.string().optional().describe("new: revision the new branch starts from (default: bots)"),
    cloneData: pi.zod.boolean().optional().describe("new: private reflink of data/ instead of sharing it"),
    withBnetserver: pi.zod.boolean().optional().describe("new: also run the slice's bnetserver"),
    withClient: pi.zod.boolean().optional().describe("new: also stand up an X-free, headless game client (agent-only; wow_client)"),
    noWait: pi.zod
      .boolean()
      .optional()
      .describe(
        "new: do not wait for the worldserver's first boot (the DB is still awaited) - saves the ~12 s " +
          "boot gate whose boot the next `dev-loop --stack` build discards anyway",
      ),
    launch: pi.zod
      .boolean()
      .optional()
      .describe(
        "new: with withClient, launch the slice's client in this same call instead of a second " +
          "`./client.sh <slice> launch`; explicit, so it always launches",
      ),
    reuse: pi.zod
      .boolean()
      .optional()
      .describe(
        "new: when the slice branch already exists with work not yet in `bots` (a `rm` left it), " +
          "attach the new worktree to that branch instead of dying - the default, accepted for symmetry with fresh",
      ),
    fresh: pi.zod
      .boolean()
      .optional()
      .describe("new: the opposite of reuse - die instead of reusing an un-integrated branch"),
    noSweep: pi.zod
      .boolean()
      .optional()
      .describe("new: skip the pre-create sweep of stacks older than STACK_STALE_HOURS (default 3)"),
    // build; `force` is shared with `rm`, where it discards a dirty worktree's uncommitted work
    force: pi.zod
      .boolean()
      .optional()
      .describe("build: rebuild even with no source change; rm: discard a dirty worktree's uncommitted work"),
    buildOnly: pi.zod.boolean().optional().describe("build: stop after the build (no deploy/restart)"),
    noRestart: pi.zod.boolean().optional().describe("build: deploy but do not restart the container"),
    sqlOnly: pi.zod.boolean().optional().describe("build: only sql/ changed - apply migrations and restart"),
    // logs
    what: pi.zod
      .enum(["worldserver", "db", "client", "bnetserver"])
      .optional()
      .describe("logs: which log to read (default worldserver, the slice's debug-level Server.log)"),
    lines: pi.zod
      .number()
      .optional()
      .describe("logs: lines to keep (default 200, max 5000); with grep, matches to keep"),
    grep: pi.zod
      .string()
      .optional()
      .describe("logs: keep only lines matching this regex - the whole Server.log is scanned, not a window"),
    match: pi.zod
      .enum(["tail", "head", "count"])
      .optional()
      .describe(
        "logs: with grep - last N matches (default), first N matches, or a count per top-level alternative " +
          "(`a|b` -> one count each; use it instead of shelling out to `grep -c`)",
      ),
    // console
    command: pi.zod.string().optional().describe("console: the console line to run, e.g. 'server info' or 'bots list'"),
    wait: pi.zod
      .number()
      .optional()
      .describe("console: hard cap in seconds (default 8); the call returns as soon as the console output goes quiet"),
    // db / exec
    database: pi.zod
      .enum(["characters", "world", "auth", "hotfixes"])
      .optional()
      .describe("db: which database to run in (default characters)"),
    query: pi.zod
      .string()
      .optional()
      .describe(
        "db: the SQL to run - one string holding any number of `;`-separated statements; `database` picks " +
          "the default schema, and fully-qualified names (`world.creature`) read across databases",
      ),
    args: pi.zod.array(pi.zod.string()).optional().describe("exec: the command line inside the worldserver container"),
    // rm / template
    keepBranch: pi.zod.boolean().optional().describe("rm: keep the slice branch"),
    keepDb: pi.zod.boolean().optional().describe("rm: keep the reflinked datadir"),
    dropBranch: pi.zod
      .boolean()
      .optional()
      .describe(
        "rm: also delete the slice branch when its work never reached `bots` (normally it is kept - the " +
          "slice's work is the point). This is the only form that discards un-integrated commits.",
      ),
    all: pi.zod.boolean().optional().describe("rm: every registered stack + orphan dirs"),
    staleHours: pi.zod
      .number()
      .optional()
      .describe(
        "rm: reap *every* stack older than N hours instead of one named slice (the leftovers an agent " +
          "that hit the 50-minute cap leaves; `list` prints their age). A stack with bots online is kept.",
      ),
    withDbStop: pi.zod.boolean().optional().describe("template: stop the live db while cloning"),
  }),

  async execute(toolCallId, params, _onUpdate, _ctx, signal) {
    const op = params.op;
    const slice = params.slice;
    if (
      op !== "list" &&
      op !== "live" &&
      op !== "template" &&
      !slice &&
      !(op === "rm" && (params.staleHours != null || params.all))
    ) {
      throw new Error(`wow_stack ${op} needs a slice name (use op 'list')`);
    }

    const run = async (file: string, argv: string[]) => {
      const r = await pi.exec(file, argv, { cwd: pi.cwd, signal });
      return { code: r.code, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
    };

    let res: { code: number; output: string };
    let timedOut = false;

    switch (op) {
      case "list":
      case "live":
      case "status":
      case "bots":
      case "up":
      case "down":
        res = await run("./stack.sh", op === "list" || op === "live" ? [op] : [op, slice!]);
        break;

      case "new": {
        const argv = ["new", slice!];
        if (params.bots != null) argv.push("--bots", String(params.bots));
        if (params.max != null) argv.push("--max", String(params.max));
        if (params.branch) argv.push("--branch", params.branch);
        if (params.from) argv.push("--from", params.from);
        if (params.cloneData) argv.push("--clone-data");
        if (params.withBnetserver) argv.push("--with-bnetserver");
        if (params.withClient) argv.push("--with-client");
        if (params.noWait) argv.push("--no-wait");
        if (params.launch) argv.push("--launch");
        if (params.reuse) argv.push("--reuse");
        if (params.fresh) argv.push("--fresh");
        if (params.noSweep) argv.push("--no-sweep");
        res = await run("./stack.sh", argv);
        break;
      }

      case "template": {
        const argv = ["template"];
        if (params.withDbStop) argv.push("--with-db-stop");
        if (params.withClient) argv.push("--with-client");
        res = await run("./stack.sh", argv);
        break;
      }

      case "build": {
        const argv = ["--stack", slice!];
        if (params.force) argv.push("--force");
        if (params.buildOnly) argv.push("--build-only");
        if (params.noRestart) argv.push("--no-restart");
        if (params.sqlOnly) argv.push("--sql");
        res = await run("./dev-loop.sh", argv);
        break;
      }

      case "rm": {
        const argv = ["rm"];
        if (params.staleHours != null) {
          argv.push("--stale", String(params.staleHours));
        } else if (params.all) {
          argv.push("--all");
          if (params.keepBranch) argv.push("--keep-branch");
          if (params.keepDb) argv.push("--keep-db");
          if (params.force) argv.push("--force");
        } else {
          argv.push(slice!);
          if (params.keepBranch) argv.push("--keep-branch");
          if (params.keepDb) argv.push("--keep-db");
          if (params.dropBranch) argv.push("--drop-branch");
          if (params.force) argv.push("--force");
        }
        res = await run("./stack.sh", argv);
        break;
      }

      case "db":
        if (!params.query) throw new Error("wow_stack db needs `query` (the SQL string)");
        // stack.sh db runs `mysql -e <sql>` with no default database, so select one first.
        res = await run("./stack.sh", ["db", slice!, `USE \`${params.database ?? "characters"}\`; ${params.query}`]);
        res = { code: res.code, output: stripMysqlNoise(res.output) };
        break;

      case "exec":
        if (!params.args?.length) throw new Error("wow_stack exec needs `args` (the command line)");
        // docker exec -i, not stack.sh exec (-it fails without a terminal). Same container name
        // stack.sh derives; the worldserver container is the one with the tools in it.
        res = await run("docker", ["exec", "-i", `wow-${slice!}-worldserver`, ...params.args]);
        break;

      case "logs": {
        const what = params.what ?? "worldserver";
        const lines = Math.min(Math.max(params.lines ?? 200, 1), 5000);
        const match = params.match ?? "tail";
        const file = `stacks/active/${slice!}/logs/worldserver/Server.log`;
        if (what === "worldserver") {
          // The Server.log is debug-level: a 500 s bot run has measured 63k-1.3M lines, so a bounded
          // tail window is not "the tail of the log", it is the tail of an arbitrary slice of it -
          // and a filter over it silently answered from the last 20k lines only (the shape this
          // replaces). A filtered worldserver read is therefore a real `grep -a` over the *whole*
          // file, which is what every agent was doing by hand with `bash` anyway (1,077 such calls
          // across the 97 recorded slice agents). `match` chooses which end of the result to keep.
          if (!params.grep) {
            const r = await pi.exec("tail", ["-n", String(lines), file], { cwd: pi.cwd, signal });
            res = { code: r.code, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
            break;
          }
          res = await grepLog({
            exec: (f, a, o) => pi.exec(f, a, o),
            cwd: pi.cwd,
            signal,
            file,
            pattern: params.grep,
            lines,
            match,
          });
          break;
        }
        // A container's own stdout (db/bnetserver/client): no host file to scan, so `docker logs`
        // is the source - unbounded when filtering, tailed otherwise.
        const raw = params.grep ? 100_000 : lines;
        const r = await pi.exec("docker", ["logs", "--tail", String(raw), `wow-${slice!}-${what}`], {
          cwd: pi.cwd,
          signal,
        });
        let out = clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim();
        if (params.grep) {
          let re: RegExp;
          try {
            re = new RegExp(params.grep);
          } catch (e) {
            throw new Error(`wow_stack logs: bad grep regex: ${(e as Error).message}`);
          }
          const matched = out.split("\n").filter((l) => re.test(l));
          out = match === "head" ? matched.slice(0, lines).join("\n") : matched.slice(-lines).join("\n");
        }
        res = { code: r.code, output: out };
        break;
      }

      case "console": {
        if (!params.command) throw new Error("wow_stack console needs `command` (one console line)");
        const secs = Math.min(Math.max(params.wait ?? 8, 1), 300);
        // The pty watchdog and the `TC> ` frame stripping are lib/observe.ts's - one implementation,
        // shared with the live stack's `wow_live`.
        res = await consoleCommand({
          exec: (f, a, o) => pi.exec(f, a, o),
          cwd: pi.cwd,
          signal,
          container: `wow-${slice!}-worldserver`,
          command: params.command,
          secs,
        });
        timedOut = false;
        break;
      }

      default:
        throw new Error(`wow_stack: unknown op ${op as string}`);
    }

    const ok = res.code === 0;
    const shown =
      res.output.length > 4000 ? `${res.output.slice(0, 4000)}\n…(truncated; full text in details.output)` : res.output;
    return {
      content: [{ type: "text", text: shown || `(no output; exit ${res.code})` }],
      details: {
        op: params.op,
        slice: slice ?? null,
        exitCode: res.code,
        ok,
        timedOut,
        hint: ok
          ? params.op === "new"
            ? "slice is up; edit in stacks/active/<slice>/tree, then op 'build'"
            : params.op === "build"
              ? "restart done; watch with `logs` / `console`"
              : undefined
          : "non-zero exit: read the output above (stack.sh/dev-loop.sh name the failing evidence)",
        output: res.output,
      },
      isError: !ok,
    };
  },
});

export default factory;
