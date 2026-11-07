/**
 * Bun-test surface for the Claude Code PreToolUse worktree guard (roadmap 380). The full selftest is
 * `tools/hooks/tests/claude-pretooluse.ts` (run by `tools/tests/run-all.sh`); this file exists so
 * `bun test ./tools/hooks/tests` exercises the guard directly. Run: `bun test ./tools/hooks/tests`
 * (the `./` matters: a bare path is a name filter, so bun scans the whole checkout, runtime symlinks
 * included, and hangs).
 */
import { describe, expect, test } from "bun:test";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { decide, delegatesSlice, type SliceCount } from "../claude-pretooluse.ts";

const noSlices = (): SliceCount => ({ cap: 3, held: 0, running: [] });

function verdict(command: string): "allow" | "deny" | "context" {
  const d = decide({ cwd: process.cwd(), tool_name: "Bash", tool_input: { command } }, process.cwd(), undefined, undefined, undefined, noSlices);
  return d === undefined ? "allow" : "deny" in d ? "deny" : "context";
}

describe("worktree guard", () => {
  test("refuses a raw removal of an isolation worktree path", () => {
    expect(verdict("git worktree remove .claude/worktrees/foo")).toBe("deny");
    expect(verdict("git worktree remove --force .omp/worktrees/foo")).toBe("deny");
    expect(verdict("git -C /repo worktree remove /repo/.claude/worktrees/foo")).toBe("deny");
  });

  test("refuses a forcing delete of a tooling/ or isolate/ branch", () => {
    expect(verdict("git branch -D tooling/foo")).toBe("deny");
    expect(verdict("git branch -d isolate/foo")).toBe("deny");
    expect(verdict("git branch --delete tooling/foo")).toBe("deny");
    expect(verdict("git branch -D refs/heads/tooling/foo")).toBe("deny");
  });

  test("ignores text that only mentions a removal; still refuses executed ones (item 575)", () => {
    expect(verdict("cat > /tmp/x <<'EOF'\ngit worktree remove .claude/worktrees/foo\nEOF")).toBe("allow");
    expect(verdict('tools/roadmap/roadmap add --what "the git worktree remove .claude/worktrees/ guard misfires"')).toBe("allow");
    expect(verdict("echo 'git branch -D tooling/foo'")).toBe("allow");
    expect(verdict('git worktree remove ".claude/worktrees/foo"')).toBe("deny");
    expect(verdict('bash -c "git worktree remove .claude/worktrees/foo"')).toBe("deny");
    expect(verdict("bash <<EOF\ngit worktree remove .claude/worktrees/foo\nEOF")).toBe("deny");
    expect(verdict("git branch -D 'tooling/foo'")).toBe("deny");
    // An unbalanced quote never masks the text after it (fails closed).
    expect(verdict("bash <<EOF\necho don't\ngit worktree remove .claude/worktrees/foo\nEOF")).toBe("deny");
    expect(verdict("echo it's; git worktree remove .claude/worktrees/foo")).toBe("deny");
  });

  test("allows other git commands, slice/* branches and the isolate CLI", () => {
    expect(verdict("git branch -D slice/foo")).toBe("allow");
    expect(verdict("git worktree list")).toBe("allow");
    expect(verdict("git worktree add .claude/worktrees/foo")).toBe("allow");
    expect(verdict("git branch -m tooling/foo hold/foo")).toBe("allow");
    expect(verdict("tools/isolate/isolate remove foo")).toBe("allow");
  });

  test("the denial points at the isolate CLI", () => {
    const d = decide(
      { cwd: process.cwd(), tool_name: "Bash", tool_input: { command: "git branch -D tooling/foo" } },
      process.cwd(),
    );
    if (d === undefined || !("deny" in d)) throw new Error("expected a deny");
    expect(d.deny).toContain("tools/isolate/isolate");
  });
});

