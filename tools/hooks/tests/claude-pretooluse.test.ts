/**
 * Bun-test surface for the Claude Code PreToolUse worktree guard (roadmap 380). The full selftest is
 * `tools/hooks/tests/claude-pretooluse.ts` (run by `tools/tests/run-all.sh`); this file exists so
 * `bun test tools/hooks/tests` exercises the guard directly. Run: `bun test tools/hooks/tests`.
 */
import { describe, expect, test } from "bun:test";

import { decide } from "../claude-pretooluse.ts";

function verdict(command: string): "allow" | "deny" | "context" {
  const d = decide({ cwd: process.cwd(), tool_name: "Bash", tool_input: { command } }, process.cwd());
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
