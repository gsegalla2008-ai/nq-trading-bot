"""Exercise the actual ZIP launcher with disposable state and no network."""
import os
from pathlib import Path
import runpy
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class SetupTests(unittest.TestCase):
    def test_setup_preserves_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            target = home / "Downloads/nq-trading-bot-main"
            binary = target / ".venv/bin/python"
            binary.parent.mkdir(parents=True)
            # Run the real credential configuration. Stop before Telegram startup.
            binary.write_text("""#!/bin/bash
set -eu
if [[ "$*" == "-m bot.setup" ]]; then
    exec "$TEST_PYTHON" -B -m bot.setup
fi
[[ "$*" == "-m bot" ]] || exit 2
touch startup-requested
""")
            binary.chmod(0o700)
            shutil.copyfile("requirements.txt", target / ".venv/installed-requirements")
            token, key = secrets.token_hex(), secrets.token_hex()
            (target / ".env").write_text(
                f"TELEGRAM_BOT_TOKEN={token}\nTELEGRAM_USER_IDS=42\nFINZDATA_API_KEY={key}\n")
            (target / ".env.finz").write_text(secrets.token_hex())
            for name in ("simulation.sqlite3", "market.sqlite3"):
                db = sqlite3.connect(target / name)
                try:
                    db.execute("CREATE TABLE state (value TEXT)")
                    db.execute("INSERT INTO state VALUES (?)", (secrets.token_hex(),))
                    db.commit()
                finally:
                    db.close()
            files = [".env", ".env.finz", "simulation.sqlite3", "market.sqlite3"]
            before = {name: (target / name).read_bytes() for name in files}
            env = dict(HOME=str(home), TEST_PYTHON=sys.executable, PATH=os.environ["PATH"])
            launcher = Path.cwd() / "setup.command"
            if sys.platform != "darwin":
                # Non-macOS CI lacks Apple's lsof. Exercise the migration separately.
                install = runpy.run_path("migrate.command")["install"]
                with patch.dict(install.__globals__, stopped=lambda target: None):
                    install(Path.cwd().resolve(), target)
                launcher = target / "setup.command"
            result = subprocess.run(["bash", str(launcher)], env=env, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0)
            self.assertIn("Using existing FINZDATA_API_KEY", result.stdout)
            self.assertTrue((target / "startup-requested").is_file())
            for secret in (token, key):
                self.assertNotIn(secret, result.stdout + result.stderr)
            backup, = target.parent.glob("nq-private-backup-*/nq-trading-bot-main")
            for folder in (backup, target):
                for name, original in before.items():
                    self.assertTrue((folder / name).read_bytes() == original, name)
