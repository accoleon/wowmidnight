"""Parsers for the three LibRover data files that carry instant travel (item 521).

* data_transit.lua   edge DSL strings: portals, ships, zeppelins, tram, class/teleport-spell nodes
* data_dungeons.lua  the `DungeonEntrances` table (`autotype:portal_dungeon` rows -> kind 10)
* data_items.lua     `data.portkeys` rows: portkey items and racial/class spells

Output is a flat list of `RawEdge` records with the zone names UNRESOLVED (the compiler resolves them
through the guide compiler's LibRover/UiMap code). Nothing here touches the DB or the DB2 files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

NODE_RE = re.compile(
    r"(?P<zone>[^<>{}@]+?)(?:/(?P<floor>-?\d+))?(?:##(?P<ui>\d+))?[ ,\t]+"
    r"(?P<x>-?\d+(?:\.\d+)?),(?P<y>-?\d+(?:\.\d+)?)(?![\d.])")
OP_RE = re.compile(r"\s*(-to-|-x-)\s*")
ALIAS_RE = re.compile(r"\s*@(\+|!?[A-Za-z_][\w]*)")
FAC = {"A": 1, "H": 2, "B": 0}
MODE_KIND = {"PORTAL": 1, "SHIP": 5, "ZEPPELIN": 6, "TRAM": 7}
COLOR_RE = re.compile(r"\|c[0-9a-fA-F]{8}|\|r")


@dataclass
class Node:
    zone: str
    floor: int | None
    ui: int | None
    x: float
    y: float
    alias: str | None = None
    opts: dict = field(default_factory=dict, compare=False)      # the `<..>`/`{..}` options written after THIS node

    def key(self):
        return (self.zone, self.floor, self.ui, self.x, self.y)


@dataclass
class RawEdge:
    file: str
    line: int
    kind_hint: str                 # portal|ship|zeppelin|tram|spell|item|dungeon
    src: Node | None
    dst: Node | None
    two_way: bool = False
    faction: int = 0
    cond: str | None = None
    title: str = ""
    cost: float | None = None
    spell: int | None = None
    item: int | None = None
    text: str = ""
    skip: str | None = None        # a reason this row is not a v1 edge (counted, never emitted)
    opts: dict = field(default_factory=dict)
    src_z: float | None = None     # an overlay `add`/`replace` row's `src_z` / `dst_z` (a same-map two-floor portal)
    dst_z: float | None = None

    @property
    def src_line(self):
        return f"{self.file}:{self.line}"


# --- Lua string-table lines ---------------------------------------------------------------------------

def strip_comment(line):
    """The line without a trailing `-- comment` (a `--` inside a string literal stays)."""
    in_str, i = False, 0
    while i < len(line):
        c = line[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "-" and line.startswith("--", i):
            return line[:i]
        i += 1
    return line


STR_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')


def unescape(s):
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), s)


def logical_records(path):
    """Yield `(first_line_no, text)` for each `"..."`-string row; `"a".."b"` continuation lines are joined."""
    pending, start = None, 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh, 1):
            code = strip_comment(raw).rstrip()
            stripped = code.strip()
            if pending is None and not stripped.startswith('"'):
                continue
            frags = [unescape(m.group(1)) for m in STR_RE.finditer(code)]
            if pending is None:
                pending, start = "", n
            pending += "".join(frags)
            if not stripped.endswith(".."):
                if pending.strip():
                    yield start, pending
                pending = None


def find_close(s, i):
    """Index of the `}` closing the `{` at s[i] (nesting counted; a title's apostrophe is not a quote)."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return j
    return -1


def find_angle_close(s, i):
    """Index of the `>` that closes the `<key:` option at s[i]: the first `>` (not part of `>=`/`->`) followed
    by end/space-then-end/`<`/`{`/`-`/`@`/a node start."""
    for j in range(i + 1, len(s)):
        if s[j] != ">":
            continue
        if s[j - 1] in "=-" or (j + 1 < len(s) and s[j + 1] == "="):
            continue
        rest = s[j + 1:].lstrip()
        if not rest or rest[0] in "<{-@\"" or NODE_RE.match(rest):
            return j
    return -1


def parse_opts_node(s, pos):
    """Parse what follows a node: aliases, `<opts>`, `{opts}`, whitespace -> (opts, alias, newpos)."""
    opts, alias = {}, None
    while pos < len(s):
        m = re.compile(r"\s+").match(s, pos)
        if m:
            pos = m.end()
        if pos >= len(s):
            break
        c = s[pos]
        if c == "{":
            j = find_close(s, pos)
            if j < 0:
                raise ValueError(f"unbalanced brace at {pos}")
            body = s[pos + 1:j]
            pos = j + 1
        elif c == "<":
            j = find_angle_close(s, pos)
            if j < 0:
                raise ValueError(f"unbalanced angle at {pos}")
            body = s[pos + 1:j]
            pos = j + 1
        elif c == "@":
            m = ALIAS_RE.match(s, pos)
            if not m:
                raise ValueError(f"bad alias at {pos}")
            alias = m.group(1).lstrip("!")
            pos = m.end()
            continue
        else:
            break
        k, _, v = body.partition(":")
        opts[k.strip()] = v.strip() if _ else ""
    return opts, alias, pos


def parse_row(text):
    """A transit/dungeon row -> (src, op, dst, opts, aliases) or raises ValueError.

    `src` / `dst` are Node, or the strings '@+' (previous row's last node) / '@name' (alias reference)."""
    pos, nodes, op, opts = 0, [], None, {}
    s = text.strip()
    while pos < len(s):
        m = re.compile(r"\s+").match(s, pos)
        if m:
            pos = m.end()
        if pos >= len(s):
            break
        mo = OP_RE.match(s, pos)
        if mo:
            op = mo.group(1)
            pos = mo.end()
            continue
        if s[pos] == "}":          # a stray closing brace in the data ({cond:...}})
            pos += 1
            continue
        if s[pos] in "{<":
            o, _, pos = parse_opts_node(s, pos)
            opts.update(o)
            if nodes and isinstance(nodes[-1], Node):
                nodes[-1].opts.update(o)
            continue
        if s[pos] == "@":
            m = ALIAS_RE.match(s, pos)
            name = m.group(1)
            pos = m.end()
            nodes.append("@+" if name == "+" else "@" + name.lstrip("!"))
            continue
        m = NODE_RE.match(s, pos)
        if not m:
            raise ValueError(f"cannot parse near {s[pos:pos + 30]!r}")
        node = Node(m.group("zone").strip(), int(m.group("floor")) if m.group("floor") else None,
                    int(m.group("ui")) if m.group("ui") else None, float(m.group("x")), float(m.group("y")))
        pos = m.end()
        nodes.append(node)
        o, alias, pos = parse_opts_node(s, pos)
        opts.update(o)
        node.opts.update(o)
        if alias:
            node.alias = alias
    return nodes, op, opts


def clean_title(opts):
    t = opts.get("title") or opts.get("title_atob") or opts.get("override_text") or ""
    t = COLOR_RE.sub("", t.replace("\\n", " ").replace("\n", " "))
    return re.sub(r"\s+", " ", t).strip()[:255]


def to_num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_dsl_file(path, kind_default, aliases, prev_holder, errors):
    """Parse one DSL file into RawEdge records. `aliases` is filled in (name -> Node)."""
    fname = path.rsplit("/", 1)[-1]
    out = []
    for line, text in logical_records(path):
        try:
            nodes, op, opts = parse_row(text)
        except ValueError as exc:
            errors.append(f"{fname}:{line}: {exc}: {text[:80]!r}")
            continue
        for n in nodes:
            if isinstance(n, Node) and n.alias:
                aliases.setdefault(n.alias, n)
        resolved = []
        for n in nodes:
            if n == "@+":
                n = prev_holder.get("last")
            resolved.append(n)
        real = [n for n in resolved if n is not None]
        if real and isinstance(real[-1], Node):
            prev_holder["last"] = real[-1]
        elif real and isinstance(real[-1], str):
            prev_holder["last"] = aliases.get(real[-1].lstrip("@"))
        out.append((line, text, resolved, op, opts))
    return out


def build_edges(rows, fname, aliases, in_dungeon_table=True):
    """Turn parsed rows into RawEdge records (alias references resolved)."""
    edges = []
    for line, text, nodes, op, opts in rows:
        def res(n):
            if isinstance(n, str):
                return aliases.get(n.lstrip("@"))
            return n

        fac = FAC.get((opts.get("fac") or opts.get("faction") or "B")[:1].upper(), 0)
        base = dict(file=fname, line=line, faction=fac, cond=opts.get("cond"), title=clean_title(opts),
                    cost=to_num(opts.get("cost")), text=text, opts=opts)
        if op is None:
            if "spell" in opts and len(nodes) == 1 and isinstance(nodes[0], Node):
                edges.append(RawEdge(kind_hint="spell", src=None, dst=nodes[0], spell=int(opts["spell"]),
                                     **base))
            continue
        if len(nodes) != 2 or res(nodes[0]) is None or res(nodes[1]) is None:
            edges.append(RawEdge(kind_hint="portal", src=None, dst=None, skip="unresolved alias (dungeon-floor link)",
                                 **base))
            continue
        src, dst = res(nodes[0]), res(nodes[1])
        mode = opts.get("mode")
        if "autotype" in opts and opts["autotype"] == "portal_dungeon":
            hint = "dungeon"
        elif mode in ("SHIP", "ZEPPELIN", "TRAM", "PORTAL"):
            hint = mode.lower()
        else:
            continue                # a walk connector / floor crossing: the engine's navmesh does that
        edges.append(RawEdge(kind_hint=hint, src=src, dst=dst, two_way=(op == "-x-"), **base))
    return edges


# --- data_items.lua -----------------------------------------------------------------------------------

def split_top_level(body):
    """Split a Lua table body on top-level commas (strings/parens/function...end respected)."""
    parts, depth, q, cur, i = [], 0, None, [], 0
    fn = 0
    while i < len(body):
        c = body[i]
        if q:
            cur.append(c)
            if c == "\\":
                cur.append(body[i + 1])
                i += 1
            elif c == q:
                q = None
        elif c in "'\"":
            q = c
            cur.append(c)
        elif body.startswith("function", i) and not body[i - 1].isalnum():
            fn += 1
            cur.append("function")
            i += 7
        elif fn and re.match(r"\bend\b", body[i:i + 4]) and not body[i - 1].isalnum():
            fn -= 1
            cur.append("end")
            i += 2
        elif c in "({[":
            depth += 1
            cur.append(c)
        elif c in ")}]":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0 and fn == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        parts.append("".join(cur))
    return parts


def parse_items(path, errors):
    """`data.portkeys` rows -> list of (line, dict(key -> raw Lua text))."""
    rows = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh, 1):
            code = strip_comment(raw).strip()
            if not code.startswith("{") or ("item=" not in code and "spell=" not in code
                                            and "initfunc" not in code):
                continue
            j = code.rfind("}")
            body = code[1:j]
            d = {}
            for part in split_top_level(body):
                k, eq, v = part.partition("=")
                if eq:
                    d[k.strip()] = v.strip()
            rows.append((n, d, code))
    return rows


