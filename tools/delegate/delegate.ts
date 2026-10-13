#!/usr/bin/env bun
/**
 * delegate - run one project agent headless on a cheap model (pi + DeepSeek by default) and print
 * only its final report. The harness-neutral form of pi's `task` tool: a Claude Code session calls it
 * through Bash (`run_in_background: true`), so the agent's ~150 model calls are billed to the pi
 * provider and the calling session reads one report, not the transcript.
 *
 *   tools/delegate/delegate <agent> [--model M] [--thinking L] [--timeout-min N] [--cwd DIR] [--item N] "<task>"
 *   tools/delegate/delegate <agent> … -            (the task on stdin)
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

function usage(code: number): never {
  const head = readFileSync(new URL(import.meta.url).pathname, "utf8").split("\n").slice(2, 8);
  (code ? console.error : console.log)(head.map((l) => l.replace(/^ \* ?/, "")).join("\n"));
  process.exit(code);
}

async function main(argv: string[]): Promise<number> {
  let model: string | undefined, thinking: string | undefined, cwd = ROOT, timeoutMin = DEFAULT_TIMEOUT_MIN;
  let item: number | undefined;
  const pos: string[] = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "--help") usage(0);
    else if (a === "--model") model = argv[++i];
    else if (a === "--thinking") thinking = argv[++i];
    else if (a === "--cwd") cwd = resolve(argv[++i]);
    else if (a === "--timeout-min") timeoutMin = Number(argv[++i]);
    else if (a === "--item") item = Number(argv[++i]);
    else pos.push(a);
  }
  if (pos.length !== 2 || !(timeoutMin > 0) || (item !== undefined && !(Number.isInteger(item) && item > 0))) usage(2);
  const [agentName, taskArg] = pos;
  const task = taskArg === "-" ? await Bun.stdin.text() : taskArg;
  const file = join(ROOT, ".pi/agents", `${agentName}.md`);
  if (!existsSync(file)) {
    console.error(`delegate: no agent ${file}`);
    return 2;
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
    env: { ...process.env, WOW_SUBAGENT: agentName },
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
  // `usage handback` marks the run's end on every open quota mark, so `roadmap record --commit` splits the
  // Pro delta into the run and the orchestration after it. Fail-soft: no mark or no reading is no line.
  if (item !== undefined && turns > 0) {
    const ra = spawnSync(
      join(ROOT, "tools/roadmap/roadmap"),
      runAddArgs(item, { agent: agentName, model: useModel, startedMs, endedMs: Date.now(), turns, tokens: input + output, cost, log: logPath }),
      { encoding: "utf8", timeout: 15_000 },
    );
    console.log(ra.status === 0 ? `\n${ra.stdout.trim()}` : `\n[delegate: run row for item ${item} not written: ${(ra.stderr || "").trim().split("\n").pop()}]`);
  }
  const hb = spawnSync(join(ROOT, "tools/usage/usage"), ["handback"], { encoding: "utf8", timeout: 10_000 });
  if (hb.status === 0 && hb.stdout?.trim()) console.log(`\n${hb.stdout.trim()}`);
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
