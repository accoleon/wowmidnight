# stage-library

Writes **stage files** (the structured format `.bots stage` runs to create and gear bots) from Warcraft Logs.

```
tools/stage-library/stage-library from-report <code> --fight <id> [--no-runes] [--no-flasks] [--out F] [--reference NAME.json] [--labels FILE] [--json F]
tools/stage-library/stage-library verify SLICE FILE [--json]
tools/stage-library/stage-library suffix FILE X [--out F]
tools/stage-library/stage-library build --zone 53 [--difficulty raid-finder,raid-normal,raid-heroic,raid-mythic] [--fights N] [--pages N] [--wait]
tools/stage-library/stage-library readme
tools/stage-library/stage-library check [PATH...] [--strict] [--fail-on KIND,...]
```

- `from-report`: one logged fight. One `bot` block per player (generated letters-only name, race as below, class and spec from the logged specID, level 90, the talent export string, every
  equipped slot as a SimulationCraft line), then one `raid` block (a `party` block for 5 or fewer players).
  A race playable by both factions (Dracthyr) carries the file's faction word, so it joins the raid. The header comment
  holds the report, fight, encounter, difficulty and each bot's Warcraft Logs item level; no player name. `--reference`
  adds a `# reference: <NAME>` header line, and `--labels` (a JSON map of report actor id to label) puts a
  `# reference-player: <label>` comment above each bot's line: `tools/wcl-ref/wcl-ref` passes both, so a bot is linked to the
  reference player it was staged from.
- Races: Warcraft Logs names none. A stored `mplus-ref` run (`docs/reference/mplus`) that names the report and fight (its log or
  one of its `other_logs`) gives each player's race, joined by class and spec. Two players of one class and spec with different
  races are told apart by a racial they cast (`--labels` with `--reference-file`) or by The Human Spirit in the sheet; else both
  are picked. A group can hold both factions, as in the log: a player of the other side is staged as logged, a header line names it, and
  `stack.sh` sets `AllowTwoSide.Interaction.Group` on the slice. A logged race the class cannot have (CharBaseInfo), or one of the side the
  player's CombatantInfo does not name, is an error. Without a logged race the race is picked from the class's races of the player's logged
  side, Human or not by The Human Spirit in the sheet. The header lists which
  races are logged and which are picked. With a logged race the sheet fit takes The Human Spirit off for a Human only.
- `flasks`: a player with a flask aura in its CombatantInfo at the pull (the aura's spell is an `ItemEffect` of a consumable item of
  subclass 3, found through `ItemXItemEffect`) gets `  .bots give <bot> <item> 1` in its bot block; a player with none gets no line.
  `--no-flasks` skips it (one extra events query).
- `runes`: each bot gets the `runes` line of its player (`--no-runes` skips it; one extra events query). The line is read
  from the rune events (ability ids filtered in one paged events query) the player is the source of, tier by tier: Core
  Rune (Unleashed Fire 1286970/1263002, Void-Touched Orbs 1286716/1286721 or the orb aura 1287425), Self-Mending heal
  1287908 or Void-Tainted Shell 1287955, Lingering ticks and heal 1287663/1287665 (3 or more), the self-applied stat buff
  (1287772 Critical Power, 1287774 Burning Haste, 1287771 Masterful Cunning, 1287770 Versatile Warrior), Echoes 1289063,
  else Overload when the Core Rune hit is above 4500 unmitigated (the heal half above 9500 when no hit is logged; an `# assumed:`
  comment says so). A player with no rune event gets `runes none`; a fight with no rune event at all gets no line. A tier the log shows
  nothing of, in a build it shows otherwise, gets the rune that leaves no event (Lynxlike Reflexes, Residual Energy), as `# assumed:`. Auras other players received do not count.
- `--pull-items` (on): `.bots give` lines for the augment rune (five, one is lost at each death; one of a lasting rune), the food and the weapon
  oil or whetstone of each weapon the player had at the pull (`PullItems`). No row of the client data leads from
  a food to its Well Fed aura (every dish triggers Become Well Fed 1219179, and the server casts the aura), so the food is `# assumed:`
  (`food_auras`): the dish that raises the stats of the aura and, as the aura does or does not, persists through death; of several the one with the
  largest share of the amount, the highest item level, the lowest id. An aura of a feast, which also raises Stamina, gets such a dish: a bot does not eat from a
  placed object. A Well Fed aura without a dish is an error for a keystone party.
