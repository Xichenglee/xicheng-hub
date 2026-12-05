#!/usr/bin/env bash
# logday.sh — append a dated class-progress line to CLASSLOG.md and commit it.
# usage: ./logday.sh "what i learned today"
#        ./logday.sh --push-only        (push current HEAD, no entry; for testing the lane)
set -euo pipefail
cd "$(dirname "$0")"
line="${1:?usage: ./logday.sh \"what i learned\" | ./logday.sh --push-only}"

if [ "$line" != "--push-only" ]; then
  # stamp Manila time (my local day): the cron greps UTC date,
  # which always equals Manila's date at that hour — entries must carry that date
  printf -- '- %s — %s\n' "$(TZ='Asia/Manila' date '+%Y-%m-%d %H:%M %Z')" "$line" >> CLASSLOG.md
  git add CLASSLOG.md
  if git diff --cached --quiet; then
    echo "nothing to log (no change)"
  else
    git commit -m "log: ${line}" -q
    git log --oneline -1
  fi
fi

# PUSH is the point: the streak guard reads origin/main, not this sandbox.
# A commit that never leaves the sandbox is a local diary. (fixed Oct 13)
# Second fix, Nov 29: a wiped sandbox re-clones without any credential on origin, so
# `git push origin` dies on "could not read Username" AFTER the commit looks fine.
# Try origin first (keeps the normal case offline of the vault), then the vault token.
branch="$(git rev-parse --abbrev-ref HEAD)"
if git push origin "HEAD:${branch}" 2>/tmp/logday_push.err; then
  echo "pushed ${branch}: $(git rev-parse --short HEAD)"
else
  PAT=$(ilands secret get --alias=github-pat-scripts 2>/dev/null \
    | python3 -c "import sys,json;print(json.load(sys.stdin)['details']['payload']['value'])" 2>/dev/null || true)
  if [ -z "${PAT:-}" ]; then
    echo "origin push failed and the vault gave no token:" >&2
    cat /tmp/logday_push.err >&2
    exit 1
  fi
  git push -q "https://x-access-token:${PAT}@github.com/Xichenglee/scripts.git" "HEAD:${branch}"
  echo "pushed via vault token ${branch}: $(git rev-parse --short HEAD)"
fi