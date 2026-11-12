/** bun-test cases for delegate's --route claude helpers (roadmap 572). Offline: no claude, no pi, no model. */
import { describe, expect, test } from "bun:test";

import { readFileSync } from "node:fs";

import { superviseProcess } from "../../../.pi/extensions/task/supervisor.ts";
import { ACCEPTANCE_NOTE, SLEEP_RE, botWaitSegment, buildTimeline, idleReason, killReason, claudeArgs, claudeCwdError, claudeMarkArgs, claudePrompt, claudeRoute, claudeRunAddArgs, claudeUsageError, denialLines, dispatchEndArgs, handbackSavedSince, isResultLine, lastAssistantTexts, parseClaudeStream, partialHandbackText, primaryModel, sliceFromStream } from "../delegate.ts";

describe("claude route", () => {
  test("argv builder", () => {
    const a = claudeArgs("wow_tooling", "haiku", 572);
    expect(a.slice(0, 9)).toEqual(["-p", "--agent", "wow_tooling", "--output-format", "stream-json", "--verbose", "--permission-mode", "bypassPermissions", "--model"]);
    expect(a[9]).toBe("haiku");
    expect(a[a.length - 1]).toBe(claudePrompt(572));
    expect(claudeArgs("wow_slice", undefined, 1)).not.toContain("--model");
  });

  test("effort goes before the prompt; none means no flag", () => {
    const a = claudeArgs("wow_tooling", "opus", 983, undefined, "xhigh");
    expect(a.slice(-3, -1)).toEqual(["--effort", "xhigh"]);
    expect(a[a.length - 1]).toBe(claudePrompt(983));
    expect(claudeArgs("wow_tooling", "opus", 983)).not.toContain("--effort");
  });

  test("fixed prompt names the brief commands", () => {
    const p = claudePrompt(572);
    expect(p).toContain("roadmap brief show 572");
    expect(p).toContain("--source handback");
    expect(p).toContain("roadmap brief set 572 --file");
    expect(p).toContain("roadmap vplan show 572");
    expect(claudePrompt(572, "/main/tools/roadmap/roadmap")).toContain("`/main/tools/roadmap/roadmap brief show 572`");
  });

  test("stream-json result parser", () => {
    const lines = [
      JSON.stringify({ type: "system", subtype: "init", model: "claude-sonnet-5-5" }),
      "not json",
      JSON.stringify({ type: "assistant", message: {} }),
      JSON.stringify({ type: "result", subtype: "success", is_error: false, result: "done: all green", num_turns: 14, total_cost_usd: 0.42, usage: { input_tokens: 1000, output_tokens: 250, cache_read_input_tokens: 9 } }),
    ];
    expect(parseClaudeStream(lines)).toEqual({ final: "done: all green", turns: 14, tokens: 1250, cost: 0.42, isError: false, seen: true, initModel: "claude-sonnet-5-5", models: [], denials: [], partial: false });
    expect(parseClaudeStream([JSON.stringify({ type: "result", subtype: "error_max_turns", is_error: true })]).isError).toBe(true);
    expect(parseClaudeStream(["{}"]).seen).toBe(false);
  });

  test("modelUsage split, primary model and denials", () => {
    const r = parseClaudeStream([
      JSON.stringify({ type: "system", subtype: "init", model: "claude-sonnet-5-5" }),
      JSON.stringify({
        type: "result", subtype: "success", result: "ok", num_turns: 3,
        modelUsage: {
          "claude-haiku-5-5": { inputTokens: 50, outputTokens: 20, cacheReadInputTokens: 5, cacheCreationInputTokens: 1, costUSD: 0.001 },
          "claude-sonnet-5-5": { inputTokens: 9, outputTokens: 800, cacheReadInputTokens: 4000, cacheCreationInputTokens: 300, costUSD: 0.3 },
        },
        permission_denials: [{ tool_name: "Bash", tool_use_id: "t1", tool_input: { command: "docker compose up" } }],
      }),
    ]);
    expect(r.models.map((m) => m.model_id)).toEqual(["claude-sonnet-5-5", "claude-haiku-5-5"]);
    expect(r.models[0]).toEqual({ model_id: "claude-sonnet-5-5", input_tokens: 9, output_tokens: 800, cache_read: 4000, cache_create: 300, usd_api: 0.3 });
    expect(primaryModel(r)).toBe("claude-sonnet-5-5");
    expect(primaryModel(parseClaudeStream([JSON.stringify({ type: "system", subtype: "init", model: "claude-haiku-5-5" })]))).toBe("claude-haiku-5-5");
    expect(denialLines(r.denials)).toEqual(['- Bash: {"command":"docker compose up"}']);
    const ra = claudeRunAddArgs(572, { agent: "wow_tooling", model: "sonnet", startedMs: 0, endedMs: 1000, turns: 3, tokens: 1, log: "l.jsonl", modelId: primaryModel(r), models: r.models, denials: 1 });
    expect(ra.slice(ra.indexOf("--model-id"), ra.indexOf("--model-id") + 2)).toEqual(["--model-id", "claude-sonnet-5-5"]);
    expect(JSON.parse(ra[ra.indexOf("--models") + 1])).toEqual(r.models);
    expect(ra.slice(-2)).toEqual(["--denials", "1"]);
  });

  test("wow_tooling is refused outside a linked worktree", () => {
    expect(claudeCwdError("wow_tooling", "/r/.git", "/r/.git")).toContain("shared checkout");
    expect(claudeCwdError("wow_tooling", undefined, undefined)).toContain("git worktree");
    expect(claudeCwdError("wow_tooling", "/r/.git/worktrees/x", "/r/.git")).toBeUndefined();
    expect(claudeCwdError("wow_slice", "/r/.git", "/r/.git")).toBeUndefined();
  });

  test("run-add argv: claude model class as route, --usd only when given", () => {
    const ra = claudeRunAddArgs(572, { agent: "wow_tooling", model: "sonnet", startedMs: Date.UTC(2026, 9, 16, 1, 2, 3, 400), endedMs: Date.UTC(2026, 9, 16, 1, 30, 0), turns: 14, tokens: 1250, log: "/x/delegate/2026-wow_tooling.jsonl" });
    expect(ra.join(" ")).toBe(
      "run add 572 --phase run --route sonnet --model sonnet --agent wow_tooling --started 2026-10-16T01:02:03Z --ended 2026-10-16T01:30:00Z --calls 14 --tokens 1250 --source delegate:2026-wow_tooling.jsonl",
    );
    expect(ra).not.toContain("--usd");
    const rb = claudeRunAddArgs(576, { agent: "a", model: "sonnet", startedMs: 0, endedMs: 1000, turns: 1, tokens: 1, log: "l", usd: 0.123456789, note: "partial: no result event" });
    expect(rb.slice(-4)).toEqual(["--usd", "0.123457", "--note", "partial: no result event"]);
    expect(claudeRoute("claude-opus-4-1")).toBe("opus");
    expect(claudeRoute("weird")).toBe("other");
  });

  test("mark argv", () => {
    expect(claudeMarkArgs(572, "wow_tooling", "haiku").join(" ")).toBe("mark 572 start --if-absent --route haiku --model haiku --agent wow_tooling");
  });

  test("--route claude without --item is a usage error", async () => {
    expect(claudeUsageError(undefined, ["wow_tooling"])).toContain("--item");
    expect(claudeUsageError(572, ["wow_tooling", "a task"])).toContain("no task argument");
    expect(claudeUsageError(572, ["wow_tooling"])).toBeUndefined();
    const p = Bun.spawnSync(["bun", new URL("../delegate.ts", import.meta.url).pathname, "--route", "claude", "wow_tooling"]);
    expect(p.exitCode).toBe(2);
    expect(p.stderr.toString()).toContain("--item");
  });
});

