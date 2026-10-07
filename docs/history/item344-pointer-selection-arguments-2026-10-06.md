# Item 344 — the Voidspark pointer selections read their arguments (2026-10-06)

The round that made the family's own *picks* real. Item 344's premise was measured against the
pre-item-266 engine: **248 calls in 99 rules** across all 39 published Voidspark specs carry
arguments the engine never read, so each rung's action target resolved to a fixed engine primitive
instead of the unit the rung's own predicate had just picked — `kick_target(pvp, range)` resolved to
the current victim while it was interruptible, `dispel_candidate(N)` to the first member with any
dispellable debuff, `lowest_hp_on_map(map_id, …)` ignored the map id, `dead_member_priority(map_id)`
*was* `dead_member`, `untaunted_enemy(range)` was `ResolvePeelTarget` with the range dropped,
`enemy_without_my_aura(id, range)` scanned a fixed 10-yard set. The work was opened with the user's
instruction *"work on 344, ask me for clarifications"*, so the round started as one digest, not as a
patch.

## The decisions, verbatim

One digest round of eight (`docs/decision-digest.md`); answers recorded immediately, verbatim. The
ledger the round was kept in (`local://344-decisions.md`, that session's file) is folded in here.

| # | question (chip) | answer |
|---|---|---|
| 1 | `344 · kick_target` | **Enemy-healer scan** |
| 2 | `344 · untaunted_enemy` | **Family default 30y** |
| 3 | `344 · enemy_without_my_aura` | **Radius only** |
| 4 | `344 · dispel_candidate` | **Type filter** |
| 5 | `344 · dead_member_priority` | **Role order + map id** |
| 6 | `344 · lowest_hp_on_map` | **Read it** |
| 7 | `344 · kick timing bands` | **Separate item** |
| 8 | `344 · landing` | **One landing** |

The option text each answer chose, as the digest presented it:

1. **kick_target** — *Enemy-healer scan*: "pvp → search hostiles within range for a Player whose role
   is healer (`IsPartyHealer`) and `IsCastingInterruptible`, nearest first; non-pvp keeps today's
   victim pick. New engine helper; a PvE creature has no role, so PvE kicks are unchanged."
2. **untaunted_enemy** — *Family default 30y*: "Bare = 30 yards (the family's own `range = 30.f`
   default): matches the source, and narrows today's unbounded peel pick in those 6 rules. The 3
   `(40)` rules get their 40."
3. **enemy_without_my_aura** — *Radius only*: "Read `Args[1]` as the search radius (a real hostile
   search at that radius), keep the id filter. Leaves the family's extra 'skip the current victim'
   clause out — the engine's set has no victim skip today (separately scoped)."
4. **dispel_candidate** — *Type filter*: "`Args[0]` filters the scan (`HasDebuffOfType`); the bare
   call keeps the any-debuff scan — which is what Detox's 3-type picker target needs (its
   `dispel_candidate(3) or (4) or (1)` disjunction has no single-arg spelling, so its cast stays
   bare)."
5. **dead_member_priority** — *Role order + map id*: "Implement tank→healer→dps (a new `TargetKind`)
   and read the map id in both `dead_member` and `dead_member_priority`. Changes which corpse a
   resurrection/battle-rez rung picks."
6. **lowest_hp_on_map** — *Read it*: "Compare the member's map id against `Args[0]` (and keep the
   family's `map_id != 0` skip). No behaviour change with the emitted arg — it stops being decorative
   and the arity is honest."
7. **kick timing bands** — *Separate item*: the <350 ms floor / per-bot jitter cap / PvE
   interrupt-rank schedule stay out of 344 (a pacing choice, not an argument read) → minted as
   **item 352**.
8. **landing** — *One landing*: "One tooling commit + one framework commit for the chosen bodies +
   one slice run (a `wow_slice` agent builds, boots, confirms the ladder loads and the new picks
   fire), then the DSL republish with evidence."

## The finding, re-measured

Counting the published tree's pointer-gate **calls with arguments** (24 pointer gates, regex over
`bot_rotations_dsl/**`):

