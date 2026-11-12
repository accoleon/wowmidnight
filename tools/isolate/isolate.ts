#!/usr/bin/env bun
/**
 * isolate - a cheap isolated checkout of THIS (tooling) repository, for a worker that must not edit
 * the shared working copy. The plain-CLI form of the retired `.omp/tools/wow_isolate.ts` tool (that
 * file is kept untouched for reference; this CLI carries no omp import).
 *
 * A `git worktree` of the same revision is ~30 ms / 13 MB / ~355 tracked files (measured 2026-10-01):
 * it carries the commit tree and no ignored byte, unlike omp's copy backend, which walks the ~165 GB
 * of ignored runtime trees (`client/`, `data/`, `mysql/`, `tdb/`, `logs/`, `stacks/`). The repo's
 * post-checkout hook then adds `data/` (a link) and `trinitycore/` + `client/` (reflink copies, item 723).
 *
 * Worktrees made by this tool live at `.claude/worktrees/<name>` on branch `work/<name>` (a worktree made
 * before the rename is on `tooling/<name>`, still listed, removed, held and landed). The
 * legacy `.omp/worktrees/<name>` / `isolate/<name>` layout is still listed, removed and held.
 *
 * `remove` never deletes unintegrated committed work: the branch must be an ancestor of LOCAL `main`
 * or patch-equivalent to it (`git cherry`), and discarding it needs `--discard-unintegrated <tip>`
 * naming the branch tip. `--force` is ONLY for dirty files; neither flag implies the other. Use
 * `hold <name>` to reap a worktree while keeping its commits as `hold/<name>`.
 *
 * It is deliberately unable to touch the live surface: the runtime trees, the stacks, `configs/*.conf`,
 * `docker-compose.yml` and the databases are outside the worktree by construction, and the only git
 * writes it makes are the worktree registration and the branch it created/renamed.
 *
 *   isolate create <name> [--ref REV]   a worktree at .claude/worktrees/<name> on work/<name>
 *   isolate list                        every worktree of this repository, ours marked
 *   isolate remove <name> [--force] [--discard-unintegrated <tip-sha>] [--no-wait]   (takes the landing lock, item 720)
 *   isolate hold <name>                 drop the worktree, keep the commits as hold/<name>
 *
 * `trinitycore/` is a different repository (the framework clone, whose `slice/*` branches are
 * `stack.sh`'s business) - the tool refuses to run against it rather than confuse the two.
 *
 * Exit: 0 ok; 1 refused/error; 2 usage.
 */
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";

export const SLUG = /^[a-z0-9][a-z0-9._-]*$/;
export const DIR = ".claude/worktrees";
export const LEGACY_DIR = ".omp/worktrees";
export const PREFIX = "work/";
export const LEGACY_PREFIX = "isolate/";
/** Every branch prefix an isolate worktree may be on: the current one first. */
export const OWNED_PREFIXES = [PREFIX, "tooling/", LEGACY_PREFIX];
export const HOLD_PREFIX = "hold/";
export const MAIN = "main";
/** Both layouts this tool owns, newest first. */
export const DIRS = [DIR, LEGACY_DIR];

export type GitResult = { code: number; out: string; err: string };
export type Worktree = { path: string; branch: string; head: string; dir: string | null };

/** Run git and capture it; `out`/`err` are trimmed. Never throws: a missing git is code 1. */
export function git(args: string[], cwd: string): GitResult {
  const r = spawnSync("git", args, { cwd, encoding: "utf8" });
  return { code: r.status ?? 1, out: (r.stdout ?? "").trimEnd(), err: (r.stderr ?? "").trim() };
}

/** Which of our two layouts a worktree path belongs to, or null when it is not ours. */
export function ownDir(path: string, root: string): string | null {
  for (const d of DIRS) if (path === `${root}/${d}` || path.startsWith(`${root}/${d}/`)) return d;
  return null;
}

export function parseWorktrees(listing: string, root: string): Worktree[] {
  const out: Worktree[] = [];
  for (const block of listing.split("\n\n")) {
    const lines = block.split("\n").filter(Boolean);
    const path = lines.find((l) => l.startsWith("worktree "))?.slice("worktree ".length);
    if (path === undefined) continue;
    const head = lines.find((l) => l.startsWith("HEAD "))?.slice("HEAD ".length) ?? "?";
    const branch =
      lines.find((l) => l.startsWith("branch refs/heads/"))?.slice("branch refs/heads/".length) ?? "(detached)";
    out.push({ path, branch, head, dir: ownDir(path, root) });
  }
  return out;
}

/** The worktree named `name` in either layout, or undefined. */
export function findWorktree(wts: Worktree[], root: string, name: string): Worktree | undefined {
  return wts.find((w) => w.path === `${root}/${DIR}/${name}` || w.path === `${root}/${LEGACY_DIR}/${name}`);
}

