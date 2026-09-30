#!/usr/bin/env python3
"""A reference parser for the rotation DSL (roadmap item 264 / 267).

The mapper emits DSL *text*; until this file existed nothing verified that the text it emits is
covered by the grammar the tool documents and the C++ evaluator will implement. It was not:
`cast_at <id> at victim_info_x` (the position form naming a struct field instead of its owner) was
in the published spec, and the documented grammar had no production for it - a slice implementing
the documented grammar would have failed on the artifact, not on its own code.

So the grammar here is **the specification**, executable: `--dsl` runs it over every rule it
publishes and refuses a spec whose text it cannot parse, and the C++ evaluator implements the same
productions. It is deliberately permissive about *names* (any NAME is a gate; an undeclared one is
reported as engine surface by the mapper) and strict about *shape*.

    rule    := 'when' expr '->' action
    expr    := ternary
    ternary := or ( '?' expr ':' expr )?
    or      := and ( 'or' and )*
    and     := not ( 'and' not )*
    not     := 'not' not | cmp
    cmp     := add ( ('<=' | '>=' | '<' | '>' | '==' | '!=') add )?
    add     := mul ( ('+' | '-') mul )*
    mul     := atom ( ('*' | '/') atom )*
    atom    := '(' expr ')' | gate | number | symbol
    gate    := NAME [ '(' expr {',' expr} ')' ]
    quant   := ('any' | 'count') '(' set ',' expr ')'      # a set name, then an expr over its fields
    symbol  := NAME
    action  := 'cast' id [target] | 'pet_cast' id [target]
             | 'cast_at' id 'at' target
             | 'start_attack' target ('else' target)*
    target  := 'victim' | 'current_target' | 'untaunted' | 'interruptible' | 'kick'
             | 'lowest_ally' | 'lowest_mana_ally' | 'group_tank' | 'attacker'
             | 'nearby_enemy' | 'self' | 'focus' | 'party_member'
             # 'party_member' is native's `bot_rotation_condition.target_type = 3`: the party member
             # that most needs the step's spell - the party's *tank* whenever it is inside the
             # rule's band, else the lowest-health member - skipping anyone not actually hurt, who
             # already carries the rule's target-aura-missing aura, or who is already the target of
             # a heal in flight. Distinct from 'lowest_ally' (no tank preference, no in-flight
             # skip), and its candidate-side gates filter the *candidate list*, not one picked
             # member (see `BotRotationMgr::ResolvePartyHealTarget`).

A committed document — `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl` — is **the source of one
`bot_rotation_strategies` row**: a leading header of directives (the row's own columns) and then the
ladder. `strategy` and `spec` are required; every other directive is a policy column, and its
absence means the column's NULL (inherit `Bot.Assist.*`) or default, never a guess:

    strategy voidspark
    spec 73
    comment Voidspark tank ladder (warrior Protection)
    peel_taunt 0
    out_of_melee_ladder 1
    when knows(355) and ready(355) and untaunted_enemy -> cast 355 untaunted

The SQL is generated from these files (the DSL is the source; the compiler is a build step), so a
tuning edit is a file edit and never a C++ change — a new *gate* is the one thing that is engine
surface. `spec 0` is the strategy's "any" row.

Usage: `parse_document(text)` -> (directives, [(line number, source line, error), ...]) for a
committed file; `parse(text)` -> the same for a bare ladder (an importer's draft, no header).
"""

from __future__ import annotations

import re

TARGETS = frozenset((
    "victim", "current_target", "untaunted", "interruptible", "kick", "lowest_ally",
    "lowest_mana_ally", "group_tank", "attacker", "nearby_enemy", "self", "focus",
    # native's `target_type = 3` (tank-first, else lowest health, skipping a heal in flight) - see
    # the production comment above; `lowest_ally` is a different selection.
    "party_member",
))
ACTIONS = frozenset(("cast", "pet_cast", "cast_at", "start_attack"))
QUANTIFIERS = frozenset(("any", "count"))
KEYWORDS = frozenset(("when", "and", "or", "not", "else", "at")) | QUANTIFIERS | TARGETS

_TOKEN_RE = re.compile(r"""
    \s*(?:
      (?P<arrow>->)
    | (?P<ternary>[?:])
    | (?P<op><=|>=|==|!=|<|>|\+|-|\*|/)
    | (?P<punct>[(),])
    | (?P<num>\d+)
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    )""", re.X)


