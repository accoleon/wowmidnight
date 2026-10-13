#!/usr/bin/env bash
#
# bounded-out.sh - the shared bounded model-facing output contract (roadmap item 384).
#
# A verbose CLI's result is made small and the rest is one Read away: the first line is a VERDICT
# (`ok|fail <what> exit=N`), then the relevant evidence - the FIRST error line(s) plus the LAST ~25
# lines, with an explicit elision marker - and, when anything was cut, a last line naming the full
# output file. Default bound: ~3000 bytes / 40 lines total.
#
# This library remains only for the bash scripts (build-trinitycore.sh); Python CLIs (observe, status)
# use the stdlib twin tools/lib/bounded_out.py.
#
# Authoritative `--json` output is NOT this: it stays on stdout, unbounded, separate from the human
# text. This library bounds the human text only.
#
#   source tools/lib/bounded-out.sh
#
#   bounded_run <what> [--full] [--limit N] [--bytes N] -- <cmd> [args...]
#       run <cmd> with stdout+stderr merged, print the bounded view, and return the command's exit
#       code. `--full` disables bounding; `--limit N` overrides the line bound (default 40).
#
#   bounded_out_render <what> <exit_code>        # reads the merged text on stdin
#       the same render for text already captured.
#
# The full output goes to
#   ${CLAUDE_SCRATCHPAD:-/tmp/claude-$(id -u)}/wow-cli-out/<what>-<UTC>-<pid>.log
# when that directory is creatable, else ${XDG_RUNTIME_DIR:-/tmp}/wow-cli-out/. Never inside the
# repo. Files older than 24 h in that directory are swept on every write.
#
# Environment overrides (all optional): BOUNDED_OUT_LIMIT (lines), BOUNDED_OUT_BYTES,
# BOUNDED_OUT_TAIL (tail lines), BOUNDED_OUT_FULL=1.

BOUNDED_OUT_LIMIT="${BOUNDED_OUT_LIMIT:-40}"
BOUNDED_OUT_BYTES="${BOUNDED_OUT_BYTES:-3000}"
BOUNDED_OUT_TAIL="${BOUNDED_OUT_TAIL:-25}"
BOUNDED_OUT_ERR_CONTEXT="${BOUNDED_OUT_ERR_CONTEXT:-5}"

# The first line that looks like an error becomes the head of the error block.
_BOUNDED_OUT_ERR_RE='error|fail|fatal|exception|cannot|undefined reference|not found'

_bounded_out_dir() { # -> prints a writable dir, or returns 1
    local base dir
    base="${CLAUDE_SCRATCHPAD:-/tmp/claude-$(id -u)}"
    dir="$base/wow-cli-out"
    if mkdir -p "$dir" 2>/dev/null; then printf '%s' "$dir"; return 0; fi
    dir="${XDG_RUNTIME_DIR:-/tmp}/wow-cli-out"
    if mkdir -p "$dir" 2>/dev/null; then printf '%s' "$dir"; return 0; fi
    return 1
}

_bounded_out_sweep() { # <dir>
    find "$1" -maxdepth 1 -type f -name '*.log' -mmin +1440 -delete 2>/dev/null || true
}

_bounded_out_slug() { printf '%s' "$1" | tr -c 'A-Za-z0-9._-' '-'; }

# _bounded_out_store <file> <what> -> prints the absolute path, or nothing if none is writable.
_bounded_out_store() {
    local src="$1" what="$2" dir path
    dir="$(_bounded_out_dir)" || return 0
    _bounded_out_sweep "$dir"
    path="$dir/$(_bounded_out_slug "$what")-$(date -u +%Y%m%dT%H%M%SZ)-$$.log"
    cp "$src" "$path" 2>/dev/null || return 0
    printf '%s' "$path"
}

