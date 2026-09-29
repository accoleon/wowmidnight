# WoW: Midnight — bots: delivered items

**Status only.** One row per roadmap item: what is delivered, and the artifact that carries it.
Item numbers are the ones [`ROADMAP.md`](ROADMAP.md) (open work) and `AGENTS.md` (current state)
use. The design, the live evidence, the measurements and the traps behind these rows — the
narrative that used to be this file — are verbatim in
[`docs/history/roadmap-done-narrative.md`](docs/history/roadmap-done-narrative.md).

**Numbering.** A 2026-09-25 renumbering left some deliveries with two numbers, so both are shown
(`7 / 25`). Rows **11, 13–23, 30, 32, 33** come from the older `## Done` numbering, which the
source never re-states as a current item number; every other row's number is stated in a heading
or in the item's own text. The numbers `ROADMAP.md` lists as open are always the current ones.

**Artifacts.** `patch NNNN` = a file in `local_sql_fixes/cpp/patches/`, applied in lexical order by
`docker/Dockerfile.trinitycore` (the patch subject is the authority for what it does; the series is
published from the `bots` branch by `local_sql_fixes/cpp/work.sh publish`). `world SQL` /
`characters SQL` = a file in `local_sql_fixes/{world,characters}/`, applied by the worldserver's own
updater. `slice NAME` = a per-slice stack (`docs/dev-stacks.md`) whose branch was not necessarily
promoted; its record is in the narrative.

