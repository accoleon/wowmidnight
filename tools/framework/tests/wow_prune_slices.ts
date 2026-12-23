import { z } from "zod";
import factory from "../lib/wow_prune_slices.ts";

/**
 * Selftest for the `prune` concern of `wow_framework` — the adapter, not `guards.mjs` (whose prune
 * classification the `framework/tests/guards-*.sh` fixtures cover). This locks the adapter's own
 * decision: `report` deletes nothing, `prune` runs `git branch -D` on exactly the prunable names,
 * and a guards failure is an error rather than a silent pass.
 *
 * A stub `pi` (here supplying `zod` and a
 * recording `exec`), the module's default factory called directly, no session, no model.
 *
 * Run: `bun run tools/framework/tests/wow_prune_slices.ts`
 */

/** What this test reads back from the harness's `execute` (returned as `unknown`). */
type ToolResult = {
  isError?: boolean;
  content: { type: string; text: string }[];
  details: { op?: string; prunable: string[]; deleted: string[] };
};
type Tool = {
  execute: (
    id: string,
    params: Record<string, unknown>,
    onUpdate?: unknown,
    ctx?: unknown,
    signal?: unknown,
  ) => Promise<ToolResult>;
};
type Call = { cmd: string; args: string[] };

const PAYLOAD = {
  op: "prune",
  verdict: "ok",
  report: ["  slice/a   prune", "  slice/b   prune", "  slice/c   keep (worktree)"],
  branches: [],
  prunable: ["slice/a", "slice/b"],
  kept: ["slice/c"],
  stale: [],
  warnings: [],
  commands: [],
};

function stubGuards(guards: { code: number; stdout: string; stderr?: string }, gitCode = 0) {
  const calls: Call[] = [];
  const pi = {
    cwd: "/repo",
    zod: z,
    exec: async (cmd: string, args: string[]) => {
      calls.push({ cmd, args });
      if (cmd === "bun") return { code: guards.code, stdout: guards.stdout, stderr: guards.stderr ?? "" };
      return { code: gitCode, stdout: "", stderr: "" };
    },
  };
  return { calls, pi };
}

/** The module's default factory, viewed as a function of the stub `pi` (the hook-test idiom). */
const build = (pi: unknown): Tool => (factory as unknown as (pi: unknown) => Tool)(pi);

let failed = 0;
function ok(name: string, cond: boolean) {
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}`);
  if (!cond) failed = 1;
}

{
  const { calls, pi } = stubGuards({ code: 0, stdout: JSON.stringify(PAYLOAD) });
  const res = await build(pi).execute("t", { op: "prune" });
  const deleted = calls.filter((c) => c.cmd === "git" && c.args.includes("-D")).map((c) => c.args.at(-1));
  ok("prune deletes exactly the prunable branches, via git branch -D", JSON.stringify(deleted) === JSON.stringify(["slice/a", "slice/b"]));
  ok("the deleted list is reported in details", JSON.stringify(res.details.deleted) === JSON.stringify(["slice/a", "slice/b"]));
}

{
  const { calls, pi } = stubGuards({ code: 0, stdout: JSON.stringify(PAYLOAD) });
  const res = await build(pi).execute("t", { op: "report" });
  ok("report deletes nothing (no git call)", calls.every((c) => c.cmd !== "git"));
  ok("report points at `op=prune`", res.content[0].text.includes("op=prune"));
  ok("report still names both prunable branches", res.details.prunable.length === 2);
}

{
  const { pi } = stubGuards({ code: 1, stdout: "", stderr: "bun: command not found" });
  const res = await build(pi).execute("t", { op: "report" });
  ok("a guards failure is isError, never a silent pass", res.isError === true && res.content[0].text.includes("bun: command not found"));
}

{
  const payload = { ...PAYLOAD, prunable: [], archivable: ["slice/d"], expired: ["refs/archive/2020-01-01/slice/x-1"] };
  const { calls, pi } = stubGuards({ code: 0, stdout: JSON.stringify(payload) });
  await build(pi).execute("t", { op: "prune" });
  const refs = calls.filter((c) => c.cmd === "git" && c.args.includes("update-ref")).map((c) => c.args.slice(3).join(" "));
  ok("an archivable branch is saved before its ref goes, and an expired archive is deleted",
    refs.length === 3 && refs[0].startsWith("refs/archive/") && refs[1].startsWith("-d refs/heads/slice/d") && refs[2] === "-d refs/archive/2020-01-01/slice/x-1");
}

{
  const payload = { ...PAYLOAD, prunable: [], archivable: ["slice/d"] };
  const { calls, pi } = stubGuards({ code: 0, stdout: JSON.stringify(payload) }, 1);
  await build(pi).execute("t", { op: "prune" });
  ok("a branch that could not be saved is not deleted", calls.every((c) => !c.args.includes("-d")));
}

process.exit(failed);
