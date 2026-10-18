/**
 * Selftest for the pi slice tools ported from `.omp/tools/` (item 376; the observe plumbing was
 * thinned onto the CLIs in item 383):
 *   - `lib/cli.ts`     the repo-root resolver and the 124/137 timeout mapping;
 *   - `wow_stack.ts` / `wow_live.ts`  the argv the shim hands to `./stack.sh` /
 *     `tools/observe/observe` (argv passthrough, the live-console guard);
 *   - the rest of the ported tools' argv builders (`wow_client`, `wow_db2`, `wow_sql_migration`,
 *     `wow_traps`, `wow_status`).
 *
 *     bun run .pi/extensions/tests/tools.ts
 *
 * The pi runtime is not needed: the tool factory receives a stub `pi` whose `exec` records the
 * command line (and the resolved cwd) and returns a canned result. The contract worth pinning is the
 * ARGV - the shims exist so a raw `bash` call does not get `stack.sh`/`observe` wrong, so a port that
 * stops forwarding the right argv must fail here, without docker.
 *
 * `extensions/tests/` is not loaded as an extension (no `index.ts`/manifest), matching the roadmap
 * selftest beside it.
 */
import { findRepoRoot, isTimeoutCode } from "../lib/cli.ts";
import wowStack from "../wow_stack.ts";
import wowDb2 from "../wow_db2.ts";
import wowSql from "../wow_sql_migration.ts";
import wowStatus from "../wow_status.ts";
import wowTraps, { buildTrapsArgs } from "../wow_traps.ts";
import wowClient, { discoverSurface } from "../wow_client.ts";
import wowLive from "../wow_live.ts";
import { subagentLiveRefusal, subagentName } from "../lib/subagent_guard.ts";

type ExecResult = { code: number; stdout: string; stderr: string };
type Call = { cmd: string; args: string[] };

interface Tool {
  name: string;
  description: string;
  execute: (
    id: string,
    params: Record<string, unknown>,
    signal?: unknown,
    onUpdate?: unknown,
    ctx?: unknown,
  ) => Promise<{ content: { type: string; text: string }[]; details: Record<string, unknown>; isError?: boolean }>;
}

const REPO = findRepoRoot(process.cwd()) ?? process.cwd();
const CWD = REPO;
const SLICE_TREE = `${REPO}/stacks/active/fixture/tree`;

