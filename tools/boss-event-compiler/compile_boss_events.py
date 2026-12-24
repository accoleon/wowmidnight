#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9"]
# ///
"""compile_boss_events -- BossAI scripts' (ScriptName, EventMap event id) -> spell table for the bot healer predictor.

    tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --sql OUT.sql [--report OUT.md]
    tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --check OUT.sql

Reads the C++ text of BossAI / WorldBossAI subclasses (their inherited protected `events` EventMap), resolves the
script-local enums, finds each `case EVENT_X:` of the event dispatch switch and the spells cast inside it, and
writes the idempotent characters-DB file for `bot_boss_event_cast`. The hits a cast leads to outside the event's case
are named in event_hits.tsv. See README.md for the forms handled.
"""

import bisect
import os
import re
import sys
from collections import Counter, defaultdict

import click

KINDS = ("victim", "random", "aoe", "self", "spellinfo", "other")
SOURCE_MAX = 160
SCRIPT_NAME_MAX = 64
BOSS_BASES = ("BossAI", "WorldBossAI")
EVENT_HITS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "event_hits.tsv")

REGEN = "tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --sql <this file>"
SCHEMA = (
    "DROP TABLE IF EXISTS `bot_boss_event_cast`;\n"
    "CREATE TABLE `bot_boss_event_cast` (\n"
    "  `script_name` varchar(64) NOT NULL,\n"
    "  `event_id` smallint unsigned NOT NULL,\n"
    "  `spell_id` int unsigned NOT NULL,\n"
    "  `site` tinyint unsigned NOT NULL COMMENT 'cast call number within (script_name, event_id); alternatives of one call share it',\n"
    "  `target_kind` enum('victim','random','aoe','self','spellinfo','other') NOT NULL,\n"
    "  `source` varchar(160) NOT NULL COMMENT 'path:line',\n"
    "  PRIMARY KEY (`script_name`, `event_id`, `spell_id`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n"
)


# ---------------------------------------------------------------- source text

def mask(text: str) -> str:
    """Same-length copy of `text` with comments blanked and string/char literal contents replaced by `_`.

    Offsets in the masked text equal offsets in the original, so line numbers and the original ScriptName string
    stay recoverable, and a brace or paren inside a comment or string never reaches the matchers."""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if text[k] != "\n":
                    out[k] = " "
            i = j
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                if text[k] != "\n":
                    out[k] = "_"
            i = j + 1
        else:
            i += 1
    return "".join(out)


def match_close(m: str, open_pos: int, op: str = "{", cl: str = "}") -> int:
    """Index just past the bracket closing the one at open_pos (len(m) when unbalanced)."""
    depth = 0
    for i in range(open_pos, len(m)):
        ch = m[i]
        if ch == op:
            depth += 1
        elif ch == cl:
            depth -= 1
            if depth == 0:
                return i + 1
    return len(m)


def split_args(s: str) -> list[str]:
    """Split a call's argument text at top-level commas."""
    args, depth, cur = [], 0, []
    for ch in s:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail or args:
        args.append(tail)
    return args


class Source:
    def __init__(self, path: str, rel: str):
        self.path = path
        self.rel = rel
        with open(path, encoding="utf-8", errors="replace") as f:
            self.text = f.read()
        self.m = mask(self.text)
        self.starts = [0] + [i + 1 for i, ch in enumerate(self.text) if ch == "\n"]

    def line(self, pos: int) -> int:
        return bisect.bisect_right(self.starts, pos)


# ---------------------------------------------------------------- constants

ENUM_RE = re.compile(r"\benum\s+(?:class\s+|struct\s+)?(\w+)?\s*(?::\s*[\w:\s]+?)?\s*\{")
CONST_RE = re.compile(
    r"\b(?:static\s+)?(?:constexpr|const)\s+(?:u?int(?:8|16|32|64)(?:_t)?|int|unsigned(?:\s+int)?)\s+(\w+)\s*=\s*([^;]+);")
INCLUDE_RE = re.compile(r'^\s*#\s*include\s+"([^"]+)"', re.M)


class Def:
    __slots__ = ("name", "src", "pos", "expr", "prev", "names", "extra")

    def __init__(self, name, src, pos, expr, prev, names=(), extra=()):
        self.name, self.src, self.pos, self.expr, self.prev = name, src, pos, expr, prev
        self.names = set(names)  # the enum / struct / namespace names a `Q::NAME` qualifier can match
        self.extra = list(extra)  # further ids of a `#define X DUNGEON_MODE(a, b)`


DURATION_CONST_RE = re.compile(
    r"\b(?:static\s+)?(?:constexpr|const)\s+(?:Milliseconds|Seconds|std\s*::\s*chrono\s*::\s*(?:milliseconds|seconds))\s+(\w+)\s*"
    r"(?:=\s*([^;]+)|\{([^}]*)\})\s*;")
DEFINE_RE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(\w+)[ \t]+(.+)$", re.M)
MODE_RE = re.compile(r"\(?\s*\w*(?:MODE|RAND)\w*\s*(?:<[^>]*>)?\s*\((.*)\)\s*\)?\s*$", re.S)
NAMESPACE_RE = re.compile(r"\bnamespace\s+(\w+)\s*\{")


def containers(src: Source) -> list[tuple[str, int, int]]:
    out = [(c.name, c.start, c.end) for c in find_classes(src)]
    out += [(m.group(1), m.end() - 1, match_close(src.m, m.end() - 1)) for m in NAMESPACE_RE.finditer(src.m)]
    return out


