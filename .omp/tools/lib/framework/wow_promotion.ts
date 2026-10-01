/**
 * wow_promotion - rebuild the local image from the branch tree and re-stand the live stack
 * (`framework/work.sh promote`), with the preflight that makes it trustworthy.
 *
 * This is a THIN ADAPTER. Every check it used to own lives in ONE implementation,
 * `framework/lib/guards.mjs`, which `framework/work.sh promote` runs too - so the direct CLI refuses
 * exactly what this tool refuses. `promote` is the only sanctioned way to put the published framework in
 * front of a game client: `update-trinitycore.sh` fast-forwards upstream, `dev-loop.sh` deploys into a
 * *slice*, and `docker compose up -d --force-recreate worldserver` alone silently restores the *image's*
 * binaries. The checks, each a failure this repository has already paid for:
 *
 *   * **the drift triple** (branch tip / image binary / live binary);
 *   * **the missing-live-conf-key scan** - `configs/worldserver.conf` is bind-mounted into the live
 *     worldserver, and `ConfigMgr::GetValueDefault` WARNs *per read* of an unset key;
 *   * **the migration classes** - ids not newer than the newest applied row (skipped silently, the
 *     missing column then crash-loops the worldserver), duplicate filenames (the updater aborts), an
 *     edited already-applied file (re-applied at boot) and orphaned applied rows. All of them are
 *     delegated to `tools/sql-migration/wow-sql-migration check --json`, the ONE implementation, which
 *     this gate runs and forwards;
 *   * **a stray write on the live surface**, plus **the `sql/` mount** and **a framework bundle that does
 *     not replay onto origin/master** (cheap integrity + ancestry, no worktree unless the base moved);
 *   * the live ports / bots / RestartCount - a crash-looping container is visible as a climbing count.
 *
 *   op=report (default)   every check, nothing written
 *   op=check              the same checks, with a verdict line (non-zero when blocked)
 *   op=promote            run the checks, refuse if any failed, then `framework/work.sh promote` and verify
 *
 * Reports are CONCISE by default; `diagnostics: true` adds the full scan (every missing key with its
 * default and read site, every flagged migration id, every stray line, the commands run). Building the
 * image is minutes and re-standing the live stack logs every live bot out, so the rebuild happens only
 * for `op=promote` and only after the checks pass - and `work.sh` re-runs the mutable half of them
 * immediately before it writes.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

import { subagentLiveRefusal } from "../subagent_guard.ts";

const GUARDS = "framework/lib/guards.mjs";
// The guards' runtime (2026-10-01 - it was node): `framework/work.sh` resolves bun through PATH and then
// bun's own install dir, because a non-interactive shell sources no rc file. Here PATH is enough - this
// tool runs inside the harness, which inherits the shell that launched it.
const BUN = "bun";
const WORK_SH = "./framework/work.sh";
const LIVE_WORLDSERVER = "wowmidnight-worldserver";
const IMAGE = "trinitycore/trinitycore:local";

type KeyMiss = { key: string; def: string; defSource: string; sites: string[] };
type GuardPayload = {
  op: string;
  verdict: "ok" | "blocked";
  report?: string[];
  blockers?: string[];
  warnings?: string[];
  missingConfKeys?: KeyMiss[];
  drift?: { tip: string; image: string | null; live: string | null; inSync: boolean };
  framework?: { tip: string; upstream: string; ahead: number; behind: number; bundle: string; bundleInSync: boolean; applies: boolean; appliesLine: string };
  tree?: { branch: string; sha: string; dirty: string[]; cherryPick?: string };
  ports?: string[];
  restarts?: { name: string; count: string }[];
  bots?: string;
  sql?: {
    error: string | null;
    verdict: string;
    blockers: string[];
    warnings: string[];
    dbs: Array<{
      db: string;
      files: number;
      applied: number;
      pending: string[];
      newestApplied: string;
      stale: string[];
      duplicates: Array<{ name: string; paths: string[] }>;
      drift: Array<{ name: string; recorded: string; actual: string; stream: string }>;
      archivedDrift: unknown[];
      orphans: string[];
      renameCollisions: unknown[];
      error: string | null;
    }>;
  };
  strays?: string[];
  liveStrays?: string[];
  commands?: string[];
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

  const restartsText = (p: GuardPayload) => (p.restarts ?? []).map((r) => `${r.name} ${r.count}`).join(", ");

  return {
    name: "wow_promotion",
    label: "Promote the framework",
    description:
      "Rebuild the local image from the branch tree and re-stand the live stack (`framework/work.sh " +
      "promote`), with the preflight that makes it trustworthy. Those checks live in ONE implementation, " +
      "`framework/lib/guards.mjs`, which the direct CLI runs as well. `report` (the default) and `check` " +
      "print: the drift triple (branch tip, the image's `worldserver --version` banner, the live stack's), " +
      "the branch/bundle state and whether the bundle is based on origin/master (integrity + ancestry), the " +
      "live ports/bots/RestartCount, the running slice stacks, the outer repo's strays split into " +
      "live-surface (`configs/*.conf`, `docker-compose.yml`, `trinitycore/`, " +
      "`local_sql_fixes/{world,characters}/` - these block) and other (warned), the `sql/` mount, the " +
      "`Missing name …` scan (every config key the code reads that the conf does not set, with its default, " +
      "its read site and the lines to add - never edited silently) and the migration classes (ids not newer " +
      "than the newest applied row are skipped silently and can crash-loop the worldserver, duplicate " +
      "filenames abort the updater, an edited applied file is re-applied at boot, orphaned applied rows) - " +
      "delegated to `tools/sql-migration/wow-sql-migration check --json`, the ONE implementation, which this " +
      "gate runs and forwards. `promote` " +
      "refuses when any check fails, then runs `framework/work.sh promote` and verifies the image/live " +
      "banner, the bots online, the RestartCount (no crash-loop) and the ports, before/after on one screen. " +
      "Reports are concise by default; set `diagnostics` for the full scan.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(["report", "check", "promote"])
        .optional()
        .describe("report (default): print every check, write nothing · check: the same with a verdict · promote: refuse if a check fails, then rebuild + re-stand the live stack"),
      diagnostics: pi.zod
        .boolean()
        .optional()
        .describe("print the full scan (every missing conf key with its default and read site, every flagged migration id, every stray line, the commands run)"),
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

      onUpdate?.({ content: [{ type: "text", text: `framework promotion ${op}` }], details: { phase: "scan" } });

      const flags = ["promotion"];
      if (params.diagnostics) flags.push("--diagnostics");
      if (op === "check") flags.push("--check");

      const g = await runGuards(flags, signal);
      if (!g.payload) {
        return {
          content: [{ type: "text", text: `framework promotion: ${g.error}` }],
          details: { op, error: g.error, stdout: g.raw, stderr: g.err },
          isError: true,
        };
      }
      const p = g.payload;
      const lines = [`framework promotion ${op}`, "", ...(p.report ?? [])];
      const details = {
        op,
        verdict: p.verdict,
        reasons: p.blockers ?? [],
        warnings: p.warnings ?? [],
        drift: p.drift,
        framework: p.framework,
        tree: p.tree,
        ports: p.ports ?? [],
        restarts: p.restarts ?? [],
        bots: p.bots,
        missingConfKeys: p.missingConfKeys ?? [],
        sql: p.sql ?? null,
        strays: p.strays ?? [],
        liveStrays: p.liveStrays ?? [],
        commands: p.commands ?? [],
      };

      lines.push(
        "",
        "note: this tool IS the shared implementation's adapter - the module it runs is the same one" ,
        "      `work.sh promote --check` runs, so there is no second preflight to compare against.",
      );

      if (op !== "promote") {
        lines.push("", ...(p.commands ?? []).map((c) => `$ ${c}`));
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details,
          isError: op === "check" && p.verdict === "blocked",
        };
      }

      // ---- promote ---------------------------------------------------------------------------
      lines.push("", "=== promote plan ===");
      if (p.verdict === "blocked") {
        lines.push(
          `REFUSED - nothing was rebuilt or re-started (${(p.blockers ?? []).length} check(s) failed):`,
          ...(p.blockers ?? []).map((r) => `  - ${r}`),
          "",
          "fix the named file/row/key, then run this op again.",
          "",
          ...(p.commands ?? []).map((c) => `$ ${c}`),
        );
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: {
            ...details,
            refused: true,
            checks: {
              framework: p.framework?.applies,
              stale: (p.sql?.dbs ?? []).flatMap((s) => s.stale),
              liveStrays: p.liveStrays ?? [],
              missingConfKeys: (p.missingConfKeys ?? []).length,
            },
          },
          isError: true,
        };
      }

      lines.push(
        `  will run : ${WORK_SH} promote   (rebuild ${IMAGE} from ${p.tree?.branch} @ ${p.tree?.sha}, then docker compose up -d --force-recreate the live worldserver + bnetserver)`,
        `  side effects: the live worldserver re-boots and every live bot logs out (${p.bots} online now); a raw \`docker compose up -d --force-recreate\` alone would restore the *image's* binaries - promote is the sanctioned path`,
      );

      onUpdate?.({ content: [{ type: "text", text: `${WORK_SH} promote` }], details: { phase: "promote" } });
      // `work.sh` re-runs the mutable half of these checks immediately before it writes.
      const run = await pi.exec(WORK_SH, ["promote"], { cwd: pi.cwd, signal });
      const verbatim = `${run.stdout ?? ""}${run.stderr ? `\n${run.stderr}` : ""}`.trim();
      lines.push("", `=== ${WORK_SH} promote (exit ${run.code}) ===`, "", verbatim || "(no output)");

      const after = await runGuards(["promotion"], signal);
      if (!after.payload) {
        lines.push("", `postflight failed: ${after.error}`);
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: { ...details, exitCode: run.code, output: verbatim, error: after.error },
          isError: true,
        };
      }
      const a = after.payload;
      const crashed = (a.restarts ?? []).some((r) => {
        const before = Number((p.restarts ?? []).find((x) => x.name === r.name)?.count ?? "-1");
        return Number(r.count) > Math.max(before, 0);
      });
      const landed = !!a.drift?.inSync;
      const portsChanged = (p.ports ?? []).join("|") !== (a.ports ?? []).join("|");

      lines.push(
        "",
        "=== before -> after ===",
        `  branch tip   : ${p.framework?.tip} -> ${a.framework?.tip}`,
        `  image binary : ${p.drift?.image ?? "?"} -> ${a.drift?.image ?? "?"}`,
        `  live binary  : ${p.drift?.live ?? "?"} -> ${a.drift?.live ?? "?"}`,
        `  bots online  : ${p.bots} -> ${a.bots}`,
        `  RestartCount : ${restartsText(p)} -> ${restartsText(a)}`,
        `  ports        : ${portsChanged ? `CHANGED - ${(p.ports ?? []).join(" | ") || "(none)"} -> ${(a.ports ?? []).join(" | ") || "(none)"}` : `${(a.ports ?? []).join(" | ") || "(none)"}`}`,
        `  bundle       : ${a.framework?.bundle}${a.framework?.bundleInSync ? " (in sync)" : " (DRIFT - publish)"}; ${a.framework?.appliesLine}`,
      );
      if (crashed)
        lines.push(`  WARNING      : RestartCount climbed - a container is crash-looping (docker logs --tail 100 ${LIVE_WORLDSERVER})`);
      if (!landed) lines.push("  WARNING      : the live binary still differs from the image's after the re-stand");
      if (!crashed && landed) lines.push("  ok           : image == live, RestartCount unchanged, ports as before");
      lines.push(
        `  outer repo   : ${(a.strays ?? []).length ? `${(a.strays ?? []).length} stray write(s), ${(a.liveStrays ?? []).length} live-surface` : "clean"}`,
        ...(a.warnings ?? []).map((w) => `  WARNING      : ${w}`),
        "",
        "next: if the live stack is as expected, commit the records in the outer repo",
        "      (`wow_framework op=prune.report` reaps the slice branches whose work is now in).",
        "",
        ...(a.commands ?? []).map((c) => `$ ${c}`),
      );

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: {
          ...details,
          verdict: run.code === 0 && landed && !crashed ? "ok" : "blocked",
          exitCode: run.code,
          before: {
            tip: p.framework?.tip,
            image: p.drift?.image,
            live: p.drift?.live,
            bots: p.bots,
            restarts: restartsText(p),
            ports: p.ports ?? [],
          },
          after: {
            tip: a.framework?.tip,
            image: a.drift?.image,
            live: a.drift?.live,
            bots: a.bots,
            restarts: restartsText(a),
            ports: a.ports ?? [],
          },
          crashed,
          landed,
          output: verbatim,
        },
        isError: run.code !== 0 || !landed || crashed,
      };
    },
  };
};

export default factory;
