import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

/**
 * noise-guard - block the handful of commands that burn a context window on this project, and say
 * what to run instead. Read-only posture: it only refuses; it never rewrites a command.
 *
 * Why these five (all measured on this repo):
 *   * `grep -r`/`rg` from the repo root walks `client/` (126 GB), `data/` (30 GB) and `logs/`
 *     (rotated DBErrors) - gitignore does not protect a `-r`; the Server.log alone is ~160 `Bot.*`
 *     lines/min. Until 2026-10-01 `stacks/` was a fourth: 232 archived slice log dirs, 17 GB, mostly
 *     capped `DBErrors.log` rotations. Those were deleted and no new one is created (see *Slice
 *     layout* in `AGENTS.md`), so `stacks/` is now a few templates - the rule below still names it
 *     because excluding it costs nothing.
 *   * `tail -f`/`docker logs` with no window on the worldserver streams that same firehose into the
 *     session; `--since`/`--tail` (or `./stack.sh logs`) is what the repo's own guidance uses.
 *   * `cat`ting `DBErrors.log*` dumps megabytes of repeating world-data validation lines.
 */
const RULES: { test: (cmd: string) => boolean; why: string }[] = [
  {
    test: (c) =>
      /\b(?:grep|egrep|fgrep)\s+(?:-[a-zA-Z]*[rR][a-zA-Z]*\b)/.test(c) &&
      !/(?:^|\s)(?:client|data|logs|stacks|trinitycore|local_sql_fixes|tools|docs|dev-tools|src)\b/.test(c),
    why: "recursive grep from the repo root walks client/ (126 GB), data/ (30 GB) and logs/",
  },
  {
    test: (c) => /\b(?:rg|ag)\s+(?:--hidden\s+)?(?:\.\s*)?$/.test(c) || /\brg\s+[^|]*\s\.\s*$/.test(c),
    why: "a recursive ripgrep over the repo root walks the game client and the extracted maps",
  },
  {
    test: (c) =>
      /\btail\s+-[a-zA-Z]*f/.test(c) ||
      /\bdocker\s+logs\s+-f/.test(c) ||
      (/\bdocker\s+logs\b/.test(c) && !/--since|--tail|--until/.test(c)),
    why: "streaming/unbounded server logs",
  },
  {
    test: (c) =>
      /\b(?:cat|less|more|head|tail|bat)\b[^|]*DBErrors\.log/.test(c) &&
      // ... unless the command redirects or writes a heredoc: appending a doc block that merely
      // quotes the filename is not a read of the firehose.
      !/(?:>>?|<<)/.test(c),
    why: "DBErrors.log* is megabytes of repeating world-data validation noise",
  },
  {
    test: (c) => /\bfind\s+\/(?:\s|$)/.test(c),
    why: "find over /",
  },
];

export default function hook(pi: HookAPI): void {
  pi.on("tool_call", async (event) => {
    if (event.toolName !== "bash") return;
    const cmd = String(event.input.command ?? "");
    if (!cmd) return;
    for (const rule of RULES) {
      if (!rule.test(cmd)) continue;
      return {
        block: true,
        reason:
          `noise-guard: ${rule.why}. Cheaper: \`grep -rn <pat> <dir>\` with an explicit directory ` +
          `(e.g. trinitycore/src/server/game/Bots, docs/, .omp/skills), \`grep -c\` for a count, ` +
          `\`./stack.sh logs <slice>\` / \`--since <epoch>\` / \`--tail N\` for logs, the \`wow_stack\` tool ` +
          `for a slice (bounded \`logs\`/\`console\`) and \`wow_client\` for the game client, and ` +
          `\`artifact://\`/a file for anything bulky. ` +
          `Ask the user if you really need the raw stream.`,
      };
    }
  });
}
