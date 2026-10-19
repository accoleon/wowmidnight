/**
 * Offline selftest for the isolate CLI (roadmap 380). Every fixture is a throwaway git repo in a temp
 * dir; cwd is the fixture, never the real repository. Run:
 *
 *     bun test ./tools/isolate/tests
 *
 * The acceptance is the safety rule: `remove` must never delete unintegrated committed work just
 * because the worktree is clean, and `--force` (dirty files) and `--discard-unintegrated <tip>`
 * (commits) are independent gates.
 */
import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";

const CLI = resolve(import.meta.dir, "..", "isolate.ts");

const dirs: string[] = [];
afterEach(() => {
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true });
});

function git(cwd: string, ...args: string[]): string {
  const r = spawnSync("git", args, { cwd, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")} failed: ${r.stderr || r.stdout}`);
  return (r.stdout ?? "").trim();
}

function gitOk(cwd: string, ...args: string[]): boolean {
  return spawnSync("git", args, { cwd, encoding: "utf8" }).status === 0;
}

function cli(cwd: string, ...args: string[]): { code: number; out: string; err: string } {
  const lock = join(mkdtempSync(join(tmpdir(), "isolate-lock-")), "landing.lock");
  dirs.push(dirname(lock));
  const env = { ...process.env, WOW_LANDING_LOCK: lock };
  delete env.WOW_LANDING_LOCK_HELD;
  const r = spawnSync(process.execPath, [CLI, ...args], { cwd, encoding: "utf8", env });
  return { code: r.status ?? -1, out: r.stdout ?? "", err: r.stderr ?? "" };
}

/** A git repo with one commit on `main`. `base` lets a test make the toplevel end in trinitycore. */
function fixture(base = "repo"): string {
  const parent = mkdtempSync(join(tmpdir(), "isolate-fixture-"));
  dirs.push(parent);
  const dir = join(parent, base);
  mkdirSync(dir);
  git(dir, "init", "-q", "-b", "main");
  git(dir, "config", "user.name", "Isolate Test");
  git(dir, "config", "user.email", "isolate@test.invalid");
  writeFileSync(join(dir, "README.md"), "# fixture\n");
  git(dir, "add", "README.md");
  git(dir, "commit", "-qm", "init");
  return dir;
}

/** Commit a new file inside a worktree. */
function commitFeature(wt: string, file = "feature.txt"): string {
  writeFileSync(join(wt, file), "feature\n");
  git(wt, "add", file);
  git(wt, "commit", "-qm", `add ${file}`);
  return git(wt, "rev-parse", "HEAD");
}

describe("isolate CLI", () => {
  test("--help exits 0", () => {
    const r = cli(fixture(), "--help");
    expect(r.code).toBe(0);
    expect(r.out).toContain("usage:");
  });

  test("bad slug is a usage error", () => {
    const r = cli(fixture(), "create", "Bad_Name");
    expect(r.code).toBe(2);
    expect(r.err).toContain("must match");
  });

  test("create makes .claude/worktrees/<name> on tooling/<name>", () => {
    const dir = fixture();
    const r = cli(dir, "create", "alpha");
    expect(r.code).toBe(0);
    expect(existsSync(join(dir, ".claude/worktrees/alpha"))).toBe(true);
    expect(git(dir, "rev-parse", "--abbrev-ref", "tooling/alpha")).toBe("tooling/alpha");
  });

  test("create --ref branches from the named revision", () => {
    const dir = fixture();
    const first = git(dir, "rev-parse", "HEAD");
    writeFileSync(join(dir, "README.md"), "# fixture\nsecond\n");
    git(dir, "commit", "-qam", "second");
    const r = cli(dir, "create", "alpha", "--ref", first);
    expect(r.code).toBe(0);
    expect(git(dir, "rev-parse", "tooling/alpha")).toBe(first);
  });

  test("list shows the created worktree", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const r = cli(dir, "list");
    expect(r.code).toBe(0);
    expect(r.out).toContain(".claude/worktrees/alpha");
    expect(r.out).toContain("tooling/alpha");
  });

  test("clean worktree with an unmerged commit: remove refused, worktree and branch intact", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    commitFeature(wt);
    const r = cli(dir, "remove", "alpha");
    expect(r.code).toBe(1);
    expect(r.err).toContain("not integrated");
    expect(r.err).toContain("isolate hold alpha");
    expect(existsSync(wt)).toBe(true);
    expect(gitOk(dir, "rev-parse", "--verify", "tooling/alpha")).toBe(true);
  });

  test("merged by fast-forward: removed", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    commitFeature(join(dir, ".claude/worktrees/alpha"));
    git(dir, "merge", "--ff-only", "tooling/alpha");
    const r = cli(dir, "remove", "alpha");
    expect(r.code).toBe(0);
    expect(existsSync(join(dir, ".claude/worktrees/alpha"))).toBe(false);
    expect(gitOk(dir, "rev-parse", "--verify", "tooling/alpha")).toBe(false);
  });

  test("merged with a merge commit: removed", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    commitFeature(join(dir, ".claude/worktrees/alpha"));
    git(dir, "merge", "--no-ff", "-m", "merge alpha", "tooling/alpha");
    const r = cli(dir, "remove", "alpha");
    expect(r.code).toBe(0);
    expect(gitOk(dir, "rev-parse", "--verify", "tooling/alpha")).toBe(false);
  });

  test("rebased/cherry-picked twin on main: removed", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    commitFeature(join(dir, ".claude/worktrees/alpha"));
    // Diverge main so the cherry-pick makes a *different* sha (the branch tip is not an ancestor).
    writeFileSync(join(dir, "README.md"), "# fixture\nmain advance\n");
    git(dir, "commit", "-qam", "main advance");
    git(dir, "cherry-pick", "tooling/alpha");
    expect(gitOk(dir, "merge-base", "--is-ancestor", "tooling/alpha", "main")).toBe(false);
    const r = cli(dir, "remove", "alpha");
    expect(r.code).toBe(0);
    expect(gitOk(dir, "rev-parse", "--verify", "tooling/alpha")).toBe(false);
  });

  test("dirty tree, no commits: refused without --force, removed with it", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    writeFileSync(join(wt, "scratch.txt"), "uncommitted\n");
    const refused = cli(dir, "remove", "alpha");
    expect(refused.code).toBe(1);
    expect(refused.err).toContain("uncommitted change");
    expect(refused.err).toContain("scratch.txt");
    const forced = cli(dir, "remove", "alpha", "--force");
    expect(forced.code).toBe(0);
    expect(forced.out).toContain("1 uncommitted change");
    expect(existsSync(wt)).toBe(false);
  });

  test("dirty + unintegrated needs BOTH flags", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    const tip = commitFeature(wt);
    writeFileSync(join(wt, "scratch.txt"), "uncommitted\n");

    expect(cli(dir, "remove", "alpha", "--force").code).toBe(1); // commits still gate
    expect(cli(dir, "remove", "alpha", "--discard-unintegrated", tip).code).toBe(1); // dirty still gates

    const both = cli(dir, "remove", "alpha", "--force", "--discard-unintegrated", tip);
    expect(both.code).toBe(0);
    expect(both.out).toContain("1 uncommitted change");
    expect(both.out).toContain("1 commit");
    expect(existsSync(wt)).toBe(false);
    expect(gitOk(dir, "rev-parse", "--verify", "tooling/alpha")).toBe(false);
  });

  test("wrong/stale sha refused; correct tip removed", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    const stale = commitFeature(wt);
    commitFeature(wt, "second.txt"); // branch tip moves past `stale`

    const staleRun = cli(dir, "remove", "alpha", "--discard-unintegrated", stale);
    expect(staleRun.code).toBe(1);
    expect(staleRun.err).toContain("moved");

    const random = cli(dir, "remove", "alpha", "--discard-unintegrated", "deadbeef");
    expect(random.code).toBe(1);

    const tip = git(dir, "rev-parse", "tooling/alpha");
    const ok = cli(dir, "remove", "alpha", "--discard-unintegrated", tip);
    expect(ok.code).toBe(0);
    expect(ok.out).toContain("2 commit");
  });

  test("a short (<7) non-equal sha is not accepted as a tip", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    const tip = commitFeature(wt);
    const r = cli(dir, "remove", "alpha", "--discard-unintegrated", tip.slice(0, 6));
    expect(r.code).toBe(1);
    expect(r.err).toContain("moved");
  });

  test("hold keeps the commits under hold/<name>", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    const tip = commitFeature(wt);
    const r = cli(dir, "hold", "alpha");
    expect(r.code).toBe(0);
    expect(existsSync(wt)).toBe(false);
    expect(gitOk(dir, "rev-parse", "--verify", "tooling/alpha")).toBe(false);
    expect(git(dir, "rev-parse", "hold/alpha")).toBe(tip);
  });

  test("hold refuses a dirty worktree and an existing hold branch", () => {
    const dir = fixture();
    cli(dir, "create", "alpha");
    const wt = join(dir, ".claude/worktrees/alpha");
    writeFileSync(join(wt, "scratch.txt"), "x\n");
    expect(cli(dir, "hold", "alpha").code).toBe(1);

    // clean it, then make the hold branch collide
    rmSync(join(wt, "scratch.txt"));
    git(dir, "branch", "hold/alpha", "main");
    const r = cli(dir, "hold", "alpha");
    expect(r.code).toBe(1);
    expect(r.err).toContain("already exists");
  });

  test("remove/hold find a legacy .omp/worktrees worktree", () => {
    const dir = fixture();
    const path = join(dir, ".omp/worktrees/legacy");
    git(dir, "worktree", "add", "-b", "isolate/legacy", path, "HEAD");
    expect(cli(dir, "list").out).toContain(".omp/worktrees/legacy");
    const r = cli(dir, "remove", "legacy");
    expect(r.code).toBe(0);
    expect(existsSync(path)).toBe(false);
  });

  test("remove of a missing worktree is an error", () => {
    const r = cli(fixture(), "remove", "nope");
    expect(r.code).toBe(1);
    expect(r.err).toContain("no worktree");
  });

  test("refuses to run inside a toplevel ending in /trinitycore", () => {
    const r = cli(fixture("trinitycore"), "list");
    expect(r.code).toBe(1);
    expect(r.err).toContain("framework clone");
  });

  test("remove takes the landing lock: --no-wait exits 3 while it is held, a plain call waits", async () => {
    const dir = fixture();
    git(dir, "worktree", "add", "-b", "tooling/lk", join(dir, ".claude/worktrees/lk"), "HEAD");
    const lock = join(mkdtempSync(join(tmpdir(), "isolate-lock-")), "landing.lock");
    dirs.push(dirname(lock));
    const env = { ...process.env, WOW_LANDING_LOCK: lock } as Record<string, string>;
    delete env.WOW_LANDING_LOCK_HELD;
    const helper = resolve(import.meta.dir, "..", "..", "lib", "landing_lock.py");
    const holder = Bun.spawn(["python3", helper, "exec", "--what", "test holder", "--", "sleep", "2"], { env });
    await Bun.sleep(500);
    const busy = spawnSync(process.execPath, [CLI, "remove", "lk", "--no-wait"], { cwd: dir, encoding: "utf8", env });
    expect(busy.status).toBe(3);
    expect(busy.stderr).toContain("test holder");
    const t0 = Date.now();
    const waited = spawnSync(process.execPath, [CLI, "remove", "lk"], { cwd: dir, encoding: "utf8", env });
    expect(waited.status).toBe(0);
    expect(waited.stdout).toContain("waiting for the landing lock (held by pid");
    expect(Date.now() - t0).toBeGreaterThan(900);
    await holder.exited;
  });
});
