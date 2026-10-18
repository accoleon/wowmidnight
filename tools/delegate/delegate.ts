#!/usr/bin/env bun
/**
 * delegate - run one project agent headless on a cheap model (pi + DeepSeek by default) and print
 * only its final report. The harness-neutral form of pi's `task` tool: a Claude Code session calls it
 * through Bash (`run_in_background: true`), so the agent's ~150 model calls are billed to the pi
 * provider and the calling session reads one report, not the transcript.
 *
 *   tools/delegate/delegate <agent> [--model M] [--thinking L] [--timeout-min N] [--cwd DIR] [--item N] "<task>"
 *   tools/delegate/delegate <agent> … -            (the task on stdin)
 *   tools/delegate/delegate --route claude --item N <agent>   (no task argument: the task is `roadmap brief show N`)
 *
 * The agent is `.pi/agents/<agent>.md` (frontmatter `model`, `thinkingLevel`, `tools`; body = the
 * appended system prompt). Model fallback: the agent's, else `deepseek/deepseek-flash`; thinking: the
 * agent's, else `low`. The child runs under `.pi/extensions/task/supervisor.ts` (roadmap 379: bounded
 * TERM->KILL of the whole process group, 50 min cap by default) with `WOW_SUBAGENT=<agent>`, which the
 * pi tools' subagent guard reads. The full JSONL event stream is kept in the log file the last line
 * names, for when the report is not enough.
 *
 * `--item N` (roadmap 423) also writes the run to the master: `roadmap run add N --route deepseek …` with the
 * agent, model, wall-clock start/end, calls, tokens and the real $ (source `delegate:<log>`; fail-soft), and
 * opens the item's quota mark itself (`usage mark N start --if-absent`), so `roadmap record --commit` gets
 * its run/orchestration split with no manual step. The PreToolUse hook refuses a delegate call without it.
 *
 * `--route claude` (roadmap 572) runs the agent as a background `claude -p` on the claude-personal config dir
 * (`CLAUDE_CONFIG_DIR=~/.claude-personal`, agent `.claude/agents/<agent>.md`, model: `--model`, else the agent's
 * frontmatter, else sonnet). It needs `--item N` and takes NO task argument: the task is the item's brief
 * (`roadmap brief`), which must pass `roadmap brief check N` first (exit 2 otherwise, nothing launched); the
 * run is told to read it and to save a hand-back brief (`roadmap brief set N --source handback`). The
 * run row is billed to the model's route (sonnet|haiku|opus) and carries the API-equivalent $ (`--usd`, item 576); the amortized $ still comes from quota.
 * The run uses `--permission-mode bypassPermissions` (user 2026-10-16: an allow-list miss in `-p` is a silent
 * denial the orchestrator never sees); the project PreToolUse hook still refuses what the safety contract
 * forbids, and a `wow_tooling` run is refused unless `--cwd` is a linked git worktree, so it cannot edit
 * the shared checkout. The row records the exact model id and the per-model split (`result.modelUsage`),
 * the cache tokens and the denials; every denial is printed at the top of the report.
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
const DEFAULT_TIMEOUT_MIN = 50;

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
    `End with a concise report.`
  );
}

/** The billing route of a Claude model alias or id (item_runs.route is a closed set). */
export function claudeRoute(model: string): string {
  const m = /sonnet|haiku|opus/.exec(model.toLowerCase());
  return m ? m[0] : "other";
}

/** `claude -p` argv for one background run (the prompt is the last argument). */
export function claudeArgs(agent: string, model: string | undefined, item: number, roadmap?: string): string[] {
  const a = ["-p", "--agent", agent, "--output-format", "stream-json", "--verbose", "--permission-mode", "bypassPermissions"];
  if (model) a.push("--model", model);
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
  texts: string[]; denials: Denial[]; skipped?: string; log: string;
}): string {
  return [
    `PARTIAL hand-back: run killed at ${o.minutes} min (${o.why})`,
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
  ].join("\n");
}

