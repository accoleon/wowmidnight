#!/usr/bin/env python3
"""Compile `bot_rotations_dsl/**/*.dsl` into the `bot_rotation_strategies` rows (SQL).

The DSL is the **source** of a strategy (roadmap item 264): one file per `(strategy, spec)`,
`bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl`, whose header directives are that row's own
policy columns and whose rules are its `rotation` text. This tool is the *build step*: it loads
every file, validates it against the executable grammar (`tools/rotation-dsl/dslcheck.py`)
and against its own name, and emits the SQL that adds or updates the rows.

    compile_dsl.py [--dir bot_rotations_dsl]
                   [--out build/rotation/bot_rotation_strategies.sql]
                   [--write] [--check] [--quiet]

It **reports by default and writes nothing**; `--write` writes `--out`; `--check` compiles to a
temporary file, diffs it against `--out` when that file exists, and re-reads the emitted SQL to
verify it. It **refuses loudly**: one file the grammar rejects, one file whose name disagrees
with its directives, or two files claiming one `(strategy, spec)` refuses the *whole* run (exit
1, nothing written, every problem printed as `file:line: what` + the fix).

What it deliberately does **not** do: it never opens a MySQL connection (the SQL is the delivery
mechanism, the updater applies it), and it never decides which strategy a bot plays - that is
`BotRotationMgr`'s resolution (exact `(name, spec)`, else `(name, 0)`, else refuse).

The row's columns, in the DDL's order (and the engine's SELECT, `CHAR_SEL_BOT_ROTATION_STRATEGIES`):

    name, spec_id, comment, threat_ceiling, threat_ceiling_aoe, hold_tank_swing,
    wait_for_attack_ms, out_of_melee_rotation, posture, posture_from, ready, rotation

`ready` (item 669) is the spec's ready_for_combat condition: the file's own `ready <condition>`
line, else the one line of `_shared/ready.dsl`. It is never NULL.

An absent directive means the column's NULL where the column is NULL-able (NULL = "inherit
`Bot.Assist.*`"), else the column's own DEFAULT 0 - never a guess. `comment` is NOT NULL, so an
absent `comment` is the empty string.
"""

from __future__ import annotations

import difflib
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pycommon import atomic_write, parser, repo_root, sql_literal  # noqa: E402

import dslcheck  # noqa: E402  (the executable grammar - the DSL's specification)

_REPO = str(repo_root())

TABLE = "bot_rotation_strategies"

# Item 810: the target layer's mapping rows - (strategy, spec, situation) -> a block of
# `_targeting/` - emitted beside the rotation rows from the same files.
TARGET_TABLE = "bot_target_strategies"
TARGET_COLUMNS = ("strategy", "spec_id", "situation", "block", "rules")
_TARGETING_DIR = "_targeting"

# The columns of one row, in the DDL's order.
COLUMNS = ("name", "spec_id", "comment", "threat_ceiling", "threat_ceiling_aoe",
           "hold_tank_swing", "wait_for_attack_ms", "out_of_melee_rotation", "posture", "posture_from", "ready", "rotation")

# An absent directive -> NULL: the column is NULL-able and NULL means "inherit `Bot.Assist.*`".
NULL_WHEN_ABSENT = ("threat_ceiling", "threat_ceiling_aoe", "wait_for_attack_ms", "posture", "posture_from")
# An absent directive -> the column's own DEFAULT 0 (these columns are NOT NULL).
ZERO_WHEN_ABSENT = ("hold_tank_swing", "out_of_melee_rotation")
# The DDL's widths, so a row the server cannot store is refused here and not when it is applied.
MAX_LEN = {"name": 32, "comment": 255}
SPEC_MAX = 0xFFFFFFFF

_FILENAME_RE = re.compile(r"^(\d+)_(.+)\.dsl$")

