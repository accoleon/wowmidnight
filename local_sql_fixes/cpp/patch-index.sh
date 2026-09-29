#!/usr/bin/env bash
#
# Generate (and query) the index of the out-of-tree C++ patch series.
#
# The series in ./patches is one logical change per file, but nothing in it is
# greppable as a whole: `apply-patches.sh --list` prints file names only, and a
# root-recursive grep is blocked by the repo's noise guard. This script turns the
# series into one TSV so "which patch touched X?" is a single read.
#
# Usage:
#   ./patch-index.sh gen                        # (re)build patch-index.tsv
#   ./patch-index.sh find <path-or-substring>   # which patch(es) touched it?
#   ./patch-index.sh help
#
# `gen` writes patch-index.tsv next to the series: a header row, then one row
# per patch in application order (lexical, as the Dockerfile applies them).
# `work.sh publish` runs it after a successful export, so the index always
# describes the published series; `--dry-run` never writes it.
#
# Columns (tab-separated):
#   number   the NNNN identity - what `patch 00NN` in the docs and source
#            comments cites (the number, never the file name, is the identity)
#   subject  the patch's subject, verbatim, with the mail-folded continuation
#            lines joined back onto one line (format-patch wraps at 72 columns;
#            159 of the 209 published subjects are folded) - so it stays
#            `Subject: [PATCH] <subject>` and stays inside one TSV field
#   files    how many files the diff touches (counted from `diff --git`)
#   adds     added lines in the diff body ('+' lines, excluding the +++ header)
#   dels     removed lines in the diff body ('-' lines, excluding the --- header)
#   date     the patch's own Date: header, normalised to YYYY-MM-DD (cheap, and
#            it dates a change that predates the note that cites it)
#   area     the longest common directory of the touched paths, capped at four
#            components - the actual subsystem (`src/server/game/Bots`,
#            `sql/updates/characters/master`). The first path segment alone
#            would read `src` for 96% of the series, so it says nothing.
#   paths    every touched path, space-separated. Nothing is truncated or
#            summarised: this is a machine file and a patch that spans 20 files
#            has to be findable through any of them. A rename lists both of its
#            names (`patch 0147` is the series' only one), pre-image last, so
#            `files` is one less than the entry count for exactly that patch.
#            (No path in this series contains a space; were one to, it would
#            still be listed and `find` would still match it - only the field
#            split would blur.)
#
# `find` matches its argument case-insensitively against both the touched paths
# and the subject and prints `NNNN<TAB>subject<TAB>matched paths` ('-' when only
# the subject matched, so `find roadmap` works too), most useful first: the
# patches come out in application order, which is the order the make-up-a
# question ("when did this appear, and what else came with it?") is asked in.
# A leading `./`, `a/` or `b/` is stripped, so a path pasted out of a diff line
# works. Nothing matching exits 1, like grep.
#
# Environment:
#   PATCH_DIR    Patch directory (default: <this script>/patches)
#   PATCH_INDEX  Output TSV (default: <this script>/patch-index.tsv)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH_DIR="${PATCH_DIR:-$SCRIPT_DIR/patches}"
INDEX="${PATCH_INDEX:-$SCRIPT_DIR/patch-index.tsv}"

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
usage() {
    # The help *is* the header comment: shebang, then every leading '#' line.
    awk 'NR > 1 { if (substr($0, 1, 1) != "#") exit; sub(/^# ?/, ""); print }' "${BASH_SOURCE[0]}"
}

