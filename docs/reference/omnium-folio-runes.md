# Omnium Folio (Core Runes)

Retail research on the Omnium Folio rune system; most reference raid finder players carry its buffs (17 of 20 in the Nek'zali reference kill).

## Answer

**Core Runes and the secondary runes are not items, a socket or a currency purchase. They are choices in the Omnium Folio.** The Omnium Folio is a power system added in patch 12.0.7. You open it from a mini-map icon after finishing the Sunstrider Omnium restoration tasks from Magister Umbric and Grand Magister Rommath. The tasks and the mini-map icon come from the Blizzard post.

- **Choosing:** the Folio is a tiered tree. You pick **one rune per tier** and can change it at any time outside combat.
- **Slots at once:** Blizzard's post lists 5 rows, which means one Core Rune plus one rune from each of rows 2–5. Method's guide says tiers 6 (Empowerment) and 7 (Critical Mass) were added in 12.1.7, which would make up to 7 runes. I could not confirm that count from a primary source.
- **Getting them:** the weekly **Seeking Knowledge** quest gives a Mote of Omnial Inquiry. Spending motes upgrades the Folio, and each upgrade unlocks a tier and its runes. Blizzard's post mentions no vendor, currency or drop.

**Tiers and runes** (Blizzard post and Method):

| Tier | Choices |
|---|---|
| 1, Core Rune | Unleashed Fire or Void-Touched Orbs |
| 2 | Self-Mending, Void-Tainted Shell or Lynxlike Reflexes |
| 3 | Lingering (the only option) |
| 4, secondary stat | Critical Power, Burning Haste, Masterful Cunning or Versatile Warrior |
| 5, capstone | Overload, Residual Energy or Echoes |
| 6 and 7 | Empowerment and Critical Mass (12.1.7 additions) |

**Common builds:**
- **Raid DPS:** Unleashed Fire, Void-Tainted Shell, Lingering, a tier 4 stat rune chosen by simming your spec, and Overload.
- **Pet classes:** Unholy Death Knight and Beast Mastery Hunter prefer Void-Touched Orbs.
- **Healers:** Void-Touched Orbs. No source gives a healer build beyond the Core Rune.
- **Tanks:** no dedicated build in any source. Void-Tainted Shell is the general defensive pick.
- **Echoes:** one guide calls it the best capstone for long single-target bosses. Method says it only pays off with near-constant uptime.

## Findings

- Unlock, one Core Rune plus one rune per row for rows 2–5, swapping outside combat, weekly Seeking Knowledge quest, and the Mote of Omnial Inquiry: https://news.blizzard.com/en-gb/article/24277442/updated-may-27-add-the-omnium-folio-to-your-library-of-tools-against-the-void
- Row 1 effects, from the same post:
  - Void-Touched Orbs collects up to 5 orbs, one every 10 seconds. Orbs are sent as Cosmic damage at enemies you damage, or as healing to the most injured nearby ally.
  - Unleashed Fire deals Fire damage to an enemy or heals the most injured nearby ally.
- Rows 4 and 5, from the same post:
  - Critical Power, Burning Haste and Masterful Cunning give Critical Strike, Haste or Mastery rating when the Core Rune triggers. Stacks overlap.
  - Overload gives +100% Core Rune damage and healing.
  - Residual Energy gives +100% Lingering damage and healing.
  - Echoes applies a 10-second curse that stores 50% of Core Rune and Lingering output, then deals it all when it expires.
  - Lingering adds Cosmic damage or healing over 8 seconds and favours targets not already affected.
- Full rune table, 7 tiers, with tiers 6–7 (Empowerment +20% stat, Critical Mass) marked "added in 12.1.7": https://www.method.gg/guides/all-omnium-folio-abilities-in-wow-midnight
- Role picks:
  - Unleashed Fire is slightly better for most classes with high uptime.
  - Orbs is better for pet classes, healers and interrupted uptime.
  - Void-Tainted Shell is the usual tier 2 pick.
  - Overload is the best capstone in general.
  - Echoes does well in chain-pull dungeons.
  - Residual Energy suits damage-over-time specs (Affliction Warlock, Shadow Priest, Balance Druid).
  - https://www.method.gg/guides/best-omnium-folio-runes-builds-in-midnight-wow
- Spell 1279599 is "Rune of Unleashed Fire": a passive, hidden Fire aura with a server-side dummy script and a kill credit tied to "Empower your First Rune". Wowhead lists PTR entries for 12.1.7 and 12.2.0. https://www.wowhead.com/spell=1279599
- Rune of Lingering has its own page: https://warcraft.wiki.gg/wiki/Rune_of_Lingering. I did not open it.
- In this repo, spell 1287425 (Void-Touched Orbs) appears in `docs/reference/wcl/3470-raid-finder-nekzali.json` at lines 7302, 10046 and 11181. 1279599 and 1279610 appear nowhere in the repo or `third-party-cores/` that I found.
- The Season 2 context comes from search summaries of third-party guides, which I did not open. Midnight Season 2 started August 18, 2026 (https://warcraft.wiki.gg/wiki/Midnight_PvP_Season_2). One guide (https://www.rpgstash.com/blog/wow-midnight-omnium-folio-guide) says August hotfixes fixed Lingering for healers and stopped Unleashed Fire from pulling enemies you were not fighting.

## Open questions

- **Equip limit:** is it 5 runes (Blizzard's post) or 7 (Method, after the 12.1.7 additions)? Neither source states a total.
- **Spell ids:** I did not verify that 1279610 is Burning Haste, or the ids for Critical Power, Masterful Cunning, Lingering and Echoes. Check them with `dev-tools/wowdb2/bin/wowdb2`.
- **Icy Veins:** its Folio article returned HTTP 403, so there are no Icy Veins build recommendations.
- **Tank and healer builds:** no tank or healer raid builds were found from Icy Veins, Wowhead or Blizzard. The Method and Blizzard pages I read are from 12.0.7 and do not cover Season 2 tuning.
- **Raid core pick:** guides disagree between Unleashed Fire and Void-Touched Orbs. No Season 2 numbers settle it.
- **Hotfix claims:** the August Season 2 hotfix claims are unconfirmed against official patch notes.
- **Tier 6–7 unlock:** how these are unlocked, and whether they exist in the Season 2 live build, is unclear. Wowhead lists the 12.1.7 and 12.2.0 versions as PTR.
