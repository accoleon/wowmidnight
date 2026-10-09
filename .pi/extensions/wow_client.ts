/**
 * `wow_client` - drive a slice's headless game client (docs/dev-stacks.md -> Client slice), for the
 * pi coding agent.
 *
 * A thin, structured wrapper over ./client.sh - and the op list is NOT written here: the CLI prints
 * its own surface (`./client.sh --ops`), and this factory reads it at load to build the description
 * and the `op` enum. The hand-written list this file used to carry in omp had already rotted: at
 * `bf9aab8` it named 15 ops while `client.sh` dispatched 18 (item 328's `click`/`move`/`button` were
 * nowhere in the one place the model reads the vocabulary), and the client-action DSL's own ops
 * reached the script without ever reaching it. `client.sh --ops` also carries that DSL's vocabulary,
 * its actions, its tests and the recorded pixels, so `wow_client` can name them:
 *
 *   wow_client op=run-test        args=["enters-world"]
 *   wow_client op=client-actions  args=["character-select", "Amelia"]
 *
 * Screenshots and recordings come back as *paths*: `read` them to actually see the screen (the read
 * tool renders images), and `read` a `.mp4` for a bare preview grid plus metadata.
 *
 * Ported from `.omp/tools/wow_client.ts` (item 376). Difference from the omp port: the pi factory
 * is not handed a session `cwd`, so discovery walks up from `process.cwd()` (the directory pi was
 * started in), which is the repo root for a `wow_slice` subagent as it is for the main session;
 * `execute` still runs `./client.sh` in `ctx.cwd`.
 */
import { existsSync } from "node:fs";
import { StringEnum } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { type Static, Type } from "typebox";

import { boundedOut } from "../../tools/lib/bounded-out.ts";

type OpRow = { op: string; args: string; summary: string };
type Verb = { name: string; args: string; summary: string };
type DslFile = { name: string; doc: string; lines: number };
type Spot = { name: string; x: number; y: number; button: string; doc: string };
type Surface = {
  program?: string;
  ops?: OpRow[];
  dsl?: {
    verbs?: Verb[];
    actions?: DslFile[];
    tests?: DslFile[];
    spots?: Spot[];
    licence_rows?: Record<string, number>;
    error?: string;
  };
};

export type Exec = (
  c: string,
  a: string[],
  o?: { cwd?: string },
) => Promise<{ code?: number; stdout?: string; stderr?: string }>;

/**
 * The CLI's own surface, from the nearest ancestor that has the script. Never fatal: a tool that
 * cannot read its CLI must still say so usefully. The walk matters because a factory runs once per
 * session with *that session's* cwd - a slice agent's worktree (`stacks/active/<name>/tree`, four
 * levels under the repo root) has no `client.sh` in it.
 */
export async function discoverSurface(exec: Exec, startDir: string): Promise<Surface> {
  let dir = startDir;
  for (let depth = 0; depth <= 4; depth++) {
    try {
      const run = await exec("./client.sh", ["--ops"], { cwd: dir });
      if (run.code === 0) return JSON.parse(run.stdout ?? "") as Surface;
    } catch {
      // not here - try the parent
    }
    const parent = dir.replace(/\/+$/, "").replace(/\/[^/]+$/, "");
    if (!parent || parent === dir) break;
    dir = parent;
  }
  return {};
}

function dslDoc(dsl: NonNullable<Surface["dsl"]>): string {
  const verbs = dsl.verbs ?? [];
  const actions = dsl.actions ?? [];
  const tests = dsl.tests ?? [];
  const spots = dsl.spots ?? [];
  if (dsl.error !== undefined) {
    return `\n\nThe client-action DSL could not be read (${dsl.error}) - it lives in tools/client-testing/.`;
  }
  return (
    `\n\nThe client-action DSL (\`op=client-actions\` runs one action, \`op=run-test\` runs a file): one line per verb, ` +
    `\`@spot\` names a pixel recorded in tools/client-testing/spots.txt, \`$1\` is the argument.\n` +
    `  verbs (${verbs.length}): ${verbs.map((v) => v.name).join(", ") || "(none)"}\n` +
    `  actions: ${actions.map((a) => a.name).join(", ") || "(none)"}\n` +
    `  tests: ${tests.map((t) => t.name).join(", ") || "(none)"}\n` +
    `  recorded spots: ${spots.map((s) => s.name).join(", ") || "(none)"}\n` +
    `  (\`op=client-actions args=['--list']\` prints the verbs with their arguments and the spots with their pixels; ` +
    `\`args=['--dry-run']\` prints the commands a file would issue, without a stack)`
  );
}

