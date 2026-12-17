# Nek'zali the Soulcoiler (DungeonEncounter 3470): the retail guide, and how ours compares

Nek'zali is the first boss of The Venomous Abyss raid finder wing 3316, The Soulcoilers. This document sets out
what retail players do on this fight, mechanic by mechanic and role by role. It draws on two narrated guide videos,
a retail raid finder run, the stored retail reference kill and the client DB2. It then checks our boss script and
the bots' encounter policy against that picture, without running a game stack. The boss-script and bot-tactic
fixes for this encounter start from the gap list at the end.

Retail numbers are raid finder (difficulty 17) unless a line says otherwise. Video B's tooltips show normal or
heroic amounts; they are quoted only to show what each spell does.

## 1. Sources

### Videos

| id | url | what it is | window used | media file (reference/media/) | sha256 |
|---|---|---|---|---|---|
| A | <https://www.youtube.com/watch?v=S9gpwDAzYGE> | narrated normal and raid finder guide, one narrator ("V") | 0:00-4:31 (all of it) | `nekzali-guide-S9gpwDAzYGE.mp4` | `6cb2baa469fcd893f34b692ccb12e5ffc1c5e21e9bc5b4e86f98c9175cd12459` |
| B | <https://www.youtube.com/watch?v=c_nOTzW1sJ0> | narrated wing-1 guide, normal and heroic footage with spell tooltips, mechanics first and then duties by role | 0:15-4:22 (Nek'zali); The Twin Fangs follow from 4:22 | `nekzali-guide-b-c_nOTzW1sJ0.mp4` | `84710de2c0a6bd7cf524c288a5a424dd061bd0d938019de3c8ecc7eb85994f79` |
| G | <https://www.youtube.com/watch?v=fHeIvIFODbA> | a retail raid finder run of the wing, no narration | 0:59-4:55 (the Nek'zali pull to the kill) | `venomous-abyss-lfr-wing1-fHeIvIFODbA.mp4` | `95fccb61a9d0c5bee4491a657949db814d4815be7de6c05ee129f1230abb67be` |

Speech, OCR and frames of these videos are in the main checkout under `docs/evidence/i1385/`. That directory is
not tracked; the files are working copies:

- A: `nekzali-guide-recon/transcript.txt` (whisper), `ocr.txt`, `frames/guide-*.jpg`;
- B: `nekzali-playbook/video-b/transcript.txt`, `frames/b-*.jpg` and the contact sheets `frames/sheet-*.jpg`;
- G: `lfr-wing1-recon/ocr-hits.json` (OCR seconds per spell and unit name), `retail/*.jpg`,
  `paired-entry-stage1-intermission-stage2.jpg` (retail on the left, ours on the right).

**How far each guide can be trusted.** Video B's mechanics agree with the DB2 text and the reference kill. Where
A and B disagree, B is right. Video A gets the overall rules right (keep everything out of the well, drop Essence
Rend at the edge, deal with the adds) but several of its details are wrong:
- it calls the Echoes of Jawae "Watchers";
- it names the enrage "Soul Coil Overlord" (the spell is Uncoiled Rage 1284034);
- it says Anguished Echoes leave toxic pools (1294846 has no lingering area);
- it has the raid "soak highlighted circles" in the Intermission (the reference kill has no such spell);
- its tank swap at 2-3 stacks is not what raid finder tanks do (the tank swap entry below).

### Retail data

- **Reference kill**: `docs/reference/wcl/3470-raid-finder-nekzali.txt`, report `Qd8PDF6ZC7MtLWXG#22`. A
  25-player raid finder kill in 192.0 s with no deaths and no wipe before it. Raid damage taken was 418.6 k/s
  (418.6 is the sum of the ability rows; the header rounds it to 419). The cast times below come from that file
  and from the same fight's enemy cast events: `begincast` and `cast` with source and instance. Those events are
  in the read-only cache `$RUNTIME_ROOT/cache/wcl/c80e0983….json`; no Warcraft Logs query was sent for this
  document.
- **Eleven more raid finder kills**, analysed earlier for positions, soakers, swaps, Bloodlust and healer
  cooldowns: `docs/evidence/i1385/nekzali-playbook/{retail-summary.json,wcl-playbook.json,wcl-targets.txt,
  wcl-hollowing-rend.txt}` (main checkout) and `docs/evidence/i1385/run32-nekzali-flame-amani-cooldowns/
  wcl-findings.txt`.
- **Timers and per-ability probes over kills of several difficulties**: `docs/evidence/i1385/run24-nekzali/
  wcl-nekzali-timers.txt`, `retail-ability-probe.txt`, `wcl-anguished-echoes.txt`.
- **Energy and stage times**: `docs/evidence/i1385/run20-nekzali-mechanics/wcl-nekzali-energy-waves.txt`.

All of these are on the `bots` branch.

### Spell facts

