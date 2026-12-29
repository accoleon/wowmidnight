#!/usr/bin/env bash
#
# build.sh - builds the roadmap tool and puts it where tools/roadmap/roadmap (a link) points.
#
#   tools/roadmap/build.sh          build and install $RUNTIME_ROOT/bin/roadmap (every checkout uses it at once)
#   tools/roadmap/build.sh --test   run the test suite on a build of this checkout; installs nothing
#
# Rust comes from mise (`mise install rust@<version>`); mise fetches the pinned version when it is missing. The
# post-merge hook runs this in the main checkout when a merge changes tools/roadmap/.
set -euo pipefail
RUST=1.101.0
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# shellcheck source=tools/stack/runtime-trees.sh
. "$ROOT/tools/stack/runtime-trees.sh"
MAIN="$(dirname "$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir)")"
RT="$(runtime_root "$MAIN")"
export CARGO_TARGET_DIR="$RT/build/roadmap"
cd "$HERE"
cargo() { mise exec "rust@$RUST" -- cargo "$@"; }

case "${1:-}" in
    --test) cargo test --quiet --locked ;;
    "")
        cargo build --release --quiet --locked
        mkdir -p "$RT/bin"
        new="$(mktemp "$RT/bin/.roadmap.XXXXXX")"
        trap 'rm -f "$new"' EXIT
        install -m 755 "$CARGO_TARGET_DIR/release/roadmap" "$new"
        mv -f "$new" "$RT/bin/roadmap"
        echo "roadmap: installed $RT/bin/roadmap"
        ;;
    *) sed -n '3,/^set -e/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//;$d'; exit 2 ;;
esac
