#!/bin/bash
#
# ci-status.sh - the tests on GitHub Actions (.github/workflows/tests.yml):
# whether they can run on what is here, and how the last runs went.
# Changes nothing, here or on GitHub.
#
#   tools/ci-status.sh          the checks, then the last runs
#   tools/ci-status.sh watch    follow the newest run until it ends
#
# Needs gh, logged in (gh auth login).
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="lmacken/doom-pager"
ENGINE_REPO="lmacken/doomgeneric-pager"
WORKFLOW="tests.yml"

command -v gh >/dev/null || { echo "ci-status: gh is not installed" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "ci-status: gh is not logged in: gh auth login" >&2; exit 1; }

if [ "${1:-}" = watch ]; then
    id=$(gh run list -R "$REPO" -w "$WORKFLOW" -L 1 --json databaseId -q '.[0].databaseId')
    [ -n "$id" ] || { echo "ci-status: no runs yet" >&2; exit 1; }
    exec gh run watch -R "$REPO" "$id" --exit-status
fi

ok()   { echo "  ok    $*"; }
todo() { echo "  TODO  $*"; }

echo "Can CI run on what is here?"

pin=$(tr -d '[:space:]' < "$R/engine.rev" 2>/dev/null || true)
if [ -z "$pin" ]; then
    todo "no engine.rev: ./build.sh build writes it"
elif gh api "repos/$ENGINE_REPO/commits/$pin" --silent 2>/dev/null; then
    ok "the pinned engine ${pin:0:7} is on GitHub"
else
    todo "the pinned engine ${pin:0:7} is not on GitHub: git -C build/doomgeneric push origin pager"
fi

if git -C "$R" ls-files --error-unmatch .github/workflows/tests.yml engine.rev >/dev/null 2>&1; then
    ok "the workflow and engine.rev are committed"
else
    todo "the workflow and engine.rev are not committed"
fi

git -C "$R" fetch -q origin 2>/dev/null || true
branch=$(git -C "$R" symbolic-ref -q --short HEAD || echo HEAD)
ahead=$(git -C "$R" rev-list --count "origin/$branch..HEAD" 2>/dev/null || echo "?")
if [ "$ahead" = 0 ]; then
    ok "$branch is pushed"
else
    todo "$branch has $ahead commit(s) GitHub does not: git push"
fi

if [ "$(gh api "repos/$REPO/actions/permissions" -q .enabled 2>/dev/null)" = true ]; then
    ok "Actions are enabled on $REPO"
else
    todo "Actions are not enabled on $REPO (or this login cannot see): Settings > Actions"
fi

echo
echo "The last runs:"
gh run list -R "$REPO" -w "$WORKFLOW" -L 5 2>/dev/null || echo "  none yet (the workflow is not on GitHub)"
