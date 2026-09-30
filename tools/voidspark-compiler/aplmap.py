#!/usr/bin/env python3
"""Voidspark APL C++ -> our rotation DSL: the mapper + refusal report (roadmap item 264, stage 2).

The DSL is the port's carrier (`bot_rotation_strategies.ladder`, one row per (strategy, spec)).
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

# --------------------------------------------------------------------------------------------
# The gate vocabulary the port is *expected* to need. A gate the mapper emits that is not listed
# here is still emitted - it is reported as engine surface to add (roadmap item 264: "add
# whatever the family demands"), so this table is documentation plus the one place the C++
# evaluator is specified from.
# --------------------------------------------------------------------------------------------
GATES: dict[str, tuple[str, int]] = {
    # self / combat
    "in_combat": ("bool", 0),
    "is_alive": ("bool", 0),
    "self_hp_pct": ("int", 0),
    "is_moving": ("bool", 0),
    "has_pet": ("bool", 0),
    "self_dispellable": ("bool", 0),
    "map_id": ("int", 0),
    "aoe_preference": ("int", 0),
    "role": ("int", 0),
    "can_cast_while_moving": ("bool", 0),
    "last_cast_spell_id": ("int", 0),
    "self_guid": ("int", 0),
    "self_pos_x": ("int", 0),
    "self_pos_y": ("int", 0),
    "self_pos_z": ("int", 0),
    "power": ("int", 1),
    "power_pct": ("int", 1),
    "max_power": ("int", 1),
    "knows": ("bool", 1),
    "ready": ("bool", 1),
    "has_aura": ("bool", 1),
    "aura_stacks": ("int", 1),
    "find_aura": ("bool", 1),
    "has_mechanic": ("bool", 1),
    "buffs_on_self": ("int", 0),
    # enemies
    "enemies_within": ("int", 1),
    "attackers": ("int", 0),
    "fightable_attackers": ("int", 0),
    "alive_nearby_enemies": ("int", 0),
    "alive_attackers": ("int", 0),
    "attacker_max_hp": ("int", 0),
    "enemy_without_my_aura": ("bool", 1),
    # target
    "victim": ("ptr", 0),
    "victim_info": ("ptr", 0),
    "victim_hp": ("int", 0),
    "victim_max_hp": ("int", 0),
    "target_dispellable": ("bool", 0),
    "interruptible_caster": ("ptr", 0),
    "kick_target": ("ptr", 0),
    "untaunted_enemy": ("ptr", 0),
    # group
    "group_tank": ("ptr", 0),
    "group_members": ("int", 0),
    "group_lowest_hp_pct": ("int", 0),
    "lowest_hp_on_map": ("ptr", 0),
    "dead_member": ("ptr", 0),
    "dead_member_priority": ("ptr", 0),
    "dispel_candidate": ("ptr", 0),
    "lowest_mana_caster": ("ptr", 0),
    # ---------------------------------------------------------------------------------------
    # The `native` ladder's own surface (roadmap item 266, follow-on 2: `bot_rotation` +
    # `bot_rotation_condition` re-expressed as DSL rows).  One gate per native column - the
    # emitter (`tools/rotation-compiler/emit_native_dsl.py`) refuses rather than emitting a
    # predicate this table does not declare.  The comparing gates are value gates: the
    # emitter always spells the comparison out (`self_hp_pct <= 35`), never a bare boolean.
    # ---------------------------------------------------------------------------------------
    "self_level": ("int", 0),                 # `bot_rotation`.`min_level`
    "self_aura_remaining": ("int", 1),        # `self_aura_remaining_max_ms` (ms on the bot's aura)
    "self_power": ("int", 0),                 # `min_power` / `max_power` (the bot's primary power)
    "target_hp_pct": ("int", 0),              # `target_hp_max` / `target_hp_min` (the step's target)
    "target_aura": ("bool", 1),               # `target_aura` (`target_aura_missing` = `not target_aura(id)`)
    "target_aura_stacks": ("int", 1),         # `target_aura_stacks`
    "target_aura_remaining": ("int", 1),      # `target_aura_remaining_max_ms`
    "target_enemies_within": ("int", 1),      # `min_targets` / `max_targets` / `pile_targets` (hostiles
                                              # within N yards of the step's target)
    "target_distance": ("int", 0),            # `min_range` (yards to the step's target)
    # A step with no `bot_rotation_condition` row takes the engine's own derived default
    # (`BotRotationMgr.cpp`: `DefaultGatesPass` / `DefaultGateResult`).  Each gate below is one
    # of those decisions, and each folds the spell-data half of its clause (is the spell
    # positive? a heal? a periodic-damage spell? does it apply a weapon enchant? a rogue
    # poison?) so that one AND-set of `not <gate>(id)` expresses both the positive and the
    # negative branch the engine takes.
    "own_aura_up": ("bool", 1),               # DefaultGateResult::OwnAuraUp
    "weapon_imbued": ("bool", 1),             # DefaultGateResult::WeaponImbued
    "poison_class_up": ("bool", 1),           # DefaultGateResult::PoisonAlreadyUp
    "heal_not_needed": ("bool", 1),           # DefaultGateResult::HealNotNeeded (>= 90 % hp)
    "dot_still_running": ("bool", 1),         # DefaultGateResult::DotStillRunning
    # pvp
    "in_battleground": ("bool", 0),
    "in_arena": ("bool", 0),
    "under_player_attack": ("bool", 0),
}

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
}

# Pointer fields with a value meaning of their own (everything else renders `<ptr>_<field>`).
PTR_FIELDS = {
    ("victim_info", "hp"): "victim_hp",
    ("victim_info", "max_hp"): "victim_max_hp",
    ("victim", "hp"): "victim_hp",
    ("victim", "max_hp"): "victim_max_hp",
    ("group_tank", "hp_pct"): "group_tank_hp_pct",
    ("lowest_hp_on_map", "hp_pct"): "lowest_hp_on_map_hp_pct",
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
}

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
    "ctx.bot.raw().guid": "self",
}


# Power indexes and other globals the family names but does not declare per translation unit.
GLOBAL_ENUMS = {
    "POWER_MANA": 0, "POWER_RAGE": 1, "POWER_FOCUS": 2, "POWER_ENERGY": 3,
    "POWER_COMBO_POINTS": 4, "POWER_RUNES": 5, "POWER_RUNIC_POWER": 6, "POWER_SOUL_SHARDS": 7,
    "POWER_LUNAR_POWER": 8, "POWER_HOLY_POWER": 9, "POWER_ALTERNATE": 10, "POWER_MAELSTROM": 11,
    "POWER_CHI": 12, "POWER_INSANITY": 13, "POWER_ARCANE_CHARGES": 16, "POWER_FURY": 17,
    "POWER_PAIN": 18, "POWER_ESSENCE": 19,
    "true": 1, "false": 0,
}


class Refusal(Exception):
    """A construct the mapper will not translate. Carries its reason for the report."""


# --------------------------------------------------------------------------------------------
# A very small C++ expression scanner + recursive-descent parser over the grammar above.
# --------------------------------------------------------------------------------------------
TOKEN_RE = re.compile(r"""
      (?P<ws>\s+)
    | (?P<num>[0-9][0-9']*(?:\.[0-9]+)?[fF]?)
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
            return ("ternary", node, yes, no)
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
        if tok is not None and re.fullmatch(r"[0-9][0-9']*(?:\.[0-9]+)?[fF]?", tok):
            return ("num", int(float(self.next().replace("'", "").rstrip("fF"))))
        if tok == "nullptr":
            self.next()
            return ("null",)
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
            return self.field(path, field)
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
            return ("sym", path.split("::")[-1].lower())
        if path in self.consts:
            return ("num", self.consts[path])
        if path in self.aliases:
            return self.aliases[path]
        if path in SNAPSHOT:
            return ("gate", SNAPSHOT[path])
        if "." in path:
            base, _, rest = path.partition(".")
            if base in self.aliases and self.aliases[base][0] == "elem":
                return ("gate", rest.replace(".", "_"))
            if base in self.aliases and self.aliases[base][0] == "gate":
                return self.field(base, rest.split(".")[0])
        if path in GLOBAL_ENUMS:
            return ("num", GLOBAL_ENUMS[path])
        if path in self.helpers:
            return self.helpers[path]
        raise Refusal(f"unknown identifier {path!r}")

    def method(self, node, meth, path):
        if node[0] != "gate":
            raise Refusal(f"{meth}() on a non-gate ({path}())")
        kind = PTR_METHODS.get(meth)
        if kind is None:
            raise Refusal(f"unmapped pointer method {meth}()")
        if kind == "empty":
            return ("not", node)
        return ("gate", f"{node[1]}_{kind}")

    def field(self, base, name):
        """`t->hp`, `tank->online`: `t`/`tank` a local alias for a snapshot pointer."""
        if base in self.aliases and self.aliases[base][0] == "elem":
            return ("gate", name)
        if base in self.aliases and self.aliases[base][0] == "gate":
            gate = self.aliases[base][1]
            if (gate, name) in PTR_FIELDS:
                return ("gate", PTR_FIELDS[(gate, name)])
            return ("gate", f"{gate}_{name}")
        if base in self.aliases:
            raise Refusal(f"field {name!r} on a non-snapshot local {base!r}")
        if base in self.consts:
            return ("num", self.consts[base])
        raise Refusal(f"unknown field base {base!r}->{name}")

    def call(self, path, args):
        if path == "ctx":
            return ("ctxarg",)
        args = [a for a in args if a != ("ctxarg",)]
        if path in self.helpers:
            return self.helpers[path]
        if "::" in path:
            return ("sym", path.split("::")[-1].lower())
        if path == "Rage":
            return ("gate", "power", [("num", 1)])
        if path in SNAPSHOT:
            gate = SNAPSHOT[path]
            return ("gate", gate, args) if args else ("gate", gate)
        if "." in path:
            base, _, rest = path.partition(".")
            if base in self.aliases and self.aliases[base][0] == "elem":
                return ("gate", rest.replace(".", "_"))
            if base in self.aliases and self.aliases[base][0] == "gate":
                return self.field(base, rest.split(".")[0])
        if path in GLOBAL_ENUMS:
            return ("num", GLOBAL_ENUMS[path])
        if path == "ctx.bot.raw":
            return ("raw",)
        if path.endswith("_count"):
            return ("gate", path[:-6])
        if path in ("IsEmpty", "empty"):
            raise Refusal("bare IsEmpty() with no receiver")
        raise Refusal(f"unknown snapshot call {path}()")


# --------------------------------------------------------------------------------------------
# Statements -> expression. Early-return style: guards AND, `if (C) return true` ORs.
# --------------------------------------------------------------------------------------------
DECL_RE = re.compile(
    r"^(?:(?:constexpr|const|static|inline)\s+)*"
    r"(?P<ty>[A-Za-z_][\w:]*(?:\s*<[^;{}()]*>)?(?:\s*,\s*[A-Za-z_]\w*)*"
    r"\s*(?:const)?\s*&{0,2}\s*\*{0,2})\s+(?P<name>\w+)\s*=\s*(?P<rhs>.+)$", re.S)
FOR_HEAD_RE = re.compile(r"^for\s*\(\s*auto\s+const&\s+(?P<var>\w+)\s*:\s*(?P<container>.+?)\s*\)\s*(?P<body>.+)$", re.S)


def parse_for_loop(s: str):
    """`for (auto const& v : CONTAINER) BODY` -> (var, container, body) by matching parens."""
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
                if ":" not in head or "auto" not in head:
                    return None
                var = re.search(r"auto\s+const&\s+(\w+)", head)
                if not var:
                    return None
                container = head.split(":", 1)[1].strip()
                return var.group(1), container, body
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
        if depth == 0 and ch == "}" and buf.strip():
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
                if not container.startswith("ctx.bot."):
                    raise Refusal(f"loop over {container[:40]!r}")
                raw = container[len("ctx.bot."):].strip()
                raw = raw[:-2] if raw.endswith("()") else raw
                raw = raw[len("raw()."):] if raw.startswith("raw().") else raw
                agg = RAW_AGGREGATES.get(raw)
                if agg is None:
                    raise Refusal(f"raw aggregate over ctx.bot.{container[:40]}")
                elem = dict(self.aliases)
                elem[var] = ("elem",)
                inner = strip_comments(body_txt).strip()
                aq = translate_loop(inner, self.consts, elem, self.unit, self.helpers)
                if aq is None:
                    raise Refusal(f"raw loop body not a supported shape: {inner[:60]!r}")
                kind, cond = aq
                if kind == "exists":
                    out = ("or", out, ("and", running, ("gate", "any", [("gate", agg), cond])))
                    running, i = ("num", 0), i + 1
                    continue
                ret = COUNT_RET_RE.match(stmts[i + 1]) if i + 1 < len(stmts) else None
                if not ret:
                    raise Refusal(f"counted raw loop with no count return: {s[:60]!r}")
                out = ("or", out, ("and", running, ("cmp", ret.group("op"),
                           ("gate", "count", [("gate", agg), cond]), ("num", int(ret.group("n"))))))
                running, i = ("num", 0), i + 2
                continue
            if s.startswith(("if", "return", "for", "while", "switch")) is False and DECL_RE.match(s):
                dm = DECL_RE.match(s)
                self.aliases[dm.group("name")] = self.parse(dm.group("rhs"))
                i += 1
                continue
            if s.startswith("if"):
                cond, tail = cond_and_tail(s)
                cnode = self.parse(cond)
                tail = tail.strip()
                if tail.startswith("{"):
                    block, rest = split_block(tail)
                    if not rest and i + 1 < len(stmts) and stmts[i + 1].startswith("else"):
                        rest = stmts[i + 1]
                        i += 1
                    if rest.startswith("else"):
                        other = rest[len("else"):].strip()
                        if other.startswith("{"):
                            other, after = split_block(other)
                            if after:
                                raise Refusal(f"statements after else block: {after[:40]!r}")
                        if other.startswith("else"):
                            raise Refusal(f"else-if chain too deep: {rest[:50]!r}")
                        r1, o1 = self.run(block, ("and", running, cnode), out)
                        r2, o2 = self.run(other, ("and", running, ("not", cnode)), o1)
                        running, out = ("or", r1, r2), o2
                        i += 1
                        continue
                    running, out = self.run(block, ("and", running, cnode), out)
                    if rest:
                        raise Refusal(f"statements after a block: {rest[:50]!r}")
                    i += 1
                    continue
                if tail.startswith("else"):
                    raise Refusal("else on a brace-less if")
                if i + 1 < len(stmts) and stmts[i + 1].startswith("else"):
                    other = stmts[i + 1][len("else"):].strip()
                    if other.startswith("if "):
                        cond2, tail2 = cond_and_tail(other)
                        c2 = self.parse(cond2)
                        r1, o1 = self.run(tail.rstrip(";").strip(), ("and", running, cnode), out,
                                          inline=True)
                        r2, o2 = self.run(tail2.rstrip(";").strip(),
                                          ("and", running, ("not", cnode), c2), o1, inline=True)
                        running, out = ("or", r1, r2), o2
                        i += 2
                        continue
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
                    raise Refusal(f"if-statement body not a return: {tail[:60]!r}")
                i += 1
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


def translate_body(body: str, consts: dict, aliases: dict, unit: str, helpers=None):
    """Guards-AND / early-return-true-ORs translation of one predicate body."""
    return Walker(consts, dict(aliases), unit, helpers if helpers is not None else {}).result(body)


def translate_loop(inner: str, consts, aliases, unit, helpers):
    """The body of an aggregate loop -> ('exists', cond) | ('count', cond) | None."""
    stmts = split_statements(inner)
    acc = None
    for s in stmts:
        s = s.strip()
        if s.startswith("if"):
            cond, tail = cond_and_tail(s)
            p = P(tokenize(cond), consts, aliases, unit, helpers)
            cnode = simplify(p.expr())
            tail = tail.rstrip(";").strip()
            if tail == "return true":
                acc = cnode if acc is None else ("or", acc, cnode)
                continue
            if tail.startswith("return") and tail != "return false":
                rnode = simplify(P(tokenize(tail[len("return"):].strip()), consts, aliases, unit, helpers).expr())
                term = ("and", cnode, rnode)
                acc = term if acc is None else ("or", acc, term)
                continue
            if re.fullmatch(r"\+\+\w+", tail):
                acc = cnode if acc is None else ("or", acc, cnode)
                return ("count", acc)
            return None
        if s in ("break", "continue"):
            continue
        return None
    if acc is None:
        return None
    return ("exists", acc)


def simplify(node):
    k = node[0]
    if k == "cmp":
        a, b = simplify(node[2]), simplify(node[3])
        if b == ("null",) and a[0] == "gate":
            return a if node[1] == "!=" else ("not", a)
        if a == ("null",) and b[0] == "gate":
            return b if node[1] == "!=" else ("not", b)
        return ("cmp", node[1], a, b)
    if k == "and":
        a, b = simplify(node[1]), simplify(node[2])
        if a == ("num", 0) or b == ("num", 0):
            return ("num", 0)
        if a == ("num", 1):
            return b
        if b == ("num", 1):
            return a
        return ("and", a, b)
    if k == "or":
        a, b = simplify(node[1]), simplify(node[2])
        if a == ("num", 1) or b == ("num", 1):
            return ("num", 1)
        if a == ("num", 0):
            return b
        if b == ("num", 0):
            return a
        return ("or", a, b)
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


def render(node) -> str:
    k = node[0]
    if k == "num":
        return str(node[1])
    if k == "sym":
        return node[1]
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
            name = re.sub(r"_(x|y|z)$", "", n[1])
            name = name[:-5] if name.endswith("_guid") else name
            target = TARGET_ALIASES.get(name, name)
        if target:
            break
    if not target:
        return None
    return f"cast_at {out[0][1]} at {target}"


def translate_action(body: str, consts: dict, aliases: dict, unit: str, helpers=None) -> str:
    helpers = helpers if helpers is not None else {}
    stmts = split_statements(strip_comments(body))
    if not stmts:
        raise Refusal("empty action body")
    aliases = dict(aliases)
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
    if spell[0] != "num":
        raise Refusal(f"spell argument not a constant: {args[0]!r}")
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
            try:
                node = P(tokenize(args[1]), consts, aliases, unit, helpers).expr()
            except Refusal:
                node = None
            if node and node[0] == "gate":
                name = node[1][:-5] if node[1].endswith("_guid") else node[1]
                target = TARGET_ALIASES.get(name, name)
            elif node is not None and node[0] == "sym":
                target = node[1]
            else:
                raise Refusal(f"unknown cast target {args[1]!r}")
    return f"{verb} {spell[1]}" + (f" {target}" if target else "")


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
