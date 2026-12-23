"""The fixture world: raw tables as the server holds them, built by small helpers. The quests that carry a real id
hold the facts of a diagnosed stall (entries, spawns, flags, factions); no guide text is copied."""
import sqlite3
from collections import defaultdict

SCHEMA = {
    "characters": {
        "bot_guide_step": "id source guide faction step_order action quest_id objective_index npc_id npc_ids "
                          "gameobject_id item_id spell_id map_id world_x world_y loc_source gossip_option_id "
                          "gossip_option_text ding_level bound",
        "bot_guide_map": "id race class faction min_level max_level source guide kind priority enabled",
        "bot_guide_next": "source guide next_guide", "bot_guide_class": "guide class source",
        "bot_guide_valid": "source guide cond_id",
        "bot_guide_step_jump": "step_id ord target_guide", "bot_guide_step_defect": "owner ref_id kind",
    },
    "world": {
        "quest_template": "ID QuestType ContentTuningID Flags AllowableRaces StartItem RewardSpell LogTitle RewardItem1 "
                          "RewardItem2 RewardItem3 RewardItem4 ItemDrop1 ItemDrop2 ItemDrop3 ItemDrop4 "
                          "RewardChoiceItemID1 RewardChoiceItemID2 RewardChoiceItemID3 RewardChoiceItemID4 "
                          "RewardChoiceItemID5 RewardChoiceItemID6",
        "quest_template_addon": "ID AllowableClasses SourceSpellID PrevQuestID NextQuestID ExclusiveGroup ScriptName",
        "quest_objectives": "ID QuestID Type Order StorageIndex ObjectID Amount Flags Description",
        "creature": "guid id map npcflag", "gameobject": "guid id map",
        "creature_template": "entry KillCredit1 KillCredit2 name faction npcflag AIName ScriptName",
        "creature_template_difficulty": "Entry DifficultyID ContentTuningID LootID",
        "creature_template_gossip": "CreatureID MenuID",
        "gossip_menu_option": "MenuID GossipOptionID OptionText ActionMenuID SpellID",
        "gameobject_template": "entry type name AIName ScriptName Data0 Data1 Data3 Data10 Data26 Data30 Data33",
        "gameobject_questitem": "GameObjectEntry ItemId", "creature_questitem": "CreatureEntry ItemId",
        "npc_vendor": "entry item ExtendedCost type", "npc_spellclick_spells": "npc_entry spell_id",
        "smart_scripts": "entryorguid source_type id event_type action_type action_param1 action_param2",
        "creature_summon_groups": "summonerId summonerType entry",
        "vehicle_template_accessory": "entry accessory_entry", "vehicle_accessory": "accessory_entry",
        "event_scripts": "id command datalong", "creature_template_spell": "CreatureID Spell",
        "spell_linked_spell": "spell_trigger spell_effect", "spell_area": "spell",
        "areatrigger_involvedrelation": "id quest",
        "areatrigger_template_actions": "AreaTriggerId ActionType ActionParam",
        "areatrigger": "SpawnId AreaTriggerCreatePropertiesId IsCustom",
        "areatrigger_create_properties": "Id IsCustom AreaTriggerId IsAreatriggerCustom",
        "serverside_spell_effect": "SpellID Effect EffectItemType EffectTriggerSpell EffectMiscValue1",
        **{t + "_loot_template": "Entry ItemType Item Chance GroupId MinCount" for t in (
            "creature", "gameobject", "reference", "spell", "item", "fishing", "skinning", "pickpocketing", "disenchant",
            "mail", "milling", "prospecting")},
    },
    "hotfixes": {"spell_effect": "ID SpellID Effect EffectItemType EffectTriggerSpell EffectMiscValue1"},
}
TEXT = {"source", "guide", "faction_", "action", "npc_ids", "loc_source", "gossip_option_text", "next_guide",
        "target_guide", "owner", "kind", "LogTitle", "ScriptName", "Description", "name", "AIName", "OptionText"}
