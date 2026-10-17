#!/usr/bin/env bash
# log-retention selftest: offline, scratch logdir only.
set -euo pipefail
T=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/log-retention
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
fail() { echo "log-retention selftest: FAIL: $*" >&2; exit 1; }
mk() { head -c "$2" /dev/urandom >"$D/$1"; touch -d "$3" "$D/$1"; }
mk Bots.log 1000 "10 days ago"; mk Server.log 1000 "10 days ago"
mk Bots.log.half 5000 "12 hours ago"
mk Bots.log.two 200000 "2 days ago"
mk Bots.log.three 200000 "3 days ago"
mk Bots.log.six 5000 "6 days ago"
mk Old.log.two 100000 "4 days ago"
printf x | gzip >"$D/Bots.log.pre.gz"; touch -d "2 days ago" "$D/Bots.log.pre.gz"
mkdir "$D/sub"; echo keep >"$D/sub/x.log.1"
snap() { (cd "$D" && find . -printf '%p %s %T@\n' | sort); }
two_m=$(stat -c %Y "$D/Bots.log.two")

"$T" run --logdir "$D" --dry-run >/dev/null   # creates the lock file, changes nothing else
before=$(snap); "$T" run --logdir "$D" --dry-run | grep -q '^log-retention: compressed 3 ' || fail "dry-run summary"
[ "$before" = "$(snap)" ] || fail "dry-run changed files"

out=$("$T" run --logdir "$D" --cap-bytes 450000); echo "$out"
[ ! -e "$D/Bots.log.six" ] || fail "6d file kept"
[ -e "$D/Bots.log.half" ] || fail "0.5d file gone"
[ -e "$D/Bots.log.two.gz" ] && [ ! -e "$D/Bots.log.two" ] || fail "2d not compressed"
[ "$(stat -c %Y "$D/Bots.log.two.gz" 2>/dev/null || echo "$two_m")" = "$two_m" ] || fail "mtime lost"
gzip -t "$D"/*.gz || fail "gzip -t"
: >"$D/Bots.log.x.gz.tmp"; "$T" run --logdir "$D" --cap-bytes 450000 >/dev/null; [ ! -e "$D/Bots.log.x.gz.tmp" ] || fail "stale tmp kept"
[ -e "$D/Bots.log" ] && [ -e "$D/Server.log" ] && [ -e "$D/sub/x.log.1" ] || fail "untouched files gone"
total=$(find "$D" -maxdepth 1 -type f -name '*.log.*' -printf '%s\n' | awk "{s+=\$1} END{print s+0}")
[ "$total" -le 450000 ] || fail "total $total over cap"
[ ! -e "$D/Old.log.two.gz" ] && [ -e "$D/Bots.log.three.gz" ] || fail "cap not oldest-first"

exec 8>"$D/.log-retention.lock"; flock -n 8
out=$("$T" run --logdir "$D") || fail "locked run exit"
[ "$out" = "log-retention: another run holds the lock" ] || fail "lock message: $out"
echo "log-retention selftest: OK"
