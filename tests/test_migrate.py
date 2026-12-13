import os
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


class MigrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old = Path(tmp.name).resolve() / "nq-trading-bot-main"
        self.old.mkdir()
        self.source = Path.cwd().resolve()
        self.api = runpy.run_path("migrate.command")
        self.install = self.api["install"]
        (self.old / ".env").write_bytes(os.urandom(80))
        (self.old / ".env.finz").write_bytes(os.urandom(40))
        (self.old / ".venv").mkdir()
        (self.old / "market-data").mkdir()
        (self.old / "market-data/bars.csv").touch()
        for filename in ("simulation.sqlite3", "market.sqlite3"):
            db = sqlite3.connect(self.old / filename)
            db.execute("CREATE TABLE state (id INTEGER PRIMARY KEY)")
            db.close()
        (self.old / "market.sqlite3-wal").write_bytes(os.urandom(32))
        self.state = self.api["private_snapshot"](self.old)
        self.idle = patch.dict(self.install.__globals__, stopped=lambda target: None)
        self.idle.start()
        self.addCleanup(self.idle.stop)

    def test_release(self):
        self.assertEqual(self.api["fingerprint"](self.source), self.api["RELEASE"])

    def test_install_and_repeat(self):
        for _ in range(2):
            backup = self.install(self.source, self.old)
            for path in (backup, self.old):
                self.assertEqual(self.api["private_snapshot"](path), self.state)
                self.assertTrue((path / "market-data/bars.csv").exists())
            for name in ("AGENTS.md", "RISK_POLICY.md"):
                self.assertEqual((self.old / name).read_bytes(), (self.source / name).read_bytes())
            self.assertEqual(backup.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual((self.old / ".env").stat().st_mode & 0o777, 0o600)
            self.assertTrue(os.access(self.old / "start.command", os.X_OK))

    def test_reject_unsafe(self):
        with patch.dict(self.install.__globals__, RELEASE="bad"), self.assertRaises(RuntimeError):
            self.install(self.source, self.old)
        (self.old / ".git").mkdir()
        with self.assertRaises(RuntimeError):
            self.install(self.source, self.old)
        (self.old / ".git").rmdir()
        (self.old / "linked.db").symlink_to(self.old / ".env")
        with self.assertRaises(RuntimeError):
            self.install(self.source, self.old)

    def test_rollback(self):
        original = Path.rename

        def fail_second(path, dest):
            if path.name == "new":
                raise OSError("test failure")
            return original(path, dest)

        with patch.object(Path, "rename", fail_second), self.assertRaises(OSError):
            self.install(self.source, self.old)
        self.assertEqual(self.api["private_snapshot"](self.old), self.state)

    @patch("subprocess.run")
    def test_running(self, run):
        run.return_value.returncode = 0
        run.return_value.stderr = ""
        run.return_value.stdout = "p1\ncPython\n"
        with self.assertRaises(RuntimeError):
            self.api["stopped"](self.old)
