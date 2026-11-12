/**
 * land - the main session's one-step landing of an isolate worktree (`work/<name>`, or an older `tooling/<name>`):
 *
 *   git merge --no-ff work/<name>  ->  tools/isolate/isolate remove <name>  ->  roadmap done|record N
 *
 * Every gate runs before the first write (main checked out and clean, the worktree present, clean and on
 * `work/<name>`, the item known to the roadmap). It stops at the first failure and its one output line says
 * which steps already ran and what is left, so the state is never ambiguous: a merge conflict is aborted
 * (main unchanged); a failed `isolate remove` or roadmap write leaves the merge in place and names the
 * remaining command. A branch already merged into main skips the merge step.
 *
 * The roadmap write: without `--lifecycle`, `roadmap done N` (the item's delivery lifecycle: `verified` with
 * no plan, `verifying` with an auto plan, `delivered` with a human one); with `--lifecycle L`,
 * `roadmap record N --lifecycle L`. Both carry `--evidence` and `--artifact <short tip of work/<name>>`;
 * `--what` also rewrites the item's `what`.
 *
 * The caller holds the landing lock (`framework.ts` re-execs under `tools/lib/landing_lock.py`), so the
 * nested `isolate remove` inherits it rather than waiting on itself. The isolate and roadmap CLIs are the main
 * checkout's: a copy run from inside the worktree being landed loses its own files at `isolate remove`.
 */
import { spawnSync } from "node:child_process";
import { resolve } from "node:path";

import { DIR, MAIN, OWNED_PREFIXES, PREFIX, SLUG, findWorktree, git, isIntegrated, parseWorktrees } from "../../isolate/isolate.ts";


export type LandOpts = { name: string; item: string; evidence: string; what?: string; lifecycle?: string };
export type LandResult = { code: number; line: string };

function run(cmd: string, args: string[], cwd: string): { code: number; out: string; err: string } {
  const r = spawnSync(cmd, args, { cwd, encoding: "utf8", env: process.env });
  return { code: r.status ?? 1, out: (r.stdout ?? "").trim(), err: (r.stderr ?? "").trim() || (r.error?.message ?? "") };
}

/** The first non-empty line of a failed step's output, for the one-line report. */
function firstLine(...texts: string[]): string {
  for (const t of texts) {
    const l = t.split("\n").map((s) => s.trim()).find(Boolean);
    if (l) return l;
  }
  return "(no output)";
}

/** The main checkout of the repository `cwd` belongs to (a linked worktree resolves to its main). */
export function mainCheckout(cwd: string): string | undefined {
  const r = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd);
  if (r.code !== 0 || !r.out) return undefined;
  return resolve(r.out, "..");
}

export function parseLandArgs(argv: string[]): LandOpts | string {
  const o: Partial<LandOpts> = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const val = () => {
      const v = argv[++i];
      if (v === undefined) throw new Error(`${a} needs a value`);
      return v;
    };
    try {
      if (a === "--item") o.item = val();
      else if (a === "--evidence") o.evidence = val();
      else if (a === "--what") o.what = val();
      else if (a === "--lifecycle") o.lifecycle = val();
      else if (a.startsWith("-")) return `unexpected option '${a}'`;
      else if (o.name === undefined) o.name = a;
      else return `unexpected argument '${a}'`;
    } catch (e) {
      return (e as Error).message;
    }
  }
  if (!o.name) return "missing <worktree-name>";
  if (!SLUG.test(o.name)) return `bad worktree name '${o.name}' (must match ${SLUG})`;
  if (!o.item || !/^\d+$/.test(o.item)) return "--item N (one roadmap item number) is required";
  if (!o.evidence?.trim()) return "--evidence \"...\" (what shipped) is required";
  return o as LandOpts;
}