`dev-tools/wowdb2/bin/wowdb2 spell --encounter 2888` (Nek'zali, JournalEncounter 2888) prints each encounter spell's
name, text, cast time, cooldown, duration, range and effects (radius, period, base points, trigger spell) per
difficulty; `wowdb2 spell <id...>` prints chosen spells. `docs/reference/venomous-abyss-wcl/nekzali_spells.py` is a thin
call of it.

### Our pulls

The two pulls nearest the reference kill's length, on the slice branches' raid finder bots:

- **P1** `docs/evidence/i1716/pull-3470-e1.txt` / `.json` (`bots` branch): a kill in 203.5 s on the `bots` build.
- **P2** `docs/evidence/i1723/pull-encounter-1-baseline.txt` and `-vs-ref.txt` (slice/i1723 tree): a kill in
  202.2 s. Inferred, not checked: P2 is that slice's baseline build. It already pulses Uncoiling all through
  Stage Two (2046 hits of 1292315), which only slice/i1723's `spell_nekzali_uncoiling_overflow` does, while its
  Possession Barrage and Soul Transfer numbers still match the `bots` code. Its Uncoiling row is therefore not the
  `bots` behaviour.

The comparison script is `docs/evidence/i1723/scripts/vs_ref.py` (slice/i1723).

## 2. The fight in one timeline (reference kill)

| t (s) | event | spell |
|---|---|---|
| 0.0-3.0 | Soulcoil Ignition precast (3 s) | 1293664 |
| 3.0-7.0 | Soulcoil Ignition: 5 Soulcoil Rites (3, 4, 5, 6, 7 s), energy 0 -> 25; Anguished Echoes land around players 7-17 s | 1285681, 1288772, 1294846 |
| 15.0 | Essence Rend on 4 players (a 5 s pull, then a 15 s damage over time) | 1287426 / 1287427 / 1287434 |
| 28.0-34.0 | Possession Barrage, 6 s cast at the active tank | 1284103 |
| 40.0 | Restless Amani: three pairs rise 52.7, 53.8 and 55.2 s | 1295397, 1287533 |
| 55.0 | Essence Rend (second) | 1287426 |
| 55.5-57.1 | 50% health: Ritual of Awakening (1.5 s cast). She retreats to the Soulcoil Well | 1295124 |
| 66.6-74.6 | Summoner Jawae: Soul Transfer (8 s) | 1293211 |
| 67.6 | two Echoes of Jawae summoned, one on each side of the well (about 49 yd from its centre) | 1289902 |
| 67.6-82.6 | Echo 1: Soul Transfer (15 s); a blast as it completes | 1292248, 1295085 |
| 78.6 | Ritual of Awakening aura and Tether of Awakening on her (the Warcraft Logs Intermission phase begins) | 1289683, 1289696 |
| 85.6-93.1 | Echo 1: Hungering Pyre (mark, then a 7.5 s cast). Slithering Flame on every non-soaker | 1294742, 1289855, 1294933 |
| 102.2-117.2 | Echo 2: Soul Transfer | 1292248 |
| 120.2-127.7 | Echo 2: Hungering Pyre | 1289855 |
| 131.9 | both Echoes dead: Stage Two, Uncoiling (5 s cast). Energy -> 0, then it rises | 1290003 |
| 144.9-150.0 | Invoke (5 s): a Soulcoil Rite and Entwined Step | 1299673, 1293497 |
| 155.0 | Restless Amani (Stage Two): pairs at 167.1, 168.3 and 169.7 s | 1287533 |
| 176.9-182.9 | Possession Barrage | 1284103 |
| 192.0 | kill | |

In longer kills the same cadence carries on:
- Soulcoil Ignition again 72-74 s after the first, if the Intermission has not started yet;
- Possession Barrage every 36 s in Stage One (28, 64, 99, 135 s);
- in Stage Two, Invoke at +13 s and then every 48 or 32 s in turn, and Possession Barrage at +45 s and then
  every 28 or 52 s in turn (`run24-nekzali/wcl-nekzali-timers.txt`).

Across the eleven kills the boss holds 27-41% health when Stage Two begins (median 38.6%; energy-waves file).
The raid takes 9-23% of her health in the roughly 21 s between the Ritual cast and the Tether.

In video G the Ritual of Awakening shows at 2:27, the Echoes of Jawae at 2:37-3:43, Uncoiling at 3:44 and Invoke at
3:55-4:38 (OCR seconds in `ocr-hits.json`).

## 3. Mechanics

Share = the ability's part of the reference kill's 418.6 k/s raid damage taken. Player-caused rows (Blessing of
Dawn, Shadow Word: Death, Refraction, Stretch Time: 2.5% together) are left out. Amounts are DB2 base points: the
server scales them by difficulty and item level, so only their ratios mean anything.

### Soulcoil Well (1284032; areatrigger 41698, tick 1285623 -> 1290390) - 0.5%

- **When.** It opens on the pull and stays the whole fight, at the centre of the arena.
- **Who and how.** Anyone standing in it takes Shadow damage every second. A player who dies in it gets
  Soulcoiled (1290361). Soulcoiled is a 60 s aura that walks the player's spirit to the waters, where it is
  sacrificed and starts a Soulcoil Rite (DB2 text).
- **What players do.** "Never let anything fall into that well. That means players, spirits, and adds alike" (A
  0:40-0:50).
- **On failure.** A Soulcoil Rite: raid damage and 5 energy.

### Soulcoil Rite (1288772; energy 1288773; passive 1284033) - 31.7%, the largest share

- **When.** It is started by every Soulcoil Ignition tick, every Restless Amani that reaches the well, every
  Invoke and every Soulcoiled player.
- **Who and how.** Shadow damage to every player, plus a damage over time that lasts 44 s and stacks. It also
  gives Nek'zali 5 energy. B 0:52-1:02: "A soul coil rite grants the boss 5 energy, deals a burst of raid damage,
  and then applies a stackable dot that lasts for 44 seconds."
- **What players do.** Healers plan for it. The healer raid cooldowns of the eleven kills come a median 34.7 s after
  the Ignition precast, 35.5 s after the Ritual and 32.0 s after Invoke (run32 `wcl-findings.txt`).
- **On failure.** At 100 energy Nek'zali casts Uncoiled Rage (1284034, a 5 s cast): +500% damage, +150% attack and
  movement speed, immune to taunt. That is the wipe. In the reference kill no Amani reaches the well and no player
  dies, so the only Rites are the 5 from Ignition and the 1 from Invoke.

### Soulcoil Ignition (precast 1293664, 3 s; channel 1285681, 4 s with a 1 s period -> 1287301)

- **When.** At 0 s, and again 72-74 s later if the Intermission has not started.
- **Who and how.** A Soulcoil Rite every second, 5 in all (3-7 s; energy 25 when it ends, every kill). "During the
  channel, Anguished Echoes emerge from the well" (DB2). B 1:13-1:19: "This invokes the Soul Coil right every
  second for 4 seconds, so every time the boss uses Ignition, expect some heavy raid damage."
- **What players do.** Healers spend cooldowns. Everyone dodges the Anguished Echoes.

### Anguished Echoes (missile 1295585 at 4 yd/s -> 1295586 -> 1294846) - 2.5%

- **When.** Throughout each Soulcoil Ignition, and in the Uncoiling cast. Retail hits come at 7-17 s and at 116-137 s
  (`wcl-anguished-echoes.txt`).
- **Who and how.** Each missile flies at a player's spot. It hits within 5 yd of where it lands, deals Shadow
  damage and knocks the player back. Retail landing spots range from 5 to 68 yd from the well.
- **What players do.** B 1:19-1:27: "multiple circles will be sent out that need to be avoided. They deal some
  damage and knock you backwards." A 1:41-1:52: "sidestep the line of travel so that you don't take unnecessary
  damage or get pushed into the well."
- **On failure.** The hit and the knockback, which can throw a player into the well.

Video G (`retail/soulcoil-ignition-discs-t66-t232.jpg`) shows the cyan landing discs under the clumped raid
during Ignition.

### Essence Rend (1287426 -> line 1287427, 5 s -> 1287434, 15 s) - 1.9%

- **When.** At 15 s, then 40 s later in Stage One. In Stage Two at about +54.5 s, then every 80 s.
- **Who and how.** It hits 4 players. Each target is pulled toward a spirit for 5 s, then knocked away and given a
  15 s magic damage over time that can be dispelled. B 1:27-1:43: "you'll be pulled towards it for about 5
  seconds. Then it's going to knock you backwards and apply its debuff. This debuff lasts for 15 seconds but it is
  dispellable."
- **What players do.** Carry the debuff to the outer wall and have it dispelled there. B: "You want to go and drop
  this debuff along the outside wall." A 2:06-2:13: "Marked players should step toward the outer edge of the room
  before the debuff drops so that the add spawns away from the center." Retail falls off at 9-52 yd from the
  well's centre. Many are dispelled in the first 1-5 s of the damage over time (`wcl-hollowing-rend.txt`).
- **On failure.** The Latent Cultist rises in a bad spot (the next entry).

### Latent Cultist (1287198 -> burst 1292899 6 yd; lingering area 1288554; also 1289985 / areatrigger 42390) - 13.9% area, 0.4% burst

- **When.** Wherever Essence Rend ends, whether it runs out or is dispelled.
- **Who and how.** A 6 yd Shadow burst. Then a spirit stays for the rest of the fight. It deals Shadow damage every
  second and slows everyone in it by 40%. B 1:43-1:53: "it spawns a latent cultist and leaves a permanent ground
  effect that rotates slowly around the room. If you get hit by this, it deals damage and slows you by 40%."
- **Stage Two.** Invoke's Entwined Step (1293497) moves the spirits: "Latent Cultists reenact an ancient ritual,
  repositioning around the Soulcoil Well" (DB2). B 3:35-3:44: "now causes those cultists to reposition around the
  room, so it doesn't really matter as much where you're dropping them".
- **Damage.** The area is the third-largest damage source of the reference kill. Retail logs show hundreds of
  1288554 applications per kill (269 in one 264 s kill; `retail-ability-probe.txt`). The moving spirits sweep
  through the raid; players do not simply stand in a fixed pool.

### Restless Amani (1295397 / 1289919 -> summon 1290322 of 261509; Gravebound Advance 1287533)

- **When.**
  - Stage One: the cast at 40 s, then every 68.5 s. The pairs rise 12.7, 13.9 and 15.2 s after it.
  - Intermission: one wave 59.2 s into the Ritual, only while both Echoes still live.
  - Stage Two: at +22.5 s, then every 40 s.
  - The reference kill has 12 Amani (two waves). In fast kills the Intermission starts before the 40 s cast and no
    Amani rise in Stage One.
- **Who and how.** The spirits rise from the lit sarcophagi round the outer floor (B 1:53-2:02) and walk straight
  to the well. Gravebound Advance absorbs magic damage up to 25% of the Amani's maximum health and keeps it from
  dying while it holds. "These spirits beeline for the well until their magic shield is broken. Once their shield
  breaks, then they will pursue after players and can be tanked. You're going to want to group them up as much as
  possible and AoE them all down" (B 2:00-2:16).
- **What players do.** A 2:16-2:34: "rely on crowd control, slows, roots and knockbacks to keep them away while
  burning them down quickly." Retail Amani die a median 28.9 yd from the well's centre. Ranged players deal 46% of
  the damage on them, melee 24% (`retail-summary.json`).
- **On failure.** An Amani at the well "instantly sacrifices itself and powers up the boss" (A 2:41-2:47): a
  Soulcoil Rite. Each Amani death also brings Corpse Blight.

### Corpse Blight (1294729 burst; 1307939 damage over time, 15 s, stacking) - 1.6% + 2.2%

- **When.** Every Restless Amani death.
- **Who and how.** Plague damage to all players, plus a 15 s damage over time that stacks.
- **What players do.** Nothing: it is the price of killing the adds. Healers plan for it.

### Hollowing Strikes (passive 1284110 -> 1284109, 15 s, stacking) - 2.0%

- **Who and how.** Her melee swings stack it on the tank. Each stack deals Shadow damage every 3 s and cuts healing
  and absorbs received by 5%. Its stack effects name "Very Hollowed" (1284121) at 8 stacks and "VERY, Very Hollowed"
  (1284122) at 12, by the DB2 effect values. B 2:13-2:21: "The boss's melee attacks apply a stacking debuff that deals damage every 3 seconds and
  reduces healing and absorption effects received by 5% for 15 seconds."
- **What players do.** The tanks swap (the tank swap entry in section 4). In raid finder the stacks run high: a
  holding tank reaches 10-23 stacks before the other takes over (`wcl-hollowing-rend.txt`).

### Possession Barrage (1292036 -> 1284103, 6 s cast, then 2 s at 0.5 s -> 1292034) - 17.0%, the second-largest share

- **When.** At 28 s and then every 36 s in Stage One. In Stage Two at +45 s and then every 28 or 52 s in turn.
- **Who and how.** The cast targets her primary target, which is the active tank in all 18 retail casts checked
  (`wcl-targets.txt`). After the cast she launches echoes toward that target. Each echo bursts on impact and hits
  **every player**, and the farther the echo travelled the less damage it does. B's tooltip at 2:28 (normal or
  heroic): "inflicting 197764 Shadow damage to all players. This damage is reduced the farther each echo travels."
  DB2 1292034 is a 300 yd area around the impact point.