describe("run guard (roadmap 423)", () => {
  const root = process.cwd();
  const agent = (ti: Record<string, unknown>, runs: (item: number) => number | undefined = () => 0) =>
    decide({ cwd: root, tool_name: "Agent", tool_input: ti }, root, runs, undefined, undefined, noSlices);

  test("refuses a delegate call without --item; allows one with it, --help and a path mention", () => {
    expect(verdict('tools/delegate/delegate wow_tooling --cwd x "brief"')).toBe("deny");
    expect(verdict('cd /r && /r/tools/delegate/delegate wow_slice "brief"')).toBe("deny");
    expect(verdict('tools/delegate/delegate wow_tooling --item 384 --cwd x "brief"')).toBe("allow");
    expect(verdict("tools/delegate/delegate --help")).toBe("allow");
    expect(verdict("sed -n 1,30p tools/delegate/delegate.ts")).toBe("allow");
    expect(verdict("cat tools/delegate/delegate")).toBe("allow");
    expect(verdict("bun run tools/delegate/tests/delegate.ts")).toBe("allow");
  });

  test("refuses a wow_* Agent run that names no item; lets an ad-hoc Explore through unmarked", () => {
    const d = agent({ subagent_type: "wow_tooling", description: "fix the hook", prompt: "do it" });
    expect(d !== undefined && "deny" in d).toBe(true);
    expect(agent({ subagent_type: "Explore", description: "find callers", prompt: "search" })).toBeUndefined();
  });

  test("an attributed Agent run opens the item's mark with route, model and agent", () => {
    expect(agent({ subagent_type: "wow_tooling", description: "item 384 observe bounded", prompt: "x" })).toEqual({
      mark: ["mark", "384", "start", "--if-absent", "--route", "sonnet", "--model", "claude-sonnet-5-5", "--agent", "wow_tooling"],
    });
    expect(agent({ subagent_type: "wow_slice", model: "opus", description: "#412 debug", prompt: "x" })).toEqual({
      mark: ["mark", "412", "start", "--if-absent", "--route", "opus", "--model", "claude-opus-5-5", "--agent", "wow_slice"],
    });
    // no model, built-in agent -> the main model; the item comes from the prompt when the description has none
    expect(agent({ subagent_type: "general-purpose", description: "research", prompt: "for roadmap 401 only" })).toEqual({
      mark: ["mark", "401", "start", "--if-absent", "--route", "opus", "--model", "claude-opus-5-5", "--agent", "general-purpose"],
    });
  });

  test("a prompt naming several items is not attributed", () => {
    const d = agent({ subagent_type: "wow_tooling", description: "tooling", prompt: "item 383 then item 384" });
    expect(d !== undefined && "deny" in d).toBe(true);
  });
});

describe("oversize read rule", () => {
  test("exempts images, still refuses a big text file", async () => {
    const { mkdtempSync, writeFileSync } = await import("node:fs");
    const { tmpdir } = await import("node:os");
    const { oversizeBytes } = await import("../noise-rules.ts");
    const dir = mkdtempSync(`${tmpdir()}/noise-`);
    const big = "x".repeat(200 * 1024);
    for (const name of ["shot.png", "shot.JPG", "shot.jpeg", "shot.webp"]) {
      writeFileSync(`${dir}/${name}`, big);
      expect(oversizeBytes(`${dir}/${name}`)).toBeUndefined();
    }
    writeFileSync(`${dir}/log.md`, big);
    expect(oversizeBytes(`${dir}/log.md`)).toBe(200 * 1024);
  });
});

describe("source reads are not refused", () => {
  const dir = mkdtempSync(join(tmpdir(), "bigread-"));
  writeFileSync(join(dir, "big.cpp"), Array.from({ length: 200 }, (_, i) => `line ${i}`).join("\n") + "\n");
  test("long sed spans, whole-file cat and recursive grep pass", () => {
    expect(verdict("sed -n 2820,2920p a.cpp")).toBe("allow");
    expect(verdict(`cat ${dir}/big.cpp`)).toBe("allow");
    expect(verdict('grep -rn "Foo" .')).toBe("allow");
  });
});

describe("run waste guards (item 722)", () => {
  const root = process.cwd();
  const bash = (command: string) => decide({ cwd: root, tool_name: "Bash", tool_input: { command } }, root, undefined, undefined, undefined, noSlices);
  const agent = (ti: Record<string, unknown>, runs: (item: number) => number | undefined) =>
    decide({ cwd: root, tool_name: "Agent", tool_input: ti }, root, runs, undefined, undefined, noSlices);

  test("dispatch ready --force from a model Bash call is refused with the ! reason", () => {
    for (const cmd of [
      "roadmap dispatch ready 9 --agent wow_slice --model sonnet --force",
      "tools/roadmap/roadmap dispatch ready 9 --force --agent wow_slice --model sonnet",
      "cd /r && tools/roadmap/roadmap --root x dispatch ready 9 --agent wow_slice --model sonnet --force",
    ]) {
      const d = bash(cmd);
      expect(d !== undefined && "deny" in d ? d.deny : "").toContain('ask them to run it with "! <command>"');
    }
  });

  test("the same command without --force, launch --force and a mere mention are allowed", () => {
    expect(bash("tools/roadmap/roadmap dispatch ready 9 --agent wow_slice --model sonnet")).toBeUndefined();
    expect(bash("tools/roadmap/roadmap dispatch launch 9 --force")).toBeUndefined();
    expect(bash('grep -n "dispatch ready --force" docs/roadmap-format.md')).toBeUndefined();
  });

  test("a wow_* Agent call for an item with runs>=1 is refused; 0 runs and a failing call are not", () => {
    const ti = { subagent_type: "wow_slice", description: "item 471 rerun", prompt: "x" };
    const d = agent(ti, () => 7);
    expect(d !== undefined && "deny" in d ? d.deny : "").toContain("item 471 already has a delegate run; re-runs go through dispatch ready (the run gate)");
    expect(agent(ti, () => 0) && "mark" in (agent(ti, () => 0) as object)).toBe(true);
    expect(agent(ti, () => undefined)).toHaveProperty("mark");
    expect(agent({ subagent_type: "general-purpose", description: "item 471 research", prompt: "x" }, () => 7)).toHaveProperty("mark");
  });
});

