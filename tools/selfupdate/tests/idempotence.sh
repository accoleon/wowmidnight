#!/usr/bin/env bash
# idempotence.sh - offline fixture for the item-534 self-update scripts: a scratch root with a fake
# client build and a data/BUILD stamp (no docker is run on these paths).
# shellcheck disable=SC2015  # the `A && ok || fail` assertion idiom: ok never fails
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/tools/stack" "$T/tools/selfupdate" "$T/client" "$T/data"
cp "$SRC/extract-client-data.sh" "$T/"
cp "$SRC/tools/stack/lib.sh" "$T/tools/stack/"
cp "$SRC/tools/selfupdate/vanilla-image.sh" "$T/tools/selfupdate/"
printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.70391||wow\n' > "$T/client/.build.info"
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }

printf 'build=70391\nextracted=x\n' > "$T/data/BUILD"
ck "key=value stamp skips" "$(cd "$T" && ./extract-client-data.sh 2>&1)" "skip: data/ already extracted for build 70391"
printf '70391\n' > "$T/data/BUILD"
ck "bare-number stamp skips" "$(cd "$T" && ./extract-client-data.sh 2>&1)" "skip: data/ already extracted for build 70391"
printf 'build=70000\n' > "$T/data/BUILD"
out="$(cd "$T" && ./extract-client-data.sh --dry-run 2>&1)"
ck "older stamp plans a do" "${out%% *}" "do:"
case "$out" in *"70000 -> 70391"*"data.pre-70000"*) echo "ok    plan names the snapshot" ;; *) echo "FAIL  plan: $out"; fail=1 ;; esac
ck "extract tag" "$("$T/tools/selfupdate/vanilla-image.sh" --print-tag)" "trinitycore/trinitycore:extract-70391"
ck "vanilla tag" "$("$T/tools/selfupdate/vanilla-image.sh" --print-tag --vanilla)" "trinitycore/trinitycore:upstream-70391"

# --- offline fakes: a docker that logs its calls, a wowdb2 whose verdict the test picks ---------------
mkdir -p "$T/bin"
cat > "$T/bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case "$1 $2" in
  "ps -q") exit 0 ;;
  "image inspect") case "$*" in *"{{.Id}}"*) echo sha256:0123456789abcdef0123; esac; exit 0 ;;
esac
if [ "$1" = run ]; then
  case "$*" in
    *"command -v mapextractor_fast"*|*"command -v mmaps_generator_fast"*) [ "${FAKE_FAST:-1}" = 1 ]; exit ;;
    *"wowmidnight-build-identity"*) echo "revision=4753292b10"; exit 0 ;;
    *"--entrypoint mmaps_generator_fast"*) echo "incremental: 51000 tiles reused from prev, 244 built or empty" ;;
    *"--entrypoint mmaps_generator "*) echo "stock generator" ;;
  esac
fi
exit 0
FAKE
cat > "$T/bin/wowdb2" <<'FAKE'
#!/usr/bin/env bash
if [ "${FAKE_GATE:-ok}" = ok ]; then echo "Item                 ok   10 rows"; exit 0; fi
echo "Spell                FAIL layout hash mismatch"; echo "Item                 ok   10 rows"; exit 1
FAKE
chmod +x "$T/bin/docker" "$T/bin/wowdb2"
export PATH="$T/bin:$PATH" FAKE_LOG="$T/docker.log" WOWDB2="$T/bin/wowdb2" EXTRACT_REFLINK=auto
# only the tools' stage commands matter here: skip the snapshot/dedupe machinery and the image build
reset_run() { rm -rf "$T/data" "$T/data.new" "$T/data.pre-70000"; mkdir -p "$T/data" "$T/data.pre-70000/mmaps"; : > "$FAKE_LOG"
              printf 'build=70000\n' > "$T/data/BUILD"; mkdir -p "$T/data/dbc" "$T/data/gt"; : > "$T/data/dbc/stale"; }
run() { (cd "$T" && ./extract-client-data.sh --image fake:img --no-dedupe "$@" 2>&1); }

