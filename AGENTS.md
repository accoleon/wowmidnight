# WoW: Midnight — TrinityCore Docker stack + player-bot framework (project context)

> **Where things are recorded.** This file = current state, architecture, configuration and
> commands. [`ROADMAP.md`](ROADMAP.md) = **open work only** (status + what it needs + the
> decisions waiting on the user) and [`ROADMAP-done.md`](ROADMAP-done.md) = **delivered items
> only** (one line each + the artifact that carries it), both under the **same item numbering**,
> so "item 5" resolves in one of them. They are status lists on purpose; the designs, the live
> evidence and the traps are verbatim in
> [`docs/history/`](docs/history/) — `roadmap-narrative.md` and `roadmap-done-narrative.md`
> (moved out 2026-09-27), `framework-log.md`, `roadmap-handoffs.md`. `docs/` = tool guides
> ([`build-tooling.md`](docs/build-tooling.md), [`dev-stacks.md`](docs/dev-stacks.md),
> [`bot-questing-strategy.md`](docs/bot-questing-strategy.md),
> [`bot-autogearing.md`](docs/bot-autogearing.md)). `*-findings.md` at the root = reference mines
> (proprietary repacks and third-party forks). `dev-tools/wowdb2` = client-data queries.
> **Reading order for a new task:** the *TL;DR* table below, then the section for the subsystem you
> touch, then the matching `ROADMAP-done.md` item. The append-only, patch-ordered narrative that used
> to make this file 6 000 lines long is now in
> [`docs/history/framework-log.md`](docs/history/framework-log.md) (verbatim) — read it only when you
> need to know *how* a decision was reached.
>
> **Extended 2026-09-28: the reference sections became skills.** Everything a session needs only
> *sometimes* (the `Bot.*` table, the `.bots` command reference, the questing strategy, the
> packaging workflow, the update scripts, the local SQL fixes and recipes, the historical issues)
> moved verbatim into `.omp/skills/*`, listed under *Reference (moved out of this file)* below.
> Read one with `read skill://<name>`; the union of this file and those skills is the old AGENTS.md.

> **History moved out (2026-09-26, extended 2026-09-27).** The patch-by-patch narrative that
> used to live here - the dated "Last updated" summary, every "Verified result" section and
> every section naming a patch - is in
> [`docs/history/framework-log.md`](docs/history/framework-log.md), verbatim, newest last. The
> two roadmap files' narrative followed on 2026-09-27, verbatim:
> [`docs/history/roadmap-narrative.md`](docs/history/roadmap-narrative.md) (from `ROADMAP.md`)
> and [`docs/history/roadmap-done-narrative.md`](docs/history/roadmap-done-narrative.md) (from
> `ROADMAP-done.md`), which now hold **status only** — delivered or not, plus the artifact.
> Read this file for current state, `ROADMAP.md` for open work, `ROADMAP-done.md` for what is
> delivered, and the history only when you need to know *how* something was decided.

> **Extended 2026-09-28: the feature/patch sections moved out too.** 37 sections that had grown
> inside this file — the per-patch and per-slice investigations (the LFG/dungeon work, the
> rotations/ClassCodex/talents work, the quest-ledger triages, the Cape chain, the mount forensics)
> plus the `### Files` table and the patch catalog — are now verbatim in
> [`docs/history/framework-log.md`](docs/history/framework-log.md) under *Moved out of AGENTS.md
> (2026-09-28)*, in their original order, with an index of what moved. Nothing was edited and
> nothing was lost: the union of this file and that block is byte-identical to the AGENTS.md of
> 2026-09-28. What is left here is current state, architecture, the build/run/verify loop, the
> command lists, the process rules and the traps - the reference tables are now the skills listed
> under *Reference (moved out of this file)* below. For the narrative behind any feature:
> `grep -n '<topic>' docs/history/framework-log.md`.

Project to stand up a TrinityCore **master** (12.x / Midnight, live client build **12.1.0.69933** —
`auth.realmlist.gamebuild` = 69933 and `build_info` carries it) server on this machine using Docker
Compose, per <https://trinitycore.info/install/Core-Installation/Docker>.


> **Build host:** this machine is an **AMD Ryzen 9 9950X3D with 192 GB DDR5**. Builds
> are fast (the bot patch series rebuilds in a couple of minutes, not tens of minutes);
> don't avoid `./build-trinitycore.sh` out of build-time concerns. The persistent
> BuildKit `ccache` mount means only changed translation units compile.

