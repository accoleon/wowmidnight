# WoW: Midnight — bots: open work (index)

**Generated index — the master is [`roadmap/items.jsonl`](roadmap/items.jsonl), and the blocks between
the `roadmap:open` / `roadmap:deferred` sentinels below are rendered from it by
[`tools/roadmap/roadmap`](tools/roadmap/roadmap): editing inside a sentinel block is a bug, and
`roadmap check` fails on drift.** Item numbers are stable and shared with
[`ROADMAP-done.md`](ROADMAP-done.md), where a delivered item is found under the **same number**; the
vocabulary — the closed `lifecycle` set, the orthogonal `verified` flag, the fixed five columns — is
[`docs/roadmap-format.md`](docs/roadmap-format.md), and it is what keeps the answer to "what is open"
identical every time it is asked; current behaviour, architecture and configuration are in
[`AGENTS.md`](AGENTS.md); the narrative — designs, live evidence, A/Bs and the traps — is verbatim in
[`docs/history/`](docs/history/).

**Verbatim pointer.** Every `Ln` below is a line in
[`docs/history/roadmap-verbatim-2026-09-30.md`](docs/history/roadmap-verbatim-2026-09-30.md) — the
byte-exact copy of the pre-compaction `ROADMAP.md` (sha256
`7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2`) — which holds the row's full
acceptance text, its evidence and the user's verbatim answers. Excerpts are verbatim prefixes, never
paraphrases: nothing here claims more than the row it points at. The `status` column is the record's
`lifecycle` (a closed set, never free text), plus its `note` and a `v` when `verified`; `roadmap show <#>`
prints one record in full and `roadmap list` the ranked actionable set.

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

| the LFG screenshot A/B's speed round (8 answers, 2026-10-01 — record `docs/history/client-shot-speed-2026-10-01.md`) | 243,321,322 | Decided 2026-10-01, answers verbatim: **"Both: client driver + standup trims"** · **"`noWait` flag on wow_stack/stack.sh"** · **"`--launch` opt-in flag"** · **"One slice, rebuild per arm"** · **"`--no-harness` on launch (+ `shot` warns)"** · **"Finish item 243's pixel bar + LFG fields"** · **"`client.sh` op + `tools/client-testing/` script"** · **"New items + close 243 in the same pass"**. Context: a 79-minute, four-arm A/B for four screenshots, of which slice standup was 4.4 min — the round is item 321 (driver + harness + 243's LFG fields) and item 322 (standup flags + the one-slice A/B contract). | — |

| MidnightBotAI head-to-head (3 answers, 2026-10-01 — the analysis is `docs/third-party-cores/midnightbotai-findings.md`, its measured §7) | 323,324 | Decided 2026-10-01, answers verbatim: **"All three, one item"** · **"Open a roadmap item"** · **"Third-party findings doc + item row"**. Context: their module was built and run beside ours on the same kobold camp — its damage is 100 % real (0 of 125 events through either fabrication path), but its instant casts ignore GCD, power and cooldown while ours are refused by `G_Power`/`G_Ready`; a bot is never out-levelled here (the camp scales per viewer), so the phantom-target machinery it needs has nothing to buy on our core. What is genuinely better in it — post-cast verification, the de-stack/kite pass, core file:line citations — is item 323; the one real gap it exposes (no open-world party assist) is item 324. | — |

## Open items (by priority)

Ordered by priority; `delivered so far` names the half that already exists (its detail row is in
[`ROADMAP-done.md`](ROADMAP-done.md)).

**Removed after delivery — a row below may still describe it.** Item 328 (2026-10-02) deleted the
*pointer* surface — `client.sh click`/`queue-shot`, `tools/client-testing/lfg-queue-shot.sh`,
`/state/input.fifo`, the `watch` relay, the `display`/`geometry` ops — because an absolute click can never
land on the container-local compositor; that is why item 326 is parked *off a deleted path* rather than
off a latent one, and why the LFG click oracles of items 243/321/322 are keyboard-only now. Item 243's bar
itself is live again as of item 330, and item 325's one host-side leftover (the 2026-09-29 udev rule) was
removed by the operator on 2026-10-02 (`docs/client-input-isolation.md` now reads clean).

