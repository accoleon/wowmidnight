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

Usage: `parse(text)` -> list of (line number, source line, error) for the rules that do not parse.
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


def parse(text):
    """Every non-comment rule of a DSL document -> [(line number, source line, error), ...]."""
    bad = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            parse_rule(line)
        except SyntaxError as exc:
            bad.append((lineno, line, str(exc)))
    return bad


if __name__ == "__main__":
    import sys

    exit_code = 0
    for path in sys.argv[1:]:
        with open(path) as fh:
            problems = parse(fh.read())
        for lineno, line, error in problems:
            print(f"{path}:{lineno}: {error}\n    {line}")
        print(f"{path}: {len(problems)} conformance error(s)")
        exit_code |= 1 if problems else 0
    sys.exit(exit_code)