def lua_str(v):
    m = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', v or "")
    return m.group(1) if m else None


def item_edges(rows, fname, aliases=None):
    """data_items rows -> RawEdge records (dst only; src is 'anywhere')."""
    out = []
    for n, d, code in rows:
        base = dict(file=fname, line=n, text=code, kind_hint="item", src=None, two_way=False)
        item = int(d["item"]) if "item" in d and d["item"].isdigit() else None
        spell = int(d["spell"]) if "spell" in d and d["spell"].isdigit() else None
        cost = to_num(d.get("cost")) if d.get("cost", "").replace(".", "").isdigit() else None
        if cost is None and d.get("cost") in ("hearthcost", "otheritem"):
            cost = 30.0
        cond = None
        if "cond" in d:
            m = re.fullmatch(r"function\(\)\s*(.*)\s*end", d["cond"], re.S)
            cond = m.group(1) if m else d["cond"]
        title = clean_title({"title": lua_str(d.get("title")) or ""})
        common = dict(base, cond=cond, title=title, cost=cost, item=item, spell=spell)
        if "initfunc" in d:
            out.append(RawEdge(dst=None, skip="initfunc (housing)", **common))
            continue
        if d.get("toy") == "true":
            out.append(RawEdge(dst=None, skip="toy (out of v1)", **common))
            continue
        dests = []
        for key, fac in (("destination", 0), ("destA", 1), ("destH", 2)):
            if key in d:
                dests.append((lua_str(d[key]), fac))
        if not dests:
            out.append(RawEdge(dst=None, skip="no destination", **common))
            continue
        for dest, fac in dests:
            if dest and dest.startswith("@!") and aliases and dest[2:] in aliases:
                out.append(RawEdge(dst=aliases[dest[2:]], faction=fac, **common))
                continue
            if dest is None or dest.startswith("_") or dest.startswith("@"):
                out.append(RawEdge(dst=None, faction=fac, skip=f"dynamic destination {dest}", **common))
                continue
            m = NODE_RE.fullmatch(dest.strip())
            if not m:
                out.append(RawEdge(dst=None, faction=fac, skip=f"unparsable destination {dest!r}", **common))
                continue
            node = Node(m.group("zone").strip(), int(m.group("floor")) if m.group("floor") else None,
                        int(m.group("ui")) if m.group("ui") else None, float(m.group("x")),
                        float(m.group("y")))
            out.append(RawEdge(dst=node, faction=fac, **common))
    return out


