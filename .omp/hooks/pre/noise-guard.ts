import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";
import { bashRefusal, bigDocHint, CHEAPER, oversizeBytes } from "../../../tools/hooks/noise-rules.ts";

/**
 * noise-guard - block the handful of commands that burn a context window on this project, and say
 * what to run instead. Read-only posture: it only refuses; it never rewrites a command.
 *
 * Two families: the bash rules below (five of them) and the `read` rules that follow them: one
 * refuses a whole-file read of a >100 KB record (`docs/history/`'s archives) without a range, and
 * one warns (never blocks) on a whole-file read of a known-big working document that has a cheaper
 * entry point - `docs/{dev-stacks,traps,build-tooling,operations}.md` - see `BIG_DOC_HINTS`.
 *
 * Selftest: `.omp/hooks/tests/noise-guard.ts` - `bun run .omp/hooks/tests/noise-guard.ts` from the
 * repository root. It drives this hook directly (stub `pi`, captured handler, no session, no model)
 * over the recorded command shapes, which is how the 2026-10-01 path-scoping fix was verified.
 *
 * Why these five (all measured on this repo):
 *   * `grep -r` from the repo root walks trinitycore/ (with .git) and stacks/, ~15 s (2026-10-11; the runtime
 *     trees are symlinks since item 318, once 126 GB); `rg` from the root silently skips trinitycore/
 *     (rotated DBErrors) - gitignore does not protect a `-r`; the Server.log alone is ~160 `Bot.*`
 *     lines/min. Until 2026-10-01 `stacks/` was a fourth: 232 archived slice log dirs, 17 GB, mostly
 *     capped `DBErrors.log` rotations. Those were deleted and no new one is created (see *Slice
 *     layout* in `AGENTS.md`), so `stacks/` is now a few templates - the rule below still names it
 *     because excluding it costs nothing.
 *   * `tail -f`/`docker logs` with no window on the worldserver streams that same firehose into the
 *     session; `--since`/`--tail` (or `./stack.sh logs`) is what the repo's own guidance uses.
 *   * `cat`ting `DBErrors.log*` dumps megabytes of repeating world-data validation lines.
 */

// The rules themselves live in `tools/hooks/noise-rules.ts` (shared with the Claude Code adapter,
// `tools/hooks/claude-pretooluse.ts`); this file is the omp adapter: event shape + omp path syntax.

// A reader range selector at the end of the path: `:50`, `:50-200`, `:-60`, `:5-16,960-973`, `:raw`,
// `:conflicts`, and any of those with a trailing `:raw`.
const HAS_RANGE = /:(?:-?\d+(?:-\d*)?(?:,\d+(?:-\d*)?)*|raw|img|conflicts)(?::raw)?$/;
// A URL-ish source (local://, skill://, artifact://, agent://, http(s)://) is not a file size this
// hook can see - the tools behind those caps have their own limits.
const NOT_A_FILE = /^[a-z][a-z0-9+.-]*:\/\//i;

function tooBigToReadWhole(path: string): number | undefined {
  if (!path || NOT_A_FILE.test(path) || HAS_RANGE.test(path)) return undefined;
  return oversizeBytes(path);
}

export default function hook(pi: HookAPI): void {
  pi.on("tool_call", async (event) => {
    if (event.toolName === "read") {
      const path = String(event.input.path ?? "");
      const size = tooBigToReadWhole(path);
      if (size !== undefined) {
        return {
          block: true,
          reason:
            `noise-guard: ${Math.round(size / 1024)} KB. A whole-file read of a record this size spends ` +
            `thousands of tokens on history. Read a range (\`path:120-140\`, \`path:raw:120-140\`, ` +
            `\`path:-60\`), grep for the fact you want, or start at \`docs/history/README.md\` - it ` +
            `lists every file here with what it is. A roadmap record's \`L<n>\`/\`D<n>\` pointer names ` +
            `the archive line to read (\`roadmap show <#>\`).`,
        };
      }
      // Not a record too big to read whole, but a whole-file read of a known-big *working* document
      // still has a cheaper entry point: warn (no `block`) with the one line that names it.
      const hint =
        path !== "" && !NOT_A_FILE.test(path) && !HAS_RANGE.test(path) ? bigDocHint(path) : undefined;
      if (hint !== undefined) {
        return {
          additionalContext:
            `noise-guard: a whole-file read of ${path} spends tokens on a document with a cheaper ` +
            `entry point. Cheaper: ${hint}.`,
        };
      }
      return;
    }
    if (event.toolName !== "bash") return;
    const cmd = String(event.input.command ?? "");
    if (!cmd) return;
    // Match the effective (rtk-unwrapped) command, so a rewrite cannot route around a rule.
    const why = bashRefusal(cmd);
    if (why === undefined) return;
    return {
      block: true,
      reason:
        `noise-guard: ${why}. ${CHEAPER} The \`wow_stack\` tool gives a slice bounded ` +
        `\`logs\`/\`console\` and \`wow_client\` the game client; \`artifact://\` holds anything bulky.`,
    };
  });
}
