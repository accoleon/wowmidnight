/**
 * wow_traps - a thin registration shim over `tools/traps/traps`.
 *
 * The CLI owns the registry vocabulary (`list`, `search`, `show`, `vocab`, `check`, `render`), the
 * `--status`/`--fields`/`--limit` flags and the exit codes. This shim maps nothing: `args` is the
 * CLI's argv verbatim, and `tools/traps/traps --help` is the vocabulary.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_traps",
  label: "WoW traps",
  loadMode: "discoverable",
  cli: "tools/traps/traps",
  description:
    "The trap registry - the machine form of `docs/traps.md` - from `tools/traps/traps` over " +
    "`tools/traps/registry.jsonl`. Pass the CLI's argv in `args`: `list`, `search <regex>`, " +
    "`show <id>`, `vocab`, `check` (validator; exit 1 = findings), `render`. " +
    "`tools/traps/traps --help` lists the flags (`--json`, `--status`, `--fields`, `--limit`, " +
    "`--no-narrative`).",
});
