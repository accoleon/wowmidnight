/**
 * wow_db2 - client-data (DB2/WDC5) questions for this repository.
 *
 * Owner: this repository (TrinityCore 12.x Midnight bot framework).  The
 * implementation is dev-tools/wowdb2/: a Python WDC5 reader whose per-table
 * layouts are generated from TrinityCore's own DB2Metadata.h/DB2LoadInfo.h and
 * validated against every file it opens.  Extend that package instead of
 * writing another DB2 reader.
 *
 * This tool shells out to dev-tools/wowdb2/bin/wowdb2, so the CLI, the
 * compilers and the model all use one code path.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const CLI = "dev-tools/wowdb2/bin/wowdb2";

const factory: CustomToolFactory = (pi) => ({
  name: "wow_db2",
  label: "WoW DB2",
  description:
    "Query the client's DB2 files (data/dbc/enUS/*.db2) - items, item effects, spells, " +
    "spell effects, quests, content tuning, specializations. Owned by this repository: " +
    "the reader is dev-tools/wowdb2 (layouts generated from TrinityCore's DB2Metadata.h " +
    "and DB2LoadInfo.h). Use it to answer client-data questions without writing a reader: " +
    "which item starts a quest, what a spell effect does, an item's name/quality/class.",
  // discoverable, not essential: the schema used to ride in every prompt (and every subagent's),
  // ~0.9k tokens, for a tool that a session calls only when it has a client-data question. The
  // agent-facing indexes (AGENTS.md, the skills) name it, so it is found when it is needed.
  loadMode: "discoverable",
  parameters: pi.zod.object({
    command: pi.zod
      .enum(["tables", "fields", "get", "find", "item", "quest", "check"])
      .describe(
        "tables: list supported tables · fields <table>: the fields and their storage · " +
          "get <table> --id N: one row · find <table> --where Field=Value: matching rows · " +
          "item <id>: Item+ItemSparse summary and its effect spells · " +
          "quest <id>: which client data starts a quest · check: validate layouts against files",
      ),
    table: pi.zod
      .string()
      .optional()
      .describe("Table name for fields/get/find (e.g. ItemEffect, ItemSparse, SpellEffect)"),
    id: pi.zod
      .number()
      .optional()
      .describe("Row id for get, or item/quest id for item/quest"),
    where: pi.zod
      .array(pi.zod.string())
      .optional()
      .describe("find: Field=Value terms, all must match (e.g. ['Effect=150', 'EffectMiscValue1=26353'])"),
    limit: pi.zod.number().optional().describe("find: maximum rows to print"),
    json: pi.zod.boolean().optional().describe("Machine-readable JSON output"),
  }),

  async execute(toolCallId, params, onUpdate, ctx, signal) {
    const args = [params.command];
    if (params.table) args.push(params.table);
    if (params.id !== undefined) {
      if (params.command === "get") args.push("--id", String(params.id));
      else args.push(String(params.id));
    }
    for (const term of params.where ?? []) args.push("--where", term);
    if (params.limit !== undefined) args.push("--limit", String(params.limit));
    if (params.json) args.push("--json");

    onUpdate?.({
      content: [{ type: "text", text: `wowdb2 ${args.join(" ")}` }],
      details: { phase: "query", command: params.command },
    });

    const result = await pi.exec(CLI, args, { signal, cwd: pi.cwd });
    if (result.killed) throw new Error("wow_db2 was cancelled");
    const stdout = result.stdout.trimEnd();
    const stderr = result.stderr.trimEnd();
    const detail = {
      command: `wowdb2 ${args.join(" ")}`,
      exitCode: result.code,
      stdout,
      stderr,
    };
    if (result.code !== 0) {
      throw new Error(stderr || `wowdb2 ${args.join(" ")} failed (exit ${result.code})`);
    }
    return {
      content: [{ type: "text", text: stdout || "(no output)" }],
      details: detail,
    };
  },
});

export default factory;
