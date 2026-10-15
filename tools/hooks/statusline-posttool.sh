#!/usr/bin/env bash
#
# statusline-posttool.sh - Claude Code PostToolUse hook (Bash): after a command that can change the
# live or slice state, refresh the status-line cache synchronously (~0.7 s), so the redraw that
# follows the tool result already shows it (item 539: a `docker stop` of live left `live=bots … up`
# on the bar until a later redraw). Every other command costs one jq + one regex.
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cmd=$(jq -r '.tool_input.command // empty' 2>/dev/null)
re='docker[[:space:]]+(stop|start|restart|kill|rm|compose)|stack\.sh|framework[[:space:]]+promotion|work\.sh[[:space:]]+(integrate|promote)|extract-client-data|update-(trinitycore|tdb)|dev-loop\.sh|selfupdate'
# WOW_REFRESH_CMD stands in for the refresh in tools/hooks/tests/statusline.sh
[[ $cmd =~ $re ]] && "${WOW_REFRESH_CMD:-$ROOT/tools/hooks/statusline-refresh.sh}" >/dev/null 2>&1
exit 0
