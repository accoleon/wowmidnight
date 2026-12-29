#!/usr/bin/env python3
"""client-actions.py - the client-action DSL: named, replayable client actions and tests.

Driving the headless client is a sequence of *measurements*: the licence picker's second row is two
Down taps, the Realm Selection Okay is at 741,568, the mailbox gobject sat under (190,145) on
slice346-warbound.  Those numbers were derived once and painfully; a test that re-derives them is a
test that fails for the wrong reason, and a test that hard-codes them all over again is the same
error twice.  So they live in two tables in this directory and everything else *names* them:

    tools/client-testing/spots.txt         name x y [button]     the recorded pixels
    tools/client-testing/licence-rows.txt  name row              the recorded picker order
    tools/client-testing/actions/<n>.txt   one verb per line      a named, replayable step
    tools/client-testing/tests/<n>.test    one verb per line      a named sequence = a test

    ./client.sh <slice> client-actions <name> [args...]   # one action, with its arguments
    ./client.sh <slice> run-test <name> [args...]         # the whole test, line by line
    ./client.sh --ops                                     # this surface as JSON (what the tool
                                                          # devices auto-discover - never a copy)

The grammar.  One line = one verb; blank lines and `#` comments are skipped (`#` is a comment when it
starts a token, so `type "a # b"` keeps its `#`).  Tokens are shell-split, so quote what must stay
one token:

    key Return                  # a tap; `key shift+i` is a chord (`key a b` would be two taps)
    type "/wth mail where"      # one token wins; `type hello world` joins the rest
    character-select Amelia     # a bare name is an action file - actions/character-select.txt, $1=Amelia
    list-pick Amelia            # a semantic verb: Down to that row, then Return
    click @mailbox              # a recorded pixel, with the button the spot recorded
    click @realm-row            # ... or an explicit button: `click @realm-row right`
    wait-for ui_sel_hover=1 20  # poll the client's pixel bar until a field reaches a value
    assert ui_sel_enabled == 1  # read the bar and compare; a failure stops the test (exit 1)
    wait-screen character-list 30   # poll the FRAME's state until the Warband list is drawn
    assert-db "SELECT MAX(id) FROM mail" '>' 63   # server-side: the addon-free proof
                                                  # `db`/`assert-db` run in `characters` (a query that
                                                  # needs another schema says `USE world;` itself)
    wait-db "SELECT online FROM characters WHERE guid=8" == 0 60   # poll the server instead of sleeping
    assert-log 'sending mail to' '>' 0            # the slice's Server.log, counted
    cast-sample "Crusader Strike" 10 --target "Training Dummy"   # each cast must log spells.cast GO
                                                  # (cast-sampler.py; aborts on the first miss)
    expect target name == 'Training Dummy'        # ask the in-world client over .wth (wow-client-rpc)
    expect questlog '[questID=26391].isComplete' == true   # path: a.b [n] [field=value] # (length)
    expect 'eval return {z=GetZoneText()}' 'results[0].z' == 'Elwynn Forest'
                                                  # each request + reply line goes to the run's evidence
                                                  # file (client-evidence/<test>-<stamp>.wth.log)
    action realm-select         # compose: run actions/realm-select.txt with no arguments
    $1, $2, ...                 # the arguments `client-actions`/`run-test` were given

Why the assertions are on the *server* where possible: a client-side read is a measurement of the
client (the pixel bar is genuinely useful for aiming - `ui_sel_*`), but "the mail was sent" is a
database row and the server log is the authority.  A test that proves a packet left is a `mail` row,
never a screenshot.

Two timing facts no verb can hide.  `launch` returns when the client holds its world socket, and the
login screens are drawn after that: a click issued then lands on a blank panel and is silently lost,
which is how `run-test enters-world` once exited 0 as the wrong character (347-verify, 2026-10-06).
`wait-screen character-list` is the measurement that closes that hole - it polls the captured frame,
not a sleep - and the click is still repeated, because a click is a request.  Its verdict is a server
row either way, because a highlight is invisible to everything but an eye.  In world, the bar is the
readiness signal (`wait-bar`) and an assertion should name a field.

Verification of THIS file is offline: `--dry-run` prints every command the file would issue (no
docker, no slice), `--selftest` proves the parser, the tables and the expansion.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent            # tools/client-testing
ROOT = HERE.parents[1]                            # the repo root
ACTIONS = HERE / "actions"
TESTS = HERE / "tests"
SPOTS = HERE / "spots.txt"
LICENCE_ROWS = HERE / "licence-rows.txt"

# `stack.sh db` runs `mysql -e <sql>` with NO default database, so an unqualified table name dies with
# "ERROR 1046 (3D000) No database selected" - measured on slice 347-verify (2026-10-06), where
# `run-test mail-send` failed at its first `assert-db` and the server never saw the send.  The verbs
# below therefore select a schema first, exactly as `wow_stack`'s db op does ("select one first").  A
# statement that needs another schema says `USE world;` itself and wins, since statements run in order.
DEFAULT_DB = "characters"

LAYERS = ("client", "stack", "host")              # which tool a step runs: ./client.sh, ./stack.sh, us


class Fail(Exception):
    """A test failure with a message a driver can act on."""


# ------------------------------------------------------------------------------------------------
# the vocabulary: ONE table, used by the parser, by --list and by --schema (the tool devices read
# --schema through `client.sh --ops`, so this list is never copied into TypeScript).
#
# `args` is the usage shape shown to a reader; the handler returns the steps to run.  A handler may
# also *do* something (sleep, define a spot) - see Ctx.step/ctx.shell.
# ------------------------------------------------------------------------------------------------
VERBS: list[dict] = []


def verb(name: str, args: str, summary: str):
    def deco(fn):
        VERBS.append({"name": name, "args": args, "summary": summary, "fn": fn})
        return fn

    return deco


def vget(name: str) -> dict | None:
    for v in VERBS:
        if v["name"] == name:
            return v
    return None


# ------------------------------------------------------------------------------------------------
# tables
# ------------------------------------------------------------------------------------------------
def read_table(path: Path) -> list[dict]:
    """One record per line: `name field...` then an optional `# doc`.  Comments and blanks skip."""
    out = []
    if not path.exists():
        return out
    for raw in path.read_text().splitlines():
        try:
            toks = shlex.split(raw, comments=True)
        except ValueError as exc:                 # an unbalanced quote in a hand-edited table
            raise Fail(f"{path}: cannot parse line {raw!r}: {exc}")
        if not toks:
            continue
        doc = ""
        m = re.search(r"#\s*(.*)$", raw)
        if m and not raw.lstrip().startswith("#"):
            doc = m.group(1).strip()
        out.append({"name": toks[0], "fields": toks[1:], "doc": doc})
    return out


def load_spots(path: Path) -> dict:
    spots = {}
    for rec in read_table(path):
        f = rec["fields"]
        if len(f) < 2:
            raise Fail(f"{path}: spot '{rec['name']}' needs <x> <y> [button]")
        try:
            x, y = int(float(f[0])), int(float(f[1]))
        except ValueError:
            raise Fail(f"{path}: spot '{rec['name']}' has a non-numeric pixel ({f[0]} {f[1]})")
        spots[rec["name"]] = {"x": x, "y": y, "button": f[2] if len(f) > 2 else "left", "doc": rec["doc"]}
    return spots


def load_rows(path: Path) -> dict:
    rows = {}
    for rec in read_table(path):
        if not rec["fields"]:
            raise Fail(f"{path}: '{rec['name']}' needs a row number")
        try:
            rows[rec["name"]] = int(rec["fields"][0])
        except ValueError:
            raise Fail(f"{path}: '{rec['name']}' has a non-numeric row ({rec['fields'][0]})")
    return rows


# ------------------------------------------------------------------------------------------------
# the run
# ------------------------------------------------------------------------------------------------
class Ctx:
    def __init__(self, *, slice: str, dry_run: bool, quiet: bool, root: Path = ROOT):
        self.slice = slice
        self.dry_run = dry_run
        self.quiet = quiet
        self.root = root
        self.spots = load_spots(root / "tools/client-testing/spots.txt")
        self.rows = load_rows(root / "tools/client-testing/licence-rows.txt")
        self.actions_dir = root / "tools/client-testing/actions"
        self.tests_dir = root / "tools/client-testing/tests"
        self.depth = 0                            # how deep the action/test nesting is right now
        self.trace: list[str] = []                # every command, in order (the test's own record)
        self.wth_char = ""                        # the character `expect` asks (`wth-char`, else found)
        self.evidence: Path | None = None         # the .wth request/reply log `expect` appends to
        self.evidence_head = ""                   # its first line (which test, which slice, when)

    # ---- running -------------------------------------------------------------------------------
    def argv_for(self, layer: str, argv: list[str]) -> list[str]:
        if layer == "client":
            return [str(self.root / "client.sh"), self.slice] + argv
        if layer == "stack":
            return [str(self.root / "stack.sh")] + argv
        raise Fail(f"internal: unknown layer {layer!r}")

    def shell(self, argv: list[str], capture: bool = False) -> str | None:
        """Run one command (client.sh/stack.sh already expanded) and return its stdout if asked."""
        self.trace.append(list(argv))
        if not self.quiet or capture:
            print("+ " + " ".join(shlex.quote(a) for a in argv), flush=True)
        if self.dry_run:
            return None
        proc = subprocess.run(argv, cwd=str(self.root), capture_output=capture, text=True)
        if capture:
            if proc.returncode != 0:
                raise Fail(f"command failed ({proc.returncode}): {' '.join(argv)}\n{proc.stderr.strip()}")
            return proc.stdout
        if proc.returncode != 0:
            raise Fail(f"command failed ({proc.returncode}): {' '.join(argv)}")
        return None

    def client(self, argv: list[str], capture: bool = False) -> str | None:
        return self.shell(self.argv_for("client", argv), capture)

    def stack(self, argv: list[str], capture: bool = False) -> str | None:
        return self.shell(self.argv_for("stack", argv), capture)

    # ---- reads the assertions share ------------------------------------------------------------
    def bar(self) -> dict:
        """The client's pixel bar, decoded.  `read` prints one JSON line (read-state.py)."""
        out = self.client(["read"], capture=True)
        if out is None:                            # dry run
            return {}
        for line in reversed(out.strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
        raise Fail("read did not print a decode (is the client in world with the addon loaded?)")

    def server_log(self) -> Path:
        return self.root / "stacks/active" / self.slice / "logs/worldserver/Server.log"

    def record_evidence(self, text: str) -> None:
        """Append to the evidence file, raw - written as it happens, so a failed run still leaves it."""
        if self.evidence is None or self.dry_run:
            return
        self.evidence.parent.mkdir(parents=True, exist_ok=True)
        if not self.evidence.exists() and self.evidence_head:
            text = self.evidence_head + "\n" + text
        with self.evidence.open("a") as fh:
            fh.write(text.rstrip("\n") + "\n")

    def host_sleep(self, secs: float) -> None:
        self.trace.append(["sleep", str(secs)])
        print(f"+ sleep {secs}", flush=True)
        if not self.dry_run:
            time.sleep(secs)

    def note(self, text: str) -> None:
        print(f"  {text}", flush=True)


# ------------------------------------------------------------------------------------------------
# comparison (shared by assert, assert-db and assert-log)
# ------------------------------------------------------------------------------------------------
OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
}