def parse_defs(src: Source) -> list[Def]:
    defs = []
    cont = containers(src)

    def encl(pos):
        return {n for n, a, b in cont if a < pos < b}
    for m in ENUM_RE.finditer(src.m):
        close = match_close(src.m, m.end() - 1)
        prev = None
        names = encl(m.start()) | ({m.group(1)} if m.group(1) else set())
        for entry in split_args(src.m[m.end():close - 1]):
            em = re.match(r"(\w+)\s*(?:=\s*(.+))?$", entry, re.S)
            if not em:
                continue
            d = Def(em.group(1), src, m.end(), em.group(2).strip() if em.group(2) else None, prev, names)
            defs.append(d)
            prev = d
    for m in CONST_RE.finditer(src.m):
        defs.append(Def(m.group(1), src, m.start(), m.group(2).strip(), None, encl(m.start())))
    for m in DEFINE_RE.finditer(src.m):
        body = m.group(2).strip()
        mm = MODE_RE.match(body)
        args = split_args(mm.group(1)) if mm else [body]
        if args and args[0]:
            defs.append(Def(m.group(1), src, m.start(), args[0], None, (), args[1:]))
    return defs


class Header:
    """The tree's header index: include path resolution and per-file parse caches."""

    def __init__(self, scripts: str, root: str):
        self.root = root
        self.by_base: dict[str, list[str]] = defaultdict(list)
        for dp, dn, fn in os.walk(scripts):
            dn.sort()
            for f in sorted(fn):
                if f.endswith((".h", ".hpp")):
                    self.by_base[f].append(os.path.join(dp, f))
        self.srcs: dict[str, Source] = {}

    def source(self, path: str) -> Source:
        if path not in self.srcs:
            self.srcs[path] = Source(path, os.path.relpath(path, self.root))
        return self.srcs[path]

    def resolve(self, frm: str, inc: str):
        near = os.path.normpath(os.path.join(os.path.dirname(frm), inc))
        if os.path.isfile(near):
            return near
        cands = self.by_base.get(os.path.basename(inc), [])
        if not cands:
            return None
        fdir = os.path.dirname(frm)
        return max(cands, key=lambda c: len(os.path.commonpath([fdir, os.path.dirname(c)])))

    def closure(self, src: Source) -> list[Source]:
        """src's headers (transitive, local includes only) first, then src itself."""
        seen, order = {src.path}, []

        def walk(s):
            for inc in INCLUDE_RE.findall(s.text):
                p = self.resolve(s.path, inc)
                if p and p not in seen:
                    seen.add(p)
                    h = self.source(p)
                    walk(h)
                    order.append(h)
        walk(src)
        return order + [src]


class Scope:
    """Name -> value over one script file plus its included headers; unresolvable names stay None."""

    def __init__(self, files: list[Source]):
        self.defs: dict[str, list[Def]] = defaultdict(list)
        for f in files:
            for d in parse_defs(f):
                self.defs[d.name].append(d)
        self.cache: dict[int, int | None] = {}
        self.busy: set[int] = set()
        self.durations: dict[str, str] = {}  # `constexpr Milliseconds NAME = 300ms;` -> NAME: "300ms"
        for f in files:
            for m in DURATION_CONST_RE.finditer(f.m):
                self.durations[m.group(1)] = (m.group(2) or m.group(3)).strip()

    def duration_ms(self, text: str, src, pos: int, depth: int = 0) -> float | None:
        """A re-arm delay in milliseconds: `300ms`, `1s`, `Milliseconds(300)`, `Seconds(1)`, a bare integer, a named constant."""
        t = text.strip()
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(ms|s)", t)
        if m:
            return float(m.group(1)) * (1000 if m.group(2) == "s" else 1)
        m = re.fullmatch(r"(?:std\s*::\s*chrono\s*::\s*)?(milliseconds|seconds|Milliseconds|Seconds)\s*[({]\s*(\d+(?:\.\d+)?)\s*[)}]", t)
        if m:
            return float(m.group(2)) * (1000 if m.group(1).lower() == "seconds" else 1)
        if re.fullmatch(r"\d+", t):
            return float(t)
        if re.fullmatch(r"\w+", t) and depth < 3:
            if t in self.durations:
                return self.duration_ms(self.durations[t], src, pos, depth + 1)
            v = self.eval(t, src, pos)
            return None if v is None else float(v)
        return None

    def lookup(self, name: str, src: Source | None, pos: int, qual: str | None = None) -> Def | None:
        ds = self.defs.get(name)
        if not ds:
            return None
        if qual:
            ds = [d for d in ds if qual in d.names] or ds
        if src is not None:
            before = [d for d in ds if d.src is src and d.pos <= pos]
            if before:
                return before[-1]
            other = [d for d in ds if d.src is not src]
            if other:
                return other[-1]
        return ds[-1]

    def value(self, d: Def) -> int | None:
        key = id(d)
        if key in self.cache:
            return self.cache[key]
        if key in self.busy:
            return None
        self.busy.add(key)
        if d.expr is None:
            if d.prev is None:
                v = 0
            else:
                pv = self.value(d.prev)
                v = None if pv is None else pv + 1
        else:
            v = self.eval(d.expr, d.src, d.pos)
        self.busy.discard(key)
        self.cache[key] = v
        return v

    def eval(self, expr: str, src: Source | None, pos: int) -> int | None:
        e = re.sub(r"\b(?:static_cast|reinterpret_cast)\s*<[^>]*>", "", expr)
        e = re.sub(r"\b(?:u?int(?:8|16|32|64)(?:_t)?|unsigned|int|uint)\b", "", e)
        bad = False

        def sub(m):
            nonlocal bad
            tok = re.sub(r"\s+", "", m.group(0))
            if re.fullmatch(r"0[xX][0-9a-fA-F]+[uUlL]*|\d+[uUlL]*", tok):
                return str(int(re.sub(r"[uUlL]+$", "", tok), 0))
            parts = tok.split("::")
            d = self.lookup(parts[-1], src, pos, parts[-2] if len(parts) > 1 else None)
            v = None if d is None else self.value(d)
            if v is None:
                bad = True
                return "0"
            return str(v)
        e = re.sub(r"0[xX][0-9a-fA-F]+[uUlL]*|\w+(?:\s*::\s*\w+)*", sub, e)
        if bad or not re.fullmatch(r"[0-9\s+\-*/|&^<>()~]*", e) or not e.strip():
            return None
        try:
            return int(eval(e.replace("/", "//"), {"__builtins__": {}}, {}))  # noqa: S307 - whitelisted characters
        except (SyntaxError, ZeroDivisionError, ValueError):
            return None