# One pass over every patch, in argv order (= application order). Everything is
# read from the file itself: no git, no checkout, no network.
AWK_PARSE=$(cat <<'AWK'
BEGIN {
    OFS = "\t"
    print "number", "subject", "files", "adds", "dels", "date", "area", "paths"
    n = split("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec", mnames, " ")
    for (i = 1; i <= n; i++) month[mnames[i]] = i
}
function reset() {
    number = ""; subject = ""; files = 0; adds = 0; dels = 0; date = ""
    npaths = 0; body = 0; hunk = 0; cont = 0; plist = ""
    delete path; delete seen
}
function parent(p) {
    if (index(p, "/") == 0) return ""
    sub(/\/[^\/]*$/, "", p)
    return p
}
function addpath(p,   i) {
    if (p == "" || (p in seen)) return
    seen[p] = 1; npaths++; path[npaths] = p
    plist = plist (plist == "" ? "" : " ") p
}
# Is `c` a whole-component prefix of directory `d`?
function aligned(c, d) { return d == c || substr(d, 1, length(c) + 1) == c "/" }
# Longest common directory of the touched paths, component-aligned and capped at
# four components; "-" when the paths share nothing (or a root-level file).
function area(   c, d, i, segs, n, out) {
    if (npaths == 0) return "-"
    c = parent(path[1])
    for (i = 2; i <= npaths && c != ""; i++) {
        d = parent(path[i])
        while (c != "" && !aligned(c, d)) c = parent(c)
    }
    if (c == "") return "-"
    n = split(c, segs, "/")
    if (n > 4) { out = ""; for (i = 1; i <= 4; i++) out = out (i > 1 ? "/" : "") segs[i]; c = out }
    return c
}
function flush() {
    if (number == "") return
    print number, (subject == "" ? "(no subject)" : subject), files, adds, dels,
          (date == "" ? "-" : date), area(), (plist == "" ? "-" : plist)
}
FNR == 1 {
    flush()
    reset()
    n = split(FILENAME, parts, "/")
    number = substr(parts[n], 1, 4)
}
# A folded subject continues on the next line, indented by one space.
cont && substr($0, 1, 1) == " " {
    t = $0
    sub(/^ +/, "", t)
    subject = subject " " t
    next
}
{ cont = 0 }
/^Subject: / { subject = substr($0, 10); cont = 1; next }
/^Date: / {
    # Date: Wed, 23 Sep 2026 19:28:32 -0700
    n = split(substr($0, 7), f, " ")
    if (n >= 4 && (f[3] in month)) {
        date = sprintf("%04d-%02d-%02d", f[4], month[f[3]], f[2] + 0)
    }
    next
}
# `diff --git a/<pre> b/<post>`; the two differ only for a rename (0147). The
# post-image goes in first - that is the name the tree carries, so it is the one
# a reader greps for - and the pre-image is kept as a second entry so the old
# name stays findable.
/^diff --git / {
    body = 1; hunk = 0; files++
    rest = substr($0, 12)
    sep = index(rest, " b/")
    pre = substr(rest, 3, sep - 3)
    post = substr(rest, sep + 3)
    addpath(post)
    if (pre != post) addpath(pre)
    next
}
# Count the diff body only. `--- `/`+++ ` are file headers *before* a file's
# first `@@` and plain content lines inside it (a removed line whose text starts
# with "-- " is `--- ...` in the diff), so the hunk state decides which it is.
/^@@ / && body { hunk = 1; next }
body && !hunk && (/^\+\+\+ / || /^--- /) { next }
body && /^\+/ { adds++; next }
body && /^-/ { dels++; next }
END { flush() }
AWK
)

collect() {
    shopt -s nullglob
    PATCHES=("$PATCH_DIR"/*.patch)
    shopt -u nullglob
    [ "${#PATCHES[@]}" -gt 0 ] || die "no *.patch files in $PATCH_DIR"
    local p
    for p in "${PATCHES[@]}"; do
        case "${p##*/}" in
        [0-9][0-9][0-9][0-9]-*) ;;
        *) die "patch file without an NNNN- prefix: ${p##*/}" ;;
        esac
    done
    # The number is the identity (docs cite `patch 00NN`), so a duplicate would
    # make the index - and every citation - ambiguous.
    local dup
    dup="$(printf '%s\n' "${PATCHES[@]##*/}" | cut -c1-4 | sort | uniq -d)"
    [ -z "$dup" ] || die "duplicate patch numbers in $PATCH_DIR: $(echo "$dup" | tr '\n' ' ')"
}

gen() {
    [ -d "$PATCH_DIR" ] || die "no patch directory at $PATCH_DIR"
    collect

    local tmp rows
    # Written to a temp file and moved into place: publish can be interrupted,
    # and a half-written index is worse than a stale one.
    tmp="$(mktemp "$(dirname "$INDEX")/.patch-index.XXXXXX")"
    trap 'rm -f "${tmp:-}"' EXIT
    awk "$AWK_PARSE" "${PATCHES[@]}" >"$tmp"

    rows=$(( $(wc -l <"$tmp") - 1 ))
    [ "$rows" -eq "${#PATCHES[@]}" ] || die "indexed $rows row(s) for ${#PATCHES[@]} patch(es)"
    chmod 644 "$tmp"
    mv "$tmp" "$INDEX"

    printf 'patch-index.tsv: %d patch(es) indexed (./patch-index.sh find <path>)\n' "$rows"
}

find_matches() {
    local term="${1:-}"
    [ -n "$term" ] || die "find needs a path or a substring (see $0 help)"
    [ -f "$INDEX" ] || die "no index at $INDEX (run: $0 gen)"
    term="${term#./}"; term="${term#a/}"; term="${term#b/}"

    # The term goes through the environment, not `-v`: awk expands backslash
    # escapes in a -v assignment (a Windows-style path would silently change).
    IDX_TERM="$(printf '%s' "$term" | tr 'A-Z' 'a-z')" awk -F '\t' '
        BEGIN { t = ENVIRON["IDX_TERM"]; OFS = "\t" }
        NR == 1 { next }
        {
            m = ""; n = split($8, pp, " ")
            for (i = 1; i <= n; i++) if (index(tolower(pp[i]), t) > 0) m = m (m == "" ? "" : " ") pp[i]
            if (m == "" && index(tolower($2), t) == 0) next
            hits++
            print $1, $2, (m == "" ? "-" : m)
        }
        END {
            printf "%d patch(es) match \"%s\"\n", hits + 0, t > "/dev/stderr"
            if (hits + 0 == 0) exit 1
        }' "$INDEX"
}

cmd="${1:-help}"
if [ $# -gt 0 ]; then shift; fi

case "$cmd" in
gen) gen ;;
find) find_matches "${1:-}" ;;
help|-h|--help) usage ;;
*)
    printf 'error: unknown command %s\n\n' "'$cmd'" >&2
    usage >&2
    exit 2
    ;;
esac
