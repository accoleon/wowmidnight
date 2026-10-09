/**
 * wow_status - a thin registration shim over `tools/status/status.sh`.
 *
 * The CLI runs the probe set and is the ONE place the timeout/summary lines are formatted. This shim
 * passes its output straight through (the summary line and any `[timed out after Ns]` line included)
 * and sets `timedOut` only from a real 124/137 exit - never a hard-coded false. `args` is the CLI's
 * argv verbatim (`--quick`, `--dry-run`); `tools/status/status.sh --help` lists them.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_status",
  label: "WoW status",
  cli: "tools/status/status.sh",
  description:
    "The repo's live status/drift snapshot in one call (read-only) from `tools/status/status.sh`. " +
    "Pass the CLI's argv in `args`: `--quick` drops the slow bundle replay, `--dry-run` prints the " +
    "labelled command list. The output ends with `probes: N ok, M failed, K timed out`, and a probe " +
    "that hits its cap prints `[timed out after Ns]`. Use it instead of re-typing the command list; " +
    "the log tail it cannot do and the full build/deploy/DB/GM set are `docs/operations.md`.",
});