- **What players do.** B 2:26-2:42: "The boss begins this 6 second cast and you want to run away from her as far
  as you can. She sends out spirits that once they reach you they explode dealing raid damage. The damage of those
  spirits is reduced based off of how far they have to travel in order to reach you. You're going to be swapping
  after each of these barrages." Tanks' duty, B 3:44-3:50: "Run away from the raid when possession barrage starts
  to be cast. Swap after each barrage."
- **On failure.** A short run means a heavy raid-wide hit.

### Ritual of Awakening (1295124, 1.5 s; aura 1289683; Tether of Awakening 1289696)

- **When.** At 50% health.
- **Who and how.** She goes to the well's centre. Summoner Jawae casts Soul Transfer (1293211, 8 s) and two Echoes of
  Jawae are summoned (1289902) 10.5 s after the Ritual cast. 21.5 s after the Ritual cast the Ritual of Awakening
  aura and Tether of Awakening (-99% damage taken) land on her. They stay until both Echoes die. B 2:41-2:52: "At
  50% HP, Nexali retreats to the well, goes immune, and summons in two Echoes of Jawe. The raid needs to defeat both
  of these adds to end the intermission."
- **What players do.** Keep hitting her until the Tether lands. The eleven kills take her from 50% to a median 38.6%
  before Stage Two (27-41%), and the reference kill's damage done is 223.0 M on Nek'zali and 85.9 M on the two
  Echoes. Then kill one Echo at a time (A 3:20-3:30: "DPS should focus on one Watcher at a time"). The healers'
  raid cooldowns come about 35 s after the Ritual.

