#!/usr/bin/env bash
#
# doc-recipes.sh — no doc recipe runs a multi-word command out of a variable (item 536 F5).
#
# The user's shell is zsh, which does not word-split an unquoted `$VAR`: `O="tools/observe/observe s";
# $O console ...` runs a program literally named "tools/observe/observe s" and fails with "no such file
# or directory" (2026-10-14, the survey's first benchmark attempt). A recipe that wants a short name uses
# a function (`o() { tools/observe/observe s "$@"; }`) or the full command. A single-word value
# (`T=tools/video-recon/video-recon; $T fetch`) is fine in both shells and is not flagged.
#
# Scans tracked *.md outside docs/history/ and docs/evidence/ (the record, never rewritten), plus a
# fixture self-test so the scanner cannot rot into always-passing.
# shellcheck disable=SC2016  # the self-test fixtures are literal doc text: $O/$T must NOT expand
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" || exit 1

scan() {
    python3 -I - "$@" <<'PY'
import re, sys
assign = re.compile(r'''^\s*(?:export\s+)?([A-Za-z_]\w*)=(["'])([^"']*\s[^"']*)\2\s*(?:[;#].*)?$''')
hits = 0
for f in sys.argv[1:]:
    try:
        lines = open(f, errors="replace").read().splitlines()
    except OSError:
        continue
    names = {}
    for i, line in enumerate(lines, 1):
        m = assign.match(line)
        if m:
            names[m.group(1)] = i
        for n, at in names.items():
            if re.search(r'(^|[;&|(`])\s*\$\{?' + n + r'\}?(\s|$)', line):
                print(f"FAIL  {f}:{i}: ${n} runs the multi-word command set at line {at} "
                      f"(zsh does not word-split it; use a function or the full command)")
                hits += 1
sys.exit(1 if hits else 0)
PY
}

fail=0
fx="$(mktemp -d)"; trap 'rm -rf "$fx"' EXIT
printf '%s\n' 'O="tools/observe/observe live"' 'out=$($O console ".x")' >"$fx/bad.md"
printf '%s\n' 'T=tools/video-recon/video-recon; N=x' '$T fetch u --name $N' \
              'o() { tools/observe/observe live "$@"; }' 'o console ".x"' 'M="a b"; echo "$M"' >"$fx/good.md"
if scan "$fx/bad.md" >/dev/null; then printf 'FAIL  selftest: bad fixture not flagged\n'; fail=1
else printf 'ok    selftest: multi-word $VAR in command position flagged\n'; fi
if ! scan "$fx/good.md"; then printf 'FAIL  selftest: good fixture flagged\n'; fail=1
else printf 'ok    selftest: single-word var, function and quoted use pass\n'; fi

mapfile -t docs < <(git ls-files -- '*.md' ':!docs/history/**' ':!docs/evidence/**' ':!trinitycore/**')
if scan "${docs[@]}"; then printf 'ok    %d tracked docs: no word-split command recipes\n' "${#docs[@]}"
else fail=1; fi
exit "$fail"
