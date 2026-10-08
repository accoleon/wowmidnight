# Item 223 — the group wedge watchdog and its ledger, 2026-10-08

Item 223's decided deliverable: a **read-only, group-level no-progress classifier** — the port of
Voidspark's `GroupWedgeWatchdog` (`third-party-cores/Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch:151780`,
categories `stranded | split | cohered_idle | false_combat`) — that emits **one line per episode** and
feeds **its own triage ledger**, shaped like the quest ledger. Shipped **before** any fix: it changes no
bot behaviour, and its only outputs are a log line and a `characters.bot_group_wedge` row.

Slices: `Item223Wedge` (the feature; `slice/item223` `0a2af17624`), `Item223Strand` (the `stranded`
fixture, no code), `Item223Widen` (the round-2 gate change; `6e92286b4c`).

## The decisions (user, 2026-10-08, verbatim)

Round 1:

| question | answer |
|---|---|
| which parties the classifier observes | **Both — bucket all, enrich from `_runs`** |
| whether the ledger also records the 0296 group-less stranded member | **Yes — a fifth row source** |
| live acceptance | **+ stranded (two arms)** |
| delivery shape | **One slice** |
| one ledger row (the primary key) | **`(map_id, classification, detail)`** |

Round 2, on the finding the `stranded` arm produced:

> gate: Widen it: a fightable attacker within the party's reach

> arm2: Probe for a genuinely stuck straggler on map 34

> rbac: Exercise it from a GM account now

## What shipped

| piece | where |
|---|---|
| the classifier + the ledger | **new** `src/server/game/Bots/BotWedgeMgr.{h,cpp}` |
| wiring | `BotMgr::Initialize` -> `sBotWedgeMgr->Load()`; `BotMgr::Update` -> `sBotWedgeMgr->Update(getMSTime())` |
| the one new dungeon method | `BotDungeonMgr::CountFightableAttackers(Player*, float maxDistanceYards)` — the reference's `fightable_attackers_count()` counted with the pull density gate's own predicate (which stays file-local) |
| the fifth row source | `BotLfgMgr::CheckBotsLeftInInstances`, one `RecordStrandedMember` call in the first-parked branch |
| the ledger | `characters.bot_group_wedge`, PK `(map_id, classification, detail)`, `context` as the live-context column (the quest ledger's `detail`), `occurrences/first_seen/last_seen/fixed/Decision/proof` — migration `2026_10_08_01_characters_bot_group_wedge.sql` |
| the read path | `.bots wedge [open\|fixed] [limit]` + `fix <mapId> <class> <detail>` + `decide …` (`BotCommands.cpp`, mirroring `HandleBotsProblemsCommand`; the triage vocabulary is `BotMgr::GetProblemDecisionNames`, reused, not duplicated) |
| RBAC | `RBAC_PERM_COMMAND_BOTS_WEDGE = 1018` (`BotRbac.h`) + `2026_10_08_01_auth_bot_wedge_command.sql` (`rbac_permissions` 1018, linked to 192 "Role: Sec Level Administrator") |
| config | `Bot.Dungeon.Wedge.{Enabled, WindowSeconds, MoveYards, CohereYards, SplitYards}` = `1 / 20 / 12 / 30 / 45` |

**The vocabulary in one place** (class, sub-reason):

| classification | detail | meaning |
|---|---|---|
| `false_combat` | `tank_no_fightable` | the tank is in combat with nothing fightable (the SFK shape) |
| `stranded` | `nopath` | a member > `SplitYards` from the body whose path back is `NOPATH`/`FARFROMPOLY`/`INCOMPLETE` |
| `split` | `haspath` | the farthest member is far but *has* a path |
| `split` | `tank_forward` | the tank is > `SplitYards` ahead of a body of >= 2 |
| `cohered_idle` | `idle` | spread < `CohereYards`, the tank out of combat, nothing advancing |
| `stranded_member` | `parked` | the 0296 state: inside an instance, no group, no LFG state (the `BotLfgMgr` parked sweep) |

## What fired live (verbatim)

The fixture throughout: an **all-bot The Stockade run** (LFG dungeon 12, instance map 34), staged from the
slice's own conf (`Bot.Dungeon.QueueWithoutPlayer = 1`, `DungeonId = 12`, `PartySize = 5`,
`WindowSeconds = 10`) with the map-34 `characters.bot_dungeon_guide` row deleted, so the run holds
instead of advancing (the item-211/245 shape).

**`cohered_idle`** (`Item223Wedge`; the bucket had no live tank, `fightable -1`):

```
Bot 'Furybot': the group 5 wedge on LFG dungeon 12 map 34 is 'cohered_idle' - 3 member(s), spread 0 yd,
tank 0 yd from the body, farthest 0 yd, wedged 21 s (tank in combat 0, has victim 0, fightable -1);
the party stands together and nothing advances
```

**`stranded`** (`Item223Strand`; the member held at the off-mesh stub `138 200 -33 34`):

```
Bot 'Everard': the group 5 wedge on LFG dungeon 12 map 34 is 'stranded' - 4 member(s), spread 530 yd,
tank 0 yd from the body, farthest 530 yd, wedged 12 s (tank in combat 0, has victim 0, fightable -1);
Bot 'Everard' is 530 yd from the party with no walkable path back (path type 8)
```

`path type 8` = `PATHFIND_FARFROMPOLY` — the classifier's own `stranded` criterion. The ledger row was
written and counted up (`34 | stranded | nopath | 2`), and `.bots wedge` printed it.

