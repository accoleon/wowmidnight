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

## client-oracle (item 686)

`client-oracle preload CASES_DIR --sv <WTF/Account/<acct>/SavedVariables/WowTestHarness.lua> [--faction A|H]` writes the
`WowTestHarnessRover = {set, cases}` assignment (keeps `WowTestHarnessDB`; refuses while the client runs). `client-oracle run
CASES_DIR --target <slice> --char <name> -o OUT_DIR` drives `.wth get <char> route|rpoll|rcases` through `observe <slice> console`
and reads the `WTH reply` lines with a narrow `observe ... logs --grep`; `OUT_DIR/<case_id>.json` is the `route-all` layout, so
`harness diff lua:<cases> OUT_DIR --pair lua~client` works. `--dry-run` prints the command sequence and checks the 255-byte limit
and the Lua round trip. Details, override coverage and limits: NOTES.md "686".

Startup profile (item 687 run 8): LibRover keeps the walk *or* the fly variant of its baked graph, chosen once at its startup
from the riding spells (LibRover-1.0.lua:1413, :1774-1779). `preload --startup auto|CASE_ID|none` (default `auto`, the
commonest speed key among the preloaded cases) makes the dispatchers answer that profile outside a job too, so the graph is
built for the cases and not the logged-in character. Each job compares its own walk/fly key with the startup's (rpoll
`speeds`); `run` skips a case that does not fit as `startup_speeds_mismatch` (preload a second batch with `--startup <it>`).

`run` options (item 687): `--ids FILE` (one case id per line), `--resume` (skip cases whose output exists, append the jsonl files),
`--staged` (`route <id> staged`, writes `staged.jsonl` with the real start per case), `--before T` (repeatable staging step per case:
a console line, or `!` + a host command; `{target} {char} {case_id} {map} {x} {y} {z}` substituted) + `--settle S`. The staged set is
`staged-687.txt`; a staging recipe, e.g. `--before '!./client.sh {target} type ".go xyz {x} {y} {z} {map}"' --before '!./client.sh {target} type ".go xyz {x} {y}"'`
(the second snaps a z=0 start to the ground).

**Zone texts** (item 687): LibRover tags the start node with `GetZoneText`/`GetRealZoneText`/`GetSubZoneText`/`GetMinimapZoneText`
(LibRover-1.0.lua:2887-2890) and files it into a zonematch region by them when the player cannot fly there (Region.lua:65-79).
The cases do not carry them (frozen), so `client-oracle zones CASES_DIR --target SLICE --char GM [--ids F] [--resume]` teleports
the GM character to each distinct start (default: the two `.go xyz` lines above), asks the `rzone` verb and writes the sidecar
`zones-<set>.json` here (`{case_id: {zone, realzone, subzone, minizone, indoors, at}}`, rewritten after every start; a start
the teleport missed -> `zones-<set>.errors.jsonl`, no entry). `preload` merges it as `case.zones` (`--zones FILE` adds one from elsewhere, `--no-zones` leaves all out) and
`harness` reads every `zones-*.json` too (`HARNESS_ZONES=FILE` adds one, `HARNESS_NO_ZONES=1` ignores them). A slice cannot write
here: it runs `zones -o docs/evidence/<set>/zones-set-v1.json` and passes that file to both; the main session copies it in after review, so both oracles answer the same texts; a case with no
entry answers `""` on both sides.

**UiMaps follow the client** (item 687, user 2026-10-19): Rover.lua's `worldToUi` descends from the continent with
`C_Map.GetMapInfoAtPosition`, and `harness uimaps <client run>/trace.jsonl > uimaps.json` turns the client's rpoll `ui`
into `{case_id: {start, dest}}`. `harness` reads every `uimaps-*.json` here (`HARNESS_UIMAPS=FILE` adds one,
`HARNESS_NO_UIMAPS=1` keeps the box heuristic of `stubs.lua` `API.world_to_ui`) and answers those two points on the
client's UiMap; any other point, and a case with no entry, keeps the heuristic.
