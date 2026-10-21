# `_fixtures/` - test strategies, applied on demand

A fixture is a `bot_rotation_strategies` strategy written for one acceptance (for example: build a stack, then
cast the spell under test). The leading `_` keeps it out of the shipped rows - `compile_dsl.py` skips `_*`
directories - so it reaches a DB only when someone applies it, and leaves with one DELETE.

```bash
F=templar662                                        # the fixture = its directory = its `strategy` name
python3 tools/rotation-dsl/compile_dsl.py --dir bot_rotations_dsl/_fixtures \
  --out build/rotation/fixtures.sql --write         # one DELETE + INSERT per (name, spec): touches only fixture rows
tools/observe/observe <slice|live> db "$(cat build/rotation/fixtures.sql)"            # apply
tools/observe/observe <slice|live> db "DELETE FROM bot_rotation_strategies WHERE name='$F'"   # remove
```

The worldserver reads the rows at boot (`Bot rotation manager loaded …`), so restart after applying, then
`.bots strategy <bot> templar662`; `.bots strategy <bot> auto` puts the bot back. Read a fixture with
`tools/rotation-dsl/dslview.py bot_rotations_dsl/_fixtures/templar662 --rules`.

| fixture | item | what it does |
|---|---|---|
| `templar662/` | 662 | Prot 66 / Ret 70 Templar: Divine Toll / Wake of Ashes (-> Hammer of Light via the engine's override resolution) + generators, no spenders, so Light's Deliverance reaches 60 and the free Hammer of Light is exercised |