export function land(o: LandOpts, cwd: string): LandResult {
  const tag = `land ${o.name}`;
  const fail = (line: string): LandResult => ({ code: 1, line: `${tag}: FAILED ${line}` });
  const root = mainCheckout(cwd);
  if (!root) return fail("at preflight: not inside a git repository; nothing changed");
  const roadmap = process.env.WOW_ROADMAP_CMD ?? `${root}/tools/roadmap/roadmap`;
  const isolate = process.env.WOW_ISOLATE_CLI ?? `${root}/tools/isolate/isolate.ts`;
  // Preflight: every gate before the first write.
  const head = git(["symbolic-ref", "--short", "-q", "HEAD"], root).out;
  if (head !== MAIN) return fail(`at preflight: ${root} is on '${head || "(detached)"}', not ${MAIN}; nothing changed`);
  const dirtyMain = git(["status", "--porcelain", "--untracked-files=no"], root).out;
  if (dirtyMain) return fail(`at preflight: ${MAIN} has uncommitted tracked changes (${firstLine(dirtyMain)}); nothing changed`);
  const wt = findWorktree(parseWorktrees(git(["worktree", "list", "--porcelain"], root).out, root), root, o.name);
  if (!wt) return fail(`at preflight: no worktree ${DIR}/${o.name} (\`isolate list\`); nothing changed`);
  const owned = OWNED_PREFIXES.map((p) => `${p}${o.name}`);
  if (!owned.includes(wt.branch))
    return fail(`at preflight: ${DIR}/${o.name} is on '${wt.branch}', not ${PREFIX}${o.name}; nothing changed`);
  const branch = wt.branch;
  const dirtyWt = git(["status", "--porcelain"], wt.path).out;
  if (dirtyWt) return fail(`at preflight: ${DIR}/${o.name} has uncommitted changes (${firstLine(dirtyWt)}) - commit them; nothing changed`);
  const shown = run(roadmap, ["show", o.item], root);
  if (shown.code !== 0) return fail(`at preflight: roadmap show ${o.item}: ${firstLine(shown.err, shown.out)}; nothing changed`);
  const tip = git(["rev-parse", "--short", branch], root).out;

  // 1. merge
  let merged: string;
  if (isIntegrated(branch, root)) {
    merged = `${branch} ${tip} already in ${MAIN}`;
  } else {
    const before = git(["rev-parse", "--short", MAIN], root).out;
    const m = git(["merge", "--no-ff", "-m", `Merge ${branch}: item ${o.item}`, branch], root);
    if (m.code !== 0) {
      const inMerge = git(["rev-parse", "-q", "--verify", "MERGE_HEAD"], root).code === 0;
      if (inMerge) git(["merge", "--abort"], root);
      return fail(`at merge: ${firstLine(m.out, m.err)}; ${inMerge ? "merge aborted, " : ""}${MAIN} unchanged at ${before}`);
    }
    merged = `merged ${branch} ${tip} as ${git(["rev-parse", "--short", MAIN], root).out}`;
  }

  // 2. reap the worktree and its branch
  const rm = run(process.execPath, [isolate, "remove", o.name], root);
  if (rm.code !== 0) {
    return fail(`at isolate remove (${merged}): ${firstLine(rm.err, rm.out)}; left: \`tools/isolate/isolate remove ${o.name}\`, then the roadmap record`);
  }

  // 3. the roadmap record
  const rec: string[][] = [];
  const common = ["--evidence", o.evidence.trim(), "--artifact", tip];
  if (o.lifecycle) {
    rec.push(["record", o.item, "--lifecycle", o.lifecycle, ...common, ...(o.what ? ["--what", o.what] : [])]);
  } else {
    if (o.what) rec.push(["record", o.item, "--what", o.what]);
    rec.push(["done", o.item, ...common]);
  }
  for (const args of rec) {
    const r = run(roadmap, args, root);
    if (r.code !== 0) {
      return fail(`at roadmap ${args[0]} (${merged}; worktree removed): ${firstLine(r.err, r.out)}; left: the roadmap record of item ${o.item}`);
    }
  }
  const state = /\[([a-z-]+)\]/.exec(run(roadmap, ["show", o.item], root).out)?.[1] ?? "recorded";
  return { code: 0, line: `${tag}: ${merged}; worktree removed; item ${o.item} -> ${state}` };
}