# Roadmap item 471: `include _shared/<name>.dsl` splices a shared block (bare rules, no header,
# no nested include) into the row at that line. The splice happens here, so the SQL row carries the
# expanded rules and the engine never learns the directive. A directory whose name starts with `_`
# holds shared blocks, never a strategy, so the walk skips it.
_INCLUDE_RE = re.compile(r"^\s*include\s+(\S+)\s*$")
_SHARED_PREFIX = "_"
# Item 669: `_shared/ready.dsl` is the default `ready` condition - one `ready <condition>` line plus
# comments. It is read directly by this compiler, never spliced: `include` refuses it.
_READY_FILE = os.path.join(_SHARED_PREFIX + "shared", "ready.dsl")

_GRAMMAR_FIX = ("fix: correct the rule; the grammar is tools/rotation-dsl/README.md "
                "(dslcheck.py is the executable reference)")
_ABSENT_FIX = "fix: add the directive to the header, or drop the line if it was not meant"


def _rel(path):
    """A path as a reviewer reads it, for messages - relative to cwd when it is below it."""
    rel = os.path.relpath(path)
    return path if rel.startswith(os.pardir) else rel


def _repo_rel(path):
    """A path in the emitted SQL - relative to the repo root, so the file does not depend on
    the cwd the compiler happened to be run from (`--check` must not see a spurious diff)."""
    rel = os.path.relpath(path, _REPO)
    return path if rel.startswith(os.pardir) else rel


def _directive_line(text, name):
    """The 1-based line of the header's `name` directive, or 0 when the file has none."""
    header = True
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        token = line.split(None, 1)[0]
        if token == name:
            return lineno
        if header and token not in dslcheck.DIRECTIVES:
            header = False       # the header ended; a later directive does not count
    return 0


def _rotation_lines(text):
    """The rotation: the file's lines minus the header directives, blanks dropped, stripped.

    Comments are **kept** in the rotation - its reader (`BotRotationDsl`, roadmap item 267) treats
    `#` as a comment and requires every other non-blank line to parse - so a tuner's note next
    to a rule survives into the DB row instead of being dropped by the build step.
    """
    out, header = [], True
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if header and line.split(None, 1)[0] in dslcheck.DIRECTIVES:
            continue
        if not line.startswith("#"):
            header = False
        out.append(line)
    return out


class _Problems(list):
    """Every refusal of one run, each `(path, lineno, line, message)`."""

    def add(self, path, lineno, line, message):
        self.append((path, lineno, line, message))

    def print(self):
        for path, lineno, line, message in self:
            where = f"{_rel(path)}:{lineno}" if lineno else _rel(path)
            print(f"{where}: {message}")
            if line:
                print(f"    {line}")


def _include_block(srcdir, path, lineno, line, rel, mine):
    """The rule lines of one shared block (comments kept), or None with a refusal in `mine`."""
    target = os.path.normpath(os.path.join(srcdir, rel))
    if (not rel.startswith(_SHARED_PREFIX) or os.path.dirname(target) == srcdir
            or not target.startswith(srcdir + os.sep) or not target.endswith(".dsl")):
        mine.add(path, lineno, line, f"include must name a .dsl under a `{_SHARED_PREFIX}*/` "
                 f"directory of {_rel(srcdir)}/ (fix: e.g. `include _shared/recovery.dsl`)")
        return None
    if os.path.normpath(rel) == _READY_FILE:
        mine.add(path, lineno, line, f"{rel} is the default `ready` condition, read by the compiler "
                 "and never included (fix: drop the include; a file's own `ready <condition>` line "
                 "overrides it)")
        return None
    if not os.path.isfile(target):
        mine.add(path, lineno, line, f"no such shared block: {_rel(target)} (fix: create it or "
                 f"correct the path)")
        return None
    with open(target, encoding="utf-8") as fh:
        shared = fh.read()
    block = []
    for n, raw in enumerate(shared.splitlines(), 1):
        stripped = raw.strip()
        if not stripped:
            continue
        if _INCLUDE_RE.match(stripped) or stripped.split(None, 1)[0] in dslcheck.DIRECTIVES:
            mine.add(target, n, stripped, "a shared block holds rules only - no directive, no "
                     "nested include (fix: move it to the including file)")
            continue
        block.append(stripped)
    for _n, bad, error in dslcheck.parse("\n".join(block)):
        mine.add(target, 0, bad, f"{error} (in the shared block; {_GRAMMAR_FIX})")
    return block


