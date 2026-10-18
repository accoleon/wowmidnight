"""The LibRover condition vocabulary for the travel compiler (item 521).

Everything the compiler accepts in a LibRover `{cond:}` / `<cond:>` / item `cond=function()` is declared
HERE, in one of three groups. Anything else makes the compile fail (docs/librover-travel.md 6.2):

* EVALUATED   a Lua function the C++ engine evaluates per bot, as one of the 6.2 predicates;
* CONSTANT    a function/identifier the engine cannot know, folded to a fixed value with the reason;
* PHASES      `ZGV.InPhase(name)`, the hybrid (map-art / quest-POI expansions / constants).

The predicate list below is the contract's vocabulary table verbatim; do not add one without the
engine track implementing it.
"""

from __future__ import annotations

# --- the engine's predicates (docs/librover-travel.md 6.2) -------------------------------------
# name -> (kind, number of int args).  kind: "bool" | "num"
PREDICATES = {
    "quest_done": ("bool", 1),
    "quest_active": ("bool", 1),
    "quest_active_or_done": ("bool", 1),
    "level": ("num", 0),
    "class": ("num", 0),
    "race": ("num", 0),
    "faction": ("num", 0),
    "spell_known": ("bool", 1),
    "achievement": ("bool", 1),
    "has_aura": ("bool", 1),
    "in_phase": ("bool", 1),
    "chromie_time": ("num", 0),
    "game_event": ("bool", 1),
    "area_poi": ("bool", 1),
    "ui_map": ("num", 0),                      # user 2026-10-14 (docs 6.2): LibRover ZGV.CurrentMapID
    "indoors": ("bool", 0),                    # LibRover indoors()
    "valid_dhs_map": ("bool", 0),              # LibRover ValidDHSMap()
    "achievement_criterion": ("bool", 2),      # LibRover achieved(id, criterion)
}

CLASS_IDS = {
    "WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4, "PRIEST": 5, "DEATHKNIGHT": 6, "SHAMAN": 7,
    "MAGE": 8, "WARLOCK": 9, "MONK": 10, "DRUID": 11, "DEMONHUNTER": 12, "EVOKER": 13,
}
# ChrRaces ids for the tokens RaceClassMatch is given in the LibRover data.
RACE_IDS = {
    "HIGHMOUNTAINTAUREN": 28, "NIGHTBORNE": 27, "ZANDALARITROLL": 31, "VOIDELF": 29, "LIGHTFORGEDDRAENEI": 30,
    "DARKIRONDWARF": 34, "MAGHARORC": 36, "KULTIRAN": 32, "MECHAGNOME": 37, "VULPERA": 35,
}
FACTION_IDS = {"Alliance": 1, "Horde": 2}

# --- "name" -> game_event id (cross-checked against world.game_event.description when a DB is given) ------
EVENTS = {
    "love is in the air": 8,
    "darkmoon faire": 3,
}

# --- Lua calls -> evaluated predicates ------------------------------------------------------------------
# canonical function name (namespace prefixes stripped, see compile_travel.canonical_name) ->
# (predicate, strmap|None).  A bool predicate takes its Lua arguments as ints; a num predicate takes none
# (its Lua arguments such as 'player' are ignored) and is compared to a number or a string in `strmap`.
EVALUATED = {
    "PlayerCompletedQuest": ("quest_done", None),
    "IsQuestFlaggedCompleted": ("quest_done", None),
    "PlayerIsOnQuest": ("quest_active", None),
    "QuestActiveOrComplete": ("quest_active_or_done", None),
    "PlayerLevel": ("level", None),
    "UnitLevel": ("level", None),
    "IsSpellKnown": ("spell_known", None),
    "HasAchievement": ("achievement", None),
    "UnitChromieTimeID": ("chromie_time", None),
    "UnitFactionGroup": ("faction", FACTION_IDS),
    "IsPOIActive": ("area_poi", None),
    "areapoi": ("area_poi", None),
    "indoors": ("indoors", None),
    "ValidDHSMap": ("valid_dhs_map", None),
    # item 701: the K'aresh phase-dive walls / green border: player has aura <spell> (C_UnitAuras prefix stripped)
    "GetPlayerAuraBySpellID": ("has_aura", None),
}
# bare identifiers (`c.level` in an item `cond=function() ... end`)
EVALUATED_IDENTS = {"level": "level", "CurrentMapID": "ui_map"}

