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
writes the idempotent characters-DB file for `bot_boss_event_cast`. See README.md for the forms handled.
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

REGEN = "tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --sql <this file>"
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS `bot_boss_event_cast` (\n"
    "  `script_name` varchar(64) NOT NULL,\n"
    "  `event_id` smallint unsigned NOT NULL,\n"
    "  `spell_id` int unsigned NOT NULL,\n"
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
CAST_RE = re.compile(r"(?<![\w>.])(?:me\s*->\s*)?\b(DoCastVictim|DoCastAOE|DoCastSelf|DoCast|CastSpell)\s*\(")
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


class Extractor:
    def __init__(self, scripts: str, root: str):
        self.hdr = Header(scripts, root)
        self.rows: dict[tuple[str, int, int], tuple[str, str]] = {}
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
                end = match_close(src.m, m.end() - 1)
                self.dispatch(src, scope, names[cls.name], var, m.end(), end - 1)

    def dispatch(self, src, scope, sname, var, lo, hi):
        body = src.m[lo:hi]
        if var is None:
            sws = [(lo, hi)]
        else:
            sws = []
            for sm in re.finditer(rf"\bswitch\s*\(\s*{re.escape(var)}\s*\)\s*\{{", body):
                b0 = lo + sm.end()
                sws.append((b0, match_close(src.m, b0 - 1) - 1))
        for b0, b1 in sws:
            self.switch(src, scope, sname, b0, b1)
        if var is not None:  # `if (eventId == EVENT_X) { ... }` chains
            for im in re.finditer(rf"\bif\s*\(\s*{re.escape(var)}\s*==\s*([\w:]+)\s*\)\s*", body):
                st = lo + im.end()
                if src.m[st] == "{":
                    en = match_close(src.m, st)
                else:
                    en = src.m.find(";", st) + 1
                self.emit(src, scope, sname, [im.group(1)], st, src.m[st:en])

    def switch(self, src, scope, sname, b0, b1):
        text = src.m[b0:b1]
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
            if groups and not text[prev_end:s].strip():  # `case A: case B:` shares one body
                groups[-1][0].append(lab)
                groups[-1] = (groups[-1][0], groups[-1][1], nxt)
            else:
                groups.append(([lab], e, nxt))
            prev_end = e
        for labs, s, e in groups:
            self.emit(src, scope, sname, labs, b0 + s, src.m[b0 + s:b0 + e])

    def emit(self, src, scope, sname, labs, seg_lo, seg):
        casts = self.casts(src, scope, seg, seg_lo)
        if not casts:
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
            for spell, kind, pos in casts:
                key = (sname, ev, spell)
                if key not in self.rows:
                    self.rows[key] = (kind, self.src_ref(src, pos))
                    self.script_rows[sname] += 1

    def casts(self, src, scope, seg, seg_lo):
        tvars = {}
        for tm in TARGET_VAR_RE.finditer(seg):
            tvars[tm.group(1)] = method_kind(tm.group(3), tm.group(4)) if tm.group(3) else "victim"
        out = []
        for cm in CAST_RE.finditer(seg):
            fn = cm.group(1)
            op = cm.end() - 1
            args = split_args(seg[op + 1:match_close(seg, op, "(", ")") - 1])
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
            else:  # CastSpell(target, spell, ...)
                if len(args) < 2:
                    continue
                spell_arg, kind = args[1], target_kind(args[0], tvars)
            pos = seg_lo + cm.start()
            for expr in spell_exprs(spell_arg):
                ids = self.spell_ids(src, scope, expr, pos)
                for sid in ids:
                    out.append((sid, kind, pos))
        return out

    def spell_ids(self, src, scope, expr, pos) -> list[int]:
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
        "-- GENERATED by tools/boss-event-compiler/compile_boss_events.py from trinitycore/src/server/scripts; do not edit.",
        f"-- Regenerate: {REGEN}",
        "-- Check:      tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --check <this file>",
        "",
        SCHEMA,
        "DELETE FROM `bot_boss_event_cast`;",
        "",
    ]
    keys = sorted(ex.rows)
    for i in range(0, len(keys), 200):
        vals = []
        for k in keys[i:i + 200]:
            kind, source = ex.rows[k]
            if len(k[0]) > SCRIPT_NAME_MAX or len(source) > SOURCE_MAX:
                raise click.ClickException(f"column overflow: {k[0]} / {source}")
            vals.append(f"('{k[0]}',{k[1]},{k[2]},'{kind}','{source}')")
        lines.append("INSERT INTO `bot_boss_event_cast` (`script_name`,`event_id`,`spell_id`,`target_kind`,`source`) VALUES\n"
                     + ",\n".join(vals) + ";")
    return "\n".join(lines) + "\n"


def coverage(ex: Extractor) -> str:
    kinds = Counter(k for k, _ in ex.rows.values())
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
    ]
    if unres:
        lines += ["", "## unresolved", ""] + [f"- {p}: {w}" for p, w in unres]
    if ex.unregistered:
        lines += ["", "## unregistered BossAI classes", ""] + [f"- {u}" for u in sorted(ex.unregistered)]
    return "\n".join(lines) + "\n"


def build(scripts: str) -> Extractor:
    scripts = os.path.abspath(scripts)
    parts = scripts.split(os.sep)
    # path:line is relative to `src/` when the scripts dir is a TrinityCore src/server/scripts, else to its parent
    idx = [k for k in range(len(parts) - 2) if parts[k:k + 3] == ["src", "server", "scripts"]]
    base = os.sep.join(parts[:idx[-1]]) if idx and parts[-3:] == ["src", "server", "scripts"] else os.path.dirname(scripts)
    ex = Extractor(scripts, base)
    ex.run([os.path.abspath(p) for p in find_files(scripts)])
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
