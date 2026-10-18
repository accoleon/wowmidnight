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
