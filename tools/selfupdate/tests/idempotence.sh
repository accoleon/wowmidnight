#!/usr/bin/env bash
# idempotence.sh - offline fixture for the item-534 self-update scripts: a scratch root with a fake
# client build and a data/BUILD stamp (no docker is run on these paths).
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
ck "vanilla tag" "$("$T/tools/selfupdate/vanilla-image.sh" --print-tag)" "trinitycore/trinitycore:upstream-70391"
exit "$fail"
