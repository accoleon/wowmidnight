# docs/evidence/ — the ROOT repo's evidence sets, and why their rule differs from the tree's

Each directory here is one evidence set of raw tool output (logs, frames, scripts).

**The root repo's evidence sets may commit raw windows; the tree's may not.** The tree's rule — a raw
`*.log` / `*.png` never lives in git, it is archived outside at `stacks/evidence-archive-<date>/` and
cited by path + md5 — exists because the tree is a **fork with an upstream**: every clone of
TrinityCore and every build context pays for whatever bytes are committed under `trinitycore/`. The
**root repo has no upstream and nothing clones it for its bytes**, so a raw window may be committed
here, and these are held on purpose:

| set | windows | why it is kept |
|---|---|---|
| `357-archeology/` | png | client acceptance frames |
| `keyparens/` | sh, lua (the probe recipes) | the client key/click-injection probes (`probe.sh`, `typetests.sh`, ..., `probe-module.lua`) against a slice client |
| `tools/client-testing/fixtures/screencap/mbai/` | png | a labelled corpus — `tools/client-testing/fixtures/screencap/LABELS.tsv` reads these paths |

The convention is **scoped to the tree, and enforced only for the tree**:
`framework/lib/guards.mjs:annotateTreeAdds` reads what a replay target ADDS and the integration refuses
a branch that adds a raw window (any `docs/evidence/` path component + a heavy extension —
`isRawWindow` is fed only `git -C trinitycore diff`, and *that* call site, not a prefix, is what keeps
this directory out of it) or a **top-level entry the tree does not own** (its top level is upstream's
plus `docs/`, the tree's own evidence home) — traps `evidence-raw-window-R` and `evidence-tree-top-R`.
Nothing refuses a window under this directory: do not move the held windows out.

A root-tooling evidence set lives here, never in the release tree. Where a set's windows were archived
anyway, it keeps a `RAW-WINDOWS.md` mapping each window's name to the archived path, its md5, its line
count and its bytes; the archived copy is cited by path + md5, never re-committed.