### Echo of Jawae (263050): Soul Transfer (1292248, 15 s -> blast 1295085) - 3.7%

- **When.** The first Echo begins at once (67.6-82.6 s). The second begins 34.6 s after the first (102.2-117.2 s).
- **Who and how.** "A surge of soul energy then inflicts 351581 Shadow damage to players caught in the blast"
  (B tooltip at 2:57, normal or heroic). The blast hits the players near the Echo when the cast completes. Its
  radius is not in the DB2 (1295085 is a single-target effect cast by script).
- **What players do.** B 2:52-2:58: "She activates one of these at a time with Soul Transfer. Make sure you're
  standing out of this effect once the cast finishes."

### Echo of Jawae: Hungering Pyre (mark 1294742 -> 1289855, 7.5 s, split within 10 yd) - 4.4%; Slithering Flame (1294933, 20 s in raid finder) - 7.5%

- **When.** 3 s after each Soul Transfer completes: 85.6-93.1 s and 120.2-127.7 s.
- **Who and how.** A soak circle on the Echo's active tank. The damage is split evenly over the players within
  10 yd. Every player outside it takes Slithering Flame: a hit and 20 s of fire damage in raid finder (8 s on
  heroic). B 2:58-3:13: "This is a soak circle that is placed on the active tank. All melee should help soak this
  to split up the damage. Range players not in the soak circle will be hit by an 8 second dot."
- **Retail soakers.** Median 11 per Pyre (6-15): 2 tanks, 7 melee, 1 ranged, 1 healer. About 13 Slithering Flame
  applications per Pyre, none on a soaker (`retail-summary.json`, run32 `wcl-findings.txt`).

### Uncoiling (1290001 / 1290003, 5 s cast; overflow 1307890 -> 1292315 every 0.85 s) - 5.4%

- **When.** Stage Two, from the death of the second Echo.
- **Who and how.** It empties her energy, then she gains energy over time. Retail: 1 energy every 2-3 s after the
  cast, plus 5 for each Invoke. The well overflows and deals raid-wide Shadow damage every 0.85 s until she dies.
  B 3:23-3:28: "The boss will continuously pulse raid-wide shadow damage from uncoiling until she dies." The
  Uncoiling cast also sends out Anguished Echoes.
- **What players do.** Burn her: "a DPS race before the boss enrages" (B 0:36-0:43); "damage ramps the longer
  phase 2 lasts" (B 4:07-4:13). Both guides say to save Bloodlust for this stage (A 3:51-3:55, B 3:19-3:22). Retail
  raid finder groups do not: 9 of 11 kills cast Bloodlust at the pull (2-7 s), one at 184 s, one not at all
  (`retail-summary.json`).

### Invoke (1299673, 5 s; Entwined Step 1293497)

- **When.** Stage Two at +13 s, then every 48 or 32 s in turn.
- **Who and how.** A Soulcoil Rite (5 energy and the raid damage), and the Latent Cultists move round the well.
- **What players do.** Healers time a raid cooldown about 32 s after it. Players move out of the repositioned spirits.

### Melee - 2.7%