def _load_ready_default(srcdir, problems):
    """`_shared/ready.dsl` -> the default `ready` condition, or None with refusals in `problems`.

    The file holds exactly one `ready <condition>` line plus comments - nothing else.
    """
    path = os.path.join(srcdir, _READY_FILE)
    if not os.path.isfile(path):
        problems.add(path, 0, "", f"missing {_READY_FILE}: the default `ready` condition for every "
                     "file without its own (fix: create it with one `ready <condition>` line)")
        return None
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    mine, found = _Problems(), []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.split(None, 1)[0] != "ready":
            mine.add(path, lineno, line, "this file holds one `ready <condition>` line and "
                     "comments only")
            continue
        found.append((lineno, line))
    if len(found) != 1:
        mine.add(path, 0, "", f"expected exactly one `ready` line, found {len(found)}")
    for lineno, line in found[:1]:
        error = dslcheck.condition_error(line.split(None, 1)[1].strip() if " " in line else "")
        if error:
            mine.add(path, lineno, line, f"ready {error} ({_GRAMMAR_FIX})")
    problems.extend(mine)
    if mine:
        return None
    return found[0][1].split(None, 1)[1].strip()


def _load_blocks(srcdir, problems):
    """`_targeting/<block>.dsl` -> {block: {"path", "rules", "text"}} (item 810).

    A block holds target-block rules only - no directive, no include - and every rule must parse
    as one (`engage` / `rest` / `noop`): the engine refuses a block all-or-nothing, so this does too.
    """
    blocks = {}
    directory = os.path.join(srcdir, _TARGETING_DIR)
    if not os.path.isdir(directory):
        return blocks
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".dsl"):
            continue
        path = os.path.join(directory, name)
        block = name[:-len(".dsl")]
        mine = _Problems()
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if not re.fullmatch(r"[a-z0-9_]{1,64}", block):
            mine.add(path, 1, name, "a block's file name is its name: [a-z0-9_]{1,64}.dsl")
        lines = []
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line:
                continue
            token = line.split(None, 1)[0]
            if token in dslcheck.DIRECTIVES or _INCLUDE_RE.match(raw):
                mine.add(path, lineno, line, "a target block holds rules only - no directive, no "
                         "include (fix: map it from a strategy file with `target <situation> <block>`)")
                continue
            lines.append(line)
        for lineno, bad, error in dslcheck.parse(text, targeting=True):
            mine.add(path, lineno, bad, f"{error} ({_GRAMMAR_FIX})")
        rules = [line for line in lines if not line.startswith("#")]
        if not rules:
            mine.add(path, 1, name, "a target block needs at least one rule")
        problems.extend(mine)
        if not mine:
            blocks[block] = {"path": path, "rules": rules, "text": "\n".join(lines)}
    return blocks


