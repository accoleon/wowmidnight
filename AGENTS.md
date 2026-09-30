# WoW: Midnight — TrinityCore Docker stack + player-bot framework

TrinityCore **master** (12.x / Midnight, live client build **12.1.0.69933**) on Docker Compose, plus a
server-side **player-bot framework**, shipped as a thin git bundle of the `bots` branch
(`local_sql_fixes/cpp/bots.bundle`, fetched and checked out by `docker/Dockerfile.trinitycore` — a local reproduction of
the upstream CircleCI `pch` job + `contrib/Docker/Dockerfile`; `docker-compose.yml` points at
`trinitycore/trinitycore:local` and carries a matching `build:` stanza, so `docker compose build` and
`up --build` work too. The `bots` branch is the development branch — `skill://wow-packaging`).

**Where to read what.** This file = current state, architecture, the build/run/verify loop and the
traps. [`ROADMAP.md`](ROADMAP.md) = open work and the decisions waiting on the user;
[`ROADMAP-done.md`](ROADMAP-done.md) = delivered items, **same item numbers**, one line + artifact
each, so "item 49" resolves in one of the two. The *why* behind either — designs, live evidence, A/Bs
and traps — is verbatim in [`docs/history/`](docs/history/) (`framework-log.md` patch by patch,
`roadmap-narrative.md`, `roadmap-done-narrative.md`, `roadmap-handoffs.md`); read it only to learn
*how* a decision was reached. The reference tables are skills (below), read on demand. Tool guides:
[`docs/build-tooling.md`](docs/build-tooling.md), [`docs/dev-stacks.md`](docs/dev-stacks.md),
[`docs/bot-questing-strategy.md`](docs/bot-questing-strategy.md),
[`docs/bot-autogearing.md`](docs/bot-autogearing.md).
**`bot_rotations_dsl/` = the authored source of the bot rotation strategies** (user steering 2026-09-30):
one `<strategy>/<spec>_<slug>.dsl` file per `bot_rotation_strategies` row — header directives carry the
row's combat policy, then the ladder in the rotation DSL, whose **grammar is the executable
`tools/voidspark-compiler/dslcheck.py`** — compiled into SQL by `tools/rotation-dsl/compile_dsl.py`, so a
tuning edit is a file edit and only a *new gate* is a C++ change; its README has the layout, the pipeline
and the import rules. `third-party-cores/` = the read-only reference
mines (proprietary repacks, third-party forks), and their write-ups are
`docs/third-party-cores/*-findings.md`; refresh the checkouts with the
**`wow-update-third-party-cores` tool** (`.omp/tools/wow-update-third-party-cores.ts` - it fetches
all five and updates the clean ones; `status` reports without writing, and it knows this project's
checkouts rather than guessing). **Mining trap (2026-09-29):** Voidspark is a *packaging* repo - no
`src/` tree on disk, only `patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch` (11.7 MB,
~290k lines) - and `grep` over that file stops at ~4 MB while its core hunks sit past line 266k, so a
grep-only sweep of it reads *nothing*. Read it by line range. **These mines are read privately and never distributed, so a
licence is not a gate on what we port from them**: an analysis says what the code *is* and how it
maps onto ours, not what copying it would require. `dev-tools/wowdb2` = client-data queries.

**Reading order for a new task:** the *State* table, then the section for the subsystem you touch,
then the matching `ROADMAP-done.md` item; `grep -n '<topic>' docs/history/framework-log.md` for the
narrative behind a feature.

**The workflow tools** (`.omp/tools/*.ts`, mounted as `xd://<name>`; each encodes one workflow's
invariants, reports by default, and refuses loudly rather than half-doing the job): `wow_stack` and
`wow_client` drive one slice, `wow-integration` replays the finished `slice/*` branches onto `bots`
and re-exports them as the bundle (`work.sh integrate`, which ends in `work.sh publish`),
`wow-promotion` runs the promotion preflight and
then `work.sh promote`, `wow-prune-slices` reaps the delivered slice branches, `wow_db2` queries the
client's DB2 files, and `wow-update-third-party-cores` refreshes the reference mines.

> **Build host:** AMD Ryzen 9 9950X3D, 192 GB DDR5. Builds are fast (the whole framework rebuilds in a
> couple of minutes) and the persistent `ccache` cache mount means only changed translation units
> compile — never avoid `./build-trinitycore.sh` out of build-time concern. **That ccache is a BuildKit
> cache mount** (`exec.cachemount`), so a bare `docker buildx prune -af` wipes it and the next build is
> cold (measured 2m57s when the cache was reaped on 2026-09-30: 288 GB of images → 12 GB, 3 TB of cache →
> 0). A named volume would be immune, but this daemon's builder **rejects** `RUN --mount=type=volume`
> (`unsupported mount type "volume"`, even with a pinned `docker/dockerfile:1.11` frontend), so reap
> **scoped** instead: `docker buildx prune -f --filter type=regular` drops the layer cache and leaves the
> ccache mount alone; `--filter type=exec.cachemount` is the deliberate wipe.
>
> **Dual stack:** this stack runs **simultaneously** with an AzerothCore (WotLK 3.3.5a, ChromieCraft
> HD) stack at `/home/accoleon/WoWWrath/azerothcore-wotlk` (`ac-*` containers + `ollama`), hence the
> remapped Midnight ports below.

## Asking the user to decide (the decision-digest format)

**Every open choice that needs the user's call is presented as a batched question digest, never as
prose buried in a report** — the user asked for this by name (2026-09-29: *"I really like the decision
digest presentation like this; record this as a preference for this project - all choices/questions
requiring my decisions should be presented this way. This helps prevent necessary decisions from being
lost."*). A finished piece of work therefore ends with the work's evidence **and** the next decisions.

The shape:

* **10 questions per round, looping.** Answer a round, the next ten arrive; the user can stop at any
  point (and say so), and can also answer in prose.
* Each question carries a **short chip header naming the item** (e.g. `218 · wipe policy`), one
  sentence of context with the measured evidence, and **2-5 concrete options** whose descriptions
  carry the tradeoff, the cost and the reference. **Mark the recommended option.**
* The UI's *Other (type your own)* is the escape hatch — the user often replaces an option list with
  their own design. **Record a typed answer verbatim**, and when it opens a design question (as
  "turn Voidspark's tank ladders into a `VoidSparkStrategy`" did) scope it with follow-up questions in
  the next round instead of guessing at the implementation.
* **Record every answer immediately and verbatim** in a durable place — the running ledger during the
  session, then `ROADMAP.md` / `ROADMAP-done.md` (and the matching `docs/history/` narrative) when the
  round closes. Stopping mid-loop must never lose what was already chosen; a deferred item stays in
  the digest with its reason attached.
* Ask **after** the current work item is finished (or when it is genuinely blocked on the answer), not
  mid-implementation, and never ask for anything the repo, the config or the tools can answer.

The first use of the format is item 220's round: ledger `local://lfg220-decisions.md`, answers folded
into `ROADMAP.md` when the round closes.

**The digest is the channel, not a ceremony.** Every choice that needs the user's call is posed in the
question UI (chip header, 2-5 options with the tradeoff and the recommendation marked) at the moment it
arises or when the current work item closes — a choice written as a prose option list inside a report is
a bug, and so is answering a counter-question in prose and leaving the choice open there. 2026-09-29: two
answers were taken properly (D1, D2), but after the user's counter-question D2 sat in prose through
several turns as "Open for your call: …" instead of being re-posed, which is exactly the loss the format
exists to prevent. A deferred choice stays in the *next* round with its reason attached, and the ledger
tracks each as presented / answered / deferred so no choice is ever restated as if still open.

## State (2026-09-30)

The framework branch `bots` is **308 commits** at `5fe36f9f6ae8`, shipped as the thin bundle
`local_sql_fixes/cpp/bots.bundle` (5.1 MB, a thin export of `origin/master..bots`, so any clone of
upstream can fetch it and the branch is reproduced without a patch index; it replays onto `origin/master`
`edabc454d0` — the local `master` is level with it; `local_sql_fixes/cpp/work.sh check` is the
preflight). The trim that landed with the bundle went **312 → 308 commits** and dropped the 79 320
inserted lines (38.5 % of the retired series' insertions) a later commit had removed, so the branch's tree is
**byte-identical** to the pre-trim tip `ac52b2cd79ee` (`git diff` between the two is empty) with no
add-then-remove churn left in the history.
The live image and worldserver were re-stood from it on 2026-09-30 and report `TrinityCore rev.
5fe36f9f6ae8` (bots branch) — that master plus the whole framework. Since the batch last
promoted (2026-09-29 night, `bots` = **236 patches** at `16489982b9` — the `NNNN` numbering throughout
this file is the retired one, resolved by `local_sql_fixes/cpp/patch-map.tsv`; see the packaging
trap): **the frost proc stream's stages C+D (0232-0236: the Icicles/Freezing/Shatter scripts and
bindings, the tick, the mastery mods, the spec-64
ladder rows), the heal guard + holy-paladin ladder rows with the now-read `Bot.Heal.Enabled` (0231), the
`Cosmetic Barrier Stalker` made truly cosmetic (0227) and the modern/delve Dungeon Finder entrances
(0229)** — the three world migrations those carry were **renumbered inside their slice branches**
(`_00`→`_04`, `_01`→`_05`, `_02`→`_06`) because the applied stream had already reached `2026_09_30_03`,
and an id below it is skipped silently. The batch before it:
**item 2's stages A+B (0216/0217 - the Voltaic Blaze binding and its pair of condition rows) and
item 199 (0218, a re-queued LFG group is moved into its run, not only handed the state)**, on top of
**item 221's one strategy interface (0215)** with the re-homed rotation-strategy schema
(`characters 89` + `90` — the schema had to be re-homed out of an already-applied file, or the promoted
worldserver would have crash-looped on an unknown column) and the boss-spawn placement fix (`world 97`, three
spawns snapped to the floor the client stands on). Then the previous batch: the pack cap default 5 (0200), the departure teleport that lands every member outside the
instance (0201, item 209) with the abort fix that made it safe (0202), the ranged stand-off re-issue
(0203), the pull hold for a recovering member (0204), the tank's threat discipline - coverage, a
healer is never the threat reference, the ceiling only protects a mob the tank holds, and the
reference is the enemy's top threat rather than a taunt-masked tank (0205, 0206, 0207) - the LFG
fill's offline-pool reuse with the send-time proposal hook (0208, 0209; item 220(a), slice
`slice-lfgreuse2`) - and then the wipe cascade (0210-0214, item 218, slice `slice-wipe218c`): R4's
revive-away-from-camp, the R1-R8 cascade, the latch fix, the dungeon-scoped `Bot.CorpseRecovery.InDungeons`
gate, and the two halves the revive-off A/B found (the wipe book advances with every member down; a
dungeon death revives at the dungeon entrance server-wide, behind `Death.DungeonReviveAtEntrance`). The
boot applied that batch's world/characters SQL (see the Database row).

