# bot-race

Compares how fast bots level, RestedXP bots beside Zygor bots. `bot-watch` keeps one bot moving; `bot-race` measures
what the routes are worth. Read-only: it reads the target's characters DB through `tools/observe/observe`, the XP table
`data/gt/xp.txt` and the target's `bots-events.sqlite` files.

```
tools/bot-race/bot-race live Bailby Arthas Carl Alex Thoras Geros Clement Halian
tools/bot-race/bot-race live Carl Clement --since "<date> <time>"   # Pacific time
tools/bot-race/bot-race live Carl Clement --from-level 20 --json
tools/bot-race/bot-race <slice> <bot>...                               # the slice's stack is up
```

## What it measures

- **XP** is the character's whole gain: quests, kills, objectives and exploration. The quest share has its own column.
- **Online time** runs from a login to its logout, or to the last event before a server stop.
- **Stalled time** runs from the last progress before a step failure to the next progress (an objective, an accept, a
  turn-in, a finished step), its online part only. A wait for a respawn of three minutes or more is stalled time too, from
  the wait to the next progress (`respawn_wait`): it measures the spawn data and the queue of bots, not the route. Five
  minutes or more without any progress are stalled time as well, although the bot recorded no failure (`no_progress`). Parked time is offline and is never counted.
- **Active time** is online less stalled time. The rate is XP divided by active time; a group's rate is its bots' XP
  divided by their active time, not a mean of rates.
- **Guide source** is the one the bot spent most of the window on.

## Reading the report

- **Use the "same levels" section to compare the guides.** Every bot earned the same XP there, between the first and the
  last level-up they share from `--from-level` (10) on. In the whole window a bot that is further on earns more per hour
  because later levels give more, and one with less time gains more from the quick start to level 10.
- **Pair the classes**: one bot of each class per source, created together. The lead is given per class and for all.
- **Start a new window with `--since` at a server change that alters the rate** (an XP bonus, a fix on one source's
  route). XP totals are recorded at each level-up, guide start and guide end, so a restart is an exact edge; a `~` marks
  a total estimated between two recorded ones.
- **The stalls table names what the active rate hides.** A source that stalls often is slower for its bots than its
  active rate says: compare the XP per online hour as well.
- The event log keeps a limited number of days. The report says so when a window starts before it.

Exit 0 is a report, 2 a known failure (`bot-race: <reason>`).
