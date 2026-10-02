# The roadmap index: token-priced reads, unambiguous pointers (2026-10-02)

Root-repo tooling work (`tools/roadmap/**`, `.omp/tools/wow_roadmap.ts`, `.omp/extensions/roadmap.ts`,
docs) — no slice, no live stack. Two questions were put to the user as a decision digest (answers verbatim
below); both were answered with the recommended option.

## 1. Reading the index cost too much

Every `wow_roadmap list` returned the fixed five-column table, `list --json` returned whole records
(prose included), and there was no way to ask for one item's fields, to search across regions, or to
get an index smaller than the table. Measured on the 271-record master (bytes, stdout):

| invocation | before | after |
|---|---|---|
| `list` | 9 015 | **5 254** (cells capped at 120 chars) |
| `list --brief` | — | 3 611 (`#`, `status`, `what`, `L`) |
| `list --fields id,status,L` | — | **837** |
| `list --json` | 15 549 | **3 525** (compact projection) |
| `list --json --fields all` | 15 549 | 15 549 (opt-in) |
| `ids` | — | 4 951 for all 271 rows (~18 B a row) |
| `show 234 --fields what` | 583 | 302 |

New: a shared `--fields a,b,c` projection (record field names; `--fields all` = the default set),
`--brief`/`--width N`/`--full`, subcommands `search <regex>` (matches `key`/`id`/`what`/`delivered`/
`artifact` across **all** regions, so a delivered item is findable without reading the master) and `ids`,
`show --fields`, and `check --quiet`. `--json` is now the compact projection
(`key,id,lifecycle,verified,rank,region`) while `check --json` — the document the promotion guard reads —
is unchanged. A bad field name, a negative `--width`/`--limit` and a bad regex are usage errors (exit 2)
that print nothing above the message: the column set and the width are resolved before the label line.

The only in-repo consumer of `--json` is `framework/lib/guards.mjs promotion`
(`tools/roadmap/roadmap check --json`), which reads `ok`/`records`/`findings`/`warnings` and is untouched
by the projection change (`framework/tests/guards-drift.sh`: 15 passed, 0 failed).

## 2. `pointer` addressed two archives and named neither

`docs/roadmap-format.md` said "`L<n>` into the frozen verbatim archive" — singular. There are two, both
frozen at the seed: `roadmap-verbatim-2026-09-30.md` (the pre-master `ROADMAP.md`, 265 lines) and
`roadmap-done-verbatim-2026-09-30.md` (the pre-master `ROADMAP-done.md`, 252 lines). Census of the 251
records that carried a bare `L<n>` (line names the item = its own table row, or one of its numbers in
backticks):

| the referenced line is… | records |
|---|---|
| that item's row in the **delivered** archive | 206 |
| that item's row in the **open** archive | 36 |
| a line in *both* | 0 |
| a line that names the item **nowhere** | 9 |

So a reader assuming the open archive was wrong for 82 % of the rows, and only the token's *shape* was
ever validated.

### The repair (recorded, one-off)

`L<n>` = line n of the open archive, `D<n>` = line n of the delivered one. Per record: the letter follows
whichever archive names the item on the line the record already cited (206 became `D<n>`, 36 stayed
`L<n>`); the 9 that named nothing were re-pointed to the item's own row, preferring the record's own
region's archive (`264 (compiler)` `L174→L172`, `58 (build loop)` `L71→D70`, `234` `L163→L213`,
`234 (first half)` `L223→L213`, `221 (metrics)` `L232→D228`, `199 (follow-ons)` `L192→L193`,
`264 / 266` `L176→L172`) and `313 (…)` + `10 / 34 / 41` became `—` (no line named them). 215 cells changed;
the edit was a per-line value swap, never a re-serialization. After it: 208 `D` + 41 `L` resolve, 22 `—`,
0 dangling.

`check` now resolves a pointer **where its archive is present** — the line must exist and must name the
item — and `show` prints which archive. A tree without the archives (a slice worktree, the fixtures)
validates the token's shape only, the same "not gated" stance the promotion guard takes on a tree with no
master. The selftest plants a two-line delivered archive and a twenty-line open one and asserts: resolve,
naming failure, past-the-end, unknown prefix, and green again.

## 3. The digest (verbatim answers)

One round, two questions, each with the recommended option marked; the answers:

* **`roadmap · the L pointer`** — *"`D<n>` for the done archive, `L<n>` for the open one"* (option 1:
  a repair pass rewriting the master, `check` gaining "the line must name the item", `show` printing which
  archive).
* **`roadmap · device default`** — *"Keep brief as the device default"* (option 1: `wow_roadmap list`
  returns the four short columns and asks for `fields`/`show` when it needs the text; `brief:false` opts
  out — the CLI's own default stays the fixed five-column table).

## 4. A live write, found and undone

The wrapper smoke harness routes `/roadmap <args>` through the extension against the real CLI, and one
route case was `done 234 --evidence "x"` — which **really ran** `roadmap done 234`: the master's record 234
went `partial` → `delivered` with the excerpt `x`, `date 2026-10-02`, ranked into the done region, and both
generated indexes were re-rendered from it. Detected from `git status` before the pointer repair; the
master was rebuilt from `HEAD`'s records and order with only the legitimate changes (the repaired pointers),
which restored record 234 to `partial`/rank 10/excerpt "the entrance corpus…" and dropped the junk.

The harness no longer can: every route and device case records the argv through a stub exec, and only a
**read-only** verb (`list`, `search`, `ids`, `show`, `check`, `render --json` = `--check`, `next-id`,
`stats`) is re-run against the real CLI in a separate pass. `md5sum` of the three index files before and
after the run is part of the verification.

## 5. Verification

* `tools/roadmap/tests/selftest.sh` — `selftest OK` (offline; includes the new projection, `search`,
  `ids`, `show --fields`, `check --quiet` and archive-pointer cases).
* the wrapper smoke (`/tmp/omp-roadmap-smoke.ts`, Bun) — 39/39, `smoke OK`, three index files unchanged.
* `framework/tests/guards-drift.sh` — 15 passed, 0 failed (the promotion guard reads `check --json`).
* `bun run .omp/hooks/tests/roadmap-drift.ts` — 8 passed, 0 failed (the pre-commit gate).
* live: `roadmap check` → `ok: 271 records, 3 generated regions in sync, 208 warning(s)` (the warnings are
  the imported legacy rows with no date), `roadmap render --check` → `ok: regions in sync`.

The one-off scripts (the pointer repair, the master rebuild) were throwaway under `/tmp`; the durable
mechanism is the resolver rule in `check` plus the selftest fixtures — the archives are frozen, so the
mapping cannot recur.

## 6. `/roadmap` output left the model's context (same day, follow-up)

`/roadmap` shelled out to the same CLI and appended the table with `pi.sendMessage`, and a
`custom_message` **participates in LLM context** (`omp://session.md`) — so every `/roadmap` put the whole
index in the model's context for the rest of the session. The model also has `wow_roadmap`, whose
`show <id>` already retrieves one item, so carrying the index was pure waste.

**The digest (verbatim answers).** Asked how `/roadmap` output should reach the human without entering
the model's context, the user first chose *"UI-only (no transcript entry)";* told omp's UI-only surfaces
cannot show a ~50-row table (`notify` truncates, `setWidget` string arrays cap at 10 lines, a `custom`
overlay needs a bespoke `ScrollView` whose height cannot be derived or verified here), they switched to
*"Transcript entry, stripped from model context."* Also answered: *"If it already does it, no changes
for this"* (the `wow_roadmap show <id>` retrieval path is unchanged) and keep every `/roadmap` verb.

**The change.** An extension `context` handler drops `customType: "roadmap"` messages from every provider
request. The removal is a **splice that returns the same array**: the extension runner reconciles a
returned `messages` array positionally against its pre-handler copy, so a `.filter()` would shift the
runner's per-message bookkeeping (an identity-preserving return is required); the event's `messages` is a
scratch clone, so session history is untouched. `/roadmap` now costs zero model tokens and its tables
stay readable/copyable in the transcript; an agent that needs the index calls `wow_roadmap`
(`show <id>` for one item). `docs/roadmap-format.md` and `skill://wow-roadmap` state the split.

**Verification.** New selftest `.omp/extensions/tests/roadmap.ts` (`bun run .omp/extensions/tests/roadmap.ts`,
15 assertions: registration, in-place removal with array identity, no-op return, clean/empty contexts,
argv routing) and the wrapper smoke (`/tmp/omp-roadmap-smoke.ts`, 40/40, index files `md5`-unchanged).
