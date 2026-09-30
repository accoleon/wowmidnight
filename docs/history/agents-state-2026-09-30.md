# State snapshot — 2026-09-30 (historical)

The former `## State (2026-09-30)` section of `AGENTS.md`, moved out on 2026-09-30: a frozen snapshot in
the automatic context goes stale and then misleads. It is kept **verbatim** as the record of what the
stack was that day — branch tip, image, applied migrations, roster, extraction provenance.

**For current state run the commands** — `framework/work.sh status`, `framework/work.sh check`,
`docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version`, `./stack.sh list`,
`./stack.sh live`, `./dev-loop.sh --status` (see [`../../AGENTS.md`](../../AGENTS.md) and
[`../operations.md`](../operations.md)). Note that its publishing paths are the pre-rename
`local_sql_fixes/cpp/…`; those files now live at `framework/…` (same bytes, same shas).

Extracted verbatim from the pre-compaction [`AGENTS.md`](../../AGENTS.md) on 2026-09-30 (lines 101-211 of [`docs/history/agents-verbatim-2026-09-30.md`](agents-verbatim-2026-09-30.md)), as the on-demand
home for detail the compact contract links to. The only edit is the publishing path, which
moved the same day (`local_sql_fixes/cpp/` -> `framework/`); everything else — every date,
measurement and trap — is the original text. Exact pre-move bytes:
[`docs/history/agents-verbatim-2026-09-30.md`](agents-verbatim-2026-09-30.md).

---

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