Mostly the boss's swings on her tank, plus the swings of the Echoes and of the Restless Amani whose barrier has
broken (both are tanked, B 2:02-2:16 and 2:58-3:05). Warcraft Logs' Melee row does not say which unit swung.

## 4. Tactics by role

Distances are from the well's centre, as medians over the eleven retail kills, per stage (`retail-summary.json`).
Ours stand at the distances in the `stand` rule.

| role | Stage One | Intermission | Stage Two |
|---|---|---|---|
| tank | 15.0 | 30.4 | 17.8 |
| melee | 11.5 | 41.6 | 14.9 |
| ranged | 27.8 | 27.8 | 27.0 |
| healer | 22.8 | 28.7 | 26.1 |

The boss stands 4-20 yd from the well's centre (median 10) at 30-60 s. The Echoes stand about 49 yd from it, on
opposite sides of the well. In video G (pull at 0:59, frames t66-t232) the raid stays in one clump on the boss at
the well's edge through Stage One.

### Tank

- **Stage One position.** Hold Nek'zali on the outer ring, clear of the well: "Keep Nexali positioned far enough
  from the central well so that ranged players and healers have plenty of room to move around the outer ring
  without accidentally stepping into the pit" (A 1:22-1:35). Retail tanks stand about 15 yd from the well's centre.
- **Possession Barrage.** The cast is at you. Run away from her, and from the raid, as far as you can during the
  6 s cast; the farther the echoes fly, the less the whole raid takes (B 2:26-2:42, 3:44-3:50).
- **Tank swap.**
  - B 2:38-2:42, 3:47-3:50: swap after each Possession Barrage. That fits the timeline: the cast targets the active
    tank and comes every 36 s, and Hollowing Strikes lasts 15 s.
  - A 1:15-1:22: "a simple taunt swap at 2-3 stacks". That is the normal-difficulty advice and too early for
    raid finder.
  - Retail raid finder tanks take over at 10-23 stacks, about once a stage: at about 40 s after the first barrage,
    or not until the Intermission (`wcl-hollowing-rend.txt`).
- **Restless Amani.** Pick them up once their barrier breaks and gather them for area damage (B 2:00-2:16). "Try to
  keep the boss and the echoes near the adds for extra cleave damage" (B 3:50-3:56).
- **Intermission.** "Tanks need to pick these up immediately" (A 3:15-3:20). The active Echo's tank carries the
  Hungering Pyre; stand with the melee so they can share it. Retail tanks stand about 30 yd from the well's centre,
  at the Echoes.
- **Stage Two.** As Stage One, with a barrage at +45 s. Uncoiled Rage makes her immune to taunt, so the swaps must be
  done before 100 energy.

### Healer

- **Raid cooldowns.** "Expect heavy raid damage during soul coil ignition and the 44 seconds after" (B 4:00-4:07).
  Retail healers spend their raid cooldowns about 35 s after the Ignition precast, the Ritual and Invoke. By then
  the Rite's 44 s damage over time and Corpse Blight have stacked up.
- **Dispel.** "Dispel essence rend targets when they are near the outside wall" (B 3:56-4:01). Retail dispels often
  come in the first seconds of the damage over time.
- **Intermission.** "Expect constant bursts of damage during the intermission": Soul Transfer, the Hungering Pyre
  split and 20 s of Slithering Flame on about 13 players per Pyre.
- **Stage Two.** The damage ramps the longer Stage Two lasts (B 4:07-4:13): Uncoiling never stops, and each Invoke
  adds another 44 s Rite stack.
- **Position.** 22-29 yd from the well's centre, on the boss's side.

### Melee damage dealers

