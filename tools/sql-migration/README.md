# wow-sql-migration

The one implementation of this repo's SQL migration rules: the next free id, a
safety check over the mounted update streams, and a readable view of the applied
ledger. Used at authoring time (slices/agents); `check --json` is the
machine-readable form intended for the release path (`framework/lib/guards.mjs`,
promote).

Python 3, standard library only. Docker is used **read-only** (one `SELECT`).

## How the updater decides

The worldserver's DB updater (`trinitycore/src/server/database/Updater/UpdateFetcher.cpp`) scans, per
database, every `.sql` under the mounted include dirs, recursively, **ordered by file basename**:

| stream | path | state |
|---|---|---|
| tree | `<tree>/sql/updates/<db>/**` (`master/` upstream's and dated files, `bots/` subject files) | RELEASED |
| local | `local_sql_fixes/<db>/**` (mounts as `sql/custom/<db>`) | RELEASED |
| archived | `<tree>/sql/old/*/<db>/**` | ARCHIVED |

* A basename that occurs twice aborts the whole update and the worldserver crash-loops.
* A file whose name is not in the `updates` table is applied, **whatever its date**.
* A file whose content hash changed is applied again, **alone**: the files after it do not run again.
* A file whose name and hash are recorded is skipped.

So names order only the files of one boot. A file that runs on a database where a later-named file is
already applied runs *after* it; where both write one row, that database differs from one built in name
order. Two files that share no row can run in any order. The same goes for a new upstream file that
writes a row a fork file wrote: it wins, because the fork file does not run again.

## Subject files

The fork's SQL lives in `sql/updates/<db>/bots/`, one file per subject, **edited in place**:

| name | holds |
|---|---|
| `bots_1_schema_<table>.sql` | a table definition, guarded by `IF NOT EXISTS` / `information_schema` |
| `bots_2_data_<subject>.sql` | the rows of one quest, zone, creature, spell or feature |

`bots_` sorts after every upstream name (they start with a digit) and the scan is recursive, so the files
need no `updates_include` row and run after upstream's. `check` holds them to four rules: the name; safe to
run twice; each row in one file; an edit keeps touching the rows it wrote before (a row the file stops
writing stays in every database, so it needs a `DELETE`, or an `UPDATE` back to upstream's value).

## CLI

```
wow-sql-migration subject <subject> [--db D] [--schema] [--json]
wow-sql-migration owner  <table> <column=value>... [--db D] [--json]
wow-sql-migration restamp [--db D[,D...]] [--dry-run] [--json]
wow-sql-migration next   [--db D] [--stream tree|local] [--date YYYY_MM_DD] [--slug S] [--json]
wow-sql-migration check  [--db D[,D...]] [--strict] [--json]
wow-sql-migration ledger [--db D[,D...]] [--json]
```

Common flags:

| flag | default | meaning |
|---|---|---|
| `--tree PATH` | `trinitycore` | tree stream root |
| `--local PATH` | `local_sql_fixes` | local stream root |
| `--db-container NAME` | `wowmidnight-db` | db container for the applied rows |
| `--ledger-file PATH` | – | offline ledger TSV; **no docker at all** |
| `--stack live\|NAME` | – | container sugar: `live` → `wowmidnight-db`, `NAME` → `wow-<NAME>-db` |
| `--json` | off | one JSON document on stdout; human text on stderr |
| `--upstream-ref REF` | `origin/master` | branch whose tree tells upstream's files from the fork's; empty: every file is the fork's |
| `--upstream-file PATH` | – | offline list of upstream-authored **tree-relative paths** (one per line, `#` comments); overrides `--upstream-ref` |

`--db-container` wins over `--stack` when both are given.

Exit codes: **0** ok · **1** blocked (blockers, or warnings with `--strict`) ·
**2** usage error or ledger unavailable · **3** `next` only: the next NN would
exceed two digits.

### `next`

Gathers the names from all three streams *and* the applied ledger for that db,
then:

```
base_date = max(system today or --date, newest date among those names)
NN        = 1 + max NN among the names carrying base_date   (1 if none)
name      = <base_date>_<NN:02>_<db>_<slug>.sql
```

The backend date wins over `--date`, so an existing future-dated migration is
never stepped on. Defaults: `--db world`, `--stream tree`. Without `--slug` the
literal `<slug>` placeholder is printed, so the output doubles as a template.
With `--stream` the create path is printed too:
`<tree>/sql/updates/<db>/master/<name>` or `<local>/<db>/<name>`.

```console
$ wow-sql-migration next --db world --stream tree --slug lfg_ready_fix
2026_09_30_08_world_lfg_ready_fix.sql
target: trinitycore/sql/updates/world/master/2026_09_30_08_world_lfg_ready_fix.sql
```

`--json`: `{"name","date","nn","target","stream"}` (`nn` is an integer; the name
is zero-padded).

### `check`

Per database, over the whole scan set, recursively, only `*.sql`
(case-sensitive, like the updater):

* **blockers** —
  `duplicate`: a basename occurring twice anywhere (every path is listed).
  `order`: a pending or changed file writes a row that a settled file wrote and should win: the later name of
  two fork files, or the fork file over an upstream one. Remedy: `restamp`.
  `not-rerunnable`: a changed file or a subject file that fails or changes the result when it runs again (an
  `INSERT` with no `DELETE`/`IGNORE`/`ON DUPLICATE KEY UPDATE`, an unguarded `CREATE` or `ALTER`, `a = a + 1`).
  `name`, `shared-rows`, `dropped-rows`: the subject-file rules above (`--base-ref`, default `bots`, is the
  branch an edited subject file is compared with).
  `unguarded-guide-ddl` (characters only): a pending file that adds a column to a table in `stack.sh`'s
  `GUIDE_TABLES` without reading `information_schema`, or creates one without `IF NOT EXISTS`. The slice guide
  import gives a slice live's guide tables before its first boot, so that file fails the boot.
* **warnings** — `drift`: an applied row whose file is present but whose recorded
  hash differs from `sha1(file)` (the updater re-applies a changed file next boot);
  `orphan`: an applied row whose file is gone from every stream;
  `rename-collision`: a pending file whose sha1 equals an applied row's hash under
  a different name.
* **notes (never block, not even under `--strict`)** — `archivedDrift`: an
  `ARCHIVED` row whose file sits in an archived dir. See *Upstream archived files drift
  legitimately* below.

Default database set: the known databases (`world`, `characters`, `auth`,
`hotfixes`) that have at least one scanned stream directory present.

Human output: one `files= applied= pending= newest=` line per db, one line per
finding (`BLOCKER duplicate|order|not-rerunnable|name|shared-rows|dropped-rows|unguarded-guide-ddl`, `WARNING drift|orphan|rename-collision`),
then `verdict: ok|blocked`.

`--json` schema (the guard reads this; it is frozen):

```json
{"verdict":"ok|blocked","tree":"…","local":"…",
 "dbs":[{"db":"world","files":118,"applied":116,"pending":["…"],
         "newestApplied":"…",
         "orderConflicts":[{"name":"…","later":"…","table":"creature"}],
         "notRerunnable":[{"name":"…","why":"…"}],"badNames":["…"],
         "sharedRows":[{"name":"…","other":"…","table":"…"}],
         "droppedRows":[{"name":"…","table":"…"}],
         "duplicates":[{"name":"…","paths":["tree/…","local/…"]}],
         "drift":[{"name":"…","recorded":"…","actual":"…","stream":"tree"}],
         "archivedDrift":[{"name":"…","recorded":"…","actual":"…","stream":"archived"}],
         "orphans":["…"],
         "renameCollisions":[{"name":"…","appliedName":"…"}],
         "unguardedGuideDdl":[{"name":"…","tables":["bot_guide_step"]}],
         "error":null}],
 "blockers":["…"],"warnings":["…"]}
```

Rows are read from the SQL text (`sqlrows.py`): literals, `SET @var` arithmetic, `BETWEEN`, `IN`, row lists and
`OR`, with the primary keys from `information_schema`. A statement whose rows come from a subquery or a join
names no row and never blocks, so order such statements by hand.

### `restamp`

Writes `-- Runs again after: <file> <hash>` as the first line of every settled fork file that must win over a file
about to run, and repeats for the files that must win over those, so the next boot applies the chain in name
order. It refuses a file that cannot run twice, and a dated file that sorts before the upstream file it has to
beat (move its rows to a subject file). Run it after a core pull and whenever `check` names an order conflict.

### `ledger`

Per db: `newest`, row count, state counts and the pending count (computed from
the streams). `--json` is the same data as an object.

## Offline ledger files

`--ledger-file` replaces the database read with a TSV:

```
# comments and blank lines are skipped
2026_09_30_07_world_entrance_z_stockade.sql<TAB>F72D046C…<TAB>RELEASED
```

It supplies the applied rows for the database being examined, so it is *per
database*: when checking several databases offline, give each database its own
file (or run one `--db` at a time). The file must exist — a missing or malformed
file is exit 2. This is how `tests/selftest.sh` runs without docker.

The live query is exactly
`SELECT name, hash, state FROM updates` in the target database
(`docker exec <container> mysql -uroot -ptrinitycore -N -B <db> -e …`).

## Deliberate behaviours (read before filing a bug)

* **Errors go to stderr in every mode.** `--json` guarantees exactly one JSON
  document on stdout; the report itself is the only thing on stdout.
* **Ledger unavailable → exit 2, even if blockers were also found.** A check that
  could not read the applied rows cannot be trusted; the per-db `error` field
  says why and the duplicate findings are still reported.
* **`newestApplied` is `""` when nothing is applied.**
* **A drift with an empty recorded hash is reported too** (the updater would
  re-hash that row rather than re-apply it — rare, and worth seeing).
* **Upstream archived files drift legitimately.** Files under `<tree>/sql/old/…`
  were applied by much older revisions of the tree, so their current content often
  differs from the recorded hash; because the row and the file are both `ARCHIVED`
  the updater skips them (`Updates.ArchivedRedundancy=false` on the current conf),
  so they are reported as a one-line note and **not** as warnings — `--strict`
  stays clean on them. A release-stream drift is the warning class.
* **A rename-collision is reported whenever a pending file's sha1 equals an
  applied row's hash under another name.** The updater additionally requires the
  old file to be *absent* before it treats the file as renamed (when the old file
  is still there it only warns) — both cases are warnings for this tool.
* **`drift` uses the first path in sorted stream order** when a name is somehow
  present more than once; that case is a `duplicate` blocker anyway.

## Tests

```console
$ bash tools/sql-migration/tests/selftest.sh
```

Offline: fixture directories and ledger files, no docker. The header of the script lists the cases.
