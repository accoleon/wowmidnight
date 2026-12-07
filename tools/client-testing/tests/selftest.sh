#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# selftest.sh - the client-testing toolbox's own guard: the pixel bridge, the client-action DSL, and
# the one cross-file contract that ties the DSL to the CLI (client.sh's op table).
#
# Why a suite and not just the files' own selftests: they were *written* but wired into nothing -
# `python3 read-state.py --selftest` and `lua5.1 lfg-rect-selftest.lua` are cited in prose all over
# the client docs and were run by no suite, so a change that broke the wire format or the UI->screen
# conversion would have gone unnoticed until a slice failed for an unrelated-looking reason (this
# suite found exactly that: LFG.lua's selftest stopped passing when the conversion moved into
# Core.lua - roadmap item 347).
#
# Docker-free, ~0.3 s, so it belongs in the fast tier.
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)" || exit 1

fail=0
note() { printf 'ok    %s\n' "$*"; }
bad() { printf 'FAIL  %s\n' "$*"; fail=1; }

# --- the toolbox's own selftests ------------------------------------------------------------
python3 tools/client-testing/client-actions.py --selftest >/dev/null 2>&1 \
    && note "client-actions.py --selftest (the DSL parser, tables and expansion)" \
    || { bad "client-actions.py --selftest"; python3 tools/client-testing/client-actions.py --selftest; }

# The two addon-side selftests: the UI->screen conversion (the 6.7%-out click) and the frame reader's
# focus/pin state (347's two defects).  Both load the REAL Core.lua against a stub client, so they run
# without a game client - and each one takes a path argument, which is how its own failing direction is
# proved (`git show <rev>:<module> > /tmp/old.lua; lua5.1 <selftest>.lua /tmp/old.lua`).
if LUA="$(command -v lua5.1 || command -v lua)"; then
    for t in lfg-rect-selftest ui-frame-selftest; do
        out="$("$LUA" "tools/client-testing/$t.lua" 2>&1)"; rc=$?
        [ $rc -eq 0 ] && note "$t.lua ($(printf '%s' "$out" | grep -c '^ok') assertions)" \
                      || { bad "$t.lua"; printf '%s\n' "$out" | grep '^FAIL' | head -5; }
    done
else
    printf 'note  no lua5.1/lua on PATH - the two addon selftests were not exercised\n'
fi

out="$(python3 tools/client-testing/read-state.py --selftest 2>&1)"; rc=$?
[ $rc -eq 0 ] && note "read-state.py --selftest (the encoder/decoder pair)" \
              || { bad "read-state.py --selftest"; printf '%s\n' "$out" | tail -20; }

# The cast sampler (item 702) over its recorded log: N landed casts, then each kind of deliberate miss
# (a FAIL verdict, silence, an override's other id) must abort at that cast with no further key press.
out="$(python3 tools/client-testing/cast-sampler.py --selftest 2>&1)"; rc=$?
[ $rc -eq 0 ] && note "cast-sampler.py --selftest ($(printf '%s' "$out" | grep -c '^ok  ') assertions over the recorded log)" \
              || { bad "cast-sampler.py --selftest"; printf '%s\n' "$out" | grep '^FAIL' | head -5; }
castt="$(mktemp --suffix=.test)"; printf '%s\n' "cast-sample 35395 3 --target 'Training Dummy'" >"$castt"
if out="$(python3 tools/client-testing/client-actions.py --slice selftest --dry-run test "$castt" 2>&1)" \
   && grep -qF -- "cast-sampler.py selftest 35395 3 --target 'Training Dummy'" <<<"$out"; then
    note "cast-sample DSL verb expands to cast-sampler.py"
else
    bad "cast-sample DSL verb"; printf '%s\n' "$out" | tail -5
fi
rm -f "$castt"

# The screen-state classifier over its labelled fixture: the ring vote, the list's Back button and
# the loading frame's letterbox, each against the labels a human gave one frame at a time.
out="$(python3 tools/client-testing/screen-state.py --selftest 2>&1)"; rc=$?
[ $rc -eq 0 ] && note "screen-state.py --selftest (the classifier over the labelled fixture)" \
              || { bad "screen-state.py --selftest"; printf '%s\n' "$out" | tail -20; }

# --- the DSL against the real tables and the seeded test -------------------------------------
# spots.txt / licence-rows.txt / tests/enters-world.test are data: a typo in a table, or a test that
# names a verb that does not exist, fails the moment a slice is in front of an agent - the worst
# time.  The dry run expands the real files through the real tables and needs no stack.
# What is checked is the *flow*, not a command count: a count breaks whenever the flow legitimately
# changes (it did when the character-row click moved out of enters-world into the character-pick test,
# 2026-10-06), while a missing verb is the defect this check exists for.
if out="$(python3 tools/client-testing/client-actions.py --slice selftest --dry-run test enters-world 2>&1)"; then
    missing=""
    grep -qF -- "client.sh selftest launch" <<<"$out"                || missing="$missing launch"
    grep -qF -- "client.sh selftest enter-world" <<<"$out"           || missing="$missing enter-world"
    grep -qF -- "client.sh selftest read --wait-for version=1" <<<"$out" || missing="$missing wait-bar"
    grep -qF -- "client.sh selftest shot" <<<"$out"                  || missing="$missing shot"
    [ -z "$missing" ] && note "run-test --dry-run expands the login flow ($(printf '%s\n' "$out" | grep -c '^+ ') commands, no stack)" \
                      || bad "enters-world's dry run lost:$missing"
