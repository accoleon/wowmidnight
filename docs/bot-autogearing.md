# Bot autogearing (design + compiled data)

**Status:** data path implemented + verified 2026-09-25 (`tools/gear-compiler/`,
`local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql`); the runtime
`BotGearMgr` is designed here and not written yet.
**Companion:** [`bot-questing-strategy.md`](bot-questing-strategy.md) — the
levelling route work this feeds loot into.

## 1. Why

A levelling bot loots (`BotLootMgr`, patch 0011) and auto-sells junk, but it
never *wears* anything: a fresh bot fights to level 60 in its starting rags, so
every level-appropriate mob takes far longer than it should and the "survives an
unattended session" goal (M4) is out of reach. Deciding *whether* a dropped item
is an upgrade for a specific class + spec is exactly what the ZygorGuidesViewer
gear advisor already does, and the addon ships that data inside the client we
already extract.

## 2. What the addon provides

| File | Role |
|---|---|
| `Data-Retail/Item-Statweights.lua` | per class + ruleset: `stats` (stat weights), `itemtypes` (usable item types **and armor-type level limits**), `primary` (primary stat) |
| `Item-ItemScore.lua` | `GetItemScore` (scoring), `IsValidItem` (usability), `GetItemDetails` (tooltip parsing), socket/gem scoring |
| `Item-Upgrades.lua` | `IsUpgrade` / `get_upgrade` (the equip decision), `ScanBagsForUpgrades`, `EquipFromBags` |
| `Code-Retail/Item-ItemScore.lua` | `GetValidSlots` (inventory type → slot), `CanPlayerDualWield` |

The statweights table has **53 rulesets**: 40 real specializations (13 classes;
druid and demon hunter have 4, so `1480` = Devourer is included) plus one
`[5] = "BEFORE CHOOSING SPEC"` ruleset per class.

Ruleset index → spec id: index `1..4` is the class's specialization in
`ChrSpecialization.OrderIndex` order, index `5` is the pre-spec case. The
compiler resolves both (index 5 → `100000 + class`), so **gear and rotation are
keyed by the same id**: `BotRotationMgr::GetRotationSpec` returns the class
baseline id below level 10 and the class default spec at level 10+ (a
specialization cannot be chosen before 10), and `BotGearMgr` scores with the
matching ruleset.

### 2.1 Scoring (`ItemScore:GetItemScore`)

```
score = Σ  item_stat_value × weight[stat]            (unweighted stats → 0)
      + armor × (weight.ARMOR      or whiteScoreWeight)
      + dps   × (weight.DAMAGE_PER_SECOND or whiteScoreWeight)
      + sockets (prismatic sockets add a gem score)
whiteScoreWeight = min(positive weight) × 0.1
```

* `whiteScoreWeight` is how the addon keeps armor/DPS relevant for casters: a
  ruleset that has no explicit ARMOR/DPS weight still values them slightly.
* Armor types carry a **level limit** instead of a weight: `itemtypes[type] < 0`
  means "acceptable until level `-limit`"; the score is then × 0.9 from level
  `-limit` and × 0.5 from `-limit + 10` (the "grace period"). E.g. `CLOTH=-27`
  on a druid: cloth is tolerated until 27, undervalued after, halved after 37.
* `itemtypes[type] > 0` is a minimum level for that type (`TH_AXE=20` for an
  elemental shaman: no two-handed axes before 20). A type with **no row is not
  usable at all**, which is how the addon keeps a warrior out of cloth.
* `primary` marks the class/spec primary stat (str/agi/int).

### 2.2 Usability (`ItemScore:IsValidItem`)

Cloaks are level-1 for everyone. Otherwise the type must be in `itemtypes`; a
negative limit invalidates the item at `-limit`; a positive value is a minimum
level. Then class restriction, spec restriction and item minimum level are
checked. Quest items are "protected": `Upgrades:IsUpgrade` always equips them.

### 2.3 Equip decision (`Upgrades:IsUpgrade` + `get_upgrade`)

