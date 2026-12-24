/**
 * Bun-test surface for the Claude Code PreToolUse worktree guard (roadmap 380). The full selftest is
 * `tools/hooks/tests/claude-pretooluse.ts` (run by `tools/tests/run-all.sh`); this file exists so
 * `bun test ./tools/hooks/tests` exercises the guard directly. Run: `bun test ./tools/hooks/tests`
 * (the `./` matters: a bare path is a name filter, so bun scans the whole checkout, runtime symlinks
 * included, and hangs).
 */
import { afterAll, describe, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { decide, render } from "../claude-pretooluse.ts";

// The pace guard of a wow_slice Agent call fails open on a missing `usage` command: these cases see no pace decision.
process.env.WOW_USAGE_CMD = "/nonexistent/usage";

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

  test("refuses a forcing delete of a work/, tooling/ or isolate/ branch", () => {
    expect(verdict("git branch -D tooling/foo")).toBe("deny");
    expect(verdict("git branch -D work/foo")).toBe("deny");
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

  test("refuses a wow_* Agent run that names no item; lets an ad-hoc Explore through", () => {
    const d = agent({ subagent_type: "wow_tooling", description: "fix the hook", prompt: "do it" });
    expect(d !== undefined && "deny" in d).toBe(true);
    expect(agent({ subagent_type: "Explore", description: "find callers", prompt: "search" })).toBeUndefined();
  });

  test("a wow_slice run on any model passes the run guard", () => {
    expect(agent({ subagent_type: "wow_slice", model: "opus", description: "item 12 run", prompt: "x" })).toBeUndefined();
    expect(agent({ subagent_type: "wow_slice", model: "sonnet", description: "item 12 run", prompt: "x" })).toBeUndefined();
    expect(agent({ subagent_type: "wow_slice", description: "item 12 run", prompt: "x" })).toBeUndefined();
    expect(agent({ subagent_type: "wow_tooling", model: "opus", description: "item 12 run", prompt: "x" })).toBeUndefined();
    const miss = agent({ subagent_type: "wow_slice", model: "opus", description: "run", prompt: "x" });
    expect(miss !== undefined && "deny" in miss).toBe(true);
  });

  test("an attributed Agent run passes unmarked", () => {
    expect(agent({ subagent_type: "wow_tooling", description: "item 384 observe bounded", prompt: "x" })).toBeUndefined();
    expect(agent({ subagent_type: "wow_slice", model: "opus", description: "#412 debug", prompt: "cause" })).toBeUndefined();
    expect(agent({ subagent_type: "general-purpose", description: "research", prompt: "for roadmap 401 only" })).toBeUndefined();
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
    try {
      const big = "x".repeat(200 * 1024);
      for (const name of ["shot.png", "shot.JPG", "shot.jpeg", "shot.webp"]) {
        writeFileSync(`${dir}/${name}`, big);
        expect(oversizeBytes(`${dir}/${name}`)).toBeUndefined();
      }
      writeFileSync(`${dir}/log.md`, big);
      expect(oversizeBytes(`${dir}/log.md`)).toBe(200 * 1024);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
});

describe("source reads are not refused", () => {
  const dir = mkdtempSync(join(tmpdir(), "bigread-"));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  writeFileSync(join(dir, "big.cpp"), Array.from({ length: 200 }, (_, i) => `line ${i}`).join("\n") + "\n");
  test("long sed spans, whole-file cat and recursive grep pass", () => {
    expect(verdict("sed -n 2820,2920p a.cpp")).toBe("allow");
    expect(verdict(`cat ${dir}/big.cpp`)).toBe("allow");
    expect(verdict('grep -rn "Foo" .')).toBe("allow");
  });
});

describe("in-session re-runs", () => {
  const root = process.cwd();
  test("a wow_* Agent call for an item that already ran is not refused", () => {
    const d = decide({ cwd: root, tool_name: "Agent", tool_input: { subagent_type: "wow_slice", description: "item 471 rerun", prompt: "x" } }, root);
    expect(d).toBeUndefined();
  });
});

describe("queue add approval guard (item 664)", () => {
  const root = process.cwd();
  const row = (item: number, answer: string, session = "s1") => ({ ts: "t", session_id: session, item, question: `Approve item ${item}?`, answer });
  const bash = (command: string, rows: ReturnType<typeof row>[], session = "s1", acceptance: string | undefined = undefined) =>
    decide({ cwd: root, tool_name: "Bash", tool_input: { command }, session_id: session }, root, () => acceptance, () => rows, () => undefined);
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

  test("a last run that reported acceptance: pass lets the queue through with no answer; fail does not", () => {
    expect(bash("tools/roadmap/roadmap queue add 664 --sha abc", [], "s1", "pass")).toBeUndefined();
    expect(denied(bash("tools/roadmap/roadmap queue add 664 --sha abc", [], "s1", "fail"))).toContain("approval-guard");
    expect(denied(bash("tools/roadmap/roadmap queue add 664 --sha abc", [], "s1", "not-run"))).toContain("approval-guard");
  });

  test("the refusal names the acceptance-pass route as well as the user's approval", () => {
    const why = denied(bash("tools/roadmap/roadmap queue add 664 --sha abc", [], "s1", "not-run"));
    expect(why).toContain("roadmap run acceptance 664 pass");
    expect(why).toContain("AskUserQuestion");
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

describe("subagent identity and live routes", () => {
  const root = process.cwd();
  const v = (tool_name: string, tool_input: Record<string, unknown>, who: { agent_type?: string; agent_id?: string }) => {
    const d = decide({ cwd: root, tool_name, tool_input, ...who }, root);
    return d === undefined ? "allow" : "deny" in d ? "deny" : "context";
  };
  const sub = { agent_type: "general-purpose", agent_id: "t1" };
  const top = { agent_type: "claude" };

  test("a top-level session with an agent definition is not refused", () => {
    expect(v("Bash", { command: "docker compose ps" }, top)).toBe("allow");
    expect(v("Bash", { command: "tools/observe/observe live console x" }, top)).toBe("allow");
    expect(v("Edit", { file_path: `${root}/local_sql_fixes/characters/x.sql` }, top)).toBe("allow");
  });

  test("a subagent (agent_id) is refused; wow_* types are refused without agent_id", () => {
    expect(v("Bash", { command: "docker compose ps" }, sub)).toBe("deny");
    expect(v("Bash", { command: "docker compose ps" }, { agent_type: "Explore", agent_id: "t2" })).toBe("deny");
    expect(v("Bash", { command: "docker compose ps" }, { agent_type: "wow_slice" })).toBe("deny");
    expect(v("Bash", { command: "tools/observe/observe live console x" }, { agent_type: "wow_tooling" })).toBe("deny");
    expect(v("Edit", { file_path: `${root}/local_sql_fixes/characters/x.sql` }, { agent_type: "wow_tooling" })).toBe("deny");
  });

  test("quoted prose is not a live route; a bash -c argument is", () => {
    expect(v("Bash", { command: 'tools/roadmap/roadmap record 1 --what "observe live console and docker compose"' }, sub)).toBe("allow");
    expect(v("Bash", { command: 'bash -c "docker compose up"' }, sub)).toBe("deny");
    expect(v("Bash", { command: 'docker stop "wowmidnight-worldserver"' }, sub)).toBe("deny");
  });
});

describe("stdin guard", () => {
  test("refuses a cat with nothing to read", () => {
    for (const c of [
      "cat > /dev/null",
      "cat",
      "cat - > /tmp/x",
      "cd /tmp/w; cat > /dev/null; timeout 300 python3 wave.py | head -40",
      "cat > /tmp/w.py <<'E'\nprint(1)\nE\ncd /tmp; cat > /dev/null; python3 w.py",
      "true || cat >/dev/null 2>&1",
      "make &&\ncat >> 'a file' && echo x",
    ])
      expect([c, verdict(c)]).toEqual([c, "deny"]);
  });

  test("allows a cat that has an input", () => {
    for (const c of [
      "cat notes.txt",
      "cat 'a file' > b",
      "cat > /tmp/x <<'E'\ncat > /dev/null\nE",
      "cat <<E > /tmp/x\na\nE",
      "cat > /tmp/x <<< text",
      "cat < a > b",
      "cat >a <b",
      "echo a | cat > /tmp/x",
      "echo a |\n cat",
      "echo a | \\\n cat > b",
      "echo a |& cat",
      "seq 3 | { read x; cat > /tmp/x; }",
      "seq 3 | (read x; cat)",
      "seq 3 | while read x; do cat; done",
      "echo 'x; cat > /dev/null; y'",
      "docker exec -i c cat > f",
      "ls; cat a; cat b",
    ])
      expect([c, verdict(c)]).toEqual([c, "allow"]);
  });
});