NULLS = {"quest_id", "npc_id", "gameobject_id", "item_id", "spell_id", "map_id", "gossip_option_id", "ding_level",
         "world_x", "world_y", "target_guide", "npc_ids", "gossip_option_text", "objective_index"}
DB_OF = {t: db for db, tables in SCHEMA.items() for t in tables}


class World:
    def __init__(self):
        self.rows = defaultdict(list)
        self.effects = [dict(ID=1, SpellID=1, Effect=6, EffectAura=139, EffectMiscValue1=1080)]
        self.order = defaultdict(int)

    def add(self, table, **values):
        cols = SCHEMA[DB_OF[table]][table].split()
        assert set(values) <= set(cols), (table, set(values) - set(cols))
        row = {c: None if c in NULLS else "" if c in TEXT else 0 for c in cols}
        self.rows[table].append({**row, **values})

    def npc(self, entry, spawn=None, faction=14, flag=0, credit=0, loot=0, tuning=7, script="", ai=""):
        self.add("creature_template", entry=entry, KillCredit1=credit, name="Npc%d" % entry, faction=faction,
                 npcflag=flag, ScriptName=script, AIName=ai)
        self.add("creature_template_difficulty", Entry=entry, ContentTuningID=tuning, LootID=loot)
        if spawn is not None:
            self.add("creature", guid=entry, id=entry, map=spawn, npcflag=None)

    def go(self, entry, type_, spawn=None, **data):
        self.add("gameobject_template", entry=entry, type=type_, name="Object%d" % entry, **data)
        if spawn is not None:
            self.add("gameobject", guid=entry, id=entry, map=spawn)

    def loot(self, store, entry, item, **kw):
        self.add(store + "_loot_template", **{**dict(Entry=entry, Item=item, Chance=100, MinCount=1), **kw})

    def option(self, npc, option, text="", spell=0):
        self.add("creature_template_gossip", CreatureID=npc, MenuID=npc)
        self.add("gossip_menu_option", MenuID=npc, GossipOptionID=option, OptionText=text, SpellID=spell)

    def effect(self, spell, effect, misc=0, item=0, trigger=0):
        self.effects.append(dict(ID=len(self.effects) + 1, SpellID=spell, Effect=effect, EffectItemType=item,
                                 EffectTriggerSpell=trigger, EffectMiscValue1=misc))

    def step(self, guide, action, quest=None, index=None, source="zygor", faction="Both", at=0, **kw):
        self.order[guide] += 1
        n = len(self.rows["bot_guide_step"]) + 1
        self.add("bot_guide_step", id=n, source=source, guide=guide, faction=faction, step_order=self.order[guide],
                 action=action, quest_id=quest, objective_index=index, map_id=at, world_x=1, world_y=1,
                 loc_source="zone", **kw)

    def quest(self, ident, objectives=(), rows=(), guide=None, races=0, title="", start_item=0, tuning=7, **addon):
        """`objectives` are (type, object[, flags]); `rows` are (action, index, {columns}). The quest is accepted
        and turned in around its rows, in its own guide `Q<id>` unless `guide` names one."""
        self.template(ident, objectives, races, title, start_item, tuning, **addon)
        guide = guide or "Q%d" % ident
        self.step(guide, "accept", ident)
        for action, index, cols in rows:
            self.step(guide, action, ident, index, **cols)
        self.step(guide, "turnin", ident)

    def template(self, ident, objectives=(), races=0, title="", start_item=0, tuning=7, flags=0, **addon):
        self.add("quest_template", ID=ident, LogTitle=title or "Quest%d" % ident, AllowableRaces=str(races),   # wider than a sqlite integer
                 StartItem=start_item, ContentTuningID=tuning, Flags=flags)
        self.add("quest_template_addon", ID=ident, **addon)
        for i, (typ, obj, *flag) in enumerate(objectives):
            self.add("quest_objectives", ID=ident * 10 + i, QuestID=ident, Type=typ, Order=i,
                     StorageIndex=-1 if typ == 15 else i, ObjectID=obj, Amount=1, Flags=flag[0] if flag else 0)

    def write(self, directory):
        for db, tables in SCHEMA.items():
            con = sqlite3.connect(str(directory / (db + ".db")))
            for table, cols in tables.items():
                cols = cols.split()
                con.execute("CREATE TABLE `%s` (%s)" % (table, ", ".join("`%s`" % c for c in cols)))
                con.executemany("INSERT INTO `%s` VALUES (%s)" % (table, ", ".join("?" * len(cols))),
                                [tuple(r[c] for c in cols) for r in self.rows[table]])
            con.commit()
            con.close()

    def db2(self):
        """table -> records, for the fake wowdb2."""
        def faction(ident, own, group, friend, enemy, friends=()):
            return dict(ID=ident, Faction=own, FactionGroup=group, FriendGroup=friend, EnemyGroup=enemy,
                        **{"Friend%d" % i: f for i, f in enumerate(friends, 1)})
        return {
            "SpellEffect": self.effects,
            "ItemEffect": [dict(ID=1, SpellID=9001), dict(ID=2, SpellID=470799)],
            "ItemXItemEffect": [dict(ID=1, ItemEffectID=1, ItemID=8001), dict(ID=2, ItemEffectID=2, ItemID=224119)],
            "FactionTemplate": [faction(1, 1, 3, 2, 12), faction(2, 2, 5, 4, 10), faction(7, 7, 0, 0, 0),
                                faction(14, 14, 8, 0, 1), faction(35, 31, 0, 1, 0, [31]), faction(68, 68, 4, 4, 2),
                                faction(1971, 1080, 0, 1, 0, [1080])],
            "Faction": [dict(ID=31, ReputationIndex=-1), dict(ID=68, ReputationIndex=17),
                        dict(ID=1080, ReputationIndex=-1)],
            "ContentTuning": [dict(ID=7, MinLevel=1, MaxLevel=10), dict(ID=8, MinLevel=0, MaxLevel=0, MinLevelType=2,
                                                                        MaxLevelType=2)],
            "AreaTrigger": [dict(ID=501)],
        }