describe("partial transcript (item 576)", () => {
  const asst = (id: string, i: number, o: number, cr = 0, cc = 0) =>
    JSON.stringify({ type: "assistant", message: { id, model: "claude-sonnet-5-5", usage: { input_tokens: i, output_tokens: o, cache_read_input_tokens: cr, cache_creation_input_tokens: cc } } });
  test("dedupes by message.id, no $", () => {
    const r = parseClaudeStream([asst("m1", 2, 10, 100, 5), asst("m1", 2, 10, 100, 5), asst("m2", 3, 20, 200, 6)]);
    expect(r.partial).toBe(true);
    expect(r.seen).toBe(false);
    expect(r.turns).toBe(2);
    expect(r.tokens).toBe(35);
    expect(r.models).toEqual([{ model_id: "claude-sonnet-5-5", input_tokens: 5, output_tokens: 30, cache_read: 300, cache_create: 11 }]);
    expect(JSON.parse(JSON.stringify(r.models))[0].usd_api).toBeUndefined();
  });
  test("a result event wins", () => {
    const r = parseClaudeStream([asst("m1", 2, 10), JSON.stringify({ type: "result", subtype: "success", num_turns: 7, total_cost_usd: 1, usage: { input_tokens: 4, output_tokens: 6 } })]);
    expect(r.partial).toBe(false);
    expect(r.turns).toBe(7);
    expect(r.tokens).toBe(10);
  });
  test("fixture", () => {
    const lines = require("fs").readFileSync(new URL("./fixtures/partial-claude.jsonl", import.meta.url).pathname, "utf8").split("\n");
    const r = parseClaudeStream(lines);
    expect(r.partial).toBe(true);
    expect(r.turns).toBe(3);
    expect(r.tokens).toBe(72);
    expect(r.models[0].cache_read).toBe(600);
    expect(r.models[0].cache_create).toBe(30);
  });
});

