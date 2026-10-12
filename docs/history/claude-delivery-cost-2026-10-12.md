# Claude Code delivery cost: re-run with slice rows (item 387)

Follow-up to [the 2026-10-09 baseline](claude-delivery-cost-2026-10-09.md), part (c): the same report after slice
runs exist. Sources: `tools/roadmap/roadmap cost --by-route|--by-agent` (item_runs), `tools/bench/bench sessions
--json` (62 transcripts), `tools/bench/bench commands --top 8`, `./stack.sh list` + `docker ps` (point in time).

## Per-run cost by route and agent (item_runs; Pro % is the share attributed to the run)

| agent | model | runs | usd api-equiv | Pro 5h % | per run 5h | Pro wk % |
|---|---|---|---|---|---|---|
| wow_slice | deepseek-flash | 12 | 1.46 | 20 | ~1.7 | 8 |
| wow_slice | sonnet | 5 | 2.35 | 25 | ~5 | 12 |
| wow_slice | opus | 2 | 2.58 | 7 | ~3.5 | 11 |
| wow_tooling | deepseek-flash | 14 | 1.18 | 25 | ~1.8 | 23 |
| wow_tooling | sonnet | 2 | - | 9 | ~4.5 | 11 |
| main | opus (run) | 20 | 60.58 | 134 | ~6.7 | 21 |
| main | opus (orchestration) | 14 | 3.09 | 14 | ~1 | 0 |

- A deepseek slice run costs ~1/3 of a sonnet one in Pro 5h (its % is the Claude orchestration around it).
- **Main-session work dominates**: opus main runs used 134 points of 5h quota across 20 runs - more than every
  subagent and delegate run combined (~86). The lever is what the main session does itself, not routing.
- n = 2-20 per row: directional. `bench delegate`'s `duration_s` repeats one value per item (item span, not the
  run), so wall time per run is not comparable across rows; `roadmap cost` `total_s` is the better proxy.
- 5 runs have no route/agent (`other`, 19 5h points): marks opened without `--route`; unattributable.

## Sessions before vs since the baseline (medians, main transcripts)

| | opus before (8) | opus since (29) | sonnet before (17) | sonnet since (3) |
|---|---|---|---|---|
| model calls / session | 61 | 42 | 22 | 26 |
| start context tokens | ~46k | ~41k | ~46k | ~42k |
| tool-result KB / session | 111 | 35 | 25 | 14 |
| cache hit | 98.1% | 98.1% | 96.4% | 97.5% |
| tool errors (total) | 18 | 33 | 7 | 2 |
| retries | 0 | 2 | 0 | 0 |

Start context fell ~5k tokens and opus result bytes per session fell ~3x. Tool errors per opus session fell
from 2.3 to 1.1 (mostly hook refusals, which are the intended cheap route).

## Bash result bytes, all transcripts

`sed` 1.86 MB (437 calls), `grep` 0.89 MB, `git` 0.57 MB, `roadmap` 0.40 MB, `cat` 0.37 MB, `python3` 0.28 MB,
`./stack.sh` 0.16 MB, `ls` 0.15 MB. `sed -n` range reads are now the largest single source - the item 452
60-line read cap covers the Read tool; whether it should cover `sed -n`/`cat` is item 457's re-measure.

## Still unmeasured

- **Orphan trend**: point in time 2026-10-12 only - 0 slice stacks, 4 containers (live). No history is kept.
- **Build-versus-model wait**: no phase timestamps. The nearest proxy is item 452's `transcript-audit --turns`
  poll share (25% of slice context), which item 457 re-measures after the 452 fixes.