# --- LibTaxi data.lua (item 685) ------------------------------------------------------------------------

TP_ZONE_RE = re.compile(r"^\s*\[\s*(['\"])(.+?)\1\s*\]\s*=\s*\{")
TP_CONT_RE = re.compile(r"^\s*data\.taxipoints\[(\d+)\]\s*=\s*\{")
FC_CONT_RE = re.compile(r"^\s*data\.flightcost\[(\d+)\]\s*=\s*\{")


@dataclass
class TaxiPoint:
    cont: int
    zone: str
    line: int
    text: str                       # the row as written (comment stripped, trimmed)
    f: dict = field(default_factory=dict)

    @property
    def node_id(self):
        v = self.f.get("taxinodeID")
        return int(v) if v is not None and re.fullmatch(r"-?\d+", v) else None

    def num(self, key):
        v = self.f.get(key)
        return int(v) if v is not None and re.fullmatch(r"-?\d+", v) else None

    @property
    def name(self):
        return lua_str(self.f.get("name")) or ""

    @property
    def faction(self):
        return FAC.get((lua_str(self.f.get("faction")) or "B")[:1].upper(), 0)


def parse_taxipoints(path):
    """`data.taxipoints[cont]['Zone'] = { {name=..,npcid=..,x=..,y=..}, ... }` -> [TaxiPoint]."""
    out, cont, zone = [], None, None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh, 1):
            code = strip_comment(raw).strip()
            m = TP_CONT_RE.match(code)
            if m:
                cont, zone = int(m.group(1)), None
                continue
            if code.startswith("data.flightcost"):
                break
            m = TP_ZONE_RE.match(code)
            if m and cont is not None:
                zone = m.group(2)
                continue
            if cont is not None and zone is not None and code.startswith("{") and "name=" in code:
                j = code.rfind("}")
                f = {}
                for part in split_top_level(code[1:j]):
                    k, eq, v = part.partition("=")
                    if eq:
                        f[k.strip()] = v.strip()
                out.append(TaxiPoint(cont, zone, n, code.rstrip(","), f))
    return out