def tokenize(text):
    out, i = [], 0
    while i < len(text):
        m = _TOKEN_RE.match(text, i)
        if not m:
            raise SyntaxError(f"no token at offset {i}: {text[i:i + 24]!r}")
        i = m.end()
        out.append((m.lastgroup, m.group(m.lastgroup)))
    return out


class _Parser:
    """Recursive descent over the productions above. Raises SyntaxError; never recovers."""

    def __init__(self, tokens):
        self.toks, self.i = tokens, 0

    # -- token helpers ------------------------------------------------------------------------
    def text(self):
        return self.toks[self.i][1] if self.i < len(self.toks) else None

    def kind(self):
        return self.toks[self.i][0] if self.i < len(self.toks) else None

    def take(self, text=None):
        if self.i >= len(self.toks):
            raise SyntaxError("unexpected end of rule")
        tok = self.toks[self.i]
        if text is not None and tok[1] != text:
            raise SyntaxError(f"expected {text!r}, got {tok[1]!r}")
        self.i += 1
        return tok

    def at_end(self):
        return self.i >= len(self.toks)

    # -- grammar ------------------------------------------------------------------------------
    def rule(self):
        self.take("when")
        self.expr()
        self.take("->")
        self.action()
        if not self.at_end():
            raise SyntaxError(f"trailing {self.text()!r} after the action")

    def expr(self):
        self.disjunction()
        if self.text() == "?":
            self.take("?"); self.expr(); self.take(":"); self.expr()

    def disjunction(self):
        self.conjunction()
        while self.text() == "or":
            self.take(); self.conjunction()

    def conjunction(self):
        self.negation()
        while self.text() == "and":
            self.take(); self.negation()

    def negation(self):
        while self.text() == "not":
            self.take()
        self.comparison()

    def comparison(self):
        self.sum()
        while self.text() in ("<=", ">=", "<", ">", "==", "!="):
            self.take(); self.sum()

    def sum(self):
        self.product()
        while self.text() in ("+", "-"):
            self.take(); self.product()

    def product(self):
        self.atom()
        while self.text() in ("*", "/"):
            self.take(); self.atom()

    def atom(self):
        if self.at_end():
            raise SyntaxError("unexpected end of rule in an expression")
        if self.text() == "(":
            self.take("("); self.expr(); self.take(")"); return
        if self.kind() == "num":
            self.take(); return
        if self.kind() != "name":
            raise SyntaxError(f"unexpected {self.text()!r} in an expression")
        name = self.take()[1]
        if name in QUANTIFIERS and self.text() == "(":
            # any(<set>, <expr>) / count(<set>, <expr>): the set is a bare name, the rest an expr.
            self.take("(")
            if self.kind() != "name":
                raise SyntaxError(f"{name}() needs a set name, got {self.text()!r}")
            self.take()
            self.take(",")
            self.expr()
            self.take(")")
            return
        if self.text() == "(":
            self.take("(")
            if self.text() != ")":
                self.expr()
                while self.text() == ",":
                    self.take(); self.expr()
            self.take(")")

    def action(self):
        verb = self.take()[1]
        if verb not in ACTIONS:
            raise SyntaxError(f"unknown action {verb!r} (expected one of {sorted(ACTIONS)})")
        if verb == "start_attack":
            self.target()
            while self.text() == "else":
                self.take(); self.target()
            return
        if self.kind() != "num":
            raise SyntaxError(f"{verb} needs a spell id, got {self.text()!r}")
        self.take()
        if verb == "cast_at":
            self.take("at"); self.target(); return
        if not self.at_end():
            self.target()

    def target(self):
        if self.kind() != "name":
            raise SyntaxError(f"expected a target, got {self.text()!r}")
        name = self.take()[1]
        if name not in TARGETS:
            raise SyntaxError(f"unknown target {name!r} (expected one of {sorted(TARGETS)})")


def parse_rule(text):
    """Parse one rule; raise SyntaxError with a message naming what did not match."""
    _Parser(tokenize(text)).rule()