# ---------------------------------------------------------------- classes / registration

CLASS_RE = re.compile(r"\b(struct|class)\s+(\w+)\s*(?:final\s*)?(?::\s*([^{;]*?))?\{")
REGISTER_RE = re.compile(r"\bRegister\w*AI\w*\s*\(\s*(\w+)")
GENERIC_RE = re.compile(r"\bGenericCreatureScript\s*<\s*(\w+)\s*>\s*\(\s*\"([^\"]+)\"")
SCRIPT_CTOR_RE = re.compile(r"\bCreatureScript\s*\(\s*\"")


class Cls:
    def __init__(self, name, start, end, bases):
        self.name, self.start, self.end, self.bases = name, start, end, bases


def find_classes(src: Source) -> list[Cls]:
    out = []
    for m in CLASS_RE.finditer(src.m):
        bases = []
        for b in (m.group(3) or "").split(","):
            b = re.sub(r"\b(?:public|private|protected|virtual)\b", "", b)
            b = re.sub(r"<.*", "", b).strip().split("::")[-1]
            if b:
                bases.append(b)
        out.append(Cls(m.group(2), m.end() - 1, match_close(src.m, m.end() - 1), bases))
    return out


def boss_classes(classes: list[Cls]) -> list[Cls]:
    boss = {b for b in BOSS_BASES}
    names = {c.name: c for c in classes}
    changed = True
    while changed:  # a base declared earlier in the same file, any depth
        changed = False
        for c in classes:
            if c.name not in boss and any(b in boss for b in c.bases):
                boss.add(c.name)
                changed = True
    return [c for c in classes if c.name in boss and c.name not in BOSS_BASES and c.name in names]


def script_name(src: Source, cls: Cls, classes: list[Cls], registered: set[str], generic: dict[str, str]) -> str | None:
    outers = [o for o in classes if o is not cls and o.start < cls.start and cls.end <= o.end]
    for o in sorted(outers, key=lambda o: o.end - o.start):
        m = SCRIPT_CTOR_RE.search(src.m, o.start, o.end)  # masked: a commented-out ctor never matches
        if m:
            return src.text[m.end():src.text.index('"', m.end())]
    if cls.name in generic:
        return generic[cls.name]
    if cls.name in registered:
        return cls.name
    return None


# ---------------------------------------------------------------- event dispatch

SITE_RES = (
    re.compile(r"(?:\b(\w+)\s*::\s*)?\bExecuteEvent\s*\(\s*uint32\s+(\w+)\s*\)\s*(?:override\s*)?\{"),
    re.compile(r"\b(?:while|if)\s*\(\s*(?:uint32\s+)?(\w+)\s*=\s*events\s*\.\s*ExecuteEvent\s*\(\s*\)\s*\)\s*\{"),
    re.compile(r"\bswitch\s*\(\s*events\s*\.\s*ExecuteEvent\s*\(\s*\)\s*\)\s*\{"),
)
LABEL_RE = re.compile(r"\bcase\s+([\w:]+?)\s*(?<!:):(?!:)|\bdefault\s*:")
# Wrapper methods that take the spell as their first argument: name -> index of the target argument (None: cast at a
# position, which is an area cast). `Cast(spellId, target, ...)` and `CastAt(spellId, position, ...)` are the
# Venomous Abyss boss AI's own helpers around `me->CastSpell`.
WRAPPER_CASTS = {"Cast": 1, "CastAt": None}
CAST_RE = re.compile(r"(?<![\w>.])(?:me\s*->\s*)?\b(DoCastVictim|DoCastAOE|DoCastSelf|DoCast|CastSpell|"
                     + "|".join(WRAPPER_CASTS) + r")\s*\(")
TARGET_VAR_RE = re.compile(
    r"\b(?:Unit|Player|Creature|auto)\s*\*?\s+(\w+)\s*=\s*(?:([^;]*?SelectTarget\s*\(\s*SelectTargetMethod\s*::\s*(\w+)(?:\s*,\s*([^,)]+))?)|"
    r"(me\s*->\s*GetVictim\s*\(\s*\)))")
NOT_SPELL = {"true", "false", "nullptr", "uint32", "int32", "uint8", "static_cast", "TRIGGERED_FULL_MASK",
             "TRIGGERED_NONE", "RAND", "urand"}


def method_kind(method: str, offset: str | None = None) -> str:
    """MaxThreat with offset 0 is the tank; a nonzero offset skips the top of the threat list (not the victim)."""
    return "victim" if method == "MaxThreat" and (offset is None or offset.strip() in ("0", "0u")) else "random"