@dataclass
class FlightEdge:
    cont: int
    src: int
    dst: int
    cost: float
    line: int                       # the `[dst] = cost` line
    src_name: str = ""


def parse_flightcost(path):
    """`data.flightcost[cont] = { {nodeID=, name=, neighbors={[dst]=cost,...}}, ... }` -> [FlightEdge]."""
    out, cont, node, name, in_nb = [], None, None, "", False
    seen = False
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh, 1):
            code = strip_comment(raw).strip()
            m = FC_CONT_RE.match(code)
            if m:
                cont, seen = int(m.group(1)), True
                continue
            if not seen:
                continue
            if in_nb:
                if code.startswith("}"):
                    in_nb = False
                    continue
                m = re.match(r"\[\s*(-?\d+)\s*\]\s*=\s*(-?\d+(?:\.\d+)?)\s*,?$", code)
                if m and node is not None:
                    out.append(FlightEdge(cont, node, int(m.group(1)), float(m.group(2)), n, name))
                continue
            m = re.match(r"nodeID\s*=\s*(-?\d+)\s*,", code)
            if m:
                node, name = int(m.group(1)), ""
                continue
            m = re.match(r"name\s*=\s*(['\"])(.*)\1\s*,", code)
            if m:
                name = m.group(2)
                continue
            if re.match(r"neighbors\s*=\s*\{", code):
                in_nb = not code.endswith("}") and not code.endswith("},")
    return out


# --- item 701: the walk graph (borders, floor crossings, regions, green borders, walls, zone meta, inns) ---------

WALK_FILES = {"data_borders.lua": 12, "data_floorcrossings.lua": 13, "data_indoors.lua": 13,
              "data_advanced.lua": 12}          # file -> bot_travel_edge kind of its `-x-` rows


def code_lines(path):
    """Yield `(line_no, code)` with `--` comments and `--[[ .. ]]` block comments (also `--]]`) blanked out.
    A `--` inside a string literal stays code."""
    in_block = False
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh, 1):
            out, i = [], 0
            while i < len(raw):
                if in_block:
                    j = raw.find("]]", i)
                    if j < 0:
                        i = len(raw)
                    else:
                        in_block, i = False, j + 2
                    continue
                c = raw[i]
                if c == '"':
                    j = i + 1
                    while j < len(raw) and raw[j] != '"':
                        j += 2 if raw[j] == "\\" else 1
                    out.append(raw[i:j + 1])
                    i = j + 1
                elif raw.startswith("--", i):
                    if raw.startswith("--[[", i):
                        j = raw.find("]]", i + 4)
                        if j < 0:
                            in_block = True
                            break
                        i = j + 2
                        continue
                    break
                else:
                    out.append(c)
                    i += 1
            yield n, "".join(out).rstrip("\r\n")


