#!/usr/bin/env bash
#
# tidy.sh - tools/tidy/tidy offline: a fake `docker` stands in for the tidy container. Its `cmake` writes a
# compile_commands.json listing the worktree's .cpp files, its clang-tidy reports a finding on every source
# line marked `DEREF` (a null dereference) or `MOVED` (use after move) in the TU and the headers it includes,
# and exits 124 for a TU marked `TIMEOUT`. A new finding fails; an existing one passes, also when its line
# moved; the base is analyzed only for a finding no landed revision's result has; a changed header no changed
# .cpp includes is analyzed through one .cpp that does; a pool has its own lock; the containers of dead runs are
# removed. A suppression needs a reason. No docker, no clang.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
TMP="$(mktemp -d)"
trap 'git -C "$TMP/repo" worktree prune 2>/dev/null; rm -rf "$TMP"' EXIT
fails=0
ok() { printf 'ok   %s\n' "$1"; }
bad() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }

T="$TMP/root"
mkdir -p "$T/tools/tidy" "$T/tools/build" "$T/docker" "$TMP/bin" "$TMP/state"
cp "$ROOT/tools/tidy/tidy" "$ROOT/tools/tidy/clang-tidy.yaml" "$T/tools/tidy/"
cp "$ROOT/tools/build/cmake-common.sh" "$ROOT/tools/build/compile-cpus.sh" "$T/tools/build/"
cp "$ROOT/docker/Dockerfile.tidy" "$T/docker/"
chmod +x "$T/tools/tidy/tidy"
: >"$T/tools/tidy/suppressions.txt"

cat >"$TMP/bin/docker" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path
state = Path(os.environ["FAKE_STATE"])
a = sys.argv[1:]
with open(state / "calls.log", "a") as f:
    f.write(" ".join(a) + "\n")
if a[0] == "ps":
    print((state / "ps").read_text() if (state / "ps").exists() else "")
    sys.exit(0)
if a[0] in ("image", "rm", "build"):
    sys.exit(0)
def mounts(name):
    return json.loads((state / f"{name}.json").read_text())
if a[0] == "run":
    name = a[a.index("--name") + 1]
    m = {}
    for i, x in enumerate(a):
        if x == "-v":
            host, cont = a[i + 1].split(":")[:2]
            m[cont] = host
    (state / f"{name}.json").write_text(json.dumps(m))
    sys.exit(0)
name, argv = a[1], a[2:]
if argv[:2] == ["nice", "-n"]:
    argv = argv[3:]
m = mounts(name)
if argv[0] == "git":
    sys.exit(0)
if argv[0] == "cmake" and argv[1] == "-S":
    src, build = Path(m["/src"]), Path(m["/build"])
    (state / "cmake-args").write_text(" ".join(argv))
    db = [{"file": "/src/" + str(p.relative_to(src)), "directory": "/build", "command": "clang++-19 -c"}
          for p in sorted(src.rglob("*.cpp"))]
    (build / "compile_commands.json").write_text(json.dumps(db))
    sys.exit(0)
if argv[0] == "cmake":
    sys.exit(0)
if argv[0] == "timeout":
    tu = argv[-1]
    src = Path(m["/src"])
    rel = tu[len("/src/"):]
    text = (src / rel).read_text()
    if "TIMEOUT" in text:
        sys.exit(124)
    files = [rel] + [str(p.relative_to(src)) for inc in re.findall(r'#include "([^"]+)"', text)
                     for p in src.rglob(Path(inc).name)]
    for fn in files:
        for no, line in enumerate((src / fn).read_text().splitlines(), 1):
            if "DEREF" in line:
                print(f"/src/{fn}:{no}:5: warning: Called C++ object pointer is null [clang-analyzer-core.CallAndMessage]")
                print(f"   {no} |     p->Go();")
            if "MOVED" in line:
                print(f"/src/{fn}:{no}:9: warning: 'v' used after it was moved [bugprone-use-after-move]")
    sys.exit(0)
sys.exit(3)
PY
chmod +x "$TMP/bin/docker"

