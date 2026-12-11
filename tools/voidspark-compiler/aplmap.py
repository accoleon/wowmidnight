#!/usr/bin/env python3
"""Voidspark APL C++ -> our rotation DSL: the mapper + refusal report (roadmap item 264, stage 2).

The DSL is the port's carrier (`bot_rotation_strategies.rotation`, one row per (strategy, spec)).
It is deliberately a *serialization of Voidspark's own predicate surface*: one gate name per
snapshot call, so the C++ evaluator implements each gate once and the port's fidelity is limited
only by the rules that are structurally unexpressible. A rule that cannot be translated is
**refused with its reason and its source text**, never guessed.

Grammar (one rule per line, first match wins, `#` starts a comment):

    when <expr> -> <action>

    expr    := ternary
    ternary := or ( '?' expr ':' expr )?
    or      := and ( 'or' and )*
    and     := not ( 'and' not )*
    not     := 'not' not | cmp
    cmp     := add ( ('<=' | '>=' | '<' | '>' | '==' | '!=') add )?
    add     := mul ( ('+' | '-') mul )*
    mul     := atom ( ('*' | '/') atom )*
    atom    := '(' expr ')' | gate | number | symbol
    gate    := NAME [ '(' expr {',' expr} ')' ]   # args are expressions, not only numbers:
                                                  # `kick_target(in_battleground or in_arena, 5)`
    quant   := ('any' | 'count') '(' set ',' expr ')'
    symbol  := NAME            # an enum constant (e.g. `tank`), compared against a gate
    action  := 'cast' number [target] | 'pet_cast' number [target] | 'start_attack'
    target  := 'victim' | 'untaunted' | 'interruptible' | 'kick' | 'lowest_ally'
             | 'lowest_mana_ally' | 'group_tank' | 'self' | 'focus'

A bare gate in a boolean position is truthiness. Arithmetic over value gates is allowed, so a
computed guard like `(victim_hp * 100) / victim_max_hp <= 20` needs no engine special case.
"""

from __future__ import annotations

import re

# The declared gate vocabulary (`name -> (kind, arity)`) lives in the DSL tooling, not here:
# `contrib/bots/rotation-dsl/dsl_vocab.py` (framework tree). Both importers emit against it (`dslcheck.py` validates
# every published rule against it, and `dslcheck.py --check-engine` cross-checks it against the
# engine's own `GATES[]`), so it cannot belong to one importer.

# `ctx.<path>` (a call or a bare field) -> gate name. The one table the C++ side must satisfy.
SNAPSHOT = {
    "ctx.bot.in_combat": "in_combat",
    "ctx.bot.is_alive": "is_alive",
    "ctx.bot.hp_pct": "self_hp_pct",
    "ctx.bot.is_moving": "is_moving",
    "ctx.bot.has_pet": "has_pet",
    "ctx.bot.self_dispellable": "self_dispellable",
    "ctx.bot.map_id": "map_id",
    "ctx.bot.role": "role",
    "ctx.bot.curr_target": "victim",
    "ctx.bot.can_cast_while_moving": "can_cast_while_moving",
    "ctx.bot.last_cast_spell_id": "last_cast_spell_id",
    "ctx.bot.power": "power",
    "ctx.bot.power_pct": "power_pct",
    "ctx.bot.max_power": "max_power",
    "ctx.bot.knows_spell": "knows",
    "ctx.bot.is_ready": "ready",
    "ctx.bot.has_aura": "has_aura",
    "ctx.bot.aura_stacks": "aura_stacks",
    "ctx.bot.find_aura": "find_aura",
    "ctx.bot.has_mechanic": "has_mechanic",
    "ctx.bot.buffs_on_self": "buffs_on_self",
    "ctx.bot.enemies_within": "enemies_within",
    "ctx.bot.attackers_count": "attackers",
    "ctx.bot.fightable_attackers_count": "fightable_attackers",
    "ctx.bot.enemy_without_my_aura": "enemy_without_my_aura",
    "ctx.bot.victim": "victim",
    "ctx.bot.victim_info": "victim_info",
    "ctx.bot.target_dispellable": "target_dispellable",
    "ctx.bot.interruptible_caster": "interruptible_caster",
    "ctx.bot.kick_target": "kick_target",
    "ctx.bot.untaunted_enemy": "untaunted_enemy",
    "ctx.group.tank": "group_tank",
    "ctx.group.members": "group_members",
    "ctx.group.lowest_hp": "group_lowest_hp",
    "ctx.group.lowest_hp_on_map": "lowest_hp_on_map",
    "ctx.group.dead_member": "dead_member",
    "ctx.group.dead_member_priority": "dead_member_priority",
    "ctx.group.dispel_candidate": "dispel_candidate",
    "ctx.group.lowest_mana_caster": "lowest_mana_caster",
    "ctx.aoe_preference": "aoe_preference",
    "ctx.pvp.in_battleground": "in_battleground",
    "ctx.pvp.in_arena": "in_arena",
    "ctx.pvp.under_player_attack": "under_player_attack",
    # ---- item 266: the demanded snapshot surface (gates declared in dsl_vocab.GATES) ----
    "ctx.bot.is_casting": "is_casting",
    "ctx.bot.cd_remaining": "cd_remaining",
    "ctx.bot.max_hp": "max_hp",
    "ctx.bot.is_in_instance": "is_in_instance",
    "ctx.bot.melee_attackers_within": "melee_attackers_within",
    "ctx.bot.pet_guid": "pet_guid",
    "ctx.bot.pet_hp_pct": "pet_hp_pct",
    "ctx.bot.find_pet_aura": "find_pet_aura",
    "ctx.bot.pet_can_bloodlust": "pet_can_bloodlust",
    "ctx.bot.charges": "charges",
    "ctx.group.group_has_mechanic": "group_has_mechanic",
    # `ShouldCancelHealForSwapImpl`'s cast-swap probe (7 specs wrap it).
    "ctx.bot.current_cast_remaining": "current_cast_remaining",
    "ctx.bot.current_cast_spell_id": "current_cast_spell_id",
    "ctx.bot.current_cast_target": "current_cast_target",
    # `PickHamstringTarget`'s peel predicate reads the friendly flag carrier's guid; the DSL's
    # vocabulary has no flag-carrier gate, so it folds onto the rule's own `in_battleground`
    # term (the FC-peel branch is already gated by `in_battleground`, so the fold drops only that
    # branch - a documented simplification).
    "ctx.pvp.friendly_flag_carrier": "in_battleground",
}

# Pointer fields with a value meaning of their own (everything else renders `<ptr>_<field>`).
PTR_FIELDS = {
    ("victim_info", "hp"): "victim_hp",
    ("victim_info", "max_hp"): "victim_max_hp",
    ("victim", "hp"): "victim_hp",
    ("victim", "max_hp"): "victim_max_hp",
    ("group_tank", "hp_pct"): "group_tank_hp_pct",
    ("lowest_hp_on_map", "hp_pct"): "lowest_hp_on_map_hp_pct",
    # `tank->online` / `lowest_mana_caster->online`: the pointer gate's own `UnitFor` already
    # requires the member alive and on the bot's map (`BotRotationMgr.cpp` `TargetKind::GroupTank`
    # / `LowestManaAlly`), so the truthiness of the gate *is* "online". Mapping the field onto the
    # declared pointer gate keeps the comparison without inventing `_online` names the vocabulary
    # does not declare.
    ("group_tank", "online"): "group_tank",
    ("lowest_mana_caster", "online"): "lowest_mana_caster",
}

# The postfix methods the family calls on a snapshot pointer.
PTR_METHODS = {"IsEmpty": "empty", "is_empty": "empty", "IsValid": "valid", "online": "online"}

# `ctx.bot.raw().<path>` read as a value (the family's own position/guid accessors).
RAW_FIELDS = {
    "ctx.bot.raw().guid": "self_guid",
    "ctx.bot.raw().position.x": "self_pos_x",
    "ctx.bot.raw().position.y": "self_pos_y",
    "ctx.bot.raw().position.z": "self_pos_z",
    "ctx.bot.raw().hp_pct": "self_hp_pct",
    # The movement chain (class 8: `CanShapeshiftNow`'s five callers). `P.field` then renders the
    # two derived bools off the bound `movement` gate (`movement_is_mounted` / `_is_flying`).
    "ctx.bot.raw().movement": "movement",
    "ctx.bot.raw().movement.is_mounted": "movement_is_mounted",
    "ctx.bot.raw().movement.is_flying": "movement_is_flying",
}

# Aggregates over `ctx.bot.raw()`: the loop shapes the family uses, named rather than inlined.
RAW_AGGREGATES = {
    "combat.attackers": "attackers",
    "combat.nearby_enemies": "alive_nearby_enemies",
    "auras.own_auras": "own_auras",
    "auras.target_auras": "target_auras",
    "attackers": "attackers",
    "nearby_enemies": "alive_nearby_enemies",
    "own_auras": "own_auras",
    "target_auras": "target_auras",
}

TARGET_ALIASES = {
    "untaunted_enemy": "untaunted", "interruptible_caster": "interruptible",
    "kick_target": "kick", "lowest_hp_on_map": "lowest_ally",
    "lowest_hp": "lowest_ally", "lowest_mana_caster": "lowest_mana_ally",
    # The `cast_at` position form names a *position* (`victim_info_x`, `victim_info_y`, ...) whose
    # owner is the spell's target: the DSL's `victim` is the thing the evaluator reads a position
    # from, so the field suffix is stripped before this table is consulted (`two_arm_action`).
    "victim_info": "victim",
    # A resolved position from the bot itself (`float bx, by, bz; ctx.bot.position(bx, by, bz);`)
    # names the bot's own position; the DSL's target is `self`.
    "self_pos": "self",
}

# The pointer gates whose *selection* reads its arguments (roadmap item 344). Where the family's
# action target is one of these - a local bound to the call - the port keeps the call, arguments
# and all, instead of folding it to the engine's argument-less alias: the cast then lands on the
# member the rule's predicate picked. Two of them matter beyond fidelity. A bare
# `enemy_without_my_aura` target answers 0 (`G_EnemyWithoutMyAura` reads `Args[0]`, and an empty
# argument list is `Value::Num(0)`), the evaluator reads a resolved null as "no target" and skips
# the rule, so the ten off-target-DoT rules never cast at all; and `lowest_hp_on_map` /
# `dispel_candidate` re-discard the role and the dispel class their predicates just filtered on.
# `dslcheck.py`'s `target()` accepts the call form and the engine's `ParseTarget` already parses it
# with `ParseExpr`, so the same gate body answers both positions.
ARG_TARGET_GATES = frozenset((
    "kick_target", "untaunted_enemy", "lowest_hp_on_map", "dispel_candidate",
    "dead_member", "dead_member_priority", "enemy_without_my_aura",
))

ACTION_TARGETS = {
    "ctx.bot.victim": "victim",
    "ctx.bot.untaunted_enemy": "untaunted",
    "ctx.bot.interruptible_caster": "interruptible",
    "ctx.bot.kick_target": "kick",
    "ctx.group.lowest_hp": "lowest_ally",
    "ctx.group.lowest_hp_on_map": "lowest_ally",
    "ctx.group.lowest_mana_caster": "lowest_mana_ally",
    "ctx.group.tank": "group_tank",
    "self": "self",
    "ctx.bot.guid": "self",
    "ctx.bot.raw().guid": "self",
}

# `ctx.group.members()` / its bound alias (`*members`) is the party-member set, not a
# `ctx.bot.raw().*` aggregate (§3.9). Consulted where `RAW_AGGREGATES` is.
SET_ALIASES = {
    "ctx.group.members": "party_members",
    "members": "party_members",
    "*members": "party_members",
}

# Scalar (`C`-style) casts the family writes as calls: `int64_t(t->hp)`, `uint32_t(x)`. They are
# identity on the value for our purposes (the DSL has one numeric domain), so they must not become
# snapshot calls (`int64_t()` read as an accessor was a refusal). `static_cast<T>(x)` is already
# peeled in `P.atom`.
SCALAR_CASTS = frozenset((
    "int8_t", "uint8_t", "int16_t", "uint16_t", "int32_t", "uint32_t", "int64_t", "uint64_t",
    "size_t", "int8", "uint8", "int16", "uint16", "int32", "uint32", "int64", "uint64",
    "int", "unsigned", "float", "double", "bool",
))


# Power indexes and other globals the family names but does not declare per translation unit.
GLOBAL_ENUMS = {
    "POWER_MANA": 0, "POWER_RAGE": 1, "POWER_FOCUS": 2, "POWER_ENERGY": 3,
    "POWER_COMBO_POINTS": 4, "POWER_RUNES": 5, "POWER_RUNIC_POWER": 6, "POWER_SOUL_SHARDS": 7,
    "POWER_LUNAR_POWER": 8, "POWER_HOLY_POWER": 9, "POWER_ALTERNATE": 10, "POWER_MAELSTROM": 11,
    "POWER_CHI": 12, "POWER_INSANITY": 13, "POWER_ARCANE_CHARGES": 16, "POWER_FURY": 17,
    "POWER_PAIN": 18, "POWER_ESSENCE": 19,
    "true": 1, "false": 0,
    # `int64_t shortest_ms = INT64_MAX;` (ShouldRollTheBones): the sentinel initial value; the
    # loop below rebinds the name to the aura-set minimum before it is read.
    "INT64_MAX": 9223372036854775807,
}

# `DispelType::Magic` and friends, as the engine's `DISPEL_*` values. The three dispel gates read
# the argument as a filter (roadmap item 344): `self_dispellable`/`target_dispellable` narrow the
# harmful-aura scan to that type (`HasDebuffOfType`; the bodies read `Args[0]`) and
# `dispel_candidate` narrows the ordered member scan. The DSL's atom rule needs a *number*, not the
# bare name `magic` the qualified enum would otherwise render as; mapping by name keeps the
# spelling faithful.
DISPEL_TYPES = {"none": 0, "magic": 1, "curse": 2, "disease": 3, "poison": 4, "stealth": 5,
                "invisibility": 6, "all": 7, "enrage": 9}