**The latest batch (item 269, 2026-09-30, patches 0309-0312 — the audit that closed the last two hard-coded combat spell tables):** the question was whether anything is still hard-coded, and the answer is now a clean *no*. `BotAI.cpp`'s six-class taunt switch and `BotRotationMgr.cpp`'s `GetWeaponEnchantSpell` bridge are deleted, and the DSL gained its first **derived spell**, `taunt` — a name whose value is a function of the bot (`BotRotationMgr.cpp`'s `DERIVED_SPELLS[]`, cross-checked by `dslcheck.py --check-engine` exactly like the gate vocabulary), legal both as an action's spell id and as an expression atom, resolved from the bot's class-ability data (`SkillLineAbility` + `SPELL_EFFECT_ATTACK_ME`, the class-resurrect derivation). 23 native ladders (the six taunt-capable classes) and `voidspark` spec 73 now carry the peel as a ladder rule of the form `when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted` — so the peel is the *strategy's* for both strategies, not the engine's — and the two shaman imbue gates name the ENCHANT spell (334302/334294) because the client data links nothing to 33757/318038 (both a bare `SPELL_EFFECT_DUMMY`; `spell_shaman.cpp` casts the enchant). **The one id the engine still names is the monk's 115546** (`CLASS_MONK` in `ResolveDerivedSpellId`): the monk's Provoke is a class ability whose only effect is a `DUMMY`, its taunt sits on the script-cast 116189, and 116189 has no ability row — measured, and the reason the discovery cannot close that class. Slice `slice/taunt269` proved the token live (a warrior tank casting 355 from a ladder line with no literal id anywhere, 30 lines; the per-class matrix resolving 115546 and the ability-walk ids) but **did not** observe the peel line itself, the runtime-teach branch, or the shaman imbue arm — recorded as such. The rows are an **edit to an applied migration** (`2026_09_30_23`, generator output: a content-hash change re-runs it, and a full DELETE+INSERT per row makes that idempotent — the live `updates.timestamp` moved to the promote's boot). Residual, resolved in the same day's **269c** (patch 0312): the now-readerless **`peel_taunt`** policy field, `SELECT` entry, DSL directive and column are gone (live: `bot_rotation_strategies` is 9 columns, both services `RestartCount 0`), and it landed as its *own* promote on purpose — a `DROP COLUMN` applied by the old binary in a rebuild window would crash-loop it, where the row change only degrades rotations, so isolating it keeps that blast radius a diagnosis rather than a mystery.

**The batch before that (item 268, 2026-09-30, reviewed against item 267's C++, patches 0294/0295):** the
rotation DSL's *name* and *arity* checks. `dslcheck.py` had been permissive about names — it refused an
unknown action, target and quantifier keyword, but accepted `when made_up_gate(3) -> cast 116` with
"0 conformance error(s)" — while the loader refuses an unknown gate, symbol or set **all-or-nothing per
(strategy, spec)**, so a typo would have applied and cost that spec its whole rotation at the next boot.
It now declares the engine's vocabulary (`ENGINE_GATES`/`ENGINE_SYMBOLS`/`ENGINE_SETS`, from
`aplmap.GATES` + the mapper's derived names + the quantifier element fields) and cross-checks it against
`BotRotationMgr.cpp`'s own `GATES[]`/`SYMBOLS[]`/`SETS[]` (`dslcheck.py --check-engine [<path>]`, so a
slice can check its worktree). Patch **0294** implements the three gates `aplmap` declared and
`emit_native_dsl.py` already emitted but the engine lacked — `self_aura_remaining`, `target_aura_stacks`,
`target_distance` — each proven live by a firing cast **and** its control probe. Patch **0295** makes
gate arity engine-declared: `GateInfo` gained a defaulted `Arity` column, **16 of the 79 rows** declare
the minimum arguments their body reads, and the parser refuses a short call (`gate 'has_aura' needs 1
argument(s), got 0`) with `Load` dropping that ladder alone. After the promote the live boot read
`53 DSL ladder(s) of 606 rule(s) and 0 refused` — no live ladder declares an arity it does not satisfy.
No SQL in this batch.

**Then the parked branches (same day, patches 0296-0303):** five integrated per the user's decision —
`stranded`'s stranded-member survey (item 223), `convfactorcheck`/`convfactorrecheck`'s conversion-factor
acceptance (item 259: `factor=1.0000` FAILS with the cursor oracle off by exactly 768/720 →
`0.9375` PASSES), `lfgpending236`'s pending-member exercise (item 236: the hunk fires and the proposal
still dies — the client UI is what is missing, not the API), and `leashanchor`'s follow-suspension
(item 261: **the mechanism is in `bots` and live, its four live arms are still unrun**, so a slice on
the DB-crafted run route is running). `swapgate232` was **not** integrated: cut 07:25, three hours
before the item-267 DSL cutover, its `NextLadderHeal` is the deleted
`std::vector<BotRotationStep>`/`DefaultGateResult` walker where HEAD has the
`BotRotationDsl::Program` member overload — merging it would resurrect removed machinery beside the
live resolver, so item 232's clock half is a *port* onto that overload and remains unwritten.

**Then the two evidence landings (patches 0304-0307):** `slice/swapgate232`'s evidence only (its code
commit stayed on the branch — 0304-0306), and `slice/leasharms261` (0307), which closed item 261's
suspension: with the **shipped** `Bot.Follow.Enabled = 1` the hold opens (0 `starts following` in either
hold window), releases when she is back inside `HumanLeashYards`, and the 180 s wait + 30 s grace stand
the run down with all five members out — on a run crafted straight into `characters.lfg_data`, with one
correction to the parked recipe that is worth knowing: **`lfg_data.state` is 5 (`LFG_STATE_DUNGEON`),
not 4** (`LFG.h` has a gap at 4 and `LFGMgr::_LoadFromDB` honours only 5 and 6, so `state = 4` loads as
`LFG state 'none'` and no run is driven at all). The fixture recipe (`fixture.sql`, `grant_go.sql`) is
in patch 0307.

**And the port (patch 0308):** `slice/healswap232` finished item 232's clock half — the heal swap's
replacement rung is allowed when its *own* global cooldown ends before the in-flight cast lands. The
margin had to go **inside the ladder's readiness test** (`BotRotationDsl::Context::Clock`, read by
`G_Ready`), because a shipped heal rule carries `ready(<spell>)` inside its guard; a post-guard test
would never see the rung. Both arms ran live on the slice's build: the switch-off arm had zero swap
lines over a proven damage stream, and the switch-on arm produced the clock-named decline (no more
`spell 0`) **and a real swap**. The shipped default stays `Bot.Heal.SwapEnabled = 0`.

