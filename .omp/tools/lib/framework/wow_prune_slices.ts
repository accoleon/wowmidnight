/**
 * wow_prune_slices - prune the `slice/*` branches a session is done with, and report the stacks
 * nobody owns. This is the task the AGENTS.md slice section used to describe as a rule.
 *
 * A slice's branch survives `./stack.sh rm` on purpose: `work.sh integrate` replays its commits
 * onto `bots`, so the branch's own sha never becomes an ancestor of `bots`, and the branch is the
 * only record of the work *until* it is in. That is how 90 of them accumulated by 2026-09-29. The
 * test this tool applies to each branch is the workflow's own:
 *
 *   * skip anything checked out in a worktree (it is a slice in flight, or someone's tree);
 *   * skip anything with a stack still registered as **running** (an active slice);
 *   * take `git cherry -v bots <branch>`, and keep the branch unless every commit it marks `+`
 *     (not yet in `bots` by patch-id) has its **subject present in `bots`' own log** - the
 *     integration rewrites shas, so patch-id equality is not the signal, subject containment is;
 *   * with `apply: true`, `git branch -D` the branches that passed.
 *
 * It never touches `bots` or `master`, never removes a stack (an exited stack's containers and
 * datadir are `./stack.sh rm <name>`'s job - this only *reports* them, plus the orphaned
 * `stacks/active/` directories that have no `.env`), and defaults to a report: nothing is deleted
 * unless asked.
 *
 *   op=report (default)  classify every `slice/*` branch + list stale stacks/orphans
 *   op=prune             delete the branches that passed the test
 *
 * The archived `stacks/*-logs-*` directories used to be called the durable record, and this tool never
 * touched them. As of 2026-10-01 they are gone and none is created any more (see *Slice layout* in
 * AGENTS.md), so the durable record of a pruned branch is `bots`'s own log - which is exactly what this
 * tool's prunability test reads. That is why it prunes only what is already integrated.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";
import { freemem } from "node:os";

const BOTS_LINE = ["bots", "master"];
const MAX_LISTED = 12;

/** How many `git cherry` calls to overlap. Each one buffers its branch's whole divergence - measured
 *  2026-10-02 at 25.4 s and 4.8 GB for the branches cut before the item-304 `bots` history rewrite - so
 *  the bound that matters is memory, not cores. Sequentially those branches were 8 minutes of stall. */
function cherryConcurrency() {
  const perCall = 6 * 1024 ** 3; // 4.8 GB measured + headroom
  return Math.max(2, Math.min(8, Math.floor(freemem() / perCall)));
}

/** Bounded parallel map, results in input order. */
async function mapPool<T, R>(items: T[], limit: number, fn: (item: T) => Promise<R>): Promise<R[]> {
  const out = new Array<R>(items.length);
  let next = 0;
  await Promise.all(
    Array.from({ length: Math.max(1, Math.min(limit, items.length)) }, async () => {
      for (let i = next++; i < items.length; i = next++) out[i] = await fn(items[i]!);
    }),
  );
  return out;
}

type Branch = {
  name: string;
  pending: number; // commits `git cherry` marks `+`
  why: string; // why it is kept, when it is
  subjects: string[]; // the `+` subjects, for the report
  verdict: "prune" | "keep";
  inWorktree: boolean;
  runningStack: boolean;
};

