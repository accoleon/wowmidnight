# Claude Code delivery cost: baseline and proposals (item 387)

Evidence only; no policy applied. Sources: `tools/bench/bench sessions --json` (22 transcripts, 19 with model
calls, 2026-10-09) and `tools/roadmap/roadmap cost --by-route|--by-agent` (item_runs). Re-run both to refresh.

## Measured

| | opus main (8) | sonnet (11) |
|---|---|---|
| model calls / session | 67 | 25 |
| start context tokens | ~45k | ~47k |
| tool-result bytes / session | 121 KB | 35 KB |
| cache hit | 97.8% | 96.1% |
| tool errors (total) | 18 | 5 |

- Retries (identical tool_use repeated): 0 in all sessions.
- Tool-result bytes by tool across sessions: Bash 1.10 MB, Read 0.21 MB, everything else <15 KB each (Bash ~84%).
- Start context is ~45k tokens in *every* session. AGENTS.md + CLAUDE.md are ~14.6 KB (~4k tokens), so ~90% of
  the fixed cost is outside the project's instruction files (system prompt, tool schemas, skill list, MCP text).

## Route comparison (roadmap item_runs; mechanical tooling work only - no slice run is recorded yet)

| route | runs | seconds | usd api-equiv | api $/h | Pro 5h % |
|---|---|---|---|---|---|
| deepseek (pi) | 5 | 1365 | 0.36 | 0.96 | 4 (orchestration share) |
| main (opus/sonnet run) | 2 | 907 | 0.96 | 3.8 | 3 |
| sonnet wow_tooling | 1 | 702 | - | - | 9 |
| main orchestration after a run | 3 | 413 | 0.49 | 4.3 | 2 |

Same-sized tooling work cost ~9% of Pro 5h on a Claude subagent versus 0-3% for the review of a delegate run.
n is 1-5 per row: directional, not a rate.

## Not measured (no data source exists)

Orphan processes/stacks over time (only a point-in-time `ps`/`stack.sh list`: none), build-versus-model wait
(no phase timestamps in transcripts), slice-run cost (no slice item_runs rows), wall time per accepted item
(item_runs `total_s` is the nearest proxy, shown above).

## Proposals (await user decision; none applied)

1. **Do not trim AGENTS.md/CLAUDE.md further for token reasons** - they are ~9% of start context; 385's remaining
   agent-exposure work has little to gain. Close 385 on the work already delivered.
2. **Attack the ~40k harness baseline instead**: count what the skill listing and deferred-tool/MCP text cost
   (disable unused MCP servers such as Chrome/Docs for this project; shorten skill descriptions) - the lever is in
   settings, and it is paid on every session and subagent.
3. **Keep routing mechanical work to delegate**: the one comparable pair favours it; add slice runs to the data
   before changing the slice routing.
4. **Bash output is the tool-result cost**: the hook already refuses noisy shapes; a `bench` per-command top-N
   over Bash results would show which commands to add rules for.
5. Collect a week of marks, then re-run this report with slice rows before touching `wow_slice` exposure.
