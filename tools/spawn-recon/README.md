# spawn-recon

Creature behavior for a dungeon with no sniff: which abilities each creature casts, when, on whom and under what
condition. Ability lists come from Mythic Dungeon Tools, LittleWigs and DBM; spell facts from the client DB2;
timings from Warcraft Logs cast events over many real fights; the gap from our world DB. A commentated run
(`tools/video-recon` speech) and guide pages give notes and the expected player response, never timings. The tool
reads; it writes only its caches and the files under `--out`. The workflow is the wow-spawn-recon skill.

```sh
T=tools/spawn-recon/spawn-recon
$T sources  DenOfNalorakk --map 2825 [--target live | --world-tsv FILE] [--creature 241814]
$T logs     DenOfNalorakk --map 2825 --difficulty normal [--scan-pages 2]      # logs-normal.json
$T logs     DenOfNalorakk --map 2825 --difficulty mythic+ --reports 20         # logs-mythic+.json
$T spec     DenOfNalorakk --map 2825 [--difficulty normal] [--target live] \
            [--video-speech build/video-recon/<name>/speech.json] [--guide URL]... [--guide-html FILE]... \
            [--guide-refresh] [--guide-comments] [--headed] [--browser]
$T drafts   --out build/spawn-recon/den-of-nalorakk                            # smart_scripts.sql, skipped.sql
```

`<dungeon>` is the Mythic Dungeon Tools file stem or englishName (case and punctuation ignored). `--out` defaults
to `build/spawn-recon/<englishName slug>` (`den-of-nalorakk`); `logs`, `spec` and `drafts` share it.