# --------------------------------------------------------------------------------------------
# item 266: the family's *value* helpers (roadmap item 264's class 1). A non-bool helper whose
# body branches was refused before; these declared nodes let the same helper resolve to a node
# of the existing vocabulary (`count(party_members, …)`, a pointer gate, or a new derived spell
# name). `HelperMap.resolve` consults `VALUE_HELPERS` before the branch refusal, so the mapping
# lives beside the rest of the mapper's tables.
# --------------------------------------------------------------------------------------------
# `PickKnown(ctx, modern, legacy)` picks one of five pairs; one derived name per purpose, keyed
# by the constant *names* (resolved to the unit's values at call time).
PICK_KNOWN_DERIVED = {
    ("DEMON_SPIKES_V", "DEMON_SPIKES"): "demon_spikes",
    ("FIERY_BRAND_V", "FIERY_BRAND"): "fiery_brand",
    ("FEL_DEVASTATION_V", "FEL_DEVASTATION"): "fel_devastation",
    ("SIGIL_OF_FLAME_V", "SIGIL_OF_FLAME"): "sigil_of_flame",
    ("THROW_GLAIVE_V", "THROW_GLAIVE"): "throw_glaive",
}

# `knows(A) ? A : HEROISM` / the nested `… ? … : 0` form -> the engine's derived spell.
DERIVED_TERNARY = {
    ("BLOODLUST", "HEROISM"): "bloodlust",
}

# `if (…) e.cast(A); else e.cast(B);` where A/B are one ability's own variants.
DERIVED_ACTION_PAIRS = {
    ("BLADE_DANCE_HAVOC", "BLADE_DANCE"): "blade_dance",
}

# The ordered `dispel_candidate(DispelType::X)` walk -> the selector gate (§1.2.1). Keyed by the
# walk, not the helper name: every translation unit defines `DispelTarget` with its own order.
DISPEL_WALKS = {
    ("magic", "curse", "poison"): "dispel_target",
    ("curse", "poison"): "dispel_curse_poison",
    ("disease", "poison"): "dispel_disease_poison",
    ("disease", "poison", "magic"): "dispel_disease_poison_magic",
    ("magic", "poison"): "dispel_magic_poison",
    ("magic", "disease", "poison"): "dispel_magic_disease_poison",
    ("magic", "curse"): "dispel_magic_curse",
    ("curse",): "dispel_curse",
}
_DISPEL_CAND_RE = re.compile(r"dispel_candidate\s*\(\s*(?:[A-Za-z_]\w*::)*DispelType::(\w+)\s*\)")
_DISPEL_TYPE_NAMES = {v: k for k, v in DISPEL_TYPES.items()}


def dispel_walk_selector(body: str):
    """The selector an ordered `dispel_candidate` walk names, or None when the walk is unknown."""
    names = tuple(m.group(1).lower() for m in _DISPEL_CAND_RE.finditer(body))
    return DISPEL_WALKS.get(names)


def dispel_pick_selector(node):
    """The ordered selector a `dispel_candidate(<DispelType>)` *picker* names, else None.

    Detox's `m = dispel_candidate(Disease); if (!m) m = dispel_candidate(Poison); if (!m) m =
    dispel_candidate(Magic);` folds to a `("pick", […])` alias whose branches are the typed
    `dispel_candidate` gates. The branch order is the family's own dispel walk, so the member read
    (`m->guid`) is the selector that walk names (`DISPEL_WALKS`), not the bare `dispel_candidate`
    whose any-debuff scan would spend the rule on a curse-only member (roadmap item 353).
    """
    if node[0] != "pick":
        return None
    walk = []
    for branch in node[1]:
        if branch[0] != "gate" or branch[1] != "dispel_candidate" or len(branch) < 3:
            return None
        args = branch[2]
        if len(args) != 1 or args[0][0] != "num":
            return None
        name = _DISPEL_TYPE_NAMES.get(args[0][1])
        if name is None:
            return None
        walk.append(name)
    return DISPEL_WALKS.get(tuple(walk))


def aura_id_disjunction(ids):
    """`spell_id == A or spell_id == B or …` over the given constant aura ids."""
    terms = [("cmp", "==", ("gate", "spell_id"), ("num", v)) for v in _num_values(ids)]
    node = terms[0]
    for t in terms[1:]:
        node = ("or", node, t)
    return node


def _num_values(ids):
    """The ids as plain ints (the list branch binds `("num", x)` nodes)."""
    return [i[1] if isinstance(i, tuple) and i and i[0] == "num" else int(i) for i in ids]


def aura_min_under(ids, op, k):
    """`min(remaining of the aura-id set) <op> k` -> `any(own_auras, <in set> and remaining_ms <op> k)`."""
    return ("gate", "any", [("gate", "own_auras"),
                            ("and", aura_id_disjunction(ids),
                             ("cmp", op, ("gate", "remaining_ms"), ("num", int(k))))])


# `for (uint32 bid : kRtbBuffs) { if (AuraEntry const* a = ctx.bot.find_aura(bid)) { ++active;
# if (a->remaining.count() < shortest_ms) shortest_ms = a->remaining.count(); } }` - the one
# accumulator loop over a *constant* aura-id array (ShouldRollTheBones): `active` becomes a
# `count(own_auras, …)` and `shortest_ms` an aura-set minimum (`aura_min_under`, applied where the
# name is compared).
AURA_SET_LOOP_RE = re.compile(
    r"^\{?\s*if\s*\(\s*(?:AuraEntry|auto)\s+const\s*\*\s*(\w+)\s*=\s*"
    r"ctx\s*\.\s*bot\s*\.\s*find_aura\s*\(\s*(\w+)\s*\)\s*\)\s*\{?\s*\+\+\s*(\w+)\s*;\s*"
    r"if\s*\(\s*\1\s*->\s*remaining\s*\.\s*count\s*\(\s*\)\s*<\s*(\w+)\s*\)\s*"
    r"\4\s*=\s*\1\s*->\s*remaining\s*\.\s*count\s*\(\s*\)\s*;?\s*\}?\s*\}?\s*$", re.S)


def aura_set_accumulator(body, var):
    """The `(count_name, min_name)` a `for (v : ids)` accumulator body binds, or None."""
    m = AURA_SET_LOOP_RE.match(strip_comments(body).strip())
    if not m or m.group(2) != var:
        return None
    return m.group(3), m.group(4)


# `constexpr uint32 NAME[] = { … };` - a constant id array (ShouldRollTheBones's `kRtbBuffs`).
CONSTEXPR_LIST_RE = re.compile(
    r"^(?:static\s+)?constexpr\s+[\w:]+\s+(\w+)\s*\[\s*\]\s*=\s*\{(.*)\}\s*;?\s*$", re.S)


def _count_wounded(args):
    """`WoundedFriendCount(ctx, N)` -> `count(party_members, hp_pct <= N)`."""
    below = args[0] if args else ("num", 45)
    return ("count", "party_members", ("cmp", "<=", ("gate", "hp_pct"), below))


VALUE_HELPERS = {
    # count helpers -> the party-member aggregate set
    "WoundedFriendCount": _count_wounded,
    "MagicAfflictedAllyCount": ("count", "party_members", ("gate", "dispellable", [("num", 1)])),
    # pointer pickers -> a declared pointer gate (also an action target, §5)
    "LowestFriendOrSelf": ("gate", "lowest_friend"),
    "PickHealTarget": ("gate", "lowest_friend"),
    "PickOffTargetCC": ("gate", "cc_target"),
    "PrescienceTarget": ("gate", "prescience_target"),
    "PickHammerOfJusticeTarget": ("gate", "hammer_of_justice_target"),
    "PickHamstringTarget": ("gate", "hamstring_target"),
    "DispelTargetCursePoison": ("gate", "dispel_curse_poison"),
    "DispelTargetCleanseDPB": ("gate", "dispel_disease_poison"),
    "PoisonDiseaseTarget": ("gate", "dispel_disease_poison"),
    "CurseDispelTarget": ("gate", "dispel_curse"),
    # `OffensivePIBeneficiary` picks the first non-self DPS: the declared `prescience_target`
    # selection (first non-self DPS, else tank) is the vocabulary's own name for that pick.
    "OffensivePIBeneficiary": ("gate", "prescience_target"),
    # picked spell ids -> a declared derived name (the engine resolves the ordered variant list)
    "KnownCorruption": ("derived", "corruption"),
    "KnownSoulstone": ("derived", "soulstone"),
    "KnownImmolate": ("derived", "immolate"),
    "BestShadowstepSpell": ("derived", "shadowstep"),
    "BestRollTheBonesSpell": ("derived", "roll_the_bones"),
    "BestShurikenStormSpell": ("derived", "shuriken_storm"),
    # `TargetDistSq(ctx, *t)` is the squared distance to the victim: the DSL's numeric domain has
    # one `target_distance` gate, so the square is the gate multiplied by itself.
    "TargetDistSq": ("arith", "*", ("gate", "target_distance"), ("gate", "target_distance")),
}

# Helpers whose selector comes from their own body (the ordered dispel walk), not their name.
DISPEL_BODY_HELPERS = frozenset(("DispelTarget",))

# Element reads the family spells differently from the declared element fields.
ELEM_FIELD_ALIASES = {"casting_spell": "spell_id", "online": "alive",
                      # The family's aura member is `remaining` (an `Ms`), the aura-set element
                      # field the engine declares is `remaining_ms` (BotRotationMgr.cpp:1473).
                      "remaining": "remaining_ms"}

# `.count()` on a duration gate is the identity (the family's `Ms::count()` -> milliseconds).
NOOP_METHODS = frozenset(("count",))

# `LowestFriendOrSelf(ctx).hp_pct` / `PickHealTarget(ctx).hp_pct`: the declared read of the
# value helper's picked pointer (the same `<gate>_hp_pct` `P.field` would emit off a bound alias).
VALUE_HELPER_FIELDS = {
    ("lowest_friend", "hp_pct"): "lowest_friend_hp_pct",
}


def value_helper_node(name, args, consts, body=None):
    """The AST node for a declared value helper, or None when the name is not one of them."""
    if name in DISPEL_BODY_HELPERS:
        sel = dispel_walk_selector(body or "")
        return ("gate", sel) if sel else None
    if name == "PickKnown":
        vals = tuple(a[1] for a in args if a and a[0] == "num")
        if len(vals) != 2:
            return None
        for (modern, legacy), derived in PICK_KNOWN_DERIVED.items():
            if (consts.get(modern), consts.get(legacy)) == vals:
                return ("derived", derived)
        return None
    spec = VALUE_HELPERS.get(name)
    if spec is None:
        return None
    return spec(args) if callable(spec) else spec


def derive_ternary(node, consts):
    """`knows(A) ? A : knows(B) ? B : 0` (and the two-arm form) -> the declared derived spell."""
    if node[0] != "ternary" or node[2][0] != "num":
        return node
    legacy = node[3]
    while legacy[0] == "ternary" and legacy[3] == ("num", 0):
        legacy = legacy[2]
    if legacy[0] != "num":
        return node
    for (modern, old), derived in DERIVED_TERNARY.items():
        if (consts.get(modern), consts.get(old)) == (node[2][1], legacy[1]):
            return ("derived", derived)
    return node


def derive_action_pair(action_body, consts):
    """`if (knows(A) && ready(A)) e.cast(A); else e.cast(B);` -> the derived name, or None."""
    m = re.fullmatch(
        r"if\s*\(\s*ctx\.bot\.knows_spell\(\s*(\w+)\s*\)\s*&&\s*ctx\.bot\.is_ready\(\s*\1\s*\)\s*\)"
        r"\s*e\s*\.\s*cast\(\s*(\w+)\s*\)\s*;?\s*else\s*e\s*\.\s*cast\(\s*(\w+)\s*\)\s*;?", action_body, re.S)
    if not m or m.group(1) != m.group(2):
        return None
    for (modern, old), derived in DERIVED_ACTION_PAIRS.items():
        if (consts.get(modern), consts.get(old)) == (consts.get(m.group(2)), consts.get(m.group(3))):
            return derived
    return None


# The family's `ctx.group.lowest_hp_on_map(map_id, role, x, y, z, yards)` selection probe. The DSL
# gate keeps the family's positional args minus the `x, y, z` triple (which the engine derives from
# the bot itself): the engine reads Args[0] = map id, Args[1] = role filter, Args[2] = yard range,
# and stays valid bare (arity is a minimum).
ROLE_TOKENS = {"tank": "tank", "healer": "healer", "dps": "damage", "damage": "damage",
               "unknown": "unknown", "none": "unknown"}


def lowest_hp_on_map_node(args):
    """`lowest_hp_on_map(map_id[, role][, x, y, z][, yards])` -> the DSL gate call."""
    dsl_args = [args[0]] if args else []
    role = yards = None
    for node in args[1:]:
        if node[0] == "sym" and node[1] in ROLE_TOKENS:
            role = ("sym", ROLE_TOKENS[node[1]])
        elif role is not None and node[0] == "num":
            yards = node
    if role is not None:
        dsl_args.append(role)
        if yards is not None:
            dsl_args.append(yards)
    return ("gate", "lowest_hp_on_map", dsl_args) if dsl_args else ("gate", "lowest_hp_on_map")


class Refusal(Exception):
    """A construct the mapper will not translate. Carries its reason for the report."""