def compare(left, op: str, right: str) -> bool:
    # A JSON boolean is a Lua-less True/False in Python and comes back as "True"/"False" from str(),
    # while the test file writes `true`/`false` the way the decode prints it - normalize both, or
    # `assert checksum_ok == true` fails on a decode that is perfectly good.
    if isinstance(left, bool):
        left = "true" if left else "false"
    if op == "~=":
        return re.search(right, str(left)) is not None
    if op not in OPS:
        raise Fail(f"unknown operator {op!r} (use == != < <= > >= ~=)")
    try:                                           # numeric when both sides look numeric
        a, b = float(left), float(right)
    except (TypeError, ValueError):
        a, b = str(left), str(right)
        if op not in ("==", "!=", "~="):
            raise Fail(f"cannot compare {left!r} {op} {right!r} non-numerically")
    if op == "~=":
        return re.search(right, str(left)) is not None
    return OPS[op](a, b)


def where(args: list[str], n: int, usage: str) -> None:
    if len(args) < n:
        raise Fail(f"needs {usage}")


def schema_sql(sql: str, database: str = DEFAULT_DB) -> str:
    """Prefix a query with the schema to run it in (`stack.sh db` selects none; see DEFAULT_DB)."""
    return f"USE `{database}`; {sql}"


def valid_op(op: str) -> str:
    """Reject a misspelled comparison before a command runs - not after a capture or an SQL query."""
    if op not in OPS and op != "~=":
        raise Fail(f"unknown operator {op!r} (use == != < <= > >= ~=)")
    return op


# ------------------------------------------------------------------------------------------------
# argument and spot expansion
# ------------------------------------------------------------------------------------------------
ARG_RE = re.compile(r"^\$(?:\{(\d+)\}|(\d+)|(\*))$")


def substitute(tokens: list[str], args: list[str]) -> list[str]:
    """`$1`..`$9` and `$*` from the command line.  A token that is exactly a reference is replaced by
    the argument as ONE token (so spaces survive); anything else is left alone."""
    out = []
    for tok in tokens:
        m = ARG_RE.match(tok)
        if not m:
            out.append(tok)
            continue
        if m.group(3):
            out.append(" ".join(args))
            continue
        idx = int(m.group(1) or m.group(2))
        if idx < 1 or idx > len(args):
            raise Fail(f"${idx} was referenced but only {len(args)} argument(s) were given")
        out.append(args[idx - 1])
    return out


def point(ctx: Ctx, tok: str) -> dict:
    """A pixel or a spot: `642` -> {x: 642, y: None, button: None}; `@realm-row` -> both axes and the
    button the table recorded, so `move @spot` and `click @spot` need no second token."""
    if not tok.startswith("@"):
        try:
            return {"x": int(float(tok)), "y": None, "button": None}
        except ValueError:
            raise Fail(f"{tok!r} is neither a pixel nor a @spot")
    name = tok[1:]
    if name not in ctx.spots:
        known = ", ".join(sorted(ctx.spots)) or "(none recorded)"
        raise Fail(f"unknown spot @{name} - spots.txt has: {known}")
    s = dict(ctx.spots[name])
    s["spot"] = name
    return s