def _load_file(path, problems, srcdir, default_ready=None):
    """One `.dsl` file -> a row, or its refusals appended to `problems` (never a partial row).

    The file's own refusals are collected separately: an earlier file's problem must not stop
    this one from being checked (a duplicate pair after a broken file is still a duplicate).
    """
    mine = _Problems()
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    # An `include` line becomes a same-line comment marker before the grammar sees the file, so
    # every refusal keeps its own line number; the block is spliced in after the marker below.
    includes, lines = {}, text.splitlines()
    for i, raw in enumerate(lines):
        match = _INCLUDE_RE.match(raw)
        if match:
            marker = f"# include {match.group(1)}"
            includes[marker] = _include_block(srcdir, path, i + 1, raw.strip(), match.group(1), mine)
            lines[i] = marker
    text = "\n".join(lines) + "\n"

    directives, errors = dslcheck.parse_document(text)
    for lineno, line, error in errors:
        # `dslcheck` reports a missing required directive with lineno 0 (there is no line to
        # point at); the header is the file's start, so that is where the fix goes.
        mine.add(path, lineno or 1, line, f"{error} ({_ABSENT_FIX if not lineno else _GRAMMAR_FIX})")
    if errors:
        problems.extend(mine)
        return None

    strategy, spec = directives["strategy"], directives["spec"]
    directory = os.path.basename(os.path.dirname(path))
    filename = os.path.basename(path)

    if strategy != directory:
        mine.add(path, _directive_line(text, "strategy"), f"strategy {strategy}",
                 f"directory {directory!r} disagrees with `strategy {strategy}` - the name is "
                 f"what a reviewer reads (fix: move the file under {strategy}/ or change the "
                 f"directive to `strategy {directory}`)")

    match = _FILENAME_RE.match(filename)
    if not match:
        mine.add(path, _directive_line(text, "spec"), f"spec {spec}",
                 f"filename {filename!r} is not <spec>_<slug>.dsl; the leading number must be "
                 f"the `spec` directive (fix: rename it, e.g. {spec}_<slug>.dsl)")
    else:
        file_spec, slug = int(match.group(1)), match.group(2)
        if file_spec != spec:
            mine.add(path, _directive_line(text, "spec"), f"spec {spec}",
                     f"filename says spec {file_spec} but the file says `spec {spec}` (fix: "
                     f"rename it to {spec}_{slug}.dsl, or change the directive to "
                     f"`spec {file_spec}`)")
        if not slug or slug in (".", ".."):
            mine.add(path, _directive_line(text, "spec"), f"spec {spec}",
                     f"filename {filename!r} has an empty slug after the spec (fix: name it "
                     f"{spec}_<what the row is for>.dsl)")

    if spec < 0 or spec > SPEC_MAX:
        mine.add(path, _directive_line(text, "spec"), f"spec {spec}",
                 f"spec must fit `int unsigned` (0..{SPEC_MAX}); 0 is the strategy's \"any\" row")

    comment = directives.get("comment", "")
    for column, value in (("name", strategy), ("comment", comment)):
        if len(value) > MAX_LEN[column]:
            mine.add(path, _directive_line(text,
                                           column if column in dslcheck.DIRECTIVES else "strategy"),
                     f"{column} {value}", f"{column} is {len(value)} characters, the column is "
                     f"varchar({MAX_LEN[column]}) (fix: shorten it)")

    rotation = []
    for line in _rotation_lines(text):
        rotation.append(line)
        rotation.extend(includes.get(line) or ())
    rules = [line for line in rotation if not line.startswith("#")]
    problems.extend(mine)
    if mine:
        return None

    values = []
    for column in COLUMNS:
        if column == "name":
            values.append(strategy)
        elif column == "spec_id":
            values.append(spec)
        elif column == "comment":
            values.append(comment)
        elif column == "rotation":
            values.append("\n".join(rotation))
        elif column == "ready":
            values.append(directives.get("ready", default_ready))
        elif column in directives:
            values.append(directives[column])
        elif column in NULL_WHEN_ABSENT:
            values.append(None)
        else:
            assert column in ZERO_WHEN_ABSENT, column
            values.append(0)

    targets = sorted((situation, block, lineno)
                     for situation, (lineno, block) in directives.get("target", {}).items())
    return {"path": path, "name": strategy, "spec": spec, "rules": rules,
            "rotation": "\n".join(rotation), "values": values, "targets": targets}


def _insert_statement(values, table=TABLE, columns=COLUMNS):
    names = ", ".join(f"`{c}`" for c in columns)
    literals = ", ".join(sql_literal(v, mode="mysql") for v in values)
    return f"INSERT INTO `{table}`\n  ({names}) VALUES\n({literals});"


def _target_values(row, blocks):
    """The `bot_target_strategies` rows one strategy file maps (item 810), in situation order."""
    return [[row["name"], row["spec"], situation, block, blocks[block]["text"]]
            for situation, block, _lineno in row["targets"]]