export default async function wowClientExtension(pi: ExtensionAPI): Promise<void> {
  const surface = await discoverSurface(
    (c, a, o) => pi.exec(c, a, o),
    process.cwd(),
  );
  const ops = surface.ops ?? [];
  const dsl = surface.dsl ?? {};
  const verbs = dsl.verbs ?? [];
  const actions = dsl.actions ?? [];
  const tests = dsl.tests ?? [];
  const spots = dsl.spots ?? [];

  const opDoc =
    ops.length > 0
      ? ops.map((o) => `- ${o.op}${o.args ? ` ${o.args}` : ""} - ${o.summary}`).join("\n")
      : "- (the script did not answer `--ops`; run `./client.sh --help` for its op list)";

  const opParam =
    ops.length > 0
      ? StringEnum(ops.map((o) => o.op) as [string, ...string[]], {
          description:
            "which client.sh op to run (discovered from `./client.sh --ops`; its arguments are in the description)",
        })
      : Type.String({
          description: "which client.sh op to run (`./client.sh --help` lists them)",
        });

  const PARAMS = Type.Object({
    slice: Type.String({ description: "slice name, as in `./stack.sh list`" }),
    op: opParam,
    args: Type.Optional(
      Type.Array(Type.String(), {
        description:
          "extra arguments for that op, one element per token: ['--name','lfg-open'] · ['install'] · ['--grep','LFG'] · " +
          "['enters-world'] for run-test · ['character-select','Amelia'] for client-actions",
      }),
    ),
    wait: Type.Optional(
      Type.Number({
        description: "launch/enter-world: seconds to wait for readiness (client.sh defaults: 150 / 90)",
      }),
    ),
  });

  type Params = Static<typeof PARAMS>;

  pi.registerTool({
    name: "wow_client",
    label: "WoW client",
    description:
      "Drive a slice stack's headless WoW client. `launch` starts the launcher (auto-login from " +
      "login.txt) and waits until the client holds the world socket (~20 s); `enter-world` presses " +
      "Return and waits for characters.online; `shot` returns a PNG path (read it to see the screen) " +
      "and refuses a decorated or mis-sized window unless `--force` - the client renders into one " +
      "container-local, headless compositor (agent-only: no window, nothing on the host), so the " +
      "capture is client-area exact and a capture is how the client is seen. The slice must have been " +
      "created with `./stack.sh new <name> --with-client` (./stack.sh list shows the CLIENT column).\n\n" +
      "Ops (the CLI's own table; `args` is the CLI's `args` parameter, one element per token):\n" +
      opDoc +
      dslDoc(dsl),
    parameters: PARAMS,
    exposure: "deferred",

    async execute(_toolCallId, params: Params, signal, _onUpdate, ctx) {
      const argv = [params.slice, params.op];
      if (params.wait != null && (params.op === "launch" || params.op === "enter-world")) {
        argv.push("--wait", String(params.wait));
      }
      for (const a of params.args ?? []) argv.push(a);

      const run = await pi.exec("./client.sh", argv, { cwd: ctx.cwd, signal });
      const output = `${run.stdout ?? ""}${run.stderr ?? ""}`.trim();
      const ok = run.code === 0;

      // Bound what enters the conversation (roadmap item 384): the verdict, the first error and the
      // tail, with the full text still in `details.output` for anything that needs it.
      const shown = output ? boundedOut("./client.sh", run.code ?? 0, output) : "";
      return {
        content: [{ type: "text", text: shown || `(no output; exit ${run.code})` }],
        details: {
          slice: params.slice,
          op: params.op,
          exitCode: run.code,
          ok,
          // what this device was built from, so a stale read is visible rather than guessed
          discovered: {
            ops: ops.length,
            verbs: verbs.length,
            actions: actions.map((a) => a.name),
            tests: tests.map((t) => t.name),
          },
          hint: ok
            ? params.op === "shot"
              ? "the first line is the PNG path - read it to see the screen"
              : params.op === "addon"
                ? "the dump path is printed last; read it as JSON"
                : params.op === "client-actions" || params.op === "run-test"
                  ? "a test stops at the first failed assertion (exit 1) and names the line"
                  : undefined
            : "non-zero exit: read the output above (client.sh names the failing evidence)",
          output,
        },
        isError: !ok,
      };
    },
  });
}