| Component | Status |
|---|---|
| Source (`trinitycore/`) | ✅ `origin/master` `edabc454d0`; framework on `bots` at **308 commits**, tip `5fe36f9f6ae8`, tree byte-identical to the pre-trim `ac52b2cd79ee`; shipped as the thin bundle `local_sql_fixes/cpp/bots.bundle` (5.1 MB, `origin/master..bots`) that replays cleanly (`work.sh check`); the retired 312-patch numbering resolves through `local_sql_fixes/cpp/patch-map.tsv` (see Traps) |
|Image / live `worldserver`|✅ `trinitycore/trinitycore:local`, rebuilt and re-stood 2026-09-30 from the bundle (the item-267 promote, its two follow-ups, item 268's gates + arity, the five parked branches, then item 232's port, and item 269's derived-spell token with the two combat tables it deleted, plus its `peel_taunt` retirement) — **verified by `worldserver --version`**: on 2026-09-30 the image binary and the live stack both report `TrinityCore rev. 5fe36f9f6ae8 2026-09-30 12:45:25 -0700` (bots branch), 23 bots online, i.e. **image == live == the branch tip == the published bundle**, with the boot's `53 DSL ladder(s) of 629 rule(s) and 0 refused` re-checked on the live rows, `bot_rotation_strategies` at **9 columns** (`peel_taunt` dropped) and `dslcheck --check-engine` at `arity declared on 16 of 79 gate(s)` + `the declared vocabulary agrees`; `RestartCount 0` on both trinitycore services, which carry **`restart: always`** so a dockerd kill revives them (see Traps)|
| Per-slice stacks (parallel agents) | ✅ `./stack.sh` + `./dev-loop.sh --stack` + `./work.sh integrate\|promote` (`docs/dev-stacks.md`) — portless, btrfs-reflinked DB clones |
| Client slice | ✅ a slice can run a **headless game client** on its own server (item 190/192; `skill://wow-client-slice`); the `sway` mode's keys go through `keyinject` (the compositor's virtual-keyboard protocol with a real evdev keymap, built into `trinitycore/wowclient:local`) — **never** through a uinput device (see Traps and `docs/client-input-isolation.md`) |
| Client-data queries | ✅ `dev-tools/wowdb2` + the `wow_db2` tool: 374 DB2 layouts, drift-checked |
| MySQL 8.0 (`wowmidnight-db`) | ✅ running, healthy |
| worldserver / bnetserver | ✅ running, `worldserver-daemon` **ready**; realm "Trinity" registered |
| Databases (auth/characters/world/hotfixes) | ✅ auto-updated; auth accepts build **69933** (also 69875/69814) — `auth.realmlist.gamebuild` = 69933, `build_info` carries it. The 2026-09-29 batch applied at boot: world `50`, `60`, `70`-`78`, `80`-`88`, `90`-`95` + characters `80` (each present in its DB's `updates`); the evening promotes then applied world `97`, characters `89` + `90` + `92`, and auth `90` (each in its DB's `updates` - `92` is item 2's Voltaic pair, and the live `bot_rotation` then held 571 `native` + 24 `voidspark` rows). The night promote's boot then applied world `2026_09_30_02`-`2026_09_30_06` (the 48-map entrance triggers, the 42 raid rows, and the three renumbered slices: the frost bindings `_04`, the Stalker row `_05`, the 75 delve/modern entrances `_06`) and characters `2026_09_29_94`-`_96` (glacial spike, the holy-paladin ladder, the Icicles ladder); `world.lfg_dungeon_template` is now **254** rows and `characters.bot_rotation` **599**. The 2026-09-30 evening promote then applied characters `2026_09_30_20` + `_21` (the `bot_guide_class` table - 56 rows - and the class/band cursor repair: 13 violating cursors deleted, **0** left, and only the fitting Rogue row still class-locked), on top of world `2026_09_30_07` |
| Client (`client/`) | ✅ btrfs reflink copy of the live client, **12.1.0.69933** (`./update-client.sh --check`) |
| Client data | ✅ extracted from 69933: `dbc` (1125 files), `maps`, `vmaps`, `mmaps` (17 GB, 27,856 tiles), `cameras`, `gt`; pre-69933 copies kept as `data/{dbc,cameras,gt}.69814`. **Provenance skew, measured and left as-is (2026-09-29):** `maps/` is Sep 26 (the 69933 client — the `.tilelist` files embed build `0x0001112d` = 69 933) while `vmaps/` and `mmaps/` are Sep 23 (the earlier 69814 set). A re-run of stages 2+3 (`vmap4extractor` + `vmap4assembler`) against the current client produced **28 460 vmtiles with the identical name set** and map 34's real tiles **md5-identical**, so the skew has no observable effect; re-run only when the client changes |
| Pathfinding | ✅ `mmap.enablePathFinding = 1` |
| Live login / play test | ✅ Midnight client (Burralis) logs in and enters world; AzerothCore 3.3.5a also OK |
| Bots online | 23 (`bots list`, 2026-09-29: 23 enabled of 35 rostered; `Bot.Enabled = 1`) |
| Bot data | ✅ guide routes **171 364** `bot_guide_step` rows (the count after item 252's import, which dropped 989 human-facing tip rows and cleared 830 sentences; every 5-man boss `kill` row carries its creature entry; the kill-id stopcaps `2026_09_29_80` - 80 rows repointed off a phantom entry - and `2026_09_29_81` - 7 rows repointed off a spawned-but-unscripted same-named decoy onto the scripted entry) + **the rotation ladder is the committed DSL since item 267** (`bot_rotation_strategies`, 56 rows = 3 policy-only + 53 ladders over **629 rules** (item 269 added the derived `taunt` peel to 23 of them and renamed the two shaman imbue gates), compiled from `bot_rotations_dsl/**` by `tools/rotation-dsl/compile_dsl.py`; the retired `bot_rotation` 599 / `bot_rotation_condition` 151 and `bot_strategy` are dropped); the guides were re-imported 2026-09-29 and again 2026-09-30 (item 252) and both 2026-09-30 promotes loaded them, so the run no longer speaks the human-facing tips; `Bot rotation manager loaded 2 strategy(ies), 53 spec ladder(s), 604 step(s), 13 class default(s); 53 DSL ladder(s) of 629 rule(s) and 0 refused; default strategy 'native'` |
| Live conf (`configs/bots.d/bots.conf`, plus `configs/worldserver.conf` for upstream's keys) | ✅ carries the framework's keys: `Bot.Enabled = 1`; `Death.DungeonReviveAtEntrance = 1`; the six `Bot.CorpseRecovery.*` (`Enabled`, `InDungeons`, `ReleaseStallMs 20000`, `GroupRezWaitMs 90000`, `RezReachYards 150.0`, `ReleaseJitterMs 4000` — the reader is `RezReachYards`; the `GroupRezRangeYards` this row used to name was a rename leftover read by nothing and was dropped 2026-09-30); the five `Bot.Dungeon.Wipe*` (`WipeDeaths 3`, `WipeRegroupRadius 10`, `WipeRecoverySeconds 90`, `WipeMaxRecoveries 2`, `WipeReviveOffsetYards 30`); `Bot.Rotation.Strategy = native` (patch 0215's selector) and `Bot.Rotation.AoePreference = 1` (item 267's DSL gate, added by the promote preflight); `Bot.Heal.Enabled` is now actually **read** (patch 0231, item 231) |
| Build loop | ✅ the compile loop is PCH-reproducible and the shared cache sized (decision w4): `-Xclang -fno-pch-timestamp` at both configure sites (`dev-loop.sh`, `docker/Dockerfile.trinitycore`), `CCACHE_MAXSIZE=30G`, a per-builder `JOBS = 28/N` budget (**the width is the user's call, not a fixed rule: 6 wow-slices at once is workable** - user, 2026-09-29, btop shows the box has headroom and some oversubscription is acceptable, so raise it only when btop says otherwise). File-level overlap still constrains which items may run together: items 205/210/206/211 all edit `BotDungeonMgr.cpp`, so they are one slice by construction (or a coordinated pair) whatever the CPU allows. **Measured 2026-09-29** (four fresh worktrees, one reaped-slice run): a fresh worktree's first build reuses the shared cache at **98.83 % then 99.94 %** (13-17 s of compile with the tree already cached; the cold case is unmeasured, and the pre-fix baseline was not re-run); the `-Xclang -fno-pch-timestamp` pair is present in **23/26** `flags.make` files with **0** carrying the bare flag; four independently checked-out worktrees produced **byte-identical PCHs** for all 11 PCH targets (impossible without the flag); each fresh worktree's single remaining miss is `GitRevision.cpp`, whose generated `revision_data.h` bakes the branch name |
| Test account | ✅ `test@test` / `test`, game acct `1#1`, GM level 3 |

Ports (remapped 2026-09-21 to coexist with the AzerothCore stack): **1119** bnetserver auth,
**8181** LoginREST, **8185** worldserver, **8086** worldserver aux/metric, **3307** MySQL (3306 inside
the compose network). AzerothCore keeps 3724/8085/3306/7878/8081/8082.

## Reference (skills — `read skill://<name>`, files in `.omp/skills/*/SKILL.md`)

| read | for |
|---|---|
| `skill://wow-bot-framework` | what the framework is, how a bot logs in (socket-less `WorldSession` + `BotMgr`), first-login gotchas, the mod-playerbots comparison |
| `skill://wow-bot-config` | every `Bot.*` key, default and meaning |
| `skill://wow-bot-commands` | the `.bots` GM commands, RBAC ids, the quest-defect ledger, party/raid invites |
| `skill://wow-bot-goals-questing` | `BotGoal` and the questing strategy (Zygor tables, M1/M2, route/frontier) |
| `skill://wow-packaging` | the `bots` branch + bundle (`work.sh`) workflow, repository layout |
| `skill://wow-self-updating` | the four update streams (`update-trinitycore.sh`, `build-trinitycore.sh`, `update-tdb.sh`, `update-client.sh`) |
| `skill://wow-sql-fixes` | `local_sql_fixes/`: mechanism, current fixes, reusable recipes (passenger mounts, LFG `Result: 6`, the clientless human session, the guide-key faction trap) |
| `skill://wow-history-issues` | the five resolved login/startup issues (CASC on a read-only mount, `wow_loader.dll`, the `SMSG_CONNECT_TO` port trap, …) |
|`skill://wow-client-slice`|the headless client in a slice: create, drive with `./client.sh`, the addressing rule, display modes, the traps|
|`skill://wow-rotation-dsl`|the rotation DSL: `bot_rotations_dsl/` is the source (one file per strategy/spec = one row), the executable grammar, the header directives, the compile→apply loop, the one-shot importers, when a change needs C++|

## Build / run / verify

```bash
cd /home/accoleon/wowmidnight

# --- status / drift -------------------------------------------------------
docker compose ps
local_sql_fixes/cpp/work.sh status                # branch tip / bundle drift / upstream drift
local_sql_fixes/cpp/work.sh check                 # the bundle replays onto origin/master
# the shipped artifact is local_sql_fixes/cpp/bots.bundle (thin, origin/master..bots, ~5.1 MB);
# `work.sh publish` regenerates it from the branch, and `work.sh status` reports the bundle drift
docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version   # which commit is LIVE

# --- build / deploy -------------------------------------------------------
./build-trinitycore.sh              # rebuild the local image (PCH change => effectively full build)
docker compose up -d --force-recreate worldserver bnetserver   # pick up image + Bot.Enabled=1
./dev-loop.sh --status              # builder container + artifact state
./dev-loop.sh                       # 24 s C++ cycle: incremental build, artifact deploy, restart
./dev-loop.sh --watch               # ... and again on every source change
./dev-loop.sh --reset               # drop the builder container + its volumes (docs/build-tooling.md)

# --- logs -----------------------------------------------------------------
docker logs -f wowmidnight-worldserver 2>&1 | grep -i bot     # bounded windows only (see noise-guard)
tail -f logs/worldserver/Server.log | grep -i bot              # info log
tail -f logs/worldserver/DBErrors.log                          # world-data warnings (capped 10 MB; never cat it)
tail -f logs/bnetserver/Bnet.log
tail -f logs/extraction.log                                # the extractor's own log
# worldserver console (needs the pty; a pipe alone is swallowed)
printf 'help\n' | timeout 10 script -qec "docker attach wowmidnight-worldserver" /dev/null

# --- DB -------------------------------------------------------------------
docker exec wowmidnight-db mysql -uroot -ptrinitycore -e "SELECT id, username, bnet_account_id FROM auth.account;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT guid, account, name, race, class, level, online, createMode FROM characters;"
docker exec -it wowmidnight-db mysql -uroot -ptrinitycore auth     # DB shell

# --- bot state ------------------------------------------------------------
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid ORDER BY r.guid;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 0 WHERE guid = 14;"   # park: logged out; = 1 brings it back
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT c.name, r.guide_key, r.step, r.goal FROM characters c JOIN character_bot_route r ON r.guid = c.guid;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1;"   # Chromie Time
printf 'chromietime list\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null

# --- data -----------------------------------------------------------------
python3 tools/rotation-dsl/compile_dsl.py --check   # the DSL tree vs the rendered rows (item 267)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage

# --- quest-defect ledger (work list of quests the server cannot run for a bot) ---
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits FROM bot_problematic_quests
     WHERE fixed = 0 GROUP BY reason;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, reason, race, class, occurrences, last_seen, fixed
     FROM bot_problematic_quests ORDER BY fixed, occurrences DESC, last_seen DESC;"
grep -E "Quest defect|Known quest defect" logs/worldserver/Server.log   # Appender.Server is the debug one
```

A wrong Chromie Time id is rejected at load (`has non existing UiChromieTimeExpansionInfo id in
value1`) — check `logs/worldserver/DBErrors.log` when a world-data row does nothing.

### Slice work: the `wow-slice` agent (one slice per subagent)

A slice (`stacks/<name>`, [`docs/dev-stacks.md`](docs/dev-stacks.md)) is a private worktree +
reflinked DB + portless containers. Hand the whole loop to the `wow-slice` agent instead of driving the
scripts by hand:

```jsonc
{ "context": "<background>",
  "tasks": [ { "agent": "wow-slice", "name": "SliceFoo", "task": "<what to reproduce/prove>" } ] }
```

It owns `stacks/<slice>/tree` (never `trinitycore/`), builds with `./dev-loop.sh --stack` through the
`wow_stack` tool (`new|status|build|logs|console|db|bots|exec|up|down|rm|live|template`), drives the
client with `wow_client`, verifies from live logs/console/client pixels, commits in the worktree and
tears down (branch, logs and client evidence survive). **One slice per item owns its acceptance** (user, 2026-09-30): the live acceptance run ships *inside* the same slice that writes the code - never as a separate verification pass - and a fixture that fails once is recorded as unverified and parked rather than chased. The rule exists because the alternative cost 3-4 slice passes per item, with the fixture (not the code) the usual blocker. Model+effort: `modelRoles.wow-slice` in
`.omp/config.yml` = `deepseek/deepseek-flash:low`. It never runs `./work.sh`, never the live
`docker-compose.yml`, and uses `stack.sh template` only when asked (it stops the live worldserver
~20 s). Definition `.omp/agents/wow-slice.md`, tool `.omp/tools/wow_stack.ts`.

**A slice agent's runtime cap is 50 minutes** (`task.maxRuntimeMs = 3000000`) and it is a hard kill: the
agent stops mid-sentence and its transcript is all that survives — so commit early and often in the slice
worktree, keep the evidence in a file inside the slice (the worldserver log rotates), and when a brief needs
a full dungeon run, timebox it: start the run early, do not re-derive what a previous agent already recorded,
and hand the remaining half over as a named follow-up rather than re-reading the specification. 2026-09-29:
`DungeonEnd` was killed this way after implementing and committing 205/210 but before a run reached a
completion; a continuation slice resumed it on the *running* stack (`wow_stack op=status`, never `op=new`)
with its findings carried in the brief instead of re-read from the roadmap.

**Slice work is a handoff, not an inline job.** Every task that belongs in a slice goes to the
`wow-slice` agent (`task` with `agent: "wow-slice"`), which owns `stacks/<slice>/`: the stack, the
worktree, the build, the run, the commit and the teardown. The main session may *inspect* a slice
(`./stack.sh logs`, `wow_stack op=logs|console|db`, the archived artifacts) but must not stand one up,
build it or tear it down itself. Why this needs saying: `wow_stack`/`wow_client`/`wow_db2` are custom
tools with `loadMode: "discoverable"` (the default), and `tools.xdev: true` mounts those as `xd://`
devices for **every** session — so the main session can reach them through `read`/`write xd://…` even
though only the `wow-slice` agent's tool list carries their schemas (2026-09-29: the main session drove
`wow_stack` for read-only log/console inspection, which is the allowed half). The mount is for
inspection; the mutating ops (`new|build|up|down|rm|template`) are the agent's.

**Reap the slice when the task is over — and `./stack.sh list` for anyone else's leftovers.** The
workflow above tears a slice down at the end of a task (`./stack.sh rm <name>`: containers, datadir
and worktree go, the branch and the archived logs stay), but a session that is interrupted, or that
keeps a stack for a later follow-up, leaves it *running* with nothing owning it — 2026-09-29 found
four of them up for 3-16 h (`crashloop`, `dungeonend`, `dungeonguide`, `wlprobe`) and `stacks/` at
303 GB. `stack.sh list` is the whole inventory (a slice dir without `.env` is not a stack), `rm`
reaps one and `rm --all` every registered one, and the live stack, `wowmidnight-builder` and any
slice in flight are the only things that should show up in `docker ps` besides BuildKit. `rm` also
**reaps the slice's stray processes** — reader-shaped commands (`tail`/`grep`/`watch`/`docker logs`/…)
whose working directory is inside the slice, which otherwise survive the teardown holding a handle on a
live log (2026-09-29: two from `slice-dungeonend`, PPID 1, cwd a deleted directory, still up hours
later). It leaves anything that is not a reader alone, so a shell parked in the directory is safe.

**Integrate and promote with the tools.** `wow-integration` (`.omp/tools/wow-integration.ts`) wraps
`work.sh integrate`; `wow-promotion` (`.omp/tools/wow-promotion.ts`) wraps `work.sh promote`. Both
report by default (`report`, and `check` for a verdict), touch nothing without the explicit op, and
refuse *before* doing anything when a check fails, naming the file/row/key and the fix. What they
encode, and the failure each check prevents:

- `wow-integration report` classifies every `slice/*` branch — ready (commits ahead of `bots`, no
  worktree, no running stack), in flight (a worktree under `stacks/<slice>/tree` and/or a running
  stack), or already in `bots` (`git cherry -v bots <branch>`) — prints the exact commits an
  `integrate` would replay (never "every `slice/*`", which is `work.sh`'s own trap of a default), the
  outer repo's `git status --porcelain` and the framework state (`bots` vs `origin/master`, the
  branch tip and the bundle sha, whether the bundle is in sync with the branch, and the `work.sh check`
  line that answers whether the bundle replays onto `origin/master`). `integrate` replays the ready
  branches (or the named ones), then verifies **the new commits git itself reports**
  (`git log --oneline <tip-before>..<tip-after>`; there is no patch index to reconcile against any
  more) and that the bundle `publish` re-exports at the end still replays onto `origin/master`
  (`work.sh check`, run inside `publish`); a conflict mid-replay is reported with `work.sh`'s own
  `cherry-pick --continue` instructions verbatim, while a dirty slice worktree, a running stack or a
  live-surface stray write stop it first.
- `wow-promotion report` prints the drift triple (branch tip / the image's `worldserver --version`
  banner / the live stack's), the bundle sha + in-sync state + `check` verdict, the live ports, the bot
  count and `RestartCount`, the running slice stacks, the outer-repo strays (classified), the `sql/` mount, and
  two scans: (1) every config key the code reads that `configs/worldserver.conf` does not set. The
  vocabulary is the branch's *own* `worldserver.conf.dist` - a dotted literal is a config key when the
  dist documents it, or when it is in our `Bot.*` namespace - which is what keeps logger names, DB2
  filenames and DLLs out without a caller allow-list. `Death.DungeonReviveAtEntrance` (patch 0214) is
  the case that matters: a core `Death.*` key a `Bot.*`-scoped sweep could not see. The branch's own diff
  against `origin/master` is scanned as *provenance* (which of our keys came from the framework), and a
  key that diff touches but the dist does not document is warned about, never refused. Defaults resolve
  against that same dist, and a key whose default is a C++ symbol is reported as unresolved rather than
  as a value to paste. **Known blind spot, measured 2026-09-30:** the two passes both pattern-match a
  *call* carrying a quoted literal, so a key read from a **config table** (`.Name = "…"sv` in an array
  like `World.cpp:620-621`'s) is invisible to both - `ExtendedAccountNameLengthLimit` is the example (it
  is upstream's, documented at `worldserver.conf.dist:634-638`, and its per-read WARN shows up in a boot
  the scan calls `missing: none`). It is set explicitly in `configs/worldserver.conf` now; widening the
  scan to the table style is the durable fix, and until then a boot WARN is the only oracle for that
  class. Report-only, never edited silently; (2) per database, the tree's + `sql/custom`
  migration file names against the newest applied `updates` row (an id that is *not newer* is skipped
  silently and can crash-loop the
  worldserver on an unknown column). `promote` refuses on any of those, then runs `work.sh promote`
  and verifies image == live banner, bots online, `RestartCount` unchanged and the ports, before/after
  on one screen.
- **Stray writes are classified, because only one class can reach the live stack.** Both tools refuse
  on a *live-surface* stray — `configs/*.conf` (bind-mounted into the live worldserver),
  `docker-compose.yml`, or an uncommitted change in the `trinitycore/` tree — and only *warn* about
  everything else (a new tool file, a doc edit, an untracked scratch file, the `bots.bundle` `publish`
  just rewrote), listing the paths. A working session always has the second kind, and a refusal on a
  routinely-true condition is a refusal that gets worked around; the warning is what keeps those files
  visible before a `git add -A` records commit.

**Prune the record with the tool, not by hand.** `wow-prune-slices`
(`.omp/tools/wow-prune-slices.ts`) classifies every `slice/*` branch and reports the stacks that are
down. A branch is prunable when every commit `git cherry -v bots slice/<name>` marks `+` (not yet in
`bots` by patch-id) has its **subject in `bots`'s own log** — the integration replays commits, so a
slice's sha never becomes an ancestor and patch-id equality is not the signal; branches checked out
in a worktree, or owned by a running stack, are never touched, and `bots`/`master` are out of scope.
`op=report` (the default) classifies, `op=prune` deletes: on 2026-09-29 that was 89 of 90 branches
(84 patch-id-identical, 6 with their subject present) once the stacks were reaped. The archived
`stacks/*-logs-*` directories are the durable record — keep them.

**A stray write outside a slice is a bug, and a blind `git add -A` will commit it.** A slice agent owns
`stacks/<slice>/` — the live `configs/`, the live `trinitycore/` tree and every tracked file in this repo
are out of its reach. When a slice task needs a new `Bot.*` key it goes in the slice's own
`configs/worldserver.conf` **and** in `worldserver.conf.dist` inside the slice's tree, never in the live
pair; a key the code reads must be in the slice's conf in the same commit, or the worldserver floods
`Missing name …`. The main agent therefore reads `git status --short` (untracked files included) before
every record commit while subagents run, and commits by explicit path when in doubt. 2026-09-29: a slice
agent wrote its new `Bot.Dungeon.Wipe*` keys into the live `configs/worldserver.conf` and a `git add -A`
records commit swept them in; they were reverted. `wow-integration` and `wow-promotion` encode exactly
this rule: a **live-surface** stray (`configs/*.conf`, `docker-compose.yml`, a dirty `trinitycore/`)
refuses, and every other stray is printed with its path and warned about.

**An explicit path is not enough when a subagent is editing that file.** 2026-09-29: the
stray-classification bullets landed in *this* file between the `git add AGENTS.md` and the commit, so a
rename commit carried them under a message that did not mention them — the right content, the wrong
record. Read the *staged diff* (`git diff --cached --stat`, or the file itself) before committing a file
a live subagent may hold, and when it is mid-write, wait for its report instead of staging around it.

**A fresh slice's cloned `characters` DB has an empty `bot_dungeon_guide`** (the template is stale
there), so a slice that must run the *compiled* dungeon guides has to import them first — **as of
2026-09-29 `stack.sh new` does this itself** (roadmap item 238): it dumps `bot_dungeon_guide`,
`bot_guide_map`, `bot_guide_next` and `bot_guide_step` from the live `wowmidnight-db` into the slice,
and restarts the
slice's worldserver once so `BotGuideMgr` reads them. **It runs *after* the slice's
first boot, and that ordering is the whole trick:** the four guide tables do not exist in the DB
template at all (`stacks/db-template/mysql/characters/` carries none of them) — the worldserver's own
DBUpdater creates them — so an import placed before the boot fails with `ERROR 1146 Table
'characters.bot_dungeon_guide' doesn't exist` and leaves a slice that silently uses the proximity pack
finder (measured 2026-09-29: slice `entrance242` got exactly that failure, and the hand run only worked
after the boot). A failure now prints a `WARNING:` line naming the repair instead of scrolling past.
Confirm on the slice's first boot with `Bot guide manager loaded … 198 dungeon guide(s)` and
`Bot rotation manager loaded 2 strategy(ies), 53 spec ladder(s), 605 step(s), 13 class default(s); 53 DSL ladder(s) of 606 rule(s) and 0 refused; default strategy 'native'`; if
either is short, the recipe below still repairs it by hand:
`docker exec wowmidnight-db mysqldump -uroot -ptrinitycore --no-create-info --insert-ignore
--single-transaction characters bot_dungeon_guide bot_guide_map bot_guide_next bot_guide_step |
docker exec -i <slice-db> mysql -uroot -ptrinitycore characters` — then restart the worldserver so
`BotGuideMgr::Load` reads them (`Bot guide manager loaded … 198 dungeon guide(s) keyed by instance map`). The
guides are what the *live* DB — not the framework branch — carries: a fresh slice
booted `549 step(s)` and `0 dungeon guide(s)` until `tools/guide-compiler/import-routes.sh` (172 510 `bot_guide_step` rows, 289 `bot_dungeon_guide` rows over 198 maps)
were run against the *slice's* DB (2026-09-29). Without it
the run silently uses the proximity pack finder and is not the live stack's behaviour.

## Traps

- **The rotation ladder has no row importer any more (item 267, 2026-09-30).** `bot_rotation`/`bot_rotation_condition` are dropped; the ladders live in `characters.bot_rotation_strategies`, generated from the committed `bot_rotations_dsl/**` tree by `tools/rotation-dsl/compile_dsl.py` and reaching a slice through the *live* tree's mounted migrations (`2026_09_30_22` + `_23`, which the slice's boot applies because the repo tree is at the tip). The old importer (`tools/rotation-compiler/import-rotations.sh`) is **deleted** and `stack.sh`'s slice-data import now imports the guide tables only, so a session that still reaches for the importer will not find it — **tuning a rotation is a `bot_rotations_dsl/` edit + a DSL compile** (`skill://wow-rotation-dsl`).
- **A self-queued bot run only forms if the pool's Chromie Time era covers the dungeon's.** The finder's own lock
  map applies to the self-queue candidate filter (item 198), so a pool in era `df` asking for a Classic dungeon
  (The Stockade, LFG id 12) answers `Only 0/5 bots could be seated for the dungeon 12 queue: … 5 outside its era`.
  `.bots chromietime <bot> classic` is **refused** — no Chromie record's own era is classic; `cata` (record 5,
  mask `0x9`) is the timeline that covers it (2026-09-29).
- **After editing a workflow tool, load it.** An unparseable `.omp/tools/*.ts` file does not error at the call
  site — it simply **disappears from the `xd://` device list** while its siblings stay, and every `integrate`/
  `check` invocation then fails with something that reads like a mistake in the caller. 2026-09-29: a backtick
  left unescaped inside a template literal in `wow-integration.ts`'s refusal message made that tool vanish this
  way; the fix is one character, the diagnosis was an hour. **And the device is a snapshot from session start:**
  `xd://<tool>` keeps the module it loaded when the session began, so an edit made *during* a session is
  invisible to its own device (a `check` run through it silently exercises the old code), while a direct
  `import` of a tool only works while the kernel still has the harness package — after a kernel loss it fails
  with `Cannot find package '@oh-my-pi/pi-coding-agent'`. So verify a tool edit in the session that made it, and
  when that is no longer possible say plainly that the change is unverified rather than pointing at a stale run.
- **A host upgrade can SIGKILL dockerd and neither `restart: unless-stopped` nor compose brings the
  worldserver back.** 2026-09-29 17:39-17:43: `pacman -Syu` (glibc, firefox, …) started a system upgrade
  and logind a suspend; systemd ran `Stopping Docker Application Container Engine...`, its stop-sigterm
  **timed out after 10 s**, dockerd was `SIGKILL`ed (`Failed with result 'timeout'`) and every container
  died with it — `wowmidnight-worldserver` exited **128** with `Halting process...` (its own SIGTERM
  handler), `wowmidnight-builder` exited **255**. On the way back up (17:40:49) the daemon restarted the
  containers whose exit it had *not* recorded as a stop, so `wowmidnight-bnetserver` came up **5×**
  against a MySQL that was still initialising (`Can't connect to MySQL server on 'db:3306' (111)`) and
  the worldserver was **not** restarted at all. Diagnosis: `journalctl --since … | grep -E 'Stopping
  Docker|stop-sigterm|SIGKILL'`, `docker inspect wowmidnight-worldserver -f '{{.State.ExitCode}}
  {{.RestartCount}}'`, and the live log's last line (`Halting process...` = the daemon's stop, *not* a
  crash). Recovery, in this order: **`docker compose up -d worldserver`** (it boots, and the updater
  applies whatever migrations the tree gained) and then, because bnetserver can hold a dead auth pool
  (`[2013] Lost connection to MySQL server`, no `DatabasePool 'auth' opened` line after it),
  **`docker compose restart bnetserver`** — a good boot prints `DatabasePool 'auth' opened successfully`
  and `Added realm "Trinity" at … (port 8185)`. Both trinitycore services now carry
  **`restart: always`** so a daemon kill revives them by itself; the failure is *not* a code fault and
  `RestartCount` stays 0 through it. Note what the `depends_on: db: condition: service_healthy` gate
  does and does not do: it orders a `docker compose up` (both trinitycore services already have it),
  but it is **not** a restart-time guarantee — a daemon restart re-starts containers by policy, in any
  order, which is why bnetserver can still reach MySQL before it is ready (the recovery above is the
  answer, not the gate).
