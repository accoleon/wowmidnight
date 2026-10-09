/**
 * Shared plumbing for the two roadmap extensions:
 *   - `.pi/extensions/roadmap.ts`     — the `/roadmap` command (human view);
 *   - `.pi/extensions/wow_roadmap.ts` — the `wow_roadmap` model tool.
 *
 * `tools/roadmap/roadmap` is the ONE implementation (master `roadmap/items.sqlite`, tool-only;
 * `docs/roadmap-format.md`). This module owns no roadmap rule — it only locates that CLI and turns
 * a structured request into its argv, so the command, the tool, the pre-commit gate and any script
 * read the same answer.
 *
 * It depends on Node built-ins only. The command selftest (`tests/roadmap.ts`) imports it under
 * plain `bun`, without the pi runtime's module aliases, so the pure argv builder stays testable.
 */
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";

/** The ONE implementation of the roadmap rules. */
export const CLI = "tools/roadmap/roadmap";

// The CLI's subcommands; anything else that is not a flag is read as `show <key>`.
export const COMMANDS: Record<string, true> = {
  list: true,
  search: true,
  ids: true,
  show: true,
  add: true,
  done: true,
  record: true,
  import: true,
  dump: true,
  check: true,
  "next-id": true,
  stats: true,
  vocab: true,
  "setup-git": true,
};

// The commands whose output is a record projection (`--fields` / `--width`). `ids` is already the
// cheapest index and `--brief` applies only where a `delivered` column is dropped.
export const PROJECTING: Record<string, true> = { list: true, search: true, show: true };
export const BRIEFABLE: Record<string, true> = { list: true, search: true };

/**
 * Locate `tools/roadmap/roadmap` from `cwd`, walking up to the filesystem root so a session started
 * in a subdirectory still finds the repo's CLI. When nothing is found the `cwd`-relative path is
 * returned, so the exec failure names the expected location.
 */
export function findCli(cwd: string): string {
  let dir = cwd;
  for (;;) {
    const candidate = join(dir, CLI);
    if (existsSync(candidate)) return candidate;
    const parent = dirname(dir);
    if (parent === dir) return join(cwd, CLI);
    dir = parent;
  }
}

/** A structured roadmap request, matching the schema the `wow_roadmap` tool declares. */
export interface RoadmapParams {
  command: string;
  key?: string;
  pattern?: string;
  status?: string;
  all?: boolean;
  part?: "open" | "deferred" | "done" | "all";
  limit?: number;
  brief?: boolean;
  fields?: string;
  width?: number;
  full?: boolean;
  quiet?: boolean;
  evidence?: string;
  date?: string;
  artifact?: string;
  verified?: "yes" | "no" | "n/a";
  note?: string;
  lifecycle?: string;
  appendEvidence?: string;
  clearEvidence?: boolean;
  qualifier?: string;
  what?: string;
  priority?: number;
  dependsOn?: string;
  noDependsOn?: string;
  num?: number;
  source?: string;
  clearNote?: boolean;
  commit?: boolean;
  pointer?: string;
  json?: boolean;
  root?: string;
}

/**
 * Turn a structured request into the CLI's argv. The required-field checks live here so the model
 * tool and any future caller reject the same inputs with the same message (ported verbatim from the
 * omp `wow_roadmap` device). Throws when `search`/`show`/`done`/`record` lack their required field.
 */
export function buildRoadmapArgs(params: RoadmapParams): string[] {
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
    if (params.priority !== undefined) args.push("--priority", String(params.priority));
    if (params.dependsOn) args.push("--depends-on", params.dependsOn);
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
    if (params.priority !== undefined) args.push("--priority", String(params.priority));
    if (params.dependsOn) args.push("--depends-on", params.dependsOn);
    if (params.noDependsOn) args.push("--no-depends-on", params.noDependsOn);
    if (params.pointer) args.push("--pointer", params.pointer);
    if (params.date) args.push("--date", params.date);
    if (params.commit) args.push("--commit");
  }
  return args;
}
