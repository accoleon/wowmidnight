"""Which rows a SQL file writes, read from its text.

``file_writes(text, schema)`` returns one ``Write`` per DELETE / UPDATE / INSERT / REPLACE: the table,
the columns an UPDATE sets, and the rows as boxes. A box maps a column to the values it may hold, as a
sorted tuple of closed integer ranges or a frozenset of strings; a column the statement does not pin is
absent. ``overlaps(a, b)`` says whether two writes can hit one row: some box of each agree on every
column both pin, and they pin at least one column in common. Two UPDATEs that set different columns do
not overlap. An INSERT names every literal of its rows; two INSERTs meet on the primary key alone (``key``).

A DELETE or UPDATE without a WHERE has one empty box, which is every row of the table.

What the text does not state is not guessed: a statement whose rows come from a subquery, or whose WHERE
names no literal, has no box and overlaps nothing.
"""

import hashlib
import marshal
import multiprocessing
import os
import re
import sys
import time
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor

Write = namedtuple("Write", "verb table columns boxes key", defaults=(None,))

_TOKEN_RE = re.compile(
    r"'(?:[^'\\]|\\.|'')*'"             # string
    r'|"(?:[^"\\]|\\.|"")*"'
    r"|`[^`]*`"
    r"|--(?=[\s]|$)[^\n]*|\#[^\n]*|/\*.*?\*/"
    r"|0[xX][0-9a-fA-F]+|\d+\.\d+(?:[eE][-+]?\d+)?|\d+[eE][-+]?\d+|\.\d+|\d+"
    r"|@?\w+|:=|<=>|<=|>=|<>|!=|\|\||&&|\S",
    re.S)
_INT_TOKEN_RE = re.compile(r"(?:0[xX][0-9a-fA-F]+|\d+)\Z")
_VERBS = {"DELETE", "UPDATE", "INSERT", "REPLACE"}
_MODIFIERS = {"LOW_PRIORITY", "DELAYED", "HIGH_PRIORITY", "IGNORE", "QUICK"}


_SPLIT_RE = re.compile(
    r"'(?:[^'\\]|\\.|'')*'"
    r'|"(?:[^"\\]|\\.|"")*"'
    r"|`[^`]*`|(--(?=\s|$)[^\n]*|\#[^\n]*|/\*.*?\*/)|(;)", re.S)


def raw_statements(text):
    """The statements of a file as text, comments removed; quotes and comments do not split one."""
    parts, start = [], 0
    for match in _SPLIT_RE.finditer(text):
        if match.lastindex is None:
            continue
        parts.append(text[start:match.start()])
        start = match.end()
        if match.lastindex == 2:
            stmt = " ".join(parts).strip()
            if stmt:
                yield stmt
            parts = []
    parts.append(text[start:])
    stmt = " ".join(parts).strip()
    if stmt:
        yield stmt


def tokens_of(stmt):
    return [m.group(0) for m in _TOKEN_RE.finditer(stmt)]


def statements(text):
    """Token lists of the statements of a file."""
    return (tokens_of(stmt) for stmt in raw_statements(text))


def _name(tok):
    return tok.strip("`").lower()


def _split(tokens, sep):
    """Split at top-level ``sep`` tokens (case-insensitive)."""
    parts, cur, depth = [], [], 0
    for tok in tokens:
        if tok == "(":
            depth += 1
        elif tok == ")":
            depth -= 1
        if depth == 0 and tok.upper() == sep:
            parts.append(cur)
            cur = []
        else:
            cur.append(tok)
    parts.append(cur)
    return parts