# prev snapshot selection: the sidecar present -> incremental from data.pre-<old build>
reset_run; : > "$T/data.pre-70000/mmaps/.inputs.tsv"
out="$(cd "$T" && ./extract-client-data.sh --dry-run 2>&1)"
case "$out" in *"mmaps=incremental from data.pre-70000"*) echo "ok    dry-run plans incremental" ;; *) echo "FAIL  dry-run incremental: $out"; fail=1 ;; esac
out="$(run)"; rc=$?
ck "incremental run exits 0" "$rc" "0"
grep -q 'mapextractor_fast.*-t 8\|-t 8.*-i /wowclient' "$FAKE_LOG" && echo "ok    stage 1 uses mapextractor_fast -t 8" || { echo "FAIL  stage 1 tool"; fail=1; }
grep -q -- '--incremental /trinity/prev' "$FAKE_LOG" && grep -q -- '--write-inputs\|--incremental' "$FAKE_LOG" && echo "ok    stage 4 --incremental <prev>" || { echo "FAIL  stage 4 args"; fail=1; }
grep -q "data.pre-70000:/trinity/prev:ro" "$FAKE_LOG" && echo "ok    prev snapshot mounted read-only" || { echo "FAIL  prev mount"; fail=1; }
[ ! -e "$T/data/dbc/stale" ] && echo "ok    dbc/gt cleared before stage 1" || { echo "FAIL  dbc not cleared"; fail=1; }
ck "BUILD records reuse counts" "$(sed -n 's/^mmaps_incremental=//p' "$T/data/BUILD")" "reused=51000 built=244"
ck "BUILD records mode" "$(sed -n 's/^mmaps_mode=//p' "$T/data/BUILD")" "incremental"
ck "BUILD records rev" "$(sed -n 's/^extractor_rev=//p' "$T/data/BUILD")" "4753292b10"

# --full forces a non-incremental build but still writes the sidecar
reset_run; : > "$T/data.pre-70000/mmaps/.inputs.tsv"; out="$(run --full)"
grep -q -- '--incremental' "$FAKE_LOG" && { echo "FAIL  --full still incremental"; fail=1; } || echo "ok    --full is not incremental"
grep -q -- '--write-inputs' "$FAKE_LOG" && echo "ok    --full writes the sidecar" || { echo "FAIL  --full sidecar"; fail=1; }

# no sidecar in the snapshot -> full (with --write-inputs)
reset_run; out="$(run)"
grep -q -- '--incremental' "$FAKE_LOG" && { echo "FAIL  no sidecar yet incremental"; fail=1; } || echo "ok    no sidecar -> full build"

# image without the fast tools -> stock tools, no fast-only flags
reset_run; : > "$T/data.pre-70000/mmaps/.inputs.tsv"; FAKE_FAST=0 run >/dev/null
grep -q -- '--entrypoint mapextractor ' "$FAKE_LOG" && grep -q -- '--entrypoint mmaps_generator ' "$FAKE_LOG" && ! grep -q -- ' -t 8\|--incremental\|--write-inputs' "$FAKE_LOG" \
    && echo "ok    stock fallback" || { echo "FAIL  stock fallback"; fail=1; }

# layout gate refusal: no data/BUILD stamp for the new build, the failing table is printed
reset_run; out="$(FAKE_GATE=fail run)"; rc=$?
ck "gate failure exits non-zero" "$([ "$rc" != 0 ] && echo yes)" "yes"
case "$out" in *"Spell"*"FAIL"*) echo "ok    gate prints the failing table" ;; *) echo "FAIL  gate output: $out"; fail=1 ;; esac
ck "gate refusal leaves the old stamp" "$(sed -n 's/^build=//p' "$T/data/BUILD")" "70000"
grep -q -- '--entrypoint mmaps_generator' "$FAKE_LOG" && { echo "FAIL  gate did not stop before stage 4"; fail=1; } || echo "ok    gate refuses before the long stage"
reset_run; out="$(FAKE_GATE=fail run --skip-layout-gate)"; rc=$?
ck "--skip-layout-gate stamps" "$rc $(sed -n 's/^build=//p' "$T/data/BUILD")" "0 70391"
exit "$fail"
