---
name: wow-roadmap
description: The roadmap item index — `roadmap/items.sqlite` is the single master (tool-only) and the only artifact. Read before listing open work, minting an item, marking one done, or recording any roadmap change.
---

### The roadmap index: one master, no rendered markdown

**`roadmap/items.sqlite` is the single artifact** — a tool-only SQLite database, with no generated
markdown anywhere and **nothing to hand-edit**: every change goes through `tools/roadmap/roadmap`
(`tools/roadmap/README.md`, `docs/roadmap-format.md`). Its three tables keep the record's content
(`items`), its **number** (`numbers`) and its place in a region's **order** (`ordering`) apart; the CLI
prints every view on demand.

```bash
tools/roadmap/roadmap list                    # ranked actionable items (lifecycle open + partial)
tools/roadmap/roadmap list --all              # adds parked + deferred
tools/roadmap/roadmap search lfg              # regex over key/id/what/delivered/artifact, ALL lifecycles
tools/roadmap/roadmap ids                     # key, id, lifecycle - one line each, ~18 B a row
tools/roadmap/roadmap show 234-first-half     # one record by key/id/number
tools/roadmap/roadmap add --what "what is left" --qualifier "descriptor"   # mint an item (the ONLY create verb)
tools/roadmap/roadmap done 260 --evidence "…" --artifact "patch 0253" --verified yes
tools/roadmap/roadmap record 234 --lifecycle partial --note "in review"   # edit ONE record's fields
tools/roadmap/roadmap record 234 --rank 135                               # re-rank within its region
tools/roadmap/roadmap check                   # validate the master; exit 1 = findings
tools/roadmap/roadmap next-id                 # next free item number
tools/roadmap/roadmap stats                   # counts per region / lifecycle
tools/roadmap/roadmap vocab                   # the closed enums, record fields and columns, as data
tools/roadmap/roadmap dump                    # the master as canonical JSONL (the text projection)
tools/roadmap/roadmap import file.jsonl       # rebuild the master from canonical JSONL (migration/recovery)
```

The omp device for the same CLI is `wow_roadmap` (`read xd://wow_roadmap`).

`/roadmap` in the composer is the **human's** view: the extension prints the same tables into the
transcript and a `context` hook keeps them out of your context, so their output is not something you
have seen. When the user says "act on item N", call `wow_roadmap` yourself — `show <id>` for the one
record, `list`/`ids`/`search` when you need the index.

**Reading is token-priced.** `list` prints the fixed five-column table; `--brief` drops `delivered so
far` and `--fields a,b,c` projects any column set (`--fields all` = the default; a bad name is exit 2).
`--json` is a **compact projection** (`key`, `id`, `lifecycle`, `verified`, `rank`, `region`) — `--json
--fields all` is the whole record — so a caller that only ranks and filters never carries the prose.
`search <regex>` finds a delivered item too, `ids` is the cheapest complete index, and `check --quiet`
keeps the exit code but drops the warning block. The `wow_roadmap` device defaults `list` to `--brief`.

**Vocabulary (closed — never invent a status).** `lifecycle` ∈
`open | partial | blocked | parked | deferred | delivered | closed | gap`; `verified` ∈ `yes | no | n/a` is
a separate axis. Region is derived: `deferred → deferred`, `open|partial|blocked|parked → open`,
`delivered|closed|gap → done`. Rendered status = lifecycle + `(note)` + `v` when verified. `pointer` is
`L<n>` / `D<n>` — line n of the frozen open / delivered archive
(`docs/history/roadmap-verbatim-2026-09-30.md` / `docs/history/roadmap-done-verbatim-2026-09-30.md`) — or
`—`; `check` resolves it where the archive is present (`show` prints which archive).

| need | do |
|---|---|
| "what's open, ranked" | `roadmap list` (rank order, fixed 5-column table) |
| "where is X / was it delivered" | `roadmap search <regex>` (matches all lifecycles, incl. done) |
| the complete index, cheaply | `roadmap ids` (key, id, lifecycle) |
| only some columns | `roadmap list`/`show` `--fields a,b,c` (`--brief` = the four short columns) |
| one item in full | `roadmap show <key>` |
| **add an item** | `roadmap add --what "…" [--qualifier …] [--lifecycle open] …` — the ONE create verb; it allocates `key`/`num`/`id` from `next-id` and the region's next rank, and refuses a finding. Never hand-edit the master |
| retire an item | `roadmap done <key> --evidence "verbatim excerpt"` — appends the delivery, runs `check` and reports findings. `--evidence` and a date are required; `--commit` stages only `roadmap/` and is skipped while findings exist |
| edit an existing item | `roadmap record <key> --lifecycle <l> --rank N --note "…"` (the `wow_roadmap` tool's `record`) — sets only the named fields, refuses a change that would introduce a finding; `--commit` stages only `roadmap/` |
| before committing a roadmap change | `roadmap check` (exit 1 = fix it) |

**Rules that bite.** `key` is the stable address; `id`/`num` may repeat across records. A terminal
(`delivered`/`closed`/`gap`) record needs a `delivered` excerpt; a new one needs a `date` too. The master
is **tool-only** — never edit it by hand; `dump`/`import` are the JSONL text round trip (migration and
recovery), and `setup-git` installs the `diff.sqlite.textconv` driver so `git diff`/`git log -p` on the
database print that JSONL.

**One gate runs `check` for you.** `framework/lib/guards.mjs promotion` refuses a promote on a
`roadmap:` blocker (a tree with no master is not gated). So before committing a roadmap change, run
`roadmap check` yourself — exit 1 means fix it first.

**Legacy provenance.** The pre-master markdown (68 open rows with 22 status spellings, 36 already
delivered, 6 rows breaking their own table with an unescaped `|`) was seeded once into the master; every
drop/move/re-join is in `roadmap/migration-report.md`. The pre-master text is frozen in
`docs/history/roadmap-verbatim-2026-09-30.md` / `docs/history/roadmap-done-verbatim-2026-09-30.md`, which
is what the `L<n>` / `D<n>` pointers still resolve against. Most seeded terminal rows carry no date
(warning only; `check` prints the count) — new deliveries always do.
