#!/bin/bash
set -euo pipefail
umask 077
cd -P "$(dirname "$0")"
target="$HOME/Downloads/nq-trading-bot-main"
if [[ ! "$PWD" -ef "$target" ]]; then
  /usr/bin/python3 -I migrate.command
  cd -P "$target"
fi
.venv/bin/python -m bot.setup
exec ./start.command
