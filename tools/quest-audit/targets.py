"""quest-audit targets: whether the world holds what the leveling rows need.

`TargetCheck.classify` gives one class per line of the guide compiler's `targets.jsonl`. It asks the audit's World (loot,
scripts, summons, credits), tc-probe's World (spawns, quest givers, phases) and the tables of TARGET_QUERIES.
"""

import json
import math
import re
from collections import Counter, defaultdict, namedtuple

# The tables only this check reads: name -> SELECT, dumped with the audit's own.
TARGET_QUERIES = {
    "creature_spawn_marks":
        "SELECT guid, id, map, spawnDifficulties, terrainSwapMap, phaseUseFlags FROM world.creature "
        "WHERE spawnDifficulties NOT REGEXP '(^|,)0(,|$)' OR terrainSwapMap > 0 OR phaseUseFlags <> 0",
    "gameobject_spawn_marks":
        "SELECT guid, id, map, spawnDifficulties, terrainSwapMap, phaseUseFlags FROM world.gameobject "
        "WHERE spawnDifficulties NOT REGEXP '(^|,)0(,|$)' OR terrainSwapMap > 0 OR phaseUseFlags <> 0",
    "spawn_group_marks":
        "SELECT s.spawnType, s.spawnId, s.groupId, t.groupFlags FROM world.spawn_group s "
        "JOIN world.spawn_group_template t ON t.groupId = s.groupId WHERE t.groupFlags & 4 OR s.groupId IN "
        "(SELECT SourceEntry FROM world.conditions WHERE SourceTypeOrReferenceId = 33)",
    "pool_members": "SELECT m.type, m.spawnId, m.poolSpawnId, p.max_limit FROM world.pool_members m "
                    "JOIN world.pool_template p ON p.entry = m.poolSpawnId WHERE m.type IN (0, 1)",
    "visibility_conditions":
        "SELECT SourceTypeOrReferenceId, SourceGroup, SourceEntry, ElseGroup, ConditionTypeOrReference, ConditionTarget, "
        "ConditionValue1, ConditionValue2, ConditionValue3, NegativeCondition FROM world.conditions "
        "WHERE SourceTypeOrReferenceId IN (25, 26, 32, 33) OR SourceTypeOrReferenceId < 0",
    "phase_spell_area":
        "SELECT spell, area, quest_start, quest_end, quest_start_status, quest_end_status, aura_spell FROM world.spell_area",
    "terrain_swap_defaults": "SELECT MapId, TerrainSwapMap FROM world.terrain_swap_defaults",
    "world_state_defaults": "SELECT ID, DefaultValue FROM world.world_state WHERE MapIDs = '' OR MapIDs IS NULL",
    "hotfix_items": "SELECT ID FROM hotfixes.item_sparse",
    "quest_offers":
        "SELECT action_param1 AS quest, 'smart_scripts action 7' AS how FROM world.smart_scripts WHERE action_type = 7 "
        "UNION SELECT RewardQuestID, 'playerchoice_response' FROM world.playerchoice_response WHERE RewardQuestID > 0",
    "creature_rank": "SELECT entry, Classification, unit_flags, flags_extra FROM world.creature_template",
    "creature_level": "SELECT Entry, DifficultyID, LevelScalingDeltaMin, LevelScalingDeltaMax, ContentTuningID, HealthModifier "
                      "FROM world.creature_template_difficulty",
    "object_use": "SELECT entry, type, Data2, Data5, Data20 FROM world.gameobject_template WHERE type IN (3, 10, 25, 50)",
}
# DB2 table -> (file, columns), read by tc-probe's `load_db2` or here.
TARGET_DB2 = {
    "PhaseXPhaseGroup": ("phase_x_phase_group", ("PhaseGroupID", "PhaseID")),
    "ItemSparse": ("item_sparse", ("ID", "StartQuestID", "Display")),
    "AreaTable": ("area_table", ("ID", "ParentAreaID", "ContinentID", "ContentTuningID")),
    "AdventureMapPOI": ("adventure_map_poi", ("ID", "QuestID")),
    "Map": ("map", ("ID", "InstanceType", "AreaTableID")),
}
PHASE_AURA_FILE = "phase_aura"           # SpellID, EffectAura, EffectMiscValue2 of the auras that give a phase
AURA_PHASE, AURA_PHASE_GROUP = 261, 326
QUEST_SPELL_FILE = "quest_spell"         # SpellID, Effect, EffectMiscValue1 of the effects that start or complete a quest
EFFECT_QUEST_COMPLETE, EFFECT_QUEST_START = 16, 150

MONSTER, ITEM, GAMEOBJECT, TALKTO = 0, 1, 2, 3
DEFAULT_PHASE = 169                      # PhasingHandler: a spawn in it is unphased
PHASE_ALWAYS_VISIBLE, PHASE_INVERSE = 1, 2
GROUP_MANUAL_SPAWN = 4
FLAG_EXTRA_TRIGGER, UNIT_FLAG_UNINTERACTIBLE = 0x80, 0x2000000
CLASSIFICATIONS = {1: "elite", 2: "rare elite", 3: "boss"}
MARKER_NAME = re.compile(r"credit|bunny|\[dn[td]\]|\(dn[td]\)|trigger|dummy|invisible|tracker|\bkc\b|marker", re.I)
SUMMON_CALL = re.compile(r"\b(?:\w*Summon\w*|DoSpawnCreature|SpawnCreature|SpawnGameObject|CreateCreature|CreateGameObject)"
                         r"\s*\(([^;{}]{1,300})")
