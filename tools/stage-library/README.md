# stage-library

Writes **stage files** (the structured format `.bots stage` runs to create and gear bots) from Warcraft Logs.

```
tools/stage-library/stage-library from-report <code> --fight <id> [--out F]
tools/stage-library/stage-library build --zone 53 [--difficulty 1,3,4,5] [--fights N] [--pages N] [--wait]
tools/stage-library/stage-library readme
```

- `from-report`: one logged fight. One `bot` block per player (generated letters-only name, race from the
  class's allowed races, class and spec from the logged specID, level 90, the talent export string, every
  equipped slot as a SimulationCraft line), then one `raid` block (a `party` block for 5 or fewer players).
  The header comment holds the report, fight, encounter, difficulty and each bot's Warcraft Logs item level; no
  player name.
- `build`: `stage-library/<zone>/<difficulty>/<class>-<spec>.<tier>.stage`, a `template` per spec and tier. Tiers
  p25, p50, p90 are the one logged character whose item level is nearest that percentile of the spec's sample
  (one row per character, its latest sampled kill); `top` is the best-ranked character of the spec on the zone's
  last encounter (metric hps for healers, dps otherwise). The sample is the fights behind the encounters'
  `characterRankings` rows (report listings skew to heroic and mythic). `missing.json` records what a build could
  not write and why; `stage-library/README.md` is generated from the files.
- Source: Warcraft Logs API v2 through `tools/lib/wcl.py`; credentials `WCL_ID`/`WCL_SECRET` in
  `~/.config/wcl.env`; every response cached under `$RUNTIME_ROOT/cache/warcraftlogs`, keyed by the sha256 of the
  query text, so every command resumes from the cache. The last stderr line prints the points spent. The rate
  is about 1000 points per hour (`playerDetails` about 3 per fight, a rankings page 1-3); `--wait` sleeps to the
  hourly reset instead of stopping.

## Talent export string

`Talents.encode` builds the client's loadout export string (version 2, specID, a zero tree hash, then every
TraitNode of the class tree in ascending id with the selected / purchased / partially ranked / choice bits) from
a logged `talentTree`; `Talents.decode` is the Python port of `BotTalentMgr.cpp` `DecodeExportString`. A node the
core grants for free (TraitCond type Granted whose specialization set holds the spec) is written selected and not
purchased, with the grant subtracted from the logged rank. Tables: TraitTreeLoadout's class tree through the
class skill lines, TraitNode, TraitNodeXTraitNodeEntry, TraitNodeEntry, TraitCond, TraitNodeXTraitCond,
TraitNodeGroupXTraitCond, TraitNodeGroupXTraitNode, TraitNodeEntryXTraitCond, SpecSetMember.

## Tests

`python3 tools/stage-library/tests/test_stage_library.py` (offline, no model): the encoder against the decoder port
on logged talent trees and on every spec's compiled `bot_talent_build` rows (when the Zygor addon and lua are
present), the slot map, the name generator, the percentile pick, the points guard, a golden `from-report` from a
fixture cache, and the committed library's files.
