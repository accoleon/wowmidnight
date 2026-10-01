import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

import { clean, consoleCommand, grepLog, shq, stripMysqlNoise } from "./lib/observe.ts";
import { subagentName } from "./lib/subagent_guard.ts";

/**
 * wow_live - the LIVE stack (`wowmidnight-*`, the one with published ports), the way `wow_stack` is
 * the per-slice one.
 *
 * Why it exists: the live stack was the only surface with no tool, so the main session reached it
 * with hand-written pipelines - measured over the recorded sessions (2026-09-29..10-01, 3,887
 * main-session bash calls): 335 live-DB queries (`docker exec wowmidnight-db mysql -uroot -ptrinitycore
 * … 2>&1 | grep -v Warning`), 173 reads of `logs/worldserver/Server.log`, 54 live console calls
 * (`docker attach`, with the per-session `q()`/`tc()` shell helpers re-invented in the same calls) and
 * 26 `docker logs`. ~15% of main-session bash, at 120-200 chars of boilerplate each.
 *
 * The boundary this encodes, and does not invent:
 *
 *   * **`console` is the main session's.** A subagent drives *its slice* through `wow_stack op=console`;
 *     the live worldserver is the human's. Refused in a subagent session, the same way the live
 *     integration/promotion ops are (`lib/subagent_guard.ts`), because a console line can mutate the
 *     live game state and log every live bot out.
 *   * **`db`, `logs` and `ready` are reads** and stay available everywhere: subagents already read the
 *     live DB by hand (`world.*`/`hotfixes.*` reference lookups, live roster checks), and refusing them
 *     would only push that traffic back into bash. `db` can still carry a write - the main session owns
 *     the live DB (`AGENTS.md`, *Safety contract* #4), so it is the caller's discipline, not the tool's.
 *   * Never builds, deploys or restarts: `framework/work.sh promote` and `./dev-loop.sh` remain the only
 *     paths that touch the live binaries (`wow_stack op=live` shows the drift).
 *
 * Everything it runs is shared with the slice path: the pty console idiom and the whole-file log scan
 * live in `lib/observe.ts`, and `ready` is `tools/stack/readiness.sh` - the ONE startup gate stack.sh,
 * dev-loop.sh and framework/work.sh already source - rather than a fourth poll loop.
 */

const WORLDSERVER = "wowmidnight-worldserver";
const DB = "wowmidnight-db";
/** The live boot marker, the same string `framework/work.sh promote` waits on. */
const BOOT_MARKER = "World initialized";