KILL, ITEM, OBJECT, TALK, TRIGGER, BAR, ENTER = 0, 1, 2, 3, 10, 15, 19
PART = 0x40


def diagnosed(w):
    """Quests a live bot stalled on."""
    # Umbric stands there friendly and nothing credits him; Faloria and the lockbox have no spawn.
    w.npc(236687, spawn=0, faction=35)
    w.npc(241674, faction=35)
    w.go(542854, 10)
    w.quest(90494, [(KILL, 236687), (KILL, 241674), (OBJECT, 542854)],
            [("objective", 1, {}), ("talk", 2, dict(npc_id=241674)), ("click", 3, dict(gameobject_id=542854))])
    # The only sources of the item are two creatures without a spawn.
    for npc in (254690, 249421):
        w.npc(npc, loot=npc)
        w.loot("creature", npc, 253869)
    w.quest(92022, [(ITEM, 253869)], [("collect", 1, dict(npc_id=254690, item_id=253869))])
    # Five chests with loot id 0; a kill credit nothing gives.
    w.npc(247932, faction=35)
    for i in range(5):
        w.go(556758 + i, 3, spawn=None if i == 0 else 0)
        w.add("gameobject_questitem", GameObjectEntry=556758 + i, ItemId=246910 + i)
    w.quest(91493, [(ITEM, 246910), (ITEM, 246911), (KILL, 247932)],
            [("collect", 1, dict(gameobject_id=556758, item_id=246910)),
             ("collect", 2, dict(gameobject_id=556759, item_id=246911)), ("objective", 3, {})])
    # Two vendors without a spawn, the third stands there and sells nothing.
    for npc, spawn, flag in ((249436, None, 0x80), (249437, None, 0x80), (249426, 0, 2)):
        w.npc(npc, spawn=spawn, faction=35, flag=flag)
    w.add("npc_vendor", entry=249436, item=254280, type=1)
    w.quest(92023, [(ITEM, 254280), (ITEM, 254282)],
            [("buy", 1, dict(npc_id=249436, item_id=254280)), ("buy", 2, dict(npc_id=249426, item_id=254282))])
    # A quest giver whose guide row picks an option it does not have.
    w.npc(242433, spawn=0, faction=35, flag=2, credit=239685)
    w.quest(86637, [(KILL, 239685)], [("talk", 1, dict(npc_id=242433, gossip_option_id=133784))])
    # A progress bar whose parts are all without a spawn, and one whose killers are friendly as well.
    for npc in (239866, 240120, 240121):
        w.npc(npc)
    w.quest(86638, [(BAR, 0), *((KILL, n, PART) for n in (239866, 240120, 240121))],
            [("kill", 1, dict(npc_id=239866, npc_ids="239866,240120,240121"))])
    for npc, credit in ((236372, 240397), (236374, 240397), (237344, 240398)):
        w.npc(npc, faction=35, credit=credit)
    w.quest(86641, [(BAR, 0), (KILL, 240397, PART), (KILL, 240398, PART)], [("kill", 1, dict(npc_id=236372))])
    # A chest with loot id 0, and one creature without a spawn that is the item's only source.
    w.go(547829, 3)
    w.add("gameobject_questitem", GameObjectEntry=547829, ItemId=245531)
    w.quest(89386, [(ITEM, 245531)], [("collect", 1, dict(gameobject_id=547829, item_id=245531))])
    w.npc(243171, loot=243171)
    w.loot("creature", 243171, 244214)
    w.quest(89384, [(ITEM, 244214)], [("collect", 1, dict(npc_id=243171, item_id=244214))])
    # An area trigger the server does not have.
    w.quest(90749, [(ENTER, 36644)], [("objective", 1, {})])
    # The credit spell of three drums, none of them spawned.
    for go in (568036, 568842, 568843):
        w.go(go, 10, Data10=1249529)
    w.effect(1249529, 90, misc=249581)
    w.quest(86711, [(KILL, 249581)], [("click", 1, dict(gameobject_id=568036))])
    # An unspawned, friendly kill target.
    w.npc(244740, faction=35)
    w.quest(86868, [(KILL, 244740)], [("kill", 1, dict(npc_id=244740))])
    # The row's object stands on another map than the row.
    w.npc(217863, faction=35, credit=217867)
    w.go(382063, 10, spawn=2444)
    w.quest(79728, [(KILL, 217867)], [("click", 1, dict(gameobject_id=382063, at=2552))])
    # The objective's item comes from the use of another item, which nothing gives.
    w.npc(225889, faction=35)
    w.effect(470799, 24, item=232510)
    w.template(82683, [(ITEM, 224119)])
    w.quest(82682, [(ITEM, 232510)], [("kill", 1, dict(npc_id=225889)), ("collect", 1, dict(item_id=232510))])
    # The guide's kill credit spell is cast by nothing.
    w.npc(236140, faction=35)
    w.effect(1250237, 90, misc=236140)
    w.quest(86653, [(KILL, 236140)], [("objective", 1, {})])