def target_kind(arg: str, tvars: dict[str, str]) -> str:
    a = arg.strip()
    if a == "me" or re.fullmatch(r"me\s*->\s*ToUnit\s*\(\s*\)", a):
        return "self"
    if re.fullmatch(r"me\s*->\s*GetVictim\s*\(\s*\)", a):
        return "victim"
    if a in ("nullptr", "NULL"):
        return "aoe"
    sm = re.search(r"SelectTarget\s*\(\s*SelectTargetMethod\s*::\s*(\w+)(?:\s*,\s*([^,)]+))?", a)
    if sm:
        return method_kind(sm.group(1), sm.group(2))
    if re.fullmatch(r"\w+", a) and a in tvars:
        return tvars[a]
    return "other"


def spell_exprs(arg: str) -> list[str]:
    """The spell expressions inside one spell argument: the two branches of a ternary, else the argument."""
    a = arg.strip()
    depth = 0
    q = None
    for i, ch in enumerate(a):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "?" and depth == 0 and q is None:
            q = i
    if q is None:
        return [a]
    rest = a[q + 1:]
    depth = 0
    for i, ch in enumerate(rest):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == ":" and depth == 0 and rest[i - 1:i + 1] != "::" and rest[i:i + 2] != "::":
            return spell_exprs(rest[:i]) + spell_exprs(rest[i + 1:])
    return [rest]


KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "sizeof", "decltype", "static_assert", "else", "do"}
CAST_NAMES = {"DoCastVictim", "DoCastAOE", "DoCastSelf", "DoCast", "CastSpell", *WRAPPER_CASTS}
SPEC_RE = re.compile(r"^(?:(?:public|private|protected)\s*:\s*)+")
DECL_RE = re.compile(
    r"^(?:(?:static|mutable|const|constexpr|inline)\s+)*(?!(?:return|using|typedef|friend|enum|struct|class|union)\b)"
    r"[\w:]+(?:\s*<[^;=]*>)?(?:\s*::\s*\w+)*[\s*&]+(\w+)\s*(?:=\s*(.+)|\{(.*)\})?$", re.S)
QUALIFIERS_RE = re.compile(r"(?:\s|const\b|override\b|final\b|noexcept\b|&)*\{")
REARM_RE = re.compile(r"\bevents\s*\.\s*(Repeat|ScheduleEvent|RescheduleEvent)\s*\(")
POLL_MAX_MS = 1000
MAX_HELPER_DEPTH = 2


LAMBDA_RE = re.compile(r"\[[^\[\]]*\]\s*(?:\([^()]*\))?\s*(?:mutable\s*)?(?:->\s*[\w:<>\s*&]+?)?\s*\{")


def blank_lambdas(text: str) -> str:
    """Same-length copy with each lambda body blanked: a cast scheduled inside a helper's lambda runs later, not with the event."""
    out = list(text)
    pos = 0
    while True:
        lm = LAMBDA_RE.search(text, pos)
        if not lm:
            return "".join(out)
        end = match_close(text, lm.end() - 1)
        for k in range(lm.end(), end - 1):
            if text[k] != "\n":
                out[k] = " "
        pos = end


class Ctx:
    """One boss class: its member functions (in-class and `Class::Name` out of class) and data members."""

    def __init__(self):
        self.methods: dict[str, list[tuple[int, int]]] = defaultdict(list)  # name -> [(body lo, body hi)] in src.m
        self.members: dict[str, list[tuple[str, int]]] = {}  # name -> [(value expr, pos)]
        self.call_re = None


def func_body(m: str, name_end: int):
    """(body lo, body hi) when the `(` at/after name_end opens a parameter list followed by a function body."""
    op = m.find("(", name_end)
    if op < 0:
        return None
    cp = match_close(m, op, "(", ")")
    q = QUALIFIERS_RE.match(m, cp)
    if not q:
        return None
    names = []
    for prm in split_args(m[op + 1:cp - 1]):
        pm = re.search(r"(\w+)\s*(?:=[^,]*)?$", prm)
        names.append(pm.group(1) if pm else "")
    return q.end(), match_close(m, q.end() - 1) - 1, names


def case_groups(text: str) -> list[tuple[list[str | None], int, int]]:
    """The top-level label groups of switch-body text: (labels, body start, body end); `case A: case B:` share one."""
    labels = []  # (start, end, label or None)
    depth, last = 0, 0
    for lm in LABEL_RE.finditer(text):
        depth += text.count("{", last, lm.start()) - text.count("}", last, lm.start())
        last = lm.start()
        if depth == 0:
            labels.append((lm.start(), lm.end(), lm.group(1)))
    groups: list[tuple[list[str | None], int, int]] = []
    prev_end = -1
    for i, (s, e, lab) in enumerate(labels):
        nxt = labels[i + 1][0] if i + 1 < len(labels) else len(text)
        if groups and not text[prev_end:s].strip():
            groups[-1][0].append(lab)
            groups[-1] = (groups[-1][0], groups[-1][1], nxt)
        else:
            groups.append(([lab], e, nxt))
        prev_end = e
    return groups


