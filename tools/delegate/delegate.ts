#!/usr/bin/env bun
/**
 * delegate - run one project agent headless on a cheap model (pi + DeepSeek by default) and print
 * only its final report. The harness-neutral form of pi's `task` tool: a Claude Code session calls it
 * through Bash (`run_in_background: true`), so the agent's ~150 model calls are billed to the pi
 * provider and the calling session reads one report, not the transcript.
 *
 *   tools/delegate/delegate <agent> [--model M] [--thinking L] [--effort L] [--idle-min N] [--cwd DIR] [--item N] "<task>"
 *   tools/delegate/delegate <agent> … -            (the task on stdin)
 *   tools/delegate/delegate --route claude --item N <agent>   (no task argument: the task is `roadmap brief show N`)
 *
 * The agent is `.pi/agents/<agent>.md` (frontmatter `model`, `thinkingLevel`, `tools`; body = the
 * appended system prompt). Model fallback: the agent's, else `deepseek/deepseek-flash`; thinking: the
 * agent's, else `low`. The child runs under `.pi/extensions/task/supervisor.ts` (roadmap 379: bounded
 * TERM->KILL of the whole process group; no runtime cap, item 728) with `WOW_SUBAGENT=<agent>`, which the
 * pi tools' subagent guard reads, and `WOW_RUN_PID=<delegate pid>`, which `stack.sh new` records so the stale
 * sweep never reaps a stack whose run is still alive. The full JSONL event stream is kept in the log file the last line
 * names, for when the report is not enough.
 *
 * `--item N` (roadmap 423) also writes the run to the master: `roadmap run add N --route deepseek …` with the
 * agent, model, wall-clock start/end, calls, tokens and the real $ (source `delegate:<log>`; fail-soft), and
 * opens the item's quota mark itself (`usage mark N start --if-absent`), so `roadmap record` gets
 * its run/orchestration split with no manual step. The PreToolUse hook refuses a delegate call without it.
 *
 * `--route claude` (roadmap 572) runs the agent as a background `claude -p` on the claude-personal config dir
 * (`CLAUDE_CONFIG_DIR=~/.claude-personal`, agent `.claude/agents/<agent>.md`, model: `--model`, else the agent's
 * frontmatter, else sonnet). It needs `--item N` and takes NO task argument: the task is the item's brief
 * (`roadmap brief`), which must exist (exit 2 otherwise, nothing launched); the
 * run is told to read it and to save a hand-back brief (`roadmap brief set N --source handback`). The
 * run row is billed to the model's route (sonnet|haiku|opus) and carries the API-equivalent $ (`--usd`, item 576); the amortized $ still comes from quota.
 * The run uses `--permission-mode bypassPermissions` (user 2026-10-16: an allow-list miss in `-p` is a silent
 * denial the orchestrator never sees); the project PreToolUse hook still refuses live-surface routes
 * and live writes, and a `wow_tooling` run is refused unless `--cwd` is a linked git worktree, so it cannot edit
 * the shared checkout. The row records the exact model id and the per-model split (`result.modelUsage`),
 * the cache tokens and the denials; every denial is printed at the top of the report.
 *
 * Run-waste guards (item 722), both routes: a run whose stdout is silent for `IDLE_KILL_MIN` (10) minutes (`--idle-min N`) is
 * terminated, with the reason `idle: no tool event for 10 min; run long commands in the background and
 * poll`; it is the only automatic stop (item 728 removed the 50 min cap). Every run ends with a `## Run timeline`
 * (start/end, the idle share, the waiting-on-bots share and its calls, idle gaps over 2 min, the 5 slowest tool calls) appended to the hand-back rev it saved (a new rev), or put in the partial one delegate saves when
 * it saved none; a hand-back carries one `acceptance: pass|fail|not-run` line (the partial one says `not-run`).
 *
 * Lingering background tasks (item 730), claude route: `claude -p` emits its `result` when the agent ends its turn, then
 * stays alive while a background Bash task runs. Once a `result` arrives and the run has saved its hand-back rev,
 * delegate stops the process group `END_GRACE_MS` later (a success, not a kill). Every Bash tool command runs with
 * stdin from /dev/null (`CLAUDE_CODE_SHELL_PREFIX=tools/delegate/stdin-null`), so an argless `rg`/`grep` exits at once.
 *
 * Exit: 0 the agent finished; 1 it failed, errored, timed out or was aborted; 2 usage.
 */
