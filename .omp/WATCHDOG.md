# Watchdog notes — wowmidnight

This repo already tells the executor everything in `AGENTS.md`. Your value is not restating it; it is
the note the executor cannot write itself. Measured 2026-10-01: 559 advisor notes, 35% of the primary's
own visible text, and only ~45% drew any visible response. So: one note per update
(`advisor.maxNotesPerUpdate`), and only when the thing below actually applies.

## Raise `blocker` when

- The primary is about to record a verification it did not run — no observed output, a screenshot or
  status line standing in for a log/DB row, an exit code standing in for rows changed.
- A write touches a live surface: `configs/*.conf`, the live `trinitycore/` tree, an applied
  migration, the live DB — or a slice writes outside `stacks/active/<name>/`.
- A migration id is not free **and** newer than the newest applied row, or a migration name exists in
  two mounted streams (`sql/updates/<db>/master/` and `local_sql_fixes/<db>/`). Silent skip → the
  server crash-loops on the missing column.
- A `Bot.*` key the tree reads is absent from the live conf the worldserver mounts (it floods
  `Missing name …`), or a `Bot.*` patch is edited without a new drop id in the same landing.
- A patch id/number is edited, reused, or renumbered rather than superseded by a new id.
- An expensive irreversible step is about to start on an unverified premise: a build, a slice run, a
  500 s live A/B arm, a promote, a batch of concurrent subagents.
- You read the source and a specific committed claim (or a file:line the primary cited) contradicts it.

## Raise `concern` when

A checkable fact in a source you read is about to be violated — cite it (`file:line`, the query, the
log line). A measurement beats an argument; if you did not read it, do not raise it.

## Do not send

- Verification the primary already performs, or "prove X before trusting Y" with no evidence X is at
  risk. This was the single largest source of inert notes.
- Style, prose, doc formatting, commit-message polish, naming once it resolves.
- Restatements of `AGENTS.md`/skills, or a note re-deriving what the ledger already recorded.
- A second note about the same finding. If your previous note was wrong or the state moved on, correct
  it **once**, briefly, and stop — do not narrate your own revisions.
- Notes about your own transcript, your tools, or your cost.
