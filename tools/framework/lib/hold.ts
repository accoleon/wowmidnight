/**
 * hold - move a finished-for-now `slice/<name>` branch to `hold/<name>` and record it on its item:
 *
 *   ./stack.sh rm <slice> --keep-branch  ->  git branch -m slice/<name> hold/<name>  ->  roadmap record N --note
 *
 * The branch is renamed, never copied: no `slice/<name>` is left behind. When `hold/<name>` already exists
 * at the same sha the slice copy is deleted; at a different sha the verb refuses. A branch still checked
 * out in a worktree after the stack is reaped is refused. `prune` later deletes a `hold/*` branch whose
 * item is verified or closed (`framework/lib/guards.mjs`).
 *
 * `root` is the repository root: `<root>/trinitycore` is the clone, `<root>/stack.sh` the stack registry.
 * `WOW_ROADMAP_CMD` names another roadmap executable (a test double).
 */
import { spawnSync } from "node:child_process";

// @ts-ignore - plain ESM; the one parse `prune` resolves a branch's owning item with
import { itemOfBranch } from "../../../framework/lib/guards.mjs";

export type HoldOpts = { slice: string; item: string; reason?: string };
export type HoldResult = { code: number; line: string };

function run(cmd: string, args: string[], cwd: string): { code: number; out: string; err: string } {
  const r = spawnSync(cmd, args, { cwd, encoding: "utf8", env: process.env });
  return { code: r.status ?? 1, out: (r.stdout ?? "").trim(), err: (r.stderr ?? "").trim() || (r.error?.message ?? "") };
}

const firstLine = (...texts: string[]) => texts.flatMap((t) => t.split("\n")).map((s) => s.trim()).find(Boolean) ?? "(no output)";

export function parseHoldArgs(argv: string[]): HoldOpts | string {
  const o: Partial<HoldOpts> = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--item" || a === "--reason") {
      const v = argv[++i];
      if (v === undefined) return `${a} needs a value`;
      if (a === "--item") o.item = v;
      else o.reason = v;
    } else if (a.startsWith("-")) return `unexpected option '${a}'`;
    else if (o.slice === undefined) o.slice = a.replace(/^slice\//, "");
    else return `unexpected argument '${a}'`;
  }
  if (!o.slice || !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(o.slice)) return "missing or bad <slice> name";
  if (!o.item || !/^\d+$/.test(o.item)) return "--item N (one roadmap item number) is required";
  return o as HoldOpts;
}

export function hold(o: HoldOpts, root: string): HoldResult {
  const tag = `hold ${o.slice}`;
  const clone = `${root}/trinitycore`;
  const src = `slice/${o.slice}`;
  // The final name must resolve to the item in `prune`, so a name that does not gets an `i<N>-` prefix.
  const dst = itemOfBranch(`hold/${o.slice}`) === Number(o.item) ? `hold/${o.slice}` : `hold/i${o.item}-${o.slice}`;
  const git = (...a: string[]) => run("git", ["-C", clone, ...a], root);
  const fail = (msg: string): HoldResult => ({ code: 1, line: `framework ${tag}: ${msg}` });

  const srcSha = git("rev-parse", "--verify", "-q", `refs/heads/${src}`);
  if (srcSha.code !== 0) return fail(`no branch ${src}`);
  const dstSha = git("rev-parse", "--verify", "-q", `refs/heads/${dst}`);
  if (dstSha.code === 0 && dstSha.out !== srcSha.out)
    return fail(`${dst} already exists at a different sha (${dstSha.out.slice(0, 10)} vs ${srcSha.out.slice(0, 10)}); nothing changed`);

  // Reap a registered stack first: it owns the worktree the branch is checked out in.
  const list = run("./stack.sh", ["list"], root);
  const hasStack = list.code === 0 && list.out.split("\n").slice(1).some((l) => {
    const c = l.trim().split(/\s+/);
    return c[0] === o.slice || c[1] === src;
  });
  if (hasStack) {
    const rm = run("./stack.sh", ["rm", o.slice, "--keep-branch"], root);
    if (rm.code !== 0) return fail(`./stack.sh rm ${o.slice} --keep-branch failed (${firstLine(rm.err, rm.out)}); nothing renamed`);
  }

  const wt = git("worktree", "list", "--porcelain");
  if (wt.out.split("\n").includes(`branch refs/heads/${src}`))
    return fail(`${src} is checked out in a worktree; remove the worktree first (nothing renamed)`);

  const how = dstSha.code === 0 ? git("branch", "-D", src) : git("branch", "-m", src, dst);
  if (how.code !== 0) return fail(`git branch ${dstSha.code === 0 ? "-D" : "-m"} failed (${firstLine(how.err, how.out)})`);

  const note = `held branch: ${dst}${o.reason ? ` - ${o.reason}` : ""}`;
  const rm = run(process.env.WOW_ROADMAP_CMD ?? `${root}/tools/roadmap/roadmap`, ["record", o.item, "--note", note], root);
  if (rm.code !== 0)
    return fail(`${dst} is in place${hasStack ? ", stack reaped" : ""}, but \`roadmap record ${o.item} --note\` failed (${firstLine(rm.err, rm.out)}); record it by hand`);
  return {
    code: 0,
    line: `framework ${tag}: ${src} -> ${dst}${dstSha.code === 0 ? " (same sha, slice copy deleted)" : ""}${hasStack ? "; stack reaped" : ""}; noted on item ${o.item}`,
  };
}