# _bounded_out_emit <what> <exit_code> <file-with-merged-text>
# Prints the bounded view. Always returns 0 (the caller keeps the command's exit code).
_bounded_out_emit() {
    local what="$1" rc="$2" src="$3"
    local full="${BOUNDED_OUT_FULL:-0}"
    local limit="$BOUNDED_OUT_LIMIT"
    local maxbytes="$BOUNDED_OUT_BYTES"
    local tail_n="$BOUNDED_OUT_TAIL"
    local verdict; [ "$rc" = 0 ] && verdict=ok || verdict=fail

    local total; total="$(awk 'END { print NR }' "$src")"
    local bytes; bytes="$(wc -c < "$src" | tr -d ' ')"

    # Nothing to bound (or bounding disabled): the verdict, then the text unchanged, no file line.
    if [ "$full" = 1 ] || { [ "$total" -le "$limit" ] && [ "$bytes" -le "$maxbytes" ]; }; then
        printf '%s %s exit=%s\n' "$verdict" "$what" "$rc"
        cat "$src"
        [ "$bytes" -gt 0 ] && [ "$(tail -c1 "$src" | wc -l)" = 0 ] && printf '\n'
        return 0
    fi

    local -a lines=()
    mapfile -t lines < "$src"

    # Locate the first error line (0-based) for a failing command.
    local err_idx=-1
    if [ "$rc" != 0 ]; then
        local n; n="$(grep -niE "$_BOUNDED_OUT_ERR_RE" "$src" 2>/dev/null | head -1 | cut -d: -f1)" || n=""
        [ -n "$n" ] && err_idx=$(( n - 1 ))
    fi

    [ "$tail_n" -gt "$limit" ] && tail_n="$limit"

    # selected = the original line indices to display, in order: the error block then the tail.
    local -a selected=()
    local have_err=0 err_count=0 i
    if [ "$err_idx" -ge 0 ]; then
        local err_ctx="$BOUNDED_OUT_ERR_CONTEXT"
        [ "$err_ctx" -gt "$limit" ] && err_ctx="$limit"
        local err_end=$(( err_idx + err_ctx )); [ "$err_end" -gt "$total" ] && err_end="$total"
        have_err=1; err_count=$(( err_end - err_idx ))
        if [ $(( limit - err_count )) -lt "$tail_n" ]; then tail_n=$(( limit - err_count )); fi
    fi
    [ "$tail_n" -lt 0 ] && tail_n=0
    [ "$tail_n" -gt "$total" ] && tail_n="$total"
    local tail_start=$(( total - tail_n ))
    # The first error already sits inside the tail -> show one contiguous block from the error on.
    if [ "$have_err" = 1 ] && [ "$tail_start" -le "$err_idx" ]; then
        tail_n=$(( total - err_idx ))
        [ "$tail_n" -gt "$limit" ] && tail_n="$limit"
        tail_start=$(( total - tail_n ))
        err_count=0; have_err=0
    fi
    if [ "$have_err" = 1 ]; then
        local err_end=$(( err_idx + err_count ))
        for (( i = err_idx; i < err_end; i++ )); do selected+=("$i"); done
    fi
    for (( i = tail_start; i < total; i++ )); do selected+=("$i"); done

    # Byte cap: keep the tail, drop the oldest displayed lines from the front.
    local shown_bytes
    shown_bytes="$(for i in "${selected[@]}"; do printf '%s\n' "${lines[$i]}"; done | wc -c | tr -d ' ')"
    while [ "${#selected[@]}" -gt 1 ] && [ "$shown_bytes" -gt "$maxbytes" ]; do
        selected=("${selected[@]:1}")
        shown_bytes="$(for i in "${selected[@]}"; do printf '%s\n' "${lines[$i]}"; done | wc -c | tr -d ' ')"
    done

    local shown="${#selected[@]}"
    local elided=$(( total - shown ))

    printf '%s %s exit=%s\n' "$verdict" "$what" "$rc"
    if [ "$elided" -le 0 ]; then
        for i in "${selected[@]}"; do printf '%s\n' "${lines[$i]}"; done
    elif [ "$shown" -eq 0 ]; then
        printf '… %s lines elided …\n' "$elided"
    else
        # Insert the marker at the one gap, if the displayed set is not contiguous.
        local split=-1
        for (( i = 1; i < ${#selected[@]}; i++ )); do
            if [ "${selected[$i]}" -ne $(( selected[i-1] + 1 )) ]; then split=$i; break; fi
        done
        if [ "$split" -lt 0 ]; then
            printf '… %s lines elided …\n' "$elided"
            for i in "${selected[@]}"; do printf '%s\n' "${lines[$i]}"; done
        else
            for (( i = 0; i < split; i++ )); do printf '%s\n' "${lines[${selected[$i]}]}"; done
            printf '… %s lines elided …\n' "$elided"
            for (( i = split; i < ${#selected[@]}; i++ )); do printf '%s\n' "${lines[${selected[$i]}]}"; done
        fi
    fi

    local path
    path="$(_bounded_out_store "$src" "$what")"
    [ -n "$path" ] && printf 'full output: %s (%s bytes, %s lines)\n' "$path" "$bytes" "$total"
    return 0
}

bounded_out_render() { # <what> <exit_code>   (merged text on stdin)
    local what="$1" rc="$2" tmp
    tmp="$(mktemp "${TMPDIR:-/tmp}/bounded-out.XXXXXX")"
    cat > "$tmp"
    _bounded_out_emit "$what" "$rc" "$tmp"
    rm -f "$tmp"
    return 0
}

bounded_run() { # <what> [--full] [--limit N] [--bytes N] -- <cmd> [args...]
    local what="" full=0 limit="$BOUNDED_OUT_LIMIT" bytes="$BOUNDED_OUT_BYTES"
    while [ $# -gt 0 ]; do
        case "$1" in
            --full)  full=1; shift ;;
            --limit) limit="${2:?--limit needs a number}"; shift 2 ;;
            --bytes) bytes="${2:?--bytes needs a number}"; shift 2 ;;
            --) shift; break ;;
            -*) printf 'bounded_run: unknown option %s\n' "$1" >&2; return 2 ;;
            *) if [ -n "$what" ]; then break; fi; what="$1"; shift ;;
        esac
    done
    [ -n "$what" ] || { printf 'bounded_run: missing <what>\n' >&2; return 2; }
    [ $# -gt 0 ] || { printf 'bounded_run: no command after --\n' >&2; return 2; }

    local tmp rc
    tmp="$(mktemp "${TMPDIR:-/tmp}/bounded-out.XXXXXX")"
    if "$@" > "$tmp" 2>&1; then rc=0; else rc=$?; fi
    BOUNDED_OUT_FULL="$full" BOUNDED_OUT_LIMIT="$limit" BOUNDED_OUT_BYTES="$bytes" \
        _bounded_out_emit "$what" "$rc" "$tmp"
    rm -f "$tmp"
    return "$rc"
}
