# tools/

One directory per tool; each is a self-contained script or script set, run from the repo root.
Where a directory has its own `README.md`, that is the full command set; the table is the index.

| directory | command | what it does |
|---|---|---|
| `bot-config/` | `tools/bot-config/wow-bot-config show Bot.AutoLogin.Max` | a `Bot.*` option from its home `configs/bots.d/bots.conf` (the key's own comment block + value); `where <Key>` finds the C++ read sites |
| `build/` | `./build-trinitycore.sh` (drives `build/release-source.sh`) | image/dev-loop build plumbing: source staging, persistent build dir, build-marker protocol |
| `client-testing/` | `python3 tools/client-testing/read-state.py` | decode the addon's encoded state bar (`window-probe.py` checks the client window geometry) |
| `gear-compiler/` | `tools/gear-compiler/import-gear.sh` | Zygor gear advisor stat weights -> `characters.bot_gear*` |
| `guide-compiler/` | `tools/guide-compiler/import-routes.sh --compile` | Zygor leveling guides -> `bot_guide_step` quest routes |
| `log-retention/` | `tools/log-retention/log-retention run` | rotated worldserver logs: gzip after 1 day, delete after 5, 10 GiB cap (`run`/`install`/`status`; an hourly user timer); `prune-logs.sh` dedupes the runtime logs |
| `observe/` | `tools/observe/observe <live|SLICE> snapshot` | read-only stack view: `snapshot` (readiness/binary/bots/migrations, absent evidence is `missing:<why>`), boot-scoped `logs --since-boot` / byte-cursor `--cursor FILE`, plus `console`/`exec`/`db`/`ready` |
| `roadmap/` | `tools/roadmap/roadmap list` | the roadmap item master: validate, render, list, search, done, `vocab` (the closed enums as data) |
| `rotation-compiler/` | `python3 tools/rotation-compiler/compile_rotations.py` | emits the `build/rotation/` cross-check artifact (no DB rows); the rotation rows come from `tools/rotation-dsl/compile_dsl.py` |
| `rotation-dsl/` | `python3 tools/rotation-dsl/compile_dsl.py` | `bot_rotations_dsl/*.dsl` -> `bot_rotation_strategies` rows |
| `sql-migration/` | `tools/sql-migration/wow-sql-migration next` | the repo's SQL migration id + stream-safety rules |
| `stack/` | `tools/stack/runtime-relocate.sh --check` | runtime-tree relocation + the shared readiness gate (the rest is sourced by `stack.sh`/`dev-loop.sh`) |
| `status/` | `tools/status/status` | one labelled status/drift snapshot: compose ps, `work.sh status`/`check`, the live `--version`, `stack.sh list`/`live`, `dev-loop --status`; `--quick` drops the slow probes, `--probe NAME[,NAME]` runs only the named ones |
| `talent-compiler/` | `tools/talent-compiler/import-talents.sh` | Zygor talent builds -> `characters.bot_talent_build` |
| `tdb-port/` | `tools/tdb-port/tdb-port emit --map N --out PATH` | port a third-party TDB spawn layer into a migration |
| `tests/` | `./check.sh` | the guard suite (`tools/tests/run-all.sh`); `--list` prints the suites, `--fast` is the pre-commit tier |
| `traps/` | `tools/traps/traps show <id>` | the trap registry (`registry.jsonl`) + generated `docs/traps-index.md`; query it (`list`/`search`/`show`/`vocab`) without reading `docs/traps.md`; `check`/`render` delegate to the validator `bun tools/traps/tests/registry.mjs [--write]` |
| `video-recon/` | `tools/video-recon/video-recon run VIDEO --start 453 --broadcast-sql tdb/TDB_full_hotfixes_*.sql` | retail gameplay video -> reconstruction timeline: whisper speech + OCR of tracker/chat/gossip/zone, matched to `broadcast_text` and `ScenarioStep` |
| `voidspark-compiler/` | `python3 tools/voidspark-compiler/compile_voidspark.py` | Voidspark APLs -> the first-revision rotation DSL |

## CLI convention

Every tool here is a CLI, and the CLIs are the tooling surface (`CLAUDE.md`); the omp/pi `wow_*`
devices are thin shims over them, not a second implementation.

**argv.** The subcommand first, then its flags, then positional arguments: `roadmap show 383`,
`observe <live|SLICE> logs --grep RE`, `stack.sh new <name> --with-client`. Every CLI answers `--help`
(or `-h`) with its own command list. `--json` exists on the query tools - `roadmap`, `traps`,
`bot-config`, `sql-migration`, `wowdb2` - not on the lifecycle/stack scripts (`stack.sh`, `client.sh`,
`observe`, `status`, `framework`, `delegate`). `client.sh --ops` prints its op table as JSON.

**result.** The payload is stdout; diagnostics, warnings and truncation notes are stderr (e.g.
`observe: truncated (…)`, `observe: exec timed out after Ns`). A failing command still prints its
evidence - `roadmap`/`traps`/`sql-migration check` print findings to stdout and exit 1.

**exit codes.** `0` success; `1` failure, or findings from a `check` (a legitimate answer, not a
tool failure); `2` usage or an unreadable input; `3` `wow-sql-migration next` id overflow; `124` a
GNU `timeout` cap (also `137`, the `timeout -k` SIGKILL grace) - `observe exec` and a `status`
probe report it. Exceptions: `status` always exits `0` (a snapshot is an answer, and its per-probe
lines carry the failures), and `stack.sh`/`client.sh` exit `1` on a usage error rather than `2`.

**bounded model-facing output.** A verbose human result is rendered through `tools/lib/bounded_out.py`
(Python CLIs), `tools/lib/bounded-out.sh` (remaining only for the bash scripts, i.e. `build-trinitycore.sh`) or `tools/lib/bounded-out.ts` (bun): an `ok|fail <what> exit=N` verdict, the first error line(s)
plus the last ~25 lines with an explicit `… N lines elided …` marker, and a `full output: <path>` line
when anything was cut - so the model's view is small and the rest is one Read away. `--json` payloads
are authoritative and never bounded.

**root resolution.** Every CLI resolves the repo root from its own script path (or the git common
dir), never from the cwd, so it runs from a nested directory, a slice worktree (`stacks/active/<n>/tree`)
or the main checkout alike. `--root`/`$*_ROOT` override where a tool offers one; the resolved root is
printed where it matters (`status` prints `repo=`).

