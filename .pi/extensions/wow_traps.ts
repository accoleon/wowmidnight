/**
 * `wow_traps` - query the trap registry without reading the 58 KB narrative, for the pi coding agent.
 *
 * `tools/traps/registry.jsonl` is the machine form of `docs/traps.md`: one record per trap (a closed
 * `status`, the `##` section it lives in, the guard and test that enforce it, a one-line `why`). The
 * ONE implementation is `tools/traps/traps`; `docs/traps-index.md` is generated from the registry and
 * `tools/traps/tests/registry.mjs` is the validator (`run-all.sh` runs it, and `check`/`render` here
 * delegate to it rather than re-implementing its rules).
 *
 * Reading is token-priced: `list` is a compact table, `show <id>` pulls ONE record plus its section,
 * and `search`/`vocab` answer without prose. Exit 1 is a legitimate `check` answer (findings, not a
 * tool failure) and is returned, not thrown; 2 (usage / missing registry / missing validator) and 3
 * (render failed) throw. The vocabulary is `docs/traps.md` (narrative) and `docs/traps-index.md`.
 *
 * Ported from `.omp/tools/wow_traps.ts` (item 376). The argv builder is exported so the selftest can
 * pin it under plain `bun`, without the pi runtime.
 */
import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { type Static, Type } from "typebox";

const CLI = "tools/traps/traps";

const PARAMS = Type.Object({
  command: StringEnum(["list", "search", "show", "vocab", "check", "render"] as const, {
    description:
      "list: every trap, ranked by status then section · search: records matching a regex · " +
      "show: one record + its narrative section · vocab: the closed status enum/fields · " +
      "check: run the registry validator (exit 1 = findings) · render: regenerate docs/traps-index.md",
  }),
  id: Type.Optional(Type.String({ description: "show: the trap id (e.g. `symlink-copy-H`)" })),
  pattern: Type.Optional(
    Type.String({ description: "search: case-insensitive regex over the record fields" }),
  ),
  status: Type.Optional(
    Type.String({
      description: "list/search: comma-separated statuses (enforced, guard, advisory, obsolete)",
    }),
  ),
  anchor: Type.Optional(
    Type.String({ description: "list: only records whose section contains this text" }),
  ),
  fields: Type.Optional(
    Type.String({
      description: "list/search: comma-separated fields (id, anchor, status, guard, test, why, note; `all`)",
    }),
  ),
  width: Type.Optional(
    Type.Number({ description: "list/search: cap each cell at N characters (0 = no cap)" }),
  ),
  limit: Type.Optional(
    Type.Number({ description: "list/search: keep the first N records after ranking" }),
  ),
  noNarrative: Type.Optional(
    Type.Boolean({ description: "show: print the record only, not the section" }),
  ),
  json: Type.Optional(Type.Boolean({ description: "machine-readable output" })),
  root: Type.Optional(Type.String({ description: "repo root (default: cwd)" })),
});

export type TrapsParams = Static<typeof PARAMS>;

/** The structured request -> the ONE CLI's argv. Exported for the selftest. */
export function buildTrapsArgs(params: TrapsParams): string[] {
  const args: string[] = [params.command];
  if (params.json) args.push("--json");
  if (params.root) args.push("--root", params.root);
  const acceptsSelect = params.command === "list" || params.command === "search";
  const acceptsRender = acceptsSelect || params.command === "show";
  if (params.command === "show") {
    if (!params.id) throw new Error("wow_traps show: `id` is required");
    args.push(params.id);
    if (params.noNarrative) args.push("--no-narrative");
  }
  if (params.command === "search") {
    if (!params.pattern) throw new Error("wow_traps search: `pattern` is required");
    args.push(params.pattern);
  }
  if (acceptsSelect) {
    if (params.status) args.push("--status", params.status);
    if (params.limit !== undefined) args.push("--limit", String(params.limit));
  }
  if (params.command === "list" && params.anchor) args.push("--anchor", params.anchor);
  if (acceptsRender) {
    if (params.fields) args.push("--fields", params.fields);
    if (params.width !== undefined) args.push("--width", String(params.width));
  }
  return args;
}

export default function wowTrapsExtension(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "wow_traps",
    label: "WoW traps",
    description:
      "The trap registry - the machine form of `docs/traps.md` (58 KB of narrative you should not read " +
      "whole). ONE implementation: `tools/traps/traps` over `tools/traps/registry.jsonl`. Ops: `list` " +
      "(every trap ranked enforced > guard > advisory > obsolete, columns id/status/anchor/guard; " +
      "`--status` a comma-set, `--anchor` a section substring, `--limit`, `--json`) · `search <pattern>` " +
      "(regex over id/anchor/why/guard/test) · `show <id>` (ONE record plus its narrative section, sliced " +
      "out of `docs/traps.md` by the record's anchor; `noNarrative:true` drops the section) · `vocab` " +
      "(the closed status enum, what each status means, the fields) · `check` (run the registry validator: " +
      "drift/`enforced`-without-a-run-test/anchor↔section mismatches; exit 1 = findings) · `render` " +
      "(regenerate `docs/traps-index.md`). The status meanings: `enforced` = a guard AND a test in " +
      "run-all.sh; `guard` = a code path removes the hazard, no test yet; `advisory` = no in-repo signal, " +
      "prose only; `obsolete` = kept for the record. Reach for this before touching a subsystem whose " +
      "trap you would otherwise read out of the narrative.",
    parameters: PARAMS,
    exposure: "deferred",

    async execute(_toolCallId, params: TrapsParams, signal, onUpdate, ctx) {
      const args = buildTrapsArgs(params);

      const command = `traps ${args.join(" ")}`;
      onUpdate?.({
        content: [{ type: "text", text: command }],
        details: { phase: "query", command: params.command },
      });

      const result = await pi.exec(CLI, args, { signal, cwd: ctx.cwd });
      if (result.killed) throw new Error("traps was cancelled");
      const stdout = (result.stdout ?? "").trimEnd();
      const stderr = (result.stderr ?? "").trimEnd();
      const details = { command, exitCode: result.code, stdout, stderr };

      // Exit 1 is a legitimate answer: `check` found findings/drift and still printed the report.
      if (result.code === 0 || result.code === 1) {
        return {
          content: [
            { type: "text", text: stdout || (result.code === 1 ? "(findings; see stderr)" : "(no output)") },
          ],
          details: result.code === 1 ? { ...details, verdict: "findings" } : details,
        };
      }
      // 2 = usage / missing registry / missing validator; 3 = render failed. Neither is a usable answer.
      throw new Error(stderr || stdout || `${command} failed (exit ${result.code})`);
    },
  });
}
