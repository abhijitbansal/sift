#!/usr/bin/env bash
# Writes to the archive branch, for the publish workflow. Uses only git and jq,
# because the job that runs it holds a token that can write to the repository.
#
#   archive_branch.sh claim <checkout> <week>
#       Record a try before the API is called. Fails, so that nothing is spent, if
#       the week is published, has used up its tries, or the branch refuses the push.
#   archive_branch.sh save <checkout> <week> <dir>
#       Add the files a try left in <dir>. Never replaces a published issue.
#       Prints "published" if the branch now has the issue.
set -euo pipefail

MAX_PAID_FAILURES=2 # the same number is in src/sift/cli.py

die() { echo "$*" >&2; exit 1; }

command=${1:-} checkout=${2:-} week=${3:-} from=${4:-}
[[ $week =~ ^[0-9]{4}-[0-9]{2}$ ]] || die "Not a week: '$week'"
[[ -z $from ]] || from=$(cd "$from" && pwd)
cd "$checkout"
digest="digests/$week.json" items="digests/items/$week.json" attempts="attempts/$week.json"

push() { # message
  git -c user.name="github-actions[bot]" \
    -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit --quiet -m "$1"
  for wait in 0 5 20 60; do
    sleep "${ARCHIVE_RETRY_WAIT:-$wait}"
    if git push --quiet origin HEAD:archive; then return 0; fi
    git -c user.name=rebase -c user.email=rebase@localhost \
      pull --quiet --rebase origin archive || { git rebase --abort || true; }
  done
  return 1
}

copy() { # path
  [[ -f "$from/$1" ]] || return 0
  jq -e 'type == "object"' "$from/$1" > /dev/null || die "$1 is not a JSON object"
  mkdir -p "$(dirname "$1")"
  cp "$from/$1" "$1"
  git add "$1"
}

case $command in
  claim)
    [[ ! -e $digest ]] || die "Week $week is already published."
    mkdir -p attempts
    [[ -f $attempts ]] || jq -n --arg week "$week" '{week: $week, attempts: []}' > "$attempts"
    used=$(jq '[.attempts[] | select(.status == "started" or .status == "failed")] | length' "$attempts")
    ((used < MAX_PAID_FAILURES)) || die "Week $week has used its $MAX_PAID_FAILURES tries."
    jq --arg at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --arg run "${GITHUB_RUN_ID:-}" \
      '.attempts += [{at: $at, run: $run, status: "started"}]' "$attempts" > "$attempts.new"
    mv "$attempts.new" "$attempts"
    git add "$attempts"
    push "chore(digest): start $week" || die "The archive branch refused the push; not ranking."
    ;;
  save)
    [[ -n $from ]] || die "save needs a directory"
    if [[ -e $digest && -f "$from/$digest" ]] && ! cmp --quiet "$digest" "$from/$digest"; then
      die "Week $week is already published; not replacing it."
    fi
    [[ ! -f "$from/$digest" || -f "$from/$items" ]] || die "The issue came without its items."
    copy "$items"
    copy "$digest"
    copy "$attempts"
    if ! git diff --cached --quiet; then
      verb="record a failed try at"
      [[ ! -f "$from/$digest" ]] || verb=publish
      push "chore(digest): $verb $week" || die "Could not push. The week is in this run's artifact."
    fi
    [[ ! -e $digest ]] || echo published
    ;;
  *) die "usage: archive_branch.sh claim|save <checkout> <week> [<dir>]" ;;
esac