# ------------------------------------------------------------------------------------------------
# The committed document: `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl` is **the source of a
# `bot_rotation_strategies` row** - the ladder (the rules) plus the row's own columns (the header
# directives), so a tuning edit is a file edit and the SQL is generated from it. An absent policy
# directive means the column's NULL (inherit `Bot.Assist.*`) or its default, never a guess.
# ------------------------------------------------------------------------------------------------
DIRECTIVES = {
    "strategy": "text",             # the row's `name`; must match the directory it lives in
    "spec": "int",                  # the row's `spec_id`; 0 is the strategy's "any" row
    "comment": "text",              # the row's `comment`
    "threat_ceiling": "float",      # `threat_ceiling` (NULL = inherit Bot.Assist.ThreatCeiling)
    "threat_ceiling_aoe": "float",  # `threat_ceiling_aoe` (NULL = inherit)
    "hold_tank_swing": "flag",      # 0/1
    "wait_for_attack_ms": "int",    # NULL = inherit Bot.Assist.WaitForAttack
    "peel_taunt": "flag",           # 0/1
    "out_of_melee_ladder": "flag",  # 0/1
}
REQUIRED_DIRECTIVES = ("strategy", "spec")
POLICY_DIRECTIVES = ("threat_ceiling", "threat_ceiling_aoe", "hold_tank_swing",
                     "wait_for_attack_ms", "peel_taunt", "out_of_melee_ladder")


def split_document(text):
    """A file -> (directives, [(lineno, rule)], [(lineno, line, error)]).

    The directives are the leading block; a directive line after the first rule is an error (a
    header that drifts into the ladder is a tuning mistake, not a feature). Syntax only - the
    required-directive check belongs to `parse_document`, so a bare ladder (the importer's output
    before it is committed) still parses.
    """
    directives, rules, errors = {}, [], []
    header = True
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = line.split(None, 1)[0]
        if name in DIRECTIVES:
            if not header:
                errors.append((lineno, line, f"directive {name!r} after the first rule"))
                continue
            value = line.split(None, 1)[1].strip() if len(line.split(None, 1)) > 1 else ""
            kind = DIRECTIVES[name]
            if name in directives:
                errors.append((lineno, line, f"duplicate directive {name!r}"))
            elif kind == "text" and name == "comment":
                directives[name] = value
            elif kind == "text":
                if not value:
                    errors.append((lineno, line, f"{name} needs a value"))
                else:
                    directives[name] = value
            elif kind == "float":
                try:
                    directives[name] = float(value)
                except ValueError:
                    errors.append((lineno, line, f"{name} must be a number, got {value!r}"))
            elif kind == "flag":
                if value not in ("0", "1"):
                    errors.append((lineno, line, f"{name} must be 0 or 1, got {value!r}"))
                else:
                    directives[name] = int(value)
            else:
                if not re.fullmatch(r"-?\d+", value):
                    errors.append((lineno, line, f"{name} must be an integer, got {value!r}"))
                else:
                    directives[name] = int(value)
            continue
        header = False
        rules.append((lineno, line))
    return directives, rules, errors


def parse(text):
    """Every non-comment, non-directive line of a document -> [(line number, line, error), ...]."""
    _directives, rules, errors = split_document(text)
    bad = list(errors)
    for lineno, line in rules:
        try:
            parse_rule(line)
        except SyntaxError as exc:
            bad.append((lineno, line, str(exc)))
    return sorted(bad)


def parse_document(text):
    """A committed `.dsl` file -> (directives, [(line number, line, error), ...]).

    Checks the header is complete (`strategy`, `spec`) before the rules, and every rule.
    """
    directives, rules, errors = split_document(text)
    for name in REQUIRED_DIRECTIVES:
        if name not in directives:
            errors.append((0, "", f"missing required directive {name!r}"))
    for lineno, line in rules:
        try:
            parse_rule(line)
        except SyntaxError as exc:
            errors.append((lineno, line, str(exc)))
    return directives, sorted(errors)



if __name__ == "__main__":
    import sys

    exit_code = 0
    for path in sys.argv[1:]:
        with open(path) as fh:
            text = fh.read()
        # A committed document carries its row's header directives; a bare ladder (an importer's
        # draft, before it is written into `bot_rotations_dsl/`) does not, and is checked as rules.
        directives, _rules, _header_errors = split_document(text)
        if directives:
            directives, problems = parse_document(text)
        else:
            problems = parse(text)
        for lineno, line, error in problems:
            where = f"{path}:{lineno}" if lineno else path
            print(f"{where}: {error}\n    {line}" if line else f"{where}: {error}")
        print(f"{path}: {len(problems)} conformance error(s)"
              + (f", strategy={directives.get('strategy')} spec={directives.get('spec')}"
                 if directives else ""))
        exit_code |= 1 if problems else 0
    sys.exit(exit_code)
