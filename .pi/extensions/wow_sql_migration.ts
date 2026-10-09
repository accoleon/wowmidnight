/**
 * `wow_sql_migration` - SQL migration questions for this repository, for the pi coding agent.
 *
 * The worldserver's DB updater orders the files it scans **by basename** and then decides, per file,
 * whether to apply it. Three traps follow from that, each of which has already cost this repo a
 * crash-looping worldserver:
 *
 *   * a new id that is not newer than the newest applied row is skipped *silently* - and the server then
 *     crash-loops on the column the migration would have added;
 *   * a basename that occurs twice anywhere in the scan aborts the whole update (`Duplicate filename`);
 *   * an *edited* already-applied file is re-applied at boot (the recorded sha1 no longer matches), and
 *     the NN field is only two digits, so `…_100_…` sorts *before* `…_99_…`.
 *
 * `tools/sql-migration/wow-sql-migration` is the ONE implementation of those rules; the promote guard
 * (`framework/lib/guards.mjs`) runs the same tool's `check --json` and forwards its verdict, so an
 * agent, a slice and the release path all read the same answer. Two slices of live usage: `next` before
 * writing a migration (so its id is free and newer), `check` before committing (so the streams are safe
 * to boot). `tools/sql-migration/README.md` is the full contract.
 *
 * Ported from `.omp/tools/wow_sql_migration.ts` (item 376). Exit 1 is a legitimate answer from `check`
 * (findings, not a tool failure) and is returned, not thrown.
 */
import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { type Static, Type } from "typebox";

const CLI = "tools/sql-migration/wow-sql-migration";

const PARAMS = Type.Object({
  command: StringEnum(["next", "check", "ledger"] as const, {
    description:
      "next --db world --stream tree [--slug S]: the next free, newer migration id and its create path · " +
      "check [--db D[,D…]] [--strict]: are the scanned streams safe to boot · " +
      "ledger [--db …]: what the applied `updates` table says",
  }),
  db: Type.Optional(
    Type.String({
      description: "database (next defaults to world; check/ledger default to every known db with a stream dir)",
    }),
  ),
  stream: Type.Optional(
    StringEnum(["tree", "local"] as const, {
      description: "next: which stream the new file belongs to (default tree)",
    }),
  ),
  slug: Type.Optional(
    Type.String({
      description: "next: the migration's slug segment (defaults to the literal <slug> template)",
    }),
  ),
  strict: Type.Optional(Type.Boolean({ description: "check: treat warnings as blockers" })),
  stack: Type.Optional(
    Type.String({
      description: "container sugar for the applied-rows read: `live` -> wowmidnight-db, NAME -> wow-<NAME>-db",
    }),
  ),
  tree: Type.Optional(Type.String({ description: "tree stream root (default trinitycore)" })),
  local: Type.Optional(Type.String({ description: "local stream root (default local_sql_fixes)" })),
  json: Type.Optional(
    Type.Boolean({
      description: "one JSON document on stdout (the guard-consumed form; human text then goes to stderr)",
    }),
  ),
});

type Params = Static<typeof PARAMS>;

export default function wowSqlMigrationExtension(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "wow_sql_migration",
    label: "WoW SQL migration",
    description:
      "Answer this repo's SQL migration questions with the ONE implementation of the updater's rules: " +
      "`next` gives the next free migration id (newer than every applied row and every scanned name) and " +
      "where to create it; `check` says whether the scanned streams are safe to boot; `ledger` shows what " +
      "the applied `updates` table currently says. It covers the three footguns that crash-loop the " +
      "worldserver: an id not newer than the newest applied row is skipped silently, a duplicated basename " +
      "aborts the whole update, and an edited already-applied file is re-applied at boot (the NN field is " +
      "two digits, so `_100_` sorts before `_99_`). `--json` is the machine-readable form `framework/lib/" +
      "guards.mjs` consumes on the promote path; exit 1 means the check FOUND something (findings, not a " +
      "tool failure), exit 2/3 are usage/ledger and next-NN-overflow errors. `tools/sql-migration/README.md` " +
      "is the full contract.",
    parameters: PARAMS,
    exposure: "deferred",

    async execute(_toolCallId, params: Params, signal, onUpdate, ctx) {
      const args = [params.command];
      if (params.db) args.push("--db", params.db);
      if (params.stream) args.push("--stream", params.stream);
      if (params.slug) args.push("--slug", params.slug);
      if (params.strict) args.push("--strict");
      if (params.tree) args.push("--tree", params.tree);
      if (params.local) args.push("--local", params.local);
      if (params.stack) args.push("--stack", params.stack);
      if (params.json) args.push("--json");

      const command = `wow-sql-migration ${args.join(" ")}`;
      onUpdate?.({
        content: [{ type: "text", text: command }],
        details: { phase: "query", command: params.command },
      });

      const result = await pi.exec(CLI, args, { signal, cwd: ctx.cwd });
      if (result.killed) throw new Error("wow-sql-migration was cancelled");
      const stdout = (result.stdout ?? "").trimEnd();
      const stderr = (result.stderr ?? "").trimEnd();
      const details = { command, exitCode: result.code, stdout, stderr };

      // Exit 1 is a legitimate answer: `check` found blockers (with --strict, warnings too). It still
      // prints the report, so return it rather than throwing.
      if (result.code === 0 || result.code === 1) {
        return {
          content: [{ type: "text", text: stdout || (result.code === 1 ? "(blocked; see stderr)" : "(no output)") }],
          details: result.code === 1 ? { ...details, verdict: "blocked" } : details,
        };
      }
      // 2 = usage error or the applied-rows ledger was unavailable; 3 = `next` only, the next NN would
      // exceed two digits. Neither produces a usable answer, and the explanation is on stderr.
      throw new Error(stderr || stdout || `${command} failed (exit ${result.code})`);
    },
  });
}