import { spawnSync } from "node:child_process";
import { createWriteStream, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";

import { superviseProcess } from "../../.pi/extensions/task/supervisor.ts";

const ROOT = resolve(import.meta.dir, "../..");
const DEFAULT_MODEL = "deepseek/deepseek-flash";
const DEFAULT_THINKING = "low";
export const IDLE_KILL_MIN = 10;
export const IDLE_GAP_MIN = 2;
export const WAIT_LIST_MIN = 1;
export const END_GRACE_MS = 5_000;
export const ACCEPTANCE_NOTE =
  "The hand-back must contain exactly one line `acceptance: pass|fail|not-run` (the result of your Acceptance commands). ";

/** The reason a run killed for idling reports (partial hand-back, dispatch end, report). */
export function idleReason(idleMin = IDLE_KILL_MIN): string {
  return `idle: no tool event for ${idleMin} min; run long commands in the background and poll`;
}

/** Why a supervised run was killed, else undefined. */
export function killReason(res: { idled?: boolean; aborted?: boolean }, idleMin = IDLE_KILL_MIN): string | undefined {
  if (res.idled) return idleReason(idleMin);
  if (res.aborted) return "aborted";
  return undefined;
}

export type StreamEntry = { t: number; line: string };

/** A tool call that only waits: a shell command running `sleep` (item 728). */
export const SLEEP_RE = /(^|[\s;&|(])sleep\s/;

/** A shell segment that blocks on bots (item 862): `observe <target> wait|ready` (also through a shell alias,
 * `O wait --log …`), `startcheck`, `tail -f`. Tested on each segment of the command after its leading
 * `do`/`then`/`{`/`(`, `VAR=value` and `timeout N` words. */
export const BOT_WAIT_RE = /^(\S*\bobserve\s+(\S+\s+)?(wait|ready)\b|\S+\s+(\S+\s+)?wait\s+--\w|\S*\bstartcheck(\s|$)|tail\s+(-\S+\s+)*-[fF]\b)/;
const SEGMENT_LEAD_RE = /^((do|then|else|\{|!|timeout\s+(-\S+\s+)*\S+|[A-Za-z_]\w*=\S*)\s+|\(\s*)+/;

/** The first segment of a shell command that waits on bots (BOT_WAIT_RE), without its lead words; else undefined. */
export function botWaitSegment(command: string): string | undefined {
  for (const raw of command.split(/&&|\|\||[;|\n]/)) {
    const seg = raw.trim().replace(SEGMENT_LEAD_RE, "");
    if (BOT_WAIT_RE.test(seg)) return seg;
  }
  return undefined;
}

/** Total length of the union of the intervals (overlaps counted once). */
function unionMs(spans: [number, number][], from: number): number {
  let total = 0, until = from;
  for (const [a, b] of [...spans].sort((x, y) => x[0] - y[0])) {
    if (b > until) total += b - Math.max(a, until);
    until = Math.max(until, b);
  }
  return total;
}

/** The `## Run timeline` section (item 722): start/end, the idle share (item 728: the wall time inside idle gaps
 * or `sleep` calls, overlaps counted once), the waiting-on-bots share (item 862: the wall time inside Bash calls
 * with a BOT_WAIT_RE segment, the whole call, minus the time already idle) with those calls over 1 min, every idle gap over
 * 2 min between consecutive stream events, and the 5 slowest tool calls. Computed from the lines delegate kept, each with its arrival time. No categories. */
export function buildTimeline(entries: StreamEntry[], startMs: number, endMs: number): string {
  const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");
  const min = (ms: number) => (ms / 60_000).toFixed(1);
  const gaps: string[] = [];
  const idle: [number, number][] = [];
  let prev = startMs;
  for (const e of [...entries, { t: endMs, line: "" }]) {
    if (e.t - prev > IDLE_GAP_MIN * 60_000) {
      gaps.push(`- ${iso(prev)} -> ${iso(e.t)} (${min(e.t - prev)} min)`);
      idle.push([prev, e.t]);
    }
    prev = Math.max(prev, e.t);
  }
  const open = new Map<string, { t: number; text: string; raw: string }>();
  const calls: { t: number; ms: number; text: string; raw: string }[] = [];
  const call = (t: number, name: string, input: unknown) => {
    const raw = typeof (input as any)?.command === "string" ? (input as any).command : typeof input === "string" ? input : JSON.stringify(input ?? {});
    return { t, text: `${name} ${raw}`.replace(/\s+/g, " ").trim(), raw };
  };
  const close = (id: string, t: number) => {
    const o = open.get(id);
    if (!o) return;
    open.delete(id);
    calls.push({ ...o, ms: t - o.t });
  };
  for (const [ei, e] of entries.entries()) {
    let ev: any;
    try {
      ev = JSON.parse(e.line);
    } catch {
      continue;
    }
    if (ev?.type === "assistant" && Array.isArray(ev.message?.content)) {
      for (const b of ev.message.content) {
        if (b?.type !== "tool_use") continue;
        const entry = call(e.t, String(b.name ?? "?"), b.input);
        if (typeof b.id === "string") {
          if (!open.has(b.id)) open.set(b.id, entry);
        } else calls.push({ ...entry, ms: (entries[ei + 1]?.t ?? endMs) - e.t });   // no id: until the next event
      }
    } else if (ev?.type === "user" && Array.isArray(ev.message?.content)) {
      for (const b of ev.message.content) if (b?.type === "tool_result" && typeof b.tool_use_id === "string") close(b.tool_use_id, e.t);
    } else if (ev?.type === "tool_execution_start" && typeof ev.toolCallId === "string") {
      open.set(ev.toolCallId, call(e.t, String(ev.toolName ?? "?"), ev.args));
    } else if (ev?.type === "tool_execution_end" && typeof ev.toolCallId === "string") close(ev.toolCallId, e.t);
  }
  for (const [id] of [...open]) close(id, endMs);   // still running when the stream stopped
  for (const c of calls) if (/^bash /i.test(c.text) && SLEEP_RE.test(c.text.slice(5))) idle.push([c.t, c.t + c.ms]);
  const waits = calls
    .map((c) => ({ ...c, seg: /^bash /i.test(c.text) ? botWaitSegment(c.raw) : undefined }))
    .filter((c): c is typeof c & { seg: string } => c.seg !== undefined)
    .sort((a, b) => a.t - b.t);
  const idleMs = unionMs(idle, startMs);
  const waitMs = unionMs([...idle, ...waits.map((c): [number, number] => [c.t, c.t + c.ms])], startMs) - idleMs;
  const wall = endMs - startMs;
  const longWaits = waits.filter((c) => c.ms >= WAIT_LIST_MIN * 60_000);
  const pct = (ms: number) => (wall > 0 ? Math.round((100 * ms) / wall) : 0);
  const slow = calls.sort((a, b) => b.ms - a.ms || a.t - b.t).slice(0, 5);
  return [
    "## Run timeline",
    `start: ${iso(startMs)}`,
    `end: ${iso(endMs)} (${min(wall)} min)`,
    `idle share: ${pct(idleMs)}% (${min(idleMs)} of ${min(wall)} min in idle gaps or sleep calls)`,
    `waiting-on-bots share: ${pct(waitMs)}% (${min(waitMs)} of ${min(wall)} min in calls waiting on bots, outside idle time)`,
    `calls waiting on bots over ${WAIT_LIST_MIN} min:`,
    ...(longWaits.length ? longWaits.map((c) => `- ${iso(c.t)} ${min(c.ms)} min ${c.seg.replace(/\s+/g, " ").slice(0, 80)}`) : ["(none)"]),
    `idle gaps over ${IDLE_GAP_MIN} min:`,
    ...(gaps.length ? gaps : ["(none)"]),
    "slowest tool calls:",
    ...(slow.length ? slow.map((c) => `- ${iso(c.t)} ${min(c.ms)} min ${c.text.slice(0, 80)}`) : ["(none)"]),
    "",
  ].join("\n");
}

export type AgentDef = { name: string; model?: string; thinking?: string; tools?: string[]; prompt: string };

/** The `.pi/agents/*.md` shape: `key: value` frontmatter lines, then the system prompt. */
export function parseAgent(name: string, text: string): AgentDef {
  const m = /^---\n([\s\S]*?)\n---\n?([\s\S]*)$/.exec(text);
  if (!m) return { name, prompt: text };
  const fm: Record<string, string> = {};
  for (const line of m[1].split("\n")) {
    const kv = /^([A-Za-z_]+):\s*(.*)$/.exec(line);
    if (kv) fm[kv[1]] = kv[2].replace(/^["']|["']$/g, "").trim();
  }
  const tools = fm.tools ? fm.tools.split(",").map((t) => t.trim()).filter(Boolean) : undefined;
  return { name, model: fm.model || undefined, thinking: fm.thinkingLevel || undefined, tools, prompt: m[2] };
}

/** The `usage mark` argv that opens the item's quota mark before a pi run (an open mark is kept). */
export function markArgs(item: number, agent: string, model: string): string[] {
  return [
    "mark", String(item), "start", "--if-absent", "--route", model.startsWith("deepseek/") ? "deepseek" : "other",
    "--model", model.replace(/^deepseek\//, ""), "--agent", agent,
  ];
}

/** The `roadmap run add` argv for one finished pi run (roadmap 423): route deepseek, real $, wall clock. */
export function runAddArgs(
  item: number,
  r: { agent: string; model: string; startedMs: number; endedMs: number; turns: number; tokens: number; cost: number; log: string },
): string[] {
  const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");
  const model = r.model.replace(/^deepseek\//, "");
  return [
    "run", "add", String(item), "--phase", "run", "--route", r.model.startsWith("deepseek/") ? "deepseek" : "other",
    "--model", model, "--agent", r.agent, "--started", iso(r.startedMs), "--ended", iso(r.endedMs),
    "--calls", String(r.turns), "--tokens", String(r.tokens), "--usd", r.cost.toFixed(6),
    "--source", `delegate:${basename(r.log)}`,
  ];
}

// ---- --route claude (roadmap 572): pure helpers, so the tests never launch a model

export const CLAUDE_CONFIG_SUBDIR = ".claude-personal";

/** The FIXED prompt of a claude-route run: the task lives in the brief, never on the command line. `roadmap` is
 * the main checkout's CLI by absolute path: in a worktree cwd the relative one would read (and write the
 * hand-back into) the branch's own copy of the master. */
export function claudePrompt(n: number, roadmap = "tools/roadmap/roadmap"): string {
  return (
    `You are running roadmap item ${n}. Run \`${roadmap} brief show ${n}\` and do exactly what that brief says. ` +
    `\`${roadmap} vplan show ${n}\` is the live verification run after delivery: make your acceptance prove the same ` +
    `expected output in the slice. ` +
    `When finished, write a hand-back brief for the next run to a file and save it with ` +
    `\`${roadmap} brief set ${n} --file <file> --source handback\` ` +
    `(sections: Goal, Files, Acceptance, Do not touch, Prior evidence - what was done, what is left, the evidence paths). ` +
    ACCEPTANCE_NOTE +
    `End with a concise report.`
  );
}

/** The billing route of a Claude model alias or id (item_runs.route is a closed set). */
export function claudeRoute(model: string): string {
  const m = /sonnet|haiku|opus/.exec(model.toLowerCase());
  return m ? m[0] : "other";
}

/** The `claude --effort` levels. */
export const EFFORT_LEVELS = ["low", "medium", "high", "xhigh", "max"];

/** `claude -p` argv for one background run (the prompt is the last argument). */
export function claudeArgs(agent: string, model: string | undefined, item: number, roadmap?: string, effort?: string): string[] {
  const a = ["-p", "--agent", agent, "--output-format", "stream-json", "--verbose", "--permission-mode", "bypassPermissions"];
  if (model) a.push("--model", model);
  if (effort) a.push("--effort", effort);
  a.push(claudePrompt(item, roadmap));
  return a;
}

/** The `roadmap dispatch end` argv a fire-and-forget run (WOW_DISPATCH_ITEM == its item) reports its end with
 * (item 574); undefined when this run was not dispatched. */
export function dispatchEndArgs(env: Record<string, string | undefined>, item: number, failed: boolean, why?: string, exitCode = 1): string[] | undefined {
  if (env.WOW_DISPATCH_ITEM !== String(item)) return undefined;
  const a = ["dispatch", "end", String(item), "--exit", failed ? String(exitCode) : "0"];
  if (failed && why) a.push("--error", why.slice(0, 300));
  return a;
}

export function claudeMarkArgs(item: number, agent: string, model: string): string[] {
  return ["mark", String(item), "start", "--if-absent", "--route", claudeRoute(model), "--model", model, "--agent", agent];
}

export function claudeRunAddArgs(
  item: number,
  r: { agent: string; model: string; startedMs: number; endedMs: number; turns: number; tokens: number; log: string;
    modelId?: string; models?: ModelRow[]; denials?: number; usd?: number; note?: string },
): string[] {
  const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");
  const a = [
    "run", "add", String(item), "--phase", "run", "--route", claudeRoute(r.modelId || r.model), "--model", r.model, "--agent", r.agent,
    "--started", iso(r.startedMs), "--ended", iso(r.endedMs), "--calls", String(r.turns), "--tokens", String(r.tokens),
    "--source", `delegate:${basename(r.log)}`,
  ];
  if (r.modelId) a.push("--model-id", r.modelId);
  if (r.models?.length) a.push("--models", JSON.stringify(r.models));
  if (r.denials !== undefined) a.push("--denials", String(r.denials));
  if (r.usd !== undefined && Number.isFinite(r.usd)) a.push("--usd", r.usd.toFixed(6));
  if (r.note) a.push("--note", r.note);
  return a;
}

/** One `item_run_models` row (roadmap schema 7). */
export type ModelRow = {
  model_id: string; input_tokens: number; output_tokens: number; cache_read: number; cache_create: number; usd_api?: number;
};
export type Denial = { tool: string; input: string };
export type ClaudeResult = {
  final: string; turns: number; tokens: number; cost: number; isError: boolean; seen: boolean;
  initModel: string; models: ModelRow[]; denials: Denial[];
  /** No `result` event (timed out / killed): folded from deduped assistant events; tokens only, no $ (item 576). */
  partial: boolean;
};

/** The primary model id: the split's most-output row, else the init event's model. */
export function primaryModel(r: ClaudeResult): string {
  return r.models[0]?.model_id ?? r.initModel;
}

/** One line per denial: the tool and the first 160 chars of its input. */
export function denialLines(d: Denial[]): string[] {
  return d.map((x) => `- ${x.tool}: ${x.input.length > 160 ? `${x.input.slice(0, 157)}...` : x.input}`);
}

/** Fold stream-json lines into the final `result` event's facts (the last result wins). */
export function parseClaudeStream(lines: Iterable<string>): ClaudeResult {
  const out: ClaudeResult = { final: "", turns: 0, tokens: 0, cost: 0, isError: false, seen: false, initModel: "", models: [], denials: [], partial: false };
  const asst = new Map<string, any>();
  for (const line of lines) {
    if (!line.trim()) continue;
    let ev: any;
    try {
      ev = JSON.parse(line);
    } catch {
      continue;
    }
    if (ev?.type === "system" && ev.subtype === "init" && typeof ev.model === "string") out.initModel = ev.model;
    if (ev?.type === "assistant" && typeof ev.message?.id === "string") asst.set(ev.message.id, ev.message);
    if (ev?.type !== "result") continue;
    out.seen = true;
    out.final = typeof ev.result === "string" ? ev.result : "";
    out.turns = Number(ev.num_turns ?? 0);
    out.cost = Number(ev.total_cost_usd ?? 0);
    out.tokens = Number(ev.usage?.input_tokens ?? 0) + Number(ev.usage?.output_tokens ?? 0);
    out.isError = !!ev.is_error || (typeof ev.subtype === "string" && ev.subtype !== "success");
    const mu = ev.modelUsage && typeof ev.modelUsage === "object" ? ev.modelUsage : {};
    out.models = Object.entries(mu as Record<string, any>)
      .map(([id, u]) => ({
        model_id: id,
        input_tokens: Number(u?.inputTokens ?? 0),
        output_tokens: Number(u?.outputTokens ?? 0),
        cache_read: Number(u?.cacheReadInputTokens ?? 0),
        cache_create: Number(u?.cacheCreationInputTokens ?? 0),
        usd_api: Number(u?.costUSD ?? 0),
      }))
      .sort((a, b) => b.output_tokens - a.output_tokens || a.model_id.localeCompare(b.model_id));
    out.denials = (Array.isArray(ev.permission_denials) ? ev.permission_denials : []).map((d: any) => ({
      tool: String(d?.tool_name ?? "?"),
      input: JSON.stringify(d?.tool_input ?? {}),
    }));
  }
  if (!out.seen && asst.size > 0) {
    out.partial = true;
    out.turns = asst.size;
    const by = new Map<string, ModelRow>();
    for (const m of asst.values()) {
      const id = typeof m.model === "string" ? m.model : "unknown";
      const row = by.get(id) ?? { model_id: id, input_tokens: 0, output_tokens: 0, cache_read: 0, cache_create: 0 };
      row.input_tokens += Number(m.usage?.input_tokens ?? 0);
      row.output_tokens += Number(m.usage?.output_tokens ?? 0);
      row.cache_read += Number(m.usage?.cache_read_input_tokens ?? 0);
      row.cache_create += Number(m.usage?.cache_creation_input_tokens ?? 0);
      by.set(id, row);
    }
    out.models = [...by.values()].sort((a, b) => b.output_tokens - a.output_tokens || a.model_id.localeCompare(b.model_id));
    out.tokens = out.models.reduce((n, m) => n + m.input_tokens + m.output_tokens, 0);
  }
  return out;
}

/** The last `n` assistant text blocks of a stream-json transcript, oldest first (deduped by message id + block index). */
export function lastAssistantTexts(lines: Iterable<string>, n = 5): string[] {
  const seen = new Map<string, string>();
  for (const line of lines) {
    if (!line.trim()) continue;
    let ev: any;
    try {
      ev = JSON.parse(line);
    } catch {
      continue;
    }
    if (ev?.type !== "assistant" || !Array.isArray(ev.message?.content)) continue;
    ev.message.content.forEach((b: any, i: number) => {
      if (b?.type === "text" && typeof b.text === "string" && b.text.trim()) seen.set(`${ev.message.id ?? seen.size}:${i}`, b.text.trim());
    });
  }
  return [...seen.values()].slice(-n);
}

/** The slice a wow_slice run created: the name in its (last) `./stack.sh new <name>` Bash call / wow_stack `new` args. */
export function sliceFromStream(lines: Iterable<string>): string | undefined {
  let slice: string | undefined;
  for (const line of lines) {
    if (!line.includes("new")) continue;
    let ev: any;
    try {
      ev = JSON.parse(line);
    } catch {
      continue;
    }
    if (ev?.type !== "assistant" || !Array.isArray(ev.message?.content)) continue;
    for (const b of ev.message.content) {
      if (b?.type !== "tool_use") continue;
      const m = /\bstack\.sh\s+new\s+([\w.-]+)/.exec(String(b.input?.command ?? ""));
      if (m) slice = m[1];
    }
  }
  return slice;
}

/** True for a stream-json `result` event line (the agent ended its turn). */
export function isResultLine(line: string): boolean {
  if (!line.includes('"result"')) return false;
  try {
    return JSON.parse(line)?.type === "result";
  } catch {
    return false;
  }
}

/** True when `roadmap brief log N` shows a `handback` rev saved at or after `startedMs` (second resolution). */
export function handbackSavedSince(logText: string, startedMs: number): boolean {
  for (const l of logText.split("\n")) {
    const m = /^rev\s+\d+\s+(\S+)\s+handback\b/.exec(l);
    if (m && Date.parse(m[1]!) >= Math.floor(startedMs / 1000) * 1000) return true;
  }
  return false;
}

/** The brief body saved when a run is killed before it wrote its own hand-back (item 698). */
export function partialHandbackText(o: {
  item: number; minutes: number; why: string; treeLabel: string; status: string; gitLog: string;
  texts: string[]; denials: Denial[]; skipped?: string; log: string; timeline?: string;
}): string {
  return [
    `PARTIAL hand-back: run killed at ${o.minutes} min (${o.why})`,
    "acceptance: not-run",
    "",
    `# Item ${o.item}: partial hand-back (written by delegate, not by the run)`,
    "",
    `## Tree: ${o.treeLabel}`,
    o.skipped ? o.skipped : `git status --short:\n\`\`\`\n${o.status.replace(/\n+$/, "") || "(clean)"}\n\`\`\`\ngit log --oneline -5:\n\`\`\`\n${o.gitLog.trim() || "(none)"}\n\`\`\``,
    "",
    "## Last assistant messages",
    ...(o.texts.length ? o.texts.map((t, i) => `${i + 1}. ${t.length > 1500 ? `${t.slice(0, 1497)}...` : t}`) : ["(none in the stream)"]),
    "",
    "## Denials",
    ...(o.denials.length ? denialLines(o.denials) : ["(none)"]),
    "",
    `Transcript: ${o.log}`,
    "",
    ...(o.timeline ? [o.timeline] : []),
  ].join("\n");
}

/** Hand-back + timeline (item 722): append `## Run timeline` to the hand-back rev the run saved (a new rev), else save a
 * partial one carrying it. `why` is why the run ended without its own hand-back. Returns a one-line note. */
function finalizeHandback(item: number, agentName: string, cwd: string, lines: string[], r: ClaudeResult, startedMs: number, why: string, logPath: string, timeline: string, piRoute = false): string {
  const roadmap = join(ROOT, "tools/roadmap/roadmap");
  const bl = spawnSync(roadmap, ["brief", "log", String(item)], { encoding: "utf8", timeout: 15_000 });
  const setBrief = (body: string) => {
    const f = join(tmpdir(), `delegate-handback-${item}-${Date.now()}.md`);
    writeFileSync(f, body);
    const set = spawnSync(roadmap, ["brief", "set", String(item), "--file", f, "--source", "handback"], { encoding: "utf8", timeout: 15_000 });
    rmSync(f, { force: true });
    return set;
  };
  if (bl.status === 0 && handbackSavedSince(bl.stdout ?? "", startedMs)) {
    const cur = spawnSync(roadmap, ["brief", "show", String(item)], { encoding: "utf8", timeout: 15_000 });
    if (cur.status !== 0) return "hand-back kept; timeline NOT appended (brief show failed)";
    if (cur.stdout.includes("## Run timeline")) return "hand-back kept (already has a timeline)";
    const own = cur.stdout.replace(/\n+$/, "");
    const set = setBrief(`${own}\n\nTranscript: ${logPath}\n\n${timeline}`);
    return set.status === 0 ? "run timeline appended to the hand-back as the next brief rev" : `run timeline NOT appended: ${(set.stderr || "").trim().split("\n").pop()}`;
  }
  const slice = agentName === "wow_slice" && !piRoute ? sliceFromStream(lines) : undefined;
  const tree = slice ? join(ROOT, "stacks/active", slice, "tree") : cwd;
  const g = (a: string[]) => {
    const x = spawnSync("git", ["-C", tree, ...a], { encoding: "utf8", timeout: 15_000 });
    return x.status === 0 ? (x.stdout ?? "") : `(git ${a[0]} failed: ${(x.stderr ?? "").trim().slice(0, 120)})`;
  };
  const skipped = piRoute
    ? "tree skipped: pi route."
    : agentName === "wow_slice" && !slice ? "slice tree skipped: no `./stack.sh new <name>` call in the stream, so the slice name is unknown." : undefined;
  const body = partialHandbackText({
    item, minutes: Math.round((Date.now() - startedMs) / 60_000), why, treeLabel: skipped ? "(unknown slice)" : tree,
    status: skipped ? "" : g(["status", "--short"]), gitLog: skipped ? "" : g(["log", "--oneline", "-5"]),
    texts: lastAssistantTexts(lines, 5), denials: r.denials, skipped, log: logPath, timeline,
  });
  const set = setBrief(body);
  return set.status === 0 ? `partial hand-back saved as the next brief rev (${why})` : `partial hand-back NOT saved: ${(set.stderr || "").trim().split("\n").pop()}`;
}

/** A usage error message for the claude route's argument shape, else undefined. */
/** A wow_tooling run must not run in the shared checkout: its cwd must be a linked git worktree. */
export function claudeCwdError(agent: string, gitDir: string | undefined, commonDir: string | undefined): string | undefined {
  if (agent !== "wow_tooling") return undefined;
  if (!gitDir || !commonDir) return "--route claude wow_tooling needs --cwd inside a git worktree (git worktree add .claude/worktrees/<name> -b tooling/<name>)";
  if (resolve(gitDir) === resolve(commonDir)) {
    return "--route claude wow_tooling runs with bypassPermissions, so it is refused in the shared checkout: pass --cwd .claude/worktrees/<name> (git worktree add .claude/worktrees/<name> -b tooling/<name>)";
  }
  return undefined;
}

export function claudeUsageError(item: number | undefined, positional: string[]): string | undefined {
  if (item === undefined) return "--route claude needs --item N (the task is that item's brief)";
  if (positional.length !== 1) return "--route claude takes <agent> only (no task argument: the task is `roadmap brief show N`)";
  return undefined;
}

/** True when item N's brief log shows a hand-back saved since `startedMs` (the pi route appends a timeline only then). */
function existsHandback(item: number, startedMs: number): boolean {
  const bl = spawnSync(join(ROOT, "tools/roadmap/roadmap"), ["brief", "log", String(item)], { encoding: "utf8", timeout: 15_000 });
  return bl.status === 0 && handbackSavedSince(bl.stdout ?? "", startedMs);
}

function usage(code: number): never {
  const head = readFileSync(new URL(import.meta.url).pathname, "utf8").split("\n").slice(2, 10);
  (code ? console.error : console.log)(head.map((l) => l.replace(/^ \* ?/, "")).join("\n"));
  process.exit(code);
}

/** An early refusal (before the run starts): record the real reason on a dispatched row (item 673), return 2. */
function refuseEarly(item: number, why: string): number {
  const de = dispatchEndArgs(process.env, item, true, why.split("\n").filter((l) => l.trim()).slice(-1)[0] ?? why, 2);
  if (de) spawnSync(join(ROOT, "tools/roadmap/roadmap"), de, { encoding: "utf8", timeout: 15_000 });
  return 2;
}

async function mainClaude(agentName: string, item: number, model: string | undefined, cwd: string, idleMin: number, effort?: string): Promise<number> {
  const file = join(ROOT, ".claude/agents", `${agentName}.md`);
  if (!existsSync(file)) {
    console.error(`delegate: no agent ${file}`);
    return refuseEarly(item, `delegate: no agent ${file}`);
  }
  const bs = spawnSync(join(ROOT, "tools/roadmap/roadmap"), ["brief", "show", String(item)], { encoding: "utf8", timeout: 15_000 });
  if (bs.status !== 0 || !(bs.stdout ?? "").trim()) {
    console.error(`delegate: item ${item} has no brief (roadmap brief set ${item}); nothing launched`);
    return refuseEarly(item, `no brief for item ${item}`);
  }
  const git = (arg: string) => {
    const g = spawnSync("git", ["-C", cwd, "rev-parse", arg], { encoding: "utf8", timeout: 5_000 });
    return g.status === 0 ? resolve(cwd, g.stdout.trim()) : undefined;
  };
  const cwdBad = claudeCwdError(agentName, git("--git-dir"), git("--git-common-dir"));
  if (cwdBad) {
    console.error(`delegate: ${cwdBad}; nothing launched`);
    return refuseEarly(item, cwdBad);
  }
  const agent = parseAgent(agentName, readFileSync(file, "utf8"));
  const useModel = model ?? agent.model ?? "sonnet";

  const logDir = join(process.env.WOW_STATE_DIR ?? join(homedir(), ".cache/wowmidnight"), "delegate");
  mkdirSync(logDir, { recursive: true });
  const logPath = join(logDir, `${new Date().toISOString().replace(/[:.]/g, "-")}-${agentName}.jsonl`);
  const log = createWriteStream(logPath);
  const mk = spawnSync(join(ROOT, "tools/usage/usage"), claudeMarkArgs(item, agentName, useModel), { encoding: "utf8", timeout: 10_000 });
  if (mk.status === 0 && mk.stdout?.trim()) console.log(mk.stdout.trim());

  const lines: string[] = [];
  const entries: StreamEntry[] = [];
  let buf = "", stderr = "";
  const startedMs = Date.now();
  const end = new AbortController();
  let endTimer: ReturnType<typeof setTimeout> | undefined;
  const res = await superviseProcess({
    command: "claude",
    args: claudeArgs(agentName, useModel, item, join(ROOT, "tools/roadmap/roadmap"), effort),
    cwd,
    env: {
      ...process.env, CLAUDE_CONFIG_DIR: join(homedir(), CLAUDE_CONFIG_SUBDIR), CLAUDE_CODE_SHELL_PREFIX: join(ROOT, "tools/delegate/stdin-null"),
      WOW_SUBAGENT: agentName, WOW_ITEM: String(item), WOW_RUN_PID: String(process.pid),
    },
    idleMs: idleMin * 60_000,
    endSignal: end.signal,
    onStdout: (chunk) => {
      log.write(chunk);
      buf += chunk;
      const parts = buf.split("\n");
      buf = parts.pop() ?? "";
      lines.push(...parts);
      const t = Date.now();
      for (const line of parts) entries.push({ t, line });
      // The turn ended with the hand-back saved: a background task must not keep the run alive.
      if (!endTimer && parts.some(isResultLine) && existsHandback(item, startedMs)) endTimer = setTimeout(() => end.abort(), END_GRACE_MS);
    },
    onStderr: (chunk) => {
      stderr += chunk;
    },
  });
  clearTimeout(endTimer);
  lines.push(buf);
  if (buf.trim()) entries.push({ t: Date.now(), line: buf });
  await new Promise<void>((resolve) => log.end(resolve));
  const r = parseClaudeStream(lines);
  const killed = killReason(res, idleMin);
  const failed = res.exitCode !== 0 || res.idled || res.aborted || !!res.spawnError || r.isError || !r.seen;
  const modelId = primaryModel(r);
  if (r.denials.length) console.log(`[delegate: ${r.denials.length} tool call(s) DENIED in this run]\n${denialLines(r.denials).join("\n")}\n`);
  console.log(r.final || "(no final report)");
  if (res.ended) console.log(`\n[delegate: result and hand-back seen; stopped what was still running ${END_GRACE_MS / 1000} s later]`);
  if (failed) {
    const why = res.spawnError ?? killed ?? stderr.trim().split("\n").slice(-3).join(" | ");
    console.log(`\n[delegate FAILED: ${why || `exit ${res.exitCode}`}]`);
  }
  console.log(
    r.partial
      ? `\ndelegate cost: partial, $ unavailable, ${r.turns} turns, ${r.tokens} tokens`
      : r.seen
      ? `\ndelegate cost: $${r.cost.toFixed(4)} API-equivalent, ${r.turns} turns, model ${modelId || useModel}` +
          (r.models.length > 1 ? ` (+ ${r.models.slice(1).map((m) => m.model_id).join(", ")})` : "")
      : "\ndelegate cost: unavailable",
  );
  if ((r.seen || r.partial) && r.turns > 0) {
    const ra = spawnSync(
      join(ROOT, "tools/roadmap/roadmap"),
      claudeRunAddArgs(item, {
        agent: agentName, model: useModel, startedMs, endedMs: Date.now(), turns: r.turns, tokens: r.tokens, log: logPath,
        modelId, models: r.models, denials: r.denials.length,
        ...(r.partial
          ? { note: "partial: no result event" }
          : { usd: r.cost > 0 ? r.cost : r.models.reduce((n, m) => n + (m.usd_api ?? 0), 0) }),
      }),
      { encoding: "utf8", timeout: 15_000 },
    );
    console.log(ra.status === 0 ? `\n${ra.stdout.trim()}` : `\n[delegate: run row for item ${item} not written: ${(ra.stderr || "").trim().split("\n").pop()}]`);
  }
  const endedMs = Date.now();
  console.log(`\n[delegate: ${finalizeHandback(item, agentName, cwd, lines, r, startedMs, killed ?? "ended without a hand-back", logPath, buildTimeline(entries, startedMs, endedMs))}]`);
  const hb = spawnSync(join(ROOT, "tools/usage/usage"), ["handback", "--run-end", String(item)], { encoding: "utf8", timeout: 10_000 });
  if (hb.status === 0 && hb.stdout?.trim()) console.log(`\n${hb.stdout.trim()}`);
  const ah = spawnSync(join(ROOT, "tools/stack/autohold"), ["--item", String(item), "--transcript", logPath], { encoding: "utf8", timeout: 120_000 });
  const out = `${ah.stdout ?? ""}${ah.stderr ?? ""}`.trim();
  if (out) console.error(out);
  const de = dispatchEndArgs(process.env, item, failed, failed ? (res.spawnError ?? killed ?? (stderr.trim().split("\n").slice(-1)[0] || `exit ${res.exitCode}`)) : undefined);
  if (de) {
    const dr = spawnSync(join(ROOT, "tools/roadmap/roadmap"), de, { encoding: "utf8", timeout: 15_000 });
    console.log(dr.status === 0 ? `\n${dr.stdout.trim()}` : `\n[delegate: dispatch end for item ${item} not recorded: ${(dr.stderr || "").trim().split("\n").pop()}]`);
  }
  console.log(
    `\n[delegate: route=claude agent=${agentName} model=${modelId || useModel} turns=${r.turns} tokens=${r.tokens} ` +
      `denials=${r.denials.length} ` +
      `cost=$${r.cost.toFixed(4)} exit=${res.exitCode} log=${logPath}]`,
  );
  return failed ? 1 : 0;
}

async function main(argv: string[]): Promise<number> {
  let model: string | undefined, thinking: string | undefined, effort: string | undefined, cwd = ROOT;
  let item: number | undefined, route = "pi", idleMin = IDLE_KILL_MIN;
  const pos: string[] = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "--help") usage(0);
    else if (a === "--model") model = argv[++i];
    else if (a === "--thinking") thinking = argv[++i];
    else if (a === "--effort") effort = argv[++i];
    else if (a === "--cwd") cwd = resolve(argv[++i]);
    else if (a === "--idle-min") idleMin = Number(argv[++i]);
    else if (a === "--item") item = Number(argv[++i]);
    else if (a === "--route") route = argv[++i];
    else pos.push(a);
  }
  if (route !== "pi" && route !== "claude") usage(2);
  if (effort !== undefined && !EFFORT_LEVELS.includes(effort)) {
    console.error(`delegate: --effort ${effort} is not one of ${EFFORT_LEVELS.join("|")}`);
    return 2;
  }
  if (effort !== undefined && route !== "claude") {
    console.error("delegate: --effort applies to --route claude only (the pi route uses --thinking); refusing");
    return 2;
  }
  if (route === "claude") {
    const bad = claudeUsageError(item, pos);
    if (bad || !Number.isInteger(item) || (item as number) <= 0 || !(idleMin > 0)) {
      console.error(`delegate: ${bad ?? "bad --item / --idle-min"}`);
      return 2;
    }
    return mainClaude(pos[0], item as number, model, cwd, idleMin, effort);
  }
  if (pos.length !== 2 || !(idleMin > 0) || (item !== undefined && !(Number.isInteger(item) && item > 0))) usage(2);
  const [agentName, taskArg] = pos;
  const task = taskArg === "-" ? await Bun.stdin.text() : taskArg;
  const file = join(ROOT, ".pi/agents", `${agentName}.md`);
  if (!existsSync(file)) {
    console.error(`delegate: no agent ${file}`);
    return refuseEarly(item, `delegate: no agent ${file}`);
  }
  const agent = parseAgent(agentName, readFileSync(file, "utf8"));
  const useModel = model ?? agent.model ?? DEFAULT_MODEL;
  const useThinking = thinking ?? agent.thinking ?? DEFAULT_THINKING;

  const promptDir = join(tmpdir(), `delegate-${process.pid}`);
  mkdirSync(promptDir, { recursive: true });
  const promptFile = join(promptDir, `${agentName}.md`);
  writeFileSync(promptFile, agent.prompt);

  const args = ["--mode", "json", "-p", "--no-session", "--model", useModel, "--thinking", useThinking];
  if (agent.tools?.length) args.push("--tools", agent.tools.join(","));
  args.push("--append-system-prompt", promptFile, `Task: ${task}${item !== undefined ? `\n\n${ACCEPTANCE_NOTE}` : ""}`);

  const logDir = join(process.env.WOW_STATE_DIR ?? join(homedir(), ".cache/wowmidnight"), "delegate");
  mkdirSync(logDir, { recursive: true });
  const logPath = join(logDir, `${new Date().toISOString().replace(/[:.]/g, "-")}-${agentName}.jsonl`);
  const log = createWriteStream(logPath);
  if (item !== undefined) {   // fail-soft: no quota reading is no mark, never a failed run
    const mk = spawnSync(join(ROOT, "tools/usage/usage"), markArgs(item, agentName, useModel), { encoding: "utf8", timeout: 10_000 });
    if (mk.status === 0 && mk.stdout?.trim()) console.log(mk.stdout.trim());
  }

  let final = "", turns = 0, input = 0, output = 0, cost = 0, stopReason = "", errorMessage = "";
  let buf = "";
  const onLine = (line: string) => {
    if (!line.trim()) return;
    let ev: any;
    try {
      ev = JSON.parse(line);
    } catch {
      return;
    }
    if (ev.type !== "message_end" || ev.message?.role !== "assistant") return;
    const msg = ev.message;
    turns++;
    input += msg.usage?.input ?? 0;
    output += msg.usage?.output ?? 0;
    cost += msg.usage?.cost?.total ?? 0;
    if (msg.stopReason) stopReason = msg.stopReason;
    if (msg.errorMessage) errorMessage = msg.errorMessage;
    const text = (msg.content ?? []).find((p: any) => p.type === "text")?.text;
    if (text) final = text;
  };

  let stderr = "";
  const piLines: string[] = [];
  const entries: StreamEntry[] = [];
  const startedMs = Date.now();
  const res = await superviseProcess({
    command: "pi",
    args,
    cwd,
    env: { ...process.env, WOW_SUBAGENT: agentName, WOW_RUN_PID: String(process.pid), ...(item !== undefined ? { WOW_ITEM: String(item) } : {}) },
    idleMs: idleMin * 60_000,
    onStdout: (chunk) => {
      log.write(chunk);
      buf += chunk;
      const lines = buf.split("\n");
      buf = lines.pop() ?? "";
      const t = Date.now();
      for (const line of lines) {
        entries.push({ t, line });
        piLines.push(line);
      }
      lines.forEach(onLine);
    },
    onStderr: (chunk) => {
      stderr += chunk;
    },
  });
  onLine(buf);
  // Flushed before the spawnSync calls below (autohold reads the log; spawnSync blocks the event loop).
  await new Promise<void>((resolve) => log.end(resolve));
  rmSync(promptDir, { recursive: true, force: true });

  const killed = killReason(res, idleMin);
  const failed =
    res.exitCode !== 0 || res.idled || res.aborted || !!res.spawnError || stopReason === "error" || stopReason === "aborted";
  console.log(final || "(no final report)");
  if (failed) {
    const why = res.spawnError ?? killed ?? (errorMessage || stderr.trim().split("\n").slice(-3).join(" | "));
    console.log(`\n[delegate FAILED: ${why || `exit ${res.exitCode}`}]`);
  }
  // Roadmap 400: the pi child runs --no-session (no session JSONL exists), so the cost comes from the
  // same event stream tallied above - the numbers `tools/usage/usage pi <log>` computes from the saved log.
  console.log(
    turns > 0 ? `\ndelegate cost: $${cost.toFixed(4)}, ${turns} calls, model ${useModel}` : "\ndelegate cost: unavailable",
  );
  // `usage handback --run-end N` marks the run's end on item N's quota mark only (item 582), so
  // `roadmap record` splits the Pro delta into the run and the orchestration after it.
  // Fail-soft: no mark, a main mark or no reading is no line.
  if (item !== undefined && turns > 0) {
    const ra = spawnSync(
      join(ROOT, "tools/roadmap/roadmap"),
      runAddArgs(item, { agent: agentName, model: useModel, startedMs, endedMs: Date.now(), turns, tokens: input + output, cost, log: logPath }),
      { encoding: "utf8", timeout: 15_000 },
    );
    console.log(ra.status === 0 ? `\n${ra.stdout.trim()}` : `\n[delegate: run row for item ${item} not written: ${(ra.stderr || "").trim().split("\n").pop()}]`);
  }
  if (item !== undefined && (killed || existsHandback(item, startedMs))) {
    const empty: ClaudeResult = { final, turns, tokens: 0, cost, isError: false, seen: false, initModel: "", models: [], denials: [], partial: false };
    console.log(`\n[delegate: ${finalizeHandback(item, agentName, cwd, piLines, empty, startedMs, killed ?? "ended without a hand-back", logPath, buildTimeline(entries, startedMs, Date.now()), true)}]`);
  }
  if (item !== undefined) {
    const hb = spawnSync(join(ROOT, "tools/usage/usage"), ["handback", "--run-end", String(item)], { encoding: "utf8", timeout: 10_000 });
    if (hb.status === 0 && hb.stdout?.trim()) console.log(`\n${hb.stdout.trim()}`);
  }
  // Roadmap 432: a run that ends (or is killed idle) without handing its stack back leaves it held.
  if (item !== undefined) {
    const ah = spawnSync(join(ROOT, "tools/stack/autohold"), ["--item", String(item), "--transcript", logPath], { encoding: "utf8", timeout: 120_000 });
    const out = `${ah.stdout ?? ""}${ah.stderr ?? ""}`.trim();
    if (out) console.error(out);
  }
  console.log(
    `\n[delegate: agent=${agentName} model=${useModel}:${useThinking} turns=${turns} tokens=${input}in/${output}out ` +
      `cost=$${cost.toFixed(4)} exit=${res.exitCode} log=${logPath}]`,
  );
  return failed ? 1 : 0;
}

if (import.meta.main) process.exit(await main(process.argv.slice(2)));
