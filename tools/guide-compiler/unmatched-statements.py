#!/usr/bin/env python3
"""Name the UPDATE, DELETE and INSERT statements of a SQL file that matched no row.

usage: mysql -vv < FILE | unmatched-statements.py FILE

Reads what `mysql -vv` prints for FILE on stdin: one `Query OK, N rows affected` per statement, with `Rows matched: N`
under an UPDATE and `Records: N` under an INSERT. The matched count decides, so a file applied a second time, which
changes nothing, reports nothing. Two kinds of DELETE are expected to match no row and are left out: one that an INSERT
into the same table follows in the same block (the statements up to the next blank line), and one of the rows that hang
on a step (its points, path and jumps). Always exits 0: the file's own errors are mysql's.
"""

import re
import sys

STEP_CHILD_TABLES = {"bot_guide_step_point", "bot_guide_step_path", "bot_guide_step_jump"}
ECHO_RULE = "-" * 14
RESULT_RE = re.compile(r"^Query OK, (\d+) rows? affected|^Rows matched: (\d+)|^Records: (\d+)")
TOKEN_RE = re.compile(r"'(?:[^'\\]|\\.|'')*'|`[^`]*`|--[^\n]*|;|[^';`-]+|-", re.S)
TARGET_RE = re.compile(r"(UPDATE|DELETE\s+FROM|INSERT\s+(?:IGNORE\s+)?INTO|REPLACE\s+INTO)\s+`?(\w+)`?|DELETE\s+(\w+)\s+FROM\s", re.I)
QUEST_RE = re.compile(r"quest_id`?\s*(?:=|IN\s*\()\s*([\d,\s]+)", re.I)


def statements(sql):
    """`[(line number, block number, text)]` of the statements; comments are blanked, a blank line ends a block."""
    out, text, line, start, block, blank = [], "", 1, None, 0, False
    for m in TOKEN_RE.finditer(sql):
        tok = m.group(0)
        if tok == ";":
            if text.strip():
                out.append((start, block, text.strip()))
            text, start = "", None
        elif not tok.startswith("--"):
            if start is None:
                if re.search(r"\n[ \t]*\n", ("\n" if blank else "") + tok[:len(tok) - len(tok.lstrip())]):
                    block += 1
                if tok.strip():
                    start = line + tok[:len(tok) - len(tok.lstrip())].count("\n")
            text += tok
        blank = tok.endswith("\n")
        line += tok.count("\n")
    if text.strip():
        out.append((start, block, text.strip()))
    return out


def target(text):
    """`(verb, table)` of a statement, or None when it is no UPDATE, DELETE, INSERT or REPLACE."""
    m = TARGET_RE.match(text)
    if not m:
        return None
    if m.group(3):      # DELETE alias FROM `table` alias
        named = re.search(r"(?:FROM|JOIN)\s+`?(\w+)`?\s+(?:AS\s+)?%s\b" % m.group(3), text, re.I)
        return "DELETE", named.group(1) if named else m.group(3)
    return m.group(1).split()[0].upper(), m.group(2)


def matched_counts(output):
    """The rows each statement matched, in order. mysql echoes what it sends between two lines of dashes, and sends a
    comment line as a statement of its own: the result of an echo without SQL is left out."""
    counts, echo, sql = [], False, True
    for line in output:
        if line.rstrip("\n") == ECHO_RULE:
            echo = not echo
            sql = sql and not echo
        elif echo:
            sql = sql or bool(line.strip()) and not line.lstrip().startswith("--")
        elif sql and (m := RESULT_RE.match(line)):
            if m.group(1) is not None:
                counts.append(int(m.group(1)))
            elif counts:
                counts[-1] = max(counts[-1], int(m.group(2) or m.group(3)))
    return counts


def unmatched(stmts, counts):
    """The statements that matched no row and are not expected to."""
    out = []
    for i, ((line, block, text), n) in enumerate(zip(stmts, counts)):
        what = target(text)
        if n or what is None:
            continue
        verb, table = what
        if verb == "DELETE" and (table in STEP_CHILD_TABLES or any(
                b == block and target(t) in (("INSERT", table), ("REPLACE", table)) for _l, b, t in stmts[i + 1:])):
            continue
        out.append((line, text))
    return out


def main():
    with open(sys.argv[1], encoding="utf-8") as fh:
        stmts = statements(fh.read())
    counts = matched_counts(sys.stdin)
    if len(counts) != len(stmts):
        print(f"unmatched statements: unknown, mysql gave {len(counts)} result(s) for {len(stmts)} statement(s)")
        return
    found = unmatched(stmts, counts)
    print(f"statements that matched no row: {len(found)} of {len(stmts)}")
    for line, text in found:
        quests = sorted({int(q) for m in QUEST_RE.finditer(text) for q in re.findall(r"\d+", m.group(1))})
        print(f"  line {line}, quest {','.join(map(str, quests)) or '-'}: {text.splitlines()[0]}")


if __name__ == "__main__":
    main()