# ------------------------------------------------------------------------------------------------
# the verbs
# ------------------------------------------------------------------------------------------------
@verb("launch", "[--wait N|--no-wait] [--enter] [--character NAME]", "start the launcher and wait for the world socket; --enter: for the world, entered by the secure carrier")
def _launch(ctx, a):
    # a bare number is the wait; anything `--`-prefixed is client.sh's own option and passes through
    # (`launch --no-wait` is the launch a glue client needs - see tests/first-login.test)
    ctx.client(["launch"] + (a if not a or a[0].startswith("--") else ["--wait", a[0]]))


@verb("enter-world", "[--wait N]", "press Return until the client starts to load, then wait until its loading screen is gone")
def _enter_world(ctx, a):
    ctx.client(["enter-world"] + a)


@verb("up", "", "start the client container")
def _up(ctx, a):
    ctx.client(["up"])


@verb("down", "", "stop the client container")
def _down(ctx, a):
    ctx.client(["down"])


@verb("restart", "", "restart the client container")
def _restart(ctx, a):
    ctx.client(["restart"])


@verb("key", "<chord...>", "tap a key or chord (`key Return`, `key shift+i`, `key a b` = two taps)")
def _key(ctx, a):
    where(a, 1, "<chord...>")
    ctx.client(["key"] + a)


@verb("list-pick", "<row|name>", "in a focused list: Down to that row, then Return (a semantic verb)")
def _list_pick(ctx, a):
    where(a, 1, "<row|name>")
    want = a[0]
    if want.isdigit():
        row = int(want)
    elif want in ctx.rows:
        row = ctx.rows[want]
    else:
        known = ", ".join(f"{k}={v}" for k, v in sorted(ctx.rows.items())) or "(none recorded)"
        raise Fail(f"list-pick: {want!r} is neither a row number nor a recorded name ({known})")
    if row < 1:
        raise Fail(f"list-pick: row {row} is not 1-based")
    for _ in range(row - 1):
        ctx.client(["key", "Down"])
    ctx.client(["key", "Return"])


@verb("type", "[--raw] <text...>", "type text (opens the chat box; --raw: into the focused edit box, no Return)")
def _type(ctx, a):
    raw = a[:1] == ["--raw"]
    a = a[1:] if raw else a
    where(a, 1, "[--raw] <text...>")
    ctx.client(["type", *(["--raw"] if raw else []), " ".join(a)])


@verb("move", "<x> <y> | @spot", "warp the seat pointer (a spot gives both axes)")
def _move(ctx, a):
    where(a, 1, "<x> <y> or @spot")
    p = point(ctx, a[0])
    if p["y"] is None:
        where(a, 2, "<x> <y>")
        second = point(ctx, a[1])
        if second["y"] is not None:
            raise Fail("move needs two coordinates, or one @spot that has both")
        p["y"] = second["x"]
    ctx.client(["move", str(p["x"]), str(p["y"])])


@verb("click", "<x> <y> [button] | @spot [button]", "warp and click; a spot brings its own button")
def _click(ctx, a):
    where(a, 1, "<x> <y> [button] or @spot [button]")
    p = point(ctx, a[0])
    if p["y"] is None:
        where(a, 2, "<x> <y> [button]")
        second = point(ctx, a[1])
        if second["y"] is not None:
            raise Fail("click needs two coordinates, or one @spot that has both")
        ctx.client(["click", str(p["x"]), str(second["x"]), a[2] if len(a) > 2 else "left"])
        return
    ctx.client(["click", str(p["x"]), str(p["y"]), a[1] if len(a) > 1 else (p["button"] or "left")])


@verb("button", "<left|middle|right> <press|release>", "send a bare button event (press/release)")
def _button(ctx, a):
    where(a, 2, "<button> <press|release>")
    ctx.client(["button", a[0], a[1]])


@verb("read", "[--raw]", "decode the client's pixel bar (one JSON line)")
def _read(ctx, a):
    ctx.client(["read"] + a)


@verb("wait-bar", "[timeout]", "wait until the bar answers - the client is in world and the addon loaded")
def _wait_bar(ctx, a):
    ctx.client(["read", "--wait-for", "version=1"] + (["--timeout", a[0]] if a else []))


@verb("wait-for", "<field>=<value> [timeout]", "poll the bar until that field decodes to that value")
def _wait_for(ctx, a):
    where(a, 1, "<field>=<value> [timeout]")
    ctx.client(["read", "--wait-for", a[0]] + (["--timeout", a[1]] if len(a) > 1 else []))


@verb("assert", "<field> <op> <value>", "read the bar and compare (a failure stops the test)")
def _assert(ctx, a):
    where(a, 3, "<field> <op> <value>")
    field, op, want = a[0], valid_op(a[1]), a[2]
    doc = ctx.bar()
    if not doc:
        ctx.note(f"would assert {field} {op} {want} (dry run: not read)")
        return
    got = doc.get("fields", {}).get(field, doc.get(field))
    if got is None:
        raise Fail(f"assert {field} {op} {want}: the decode has no field '{field}'")
    if not compare(got, op, want):
        raise Fail(f"assert failed: {field} {op} {want} (got {got!r})")
    ctx.note(f"ok assert {field} {op} {want}")


SCREEN_STATES = ("in-world", "character-list", "login-glue", "loading", "unknown")


def _screen_state(a: list[str], i: int = 0) -> str:
    """The state a verb is asking for, validated - a typo must fail here, not as a 20 s timeout."""
    where(a, i + 1, "<state>")
    if a[i] not in SCREEN_STATES:
        raise Fail(f"unknown screen state {a[i]!r} (one of: {', '.join(SCREEN_STATES)})")
    return a[i]


@verb("screen", "[--json]", "name the client's screen state (in-world, character-list, login-glue, loading, unknown)")
def _screen(ctx, a):
    ctx.client(["screen"] + a)


@verb("wait-screen", "<state> [timeout]", "shoot until the screen is that state - the client-side readiness clock")
def _wait_screen(ctx, a):
    state = _screen_state(a)
    ctx.client(["screen", "--wait-for", state] + (["--timeout", a[1]] if len(a) > 1 else []))


@verb("assert-screen", "<state>", "name the screen and compare (a failure stops the test)")
def _assert_screen(ctx, a):
    state = _screen_state(a)
    out = ctx.client(["screen"], capture=True)
    if out is None:                              # dry run
        ctx.note(f"would assert the screen is {state} (dry run: not shot)")
        return
    got = next((ln.strip() for ln in reversed(out.strip().splitlines()) if ln.strip()), "")
    if got != state:
        raise Fail(f"assert-screen failed: wanted {state}, the frame reads {got or '(nothing)'}")
    ctx.note(f"ok assert-screen {state}")


