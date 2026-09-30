#!/usr/bin/env bash
#
# stage-source.sh - materialize a revision into a persistent staging tree,
# refreshing only the files that actually differ.
#
# The image build used to configure a freshly copied tree on every build, which
# forces every translation unit through the compiler again. Instead the staged
# tree lives in a BuildKit cache mount and is refreshed with `git checkout`: git
# rewrites only the files whose content differs from the staging index, so an
# unchanged file keeps its timestamp, and the persistent build directory below
# only recompiles what really changed.
#
# The staged tree is a plain worktree of the copied repository, wired up with a
# `git` gitfile (gitdir: <repo>/.git) so cmake's genrev can read the commit, and
# driven with its own index file: that index is what makes the refresh a diff
# instead of a re-materialization, and it is not the repository's own index, so
# nothing about the copied checkout is treated as the staging area.
#
# Staging checks the revision out on a local branch of the repository copy it is
# given (--branch), which is what makes the revision stamp read "(bots branch)" in
# the image. That moves the *copy's* HEAD and branch ref: the copy is a disposable
# build input (the container's COPY), the caller polices its cleanliness before
# staging, and the staged tree - not the copy's own worktree - is what gets built.
#
# Usage: stage-source.sh --repo DIR --stage DIR --index FILE --rev SHA [--branch B]
# Exit: 0 staged (and asserted); 1 usage; 2 the revision is not in the repository.
#
set -euo pipefail

die() { local code="$1"; shift; printf 'stage-source: %s\n' "$*" >&2; exit "$code"; }

REPO=""
STAGE=""
INDEX=""
REV=""
BRANCH="bots"

while [ $# -gt 0 ]; do
    case "$1" in
        --repo)   REPO="${2:?--repo needs a directory}"; shift 2 ;;
        --stage)  STAGE="${2:?--stage needs a directory}"; shift 2 ;;
        --index)  INDEX="${2:?--index needs a file}"; shift 2 ;;
        --rev)    REV="${2:?--rev needs a commit}"; shift 2 ;;
        --branch) BRANCH="${2:?--branch needs a branch name}"; shift 2 ;;
        -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) die 1 "unknown option '$1' (try --help)" ;;
    esac
done

[ -n "$REPO" ] && [ -n "$STAGE" ] && [ -n "$INDEX" ] && [ -n "$REV" ] \
    || die 1 "usage: stage-source.sh --repo DIR --stage DIR --index FILE --rev SHA [--branch B]"

REPO="$(cd "$REPO" 2>/dev/null && pwd)" || die 1 "no such directory: $REPO"
[ -d "$REPO/.git" ] || die 1 "$REPO is not a plain repository (staging needs its .git directory)"
STAGE="$(mkdir -p "$STAGE" && cd "$STAGE" && pwd)"
mkdir -p "$(dirname "$INDEX")"

GITDIR="$REPO/.git"
git -C "$REPO" cat-file -e "${REV}^{commit}" 2>/dev/null \
    || die 2 "$REV is not a commit in $REPO"
REV="$(git -C "$REPO" rev-parse "${REV}^{commit}")"

# The staged tree resolves the repository through a gitfile, so `git` run by
# cmake's genrev inside the staged sources works without any environment.
printf 'gitdir: %s\n' "$GITDIR" > "$STAGE/.git"

stage_git() { GIT_INDEX_FILE="$INDEX" git --git-dir="$GITDIR" --work-tree="$STAGE" "$@"; }

# -f: the staged tree is ours to overwrite. -B: keep the branch name that the
# revision stamp reports (bots / master), not a detached HEAD.
stage_git checkout -f -B "$BRANCH" "$REV" >/dev/null

head="$(stage_git rev-parse HEAD)"
actual_branch="$(stage_git symbolic-ref -q --short HEAD || true)"
leftovers="$(stage_git status --porcelain --untracked-files=no)"

[ "$head" = "$REV" ] || die 3 "staged $head, expected $REV"
[ "$actual_branch" = "$BRANCH" ] || die 3 "staged HEAD is on '$actual_branch', expected '$BRANCH'"
[ -z "$leftovers" ] || die 3 "the staged tree is dirty after the checkout (the revision stamp would be wrong)"

printf 'staged %s %s -> %s\n' "$BRANCH" "${REV:0:12}" "$STAGE"
