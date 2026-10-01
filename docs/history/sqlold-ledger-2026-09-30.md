# `sql/old` cleanup — running decision ledger (2026-09-30)

The item is **"Not implemented" item 0 of [`docs/build-tooling.md`](../build-tooling.md)**: the runtime
image's 4.42 GB `install/sql` layer is `sql/old`, and removing it needs a DB-side companion. Answers are
recorded **verbatim** as they arrive ([`docs/decision-digest.md`](../decision-digest.md)); this file is the
running ledger, and the delivery record closes in `docs/build-tooling.md` + `docs/traps.md`.

## Round 1 (posed and answered 2026-09-30)

| # | question | answer (verbatim) |
|---|---|---|
| 1 | image payload — what the Dockerfile stops shipping | **Only install/sql/old (Recommended)** |
| 2 | the DB companion's home | **Tree stream, all four DBs (Recommended)** |
| 3 | row deletion scope | **DELETE FROM updates WHERE state='ARCHIVED' (Recommended)** |
| 4 | negative control (prove the failure first) | **Yes — hide old/ on a pristine clone first (Recommended)** |
| 5 | who drives the slice | *(replaced by a counter-question, verbatim):* **"What is required to port/migrate omp's wow-slice tool to a form you can use as a tool call?"** |
| 6 | image build + live promote | **Build a tagged probe image and measure it, promote separately (Recommended)** |
| 7 | where the slice-sql-gap finding is recorded | **A docs/traps.md entry (Recommended)** |

Question 5 is re-posed in round 2 with the counter-question answered.

## Round 2 (posed and answered 2026-09-30, after the port question was answered)

| # | question | answer (verbatim) |
|---|---|---|
| 1 | who runs the slice (re-posed) | **I run `omp -p --auto-approve` headless and have it spawn @wow-slice (Recommended)** |
| 2 | the `.omp` port's scope and timing | **Port after sql/old, as its own item (Recommended)** |
| 3 | who authors the four migrations | **The slice, in its own worktree (Recommended)** |
| 4 | enforce that the bookkeeping stays gone | **No new guard — keep this landing tight (Recommended)** |

The `.omp` port answer, for the record: the four tools (`wow_stack`, `wow_client`, `wow_db2`,
`wow-sql-migration`) are thin `pi.exec` shells over this repo's own CLIs, so an MCP stdio server plus a
plugin-config `insert` in `~/.dsh/profiles/web/cordis.patch.yml` (`@deepseek-ai/dsh-mcp-client`,
`{transport: "stdio", command, args, env, cwd}`) makes them real tool calls; a `wow-slice` agent preset
(`@deepseek-ai/dsh-agent-presets`: a directory with a `cordis.yml` composition, id = directory name) is
config-only, but **no per-call preset parameter exists on this harness's `subagent` tool**, and the
harness itself is a read-only AppImage mount, so a per-call `preset` field would need a writable DSH
source checkout. Deferred as its own item.

## What was measured before asking (not read from the docs)

* `docker history trinitycore/trinitycore:local`: 68.8 MB `install/bin` + 98.3 kB `install/lib` +
  **4.42 GB `install/sql`**, of a 6.48 GB image.
* The tree's `sql/`: `old` = **4.2 GB / 20,224 files**; everything else = **~2 MB**
  (`base` 1.1 M, `updates` 852 K, `create` 12 K, `custom` 16 K).
* `updates_include`: 9 rows per database (7 `$/sql/old/*` ARCHIVED + `$/sql/custom/<db>` +
  `$/sql/updates/<db>`). `updates` rows with `state='ARCHIVED'`: world **9,480**, characters **203**,
  hotfixes **988**, auth **537** = **11,208**.
* `UpdateFetcher.cpp:114` — an include directory that does not exist is a **WARN**, not fatal;
  `:216` — an ARCHIVED row plus an ARCHIVED directory is skipped (`Updates.ArchivedRedundancy = 0`);
  `:319-340` — every applied row without a file is a WARN, and cleanup runs only while
  `count <= Updates.CleanDeadRefMaxCount` (**3**) → otherwise `ERROR Cleanup is disabled!`.