def walk_records(path):
    """Like `logical_records`, but block-comment aware: `(first_line_no, text)` per `"..."` row string
    (`"a".."b"` continuations joined).  A line may hold several comma-separated strings (`"x", "@+ -x- y"`)."""
    pending, start = None, 0
    for n, code in code_lines(path):
        stripped = code.strip()
        if pending is None and not stripped.startswith('"'):
            continue
        frags = [unescape(m.group(1)) for m in STR_RE.finditer(code)]
        if pending is None:
            pending, start = [], n
        # `"a", "b"` on one line: the commas between strings split the rows unless a `..` joins them
        if stripped.endswith(".."):
            pending.append("".join(frags))
            continue
        if len(frags) > 1 and ".." not in re.sub(STR_RE, "", code):
            cur = "".join(pending)
            pending = None
            if cur:
                yield start, cur + frags[0]
            else:
                yield n, frags[0]
            for f in frags[1:]:
                yield n, f
            continue
        pending.append("".join(frags))
        text = "".join(pending)
        pending = None
        if text.strip():
            yield start, text


@dataclass
class WalkPair:
    file: str
    line: int
    kind: int                      # 12 border | 13 floorcrossing
    src: Node
    dst: Node
    two_way: bool
    faction: int
    cond: str | None
    title: str                     # {title} / {title_atob}
    title_btoa: str | None
    cost: float | None
    mode: str | None               # {mode:PORTAL|FLY|...} when the row names one
    region_tag: str | None         # <region:name>
    extra: dict                    # every other option, kept raw
    text: str
    skip: str | None = None

    @property
    def src_line(self):
        return f"{self.file}:{self.line}"


WALK_KNOWN = {"title", "title_atob", "title_btoa", "cond", "fac", "faction", "cost", "mode", "region", "radius"}


def parse_walk_file(path, aliases, errors):
    """`-x-` / `-to-` rows of data_borders/data_floorcrossings/data_indoors/data_advanced -> [WalkPair] and the number of
    row strings seen.  Alias references (`@name`, `@+`) are resolved against `aliases` (filled in as nodes define them)."""
    import copy
    fname = path.rsplit("/", 1)[-1]
    kind = WALK_FILES[fname]
    hold, pairs, seen = {}, [], 0
    for line, text in walk_records(path):
        try:
            nodes, op, opts = parse_row(text)
        except ValueError as exc:
            errors.append(f"{fname}:{line}: {exc}: {text[:80]!r}")
            continue
        for n in nodes:
            if isinstance(n, Node) and n.alias:
                aliases.setdefault(n.alias, n)
        res = []
        for n in nodes:
            if n == "@+":
                n = hold.get("last")
            elif isinstance(n, str):
                n = aliases.get(n.lstrip("@"))
            res.append(copy.copy(n) if isinstance(n, Node) else n)
        real = [n for n in res if n is not None]
        if real and isinstance(real[-1], Node):
            hold["last"] = real[-1]
        if op is None:
            continue
        seen += 1
        fac = FAC.get((opts.get("fac") or opts.get("faction") or "B")[:1].upper(), 0)
        title = clean_title(opts)
        btoa = opts.get("title_btoa")
        btoa = re.sub(r"\s+", " ", COLOR_RE.sub("", btoa)).strip()[:255] if btoa else None
        extra = {k: v for k, v in opts.items() if k not in WALK_KNOWN}
        skip = None
        if len(res) != 2 or any(not isinstance(n, Node) for n in res):
            skip = "unresolved alias reference"
        pairs.append(WalkPair(file=fname, line=line, kind=kind, src=res[0] if res else None,
                              dst=res[1] if len(res) > 1 else None, two_way=(op == "-x-"), faction=fac,
                              cond=opts.get("cond"), title=title, title_btoa=btoa, cost=to_num(opts.get("cost")),
                              mode=opts.get("mode"), region_tag=opts.get("region"), extra=extra, text=text, skip=skip))
    return pairs, seen


# --- a small Lua table reader (regions, inns, zone meta) ---------------------------------------------------------

class LuaTable:
    def __init__(self):
        self.pos, self.named = [], {}


