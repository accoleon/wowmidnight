# Streamlining audit — 2026-10-03 — decision ledger (verbatim answers)

Source: a token/context + wallclock audit of the repo's tooling, docs surface and recent
work (tdb-port / third-party-cores), measured this session. The audit's findings and the ten
options are in the round that produced these answers; the answers below are **verbatim** and
were recorded the moment they were given, per [`docs/decision-digest.md`](../decision-digest.md).

| chip | question | answer (verbatim) |
|---|---|---|
| bundle · commit toil | how should `framework/bots.bundle` be committed? | **Auto-stage+commit in integrate/promote** |
| roadmap · record verb | what to add for the 441/788 roadmap-touching commits? | **`roadmap done\|record --commit`** |
| slices · branch reuse | 22% of `new` died on an existing branch | **Both** (reuse at `new` **and** `rm` drops an un-integrated branch) |
| slices · reap at spawn | 32% stack leak; hook only at session start | **Sweep in `stack.sh new`** |
| tree · prune dead weight | four prune candidates (multi-select) | **All four**: move gm-commands.md out of the tree; third-party-cores findings → docs/history; delete 38 GB throwaway checkouts; ROADMAP.md prose → docs/history |
| docs · read discipline | agents read 47–54 KB docs whole | **Warn-hook on known big docs** |
| traps · structure | 54 KB / 466 lines / 2 headings | **Regroup under subsystem headings** |
| scripts · shared lib | duplicated shell verbs + legacy blocks | **Extract lib + delete legacy** |
| tdb-port · source identity | hardcoded emitted header; stale tools tree | **Parameterize + docs + skill fix** |
| build · linker | bfd, 146 builds × 21.9 s | **Try lld, measure on the builder** |

## The measurements the round rested on (verified 2026-10-03)

- 788 commits 2026-09-24 → 10-03; **441 (56%)** touch `ROADMAP*.md`/`roadmap/`; **29** touch
  `framework/bots.bundle` (25 literal "re-export bots.bundle"). `work.sh integrate` *already*
  publishes the bundle (`framework/work.sh:462`) — the toil is the separate root-repo commit.
- `roadmap list --brief` 3,663 B vs `ROADMAP.md` 47,198 B (generated blocks 35,300 B; hand prose
  ≈11.9 KB). Noise-guard trips only at 100 KB.
- `docs/reference/gm-commands.md` 302.5 KB (cited only as "vendored" in one skill tree comment);
  `docs/third-party-cores/*.md` 277.5 KB of dated mine records.
- `third-party-cores/BalticCore-12.1.0.69587` 33 GB (same TDB one generation older than the ported
  one) + `third-party-cores/coreretail6-TrinityCore` 4.8 GB (byte-identical to upstream) = ~38 GB.
- `docs/traps.md` 54 KB / 466 lines / 2 headings. `stack.sh` 1,190 + `client.sh` 801 +
  `dev-loop.sh` 955 lines with duplicated verbs and ~60 lines of pre-2026-09-30 legacy.
- 117 `stack.sh new`; 22% died "branch already exists" (`stack.sh:560`); 32% stacks leaked.
- `docs/reference/gm-commands.md` is the only file the audit moves out of the working tree without
  changing behaviour; nothing here touches the live stack, applied migrations or slice worktrees.

## What landed (same session)

- **`stack.sh`** — `new` reuses an existing branch with un-integrated commits (default; `--fresh`
  dies), recreates a branch already contained in `bots`, and sweeps stacks older than
  `STACK_STALE_HOURS` (3) before creating (`--no-sweep` opts out); `rm --drop-branch` is the only way
  to discard un-integrated commits (the default keeps them). Dead legacy comment blocks trimmed, and
  `log/info/die` + `dbq` (16 duplicated `docker exec … mysql` sites) now come from
  `tools/stack/lib.sh`, sourced by `stack.sh`, `client.sh`, `dev-loop.sh`.
- **`framework/work.sh`** — `integrate`/`promote` stage and commit `framework/bots.bundle` in the root
  repo themselves (pathspec-scoped, no-op when unchanged; `BUNDLE_COMMIT=0`/`publish --no-commit`
  opt out).
- **`tools/roadmap`** — new `record` verb (update one record's fields by key, re-render, refuse a
  mutation that adds check findings) and `--commit` on `done`/`record`: one call replaces
  edit→render→hand-commit.
- **Context** — `docs/reference/gm-commands.md` (302 KB), the nine `docs/third-party-cores/*.md`
  (277 KB) and the `ROADMAP.md` hand prose moved to `docs/history/`; `ROADMAP.md` 47 198 → 35 827 B;
  the ~38 GB of throwaway third-party checkouts deleted; `docs/traps.md` regrouped under subsystem
  headings (body byte-identical); the noise-guard hook now warns (never blocks) on a whole-file read
  of the known-big docs and points at the cheaper read.
- **`tools/tdb-port`** — emitted source identity is now `--source`/`--source-ref` (default unchanged),
  so item 335a's Khaz Algar port cannot misattribute its rows; `tools/README.md` indexes all 13 tool
  dirs; the stale `wow-packaging` tool tree is corrected.
- **Linker** — lld was already the default on both build paths (`docker/Dockerfile.builder` +
  `-fuse-ld=lld` in `tools/build/cmake-common.sh`, `detect_linker` in `dev-loop.sh`); the audit's
  "still bfd" note predated it. Nothing to A/B; mold remains the one open lever (already a roadmap item).
