/**
 * `wow_roadmap` — the roadmap item index, answered by the ONE implementation, as a model tool.
 *
 * `roadmap/items.sqlite` is the master: a SQLite database (`items` keyed by the item number, with a 1..5
 * priority; `item_deps` the waits-on relation) and the ONLY roadmap artifact - no markdown copy of it
 * exists, so "show me the open items" is the *same table every time*. It is TOOL-ONLY: every change
 * goes through this CLI (`add`, `record`, `done`), never a hand-edit; `dump` prints the canonical JSONL.
 *
 * `tools/roadmap/roadmap` is the ONE implementation; this tool shells out to it (through the shared
 * `lib/roadmap-cli.ts` argv builder), so the model, the `/roadmap` command, the pre-commit gate and
 * any script read the same answer. Reading is token-priced: `list` defaults to `--brief` (the four
 * short columns) and `--json` is a compact projection (`--json --fields all` is the whole record),
 * while `search <regex>` and `ids` answer "where is it" and "what exists" without prose.
 * `docs/roadmap-format.md` is the full vocabulary contract.
 *
 * Ported from `.omp/tools/wow_roadmap.ts`. Exit 1 is a legitimate answer from `check` (findings, not a
 * tool failure) and is returned, not thrown. Exit 2 (usage / master unreadable) throws.
 *
 * Exposure: `deferred` below keeps this tool's schema out of every prompt (matching omp's
 * `loadMode: "discoverable"`); the model reaches it through the built-in `tool_search`, which
 * `.pi/settings.json` activates with `"defaultTools": ["+tool_search"]`. Set `exposure: "direct"`
 * to declare it in every request instead (callable without a search, at the schema's token cost).
 */
import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { type Static, Type } from "typebox";
import { CLI, buildRoadmapArgs, findCli, type RoadmapParams } from "./lib/roadmap-cli.ts";

const PARAMS = Type.Object({
  command: StringEnum(
    [
      "list",
      "search",
      "ids",
      "show",
      "add",
      "done",
      "record",
      "import",
      "dump",
      "check",
      "next-id",
      "stats",
      "vocab",
      "setup-git",
    ] as const,
    {
      description:
        "list: the actionable items (open + partial) by priority · search: a regex over every record · " +
        "ids: num/lifecycle/priority, one line per record · show: one record by number (or legacy alias) · " +
        "add: mint a new item (the one create verb) · " +
        "done: retire an item (needs --evidence) · record: edit ONE existing record's fields by number · " +
        "import: rebuild the master from canonical JSONL · dump: the master as canonical JSONL · " +
        "check: validate the master (exit 1 = findings) · next-id · stats · vocab: the closed " +
        "lifecycle/verified enums, record fields and table columns as data · setup-git: install the " +
        "diff.sqlite.textconv git driver",
    },
  ),
  key: Type.Optional(
    Type.String({
      description: "show/done: the item key (`234-first-half`), id, or number. Ambiguous ids print the keys.",
    }),
  ),
  pattern: Type.Optional(
    Type.String({
      description: "search: case-insensitive regex over key/id/what/delivered/artifact (all regions)",
    }),
  ),
  status: Type.Optional(
    Type.String({
      description:
        "list/search/ids: comma-separated lifecycles - open, partial, blocked, parked, deferred, " +
        "delivered, closed, gap (overrides the default open + partial)",
    }),
  ),
  all: Type.Optional(Type.Boolean({ description: "list/search: every non-delivered item (adds parked + deferred)" })),
  part: Type.Optional(
    StringEnum(["open", "deferred", "done", "all"] as const, {
      description: "list/search: restrict to one region (default all)",
    }),
  ),
  limit: Type.Optional(Type.Number({ description: "list/search/ids: keep the first N after ordering" })),
  brief: Type.Optional(
    Type.Boolean({
      description:
        "list/search: the four short columns (#, status, what, L) - already the default here, the " +
        "token-cheap view; `false` prints the full cells",
    }),
  ),
  fields: Type.Optional(
    Type.String({
      description:
        "list/search/show: comma-separated columns to project (`id,status,what,delivered,L`; `all` = the " +
        "default set). A bad name is a usage error",
    }),
  ),
  width: Type.Optional(Type.Number({ description: "list/search/show: cap each cell at N characters (0 = no cap)" })),
  full: Type.Optional(Type.Boolean({ description: "list/search/show: no cell cap (same as width 0)" })),
  quiet: Type.Optional(Type.Boolean({ description: "check: drop the warning block (findings still print)" })),
  evidence: Type.Optional(
    Type.String({
      description:
        "done: the verbatim excerpt of what shipped - required; " +
        "record: replaces `delivered` with this excerpt",
    }),
  ),
  date: Type.Optional(Type.String({ description: "done/record: YYYY-MM-DD (done defaults to today)" })),
  artifact: Type.Optional(
    Type.String({ description: "done/record: patch / branch / slice / SQL file that carries it" }),
  ),
  verified: Type.Optional(
    StringEnum(["yes", "no", "n/a"] as const, {
      description: "done/record: the orthogonal verification flag; `yes` prints a `v` after the lifecycle",
    }),
  ),
  note: Type.Optional(
    Type.String({ description: "done/record: short status qualifier shown beside the lifecycle" }),
  ),
  lifecycle: Type.Optional(
    StringEnum(
      ["open", "partial", "blocked", "parked", "deferred", "delivered", "closed", "gap"] as const,
      { description: "record: set the lifecycle (the enum is closed - never a free-text status)" },
    ),
  ),
  appendEvidence: Type.Optional(
    Type.String({
      description: "record: append this excerpt to `delivered`, joined with '; ' (not with `evidence`)",
    }),
  ),
  clearEvidence: Type.Optional(Type.Boolean({ description: "record: empty `delivered`" })),
  qualifier: Type.Optional(Type.String({ description: "add/record: a short descriptor of the item" })),
  what: Type.Optional(Type.String({ description: "record: set what is left to do" })),
  priority: Type.Optional(Type.Number({ description: "add/record: 1 (highest) .. 5; list order is priority, ready before waiting, num" })),
  dependsOn: Type.Optional(Type.String({ description: "add/record: item numbers this one waits on, e.g. \"12,40\" (record adds to the set)" })),
  noDependsOn: Type.Optional(Type.String({ description: "record: item numbers to drop from the waits-on set" })),
  num: Type.Optional(Type.Number({ description: "add: the item number (default: next-id)" })),
  source: Type.Optional(
    Type.String({ description: "import: the canonical JSONL file to read (default: stdin)" }),
  ),
  clearNote: Type.Optional(Type.Boolean({ description: "record: drop the status qualifier" })),
  commit: Type.Optional(Type.Boolean({ description: "record: commit `roadmap/`" })),
  pointer: Type.Optional(
    Type.String({ description: "done/record: L<n> / D<n> / — into the frozen verbatim archive" }),
  ),
  json: Type.Optional(Type.Boolean({ description: "machine-readable output" })),
  root: Type.Optional(Type.String({ description: "repo root (default: cwd)" })),
});