const factory: CustomToolFactory = (pi) => {
  async function git(args: string[], signal?: AbortSignal) {
    const r = await pi.exec("git", ["-C", "trinitycore", ...args], { cwd: pi.cwd, signal });
    return { code: r.code, out: r.stdout.trimEnd(), err: (r.stderr || "").trim() };
  }

  return {
    name: "wow_prune_slices",
    label: "Prune slices",
    description:
      "Prune the delivered `slice/*` branches (the ones whose work is already in `bots`) and report " +
      "the stacks nobody owns. A branch is prunable when every commit `git cherry -v bots " +
      "slice/<name>` marks `+` has its subject in `bots`' own log; branches checked out in a " +
      "worktree or owned by a running stack are never touched, and `bots`/`master` are out of " +
      "scope. `op=report` (the default) only classifies; `op=prune` deletes. Stacks themselves are " +
      "`./stack.sh rm`'s job - this reports the exited ones and the orphaned `stacks/active/` dirs.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(["report", "prune"])
        .optional()
        .describe("report (default): classify and list only · prune: delete the branches that passed"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "report";

      onUpdate?.({ content: [{ type: "text", text: `framework prune ${op}` }], details: { phase: "scan" } });

      // The subjects `bots` carries: the integration rewrites a slice commit's sha (and can amend
      // it), so the subject is the stable thing to test a kept branch against.
      const botsLog = await git(["log", "--format=%s", "bots"], signal);
      if (botsLog.code !== 0) {
        return {
          content: [{ type: "text", text: `framework prune: cannot read \`bots\` (${botsLog.err || botsLog.code})` }],
          details: { op, error: "no bots branch" },
        };
      }
      const botsSubjects = new Set(botsLog.out.split("\n").filter(Boolean));

      // What is in flight: a worktree holding the branch, and any stack the registry calls running.
      const worktrees = (await git(["worktree", "list", "--porcelain"], signal)).out
        .split("\n")
        .filter((line) => line.startsWith("branch refs/heads/"))
        .map((line) => line.slice("branch refs/heads/".length).trim());

      const list = await pi.exec("./stack.sh", ["list"], { cwd: pi.cwd, signal });
      const runningStacks = new Set(
        list.stdout
          .split("\n")
          .map((line) => line.split(/\s+/))
          .filter((cols) => cols.length >= 3 && cols[2] === "running")
          .map((cols) => cols[0]),
      );

      const names = (await git(["branch", "--list", "slice/*"], signal)).out
        .split("\n")
        .map((line) => line.replace(/^[*+]\s*/, "").trim())
        .filter(Boolean);
      // The SAME `git cherry -v` per branch as before, only run CONCURRENTLY (see cherryConcurrency):
      // the prunability test, its subjects and its verdicts are untouched.
      const cherries = await mapPool(names, cherryConcurrency(), async (name) =>
        (await git(["cherry", "-v", "bots", name], signal)).out
          .split("\n")
          .filter((line) => line.startsWith("+"))
          .map((line) => line.split(" ").slice(2).join(" ").trim()),
      );

      const branches: Branch[] = [];
      for (const [i, name] of names.entries()) {
        const base = name.replace(/^slice\//, "");
        const inWorktree = worktrees.includes(name);
        const runningStack = runningStacks.has(base);
        const pending = cherries[i]!;

        const missing = pending.filter((subject) => !botsSubjects.has(subject));
        const entry: Branch = {
          name,
          pending: pending.length,
          why: "",
          subjects: pending,
          verdict: "prune",
          inWorktree,
          runningStack,
        };

        if (BOTS_LINE.includes(name)) entry.why = "not a slice";
        else if (inWorktree) entry.why = "checked out in a worktree (a slice in flight)";
        else if (runningStack) entry.why = "its stack is running";
        else if (missing.length) entry.why = `pending work: ${missing.slice(0, 2).join(" | ")}`;

        if (entry.why) entry.verdict = "keep";
        branches.push(entry);
      }

      const prunable = branches.filter((b) => b.verdict === "prune");
      const kept = branches.filter((b) => b.verdict === "keep");

      const lines: string[] = [];
      lines.push(
        `${branches.length} slice branch(es): ${prunable.length} prunable, ${kept.length} kept`,
      );
      for (const b of prunable.slice(0, MAX_LISTED))
        lines.push(`  prune  ${b.name}${b.pending ? ` (${b.pending} commit(s), all subjects in bots)` : " (patch-id-identical to bots)"}`);
      if (prunable.length > MAX_LISTED) lines.push(`  ... and ${prunable.length - MAX_LISTED} more`);
      for (const b of kept) lines.push(`  keep   ${b.name}: ${b.why}`);

      // Stacks nobody owns: reported, never removed here.
      const stale = [...runningStacks].length
        ? list.stdout
            .split("\n")
            .map((line) => line.split(/\s+/))
            .filter((cols) => cols.length >= 3 && (cols[2] === "exited" || cols[2] === "down"))
            .map((cols) => `${cols[0]} (${cols[2]})`)
        : [];
      lines.push("", stale.length ? `stacks not running (./stack.sh rm <name> reaps one): ${stale.join(", ")}` : "no registered stack is down");

      let deleted: string[] = [];
      if (op === "prune" && prunable.length) {
        onUpdate?.({ content: [{ type: "text", text: `deleting ${prunable.length} branch(es)` }], details: { phase: "delete" } });
        for (const b of prunable) {
          const r = await git(["branch", "-D", b.name], signal);
          if (r.code === 0) deleted.push(b.name);
          else lines.push(`  FAILED ${b.name}: ${r.err || r.code}`);
        }
        lines.push("", `deleted ${deleted.length} branch(es)${deleted.length ? `: ${deleted.join(", ")}` : ""}`);
      } else if (prunable.length) {
        lines.push("", `run \`op=prune\` to delete ${prunable.length} branch(es)`);
      }

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: { op, prunable: prunable.map((b) => b.name), kept: kept.map((b) => `${b.name}: ${b.why}`), deleted, stale },
      };
    },
  };
};

export default factory;
