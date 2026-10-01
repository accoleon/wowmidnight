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

/** Single-quote a string for a POSIX shell. */
function shq(s: string): string {
  return `'${s.replace(/'/g, `'\\''`)}'`;
}

/** Strip ANSI escapes (the worldserver console is a full-screen tty) and CRs. */
function clean(s: string): string {
  // eslint-disable-next-line no-control-regex
  return s.replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "").replace(/\r/g, "");
}

const factory: CustomToolFactory = (pi) => ({
  name: "wow_stack",
  label: "WoW slice stack",
  description:
    "Own and drive a per-slice stack (docs/dev-stacks.md): `list` every slice, `new` one " +
    "(`bots=`, `withClient=`), `build` it (dev-loop --stack: incremental C++ build, artifact " +
    "deploy, container restart), observe it (`logs` bounded tail with optional grep, `bots`, " +
    "`db` SQL (default database characters), `console` one console command), `exec` in its " +
    "container, `up | down`, `rm` (keeps branch only - the stack's logs and client evidence are " +
    "reaped with it, so commit what must survive). `live` shows the live " +
    "stack (read-only; never build/deploy there), `template` re-snapshots the slice DB template " +
    "and quiesces the live stack ~20 s (only when asked). Slices are portless and isolated; the " +
    "client side is the `wow_client` tool.",
  // discoverable: only the slice agent's tool list pulls it in, so its schema stays out of every
  // other prompt (same reasoning as wow_db2).
  loadMode: "discoverable",
  parameters: pi.zod.object({
    op: pi.zod
      .enum(["list", "live", "template", "new", "status", "build", "logs", "console", "db", "bots", "exec", "up", "down", "rm"])
      .describe("what to do; `list`/`live`/`template` need no slice"),
    slice: pi.zod.string().optional().describe("slice name, as in `./stack.sh list` (required except list/live/template)"),
    // new
    bots: pi.zod.number().optional().describe("new: bots to auto-login (default 2)"),
    max: pi.zod.number().optional().describe("new: Bot.AutoLogin.Max"),
    branch: pi.zod.string().optional().describe("new: branch to base the worktree on (default: bots)"),
    from: pi.zod.string().optional().describe("new: base revision"),
    cloneData: pi.zod.boolean().optional().describe("new: private reflink of data/ instead of sharing it"),
    withBnetserver: pi.zod.boolean().optional().describe("new: also run the slice's bnetserver"),
    withClient: pi.zod.boolean().optional().describe("new: also stand up a headless game client (wow_client)"),
    clientDisplay: pi.zod
      .enum(["headless", "visible", "host", "wayland", "sway"])
      .optional()
      .describe("new: client display mode (default headless; see skill wow-client-slice)"),
    // build
    force: pi.zod.boolean().optional().describe("build: rebuild even with no source change"),
    buildOnly: pi.zod.boolean().optional().describe("build: stop after the build (no deploy/restart)"),
    noRestart: pi.zod.boolean().optional().describe("build: deploy but do not restart the container"),
    sqlOnly: pi.zod.boolean().optional().describe("build: only sql/ changed - apply migrations and restart"),
    // logs
    what: pi.zod
      .enum(["worldserver", "db", "client", "bnetserver"])
      .optional()
      .describe("logs: which log to read (default worldserver, the debug-level Server.log)"),
    lines: pi.zod
      .number()
      .optional()
      .describe("logs: lines to read from the end (default 200, max 5000; with grep, the last N matches of a 20000-line window)"),
    grep: pi.zod.string().optional().describe("logs/console: keep only lines matching this regex"),
    // console
    command: pi.zod.string().optional().describe("console: the console line to run, e.g. 'server info' or 'bots list'"),
    wait: pi.zod.number().optional().describe("console: seconds to hold the attach (default 8)"),
    // db / exec
    database: pi.zod
      .enum(["characters", "world", "auth", "hotfixes"])
      .optional()
      .describe("db: which database to run in (default characters)"),
    query: pi.zod.string().optional().describe("db: the SQL to run (one string)"),
    args: pi.zod.array(pi.zod.string()).optional().describe("exec: the command line inside the worldserver container"),
    // rm / template
    keepBranch: pi.zod.boolean().optional().describe("rm: keep the slice branch"),
    keepDb: pi.zod.boolean().optional().describe("rm: keep the reflinked datadir"),
    withDbStop: pi.zod.boolean().optional().describe("template: stop the live db while cloning"),
  }),

  async execute(toolCallId, params, _onUpdate, _ctx, signal) {
    const op = params.op;
    const slice = params.slice;
    if (op !== "list" && op !== "live" && op !== "template" && !slice) {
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
        if (params.clientDisplay) argv.push("--client-display", params.clientDisplay);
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
        const argv = ["rm", slice!];
        if (params.keepBranch) argv.push("--keep-branch");
        if (params.keepDb) argv.push("--keep-db");
        res = await run("./stack.sh", argv);
        break;
      }

      case "db":
        if (!params.query) throw new Error("wow_stack db needs `query` (the SQL string)");
        // stack.sh db runs `mysql -e <sql>` with no default database, so select one first.
        res = await run("./stack.sh", ["db", slice!, `USE \`${params.database ?? "characters"}\`; ${params.query}`]);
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
        // With a filter, scan a fixed generous window (the answer is often a boot line far back)
        // and return the last `lines` matches; without one, `lines` is the raw tail.
        const raw = params.grep ? 20_000 : lines;
        const r =
          what === "worldserver"
            ? await pi.exec("tail", ["-n", String(raw), `stacks/active/${slice!}/logs/worldserver/Server.log`], {
                cwd: pi.cwd,
                signal,
              })
            : await pi.exec("docker", ["logs", "--tail", String(raw), `wow-${slice!}-${what}`], {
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
          out = out
            .split("\n")
            .filter((l) => re.test(l))
            .slice(-lines)
            .join("\n");
        }
        res = { code: r.code, output: out };
        break;
      }

      case "console": {
        if (!params.command) throw new Error("wow_stack console needs `command` (one console line)");
        const secs = params.wait ?? 8;
        // The worldserver console is the container's stdin, so the repo's idiom is: pipe the line
        // into a pty running `docker attach`. `timeout` ends the attach (it never returns on EOF).
        const script =
          `printf '%s\\n' ${shq(params.command)} | timeout ${secs} script -qec ` +
          `${shq(`docker attach wow-${slice!}-worldserver`)} /dev/null`;
        const r = await pi.exec("bash", ["-c", script], { cwd: pi.cwd, signal });
        timedOut = r.code === 124;
        const lines = clean(`${r.stdout ?? ""}${r.stderr ?? ""}`)
          .split("\n")
          .filter((l) => l.trim() !== "")
          .filter((l) => !/Session terminated, killing shell|\.\.\.killed\./.test(l));
        // printf and script each echo the piped line before the console ever sees it.
        while (lines.length && lines[0].trim() === params.command.trim()) lines.shift();
        res = { code: timedOut ? 0 : r.code, output: lines.join("\n") };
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