R="$TMP/repo"
git init -q -b bots "$R"
gitc() { git -C "$R" -c user.name=t -c user.email=t@t "$@"; }
mkdir -p "$R/src/server/game/Bots" "$R/dep/x"
cat >"$R/src/server/game/Bots/Foo.cpp" <<'CPP'
#include "Foo.h"

void Foo::Tick()
{
    int x = 1;
    Bar* p = Lookup();
    p->Go(); // DEREF
}

void Foo::Other()
{
    int y = 2;
}
CPP
printf '#pragma once\nclass Foo { void Tick(); void Other(); };\n' >"$R/src/server/game/Bots/Foo.h"
printf '#include "Foo.h"\nvoid Baz::Run()\n{\n    Foo f;\n}\n' >"$R/src/server/game/Bots/Baz.cpp"
printf '#include "Foo.h"\nvoid Qux::Run()\n{\n    Foo f;\n}\n' >"$R/src/server/game/Qux.cpp"
printf '#include "Unrelated.h"\nvoid Z()\n{\n}\n' >"$R/src/server/game/Z.cpp"
printf '// vendored\n' >"$R/dep/x/dep.cpp"
gitc add -A && gitc commit -qm base
BASE=$(gitc rev-parse HEAD)

export FAKE_STATE="$TMP/state" WOW_TIDY_DOCKER="$TMP/bin/docker" WOW_TIDY_DIR="$TMP/tidydir" WOW_TIDY_JOBS=2
tidy() { PATH="$TMP/bin:$PATH" "$T/tools/tidy/tidy" "$@" --repo "$R" 2>&1; }
commit() {   # commit <message>; the working tree's change as one commit
    gitc add -A && gitc commit -qm "$1"
}
gate() { tidy gate --base "$1" --tip "$2"; }

# needs
git -C "$R" checkout -q -b w
printf '// docs\n' >"$R/README"
commit docs
out=$(tidy needs --base "$BASE" --tip HEAD); rc=$?
if [ "$rc" = 1 ]; then ok "needs: a diff with no C++ exits 1"; else bad "needs docs: rc $rc $out"; fi
printf '// vendored, changed\n' >"$R/dep/x/dep.cpp"
commit dep
out=$(tidy needs --base HEAD~1 --tip HEAD); rc=$?
if [ "$rc" = 1 ]; then ok "needs: dep/ is not analyzed"; else bad "needs dep: rc $rc $out"; fi

# an existing finding passes; a line-shifted one is still existing
sed -i 's|^    int y = 2;|    int y = 3;|' "$R/src/server/game/Bots/Foo.cpp"
commit "touch Other"
P1=$(gitc rev-parse HEAD)
out=$(gate "$BASE" "$P1"); rc=$?
if [ "$rc" = 0 ] && grep -q "existing src/server/game/Bots/Foo.cpp:7: clang-analyzer-core.CallAndMessage" <<<"$out" \
    && grep -q "0 new, 1 existing" <<<"$out"; then ok "an existing finding in a touched file is printed and passes"; else bad "existing: rc $rc $out"; fi
if grep -q "(in Foo::Tick)" <<<"$out"; then ok "the finding names its enclosing function"; else bad "function: $out"; fi
out=$(tidy needs --base "$BASE" --tip "$P1"); rc=$?
if [ "$rc" = 0 ] && grep -q "Foo.cpp" <<<"$out"; then ok "needs: a changed .cpp exits 0 and lists it"; else bad "needs cpp: rc $rc $out"; fi

sed -i 's|^    int x = 1;|    int x = 1;\n    int shifted = 0;\n    int more = 0;|' "$R/src/server/game/Bots/Foo.cpp"
commit "shift the finding by two lines"
P2=$(gitc rev-parse HEAD)
out=$(gate "$P1" "$P2"); rc=$?
if [ "$rc" = 0 ] && grep -q "Foo.cpp:9:" <<<"$out" && grep -q "0 new, 1 existing" <<<"$out"; then ok "a line-shifted existing finding is still existing"; else bad "shift: rc $rc $out"; fi