describe("dispatch end (item 574)", () => {
  test("only a dispatched run reports its end", () => {
    expect(dispatchEndArgs({}, 574, false)).toBeUndefined();
    expect(dispatchEndArgs({ WOW_DISPATCH_ITEM: "575" }, 574, false)).toBeUndefined();
  });
  test("argv for a clean and a failed run", () => {
    expect(dispatchEndArgs({ WOW_DISPATCH_ITEM: "574" }, 574, false)).toEqual(["dispatch", "end", "574", "--exit", "0"]);
    expect(dispatchEndArgs({ WOW_DISPATCH_ITEM: "574" }, 574, true, "timed out")).toEqual(["dispatch", "end", "574", "--exit", "1", "--error", "timed out"]);
    expect(dispatchEndArgs({ WOW_DISPATCH_ITEM: "574" }, 574, true)).toEqual(["dispatch", "end", "574", "--exit", "1"]);
  });
  test("an early refusal ends the row with exit 2 and the reason (item 673)", () => {
    expect(dispatchEndArgs({ WOW_DISPATCH_ITEM: "673" }, 673, true, "no brief for item 673", 2))
      .toEqual(["dispatch", "end", "673", "--exit", "2", "--error", "no brief for item 673"]);
    expect(dispatchEndArgs({}, 673, true, "x", 2)).toBeUndefined();
  });
});

describe("partial hand-back on a timeout kill (item 698)", () => {
  const lines = readFileSync(new URL("./fixtures/timeout-slice-claude.jsonl", import.meta.url), "utf8").split("\n");

  test("last 5 assistant texts, deduped, oldest first", () => {
    expect(lastAssistantTexts(lines, 5)).toEqual(["step 3", "step 4", "step 5", "step 6", "step 7"]);
    expect(lastAssistantTexts(lines, 20)[0]).toBe("Standing up the slice.");
  });

  test("slice name from the stack.sh new call", () => {
    expect(sliceFromStream(lines)).toBe("slice-i698");
    expect(sliceFromStream(readFileSync(new URL("./fixtures/partial-claude.jsonl", import.meta.url), "utf8").split("\n"))).toBeUndefined();
  });

  test("a hand-back the run saved itself is detected by rev source and time", () => {
    const log = "rev 1  2026-10-18T01:00:00Z  main  100 B  # x\nrev 2  2026-10-18T02:00:30Z  handback  100 B  # y\n";
    expect(handbackSavedSince(log, Date.parse("2026-10-18T02:00:00Z"))).toBe(true);
    expect(handbackSavedSince(log, Date.parse("2026-10-18T02:01:00Z"))).toBe(false);
    expect(handbackSavedSince("rev 1  2026-10-18T03:00:00Z  main  1 B  # x\n", 0)).toBe(false);
  });

  test("body: header, tree state, texts, denials", () => {
    const body = partialHandbackText({
      item: 698, minutes: 50, why: "timed out after 50 min", treeLabel: "/t", status: " M a.ts\n", gitLog: "abc123 fix\n",
      texts: ["step 7"], denials: [{ tool: "Bash", input: "{}" }], log: "/l.jsonl",
    });
    expect(body.startsWith("PARTIAL hand-back: run killed at 50 min")).toBe(true);
    expect(body).toContain(" M a.ts");
    expect(body).toContain("abc123 fix");
    expect(body).toContain("1. step 7");
    expect(body).toContain("- Bash: {}");
    const skip = partialHandbackText({ item: 1, minutes: 5, why: "w", treeLabel: "(unknown slice)", status: "", gitLog: "", texts: [], denials: [], skipped: "slice tree skipped: no `./stack.sh new <name>` call in the stream, so the slice name is unknown.", log: "l" });
    expect(skip).toContain("slice tree skipped");
    expect(skip).not.toContain("git status");
  });
});

