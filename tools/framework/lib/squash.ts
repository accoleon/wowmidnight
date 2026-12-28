/**
 * squash - put one reviewed `slice/<name>` branch on another slice's branch as ONE commit, and retire the source:
 *
 *   git merge-tree (base..slice/<name> onto the target)  ->  commit with `Squashed-Slice: slice/<name> <sha>`
 *   ->  reap the source's stack (`./stack.sh release` when held, `./stack.sh rm <name> --keep-branch`)
 *   ->  slice/<name> moves to refs/archive/<date>/slice/<name>-<sha>
 *
 * A squash gives the work a new subject and patch-id, so the trailer is what tells `prune`
 * (`framework/lib/guards.mjs`) and the stack sweep (`stack.sh held_landed`) that the branch was taken. A failed reap
 * keeps the commit and the branch. A source still checked out in a worktree keeps its branch; the next `prune`
 * archives it once the worktree is gone.
 *
 * Nothing changes when the source's worktree has uncommitted or untracked files, its stack is running, or
 * `./stack.sh list` cannot be read.
 *
 * The target is the worktree the target branch is checked out in, and it must be clean. The generated rotation
 * migration is never merged: it is compiled again from the merged .dsl files. Any other conflict stops the
 * squash with nothing changed.
 */
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";

// @ts-ignore - plain ESM; the one spelling of the trailer and the archive ref
import { SQUASH_TRAILER, archiveRef, stackRowsFrom, stackTableSuspect } from "../../../framework/lib/guards.mjs";

export type SquashOpts = { slice: string; into: string; message: string; base?: string; renames: [string, string][] };
export type SquashResult = { code: number; line: string };

const GENERATED_FILE = "sql/updates/characters/bots/bots_2_data_bot_rotation_generated.sql";
const COMPILER = "contrib/bots/rotation-dsl/compile_dsl.py";
const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;

