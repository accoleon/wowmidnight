"""Lua condition -> typed JSON gate expression (docs/librover-travel.md 6.2).

A small recursive-descent parser for the Lua subset LibRover conditions use (`and or not == ~= < <= > >=`,
calls, numbers, strings, parentheses) and a translator that

* maps each call/identifier through `travel_vocab` (evaluated predicate | declared constant | phase),
* FOLDS declared constants away (a gate that folds to false kills the edge, to true makes it ungated),
* collects every undeclared function/identifier/phase instead of guessing (`Undeclared`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import travel_vocab as V


class Undeclared(Exception):
    """A condition used something the vocabulary does not declare. `items` is the list of names."""

    def __init__(self, items):
        super().__init__(", ".join(items))
        self.items = list(items)


class NumPred:
    """A numeric predicate awaiting its comparison (`level`, `class`, `faction`, `chromie_time`)."""

    def __init__(self, p, strmap=None):
        self.p = p
        self.strmap = strmap


TOKEN_RE = re.compile(r"""\s*(?:
    (?P<num>\d+(?:\.\d+)?)
  | (?P<str>'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")
  | (?P<id>[A-Za-z_][A-Za-z_0-9]*(?:[.:][A-Za-z_][A-Za-z_0-9]*)*)
  | (?P<op>==|~=|!=|<=|>=|<|>|\(|\)|,|-)
)""", re.X)

KEYWORDS = {"and", "or", "not"}
PREFIXES = ("ZGV.Parser.ConditionEnv.", "ZGV:", "ZGV.", "LibRover:", "LibRover.", "ConditionEnv.", "C_QuestLog.", "C_UnitAuras.")
GARRISON_RE = re.compile(r"C_Garrison\.GetGarrisonInfo\(.*?\)\s*==\s*\d+")
LOCAL_C_RE = re.compile(r"\blocal\s+(\w+)\s*=\s*ZGV\.Parser\.ConditionEnv\b\s*")
LOCAL_M_RE = re.compile(r"\blocal\s+(\w+)\s*=\s*ZGV\.CurrentMapID\b\s*")


def canonical_name(name):
    """`ZGV.Parser.ConditionEnv.isevent` -> `isevent`, `LibRover.Cantrips:Ready` -> `Cantrips:Ready`."""
    changed = True
    while changed:
        changed = False
        for prefix in PREFIXES:
            if name.startswith(prefix):
                name = name[len(prefix):]
                changed = True
    return name


def tokenize(text):
    pos, out = 0, []
    text = text.strip()
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise Undeclared([f"<unparsable near {text[pos:pos + 24]!r}>"])
        pos = m.end()
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
    return out


def unquote(s):
    return re.sub(r"\\(.)", r"\1", s[1:-1])


class Parser:
    """Tokens -> tuple AST: ('or', [..]) ('and', [..]) ('not', x) ('cmp', op, l, r) ('call', name, args)
    ('id', name) ('num', n) ('str', s)."""

    def __init__(self, tokens):
        self.t = tokens
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def parse(self):
        node = self.or_expr()
        if self.i != len(self.t):
            raise Undeclared([f"<unparsable near {self.peek()[1]!r}>"])
        return node

    def or_expr(self):
        parts = [self.and_expr()]
        while self.peek() == ("id", "or"):
            self.take()
            parts.append(self.and_expr())
        return parts[0] if len(parts) == 1 else ("or", parts)

    def and_expr(self):
        parts = [self.not_expr()]
        while self.peek() == ("id", "and"):
            self.take()
            parts.append(self.not_expr())
        return parts[0] if len(parts) == 1 else ("and", parts)

    def not_expr(self):
        if self.peek() == ("id", "not"):
            self.take()
            return ("not", self.not_expr())
        return self.cmp_expr()

    def cmp_expr(self):
        left = self.atom()
        kind, val = self.peek()
        if kind == "op" and val in ("==", "~=", "!=", "<", "<=", ">", ">="):
            self.take()
            return ("cmp", "!=" if val == "~=" else val, left, self.atom())
        return left

    def atom(self):
        kind, val = self.take()
        if kind == "op" and val == "(":
            node = self.or_expr()
            if self.take() != ("op", ")"):
                raise Undeclared(["<unbalanced parenthesis>"])
            return node
        if kind == "op" and val == "-":
            k2, v2 = self.take()
            if k2 != "num":
                raise Undeclared(["<unparsable unary minus>"])
            return ("num", -float(v2) if "." in v2 else -int(v2))
        if kind == "num":
            return ("num", float(val) if "." in val else int(val))
        if kind == "str":
            return ("str", unquote(val))
        if kind == "id" and val not in KEYWORDS:
            if self.peek() == ("op", "("):
                self.take()
                args = []
                if self.peek() != ("op", ")"):
                    args.append(self.or_expr())
                    while self.peek() == ("op", ","):
                        self.take()
                        args.append(self.or_expr())
                if self.take() != ("op", ")"):
                    raise Undeclared(["<unbalanced call>"])
                return ("call", val, args)
            return ("id", val)
        raise Undeclared([f"<unparsable token {val!r}>"])


def canonical_json(node):
    return json.dumps(node, sort_keys=True, separators=(",", ":"))


# --- folding ---------------------------------------------------------------------------------------------

def mk_not(x):
    if isinstance(x, bool):
        return not x
    if isinstance(x, dict) and set(x) == {"not"}:
        return x["not"]
    return {"not": x}


def _flatten(kind, parts):
    out, seen = [], set()
    for p in parts:
        items = p[kind] if isinstance(p, dict) and set(p) == {kind} else [p]
        for it in items:
            key = canonical_json(it)
            if key not in seen:
                seen.add(key)
                out.append(it)
    return out


def mk_and(parts):
    rest = []
    for p in parts:
        if p is False:
            return False
        if p is not True:
            rest.append(p)
    rest = _flatten("and", rest)
    if not rest:
        return True
    return rest[0] if len(rest) == 1 else {"and": rest}


def mk_or(parts):
    rest = []
    for p in parts:
        if p is True:
            return True
        if p is not False:
            rest.append(p)
    rest = _flatten("or", rest)
    if not rest:
        return False
    return rest[0] if len(rest) == 1 else {"or": rest}


FLIP = {"==": "==", "!=": "!=", "<": ">", "<=": ">=", ">": "<", ">=": "<="}
PYOP = {"==": lambda a, b: a == b, "!=": lambda a, b: a != b, "<": lambda a, b: a < b,
        "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


@dataclass
class Translator:
    """One per compile: holds the DB2-backed map-art phase provider and the constants-used trace."""

    mapart: object = None            # callable(uimap) -> [(PhaseID, UiMapArtID)] ; None = not available
    used: set = field(default_factory=set)      # constants folded while translating the current cond
    undeclared: list = field(default_factory=list)
    depth: int = 0

    # -- entry point --------------------------------------------------------------------------------
    def translate(self, lua):
        """`(gate, used)`: gate is True (ungated), False (dead) or a JSON node dict. Raises Undeclared."""
        self.used = set()
        self.undeclared = []
        text = prep_cond(lua)
        ast = Parser(tokenize(text)).parse()
        gate = self.boolean(self.value(ast))
        if self.undeclared:
            raise Undeclared(self.undeclared)
        return gate, set(self.used)

    # -- AST -> value ---------------------------------------------------------------------------------
    def fail(self, what):
        if what not in self.undeclared:
            self.undeclared.append(what)
        return False

    def boolean(self, v):
        if isinstance(v, (bool, dict)):
            return v
        if isinstance(v, NumPred):
            return self.fail(f"numeric predicate {v.p} used as a boolean")
        if isinstance(v, (int, float)):
            return self.fail("number used as a boolean")
        return self.fail("string used as a boolean")

    def value(self, ast):
        kind = ast[0]
        if kind == "num":
            return ast[1]
        if kind == "str":
            return ast[1]
        if kind == "or":
            return mk_or([self.boolean(self.value(a)) for a in ast[1]])
        if kind == "and":
            return mk_and([self.boolean(self.value(a)) for a in ast[1]])
        if kind == "not":
            return mk_not(self.boolean(self.value(ast[1])))
        if kind == "cmp":
            return self.compare(ast[1], self.value(ast[2]), self.value(ast[3]))
        if kind == "id":
            return self.ident(ast[1])
        if kind == "call":
            return self.call(ast[1], ast[2])
        return self.fail(f"<unhandled {kind}>")

    def const(self, name, value):
        self.used.add(name)
        return value

    def ident(self, raw):
        name = canonical_name(raw)
        if name in V.EVALUATED_IDENTS:
            return NumPred(V.EVALUATED_IDENTS[name])
        if name in V.CONSTANT_IDENTS and name in V.CONSTANTS:
            return self.const(name, V.CONSTANTS[name][0])
        return self.fail(f"identifier {raw}")

    def intargs(self, name, args, want):
        vals = [self.value(a) for a in args]
        if len(vals) != want or not all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
            self.fail(f"{name}() with arguments other than {want} integer(s)")
            return None
        return vals

    def call(self, raw, args):
        name = canonical_name(raw)
        if name == "select":
            return self.select(raw, args)
        if name == "InPhase":
            return self.in_phase(args)
        if name in ("isevent", "FindEvent"):
            vals = [self.value(a) for a in args]
            ev = V.EVENTS.get(vals[0].lower()) if len(vals) == 1 and isinstance(vals[0], str) else None
            if ev is None:
                return self.fail(f"{name}({vals[0] if vals else ''}) - event not in travel_vocab.EVENTS")
            return {"p": "game_event", "a": [ev]}
        if name == "RaceClassMatch":
            vals = [self.value(a) for a in args]
            tok = vals[0].upper() if len(vals) == 1 and isinstance(vals[0], str) else None
            if tok in V.CLASS_IDS:
                return {"cmp": "==", "p": "class", "a": [], "v": V.CLASS_IDS[tok]}
            if tok in V.RACE_IDS:
                return {"cmp": "==", "p": "race", "a": [], "v": V.RACE_IDS[tok]}
            return self.fail(f"RaceClassMatch({tok}) - token not in travel_vocab")
        if name == "hasbuff":
            vals = [self.value(a) for a in args]
            m = re.fullmatch(r"(?:spell:)?(\d+)", str(vals[0])) if len(vals) == 1 else None
            if not m:
                return self.fail("hasbuff() argument")
            return {"p": "has_aura", "a": [int(m.group(1))]}
        if name == "achieved":
            vals = [self.value(a) for a in args]
            if len(vals) == 1 and isinstance(vals[0], int):
                return {"p": "achievement", "a": [vals[0]]}
            if len(vals) == 2 and all(isinstance(v, int) for v in vals):
                return {"p": "achievement_criterion", "a": vals}
            return self.fail("achieved() arguments")
        if name == "C_Garrison.GetGarrisonInfo":
            return self.const(name, V.CONSTANTS[name][0])
        if name in V.EVALUATED:
            pred, strmap = V.EVALUATED[name]
            kind, nargs = V.PREDICATES[pred]
            if kind == "num":
                return NumPred(pred, strmap)
            vals = self.intargs(name, args, nargs)
            return {"p": pred, "a": vals} if vals is not None else False
        if name in V.CONSTANTS:
            for a in args:
                self.value(a)
            return self.const(name, V.CONSTANTS[name][0])
        return self.fail(f"function {raw}")

    def select(self, raw, args):
        inner = args[1] if len(args) == 2 else None
        k = self.value(args[0]) if args else None
        if inner and inner[0] == "call" and canonical_name(inner[1]) == "UnitClass" and k in (2, 3):
            return NumPred("class", V.CLASS_IDS if k == 2 else None)
        return self.fail(f"function {raw}")

    def compare(self, op, left, right):
        if isinstance(left, bool) or isinstance(right, bool) or isinstance(left, dict) or isinstance(right, dict):
            return self.fail("comparison of a boolean predicate")
        if isinstance(right, NumPred) and not isinstance(left, NumPred):
            left, right, op = right, left, FLIP[op]
        if isinstance(left, NumPred):
            if isinstance(right, NumPred):
                return self.fail("comparison of two numeric predicates")
            if isinstance(right, str):
                if left.strmap is None or right not in left.strmap:
                    return self.fail(f"comparison of {left.p} with {right!r}")
                right = left.strmap[right]
            return {"cmp": op, "p": left.p, "a": [], "v": int(right)}
        try:
            return PYOP[op](left, right)
        except TypeError:
            return self.fail("comparison of mixed types")

    def in_phase(self, args):
        vals = [self.value(a) for a in args]
        if len(vals) != 1 or not isinstance(vals[0], str):
            return self.fail("InPhase() argument")
        key = vals[0].lower().replace(" ", "")
        if key in V.CONSTANT_PHASES:
            return self.const("InPhase:" + key, V.CONSTANT_PHASE_VALUE)
        if key in V.QUEST_PHASES:
            if self.depth > 3:
                return self.fail(f"InPhase({vals[0]}) recursion")
            self.depth += 1
            try:
                ast = Parser(tokenize(prep_cond(V.QUEST_PHASES[key]))).parse()
                return self.boolean(self.value(ast))
            finally:
                self.depth -= 1
        if key in V.MAP_ART_PHASES:
            return self.map_art(vals[0], *V.MAP_ART_PHASES[key])
        return self.fail(f"InPhase({vals[0]}) - phase not in travel_vocab")

    def map_art(self, name, uimap, art):
        rows = self.mapart(uimap) if self.mapart else None
        if not rows:
            return self.fail(f"InPhase({name}) - no UiMapXMapArt rows for UiMap {uimap} (DB2 needed)")
        mine = sorted({ph for ph, a in rows if a == art and ph})
        others = sorted({ph for ph, a in rows if a != art and ph})
        if mine:
            return mk_or([{"p": "in_phase", "a": [p]} for p in mine])
        if not any(a == art and not ph for ph, a in rows):
            return self.fail(f"InPhase({name}) - art {art} is not a UiMap {uimap} art")
        return mk_not(mk_or([{"p": "in_phase", "a": [p]} for p in others]))


def prep_cond(lua):
    """Normalise a condition string: the garrison call with its glued-in Lua, `local c = ConditionEnv`, `return`."""
    s = lua.strip()
    s = GARRISON_RE.sub(lambda m: "C_Garrison.GetGarrisonInfo(0) == " + m.group(0).rsplit("==", 1)[1].strip(), s)
    aliases = [m.group(1) for m in LOCAL_C_RE.finditer(s)]
    s = LOCAL_C_RE.sub("", s)
    maps = [m.group(1) for m in LOCAL_M_RE.finditer(s)]
    s = LOCAL_M_RE.sub("", s)
    for a in aliases:
        s = re.sub(rf"\b{a}\.", "", s)
    for m in maps:
        s = re.sub(rf"\b{m}\b", "CurrentMapID", s)
    s = re.sub(r"^\s*return\s+", "", s)
    return s.strip()
