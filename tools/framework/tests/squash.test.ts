/**
 * Selftest for `framework squash` on a scratch root: a throwaway `trinitycore/` clone with the target branch
 * checked out in a worktree.
 *
 *     bun test ./tools/framework/tests/squash.test.ts
 */
import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { parseSquashArgs, squash } from "../lib/squash.ts";

const dirs: string[] = [];
afterEach(() => {
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true });
});

function git(cwd: string, ...args: string[]): string {
  const r = spawnSync("git", args, { cwd, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")}: ${r.stderr}`);
  return (r.stdout ?? "").trim();
}
const put = (cwd: string, file: string, text: string, msg: string) => {
  writeFileSync(join(cwd, file), text);
  git(cwd, "add", "-A");
  git(cwd, "commit", "-qm", msg);
};

/** `slice/run` carries two commits; `slice/landing` is checked out in `tree` one commit ahead of `bots`. */
function fixture() {
  const root = mkdtempSync(join(tmpdir(), "squash-fixture-"));
  dirs.push(root);
  const clone = join(root, "trinitycore");
  mkdirSync(clone);
  git(clone, "init", "-q", "-b", "bots");
  git(clone, "config", "user.name", "T");
  git(clone, "config", "user.email", "t@t.invalid");
  put(clone, "a", "a\n", "base");
  git(clone, "checkout", "-qb", "slice/run");
  put(clone, "b", "b\n", "one");
  put(clone, "c", "c\n", "two");
  git(clone, "checkout", "-q", "bots");
  const tree = join(root, "tree");
  git(clone, "worktree", "add", "-q", "-b", "slice/landing", tree);
  put(tree, "d", "d\n", "landing work");
  return { root, clone, tree, tip: git(clone, "rev-parse", "slice/run") };
}
const opts = { slice: "run", into: "landing", message: "Both changes (item 1)", renames: [] as [string, string][] };

describe("framework squash", () => {
  test("one commit with the trailer; the source branch becomes an archive ref at the same sha", () => {
    const f = fixture();
    const r = squash({ ...opts, renames: [["b", "b2"]] }, f.root);
    expect(r.line).toContain("refs/archive/");
    expect(r.code).toBe(0);
    expect(git(f.tree, "rev-list", "--count", "bots..HEAD")).toBe("2");
    expect(git(f.tree, "log", "-1", "--format=%(trailers:key=Squashed-Slice,valueonly)")).toBe(`slice/run ${f.tip}`);
    expect([existsSync(join(f.tree, "b")), existsSync(join(f.tree, "b2")), existsSync(join(f.tree, "c"))]).toEqual([false, true, true]);
    expect(git(f.tree, "status", "--porcelain")).toBe("");
    expect(git(f.clone, "branch", "--list", "slice/run")).toBe("");
    expect(git(f.clone, "for-each-ref", "--format=%(objectname)", "refs/archive/")).toBe(f.tip);
  });

  test("a source checked out in a worktree keeps its branch", () => {
    const f = fixture();
    git(f.clone, "worktree", "add", "-q", join(f.root, "run"), "slice/run");
    const r = squash(opts, f.root);
    expect(r.code).toBe(0);
    expect(r.line).toContain("still checked out");
    expect(git(f.clone, "rev-parse", "slice/run")).toBe(f.tip);
  });

  test("a conflict, a dirty target and a failed rename change nothing", () => {
    const f = fixture();
    const before = git(f.tree, "rev-parse", "HEAD");
    expect(squash({ ...opts, renames: [["absent", "x"]] }, f.root).code).toBe(1);
    expect(git(f.tree, "status", "--porcelain")).toBe("");
    put(f.tree, "b", "other\n", "conflicting");
    const at = git(f.tree, "rev-parse", "HEAD");
    const r = squash(opts, f.root);
    expect(r.code).toBe(1);
    expect(r.line).toContain("conflicts, nothing changed: b");
    writeFileSync(join(f.tree, "dirty"), "x");
    expect(squash(opts, f.root).line).toContain("not clean");
    expect(git(f.tree, "rev-parse", "HEAD")).toBe(at);
    expect(at).not.toBe(before);
    expect(git(f.clone, "rev-parse", "slice/run")).toBe(f.tip);
  });

  test("usage", () => {
    expect(parseSquashArgs(["slice/run", "--into", "slice/landing", "--message", "m", "--rename", "a=b"])).toEqual({
      slice: "run", into: "landing", message: "m", renames: [["a", "b"]],
    });
    for (const bad of [["run"], ["run", "--into", "run", "--message", "m"], ["run", "--into", "x"], ["run", "--into", "x", "--message", "m", "--rename", "a"]])
      expect(typeof parseSquashArgs(bad)).toBe("string");
  });
});
