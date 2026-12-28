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
 * when that list's table is not the shape it reads (failing closed) and never mutates; this tool acts on the
 * snapshot, deleting with `git update-ref -d <ref> <sha>`, so a branch that moved since is refused.
 *
 *   op=report (default)  classify every `slice/*` and `hold/*` branch + list the stale stacks
 *   op=prune             delete the branches that passed the test (landed by the merge queue, squashed, merged
 *                        or all in `bots`) and print each deleted tip; move the idle un-landed ones to `hold/*`
 *                        and note them on their item (`./hold.ts`)
 *   idle_hours=N         how old an un-landed branch's tip is before it is held (default 24)
 *   branches=[a,b]       scope either op to the named branches only (item 451): a named branch that
 *                        did not pass is reported and never deleted, and no other branch is touched
 *
 * A `hold/*` branch, or an un-landed `slice/*` one, is also deleted ("released") when the item its name
 * carries is `verified` or `closed` in the roadmap; an unreadable or unresolvable item keeps it.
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
import { hold } from "./hold.ts";

/// This concern's op vocabulary; `wow_framework.ts` derives its `<concern>.<verb>` list from it.
export const OPS = ["report", "prune"] as const;

type PruneBranch = {
  name: string;
  short: string;
  sha?: string;
  item: number | null;
  worktree: string | null;
  stack: string | null;
  pending: number;
  subjects: string[];
  missing: number;
  verdict: "prune" | "hold" | "keep";
  why: string;
};

type GuardPayload = {
  op: string;
  verdict: "ok" | "blocked";
  report?: string[];
  warnings?: string[];
  branches?: PruneBranch[];
  prunable?: string[];
  holdable?: string[];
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
      "deletes, and moves idle un-landed branches to `hold/*`. Stacks themselves are `./stack.sh rm`'s job - this reports the exited ones.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum([...OPS])
        .optional()
        .describe("report (default): classify and list only · prune: delete the branches that passed"),
      branches: pi.zod
        .array(pi.zod.string())
        .optional()
        .describe("only these branches (`slice/x` or `x`); a named branch that did not pass is reported, not deleted"),
      idle_hours: pi.zod.number().min(0).optional().describe("hold un-landed branches whose tip is this old (default 24)"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "report";

      onUpdate?.({ content: [{ type: "text", text: `framework prune ${op}` }], details: { phase: "scan" } });

      const g = await guardsRun<GuardPayload>(pi, ["prune", ...(params.idle_hours === undefined ? [] : ["--idle-hours", String(params.idle_hours)])], signal);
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
      const holdable = (p.holdable ?? []).filter((b) => !want || want.has(b));
      const kept = p.kept ?? [];
      if (want) {
        const all = new Set([...(p.prunable ?? []), ...(p.holdable ?? []), ...kept.map((k) => k.split(": ")[0])]);
        lines.push("", `scoped to: ${[...want].join(", ")}`);
        for (const b of want) {
          if (!all.has(b)) lines.push(`  not found: ${b}`);
          else if (!prunable.includes(b) && !holdable.includes(b)) lines.push(`  not prunable (kept): ${b}`);
        }
      }
      const byName = new Map((p.branches ?? []).map((b) => [b.name, b]));
      const deleted: string[] = [];
      const held: string[] = [];

      if (op === "prune" && prunable.length) {
        onUpdate?.({ content: [{ type: "text", text: `deleting ${prunable.length} branch(es)` }], details: { phase: "delete" } });
        const tips: string[] = [];
        for (const name of prunable) {
          const sha = byName.get(name)?.sha;
          // An empty expected sha would delete unconditionally.
          const r = sha ? await git(["update-ref", "-d", `refs/heads/${name}`, sha], signal) : null;
          if (r?.code === 0) {
            deleted.push(name);
            tips.push(`${name} (was ${sha!.slice(0, 12)})`);
          } else lines.push(`  FAILED ${name}: ${r ? r.err || r.code : "no sha in the snapshot"}`);
        }
        lines.push("", `deleted ${deleted.length} branch(es)${deleted.length ? `: ${tips.join(", ")}` : ""}`);
      } else if (prunable.length) {
        lines.push("", `run \`op=prune\` to delete ${prunable.length} branch(es)`);
      }

      if (op === "prune") {
        for (const name of holdable) {
          const b = byName.get(name);
          const now = await git(["rev-parse", "--verify", `refs/heads/${name}`], signal);
          if (!b || now.out !== b.sha) {
            lines.push(`  FAILED to hold ${name}: it moved since it was classified`);
            continue;
          }
          const r = hold({ slice: b.short, item: String(b.item), reason: "idle, never landed" }, pi.cwd);
          if (r.code === 0) held.push(name);
          else lines.push(`  FAILED to hold ${name}: ${r.line}`);
        }
        if (held.length) lines.push("", `held ${held.length} branch(es) under hold/: ${held.join(", ")}`);
      } else if (holdable.length) {
        lines.push("", `run \`op=prune\` to hold ${holdable.length} branch(es)`);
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
          holdable,
          held,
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
