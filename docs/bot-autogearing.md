# Bot autogearing (design + compiled data)

**Status:** data path implemented + verified 2026-09-25 (`tools/gear-compiler/`,
`local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql`); the runtime shipped as
**patch 0041** (weapon-slot / off-hand / quest-reward rules: 0054) — roadmap items 4 and 38
(`roadmap show 4`), `docs/history/framework-log.md` *bot gear run*. This file owns the data contract
and the rules the advisor implements.
**Companion:** [`bot-questing-strategy.md`](bot-questing-strategy.md) — the levelling route work this
feeds loot into.

## 1. Why

A levelling bot loots (`BotLootMgr`, patch 0011) and auto-sells junk, but never *wears* anything: a
fresh bot fights to level 60 in its starting rags, so every level-appropriate mob takes far longer
than it should and the "survives an unattended session" goal (M4) is out of reach. Deciding
*whether* a drop is an upgrade for a class + spec is what the ZygorGuidesViewer gear advisor already
does, and the addon ships that data inside the client we extract.

## 2. What the addon provides

| File | Role |
|---|---|
| `Data-Retail/Item-Statweights.lua` | per class + ruleset: `stats` (stat weights), `itemtypes` (usable item types **and armor-type level limits**), `primary` (primary stat) |
| `Item-ItemScore.lua` | `GetItemScore` (scoring), `IsValidItem` (usability), `GetItemDetails` (tooltip parsing), socket/gem scoring |
| `Item-Upgrades.lua` | `IsUpgrade` / `get_upgrade` (the equip decision), `ScanBagsForUpgrades`, `EquipFromBags` |
| `Code-Retail/Item-ItemScore.lua` | `GetValidSlots` (inventory type → slot), `CanPlayerDualWield` |

The statweights table has **53 rulesets**: 40 real specializations (13 classes; druid and demon
hunter have 4, so `1480` = Devourer is included) plus one `[5] = "BEFORE CHOOSING SPEC"` ruleset per
class. Ruleset index → spec id: index `1..4` is the class's specialization in
`ChrSpecialization.OrderIndex` order, index `5` the pre-spec case; the compiler resolves both
(index 5 → `100000 + class`), so **gear and rotation are keyed by the same id** —
`BotRotationMgr::GetRotationSpec` returns the class baseline id below level 10 and the class default
spec at 10+ (a specialization cannot be chosen before 10), and `BotGearMgr` scores with the matching
ruleset.

### 2.1 The rules the compiler mirrors

