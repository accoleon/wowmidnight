#!/usr/bin/env bun
/**
 * framework - the framework hand-off workflow from a plain shell: one command per concern verb.
 *
 *   tools/framework/framework integration report|check|integrate [--branches a,b] [--diagnostics]
 *   tools/framework/framework promotion   report|check|promote   [--diagnostics]
 *   tools/framework/framework prune       report|prune           [--branches a,b]
 *   tools/framework/framework cores       status|pull|mine       [--core NAME] [--since SHA] [--stat]
 *
 * A host, not an implementation: it runs the same concern modules `wow_framework` runs
 * (`.omp/tools/lib/framework/*.ts`, whose gates are `framework/lib/guards.mjs`), with a real process
 * runner in place of the harness. `integrate` and `promote` change the live surface and are the main
 * session's (AGENTS.md safety contract #4; the Claude Code permission rules ask before them).
 * Exit: 0 ok, 1 the concern reported an error, 2 usage.
 */
import { z } from "zod";

import coresConcern, { OPS as CORES_OPS } from "../../.omp/tools/lib/framework/wow_update_third_party_cores.ts";
import integrationConcern, { OPS as INTEGRATION_OPS } from "../../.omp/tools/lib/framework/wow_integration.ts";
import promotionConcern, { OPS as PROMOTION_OPS } from "../../.omp/tools/lib/framework/wow_promotion.ts";
import pruneConcern, { OPS as PRUNE_OPS } from "../../.omp/tools/lib/framework/wow_prune_slices.ts";
import { boundedOut } from "../lib/bounded-out.ts";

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

function usage(code: number): never {
  const text = (code ? console.error : console.log);
  text(Object.entries(CONCERNS).map(([k, c]) => `  tools/framework/framework ${k} ${c.ops.join("|")}`).join("\n"));
  process.exit(code);
}

async function main(argv: string[]): Promise<number> {
  if (argv[0] === "-h" || argv[0] === "--help") usage(0);
  const [concern, verb, ...rest] = argv;
  const c = CONCERNS[concern ?? ""];
  if (!c || !verb || !c.ops.includes(verb)) usage(2);
  const params: Record<string, unknown> = { op: verb };
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i];
    if (a === "--diagnostics") params.diagnostics = true;
    else if (a === "--core") params.core = rest[++i];
    else if (a === "--since") params.since = rest[++i];
    else if (a === "--stat") params.stat = true;
    else if (a === "--branches") params.branches = String(rest[++i]).split(",").filter(Boolean);
    else usage(2);
  }
  const tool = c.tool(host);
  const res = await tool.execute("cli", params, undefined, undefined, undefined);
  const text = (res?.content ?? []).map((p: { text?: string }) => p.text ?? "").join("\n");
  const code = res?.isError || res?.error ? 1 : 0;
  // The bounded contract (roadmap item 384): verdict, first error + tail, full-output path when
  // cut. stdout and stderr are merged into the human text so the model's Bash result stays small.
  const merged = [text, res?.error].filter((p): p is string => Boolean(p)).join("\n");
  if (merged) console.log(boundedOut(`framework ${concern} ${verb}`, code, merged).replace(/\n$/, ""));
  return code;
}

if (import.meta.main) process.exit(await main(process.argv.slice(2)));