def _value(tokens, variables):
    """The int or str a literal expression stands for, else None."""
    if len(tokens) == 1 and tokens[0][0] in "'\"":
        text = tokens[0][1:-1]
        return int(text) if re.fullmatch(r"-?\d+", text) else text.lower()
    total, sign, want = 0, 1, True
    for tok in tokens:
        if tok in "()" and len(tokens) > 1:
            continue
        if want and tok in ("-", "+"):
            sign = -sign if tok == "-" else sign
        elif want:
            if _INT_TOKEN_RE.match(tok):
                val = int(tok, 0) if tok[:2].lower() == "0x" else int(tok)
            elif tok[0] == "@" and isinstance(variables.get(tok.lower()), int):
                val = variables[tok.lower()]
            else:
                return None
            total, sign, want = total + sign * val, 1, False
        elif tok in ("-", "+"):
            sign, want = (-1 if tok == "-" else 1), True
        else:
            return None
    return None if want else total


def _as_set(values):
    ints = sorted({v for v in values if isinstance(v, int)})
    if len(ints) == len(set(values)):
        return tuple((v, v) for v in ints)
    return frozenset(str(v) for v in values)


def _meets(a, b):
    if isinstance(a, frozenset) or isinstance(b, frozenset):
        if not isinstance(a, frozenset):
            a, b = b, a
        if not isinstance(b, frozenset):
            return any(lo <= int(v) <= hi for v in a if re.fullmatch(r"-?\d+", v) for lo, hi in b)
        return not a.isdisjoint(b)
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i][1] < b[j][0]:
            i += 1
        elif b[j][1] < a[i][0]:
            j += 1
        else:
            return True
    return False


def _strip_parens(tokens):
    while len(tokens) > 1 and tokens[0] == "(" and tokens[-1] == ")":
        depth = 0
        for pos, tok in enumerate(tokens):
            depth += (tok == "(") - (tok == ")")
            if depth == 0 and pos < len(tokens) - 1:
                return tokens
        tokens = tokens[1:-1]
    return tokens


def _columns(tokens):
    """The column names of ``a``, ``t.a`` or ``(a, b)``, else None."""
    names = []
    for part in _split(_strip_parens(tokens), ","):
        if len(part) == 3 and part[1] == ".":
            part = part[2:]
        if len(part) != 1 or not re.match(r"`[^`]+`\Z|[A-Za-z_]\w*\Z", part[0]):
            return None
        names.append(_name(part[0]))
    return names


def _condition(tokens, variables):
    """Boxes of one AND-term, or None when it pins nothing readable."""
    tokens = _strip_parens(tokens)
    upper = [t.upper() for t in tokens]
    depth, at = 0, None
    for pos, tok in enumerate(upper):
        if tok == "(":
            depth += 1
        elif tok == ")":
            depth -= 1
        elif depth == 0 and tok in ("=", "IN", "BETWEEN", "NOT", "LIKE", "<", ">", "<=", ">=", "<>",
                                    "!=", "IS", "&", "REGEXP", "<=>"):
            at = pos
            break
    if at is None:
        return None
    cols, rest = _columns(tokens[:at]), tokens[at + 1:]
    if not cols:
        return None
    if upper[at] == "=" and len(cols) == 1:
        val = _value(rest, variables)
        return None if val is None else [{cols[0]: _as_set([val])}]
    if upper[at] == "BETWEEN" and len(cols) == 1:
        ends = [_value(part, variables) for part in _split(rest, "AND")]
        if len(ends) == 2 and all(isinstance(v, int) for v in ends):
            return [{cols[0]: ((ends[0], ends[1]),)}]
        return None
    if upper[at] == "IN" and rest[:1] == ["("]:
        parts = _split(_strip_parens(rest), ",")
        if len(cols) == 1:
            vals = [_value(part, variables) for part in parts]
            return None if None in vals else [{cols[0]: _as_set(vals)}]
        boxes = []
        for part in parts:
            vals = [_value(v, variables) for v in _split(_strip_parens(part), ",")]
            if None in vals or len(vals) != len(cols):
                return None
            boxes.append({c: _as_set([v]) for c, v in zip(cols, vals)})
        return boxes
    return None


