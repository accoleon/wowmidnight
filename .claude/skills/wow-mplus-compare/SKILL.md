---
name: wow-mplus-compare
description: Measure our Mythic+ parties against a retail reference fight, offline - damage per in-combat second per spec and ability, the tank's survival and gather, the healer, kicks, every ability's casts per minute - with a ranked list of the largest gaps. Read before dispatching a Mythic+ fix run, before writing an Agent prompt for a spec or dungeon gap, and when reviewing a slice run's Mythic+ report.
---

# mplus-compare: our parties against the retail reference

`tools/mplus-compare/mplus-compare` (uv script; `--help` per command; `tools/mplus-compare/README.md`). It reads the
reference fight from the Warcraft Logs response cache only and ours from a bots-events archive (`.sqlite` or
`.sqlite.zst`): no network, no live database, no model call. Every table names its source rows and window.

## When

- **Before dispatching a Mythic+ fix run**: `all --out DIR` on the latest archive ranks the largest gaps; the run
  targets the top one that is the bot's.
- **Before writing an Agent prompt for a spec or dungeon gap**: the prompt quotes the subcommand's reference and
  ours numbers as the observable and names the command as the run's check.
- **When reviewing a slice run's report**: re-measure its claim on the slice's archive against the same reference
  and window; a number the run's own reader computed is a claim until the tool agrees.

A whole measured set is reported by `tools/mplus-run/mplus-run report`, which calls `accept` and the analyses here.

## Which subcommand

| question | subcommand |
|---|---|
| one stretch or boss fight, each member beside the logged player of its spec from the first hit on one creature: casts, targets, damage, first strikes | `align --on <creature entry>` (start here for any question about one pull or ability) |
| each member beside the logged one by phase of the route: casts a minute, seconds without a cast, distance to the tank | `timeline` |
| which spec or ability deals too little damage, at how many targets | `audit` |
| why the tank dies: damage taken, avoidance, absorbs, Stagger or another deferred-damage pool, healing received | `survival` |
| who starts damage late on a gathered pack, which burst and area casts come late or hit fewer creatures | `gather` |
| what the healer heals, on whom, how early, and whether its projection matched the damage that came | `healer` |
| how the tank gathers: casts per category, walk speed, health at the stand | `tank-gather` |
| how the tank moves against its facing and the pack around it (reference only) | `tank-position` |
| which casters get interrupted, which complete | `kicks` |
| which abilities the reference casts and ours never does, casts per minute per spec | `census` |
| all of the above with the ranked gaps | `all --out DIR` |
| what the reference cache holds and which windows each side resolves | `anchors` |

## Inputs

- `--ref`: a stored `mplus-ref` run by id, `log-ID`, `run:ID` or route key, or `CODE#FIGHT` (the `wow-mplus-ref` skill stores one). `anchors` lists the
  cached event pages per data type; a missing page is fetched with `tools/wcl-ref/wcl-ref`, never guessed.
- `--ours PATH[:RUN,...]`: the archive and its runs; `--level` and `--party SUFFIX,...` pick the parties. Specs and
  roles come from the telemetry; ours is matched to the reference by spec (`tank-gather` by role when the specs
  differ). Without `--ours` only the reference side prints.
- `--window`: `run` (to the first wipe or past `--pulls`), `gather[:K]` (the reference's K-th gather, and in
  each of our parties the chain holding its creatures; a gather is the creatures of one place drawn to one stand, the
  same on both sides, and the report says when it is approximate), `chain:N`, or `FROM-TO`.
  `--ref-begin` / `--ref-stand` replace a detected reference anchor; `anchors` shows the detected ones.

## Reading the ranked gaps

Each gap is `|1 - ours/reference|` (capped at 3) times the reference value's share of its table, so a large
ability with a large shortfall leads and a small ability's zero does not. A term where ours is ahead is not listed.
A gap names what to look at, not its cause: the cause is read from the code and the raw events of the window it
cites. A bot ahead of its reference is reviewed as critically as one behind.

## Limits

- A window the cache does not cover stops the analysis (exit 2, the data type and the cached span named); `all`
  runs the rest and exits 1. Survival and healer need DamageTaken/Friendlies and Healing pages.
- The reference's stand needs position pages; without them pass `--ref-stand`.
- The reference is one retail group at its own key level: health and damage scale with the key, the rotation and
  the pull timing carry over. Ours pools every matched party.
- It does not cover boss fights (`tools/telemetry/telemetry <slice> encounter N --ref`), routes and enemy forces
  (the `wow-mplus-ref` skill), positions beyond the tank's walk, or a spec the reference does not have.
- A spell's role (interrupt, mobility, mitigation, tag, burst, pool) is the tool's `SPEC_KIT` table keyed by spec id,
  else its DB2 effects; a new spec's kit is added there.