# --------------------------------------------------------------------------------------------
# A very small C++ expression scanner + recursive-descent parser over the grammar above.
# --------------------------------------------------------------------------------------------
TOKEN_RE = re.compile(r"""
      (?P<ws>\s+)
    | (?P<num>[0-9][0-9']*(?:\.[0-9]*)?[fF]?)
    | (?P<str>"(?:[^"\\]|\\.)*")
    | (?P<op>->|::|&&|\|\||<=|>=|==|!=|\+\+|--|[-+*/%<>!&|^~()\[\]{},.;=?:])
    | (?P<id>[A-Za-z_][A-Za-z_0-9]*)
""", re.X)


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def tokenize(expr: str) -> list[str]:
    out, pos = [], 0
    while pos < len(expr):
        m = TOKEN_RE.match(expr, pos)
        if not m:
            raise Refusal(f"unlexable character {expr[pos]!r} in {expr.strip()[:80]!r}")
        pos = m.end()
        if m.lastgroup != "ws":
            out.append(m.group(0))
    return out


class P:
    """Parser state: tokens + the constant/alias tables of the translation unit."""

    def __init__(self, toks, consts, aliases, unit, helpers=None):
        self.t, self.i, self.consts, self.aliases, self.unit = toks, 0, consts, aliases, unit
        self.helpers = helpers if helpers is not None else {}

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else None

    def next(self):
        tok = self.peek()
        if tok is None:
            raise Refusal("unexpected end of expression")
        self.i += 1
        return tok

    def eat(self, tok):
        if self.peek() != tok:
            raise Refusal(f"expected {tok!r}, got {self.peek()!r}")
        self.i += 1

    # ---- grammar ----
    def expr(self):
        node = self.or_()
        if self.peek() == "?":
            self.next()
            yes = self.expr()
            self.eat(":")
            no = self.expr()
            return derive_ternary(("ternary", node, yes, no), self.consts)
        return node

    def or_(self):
        left = self.and_()
        while self.peek() == "||":
            self.next()
            left = ("or", left, self.and_())
        return left

    def and_(self):
        left = self.not_()
        while self.peek() == "&&":
            self.next()
            left = ("and", left, self.not_())
        return left

    def not_(self):
        if self.peek() == "!":
            self.next()
            return ("not", self.not_())
        return self.cmp()

    def cmp(self):
        left = self.add()
        if self.peek() in ("<=", ">=", "<", ">", "==", "!="):
            op = self.next()
            right = self.add()
            # `ptr == ObjectGuid::Empty` / `ptr != nullptr`: the DSL spells the null test as the
            # pointer gate's own truthiness, so it must not render `victim == empty` (a name the
            # grammar does not know).
            def is_null(n):
                return n == ("null",) or n == ("sym", "empty") or n == ("sym", "nullptr")
            if op in ("==", "!=") and (is_null(left) or is_null(right)):
                other = right if is_null(left) else left
                return ("not", other) if op == "==" else other
            return ("cmp", op, left, right)
        return left

    def add(self):
        left = self.mul()
        while self.peek() in ("+", "-"):
            op = self.next()
            left = ("arith", op, left, self.mul())
        return left

    def mul(self):
        left = self.atom()
        while self.peek() in ("*", "/"):
            op = self.next()
            left = ("arith", op, left, self.atom())
        return left

    def atom(self):
        tok = self.peek()
        if tok == "(":
            self.next()
            node = self.expr()
            self.eat(")")
            return node
        if tok == "-":
            self.next()
            return ("neg", self.atom())
        if tok == "*":
            # Unary deref of a pointer (`TargetDistSq(ctx, *t)`): the DSL's one numeric domain
            # has no pointer-vs-value distinction, so the deref is the identity.
            self.next()
            return self.atom()
        if tok == "&":
            # Address-of an out-parameter (`MagicAfflictedAllyCount(ctx, &cx, &cy, &cz)`): the
            # position is not read by the mapped helper, so the operator is the identity too.
            self.next()
            return self.atom()
        if tok == "[":
            # The family's inlined dispel walk (`DispelTargetWithPriority(ctx, [](…) {…})`):
            # captured as one string and mapped through `DISPEL_WALKS` by `call()`.
            return ("lambda", self.lambda_body())
        if tok is not None and re.fullmatch(r"[0-9][0-9']*(?:\.[0-9]*)?[fF]?", tok):
            return ("num", int(float(self.next().replace("'", "").rstrip("fF"))))
        if tok == "nullptr":
            self.next()
            return ("null",)
        if tok == "{":
            # A braced `std::initializer_list` argument - the family's `PickKnownAndReady(ctx,
            # {A, B, C})` picks the first of A/B/C the bot knows and can cast. Parsed here as a
            # constant list; an `initializer_list` helper then unrolls its `for (id : list)` at
            # translation time (see `Walker.run`), so the picked id is known at translation time.
            self.next()
            items = []
            if self.peek() != "}":
                items.append(self.expr())
                while self.peek() == ",":
                    self.next()
                    if self.peek() == "}":
                        break
                    items.append(self.expr())
            self.eat("}")
            return ("list", items)
        if tok in ("true", "false"):
            self.next()
            return ("num", 1 if tok == "true" else 0)
        if tok in ("static_cast", "dynamic_cast", "reinterpret_cast", "const_cast"):
            self.next()
            self.eat("<")
            depth = 1
            while depth:
                t = self.next()
                if t == "<":
                    depth += 1
                elif t == ">":
                    depth -= 1
            self.eat("(")
            inner = self.expr()
            self.eat(")")
            return inner
        if tok is not None and re.fullmatch(r"[A-Za-z_]\w*", tok):
            return self.ident()
        raise Refusal(f"unexpected token {tok!r}")

    def lambda_body(self):
        """`[](PARAMS) { BODY }` (the inlined dispel walk) -> the body as one token string."""
        self.eat("[")
        while self.peek() not in ("]", None):
            self.next()
        self.eat("]")
        if self.peek() == "(":
            self.next()
            while self.peek() not in (")", None):
                self.next()
            self.eat(")")
        while self.peek() not in ("{", None):
            # The lambda's trailing return type (`-> GroupMemberSummary const*`).
            self.next()
        self.eat("{")
        depth, toks = 1, []
        while depth:
            t = self.next()
            if t == "{":
                depth += 1
            elif t == "}":
                depth -= 1
                if depth == 0:
                    break
            toks.append(t)
        return "".join(toks)

    def ident(self):
        parts = [self.next()]
        path = parts[0]
        field = None
        while self.peek() in (".", "->", "::"):
            sep = self.next()
            name = self.next()
            if sep == "->":
                field = name
                break
            path += sep + name
        if field is not None:
            return self.arrow(path, field)
        if self.peek() == "(":
            self.next()
            args = []
            if self.peek() != ")":
                args.append(self.expr())
                while self.peek() == ",":
                    self.next()
                    args.append(self.expr())
            self.eat(")")
            node = self.call(path, args)
            chain = []
            while self.peek() == ".":
                self.next()
                chain.append(self.next())
            if chain:
                full = f"{path}().{'.'.join(chain)}"
                if full in RAW_FIELDS:
                    node = ("gate", RAW_FIELDS[full])
                elif len(chain) == 1 and node[0] == "gate" and self.peek() != "(":
                    # `PickHealTarget(ctx).guid` / `LowestFriendOrSelf(ctx).hp_pct`: the
                    # generic `<gate>_<field>` read of the picked pointer (the same name a bound
                    # alias renders through `field()`), or the declared special case.
                    node = ("gate", VALUE_HELPER_FIELDS.get(
                        (node[1], chain[0]), PTR_FIELDS.get(
                            (node[1], chain[0]), f"{node[1]}_{chain[0]}")))
                elif self.peek() == "(" and len(chain) == 1:
                    self.eat("(")
                    self.eat(")")
                    node = self.method(node, chain[0], path)
                else:
                    raise Refusal(f"unknown member {'.'.join(chain)!r} on {path}()")
            if node[0] == "raw":
                raise Refusal("ctx.bot.raw() used as a bare value")
            return node
        if path == "ctx":
            return ("ctxarg",)
        if "::" in path:
            tail = path.split("::")[-1].lower()
            if "DispelType" in path and tail in DISPEL_TYPES:
                return ("num", DISPEL_TYPES[tail])
            if "ObjectGuid" in path and tail in ("empty", "null"):
                return ("null",)
            return ("sym", tail)
        if path in self.consts:
            return ("num", self.consts[path])
        if path in self.aliases:
            return self.aliases[path]
        if path in SNAPSHOT:
            return ("gate", SNAPSHOT[path])
        if "." in path:
            base, _, rest = path.partition(".")
            if base in self.aliases and self.aliases[base][0] == "elem":
                rest = rest.replace(".", "_")
                return ("gate", ELEM_FIELD_ALIASES.get(rest, rest))
            if base in self.aliases and self.aliases[base][0] == "gate":
                if rest in PTR_METHODS:
                    # `t.IsEmpty()` / `c.online()` on a bound gate alias: a pointer method, not a
                    # `<gate>_<method>` field read.
                    return self.method(self.aliases[base], rest, base)
                return self.field(base, rest.split(".")[0])
        if path in GLOBAL_ENUMS:
            return ("num", GLOBAL_ENUMS[path])
        if path in self.helpers:
            return self.helpers[path]
        raise Refusal(f"unknown identifier {path!r}")

    def method(self, node, meth, path):
        if node[0] != "gate":
            raise Refusal(f"{meth}() on a non-gate ({path}())")
        if meth in NOOP_METHODS:
            # `.count()` on a duration gate is its millisecond int (identity).
            return node
        kind = PTR_METHODS.get(meth)
        if kind is None:
            raise Refusal(f"unmapped pointer method {meth}()")
        if kind == "empty":
            return ("not", node)
        return ("gate", f"{node[1]}_{kind}")

    def field(self, base, name):
        """`t->hp`, `tank->online`: `t`/`tank` a local alias for a snapshot pointer."""
        node = self.aliases.get(base)
        if node is not None and node[0] == "pick":
            # Detox's ordered `dispel_candidate` chain (item 353): the member read is the ordered
            # selector its branch order names (`DISPEL_WALKS`), not the argument-less gate whose
            # any-debuff scan could spend the rule on a member it cannot dispel.
            selector = dispel_pick_selector(node)
            if selector is not None:
                return ("gate", selector)
            # A member read of a "first non-null" picker takes the last branch (the pre-fold
            # behaviour); only its truthiness is the disjunction (`simplify`).
            node = node[1][-1]
        if node is not None and node[0] == "elem":
            return ("gate", ELEM_FIELD_ALIASES.get(name, name))
        if node is not None and node[0] == "gate":
            gate = node[1]
            if (gate, name) in PTR_FIELDS:
                return ("gate", PTR_FIELDS[(gate, name)])
            return ("gate", f"{gate}_{name}")
        if node is not None:
            # A local folded to `A or B` by the `if (!x) x = Y;` picker (Detox): every branch
            # names the same selector gate, so `m->guid` is that gate, not a per-branch field.
            common = _common_gate(node)
            if common is not None:
                return ("gate", common)
            raise Refusal(f"field {name!r} on a non-snapshot local {base!r}")
        if base in self.consts:
            return ("num", self.consts[base])
        raise Refusal(f"unknown field base {base!r}->{name}")

    # The `AuraEntry const* a = ctx.bot.find_aura(S [, T]);` alias: its members are the declared
    # aura gates, not the generic `<gate>_<field>` the rest of the family gets. The alias's own
    # node carries the id (and the target-ness), so `a->remaining.count()` becomes
    # `self_aura_remaining(S)` / `target_aura_remaining(S)` and `a->stacks` becomes
    # `aura_stacks(S)` / `target_aura_stacks(S)` - no new gate, and no `find_aura_remaining` name
    # the engine does not have. `arrow()` runs for every `->` member, so a non-aura alias falls
    # through to `field()` unchanged.
    AURA_GATES = ("find_aura", "target_aura", "find_pet_aura")
    AURA_MEMBERS = {"remaining": ("self_aura_remaining", "target_aura_remaining"),
                    "stacks": ("aura_stacks", "target_aura_stacks")}

    def arrow(self, base, name):
        counts = self.peek() == "." and self.peek(1) == "count"
        if counts:
            self.next()
            self.next()
            self.eat("(")
            self.eat(")")
        node = self.aliases.get(base)
        if node is not None and node[0] == "pick":
            node = node[1][-1]
        if (node is not None and node[0] == "gate" and node[1] in self.AURA_GATES
                and len(node) > 2):
            if node[1] == "find_pet_aura":
                if name == "remaining" and counts:
                    return ("gate", "pet_aura_remaining", [node[2][0]])
                raise Refusal(f"unmapped pet-aura member {name!r} on {base!r}")
            target = node[1] == "target_aura"
            pair = self.AURA_MEMBERS.get(name)
            if pair is None:
                raise Refusal(f"unmapped aura member {name!r} on {base!r}")
            if name == "remaining" and not counts:
                raise Refusal(f"aura remaining read without .count() on {base!r}")
            return ("gate", pair[1] if target else pair[0], [node[2][0]])
        if counts:
            raise Refusal(f".count() on a non-aura member {base}->{name}")
        node = self.field(base, name)
        if self.peek() == "." and self.peek(1) in PTR_METHODS:
            # `c->guid.IsEmpty()` / `t->guid.online`: the field read keeps its postfix method.
            self.next()
            meth = self.next()
            self.eat("(")
            self.eat(")")
            node = self.method(node, meth, base)
        return node

    def call(self, path, args):
        if path == "ctx":
            return ("ctxarg",)
        args = [a for a in args if a != ("ctxarg",)]
        for a in args:
            if isinstance(a, tuple) and a and a[0] == "lambda":
                # `DispelTargetWithPriority(ctx, [](…){…})`: the inlined ordered walk maps through
                # `DISPEL_WALKS` to its selector gate (§3.6). No lambda grammar is added.
                sel = dispel_walk_selector(a[1])
                if sel:
                    return ("gate", sel)
                raise Refusal("unrecognized dispel-priority lambda")
        if path.rsplit("::", 1)[-1] in SCALAR_CASTS and len(args) == 1:
            # `int64_t(t->hp)`: an identity cast, not an accessor.
            return args[0]
        if path in self.helpers:
            resolve = getattr(self.helpers, "resolve", None)
            return resolve(path, args) if resolve is not None else self.helpers[path]
        if "::" in path:
            tail = path.split("::")[-1].lower()
            if "DispelType" in path and tail in DISPEL_TYPES:
                return ("num", DISPEL_TYPES[tail])
            return ("sym", tail)
        if path == "Rage":
            return ("gate", "power", [("num", 1)])
        if path in ("ctx.bot.find_aura", "ctx.bot.has_aura") and len(args) >= 2:
            # `find_aura(id, target)` / `has_aura(id, target)`: the engine's `find_aura`/`has_aura`
            # read the bot's own aura only (they ignore any second argument), so a target-side read
            # must become the declared `target_aura(id)` gate. The alias keeps the id, which the
            # `->` member mapping then turns into the target-side stacks/remaining gate. Placed
            # before the SNAPSHOT lookup, which would otherwise bind the two-argument call as a
            # bare `find_aura(id, target)`.
            return ("gate", "target_aura", [args[0]])
        if path == "ctx.group.lowest_hp_on_map" and args:
            # The family's selection probe: keep the map id, role filter and yard range as the
            # gate's positional args, dropping the `x, y, z` probe (see `lowest_hp_on_map_node`).
            return lowest_hp_on_map_node(args)
        if path in SNAPSHOT:
            gate = SNAPSHOT[path]
            return ("gate", gate, args) if args else ("gate", gate)
        base_path, _, meth = path.rpartition(".")
        if meth in PTR_METHODS and base_path in SNAPSHOT and not args:
            # `ctx.pvp.friendly_flag_carrier.IsEmpty()`: a pointer method on a snapshot field
            # (the field's gate folds the fact; the method is applied to it).
            return self.method(("gate", SNAPSHOT[base_path]), meth, base_path)
        if "." in path:
            base, _, rest = path.partition(".")
            if base in self.aliases and self.aliases[base][0] == "elem":
                rest = rest.replace(".", "_")
                return ("gate", ELEM_FIELD_ALIASES.get(rest, rest))
            if base in self.aliases and self.aliases[base][0] == "gate":
                head, _, _tail = rest.partition(".")
                if head in PTR_METHODS and not args:
                    # `t.IsEmpty()` on a bound pointer-typed alias: a pointer method on the
                    # alias's gate, not a `<gate>_<method>` field read.
                    return self.method(self.aliases[base], head, base)
                return self.field(base, head)
        if path in GLOBAL_ENUMS:
            return ("num", GLOBAL_ENUMS[path])
        if path == "ctx.bot.raw":
            return ("raw",)
        if path.endswith("_count"):
            return ("gate", path[:-6])
        if path in ("IsEmpty", "empty"):
            raise Refusal("bare IsEmpty() with no receiver")
        raise Refusal(f"unknown snapshot call {path}()")

    @staticmethod
    def call_parts(text, consts, aliases, unit, helpers):
        """`NAME(args)` (and nothing else) -> `(NAME, [arg nodes])`, else None.

        The action path needs the *call*, not its evaluated node: a value helper's returns are
        enumerated (`HelperMap.arms`) before any boolean folding happens.
        """
        try:
            toks = tokenize(text)
        except Refusal:
            return None
        p = P(toks, consts, aliases, unit, helpers)
        if p.peek() is None or not re.fullmatch(r"[A-Za-z_]\w*", p.peek()):
            return None
        path = p.next()
        if p.peek() != "(":
            return None
        p.next()
        args = []
        try:
            if p.peek() != ")":
                args.append(p.expr())
                while p.peek() == ",":
                    p.next()
                    args.append(p.expr())
            p.eat(")")
        except Refusal:
            return None
        if p.peek() is not None:
            return None
        return path, [a for a in args if a != ("ctxarg",)]


