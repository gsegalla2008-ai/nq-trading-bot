#!/bin/bash
# Run from a trusted checkout with the bot stopped. No sudo, resets or cleanup.
set -euo pipefail
umask 077
cd -P "$(dirname "$0")"
fail() { echo "$1" >&2; exit 1; }
[[ "$(git rev-parse --show-toplevel)" == "$PWD" ]] || fail 'For ZIP installs run migrate.command from a separate trusted release.'
[[ "$(git symbolic-ref --short HEAD)" == main ]] || fail 'Switch to main first.'
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || fail 'Tracked changes present.'
url=https://github.com/gsegalla2008-ai/nq-trading-bot.git
[[ "$(git remote get-url origin)" == "$url" ]] || fail 'Unexpected origin.'
for file in .env .env.finz simulation.sqlite3 market.sqlite3; do
  [[ ! -L "$file" ]] || fail 'Refusing linked private files.'
done
git -c http.followRedirects=false -c protocol.allow=never -c protocol.https.allow=always \
  fetch --no-tags --no-recurse-submodules origin refs/heads/main
target=$(git rev-parse --verify 'FETCH_HEAD^{commit}')
git merge-base --is-ancestor HEAD "$target" || fail 'Update is not a fast-forward.'
# Reject tracked secrets, databases, symlinks, submodules and non-code paths.
for tree in HEAD "$target"; do
  listing=$(git ls-tree -r "$tree")
  while IFS=$'\t' read -r meta path; do
    [[ "$meta" == "100644 blob "* || "$meta" == "100755 blob "* ]] || fail 'Unsafe file type.'
    case "$path" in
      .env.example|.gitignore|README.md|AGENTS.md|RISK_POLICY.md|requirements.txt|start.command|update.command|migrate.command|setup.command|diagnose.command) ;;
      bot/*.py|tests/*.py|docs/*.md|.github/workflows/*.yml) ;;
      *) fail 'Unexpected tracked path. Review update manually.' ;;
    esac
    if [[ -e "$path" || -L "$path" ]]; then
      git ls-files --error-unmatch -- "$path" >/dev/null 2>&1 || fail 'Local file collision.'
    fi
  done <<< "$listing"
done
git -c core.hooksPath=/dev/null merge --ff-only --no-overwrite-ignore "$target"
echo 'Updated. Run ./start.command when ready.'
