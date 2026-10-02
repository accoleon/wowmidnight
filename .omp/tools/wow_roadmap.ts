/**
 * wow_roadmap - the roadmap item index, answered by the ONE implementation.
 *
 * `ROADMAP.md` and `ROADMAP-done.md` are no longer the record. `roadmap/items.jsonl` is the master
 * (one JSON record per item: a closed `lifecycle` enum, an orthogonal `verified` flag, an explicit
 * `rank`), and only the sentinel-marked regions of the two markdown files are generated from it. That
 * exists so the answer to "show me the open items" is the *same table every time*: before it, 68 rows
 * carried 22 free-text status spellings, the id column held annotations and duplicates, six rows broke
 * their own table with an unescaped `|`, and 36 rows were already delivered but still in the open index.
 *
 * `tools/roadmap/roadmap` is the ONE implementation (`list`, `show`, `done`, `check`, `render`,
 * `next-id`, `stats`); this tool shells out to it, so the model, a `check` in CI and any script read the
 * same answer. Two slices of live usage: `list` for "what is open, ranked" (default: actionable =
 * open + partial, in `rank` order), and `done <key> --evidence "…"` to retire an item - which removes
 * the row from the open index and appends the delivered record in one operation, then re-renders and
 * re-checks. `docs/roadmap-format.md` is the full vocabulary contract.
 *
 * Exit 1 is a legitimate answer from `check` (findings, not a tool failure) and is returned, not thrown.
 * Exit 2 (usage / master unreadable) and 3 (a sentinel region is missing) throw.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const CLI = "tools/roadmap/roadmap";

const factory: CustomToolFactory = (pi) => ({
  name: "wow_roadmap",
  label: "WoW roadmap",
  description:
    "The roadmap item index, from the ONE implementation (`tools/roadmap/roadmap`, master " +
    "`roadmap/items.jsonl`). Ops: `list` (default: the actionable items - lifecycle open + partial - " +
    "ranked, printed as the fixed 5-column table; `--all` adds parked/deferred, `--status` takes any " +
    "lifecycle subset, `--limit`, `--json`) · `show <key>` (one record, all fields) · `done <key> " +
    "--evidence \"verbatim excerpt\" [--date YYYY-MM-DD] [--artifact \"patch 0253\"] [--verified yes]` " +
    "(marks an item delivered: the row leaves the open index and joins the delivered index, then the " +
    "regions re-render and re-check; --evidence is required) · `check` (validate the master AND that the " +
    "generated regions match it; exit 1 = findings) · `render` (rewrite the sentinel regions; `--check` " +
    "verifies only) · `next-id` · `stats`. Vocabulary (lifecycle enum, verified flag, columns) is " +
    "`docs/roadmap-format.md`; the enums are closed, so an item can never take a new free-text status.",
  loadMode: "discoverable",
  parameters: pi.zod.object({
    command: pi.zod
      .enum(["list", "show", "done", "check", "render", "next-id", "stats"])
      .describe(
        "list: the ranked actionable items (open + partial) · show: one record by key/id/number · " +
          "done: retire an item (needs --evidence) · check: validate master + regions (exit 1 = findings) · " +
          "render: regenerate the regions from the master · next-id · stats",
      ),
    key: pi.zod
      .string()
      .optional()
      .describe("show/done: the item key (`234-first-half`), id, or number. Ambiguous ids print the keys."),
    status: pi.zod
      .string()
      .optional()
      .describe(
        "list: comma-separated lifecycles to include - open, partial, blocked, parked, deferred, " +
          "delivered, closed, gap (overrides the default open + partial)",
      ),
    all: pi.zod.boolean().optional().describe("list: every non-delivered item (adds parked + deferred)"),
    part: pi.zod
      .enum(["open", "deferred", "done", "all"])
      .optional()
      .describe("list: restrict to one region (default all)"),
    limit: pi.zod.number().optional().describe("list: keep the first N after ranking"),
    evidence: pi.zod
      .string()
      .optional()
      .describe("done: the verbatim excerpt of what shipped - required, it is what ROADMAP-done.md records"),
    date: pi.zod.string().optional().describe("done: YYYY-MM-DD (default: today)"),
    artifact: pi.zod.string().optional().describe("done: patch / branch / slice / SQL file that carries it"),
    verified: pi.zod
      .enum(["yes", "no", "n/a"])
      .optional()
      .describe("done: the orthogonal verification flag; `yes` renders a `v` after the lifecycle"),
    note: pi.zod.string().optional().describe("done: short status qualifier rendered beside the lifecycle"),
    pointer: pi.zod.string().optional().describe("done: L<n> into the frozen verbatim archive"),
    json: pi.zod.boolean().optional().describe("machine-readable output"),
    root: pi.zod.string().optional().describe("repo root (default: cwd)"),
  }),

  async execute(toolCallId, params, onUpdate, _ctx, signal) {
    const args: string[] = [params.command];
    if (params.json) args.push("--json");
    if (params.root) args.push("--root", params.root);
    switch (params.command) {
      case "list":
        if (params.status) args.push("--status", params.status);
        if (params.all) args.push("--all");
        if (params.part) args.push("--part", params.part);
        if (params.limit !== undefined) args.push("--limit", String(params.limit));
        break;
      case "show":
      case "done":
        if (!params.key) throw new Error(`wow_roadmap ${params.command}: \`key\` is required`);
        args.push(params.key);
        break;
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
    if (params.command === "render" && params.json) args.push("--check");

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
    // 2 = usage or the master is unreadable; 3 = a sentinel region is missing. Neither is a usable answer.
    throw new Error(stderr || stdout || `${command} failed (exit ${result.code})`);
  },
});

export default factory;
