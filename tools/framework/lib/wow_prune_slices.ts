/**
 * wow_prune_slices - prune the `slice/*` branches a session is done with, and report the stacks
 * nobody owns.
 *
 * A slice's branch survives `./stack.sh rm` on purpose: `work.sh integrate` replays its commits
 * onto `bots`, so the branch's own sha never becomes an ancestor of `bots`, and the branch is the
 * only record of the work *until* it is in. That is how 90 of them accumulated by 2026-09-29.
 *
 * The classification itself lives in ONE implementation, `framework/lib/guards.mjs` (`prune`), which this
 * tool runs as a subprocess and whose JSON it renders and acts on. A branch is kept when it is checked
 * out in a worktree, when a stack `./stack.sh list` calls **running** owns it, or when a commit
 * `git cherry -v bots <branch>` marks `+` has no **subject** in `bots`' own log - the integration rewrites
 * shas, so subject containment, not patch-id equality, is the signal. `guards prune` keeps every branch
 * when that list's table is not the shape it reads (failing closed) and never mutates; the `git branch -D`
 * below is this tool's, run immediately after the snapshot it deletes by.
 *
 *   op=report (default)  classify every `slice/*` and `hold/*` branch + list the stale stacks
 *   op=prune             `git branch -D` the branches that passed the test
 *   branches=[a,b]       scope either op to the named branches only (item 451): a named branch that
 *                        did not pass is reported and never deleted, and no other branch is touched
 *
 * A `hold/*` branch, or an un-landed `slice/*` one, is also deleted ("released") when the item its name
 * carries is `verified` or `closed` in the roadmap; an unreadable or unresolvable item keeps it. No archive
 * is written: the released branch is deleted outright.
 *
 * It never touches `bots` or `master` and never removes a stack (an exited stack's containers and datadir
 * are `./stack.sh rm <name>`'s job - this only *reports* them), and defaults to a report: nothing is
 * deleted unless asked.
 *
 * The archived `stacks/*-logs-*` directories used to be called the durable record, and this tool never
 * touched them. As of 2026-10-01 they are gone and none is created any more (see `docs/dev-stacks.md`),
 * so the durable record of a pruned branch is `bots`'s own log - which is exactly what this
 * tool's prunability test reads. That is why it prunes only what is already integrated.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";
import { runGuards as guardsRun } from "./guards.ts";

/// This concern's op vocabulary; `wow_framework.ts` derives its `<concern>.<verb>` list from it.
export const OPS = ["report", "prune"] as const;

type PruneBranch = {
  name: string;
  short: string;
  worktree: string | null;
  stack: string | null;
  pending: number;
  subjects: string[];
  missing: number;
  verdict: "prune" | "keep";
  why: string;
};

type GuardPayload = {
  op: string;
  verdict: "ok" | "blocked";
  report?: string[];
  warnings?: string[];
  branches?: PruneBranch[];
  prunable?: string[];
  kept?: string[];
  stale?: string[];
  stackError?: string | null;
  stackSuspect?: boolean;
  commands?: string[];
};

const factory: CustomToolFactory = (pi) => {
  async function git(args: string[], signal?: AbortSignal) {
    const r = await pi.exec("git", ["-C", "trinitycore", ...args], { cwd: pi.cwd, signal });
    return { code: r.code, out: (r.stdout || "").trimEnd(), err: (r.stderr || "").trim() };
  }

  return {
    name: "wow_prune_slices",
    label: "Prune slices",
    description:
      "Prune the delivered `slice/*` branches (the ones whose work is already in `bots`) and report " +
      "the stacks nobody owns. The classification is `framework/lib/guards.mjs prune`: a branch is " +
      "prunable when every commit `git cherry -v bots slice/<name>` marks `+` has its subject in " +
      "`bots`' own log; branches checked out in a worktree or owned by a running stack are never " +
      "touched, `bots`/`master` are out of scope, and a `./stack.sh list` whose table cannot be read " +
      "keeps every branch (failing closed). `op=report` (the default) only classifies; `op=prune` " +
      "deletes. Stacks themselves are `./stack.sh rm`'s job - this reports the exited ones.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum([...OPS])
        .optional()
        .describe("report (default): classify and list only · prune: delete the branches that passed"),
      branches: pi.zod
        .array(pi.zod.string())
        .optional()
        .describe("only these branches (`slice/x` or `x`); a named branch that did not pass is reported, not deleted"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "report";

      onUpdate?.({ content: [{ type: "text", text: `framework prune ${op}` }], details: { phase: "scan" } });

      const g = await guardsRun<GuardPayload>(pi, ["prune"], signal);
      if (!g.payload) {
        return {
          content: [{ type: "text", text: `framework prune: ${g.error}` }],
          details: { op, error: g.error, stdout: g.raw, stderr: g.err },
          isError: true,
        };
      }
      const p = g.payload;
      const lines = [`framework prune ${op}`, "", ...(p.report ?? [])];
      // Scope to the named branches (item 451): before this the CLI's `--branches` was parsed and
      // dropped, so `prune --branches slice/a` deleted every prunable branch.
      const want = params.branches?.length
        ? new Set(params.branches.map((b: string) => (b.startsWith("slice/") || b.startsWith("hold/") ? b : `slice/${b}`)))
        : null;
      const prunable = (p.prunable ?? []).filter((b) => !want || want.has(b));
      const kept = p.kept ?? [];
      if (want) {
        const all = new Set([...(p.prunable ?? []), ...kept]);
        lines.push("", `scoped to: ${[...want].join(", ")}`);
        for (const b of want) {
          if (!all.has(b)) lines.push(`  not found: ${b}`);
          else if (!prunable.includes(b)) lines.push(`  not prunable (kept): ${b}`);
        }
      }
      const deleted: string[] = [];

      if (op === "prune" && prunable.length) {
        onUpdate?.({ content: [{ type: "text", text: `deleting ${prunable.length} branch(es)` }], details: { phase: "delete" } });
        for (const name of prunable) {
          const r = await git(["branch", "-D", name], signal);
          if (r.code === 0) deleted.push(name);
          else lines.push(`  FAILED ${name}: ${r.err || r.code}`);
        }
        lines.push("", `deleted ${deleted.length} branch(es)${deleted.length ? `: ${deleted.join(", ")}` : ""}`);
      } else if (prunable.length) {
        lines.push("", `run \`op=prune\` to delete ${prunable.length} branch(es)`);
      }

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: {
          op,
          verdict: p.verdict,
          prunable,
          kept,
          stale: p.stale ?? [],
          deleted,
          warnings: p.warnings ?? [],
          branches: p.branches ?? [],
          stackSuspect: p.stackSuspect ?? false,
          commands: p.commands ?? [],
        },
      };
    },
  };
};

export default factory;