* **The image's `sql` layer is shadowed at runtime**: `docker-compose.yml:97` and
  `stacks/compose.slice.yml:75` both bind the host tree's `sql/` over `/home/circleci/project/sql`
  (`configs/worldserver.conf:215` `SourceDirectory = "/home/circleci/project"`).
* `sql/base/{auth,characters}_database.sql` insert those include rows for auth/characters; world/hotfixes
  get them from the **TDB dumps** (`GitRevision::GetFullDatabase()`) — so a DELETE migration is the only
  fix that also covers a freshly created database.
* `tools/sql-migration/wow-sql-migration check --json` → verdict `ok`; **0 basename collisions** between
  the ARCHIVED rows and every RELEASED stream file, in all four databases; `next --stream tree` proposed
  `2026_09_30_08_world_…`, `2026_09_30_28_characters_…`, `2026_09_30_01_hotfixes_…`,
  `2026_09_30_01_auth_…` for the slug `drop_sql_old_archives`.

## Two constraints found that shape the slice job

1. **A slice cannot introduce a tree-stream migration its own container sees.** A slice's worldserver
   reads the **root** tree: `docker compose -f docker-compose.yml -f stacks/compose.slice.yml config`
   resolves the slice's sql bind source to `/home/accoleon/wowmidnight/trinitycore/sql`, `read_only: true`.
   A slice's own `tree/sql/updates/**` is therefore invisible unless the verification runs a container
   that mounts the slice's own tree.
2. **`docker cp` into that mount fails**: `Error response from daemon: mounted volume is marked read-only`
   (reproduced on a throwaway container). So `dev-loop.sh --stack <slice> --sql` /
   `wow_stack op=build sqlOnly=true` cannot work for a slice. This goes into `docs/traps.md` (round-1
   answer 7).

## Plan as decided