const factory: CustomToolFactory = (pi) => ({
  name: "wow_live",
  label: "WoW live stack",
  description:
    "Read the LIVE stack (the human's: published ports, the full bot pool) - the counterpart of " +
    "`wow_stack` for a slice. Ops: `db` (SQL against the live databases; default `characters`, " +
    "`world`/`auth`/`hotfixes` otherwise; any number of `;`-separated statements), `console` (one " +
    "worldserver console line - `server info`, `saveall`, `bots list` - which returns as soon as the " +
    "output goes quiet; MAIN SESSION ONLY, refused in a subagent), `logs` (bounded, greppable read of " +
    "`logs/worldserver/Server.log` or a container's stdout), `ready` (wait for the boot marker via " +
    "`tools/stack/readiness.sh`, then report the bots online; use it after any live restart instead of " +
    "a hand-rolled `for i in $(seq …); do … sleep` loop). It never builds, deploys or restarts: " +
    "`framework/work.sh promote` is the only path that changes the live binaries.",
  // discoverable, like the other project tools: the schema stays out of every prompt and the tool is
  // reached through the `xd://` catalog (or inlined for the main session via
  // `tools.xdevInlineDevices`, where it replaces ~15% of that session's bash).
  loadMode: "discoverable",
  parameters: pi.zod.object({
    op: pi.zod.enum(["db", "console", "logs", "ready"]).describe("what to do on the live stack"),
    query: pi.zod.string().optional().describe("db: the SQL to run (one string, `;`-separated statements allowed)"),
    database: pi.zod
      .enum(["characters", "world", "auth", "hotfixes"])
      .optional()
      .describe("db: which database to run in (default characters)"),
    command: pi.zod.string().optional().describe("console: the console line to run, e.g. 'server info'"),
    wait: pi.zod
      .number()
      .optional()
      .describe("console: hard cap in seconds (default 8); ready: the timeout (default 240)"),
    what: pi.zod
      .enum(["worldserver", "db", "bnetserver"])
      .optional()
      .describe("logs: which log to read (default worldserver, the host file; db/bnetserver read the container's stdout)"),
    grep: pi.zod
      .string()
      .optional()
      .describe("logs: keep only lines matching this regex - the whole Server.log is scanned, not a window"),
    match: pi.zod
      .enum(["tail", "head", "count"])
      .optional()
      .describe("logs: with grep - last N matches (default), first N, or a count per top-level alternative"),
    lines: pi.zod.number().optional().describe("logs: lines to keep (default 50, max 5000)"),
    marker: pi.zod.string().optional().describe("ready: the log line that means ready (default 'World initialized')"),
  }),

  async execute(toolCallId, params, _onUpdate, ctx, signal) {
    const exec = (file: string, argv: string[], options?: { cwd?: string; signal?: AbortSignal }) =>
      pi.exec(file, argv, options);

    let res: { code: number; output: string };

    switch (params.op) {
      case "db": {
        if (!params.query) throw new Error("wow_live db needs `query` (the SQL string)");
        // argv, not a shell: the SQL never passes through a quote layer (stack.sh's cmd_db shape).
        const r = await exec(
          "docker",
          ["exec", DB, "mysql", "-uroot", "-ptrinitycore", "-e", `USE \`${params.database ?? "characters"}\`; ${params.query}`],
          { cwd: pi.cwd, signal },
        );
        res = { code: r.code ?? 0, output: stripMysqlNoise(clean(`${r.stdout ?? ""}${r.stderr ?? ""}`)) };
        break;
      }

      case "console": {
        if (!params.command) throw new Error("wow_live console needs `command` (one console line)");
        const agent = await subagentName(pi, ctx?.sessionManager);
        if (agent !== undefined) {
          throw new Error(
            `the live console belongs to the main session, and this tool is running in the **${agent}** ` +
              `subagent session, which owns one slice and nothing else (\`AGENTS.md\`, *Safety contract* #4). ` +
              `Drive your own stack with \`wow_stack op=console\`; \`wow_live op=db|logs|ready\` stay available here.`,
          );
        }
        res = await consoleCommand({
          exec,
          cwd: pi.cwd,
          signal,
          container: WORLDSERVER,
          command: params.command,
          secs: Math.min(Math.max(params.wait ?? 8, 1), 300),
        });
        break;
      }

      case "logs": {
        const what = params.what ?? "worldserver";
        const lines = Math.min(Math.max(params.lines ?? 50, 1), 5000);
        const match = params.match ?? "tail";
        if (what === "worldserver") {
          const file = "logs/worldserver/Server.log";
          if (!params.grep) {
            const r = await exec("tail", ["-n", String(lines), file], { cwd: pi.cwd, signal });
            res = { code: r.code ?? 0, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
            break;
          }
          res = await grepLog({ exec, cwd: pi.cwd, signal, file, pattern: params.grep, lines, match });
          break;
        }
        // A container's own stdout (db/bnetserver): no host file to scan, so `docker logs` is the
        // source - the whole tail when filtering, a bounded window otherwise.
        const r = await exec(
          "docker",
          ["logs", "--tail", String(params.grep ? 100_000 : lines), `wowmidnight-${what}`],
          { cwd: pi.cwd, signal },
        );
        let out = clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim();
        if (params.grep) {
          let re: RegExp;
          try {
            re = new RegExp(params.grep);
          } catch (e) {
            throw new Error(`wow_live logs: bad grep regex: ${(e as Error).message}`);
          }
          const matched = out.split("\n").filter((l) => re.test(l));
          out = match === "head" ? matched.slice(0, lines).join("\n") : matched.slice(-lines).join("\n");
        }
        res = { code: r.code ?? 0, output: out };
        break;
      }

      case "ready": {
        const timeout = Math.min(Math.max(params.wait ?? 240, 1), 1200);
        const marker = params.marker ?? BOOT_MARKER;
        // tools/stack/readiness.sh is the ONE startup gate (stack.sh `wait_world_ready`, dev-loop.sh
        // `restart_container`, framework/work.sh `promote`): `grep -c` not `grep -q` (a `-q` SIGPIPEs
        // `docker logs` and pipefail turns that into a false "not ready"), and `--since` the
        // container's own StartedAt (a restarted container keeps its previous run's stdout). Do not
        // re-derive either here.
        const script =
          `source tools/stack/readiness.sh; t0=$(date +%s); ` +
          `if wait_for_marker ${WORLDSERVER} ${shq(marker)} ${timeout}; then ` +
          `printf 'ready (%s, %ss)\\n' "$WAIT_MARKER_REASON" "$(( $(date +%s) - t0 ))"; ` +
          `docker exec ${DB} mysql -uroot -ptrinitycore -N -B characters ` +
          `-e 'SELECT CONCAT(COUNT(*), " bots online") FROM characters WHERE online = 1;' 2>/dev/null; ` +
          `else printf 'not ready: no %s within %ss\\n' ${shq(marker)} ${timeout}; ` +
          `docker inspect -f '{{.State.Status}} restarts={{.RestartCount}} started={{.State.StartedAt}}' ` +
          `${WORLDSERVER} 2>/dev/null; exit 1; fi`;
        const r = await exec("bash", ["-c", script], { cwd: pi.cwd, signal });
        res = { code: r.code ?? 0, output: clean(`${r.stdout ?? ""}${r.stderr ?? ""}`).trim() };
        break;
      }

      default:
        throw new Error(`wow_live: unknown op ${params.op as string}`);
    }

    const ok = res.code === 0;
    const shown =
      res.output.length > 4000 ? `${res.output.slice(0, 4000)}\n…(truncated; full text in details.output)` : res.output;
    return {
      content: [{ type: "text", text: shown || `(no output; exit ${res.code})` }],
      details: {
        op: params.op,
        exitCode: res.code,
        ok,
        hint: ok
          ? params.op === "ready"
            ? "the live stack is up; the second line is the bots online"
            : params.op === "db"
              ? "live DB read; writes belong to the main session only"
              : undefined
          : "non-zero exit: the output above names the failing evidence (readiness.sh reports the container state)",
        output: res.output,
      },
      isError: !ok,
    };
  },
});

export default factory;
