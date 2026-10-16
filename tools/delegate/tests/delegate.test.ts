/** bun-test cases for delegate's --route claude helpers (roadmap 572). Offline: no claude, no pi, no model. */
import { describe, expect, test } from "bun:test";

import { claudeArgs, claudeMarkArgs, claudePrompt, claudeRoute, claudeRunAddArgs, claudeUsageError, parseClaudeStream } from "../delegate.ts";

describe("claude route", () => {
  test("argv builder", () => {
    const a = claudeArgs("wow_tooling", "haiku", 572);
    expect(a.slice(0, 9)).toEqual(["-p", "--agent", "wow_tooling", "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--model"]);
    expect(a[9]).toBe("haiku");
    expect(a[a.length - 1]).toBe(claudePrompt(572));
    expect(claudeArgs("wow_slice", undefined, 1)).not.toContain("--model");
  });

  test("fixed prompt names the brief commands", () => {
    const p = claudePrompt(572);
    expect(p).toContain("roadmap brief show 572");
    expect(p).toContain("--source handback");
    expect(p).toContain("roadmap brief set 572 --file");
  });

  test("stream-json result parser", () => {
    const lines = [
      JSON.stringify({ type: "system", subtype: "init" }),
      "not json",
      JSON.stringify({ type: "assistant", message: {} }),
      JSON.stringify({ type: "result", subtype: "success", is_error: false, result: "done: all green", num_turns: 14, total_cost_usd: 0.42, usage: { input_tokens: 1000, output_tokens: 250, cache_read_input_tokens: 9 } }),
    ];
    expect(parseClaudeStream(lines)).toEqual({ final: "done: all green", turns: 14, tokens: 1250, cost: 0.42, isError: false, seen: true });
    expect(parseClaudeStream([JSON.stringify({ type: "result", subtype: "error_max_turns", is_error: true })]).isError).toBe(true);
    expect(parseClaudeStream(["{}"]).seen).toBe(false);
  });

  test("run-add argv: claude model class as route, no --usd", () => {
    const ra = claudeRunAddArgs(572, { agent: "wow_tooling", model: "sonnet", startedMs: Date.UTC(2026, 9, 16, 1, 2, 3, 400), endedMs: Date.UTC(2026, 9, 16, 1, 30, 0), turns: 14, tokens: 1250, log: "/x/delegate/2026-wow_tooling.jsonl" });
    expect(ra.join(" ")).toBe(
      "run add 572 --phase run --route sonnet --model sonnet --agent wow_tooling --started 2026-10-16T01:02:03Z --ended 2026-10-16T01:30:00Z --calls 14 --tokens 1250 --source delegate:2026-wow_tooling.jsonl",
    );
    expect(ra).not.toContain("--usd");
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
