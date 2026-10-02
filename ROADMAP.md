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
| 222 | open | the five verified roleplaycore one-liners (`GetRedirectedContentTuningId`'s wrong operand | — | L203 |
| 223 | open | the group wedge watchdog (Voidspark's read-only `stranded / split / cohered_idle / false_combat` classi… | — | L204 |
| 224 | partial | the authoring/**write** half: emit a fully validated nav-link set into the DB (the validator writes nothing) | the offline validator `dev-tools/nav-links/`, report mode (done.md row 224) | L205 |
| 229 | partial | the refused-teleport arm (`Player::TeleportTo` 'Result: 6') — reproduce on the current tree and fix, or close as superseded by items 199/235 | the `MakeNewGroup` empty-list path (patch 0218; `LFGMgr.cpp:1044-1071`) | L209 |
| 233 | open | skyriding / dynamic flight (C′): port the union delta behind `Skyriding.Enable` (default 0) | the survey (`local://skyriding-survey.md`) and its… | L212 |
| 236 | partial | PENDING-HUNK EXERCISED 2026-09-30 (branch `slice/lfgpending236 @ e67ceca39a`, evidence `docs/evidence/l…` | patch 0218 (the no-teleport fix). **2026-09-30: the… | L215 |
| 237 | open | item 222's decided first half (full text at `L216`) — the `GetRedirectedContentTuningId` operand, to be taken first and A/B'd before the other four one-liners. The wrong operand sits on the path Chromie Time, quest XP and LFG all read, and it is the only one of the five with a data witness: the `ConditionalContentTuning` rows. **Accept (original):** the witness resolves to the declared tuning after the fix and the wrong one before (both quoted, raw query included), plus one observable consumer. **Measured 2026-10-02 — the reachable divergence, and the item-45 reconciliation the A/B must carry:** `ConditionalFlags` is a ONE-WORD vector here (only `Player::SetChromieTimeConditionalFlags`, `Player.cpp:32101`, writes it, index 0), and `if (block >= redirectFlag.size()) continue;` makes every `RedirectEnum >= 32` row unreachable in BOTH branches — so 834 of the 2554 rows are dead and the doc's 875-vs-657 figures are whole-table aggregates; the reachable sets are **638 rows that fire only under the fix (`RedirectEnum == 0`) vs 835 that fire only under the bug (odd indices), overlap 0**, over 869 of 931 parent tunings. **Bit 0 is the timeline flag, proven from the data:** all 129 rows that target a Chromie-Time expansion tuning (`UIChromieTimeExpansionInfo` → content tunings 1700-1705, 2570) are `RedirectEnum == 0`, so today the flag the server sets selects nothing — and the bug's odd-index match is what patch 0073 actually measured: its own fixture (entry 701, tuning 18, `flags[0] = 1`) resolves `3011` / band 10..90 now and `1796` / band 10..81 after (Expansion 11), which moves the per-target multipliers and the base kill XP its table records. The mechanism survives; the numbers are the bug's. **Accept (added):** the A/B re-runs `.bots scaling <bot> 701`, quotes both resolved tunings and bands plus the multipliers, and states plainly what of patch 0073's measurement the one-liner invalidates — do not assume the operand is the only defect. Non-goals: the other four one-liners; no refactor around the function. | — | L216 |
| 239 | open | two sessions, one repo: `wow_stack new` gains an ownership marker (the owning session/ticket) and refus… | the tools' existing "refuse loudly on what it can d… | L218 |
| 313 (found 2026-09-30 by item 303's client verification) | open | a client's *effective* RBAC set is smaller than the role it is linked to, and it shifts between sessions | the verification itself; `AGENTS.md`'s RBAC trap | — |
| 317 | open | the DBErrors residual the item-314 fix leaves (the flood halves, it does not empty): model-data 28,219 lines; `creature_template` disallowed `unit_flags`/`unit_flags2` 23,220 (+733 on `creature`, +489 `flags_extra`); loot-template "Entry does not exist but it is used by …" 10,385 (gameobject 5,790 / spell 2,265 / item 2,024 / disenchant 306); `quest_poi` 5,635; `creature_quest_currency` 4,995; empty-pool 1,801; `creature_questender`/`starter` npcflag 2,030; `npc_spellclick_spells` 1,560 — each a separate TDB data gap needing per-entry authoring (`unit_flags` needs the effective flag set per entry; method in `docs/reference/azure-vault-audit.md`) | item 314's census and its `EVIDENCE.md` | — |
| 324 | open | **open-world party assist** — the one capability gap the head-to-head proved (created 2026-10-01; user answer, verbatim: *"Open a roadmap item"*): theirs fights the human owner's target in the open world by design; ours cannot — `BotAI::UpdatePartyAssist` has exactly one call site, inside `BotAI::UpdateInstanceParty`, reached only under `HoldsRouteInInstance(me)` (`trinitycore/src/server/game/Bots/BotAI.cpp:414-423`), and outdoors a leveling bot only runs `FollowPartyAnchor()` or its own quest route. Design to settle before code: config-gated (`Bot.*`, default off); engage the real player's current victim only while grouped and in combat; never override a quest route's own target; leash back to the route when the player leaves combat. Evidence: `docs/third-party-cores/midnightbotai-findings.md` §7 — measured, our bots stood still at the camp while the owner fought and levelled 17→18, `.bots scaling … attacking it: no` | — | — |
| 326 | parked (user call) | **the X-free `sway` path cannot click: winewayland feeds the client *relative* pointer motion, so a click never places the cursor on a control** (created 2026-10-01; investigated 2026-10-02 by slices `clicktrace` + `cursormode`). (a) **Delivery is proven** - `WAYLAND_DEBUG=1` on the game's own wine process shows `click 640 650` arriving as `wl_pointer#25.motion(40392984, 640.00000000, 650.00000000)` + `.button(..., 272, 1)`/`(..., 272, 0)`, the in-world (383,495) click the same (that run's own "no `wl_pointer.enter` for the game toplevel" headline was falsified by its trace: both `get_xdg_surface` calls bind `wl_surface#3`; `wl_surface#31` is a `wp_content_type_v1` render surface). (b) The app's cursor is **delta-driven**: a relative `move` moves it, an absolute `move_abs`/`click` never lands, and repeating the *same* `move_abs` three times changes nothing while a 1-px change jumps it. (c) **Acceleration is ruled out**: `MouseSpeed`/`MouseThreshold1`/`MouseThreshold2` = 0 plus flat `SmoothMouse*Curve` left all four oracle arms byte-identical and the character-list click still did not enter the world (30 samples, online=0). (d) The mechanism the trace shows: winewayland binds `zwp_relative_pointer_manager_v1` and creates a `zwp_relative_pointer_v1` on the game's `wl_pointer#25` (`confine_pointer`/`lock_pointer`: 0 hits). (e) A **closed-loop relative** placement walks the oracle into the `ScenarioQueueFrameFindGroupButton` rect (`screen=398,455-525,476 centre=462,465`) but the gain varies 0.1-6.6 UI px per injected px for equal steps and a press with the oracle INSIDE the rect sent **no** `CMSG_DF_JOIN` - the hit-test is divorced from the app's own reported cursor. **Consequence:** on this path `enter-world` works only through its `key Return` fallback and the LFG-family click oracles (items 243/321/322) cannot be re-run; the `wayland` (human) mode has no agent input by design. **User answer, verbatim:** *"Park the issue for now, I don't think I'll use this mode (visible, passive window, agent-driven) as frequently. Note it."* If it is ever resumed, the next instrument is `WINEDEBUG=+message` on one click (does wine deliver `WM_MOUSEMOVE`/`WM_LBUTTONDOWN`/`WM_INPUT` to the game's window, and with what client coordinates). | slices `clicktrace` (branch `slice/clicktrace` @ `e8bca047c2`, `MBI-326-EVIDENCE.txt`) and `cursormode` (branch `slice/cursormode` @ `028b7e9b3d`, `MBI-326-CURSOR.txt` + `MBI-326-MOUSE.txt`; stack reaped); the readings, the falsified headline, the inherited-prefix provenance and the reproduce recipe are in `docs/history/xfree-click-delivery-2026-10-02.md` | — |
| 327 | open | **item 323's two live observations, each blocked by the scenario rather than by the code** (created 2026-10-01, after a second attempt on slice `kiteobs`). (1) *The missile-travel half of the post-cast verification has no live trigger with the current four-bot pool*: the frost ladder's Frostbolt step (spell 116, Speed 35) is refused at the core gate - `SPELL_FAILED_LINE_OF_SIGHT (71)` pre-fix, `unmapped result (172)` = `SPELL_FAILED_PREVENTED_BY_MECHANIC` post-fix - and the one offensive step the core accepts (205021 Ray of Frost) is Speed 0, so no `Speed > 0` cast ever reaches `QueueCastVerification`; the mage's baseline ladder cannot be pinned either (`Spec 100008 is not valid for 'Everard' (class 8)`). Route: give the pool a hunter (Auto Shot 75 - instant, Speed 60) or warlock (Shadow Bolt 686, Speed 20) bot, whose opening step *is* a projectile, keep the camp-hold recipe, and the pre-fix binary must log `applied nothing measurable` for a cast that did land while the post-fix logs `verified`. 116/133 additionally carry `FacingCasterFlags 1`, which is why a kiting caster has its bolt refused. (2) *The caster retreat's direction A/B cannot be read from `.bots position`*: the fire's own gate puts the mob at 0.0-1.1 yd, where `GetAbsoluteAngle` and `GetRelativeAngle` differ only by the mob's orientation, which no command exposes (the trajectory is dominated by the chase feedback and the quest route either way). The fix is verified by code and citation (`ChaseMovementGenerator.cpp:191`, `Position.h`); its live contrast needs a bearing line in the log. Route for (1) with the pool it already has: `Bot.Spacing.Unstack=false` returns from `UpdateSpacing` *above* the retreat block (`trinitycore/src/server/game/Bots/BotAI.cpp:531`, verified on `be99815dfc`), so the caster can be held standing - and a standing caster facing its victim is the state in which Frostbolt 116 can land. Two arms: `Unstack=0` for the projectile (pre-fix must log `applied nothing measurable` for a cast that did land, post-fix `verified`), `Unstack=1` for the retreat. | item 323's branch (`MBI-323-KITE-EVIDENCE.txt` sections 5-6, in `bots` @ `be99815dfc`) | — |
| 191 | parked (user call) | human-in-the-loop: instruct, don't replay (item 190) | item 190 | L190 |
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
