#!/usr/bin/env bash
# shellcheck disable=SC2319  # `cmd; t name $?` is the intended reporting idiom here
# sample_selftest.sh - `observe <t> sample` and `sample-report`, offline (item 546): fake docker on
# PATH, a fake cgroup tree, a scratch root, a canned two-segment JSONL for the report.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
SLEEPER=""
trap '[ -n "$SLEEPER" ] && kill "$SLEEPER" 2>/dev/null; rm -rf "$TMP"' EXIT
BIN="$TMP/bin"; ROOT="$TMP/root"
LOGD="$ROOT/stacks/active/testslice/logs/worldserver"
mkdir -p "$BIN" "$ROOT/tools/observe" "$ROOT/tools/lib" "$LOGD" "$TMP/cg/docker-CID.scope"
cp "$REAL/tools/observe/observe" "$REAL/tools/observe/ra-client.sh" "$ROOT/tools/observe/"
cp "$REAL/tools/lib/bounded_out.py" "$ROOT/tools/lib/"
export WOW_RA_USER="1#1" WOW_RA_PASS="test" CLAUDE_SCRATCHPAD="$TMP/scratch"
export OBSERVE_CGROUP_ROOT="$TMP/cg"
printf '1000000\n' >"$TMP/cg/docker-CID.scope/memory.current"
printf 'anon 5\ninactive_file 400000\n' >"$TMP/cg/docker-CID.scope/memory.stat"
sleep 300 & SLEEPER=$!
export FAKE_PID="$SLEEPER"
cat >"$BIN/docker" <<'FAKE'
#!/usr/bin/env bash
case "$1" in
inspect) case "$*" in *-db) exit 1;; esac
         echo "2026-10-16T00:00:00.5Z 3 $FAKE_PID CID";;
exec) cat >/dev/null
      printf 'Online players: 152 (max: 160)\nActive connections: 152 (max: 160) Queued connections: 0 (max: 0)\nServer uptime: 1 Day 2 Hours 8 Minutes 5 Seconds.\nUpdate time diff: 37.\n';;
