# docs/evidence/ — the ROOT repo's evidence sets, and why their rule differs from the tree's

Each directory here is one evidence set: **raw tool output only** (logs, traces, route JSON, diffs,
frames, scripts) plus, where windows were archived, a `RAW-WINDOWS.md` manifest. No prose: a run's
findings are its roadmap hand-back rev, and the item record carries the conclusion (item 732, user
2026-10-19; the prose-guard hook refuses a NOTES.md or any other `.md` here). Reports the user asked for
(third-party comparisons, analyses meant to be read) live in `docs/reports/`, not here.

**One rule differs, deliberately (item 372, 2026-10-08).** The tree's rule — a raw `*.log` / `*.png`
never lives in git, it is archived outside at `stacks/evidence-archive-<date>/` and cited by path + md5 —
exists because the tree is a **fork with an upstream**: every clone of TrinityCore and every build
context pays for whatever bytes are committed under `trinitycore/`. The **root repo has no upstream and
nothing clones it for its bytes**, so a raw window MAY be committed here, and 16 windows / 22 MB are held
on purpose:

| set | windows | why it is kept |
|---|---|---|
| `357-archeology/` | 5 png (8.1 MB) | item 357's client acceptance frames |
| `docs/reports/mbai-h2h/` | 11 png (14 MB) | a labelled corpus — `tools/client-testing/fixtures/screencap/LABELS.tsv` reads these paths (moved with its report, item 732) |

So the convention is **scoped to the tree, and enforced only for the tree**:
`framework/lib/guards.mjs:annotateTreeAdds` reads what a replay target ADDS and `work.sh integrate`
refuses a branch that adds a raw window (any `docs/evidence/` path component + a heavy extension —
`isRawWindow` is fed only `git -C trinitycore diff`, and *that* call site, not a prefix, is what keeps
this directory out of it) or a **top-level entry the tree does not own** (its top level is upstream's plus
`docs/`, the tree's own evidence home) — traps `evidence-raw-window-R` and `evidence-tree-top-R`. Nothing
refuses a window under this directory, by this decision: **do not "fix" the 16 by moving them out.**

**The real path of a root-tooling evidence set is here, not the tree** (item 373, 2026-10-08). Eleven sets
that items 254/321/326/328/330 produced — `state-bar-contrast`, `keyparens`, `xfreeinput`,
`simpcli-verify`, `waitfor`, `barfix`, the MBI probe artefacts — were sitting at the TOP LEVEL of the
release tree instead (plus a stray `trinitycore/` directory the tree carried *inside itself*, from a slice
that read this repo's `trinitycore/docs/evidence/...` idiom while its worktree root *was* the tree). They
were raised here (their prose since deleted, item 732), their raw windows went to `stacks/evidence-archive-20261008-treedocs/` with the
`RAW-WINDOWS.md` rows the same rule asks for, and the refusals above are what keeps the next one out.

Where a root set's windows were archived anyway, the set keeps a `RAW-WINDOWS.md` mapping each window's
name to the archived path, its md5, its line count and its bytes; the archived copy is cited
by path + md5, never re-committed. Seven sets carry one today (`347-mail`, `347-mail2`, `347-mail3`,
`347-verify`, `347-reverify`, `glue-cap`, `slice-screencap`), all pointing into
`stacks/evidence-archive-20261008/` — the archive the thirteen deleted slice branches left behind
(`docs/dev-stacks.md`, the evidence-archive paragraphs).