describe("run-waste guards (item 722)", () => {
  const fixture = readFileSync(new URL("./fixtures/timeout-slice-claude.jsonl", import.meta.url).pathname, "utf8").split("\n").filter(Boolean);

  test("hand-back acceptance line in the prompt and the partial hand-back", () => {
    expect(claudePrompt(722)).toContain("acceptance: pass|fail|not-run");
    expect(ACCEPTANCE_NOTE).toContain("acceptance:");
    const body = partialHandbackText({ item: 1, minutes: 50, why: "x", treeLabel: "t", status: "", gitLog: "", texts: [], denials: [], log: "l" });
    expect(body).toContain("acceptance: not-run");
  });

  test("timeline from the timeout fixture: 5 slowest calls, no categories", () => {
    const t0 = Date.parse("2026-10-18T10:00:00Z");
    const entries = fixture.map((line, i) => ({ t: t0 + i * 60_000 * (i === 4 ? 12 : 1), line }));   // a 12 min gap before line 4
    const tl = buildTimeline(entries, t0, t0 + 60 * 60_000);
    expect(tl).toContain("## Run timeline");
    expect(tl).toContain("start: 2026-10-18T10:00:00Z");
    expect(tl).toMatch(/idle gaps over 2 min:\n- 2026-10-18T10:03:00Z -> /);
    const calls = tl.split("slowest tool calls:\n")[1]!.split("\n").filter((l) => l.startsWith("- "));
    expect(calls.length).toBeGreaterThanOrEqual(1);
    expect(calls.length).toBeLessThanOrEqual(5);
    expect(calls[0]).toContain("Bash ./stack.sh new slice-i698");
    expect(tl.toLowerCase()).not.toMatch(/categor/);
  });

  test("timeline pairs tool_use with tool_result and keeps the 5 slowest", () => {
    const e: { t: number; line: string }[] = [];
    for (let i = 0; i < 7; i++) {
      e.push({ t: i * 600_000, line: JSON.stringify({ type: "assistant", message: { id: `m${i}`, content: [{ type: "tool_use", id: `u${i}`, name: "Bash", input: { command: `cmd ${i} ${"x".repeat(100)}` } }] } }) });
      e.push({ t: i * 600_000 + (i + 1) * 60_000, line: JSON.stringify({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: `u${i}` }] } }) });
    }
    const tl = buildTimeline(e, 0, 7 * 600_000);
    const calls = tl.split("slowest tool calls:\n")[1]!.split("\n").filter((l) => l.startsWith("- "));
    expect(calls.length).toBe(5);
    expect(calls[0]).toContain("7.0 min Bash cmd 6");
    expect(calls[0]!.length).toBeLessThan(150);
  });

  test("idle share: idle gaps and sleep calls, overlaps counted once (item 728)", () => {
    const use = (t: number, id: string, command: string) => ({ t, line: JSON.stringify({ type: "assistant", message: { content: [{ type: "tool_use", id, name: "Bash", input: { command } }] } }) });
    const res = (t: number, id: string) => ({ t, line: JSON.stringify({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id }] } }) });
    const m = 60_000;
    // 0-1 build; 1-6 `sleep` (a 5 min gap too: counted once); 6-7 grep; 7-10 silent (3 min gap); 10 end.
    const e = [use(0, "a", "make -j"), res(1 * m, "a"), use(1 * m, "b", "until grep -q X log; do sleep 50; done"), res(6 * m, "b"), use(6 * m, "c", "grep X log"), res(7 * m, "c")];
    const tl = buildTimeline(e, 0, 10 * m);
    expect(tl).toContain("idle share: 80% (8.0 of 10.0 min in idle gaps or sleep calls)");
    expect(tl.indexOf("idle share:")).toBeLessThan(tl.indexOf("idle gaps over"));
    expect(SLEEP_RE.test("sleep 30")).toBe(true);
    expect(SLEEP_RE.test("grep sleep_mode log")).toBe(false);
  });

  test("waiting-on-bots share: observe wait and startcheck calls, idle time not counted twice (item 862)", () => {
    const use = (t: number, id: string, command: string) => ({ t, line: JSON.stringify({ type: "assistant", message: { content: [{ type: "tool_use", id, name: "Bash", input: { command } }] } }) });
    const res = (t: number, id: string) => ({ t, line: JSON.stringify({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id }] } }) });
    const beat = (t: number) => ({ t, line: JSON.stringify({ type: "tool_progress", elapsed_time_seconds: 30 }) });
    const m = 60_000;
    // 0-4 observe wait (heartbeats, no gap); 4-6 build + startcheck; 6-6.5 a short startcheck; 6.5-9.5 silent
    // observe wait (a 3 min idle gap, counted as idle only); 10 end.
    const e = [
      use(0, "a", "cd /r && timeout 300 tools/observe/observe slice-x wait --log Bots.log --grep 'X'"), beat(1 * m), beat(2 * m), beat(3 * m), res(4 * m, "a"),
      use(4 * m, "b", "./dev-loop.sh --stack slice-x > /tmp/l 2>&1; tools/startcheck/startcheck slice-x --race 1"), beat(5 * m), res(6 * m, "b"),
      use(6 * m, "c", "(tools/startcheck/startcheck slice-x --race 2)"), res(6.5 * m, "c"),
      use(6.5 * m, "d", 'O(){ tools/observe/observe slice-x "$@"; }; O wait --log Bots.log --grep Y'), res(9.5 * m, "d"),
    ];
    const tl = buildTimeline(e, 0, 10 * m);
    expect(tl).toContain("idle share: 30% (3.0 of 10.0 min in idle gaps or sleep calls)");
    expect(tl).toContain("waiting-on-bots share: 65% (6.5 of 10.0 min in calls waiting on bots, outside idle time)");
    const listed = tl.split("calls waiting on bots over 1 min:\n")[1]!.split("\nidle gaps")[0]!.split("\n");
    expect(listed).toEqual([
      "- 1970-01-01T00:00:00Z 4.0 min tools/observe/observe slice-x wait --log Bots.log --grep 'X'",
      "- 1970-01-01T00:04:00Z 2.0 min tools/startcheck/startcheck slice-x --race 1",
      "- 1970-01-01T00:06:30Z 3.0 min O wait --log Bots.log --grep Y",
    ]);
    expect(botWaitSegment("cd tools/startcheck && ls")).toBeUndefined();
    expect(botWaitSegment("tools/observe/observe slice-x logs --grep wait")).toBeUndefined();
    expect(botWaitSegment("timeout 120 tail -f Bots.log")).toBe("tail -f Bots.log");
    expect(botWaitSegment("for b in A B; do tools/observe/observe live ready; done")).toBe("tools/observe/observe live ready");
  });

  test("idle kill: no stdout for idleMs terminates the group with the idle reason", async () => {
    const res = await superviseProcess({ command: "sh", args: ["-c", "echo hi; sleep 30"], cwd: "/tmp", env: process.env, timeoutMs: 20_000, idleMs: 300, graceMs: 200 });
    expect(res.idled).toBe(true);
    expect(res.timedOut).toBe(false);
    expect(res.exitCode).not.toBe(0);
    expect(killReason(res)).toBe("idle: no tool event for 10 min; run long commands in the background and poll");
    expect(idleReason(10)).toContain("idle: no tool event for 10 min");
  }, 10_000);

  test("idle kill is off by default and chatter resets it", async () => {
    const res = await superviseProcess({ command: "sh", args: ["-c", "for i in 1 2 3 4; do echo $i; sleep 0.2; done"], cwd: "/tmp", env: process.env, timeoutMs: 20_000, idleMs: 600 });
    expect(res.idled).toBeUndefined();
    expect(res.exitCode).toBe(0);
  }, 10_000);

  test("end signal (item 730): a finished run whose background child lingers is stopped as a success", async () => {
    const end = new AbortController();
    const t0 = Date.now();
    const res = await superviseProcess({
      command: "sh", args: ["-c", "sleep 600 & echo '{\"type\":\"result\"}'; wait"], cwd: "/tmp", env: process.env, graceMs: 200, endSignal: end.signal,
      onStdout: (c) => { if (c.split("\n").some(isResultLine)) setTimeout(() => end.abort(), 100); },
    });
    expect(res.ended).toBe(true);
    expect(res.exitCode).toBe(0);
    expect(killReason(res)).toBeUndefined();
    expect(Date.now() - t0).toBeLessThan(5_000);
  }, 10_000);

  test("result line", () => {
    expect(isResultLine(JSON.stringify({ type: "result", result: "done" }))).toBe(true);
    expect(isResultLine(JSON.stringify({ type: "assistant", message: { content: "result" } }))).toBe(false);
    expect(isResultLine('{"type":"result"')).toBe(false);
  });

  test("stdin-null prefix (item 730): the shell string runs with stdin from /dev/null", () => {
    const r = Bun.spawnSync(["tools/delegate/stdin-null", "readlink /proc/self/fd/0; cat; echo done"], { stdin: "pipe", timeout: 5_000 });
    expect(r.stdout.toString()).toBe("/dev/null\ndone\n");
  });
});
