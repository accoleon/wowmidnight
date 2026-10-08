# MidnightBotAI 4.8 vs our framework — the **ours** arm (open-world, same camp)

Slice `mbai-probe-ours` (branch `slice/mbai-probe-ours`, base `bots` `012e8296ec`), our `bots` tree,
our own framework's roster bots — **not** MidnightBotAI. MidnightBotAI's own arm lives in the
sibling slice `mbai-probe` (`MBI-PROBE.md` there); this document is the counterpart measurement and
the head-to-head.

## 1. What actually ran

* `./stack.sh new mbai-probe-ours --with-client` (bot pool 2/2, headless client, sway).
* Client logged in as the roster owner **Amelia** (account 1) and entered the world; driven only by
  `wow_client` (`grim` frames, `keyinject`/`wlrctl` input).
* Camp: **Fargodeep Mine, Elwynn Forest** (map 0) — the kobold camp at `(-9743, 96, 13)`, the
  known-good low-level camp of this stack. Entries **Kobold Miner 40** and **Kobold Tunneler 475**.
* Brought to the camp by console (`.bots teleport <bot> <x> <y> <z> [map]`, `Console::Yes`):
  * `Trailbot` (protection paladin, level 30) — from map 1107 to `(-9743, 96, 13)` map 0.
  * `Furybot` (fury warrior, level 34) — to `(-9745, 99.8, 12.7)` map 0.
  Both verified live with `.bots position`.
* `.bots goal <bot> none` on both (they are `questing` bots whose routes are in other zones, so an
  unrestrained goal would have walked them out of the camp).
* Amelia invited both bots: the client chat shows `You have invited Trailbot to join your group.` /
  `Trailbot joined the party.` (second invite: `Cannot find player 'Furybot' to do a busy invite.`,
  so the Furybot seat is **not** confirmed — see §5).

## 2. Measured numbers

### 2.1 The level each viewer is told for the same spawn (`.bots scaling`, a repo command)

Fargodeep camp, map 0. `spawn level` is the spawn's own (content tuning 73, band `[10..90]`); the
per-viewer line is what the core hands that viewer and every number it derives from it.

| creature | spawn level | Trailbot (lvl 30) | Furybot (lvl 34) | Amelia (lvl 18) |
|---|---|---|---|---|
| Kobold Miner (entry 40) | 30 | **level 30**, hp ×1.000, dmg ×1.000, armor ×1.000, kill XP 165 | — | **level 17**, hp ×0.369, dmg ×0.372, armor ×0.787, kill XP 89 |
| Kobold Tunneler (entry 475) | 30 | — | **level 33**, hp ×1.089, dmg ×1.110, armor ×1.039, kill XP 165 | **level 17**, hp ×0.369, dmg ×0.372, armor ×0.787, kill XP 89 |

Verbatim (console):

```
Creature 'Kobold Miner' (entry 40, guid Creature-0-1-0-0-40-0000000A69): spawn level 30, content tuning 73 of the spawn, and per viewer:
  'Trailbot' level 30, Chromie Time df (record 16, mask 0x200), flags[0] 1, sees the spawn: yes, attacking it: no
    spawn tuning 73 -> viewer tuning 3011, band [10..90] -> level 30, hp x1.000, dmg x1.000, armor x1.000, base kill XP 165
  'Amelia' level 18, Chromie Time cata (record 5, mask 0x9), flags[0] 1, sees the spawn: yes, attacking it: no
    spawn tuning 73 -> viewer tuning 3011, band [10..90] -> level 17, hp x0.369, dmg x0.372, armor x0.787, base kill XP 89
```

and, for the second entry:

```
Creature 'Kobold Tunneler' (entry 475, guid Creature-0-1-0-0-475-0000000367): spawn level 30, content tuning 73 of the spawn, and per viewer:
  'Furybot' level 34, ... -> level 33, hp x1.089, dmg x1.110, armor x1.039, base kill XP 165
  'Amelia' level 18, ... -> level 17, hp x0.369, dmg x0.372, armor x0.787, base kill XP 89
```