# --------------------------------------------------------------------------------------------
# Statements -> expression. Early-return style: guards AND, `if (C) return true` ORs.
# --------------------------------------------------------------------------------------------
DECL_RE = re.compile(
    r"^(?:(?:constexpr|const|static|inline)\s+)*"
    r"(?P<ty>[A-Za-z_][\w:]*(?:\s*<[^;{}()]*>)?(?:\s*,\s*[A-Za-z_]\w*)*"
    r"\s*(?:const)?\s*&{0,2}\s*\*{0,2})\s+(?P<name>\w+)\s*=\s*(?P<rhs>.+)$", re.S)
FOR_HEAD_RE = re.compile(r"^for\s*\(\s*auto\s+const&\s+(?P<var>\w+)\s*:\s*(?P<container>.+?)\s*\)\s*(?P<body>.+)$", re.S)

# A C++17 `if (init; cond)`: the init half may itself be a declaration, whose name the condition
# (and the body) then read - `if (auto const* c = ctx.bot.interruptible_caster()) ...`,
# `if (auto const* mg = ctx.group.dispel_candidate(...); mg && can_magic) ...`. The declaration's
# pointer is bound as an alias and the effective condition is the `;`-separated one, or the
# pointer's own truthiness when there is none.
IF_DECL_RE = re.compile(
    r"^(?:(?:constexpr|const|static|inline)\s+)*"
    r"(?P<ty>[A-Za-z_][\w:]*(?:\s*<[^;{}()]*>)?(?:\s*,\s*[A-Za-z_]\w*)*"
    r"\s*(?:const)?\s*&{0,2}\s*\*{0,2})\s+(?P<name>\w+)\s*=\s*(?P<rhs>[^;].*)$", re.S)

# A type-less assignment statement (`spell = METAMORPHOSIS_V2;`).
BARE_ASSIGN_RE = re.compile(r"^(?P<name>[A-Za-z_]\w*)\s*=\s*(?P<rhs>.+)$", re.S)

# The family's "default if unset" pick: `if (!m) m = ctx.group.dispel_candidate(...);` (also the
# `m == nullptr` spelling). It is a *value* reassignment (`m = m ? m : Y`), not a guard on the
# continuation, so the walker folds it to `m or Y` and the rotation's target is the selector gate.
IF_NOT_ASSIGN_RE = re.compile(
    r"^if\s*\(\s*(?:!\s*(?P<neg>\w+)|(?P<eq>\w+)\s*==\s*(?:nullptr|0))\s*\)\s*"
    r"(?P<name>\w+)\s*=\s*(?P<rhs>.+?)\s*;?$", re.S)


def if_not_assign(stmt: str):
    """`if (!x) x = Y;` -> `("x", "Y")`, else None (the two names must agree)."""
    m = IF_NOT_ASSIGN_RE.match(stmt.strip())
    if not m:
        return None
    name = m.group("neg") or m.group("eq")
    if m.group("name") != name:
        return None
    return name, m.group("rhs").strip()


def _pick_branches(node):
    """The branches of a `("pick", […])` alias, or `[node]` for anything else."""
    if node[0] == "pick":
        return list(node[1])
    if node[0] == "or":
        return chain_operands("or", node)
    return [node]


def collect_declarators(name: str, rhs: str):
    """`dx = A, dy = B, dz = C` -> `[("dx", A), ("dy", B), ("dz", C)]`, else None.

    The family's distance preambles (`const float dx = v->x - bx, dy = v->y - by;`) declare
    several names in one statement; each RHS binds like a single declaration's.
    """
    segs, depth, buf = [], 0, ""
    for ch in rhs:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            segs.append(buf)
            buf = ""
        else:
            buf += ch
    segs.append(buf)
    out = [(name, segs[0].strip())]
    for seg in segs[1:]:
        m = re.match(r"^\s*([A-Za-z_]\w*)\s*=\s*(.+)$", seg, re.S)
        if m is None:
            return None
        out.append((m.group(1), m.group(2).strip()))
    return out


def split_init(cond: str):
    """`init; cond` -> (init, cond); a bare expression -> (None, cond); depth-aware on the `;`."""
    depth = 0
    for k, ch in enumerate(cond):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == ";" and depth == 0:
            return cond[:k].strip(), cond[k + 1:].strip()
    return None, cond.strip()


def parse_for_loop(s: str):
    """`for (auto const& v : CONTAINER) BODY` / `for (Type v : CONTAINER) BODY` -> (var,
    container, body) by matching parens. The element is `auto const&` throughout the family's
    aggregate loops; `Type v` is the `initializer_list` unroll (`for (uint32 id : ids)`)."""
    if not s.startswith("for"):
        return None
    open_ = s.index("(")
    depth = 0
    for k in range(open_, len(s)):
        if s[k] == "(":
            depth += 1
        elif s[k] == ")":
            depth -= 1
            if depth == 0:
                head, body = s[open_ + 1:k], s[k + 1:].strip()
                if ":" not in head:
                    return None
                decl, container = head.split(":", 1)
                var = re.search(r"(\w+)\s*$", decl.strip())
                if not var:
                    return None
                return var.group(1), container.strip(), body
    return None


COUNT_INIT_RE = re.compile(r"^(?:const\s+)?(?:int|int32|size_t|uint32)\s+(?P<name>\w+)\s*=\s*0$")
COUNT_RET_RE = re.compile(r"^return\s+(?P<var>\w+)\s*(?P<op>>=|>|==)\s*(?P<n>\d+)$")


def split_statements(body: str) -> list[str]:
    """Top-level `;`-separated statements; a `{...}` group is one statement, braces kept."""
    out, buf, depth, paren, i = [], "", 0, 0, 0
    while i < len(body):
        ch = body[i]
        buf += ch
        if ch == "(":
            paren += 1
        elif ch == ")":
            paren -= 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise Refusal("unbalanced braces")
        elif ch == ";" and depth == 0 and paren == 0:
            if buf.strip(" ;"):
                out.append(buf.strip().rstrip(";").strip())
            buf = ""
        # A `{...}` group at statement level (paren == 0) is one statement. A brace-init inside a
        # call - `if (PickKnownAndReady(ctx, { A, B }) == 0) ...` - is *not*: it closes while the
        # call's parentheses are still open, and flushing there split the condition in two.
        if depth == 0 and paren == 0 and ch == "}" and buf.strip():
            out.append(buf.strip())
            buf = ""
        i += 1
    if buf.strip():
        out.append(buf.strip())
    return out


def cond_and_tail(s: str):
    """`if (COND) TAIL` -> (COND, TAIL) at the matching parenthesis."""
    head = s[3:].strip()
    depth = 0
    for k, ch in enumerate(head):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return head[1:k], head[k + 1:].strip()
    raise Refusal(f"unbalanced if-condition in {s[:60]!r}")


def split_block(tail: str):
    """`{...} [else {...}]` -> (block text, rest) for the leading brace group."""
    depth, k = 0, 0
    for k, ch in enumerate(tail):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return tail[1:k], tail[k + 1:].strip()
    raise Refusal(f"unbalanced block in {tail[:60]!r}")


def unbrace(text: str):
    """`{ body } [trailing]` -> body; a non-brace text is returned as-is (its own statements)."""
    text = text.strip()
    if not text.startswith("{"):
        return text
    inner, after = split_block(text)
    if after:
        raise Refusal(f"statements after a block: {after[:50]!r}")
    return inner


