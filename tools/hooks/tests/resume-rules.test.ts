/** The SendMessage resume guard (`resume-rules.ts`) through the PreToolUse `decide`. Run: `bun test ./tools/hooks/tests`. */
import { afterAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { decide } from "../claude-pretooluse.ts";
import { endsFinished, sliceOf } from "../resume-rules.ts";

const user = (text: string) => JSON.stringify({ type: "user", message: { role: "user", content: text } });
const toolUse = JSON.stringify({ type: "assistant", message: { role: "assistant", stop_reason: "tool_use", content: [{ type: "tool_use", name: "Bash" }] } });
const toolResult = JSON.stringify({ type: "user", message: { role: "user", content: [{ type: "tool_result", content: "ok" }] } });
const handback = JSON.stringify({ type: "assistant", message: { role: "assistant", stop_reason: "tool_use", content: [{ type: "tool_use", name: "SubagentHandback" }] } });
const attachment = JSON.stringify({ type: "attachment" });
const report = JSON.stringify({ type: "assistant", message: { role: "assistant", stop_reason: "end_turn", content: [{ type: "text", text: "acceptance: pass" }] } });

/** A parent session transcript path with one subagent (meta + transcript of `bytes` bytes of filler). */
const fixtureDirs: string[] = [];
afterAll(() => { for (const dir of fixtureDirs) rmSync(dir, { recursive: true, force: true }); });

function fixture(lines: string[], meta: Record<string, unknown>, bytes: number) {
  const dir = mkdtempSync(join(tmpdir(), "resume-"));
  fixtureDirs.push(dir);
  const parent = join(dir, "sess.jsonl");
  const sub = join(dir, "sess", "subagents");
  mkdirSync(sub, { recursive: true });
  const filler = JSON.stringify({ type: "system", pad: "x".repeat(Math.max(0, bytes)) });
  writeFileSync(join(sub, "agent-abc1.jsonl"), [lines[0], filler, ...lines.slice(1)].join("\n") + "\n");
  writeFileSync(join(sub, "agent-abc1.meta.json"), JSON.stringify(meta));
  return parent;
}

const send = (parent: string, to = "abc1") =>
  decide({ cwd: process.cwd(), tool_name: "SendMessage", tool_input: { to, message: "round 2" }, transcript_path: parent, session_id: "s" }, process.cwd());
const slice = { agentType: "wow_slice", description: "item 1847 slice i1847d" };
const prompt = user("Item 1847.\nSlice name: i1847d\nTime budget: 3 h");
const big = 500_000;   // about 125k tokens

describe("resume guard", () => {
  test("refuses a finished, large wow_slice run and names the handoff command", () => {
    const d = send(fixture([prompt, toolUse, toolResult, report], slice, big));
    expect(d && "deny" in d).toBe(true);
    const text = (d as { deny: string }).deny;
    expect(text).toContain("tools/roadmap/roadmap handoff 1847 --slice i1847d");
    expect(text).toContain("k tokens");
  });

  test("a finished run per its meta is refused even when the transcript ends on a tool result", () => {
    const d = send(fixture([prompt, toolUse, toolResult], { ...slice, finished: true }, big));
    expect(d && "deny" in d).toBe(true);
  });

  test("a running run passes", () => {
    expect(send(fixture([prompt, toolUse], slice, big))).toBeUndefined();
    expect(send(fixture([prompt, toolUse, toolResult], slice, big))).toBeUndefined();
  });

  test("a finished run under the limit passes", () => {
    expect(send(fixture([prompt, report], slice, 1000))).toBeUndefined();
  });

  test("another agent type, an unknown target and a missing transcript pass", () => {
    expect(send(fixture([prompt, report], { ...slice, agentType: "wow_tooling" }, big))).toBeUndefined();
    expect(send(fixture([prompt, report], slice, big), "nope")).toBeUndefined();
    expect(send(fixture([prompt, report], slice, big), "../x")).toBeUndefined();
    expect(decide({ cwd: process.cwd(), tool_name: "SendMessage", tool_input: { to: "abc1" } }, process.cwd())).toBeUndefined();
  });

  test("the limit follows WOW_RESUME_TOKEN_LIMIT", () => {
    const parent = fixture([prompt, report], slice, 20_000);
    expect(send(parent)).toBeUndefined();
    process.env.WOW_RESUME_TOKEN_LIMIT = "1000";
    try {
      expect(send(parent)).toBeDefined();
    } finally {
      delete process.env.WOW_RESUME_TOKEN_LIMIT;
    }
  });

  test("endsFinished and sliceOf", () => {
    expect(endsFinished([toolUse, report].join("\n"))).toBe(true);
    expect(endsFinished([toolUse, toolResult, handback, toolResult, attachment].join("\n"))).toBe(true);
    expect(endsFinished([handback, toolResult, user("next round")].join("\n"))).toBe(false);
    expect(endsFinished([toolUse, toolResult].join("\n"))).toBe(false);
    expect(endsFinished(toolUse)).toBe(false);
    expect(sliceOf("Slice i1777k for item 1777. Base: bots tip.")).toBe("i1777k");
    expect(sliceOf("run ./stack.sh new i9z --stage x")).toBe("i9z");
    expect(sliceOf("no slice here")).toBeUndefined();
  });
});
