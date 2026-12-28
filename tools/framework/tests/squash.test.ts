/**
 * Selftest for `framework squash` on a scratch root: a throwaway `trinitycore/` clone with the target branch
 * checked out in a worktree.
 *
 *     bun test ./tools/framework/tests/squash.test.ts
 */
import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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
  stacks(root, []);
  return { root, clone, tree, tip: git(clone, "rev-parse", "slice/run") };
}
/** A `./stack.sh` that lists `rows` ([slice, branch, state, hold]), logs every call, and on `rm` removes the
 *  `<root>/<slice>` worktree; `rm` fails while `<root>/rm-fails` exists. */
function stacks(root: string, rows: [string, string, string, string][]) {
  const table = ["SLICE BRANCH STATE BOTS AGE CLIENT HOLD", ...rows.map(([n, b, s, h]) => `${n} ${b} ${s} - 1h - ${h}`)].join("\n");
  writeFileSync(join(root, "stack.sh"), `#!/usr/bin/env bash
echo "$*" >> "${root}/stack.log"
case "$1" in
  list) cat <<'LIST'
${table}
LIST
  ;;
  rm) [ ! -e "${root}/rm-fails" ] || { echo "error: teardown survived" >&2; exit 1; }
      git -C "${root}/trinitycore" worktree remove "${root}/$2" ;;
esac
`, { mode: 0o755 });
}
/** `slice/run` checked out in a stack's worktree, the stack `state`. */
function stacked(state: string, hold = "-") {
  const f = fixture();
  const src = join(f.root, "run");
  git(f.clone, "worktree", "add", "-q", src, "slice/run");
  stacks(f.root, [["run", "slice/run", state, hold]]);
  return { ...f, src };
}
const stackCalls = (root: string) => readFileSync(join(root, "stack.log"), "utf8").trim().split("\n");
const opts = { slice: "run", into: "landing", message: "Both changes (item 1)", renames: [] as [string, string][] };

describe("framework squash", () => {
  test("one commit with the trailer; the source branch is deleted and its tip printed", () => {
    const f = fixture();
    const r = squash({ ...opts, renames: [["b", "b2"]] }, f.root);
    expect(r.line).toContain(`slice/run deleted (was ${f.tip.slice(0, 12)})`);
    expect(r.code).toBe(0);
    expect(git(f.tree, "rev-list", "--count", "bots..HEAD")).toBe("2");
    expect(git(f.tree, "log", "-1", "--format=%(trailers:key=Squashed-Slice,valueonly)")).toBe(`slice/run ${f.tip}`);
    expect([existsSync(join(f.tree, "b")), existsSync(join(f.tree, "b2")), existsSync(join(f.tree, "c"))]).toEqual([false, true, true]);
    expect(git(f.tree, "status", "--porcelain")).toBe("");
    expect(git(f.clone, "branch", "--list", "slice/run")).toBe("");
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

  test("the source's held, stopped stack is released and reaped, then the branch is deleted", () => {
    const f = stacked("exited", "held");
    const r = squash(opts, f.root);
    expect(r.code).toBe(0);
    expect(r.line).toContain("stack run reaped");
    expect(stackCalls(f.root)).toEqual(["list", "release run", "rm run --keep-branch"]);
    expect(existsSync(f.src)).toBe(false);
    expect(git(f.clone, "branch", "--list", "slice/run")).toBe("");
  });

  test("a source that moved after its tip was read is not deleted", () => {
    const f = fixture();
    // The commit hook of the target moves the source between the squash's read of its tip and the delete.
    writeFileSync(join(f.clone, ".git", "hooks", "post-commit"), "#!/bin/sh\ngit update-ref refs/heads/slice/run bots\n", { mode: 0o755 });
    const r = squash(opts, f.root);
    expect(r.code).toBe(0);
    expect(r.line).toContain("slice/run was not deleted");
    expect(git(f.clone, "rev-parse", "slice/run")).toBe(git(f.clone, "rev-parse", "bots"));
  });

  test("a failed reap keeps the commit and the branch and says so", () => {
    const f = stacked("exited");
    writeFileSync(join(f.root, "rm-fails"), "");
    const before = git(f.tree, "rev-parse", "HEAD");
    const r = squash(opts, f.root);
    expect(r.code).toBe(0);
    expect(r.line).toContain("could not be reaped (error: teardown survived)");
    expect(git(f.tree, "rev-parse", "HEAD")).not.toBe(before);
    expect(git(f.clone, "rev-parse", "slice/run")).toBe(f.tip);
  });

  test("a source with uncommitted or untracked files, or a running stack, changes nothing", () => {
    const f = stacked("exited");
    const before = git(f.tree, "rev-parse", "HEAD");
    writeFileSync(join(f.src, "b"), "edited\n");
    writeFileSync(join(f.src, "new-file"), "x");
    const dirty = squash(opts, f.root);
    expect(dirty.code).toBe(1);
    expect(dirty.line).toContain("nothing changed: b, new-file");
    git(f.src, "checkout", "-q", "--", "b");
    rmSync(join(f.src, "new-file"));
    stacks(f.root, [["run", "slice/run", "running", "-"]]);
    const running = squash(opts, f.root);
    expect(running.code).toBe(1);
    expect(running.line).toContain("stack run is running");
    expect(git(f.tree, "rev-parse", "HEAD")).toBe(before);
    expect(stackCalls(f.root)).not.toContain("rm run --keep-branch");
  });

  test("usage", () => {
    expect(parseSquashArgs(["slice/run", "--into", "slice/landing", "--message", "m", "--rename", "a=b"])).toEqual({
      slice: "run", into: "landing", message: "m", renames: [["a", "b"]],
    });
    for (const bad of [["run"], ["run", "--into", "run", "--message", "m"], ["run", "--into", "x"], ["run", "--into", "x", "--message", "m", "--rename", "a"]])
      expect(typeof parseSquashArgs(bad)).toBe("string");
  });
});