| gate | calls | note |
|---|---|---|
| `kick_target` | 105 | 46 of them added by this round's republish (target position) |
| `dispel_candidate` | 55 | |
| `lowest_hp_on_map` | 27 | role and range already read (item 266); the map id was not |
| `enemy_without_my_aura` | 22 | |
| `dead_member_priority` | 16 | |
| `untaunted_enemy` | 6 | 3 bare (the 30-yard default), 3 with `(40)` |
| `dead_member` | 22 | `dead_member(map_id)` — **not in the item's list**, and inherently ignorable: a group member is on the bot's map by construction |

…and, found only by **reviewing the item's own sentence** rather than its enumeration, **84 more
calls on two gates the item never named**: `self_dispellable(1|2|3|4)` 75× across 19 specs and
`target_dispellable(1|9)` 9×. Both bodies called `HasDispellableDebuff(unit)` — no type — so
`target_dispellable(9)` (the Soothe/Tranquilizing Shot enrage check of 102/103/104/105) fired on *any*
dispellable debuff on the victim, and the typed dispel ladders (`self_dispellable(1)` magic vs `(2)`
curse vs `(3)` disease vs `(4)` poison, in 256/257/264/105/…) could only ever answer "any debuff",
i.e. a priest's rung picked its magic dispel for a poison. Zero bare forms exist for either gate.

