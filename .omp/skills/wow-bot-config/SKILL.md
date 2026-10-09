---
name: wow-bot-config
description: The `Bot.*` worldserver options live in one file, `configs/bots.d/bots.conf` — read a key's own comment block with `tools/bot-config/wow-bot-config show <Key>` instead of a hand-kept table. Use when configuring or tuning the bot framework.
---

### Configuration (`Bot.*`) — the conf is the reference

**There is no table of keys in this skill.** All `Bot.*` options live in **`configs/bots.d/bots.conf`**
(124 keys), and each key carries its own comment block there: what it does, its default, and the
behaviour the value drives. Read it back per key with the one implementation,
`tools/bot-config/wow-bot-config`:

| need | do |
|---|---|
| one option | `tools/bot-config/wow-bot-config show Bot.AutoLogin.Max` — the block + the value line (a key that shares a block, e.g. `Bot.Test.Class`, still returns it) |
| where the code reads it | `tools/bot-config/wow-bot-config where Bot.Avoid.Hazards` — `grep -F` the literal key under `trinitycore/src` |
| every key | `tools/bot-config/wow-bot-config list` · `list \| grep Chrome` |
| a concept ("hazard", "travel", "dungeon") | `tools/bot-config/wow-bot-config search hazard` — key name *and* comment block |

### The rules the conf cannot state

* **Where the keys live.** `configs/bots.d/bots.conf` **only** — not `worldserver.conf.dist`, not
  `configs/worldserver.conf` (both carry zero `Bot.*` today; the `.dist`'s `Bot.` lines are upstream's
  `AuctionHouseBot.*`). They moved there on 2026-09-30 (item 303) so the framework's keys stop living in
  a file upstream owns. `stack.sh new` copies `configs/`, so the file travels into every slice.
* **The file loads as an additional config *directory*.** `docker-compose.yml` passes
  `--config-dir /configs/bots.d` and `ConfigMgr::LoadAdditionalDir` merges it (`src/server/Main.cpp`).
  Its `[worldserver]` header is load-bearing: `LoadInitial` reads the file's first section only, so a
  file without one loads **nothing** (and still prints "Loaded additional config file") — exactly how it
  first shipped, flooding `Missing name Bot.Enabled`.
* **A `Bot.*` key the code reads but the conf omits floods `Missing name …` on EVERY read**, not once
  per boot (`ConfigMgr::GetOption` logs per call). Patch 0080 read four `Bot.Dungeon.*` keys on the
  per-bot tick and the live stack wrote **125 016** such lines in five minutes. Add the key with its
  value to `configs/bots.d/bots.conf`; `tools/bot-config/wow-bot-config where <Key>` shows the reads.
* **A key the code does not read must not be in the conf** — it is a claim the framework does not honor.
* `.reload config` re-reads the file; a key read per tick takes effect on the next tick.

### Accounts and lifecycle

Bots are ordinary characters on their own game account, driven by a socket-less `WorldSession`. The
account is a **normal** Battle.net/game account — no GM flag, no password special-casing, created the
way `.bnetaccount create` would. The values in `configs/bots.d/bots.conf` are the **live** ones; a
slice's copy is its own (`--bots N` sets `Bot.AutoLogin.Min`/`Max` together — `stack.sh`, item 58).