def member_decls(m: str, lo: int, hi: int) -> list[tuple[str, str | None, int]]:
    """Data member declarations at class level in m[lo:hi]: (name, brace initializer or None, offset)."""
    out, acc, i, start = [], [], lo, lo
    while i < hi:
        ch = m[i]
        if ch == "{":
            j = match_close(m, i)
            before = "".join(acc).strip()
            if (not before or before.endswith(")") or re.search(r"\b(?:const|override|final|noexcept)$", before)
                    or re.search(r"\b(?:struct|class|enum|union|namespace)\b", before)):
                acc, start, i = [], j, j
                continue
            acc.append("{" + m[i + 1:j - 1] + "}")
            i = j
            continue
        if ch == ";":
            stmt = SPEC_RE.sub("", "".join(acc).strip())
            head = re.split(r"[={]", stmt, maxsplit=1)[0]
            dm = DECL_RE.match(stmt) if stmt and "(" not in head else None
            if dm:
                out.append((dm.group(1), dm.group(3), start))
            acc, start = [], i + 1
        else:
            acc.append(ch)
        i += 1
    return out


def read_event_hits(path: str) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """event_hits.tsv: (ScriptName, event name) -> [(spell name, target kind)]."""
    out: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip() or line.startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) != 4 or cols[3] not in KINDS:
                raise click.ClickException(f"{path}:{n}: want script, event, spell, kind ({', '.join(KINDS)})")
            out[cols[0], cols[1]].append((cols[2], cols[3]))
    return out