def _and_terms(tokens):
    """Top-level AND terms; the AND of a BETWEEN stays inside its term."""
    terms, cur, depth, between = [], [], 0, False
    for tok in tokens:
        up = tok.upper()
        if tok == "(":
            depth += 1
        elif tok == ")":
            depth -= 1
        if depth == 0 and up == "BETWEEN":
            between = True
        if depth == 0 and up in ("AND", "&&"):
            if between:
                between = False
            else:
                terms.append(cur)
                cur = []
                continue
        cur.append(tok)
    terms.append(cur)
    return terms


def where_boxes(tokens, variables):
    tokens = _strip_parens(tokens)
    branches = _split(tokens, "OR")
    if len(branches) > 1:
        return [box for branch in branches for box in where_boxes(branch, variables)]
    boxes = [{}]
    for term in _and_terms(tokens):
        inner = _strip_parens(term)
        if len(_split(inner, "OR")) > 1 or (inner is not term and len(_and_terms(inner)) > 1):
            got = where_boxes(inner, variables)
        else:
            got = _condition(term, variables)
        if not got:
            continue
        if len(boxes) * len(got) > 20000:
            continue
        boxes = [dict(b, **g) for b in boxes for g in got]
    return [b for b in boxes if b]


def _until(tokens, stops):
    depth = 0
    for pos, tok in enumerate(tokens):
        if tok == "(":
            depth += 1
        elif tok == ")":
            depth -= 1
        elif depth == 0 and tok.upper() in stops:
            return pos
    return len(tokens)


def _table(tokens):
    """(table, tokens after it) with an optional database prefix."""
    if len(tokens) >= 3 and tokens[1] == ".":
        return _name(tokens[2]), tokens[3:]
    return (_name(tokens[0]), tokens[1:]) if tokens else (None, [])


def _insert(tokens, schema, variables):
    table, rest = _table(tokens)
    cols = None
    if rest[:1] == ["("]:
        depth = 0
        for pos, tok in enumerate(rest):
            depth += (tok == "(") - (tok == ")")
            if depth == 0:
                cols, rest = _columns(rest[:pos + 1]), rest[pos + 1:]
                break
    info = schema.get(table, {})
    if cols is None:
        cols = info.get("columns")
    key = info.get("key")
    if not rest or rest[0].upper() not in ("VALUES", "VALUE"):
        return table, [], None
    if not cols:
        return table, [], None
    # A table without a primary key holds two rows that differ in any column; without a schema the first
    # column stands for the key.
    key = frozenset(key or (cols if info else cols[:1]))
    boxes = []
    tail = rest[1:]
    tail = tail[:_until(tail, ("ON", "AS"))]
    for part in _split(tail, ","):
        vals = _split(part[1:-1], ",")
        box = {}
        for col, expr in zip(cols, vals):
            val = _value(expr, variables)
            if val is not None:
                box[col] = _as_set([val])
        if box:
            boxes.append(box)
    return table, boxes, key


def file_writes(text, schema=None, table=None):
    """The ``Write`` list of a file, or of its statements that name ``table``.

    ``schema``: {table: {"columns": [...], "key": [...]}}.
    """
    schema = schema or {}
    variables, out = {}, []
    for stmt in raw_statements(text):
        if table and table not in stmt[:400].lower() and stmt[:3].upper() != "SET":
            continue
        toks = tokens_of(stmt)
        head = toks[0].upper()
        if head == "SET" and len(toks) > 3 and toks[1][0] == "@":
            for part in _split(toks[1:], ","):
                if len(part) > 2 and part[1] in ("=", ":="):
                    variables[part[0].lower()] = _value(part[2:], variables)
            continue
        if head not in _VERBS:
            continue
        toks = toks[1:]
        while toks and toks[0].upper() in _MODIFIERS:
            toks = toks[1:]
        if head in ("INSERT", "REPLACE"):
            if toks and toks[0].upper() == "INTO":
                toks = toks[1:]
            if not toks:
                continue
            target, boxes, key = _insert(toks, schema, variables)
            out.append(Write(head, target, None, boxes, key))
            continue
        if head == "DELETE":
            if not toks or toks[0].upper() != "FROM":
                continue
            target, rest = _table(toks[1:])
            columns = None
        else:
            target, rest = _table(toks)
            at = _until(rest, ("SET",))
            if any(t.upper() == "JOIN" or t == "," for t in rest[:at]):
                continue
            rest = rest[at + 1:]
            sets = _split(rest[:_until(rest, ("WHERE", "ORDER", "LIMIT"))], ",")
            columns = frozenset(c for part in sets
                                for c in (_columns(part[:_until(part, ("=",))]) or ()))
        at = _until(rest, ("WHERE",))
        if any(t.upper() == "JOIN" for t in rest[:at]):
            continue
        if at == len(rest):
            out.append(Write(head, target, columns, [{}]))
            continue
        clause = rest[at + 1:]
        clause = clause[:_until(clause, ("ORDER", "LIMIT"))]
        out.append(Write(head, target, columns, where_boxes(clause, variables)))
    return _merged(out)