**Read-out:** the core scales this camp per viewer — a level-30 spawn is *level 30* to the level-30
bot, *level 33* to the level-34 bot and *level 17* to the level-18 owner, with hp/dmg/armor
multipliers applied for the non-cap viewers. A bot is therefore **never** out-levelled by its camp
here, and no damage needs to be invented for it; the "fabricate the hit" path MidnightBotAI needs is
not needed on our core for this scenario.

### 2.2 Our bots' gear at their own level (equipped, read from `character_inventory` + `ItemSparse`)

`Trailbot` (level 30, protection), equipped entries: head 8317, shoulder 14860, chest 10368,
waist 14856, legs 14859, feet 14799, wrist 8311, hands 14855, back 25038, mainhand 2079, offhand 14812.

| slot | item | ilvl | quality | req level |
|---|---|---|---|---|
| head | 8317 Alabaster Plate Helmet | **27** | uncommon | 21 |
| chest | 10368 Imbued Plate Armor | **29** | uncommon | 24 |
| waist | 14856 Vanguard Girdle | **27** | uncommon | 21 |
| back | 25038 Forest Shroud | **31** | uncommon | 26 |
| mainhand | 2079 Sergeant's Warhammer | **10** | uncommon | 6 |

**Read-out:** ~ilvl 27–31 armour and an ilvl-10 weapon — the natural, *un-boosted* levelling ladder
of a level-30 character (these are classic-era item ids; `ContentTuningID 0`, `ExpansionID 0`).
Compare MidnightBotAI's level cap table (`IlvlCapForLevel(70) = 210`, quality cap rare) and this
client's measured level-70 epic at **ilvl 350**: their boost walks a bot to the *cap for its level*,
ours plays the gear it actually earned.

### 2.3 Combat: what our bots did, and what they did not do

* **No combat of our bots' own was observed in the camp.** Both `.bots scaling` reads in §2.1 report
  `sees the spawn: yes, attacking it: no`; `.bots position` shows both bots standing on the camp's
  spawn points; the worldserver log holds **no** bot combat lines for the window
  (`grep 'closed on|out of melee|rotation|Bot ''` over the whole `Server.log` → only the login-time
  lines; see §5 for why a cast/melee attribution number cannot be produced here).
* The owner did fight and level (`Congratulations, you have reached level 18!`, `You loot 16 Copper`,
  `[Lunar Coin]`), i.e. the camp is live and hostile; the bots standing in it neither pulled nor
  assisted.
* **Capability gap (the head-to-head finding): outdoor party assist does not exist in our
  framework.** `BotAI::UpdatePartyAssist` has a single call site inside `BotAI::UpdateInstanceParty`,
  reached only under `HoldsRouteInInstance(me)` (`BotAI.cpp:414-423`); the non-instance branch calls
  `StopPartyAssist()` ("the assist is the in-instance party's behaviour"), a `Leveling` bot outdoors
  only runs `FollowPartyAnchor()`, and a `Questing` bot walks its own route. MidnightBotAI, by
  design, works an owner's targets in the open world. So "owner pulls in Elwynn, bots join" is not a
  scenario our framework can run today: it is an **instance** behaviour for us and an **open-world**
  one for them.
* **The instance path needs a real player *in the instance* too.** Teleporting `Trailbot` alone into
  The Stockade (map 34) with nobody else there, the console answered:
  ```
  Bot 'Trailbot' is inside instance map 34 (LFG state 'none'); holding guide route '...' at step 21/21 - no step skips, no cursor write, no moves
  Bot 'Trailbot' is inside instance map 34 with nobody to follow (its group has no real player on this map); holding position, its guide route stays frozen
  ```
  so even where `UpdatePartyAssist` exists it is gated on a *real player* being on that map; a
  bot-only instance is idle, and the owner could not be moved there (see §5).

### 2.4 Power, cooldowns, stacking/movement

