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
  const agent = (ti: Record<string, unknown>) => decide({ cwd: root, tool_name: "Agent", tool_input: ti }, root);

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
      mark: ["mark", "384", "start", "--if-absent", "--route", "haiku", "--model", "claude-haiku-5-5", "--agent", "wow_tooling"],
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

describe("big source reads (item 452)", () => {
  const dir = mkdtempSync(join(tmpdir(), "bigread-"));
  const lines = (n: number) => Array.from({ length: n }, (_, i) => `line ${i}`).join("\n") + "\n";
  writeFileSync(join(dir, "big.cpp"), lines(200));
  writeFileSync(join(dir, "small.cpp"), lines(10));
  writeFileSync(join(dir, "notes.md"), lines(200));

  test("sed -n spans over 60 lines are refused; short, piped and redirected ones pass", () => {
    expect(verdict("sed -n 2820,2920p a.cpp")).toBe("deny");
    expect(verdict("sed -n '2820,2920p' a.cpp")).toBe("deny");
    expect(verdict("sed -n -e 1,40p -e 100,140p a.cpp")).toBe("deny");
    expect(verdict("sed -n 2820,2870p a.cpp")).toBe("allow");
    expect(verdict("sed -n 1,400p a.cpp | grep foo")).toBe("allow");
    expect(verdict("sed -n 1,400p a.cpp > /tmp/x")).toBe("allow");
  });

  test("cat of a source file over 60 lines is refused; small, piped, non-source, variable pass", () => {
    expect(verdict(`cat ${dir}/big.cpp`)).toBe("deny");
    expect(verdict(`cd ${dir} && cat big.cpp`)).toBe("deny");
    expect(verdict(`cat ${dir}/small.cpp`)).toBe("allow");
    expect(verdict(`cat ${dir}/big.cpp | head -40`)).toBe("allow");
    expect(verdict(`cat ${dir}/notes.md`)).toBe("allow");
    expect(verdict("cat $X/big.cpp")).toBe("allow");
    expect(verdict(`cat ${dir}/missing.cpp`)).toBe("allow");
  });
});