> **Dual-stack note:** This stack now runs **simultaneously** with a separate AzerothCore
> (WotLK 3.3.5a, ChromieCraft HD client) stack at `/home/accoleon/WoWWrath/azerothcore-wotlk`
> (`ac-*` containers + `ollama`). To avoid port clashes the Midnight ports were remapped —
> see *Issue #5* below and the updated port list.

---

## TL;DR / Current status

> **Status (2026-09-28).** The series is **189 patches** at `bots` `c00e6e82e9`, every one
> published **and committed** in this repository, and it still applies cleanly to
> `origin/master` (`edabc454d0`; the local `master` is level with it). The
> live image and worldserver run `TrinityCore rev. edabc454d02b+` (built 2026-09-28) — that master
> plus the whole series; the batch promoted with it is the dungeon goal (patches 0186/0188, item
> 49), the damage-spec policy (0187, item 178), two guide-step give-ups — a step whose item has
> no loot source anywhere, and the `objective_no_credit` bucket (0184/0185) — and the LFG
> ready popup's role line (0189, item 88: the proposal's role is the client's `PLAYER_ROLE_*` mask
> and its header bits belong after the member records). 23 bots
> were online at last read. Open work and
> decisions waiting on you: [`ROADMAP.md`](ROADMAP.md). Delivered items: [`ROADMAP-done.md`](ROADMAP-done.md).