type Params = Static<typeof PARAMS>;

interface RoadmapDetails {
  command: string;
  /** Set on the streamed progress update, absent from the final result. */
  phase?: "query";
  exitCode?: number;
  stdout?: string;
  stderr?: string;
  verdict?: "findings";
}

export default function wowRoadmapExtension(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "wow_roadmap",
    label: "WoW roadmap",
    description:
      "The roadmap item index, from the ONE implementation (`tools/roadmap/roadmap`, master " +
      "`roadmap/items.sqlite`, a tool-only SQLite database). Ops: `list` (default: the actionable items - lifecycle open + partial - " +
      "by priority (1 first, ready before waiting, then num); the four short columns unless `brief:false`; `--all` adds parked/deferred, `--status` any " +
      "lifecycle subset, `--limit`, `--json`) · `search <pattern>` (regex over id/aliases/qualifier/what/delivered/" +
      "artifact, across every record, so a delivered item is findable) · `ids` (num, lifecycle, priority - one " +
      "line each, the cheapest complete index) · `show <num>` (one record) · `add` (mint an item: " +
      "`--num`, `--qualifier`, `--lifecycle`, `--verified`, `--note`, `--what`, `--priority`, `--depends-on`, `--date`, " +
      "`--artifact`, `--pointer`; the one create verb) · `done <num> " +
      "--evidence \"verbatim excerpt\" [--date YYYY-MM-DD] [--artifact \"patch 0253\"] [--verified yes]` " +
      "(marks an item delivered: the row leaves the open index and joins the delivered index; " +
      "--evidence is required) · `record <num> [--lifecycle …] [--verified …] " +
      "[--note …] [--evidence …] [--append-evidence …] [--qualifier …] [--what …] [--artifact …] [--priority 1-5] [--depends-on N,M] [--no-depends-on N] " +
      "[--date …] [--commit]` (edit ONE existing record's named fields by number; a lifecycle change never needs an ordering flag; " +
      "no --evidence required) · `import [file]` (rebuild the master from canonical JSONL - migration/" +
      "recovery) · `dump` (the master as canonical JSONL) · `check` (validate the master; exit 1 = " +
      "findings) · `next-id` · `stats`. " +
      "Output control: `fields` projection (`all` = the default set), " +
      "`width`/`full` cell cap; `json` is a compact projection unless `fields:\"all\"`. Vocabulary " +
      "(lifecycle enum, verified flag, columns) is `docs/roadmap-format.md`; the enums are closed, so an " +
      "item can never take a new free-text status; `vocab` prints them, so the doc is the rationale.",
    parameters: PARAMS,
    // See the file header: `deferred` keeps the schema out of every prompt and is reached through
    // the built-in `tool_search` (activated in `.pi/settings.json`), matching omp's on-demand load.
    exposure: "deferred",

    async execute(_toolCallId, params: Params, signal, onUpdate, ctx) {
      const args = buildRoadmapArgs(params as RoadmapParams);
      const command = `roadmap ${args.join(" ")}`;
      onUpdate?.({
        content: [{ type: "text", text: command }],
        details: { phase: "query", command: params.command },
      });

      const cli = findCli(ctx.cwd);
      const result = await pi.exec(cli, args, { signal, cwd: ctx.cwd });
      if (result.killed) throw new Error("roadmap was cancelled");
      const stdout = (result.stdout ?? "").trimEnd();
      const stderr = (result.stderr ?? "").trimEnd();
      const details: RoadmapDetails = { command, exitCode: result.code, stdout, stderr };

      // Exit 1 is a legitimate answer: `check` found findings and still printed the report.
      if (result.code === 0 || result.code === 1) {
        return {
          content: [
            { type: "text", text: stdout || (result.code === 1 ? "(findings; see stderr)" : "(no output)") },
          ],
          details: result.code === 1 ? { ...details, verdict: "findings" as const } : details,
        };
      }
      // 2 = usage or the master is unreadable. Not a usable answer.
      throw new Error(stderr || stdout || `${command} failed (exit ${result.code})`);
    },
  });
}