* Candidate must be scorable, valid, and not user-blacklisted.
* Slots come from `InventoryType` (`get_slots_by_type`): 1H weapons → main hand
  + off hand, 2H weapons → main hand, rings/trinkets → two slots, thrown →
  off hand.
* A 2-hand/1-hand mismatch against the item currently in that slot cancels the
  swap.
* No item equipped → always an upgrade. Equipped item of quality ≤ 1 with score
  0 → any positive score wins. Otherwise the candidate must score **strictly
  higher** than the equipped item.
* Uniqueness (`CanUseUniqueItem`) is checked before equipping.
* Dual-wield / Titan's Grip (`CanPlayerDualWield`): Frost DK, rogue, demon
  hunter, Windwalker monk, Enhancement shaman, Feral/Guardian druid at level
  10+; Fury warrior at 14+ with Titan's Grip (2-handers in both hands). Rogue
  subtlety treats non-dagger 1-handers as off-hand only.

## 3. What the server replaces the tooltip scan with

The addon regex-scans item tooltips because a client addon has nothing else.
TrinityCore builds a real `ItemTemplate` per item (from `Item.db2` +
`ItemSparse.db2`; item data is *not* in the world DB) with everything the scoring
needs:

| Zygor datum | Server source |
|---|---|
| stat values | `ItemTemplate::Stats[]` (`ItemStatType` = `ITEM_MOD_*`, `ItemStatValue`) |
| armor | `ItemTemplate::Armor` |
| DPS | `dmg_min1..dmg_max2`, `Delay` |
| sockets | `socketColor_1..3` |
| class / subclass / slot | `Class`, `SubClass`, `InventoryType` |
| level / class restrictions | `RequiredLevel`, `AllowableClass`, `AllowableRace` |
| uniqueness | `MaxCount`, `Itemset` |

The Zygor key → core data mapping is committed in `characters.bot_gear_stat_map`
and `characters.bot_gear_itemtype_map` (see the schema), so the runtime is
data-driven: no Zygor key is hardcoded in C++.

`ITEM_MOD_LIFESTEAL` does not exist on this branch, so the (inert, ±0.01)
LIFESTEAL weight maps to `item_mod_type = 0`.

## 4. Compiled data (done)

```bash
tools/gear-compiler/compile_gear.py --check --coverage   # report only
tools/gear-compiler/import-gear.sh                       # compile + import
```

Verified 2026-09-25: `classes: 13, rulesets: 53, stat rows: 565, item-type rows:
411`, imported into `characters`; every one of the 21 item-type keys matches real
client items (`PLATE 2098 … WARGLAIVE 63`), and spot checks give
`72 Fury → primary STRENGTH, STRENGTH 2.28, DPS 8.79, CLOTH/LEATHER/MAIL -27`,
`64 Frost → primary INTELLECT`, `1480 Devourer` present.

The compiled data is derived from licensed addon content, is written to
`build/gear/` (git-ignored) and is never committed.

## 5. Runtime design (`BotGearMgr`, patch 0023 — not implemented yet)

New singleton `sBotGearMgr` in `src/server/game/Bots/BotGearMgr.{h,cpp}`, ticked
from `BotAI::UpdateAI()` next to `sBotRotationMgr->UpdateBot()`:

```
Load()                     bot_gear_ruleset / bot_gear_stat_weight /
                           bot_gear_itemtype_weight / bot_gear_*_map → memory
ScoreItem(ItemTemplate*, spec_id)
    Σ stat values × weight, armor/DPS at whiteScoreWeight (± explicit weight),
    socket count × socket weight, then the armor-type level multiplier
IsUsable(ItemTemplate*, Player*, spec_id)
    type present in bot_gear_itemtype_weight, min-level/limit checks,
    AllowableClass/RequiredLevel, CanUseItem()
IsUpgrade(bot, item, spec_id) → (slot, delta)
    target slot(s) from InventoryType; 2H/1H + dual-wield rules;
    unique-equipped check; compare against the equipped item(s)
TryEquipUpgrades(bot)      throttled scan of the bags, equip the best candidate
                           per slot, replaced item → free bag slot or SellSurplus
```