* **Not measured — named, not narrowed.** No bot-initiated fight occurred (§2.3), and our
  per-hit metric logger (`BotCombatMetrics`, `Unit::DealDamage`) is gated by
  `Bot.Debug.CombatMetrics = 1` and reports *one summary per dungeon run*, so the open-world camp
  produced no attribution numbers either. Both bots sat still at `.bots goal none`; `.bots position`
  samples (Trailbot `(-9743.0, 96.0, 13.0)`, Furybot `(-9745.0, 99.8, 12.7)`) show them **not**
  stacked on each other and not kiting — an idle pose, not a tactical one.
* Our rotation *does* gate on power and cooldown (the DSL carries `power_pct`/`power` and
  ready/cooldown conditions — `BotRotationMgr.cpp:457-473`, `G_Power`, `G_PowerPct`, `G_Ready`), but
  a gate is not an observation: no cast happened in this window, so "our bots spend power and are
  gated by cooldowns" is stated as a **design fact from the tree, not a measured number** here.

## 3. Screenshots (our framework's bots and the owner, in this client)

All in `MBI-SHOTS/` inside this slice (1280x720 PNG, `grim`, sway backend, undecorated full-output
geometry verified by `wow_client geometry`). They show **our** `bots` branch's two bots, not
MidnightBotAI's.

| file | frame |
|---|---|
| `ours-01-both-bots-at-camp.png` | right after the console teleports: Amelia dying/at the camp with `-Trailbot` and `Furybot` nameplates in frame, kobold camp |
| `ours-02-owner-and-bots.png` | owner alive at the camp, `Trailbot` and `Furybot` both in frame; chat shows the console's `.bots position` output echoed in-game |
| `ours-03-loot-and-talents.png` | owner looting (`You loot 16 Copper`, `[Lunar Coin]`), `H3 Tamia Talenta`/talent prompt; bots still in frame |
| `ours-04-furybot-in-frame.png` | `Furybot` in frame with the owner at the mine entrance, `Kobold Tunneler says: Yipeee! Me run!` |
| `ours-05-party-invite-chat.png` | the party invite chat (`Trailbot has joined the party.`, `You invite Furybot.`) with both bots in the world |
| `ours-06-kobold-targeted.png` | a `Kobold Miner` with a hostile (red) nameplate/target on screen, `Trailbot` and `Furybot` in frame |

Honest caveat: **no frame shows a bot mid-attack.** The frames prove presence, party and proximity
to live hostile kobolds; they do not document bot combat, because none happened (§2.3).

## 4. What this arm can and cannot support

* **Support:** per-viewer mob level and the multipliers each bot is given (§2.1) — a number, from a
  repo command, for the "mob level the bot itself saw vs spawn level" row; our bots' equipped ilvl
  (§2.2); the outdoor-assist absence (§2.3, from the tree with the call site).
* **Cannot support (named):** open-world damage attribution for our bots, power/cooldown spend,
  and stacking/kiting under combat — no bot combat occurred, and our per-hit metric only summarises
  a *dungeon run*.

## 5. Traps hit while running this (for whoever repeats it)

* The harness overlay (default `launch`) draws a 1180x300 box at TOPLEFT over every frame;
  `/wth overlay` typed in-game toggles it off, which is cheaper than a `--no-harness` relaunch.
* Typing the owner's chat commands through `keyinject type` is unreliable in general: a
  34-character `.go xyz ...` line arrived scrambled (`[Amelia] says: he pla .gyo xyez -9 743 9a6
  13c 0tual`), a second `.go xyz 128 -23 0 34` (19 characters) never executed at all, while
  `/invite Trailbot` went through. Verification must be a *server* read (console/log), never the
  client's own echo.
* `.bots teleport <bot> x y z` **without** a map argument keeps the bot on its current map
  (Trailbot was teleported to map-0 coordinates *on map 1107* and stayed there); pass the map.
* The headless client lands on a **modal** character-select overlay: the button at the standard
  (640, 650) does not reach `Enter World`; clicking the button's own centre (~740, 660) does.
* This slice's DB template carries a *stale* saved position for the owner (map 34, The Stockade);
  the live client was in Elwynn. Read the client for position questions, not `characters` rows.