> **2026-09-28: the client slice.** `./stack.sh new <name> --with-client` now stands up a **headless
> game client** inside the slice: Xvfb 1280x720 on the 3090 (CDI), the stack's own Wine/Proton prefix
> and a reflinked copy of the 126 GB client tree (0 new bytes each), driven by `./client.sh <slice>`
> (`launch` - auto-login from `login.txt` - then `enter-world`, `shot`, `record`, `key|type|click`,
> `logs`, `addon install|dump`, `evidence`). It logs into the slice's **own**
> bnetserver/worldserver (`portal 127.0.0.1` inside bnetserver's network namespace -
> `docs/dev-stacks.md` -> *Client slice* explains why the portal must be an IP literal), so a bug
> only a client can show - the LFG ready popup's role line, item 88 - is observable instead of
> arguable. Verified end to end: character select and world entry in-container at 30 fps,
> screenshots an agent can read. **Display modes** (`--client-display <mode>`, or
> `./client.sh <slice> display <mode>`): `headless` (Xvfb, the default), `visible` (Xvfb + x11vnc for
> a watching human), `host` (a window on your own X display), `wayland` (a native surface on your
> compositor - the human's, no agent pixels) and `sway`: a **headless sway compositor inside the
> container**, no X server at all, the client rendering through `winewayland.drv` with `grim`/
> `wf-recorder` for pixels and `wlrctl`/`dotool` for input - ~8x less CPU than Xvfb (13 % of a core
> against 110 % at the character select) and the same `client.sh` verbs. Item 192; the four things it
> needs (`GBM_BACKENDS_PATH`, `seatd` + `SEATD_VTBOUND=0`, the device cgroup, a uinput device on the
> seat before the client starts) and the one caveat (uinput keys also reach your desktop) are in
> `docs/dev-stacks.md` -> *Client slice*.

| Component | Status |
|---|---|
| TrinityCore source (`trinitycore/`) | ✅ `origin/master` = `edabc454d0` (the local `master` is level with it); the framework is on `bots` = `c00e6e82e9` — an **189-patch series** that applies cleanly to `origin/master` |
| Docker image | ✅ `trinitycore/trinitycore:local` and live `worldserver` = `edabc454d02b+` (built 2026-09-28: `edabc454d0` + the whole 189-patch series) |
| Bot framework (latest batch, patches 0184–0189) | ✅ a step whose item has no loot source anywhere gives its quest up at the step instead of walking the travel budget (0184); the `objective_no_credit` ledger bucket stops mis-attributing unspawned givers (0185); the dungeon goal — an in-instance party tank-pulls, assists, loots and advances (0186, 0188; item 49); the damage-spec policy, a bot that never chose a specialization takes the class's least-represented damage one (0187; item 178); the LFG ready popup draws the role it is sent — `SMSG_LFG_PROPOSAL_UPDATE`'s header bits moved after the member records and `Players[].Roles` carries the client's `PLAYER_ROLE_*` mask, not the id `ClientRoleId` built (0189; item 88) |
| Per-slice stacks (parallel agents) | ✅ `./stack.sh` + `./dev-loop.sh --stack` + `./work.sh integrate\|promote` ([docs/dev-stacks.md](docs/dev-stacks.md)) — portless stacks on btrfs-reflinked DB clones |
| Client-data queries | ✅ `dev-tools/wowdb2` (and the `wow_db2` oh-my-pi tool): 374 DB2 layouts, drift-checked |
| MySQL 8.0 (`wowmidnight-db`) | ✅ running, healthy |
| worldserver (`wowmidnight-worldserver`) | ✅ running, `worldserver-daemon` **ready** |
| bnetserver (`wowmidnight-bnetserver`) | ✅ running, realm "Trinity" registered |
| Databases (auth/characters/world/hotfixes) | ✅ auto-updated; auth accepts build **69933** (and the older 69875/69814) |
| Client (CoW copy at `client/`) | ✅ btrfs reflink copy of the live client, **12.1.0.69933** (`./update-client.sh --check` prints live vs copy) |
| Client data | ✅ extracted from the **69933** client: `dbc` (1125 files — the DB2 the worldserver loads), `maps`, `vmaps`, `mmaps`, `cameras`, `gt`; the stale 69814 `dbc`/`cameras`/`gt` were re-extracted on **2026-09-26** and the pre-69933 copies kept as `data/{dbc,cameras,gt}.69814` (rollback) |
| mmaps | ✅ regenerated — 17 GB, 27,856 tiles in 46m43s |
| Pathfinding | ✅ enabled (`mmap.enablePathFinding = 1`) |
| Live login / play test | ✅ Midnight client (Burralis) logs in **and enters world**; AzerothCore 3.3.5a (ChromieCraft HD) also OK |
| Coexists with AzerothCore stack | ✅ both stacks up at once via remapped Midnight ports (Issue #5) |
| Test account | ✅ `test@test` / `test`, game acct `1#1`, GM level 3 |

**The server is fully operational.**

The server image is **no longer pulled from Docker Hub**. It is compiled from the
`trinitycore/` source tree by `docker/Dockerfile.trinitycore` (a local reproduction of
the upstream CircleCI `pch` job + `contrib/Docker/Dockerfile` packaging), driven by
`./build-trinitycore.sh`. `docker-compose.yml` points at `trinitycore/trinitycore:local`
and carries a matching `build:` stanza, so `docker compose build`/`up --build` also works.

Servers are listening on the host (Midnight stack; ports **remapped 2026-09-21** to coexist
with the AzerothCore stack — see *Issue #5*):

- `1119` — bnetserver auth (unchanged)
- `8181` — bnetserver LoginREST (`LoginREST.Port = 8181`)
- `8185` — worldserver (`WorldServerPort = 8185`)
- `8086` — worldserver (aux/metric)
- `3307` — MySQL (`3306` inside the compose network)

The neighbouring AzerothCore stack keeps the original `3724`/`8085`/`3306`/`7878`/`8081`/`8082`.

---

## Reference (moved out of this file - read on demand)

This file keeps what every session needs: where things are, the current status, how to build, run
and verify, the traps, and the command lists. Everything else is a skill - one `read` away, and out
of every prompt (including every subagent's prompt) until then. The bodies are the verbatim text
that used to sit here, so `grep -rn '<topic>' .omp/skills/` is the old grep of this file.

| read | for |
|---|---|
| `read skill://wow-bot-framework` | what the bot framework is, how a bot logs in (socket-less `WorldSession` + `BotMgr`), the flow, the first-login gotchas, and how mod-playerbots does it |
| `read skill://wow-bot-config` | every `Bot.*` key with its default and meaning |
| `read skill://wow-bot-commands` | the `.bots` GM commands, their RBAC permissions, the quest-defect ledger contract, and the party/raid invite path |
| `read skill://wow-bot-goals-questing` | `BotGoal` and the questing strategy (the Zygor guide tables, M1/M2, the route/frontier model) |
| `read skill://wow-packaging` | the `bots` branch + out-of-tree patch-series workflow, and the repository layout |
| `read skill://wow-self-updating` | the four update streams (`update-trinitycore.sh`, `build-trinitycore.sh`, `update-tdb.sh`, `update-client.sh`) |
| `read skill://wow-sql-fixes` | `local_sql_fixes/`: the mechanism, the current fixes, and the reusable recipes (passenger mounts, the LFG `Result: 6` reading, the clientless human-session trick, the guide-key faction trap) |
| `read skill://wow-history-issues` | the five resolved issues from the original login work (CASC on a read-only mount, the `wow_loader.dll` mismatch, the `SMSG_CONNECT_TO` port trap, ...) |
| `read skill://wow-client-slice` | the headless game client in a slice: creating it, driving it with `./client.sh`, the addressing rule and the traps; full section in `docs/dev-stacks.md` |

---

### Verification practice: the `characters` row is a *snapshot* (2026-09-25)

A DB read right after an in-game action can be **stale**: TrinityCore writes the character row at
specific points only, so the table shows the last save, not the live state. Reading it during a
test looks like "the change did nothing" and costs a debugging round (it did exactly that during
the travel-executor work: after a successful hearthstone teleport the row still held the old
position, and only the logout write showed the homebind).

| what writes the character row | where |
|---|---|
| **periodic save** — every `PlayerSaveInterval` (`worldserver.conf.dist:393`, 90000 ms = 90 s; the *first* interval is randomized to `[45 s, 135 s]` at login, `Player.cpp:18558`) | `Player::Update` → `SaveToDB()` (`Player.cpp:1035`) |
| **logout** — `WorldSession::LogoutPlayer(save)` → `_player->SaveToDB()` (`WorldSession.cpp:660`); a bot logout goes through it | the bot's `.bots logout` / a roster park |
| **`.saveall`** (`cs_misc.cpp:865`, `Console::Yes`, so usable from the worldserver console) → `ObjectAccessor::SaveAllPlayers()` → every online player's `SaveToDB()` | a cheap flush before reading the DB |
| **teleport — *not* immediate**: `Player::TeleportTo` only stores `m_teleport_dest` ("this will be used instead of the current location in `SaveToDB`", `Player.cpp:1321/1453`), so the *next* save writes the destination | a DB read right after a teleport shows the **old** position |
| quest/objective/item progress | queued into the character transaction and written by the next save, unless the code path saves its own table at action time (e.g. the quest-defect ledger's `INSERT … ON DUPLICATE KEY UPDATE`, which is immediate) |

So, when verifying a change: prefer **live evidence** over the DB — the `bots`-logger lines
(`travelling by hearthstone`, `used quest item`, `credited gameobject objective`, the `DiagStep`
distances), which are produced by the running process — and when the *persistent* state is what
matters, force a save first (`printf 'saveall\n' | timeout 5 script -qec "docker attach
wowmidnight-worldserver" /dev/null`, or log the bot out) and read the row after that.

Since patch 0053 both halves are one console line: `.bots save [<botname>]` flushes the row and
`.bots position <botname>` reads the live coordinates (falling back to the saved row, labelled,
for a parked bot) - patch 0053.

### Build / run / verify

```bash
cd /home/accoleon/wowmidnight

# verify the out-of-tree patch series still applies to the current checkout
local_sql_fixes/cpp/apply-patches.sh --check

# which branch the checkout is on, and branch/series/upstream drift
local_sql_fixes/cpp/work.sh status

# rebuild the local image with the framework (PCH change => effectively a full game build)
./build-trinitycore.sh

# recreate the servers so they pick up the new image + Bot.Enabled=1
docker compose up -d --force-recreate worldserver bnetserver

# quick C++ iteration (no image, no container recreate): incremental build in a
# long-lived builder container, then only the artifacts are copied into the
# running worldserver and it is restarted. See docs/build-tooling.md.
./dev-loop.sh --status            # builder container + artifact state
./dev-loop.sh                     # build the working tree, deploy, restart
./dev-loop.sh --watch             # ... and repeat on every source change
./dev-loop.sh --reset             # drop the builder container + its volumes

# watch the framework
docker logs -f wowmidnight-worldserver 2>&1 | grep -i bot
tail -f logs/worldserver/Server.log | grep -i bot

# DB checks
docker exec wowmidnight-db mysql -uroot -ptrinitycore -e \
  "SELECT id, username, bnet_account_id FROM auth.account;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT guid, account, name, race, class, level, online, createMode FROM characters;"

# rotation data (M4)
tools/rotation-compiler/import-rotations.sh --check

# persisted guide frontier of every bot (patch 0034)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT c.name, r.guide_key, r.step, r.goal FROM characters c
     JOIN character_bot_route r ON r.guid = c.guid;"

# Chromie Time (patch 0065) - the records the client ships, a bot's timeline, its row
printf 'chromietime list\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
printf 'bots chromietime <botname>\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1;"
# a wrong timeline id is rejected at load with "has non existing UiChromieTimeExpansionInfo
# id in value1" - the log to check when a world-data row does nothing
grep -i 'UiChromieTimeExpansionInfo' logs/worldserver/DBErrors.log

# bot roster + auto-login pool (patch 0035)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid
     ORDER BY r.guid;"
docker logs wowmidnight-worldserver 2>&1 | grep -E 'Bot pool|roster'

# park a bot / bring it back (the roster is the pool's desired state)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 0 WHERE guid = 14;"   # -> logged out
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 1 WHERE guid = 14;"   # -> logged in again

# autogearing data (Zygor gear advisor -> bot_gear*)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage

# quest-defect triage ledger (patch 0036) - the work list of quests the server
# cannot run for a bot; most recent/hottest defects first
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, reason, race, class, occurrences, last_seen, fixed
     FROM bot_problematic_quests ORDER BY fixed, occurrences DESC, last_seen DESC;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits
     FROM bot_problematic_quests WHERE fixed = 0 GROUP BY reason;"
# the error line of a first sighting is in Server.log (Appender.Server is the
# debug-level appender; Appender.Console stops at info)
grep -E "Quest defect|Known quest defect" logs/worldserver/Server.log
```

### Roadmap / next steps

Open work is tracked in [`ROADMAP.md`](ROADMAP.md) — **status only**: what is still open, what it
needs, and the decisions waiting on the user. Delivered items are in
[`ROADMAP-done.md`](ROADMAP-done.md) under the **same item numbers**, one line and one artifact
each, so a reference such as `roadmap item 5` resolves by number in one of the two files. The
designs, measurements and traps behind both are verbatim in
[`docs/history/`](docs/history/) (`roadmap-narrative.md`, `roadmap-done-narrative.md`,
`framework-log.md`, `roadmap-handoffs.md`). The
*Status* table above and the feature sections in this file describe what is implemented.

### Notes / risks

- **A `sql/updates` migration must take a FREE id, and an id newer than the newest applied row** (`SELECT name FROM
  updates ORDER BY name DESC LIMIT 1` in that database). A file whose id is not newer is **skipped silently** - and if the
  new binary prepares a statement that uses its column, the worldserver **crash-loops** with `Could not prepare statements
  of the Character database` / `Unknown column ... in 'field list'`. Found 2026-09-27 (item 123): item 122's proof migration
  first used `2026_09_27_01`, which `2026_09_27_01_characters_no_starter_triage.sql` already held.
- **Both the live stack and a slice must mount the branch tree's `sql/`, or the auto-updater reads the *image's* stale copy
  and skips branch migrations.** The live stack only gained this on 2026-09-27 (`docker-compose.yml`:
  `./trinitycore/sql:/home/circleci/project/sql:ro`; the slice override had it earlier, which is why slices applied branch
  migrations while the live stack did not).
- **`docker compose up -d --force-recreate worldserver` restores the IMAGE's binaries**, silently reverting a
  dev-loop-deployed branch build. Order that works: recreate (if a mount/config changed) **then** `./dev-loop.sh --force` -
  and always confirm with `docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version` afterwards.

- **Client-data skew: resolved 2026-09-26.** `data/dbc` + `cameras` + `gt` had been extracted from
  client **69814** while the live client was **69933**; they were re-extracted from 69933 (the
  extractor announced `Detected client build 69933`) and validated before the worldserver restarted:
  `wowdb2 check` = 374/374 layouts ok, item 1357 → `StartQuestID 26353`, spells 30455/44544/190356
  present, the Chromie gossip link intact (records 32282/31216 → `GossipOptionID` 51901/51902), the
  gear item-type coverage unchanged (13 classes / 53 rulesets / 565 stat rows / 411 item-type rows),
  `DBErrors.log` did not grow. Rollback copies: `data/{dbc,cameras,gt}.69814`.
- **Extraction mask gotcha:** use the tested `mapextractor … -e 15` (dbc + maps + cameras + gt).
  `-e 13` extracts **cameras and gt only** and leaves `data/dbc` **empty** — after any manual
  extraction, check `find data/dbc -type f | wc -l` (expect 1125) before restarting the server.
- **Image vs dev-loop drift:** the live stack can silently run a `dev-loop.sh` binary instead of the
  image. `./stack.sh live` and `./work.sh promote --check` print that drift (`…+` in the version
  banner), and `./work.sh promote` rebuilds the image and re-stands the stack on the committed series.
- **PCH blast radius:** `WorldSession.h` is in the game PCH (`gamePCH.h`), so changing it
  forces a near-full rebuild of `game` + scripts. That is expected for this milestone but
  makes each core-header tweak expensive.
- **Packet noise is suppressed, not absent:** bot sessions never receive packets. Code that
  depends on a client acknowledgement (e.g. the `SMSG_CONNECT_TO`/`CMSG_RESUME_COMMS`
  handshake) is bypassed entirely; the login path used is the post-handshake
  `HandlePlayerLogin`.
- **Account name assumption:** ~~bots created with `withGameAccount=true` use game-account
  index 1 named `<bnetId>#1`~~ **Resolved (2026-09-23, patch 0005):** every bot now gets
  its own game account (`<bnetId>#1`, `#2`, …) under the shared `Bot.Test.Email`
  Battle.net account, so multiple bots can be online at once. `EnsureBotGameAccount`
  reuses the character's existing account (or an empty one) and creates a new account only
  when needed; `LoginBot`/`EnsureCharacter` resolve the real account name instead of
  assuming `#1`.
- **Bot persistence:** bot characters are ordinary saved characters, so they survive
  restarts; only the in-memory sessions are recreated on each `Bot.Enabled` startup.

---

## Useful commands

```bash
cd /home/accoleon/wowmidnight

# status / logs
docker compose ps
docker logs -f wowmidnight-worldserver            # console/startup (SQL validation noise removed)
tail -f logs/worldserver/Server.log              # info log
tail -f logs/worldserver/DBErrors.log            # DB content warnings (capped 10 MB)
tail -f logs/bnetserver/Bnet.log
tail -f logs/extraction.log

# restart a service
docker compose restart worldserver

# fast C++ / SQL iteration (incremental build + artifact deploy; docs/build-tooling.md)
./dev-loop.sh --status
./dev-loop.sh --watch

# worldserver console (container has tty enabled; pipe needs a pty)
printf 'help\n' | timeout 10 script -qec "docker attach wowmidnight-worldserver" /dev/null

# DB shell
docker exec -it wowmidnight-db mysql -uroot -ptrinitycore auth

# full down / up
docker compose down
docker compose up -d
```

---

### GM / console command reference

- Upstream list: <https://trinitycore.info/how-to/gm-commands> ·
  source: <https://github.com/TrinityCore/tc-wiki/blob/main/how-to/gm-commands.md>
- **Local copy:** [`docs/reference/gm-commands.md`](docs/reference/gm-commands.md)
  (fetched 2026-09-24 from `TrinityCore/tc-wiki` @ `9bc42dab`; the file carries the
  provenance header and an unmodified table below it).

Why it matters here: verification on this stack is done **without a game client**, so
every check that a console-capable command can perform is cheaper than logging the
Burralis client in. The wiki list does not say who may call a command — the
`Console::Yes`/`Console::No` flag in `trinitycore/src/server/scripts/Commands/*.cpp`
(plus the caller's RBAC permission) does. Console-capable commands run from this host
with:

```bash
printf 'server info\n' | timeout 5 script -qec "docker attach wowmidnight-worldserver" /dev/null
```

`script -qec` supplies the pty the TrinityCore console needs; without it the attach
consumes stdin and the command is never read (and the per-command `timeout` matters:
the attach does not detach on EOF, it just blocks). Commands that need a *selected*
target/player or a live client session (`.gm on`, `.tele` on self, target-based
`.character` subcommands) cannot be driven this way; `.character <name> ...` forms that
name their target can. This stack's `.bots login|logout|create|list|goal|rotation` are
console-capable, `.bots invite` is not (needs an invoking player in a group). For
anything the console cannot express on a **bot**, use the bot's synthetic-packet path
(`BotMgr`/`BotQuestMgr` already drive quest accept/turn-in and loot that way) — bots
never receive packets, so a GM command cannot act *as* a bot.

Two syntax traps the vendored table hides, both of which cost a round here:

* **`.lookup item <text>` looks up by *name*, not by id** (`$itemname`, and a partial — even
  multi-word — name matches: `.lookup item Chasm Ooze` → `58204 - Chasm Ooze`). Handed an id it
  simply answers `No items found`, which reads exactly like "the item does not exist"; the id
  form is **`.lookup item id <id>`** (`58204 - Chasm Ooze`). The wiki table lists the name form
  and `.lookup spell id` but not the item one, although the code has it. Used correctly it is the
  cheap oracle for "does the *server* know this item" — it is what settled quest 26347's blocked
  loot as a full bag rather than a missing item template.
* the per-command `timeout` is load-bearing and the attach does not detach on EOF, so several
  commands in one pipe are fine but a command that waits for input will eat the rest.

