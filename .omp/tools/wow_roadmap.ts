/**
 * wow_roadmap - a thin registration shim over `tools/roadmap/roadmap`.
 *
 * The CLI is the ONE implementation of the roadmap item rules (`$RUNTIME_ROOT/roadmap/items.sqlite`, outside git since item 721, tool-only);
 * it owns its operation vocabulary (`list`, `search`, `ids`, `show`, `add`, `done`, `record`,
 * `import`, `dump`, `check`, `next-id`, `stats`, `vocab`, `setup-git`), its `--json`/`--fields`
 * projections and its exit codes. This file maps no args and reprints no summary: `args` is the
 * CLI's argv verbatim, and `tools/roadmap/roadmap --help` is the vocabulary.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_roadmap",
  label: "WoW roadmap",
  loadMode: "discoverable",
  cli: "tools/roadmap/roadmap",
  description:
    "The roadmap item index, from the ONE implementation (`tools/roadmap/roadmap`, master " +
    "`$RUNTIME_ROOT/roadmap/items.sqlite`, a tool-only SQLite database outside git). Pass the CLI's argv in `args`: " +
    "`list` (default: open .. promoting, by priority), `search <regex>`, `ids`, `show <num>`, `add`, " +
    "`done <num> --evidence …`, `record <num> --<field> …`, `import`, `dump`, `check`, `next-id`, " +
    "`stats`, `vocab`. `tools/roadmap/roadmap --help` lists every flag (`--json`, `--fields`, " +
    "`--brief`, `--status`, `--all`, `--limit`, …). Exit 1 from `check` is a findings answer, not a " +
    "tool failure. `docs/roadmap-format.md` is the vocabulary contract.",
});