/**
 * The commits on `branch` that are not on `main`, filtered the way `git cherry` does: a commit whose
 * patch already sits on main is reported `-` by cherry and is NOT unintegrated. `git rev-list
 * main..branch` alone would wrongly include those patch-equivalent commits.
 */
export function unintegratedCommits(branch: string, cwd: string): { sha: string; subject: string }[] {
  const cherry = git(["cherry", MAIN, branch], cwd);
  if (cherry.code !== 0) return [];
  const out: { sha: string; subject: string }[] = [];
  for (const line of cherry.out.split("\n").filter(Boolean)) {
    if (!line.startsWith("+")) continue;
    const sha = line.slice(1).trim();
    out.push({ sha, subject: git(["show", "-s", "--format=%s", sha], cwd).out });
  }
  return out;
}

/** True when `branch` is an ancestor of main OR every commit is patch-equivalent to one on main. */
export function isIntegrated(branch: string, cwd: string): boolean {
  if (git(["merge-base", "--is-ancestor", branch, MAIN], cwd).code === 0) return true;
  return unintegratedCommits(branch, cwd).length === 0;
}

/** Full tip, or a >=7-char unambiguous prefix of it. A shorter non-equal sha does not match. */
export function tipMatches(tip: string, sha: string): boolean {
  if (!sha) return false;
  if (sha === tip) return true;
  return sha.length >= 7 && tip.startsWith(sha);
}

function usageText(): string {
  return [
    "usage:",
    `  isolate create <name> [--ref REV]   worktree at ${DIR}/<name> on branch ${PREFIX}<name>`,
    "  isolate list                        every worktree of this repository",
    `  isolate remove <name> [--force] [--discard-unintegrated <tip-sha>] [--no-wait]`,
    `                                      refuse unless merged to ${MAIN} or explicitly discarded`,
    `  isolate hold <name>                 drop the worktree, keep the commits as ${HOLD_PREFIX}<name>`,
    "",
    `  <name> must match ${String(SLUG)}; --force discards dirty files only,`,
    "  --discard-unintegrated <tip-sha> discards the named branch tip only.",
    "",
    "Run from this repository; refuses inside a toplevel ending in /trinitycore.",
  ].join("\n");
}

type Io = { out: (s: string) => void; err: (s: string) => void };

function defaults(): Io {
  return { out: (s) => console.log(s), err: (s) => console.error(s) };
}

function badName(name: string, io: Io): number {
  io.err(`isolate: name must match ${String(SLUG)} (got '${name}')`);
  io.err(usageText());
  return 2;
}

function repoRoot(cwd: string, io: Io): string | undefined {
  const top = git(["rev-parse", "--show-toplevel"], cwd);
  if (top.code !== 0) {
    io.err(`isolate: not inside a git repository (${top.err || cwd})`);
    return undefined;
  }
  if (top.out === "trinitycore" || top.out.endsWith("/trinitycore")) {
    io.err(
      "isolate: this is the framework clone (`trinitycore/`), not the tooling repository.\n" +
        "Its `slice/*` trees belong to `./stack.sh new <name>`; this tool isolates the tooling repo.",
    );
    return undefined;
  }
  // A linked worktree's toplevel is its own directory; the repository root is the common .git's parent.
  const common = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd);
  return common.code === 0 ? dirname(common.out) : top.out;
}

function listCommand(root: string, io: Io): number {
  const wts = parseWorktrees(git(["worktree", "list", "--porcelain"], root).out, root);
  io.out(`${wts.length} worktree(s) of ${root}`);
  for (const w of wts) {
    io.out(`  ${w.dir ? "ours  " : "      "}${w.path.replace(`${root}/`, "")}  ${w.branch}  ${w.head.slice(0, 12)}`);
  }
  if (!wts.some((w) => w.dir)) io.out(`\nno isolated worktree - \`isolate create <name>\` makes one`);
  return 0;
}

function createCommand(root: string, name: string, ref: string | undefined, io: Io): number {
  if (!SLUG.test(name)) return badName(name, io);
  const rev = git(["rev-parse", "--verify", `${ref || "HEAD"}^{commit}`], root);
  if (rev.code !== 0) {
    io.err(`isolate create: '${ref || "HEAD"}' is not a commit (${rev.err || rev.code})`);
    return 1;
  }
  // A hand-deleted worktree leaves its registration behind and would fail the add.
  git(["worktree", "prune"], root);

  const path = `${root}/${DIR}/${name}`;
  const branch = `${PREFIX}${name}`;
  const added = git(["worktree", "add", "-b", branch, path, ref || "HEAD"], root);
  if (added.code !== 0) {
    io.err(`isolate create: \`git worktree add -b ${branch} ${path} ${ref || "HEAD"}\` failed:\n${added.err || added.code}`);
    return 1;
  }
  io.out(
    [
      "isolated worktree ready",
      `  path   ${path}`,
      `  branch ${branch} @ ${rev.out.slice(0, 12)}`,
      "",
      "Work there with that path as cwd. The post-checkout hook links data/ and reflink-copies trinitycore/",
      "and client/ (private CoW copies, ~0 B on btrfs), so ./check.sh runs in full; mysql/, tdb/,",
      "logs/ and stacks/ (live state) are absent by design.",
      `Reap it when the work is in: \`isolate remove ${name}\`.`,
    ].join("\n"),
  );
  return 0;
}