_NUM = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
_IDENT = re.compile(r"[A-Za-z_]\w*")


def lua_value(s, i=0):
    """One Lua literal at s[i:] -> (value, next index): string, number, true/false/nil, `{..}` -> LuaTable."""
    n = len(s)
    while i < n and s[i] in " \t\r\n":
        i += 1
    if i >= n:
        raise ValueError("unexpected end")
    c = s[i]
    if c in "\"'":
        j = i + 1
        while j < n and s[j] != c:
            j += 2 if s[j] == "\\" else 1
        if j >= n:
            raise ValueError("unterminated string")
        return unescape(s[i + 1:j]), j + 1
    if c == "{":
        t, i = LuaTable(), i + 1
        while True:
            while i < n and s[i] in " \t\r\n,;":
                i += 1
            if i >= n:
                raise ValueError("unterminated table")
            if s[i] == "}":
                return t, i + 1
            m = _IDENT.match(s, i)
            m2 = re.compile(r"\s*=(?!=)").match(s, m.end()) if m else None
            if m and m2:
                v, i = lua_value(s, m2.end())
                t.named[m.group(0)] = v
                continue
            if s[i] == "[":
                j = s.index("]", i)
                k, _ = lua_value(s[i + 1:j], 0)
                m3 = re.compile(r"\s*=").match(s, j + 1)
                if not m3:
                    raise ValueError("bad table key")
                v, i = lua_value(s, m3.end())
                t.named[k] = v
                continue
            v, i = lua_value(s, i)
            t.pos.append(v)
    m = _NUM.match(s, i)
    if m:
        f = float(m.group(0))
        return (int(f) if f == int(f) and "." not in m.group(0) and "e" not in m.group(0).lower() else f), m.end()
    m = _IDENT.match(s, i)
    if m and m.group(0) in ("true", "false", "nil"):
        return {"true": True, "false": False, "nil": None}[m.group(0)], m.end()
    raise ValueError(f"cannot read Lua value near {s[i:i + 30]!r}")


def lua_json(v):
    """A LuaTable/scalar as plain JSON-able data (positional items -> list; a named-only table -> dict)."""
    if isinstance(v, LuaTable):
        if v.named and not v.pos:
            return {str(k): lua_json(x) for k, x in v.named.items()}
        if v.named:
            return {"_pos": [lua_json(x) for x in v.pos], **{str(k): lua_json(x) for k, x in v.named.items()}}
        return [lua_json(x) for x in v.pos]
    return v


def _table_rows(path, start_re, prefix=""):
    """`(line, code)` of the lines after the one matching `start_re` until the table closes (brace depth 0)."""
    depth, on = 0, False
    for n, code in code_lines(path):
        if not on:
            if re.search(start_re, code):
                on = True
                depth = code.count("{") - code.count("}")
                rest = code.split("{", 1)[1] if "{" in code else ""
                if rest.strip():
                    yield n, rest
                if depth <= 0:
                    return
            continue
        depth += code.count("{") - code.count("}")
        if depth <= 0:
            tail = code.rsplit("}", 1)[0]
            if tail.strip():
                yield n, tail
            return
        yield n, code


@dataclass
class RegionRow:
    file: str
    line: int
    text: str
    fields: dict
    error: str | None = None

    @property
    def src_line(self):
        return f"{self.file}:{self.line}"


def parse_regions(path, errors):
    """Every active `{"REGION", ...}` row of a data file (comments / block comments skipped)."""
    fname = path.rsplit("/", 1)[-1]
    out = []
    for n, code in code_lines(path):
        k = code.find('{"REGION"')
        if k < 0:
            continue
        end = find_close(code, k)
        if end < 0:
            errors.append(f"{fname}:{n}: unbalanced REGION row")
            continue
        text = code[k:end + 1]
        try:
            t, _ = lua_value(text, 0)
        except ValueError as exc:
            errors.append(f"{fname}:{n}: {exc}: {text[:80]!r}")
            continue
        out.append(RegionRow(fname, n, text, dict(t.named)))
    return out


@dataclass
class GreenRow:
    line: int
    names: list
    oneway: bool
    cond: str | None
    text: str