class Extractor:
    def __init__(self, scripts: str, root: str, hits: dict[tuple[str, str], list[tuple[str, str]]] | None = None):
        self.hits = hits or {}
        self.hits_used: set[tuple[str, str]] = set()
        self.hdr = Header(scripts, root)
        self.rows: dict[tuple[str, int, int], tuple[str, str, int]] = {}  # key -> (kind, path:line, site)
        self.polling: dict[tuple[str, int, int], str] = {}  # dropped polling-tick rows: key -> path:line
        self.unresolved: list[tuple[str, str]] = []  # (path:line, what)
        self.boss_total = 0
        self.script_rows: Counter = Counter()
        self.scripts_seen: set[str] = set()
        self.unregistered: list[str] = []

    def src_ref(self, src: Source, pos: int) -> str:
        return f"{src.rel}:{src.line(pos)}"

    def run(self, files: list[str]):
        for path in files:
            src = self.hdr.source(path)
            if not re.search(r"\b(?:BossAI|WorldBossAI)\b", src.m):
                continue
            self.file(src)

    def class_ctx(self, src: Source, cls: Cls) -> Ctx:
        m = src.m
        ctx = Ctx()
        lo, hi = cls.start + 1, cls.end - 1
        # member functions defined in the class body (member level: brace depth 0)
        depth, last = 0, lo
        for fm in re.finditer(r"(?<![\w:.>~])(\w+)\s*\(", m[lo:hi]):
            pos = lo + fm.start()
            depth += m.count("{", last, pos) - m.count("}", last, pos)
            last = pos
            name = fm.group(1)
            if depth != 0 or name in KEYWORDS or name == cls.name:
                continue
            fb = func_body(m, lo + fm.end() - 1)
            if fb:
                ctx.methods[name].append(fb)
        ranges = [(lo, hi)]
        # `Class::Name(...) { ... }` defined out of class in this file
        for fm in re.finditer(rf"(?<![\w:.>])\b{re.escape(cls.name)}\s*::\s*(\w+)\s*\(", m):
            if lo <= fm.start() < hi or fm.group(1) == cls.name:
                continue
            fb = func_body(m, fm.end() - 1)
            if fb:
                ctx.methods[fm.group(1)].append(fb)
                ranges.append(fb[:2])
        # data members: declared at class level; values = default initializer + every `name = expr;` assignment
        decl: dict[str, list[tuple[str, int]]] = {}
        for name, init, off in member_decls(m, lo, hi):
            decl.setdefault(name, [])
            if init is not None and init.strip():
                decl[name].append((init.strip(), off))
        for name, vals in decl.items():
            seen = {p for _, p in vals}
            rx = re.compile(rf"(?<![\w.>])(?:this\s*->\s*)?\b{re.escape(name)}\s*=(?!=)\s*([^;]+);")
            for a, b in ranges:
                for am in rx.finditer(m, a, b):
                    p = am.start(1)
                    if p not in seen:
                        seen.add(p)
                        vals.append((am.group(1).strip(), p))
            ctx.members[name] = vals
        if ctx.methods:
            ctx.call_re = re.compile(r"(?<![\w.>:])(?:this\s*->\s*)?\b(" + "|".join(map(re.escape, sorted(ctx.methods))) + r")\s*\(")
        return ctx

    def file(self, src: Source):
        classes = find_classes(src)
        bosses = boss_classes(classes)
        if not bosses:
            return
        scope = Scope(self.hdr.closure(src))
        registered = set(REGISTER_RE.findall(src.m))
        generic = {m.group(1): m.group(2) for m in GENERIC_RE.finditer(src.text)}
        names = {}
        for c in bosses:
            sn = script_name(src, c, classes, registered, generic)
            if sn is None:
                self.unregistered.append(f"{src.rel}: {c.name}")
                continue
            names[c.name] = sn
            self.boss_total += 1
            self.scripts_seen.add(sn)
        by_name = {c.name: c for c in bosses}
        ctxs = {}
        for kind_i, rx in enumerate(SITE_RES):
            for m in rx.finditer(src.m):
                if kind_i == 0:
                    qual, var = m.group(1), m.group(2)
                else:
                    qual, var = None, (m.group(1) if kind_i == 1 else None)
                cls = by_name.get(qual) if qual else None
                if cls is None:
                    encl = [c for c in classes if c.start < m.start() < c.end]
                    encl.sort(key=lambda c: c.end - c.start)
                    cls = encl[0] if encl else None
                    if cls is None or cls.name not in by_name:
                        continue
                if cls.name not in names:
                    continue
                if cls.name not in ctxs:
                    ctxs[cls.name] = self.class_ctx(src, cls)
                end = match_close(src.m, m.end() - 1)
                self.dispatch(src, scope, ctxs[cls.name], names[cls.name], var, m.end(), end - 1)

    def dispatch(self, src, scope, ctx, sname, var, lo, hi):
        body = src.m[lo:hi]
        if var is None:
            sws = [(lo, hi)]
        else:
            sws = []
            for sm in re.finditer(rf"\bswitch\s*\(\s*{re.escape(var)}\s*\)\s*\{{", body):
                b0 = lo + sm.end()
                sws.append((b0, match_close(src.m, b0 - 1) - 1))
        for b0, b1 in sws:
            self.switch(src, scope, ctx, sname, b0, b1)
        if var is not None:  # `if (eventId == EVENT_X) { ... }` chains
            for im in re.finditer(rf"\bif\s*\(\s*{re.escape(var)}\s*==\s*([\w:]+)\s*\)\s*", body):
                st = lo + im.end()
                if src.m[st] == "{":
                    en = match_close(src.m, st)
                else:
                    en = src.m.find(";", st) + 1
                self.emit(src, scope, ctx, sname, [im.group(1)], st, src.m[st:en])

    def switch(self, src, scope, ctx, sname, b0, b1):
        text = src.m[b0:b1]
        groups = case_groups(text)
        for labs, s, e in groups:
            self.emit(src, scope, ctx, sname, labs, b0 + s, src.m[b0 + s:b0 + e])

    def emit(self, src, scope, ctx, sname, labs, seg_lo, seg):
        calls = self.casts(ctx, src, scope, seg, seg_lo)
        if not calls:
            return
        for lab in labs:
            if lab is None:
                continue
            ev = scope.eval(lab, src, seg_lo)
            if ev is None:
                self.unresolved.append((self.src_ref(src, seg_lo), f"event {lab} ({sname})"))
                continue
            if not 0 < ev <= 0xFFFF:
                self.unresolved.append((self.src_ref(src, seg_lo), f"event {lab}={ev} out of range ({sname})"))
                continue
            tick = self.is_polling_tick(src, scope, seg, seg_lo, ev)
            for site, (kind, pos, ids) in enumerate(calls):
                if site > 255:
                    raise click.ClickException(f"more than 256 cast calls in {sname} event {ev}")
                for spell in ids:
                    key = (sname, ev, spell)
                    if tick:
                        self.polling.setdefault(key, self.src_ref(src, pos))
                    elif key not in self.rows:
                        self.rows[key] = (kind, self.src_ref(src, pos), site)
                        self.script_rows[sname] += 1
            if not tick:
                self.add_hits(src, scope, sname, lab.split("::")[-1], ev, seg_lo, calls)

    def add_hits(self, src, scope, sname, event, ev, pos, calls):
        """The event_hits.tsv rows of one event: a spell the case casts takes the row's kind, another one is a hit after
        the case's cast calls."""
        site = len(calls)
        for name, kind in self.hits.get((sname, event), ()):
            self.hits_used.add((sname, event))
            spell = scope.eval(name, src, pos)
            if not spell:
                raise click.ClickException(f"event_hits.tsv: {sname} {event}: {name} is no spell of {src.rel}")
            key = (sname, ev, spell)
            if key in self.rows:
                self.rows[key] = (kind, *self.rows[key][1:])
                continue
            self.rows[key] = (kind, self.src_ref(src, calls[0][1]), site)
            self.script_rows[sname] += 1
            site += 1

    def check_hits(self):
        """An event_hits.tsv event the script no longer casts in is a renamed or removed one."""
        gone = [f"{s} {e}" for s, e in self.hits if s in self.scripts_seen and (s, e) not in self.hits_used]
        if gone:
            raise click.ClickException(f"event_hits.tsv: no cast in the case of {', '.join(sorted(gone))}")

    def is_polling_tick(self, src, scope, seg, seg_lo, ev) -> bool:
        """The case body re-arms its own event with a delay <= 1000 ms at the top level of the body (outside any
        if/else/loop); a bare `{ }` block around the whole body counts as top level."""
        base = 1 if seg.lstrip().startswith("{") else 0
        for rm in REARM_RE.finditer(seg):
            start = rm.start()
            if seg.count("{", 0, start) - seg.count("}", 0, start) != base:
                continue
            op = rm.end() - 1
            args = split_args(seg[op + 1:match_close(seg, op, "(", ")") - 1])
            if rm.group(1) == "Repeat":
                delay = args[0] if args else None
            else:
                same = len(args) >= 2 and scope.eval(args[0], src, seg_lo + start) == ev
                delay = args[1] if same else None
            if delay is None:
                continue
            ms = scope.duration_ms(delay, src, seg_lo + start)
            if ms is None or ms > POLL_MAX_MS:
                continue
            i = start - 1  # the statement holding the call must not start with if/else/for/while/do/switch
            while i >= 0 and seg[i] not in ";{}":
                if seg[i] == ")":
                    depth = 0
                    while i >= 0:
                        depth += seg[i] == ")"
                        depth -= seg[i] == "("
                        if depth == 0:
                            break
                        i -= 1
                i -= 1
            if re.match(r"(?:if|else|for|while|do|switch)\b", seg[i + 1:start].strip()):
                continue
            return True
        return False

    def param_switch_pieces(self, scope, src, seg, seg_lo, binding):
        """A helper body that switches on one of its own parameters: [(text, lo)] of the code outside each such
        top-level switch plus only the case group matching the call's constant argument (none when it does not resolve)."""
        pieces, cur = [], 0
        for sm in re.finditer(r"\bswitch\s*\(\s*(\w+)\s*\)\s*\{", seg):
            if sm.group(1) not in binding or sm.start() < cur or seg.count("{", 0, sm.start()) != seg.count("}", 0, sm.start()):
                continue
            end = match_close(seg, sm.end() - 1)
            pieces.append((seg[cur:sm.start()], seg_lo + cur))
            val = binding[sm.group(1)]
            body = seg[sm.end():end - 1]
            for labs, a, b in case_groups(body):
                if val is not None and any(l is not None and scope.eval(l, src, seg_lo + sm.end()) == val for l in labs):
                    pieces.append((body[a:b], seg_lo + sm.end() + a))
            cur = end
        if not pieces:
            return None
        pieces.append((seg[cur:], seg_lo + cur))
        return pieces

    def casts(self, ctx, src, scope, seg, seg_lo, depth=0, stack=(), binding=None, tvars=None):
        """The cast calls of one body in source order, helper bodies inlined at the call: [(kind, pos, [spell ids])]."""
        if tvars is None:
            tvars = {}
            for tm in TARGET_VAR_RE.finditer(seg):
                tvars[tm.group(1)] = method_kind(tm.group(3), tm.group(4)) if tm.group(3) else "victim"
        if binding:
            pieces = self.param_switch_pieces(scope, src, seg, seg_lo, binding)
            if pieces is not None:
                out = []
                for text, lo in pieces:
                    out += self.casts(ctx, src, scope, text, lo, depth, stack, None, tvars)
                return out
        items = [(cm.start(), cm) for cm in CAST_RE.finditer(seg)]
        if ctx.call_re is not None and depth < MAX_HELPER_DEPTH:
            items += [(hm.start(), hm) for hm in ctx.call_re.finditer(seg)]
        items.sort(key=lambda t: t[0])
        out, covered = [], -1
        for start, mt in items:
            if start < covered:
                continue
            if mt.re is not CAST_RE:
                name = mt.group(1)
                if name in stack or name in CAST_NAMES:
                    continue
                cop = mt.end() - 1
                cargs = split_args(seg[cop + 1:match_close(seg, cop, "(", ")") - 1])
                for lo, hi, pnames in ctx.methods[name]:
                    if "ExecuteEvent" in src.m[lo:hi]:  # the event dispatch itself (`return UpdateAI(0u)`), not a helper
                        continue
                    binding = {pn: scope.eval(ca, src, seg_lo + start) for pn, ca in zip(pnames, cargs) if pn}
                    out += self.casts(ctx, src, scope, blank_lambdas(src.m[lo:hi]), lo, depth + 1, stack + (name,), binding)
                continue
            fn = mt.group(1)
            op = mt.end() - 1
            close = match_close(seg, op, "(", ")")
            args = split_args(seg[op + 1:close - 1])
            if fn == "DoCastVictim":
                spell_arg, kind = args[0] if args else "", "victim"
            elif fn == "DoCastAOE":
                spell_arg, kind = args[0] if args else "", "aoe"
            elif fn == "DoCastSelf":
                spell_arg, kind = args[0] if args else "", "self"
            elif fn == "DoCast":
                if len(args) == 1:
                    spell_arg, kind = args[0], "spellinfo"
                elif len(args) >= 2:
                    spell_arg, kind = args[1], target_kind(args[0], tvars)
                else:
                    continue
            elif fn in WRAPPER_CASTS:  # Cast(spell, target, ...) / CastAt(spell, position, ...)
                if not args:
                    continue
                ti = WRAPPER_CASTS[fn]
                spell_arg = args[0]
                kind = "aoe" if ti is None else target_kind(args[ti], tvars) if len(args) > ti else "other"
            else:  # CastSpell(target, spell, ...)
                if len(args) < 2:
                    continue
                spell_arg, kind = args[1], target_kind(args[0], tvars)
            covered = close
            pos = seg_lo + start
            ids = []
            for expr in spell_exprs(spell_arg):
                for sid in self.spell_ids(src, scope, expr, pos, ctx):
                    if sid not in ids:
                        ids.append(sid)
            if ids:
                out.append((kind, pos, ids))
        return out

    def spell_ids(self, src, scope, expr, pos, ctx=None) -> list[int]:
        toks = [re.sub(r"\s+", "", t) for t in
                re.findall(r"[A-Za-z_]\w*(?:\s*::\s*\w+)*+(?![\w(])(?!\s*\()|\b\d+\b|0[xX][0-9a-fA-F]+", expr)
                if t.split("::")[-1].strip() not in NOT_SPELL]
        if not toks:
            if expr.strip():
                self.unresolved.append((self.src_ref(src, pos), f"spell expression `{expr.strip()}`"))
            return []
        ids = []
        for t in toks:
            v = scope.eval(t, src, pos)
            plain = re.fullmatch(r"(?:this\s*->\s*)?\w+", expr.strip()) is not None  # not an index / member access
            if v is None and plain and ctx is not None and ctx.members.get(t):
                for value, vpos in ctx.members[t]:  # a data member: every value it is given is an alternative
                    for sub in spell_exprs(value):
                        ids += self.spell_ids(src, scope, sub, vpos, None)
                continue
            if v == 0:
                continue
            if v is None or v < 0:
                self.unresolved.append((self.src_ref(src, pos), f"spell {t}"))
                continue
            ids.append(v)
            parts = t.split("::")
            d = scope.lookup(parts[-1], src, pos, parts[-2] if len(parts) > 1 else None)
            for x in (d.extra if d else ()):  # DUNGEON_MODE / RAID_MODE: every difficulty's spell
                xv = scope.eval(x, d.src, d.pos)
                if xv:
                    ids.append(xv)
                else:
                    self.unresolved.append((self.src_ref(src, pos), f"spell {t} ({x})"))
        return ids


