#!/usr/bin/env bun
/**
 * claude-pretooluse - the Claude Code PreToolUse adapter: reads the hook input on stdin, prints a
 * decision on stdout. Wired in `.claude/settings.json`; selftest `tools/hooks/tests/claude-pretooluse.ts`.
 *
 * Three families, each the Claude Code form of an omp/pi mechanism:
 *
 *   * the noise rules (`noise-rules.ts`, shared with `.omp/hooks/pre/noise-guard.ts`): a Bash command
 *     that walks the 126 GB runtime trees or streams a log is refused; a whole-file Read of a >100 KB
 *     record is refused; a whole-file Read of a big working doc gets a one-line hint.
 *   * the subagent guard (`.pi/extensions/lib/subagent_guard.ts`, AGENTS.md safety contract #3/#4):
 *     Claude Code stamps `agent_type` on a subagent's tool calls, so the live console, integrate/
 *     promote and the live compose are refused there, and each agent's write scope is enforced.
 *   * the main session is never refused by the guard: its live-surface edits go through the `ask`
 *     permission rules in `.claude/settings.json` instead (a human confirms).
 *   * the run guard (roadmap 423, user 2026-10-09): every delegated run is attributed to a roadmap item.
 *     A `tools/delegate/delegate` call without `--item N` and a `wow_*` Agent call whose description (or,
 *     failing that, prompt) names no `item N`/`#N` are refused; an Agent call that names one opens the
 *     item's quota mark (`usage mark N start --if-absent --route … --model … --agent …`), so
 *     `roadmap record --commit` writes the run/orchestration rows with no manual step.
 *
 * Fails open: a parse error or an unexpected input prints nothing (the normal permission flow runs).
 */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";

import { bashRefusal, bigDocHint, CHEAPER, oversizeBytes } from "./noise-rules.ts";

export type HookInput = {
  tool_name?: string;
  tool_input?: Record<string, unknown>;
  agent_type?: string;
  cwd?: string;
};

export type Decision =
  | { deny: string }
  | { context: string }
  | { mark: string[] }
  | undefined;

// The model alias an Agent call or an agent file names -> the id a run row records. The one place to
// bump when the model generation changes; an unknown alias is kept as written.
const MODEL_IDS: Record<string, string> = {
  haiku: "claude-haiku-5-5",
  sonnet: "claude-sonnet-5-5",
  opus: "claude-opus-5-5",
  fable: "claude-fable-5-1",
};
const MAIN_MODEL = "opus";   // what an Agent call with no model and an `inherit` agent runs on

const ITEM_RE = /\b(?:item|roadmap)\s+#?(\d{2,4})\b|(?:^|[\s(])#(\d{2,4})\b/gi;

/** The one roadmap item a text names (`item 384`, `roadmap 384`, `#384`), or undefined when it names none or several. */
export function itemOf(text: string): number | undefined {
  const nums = new Set<number>();
  for (const m of text.matchAll(ITEM_RE)) nums.add(Number(m[1] ?? m[2]));
  return nums.size === 1 ? [...nums][0] : undefined;
}

/** The `model:` frontmatter of `.claude/agents/<type>.md`, or undefined (built-in agent / no file). */
function agentFileModel(root: string, type: string): string | undefined {
  const file = join(root, ".claude/agents", `${type}.md`);
  if (!existsSync(file)) return undefined;
  const m = readFileSync(file, "utf8").match(/^---\n([\s\S]*?)\n---/);
  const v = m?.[1].match(/^model:\s*(\S+)/m)?.[1];
  return v && v !== "inherit" ? v : undefined;
}

/** The run guard for an Agent call: refuse an unattributed wow_* run; mark an attributed one. */
export function agentRunDecision(ti: Record<string, unknown>, root: string): Decision {
  const type = String(ti.subagent_type ?? "general-purpose");
  const item = itemOf(String(ti.description ?? "")) ?? itemOf(String(ti.prompt ?? ""));
  if (item === undefined) {
    if (type.startsWith("wow_"))
      return {
        deny:
          `run-guard: a ${type} run must name its roadmap item (\`item N\` or \`#N\` in the description) so ` +
          `its cost lands on the item (user 2026-10-09). Mint one with \`tools/roadmap/roadmap add\` if none fits.`,
      };
    return undefined;
  }
  const alias = String(ti.model ?? "") || (type === "fork" ? "" : agentFileModel(root, type)) || MAIN_MODEL;
  const route = alias in MODEL_IDS && alias !== "fable" ? alias : "other";
  return { mark: ["mark", String(item), "start", "--if-absent", "--route", route, "--model", MODEL_IDS[alias] ?? alias, "--agent", type] };
}

