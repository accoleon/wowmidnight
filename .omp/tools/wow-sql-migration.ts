/**
 * wow-sql-migration - SQL migration questions for this repository, answered by the ONE implementation.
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
 * This tool shells out to that CLI, so the CLI, the guard and the model share one code path.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const CLI = "tools/sql-migration/wow-sql-migration";

const factory: CustomToolFactory = (pi) => ({
  name: "wow-sql-migration",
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
  // discoverable, not essential: an authoring/release-time tool, not one every session needs in its
  // prompt. The skills and AGENTS.md name it where it matters.
  loadMode: "discoverable",
  parameters: pi.zod.object({
    command: pi.zod
      .enum(["next", "check", "ledger"])
      .describe(
        "next --db world --stream tree [--slug S]: the next free, newer migration id and its create path · " +
          "check [--db D[,D…]] [--strict]: are the scanned streams safe to boot · " +
          "ledger [--db …]: what the applied `updates` table says",
      ),
    db: pi.zod
      .string()
      .optional()
      .describe("database (next defaults to world; check/ledger default to every known db with a stream dir)"),
    stream: pi.zod
      .enum(["tree", "local"])
      .optional()
      .describe("next: which stream the new file belongs to (default tree)"),
    slug: pi.zod
      .string()
      .optional()
      .describe("next: the migration's slug segment (defaults to the literal <slug> template)"),
    strict: pi.zod.boolean().optional().describe("check: treat warnings as blockers"),
    stack: pi.zod
      .string()
      .optional()
      .describe("container sugar for the applied-rows read: `live` -> wowmidnight-db, NAME -> wow-<NAME>-db"),
    tree: pi.zod.string().optional().describe("tree stream root (default trinitycore)"),
    local: pi.zod.string().optional().describe("local stream root (default local_sql_fixes)"),
    json: pi.zod
      .boolean()
      .optional()
      .describe("one JSON document on stdout (the guard-consumed form; human text then goes to stderr)"),
  }),

  async execute(toolCallId, params, onUpdate, _ctx, signal) {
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

    const result = await pi.exec(CLI, args, { signal, cwd: pi.cwd });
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

export default factory;