describe("queue add approval guard (item 664)", () => {
  const root = process.cwd();
  const row = (item: number, answer: string, session = "s1") => ({ ts: "t", session_id: session, item, question: `Approve item ${item}?`, answer });
  const bash = (command: string, rows: ReturnType<typeof row>[], session = "s1") =>
    decide({ cwd: root, tool_name: "Bash", tool_input: { command }, session_id: session }, root, undefined, () => rows, undefined, noSlices);
  const denied = (d: ReturnType<typeof decide>) => (d !== undefined && "deny" in d ? d.deny : "");

  test("queue add without the user's approval is refused", () => {
    expect(denied(bash("tools/roadmap/roadmap queue add 664 --sha abc", []))).toContain("approval-guard");
    expect(denied(bash("tools/roadmap/roadmap queue add 664", [row(664, "Hold, don't land")]))).toContain("approval-guard");
    expect(denied(bash("tools/roadmap/roadmap queue add 664", [row(665, "Approve, reap, re-queue")]))).toContain("approval-guard");
    expect(denied(bash("tools/roadmap/roadmap queue add 664", [row(664, "Approve", "other")]))).toContain("approval-guard");
    expect(denied(bash("cd /r && roadmap queue add --kind slice 664", []))).toContain("approval-guard");
  });

  test("an Approve answer for the item in this session lets it through; other verbs are untouched", () => {
    expect(bash("tools/roadmap/roadmap queue add 664 --sha abc --branch slice/x", [row(664, "Approve, reap, re-queue (Recommended)")])).toBeUndefined();
    expect(bash("tools/roadmap/roadmap queue status", [])).toBeUndefined();
    expect(bash('rg -n "queue add" docs/', [])).toBeUndefined();
  });

  test("the approvals ledger is not the model's to write", () => {
    expect(denied(bash("echo x >> /r/roadmap/approvals.jsonl", []))).toContain("approval-guard");
    expect(bash("tail -3 /r/roadmap/approvals.jsonl", [])).toBeUndefined();
    expect(bash("tail -n 2 /r/roadmap/approvals.jsonl 2>&1 | cut -c1-200; tools/roadmap/roadmap record 1 --append-evidence x 2>&1", [])).toBeUndefined();
    expect(denied(bash("tee -a /r/roadmap/approvals.jsonl < x", []))).toContain("approval-guard");
    expect(denied(bash("rm -f /r/roadmap/approvals.jsonl", []))).toContain("approval-guard");
    const w = decide({ cwd: root, tool_name: "Write", tool_input: { file_path: "/r/roadmap/approvals.jsonl", content: "" } }, root);
    expect(denied(w)).toContain("approval-guard");
  });
});

describe("slice cap", () => {
  const root = process.cwd();
  const three: SliceCount = {
    cap: 3, held: 2,
    running: [{ name: "slice-i801", item: "801" }, { name: "slice-i802", item: "802" }, { name: "alpha", item: "?" }],
  };
  const two: SliceCount = { ...three, running: three.running.slice(0, 2) };
  const agent = (type: string, count: SliceCount | undefined) =>
    decide({ cwd: root, tool_name: "Agent", tool_input: { subagent_type: type, description: "item 544 run", prompt: "x" } }, root, () => 0, undefined, undefined, () => count);
  const bash = (command: string, count: SliceCount | undefined) =>
    decide({ cwd: root, tool_name: "Bash", tool_input: { command } }, root, undefined, undefined, undefined, () => count);
  const denied = (d: ReturnType<typeof decide>) => (d !== undefined && "deny" in d ? d.deny : "");

  test("a 4th wow_slice Agent launch is refused, naming the running slices and their items", () => {
    const why = denied(agent("wow_slice", three));
    expect(why).toContain("slice-cap: 3 of 3");
    expect(why).toContain("slice-i801 (item 801)");
    expect(why).toContain("alpha (item ?)");
  });

  test("below the cap, unreadable count, or another agent: the launch goes ahead", () => {
    expect(agent("wow_slice", two)).toHaveProperty("mark");
    expect(agent("wow_slice", undefined)).toHaveProperty("mark");
    expect(agent("wow_tooling", three)).toHaveProperty("mark");
  });

  test("a delegate wow_slice launch is refused at the cap; wow_tooling and --help are not", () => {
    expect(denied(bash('tools/delegate/delegate --item 544 wow_slice "brief"', three))).toContain("slice-cap");
    expect(bash('tools/delegate/delegate --item 544 wow_slice "brief"', two)).toBeUndefined();
    expect(bash('tools/delegate/delegate --item 544 wow_tooling "brief"', three)).toBeUndefined();
    expect(delegatesSlice("tools/delegate/delegate --help wow_slice")).toBe(false);
    expect(delegatesSlice("grep wow_slice tools/delegate/delegate.ts")).toBe(false);
  });
});