# a new finding fails (the other function gains a null dereference)
sed -i 's|^    int y = 3;|    int y = 3;\n    Bar* q = Lookup();\n    q->Go(); // DEREF|' "$R/src/server/game/Bots/Foo.cpp"
commit "add a null dereference"
P3=$(gitc rev-parse HEAD)
out=$(gate "$P2" "$P3"); rc=$?
if [ "$rc" = 1 ] && grep -q "NEW src/server/game/Bots/Foo.cpp:16: clang-analyzer-core.CallAndMessage: Called C++ object pointer is null (in Foo::Other)" <<<"$out" \
    && grep -q "clang-tidy: new finding(s)" <<<"$out" && grep -q "1 new, 1 existing" <<<"$out"; then ok "a new finding fails with file:line, check, message"; else bad "new: rc $rc $out"; fi
n=$(grep -c "run -d" "$TMP/state/calls.log")
gate "$P2" "$P3" >/dev/null; rc=$?
n2=$(grep -c "run -d" "$TMP/state/calls.log")
if [ "$rc" = 1 ] && [ "$n" = "$n2" ]; then ok "a repeated gate reads the per-revision cache (no container started)"; else bad "cache: rc $rc, runs $n -> $n2"; fi

# suppression
FP=$(grep -o "fp:[0-9a-f]*" <<<"$out" | head -1 | cut -d: -f2)
printf '%s\n' "$FP  the pointer is checked by the caller in this fixture" >"$T/tools/tidy/suppressions.txt"
out=$(gate "$P2" "$P3"); rc=$?
if [ "$rc" = 0 ] && grep -q "suppressed (the pointer is checked by the caller in this fixture)" <<<"$out"; then ok "a suppression with a reason turns the failure into a suppressed line"; else bad "suppressed: rc $rc $out"; fi
printf 'CallAndMessage|Foo::Other\n' >"$T/tools/tidy/suppressions.txt"
out=$(gate "$P2" "$P3"); rc=$?
if [ "$rc" = 2 ] && grep -q "has no reason" <<<"$out"; then ok "a reason-less suppression is a usage error"; else bad "reasonless: rc $rc $out"; fi
printf 'CallAndMessage|Foo::Other  substring match on the key\n' >"$T/tools/tidy/suppressions.txt"
out=$(gate "$P2" "$P3"); rc=$?
if [ "$rc" = 0 ]; then ok "a substring of file|check|function|message suppresses"; else bad "substring: rc $rc $out"; fi
: >"$T/tools/tidy/suppressions.txt"

# a finding on a closing brace belongs to the function the brace closes, also after an inner block
git -C "$R" checkout -q "$P3"
printf 'void Before()\n{\n}\n\nvoid AddSC_brace()\n{\n    if (true)\n    {\n    } // DEREF\n} // DEREF\n\nstruct Late\n{\n}; // DEREF\n' >"$R/src/server/game/Brace.cpp"
commit "closing braces"
PB=$(gitc rev-parse HEAD)
out=$(gate "$P3" "$PB"); rc=$?
if [ "$rc" = 1 ] && grep -q "Brace.cpp:9:.*(in AddSC_brace)" <<<"$out" && grep -q "Brace.cpp:10:.*(in AddSC_brace)" <<<"$out" \
    && grep -q "Brace.cpp:14:.*(in <file scope>)" <<<"$out"; then ok "a finding on a closing brace names the function it closes"; else bad "closing brace: rc $rc $out"; fi
git -C "$R" checkout -q "$P3"

# a finding only an un-landed branch has is not a known one: the same change on another branch still fails
git -C "$R" checkout -q -b twin "$P2"
printf '// docs 2\n' >"$R/README"
commit "docs on the twin"
T1=$(gitc rev-parse HEAD)
gitc cherry-pick "$P3" >/dev/null
out=$(gate "$T1" HEAD); rc=$?
if [ "$rc" = 1 ] && grep -q "NEW src/server/game/Bots/Foo.cpp:16:" <<<"$out"; then ok "a finding of a branch that is no ancestor of the base is still new"; else bad "un-landed finding: rc $rc $out"; fi

