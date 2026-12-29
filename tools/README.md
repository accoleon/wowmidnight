# tools/

One directory per tool; each is a self-contained script or script set, run from the repo root.
Where a directory has its own `README.md`, that is the full command set; the table is the index.

| directory | command | what it does |
|---|---|---|
| `bench/` | `tools/bench/bench sessions` | baseline cost/context metrics over Claude Code session transcripts (read-only, no model calls) |
| `bot-config/` | `tools/bot-config/wow-bot-config show Bot.AutoLogin.Max` | a `Bot.*` option from its home `configs/bots.d/bots.conf` (the key's own comment block + value); `where <Key>` finds the C++ read sites |
| `build/` | `./build-trinitycore.sh` (drives `build/release-source.sh`) | the compile service of the host (`tools/build/compiler status`; it starts and ends by itself) and the image build: source staging, configure flags, build guard |
| `capacity/` | `tools/capacity/capacity run --slice SLICE` | a quick, repeatable bot capacity measurement on an up slice: quester steps through `Bot.AutoLogin.Max`, diff / BotPerf / cores per step, the 17 ms and 50 ms crossings; `compare` puts two runs side by side |
| `client-testing/` | `python3 tools/client-testing/read-state.py` | decode the addon's encoded state bar (`window-probe.py` checks the client window geometry) |
| `dispatch/` | `tools/dispatch/dispatch run --agent wow_slice --model sonnet --description "item N: ..." --prompt-file F` | a `wow_slice`/`wow_tooling` run as a headless `claude-api` process billed to the API credit (the PreToolUse hook redirects a plan session's Agent call to it while the pace picks the API); `resume`, `list`, `show` |
| `dungeon-recon/` | `tools/dungeon-recon/dungeon-recon place DenOfNalorakk --map 2825 --target live --missing` | dungeon creature spawn drafts with no sniff: Wowhead map points through UiMapAssignment, packs and counts from Mythic Dungeon Tools, navmesh z, a validate measure against the spawned ids |
| `dungeon-scout/` | `tools/dungeon-scout/dungeon-scout casters` | kickable-caster ranking and tuning audit for a slice's dungeon finders |
| `framework/` | `tools/framework/framework integration report` | the `bots` framework landing surface: `integration`, `promotion`, `prune`, `cores` |
| `gear-compiler/` | `tools/gear-compiler/import-gear.sh` | Zygor gear advisor stat weights -> `characters.bot_gear*` |
| `guide-compiler/` | `tools/guide-compiler/import-routes.sh --compile` | Zygor leveling guides -> `bot_guide_step` quest routes |
| `isolate/` | `tools/isolate/isolate create <name>` | worktrees for any item work at `.claude/worktrees/<name>` on `work/<name>` (every Claude Code worktree, through the WorktreeCreate hook): `create`/`list`/`remove`/`hold` |
| `log-retention/` | `tools/log-retention/log-retention run` | rotated worldserver logs: gzip after 1 day, delete after 5, 10 GiB cap (`run`/`install`/`status`; an hourly user timer); `prune-logs.sh` dedupes the runtime logs |
| `mmapbench/` | `tools/mmapbench/mmapbench --help` | benchmark/profiling harness for `mmaps_generator` against its experiment copy |
| `mplus-compare/` | `tools/mplus-compare/mplus-compare all --ref RUN --ours ARCHIVE --out DIR` | offline reference-vs-ours Mythic+ analyses (audit, survival, gather, healer, tank-gather, kicks, census) of a cached Warcraft Logs fight against a bots-events archive, with a ranked list of the largest gaps |
| `mplus-run/` | `tools/mplus-run/mplus-run report ARCHIVE --dungeon KEY --against OLD --out DIR` | plays a set of full Mythic+ keys on a slice (`play`), reports it beside older sets and the reference logs (`report`), shows whether a change happened (`changes`); one data file per dungeon |
| `observe/` | `tools/observe/observe <live|SLICE> snapshot` | read-only stack view: `snapshot` (readiness/binary/bots/migrations, absent evidence is `missing:<why>`), boot-scoped `logs --since-boot` / byte-cursor `--cursor FILE`, plus `console`/`exec`/`db`/`ready` |
| `progress/` | `tools/progress/progress` | what the live Claude Code Agent runs are doing (item, elapsed vs budget, idle, last tool calls, slice container); no model call |
| `publish/` | `tools/publish/publish push` | scan the commits GitHub does not have for secrets (gitleaks + the exact values of the local credentials), then push `main` and `bots`; `check` only scans |
| `queue/` | `tools/queue/drain status` | the local merge queue's drainer: `run` lands every queued head under the landing lock, `serve` is the daemon |
| `quest-audit/` | `tools/quest-audit/quest-audit check --from-dir DIR` | offline check of the leveling guides for quest objectives a bot cannot credit (missing spawns, loot, credits, gossip, triggers, prerequisites); `dump` exports the tables, `route` lists the guides one race plays |
| `quest-prereqs/` | `tools/quest-prereqs/quest-prereqs live --help` | classify bot-ledger quest prerequisite heads and emit breadcrumb SQL |
| `research/` | `tools/research/research "QUESTION"` | one web/code research question as a headless Claude Code job billed to the API credits; findings in `$RUNTIME_ROOT/research/<stamp>-<slug>/findings.md` (`list`, `show`) |
| `roadmap/` | `tools/roadmap/roadmap list` | the roadmap item master: `list`, `search`, `show`, `add`, `done`, `record`, `check`, `dispatch`, `vocab` (the closed enums as data) |
| `rotation-dsl/` | `tools/rotation-dsl/dslview.py --tree DIR` | the framework tree's `contrib/bots/rotations/*.dsl` as priority lists (the compiler lives in `contrib/bots/rotation-dsl/`) |
| `spawn-recon/` | `tools/spawn-recon/spawn-recon sources DenOfNalorakk --map 2825 --target live` | creature behavior (abilities, trigger, timing, target) from Warcraft Logs casts, LittleWigs/DBM, Mythic Dungeon Tools and DB2 into a reviewed spec and SmartAI drafts (read-only) |
| `spec-recon/` | `tools/spec-recon/spec-recon guide <file-or-url> --tree Totemic` | a class spec's rotation lists (priority lines and notes per hero tree, build and tab) from an Icy Veins, Wowhead or Method guide page, saved or loaded (read-only) |
| `spawn-scout/` | `tools/spawn-scout/spawn-scout --help` | guide quests whose ender or starter has no spawn anywhere, with candidate spawn SQL from wowhead coords (read-only) |
| `sql-migration/` | `tools/sql-migration/wow-sql-migration owner\|subject\|check` | the fork's SQL file rules: which file owns a row, a new file's path, safe to boot |
| `stack/` | `tools/stack/runtime-relocate.sh --check` | runtime-tree relocation + the shared readiness gate (the rest is sourced by `stack.sh`/`dev-loop.sh`) |
| `status/` | `tools/status/status` | one labelled status/drift snapshot: compose ps, `work.sh status`/`check`, the live `--version`, `stack.sh list`/`live`, `compiler status`; `--quick` drops the slow probes, `--probe NAME[,NAME]` runs only the named ones |
| `talent-compiler/` | `tools/talent-compiler/import-talents.sh` | Zygor talent builds -> `characters.bot_talent_build` |
| `take/` | `tools/take/take check <video>` | whether a recorded client take is fit to report or publish, from the file alone: frame rate, both meter windows present and filling, no stale meter, no What's New dialog, no Edit Mode; stills and a verdict per check (`--json`) |
| `tc-probe/` | `tools/tc-probe/tc-probe snapshot status` | the world-DB snapshot (TDB + updates via `worldserver -u`) and the world facts both compilers check against: spawns, event-only gate, quest givers, phase reach |
| `tdb-port/` | `tools/tdb-port/tdb-port emit --map N --out PATH` | port a third-party TDB spawn layer into a migration |
| `tests/` | `./check.sh` | the guard suite (`tools/tests/run-all.sh`); `--list` prints the suites, `--fast` is the pre-commit tier |
| `tidy/` | `tools/tidy/tidy gate --base REV --tip REV` | clang-tidy on a diff, in containers of the builder image; the merge queue starts `tidy after` on what it landed, and a new finding opens a roadmap item; its configure, build and clang-tidy run at nice 19 (`WOW_TIDY_NICE`), as the compile service's builds do |
| `travel-compiler/` | `python3 tools/travel-compiler/compile_travel.py --help` | LibRover instant-travel data -> the `bot_travel_edge` + gate `bot_condition` migration |
| `traps/` | `tools/traps/traps show <id>` | the trap registry (`registry.jsonl`) + generated `docs/traps-index.md`; query it (`list`/`search`/`show`/`vocab`) without reading `docs/traps.md`; `check`/`render` delegate to the validator `bun tools/traps/tests/registry.mjs [--write]` |
| `usage/` | `tools/usage/usage now` | Claude plan quota meter and router (`now`, `mark`, `delta`, `route`) |
| `video-recon/` | `tools/video-recon/video-recon run VIDEO --start 453 --broadcast-sql tdb/TDB_full_hotfixes_*.sql` | retail gameplay video -> reconstruction timeline: whisper speech + OCR of tracker/chat/gossip/zone, matched to `broadcast_text` and `ScenarioStep` |
| `youtube-upload/` | `tools/youtube-upload/youtube-upload --help` | upload recorded videos to a YouTube channel through the YouTube Data API v3 (`auth`, `whoami`, `upload`, `status`, `videos`); setup in its README |

## CLI convention

Every tool here is a CLI, and the CLIs are the tooling surface (`CLAUDE.md`).

**argv.** The subcommand first, then its flags, then positional arguments: `roadmap show 383`,
`observe <live|SLICE> logs --grep RE`, `stack.sh new <name> --with-client`. Every CLI answers `--help`
(or `-h`) with its own command list. `--json` exists on the query tools - `roadmap`, `traps`,
`bot-config`, `sql-migration`, `wowdb2` - not on the lifecycle/stack scripts (`stack.sh`, `client.sh`,
`observe`, `status`, `framework`). `client.sh --ops` prints its op table as JSON.

**result.** The payload is stdout; diagnostics, warnings and truncation notes are stderr (e.g.
`observe: truncated (…)`, `observe: exec timed out after Ns`). A failing command still prints its
evidence - `roadmap`/`traps`/`sql-migration check` print findings to stdout and exit 1.

**exit codes.** `0` success; `1` failure, or findings from a `check` (a legitimate answer, not a
tool failure); `2` usage or an unreadable input; `124` a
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

