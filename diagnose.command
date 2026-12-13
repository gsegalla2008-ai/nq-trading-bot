#!/bin/bash
set -euo pipefail
cd -P "$(dirname "$0")"
target="$HOME/Downloads/nq-trading-bot-main"
if [[ -f .env ]]; then target="$PWD"; fi
exec "$target/.venv/bin/python" -I -B -c '
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))
from bot.diagnose import main
sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
' "$target" "$@"