else
    bad "run-test --dry-run test enters-world"; printf '%s\n' "$out" | tail -10
fi
# The character pick is the flow whose click is a *request* the server has to confirm: the row must be
# clicked twice (the Warband list is drawn after `launch` returns, so the first click can be lost), and
# the verdict must be the batch-schema `assert-db` (`stack.sh db --batch`, or the capture's first line
# is mysql's column header).
if out="$(python3 tools/client-testing/client-actions.py --slice selftest --dry-run test character-pick 2>&1)"; then
    missing=""
    [ "$(printf '%s\n' "$out" | grep -c 'client.sh selftest click 1056 300 left')" -ge 2 ] \
        || missing="$missing the row click twice"
    # the batch capture (mysql -N -B) and the online-character query, as two facts: the trace quotes
    # the SQL as one argument, so a single pattern across both would have to guess the quoting
    grep -qF -- "stack.sh db --batch selftest" <<<"$out" || missing="$missing the batch capture"
    grep -qF -- "SELECT name FROM characters WHERE guid=8 AND online=1" <<<"$out" \
        || missing="$missing the online-character verdict"
    [ -z "$missing" ] && note "run-test --dry-run expands the character pick (row click x2 + the server's verdict)" \
                      || bad "character-pick's dry run lost:$missing"
else
    bad "run-test --dry-run test character-pick"; printf '%s\n' "$out" | tail -10
fi
# The mail test is the one that carries quoted SQL and @spots, and the one whose clicks are a live
# request: its *expansion* is checkable here (a typo in a table, a spot name or a quote is a failure
# in front of a live client otherwise - the worst place, and the reason this file exists).
if out="$(python3 tools/client-testing/client-actions.py --slice selftest --dry-run test mail-send 2>&1)"; then
    n="$(printf '%s\n' "$out" | grep -c '^+ ')"
    missing=""
    grep -q "UPDATE characters SET position_x" <<<"$out" || missing="$missing the character-parking SQL"
    # ... and the character is confirmed with the server before a stranger could be mailed
    grep -qF -- "SELECT name FROM characters WHERE guid=8 AND online=1" <<<"$out" || missing="$missing its pre-mail character guard"
    # ... the setup waits for the previous session's logout save (which overwrites the parking),
    # the login popup is dismissed before the mailbox, and the gobject is clicked twice
    grep -qF -- "wait-db" <<<"$out" || missing="$missing the logout-save gate"
    grep -qF -- "click 646 541 left" <<<"$out" || missing="$missing the What's New dismissal"
    [ "$(printf '%s\n' "$out" | grep -c 'click 772 372 left')" -ge 2 ] || missing="$missing the mailbox clicked twice"
    # ... and the post-send verdict WAITS: the mail row commits ~0.23 s after the click and a bare
    # assert ran first and read 0 (347-mail2)
    grep -qF -- 'would wait-db "SELECT COUNT(*) FROM mail' <<<"$out" || missing="$missing the post-send commit gate"
    [ -z "$missing" ] && note "run-test --dry-run expands mail-send ($n commands incl. its setup SQL, no stack)" \
                      || bad "mail-send's dry run lost:$missing"
else
    bad "run-test --dry-run test mail-send"; printf '%s\n' "$out" | tail -10
fi
python3 tools/client-testing/client-actions.py --schema >/dev/null 2>&1 \
    && note "client-actions.py --schema (the inventory the tool devices read)" \
    || bad "client-actions.py --schema"

# client-entry.sh renders CLIENT_RESOLUTION into the sway config with an ERE sed; a bare `$` there is
# an end-of-line anchor and matches nothing, so the pattern is checked against the real config line.
sed_line="$(grep -F 'sed -E -e "s|^set' docker/client-entry.sh)"
# shellcheck disable=SC2016  # the literal config line, not an expansion
rendered="$(printf 'set $res 1280x720\n' | RES=1920x1080 bash -c "${sed_line%\\}" 2>&1)"
# shellcheck disable=SC2016  # the literal config line, not an expansion
[ "$rendered" = 'set $res 1920x1080' ] && note "client-entry.sh renders a non-default CLIENT_RESOLUTION into the sway config" \
    || bad "client-entry.sh \$res rewrite (got: $rendered)"

# --- client.sh: the op table, the dispatch arms and the DSL surface --------------------------
# The table is what `--help` prints, what `--ops` publishes, and what the `wow_client` device builds
# its parameter enum from; an op with an arm but no entry is invisible to the model, an entry with
# no arm is a promise the script does not keep.  The arms are the *column-0* case labels only - the
# `up|down|restart` group's inner arms are indented, so a naive grep would list them as top-level.
out="$(python3 tools/client-testing/tests/op-table-check.py 2>&1)"; rc=$?
printf '%s\n' "$out"
[ $rc -eq 0 ] || fail=1

printf '%s\n' "$([ "$fail" = 0 ] && echo 'client-testing selftest: OK' || echo 'client-testing selftest: FAILURES')"
exit "$fail"
