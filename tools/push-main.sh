#!/bin/bash
#
# push-main.sh - put HEAD on GitHub's main, through CI.
#
# main on GitHub takes only commits that the tests workflow has passed (a
# ruleset that requires the check "tests"), so a plain "git push" of an
# untested commit is refused. This pushes HEAD to the branch ci-staging
# first, follows the run there, and pushes HEAD to main once it passes.
#
#   tools/push-main.sh
#
# Needs gh, logged in. HEAD has to be a fast-forward of origin/main, and
# the engine commit engine.rev names has to be on GitHub already.
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="lmacken/doom-pager"
ENGINE_REPO="lmacken/doomgeneric-pager"
STAGING="ci-staging"
WORKFLOW="tests.yml"

die() { echo "push-main: $*" >&2; exit 1; }
say() { echo "==> $*"; }

command -v gh >/dev/null || die "gh is not installed"
gh auth status >/dev/null 2>&1 || die "gh is not logged in: gh auth login"

cd "$R"
sha=$(git rev-parse HEAD)
git fetch -q origin main
git merge-base --is-ancestor origin/main HEAD || die "HEAD is not a fast-forward of origin/main: rebase onto it first"
[ "$sha" != "$(git rev-parse origin/main)" ] || { say "main on GitHub is HEAD already"; exit 0; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "push-main: (the working tree has changes that are not committed: they are not pushed)" >&2
fi

pin=$(tr -d '[:space:]' < engine.rev)
gh api "repos/$ENGINE_REPO/commits/$pin" --silent 2>/dev/null \
    || die "the engine ${pin:0:7} (engine.rev) is not on GitHub: git -C build/doomgeneric push origin pager"

# The conclusion of the check "tests" on a commit, empty when there is none
check() {
    gh api "repos/$REPO/commits/$1/check-runs?check_name=tests" \
        -q '[.check_runs[] | select(.app.id == 15368)][0].conclusion // empty' 2>/dev/null
}

if [ "$(check "$sha")" = success ]; then
    say "${sha:0:7} has passed the tests already"
else
    say "Pushing ${sha:0:7} to $STAGING for the tests"
    git push -q --force origin "$sha:refs/heads/$STAGING"
    id=""
    for _ in $(seq 30); do
        id=$(gh run list -R "$REPO" -w "$WORKFLOW" -c "$sha" -L 1 --json databaseId -q '.[0].databaseId // empty')
        [ -n "$id" ] && break
        sleep 4
    done
    [ -n "$id" ] || die "no run of $WORKFLOW started for ${sha:0:7}: see https://github.com/$REPO/actions"
    say "Following https://github.com/$REPO/actions/runs/$id"
    gh run watch -R "$REPO" "$id" --exit-status --interval 20 >/dev/null \
        || die "the tests failed: gh run view -R $REPO $id --log-failed; what the failed cases left: gh run download -R $REPO $id -n test-output"
fi

say "Pushing ${sha:0:7} to main"
git push origin "$sha:refs/heads/main"
