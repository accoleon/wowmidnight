/**
 * Selftest for the pi slice tools ported from `.omp/tools/` (item 376):
 *   - `lib/observe.ts`  the pure cleanups and the whole-file-scan helpers;
 *   - `wow_stack.ts`    the argv the tool hands to `./stack.sh` / `./dev-loop.sh` / `docker`.
 *
 *     bun run .pi/extensions/tests/tools.ts
 *
 * The pi runtime is not needed: the tool factory receives a stub `pi` whose `exec` records the
 * command line and returns a canned result. The contract worth pinning is the ARGV - the omp tools
 * exist precisely because a raw `bash` call gets `stack.sh logs`/`console`/`exec` wrong, so a port
 * that stops building the right argv must fail here, without docker.
 *
 * `extensions/tests/` is not loaded as an extension (no `index.ts`/manifest), matching the roadmap
 * selftest beside it.
 */
import { clean, shq, stripMysqlNoise, topLevelAlternatives } from "../lib/observe.ts";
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

const CWD = "/home/accoleon/wowmidnight";

/**
 * The pi tool factory with a stub `pi`. `respond` decides the result for each recorded call.
 */
function build(
  respond: (cmd: string, args: string[]) => ExecResult = () => ({ code: 0, stdout: "ok", stderr: "" }),
): { tool: Tool; calls: Call[] } {
  const calls: Call[] = [];
  const registered: Tool[] = [];
  const pi = {
    registerTool: (t: Tool) => registered.push(t),
    exec: async (cmd: string, args: string[]) => {
      calls.push({ cmd, args });
      return respond(cmd, args);
    },
  };
  (wowStack as unknown as (pi: unknown) => void)(pi);
  return { tool: registered[0], calls };
}

let failures = 0;
function check(name: string, ok: boolean, detail = ""): void {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok || !detail ? "" : `\n      ${detail}`}`);
  if (!ok) failures++;
}
const eq = (actual: unknown, expected: unknown): boolean =>
  JSON.stringify(actual) === JSON.stringify(expected);

// ---- lib/observe.ts: the pure helpers ---------------------------------------------------------
check("shq single-quotes and escapes", shq("a'b") === `'a'\\''b'`, shq("a'b"));
check("clean strips ANSI and CR", clean("\u001b[31mred\u001b[0m\r\nx") === "red\nx", JSON.stringify(clean("\u001b[31mred\u001b[0m\r\nx")));
check(
  "stripMysqlNoise drops only the password warning",
  stripMysqlNoise("mysql: [Warning] Using a password on the command line interface can be insecure.\n5") === "5",
);
check("topLevelAlternatives splits a|b", eq(topLevelAlternatives("a|b"), ["a", "b"]));
check("topLevelAlternatives keeps a group intact", eq(topLevelAlternatives("(a|b)|c"), ["(a|b)", "c"]));
check("topLevelAlternatives ignores a trivial pattern", eq(topLevelAlternatives("abc"), []));

// ---- a generic factory driver (sync or async), for the other ported tools ---------------------
async function buildExt(
  factory: (pi: unknown) => unknown,
  respond: (cmd: string, args: string[]) => ExecResult = () => ({ code: 0, stdout: "ok", stderr: "" }),
): Promise<{ tool: Tool; calls: Call[] }> {
  const calls: Call[] = [];
  const registered: Tool[] = [];
  const pi = {
    registerTool: (t: Tool) => registered.push(t),
    exec: async (cmd: string, args: string[]) => {
      calls.push({ cmd, args });
      return respond(cmd, args);
    },
  };
  await factory(pi);
  return { tool: registered[0], calls };
}

