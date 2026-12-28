#!/usr/bin/env bun
/**
 * claude-pretooluse - the Claude Code PreToolUse adapter: reads the hook input on stdin, prints a
 * decision on stdout. Wired in `.claude/settings.json`; selftest `tools/hooks/tests/claude-pretooluse.ts`.
 *
 * The families:
 *
 *   * the subagent guard (wow_slice.md / wow_tooling.md ownership):
 *     a subagent is identified by `agent_id` (only a subagent's tool calls carry it) or by an
 *     `agent_type` of wow_slice/wow_tooling (those roles keep their scope however they are started; see
 *     `subagentOf`). The live console, integrate/promote and the live compose are refused there, and
 *     each agent's write scope is enforced. The live-route patterns match the executable text of the
 *     command (quoted prose and heredoc bodies are not matched; a `bash -c` argument is).
 *   * the slice guard (`slice-rules.ts`): the wow_slice `<engine>` rules as refusals - no
 *     characters-DB writes, no `.learn`/`.aura`-style staging outside the task's `## Staging`, no bot
 *     control of the client character, no `sleep` over 60 s, no looped client output to /dev/null.
 *   * the reader guard (`reader-rules.ts`), every session: a new script outside `tools/` and `dev-tools/` (a Write,
 *     or a Bash heredoc or redirect) that loads mplus-compare or reads both a bot event archive and the Warcraft
 *     Logs cache is refused.
 *   * the stdin guard (`openStdinRefusal`): a `cat` with nothing to read is refused in every session.
 *   * the wait guard (`wait-rules.ts`), every session: a `while`/`until` loop waiting on a `pgrep -f` or `ps | grep`
 *     pattern that matches its own command line is refused.
 *   * a top-level session is never refused by the subagent guard, including one started with an agent definition
 *     (its inputs carry `agent_type` but no `agent_id`): its live-surface edits go through the `ask`
 *     permission rules in `.claude/settings.json` instead (a human confirms).
 *   * the run guard: every slice/tooling run is attributed to a roadmap item. A `wow_*` Agent call whose
 *     description (or, failing that, prompt) names no `item N`/`#N` is refused; an attributed call passes
 *     (`roadmap record` reads the item's subagent transcripts through `usage agents`).
 *   * the dispatch redirect: a wow_slice/wow_tooling Agent call of a session that is not on the API is denied
 *     while `usage pace --json` has `billing_choice` api and `api_slice_room` above 0: its prompt goes to a file
 *     and the denial names the `tools/dispatch/dispatch run` command that starts it as a headless `claude-api`
 *     process (an Agent-tool subagent bills its parent session's way). An unreadable pace never redirects.
 *   * the pace guard: a wow_slice Agent call runs `tools/usage/usage pace --json` (`WOW_USAGE_CMD` overrides);
 *     at or over the session's slice cap it is denied with a wait reason (a deny returns to the model and the
 *     session keeps working; an ask re-prompts on every call and its refusal interrupts the turn), under it the
 *     call carries the headroom as context; a failed or slow reading makes no decision.
 *   * the queue-add guard: `roadmap queue add N` passes when the item's last run reported
 *     `acceptance: pass`, or when this session holds the user's `Approve…` answer naming item N.
 *   * the resume guard (`resume-rules.ts`): a SendMessage to a finished wow_slice run whose transcript is over
 *     100k tokens is refused with the `roadmap handoff N --slice X` command for a fresh run; a running run passes.
 *   * the observe nudge (`observe-db-nudge.ts`): a wow_slice run's single `observe <slice> db` calls are
 *     counted; past the threshold the call is allowed with a warning pointing to one `observe <slice> check`.
 *
 * Fails open: a parse error or an unexpected input prints nothing (the normal permission flow runs).
 */
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { type Approval, approvalsFile } from "./approval-record.ts";
import { readerBashRefusal, readerWriteRefusal } from "./reader-rules.ts";
import { resumeRefusal } from "./resume-rules.ts";
import { refusalText, sliceRule } from "./slice-rules.ts";
import { selfMatchingWaitRefusal } from "./wait-rules.ts";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";

import { GUIDANCE_PATH, addedCommentMarkers, addedMarkers, commentRefusal, guidanceRefusal } from "./guidance-rules.ts";
import { type DbCounter, dbCallsIn, fileCounter, nudgeText, runKey } from "./observe-db-nudge.ts";

export type HookInput = {
  tool_name?: string;
  tool_input?: Record<string, unknown>;
  agent_type?: string;
  agent_id?: string;
  cwd?: string;
  session_id?: string;
  transcript_path?: string;
};

export type Decision =
  | { deny: string }
  | { ask: string }
  | { context: string }
  | undefined;

