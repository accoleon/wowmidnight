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
# that cannot run must not look like one that passed. Files run in parallel.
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

# A file that passed is not checked again until something its verdict depends on changes: its own content and path, the
# version, the level, .shellcheckrc and, for a file that sources others (-x follows them), every file here.
CLEAN="${XDG_CACHE_HOME:-$HOME/.cache}/wowmidnight-shellcheck"
mkdir -p "$CLEAN" || exit 1
find "$CLEAN" -type f -mtime +30 -delete
declare -A sources=()
while IFS= read -r -d '' f; do sources["$f"]=1; done < <(grep -lZE '(^|[;&|({[:space:]])(source|\.)[[:space:]]|shellcheck source' -- "${files[@]}")
sums="$(sha256sum -- "${files[@]}")" || exit 1
base="$SHELLCHECK_PKG $SEVERITY $(cat .shellcheckrc 2>/dev/null)"
all="$(sha256sum <<<"$sums")"
keys="$(while read -r line; do
    if [ -n "${sources["${line#*  }"]:-}" ]; then printf '%s %s %s\0' "$base" "$line" "$all"; else printf '%s %s\0' "$base" "$line"; fi
done <<<"$sums" | python3 -c 'import hashlib, sys
for k in sys.stdin.buffer.read().split(b"\0")[:-1]: print(hashlib.sha256(k).hexdigest())')"
mapfile -t keys <<<"$keys"
[ "${#keys[@]}" = "${#files[@]}" ] || { echo "FAIL shellcheck: ${#keys[@]} keys for ${#files[@]} files"; exit 1; }
todo=()
for i in "${!files[@]}"; do
    [ -e "$CLEAN/${keys[$i]}" ] || todo+=("${files[$i]}" "$CLEAN/${keys[$i]}")
done

out=""; rc=0
if [ "${#todo[@]}" -gt 0 ]; then
    # shellcheck disable=SC2016  # the inner shell expands it
    out="$(printf '%s\0' "${todo[@]}" | xargs -0 -P "$(nproc)" -n 2 sh -c '"$1" -x --severity="$2" -f gcc "$3" && : > "$4"' _ "$SC" "$SEVERITY" 2>&1)"
    rc=$?
fi
if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" | sort
    echo "FAIL shellcheck: $(printf '%s\n' "$out" | grep -c ': \(error\|warning\|note\):') finding(s) at severity>=$SEVERITY in ${#files[@]} files (fix, or '# shellcheck disable=SCxxxx  # <reason>')"
    exit 1
fi
echo "ok shellcheck: ${#files[@]} files clean at severity>=$SEVERITY, $((${#todo[@]} / 2)) of them checked now ($("$SC" --version | sed -n 's/^version: //p'))"