- A keystone run is staged as the party that starts its key: the healer's `keystone` line, the party's `instance` line and its
  `keystone_route`. The level comes from the stored raider.io run of the fight (else `--reference-file`), the route from the `named_route` of a
  dungeon guide that names the run; `--keystone` and `--route` replace them. A player that used an object of the dungeon which asks for a
  profession (`USE_NEEDS_SKILL`) gets its `skill` line.
- Where each value comes from is in the file. The header lists what is logged. Above each bot, `# derived:` names a value computed
  from the log with its error (crafted stats within N of the sheet), `# assumed:` one the log cannot say (the food, a rune that leaves no event, the
  keystone's holder), `# not staged:` what the log shows and no line gives (a tabard, a Vantus Rune). `# consumables:`, `# item-levels:` and
  `# sheet:` are what `verify` compares: what each consumable leaves on the bot, the item level per slot, and the log's sheet with its ratings freed of
  flask, food, oil and short buffs. `--json F` writes the same per field, with the auras of the pull.
- Errors, not replacements: a player without specialization, talents, gear or a CombatantInfo event; a stored raider.io roster that names another race, talent
  or item level than the log (below); for a keystone party also a consumable of the pull that no item gives and a crafted item whose stats
  cannot be told. A raid's file says the last two as `# not staged:`, so that a stored raid reference stays usable.
- The item level staged is the log's, the state at the pull. raider.io's is of the same moment only for a run it joins to its log (`logged_run_id` of the
  stored run); for any other it is the character's at another time, so a difference of up to 3 is a header line of the file. More, or any difference
  in a joined run, is an error, and so is every difference in race or talents.
- `verify SLICE FILE`: compares the characters on a slice with the file they were staged from, one line per bot that is right, else its
  differences; exit 1 when one differs, 2 when the slice does not answer. It reads them with `observe`: `stage-save` (race, class, spec, level, talents node by
  node, every item with bonus ids, enchant, gems and crafted stats, bags, professions, group), `.bots stats` (item level per slot, the sheet) and
  the characters database after a `saveall` (Folio runes, temporary weapon enchants). Tolerances: a rating the fit's error plus 5 (each item
  is rounded on its own), Stamina 1 percent (one item is over 3), the primary stat 1 percent above to 7 percent below the log's, which can hold a
  trinket's effect at the pull. What the server does not answer (armor) is listed as `not answered`. An item of the stage missing from the
  bags counts as there when its use shows on the bot: one for each weapon that holds a weapon oil's or stone's temporary
  enchantment, and any number for a flask's, food's or augment rune's aura, which a second use renews. The links are the file's `# consumables:` lines and the client data
  (`ItemEffect`, `SpellEffect`); an item without one (a potion) may be short by one.
- Crafted items the log does not fully record: a gear entry whose ItemSparse has crafted stat slots (`StatModifierBonusStat`
  24/25) and whose bonus ids hold no ItemBonus type-25 row gets `# crafted-stats-unlogged` at the end of its slot line (an
  item with a type-25 row stages exactly from its bonus ids). When the logged combatant stat sheet (`combatantInfo.stats`:
  Crit, Haste, Mastery, Versatility) and the server's game tables (`$RUNTIME_ROOT/data-*/gt`) are present, the line also
  gets `crafted_stats=<a>/<b>` (ITEM_MOD ids 32 crit, 36 haste, 40 versatility, 49 mastery; one stat for an item with one
  crafted slot): the two largest secondaries of the residual = logged sheet - the gear-only secondaries of every logged
  item - enchants - gems. `GearStats` computes the gear-only stats the way `Player::_ApplyItemBonuses` does (StatPercentEditor
  plus type-2 rows, RandPropPoints of the logged item level and quality, less StatPercentageOfSocket times the socket cost,
  times CombatRatingsMultByILvl, rounded per stat) and the enchant and gem stats from SpellItemEnchantment scaled by
  SpellScaling at level 90. The comment carries the residual; it adds `ambiguous: <stat> <n> and <stat> <n> within 10%` when the
  second and third largest residuals are within 10%. All unlogged items of one player get the same pair, and the residual
  also holds consumable, raid buff and trinket-proc stats the sheet was read with, so it is exact only for a player
  without those. `build` templates are not marked.