const ITEM_RE = /\b(?:item|roadmap)\s+#?(\d{2,4})\b|(?:^|[\s(])#(\d{2,4})\b/gi;

/** The one roadmap item a text names (`item 384`, `roadmap 384`, `#384`), or undefined when it names none or several. */
export function itemOf(text: string): number | undefined {
  const nums = new Set<number>();
  for (const m of text.matchAll(ITEM_RE)) nums.add(Number(m[1] ?? m[2]));
  return nums.size === 1 ? [...nums][0] : undefined;
}

/**
 * A subagent's task: the first user message of its transcript, `<session dir>/subagents/agent-<agent_id>.jsonl`
 * beside the parent's `transcript_path` (or that path itself when it is the subagent's); for a top-level session
 * started with an agent definition (`claude -p --agent wow_slice`, a dispatched run: `agent_type`, no `agent_id`)
 * the first user message of its own `transcript_path`; undefined when unreadable.
 */
export function subagentPrompt(input: HookInput): string | undefined {
  if (!input.transcript_path) return undefined;
  let file = input.transcript_path;
  if (input.agent_id) {
    if (!/^[\w-]+$/.test(input.agent_id)) return undefined;
    const own = `agent-${input.agent_id}.jsonl`;   // the path may already be the subagent's own transcript
    if (!file.endsWith(`/${own}`)) file = join(file.replace(/\.jsonl$/, ""), "subagents", own);
  } else if (!input.agent_type) return undefined;
  try {
    for (const line of readFileSync(file, "utf8").split("\n")) {
      if (!line.trim()) continue;
      const o = JSON.parse(line) as { type?: string; isMeta?: boolean; message?: { content?: unknown } };
      if (o.type !== "user" || o.isMeta) continue;
      const c = o.message?.content;
      if (typeof c === "string") return c;
      if (Array.isArray(c)) return c.map((x) => (x && typeof x === "object" && "text" in x ? String((x as { text: unknown }).text) : "")).join("\n");
      return undefined;
    }
  } catch {
    return undefined;
  }
  return undefined;
}

/** The item's last recorded run acceptance (`roadmap run status N --json` -> last_acceptance); undefined when none or the call fails. */
export function lastAcceptanceOf(item: number, root: string): string | undefined {
  try {
    const p = spawnSync(join(root, "tools/roadmap/roadmap"), ["run", "status", String(item), "--json"], { encoding: "utf8", timeout: 10_000 });
    if (p.status !== 0) return undefined;
    const v = JSON.parse(p.stdout).last_acceptance;
    const acceptance = typeof v === "string" ? v : v?.acceptance;
    return typeof acceptance === "string" ? acceptance : undefined;
  } catch {
    return undefined;
  }
}

