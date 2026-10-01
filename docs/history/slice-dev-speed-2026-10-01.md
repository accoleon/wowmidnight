# Slice dev speed, second pass: the start gate and the database's dead weight (2026-10-01)

The measurements behind the 2026-10-01 changes to `stacks/compose.slice.yml`, `stack.sh` and
`tools/stack/readiness.sh`. Companion to
[`slice-agent-audit-2026-10-01.md`](slice-agent-audit-2026-10-01.md) (the 97-spawn agent audit, whose
budget is ~12 min of model round trips against ~12 min of tools, so the container surface is a small
fraction of a slice's wall clock) and to [`slice-speed-2026-09-30.md`](slice-speed-2026-09-30.md)
(the `new`/cycle/`rm` budgets and the build template that was implemented, measured and removed).

Host: Ryzen 9 9950X3D, 32 threads, btrfs (`/` and `/home` are one filesystem), NVMe, Docker 29.8.2,
Compose 5.5.1. Nothing here is current guidance - for that read `AGENTS.md`, `docs/dev-stacks.md`.

## 1. The db health gate was on the critical path of every start

`stack.sh new`/`up` create the worldserver only after the db is healthy
(`depends_on: db: condition: service_healthy`), and **Docker runs the first health probe a full
`interval` after the container starts**. With the base file's `interval: 5s` that is ~4 s of pure
latency per start, however fast mysqld is.

| measurement (this repo's own compose files, a `true`-probed stand-in) | result |
|---|---|
| `docker compose up -d`, `interval: 5s` | 5.76 s |
| the same, `start_interval: 1s` | 1.79 s |

Reproducible; a reflink clone of `stacks/db-template/mysql` answers `mysqladmin ping` in ~1.5 s
(mysqld's own log: 1.03 s process-start → "ready for connections", XA recovery 1.7 ms, **no redo
replay** - which is also why `template --with-db-stop` is unnecessary for a btrfs clone).

Landed: the slice db's `healthcheck` gained `start_interval: 1s` (plus an explicit `start_period:
60s`), with `test`/`timeout`/`retries` inherited - the compose merge is per healthcheck *key*, and
`docker compose config` renders all five. Steady state is unchanged (one probe every 5 s); only the
start window is finer.

`stack.sh wait_healthy` watched the same event at a flat 2 s poll; it now uses
`readiness_poll_interval` from `tools/stack/readiness.sh` - the policy the log gate already carried
(0.25 s for the first 15 s, 1 s after), so the two gates that hold a start cannot disagree. Verified
with a fake-`docker` harness on the extracted function text: a probe turning healthy at t+1.2 s is
seen at **1.28 s vs 2.01 s**. `tools/stack/tests/selftest.sh` passes 5/5.

Effect, at the recorded 117 `new` + 127 `up` calls: `stack.sh new` **19.0 s → ~15 s**, `up` **17.8 s →
~14 s**.

## 2. 2.9 GB of the 7.0 GB DB template was MySQL's binary log

MySQL 8 enables `log_bin` and `sync_binlog=1` by default (the compose files never turned it off), and
`binlog_expire_logs_seconds` defaults to **2592000 (30 days)**, so during development the binlogs of
the *live* datadir never age out: 3.0 GB of `./mysql` on 2026-10-01, 26 files, the newest 446 MB, and
the template (a reflink snapshot of exactly that) carried all of it - **2.9 GB of its 7.0 GB**.

Nothing in this repo reads a binlog: no replica, no `mysqlbinlog`, no point-in-time recovery (a repo
wide search finds zero references). It cost a slice two things, both measured on 2026-10-01 with
`mysql:8.0` and the slice db's exact flags, on two reflink clones of the template (2,000 autocommit
`INSERT`s of a 2 KiB row, so 2,000 transactions):

| arm | `@@log_bin` | 2,000 commits | per commit | binlog bytes | datadir vs the other arm |
|---|---|---|---|---|---|
| slice flags as they were | 1 | 1396 ms | **698 µs** | 4,676,670 | +4,677,632 B |
| the same + `--skip-log-bin` | 0 | 93 ms | **46 µs** | 0 | - |

Two readings, both exact. **The commit path is 15× faster**: with the slice's
`innodb-flush-log-at-trx-commit=2` the redo log is deliberately not fsynced per commit, so the
binlog's `sync_binlog=1` *is* the commit's disk wait - and it is 650 µs of it on this NVMe. And
**the datadir grows by exactly the binlog bytes**: the two arms differ by 4,677,632 B for 4,676,670 B
of binlog written, i.e. ~1.17× the row payload, materialized as the clone's own extents. (The two
arms are the right comparison; absolute `du` of a clone against the template is not - a mysqld's
first start on a snapshot of a *running* datadir rewrites temp tablespaces and reclaims redo files,
which is worth ~1.5 GB and has nothing to do with this change.)

Landed:

* `stacks/compose.slice.yml`: the slice db runs `--skip-log-bin`. A disposable per-slice database
  cannot miss a replication log it has no consumer for; the first start on a binlog-less datadir
  simply creates `binlog.000001` if `log_bin` is on (verified: both arms of the A/B came up in
  ~1.9 s).
* `stack.sh`: `prune_template_binlogs` runs inside `cmd_template`, in the same measured window as the
  reflink copy, so every future snapshot is pruned at capture. The existing template was pruned in
  place with the same command (`rm -f .../mysql/binlog.*` via the `COPY_IMAGE` root helper):
  **7.0G → 4.1G** measured, and the function was then re-run against a re-created `binlog.009999` to
  prove it removes exactly that and leaves the schemas alone.
* `stacks/db-template/REVISION` records the pruned figure and the reason (the file is gitignored; it
  is local data).
* `stack.sh list` prints the template's **capture date** next to its revision and size: a slice
  clones its `characters` roster from this snapshot, so "how old is the template" is the question a
  stale-roster slice (item 238) starts from.

**What that prune does *not* buy, stated so the figure is not read as host disk.** The template's
binlog extents were reflinked from the live datadir, so the template's own `REVISION` recorded the
whole 7.0 G datadir as `fs_used_delta_kib=44464` (**43 MiB** of real space) at capture; the prune
moves `du` (apparent size, ~2.9 GB) while `df` moves ≈0, because the live datadir still owns those
extents. The reflink side was measured the same way: two fresh clones of the pruned template cost the
filesystem **27,120 KiB** (`df --output=used`, before/after). So the real byte savings are (a) the live
datadir's own ~3.0 GB of binlogs, which only a live-data step removes (see the §2 note below), and
(b) each slice's own binlog write volume, which is what `--skip-log-bin` removes. `du` honesty is
still worth having - the template no longer reports a datadir that is 41 % files nothing reads.

`cmd_template`'s own wiring of the prune is unexercised until someone re-captures the template, which
quiesces the live stack (~20 s) and is therefore out of scope for a tooling pass - the exact command
and the function body were run against the real template instead.

## 3. The slice's `sql/` mount named the wrong tree, so a slice could not apply its own migration

`docker-compose.yml` mounts `./trinitycore/sql` at `/home/circleci/project/sql:ro` - correct for the
live stack, whose loop tree *is* `./trinitycore`. `stacks/compose.slice.yml` copied that line verbatim,
and a slice's loop tree is `stacks/active/<stack>/tree`, not `./trinitycore`. So the slice's own
`sql/updates/<db>/master/` was invisible to the slice's own worldserver (`SourceDirectory =
"/home/circleci/project"`, `configs/worldserver.conf:215`).

Two independent failures followed, both visible without starting anything:

* `docker compose -f docker-compose.yml -f stacks/compose.slice.yml config` resolves that bind's source
  to `<root>/trinitycore/sql` with `read_only: true` (re-rendered 2026-10-01; it now resolves to
  `<root>/stacks/active/<stack>/tree/sql`).
* `dev-loop.sh`'s `--sql` path (and the automatic sql-only cycle) did
  `docker cp "$SRC/sql/updates/." "$WORLD_CONTAINER:/home/circleci/project/sql/updates/"` - a write
  into that `:ro` bind. Docker refuses it: **`Error response from daemon: mounted volume is marked
  read-only`** (reproduced on a throwaway container with a `:ro` bind of the same shape; the live
  stack's own mount table shows the same `RW=false` for `/home/circleci/project/sql`, so the live
  stack's `--sql` was refused identically). And it could never have mattered for a slice: the
  destination *was* a read-only mount of a different tree.

`docs/traps.md` recorded the consequence ("a slice cannot apply its own tree's SQL, so a slice never
exercises the updater") together with two workarounds - point the slice conf's own `SourceDirectory`
at a `/logs` symlink mirror, or run the image directly with `--update-databases-only` and the slice's
tree mounted. Both are gone from the working contract now.

Landed:

* `stacks/compose.slice.yml`: the worldserver mounts `${STACK_DIR}/tree/sql` at
  `/home/circleci/project/sql:ro` - the tree the slice's binary is built from, which is what the mount
  comment always claimed it was.
* `dev-loop.sh`: `deploy_sql` no longer copies anything (the file the tree holds *is* the file the
  updater reads) - `--sql`/`sqlOnly=true` is `migration_preflight` + `restart_container`, the same
  restart a C++ deploy ends in. The preflight's check (1) no longer asks "is there a mount at that
  destination" but "is it a mount of **this loop's** tree": a stack created before this change keeps
  the old bind (mount sources are fixed at create time) and is now refused with the reason instead of
  deployed into.
* `docs/traps.md`: both bullets rewritten (the mirror one marked obsolete), the header's edit list
  extended to six; `docs/dev-stacks.md` and `.omp/agents/wow_slice.md` carry the new contract.

**Verified** on slice `sqlmount` (2026-10-01, `wow_stack` only): the worldserver's
`/home/circleci/project/sql` mount source is
`/home/accoleon/wowmidnight/stacks/active/sqlmount/tree/sql`; a probe migration allocated with
`wow_sql_migration next` (`2026_10_01_01_characters_slice_own_migration_probe.sql`,
`CREATE TABLE IF NOT EXISTS slice_own_migration_probe (id INT PRIMARY KEY)`) read **0** rows in
`information_schema.tables` before and **1** after `op=build sqlOnly=true`; the restart logged
`>> Applying update "2026_10_01_01_characters_slice_own_migration_probe.sql" 'B2FEF34'…` and
`>> Applied 1 query. Containing 51 new and 0 archived updates.`, and `characters.updates` carries the
file's row. No `mounted volume is marked read-only`, no hand-apply, no `SourceDirectory` edit.

## 4. A slice's `--bots` did nothing: the pool target is Max, not Min

`BotPoolMgr::TargetOnline()` is `std::min(_max, CountEnabled())` (`BotPoolMgr.cpp:606`) - the number of
bots that come online is the *cap*, bounded by the enabled roster - and a slice's roster is the clone's,
i.e. the live one (~23 enabled). `stack.sh new` wrote `Bot.AutoLogin.Min = N` with `Max = 4`, so:

| `op=new …` | keys written (before) | bots online (before) |
|---|---|---|
| `bots=1` | Min 1 / Max 4 | **4** |
| `bots=2` (the documented default) | Min 2 / Max 4 | **4** |
| `bots=5` (a five-man party) | Min 5 / Max 4 | **4** |

Measured on the two slices above (`binlogchk` with `bots=2`, `sqlmount` with `bots=1`): both logged
`Bot pool brought 4 of 4 bot(s) online at startup` and `op=status` read `bots online: 4`. So the knob an
agent reaches for to make a slice lighter was inert, every slice ran four bots whatever it asked for,
and `docs/dev-stacks.md`'s "a few (`--bots 2`, default)" was 4.

Landed: `stack.sh new` defaults `--max` to `--bots` - `--bots N` sets Min *and* Max, an explicit
`--max M` still overrides the cap alone. The default slice therefore runs **2** bots instead of 4 (the
one intentional behaviour change in this pass; it is what the documentation already claimed), and
`bots=5` seats five instead of silently seating four. Wording updated in `docs/dev-stacks.md`,
`.omp/agents/wow_slice.md`, `.omp/tools/wow_stack.ts` and the managed `wow-slice-briefing` skill.

**Verified** on two slices in the same minute (2026-10-01): `op=new slice=botarm1 bots=1` printed
`bot pool 1/1` / `Bot.AutoLogin.Min = 1` / `Bot.AutoLogin.Max = 1` and then
`Bot pool brought 1 of 1 bot(s) online at startup` with `op=status` reading `bots online: 1`;
`op=new slice=botarm2 bots=1 max=3` printed `bot pool 1/3` / `Min = 1` / `Max = 3` and
`Bot pool brought 3 of 3 bot(s) online at startup` with `bots online: 3` — so `--bots` sets the count
and an explicit `--max` still overrides the cap alone. Both stacks reaped.

## 5. The answers this pass asked for (user, 2026-10-01 — answers verbatim)

| chip | question | answer |
|---|---|---|
| live compose · db | take `start_interval: 1s` and/or `--skip-log-bin` onto the live stack? | **"Both"** |
| client slice · display | default agent client slices to `sway` (13 % of a core) or keep Xvfb (110 %)? | **"Default agent client slices to sway"** |
| live boot · 74 s | chase the anomalous boot, measure it at the next restart, or drop it? | **"Measure it at the next live boot"** |
| new · stale template | warn on `new`, leave it to `list`, or refuse? | **"Warn on `new`"** |

Acted on in the same landing:

* `docker-compose.yml` (live surface, now authorized): the db service gained `start_interval: 1s` +
  `start_period: 60s` and `--skip-log-bin`. **Inert until the live stack is next re-stood** (a
  promote` or a compose recreate), because the db container is only recreated then. Two follow-ups the
  file edit cannot do, both live-data operations and therefore the user's:
  1. the live datadir keeps its ~3.0 GB of binlogs until someone removes the files with mysqld
     stopped - `log_bin=OFF` makes MySQL ignore them and `PURGE BINARY LOGS` *refuses* with binary
     logging off, so it is an `rm -f /var/lib/mysql/binlog.*` against a stopped datadir, not a SQL
     statement;
  2. the *template* only becomes 3 GB lighter at the next `./stack.sh template` capture, which is
     where its prune runs.
* `stack.sh`: `--with-client` with no `--client-display` now picks `sway` when the host can seat it
  (`client_display_supported`: the `input` group and `/dev/input` - both present here, gid 994) and
  `headless` otherwise; only an explicit `--client-display sway` still dies on a missing prerequisite.
  Wording updated in `docs/dev-stacks.md`, `.omp/skills/wow-client-slice`, `.omp/tools/wow_stack.ts`
  and the `--client-display` usage block.
* `stack.sh`: `report_template_age` runs in `new` before anything is created - it prints the snapshot's
  capture date and revision, and warns (never blocks) when that revision is not the slice's base, with
  the reason (rows, applied-update rows and compiled guides come from the capture; only the *schema*
  travels with the branch's `sql/`) and the refresh command.
* The live-boot anomaly stays **open, by decision**: it is to be measured from the next live boot's own
  log (`grep 'in [0-9]* ms'` over the new boot block, plus the DBErrors write rate). This doc is the
  record until it is.

## 6. The client default's own acceptance

`--with-client` now defaults to a mode whose whole point is a different rendering path, so the risk is
"sway no longer works on this host", not "the flag parsed". Measured on slice `swaydef` (2026-10-01,
`wow_stack`/`wow_client` only): the create printed `display mode: sway …`, `stacks/active/swaydef/.env`
carries `CLIENT_DISPLAY_MODE=sway`, and the container runs as `0:0` with `CLIENT_SWAY=1`, `DISPLAY=`
(empty), `PROTON_ENABLE_WAYLAND=1`, `/dev/input` and `/run/udev` mounted and `c 13:* rwm`, its entrypoint
logging `sway (headless + libinput, GPU-backed, no X server)`.

`op=launch` reached the real character-select screen (a world socket on 8185, no world entry), the first
PNG (1280x720, 1.34 MB) is the rendered Stormwind background with the warband list and `Amelia`
selected, and `op=key Down` moved both the highlighted row and the 3D preview to `Chana` (the Death
Knight scene) - input genuinely reaches the client under sway. The Xvfb default is not coming back:
13 % of a core against 110 %.

One friction that run found, and it is a *tooling* gap rather than a config one: **under sway the
geometry gate can never pass**, so the default mode's observation verbs need `--force` every time. The
observed JSON is `width_is_expected`/`size_is_expected`/`origin_is_0_0`/`screen_is_expected` all true
and `undecorated_measured`/`client_reports_expected` false, so `exact` is false and
`shot`/`record`/`click` refuse (`client.sh:169-186`).

Both false checks are *unmeasurable*, not unmet: `undecorated_measured` requires an explicit
`decorations: false` and **sway's `get_tree` emits no `decorations` key at all** (item 244's tri-state
exists because arm B1 was once called exact while its pixels carried a 30-row Wine caption), and
`client_reports_expected` wants a `GxWindowedResolution` the client only writes when it is windowed
under a WM - in sway `GxMaximize` is honoured, so it writes none. Meanwhile the mode's *config* does
guarantee the property the gate is asking about: `etc/sway/config.headless` sets
`default_border none` **and** `default_floating_border none` with `border none, move position 0 0,
resize set $res` rules for the game's app_id/class/title and for `steam_proton` (the observed title),
which is exactly item 244's fix. So the follow-up is to teach the probe the sway-side proof - read the
node's own `border`/`current_border_width` from the tree, and accept a missing client oracle when the
surface *is* the output at 0,0, the same shape as the x11 `benign_crop` precedent - with its selftest
fixtures and one client-slice run. Until then the interim answer is documented in
`skill://wow-client-slice` and in `wow_client`'s own description: pass `--force` deliberately and read
the frame once. Do not relax the gate without that proof - the config reassures a human, the gate has
to convince a machine.

Related, and unaffected by the gate: `enter-world` under sway has no geometry check at all and clicks a
hard-coded (640,650) through `wlrctl` (`client.sh:623-624`). That is safe **because** the same config
pins the window borderless at 0,0 *and* sets the output to `$res`, i.e. the click's coordinate space is
the client area by construction - which is the other reason the probe gap above is worth closing
properly rather than documenting forever.

> **Closed 2026-10-01** - see *The three loose ends, closed* at the end of this file; the rule that
> shipped is the node's *geometry*, not `current_border_width`.

## 7. Running the promote found the promote's own bug - and closed the 74 s boot

`framework/work.sh` called `wait_for_marker` at its last step but **never sourced the gate**:
`tools/stack/readiness.sh`'s `source` line was lost when the three copies of that gate became one on
2026-09-30 (`stack.sh:104-105` and `dev-loop.sh:144` source it; `work.sh` kept only the comment). Every
promotion since then therefore ended with `wait_for_marker: command not found` and
`error: live worldserver not ready after 240 s` - **29.98 s into the run**, after the image rebuild and
the live re-stand had both succeeded (measured 2026-10-01). The stack was healthy throughout
(`World initialized in 0 minutes 9 seconds`, 23 bots online, all five ports published); the message was
the only thing wrong, and a promotion that reports failure while succeeding is exactly the kind of
false signal this repo's gates exist to prevent. Fixed by sourcing the gate beside `gitc()` (after
`die`/`log`/`info` exist, so a missing file reports itself); the re-run finished green -
`waiting for the live worldserver ok (boot line, 9s)` - followed by the binary, ports and bot lines.

