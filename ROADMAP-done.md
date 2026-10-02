# WoW: Midnight — bots: delivered items (index)

**Index only — one row per delivered roadmap item: a verbatim excerpt of what shipped, the artifact that
carries it, and a line pointer into the full row.** Item numbers are the ones
[`ROADMAP.md`](ROADMAP.md) (open work) and [`AGENTS.md`](AGENTS.md) (current state) use. The design, the
live evidence, the measurements and the traps behind these rows — the narrative that used to be this
file — are verbatim in
[`docs/history/roadmap-done-narrative.md`](docs/history/roadmap-done-narrative.md).

**Numbering.** A 2026-09-25 renumbering left some deliveries with two numbers, so both are shown
(`7 / 25`). Rows **11, 13–23, 30, 32, 33** come from the older `## Done` numbering, which the source
never restates as a current item number; every other row's number is stated in a heading or in the
item's own text. The numbers `ROADMAP.md` lists as open are always the current ones. An item listed in
both files is split across them — this file is the delivered half, `ROADMAP.md` the remainder — so
neither file is complete alone.

**Artifacts.** `patch NNNN` = a *frozen citation* into the retired numbering, resolved by
[`framework/patch-map.tsv`](framework/patch-map.tsv)
(`number`/`old_file`/`subject`/`old_sha`/`new_sha`/`note`; the subject is the authority for what a patch
did). The surviving artifact is the `bots` branch, published as the thin git bundle
[`framework/bots.bundle`](framework/bots.bundle) by `framework/work.sh publish` for distribution and
recovery — a release build takes the clone's committed `bots` branch, not the bundle. `world SQL` /
`characters SQL` = a file in
`local_sql_fixes/{world,characters}/`, applied by the worldserver's own updater. `slice NAME` = a
per-slice stack ([`docs/dev-stacks.md`](docs/dev-stacks.md)) whose branch was not necessarily promoted;
its record is in the narrative.

**Status.** `delivered` is the file's default; a row that carries its own marker keeps it, so a
*partial*, *deferred*, *no-go*, *recorded gap* or *refuted* outcome is never silently read as a
completion.

**Verbatim pointer.** Every `Ln` is a line in
[`docs/history/roadmap-done-verbatim-2026-09-30.md`](docs/history/roadmap-done-verbatim-2026-09-30.md) —
the byte-exact copy of the pre-compaction `ROADMAP-done.md` (sha256
`ffc74692f0261ebdf4850504a4fb6a1b42bc1d56fea08e65bb09afbefe25ee2a`). Excerpts are verbatim prefixes,
never paraphrases.