def render(rows, srcdir, blocks=None):
    """The whole SQL text - deterministic: sorted by (name, spec_id), no timestamps."""
    out = [
        "-- Generated by tools/rotation-dsl/compile_dsl.py from "
        f"{_repo_rel(srcdir).rstrip('/')}/ - do not edit this file; edit the .dsl and recompile.",
        "-- One DELETE + INSERT per (name, spec_id), ordered by (name, spec_id): "
        f"{len(rows)} row(s).",
        "-- A rotation keeps the file's comments: its reader treats `#` as a comment, so a note "
        "next to a rule survives in the DB.",
        "SET NAMES utf8mb4;",
    ]
    for row in rows:
        out.append("")
        out.append(f"-- {_repo_rel(row['path'])} ({len(row['rules'])} rules)")
        out.append(f"DELETE FROM `{TABLE}` WHERE `name` = {sql_literal(row['name'], mode='mysql')} "
                   f"AND `spec_id` = {row['spec']};")
        out.append(_insert_statement(row["values"]))
        # Item 810: the file's target mappings - every row of (name, spec) is replaced, so a
        # mapping dropped from the file is dropped from the table too.
        out.append(f"DELETE FROM `{TARGET_TABLE}` WHERE `strategy` = {sql_literal(row['name'], mode='mysql')} "
                   f"AND `spec_id` = {row['spec']};")
        for values in _target_values(row, blocks or {}):
            out.append(_insert_statement(values, TARGET_TABLE, TARGET_COLUMNS))
    return "\n".join(out) + "\n"


def _parse_insert_values(statement):
    """The emitted INSERT -> its VALUES as Python values: a genuine re-read of the SQL text.

    Inverse of the `mysql`-mode literal this tool emits; anything it cannot read raises ValueError,
    which `--check` turns into a refusal rather than a green verdict.
    """
    i = statement.index("VALUES")
    i = statement.index("(", i) + 1
    values, n = [], len(statement)
    while True:
        while i < n and statement[i] in " \n\t,":
            i += 1
        if i >= n or statement[i] == ")":
            break
        if statement[i] == "'":
            i += 1
            buf = []
            while i < n and statement[i] != "'":
                if statement[i] == "\\":
                    if i + 1 >= n:
                        raise ValueError("dangling backslash in a string literal")
                    escape = statement[i + 1]
                    buf.append({"n": "\n", "r": "\r", "t": "\t", "0": "\0",
                                "\\": "\\", "'": "'"}.get(escape, escape))
                    i += 2
                else:
                    buf.append(statement[i])
                    i += 1
            if i >= n:
                raise ValueError("unterminated string literal")
            i += 1
            values.append("".join(buf))
        else:
            j = i
            while j < n and statement[j] not in ",)":
                j += 1
            token = statement[i:j].strip()
            if token == "NULL":
                values.append(None)
            elif re.fullmatch(r"-?\d+", token):
                values.append(int(token))
            else:
                raise ValueError(f"unreadable value {token!r}")
            i = j
    return values


