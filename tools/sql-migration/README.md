# wow-sql-migration

The one implementation of this repo's SQL migration rules: the next free id, a
safety check over the mounted update streams, and a readable view of the applied
ledger. Used at authoring time (slices/agents); `check --json` is the
machine-readable form intended for the release path (`framework/lib/guards.mjs`,
promote).

Python 3, standard library only. Docker is used **read-only** (one `SELECT`).

## Why these rules exist

The worldserver's DB updater (`trinitycore/src/server/database/Updater/UpdateFetcher.cpp`)
scans, per database, every `.sql` under the mounted include dirs, **ordered by file
basename**:

| stream | path | state |
|---|---|---|
| tree | `<tree>/sql/updates/<db>/**` (usually `master/`) | RELEASED |
| local | `local_sql_fixes/<db>/**` (mounts as `sql/custom/<db>`) | RELEASED |
| archived | `<tree>/sql/old/*/<db>/**` | ARCHIVED |

Consequences the tool enforces:

* **Duplicate basenames abort the whole update** (`Duplicate filename "…"`) because
  the ordering is by name — the worldserver then crash-loops. A name must exist in
  exactly one stream.
* **A file whose recorded sha1 matches is skipped; a file whose content changed is
  re-applied.** Editing an already-applied migration re-runs it, so an edit must
  ship with a new id.
* **A new *framework-authored* id must be free and newer than the newest applied
  row.** A non-newer name is skipped *silently* and the server crash-loops on the
  missing column (`AGENTS.md`, safety contract rule 2). This rule is about the ids
  *this fork* authors. A file the fork **inherits** from upstream (present at the
  same tree-relative path in the tree's `origin/master`) is applied by basename
  regardless of where it sorts, so a rebase that lands upstream SQL dated before the
  fork's applied stream is not a hazard: `check` reports those as `upstreamStale`
  (a note) and never blocks on them.
  An upstream file the fork merely carries is not renumbered (upstream has priority);
  when a fork-authored migration collides with an upstream id, *ours* is re-homed.
* **The NN field is two digits and load-bearing:** the updater orders by basename,
  so `…_100_…` sorts *before* `…_99_…`. Numbering past 99 silently reorders
  history, which is why `next` refuses at 99 (exit 3) instead of producing it.

## CLI

```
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
| `--upstream-ref REF` | `origin/master` | branch whose tree defines inherited (upstream-authored) migrations, exempt from `stale`; empty disables the exemption |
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

* **blockers** — `duplicate`: a basename occurring ≥2 times anywhere (every path
  is listed); `stale`: a **framework-authored** pending file (in tree+local, not
  applied, and *not* present at the same tree-relative path in the upstream ref)
  whose basename is `<=` the newest applied name (plain string compare — the
  silent-skip class). An inherited (upstream-authored) pending **tree** file below
  the applied stream is an `upstreamStale` note, never a blocker: the updater
  applies it by basename. Identity is the tree-relative path, so a local file that
  merely shares a name is not exempted.
  `unguarded-guide-ddl` (characters only): a pending file that adds a column
  (`ALTER TABLE … ADD [COLUMN]`) to a table in `stack.sh`'s `GUIDE_TABLES` without
  reading `information_schema` anywhere in the file, or creates one without `IF NOT
  EXISTS`. The slice guide import gives a slice live's guide tables and columns before the
  slice's first boot, so that file then fails the boot (duplicate column / table exists).
  `reapply-reverts`: a non-archived `drift` file whose `DELETE FROM <table> WHERE <col>
  BETWEEN a AND b` / `IN (…)` / `= n` removes a key range that a later-sorted, applied
  tree or local file also names (a `DELETE` or `UPDATE` WHERE literal or overlapping `BETWEEN`,
  or the first value of an `INSERT`/`REPLACE` tuple, on the same table). The updater
  re-applies the changed file alone, so the later file's rows are undone; leave the file as
  applied and put the change in a new migration (`wow-sql-migration next`). A drifted file with
  no range `DELETE`, a later file outside the range, and archived drift are not blocked.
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
finding (`BLOCKER duplicate|stale|unguarded-guide-ddl|reapply-reverts`, `WARNING drift|orphan|rename-collision`),
then `verdict: ok|blocked`.

`--json` schema (the guard reads this; it is frozen):

```json
{"verdict":"ok|blocked","tree":"…","local":"…",
 "dbs":[{"db":"world","files":118,"applied":116,"pending":["…"],
         "newestApplied":"…","stale":["…"],
         "upstreamStale":["…"],
         "duplicates":[{"name":"…","paths":["tree/…","local/…"]}],
         "drift":[{"name":"…","recorded":"…","actual":"…","stream":"tree"}],
         "archivedDrift":[{"name":"…","recorded":"…","actual":"…","stream":"archived"}],
         "orphans":["…"],
         "renameCollisions":[{"name":"…","appliedName":"…"}],
         "reapplyReverts":[{"name":"…","later":"…","table":"creature"}],
         "unguardedGuideDdl":[{"name":"…","tables":["bot_guide_step"]}],
         "error":null}],
 "blockers":["…"],"warnings":["…"]}
```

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
* **`newestApplied` is `""` when nothing is applied**, and then nothing can be
  `stale`.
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

Offline (fixture directories and ledger files, no docker): 83 assertions covering
clean, both stale classes, the upstream-authored stale exemption (alone and mixed
with a still-blocking framework file), both duplicate classes, drift (and
`--strict`), orphan, rename-collision, `next` (max+1 across streams and ledger,
per-db independence, future dates, `--slug`, the 99 → exit 3 refusal), the JSON
contract, several databases at once and the default database set, a missing ledger
file, a missing `--upstream-file` and usage errors.