export function parseSquashArgs(argv: string[]): SquashOpts | string {
  const o: Partial<SquashOpts> & { renames: [string, string][] } = { renames: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (["--into", "--message", "--base", "--rename"].includes(a)) {
      const v = argv[++i];
      if (!v) return `${a} needs a value`;
      if (a === "--into") o.into = v.replace(/^slice\//, "");
      else if (a === "--message") o.message = v;
      else if (a === "--base") o.base = v;
      else {
        const [from, to, extra] = v.split("=");
        if (!from || !to || extra !== undefined) return "--rename takes old=new";
        o.renames.push([from, to]);
      }
    } else if (a.startsWith("-")) return `unexpected option '${a}'`;
    else if (o.slice === undefined) o.slice = a.replace(/^slice\//, "");
    else return `unexpected argument '${a}'`;
  }
  if (!o.slice || !NAME.test(o.slice)) return "missing or bad <slice> name";
  if (!o.into || !NAME.test(o.into)) return "--into <slice> is required";
  if (o.slice === o.into) return "a slice cannot be squashed into itself";
  if (!o.message) return "--message is required";
  return o as SquashOpts;
}

export function squash(o: SquashOpts, root: string): SquashResult {
  const clone = `${root}/trinitycore`;
  const src = `slice/${o.slice}`;
  const fail = (msg: string): SquashResult => ({ code: 1, line: `framework squash ${o.slice}: ${msg}` });
  const exec = (cwd: string, cmd: string, args: string[]) => {
    const r = spawnSync(cmd, args, { cwd, encoding: "utf8", maxBuffer: 256 * 1024 * 1024 });
    return { code: r.status ?? 1, out: (r.stdout ?? "").trim(), err: (r.stderr ?? "").trim() || (r.error?.message ?? "") };
  };
  const git = (...a: string[]) => exec(clone, "git", a);
  const why = (r: { out: string; err: string }) => (r.err || r.out).split("\n").filter(Boolean).at(-1) ?? "no output";
  const worktrees = () => {
    const trees = new Map<string, string>();
    let path = "";
    for (const l of git("worktree", "list", "--porcelain").out.split("\n")) {
      if (l.startsWith("worktree ")) path = l.slice(9);
      else if (l.startsWith("branch refs/heads/")) trees.set(l.slice(18), path);
    }
    return trees;
  };

  const tip = git("rev-parse", "--verify", "-q", `refs/heads/${src}`);
  if (tip.code !== 0) return fail(`no branch ${src}`);
  const trees = worktrees();
  const srcTree = trees.get(src);
  if (srcTree) {
    const dirty = exec(srcTree, "git", ["status", "--porcelain", "--untracked-files=all"]);
    if (dirty.code !== 0) return fail(`cannot read the status of ${srcTree} (${why(dirty)}), nothing changed`);
    const names = dirty.out.split("\n").filter(Boolean).map((l) => l.replace(/^\s*\S+\s+/, ""));
    if (names.length) return fail(`${srcTree} has uncommitted or untracked files, nothing changed: ${names.join(", ")}`);
  }
  const list = exec(root, "./stack.sh", ["list"]);
  if (list.code !== 0 || stackTableSuspect(list.out)) return fail(`cannot read ./stack.sh list (${why(list)}), nothing changed`);
  const stack = (stackRowsFrom(list.out) as { slice: string; branch: string; state: string; held: boolean }[]).find(
    (r) => r.branch === src || (r.slice === o.slice && !r.branch.startsWith("slice/")),
  );
  if (stack && !["exited", "stopped", "created", "dead"].includes(stack.state))
    return fail(`stack ${stack.slice} is ${stack.state}, nothing changed`);
  const tree = trees.get(`slice/${o.into}`);
  if (!tree) return fail(`slice/${o.into} is not checked out in a worktree`);
  const t = (...a: string[]) => exec(tree, "git", a);
  if (t("status", "--porcelain").out) return fail(`${tree} is not clean`);
  const base = o.base ? git("rev-parse", "--verify", "-q", `${o.base}^{commit}`) : t("merge-base", "HEAD", tip.out);
  if (base.code !== 0 || !base.out) return fail(`no base commit${o.base ? ` ${o.base}` : ""}`);

  const merged = t("-c", "merge.renameLimit=30000", "merge-tree", "--write-tree", "--name-only", "--no-messages", `--merge-base=${base.out}`, "HEAD", tip.out);
  if (merged.code > 1) return fail(`git merge-tree failed (${merged.err.split("\n")[0]})`);
  const [mergedTree, ...conflicts] = merged.out.split("\n").filter(Boolean);
  const real = conflicts.filter((f) => f !== GENERATED_FILE);
  if (real.length) return fail(`conflicts, nothing changed: ${real.join(", ")}`);

  // From here on a failure puts the (clean) target tree back.
  const undo = (msg: string) => {
    t("reset", "-q", "--hard", "HEAD");
    t("clean", "-fdq");
    return fail(`${msg}; ${tree} is back at its tip`);
  };
  const read = t("read-tree", "-m", "-u", "HEAD", mergedTree);
  if (read.code !== 0) return undo(`git read-tree failed (${read.err.split("\n")[0]})`);
  for (const [from, to] of o.renames) {
    const mv = t("mv", from, to);
    if (mv.code !== 0) return undo(`cannot rename ${from} (${mv.err.split("\n")[0]})`);
  }
  if (existsSync(join(tree, COMPILER)) && existsSync(join(tree, GENERATED_FILE))) {
    t("checkout", "-q", "HEAD", "--", GENERATED_FILE);
    for (const flag of ["--migration", "--verify-migrations"]) {
      const c = exec(tree, "python3", [COMPILER, flag]);
      if (c.code !== 0) return undo(`compile_dsl.py ${flag} failed (${(c.err || c.out).split("\n").at(-1)})`);
    }
  }
  t("add", "-A");
  if (t("diff", "--cached", "--quiet").code === 0) return undo(`${src} adds nothing to slice/${o.into}`);
  const commit = t("commit", "-q", "-m", o.message, "--trailer", `${SQUASH_TRAILER}: ${src} ${tip.out}`);
  if (commit.code !== 0) return undo(`git commit failed (${(commit.err || commit.out).split("\n")[0]})`);
  const head = t("rev-parse", "--short=12", "HEAD").out;

  const done = `framework squash ${o.slice}: ${head} on slice/${o.into}`;
  let reaped = "";
  if (stack) {
    if (stack.held) exec(root, "./stack.sh", ["release", stack.slice]);
    const rm = exec(root, "./stack.sh", ["rm", stack.slice, "--keep-branch"]);
    if (rm.code !== 0)
      return {
        code: 0,
        line: `${done}; stack ${stack.slice} could not be reaped (${why(rm)}), so ${src} stays: after \`./stack.sh rm ${stack.slice} --keep-branch\` the next prune archives it`,
      };
    reaped = `; stack ${stack.slice} reaped`;
  }
  if (worktrees().has(src)) return { code: 0, line: `${done}${reaped}; ${src} is still checked out, prune archives it once that worktree is removed` };
  const ref = archiveRef(src, tip.out);
  if (git("update-ref", ref, tip.out).code !== 0 || git("update-ref", "-d", `refs/heads/${src}`, tip.out).code !== 0)
    return { code: 0, line: `${done}${reaped}; ${src} could not be archived, the next prune does it` };
  return { code: 0, line: `${done}${reaped}; ${src} -> ${ref}` };
}
