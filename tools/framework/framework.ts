#!/usr/bin/env bun
/**
 * framework - the framework hand-off workflow from a plain shell: one command per concern verb.
 *
 *   tools/framework/framework integration report|check|integrate [--branches a,b] [--diagnostics] [--item N[,M]|none]
 *   tools/framework/framework promotion   report|check|promote   [--diagnostics] [--item N[,M]|none]
 *   tools/framework/framework prune       report|prune           [--branches a,b]
 *   tools/framework/framework cores       status|pull|mine       [--core NAME] [--since SHA] [--stat]
 *   tools/framework/framework hold <slice> --item N [--reason "..."]
 *   tools/framework/framework land <worktree-name> --item N --evidence "..." [--what ...] [--lifecycle ...]
 *
 * `land` is the main session's landing of an isolate worktree, under the landing lock: merge --no-ff
 * work/<name> into main, `isolate remove <name>`, `roadmap done N` (or `record N --lifecycle L`), one
 * output line, stopping at the first failure with the steps already run named (`lib/land.ts`).
 *
 * A host, not an implementation: it runs the same concern modules `wow_framework` runs
 * (`tools/framework/lib/*.ts`, whose gates are `framework/lib/guards.mjs`), with a real process
 * runner in place of the harness. `integrate` and `promote` change the live surface and are the main
 * session's (the Claude Code permission rules ask before them).
 * `integrate`/`promote` need `--item` (item 602): the roadmap items they land go integrating -> integrated /
 * promoting -> delivered, or verifying for an item with an auto plan (`roadmap transit`, item 611), so other
 * sessions see the landing in flight and cannot start it twice; a failure puts the items back where they were. `--item none` lands without touching the roadmap.
 * Exit: 0 ok, 1 the concern reported an error, 2 usage (or the roadmap refused: an item already in transit).
 */
import { z } from "zod";

import coresConcern, { OPS as CORES_OPS } from "./lib/wow_update_third_party_cores.ts";
import integrationConcern, { OPS as INTEGRATION_OPS } from "./lib/wow_integration.ts";
import promotionConcern, { OPS as PROMOTION_OPS } from "./lib/wow_promotion.ts";
import pruneConcern, { OPS as PRUNE_OPS } from "./lib/wow_prune_slices.ts";
import { boundedOut } from "../lib/bounded-out.ts";
import { land, parseLandArgs } from "./lib/land.ts";
import { hold, parseHoldArgs } from "./lib/hold.ts";
import { parseSquashArgs, squash } from "./lib/squash.ts";

const ROOT = new URL("../..", import.meta.url).pathname.replace(/\/$/, "");

const CONCERNS: Record<string, { ops: readonly string[]; tool: (pi: any) => any }> = {
  integration: { ops: INTEGRATION_OPS, tool: integrationConcern },
  promotion: { ops: PROMOTION_OPS, tool: promotionConcern },
  prune: { ops: PRUNE_OPS, tool: pruneConcern },
  cores: { ops: CORES_OPS, tool: coresConcern },
};

/** The harness surface the concerns use: `exec`, `cwd`, `zod`. */
export const host = {
  cwd: ROOT,
  zod: z,
  async exec(cmd: string, args: string[], opts: { cwd?: string; signal?: AbortSignal } = {}) {
    const p = Bun.spawn([cmd, ...args], { cwd: opts.cwd ?? ROOT, stdout: "pipe", stderr: "pipe", signal: opts.signal });
    const [stdout, stderr, code] = await Promise.all([new Response(p.stdout).text(), new Response(p.stderr).text(), p.exited]);
    return { code, stdout, stderr, killed: p.signalCode !== null };
  },
};

const ROADMAP = `${ROOT}/tools/roadmap/roadmap`;
const TRANSIT: Record<string, string> = { integrate: "integrating", promote: "promoting" };

/** `roadmap transit …`; its own output is passed through (the item lines are short). */
function transit(args: string[]): number {
  const p = Bun.spawnSync([process.env.WOW_ROADMAP_CMD ?? ROADMAP, "transit", ...args], { cwd: ROOT, stdout: "inherit", stderr: "inherit" });
  return p.exitCode ?? 1;
}

function usage(code: number): never {
  const text = (code ? console.error : console.log);
  text([...Object.entries(CONCERNS).map(([k, c]) => `  tools/framework/framework ${k} ${c.ops.join("|")}`),
    `  tools/framework/framework squash <slice> --into <slice> --message "..." [--base REV] [--rename old=new]...`,
    `  tools/framework/framework hold <slice> --item N [--reason "..."]`,
    `  tools/framework/framework land <worktree-name> --item N --evidence "..." [--what ...] [--lifecycle ...]`].join("\n"));
  process.exit(code);
}

