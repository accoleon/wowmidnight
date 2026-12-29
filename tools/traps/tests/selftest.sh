#!/usr/bin/env bash
# traps reads docs/traps.md: the columns, the search, one trap's whole text, and an id on every trap of the real file.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$ROOT/tools/tests/harness.sh"
T="$(mktemp)"; trap 'rm -f "$T"' EXIT
cat >"$T" <<'MD'
# Traps
## First section
- `one-id` **A rule over
  two lines.** Its symptom.
  - a nested point
- `two-id` **Another rule.** Its oracle.

## Second section
- `three-id` **Last rule.**
MD
traps() { "$ROOT/tools/traps/traps" --file "$T" "$@"; }
check "list: id, section, rule on one line" "one-id | First section | A rule over two lines." "$(traps list | head -1)"
check "search reads the text" "two-id | First section | Another rule." "$(traps search ORACLE)"
check "search reads the section" "three-id | Second section | Last rule." "$(traps search 'second sec')"
contains "show keeps the nested point" "a nested point" "$(traps show one-id)"
absent "show ends at the next trap" "Another rule" "$(traps show one-id)"
traps show nope >/dev/null 2>&1; check "an unknown id is exit 2" 2 "$?"
traps search nothing-has-this >/dev/null; check "no match is exit 1" 1 "$?"
# shellcheck disable=SC2016  # the backticks are the ids' own
check "every trap of docs/traps.md has an id" "" "$(grep '^- ' "$ROOT/docs/traps.md" | grep -v '^- `[a-zA-Z0-9-]*` \*\*')"
check "no id is used twice" "" "$("$ROOT/tools/traps/traps" list | cut -d' ' -f1 | sort | uniq -d)"
finish traps