1. `docker/Dockerfile.trinitycore`: stop shipping `install/sql/old` (a new builder-stage step after the
   cached build RUN, so the compile layer's cache key is untouched); build a **tagged probe image** and
   measure it with `docker history`. Live promote is a separate, explicit step.
2. Tree-stream migrations, one per database, in `trinitycore/sql/updates/{world,characters,hotfixes,auth}/master/`:
   `DELETE FROM updates_include WHERE path LIKE '$/sql/old/%';` and
   `DELETE FROM updates WHERE state='ARCHIVED';`.
3. A slice owns the acceptance: a pristine clone proves the failure first (an empty directory bound over
   `.../sql/old` → the documented orphan storm), then the same boot after the migration → zero.

## Execution log

### Image half (main session, done)

`docker/Dockerfile.trinitycore` gained one step after the cached build RUN (so the compile layer's cache
key is untouched):

```dockerfile
RUN set -eux; \
    sql=/home/circleci/project/install/sql; \
    [ -d "$sql" ] || { echo 'install/sql is missing - the build step installed no SQL tree' >&2; exit 1; }; \
    if [ -d "$sql/old" ]; then du -sh "$sql/old"; else echo 'sql/old is already absent in this revision'; fi; \
    rm -rf "$sql/old"; \
    [ ! -e "$sql/old" ] || { echo 'sql/old survived the rm - the runtime image would still ship 4.42 GB' >&2; exit 1; }; \
    du -sh "$sql"
```

Built as a probe image, **not** promoted (round-1 answer 6):

```
./build-trinitycore.sh -t trinitycore/trinitycore:sqlold-noarchives --plain
  build-action=incremental   build-reason=up-to-date     # the compile layer was a cache hit
  revision 35e787d8b5fb2df152ab3817301752f60944045d (bots), the same commit the live stack runs
```

| | before (`:local`) | after (`:sqlold-noarchives`) |
|---|---|---|
| `install/sql` layer | **4.42 GB** | **2.03 MB** |
| image (`docker image inspect --format '{{.Size}}'`) | 6,477,937,138 B (6.03 GiB) | **1,132,755,558 B (1.05 GiB)** |
| images list | 6.48 GB | **1.13 GB** |

Saved 5,345,179,580 B ≈ 4.98 GiB per image. `:local` still points at the untrimmed image — nothing was
promoted and no container was recreated. Comments in `.dockerignore` and
`tools/build/context-excludes.txt` were updated to stop claiming the image ships it.

### A cheaper acceptance than a boot

`worldserver --update-databases-only` exists (`trinitycore/src/server/worldserver/Main.cpp:298`): it runs
`StartDB()` (the whole updater) and returns `0` before any map or session work. Every acceptance arm is
therefore seconds of stdout, not a one-minute boot — and the `sql.updates` lines that matter are INFO or
higher, so they appear without touching the logger config.

### A correction to this ledger's own "two constraints"

Constraint 2 is **not new**: `docs/traps.md:78` already records that a slice cannot apply its own tree's
SQL (`sqlOnly=true` → `mounted volume is marked read-only`) and `:207` already records the sanctioned
workaround (point the slice conf's own `SourceDirectory` at a `/logs` mirror of symlinks). Round-1
answer 7 therefore lands as an **extension** of those two bullets with the newly verified details — the
`docker compose config` resolution of the slice's sql bind, and the one-off-container route — not as a
duplicate trap.

### Slice half (done, verified)

Handed to `@wow-slice` through a headless `omp -p --auto-approve` session (round-2 answer 1); the task
text is [`docs/history/sqlold-slice-task-2026-09-30.md`](sqlold-slice-task-2026-09-30.md). Result:
branch **`slice/sqlold` @ `11779c0245`**, four files, 100 insertions, stack reaped after the commit.

| | |
|---|---|
| migrations | `sql/updates/{world,characters,hotfixes,auth}/master/2026_09_30_{08_world,28_characters,01_hotfixes,01_auth}_drop_sql_old_archives.sql` |
| statement pair | `DELETE FROM updates_include WHERE path LIKE '$/sql/old/%';` + `DELETE FROM updates WHERE state='ARCHIVED';` |
| pristine clone (verified independently here too) | `inc=7`, `arch = 9480/203/988/537` |
| arm A (rows present, `old/` hidden) | 28 × `does not exist, skipped`, 11,208 × `is missing in your update directory now`, 4 × `Cleanup is disabled!`, 0 applies, census unchanged |
| arm B (the migration's own boot) | the same storm **plus** four `Applying update`, census → `0/0` per database, `updates_include` → 2 rows |
| arm C (steady state, `old/` hidden) | **0 / 0 / 0**, `Containing … 0 archived updates` per database, stderr empty |
| arm D (full tree, 20,224 archive files mounted) | **0 / 0 / 0**, 0 applies — the include rows are what make the fetcher scan, not the files |
| 1:1 check (reproduced here) | `.sql` files under the seven include dirs = **9480 / 203 / 988 / 537**, exactly the ARCHIVED row counts |
| guard | `wow-sql-migration check --tree stacks/active/sqlold/tree --stack sqlold` → `verdict: ok`, `pending=0` |

Full record, raw excerpts and the raw per-arm logs: [`sqlold-evidence-2026-09-30.md`](sqlold-evidence-2026-09-30.md)
(md5 `e39f464a491e2d5071529b6a001fd0a5`; the slice's own copy died with the stack dir, as designed).

Two corrections the slice produced, both now recorded in the docs:

* **My brief's oracle was wrong on one field** — `Containing N new and M archived updates`: `M` is the
  ARCHIVED census (9,480 → 0, as intended) but `N` is the *RELEASED* applied-row count
  (`UpdateFetcher.cpp:181`, `:185`), so it can never reach 0. Arm C prints `Containing 19 new and 0
  archived updates` for auth.
* **The pair is load-bearing in both directions** — with only the include rows gone the rows stay
  orphans; with only the rows gone the 11,208 files become "available and not applied" and the updater
  **applies them at the next boot** (code-derived, not run: it would re-apply 11,208 old expansion
  files). Arm D is the measured complement.

### The `.omp` port (own item, after this one)

User hint 2026-09-30: *the `.omp` tools were created by running deepseek within it, so they can be
recreated/ported to a form that is more productive/easy to use for dsh* — i.e. this is a generation task
in DSH-native form (MCP server or cordis plugin over the same CLIs), not a translation of omp internals.
Round-2 answer 2 defers it: not yet.

### Live acceptance (promote ×2)

**Promote 1** — `bots` `1e85a7e195d2` (image + tree): image rebuilt **1.13 GB** (was 6.48 GB), live
stack re-stood on `1e85a7e195d2`, 23 bots online. The live boot applied the four migrations; the live
databases went `updates_include` 9 → **2** rows and ARCHIVED 9,480 / 203 / 988 / 537 → **0**, each
migration recorded `RELEASED` (so a migration cannot delete its own record), and the boot log carried
**0** of the three storm patterns — the enumeration saw the files present, so nothing was orphaned, and
the DELETEs took effect in that same pass. The `Containing … archived updates` line reported the
pre-pass census (9,480/203/988/537), exactly the transition boot the slice measured in arm B.

**Promote 2** — after the deletion commit (`e05df5879dd9`), which also restores `image == live == branch
tip` (safety contract 1). This boot is the **steady state on live**: 0 × `does not exist, skipped`,
0 × `is missing in your update directory now`, 0 × `Cleanup is disabled!`, and

```
>> Auth database is up-to-date! Containing 19 new and 0 archived updates.
>> Character database is up-to-date! Containing 51 new and 0 archived updates.
>> World database is up-to-date! Containing 116 new and 0 archived updates.
>> Hotfixes database is up-to-date! Containing 3 new and 0 archived updates.
```

— the same numbers the slice's arm C produced, with 23 bots online and the ports unchanged.

### The archives themselves (round-2 answer 4: delete them from `bots`)

`git -C trinitycore rm -r sql/old` → **`e05df5879dd9`**: 20,224 files, 24,008,370 deletions; bundle
re-published (316 commits ahead, tip `e05df5879dd9`). The deletion pulled in the context-excludes
assert chain, each part changed deliberately:

* `tools/build/context-excludes.txt` → **empty** (header rewritten: the mechanism stays for the next
  path that must travel in the commit but not to the daemon);
* `docker/Dockerfile.trinitycore` → the skip-worktree step reports "lists no paths" and `exit 0` for an
  empty list instead of failing the build; the non-empty path keeps every guard (present-in-copy,
  tracks-no-files, dirty-after);
* `.dockerignore` → the two derived `trinitycore/sql/old{,/**}` lines removed, the derivation contract
  kept in the header;
* `tools/build/tests/selftest.sh` → case 21 became "exists and parses" (an empty list is legitimate);
  22 and 23b are vacuous at zero entries and still catch drift for any future entry.

Verified after: `tools/build/tests/selftest.sh` passes end to end; the build context is **~1.3 GB**
tracking **3,520** files (was ~5.4 GB / ~24,000); a probe image from `e05df5879dd9`
(`:sqlold-nofiles`) has an `install/sql` layer of **2.05 MB** and the same 1.13 GB total; the host tree,
the live container's view of `/home/circleci/project/sql` and the image all lack `old/`;
`wow-sql-migration check` reports `files == applied` per database (world 116/116, characters 51/51,
auth 19/19, hotfixes 3/3) with no archived-drift notes; and every deleted file remains recoverable as
`git show <rev>:sql/old/…`.

Disk, as measured at the end of the landing (`docker system df`, `du`): images **13.44 GB → 8.19 GB**
(the untagged 6.48 GB untrimmed image was reclaimed by BuildKit's own GC — no script here prunes
images; `5c5457084c9c` no longer resolves), the host tree **~5.5 GB → 1.3 GB**, and the builder cache
mount's staged tree loses the 4.2 GB `sql/old` on its next `stage-source.sh` run (the checkout removes
files the revision dropped — selftest case 14). The *layer* cache is 3.34 GB reclaimable via
`docker buildx prune -f --filter type=regular`, which keeps the persistent `/cache` and ccache mount
(`docs/build-tooling.md`).