let failures = 0;
function check(name: string, ok: boolean, detail = ""): void {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok || !detail ? "" : `\n      ${detail}`}`);
  if (!ok) failures++;
}
const eq = (actual: unknown, expected: unknown): boolean =>
  JSON.stringify(actual) === JSON.stringify(expected);

/**
 * The pi tool factory with a stub `pi`. `respond` decides the result for each recorded call; `roots`
 * records the `cwd` each call resolved to, so the repo-root helper is pinned too.
 */
async function buildExt(
  factory: (pi: unknown) => unknown,
  respond: (cmd: string, args: string[]) => ExecResult = () => ({ code: 0, stdout: "ok", stderr: "" }),
): Promise<{ tool: Tool; calls: Call[]; roots: string[] }> {
  const calls: Call[] = [];
  const roots: string[] = [];
  const registered: Tool[] = [];
  const pi = {
    registerTool: (t: Tool) => registered.push(t),
    exec: async (cmd: string, args: string[], options?: { cwd?: string }) => {
      calls.push({ cmd, args });
      roots.push(options?.cwd ?? "");
      return respond(cmd, args);
    },
  };
  await factory(pi);
  return { tool: registered[0], calls, roots };
}

// ---- lib/cli.ts: the timeout mapping and root resolver ----------------------------------------
check("exit 124 is timedOut", isTimeoutCode(124));
check("exit 137 is timedOut", isTimeoutCode(137));
check("exit 0 is not timedOut", !isTimeoutCode(0));
check("the repo root holds client.sh + stack.sh", findRepoRoot(SLICE_TREE) === REPO, `${findRepoRoot(SLICE_TREE)}`);

// ---- wow_stack: argv passthrough --------------------------------------------------------------
{
  const t = await buildExt(wowStack);
  check("wow_stack registers the discovery name", t.tool.name === "wow_stack", t.tool.name);

  await t.tool.execute("1", { args: ["list"] }, undefined, undefined, { cwd: CWD });
  check(
    "list -> ./stack.sh list",
    eq(t.calls.at(-1), { cmd: "./stack.sh", args: ["list"] }) && t.roots.at(-1) === REPO,
    JSON.stringify(t.calls.at(-1)),
  );

  await t.tool.execute("2", { args: ["db", "s", "SELECT 1;"] }, undefined, undefined, { cwd: CWD });
  check(
    "db -> argv forwarded verbatim, no re-mapping",
    eq(t.calls.at(-1), { cmd: "./stack.sh", args: ["db", "s", "SELECT 1;"] }),
    JSON.stringify(t.calls.at(-1)),
  );

  // A slice-tree cwd must resolve to the repo root, or ./stack.sh is not found.
  await t.tool.execute("3", { args: ["status", "s"] }, undefined, undefined, { cwd: SLICE_TREE });
  check(
    "a slice-tree cwd walks up to the repo root",
    t.roots.at(-1) === REPO && t.calls.at(-1)?.cmd === "./stack.sh",
    JSON.stringify({ cwd: t.roots.at(-1), call: t.calls.at(-1) }),
  );

  // The result maps 124/137 to timedOut, and a non-zero exit to isError.
  const to = await buildExt(wowStack, () => ({ code: 124, stdout: "", stderr: "timeout" }));
  const toRes = await to.tool.execute("4", { args: ["logs", "s"] }, undefined, undefined, { cwd: CWD });
  check("exit 124 -> timedOut=true, isError=true", toRes.details.timedOut === true && toRes.isError === true, JSON.stringify(toRes.details));

  const bad = await buildExt(wowStack, () => ({ code: 1, stdout: "", stderr: "no slice 'x'" }));
  const badRes = await bad.tool.execute("5", { args: ["status", "x"] }, undefined, undefined, { cwd: CWD });
  check(
    "a non-zero exit is isError with the CLI's own words",
    badRes.isError === true && badRes.content[0].text.includes("no slice 'x'"),
    JSON.stringify(badRes.content),
  );
}

// ---- wow_client: discovery + argv -------------------------------------------------------------
{
  // Discovery walks up to the nearest ancestor that answers `./client.sh --ops`.
  const tried: string[] = [];
  const surface = await discoverSurface(
    async (_cmd, _args, opts) => {
      tried.push(opts?.cwd ?? "");
      return opts?.cwd === REPO
        ? { code: 0, stdout: JSON.stringify({ ops: [{ op: "status", args: "", summary: "the state" }] }) }
        : { code: 127, stdout: "", stderr: "no such file" };
    },
    SLICE_TREE,
  );
  check(
    "a slice-tree cwd walks up to the repo root and still discovers the op table",
    surface.ops?.length === 1 && tried.at(-1) === REPO,
    JSON.stringify(tried),
  );

  // The real factory, in the repo root: discovery runs for real (docker-free), argv is pinned.
  const ops = { ops: [{ op: "run-test", args: "<name>", summary: "run a test" }] };
  const real = await buildExt(wowClient, (cmd, args) =>
    args.includes("--ops") ? { code: 0, stdout: JSON.stringify(ops), stderr: "" } : { code: 0, stdout: "done", stderr: "" },
  );
  const wc = await real.tool.execute("c1", { slice: "347-mail", op: "run-test", args: ["enters-world"] }, undefined, undefined, { cwd: CWD });
  check(
    "wow_client forwards [slice, op, ...args] to ./client.sh",
    eq(real.calls.at(-1), { cmd: "./client.sh", args: ["347-mail", "run-test", "enters-world"] }) &&
      wc.isError !== true &&
      wc.content[0].text.includes("done"),
    JSON.stringify(real.calls.at(-1)),
  );
  const wc2 = await buildExt(wowClient, (cmd, args) =>
    args.includes("--ops") ? { code: 0, stdout: JSON.stringify(ops), stderr: "" } : { code: 0, stdout: "", stderr: "" },
  );
  await wc2.tool.execute("c2", { slice: "s", op: "run-test", wait: 42 }, undefined, undefined, { cwd: CWD });
  check("wow_client passes --wait only for launch/enter-world", !wc2.calls.at(-1)?.args.includes("--wait"), JSON.stringify(wc2.calls.at(-1)));
}

// ---- wow_db2: argv ----------------------------------------------------------------------------
{
  const t = await buildExt(wowDb2);
  await t.tool.execute("d1", { command: "find", table: "ItemEffect", where: ["Effect=150"], limit: 3, json: true }, undefined, undefined, { cwd: CWD });
  check(
    "wow_db2 find -> CLI args in order",
    eq(t.calls.at(-1), {
      cmd: "dev-tools/wowdb2/bin/wowdb2",
      args: ["find", "ItemEffect", "--where", "Effect=150", "--limit", "3", "--json"],
    }),
    JSON.stringify(t.calls.at(-1)),
  );
  const t2 = await buildExt(wowDb2);
  await t2.tool.execute("d2", { command: "get", table: "SpellEffect", id: 7 }, undefined, undefined, { cwd: CWD });
  check("wow_db2 get -> --id", eq(t2.calls.at(-1)?.args, ["get", "SpellEffect", "--id", "7"]), JSON.stringify(t2.calls.at(-1)));
  const t3 = await buildExt(wowDb2);
  await t3.tool.execute("d3", { command: "item", id: 55 }, undefined, undefined, { cwd: CWD });
  check("wow_db2 item -> positional id", eq(t3.calls.at(-1)?.args, ["item", "55"]), JSON.stringify(t3.calls.at(-1)));
}

// ---- wow_sql_migration: argv + exit 1 is an answer -------------------------------------------
{
  const t = await buildExt(wowSql, (cmd, args) =>
    args.includes("check") ? { code: 1, stdout: "BLOCKED", stderr: "" } : { code: 0, stdout: "ok", stderr: "" },
  );
  await t.tool.execute("s1", { command: "next", db: "world", stream: "tree", slug: "nav" }, undefined, undefined, { cwd: CWD });
  check(
    "wow_sql_migration next -> CLI args",
    eq(t.calls.at(-1), {
      cmd: "tools/sql-migration/wow-sql-migration",
      args: ["next", "--db", "world", "--stream", "tree", "--slug", "nav"],
    }),
    JSON.stringify(t.calls.at(-1)),
  );
  const blocked = await t.tool.execute("s2", { command: "check", strict: true }, undefined, undefined, { cwd: CWD });
  check(
    "wow_sql_migration check exit 1 is returned, not thrown",
    blocked.isError !== true && blocked.content[0].text.includes("BLOCKED"),
    JSON.stringify(blocked.content),
  );
  const tbad = await buildExt(wowSql, () => ({ code: 2, stdout: "", stderr: "usage" }));
  let threw = "";
  try {
    await tbad.tool.execute("s3", { command: "check" }, undefined, undefined, { cwd: CWD });
  } catch (e) {
    threw = (e as Error).message;
  }
  check("wow_sql_migration exit 2 throws with the explanation", threw.includes("usage"), threw);
}

// ---- wow_traps: argv builder ------------------------------------------------------------------
{
  const args = buildTrapsArgs({ command: "list", status: "enforced,guard", limit: 5, fields: "id,status" });
  check("wow_traps list -> --status/--limit/--fields", eq(args, ["list", "--status", "enforced,guard", "--limit", "5", "--fields", "id,status"]), JSON.stringify(args));
  const show = buildTrapsArgs({ command: "show", id: "symlink-copy-H", noNarrative: true });
  check("wow_traps show -> id + --no-narrative", eq(show, ["show", "symlink-copy-H", "--no-narrative"]), JSON.stringify(show));
  let showed = false;
  try {
    buildTrapsArgs({ command: "show" });
  } catch {
    showed = true;
  }
  check("wow_traps show without id throws", showed);
}

// ---- wow_status: argv -------------------------------------------------------------------------
{
  const t = await buildExt(wowStatus);
  await t.tool.execute("st1", { quick: true }, undefined, undefined, { cwd: CWD });
  check("wow_status quick -> status --quick", eq(t.calls.at(-1), { cmd: "tools/status/status", args: ["--quick"] }), JSON.stringify(t.calls.at(-1)));
}

// ---- subagent_guard + wow_live: the live console is the main session's ------------------------
{
  const saved = process.env.WOW_SUBAGENT;
  delete process.env.WOW_SUBAGENT;
  check("no marker -> the main session", subagentName() === undefined);
  check("a non-live op is never refused", subagentLiveRefusal("report") === undefined);

  process.env.WOW_SUBAGENT = "wow_slice";
  check("the marker names the subagent", subagentName() === "wow_slice");
  check("integrate is refused with the agent's name", String(subagentLiveRefusal("integrate")).includes("wow_slice"));
  check("promote is refused", subagentLiveRefusal("promote") !== undefined);

  const t = await buildExt(wowLive);
  check("wow_live registers the discovery name", t.tool.name === "wow_live", t.tool.name);
  let refused = "";
  try {
    await t.tool.execute("l1", { args: ["console", "server info"] }, undefined, undefined, { cwd: CWD });
  } catch (e) {
    refused = (e as Error).message;
  }
  check("wow_live console is refused in a subagent", refused.includes("wow_slice") && t.calls.length === 0, refused);

  // The live target is prepended: `observe live db …`.
  const t2 = await buildExt(wowLive, () => ({ code: 0, stdout: "n\n", stderr: "" }));
  await t2.tool.execute("l2", { args: ["db", "SELECT 1;"] }, undefined, undefined, { cwd: CWD });
  check(
    "wow_live prepends `live` and forwards the rest verbatim",
    eq(t2.calls.at(-1), { cmd: "tools/observe/observe", args: ["live", "db", "SELECT 1;"] }) && t2.roots.at(-1) === REPO,
    JSON.stringify(t2.calls.at(-1)),
  );

  if (saved === undefined) delete process.env.WOW_SUBAGENT;
  else process.env.WOW_SUBAGENT = saved;
}

// ---- slice_guard: the pi `tool_call` interception (item 698) ----------------------------------
{
  const saved = process.env.WOW_SUBAGENT;
  const sliceGuard = (await import("../slice_guard.ts")).default;
  let handler: ((e: unknown) => Promise<{ block?: boolean; reason?: string } | undefined>) | undefined;
  sliceGuard({ on: (_ev: string, h: typeof handler) => (handler = h) } as never);
  const call = (toolName: string, input: Record<string, unknown>) => handler!({ type: "tool_call", toolName, input });
  process.env.WOW_SUBAGENT = "wow_slice";
  const b = await call("bash", { command: "sleep 90" });
  check("slice_guard: wow_slice bash sleep 90 is blocked", b?.block === true && String(b.reason).startsWith("slice-guard (wow_slice):"));
  check("slice_guard: wow_slice bash sleep 30 passes", (await call("bash", { command: "sleep 30" })) === undefined);
  const w = await call("wow_stack", { args: ["db", "s1", "UPDATE characters.characters SET level=80"] });
  check("slice_guard: wow_stack characters write is blocked", w?.block === true);
  check("slice_guard: wow_stack read passes", (await call("wow_stack", { args: ["db", "s1", "SELECT 1"] })) === undefined);
  process.env.WOW_SUBAGENT = "wow_tooling";
  check("slice_guard: another subagent is not guarded", (await call("bash", { command: "sleep 90" })) === undefined);
  delete process.env.WOW_SUBAGENT;
  check("slice_guard: the main session is never refused", (await call("bash", { command: "sleep 90" })) === undefined);
  if (saved !== undefined) process.env.WOW_SUBAGENT = saved;
}

console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
process.exit(failures ? 1 : 0);