async function main(argv: string[]): Promise<number> {
  if (argv[0] === "-h" || argv[0] === "--help") usage(0);
  if (argv[0] === "land") return landMain(argv.slice(1));
  if (argv[0] === "hold") return holdMain(argv.slice(1));
  if (argv[0] === "squash") return squashMain(argv.slice(1));
  const [concern, verb, ...rest] = argv;
  const c = CONCERNS[concern ?? ""];
  if (!c || !verb || !c.ops.includes(verb)) usage(2);
  const params: Record<string, unknown> = { op: verb };
  let items = "";
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i];
    if (a === "--diagnostics") params.diagnostics = true;
    else if (a === "--core") params.core = rest[++i];
    else if (a === "--since") params.since = rest[++i];
    else if (a === "--stat") params.stat = true;
    else if (a === "--branches") params.branches = String(rest[++i]).split(",").filter(Boolean);
    else if (a === "--idle-hours") {
      params.idle_hours = Number(rest[++i]);
      if (!((params.idle_hours as number) >= 0)) usage(2);
    }
    else if (a === "--item") items = String(rest[++i] ?? "");
    else usage(2);
  }
  const stage = TRANSIT[verb];
  if (stage && !items) {
    console.error(`framework ${concern} ${verb}: --item N[,M] is required (the roadmap items it lands; --item none for none)`);
    return 2;
  }
  const held = stage && items !== "none" ? items : "";
  if (held && transit(["begin", held, "--to", stage, "--pid", String(process.pid)]) !== 0) return 2;
  const tool = c.tool(host);
  let res: any;
  try {
    res = await tool.execute("cli", params, undefined, undefined, undefined);
  } catch (err) {
    if (held) transit(["end", held, "--fail"]);
    throw err;
  }
  const text = (res?.content ?? []).map((p: { text?: string }) => p.text ?? "").join("\n");
  const code = res?.isError || res?.error ? 1 : 0;
  if (held) transit(["end", held, code ? "--fail" : "--ok", ...(code ? [] : ["--evidence", `framework ${concern} ${verb}`])]);
  // The bounded contract (roadmap item 384): verdict, first error + tail, full-output path when
  // cut. stdout and stderr are merged into the human text so the model's Bash result stays small.
  const merged = [text, res?.error].filter((p): p is string => Boolean(p)).join("\n");
  if (merged) console.log(boundedOut(`framework ${concern} ${verb}`, code, merged).replace(/\n$/, ""));
  return code;
}

/** `hold`: rename `slice/<name>` to `hold/<name>`, reap its stack, note the branch on the item. */
function holdMain(argv: string[]): number {
  const opts = parseHoldArgs(argv);
  if (typeof opts === "string") {
    console.error(`framework hold: ${opts}`);
    usage(2);
  }
  const res = hold(opts, ROOT);
  (res.code ? console.error : console.log)(res.line);
  return res.code;
}

/** `squash`: one reviewed slice branch as one commit on another slice's branch; the source is archived. */
function squashMain(argv: string[]): number {
  const opts = parseSquashArgs(argv);
  if (typeof opts === "string") {
    console.error(`framework squash: ${opts}`);
    usage(2);
  }
  const res = squash(opts, ROOT);
  (res.code ? console.error : console.log)(res.line);
  return res.code;
}

/** `land`: the whole landing runs under the one landing lock (re-exec under `landing_lock.py`, as `isolate remove`). */
function landMain(argv: string[]): number {
  const opts = parseLandArgs(argv);
  if (typeof opts === "string") {
    console.error(`framework land: ${opts}`);
    usage(2);
  }
  if (!process.env.WOW_LANDING_LOCK_HELD) {
    const lock = `${ROOT}/tools/lib/landing_lock.py`;
    const p = Bun.spawnSync(["python3", lock, "exec", "--what", `framework land ${opts.name}`, "--",
      process.execPath, import.meta.path, "land", ...argv], { stdout: "inherit", stderr: "inherit" });
    return p.exitCode ?? 1;
  }
  const res = land(opts, process.cwd());
  (res.code ? console.error : console.log)(res.line);
  return res.code;
}

if (import.meta.main) process.exit(await main(process.argv.slice(2)));