| # | delivered | artifact |
|---|---|---|
| 1 / 26 | a running DoT is not re-applied every tick — the target-side default gate (refresh window 3 s, capped at a quarter of the aura's own duration) | patch 0037 |
| 2 / 40 | ClassCodex condition rows: the placement, situation, stack and timer halves (the codex's per-situation lists, the six AoE-on-one-target `min_targets` gates, `self_aura_stacks`/`target_aura_stacks`, `*_aura_remaining_max_ms` + the Enhancement Voltaic Blaze row) | patches 0069, 0100; `tools/rotation-compiler/`; characters SQL `2026_09_25_04`, `2026_09_26_00`, `2026_09_26_04` |
| 3 / 27 | the M4 utility layer: one interrupt + one defensive injected into every spec of all 13 classes, gated by the new `target_casting` condition | patch 0038 |
| 4 / 38 | the `BotGearMgr` autogear runtime (Zygor weights per spec, validation, the core's own equip/swap sequence) and the weapon-slot / off-hand / quest-reward rules | patches 0041, 0054 |
| 5 / 35 | the travel executors — walk, mount, hearthstone, taxi (incl. the cross-map handshake), portal, transit, teleport — priced over measured hop times | patches 0043, 0051, 0057, 0058, 0060, 0063, 0070, 0072; characters SQL `2026_09_26_02` |
| 6 / 31 | objective types: ITEM, GAMEOBJECT and TALKTO credited or collected; `CRITERIA_TREE` is core-credited by design and `PROGRESS_BAR` needed no bot-side work | patches 0046, 0047, 0048, 0055 |
| 7 / 25 | the quest-defect triage ledger `characters.bot_problematic_quests` | patch 0036 |
| 8 / 29 | the guide's item id carried in the compiled route (`bot_guide_step.item_id`, preferred by `FindUsableQuestItem`) | patch 0040 |
| 9 / 39 | Victory Rush's kill gate — verified with **no** code change (the engine's own `CasterAuraState` check is the gate) | — |
| 10 / 34 / 41 | phase-aware targets: the phase-blocked class quantified into `target_phased`, and the bot stepped into its target's phase for the step | patches 0050, 0056 |
| 11 | the runtime `.bots` commands and per-bot game accounts (several bots online at once) | patches 0002, 0004, 0005 |
| 12 / 42 | Chromie Time: the DB2 store, `SetChromieTime` + the 10..69 band, `characters.chromieTimeExpansionId`, `CONDITION_CHROMIE_TIME`, the LFG era mask, the select handler, `.chromietime` and `.bots chromietime` | patch 0065; world SQL `2026_09_26_00` |
| 13 | bot goals + the questing controller (M1 route, then DB-driven Zygor routes) and the bot-session visibility flag every later feature needed | patches 0007–0010 |
| 14 | looting + the simulated vendor sale | patch 0011 |
| 15 | ground-effect avoidance while questing | patch 0012 |
| 16 | class ability rotations: the SBA lists compiled into `bot_rotation`, `BotRotationMgr`, the condition layer, `min_level` gating, the pre-spec class baseline, `.bots rotation`, `bot_rotation_spec` for all 13 classes | patches 0013, 0014; characters SQL `2026_09_25_00`, `2026_09_25_01` |
| 17 | default gates for a rotation step with no condition row (no re-cast while its own aura is up; heals below 90 %) | patch 0022 |
| 18 | item objectives (M3) resolve their drop source and are hunted | patches 0027, 0029, 0030 |
| 19 | the route pre-filter (`SkipSatisfiedSteps`) | patch 0033 |
| 20 | the persisted route cursor `characters.character_bot_route` | patch 0034 |
| 21 | the persisted bot roster `characters.character_bot_roster` | patch 0035 |
| 22 | the auto-login pool and the relogin-on-disconnect reconcile (`BotPoolMgr`) | patch 0035 |
| 23 | packaging: the out-of-tree series, the `bots` branch workflow and `work.sh publish` | patches 0001–0189 (the series) |
| 24 | the roadmap split out of `AGENTS.md` | this file + `ROADMAP.md` |
| 28 | `.bots problems` — read and close the ledger | patch 0039 |
| 30 | the NokrebCore repack mined: per-file portability verdicts and the config/feature diff | deleted 2026-09-29 (a prebuilt Windows binary tree, no source of its own; the verdicts' summary survives in `docs/history/roadmap-done-narrative.md`, and the fork it repacks is `third-party-cores/stefalwow/`) |
| 32 | the rotation-skip log throttle (one line per bot+spell) and the idle pool bot's derived goal | patches 0044, 0045 |
| 33 | map-aware route selection (the stranded bots) | patch 0049 |
| 36 | the bot transport helper (`.bots teleport` / `position` / `save`) and the synthetic teleport ack | patch 0053 |
| 37 | gameobject quest givers and enders | patch 0052 |
| 43 | sell what the gear advisor does not wear (`BotLootMgr::SellSurplus`) | patch 0062 |
| 44 | every compiled guide is a selectable route (band-driven candidates) | patch 0064 |
| 45 | per-viewer creature level scaling (retail semantics) | patch 0073 |
| 46 | quest 26209's spawn-less MONSTER objectives credited by the homeless NPCs' 2-copper gossip option | world SQL `2026_09_26_02`; patch 0081 |
| 47 | the auto-push weekly 55660 (the `AUTO_PUSH` flag, plus the rows it had already written) | world SQL `2026_09_26_09`; characters SQL `2026_09_26_03` |
| 48 | `quest_declined`: a structural decline is not a defect, and is skipped as a unit | patch 0067 |
| 49 | Dungeon Finder for bots: the queue slice, the derived role→spec, and the fill of a waiting real player's queue | patches 0080, 0091, 0123; world SQL `2026_09_26_06` |
| 50 | a declined prerequisite's successors are skipped too | patch 0068 |
| 51 | `dev-tools/wowdb2` and the `wow_db2` oh-my-pi tool — 374 layouts, drift-checked | `dev-tools/wowdb2/` |
| 52 | the LFG random pool restored, with the lock-map guard it needs | patch 0075 |
| 53 | the Voidspark mine (a full LFG/dungeon bot system, read for design) | `docs/third-party-cores/voidspark-findings.md` |
| 54 | item-sourced quests (accept from an item, hunt the item) | patch 0077 |
| 55 | the stefalwow `FollowshipBots` mine | `third-party-cores/stefalwow/` (git-ignored); `docs/history/framework-log.md:5509` (the `stefalwow/` verdict) |
| 56 | the ledger's write path, gate naming, row kind and the auto-push guard | patch 0074 |
| 57 | the collapsed / near-coincident spline fix | patch 0076 |
| 58 | per-slice stacks (`stack.sh`, `dev-loop.sh --stack`, `work.sh integrate\|promote`) | `stack.sh`, `docs/dev-stacks.md` |
| 190 | **the client slice**: a slice runs a real headless client on its own server (Xvfb 1280x720, the stack's Wine prefix, a reflinked 126 GB client tree), driven by `./client.sh`; five display modes (`headless`, `visible`, `host`, `wayland`, `sway`); verified end to end | `docker/Dockerfile.wowclient`, `client.sh`, `stack.sh --with-client`, `stacks/compose.client-*.yml`, `docs/dev-stacks.md` |
| 59 | quest reward selection by Zygor's rule (upgrade, else the biggest sell), with the reason logged | patch 0082 |
| 60 | the reward goes to the quest's own ender, never a stale `LastInteractNpcId` | patch 0079 |
| 61 | the ledger's `Decision` column and `.bots problems decide` | patch 0078 |
| 62 | the controller half of an unobtainable quest item (a `use` step's quest is the item's quest) | patch 0105 |
| 63 | the Trader's Gilded Brutosaur's vehicle, seats, passengers and npcflags | world SQL `2026_09_26_03` |
| 64 | a refused LFG teleport names what it observed and rolls a **bot** out of the group | patches 0098, 0099 |
| 65 | the passenger-mount recipe applied (mammoth, yak, brutosaur seat their vendors and despawn on dismount) | world SQL `2026_09_26_05` |
| 66 | a worldserver **shutdown** with bots in the world asserts in `Object.h:411 GetMap` — **re-checked and closed**: two clean stops with bots in Eastern Kingdoms (the original coordinates) and inside Neltharus log `Halting process...` with no assert and no core, and the bots requeue/quest after; reverting patch 0161's hunk reproduces the exact assert plus a SIGSEGV core, which is the control that proves the instrument | patch 0161; slice `slice-item66` |
| 67 | Chromie Time's confirmation packets reach the client, and the selection casts both the state and the visual spell | patches 0084, 0085, 0087, 0090, 0093, 0095 |
| 68 | the LFG era mask: the finder refuses a member whose timeline does not cover the dungeon's era — closed by the user's own observation (the offers *are* filtered by the era) and by the fill's per-bot era match, which moves a seated bot into the dungeon's era before its join | patches 0075, 0129 |
| 70 | the `wowdb2` localized-string offset fix, with a test that fails against the pre-fix reader | `dev-tools/wowdb2` commit `8250d77` |
| 71 | a Chromie Time selection hands over the era's intro quest, and cleans up the other eras' breadcrumbs | patches 0089, 0095; world SQL `2026_09_26_08` |
| 72 | `prereq_missing` mechanics: a coordinate-less guide step walks to its giver/ender's nearest spawn, and a race/class-variant prerequisite is treated as satisfied | patches 0086, 0092, 0094; world SQL `2026_09_26_07` |
| 73 | the controller's ten function-static caches each got a mutex (a real data race: maps update on 4 threads) | patch 0096 |
| 74 | the Group Finder list: the read half | patch 0104 |
| 75 | a prerequisite may not narrow a quest's own declared availability | patches 0092, 0094 |
| 76 | a fill's bots are not stranded when its wait ends | patch 0102 |
| 77 | a kill step with no creature of its own hunts the item source | patch 0097 |
| 78 | a weapon imbue is gated by its weapon enchant, so it stops re-casting every GCD | patch 0106 |
| 79 | a route is loaded for the bot's own faction copy only | patch 0103 |
| 80 | the group fill's party and human-role resolution — **and a correction**: patch 0107's role-byte conversions were unnecessary and are **reverted**; the packet is byte-identical to upstream TrinityCore, the in-dungeon roles were never wrong, and the *pre-accept* popup line is the client's own — see `docs/history/roadmap-narrative.md` → *The ready popup's pre-accept role line* | patch 0107 (superseded) |
| 81 | the fill release no longer dissolves the party it just completed | patch 0109 |
| 82 | a bot inside an instance holds its route and follows its human | patch 0108 |
| 83 | a give-up no longer burns the next quest's first step | patch 0110 |
| 86 | a guide step without a coordinate walks to its giver/ender's nearest spawn | patch 0086 |
| 87 | an in-instance party follower assists the party it follows | patch 0120 |
| 88 | the proposal popup draws the role the server sends: `SMSG_LFG_PROPOSAL_UPDATE`'s three header bits belong *after* the records (before, the 12.1.0 client read the array one byte early, so `Players[].Roles` was the previous seat's flag byte and the popup's role read `NONE`); the field is the client's `PLAYER_ROLE_*` **mask**, not `lfg::ClientRoleId` (deleted) | patch 0189; slice `wlprobe` |
| 90 | dying at a step counts, so a death loop ends | patch 0119 |
| 91 | a party's role check answers with the role the party needs | patch 0121 |
| 92 | the stuck LFG dungeon claim is cleared (the `lfg_data` resurrection at boot) | patch 0150 |
| 94 | a queued role takes the specialization it needs, and learns that spec's kit | patch 0123 |
| 95 | how `mod-playerbots` gears its bots — analysed, nothing adopted | narrative (`docs/history/`) |
| 96 | the heal steps adopted into the compiled rotations (and the mod-playerbots strategy read) | characters SQL `2026_09_27_00`; patch 0128 |
| 97 | route selection respects the content's real level | patch 0124 |
| 98 | the give-up set survives a relog (`character_bot_route.giveups`) | patch 0130 |
| 99 | a spawn-less MONSTER objective credited by a scripted gameobject click (quest 26736) | patch 0125; world SQL `2026_09_27_01` |
| 100 | the fill matches a wait's era per bot (pool home era `Bot.ChromieTime.Expansion`): a bot seated for a human's wait is moved into the timeline covering the **target dungeon's** expansion just before its own `JoinLfg` and restored when it leaves; an explicit `.bots chromietime` is left alone. Every assignment erase carrying a restore record restores first | patches 0129, 0171 |
| 101 | a step whose targets the core resolves above the bot is refused | patch 0132 |
| 103 | a Zygor `click <gameobject>##<id>` step is walked to and used | patch 0131 |
| 104 | a quest item created by a spell rather than loot (the summoned caster) | world SQL `2026_09_27_02`; patch 0137 |
| 105 | the `no_starter` bucket triaged, its reachable cases fixed (and the ledger's own triage migration) | world SQL `2026_09_27_03`; characters SQL `2026_09_27_01` |
| 106 | the `step_kills_bot` rows measured as a pack-threat problem, not a level problem | narrative; items 107 / 126 |
| 107 | a losing fight is not started (the engagement gate) | patches 0134, 0136 |
| 108 | `prereq_missing` heads enumerated, classified and closed with proof | `dev-tools/quest-ledger/item112-*`; patch 0141 |
| 109 | the level guard sees a `collect` step's resolved target | patch 0138 |
| 110 | a step's walk is charged to a travel budget | patch 0139 |
| 112 | the `prereq_missing` cascade closed per chain head | `dev-tools/quest-ledger/item112-*` |
| 113 | `objective_no_credit` aged, then closed | `dev-tools/quest-ledger/item113-*` |
| 114 | the stealthed-target fix verified before promotion | slice `StealthFixVerify` |
| 115 | a bot is no longer routed into content above its level | patch 0124 |
| 116 | the series re-published to match the branch (it had drifted 31 commits) | `work.sh publish`; the patch-0162 publish commit |
| 117 | the two follow-ups item 114 opened | slice `InteractFixes` |
| 118 | a route the ledger records as killing bots is left, not just refused at selection | patches 0142, 0145 |
| 119 | the ledger's tail closed with proof | `dev-tools/quest-ledger/item119-*` |
| 120 | the `LootID = 0` family: the 287 fixable (item, quest) pairs | world SQL `2026_09_27_04` |
| 121 | item 112's residue triaged (the `needs_recheck` rows) | `dev-tools/quest-ledger/item121-*` |
| 122 | the ledger's own write path: three defects (the exempt prerequisite, the key, the silent accept) | patches 0146, 0147 |
| 123 | the live stack sees branch migrations (the `sql/` mount) after the crash-loop on a duplicate migration id | `docker-compose.yml`; patch 0147 |
| 124 | the route-leave is persisted (`character_bot_route.giveups`) | patch 0130 |
| 125 | a full quest log is swept before an accept (the two abandon sweeps) | patch 0148 |
| 126 | the residual deaths measured and both levers shipped (the engagement gate, the retreat) | patches 0149, 0167, 0168 |
| 127 | the LFG fills a human's group with no manual invites | patch 0151 |
| 128 | what level a viewer sees on instance creatures, and the guard verdict re-derived | world SQL `2026_09_27_06` |
| 129 | the LFG group lifecycle when a human leaves | patch 0151 |
| 131 | the assist's own-victim hypothesis **refuted**: the anchor-scoped resolution it describes was the pre-patch-0152 behaviour, reproduced in a slice and measured (a member dropped on a mob alone: 4 assist lines, every one "it is attacking the bot itself", 0 naming a party member, 4 solo deaths while three members stood 32 yd away idle); no code change | patch 0152; slice `assistgate` |
| 132 | the live pressure (one zone) triaged | world SQL `2026_09_27_07`; characters SQL `2026_09_27_07` |
| 133 | the assist fix verified on a human-anchored party | slice `AssistLiveVerify`; patch 0152 |
| 134 | `Leymor`'s binding data (the 3D arena boundary) | patch 0153 |
| 135 | a role-specced bot is armed: a spec's own weapon slots | patch 0154 |
| 136 | retention is per role, not per spec | patch 0154 |
| 137 | every bot is given four 38-slot bags, and the bag pass retries until the items fit | patches 0155, 0156, 0157 |
| 138 | `Telash Greywing`'s binding id | patch 0158 |
| 139 | the in-instance assist steps out of ground and front-arc hazards | patch 0159 |
| 140 | the Azure Vault's passive trash (the hidden infinite-stun spawn aura, and the faction) | world SQL `2026_09_27_08`, `2026_09_27_09` |
| 141 | the `Book of Translocation` prop teleports | world SQL `2026_09_27_09` |
| 142 | the Azure Vault swept as one audit (267-line inventory) | `docs/reference/azure-vault-audit.md` |
| 144 | the hazard detector sees area triggers | patch 0160 |
| 145 | the Azure Vault trash's missing casts | world SQL `2026_09_27_12` |
| 147 | the `stack.sh` readiness gate that could not read its own boot line | `stack.sh` |
| 148 | bots log out before the maps do (the shutdown crash) | patch 0161 |
| 150 | the death route's three levers (the retreat to a safe place, the blocked-line re-choice, no new fight while hurt) | patches 0167, 0168 |
| 151 | the quest log keeps only what the current route can use | patch 0163 |
| 152 | the fight's posture is the party role's | patch 0162 |
| 153 | the Azure Vault's untargetable props: the rune becomes a trap, `Errant Pages` an animation | world SQL `2026_09_27_13` |
| 154 | the Azure Vault's bosses drop loot | world SQL `2026_09_27_14` |
| 155 | a drop is scaled to the receiving player | patches 0165, 0166 |
| 156 | transmog: a character with no chosen outfit wears the default-equipped one | patch 0164 |
| 157 | the four remaining `Book of Translocation` props teleport | world SQL `2026_09_27_15` |
| 169 / 170 | the config drift closed: every `Bot.*` the code reads is documented in the dist and the live config | patches 0169, 0170 |
| 171 | the Polymorphic Rune is a **one-shot per spawn**: using it consumes that spawn (the cast removes it with a respawn timer), the ~1.5 s grace is anchored to the character's own entry, and `Errant Pages`/`Cosmetic Barrier Stalker` are untouched | world SQL `2026_09_29_00`; slice `runetrap` |
| 172 | a queued bot whose finder entry intersects no live wait is left (the forgotten fill bot that could wedge a wait), with a fill's own stand-in and the configured `Bot.Dungeon.DungeonId` party exempt | patch 0172 |
| 173 / 174 | a human wait creates bots for uncovered level/role slots, selecting a role-capable underrepresented class and the human's level/faction/era; creation is nonblocking, respects `Bot.AutoLogin.Max`, applies role spec and available role gear, then enters the ordinary fill path, which prefers distinct classes where eligible | patch 0173; slice `genfill` |
| 175 / 177 | persisted dungeon runs with no human are torn down before a new fill can inherit them, and bots stranded in an instance are returned home | patches 0176, 0182; slice `stalerun` |
| 176 | rogue poison selection retains the first usable lethal and the first usable non-lethal self-aura, rather than alternating poisons of the same class every GCD; this build has no per-weapon poison enchant | patches 0177, 0180; slice `roguepoison` |
| 178 | a bot that never chose a specialization takes a real **damage** spec, picking the class's least-represented damage spec (class default on a tie), and keeps it; the rotation, the compiled talent build and the autogear ruleset follow on their own | patch 0187; slice `specpolicy` |
| 179 | dungeon tanks peel attackers off healers first, then other members, taunt when threat belongs to a member, close to melee and do not throttle their own damage against healer threat | patches 0174, 0175; slice `tankaggro` |
| 178 | a role-specced bot selects the compiled Zygor leveling talent build for its spec and keeps it while it levels (37 of 38 specs / 3 035 ranks; a build is refused whole when it cannot be resolved) | patches 0178, 0179; `tools/talent-compiler/`; characters SQL `2026_09_28_00` |
| 192 | **an X-free client slice**: `--client-display sway` runs a headless **sway** compositor inside the client container (no X server) through `winewayland.drv`, so the agent gets pixels (`grim`, `wf-recorder`) and input (`wlrctl`, `dotool`) at 13 % of a core against Xvfb+X11's 110 % | `docker/Dockerfile.wowclient`; `stacks/compose.client-sway.yml`; `etc/sway/config.headless`; slice `wlprobe` |
| 193 | **a wait the pool cannot cover is served at the cap**: `BotPoolMgr` gained a *held* set (`SetBotHeld`/`IsBotHeld`, `MarkBotLoginIssued`) so a bot created for a wait is neither logged out for being past `Bot.AutoLogin.Max` nor login-duplicated, and the hold is released once the wait is served (the cap is the steady state again); `PlanGeneration` no longer refuses at the cap - it prints `to generate: <class> as <Role> …` plus a note instead of `generation blocked` - keeps the block only for a genuinely unservable slot, gained a `_generationGaveUp` mask so a created-but-unseated bot is not retried forever, and `SyncPoolHolds()` recomputes the held set from the wait-fill assignments each sweep. Verified end to end on the final binary: a tank-queued wait at `Max = 4` with 23 enabled creates the missing healer (`Created bot 'Evan' (Player-1-00000025) for the wait of 'Trailbot': class 11, level 30, as Healer, dungeon 2356, held online beyond Bot.AutoLogin.Max = 4 until this wait releases it.`), seats it, and the five-man resolves and teleports into map 2519. Residual: the hold-release -> beyond-cap logout step was not observed live | patch 0192; slice `lfgcap` |
| 194 | **the healer ladder reaches the runtime**: `HEALER_STEPS` re-imported into `bot_rotation` (549 -> 569 rows, `20 heal step(s) into 7 specialization(s)`), an enemy-target row for disc's Penance (it had none, so the default heal gate self-cast it 24/24), and the mistweaver/preservation ladders authored for the first time - the mistweaver one built to the spec's own usage from the Icy Veins 12.1 *Mistweaver Monk Healing Easy Mode* guidance (Life Cocoon <=35 %, Renewing Mist <=95 % with its own aura as the gate, Enveloping Mist <=70 %, Vivify <=60 %). **Verified in a real fight** (slice `slice-guide-steps`): `Bot 'Morlune' heals 'Everard' with rotation spell 139 (band 90%; it is the lowest-health member; 2 member(s) below the band; 'Everard' at 17%)` / `... with rotation spell 2061 (band 60%; ... 'Everard' at 56%)` / `... with rotation spell 17 (band 85%; ... 'Hadrian' at 75%)` | characters SQL `2026_09_27_00`, `2026_09_28_01`, `2026_09_29_00`, `2026_09_29_01`; `tools/rotation-compiler/compile_rotations.py` |
| 195 | **the hazard detector no longer makes the tank abandon its own victim**: `BotAI::UpdateCombatHazardAvoidance` now builds its candidate list, refuses a hazard whose escape would break the attack on the bot's current victim (a bot in melee must stay inside `GetMeleeRange`; one already at range must keep its current distance) and asks the next candidate instead of consuming the tick — the quest layer's walk-around is untouched. Reproduced first, then re-measured: **209** `steps out of ground hazard 'Irradiated Pillager'` + **209** `is clear of the hazard` against 21 casts for the tank → **1** step-out vs **2 977** `keeps attacking 'Irradiated Pillager' … the hazard is not left, the assist keeps the tick`, casts flowing | patch 0190; slice `dungeonguide` |
| 197 | **the LFG janitor decides on evidence it can recompute, and runs whatever `Bot.Dungeon.Enabled` says**: `CheckResurrectedLfgRuns` no longer asks `sLFGMgr->IsRestoredFromDB` (the mark `_LoadFromDB` inserts *after* its own `SetDungeon`, so a claim loaded at boot always carried it) but recomputes the case - every member a bot this process drives, finder state `DUNGEON`/`FINISHED_DUNGEON`, `BotDungeonMgr::IsDrivingGroup` kept as item 200's guard, no real-player *session* in the party, the `Bot.Dungeon.StuckSeconds` grace - and the whole `RestoredGroupsStore`/`IsRestoredFromDB` bookkeeping is deleted (clean cutover). A new throttled `BotLfgMgr::UpdateFinderJanitor()` calls the sweep **before** the `Bot.Dungeon.Enabled` gate: the reproducible stuck shape was the janitor sitting behind that gate, so with `Bot.Dungeon.Enabled = 0` a persisted run pinned its bots for ever (`grep -c "was restored from its persisted"` = 0, `in dungeon 3`, `Instance runs: 0`, rows intact). Verified: with `Enabled = 0` *and* with `Enabled = 1` the pinned run is torn down 60 s after boot (`... no real player session is in it ... Tearing the run down through the core` + `OnRemoveMember ... Reason: no real player session is in its run` x3 + `OnDisband`, rows 0/0/0, bots back to `none`), while a live five-bot self-queue run it drives is untouched for >3 minutes | patch 0195; slice `slice-lfgpersist` |
| 198 | **the all-bot self-queue no longer drafts bots the finder will refuse, and names the real gate**: `QueueParty`'s candidate filter now applies the finder's own lock map for the pinned dungeon (`LFGMgr::GetLockedDungeons` / `GetLFGDungeonEntry`, so a candidate the join would refuse is not drafted), the shortfall line counts the gates instead of blaming classes (`Only 0/5 bots could be seated for the dungeon 14 queue: the 0 bot(s) the finder accepts can declare 0 tank, 0 healer, 0 damage, and 8 of the 8 online bot(s) were passed over (0 outside its level band, 8 outside its era, 0 locked for another reason, 0 by the queue's own gates)`), and a refused join names the lock from the map. **This corrected the live diagnosis**: the era row fires first in `GetLockedDungeons`, so the Gnomeregan oscillation of 2026-09-29 was the **era** (a `df` pool against a Classic dungeon), not the band it was first attributed to; the band case is unreachable in this world data for this pool. Positive controls: 5/5 self-queue parties resolved and teleported on dungeon 2332 (Azure Vault normal) and 2356 (Neltharus) with zero join refusals | patch 0192; slice `lfgcap` |
| 200 | **a run this process drives is no longer torn down as an abandoned persisted one**: `BotLfgMgr::CheckResurrectedLfgRuns` now asks `BotDungeonMgr::IsDrivingGroup(gguid)` first and leaves a driven run alone - the all-bot self-queue forms its own run, a reused LFG-group guid can still carry a stale `IsRestoredFromDB` claim, and a party that pauses to gather stands still for longer than `Bot.Dungeon.StuckSeconds` without being abandoned at all. Live 2026-09-29: a healthy human-free Gnomeregan run was torn down **119 s in, mid-walk** (`The dungeon 14 run of group Party-0-000000000001 is a persisted LFG group whose run no real player is in: … 5 bot member(s) are parked on its map 90 (Trailbot) … Tearing the run down through the core`) and the Azure Vault run 60 s in, both at 0 pulls. After the fix the same run logs **0** `Tearing the run down`, lives past four minutes and completes its first guide step (`Bot 'Trailbot' finished guide step 0 ('objective') - the run moves to the next step the guide names`) | patch 0193 |
| 201 | **a guided dungeon run acts on the actionable step of its order, and never parks on one it cannot satisfy**: `IsActionableGuideStep` (a world coordinate or a `kill`) + `IsUncompletableGuideStep`; `CurrentGuideStep` scores a pointed row above a target-only kill and a kill that names its entry above one that does not; `talk`/`accept`/`turnin`/`tip` rows are never selected and are skipped as done with one logged line (`Bot 'Trailbot' skips guide step 1 ('talk' 'Murd Doc'): the run does not take the guide's quests ...`); `AdvanceGuide` only advances to an order carrying an actionable row and names the rows it steps over; the arrive-hold stays and the two cases it cannot cover are bounded by the new `Bot.Dungeon.GuideWalkTimeoutSeconds` (dist default 60, keyed on *progress* not elapsed time, so a long honest walk is not cut short). Verified: the party walks the guide's own points (`walks the party to guide step 1 ('objective', objective floor 1) at (-537.5, -66.9) - 218 yd to go`), skips the quest rows, gives up a blocked point with a reason, and reaches the fights - `pulling 'Irradiated Pillager' (entry 6329) ... pull 1 of the run`, `killed 'Irradiated Pillager' (entry 6329) in the dungeon run - kill 1 of the run`, `cleared the pack, moving to the next`, `looted ...`. Also fixed `BotGuideMgr::Load` logging the guide key *after* `std::move`, so every dungeon-guide key logged empty | patch 0194; slice `slice-guide-steps` |

## Numbers with no surviving record

Item numbers **85, 89, 93, 102, 111, 130, 146** appear in no file in this repository — they were
recorded only in session handoffs discarded before the archive existed. Numbers **158–168** are
patch numbers, not item numbers. The narrative archive is the only place a record could still be;
otherwise `docs/history/` and the `bots` branch log are the fallback.

## The artifacts, as a list

```bash
ls local_sql_fixes/cpp/patches/            # 189 patches, lexical order = apply order
git -C trinitycore log --oneline           # subjects; the item where a patch is item-scoped
ls local_sql_fixes/{world,characters}/     # 37 + 17 SQL files, each with its provenance header
local_sql_fixes/cpp/work.sh status         # branch / series / upstream drift
```
| 202 | **a `click` guide row with no resolvable object is skipped and logged, never walked and held**: `IsUncompletableGuideStep` now covers a `click` row whose `gameobject_id` is 0 (417 of the 780 compiled dungeon `click` rows are Zygor's informative buttons, `Click here to skip Bael'Gar \|confirm`; the compiler resolves the object where the world has it - 137 rows - and leaves the rest 0), and `IsActionableGuideStep` is that predicate plus "a world coordinate or a `kill`", so such a row is never selected and never arrival-held: `Bot 'Hadrian' skips guide step 1 ('click'): it names no object this world has, so the run cannot click it - the step is done as far as the run is concerned`. Verified live in Blackrock Depths: Detention Block (The Stockade's own guide has 0 click rows): 3 skips, `grep -c "walks the party to guide step [0-9]* ('click"` = 0 over 111 824 console lines, and the cursor walked only the neighbouring kill steps | patch 0196; slice `stockadechat` |
| 203 | **a guided dungeon run speaks the compiled guide into the party's chat**: the new `Bot.Dungeon.GuideChat` (dist default 1; chat only, the run's behaviour does not change with it) has the run's puller - the tank, the march anchor - say the step's own line from the new `characters.bot_guide_step.guide_text` (the guide's words with its directives stripped: `Press _I_ and queue for The Stockade or enter the dungeon with your group`, `kill Randolph Moloch`), and every tactic line said by the *first* member holding the role it is addressed to (`TANK`/`HEALER`/`DAMAGE`; a general or `EVERYONE` line goes to the tank) - one speaker per role, so three damage bots never echo the same tactic. `BotDungeonMgr::GuideChat` is the same `WorldPackets::Chat::Chat` + `Group::BroadcastPacket` broadcast `state goal` answers use, and every line is logged (`Bot 'Trailbot' (tank) says in the dungeon run's party chat (guide step 6, TANK,DAMAGE tactic): Interrupt Maddening Call as often as possible`). Verified live in The Stockade (slice `stockadechat`, 54 lines over two runs): every line went through the tank (that guide's only role tags are general x24 and `TANK,DAMAGE` x2, so the healer/damage speaker path could not be exercised by it), no line twice per run, no wrong-role speaker, and `.bots dungeon status` shows each addressed member holding only its own tips | patches 0196, 0197; slice `stockadechat` |
| 204 | **a dungeon guide kill row resolves its creature entry from the boss's name**: Zygor names a boss twice - `kill 1 Viscous Fallout##7079` (the entry the parser takes verbatim) and the outcome line `Defeat Viscous Fallout \|scenariogoal 24959`, which carries no id; for a summon-only event boss (Gnomeregan's `Grubbis`, 7361, no `world.creature` row) the id-bearing line does not exist at all. A NULL `npc_id` made the row un-killable (`BotDungeonMgr::GuideStepDone` kill-gates only through `run.GuideKilled` and `step.NpcId`), so the step was retired by the 25 s arrive-hold. `resolve_dungeon_npc_ids` fills it the way `resolve_click_object` fills a gameobject: a name exactly one `creature_template` entry carries is used directly (Grubbis 7361), a name several carry is decided by its spawn on the instance map (`Hogger`: 448 in Elwynn, 46254 in The Stockade), anything still ambiguous is left NULL and named in `coverage.txt` rather than guessed at. 258 rows resolved by spawn + 478 by a unique name; every Gnomeregan/Stockade boss kill row now carries an entry (7361, 7079, 6235, 6229, 7800; 46383, 46264, 46254) and a run credited a boss kill for the first time | `tools/guide-compiler/compile_guides.py`; characters SQL `2026_09_29_02`; slices `stockade`, `stockadechat` |
| 207 | **the holy-paladin healer heals**: the compiler carried a two-button paladin ladder (Flash of Light, Word of Glory) and no condition row for the spec's signature button, so Holy Shock stayed an unconditioned SBA step - a positive spell with no row falls to the self target, the live `Bot 'Hadrian' rotation cast spell 20473 on 'Hadrian'` symptom - and the spec healed no one. Authored to the spec's own 12.1 usage (`tools/rotation-compiler/compile_rotations.py`, `HEALER_STEPS[65]`): Lay on Hands 633 band 25 (emergency, in combat), Holy Shock 20473 band 85 (instant spot heal), Word of Glory 85673 band 60, Flash of Light 19750 band 70 (fast filler), Holy Light 82326 band 50 (efficient filler); **Beacon of Light deliberately not carried** (its correct target is the tank, which the picker can only prefer - a `target_aura_missing` row would churn it onto the next hurt DPS). Compiler: `injected 23 heal step(s) into 7 healer specialization(s)` (was 20), spec 65 rows 7 -> 11. Verified live in The Stockade: **35** `heals '…' with rotation spell …` lines on party members across 9 pulls (19750 x12, 20473 x20, 85673 x3; the tank 16, the lowest-health dps 19) with **4 deaths against the 46-death baseline** - and the run's truncating crash was `BotRotationMgr::UpdateBot`'s companion defect (item 208), not this ladder | `tools/rotation-compiler/compile_rotations.py`; characters SQL `2026_09_27_00`; slice `holyhealer` |
| 208 | **the healer's target gates read the picked member, not the enemy victim - the all-bot run's segfault**: `BotRotationMgr::UpdateBot`'s `if (gateTarget)` block dereferenced `victim` (`bot->GetVictim()`) for the target-side conditions while its own comment says the target is "the victim for a hostile step, the member the healer picked for a `PartyMember` one". Out of combat that `victim` is null, and every heal row carries a band, so the block reached `if (cond.TargetHpMax < 100 && victim->GetHealthPct() …)` with `victim == nullptr` → `SIGSEGV/SEGV_MAPERR`, gdb `r13=0`, `si_addr=0x9f0`, faulting instruction `mov 0x9f0(%r13),%rcx` at `BotRotationMgr::UpdateBot+4084` (`BotRotationMgr.cpp:1401`), the frame's step bytes reading `SpellId 20473 Holy Shock, Target 3 PartyMember, TargetHpMax 85`. Every all-bot run died ~2 min in, right as the first fight ended (and every boot crashed 19 s in while a run was resurrected); the 7 host cores from the observation slice (`+0xdf06a4`, `r13=0`) match the same instruction. **Pre-existing**: introduced by `074c97f6e1` (the in-instance party healer, item 96, 2026-09-27), not by the guide chat - `git show dd644a641a^:…BotRotationMgr.cpp` carries the line verbatim. Fix: read `GetAura`/`GetName`/`HasAura`/`IsCastingInterruptible(gateTarget, bot)`/`GetHealthPct` from `gateTarget` (identical for a hostile step). Verified: the rebuilt binary's call takes the `gateTarget` slot and its band gate loads through a null-checked base; a post-fix boot heals and does not crash, and the restart-with-a-run-in-flight repro no longer reproduces | patch 0198; slice `crashloop`; cores in `stacks/crashloop/logs/EVIDENCE-crashloop-rotation-null-deref.md` |
| 205 | **the run's completion handshake - credit, loot, leave the group, report**: `LFGMgr::FinishDungeon` flips every member to `FINISHED_DUNGEON` in the same tick as the final encounter's killing blow, and the run used to stand down in that tick (no credit, no loot, no departure; the party parked in the instance until the LFG janitor tore the claim down). `BotDungeonMgr` now runs an ending phase (`Run::Ending`, `EnterEnding`/`UpdateEnding`, `Bot.Dungeon.EndingSeconds` default 5): `UpdatePack` (credit/log/loot) runs before any state-driven close, the last pack is credited and looted, each member leaves the finder group, and the summary closes the books with a completion reason. Verified live (slice `combinedverify`: 3 runs, 45 min, no crash): `killed 'Hogger' (entry 46254) in the dungeon run - kill 4 of the run` one line after `the run … is *finished* - the finder declared the dungeon complete on its last encounter's killing blow`, then `cleared the pack …`, then five `left the dungeon run Party-0-000000000001 (the dungeon's final encounter is done and the finder declared the run finished - the party left the finder group and the instance)` and `instance run: 4 pull(s), 55 death(s) - group … map 34, 822 s, 5 creature(s) killed (the dungeon's final encounter is done and the finder declared the run finished - the party left the finder group and the instance); the party is out of the run`. **Residual: the instance exit itself (item 209), and the pack-scoped kill book (item 210).** No `looted` line appeared because The Stockade's creatures carry `LootId = 0` (item 154's zero-loot data, not this path) | patch 0199; slice `dungeonend`; verification in `combinedverify` |
