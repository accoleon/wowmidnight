import { z } from "zod";
import factory from "../wow_client.ts";

/**
 * Selftest for the `wow_client` device's DISCOVERY - the part that must not become a copy again.
 *
 * The device used to carry its own op list in its description, and that copy had already rotted: at
 * `bf9aab8` it named 15 ops while `client.sh` dispatched 18 (the pointer ops `click`/`move`/`button`
 * of item 328 were in no place the model reads).  Now the factory reads `./client.sh --ops` (the
 * CLI's ONE table, plus the client-action DSL's vocabulary/actions/tests/spots) and builds its
 * description and its `op` enum from it.
 *
 * This runs the REAL `client.sh --ops` (no docker, no slice - `--ops` only prints the table) and then
 * the factory, so a script that stops answering, a table row that loses its shape, or a device that
 * goes back to a hardcoded list all fail here.
 *
 * Run: `bun run .omp/tools/tests/wow_client_surface.ts`
 */

const ROOT = new URL("../../../", import.meta.url).pathname;

type Tool = {
  name: string;
  description: string;
  parameters: { shape: Record<string, { _def: Record<string, unknown> }> };
  execute: (
    id: string,
    params: Record<string, unknown>,
    onUpdate?: unknown,
    ctx?: unknown,
    signal?: unknown,
  ) => Promise<{ content: { text: string }[]; details: Record<string, unknown>; isError?: boolean }>;
};

type ExecResult = { code: number; stdout: string; stderr?: string };

/** The module's default factory with a stub `pi` (the idiom the other tool selftests use). */
async function build(exec: (cmd: string, args: string[], opts?: { cwd?: string }) => Promise<ExecResult>, cwd = ROOT): Promise<Tool> {
  const pi = { cwd, zod: z, exec };
  return (await (factory as unknown as (pi: unknown) => Promise<Tool>)(pi)) as Tool;
}

const realOps = (): ExecResult => {
  const run = Bun.spawnSync(["./client.sh", "--ops"], { cwd: ROOT });
  return { code: run.exitCode, stdout: run.stdout.toString() };
};

/**
 * The choices of an enum parameter, whichever shape the builder uses: this repo's zod is v4
 * (`.options`, plus a record on `._def.entries`), v3 kept a `_def.values` array.  `undefined` means
 * the parameter is not an enum at all - which is what the no-answer path must leave it as.
 */
function enumValues(param: unknown): string[] | undefined {
  const p = param as { options?: unknown; _def?: { values?: unknown; entries?: unknown } };
  if (Array.isArray(p?.options)) return p.options as string[];
  if (Array.isArray(p?._def?.values)) return p._def?.values as string[];
  if (p?._def?.entries !== null && typeof p?._def?.entries === "object") return Object.keys(p._def.entries as object);
  return undefined;
}

