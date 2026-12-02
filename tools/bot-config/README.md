# tools/bot-config — a `Bot.*` option, from its home

The framework's `Bot.*` worldserver keys live in **one** file, `configs/bots.d/bots.conf`, and each key's own comment block in that file is the
reference: description, default, and the behaviour the value drives. This CLI reads that block back, so
a question about one option does not start by reading the 98 KB file (or a hand-maintained copy of it).

```bash
tools/bot-config/wow-bot-config list                     # every Key = value (124 keys)
tools/bot-config/wow-bot-config list --grep Chrome       # only keys matching a regex
tools/bot-config/wow-bot-config show Bot.AutoLogin.Max   # the key's comment block + its value line
tools/bot-config/wow-bot-config where Bot.Avoid.Hazards  # the C++ read sites (grep -F under trinitycore/src)
tools/bot-config/wow-bot-config search hazard            # key name or comment block matches a regex
tools/bot-config/wow-bot-config files                    # which of conf / .dist / src exist
tools/bot-config/wow-bot-config drift                    # conf keys vs the keys the C++ reads (exit 1 on drift)
```

`--root <dir>` (or `$BOT_CONFIG_ROOT`) selects the repo root; `--conf PATH` reads another file;
`--json` is machine-readable.

## drift

`drift` compares the conf's `Bot.*` keys with the `"Bot.X"` literals the C++ passes to a config read. It reads
the committed `--rev` (default `bots`) of the `trinitycore` clone through `git grep`/`git show`, so a dirty
tree changes nothing; `--src DIR` reads a plain directory instead (the selftest's fixtures). A read is a
`sConfigMgr->Get{Bool,Int,Float,String}Default("Bot.X", ...)` or a call to a wrapper whose string parameter
reaches one (found from the source: `Cfg`, `ConfigSecondsToMs`). One line per finding, `<kind>\t<key>\t<detail>`
(`--json` for a list of objects); no output and exit 0 when there is none.

| kind | meaning |
|---|---|
| `missing` | read by the C++, no `Key =` line in the conf (`Missing name` on every read) |
| `unread` | in the conf, read by nothing; a key under a prefix the C++ builds (`"Bot.P." + name + "."`) counts as read |
| `renamed` | an old name from the C++ `RENAMED_KEYS` table is in the conf; old names are never counted as reads |
| `default` | the key's `Default:` comment differs from the C++ default (numeric compare, `true`/`false` as 1/0); a non-literal C++ default, or a `Default:` line shared by several keys or listing several values, is skipped |
| `conflict` | one key is read with different literal defaults |

The value line is the tuned value and is not compared with the C++ default.

## Why it exists

* The conf's comment block **is** the documentation ; the `wow-bot-config` skill points here instead of re-listing the keys.
* `where` answers the trap directly: `ConfigMgr` looks a key up **by string**, and a key the code reads
  but the conf omits logs `Missing name …` on **every** read, so a key read on the per-bot tick floods the log. So the tool finds the read sites, and the
  skill states the rule.

## Exit codes

`0` ok (`drift`: none) · `1` `drift` found drift · `2` usage, no such key, or the conf is unreadable.