def _merged(writes):
    """The writes of one kind (verb, table, columns) as one; those without a box stay as they are."""
    kinds, out = {}, []
    for w in writes:
        kind = (w.verb, w.table, w.columns, w.key)
        if not w.boxes:
            out.append(w)
        elif kind in kinds:
            kinds[kind].extend(w.boxes)
        else:
            kinds[kind] = list(w.boxes)
            out.append(w._replace(boxes=kinds[kind]))
    return out


def _points(values):
    """The integers a value set holds when it is a short list of single values, else None."""
    if isinstance(values, tuple) and len(values) <= 2000 and all(lo == hi for lo, hi in values):
        return [lo for lo, _ in values]
    return None


class _Rows:
    """The boxes of many writes of one table, found by the value of any column."""

    def __init__(self):
        self.entries = []       # (owner, write, box)
        self._by_column = {}

    def add(self, owner, write):
        self.entries.extend((owner, write, box) for box in write.boxes)

    def _column(self, col):
        if col not in self._by_column:
            points, others = {}, []
            for entry in self.entries:
                vals = _points(entry[2].get(col))
                if vals is None:
                    others.append(entry)
                else:
                    for val in vals:
                        points.setdefault(val, []).append(entry)
            self._by_column[col] = (points, others)
        return self._by_column[col]

    def meeting(self, write):
        """The owners of a box that one of the write's boxes can meet."""
        found = set()
        for box in write.boxes:
            best, size = None, None
            for col, values in box.items():
                vals = _points(values)
                if vals is None or (write.key and col not in write.key):
                    continue
                points, others = self._column(col)
                total = len(others) + sum(len(points.get(v, ())) for v in vals)
                if size is None or total < size:
                    best, size = (points, others, vals), total
            if best is None:
                groups = (self.entries,)
            else:
                groups = [best[0].get(v, ()) for v in best[2]] + [best[1]]
            for group in groups:
                for owner, other, theirs in group:
                    if owner in found:
                        continue
                    if write.columns is not None and other.columns is not None \
                            and not write.columns & other.columns:
                        continue
                    if _boxes_meet(box, theirs, write.key if write.key and other.key else None):
                        found.add(owner)
        return found


def _boxes_meet(a, b, key=None):
    common = a.keys() & b.keys()
    if key:
        common &= key
    if not a or not b:
        return True
    return bool(common) and all(_meets(a[c], b[c]) for c in common)


def overlaps(a, b):
    """Can the two writes hit one row (and, for two UPDATEs, one column of it)?"""
    if a.table != b.table or not a.boxes or not b.boxes:
        return False
    if len(a.boxes) > len(b.boxes):
        a, b = b, a
    rows = _Rows()
    rows.add(None, b)
    return bool(rows.meeting(a))