def self_check(rows, sql, blocks=None):
    """Verify the emitted text on its own - no MySQL, no `--out` needed.

    Three things the diff against `--out` cannot see: the rows do not collide, every emitted
    rotation re-parses under the grammar, and the SQL round-trips (the literals read back equal
    the file's own rules, character for character).
    """
    problems = []
    seen = {}
    for row in rows:
        key = (row["name"], row["spec"])
        if key in seen:
            problems.append(f"row {key} emitted twice ({_rel(seen[key])} and {_rel(row['path'])})")
        seen[key] = row["path"]

    # The statements are taken from the rendered text (each row's INSERT is its three lines:
    # `INSERT INTO` + the column list + the values), not re-rendered from the row dicts - the
    # check reads the artifact, which is what the server will be handed.
    lines = sql.splitlines()
    statements = ["\n".join(lines[i:i + 3]) for i, line in enumerate(lines)
                  if line.startswith(f"INSERT INTO `{TABLE}`")]
    targets = ["\n".join(lines[i:i + 3]) for i, line in enumerate(lines)
               if line.startswith(f"INSERT INTO `{TARGET_TABLE}`")]
    expected = [values for row in rows for values in _target_values(row, blocks or {})]
    if len(targets) != len(expected):
        problems.append(f"the rendered SQL carries {len(targets)} {TARGET_TABLE} INSERT(s) for "
                        f"{len(expected)} mapping(s)")
    for want, statement in zip(expected, targets):
        try:
            got = _parse_insert_values(statement)
        except ValueError as exc:
            problems.append(f"{TARGET_TABLE} {want[:3]}: the emitted INSERT does not read back: {exc}")
            continue
        if got != want:
            problems.append(f"{TARGET_TABLE} {want[:3]}: the emitted INSERT reads back as {got!r}")
            continue
        for lineno, line, error in dslcheck.parse(got[-1], targeting=True):
            problems.append(f"{TARGET_TABLE} {want[:3]}: block line {lineno} does not parse: {error}")
    if len(statements) != len(rows):
        problems.append(f"the rendered SQL carries {len(statements)} INSERT statement(s) "
                        f"for {len(rows)} row(s)")

    for row, statement in zip(rows, statements):
        try:
            values = _parse_insert_values(statement)
        except ValueError as exc:
            problems.append(f"{_rel(row['path'])}: the emitted INSERT does not read back: {exc}")
            continue
        if values != row["values"]:
            problems.append(f"{_rel(row['path'])}: the emitted INSERT reads back as {values!r}, "
                            f"not {row['values']!r}")
            continue
        ready = values[COLUMNS.index("ready")]
        error = "is empty" if not ready else dslcheck.condition_error(ready)
        if error:
            problems.append(f"{_rel(row['path'])}: the row's ready value {ready!r} {error}")
        rotation = values[-1]
        readback = [line for line in rotation.splitlines()
                    if line.strip() and not line.strip().startswith("#")]
        if readback != row["rules"]:
            problems.append(f"{_rel(row['path'])}: rotation readback {readback!r} != the file's "
                            f"rules {row['rules']!r}")
        bad = dslcheck.parse(rotation)
        for lineno, line, error in bad:
            problems.append(f"{_rel(row['path'])}: rotation line {lineno} does not parse: {error}")
    return problems


