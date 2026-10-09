/**
 * wow_sql_migration - a thin registration shim over `tools/sql-migration/wow-sql-migration`.
 *
 * The CLI is the ONE implementation of the DB updater's ordering rules; the promote guard runs the
 * same `check --json`. This shim maps nothing: `args` is the CLI's argv verbatim (`next`, `check`,
 * `ledger` plus their flags), and `tools/sql-migration/wow-sql-migration --help` is the vocabulary.
 * Exit 1 is a findings answer (`check`), 2 usage/ledger, 3 next-id overflow.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_sql_migration",
  label: "WoW SQL migration",
  loadMode: "discoverable",
  cli: "tools/sql-migration/wow-sql-migration",
  description:
    "This repo's SQL migration questions, from the ONE implementation of the updater's rules " +
    "(`tools/sql-migration/wow-sql-migration`). Pass the CLI's argv in `args`: `next` (the next free, " +
    "newer id and where to create it), `check` (are the scanned streams safe to boot?), `ledger` " +
    "(what the applied `updates` table says). `--json` is the machine form `framework/lib/guards.mjs` " +
    "consumes. Exit 1 = findings/blocked, 2 = usage/ledger, 3 = next-id overflow. " +
    "`tools/sql-migration/wow-sql-migration --help` lists the flags.",
});