CPP_CONSTANT = re.compile(r"\b([A-Za-z_]\w*)\s*(?:=\s*|\{\s*)(\d{3,7})\b")
CPP_ARGUMENT = re.compile(r"(?<![\w.>])(?:\w+::)*([A-Za-z_]\w*|\d{3,7})\b")
# Quest states, and the bit of each in conditions and spell_area (1 << QuestStatus).
NONE, COMPLETE, INCOMPLETE, REWARDED = "none", "complete", "incomplete", "rewarded"
STATE_BIT = {NONE: 1, COMPLETE: 2, INCOMPLETE: 8, REWARDED: 64}
ALL_STATES = frozenset(STATE_BIT)
# Conditions on who the bot is: class, race, gender. A spawn that one of them hides is there for the other bots.
CONDITIONS_ON_KIND = (15, 16, 20)
CONDITION_WORLD_STATE, CONDITION_TEAM = 11, 6
WS_TEAM_IN_INSTANCE_ALLIANCE, WS_TEAM_IN_INSTANCE_HORDE = 4485, 4486
TEAMS = {469: "Alliance", 67: "Horde"}
ELITE_HEALTH = 2.0                       # HealthModifier from which an elite is more than a normal creature

CLASSES = ("no_giver", "no_template", "no_spawn", "no_source", "no_credit", "phased", "event", "far", "too_hard",
           "long_respawn", "scripted", "ok")
MISSING = ("no_giver", "no_template", "no_spawn", "no_source")
FIGHTS = {"kill", "mob", "collect"}

Verdict = namedtuple("Verdict", "rank why kind", defaults=("", ""))
NO, MAYBE, BROUGHT, THERE = 0, 1, 2, 3   # not there for this bot, not known, brought by a script, stands there

# ---- the order of the routes ---------------------------------------------------------------------------------------
ROUTE_TIERS = ("levels 1-10", "Dragonflight, Val'sharah, Highmountain", "The War Within recap", "Midnight", "other routes",
               "not in bot_guide_map")
_RXP_ROUTE = r"RestedXP (?:Speed Leveling|Midnight)\\"
_TIER_2 = re.compile(_RXP_ROUTE + r".*(?:DF (?:Alliance|Horde) Intro|Waking Shores|Ohn'ahran|Azure Span|Thaldraszus|Val'sharah"
                     r"|Highmountain(?! ?Tauren))|Leveling Guides\\Dragonflight \(10-70\)\\(?:Full Zones|Story Campaigns)"
                     r"|Leveling Guides\\Legion \(10-70\)\\(?:Val'sharah|Highmountain)$")
_TIER_3 = re.compile(_RXP_ROUTE + r".*War Within Recap|\\Lorewalking Recap$")
_TIER_4 = re.compile(_RXP_ROUTE + r".*(?:Midnight Intro Route|Eversong|Harandar|Zul'Aman|Voidstorm|Arator)"
                     r"|Leveling Guides\\Midnight \(80-90\)\\", re.I)


def route_tier(guide, bands):
    """The index in ROUTE_TIERS of a guide. `bands`: its [(min_level, max_level)] of bot_guide_map."""
    if not bands:
        return len(ROUTE_TIERS) - 1
    if all(hi and hi <= 15 for _lo, hi in bands):
        return 0
    return next((i for i, rx in enumerate((_TIER_2, _TIER_3, _TIER_4), 1) if rx.search(guide)), len(ROUTE_TIERS) - 2)


class RouteOrder:
    """Where a guide stands: its tier, then the order bot_guide_map gives a bot."""

    def __init__(self, candidates):
        bands, self._pos = defaultdict(list), {}
        for i, c in enumerate(candidates):
            bands[c.source, c.guide].append((c.lo, c.hi))
            self._pos.setdefault((c.source, c.guide), i)
        self._bands = bands

    def tier(self, source, guide):
        return route_tier(guide, self._bands.get((source, guide)))

    def level(self, need):
        """The lowest level of a bot on the guide; 0 when bot_guide_map does not have it."""
        return min((lo for lo, _hi in self._bands.get((need["source"], need["guide"]), ())), default=0)

    def of(self, need):
        key = need["source"], need["guide"]
        return self.tier(*key), self._pos.get(key, len(self._pos)), key, min(need["orders"], default=0)


# ---- the C++ summons -----------------------------------------------------------------------------------------------
class ScriptSummons:
    """The entries the C++ scripts hand to a summon call, and the quests they name in a constant, with the file and line."""

    def __init__(self, scripts_dir):
        self.where, self.quests = {}, {}
        if not scripts_dir or not scripts_dir.is_dir():
            return
        texts = {p: p.read_text(encoding="utf-8", errors="replace") for p in sorted(scripts_dir.rglob("*"))
                 if p.suffix in (".cpp", ".h")}
        shared = defaultdict(set)
        for path, text in texts.items():
            if path.suffix == ".h":
                for m in CPP_CONSTANT.finditer(text):
                    shared[m[1]].add(int(m[2]))
        for path, text in texts.items():
            for m in CPP_CONSTANT.finditer(text):
                if "QUEST" in m[1].upper():
                    self.quests.setdefault(int(m[2]), "%s:%d" % (path.relative_to(scripts_dir), text.count("\n", 0, m.start()) + 1))
            own = None
            for call in SUMMON_CALL.finditer(text):
                if own is None:
                    own = defaultdict(set)
                    for m in CPP_CONSTANT.finditer(text):
                        own[m[1]].add(int(m[2]))
                for arg in CPP_ARGUMENT.findall(call[1]):
                    for entry in ({int(arg)} if arg.isdigit() else own.get(arg) or shared.get(arg, ())):
                        self.where.setdefault(entry, "%s:%d" % (path.relative_to(scripts_dir), text.count("\n", 0, call.start()) + 1))