# findings an ancestor's result already has need no run at the base
git -C "$R" checkout -q -b known "$P2"
printf '// docs 3\n' >"$R/README"
commit "docs before the change"
K1=$(gitc rev-parse HEAD)
sed -i 's|^    int y = 3;|    int y = 4;|' "$R/src/server/game/Bots/Foo.cpp"
commit "touch Other again"
n=$(grep -c "run -d" "$TMP/state/calls.log")
out=$(gate "$K1" HEAD); rc=$?
n2=$(grep -c "run -d" "$TMP/state/calls.log")
if [ "$rc" = 0 ] && [ $((n2 - n)) = 1 ] && grep -q "0 checked at the base: 0 new, 1 existing" <<<"$out"; then ok "a finding the nearest ancestor's result has is existing without a run at the base"; else bad "known: rc $rc, $((n2 - n)) containers: $out"; fi

# a changed header no changed .cpp includes: one including TU, its own .cpp first
git -C "$R" checkout -q "$P3"
cat >>"$R/src/server/game/Bots/Foo.h" <<'H'
// MOVED
H
commit "header change"
P4=$(gitc rev-parse HEAD)
out=$(gate "$P3" "$P4"); rc=$?
if [ "$rc" = 1 ] && grep -q "1 changed header(s): 1 including .cpp" <<<"$out" && grep -q "NEW src/server/game/Bots/Foo.h:3: bugprone-use-after-move" <<<"$out"; then ok "a changed header: one including TU is analyzed and the header's new finding fails"; else bad "header: rc $rc $out"; fi
if grep -q "existing src/server/game/Bots/Foo.cpp" <<<"$out"; then ok "the including TU of a header is its own .cpp"; else bad "header's own .cpp: $out"; fi
printf 'void Baz::Run()\n{\n    Foo g;\n}\n' | sed '1i #include "Foo.h"' >"$R/src/server/game/Bots/Baz.cpp"
printf '// MOVED\n' >>"$R/src/server/game/Bots/Foo.h"
commit "header change with an including .cpp"
out=$(gate "$P4" HEAD); rc=$?
if [ "$rc" = 1 ] && grep -q "1 changed header(s): 0 including" <<<"$out" && grep -q "NEW src/server/game/Bots/Foo.h:4:" <<<"$out"; then ok "a changed .cpp that includes the header covers it"; else bad "covered header: rc $rc $out"; fi
git -C "$R" checkout -q "$P3"
printf '#pragma once\n' >"$R/src/server/game/Unrelated.h"
printf '// touched\n' >>"$R/src/server/game/Bots/Foo.h"
commit "two headers"
out=$(tidy gate --base "$P3" --tip HEAD --max-tus 1)
if grep -q "capped: 1 of 2 including" <<<"$out"; then ok "the cap on including TUs is reported"; else bad "cap: $out"; fi

# a pool has its own lock: a held default lock does not block it, and it does block the default pool
exec 9>"$TMP/tidydir/lock"
flock 9
sed -i 's|^    int y = 3;|    int y = 5;|' "$R/src/server/game/Bots/Foo.cpp"
commit "touch for the pool"
out=$(WOW_TIDY_POOL=queue timeout 20 "$T/tools/tidy/tidy" gate --base HEAD~1 --tip HEAD --repo "$R" 2>&1 9>&-); rc=$?
if [ "$rc" = 0 ] && [ -d "$TMP/tidydir/pool-queue/wt/tidy-b" ]; then ok "a pool runs beside a held default lock, in its own directories"; else bad "pool: rc $rc $out"; fi
timeout 2 "$T/tools/tidy/tidy" gate --base HEAD~1 --tip HEAD --repo "$R" >/dev/null 2>&1 9>&-; rc=$?
if [ "$rc" = 124 ]; then ok "the default pool waits for its lock"; else bad "default lock: rc $rc"; fi
exec 9>&-

# containers: a dead run's are removed, a live run's and any other name kept; the last 8 hyperthreads are left free
sleep 0 & DEAD=$!
wait "$DEAD"
printf 'tidy-a-%s\ntidy-queue-b-%s\ntidy-a-%s\ntidy-other\n' "$DEAD" "$DEAD" "$$" >"$TMP/state/ps"
: >"$TMP/state/calls.log"
sed -i 's|^    int y = 5;|    int y = 6;|' "$R/src/server/game/Bots/Foo.cpp"
commit "touch for the reap"
WOW_TIDY_CPUSET=0-3 gate HEAD~1 HEAD >/dev/null
if grep -qx "rm -f tidy-a-$DEAD" "$TMP/state/calls.log" && grep -qx "rm -f tidy-queue-b-$DEAD" "$TMP/state/calls.log" \
    && ! grep -qE "rm -f tidy-(a-$$|other)\$" "$TMP/state/calls.log"; then ok "only the containers of dead runs are removed"; else bad "reap: $(grep 'rm -f' "$TMP/state/calls.log")"; fi