def parse_greenborders(path, errors):
    """`data.greenborders` rows: `{"A/f","B/f"[, "C/f"...][, "oneway"][, cond=function() .. end]}`."""
    out = []
    for n, code in _table_rows(path, r"^\s*data\.greenborders\s*="):
        s = code.strip().rstrip(",").strip()
        if not s.startswith("{"):
            if s:
                errors.append(f"data.lua:{n}: unreadable greenborders row {s[:60]!r}")
            continue
        cond = None
        m = re.search(r",?\s*cond\s*=\s*function\(\)\s*(.*?)\s*end\s*\}$", s)
        body = s
        if m:
            cond = re.sub(r"^return\s+", "", m.group(1)).strip()
            body = s[:m.start()] + "}"
        strs = [unescape(x.group(1)) for x in STR_RE.finditer(body)]
        oneway = bool(strs) and strs[-1] == "oneway"
        names = strs[:-1] if oneway else strs
        if len(names) < 2:
            errors.append(f"data.lua:{n}: greenborders row has < 2 zones: {s[:60]!r}")
            continue
        out.append(GreenRow(n, names, oneway, cond, s))
    return out


@dataclass
class WallRow:
    line: int
    zone: str
    points: list                   # [(x, y)] zone percentages
    loop: bool
    cond: str | None
    text: str


def parse_walls(path, errors):
    out, zone = [], None
    for n, code in _table_rows(path, r"^\s*data\.walls\s*="):
        s = code.strip().rstrip(",").strip()
        m = re.match(r'^\[\s*"([^"]+)"\s*\]\s*=\s*\{$', s)
        if m:
            zone = m.group(1)
            continue
        if s in ("}", ""):
            continue
        if not s.startswith("{") or zone is None:
            errors.append(f"data.lua:{n}: unreadable walls row {s[:60]!r}")
            continue
        cond = None
        m = re.search(r",?\s*cond\s*=\s*function\(\)\s*(.*?)\s*end\s*\}$", s)
        body = s
        if m:
            cond = re.sub(r"^return\s+", "", m.group(1)).strip()
            body = s[:m.start()] + "}"
        loop = '"loop"' in body
        nums = [float(x) for x in _NUM.findall(re.sub(STR_RE, "", body))]
        if len(nums) < 4 or len(nums) % 2:
            errors.append(f"data.lua:{n}: walls row needs an even count >= 4 of coordinates: {s[:60]!r}")
            continue
        out.append(WallRow(n, zone, list(zip(nums[0::2], nums[1::2])), loop, cond, s))
    return out


@dataclass
class ZoneMetaRow:
    line: int
    key: object                    # "Name/floor" | "Name" | int uimap id
    fields: dict
    text: str


def parse_zonemeta(path, errors):
    out = []
    for n, code in _table_rows(path, r"^\s*data\.ZoneMeta\s*="):
        s = code.strip().rstrip(",").strip()
        if not s:
            continue
        m = re.match(r'^\[\s*(?:"([^"]+)"|(\d+))\s*\]\s*=\s*(\{.*\})$', s)
        if not m:
            errors.append(f"data.lua:{n}: unreadable ZoneMeta row {s[:60]!r}")
            continue
        try:
            t, _ = lua_value(m.group(3), 0)
        except ValueError as exc:
            errors.append(f"data.lua:{n}: {exc}: {s[:60]!r}")
            continue
        out.append(ZoneMetaRow(n, m.group(1) if m.group(1) is not None else int(m.group(2)), dict(t.named), s))
    return out


@dataclass
class InnRow:
    line: int
    zone: str
    fields: dict
    text: str


def parse_inns(path, errors):
    out, zone = [], None
    for n, code in code_lines(path):
        s = code.strip()
        m = re.match(r'^\[\s*"((?:[^"\\]|\\.)+)"\s*\]\s*=\s*\{', s)
        if m:
            zone = unescape(m.group(1))
            continue
        k = s.find("{name=")
        if k < 0 or zone is None:
            continue
        end = find_close(s, k)
        try:
            t, _ = lua_value(s[k:end + 1], 0)
        except ValueError as exc:
            errors.append(f"data_inns.lua:{n}: {exc}: {s[:60]!r}")
            continue
        out.append(InnRow(n, zone, dict(t.named), s[k:end + 1]))
    return out


def parse_mapids(path, errors):
    """`data.MapIDsByName` -> {name: {floor: uimap, "default": floor, "c": .., "instance": ..}} (every row, including the
    ones with `c=`/`instance=` fields), with the first line each name appears on: ({name: floors}, {name: line})."""
    out, lines = {}, {}
    for n, code in _table_rows(path, r"^\s*data\.MapIDsByName\s*="):
        m = re.match(r'^\s*\[\s*"([^"]+)"\s*\]\s*=\s*(\{.*\})\s*,?\s*$', code)
        if not m:
            continue
        try:
            t, _ = lua_value(m.group(2), 0)
        except ValueError as exc:
            errors.append(f"data.lua:{n}: {exc}: {code.strip()[:60]!r}")
            continue
        floors = {k: v for k, v in t.named.items() if isinstance(k, int) and isinstance(v, int)}
        if "default" in t.named:
            floors["default"] = t.named["default"]
        out[m.group(1)] = floors
        lines.setdefault(m.group(1), n)
    return out, lines


