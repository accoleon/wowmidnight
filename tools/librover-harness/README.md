# tools/librover-harness

Offline oracle tooling for the LibRover C++ port (umbrella 678, contract `docs/librover-port.md`).

| path | what | item |
|---|---|---|
| `schemas/case.schema.json`, `schemas/route.schema.json` | the case profile and route result every oracle shares | 679 |
| `examples/` | three hand-written cases + routes (shape illustrations, not oracle output) | 679 |
| `check-contract <doc>` | validates the examples against the schemas and resolves every `path:line` in the doc; exit 0 = ok | 679 |
| `harness route <case>` / `harness validate <route>` / `harness smoke [DIR]` (routes `cases/smoke/*.json`, checks each `.expect.json` invariants, `smoke: N/10 pass`) | the Lua harness: real LibRover engine + data under lupa/LuaJIT, WoW API stubbed (`lua/`, [NOTES.md](NOTES.md)); prints one route JSON, `oracle: lua` | 680, 681 |
| `gen-cases snapshot\|build\|check` + `snapshot-queries.tsv` + `cases/set-v1/` (510 frozen cases, `manifest.json`, `coverage.md`); `check DIR` -> `set-v1: N/N schema-valid`, exit 0 only when all valid and N >= 500 | 682 |
| `harness route-all` / `diff` / `ledger` (section 7 match rule, mismatch ledger `ledger.jsonl`, `schemas/ledger.schema.json`) | 683 |

Run: `tools/librover-harness/check-contract docs/librover-port.md`.

Route one case: `tools/librover-harness/harness route tools/librover-harness/examples/case_b.json > /tmp/r.json` (exit 0 found, 1 none/UNSTUBBED, 2 error),
then `tools/librover-harness/check-contract --route /tmp/r.json` -> `route ok: found=true hops=N`.

Oracle diff (item 683):

- `harness route-all CASES_DIR -o OUT_DIR` writes `OUT_DIR/<case_id>.json` for every case (`found:false` when no route).
- `harness diff LEFT RIGHT --pair lua~cpp|client~cpp|lua~client|lua~lua [--ledger PATH] [--no-ledger] [--json]`; each side is a dir of
  route JSONs or `lua:<cases dir>` (routed live). Prints `MISMATCH <case_id> <clause> <detail>` (clause a found, b non-walk hops, c cost,
  `missing-left|right`; hop index is within the non-walk/fly list), then `diff <pair>: m/n match (pct%)`. Exit 0 all match, 1 mismatch, 2 error.
- Ledger: new mismatches append as `unexplained`; known ones update `last_seen`; a ledgered case that now matches becomes `resolved`.
  `harness ledger list [--open] [--unexplained]`; `harness ledger explain <case_id>@<pair> --cause router-bug|librover-bug|db-gap|accepted --evidence E [--overlay-ref R]` (`librover-bug` needs `--overlay-ref`).
- `harness diff --selftest`: self-diff of cases/smoke (10/10) plus three seeded mutations in a temp ledger; prints `selftest: ok`.