| option | meaning |
|---|---|
| `--addons DIR` | the client `Interface/AddOns` (MythicDungeonTools, LittleWigs, DBM-Party-Midnight) |
| `--dbc DIR` | DB2 directory (default `data/dbc/enUS` of the checkout that has it) |
| `--world-tsv FILE` / `--target T` | our world DB: a TSV with the header `entry name AIName ScriptName ss_id event_type action_type action_param1` (`creature_template` LEFT JOIN `smart_scripts` source_type 0; `NULL` for no row), or the same `SELECT` through `tools/observe/observe T db --database world` |
| `--wowhead` | load uncached Wowhead NPC pages (see Loading pages; paced 1.5 s) into the shared page cache `$RUNTIME_ROOT/cache/wowhead`; without it only cached pages are read. Their abilities list is a source column, nothing more |
| `--headed` | `sources`/`spec`: a visible Firefox, to pass a bot challenge by hand (see Loading pages) |
| `--browser` | `sources`/`spec`, debug: skip the plain fetch and load every page in Firefox |
| `--guide-refresh` | `spec`: load the `--guide` pages again, replacing their cache entries |
| `--guide-comments` | `spec`: also read a guide's comment tabs (skipped by default) |
| `--difficulty` | `normal`, `heroic`, `mythic`, `mythic+`: `logs` pulls that difficulty's fights; `spec` takes timings from that difficulty's `logs-<difficulty>.json` only |
| `--reports K` | `logs`: runs to analyse (default 20) |
| `--scan-pages P` | `logs` below Mythic+: pages of 50 recent reports of the dungeon's Warcraft Logs zone to scan (about 50 points a page) |
| `--offline` / `--refresh` | `logs`: read only the cache / query the listings and rankings again (events stay cached) |
| `--min-n N` | `spec`: casts for confidence `medium`; `drafts`: casts a confirmed, unedited ability needs (default the spec's, 5) |

## Loading pages

Pages load through the shared loader `tools/lib/pageload.py`. A plain HTTP fetch comes first
(`User-Agent: Mozilla/5.0`, nothing else sent, redirects followed). A page the fetch cannot read - a refusal or a
bot challenge, such as Cloudflare on Icy Veins - loads in headless Firefox (`/usr/bin/firefox` over its built-in
WebDriver BiDi, on a free local port; `websockets` from the script header) with its own profile under
`$RUNTIME_ROOT/cache/firefox-profile`, never the user's; one run uses it at a time. A challenge page's own script
(Wowhead's AWS WAF check) gets 20 s to clear itself. `--headed` shows the same Firefox, for a challenge the
headless browser cannot pass: the user passes it by hand and the profile keeps the clearance. Nothing hides the
browser (no stealth, no faked fingerprint, Firefox's own user agent). A page neither path reads fails with the
reason and what to try (`--headed`, or for a guide a saved page through `--guide-html FILE`), and is never
cached. Loads (fetch or browser) are at least 1.5 s apart. `--browser` (a debug flag) skips the fetch and loads every
page in Firefox.

## sources

Per creature (environment and unattributed spells under id 0): every ability with a mark per source (`mdt`, `lw`,
`dbm`, `db2`, the log difficulties that saw it, `wh`), interruptible (MDT `interruptible`, or `db2` when DB2's
kickable test passes: SILENCE prevention and a cast time or channel), cast time, cooldown, range, mechanic,
dispel, the addon timers, and whether our DB has a SmartAI CAST for it (`in_db`). The head line gives the gap:
trash creatures with no SmartAI cast in our DB.

An addon entry joins a creature by, in order: the creature's MDT spell list; a spell one of its MDT spells
triggers (DB2 `EffectTriggerSpell`); the LittleWigs `header = <creature id>`; the `(Creature Name)` in the
option's comment; for a boss module, the MDT boss named like the module, or (DBM names boss modules by journal id)
the creature most of the module's other spells joined. `(environmental)` and unplaced trash entries go to id 0.
DBM's 12.x boss timers are `20.5` placeholders; LittleWigs' boss bars follow the encounter timeline and carry no
number - neither is a timing.

## logs

Warcraft Logs v2 GraphQL with client credentials from `~/.config/wcl.env` (`WCL_ID`, `WCL_SECRET`; never printed
or written; `WCL_ENV` overrides the path). Every response is cached gzipped under
`$RUNTIME_ROOT/cache/warcraftlogs/<sha256 of the query>.json.gz`; live requests are 0.5 s apart; the run prints
the points spent (`rateLimitData` before and after) and refuses to start with under 60 points left this hour.

- **Mythic+**: the dungeon's encounter in the newest Mythic+ zone (not PTR/Beta), its `characterRankings` give
  distinct (report, fight) runs; each run is one fight. Fight difficulty 10.
- **Normal / Heroic / Mythic**: Warcraft Logs ranks no 5-player dungeon below Mythic+, so `logs` scans the zone's
  recent reports for fights on the map with that difficulty (1 / 2 / 23); every fight on the map in a report
  with one difficulty is used (a report mixing two is counted, not used). The scan prints the reports with
  fights on the map by difficulty.

Per report: the fights and NPC actors, then `Casts` (enemies, with resources), `DamageDone` (enemies) and
`Interrupts` (friendlies) events, paged through `nextPageTimestamp`. A unit is (fight, actor, instance); a
player's pet (`petOwner`) and the Environment actor are not units. Its combat start is its first cast or damage
event. A cast attempt is a `begincast` (completed by a `cast` of the same spell within 15 s) or a lone `cast`;
an attempt with no completing cast and a player `interrupt` naming the spell is interrupted. The tank is the
player who took the most enemy melee in the report. A target is `tank`, `other` (another player), `self`,
`ally` (another NPC) or `none` (no target), counted over completed casts. Per creature id and spell: casts,
units, first cast after combat start and the repeat interval after a completed cast (min/median/p90 seconds, n),
targets, health % at the first cast, the interrupted share, and the share of units that cast it once.

Proposed trigger: once per unit at <= 3% health -> `death`; once per unit within 1.5 s (p90 3 s) -> `aggro`;
once per unit after 3 s with every first cast below 95% health in a 25-point band -> `health_pct` (rounded up to
5); else `timer` with first = min..p90 and repeat = min..p90 (none: once). Target: tank >= 60% -> `victim`,
self/none >= 60% -> `self`, ally >= 50% -> `ally`, other players >= 60% -> `random_not_top`, else `random`.
A caster's first cast often reads 0 s: its first event is that cast.

## spec

`spec.json` + `spec.md` in `--out`. Per creature: the gap and its ScriptName; per ability: sources, interruptible,
DB2 facts, addon timers, the chosen difficulty's log stats, the other difficulties' numbers under `logs_other`
(reference only, never a trigger), the proposed `trigger`, `confidence` (`high`: n >= 4x min-n over >= min-n
units and 3 sources; `medium`: n >= min-n; `low`; `none`), and the review fields `confirmed` (null / true /
false), `edited`, `note`, `cast_flags`, `difficulties`. Re-running keeps every review field and, when `edited`
is true, the reviewer's `trigger`; a reviewed ability that no longer exists moves to `orphaned`.

Notes (rebuilt on every run, never timings): `--video-speech` reads a `tools/video-recon speech` transcript
(segment times plus its `start` = video seconds); `--guide URL` loads a guide page once into
`$RUNTIME_ROOT/cache/guides/<sha256 of the url>.html.gz` (see Loading pages; a page neither the fetch nor Firefox
reads is reported: pass `--headed`, or save the page from a browser and pass `--guide-html`); `--guide-html FILE` reads a saved page
(HTML, or markdown). A page with tab panes - ARIA `role="tabpanel"`, or Wowhead's guide markup (`[tab
name=...]`, rendered only in a browser), which sends it to Firefox - is stored as one section per pane: the page outside the panes, then each pane's own HTML under its tab path (`Dungeon Journal /
Nalorakk / Abilities`; hidden panes read from the DOM, an empty one clicked open). Its notes' source is
`guide <url> [<tab path>]`, and each tab starts with its path as a line, so the abilities under a tab named after a
creature join that creature. User comments are not the guide: the loader leaves out Wowhead's comment
container (`#user-comments`), and a tab whose path has a part named `Comments...` (Wowhead's `Comments (3)`) is
skipped unless `--guide-comments`. A cache entry from before the loader (the plain page) is read as one page.
A guide's `spell=<id>` link matches by id first; else an ability name joins the creature named in the same line, the
creature named last (within 60 s of a transcript, or the last heading of a guide), or every creature that has
it. Each ability gets `notes_sources`
(source, video time, text, response) and `player_response`: `interrupt`, `dispel`, `avoid`, `tank`, `ignore`
from keywords in the line. A line naming a creature and a response but no ability is a creature note.

## drafts

From `<out>/spec.json` (or `--spec`): `smart_scripts.sql` with one row per ability that is `confirmed: true` and
has n >= min-n casts (or is `edited`), and `skipped.sql` (comments: unreviewed, rejected, low n, unknown trigger,
or the creature has a ScriptName - a C++ script, the spec is its reference). Events: `timer` -> UPDATE_IC (0)
with first min/max and repeat min/max in ms (no repeat: NOT_REPEATABLE); `health_pct` -> HEALTH_PCT (2) 0..hp;
`aggro` -> AGGRO (4); `death` -> DEATH (6). Action CAST (11), cast flags from `cast_flags` (default 0). Targets:
`self` 1, `victim` 2, `random` 5, `random_not_top` 6, `ally` CLOSEST_FRIENDLY 26 (40 yd). `Difficulties` is the
timing difficulty (`1` Normal, `2` Heroic, `23` Mythic, `8` Mythic+) unless the ability's `difficulties` says
otherwise. The file sets `AIName='SmartAI'` for creatures without a ScriptName and deletes their source_type 0
rows first. The comment names the creature, event, spell, n and sources.

## Tests

`python3 tools/tests/spawn-recon.py`: the MDT table reader, the LittleWigs/DBM parsers, DB2 facts on rows, the
assembly and gap, the Warcraft Logs client against a fake transport (cache, one token, the secret never cached,
rankings, the report scan, paging), the cast analysis and trigger proposal, the spec merge, the notes matcher
(a sectioned tabbed guide included), the guide and Wowhead caches against a fake page loader, the loader's
challenge/refusal classification and its order (fetch first, Firefox for a challenge, a refusal or
browser-rendered tabs, `--browser`) against a fake fetch and browser, and the drafts. Standard library only; no network, browser, addon, DB, DB2 or
model.