/** Save the partial hand-back for a killed claude-route run unless the run already saved one. Returns a one-line note. */
function savePartialHandback(item: number, agentName: string, cwd: string, lines: string[], r: ClaudeResult, startedMs: number, why: string, logPath: string): string {
  const roadmap = join(ROOT, "tools/roadmap/roadmap");
  const bl = spawnSync(roadmap, ["brief", "log", String(item)], { encoding: "utf8", timeout: 15_000 });
  if (bl.status === 0 && handbackSavedSince(bl.stdout ?? "", startedMs)) return "partial hand-back: the run already saved its own, kept";
  const slice = agentName === "wow_slice" ? sliceFromStream(lines) : undefined;
  const tree = slice ? join(ROOT, "stacks/active", slice, "tree") : cwd;
  const g = (a: string[]) => {
    const x = spawnSync("git", ["-C", tree, ...a], { encoding: "utf8", timeout: 15_000 });
    return x.status === 0 ? (x.stdout ?? "") : `(git ${a[0]} failed: ${(x.stderr ?? "").trim().slice(0, 120)})`;
  };
  const skipped = agentName === "wow_slice" && !slice ? "slice tree skipped: no `./stack.sh new <name>` call in the stream, so the slice name is unknown." : undefined;
  const body = partialHandbackText({
    item, minutes: Math.round((Date.now() - startedMs) / 60_000), why, treeLabel: skipped ? "(unknown slice)" : tree,
    status: skipped ? "" : g(["status", "--short"]), gitLog: skipped ? "" : g(["log", "--oneline", "-5"]),
    texts: lastAssistantTexts(lines, 5), denials: r.denials, skipped, log: logPath,
  });
  const f = join(tmpdir(), `delegate-partial-handback-${item}-${Date.now()}.md`);
  writeFileSync(f, body);
  const set = spawnSync(roadmap, ["brief", "set", String(item), "--file", f, "--source", "handback"], { encoding: "utf8", timeout: 15_000 });
  rmSync(f, { force: true });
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

async function mainClaude(agentName: string, item: number, model: string | undefined, cwd: string, timeoutMin: number): Promise<number> {
  const file = join(ROOT, ".claude/agents", `${agentName}.md`);
  if (!existsSync(file)) {
    console.error(`delegate: no agent ${file}`);
    return refuseEarly(item, `delegate: no agent ${file}`);
  }
  const bc = spawnSync(join(ROOT, "tools/roadmap/roadmap"), ["brief", "check", String(item), "--agent", agentName], { encoding: "utf8", timeout: 15_000 });
  if (bc.status !== 0) {
    console.error(`${bc.stdout ?? ""}${bc.stderr ?? ""}`.trim());
    console.error(`delegate: item ${item} has no passing brief (roadmap brief set/check ${item}); nothing launched`);
    const found = `${bc.stdout ?? ""}${bc.stderr ?? ""}`.trim().replace(/\s*\n\s*/g, "; ");
    return refuseEarly(item, `brief check failed: ${found || "no passing brief"}`.slice(0, 280));
  }
  if (bc.stdout?.trim()) console.log(bc.stdout.trim());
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
  let buf = "", stderr = "";
  const startedMs = Date.now();
  const res = await superviseProcess({
    command: "claude",
    args: claudeArgs(agentName, useModel, item, join(ROOT, "tools/roadmap/roadmap")),
    cwd,
    env: { ...process.env, CLAUDE_CONFIG_DIR: join(homedir(), CLAUDE_CONFIG_SUBDIR), WOW_SUBAGENT: agentName, WOW_ITEM: String(item) },
    timeoutMs: timeoutMin * 60_000,
    onStdout: (chunk) => {
      log.write(chunk);
      buf += chunk;
      const parts = buf.split("\n");
      buf = parts.pop() ?? "";
      lines.push(...parts);
    },
    onStderr: (chunk) => {
      stderr += chunk;
    },
  });
  lines.push(buf);
  await new Promise<void>((resolve) => log.end(resolve));
  const r = parseClaudeStream(lines);
  const failed = res.exitCode !== 0 || res.timedOut || res.aborted || !!res.spawnError || r.isError || !r.seen;
  const modelId = primaryModel(r);
  if (r.denials.length) console.log(`[delegate: ${r.denials.length} tool call(s) DENIED in this run]\n${denialLines(r.denials).join("\n")}\n`);
  console.log(r.final || "(no final report)");
  if (failed) {
    const why = res.spawnError ?? (res.timedOut ? `timed out after ${timeoutMin} min` : stderr.trim().split("\n").slice(-3).join(" | "));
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
  if (res.timedOut || res.aborted) {
    const why = res.timedOut ? `timed out after ${timeoutMin} min` : "aborted";
    console.log(`\n[delegate: ${savePartialHandback(item, agentName, cwd, lines, r, startedMs, why, logPath)}]`);
  }
  const hb = spawnSync(join(ROOT, "tools/usage/usage"), ["handback", "--run-end", String(item)], { encoding: "utf8", timeout: 10_000 });
  if (hb.status === 0 && hb.stdout?.trim()) console.log(`\n${hb.stdout.trim()}`);
  const ah = spawnSync(join(ROOT, "tools/stack/autohold"), ["--item", String(item), "--transcript", logPath], { encoding: "utf8", timeout: 120_000 });
  const out = `${ah.stdout ?? ""}${ah.stderr ?? ""}`.trim();
  if (out) console.error(out);
  const de = dispatchEndArgs(process.env, item, failed, failed ? (res.spawnError ?? (res.timedOut ? `timed out after ${timeoutMin} min` : stderr.trim().split("\n").slice(-1)[0] || `exit ${res.exitCode}`)) : undefined);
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
  let model: string | undefined, thinking: string | undefined, cwd = ROOT, timeoutMin = DEFAULT_TIMEOUT_MIN;
  let item: number | undefined, route = "pi";
  const pos: string[] = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "--help") usage(0);
    else if (a === "--model") model = argv[++i];
    else if (a === "--thinking") thinking = argv[++i];
    else if (a === "--cwd") cwd = resolve(argv[++i]);
    else if (a === "--timeout-min") timeoutMin = Number(argv[++i]);
    else if (a === "--item") item = Number(argv[++i]);
    else if (a === "--route") route = argv[++i];
    else pos.push(a);
  }
  if (route !== "pi" && route !== "claude") usage(2);
  if (route === "claude") {
    const bad = claudeUsageError(item, pos);
    if (bad || !Number.isInteger(item) || (item as number) <= 0 || !(timeoutMin > 0)) {
      console.error(`delegate: ${bad ?? "bad --item / --timeout-min"}`);
      return 2;
    }
    return mainClaude(pos[0], item as number, model, cwd, timeoutMin);
  }
  if (pos.length !== 2 || !(timeoutMin > 0) || (item !== undefined && !(Number.isInteger(item) && item > 0))) usage(2);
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
  args.push("--append-system-prompt", promptFile, `Task: ${task}`);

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
  const startedMs = Date.now();
  const res = await superviseProcess({
    command: "pi",
    args,
    cwd,
    env: { ...process.env, WOW_SUBAGENT: agentName, ...(item !== undefined ? { WOW_ITEM: String(item) } : {}) },
    timeoutMs: timeoutMin * 60_000,
    onStdout: (chunk) => {
      log.write(chunk);
      buf += chunk;
      const lines = buf.split("\n");
      buf = lines.pop() ?? "";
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

  const failed =
    res.exitCode !== 0 || res.timedOut || res.aborted || !!res.spawnError || stopReason === "error" || stopReason === "aborted";
  console.log(final || "(no final report)");
  if (failed) {
    const why = res.spawnError ?? (res.timedOut ? `timed out after ${timeoutMin} min` : errorMessage || stderr.trim().split("\n").slice(-3).join(" | "));
    console.log(`\n[delegate FAILED: ${why || `exit ${res.exitCode}`}]`);
  }
  // Roadmap 400: the pi child runs --no-session (no session JSONL exists), so the cost comes from the
  // same event stream tallied above - the numbers `tools/usage/usage pi <log>` computes from the saved log.
  console.log(
    turns > 0 ? `\ndelegate cost: $${cost.toFixed(4)}, ${turns} calls, model ${useModel}` : "\ndelegate cost: unavailable",
  );
  // `usage handback --run-end N` marks the run's end on item N's quota mark only (item 582), so
  // `roadmap record --commit` splits the Pro delta into the run and the orchestration after it.
  // Fail-soft: no mark, a main mark or no reading is no line.
  if (item !== undefined && turns > 0) {
    const ra = spawnSync(
      join(ROOT, "tools/roadmap/roadmap"),
      runAddArgs(item, { agent: agentName, model: useModel, startedMs, endedMs: Date.now(), turns, tokens: input + output, cost, log: logPath }),
      { encoding: "utf8", timeout: 15_000 },
    );
    console.log(ra.status === 0 ? `\n${ra.stdout.trim()}` : `\n[delegate: run row for item ${item} not written: ${(ra.stderr || "").trim().split("\n").pop()}]`);
  }
  if (item !== undefined) {
    const hb = spawnSync(join(ROOT, "tools/usage/usage"), ["handback", "--run-end", String(item)], { encoding: "utf8", timeout: 10_000 });
    if (hb.status === 0 && hb.stdout?.trim()) console.log(`\n${hb.stdout.trim()}`);
  }
  // Roadmap 432: a run that ends (or is killed at the cap) without handing its stack back leaves it held.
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
