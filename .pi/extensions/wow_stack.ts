/**
 * `wow_stack` - a thin registration shim over `./stack.sh`, for the pi coding agent.
 *
 * Every stack operation this device used to re-derive (the `logs` whole-file scan, the `console` pty
 * watchdog, `exec` without a tty, `db` with a default schema) lives in the CLI now: `./stack.sh`
 * delegates observation to `tools/observe/observe` (items 381/382), and `tools/observe/observe` is
 * the ONE implementation. This shim maps no args: `args` is the CLI's argv verbatim (slice then op),
 * and `./stack.sh --help` is the vocabulary.
 *
 * A slice *build* is `./dev-loop.sh --stack <name>` (its own CLI; not wrapped here so the tool stays
 * one CLI). The result carries `timedOut: true` iff the CLI exited 124 (GNU `timeout`) or 137
 * (SIGKILL after `timeout -k`).
 *
 * Ported from `.omp/tools/wow_stack.ts` (item 383), which became the same thin shim; the shared
 * root resolver and result mapping are `.pi/extensions/lib/cli.ts`.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

import { registerCliTool } from "./lib/cli.ts";

export default function wowStackExtension(pi: ExtensionAPI): void {
  registerCliTool(pi, {
    name: "wow_stack",
    label: "WoW slice stack",
    cli: "./stack.sh",
    description:
      "Own and drive a per-slice stack (docs/dev-stacks.md) through `./stack.sh`. Pass the CLI's argv " +
      "in `args`: `list`, `live`, `template`, `new <name> …`, `status <name>`, `logs <name> …`, " +
      "`console <name> [line]`, `db <name> \"<sql>\"`, `bots <name>`, `exec <name> …`, `up|down <name>`, " +
      "`rm <name>|--all|--stale N`. `logs`/`console`/`exec` delegate to `tools/observe/observe` (the ONE " +
      "observer). A slice build is `./dev-loop.sh --stack <name>` (`--help` there) - never a dev-loop " +
      "without `--stack`. `./stack.sh --help` is the full vocabulary; the result sets `timedOut` from a " +
      "124/137 exit.",
  });
}
