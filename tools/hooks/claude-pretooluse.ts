#!/usr/bin/env bun
/**
 * claude-pretooluse - the Claude Code PreToolUse adapter: reads the hook input on stdin, prints a
 * decision on stdout. Wired in `.claude/settings.json`; selftest `tools/hooks/tests/claude-pretooluse.ts`.
 *
 * Three families, each the Claude Code form of a pi mechanism:
 *
 *   * the subagent guard (`.pi/extensions/lib/subagent_guard.ts`, wow_slice.md ownership):
 *     Claude Code stamps `agent_type` on a subagent's tool calls, so the live console, integrate/
 *     promote and the live compose are refused there, and each agent's write scope is enforced.
 *   * the slice guard (`slice-rules.ts`): the wow_slice `<engine>` rules as refusals - no
 *     characters-DB writes, no `.learn`/`.aura`-style staging outside the brief's `## Staging`, no bot
 *     control of the client character, no `sleep` over 60 s, no looped client output to /dev/null.
 *   * the main session is never refused by the guard: its live-surface edits go through the `ask`
 *     permission rules in `.claude/settings.json` instead (a human confirms).
 *   * the run guard: every delegated run is attributed to a roadmap item.
 *     A `tools/delegate/delegate` call without `--item N` and a `wow_*` Agent call whose description (or,
 *     failing that, prompt) names no `item N`/`#N` are refused; an Agent call that names one opens the
 *     item's quota mark (`usage mark N start --if-absent --route … --model … --agent …`), so
 *     `roadmap record` writes the run/orchestration rows with no manual step. A `wow_*` Agent call for an
 *     item that already has a run is refused: a re-run goes through `roadmap dispatch ready`.
 *   * the observe nudge (`observe-db-nudge.ts`): a wow_slice run's single `observe <slice> db` calls are
 *     counted; past the threshold the call is allowed with a warning pointing to one `observe <slice> check`.
 *   * the slice cap: a wow_slice Agent call or a `delegate … wow_slice` launch is refused while the cap's
 *     un-held slices are up (`stack.sh running --json`, the count `stack.sh new` enforces).
 *
 * Fails open: a parse error or an unexpected input prints nothing (the normal permission flow runs).
 */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { type Approval, approvalsFile } from "./approval-record.ts";
import { refusalText, sliceRule } from "./slice-rules.ts";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";

import { GUIDANCE_PATH, addedMarkers, guidanceRefusal } from "./guidance-rules.ts";
import { type DbCounter, dbCallsIn, fileCounter, nudgeText, runKey } from "./observe-db-nudge.ts";

