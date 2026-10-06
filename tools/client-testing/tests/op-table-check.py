#!/usr/bin/env python3
"""op-table-check.py - the cross-file contract between `client.sh` and the client-testing DSL.

Run by `tools/client-testing/tests/selftest.sh`; needs no stack (it only asks client.sh to print its
table).  Four things no single file can check about itself:

  1. `./client.sh --ops` answers with the JSON surface (ops, the DSL inventory, the tables) - the
     `wow_client` device reads it at load, and so does every agent-facing doc's pointer.
  2. `CLIENT_OPS` (what `--help` prints and what `--ops` publishes) and the dispatch `case` arms in
     `client.sh` name the same ops.  An arm without a row is invisible to the model; a row without an
     arm is a promise the script does not keep.  Only the *column-0* case labels count: the labels
     inside the `up|down|restart` group are indented, so a naive grep lists them as ops.
  3. Every `CLIENT_OPS` row is exactly `op|args|summary`.  A stray `|` in an args string (the very
     notation args used to use for alternatives, `[left|middle|right]`) splits the row and silently
     truncates both the help line and the device's args column.
  4. Every verb and action named by `tools/client-testing/tests/*.test` exists.  The DSL resolves test
     lines at run time - i.e. in front of a live client, which is the worst place for a typo - and
     this checks the files that ship.

Exit 0 when every check holds, 1 otherwise; one `ok`/`FAIL` line per check on stdout.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
client_sh = REPO / "client.sh"

ok = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global ok
    ok = ok and bool(cond)
    line = ("ok    " if cond else "FAIL  ") + name
    if not cond and extra:
        line += f"\n      {extra}"
    print(line)


def main() -> int:
    # 1. the CLI answers with its surface
    probe = subprocess.run(["./client.sh", "--ops"], cwd=REPO, capture_output=True, text=True)
    try:
        surface = json.loads(probe.stdout)
        assert surface["ops"] and surface["dsl"]["verbs"] and surface["dsl"]["tables"]
    except Exception as exc:  # noqa: BLE001 - report the shape, never raise out of the check
        check("./client.sh --ops answers with valid JSON (ops + the DSL inventory)", False, repr(exc))
        return 1
    check("./client.sh --ops answers with valid JSON (ops + the DSL inventory, tables)", True)

    text = client_sh.read_text()

    # 2. the table and the dispatch arms agree
    body = re.search(r'^case "\$\{1:-status\}" in\n(.*?)\nesac$', text, re.M | re.S)
    labels = re.findall(r"^([a-z][a-z0-9|-]*)\)", body.group(1), re.M) if body else []
    arms = {name for label in labels for name in label.split("|")}
    table = [row["op"] for row in surface["ops"]]
    check(
        f"CLIENT_OPS and the dispatch arms name the same {len(table)} ops",
        set(table) == arms and len(table) >= 15,
        "undispatched: " + " ".join(sorted(set(table) - arms))
        + " | undocumented: " + " ".join(sorted(arms - set(table))),
    )

    # 3. every row is op|args|summary
    block = re.search(r"CLIENT_OPS=\((.*?)\n\)", text, re.S)
    rows = re.findall(r'^\s*"([^"]*)"\s*$', block.group(1), re.M) if block else []
    bad_rows = [r for r in rows if r.count("|") != 2]
    check(
        "every CLIENT_OPS row is op|args|summary (a '|' inside args would truncate it)",
        bool(rows) and not bad_rows,
        "; ".join(bad_rows[:3]) or f"{len(rows)} rows parsed",
    )

    # 4. the shipped tests name only verbs, tests and actions that exist
    verbs = {v["name"] for v in surface["dsl"]["verbs"]}
    actions = {a["name"] for a in surface["dsl"]["actions"]}
    tests = {t["name"] for t in surface["dsl"]["tests"]}
    # a line's first word is a verb, or an action/test invoked by its own name (the DSL expands those
    # inline, which is why `character-select Amelia` is a legal line in tests/enters-world.test)
    callable_names = verbs | actions | tests
    named = {"test": tests, "action": actions}
    unknown: list[str] = []
    for test in sorted((REPO / "tools/client-testing/tests").glob("*.test")):
        for lineno, raw in enumerate(test.read_text().splitlines(), 1):
            words = raw.strip().split()
            if not words or words[0].startswith("#"):
                continue
            verb = words[0]
            where = f"{test.name}:{lineno}"
            if verb not in callable_names:
                unknown.append(f"{where}: unknown verb {verb!r} ({raw.strip()})")
            elif verb in named and (len(words) < 2 or words[1] not in named[verb]):
                arg = words[1] if len(words) > 1 else ""
                unknown.append(f"{where}: {verb} {arg!r} is not a known {verb}")
    check("every test line names a verb/test/action that exists", not unknown, "\n      ".join(unknown[:5]))

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