# ---- conditions ----------------------------------------------------------------------------------------------------
def quest_state_test(states, wanted):
    """True / False when every possible state answers alike, else None."""
    hit = states & wanted
    return True if hit == states else False if not hit else None


Bot = namedtuple("Bot", "states_of faction")      # states_of(quest) -> its possible states; "Alliance", "Horde" or "Both"


def condition_value(typ, values, negative, bot, map_id, world_states):
    """One `conditions` row for a bot at `map_id`; None = not known. A world state counts with its default value. A row on
    what kind of character the bot is holds when it does for some of the bots the guide is for."""
    v1, v2, _v3 = values
    team = {WS_TEAM_IN_INSTANCE_ALLIANCE: "Alliance", WS_TEAM_IN_INSTANCE_HORDE: "Horde"}.get(v1) \
        if typ == CONDITION_WORLD_STATE else TEAMS.get(v1) if typ == CONDITION_TEAM else None
    if typ in CONDITIONS_ON_KIND or team and bot.faction == "Both":
        return True
    if team:
        got = (bot.faction == team) == (typ == CONDITION_TEAM or v2 == 1)
    else:
        got = plain_condition(typ, v1, v2, bot.states_of, map_id, world_states)
    return got if got is None or not negative else not got


def plain_condition(typ, v1, v2, states_of, map_id, world_states):
    if typ == 0:
        return True
    if typ == 22:
        return map_id == v1
    if typ in (8, 9, 14, 28):
        return quest_state_test(states_of(v1), {{8: REWARDED, 9: INCOMPLETE, 14: NONE, 28: COMPLETE}[typ]})
    if typ == CONDITION_WORLD_STATE:
        return world_states[v1] == v2 if v1 in world_states else None
    if typ == 47:
        return quest_state_test(states_of(v1), {s for s, bit in STATE_BIT.items() if v2 & bit})
    return None


def all_of(values):
    values = list(values)
    return False if False in values else None if None in values else True


def any_of(values):
    values = list(values)
    return True if True in values else None if None in values else False


class Conditions:
    def __init__(self, rows, world_states=None):
        """`world_states`: id -> default value. `rows`: (source type or reference, group, entry, else group, type, target, v1, v2, v3, negative)."""
        self._world_states = world_states or {}
        self._rows = defaultdict(lambda: defaultdict(list))
        for source, group, entry, alt, typ, _target, v1, v2, v3, negative in rows:
            key = source if source < 0 else (source, group, entry)
            self._rows[key][alt].append((typ, (v1, v2, v3), negative))

    def has(self, *key):
        return key in self._rows

    def meets(self, key, bot, map_id, depth=0):
        """Whether the condition holds: True without a row, None when a part of it is not known."""
        if key not in self._rows or depth > 3:
            return True

        def one(typ, values, negative):
            if typ >= 0:
                return condition_value(typ, values, negative, bot, map_id, self._world_states)
            got = self.meets(typ, bot, map_id, depth + 1)
            return got if got is None or not negative else not got
        return any_of(all_of(one(*r) for r in rows) for rows in self._rows[key].values())


# ---- the check -----------------------------------------------------------------------------------------------------
Limits = namedtuple("Limits", "near respawn few level", defaults=(300.0, 300, 2, 3))


