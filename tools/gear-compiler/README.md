# gear-compiler

Compiles the ZygorGuidesViewer gear advisor (stat weights + rulesets) into the
`characters.bot_gear*` tables: `compile_gear.py` parses, `import-gear.sh` compiles
and imports. The design is in `docs/bot-autogearing.md`.

The compiled data is derived from licensed addon content and must never be
committed; only the schema and the two key -> core-data map tables live in
`trinitycore/sql/updates/characters/bots/`.

```bash
tools/gear-compiler/import-gear.sh            # compile + import
tools/gear-compiler/import-gear.sh --check    # report row counts + coverage
```