/** A `tools/delegate/delegate` call with no `--item N` (help excepted). */
export function delegateRefusal(cmd: string): string | undefined {
  // the delegate as a command word (after env assignments), not a path a `cat`/`grep`/`git show` names
  if (!/(?:^|[;&|(]|\bthen|\bdo)\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:\S*\/)?tools\/delegate\/delegate(?![\w./-])/.test(cmd)) return undefined;
  if (/\s(?:-h|--help)\b/.test(cmd) || /\s--item\s+\d+\b/.test(cmd)) return undefined;
  return (
    "run-guard: `tools/delegate/delegate` needs `--item N` so the run (and its quota mark) lands on a roadmap " +
    "item (user 2026-10-09). Mint one with `tools/roadmap/roadmap add` if none fits."
  );
}

const SLICE_AGENT = "wow_slice";
const TOOLING_AGENT = "wow_tooling";

// Live-surface routes no subagent may take (safety contract #4; `wow_live console` is MAIN SESSION ONLY).
const SUBAGENT_LIVE_ROUTES: { re: RegExp; why: string }[] = [
  { re: /\bobserve\s+live\s+console\b/, why: "the live console belongs to the main session" },
  { re: /\bwork\.sh\s+(?:integrate|promote)\b/, why: "integrate/promote changes the live stack and is the main session's" },
  { re: /\bframework\/framework\s+(?:integration\s+integrate|promotion\s+promote|prune\s+prune)\b/, why: "integrate/promote/prune changes the shared branches or the live stack and is the main session's" },
  { re: /\bdocker\s+(?:restart|stop|kill|rm|start|attach)\b[^|;&]*\bwowmidnight-/, why: "the live containers are the human's" },
  {
    re: /\bdocker(?:-compose|\s+compose)\b(?![^|;&]*(?:stacks\/|\s-p\s+wow-|--project-name\s+wow-))/,
    why: "a bare `docker compose` addresses the live compose file",
  },
  { re: /\bdev-loop\.sh\b(?![^|;&]*--stack\b)/, why: "dev-loop without --stack builds and deploys the live stack" },
];

// What a source-only tooling agent never runs (`.pi/agents/wow_tooling.md` boundaries).
const TOOLING_FORBIDDEN =
  /\b(?:docker|stack\.sh|client\.sh|dev-loop\.sh|build-trinitycore\.sh|work\.sh|observe)\b/;

// Repo-relative prefixes that are live surfaces for every subagent.
const LIVE_SURFACE = /^(?:configs\/|docker-compose\.yml$|trinitycore\/|roadmap\/items\.sqlite$|local_sql_fixes\/)/;

/**
 * Worktree-guard: a raw `git worktree remove` on a `.claude/worktrees/` or `.omp/worktrees/` path,
 * or a forcing `git branch` delete of a `tooling/*` / `isolate/*` branch, is refused. Those trees and
 * branches belong to `tools/isolate/isolate`, whose `remove` refuses unintegrated commits (and whose
 * `hold` keeps them); a bare git removal can drop committed work that exists nowhere else
 * (roadmap 380). The CLI itself, `slice/*` branches and every other git command stay allowed.
 */
