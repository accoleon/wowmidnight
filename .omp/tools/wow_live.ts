/**
 * wow_live - a thin registration shim over `tools/observe/observe live …`.
 *
 * After items 381/382 the observe CLI is the ONE implementation of console/db/logs/exec/ready (the
 * pty watchdog, the whole-file scan, the schema default, the readiness gate); `.omp/tools/lib/
 * observe.ts` was a second copy and is gone. This shim prepends the `live` target and forwards the
 * rest of `args` verbatim.
 *
 * The live console is the main session's (`AGENTS.md`, *Safety contract* #4): a subagent session is
 * refused here, the same boundary `tools/hooks/claude-pretooluse.ts` enforces for the CLI path.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

import { runCli } from "./lib/cli.ts";
import { boundedOut } from "../../tools/lib/bounded-out.ts";
import { subagentName } from "./lib/subagent_guard.ts";

const CLI = "tools/observe/observe";

type Pi = {
  cwd: string;
  exec: (file: string, argv: string[], options?: { cwd?: string; signal?: AbortSignal }) => Promise<{ code?: number; stdout?: string; stderr?: string }>;
  zod: any; // eslint-disable-line @typescript-eslint/no-explicit-any
};

const factory: CustomToolFactory = ((pi: Pi) => ({
  name: "wow_live",
  label: "WoW live stack",
  description:
    "Read the LIVE stack (the human's: published ports, the full bot pool) through " +
    "`tools/observe/observe live …`. Pass the observe CLI's argv in `args`: `console [--wait S] " +
    "'<line>'`, `db [--database D] '<sql>'`, `logs [--what …] [--grep RE] [--lines N] [--match …]`, " +
    "`exec [--timeout S] -- <cmd…>`, `ready [--wait S] [--marker TEXT]`. `console` is MAIN SESSION " +
    "ONLY (refused in a subagent); it never builds, deploys or restarts. " +
    "`tools/observe/observe --help` is the full vocabulary.",
  loadMode: "discoverable",
  parameters: pi.zod.object({
    args: pi.zod
      .array(pi.zod.string())
      .optional()
      .describe(
        "argv for `tools/observe/observe live` - the op first (`console`, `db`, `logs`, `exec`, `ready`), then its flags. `tools/observe/observe --help` lists them.",
      ),
  }),
  async execute(_id: string, params: { args?: string[] }, _onUpdate: unknown, ctx: unknown, signal?: AbortSignal) {
    const argv = ["live", ...(params.args ?? [])];
    if (argv[1] === "console") {
      const sessionManager = (ctx as { sessionManager?: unknown } | undefined)?.sessionManager;
      const agent = await subagentName(pi, sessionManager);
      if (agent !== undefined) {
        throw new Error(
          `the live console belongs to the main session, and this tool is running in the **${agent}** ` +
            `subagent session, which owns one slice and nothing else (\`AGENTS.md\`, *Safety contract* #4). ` +
            `Drive your own stack with \`wow_stack\`; \`wow_live\` db/logs/ready stay available here.`,
        );
      }
    }
    const r = await runCli(pi, CLI, argv, signal);
    // The bounded contract (roadmap item 384): the human text keeps the verdict, the first error
    // and the tail; `details.output` stays the full, authoritative text.
    const shown = r.output ? boundedOut(CLI, r.exitCode, r.output) : "";
    return {
      content: [{ type: "text", text: shown || `(no output; exit ${r.exitCode})` }],
      details: { command: `${CLI} ${argv.join(" ")}`, exitCode: r.exitCode, ok: r.ok, timedOut: r.timedOut, output: r.output },
      isError: !r.ok,
    };
  },
})) as unknown as CustomToolFactory;

export default factory;