class TargetCheck:
    """`world` / `scripts`: the audit's World and ScriptIds. `probe`: tc-probe's World. `t`: the dumped tables.
    `levels`: ContentTuning id -> (min, max). `summons`: a ScriptSummons."""

    def __init__(self, world, scripts, probe, t, levels, summons, targets, limits=Limits()):
        self.w, self.scripts, self.probe, self.levels, self.summons, self.limits = world, scripts, probe, levels, summons, limits
        self.marks = {kind: {g: (diff, swap, use) for g, _e, _m, swap, use, diff in t.rows(
            kind + "_spawn_marks", "guid id map terrainSwapMap phaseUseFlags", "spawnDifficulties")} for kind in ("creature", "gameobject")}
        self.groups = {(typ, spawn): (group, flags) for typ, spawn, group, flags in t.rows(
            "spawn_group_marks", "spawnType spawnId groupId groupFlags")}
        self.pools = {(typ, spawn): (pool, limit) for typ, spawn, pool, limit in t.rows(
            "pool_members", "type spawnId poolSpawnId max_limit")}
        self.conditions = Conditions(t.rows(
            "visibility_conditions", "SourceTypeOrReferenceId SourceGroup SourceEntry ElseGroup ConditionTypeOrReference "
            "ConditionTarget ConditionValue1 ConditionValue2 ConditionValue3 NegativeCondition"),
            dict(t.rows("world_state_defaults", "ID DefaultValue")))
        self.phase_areas = defaultdict(set)
        for area, phase in t.rows("probe_phase_areas", "AreaId PhaseId"):
            self.phase_areas[phase].add(area)
        self.phase_spells = defaultdict(set)
        for spell, aura, misc in t.rows(PHASE_AURA_FILE, "SpellID EffectAura EffectMiscValue2"):
            for phase in {misc} if aura == AURA_PHASE else probe.phases(_Phased(0, misc)):
                self.phase_spells[phase].add(spell)
        self.spell_areas = defaultdict(list)
        for spell, *row in t.rows("phase_spell_area", "spell area quest_start quest_end quest_start_status quest_end_status aura_spell"):
            self.spell_areas[spell].append(row)
        self.swaps = {(m, swap) for m, swap in t.rows("terrain_swap_defaults", "MapId TerrainSwapMap")}
        self.rank = {e: (c, u, x) for e, c, u, x in t.rows("creature_rank", "entry Classification unit_flags flags_extra")}
        self.creature_levels = {}
        for e, diff, lo, hi, tuning, health in t.rows(
                "creature_level", "Entry DifficultyID LevelScalingDeltaMin LevelScalingDeltaMax ContentTuningID", "HealthModifier"):
            if e not in self.creature_levels or diff < self.creature_levels[e][0]:
                self.creature_levels[e] = (diff, max(lo, hi), tuning, float(health or 1))
        self.object_use = {e: (typ, d2, d5, d20) for e, typ, d2, d5, d20 in t.rows("object_use", "entry type Data2 Data5 Data20")}
        self.areas = {a: (parent, m, tuning) for a, parent, m, tuning in t.rows(
            "area_table", "ID ParentAreaID ContinentID ContentTuningID")}
        self.area_maps = {m for _parent, m, _tuning in self.areas.values()}
        self.map_areas = {m: area for m, area in t.rows("map", "ID AreaTableID") if area}
        self.instances = {m for m, typ in t.rows("map", "ID InstanceType") if typ}
        self.items = {i: name for i, name in t.rows("item_sparse", "ID", "Display")}
        self.items.update((i, "") for (i,) in t.rows("hotfix_items", "ID") if i not in self.items)
        self.loot_known = {o.object for objs in world.objectives.values() for o in objs if o.type == ITEM}
        self.loot_known |= {i for q in world.quests.values() for i in q.drops}
        self.loot_known |= {i for (i,) in t.rows("bot_guide_step", "item_id")}
        self.order = defaultdict(dict)   # (source, guide, faction) -> {quest: [first accept order, first turn-in order]}
        for line in targets:
            if line["role"] == "target":
                continue
            for need in line["needs"]:
                at = self.order[need["source"], need["guide"], need["faction"]].setdefault(line["quest"], [None, None])
                side, first = line["role"] == "ender", min(need["orders"], default=None)
                if first is not None and (at[side] is None or first < at[side]):
                    at[side] = first
        self._before = {}
        self.named = defaultdict(list)       # (kind, name) -> its entries
        for kind, own in (("creature", world.creatures), ("gameobject", world.objects)):
            for e, info in own.items():
                self.named[kind, info.name.lower()].append(e)
        self.offers = defaultdict(list)
        for quest, how in t.rows("quest_offers", "quest", "how"):
            self.offers[quest].append(how)
        for poi, quest in t.rows("adventure_map_poi", "ID QuestID"):
            self.offers[quest].append("AdventureMapPOI %d" % poi)
        self.quest_spells = defaultdict(list)
        for spell, effect, quest in t.rows(QUEST_SPELL_FILE, "SpellID Effect EffectMiscValue1"):
            self.quest_spells[effect, quest].append(spell)

    # -- the bot's quests at a row --
    def earlier(self, quest):
        """The quests that are rewarded before `quest` can be taken (PrevQuestID, followed back)."""
        if quest not in self._before:
            seen, at = set(), quest
            while (prev := self.w.addon.get(at, (0, 0, 0, ""))[1]) > 0 and prev not in seen:
                seen.add(prev)
                at = prev
            self._before[quest] = seen
        return self._before[quest]

    def states(self, line, need, after):
        """`quest -> its possible states` for a bot at the first row of `need`. `after`: whether the bot has already done
        the accepts and turn-ins of that same step."""
        own = {"starter": NONE, "ender": COMPLETE}.get(line["role"], INCOMPLETE)
        orders = self.order.get((need["source"], need["guide"], need["faction"]), {})
        at = min(need["orders"], default=0)

        def of(quest):
            if quest == line["quest"]:
                return frozenset({own})
            if line["quest"] and quest in self.earlier(line["quest"]):
                return frozenset({REWARDED})
            if line["quest"] and line["quest"] in self.earlier(quest):
                return frozenset({NONE})
            accept, turnin = orders.get(quest, (None, None))
            if turnin is not None and (turnin < at or after and turnin == at):
                return frozenset({REWARDED})
            if accept is not None:
                return frozenset({INCOMPLETE, COMPLETE}) if accept < at or after and accept == at else frozenset({NONE})
            return ALL_STATES
        return of

    # -- one spawn --
    def top_area(self, area):
        seen = set()
        while area in self.areas and self.areas[area][0] and area not in seen:
            seen.add(area)
            area = self.areas[area][0]
        return area

    def area_level(self, area):
        """The lowest level of the area's ContentTuning, or of the nearest area above it that has one; 0 = none."""
        for _ in range(8):
            parent, _map, tuning = self.areas.get(area, (0, 0, 0))
            if tuning in self.levels or not parent:
                return self.levels.get(tuning, (0, 0))[0]
            area = parent
        return 0

    def here(self, area, line):
        """Whether an area of a phase_area or spell_area row can hold the line's point."""
        if not area:
            return True
        at = line["area"] if line.get("area") in self.areas else self.map_areas.get(line["map"])
        if at in self.areas:
            return self.top_area(area) == self.top_area(at)
        if line["map"] not in self.area_maps:       # a map of no area of its own: its terrain names areas of another map
            return True
        return area not in self.areas or self.areas[area][1] == line["map"]

    def phase(self, phase, line, bot):
        """Verdict of one phase for a bot at the line's point."""
        areas = [a for a in self.phase_areas.get(phase, ()) if self.here(a, line)]
        met = [self.conditions.meets((26, phase, a) if self.conditions.has(26, phase, a) else (26, phase, 0), bot, line["map"])
               for a in areas]
        if True in met:
            return Verdict(THERE)
        unknown = "a phase_area row of phase %d has a condition the audit cannot read" % phase if None in met else ""
        ended = 0
        for spell in sorted(self.phase_spells.get(phase, ())):
            for area, start, end, start_status, end_status, aura in self.spell_areas.get(spell, ()):
                if not self.here(area, line):
                    continue
                got = all_of([None if aura else True] + [quest_state_test(bot.states_of(q), {s for s, b in STATE_BIT.items() if mask & b})
                                                         for q, mask in ((start, start_status), (end, end_status)) if q])
                if got:
                    return Verdict(THERE)
                ended = ended or spell
                if got is None:
                    unknown = unknown or "spell_area gives phase %d by spell %d under a condition" % (phase, spell)
            others = [text for _own, text in self.w.sources((), [spell])[0] if not text.startswith("spell_area")]
            if line["role"] != "starter" and any(text.startswith("source spell of quest %d," % (line["quest"] or 0)) for text in others):
                return Verdict(THERE)
            if others:
                unknown = unknown or "spell %d gives phase %d (%s)" % (spell, phase, others[0])
            elif not unknown and (hit := self.scripts.find(spell)):
                unknown = "spell %d gives phase %d and stands in %s" % (spell, phase, hit)
        if unknown:
            return Verdict(MAYBE, unknown, "phased")
        return Verdict(NO, "phase %d: %s" % (
            phase, "the conditions of its phase_area rows do not hold here" if areas
            else "the quests of its spell_area rows (spell %d) are not in that state here" % ended if ended
            else "no phase_area row for this zone" if self.phase_areas.get(phase) else "no phase_area or spell_area row"), "phased")

    def spawn(self, kind, s, line, bot):
        """Verdict of one spawn for a bot at the line's row."""
        typ = 0 if kind == "creature" else 1
        difficulties, swap, use = self.marks[kind].get(s.guid, ("0", 0, 0))
        found = Verdict(THERE)

        def worse(verdict):
            nonlocal found
            if verdict.rank < found.rank:
                found = verdict
        if s.respawn < 0:
            worse(Verdict(BROUGHT, "object spawn %d waits for a script (spawntimesecs %d)" % (s.guid, s.respawn), "scripted"))
        if not difficulties or s.map not in self.instances and "0" not in difficulties.split(","):
            worse(Verdict(NO, "spawn %d has spawnDifficulties '%s'" % (s.guid, difficulties), "phased"))
        group, flags = self.groups.get((typ, s.guid), (0, 0))
        if flags & GROUP_MANUAL_SPAWN:
            worse(Verdict(BROUGHT, "spawn group %d is spawned by a script" % group, "scripted"))
        elif group:
            met = self.conditions.meets((33, 0, group), bot, s.map)
            worse(Verdict(THERE if met else MAYBE, "spawn group %d has a condition" % group, "phased"))
        if s.events and any(e > 0 for e in s.events):
            worse(Verdict(NO, "spawn %d belongs to game event %s" % (s.guid, ", ".join(str(e) for e in s.events if e > 0)), "event"))
        if self.conditions.has(32, 5 if typ == 0 else 8, line_entry := self._entry):
            met = self.conditions.meets((32, 5 if typ == 0 else 8, line_entry), bot, s.map)
            if not met:
                worse(Verdict(NO if met is False else MAYBE, "a visibility condition of %s %d" % (kind, line_entry), "phased"))
        if swap > 0:
            met = self.conditions.meets((25, 0, swap), bot, s.map) if (s.map, swap) in self.swaps else None
            if not met:
                worse(Verdict(NO if met is False else MAYBE, "spawn %d stands on terrain swap %d" % (s.guid, swap), "phased"))
        phases = self.probe.phases(s)
        if phases and DEFAULT_PHASE not in phases and not use & (PHASE_ALWAYS_VISIBLE | PHASE_INVERSE):
            worse(max((self.phase(p, line, bot) for p in sorted(phases)), key=lambda v: v.rank))
        return found

    def best(self, kind, entry, s, line):
        """The best verdict of a spawn over the guides that need the line."""
        self._entry = entry
        out = Verdict(-1)
        for need in line["needs"][:8]:
            for after in (False, True):
                bot = Bot(self.states(line, need, after), need["faction"])
                out = max(out, self.spawn(kind, s, line, bot), key=lambda v: v.rank)
            if out.rank == THERE:
                break
        return out

    # -- entries --
    def points(self, line):
        return [p for need in line["needs"] for p in need["points"]]

    def stand(self, candidates, line, points):
        """`(near, blocked, far)`: the spawns within reach of a point that are there as (yards, kind, entry, spawn), the
        verdicts of the ones near that are not, and the nearest one farther off as (rank, yards or None, map, kind, entry, same
        coordinates)."""
        near, blocked, far = [], [], None
        for kind, entry in candidates:
            for s in self.probe.spawns(kind, entry):
                yards = min((math.hypot(s.x - x, s.y - y) for x, y in points), default=0.0) if s.map == line["map"] \
                    or line["map"] is None else None
                if yards is not None and yards <= self.limits.near:
                    verdict = self.best(kind, entry, s, line)
                    if verdict.rank == THERE:
                        near.append((yards, kind, entry, s))
                    else:
                        blocked.append((verdict, yards, kind, entry))
                    continue
                # On another map: whether the same coordinates hold it there (a scenario map copies a part of a continent).
                same = yards is None and any(math.hypot(s.x - x, s.y - y) <= self.limits.near for x, y in points)
                rank = (yards is not None, -(yards or 0), same)
                if far is None or rank > far[0]:
                    far = (rank, yards, s.map, kind, entry, same)
        return near, blocked, far

    def name(self, kind, entry):
        if kind == "item":
            return "item %d%s" % (entry, " " + self.items[entry] if self.items.get(entry) else "")
        return self.w.name(kind, entry)

    def fight(self, near, line, level):
        """too_hard / long_respawn of a target that has to be killed, or taken by opening an object. `level`: the lowest
        level of a bot on the route; a target scales with the bot inside its own ContentTuning range."""
        creatures = [n for n in near if n[1] == "creature"]
        quest = self.w.quests.get(line["quest"])
        known = max(self.levels.get(quest.tuning, (0, 0))[0] if quest else 0, self.area_level(line.get("area")))
        lo = known and max(known, level)
        hard = []
        for _yd, _kind, entry, _s in creatures:
            _diff, delta, tuning, health = self.creature_levels.get(entry, (0, 0, 0, 1.0))
            over = max(self.levels.get(tuning, (0, 0))[0], lo) + delta - lo if lo and tuning in self.levels else 0
            rank = CLASSIFICATIONS.get(self.rank.get(entry, (0, 0, 0))[0])
            why = [w for w in ("%s, health x%g" % (rank, health) if rank and health >= ELITE_HEALTH else "",
                               "level %d or more, %d above the %d of the quest, area and route" % (lo + over, over, lo) if over > self.limits.level else "") if w]
            if not why:
                hard = []
                break
            hard.append("%s: %s" % (self.name("creature", entry), "; ".join(why)))
        if hard and len(creatures) == len(near):
            return "too_hard", "certain", "; ".join(dict.fromkeys(hard))
        if line["map"] in self.instances:        # its spawns come back with the instance, not with their respawn time
            return None
        waits, pools = [], Counter()
        for _yd, kind, entry, s in near:
            wait = s.respawn
            if kind == "gameobject":
                typ, restock, consumed, flags = self.object_use.get(entry, (0, 0, 0, 0))
                wait = {3: s.respawn if flags & 1 else restock, 10: s.respawn if consumed else 0}.get(typ, s.respawn if typ else 0)
            pool, limit = self.pools.get((0 if kind == "creature" else 1, s.guid), (0, 0))
            pools[pool] += 1
            if not pool or not limit or pools[pool] <= limit:
                waits.append(wait)
        amount = next((o.amount for o in self.w.objectives.get(line["quest"], ()) if o.object == line["objective_id"]
                       and o.type == line["objective_type"] and o.type in (MONSTER, GAMEOBJECT)), 1)
        first = min(waits)
        if first > self.limits.respawn and len(waits) <= max(self.limits.few, amount - 1):
            return "long_respawn", "certain", "%d spawn%s near the point, back after %d s%s" % (
                len(waits), "" if len(waits) == 1 else "s", first, ", %d needed" % amount if amount > 1 else "")
        return None

    def twin(self, candidates, line, points):
        """The text of another entry with the same name that stands near the point, or ""."""
        for kind, entry in candidates:
            info = (self.w.creatures if kind == "creature" else self.w.objects).get(entry)
            name = info.name if info else line["name"] if entry == line["entry"] else ""
            others = [(kind, e) for e in self.named.get((kind, (name or "").lower()), ()) if (kind, e) not in candidates]
            if name and (near := self.stand(others, line, points)[0]):
                yards, _kind, other, _s = min(near, key=lambda n: n[:3])
                return "; %s %d of the same name stands %.0f yd from the point" % (kind, other, yards)
        return ""

    def brought(self, candidates, line, points):
        """`(level, why)` of a script, summon or spell that brings one of the candidates, or None."""
        doubt, dead_owner = "", ""
        for who in candidates:
            live, dead, uncast = self.w.sources(self.w.summons.get(who, ()), self.w.summon_spells.get(who, ()))
            if live:
                owner, text = min(live, key=lambda s: (s[0] is not None, str(s)))
                return "certain", "%s is summoned: %s%s" % (self.name(*who), text, self.owner_place(owner, line, points))
            if who[1] in self.summons.where:
                return "certain", "%s is summoned in %s" % (self.name(*who), self.summons.where[who[1]])
            for spell in sorted(uncast):
                if hit := self.scripts.find(spell):
                    return "possible", "%s is summoned by spell %d, which stands in %s" % (self.name(*who), spell, hit)
                doubt = doubt or "spell %d summons it and nothing known casts it" % spell
            if dead:
                dead_owner = dead_owner or "%s would summon it, whose owner has no spawn" % dead[0][1]
        return ("no", doubt or dead_owner) if doubt or dead_owner else None

    def owner_place(self, owner, line, points):
        if not owner or owner[0] not in ("creature", "gameobject"):
            return ""
        near, blocked, far = self.stand([owner], line, points)
        if near or blocked or not far:
            return ""
        return "; its owner %s stands %s" % (self.name(*owner), self.far_text(far, line))

    @staticmethod
    def far_text(far, line):
        _rank, yards, map_id, _kind, _entry, same = far
        return "%.0f yd from the point" % yards if yards is not None else "only on map %d%s, the row is on map %s" % (
            map_id, " (at the row's coordinates)" if same else "", line["map"])

    def credited(self, line, points):
        """`(class, level, why)` of what gives the credit of a MONSTER objective without the creature itself, or None."""
        credit = line["objective_id"]
        if line["objective_type"] != MONSTER or not credit:
            return None
        script = [((kind, entry), "C++ script (%s) of %s" % (how, self.name(kind, entry)))
                  for kind, entry, _action, how in line.get("script_credit") or ()]
        live = self.w.sources([*self.w.credits.get(credit, ()), *script], self.w.credit_spells.get(credit, ()))[0]
        away = None
        for owner, text in live:
            if owner and owner[0] in ("creature", "gameobject"):
                near, blocked, far = self.stand([owner], line, points)
                if not near and not blocked and far:
                    away = away or (far, text)
                    continue
            return "scripted", "certain", "the credit %d comes from %s" % (credit, text)
        if away:
            return "far", "certain", "the credit %d comes from %s, which stands %s" % (credit, away[1], self.far_text(away[0], line))
        return None

    def entries(self, candidates, line, actions, credit=True, level=0):
        """`(class, level, why)` of a line that needs one of the creatures or objects."""
        points = self.points(line)
        near, blocked, far = self.stand(candidates, line, points)
        known = [c for c in candidates if c[1] in (self.w.creatures if c[0] == "creature" else self.w.objects)]
        if near:
            near.sort(key=lambda n: (n[0], n[3].guid))
            fought = "talk" not in actions and actions & FIGHTS or "click" in actions and near[0][1] == "gameobject"
            hard = self.fight(near, line, level) if fought else None
            if hard and credit and (by_script := self.credited(line, points)) and by_script[0] == "scripted":
                return by_script
            other = near[0][2] != candidates[0][1] and self.name(*near[0][1:3])
            return hard or ("ok", "certain", "%s %.0f yd from the point" % (other or "stands", near[0][0]))
        by_credit = self.credited(line, points) if credit else None
        if by_credit and by_credit[0] == "scripted":
            return by_credit
        brought = self.brought(candidates, line, points)
        if brought and brought[0] != "no":
            return "scripted", *brought
        if blocked:
            verdict, yards, kind, entry = max(blocked, key=lambda b: (b[0].rank, -b[1]))
            return verdict.kind, "certain" if verdict.rank != MAYBE else "possible", "%s %.0f yd from the point: %s%s" % (
                self.name(kind, entry), yards, verdict.why, "" if len(blocked) == 1 else " (%d spawns near)" % len(blocked))
        if by_credit:
            return by_credit
        twin = self.twin(candidates, line, points)
        if far:
            return "far", "possible" if twin else "certain", "%s stands %s%s" % (self.name(*far[3:5]), self.far_text(far, line), twin)
        if not known:
            return "no_template", "possible" if twin else "certain", "no %s_template row for %s%s" % (
                candidates[0][0], ", ".join(str(e) for _k, e in candidates[:6]), twin)
        kind, entry = known[0]
        _rank, unit, extra = self.rank.get(entry, (0, 0, 0))
        script = self.w.script(kind, entry)
        doubts = [brought[1]] if brought else []
        if hit := self.scripts.find(entry):
            doubts.append("%d stands in %s" % (entry, hit))
        if script:
            doubts.append("it runs C++ script %s" % script)
        why = "no spawn of %s on any map" % self.name(kind, entry) + ("; " + "; ".join(doubts) if doubts else "") + twin
        level = "possible" if doubts or twin else "certain"
        if kind == "creature" and credit and line["objective_type"] == MONSTER and (
                extra & FLAG_EXTRA_TRIGGER or unit & UNIT_FLAG_UNINTERACTIBLE or MARKER_NAME.search(self.w.creatures[entry].name)):
            _live, dead, uncast = self.w.sources(self.w.credits.get(line["objective_id"], ()), self.w.credit_spells.get(line["objective_id"], ()))
            if owners := sorted({(own, text) for own, text in dead if own}):
                why += "; %s, which has no spawn, gives the credit (%s)" % (self.name(*owners[0][0]), owners[0][1])
            elif uncast := sorted(uncast):
                level, why = "possible", why + "; spell %d gives the credit and nothing known casts it" % uncast[0]
            return "no_credit", level, why + "; a credit marker nothing credits (`quest-audit check --quest %s`)" % line["quest"]
        return "no_spawn", level, why

    # -- lines --
    def giver(self, line):
        quest, role = line["quest"], line["role"]
        if quest not in self.w.quests:
            return "no_giver", "certain", "quest %d has no quest_template row" % quest
        rel = self.probe.quest_givers(quest)
        givers = [(g.kind, g.entry) for g in (rel.starters if role == "starter" else rel.enders)]
        finding = self.probe.giver_defect(quest, role)
        exempt = finding[1] if finding and finding[0].endswith("_exempt") else ""
        if not givers and not exempt and (scripted := self.offered(quest, role)):
            return scripted
        if not givers:
            return ("ok", "certain", "needs no giver: " + exempt) if exempt else (
                "no_giver", "certain", "no %s relation row%s" % (role, "; the guide names %s" % self.name(line["kind"], line["entry"])
                                                                if line["kind"] != "quest" else ""))
        givers.sort(key=lambda g: g != (line["kind"], line["entry"]))
        got = self.entries(givers, line, set(), credit=False)
        return ("ok", "certain", "needs no giver: " + exempt) if exempt and got[0] not in ("ok", "scripted") else got

    def offered(self, quest, role):
        """`(class, certainty, why)` of what starts or completes a quest without a quest giver, or None."""
        if role == "starter" and self.offers.get(quest):
            return "scripted", "certain", "offered by %s" % self.offers[quest][0]
        for spell in self.quest_spells.get((EFFECT_QUEST_START if role == "starter" else EFFECT_QUEST_COMPLETE, quest), ()):
            verb = "starts" if role == "starter" else "completes"
            live = self.w.sources((), [spell])[0]
            if live:
                return "scripted", "certain", "spell %d %s it (%s)" % (spell, verb, live[0][1])
            if hit := self.scripts.find(spell):
                return "scripted", "possible", "spell %d %s it and stands in %s" % (spell, verb, hit)
        if hit := self.summons.quests.get(quest):
            return "no_giver", "possible", "no %s relation row; a C++ script names the quest (%s)" % (role, hit)
        return None

    def item(self, line, level):
        w, item, quest = self.w, line["entry"], self.w.quests.get(line["quest"])
        if self.items and item not in self.items:
            return "no_template", "certain", "no item %d in ItemSparse" % item
        if item in w.start_items or item in w.reward_quest:
            own = quest and item == quest.start_item
            return "ok", "certain", "given with quest %s" % (line["quest"] if own else w.reward_quest.get(item, "(StartItem)"))
        sources = [("creature", c) for loot in sorted(w.loot_ids("creature", item)) for c in sorted(w.loot_id_creatures.get(loot, ()))]
        sources += [("gameobject", g) for loot in sorted(w.loot_ids("gameobject", item)) for g in sorted(w.go_loot.get(loot, ()))]
        sellers = [("creature", v) for v, _cost in w.vendors.get(item, ())]
        if item not in self.loot_known:
            sources += [(f["kind"], f["entry"]) for f in line.get("from", ()) if f["how"] == "loot"]
            sellers += [(f["kind"], f["entry"]) for f in line.get("from", ()) if f["how"] == "vendor"]
        found = []
        for group, actions in ((sources, FIGHTS), (sellers, set())):
            if group:
                found.append(self.entries(list(dict.fromkeys(group)), line, actions, credit=False, level=level))
        if any(f[0] == "ok" for f in found):
            return next(f for f in found if f[0] == "ok")
        live, dead, uncast = w.sources(w.gives.get(item, ()), w.item_spells.get(item, ()))
        if live:
            return "scripted", "certain", "given by %s" % live[0][1]
        if other := sorted(w.other_loot.get(item, ())):
            return "ok", "certain", "in %s loot" % ", ".join(other)
        if found:
            best = max(found, key=lambda f: CLASSES.index(f[0]))
            if best[0] == "far" and line["actions"] == ["use"]:
                return "ok", "certain", "used here, had elsewhere: " + best[2]
            return best[0], best[1], "its source " + best[2]
        if line["actions"] == ["use"] and not line["quest"]:
            return "ok", "possible", "used only by who carries it: the row belongs to no quest, and nothing gives %s" % self.name("item", item)
        doubts = ["spell %d creates it, nothing known casts it" % s for s in sorted(uncast)[:1]]
        doubts += ["%s would give it, whose owner has no spawn" % dead[0][1]] if dead else []
        if hit := self.scripts.find(item):
            doubts.append("%d stands in %s" % (item, hit))
        if item not in self.loot_known:
            doubts.append("the dump holds no loot rows for it: no quest objective or bot_guide_step row names it")
        elif not line["quest"]:
            doubts.append("the row belongs to no quest")
        carriers = [self.name("creature", c) for c in sorted(w.creature_questitem.get(item, ()))[:4]]
        carriers += [self.name("gameobject", g) for g in sorted(w.go_questitem.get(item, ()))[:4]]
        return "no_source", "possible" if doubts else "certain", "no loot, vendor, quest, spell or script gives %s%s%s" % (
            self.name("item", item), "; the client lists it on " + ", ".join(carriers) if carriers else "",
            "; " + "; ".join(doubts) if doubts else "")

    def classify(self, line, level=0):
        """`(class, certainty, why)`; the certainty is `certain` or `possible`, as in `check`. `level`: see `fight`."""
        if line["role"] != "target":
            return self.giver(line)
        if line["kind"] == "item":
            return self.item(line, level)
        candidates = [(line["kind"], line["entry"]), *((k, e) for k, e in line["any_of"])]
        if line["objective_type"] in (MONSTER, TALKTO) and line["kind"] == "creature":
            credit = line["objective_id"]
            candidates += [("creature", c) for c in (credit, *self.w.killers.get(credit, ()))]
        return self.entries(list(dict.fromkeys(candidates)), line, set(line["actions"]), level=level)


_Phased = namedtuple("_Phased", "phase_id phase_group")


def read_targets(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]