export function isolateWorktreeRefusal(cmd: string): string | undefined {
  // The sanctioned route is never refused (it may run any of these git commands itself).
  if (/(?:^|[\s;&|`"'(])tools\/isolate\/isolate\b/.test(cmd)) return undefined;

  const why =
    "worktree-guard: this worktree/branch is managed by `tools/isolate/isolate`. A bare git removal " +
    "can delete unintegrated commits; use `tools/isolate/isolate remove <name>` (or `hold <name>`) instead.";

  // `git worktree remove` naming one of the two isolation layouts (relative or absolute).
  if (/\bgit\b[^|;&]*\bworktree\s+remove\b/.test(cmd) && /(?:\.claude|\.omp)\/worktrees\//.test(cmd)) {
    return why;
  }

  // `git branch` in a delete/force form naming an owned branch (`tooling/*` or `isolate/*`).
  if (/\bgit\b[^|;&]*\bbranch\b/.test(cmd)) {
    const deleting = /(?:^|\s)(?:-D\b|-d\b|--delete\b|--force\b)/.test(cmd);
    const owned = /(?:^|[\s"'`])(?:refs\/heads\/)?(?:tooling|isolate)\/[A-Za-z0-9._-]+/.test(cmd);
    if (deleting && owned) return why;
  }
  return undefined;
}

function repoRoot(): string {
  const env = process.env.CLAUDE_PROJECT_DIR;
  return env && env.length ? env : resolve(dirname(new URL(import.meta.url).pathname), "../..");
}

/** The path relative to the repo root, or undefined when it lies outside it (a scratch dir, the runtime). */
function inRepo(path: string, root: string, cwd: string): string | undefined {
  const abs = isAbsolute(path) ? path : resolve(cwd, path);
  const rel = relative(root, abs);
  return rel.startsWith("..") || isAbsolute(rel) ? undefined : rel;
}

export function decide(input: HookInput, root = repoRoot()): Decision {
  const tool = input.tool_name ?? "";
  const ti = input.tool_input ?? {};
  const agent = input.agent_type;
  const cwd = input.cwd ?? root;

  if (tool === "Bash") {
    const cmd = String(ti.command ?? "");
    const why = bashRefusal(cmd);
    if (why) return { deny: `noise-guard: ${why}. ${CHEAPER}` };
    const wt = isolateWorktreeRefusal(cmd);
    if (wt) return { deny: wt };
    const dr = delegateRefusal(cmd);
    if (dr) return { deny: dr };
    if (agent) {
      for (const r of SUBAGENT_LIVE_ROUTES)
        if (r.re.test(cmd))
          return { deny: `subagent-guard (${agent}): ${r.why} (AGENTS.md safety contract #4). Report it to the parent instead.` };
      if (agent === TOOLING_AGENT && TOOLING_FORBIDDEN.test(cmd))
        return { deny: `subagent-guard (${agent}): a source-only tooling agent runs no game stack; runtime acceptance is a wow_slice job.` };
    }
    return undefined;
  }

  if (tool === "Agent" || tool === "Task") return agentRunDecision(ti, root);

  if (tool === "Edit" || tool === "Write" || tool === "NotebookEdit") {
    if (!agent) return undefined;
    const path = String(ti.file_path ?? ti.notebook_path ?? "");
    if (!path) return undefined;
    const rel = inRepo(path, root, cwd);
    if (rel === undefined) return undefined;
    if (LIVE_SURFACE.test(rel))
      return { deny: `subagent-guard (${agent}): ${rel} is a live surface (AGENTS.md safety contract #3/#4).` };
    // A slice owns stacks/active/<slice>/ and nothing else in the shared checkout.
    if (agent === SLICE_AGENT && !rel.startsWith("stacks/active/"))
      return {
        deny:
          `subagent-guard (${agent}): a slice owns stacks/active/<slice>/ only; ${rel} is the shared ` +
          `working copy (AGENTS.md safety contract #3). Report the needed change to the parent.`,
      };
    return undefined;
  }

  if (tool === "Read") {
    const path = String(ti.file_path ?? "");
    if (!path || ti.offset !== undefined || ti.limit !== undefined) return undefined;
    const abs = isAbsolute(path) ? path : join(cwd, path);
    const size = oversizeBytes(abs);
    if (size !== undefined)
      return {
        deny:
          `noise-guard: ${Math.round(size / 1024)} KB. A whole-file read of a record this size spends ` +
          `thousands of tokens on history. Read a range (offset/limit), grep for the fact you want, or ` +
          `start at docs/history/README.md. A roadmap record's L<n>/D<n> pointer names the archive line ` +
          `(tools/roadmap/roadmap show <#>).`,
      };
    let real = abs;
    try {
      real = realpathSync(abs);
    } catch {
      // a missing path: the Read itself will say so
    }
    const hint = bigDocHint(real);
    if (hint) return { context: `noise-guard: ${path} is a big working document; ${hint.replace("`:N-M`", "offset/limit")} next time.` };
  }
  return undefined;
}

export function render(d: Decision): string {
  if (!d || "mark" in d) return "";
  const out =
    "deny" in d
      ? { hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: d.deny }
      : { hookEventName: "PreToolUse", additionalContext: d.context };
  return JSON.stringify({ hookSpecificOutput: out });
}

if (import.meta.main) {
  try {
    const raw = await Bun.stdin.text();
    const d = decide(JSON.parse(raw) as HookInput);
    if (d && "mark" in d)   // fail-soft: no quota reading is no mark, never a blocked call
      spawnSync(join(repoRoot(), "tools/usage/usage"), d.mark, { stdio: "ignore", timeout: 8_000 });
    const text = render(d);
    if (text) process.stdout.write(text);
  } catch {
    // fail open
  }
}
