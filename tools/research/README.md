# research

Runs one web/code research question as a headless `claude -p` session and keeps the findings in a file, so
research (wowhead, Icy Veins, SimulationCraft, Warcraft Logs, the third-party cores, the questing addons) runs
outside an interactive session.

```
tools/research/research "How does a Beast Mastery hunter use Bloodshed?" --context-file ctx.md --out /tmp/f.md
tools/research/research list
tools/research/research show 20261208
```

- Billing: `--billing auto` (default; the `WOW_CLAUDE_BILLING` variable sets the default) takes
  the billing resolved by `tools/lib/claude_billing.py` (flag, `WOW_CLAUDE_BILLING`, the config's `billing.research`, then `usage pace`'s `billing_choice`; plan when the pace cannot be read or `claude-api` is missing).
  `--billing api` runs the per-user `claude-api` wrapper, which bills the Anthropic API key (see
  `docs/operations.md`, "Headless Claude billing"); the tool refuses with a message when `claude-api` is not on
  PATH. `--billing plan` runs `claude` with `CLAUDE_CONFIG_DIR=~/.claude-personal`. An API-billed run's
  `total_cost_usd` is appended to the credit's ledger (`usage ledger add --tool research`); a failed ledger write
  is reported and never fails the run.
- The session is capped by `--max-budget-usd` (default 3) and `--timeout-min` (default 30), runs with cwd = the
  repo root, `--permission-mode dontAsk` and only `WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`,
  `Bash(rg:*)` and `Bash(dev-tools/wowdb2/bin/wowdb2:*)`. `third-party-cores/` and the client AddOns directory
  are added with `--add-dir` when they exist. The prompt goes on stdin.
- The prompt holds the question, the optional context, the places to look and the output contract: a report with
  `## Answer`, `## Findings` (each claim with a URL or path:line) and `## Open questions`.
- A run dir `$RUNTIME_ROOT/research/<UTC stamp>-<slug>/` holds `prompt.txt`, `stream.jsonl`, `err.log`,
  `findings.md` and `meta.json` (question, model, billing, `cost_usd`, duration, turns, exit status).
- Exit 0 with findings, 1 when the run produced no result (stderr tail printed), 2 on a usage error.

Tests: `tools/research/tests/selftest.sh` (fake `claude-api`/`claude` on PATH; no model call).
