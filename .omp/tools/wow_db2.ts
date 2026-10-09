/**
 * wow_db2 - a thin registration shim over `dev-tools/wowdb2/bin/wowdb2`.
 *
 * The Python package `dev-tools/wowdb2/` is the ONE reader (layouts generated from TrinityCore's
 * own DB2 metadata). This shim maps nothing: `args` is the CLI's argv verbatim (`tables`, `fields`,
 * `get`, `find`, `item`, `quest`, `check` plus flags), and `dev-tools/wowdb2/bin/wowdb2 --help` is
 * the vocabulary.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_db2",
  label: "WoW DB2",
  loadMode: "discoverable",
  cli: "dev-tools/wowdb2/bin/wowdb2",
  description:
    "Query the client's DB2 files (`data/dbc/enUS/*.db2`) - items, spells, quests and more - via " +
    "`dev-tools/wowdb2/bin/wowdb2`, whose layouts are generated from TrinityCore's own " +
    "`DB2Metadata.h`/`DB2LoadInfo.h`. Pass the CLI's argv in `args`: `tables`, `fields <table>`, " +
    "`get <table> --id N`, `find <table> --where F=V`, `item <id>`, `quest <id>`, `check`. " +
    "`dev-tools/wowdb2/bin/wowdb2 --help` lists the flags.",
});