@verb("shot", "[label]", "screenshot (prints the PNG path; read it to see the screen)")
def _shot(ctx, a):
    ctx.client(["shot"] + (["--name", a[0]] if a else []))


@verb("record", "[seconds]", "record the screen to a clip")
def _record(ctx, a):
    ctx.client(["record"] + (["--seconds", a[0]] if a else []))


@verb("addon", "<install|dump>", "install the test addon, or print its SavedVariables dump")
def _addon(ctx, a):
    where(a, 1, "<install|dump>")
    ctx.client(["addon", a[0]])


@verb("client-logs", "[--grep RE] [--lines N]", "the client's own logs")
def _client_logs(ctx, a):
    ctx.client(["logs"] + a)


@verb("exec", "<cmd...>", "run a command inside the client container")
def _exec(ctx, a):
    where(a, 1, "<cmd...>")
    ctx.client(["exec", " ".join(a)])


@verb("db", "<sql>", "run SQL in the slice's `characters` DB (quote it; `USE <db>; ...` for another)")
def _db(ctx, a):
    where(a, 1, "<sql>")
    ctx.stack(["db", ctx.slice, schema_sql(a[0])])


@verb("assert-db", "<sql> <op> <value>", "assert the first cell of an SQL result in `characters` - the addon-free proof")
def _assert_db(ctx, a):
    where(a, 3, "<sql> <op> <value>")
    valid_op(a[1])
    out = db_capture(ctx, a[0])
    if out is None:
        ctx.note(f"would assert-db {a[0]!r} {a[1]} {a[2]} (dry run: not run)")
        return
    cell = first_cell(out)
    if cell is None:
        raise Fail(f"assert-db: no rows for {a[0]!r}")
    if not compare(cell, a[1], a[2]):
        raise Fail(f"assert-db failed: {a[0]!r} -> {cell!r} {a[1]} {a[2]}")
    ctx.note(f"ok assert-db {a[0]!r} -> {cell} {a[1]} {a[2]}")


@verb("wait-db", "<sql> <op> <value> [timeout]",
      "poll the slice's DB until the first cell compares - the server's own readiness")
def _wait_db(ctx, a):
    where(a, 3, "<sql> <op> <value> [timeout]")
    valid_op(a[1])
    timeout = float(a[3]) if len(a) > 3 else 60.0
    deadline = time.monotonic() + timeout
    while True:
        out = db_capture(ctx, a[0])
        if out is None:                                   # dry run
            ctx.note(f"would wait-db {a[0]!r} {a[1]} {a[2]}")
            return
        cell = first_cell(out)
        if cell is not None and compare(cell, a[1], a[2]):
            ctx.note(f"ok wait-db {a[0]!r} -> {cell} {a[1]} {a[2]}")
            return
        if time.monotonic() >= deadline:
            raise Fail(f"wait-db: {a[0]!r} -> {cell!r} never became {a[1]} {a[2]} within {timeout:g}s")
        time.sleep(0.5)


def db_capture(ctx: Ctx, sql: str):
    """The slice's answer in batch form, or None on a dry run.

    `--batch` = mysql -N -B: without it the first line of the capture is the column header, and "the
    first cell" would be the column NAME (measured 2026-10-06, the live db container).
    """
    return ctx.stack(["db", "--batch", ctx.slice, schema_sql(sql)], capture=True)


def first_cell(out: str):
    """The first non-empty line's first tab-separated cell - the value a batch capture answers with."""
    for line in out.splitlines():
        if line.strip():
            return line.split("\t")[0].strip()
    return None


@verb("server-log", "<regex> [lines]", "grep the slice's worldserver Server.log (no tail -f)")
def _server_log(ctx, a):
    where(a, 1, "<regex> [lines]")
    n = int(a[1]) if len(a) > 1 else 20
    path = ctx.server_log()
    if not path.exists():
        raise Fail(f"no server log at {path} (is the slice up?)")
    hits = [ln for ln in path.read_text(errors="replace").splitlines() if re.search(a[0], ln)]
    for ln in hits[-n:]:
        print(ln, flush=True)
    ctx.note(f"server-log: {len(hits)} match(es) for {a[0]!r}")


@verb("assert-log", "<regex> <op> <n>", "count matches in the slice's Server.log and compare")
def _assert_log(ctx, a):
    where(a, 3, "<regex> <op> <n>")
    valid_op(a[1])
    path = ctx.server_log()
    if not path.exists():
        raise Fail(f"no server log at {path} (is the slice up?)")
    n = sum(1 for ln in path.read_text(errors="replace").splitlines() if re.search(a[0], ln))
    if not compare(n, a[1], a[2]):
        raise Fail(f"assert-log failed: {a[0]!r} matched {n} line(s), wanted {a[1]} {a[2]}")
    ctx.note(f"ok assert-log {a[0]!r} -> {n} {a[1]} {a[2]}")


@verb("wait-log", "<regex> [count] [timeout]",
      "block until `count` (1) NEW Server.log lines match regex (timeout 60s) - observe wait --from now")
def _wait_log(ctx, a):
    where(a, 1, "<regex> [count] [timeout]")
    count = int(a[1]) if len(a) > 1 else 1
    timeout = int(float(a[2])) if len(a) > 2 else 60
    argv = [str(ctx.root / "tools/observe/observe"), ctx.slice, "wait", "--log", "Server.log",
            "--grep", a[0], "--count", str(count), "--from", "now", "--timeout", str(timeout)]
    try:
        ctx.shell(argv)
    except Fail as exc:
        raise Fail(f"wait-log failed: {a[0]!r} x{count} not seen within {timeout}s ({exc})")


@verb("console", "<cmd...>", "run one GM console line on the slice's worldserver and print the answer")
def _console(ctx, a):
    where(a, 1, "<cmd...>")
    argv = [str(ctx.root / "tools/observe/observe"), ctx.slice, "console", " ".join(a)]
    try:
        ctx.shell(argv)
    except Fail as exc:
        raise Fail(f"console failed: {exc}")


# ------------------------------------------------------------------------------------------------
# expect: the client's own answer over the .wth bridge (the wow-client-rpc skill)
# ------------------------------------------------------------------------------------------------
WTH_REQ_RE = re.compile(r"wth req=(\d+) ->")
WTH_REPLY_RE = re.compile(r"WTH reply req=(\d+) player=(\S+) ok=(\d) json=(.*)$")
PATH_TOKEN_RE = re.compile(r"\.?([^.\[\]]+)|\[([^\]]*)\]")


