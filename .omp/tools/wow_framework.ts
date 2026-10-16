/**
 * wow_framework - a thin registration shim over `tools/framework/framework`.
 *
 * The framework hand-off workflow (`integration`, `promotion`, `prune`, `cores`) is one CLI, and
 * `framework/lib/guards.mjs` is the ONE implementation of every gate (`framework/work.sh` runs the
 * same one). This shim maps nothing: `args` is the CLI's argv verbatim (`<concern> <verb>`), and
 * `tools/framework/framework --help` is the vocabulary. Integration/promotion/prune mutate the live
 * surface and are the main session's - a subagent is refused by `tools/hooks/claude-pretooluse.ts`.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_framework",
  label: "Framework workflow",
  cli: "tools/framework/framework",
  description:
    "The framework hand-off workflow via `tools/framework/framework`: " +
    "`integration report|check|integrate`, `promotion report|check|promote`, `prune report|prune`, " +
    "`cores pull|status|mine`. Pass the CLI's argv in `args` (the concern then the verb). Every gate is " +
    "implemented once in `framework/lib/guards.mjs`, so the CLI and `framework/work.sh` refuse exactly " +
    "the same things. Integration/promotion/prune mutate the live surface and belong to the MAIN " +
    "session; a subagent gets a refusal. `tools/framework/framework --help` lists the verbs; " +
    "`framework/README.md` and `skill://wow-packaging` are the detail.",
});