That same run closed the open 74 s boot (the user's answer to the digest was "measure it at the next
live boot"). The next live boot measured `Loaded 42032 equipment templates in **19 ms**` against the
anomalous `74059 ms`, `World initialized in 0 minutes 9 seconds` against `1 minutes 23 seconds`, 1,137
stdout lines and a slowest phase of 1,401 ms - **same data, same code, so the 2026-09-30 figure was
contention** (that window ran slice builders and several slice stacks), not the loader and not the
DBErrors appender. Item closed; no code change.

The promote's re-stand is also where `docker-compose.yml`'s db changes take effect, and they did:
`@@log_bin = 0` on the recreated live db and **no new `binlog.*` written** (the newest file's mtime
still predates the recreate; the 27 existing entries are the stale ones the live-data step removes).

## 8. Integration, promotion and the two follow-ups the digest authorized

**The two "ready" branches were evidence slabs that could not both replay.** `wow_integration report`
listed `slice/rbac303` and `slice/slice-seed2`, one commit each, both adding **`EVIDENCE.md` at the
`trinitycore` repo root** - a path `bots` has never carried (the tree keeps evidence at
`docs/evidence/<item>/EVIDENCE.md`), and the two collide on it, so replaying both is an add/add
conflict mid-cherry-pick. Their content was already written up in the outer repo (seed2 ->
`docs/history/slice-speed-2026-09-30.md`; rbac303 -> `docs/traps.md`'s item-303 bullet), and they carry
no code, so nothing about the image or the live stack depended on them. User decision 2026-10-01
("fold each into `docs/evidence/<name>/`"): each branch was amended in a **throwaway worktree** (so the
shared tree never left `bots`) to add `docs/evidence/rbac303/EVIDENCE.md` and
`docs/evidence/slice-seed2/EVIDENCE.md`, then both were integrated - `bots` `e05df5879d` -> `1fe1a99b3a`
(318 ahead of origin/master), bundle re-exported and verified. Each branch now holds nothing `bots`
lacks by patch-id (`git cherry -v bots <branch>` marks every commit `-`, which is the integration
tool's own measure); their *tips* still differ in sha, because a replay rewrites the commit - so a bare
`git rev-list --count bots..<branch>` still prints 1 for each, and that is not a pending replay (see
`docs/traps.md`). All three `slice/*` branches (including the already-integrated `slice/sqlold`) are now
prunable by the `wow_prune_slices` predicate; none was pruned here.

**Promotion ran twice and is green.** The first run was the one the audit's own changes needed (the
re-stand is where `docker-compose.yml`'s db settings take effect); the second, after the integration,
restored image == live == branch tip on the new revision: `waiting for the live worldserver ok (boot
line, 9s)`, `binary now: TrinityCore rev. 1fe1a99b3a76`, all five ports published, 23 bots online.

**The stale live binlogs were removed** (user decision, same round): 27 entries -> 0 in the live
datadir, db healthy with `restarts=0` throughout and no restart needed (`@@log_bin` is 0, so mysqld held
no handle on files it no longer uses). `df` moved **-1.29 GiB** immediately. That is less than the
~3.1 GB apparent because the binlog extents were reflinked between the live datadir and the template:
each removal releases only its own share, and the template's prune (above) had already released the
other. The template prune's own `df` delta was not captured - it is the one number in this pass that was
read with `du`, which is why §2 spells out what that reading does and does not mean.

## Checked, no change warranted

* **Container stdout / logging-driver tuning is not a lever.** A worldserver boot writes ~1,250
  lines / 150 KB; the live stack's steady state is ~10 MB per 35 min for 23 bots. Shrinking the
  `json-file` `max-size` would actively *risk* the readiness gate, which reads `docker logs --since
  StartedAt`: a rotation past the boot marker inside one poll interval reads as "never ready" and
  turns a fast boot into a 240 s false timeout.
* **The boot itself is real work.** `World initialized` comes after the maps/vmaps/DBCs and after
  `Bot pool brought N of N bot(s) online at startup`, so `--bots` is inside the gate; the gate is
  11.5 s of a 16.6 s one-TU cycle. Only server-side loading changes move it (see below).

## Left on the table

* **The live stack's own two changes (live surface - needs the user's call).** `docker-compose.yml`
  can take the same `start_interval: 1s` (it affects `promote` only), and the **live** db can drop
  the binlog too: that is the 3.0 GB of real host bytes, the per-commit fsync for a 20-bot fleet, and
  3 GB off every future `stack.sh template` capture. The slice-side change landed because that file
  is slice-only; the live file is not a tooling pass's to write.
* **Client slices default to the expensive display mode.** `wow_stack op=new withClient=true` defaults
  to `clientDisplay: headless` = Xvfb + X11, measured **110 % of a core** against the `sway` mode's
  **13 %** (`docs/dev-stacks.md` → Client slice); an agent gets pixels and input in both. Sway needs
  the host's `/dev/input`, `/run/udev` and the `input` group, so the default is a question for a
  briefing, not for `stack.sh`.
* **Anomalous live boot: `>> Loaded 42032 equipment templates in 74059 ms`** (live `Server.log`,
  2026-09-30 19:22, total boot "1 minutes 23 seconds") against a recorded slice boot of 8 s and 74059 ms
  for a single in-memory `SELECT` over 42,035 rows (`ObjectMgr::LoadEquipmentTemplates`, one query, no
  per-row DB access in the loader). Unexplained; the same window's `DBErrors` appender (level 2 =
  Debug, 10 MB rotation) turned over 3× in 6 minutes with ~300k lines. Needs per-phase timings from a
  slice's `Server.log` (`grep 'in [0-9]+ ms'`), not from the live one.

## The three loose ends, closed (2026-10-01, later)

**The sway geometry gate passes where the window really is the client area.** §6's follow-up landed in
`tools/client-testing/window-probe.py`: the verdict reads the sway node's own geometry - `border: "none"`,
a `window_rect` that fills the container, an empty `deco_rect` - in place of the `decorations` key sway
never emits, and excuses the missing `GxWindowedResolution` only while the surface *is* the output at 0,0
(the x11 `benign_crop` shape).

The acceptance run changed the rule the plan named, and that is the finding worth keeping: **the thickness
is not a usable proof.** On a pristine client (slice `swaygate`, `op=new withClient=true` -> sway) sway
reports `border: "none"` with `current_border_width: 2` - setting the border *type* to `none` does not
reset the thickness - and draws none of it (`deco_rect` 0x0, `window_rect` == `rect` == the output at
0,0). A rule requiring thickness 0 therefore refuses a genuinely borderless window, which is what the
first cut did. Controlled transitions on the live view: pristine `none`/2; re-issuing
`swaymsg [app_id=steam_proton] border none` a no-op (`none`/2); `border pixel 0` then `border none` ->
`none`/0 (an explicit 0 sticks); `fullscreen disable` leaves 2. So the geometry is the proof and the
thickness is only reported.

The rest of the measured shape is the one the plan expected: no `decorations` key anywhere
(`decorations: null`), `rect` = `window_rect` = 1280x720 at 0,0, `deco_rect` 0x0, `floating: "user_on"`,
`fullscreen_mode: 1`, `app_id: "steam_proton"` (the probe matches it by its `World of Warcraft` title -
the app_id is the Proton wrapper, not `wow.exe`), and `Config.wtf` carries `GxMaximize "1"` with **no**
`GxWindowedResolution` - the oracle whose absence the allowance rests on, and the reason it is sound
rather than lucky: a client that went back to windowed mode writes it again (1220x686 against 1280x720)
and is refused.

**Verified end to end on a fresh slice** (slice `swaygate2`, 2026-10-01): `./client.sh swaygate2 geometry`
= `exact`, all six checks true, exit 0, and `shot --name gateok` wrote a 1280x720 PNG (**1,347,874 B**),
with no `--force` in either - the same pristine shape failed under the previous rule minutes earlier. The
selftest carries the shape as a fixture plus the negatives (inset content box, decoration box,
`border normal`, `border csd` - drawn *inside* the surface, where no compositor field can see it - a
smaller-than-output window, a disagreeing oracle, and a missing-`decorations` tree in x11 mode) and prints
`selftest: ok`.

`--force` is no longer the interim anywhere: `skill://wow-client-slice` and `wow_client`'s own description
describe the gate, and `docs/dev-stacks.md` gained the mechanism the item-244 A/B asked it to carry - the
caption is Wine's nonclient area *inside* the toplevel, so the compositor's `border`/`deco_rect` say
nothing about it, and `GxMaximize 1` is what removes it.

**The three `slice/*` branches are pruned.** `wow_prune_slices` classified all three as patch-id-identical
to `bots` (`slice/rbac303`, `slice/slice-seed2`, `slice/sqlold`) and deleted them; `bots` is untouched at
`1fe1a99b3a`, working tree clean, bundle in sync.

**The DB template is refreshed, and the prune wiring is exercised.** `./stack.sh template` re-captured
`stacks/db-template` at the branch tip - `revision 1fe1a99b3a`, `framework_bundle 1fe1a99b3a76…`,
`datadir 4.1G`, `fs_used_delta_kib 8808`, and 0 `binlog.*` entries left by `prune_template_binlogs` (§2
left that wiring unexercised until a re-capture, which this was). It cost ~3 s rather than the quoted
~20 s because the quiesce stops only the worldserver: the db is health-checked, not restarted, and it was
already healthy (35 min up across both captures). The live stack came back at the same revision (boot
"0 minutes 10 seconds", 23 bots online). `stack.sh new`'s `report_template_age` is now silent for a slice
based on the tip. One message was wrong and is fixed: `cmd_template` printed "Quiescing the source stack
(worldserver, db)" even without `--with-db-stop` (the `${with_db_stop:+…}` test treats `0` as set), so it
now names exactly what it stops.