# ---------------------------------------------------------------- output

def find_files(scripts: str) -> list[str]:
    out = []
    for dp, dn, fn in os.walk(scripts):
        dn.sort()
        out += [os.path.join(dp, f) for f in sorted(fn) if f.endswith(".cpp")]
    return out


def sql_text(ex: Extractor) -> str:
    lines = [
        "-- bot_boss_event_cast: (BossAI/WorldBossAI ScriptName, EventMap event id) -> spell cast by that event's case.",
        "-- `site` numbers the cast calls of one (script, event) in source order; the alternative spells of one call share it.",
        "-- The table is dropped and recreated, so a database holding an older column list converges to this one.",
        "-- GENERATED by tools/boss-event-compiler/compile_boss_events.py from trinitycore/src/server/scripts; do not edit.",
        f"-- Regenerate: {REGEN}",
        "-- Check:      tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --check <this file>",
        "",
        SCHEMA,
    ]
    keys = sorted(ex.rows)
    for i in range(0, len(keys), 200):
        vals = []
        for k in keys[i:i + 200]:
            kind, source, site = ex.rows[k]
            if len(k[0]) > SCRIPT_NAME_MAX or len(source) > SOURCE_MAX:
                raise click.ClickException(f"column overflow: {k[0]} / {source}")
            vals.append(f"('{k[0]}',{k[1]},{k[2]},{site},'{kind}','{source}')")
        lines.append("INSERT INTO `bot_boss_event_cast` (`script_name`,`event_id`,`spell_id`,`site`,`target_kind`,`source`) VALUES\n"
                     + ",\n".join(vals) + ";")
    return "\n".join(lines) + "\n"