<!-- BEGIN roadmap:open (generated from roadmap/items.jsonl; edit the master, not this block) -->
| # | status | what is left | delivered so far | L |
|---|---|---|---|---|
| 234 | partial | the entrance campaign's tail - the 7 unresolved raid maps / 80 finder ids, declined in `trinitycore/sql/updates/world/master/2026_09_30_03_world_raid_lfg_entrances.sql`: 1592, 2481, 2549, 2912, 2913, 2950, 3004 (no anchor in this DB) | the entrance corpus (formerly item 154 (entrances), merged here 2026-10-02): 48 world-safe maps (`2026_09_30_02`), 75 ids / 20 maps (patch 0229 / `2026_09_30_06`, slice `slice-entranceclient`), 42 ids / 4 raid maps (`2026_09_30_03`) | L213 |
| 255 | open | the strategy A/B on real numbers (item 221's residual): the metric now exists | the logger (patches 0255-0257); the null first A/B… | L164 |
| 257 | open | the human's own Chromie Time era gates their Dungeon Finder queue, and nothing says so: in the demo run… | item 256's evidence; `.bots chromietime`; the era g… | L165 |
| 260 | open | the run labels the human as `(healer)` although she queued Dps: `Bot 'Amelia' (healer) guide tip (step…` | — | L168 |
| 263 | partial | ACCEPTANCE CAVEAT: the entry settle shares its runs with item 261 | item 256's evidence; slice `wipewhy` (item 262's me… | L171 |
| 264 | open | DECIDED 2026-09-30 (six answers, recorded verbatim; the answers are the mapper's contract): (1) emitter… | items 220(b)/221 (the tank-scoped port and the stra… | L172 |
| 264 (compiler) | partial | raise Voidspark APL coverage (1 of 52 rule tables today; largest class = 76 parameterised-helper inlines, `tools/voidspark-compiler/README.md:163`) and publish the family — **merge with item 266 @ L180** | `tools/voidspark-compiler/` builds and spec 73's output is committed (`bot_rotations_dsl/voidspark/73_protection.dsl:6`) | L172 |
| 266 | partial | the Voidspark family port (same remainder as item 264 (compiler) @ L174 — merge the two rows) | `tools/voidspark-compiler/` + its measurement (`README.md:95-132`); the spec-0 fallback and per-spec policy are settled | L180 |
| 154 | partial | the sampled maps' **trash** loot (no trash-loot SQL exists in `local_sql_fixes/world` or `sql/updates`) and map 2662's map-wide spawn gap | the boss/gear/spawn/placement pass `local_sql_fixes/world/2026_09_29_70..97` (nine per-dungeon files; done.md row 154) | L183 |
| 49 | partial | the wipe-cascade halves (decision w1) and instance routing beyond the guide's own points | the completion handshake / ending phase and the `event_summoned` full-clear kill book (`BotDungeonMgr.cpp:704-705`; `sql/.../2026_09_29_99`) | L184 |
| 84 | open | the compiler still drops a guide's ` / invehicle` scene/vehicle step, so such a leg is skipped instead… | — | L188 |
| 207 | partial | author the `min_wounded` AoE predicate; give the healer an open-world reach path (`BotRotationMgr.cpp:3857`); replace the tank/lowest-health pick with the scored urgency choice (r16); drive the swap live (`Bot.Heal.SwapEnabled` default 0) | holy-paladin heals: patch 0231 + the compiled ladders (done.md rows 207/228) | L196 |
| 218 | partial | resolve/record decision w1 (the trigger's core definition); the corpse run is a recorded no-go | the wipe cascade: `BotDungeonMgr.cpp:1688-1730,1850` + `BotAI.cpp:2291-2343` (patches 0210-0214) | L199 |
| 219 | open | Two more keying defects, measured 2026-09-29 (item 242's by-product, same mechanism as the rows below):… | the dungeon guide compiler (`tools/guide-compiler`)… | L200 |
| 223 | open | the group wedge watchdog (Voidspark's read-only `stranded / split / cohered_idle / false_combat` classi… | — | L204 |
| 224 | partial | the authoring/**write** half: emit a fully validated nav-link set into the DB (the validator writes nothing) | the offline validator `dev-tools/nav-links/`, report mode (done.md row 224) | L205 |
| 229 | partial | the refused-teleport arm (`Player::TeleportTo` 'Result: 6') — reproduce on the current tree and fix, or close as superseded by items 199/235 | the `MakeNewGroup` empty-list path (patch 0218; `LFGMgr.cpp:1044-1071`) | L209 |
| 233 | open | skyriding / dynamic flight (C′): port the union delta behind `Skyriding.Enable` (default 0) | the survey (`local://skyriding-survey.md`) and its… | L212 |
| 236 | partial | PENDING-HUNK EXERCISED 2026-09-30 (branch `slice/lfgpending236 @ e67ceca39a`, evidence `docs/evidence/l…` | patch 0218 (the no-teleport fix). **2026-09-30: the… | L215 |
| 317 | partial v | the DBErrors residual after three landed chunks (item 314's faction fix, item 317's flag-mask migration and its orphan-row migration, and the item-317 core model-info fallback) - a live boot 2026-10-02: 92,997 -> 28,075 lines, 9.57 MB -> 2.93 MB, 701 -> 691 classes: loot-template "Entry does not exist but it is used by ..." 10,385 (gameobject 5,790 / spell 2,265 / item 2,024 / disenchant 306); creature_questender/starter npcflag 2,030; empty-pool 1,801; spell DBC ProcFlags of non-proc aura type 1,271+54+28; the quest-data families (RewardSpellCast 924, objective nonexistent creature/gameobject/areatrigger/item ~2,600, StartItem+ProvidedItemCount 401, QuestSortID 308, RewardFactionId 264, ItemDrop 207, SourceItemId 158); creature_template_gossip 836; Table `creature_model_info` non-existent DisplayID 796; then PageText/lock/SmartAI/gossip and the rest. Shapes: orphan rows the loader skips (safe DELETE), loader-forced values (behavior-neutral write), and per-entry TDB content authoring | item 314's census and its `EVIDENCE.md`. 2026-10-02 (slice `item317flags` @ e10ff10f8d, integrated to bots a1d202cd30a1): `sql/updates/world/master/2026_10_02_02_world_creature_disallowed_flags.sql` writes the masks the core already applies in memory (`UNIT_FLAG_ALLOWED` 0x02002340, `UNIT_FLAG2_ALLOWED` 0x04034823, `UNIT_FLAG3_ALLOWED` 0x014DE0B6, `CREATURE_FLAG_EXTRA_DB_ALLOWED` 0x603FFFFF) to `creature_template` and `creature`; paired-boot A/B removed exactly 5 classes / 24,445 lines / 2,917,708 B (evidence `docs/evidence/317-dberrors-residual/EVIDENCE.md`); promoted LIVE 2026-10-02 (image/live a1d202cd30a1, binary `worldserver --version` = a1d202cd30a1): live `world.updates` row RELEASED hash 3AB1BAB99904, and `creature_template`/`creature` disallowed-flag counts are 0 live 2026-10-02 (slice `item317orphans` @ 964f577e69, integrated to bots f772e175da41): `sql/updates/world/master/2026_10_02_03_world_dberrors_orphan_rows.sql` deletes four families the loader already skips or masks in memory - quest_poi + quest_poi_points rows for nonexistent quests (5,635 + 12,731 rows), creature_quest_currency rows for the non-client currency 3252 (4,995), creature_addon rows for nonexistent guids (71), and the UNIT_NPC_FLAG_SPELLCLICK bit on templates with no resolvable spellclick data (1,554 + the 6-row loader-skip fallout) - paired-boot A/B -12,261 lines / -4 classes (evidence `docs/evidence/317-dberrors-residual/EVIDENCE-orphans.md`). 2026-10-02 (slice `modelinfo` @ 7dbb49fb83, same integration): `ObjectMgr::LoadCreatureTemplateModels` synthesizes the missing `creature_model_info` from client DB2 instead of logging (is_trigger from the CreatureModelData FileDataID list, BoundingRadius = CollisionWidth/2, CombatReach = 1.5, gender from CreatureDisplayInfo), no DB rows - A/B -28,219 lines / -1 class, 14,982 displays synthesized, `creature_model_info` untouched at 98,609 rows, and the 69 spawned affected entries verified in the client (entry 8664 rendered, no crash; evidence `docs/evidence/317-dberrors-residual/EVIDENCE-modelinfo.md`). Promoted LIVE 2026-10-02 (image/live f772e175da41): the live boot measures 28,075 lines / 691 classes / 2.93 MB, both migrations RELEASED in `world.updates` (3AB1BAB99904..., 23E294FBC7E3...), 23 bots online | — |
| 324 | open | **open-world party assist** — the one capability gap the head-to-head proved (created 2026-10-01; user answer, verbatim: *"Open a roadmap item"*): theirs fights the human owner's target in the open world by design; ours cannot — `BotAI::UpdatePartyAssist` has exactly one call site, inside `BotAI::UpdateInstanceParty`, reached only under `HoldsRouteInInstance(me)` (`trinitycore/src/server/game/Bots/BotAI.cpp:414-423`), and outdoors a leveling bot only runs `FollowPartyAnchor()` or its own quest route. Design to settle before code: config-gated (`Bot.*`, default off); engage the real player's current victim only while grouped and in combat; never override a quest route's own target; leash back to the route when the player leaves combat. Evidence: `docs/third-party-cores/midnightbotai-findings.md` §7 — measured, our bots stood still at the camp while the owner fought and levelled 17→18, `.bots scaling … attacking it: no` | — | — |
| 326 | parked (user call) | **the X-free `sway` path cannot click: winewayland feeds the client *relative* pointer motion, so a click never places the cursor on a control** (created 2026-10-01; investigated 2026-10-02 by slices `clicktrace` + `cursormode`). (a) **Delivery is proven** - `WAYLAND_DEBUG=1` on the game's own wine process shows `click 640 650` arriving as `wl_pointer#25.motion(40392984, 640.00000000, 650.00000000)` + `.button(..., 272, 1)`/`(..., 272, 0)`, the in-world (383,495) click the same (that run's own "no `wl_pointer.enter` for the game toplevel" headline was falsified by its trace: both `get_xdg_surface` calls bind `wl_surface#3`; `wl_surface#31` is a `wp_content_type_v1` render surface). (b) The app's cursor is **delta-driven**: a relative `move` moves it, an absolute `move_abs`/`click` never lands, and repeating the *same* `move_abs` three times changes nothing while a 1-px change jumps it. (c) **Acceleration is ruled out**: `MouseSpeed`/`MouseThreshold1`/`MouseThreshold2` = 0 plus flat `SmoothMouse*Curve` left all four oracle arms byte-identical and the character-list click still did not enter the world (30 samples, online=0). (d) The mechanism the trace shows: winewayland binds `zwp_relative_pointer_manager_v1` and creates a `zwp_relative_pointer_v1` on the game's `wl_pointer#25` (`confine_pointer`/`lock_pointer`: 0 hits). (e) A **closed-loop relative** placement walks the oracle into the `ScenarioQueueFrameFindGroupButton` rect (`screen=398,455-525,476 centre=462,465`) but the gain varies 0.1-6.6 UI px per injected px for equal steps and a press with the oracle INSIDE the rect sent **no** `CMSG_DF_JOIN` - the hit-test is divorced from the app's own reported cursor. **Consequence:** on this path `enter-world` works only through its `key Return` fallback and the LFG-family click oracles (items 243/321/322) cannot be re-run; the `wayland` (human) mode has no agent input by design. **User answer, verbatim:** *"Park the issue for now, I don't think I'll use this mode (visible, passive window, agent-driven) as frequently. Note it."* If it is ever resumed, the next instrument is `WINEDEBUG=+message` on one click (does wine deliver `WM_MOUSEMOVE`/`WM_LBUTTONDOWN`/`WM_INPUT` to the game's window, and with what client coordinates). | slices `clicktrace` (branch `slice/clicktrace` @ `e8bca047c2`, `MBI-326-EVIDENCE.txt`) and `cursormode` (branch `slice/cursormode` @ `028b7e9b3d`, `MBI-326-CURSOR.txt` + `MBI-326-MOUSE.txt`; stack reaped); the readings, the falsified headline, the inherited-prefix provenance and the reproduce recipe are in `docs/history/xfree-click-delivery-2026-10-02.md` | — |
| 327 | open | **item 323's two live observations, each blocked by the scenario rather than by the code** (created 2026-10-01, after a second attempt on slice `kiteobs`). (1) *The missile-travel half of the post-cast verification has no live trigger with the current four-bot pool*: the frost ladder's Frostbolt step (spell 116, Speed 35) is refused at the core gate - `SPELL_FAILED_LINE_OF_SIGHT (71)` pre-fix, `unmapped result (172)` = `SPELL_FAILED_PREVENTED_BY_MECHANIC` post-fix - and the one offensive step the core accepts (205021 Ray of Frost) is Speed 0, so no `Speed > 0` cast ever reaches `QueueCastVerification`; the mage's baseline ladder cannot be pinned either (`Spec 100008 is not valid for 'Everard' (class 8)`). Route: give the pool a hunter (Auto Shot 75 - instant, Speed 60) or warlock (Shadow Bolt 686, Speed 20) bot, whose opening step *is* a projectile, keep the camp-hold recipe, and the pre-fix binary must log `applied nothing measurable` for a cast that did land while the post-fix logs `verified`. 116/133 additionally carry `FacingCasterFlags 1`, which is why a kiting caster has its bolt refused. (2) *The caster retreat's direction A/B cannot be read from `.bots position`*: the fire's own gate puts the mob at 0.0-1.1 yd, where `GetAbsoluteAngle` and `GetRelativeAngle` differ only by the mob's orientation, which no command exposes (the trajectory is dominated by the chase feedback and the quest route either way). The fix is verified by code and citation (`ChaseMovementGenerator.cpp:191`, `Position.h`); its live contrast needs a bearing line in the log. Route for (1) with the pool it already has: `Bot.Spacing.Unstack=false` returns from `UpdateSpacing` *above* the retreat block (`trinitycore/src/server/game/Bots/BotAI.cpp:531`, verified on `be99815dfc`), so the caster can be held standing - and a standing caster facing its victim is the state in which Frostbolt 116 can land. Two arms: `Unstack=0` for the projectile (pre-fix must log `applied nothing measurable` for a cast that did land, post-fix `verified`), `Unstack=1` for the retreat. | item 323's branch (`MBI-323-KITE-EVIDENCE.txt` sections 5-6, in `bots` @ `be99815dfc`) | — |
| 191 | parked (user call) | human-in-the-loop: instruct, don't replay (item 190) | item 190 | L190 |
| 332 | open v | the Midnight central hub Silvermoon City (map 0, zone 15969, `game_tele` `SilvermoonCityMidnight` 8315.89 -4616.47 18.67, subzone 'The Bazaar') is unpopulated: the shipped TDB 1210.26091 holds 7 creature rows and 0 gameobject rows for the WHOLE zone - area 16079 (the plaza) has 3 lore NPCs plus 1 invisible Generic Bunny trigger, area 16333 has 2 'Scouting Map' props plus 1 quest NPC; a generous box around the hub (map 0, x7500..9000, y-5300..-4100) has 9 creatures and 0 gameobjects, and the client's map-1818 `SilvermoonCity` variant has 0/0. The plaza renders (dais, ring railing, tents, torches, tables) but has no vendors, guards, trainers, flight master, mailboxes or props. The client slice pinned this to absent content, NOT a phase or spawn-load failure: the character's live phase set (27428+27731) matches `phase_area` (15969->27428, 16079->27731), the gated spawns load (`.npc info` on spawn 11000002), templates and models exist, no `conditions`/pool/spawn_group row gates them and no boot log names them. Two adjacent defects to decide on before authoring: (a) the 16079->27731 `phase_area` row is guarded by a NegativeCondition=1 on quest 88719 rewarded, so a character who has not finished it sees zero NPCs in the plaza at all; (b) Turalyon 242177 and Lor'themar 242175 carry UNIT_FLAG2_UNTARGETABLE_BY_CLIENT plus UNIT_FLAG3_FORCE_HIDE_NAMEPLATE and aura 1229378 (Spectral Form), so they render but can never be targeted - a client-side audit sees only the one unflagged NPC. Closing this needs per-entry TDB content authoring (hundreds of creature rows, thousands of gameobject rows) or a decision to accept the empty hub | investigation 2026-10-02 (client slice `smempty` @ abad9e3f54): the client confirms the empty Bazaar plaza at the world DB's own teleport row, the phase set matches the hub's `phase_area` and a phase-gated spawn answers `.npc info`; evidence `docs/evidence/silvermoon-empty/EVIDENCE.md` plus 13 client captures on that branch | — |
<!-- END roadmap:open -->

## Deferred / no-op controls (tracked, not open work)

<!-- BEGIN roadmap:deferred (generated from roadmap/items.jsonl; edit the master, not this block) -->
| # | status | why it is not work | delivered so far | L |
|---|---|---|---|---|
| 62 | deferred (negative control) | the credit path is data (`local_sql_fixes/world/2026_09_26_11`); creature 315 has no spawn and the world-data half is left unchanged on purpose, as the quest-ledger detector's negative control | — | — |
| 74 | deferred | the Group Finder **listing** half is absent by design (`Opcodes.cpp:652-662` are `Handle_NULL`); the read half answers the client (patch 0104) and the row waits on in-server language understanding | — | D213 |
| 143 | deferred | Ruby Life Pools' boss AIs: deferred (authoring from the wowhead strategy page, not a po… | — | D212 |
<!-- END roadmap:deferred -->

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