def json_path(doc, path: str):
    """Walk a reply: `a.b`, `[0]`, `[questID=26391]` (the first element whose field equals), `#` (length).

    `$` alone (or a leading `$.`) is the whole reply.  A step that does not exist is a Fail, so a
    misspelt field reads as "no value", never as a pass against None.
    """
    rest = path[1:] if path.startswith("$") else path
    pos, cur = 0, doc
    while pos < len(rest):
        m = PATH_TOKEN_RE.match(rest, pos)
        if not m or m.end() == pos:
            raise Fail(f"cannot parse path {path!r} at {rest[pos:]!r}")
        pos = m.end()
        key, sub = m.group(1), m.group(2)
        if key == "#":
            if not isinstance(cur, (list, dict, str)):
                raise Fail(f"path {path!r}: '#' needs a list, table or string, got {cur!r}")
            cur = len(cur)
        elif key is not None:
            if not isinstance(cur, dict) or key not in cur:
                raise Fail(f"path {path!r}: no field {key!r} in {json.dumps(cur)[:200]}")
            cur = cur[key]
        elif re.fullmatch(r"-?\d+", sub or ""):
            if not isinstance(cur, list) or not -len(cur) <= int(sub) < len(cur):
                raise Fail(f"path {path!r}: no index [{sub}] in {json.dumps(cur)[:200]}")
            cur = cur[int(sub)]
        elif sub and "=" in sub:
            field, want = sub.split("=", 1)
            hit = [e for e in (cur if isinstance(cur, list) else [])
                   if isinstance(e, dict) and field in e and wth_scalar(e[field]) == want]
            if not hit:
                raise Fail(f"path {path!r}: no element with {field}={want}")
            cur = hit[0]
        else:
            raise Fail(f"path {path!r}: bad subscript [{sub}] (use [n] or [field=value])")
    return cur


