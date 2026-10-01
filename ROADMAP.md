# WoW: Midnight — bots: open work (index)

**Index only — one row per open item, with the row's own status marker, a verbatim excerpt and a line
pointer into the full row.** Item numbers are stable and shared with [`ROADMAP-done.md`](ROADMAP-done.md),
where a delivered item is found under the **same number**; current behaviour, architecture and
configuration are in [`AGENTS.md`](AGENTS.md); the narrative — designs, live evidence, A/Bs and the
traps — is verbatim in [`docs/history/`](docs/history/).

**Verbatim pointer.** Every `Ln` below is a line in
[`docs/history/roadmap-verbatim-2026-09-30.md`](docs/history/roadmap-verbatim-2026-09-30.md) — the
byte-exact copy of the pre-compaction `ROADMAP.md` (sha256
`7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2`) — which holds the row's full
acceptance text, its evidence and the user's verbatim answers. The `status` column is the row's own
leading marker, as written (`open` = the row carries none). Excerpts are verbatim prefixes, never
paraphrases: nothing here claims more than the row it points at.

**The LFG family serves one rule (user, 2026-09-27):** the human player is the centre and the bots exist
to make that player's queue resolve — any queue, DPS included, which is the one every retail realm
leaves waiting. Items 100/68 (per-wait era matching) and 173/174 (generate uncovered role/level seats
with class diversity preference) are delivered; the fill's own gates (`Bot.Dungeon.*`) are live.

## Waiting on you

**No question *in this section* is awaiting an answer as of 2026-10-01.** The rounds closed on
2026-09-29 (24 + 14 + 10 + 10 answers, plus the round-H/G follow-ups and the round-2 scope answers) and
the efficiency audit's round of 10 on 2026-10-01 (ledger `local://efficiency-audit-decisions.md`; the
answers are in the decision block below and the applied half is item 316), and the build-tooling
audit's two rounds (9 then 4 answers) on 2026-10-01 (ledger `local://dockerfiles-audit-decisions.md`;
applied half item 318) and every answer is recorded
in the item rows and, verbatim, in the decision blocks below.

