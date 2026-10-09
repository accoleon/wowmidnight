#!/usr/bin/env bash
#
# tool-load-smoke.sh — prove every `.omp` and `.pi` tool/extension module still *loads*.
#
# Why: an unparseable `.omp/tools/*.ts` does not error at the call site — the harness silently drops
# the tool, so its `xd://` device simply disappears and every caller of it fails with something that
# reads like a caller mistake (docs/traps.md, *Editing workflow tools*; 2026-09-29: one unescaped
# backtick cost an hour). `bun` parses/imports the module exactly as the harness does, so one import
# per file is the whole test. `node --check` is NOT it — it parses TS as CommonJS and exits 0 on a
# file that is genuinely broken.
#
# Usage: tools/tests/tool-load-smoke.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT" || exit 1

BUN="${BUN:-}"
if [ -z "$BUN" ]; then
    BUN="$(command -v bun 2>/dev/null || true)"
    if [ -z "$BUN" ] && [ -x "$HOME/.bun/bin/bun" ]; then BUN="$HOME/.bun/bin/bun"; fi
fi
if [ -z "$BUN" ]; then
    printf 'FAIL  bun not found (set BUN=…) — a load smoke that cannot run must not look like one that passed\n' >&2
    exit 1
fi

shopt -s nullglob
files=(.omp/tools/*.ts .omp/extensions/*.ts .pi/extensions/*.ts .pi/extensions/*/index.ts)
if [ "${#files[@]}" = 0 ]; then
    printf 'FAIL  no .omp/.pi tools/extensions found — wrong cwd? (repo root expected)\n' >&2
    exit 1
fi

nfail=0
for f in "${files[@]}"; do
    # `lib/` is not a tool (it is imported by one), so it is not in the glob above on purpose.
    # The `.pi/extensions/*.ts` modules are the item-376 port; they can carry top-level `import
    # type` from the pi runtime, which `bun` erases, so the same one-import-a-file smoke applies.
    if out="$("$BUN" -e "await import('./$f')" 2>&1)"; then
        printf 'ok    %s\n' "$f"
    else
        nfail=$(( nfail + 1 ))
        printf 'FAIL  %s\n%s\n' "$f" "$(printf '%s' "$out" | head -6)"
    fi
done

if [ "$nfail" != 0 ]; then
    printf '\n%d module(s) failed to load\n' "$nfail"
    exit 1
fi
printf '\n%d module(s) load\n' "${#files[@]}"