/** Every recorded answer (approval-record.ts), or [] when there is none yet. */
function readApprovals(root: string): Approval[] {
  try {
    return readFileSync(approvalsFile(root), "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l) as Approval);
  } catch {
    return [];
  }
}

/**
 * `roadmap queue add N`: passes when the item's last run reported `acceptance: pass` (the session's review
 * found no defect, the `wow-roadmap` skill), else it needs an AskUserQuestion answer recorded in THIS
 * session that names item N and starts with "Approve".
 */
export function queueApprovalRefusal(cmd: string, session: string | undefined, root: string, approvals: (root: string) => Approval[] = readApprovals, acceptance: (item: number, root: string) => string | undefined = lastAcceptanceOf): string | undefined {
  const m = cmd.match(/(?:^|[;&|(\n]|\bthen|\bdo)\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:\S*\/)?roadmap\s+queue\s+add\s+(?:--?\S+\s+(?:\S+\s+)?)*?(\d+)\b/);
  if (!m) return undefined;
  const item = Number(m[1]);
  if (acceptance(item, root) === "pass") return undefined;
  const approved = approvals(root).filter((a) => a.item === item && (!session || a.session_id === session) && /^\s*approve/i.test(a.answer));
  if (approved.length) return undefined;
  return `approval-guard: \`queue add ${item}\` needs either item ${item}'s last run recorded as \`acceptance: pass\` (\`roadmap run acceptance ${item} pass --source "…"\` after a review that found no defect, then queue add again) or the user's approval in this session: put the review to them with AskUserQuestion (a question naming "item ${item}": the findings by path:line and what the run settled or did not against Done-when; options Approve… / Hold / Re-run), then queue on an "Approve…" answer.`;
}

/** The approvals ledger is the hook's to write, never the model's. */
export function approvalsWriteRefusal(cmd: string): string | undefined {
  // Only a command that WRITES the ledger: a redirect into it, or tee/sed -i/cp/mv/rm/truncate naming it.
  if (/>>?\s*\S*approvals\.jsonl|\b(?:tee|sed\s+-i|cp|mv|rm|truncate)\b[^;&|\n]*approvals\.jsonl/.test(cmd))
    return "approval-guard: approvals.jsonl is written only by the AskUserQuestion hook.";
  return undefined;
}


/** The fields of `tools/usage/usage pace --json` the pace guard reads. */
export type Pace = {
  wk_used?: number | null;
  plan_pace?: number | null;
  plan_unknown?: string | null;
  api_spent?: number;
  monthly_usd?: number;
  slice_cap?: number | null;
  live_slices?: number;
  slice_room?: number | null;
  api_pace?: number;
  api_slice_cap?: number;
  live_slices_plan?: number;
  live_slices_api?: number;
  api_slice_room?: number;
  billing_choice?: string;
  billing_reason?: string;
};

/** The billing of this session: `api` when its config dir is `~/.claude-api` (the `claude-api` wrapper sets it), else `plan`. */
export function sessionBilling(env: NodeJS.ProcessEnv = process.env): "api" | "plan" {
  return /(^|\/)\.claude-api\/?$/.test(env.CLAUDE_CONFIG_DIR ?? "") ? "api" : "plan";
}

/**
 * The denial of a wow_slice run at or over the session's slice cap. It is a deny, not an ask: the session keeps
 * its loop going and retries the same call once a slice finishes or the pace shows room.
 */
export const PACE_GUARD_WAIT =
  "pace-wait: {live} wow_slice runs of plan sessions are live and the plan's weekly pace ({pace}) allows {cap}, so this run is not " +
  "started yet. This is a wait, not a failure and not a question for the user: keep the loop going (review and land " +
  "finished runs), then make this same Agent call again when a running slice of this session reports, or when room " +
  "opens. With no slice of this session running, wait for room with one Bash call, run_in_background true:\n{wait}";
/** The denial of an API-billed session at its cap: the cap comes from the API credit's pace and counts the runs of API sessions. */
export const PACE_GUARD_WAIT_API =
  "pace-wait: {live} wow_slice runs of API-billed sessions are live and the API credit's pace ({pace}) allows {cap}, " +
  "so this run is not started yet. This is a wait, not a failure and not a question for the user: keep the loop " +
  "going (review and land finished runs), then make this same Agent call again when a running slice of this session " +
  "reports, or when room opens. With no slice of this session running, wait for room with one Bash call, " +
  "run_in_background true:\n{wait}";

/** The background command that exits once `usage pace --json` shows room in `field` (`slice_room` or `api_slice_room`). */
export function paceWaitCommand(field: "slice_room" | "api_slice_room", root: string = repoRoot()): string {
  const usage = join(root.replace(/\/\.(?:claude|omp)\/worktrees\/[^/]+\/?$/, ""), "tools/usage/usage");
  return `until [ "$(${usage} pace --json | jq -r '.${field} // 0')" -gt 0 ] 2>/dev/null; do sleep 60; done; ${usage} pace`;
}
/** The context added to a wow_slice run of an API-billed session under its cap. */
export const PACE_CONTEXT_API = "pace: API ${spent} of ${monthly} this cycle ({pace} of even); room for {room} more slice runs.";
/** The context added to a wow_slice run under the cap. */
export const PACE_CONTEXT = "pace: weekly {wk}% used ({pace} of even), API ${spent} of ${monthly} this cycle; room for {room} more slice runs.";
/** The context added when the plan's pace is unknown (no reading, or a stale one): no cap applies. */
export const PACE_CONTEXT_UNKNOWN = "pace: the plan's weekly pace is unknown ({why}), so no slice cap applies; API ${spent} of ${monthly} this cycle.";

function fill(template: string, v: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (m, k: string) => (k in v ? String(v[k]) : m));
}

/** `usage pace --json` ($WOW_USAGE_CMD, else tools/usage/usage); undefined on any failure (the guard fails open). */
export function readPace(root: string): Pace | undefined {
  try {
    const argv = (process.env.WOW_USAGE_CMD ?? "").trim().split(/\s+/).filter(Boolean);
    const [cmd, ...args] = argv.length ? argv : [join(root, "tools/usage/usage")];
    const p = spawnSync(cmd!, [...args, "pace", "--json"], { encoding: "utf8", timeout: 2_000 });
    if (p.status !== 0 || !p.stdout) return undefined;
    const doc = JSON.parse(p.stdout) as Pace;
    return doc && typeof doc === "object" ? doc : undefined;
  } catch {
    return undefined;
  }
}

