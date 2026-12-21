import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { z } from "zod";
import factory from "../lib/wow_update_third_party_cores.ts";

// The tool resolves cores under $THIRD_PARTY_CORES; the fixtures name them relative to the repo root.
process.env.THIRD_PARTY_CORES = "third-party-cores";

/**
 * Selftest for the `cores` concern of `wow_framework` — the adapter's own decision, not git's.
 * It locks the three things the module promises: a clean, expected, behind checkout is
 * fast-forwarded; a dirty or wrong-remote checkout is reported and left alone; and `status` writes
 * nothing. There are no real clones involved — a stub `pi` answers one git repository's worth of
 * commands from a table.
 *
 * Same shape as `wow_prune_slices.ts` beside it.
 *
 * Run: `bun run tools/framework/tests/wow_update_third_party_cores.ts`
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

type CoreState = {
  branch: string;
  head: string;
  remote: string;
  dirty: string[];
  behind: number;
  ahead?: number;
  shallow?: boolean;
  /** what `git log` prints (the mine op's range, or trinitycore's subject list) */
  log?: string;
};

/** Stub `pi` whose git answers come from `state[dir]`; a dir absent from the table is "not cloned". */
function stubCores(state: Record<string, CoreState>, cwd = "/repo") {
  const calls: Call[] = [];
  let merged = false;
  const pi = {
    cwd,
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
      if (a === "rev-parse" && b === "HEAD") return out((merged ? `${s.head}f` : s.head).padEnd(40, "0"));
      if (a === "rev-parse" && b === "--is-shallow-repository") return out(s.shallow ? "true" : "false");
      if (a === "remote" && b === "get-url") return out(s.remote);
      if (a === "status") return out(s.dirty.join("\n"));
      if (a === "fetch") return out("");
      if (a === "log") return out(s.log ?? "");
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
  // FoundryCoreRepack was dropped 2026-10-04: it is the stefalwow author's Windows
  // launcher + prebuilt binaries + SqlBase for the same fork, and every byte of its
  // SQL/C++/conf is in the stefalwow checkout we already hold. Lock the removal.
  const { pi } = stubCores({});
  const res = await build(pi).execute("t", { op: "status", core: "FoundryCoreRepack" });
  ok(
    "FoundryCoreRepack is no longer a registered core",
    res.details.cores.length === 0 && res.content[0].text.includes("not one of this project's cores"),
  );
}

const ULATEK = "third-party-cores/RoleplayCore-12.1-ulatek";
const HUB = "third-party-cores/LrdPsychoChains-WOW-HUB";

{
  // Item 568: the snapshot has no remote (user 2026-10-16) - listed, never fetched, not a problem.
  const { pi, calls } = stubCores({ [ULATEK]: { branch: "port/urlatek-12.1", head: "77d44b53", remote: "", dirty: [], behind: 0 } });
  const res = await build(pi).execute("t", { op: "pull", core: "RoleplayCore-12.1-ulatek" });
  ok("the frozen snapshot is listed as frozen", res.content[0].text.includes("port/urlatek-12.1 @77d44b53  frozen (no remote)"));
  ok("the frozen snapshot is never fetched", !calls.some((c) => c.args.includes("fetch")));
  ok("the frozen snapshot is not a problem", res.details.problems === 0);
}

{
  const { pi } = stubCores({});
  const res = await build(pi).execute("t", { op: "status", core: "RoleplayCore" });
  ok("an exact name does not also pick the frozen RoleplayCore-12.1-ulatek", res.details.cores.length === 1);
  const hub = await build(stubCores({}).pi).execute("t", { op: "status", core: "LrdPsychoChains" });
  ok("LrdPsychoChains-WOW-HUB is a registered core", hub.details.cores.length === 1 && hub.content[0].text.includes(HUB));
  const tb = await build(stubCores({}).pi).execute("t", { op: "status", core: "Trinity-Bots" });
  ok("Trinity-Bots resolves to exactly one core, under third-party-cores/Trinity-Bots", tb.details.cores.length === 1 && tb.content[0].text.includes("third-party-cores/Trinity-Bots"));
  const loa = await build(stubCores({}).pi).execute("t", { op: "status", core: "LoA-Pandaria-Playerbots" });
  ok("LoA-Pandaria-Playerbots is a registered core", loa.details.cores.length === 1 && loa.content[0].text.includes("third-party-cores/LoA-Pandaria-Playerbots"));
  const cpp = await build(stubCores({}).pi).execute("t", { op: "status", core: "CataclysmPreservationProject" });
  ok("CataclysmPreservationProject is a registered core", cpp.details.cores.length === 1 && cpp.content[0].text.includes("third-party-cores/CataclysmPreservationProject"));
}

{
  // A pull that moves a HEAD appends {date,name,from,to} to the ledger; mine reads the range back.
  const root = mkdtempSync(join(tmpdir(), "cores-"));
  mkdirSync(join(root, "third-party-cores"));
  const { pi } = stubCores({ [VOIDSPARK]: { ...CLEAN } }, root);
  await build(pi).execute("t", { op: "pull", core: "Voidspark" });
  const ledger = readFileSync(join(root, "third-party-cores/.pull-log.jsonl"), "utf8").trim().split("\n");
  const entry = JSON.parse(ledger[0]);
  ok("a pull writes one ledger entry naming the core", ledger.length === 1 && entry.name === "Voidspark" && !!entry.from && !!entry.to);

  writeFileSync(
    join(root, "third-party-cores/.pull-log.jsonl"),
    `${JSON.stringify({ date: "2026-10-16T00:00:00Z", name: "Voidspark", from: "a".repeat(40), to: "b".repeat(40) })}\n`,
  );
  const RS = "\u001e";
  const mined = stubCores(
    {
      [VOIDSPARK]: {
        ...CLEAN,
        log: `${RS}1111111\tCore: Update to 12.1.5\n\n 3 files changed, 10 insertions(+)\n${RS}2222222\tFork: housing fix\n\n 2 files changed, 5 insertions(+), 1 deletion(-)\n`,
      },
      trinitycore: { ...CLEAN, log: "Core: Update to 12.1.5\nsomething else" },
    },
    root,
  );
  const res = await build(mined.pi).execute("t", { op: "mine", core: "Voidspark" });
  const text = res.content[0].text;
  ok("mine counts the range and drops subjects already in bots", text.includes("2 commit(s), 1 fork-only, 1 already in"));
  ok("mine lists the fork-only commit with its shortstat", text.includes("2222222 Fork: housing fix  (2f 5+ 1-)"));
  ok("mine never lists a commit whose subject is ours", !text.includes("1111111"));
  ok("mine reads the range from the ledger", mined.calls.some((c) => c.args.includes(`${"a".repeat(40)}..${"b".repeat(40)}`)));
  const lone = await build(stubCores({}, root).pi).execute("t", { op: "mine", since: "abc" });
  ok("--since without one --core is refused", lone.content[0].text.includes("--since needs --core"));
  rmSync(root, { recursive: true, force: true });
}

process.exit(failed);