The scoring formula (`weight[stat]`, `armor`/`dps` valued at `whiteScoreWeight = min(positive
weight) × 0.1`), the armor-type **level limits** (`itemtypes[type] < 0` = "acceptable until level
`-limit`", × 0.9 from `-limit`, × 0.5 from `-limit + 10` — `CLOTH=-27` on a druid; `> 0` = a minimum
level, `TH_AXE=20` for an elemental shaman; **no row = not usable at all**), usability
(`ItemScore:IsValidItem`; cloaks level-1 for everyone; quest items protected) and the equip decision
(`Upgrades:IsUpgrade` + `get_upgrade`: scorable + valid + not blacklisted, slots from
`InventoryType`/`get_slots_by_type`, a 2H/1H mismatch cancels the swap, no item equipped or quality
≤ 1 at score 0 → upgrade, else **strictly higher**, uniqueness `CanUseUniqueItem`, dual-wield /
Titan's Grip `CanPlayerDualWield`) are verbatim in `docs/history/framework-log.md`, *Moved out of
docs/bot-autogearing.md (2026-09-28)*, with the worked examples.

## 3. What the server replaces the tooltip scan with

The addon regex-scans tooltips because a client addon has nothing else. TrinityCore builds a real
`ItemTemplate` per item (from `Item.db2` + `ItemSparse.db2`; item data is *not* in the world DB) with
everything the scoring needs:

| Zygor datum | Server source |
|---|---|
| stat values | `ItemTemplate::Stats[]` (`ItemStatType` = `ITEM_MOD_*`, `ItemStatValue`) |
| armor | `ItemTemplate::Armor` |
| DPS | `dmg_min1..dmg_max2`, `Delay` |
| sockets | `socketColor_1..3` |
| class / subclass / slot | `Class`, `SubClass`, `InventoryType` |
| level / class restrictions | `RequiredLevel`, `AllowableClass`, `AllowableRace` |
| uniqueness | `MaxCount`, `Itemset` |

The Zygor key → core data mapping is committed in `characters.bot_gear_stat_map` and
`characters.bot_gear_itemtype_map` (see the schema), so the runtime is data-driven: no Zygor key is
hardcoded in C++. `ITEM_MOD_LIFESTEAL` does not exist on this branch, so the (inert, ±0.01)
LIFESTEAL weight maps to `item_mod_type = 0`.

## 4. Compiled data (done)

```bash
tools/gear-compiler/compile_gear.py --check --coverage   # report only
tools/gear-compiler/import-gear.sh                       # compile + import
```

Verified 2026-09-25: `classes: 13, rulesets: 53, stat rows: 565, item-type rows: 411`, imported into
`characters`; every one of the 21 item-type keys matches real client items (`PLATE 2098 … WARGLAIVE
63`). The compiled data is derived from licensed addon content, is written to `build/gear/`
(git-ignored) and is never committed.

## 5. Runtime (`BotGearMgr`, shipped as patch 0041)

`sBotGearMgr` (`src/server/game/Bots/BotGearMgr.{h,cpp}`), ticked from `BotAI::UpdateAI()` next to
`sBotRotationMgr->UpdateBot()`: `Load()` reads `bot_gear_ruleset` / `bot_gear_stat_weight` /
`bot_gear_itemtype_weight` / `bot_gear_*_map`; `ScoreItem` / `IsUsable` / `IsUpgrade(bot, item,
spec_id) → (slot, delta)` implement §2.1; `TryEquipUpgrades(bot)` scans the bags and equips the best
candidate per slot, the replaced item going to a free bag slot or to `SellSurplus`. Hooks: after
`BotLootMgr::LootCreature`, on login (level/gear changed while offline) and on level-up
(`Player::GiveLevel` → `BotMgr`), plus the throttled `BotAI` scan. Equipping uses `Player::EquipItem`,
so durability, enchant sockets, stats recalculation and the equipment update packet behave as for a
human.

Config: `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced` (`worldserver.conf.dist`; the `Bot.*`
reference is the `wow-bot-config` skill). `SellSurplus` (patch 0062) sells what the *advisor* calls
unwearable, keeping anything `Evaluate` marks an upgrade or a `FutureUpgrade` — a type-level or
required-level gate, roadmap item 43 — and never quest/key/protected items (`ITEM_CLASS_QUEST` /
`ITEM_CLASS_KEY` / `ITEM_FLAG_NO_USER_DESTROY`), heirlooms or containers; heirloom-quality items are
ignored by scoring.

### Known approximations

* **Sockets/gems**: the addon scores a real gem per prismatic socket from its own gem database
  (`ItemScore:ScoreSocket`); we store the socket weights and count sockets but do not score
  individual gems (`BotLootMgr` does not loot gems anyway).
* **Item-level scaling** (heirlooms, `ItemSparse` scaling) is not modelled; template values are used
  as-is. **`caps`** (stat caps) exists only for Classic rulesets and is not compiled.
* We score the *bag* item, so a worn low-quality item is replaced only when the candidate is strictly
  better; no "keep a set for later" logic.

## 6. Verification

Verified live 2026-09-25 (patch 0041); the full record is `docs/history/framework-log.md` *bot gear
run* — the equip line `Bot 'Levelbot' equipped MACE (item 781) in slot 15: score 5.1 > 3.4` with
`character_inventory` agreeing, refusals by type (`MAIL`/`TH_AXE` for a frost mage, `MISCARM` for a
holy paladin) and for non-equipment, a refused agility weapon for a Frost mage (`WAND`/`TH_STAFF`
only) and a level-20 item for a level-10 bot, and `Bot.AutoGear.Enabled = 0` leaving the equipment
untouched.

## 7. Roadmap

**G0–G3 delivered** (patches 0041, 0054 — roadmap items 4 and 38 (`roadmap show 4`)): the compiled
data, the scoring/usability C++ (`.bots gear <botname>` prints a bag item's score), the equip hooks and
the weapon-slot rules. Open: **G4**'s greed/need half on group loot (the quest-reward half shipped as
patch 0082, item 59) and **G5**, the protected list — per-item/per-set protection
(`ItemScore.ProtectedGear` equivalent) plus a per-bot opt-out.
