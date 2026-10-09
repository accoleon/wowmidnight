# shellcheck shell=bash
# runtime-trees.sh - the ONE definition of where the runtime trees live (ROADMAP item 318) and how a
# script that *replaces* one reaches it. Sourced by `stack.sh` and `update-tdb.sh`; the mover and
# verifier is `tools/stack/runtime-relocate.sh`.
#
# The runtime data - `client/`, `data/`, `mysql/`, `tdb/`, `logs/` and the stack directories under
# `stacks/` - is ~285 GB. Since 2026-10-01 it lives OUTSIDE the checkout, in RUNTIME_ROOT, and the
# checkout carries one symlink per name, so anything that copies the checkout copies links (the
# harness's `isolated: true` worker copies walk git-ignored trees; a `cp -a` of the root used to be
# 165 GB). Not relocated: `stacks/*.yml` and `stacks/README.md` (tracked), `stacks/evidence-archive-*/`
# (a curated evidence set committed files cite by path) and `initdb/`.
#
# Two rules for every caller:
#   * READING or WRITING *through* the checkout path is always right - the shell, `docker`,
#     `docker compose` and the container-side helpers all follow the link, and a running container
#     keeps the mount it made before the move (a bind mount holds the inode, not the name).
#   * REPLACING the whole tree (`mv`, `rm -rf`, a rename) must target `runtime_dir`. Replacing the
#     checkout path replaces the *link*: the path then holds a fresh empty directory (for `mv`, no
#     directory at all - and `docker compose` creates one), while the real data is orphaned. That is
#     exactly the bug `update-tdb.sh --reset-db` had with `mv "$ROOT/mysql"`.

# The directory the runtime trees live in, outside the checkout. Overridable so a test can point it
# somewhere small.
runtime_root() { # runtime_root <repo-root>
    printf '%s' "${RUNTIME_ROOT:-$(dirname "$1")/wowmidnight-runtime}"
}

# The real path behind a checkout path: the runtime copy when the name has been relocated (it is a
# symlink), the checkout path itself when it has not - so a caller stays correct before, during and
# after the move.
runtime_dir() { # runtime_dir <repo-root> <path relative to it, e.g. mysql | stacks/db-template>
    local root="$1" rel="$2"
    if [ -L "$root/$rel" ]; then
        printf '%s/%s' "$(runtime_root "$root")" "$rel"
    else
        printf '%s' "$root/$rel"
    fi
}
