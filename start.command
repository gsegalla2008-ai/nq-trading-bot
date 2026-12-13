#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ ! -x .venv/bin/python ]]; then
  python="${PYTHON:-python3}"
  "$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Install Python 3.11+ first")'
  "$python" -m venv .venv
fi
if ! cmp -s requirements.txt .venv/installed-requirements; then
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/installed-requirements
fi
if [[ ! -e .env && -z "${TELEGRAM_BOT_TOKEN:-}" && $# == 0 ]]; then
  cp .env.example .env
  echo 'Fill in .env locally and run again.'
  exit 0
fi
exec .venv/bin/python -m bot "$@"