class RowIndex:
    """The rows many files write: ``add`` each file once, then ask which files share a row with some writes."""

    def __init__(self):
        self._tables = {}

    def add(self, owner, writes):
        for w in writes:
            self._tables.setdefault(w.table, _Rows()).add(owner, w)

    def sharing(self, writes):
        """{owner: tables} of the files that write a row the given writes hit."""
        out = {}
        for w in writes:
            if w.table in self._tables:
                for owner in self._tables[w.table].meeting(w):
                    out.setdefault(owner, set()).add(w.table)
        return out


def shared_tables(writes_a, writes_b):
    """The tables in which some write of one file overlaps some write of the other."""
    index = RowIndex()
    index.add(None, writes_b)
    return sorted(index.sharing(writes_a).get(None, ()))


class ParsedStore:
    """``file_writes`` results on disk, one entry per file content, so that a file is parsed once.

    The key is the content and this module's source. An INSERT is read with its table's columns and key, so an
    entry also holds the schema of the tables it inserts into and counts only while those are the same. The writes
    are kept per table: a caller decodes the tables it asks for. An entry that cannot be read is parsed again, a
    folder that cannot be written stores nothing.
    """

    KEEP_S = 14 * 86400
    WORKERS = 8
    PARALLEL_BYTES = 2_000_000      # below this a second process costs more than it saves

    def __init__(self, folder):
        self.folder = folder
        with open(os.path.realpath(__file__), "rb") as fh:
            self._salt = hashlib.sha1(fh.read() + sys.implementation.cache_tag.encode()).digest()

    def _path(self, text):
        digest = hashlib.sha1(self._salt + text.encode("utf-8", "surrogatepass")).hexdigest()
        return os.path.join(self.folder, digest + ".marshal")

    def get(self, text, schema):
        """{table: encoded writes} of a stored text, or None."""
        path = self._path(text)
        try:
            with open(path, "rb") as fh:
                used, tables = marshal.load(fh)
            if any(schema.get(table) != info for table, info in used.items()):
                return None
            if time.time() - os.stat(path).st_mtime > 86400:
                os.utime(path)
            return tables
        except (OSError, EOFError, ValueError, TypeError):
            return None

    def parse(self, text, schema):
        """Parse a text, store it, and return {table: encoded writes}."""
        by_table, used = {}, {}
        for w in file_writes(text, schema):
            by_table.setdefault(w.table, []).append(tuple(w))
            if w.verb in ("INSERT", "REPLACE"):
                used[w.table] = schema.get(w.table)
        tables = {table: marshal.dumps(writes) for table, writes in by_table.items()}
        path = self._path(text)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(tmp, "wb") as fh:
                marshal.dump((used, tables), fh)
            os.replace(tmp, path)
        except OSError:
            pass
        return tables

    def parse_all(self, texts, schema):
        """``parse`` of many texts, side by side when they are large."""
        if len(texts) < 2 or sum(map(len, texts)) < self.PARALLEL_BYTES:
            out = [self.parse(text, schema) for text in texts]
            if out:
                self.prune()
            return out
        order = sorted(range(len(texts)), key=lambda i: -len(texts[i]))
        out = [None] * len(texts)
        with ProcessPoolExecutor(min(self.WORKERS, os.cpu_count() or 1, len(texts)),
                                 multiprocessing.get_context("fork"),
                                 initializer=_worker, initargs=(self, schema)) as pool:
            for i, tables in zip(order, pool.map(_worker_parse, [texts[i] for i in order])):
                out[i] = tables
        self.prune()
        return out

    def prune(self):
        """Delete the entries no check has read for KEEP_S."""
        try:
            for entry in os.scandir(self.folder):
                if time.time() - entry.stat().st_mtime > self.KEEP_S:
                    os.unlink(entry.path)
        except OSError:
            pass

    @staticmethod
    def decode(encoded):
        return [Write(*fields) for fields in marshal.loads(encoded)]


_worker_state = None


def _worker(store, schema):
    global _worker_state
    _worker_state = store, schema


def _worker_parse(text):
    store, schema = _worker_state
    return store.parse(text, schema)
