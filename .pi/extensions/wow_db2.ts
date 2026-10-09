/**
 * `wow_db2` - client-data (DB2/WDC5) questions for this repository, for the pi coding agent.
 *
 * Owner: this repository (TrinityCore 12.x Midnight bot framework). The implementation is
 * dev-tools/wowdb2/: a Python WDC5 reader whose per-table layouts are generated from TrinityCore's
 * own DB2Metadata.h/DB2LoadInfo.h and validated against every file it opens. Extend that package
 * instead of writing another DB2 reader.
 *
 * This tool shells out to dev-tools/wowdb2/bin/wowdb2, so the CLI, the compilers and the model all
 * use one code path. Ported from `.omp/tools/wow_db2.ts` (item 376); the only difference is the pi
 * `ctx.cwd`/positional-signal contract.
 */
import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { type Static, Type } from "typebox";

const CLI = "dev-tools/wowdb2/bin/wowdb2";

const PARAMS = Type.Object({
  command: StringEnum(["tables", "fields", "get", "find", "item", "quest", "check"] as const, {
    description:
      "tables: list supported tables · fields <table>: the fields and their storage · " +
      "get <table> --id N: one row · find <table> --where Field=Value: matching rows · " +
      "item <id>: Item+ItemSparse summary and its effect spells · " +
      "quest <id>: which client data starts a quest · check: validate layouts against files",
  }),
  table: Type.Optional(
    Type.String({
      description: "Table name for fields/get/find (e.g. ItemEffect, ItemSparse, SpellEffect)",
    }),
  ),
  id: Type.Optional(
    Type.Number({ description: "Row id for get, or item/quest id for item/quest" }),
  ),
  where: Type.Optional(
    Type.Array(Type.String(), {
      description: "find: Field=Value terms, all must match (e.g. ['Effect=150', 'EffectMiscValue1=26353'])",
    }),
  ),
  limit: Type.Optional(Type.Number({ description: "find: maximum rows to print" })),
  json: Type.Optional(Type.Boolean({ description: "Machine-readable JSON output" })),
});

type Params = Static<typeof PARAMS>;

export default function wowDb2Extension(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "wow_db2",
    label: "WoW DB2",
    description:
      "Query the client's DB2 files (data/dbc/enUS/*.db2) - items, item effects, spells, " +
      "spell effects, quests, content tuning, specializations. Owned by this repository: " +
      "the reader is dev-tools/wowdb2 (layouts generated from TrinityCore's DB2Metadata.h " +
      "and DB2LoadInfo.h). Use it to answer client-data questions without writing a reader: " +
      "which item starts a quest, what a spell effect does, an item's name/quality/class.",
    parameters: PARAMS,
    exposure: "deferred",

    async execute(_toolCallId, params: Params, signal, onUpdate, ctx) {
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

      const result = await pi.exec(CLI, args, { signal, cwd: ctx.cwd });
      if (result.killed) throw new Error("wow_db2 was cancelled");
      const stdout = (result.stdout ?? "").trimEnd();
      const stderr = (result.stderr ?? "").trimEnd();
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
}