class Walker:
    """Statement-level translation: guards AND onto `running`, `return true` ORs into `out`."""

    def __init__(self, consts, aliases, unit, helpers):
        self.consts, self.aliases, self.unit, self.helpers = consts, aliases, unit, helpers

    def parse(self, text):
        p = P(tokenize(text), self.consts, self.aliases, self.unit, self.helpers)
        node = p.expr()
        if p.peek() is not None:
            raise Refusal(f"trailing tokens in {text.strip()[:60]!r}")
        return simplify(node)

    def run_if(self, cond_raw, tail, stmts, i, running, out):
        """One `if (...)` statement -> (running, out, next statement index).

        Handles the C++17 init-statement (a declaration whose name the condition and body then
        read) by binding the declared pointer as an alias for the duration of the branch, and
        recurses into `else` instead of refusing a chain deeper than one - the grammar of the
        source is fully recursive and so is the emitted predicate.
        """
        init, cond = split_init(cond_raw)
        inject = {}
        if init is not None:
            dm = IF_DECL_RE.match(init)
            if not dm:
                raise Refusal(f"if init-statement is not a local binding: {init[:60]!r}")
            inject[dm.group("name")] = self.parse(dm.group("rhs"))
            if not cond:
                cond = dm.group("rhs")
        else:
            dm = IF_DECL_RE.match(cond)
            if dm:
                inject[dm.group("name")] = self.parse(dm.group("rhs"))
                cond = dm.group("rhs")
        missing = object()
        saved = {k: self.aliases.get(k, missing) for k in inject}
        self.aliases.update(inject)
        try:
            return self._run_if(self.parse(cond), tail.strip(), stmts, i, running, out)
        finally:
            for k, v in saved.items():
                if v is missing:
                    self.aliases.pop(k, None)
                else:
                    self.aliases[k] = v

    def _run_if(self, cnode, tail, stmts, i, running, out):
        if tail.startswith("{"):
            block, rest = split_block(tail)
            if not rest and i + 1 < len(stmts) and stmts[i + 1].startswith("else"):
                rest = stmts[i + 1]
                i += 1
            if rest.startswith("else"):
                other = unbrace(rest[len("else"):].strip())
                # The `else` runs first so the `then` branch's alias bindings win (first-match
                # semantics; a counter alias of the `then` block is the one later reads see).
                r2, o2 = self.run(other, ("and", running, ("not", cnode)), out)
                r1, o1 = self.run(block, ("and", running, cnode), o2)
                return ("or", r1, r2), o1, i + 1
            prior = running
            body_running, out = self.run(block, ("and", prior, cnode), out)
            if rest:
                raise Refusal(f"statements after a block: {rest[:50]!r}")
            # A body that does not always `return` leaves a live continuation on the *false*
            # side of the condition too: `if (c) { … }` continues either when `c` is false or
            # when it is true and the body fell through. Without the `not c` arm a nested
            # condition (`if (c) { if (d) return true; }`) made the continuation require `c`,
            # which the early-return style never means.
            return simplify(("or", ("and", prior, ("not", cnode)), body_running)), out, i + 1
        if tail.startswith("else"):
            raise Refusal("else on a brace-less if")
        if i + 1 < len(stmts) and stmts[i + 1].startswith("else"):
            # An `else if (…) …; else if (…) …;` chain is several statements, each after the
            # first starting with `else`; re-join them (dropping the first `else` only) so the
            # recursive run sees the whole chain. The `else` runs first so the `then` branch's
            # alias bindings win (first-match semantics).
            parts, j = [], i + 1
            while j < len(stmts) and stmts[j].startswith("else"):
                parts.append(unbrace(stmts[j][len("else"):].strip()).rstrip(";").strip())
                j += 1
            other = "; ".join(parts)
            r2, o2 = self.run(other, ("and", running, ("not", cnode)), out)
            r1, o1 = self.run(tail.rstrip(";").strip(), ("and", running, cnode), o2, inline=True)
            return ("or", r1, r2), o1, j
        tail = tail.rstrip(";").strip()
        if tail.startswith("return"):
            rest = tail[len("return"):].strip()
            rnode = self.parse(rest) if rest else ("num", 0)
            if rnode == ("num", 0):
                running = ("and", running, ("not", cnode))
            else:
                taken = ("and", running, cnode) if rnode == ("num", 1) \
                    else ("and", running, ("and", cnode, rnode))
                out = ("or", out, taken)
                running = ("and", running, ("not", cnode))
        elif tail == "":
            running = ("and", running, cnode)
        else:
            # A brace-less tail that is itself `if`/`for` statements (ShouldManaTideTotem's
            # `if (…) if (…) return true;`, ShouldInnervate's nested conditions): recurse through
            # the same machinery, exactly as the `{…}` branch already does. As there, the
            # continuation includes the condition-false side (`not c`).
            prior = running
            body_running, out = self.run(tail, ("and", prior, cnode), out)
            return simplify(("or", ("and", prior, ("not", cnode)), body_running)), out, i + 1
        return running, out, i + 1

    def run(self, body, running=None, out=None, inline=False):
        running = ("num", 1) if running is None else running
        out = ("num", 0) if out is None else out
        stmts = split_statements(strip_comments(body))
        if inline:
            stmts = [body.strip()]
        i = 0
        while i < len(stmts):
            s = stmts[i]
            lp = parse_for_loop(s)
            if lp:
                var, container, body_txt = lp
                items = self.aliases.get(container)
                if items is not None and items[0] == "list":
                    acc = aura_set_accumulator(body_txt, var)
                    if acc is not None:
                        # The aura-set accumulator loop (ShouldRollTheBones): the two names it
                        # fills become the declared aura-set aggregate reads, so the predicate's
                        # `active == 0` / `active < 2` / `shortest_ms <= 6000` fold onto
                        # `count(own_auras, …)` / `any(own_auras, … and remaining_ms <= …)`.
                        self.aliases[acc[0]] = ("count", "own_auras", aura_id_disjunction(items[1]))
                        self.aliases[acc[1]] = ("min_remaining", tuple(items[1]))
                        i += 1
                        continue
                    # A `for (id : {A, B, C})` over a *constant* list (the family's
                    # `initializer_list` helpers): unroll at translation time, one iteration per
                    # element, so the picked id is a constant this compiler knows. `return id`
                    # folds each arm into `and(cond, id)`, which is exactly `!= 0` on the OR.
                    inner = strip_comments(body_txt).strip()
                    for item in items[1]:
                        elem = dict(self.aliases)
                        elem[var] = item
                        running, out = Walker(self.consts, elem, self.unit, self.helpers).run(
                            inner, running, out)
                    i += 1
                    continue
                setname = SET_ALIASES.get(container)
                if setname is not None:
                    agg = setname
                elif container.startswith("ctx.bot."):
                    raw = container[len("ctx.bot."):].strip()
                    raw = raw[:-2] if raw.endswith("()") else raw
                    raw = raw[len("raw()."):] if raw.startswith("raw().") else raw
                    agg = RAW_AGGREGATES.get(raw)
                    if agg is None:
                        raise Refusal(f"raw aggregate over ctx.bot.{container[:40]}")
                else:
                    raise Refusal(f"loop over {container[:40]!r}")
                elem = dict(self.aliases)
                elem[var] = ("elem",)
                inner = strip_comments(body_txt).strip()
                aq = translate_loop(inner, self.consts, elem, self.unit, self.helpers)
                if aq is None:
                    raise Refusal(f"raw loop body not a supported shape: {inner[:60]!r}")
                kind, cond = aq[0], aq[1]
                term = ("gate", "any", [("gate", agg), cond])
                if kind == "exists":
                    # `for (…) if (c) return true;` - a disjunct; when no element matches, the
                    # continuation is still reachable.
                    out = ("or", out, ("and", running, term))
                    running = simplify(("and", running, ("not", term)))
                elif kind == "exists_not":
                    # `for (…) if (c) return false;` - a conjunct on the continuation.
                    running = simplify(("and", running, ("not", term)))
                elif kind == "count_ge":
                    term = ("cmp", ">=", ("gate", "count", [("gate", agg), cond]),
                            ("num", aq[2]))
                    out = ("or", out, ("and", running, term))
                    running = simplify(("and", running, ("not", term)))
                else:  # `count`: binds the counter name to the aggregate for later reads.
                    self.aliases[aq[2]] = ("count", agg, cond)
                i += 1
                continue
            pm = POS_DECL_RE.match(s)
            if pm:
                # The family's distance preamble inside a *predicate*
                # (`float bx, by, bz; ctx.bot.position(bx, by, bz);`): the three names become the
                # bot's own position, so the arithmetic folds through the `self_pos_*` gates (§3.8).
                for axis, nm in zip(("x", "y", "z"), pm.groups()):
                    self.aliases[nm] = ("gate", f"self_pos_{axis}")
                i += 1
                continue
            if POS_SET_RE.match(s):
                i += 1
                continue
            if s in ("break", "continue"):
                # An unrolled `for (uint32 a : allowlist)`'s `break`/`continue` (a pure
                # translation-time unroll: every element is visited).
                i += 1
                continue
            cl = CONSTEXPR_LIST_RE.match(s)
            if cl:
                # `constexpr uint32 kRtbBuffs[] = { A, B, … };` - a constant id array, bound as a
                # list so `for (bid : kRtbBuffs)` resolves it (the unroll branch, or the aura-set
                # accumulator above).
                try:
                    vals = [self.parse(x.strip()) for x in split_args(cl.group(2)) if x.strip()]
                except Refusal:
                    raise Refusal(f"non-constant array element in {cl.group(1)}") from None
                if not all(v[0] == "num" for v in vals):
                    raise Refusal(f"non-constant array element in {cl.group(1)}")
                self.aliases[cl.group(1)] = ("list", vals)
                i += 1
                continue
            if s.startswith(("if", "return", "for", "while", "switch")) is False and DECL_RE.match(s):
                dm = DECL_RE.match(s)
                pairs = collect_declarators(dm.group("name"), dm.group("rhs"))
                if pairs is None:
                    raise Refusal(f"unhandled declaration {s[:70]!r}")
                for nm, ex in pairs:
                    self.aliases[nm] = self.parse(ex)
                i += 1
                continue
            if s.startswith(("if", "return", "for", "while", "switch")) is False and BARE_ASSIGN_RE.match(s):
                bm = BARE_ASSIGN_RE.match(s)
                self.aliases[bm.group("name")] = self.parse(bm.group("rhs"))
                i += 1
                continue
            na = if_not_assign(s)
            if na is not None and na[0] in self.aliases:
                # `if (!m) m = Y;` is a value reassignment (`m = m ? m : Y`), not a guard on the
                # continuation: `m` becomes the selector `m or Y` and execution falls through
                # either way. The `m != nullptr` read then renders the whole chain.
                name, rhs = na
                self.aliases[name] = ("pick", _pick_branches(self.aliases[name]) + [self.parse(rhs)])
                i += 1
                continue
            if s.startswith("if"):
                cond, tail = cond_and_tail(s)
                running, out, i = self.run_if(cond, tail, stmts, i, running, out)
                continue
            if s.startswith("return"):
                rest = s[len("return"):].strip().rstrip(";").strip()
                rnode = self.parse(rest) if rest else ("num", 0)
                out = ("or", out, ("and", running, rnode))
                running = ("num", 0)
                i += 1
                continue

            raise Refusal(f"unhandled statement {s[:70]!r}")
        return running, out

    def result(self, body):
        running, out = self.run(body)
        return simplify(("or", out, running))

    # -----------------------------------------------------------------------------------------
    # The *value* view of the same walk: one `(guard, value)` per `return`, kept separate instead
    # of ORed into a boolean. This is what a picked spell id / selected pointer needs - the
    # caller emits one DSL rule per arm, guarded by that arm (and the negations of the earlier
    # ones), which is exactly first-match-wins. `None` (not enumerable) is never guessed.
    # -----------------------------------------------------------------------------------------
    def arms(self, body):
        stmts = split_statements(strip_comments(body))
        out, running, i = [], ("num", 1), 0
        while i < len(stmts):
            s = stmts[i]
            lp = parse_for_loop(s)
            if lp:
                var, container, body_txt = lp
                items = self.aliases.get(container)
                if items is None or items[0] != "list":
                    raise Refusal(f"arms: loop over {container[:40]!r}")
                for item in items[1]:
                    elem = dict(self.aliases)
                    elem[var] = item
                    for g, v in Walker(self.consts, elem, self.unit, self.helpers).arms(body_txt):
                        out.append((simplify(("and", running, g)), v))
                i += 1
                continue
            if s.startswith(("if", "return", "for", "while", "switch")) is False and DECL_RE.match(s):
                dm = DECL_RE.match(s)
                self.aliases[dm.group("name")] = self.parse(dm.group("rhs"))
                i += 1
                continue
            if s.startswith("return"):
                rest = s[len("return"):].strip().rstrip(";").strip()
                out.append((running, self.parse(rest) if rest else ("num", 0)))
                running = ("num", 0)
                i += 1
                continue
            if not s.startswith("if"):
                raise Refusal(f"arms: unhandled statement {s[:60]!r}")
            cond_raw, tail = cond_and_tail(s)
            init, cond = split_init(cond_raw)
            inject = {}
            if init is not None:
                dm = IF_DECL_RE.match(init)
                if not dm:
                    raise Refusal(f"arms: if init-statement is not a local binding: {init[:60]!r}")
                inject[dm.group("name")] = self.parse(dm.group("rhs"))
                cond = cond or dm.group("rhs")
            else:
                dm = IF_DECL_RE.match(cond)
                if dm:
                    inject[dm.group("name")] = self.parse(dm.group("rhs"))
                    cond = dm.group("rhs")
            missing = object()
            saved = {k: self.aliases.get(k, missing) for k in inject}
            self.aliases.update(inject)
            try:
                cnode = self.parse(cond)
                tail = tail.strip()
                if tail.startswith("{"):
                    block, rest = split_block(tail)
                    if not rest and i + 1 < len(stmts) and stmts[i + 1].startswith("else"):
                        rest = stmts[i + 1]
                        i += 1
                    if rest.startswith("else"):
                        other = unbrace(rest[len("else"):].strip())
                        for g, v in Walker(self.consts, dict(self.aliases), self.unit,
                                           self.helpers).arms(block):
                            out.append((simplify(("and", running, ("and", cnode, g))), v))
                        for g, v in Walker(self.consts, dict(self.aliases), self.unit,
                                           self.helpers).arms(other):
                            out.append((simplify(("and", running, ("and", ("not", cnode), g))), v))
                        running = ("num", 0)
                        i += 1
                        continue
                    for g, v in Walker(self.consts, dict(self.aliases), self.unit,
                                       self.helpers).arms(block):
                        out.append((simplify(("and", running, ("and", cnode, g))), v))
                    running = simplify(("and", running, ("not", cnode)))
                    i += 1
                    continue
                if tail.startswith("else"):
                    raise Refusal("arms: else on a brace-less if")
                tail = tail.rstrip(";").strip()
                if not tail.startswith("return"):
                    raise Refusal(f"arms: if-statement body not a return: {tail[:60]!r}")
                rest = tail[len("return"):].strip()
                out.append((simplify(("and", running, cnode)), self.parse(rest) if rest else ("num", 0)))
                running = simplify(("and", running, ("not", cnode)))
                i += 1
            finally:
                for k, v in saved.items():
                    if v is missing:
                        self.aliases.pop(k, None)
                    else:
                        self.aliases[k] = v
        return out


def translate_body(body: str, consts: dict, aliases: dict, unit: str, helpers=None):
    """Guards-AND / early-return-true-ORs translation of one predicate body."""
    return Walker(consts, dict(aliases), unit, helpers if helpers is not None else {}).result(body)


def value_arms(text, consts, aliases, unit, helpers):
    """A *value* helper call written as `text` -> `[(guard, value)]`, or None.

    None means "not a value-helper call, or its returns cannot all be enumerated"; the caller then
    falls back to the single-action translation (or refuses) - never a guess.
    """
    if helpers is None:
        return None
    parts = P.call_parts(text, consts, aliases, unit, helpers)
    if parts is None:
        return None
    getter = getattr(helpers, "arms", None)
    if getter is None:
        return None
    return getter(parts[0], parts[1])