- **A compose re-stand can race its own container removal.** `up -d --force-recreate` can fail with
  `container name … is already in use` while the old container is still being removed — and the name-holder is
  the live container itself, not a slice (check `com.docker.compose.project`/`working_dir` before removing
  anything). The promote's own verification can read `bots online: 0` from that window; re-check the banner,
  the bot count and `StartedAt` after a minute before concluding an outage.
- **A slice must commit before it reaps.** `stack.sh rm` removes the containers, the datadir *and the worktree* and keeps only the branch and the archived logs - so a slice that **never committed** leaves no branch at all, and the only surviving copy of its work is inside `stacks/<slice>-logs-*/` (2026-09-29: the eight dungeons' 51-row entrance migration was reaped uncommitted at 16:47 and had to be recovered verbatim from `…-logs-20260929-164716/worldserver/apply-entrances.sql`, md5 `0e5816481893017594095dfe5a4a30f7`, into `local_sql_fixes/world/2026_09_29_98_…`). Commit in the slice *before* the reap; when recovering, verify the copy by md5, row count and the applied-id rule before shipping it.
- **`Not found` on `agent://<id>` does not mean dead — check `history://<id>` for growth before re-spawning a resume agent.** Found the hard way twice on 2026-09-29: a host restart dropped two agents' *registry* entries while their processes kept working, so `DungeonEnd` and `EntranceRows` were re-spawned as "...Resume" agents onto slices their originals still owned — two writers per worktree, two clients driven on one slice, and a rebuild by one that killed the other's in-flight run. `history://<id>` still grows for a live agent, its tool calls are visible there, and its `git log`/file mtimes show up in the slice; the deliverable is also recoverable from the files even when the result message can never be delivered (an unregistered agent's report never arrives - read its transcript instead). The enforceable split when it happens: the *reachable* agent stands down to read-only, because the unreachable one cannot be told anything.
- **A slice cannot apply its own tree's SQL, so a slice never exercises the updater.** `sqlOnly=true` fails with `mounted volume is marked read-only`, and a slice's updater reads the *live* tree's `sql/` plus `local_sql_fixes/{world,characters}` - so a migration authored in `stacks/<slice>/tree/sql/updates/world/master/` has to be hand-applied inside the slice to be observed, and the auto-updater path is only exercised at integration/promote. "The rows are live in the slice" therefore does not mean "the migration path is verified"; both entrance/auth and 205/210 hit this on 2026-09-29, and each report should say which path produced its numbers.
- **`logs/worldserver/DBErrors.log` accumulates across boots**, so a count taken from it is cumulative unless the parse is cut at the last startup banner. For a *current* verdict, either parse only the newest boot's block or query the DB directly - and when the question is "which dungeons are still locked out", the loader's own line in the *newest* boot is the authority, not the file's total.

- **A `characters` row is a snapshot, not live state.** TrinityCore writes it at specific points: the
  periodic save (`Player::Update` → `SaveToDB()`, `Player.cpp:1035`; interval `PlayerSaveInterval`,
  `worldserver.conf.dist:393`, 90000 ms, the first randomised to `[45 s, 135 s]`, `Player.cpp:18558`),
  logout (`WorldSession::LogoutPlayer(save)` →
  `SaveToDB()`, `WorldSession.cpp:660`), and `.saveall` (`cs_misc.cpp:865`, `Console::Yes`) →
  `ObjectAccessor::SaveAllPlayers()`. **Teleport is not immediate**: `Player::TeleportTo` only stores
  `m_teleport_dest` for the *next* save (`Player.cpp:1321/1453`), so a DB read after a teleport shows
  the old position. Quest/objective/item progress is queued into the character transaction (the
  ledger's own `INSERT … ON DUPLICATE KEY UPDATE` is immediate). Prefer live evidence — the bot
  logger lines (`travelling by hearthstone`, `used quest item`, `credited gameobject objective`,
  `DiagStep` distances). For persistent state, flush first (`.bots save [<botname>]` also *reads* the
  live coordinates; otherwise `printf 'saveall\n' | timeout 5 script -qec "docker attach
  wowmidnight-worldserver" /dev/null`) and read the row after that.
- **`sql/updates` migration ids must be free *and* newer than the newest applied row** in that
  database (`SELECT name FROM updates ORDER BY name DESC LIMIT 1`). A non-newer id is **skipped
  silently**; if the new binary prepares a statement using its column, the worldserver
  **crash-loops** with `Could not prepare statements of the Character database` / `Unknown column …
  in 'field list'`. Found 2026-09-27: item 122's proof migration first used `2026_09_27_01`, already
  held by `2026_09_27_01_characters_no_starter_triage.sql`. Both the live stack and a slice must mount
  the branch tree's `sql/` (the live stack: `./trinitycore/sql:/home/circleci/project/sql:ro`), or the
  updater reads the image's stale copy and skips branch migrations. **A migration name must live in exactly ONE
  mounted stream** - the tree's `sql/updates/<db>/master/` or the custom `local_sql_fixes/<db>/`, never both:
  the updater scans both, orders them by filename and **aborts the whole update on a duplicate**, which exits
  the worldserver before it can log a line (`Could not update the World database`, then a crash-loop - 2026-09-29:
  patch 0219's entrance migration written into both streams cost `RestartCount 13`). `wow-promotion` now
  cross-checks the two streams per database and refuses; write a slice's SQL in its own tree only. **An *edit* to
  an already-applied migration DOES re-run, and it is not a comment** (measured 2026-09-30, correcting this
  bullet's earlier claim): the updater compares the recorded hash and re-applies a file whose **content
  changed**, so adding a note to `local_sql_fixes/characters/2026_09_25_00…`/`_89`/`_90` re-ran all three at the
  next boot (`updates.timestamp` moved to that boot) and their `CREATE TABLE IF NOT EXISTS` + INSERTs brought
  `bot_rotation` (24 rows) and `bot_rotation_condition` (29 rows) back after `2026_09_30_23`'s tail had dropped
  them - the 575 *imported* rows stayed gone, which is how the revival shows. Consequences: a drop is only
  durable while nobody edits the older file that creates the table (the retirement of that pair therefore
  needed a second, new-named migration, `2026_09_30_25`), and annotating an applied migration is a **live
  edit** - put the note in the newer file, in `AGENTS.md`, or nowhere.

  **Consequence, and the rule it forces (2026-09-30).** The three annotations this session put in
  `local_sql_fixes/characters/2026_09_25_00…`/`_89`/`_90` are now the bytes the DB has recorded, so they
  will not run again - and they were **left in place deliberately**: reverting them would re-apply them,
  `CREATE TABLE IF NOT EXISTS bot_rotation`/`bot_rotation_condition` would silently resurrect both tables,
  and no recorded migration would drop them again (a drop only helps against a re-apply that comes *after*
  it; `_24`/`_25` are recorded with unchanged content and will not re-run). So: **any future edit to an
  applied migration has to ship with a NEW drop id in the same landing** - by construction, not as a
  preference. One sentence in `2026_09_29_90`'s header is consequently stale (`bot_rotation` and
  `bot_rotation_condition` were dropped by `2026_09_30_25`, not `_24`); the truth is here and in `_25`'s own
  header, and it is not worth a third migration plus a promote to correct a comment in a file nobody should
  trust for this question.

  **Where a retirement goes, now that both homes were tried.** Feature SQL the *code* depends on belongs in
  the tree's `sql/updates/` - it travels with the branch (and so with the published bundle), so a fresh
  checkout builds and runs it. Retiring a table that **only local SQL ever defined** (`bot_strategy`, `bot_rotation`,
  `bot_rotation_condition`: created by `local_sql_fixes/characters/2026_09_25_00…` + `_89`/`_90`, nothing in
  `trinitycore/sql` knows them) may live in either stream - filenames sort globally across both, and the
  updater scans both - and the tie-breaker is cost: the local stream (`sql/custom/characters`, mounted) applies
  at an ordinary boot with **no rebuild**, while a tree migration costs a branch commit (a republish)
  plus a rebuild+promote.
  This session put its two drops in the tree (`2026_09_30_24`/`_25`) *before* weighing that, and left them
  there: the rebuild was already paid, and re-homing them would have meant two more tree commits and
  another promote for a `DROP TABLE`. For the next such table, prefer the local stream.
  2026-09-29: item 221's strategy schema sat inside `2026_09_25_00_characters_bot_rotation.sql` (which
  declares itself safe to re-apply, and is) until the promotion preflight read it, and the worldserver would
  have crash-looped on `Unknown column 'strategy'`; it now lives in `2026_09_29_89_…`, which sorts after the
  applied stream and before the data file that needs it. The same night two slices wrote *new* files with ids
  older than the applied stream - `local_sql_fixes/{world,characters}/` is live surface for that
  reason (the two directories compose mounts as `sql/custom/<db>`; `auth`/`hotfixes` reach the updater only
  through the tree's `sql/updates/`), both workflow tools now refuse on an uncommitted change there, and a
  slice's SQL belongs in its own tree's `sql/updates/<db>/master/` so it travels with the branch.
  - **A migration's *file name* must be unique across both mounted directories** - the updater throws, regardless of DB state, and the worldserver crash-loops. `UpdateFetcher::FillFileListRecursively` (`UpdateFetcher.cpp:83`) answers a name seen twice with `Duplicate filename "…" occurred. Because updates are ordered by their filenames, every name needs to be unique!` + `Could not update the World database`, and the container restarts forever. Both `./trinitycore/sql` (bind-mounted at `/home/circleci/project/sql`) and `local_sql_fixes/` (`sql/custom/<db>`) feed the same scan, so **one migration must exist in exactly one of them**. 2026-09-29: the eight Khaz Algar entrances were committed by one writer as `trinitycore/sql/updates/world/master/2026_09_29_98_world_khaz_algar_lfg_entrances.sql` while another recovered the same bytes (md5 `0e5816481893017594095dfe5a4a30f7`) to `local_sql_fixes/world/2026_09_29_98_world_khaz_algar_lfg_entrances.sql`; the pair took the *live* stack down to a crash loop (13 restarts in the exercising slice). The tree copy is the one that applies and travels with the branch - `local_sql_fixes/{world,characters}/` is only for a fix no branch carries. A slice cannot see this either, because it cannot write the live tree's `sql/` - so check the name exists in neither directory before adding a file.
- **`tools/` and `dev-tools/` are not slice-owned, so a tooling change is never a slice job.** A slice owns `stacks/<slice>/`, and that tree is a worktree of the **`trinitycore/`** repo - which does not contain this repo's `tools/`. A slice writing `tools/rotation-compiler/*.py`, `dev-tools/**` or `.omp/**` is a live-surface write of the same class as writing the live `configs/`: one shared file in the root working copy, so two concurrent slices clobber each other's hunks and the emitted data ends up reflecting a compiler nobody verified. 2026-09-29: a slice brief (mine) told an agent to add rotation-ladder rows and it edited `tools/rotation-compiler/{compile_rotations,compile_classcodex}.py` in the root to do it, while another live agent held a hunk in the same file. The rule: a slice **reads** `tools/` (and may run the compilers), and a task that genuinely needs a change there is either done by the main session or handed back as a unified diff - and the owner of a dirty shared file is named before any record commit.
- **A slice branched before a rename re-adds the old file name at integration.** An integration replays branches in **creation order** (`--sort=creatordate`, which is `work.sh integrate`'s own default - oldest branch first, not name order), so if `slice-a` renames a migration and `slice-b` was created before that rename, replaying `a` then `b` puts the *old* name back in `bots`. That matters most when the old name has a three-digit suffix: it is not only refused by `dev-loop.sh`'s preflight, it sorts *below* the applied stream, so the updater skips it **silently** and the worldserver crash-loops on whatever column the skipped file would have added. 2026-09-29: `slice-icicles` renamed `2026_09_29_110_world_frost_spell_script_bindings.sql` to `2026_09_30_00_…`, and `slice-icicles-ladder` - branched earlier - still carried the `_110_` name and would have re-added it. Fix it at the source (drop the stale file on the older branch, or make the older branch the base the renamer is rebased onto); the promote's id scan catches it, but only once it is in `bots`.
- **A slice worktree is a worktree of the `trinitycore` repo, so every git query about a slice branch runs with `-C stacks/<slice>/tree`.** `git cherry -v bots slice/<name>`, `git log --oneline bots..HEAD` and `git status --porcelain` all fail from the repo root (`fatal: unknown commit slice/<name>` - the branch lives in the tree's repo, not this one); the correct form is `git -C stacks/<slice>/tree cherry -v bots slice/<name>`. A `+` line means a commit *not* in `bots` by patch-id (unintegrated); `-` means integrated. The workflow tools already do it this way - this is the manual form, and getting it wrong reads as "nothing to integrate" or as a fatal error that looks like a typo.
- **Two packaging consequences a future session must know (2026-09-30).** (a) `patch NNNN` is now a
  **frozen historical vocabulary**: the 312-patch series is retired, and every such number in this repo
  (and in the framework's own in-tree comments) resolves through `local_sql_fixes/cpp/patch-map.tsv`
  (columns `number`/`old_file`/`subject`/`old_sha`/`new_sha`/`note`; **0069, 0100, 0191, 0198 are
  tombstoned** `refactored away` — their commits were dropped in the net-zero trim 312 → 308, which also
  removed the 79 320 add-then-remove lines from the history). Do not renumber, rewrite or extend it:
  **new work is cited by commit subject or sha**, never a new patch number. Exactly **four** live
  references to the retired path remain in the branch tree, all in the headers of **already-applied**
  migrations (`trinitycore/sql/updates/characters/master/2026_09_24_00_characters.sql:9`,
  `2026_09_25_01_characters.sql:18`, `…_02:22`, `…_03:78`, each saying its file is "carried by the local
  C++ patch series (`local_sql_fixes/cpp/patches/`)"); they are left stale **on purpose**, because the
  updater compares an applied migration's recorded **content hash** and re-applies a file whose bytes
  changed — annotating one re-runs its `CREATE TABLE IF NOT EXISTS` + INSERTs, exactly how
  `bot_rotation` (24 rows) and `bot_rotation_condition` (29 rows) came back after `2026_09_30_23`'s tail
  had dropped them (see the migration-id trap above). **A stale comment in an applied migration is a
  live edit**; the truth for it belongs here. (b) `slice/swapgate232` and
  `slice/taunt269` were branched from the pre-trim history; they were archived and their refs deleted,
  because `wow-integration` would otherwise have offered to replay the whole pre-trim framework onto
  `bots`. Both the archive and a **`bots-backup`** branch holding the 312-commit pre-trim history were
  then dropped (user, 2026-09-30): the recovery path is *this repo's own history*, where the retired
  series is the parent commit of the packaging landing
  (`git show <packaging-commit>^:local_sql_fixes/cpp/patches/0255-…patch`), and
  `local_sql_fixes/cpp/patch-map.tsv`'s `old_sha` column still names every retired commit — so the
  bundles are a convenience, not the record.
- **A slice cannot write the updater's `sql/` path - point the slice's own `SourceDirectory` at a mirror.** `docker cp` into `./trinitycore/sql` fails (`mounted volume is marked read-only`) and a slice cannot write `local_sql_fixes/`, so a slice that must exercise the *real* `UpdateFetcher` (an applied migration, an `updates` row, the loader's own reading of it) sets the slice conf's own `SourceDirectory` to a mirror it builds in its writable `/logs`: `sql/updates/<db>/master` as a real directory of **symlinks** to the live tree's files (the fetcher follows directory symlinks; file symlinks into a read-only mount are fine). Verified 2026-09-29 in `slice-entrance-data`, where both cycles ran the real updater that way and recorded `updates` rows - a slice cannot otherwise prove a migration applies, only that it parses.
- **The framework's config keys live in `configs/bots.d/bots.conf`, and three traps guard that move
  (2026-09-30, roadmap item 303).** The keys left `worldserver.conf.dist` for a file of our own that
  `ConfigMgr` loads through its config-*directory* pass, so `docker-compose.yml` runs the worldserver
  with `--config-dir /configs/bots.d`. Each of these was paid for once:
  * **`--config-dir`, never `-cd`.** `boost::program_options` parses sticky short options, so
    `-cd /configs` becomes `-c d`; `--config` then appears twice ("option '--config' cannot be
    specified more than once") and the config file falls back to its compile-time default
    (`${CONF_DIR}/worldserver.conf`, which is not in the runtime image) - exit 1, `RestartCount 13`.
  * **The scan is recursive over the whole directory**, so the flag must name a directory that holds
    *only* our file: pointed at `/configs` it merged `bnetserver.conf` **over** the worldserver's own
    settings (`LogsDir = ""`, `Updates.EnableDatabases = 0`, `Appender.Bnet=…,/logs/Bnet.log`) and
    re-loaded `worldserver.conf` itself, in an unspecified order.
  * **A config file needs one INI section.** `LoadInitial` keeps `fullTree.begin()->second`
    (`src/common/Configuration/Config.cpp:150`) and `LoadAdditionalFile` copies that node's children, so
    a file whose first child is a *key* (no `[worldserver]` header) contributes **nothing** while still
    printing `Loaded additional config file …` - which is exactly how the first version failed, with a
    `Missing name Bot.Enabled` flood and `Bot.Enabled` silently at its C++ default of 0 (no pool).
  Consequences to keep: `stack.sh new` copies `configs/.` wholesale (so a slice gets `bots.d/`) and
  tunes the pool size in `bots.conf`; `wow-promotion`'s vocabulary and set-keys scan read both
  `worldserver.conf` and `bots.d/bots.conf` (point it at the wrong path and every framework key reads as
  unset - it refused a promote with `missing: 120` when this note's path was still `configs/bots.conf`).
- **The framework's RBAC ids live in `src/server/game/Bots/BotRbac.h`, and "has the client got the
  permission?" is a *link* question (2026-09-30, item 303).** The 18 command ids (1000-1017) used to be
  enumerators at the tail of upstream's `rbac::RBACPermissions` - the append point any fork edits, and the
  one genuine merge collision the fork-conflict measurement found. They are now `constexpr` **values of
  that enum's own type** in the framework's header (`static_cast<RBACPermissions>(1000)`), which keeps
  every call site compiled unchanged (`ChatCommand.h` builds with `rbac::RBACPermissions`, not `uint32`)
  and makes `RBAC.h` **byte-identical to upstream** (`git diff origin/master -- …/RBAC.h` empty). Two
  facts that make the permission question answerable:
  * the grant is usually **linked**, not per-id: sec level 3's `rbac_default_permissions` row is
    `192 = Role: Sec Level Administrator` and `rbac_linked_permissions` links 192 → 1000-1017, so a GM-3
    client already holds all 18. A query for `permissionId BETWEEN 1000 AND 1017` in
    `rbac_default_permissions` returns **nothing** and reads as "denied" when it is not - expand the
    link table instead;
  * an **account-level** row in `rbac_account_permissions` overrides the link either way
    (`granted = 1` grants, `granted = 0` denies): `RBACData::CalculateNewPermissions` expands granted,
    expands denied, subtracts. That is the lever a slice uses to arm and disarm a client check.
  Verified from a client session (the console bypasses RBAC, so only a client answers it): with
  `(1,1004,granted=1)` `.bots list` answered with the bot table, with `(1,1017,granted=0)` `.bots strategy`
  vanished from the client's visible subcommand list, and flipping 1004 to `granted=0` removed `.bots
  list` again - the same-id flip that proves the account row is what the client's check reads. Open
  follow-up (ROADMAP item 313): that session's *effective* set was 10 of the 18 the role links, and it
  shifted between sessions (`bots list` present without `bots invite`, then the reverse).
- **The evidence archive survives `stack.sh rm --all` by a predicate, not by its name** (2026-09-30).
  `stacks/evidence-archive-20260930/` is skipped by both `orphan_stack_dirs` and the `rm --all` walk
  because it has **no top-level `.env`, `configs/` or `mysql/`** — those two predicates are the whole
  test, and the explicit skip patterns (`db-template`, `client-template`, `*-logs-[0-9]*`) do not match
  it. That matters because it is the **sole copy** of the 23 raw windows item 302 moved out of the tree
  (the 6 duplicates live in real slice archives). So keep the shape: an archive that grows a top-level
  `configs/` or a `.env` becomes reapable, and a rename to match `*-logs-[0-9]*` would make it explicit
  (it costs a tree commit + promote, so the predicate is the thing to preserve).
- **`docker compose up -d --force-recreate worldserver` restores the image's binaries**, silently
  reverting a dev-loop-deployed build. The image is built from `local_sql_fixes/cpp/bots.bundle` (the
  Dockerfile fetches and checks out the bundle's `bots` branch), so what recreate restores is the
  **published** branch as of the last `./build-trinitycore.sh` — never a worktree's uncommitted or
  unpublished commits, because `publish` is what puts them in the bundle. Order that works: recreate
  (if a mount/config changed) **then** `./dev-loop.sh --force`, and confirm with the `--version` banner
  afterwards: an image build now reports the **branch** tip with no `+` (`TrinityCore rev. 5fe36f9f6ae8
  … (bots branch)`), and the `…+` suffix is what marks a dev-loop binary as live (`./stack.sh live` and
  `./work.sh promote --check` print the drift).
- **PCH blast radius:** `WorldSession.h` is in `gamePCH.h`, so touching it forces a near-full rebuild
  of `game` + scripts. Expected here, but makes core-header tweaks expensive.
- **Client-slice input is compositor-scoped; a uinput device is never the answer.** The `sway` mode
  injects keys with **`keyinject`** (built into `trinitycore/wowclient:local`: `zwp_virtual_keyboard_v1`
  with a real `evdev`/`pc105` keymap, sending **true evdev keycodes** — the number wine's `key2scan()`
  wants) and the pointer with `wlrctl`. It must not use `/dev/uinput`: uinput is **kernel-global** (Linux
  has no input namespace), so the `dotoold` device was also read by the host's KWin and its keystrokes
  followed the host's focus into the user's own terminal (2026-09-29). The image no longer builds
  `dotool`, the sway compose override passes no `/dev/uinput` and no `c 10:223` rule, and `keyinject`
  creates no device at all; `/dev/input` is **kept on purpose** (the seat's devices are the host's and
  that is what makes winewayland bind the seat's input). `wtype` is not a substitute — its synthetic
  keymap renumbers keys positionally, so `wtype -k Up` reaches wine as scancode 0x01 (Escape). Mechanism,
  option tree and validation recipes: `docs/client-input-isolation.md`.
- **Packet noise is suppressed, not absent:** bot sessions never receive packets, so code depending on
  a client ack (the `SMSG_CONNECT_TO`/`CMSG_RESUME_COMMS` handshake) is bypassed — the login path is
  the post-handshake `HandlePlayerLogin`.
- **Extraction mask:** use `mapextractor … -e 15` (dbc + maps + cameras + gt). `-e 13` extracts
  **cameras and gt only** and leaves `data/dbc` empty — after any manual extraction check
  `find data/dbc -type f | wc -l` (expect 1125) before restarting the server.
- **An mmap/vmap tile's name is the *server's* index, not `32 - x/533`.** Compute it the way the code does
  before concluding anything about missing tiles or extraction coverage: `coord = trunc((v - SIZE_OF_GRIDS/2)
  / SIZE_OF_GRIDS + 32 + 0.5)` (`GridDefines.h:160-177`, `CENTER_GRID_OFFSET = SIZE_OF_GRIDS/2 = 266.67`),
  then `gx = 63 - coord(x)`, `gy = 63 - coord(y)` (`TerrainMgr.cpp:857-861`). The naive form is off in every
  tile and reads as "the data is offset by a tile": on 2026-09-29 that slip produced a whole wrong theory
  ("map 34's vmaps are misplaced") before the correct formula put the instance's own spawns (x≈103-180,
  y≈40-124) and the run's failing point `(56.7, 0.6)` in `0034_31_31`, its real 82 988-byte tile. Two more
  facts that follow: `mmaps_generator <mapId>` is **byte-identical** over unchanged vmaps and prints
  `Discovering tiles... found N` **from the vmaps**, so re-running it can never add a tile; and an instance
  map whose `.tilelist` is a **zero grid** (WMO-only — 351 of 1 079 maps) is normal, not a broken extraction.
  A re-run of stages 2+3 against the current client reproduced all 28 460 vmtile names exactly.
  The two forms in circulation are the *same* map, which is worth stating so it is not re-litigated:
  `63 - int((x - 266.66667)/533.33333 + 32.5)` ≡ `floor((17066.66667 - x)/533.33333)` for `x ≥ -17066`
  (both give 31 for the Stockade's x≈103). Verified landings: map 34's spawns and the failing point
  `(56.7, 0.6)` → `0034_31_31` (82 988 B, real) · Gnomeregan → `0090_33_32` (17 332 B) · Azure Vault →
  `2515_42_30` (293 576 B) · The Rookery → `2648_26_35` (2 029 976 B).
- **Bots are ordinary saved characters** with their own game account (`<bnetId>#1`, `#2`, … under the
  shared `Bot.Test.Email` bnet account; `EnsureBotGameAccount` reuses an existing/empty one), so they
  survive restarts; only the in-memory sessions are recreated when `Bot.Enabled` starts.
- **Recursive greps, `tail -f` and `cat DBErrors.log` are blocked by `.omp/hooks/pre/noise-guard.ts`**
  (they walk `client/` 126 GB, `data/` 30 GB, ~134 archived slice log dirs). Use an explicit
  directory, `--since`/`--tail`, `./stack.sh logs`, or the `wow_stack` tool.
- **Integrating a *named* branch that is already in `bots` corrupts the tree.** `work.sh integrate
  <branch>` guards a branch with `git rev-list bots..<branch>`, and a cherry-picked branch's shas are
  never ancestors of `bots` — so the guard passes, the already-applied commits are picked again, the
  first empty pick stops the sequencer and `trinitycore/` is left with `CHERRY_PICK_HEAD` (verified in
  a scratch repo, 2026-09-29; `git cherry-pick --skip` recovers). Integrate only *ready* branches:
  `wow-integration report` classifies them, its default replays only those, and a named
  already-integrated branch is now refused by name.
- **A `.omp/tools/*.ts` syntax error is silent except for the missing mount.** The harness drops a
  tool that does not parse, so its `xd://` device simply is not in the list (2026-09-29: an unescaped
  `` `Bot.Dungeon.Wipe*` `` inside a template literal at `wow-integration.ts:371` — the stray-classification
  commit's own idiom — removed `xd://wow-integration`, and the only runner left is a `pi`-stub script
  that imports the module, which fails on the same parse). Smoke a tool change by *loading* it:
  `node --input-type=module -e 'import("./.omp/tools/<tool>.ts").then(()=>console.log("loads"),e=>{console.error(e.message);process.exit(1)})'`
  (proven to fail on the broken file with `Expected ',', got 'Bot'` and to print `loads` on the fixed
  one). `node --check` is **not** that smoke: it exits 0 on the same broken file, because it parses it
  as CommonJS JS rather than TypeScript. `bun` is not on `PATH` here — the only Bun is the harness's
  own eval kernel.

## GM / console

The command list is upstream (local copy [`docs/reference/gm-commands.md`](docs/reference/gm-commands.md),
fetched 2026-09-24 from `TrinityCore/tc-wiki` @ `9bc42dab`); who may call one is the `Console::Yes|No`
flag in `src/server/scripts/Commands/*.cpp` plus the caller's RBAC permission. Verification here runs
without a game client, so every console-capable check is cheaper than logging the Burralis client in.
`.bots login|logout|create|list|goal|rotation` are console-capable, `.bots invite` is not (it needs an
invoking player in a group); a GM command can never act *as* a bot — use the synthetic-packet path
(`BotMgr`/`BotQuestMgr`), since bots never receive packets. Commands needing a selected target, a
live client session or self (`.gm on`, `.tele` on self, target-based `.character` subcommands) cannot
be driven from the console; the `.character <name> …` forms that name their target can. Two syntax
traps:

- **`.lookup item <text>` looks up by *name*, not id** (a partial, even multi-word, name matches:
  `.lookup item Chasm Ooze` → `58204 - Chasm Ooze`). Handed an id it answers `No items found`, which
  reads exactly like "the item does not exist"; the id form is **`.lookup item id <id>`**. This is the
  cheap oracle for "does the server know this item".
- **The per-command `timeout` is load-bearing**: the attach does not detach on EOF, so several
  commands in one pipe work, but a command that waits for input eats the rest. The `script -qec`
  wrapper above supplies the pty the console needs.