/** The pace guard of a wow_slice Agent call: deny with a wait at or over the cap, else name the headroom; no reading, no decision. */
export function paceDecision(pace: Pace | undefined, billing: "api" | "plan" = sessionBilling(), root: string = repoRoot()): Decision {
  if (!pace || typeof pace.live_slices !== "number") return undefined;
  const money = { spent: (pace.api_spent ?? 0).toFixed(2), monthly: Math.round(pace.monthly_usd ?? 0) };
  if (billing === "api" && typeof pace.api_slice_cap === "number" && typeof pace.api_pace === "number") {
    const live = pace.live_slices_api ?? 0;
    if (live >= pace.api_slice_cap)
      return {
        deny: fill(PACE_GUARD_WAIT_API, {
          live, pace: `${pace.api_pace.toFixed(2)} of even`, cap: pace.api_slice_cap, wait: paceWaitCommand("api_slice_room", root),
        }),
      };
    return { context: fill(PACE_CONTEXT_API, { ...money, pace: pace.api_pace.toFixed(2), room: pace.api_slice_cap - live }) };
  }
  if (typeof pace.plan_pace !== "number" || typeof pace.slice_cap !== "number")
    return { context: fill(PACE_CONTEXT_UNKNOWN, { ...money, why: pace.plan_unknown ?? "no reading" }) };
  const p = pace.plan_pace.toFixed(2);
  const live = pace.live_slices_plan ?? pace.live_slices;   // the plan cap counts plan sessions' runs, as slice_room does
  if (live >= pace.slice_cap)
    return { deny: fill(PACE_GUARD_WAIT, { live, pace: `${p} of even`, cap: pace.slice_cap, wait: paceWaitCommand("slice_room", root) }) };
  return {
    context: fill(PACE_CONTEXT, { ...money, wk: Math.round(pace.wk_used ?? 0), pace: p, room: pace.slice_cap - live }),
  };
}

/** The agents a plan session's Agent call hands to tools/dispatch/dispatch when the pace picks the API. */
const DISPATCH_AGENTS = new Set(["wow_slice", "wow_tooling"]);

/** The dispatcher's --model for an Agent call's `model` (both agent files default to sonnet); undefined: none fits. */
export function dispatchModel(model: unknown): "opus" | "sonnet" | undefined {
  if (model === undefined || model === null || model === "") return "sonnet";
  const m = String(model).toLowerCase();
  return m.includes("opus") ? "opus" : m.includes("sonnet") ? "sonnet" : undefined;
}

/**
 * Whether an Agent call goes to the dispatcher: a wow_slice/wow_tooling call of a session not itself on the API,
 * a readable pace with `billing_choice` api and `api_slice_room` above 0, and a model the dispatcher runs.
 */
export function shouldRedirect(type: string, model: unknown, pace: Pace | undefined, billing: "api" | "plan"): boolean {
  if (!DISPATCH_AGENTS.has(type) || billing === "api" || !pace) return false;
  if (pace.billing_choice !== "api" || typeof pace.api_slice_room !== "number" || pace.api_slice_room <= 0) return false;
  return dispatchModel(model) !== undefined;
}

/** A shell word: single-quoted unless it is plain. */
export function shellQuote(s: string): string {
  return /^[\w@%+=:,./-]+$/.test(s) ? s : `'${s.replace(/'/g, `'\\''`)}'`;
}

/** The runtime root: $RUNTIME_ROOT, else `wowmidnight-runtime` beside the main checkout. */
export function runtimeRoot(root: string): string {
  const main = root.replace(/\/\.(?:claude|omp)\/worktrees\/[^/]+\/?$/, "");
  return process.env.RUNTIME_ROOT || join(dirname(main), "wowmidnight-runtime");
}

export const DISPATCH_REDIRECT =
  "dispatch-redirect: the pace bills this run to the API credit ({reason}; room for {room} more API slice runs), " +
  "and an Agent-tool run bills this session's plan. Start it as a headless claude-api run instead: one Bash call " +
  "with run_in_background true, then wait for its exit notification (it prints the report path, session id, cost " +
  "and status; `{dispatch} show <run>` prints the report):\n{command}";

/** The redirect's denial: the call's prompt written under `<runtime>/dispatch/prompts/`, and the command. */
export function redirectDecision(ti: Record<string, unknown>, pace: Pace, root: string, now = new Date()): Decision {
  const type = String(ti.subagent_type);
  const model = dispatchModel(ti.model)!;
  const description = String(ti.description ?? "");
  const item = itemOf(description) ?? itemOf(String(ti.prompt ?? ""));
  const dir = join(runtimeRoot(root), "dispatch", "prompts");
  const stamp = now.toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  const file = join(dir, `${stamp}-${type}-i${item}-${Math.random().toString(16).slice(2, 8)}.md`);
  try {
    mkdirSync(dir, { recursive: true });
    writeFileSync(file, String(ti.prompt ?? ""));
  } catch {
    return undefined;   // no prompt file, no redirect: the plan's own guard decides
  }
  const dispatch = join(root.replace(/\/\.(?:claude|omp)\/worktrees\/[^/]+\/?$/, ""), "tools/dispatch/dispatch");
  const command = [dispatch, "run", "--agent", type, "--model", model, "--description", description, "--prompt-file", file]
    .map(shellQuote).join(" ");
  return { deny: fill(DISPATCH_REDIRECT, { reason: pace.billing_reason ?? "billing_choice api", room: pace.api_slice_room ?? 0, dispatch, command }) };
}

/**
 * The run guard for an Agent call: refuse an unattributed wow_* run; then the dispatch redirect for a
 * wow_slice/wow_tooling run of a plan session; then the pace guard for a wow_slice run (`pace` is read once, and
 * only for those agents).
 */
export function agentRunDecision(ti: Record<string, unknown>, pace: () => Pace | undefined = () => readPace(repoRoot()), billing: "api" | "plan" = sessionBilling(), root: string = repoRoot()): Decision {
  const type = String(ti.subagent_type ?? "general-purpose");
  const item = itemOf(String(ti.description ?? "")) ?? itemOf(String(ti.prompt ?? ""));
  if (item === undefined && type.startsWith("wow_"))
    return {
      deny:
        `run-guard: a ${type} run must name its roadmap item (\`item N\`/\`#N\` in the description); ` +
        `\`tools/roadmap/roadmap add\` mints one.`,
    };
  if (!DISPATCH_AGENTS.has(type)) return undefined;
  const doc = pace();
  if (shouldRedirect(type, ti.model, doc, billing)) {
    const d = redirectDecision(ti, doc!, root);
    if (d) return d;
  }
  if (type === "wow_slice") return paceDecision(doc, billing, root);
  return undefined;
}