if grep -q "run -d .*--cpu-shares 128" "$TMP/state/calls.log"; then ok "the container yields to the game servers"; else bad "cpu shares: $(grep 'run -d' "$TMP/state/calls.log")"; fi
if grep -q "run -d .*--cpuset-cpus 0-3" "$TMP/state/calls.log"; then ok "the container is pinned"; else bad "cpuset: $(grep 'run -d' "$TMP/state/calls.log")"; fi
rm -f "$TMP/state/ps"

# a TU past its timeout is reported, not a finding
git -C "$R" checkout -q "$P3"
printf '// TIMEOUT\n' >>"$R/src/server/game/Z.cpp"
commit "slow TU"
P5=$(gitc rev-parse HEAD)
out=$(gate "$P3" "$P5"); rc=$?
if [ "$rc" = 2 ] && grep -q "timeout at tip: src/server/game/Z.cpp" <<<"$out"; then ok "a TU that times out is reported as timeout (and with no comparable TU the run is exit 2)"; else bad "timeout: rc $rc $out"; fi

# no C++ translation unit in the diff: nothing runs
out=$(gate "$BASE" "$BASE"); rc=$?
if [ "$rc" = 0 ] && grep -q "nothing to analyze" <<<"$out"; then ok "an empty diff analyzes nothing"; else bad "empty: rc $rc $out"; fi

# the configure argv: the build's PCH settings, a compile database, the build's own flags
if ! grep -q -- "-DUSE_COREPCH=0" "$TMP/state/cmake-args" && grep -q -- "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON" "$TMP/state/cmake-args" \
    && grep -q -- "-DSCRIPTS=static" "$TMP/state/cmake-args" && ! grep -q "ccache" "$TMP/state/cmake-args"; then ok "cmake runs with the build's argv, its PCH settings, a compile database, no ccache"; else bad "cmake args: $(cat "$TMP/state/cmake-args")"; fi

# every exec that loads the processor (the configure, the build, clang-tidy) is niced
work_execs() { grep '^exec ' "$TMP/state/calls.log" | grep -E ' cmake | clang-tidy'; }
bare=$(work_execs | grep -Ev '^exec [^ ]+ nice -n 19 ' || true)
if [ -z "$bare" ] && work_execs | grep -q ' cmake -S ' && work_execs | grep -q ' cmake --build ' && work_execs | grep -q ' clang-tidy'; then
    ok "the configure, the build and clang-tidy run at nice 19"
else bad "nice 19: ${bare:-a work exec is missing}"; fi
: >"$TMP/state/calls.log"
printf '// niced\n' >>"$R/src/server/game/Z.cpp"
sed -i '/TIMEOUT/d' "$R/src/server/game/Z.cpp"
commit "another TU"
WOW_TIDY_NICE=7 gate "$P3" HEAD >/dev/null
bare=$(work_execs | grep -Ev '^exec [^ ]+ nice -n 7 ' || true)
if [ -z "$bare" ] && work_execs | grep -q ' clang-tidy'; then ok "WOW_TIDY_NICE overrides the nice value"; else bad "WOW_TIDY_NICE: ${bare:-no work exec}"; fi