**`false_combat`** (`Item223Widen`, the widened binary; the tank alive, in combat, with nothing fightable):

```
Bot 'Trailbot': the group 5 wedge on LFG dungeon 12 map 34 is 'false_combat' - 5 member(s), spread 47 yd,
tank 34 yd from the body, farthest 47 yd, wedged 93 s (tank in combat 1, has victim 1, fightable 0,
fightable_near 0); the tank is in combat but nothing fightable is attacking it
```

**`stranded_member`** (the 0296 fixture, `Item223Wedge`) — `.bots login` + `.bots teleport` a bot the
self-queue passes over, then the parked sweep:

```
Bot 'Morlune' is parked on instance map 34 in no group and in no LFG state (nothing drives it, its guide
route is frozen 'with nobody to follow'): watching it for 60 s before it is sent to its homebind.
Bot.Dungeon.StuckSeconds = 60.
Group wedge (map 34, classification 'stranded_member', detail 'parked'): inside instance map 34 with no
group and no LFG state (the 0296 state)
```

**`split`** fired live in `Item223Strand` (that slice's own `grep -E "'split'|is 'false_combat'"`
matched the class across 37 `Bots.log` lines), but the verbatim line was **not carried into the report**,
and the reap keeps no log archive — so it is reported here, not quoted. That is the one class without a
quoted live line.

**Read-only**: across every arm, `docker inspect` `RestartCount = 0`, 0 `Assertion` lines, 0
`Missing name`, and the runs behaved exactly as before the change.

## RBAC, from a GM account

`test@test` is bnet account 1 -> game account `1#1`, `SecurityLevel = 3`; `rbac_permissions.id 192` is
`Role: Sec Level Administrator` and the migration links `192 -> 1018`. The client was launched with the
default account and, in world, typed two commands. `logs/GM.log`, verbatim:

```
Command: bots wedge [Player: Chana (Player-1-00000001) (Account: 1) ... Map: 609 (Ebon Hold) ...]
Command: bots wedge fix 34 stranded nopath [Player: Chana (Player-1-00000001) (Account: 1) ...]
```

and the permission-gated **effect** was read back server-side: `bot_group_wedge (34, stranded, nopath)`
`fixed = 1`. The console cannot prove this — it bypasses RBAC — which is why the client was used.

## The two findings worth keeping

**1. The `realCombat` gate suppresses every class but `cohered_idle` while the tank holds a sticky
attacker** (the reason the `stranded` arm failed first). Voidspark's rule — "the tank is fighting a
fightable enemy = progress" — is true for a whole Stockade run whenever `getAttackers()` keeps an entry
that never evicts, so the wedge window resets every scan and a genuinely wedged run fires nothing. Arm 1
only fired because its bucket had no live tank. Round 2's call was to **widen** it: `realCombat` is now a
fightable attacker **within `Bot.Dungeon.PullRange` (or in melee)**, while the `false_combat` test keeps
the unbounded count so it keeps its Voidspark meaning. The line carries both counters
(`fightable`/`fightable_near`).

**2. That widening is exercised but not *distinguished* live.** No line was coaxed with
`tank in combat 1` together with `fightable >= 1, fightable_near 0` — the only pair that could not exist
under the faithful rule. Every pair seen was `fightable 0, fightable_near 0` (the tank alive but out of
combat) or `fightable -1, fightable_near -1` (no tank in the bucket). The run's tank dies to Stockade
trash about every 90 s and never reached the boss whose non-evicting aggression the state needs; a
teleport of the living tank to the off-mesh stub *did* leave it in combat with a fightable mob ~180 yd
away (`gives up the pull after 52 s: it never closed on the pack ('Vicious Thug' is still 182 yd away)`)
but the bot then walked back, moving the centroid and closing the window. So the widened gate ships
**untriggered in its distinguishing state**: a strict tightening whose only risk is that a legitimate
ranged fight beyond 60 yd is reported as a wedge (read-only noise in a diagnostic ledger).

## Fixtures and traps this leaves behind

- **Chromie Time is required** for the all-bot queue into dungeon 12: the roster bots carry record 16
  ('df'), `QueueParty` never moves a timeline (only the human-fill half does), so the join is refused with
  `not a dungeon-queue candidate for dungeon 12: a Chromie Time timeline outside its era`. `.bots
  chromietime <bot> cata` (record 5, mask 0x9) for every bot first (`docs/traps.md:113-116`).
- **A stuck straggler for `stranded`**: a near-mesh coordinate like `(56.7, 0.6, -19.3)` fails — the
  member walks back. The working spot is off the instance mesh, `(138, 200, -33)` on map 34, where the
  member stands still (two positions identical ~5 min apart) and the probe returns path type 8.
- **A new `.cpp` needs a cmake re-configure**: `src/server/game/CMakeLists.txt` collects sources with a
  bare `file(GLOB …)` (`cmake/macros/AutoCollect.cmake`, no `CONFIGURE_DEPENDS`), so `BotWedgeMgr.cpp` is
  invisible until `./dev-loop.sh --stack <slice> --configure` runs.
- **A reaped slice keeps nothing but its branch** — quote the verbatim line in the report, not just the
  grep count, or the evidence is gone (this is how the `split` quote was lost).

## Residuals

- `split` has no quoted live line (above).
- The widened gate's distinguishing state is untriggered (above).

**Both residuals accepted by the user, 2026-10-08, verbatim: *"Keep it live as-is"* (the widened
gate) and *"Accept as recorded"* (the `split` quote gap).** So the widened gate stays live with the
false-positive risk named above, and no further slice is spent on either.
