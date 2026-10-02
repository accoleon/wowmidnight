# tools/roadmap — the roadmap item index

One master, two generated indexes, one implementation. See [`docs/roadmap-format.md`](../../docs/roadmap-format.md)
for the vocabulary (record fields, the `lifecycle` and `verified` enums, the fixed table columns).

```bash
tools/roadmap/roadmap list                 # the ranked actionable items (open + partial)
tools/roadmap/roadmap list --all           # adds parked + deferred
tools/roadmap/roadmap list --status closed # any lifecycle subset
tools/roadmap/roadmap show 154-entrances   # one record by key (id or number also work)
tools/roadmap/roadmap done 260 --evidence "…" --artifact "patch 0253"
tools/roadmap/roadmap check                # validate the master AND the rendered regions
tools/roadmap/roadmap render               # rewrite the sentinel regions from the master
tools/roadmap/roadmap next-id              # the next free item number
tools/roadmap/roadmap stats                # counts per region/lifecycle
```

`--root <dir>` (or `$ROADMAP_ROOT`) selects the repo root; the default is the current directory. The
flag is accepted before or after the subcommand.

## Files

| path | role |
|---|---|
| `roadmap/items.jsonl` | the master — the only thing to edit |
| `ROADMAP.md` | `roadmap:open` + `roadmap:deferred` sentinel regions are generated; other lines are prose |
| `ROADMAP-done.md` | the `roadmap:done` region is generated; other lines are prose |
| `roadmap/migration-report.md` | the one-time seed report (what `import-legacy` decided) |
| `tools/roadmap/roadmap` | this CLI (Python 3, stdlib only) |
| `tools/roadmap/tests/selftest.sh` | the contract, offline (no docker, no network) |

Editing inside a sentinel block is a bug: `check` reports the drift and `render` overwrites it.

## Where `check` runs by itself

* `framework/lib/guards.mjs promotion` — a `roadmap:` blocker refuses a promote (`--diagnostics` prints
  the record count; a tree with no master is not gated, so the guard fixtures and slice worktrees are
  unaffected).
* `.omp/hooks/pre/roadmap-drift.ts` — a `git commit` that stages a roadmap file is refused while the
  regions disagree with the master (selftest: `bun run .omp/hooks/tests/roadmap-drift.ts`).

## The one-time seed

`import-legacy` reads the pre-master `ROADMAP.md` / `ROADMAP-done.md`, builds the JSONL master, splices
the sentinel regions in, and writes `roadmap/migration-report.md` (every drop, move and re-joined
unescaped-pipe row). It refuses to run when the master already exists (`--force` to redo). It is retained
because it is the provenance of the master's 272 records and is exercised by the selftest.

A delivered-index row whose status cell names a non-terminal lifecycle keeps it — the row is reported
(`moved out of the done index: <id> is a <life> row, not a delivery`) and placed in the region that
lifecycle names, ranked with that region's rows. Coercing it to `delivered` would be the one silent
flattening `check` cannot see, because `delivered` is itself valid. The status-cell markers the pre-master
index used are mapped: `recorded gap` → `gap`, `no-go` → `closed`, `refuted` → `closed`, `read half` →
`partial`.

## Exit codes

`0` ok · `1` `check` found something · `2` usage or master unreadable · `3` a sentinel region is missing.
