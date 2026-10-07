/**
 * wow_roadmap - the roadmap item index, answered by the ONE implementation.
 *
 * `roadmap/items.sqlite` is the master: a three-table SQLite database (`items` content, `numbers` the
 * item number, `ordering` the per-region rank) and the ONLY roadmap artifact - no markdown copy of it
 * exists, so "show me the open items" is the *same table every time*. It is TOOL-ONLY: every change
 * goes through this CLI (`add`, `record`, `done`), never a hand-edit; `dump` prints the canonical JSONL.
 *
 * `tools/roadmap/roadmap` is the ONE implementation; this tool shells out to it, so the model, the
 * pre-commit gate and any script read the same answer. Reading is token-priced: `list` defaults to
 * `--brief` (the four short columns) and `--json` is a compact projection (`--json --fields all` is the
 * whole record), while `search <regex>` and `ids` answer "where is it" and "what exists" without prose.
 * `docs/roadmap-format.md` is the full vocabulary contract.
 *
 * Exit 1 is a legitimate answer from `check` (findings, not a tool failure) and is returned, not thrown.
 * Exit 2 (usage / master unreadable) throws.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const CLI = "tools/roadmap/roadmap";

// The commands whose output is a record projection (`--fields` / `--width`). `ids` is already the
// cheapest index and `--brief` applies only where a `delivered` column is dropped.
const PROJECTING: Record<string, true> = { list: true, search: true, show: true };
const BRIEFABLE: Record<string, true> = { list: true, search: true };

const factory: CustomToolFactory = (pi) => ({
  name: "wow_roadmap",
  label: "WoW roadmap",
  description:
    "The roadmap item index, from the ONE implementation (`tools/roadmap/roadmap`, master " +
    "`roadmap/items.sqlite`, a tool-only SQLite database). Ops: `list` (default: the actionable items - lifecycle open + partial - " +
    "ranked; the four short columns unless `brief:false`; `--all` adds parked/deferred, `--status` any " +
    "lifecycle subset, `--limit`, `--json`) · `search <pattern>` (regex over key/id/what/delivered/" +
    "artifact, across every record, so a delivered item is findable) · `ids` (key, id, lifecycle - one " +
    "line each, the cheapest complete index) · `show <key>` (one record) · `add` (mint an item: " +
    "`--num`, `--qualifier`, `--lifecycle`, `--verified`, `--note`, `--what`, `--rank`, `--date`, " +
    "`--artifact`, `--pointer`; the one create verb) · `done <key> " +
    "--evidence \"verbatim excerpt\" [--date YYYY-MM-DD] [--artifact \"patch 0253\"] [--verified yes]` " +
    "(marks an item delivered: the row leaves the open index and joins the delivered index; " +
    "--evidence is required) · `record <key> [--lifecycle …] [--verified …] " +
    "[--note …] [--evidence …] [--append-evidence …] [--qualifier …] [--what …] [--artifact …] [--rank N] " +
    "[--date …] [--commit]` (edit ONE existing record's named fields by key; " +
    "no --evidence required) · `import [file]` (rebuild the master from canonical JSONL - migration/" +
    "recovery) · `dump` (the master as canonical JSONL) · `check` (validate the master; exit 1 = " +
    "findings) · `next-id` · `stats`. " +
    "Output control: `fields` projection (`all` = the default set), " +
    "`width`/`full` cell cap; `json` is a compact projection unless `fields:\"all\"`. Vocabulary " +
    "(lifecycle enum, verified flag, columns) is `docs/roadmap-format.md`; the enums are closed, so an " +
    "item can never take a new free-text status; `vocab` prints them, so the doc is the rationale.",
  loadMode: "discoverable",
  parameters: pi.zod.object({
    command: pi.zod
      .enum([
        "list", "search", "ids", "show", "add", "done", "record", "import", "dump", "check",
        "next-id", "stats", "vocab", "setup-git",
      ])
      .describe(
        "list: the ranked actionable items (open + partial) · search: a regex over every record · " +
          "ids: key/id/lifecycle, one line per record · show: one record by key/id/number · " +
          "add: mint a new item (the one create verb) · " +
          "done: retire an item (needs --evidence) · record: edit ONE existing record's fields by key · " +
          "import: rebuild the master from canonical JSONL · dump: the master as canonical JSONL · " +
          "check: validate the master (exit 1 = findings) · next-id · stats · vocab: the closed " +
          "lifecycle/verified enums, record fields and table columns as data · setup-git: install the " +
          "diff.sqlite.textconv git driver",
      ),
    key: pi.zod
      .string()
      .optional()
      .describe("show/done: the item key (`234-first-half`), id, or number. Ambiguous ids print the keys."),
    pattern: pi.zod
      .string()
      .optional()
      .describe("search: case-insensitive regex over key/id/what/delivered/artifact (all regions)"),
    status: pi.zod
      .string()
      .optional()
      .describe(
        "list/search/ids: comma-separated lifecycles - open, partial, blocked, parked, deferred, " +
          "delivered, closed, gap (overrides the default open + partial)",
      ),
    all: pi.zod.boolean().optional().describe("list/search: every non-delivered item (adds parked + deferred)"),
    part: pi.zod
      .enum(["open", "deferred", "done", "all"])
      .optional()
      .describe("list/search: restrict to one region (default all)"),
    limit: pi.zod.number().optional().describe("list/search/ids: keep the first N after ranking"),
    brief: pi.zod
      .boolean()
      .optional()
      .describe(
        "list/search: the four short columns (#, status, what, L) - already the default here, the " +
          "token-cheap view; `false` prints the full cells",
      ),
    fields: pi.zod
      .string()
      .optional()
      .describe(
        "list/search/show: comma-separated columns to project (`id,status,what,delivered,L`; `all` = the " +
          "default set). A bad name is a usage error",
      ),
    width: pi.zod.number().optional().describe("list/search/show: cap each cell at N characters (0 = no cap)"),
    full: pi.zod.boolean().optional().describe("list/search/show: no cell cap (same as width 0)"),
    quiet: pi.zod.boolean().optional().describe("check: drop the warning block (findings still print)"),
    evidence: pi.zod
      .string()
      .optional()
      .describe(
        "done: the verbatim excerpt of what shipped - required; " +
          "record: replaces `delivered` with this excerpt",
      ),
    date: pi.zod.string().optional().describe("done/record: YYYY-MM-DD (done defaults to today)"),
    artifact: pi.zod
      .string()
      .optional()
      .describe("done/record: patch / branch / slice / SQL file that carries it"),
    verified: pi.zod
      .enum(["yes", "no", "n/a"])
      .optional()
      .describe("done/record: the orthogonal verification flag; `yes` prints a `v` after the lifecycle"),
    note: pi.zod.string().optional().describe("done/record: short status qualifier shown beside the lifecycle"),
    lifecycle: pi.zod
      .enum(["open", "partial", "blocked", "parked", "deferred", "delivered", "closed", "gap"])
      .optional()
      .describe("record: set the lifecycle (the enum is closed - never a free-text status)"),
    appendEvidence: pi.zod
      .string()
      .optional()
      .describe("record: append this excerpt to `delivered`, joined with '; ' (not with `evidence`)"),
    clearEvidence: pi.zod.boolean().optional().describe("record: empty `delivered`"),
    qualifier: pi.zod.string().optional().describe("record: set the parenthetical part of the id"),
    what: pi.zod.string().optional().describe("record: set what is left to do"),
    rank: pi.zod.number().optional().describe("record: set the rank within the region"),
    num: pi.zod.number().optional().describe("add: the item number (default: next-id)"),
    source: pi.zod
      .string()
      .optional()
      .describe("import: the canonical JSONL file to read (default: stdin)"),
    clearNote: pi.zod.boolean().optional().describe("record: drop the status qualifier"),
    commit: pi.zod
      .boolean()
      .optional()
      .describe("record: commit `roadmap/`"),
    pointer: pi.zod
      .string()
      .optional()
      .describe("done/record: L<n> / D<n> / — into the frozen verbatim archive"),
    json: pi.zod.boolean().optional().describe("machine-readable output"),
    root: pi.zod.string().optional().describe("repo root (default: cwd)"),
  }),

  async execute(toolCallId, params, onUpdate, _ctx, signal) {
    const args: string[] = [params.command];
    if (params.json) args.push("--json");
    if (params.root) args.push("--root", params.root);
    // Reading commands share the output controls; the model gets the cheap view unless it asks.
    if (PROJECTING[params.command] === true) {
      if (params.fields) args.push("--fields", params.fields);
      else if (params.brief !== false && BRIEFABLE[params.command] === true) args.push("--brief");
      if (params.full) args.push("--full");
      else if (params.width !== undefined) args.push("--width", String(params.width));
    }
    switch (params.command) {
      case "list":
        if (params.status) args.push("--status", params.status);
        if (params.all) args.push("--all");
        if (params.part) args.push("--part", params.part);
        if (params.limit !== undefined) args.push("--limit", String(params.limit));
        break;
      case "search":
        if (!params.pattern) throw new Error("wow_roadmap search: `pattern` is required");
        args.push(params.pattern);
        if (params.status) args.push("--status", params.status);
        if (params.all) args.push("--all");
        if (params.part) args.push("--part", params.part);
        if (params.limit !== undefined) args.push("--limit", String(params.limit));
        break;
      case "ids":
        if (params.status) args.push("--status", params.status);
        if (params.all) args.push("--all");
        if (params.part) args.push("--part", params.part);
        if (params.limit !== undefined) args.push("--limit", String(params.limit));
        break;
      case "show":
      case "done":
      case "record":
        if (!params.key) throw new Error(`wow_roadmap ${params.command}: \`key\` is required`);
        args.push(params.key);
        break;
      case "import":
        args.push(params.source && params.source !== "-" ? params.source : "-");
        break;
      case "check":
        if (params.quiet) args.push("--quiet");
        break;
    }
    if (params.command === "add") {
      if (params.num !== undefined) args.push("--num", String(params.num));
      if (params.qualifier) args.push("--qualifier", params.qualifier);
      if (params.lifecycle) args.push("--lifecycle", params.lifecycle);
      if (params.verified) args.push("--verified", params.verified);
      if (params.note) args.push("--note", params.note);
      if (params.what) args.push("--what", params.what);
      if (params.evidence) args.push("--evidence", params.evidence);
      if (params.artifact) args.push("--artifact", params.artifact);
      if (params.pointer) args.push("--pointer", params.pointer);
      if (params.rank !== undefined) args.push("--rank", String(params.rank));
      if (params.date) args.push("--date", params.date);
      if (params.commit) args.push("--commit");
    }
    if (params.command === "done") {
      if (!params.evidence) throw new Error("wow_roadmap done: `evidence` is required");
      args.push("--evidence", params.evidence);
      if (params.date) args.push("--date", params.date);
      if (params.artifact) args.push("--artifact", params.artifact);
      if (params.verified) args.push("--verified", params.verified);
      if (params.note) args.push("--note", params.note);
      if (params.pointer) args.push("--pointer", params.pointer);
    }
    if (params.command === "record") {
      if (params.lifecycle) args.push("--lifecycle", params.lifecycle);
      if (params.verified) args.push("--verified", params.verified);
      if (params.note) args.push("--note", params.note);
      if (params.clearNote) args.push("--clear-note");
      if (params.evidence) args.push("--evidence", params.evidence);
      if (params.appendEvidence) args.push("--append-evidence", params.appendEvidence);
      if (params.clearEvidence) args.push("--clear-evidence");
      if (params.qualifier) args.push("--qualifier", params.qualifier);
      if (params.what) args.push("--what", params.what);
      if (params.artifact) args.push("--artifact", params.artifact);
      if (params.rank !== undefined) args.push("--rank", String(params.rank));
      if (params.pointer) args.push("--pointer", params.pointer);
      if (params.date) args.push("--date", params.date);
      if (params.commit) args.push("--commit");
    }
    const command = `roadmap ${args.join(" ")}`;
    onUpdate?.({
      content: [{ type: "text", text: command }],
      details: { phase: "query", command: params.command },
    });

    const result = await pi.exec(CLI, args, { signal, cwd: pi.cwd });
    if (result.killed) throw new Error("roadmap was cancelled");
    const stdout = (result.stdout ?? "").trimEnd();
    const stderr = (result.stderr ?? "").trimEnd();
    const details = { command, exitCode: result.code, stdout, stderr };

    // Exit 1 is a legitimate answer: `check` found findings and still printed the report.
    if (result.code === 0 || result.code === 1) {
      return {
        content: [{ type: "text", text: stdout || (result.code === 1 ? "(findings; see stderr)" : "(no output)") }],
        details: result.code === 1 ? { ...details, verdict: "findings" } : details,
      };
    }
    // 2 = usage or the master is unreadable. Not a usable answer.
    throw new Error(stderr || stdout || `${command} failed (exit ${result.code})`);
  },
});

export default factory;