def translate_loop(inner: str, consts, aliases, unit, helpers):
    """The body of an aggregate loop -> one of the shapes the walker folds into the set
    aggregate:

    * `('exists', cond)`    - `for (…) if (cond) return true;` -> `any(set, cond)`
    * `('exists_not', cond)`- `for (…) if (cond) return false;` -> `not any(set, cond)`
    * `('count', cond, n)`  - `for (…) if (cond) ++n;` -> binds `n = count(set, cond)`
    * `('count_ge', cond, k)`- `for (…) if (cond) if (++n >= k) return true;`

    `if (cond) continue;` is a per-element guard (ANDed into every later condition). A scalar
    assigned from an element inside the loop (`cur_pct = (m.hp*100)/m.max_hp`) is a search result
    the boolean walker cannot carry, so it is not bound here; the name keeps its pre-loop value
    (documented in README).
    """
    inner = strip_comments(inner).strip()
    if inner.startswith("{"):
        inner = unbrace(inner)
    stmts = split_statements(inner)
    exists, nots, counter, guard = [], [], None, ("num", 1)
    for s in stmts:
        s = s.strip()
        if s.startswith("if"):
            cond, tail = cond_and_tail(s)
            tail = tail.strip()
            if tail.startswith("{"):
                # `if (C) { BODY }` groups like a brace-less body for the loop's purpose.
                tail = unbrace(tail).strip()
            # `if (A) if (B) …` -> `if ((A) && (B)) …` (ShouldDarkness's nested counter test).
            while tail.startswith("if"):
                cm = re.match(r"if\s*\(\s*\+\+\s*(\w+)\s*(>=|>|<=|<|==|!=)\s*(\d+)\s*\)\s*", tail)
                if cm:
                    # `if (…) if (++wounded >= 3) return true;` - the nested counter test the
                    # tokenizer cannot parse as an expression; folded to `count(set, cond) >= 3`.
                    gnode = simplify(P(tokenize(cond), consts, aliases, unit, helpers).expr())
                    tail = tail[cm.end():].strip().rstrip(";").strip()
                    if tail == "return true":
                        return ("count_ge", simplify(("and", guard, gnode)), int(cm.group(3)))
                    return None
                c2, tail = cond_and_tail(tail)
                tail = tail.strip()
                if tail.startswith("{"):
                    tail = unbrace(tail).strip()
                cond = f"({cond}) && ({c2})"
            cnode = simplify(P(tokenize(cond), consts, aliases, unit, helpers).expr())
            tail = tail.rstrip(";").strip()
            if tail == "continue":
                guard = simplify(("and", guard, ("not", cnode)))
                continue
            m = re.search(r"\+\+\s*(\w+)\s*>=\s*(\d+)", cond)
            if tail == "return true" and m:
                base = re.sub(r"\s*&&\s*\(?\s*$", "", cond[:m.start()])
                gnode = simplify(P(tokenize(base), consts, aliases, unit, helpers).expr()) \
                    if base.strip() else ("num", 1)
                return ("count_ge", simplify(("and", guard, gnode)), int(m.group(2)))
            if tail == "return true":
                exists.append(simplify(("and", guard, cnode)))
                continue
            if tail == "return false":
                nots.append(simplify(("and", guard, cnode)))
                continue
            if tail.startswith("return"):
                rnode = simplify(P(tokenize(tail[len("return"):].strip()), consts, aliases, unit,
                                    helpers).expr())
                exists.append(simplify(("and", guard, cnode, rnode)))
                continue
            cm = re.fullmatch(r"\+\+(\w+)", tail)
            if cm:
                counter = (cm.group(1), simplify(("and", guard, cnode)))
                continue
            return None
        if s in ("break", "continue", "", "}"):
            continue
        if POS_DECL_RE.match(s) or POS_SET_RE.match(s):
            continue
        if not s.startswith(("if", "return", "for", "while", "switch")):
            dm = DECL_RE.match(s)
            if dm:
                pairs = collect_declarators(dm.group("name"), dm.group("rhs"))
                if pairs is None:
                    return None
                for nm, ex in pairs:
                    aliases[nm] = simplify(P(tokenize(ex), consts, aliases, unit, helpers).expr())
                continue
            if BARE_ASSIGN_RE.match(s):
                # `cur_pct = (m.hp * 100) / m.max_hp`: a search result the boolean walker cannot
                # carry; the name keeps its pre-loop value (see the docstring).
                continue
        return None
    if counter is not None and not exists and not nots:
        return ("count", counter[1], counter[0])
    if exists and not nots:
        return ("exists", exists[0] if len(exists) == 1 else
                ("or", exists[0], exists[1]) if len(exists) == 2 else
                ("or", ("or", exists[0], exists[1]), exists[2]))
    if nots and not exists:
        return ("exists_not", nots[0] if len(nots) == 1 else
                ("or", nots[0], nots[1]) if len(nots) == 2 else
                ("or", ("or", nots[0], nots[1]), nots[2]))
    return None


def _common_gate(node):
    """The one gate name shared by every leaf of an `and`/`or` of gates, else None."""
    if node[0] == "gate":
        return node[1]
    if node[0] in ("and", "or"):
        a = _common_gate(node[1])
        b = _common_gate(node[2])
        return a if a is not None and a == b else None
    return None


def chain_operands(kind, node, out=None):
    """The operands of one `and`/`or` chain, left to right (order preserving)."""
    if out is None:
        out = []
    if node[0] == kind:
        chain_operands(kind, node[1], out)
        chain_operands(kind, node[2], out)
    else:
        out.append(node)
    return out


def same_operand(a, b):
    """Two already-simplified operands render the same text (node equality first, then render)."""
    if a == b:
        return True
    try:
        return render(a) == render(b)
    except Exception:
        return False


def negated_atoms(node, out):
    """Every `not` operand inside an or-chain (`not ((not A or …) or …)` -> [A, …])."""
    if node[0] == "not":
        out.append(node[1])
    elif node[0] == "or":
        negated_atoms(node[1], out)
        negated_atoms(node[2], out)
    return out


def implied_by_negation(i, ops):
    """`not (not op or R)` implies `op`: a positive gate conjunct is redundant beside it."""
    op = ops[i]
    if op[0] != "gate":
        return False
    for j, other in enumerate(ops):
        if j == i or other[0] != "not":
            continue
        for a in negated_atoms(other[1], []):
            if same_operand(a, op):
                return True
    return False


def simplify(node):
    k = node[0]
    if k == "pick":
        # A "first non-null" picker (`x = A; if (!x) x = B; …`): in a boolean position it is the
        # disjunction of its branches; a member read takes the last branch (see `field`/`arrow`).
        gates = node[1]
        res = gates[0]
        for g in gates[1:]:
            res = ("or", res, g)
        return simplify(res)
    if k == "cmp":
        a, b = simplify(node[2]), simplify(node[3])
        if a[0] == "min_remaining" and b[0] == "num" and node[1] in ("<=", "<"):
            # `shortest_ms <= 6000` (ShouldRollTheBones): the minimum remaining of a fixed aura-id
            # set is under the bound exactly when *some* present aura of the set is.
            return aura_min_under(a[1], node[1], b[1])
        if b[0] == "min_remaining" and a[0] == "num" and node[1] in (">=", ">"):
            return aura_min_under(b[1], "<=" if node[1] == ">=" else "<", a[1])
        if b == ("null",) and a[0] in ("gate", "and", "or"):
            # `m != nullptr` on a pointer alias folded to `A or B` (the `if (!x) x = Y;` picker)
            # is the selector's truthiness.
            return a if node[1] == "!=" else ("not", a)
        if a == ("null",) and b[0] in ("gate", "and", "or"):
            return b if node[1] == "!=" else ("not", b)
        return ("cmp", node[1], a, b)
    if k in ("and", "or"):
        a, b = simplify(node[1]), simplify(node[2])
        if k == "and":
            if a == ("num", 0) or b == ("num", 0):
                return ("num", 0)
            if a == ("num", 1):
                return b
            if b == ("num", 1):
                return a
            if (a[0] == "not" and same_operand(a[1], b)) or \
                    (b[0] == "not" and same_operand(b[1], a)):
                return ("num", 0)
        else:
            if a == ("num", 1) or b == ("num", 1):
                return ("num", 1)
            if a == ("num", 0):
                return b
            if b == ("num", 0):
                return a
            if (a[0] == "not" and same_operand(a[1], b)) or \
                    (b[0] == "not" and same_operand(b[1], a)):
                return ("num", 1)
        base = (k, a, b)
        # Dedupe the *whole* chain, not only the immediate siblings: the mapper emits the same
        # pointer gate from a predicate and from the action's `if`-binding, and those copies can
        # sit under several `and` levels (`((A and B) and C) and C`). One operand is kept (its
        # first occurrence); the arguments of the survivors are never touched. `not (not op or R)`
        # also implies `op` - that is the redundant trailing guard the committed rotations dropped.
        ops = chain_operands(k, base)
        kept, dropped = [], False
        for i, op in enumerate(ops):
            if any(same_operand(op, p) for p in kept):
                dropped = True
                continue
            if k == "and" and implied_by_negation(i, ops):
                dropped = True
                continue
            kept.append(op)
        if not dropped:
            return base
        res = kept[0]
        for op in kept[1:]:
            res = (k, res, op)
        return res
    if k == "not":
        a = simplify(node[1])
        if a == ("num", 0):
            return ("num", 1)
        if a == ("num", 1):
            return ("num", 0)
        if a[0] == "not":
            return a[1]
        if a[0] == "cmp":
            flip = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">"}
            return ("cmp", flip[a[1]], a[2], a[3])
        return ("not", a)
    return node


_DROPPED = object()


def _conflicts_guard(lit, guard_conjuncts):
    """True when `lit` cannot hold beside every conjunct of the guard."""
    if lit[0] != "not":
        # A positive literal beside the guard's own `not M` (rare, but symmetric).
        return any(g[0] == "not" and same_operand(g[1], lit) for g in guard_conjuncts)
    inner = lit[1]
    if inner[0] == "and":
        # `not (X and Y)` needs X or Y; it is dead beside a guard carrying both.
        parts = chain_operands("and", inner)
        return bool(parts) and all(
            any(same_operand(p, g) for g in guard_conjuncts) for p in parts)
    if inner[0] == "or":
        # `not (X or Y)` = `not X and not Y`; it is dead beside a guard carrying X or Y.
        parts = chain_operands("or", inner)
        return any(any(same_operand(p, g) for g in guard_conjuncts) for p in parts)
    return any(same_operand(inner, g) for g in guard_conjuncts)


def _drop_conflicts(node, guard_conjuncts):
    """`node` with every disjunct that contradicts the guard removed (`_DROPPED` = false)."""
    if node[0] == "or":
        a = _drop_conflicts(node[1], guard_conjuncts)
        b = _drop_conflicts(node[2], guard_conjuncts)
        if a is _DROPPED:
            return b
        if b is _DROPPED:
            return a
        return ("or", a, b)
    if node[0] == "and":
        a = _drop_conflicts(node[1], guard_conjuncts)
        b = _drop_conflicts(node[2], guard_conjuncts)
        if a is _DROPPED or b is _DROPPED:
            return _DROPPED
        return ("and", a, b)
    return _DROPPED if _conflicts_guard(node, guard_conjuncts) else node


def drop_conflicting(expr, guard):
    """`expr` with the disjuncts the appended `guard` makes unsatisfiable removed.

    An action's branch guard is conjoined onto the rule's own predicate. When the predicate
    already branches on the same gate - `A or (not A and B)` beside `… and not A` - one
    disjunct can never hold: the rule is well-formed and the engine loads it, but the ability
    silently never casts in that case (`tools/voidspark-compiler/contradictions.py`). Only the
    conflicting disjuncts are dropped; a predicate the guard does not contradict is returned
    unchanged, so the committed text moves only where the guard actually conflicted.
    """
    if guard in (("num", 1), ("num", 0)):
        return expr
    conjuncts = chain_operands("and", guard) if guard[0] == "and" else [guard]
    out = _drop_conflicts(expr, conjuncts)
    return ("num", 0) if out is _DROPPED else out


def render(node) -> str:
    k = node[0]
    if k == "num":
        return str(node[1])
    if k == "sym":
        return node[1]
    if k == "derived":
        # A declared derived spell name (the engine resolves the family's variant list).
        return node[1]
    if k == "count":
        # `count(<set>, <cond>)`: the declared aggregate (the set is a bare name, not a gate).
        return f"count({node[1]}, {render(node[2])})"
    if k == "gate":
        return node[1] + ("(" + ", ".join(render(a) for a in node[2]) + ")" if len(node) > 2 else "")
    if k == "not":
        return "not " + render_operand(node[1])
    if k == "cmp":
        return f"{render(node[2])} {node[1]} {render(node[3])}"
    if k == "arith":
        return f"({render(node[2])} {node[1]} {render(node[3])})"
    if k == "ternary":
        return f"({render(node[1])} ? {render(node[2])} : {render(node[3])})"
    if k in ("and", "or"):
        return f"{render_operand(node[1])} {k} {render_operand(node[2])}"
    if k == "neg":
        return "-" + render_operand(node[1])
    raise Refusal(f"cannot render {k}")


def render_operand(node) -> str:
    s = render(node)
    return f"({s})" if node[0] in ("and", "or", "ternary") else s


def gate_target(node) -> str:
    """A gate node in *target* position -> the DSL text of the target.

    The axis / `_guid` suffix of a position field comes off (its owner is the target), exactly as
    before. A gate that names an argument-reading unit selection keeps its call (item 344) - the
    engine's `G_*` body is the same one the predicate reached, so the cast lands on the member the
    predicate picked; everything else folds to the engine's own alias (`kick_target` -> `kick`,
    `lowest_hp_on_map` -> `lowest_ally`) or to its name.
    """
    name = re.sub(r"_(x|y|z)$", "", node[1])
    name = name[:-5] if name.endswith("_guid") else name
    args = node[2] if len(node) > 2 else ()
    if name in ARG_TARGET_GATES and args:
        return name + "(" + ", ".join(render(a) for a in args) + ")"
    return TARGET_ALIASES.get(name, name)


