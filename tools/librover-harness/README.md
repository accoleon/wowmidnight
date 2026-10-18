# tools/librover-harness

Offline oracle tooling for the LibRover C++ port (umbrella 678, contract `docs/librover-port.md`).

| path | what | item |
|---|---|---|
| `schemas/case.schema.json`, `schemas/route.schema.json` | the case profile and route result every oracle shares | 679 |
| `examples/` | three hand-written cases + routes (shape illustrations, not oracle output) | 679 |
| `check-contract <doc>` | validates the examples against the schemas and resolves every `path:line` in the doc; exit 0 = ok | 679 |
| the Lua harness (lupa/LuaJIT, WoW API stubs, case-profile-driven) | 680, 681 |
| the case-set generator (>=500 cases + coverage) | 682 |
| `diff` (match rule, mismatch ledger, pass rate) | 683 |

Run: `tools/librover-harness/check-contract docs/librover-port.md`.
