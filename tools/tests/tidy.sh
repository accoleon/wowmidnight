#!/usr/bin/env bash
#
# tidy.sh - tools/tidy/tidy offline: a fake `docker` stands in for the tidy container. Its `cmake` writes a
# compile_commands.json listing the worktree's .cpp files, its clang-tidy reports a finding on every source
# line marked `DEREF` (a null dereference) or `MOVED` (use after move) in the TU and the headers it includes,
# and exits 124 for a TU marked `TIMEOUT`. A new finding fails; an existing one passes, also when its line
# moved; a header change analyzes the including TUs; a suppression needs a reason. No docker, no clang.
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
cp "$ROOT/tools/build/cmake-common.sh" "$T/tools/build/"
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

# a header change analyzes the TUs that include it, each at both revisions
cat >>"$R/src/server/game/Bots/Foo.h" <<'H'
// MOVED
H
commit "header change"
P4=$(gitc rev-parse HEAD)
out=$(gate "$P3" "$P4"); rc=$?
if [ "$rc" = 1 ] && grep -q "included by 3 other .cpp" <<<"$out" && grep -q "NEW src/server/game/Bots/Foo.h:3: bugprone-use-after-move" <<<"$out"; then ok "a changed header: the including TUs are analyzed and its new finding fails (counted once)"; else bad "header: rc $rc $out"; fi
if grep -q "Z.cpp" <<<"$out"; then bad "an unrelated TU was analyzed"; else ok "a TU that does not include the header is left out"; fi
out=$(PATH="$TMP/bin:$PATH" "$T/tools/tidy/tidy" gate --base "$P3" --tip "$P4" --repo "$R" --max-tus 2 2>&1)
if grep -q "capped: 2 of 3 including" <<<"$out"; then ok "the cap on including TUs is reported"; else bad "cap: $out"; fi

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

if [ "$fails" = 0 ]; then echo "tidy: all assertions passed"; else echo "tidy: $fails failed"; exit 1; fi
