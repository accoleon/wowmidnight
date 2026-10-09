/**
 * `wow_live` - a thin registration shim over `tools/observe/observe live …`, for the pi coding agent.
 *
 * After items 381/382 the observe CLI is the ONE implementation of console/db/logs/exec/ready (the
 * pty watchdog, the whole-file scan, the schema default, the readiness gate); the pi extension's
 * duplicate observe module was deleted with item 383. This shim prepends the `live` target and
 * forwards the rest of `args` verbatim.
 *
 * The live console is the main session's (`AGENTS.md`, *Safety contract* #4): a subagent session is
 * refused here (`lib/subagent_guard.ts`, marker `WOW_SUBAGENT`), the same boundary the CLI path
 * enforces with `tools/hooks/claude-pretooluse.ts`.
 *
 * Ported from `.omp/tools/wow_live.ts` (item 383), which became the same thin shim; the shared root
 * resolver and result mapping are `.pi/extensions/lib/cli.ts`.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

import { registerCliTool } from "./lib/cli.ts";
import { subagentName } from "./lib/subagent_guard.ts";

const CLI = "tools/observe/observe";

export default function wowLiveExtension(pi: ExtensionAPI): void {
  registerCliTool(pi, {
    name: "wow_live",
    label: "WoW live stack",
    cli: CLI,
    prepend: ["live"],
    description:
      "Read the LIVE stack (the human's: published ports, the full bot pool) through " +
      "`tools/observe/observe live …`. Pass the observe CLI's argv in `args`: `console [--wait S] " +
      "'<line>'`, `db [--database D] '<sql>'`, `logs [--what …] [--grep RE] [--lines N] [--match …]`, " +
      "`exec [--timeout S] -- <cmd…>`, `ready [--wait S] [--marker TEXT]`. `console` is MAIN SESSION " +
      "ONLY (refused in a subagent); it never builds, deploys or restarts. " +
      "`tools/observe/observe --help` is the full vocabulary.",
    before(argv) {
      if (argv[1] !== "console") return;
      const agent = subagentName();
      if (agent !== undefined) {
        throw new Error(
          `the live console belongs to the main session, and this tool is running in the **${agent}** ` +
            `subagent session, which owns one slice and nothing else (\`AGENTS.md\`, *Safety contract* #4). ` +
            `Drive your own stack with \`wow_stack\`; \`wow_live\` db/logs/ready stay available here.`,
        );
      }
    },
  });
}