- Set pieces converted from another item keep that item's secondary stat types, which no bonus id names. `from-report` reads them from the
  fight's CombatantInfo event (`GearStats.converted_pairs`): the pairs of the set pieces and of the unlogged crafted items that make gear,
  enchants, gems, flask and weapon oil equal the sheet at the pull, written as `crafted_stats=<a>/<b>` with `# stats-from-sheet (within
  N; off the sheet: ...)`. The sheet's sum does not depend on the pairs, so a sum above the budget is a short buff that runs at the pull
  (Liquid Luster, a stat rune, Devastating Power, a Venomcursed proc): it is named in the comment and taken off before the fit. A sum no set of
  those buffs explains, or a fit more than 40 off, writes no pair.
- `suffix`: the file with X (letters) appended to every name on `bot`, `party` and `raid` lines, a base name cut so base
  and suffix stay within 12 characters; two names that become one are an error. `./stack.sh stage|new --suffix X` uses it.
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
  hourly reset instead of stopping (the guard is `GuardedWcl` in `tools/lib/wcl.py`, shared with `wcl-ref`).
- `--difficulty` takes the words of every Warcraft Logs tool (`raid-finder`, `raid-normal`, `raid-heroic`, `raid-mythic`; `lfr` and
  `raid finder` are aliases; a bare `normal`, `heroic` or `mythic` is refused as ambiguous), comma-separated, and still the Warcraft Logs ids `1,3,4,5`. The directory written for raid
  finder stays `lfr`.

## check

`check` is a report on stage files and directories (default `stage-library/`); it resolves `include`, `defaults`,
`template`, header words and the gear forms (a `gear` block, a `simc` block, `.bots give <bot> <item> ... <slot>`
escape lines) as the runner does, then prints one line per finding, `file:line: bot: kind: detail`, and a summary per
file. The exit status is 0 with findings; `--strict` exits 1 when a finding is not acknowledged.

| kind | what |
|---|---|
| `main-stat` | an item whose strength, agility or intellect (ItemSparse `StatModifierBonusStat*`, hybrids 71-74 count for each stat they hold, plus ItemBonus stat rows) leaves out the spec's primary stat (ChrSpecialization `PrimaryStatPriority`) |
| `weapon` | an item the class has no skill for (weapon, shield or armor type above the class's), an item whose allowable classes leave the class out, an off hand or second weapon behind a two-hander (a Titan's Grip spec excepted), a second one-hander for a spec that cannot dual wield |
| `role` | `gear provision <role>` against the spec's role; a `goal` that does not fit a `party` or `raid` seat; a party of 5 without exactly one tank and one healer, a raid without the tanks and healers its size needs; bots with `goal raiding` named by no group block |
| `loadout` | for `p50`, `p90` and `top` templates and for raid stages (a `raid` block, or a bot with `goal raiding`): an empty slot, fewer than 4 pieces of the spec's newest class set (the highest ItemSet id with an ItemSetSpell 4-piece bonus for the spec), an item far below the loadout's median item level (ItemSparse level plus ItemBonus level rows; an item whose level comes from an upgrade track or curve is not measured) |
| `unknown-id` | an item, bonus list, enchant, gem or `spells` id that the DB2 files lack |
| `parse` | an `include` that does not resolve |

`# intended: <reason>` at the end of a line (the stage parser ignores everything after `#`) acknowledges the findings
located on that line; on a `bot` or `template` header line it acknowledges all of that bot's findings. An
acknowledged finding prints as `acknowledged: <reason> (<detail>)`. A finding with no line of its own (an empty
slot, the tier pieces) is located on the bot's header line. The check reads base items: bonus lists change only the
stats, item level and sockets it names above, and race-specific proficiencies are not read.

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
fixture cache, the crafted-stat pair of a logged player (`tests/fixtures/crafted-player.json`), and the committed library's files. `python3 tools/tests/stage-check.py` covers `check`.
