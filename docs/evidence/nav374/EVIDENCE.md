# nav374 — the second SFK authored link (roadmap item 374)

**Question.** The first SFK traversal link (`link 1`, `local_sql_fixes/characters/2026_10_08_02_…`,
item 367) covers the courtyard-stairs split. A live run then froze *inside* the courtyard, chasing a
`Corpse Eater` (entry 47134) that stands on the ledge above it (courtyard `z 81.3`, creature
`(-243.9, 2117.8, 87.0)`), because `ChaseMovementGenerator` stops the owner on `PATHFIND_NOPATH`.
Does a second authored link, courtyard → that ledge, make the in-combat chase cross?

**Answer: yes.** The row validates `NEEDED / NOPATH` offline and a live all-bot Shadowfang Keep run
committed the hop and crossed it.

## Offline verdict (`dev-tools/nav-links`, cap 74, tolerance 7y)

| candidate `from` | verdict | component |
|---|---|---|
| `(-250.0, 2117.75, 81.3)` → `(-243.9, 2117.75, 87.0)` | **`NEEDED` / `NOPATH`** | 289-polygon courtyard component, disjoint from the ledge poly `tile(2,2)#3531` |
| `(-246.0, 2117.75, 81.3)` → same | `REDUNDANT` / `NORMAL` | the `from` snaps onto the ledge poly itself (dheight 5.8) |
| `(-244.0, 2117.75, 81.3)` → same | `REDUNDANT` / `NORMAL` | same snap |

So the real courtyard mouth is at the `-250` edge, not directly under the creature: nearer points are
already on the ledge polygon. The written row is
`local_sql_fixes/characters/2026_10_08_03_characters_bot_nav_link.sql`
(`docs/evidence/nav374/candidates.json` is the authored input).

## Live proof (slice `nav374`, bots tip `fd44c46792f5`, map 33)

Staging (all slice-local): `Bot.AutoLogin.Min/Max = 5`; `Bot.Dungeon.QueueWithoutPlayer = 1`,
`Bot.Dungeon.DungeonId = 8` (SFK); the five bots moved to Chromie Time record **5 - cata**
(mask `0x9`, the only offered timeline that covers expansion 0) — see roadmap item 377 for why the
all-bot queue does not do that itself. The run then seated `5 queued … in dungeon 5`.

Candidate row inserted into the slice's own `characters.bot_nav_link` (upsert key = both mouths),
`.bots navlinks reload` → `[NavLinks] loaded 2 verified traversal link(s) over 1 map(s)`.

Key lines (verbatim, `nav374-Bots.log`; raw window in `RAW-WINDOWS.md`):

```
[nav_link] Bot 'Levelbot' hops link 2 (stalled) (-256.0,2117.1,73.8) -> (-243.9,2117.8,87.0)
[nav_link] Bot 'Levelbot' crossed link 2: within 2.9 yd of the far mouth (-243.9,2117.8,87.0)
```

The party was in combat with the instance's pack at the time (`Baron Ashbury`, `Corpse Eater` casts in
the same window), i.e. this is the item's in-combat chase case, not a point move. The first link is a
regression control and still fires:

```
[nav_link] Bot 'Levelbot' hops link 1 (stalled) (-255.7,2120.3,81.2) -> (-253.7,2130.9,75.3)
[nav_link] Bot 'Levelbot' crossed link 1: within 2.9 yd of the far mouth (-253.7,2130.9,75.3)
[nav_link] Bot 'Furybot'  hops link 1 (stalled) (-255.1,2120.7,81.2) -> (-253.7,2130.9,75.3)
[nav_link] Bot 'Furybot'  crossed link 1: within 3.0 yd of the far mouth (-253.7,2130.9,75.3)
```

## Slice #2 — the committed migration end-to-end (fresh slice `nav374b`)

A second slice from the same bots tip, with **no hand INSERT**: the worldserver applied
`local_sql_fixes/characters/2026_10_08_03_characters_bot_nav_link.sql` through its own updater
(`characters.updates` has the row, hash `9E6FF205…`), and `.bots navlinks list` then loaded it as
`link 2: A (-250.0, 2117.8, 81.3) <-> B (-243.9, 2117.8, 87.0)` with `created_by = claude-nav374`.

The same slice then ran the all-bot party and the crossing fired from the committed load — eight
`[nav_link]` lines, both arms of link 1, and the item's own freeze symptom:

```
[nav_link] Bot 'Levelbot' hops link 1 (stalled) (-252.3,2131.5,81.8) -> (-256.1,2117.1,81.3)
[nav_link] Bot 'Levelbot' crossed link 1: within 3.0 yd of the far mouth (-256.1,2117.1,81.3)
[nav_link] Bot 'Trailbot' hops link 1 (guide)   (-251.4,2131.7,81.0) -> (-256.1,2117.1,81.3)
[nav_link] Bot 'Trailbot' crossed link 1: within 3.0 yd of the far mouth (-256.1,2117.1,81.3)
Bot 'Trailbot' gives up the pull after 33 s: it never closed on the pack ('Corpse Eater' is still 31 yd away)
```

Link 2 itself did **not** hop in slice #2. The selection is "the first link with a clear-cooldown
mouth containing the bot" (`BotDungeonMgr::TryNavLinkCross`), and `link 1` is `id 1`, the courtyard
mouths overlap, so link 1 wins unless its 15 s cooldown is live — which is exactly what let slice #1
pick link 2. The run also kept relocating the anchor across the split before that window could be
forced. Link 2's own crossing is the slice #1 proof above.

## What was NOT run

* A link-2-specific hop in slice #2 (see above); link 2's crossing is proven in slice #1.
* The `Bot.Dungeon.NavLink.Enabled = 0` control arm was not re-run here (item 367 already established
  it: 0 `[nav_link]` lines).
* No `ChaseMovementGenerator` change (scope decision: data-only — 367's per-tick stall probe is what
  reaches a chase across a split).

## Recipe

```sh
./stack.sh new nav374 --bots 5 --no-wait
./dev-loop.sh --stack nav374
# slice bots.conf: Bot.AutoLogin.Min/Max=5, Bot.Dungeon.QueueWithoutPlayer=1, Bot.Dungeon.DungeonId=8
# restart, then per bot: .bots chromietime <bot> 5   (cata; mask 0x9 covers expansion 0)
# slice #1: insert the candidate row into the slice chars DB, then: .bots navlinks reload
# slice #2 (end-to-end): the committed local_sql_fixes/characters/2026_10_08_03_… applies at boot
# steer the party into the courtyard near (-250,2117.8,81.3) and read [nav_link] lines
```
