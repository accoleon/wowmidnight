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

/** Split a regex on its top-level alternatives (`a|b|c`, not `(a|b)|c`), for per-pattern counts. */
function topLevelAlternatives(pattern: string, cap = 10): string[] {
  const parts: string[] = [];
  let depth = 0;
  let escaped = false;
  let start = 0;
  for (let i = 0; i < pattern.length; i++) {
    const ch = pattern[i];
    if (escaped) { escaped = false; continue; }
    if (ch === "\\") { escaped = true; continue; }
    if (ch === "(") depth++;
    else if (ch === ")") depth--;
    else if (ch === "|" && depth === 0) {
      parts.push(pattern.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(pattern.slice(start));
  const nonEmpty = parts.filter((p) => p.length > 0);
  return nonEmpty.length > 1 && nonEmpty.length <= cap ? nonEmpty : [];
}

const factory: CustomToolFactory = (pi) => ({
  name: "wow_stack",
  label: "WoW slice stack",
  description:
    "Own and drive a per-slice stack (docs/dev-stacks.md): `list` every slice, `new` one " +
    "(`bots=`, `withClient=`), `build` it (dev-loop --stack: incremental C++ build, artifact " +
    "deploy, container restart), observe it (`logs` - whole-file grep with `match=tail|head|count`, " +
    "`bots`, `db` SQL (default database characters), `console` one console command, which returns " +
    "when the output goes quiet), `exec` in its " +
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
    bots: pi.zod
      .number()
      .optional()
      .describe("new: how many bots the slice runs (default 2) - sets Bot.AutoLogin.Min and .Max"),
    max: pi.zod
      .number()
      .optional()
      .describe("new: overrides the pool cap (Bot.AutoLogin.Max) alone - the online count is min(max, enabled roster entries)"),
    branch: pi.zod.string().optional().describe("new: branch to base the worktree on (default: bots)"),
    from: pi.zod.string().optional().describe("new: base revision"),
    cloneData: pi.zod.boolean().optional().describe("new: private reflink of data/ instead of sharing it"),
    withBnetserver: pi.zod.boolean().optional().describe("new: also run the slice's bnetserver"),
    withClient: pi.zod.boolean().optional().describe("new: also stand up a headless game client (wow_client)"),
    clientDisplay: pi.zod
      .enum(["headless", "visible", "host", "wayland", "sway"])
      .optional()
      .describe("new: client display mode (default sway when the host has /dev/input + the input group, else headless; see skill wow-client-slice)"),
    // build
    force: pi.zod.boolean().optional().describe("build: rebuild even with no source change"),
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
    query: pi.zod.string().optional().describe("db: the SQL to run (one string)"),
    args: pi.zod.array(pi.zod.string()).optional().describe("exec: the command line inside the worldserver container"),
    // rm / template
    keepBranch: pi.zod.boolean().optional().describe("rm: keep the slice branch"),
    keepDb: pi.zod.boolean().optional().describe("rm: keep the reflinked datadir"),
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
    if (op !== "list" && op !== "live" && op !== "template" && !slice && !(op === "rm" && params.staleHours != null)) {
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
        const argv = ["rm"];
        if (params.staleHours != null) {
          argv.push("--stale", String(params.staleHours));
        } else {
          argv.push(slice!);
          if (params.keepBranch) argv.push("--keep-branch");
          if (params.keepDb) argv.push("--keep-db");
        }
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
          if (match === "count") {
            const alts = topLevelAlternatives(params.grep);
            const patterns = alts.length ? alts : [params.grep];
            const script =
              `f=${shq(file)}; ` +
              patterns.map((p) => `printf '%s\\t%s\\n' "$(grep -acE -e ${shq(p)} "$f" || true)" ${shq(p)}`).join("; ");
            const r = await pi.exec("bash", ["-c", script], { cwd: pi.cwd, signal });
            res = { code: r.code, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
            break;
          }
          const keep = match === "head" ? `head -n ${lines}` : `tail -n ${lines}`;
          const r = await pi.exec("bash", ["-c", `grep -aE -e ${shq(params.grep)} ${shq(file)} | ${keep}`], {
            cwd: pi.cwd,
            signal,
          });
          res = { code: r.code, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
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
        // The worldserver console is the container's stdin, so the repo's idiom is: pipe the line
        // into a pty running `docker attach`. `attach` never returns on EOF, so this used to pay the
        // whole `wait` on every call (662 recorded calls, 10.0 s median) - the answer is usually
        // there in under a second. Watch the pty's output instead and stop once it has gone quiet:
        // the watchdog kills the `script` process (NOT the attach: `docker attach` proxies signals
        // to the container, so SIGKILL - which cannot be proxied - is used, and even that only ever
        // reaches `script`, whose death closes the pty exactly as today's `timeout` does).
        const script =
          `OUT=$(mktemp); ` +
          `printf '%s\\n' ${shq(params.command)} | timeout -s KILL ${secs} script -qec ` +
          `${shq(`docker attach wow-${slice!}-worldserver`)} /dev/null > "$OUT" 2>&1 & ` +
          `pid=$!; prev=-1; idle=0; ` +
          `while kill -0 "$pid" 2>/dev/null; do ` +
          `sleep 0.3; cur=$(stat -c%s "$OUT" 2>/dev/null || echo 0); ` +
          `if [ "$cur" -gt 0 ]; then ` +
          `if [ "$cur" = "$prev" ]; then idle=$((idle+1)); else idle=0; fi; ` +
          `if [ "$idle" -ge 4 ]; then kill -KILL "$pid" 2>/dev/null || true; break; fi; ` +
          `fi; prev="$cur"; done; ` +
          `wait "$pid" 2>/dev/null || true; cat "$OUT"; rm -f "$OUT"`;
        const r = await pi.exec("bash", ["-c", script], { cwd: pi.cwd, signal });
        timedOut = false;
        const outLines = clean(`${r.stdout ?? ""}${r.stderr ?? ""}`)
          .split("\n")
          .filter((l) => l.trim() !== "")
          .filter((l) => !/Session terminated, killing shell|\.\.\.killed\./.test(l));
        // The console echoes the piped line back and reprints its `TC> ` prompt after the answer
        // (observed 2026-10-01 on slice `stackverify`: `TC> server info` first, two bare `TC>` lines
        // last). Neither is the command's output - drop the leading echo (with or without the prompt
        // prefix, since printf and script each echo it) and the trailing bare prompts.
        while (outLines.length && outLines[0].replace(/^\s*TC>\s*/, "").trim() === params.command.trim()) {
          outLines.shift();
        }
        while (outLines.length && /^\s*TC>\s*$/.test(outLines[outLines.length - 1])) outLines.pop();
        // The worldserver prints its prompt and the answer with no separator, so the first surviving
        // line still carries it - `TC> TrinityCore rev. …` (measured 2026-10-01, five fresh-process
        // runs). Strip that one prefix; anything after it is the command's own output.
        if (outLines.length) outLines[0] = outLines[0].replace(/^\s*TC>\s?/, "");
        res = { code: r.code, output: outLines.join("\n") };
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