def completable(w):
    """Every source the audit knows, each live: no finding."""
    w.npc(501, spawn=0, loot=501)
    w.loot("creature", 501, 601)
    w.npc(502, spawn=0, credit=503)                                          # a kill credit proxy
    w.quest(1001, [(KILL, 501), (ITEM, 601), (KILL, 503)],
            [("kill", 1, dict(npc_id=501)), ("collect", 2, dict(npc_id=501, item_id=601)), ("kill", 3, dict(npc_id=502))])
    w.go(701, 3, spawn=0, Data1=701)
    w.loot("gameobject", 701, 801, ItemType=1)                               # through a reference
    w.loot("reference", 801, 602)
    w.npc(504, spawn=0, faction=35, flag=0x81)
    w.add("npc_vendor", entry=504, item=603, type=1)
    w.go(702, 10, spawn=0, Data10=9002)
    w.effect(9002, 24, item=604)
    w.quest(1002, [(ITEM, 602), (ITEM, 603), (ITEM, 604), (ITEM, 605), (OBJECT, 702)],
            [("collect", 1, dict(gameobject_id=701, item_id=602)), ("buy", 2, dict(npc_id=504, item_id=603)),
             ("click", 3, dict(gameobject_id=702)), ("click", 5, dict(gameobject_id=702))], start_item=605)
    w.npc(505, spawn=0, faction=35, flag=1)                                  # its gossip script gives the credit
    w.option(505, 4001)
    w.add("smart_scripts", entryorguid=505, source_type=0, id=1, action_type=33, action_param1=506)
    w.npc(507, spawn=0, faction=35, flag=0x1000000)
    w.add("npc_spellclick_spells", npc_entry=507, spell_id=9003)
    w.effect(9003, 64, trigger=9004)                                         # the credit is in a triggered spell
    w.effect(9004, 90, misc=508)
    w.effect(9001, 90, misc=509)                                             # the use of item 8001
    w.npc(510, spawn=0, faction=35)
    w.quest(1003, [(KILL, 506), (KILL, 508), (KILL, 509), (KILL, 510), (TALK, 510)],
            [("talk", 1, dict(npc_id=505, gossip_option_id=4001)), ("use", 2, dict(npc_id=507)),
             ("use", 3, dict(item_id=8001)), ("talk", 4, dict(npc_id=510)), ("talk", 5, dict(npc_id=510))],
            start_item=8001)
    w.npc(511, ai="SmartAI")                                                 # summoned by a spawned creature
    w.add("smart_scripts", entryorguid=501, source_type=0, id=1, action_type=12, action_param1=511)
    w.quest(1004, [(KILL, 511), (TRIGGER, 0), (ENTER, 901), (KILL, 1, 0x4)],
            [("kill", 1, dict(npc_id=511)), ("objective", 2, {}), ("objective", 3, {})])
    w.add("areatrigger_involvedrelation", id=501, quest=1004)
    w.add("areatrigger_create_properties", Id=5, AreaTriggerId=901)
    w.add("areatrigger", SpawnId=1, AreaTriggerCreatePropertiesId=5)
    w.quest(1005, [(BAR, 0), (KILL, 501, PART), (KILL, 599, PART)], [("kill", 1, dict(npc_id=501))])
    w.npc(599)
    w.go(703, 2, spawn=0)                                                    # an unscripted object's click
    w.npc(512, faction=35)
    w.quest(1006, [(KILL, 512)], [("click", 1, dict(gameobject_id=703))])