function dirtyPaths(path: string): string[] {
  return git(["status", "--porcelain"], path).out.split("\n").filter(Boolean);
}

function removeCommand(
  root: string,
  name: string,
  force: boolean,
  discardSha: string | undefined,
  io: Io,
): number {
  if (!SLUG.test(name)) return badName(name, io);
  const wts = parseWorktrees(git(["worktree", "list", "--porcelain"], root).out, root);
  const target = findWorktree(wts, root, name);
  if (target === undefined) {
    io.err(`isolate remove: no worktree ${DIR}/${name} or ${LEGACY_DIR}/${name} (\`isolate list\` shows them)`);
    return 1;
  }

  // Gate 1: dirty files. --force is the ONLY thing that clears it.
  const dirty = dirtyPaths(target.path);
  if (dirty.length && !force) {
    io.err(
      `isolate remove: ${target.path.replace(`${root}/`, "")} has ${dirty.length} uncommitted change(s) - ` +
        `commit them (they are the only copy) or pass --force:\n` +
        dirty.slice(0, 20).join("\n"),
    );
    return 1;
  }

  // Gate 2: unintegrated commits. --discard-unintegrated <tip> is the ONLY thing that clears it.
  let discardedCommits = 0;
  if (target.branch === "(detached)" || git(["cherry", MAIN, target.branch], root).code !== 0) {
    io.err(
      `isolate remove: cannot verify integration of ${target.branch} against ${MAIN} (detached HEAD or no ${MAIN}) - ` +
        "refusing; branch the work (`git -C <path> switch -c <name>`) or use `isolate hold`.",
    );
    return 1;
  }
  const un = unintegratedCommits(target.branch, root);
  if (un.length > 0) {
    if (discardSha === undefined) {
      io.err(
        `isolate remove: branch ${target.branch} has ${un.length} commit(s) not integrated into ${MAIN}:\n` +
          un.slice(0, 20).map((c) => `  ${c.sha.slice(0, 7)} ${c.subject}`).join("\n") +
          `\n  keep the work: \`isolate hold ${name}\`; or discard it explicitly:` +
          ` \`isolate remove ${name} --discard-unintegrated ${target.head.slice(0, 7)}\``,
      );
      return 1;
    }
    const tip = git(["rev-parse", target.branch], root).out;
    if (!tipMatches(tip, discardSha)) {
      io.err(
        `isolate remove: branch ${target.branch} moved - its tip is ${tip.slice(0, 7)}, not '${discardSha}'.\n` +
          "Re-run with the current tip if you still mean to discard it.",
      );
      return 1;
    }
    discardedCommits = un.length;
  }

  // Every gate passed; only now do the destructive git writes.
  const args = ["worktree", "remove"];
  if (force) args.push("--force");
  args.push(target.path);
  const removed = git(args, root);
  if (removed.code !== 0) {
    io.err(`isolate remove: ${removed.err || removed.code}`);
    return 1;
  }
  const branchGone = git(["branch", "-D", target.branch], root);
  const gone = branchGone.code === 0 ? "deleted" : `not deleted (${branchGone.err || branchGone.code})`;
  const discarded = [
    dirty.length ? `${dirty.length} uncommitted change(s)` : "",
    discardedCommits ? `${discardedCommits} commit(s)` : "",
  ].filter(Boolean);
  io.out(
    `removed ${target.path.replace(`${root}/`, "")}` +
      (discarded.length ? ` (${discarded.join(" and ")} discarded)` : "") +
      `\nbranch ${target.branch}: ${gone}`,
  );
  return 0;
}

