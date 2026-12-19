#!/usr/bin/env python3
"""Show a rotation DSL rotation as the priority list a player would write (roadmap item 675).

    dslview.py [TARGET ...] [--class NAME] [--rules] [--ids] [--repeats] [--tree DIR | --dir DIR]

A TARGET is a strategy (`native`), a strategy and spec (`native/70`, `native/retribution`), or a
`.dsl` file / directory path; none means every file. The default view is one line per
`(strategy, spec)`, the cast actions in rotation order with spell names from DB2:

    native/70 Paladin Retribution: Rebuke > Divine Protection > Avenging Wrath > Execution Sentence > ...

The rotation is first-match: every evaluation walks it from the top and casts the first rule whose
condition holds, so the order *is* the priority. A spell cast by several rules (different
conditions or targets) is listed once, at its first rule, unless `--repeats`; so is a
spell's same-name variant ids (three Judgments), unless `--ids` tells them apart. `--rules` prints each
rule instead - its number, action, target and condition, with the spell id a gate is called on
(`knows(375576)`) shown by name.

It reads the rotation sources and `dslcheck.py` from the framework tree (`$SRC`, else `<root>/trinitycore`; `--tree DIR`
names a slice's `stacks/active/<name>/tree`). It reads files only (no MySQL, no server): a rule the grammar (`dslcheck.py`) rejects is printed
as `file:line: error` on stderr and the file is skipped (exit 1).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pycommon import add_rotation_dsl, add_sys_path, framework_tree, parser, rotations_dir  # noqa: E402

add_rotation_dsl()
import dslcheck  # noqa: E402  (the executable grammar - the DSL's specification)

add_sys_path("dev-tools/wowdb2")
from wowdb2.db2 import open_table  # noqa: E402

ACTION_RE = re.compile(r"(cast_at|pet_cast|cast)\s+(\w+)(.*)")
# The first argument of a gate call is a spell id in every spell gate (knows/ready/has_aura/
# aura_stacks/...); a bare number elsewhere is a threshold (hp %, ms, level), never renamed.
GATE_ID_RE = re.compile(r"\b([a-z_]+)\((\d{3,})\b")
INCLUDE_RE = re.compile(r"^\s*include\s+(\S+)((?:\s+\S+)*)\s*$")
KIT_ARG_RE = re.compile(r"\$(\d+)")



class Names:
    """Spell / spec / class names from DB2, opened once on first use."""

    def __init__(self):
        self._spell = self._spec = self._class = None

    def spell(self, token: str) -> str:
        if not token.isdigit():
            return token                      # a derived spell (`taunt`): the engine resolves it per bot
        if self._spell is None:
            self._spell = open_table("SpellName")
        row = self._spell.id(int(token))
        return row.get("Name") if row is not None else f"spell {token}"

    def spec(self, spec_id: int) -> tuple[str, int | None]:
        """`(label, class id)`; spec 0 is the strategy's any-spec row."""
        if spec_id == 0:
            return "any spec", None
        if self._spec is None:
            self._spec, self._class = open_table("ChrSpecialization"), open_table("ChrClasses")
        row = self._spec.id(spec_id)
        if row is None:
            return f"spec {spec_id}", None
        cls = self._class.id(row.get("ClassID"))
        return f"{cls.get('Name') if cls is not None else ''} {row.get('Name')}".strip(), row.get("ClassID")


def select_files(root: Path, targets: list[str]) -> list[Path]:
    every = sorted(p for p in root.rglob("*.dsl") if not p.parent.name.startswith("_"))
    if not targets:
        return every
    picked: list[Path] = []
    for target in targets:
        path = Path(target)
        if path.is_file():
            picked.append(path)
        elif path.is_dir():
            picked.extend(sorted(path.rglob("*.dsl")))
        else:
            strategy, _, spec = target.partition("/")
            hits = [p for p in every if p.parent.name == strategy
                    and (not spec or p.stem.split("_", 1)[0] == spec or p.stem.split("_", 1)[-1] == spec)]
            if not hits:
                raise SystemExit(f"dslview: no rotation matches {target!r} under {root}")
            picked.extend(hits)
    return list(dict.fromkeys(picked))