<!-- BEGIN roadmap:done (generated from roadmap/items.jsonl; edit the master, not this block) -->
| # | status | delivered (verbatim excerpt) | artifact | L |
|---|---|---|---|---|
| 1 / 26 | delivered | a running DoT is not re-applied every tick | patch 0037 | L25 |
| 2 / 40 | delivered | ClassCodex condition rows: the placement, situation, stack and timer halves (the codex'… | — | L26 |
| 3 / 27 | delivered | the M4 utility layer: one interrupt + one defensive injected into every spec of all 13… | patch 0038 | L27 |
| 4 / 38 | delivered | the `BotGearMgr` autogear runtime (Zygor weights per spec, validation, the core's own e… | patches 0041, 0054 | L28 |
| 5 / 35 | delivered | the travel executors | patches 0043, 0051, 0057, 0058, 0… | L29 |
| 6 / 31 | delivered | objective types: ITEM, GAMEOBJECT and TALKTO credited or collected; `CRITERIA_TREE` is… | patches 0046, 0047, 0048, 0055 | L30 |
| 7 / 25 | delivered | the quest-defect triage ledger `characters.bot_problematic_quests` | patch 0036 | L31 |
| 8 / 29 | delivered | the guide's item id carried in the compiled route (`bot_guide_step.item_id`, preferred… | patch 0040 | L32 |
| 9 / 39 | delivered | Victory Rush's kill gate | — | L33 |
| 10 / 34 / 41 | delivered | phase-aware targets: the phase-blocked class quantified into `target_phased`, and the b… | patches 0050, 0056 | L34 |
| 11 | delivered | the runtime `.bots` commands and per-bot game accounts (several bots online at once) | patches 0002, 0004, 0005 | L35 |
| 12 / 42 | delivered | Chromie Time: the DB2 store, `SetChromieTime` + the 10..69 band, `characters.chromieTim…` | — | L36 |
| 13 | delivered | bot goals + the questing controller (M1 route, then DB-driven Zygor routes) and the bot… | patches 0007–0010 | L37 |
| 14 | delivered | looting + the simulated vendor sale | patch 0011 | L38 |
| 15 | delivered | ground-effect avoidance while questing | patch 0012 | L39 |
| 16 | delivered | class ability rotations: the SBA lists compiled into `bot_rotation`, `BotRotationMgr`,… | patches 0013, 0014; characters SQ… | L40 |
| 17 | delivered | default gates for a rotation step with no condition row (no re-cast while its own aura… | patch 0022 | L41 |
| 18 | delivered | item objectives (M3) resolve their drop source and are hunted | patches 0027, 0029, 0030 | L42 |
| 19 | delivered | the route pre-filter (`SkipSatisfiedSteps`) | patch 0033 | L43 |
| 20 | delivered | the persisted route cursor `characters.character_bot_route` | patch 0034 | L44 |
| 21 | delivered | the persisted bot roster `characters.character_bot_roster` | patch 0035 | L45 |
| 22 | delivered | the auto-login pool and the relogin-on-disconnect reconcile (`BotPoolMgr`) | patch 0035 | L46 |
| 23 | delivered | packaging: the out-of-tree series, the `bots` branch workflow and `framework/work.sh publish` | patches 0001–0189 (the series) | L47 |
| 24 | delivered | the roadmap split out of `AGENTS.md` | this file + `ROADMAP.md` | L48 |
| 28 | delivered | `.bots problems` | patch 0039 | L49 |
| 30 | delivered | the NokrebCore repack mined: per-file portability verdicts and the config/feature diff | deleted 2026-09-29 (a prebuilt Wi… | L50 |
| 32 | delivered | the rotation-skip log throttle (one line per bot+spell) and the idle pool bot's derived… | patches 0044, 0045 | L51 |
| 33 | delivered | map-aware route selection (the stranded bots) | patch 0049 | L52 |
| 36 | delivered | the bot transport helper (`.bots teleport` / `position` / `save`) and the synthetic tel… | patch 0053 | L53 |
| 37 | delivered | gameobject quest givers and enders | patch 0052 | L54 |
| 43 | delivered | sell what the gear advisor does not wear (`BotLootMgr::SellSurplus`) | patch 0062 | L55 |
| 44 | delivered | every compiled guide is a selectable route (band-driven candidates) | patch 0064 | L56 |
| 45 | delivered | per-viewer creature level scaling (retail semantics) | patch 0073 | L57 |
| 46 | delivered | quest 26209's spawn-less MONSTER objectives credited by the homeless NPCs' 2-copper gos… | world SQL `2026_09_26_02`; patch… | L58 |
| 47 | delivered | the auto-push weekly 55660 (the `AUTO_PUSH` flag, plus the rows it had already written) | world SQL `2026_09_26_09`; charac… | L59 |
| 48 | delivered | `quest_declined`: a structural decline is not a defect, and is skipped as a unit | patch 0067 | L60 |
| 49 | delivered | Dungeon Finder for bots: the queue slice, the derived role→spec, and the fill of a wait… | patches 0080, 0091, 0123; world S… | L61 |
| 50 | delivered | a declined prerequisite's successors are skipped too | patch 0068 | L62 |
| 51 | delivered | `dev-tools/wowdb2` and the `wow_db2` oh-my-pi tool | `dev-tools/wowdb2/` | L63 |
| 52 | delivered | the LFG random pool restored, with the lock-map guard it needs | patch 0075 | L64 |
| 53 | delivered | the Voidspark mine (a full LFG/dungeon bot system, read for design) | — | L65 |
| 54 | delivered | item-sourced quests (accept from an item, hunt the item) | patch 0077 | L66 |
| 55 | delivered | the stefalwow `FollowshipBots` mine | `third-party-cores/stefalwow/` (g… | L67 |
| 56 | delivered | the ledger's write path, gate naming, row kind and the auto-push guard | patch 0074 | L68 |
| 57 | delivered | the collapsed / near-coincident spline fix | patch 0076 | L69 |
| 58 | delivered | per-slice stacks (`stack.sh`, `dev-loop.sh --stack`, `framework/work.sh integrate / promote`) | — | L70 |
| 58 (build loop) | delivered | the compile loop is PCH-reproducible, the shared cache sized and the jobs budgeted (dec… | — | L71 |
| 190 | delivered | the client slice: a slice runs a real headless client on its own server (Xvfb 1280x720,… | — | L72 |
| 59 | delivered | quest reward selection by Zygor's rule (upgrade, else the biggest sell), with the reaso… | patch 0082 | L73 |
| 60 | delivered | the reward goes to the quest's own ender, never a stale `LastInteractNpcId` | patch 0079 | L74 |
| 61 | delivered | the ledger's `Decision` column and `.bots problems decide` | patch 0078 | L75 |
| 62 | delivered | the controller half of an unobtainable quest item (a `use` step's quest is the item's q… | patch 0105 | L76 |
| 63 | delivered | the Trader's Gilded Brutosaur's vehicle, seats, passengers and npcflags | world SQL `2026_09_26_03` | L77 |
| 64 | delivered | a refused LFG teleport names what it observed and rolls a bot out of the group | patches 0098, 0099 | L78 |
| 65 | delivered | the passenger-mount recipe applied (mammoth, yak, brutosaur seat their vendors and desp… | world SQL `2026_09_26_05` | L79 |
| 66 | delivered | a worldserver shutdown with bots in the world asserts in `Object.h:411 GetMap` | patch 0161; slice `slice-item66` | L80 |
| 67 | delivered | Chromie Time's confirmation packets reach the client, and the selection casts both the… | patches 0084, 0085, 0087, 0090, 0… | L81 |
| 68 | delivered | the LFG era mask: the finder refuses a member whose timeline does not cover the dungeon… | patches 0075, 0129 | L82 |
| 70 | delivered | the `wowdb2` localized-string offset fix, with a test that fails against the pre-fix re… | — | L83 |
| 71 | delivered | a Chromie Time selection hands over the era's intro quest, and cleans up the other eras… | — | L84 |
| 72 | delivered | `prereq_missing` mechanics: a coordinate-less guide step walks to its giver/ender's nea… | patches 0086, 0092, 0094; world S… | L85 |
| 73 | delivered | the controller's ten function-static caches each got a mutex (a real data race: maps up… | patch 0096 | L86 |
| 74 | delivered | the Group Finder list: the read half | patch 0104 | L87 |
| 75 | delivered | a prerequisite may not narrow a quest's own declared availability | patches 0092, 0094 | L88 |
| 76 | delivered | a fill's bots are not stranded when its wait ends | patch 0102 | L89 |
| 77 | delivered | a kill step with no creature of its own hunts the item source | patch 0097 | L90 |
| 78 | delivered | a weapon imbue is gated by its weapon enchant, so it stops re-casting every GCD | patch 0106 | L91 |
| 79 | delivered | a route is loaded for the bot's own faction copy only | patch 0103 | L92 |
| 80 | delivered | the group fill's party and human-role resolution | patch 0107 (superseded) | L93 |
| 81 | delivered | the fill release no longer dissolves the party it just completed | patch 0109 | L94 |
| 82 | delivered | a bot inside an instance holds its route and follows its human | patch 0108 | L95 |
| 83 | delivered | a give-up no longer burns the next quest's first step | patch 0110 | L96 |
| 86 | delivered | a guide step without a coordinate walks to its giver/ender's nearest spawn | patch 0086 | L97 |
| 87 | delivered | an in-instance party follower assists the party it follows | patch 0120 | L98 |
| 88 | delivered | the proposal popup draws the role the server sends: `SMSG_LFG_PROPOSAL_UPDATE`'s three… | patch 0189; slice `wlprobe` | L99 |
| 90 | delivered | dying at a step counts, so a death loop ends | patch 0119 | L100 |
| 91 | delivered | a party's role check answers with the role the party needs | patch 0121 | L101 |
| 92 | delivered | the stuck LFG dungeon claim is cleared (the `lfg_data` resurrection at boot) | patch 0150 | L102 |
| 94 | delivered | a queued role takes the specialization it needs, and learns that spec's kit | patch 0123 | L103 |
| 95 | delivered | how `mod-playerbots` gears its bots | narrative (`docs/history/`) | L104 |
| 96 | delivered | the heal steps adopted into the compiled rotations (and the mod-playerbots strategy rea… | characters SQL `2026_09_27_00`; p… | L105 |
| 97 | delivered | route selection respects the content's real level | patch 0124 | L106 |
| 98 | delivered | the give-up set survives a relog (`character_bot_route.giveups`) | patch 0130 | L107 |
| 99 | delivered | a spawn-less MONSTER objective credited by a scripted gameobject click (quest 26736) | — | L108 |
| 100 | delivered | the fill matches a wait's era per bot (pool home era `Bot.ChromieTime.Expansion`): a bo… | patches 0129, 0171 | L109 |
| 101 | delivered | a step whose targets the core resolves above the bot is refused | patch 0132 | L110 |
| 103 | delivered | a Zygor `click <gameobject>##<id>` step is walked to and used | patch 0131 | L111 |
| 104 | delivered | a quest item created by a spell rather than loot (the summoned caster) | world SQL `2026_09_27_02`; patch… | L112 |
| 105 | delivered | the `no_starter` bucket triaged, its reachable cases fixed (and the ledger's own triage… | world SQL `2026_09_27_03`; charac… | L113 |
| 106 | delivered | the `step_kills_bot` rows measured as a pack-threat problem, not a level problem | narrative; items 107 / 126 | L114 |
| 107 | delivered | a losing fight is not started (the engagement gate) | patches 0134, 0136 | L115 |
| 108 | delivered | `prereq_missing` heads enumerated, classified and closed with proof | — | L116 |
| 109 | delivered | the level guard sees a `collect` step's resolved target | patch 0138 | L117 |
| 110 | delivered | a step's walk is charged to a travel budget | patch 0139 | L118 |
| 112 | delivered | the `prereq_missing` cascade closed per chain head | `dev-tools/quest-ledger/item112-*` | L119 |
| 113 | delivered | `objective_no_credit` aged, then closed | `dev-tools/quest-ledger/item113-*` | L120 |
| 114 | delivered | the stealthed-target fix verified before promotion | slice `StealthFixVerify` | L121 |
| 115 | delivered | a bot is no longer routed into content above its level | patch 0124 | L122 |
| 116 | delivered | the series re-published to match the branch (it had drifted 31 commits) | `framework/work.sh publish`; the patch-0162… | L123 |
| 117 | delivered | the two follow-ups item 114 opened | slice `InteractFixes` | L124 |
| 118 | delivered | a route the ledger records as killing bots is left, not just refused at selection | patches 0142, 0145 | L125 |
| 119 | delivered | the ledger's tail closed with proof | `dev-tools/quest-ledger/item119-*` | L126 |
| 120 | delivered | the `LootID = 0` family: the 287 fixable (item, quest) pairs | world SQL `2026_09_27_04` | L127 |
| 121 | delivered | item 112's residue triaged (the `needs_recheck` rows) | `dev-tools/quest-ledger/item121-*` | L128 |
| 122 | delivered | the ledger's own write path: three defects (the exempt prerequisite, the key, the silen… | patches 0146, 0147 | L129 |
| 123 | delivered | the live stack sees branch migrations (the `sql/` mount) after the crash-loop on a dupl… | `docker-compose.yml`; patch 0147 | L130 |
| 124 | delivered | the route-leave is persisted (`character_bot_route.giveups`) | patch 0130 | L131 |
| 125 | delivered | a full quest log is swept before an accept (the two abandon sweeps) | patch 0148 | L132 |
| 126 | delivered | the residual deaths measured and both levers shipped (the engagement gate, the retreat) | patches 0149, 0167, 0168 | L133 |
| 127 | delivered | the LFG fills a human's group with no manual invites | patch 0151 | L134 |
| 128 | delivered | what level a viewer sees on instance creatures, and the guard verdict re-derived | world SQL `2026_09_27_06` | L135 |
| 129 | delivered | the LFG group lifecycle when a human leaves | patch 0151 | L136 |
| 131 | delivered | the assist's own-victim hypothesis refuted: the anchor-scoped resolution it describes w… | patch 0152; slice `assistgate` | L137 |
| 132 | delivered | the live pressure (one zone) triaged | world SQL `2026_09_27_07`; charac… | L138 |
| 133 | delivered | the assist fix verified on a human-anchored party | slice `AssistLiveVerify`; patch 0… | L139 |
| 134 | delivered | `Leymor`'s binding data (the 3D arena boundary) | patch 0153 | L140 |
| 135 | delivered | a role-specced bot is armed: a spec's own weapon slots | patch 0154 | L141 |
| 136 | delivered | retention is per role, not per spec | patch 0154 | L142 |
| 137 | delivered | every bot is given four 38-slot bags, and the bag pass retries until the items fit | patches 0155, 0156, 0157 | L143 |
| 138 | delivered | `Telash Greywing`'s binding id | patch 0158 | L144 |
| 139 | delivered | the in-instance assist steps out of ground and front-arc hazards | patch 0159 | L145 |
| 140 | delivered | the Azure Vault's passive trash (the hidden infinite-stun spawn aura, and the faction) | — | L146 |
| 141 | delivered | the `Book of Translocation` prop teleports | world SQL `2026_09_27_09` | L147 |
| 142 | delivered | the Azure Vault swept as one audit (267-line inventory) | — | L148 |
| 144 | delivered | the hazard detector sees area triggers | patch 0160 | L149 |
| 145 | delivered | the Azure Vault trash's missing casts | world SQL `2026_09_27_12` | L150 |
| 147 | delivered | the `stack.sh` readiness gate that could not read its own boot line | `stack.sh` | L151 |
| 148 | delivered | bots log out before the maps do (the shutdown crash) | patch 0161 | L152 |
| 150 | delivered | the death route's three levers (the retreat to a safe place, the blocked-line re-choice… | patches 0167, 0168 | L153 |
| 151 | delivered | the quest log keeps only what the current route can use | patch 0163 | L154 |
| 152 | delivered | the fight's posture is the party role's | patch 0162 | L155 |
| 153 | delivered | the Azure Vault's untargetable props: the rune becomes a trap, `Errant Pages` an animat… | world SQL `2026_09_27_13` | L156 |
| 154 | delivered | the Azure Vault's bosses drop loot | world SQL `2026_09_27_14` | L157 |
| 155 | delivered | a drop is scaled to the receiving player | patches 0165, 0166 | L158 |
| 156 | delivered | transmog: a character with no chosen outfit wears the default-equipped one | patch 0164 | L159 |
| 157 | delivered | the four remaining `Book of Translocation` props teleport | world SQL `2026_09_27_15` | L160 |
| 169 / 170 | delivered | the config drift closed: every `Bot.*` the code reads is documented in the dist and the… | patches 0169, 0170 | L161 |
| 171 | delivered | the Polymorphic Rune is a one-shot per spawn: using it consumes that spawn (the cast re… | world SQL `2026_09_29_00`; slice… | L162 |
| 172 | delivered | a queued bot whose finder entry intersects no live wait is left (the forgotten fill bot… | patch 0172 | L163 |
| 173 / 174 | delivered | a human wait creates bots for uncovered level/role slots, selecting a role-capable unde… | patch 0173; slice `genfill` | L164 |
| 175 / 177 | delivered | persisted dungeon runs with no human are torn down before a new fill can inherit them,… | — | L165 |
| 176 | delivered | rogue poison selection retains the first usable lethal and the first usable non-lethal… | — | L166 |
| 178 | delivered | a bot that never chose a specialization takes a real damage spec, picking the class's l… | patch 0187; slice `specpolicy` | L167 |
| 179 | delivered | dungeon tanks peel attackers off healers first, then other members, taunt when threat b… | — | L168 |
| 178 | delivered | a role-specced bot selects the compiled Zygor leveling talent build for its spec and ke… | — | L169 |
| 192 | delivered | an X-free client slice: `--client-display sway` runs a headless sway compositor inside… | — | L170 |
| 193 | delivered | a wait the pool cannot cover is served at the cap: `BotPoolMgr` gained a *held* set (`S…` | patch 0192; slice `lfgcap` | L171 |
| 194 | delivered | the healer ladder reaches the runtime: `HEALER_STEPS` re-imported into `bot_rotation` (… | — | L172 |
| 195 | delivered | the hazard detector no longer makes the tank abandon its own victim: `BotAI::UpdateComb…` | patch 0190; slice `dungeonguide` | L173 |
| 197 | delivered | the LFG janitor decides on evidence it can recompute, and runs whatever `Bot.Dungeon.En…` | — | L174 |
| 198 | delivered | the all-bot self-queue no longer drafts bots the finder will refuse, and names the real… | patch 0192; slice `lfgcap` | L175 |
| 200 | delivered | a run this process drives is no longer torn down as an abandoned persisted one: `BotLfg…` | patch 0193 | L176 |
| 201 | delivered | a guided dungeon run acts on the actionable step of its order, and never parks on one i… | — | L177 |
| 202 | delivered | a `click` guide row with no resolvable object is skipped and logged, never walked and h… | — | L194 |
| 203 | delivered | a guided dungeon run speaks the compiled guide into the party's chat: the new `Bot.Dung…` | — | L195 |
| 204 | delivered | a dungeon guide kill row resolves its creature entry from the boss's name: Zygor names… | — | L196 |
| 207 | delivered | the holy-paladin healer heals: the compiler carried a two-button paladin ladder (Flash… | — | L197 |
| 208 | delivered | the healer's target gates read the picked member, not the enemy victim | patch 0198; slice `crashloop`; co… | L198 |
| 205 | delivered | the run's completion handshake | patch 0199; slice `dungeonend`; v… | L199 |
| 209 | delivered | leaving the finder group is leaving the instance (the item was open; delivered by 0201… | — | L201 |
| 212 | delivered | the dungeon pack cap defaults to 5 (was 3): `BOT_DUNGEON_MAX_PACK` + `worldserver.conf.…` | patch 0200 | L202 |
| 213 | delivered | never start a teleport while one is pending (the teardown abort): the first version of… | — | L203 |
| 214 | delivered | a ranged stand-off the enemy walked inside is re-issued: a chase generator owns the mov… | — | L204 |
| 215 | delivered | the puller waits out a member's corpse recovery: `SyncRun` records the death transition… | — | L205 |
| 216 | delivered | the tank's threat discipline | — | L206 |
| 217 | delivered | the threat ceiling's reference is the enemy's top threat | patches 0205, 0206, 0207; slices… | L207 |
| 220 | delivered | the LFG fill's offline-pool reuse and the send-time proposal hook (roadmap item 220(a))… | — | L208 |
| 149 | delivered | follower dungeons / creature-follower party AI: no-go (decision, not a delivery) | — | L209 |
| 126 | closed v | the residual solo deaths: closed as measured | patches 0149/0167/0168 (the mecha… | L210 |
| 69 | delivered | the Dragon Isles instances' empty spawns: recorded gap, not work | the measurement in the item's row | L211 |
| 143 | delivered | Ruby Life Pools' boss AIs: deferred (authoring from the wowhead strategy page, not a po… | — | L212 |
| 74 | delivered | the Group Finder listing half: deferred, with the user's refinement | patch 0104 (the read half) | L213 |
| 53 | delivered | the mine analyses' remaining candidates closed/deferred by decision: Eluna no-go (31k l… | — | L214 |
| 218 | delivered | the wipe cascade's delivered half (roadmap item 218): `0210` R4's revive-away-from-camp… | — | L215 |
| 225 | delivered | `LootID` assignment (item 120's decided work, roadmap item 225): `2026_09_29_60_world_l…` | world SQL `2026_09_29_60` | L216 |
| 154 | delivered | the modern bosses' quest-item loot (roadmap item 154): nine per-dungeon files (Ruby Lif… | — | L217 |
| 224 | delivered | the offline nav-link validator (roadmap item 224, decision r15's report-mode-first half… | `dev-tools/nav-links/`; the task'… | L218 |
| 2 | delivered | the proc stream, all four stages (roadmap item 2, decisions r20/r23): A+B the elemental… | patches 0216, 0217, 0232, 0233, 0… | L219 |
| 228 | delivered | the heal guard + the holy-paladin ladder rows (roadmap item 228, decision r16; item 207… | — | L220 |
| 230 | delivered | the `Cosmetic Barrier Stalker` (196211) made truly cosmetic (roadmap item 230, decision… | — | L221 |
| 231 | delivered | the dead `Bot.Heal.Enabled` switch is wired (roadmap item 231, decision r17): the in-in… | — | L222 |
| 234 (first half) | delivered | the modern/delve Dungeon Finder entrances (roadmap item 234, round E's answer): 75 dung… | — | L223 |
| 246 | delivered | a capped point path is kept, not discarded (item 246, slice `pathbudget246`): `BuildPoi…` | patch 0244; slice `pathbudget246`… | L224 |
| 247 | delivered | bots resurrect a dead groupmate, in and out of combat, and answer the request themselve… | — | L225 |
| 248 | delivered | dungeon-guide zone coordinates resolve through the guide's own instance map, and the pr… | — | L226 |
| 249 | delivered | a dungeon run never walks to a guide step outside its own instance (item 249, slice `gu…` | — | L227 |
| 221 | delivered | the strategy seam over the rotation tables, and the tank A/B it exists for (patch 0215… | — | L228 |
| 254 | delivered | client input isolation: the slice's keys reach the game without a kernel device (root-r… | — | L229 |
| 226 | delivered | the density-paced pull over both paths (item 226, slice `pull226`, patch 0253): `BotDun…` | — | L230 |
| 227 | delivered | the bounded gather hold (item 227, slice `pull226`, patch 0253): `Bot.Dungeon.GatherTim…` | — | L231 |
| 221 (metrics) | delivered | the gated damage/threat metrics logger (patches 0255-0257, slice `combatmetrics`, evide… | — | L232 |
| 256 | delivered | the human-visible demo run: Amelia (test account) as damage in Stormwind Stockade with… | — | L233 |
| 252 | delivered | the guide compiler drops the guide's human-facing sentences (root-tree tooling: `tools/…` | — | L234 |
| 265 | delivered | an LFG teleport joins the instance of the member it is sent to (patch 0260, slice `anch…` | — | L235 |
| 250 | delivered | a guide route must fit the bot's class *and* its level band (patch 0262, slice `routefi…` | — | L236 |
| 251 | delivered | a corpse waits only while a resurrection is actually possible (patches 0263 + 0264 | — | L237 |
| 232 | delivered | the heal swap policy | — | L238 |
| 235 | delivered | leaving an instance group lands the human | — | L239 |
| 236 | delivered | a re-queued run carries its own dungeon set, and the proposal completes (branch `slice/…` | — | L240 |
| 261 | delivered | the human leash (patches 0280-0287; branch `slice/leashverify @ 205f854737`, evidence `…` | — | L241 |
| 263 | delivered | the entry settle (patches 0280-0287; same branch and evidence): the gate ran in both li… | — | L242 |
| 267 | delivered | the rotation DSL: format, C++ parser/evaluator, and the cutover to one loader (patches… | — | L243 |
| 268 | delivered | the rotation DSL's *name* and *arity* checks (patches 0294/0295; branches `slice/rotati…` | — | L244 |
| 269 | delivered | the last two hard-coded combat spell tables, and the DSL's first derived-spell token (p… | — | L245 |
| 300 | delivered | the patch series is replaced by a branch published as a thin git bundle, because the nu… | — | L246 |
| 301 | delivered | the retired numbering is frozen rather than rewritten, and resolves through one table (… | — | L247 |
| 304 | delivered | the branch history loses its add-then-remove churn, net-zero by construction (branch re… | `bots` `5fe36f9f6ae8` (308 commit… | L248 |
| 302 | delivered | the tree keeps the conclusion of every evidence set and the raw windows leave it (branc… | — | L249 |
| 303 | delivered | the framework stops owning upstream files, in the three places it actually did (branch… | — | L250 |
| 311 | delivered | the ccache's durability was probed, not guessed (root-tree tooling: `docker/Dockerfile.…` | `docker/Dockerfile.trinitycore`;… | L251 |
| 318 | delivered | the build-tooling audit's applied half (2026-10-01, root-tree tooling + config, no framework patch; two rounds of answers — ledger `local://dockerfiles-audit-decisions.md`): four framework tools merged into **one** `wow_framework` (`op=<concern>.<verb>`; implementations kept one-per-subsystem under `.omp/tools/lib/framework/`, which is not a discovery location so they gained no second catalogue entry; every doc/skill/config mention swept — 24 of them — and `framework/lib/guards.mjs` untouched, so the affordance boundary is one statement again instead of four); a new `wow_isolate` (a `git worktree` of this repo at `.omp/worktrees/<slug>` — 30 ms / 13 MB / 355 tracked files — for a worker that must not touch the shared checkout, since omp's `isolated: true` walks ~165 GB of ignored trees); `.omp/hooks/pre/stack-reaper.ts` reaps >2 h stacks at session start (the hand rule alone lost 32 % of the 2026-09-29..10-01 slices); `dev-loop.sh` builds the missing builder image itself; `docker/Dockerfile.wowclient`'s three `apt-get update` passes became one (rebuilt in 39 s). Measured, no change: the build context is 1.32 GB and 95 % of it is `trinitycore/.git` (**1.9 s cold / 0.0–0.1 s warm** — the transport is not the cost; a warm rebuild is 2.2 s / `build-action=incremental` / 0 compile units); mold links the worldserver in **0.116 s** against lld's **0.178 s** (~60 ms, ≈1 % of a 16.6 s cycle) so **lld stays**; and `--no-framework` stays too — its `.dockerignore` + `context-excludes.txt` + skip-worktree machinery is not dead code (a vanilla build stages `origin/master`, which still carries `sql/old`: 20,224 files / 4.2 GB) | `.omp/tools/wow_framework.ts`, `.omp/tools/lib/framework/*`, `.omp/tools/wow_isolate.ts`, `.omp/hooks/pre/stack-reaper.ts`, `dev-loop.sh`, `docker/Dockerfile.wowclient`, `docs/build-tooling.md`, `.dockerignore`, `AGENTS.md` | — |
| 318 (runtime trees) | delivered | **the open residual of item 318** (2026-10-01, root-tree tooling; no framework patch): the ~285 GB of ignored runtime trees (`client/` 128 GB, `stacks/client-template/` 128 GB, `data/` 29 GB, `mysql/`, `tdb/`, `logs/`, `stacks/{active,db-template}`) moved *out* of the checkout behind **absolute symlinks** into `/home/accoleon/wowmidnight-runtime/` — a same-filesystem rename, so no byte was copied and the running containers kept their bind mounts (a mount holds the inode, not the name; the next container create resolves the link, so **no restart**). `tools/stack/runtime-relocate.sh --check\|--apply\|--undo` performs and reverses it (refuses to run while a stack is up; asserts every move kept the moved tree's **own** inode); `tools/stack/runtime-trees.sh` gives `runtime_root`/`runtime_dir` to `stack.sh` + `update-tdb.sh` so a *replacement* of a whole tree targets the real path instead of replacing the link. **The trajectory that proved it also produced the incident**: the first apply copied `stacks/db-template/mysql` (GNU `cp -a` copies a symlink and `--reflink=always` still prints the success line), so the slice and the live stack shared one `ibdata1` — InnoDB `Page … log sequence number … is in the future!`, the live mysqld gone, the worldserver's `Lost connection to MySQL server`, every bot frozen — recovered with `FLUSH TABLES` before shutdown + a restart (`mysqlcheck` OK, 227633 `creature_template` unchanged, no data loss), after which the slice's clone was verified independent. Copier fix at both call sites (host + root helper): **`cp -RH --preserve=all --reflink=always`** — proven by a probe (`-a` → SYMLINK; `-RH` → REALDIR with the inner link kept) and by a `wow_slice` acceptance run (`stack.sh new` → datadir inode 53576251 ≠ live 53569940, same device, 30 MiB gained, DB booted with 227633 templates; reap left no directory, worktree, branch or container). Three traps recorded in `docs/traps.md`; `git clean -xdn` fell from walking 285 GB to **0.027 s**. | `tools/stack/runtime-relocate.sh`, `tools/stack/runtime-trees.sh`, `stack.sh`, `update-tdb.sh`, `docs/dev-stacks.md`, `docs/traps.md`, `AGENTS.md` | — |
| 319 | delivered | **the tooling/token audit's applied half** (2026-10-01, root-tree tooling + config, no framework patch; the digest round answered 5/5): a new **`wow_live`** tool, because the live stack was the only surface with no tool — measured over the 3,887 main-session bash calls of 2026-09-29..10-01: **335** live-DB `docker exec wowmidnight-db mysql … 2>&1 \| grep -v Warning`, **173** `logs/worldserver/Server.log` reads, **54** `docker attach` console calls (each re-inventing the per-session `q()`/`tc()` shell helpers inside the same command), **26** `docker logs` ≈ **15%** of that session's bash. Ops `db \| console \| logs \| ready`: `console` is refused from a subagent session through the same `subagent_guard` signal that guards `integrate`/`promote` (a console line mutates live game state and logs every live bot out), while `db \| logs \| ready` stay open because subagents already read the live DB by hand (**357** such calls in the same window) and refusing them only pushes that traffic back into bash; `ready` is `tools/stack/readiness.sh`'s `wait_for_marker` rather than a fourth poll loop. Verified against the live stack in a fresh `omp -p` process: `ready (boot line, 0s)` · `online 23` with **no** mysql warning line · frame-stripped `server info` banner. **`.omp/tools/lib/observe.ts`** holds the pty console idiom, the whole-file log scan and the two output cleanups as ONE implementation shared by `wow_stack` and `wow_live` (direct `bun` smoke: tail/head/count, a no-match count printing `0`, one count per top-level alternative, console `server info` in 1.51 s against the live container vs the 10.0 s median of the naive `timeout` shape; and a fresh-process `wow_slice` run on slice `toolsmoke` proved the refactored call sites end to end — `server info`, a two-statement `op=db` with **no** warning line, a whole-file `op=logs` grep — then reaped it); `wow_stack op=db` stops carrying mysql's password warning (**818 of the 851** recorded results did, 68 chars each) and its `query` documents multi-statement and cross-database SQL; `noise-guard` resolves path args against a leading `cd <dir> &&` — **7 of the 229** recorded scope-blocks were that shape (e.g. `cd trinitycore/src/server && grep -rn pat game/Entities/ --include=*.cpp`), verified by driving the hook directly over 19 cases (6 newly allowed, 6 still blocked, 7 unchanged; the first cut's "15" came from a loose heuristic and is corrected here); `edit.mode: apply_patch` set and measured (one call, two files, three hunks, exact — and the flip took effect in the *running* session, unlike the tool modules); the `wow-patch-review` skill is the review gate the record lacked (`reviewer` spawned **4** times across 395 recorded spawns) | `.omp/tools/wow_live.ts`, `.omp/tools/lib/observe.ts`, `.omp/tools/lib/subagent_guard.ts`, `.omp/tools/wow_stack.ts`, `.omp/hooks/pre/noise-guard.ts`, `.omp/config.yml`, `.omp/skills/wow-patch-review/SKILL.md` | — |
| 320 | delivered | **the `RoleplayCore-12.1-ulatek` engine-fix mine** (2026-10-01, branch `slice/slice-rpcengine320b` @ `5bfa17a3d6`, replayed onto `bots` @ `012e8296ec`, bundle published): six standalone fixes ported off the Korean fork's pre-port baseline (`third-party-cores/RoleplayCore-12.1-ulatek`, `77d44b53` vs `4444bb04`), with the four clean-apply files byte-identical to the reference's post-port blobs — `AsyncAcceptor.h`'s accept/close shutdown race (64 lines: `shared_ptr<AcceptState>{mutex,Closed}` replaces `atomic<bool> _closed`, the accept is issued on the listener executor and the handle `release()`d into a worker-context socket), the `TraitHandler` `UnspentTalentPoints` retry, the `EventMap` `uint32` overloads, `ScriptedAI::DoMeleeAttackIfReady()`, the scenery gate (`Creature::IsFeigningDeath`/`HasInvisibleModel`/`CanMelee`/`CanStartAttack` + `AggressorAI::CanAIAttack`), and the RoleplayCore-inherited `ScriptMgr::OnPlayerUpdate` + `PlayerScript::OnUpdate` + its `Player.cpp` call site — 11 files, +134/−12. The **review gate caught a crash the port carries**: `AggressorAI::UpdateAI`'s guard called the *virtual* `CanAIAttack(nullptr)`, and `npc_pet_dk_bloodworm`/`npc_pet_dk_risen_ghoul` (`Pet/pet_dk.cpp:43`/`:123`) dereference that argument, so a summoned DK pet would have segfaulted the worldserver once per tick; fixed in the second commit by the qualified non-virtual call. Deliberately **not** ported: the same diff's `item_instance_modifiers` index hunks (`Guild.cpp`, `GuildMgr.cpp`, `Player.cpp` mail/inventory, `CharacterDatabase.cpp`) — the fork's own schema extension, three columns our `characters_database.sql:3276` table does not have. Acceptance on a slice stack: clean build, boot (`World initialized in 0 minutes 9 seconds`), 2 bots online, a `down`/`up` cycle plus three real accepts answering `SMSG_AUTH_CHALLENGE` (`57 4f 52 4c 44 …`), and zero crash markers in the whole `Server.log`. | `docs/third-party-cores/roleplaycore-ulatek-findings.md`; `bots` `c2b917f1eb`, `5bfa17a3d6` | — |
| 243 | delivered | **the encoded pixel bar + LFG quartet** (2026-10-01, root-tree tooling, closes with items 321/322): the 30-cell bar round-trips (`read-state.py --selftest` green) and gains ids 21-24 (`lfg_role_queued`/`lfg_role_drawn`/`lfg_seconds_left`/`lfg_dungeon_id`); `client.sh read` gains the `-depth 8` capture fix (headless `import` emitted 16-bit PPM, `maxval 65535`). A live `read`-path re-verify is still owed — acceptance slice `lfgroleacc` saw a stale 20-field/version-0 bar at runtime despite the on-disk 24-field addon. | `docs/history/client-shot-speed-2026-10-01.md` | — |
| 321 | delivered | **the client-slice screenshot driver** (2026-10-01, root-tree tooling): `client.sh queue-shot --role tank\|healer\|dps` + `tools/client-testing/lfg-queue-shot.sh`, `launch --no-harness` (+ a `shot` warning when the frame came from a harness-loaded client), and `read --wait-for NAME=VALUE`. Verified live (slice `lfgroleacc`): tank→`roles: 2`, healer→`roles: 4`, both proposals formed with clean no-harness PNGs. | `docs/history/client-shot-speed-2026-10-01.md` | — |
| 322 | delivered | **the new-slice standup flags** (2026-10-01, root-tree tooling): `stack.sh`/`wow_stack` `new --no-wait` (skips the ~12 s boot gate the next build discards) and `new --with-client --launch` (one call to the character list); plus the one-slice-per-A/B contract (rebuild between arms). Verified live (slice `lfgroleacc`). | `docs/history/client-shot-speed-2026-10-01.md` | — |
| 328 | delivered | **the client, ruthlessly simplified - one headless, agent-only path** (2026-10-02, root-tree tooling; steering, verbatim: *"the other two are almost never used"*, *"Simplify ruthlessly"*): three display paths become one (container-local sway, `WLR_BACKENDS=headless`; no window, no host compositor, no host socket - `--with-client` needs nothing from the host); the pointer is deleted rather than left broken (item 326), so `click`/`queue-shot` + `tools/client-testing/lfg-queue-shot.sh`, `/state/input.fifo`, `docker/wlr-virtual-pointer-unstable-v1.xml`, the `watch` relay and the `display`/`geometry` ops are gone and input is keyboard-only; `geometry` is `status`'s verdict; `wow_client` is a pass-through; `weston`/`wtype` leave the image. Net -1,198 lines (20 files, +546/-1,744). Verified live (slice `simpcli`, 7/8: seat `capabilities: 2`, five mounts, no host socket/device/cgroup rule, `geometry: exact`, clean 1280x720 capture, `enter-world` -> `in world: Amelia is online`, `record` h264, tool pass-through; `read` exposed a pre-existing defect -> item 330). | `docs/history/client-simplification-2026-10-02.md`; branch `slice/simpcli` @ `ef6b1dbf0f` | — |
| 329 | delivered | **the guard fixture can no longer commit into the real repo, and it carries the readiness gate** (2026-10-02, root-tree tooling; user answer, verbatim: *"Fix it now"*): `guards-fixes.sh` mktemp'd under `$BASE` without creating it, so on a clean `/tmp` `$FIX` was empty, the fixture's `cd`s failed and (no `-e` under `set -uo pipefail`) the following `git` calls ran in the real repo - one run committed `537c55f "bots: conflicting r1"` + `r1.txt` on `36204d2`. Fixed with `mkdir -p "$BASE"\|\|exit 1` + a fail-closed mktemp in `guards-fixes.sh` and `guards-drift.sh`, and `make_root()` now copies `tools/stack/readiness.sh` (which `framework/work.sh:77-78` sources and dies without - the 18 red B/E assertions were a fixture gap, not a guard finding). Verified from a wiped `/tmp`: 126/0, 9/0, 34/0 across the three suites, and the real repo untouched. | `framework/tests/guards-fixes.sh`, `framework/tests/guards-drift.sh` | — |
| 330 | delivered | **the state-bar decode failure was the client's `Contrast` CVar (60), not the capture** (2026-10-02, root-tree tooling; found on slice `simpcli`, root-caused on `bargamma`): item 243's `client.sh read` answered `{"ok": false, "error": "unknown bar version 0 …"}` because header cell 3 (`(1,24,0)`) was captured `(0,20,0)`. The transform is **WoW's own** - the game's own `Screenshot()` PNG of the same frame carries it, while a sway-painted background round-trips pixel-exact through grim, exonerating wine's presentation, wlroots' import and grim in turn. A 17-point grey ramp measures it as a contrast expansion about mid-grey (`out = 1.0345*in - 4.20` at 60; the identity at all 17 points at the neutral 50), i.e. the whole composited frame, UI included - the earlier "gamma 2.4/2.2" reading was a coincidence of two points - and the base client tree + `stacks/client-template` both carried `SET Contrast "60"`. Fix: `client.sh launch` forces `wtf_set Contrast 50` (as it forces `GxMaximize 1`), inside the slice's reflinked copy only, and `read-state.py` annotates a version of 0 with this cause. The acceptance also found `read --wait-for` could never match a top-level scalar (`field_count`), a silent 20 s timeout; fixed and controlled live. Accepted on `barfix` (fresh tree 60 -> launch rewrote 50, `read` -> version 1 / checksum_ok / 24 fields, `sequence` 19->25->33, `geometry: exact`) and `waitfor` (`field_count=24` exit 0 in 0.19 s; `field_count=99 --timeout 4` exit 1 after 4.56 s; `lfg_role_drawn=2`/`checksum_ok=1`/`version=1` exit 0). | `docs/history/state-bar-contrast-2026-10-02.md`; `slice/bargamma` (`evidence/state-bar-contrast-2026-10-02/`), `slice/barfix` @ `0b76946b09`, `slice/waitfor` @ `96fbbe32a5` | — |
| 258 | delivered v | SOLVED 2026-09-30 (root tree + a measured recipe) | — | L166 |
| 259 | delivered v | SOLVED 2026-09-30 in the root tree | item 256's evidence (the skew is in EVIDENCE.md and… | L167 |
| 262 | closed | CORRECTED 2026-09-30 (by item 265's slice, which reproduced the wipe and refuted the first verdict's me… | — | L170 |
| 241 | closed | Corrected again 2026-09-29 (by item 245's slice, which probed the pathfinder directly): the MECHANISM b… | — | L220 |
| 242 | closed v | Closed 2026-09-29 by measurement: every one of the 24 is CORRECT AS AUTHORED | — | L221 |
| 244 | delivered | DELIVERED 2026-09-29 | — | L223 |
| 245 | delivered | DELIVERED 2026-09-29 (patch 0238) | item 241's run (`docs/evidence/241-nodewalk/`); pat… | L224 |
| 253 | delivered v | Verified in slice `pull226` (2026-09-30), and it is its own item: the pattern reproduces on the item-22… | — | L231 |
| 314 | delivered (dominant class) | DELIVERED 2026-10-01 (slice `dberrors`, branch `slice/dberrors @ 076a0e829c08`; evidence `docs/evidence/314-dberrors-flood/EVIDENCE.md`): the dominant class is `creature_template.faction = 0` on 83,724 rows (`FactionTemplate.db2` has no row 0), fixed by `sql/updates/world/master/2026_10_01_01_world_creature_faction_zero.sql` (`UPDATE creature_template SET faction = 35 WHERE faction = 0`; 35 is the loader's own fallback, `ObjectMgr.cpp:1025-1027`), applied by the slice's real updater. Paired-boot A/B: **18,692,697 B / 176,721 lines → 9,566,781 B / 92,997 lines**, and the class-census diff is exactly the one line the fix targets (83,724 lines / 9,125,916 B). **Corrects the ticket's premise: one boot is ~18.7 MB, not ~8 MB** — `Appender.DBErrors` rotates at 10 MiB and does not cap a boot, so the 8.1 MB file was only the tail. A TDB re-import reintroduces the rows until the file is re-run (in the migration header). **Integrated and live** 2026-10-01: `work.sh integrate slice/dberrors` replayed the commit onto `bots` (`1fe1a99b3a` → `c2a5cb9ff9`, bundle republished), and the live worldserver's own updater applied it at the restart that followed — `world.updates` carries the row, `creature_template WHERE faction = 0` went **83,724 → 0**, the fresh boot's `DBErrors.log` is **9,566,781 B / 92,997 lines with 0 faction lines**, byte-identical to the slice's arm B, and 23 bots were back online 10 s after the boot line. **Deliberate, recorded drift**: `bots` is `c2a5cb9ff9` while image == live stay `1fe1a99b3a` — the integrated commit carries only `sql/updates/…` and its evidence, no C++, so the binary is unaffected and the fix is live through the data; `framework/work.sh status` reports the drift to the next session, and a promote is the only thing that restores the triple (declined here: it means an image rebuild the change does not need). Run one before a *measurement* session | the 2026-10-01 measurement; the slice's boot census; the live post-integration boot | — |
| 315 | delivered | DELIVERED 2026-10-01 (root-tree tooling, no framework patch; decided in the same round as item 316 — "implement all four"): the build-marker protocol extracted to `tools/build/build-marker.sh` (marker written **before** the budget is asked for, so two same-second builds each see the other; liveness by pid **and** `/proc/<pid>/stat` start time, so a recycled pid no longer pins every build at the floor; the image build announces itself with the same marker). Verified on the real script: 0 foreign markers → `-j28`, 2 → `-j9`, dead pid → `-j28` + cleaned, recycled start time → `-j28`. `configure_if_needed` answers its questions on the host (fingerprint, recorded argv sha, cache existence) and caches the container-side two (`safe.directory`, PCH flags) against the container id: **9 → 3 `docker exec` round trips per build-only cycle, measured A/B**. `migration_preflight` memoized against a hash of `sql/updates` + the container's id/`StartedAt`/mounts (a failing run never writes the stamp); verified: unchanged inputs → stamp untouched on a deploying cycle, a touched sql file → re-opens, no reconfigure on any cycle (the host fingerprint is byte-identical to the container's). Deploy: the container's binary hash is read once and reused, so `.prev` is a host `cp` when the local file provably *is* the running binary (the `docker cp` fallback stays), and the 96 KB lib copy runs only on a cycle that deployed something | — | — |
| 316 | delivered | DELIVERED 2026-10-01 (root-tree tooling + config, no framework patch; the audit's round of 10 applied — ledger `local://efficiency-audit-decisions.md`): the builder park removed (1.13 s/cycle of pure cost), `--cpuset-cpus` on builders, `cmake/` + `CMakeLists.txt` in the change-detection gate (an edit there printed "no source change" and never built), db `mem_limit`/`memswap_limit` (8g — the cap must clear the 4G pool it contains; the first cut at 4g was corrected the same day, before any load) and `--innodb-redo-log-capacity=2G`, bots moved to their own rotating appender, `prune-logs.sh` wired into `work.sh promote` (and its default scope fixed for `stacks/active/<name>/logs`), `docker/Dockerfile.builder` (lld) + `-fuse-ld=lld` on both build paths, the noise-guard read rule + the `docs/history` read-cost index, and the reclaim pass | — | — |
| 323 | delivered | **the three things MidnightBotAI does better, ported as one item** (created 2026-10-01 by the analysis at `docs/third-party-cores/midnightbotai-findings.md` §7; user answer, verbatim: *"All three, one item"*): (1) **post-cast verification** — after every rotation cast, check the effect actually landed and, when it did not, log the core's own reason; this is the class of silent no-op their `ND DAMAGE` probe was written to expose, and nothing in our path currently distinguishes "cast worked" from "cast did nothing"; (2) **the de-stack / caster-kite pass** — an explicit overlap step-aside between bots (their `SpacingAngleForGuid:1064` + the 2 s sweep at `:5389-5425`) and a caster's retreat when a mob is on it; our spacing is a follow-slot arc with no overlap pass found (`[INFERENCE]`, findings §5 #5 — audit before changing); (3) **core file:line citations in the rotation/gate log** — every refusal names the core line it came from, so a no-op is diagnosable without a rebuild. Acceptance: a slice with a real fight whose `Bots.log` shows a cast verified as landed **and** a cast whose refusal names its core line; two bots at one camp no longer occupying one spot; no fabricated damage/heal anywhere (grep). Out of scope: their forced `TRIGGERED_IGNORE_*` casts, the synthetic `Unit::DealDamage` fallback and the paced manual swing timer — all three were refused (findings §5/§6). **Both residuals landed on branch `slice/mbai323kite` (built on `slice/slice-mbai323`), replayed onto `bots` @ `be99815dfc`; each remaining live observation was attempted a second time and is BLOCKED BY THE SCENARIO, not by the code (item 327 owns them).** The WIP commit `2a43124eb5` was reviewed and its three defects fixed in `f18060acb2`, each built and run (`TrinityCore rev. 6a1f5f770507` pre-fix, `6a1f5f770507+` post-fix): the check now waits out the missile (`MissileTravelMs` mirrors `Spell::AddUnitTarget`'s own `TimeDelay` term - `LaunchDelay + max(max(dist,5)/Speed, MinDuration)`, `Spell.cpp:2489`), a partial block's `NoteSpellMiss` record is consumed by the cast that wrote it instead of excusing the next one, and the caster retreat hands `ChaseAngle` a *relative* bearing (`victim->GetRelativeAngle(me)`), which is how `ChaseMovementGenerator` resolves it (`:191`). | branch `slice/slice-mbai323` (base `bots` `012e8296ec`): commit `88162f7def` — post-cast ground-truth verification (`QueueCastVerification`/`VerifyPendingCasts`, 300 ms + cast time, health-delta or aura, observable-effect spell filter, bounded queue of 16) and core citations at every refusal (`Spell::CheckCast (Spell.cpp:5745 via WorldObject::CastSpell, Object.cpp:2222)`), **verified live** in a real Fargodeep fight (`rotation cast verified: spell 23881 landed … hp 2579 -> 2240`, and the silent-no-op line for 6343); commit `381a55f5a1` — `BotAI::UpdateSpacing`, the 2 s sweep gated by `Bot.Spacing.Unstack` (default on, declared in `configs/bots.d/bots.conf` by commit `dcc9c8d`), its parked-bot step-aside **verified live** (two bots teleported onto one point: 0.00 yd → 1.61 yd, `[spacing] steps aside from 'Trailbot'`), which also CONFIRMED findings §5 #5's `[INFERENCE]`: our follow arc is travel formation only and no overlap pass existed; raw blocks in `MBI-323-EVIDENCE.txt` on the branch; `ModifyHealth` grep empty. Trap found on the way: a parked bot's active movement slot is empty and `GetCurrentMovementGeneratorType(MOTION_SLOT_ACTIVE)` answers `MAX_MOTION_TYPE` (20), not `IDLE_MOTION_TYPE`. Integrated with the fixes' evidence: `MBI-323-KITE-EVIDENCE.txt` sections 0-6 (both arms' binaries, the core-named refusal lines, the miss-reason record, and the exact blockers) are in `bots` @ `be99815dfc`. | — |
| 325 | delivered | **the Xvfb residue audit** (created 2026-10-01; the user's ask, verbatim: *"investigate if the project's tools still use or reference xvfb, because it shouldn't - we should be using wayland in the client containers now"*). The audit's verdict: the client container's **default** path is Wayland — container-local headless `sway` + `winewayland.drv`, picked by `stack.sh new --with-client` when the host can seat sway (`stack.sh:570-575`; `wayland` = the host compositor, for a human) — but Xvfb was still **live** as an explicit fallback mode at audit time: `headless` (also `client.sh`'s default when a slice `.env` carries no `CLIENT_DISPLAY_MODE`, `client.sh:68`) and `visible` (Xvfb + `x11vnc`). All of it funnels through **one** start site, `docker/client-entry.sh:127` — the only Xvfb invocation in the repo (`xvfb-run`/wrappers: zero hits); `host` is the host's own X (XWayland), no Xvfb. Residue found: `XVFB_D` is read (`docker/client-entry.sh:16`) and never written (dead knob); `tools/client-testing/lfg-role-probe.sh` is X11-only (`export DISPLAY=:99`, xdotool, `import`) and has **no in-repo caller**; `client.sh`'s `cx()` pins `-e DISPLAY=:99` for *every* non-sway mode including `host`, whose display is `CLIENT_DISPLAY_TARGET` (default `:0`) — `shot`/`key`/`type`/`click`/`status` then exec against a display that mode never starts (`client.sh:108-114`); stale prose at `.omp/skills/wow-client-slice/SKILL.md:8` ("Xvfb 1280x720") and `docs/client-input-isolation.md:277,391-394`. **Implemented the same day, and accepted live 2026-10-01.** The client slice is now **X-free and input-isolated**: exactly two modes - `sway` (container-local, headless backend, the agent's: pixels via `grim`/`wf-recorder`, input via the resident `client-inputd` and `keyinject`) and `wayland` (a native surface on the host's compositor, for a human) - with `headless`/`visible`/`host`, the whole `xvfb-run` path and `x11vnc` deleted; `watch` replaces `vnc`; `AGENTS.md` rule 5 now forbids `/dev/input`, `/run/udev`, a device cgroup rule, the `input` group, `seatd` and uinput in the container. **Acceptance (slice `xfree`, no `--client-display` flag): ISOLATION PASS** - `CLIENT_DISPLAY_MODE=sway` with `DeviceCgroupRules=null`, `Devices=null`, `GroupAdd=null`; the seat reports `capabilities: 3` from exactly the two `wlr_virtual_*` devices (both owned by `client-inputd`); `/dev/input` absent in the container, no `input` group, no `seatd`, no X process, `DISPLAY` empty; no holder of the host's `/dev/input` while the slice ran; `geometry` `verdict: exact` (1280x720 at 0,0, undecorated); a readable screenshot; an inert `watch`; and `display headless` dying with the replacement named. **Input half: delivery PROVEN** (wine receives `wl_pointer.motion`/`button` and the compositor's virtual keyboard; camera drag, chat typing and `key Return` all work) **with two defects found and fixed in the same landing**: `/state/input.fifo` was created root-owned by the root-in-container daemon so the host could not write it at all (`enter-world`/`queue-shot` died with EACCES; it is now chowned to the fifo's directory owner) and `keyinject type` resolved `(`/`)` to the keypad's `<KPRN>`/`<KPPR>` keys, which wine has no scancode for, so a whole `/run SetLFGRoles(...)` line lost its parentheses silently (the mapping now prefers the lowest *keycode* and taps a keysym at the level it needs). Both fixes were then verified against a live client (slice `keyparens`: `aaa(bbb)ccc` arrives intact, a `/run print("PAREN(OK) underscore=A_B quote=D\"E")` echoes back character for character, `key k:28` is accepted, and `key parenleft` now reaches keyinject's fixed keysym path). What remains is item 326. | — | — |
| 196 | delivered | an all-bot dungeon run driven by the compiled Zygor *dungeon* guides: `BotGuideMgr` loads `bot_dungeon_guide` and serves `GetDungeonRoute`, and `BotDungeonMgr::ResolveGuide` drives the run along it (verbatim L191 opens '**Delivered**') | `BotGuideMgr.cpp:408,428`; `BotDungeonMgr.cpp:2270-2272` | L191 |
| 199 | delivered | an accepted proposal that produces no teleport: `MakeNewGroup` decides the teleport by the member's own map (`needsTeleport = proposal.isNew \\|\\| GetGroup(guid) != proposal.group`) | patch 0218; `LFGMgr.cpp:1063` | L193 |
| 199 (follow-ons) | delivered | a re-queued run carries its own dungeon set: `RequeueDungeonRun` passes a non-empty `LfgDungeonSet` to `JoinLfg` (the row's second follow-on; the first is row 236) | `BotLfgMgr.cpp:1442-1446` | L192 |
| 238 | delivered | a fresh slice reproduces live behaviour: `stack.sh new` imports the compiled guides via a checksum-gated `ensure_slice_guides`; rotations need no import since item 267 | `stack.sh:709-710,923-986` | L217 |
| 206 | delivered | the dungeon pack *cluster* is the knob, not the cap: `PullDensity`/`MeasurePullDensity` + `MaxPackSize` now bound the committed pack instead of refusing the pull | patch 0253; `BotDungeonMgr.cpp:1977-2089,2104-2112` | L195 |
| 210 | delivered | the run's kill book is no longer pack-scoped: `ScanKillBook`/`CreditKillBook` credit a boss the assist picked up (was `run.Pack` alone) | patch 0220; `BotDungeonMgr.cpp:944-953,1008,1065` | L197 |
| 211 | delivered | the party gather has a timeout: `Bot.Dungeon.GatherTimeoutSeconds` bounds the hold and the pull opens without the straggler | patch 0253; `BotDungeonMgr.cpp:2989-3020` | L198 |
| 240 | closed (measurement) | the vanished 47-map `lfg_dungeon_template` file is unnecessary: the `areatrigger_teleport` rows (patch 0225) cover the same maps and the loader falls back per-map | patch 0225; `LFGMgr.cpp:300-341` | L219 |
| 264 / 266 | delivered | the Voidspark strategy pipeline's decisions and contract, realized by the DSL: one row per (strategy, spec) in `bot_rotation_strategies` (PK `(name, spec_id)`), content-as-data with no per-strategy C++ (covers the 264 decisions+contract/verified and 266 consequences/shape/round-2/steering residual rows; the pipeline delivery itself is row 267) | `2026_09_30_22..26`; `BotRotationMgr.h:116-123` | L176 |
<!-- END roadmap:done -->

**Capabilities removed after delivery.** Item 328 (2026-10-02) deleted the pointer surface that rows 243,
321 and 322 above delivered - `client.sh click`/`queue-shot`, `tools/client-testing/lfg-queue-shot.sh`,
`/state/input.fifo`, the `watch` relay, `display`/`geometry` - so those rows describe a keyboard-only
ancestor of today's tool; row 243's bar decodes live again as of item 330.

The pre-compaction text of this file — every row above in full, with its evidence and measurements — is
[`docs/history/roadmap-done-verbatim-2026-09-30.md`](docs/history/roadmap-done-verbatim-2026-09-30.md).