esac
FAKE
printf '#!/usr/bin/env bash\nexit 0\n' >"$BIN/journalctl"
chmod +x "$BIN/docker" "$BIN/journalctl"
obs() { PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" "$@"; }

FAILED=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1" >&2; FAILED=1; }
t() { # name cond-exit
    if [ "$2" = 0 ]; then ok "$1"; else bad "$1"; fi
}
jq_() { python3 -I -c "import json,sys; r=json.loads(sys.stdin.read().splitlines()[$1]); print($2)"; }

# ---- first row: keys, null cpu delta, parsed console, failed db probe is null + errors
printf 'x\n' >"$LOGD/Bots.log"; : >"$LOGD/Server.log"; : >"$LOGD/SqlDetail.log"
OUT="$(obs testslice sample --once)"; RC=$?
t "--once exits 0" "$RC"
need="ts target ws_started_at ws_restart_count ws_pid ws_cpu_cores ws_rss_bytes ws_cgroup_mem_bytes db_cpu_cores db_rss_bytes db_cgroup_mem_bytes online online_max uptime_s update_diff_ms Bots_bytes Bots_rotated Bots_written SqlDetail_bytes SqlDetail_rotated SqlDetail_written Server_bytes Server_rotated Server_written bot_login_queued segfaults errors"
miss="$(printf '%s' "$OUT" | python3 -I -c "import json,sys; r=json.load(sys.stdin); print(' '.join(k for k in '$need'.split() if k not in r))")"
[ -z "$miss" ]; t "row has every key (missing: $miss)" $?
printf '%s' "$OUT" | python3 -I -c "
import json,sys; r=json.load(sys.stdin)
assert r['ws_cpu_cores'] is None, 'first-row cpu'
assert r['ws_rss_bytes']>0 and r['ws_pid']==$SLEEPER
assert r['ws_cgroup_mem_bytes']==600000, r['ws_cgroup_mem_bytes']
assert (r['online'],r['online_max'],r['uptime_s'],r['update_diff_ms'])==(152,160,94085,37)
assert r['ws_restart_count']==3 and r['bot_login_queued']==0 and r['Bots_written'] is None
assert r['db_cpu_cores'] is None and r['db_rss_bytes'] is None
assert any(e.startswith('db:') for e in r['errors']), r['errors']
assert r['segfaults']==0"
t "first row: cpu null, values parsed, failed db probe -> null + errors" $?

# ---- three rows: cpu non-null from row 2, rotation accounting between rows 1 and 2
rm -f "$LOGD"/*; printf 'x\n' >"$LOGD/Bots.log"; : >"$LOGD/Server.log"; : >"$LOGD/SqlDetail.log"
S="$TMP/s.jsonl"
PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" testslice sample --out "$S" --interval 3 --count 3 &
SP=$!
for _ in $(seq 100); do [ -s "$S" ] && break; sleep 0.1; done
printf 'login holder queued for Player-1\n' >>"$LOGD/Bots.log"      # 32 bytes in the old file
mv "$LOGD/Bots.log" "$LOGD/Bots.log.1"
printf 'a\nlogin holder queued for Player-2\nb\n' >"$LOGD/Bots.log"   # 38 bytes in the new file
wait "$SP"; t "sample --count 3 exits 0" $?
[ "$(wc -l <"$S")" = 3 ]; t "3 rows written" $?
jq_ 1 "r['ws_cpu_cores'] is not None and r['Bots_rotated']==1 and r['Bots_written']==70 and r['bot_login_queued']==2" <"$S" | grep -q True
t "rotation: written = old tail + new file, queued counted across both" $?
jq_ 2 "r['Bots_written']==0 and r['bot_login_queued']==0 and r['ws_cpu_cores'] is not None" <"$S" | grep -q True
t "row 3: no growth, cpu non-null" $?

# ---- structured events: holder_queued rows in <logdir>/bots-events.sqlite count in (prev, now] (item 838)
rm -f "$LOGD"/*; printf 'x\n' >"$LOGD/Bots.log"; : >"$LOGD/Server.log"; : >"$LOGD/SqlDetail.log"
E="$TMP/e.jsonl"; DB="$LOGD/bots-events.sqlite"
python3 -I - "$DB" <<'PY'
import sqlite3, sys, time
c = sqlite3.connect(sys.argv[1])
c.execute("PRAGMA journal_mode=WAL")
c.execute("CREATE TABLE event (t INTEGER, subsystem TEXT, feature TEXT, type TEXT)")
old = int(time.time() * 1000) - 600000       # before the first sample: outside every window
c.executemany("INSERT INTO event VALUES (?,?,?,?)", [(old, "Pool", "login", "holder_queued")] * 4)
c.commit()
PY
PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" testslice sample --out "$E" --interval 3 --count 3 &
SP=$!
for _ in $(seq 100); do [ -s "$E" ] && break; sleep 0.1; done
python3 -I - "$DB" <<'PY'
import sqlite3, sys, time
c = sqlite3.connect(sys.argv[1]); n = int(time.time() * 1000)
rows = [(n, "Pool", "login", "holder_queued")] * 3 + [(n, "Pool", "login", "other"), (n, "Pool", "logout", "holder_queued"),
        (n + 3600000, "Pool", "login", "holder_queued")]      # wrong type / feature / in the future
c.executemany("INSERT INTO event VALUES (?,?,?,?)", rows); c.commit()
PY
printf 'login holder queued for Player-1\n' >>"$LOGD/Bots.log"      # the text line adds to the events
wait "$SP"; t "events: sample --count 3 exits 0" $?
jq_ 0 "r['bot_login_queued']==0" <"$E" | grep -q True; t "events: first sample counts nothing (old rows ignored)" $?
jq_ 1 "r['bot_login_queued']==4 and r['errors'].count('x')==0 and not any(e.startswith('events') for e in r['errors'])" <"$E" | grep -q True
t "events: row 2 = 1 text line + 3 events in the window" $?
jq_ 2 "r['bot_login_queued']==0" <"$E" | grep -q True; t "events: row 3 counts nothing new" $?
# no table -> no rows + an errors entry; no file -> no rows, no error
rm -f "$DB" "$DB-wal" "$DB-shm"; python3 -I -c "import sqlite3,sys; sqlite3.connect(sys.argv[1]).execute('CREATE TABLE other (a)')" "$DB"
PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" testslice sample --out "$TMP/e2.jsonl" --interval 1 --count 2
jq_ 1 "r['bot_login_queued']==0 and any(e.startswith('events:') for e in r['errors'])" <"$TMP/e2.jsonl" | grep -q True
t "events: missing table -> no rows + errors entry" $?
rm -f "$DB"
PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" testslice sample --out "$TMP/e3.jsonl" --interval 1 --count 2
jq_ 1 "r['bot_login_queued']==0 and not any(e.startswith('events') for e in r['errors'])" <"$TMP/e3.jsonl" | grep -q True
t "events: missing file -> no rows, no error" $?

# ---- SIGTERM ends cleanly after the current row
PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" testslice sample --out "$TMP/t.jsonl" --interval 30 &
SP=$!
for _ in $(seq 100); do [ -s "$TMP/t.jsonl" ] && break; sleep 0.1; done
kill -TERM "$SP"; wait "$SP"; RC=$?
{ [ "$RC" = 0 ] && [ "$(wc -l <"$TMP/t.jsonl")" = 1 ]; }; t "SIGTERM: exit 0, one complete row" $?

# ---- sample-report on a two-segment fixture
F="$TMP/fx.jsonl"
python3 -I - "$F" <<'PY'
import json, sys, datetime as d
G = 1024**3; rows = []
t0 = d.datetime(2026, 10, 16, tzinfo=d.timezone.utc)
for seg, (start, slope) in enumerate((("A", 0.5), ("B", -0.2))):
    for i in range(61):                       # 10 h at 10 min
        rows.append({"ts": (t0 + d.timedelta(hours=seg * 11, minutes=10 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "ws_started_at": start, "ws_restart_count": seg,
                     "ws_rss_bytes": int((20 + slope * i / 6) * G), "ws_cpu_cores": 2.0 + (i % 5) / 10,
                     "update_diff_ms": 30 + i % 7, "online": 100 + i, "db_cpu_cores": 0.3,
                     "db_cgroup_mem_bytes": 2 * G, "Bots_written": 10 * 2**20 // 6,
                     "SqlDetail_written": 0, "Bots_rotated": i, "SqlDetail_rotated": 0,
                     "bot_login_queued": 1, "segfaults": 0})
open(sys.argv[1], "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY
J="$(obs sample-report "$F" --json)"
printf '%s' "$J" | python3 -I -c "
import json,sys; r=json.load(sys.stdin); s=r['segments']
assert len(s)==2 and [x['rows'] for x in s]==[61,61]
assert abs(s[0]['rss_slope_gib_h']-0.5)<1e-6 and abs(s[1]['rss_slope_gib_h']+0.2)<1e-6
assert s[1]['restart_delta']==0 and s[0]['bot_login_queued']==61
assert [v['verdict'] for v in r['verdicts']]==['growing 0.500 GiB/h','shrinking -0.200 GiB/h'], r['verdicts']"
t "sample-report: two segments, slope signs, verdicts (--json)" $?
TBL="$(obs sample-report "$F")"
[ "$(printf '%s\n' "$TBL" | grep -c '^verdict')" = 2 ] && [ "$(printf '%s\n' "$TBL" | wc -l)" = 5 ]
t "sample-report: table = header + 2 segments + 2 verdicts" $?

if [ "$FAILED" = 0 ]; then echo PASS; else echo FAIL >&2; fi
exit "$FAILED"