let failed = 0;
function ok(name: string, cond: boolean, extra = "") {
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}${cond || !extra ? "" : `\n      ${extra}`}`);
  if (!cond) failed = 1;
}

{
  // A. the honest CLI: everything the script declares is what the device advertises
  const ops = realOps();
  ok("`./client.sh --ops` answers", ops.code === 0 && ops.stdout.trim().startsWith("{"));
  const surface = JSON.parse(ops.stdout) as {
    ops: { op: string; args: string; summary: string }[];
    dsl: { verbs: { name: string }[]; actions: { name: string }[]; tests: { name: string }[]; spots: { name: string }[] };
  };
  const tool = await build(async () => ops);

  const values = enumValues(tool.parameters.shape.op) ?? [];
  const declared = surface.ops.map((o) => o.op);
  ok("the op enum is the script's table, in order", JSON.stringify(values) === JSON.stringify(declared),
     `enum ${JSON.stringify(values)} vs table ${JSON.stringify(declared)}`);
  // The regression this test exists for: an op that only exists in the script must still be reachable.
  ok("the DSL ops the device used to miss are in the enum", values.includes("client-actions") && values.includes("run-test"));

  const missing = surface.ops.filter((o) => !tool.description.includes(o.op) || !tool.description.includes(o.summary));
  ok("every op's own args/summary are in the description", missing.length === 0,
     `missing: ${missing.map((o) => o.op).join(", ")}`);

  const dslNames = [...surface.dsl.verbs, ...surface.dsl.actions, ...surface.dsl.tests].map((r) => r.name);
  const notNamed = dslNames.filter((n) => !tool.description.includes(n));
  ok("the DSL's verbs/actions/tests are named in the description", notNamed.length === 0,
     `missing: ${notNamed.join(", ")}`);
  ok("every recorded spot is named in the description",
     surface.dsl.spots.every((s) => tool.description.includes(s.name)));

  // B. the passthrough: argv is the slice, the op, then the args, one element each
  const calls: { cmd: string; args: string[] }[] = [];
  const recording = await build(async (cmd, args) => {
    if (args.includes("--ops")) return ops;                  // discovery first, then the real call
    calls.push({ cmd, args });
    return { code: 0, stdout: "done" };
  });
  const res = await recording.execute("t", { slice: "347-mail", op: "run-test", args: ["enters-world"] });
  ok("execute forwards [slice, op, ...args] to ./client.sh",
     JSON.stringify(calls) === JSON.stringify([{ cmd: "./client.sh", args: ["347-mail", "run-test", "enters-world"] }]),
     JSON.stringify(calls));
  ok("a successful run is not an error", res.isError !== true && res.content[0].text.includes("done"), JSON.stringify(res.content));

  const waited: string[] = [];
  const waitTool = await build(async (_cmd, args) => {
    if (args.includes("--ops")) return ops;
    waited.push(...args);
    return { code: 0, stdout: "" };
  });
  await waitTool.execute("t", { slice: "s", op: "launch", wait: 42 });
  ok("wait is passed as --wait N for launch/enter-world", waited.join(" ") === "s launch --wait 42", waited.join(" "));

  const failing = await build(async () => ({ code: 1, stdout: "", stderr: "no slice 'x'" }));
  const bad = await failing.execute("t", { slice: "x", op: "status" });
  ok("a non-zero exit is isError with the CLI's own words", bad.isError === true && bad.content[0].text.includes("no slice 'x'"));
}

{
  // C. a CLI that does not answer: the device must still load and say so, not invent a list
  const tool = await build(async () => ({ code: 1, stdout: "" }));
  ok("no --ops answer: the description says so", tool.description.includes("--ops"));
  ok("no --ops answer: `op` stays a plain string (no enum to lie about)",
     enumValues(tool.parameters.shape.op) === undefined);
}

{
  // D. a table the CLI answered but a DSL that failed: the ops stay, the DSL is reported
  const payload = { ops: [{ op: "status", args: "", summary: "the state" }], dsl: { error: "boom" } };
  const tool = await build(async () => ({ code: 0, stdout: JSON.stringify(payload) }));
  ok("a broken DSL is reported in the description", tool.description.includes("could not be read"));
  ok("... and the ops are still discovered", (enumValues(tool.parameters.shape.op) ?? []).join() === "status");
}

{
  // E. a cwd that has no client.sh of its own - a slice agent's `stacks/active/<name>/tree`, whose
  // factory gets ITS cwd, not the repo root's.  Without the walk up, that session loses the op enum,
  // the DSL names and every op's arguments - the whole point of discovery.
  const repo = ROOT.replace(/\/+$/, "");
  const tried: string[] = [];
  const tool = await build(async (_cmd, _args, opts) => {
    tried.push(opts?.cwd ?? "");
    return opts?.cwd === repo ? realOps() : { code: 127, stdout: "", stderr: "no such file" };
  }, `${repo}/stacks/active/347-mail/tree`);
  ok("a slice-tree cwd walks up to the repo root and still discovers the table",
     (enumValues(tool.parameters.shape.op) ?? []).length >= 15 && tried.at(-1) === repo,
     `tried ${JSON.stringify(tried)}`);
}

process.exit(failed);