That is **not** the same as "nothing is open": the work list is [`## Open items`](#open-items) below, and
a row there may still pose a choice nobody has asked yet — pose it with the decision digest, do not infer
it. The session-scoped digests (`local://decisions-2026-09-29-*.md`) were the working ledger; the durable
record is these blocks plus the verbatim archive.

## Decisions taken (historical record — no longer pending)

| round / decision | item ids named in the block | verbatim excerpt | L |
|---|---|---|---|
| 24 items from the mine/roadmap digest, 4 rounds of 6 — per-decis | 2,62,69,74,84,120,121,126,143,149,154,191,199,205,206,207,210,211,218,219 | Decided 2026-09-29 (24 items from the mine/roadmap digest, 4 rounds of 6 — per-decision text | L18 |
| second batch | 2,62,154,199,205,206,207,210,211,218,221,223,224 | Decided 2026-09-29 (second batch) (14 items from the roadmap scan's rounds 5-7, `r2` superse | L27 |
| fifth batch, the post-outage status round — ledger | — | Decided 2026-09-29 (fifth batch, the post-outage status round — ledger | L56 |
| eighth batch, round H — the digest re-posed in question form | 221,226,227 | Decided 2026-09-29 (eighth batch, round H — the digest re-posed in question form): the isola | L68 |
| seventh batch, round G — the "what else do you need" round | 221,226,227 | Decided 2026-09-29 (seventh batch, round G — the "what else do you need" round): `226`+`227` | L76 |
| sixth batch, the round after item 241's verdict — ledger | — | Decided 2026-09-29 (sixth batch, the round after item 241's verdict — ledger | L90 |
| Item 240 is closed and item 241 corrected, both by measurement ( | 2,207 | Item 240 is closed and item 241 corrected, both by measurement (2026-09-29 night). 240: ever | L98 |
| third batch | 2,62,199,205,206,207,210,211,219,221 | Decided 2026-09-29 (third batch) (the proc scope, the heal swap policy and skyriding — round | L106 |
| 94/96/133/139 | — | the dungeon run, first pass done 2026-09-29 (Amelia queued as *damage*, specific dungeon `Gn | L119 |
| D1 | — | the guide kill-id tie-break - decided 2026-09-29: prefer the scripted/encounter-bound entry, | L120 |
| D2 | — | the boss-loot pool shape - decided 2026-09-29: keep the independent per-item rows (the two g | L121 |
| 154 (placement) | — | the seven authored spawns' placement — checked 2026-09-29, three corrected (migration `2026_ | L122 |
| fourth batch | 199,205,209,221,222,226,227,231,232,234,241 | Decided 2026-09-29 (fourth batch) (ten items from the entrance/exit/LFG-follow-on round, all | L124 |
| efficiency audit, round 1 (10 answers) — ledger `local://efficiency-audit-decisions.md` | — | Decided 2026-10-01 (efficiency audit round 1): remove `stop_builder` (measured 1.13 s/cycle for nothing: `docker stop -t 1` pays the full grace on a `sleep infinity` PID 1, and `builder_jobs` counts markers, not containers); db `mem_limit 4g` + `memswap_limit 4g`; `--innodb-redo-log-capacity=2G` for the deprecated log-file-size key; `prune-logs.sh` called from `work.sh promote`; `Logger.bots` gets its own rotating appender; the DBErrors boot flood is root-caused in a slice, then pruned; `--cpuset-cpus` on builders; `ld.lld` + `-fuse-ld=lld`; a read-tool guard for >100 KB records + the `docs/history` index; reclaim the dead builder volume, the superseded image and the uncited A-B log. Two follow-ups answered in the same round: **re-stand the whole live stack now** (done the same session: boot 11 s, 23 bots back, `Bots.log` live, Server.log `Bot ` lines 1441 → 0, db VmSwap 566 MB → 0 with 2 GiB redo) and **implement all four remaining optimizations** (item 315) | — |
| build-tooling audit (Dockerfiles, build/dev speed, tooling, guards, isolation) — round 1 (9 answers) + round 2 (4) — ledger `local://dockerfiles-audit-decisions.md` | 318 | Decided 2026-10-01 (build-tooling audit): "Delete both, keep the docs pointer" (corrected the same round — the premise was wrong, the machinery is `--no-framework`'s safety net) · "Measure cold vs warm context transfer first" · "dev-loop.sh auto-builds it too" · "Measure mold once" · "Merge the two final-stage passes into one RUN" · "Fix the omp isolation backend instead" (blocked: omp is a compiled ELF, `sudo -n` unavailable) · "Merge into one, also update documentation to simplify." · "session_start hook that reaps >2 h stacks" · "Push the affordance boundary into the harness" (blocked → upstream). Round 2 (the corrected Q1 + the residual): "Keep it, fix the stale comments" · "Add a `wow_isolate` tool" · "Prune it" (`slice/dberrors`) · "Add them to ROADMAP.md" | — |
| fourth batch | 205,226,227,241 | Decided 2026-09-29 (fourth batch) · the run's own verdict: `DungeonFinish`'s 205/210 verific | L146 |
| RoleplayCore-12.1-ulatek (1 answer, 2026-10-01 — ledger `docs/third-party-cores/roleplaycore-ulatek-findings.md`) | 320 | Decided 2026-10-01 (the mine analysis's single choice, answer **verbatim**): *"Mine the engine fixes now (path A)"* — port the fork's standalone fixes (`AsyncAcceptor` race, `TraitHandler` retry, the `EventMap`/`ScriptedCreature` one-liners, `AggressorAI::CanAIAttack` + `Creature::HasInvisibleModel`, the RoleplayCore `OnPlayerUpdate` hook) as one item + slice; the encounter *content* port (path B, weeks, per-expansion slices) stays unopened, and migrating onto their tree (path C) is refused — it has no bot system. | — |

## Open items (by priority)

Ordered by priority; `delivered so far` names the half that already exists (its detail row is in
[`ROADMAP-done.md`](ROADMAP-done.md)).

| # | status | what is left | delivered so far | L |
|---|---|---|---|---|
| 209 | open | the core's own exit is still a no-op | — | L162 |
| 154 (entrances) | open | 44 % of our guide corpus is unreachable by the finder: 87 of the 198 dungeon maps our compiled guides c… | — | L163 |
| 255 | open | the strategy A/B on real numbers (item 221's residual): the metric now exists | the logger (patches 0255-0257); the null first A/B… | L164 |
| 257 | open | the human's own Chromie Time era gates their Dungeon Finder queue, and nothing says so: in the demo run… | item 256's evidence; `.bots chromietime`; the era g… | L165 |
| 258 | SOLVED | SOLVED 2026-09-30 (root tree + a measured recipe) | — | L166 |
| 259 | SOLVED | SOLVED 2026-09-30 in the root tree | item 256's evidence (the skew is in EVIDENCE.md and… | L167 |
| 260 | open | the run labels the human as `(healer)` although she queued Dps: `Bot 'Amelia' (healer) guide tip (step…` | — | L168 |
| 261 | DELIVERED | DELIVERED 2026-09-30 (patches 0301 + 0307; the mechanism promoted at `770c0211930c`, and the arms measu… | — | L169 |
| 262 | CORRECTED | CORRECTED 2026-09-30 (by item 265's slice, which reproduced the wipe and refuted the first verdict's me… | — | L170 |
| 263 | ACCEPTANCE CAVEAT | ACCEPTANCE CAVEAT: the entry settle shares its runs with item 261 | item 256's evidence; slice `wipewhy` (item 262's me… | L171 |
| 264 | DECIDED | DECIDED 2026-09-30 (six answers, recorded verbatim; the answers are the mapper's contract): (1) emitter… | items 220(b)/221 (the tank-scoped port and the stra… | L172 |
| 264 (compiler) | open | the packaging step the item always asked for: a compiler turning Voidspark's APL family into strategies… | — | L174 |
| 264 (decisions + the contract) | open | The user's three answers and the architecture they sit in | — | L176 |
| 265 | FIXED AND VERIFIED | FIXED AND VERIFIED 2026-09-30 (patch 0260, slice `anchor265`, evidence `docs/evidence/265-anchor/`) | — | L177 |
| 266 (DSL consequences) | open | The shape answer supersedes the row storage, so it owes three follow-ons (user-decided direction, not a… | — | L178 |
| 266 (shape answer) | open | The ladder is a compiled DSL, one row per spec; the table is renamed | — | L179 |
| 266 | open | the Voidspark strategy compiler (the packaging step, roadmap item 264's instrument) | — | L180 |
| 267 | DELIVERED | the rotation DSL: a format, a C++ parser/evaluator, and one spec proved end to end (created by item 266… | — | L181 |
| 268 | DELIVERED | the rotation DSL's name checks (created by this review, 2026-09-30) | — | L182 |
| 154 | open | every modern dungeon has zero loot (sampled 11 Dragonflight/Midnight maps: Azure Vault 44 creatures wit… | Azure Vault bosses (world SQL `2026_09_27_14`); nin… | L183 |
| 49 | open | the dungeon goal's residual: a run walks the guide's own boss order and pull points, credits and kill-g… | — | L184 |
| 62 | open | the world-data half | the controller half (patch 0105) | L185 |
| 74 | open | the listing half of the client's Group Finder list (the read half answers the client) | patch 0104 | L186 |
| 2 | Delivered | Delivered 2026-09-29 | the placement, situation, stack and timer halves (p… | L187 |
| 84 | open | the compiler still drops a guide's ` / invehicle` scene/vehicle step, so such a leg is skipped instead… | — | L188 |
| 230 | Delivered | Delivered 2026-09-29 (patch 0227, slice `slice-cosmetic-stalker`: world SQL renumbered to `2026_09_30_0…` | — | L189 |
| 191 | open | human-in-the-loop: instruct, don't replay (item 190) | item 190 | L190 |
| 196 | open | an all-bot dungeon run driven by the compiled Zygor *dungeon* guides | — | L191 |
| 199 (follow-ons) | open | two measured follow-ons from the item-199 fix (0218), both outside its file (2026-09-29, `LfgNoTeleport…` | — | L192 |
| 199 | open | an accepted proposal that produces no teleport | — | L193 |
| 205 | open | the dungeon run's completion handshake: `LFGMgr::FinishDungeon` flips every member to `FINISHED_DUNGEON…` | the run driver + the loot window (patches 0186/0188… | L194 |
| 206 | open | the dungeon pack *cluster* is the knob, not the cap: at `Bot.Dungeon.MaxPackSize = 6` the best case was… | the pack probes and the density rule (patches 0186/… | L195 |
| 207 | open | a holy-paladin healer does not heal: 0 `heals '…' with rotation spell …` lines in two 5-man runs (46 an… | the heal path and the compiled ladders for disc/mis… | L196 |
| 210 | open | the run's kill book is pack-scoped: `UpdatePack` credits only creatures in the committed `run.Pack`, so… | the kill book and the guide-kill gate (patches 0186… | L197 |
| 211 | open | the party gather has no timeout: `PartyGathered` (BotDungeonMgr.cpp:903-911) holds a pull until every l… | the pull timeout and the pack give-up (patches 0186… | L198 |
| 218 | open | the run has no wipe policy | the pull hold (0204), the tank coverage (0205/0206)… | L199 |
| 219 | open | Two more keying defects, measured 2026-09-29 (item 242's by-product, same mechanism as the rows below):… | the dungeon guide compiler (`tools/guide-compiler`)… | L200 |
| 220 | open | what the other mines' LFG and tank sides do better: (a) delivered 2026-09-29 (patches 0208/0209, slice… | — | L201 |
| 221 | Delivered | Delivered 2026-09-30 (patch 0215 the interface + characters `2026_09_29_89` schema / `_90` rows, patche… | the existing `bot_rotation*` tables + the compiler,… | L202 |
| 222 | open | the five verified roleplaycore one-liners (`GetRedirectedContentTuningId`'s wrong operand | — | L203 |
| 223 | open | the group wedge watchdog (Voidspark's read-only `stranded / split / cohered_idle / false_combat` classi… | — | L204 |
| 224 | open | item 5's residual travel pair: DB-authored nav links (hot-reloadable, mmaps untouched) and accepting a… | the Voidspark pointers (`v2` findings §7 #2/#7, plu… | L205 |
| 226 | Delivered | Delivered 2026-09-30 (patch 0253, slice `pull226`, evidence `docs/evidence/226-227-pull-density/`): one… | the pack probes and the density rule (patches 0186/… | L206 |
| 227 | Delivered | Delivered 2026-09-30 (patch 0253, slice `pull226`): `Bot.Dungeon.GatherTimeoutSeconds = 45` bounds `Par…` | the pull hold and its watchdog (patch 0204); slice… | L207 |
| 228 | Delivered | Delivered 2026-09-29 (patch 0231, slice `slice-healguard228`; the runner-side residual stays open in it… | — | L208 |
| 229 | open | the no-teleport reproduce-then-fix slice (item 199's decided work, r5): reproduce in a slice, then fix… | patch 0053 (the synthetic teleport ack), 0151 (the… | L209 |
| 231 | Delivered | Delivered 2026-09-29 (patch 0231, slice `slice-healguard228`: `ResolvePartyHealTarget`'s `target_type =…` | the reading (the conf key exists, nothing reads it) | L210 |
| 232 | VERIFIED UNREACHABLE | VERIFIED UNREACHABLE 2026-09-30 (branch `slice/swapverify232b @ c19c363a75`, evidence `docs/evidence/23…` | the design (`local://healcancel-design.md`) and the… | L211 |
| 233 | open | skyriding / dynamic flight (C′): port the union delta behind `Skyriding.Enable` (default 0) | the survey (`local://skyriding-survey.md`) and its… | L212 |
| 234 | open | the modern/delve Dungeon Finder entrances | patch 0229 (the 75-id file); the 48-map trigger fil… | L213 |
| 235 | DELIVERED AND VERIFIED | DELIVERED AND VERIFIED 2026-09-30 (patches to be numbered at integration; branch `slice/lfgexit235 @ 8d…` | the reading (patches 0201/0214; `BotMgr`'s own exit… | L214 |
| 236 | PENDING-HUNK EXERCISED | PENDING-HUNK EXERCISED 2026-09-30 (branch `slice/lfgpending236 @ e67ceca39a`, evidence `docs/evidence/l…` | patch 0218 (the no-teleport fix). **2026-09-30: the… | L215 |
| 237 | open | item 222's decided first half | — | L216 |
| 238 | open | a fresh slice must reproduce live behaviour: its cloned `characters` DB is stale (empty `bot_dungeon_gu…` | the `AGENTS.md` recipe (still in place for repair) | L217 |
| 239 | open | two sessions, one repo: `wow_stack new` gains an ownership marker (the owning session/ticket) and refus… | the tools' existing "refuse loudly on what it can d… | L218 |
| 240 | open | the vanished 47-map `lfg_dungeon_template` file | patch 0219 (the `EntranceRows` shape); the trigger… | L219 |
| 241 | Corrected again | Corrected again 2026-09-29 (by item 245's slice, which probed the pathfinder directly): the MECHANISM b… | — | L220 |
| 242 | Closed | Closed 2026-09-29 by measurement: every one of the 24 is CORRECT AS AUTHORED | — | L221 |
| 243 | NOT delivered | NOT delivered | — | L222 |
| 244 | DELIVERED | DELIVERED 2026-09-29 | — | L223 |
| 245 | DELIVERED | DELIVERED 2026-09-29 (patch 0238) | item 241's run (`docs/evidence/241-nodewalk/`); pat… | L224 |
| 246 | open | the pathfinder's 74-point budget: `FindSmoothPath` gives up and the pack is passed over (item 245's fal… | — | L225 |
| 247 | open | the resurrection assistant: a bot never raises a dead groupmate, in combat or out (user, 2026-09-29, fi… | — | L226 |
| 248 | open | the Wailing Caverns dungeon guide's zone coordinates were converted onto the *world* map, 2400 yd outsi… | — | L227 |
| 250 | DELIVERED | DELIVERED 2026-09-30 (patch 0262, branch `slice/routefit250`, evidence `docs/evidence/250-route-class-b…` | — | L228 |
| 251 | DELIVERED | DELIVERED 2026-09-30 (patches 0263-0267 | — | L229 |
| 252 | DELIVERED | DELIVERED 2026-09-30 (root-tree tooling, no patch: `tools/guide-compiler/compile_guides.py` + its READM… | — | L230 |
| 253 | Verified | Verified in slice `pull226` (2026-09-30), and it is its own item: the pattern reproduces on the item-22… | — | L231 |
| 249 | open | the dungeon run must never walk the party to a target that is not inside its own instance (the containm… | — | L232 |
| 264 (verified 2026-09-30) | open | the compiler is built, reproducible and consumed by nothing | — | L233 |
| 266 (decided 2026-09-30, round 2 — the scope answers) | open | The three answers that scope the rest of the pipeline (user, verbatim: *"Evaluator first, on the one pu… | `tools/voidspark-compiler/README.md` ("The target r… | L234 |
| 267 (superseded by the promoted delivery two rows below) | open | the DSL evaluator + stage 3's migration, on spec 73 first, with native's ladders in the same effort (th… | slice `DslEvaluator`; the two agents' briefs; this… | L235 |
| 267 (DELIVERED 2026-09-30, promoted — see `ROADMAP-done.md`) | DELIVERED | the DSL is parsed and played live, and it is the live engine's only loader | — | L236 |
| 264/266/267 (steering 2026-09-30) | open | the DSL is the committed source, not a build artifact (user, verbatim: *"DSL (domain specific language)… | — | L237 |
| 269 (DELIVERED 2026-09-30, promoted — see `ROADMAP-done.md`) | DELIVERED | the last two hard-coded combat spell tables go: discovery + the DSL. The audit's question | the audit itself: the DSL-only rotation, the three… | L238 |
| 313 (found 2026-09-30 by item 303's client verification) | open | a client's *effective* RBAC set is smaller than the role it is linked to, and it shifts between sessions | the verification itself; `AGENTS.md`'s RBAC trap | L239 |
| 314 | DELIVERED (dominant class) | DELIVERED 2026-10-01 (slice `dberrors`, branch `slice/dberrors @ 076a0e829c08`; evidence `docs/evidence/314-dberrors-flood/EVIDENCE.md`): the dominant class is `creature_template.faction = 0` on 83,724 rows (`FactionTemplate.db2` has no row 0), fixed by `sql/updates/world/master/2026_10_01_01_world_creature_faction_zero.sql` (`UPDATE creature_template SET faction = 35 WHERE faction = 0`; 35 is the loader's own fallback, `ObjectMgr.cpp:1025-1027`), applied by the slice's real updater. Paired-boot A/B: **18,692,697 B / 176,721 lines → 9,566,781 B / 92,997 lines**, and the class-census diff is exactly the one line the fix targets (83,724 lines / 9,125,916 B). **Corrects the ticket's premise: one boot is ~18.7 MB, not ~8 MB** — `Appender.DBErrors` rotates at 10 MiB and does not cap a boot, so the 8.1 MB file was only the tail. A TDB re-import reintroduces the rows until the file is re-run (in the migration header). **Integrated and live** 2026-10-01: `work.sh integrate slice/dberrors` replayed the commit onto `bots` (`1fe1a99b3a` → `c2a5cb9ff9`, bundle republished), and the live worldserver's own updater applied it at the restart that followed — `world.updates` carries the row, `creature_template WHERE faction = 0` went **83,724 → 0**, the fresh boot's `DBErrors.log` is **9,566,781 B / 92,997 lines with 0 faction lines**, byte-identical to the slice's arm B, and 23 bots were back online 10 s after the boot line. **Deliberate, recorded drift**: `bots` is `c2a5cb9ff9` while image == live stay `1fe1a99b3a` — the integrated commit carries only `sql/updates/…` and its evidence, no C++, so the binary is unaffected and the fix is live through the data; `framework/work.sh status` reports the drift to the next session, and a promote is the only thing that restores the triple (declined here: it means an image rebuild the change does not need). Run one before a *measurement* session | the 2026-10-01 measurement; the slice's boot census; the live post-integration boot | — |
| 317 | open | the DBErrors residual the item-314 fix leaves (the flood halves, it does not empty): model-data 28,219 lines; `creature_template` disallowed `unit_flags`/`unit_flags2` 23,220 (+733 on `creature`, +489 `flags_extra`); loot-template "Entry does not exist but it is used by …" 10,385 (gameobject 5,790 / spell 2,265 / item 2,024 / disenchant 306); `quest_poi` 5,635; `creature_quest_currency` 4,995; empty-pool 1,801; `creature_questender`/`starter` npcflag 2,030; `npc_spellclick_spells` 1,560 — each a separate TDB data gap needing per-entry authoring (`unit_flags` needs the effective flag set per entry; method in `docs/reference/azure-vault-audit.md`) | item 314's census and its `EVIDENCE.md` | — |
| 315 | DELIVERED | DELIVERED 2026-10-01 (root-tree tooling, no framework patch; decided in the same round as item 316 — "implement all four"): the build-marker protocol extracted to `tools/build/build-marker.sh` (marker written **before** the budget is asked for, so two same-second builds each see the other; liveness by pid **and** `/proc/<pid>/stat` start time, so a recycled pid no longer pins every build at the floor; the image build announces itself with the same marker). Verified on the real script: 0 foreign markers → `-j28`, 2 → `-j9`, dead pid → `-j28` + cleaned, recycled start time → `-j28`. `configure_if_needed` answers its questions on the host (fingerprint, recorded argv sha, cache existence) and caches the container-side two (`safe.directory`, PCH flags) against the container id: **9 → 3 `docker exec` round trips per build-only cycle, measured A/B**. `migration_preflight` memoized against a hash of `sql/updates` + the container's id/`StartedAt`/mounts (a failing run never writes the stamp); verified: unchanged inputs → stamp untouched on a deploying cycle, a touched sql file → re-opens, no reconfigure on any cycle (the host fingerprint is byte-identical to the container's). Deploy: the container's binary hash is read once and reused, so `.prev` is a host `cp` when the local file provably *is* the running binary (the `docker cp` fallback stays), and the 96 KB lib copy runs only on a cycle that deployed something | — | — |
| 316 | DELIVERED | DELIVERED 2026-10-01 (root-tree tooling + config, no framework patch; the audit's round of 10 applied — ledger `local://efficiency-audit-decisions.md`): the builder park removed (1.13 s/cycle of pure cost), `--cpuset-cpus` on builders, `cmake/` + `CMakeLists.txt` in the change-detection gate (an edit there printed "no source change" and never built), db `mem_limit`/`memswap_limit` (8g — the cap must clear the 4G pool it contains; the first cut at 4g was corrected the same day, before any load) and `--innodb-redo-log-capacity=2G`, bots moved to their own rotating appender, `prune-logs.sh` wired into `work.sh promote` (and its default scope fixed for `stacks/active/<name>/logs`), `docker/Dockerfile.builder` (lld) + `-fuse-ld=lld` on both build paths, the noise-guard read rule + the `docs/history` read-cost index, and the reclaim pass | — | — |
| 318 | DELIVERED | the ignored runtime trees still live *inside* the checkout, so everything that copies it pays for them: `client/` 126 GB, `data/` 30 GB, `mysql/`, `tdb/`, `logs/`, `stacks/` — omp's `isolated: true` walks them (`FICLONE …/mysql/auto.cnf`), a `cp -a` of the root is 165 GB, and no exclude/ignore knob exists on the omp side (a compiled ELF — upstream, or an ignore-aware mirror). The route the audit measured but did **not** take: move them behind symlinks (live-safe, no container restart — a same-filesystem rename keeps the bind mount) **plus** `cp -aL`-style fixes at `stack.sh:129`/`:176`, which currently `cp -a` and would turn `stacks/db-template/mysql` into a link to the *live* datadir | the isolation that did land for workers: `wow_isolate` (`.omp/worktrees/<slug>`, 30 ms / 13 MB / 355 tracked files) | **delivered 2026-10-01** (root-tree tooling; no framework patch): the trees were *renamed* to `../wowmidnight-runtime/` (same filesystem — no byte copied, inode preserved, and the live containers kept their bind mounts without a restart), and the checkout keeps 8 **absolute symlinks** (`client`, `data`, `mysql`, `tdb`, `logs`, `stacks/{active,db-template,client-template}`); `tools/stack/runtime-relocate.sh --check\|--apply\|--undo` performs and reverses the move (asserts each move kept the moved tree's **own** inode, refuses to run while a stack is up) and `tools/stack/runtime-trees.sh` gives `runtime_root`/`runtime_dir` to `stack.sh` + `update-tdb.sh`. The route the audit flagged as a *risk* was live, not theoretical: `cp -a --reflink=always` turned the slice's `mysql/` into a **link to the live datadir**, two mysqlds shared `ibdata1`, and the live one died (`log sequence number … is in the future`, then the worldserver's `Lost connection to MySQL`) — recovered with `FLUSH TABLES` + a restart (`mysqlcheck` OK, `creature_template` 227633 unchanged). The copier is now `cp -RH --preserve=all --reflink=always` at both call sites (host + root helper), proven by a probe (`-a` → SYMLINK, `-RH` → REALDIR with the inner link kept) and by a `wow_slice` acceptance run: `stack.sh new` cloned an **independent** datadir (inode 53576251 ≠ live 53569940, same device, 30 MiB gained) and booted it (227633 templates); the reap left no directory, worktree, branch or container. Two traps recorded in `docs/traps.md`; `git clean -xdn` fell from walking 285 GB to **0.027 s**. | — |
| 320 | DELIVERED | DELIVERED 2026-10-01 (branch `slice/slice-rpcengine320b`, commits `c2b917f1eb` + `5bfa17a3d6`, replayed onto `bots` @ `012e8296ec`; bundle published; live stack still `c2a5cb9ff9` until the promote) — the `RoleplayCore-12.1-ulatek` engine-fix mine (created 2026-10-01 by the analysis at `docs/third-party-cores/roleplaycore-ulatek-findings.md`; user answer, verbatim: *"Mine the engine fixes now (path A)"*). Port the fork's **standalone** fixes onto our tree — each file's base is byte-identical to ours, so the hunks apply directly: (1) `common/network/AsyncAcceptor.h` **+64/−10** — the accept/close shutdown race (`shared_ptr<AcceptState>` replaces `atomic<bool> _closed`; a pending accept must own a socket on the listener context, so `AsyncAccept` locks and the accepted handle is handed to a socket on the worker context); (2) `game/Handlers/TraitHandler.cpp` **+10** — retry `TraitMgr::ValidateConfig` without the all-currency requirement when a commit fails `LearnResult::UnspentTalentPoints`; (3) `common/Utilities/EventMap.h` **+4** — `uint32` `ScheduleEvent`/`RescheduleEvent` overloads (ours is `Milliseconds`-only, so integer literals do not compile); (4) `AI/ScriptedAI/ScriptedCreature.h` **+2** — `ScriptedAI::DoMeleeAttackIfReady()` forwarder; (5) the pair that only compiles together: `AggressorAI::CanAIAttack` (`AI/CoreAI/CombatAI.{h,cpp}`) and the `Creature::HasInvisibleModel()` it calls (`Entities/Creature/Creature.{h,cpp}`, added by the same port — the scenery-creatures-must-not-engage fix); (6) the **RoleplayCore-inherited** `ScriptMgr::OnPlayerUpdate` + `PlayerScript::OnUpdate` and its 5-line `Player.cpp` call site (`Scripting/**` is untouched by the port, so it comes from the RoleplayCore half, `third-party-cores/RoleplayCore/src/server/game/Scripting/ScriptMgr.h:1336`). **MUST NOT be ported:** the `Guild.cpp` (56→57 / 55→56), `GuildMgr.cpp` (52→55), `Player.cpp` mail/inventory and `CharacterDatabase.cpp` index hunks — measured to be *only* the port's own `item_instance_modifiers` extension (`craftingModifiedStat1`, `craftingModifiedStat2`, `forcedItemLevel` added to `SelectItemInstanceContent`; our `sql/base/dev/characters_database.sql:3276` table has 3 columns), so they read the wrong columns on our DB. Acceptance: the slice builds and boots, a bot logs in, and the worldserver survives a clean stop/start with the exact `wow_stack logs`/`console` lines quoted. **Evidence (2026-10-01).** Build clean (`build: 79s`; the fix's recompile `7s` + `11s` restart); boot `World initialized in 0 minutes 9 seconds`; 2 bots online (`Furybot 34`, `Trailbot 30`). The AsyncAcceptor path: `down` → Server.log `Halting process...` with the containers stopped, `up` → the boot line back, then three in-container connects to the world port each answered the `SMSG_AUTH_CHALLENGE` header `57 4f 52 4c 44 20 4f 46 20 57 41 52 43 52 41 46` ("WORLD OF WARCRAFT") — the released handle re-assigned into a worker-context socket and a session started. Whole-`Server.log` crash markers: `terminate` 0 · `Segmentation` 0 · `core dumped` 0 · `SIGSEGV` 0 · `Aborted` 0 · `Stack trace` 0 · `Pure virtual` 0 · `Assertion` 0. **The review gate earned its keep:** it found that the ported `AggressorAI::UpdateAI` guard called the *virtual* `CanAIAttack(nullptr)`, which two in-tree overrides dereference without a null check — `npc_pet_dk_bloodworm` (28017) and `npc_pet_dk_risen_ghoul` (26125), `Pet/pet_dk.cpp:43`/`:123` — fixed in commit `5bfa17a3d6` by the qualified non-virtual call; a live pet-owner reproduction was **not** achieved (no DB2 spell summons 28017, `.cast` and `.npc add` are `Console::No` in this build, both online bots are warriors), so that half rests on the static proof and is stated as such in the commit body. | `docs/third-party-cores/roleplaycore-ulatek-findings.md` §4.1/§4.2/§7A | — |

## Numbers with no surviving record

Item numbers **85, 89, 93, 102, 111, 130, 146** appear in no file in this repository — they were recorded
only in session handoffs discarded before the archive existed. Numbers **158–168** are *patch* numbers,
not item numbers. The narrative archive is the only place a record could still be
([`docs/history/roadmap-narrative.md`](docs/history/roadmap-narrative.md),
[`docs/history/roadmap-handoffs.md`](docs/history/roadmap-handoffs.md)); otherwise `docs/history/` and the
`bots` branch log are the fallback.

## The artifacts, as a list

```bash
framework/work.sh log            # the framework commits, one per retired patch number
git -C trinitycore log --oneline # subjects; the item where a patch is item-scoped
ls local_sql_fixes/{world,characters}/   # each SQL file with its provenance header
framework/work.sh status         # branch / bundle / upstream drift
```

`patch NNNN` is a frozen historical vocabulary resolved by
[`framework/patch-map.tsv`](framework/patch-map.tsv); new work is cited by commit subject or sha. The
pre-compaction text of this file — every row above in full — is
[`docs/history/roadmap-verbatim-2026-09-30.md`](docs/history/roadmap-verbatim-2026-09-30.md).
