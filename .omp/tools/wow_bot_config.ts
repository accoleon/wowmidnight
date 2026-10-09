/**
 * wow_bot_config - a thin registration shim over `tools/bot-config/wow-bot-config`.
 *
 * The CLI owns the query vocabulary (`show`, `where`, `list`, `search`, `files`) and reads the key's
 * own comment block out of `configs/bots.d/bots.conf`. This shim maps nothing: `args` is the CLI's
 * argv verbatim, and `tools/bot-config/wow-bot-config --help` is the vocabulary.
 */

import { cliTool } from "./lib/cli.ts";

export default cliTool({
  name: "wow_bot_config",
  label: "WoW bot config",
  loadMode: "discoverable",
  cli: "tools/bot-config/wow-bot-config",
  description:
    "A `Bot.*` worldserver option, from its home `configs/bots.d/bots.conf` (the comment block IS the " +
    "reference), via `tools/bot-config/wow-bot-config`. Pass the CLI's argv in `args`: " +
    "`show <Key>` (the block + value), `where <Key>` (the C++ read sites), `list`, `search <regex>`, " +
    "`files`. `tools/bot-config/wow-bot-config --help` lists the flags.",
});
