# tools/librover-harness

Offline oracle tooling for the LibRover C++ port (umbrella 678, contract `docs/librover-port.md`).

| path | what | item |
|---|---|---|
| `schemas/case.schema.json`, `schemas/route.schema.json` | the case profile and route result every oracle shares | 679 |
| `examples/` | three hand-written cases + routes (shape illustrations, not oracle output) | 679 |
| `check-contract <doc>` | validates the examples against the schemas and resolves every `path:line` in the doc; exit 0 = ok | 679 |
| `harness route <case>` / `harness validate <route>` / `harness smoke [DIR]` (routes `cases/smoke/*.json`, checks each `.expect.json` invariants, `smoke: N/10 pass`) | the Lua harness: real LibRover engine + data under lupa/LuaJIT, WoW API stubbed (`lua/`, [NOTES.md](NOTES.md)); prints one route JSON, `oracle: lua` | 680, 681 |
| `gen-cases snapshot\|build\|check` + `snapshot-queries.tsv` + `cases/set-v1/` (510 frozen cases, `manifest.json`, `coverage.md`); `check DIR` -> `set-v1: N/N schema-valid`, exit 0 only when all valid and N >= 500 | 682 |
| `diff` (match rule, mismatch ledger, pass rate) | 683 |

Run: `tools/librover-harness/check-contract docs/librover-port.md`.

Route one case: `tools/librover-harness/harness route tools/librover-harness/examples/case_b.json > /tmp/r.json` (exit 0 found, 1 none/UNSTUBBED, 2 error),
then `tools/librover-harness/check-contract --route /tmp/r.json` -> `route ok: found=true hops=N`.