def one_defect(w):
    """One quest per kind the diagnosed quests do not show, and per reason for doubt."""
    w.npc(520, spawn=0, faction=35, credit=521)
    w.quest(2001, [(KILL, 521)], [("kill", 1, dict(npc_id=520))])            # a friendly proxy
    w.npc(522, spawn=0, tuning=0)
    w.quest(2002, [(KILL, 522)], [("kill", 1, dict(npc_id=522))])            # no ContentTuning
    w.quest(2003, [(ITEM, 610)], [("collect", 1, dict(item_id=610))])        # no source at all
    w.npc(523, spawn=0, faction=35, flag=2, credit=524)
    w.quest(2004, [(KILL, 524)], [("talk", 1, dict(npc_id=523, gossip_option_id=4002))])
    w.npc(525, spawn=0, faction=35, flag=1, credit=526)
    w.quest(2005, [(KILL, 526)], [("talk", 1, dict(npc_id=525, gossip_option_id=4003))])
    w.npc(527, spawn=0, faction=35, flag=1, credit=528)
    w.option(527, 4004, "Another one")
    w.quest(2006, [(KILL, 528)], [("talk", 1, dict(npc_id=527, gossip_option_id=4005))])
    w.quest(2007, [(TRIGGER, 0)], [("objective", 1, {})])
    w.quest(2008, [(KILL, 501), (KILL, 502)], [("kill", 1, dict(npc_id=501))])     # objective 2 has no row
    w.step("Q2009", "accept", 2009)                                          # no quest_template row
    w.template(2010)
    w.quest(2011, PrevQuestID=2010)                                          # nobody turns 2010 in
    w.quest(2012, guide="Late", PrevQuestID=2013)
    w.quest(2013, guide="Late")                                              # turned in only after 2012
    w.quest(2014, [(KILL, 530530)], [("objective", 1, {})])                  # the number stands in a C++ script
    w.npc(531, faction=14, script="npc_fixture")
    w.quest(2015, [(KILL, 531)], [("kill", 1, dict(npc_id=531))])
    w.npc(532, spawn=0, faction=1971, credit=533)
    w.quest(2016, [(KILL, 533)], [("kill", 1, dict(npc_id=532))])            # an aura forces the reaction
    w.npc(534, spawn=0, faction=68, credit=535)
    w.quest(2017, [(KILL, 535)], [("kill", 1, dict(npc_id=534))])            # friendly to the Horde only
    w.npc(536, spawn=0, faction=35, loot=536)
    w.loot("creature", 536, 611)
    w.quest(2018, [(ITEM, 611)], [("collect", 1, dict(npc_id=536, item_id=611))])  # a friendly dropper
    w.template(2019, races=12261800583900083122)
    w.quest(2020, races=6130900294268439629, PrevQuestID=2019)               # a Horde quest is not asked of a human
    w.npc(537, spawn=0)
    w.quest(2021, [(KILL, 537)], title="Variants", guide="Variants")
    w.quest(2022, [(KILL, 537)], [("kill", 1, dict(npc_id=537))], title="Variants", guide="Variants")
    w.quest(2023, [(ITEM, 612)], [("collect", 1, dict(item_id=612))])        # sold for another currency
    w.add("npc_vendor", entry=504, item=612, type=1, ExtendedCost=5)
    w.quest(2024, [(14, 77)], [("objective", 1, {})])                        # a type the audit does not judge