- **Stage One.** Stack on the boss (retail 11.5 yd from the well's centre). Cleave the Restless Amani once their
  barrier breaks (A 2:34-2:42: "any Legion Cultists left behind by Essence Rend need to be cleaved down alongside the
  walking spirits"; whisper misheard "Latent").
- **Intermission.** Go to the active Echo (retail 41.6 yd from the well's centre) and soak every Hungering Pyre:
  "All melee should help soak this" (B 3:05). Retail Pyre soakers are mostly melee (7 of a median 11). Melee deal 41%
  of the damage on the Echoes. Be out of the Soul Transfer blast when its 15 s cast completes, then step back in for
  the Pyre 3 s later.
- **Defensives.** "pop defensives during the intermission soaks and dots" (B 4:20-4:23).

### Ranged damage dealers

- **Position.** On the outer ring, about 27-28 yd from the well's centre in every stage.
- **Restless Amani.** They are the top priority: "The adds are the top priority. Knock them back and kill them
  before they reach the center well" (B 4:13-4:20). Slow, root, stun or knock them back while their barrier holds
  (A 2:25-2:34). The barrier absorbs magic damage only, so physical damage breaks it as well. Ranged players deal
  46% of the retail damage on the Amani.
- **Intermission.** Stay out of the Pyre unless the soak is short. Every non-soaker takes Slithering Flame, and
  the guides accept that ranged take it.
- **Stage Two.** Burn the boss. Keep killing the Amani: they still walk to the well, and Rites now come on top of
  the Uncoiling energy.

### Everyone

- Never enter the well, and do not die in it (A 0:40-0:50).
- Sidestep the Anguished Echoes discs during Soulcoil Ignition and Uncoiling.
- Carry Essence Rend to the outer wall before it ends (A 2:06-2:13; B 1:43, 4:20).
- Walk out of the slowly moving Latent Cultist spirits. In Stage Two, Invoke moves them.
- Bloodlust: both guides save it for Stage Two (A 3:51-3:55; B 3:19-3:22). Retail raid finder groups cast it at
  the pull.

## 5. Audit of ours

Files:
- the boss script `trinitycore/src/server/scripts/QuelThalas/TheVenomousAbyss/boss_the_venomous_abyss.cpp`
  (`bots` branch, `4c609eb5f1`), cited as `cpp:LINE`;
- the bot policy, block 3470 of `dungeon_guides/the-venomous-abyss.guide`, cited as `guide:LINE`;
- the bot code under `trinitycore/src/server/game/Bots/`.

### 5.1 Boss script, mechanic by mechanic

| mechanic | implemented | timing against retail | targeting against retail | ours / ref damage (P1, P2) |
|---|---|---|---|---|
| Soulcoil Well | yes: cast on engage `cpp:787`, ground effect 41698/41880 ticking 1290390 every 1000 ms `cpp:4765-4766` | retail | retail | 1.13, 2.11 (bots stand in it) |
| Soulcoiled (a player who dies in the well walks in and starts a Rite) | **no** (1290361 is not in the script) | - | - | - |
| Soulcoil Rite and energy | yes `cpp:818-832`: 1288772 plus 1288773 (+5), Uncoiled Rage at 100 `cpp:834-840` | retail | retail | 1.07, 1.08 |
| Soulcoil Ignition | yes `cpp:1051-1065` with `spell_nekzali_soulcoil_ignition` `cpp:4231`: precast at 0 s, 5 Rites at 3-7 s, next precast 72.8 s and then 71.9 s after the last | retail (0, 72.8 s) | retail | (in Rite) |
| Anguished Echoes | yes `cpp:994-1015`: 2 missiles per Ignition or Uncoiling tick at random players' spots, 1294846 where they land `cpp:4318-4354`; announced to the bots `cpp:1012` | retail windows | retail. The count of 2 per tick is a fit, not a retail fact | 0.81, 1.56 |
| Essence Rend | yes `cpp:1066-1069`, `cpp:984-988`, `cpp:1160-1165`, `cpp:4358-4372`: 15 s, then every 40 s; Stage Two +54.5 s, then every 80 s; 5 s line, then the 15 s damage over time | retail | retail (4 players) | 0.72, 0.53. **The pull toward the spirit and the knockback (B 1:27-1:43) have no code**: 1287427 is applied as a plain aura (a dummy with misc value 42174) and 1287434's effect 0 triggers 1287264, a dummy named Latent Cultist; which spell moves the player is not established |
| Latent Cultist burst | yes `cpp:4261-4296`: 5.1 s after Essence Rend ends, 6 yd | retail delay | retail | 0.00, 0.00 (the bots stay clear of the burst) |
| Latent Cultist area | **partial**: a **stationary** 6 yd area (areatrigger 42081) at the bearer's spot that lasts until the encounter ends `cpp:4767-4768`, `cpp:4796-4797` | the area does not move; Invoke's **Entwined Step is not implemented** (1293497 is not in the script) | **not retail**: the retail spirits rotate slowly round the room and are moved again by each Invoke (B 1:43-1:53, 3:35-3:44; DB2 1293497). 1289985 (an aura carrying areatrigger 42390) points to a moving unit carrying the area. That reading comes from the spell data and is unconfirmed | **0.003, 0.14** of 13.9% |
| Restless Amani | yes `cpp:1079-1106`, `cpp:1027-1038`, `cpp:1203-1279`: pairs at +12.7/13.9/15.2 s, every 68.5 s in Stage One and 40 s in Stage Two; the Intermission wave only while both Echoes live | retail | partly retail: they rise at the sarcophagus points `cpp:710-714` and walk straight to the well `cpp:1226`. When the barrier breaks the Amani attacks the **nearest player** `cpp:1268` and then follows its threat list `cpp:1271-1272`; retail Amani "pursue after players and can be tanked" | (target health matches) |
| Gravebound Advance | yes `cpp:4246-4257`: absorb 25% of maximum health; cannot die while it holds `cpp:1250-1254` | - | retail | - |
| Corpse Blight | yes: the burst 1294729 from the Amani `cpp:1245`; the damage over time 1307939 put on **every living player** by the boss for each Amani death `cpp:933-937` | retail | retail: per death the tick counts match (retail 853 ticks for 5 deaths, P2 1964 for 12), so the excess is in the amount per hit | **1.53-1.83** (damage over time), **1.74-1.86** (burst) |
| Hollowing Strikes | yes `cpp:785`, `cpp:4425-4440` | retail | retail | 0.57, 0.54 |
| Possession Barrage | **partial** `cpp:1070-1078`, `cpp:4375-4422`: 28 s and then every 36 s in Stage One, +45 s and then 28/52 s in Stage Two; cast at her victim `cpp:4380` | retail | **not retail**: `spell_nekzali_possession_barrage_bolt` keeps only the players within **5 yd** of the impact point `cpp:4406-4422`. Retail hits every player, with less damage the farther the echo travelled; the **distance falloff is not implemented** | **0.09, 0.03** of 17.0% |
| Ritual of Awakening, Tether | yes `cpp:860-876`, `cpp:1110-1154`: the Ritual cast at 50%; she walks to the well at +1.5 s; Tether stacks per living Echo at +21.5 s; until then she takes damage down to a 10% floor `cpp:842-858` | the Tether is retail (+21.5 s). The Echoes are summoned **1.5 s early** (+10.5 s from the cast start `cpp:871`; retail is +10.5 s from the cast end) | retail | - |
| Summoner Jawae's Soul Transfer (1293211, 8 s) | no (cosmetic as far as the logs show) | - | - | - |
| Echo of Jawae | yes `cpp:1117-1130`, `cpp:1283-1351`: about 49 yd from the well's centre, one on each side (retail 49.1 yd); **passive and rooted** `cpp:1295-1296` | - | the Echo does not swing; retail Echoes are tanked (part of the 10x Melee gap) | Melee 0.14, 0.10 of 2.7% |
| Soul Transfer (Echo, 15 s) | cast `cpp:1320` | first at once; second 31.5 s after the summon `cpp:1129` (retail 34.6 s after the first starts) | **no blast**: 1295085 is never cast on `bots` | **0, 0** of 3.7% |
| Hungering Pyre | yes `cpp:1321`, `cpp:1324-1346`, `cpp:4459-4511`: mark plus 7.5 s cast on the Echo's highest-threat player, split within 10 yd, Slithering Flame on every non-soaker | **15 s after Soul Transfer starts, which is when that cast is ending, not 3 s after it as on retail.** P2 shows **1 Pyre of 2** (one `hungering_pyre` note); the other cast fails while Soul Transfer is still casting (slice/i1723 moves the Pyre to 18 s) | retail (the active tank) | Pyre 0.24, 0.26 of 4.4%; Slithering Flame 0.83, 0.69 of 7.5% |
| Uncoiling | **partial** `cpp:886-912`, `cpp:4299-4315`: the 5 s cast ticks 1292315 and Anguished Echoes; energy goes to 0, then +1 at 2, 2, 2, 3 s steps `cpp:1172-1181` | the energy rate is retail | **the overflow 1307890 (raid damage every 0.85 s until she dies) is missing on `bots`**; slice/i1723 adds it | **0.10** (P1, `bots`); 1.63 (P2, with the slice's overflow) of 5.4% |
| Invoke | yes `cpp:1166-1171`, `cpp:4443-4455`: +13 s, then 48/32 s; Rite on completion | retail | the Rite is retail; **Entwined Step missing** | (in Rite) |

Being changed on slice/i1723 and not on `bots`: Possession Barrage hits every player (without distance falloff), a
Soul Transfer blast within 8 yd of the Echo (radius not confirmed by retail data), the Uncoiling overflow, and the
Pyre 3 s after Soul Transfer.

### 5.2 Bot policy (block 3470) and the code it relies on

| retail tactic | ours | where |
|---|---|---|
| Hold the boss on the outer ring, about 10-15 yd from the well's centre; ranged 28 yd and healers 23 yd on her side | **present**: boss 10 yd, west; ranged 28; healers 23; the arcs | `guide:31`; stand code `BotAI::UpdateStandSpot` |
| Never enter the well | **present**: the 8 yd no-go disk that no stand, chase or walk crosses | `guide:30`; `BotEncounter.cpp:440-500`, `BotAI.cpp:818-907` |
| Sidestep Anguished Echoes | **present**: announced impacts plus the ground-hazard dodge | `cpp:1012`; `BotHazardMgr.cpp:2499` |
| Essence Rend: carry it to the outer wall; dispel it there | **present**: drop 30 yd or more from the centre; dispel at 30 yd and 8 yd clear of others, or with 8 s left; the burst spot avoided 5.1 s | `guide:32`; `BotAI.cpp:8496-8499`, `BotEncounter.cpp:525`, `BotEncounter.cpp:928-947` |
| Walk out of the Latent Cultist spirits | **present for a fixed area** (the generic hostile-areatrigger dodge). No rule for spirits that move, because ours do not move | `BotHazardMgr.h` (area trigger scan) |
| Restless Amani are the damage dealers' first priority; slow, root, stun or knock them back while the barrier holds | **partial**: priority mark and spread over the walking Amani; tactics grip (tank, damage), stun, slow (8 s gap) and root (12 s gap, unslowed only). **No knockback rule**, although the verb exists; the guides name knockbacks first | `guide:25-26`, `guide:40-43`; `BotEncounter.cpp:421-438`, `BotEncounter.cpp:949`, `BotEncounter.cpp:1211`; `BotRotationMgrTick.cpp:6523`; `BotAI.cpp:3489`, `BotAI.cpp:12066` |
| Amani whose barrier broke: the tank gathers them and the raid cleaves | **missing**: a broken Amani attacks the nearest player `cpp:1268`; no rule sends a tank to it or groups them (the "broken Restless Amani are no mark" change takes them off the marks) | - |
| Keep damage on Nek'zali after 50% until the Tether lands (retail median 38.6% at Stage Two) | **missing**: the Echo is the first priority as soon as it is summoned, 10.5 s into the Ritual, and the boss walks into the well. P2 reaches Stage Two at 45.4% against the retail median 38.6% | `guide:24`; `BotAI.cpp:12162`, `BotAI.cpp:12222` |
| Tanks pick up the Echoes; kill one Echo at a time | **present**: the shield rule (tanks fight the marked adds while she carries 1289696) and "mark only the first Echo" | `guide:27`; `BotAI.cpp:12162-12230` |
| Step out of the Soul Transfer blast when the 15 s cast completes | **missing** (no walk-out or soak-avoid rule for 1292248; no blast on `bots`) | - |
| Soak Hungering Pyre: the active tank plus all melee (retail median 11) | **partial**: the 10 nearest non-tank members; tanks are not counted, the members are not picked by role | `guide:28`; `BotAI.cpp:12736-12760` |
| Possession Barrage: the targeted tank runs away from **her** as far as possible | **partial**: the target walks 30 yd away **from the other members**, and the other tank taunts when the cast lands on the active tank. The rule measures distance from the raid, not from the boss, and 30 yd is a fixed number. Neither matters now (the bolt only hits within 5 yd); it will once the barrage hits every player | `guide:33`; `BotAI.cpp:12514`, `BotAI.cpp:12564-12600`, `BotAI.cpp:13018` |
| Tank swap after each Possession Barrage (B); raid finder tanks take over at 10-23 stacks | **partial**: a taunt at 6 Hollowing Strikes stacks, held while Possession Barrage casts. It is keyed on the stack count, not on the barrage | `guide:29`; `BotAI.cpp:3304` |
| Healer raid cooldowns about 35 s after Ignition, Ritual and Invoke | **present**: from 28 to 40 s after each | `guide:34-36`; `BotEncounter.cpp:511`, `raid_cooldown_window` in the healer rotations |
| Personal defensives in the Intermission soaks and damage over time | **no encounter rule**; only what each rotation does on its own | - |
| Bloodlust: the guides save it for Stage Two; retail raid finder casts it at the pull | ours casts it at the pull (any target with 5 M health or more), as retail raid finder does | `bot_rotations_dsl/voidspark/262_elemental.dsl:48` and the other Bloodlust/Heroism/Time Warp rules |
| Keep the boss and the Echoes near the adds for cleave | **missing** | - |

The run notes these rows rest on are written by the script (`BotEncounterReport::Note` at `cpp:812`, `cpp:829`, `cpp:838`,
`cpp:972`, `cpp:4277`, `cpp:4498`) and summarised in each pull report's "Encounter notes".

## 6. Gaps, ordered by retail damage share and wipe risk

| # | gap | retail share | ours/ref (P1, P2) | wipe risk | owner |
|---|---|---|---|---|---|
| 1 | **Possession Barrage hits only within 5 yd of the impact** (`cpp:4406-4422`); retail hits every player, less the farther the echo travels. Remove the filter (slice/i1723 does) and add the distance falloff | 17.0% | 0.09, 0.03 | medium: without the falloff, the barrage at full damage on 25 players is a raid-wide hit every 36 s | boss script |
| 1b | With 1 fixed: the targeted tank runs **far from the boss** (not 30 yd from the raid), and the tanks swap after each barrage | (same) | - | high once 1 lands | bot tactic |
| 2 | **Latent Cultist spirits are stationary and Entwined Step is missing** (`cpp:4767-4768`, `cpp:4796-4797`); retail spirits rotate slowly round the well and Invoke moves them | 13.9% | 0.003, 0.14 | low to medium (a 40% slow and steady damage) | boss script (needs the retail movement: 1289985 / areatrigger 42390, the orbit speed and radius from a frame study of video B 1:43-1:53) |
| 2b | Dodge moving spirit areas, and walk out after each Invoke | (same) | - | - | bot tactic |
| 3 | **Uncoiling overflow missing on `bots`** (no 1307890); slice/i1723 adds it but measures 1.63x: check the per-tick amount against DB2 (0.85 s period) | 5.4% | 0.10 (`bots`), 1.63 (slice) | medium: Stage Two damage ramps | boss script |
| 4 | **Second Hungering Pyre fails**: the Pyre starts as Soul Transfer is still casting (`cpp:1321`); retail starts it 3 s after Soul Transfer ends | 4.4% Pyre, 7.5% Slithering Flame | 0.24-0.26, 0.69-0.83 | low | boss script (slice/i1723 has the fix) |
| 4b | Pyre soak by role: the active tank plus the melee (retail median 11: 2 tanks, 7 melee); ours takes the 10 nearest non-tank members | (same) | - | low | bot tactic |
| 5 | **Soul Transfer blast missing** (1295085 never cast); its radius is not in the DB2 | 3.7% | 0, 0 | low | boss script (slice/i1723 adds 8 yd, unconfirmed) |
| 5b | Step out of the blast as the 15 s cast completes, then back in for the Pyre | (same) | - | low | bot tactic |
| 6 | **Boss kept at too much health into Stage Two**: ours turns to the Echo as soon as it is summoned (45.4% at Stage Two against the retail median 38.6%), so Stage Two lasts longer under Uncoiling and the rising energy | - (a fight-length gap) | - | **high once 3 lands**: a longer Stage Two means more Uncoiling and more energy toward Uncoiled Rage | bot tactic (keep the boss a damage target until Tether of Awakening lands; mark the Echo only once the Tether holds) |
| 7 | **Melee far too low**: the Echoes are passive and rooted (`cpp:1295-1296`) and never swing; the boss's own melee is low too | 2.7% | 0.14, 0.10 | low | boss script |
| 8 | **Corpse Blight 1.5-1.9x**: the burst and the damage over time are both about 1.8x with the same Amani count (12) and the same ticks per death as retail, so each hit is too large; check their damage scaling | 3.8% | 1.53-1.83, 1.74-1.86 | low | boss script |
| 9 | Essence Rend's 5 s pull toward the spirit and its knockback are missing (`cpp:4358-4372`, `cpp:1160-1165`) | 1.9% | 0.72, 0.53 | low | boss script |
| 10 | Broken Restless Amani: the tank gathers them and the raid cleaves; ours attack the nearest player and are no mark | - | - | low (Amani reaching the well is the real risk, and in P2 none did) | bot tactic (and the script's `AttackStart` on the nearest player `cpp:1268`) |
| 11 | No knockback tactic for the walking Amani, which both guides name first | - | - | low | bot tactic (`tactic knockback walking_add`) |
| 12 | Soulcoiled (a player who dies in the well walks in and starts a Rite) missing | - | - | low (needs a death in the well) | boss script |
| 13 | Hollowing Strikes 0.54-0.57 and the swap rule at 6 stacks (retail raid finder 10-23) | 2.0% | 0.57, 0.54 | low | boss script (amount), bot tactic (swap after each barrage) |
| 14 | Echo summon 1.5 s early (`cpp:871`), second Soul Transfer 3.1 s early (`cpp:1129`) | - | - | none | boss script |
| 15 | Soulcoil Well taken 1.1-2.1x: bots stand in it more than retail players do | 0.5% | 1.13, 2.11 | low | bot tactic |

The largest share, Soulcoil Rite (31.7%), already matches (1.07-1.08), and in P2 no Restless Amani reached the
well. The energy race to Uncoiled Rage is therefore not at risk today. It becomes the main risk if gaps 1 and 3 land
without 1b and 6.