def coverage(ex: Extractor) -> str:
    kinds = Counter(v[0] for v in ex.rows.values())
    scripts_with_rows = len({k[0] for k in ex.rows})
    unres = sorted(set(ex.unresolved))
    lines = [
        "# boss event coverage",
        "",
        f"- BossAI/WorldBossAI scripts found (registered): {ex.boss_total}",
        f"- scripts with at least one row: {scripts_with_rows}",
        f"- rows: {len(ex.rows)}",
        "- rows by target_kind: " + ", ".join(f"{k}={kinds.get(k, 0)}" for k in KINDS),
        f"- unresolved names: {len(unres)}",
        f"- BossAI classes with no registration found: {len(ex.unregistered)}",
        f"- polling-tick rows dropped: {len(ex.polling)}",
    ]
    if unres:
        lines += ["", "## unresolved", ""] + [f"- {p}: {w}" for p, w in unres]
    if ex.polling:
        lines += ["", "## polling ticks (no rows)", ""]
        lines += [f"- {k[0]} event {k[1]} spell {k[2]}: {ref}" for k, ref in sorted(ex.polling.items())]
    if ex.unregistered:
        lines += ["", "## unregistered BossAI classes", ""] + [f"- {u}" for u in sorted(ex.unregistered)]
    return "\n".join(lines) + "\n"


def build(scripts: str) -> Extractor:
    scripts = os.path.abspath(scripts)
    parts = scripts.split(os.sep)
    # path:line is relative to `src/` when the scripts dir is a TrinityCore src/server/scripts, else to its parent
    idx = [k for k in range(len(parts) - 2) if parts[k:k + 3] == ["src", "server", "scripts"]]
    base = os.sep.join(parts[:idx[-1]]) if idx and parts[-3:] == ["src", "server", "scripts"] else os.path.dirname(scripts)
    ex = Extractor(scripts, base, read_event_hits(EVENT_HITS))
    ex.run([os.path.abspath(p) for p in find_files(scripts)])
    ex.check_hits()
    return ex


@click.command()
@click.option("--scripts", required=True, type=click.Path(exists=True, file_okay=False), help="TrinityCore src/server/scripts")
@click.option("--sql", "sql_out", type=click.Path(dir_okay=False), help="write the characters-DB file here")
@click.option("--report", type=click.Path(dir_okay=False), help="also write the coverage summary (markdown) here")
@click.option("--check", "check_file", type=click.Path(dir_okay=False), help="exit 1 when this file differs from a fresh run")
def main(scripts, sql_out, report, check_file):
    if not sql_out and not check_file:
        raise click.UsageError("one of --sql / --check is required")
    ex = build(scripts)
    text = sql_text(ex)
    cov = coverage(ex)
    sys.stderr.write(cov)
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(cov)
    if sql_out:
        with open(sql_out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if check_file:
        with open(check_file, encoding="utf-8") as f:
            old = f.read()
        if old != text:
            def body(t):
                return {ln for ln in t.splitlines() if ln.startswith("('")}
            o, n = body(old), body(text)
            sys.stderr.write(f"compile_boss_events: {check_file} is stale: {len(n - o)} row(s) added, "
                             f"{len(o - n)} removed (regenerate: {REGEN})\n")
            for ln in sorted(n - o)[:5]:
                sys.stderr.write(f"  + {ln}\n")
            for ln in sorted(o - n)[:5]:
                sys.stderr.write(f"  - {ln}\n")
            sys.exit(1)


if __name__ == "__main__":
    main()
