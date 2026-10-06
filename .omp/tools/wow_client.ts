import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/**
 * wow_client - drive a slice's headless game client (docs/dev-stacks.md -> Client slice).
 *
 * A thin, structured wrapper over ./client.sh - and the op list is NOT written here: the CLI prints
 * its own surface (`./client.sh --ops`), and this factory reads it at load to build the description
 * and the `op` enum.  The hand-written list this file used to carry had already rotted: at `bf9aab8`
 * it named 15 ops while `client.sh` dispatched 18 (item 328's `click`/`move`/`button` were nowhere in
 * the one place the model reads the vocabulary), and the client-action DSL's own ops reached the
 * script without ever reaching it.  `client.sh --ops` also carries that DSL's vocabulary, its
 * actions, its tests and the recorded pixels, so `wow_client` can name them:
 *
 *   wow_client op=run-test        args=["enters-world"]
 *   wow_client op=client-actions  args=["character-select", "Amelia"]
 *
 * Screenshots and recordings come back as *paths*: `read` them to actually see the screen (the read
 * tool renders images), and `read` a `.mp4` for a bare preview grid plus metadata.
 */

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

type Exec = (c: string, a: string[], o?: { cwd?: string }) => Promise<{ code?: number; stdout?: string }>;

/**
 * The CLI's own surface, from the nearest ancestor that has the script.  Never fatal: a tool that
 * cannot read its CLI must still say so usefully.  The walk matters because a factory runs once per
 * session with *that session's* cwd - a slice agent works in `stacks/active/<name>/tree` (four levels
 * under the repo root, no `client.sh` in it) and would otherwise get the degraded, list-less device.
 */
async function discover(pi: { cwd: string; exec: Exec }): Promise<Surface> {
  let dir = pi.cwd;
  for (let depth = 0; depth <= 4; depth++) {
    try {
      const run = await pi.exec("./client.sh", ["--ops"], { cwd: dir });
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

const factory: CustomToolFactory = async (pi) => {
  const surface = await discover(pi);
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

  const dslDoc =
    dsl.error !== undefined
      ? `\n\nThe client-action DSL could not be read (${dsl.error}) - it lives in tools/client-testing/.`
      : `\n\nThe client-action DSL (\`op=client-actions\` runs one action, \`op=run-test\` runs a file): one line per verb, ` +
        `\`@spot\` names a pixel recorded in tools/client-testing/spots.txt, \`$1\` is the argument.\n` +
        `  verbs (${verbs.length}): ${verbs.map((v) => v.name).join(", ") || "(none)"}\n` +
        `  actions: ${actions.map((a) => a.name).join(", ") || "(none)"}\n` +
        `  tests: ${tests.map((t) => t.name).join(", ") || "(none)"}\n` +
        `  recorded spots: ${spots.map((s) => s.name).join(", ") || "(none)"}\n` +
        `  (\`op=client-actions args=['--list']\` prints the verbs with their arguments and the spots with their pixels; ` +
        `\`args=['--dry-run']\` prints the commands a file would issue, without a stack)`;

  const opParam =
    ops.length > 0
      ? pi.zod
          .enum(ops.map((o) => o.op) as unknown as [string, ...string[]])
          .describe("which client.sh op to run (discovered from `./client.sh --ops`; its arguments are in the description)")
      : pi.zod.string().describe("which client.sh op to run (`./client.sh --help` lists them)");

  return {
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
      dslDoc,
    parameters: pi.zod.object({
      slice: pi.zod.string().describe("slice name, as in `./stack.sh list`"),
      op: opParam,
      args: pi.zod
        .array(pi.zod.string())
        .optional()
        .describe(
          "extra arguments for that op, one element per token: ['--name','lfg-open'] · ['install'] · ['--grep','LFG'] · " +
            "['enters-world'] for run-test · ['character-select','Amelia'] for client-actions",
        ),
      wait: pi.zod
        .number()
        .optional()
        .describe("launch/enter-world: seconds to wait for readiness (client.sh defaults: 150 / 90)"),
    }),

    async execute(toolCallId, params, _onUpdate, _ctx, signal) {
      const argv = [params.slice, params.op];
      if (params.wait != null && (params.op === "launch" || params.op === "enter-world")) {
        argv.push("--wait", String(params.wait));
      }
      for (const a of params.args ?? []) argv.push(a);

      const run = await pi.exec("./client.sh", argv, { cwd: pi.cwd, signal });
      const output = `${run.stdout ?? ""}${run.stderr ?? ""}`.trim();
      const ok = run.code === 0;

      // Bound what enters the conversation: the ops that print a lot (logs/addon dump) can be asked to
      // be terse, and the full text is still in the tool result details for anything that needs it.
      const shown = output.length > 4000 ? `${output.slice(0, 4000)}\n…(truncated; see details.output)` : output;
      return {
        content: [{ type: "text", text: shown || `(no output; exit ${run.code})` }],
        details: {
          slice: params.slice,
          op: params.op,
          exitCode: run.code,
          ok,
          // what this device was built from, so a stale read is visible rather than guessed
          discovered: { ops: ops.length, verbs: verbs.length, actions: actions.map((a) => a.name), tests: tests.map((t) => t.name) },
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
  };
};

export default factory;
