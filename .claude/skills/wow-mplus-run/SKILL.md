---
name: wow-mplus-run
description: Play a measured set of full Mythic+ keys on a slice and report it beside older sets and the reference logs. Use for a measuring run, for "did this change show" on an archive, and to add a Mythic+ dungeon.
---

# A measured set of Mythic+ keys

Two commands, from the main checkout:

```
tools/mplus-run/mplus-run play SLICE --dungeon KEY --refs all --out DIR
tools/mplus-run/mplus-run report DIR/bots-events.sqlite.zst --dungeon KEY --against NAME=ARCHIVE:RUN --out DIR/report
```

`--refs RUN,RUN` or `all` stages each party as one logged run and plays that run's route; `--levels 24x12` deals copies
of them. The staged bots are verified before the first key. Without `--refs` a set is no comparison with a log.

Run `play` with `run_in_background`; `--dry-run` prints its steps. It refuses a slice that is not ready and names
every failed check.

## Reading report.md

`report` is run and saved after every set, before any other reading of the archive; its largest losses per place name the
next fixes. A question it cannot answer is closed by extending the table that is nearest to it, not by a script or a
second section.

Totals, then the keys, then the largest losses per place, then the deaths marked "starts". Every set is cut at the
same second. "Not timed, given up" is a key past the give-up time: compare its forces and place, not its time. A
place's mean takes the keys that finished it.

## Did a change show

`mplus-run changes ARCHIVE --against OLD --feature F --type T --where k=v --by FIELD`.

## A new dungeon

`mplus-run dungeons` names what a data file lacks; the fields are in `tools/mplus-run/README.md`.

## In an Agent prompt

Name the slice, the dungeon, the levels, the older sets and the two commands, and the one or two `changes` calls that
show the change.