def parse_instance_maps(path, errors):
    """`data.InstanceMapsRev` + `InstanceMapsContinents` (data.lua's loop over MapIDsByName, item 746): a row with an
    `instance=` field makes its floor-0 UiMap a dungeon whose parent is the row's `c=` -> {uimap: (c, line)}."""
    out = {}
    for n, code in _table_rows(path, r"^\s*data\.MapIDsByName\s*="):
        m = re.match(r'^\s*\[\s*"([^"]+)"\s*\]\s*=\s*(\{.*\})\s*,?\s*$', code)
        if not m:
            continue
        try:
            t, _ = lua_value(m.group(2), 0)
        except ValueError:
            continue                                        # parse_mapids already reports the row
        if t.named.get("instance") and isinstance(t.named.get(0), int):
            c = t.named.get("c")
            out[t.named[0]] = (c if isinstance(c, int) else None, n)
    return out


# Enum.UIMapType (MapCoords.lua's Enum_* locals).
UIMAP_TYPE = {"Cosmic": 0, "World": 1, "Continent": 2, "Zone": 3, "Dungeon": 4, "Micro": 5, "Orphan": 6}


def parse_mapcoords(path, errors):
    """ZygorGuidesViewer MapCoords.lua's map corrections (item 746): `force_maptype` (:38) -> {uimap: (type, line)},
    `force_parent` (:112) -> {uimap: (parent, line)}.  A live `phasedmappairs` row (:125, handlephases :132) is an
    error: its parent switch depends on the player's phase, which a compiled table cannot hold."""
    types, parents = {}, {}
    for n, code in _table_rows(path, r"^\s*local\s+force_maptype\s*="):
        for m in re.finditer(r"\[\s*(\d+)\s*\]\s*=\s*Enum_(\w+)", code):
            if m.group(2) not in UIMAP_TYPE:
                errors.append(f"MapCoords.lua:{n}: unknown map type Enum_{m.group(2)}")
                continue
            types[int(m.group(1))] = (UIMAP_TYPE[m.group(2)], n)
    for n, code in _table_rows(path, r"^\s*local\s+force_parent\s*="):
        for m in re.finditer(r"\[\s*(\d+)\s*\]\s*=\s*(\d+)", code):
            parents[int(m.group(1))] = (int(m.group(2)), n)
    for n, code in _table_rows(path, r"^\s*local\s+phasedmappairs\s*="):
        if re.search(r"\[\s*\d+\s*\]\s*=", code):
            errors.append(f"MapCoords.lua:{n}: phasedmappairs row (phase-dependent parent) is not compiled: "
                          f"{code.strip()[:60]!r}")
    return types, parents


def uimap_continents(uimaps, instance_maps, types, parents):
    """ZGV.GetMapContinent (MapCoords.lua:189) for every UiMap: walk GetMapInfo's parents (:163, with the
    InstanceMapsRev / force_maptype / force_parent corrections) up to the first Dungeon, Orphan or Continent map; none
    = the map itself (`"Unknown continent"`).  `uimaps` = {uimap: (Type, ParentUiMapID)} from UiMap.db2.
    Returns {uimap: (continent, type, parent, fixes)} where `fixes` lists the corrections applied to that map."""

    def info(ui):
        if ui in instance_maps:
            typ, parent, fixes = UIMAP_TYPE["Dungeon"], instance_maps[ui][0] or 0, ["instance"]
        elif ui in uimaps:
            (typ, parent), fixes = uimaps[ui], []
        else:
            return None
        if ui in types:
            typ = types[ui][0]
            fixes.append("maptype")
        if ui in parents:
            parent = parents[ui][0]
            fixes.append("parent")
        return typ, parent, fixes

    stop = {UIMAP_TYPE["Dungeon"], UIMAP_TYPE["Orphan"], UIMAP_TYPE["Continent"]}
    out = {}
    for ui in sorted(set(uimaps) | set(instance_maps)):
        own = info(ui)
        cur, seen, cont = ui, set(), ui
        while cur and cur not in seen:
            seen.add(cur)
            got = info(cur)
            if got is None:
                break
            if got[0] in stop:
                cont = cur
                break
            cur = got[1]
        out[ui] = (cont, own[0], own[1], own[2])
    return out
