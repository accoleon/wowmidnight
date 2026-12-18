/**
 * Selftest for `framework hold` on a scratch root: a throwaway `trinitycore/` clone, a stub `stack.sh`
 * that logs its argv, and a stub roadmap CLI (WOW_ROADMAP_CMD).
 *
 *     bun test ./tools/framework/tests/hold.test.ts
 */
import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { hold, parseHoldArgs } from "../lib/hold.ts";

const dirs: string[] = [];
afterEach(() => {
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true });
  delete process.env.WOW_ROADMAP_CMD;
});

function git(cwd: string, ...args: string[]): string {
  const r = spawnSync("git", args, { cwd, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")}: ${r.stderr}`);
  return (r.stdout ?? "").trim();
}

function fixture(stackRow = "") {
  const root = mkdtempSync(join(tmpdir(), "hold-fixture-"));
  dirs.push(root);
  const clone = join(root, "trinitycore");
  mkdirSync(clone);
  git(clone, "init", "-q", "-b", "bots");
  git(clone, "config", "user.name", "T");
  git(clone, "config", "user.email", "t@t.invalid");
  writeFileSync(join(clone, "a"), "a\n");
  git(clone, "add", "a");
  git(clone, "commit", "-qm", "base");
  git(clone, "branch", "slice/foo");
  const log = join(root, "calls.log");
  writeFileSync(
    join(root, "stack.sh"),
    `#!/usr/bin/env bash\necho "stack $*" >> ${log}\nif [ "$1" = list ]; then printf 'SLICE BRANCH STATE\\n${stackRow}\\n'; fi\n`,
  );
  chmodSync(join(root, "stack.sh"), 0o755);
  const rm = join(root, "roadmap-double");
  writeFileSync(rm, `#!/usr/bin/env bash\necho "roadmap $*" >> ${log}\n`);
  chmodSync(rm, 0o755);
  process.env.WOW_ROADMAP_CMD = rm;
  const calls = () => (existsSync(log) ? readFileSync(log, "utf8") : "");
  return { root, clone, calls };
}

describe("framework hold", () => {
  test("renames, leaves no slice copy, records the branch on the item", () => {
    const f = fixture();
    const r = hold({ slice: "foo", item: "123", reason: "superseded" }, f.root);
    expect(r.code).toBe(0);
    expect(git(f.clone, "branch", "--list", "slice/foo")).toBe("");
    expect(git(f.clone, "branch", "--list", "hold/i123-foo")).toContain("hold/i123-foo");
    expect(f.calls()).toContain("roadmap record 123 --note held branch: hold/i123-foo - superseded");
    expect(f.calls()).not.toContain("stack rm");
  });

  test("a name that does not resolve to the item gets the i<N>- prefix; one that does is unchanged", () => {
    const f = fixture();
    const r = hold({ slice: "foo", item: "1850" }, f.root);
    expect(r.code).toBe(0);
    expect(git(f.clone, "branch", "--list", "hold/i1850-foo")).toContain("hold/i1850-foo");
    expect(git(f.clone, "branch", "--list", "hold/foo")).toBe("");
    git(f.clone, "branch", "slice/i1850x");
    expect(hold({ slice: "i1850x", item: "1850" }, f.root).code).toBe(0);
    expect(git(f.clone, "branch", "--list", "hold/i1850x")).toContain("hold/i1850x");
    git(f.clone, "branch", "slice/bar");
    git(f.clone, "branch", "hold/i77x-bar", "slice/bar");
    expect(hold({ slice: "bar", item: "1850" }, f.root).code).toBe(0);
  });

  test("the duplicate checks apply to the prefixed name", () => {
    const f = fixture();
    git(f.clone, "branch", "hold/i1850-foo", "slice/foo");
    const r = hold({ slice: "foo", item: "1850" }, f.root);
    expect(r.line).toContain("slice copy deleted");
    git(f.clone, "branch", "slice/baz");
    git(f.clone, "commit", "-q", "--allow-empty", "-m", "other");
    git(f.clone, "branch", "hold/i1850-baz");
    expect(hold({ slice: "baz", item: "1850" }, f.root).code).toBe(1);
  });

  test("reaps a registered stack with --keep-branch", () => {
    const f = fixture("foo slice/foo exited");
    expect(hold({ slice: "foo", item: "123" }, f.root).code).toBe(0);
    expect(f.calls()).toContain("stack rm foo --keep-branch");
  });

  test("an existing hold/<name> at the same sha: the slice copy is deleted", () => {
    const f = fixture();
    git(f.clone, "branch", "hold/i123-foo", "slice/foo");
    const r = hold({ slice: "foo", item: "123" }, f.root);
    expect(r.code).toBe(0);
    expect(r.line).toContain("slice copy deleted");
    expect(git(f.clone, "branch", "--list", "slice/foo")).toBe("");
    expect(git(f.clone, "branch", "--list", "hold/i123-foo")).toContain("hold/i123-foo");
  });

  test("an existing hold/<name> at a different sha refuses and changes nothing", () => {
    const f = fixture();
    git(f.clone, "commit", "-q", "--allow-empty", "-m", "other");
    git(f.clone, "branch", "hold/i123-foo");
    const r = hold({ slice: "foo", item: "123" }, f.root);
    expect(r.code).toBe(1);
    expect(git(f.clone, "branch", "--list", "slice/foo")).toContain("slice/foo");
    expect(f.calls()).toBe("");
  });

  test("a branch checked out in a worktree refuses", () => {
    const f = fixture();
    git(f.clone, "worktree", "add", "-q", join(f.root, "wt"), "slice/foo");
    const r = hold({ slice: "foo", item: "123" }, f.root);
    expect(r.code).toBe(1);
    expect(r.line).toContain("checked out in a worktree");
    expect(git(f.clone, "branch", "--list", "slice/foo")).toContain("slice/foo");
  });

  test("a missing branch refuses; argument parsing needs --item", () => {
    const f = fixture();
    expect(hold({ slice: "nope", item: "1" }, f.root).code).toBe(1);
    expect(typeof parseHoldArgs(["foo"])).toBe("string");
    expect(parseHoldArgs(["slice/foo", "--item", "7", "--reason", "x"])).toEqual({ slice: "foo", item: "7", reason: "x" });
  });
});
