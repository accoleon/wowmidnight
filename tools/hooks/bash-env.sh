# shellcheck shell=bash
# BASH_ENV of every Bash tool call (.claude/settings.json `env`). A command that holds a heredoc gets an open socket as its
# standard input: a program that falls back to reading it (rg without a path, sqlite3 without a query) would wait forever.
[ -S /dev/stdin ] && exec < /dev/null
