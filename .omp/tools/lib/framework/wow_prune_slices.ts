/**
 * wow_prune_slices - prune the `slice/*` branches a session is done with, and report the stacks
 * nobody owns. This is the task the AGENTS.md slice section used to describe as a rule.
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
 *   op=report (default)  classify every `slice/*` branch + list the stale stacks
 *   op=prune             `git branch -D` the branches that passed the test
 *
 * It never touches `bots` or `master` and never removes a stack (an exited stack's containers and datadir
 * are `./stack.sh rm <name>`'s job - this only *reports* them), and defaults to a report: nothing is
 * deleted unless asked.
 *
 * The archived `stacks/*-logs-*` directories used to be called the durable record, and this tool never
 * touched them. As of 2026-10-01 they are gone and none is created any more (see *Slice layout* in
 * AGENTS.md), so the durable record of a pruned branch is `bots`'s own log - which is exactly what this
 * tool's prunability test reads. That is why it prunes only what is already integrated.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/// The shared implementation - the same file `framework/work.sh` runs. It is plain ESM with no omp
/// imports, so it is invoked as a subprocess (bun) rather than imported: one implementation, two
/// consumers, no module-resolution coupling to this sandbox.
const GUARDS = "framework/lib/guards.mjs";
const BUN = "bun";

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

type GuardsRun = { code: number; payload: GuardPayload | null; raw: string; err: string; error: string | null };

const factory: CustomToolFactory = (pi) => {
  async function runGuards(signal?: AbortSignal): Promise<GuardsRun> {
    const r = await pi.exec(BUN, [GUARDS, "prune", "--json"], { cwd: pi.cwd, signal });
    const raw = (r.stdout ?? "").trim();
    const err = (r.stderr ?? "").trim();
    if (!raw)
      return {
        code: r.code,
        payload: null,
        raw,
        err,
        error:
          err ||
          `${BUN} ${GUARDS} prune printed nothing (exit ${r.code}) - is bun installed and on PATH? (curl -fsSL https://bun.sh/install | bash)`,
      };
    try {
      return { code: r.code, payload: JSON.parse(raw) as GuardPayload, raw, err, error: null };
    } catch (e) {
      return { code: r.code, payload: null, raw, err, error: `cannot parse the guards module's JSON output: ${e}` };
    }
  }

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
        .enum(["report", "prune"])
        .optional()
        .describe("report (default): classify and list only · prune: delete the branches that passed"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "report";

      onUpdate?.({ content: [{ type: "text", text: `framework prune ${op}` }], details: { phase: "scan" } });

      const g = await runGuards(signal);
      if (!g.payload) {
        return {
          content: [{ type: "text", text: `framework prune: ${g.error}` }],
          details: { op, error: g.error, stdout: g.raw, stderr: g.err },
          isError: true,
        };
      }
      const p = g.payload;
      const lines = [`framework prune ${op}`, "", ...(p.report ?? [])];
      const prunable = p.prunable ?? [];
      const kept = p.kept ?? [];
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