def route(w):
    """Two starter guides, a chain, a guide that is too high, one of the other source."""
    def guide(name, lo, hi, quests, race=0, faction=0, source="zygor", priority=0, at=0, tuning=7, kind="zone"):
        for q in quests:
            w.template(q, tuning=tuning)
            w.step(name, "accept", q, source=source, at=at)
            w.step(name, "turnin", q, source=source, at=at)
        w.add("bot_guide_map", id=len(w.rows["bot_guide_map"]) + 1, race=race, faction=faction, min_level=lo,
              max_level=hi, source=source, guide=name, kind=kind, priority=priority, enabled=1)
    guide("Orc Starter", 1, 6, range(3001, 3003), race=2, faction=2, priority=9, at=1)
    guide("Human Starter", 1, 6, range(3101, 3103), race=1, faction=1, priority=9)
    guide("Third", 3, 10, range(3201, 3203), priority=5)                     # stands before its predecessor
    guide("Second", 3, 10, range(3301, 3303), priority=4)
    guide("Endgame", 1, 10, range(3401, 3402), priority=8, tuning=8)         # its content is level 90
    guide("Dungeon", 1, 10, range(3501, 3502), priority=8, kind="dungeon")
    guide("Rxp Starter", 1, 6, range(3601, 3602), race=1, faction=1, source="rxp", priority=9)
    w.quest(3303, [(KILL, 244740)], [("kill", 1, dict(npc_id=244740))], guide="Second")
    w.add("bot_guide_next", source="zygor", guide="Human Starter", next_guide="Second")
    w.add("bot_guide_next", source="zygor", guide="Second", next_guide="Third")
    w.quest(3304, guide="Third", PrevQuestID=3301)                           # turned in two guides earlier


def build():
    w = World()
    for part in (completable, diagnosed, one_defect, route):
        part(w)
    return w
