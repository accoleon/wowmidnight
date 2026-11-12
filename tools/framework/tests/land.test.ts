/**
 * Selftest for `framework land` on a scratch repo: a throwaway git repo with a `work/<name>` worktree,
 * a stub roadmap CLI (WOW_ROADMAP_CMD) that logs its argv, and a private landing lock (WOW_LANDING_LOCK).
 * It locks the order (merge -> isolate remove -> roadmap), the one output line, and that each failure
 * leaves the state its line names.
 *
 *     bun test ./tools/framework/tests/land.test.ts
 */
import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const CLI = resolve(import.meta.dir, "..", "framework.ts");
const ISOLATE = resolve(import.meta.dir, "..", "..", "isolate", "isolate.ts");
const dirs: string[] = [];
afterEach(() => {
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true });
});

function git(cwd: string, ...args: string[]): string {
  const r = spawnSync("git", args, { cwd, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")}: ${r.stderr || r.stdout}`);
  return (r.stdout ?? "").trim();
}

type Fx = { repo: string; wt: string; log: string; roadmap: string; lock: string };

/** A repo on `main` with worktree .claude/worktrees/demo on work/demo (or `prefix`) carrying one commit. */
function fixture(roadmapFails = "", prefix = "work/"): Fx {
  const base = mkdtempSync(join(tmpdir(), "land-fixture-"));
  dirs.push(base);
  const repo = join(base, "repo");
  mkdirSync(repo);
  git(repo, "init", "-q", "-b", "main");
  git(repo, "config", "user.name", "Land Test");
  git(repo, "config", "user.email", "land@test.invalid");
  writeFileSync(join(repo, "a.txt"), "base\n");
  git(repo, "add", "a.txt");
  git(repo, "commit", "-qm", "init");
  const wt = join(repo, ".claude", "worktrees", "demo");
  git(repo, "worktree", "add", "-q", "-b", `${prefix}demo`, wt);
  writeFileSync(join(wt, "a.txt"), "feature\n");
  git(wt, "commit", "-qam", "feature");
  const log = join(base, "roadmap.log");
  const roadmap = join(base, "roadmap");
  // show prints the record header; the verb named in roadmapFails exits 1.
  writeFileSync(
    roadmap,
    `#!/bin/sh\necho "$*" >> '${log}'\n` +
      `[ "$1" = '${roadmapFails}' ] && { echo "roadmap $1: refused" >&2; exit 1; }\n` +
      `[ "$1" = show ] && echo "# $2  [verified]  region=done  priority=3"\nexit 0\n`,
  );
  chmodSync(roadmap, 0o755);
  return { repo, wt, log, roadmap, lock: join(base, "landing.lock") };
}

function land(fx: Fx, ...args: string[]) {
  const env = { ...process.env, WOW_ROADMAP_CMD: fx.roadmap, WOW_LANDING_LOCK: fx.lock, WOW_ISOLATE_CLI: ISOLATE };
  delete env.WOW_LANDING_LOCK_HELD;
  const r = spawnSync(process.execPath, [CLI, "land", ...args], { cwd: fx.repo, encoding: "utf8", env });
  return { code: r.status ?? -1, out: (r.stdout ?? "").trim(), err: (r.stderr ?? "").trim() };
}

const calls = (fx: Fx) => (existsSync(fx.log) ? readFileSync(fx.log, "utf8").trim().split("\n") : []);
const tipOf = (fx: Fx) => git(fx.repo, "rev-parse", "--short", "work/demo");
const branchExists = (fx: Fx) => spawnSync("git", ["rev-parse", "-q", "--verify", "refs/heads/work/demo"], { cwd: fx.repo }).status === 0;

describe("framework land", () => {
  test("a worktree on the older tooling/ prefix lands too", () => {
    const fx = fixture("", "tooling/");
    const r = land(fx, "demo", "--item", "7", "--evidence", "shipped X");
    expect(r.code).toBe(0);
    expect(r.out).toMatch(/^land demo: merged tooling\/demo \w+ as \w+; worktree removed; item 7 -> verified$/);
    expect(existsSync(fx.wt)).toBe(false);
  });

  test("a worktree on any other branch is refused", () => {
    const fx = fixture("", "feature/");
    const r = land(fx, "demo", "--item", "7", "--evidence", "x");
    expect(r.code).toBe(1);
    expect(r.err).toContain("not work/demo");
  });

  test("merges, removes the worktree, records done; one line", () => {
    const fx = fixture();
    const tip = tipOf(fx);
    const r = land(fx, "demo", "--item", "7", "--evidence", "shipped X");
    expect(r.code).toBe(0);
    expect(r.out.split("\n")).toHaveLength(1);
    expect(r.out).toMatch(new RegExp(`^land demo: merged work/demo ${tip} as \\w+; worktree removed; item 7 -> verified$`));
    expect(git(fx.repo, "log", "-1", "--format=%s %P")).toMatch(/^Merge work\/demo: item 7 \w+ \w+$/);
    expect(readFileSync(join(fx.repo, "a.txt"), "utf8")).toBe("feature\n");
    expect(existsSync(fx.wt)).toBe(false);
    expect(branchExists(fx)).toBe(false);
    expect(calls(fx)).toEqual(["show 7", `done 7 --evidence shipped X --artifact ${tip}`, "show 7"]);
  });

  test("--lifecycle and --what go through roadmap record", () => {
    const fx = fixture();
    const tip = tipOf(fx);
    const r = land(fx, "demo", "--item", "7", "--evidence", "E", "--what", "W", "--lifecycle", "delivered");
    expect(r.code).toBe(0);
    expect(calls(fx)[1]).toBe(`record 7 --lifecycle delivered --evidence E --artifact ${tip} --what W`);
  });

  test("--what without --lifecycle: record --what, then done", () => {
    const fx = fixture();
    const r = land(fx, "demo", "--item", "7", "--evidence", "E", "--what", "W");
    expect(r.code).toBe(0);
    expect(calls(fx).slice(1, 3).map((c) => c.split(" ")[0])).toEqual(["record", "done"]);
  });

  test("a merge conflict is aborted; main, worktree and roadmap untouched", () => {
    const fx = fixture();
    writeFileSync(join(fx.repo, "a.txt"), "main moved\n");
    git(fx.repo, "commit", "-qam", "main moved");
    const before = git(fx.repo, "rev-parse", "--short", "main");
    const r = land(fx, "demo", "--item", "7", "--evidence", "E");
    expect(r.code).toBe(1);
    expect(r.err).toContain(`FAILED at merge`);
    expect(r.err).toContain(`merge aborted, main unchanged at ${before}`);
    expect(git(fx.repo, "rev-parse", "--short", "main")).toBe(before);
    expect(git(fx.repo, "status", "--porcelain", "--untracked-files=no")).toBe("");
    expect(existsSync(fx.wt)).toBe(true);
    expect(calls(fx)).toEqual(["show 7"]);
  });

  test("a dirty worktree stops at preflight with nothing changed", () => {
    const fx = fixture();
    writeFileSync(join(fx.wt, "b.txt"), "loose\n");
    const before = git(fx.repo, "rev-parse", "main");
    const r = land(fx, "demo", "--item", "7", "--evidence", "E");
    expect(r.code).toBe(1);
    expect(r.err).toMatch(/FAILED at preflight: .*uncommitted changes.*nothing changed/);
    expect(git(fx.repo, "rev-parse", "main")).toBe(before);
    expect(calls(fx)).toEqual([]);
  });

  test("main not checked out stops at preflight", () => {
    const fx = fixture();
    git(fx.repo, "switch", "-q", "-c", "other");
    const r = land(fx, "demo", "--item", "7", "--evidence", "E");
    expect(r.code).toBe(1);
    expect(r.err).toContain("is on 'other', not main; nothing changed");
  });

  test("an unknown item stops at preflight", () => {
    const fx = fixture("show");
    const r = land(fx, "demo", "--item", "7", "--evidence", "E");
    expect(r.code).toBe(1);
    expect(r.err).toContain("FAILED at preflight: roadmap show 7: roadmap show: refused; nothing changed");
    expect(existsSync(fx.wt)).toBe(true);
  });

  test("a failed roadmap write names the steps already done and what is left", () => {
    const fx = fixture("done");
    const r = land(fx, "demo", "--item", "7", "--evidence", "E");
    expect(r.code).toBe(1);
    expect(r.err).toMatch(/FAILED at roadmap done \(merged work\/demo \w+ as \w+; worktree removed\): roadmap done: refused; left: the roadmap record of item 7$/);
    expect(existsSync(fx.wt)).toBe(false);
  });

  test("a branch already in main skips the merge", () => {
    const fx = fixture();
    git(fx.repo, "merge", "-q", "--no-ff", "-m", "by hand", "work/demo");
    const head = git(fx.repo, "rev-parse", "main");
    const r = land(fx, "demo", "--item", "7", "--evidence", "E");
    expect(r.code).toBe(0);
    expect(r.out).toMatch(/^land demo: work\/demo \w+ already in main; worktree removed; item 7 -> verified$/);
    expect(git(fx.repo, "rev-parse", "main")).toBe(head);
  });

  test("a missing roadmap CLI is named, not '(no output)'", () => {
    const fx = fixture();
    const env = { ...process.env, WOW_ROADMAP_CMD: join(fx.repo, "gone"), WOW_LANDING_LOCK: fx.lock, WOW_ISOLATE_CLI: ISOLATE };
    delete env.WOW_LANDING_LOCK_HELD;
    const r = spawnSync(process.execPath, [CLI, "land", "demo", "--item", "7", "--evidence", "E"], { cwd: fx.repo, encoding: "utf8", env });
    expect(r.status).toBe(1);
    expect(r.stderr).toContain("ENOENT");
  });

  test("usage errors exit 2", () => {
    const fx = fixture();
    expect(land(fx, "demo", "--evidence", "E").code).toBe(2);
    expect(land(fx, "demo", "--item", "7").code).toBe(2);
    expect(land(fx, "Bad!", "--item", "7", "--evidence", "E").code).toBe(2);
  });
});