function holdCommand(root: string, name: string, io: Io): number {
  if (!SLUG.test(name)) return badName(name, io);
  const wts = parseWorktrees(git(["worktree", "list", "--porcelain"], root).out, root);
  const target = findWorktree(wts, root, name);
  if (target === undefined) {
    io.err(`isolate hold: no worktree ${DIR}/${name} or ${LEGACY_DIR}/${name} (\`isolate list\` shows them)`);
    return 1;
  }
  const dirty = dirtyPaths(target.path);
  if (dirty.length) {
    io.err(
      `isolate hold: ${target.path.replace(`${root}/`, "")} has ${dirty.length} uncommitted change(s) - ` +
        `commit or discard them first (hold keeps commits, not files):\n` +
        dirty.slice(0, 20).join("\n"),
    );
    return 1;
  }
  const holdBranch = `${HOLD_PREFIX}${name}`;
  if (git(["show-ref", "--verify", "--quiet", `refs/heads/${holdBranch}`], root).code === 0) {
    io.err(`isolate hold: branch ${holdBranch} already exists - rename or remove it first`);
    return 1;
  }
  const removed = git(["worktree", "remove", target.path], root);
  if (removed.code !== 0) {
    io.err(`isolate hold: ${removed.err || removed.code}`);
    return 1;
  }
  const renamed = git(["branch", "-m", target.branch, holdBranch], root);
  if (renamed.code !== 0) {
    io.err(`isolate hold: worktree removed but \`git branch -m ${target.branch} ${holdBranch}\` failed: ${renamed.err || renamed.code}`);
    return 1;
  }
  io.out(`held ${target.path.replace(`${root}/`, "")} as branch ${holdBranch} (commits kept)`);
  return 0;
}

/** Parse and run one invocation. Returns the process exit code. */
export function run(argv: string[], cwd: string, io: Io = defaults()): number {
  const [cmd, ...rest] = argv;
  if (cmd === "-h" || cmd === "--help") {
    io.out(usageText());
    return 0;
  }
  if (!cmd) {
    io.err(usageText());
    return 2;
  }

  const root = repoRoot(cwd, io);
  if (root === undefined) return 1;

  if (cmd === "list") {
    if (rest.length) {
      io.err(`isolate list: unexpected argument '${rest[0]}'`);
      io.err(usageText());
      return 2;
    }
    return listCommand(root, io);
  }

  if (cmd === "create") {
    const name = rest[0] ?? "";
    let ref: string | undefined;
    for (let i = 1; i < rest.length; i++) {
      if (rest[i] === "--ref") {
        ref = rest[++i];
        if (ref === undefined) {
          io.err("isolate create: --ref needs a revision");
          io.err(usageText());
          return 2;
        }
      } else {
        io.err(`isolate create: unexpected argument '${rest[i]}'`);
        io.err(usageText());
        return 2;
      }
    }
    if (!name) {
      io.err("isolate create: missing <name>");
      io.err(usageText());
      return 2;
    }
    return createCommand(root, name, ref, io);
  }

  if (cmd === "remove") {
    const name = rest[0] ?? "";
    let force = false;
    let noWait = false;
    let discard: string | undefined;
    for (let i = 1; i < rest.length; i++) {
      if (rest[i] === "--force") force = true;
      else if (rest[i] === "--no-wait") noWait = true;
      else if (rest[i] === "--discard-unintegrated") {
        discard = rest[++i];
        if (discard === undefined) {
          io.err("isolate remove: --discard-unintegrated needs a tip sha");
          io.err(usageText());
          return 2;
        }
      } else {
        io.err(`isolate remove: unexpected argument '${rest[i]}'`);
        io.err(usageText());
        return 2;
      }
    }
    if (!name) {
      io.err("isolate remove: missing <name>");
      io.err(usageText());
      return 2;
    }
    // Item 720: every landing takes the one repo lock. Re-exec under it (the holder exports the held marker, so
    // the child runs the body); --no-wait is the landing-lock flag (exit 3 when busy).
    if (!process.env.WOW_LANDING_LOCK_HELD) {
      const lock = resolve(import.meta.dir, "..", "lib", "landing_lock.py");
      const lockArgv = [lock, "exec", "--what", `isolate remove ${name}`, ...(noWait ? ["--no-wait"] : []), "--",
        process.execPath, import.meta.path, ...argv.filter((a) => a !== "--no-wait")];
      const r = spawnSync("python3", lockArgv, { cwd, encoding: "utf8" });
      if (r.stdout) io.out(r.stdout.replace(/\n$/, ""));
      if (r.stderr) io.err(r.stderr.replace(/\n$/, ""));
      return r.status ?? 1;
    }
    return removeCommand(root, name, force, discard, io);
  }

  if (cmd === "hold") {
    if (rest.length > 1) {
      io.err(`isolate hold: unexpected argument '${rest[1]}'`);
      io.err(usageText());
      return 2;
    }
    const name = rest[0] ?? "";
    if (!name) {
      io.err("isolate hold: missing <name>");
      io.err(usageText());
      return 2;
    }
    return holdCommand(root, name, io);
  }

  io.err(`isolate: unknown command '${cmd}'`);
  io.err(usageText());
  return 2;
}

if (import.meta.main) {
  process.exit(run(process.argv.slice(2), process.cwd()));
}
