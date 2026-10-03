#!/usr/bin/env bash
#
# selftest.sh - the trap-query CLI contract, offline (no docker, no network, no bun needed).
#
#   list                 -> ranked enforced > guard > advisory > obsolete; --status/--anchor filter
#   list --fields        -> column projection; a bad field name = usage (exit 2)
#   search               -> regex over id/anchor/why/guard/test; bad regex = exit 2
#   show                 -> the record plus its narrative section, sliced by `anchor`
#   show --no-narrative  -> the record only
#   show <missing>       -> exit 2
#   vocab                -> the closed status enum + fields
#   --root before/after  -> both resolve
#   check                -> needs the registry validator (exit 2 when it cannot run)
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../traps"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
F="$TMP/fixture"
mkdir -p "$F/tools/traps" "$F/docs"

cat >"$F/tools/traps/registry.jsonl" <<'JSONL'
{"id": "zz-advisory", "anchor": "Second section", "status": "advisory", "why": "no signal to guard"}
{"id": "aa-enforced", "anchor": "First section", "status": "enforced", "guard": "g.sh", "test": "t.sh", "why": "the guard exists"}
{"id": "mm-guard", "anchor": "First section", "status": "guard", "guard": "h.ts", "why": "a code path removes it"}
JSONL

cat >"$F/docs/traps.md" <<'MD'
# Traps

## First section

- **the first hazard.** narrative line one
  continues here.

- **the second hazard.** narrative line two.

## Second section

- **the third hazard.** narrative line three.
MD

FAILED=0
check() { # name expected actual
    if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected: %s\n      actual  : %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi
}
contains() { # name needle haystack
    case "$3" in
        *"$2"*) printf 'PASS  %s\n' "$1" ;;
        *) printf 'FAIL  %s\n      missing: %s\n      in     : %s\n' "$1" "$2" "$3" >&2; FAILED=1 ;;
    esac
}
absent() { # name needle haystack
    case "$3" in
        *"$2"*) printf 'FAIL  %s\n      unexpected: %s\n' "$1" "$2" >&2; FAILED=1 ;;
        *) printf 'PASS  %s\n' "$1" ;;
    esac
}
exit_is() { # name expected actual
    if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected exit %s, got %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi
}
run() { OUT="$("$@" 2>&1)" && RC=0 || RC=$?; }
R=("$TOOL" --root "$F")

# ------------------------------------------------------------------ list
run "${R[@]}" list
exit_is "list exits 0" 0 "$RC"
FIRST="$(printf '%s\n' "$OUT" | sed -n '3p')"
contains "list ranks enforced first" "aa-enforced" "$FIRST"
LAST="$(printf '%s\n' "$OUT" | sed -n '5p')"
contains "list ranks advisory last" "zz-advisory" "$LAST"

run "${R[@]}" list --status guard
contains "list --status filters" "mm-guard" "$OUT"
absent "list --status drops others" "aa-enforced" "$OUT"

run "${R[@]}" list --anchor Second
contains "list --anchor filters" "zz-advisory" "$OUT"
absent "list --anchor drops others" "mm-guard" "$OUT"

run "${R[@]}" list --fields id,why
contains "list --fields projects" "no signal to guard" "$OUT"
absent "list --fields drops unasked columns" "| status |" "$OUT"
run "${R[@]}" list --fields nope
exit_is "a bad field name is a usage error" 2 "$RC"

# ------------------------------------------------------------------ search
run "${R[@]}" search hazard
exit_is "search exits 0" 0 "$RC"
run "${R[@]}" search "code path"
contains "search reads why" "mm-guard" "$OUT"
run "${R[@]}" search '('
exit_is "a bad regex is a usage error" 2 "$RC"

# ------------------------------------------------------------------ show
run "${R[@]}" show aa-enforced
exit_is "show exits 0" 0 "$RC"
contains "show prints the record" "g.sh" "$OUT"
contains "show prints the section heading" "## First section" "$OUT"
contains "show slices its own section" "the second hazard" "$OUT"
absent "show does not leak another section" "the third hazard" "$OUT"

run "${R[@]}" show aa-enforced --no-narrative
absent "show --no-narrative drops the section" "## First section" "$OUT"

run "${R[@]}" show nope
exit_is "an unknown id is a usage error" 2 "$RC"

run "${R[@]}" show mm-guard --json
contains "show --json carries the record" '"id": "mm-guard"' "$OUT"

# ------------------------------------------------------------------ vocab
run "${R[@]}" vocab
contains "vocab lists the closed enum" "advisory" "$OUT"
contains "vocab explains enforced" "run-all.sh" "$OUT"
run "${R[@]}" vocab --json
contains "vocab --json is a document" '"status_meaning"' "$OUT"

# ------------------------------------------------------------------ root placement
run "$TOOL" --root "$F" list --limit 1
exit_is "root before the subcommand resolves" 0 "$RC"
run "$TOOL" list --root "$F" --limit 1
exit_is "root after the subcommand resolves" 0 "$RC"

# ------------------------------------------------------------------ check needs the validator
run "$TOOL" --root "$F" check
exit_is "check without the validator exits 2" 2 "$RC"

# ------------------------------------------------------------------ missing registry
mkdir -p "$TMP/empty"
run "$TOOL" --root "$TMP/empty" list
exit_is "a missing registry is a usage error" 2 "$RC"

if [ "$FAILED" = "0" ]; then echo "selftest OK"; else echo "selftest FAILED" >&2; fi
exit "$FAILED"