def expand_includes(root: Path, text: str) -> str:
    """Splice each `include` in place, as compile_dsl.py does.

    `include _shared/<name>.dsl` splices the block as written. `include _kits/<kit>.dsl a b ...`
    splices the kit's rules (comments and blank lines dropped) with `$1`..`$n` replaced by the words;
    a wrong word count is refused.
    """
    out = []
    for line in text.splitlines():
        match = INCLUDE_RE.match(line)
        if not match:
            out.append(line)
            continue
        rel, args = match[1], match[2].split()
        lines = (root / rel).read_text().splitlines()
        if rel.split("/")[0] != "_kits":
            out.extend(lines)
            continue
        rules = [r.strip() for r in lines if r.strip() and not r.strip().startswith("#")]
        wanted = max((int(m) for r in rules for m in KIT_ARG_RE.findall(r)), default=0)
        if len(args) != wanted:
            raise SystemExit(f"dslview: {rel} takes {wanted} argument(s), the include gives {len(args)}")
        out.extend(KIT_ARG_RE.sub(lambda m: args[int(m[1]) - 1], r) for r in rules)
    return "\n".join(out) + "\n"


def split_rule(line: str) -> tuple[str, str, str, str]:
    """`when <expr> -> <action>` -> (verb, spell token, target text, condition text)."""
    cond, _, action = line.partition("->")
    cond = cond.strip().removeprefix("when").strip()
    match = ACTION_RE.match(action.strip())
    if not match:
        words = action.split()
        if words[0] == "use_item":                                  # item 666: `use_item <category>`
            return words[0], "", words[1], cond
        return words[0], "", action.strip(), cond                   # start_attack ...
    verb, spell, rest = match.groups()
    return verb, spell, rest.strip().removeprefix("at ").strip(), cond


def label(names: Names, spell: str, ids: bool) -> str:
    name = names.spell(spell)
    return f"{name} ({spell})" if ids and spell.isdigit() else name


def split_pool(target: str) -> tuple[str, bool]:
    """Strip the trailing `pool` tail (item 1294) from a rule's target text."""
    words = target.split()
    if words and words[-1] == "pool":
        return " ".join(words[:-1]), True
    return target, False


def main(argv: list[str] | None = None) -> int:
    ap = parser(__doc__.split("\n\n")[0], epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("targets", nargs="*", metavar="TARGET")
    ap.add_argument("--tree", type=Path, default=framework_tree(), help="the framework tree (default $SRC, else <root>/trinitycore)")
    ap.add_argument("--dir", type=Path, help="the rotations directory (default <tree>/contrib/bots/rotations)")
    ap.add_argument("--class", dest="cls", help="only this class's specs (e.g. paladin)")
    ap.add_argument("--rules", action="store_true", help="one line per rule: action, target, condition")
    ap.add_argument("--ids", action="store_true", help="append the spell id to each name")
    ap.add_argument("--repeats", action="store_true", help="list a spell at every rule that casts it")
    args = ap.parse_args(argv)
    args.dir = args.dir or rotations_dir(args.tree)

    names, failed = Names(), False
    for path in select_files(args.dir, args.targets):
        text = expand_includes(args.dir, path.read_text())
        directives, errors = dslcheck.parse_document(text)
        if errors:
            failed = True
            for lineno, _line, error in errors:
                print(f"{path}:{lineno}: {error}", file=sys.stderr)
            continue
        spec_label, class_id = names.spec(directives["spec"])
        if args.cls and (class_id is None or spec_label.split()[0].lower() != args.cls.lower()):
            continue
        head = f"{directives['strategy']}/{directives['spec']} {spec_label}"
        _directives, rules, _errors = dslcheck.split_document(text)
        parsed = []
        for _lineno, line in rules:
            verb, spell, target, cond = split_rule(line)
            target, pooled = split_pool(target)
            parsed.append((verb, spell, target, cond, pooled))
        if args.rules:
            print(f"== {head}  ({path})")
            for n, (verb, spell, target, cond, pooled) in enumerate(parsed, 1):
                what = f"{verb} {label(names, spell, True)}" if spell else verb
                if verb == "use_item":
                    what, target = f"{verb} {target}", ""
                if pooled:
                    what += " [pool]"
                cond = GATE_ID_RE.sub(lambda m: f"{m[1]}({names.spell(m[2])}", cond)
                print(f"{n:3}. {what}{f' @ {target}' if target else ''}  when {cond}")
            continue
        seen: set[str] = set()
        order = []
        for verb, spell, target, _cond, pooled in parsed:
            shown = label(names, spell, args.ids) if spell else ""
            if shown and pooled:
                shown += " [pool]"
            if verb == "use_item":
                shown = f"Use {target}"
            if shown and (args.repeats or shown not in seen):
                seen.add(shown)
                order.append(shown)
        print(f"{head}: {' > '.join(order)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