export type HookInput = {
  tool_name?: string;
  tool_input?: Record<string, unknown>;
  agent_type?: string;
  agent_id?: string;
  cwd?: string;
  session_id?: string;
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

/** The item's slice/tooling run count (`roadmap run status N --json`); undefined when the call fails (the guard fails open). */
export function runsOf(item: number, root: string): number | undefined {
  try {
    const p = spawnSync(join(root, "tools/roadmap/roadmap"), ["run", "status", String(item), "--json"], { encoding: "utf8", timeout: 10_000 });
    if (p.status !== 0) return undefined;
    const n = Number(JSON.parse(p.stdout).runs);
    return Number.isFinite(n) ? n : undefined;
  } catch {
    return undefined;
  }
}

/** `roadmap dispatch ready … --force` as a command: --force there is the user's, via `! <command>`. */
export function dispatchForceRefusal(cmd: string): string | undefined {
  if (!/(?:^|[;&|(\n]|\bthen|\bdo)\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:\S*\/)?roadmap\s[^;&|\n]*\bdispatch\s+ready\b[^;&|\n]*\s--force\b/.test(cmd)) return undefined;
  return 'run-guard: --force on dispatch ready is the user\'s: ask them to run it with "! <command>".';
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
 * `roadmap queue add N`: the approval is the USER's. It is refused unless an AskUserQuestion answer
 * recorded in THIS session names item N and starts with "Approve" - the review digest (findings against the
 * item's Done-when, then approve / hold / re-brief) comes first, `queue add` after the answer.
 */
export function queueApprovalRefusal(cmd: string, session: string | undefined, root: string, approvals: (root: string) => Approval[] = readApprovals): string | undefined {
  const m = cmd.match(/(?:^|[;&|(\n]|\bthen|\bdo)\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:\S*\/)?roadmap\s+queue\s+add\s+(?:--?\S+\s+(?:\S+\s+)?)*?(\d+)\b/);
  if (!m) return undefined;
  const item = Number(m[1]);
  const approved = approvals(root).filter((a) => a.item === item && (!session || a.session_id === session) && /^\s*approve/i.test(a.answer));
  if (approved.length) return undefined;
  return `approval-guard: \`queue add ${item}\` needs the user's approval in this session. Put the review to them first with AskUserQuestion (a question naming "item ${item}": what the run settled or did not against Done-when, any self-changed criteria or baseline issue; options Approve… / Hold / Re-brief), then queue on an "Approve…" answer.`;
}

/** The approvals ledger is the hook's to write, never the model's. */
export function approvalsWriteRefusal(cmd: string): string | undefined {
  // Only a command that WRITES the ledger: a redirect into it, or tee/sed -i/cp/mv/rm/truncate naming it.
  if (/>>?\s*\S*approvals\.jsonl|\b(?:tee|sed\s+-i|cp|mv|rm|truncate)\b[^;&|\n]*approvals\.jsonl/.test(cmd))
    return "approval-guard: approvals.jsonl is written only by the AskUserQuestion hook.";
  return undefined;
}

/** The run guard for an Agent call: refuse an unattributed wow_* run (or a re-run of an item that has one); mark an attributed one. */
export function agentRunDecision(ti: Record<string, unknown>, root: string, runs: (item: number, root: string) => number | undefined = runsOf): Decision {
  const type = String(ti.subagent_type ?? "general-purpose");
  const item = itemOf(String(ti.description ?? "")) ?? itemOf(String(ti.prompt ?? ""));
  if (item === undefined) {
    if (type.startsWith("wow_"))
      return {
        deny:
          `run-guard: a ${type} run must name its roadmap item (\`item N\`/\`#N\` in the description); ` +
          `\`tools/roadmap/roadmap add\` mints one.`,
      };
    return undefined;
  }
  if (type.startsWith("wow_") && (runs(item, root) ?? 0) >= 1)
    return { deny: `run-guard: item ${item} already has a delegate run; re-runs go through dispatch ready (the run gate).` };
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
    "run-guard: `tools/delegate/delegate` needs `--item N`; `tools/roadmap/roadmap add` mints one."
  );
}

export type SliceCount = { cap: number; held: number; running: { name: string; item: string }[] };

/** `stack.sh running --json` - the slice cap's count; undefined when the call fails (the guard fails open). */
export function sliceCountOf(root: string): SliceCount | undefined {
  try {
    const p = spawnSync(join(root, "stack.sh"), ["running", "--json"], { encoding: "utf8", timeout: 10_000 });
    if (p.status !== 0) return undefined;
    const c = JSON.parse(p.stdout) as SliceCount;
    return Number.isFinite(c.cap) && Array.isArray(c.running) ? c : undefined;
  } catch {
    return undefined;
  }
}

/**
 * The slice cap before a launch: a wow_slice run starts a slice, so it is refused while `cap` un-held
 * slices are up (the count `stack.sh new` enforces under its lock; this refuses before the run is paid for).
 */
export function sliceCapRefusal(root: string, count: (root: string) => SliceCount | undefined = sliceCountOf): string | undefined {
  const c = count(root);
  if (!c || c.running.length < c.cap) return undefined;
  const names = c.running.map((r) => `${r.name} (item ${r.item})`).join(", ");
  return (
    `slice-cap: ${c.running.length} of ${c.cap} slices are running (${names}); a wow_slice run would start another. ` +
    "Wait for one to hand back (./stack.sh hold), or stop or reap one (./stack.sh down|rm <name>)."
  );
}

/** A `tools/delegate/delegate` call that launches the wow_slice agent. */
export function delegatesSlice(cmd: string): boolean {
  return /(?:^|[;&|(]|\bthen|\bdo)\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:\S*\/)?tools\/delegate\/delegate(?![\w./-])[^;&|\n]*\swow_slice\b/.test(cmd)
    && !/\s(?:-h|--help)\b/.test(cmd);
}

const SLICE_AGENT = "wow_slice";
const TOOLING_AGENT = "wow_tooling";

// Live-surface routes no subagent may take (`wow_live console` is MAIN SESSION ONLY).
const SUBAGENT_LIVE_ROUTES: { re: RegExp; why: string }[] = [
  { re: /\bobserve\s+live\s+console\b/, why: "the live console belongs to the main session" },
  { re: /\bwork\.sh\s+(?:integrate|promote)\b/, why: "integrate/promote changes the live stack and is the main session's" },
  { re: /\bframework\/framework\s+(?:integration\s+integrate|promotion\s+promote|prune\s+prune)\b/, why: "integrate/promote/prune changes the shared branches or the live stack and is the main session's" },
  { re: /\bdocker\s+(?:restart|stop|kill|rm|start|attach)\b[^|;&]*\bwowmidnight-/, why: "the live containers are the human's" },
  {
    re: /\bdocker(?:-compose|\s+compose)\b(?![^|;&]*(?:stacks\/|\s-p\s+wow-|--project-name\s+wow-))/,
    why: "a bare `docker compose` addresses the live compose file",
  },
  // Command position only (as TOOLING_FORBIDDEN below): `rg pat stack.sh dev-loop.sh` reads the script, it does not run it.
  {
    re: /(?:^|[\n;&|(]|\$\()\s*(?:(?:sudo|nohup|time|env|bash|sh|exec|timeout\s+(?:-\S+\s+)*\S+|\w+=\S*)\s+)*(?:\S*\/)?dev-loop\.sh(?=[\s;&|)]|$)(?![^|;&]*--stack\b)/,
    why: "dev-loop without --stack builds and deploys the live stack",
  },
  { re: /\bstack\.sh\s+template\b/, why: "stack.sh template stops the live worldserver" },
];

// What a source-only tooling agent never runs (`.pi/agents/wow_tooling.md` boundaries).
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
 * Worktree-guard: a raw `git worktree remove` on a `.claude/worktrees/` or `.omp/worktrees/` path,
 * or a forcing `git branch` delete of a `tooling/*` / `isolate/*` branch, is refused. Those trees and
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

  // `git branch` in a delete/force form naming an owned branch (`tooling/*` or `isolate/*`).
  if (/\bgit\b[^|;&]*\bbranch\b/.test(exe)) {
    const deleting = /(?:^|\s)(?:-D\b|-d\b|--delete\b|--force\b)/.test(exe);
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

/** The history markers an Edit/Write adds to a guidance file: new text against the text it replaces. */
function guidanceAdded(tool: string, ti: Record<string, unknown>, abs: string): string[] {
  if (tool === "Edit") return addedMarkers(String(ti.old_string ?? ""), String(ti.new_string ?? ""));
  if (tool !== "Write") return [];
  let before = "";
  try {
    before = readFileSync(abs, "utf8");
  } catch {
    // a new file: everything in it is added
  }
  return addedMarkers(before, String(ti.content ?? ""));
}

export function decide(input: HookInput, root = repoRoot(), runs?: (item: number, root: string) => number | undefined, approvalsReader: (root: string) => Approval[] = readApprovals, dbCounter?: DbCounter, sliceCount: (root: string) => SliceCount | undefined = sliceCountOf): Decision {
  const tool = input.tool_name ?? "";
  const ti = input.tool_input ?? {};
  const agent = input.agent_type;
  const cwd = input.cwd ?? root;

  if (tool === "Bash") {
    const cmd = String(ti.command ?? "");
    const wt = isolateWorktreeRefusal(cmd);
    if (wt) return { deny: wt };
    const dr = delegateRefusal(cmd);
    if (dr) return { deny: dr };
    const fr = dispatchForceRefusal(cmd);
    if (fr) return { deny: fr };
    const aw = approvalsWriteRefusal(cmd);
    if (aw) return { deny: aw };
    const qa = queueApprovalRefusal(cmd, input.session_id, root, approvalsReader);
    if (qa) return { deny: qa };
    if (delegatesSlice(cmd)) {
      const cap = sliceCapRefusal(root, sliceCount);
      if (cap) return { deny: cap };
    }
    if (agent) {
      const live = withoutHelpSegments(cmd);
      for (const r of SUBAGENT_LIVE_ROUTES)
        if (r.re.test(live))
          return { deny: `subagent-guard (${agent}): ${r.why}; the live stack is the main session's. Report it to the parent instead.` };
      if (agent === SLICE_AGENT) {
        const sr = sliceRule(cmd);
        if (sr) return { deny: refusalText(sr) };
        const calls = dbCounter ? dbCallsIn(executableText(live)) : 0;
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

  if (tool === "Agent" || tool === "Task") {
    const d = agentRunDecision(ti, root, runs);
    if (d && "deny" in d) return d;
    if (String(ti.subagent_type ?? "") === SLICE_AGENT) {
      const cap = sliceCapRefusal(root, sliceCount);
      if (cap) return { deny: cap };
    }
    return d;
  }

  if (tool === "Edit" || tool === "Write" || tool === "NotebookEdit") {
    const path = String(ti.file_path ?? ti.notebook_path ?? "");
    if (/approvals\.jsonl$/.test(path)) return { deny: "approval-guard: approvals.jsonl is written only by the AskUserQuestion hook." };
    if (!path) return undefined;
    const rel = inRepo(path, root, cwd);
    if (rel === undefined) return undefined;
    if (GUIDANCE_PATH.test(rel.replace(/^\.(?:claude|omp)\/worktrees\/[^/]+\//, ""))) {
      const added = guidanceAdded(tool, ti, isAbsolute(path) ? path : resolve(cwd, path));
      if (added.length) return { deny: guidanceRefusal(rel, added) };
    }
    if (!agent) return undefined;
    if (LIVE_SURFACE.test(rel))
      return { deny: `subagent-guard (${agent}): ${rel} is a live surface; only the main session changes it, with the user's approval.` };
    // A slice owns stacks/active/<slice>/ and the raw-evidence archive, nothing else in the shared checkout.
    if (agent === SLICE_AGENT && !rel.startsWith("stacks/active/") && !/^stacks\/evidence-archive-[^/]+\//.test(rel))
      return {
        deny:
          `subagent-guard (${agent}): a slice owns stacks/active/<slice>/ and stacks/evidence-archive-*/ only; ` +
          `report the ${rel} change to the parent.`,
      };
    return undefined;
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
    const root = repoRoot();
    const d = decide(JSON.parse(raw) as HookInput, root, undefined, readApprovals, fileCounter(root));
    if (d && "mark" in d)   // fail-soft: no quota reading is no mark, never a blocked call
      spawnSync(join(repoRoot(), "tools/usage/usage"), d.mark, { stdio: "ignore", timeout: 8_000 });
    const text = render(d);
    if (text) process.stdout.write(text);
  } catch {
    // fail open
  }
}