def main(argv=None):
    ap = parser(
        prog="compile_dsl.py",
        description="Compile bot_rotations_dsl/**/*.dsl into bot_rotation_strategies rows (SQL). "
                    "Reports by default; --write writes, --check diffs.")
    ap.add_argument("--dir", default=os.path.join(_REPO, "bot_rotations_dsl"),
                    help="the DSL tree (default: <repo>/bot_rotations_dsl)")
    ap.add_argument("--out", default=os.path.join(_REPO, "build", "rotation",
                                                  "bot_rotation_strategies.sql"),
                    help="the SQL to write/diff (default: build/rotation/"
                         "bot_rotation_strategies.sql)")
    ap.add_argument("--write", action="store_true", help="write --out (default: report only)")
    ap.add_argument("--check", action="store_true",
                    help="compile to a temp file and diff it against --out; non-zero on any "
                         "difference, and re-read the emitted SQL (no MySQL)")
    ap.add_argument("--quiet", action="store_true", help="only refuse/diff output, one summary line")
    args = ap.parse_args(argv)

    if args.check and args.write:
        sys.exit("--check never writes --out; drop --write (or run --write, then --check)")

    srcdir = os.path.abspath(args.dir)
    if not os.path.isdir(srcdir):
        sys.exit(f"no such directory: {_rel(srcdir)} (the DSL tree is bot_rotations_dsl/)")

    problems = _Problems()
    paths = sorted(os.path.join(root, name)
                   for root, _dirs, files in os.walk(srcdir)
                   if not os.path.relpath(root, srcdir).startswith(_SHARED_PREFIX)
                   for name in files if name.endswith(".dsl"))
    if not paths:
        sys.exit(f"no .dsl files under {_rel(srcdir)}/ - nothing to compile")

    blocks = _load_blocks(srcdir, problems)
    default_ready = _load_ready_default(srcdir, problems)
    rows, seen = [], {}
    for path in paths:
        row = _load_file(path, problems, srcdir, default_ready)
        if row is None:
            continue
        key = (row["name"], row["spec"])
        if key in seen:
            problems.add(path, _directive_line(open(path, encoding="utf-8").read(), "spec"),
                         f"spec {row['spec']}",
                         f"row ({row['name']}, {row['spec']}) is already claimed by "
                         f"{_rel(seen[key])} (fix: one file per (strategy, spec) - delete one of "
                         f"them, or give this one a different spec)")
            continue
        seen[key] = path
        for situation, block, lineno in row["targets"]:
            if block not in blocks:
                problems.add(path, lineno, f"target {situation} {block}",
                             f"no block {block!r} in {_TARGETING_DIR}/ (fix: add "
                             f"{_TARGETING_DIR}/{block}.dsl or map an existing block: "
                             f"{sorted(blocks)})")
        rows.append(row)

    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written, "
              f"{len(rows)} row(s) would have been emitted")
        return 1

    rows.sort(key=lambda row: (row["name"], row["spec"]))
    sql = render(rows, srcdir, blocks)
    check_problems = self_check(rows, sql, blocks) if args.check else []
    if check_problems:
        for problem in check_problems:
            print(f"check: {problem}")
        return 1

    out = os.path.abspath(args.out)
    if not args.quiet:
        print(f"dir   : {_rel(srcdir)}/")
        for row in rows:
            print(f"  {row['name']} {row['spec']}: {len(row['rules'])} rules  "
                  f"{_rel(row['path'])}"
                  + "".join(f"  target {situation}={block}" for situation, block, _n in row["targets"]))
        for name, block in sorted(blocks.items()):
            print(f"  block {name}: {len(block['rules'])} rules  {_rel(block['path'])}")
        empty = [row for row in rows if not row["rules"]]
        if empty:
            # Not a refusal: a spec-0 row carries a strategy's *policy* and no rotation, and a
            # zero-rule row must **not** stop the resolution walk - it contributes the policy and
            # the rotation comes from the next step of the fallback, so a spec the strategy does not
            # cover still plays instead of a bot that casts nothing (the demo tank is a Monk and
            # `voidspark` has no Brewmaster rotation: that fallback is the shipped behaviour).
            print(f"note  : {len(empty)} row(s) have an empty rotation (policy-only: the rotation "
                  f"resolution keeps walking past them): "
                  + ", ".join(f"{row['name']} {row['spec']}" for row in empty))

    if args.check:
        # Emit to a real temporary file first: the diff is over the bytes on disk, not over a
        # string in memory, so an encoding/write problem cannot hide behind a green verdict.
        handle, tmp = tempfile.mkstemp(prefix="rotation-dsl-", suffix=".sql")
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(sql)
            with open(tmp, "rb") as fh:
                new = fh.read()
            if os.path.exists(out):
                with open(out, "rb") as fh:
                    current = fh.read()
                if current != new:
                    diff = list(difflib.unified_diff(
                        current.decode("utf-8", "replace").splitlines(),
                        sql.splitlines(),
                        fromfile=f"{_rel(out)} (on disk)", tofile="compiled now", lineterm=""))
                    for line in diff[:30]:
                        print(line)
                    if len(diff) > 30:
                        print(f"... {len(diff) - 30} more diff line(s)")
                    print(f"check: {_rel(out)} is STALE ({len(current)} bytes on disk, "
                          f"{len(new)} compiled) - run with --write and apply it")
                    return 1
                print(f"check: {_rel(out)} is up to date ({len(rows)} row(s), self-checked)")
            else:
                print(f"check: {_rel(out)} does not exist yet - nothing stale; "
                      f"run --write to create it ({len(rows)} row(s))")
            return 0
        finally:
            os.unlink(tmp)

    if args.write:
        atomic_write(out, sql, newline="\n")
        print(f"wrote {_rel(out)} ({len(rows)} row(s))")
    else:
        print(f"out   : {_rel(out)} not written (report only - pass --write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