# `after`: one run at a time on the newest recorded tip; a finding opens one item; a run that cannot be made keeps its landings.
mkdir -p "$TMP/runtime"
cat >"$TMP/bin/gate" <<'SH'
#!/bin/bash
echo "gate $2 $4" >>"$AFTER_CALLS"
while [ -e "$TMP_DIR/hold" ]; do sleep 0.1; done
cat "$TMP_DIR/gate.out" 2>/dev/null
exit "$(cat "$TMP_DIR/gate.rc" 2>/dev/null || echo 0)"
SH
cat >"$TMP/bin/roadmap" <<'SH'
#!/bin/bash
if [ "$1" = --json ]; then grep -qF "$3" "$TMP_DIR/items" 2>/dev/null && echo '[{"num": 1, "lifecycle": "open"}]' || echo '[]'; exit 0; fi
printf '%s\n' "$*" >>"$TMP_DIR/items"
echo "add" >>"$AFTER_CALLS"
SH
chmod +x "$TMP/bin/gate" "$TMP/bin/roadmap"
export TMP_DIR="$TMP" AFTER_CALLS="$TMP/after.log"
after() { env -u WOW_TIDY_DIR RUNTIME_ROOT="$TMP/runtime" WOW_TIDY_GATE_CMD="$TMP/bin/gate" WOW_ROADMAP_CMD="$TMP/bin/roadmap" "$T/tools/tidy/tidy" after "$@" 2>&1; }
PEND="$TMP/runtime/queue/tidy-pending.json"
: >"$AFTER_CALLS"
out=$(after --base a0 --tip b1 --items 1,2); rc=$?
if [ "$rc" = 0 ] && [ "$(cat "$AFTER_CALLS")" = "gate a0 b1" ] && [ ! -e "$PEND" ]; then ok "after: a clean run covers the landing"; else bad "after clean: rc $rc $out"; fi
until_grep() { for _ in $(seq 300); do grep -q "$1" "$2" 2>/dev/null && return; sleep 0.1; done; }   # up to 30 s
: >"$AFTER_CALLS"; touch "$TMP/hold"
after --base b1 --tip c1 --items 3 >/dev/null & until_grep "gate b1 c1" "$AFTER_CALLS"
after --base c1 --tip c2 --items 4 >/dev/null & until_grep '"tip": "c2"' "$PEND"
after --base c2 --tip c3 --items 5 >/dev/null & until_grep '"tip": "c3"' "$PEND"
rm -f "$TMP/hold"; wait
if [ "$(cat "$AFTER_CALLS")" = "$(printf 'gate b1 c1\ngate c1 c3')" ] && [ ! -e "$PEND" ]; then ok "after: landings made during a run share one run over all of them"; else bad "after shared: $(cat "$AFTER_CALLS")"; fi
printf 'tidy: NEW src/a/Z.cpp:12: clang-analyzer-core.NullDereference: null (loaded from x) (in Z::Tick) [fp:0123456789ab]\ntidy: NEW src/a/Z.cpp:14: clang-analyzer-core.NullDereference: null (loaded from x) (in Z::Tick) [fp:0123456789ab]\n' >"$TMP/gate.out"; echo 1 >"$TMP/gate.rc"; : >"$AFTER_CALLS"
after --base c3 --tip d1 --items 6,7 >/dev/null
sed -i 's/cpp:12/cpp:16/' "$TMP/gate.out"
after --base d1 --tip d2 --items 8 >/dev/null
if [ "$(grep -c '^add' "$AFTER_CALLS")" = 1 ] && grep -q "item(s) 6, 7" "$TMP/items" && grep -q -- "--priority 2" "$TMP/items" \
    && grep -q "clang-tidy: clang-analyzer-core.NullDereference in Z::Tick" "$TMP/items"; then ok "after: a finding opens one priority 2 item naming the landed items; the same finding again opens none"; else bad "after finding: $(cat "$AFTER_CALLS" "$TMP/items")"; fi
echo 2 >"$TMP/gate.rc"; : >"$AFTER_CALLS"
after --base d2 --tip e1 --items 9 >/dev/null; rc=$?
echo 0 >"$TMP/gate.rc"
if [ "$rc" = 2 ] && grep -q '"items": \["9"\]' "$PEND" && out=$(after --base e1 --tip e2 --items 10) && grep -q "item(s) 9, 10" <<<"$out" && [ ! -e "$PEND" ]; then ok "after: a run that could not be made leaves its landings to the next"; else bad "after rc 2: rc $rc $(cat "$PEND" 2>/dev/null) $out"; fi

if [ "$fails" = 0 ]; then echo "tidy: all assertions passed"; else echo "tidy: $fails failed"; exit 1; fi
