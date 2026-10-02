/**
 * wow_integration - replay the finished `slice/*` branches onto `bots` and re-export the framework bundle.
 *
 * This is a THIN ADAPTER. Every check it used to own lives in ONE implementation, `framework/lib/guards.mjs`,
 * which `framework/work.sh` runs too - so the direct CLI refuses exactly what this tool refuses, and the
 * two cannot drift apart:
 *
 *   * **a slice still working** - a branch checked out in a worktree under `stacks/active/<slice>/tree`
 *     (and, if that worktree is dirty, a commit that is not final) is left alone;
 *   * **an active slice** - a branch whose stack is *running* (`./stack.sh list`) is in flight even when
 *     its worktree is clean (2026-09-29 found four stacks nobody owned running for 3-16 h);
 *   * **an already-integrated branch** - `git cherry -v bots <branch>` shows nothing ahead, so replaying
 *     it would re-apply commits already in `bots`, stop on the first empty pick and leave `trinitycore/`
 *     mid-`cherry-pick` (CHERRY_PICK_HEAD);
 *   * **a stale base** - `git cherry -v bots <branch>` marks some commits `+` (the slice's own work) and
 *     others `-` (already in `bots` by patch-id), which means the branch was cut before a rebase of `bots`.
 *     The guard used to count only the `+` commits while `work.sh integrate` replays
 *     `git rev-list bots..<branch>` - 2026-10-02 that was 1 commit vs 322, and the replay died on the
 *     framework's own first commit. Now a new `stale` state (blocker when the branch is named, warning
 *     otherwise) refuses it and names the `git rebase --onto` that moves it back onto `bots`;
 *   * **a leaked live-surface write** - the outer repo's `git status --porcelain` split into the two
 *     classes that matter: `configs/*.conf` (bind-mounted into the live worldserver; the 2026-09-29
 *     `Bot.Dungeon.Wipe*` leak), `docker-compose.yml`, `trinitycore/` and `local_sql_fixes/{world,characters}/`
 *     (mounted as `sql/custom/<db>`) refuse; everything else - a new tool file, a doc edit, a scratch file,
 *     the bundle `publish` rewrote - is warned, because a refusal on a routinely-true condition gets
 *     worked around;
 *   * **a framework bundle that does not replay onto origin/master** - the cheap integrity + ancestry check
 *     (no throwaway worktree unless the base actually moved).
 *
 *   op=report (default)      classify the slice branches, print what an integrate would replay
 *   op=check                 the same checks, with a verdict line (non-zero when blocked)
 *   op=integrate [branch…]   replay the ready branches (or the named ones), then verify the export
 *
 * Reports are CONCISE by default; `diagnostics: true` adds the full scan (every stray line, every commit
 * subject, the commands run). `integrate` with no branch names replays the branches that are **ready** -
 * never "every slice/*". The mutation itself goes through `./framework/work.sh integrate`, which re-runs
 * the gates immediately before it writes (a tree, a slice or the live surface can change between this
 * report and that write).
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

import { subagentLiveRefusal } from "../subagent_guard.ts";

/// The shared implementation - the same file `framework/work.sh` runs. It is plain ESM with no omp
/// imports, so it is invoked as a subprocess (bun, 2026-10-01 - it was node) rather than imported: one
/// implementation, two consumers, no module-resolution coupling to this sandbox.
const GUARDS = "framework/lib/guards.mjs";
const BUN = "bun";
const WORK_SH = "./framework/work.sh";
const MAX_LIST = 20;

type GuardPayload = {
  op: string;
  verdict: "ok" | "blocked";
  report?: string[];
  blockers?: string[];
  warnings?: string[];
  reason?: string;
  targets?: string[];
  unknown?: string[];
  ready?: string[];
  stale?: string[];
  inFlight?: string[];
  integrated?: string[];
  strays?: string[];
  liveStrays?: string[];
  commands?: string[];
  slices?: { name: string; state: string; pending: number; subjects: string[]; why: string }[];
  framework?: { tip: string; upstream: string; ahead: number; behind: number; bundle: string; bundleInSync: boolean; applies: boolean; appliesLine: string };
  tree?: { branch: string; sha: string; dirty: string[]; cherryPick?: string };
};

type GuardsRun = { code: number; payload: GuardPayload | null; raw: string; err: string; error: string | null };

const factory: CustomToolFactory = (pi) => {
  async function runGuards(args: string[], signal?: AbortSignal): Promise<GuardsRun> {
    const r = await pi.exec(BUN, [GUARDS, ...args, "--json"], { cwd: pi.cwd, signal });
    const raw = (r.stdout ?? "").trim();
    const err = (r.stderr ?? "").trim();
    if (!raw)
      return { code: r.code, payload: null, raw, err, error: err || `${BUN} ${GUARDS} ${args.join(" ")} printed nothing (exit ${r.code}) - is bun installed and on PATH? (curl -fsSL https://bun.sh/install | bash)` };
    try {
      return { code: r.code, payload: JSON.parse(raw) as GuardPayload, raw, err, error: null };
    } catch (e) {
      return { code: r.code, payload: null, raw, err, error: `cannot parse the guards module's JSON output: ${e}` };
    }
  }

  return {
    name: "wow_integration",
    label: "Integrate slices",
    description:
      "Replay finished `slice/*` branches onto `bots` and re-export the framework bundle " +
      "(`framework/work.sh integrate`), with the checks that stop this repo's recurring failures. " +
      "Those checks live in ONE implementation, `framework/lib/guards.mjs`, which the direct CLI runs as " +
      "well. `report` (the default) classifies every slice branch (ready, stale, in flight or already in " +
      "bots, from `git cherry -v bots <branch>` - `stale` is a base cut before a rebase of `bots`, so a " +
      "replay would re-apply the old lineage), prints the commits an integrate would replay, the outer " +
      "repo's `git status --porcelain` (live-surface strays - `configs/*.conf`, `docker-compose.yml`, " +
      "`trinitycore/`, `local_sql_fixes/{world,characters}/` - block; other strays are warned) and the " +
      "framework state (`bots` vs origin/master, the published bundle, and whether the bundle is based on " +
      "upstream - integrity + ancestry, no worktree unless the base moved). `check` is the same with a " +
      "verdict. `integrate` replays the ready branches - or the named ones - prints exactly which, then " +
      "verifies the new commits, the re-exported bundle and that the bundle still contains upstream; a " +
      "branch in flight, a dirty worktree, a live-surface stray and a conflict mid-replay all stop it, " +
      "with `work.sh`'s own `cherry-pick --continue` instructions reported verbatim. Reports are concise " +
      "by default; set `diagnostics` for the full scan.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(["report", "check", "integrate"])
        .optional()
        .describe("report (default): classify and print only · check: the same checks with a verdict · integrate: replay and verify"),
      branches: pi.zod
        .array(pi.zod.string())
        .optional()
        .describe(
          "integrate only: branch names to replay (`slice/<slice>` or `<slice>`), in order. Default: the ready ones - never every slice/*",
        ),
      diagnostics: pi.zod
        .boolean()
        .optional()
        .describe("print the full scan (every stray line, every commit subject, the commands run) instead of the concise report"),
    }),

    async execute(toolCallId, params, onUpdate, ctx, signal) {
      const op = params.op ?? "report";

      const refusal = await subagentLiveRefusal(pi, ctx?.sessionManager, op);
      if (refusal) {
        return {
          content: [{ type: "text", text: refusal }],
          details: { op, refused: "subagent", mutation: true },
          isError: true,
        };
      }

      onUpdate?.({ content: [{ type: "text", text: `framework integration ${op}` }], details: { phase: "scan" } });

      const flags = ["integration"];
      if (params.diagnostics) flags.push("--diagnostics");
      const branches = (params.branches ?? []).map((b) => b.trim()).filter(Boolean);
      if (branches.length) flags.push("--branches", branches.join(","));
      if (op === "check") flags.push("--check");

      const g = await runGuards(flags, signal);
      if (!g.payload) {
        return {
          content: [{ type: "text", text: `framework integration: ${g.error}` }],
          details: { op, error: g.error, stdout: g.raw, stderr: g.err },
          isError: true,
        };
      }
      const p = g.payload;
      const lines = [`framework integration ${op}`, "", ...(p.report ?? [])];
      const targets = p.targets ?? [];
      const details = {
        op,
        verdict: p.verdict,
        reasons: p.blockers ?? [],
        warnings: p.warnings ?? [],
        targets,
        unknown: p.unknown ?? [],
        ready: p.ready ?? [],
        stale: p.stale ?? [],
        inFlight: p.inFlight ?? [],
        integrated: p.integrated ?? [],
        framework: p.framework,
        tree: p.tree,
        strays: p.strays ?? [],
        liveStrays: p.liveStrays ?? [],
        commands: p.commands ?? [],
      };

      if (op !== "integrate") {
        lines.push("", ...(p.commands ?? []).map((c) => `$ ${c}`));
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details,
          isError: op === "check" && p.verdict === "blocked",
        };
      }

      // ---- integrate -------------------------------------------------------------------------
      lines.push("", "=== preflight ===");
      for (const u of p.unknown ?? []) lines.push(`  unknown branch: ${u}`);
      lines.push(
        targets.length
          ? `  replaying ${targets.length} branch(es): ${targets.join(", ")}`
          : "  no ready branch to replay - nothing to integrate (name one with `branches` to force it)",
      );

      if (p.verdict === "blocked" || !targets.length) {
        lines.push(
          "",
          `REFUSED - nothing was replayed (${p.verdict === "blocked" ? "the checks failed" : "no target"}):`,
          ...(p.blockers ?? []).map((r) => `  - ${r}`),
          "",
          ...(p.commands ?? []).map((c) => `$ ${c}`),
        );
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: { ...details, refused: true },
          isError: true,
        };
      }

      onUpdate?.({
        content: [{ type: "text", text: `${WORK_SH} integrate ${targets.join(" ")}` }],
        details: { phase: "integrate" },
      });
      // `work.sh` re-runs the same gates immediately before it writes, and owns the cherry-pick loop
      // (its conflict instructions are the ones reported verbatim).
      const run = await pi.exec(WORK_SH, ["integrate", ...targets], { cwd: pi.cwd, signal });
      const verbatim = `${run.stdout ?? ""}${run.stderr ? `\n${run.stderr}` : ""}`.trim();
      lines.push(
        "",
        `=== ${WORK_SH} integrate ${targets.join(" ")} (exit ${run.code}) ===`,
        "",
        verbatim || "(no output)",
      );

      const after = await runGuards(["integration"], signal);
      if (!after.payload) {
        lines.push("", `postflight failed: ${after.error}`);
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: { ...details, exitCode: run.code, output: verbatim, error: after.error },
          isError: true,
        };
      }
      const a = after.payload;
      const replayed = (a.slices ?? []).filter((s) => targets.includes(s.name));
      const failed = run.code !== 0;
      lines.push(
        "",
        "=== after ===",
        `  bots        : ${p.framework?.tip} -> ${a.framework?.tip} (${a.framework?.ahead} commit(s) ahead of ${a.framework?.upstream})`,
        `  bundle      : ${a.framework?.bundle}${a.framework?.bundleInSync ? " (in sync)" : " (DRIFT - the export did not move; check work.sh's output above)"}`,
        `  preflight   : ${a.framework?.appliesLine}`,
      );
      for (const s of replayed)
        lines.push(
          s.state === "integrated"
            ? `  ${s.name}: 0 commit(s) left ahead of bots`
            : `  ${s.name}: WARNING - ${s.pending} commit(s) still ahead of bots: work.sh's replay did not land them (see its output above)`,
        );
      lines.push(
        `  outer repo  : ${(a.strays ?? []).length ? `${(a.strays ?? []).length} stray write(s), ${(a.liveStrays ?? []).length} live-surface` : "clean"}`,
        ...(a.warnings ?? []).map((w) => `  WARNING: ${w}`),
      );
      if (failed)
        lines.push(
          "",
          "work.sh exited non-zero - if this was a cherry-pick conflict, its own instructions are above:",
          `  git -C trinitycore cherry-pick --continue && ${WORK_SH} integrate`,
        );

      lines.push(
        "",
        "next: commit the exported bundle (framework/bots.bundle) and the records in the outer repo,",
        "      then `wow_framework op=promotion.check`, then `wow_framework op=promotion.promote`.",
        "",
        ...(a.commands ?? []).map((c) => `$ ${c}`),
      );

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: {
          ...details,
          verdict: failed || a.verdict === "blocked" ? "blocked" : "ok",
          exitCode: run.code,
          before: { tip: p.framework?.tip, commits: p.framework?.ahead },
          after: { tip: a.framework?.tip, commits: a.framework?.ahead, bundle: a.framework?.bundle, applies: a.framework?.applies },
          replayed: replayed.map((s) => `${s.name}: ${s.pending} left`),
          output: verbatim,
        },
        isError: failed || a.verdict === "blocked",
      };
    },
  };
};

export default factory;