**Why the mapper had to change first.** A gate in *predicate* position is a call node
(`("gate", name, args)` — `atom()`/`call()` keep the arguments); a gate in *target* position was a
bare name (`("gate", name)`), so the arguments simply were not in the text the engine's `ParseTarget`
read. The family writes one helper for both positions (`ctx.bot.kick_target(pvp, 15.0f)` is both the
guard and, through `_guid`, the action's unit), which is why the emitted target text was an
argument-less alias and the play path took `Context::UnitFor(TargetKind)`'s coarser per-tick memo.

## The tooling half — root repo, `d8c1467`

* `aplmap.py` gains **`gate_target()`**, the one place a gate node becomes target text, reached from
  `translate_action` and `two_arm_action`. It keeps the **call** (arguments and all) for the gates
  whose selection reads them, strips the axis / `_guid` suffix (`victim_info_x -> victim_info`), and
  resolves a picked unit's `<local>->guid` to the **local's own node** rather than folding to the
  alias — which also removed a bare `enemy_without_my_aura` *target* that resolved `Args[0]` and
  answered `0` (11 rules that could never cast).
* `dslcheck.py`'s `target()` accepts a pointer gate's argument list. This was not optional: the
  reference grammar consumed a bare name plus `first(...)` and refused any trailing token, so the
  republished text would have failed the **publish** step even though the C++ `ParseTarget` accepted
  it. `dsl_vocab.py` declares `kick_target` and `dispel_candidate` arity 1 (the minimum their bodies
  read; the engine's `GATES[]` fourth column stays the authority `--check-engine` compares against).
* The **39 published ladders were republished**: 92 action targets now carry their call (46
  `kick_target`, 11 `enemy_without_my_aura`, 11 `dead_member`, 9 `lowest_hp_on_map`, 8
  `dead_member_priority`, 4 `dispel_candidate`, 3 `untaunted_enemy`). A fresh import reproduces the
  tree except `73_protection.dsl`, whose row is hand-tuned (`tools/voidspark-compiler/README.md`): the
  copy had reverted its `comment` **directive** to the mapper's generic text, and the hand-written
  line was restored before the commit — the exact loss `--publish`'s refuse-if-differs guard exists
  for. Its committed diff carries no `comment` line at all.
* Verification: `check.sh` ALL OK (19 passed), the whole tree parses under `dslcheck.py` with 0
  conformance errors, `contradictions.py` 94 files / 1769 rules **0 dead, 0 dead branches**,
  `compile_dsl.py --check` 94 rows self-checked.

## The framework half — `BotRotationMgr.cpp` + the migration

Commit `ebe6b36646` (+430/−54, 4 files), reviewed line by line against all eight answers:

* `kick_target(pvp, range)` — reads the pvp flag and the range; in pvp it scans the **nearest enemy
  player `IsPartyHealer` answers for**, in range, interruptible (`UnitListSearcher` +
  `Cell::VisitGridObjects`), and falls back to `UnitFor(TargetKind::Kick)` (the victim pick) outside
  pvp. A PvE creature has no role, so PvE kicks are unchanged (answer 1).
* `untaunted_enemy(range)` — `Args[0]` defaults to **30** and filters `ResolvePeelTarget` by
  `IsWithinDistInMap` (answer 2).
* `dispel_candidate(type)` — bare keeps the any-debuff scan; with an argument, the first member
  carrying a **harmful** debuff of that core `DispelType`, reusing item 266's `HasDebuffOfType`
  (answer 4).
* `dead_member(map_id)` / `dead_member_priority(map_id)` — both read the map filter; priority picks
  **tank → healer → rest** (answer 5; the plain `dead_member(map_id)` calls the item's list omitted
  are covered by the same seam).
* `lowest_hp_on_map(map_id, role, range)` — `Args[0]` is compared against `map_id`, passed through a
  new map-id parameter of `TargetSource::LowestHpOnMapFiltered`; `TargetKind::LowestAlly` passes 0
  (the bot's own map) (answer 6).
* Migration `sql/updates/characters/master/2026_10_06_02_characters_bot_rotation_pointer_selection_args.sql`
  (236 623 bytes, md5 `c81483e9d69e6e2bdb052014baef42c2`), byte-identical to `build/rotation/344-voidspark-pointer-args.sql`.

The strongest structural proof is the loader, which refuses a ladder **all-or-nothing**: on boot,

```
Bot rotation manager loaded 2 strategy(ies), 91 spec ladder(s), 1680 step(s), 13 class default(s);
91 DSL ladder(s) of 1769 rule(s) and 0 refused; default strategy 'native'
```

so the new target text (`ParseTarget` → `ParseExpr`, with the newly declared arity minimums) loads for
every published rule. The migration applied on boot, `wow_sql_migration check` on the slice read
`characters files=30 applied=57 pending=0`, the 40 `voidspark` rows carry the new text
(`-> cast 116705 kick_target(` ×3, `-> cast 8921 enemy_without_my_aura(8921, 40)` ×1), and
`dslcheck.py --check-engine <worktree>/BotRotationMgr.cpp` reported *the declared vocabulary agrees*.

### The fold-in: the typed dispel gates (`df8a1a9ed5`)

The family's own bodies are the semantics source, and they are a **1:1** match for the helper item 266
already added:

```cpp
bool BotSnapshotView::self_dispellable(DispelType type) const   { for (auto const& a : s_->auras.own_auras)    if (a.is_harmful && a.dispel_type == type) return true; return false; }
bool BotSnapshotView::target_dispellable(DispelType type) const { for (auto const& a : s_->auras.target_auras) if (a.is_harmful && a.dispel_type == type) return true; return false; }
```

against `HasDebuffOfType(Unit*, DispelType)` = `!info->IsPositive() && info->Dispel == type` — the
same harmful filter. Both bodies now read `Args[0]` through it, both declare arity 1 in `GATES[]`, and
the vocabulary/doc half landed as `637cfb1` (`dsl_vocab.py` arity, `aplmap.py`'s `DISPEL_TYPES` note —
which had documented the *ignore* — and the `tools/rotation-dsl/README.md` bullet). The published text
needed **no republish and no migration**: the arguments were already there, merely unread.

Proof of the new arity minimum, run against the branch's engine (the root `dslcheck.py` reads the
*live* tree's table, so the branch's `BotRotationMgr.cpp` was checked out beside it):

```
branch arity rows: 28   (live: 24)
  self_dispellable: 1   target_dispellable: 1   kick_target: 1   dispel_candidate: 1
  enemy_without_my_aura: 1   untaunted_enemy: None   (bare = the 30-yard default, answer 2)
published tree parsed with the BRANCH engine's arity: files=94 errors=0
```

## The behaviour probe — what a client-free slice can and cannot stage

The acceptance the item named is behavioural, and the first structural obstacle is not the engine: a
bot's **party** cannot be created without a client. `.bots invite` is `Console::No`
(`skill://wow-bot-commands`), and the slice has no player to `/invite`, so a group — the only way to
observe `dispel_candidate(type)`'s member scan or `dead_member_priority`'s role order — is
unstageable by construction, not by bad luck. `kick_target`'s pvp healer scan needs a battleground or
arena (two raid-level bot groups). That leaves `enemy_without_my_aura`'s **radius** as the one
stageable oracle, and it was pursued through four passes:

1. **The Dustbelcher camp** (`-7140.7, -2414.9, 240.6`, map 0). A two-rung probe ladder overwrote the
   slice's `voidspark` spec 64: `when victim and ready(122) -> cast 122 victim` (Frost Nova, to put a
   known aura on the surroundings) then `when in_combat and enemy_without_my_aura(122, 40) -> cast
   30455 enemy_without_my_aura(122, 40)`. Observed: `spell 122 landed on 'Dustbelcher Mauler' …
   aura applied`, and the rung's 30455 was **REFUSED by the core** twice, `SPELL_FAILED_MOVING (75)`
   then `SPELL_FAILED_LINE_OF_SIGHT (71)`. The rung is therefore reached and its gate returned a
   **non-victim** unit (its own guard requires the target to lack aura 122, which the adjacent victim
   had just received). That proves the mapper half — the target text reaches the gate with its
   argument — and it does **not** prove the radius: a within-10-yard hostile is also a non-victim.
   The same spot's radius-10 control fired too ("other hostiles within 10 yd remained candidates"),
   which is exactly why 10 vs 40 could not be discriminated there.
2. **A DoT bot and a second hostile** (the "cheapest decisive flip" idea) — abandoned in favour of an
   isolated pair, because a landed DoT names *a* target without proving the pick's distance.
3. **An isolated pair from the world DB clone** (two worgs 36-38 yd from the spot, nothing within
   10 yd). Both arms — radius 10 and radius 40 — produced **zero** cast attempts, because the
   creature actually fought at that coordinate at runtime was a `Black Wyrmkin` that the DB query had
   not listed: the clone's rows and the runtime's spawns did not agree, so the "isolated pair" was not
   there. That is the pass's real finding: **the DB clone is not the runtime**, and a spot cannot be
   certified from SQL alone.
4. **The radius as the *only* variable, at the spot whose 10-yard arm is recorded as firing.** The
   recipe handed to the slice asked for a radius-1 rung to fall silent, and that premise was wrong
   twice over — the round's third lesson is the correction:
   * the **count** oracle is not stageable there: the melee *victim* stands on the bot (`retreats from
     'Dustbelcher Mauler' … it is 0.0 yd away and on the bot`), so the (0, 1] band is non-empty
     whenever the Frost Nova aura is down (~22 s of every 30) and R=1 fires 14 times;
   * **2136 does not exist in this client's data** — `wow_db2 get Spell --id 2136` has no row and the
     loader says `cannot learn rotation spell 2136: unknown spell`, so the ticket's rung could never
     fire at any radius; pass 1's own **30455** (Ice Lance, instant) replaced it;
   * **`ready(<spell>)` carries the GCD clause**, so with the ticket's guard the rung is silent at
     *both* radii, refused by the engine's own gate (`rotation spell 30455 not cast: gate 'gcd'
     refused it (SpellHistory::HasGlobalCooldown)`).

   Guard-free, the arms separate on the **reachable target's identity** at that one spot (runtime
   spawns from the world DB, distance from the teleport point: Mauler 0.0, **Shaman 8.8**, Black Rat
   12.4, Mauler 13.9, Mauler 22.5, Shaman 35.4):

   | rung radius | 30455 casts (one window) | targets | the 8.8-yard Shaman |
   |---|---|---|---|
   | **1** | 14 | Mauler 14 | **never reached** |
   | **10** | 17 | Mauler 12, Shaman 5 | reached |
   | **40** | 8 | Mauler 2, Shaman 6 | reached |

   The far Shaman spawns 35.4 yd away, so a Shaman pick at R=10 can only be the 8.8-yard one — inside
   R=10, outside R=1. The pre-344 engine scanned the *fixed* `AOE_COUNT_RANGE` (10 yd), i.e. exactly
   the R=10 behaviour, so **R=1 excluding the 8.8-yard Shaman while R=10 and R=40 include it is the
   flip: the radius argument is read.** The engine's own body (`G_EnemyWithoutMyAura` reading
   `node.Args[1]`, `FindEnemyWithoutAura` → `Cell::VisitGridObjects(bot, searcher, range)`) is the
   mechanism; `Bot.Rotation.Debug = 1` is what makes it measurable at all — it is the line that names
   the picked target (`rotation cast spell 30455 on 'Dustbelcher Shaman' (ladder line 2)`), and no
   earlier pass had it, which is why their *refused* casts could not name their pick.

### Probe pitfalls this round paid for (so the next one does not)

* **A DB-clone query is not the runtime.** The world DB listed two worgs 36-38 yd from a candidate
  spot that were not spawned there at runtime (the creature actually fought was a `Black Wyrmkin`),
  which is what made pass 3's two arms both silent and uselessly "isolated". Certify a spot by what
  the *server* has, not by SQL alone.
* **`ready(<spell>)` is cooldown *and* GCD**, so a probe rung guarded by it can be suppressed by the
  previous rung's cast; the guard-free form is the right probe shape when the pick is the subject.
* **`Bot.Rotation.Debug = 1`** turns a pick into a named target; without it a refused cast records
  only the spell id.
* **Check the spell exists in *this* client** (`wow_db2 get Spell --id N`): the classic ids do not all
  survive into 12.1.
* The pool is `Bot.AutoLogin.Min/Max` and `BotPoolMgr::Reconcile` keeps the first *enabled* bots in
  guid order — a third bot to pin needs the minimum raised.

### Not a defect, recorded so it is not "fixed" later

`enemy_without_my_aura`'s **bare** default stays the engine's `AOE_COUNT_RANGE` (10 yards) rather than
the family's 40: unreachable in the published tree (all 11 published calls carry the radius) and the
conservative reading for a hand-written bare call. And the family's `interruptible_caster()` fallback
is a BG-aware attacker scan while the engine's is "the current victim while interruptible" — the
*mapper* encodes the narrower reading deliberately, so the engine primitive was left alone.

## Minted from this round

* **352** — the interrupt timing/pacing policy (answer 7's separate item).
* **353** — the multi-type pointer *picker* as an action target (answer 4's accepted residual:
  Detox's `dispel_candidate(3) or (4) or (1)` disjunction has no single-argument spelling, so its cast
  stays the bare any-debuff pick and can be spent on a curse-only member).

## The residual

What the round *proved* in a running server: the mapper half (the rung's target text carries its
argument and the gate resolves the picked unit rather than a coarse alias — pass 1's refused casts)
and the **radius read** (pass 4's target-identity flip). What it proved *structurally*: the other
seven selections — every ladder loads all-or-nothing with the new target text and the declared arity
minimums (`91 DSL ladder(s) of 1769 rule(s) and 0 refused`), 94 published files parse against the
branch engine's arity table with 0 errors, the vocabulary guard agrees, and the migration applied on
boot with the 40 `voidspark` rows carrying the new text.

What has **no live behaviour observation**: `dispel_candidate(type)`'s member scan and
`dead_member_priority`'s role order (both need a real party), `kick_target`'s pvp healer scan (needs a
battleground or arena), `lowest_hp_on_map`'s map id (needs two maps) and the two typed dispel gates
(need a debuffed party member). A client-free slice cannot stage them by construction — `.bots invite`
is `Console::No` and there is no player to `/invite` — so a **client slice** (a real party, `.aura`
for a typed debuff, `.die` for the corpse order) is the only path left to them.

## The closing round (the two calls this landing left open)

Posed as a digest once the work was otherwise finished (`docs/decision-digest.md`); answers verbatim:

| question (chip) | answer |
|---|---|
| `344 · promotion` | **Promote now** |
| `344 · residual` | **Mint a verification item, leave 344 partial** |

The promotion rebuilt the image from `dc257819b1eb` and re-stood the live stack (boot line in 9 s, 13
bots back online), and the live `Bots.log` then carries the same structural proof the slice boot did:

```
Bot rotation manager loaded 2 strategy(ies), 91 spec ladder(s), 1680 step(s), 13 class default(s);
91 DSL ladder(s) of 1769 rule(s) and 0 refused; default strategy 'native'
```

with the live migration row `2026_10_06_02_characters_bot_rotation_pointer_selection_args.sql` and the
40 live `voidspark` rows carrying the new text (38 of them with a `kick_target(` call). The residual
went to **354** — the client-slice recipe (a real party, `.aura` a magic debuff on one member and a
curse-only on another, `.die` a tank and a dps, `Bot.Rotation.Debug=1` to name a pick) — so 344 stays
`partial` with its remaining observation named rather than closed on a hopeful note.
