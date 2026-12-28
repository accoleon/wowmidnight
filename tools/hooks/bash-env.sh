# shellcheck shell=bash
# BASH_ENV of every Bash tool call (.claude/settings.json `env`). A command that holds a heredoc gets an open socket as its
# standard input: a program that falls back to reading it (rg without a path, sqlite3 without a query) would wait forever.
# A hook script gets its JSON through a socket too: only a command string (bash -c) loses its input.
[ -n "${BASH_EXECUTION_STRING-}" ] && [ -S /dev/stdin ] && exec < /dev/null
