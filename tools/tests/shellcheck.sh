#!/usr/bin/env bash
#
# tools/tests/shellcheck.sh — shellcheck over the root repo's tracked bash (roadmap 389).
#
# Scope: every tracked `*.sh` plus every tracked file whose shebang is bash/sh, minus `trinitycore/`
# (upstream's) and `docs/` (frozen evidence/history scripts). Gate: `--severity=style` (every
# level; item 395 ratcheted it from `warning`). A deliberate pattern is disabled where it sits, with
# its reason: `# shellcheck disable=SCxxxx  # <reason>` (file-wide for SC2015 in the test suites,
# whose pass/fail reporters always return 0). `SHELLCHECK_SEVERITY` overrides the level.
# The binary is the pinned `shellcheck-py` wheel through uvx (digest 2026-10-09: no host package,
# the same version on every host). A missing uv or an uncached wheel with no network FAILS - a check
# that cannot run must not look like one that passed. Files run in parallel; ~1 s wall, bounded by
# client.sh.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1

SHELLCHECK_PKG="shellcheck-py==0.11.0.1"
SEVERITY="${SHELLCHECK_SEVERITY:-style}"

command -v uvx >/dev/null 2>&1 || { echo "FAIL shellcheck: uvx not found (install uv)"; exit 1; }
# Resolve the cached binary once, so the parallel run below does not start one uvx per file.
SC="$(uvx --from "$SHELLCHECK_PKG" python -c 'import shutil; print(shutil.which("shellcheck") or "")' 2>&1)"
[ -x "$SC" ] || { echo "FAIL shellcheck: cannot provision $SHELLCHECK_PKG via uvx: $SC"; exit 1; }

files=()
while IFS= read -r -d '' f; do
    case "$f" in trinitycore/*|docs/*) continue ;; esac
    [ -f "$f" ] || continue
    case "$f" in
        *.sh) files+=("$f") ;;
        *) head -n1 "$f" 2>/dev/null | grep -qE '^#!.*[/ ](ba)?sh([[:space:]]|$)' && files+=("$f") ;;
    esac
done < <(git ls-files -z)
[ "${#files[@]}" -gt 0 ] || { echo "FAIL shellcheck: no bash files found"; exit 1; }

out="$(printf '%s\0' "${files[@]}" | xargs -0 -P "$(nproc)" -n 1 "$SC" -x --severity="$SEVERITY" -f gcc 2>&1)"
rc=$?
if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" | sort
    echo "FAIL shellcheck: $(printf '%s\n' "$out" | grep -c ': \(error\|warning\|note\):') finding(s) at severity>=$SEVERITY in ${#files[@]} files (fix, or '# shellcheck disable=SCxxxx  # <reason>')"
    exit 1
fi
echo "ok shellcheck: ${#files[@]} files clean at severity>=$SEVERITY ($("$SC" --version | sed -n 's/^version: //p'))"
