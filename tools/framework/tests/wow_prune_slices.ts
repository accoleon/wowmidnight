import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { z } from "zod";
import factory from "../lib/wow_prune_slices.ts";

/**
 * Selftest for the `prune` concern of `wow_framework` — the adapter, not `guards.mjs` (whose prune
 * classification the `framework/tests/guards-*.sh` fixtures cover). This locks the adapter's own
 * decision: `report` deletes nothing, `prune` deletes exactly the prunable names at their snapshot sha and
 * moves the holdable ones to `hold/*` (on a throwaway clone), and a guards failure is an error rather than a
 * silent pass.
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
  branches: [
    { name: "slice/a", sha: "a".repeat(40) },
    { name: "slice/b", sha: "b".repeat(40) },
  ],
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
  const deleted = calls.filter((c) => c.cmd === "git").map((c) => c.args.slice(2).join(" "));
  const want = ["a", "b"].map((n) => `update-ref -d refs/heads/slice/${n} ${n.repeat(40)}`);
  ok("prune deletes exactly the prunable branches, each at its snapshot sha", JSON.stringify(deleted) === JSON.stringify(want));
  ok("the deleted tips are printed", res.content[0].text.includes(`slice/a (was ${"a".repeat(12)})`));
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
  const payload = { ...PAYLOAD, prunable: ["slice/a"], branches: [{ name: "slice/a" }] };
  const { calls, pi } = stubGuards({ code: 0, stdout: JSON.stringify(payload) });
  await build(pi).execute("t", { op: "prune" });
  ok("a branch with no snapshot sha is not deleted", calls.every((c) => c.cmd !== "git"));
}

{
  const { pi } = stubGuards({ code: 0, stdout: JSON.stringify(PAYLOAD) }, 1);
  const res = await build(pi).execute("t", { op: "prune" });
  ok("a refused delete is reported, not counted", res.details.deleted.length === 0 && res.content[0].text.includes("FAILED slice/a"));
}

{
  const root = mkdtempSync(join(tmpdir(), "prune-hold-"));
  const clone = join(root, "trinitycore");
  mkdirSync(clone);
  const git = (...a: string[]) => spawnSync("git", ["-C", clone, ...a], { encoding: "utf8" }).stdout.trim();
  git("init", "-q", "-b", "bots");
  git("-c", "user.name=T", "-c", "user.email=t@t.invalid", "commit", "-q", "--allow-empty", "-m", "base");
  git("branch", "slice/i700");
  git("branch", "slice/i800");
  writeFileSync(join(root, "stack.sh"), "#!/bin/sh\necho 'SLICE BRANCH STATE'\n", { mode: 0o755 });
  writeFileSync(join(root, "roadmap"), `#!/bin/sh\necho "$*" >> "${root}/roadmap.log"\n`, { mode: 0o755 });
  process.env.WOW_ROADMAP_CMD = join(root, "roadmap");
  const tip = git("rev-parse", "bots");
  const branch = (n: number, sha: string) => ({ name: `slice/i${n}`, short: `i${n}`, item: n, sha });
  const payload = { ...PAYLOAD, prunable: [], holdable: ["slice/i700", "slice/i800"], branches: [branch(700, tip), branch(800, "0".repeat(40))] };
  const { pi } = stubGuards({ code: 0, stdout: JSON.stringify(payload) });
  const stub = pi.exec;
  pi.cwd = root;
  pi.exec = async (cmd: string, args: string[]) => {
    if (cmd !== "git") return stub(cmd, args);
    return { code: 0, stdout: git(...args.slice(2)), stderr: "" };
  };
  const res = await build(pi).execute("t", { op: "prune" });
  ok("an idle branch moves to hold/", git("branch", "--list", "--format=%(refname:short)", "hold/*") === "hold/i700");
  ok("the hold is noted on its item", readFileSync(join(root, "roadmap.log"), "utf8").trim() === "record 700 --note held branch: hold/i700 - idle, never landed");
  ok("a branch that moved since it was classified stays", git("rev-parse", "slice/i800") === tip && res.content[0].text.includes("FAILED to hold slice/i800"));
  rmSync(root, { recursive: true, force: true });
}

process.exit(failed);
