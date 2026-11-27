#!/usr/bin/env bash
# Keep the sentinel's run state on its own branch, never on the code branch.
#
#   apps/sentinel/state_branch.sh restore [state_dir]   copy the saved state into the state folder (nothing saved: no change)
#   apps/sentinel/state_branch.sh save    [state_dir]   commit the state folder to the state branch and push it
#
# The branch (default `sentinel-state`) is an orphan branch that holds only apps/sentinel/state/. `save` creates it when
# it is missing and adds one commit per save when something changed. It never touches the branch you are on, the working
# tree or the index of the checkout, and creates no local branch or worktree: it builds the commit with git plumbing
# (a temporary index) and pushes it, so the checkout's own push credentials apply. It does not save dist/ (the built site, rebuilt every run and uploaded as an artifact) or
# __pycache__. It refuses a branch name that is the current branch, main or master.
#
# Environment: REMOTE (default origin), BRANCH (default sentinel-state), REPO (default: the git checkout of the current
# directory, else the one this script is in; the push goes to REMOTE of that repository, so set REPO when in doubt),
# STATE_DIR is the argument (default: SENTINEL_STATE or <this folder>/state). No network is used other than git's own
# fetch and push to REMOTE; a remote that is a local path works the same way (the test uses one).
set -euo pipefail

cmd="${1:-}"; shift || true
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${REPO:-$(git rev-parse --show-toplevel 2>/dev/null || git -C "$HERE" rev-parse --show-toplevel)}"
REMOTE="${REMOTE:-origin}"
BRANCH="${BRANCH:-sentinel-state}"
STATE="${1:-${SENTINEL_STATE:-$HERE/state}}"
PREFIX="apps/sentinel/state"

case "$cmd" in restore|save) ;; *) echo "usage: state_branch.sh restore|save [state_dir]" >&2; exit 2 ;; esac

current="$(git -C "$REPO" symbolic-ref --short -q HEAD || true)"
if [ "$BRANCH" = "main" ] || [ "$BRANCH" = "master" ] || [ "$BRANCH" = "$current" ]; then
  echo "refusing: '$BRANCH' is a code branch; run state goes to its own branch (default sentinel-state)" >&2; exit 2
fi

have_remote_branch=0
if git -C "$REPO" ls-remote --exit-code --heads "$REMOTE" "$BRANCH" >/dev/null 2>&1; then
  git -C "$REPO" fetch -q --no-tags "$REMOTE" "+refs/heads/$BRANCH:refs/remotes/$REMOTE/$BRANCH"
  have_remote_branch=1
fi

case "$cmd" in
restore)
  if [ "$have_remote_branch" = 0 ]; then
    echo "state restore: no '$BRANCH' branch on $REMOTE yet; the run starts from the seed"; exit 0
  fi
  mkdir -p "$STATE"
  if ! git -C "$REPO" cat-file -e "$REMOTE/$BRANCH:$PREFIX" 2>/dev/null; then
    echo "state restore: '$BRANCH' holds no $PREFIX; nothing restored"; exit 0
  fi
  # Only a state this script saved is restored: it carries a format marker. A branch of the same name holding anything
  # else (a stray test push, a hand-made branch) is ignored, and the next save replaces its contents.
  if [ "$(git -C "$REPO" show "$REMOTE/$BRANCH:$PREFIX/STATE_FORMAT" 2>/dev/null || true)" != "sentinel-state/1" ]; then
    echo "state restore: '$BRANCH' on $REMOTE was not saved by this script (no STATE_FORMAT marker); ignored, the run starts from the seed"; exit 0
  fi
  git -C "$REPO" archive "$REMOTE/$BRANCH" "$PREFIX" | tar -x --strip-components=3 -C "$STATE"
  echo "state restore: $(find "$STATE" -type f | wc -l | tr -d ' ') file(s) from $REMOTE/$BRANCH ($(git -C "$REPO" rev-parse --short "$REMOTE/$BRANCH")) into $STATE"
  ;;
save)
  [ -d "$STATE" ] || { echo "state save: no state folder at $STATE" >&2; exit 1; }
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  mkdir -p "$tmp/stage/$PREFIX"
  tar -C "$STATE" --exclude=./dist --exclude=__pycache__ -cf - . | tar -C "$tmp/stage/$PREFIX" -xf -
  echo "sentinel-state/1" > "$tmp/stage/$PREFIX/STATE_FORMAT"
  export GIT_INDEX_FILE="$tmp/index"
  gitdir="$(git -C "$REPO" rev-parse --absolute-git-dir)"
  (cd "$tmp/stage" && git --git-dir="$gitdir" --work-tree=. add -A -f -- .)
  tree="$(git -C "$REPO" write-tree)"
  parent_args=()
  if [ "$have_remote_branch" = 1 ]; then
    if [ "$(git -C "$REPO" rev-parse "$REMOTE/$BRANCH^{tree}")" = "$tree" ]; then
      echo "state save: nothing changed since $(git -C "$REPO" rev-parse --short "$REMOTE/$BRANCH"); no commit"; exit 0
    fi
    parent_args=(-p "$(git -C "$REPO" rev-parse "$REMOTE/$BRANCH")")
  fi
  commit="$(GIT_AUTHOR_NAME="${GIT_AUTHOR_NAME:-sentinel-state}" GIT_AUTHOR_EMAIL="${GIT_AUTHOR_EMAIL:-sentinel-state@users.noreply.github.com}" \
            GIT_COMMITTER_NAME="${GIT_AUTHOR_NAME:-sentinel-state}" GIT_COMMITTER_EMAIL="${GIT_AUTHOR_EMAIL:-sentinel-state@users.noreply.github.com}" \
            git -C "$REPO" commit-tree "$tree" "${parent_args[@]}" -m "sentinel state $(date -u +%Y-%m-%dT%H:%MZ)")"
  git -C "$REPO" push -q "$REMOTE" "$commit:refs/heads/$BRANCH"
  echo "state save: pushed $(git -C "$REPO" rev-parse --short "$commit") to $REMOTE/$BRANCH ($(git -C "$REPO" ls-tree -r --name-only "$commit" | wc -l | tr -d ' ') file(s))"
  ;;
esac
