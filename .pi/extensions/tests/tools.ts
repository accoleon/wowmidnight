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

console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
process.exit(failures ? 1 : 0);