def collect_gates(node, out: set):
    k = node[0]
    if k == "gate":
        out.add(node[1])
        for a in node[2:]:
            collect_gates(a, out)
        return
    for child in node[1:]:
        if isinstance(child, tuple):
            collect_gates(child, out)


# --------------------------------------------------------------------------------------------
# Actions.
# --------------------------------------------------------------------------------------------
ACTION_RE = re.compile(r"e\s*\.\s*(cast_at|cast|pet_cast|start_attack)\s*\((.*)\)\s*$", re.S)

# `e.cancel_cast()` - `DoCancelHealForSwap`, the heal-swap cancel. The DSL action verb
# `cancel_cast` is the declared counterpart the engine adds as `ActionKind::CancelCast`; until that
# verb is in `dslcheck.ACTIONS` the rule stays refused with the grammar's `unknown action` reason.
CANCEL_CAST_RE = re.compile(r"^e\s*\.\s*cancel_cast\s*\(\s*\)\s*;?\s*$")

# The family's ground-target idiom: `float bx, by, bz; ctx.bot.position(bx, by, bz);
# e.cast_at(S, bx, by, bz);` casts at the bot's own position, which the DSL spells `cast_at S at
# self` (the engine's `self` target resolves to the bot, and a position-form cast on it places the
# spell where the bot stands).
POS_DECL_RE = re.compile(r"^(?:float|double)\s+(\w+)\s*,\s*(\w+)\s*,\s*(\w+)$")
POS_SET_RE = re.compile(r"^ctx\s*\.\s*bot\s*\.\s*position\s*\(\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*\)$")


CHAIN_TOKENS = {"victim": "victim", "current_target": "current_target", "target": "victim",
               "attackers": "attacker", "nearby_enemies": "nearby_enemy"}


def target_chain(stmts, unit):
    """The family's standard target-resolution preamble -> `start_attack a else b else ...`.

    `T t = ctx.bot.victim(); if (t.IsEmpty()) t = ctx.bot.current_target(); if (t.IsEmpty())
    for (auto const& u : ctx.bot.attackers()) if (u.hp > 0) { t = u.guid; break; } ... if
    (!t.IsEmpty()) e.start_attack(t);`  - recognised as a whole, refused if the shape differs.
    """
    if len(stmts) < 2:
        return None
    m = re.match(r"^[\w:<>\*\s]+?\s(\w+)\s*=\s*(ctx\.bot\.\w+\(\))\s*$", stmts[0])
    if not m:
        return None
    var, first = m.group(1), m.group(2)
    chain, i, last = [first], 1, stmts[-1]
    if not re.fullmatch(r"if\s*\(\s*!\s*%s\.IsEmpty\(\)\s*\)\s*e\s*\.\s*start_attack"
                        r"\s*\(\s*%s\s*\)\s*" % (var, var), last):
        return None
    while i < len(stmts) - 1:
        st = stmts[i]
        scan = re.fullmatch(
            r"if\s*\(\s*%s\.IsEmpty\(\)\s*\)\s*for\s*\(\s*auto\s+const&\s+\w+\s*:\s*"
            r"(ctx\.bot\.\w+\(\))\s*\)\s*if\s*\(.*?\)\s*\{\s*%s\s*=\s*\w+\.guid\s*;"
            r"\s*break\s*;\s*\}" % (var, var), st, re.S)
        if scan:
            chain.append(scan.group(1))
            i += 1
            continue
        if re.fullmatch(r"if\s*\(\s*%s\.IsEmpty\(\)\s*\)" % var, st):
            nxt = stmts[i + 1] if i + 1 < len(stmts) - 1 else None
            if nxt is None:
                return None
            rm = re.fullmatch(r"%s\s*=\s*(ctx\.bot\.\w+\(\))" % var, nxt)
            if rm:
                chain.append(rm.group(1))
                i += 2
                continue
            fm = re.fullmatch(
                r"for\s*\(\s*auto\s+const&\s+\w+\s*:\s*(ctx\.bot\.\w+\(\))\s*\)\s*"
                r"if\s*\(.*?\)\s*\{\s*%s\s*=\s*\w+\.guid\s*;\s*break\s*;\s*\}" % var,
                nxt, re.S)
            if fm:
                chain.append(fm.group(1))
                i += 2
                continue
            return None
        rm2 = re.fullmatch(r"if\s*\(\s*%s\.IsEmpty\(\)\s*\)\s*%s\s*=\s*"
                           r"(ctx\.bot\.\w+\(\))" % (var, var), st)
        if rm2:
            chain.append(rm2.group(1))
            i += 1
            continue
        return None
    toks = []
    for c in chain:
        name = c[len("ctx.bot."):].rsplit("(", 1)[0]
        tok = CHAIN_TOKENS.get(name)
        if tok is None:
            return None
        toks.append(tok)
    return "start_attack " + " else ".join(toks)


def two_arm_action(body, consts, aliases, unit, helpers):
    """`if (auto const* v = P) e.cast_at(S, v->x,v->y,v->z); else e.cast(S, T);` -> one action.

    Both arms cast the same spell on the same target, so the port carries the position form and
    the evaluator falls back to a plain cast when the target has no position (user-decided).
    """
    m = re.match(r"^if\s*\(\s*auto\s+const\s*\*\s*(\w+)\s*=\s*(.+?)\s*\)\s*"
                 r"(e\s*\.\s*\w+\s*\(.*?\))\s*;?\s*else\s*(e\s*\.\s*\w+\s*\(.*\))\s*;?$",
                 body, re.S)
    if not m:
        return None
    aliases = dict(aliases)
    node = P(tokenize(m.group(2)), consts, aliases, unit, helpers).expr()
    if node[0] != "gate":
        return None
    aliases[m.group(1)] = node
    out = []
    for branch in (m.group(3), m.group(4)):
        am = ACTION_RE.match(branch.strip())
        if not am:
            return None
        args = [a.strip() for a in split_args(am.group(2))]
        spell = P(tokenize(args[0]), consts, aliases, unit, helpers).expr()
        if spell[0] != "num":
            return None
        out.append((am.group(1), spell[1]))
    if out[0][1] != out[1][1]:
        return None
    target = ""
    for args_raw in (m.group(3), m.group(4)):
        inner = ACTION_RE.match(args_raw.strip()).group(2)
        parts = [a.strip() for a in split_args(inner)][1:]
        if not parts:
            continue
        key = re.sub(r"\s+", "", parts[0]).replace("->guid", "")
        cands = [key, key.replace("()", ""), key.split(".")[0], key.split("_")[0]]
        for c in cands:
            if c in ACTION_TARGETS:
                target = ACTION_TARGETS[c]
                break
            if c in TARGET_ALIASES:
                target = TARGET_ALIASES[c]
                break
        if target:
            break
        try:
            n = P(tokenize(parts[0]), consts, aliases, unit, helpers).expr()
        except Refusal:
            n = None
        if n is not None and n[0] == "gate":
            # A position argument (`v->x`) resolves to the *field* gate (`victim_info_x`); the DSL
            # target is its owner, so the axis suffix comes off before the lookup. Without this the
            # port emitted `cast_at <id> at victim_info_x`, a target the grammar has no token for.
            target = gate_target(n)
        if target:
            break
    if not target:
        return None
    return f"cast_at {out[0][1]} at {target}"


PET_TWO_EMITTER_REASON = (
    "two pet emitters (Spell Lock + Axe Toss) in one action; the rotation carries one action "
    "per rule and first-match-wins")

# The family's two-emitter pet idiom (`DoPetSpellLock`, `DoPetInterrupt`): one action body emits
# *both* pet interrupts "so whichever pet is out lands the matching one". The DSL rotation is
# first-match-wins with one emitter per rule, so it closes as two mutually exclusive rules guarded
# by the pet's own spellbook: `pet_has_spell(PET_SPELL_LOCK)` picks Spell Lock, its negation picks
# Axe Toss (`dsl_vocab.GATES` declares the gate). Both constants come from the mapper's const table
# (the unit's own `constexpr`), never hard-coded.
PET_INTERRUPTS = ("PET_SPELL_LOCK", "PET_AXE_TOSS")


def pet_two_emitter_arms(stmts, consts, aliases, unit, helpers, guard):
    """The two-emitter pet idiom -> `[(guard, action)]`, or None when the tail is not that shape."""
    if len(stmts) != 2:
        return None
    by_const = {}
    for raw in stmts:
        m = ACTION_RE.match(raw.strip().rstrip(";").strip())
        if not m or m.group(1) != "pet_cast":
            return None
        args = [a.strip() for a in split_args(m.group(2))]
        if len(args) != 2 or args[0] not in consts:
            return None
        by_const[args[0]] = raw.strip().rstrip(";").strip()
    if set(by_const) != set(PET_INTERRUPTS):
        return None
    lock_id = consts[PET_INTERRUPTS[0]]
    gate = ("gate", "pet_has_spell", [("num", lock_id)])
    out = []
    for name, gnode in ((PET_INTERRUPTS[0], gate), (PET_INTERRUPTS[1], ("not", gate))):
        act = translate_action(by_const[name], consts, dict(aliases), unit, helpers)
        out.append((simplify(("and", guard, gnode)), act))
    return out


# The family's member-selecting action loop (`DoBeaconOfFaith`): scan `*members` for the first
# member that does *not* already carry the action's own spell and cast it there. The DSL's
# `first(<set>, <expr>)` target names exactly that pick, and the loop's other filters are the
# rule's own predicate (`ShouldBeaconOfFaith`), which the rotation evaluates before the action.
_FIRST_MEMBER_CAST_RE = re.compile(r"e\s*\.\s*cast\s*\(\s*(\w+)\s*,\s*\w+\s*\.\s*guid\s*\)", re.S)


def first_member_action(body, consts):
    """`DoBeaconOfFaith`'s member loop -> `cast <id> first(party_members, not has_aura(<id>))`."""
    if "ctx.group.members()" not in body:
        return None
    if not re.search(r"for\s*\(\s*auto\s+const&\s+\w+\s*:\s*\*?\w+\s*\)", body):
        return None
    casts = _FIRST_MEMBER_CAST_RE.findall(body)
    if len(casts) != 1:
        return None
    name = casts[0]
    if not re.search(r"has_aura\s*\(\s*" + re.escape(name) + r"\s*,", body):
        return None
    sid = consts.get(name)
    if sid is None:
        if not name.isdigit():
            return None
        sid = int(name)
    return f"cast {sid} first(party_members, not has_aura({sid}))"


def _target_ternary_arms(stmts, consts, aliases, unit, helpers):
    """`ObjectGuid target = G ? A : B; e.cast(S, target);` -> two guarded arms, else None.

    `G ? A : B` is first-match-wins on the rotation, so the true branch is the rule guarded by `G`
    and the false branch the rule guarded by `not G` (§3.11).
    """
    al = dict(aliases)
    for s in stmts[:-1]:
        s = s.strip()
        if s in ("", "break", "continue", "return"):
            continue
        if s.startswith(("if", "for", "while", "switch")):
            return None
        dm = DECL_RE.match(s)
        if not dm:
            return None
        try:
            al[dm.group("name")] = P(tokenize(dm.group("rhs")), consts, al, unit, helpers).expr()
        except Refusal:
            return None
    m = ACTION_RE.match(stmts[-1].strip())
    if not m:
        return None
    verb, raw = m.group(1), m.group(2).strip()
    args = [a.strip() for a in split_args(raw)]
    if len(args) != 2 or args[1] not in al:
        return None
    node = al[args[1]]
    if node[0] != "ternary":
        return None
    out = []
    for guard_node, branch in ((node[1], node[2]), (("not", node[1]), node[3])):
        a2 = dict(al)
        a2[args[1]] = branch
        try:
            act = translate_action(f"e.{verb}({args[0]}, {args[1]})", consts, a2, unit, helpers)
        except Refusal:
            return None
        out.append((simplify(guard_node), act))
    return out


