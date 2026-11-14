"""The one parser of a live-verification plan's steps: `roadmap vplan check` validates a plan with it and the
queue drainer (tools/queue/drain verify) runs the plan with it, so a plan that passes the check runs as written."""
from __future__ import annotations

import os
import re
import subprocess

STEP_RE = re.compile(r"(?m)^\s*(\d+)[.)]\s+")   # a numbered step: `1. ` or `1) ` at line start
EXPECTED_RE = re.compile(r"expected[:,\s]", re.I)


def plan_steps(body):
    """[(n, text)]: the numbered steps; prose before step 1 is not a step and is never run or judged."""
    parts = STEP_RE.split(body)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def first_command(text):
    """The first fenced block's body, else the first backticked span; None without either."""
    fence = re.search(r"```[^\n]*\n(.*?)```", text, re.S)
    return fence.group(1).strip() if fence else (re.search(r"`([^`\n]+)`", text) or [None, None])[1]


def split_step(text):
    """(command, expected): the step's first command before its "expected", and the text the output is judged
    against ("" without one; the check refuses that step). A step that writes "Expected ..." before its command
    runs that command and is judged against the whole step."""
    m = EXPECTED_RE.search(text)
    head, exp = (text[:m.start()], text[m.end():]) if m else (text, "")
    cmd = first_command(head)
    if not cmd and m:
        cmd, exp = first_command(text), text
    return cmd, exp.strip()


def step_errors(body):
    """Per-step findings of an auto plan: no numbered step, or a step without its own command or its own
    expected text (the drainer judges each step's output against that step's expected text alone)."""
    steps = plan_steps(body)
    if not steps:
        return ["an auto plan has no numbered steps (`1. ` at line start - the drainer runs each step's first "
                "command, so a bullet list runs its first backticked word)"]
    errors = []
    no_cmd, no_exp = [], []
    for n, text in steps:
        cmd, exp = split_step(text)
        if not cmd:
            no_cmd.append(str(n))
        if not exp:
            no_exp.append(str(n))
    if no_cmd:
        errors.append(f"auto plan step(s) {', '.join(no_cmd)} have no command (a fenced block or a `backticked` "
                      "span) - the live watch is not a step: drain runs it before the plan")
    if no_exp:
        errors.append(f"auto plan step(s) {', '.join(no_exp)} have no expected text of their own (`Expected: ...` "
                      "in the step)")
    return errors


# ---- the dry-run of a plan's `observe <target> db` queries (item 715)
OBSERVE_DB_RE = re.compile(r"\bobserve\s+[\w.-]+\s+db\b")
_SELECT_RE = re.compile(r"(select|with)\b", re.I)
_WRITE_WORD_RE = re.compile(r"\b(insert|update|delete|replace|drop|alter|create|truncate|into|call|grant|lock)\b", re.I)
DRY_RUN_TIMEOUT = 15


def _token(text, i):
    """(token, next index) of the shell word at i (quotes removed); (None, i) at the end of the text."""
    n = len(text)
    while i < n and text[i] in " \t\n\\":
        i += 1
    if i >= n:
        return None, i
    out = []
    while i < n and text[i] not in " \t\n`":
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                if c == '"' and text[j] == "\\" and j + 1 < n:
                    j += 1
                out.append(text[j])
                j += 1
            if j >= n:
                return None, n   # an unterminated quote: unparsable
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), i


def observe_queries(body):
    """[(database, sql)]: every `observe <target> db [--database X] SQL` invocation anywhere in the plan (fenced
    blocks, backticked spans, every step); a quoted or unquoted SQL word, `--database X` / `--database=X` before or
    after it. What cannot be parsed is skipped."""
    found = []
    for m in OBSERVE_DB_RE.finditer(body):
        i, db, sql = m.end(), "characters", None
        for _ in range(4):
            tok, i = _token(body, i)
            if tok is None:
                break
            if tok == "--database":
                tok, i = _token(body, i)
                if tok is None:
                    break
                db = tok
            elif tok.startswith("--database="):
                db = tok.split("=", 1)[1]
            elif tok.startswith("--"):
                continue
            elif sql is None:
                sql = tok
            else:
                break
        if sql and sql.strip():
            found.append((db, sql.strip()))
    return found


def is_select(sql):
    """True for one read-only SELECT / WITH ... SELECT statement (the only kind the dry-run explains)."""
    stmt = sql.strip().rstrip(";").strip()
    if ";" in stmt or "--" in stmt or "/*" in stmt or not _SELECT_RE.match(stmt):
        return False
    if stmt[:4].lower() == "with" and "select" not in stmt.lower():
        return False
    return not _WRITE_WORD_RE.search(stmt)


def observe_explain(database, sql, root=None):
    """(rc, output) of `observe live db --database DB "EXPLAIN SQL"`; (None, reason) when it cannot run in time."""
    root = root or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    cmd = [os.path.join(root, "tools/observe/observe"), "live", "db", "--database", database,
           "EXPLAIN " + sql.strip().rstrip(";")]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=DRY_RUN_TIMEOUT, cwd=root)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def dry_run_warnings(body, runner=observe_explain):
    """[str]: one `warn: plan query n (db): ERROR ...: sql` per SELECT that the live DB refuses to EXPLAIN; one
    note instead when the live DB cannot be reached (no mysql `ERROR nnnn` line). Never runs a non-SELECT."""
    out = []
    for n, (db, sql) in enumerate(observe_queries(body), 1):
        if not is_select(sql):
            continue
        rc, text = runner(db, sql)
        err = next((ln.strip() for ln in (text or "").splitlines() if re.search(r"ERROR \d+", ln)), None)
        if err:
            short = " ".join(sql.split())
            out.append(f"warn: plan query {n} ({db}): {err}: {short[:100]}{'...' if len(short) > 100 else ''}")
        elif rc != 0:
            return ["note: the plan's observe db queries were not dry-run (live DB unreachable)"]
    return out