# --- constants: name -> (value, why).  bool or number; folded at compile time, edge gate shrinks or dies ---
TOY = "toys (PlayerHasToy) are out of v1 (docs/librover-travel.md 6.2)"
CONSTANTS = {
    "PlayerHasToy": (False, TOY),
    "covenant": (False, "covenants are out of v1: the bot has no covenant"),
    "covenantnetwork": (0, "covenants are out of v1: sanctum network tier 0"),
    "IsLegionOn": (False, "Legion Remix timeline is out of v1"),
    "IsLegionRemix": (False, "Legion Remix timeline is out of v1"),
    "IsLegionBoatLock": (False, "Legion Remix timeline is out of v1"),
    "C_Garrison.GetGarrisonInfo": (0, "garrisons are out of v1: no garrison"),
    "IsVindicaarIn": (False, "the Vindicaar's position is not modelled in v1"),
    "IsWintergraspControlled": (False, "Wintergrasp control is not modelled in v1"),
    "Cantrips:Ready": (False, "LibRover cantrip cooldown tracker is not modelled in v1"),
    "skill": (0, "profession skill is not modelled in v1"),
    "Necrolord": (False, "covenants are out of v1"),
    "Kyrian": (False, "covenants are out of v1"),
    "Venthyr": (False, "covenants are out of v1"),
    "NightFae": (False, "covenants are out of v1"),
}
# bare identifiers (no call) that are constants: Necrolord, Kyrian, Venthyr, NightFae
CONSTANT_IDENTS = {"Necrolord", "Kyrian", "Venthyr", "NightFae"}

# --- ZGV.InPhase -----------------------------------------------------------------------------------------
# Port of ZygorGuidesViewer.lua:5931-6021.  Keys are the lower-cased, space-stripped phase name.
# (1) map-art phases: getmapartid(UiMap) == Art.  Resolved against DB2 UiMapXMapArt at compile time:
#     the art row WITH a PhaseID -> in_phase(PhaseID) (any of that art's rows); the art row WITHOUT a
#     PhaseID (the default/'old' art) -> not any in_phase(PhaseID) of that UiMap's phased arts.
MAP_ART_PHASES = {
    "olddarnassus": (62, 67),
    "oldsilithus": (81, 86), "oldsilithius": (81, 86),
    "oldblastedlands": (17, 18), "newblastedlands": (17, 628),
    "oldarathi": (14, 15), "newarathi": (14, 1137),
    "olddustwallow": (70, 75), "newdustwallow": (70, 498),
}
# (2) quest / POI phases, expanded into the same Lua condition language and translated by the same code.
#     `UnitFactionGroup` is the faction predicate; areapoi(uimap, poi) -> IsPOIActive(poi).
QUEST_PHASES = {
    "bfa": ("(UnitFactionGroup('player')=='Horde' and QuestActiveOrComplete(50769)) "
            "or (UnitFactionGroup('player')=='Alliance' and QuestActiveOrComplete(46728))"),
    "oldundercity": ("not (PlayerCompletedQuest(51443) or PlayerCompletedQuest(60361) or "
                     "PlayerCompletedQuest(46727) or PlayerCompletedQuest(58983)) or PlayerCompletedQuest(52758)"),
    "undercityooze": ("(PlayerCompletedQuest(51443) or PlayerCompletedQuest(60361) or PlayerCompletedQuest(46727) "
                      "or PlayerCompletedQuest(58983)) and not (PlayerCompletedQuest(65655) or "
                      "PlayerCompletedQuest(65656)) and not PlayerCompletedQuest(52758)"),
    "undercitycharred": ("(PlayerCompletedQuest(65655) or PlayerCompletedQuest(65656)) "
                         "and not PlayerCompletedQuest(52758)"),
    "olddarkshore": "PlayerCompletedQuest(54411)",
    "olduldum": "PlayerCompletedQuest(50659)",
    "oldvale": "PlayerCompletedQuest(59024) or not (IsPOIActive(6573) or IsPOIActive(6574))",
    "oldsilvermoon": "PlayerLevel() < 80 or not IsPOIActive(8794)",
    "oldpeak": "hasbuff(609811)",
    "exilesreach": "PlayerCompletedQuest(58418) or CurrentMapID==1726 or CurrentMapID==1409",
}
# (3) warfront / invasion phases: a contribution state / a map texture of the client: declared constants.
CONSTANT_PHASES = {
    "warfrontarathiassault": "warfront contribution state is not modelled in v1",
    "warfrontarathicontrol": "warfront contribution state is not modelled in v1",
    "warfrontdarkshoreassault": "warfront contribution state is not modelled in v1",
    "warfrontdarkshorecontrol": "warfront contribution state is not modelled in v1",
    "ulduminvasionleft": "8.3 invasion map texture is not modelled in v1",
    "ulduminvasioncenter": "8.3 invasion map texture is not modelled in v1",
    "ulduminvasionright": "8.3 invasion map texture is not modelled in v1",
    "valeinvasionleftcenter": "8.3 invasion map texture is not modelled in v1",
    "valeinvasionleft": "8.3 invasion map texture is not modelled in v1",
    "valeinvasionright": "8.3 invasion map texture is not modelled in v1",
}
CONSTANT_PHASE_VALUE = False

