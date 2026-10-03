# tools/bot-config — a `Bot.*` option, from its home

The framework's `Bot.*` worldserver keys live in **one** file, `configs/bots.d/bots.conf` (moved out of
`worldserver.conf.dist` on 2026-09-30, item 303), and each key's own comment block in that file is the
reference: description, default, and the behaviour the value drives. This CLI reads that block back, so
a question about one option does not start by reading the 98 KB file (or a hand-maintained copy of it).

```bash
tools/bot-config/wow-bot-config list                     # every Key = value (124 keys)
tools/bot-config/wow-bot-config list --grep Chrome       # only keys matching a regex
tools/bot-config/wow-bot-config show Bot.AutoLogin.Max   # the key's comment block + its value line
tools/bot-config/wow-bot-config where Bot.Avoid.Hazards  # the C++ read sites (grep -F under trinitycore/src)
tools/bot-config/wow-bot-config search hazard            # key name or comment block matches a regex
tools/bot-config/wow-bot-config files                    # which of conf / .dist / src exist
```

`--root <dir>` (or `$BOT_CONFIG_ROOT`) selects the repo root; `--conf PATH` reads another file;
`--json` is machine-readable. The omp device is `wow_bot_config` (`.omp/tools/wow_bot_config.ts`).

## Why it exists

* The conf's comment block **is** the documentation — the `wow-bot-config` skill used to re-list all 124
  keys, a hand-maintained duplicate that drifts. The skill now points here.
* `where` answers the trap directly: `ConfigMgr` looks a key up **by string**, and a key the code reads
  but the conf omits logs `Missing name …` on **every** read, not once per boot (patch 0080 read four
  keys on the per-bot tick: 125,016 lines in five minutes). So the tool finds the read sites, and the
  skill states the rule.

## Exit codes

`0` ok · `2` usage, no such key, or the conf is unreadable.