const SLICE_AGENT = "wow_slice";
const TOOLING_AGENT = "wow_tooling";

/**
 * The agent type to guard when the input is a subagent's, else undefined (a top-level session, even one
 * started with an agent definition, which sets `agent_type` but never `agent_id`). A wow_slice/wow_tooling
 * type is guarded without an `agent_id` too.
 */
export function subagentOf(input: HookInput): string | undefined {
  if (input.agent_id) return input.agent_type ?? "subagent";
  if (input.agent_type === SLICE_AGENT || input.agent_type === TOOLING_AGENT) return input.agent_type;
  return undefined;
}

// Live-surface routes no subagent may take (`wow_live console` is MAIN SESSION ONLY).
const SUBAGENT_LIVE_ROUTES: { re: RegExp; raw?: RegExp; why: string }[] = [
  { re: /\bobserve\s+live\s+console\b/, why: "the live console belongs to the main session" },
  { re: /\bwork\.sh\s+(?:integrate|promote)\b/, why: "integrate/promote changes the live stack and is the main session's" },
  { re: /\bframework\/framework\s+(?:integration\s+integrate|promotion\s+promote|prune\s+prune)\b/, why: "integrate/promote/prune changes the shared branches or the live stack and is the main session's" },
  // `raw` is matched against the unmasked text: a quoted container name (`docker stop "wowmidnight-db"`) still counts.
  { re: /\bdocker\s+(?:restart|stop|kill|rm|start|attach)\b/, raw: /\bdocker\s+(?:restart|stop|kill|rm|start|attach)\b[^|;&]*\bwowmidnight-/, why: "the live containers are the human's" },
  {
    // The slice-stack exception is read from the unmasked text: a quoted `-f "stacks/active/<slice>/..."` still counts.
    re: /\bdocker(?:-compose|\s+compose)\b/,
    raw: /\bdocker(?:-compose|\s+compose)\b(?![^|;&]*(?:stacks\/|\s-p\s+["']?wow-|--project-name[\s=]+["']?wow-))/,
    why: "a bare `docker compose` addresses the live compose file",
  },
  // Command position only (as TOOLING_FORBIDDEN below): `rg pat stack.sh dev-loop.sh` reads the script, it does not run it.
  {
    re: /(?:^|[\n;&|(]|\$\()\s*(?:(?:sudo|nohup|time|env|bash|sh|exec|timeout\s+(?:-\S+\s+)*\S+|\w+=\S*)\s+)*(?:\S*\/)?dev-loop\.sh(?=[\s;&|)]|$)(?![^|;&]*--stack\b)/,
    why: "dev-loop without --stack builds and deploys the live stack",
  },
  { re: /\bstack\.sh\s+template\b/, why: "stack.sh template stops the live worldserver" },
  // Command position only: `rg pat tools/dispatch/dispatch` reads the script; `list`/`show` only read the registry.
  {
    re: /(?:^|[\n;&|(]|\$\()\s*(?:(?:sudo|nohup|time|env|bash|sh|exec|python3?|timeout\s+(?:-\S+\s+)*\S+|\w+=\S*)\s+)*(?:\S*\/)?dispatch\/dispatch\s+(?:run|resume)\b/,
    why: "starting or resuming an API run is the main session's: report the need to the parent",
  },
];

// What a source-only tooling agent never runs (`.claude/agents/wow_tooling.md` boundaries).
// Matched in command position only (start, after `;`/`&&`/`||`/`|`/`(`/`$(`/a newline, past a
// `sudo`/`timeout N`/`env`/`VAR=x`/`xargs` prefix), with heredoc bodies dropped first: a bare-word match
// refuses read-only calls (`traps show observe-console-eof-stops-worldserver`, a grep of the traps
// registry, a heredoc that edits a script's `docker` lines).
const TOOLING_FORBIDDEN =
  /(?:^|[\n;&|(]|\$\()\s*(?:(?:sudo|nohup|time|env|xargs(?:\s+-\S+)*|timeout\s+(?:-\S+\s+)*\S+|\w+=\S*)\s+)*(?:\S*\/)?(?:docker|stack\.sh|client\.sh|dev-loop\.sh|build-trinitycore\.sh|work\.sh|observe)(?=[\s;&|)]|$)/;

/** The command with every heredoc body removed (`<<EOF`, `<<-'EOF'`, `<<"EOF"` up to its terminator). */
function withoutHeredocs(cmd: string): string {
  return cmd.replace(/<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2(?=\s*(?:\n|$))/g, "<<$2");
}

/**
 * The command with every simple command that carries a `--help`/`-h` word dropped: asking a CLI for its usage
 * is read-only, so the subagent guard does not refuse `observe --help` or `observe <target> <verb> --help`.
 */
function withoutHelpSegments(cmd: string): string {
  return cmd
    .split(/(?<=[;&|\n])/)
    .filter((seg) => !/(?:^|\s)(?:--help|-h)(?=[\s;&|)]|$)/.test(seg))
    .join("");
}

// Repo-relative prefixes that are live surfaces for every subagent.
const LIVE_SURFACE = /^(?:configs\/|docker-compose\.yml$|trinitycore\/|local_sql_fixes\/)/;   // the roadmap master is outside git (the CLI gates worktree writes)

/**
 * The parts of a Bash command a shell would execute: heredoc bodies are dropped (unless the heredoc feeds
 * a shell: bash/sh/zsh/eval/source/.), and quoted spans become a placeholder (unless they are the argument
 * of `bash -c` / `sh -c` / `zsh -c` / `eval`, whose text runs); an unterminated quote masks nothing. Roadmap 575.
 */
export function executableText(cmd: string): string {
  // (a) heredoc bodies
  const lines = cmd.split("\n");
  const out: string[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]!;
    out.push(line);
    const m = /<<-?\s*(['"]?)(\w+)\1/.exec(line);
    if (!m) continue;
    const word = m[2]!;
    const feedsShell = /(?:^|[\s;&|(])(?:bash|sh|zsh|eval|source)\b|(?:^|[\s;&|(])\.\s/.test(line.slice(0, m.index));
    let j = i + 1;
    while (j < lines.length && lines[j]!.trim() !== word) j++;
    if (feedsShell) {
      for (let k = i + 1; k < Math.min(j + 1, lines.length); k++) out.push(lines[k]!);
    }
    i = j; // terminator (or end of input) consumed
  }
  const text = out.join("\n");

  // (b) quoted spans
  let res = "";
  for (let i = 0; i < text.length; ) {
    const c = text[i]!;
    if (c === "\\" && i + 1 < text.length) {
      res += c + text[i + 1];
      i += 2;
      continue;
    }
    if (c !== "'" && c !== '"') {
      res += c;
      i++;
      continue;
    }
    let j = i + 1;
    while (j < text.length && text[j] !== c) j += c === '"' && text[j] === "\\" ? 2 : 1;
    if (j >= text.length) {
      // Unterminated quote (an apostrophe in a shell-fed heredoc, say): keep the rest, fail closed.
      res += text.slice(i);
      break;
    }
    const body = text.slice(i + 1, Math.min(j, text.length));
    const runs = /(?:\b(?:bash|sh|zsh)\s+(?:-\w+\s+)*-c|\beval)\s*$/.test(res);
    res += runs ? body : "__Q__";
    i = j + 1;
  }
  return res;
}

/**
 * Stdin-guard: a `cat` that names no file and has no pipe, `<` or heredoc in front of it reads the Bash tool's own
 * stdin, which never closes: the shell never ends, and the agent that started it stays open on it.
 * A `cat` inside braces, parentheses or a loop may read a pipe further out and stays allowed.
 */
export function openStdinRefusal(cmd: string): string | undefined {
  const text = executableText(cmd).replace(/\\\n/g, " ");
  const re = /(^|;|&&|\|\||\||&|\n)[ \t]*cat((?:[ \t]+-)?(?:[ \t]*(?:\d|&)?>{1,2}[|&]?[ \t]*[^\s;&|<>()]+)*)[ \t]*(?=$|[;\n|]|&)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const before = text.slice(0, m.index + m[1]!.length).trimEnd();
    if (/(?:^|[^|])\|&?$/.test(before)) continue;
    const opened = (before.match(/[({]/g)?.length ?? 0) > (before.match(/[)}]/g)?.length ?? 0);
    const looped = (before.match(/\bdo\b/g)?.length ?? 0) > (before.match(/\bdone\b/g)?.length ?? 0);
    if (opened || looped) continue;
    return "stdin-guard: `cat" + m[2]!.trimEnd() + "` has no file, pipe or heredoc to read, so the shell waits for input forever and the agent never closes. Remove it, or name its input.";
  }
  return undefined;
}

/**
 * Worktree-guard: a raw `git worktree remove` on a `.claude/worktrees/` or `.omp/worktrees/` path,
 * or a forcing `git branch` delete of a `work/*` / `tooling/*` / `isolate/*` branch, is refused. Those trees and
 * branches belong to `tools/isolate/isolate`, whose `remove` refuses unintegrated commits (and whose
 * `hold` keeps them); a bare git removal can drop committed work that exists nowhere else.
 * The CLI itself, `slice/*` branches and every other git command stay allowed.
 */
export function isolateWorktreeRefusal(cmd: string): string | undefined {
  // The sanctioned route is never refused (it may run any of these git commands itself).
  if (/(?:^|[\s;&|`"'(])tools\/isolate\/isolate\b/.test(cmd)) return undefined;

  const why =
    "worktree-guard: owned by `tools/isolate/isolate` (a bare git removal can drop unintegrated commits); " +
    "use `tools/isolate/isolate remove <name>` or `hold <name>`.";

  // `git worktree remove` naming one of the two isolation layouts (relative or absolute).
  const exe = executableText(cmd);
  if (/\bgit\b[^|;&]*\bworktree\s+remove\b/.test(exe) && /(?:\.claude|\.omp)\/worktrees\//.test(cmd)) {
    return why;
  }

  // `git branch` in a delete/force form naming an owned branch (`work/*`, `tooling/*` or `isolate/*`).
  if (/\bgit\b[^|;&]*\bbranch\b/.test(exe)) {
    const deleting = /(?:^|\s)(?:-D\b|-d\b|--delete\b|--force\b)/.test(exe);
    const owned = /(?:^|[\s"'`])(?:refs\/heads\/)?(?:work|tooling|isolate)\/[A-Za-z0-9._-]+/.test(cmd);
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

/** A C++ source or header in the framework's tree: the clone or a slice's tree. */
const FRAMEWORK_CPP_PATH = /^(?:trinitycore|stacks\/active\/[^/]+\/tree)\/.+\.(?:cpp|h|hpp|inl)$/;

/** The history markers an Edit/Write adds to a guidance file: new text against the text it replaces. */
function guidanceAdded(tool: string, ti: Record<string, unknown>, abs: string, added: (before: string, after: string) => string[] = addedMarkers): string[] {
  if (tool === "Edit") return added(String(ti.old_string ?? ""), String(ti.new_string ?? ""));
  if (tool !== "Write") return [];
  let before = "";
  try {
    before = readFileSync(abs, "utf8");
  } catch {
    // a new file: everything in it is added
  }
  return added(before, String(ti.content ?? ""));
}

/** A rule that throws lets the call through. */
function failingOpen(rule: () => string | undefined): string | undefined {
  try {
    return rule();
  } catch {
    return undefined;
  }
}

export function decide(input: HookInput, root = repoRoot(), acceptance: (item: number, root: string) => string | undefined = lastAcceptanceOf, approvalsReader: (root: string) => Approval[] = readApprovals, dbCounter?: DbCounter): Decision {
  const tool = input.tool_name ?? "";
  const ti = input.tool_input ?? {};
  const agent = subagentOf(input);
  const cwd = input.cwd ?? root;

  if (tool === "Bash") {
    const cmd = String(ti.command ?? "");
    const wt = isolateWorktreeRefusal(cmd);
    if (wt) return { deny: wt };
    const si = openStdinRefusal(cmd);
    if (si) return { deny: si };
    const sw = failingOpen(() => selfMatchingWaitRefusal(cmd));
    if (sw) return { deny: sw };
    const aw = approvalsWriteRefusal(cmd);
    if (aw) return { deny: aw };
    const qa = queueApprovalRefusal(cmd, input.session_id, root, approvalsReader, acceptance);
    if (qa) return { deny: qa };
    const rd = failingOpen(() => readerBashRefusal(cmd, root, cwd));
    if (rd) return { deny: rd };
    if (agent) {
      const live = withoutHelpSegments(cmd);
      const exe = executableText(live);
      for (const r of SUBAGENT_LIVE_ROUTES)
        if (r.re.test(exe) && (!r.raw || r.raw.test(live)))
          return { deny: `subagent-guard (${agent}): ${r.why}; the live stack is the main session's. Report it to the parent instead.` };
      if (agent === SLICE_AGENT) {
        const sr = sliceRule(cmd, { task: () => subagentPrompt(input) });
        if (sr) return { deny: refusalText(sr) };
        const calls = dbCounter ? dbCallsIn(exe) : 0;
        if (calls) {
          const nudge = nudgeText(dbCounter!(runKey(input.agent_id, input.session_id, agent), calls), calls);
          if (nudge) return { context: nudge };
        }
      }
      if (agent === TOOLING_AGENT && TOOLING_FORBIDDEN.test(withoutHelpSegments(withoutHeredocs(cmd))))
        return { deny: `subagent-guard (${agent}): a source-only tooling agent runs no game stack; runtime acceptance is a wow_slice job.` };
    }
    return undefined;
  }

  if (tool === "SendMessage") {
    const r = resumeRefusal(ti.to, input.transcript_path, itemOf);
    return r ? { deny: r } : undefined;
  }

  if (tool === "Agent" || tool === "Task") return agentRunDecision(ti, () => readPace(root), sessionBilling(), root);

  if (tool === "Edit" || tool === "Write" || tool === "NotebookEdit") {
    const path = String(ti.file_path ?? ti.notebook_path ?? "");
    if (/approvals\.jsonl$/.test(path)) return { deny: "approval-guard: approvals.jsonl is written only by the AskUserQuestion hook." };
    if (!path) return undefined;
    const abs = isAbsolute(path) ? path : resolve(cwd, path);
    if (tool === "Write") {
      const rd = failingOpen(() => readerWriteRefusal(abs, String(ti.content ?? ""), root, cwd));
      if (rd) return { deny: rd };
    }
    const rel = inRepo(path, root, cwd);
    // A slice tree is also reached through the runtime directory `stacks/active` links to.
    const sliceRel = rel ?? /\/(stacks\/active\/[^/]+\/tree\/.+)$/.exec(abs)?.[1];
    if (sliceRel !== undefined && FRAMEWORK_CPP_PATH.test(sliceRel.replace(/^\.(?:claude|omp)\/worktrees\/[^/]+\//, ""))) {
      const added = guidanceAdded(tool, ti, abs, (b, a) => addedCommentMarkers(b, a, "cpp"));
      if (added.length) return { deny: commentRefusal(sliceRel, added) };
    }
    if (rel === undefined) return undefined;
    if (GUIDANCE_PATH.test(rel.replace(/^\.(?:claude|omp)\/worktrees\/[^/]+\//, ""))) {
      const added = guidanceAdded(tool, ti, isAbsolute(path) ? path : resolve(cwd, path));
      if (added.length) return { deny: guidanceRefusal(rel, added) };
    }
    if (!agent) return undefined;
    if (LIVE_SURFACE.test(rel))
      return { deny: `subagent-guard (${agent}): ${rel} is a live surface; only the main session changes it, with the user's approval.` };
    // A slice owns stacks/active/<slice>/ in the shared checkout; its raw evidence lives outside it, under $RUNTIME_ROOT/evidence/.
    if (agent === SLICE_AGENT && !rel.startsWith("stacks/active/"))
      return {
        deny:
          `subagent-guard (${agent}): a slice owns stacks/active/<slice>/ and $RUNTIME_ROOT/evidence/ only; ` +
          `report the ${rel} change to the parent.`,
      };
    return undefined;
  }

  return undefined;
}

export function render(d: Decision): string {
  if (!d) return "";
  const out =
    "deny" in d
      ? { hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: d.deny }
      : "ask" in d
        ? { hookEventName: "PreToolUse", permissionDecision: "ask", permissionDecisionReason: d.ask }
        : { hookEventName: "PreToolUse", additionalContext: d.context };
  return JSON.stringify({ hookSpecificOutput: out });
}

if (import.meta.main) {
  try {
    const raw = await Bun.stdin.text();
    const root = repoRoot();
    const d = decide(JSON.parse(raw) as HookInput, root, undefined, readApprovals, fileCounter(root));
    const text = render(d);
    if (text) process.stdout.write(text);
  } catch {
    // fail open
  }
}
