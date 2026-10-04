import { z } from "zod";
import factory from "../lib/framework/wow_update_third_party_cores.ts";

/**
 * Selftest for the `cores` concern of `wow_framework` — the adapter's own decision, not git's.
 * It locks the three things the module promises: a clean, expected, behind checkout is
 * fast-forwarded; a dirty or wrong-remote checkout is reported and left alone; and `status` writes
 * nothing. There are no real clones involved — a stub `pi` answers one git repository's worth of
 * commands from a table.
 *
 * Same shape as `.omp/tools/tests/wow_prune_slices.ts` and the `.omp/hooks/tests/*.ts` selftests.
 *
 * Run: `bun run .omp/tools/tests/wow_update_third_party_cores.ts`
 */

/** What this test reads back from the harness's `execute` (returned as `unknown`). */
type ToolResult = {
  isError?: boolean;
  content: { type: string; text: string }[];
  details: { op: string; updated: number; behind: number; problems: number; cores: { name: string; updated: string }[] };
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

const VOIDSPARK = "third-party-cores/Voidspark";
const VOIDSPARK_URL = "https://github.com/Nasris8583/Voidspark";

type CoreState = { branch: string; head: string; remote: string; dirty: string[]; behind: number; ahead?: number; shallow?: boolean };

/** Stub `pi` whose git answers come from `state[dir]`; a dir absent from the table is "not cloned". */
function stubCores(state: Record<string, CoreState>) {
  const calls: Call[] = [];
  let merged = false;
  const pi = {
    cwd: "/repo",
    zod: z,
    exec: async (cmd: string, args: string[]) => {
      calls.push({ cmd, args });
      if (cmd !== "git") return { code: 0, stdout: "", stderr: "" };
      const dir = args[1];
      const [a, b, c] = args.slice(2);
      const s = state[dir];
      if (!s) return { code: 128, stdout: "", stderr: "not a git repository" };
      const out = (v: string) => ({ code: 0, stdout: v, stderr: "" });
      if (a === "rev-parse" && b === "--git-dir") return out(".git");
      if (a === "rev-parse" && b === "--abbrev-ref" && c === "HEAD") return out(s.branch);
      if (a === "rev-parse" && b === "--abbrev-ref" && c === "@{u}") return out(`origin/${s.branch}`);
      if (a === "rev-parse" && b === "--short") return out(merged ? `${s.head}f` : s.head);
      if (a === "rev-parse" && b === "--is-shallow-repository") return out(s.shallow ? "true" : "false");
      if (a === "remote" && b === "get-url") return out(s.remote);
      if (a === "status") return out(s.dirty.join("\n"));
      if (a === "fetch") return out("");
      if (a === "rev-list") return out(`${s.behind}\t${s.ahead ?? 0}`);
      if (a === "merge" && b === "--ff-only") {
        merged = true;
        return out("");
      }
      return out("");
    },
  };
  const mergeCall = () => calls.find((c) => c.cmd === "git" && c.args.includes("merge"));
  const gitDirs = () =>
    calls
      .filter((c) => c.cmd === "git")
      .map((c) => c.args[1])
      .filter((d, i, all) => all.indexOf(d) === i);
  return { pi, calls, mergeCall, gitDirs };
}

/** The module's default factory, viewed as a function of the stub `pi` (the hook-test idiom). */
const build = (pi: unknown): Tool => (factory as unknown as (pi: unknown) => Tool)(pi);

let failed = 0;
function ok(name: string, cond: boolean) {
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}`);
  if (!cond) failed = 1;
}

const CLEAN: CoreState = { branch: "main", head: "abc1234", remote: VOIDSPARK_URL, dirty: [], behind: 2 };

{
  const { pi, mergeCall, gitDirs } = stubCores({ [VOIDSPARK]: { ...CLEAN } });
  const res = await build(pi).execute("t", { op: "pull", core: "Voidspark" });
  ok("a clean, expected, behind checkout is fast-forwarded", mergeCall()?.args[1] === VOIDSPARK);
  ok("`core=` touches only that checkout", JSON.stringify(gitDirs()) === JSON.stringify([VOIDSPARK]));
  ok("the update is reported (updated=1)", res.details.updated === 1);
}

{
  const { pi, mergeCall, calls } = stubCores({ [VOIDSPARK]: { ...CLEAN, dirty: ["M src/x"] } });
  const res = await build(pi).execute("t", { op: "pull", core: "Voidspark" });
  ok("a dirty checkout is never merged", mergeCall() === undefined);
  ok("a dirty checkout is reported as left alone", res.content[0].text.includes("left alone"));
  ok("a dirty checkout is not counted as updated", res.details.updated === 0);
}

{
  const { pi, mergeCall } = stubCores({ [VOIDSPARK]: { ...CLEAN, remote: "https://example.com/other.git" } });
  const res = await build(pi).execute("t", { op: "pull", core: "Voidspark" });
  ok("a wrong remote is never merged", mergeCall() === undefined);
  ok("a wrong remote is a problem", res.details.problems >= 1);
}

{
  const { pi, mergeCall } = stubCores({ [VOIDSPARK]: { ...CLEAN } });
  await build(pi).execute("t", { op: "status", core: "Voidspark" });
  ok("status writes nothing (no merge)", mergeCall() === undefined);
}

{
  const { pi } = stubCores({});
  const res = await build(pi).execute("t", { op: "pull", core: "nosuchcore" });
  ok("an unknown core is refused, listing the real ones", res.details.cores.length === 0 && res.content[0].text.includes("not one of this project's cores"));
}

{
  // The mine registry is the one place a new core must be added; lock the newest entry so a
  // future edit cannot drop it while the doc comment still lists it.
  const FCR = "third-party-cores/FoundryCoreRepack";
  const FCR_URL = "https://github.com/stevebone/FoundryCoreRepack.git";
  const { pi, gitDirs } = stubCores({
    [FCR]: { branch: "main", head: "cb2784a", remote: FCR_URL, dirty: [], behind: 1, shallow: true },
  });
  const res = await build(pi).execute("t", { op: "status", core: "FoundryCoreRepack" });
  ok(
    "FoundryCoreRepack is a registered core",
    res.details.cores.length === 1 && res.details.cores[0].name === "FoundryCoreRepack",
  );
  ok("core=FoundryCoreRepack touches only that checkout", JSON.stringify(gitDirs()) === JSON.stringify([FCR]));
}

process.exit(failed);