Config (documented in `worldserver.conf.dist`):

| Option | Default | Meaning |
|---|---|---|
| `Bot.AutoGear.Enabled` | `1` | Equip armour/weapon upgrades from the bags |
| `Bot.AutoGear.MinQuality` | `1` | Ignore items below this quality |
| `Bot.AutoGear.SellReplaced` | `1` | Auto-sell the replaced item instead of keeping it in the bags |

Hooks: after `BotLootMgr::LootCreature` (an upgrade should be worn immediately,
not after the next scan), on login (level/gear changed while offline), and on
level-up (`Player::GiveLevel` → `BotMgr`), plus the throttled `BotAI` scan as a
catch-all. Equipping uses the core path (`Player::EquipItem`) so durability,
enchant sockets, stats recalculation and the equipment update packet behave
exactly as for a human; the previous item is moved to a bag slot and, if the
bags are full, sold through the existing `BotLootMgr::SellSurplus` path.

Quest items are never sold (`SellSurplus` protects `ITEM_CLASS_QUEST` /
`ITEM_CLASS_KEY` / `ITEM_FLAG_NO_USER_DESTROY` / heirloom quality / containers),
and heirloom-quality items are ignored by scoring, which mirrors the addon's
heirloom protection. Since patch 0062 the sale is the *advisor's* verdict rather
than a quality ceiling: `SellSurplus` keeps anything `Evaluate` calls an upgrade
or a `FutureUpgrade` (a type-level or required-level gate) and sells the rest, so
the bags cannot silt up with duplicate or never-worn gear (roadmap item 43).

### Known approximations

* **Sockets/gems**: the addon adds a real gem score per prismatic socket from its
  own gem database (`ItemScore:ScoreSocket`). We store the socket weights and
  count sockets, but do not score individual gems; gems are not looted by
  `BotLootMgr` anyway.
* **Item-level scaling** (heirlooms, `ItemSparse` scaling) is not modelled; the
  template values are used as-is.
* **`caps`** (stat caps) exists only for Classic rulesets and is not compiled.
* We score the *bag* item, so a low-quality item the bot is already wearing is
  replaced only when the candidate is strictly better; no "keep a set for later"
  logic.

## 6. Verification plan (for the runtime)

1. Give a level-10 bot a bag item that is clearly better for its spec
   (`.additem`-style console helper or a loot drop) and confirm the log line
   `Bot 'X' equipped <item> (score a > b) in slot N` plus
   `characters.character_inventory` showing the slot.
2. Confirm the *wrong* item is refused: a cloth item for a warrior (type not in
   `itemtypes`), an agility weapon for a Frost mage (`WAND`/`TH_STAFF` only), a
   level-20 item for a level-10 bot.
3. Confirm the armour-type transition: a level-30 druid stops considering cloth
   (CLOTH limit -27) while a level-20 druid still does.
4. Confirm no regression on an ungeared bot: `Bot.AutoGear.Enabled = 0` must
   leave the equipment untouched.

## 7. Roadmap

| # | Milestone | Deliverable |
|---|---|---|
| **G0** | Compile the advisor data | ✅ 2026-09-25: `bot_gear*` tables, 53 rulesets / 565 stat weights / 411 item-type rows, coverage checked against `Item.db2` |
| **G1** | Scoring + usability in C++ | `BotGearMgr::ScoreItem` / `IsUsable`, unit-smoke via `.bots gear <botname>` (prints the score of the item in a bag slot) |
| **G2** | Equip upgrades from the bags | loot/login/level hooks, replaced item to bag or auto-sell, `Bot.AutoGear.*`, verified per §6 |
| **G3** | Weapon-slot rules | dual-wield / Titan's Grip / rogue off-hand / relic + ranged slots, mirroring `Code-Retail/Item-ItemScore.lua` |
| **G4** | Quest-reward and roll awareness | pick the *scored best* quest reward instead of the first one; greed/need on group loot |
| **G5** | Protected list | per-item/per-set protection (`ItemScore.ProtectedGear` equivalent) plus a per-bot opt-out |