// ---- wow_stack: argv --------------------------------------------------------------------------
{
  const t = build();
  const ctx = { cwd: CWD };
  const sig = undefined;

  // list needs no slice
  await t.tool.execute("1", { op: "list" }, sig, undefined, ctx);
  check("list -> ./stack.sh list", eq(t.calls.at(-1), { cmd: "./stack.sh", args: ["list"] }), JSON.stringify(t.calls.at(-1)));

  // new, the full flag set
  await t.tool.execute(
    "2",
    {
      op: "new",
      slice: "s",
      bots: 5,
      max: 6,
      branch: "slice/manual",
      from: "bots",
      cloneData: true,
      withBnetserver: true,
      withClient: true,
      noWait: true,
      launch: true,
      noSweep: true,
    },
    sig,
    undefined,
    ctx,
  );
  check(
    "new maps every flag to stack.sh",
    eq(t.calls.at(-1), {
      cmd: "./stack.sh",
      args: [
        "new",
        "s",
        "--bots",
        "5",
        "--max",
        "6",
        "--branch",
        "slice/manual",
        "--from",
        "bots",
        "--clone-data",
        "--with-bnetserver",
        "--with-client",
        "--no-wait",
        "--launch",
        "--no-sweep",
      ],
    }),
    JSON.stringify(t.calls.at(-1)),
  );

  // build goes to dev-loop.sh with --stack (never the live stack)
  await t.tool.execute("3", { op: "build", slice: "s", sqlOnly: true }, sig, undefined, ctx);
  check(
    "build -> ./dev-loop.sh --stack s --sql",
    eq(t.calls.at(-1), { cmd: "./dev-loop.sh", args: ["--stack", "s", "--sql"] }),
    JSON.stringify(t.calls.at(-1)),
  );

  // a slice op without a slice is refused before any exec
  const before = t.calls.length;
  let threw = "";
  try {
    await t.tool.execute("4", { op: "status" }, sig, undefined, ctx);
  } catch (e) {
    threw = (e as Error).message;
  }
  check("a slice op with no slice throws", threw.includes("needs a slice name") && t.calls.length === before, threw);

  // rm --stale needs no slice
  await t.tool.execute("5", { op: "rm", staleHours: 2 }, sig, undefined, ctx);
  check("rm --stale maps to stack.sh rm --stale 2", eq(t.calls.at(-1), { cmd: "./stack.sh", args: ["rm", "--stale", "2"] }), JSON.stringify(t.calls.at(-1)));

  // exec uses docker exec -i (not stack.sh exec, which is -it)
  await t.tool.execute("6", { op: "exec", slice: "s", args: ["ls", "-la"] }, sig, undefined, ctx);
  check(
    "exec -> docker exec -i wow-s-worldserver",
    eq(t.calls.at(-1), { cmd: "docker", args: ["exec", "-i", "wow-s-worldserver", "ls", "-la"] }),
    JSON.stringify(t.calls.at(-1)),
  );

  // logs worldserver without grep is a bounded tail
  await t.tool.execute("7", { op: "logs", slice: "s", lines: 99 }, sig, undefined, ctx);
  check(
    "logs (no grep) -> tail -n 99 Server.log",
    eq(t.calls.at(-1), {
      cmd: "tail",
      args: ["-n", "99", "stacks/active/s/logs/worldserver/Server.log"],
    }),
    JSON.stringify(t.calls.at(-1)),
  );

  // logs with grep is a real whole-file scan, through bash
  await t.tool.execute("8", { op: "logs", slice: "s", grep: "ERROR", match: "count" }, sig, undefined, ctx);
  check(
    "logs grep= is a whole-file grep -aE, never a tail window",
    t.calls.at(-1)?.cmd === "bash" && String(t.calls.at(-1)?.args[1]).includes("grep -a") &&
      String(t.calls.at(-1)?.args[1]).includes("Server.log"),
    JSON.stringify(t.calls.at(-1)),
  );

  // db selects a schema first and strips the mysql warning
  const tdb = build(() => ({
    code: 0,
    stdout: "x\n",
    stderr: "mysql: [Warning] Using a password on the command line interface can be insecure.\n",
  }));
  const dbr = await tdb.tool.execute("9", { op: "db", slice: "s", query: "SELECT 1;" }, sig, undefined, ctx);
  check(
    "db -> stack.sh db s 'USE `characters`; …' with the warning stripped",
    eq(tdb.calls.at(-1), { cmd: "./stack.sh", args: ["db", "s", "USE `characters`; SELECT 1;"] }) &&
      !String(dbr.content[0].text).includes("Warning"),
    JSON.stringify(tdb.calls.at(-1)),
  );

  // a non-zero exit is isError, with the CLI's own words
  const tbad = build(() => ({ code: 1, stdout: "", stderr: "no slice 'x'" }));
  const bad = await tbad.tool.execute("10", { op: "status", slice: "x" }, sig, undefined, ctx);
  check("a non-zero exit is isError with the failing evidence", bad.isError === true && bad.content[0].text.includes("no slice 'x'"), JSON.stringify(bad.content));
}

// ---- wow_client: discovery + argv -------------------------------------------------------------
{
  // Discovery walks up to the nearest ancestor that answers `./client.sh --ops`.
  const repo = CWD.replace(/\/+$/, "");
  const tried: string[] = [];
  const surface = await discoverSurface(
    async (_cmd, _args, opts) => {
      tried.push(opts?.cwd ?? "");
      return opts?.cwd === repo
        ? { code: 0, stdout: JSON.stringify({ ops: [{ op: "status", args: "", summary: "the state" }] }) }
        : { code: 127, stdout: "", stderr: "no such file" };
    },
    `${repo}/stacks/active/347-mail/tree`,
  );
  check(
    "a slice-tree cwd walks up to the repo root and still discovers the op table",
    surface.ops?.length === 1 && tried.at(-1) === repo,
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
      wc.content[0].text === "done",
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
    blocked.isError !== true && blocked.content[0].text === "BLOCKED",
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
  check("wow_status quick -> status.sh --quick", eq(t.calls.at(-1), { cmd: "tools/status/status.sh", args: ["--quick"] }), JSON.stringify(t.calls.at(-1)));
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
  let refused = "";
  try {
    await t.tool.execute("l1", { op: "console", command: "server info" }, undefined, undefined, { cwd: CWD });
  } catch (e) {
    refused = (e as Error).message;
  }
  check("wow_live console is refused in a subagent", refused.includes("wow_slice") && t.calls.length === 0, refused);

  // db is a read and stays open; it goes through docker exec with the warning stripped
  const t2 = await buildExt(wowLive, () => ({ code: 0, stdout: "n\n", stderr: "" }));
  await t2.tool.execute("l2", { op: "db", query: "SELECT 1;" }, undefined, undefined, { cwd: CWD });
  check(
    "wow_live db stays available and selects the schema",
    eq(t2.calls.at(-1), {
      cmd: "docker",
      args: ["exec", "wowmidnight-db", "mysql", "-uroot", "-ptrinitycore", "-e", "USE `characters`; SELECT 1;"],
    }),
    JSON.stringify(t2.calls.at(-1)),
  );

  if (saved === undefined) delete process.env.WOW_SUBAGENT;
  else process.env.WOW_SUBAGENT = saved;
}

console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
process.exit(failures ? 1 : 0);