def action_arms(stmts, consts, aliases, unit, helpers, guard=("num", 1), depth=0):
    """An if/else emitter rotation over locals -> `[(guard, action)]`, or None when not that shape.

    Handles the family's guarded emitters (`DoMightyBash`, `DoBonedustBrew`, `DoPurify`,
    `DoCleanseSpirit`): leading `if (COND) return;` guards, `if (auto const* x = PTR)` bindings,
    `{ … return; }` and `if/else` emitter arms. Two emitters in one action are not expressible on
    a first-match-wins rotation and refuse with §3.13's reason.

    An arm carries *its own* condition, never a negation of a sibling's: the rotation is
    first-match-wins (`BotRotationDsl.h`), so the earlier arm decides that case and a negated
    guard only risks contradicting the rule's own predicate (roadmap item 345 - the `… and not
    victim_info` beside a `victim_info` disjunct, the `… and not interruptible_caster` beside
    `interruptible_caster or …`). The one exception is `Walker.arms()`, the *value* view, where a
    picker's branches are genuinely exclusive and the negation is what makes them so.
    """
    if depth > 12:
        return None
    out, i = [], 0
    while i < len(stmts):
        s = stmts[i].strip()
        if s in ("", "break", "continue", "return"):
            i += 1
            continue
        if s.startswith(("for", "while", "switch")):
            return None
        na = if_not_assign(s)
        if na is not None and na[0] in aliases:
            # `if (!m) m = Y;` - a value reassignment, not an action guard: `m` becomes the
            # selector `m or Y` (the target of the emitter below), and the fall-through is
            # unchanged. The picked pointer stays one selector gate, so the action is one arm.
            try:
                aliases[na[0]] = ("pick", _pick_branches(aliases[na[0]]) + [
                    P(tokenize(na[1]), consts, aliases, unit, helpers).expr()])
            except Refusal:
                return None
            i += 1
            continue
        if s.startswith("if"):
            try:
                cond, tail = cond_and_tail(s)
            except Refusal:
                return None
            init, cond = split_init(cond)
            inject = {}
            try:
                if init is not None:
                    im = IF_DECL_RE.match(init)
                    if not im:
                        return None
                    inject[im.group("name")] = P(tokenize(im.group("rhs")), consts, aliases,
                                                 unit, helpers).expr()
                    cond = cond or im.group("rhs")
                else:
                    im = IF_DECL_RE.match(cond)
                    if im:
                        inject[im.group("name")] = P(tokenize(im.group("rhs")), consts, aliases,
                                                     unit, helpers).expr()
                        cond = im.group("rhs")
                cnode = simplify(P(tokenize(cond), consts, aliases, unit, helpers).expr())
            except Refusal:
                return None
            branch_aliases = dict(aliases)
            branch_aliases.update(inject)
            pos_guard = ("and", guard, cnode)
            if tail.startswith("{"):
                block, rest = split_block(tail)
                if not rest and i + 1 < len(stmts) and stmts[i + 1].strip().startswith("else"):
                    rest = stmts[i + 1].strip()
                    i += 1
                if rest.startswith("else"):
                    other = unbrace(rest[len("else"):].strip())
                    j = i + 1
                    while j + 1 < len(stmts) and stmts[j + 1].strip().startswith("else"):
                        j += 1
                        other += "; " + unbrace(stmts[j].strip()[len("else"):].strip())
                    i = j
                    a1 = action_arms(split_statements(block), consts, dict(branch_aliases), unit,
                                     helpers, pos_guard, depth + 1)
                    a2 = action_arms(split_statements(other), consts, dict(branch_aliases), unit,
                                     helpers, ("num", 1), depth + 1)
                    if a1 is None or a2 is None:
                        return None
                    out += a1 + a2
                    guard = ("num", 0)
                else:
                    a1 = action_arms(split_statements(block), consts, dict(branch_aliases), unit,
                                     helpers, pos_guard, depth + 1)
                    if a1 is None:
                        return None
                    out += a1
                    guard = ("num", 1)
                i += 1
                continue
            if tail.strip().startswith("else"):
                return None
            if i + 1 < len(stmts) and stmts[i + 1].strip().startswith("else"):
                parts, j = [], i + 1
                while j < len(stmts) and stmts[j].strip().startswith("else"):
                    parts.append(stmts[j].strip()[len("else"):].strip())
                    j += 1
                other = "; ".join(parts)
                a1 = action_arms(split_statements(tail), consts, dict(branch_aliases), unit,
                                 helpers, pos_guard, depth + 1)
                a2 = action_arms(split_statements(other), consts, dict(branch_aliases), unit,
                                 helpers, ("num", 1), depth + 1)
                if a1 is None or a2 is None:
                    return None
                out += a1 + a2
                guard, i = ("num", 0), j
                continue
            a1 = action_arms(split_statements(tail), consts, dict(branch_aliases), unit,
                             helpers, pos_guard, depth + 1)
            if a1 is None:
                return None
            out += a1
            guard = ("num", 1)
            i += 1
            continue
        dm = DECL_RE.match(s)
        if dm:
            pairs = collect_declarators(dm.group("name"), dm.group("rhs"))
            if pairs is None:
                return None
            try:
                for nm, ex in pairs:
                    aliases[nm] = P(tokenize(ex), consts, aliases, unit, helpers).expr()
            except Refusal:
                return None
            i += 1
            continue
        bm = BARE_ASSIGN_RE.match(s)
        if bm:
            try:
                aliases[bm.group("name")] = P(tokenize(bm.group("rhs")), consts, aliases,
                                              unit, helpers).expr()
            except Refusal:
                return None
            i += 1
            continue
        # The emitter tail: everything from here (a position preamble and the emitter) runs as one
        # action. Two emit statements in one tick are §3.13's inexpressible idiom.
        tail = [t for t in stmts[i:] if t.strip() not in ("return", "continue", "break", "")]
        emitters = [t for t in tail if re.match(r"^e\s*\.", t.strip())]
        if len(emitters) > 1:
            pet = pet_two_emitter_arms(tail, consts, aliases, unit, helpers, guard)
            if pet is None:
                raise Refusal(PET_TWO_EMITTER_REASON)
            out += pet
            return out
        if not emitters:
            return None
        try:
            # `"; ".join` (not `" "`) keeps the statement boundaries: a position preamble
            # (`float bx, by, bz` + `ctx.bot.position(…)`) must reach `translate_action` as two
            # statements, or its POS_DECL/POS_SET pair is never seen.
            act = translate_action("; ".join(tail), consts, dict(aliases), unit, helpers)
        except Refusal:
            return None
        out.append((guard, act))
        return out
    return out


def translate_action(body: str, consts: dict, aliases: dict, unit: str, helpers=None) -> str:
    helpers = helpers if helpers is not None else {}
    stmts = split_statements(strip_comments(body))
    if not stmts:
        # `DoNothing` (the family's idle rule): an explicit `noop` rule terminates the rotation.
        return "noop"
    if len(stmts) == 1 and CANCEL_CAST_RE.match(stmts[0].strip()):
        # `e.cancel_cast()`, the heal-swap cancel: the declared `cancel_cast` action.
        return "cancel_cast"
    aliases = dict(aliases)
    pos_args = []
    chain = target_chain(stmts, unit)
    if chain:
        return chain
    joined = " ".join(stmts)
    arm = two_arm_action(joined, consts, aliases, unit, helpers)
    if arm:
        return arm
    for st in stmts[:-1]:
        dm = DECL_RE.match(st)
        if dm and not st.startswith(("if", "for", "return", "while")):
            aliases[dm.group("name")] = P(tokenize(dm.group("rhs")), consts, aliases, unit,
                                          helpers).expr()
            continue
        pm = POS_DECL_RE.match(st)
        if pm:
            pos_args = list(pm.groups())
            continue
        ps = POS_SET_RE.match(st)
        if ps and list(ps.groups()) == pos_args:
            continue
        raise Refusal(f"action statement is not a local binding: {st[:60]!r}")
    body = stmts[-1].strip()
    m = re.match(r"^if\s*\(\s*auto\s+const\s*\*\s*(\w+)\s*=\s*(.+?)\s*\)\s*(e\s*\..*)$", body, re.S)
    if m:
        node = P(tokenize(m.group(2)), consts, aliases, unit, helpers).expr()
        if node[0] != "gate":
            raise Refusal(f"guarded action over a non-snapshot pointer in {body[:60]!r}")
        aliases = dict(aliases)
        aliases[m.group(1)] = node
        body = m.group(3).strip()
    am = ACTION_RE.match(body.rstrip(";").strip())
    if not am:
        raise Refusal(f"action body not an emitter verb: {body[:70]!r}")
    verb, raw = am.group(1), am.group(2).strip()
    if verb == "start_attack":
        return "start_attack"
    if verb == "cast_at" and len(split_args(raw)) == 1:
        raise Refusal("cast_at with no position")
    args = [a.strip() for a in split_args(raw)]
    if not args:
        raise Refusal("emitter with no spell argument")
    spell = P(tokenize(args[0]), consts, aliases, unit, helpers).expr()
    if spell[0] not in ("num", "derived"):
        raise Refusal(f"spell argument not a constant: {args[0]!r}")
    if verb == "cast_at" and pos_args and args[1:] == pos_args:
        return f"cast_at {spell[1]} at self"
    target = ""
    if len(args) > 1:
        rawkey = re.sub(r"\s+", "", args[1])
        key = rawkey.replace("->guid", "")
        cands = [rawkey, key, key.replace("()", ""), key.replace("()", "").replace(".guid", "")]
        if key.endswith("_count"):
            cands.append(key[:-6])
        for c in cands:
            if c in ACTION_TARGETS:
                target = ACTION_TARGETS[c]
                break
        if not target:
            # A picked unit is emitted as `<local>->guid` (also `<local>` or `<local>()`): the local
            # holds the *selector call* - its arguments included - while the `_guid` field read drops
            # them. Prefer the local's own node, so `cast 8921 enemy_without_my_aura(8921, 40)` keeps
            # the selection its predicate made (item 344); otherwise parse the raw text.
            node = None
            for local in (key, key.replace(".guid", "")):
                candidate = aliases.get(local)
                if candidate is not None and candidate[0] == "gate":
                    node = candidate
                    break
            if node is None:
                try:
                    node = P(tokenize(args[1]), consts, aliases, unit, helpers).expr()
                except Refusal:
                    node = None
            if node and node[0] == "gate":
                # A `cast_at` position argument (`c->x`) resolves to the *field* gate
                # (`kick_target_x`); the DSL target is its owner, so the axis suffix comes off
                # (as `two_arm_action` already does for the two-arm form) before the lookup. A
                # gate whose selection reads its arguments keeps the call (`gate_target`).
                target = gate_target(node)
            elif node is not None and node[0] == "sym":
                target = node[1]
            else:
                if verb == "cast_at" and len(args) >= 4:
                    # A ground cast whose position came from locals/out-params
                    # (`MagicAfflictedAllyCount(ctx, &cx, &cy, &cz)`): the DSL's only representable
                    # position form is the bot's own, so the centroid folds to `at self`.
                    target = "self"
                else:
                    raise Refusal(f"unknown cast target {args[1]!r}")
    if verb == "cast_at":
        # The grammar's `cast_at <id> at <target>`: a resolved position's *owner* is the target.
        if not target:
            raise Refusal(f"cast_at target not resolvable: {args[1:]!r}")
        return f"cast_at {spell[1]} at {target}"
    return f"{verb} {spell[1]}" + (f" {target}" if target else "")


def translate_action_arms(body: str, consts: dict, aliases: dict, unit: str, helpers=None):
    """One source action -> `[(guard_or_None, action_string)]`, in source order.

    A *picked* action - the spell id or the target comes from a value helper (`BestShadowstepSpell`,
    `PickKnownAndReady`, `PickHamstringTarget`, `PickHammerOfJusticeTarget`, ...) - is emitted as
    one DSL rule per return branch of that helper, the branch's own guard conjuncted with the rule's
    predicate and the negations of the earlier branches. That is exactly the source's
    first-match-wins pick. A helper whose returns cannot all be enumerated refuses the action
    (`value_arms` -> None), never guesses. An ordinary action yields one arm with `guard=None`.
    """
    helpers = helpers if helpers is not None else {}
    stmts = split_statements(strip_comments(body))
    if not stmts:
        # `DoNothing`: one idle rule (kept, so the rotation terminates explicitly).
        return [(None, "noop")]
    aliases = dict(aliases)
    # The member-selecting action loop (`DoBeaconOfFaith`): the generic `first(<set>, <expr>)`
    # target (checked first - it is a whole-body shape, not a prefix of the emitter rotation).
    first_member = first_member_action(" ".join(stmts), consts)
    if first_member is not None:
        return [(None, first_member)]
    # `if (knows(A) && ready(A)) e.cast(A); else e.cast(B);` -> the declared derived name.
    dp = derive_action_pair(" ".join(stmts), consts)
    if dp is not None:
        return [(None, f"cast {dp}")]
    # `ObjectGuid target = G ? A : B; e.cast(S, target);` -> two first-match-wins arms.
    tern = _target_ternary_arms(stmts, consts, aliases, unit, helpers)
    if tern is not None:
        return tern
    # The general guarded-emitter rotation (leading guards, `if (auto const* x = PTR)`, if/else
    # arms). Falls through to the picked-value machinery when the shape is a value selection.
    gen = action_arms(stmts, consts, dict(aliases), unit, helpers)
    if gen:
        return gen
    sel = None
    i = 0
    while i < len(stmts) - 1:
        st = stmts[i]
        if st.startswith(("if", "for", "return", "while", "switch")):
            break
        dm = DECL_RE.match(st)
        if not dm:
            break
        arms = value_arms(dm.group("rhs"), consts, aliases, unit, helpers)
        if arms is not None:
            sel = (dm.group("name"), arms)
        else:
            aliases[dm.group("name")] = P(tokenize(dm.group("rhs")), consts, aliases, unit,
                                          helpers).expr()
        i += 1
    tail = " ".join(stmts[i:]).strip()
    # `if (auto const* t = H(...)) e.cast(S, t->guid);` - one arm per H branch, target per arm.
    m = re.match(r"^if\s*\(\s*auto\s+const\s*\*\s*(\w+)\s*=\s*(.+?)\s*\)\s*(e\s*\..*)$", tail, re.S)
    if m:
        arms = value_arms(m.group(2), consts, aliases, unit, helpers)
        if arms is None:
            return [(None, translate_action(body, consts, aliases, unit, helpers))]
        out = []
        for guard, value in arms:
            if guard == ("num", 0):
                continue
            a2 = dict(aliases)
            a2[m.group(1)] = value
            out.append((guard, translate_action(m.group(3).strip(), consts, a2, unit, helpers)))
        if not out:
            raise Refusal(f"picked action has no live branch: {body[:70]!r}")
        return out
    # `id = H(...); if (id) e.cast(id, T);` (also `if (id != 0)`).
    if sel is not None:
        m2 = re.match(r"^if\s*\(\s*(\w+)\s*(?:!=\s*0\s*)?\)\s*(e\s*\..*)$", tail, re.S)
        if not (m2 and m2.group(1) == sel[0]):
            raise Refusal(f"action body not an emitter verb: {tail[:70]!r}")
        out = []
        for guard, value in sel[1]:
            if guard == ("num", 0) or value == ("num", 0):
                continue
            a2 = dict(aliases)
            a2[sel[0]] = value
            out.append((guard, translate_action(m2.group(2).strip(), consts, a2, unit, helpers)))
        if not out:
            raise Refusal(f"picked action has no live branch: {body[:70]!r}")
        return out
    return [(None, translate_action(body, consts, aliases, unit, helpers))]


def split_args(raw: str) -> list[str]:
    out, depth, buf = [], 0, ""
    for ch in raw:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(buf)
            buf = ""
        else:
            buf += ch
    if buf.strip():
        out.append(buf)
    return out
