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
exec 3>&1 1>&2 # only the result goes to stdout

MAX_PAID_FAILURES=2 # the same number is in src/sift/cli.py

die() { echo "$*" >&2; exit 1; }

command=${1:-} checkout=${2:-} week=${3:-} from=${4:-}
[[ $week =~ ^[0-9]{4}-[0-9]{2}$ ]] || die "Not a week: '$week'"
[[ -z $from ]] || from=$(cd "$from" && pwd)
cd "$checkout"
digest="digests/$week.json" items="digests/items/$week.json" attempts="attempts/$week.json"

commit() { # message
  git -c user.name="github-actions[bot]" \
    -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit --quiet -m "$1"
}

copy() { # path
  [[ -f "$from/$1" ]] || return 0
  jq -e 'type == "object"' "$from/$1" > /dev/null || die "$1 is not a JSON object"
  mkdir -p "$(dirname "$1")"
  cp "$from/$1" "$1"
  git add "$1"
}

claim() {
  local used
  [[ ! -e $digest ]] || die "Week $week is already published."
  mkdir -p attempts
  [[ -f $attempts ]] || jq -n --arg week "$week" '{week: $week, attempts: []}' > "$attempts"
  used=$(jq '[.attempts[] | select(.status == "started" or .status == "failed")] | length' "$attempts")
  ((used < MAX_PAID_FAILURES)) || die "Week $week has used its $MAX_PAID_FAILURES tries."
  jq --arg at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --arg run "${GITHUB_RUN_ID:-}" \
    '.attempts += [{at: $at, run: $run, status: "started"}]' "$attempts" > "$attempts.new"
  mv "$attempts.new" "$attempts"
  git add "$attempts"
  commit "chore(digest): start $week"
}

# Adds only this try's outcome, so an old run can never erase a later try.
record_outcome() {
  jq -e '.attempts | type == "array"' "$from/$attempts" > /dev/null || die "Bad attempts file"
  mkdir -p attempts
  [[ -f $attempts ]] || jq -n --arg week "$week" '{week: $week, attempts: []}' > "$attempts"
  jq --slurpfile result "$from/$attempts" '
    ($result[0].attempts | last) as $new
    | def mine: .at == $new.at and .run == $new.run;
      if $new == null then .
      elif any(.attempts[]; mine) then
        .attempts |= map(if mine and .status == "started" then $new else . end)
      else .attempts += [$new] end' "$attempts" > "$attempts.new"
  mv "$attempts.new" "$attempts"
  git add "$attempts"
}

save() {
  local verb="record a failed try at"
  if [[ -f "$from/$digest" ]]; then
    verb=publish
    [[ -f "$from/$items" ]] || die "The issue came without its items."
    if [[ -e $digest ]] && ! cmp --quiet "$digest" "$from/$digest"; then
      die "Week $week is already published; not replacing it."
    fi
    copy "$items"
    copy "$digest"
  fi
  if [[ -f "$from/$attempts" ]]; then record_outcome; fi
  git diff --cached --quiet || commit "chore(digest): $verb $week"
}

case $command in
  claim) failed="The archive branch refused the push; not ranking." ;;
  save)
    failed="Could not push. The week is in this run's artifact."
    [[ -n $from ]] || die "save needs a directory"
    ;;
  *) die "usage: archive_branch.sh claim|save <checkout> <week> [<dir>]" ;;
esac

# Every try starts from the newest state of the branch and applies the change
# again, so losing a race to another push needs no merge.
for wait in 0 5 20 60; do
  sleep "${ARCHIVE_RETRY_WAIT:-$wait}"
  git fetch --quiet origin archive || continue
  git checkout --quiet --detach FETCH_HEAD
  if [[ $command == claim ]]; then claim; else save; fi
  if git push --quiet origin HEAD:archive; then
    if [[ -e $digest ]]; then echo published >&3; fi
    exit 0
  fi
done
die "$failed"