def wth_scalar(v) -> str:
    """A reply value as the test file writes it: true/false/null, compact JSON for a table."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, (list, dict)):
        return json.dumps(v, separators=(",", ":"))
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def wth_request(query: str, char: str) -> str:
    """`target` -> `.wth get <char> target`; `eval <lua>` -> `.wth eval <char> <lua>`."""
    if query.startswith("eval "):
        return f".wth eval {char} {query[5:].strip()}"
    if not re.fullmatch(r"[A-Za-z][\w-]*", query):
        raise Fail(f"expect: query {query!r} is neither a get verb (ping, target, questlog, lfg) "
                   "nor 'eval <lua>'")
    return f".wth get {char} {query}"


def wth_char(ctx: Ctx) -> str:
    """The character the client is playing: `wth-char`, else the one online on CLIENT_ACCOUNT_ID."""
    if ctx.wth_char:
        return ctx.wth_char
    env = ctx.root / "stacks/active" / ctx.slice / ".env"
    acct = ""
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("CLIENT_ACCOUNT_ID="):
                acct = line.split("=", 1)[1].strip()
    if not acct.isdigit() or acct == "0":
        if ctx.dry_run:
            return "<char>"
        raise Fail(f"expect: no CLIENT_ACCOUNT_ID in {env} - name the character with `wth-char <name>`")
    out = db_capture(ctx, f"SELECT name FROM characters WHERE online=1 AND account={acct}")
    if out is None:                                       # dry run
        return "<char>"
    names = [ln.split("\t")[0].strip() for ln in out.splitlines() if ln.strip()]
    if len(names) != 1:
        raise Fail(f"expect: account {acct} has {len(names)} online character(s) {names} - "
                   "is the client in world? (`wth-char <name>` names one)")
    ctx.wth_char = names[0]
    return names[0]


@verb("wth-char", "<name>", "the character `expect` asks (default: the one online on the client's account)")
def _wth_char(ctx, a):
    where(a, 1, "<name>")
    ctx.wth_char = a[0]
    ctx.note(f"wth-char {a[0]}")


@verb("expect", "<query> <path> <op> <value> [timeout]",
      "ask the in-world client over .wth (`target`, `questlog`, 'eval <lua>') and compare one reply value")
def _expect(ctx, a):
    where(a, 4, "<query> <path> <op> <value> [timeout]")
    query, path, op, want = a[0], a[1], valid_op(a[2]), a[3]
    timeout = int(float(a[4])) if len(a) > 4 else 30
    char = wth_char(ctx)
    line = wth_request(query, char)                       # an over-long one is the server's refusal
    shown = f"expect {shlex.quote(query)} {path} {op} {shlex.quote(want)}"
    observe = str(ctx.root / "tools/observe/observe")
    ctx.record_evidence(f"\n# {shown}\n> {line}")
    out = ctx.shell([observe, ctx.slice, "console", line], capture=True)
    if out is None:                                       # dry run
        ctx.note(f"would {shown} (dry run: not asked)")
        return
    ctx.record_evidence("\n".join("< " + ln for ln in out.strip().splitlines()))
    m = WTH_REQ_RE.search(out)
    if not m:
        ctx.record_evidence("= FAIL refused (no request sent)")
        raise Fail(f"expect: the server sent no request: {out.strip()}")
    req = m.group(1)
    try:
        waited = ctx.shell([observe, ctx.slice, "wait", "--grep", f"WTH reply req={req} player={char} ",
                            "--from", "boot", "--timeout", str(timeout), "--interval", "0.5",
                            "--lines", "1"], capture=True)
    except Fail as exc:
        ctx.record_evidence(f"= FAIL no 'WTH reply req={req}' within {timeout}s")
        raise Fail(f"expect: no reply to req={req} within {timeout}s ({exc})")
    reply = next((ln for ln in reversed((waited or "").splitlines()) if f"WTH reply req={req} " in ln), "")
    ctx.record_evidence(reply)
    r = WTH_REPLY_RE.search(reply)
    if not r:
        raise Fail(f"expect: cannot parse the reply line {reply!r}")
    ok, body = r.group(3) == "1", r.group(4)
    try:
        doc = json.loads(body)
    except json.JSONDecodeError as exc:
        ctx.record_evidence(f"= FAIL reply json: {exc}")
        raise Fail(f"expect: req={req} json does not parse ({exc}): {body[:200]}")
    try:
        if path == "$ok":
            got = "1" if ok else "0"
        elif not ok:
            raise Fail(f"the client answered ok=0: {body[:200]}")
        else:
            got = wth_scalar(json_path(doc, path))
        if not compare(got, op, want):
            raise Fail(f"{path} -> {got!r}, wanted {op} {want}")
    except Fail as exc:
        ctx.record_evidence(f"= FAIL {exc}")
        raise Fail(f"expect failed (req={req}): {exc}")
    ctx.record_evidence(f"= PASS {path} -> {got!r} {op} {want}")
    ctx.note(f"ok {shown} (req={req} -> {got!r})")


@verb("cast-sample", "<spell> <n> [--target NAME] [--char NAME] [--timeout S] [--gap S]",
      "cast a spell n times from the action bar; each cast must log spells.cast GO (cast-sampler.py)")
def _cast_sample(ctx, a):
    where(a, 2, "<spell> <n> [--target NAME] [--char NAME] [--timeout S] [--gap S]")
    argv = [sys.executable, str(ctx.root / "tools/client-testing/cast-sampler.py"), ctx.slice] + a
    try:
        ctx.shell(argv)
    except Fail as exc:
        raise Fail(f"cast-sample failed: {exc}")


@verb("sleep", "<seconds>", "wait on the host (the client keeps running)")
def _sleep(ctx, a):
    where(a, 1, "<seconds>")
    ctx.host_sleep(float(a[0]))


@verb("spot", "<name> <x> <y> [button]", "record a pixel for the rest of this run (add it to spots.txt to keep)")
def _spot(ctx, a):
    where(a, 3, "<name> <x> <y> [button]")
    ctx.spots[a[0]] = {"x": int(float(a[1])), "y": int(float(a[2])),
                       "button": a[3] if len(a) > 3 else "left", "doc": "recorded in this run"}
    ctx.note(f"spot @{a[0]} = {int(float(a[1]))},{int(float(a[2]))}")


@verb("action", "<name> [args...]", "run another action file (composition) with these arguments")
def _action(ctx, a):
    where(a, 1, "<name> [args...]")
    run_file(ctx, action_path(ctx.actions_dir, a[0]), a[1:], depth=ctx.depth + 1)


@verb("test", "<name> [args...]", "run another test file (composition) with these arguments")
def _test(ctx, a):
    where(a, 1, "<name> [args...]")
    run_file(ctx, action_path(ctx.tests_dir, a[0]), a[1:], depth=ctx.depth + 1)


def dispatch(ctx: Ctx, tokens: list[str], args: list[str], depth: int) -> None:
    name = tokens[0]
    v = vget(name)
    if depth > 8:
        raise Fail(f"action nesting is too deep at {name!r} (a cycle?)")
    ctx.depth = depth
    if v is not None:
        v["fn"](ctx, substitute(tokens[1:], args))
        return
    # Not a verb: a bare action name, which is the normal form of a line in a test - the test reads
    # `character-select Amelia`, not `action character-select Amelia`.  The rest of the line is the
    # action's arguments, so `$1` inside it is what was written here.
    path = ctx.actions_dir / f"{name}.txt"
    if path.exists():
        run_file(ctx, path, substitute(tokens[1:], args), depth=depth + 1)
        return
    verbs = ", ".join(x["name"] for x in VERBS)
    raise Fail(f"unknown verb or action {name!r} - verbs: {verbs}; "
               f"actions: {', '.join(p.stem for p in sorted(ctx.actions_dir.glob('*.txt'))) or '(none)'}")


# ------------------------------------------------------------------------------------------------
# files
# ------------------------------------------------------------------------------------------------
def action_path(directory: Path, name: str) -> Path:
    """`character-select` -> actions/character-select.txt (also accepts a name that already has it).

    A name with a '/' is a path (a slice keeps its scenario in its own tree): absolute, or relative to
    the caller's cwd (client.sh does not cd).
    """
    if "/" in name:
        for ext in ("", ".test", ".txt"):
            if Path(f"{name}{ext}").is_file():
                return Path(f"{name}{ext}")
    if (directory / name).exists():
        return directory / name
    for ext in (".txt", ".test"):
        if (directory / f"{name}{ext}").exists():
            return directory / f"{name}{ext}"
    raise Fail(f"no such file: {directory / name} (or .txt/.test beside it)")


def read_lines(path: Path) -> list[str]:
    if not path.exists():
        raise Fail(f"no such file: {path}")
    out = []
    for raw in path.read_text().splitlines():
        try:
            toks = shlex.split(raw, comments=True)
        except ValueError as exc:
            raise Fail(f"{path}: cannot parse {raw!r}: {exc}")
        if toks:
            out.append(raw)
    return out


def doc_of(path: Path) -> str:
    """The leading comment block of an action/test, stripped of `#` - what --list and --ops show."""
    lines = []
    for raw in path.read_text().splitlines():
        s = raw.strip()
        if s.startswith("#"):
            lines.append(s[1:].strip())
        elif s:
            break
    return " ".join(lines)


def run_file(ctx: Ctx, path: Path, args: list[str], depth: int = 0) -> None:
    for raw in read_lines(path):
        tokens = shlex.split(raw, comments=True)
        if not tokens:
            continue
        try:
            dispatch(ctx, tokens, args, depth)
        except Fail as exc:
            raise Fail(f"{path.name}:{raw.strip()}\n      {exc}")


# ------------------------------------------------------------------------------------------------
# discovery: what this DSL can do, as data (client.sh --ops forwards it; the TS layer reads it)
# ------------------------------------------------------------------------------------------------
def inventory() -> dict:
    def files(directory: Path, ext: str) -> list[dict]:
        out = []
        if directory.exists():
            for p in sorted(directory.glob(f"*{ext}")):
                out.append({"name": p.stem, "path": str(p.relative_to(ROOT)),
                            "doc": doc_of(p), "lines": len(read_lines(p))})
        return out

    return {
        "program": "client-actions.py",
        "verbs": [{"name": v["name"], "args": v["args"], "summary": v["summary"]} for v in VERBS],
        "actions": files(ACTIONS, ".txt"),
        "tests": files(TESTS, ".test"),
        "spots": [{"name": n, "x": s["x"], "y": s["y"], "button": s["button"], "doc": s["doc"]}
                  for n, s in sorted(load_spots(SPOTS).items())],
        "licence_rows": load_rows(LICENCE_ROWS),
        "tables": {"spots": str(SPOTS.relative_to(ROOT)), "licence_rows": str(LICENCE_ROWS.relative_to(ROOT))},
    }


# ------------------------------------------------------------------------------------------------
# selftest: the parser, the tables and the expansion, with no docker and no slice
# ------------------------------------------------------------------------------------------------
def selftest() -> int:
    fails: list[str] = []
    sandbox = Path(tempfile.mkdtemp(prefix="client-actions-selftest."))
    (sandbox / "tools/client-testing/actions").mkdir(parents=True)
    (sandbox / "tools/client-testing/tests").mkdir(parents=True)
    (sandbox / "tools/client-testing/spots.txt").write_text(
        "# name     x    y    button   # doc\n"
        "realm-row   648  186  left     # the realm list row\n"
        "mailbox     190  145  right    # the mailbox gobject\n")
    (sandbox / "tools/client-testing/licence-rows.txt").write_text(
        "# name   row\nKath     1\nAmelia   2\n")
    (sandbox / "tools/client-testing/actions/character-select.txt").write_text(
        "# args: <row|name> - the licence picker row to land on\n"
        "list-pick $1\n"
        "action realm-select\n")
    (sandbox / "tools/client-testing/actions/realm-select.txt").write_text(
        "click @realm-row\n"
        "click @realm-row\n"
        'type "ok"   # the doc comment must not reach the command\n'
        "click @realm-row right\n")
    (sandbox / "tools/client-testing/tests/enters-world.test").write_text(
        "# enters-world - the login flow\n"
        "launch\n"
        "character-select Amelia\n"
        "wait-bar 30\n")

    def plan(lines: list[str], args: list[str]) -> list[list[str]]:
        """Expand and return the argv of every command, without the script's own path (so a case reads
        as ["<slice>", "<op>", ...] and the expectation does not depend on where the sandbox is)."""
        ctx = Ctx(slice="selftest", dry_run=True, quiet=True, root=sandbox)
        for raw in lines:
            run_file(ctx, sandbox / "tools/client-testing/tests" / raw, args) if raw.endswith(".test") \
                else dispatch(ctx, shlex.split(raw, comments=True), args, 0)
        return [[a.replace(str(sandbox) + "/", "") for a in argv] for argv in ctx.trace]

    def expect(got, want, what):
        if got != want:
            fails.append(f"{what}\n      got:  {got}\n      want: {want}")

    # the test file, end to end: launch, the action it names (with its argument), the bar wait, the
    # assert and the shot - the whole recorded login flow, in order
    expect(plan(["enters-world.test"], []), [
        ["client.sh", "selftest", "launch"],
        ["client.sh", "selftest", "key", "Down"],
        ["client.sh", "selftest", "key", "Return"],
        ["client.sh", "selftest", "click", "648", "186", "left"],
        ["client.sh", "selftest", "click", "648", "186", "left"],
        ["client.sh", "selftest", "type", "ok"],
        ["client.sh", "selftest", "click", "648", "186", "right"],
        ["client.sh", "selftest", "read", "--wait-for", "version=1", "--timeout", "30"],
    ], "the seeded login flow expands to the recorded taps and clicks")

    # the raw verbs, the tables and the error paths
    expect(plan(["click @mailbox"], []), [["client.sh", "selftest", "click", "190", "145", "right"]],
           "a spot brings its recorded button")
    expect(plan(["click @mailbox left"], []), [["client.sh", "selftest", "click", "190", "145", "left"]],
           "an explicit button overrides the spot's")
    expect(plan(["click 10 20"], []), [["client.sh", "selftest", "click", "10", "20", "left"]],
           "a pixel pair clicks left by default")
    expect(plan(["move @mailbox"], []), [["client.sh", "selftest", "move", "190", "145"]], "move takes a spot")
    expect(plan(["launch --no-wait"], []), [["client.sh", "selftest", "launch", "--no-wait"]],
           "launch --no-wait passes through (the glue client's launch - it reaches no world socket)")
    expect(plan(["launch 40"], []), [["client.sh", "selftest", "launch", "--wait", "40"]],
           "a bare launch argument is the wait in seconds")
    expect(plan(["wait-screen login-glue 60"], []),
           [["client.sh", "selftest", "screen", "--wait-for", "login-glue", "--timeout", "60"]],
           "wait-screen names a login-glue frame instead of sleeping")
    expect(plan(["key shift+i"], []), [["client.sh", "selftest", "key", "shift+i"]], "a chord stays one chord")
    expect(plan(["key a b"], []), [["client.sh", "selftest", "key", "a", "b"]],
           "two keys are two taps in one call (client.sh's own rule)")
    expect(plan(['type "/wth ui select MailFrame"'], []),
           [["client.sh", "selftest", "type", "/wth ui select MailFrame"]], "a quoted text is one command")
    expect(plan(["list-pick Kath"], []), [["client.sh", "selftest", "key", "Return"]],
           "list-pick resolves a recorded name to its row")
    expect(plan(["list-pick 2"], []), [["client.sh", "selftest", "key", "Down"], ["client.sh", "selftest", "key", "Return"]],
           "list-pick counts Down from the top")
    expect(plan(["action realm-select"], []), [
        ["client.sh", "selftest", "click", "648", "186", "left"],
        ["client.sh", "selftest", "click", "648", "186", "left"],
        ["client.sh", "selftest", "type", "ok"],
        ["client.sh", "selftest", "click", "648", "186", "right"],
    ], "`action` composes another file, whose own lines are traced")
    expect(plan(["spot tmp 5 6 right", "click @tmp"], []),
           [["client.sh", "selftest", "click", "5", "6", "right"]], "a spot defined in the run is usable at once")
    # stack.sh's db op starts mysql with no default schema, so the verbs select one; a query that needs
    # another schema says `USE <db>;` itself and wins (the statements run in order).  assert-db also
    # asks for batch output, because mysql prints the column header before the value otherwise.
    expect(plan(['assert-db "SELECT 1" == 1'], []),
           [["stack.sh", "db", "--batch", "selftest", "USE `characters`; SELECT 1"]],
           "assert-db runs its query in the characters schema (the comparison is a dry-run pass)")
    expect(plan(['db "USE world; SELECT 1"'], []),
           [["stack.sh", "db", "selftest", "USE `characters`; USE world; SELECT 1"]],
           "a query can pick its own schema")
    expect(plan(['wait-db "SELECT online FROM characters WHERE guid=8" == 0 60'], []),
           [["stack.sh", "db", "--batch", "selftest", "USE `characters`; SELECT online FROM characters WHERE guid=8"]],
           "wait-db reads the same batch capture (its poll is a dry-run pass)")
    expect(plan(["sleep 2"], []), [["sleep", "2.0"]], "sleep is a host step")
    expect(plan(["wait-log 'sending mail' 2 30"], []),
           [["tools/observe/observe", "selftest", "wait", "--log", "Server.log", "--grep", "sending mail",
             "--count", "2", "--from", "now", "--timeout", "30"]], "wait-log asks observe for NEW lines")
    expect(plan(["wait-log foo"], []),
           [["tools/observe/observe", "selftest", "wait", "--log", "Server.log", "--grep", "foo",
             "--count", "1", "--from", "now", "--timeout", "60"]], "wait-log defaults to count 1, 60s")
    expect(plan(["console server info"], []),
           [["tools/observe/observe", "selftest", "console", "server info"]], "console is one observe line")
    # a scenario outside tools/client-testing/tests: a path with a '/' resolves from the caller's cwd
    (sandbox / "scn").mkdir()
    (sandbox / "scn/mine.test").write_text("sleep 1\n")
    here = os.getcwd()
    os.chdir(sandbox)
    try:
        expect(action_path(sandbox / "tools/client-testing/tests", "scn/mine.test"), Path("scn/mine.test"),
               "a relative path to a test outside the tests dir resolves")
        expect(action_path(sandbox / "tools/client-testing/tests", "scn/mine"), Path("scn/mine.test"),
               "the extension is optional on a path")
    finally:
        os.chdir(here)

    def must_fail(line: str, needle: str) -> None:
        try:
            plan([line], [])
        except Fail as exc:
            if needle not in str(exc):
                fails.append(f"{line!r} failed with the wrong message: {exc}")
            return
        fails.append(f"{line!r} should have failed ({needle})")

    must_fail("fly 3", "unknown verb")
    must_fail("click @nowhere", "unknown spot")
    must_fail("list-pick Nobody", "neither a row number nor a recorded name")
    must_fail("key", "needs <chord...>")
    must_fail("wait-for", "needs <field>=<value>")
    must_fail("wait-screen nowhere", "unknown screen state")
    must_fail("assert ui_sel_enabled = 1", "unknown operator")
    must_fail("action realm-select $1", "referenced but only")   # the argument check, not the action
    must_fail("no-such-action", "unknown verb or action")
    must_fail("expect target name = X", "unknown operator")
    must_fail("expect 'GetZoneText()' x == y", "neither a get verb")

    # expect: the path walker over a recorded questlog reply, then the round trip against a fake
    # console/observe that answers with recorded lines - pass, mismatch, ok=0, refusal and silence, each
    # leaving its raw lines in the evidence file
    qlog = [{"questID": 26391, "title": "Extinguishing Hope", "isComplete": False,
             "objectives": [{"text": "Hay", "finished": True, "numFulfilled": 8, "numRequired": 8}]},
            {"questID": 54, "title": "Report to Goldshire", "isComplete": True, "objectives": []}]
    for p, want in (("#", 2), ("[1].title", "Report to Goldshire"), ("[questID=54].isComplete", True),
                    ("[0].objectives[0].numFulfilled", 8), ("$[-1].questID", 54), ("$", qlog)):
        expect(json_path(qlog, p), want, f"json_path {p}")
    for p in ("[2]", "[0].nope", "[questID=1]", "[0].title.x", "[a b]"):
        try:
            json_path(qlog, p)
            fails.append(f"json_path {p!r} should have failed")
        except Fail:
            pass

    class FakeWth(Ctx):
        reply = ""                                    # the Server.log line the fake observe prints

        def shell(self, argv, capture=False):
            self.trace.append(list(argv))
            if argv[2] == "console" and "Nobody" in argv[3]:
                return "wth: player 'Nobody' is not online\n"
            if argv[2] == "console":
                return "wth req=17 -> Rayna (" + argv[3].split()[2] + ")\n"
            if not self.reply:
                raise Fail("command failed (1): observe wait (timeout)")
            return f"matched x1 after 0s (Server.log)\n{self.reply}\n"

    line17 = "2026-10-23_10:00:00 INFO WTH reply req=17 player=Rayna ok={} json={}"
    for reply, line, verdict in (
            (line17.format(1, json.dumps(qlog)), "expect questlog '[questID=54].isComplete' == true", "PASS"),
            (line17.format(1, '{"exists":true,"name":"Andra"}'), "expect target name == Hogger", "FAIL"),
            (line17.format(0, '{"err":"boom"}'), "expect 'eval return 1' 'results[0]' == 1", "FAIL"),
            (line17.format(0, '{"err":"boom"}'), "expect 'eval return 1' '$ok' == 0", "PASS"),
            ("", "expect ping pong == true 1", "FAIL"),
            ("", "expect ping pong == true", "FAIL refused")):
        ctx = FakeWth(slice="selftest", dry_run=False, quiet=True, root=sandbox)
        ctx.wth_char = "Nobody" if verdict == "FAIL refused" else "Rayna"
        ctx.reply, ctx.evidence = reply, sandbox / "ev.log"
        if ctx.evidence.exists():
            ctx.evidence.unlink()
        try:
            dispatch(ctx, shlex.split(line, comments=True), [], 0)
            got = "PASS"
        except Fail:
            got = "FAIL"
        log = ctx.evidence.read_text() if ctx.evidence.exists() else ""
        expect(got, verdict.split()[0], f"{line} ({reply[-40:]!r})")
        if reply and reply not in log:
            fails.append(f"{line}: the evidence file lacks the raw reply line\n{log}")
        if f"= {verdict}" not in log:
            fails.append(f"{line}: the evidence file lacks '= {verdict}'\n{log}")
    req = plan(["wth-char Rayna", "expect 'eval return {z=GetZoneText()}' 'results[0].z' == Elwynn"], [])
    expect(req, [["tools/observe/observe", "selftest", "console", ".wth eval Rayna return {z=GetZoneText()}"]],
           "expect's dry run asks .wth eval and waits for nothing")

    # the inventory the tool devices read: every verb documented, the tables and the files present
    inv = inventory()
    if not inv["verbs"] or any(not v["summary"] for v in inv["verbs"]):
        fails.append("inventory: a verb has no summary (it is what the tool devices show)")
    if {a["name"] for a in inv["actions"]} < {"character-select", "realm-select"}:
        fails.append("inventory: the seeded actions are missing from --schema")
    if {t["name"] for t in inv["tests"]} < {"enters-world"}:
        fails.append("inventory: the seeded tests are missing from --schema")
    if not os.environ.get("CLIENT_ACTIONS_SELFTEST_KEEP"):
        for p in sorted(sandbox.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        sandbox.rmdir()

    for f in fails:
        print("FAIL:", f, file=sys.stderr)
    print("selftest:", "ok" if not fails else f"{len(fails)} failure(s)")
    return 0 if not fails else 1


# ------------------------------------------------------------------------------------------------
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="client-actions.py", add_help=True)
    ap.add_argument("--slice", default="")
    ap.add_argument("--dry-run", action="store_true", help="print the commands instead of running them")
    ap.add_argument("--quiet", action="store_true", help="only the commands' own output")
    ap.add_argument("--list", action="store_true", help="list the actions and tests")
    ap.add_argument("--schema", action="store_true", help="this DSL as JSON (what client.sh --ops forwards)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("mode", nargs="?", default="")
    ap.add_argument("name", nargs="?", default="")
    ap.add_argument("args", nargs="*")
    opts, extra = ap.parse_known_args(argv)
    opts.args += extra

    if opts.selftest:
        return selftest()
    if opts.schema:
        print(json.dumps(inventory(), indent=2))
        return 0
    if opts.list or not opts.mode:
        inv = inventory()
        print("actions (./client.sh <slice> client-actions <name> [args]):")
        for a in inv["actions"]:
            print(f"  {a['name']:<24} {a['doc']}")
        print("tests (./client.sh <slice> run-test <name>):")
        for t in inv["tests"]:
            print(f"  {t['name']:<24} {t['doc']}")
        print("verbs (one per line inside an action or test):")
        for v in inv["verbs"]:
            print(f"  {v['name']:<12} {v['args']:<34} {v['summary']}")
        print("\nspots (recorded pixels, spots.txt):")
        for s in inv["spots"]:
            print(f"  @{s['name']:<16} {s['x']:>5},{s['y']:<5} {s['button']:<6} {s['doc']}")
        return 0

    if opts.mode not in ("action", "test"):
        print(f"error: mode must be action|test (got {opts.mode!r})", file=sys.stderr)
        return 2
    if not opts.slice:
        print("error: --slice is required (or run me through ./client.sh <slice> ...)", file=sys.stderr)
        return 2
    if opts.mode == "action":
        directory = ACTIONS
    else:
        directory = TESTS
    try:
        path = action_path(directory, opts.name)
    except Fail as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    ctx = Ctx(slice=opts.slice, dry_run=opts.dry_run, quiet=opts.quiet)
    # `expect` writes every .wth request and reply here, raw; the file exists only if one ran.
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    ctx.evidence = ROOT / "stacks/active" / opts.slice / "client-evidence" / f"{path.stem}-{stamp}.wth.log"
    ctx.evidence_head = f"# {opts.mode} {path} (slice {opts.slice}, {stamp})"
    print(f"=== {opts.mode} {opts.name}"
          + (f" {' '.join(shlex.quote(a) for a in opts.args)}" if opts.args else "")
          + f" (slice {opts.slice}{', dry run' if opts.dry_run else ''}) ===")
    try:
        run_file(ctx, path, opts.args)
    except Fail as exc:
        print(f"\nFAIL {opts.name}: {exc}", file=sys.stderr)
        if ctx.evidence.exists():
            print(f"evidence: {ctx.evidence}", file=sys.stderr)
        return 1
    print(f"\nok {opts.mode} {opts.name}: {len(ctx.trace)} command(s)")
    if ctx.evidence.exists():
        print(f"evidence: {ctx.evidence}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
