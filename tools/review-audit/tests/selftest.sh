#!/usr/bin/env bash
# review-audit selftest (item 724): the fixture plants one case per rule; run from anywhere.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
TOOL="$HERE/../review-audit"
FX="$HERE/fixtures"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export RUNTIME_ROOT="$TMP/rt"
FAIL=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1: expected [$2], got [$3]"; FAIL=1; fi; }
contains() { case "$3" in *"$2"*) echo "PASS  $1" ;; *) echo "FAIL  $1: [$2] not in output"; FAIL=1 ;; esac; }

OUT=$("$TOOL" audit "$FX/run.jsonl" --handback "$FX/handback.md" --item 9 --repo "$TMP" --save) || { echo "FAIL  audit exited $?"; exit 1; }
J=$(cat "$RUNTIME_ROOT/roadmap/audits/9.json")
q() { python3 -c "import json,sys;d=json.loads(sys.argv[1]);print($2)" "$J"; }

# (a) waits
check "one wait, 5.0 min" "1 5.0" "$(q x 'len(d["waits"]["calls"]), d["waits"]["calls"][0]["min"]')"
check "the wait names what it awaited, read later" "/tmp/job9.log True" "$(q x 'd["waits"]["calls"][0]["awaited"], d["waits"]["calls"][0]["read_later"]')"
contains "waits footer" "waits: 5.0 min of 7.2 min wall (70%) in 1 poll/wait calls" "$OUT"
# (b) claims
check "a count traced by N matching lines in one output" "traced" "$(q x '[c["status"] for c in d["claims"] if c["text"].startswith("3x")][0]')"
check "pass/fail traced by the check run, not the brief read" "traced" "$(q x '[c["status"] for c in d["claims"] if c["text"]=="check: 1 passed, 0 failed"][0]')"
check "a line only in a brief read and a grep pattern (count 0) is UNTRACED" "UNTRACED U1" "$(q x '[(c["status"],c.get("label")) for c in d["claims"] if "phantom" in c["text"]][0][0], [(c["status"],c.get("label")) for c in d["claims"] if "phantom" in c["text"]][0][1]')"
check "an invented count is UNTRACED" "U2" "$(q x '[c.get("label") for c in d["claims"] if c["text"].startswith("7x")][0]')"
check "the run's command is cited, not a claim" "1" "$(q x 'len(d["cited"])')"
check "Do not touch and Run timeline are not claim sources" "0" "$(q x 'sum(1 for c in d["claims"]+d["cited"] if "never claim" in c["text"] or "timeline lines" in c["text"])')"
check "untraced labels" "['U1', 'U2']" "$(q x 'd["untraced"]')"
# (c) acceptance edits
check "only the pre-existing check file is an acceptance edit" "A1 docs/evidence/x/old.check" "$(q x '" ".join(e["label"]+" "+e["file"] for e in d["acceptance_edits"])')"
contains "headline" "audit: waits 70% (5.0/7.2 min), 2 UNTRACED claims, 1 acceptance edits" "$OUT"

# no timestamps (a pi transcript): waits says so, the rest still runs
python3 -c "import json,sys
for l in open(sys.argv[1]):
    e=json.loads(l); e.pop('timestamp',None); print(json.dumps(e))" "$FX/run.jsonl" >"$TMP/nots.jsonl"
contains "no timestamps" "waits: no timestamps in this transcript" "$("$TOOL" audit "$TMP/nots.jsonl" --handback "$FX/handback.md" --repo "$TMP")"

if [ "$FAIL" = 0 ]; then echo "selftest OK"; else echo "selftest FAILED"; exit 1; fi
